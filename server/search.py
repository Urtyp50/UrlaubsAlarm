"""One complete search (all providers and tips) without Home Assistant: used by the Docker server.

The readers come from custom_components/urlaubsalarm (const, models, sources), loaded without the
package __init__ (which needs Home Assistant).
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
from importlib.machinery import ModuleSpec
import json
import os
import re
import sys
import types
from typing import Any
import urllib.request

PKG_DIR = os.environ.get(
    "URLAUBSALARM_PKG", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "custom_components", "urlaubsalarm")
)
if "urlaubsalarm" not in sys.modules:
    pkg = types.ModuleType("urlaubsalarm")
    pkg.__path__ = [PKG_DIR]
    pkg.__spec__ = ModuleSpec("urlaubsalarm", None, is_package=True)
    sys.modules["urlaubsalarm"] = pkg

from urlaubsalarm.const import (  # noqa: E402
    AIRPORTS,
    BOARDS,
    DEFAULT_ADULTS,
    DEFAULT_AIRPORTS,
    DEFAULT_LUGGAGE,
    DEFAULT_TRANSFER,
    DEFAULT_MEGA_DISCOUNT,
    DEFAULT_MEGA_PER_DAY,
    DEFAULT_NIGHTS,
    DEFAULT_PROVIDERS,
    PRICE_PER_PERSON,
    PRICE_TOTAL,
    PROVIDER_NAMES,
    TRAVEL_TYPES,
    USER_AGENT,
)
from urlaubsalarm import engine  # noqa: E402
from urlaubsalarm.places import alarm_names  # noqa: E402
from urlaubsalarm.models import Search, is_match, split_list, tip_matches  # noqa: E402

_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _version() -> str:
    try:
        with open(os.path.join(PKG_DIR, "manifest.json"), encoding="utf-8") as f:
            return json.load(f)["version"]
    except (OSError, ValueError, KeyError):
        return "?"


VERSION = _version()


def with_new_providers(saved: dict[str, Any]) -> dict[str, Any]:
    """Saved settings from an older version: switch on the providers that came since."""
    known = saved.get("known_providers") or ["billa"]  # 0.2.x knew only BILLA
    if "providers" not in saved:
        return saved
    added = [p for p in DEFAULT_PROVIDERS if p not in known and p not in saved["providers"]]
    return {**saved, "providers": list(saved["providers"]) + added}


def defaults(today: date | None = None) -> dict[str, Any]:
    today = today or date.today()
    start = date.fromordinal(today.toordinal() + 14)
    return {
        "providers": list(DEFAULT_PROVIDERS),
        "tips": True,
        "adults": DEFAULT_ADULTS,
        "date_from": start.isoformat(),
        "date_to": date.fromordinal(start.toordinal() + 90).isoformat(),
        "nights_min": DEFAULT_NIGHTS,
        "nights_max": DEFAULT_NIGHTS,
        "airports": list(DEFAULT_AIRPORTS),
        "min_stars": 0,
        "boards": [],
        "wifi": False,
        "beach": "egal",
        "price_limit": None,
        "price_mode": PRICE_PER_PERSON,
        "destinations": "",
        "travel_types": [],
        "mega_per_day": DEFAULT_MEGA_PER_DAY,
        "mega_discount": DEFAULT_MEGA_DISCOUNT,
        "luggage": DEFAULT_LUGGAGE,
        "transfer": DEFAULT_TRANSFER,
    }


def _int(value: Any, low: int, high: int, fallback: int) -> int:
    try:
        return min(high, max(low, int(value)))
    except (TypeError, ValueError):
        return fallback


def validate(raw: dict[str, Any], today: date | None = None) -> dict[str, Any]:
    """Settings from a browser: keep only known keys and sane values."""
    base = defaults(today)
    opts = dict(base)
    opts["providers"] = [p for p in raw.get("providers", base["providers"]) or [] if p in PROVIDER_NAMES]
    opts["tips"] = bool(raw.get("tips", True))
    opts["adults"] = _int(raw.get("adults"), 1, 6, DEFAULT_ADULTS)
    for key in ("date_from", "date_to"):
        value = str(raw.get(key) or "")
        if _ISO.match(value):
            try:
                opts[key] = date.fromisoformat(value).isoformat()
            except ValueError:
                pass
    if opts["date_to"] <= opts["date_from"]:
        opts["date_to"] = date.fromordinal(date.fromisoformat(opts["date_from"]).toordinal() + 30).isoformat()
    opts["nights_min"] = _int(raw.get("nights_min"), 1, 28, DEFAULT_NIGHTS)
    opts["nights_max"] = max(opts["nights_min"], _int(raw.get("nights_max"), 1, 28, opts["nights_min"]))
    airports = [a for a in raw.get("airports") or [] if a in AIRPORTS]
    opts["airports"] = airports or list(DEFAULT_AIRPORTS)
    opts["min_stars"] = _int(raw.get("min_stars"), 0, 5, 0)
    opts["boards"] = [b for b in raw.get("boards") or [] if b in BOARDS]
    opts["wifi"] = bool(raw.get("wifi"))
    opts["beach"] = raw.get("beach") if raw.get("beach") in ("egal", "nah", "direkt") else "egal"
    try:
        limit = float(raw.get("price_limit") or 0)
    except (TypeError, ValueError):
        limit = 0
    opts["price_limit"] = round(limit, 2) if 0 < limit <= 100000 else None
    opts["price_mode"] = raw.get("price_mode") if raw.get("price_mode") in (PRICE_PER_PERSON, PRICE_TOTAL) else PRICE_PER_PERSON
    opts["destinations"] = str(raw.get("destinations") or "")[:300]
    opts["travel_types"] = [t for t in raw.get("travel_types") or [] if t in TRAVEL_TYPES]
    opts["mega_per_day"] = _int(raw.get("mega_per_day", DEFAULT_MEGA_PER_DAY), 0, 500, DEFAULT_MEGA_PER_DAY)
    opts["mega_discount"] = _int(raw.get("mega_discount", DEFAULT_MEGA_DISCOUNT), 0, 90, DEFAULT_MEGA_DISCOUNT)
    opts["luggage"] = _int(raw.get("luggage", DEFAULT_LUGGAGE), 0, 300, DEFAULT_LUGGAGE)
    opts["transfer"] = _int(raw.get("transfer", DEFAULT_TRANSFER), 0, 2000, DEFAULT_TRANSFER)
    return opts


def _get(url: str, json_body: dict | None = None, headers: dict | None = None) -> str:
    """GET, or POST with a JSON body."""
    head = {"User-Agent": USER_AGENT, "Accept-Language": "de-AT,de;q=0.9", **(headers or {})}
    data = json.dumps(json_body).encode() if json_body is not None else None
    req = urllib.request.Request(url, data=data, headers=head, method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=90) as resp:
        return resp.read().decode("utf-8", errors="replace")


def run(opts: dict[str, Any], get=_get, pause: float = 1.5) -> dict[str, Any]:
    """Search every chosen provider and the tips; the result in the format of the card."""
    search = Search.from_options(opts, date.today())
    limit = opts.get("price_limit")
    mode = opts.get("price_mode") or PRICE_PER_PERSON
    destinations = split_list(opts.get("destinations"))
    errors: dict[str, str] = {}
    kept, tips, mega, places = [], [], [], []

    if search.date_to < date.today().isoformat():
        errors["Suche"] = "Der Reisezeitraum liegt in der Vergangenheit."
    else:
        async def fetch(url, *, json_body=None, headers=None):
            return await asyncio.to_thread(get, url, json_body, headers)

        loop = asyncio.new_event_loop()  # own loop: the server thread has none, and none is left behind
        try:
            result = loop.run_until_complete(
                engine.run(fetch, search, opts.get("providers", []), bool(opts.get("tips", True)), limit, mode, pause)
            )
            found = [o for offers in result.offers.values() for o in offers]
            mega = loop.run_until_complete(
                engine.mega_deals(fetch, found, result.tips or [], opts.get("mega_per_day"), opts.get("mega_discount"), date.today())
            )
        finally:
            loop.close()
        errors = {engine.source_name(k): v for k, v in result.errors.items()}
        places = result.places
        kept = engine.select(found, search, limit, mode)
        tips = engine.select_tips(result.tips or [], search.travel_types)

    return {
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "errors": errors,
        "search": {
            "adults": search.adults, "date_from": search.date_from, "date_to": search.date_to,
            "nights_min": search.nights_min, "nights_max": search.nights_max,
            "airports": [AIRPORTS.get(a, a) for a in search.airports], "min_stars": search.min_stars,
            "boards": [BOARDS.get(b, b) for b in search.boards], "wifi": search.wifi, "beach": search.beach,
            "price_limit": limit, "price_mode": mode, "destinations": destinations, "places": places,
            "travel_types": [TRAVEL_TYPES.get(t, t) for t in search.travel_types],
            "mega_per_day": opts.get("mega_per_day"), "mega_discount": opts.get("mega_discount"),
            "luggage": search.luggage, "transfer": search.transfer,
        },
        "mega": mega,
        "offers": [
            {**o.as_dict(), "provider": PROVIDER_NAMES.get(o.provider, o.provider), "match": is_match(o, alarm_names(destinations), limit, mode)}
            for o in kept
        ],
        "tips": [{**t.as_dict(), "match": tip_matches(t, alarm_names(destinations))} for t in tips],
    }
