"""Config and options flow for UrlaubsAlarm."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    AIRPORTS,
    BEACHES,
    BOARDS,
    CONF_ADULTS,
    CONF_AIRPORTS,
    CONF_BEACH,
    CONF_BOARDS,
    CONF_DATE_FROM,
    CONF_DATE_TO,
    CONF_DESTINATIONS,
    CONF_LUGGAGE,
    CONF_MEGA_DISCOUNT,
    CONF_MEGA_PER_DAY,
    CONF_MIN_STARS,
    CONF_NIGHTS_MAX,
    CONF_NIGHTS_MIN,
    CONF_NOTIFY_ENTITY,
    CONF_PRICE_LIMIT,
    CONF_PRICE_MODE,
    CONF_PROVIDERS,
    CONF_TIPS,
    CONF_TRANSFER,
    CONF_TRAVEL_TYPES,
    CONF_WIFI,
    DEFAULT_ADULTS,
    DEFAULT_AIRPORTS,
    DEFAULT_LUGGAGE,
    DEFAULT_NIGHTS,
    DEFAULT_MEGA_DISCOUNT,
    DEFAULT_MEGA_PER_DAY,
    DEFAULT_PRICE_MODE,
    DEFAULT_PROVIDERS,
    DEFAULT_TRANSFER,
    DOMAIN,
    PRICE_PER_PERSON,
    PRICE_TOTAL,
    PROVIDER_NAMES,
    TRAVEL_TYPES,
)


def _options(items: dict[str, str]) -> list[selector.SelectOptionDict]:
    return [selector.SelectOptionDict(value=k, label=v) for k, v in items.items()]


def _number(low: float, high: float, step: float = 1, unit: str | None = None) -> selector.NumberSelector:
    config = selector.NumberSelectorConfig(min=low, max=high, step=step, mode=selector.NumberSelectorMode.BOX)
    if unit:
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


def _schema(values: dict[str, Any]) -> vol.Schema:
    today = date.today()

    def default(key: str, fallback: Any = None) -> dict:
        value = values.get(key, fallback)
        return {"default": value} if value not in (None, "") else {}

    return vol.Schema(
        {
            vol.Required(CONF_PROVIDERS, **default(CONF_PROVIDERS, DEFAULT_PROVIDERS)): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=_options(PROVIDER_NAMES), multiple=True, mode=selector.SelectSelectorMode.LIST
                )
            ),
            vol.Required(CONF_TIPS, **default(CONF_TIPS, True)): selector.BooleanSelector(),
            vol.Required(CONF_ADULTS, **default(CONF_ADULTS, DEFAULT_ADULTS)): _number(1, 6),
            vol.Required(
                CONF_DATE_FROM, **default(CONF_DATE_FROM, (today + timedelta(days=14)).isoformat())
            ): selector.DateSelector(),
            vol.Required(
                CONF_DATE_TO, **default(CONF_DATE_TO, (today + timedelta(days=104)).isoformat())
            ): selector.DateSelector(),
            vol.Required(CONF_NIGHTS_MIN, **default(CONF_NIGHTS_MIN, DEFAULT_NIGHTS)): _number(1, 28),
            vol.Required(CONF_NIGHTS_MAX, **default(CONF_NIGHTS_MAX, DEFAULT_NIGHTS)): _number(1, 28),
            vol.Required(CONF_AIRPORTS, **default(CONF_AIRPORTS, DEFAULT_AIRPORTS)): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=_options(AIRPORTS), multiple=True, mode=selector.SelectSelectorMode.DROPDOWN
                )
            ),
            vol.Required(CONF_MIN_STARS, **default(CONF_MIN_STARS, 0)): _number(0, 5),
            vol.Optional(CONF_BOARDS, **default(CONF_BOARDS, [])): selector.SelectSelector(
                selector.SelectSelectorConfig(options=_options(BOARDS), multiple=True)
            ),
            vol.Required(CONF_WIFI, **default(CONF_WIFI, False)): selector.BooleanSelector(),
            vol.Required(CONF_BEACH, **default(CONF_BEACH, "egal")): selector.SelectSelector(
                selector.SelectSelectorConfig(options=_options(BEACHES), mode=selector.SelectSelectorMode.LIST)
            ),
            vol.Optional(CONF_TRAVEL_TYPES, **default(CONF_TRAVEL_TYPES, [])): selector.SelectSelector(
                selector.SelectSelectorConfig(options=_options(TRAVEL_TYPES), multiple=True)
            ),
            vol.Optional(CONF_PRICE_LIMIT, **default(CONF_PRICE_LIMIT)): _number(0, 50000, 10, "€"),
            vol.Required(CONF_PRICE_MODE, **default(CONF_PRICE_MODE, DEFAULT_PRICE_MODE)): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=_options({PRICE_PER_PERSON: "pro Person", PRICE_TOTAL: "für alle zusammen"}),
                    mode=selector.SelectSelectorMode.LIST,
                )
            ),
            vol.Optional(CONF_DESTINATIONS, **default(CONF_DESTINATIONS)): selector.TextSelector(),
            vol.Required(CONF_MEGA_PER_DAY, **default(CONF_MEGA_PER_DAY, DEFAULT_MEGA_PER_DAY)): _number(0, 500, 1, "€"),
            vol.Required(CONF_MEGA_DISCOUNT, **default(CONF_MEGA_DISCOUNT, DEFAULT_MEGA_DISCOUNT)): _number(0, 90, 1, "%"),
            vol.Required(CONF_LUGGAGE, **default(CONF_LUGGAGE, DEFAULT_LUGGAGE)): _number(0, 300, 1, "€"),
            vol.Required(CONF_TRANSFER, **default(CONF_TRANSFER, DEFAULT_TRANSFER)): _number(0, 2000, 5, "€"),
            vol.Optional(CONF_NOTIFY_ENTITY, **default(CONF_NOTIFY_ENTITY)): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="notify")
            ),
        }
    )


def _validate(user_input: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not user_input.get(CONF_PROVIDERS) and not user_input.get(CONF_TIPS):
        errors[CONF_PROVIDERS] = "no_providers"
    if str(user_input.get(CONF_DATE_TO, "")) <= str(user_input.get(CONF_DATE_FROM, "")):
        errors[CONF_DATE_TO] = "period"
    if float(user_input.get(CONF_NIGHTS_MAX) or 0) < float(user_input.get(CONF_NIGHTS_MIN) or 0):
        errors[CONF_NIGHTS_MAX] = "nights"
    if not user_input.get(CONF_AIRPORTS):
        errors[CONF_AIRPORTS] = "no_airports"
    return errors


def _normalize(user_input: dict[str, Any]) -> dict[str, Any]:
    """Whole numbers from the number boxes (they come as floats)."""
    data = dict(user_input)
    for key in (CONF_ADULTS, CONF_NIGHTS_MIN, CONF_NIGHTS_MAX, CONF_MIN_STARS, CONF_MEGA_PER_DAY, CONF_MEGA_DISCOUNT, CONF_LUGGAGE, CONF_TRANSFER):
        if data.get(key) is not None:
            data[key] = int(data[key])
    return data


class UrlaubsAlarmConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1
    MINOR_VERSION = 5  # added to the providers: 1.2 restplatzbörse.at, 1.3 HOFER REISEN and Lidl Reisen, 1.4 TUI, 1.5 Flug + Hotel

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                return self.async_create_entry(title="UrlaubsAlarm", data={}, options=_normalize(user_input))
        return self.async_show_form(step_id="user", data_schema=_schema(user_input or {}), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return UrlaubsAlarmOptionsFlow()


class UrlaubsAlarmOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                return self.async_create_entry(data=_normalize(user_input))
        values = user_input or dict(self.config_entry.options)
        return self.async_show_form(step_id="init", data_schema=_schema(values), errors=errors)
