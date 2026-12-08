"""One complete search (all providers and tips) without Home Assistant: used by the Docker server.

The readers come from custom_components/urlaubsalarm (const, models, sources), loaded without the
package __init__ (which needs Home Assistant).
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from importlib.machinery import ModuleSpec
import os
import re
import sys
import time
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
    DEFAULT_NIGHTS,
    DEFAULT_PROVIDERS,
    MAX_PAGES,
    PRICE_PER_PERSON,
    PRICE_TOTAL,
    PROVIDER_BILLA,
    PROVIDER_NAMES,
    USER_AGENT,
)
from urlaubsalarm.models import Search, fits_search, is_match, split_list, tip_matches, within_limit  # noqa: E402
from urlaubsalarm.sources import billa, urlaubstracker  # noqa: E402

PAGE_SIZE = 60
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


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
    return opts


def _get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "de-AT,de;q=0.9"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        return resp.read().decode("utf-8", errors="replace")


def run(opts: dict[str, Any], get=_get, pause: float = 1.5) -> dict[str, Any]:
    """Search every chosen provider and the tips; the result in the format of the card."""
    search = Search.from_options(opts, date.today())
    limit = opts.get("price_limit")
    mode = opts.get("price_mode") or PRICE_PER_PERSON
    destinations = split_list(opts.get("destinations"))
    errors: dict[str, str] = {}
    offers = []

    if search.date_to < date.today().isoformat():
        errors["Suche"] = "Der Reisezeitraum liegt in der Vergangenheit."
    elif PROVIDER_BILLA in opts.get("providers", []):
        try:
            for page in range(MAX_PAGES):
                found = billa.parse(get(billa.search_url(search, page)), search.adults)
                offers += found
                if len(found) < PAGE_SIZE or (found and not within_limit(found[-1], limit, mode)):
                    break
                time.sleep(pause)  # be gentle with the provider
        except Exception as err:  # noqa: BLE001 - one failing provider must not stop the others
            errors[PROVIDER_NAMES[PROVIDER_BILLA]] = str(err) or type(err).__name__

    tips = []
    if opts.get("tips", True):
        try:
            tips = urlaubstracker.parse(get(urlaubstracker.URL))
        except Exception as err:  # noqa: BLE001
            errors["urlaubstracker.at"] = str(err) or type(err).__name__

    seen = set()
    kept = []
    for o in sorted(offers, key=lambda o: o.price_per_person):
        if o.id in seen or not fits_search(o, search) or not within_limit(o, limit, mode):
            continue
        seen.add(o.id)
        kept.append(o)

    return {
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "errors": errors,
        "search": {
            "adults": search.adults, "date_from": search.date_from, "date_to": search.date_to,
            "nights_min": search.nights_min, "nights_max": search.nights_max,
            "airports": [AIRPORTS.get(a, a) for a in search.airports], "min_stars": search.min_stars,
            "boards": [BOARDS.get(b, b) for b in search.boards], "wifi": search.wifi, "beach": search.beach,
            "price_limit": limit, "price_mode": mode, "destinations": destinations,
        },
        "offers": [
            {**o.as_dict(), "provider": PROVIDER_NAMES.get(o.provider, o.provider), "match": is_match(o, destinations, limit, mode)}
            for o in kept
        ],
        "tips": [{**t.as_dict(), "match": tip_matches(t, destinations)} for t in tips],
    }
