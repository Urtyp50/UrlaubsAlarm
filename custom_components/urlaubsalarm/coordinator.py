"""Run the searches, keep what fits, and announce new offers and tips once."""

from __future__ import annotations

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
    CONF_MEGA_DISCOUNT,
    CONF_MEGA_PER_DAY,
    CONF_NOTIFY_ENTITY,
    CONF_PRICE_LIMIT,
    CONF_PRICE_MODE,
    CONF_PROVIDERS,
    CONF_TIPS,
    DEFAULT_MEGA_DISCOUNT,
    DEFAULT_MEGA_PER_DAY,
    DEFAULT_PRICE_MODE,
    DEFAULT_PROVIDERS,
    DOMAIN,
    EVENT_NEW_OFFER,
    EVENT_MEGA_DEAL,
    EVENT_NEW_TIP,
    PROVIDER_NAMES,
    REQUEST_TIMEOUT,
    STORAGE_KEY,
    STORAGE_VERSION,
    UPDATE_INTERVAL,
    USER_AGENT,
)
from . import engine
from .places import alarm_names
from .models import Offer, Search, Tip, is_match, split_list, tip_matches

_LOGGER = logging.getLogger(__name__)


@dataclass
class UrlaubData:
    offers: list[Offer] = field(default_factory=list)
    tips: list[Tip] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)
    updated: datetime | None = None
    matches: list[str] = field(default_factory=list)
    tip_matches: list[str] = field(default_factory=list)
    mega: list[dict] = field(default_factory=list)  # engine.mega_dict, whatever the filters
    places: list[dict] = field(default_factory=list)  # what each wished destination was resolved to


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

    def _int_opt(self, key: str, default: int) -> int | None:
        value = self.opts.get(key, default)
        return int(value) if value else None  # 0 = off

    @property
    def mega_per_day(self) -> int | None:
        return self._int_opt(CONF_MEGA_PER_DAY, DEFAULT_MEGA_PER_DAY)

    @property
    def mega_discount(self) -> int | None:
        return self._int_opt(CONF_MEGA_DISCOUNT, DEFAULT_MEGA_DISCOUNT)

    def is_match(self, offer: Offer) -> bool:
        return is_match(offer, alarm_names(self.destinations), self.price_limit, self.price_mode)

    async def async_load_cache(self) -> None:
        self._cache = await self._store.async_load() or {}

    # ---------------------------------------------------------------- fetching
    async def _fetch(self, url: str, *, json_body: dict | None = None, headers: dict | None = None) -> str:
        """GET, or POST with a JSON body: the `fetch` of engine.run."""
        all_headers = {"User-Agent": USER_AGENT, "Accept-Language": "de-AT,de;q=0.9", **(headers or {})}
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
        if json_body is None:
            request = self._session.get(url, headers=all_headers, timeout=timeout)
        else:
            request = self._session.post(url, json=json_body, headers=all_headers, timeout=timeout)
        async with request as resp:
            resp.raise_for_status()
            return await resp.text()

    async def _async_update_data(self) -> UrlaubData:
        search = self.search
        data = UrlaubData(updated=dt_util.utcnow())
        if search.date_to < dt_util.now().date().isoformat():
            data.errors["search"] = "Der Reisezeitraum liegt in der Vergangenheit."
            return data

        providers = [p for p in self.opts.get(CONF_PROVIDERS, DEFAULT_PROVIDERS) if p in engine.PROVIDERS]
        tips = bool(self.opts.get(CONF_TIPS, True))
        result = await engine.run(self._fetch, search, providers, tips, self.price_limit, self.price_mode)
        if not result.offers and result.tips is None and result.errors:
            raise UpdateFailed("; ".join(f"{engine.source_name(k)}: {v}" for k, v in result.errors.items()))

        # a provider that failed keeps its last result of the same search instead of showing nothing
        key = repr(search)
        last = self._cache.get("last") or {}
        if last.get("key") != key:
            last = {"key": key}
        offers: list[Offer] = []
        for name in providers:
            if name in result.offers:
                offers += result.offers[name]
            else:
                offers += [Offer(**c) for c in last.get(name) or []]
        all_tips = result.tips if result.tips is not None else [Tip(**t) for t in last.get(engine.TIPS) or []]
        data.tips = engine.select_tips(all_tips, search.travel_types)
        data.mega = await engine.mega_deals(
            self._fetch, offers, all_tips, self.mega_per_day, self.mega_discount, dt_util.now().date()
        )
        data.errors = {engine.source_name(k): v for k, v in result.errors.items()}
        data.places = result.places

        data.offers = engine.select(offers, search, self.price_limit, self.price_mode)
        data.matches = [o.id for o in data.offers if self.is_match(o)]
        data.tip_matches = [t.id for t in data.tips if tip_matches(t, alarm_names(self.destinations))]

        for name in result.offers:
            last[name] = [_stored(o) for o in result.offers[name]]  # unfiltered: the mega deals need them too
        if result.tips is not None:
            last[engine.TIPS] = [_stored(t) for t in result.tips]
        self._cache["last"] = last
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
        new_mega = [m for m in data.mega if "mega:" + m["id"] not in announced]
        for deal in new_mega:
            self.hass.bus.async_fire(EVENT_MEGA_DEAL, deal)
        announced.extend("mega:" + m["id"] for m in new_mega)
        if new_mega:
            await self._notify(
                "UrlaubsAlarm: Mega-Deal",
                "\n".join(f"🔥 {m.get('hotel') or m.get('title')} ({m['reason']})" for m in new_mega[:5]),
                "mega",
            )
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
            f"• {'✈️ Flug + Hotel: ' if o.flight else ''}{o.hotel} ({o.location or PROVIDER_NAMES.get(o.provider, o.provider)}): "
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

    async def _notify(self, title: str, message: str, kind: str = "alarm") -> None:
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
        persistent_notification.async_create(self.hass, message, title=title, notification_id=f"{DOMAIN}_{kind}")


def _stored(item: Offer | Tip) -> dict:
    """Only the fields of the dataclass, so Offer(**data) / Tip(**data) works again."""
    return {k: v for k, v in item.as_dict().items() if k not in ("id", "price_total", "types", "price_per_day")}


def _short(iso: str | None) -> str:
    if not iso:
        return "?"
    y, m, d = iso.split("-")
    return f"{int(d)}.{int(m)}.{y}"
