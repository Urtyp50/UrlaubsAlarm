"""restplatzbörse.at: the package search of the site (JSON interface ibe.flux.reisen).

POST https://ibe.flux.reisen/search/best-offer/hotel with the search as JSON gives the cheapest
bookable offer per hotel, 50 per page; the next page is ?page=2 (see '_links.next').
Field names found in the site's scripts (Dec 2026). A destination is required: all region
groups of the site's destination page are asked at once (REGION_GROUPS).

Hotel only (for "Flug + Hotel"): the same address with TravelType "Accommodation", the exact
dates of the flight (DefiniteStartDate) and a map area around the destination airport
(GeoAreaFilter); the link opens the hotel with ibe=hotel.

TUI: tui.at blocks automated searches, so TUI's packages are read here, with only TUI as tour
operator ("TourOperatorCodes", TUI_OPERATORS); they are booked at restplatzbörse.at.
"""

from __future__ import annotations

from datetime import date
import math
from typing import Any
from urllib.parse import urlencode

from ..const import PROVIDER_RESTPLATZBOERSE, PROVIDER_TUI
from ..models import Offer, Search

URL = "https://ibe.flux.reisen/search/best-offer/hotel"
SITE = "https://www.restplatzboerse.at"
PAGE_SIZE = 50

# every region group linked from restplatzboerse.at/reiseziele/ (Dec 2026)
REGION_GROUPS = [
    40001, 40004, 40005, 40006, 40007, 40008, 40011, 40015, 40017, 40020, 40022,
    40023, 40024, 40030, 40031, 40032, 40036, 40038, 40040, 40043, 40046, 40050,
]

# the site's board filter means "at least": the lowest wished board is sent
_BOARD_REQUEST = {"fs": "Breakfast", "hp": "HalfBoard", "vp": "FullBoard", "ai": "AllInclusive"}
_BOARD_ORDER = ["fs", "hp", "vp", "ai"]
BOARD_NAMES = {
    "NoBoard": "Ohne Verpflegung",
    "SelfCatering": "Selbstverpflegung",
    "Breakfast": "Frühstück",
    "HalfBoard": "Halbpension",
    "FullBoard": "Vollpension",
    "AllInclusive": "All inclusive",
}

# TUI's tour operator codes at the site: package and dynamic package (Dec 2026)
TUI_OPERATORS = ["TUID", "XTUI"]

HEADERS = {"Content-Type": "application/json", "Origin": SITE, "Referer": SITE + "/"}


def request_body(search: Search, operators: list[str] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {
        "Adults": search.adults,
        "Children": [],
        "MinDuration": search.nights_min,
        "MaxDuration": search.nights_max,
        "StartDate": search.date_from,
        "EndDate": search.date_to,
        "DepartureAirport": list(search.airports),
        "TravelType": "Package",
        "SortOrder": "Price",
        "NumberOfResults": PAGE_SIZE,
        "RegionGroups": REGION_GROUPS,
    }
    if operators:
        body["TourOperatorCodes"] = list(operators)
    if search.min_stars:
        body["HotelCategory"] = search.min_stars
    if search.boards:
        lowest = min(search.boards, key=lambda b: _BOARD_ORDER.index(b) if b in _BOARD_ORDER else 0)
        body["BoardTypes"] = [_BOARD_REQUEST.get(lowest, "Breakfast")]
    attributes = []
    if search.wifi:
        attributes.append("free_wlan")
    if search.beach == "direkt":
        attributes.append("direct_beach_access")
    elif search.beach == "nah":
        attributes.append("hotel_near_beach")
    if attributes:
        body["HotelAttributes"] = attributes
    return body


def hotel_body(search: Search, start: str, end: str, lat: float, lon: float, km: float) -> dict[str, Any]:
    """Hotels within about `km` of a point, for exactly these dates, with the hotel filters of the search."""
    body = request_body(search)
    nights = (date.fromisoformat(end) - date.fromisoformat(start)).days
    for key in ("DepartureAirport", "RegionGroups"):
        body.pop(key, None)
    dlat, dlon = km / 111.0, km / (111.0 * max(0.2, math.cos(math.radians(lat))))
    body.update({
        "TravelType": "Accommodation",
        "StartDate": start,
        "EndDate": end,
        "DefiniteStartDate": True,
        "MinDuration": nights,
        "MaxDuration": nights,
        "GeoAreaFilter": {
            "LowerLeft": {"Latitude": round(lat - dlat, 5), "Longitude": round(lon - dlon, 5)},
            "UpperRight": {"Latitude": round(lat + dlat, 5), "Longitude": round(lon + dlon, 5)},
        },
    })
    return body


def km_between(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great circle distance in km."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(min(1.0, h)))


def page_url(page: int) -> str:
    return URL if page <= 1 else f"{URL}?page={page}"


def _board(code: str | None) -> str | None:
    if not code:
        return None
    for key, name in BOARD_NAMES.items():
        if code.startswith(key):
            return name + (" plus" if code != key and code.endswith(("Superior", "Plus")) else "")
    return code


def parse(data: dict, search: Search, provider: str = PROVIDER_RESTPLATZBOERSE) -> tuple[list[Offer], bool]:
    """Offers of one answer, and whether there is a next page."""
    if data == []:
        return [], False  # the site's answer when no hotel matches (e.g. none around a small airport)
    if not isinstance(data, dict) or "Offers" not in data:
        raise ValueError(f"restplatzbörse.at: unexpected answer {str(data)[:200]}")
    offers = []
    for item in data.get("Offers") or []:
        offer = _to_offer(item, search, provider)
        if offer:
            offers.append(offer)
    return offers, bool((data.get("_links") or {}).get("next"))


def _to_offer(item: dict, search: Search, provider: str) -> Offer | None:
    package = item.get("PackageOffer") or item.get("AccommodationOffer") or {}
    hotel_only = "AccommodationOffer" in item and "PackageOffer" not in item
    hotel = item.get("Hotel") or {}
    total = ((item.get("Pricing") or {}).get("Total") or {}).get("Amount")
    if not package or not hotel.get("Name") or not isinstance(total, (int, float)) or total <= 0:
        return None  # no price: nothing bookable for this search
    location = item.get("Location") or {}
    parts = [
        (location.get("Country") or {}).get("CountryName"),
        (location.get("Region") or {}).get("RegionName"),
        (location.get("City") or {}).get("CityName"),
    ]
    seen: list[str] = []
    for p in parts:
        if p and p not in seen:
            seen.append(p)
    attributes = item.get("PopularAttributes") or []
    nights = package.get("BetweenDeparturesDuration") or package.get("TripDuration") or package.get("OvernightStays")
    flight = (package.get("Flight") or {}).get("OutboundFlight") or {}
    params = {
        "ddate": package.get("StartDate"),
        "rdate": package.get("EndDate"),
        "adult": search.adults,
        "dur": nights,
        "depap": None if hotel_only else flight.get("AirportCode") or ",".join(search.airports),
        "ibe": "hotel" if hotel_only else "package",
    }
    rating = (item.get("Ratings") or {}).get("Overall")
    if "Direkte Strandlage" in attributes:
        beach = "direkt"
    elif search.beach:
        beach = search.beach  # asked for and filtered by the site
    else:
        beach = "nah" if any("Strand" in a for a in attributes) else None
    return Offer(
        provider=provider,
        hotel=hotel["Name"],
        price_per_person=round(total / search.adults, 2),
        adults=search.adults,
        url=f"{SITE}{hotel.get('URL') or '/'}?{urlencode({k: v for k, v in params.items() if v})}",
        location=", ".join(seen) or None,
        stars=float(hotel["Category"]) if hotel.get("Category") else None,
        nights=int(nights) if nights else None,
        start_date=package.get("StartDate"),
        room=(package.get("Room") or {}).get("Name"),
        board=_board(package.get("Board")),
        departure=flight.get("AirportName"),
        wifi=search.wifi or any("W-Lan" in a or "WLAN" in a for a in attributes),  # filtered by the site
        beach=beach,
        rating=float(rating) if rating else None,
        coordinates=_coordinates(location),
    )


def _coordinates(location: dict) -> tuple[float, float] | None:
    lat, lon = location.get("Latitude"), location.get("Longitude")
    return (float(lat), float(lon)) if isinstance(lat, (int, float)) and isinstance(lon, (int, float)) else None
