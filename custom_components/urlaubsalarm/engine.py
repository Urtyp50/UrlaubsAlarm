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
import json
import logging

from .const import MAX_PAGES, PROVIDER_BILLA, PROVIDER_HOFER, PROVIDER_LIDL, PROVIDER_NAMES, PROVIDER_RESTPLATZBOERSE, PROVIDER_TUI
from .models import Offer, Search, Tip, fits_search, fits_types, mega_reason, within_limit
from .sources import billa, hofer, lidl, restplatzboerse, urlaubstracker

_LOGGER = logging.getLogger(__name__)

Fetch = Callable[..., Awaitable[str]]
TIPS = urlaubstracker.SOURCE


@dataclass
class Result:
    offers: dict[str, list[Offer]] = field(default_factory=dict)  # per provider
    tips: list[Tip] | None = None
    errors: dict[str, str] = field(default_factory=dict)  # provider/source key -> message


async def _billa(fetch: Fetch, search: Search, limit: float | None, mode: str, pause: float) -> list[Offer]:
    offers: list[Offer] = []
    for page in range(MAX_PAGES):
        found = billa.parse(await fetch(billa.search_url(search, page)), search.adults)
        offers += found
        # cheapest first: stop when the page is not full or already beyond the price limit
        if len(found) < 60 or (found and not within_limit(found[-1], limit, mode)):
            break
        await asyncio.sleep(pause)
    return offers


async def _restplatzboerse(
    fetch: Fetch, search: Search, limit: float | None, mode: str, pause: float,
    operators: list[str] | None = None, provider: str = PROVIDER_RESTPLATZBOERSE,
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
    return offers


async def _hofer(fetch: Fetch, search: Search, limit: float | None, mode: str, pause: float) -> list[Offer]:
    # one request: the site gives the wanted number of hotels at once (later pages only add 10 each)
    raw = await fetch(hofer.URL, json_body=hofer.request_body(search), headers=hofer.HEADERS)
    return hofer.parse(json.loads(raw), search)


async def _lidl(fetch: Fetch, search: Search, limit: float | None, mode: str, pause: float) -> list[Offer]:
    offers: list[Offer] = []
    reference = None
    for _ in range(MAX_PAGES):
        found, reference = lidl.parse(json.loads(await fetch(lidl.search_url(search, reference), headers=lidl.headers())), search)
        offers += found
        if not reference or (found and not within_limit(found[-1], limit, mode)):
            break
        await asyncio.sleep(pause)
    return offers


async def _tui(fetch: Fetch, search: Search, limit: float | None, mode: str, pause: float) -> list[Offer]:
    # tui.at blocks automated searches: TUI's packages from restplatzbörse.at, bookable there
    return await _restplatzboerse(fetch, search, limit, mode, pause, restplatzboerse.TUI_OPERATORS, PROVIDER_TUI)


PROVIDERS = {
    PROVIDER_BILLA: _billa,
    PROVIDER_RESTPLATZBOERSE: _restplatzboerse,
    PROVIDER_HOFER: _hofer,
    PROVIDER_LIDL: _lidl,
    PROVIDER_TUI: _tui,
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
    jobs = {p: PROVIDERS[p](fetch, search, limit, mode, pause) for p in providers if p in PROVIDERS}
    if tips:
        jobs[TIPS] = fetch(urlaubstracker.URL)
    result = Result()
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


def mega(offers: list[Offer], tips: list[Tip], per_day: float | None, discount: int | None) -> list[tuple[Offer | Tip, str]]:
    """Mega deals among everything found, whatever the filters: cheapest per day first."""
    found: dict[str, tuple[Offer | Tip, str]] = {}
    for item in [*offers, *tips]:
        reason = mega_reason(item, per_day, discount)
        if reason and item.id not in found:
            found[item.id] = (item, reason)
    return sorted(found.values(), key=lambda x: x[0].price_per_day or 9999)[:MEGA_MAX]


def mega_dict(item: Offer | Tip, reason: str) -> dict:
    """One mega deal for the card: an offer or a tip, with the reason."""
    data = item.as_dict()
    if isinstance(item, Offer):
        data["provider"] = PROVIDER_NAMES.get(item.provider, item.provider)
        data["kind"] = "offer"
    else:
        data["kind"] = "tip"
    return {**data, "reason": reason}


def select_tips(tips: list[Tip], wished_types: list[str]) -> list[Tip]:
    return [t for t in tips if fits_types(t.types, wished_types)]
