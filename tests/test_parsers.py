"""Readers against saved pages (Dec 2026): no network."""

from urllib.parse import parse_qs, urlparse

from conftest import FIXTURES
from urlaubsalarm.models import Offer, Search, Tip, fits_search, is_match, parse_date, parse_price, tip_matches, within_limit
import json

import pytest

from urlaubsalarm.models import board_code
from urlaubsalarm.sources import billa, restplatzboerse, urlaubstracker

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


def test_restplatzboerse_unexpected_answer_is_an_error():
    with pytest.raises(ValueError):
        restplatzboerse.parse({"error": "Missing search parameters!"}, RPB_SEARCH)
    assert restplatzboerse.parse({"Offers": []}, RPB_SEARCH) == ([], False)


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
