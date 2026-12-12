"""Readers against saved pages (Dec 2026): no network."""

import asyncio
from urllib.parse import parse_qs, urlparse

from conftest import FIXTURES
from urlaubsalarm.models import Offer, Search, Tip, fits_search, is_match, parse_date, parse_price, tip_matches, within_limit
import json

import pytest

from urlaubsalarm.models import board_code, mega_reason, offer_types, tip_types
from urlaubsalarm import engine
from urlaubsalarm.sources import billa, hofer, lidl, restplatzboerse, urlaubstracker

def _run(coro):
    """Run a coroutine on its own loop. Not asyncio.run: that leaves the process without an event loop,
    and the Home Assistant tests that follow in the same run need one."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


SEARCH = Search(
    date_from="2027-07-01", date_to="2027-08-31", adults=4, nights_min=7, nights_max=7,
    airports=["VIE", "GRZ"], min_stars=4, boards=["hp", "ai"], wifi=True, beach="nah",
)


def _billa():
    return billa.parse((FIXTURES / "billa_suche.html").read_text(encoding="utf-8"), 4)


def test_billa_search_url_carries_every_filter():
    q = parse_qs(urlparse(billa.search_url(SEARCH, page=1)).query)
    assert q["psdf"] == ["2027-07-01"] and q["pedf"] == ["2027-08-31"]
    assert q["pnnfl"] == ["7"] and q["pnnfh"] == ["7"]
    assert q["psbbr"] == ["pna=4&pnc=0"]  # 4 adults
    assert q["pdaf"] == ["VIE,GRZ"] and q["phcf"] == ["4"] and q["pbtf"] == ["hp,ai"]
    assert q["pgt"] == ["wlan,atbeach"] and q["ppn"] == ["1"]


def test_billa_search_url_without_filters():
    q = parse_qs(urlparse(billa.search_url(Search(date_from="2027-07-01", date_to="2027-08-31"))).query)
    assert not {"phcf", "pbtf", "pgt", "ppn"} & q.keys()


def test_billa_offers():
    offers = _billa()
    assert len(offers) == 60
    first = offers[0]
    assert first.hotel == "Incekum Su"
    assert first.location == "Türkei, Türkische Riviera, Avsallar-Incekum"
    assert first.price_per_person == 667 and first.price_total == 2668 and first.adults == 4
    assert (first.stars, first.nights, first.start_date) == (4.0, 7, "2027-07-01")
    assert first.board == "Alles Inklusive" and first.departure == "Wien"
    assert first.wifi and first.beach == "direkt"
    assert first.discount_percent == 15 and first.regular_price == 787
    assert first.url.startswith("https://www.billareisen.at/Reisen/") and "pna%3D4" in first.url
    assert first.image.startswith("https://")


def test_billa_offers_fit_the_search():
    offers = _billa()
    assert all(o.departure in ("Wien", "Graz") for o in offers)
    assert all(o.board.startswith(("Halbpension", "Alles Inklusive")) for o in offers)
    assert all(o.wifi and o.stars >= 4 for o in offers)
    assert all(fits_search(o, SEARCH) for o in offers)
    assert [o.price_per_person for o in offers] == sorted(o.price_per_person for o in offers)


def test_billa_page_without_results_list_is_an_error():
    try:
        billa.parse("<html><body>Wartungsarbeiten</body></html>", 4)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_billa_empty_result_is_fine():
    assert billa.parse('<div class="ITS_MOD_hotellist"></div>', 4) == []


RPB_SEARCH = Search(
    date_from="2027-07-01", date_to="2027-08-31", adults=4, nights_min=7, nights_max=7,
    airports=["VIE", "GRZ"], min_stars=4, boards=["hp"], wifi=True, beach="direkt",
)


def _rpb():
    return restplatzboerse.parse(json.loads((FIXTURES / "restplatzboerse_suche.json").read_text(encoding="utf-8")), RPB_SEARCH)


def test_restplatzboerse_request_carries_every_filter():
    body = restplatzboerse.request_body(Search(**{**RPB_SEARCH.__dict__, "boards": ["ai", "hp"]}))
    assert body["Adults"] == 4 and body["Children"] == []
    assert (body["MinDuration"], body["MaxDuration"]) == (7, 7)
    assert (body["StartDate"], body["EndDate"]) == ("2027-07-01", "2027-08-31")
    assert body["DepartureAirport"] == ["VIE", "GRZ"] and body["SortOrder"] == "Price"
    assert body["HotelCategory"] == 4 and body["BoardTypes"] == ["HalfBoard"]  # the lowest wished board
    assert body["HotelAttributes"] == ["free_wlan", "direct_beach_access"] and body["RegionGroups"]
    plain = restplatzboerse.request_body(Search(date_from="2027-07-01", date_to="2027-08-31"))
    assert not {"HotelCategory", "BoardTypes", "HotelAttributes"} & plain.keys()
    assert restplatzboerse.page_url(1) == restplatzboerse.URL and restplatzboerse.page_url(2).endswith("?page=2")


def test_restplatzboerse_offers():
    offers, more = _rpb()
    assert more and len(offers) == 50
    first = min(offers, key=lambda o: o.price_per_person)
    assert first.hotel.startswith("Club Aqua Plaza") and first.price_total == pytest.approx(2408, abs=1)
    assert first.adults == 4 and first.nights == 7 and first.start_date >= "2027-07-01"
    assert first.url.startswith("https://www.restplatzboerse.at/") and "adult=4" in first.url
    assert all(o.provider == "restplatzboerse" and o.stars >= 4 for o in offers)
    assert all(board_code(o.board) in ("hp", "vp", "ai") for o in offers)
    assert all(o.wifi and o.beach == "direkt" for o in offers)


TUI_SEARCH = Search(**{**RPB_SEARCH.__dict__, "beach": "nah"})


def _tui():
    data = json.loads((FIXTURES / "tui_suche.json").read_text(encoding="utf-8"))
    return restplatzboerse.parse(data, TUI_SEARCH, "tui")


def test_tui_asks_restplatzboerse_for_tui_only():
    assert restplatzboerse.request_body(TUI_SEARCH, restplatzboerse.TUI_OPERATORS)["TourOperatorCodes"] == ["TUID", "XTUI"]
    assert "TourOperatorCodes" not in restplatzboerse.request_body(TUI_SEARCH)


def test_tui_offers():
    offers, more = _tui()
    assert not more and len(offers) == 39
    assert all(o.provider == "tui" for o in offers)
    # the site's board filter means "at least": the engine keeps only half board here
    assert len(engine.select(offers, TUI_SEARCH, None, "per_person")) == 33
    cheapest = min(offers, key=lambda o: o.price_total)
    assert cheapest.hotel == "Sira Resort" and cheapest.price_total == 3668 and cheapest.adults == 4
    assert cheapest.url.startswith("https://www.restplatzboerse.at/hotel/") and "adult=4" in cheapest.url
    assert engine.source_name("tui") == "TUI (über restplatzbörse.at)"


def test_tui_package_found_twice_is_shown_once():
    tui_offers, _ = _tui()
    same, other = tui_offers[0], tui_offers[1]
    cheaper = Offer(**{**other.__dict__, "provider": "restplatzboerse", "price_per_person": other.price_per_person - 50})
    general = [Offer(**{**same.__dict__, "provider": "restplatzboerse"}), cheaper]
    asked = []

    async def fetch(url, json_body=None, headers=None):
        asked.append(json_body.get("TourOperatorCodes"))
        offers = tui_offers if json_body.get("TourOperatorCodes") else general
        return json.dumps({"Offers": [_raw(o) for o in offers]})

    result = _run(engine.run(fetch, TUI_SEARCH, ["restplatzboerse", "tui"], False, None, "per_person", pause=0))
    assert sorted(map(str, asked)) == ["None", "['TUID', 'XTUI']"]
    assert len(result.offers["tui"]) == 39
    # the same TUI package goes, another operator's cheaper offer for the same hotel stays
    assert [o.price_total for o in result.offers["restplatzboerse"]] == [cheaper.price_total]


def _raw(o: Offer) -> dict:
    """An offer back in the site's format, for the engine test."""
    hotel_url = o.url.split("restplatzboerse.at")[1].split("?")[0]
    ddate = parse_qs(urlparse(o.url).query)["ddate"][0]
    return {
        "Hotel": {"Name": o.hotel, "URL": hotel_url, "Category": o.stars},
        "Pricing": {"Total": {"Amount": o.price_total}},
        "PackageOffer": {"StartDate": ddate, "EndDate": parse_qs(urlparse(o.url).query)["rdate"][0],
                         "BetweenDeparturesDuration": o.nights, "Board": "HalfBoard",
                         "Flight": {"OutboundFlight": {"AirportCode": "VIE"}}},
        "PopularAttributes": ["W-Lan", "Strand"],
    }


def test_restplatzboerse_board_names():
    assert restplatzboerse._board("SelfCatering") == "Selbstverpflegung"
    assert restplatzboerse._board("AllInclusivePlus") == "All inclusive plus"


def test_restplatzboerse_unexpected_answer_is_an_error():
    with pytest.raises(ValueError):
        restplatzboerse.parse({"error": "Missing search parameters!"}, RPB_SEARCH)
    assert restplatzboerse.parse({"Offers": []}, RPB_SEARCH) == ([], False)


def test_restplatzboerse_empty_list_means_no_hotels():
    # the site answers [] when no hotel lies in the map area (e.g. around a small airport)
    assert restplatzboerse.parse([], RPB_SEARCH) == ([], False)


def test_board_codes():
    assert board_code("Alles Inklusive") == "ai" and board_code("All inclusive plus") == "ai"
    assert board_code("Halbpension") == "hp" and board_code("Vollpension") == "vp"
    assert board_code("Frühstück") == "fs" and board_code(None) is None


def test_urlaubstracker_tips():
    tips = urlaubstracker.parse((FIXTURES / "urlaubstracker_feed.xml").read_text(encoding="utf-8"))
    assert len(tips) == 9
    assert tips[0].url == "https://www.urlaubstracker.at/reisen/riu-sri-lanka/"
    assert tips[0].price == 1896 and tips[0].published == "2026-12-07"
    assert "Sri Lanka" in tips[0].categories
    assert "&#038;" not in "".join(t.title for t in tips)


def _offer(**kw) -> Offer:
    base = dict(provider="billa", hotel="Hotel Sol", price_per_person=800, adults=4, url="https://x/h",
                location="Griechenland, Kreta, Chersonissos", stars=4, nights=7, start_date="2027-07-10")
    return Offer(**{**base, **kw})


def test_price_limit_per_person_or_total():
    offer = _offer()  # 800 p. P., 3200 total
    assert within_limit(offer, 800, "per_person") and not within_limit(offer, 799, "per_person")
    assert within_limit(offer, 3200, "total") and not within_limit(offer, 3000, "total")
    assert within_limit(offer, None, "total")


def test_alarm_rules():
    offer = _offer()
    assert not is_match(offer, [], None, "per_person")  # nothing wished: list only
    assert is_match(offer, ["kreta"], None, "per_person")
    assert is_match(offer, ["Rotes Meer", "Kreta"], 900, "per_person")
    assert not is_match(offer, ["Kreta"], 700, "per_person")
    assert not is_match(offer, ["Mallorca"], 900, "per_person")
    assert is_match(offer, [], 3500, "total")
    assert is_match(_offer(location="Türkei, Türkische Riviera"), ["Turkei"], None, "per_person")


def test_fits_search_checks_again():
    search = Search(date_from="2027-07-01", date_to="2027-08-31", min_stars=4, wifi=True, beach="direkt")
    assert not fits_search(_offer(stars=3, wifi=True, beach="direkt"), search)
    assert not fits_search(_offer(wifi=False, beach="direkt"), search)
    assert not fits_search(_offer(wifi=True, beach="nah"), search)
    assert not fits_search(_offer(wifi=True, beach="direkt", start_date="2027-09-05"), search)
    assert fits_search(_offer(wifi=True, beach="direkt"), search)


def test_tip_alarm_needs_a_destination():
    tip = Tip(source="urlaubstracker", title="Zypern-Schnapper: 8 Tage nur 203 €", url="https://x")
    assert tip_matches(tip, ["Zypern"]) and not tip_matches(tip, []) and not tip_matches(tip, ["Kreta"])


def test_search_from_options():
    s = Search.from_options({"date_from": "2027-07-01", "date_to": "2027-08-31", "nights_min": 10, "nights_max": 7, "beach": "egal"})
    assert s.adults == 4 and s.nights_max == 10 and s.beach == "" and s.airports == ["VIE"]


def test_helpers():
    assert parse_price("€ 1.274,-") == 1274 and parse_price("520,50") == 520.5
    assert parse_date("ab 1.7.2027") == "2027-07-01" and parse_date("Mi, 22.09.27") == "2027-09-22"
    assert parse_date("31.2.2027") is None


def _tip(title, categories=(), price=None):
    return Tip(source="urlaubstracker", title=title, url="https://www.urlaubstracker.at/x/", price=price, categories=list(categories))


def _pkg(**kw):
    base = dict(provider="billa", hotel="Hotel", price_per_person=600, adults=4, url="https://www.billareisen.at/Reisen/x",
                location="Türkei, Türkische Riviera, Side", nights=7, start_date="2027-07-01")
    return Offer(**{**base, **kw})


def test_travel_types():
    assert offer_types(_pkg()) == ["bade"]
    assert offer_types(_pkg(location="Thailand, Phuket", beach="direkt")) == ["fern", "bade"]
    assert offer_types(_pkg(location="Italien, Rom", hotel="Hotel Centrale")) == ["stadt", "bade"]
    assert offer_types(_pkg(location="Spanien, Barcelona", beach="nah")) == ["bade"]  # beach hotel, no city trip
    assert tip_types(_tip("Festival of Lights in Amsterdam: 3 Tage im tollen Hotel für nur 72€", ["Städtetrips"])) == ["stadt", "kultur"]
    assert tip_types(_tip("13 Tage Sri Lanka, All Inclusive", ["Fernreise"])) == ["fern", "bade"]
    assert tip_types(_tip("Skiurlaub in Tirol: 4 Tage mit Skipass")) == ["ski"]
    assert tip_types(_tip("Gutschein für irgendwas")) == []


def test_travel_type_filter():
    search = Search(date_from="2027-07-01", date_to="2027-08-31", travel_types=["stadt"])
    assert not fits_search(_pkg(), search)
    assert fits_search(_pkg(location="Italien, Rom"), search)
    tips = [_tip("3 Tage Rom mit Flug"), _tip("8 Tage Kreta am Strand")]
    assert [t.title for t in engine.select_tips(tips, ["stadt"])] == ["3 Tage Rom mit Flug"]
    assert len(engine.select_tips(tips, [])) == 2


def test_mega_deals_ignore_the_filters():
    cheap = _tip("Zypern: 8 Tage im Top-Apartment & Flug nur 203 €", price=203)
    assert cheap.days == 8 and cheap.price_per_day == 25.38
    assert mega_reason(cheap, 40, 40) == "25 € pro Tag"
    assert mega_reason(_tip("Mykonos-Schnapper: 8 Tage nur 419 €", price=419), 40, 40) == "Schnapper"
    assert mega_reason(_tip("Mykonos-Schnapper: 8 Tage nur 419 €", price=419), 0, 0) is None  # switched off
    assert mega_reason(_pkg(discount_percent=45), 40, 40) == "−45 %"
    assert mega_reason(_pkg(price_per_person=280), 40, 40) == "35 € pro Tag"  # 7 nights = 8 days
    assert mega_reason(_pkg(), 40, 40) is None
    deals = engine.mega([_pkg(), _pkg(price_per_person=280)], [cheap, cheap], 40, 40)
    assert [d[0].price_per_day for d in deals] == [25.38, 35.0]  # cheapest per day first, each once
    as_dict = engine.mega_dict(*deals[1])
    assert as_dict["kind"] == "offer" and as_dict["provider"] == "BILLA Reisen / PENNY Reisen" and as_dict["types"] == ["bade"]


def test_weather_addresses_and_rules():
    from datetime import date
    from urlaubsalarm import weather

    assert weather.is_beach_holiday(["bade"]) and weather.is_beach_holiday(["fern", "bade"])
    assert not weather.is_beach_holiday(["stadt", "bade"]) and not weather.is_beach_holiday(["ski"])
    assert weather.place_names("Türkei, Türkische Riviera, Side") == ["Side", "Türkische Riviera", "Türkei"]
    hits = {"results": [{"country": "Italien", "latitude": 1, "longitude": 2}, {"country": "Türkei", "latitude": 36.77, "longitude": 31.39}]}
    assert weather.parse_geocode(hits, "Turkei") == (36.77, 31.39)  # case and accents do not matter
    assert weather.parse_geocode(hits, "Kroatien") is None
    today = date(2026, 12, 12)
    url, source = weather.weather_url(36.77, 31.39, date(2026, 12, 20), date(2027, 1, 3), today)
    assert source == "Vorhersage" and "api.open-meteo.com" in url and "end_date=2026-12-27" in url  # 16 days ahead at most
    url, source = weather.weather_url(36.77, 31.39, date(2027, 7, 1), date(2027, 7, 8), today)
    assert source == "Vorjahr" and "archive-api" in url and "start_date=2026-07-01" in url
    warm = weather.parse_weather({"daily": {"temperature_2m_max": [30, 32, None, 31], "precipitation_sum": [0, 5, 0, 0]}}, "Vorjahr")
    assert warm == {"temp": 31.0, "rainy_days": 1, "days": 3, "source": "Vorjahr"} and weather.is_beach_weather(warm)
    wet = weather.parse_weather({"daily": {"temperature_2m_max": [28, 28], "precipitation_sum": [9, 0]}}, "Vorhersage")
    assert not weather.is_beach_weather(wet)  # warm, but half of the days rainy
    assert weather.parse_weather({"daily": {}}, "Vorjahr") is None


def test_mega_beach_deals_only_with_beach_weather():
    from datetime import date

    engine._PLACES.clear()
    asked = []

    async def fetch(url, *, json_body=None, headers=None):
        asked.append(url)
        if "geocoding" in url:
            if "Side" in url:
                return json.dumps({"results": [{"country": "Türkei", "latitude": 36.77, "longitude": 31.39}]})
            if "Kreta" in url:
                return json.dumps({"results": [{"country": "Griechenland", "latitude": 35.2, "longitude": 24.9}]})
            raise OSError("nicht erreichbar")
        warm = "36.77" in url
        return json.dumps({"daily": {"temperature_2m_max": [31] * 8 if warm else [15] * 8, "precipitation_sum": [0] * 8}})

    side = _pkg(price_per_person=200)  # beach holiday, warm
    crete = _pkg(price_per_person=210, location="Griechenland, Kreta", start_date="2027-01-10")  # beach holiday, too cold
    lost = _pkg(price_per_person=220, location="Nirgendwo, Irgendwo", url="https://x/lost")  # weather unknown: stays, without weather
    rome = _pkg(price_per_person=230, location="Italien, Rom", hotel="Hotel Centrale", url="https://x/rome")  # city trip: no weather check
    tip = _tip("Zypern: 8 Tage im Top-Apartment & Flug nur 203 €", price=203)
    deals = _run(engine.mega_deals(fetch, [side, crete, lost, rome], [tip], 40, 40, date(2026, 12, 12)))
    names = [d.get("location") or d.get("title") for d in deals]
    assert "Griechenland, Kreta" not in names
    assert names == ["Türkei, Türkische Riviera, Side", tip.title, "Nirgendwo, Irgendwo", "Italien, Rom"]  # cheapest per day first
    assert deals[0]["weather"] == {"temp": 31.0, "rainy_days": 0, "days": 8, "source": "Vorjahr"}
    assert "weather" not in deals[2] and "weather" not in deals[3]
    assert not any("Rom" in u for u in asked)


def _hofer():
    return hofer.parse(json.loads((FIXTURES / "hofer_suche.json").read_text(encoding="utf-8")), SEARCH)


def test_hofer_request_carries_every_filter():
    body = hofer.request_body(SEARCH)
    assert body["startDate"] == "2027-07-01" and body["endDate"] == "2027-08-31"
    assert body["departureAirports"] == ["VIE", "GRZ"]
    assert body["roomContainer"][0]["adults"] == 4
    assert body["duration"] == {"duration": 7, "additionalDurations": [], "type": "NIGHT"}
    filters = {f["categoryLabel"]: [o["id"] for o in f["selectedOptions"]] for f in body["listOptions"]["filter"]}
    assert filters["TRAVEL_TYPE"] == ["airTravel"]
    assert filters["CATEGORY"] == ["4.0", "4.5", "5.0"]
    assert filters["BOARD"] == ["F", "G", "K"]
    assert filters["Ausstattung"] == ["facility_wlan"]
    assert "Lage" not in filters  # only for 'direkt'
    assert hofer.request_body(Search(date_from="2027-07-01", date_to="2027-08-31", nights_min=7, nights_max=10))[
        "duration"]["additionalDurations"] == [10, 9, 8]


def test_hofer_offers():
    offers = _hofer()
    assert len(offers) == 60
    assert all(fits_search(o, SEARCH) for o in offers)
    cheapest = min(offers, key=lambda o: o.price_total)
    assert cheapest.price_total == 2589 and cheapest.adults == 4 and cheapest.nights == 7
    q = parse_qs(urlparse(cheapest.url).query)
    assert cheapest.url.startswith(hofer.SITE + "/at/") and q["p_si"] == ["PACKAGE"]
    assert '"ad":4' in q["p_px"][0]


def test_hofer_slug_and_errors():
    assert hofer.slug("Hotel Bäume & Meer *") == "hotel-baeume-meer"
    with pytest.raises(ValueError):
        hofer.parse({"error": "x"}, SEARCH)


def _lidl():
    return lidl.parse(json.loads((FIXTURES / "lidl_suche.json").read_text(encoding="utf-8")), SEARCH)


def test_lidl_request_carries_every_filter():
    query = parse_qs(urlparse(lidl.search_url(SEARCH)).query)["query"][0]
    for part in ('dateFrom:"2027-07-01"', 'dateTo:"2027-08-31"', "minTravelDuration:7", "maxTravelDuration:7",
                 'departureAirports:["VIE", "GRZ"]', "adultCount:4", "childrenAges:[]", "selfTravel:false"):
        assert part in query
    assert lidl.tags(SEARCH) == ["Pauschalreisen", "min. 4 ★ Sterne", "Halbpension", "All-Inclusive",
                                 "Ultra All-Inclusive", "WLAN", "Strand"]
    assert "lastResultReference" in lidl.search_url(SEARCH, "abc")


def test_lidl_offers():
    offers, more = _lidl()
    assert len(offers) == 63 and more
    assert all(fits_search(o, SEARCH) for o in offers)
    cheapest = min(offers, key=lambda o: o.price_total)
    assert cheapest.price_total == 1276 and cheapest.board == "Ultra All inclusive"
    assert cheapest.url.startswith("https://www.lidl-reisen.at/product/") and "aC=4" in cheapest.url
    assert cheapest.departure is None  # Lidl names it only when booking


def test_lidl_unexpected_answer_is_an_error():
    with pytest.raises(ValueError):
        lidl.parse({"errors": [{"message": "x"}]}, SEARCH)


# ------------------------------------------------------------------ Flug + Hotel
from urlaubsalarm.sources import ryanair  # noqa: E402

FH_SEARCH = Search(date_from="2027-06-01", date_to="2027-06-30", adults=4, nights_min=7, nights_max=7, airports=["VIE"])


def _fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_ryanair_fares_url_asks_for_every_traveller():
    q = parse_qs(urlparse(ryanair.fares_url(FH_SEARCH, "VIE")).query)
    assert q["departureAirportIataCode"] == ["VIE"] and q["adultPaxCount"] == ["4"]
    assert q["outboundDepartureDateFrom"] == ["2027-06-01"] and q["outboundDepartureDateTo"] == ["2027-06-23"]
    assert q["inboundDepartureDateFrom"] == ["2027-06-08"] and q["inboundDepartureDateTo"] == ["2027-06-30"]
    assert q["durationFrom"] == ["7"] and q["durationTo"] == ["7"]


def test_ryanair_fares_and_airports():
    flights = ryanair.parse_fares(json.loads(_fixture("ryanair_fares.json")), FH_SEARCH)
    assert len(flights) == 30 and flights == sorted(flights, key=lambda f: f["price"])
    dbv = flights[0]
    assert (dbv["origin"], dbv["destination"], dbv["price"], dbv["nights"]) == ("VIE", "DBV", 243.92, 7)  # for all 4
    q = parse_qs(urlparse(dbv["url"]).query)
    assert q["adults"] == ["4"] and q["dateOut"] == ["2027-06-08"] and q["dateIn"] == ["2027-06-15"]
    airports = ryanair.parse_airports(json.loads(_fixture("ryanair_airports.json")))
    assert len(airports) > 200 and airports["DBV"][0] == pytest.approx(42.56, abs=0.05)
    with pytest.raises(ValueError):
        ryanair.parse_fares({"message": "x"}, FH_SEARCH)


def test_hotel_body_around_the_airport():
    body = restplatzboerse.hotel_body(Search(**{**FH_SEARCH.__dict__, "min_stars": 4}), "2027-06-08", "2027-06-15", 42.56, 18.27, 50)
    assert body["TravelType"] == "Accommodation" and body["DefiniteStartDate"] is True
    assert (body["StartDate"], body["EndDate"], body["MinDuration"], body["MaxDuration"]) == ("2027-06-08", "2027-06-15", 7, 7)
    area = body["GeoAreaFilter"]
    assert area["LowerLeft"]["Latitude"] < 42.56 < area["UpperRight"]["Latitude"]
    assert area["LowerLeft"]["Longitude"] < 18.27 < area["UpperRight"]["Longitude"]
    assert body["HotelCategory"] == 4 and "RegionGroups" not in body and "DepartureAirport" not in body


def _flight_hotel_fetch(asked):
    async def fetch(url, json_body=None, headers=None):
        asked.append((url, json_body))
        if url == ryanair.AIRPORTS_URL:
            return _fixture("ryanair_airports.json")
        if url.startswith(ryanair.FARES_URL):
            return _fixture("ryanair_fares.json")
        # every destination gets the hotels around Dubrovnik: only DBV keeps them (distance check)
        return _fixture("flughotel_hotels.json")
    return fetch


def test_flight_hotel_is_the_whole_trip():
    asked = []
    result = _run(engine.run(_flight_hotel_fetch(asked), FH_SEARCH, ["flughotel"], False, None, "per_person", pause=0))
    assert result.errors == {}
    offers = engine.select(result.offers["flughotel"], FH_SEARCH, None, "per_person")
    assert offers and all(o.flight["destination"] == "DBV" for o in offers)  # the others are too far away
    assert len(offers) <= 5
    hotel_asks = [b for u, b in asked if b]
    assert len(hotel_asks) == 12  # the 12 cheapest destinations
    assert all(b["TravelType"] == "Accommodation" and b["Adults"] == 4 for b in hotel_asks)
    best = offers[0]
    assert best.kind == "flughotel" and best.provider == "flughotel"
    assert best.luggage == 35 * 2 * 4 and best.transfer == 80
    assert best.price_total == pytest.approx(best.flight["price"] + best.hotel_price + best.luggage + best.transfer, abs=0.05)
    assert best.start_date == "2027-06-08" and best.nights == 7 and best.departure == "Wien"
    assert best.airport_km <= 60 and "ibe=hotel" in best.url and "ddate=2027-06-08" in best.url and "rdate=2027-06-15" in best.url
    assert all(o.price_total / 4 / 7 >= 8 for o in offers)


def test_flight_hotel_without_luggage_and_transfer():
    search = Search(**{**FH_SEARCH.__dict__, "luggage": 0, "transfer": 0})
    result = _run(engine.run(_flight_hotel_fetch([]), search, ["flughotel"], False, None, "per_person", pause=0))
    best = engine.select(result.offers["flughotel"], search, None, "per_person")[0]
    assert best.price_total == pytest.approx(best.flight["price"] + best.hotel_price, abs=0.05)


def test_flight_hotel_survives_one_failing_destination():
    inner = _flight_hotel_fetch([])
    calls = []

    async def fetch(url, json_body=None, headers=None):
        area = (json_body or {}).get("GeoAreaFilter")
        if area and not area["LowerLeft"]["Latitude"] < 42.56 < area["UpperRight"]["Latitude"]:
            calls.append(json_body)  # not Dubrovnik, the only destination with hotels in the fixture
            if len(calls) == 1:
                return "[]"  # no hotels around this destination
            if len(calls) == 2:
                return '{"error": "broken"}'  # a real error at the next
        return await inner(url, json_body=json_body, headers=headers)

    result = _run(engine.run(fetch, FH_SEARCH, ["flughotel"], False, None, "per_person", pause=0))
    assert result.errors == {}
    assert engine.select(result.offers["flughotel"], FH_SEARCH, None, "per_person")


def test_flight_hotel_error_when_every_hotel_search_fails():
    inner = _flight_hotel_fetch([])

    async def fetch(url, json_body=None, headers=None):
        if json_body:
            return '{"error": "broken"}'
        return await inner(url, json_body=json_body, headers=headers)

    result = _run(engine.run(fetch, FH_SEARCH, ["flughotel"], False, None, "per_person", pause=0))
    assert "flughotel" in result.errors


def test_flight_hotel_skips_flights_beyond_the_limit():
    asked = []
    _run(engine.run(_flight_hotel_fetch(asked), FH_SEARCH, ["flughotel"], False, 120, "per_person", pause=0))
    # 120 € per person: flight (from 61 €) + luggage (70 €) + transfer (20 €) alone are more everywhere
    assert not [b for u, b in asked if b]


def test_search_reads_luggage_and_transfer():
    s = Search.from_options({"date_from": "2027-06-01", "date_to": "2027-06-30", "luggage": "0", "transfer": 120})
    assert (s.luggage, s.transfer) == (0, 120)
    assert (Search.from_options({}).luggage, Search.from_options({}).transfer) == (35, 80)
