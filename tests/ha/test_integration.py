"""Integration test inside a real Home Assistant core (pytest-homeassistant-custom-component)."""

from pathlib import Path

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.urlaubsalarm.const import DOMAIN, EVENT_MEGA_DEAL, EVENT_NEW_OFFER
from custom_components.urlaubsalarm import weather
from custom_components.urlaubsalarm.sources import hofer, lidl, restplatzboerse, ryanair, urlaubstracker
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

FIXTURES = Path(__file__).parents[1] / "fixtures"

OPTIONS = {
    "providers": ["billa"],
    "tips": True,
    "adults": 4,
    "date_from": "2027-07-01",
    "date_to": "2027-08-31",
    "nights_min": 7,
    "nights_max": 7,
    "airports": ["VIE", "GRZ"],
    "min_stars": 4,
    "boards": ["hp", "ai"],
    "wifi": True,
    "beach": "nah",
    "price_limit": 700,
    "price_mode": "per_person",
    "destinations": "Türkei",
}


@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations):
    yield


@pytest.fixture
def mock_pages(aioclient_mock):
    # every BILLA page request gets the saved first page (60 results, so page 2 is asked too)
    aioclient_mock.get(
        "https://www.billareisen.at/Pauschalreisen/Angebote.html",
        text=(FIXTURES / "billa_suche.html").read_text(encoding="utf-8"),
    )
    rpb = (FIXTURES / "restplatzboerse_suche.json").read_text(encoding="utf-8")
    tui = (FIXTURES / "tui_suche.json").read_text(encoding="utf-8")

    hotels = (FIXTURES / "flughotel_hotels.json").read_text(encoding="utf-8")

    async def rpb_or_tui(method, url, data):  # same address: TUI with its tour operator codes, hotels only
        data = data or {}
        if data.get("TravelType") == "Accommodation":
            return AiohttpClientMockResponse(method, url, text=hotels)
        return AiohttpClientMockResponse(method, url, text=tui if data.get("TourOperatorCodes") else rpb)

    aioclient_mock.post(restplatzboerse.URL, side_effect=rpb_or_tui)
    aioclient_mock.post(hofer.URL, text=(FIXTURES / "hofer_suche.json").read_text(encoding="utf-8"))
    aioclient_mock.get(lidl.URL, text=(FIXTURES / "lidl_suche.json").read_text(encoding="utf-8"))
    aioclient_mock.get(ryanair.AIRPORTS_URL, text=(FIXTURES / "ryanair_airports.json").read_text(encoding="utf-8"))
    aioclient_mock.get(ryanair.FARES_URL, text=(FIXTURES / "ryanair_fares.json").read_text(encoding="utf-8"))
    aioclient_mock.get(urlaubstracker.URL, text=(FIXTURES / "urlaubstracker_feed.xml").read_text(encoding="utf-8"))
    # beach weather of the mega deals: warm and dry everywhere
    aioclient_mock.get(weather.GEOCODE_URL, text='{"results": [{"country": "Türkei", "latitude": 36.77, "longitude": 31.39}]}')
    warm = '{"daily": {"temperature_2m_max": [30, 31, 32], "precipitation_sum": [0, 0, 0]}}'
    aioclient_mock.get(weather.FORECAST_URL, text=warm)
    aioclient_mock.get(weather.ARCHIVE_URL, text=warm)
    return aioclient_mock


async def test_config_flow(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM
    bad = {**OPTIONS, "date_to": "2027-06-01"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], bad)
    assert result["errors"] == {"date_to": "period"}


async def test_setup_sensors_and_alarm(hass: HomeAssistant, mock_pages) -> None:
    events = []
    hass.bus.async_listen(EVENT_NEW_OFFER, lambda e: events.append(e))
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=OPTIONS)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    offers = [s for s in hass.states.async_all("sensor") if "offers" in s.attributes]
    assert len(offers) == 1
    state = offers[0]
    # price limit 700 p. P.: only the cheapest few of the page are kept
    listed = state.attributes["offers"]
    assert int(state.state) == len(listed) > 0
    assert all(o["price_per_person"] <= 700 for o in listed)
    assert state.attributes["search"]["adults"] == 4
    # 'Türkei' wished and within the limit: alarm once per offer
    assert len(events) == state.attributes["matches"] > 0

    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert len(events) == state.attributes["matches"]  # not announced twice


async def test_mega_deals_whatever_the_filters(hass: HomeAssistant, mock_pages) -> None:
    mega = []
    hass.bus.async_listen(EVENT_MEGA_DEAL, lambda e: mega.append(e))
    # only city trips wished, price limit far below everything: the banner still shows the cheap deals
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={**OPTIONS, "travel_types": ["ski"], "price_limit": 10})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = next(s for s in hass.states.async_all("sensor") if "offers" in s.attributes)
    assert int(state.state) == 0
    assert state.attributes["mega"] and len(mega) == len(state.attributes["mega"])
    assert all(m["reason"] for m in state.attributes["mega"])
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert len(mega) == len(state.attributes["mega"])  # announced once


async def test_old_entry_gets_the_new_providers(hass: HomeAssistant, mock_pages) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={**OPTIONS, "beach": "direkt"}, version=1, minor_version=1)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.minor_version == 5
    assert entry.options["providers"] == ["billa", "restplatzboerse", "hofer", "lidl", "tui", "flughotel"]
    state = next(s for s in hass.states.async_all("sensor") if "offers" in s.attributes)
    names = {o["provider"] for o in state.attributes["offers"]}
    assert {"restplatzbörse.at", "HOFER REISEN"} <= names
    assert "Lidl Reisen" not in names  # Lidl cannot promise 'direkt am Strand'
    assert not state.attributes.get("errors")


async def test_lidl_offers_in_home_assistant(hass: HomeAssistant, mock_pages) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={**OPTIONS, "providers": ["lidl"]}, version=1, minor_version=3)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = next(s for s in hass.states.async_all("sensor") if "offers" in s.attributes)
    assert {o["provider"] for o in state.attributes["offers"]} == {"Lidl Reisen"}
    assert not state.attributes.get("errors")


async def test_tui_offers_in_home_assistant(hass: HomeAssistant, mock_pages) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, data={}, options={**OPTIONS, "providers": ["tui"], "boards": ["hp"], "price_limit": 2000},
        version=1, minor_version=4,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = next(s for s in hass.states.async_all("sensor") if "offers" in s.attributes)
    assert state.attributes["offers"]
    assert {o["provider"] for o in state.attributes["offers"]} == {"TUI (über restplatzbörse.at)"}
    assert not state.attributes.get("errors")


async def test_flight_hotel_in_home_assistant(hass: HomeAssistant, mock_pages) -> None:
    options = {
        **OPTIONS, "providers": ["flughotel"], "tips": False, "date_from": "2027-06-01", "date_to": "2027-06-30",
        "min_stars": 0, "boards": [], "wifi": False, "beach": "egal", "price_limit": None, "luggage": 30, "transfer": 60,
    }
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options, version=1, minor_version=5)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = next(s for s in hass.states.async_all("sensor") if "offers" in s.attributes)
    assert not state.attributes.get("errors")
    offers = state.attributes["offers"]
    assert offers and {o["kind"] for o in offers} == {"flughotel"}
    o = offers[0]
    assert o["luggage"] == 30 * 2 * 4 and o["transfer"] == 60 and o["flight"]["destination"] == "DBV"
    assert state.attributes["search"]["luggage"] == 30
