"""HOFER REISEN: the package search of hofer-reisen.at (ATCOM booking engine, JSON).

POST https://www.hofer-reisen.at/api/packages/search with the search as JSON gives the cheapest offer
per hotel. Field names as the site sends them (Dec 2026, recorded from the site's own search).
'showing' sets how many hotels come back at once; later pages only add 10 each, so one request asks
for everything that is wanted.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import quote

from ..const import AIRPORTS, MAX_PAGES, PROVIDER_HOFER
from ..models import Offer, Search, clean, fold

URL = "https://www.hofer-reisen.at/api/packages/search"
SITE = "https://www.hofer-reisen.at"
PAGE_SIZE = 60
HEADERS = {
    "Content-Type": "application/json",
    "Tenant": "HOF",
    "Currency": "EUR",
    "Accept-Language": "de-AT",
    "Origin": SITE,
    "Referer": SITE + "/at",
}

# promotions of the site's own search for flights + hotel
_PROMOTIONS = ["A:C101", "A:C102", "A:C103", "A:C104", "P:C113", "P:C114"]
# our boards -> HOFER board codes (Halbpension Plus and Vollpension Plus included)
_BOARDS = {"fs": ["B"], "hp": ["F", "G"], "vp": ["H", "I"], "ai": ["K"]}
_STARS = ["2.0", "2.5", "3.0", "3.5", "4.0", "4.5", "5.0"]


def _filter(category: str, label: str, values: list[str]) -> dict[str, Any]:
    return {
        "category": category,
        "categoryLabel": label,
        "type": "GroupedMultipleSelectionFilter",
        "selections": {},
        "selectedOptions": [{"id": v, "value": v, "label": v} for v in values],
        "options": {},
    }


def request_body(search: Search, showing: int = PAGE_SIZE * MAX_PAGES) -> dict[str, Any]:
    filters = [_filter("CUSTOM", "TRAVEL_TYPE", ["airTravel"])]  # flight + hotel only, no own arrival
    if search.min_stars:
        filters.append(_filter("CATEGORY", "CATEGORY", [s for s in _STARS if float(s) >= search.min_stars]))
    if search.boards:
        filters.append(_filter("BOARD", "BOARD", [c for b in search.boards for c in _BOARDS.get(b, [])]))
    if search.wifi:
        filters.append(_filter("CUSTOM", "Ausstattung", ["facility_wlan"]))
    if search.beach == "direkt":
        filters.append(_filter("CUSTOM", "Lage", ["beach_directly"]))
    adults = search.adults
    return {
        "destination": "",
        "startDate": search.date_from,
        "endDate": search.date_to,
        "classCode": "",
        "mainServiceCodes": [],
        "mainServiceTypeCodes": _PROMOTIONS,
        "subType": "PACKAGE",
        "roomContainer": [{
            "adults": adults, "children": 0, "infants": 0, "childrenAges": [], "infantsAges": [],
            "travelersIds": [str(i + 1) for i in range(adults)],
        }],
        "departureAirports": list(search.airports),
        "listOptions": {
            "pagination": {"startingFrom": 0, "showing": showing, "ofTotal": 0, "currentPage": 0, "seenPackageCodes": []},
            "sorting": {"sortOption": "PRICE", "sortDirection": "ASC"},
            "filter": filters,
            "filteredCount": 0,
            "count": 0,
        },
        # like the site's 'range': the shortest duration plus every longer one up to the longest
        "duration": {
            "duration": search.nights_min,
            "additionalDurations": list(range(search.nights_max, search.nights_min, -1)),
            "type": "NIGHT",
        },
        "calculatePrices": True,
        "inventories": ["ATCOM", "PEAKWORK"],
        "resultMode": "MAIN_ONLY",
    }


def slug(name: str) -> str:
    """The site's own slug: 'Club Aqua Plaza' -> 'club-aqua-plaza'."""
    text = name.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    text = fold(text)
    text = re.sub(r"[^a-z0-9\s-]", "", text).strip()
    return re.sub(r"-+", "-", re.sub(r"\s+", "-", text))


def _yymmdd(iso: str) -> str:
    return iso[2:4] + iso[5:7] + iso[8:10]


def offer_url(path: str, start: str, end: str, nights: int, adults: int, airport: str | None) -> str:
    """Link to the hotel with exactly this date, duration, travellers and airport."""
    compact = {"separators": (",", ":")}
    params = {
        "p_dr": f"{_yymmdd(start)},{_yymmdd(end)}",
        "p_sd": ",",
        "p_du": json.dumps({"ty": "night", "mn": nights}, **compact),
        "p_px": json.dumps([{"id": "0", "ad": adults, "ch": [], "ti": [str(i + 1) for i in range(adults)]}], **compact),
        "p_ap": airport or "",
        "p_sap": airport or "",
        "p_si": "PACKAGE",
    }
    return f"{SITE}{path}?" + "&".join(f"{k}={quote(v, safe=',')}" for k, v in params.items())


def parse(data: dict, search: Search) -> list[Offer]:
    if not isinstance(data, dict) or "packages" not in data:
        raise ValueError(f"HOFER REISEN: unexpected answer {str(data)[:200]}")
    offers = []
    for item in data.get("packages") or []:
        try:
            offer = _to_offer(item, search)
        except (KeyError, IndexError, TypeError, ValueError):
            offer = None  # one odd package must not stop the others
        if offer:
            offers.append(offer)
    return offers


def _content(item: dict, key: str) -> Any:
    return (((item.get("metaInfo") or {}).get("contentByMetaType") or {}).get(key) or {}).get("content") or {}


def _to_offer(item: dict, search: Search) -> Offer | None:
    cms = _content(item, "CMS")
    if cms.get("TRAVEL_TYPE") not in (None, "airTravel"):
        return None  # own arrival, train, cruise: not a flight + hotel package
    detail = (item.get("packageDetails") or [{}])[0]
    total = ((detail.get("price") or {}).get("finalPrice"))
    if not isinstance(total, (int, float)) or total <= 0:
        return None  # no price: nothing bookable for this search
    hotel_item = detail["components"][0]["selectableItems"][0]
    name = clean(hotel_item.get("name") or detail.get("description"))
    if not name:
        return None
    room = (hotel_item.get("rooms") or [{}])[0]
    rate = (room.get("roomrates") or [{}])[0]

    geo = _content(item, "GEO")
    parts = [(geo.get(k) or {}).get("name") for k in ("COUNTRY", "AREA", "LOCATION")]
    location = ", ".join(dict.fromkeys(p for p in parts if p)) or None

    codes = {f.get("code") for key in ("FILTER", "FACTS") for f in (_content(item, key).get(key) or [])}
    if "beach_directly" in codes or search.beach == "direkt":  # 'direkt' is filtered by the site
        beach = "direkt"
    elif any(str(c).startswith("beach_") for c in codes):
        beach = "nah"
    else:
        beach = None

    info = _content(item, "ADD_INFO")
    airport = info.get("offerDepartureAirport")
    start, end = detail.get("startDate"), detail.get("endDate")
    nights = int(detail.get("duration") or 0) or None
    identifiers = _content(item, "IDENTIFIERS")
    if cms.get("displayUrl"):  # HOFER's own trips
        path = f"/at/reiseangebote/{cms['displayUrl']}"
    elif identifiers.get("GIATAID"):
        path = f"/at/hotels/{slug(name)}-a{identifiers['GIATAID']}-a"
    else:
        return None
    stars = cms.get("CATEGORY") or (hotel_item.get("category") or {}).get("code")
    rating = _content(item, "HOLIDAY_CHECK").get("rating")
    image = (((item.get("media") or {}).get("mainImage") or {}).get("offer") or {}).get("url")
    return Offer(
        provider=PROVIDER_HOFER,
        hotel=name.rstrip(" *"),
        price_per_person=round(total / search.adults, 2),
        adults=search.adults,
        url=offer_url(path, start, end, nights or search.nights_min, search.adults, airport) if start and end else SITE + path,
        location=location,
        stars=float(stars) if stars else None,
        nights=nights,
        start_date=start,
        room=clean(room.get("description")),
        board=clean(rate.get("mealTypeDescription")),
        departure=AIRPORTS.get(airport or "", info.get("offerDepartureAirportName")),
        wifi=search.wifi or "facility_wlan" in codes,  # filtered by the site when asked for
        beach=beach,
        rating=float(rating) if rating else None,
        image=image if isinstance(image, str) and image.startswith("https://") else None,
    )
