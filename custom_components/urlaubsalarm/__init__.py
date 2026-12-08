"""UrlaubsAlarm: bookable package holidays from Austrian travel shops in Home Assistant."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
import homeassistant.helpers.config_validation as cv

from .const import CONF_PROVIDERS, DOMAIN, PROVIDER_HOFER, PROVIDER_LIDL, PROVIDER_FLIGHT_HOTEL, PROVIDER_RESTPLATZBOERSE, PROVIDER_TUI, SERVICE_REFRESH, STATIC_URL
from .coordinator import UrlaubsAlarmCoordinator

PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type UrlaubsAlarmConfigEntry = ConfigEntry[UrlaubsAlarmCoordinator]

FRONTEND_DIR = Path(__file__).parent / "frontend"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    async def refresh(call: ServiceCall) -> None:
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            await entry.runtime_data.async_request_refresh()

    hass.services.async_register(DOMAIN, SERVICE_REFRESH, refresh)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Older entries: switch on the providers that came since."""
    if entry.version > 1:
        return False
    added = {2: [PROVIDER_RESTPLATZBOERSE], 3: [PROVIDER_HOFER, PROVIDER_LIDL], 4: [PROVIDER_TUI], 5: [PROVIDER_FLIGHT_HOTEL]}
    for minor, new in added.items():
        if entry.minor_version >= minor:
            continue
        options = dict(entry.options)
        providers = list(options.get(CONF_PROVIDERS) or [])
        if providers:
            options[CONF_PROVIDERS] = providers + [p for p in new if p not in providers]
        hass.config_entries.async_update_entry(entry, options=options, minor_version=minor)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: UrlaubsAlarmConfigEntry) -> bool:
    coordinator = UrlaubsAlarmCoordinator(hass, entry)
    await coordinator.async_load_cache()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await _async_register_card(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: UrlaubsAlarmConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: UrlaubsAlarmConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def _async_register_card(hass: HomeAssistant) -> None:
    """Dashboard card 'custom:urlaubsalarm-card', loaded on every page: no resource to add by hand."""
    if hass.data.get(f"{DOMAIN}_card"):
        return
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(FRONTEND_DIR), cache_headers=False)]
    )
    card = await hass.async_add_executor_job((FRONTEND_DIR / "urlaubsalarm-card.js").stat)
    frontend.add_extra_js_url(hass, f"{STATIC_URL}/urlaubsalarm-card.js?v={card.st_mtime_ns}")
    hass.data[f"{DOMAIN}_card"] = True
