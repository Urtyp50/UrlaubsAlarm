"""Lidl Reisen: the package search of lidl-reisen.at (GraphQL, search-api-mvp2prod.lidl-reisen.de).

GET .../graphql?query=... with travelSearchResults(...) gives bookable flight + hotel offers, cheapest
total first; 'lastResultReference' of an answer asks for the next page. Arguments and tags as the
site's own search sends them (Dec 2026). The tags are not strictly combined by the site, so every
offer is checked again with fits_search; Lidl names no departure airport before booking.
"""

from __future__ import annotations

import json
from typing import Any
import uuid
from urllib.parse import urlencode

from ..const import PROVIDER_LIDL
from ..models import Offer, Search, clean

URL = "https://search-api-mvp2prod.lidl-reisen.de/graphql"
SITE = "https://www.lidl-reisen.at"
RESULT_LIMIT = 100
SESSION = str(uuid.uuid4())

_STAR_TAGS = {3: "min. 3 ★ Sterne", 4: "min. 4 ★ Sterne", 5: "5 ★ Sterne"}
_BOARD_TAGS = {"fs": ["Frühstück"], "hp": ["Halbpension"], "vp": ["Vollpension"], "ai": ["All-Inclusive", "Ultra All-Inclusive"]}
BOARD_NAMES = {
    "OV": "Ohne Verpflegung", "UF": "Frühstück", "HP": "Halbpension", "H+": "Halbpension plus",
    "VP": "Vollpension", "V+": "Vollpension plus", "AI": "All inclusive", "A+": "All inclusive plus",
    "AU": "Ultra All inclusive",
}

_FIELDS = (
    "totalResults resultCount lastResultReference searchResult{productId "
    "accommodation{title destination{title type} accommodationRating{rating recommendation reviewCount ratingType} "
    "destinationTag stars images{medium}} offerInformation{topDeal} "
    "travelInformation{travelType transportationType departureAirport{airportCode airportName}} "
    "traveller{adultCount childrenCount} travelDate{dateFrom dateTo duration} roomBoard{roomName roomType boardType} "
    "fromPrice{isOfferSourcePrice pricePerson priceTotal priceDiscountPerson priceDiscountTotal currency} "
    "isLooseResult tourOperator{code name}}"
)


def headers() -> dict[str, str]:
    return {
        "application-domain": "Lidl_de_AT",
        "x-request-id": str(uuid.uuid4()),
        "x-session-uid": SESSION,
        "Accept": "application/json",
        "Origin": SITE,
        "Referer": SITE + "/",
    }


def tags(search: Search) -> list[str]:
    found = ["Pauschalreisen"]
    stars = max((s for s in _STAR_TAGS if s <= search.min_stars), default=None) if search.min_stars >= 3 else None
    if stars:
        found.append(_STAR_TAGS[stars])
    for board in search.boards:
        found += _BOARD_TAGS.get(board, [])
    if search.wifi:
        found.append("WLAN")
    if search.beach:
        found.append("Strand")
    return found


def search_url(search: Search, last_reference: str | None = None, destination: str | None = None) -> str:
    args = [
        f'dateFrom:{json.dumps(search.date_from)}',
        f'dateTo:{json.dumps(search.date_to)}',
        f"minTravelDuration:{search.nights_min}",
        f"maxTravelDuration:{search.nights_max}",
        "dealType:ALL",
        *([f"destination:{json.dumps(destination, ensure_ascii=False)}"] if destination else []),
        "category:UNKNOWN",
        f"resultLimit:{RESULT_LIMIT}",
        f"selectedFilter:{json.dumps(tags(search), ensure_ascii=False)}",
        "additionalDestinations:[]",
        "selfTravel:false",  # flights only, no own arrival
        f"departureAirports:{json.dumps(list(search.airports))}",
        "bookingIds:[]",
        "orderBy:PRICE_TOTAL_ASCENDING",
        f"adultCount:{search.adults}",
        "childrenAges:[]",
    ]
    if last_reference:
        args.append(f"lastResultReference:{json.dumps(last_reference)}")
    query = "query TravelSearch{travelSearchResults(%s){%s}}" % (" ".join(args), _FIELDS)
    return f"{URL}?" + urlencode({"operationName": "TravelSearch", "variables": "{}", "query": query})


def offer_url(product_id: str, start: str, end: str, nights: int, adults: int, airports: list[str]) -> str:
    params = {"aC": adults, "dF": start, "dT": end, "durMin": nights, "durMax": nights, "dep": ",".join(airports)}
    return f"{SITE}/product/{product_id}/details?{urlencode(params)}"


def parse(data: dict, search: Search) -> tuple[list[Offer], str | None]:
    """Offers of one answer, and the reference for the next page (None: no more)."""
    result = ((data or {}).get("data") or {}).get("travelSearchResults") if isinstance(data, dict) else None
    if result is None:
        raise ValueError(f"Lidl Reisen: unexpected answer {str(data)[:200]}")
    offers = []
    for item in result.get("searchResult") or []:
        try:
            offer = _to_offer(item, search)
        except (KeyError, IndexError, TypeError, ValueError):
            offer = None
        if offer:
            offers.append(offer)
    more = result.get("lastResultReference") if result.get("resultCount") else None
    return offers, more


def _to_offer(item: dict, search: Search) -> Offer | None:
    info = item.get("travelInformation") or {}
    if info.get("transportationType") != "Flight" or item.get("isLooseResult"):
        return None
    if (item.get("traveller") or {}).get("adultCount") != search.adults:
        return None  # not for exactly our travellers
    prices = item.get("fromPrice") or []
    price = next((p for p in prices if p.get("isOfferSourcePrice")), prices[0] if prices else {})
    total = price.get("priceTotal")
    if not isinstance(total, (int, float)) or total <= 0:
        return None
    acc = item.get("accommodation") or {}
    name = clean(acc.get("title"))
    product = item.get("productId")
    date = item.get("travelDate") or {}
    if not name or not product or not date.get("dateFrom"):
        return None
    places = {d.get("type"): d.get("title") for d in reversed(acc.get("destination") or [])}
    parts = [places.get("COUNTRY"), places.get("CITY")]
    location = ", ".join(dict.fromkeys(p for p in parts if p)) or clean(acc.get("destinationTag"))
    room = item.get("roomBoard") or {}
    board_code = room.get("boardType")
    rating = acc.get("accommodationRating") or {}
    discount_total = price.get("priceDiscountTotal") or 0
    nights = int(date.get("duration") or 0) or None
    image = ((acc.get("images") or [{}])[0] or {}).get("medium")
    departure = (info.get("departureAirport") or {}).get("airportCode")
    return Offer(
        provider=PROVIDER_LIDL,
        hotel=name,
        price_per_person=round(total / search.adults, 2),
        adults=search.adults,
        url=offer_url(product, date["dateFrom"], date.get("dateTo") or date["dateFrom"], nights or search.nights_min,
                      search.adults, list(search.airports)),
        location=location,
        stars=float(acc["stars"]) if acc.get("stars") else None,
        nights=nights,
        start_date=date["dateFrom"],
        room=clean(room.get("roomName")),
        board=BOARD_NAMES.get(board_code or "", board_code),
        departure=None if departure in (None, "TBA") else (info.get("departureAirport") or {}).get("airportName"),
        wifi=search.wifi,  # asked for with the tag 'WLAN'; Lidl sends no amenities with the offer
        beach="nah" if search.beach else None,  # tag 'Strand'; Lidl knows no 'direct beach' filter
        discount_percent=round(discount_total / (total + discount_total) * 100) if discount_total > 0 else None,
        regular_price=round((total + discount_total) / search.adults, 2) if discount_total > 0 else None,
        rating=round(float(rating["rating"]), 1) if rating.get("ratingType") == "HOLIDAY_CHECK" and rating.get("rating") else None,
        image=image if isinstance(image, str) and image.startswith("https://") else None,
    )
