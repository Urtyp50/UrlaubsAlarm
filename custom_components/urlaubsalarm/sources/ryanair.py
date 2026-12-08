"""Ryanair: the fare finder of ryanair.com (the "günstige Flüge" pages use it).

GET services-api.ryanair.com/farfnd/v4/roundTripFares gives the cheapest return flight per
destination from one airport for a period and a trip length. The price is for all passengers
(adultPaxCount): a destination only comes when there are seats for every one of them.
The airports with their coordinates: GET .../views/locate/5/airports/de/active.
Prices include a small cabin bag only; checked luggage is added by the caller (Search.luggage).
Ryanair's seat check (booking/v4/availability) refuses automated requests and is not used.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from urllib.parse import urlencode

from ..models import Search

FARES_URL = "https://services-api.ryanair.com/farfnd/v4/roundTripFares"
AIRPORTS_URL = "https://services-api.ryanair.com/views/locate/5/airports/de/active"
BOOKING_URL = "https://www.ryanair.com/at/de/trip/flights/select"
HEADERS = {"Accept": "application/json"}


def fares_url(search: Search, origin: str) -> str:
    """Return flights from `origin` that start and end inside the period, for every traveller."""
    first, last = date.fromisoformat(search.date_from), date.fromisoformat(search.date_to)
    params = {
        "departureAirportIataCode": origin,
        "outboundDepartureDateFrom": first.isoformat(),
        "outboundDepartureDateTo": (last - timedelta(days=search.nights_min)).isoformat(),
        "inboundDepartureDateFrom": (first + timedelta(days=search.nights_min)).isoformat(),
        "inboundDepartureDateTo": last.isoformat(),
        "durationFrom": search.nights_min,
        "durationTo": search.nights_max,
        "adultPaxCount": search.adults,
        "market": "de-at",
        "currency": "EUR",
    }
    return f"{FARES_URL}?{urlencode(params)}"


def parse_airports(data: Any) -> dict[str, tuple[float, float]]:
    """IATA code -> (latitude, longitude)."""
    if not isinstance(data, list):
        raise ValueError(f"Ryanair: unexpected airport list {str(data)[:200]}")
    found = {}
    for a in data:
        coords = a.get("coordinates") or {}
        if a.get("code") and isinstance(coords.get("latitude"), (int, float)) and isinstance(coords.get("longitude"), (int, float)):
            found[a["code"]] = (float(coords["latitude"]), float(coords["longitude"]))
    return found


def parse_fares(data: Any, search: Search) -> list[dict]:
    """The flights of one answer, cheapest first: a plain dict per return flight."""
    if not isinstance(data, dict) or "fares" not in data:
        raise ValueError(f"Ryanair: unexpected answer {str(data)[:200]}")
    flights = []
    for fare in data.get("fares") or []:
        out, back = fare.get("outbound") or {}, fare.get("inbound") or {}
        total = ((fare.get("summary") or {}).get("price") or {}).get("value")
        if not out or not back or not isinstance(total, (int, float)) or total <= 0:
            continue
        origin, dest = out.get("departureAirport") or {}, out.get("arrivalAirport") or {}
        out_date, back_date = (out.get("departureDate") or "")[:10], (back.get("departureDate") or "")[:10]
        if not (origin.get("iataCode") and dest.get("iataCode") and out_date and back_date):
            continue
        nights = (date.fromisoformat(back_date) - date.fromisoformat(out_date)).days
        if not (search.nights_min <= nights <= search.nights_max) or out_date < search.date_from or back_date > search.date_to:
            continue
        flights.append({
            "airline": "Ryanair",
            "origin": origin["iataCode"],
            "origin_name": origin.get("name") or origin["iataCode"],
            "destination": dest["iataCode"],
            "destination_name": dest.get("name") or dest["iataCode"],
            "country": dest.get("countryName"),
            "out_departure": out.get("departureDate"),
            "out_arrival": out.get("arrivalDate"),
            "back_departure": back.get("departureDate"),
            "back_arrival": back.get("arrivalDate"),
            "out_flight": out.get("flightNumber"),
            "back_flight": back.get("flightNumber"),
            "nights": nights,
            "price": round(float(total), 2),  # all travellers, there and back
            "url": booking_url(origin["iataCode"], dest["iataCode"], out_date, back_date, search.adults),
        })
    return sorted(flights, key=lambda f: f["price"])


def booking_url(origin: str, dest: str, out_date: str, back_date: str, adults: int) -> str:
    params = {
        "adults": adults, "teens": 0, "children": 0, "infants": 0,
        "dateOut": out_date, "dateIn": back_date, "isConnectedFlight": "false", "isReturn": "true",
        "discount": 0, "originIata": origin, "destinationIata": dest,
    }
    return f"{BOOKING_URL}?{urlencode(params)}"
