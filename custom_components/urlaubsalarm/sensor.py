"""Sensors: bookable offers, the cheapest price and the deal tips."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import UrlaubsAlarmConfigEntry
from .const import AIRPORTS, BOARDS, DOMAIN, KINDS, PROVIDER_NAMES, TRAVEL_TYPES
from .coordinator import UrlaubsAlarmCoordinator

MAX_OFFERS_ATTR = 40  # per kind (tab of the card)
MAX_TIPS_ATTR = 20


async def async_setup_entry(
    hass: HomeAssistant,
    entry: UrlaubsAlarmConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [OfferCountSensor(coordinator), BestPriceSensor(coordinator), BestTotalSensor(coordinator), TipSensor(coordinator)]
    )


class _Base(CoordinatorEntity[UrlaubsAlarmCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: UrlaubsAlarmCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="UrlaubsAlarm",
            manufacturer="UrlaubsAlarm",
            entry_type=DeviceEntryType.SERVICE,
        )


def _offer(coordinator: UrlaubsAlarmCoordinator, offer, matches: set[str]) -> dict:
    return {
        **offer.as_dict(),
        "provider": PROVIDER_NAMES.get(offer.provider, offer.provider),
        "match": offer.id in matches,
    }


class OfferCountSensor(_Base):
    _attr_icon = "mdi:airplane-takeoff"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "Angebote"
    # the full list is for the dashboard card only, keep it out of the database
    _unrecorded_attributes = frozenset({"offers", "search", "mega"})

    def __init__(self, coordinator: UrlaubsAlarmCoordinator) -> None:
        super().__init__(coordinator, "offers")

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data.offers)

    @property
    def extra_state_attributes(self) -> dict:
        data = self.coordinator.data
        search = self.coordinator.search
        matches = set(data.matches)
        return {
            "matches": len(matches),
            "errors": data.errors,
            "updated": data.updated.isoformat() if data.updated else None,
            "search": {
                "adults": search.adults,
                "date_from": search.date_from,
                "date_to": search.date_to,
                "nights_min": search.nights_min,
                "nights_max": search.nights_max,
                "airports": [AIRPORTS.get(a, a) for a in search.airports],
                "min_stars": search.min_stars,
                "boards": [BOARDS.get(b, b) for b in search.boards],
                "wifi": search.wifi,
                "beach": search.beach,
                "price_limit": self.coordinator.price_limit,
                "price_mode": self.coordinator.price_mode,
                "destinations": self.coordinator.destinations,
                "places": data.places,
                "travel_types": [TRAVEL_TYPES.get(t, t) for t in search.travel_types],
                "mega_per_day": self.coordinator.mega_per_day,
                "mega_discount": self.coordinator.mega_discount,
                "luggage": search.luggage,
                "transfer": search.transfer,
            },
            "mega": data.mega,
            "offers": [
                _offer(self.coordinator, o, matches)
                for kind in KINDS
                for o in [o for o in data.offers if o.kind == kind][:MAX_OFFERS_ATTR]
            ],
        }


class BestPriceSensor(_Base):
    _attr_icon = "mdi:cash-check"
    _attr_native_unit_of_measurement = "€"
    _attr_suggested_display_precision = 0
    _price = "price_per_person"

    def __init__(self, coordinator: UrlaubsAlarmCoordinator, key: str = "best_price") -> None:
        super().__init__(coordinator, key)

    @property
    def native_value(self) -> float | None:
        offers = self.coordinator.data.offers
        return getattr(offers[0], self._price) if offers else None

    @property
    def extra_state_attributes(self) -> dict:
        offers = self.coordinator.data.offers
        if not offers:
            return {}
        best = offers[0]
        return {
            "hotel": best.hotel,
            "location": best.location,
            "provider": PROVIDER_NAMES.get(best.provider, best.provider),
            "start_date": best.start_date,
            "nights": best.nights,
            "board": best.board,
            "departure": best.departure,
            "price_per_person": best.price_per_person,
            "price_total": best.price_total,
            "url": best.url,
        }


class BestTotalSensor(BestPriceSensor):
    _attr_icon = "mdi:account-group"
    _price = "price_total"

    def __init__(self, coordinator: UrlaubsAlarmCoordinator) -> None:
        super().__init__(coordinator, "best_total")


class TipSensor(_Base):
    _attr_icon = "mdi:lightbulb-on-outline"
    _attr_native_unit_of_measurement = "Tipps"
    _unrecorded_attributes = frozenset({"tips"})

    def __init__(self, coordinator: UrlaubsAlarmCoordinator) -> None:
        super().__init__(coordinator, "tips")

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data.tips)

    @property
    def extra_state_attributes(self) -> dict:
        data = self.coordinator.data
        matches = set(data.tip_matches)
        return {
            "matches": len(matches),
            "tips": [{**t.as_dict(), "match": t.id in matches} for t in data.tips[:MAX_TIPS_ATTR]],
        }
