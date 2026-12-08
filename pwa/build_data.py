"""Data file for the UrlaubsAlarm web app (PWA).

Runs in GitHub Actions with the same readers as the Home Assistant integration. Browsers cannot
query the travel shops themselves (other sites do not allow it), so the web app only loads this file.

    python pwa/build_data.py [<out-dir>] [<search.json>]
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from importlib.machinery import ModuleSpec
import json
import os
import sys
import time
import types
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_DIR = os.path.join(HERE, "..", "custom_components", "urlaubsalarm")

# const/models/sources need no Home Assistant: load them without the package __init__
pkg = types.ModuleType("urlaubsalarm")
pkg.__path__ = [PKG_DIR]
pkg.__spec__ = ModuleSpec("urlaubsalarm", None, is_package=True)
sys.modules["urlaubsalarm"] = pkg

from urlaubsalarm.const import AIRPORTS, BOARDS, MAX_PAGES, PROVIDER_BILLA, PROVIDER_NAMES, USER_AGENT  # noqa: E402
from urlaubsalarm.models import Search, fits_search, is_match, split_list, tip_matches, within_limit  # noqa: E402
from urlaubsalarm.sources import billa, urlaubstracker  # noqa: E402

PAGE_SIZE = 60


def get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "de-AT,de;q=0.9"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        return resp.read().decode("utf-8", errors="replace")


def version() -> str:
    with open(os.path.join(PKG_DIR, "manifest.json"), encoding="utf-8") as f:
        return json.load(f)["version"]


def build(out_dir: str, search_file: str) -> dict:
    with open(search_file, encoding="utf-8") as f:
        opts = json.load(f)
    search = Search.from_options(opts, date.today())
    limit = float(opts["price_limit"]) if opts.get("price_limit") else None
    mode = opts.get("price_mode") or "per_person"
    destinations = split_list(opts.get("destinations"))
    errors: dict[str, str] = {}
    offers = []

    if PROVIDER_BILLA in opts.get("providers", [PROVIDER_BILLA]):
        try:
            for page in range(MAX_PAGES):
                found = billa.parse(get(billa.search_url(search, page)), search.adults)
                offers += found
                if len(found) < PAGE_SIZE or (found and not within_limit(found[-1], limit, mode)):
                    break
                time.sleep(2)  # be gentle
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

    data = {
        "version": version(),
        "updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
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
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "offers.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(kept)} Angebote, {len(tips)} Tipps, Fehler: {list(errors) or '-'}")
    return data


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "site", "data")
    search_file = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "search.json")
    build(out, search_file)
