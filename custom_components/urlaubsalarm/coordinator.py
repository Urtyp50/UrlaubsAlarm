"""Run the searches, keep what fits, and announce new offers and tips once."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
import logging
from typing import Any

import aiohttp

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_DESTINATIONS,
    CONF_NOTIFY_ENTITY,
    CONF_PRICE_LIMIT,
    CONF_PRICE_MODE,
    CONF_PROVIDERS,
    CONF_TIPS,
    DEFAULT_PRICE_MODE,
    DEFAULT_PROVIDERS,
    DOMAIN,
    EVENT_NEW_OFFER,
    EVENT_NEW_TIP,
    MAX_PAGES,
    PROVIDER_BILLA,
    PROVIDER_NAMES,
    REQUEST_TIMEOUT,
    STORAGE_KEY,
    STORAGE_VERSION,
    UPDATE_INTERVAL,
    USER_AGENT,
)
from .models import Offer, Search, Tip, fits_search, is_match, split_list, tip_matches, within_limit
from .sources import billa, urlaubstracker

_LOGGER = logging.getLogger(__name__)

PAGE_SIZE = 60  # BILLA Reisen lists 60 hotels per page


@dataclass
class UrlaubData:
    offers: list[Offer] = field(default_factory=list)
    tips: list[Tip] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)
    updated: datetime | None = None
    matches: list[str] = field(default_factory=list)
    tip_matches: list[str] = field(default_factory=list)


class UrlaubsAlarmCoordinator(DataUpdateCoordinator[UrlaubData]):
    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        self._session = async_get_clientsession(hass)
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{STORAGE_KEY}.{entry.entry_id}")
        self._cache: dict[str, Any] = {}

    # ---------------------------------------------------------------- options
    @property
    def opts(self) -> dict[str, Any]:
        return {**self.config_entry.data, **self.config_entry.options}

    @property
    def search(self) -> Search:
        return Search.from_options(self.opts, dt_util.now().date())

    @property
    def destinations(self) -> list[str]:
        return split_list(self.opts.get(CONF_DESTINATIONS))

    @property
    def price_limit(self) -> float | None:
        value = self.opts.get(CONF_PRICE_LIMIT)
        return float(value) if value else None

    @property
    def price_mode(self) -> str:
        return self.opts.get(CONF_PRICE_MODE) or DEFAULT_PRICE_MODE

    def is_match(self, offer: Offer) -> bool:
        return is_match(offer, self.destinations, self.price_limit, self.price_mode)

    async def async_load_cache(self) -> None:
        self._cache = await self._store.async_load() or {}

    # ---------------------------------------------------------------- fetching
    async def _get(self, url: str) -> str:
        async with self._session.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept-Language": "de-AT,de;q=0.9"},
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
        ) as resp:
            resp.raise_for_status()
            return await resp.text()

    async def _search_billa(self, search: Search) -> list[Offer]:
        offers: list[Offer] = []
        for page in range(MAX_PAGES):
            found = billa.parse(await self._get(billa.search_url(search, page)), search.adults)
            offers += found
            # cheapest first: stop when the page is not full or already beyond the price limit
            if len(found) < PAGE_SIZE or (found and not within_limit(found[-1], self.price_limit, self.price_mode)):
                break
        return offers

    async def _async_update_data(self) -> UrlaubData:
        search = self.search
        data = UrlaubData(updated=dt_util.utcnow())
        if search.date_to < dt_util.now().date().isoformat():
            data.errors["search"] = "Der Reisezeitraum liegt in der Vergangenheit."
            return data

        jobs: dict[str, Any] = {}
        providers = self.opts.get(CONF_PROVIDERS, DEFAULT_PROVIDERS)
        if PROVIDER_BILLA in providers:
            jobs[PROVIDER_BILLA] = self._search_billa(search)
        if self.opts.get(CONF_TIPS, True):
            jobs[urlaubstracker.SOURCE] = self._get(urlaubstracker.URL)
        results = await asyncio.gather(*jobs.values(), return_exceptions=True)

        offers: dict[str, Offer] = {}
        for name, result in zip(jobs, results):
            if isinstance(result, Exception):
                _LOGGER.warning("%s: %s", name, result)
                data.errors[name] = str(result) or type(result).__name__
                # keep the last good result of this source instead of showing nothing
                cached = (self._cache.get("last") or {}).get(name) or []
                if name == urlaubstracker.SOURCE:
                    data.tips = [Tip(**t) for t in cached]
                else:
                    offers.update({o.id: o for o in (Offer(**c) for c in cached)})
                continue
            if name == urlaubstracker.SOURCE:
                try:
                    data.tips = urlaubstracker.parse(result)
                except ValueError as err:
                    data.errors[name] = str(err)
                continue
            offers.update({o.id: o for o in result})

        if data.errors and len(data.errors) == len(jobs) and not offers and not data.tips:
            raise UpdateFailed("; ".join(f"{k}: {v}" for k, v in data.errors.items()))

        # only what was asked for and fits the price limit; cheapest first
        data.offers = sorted(
            (o for o in offers.values() if fits_search(o, search) and within_limit(o, self.price_limit, self.price_mode)),
            key=lambda o: o.price_per_person,
        )
        data.matches = [o.id for o in data.offers if self.is_match(o)]
        data.tip_matches = [t.id for t in data.tips if tip_matches(t, self.destinations)]

        last = self._cache.setdefault("last", {})
        for name in jobs:
            if name in data.errors:
                continue
            if name == urlaubstracker.SOURCE:
                last[name] = [t.as_dict() for t in data.tips]
            else:
                last[name] = [_stored(o) for o in data.offers if o.provider == name]
        await self._announce(data)
        await self._store.async_save(self._cache)
        return data

    # ---------------------------------------------------------------- alarm
    async def _announce(self, data: UrlaubData) -> None:
        """Tell the user about each matching offer and tip once."""
        announced: list[str] = self._cache.setdefault("announced", [])
        first_run = "announced_init" not in self._cache
        new_offers = [o for o in data.offers if o.id in data.matches and o.id not in announced]
        new_tips = [t for t in data.tips if t.id in data.tip_matches and t.id not in announced]
        for offer in new_offers:
            self.hass.bus.async_fire(EVENT_NEW_OFFER, offer.as_dict())
        for tip in new_tips:
            self.hass.bus.async_fire(EVENT_NEW_TIP, tip.as_dict())
        announced.extend(o.id for o in new_offers)
        announced.extend(t.id for t in new_tips)
        del announced[:-2000]
        self._cache["announced_init"] = True
        if not (new_offers or new_tips):
            return
        lines = [
            f"• {o.hotel} ({o.location or PROVIDER_NAMES.get(o.provider, o.provider)}): "
            f"{o.price_per_person:.0f} € p. P., {o.price_total:.0f} € gesamt, {o.nights} Nächte ab {_short(o.start_date)}"
            for o in new_offers[:8]
        ] + [f"• Tipp: {t.title}" for t in new_tips[:5]]
        more = len(new_offers) + len(new_tips) - len(lines)
        if more > 0:
            lines.append(f"… und {more} weitere")
        title = "UrlaubsAlarm: neue Angebote" if new_offers else "UrlaubsAlarm: neuer Tipp"
        message = "\n".join(lines)
        if first_run and len(new_offers) > 8:
            message = f"{len(new_offers)} passende Angebote gefunden. Die günstigsten:\n" + message
        await self._notify(title, message)

    async def _notify(self, title: str, message: str) -> None:
        """Send the alarm; a failing notification must not stop the search."""
        target = self.opts.get(CONF_NOTIFY_ENTITY)
        if target:
            try:
                await self.hass.services.async_call(
                    "notify", "send_message", {"entity_id": target, "title": title, "message": message}, blocking=True
                )
                return
            except HomeAssistantError as err:
                _LOGGER.warning("Benachrichtigung an %s fehlgeschlagen: %s", target, err)
        persistent_notification.async_create(self.hass, message, title=title, notification_id=f"{DOMAIN}_alarm")


def _stored(offer: Offer) -> dict:
    data = offer.as_dict()
    data.pop("id")
    data.pop("price_total")
    return data


def _short(iso: str | None) -> str:
    if not iso:
        return "?"
    y, m, d = iso.split("-")
    return f"{int(d)}.{int(m)}.{y}"
