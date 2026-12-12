"""One search over every chosen provider, shared by Home Assistant and the Docker server.

No Home Assistant imports: the caller passes `fetch`, an async function
    fetch(url, *, json_body=None, headers=None) -> str
(GET without body, POST with a JSON body). Home Assistant uses its aiohttp session,
the server uses urllib in a thread.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date
import json
import logging

from .const import (
    FLIGHT_HOTEL_DESTINATIONS,
    FLIGHT_HOTEL_PER_FLIGHT,
    FLIGHT_HOTEL_RADIUS_KM,
    KIND_FLIGHT_HOTEL,
    MAX_PAGES,
    MIN_HOTEL_NIGHT,
    PROVIDER_BILLA,
    PROVIDER_FLIGHT_HOTEL,
    PROVIDER_HOFER,
    PROVIDER_LIDL,
    PROVIDER_NAMES,
    PROVIDER_RESTPLATZBOERSE,
    PROVIDER_TUI,
)
from .models import Offer, Search, Tip, fits_search, fits_types, mega_reason, within_limit
from .places import Place
from . import places as wishes
from . import weather
from .sources import billa, hofer, lidl, restplatzboerse, ryanair, urlaubstracker

_LOGGER = logging.getLogger(__name__)

Fetch = Callable[..., Awaitable[str]]
TIPS = urlaubstracker.SOURCE


@dataclass
class Result:
    offers: dict[str, list[Offer]] = field(default_factory=dict)  # per provider
    tips: list[Tip] | None = None
    errors: dict[str, str] = field(default_factory=dict)  # provider/source key -> message
    places: list[dict] = field(default_factory=list)  # each wished destination: what it was resolved to


async def _billa(fetch: Fetch, search: Search, limit: float | None, mode: str, pause: float, places: list[Place] = ()) -> list[Offer]:
    offers: list[Offer] = []
    first = ""
    for page in range(MAX_PAGES):
        raw = await fetch(billa.search_url(search, page))
        first = first or raw
        found = billa.parse(raw, search.adults)
        offers += found
        # cheapest first: stop when the page is not full or already beyond the price limit
        if len(found) < 60 or (found and not within_limit(found[-1], limit, mode)):
            break
        await asyncio.sleep(pause)
    # wished destinations: the site's own destination list (on every search page) gives their ids
    known = wishes.billa_destinations(first)
    for place in places:
        if did := wishes.billa_id(place, known):
            await asyncio.sleep(pause)
            try:
                offers += billa.parse(await fetch(f"{billa.search_url(search)}&pdf={did}"), search.adults)
            except Exception as err:  # noqa: BLE001 - a wished destination must not cost the general search
                _LOGGER.debug("BILLA, Wunschziel %s: %s", place.wish, err)
    return offers


async def _restplatzboerse(
    fetch: Fetch, search: Search, limit: float | None, mode: str, pause: float,
    operators: list[str] | None = None, provider: str = PROVIDER_RESTPLATZBOERSE, places: list[Place] = (),
) -> list[Offer]:
    offers: list[Offer] = []
    body = restplatzboerse.request_body(search, operators)
    for page in range(1, MAX_PAGES + 1):
        raw = await fetch(restplatzboerse.page_url(page), json_body=body, headers=restplatzboerse.HEADERS)
        found, more = restplatzboerse.parse(json.loads(raw), search, provider)
        offers += found
        if not more or (found and not within_limit(found[-1], limit, mode)):
            break
        await asyncio.sleep(pause)
    for place in places:  # wished destinations: one page of the cheapest there
        await asyncio.sleep(pause)
        wish_body = {k: v for k, v in body.items() if k != "RegionGroups"}
        wish_body[wishes.RPB_KEYS.get(place.kind, "RegionGroups")] = [place.rpb_id]
        try:
            raw = await fetch(restplatzboerse.page_url(1), json_body=wish_body, headers=restplatzboerse.HEADERS)
            offers += restplatzboerse.parse(json.loads(raw), search, provider)[0]
        except Exception as err:  # noqa: BLE001 - a wished destination must not cost the general search
            _LOGGER.debug("%s, Wunschziel %s: %s", provider, place.wish, err)
    return offers


async def _hofer(fetch: Fetch, search: Search, limit: float | None, mode: str, pause: float, places: list[Place] = ()) -> list[Offer]:
    # one request: the site gives the wanted number of hotels at once (later pages only add 10 each)
    raw = await fetch(hofer.URL, json_body=hofer.request_body(search), headers=hofer.HEADERS)
    offers = hofer.parse(json.loads(raw), search)
    for place in places:  # wished destinations: HOFER's own code for the same place
        await asyncio.sleep(pause)
        try:
            reference = wishes.hofer_reference(place, json.loads(await fetch(wishes.hofer_url(place), headers=hofer.HEADERS)))
            if reference:
                body = {**hofer.request_body(search, hofer.PAGE_SIZE), "destinationReference": reference}
                offers += hofer.parse(json.loads(await fetch(hofer.URL, json_body=body, headers=hofer.HEADERS)), search)
        except Exception as err:  # noqa: BLE001 - a wished destination must not cost the general search
            _LOGGER.debug("HOFER, Wunschziel %s: %s", place.wish, err)
    return offers


async def _lidl(fetch: Fetch, search: Search, limit: float | None, mode: str, pause: float, places: list[Place] = ()) -> list[Offer]:
    offers: list[Offer] = []
    reference = None
    for _ in range(MAX_PAGES):
        found, reference = lidl.parse(json.loads(await fetch(lidl.search_url(search, reference), headers=lidl.headers())), search)
        offers += found
        if not reference or (found and not within_limit(found[-1], limit, mode)):
            break
        await asyncio.sleep(pause)
    for place in places:  # wished destinations: Lidl searches free text, so only what is really there
        await asyncio.sleep(pause)
        try:
            found, _ = lidl.parse(json.loads(await fetch(lidl.search_url(search, destination=place.name), headers=lidl.headers())), search)
            offers += [o for o in found if wishes.in_place(o.location, o.hotel, place)]
        except Exception as err:  # noqa: BLE001 - a wished destination must not cost the general search
            _LOGGER.debug("Lidl, Wunschziel %s: %s", place.wish, err)
    return offers


async def _tui(fetch: Fetch, search: Search, limit: float | None, mode: str, pause: float, places: list[Place] = ()) -> list[Offer]:
    # tui.at blocks automated searches: TUI's packages from restplatzbörse.at, bookable there
    return await _restplatzboerse(fetch, search, limit, mode, pause, restplatzboerse.TUI_OPERATORS, PROVIDER_TUI, places)


async def _flight_hotel(fetch: Fetch, search: Search, limit: float | None, mode: str, pause: float, places: list[Place] = ()) -> list[Offer]:
    """Flight and hotel booked separately, priced as the whole trip.

    1. Ryanair: the cheapest return flight per destination for every traveller, from each chosen airport.
    2. For the cheapest destinations: hotels of restplatzbörse.at around the destination airport, for
       exactly the dates of the flight and with the hotel filters of the search.
    3. Each hotel with its flight: flight + hotel + luggage + transfer.
    """
    airports = ryanair.parse_airports(json.loads(await fetch(ryanair.AIRPORTS_URL, headers=ryanair.HEADERS)))
    flights: list[dict] = []
    for origin in search.airports:
        flights += ryanair.parse_fares(json.loads(await fetch(ryanair.fares_url(search, origin), headers=ryanair.HEADERS)), search)
    luggage = round(search.luggage * 2 * search.adults, 2)
    chosen: dict[str, dict] = {}  # the cheapest flight to each destination
    for f in sorted(flights, key=lambda f: f["price"]):
        if f["destination"] in airports and f["destination"] not in chosen:
            if limit and not _within(f["price"] + luggage + search.transfer, search.adults, limit, mode):
                continue  # the flight alone is already beyond the price limit
            chosen[f["destination"]] = f
    offers: list[Offer] = []
    failed: list[Exception] = []
    # the cheapest destinations, and every destination airport near a wished destination
    wished = [f for code, f in chosen.items() if any(p.near(*airports[code]) for p in places)]
    destinations = wished + [f for f in list(chosen.values())[:FLIGHT_HOTEL_DESTINATIONS] if f not in wished]
    for f in destinations:
        await asyncio.sleep(pause)
        airport = airports[f["destination"]]
        start, end = f["out_departure"][:10], f["back_departure"][:10]
        body = restplatzboerse.hotel_body(search, start, end, *airport, FLIGHT_HOTEL_RADIUS_KM)
        try:
            hotels, _ = restplatzboerse.parse(
                json.loads(await fetch(restplatzboerse.page_url(1), json_body=body, headers=restplatzboerse.HEADERS)),
                search, PROVIDER_FLIGHT_HOTEL,
            )
        except Exception as err:  # noqa: BLE001 - one destination must not cost the others
            _LOGGER.debug("Hotels at %s: %s", f["destination"], err)
            failed.append(err)
            continue
        kept = 0
        for h in sorted(hotels, key=lambda h: h.price_total):
            km = restplatzboerse.km_between(airport, tuple(h.coordinates)) if h.coordinates else None
            if km is None or km > FLIGHT_HOTEL_RADIUS_KM * 1.2:  # the map area is a box: its corners are farther
                continue
            if not f["nights"] or h.price_total / search.adults / f["nights"] < MIN_HOTEL_NIGHT:
                continue  # a price like 20 € for a week in a 5-star hotel is a data error, not an offer
            offer = combine(f, h, search, km)
            if not fits_search(offer, search):
                continue
            offers.append(offer)
            kept += 1
            if kept >= FLIGHT_HOTEL_PER_FLIGHT:
                break
    if failed and len(failed) == len(destinations):
        raise failed[0]  # every hotel search failed: that is an error, not "no offers"
    return offers


def _within(total: float, adults: int, limit: float, mode: str) -> bool:
    return (total if mode == "total" else total / adults) <= limit


def combine(flight: dict, hotel: Offer, search: Search, km: float | None) -> Offer:
    """One trip: the hotel offer with its flight, luggage and transfer, priced for the whole group."""
    luggage = round(search.luggage * 2 * search.adults, 2)
    transfer = round(search.transfer, 2)
    total = flight["price"] + hotel.price_total + luggage + transfer
    return Offer(
        **{
            **hotel.__dict__,
            "provider": PROVIDER_FLIGHT_HOTEL,
            "kind": KIND_FLIGHT_HOTEL,
            "price_per_person": round(total / search.adults, 2),
            "nights": flight["nights"],
            "start_date": flight["out_departure"][:10],
            "departure": flight["origin_name"],
            "flight": flight,
            "hotel_price": hotel.price_total,
            "luggage": luggage,
            "transfer": transfer,
            "airport_km": round(km, 1) if km is not None else None,
            "discount_percent": None,
            "regular_price": None,
        }
    )


PROVIDERS = {
    PROVIDER_BILLA: _billa,
    PROVIDER_RESTPLATZBOERSE: _restplatzboerse,
    PROVIDER_HOFER: _hofer,
    PROVIDER_LIDL: _lidl,
    PROVIDER_TUI: _tui,
    PROVIDER_FLIGHT_HOTEL: _flight_hotel,
}


async def run(
    fetch: Fetch,
    search: Search,
    providers: list[str],
    tips: bool,
    limit: float | None,
    mode: str,
    pause: float = 1.5,
) -> Result:
    """Ask every provider at the same time; one failing provider does not stop the others."""
    result = Result()
    places = await resolve_places(fetch, search.destinations, result)
    jobs = {p: PROVIDERS[p](fetch, search, limit, mode, pause, places=places) for p in providers if p in PROVIDERS}
    if tips:
        jobs[TIPS] = fetch(urlaubstracker.URL)
    for name, outcome in zip(jobs, await asyncio.gather(*jobs.values(), return_exceptions=True)):
        if isinstance(outcome, BaseException):
            _LOGGER.warning("%s: %s", name, outcome)
            result.errors[name] = str(outcome) or type(outcome).__name__
        elif name == TIPS:
            try:
                result.tips = urlaubstracker.parse(outcome)
            except ValueError as err:
                result.errors[name] = str(err)
        else:
            result.offers[name] = outcome
    # a TUI package that restplatzbörse.at found as well is shown once, as TUI
    # (same link and price; another tour operator's offer for the same hotel and date stays)
    tui = {(o.url, o.price_total) for o in result.offers.get(PROVIDER_TUI, [])}
    if tui and PROVIDER_RESTPLATZBOERSE in result.offers:
        result.offers[PROVIDER_RESTPLATZBOERSE] = [
            o for o in result.offers[PROVIDER_RESTPLATZBOERSE] if (o.url, o.price_total) not in tui
        ]
    return result


async def resolve_places(fetch: Fetch, destinations: list[str], result: Result) -> list[Place]:
    """Each wished destination once, with the destination search of restplatzbörse.at.

    result.places tells the card what every wish became ('found': False when nothing fits).
    """
    places: list[Place] = []

    async def one(wish: str) -> Place | None:
        try:
            return wishes.resolve(wish, json.loads(await fetch(wishes.rpb_url(wish))))
        except Exception as err:  # noqa: BLE001 - a wish that cannot be resolved must not stop the search
            _LOGGER.debug("Wunschziel %s: %s", wish, err)
            return None

    for wish in destinations:
        if grouped := wishes.group(wish):  # 'Griechische Inseln': every island of the group
            name, members = grouped
            found = [p for p in [await one(m) for m in members] if p]
            places += found
            result.places.append({"wish": wish, "found": bool(found), "name": name, "detail": ", ".join(p.name for p in found)})
            continue
        place = await one(wish)
        if place:
            places.append(place)
            result.places.append({"wish": wish, "found": True, "name": place.name, "detail": place.detail})
        else:
            result.places.append({"wish": wish, "found": False})
    return places


def select(offers: list[Offer], search: Search, limit: float | None, mode: str) -> list[Offer]:
    """Only what was asked for and fits the price limit, each offer once, cheapest first."""
    seen: set[str] = set()
    kept = []
    for o in sorted(offers, key=lambda o: o.price_per_person):
        if o.id in seen or not fits_search(o, search) or not within_limit(o, limit, mode):
            continue
        seen.add(o.id)
        kept.append(o)
    return kept


def source_name(key: str) -> str:
    return "urlaubstracker.at" if key == TIPS else PROVIDER_NAMES.get(key, key)


MEGA_MAX = 12  # kept for the card, which shows the best 3 of the chosen travel type
MEGA_WEATHER_CHECKS = 30  # beach holidays whose weather is looked up per search, cheapest first


def mega(
    offers: list[Offer], tips: list[Tip], per_day: float | None, discount: int | None, limit: int | None = MEGA_MAX,
) -> list[tuple[Offer | Tip, str]]:
    """Mega deals among everything found, whatever the filters: cheapest per day first."""
    found: dict[str, tuple[Offer | Tip, str]] = {}
    for item in [*offers, *tips]:
        reason = mega_reason(item, per_day, discount)
        if reason and item.id not in found:
            found[item.id] = (item, reason)
    deals = sorted(found.values(), key=lambda x: x[0].price_per_day or 9999)
    return deals[:limit] if limit else deals


_PLACES: dict[str, tuple[float, float] | None] = {}  # location -> coordinates, kept between searches


async def _coordinates(fetch: Fetch, offer: Offer) -> tuple[float, float] | None:
    if offer.coordinates and len(offer.coordinates) == 2:
        return float(offer.coordinates[0]), float(offer.coordinates[1])
    key = offer.location or ""
    if key not in _PLACES:
        names = weather.place_names(offer.location)
        country = names[-1] if len(names) > 1 else None
        found = None
        for name in names:
            found = weather.parse_geocode(json.loads(await fetch(weather.geocode_url(name))), country)
            if found:
                break
        if len(_PLACES) > 2000:
            _PLACES.clear()
        _PLACES[key] = found
    return _PLACES[key]


async def beach_weather(fetch: Fetch, offer: Offer, today: date, cache: dict | None = None) -> dict | None:
    """The weather at the offer's destination during the trip, or None when it cannot be told."""
    days = weather.trip_days(offer)
    if not days:
        return None
    try:
        where = await _coordinates(fetch, offer)
        if not where:
            return None
        url, source = weather.weather_url(*where, *days, today)
        if cache is not None and url in cache:
            return cache[url]
        found = weather.parse_weather(json.loads(await fetch(url)), source)
    except Exception as err:  # noqa: BLE001 - no weather is no reason to drop a deal
        _LOGGER.debug("Wetter für %s: %s", offer.location, err)
        return None
    if cache is not None:
        cache[url] = found
    return found


async def mega_deals(
    fetch: Fetch, offers: list[Offer], tips: list[Tip], per_day: float | None, discount: int | None, today: date,
) -> list[dict]:
    """The mega deals for the card; a beach holiday only with beach weather at the destination.

    Beach holidays get the forecast (or last year's weather) for the days of the trip and are left out
    when it is too cold or too rainy. When the weather cannot be found the deal stays, without it.
    """
    deals = mega(offers, tips, per_day, discount, limit=None)
    beach = [i for i, _ in deals if isinstance(i, Offer) and weather.is_beach_holiday(i.types)][:MEGA_WEATHER_CHECKS]
    cache: dict[str, dict | None] = {}
    gate = asyncio.Semaphore(6)  # a few at a time: quick, and polite to the free weather service

    async def one(item: Offer) -> dict | None:
        async with gate:
            return await beach_weather(fetch, item, today, cache)

    found = dict(zip([i.id for i in beach], await asyncio.gather(*(one(i) for i in beach))))
    kept: list[dict] = []
    for item, reason in deals:
        if isinstance(item, Offer) and weather.is_beach_holiday(item.types):
            if item.id not in found:
                continue  # beyond the looked-up ones: unchecked beach holidays are not shown
            w = found[item.id]
            if w and not weather.is_beach_weather(w):
                continue
            kept.append(mega_dict(item, reason, w))
        else:
            kept.append(mega_dict(item, reason))
        if len(kept) >= MEGA_MAX:
            break
    return kept


def mega_dict(item: Offer | Tip, reason: str, weather_found: dict | None = None) -> dict:
    """One mega deal for the card: an offer or a tip, with the reason (and the beach weather)."""
    data = item.as_dict()
    if weather_found:
        data["weather"] = weather_found
    if isinstance(item, Offer):
        data["provider"] = PROVIDER_NAMES.get(item.provider, item.provider)
        data["kind"] = "offer"
    else:
        data["kind"] = "tip"
    return {**data, "reason": reason}


def select_tips(tips: list[Tip], wished_types: list[str]) -> list[Tip]:
    return [t for t in tips if fits_types(t.types, wished_types)]
