"""Docker server: checking settings from the browser and one complete search (no network)."""

from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parents[1] / "server"))

from conftest import FIXTURES  # noqa: E402
import search  # noqa: E402

TODAY = date(2026, 12, 8)


def test_validate_keeps_only_sane_values():
    opts = search.validate(
        {"adults": 99, "airports": ["VIE", "EVIL"], "boards": ["ai", "x"], "beach": "<script>", "price_limit": "-5",
         "price_mode": "bogus", "date_from": "2027-07-01", "date_to": "2027-06-01", "nights_min": 10, "nights_max": 3,
         "providers": ["billa", "nope"], "destinations": "x" * 1000, "travel_types": ["stadt", "evil"], "mega_per_day": 9999},
        TODAY,
    )
    assert opts["adults"] == 6 and opts["airports"] == ["VIE"] and opts["boards"] == ["ai"]
    assert opts["beach"] == "egal" and opts["price_limit"] is None and opts["price_mode"] == "per_person"
    assert opts["date_from"] == "2027-07-01" and opts["date_to"] > opts["date_from"]
    assert opts["travel_types"] == ["stadt"] and opts["mega_per_day"] == 500
    assert opts["nights_max"] == 10 and opts["providers"] == ["billa"] and len(opts["destinations"]) == 300


def test_defaults_four_adults():
    opts = search.defaults(TODAY)
    assert opts["adults"] == 4 and opts["date_from"] == "2026-12-22"


def test_run_with_saved_pages():
    pages = {
        "billa": (FIXTURES / "billa_suche.html").read_text(encoding="utf-8"),
        "tracker": (FIXTURES / "urlaubstracker_feed.xml").read_text(encoding="utf-8"),
        "rpb": (FIXTURES / "restplatzboerse_suche.json").read_text(encoding="utf-8"),
        "tui": (FIXTURES / "tui_suche.json").read_text(encoding="utf-8"),
        "ryanair_airports": (FIXTURES / "ryanair_airports.json").read_text(encoding="utf-8"),
        "ryanair_fares": (FIXTURES / "ryanair_fares.json").read_text(encoding="utf-8"),
        "flughotel": (FIXTURES / "flughotel_hotels.json").read_text(encoding="utf-8"),
        "hofer": (FIXTURES / "hofer_suche.json").read_text(encoding="utf-8"),
        "lidl": (FIXTURES / "lidl_suche.json").read_text(encoding="utf-8"),
    }
    asked = []

    def get(url, json_body=None, headers=None):
        asked.append(url)
        if "ryanair.com" in url:
            asked.append("ryanair")
            return pages["ryanair_airports"] if "airports" in url else pages["ryanair_fares"]
        if "flux.reisen" in url and json_body.get("TravelType") == "Accommodation":
            return pages["flughotel"]
        if "flux.reisen" in url:
            assert json_body["Adults"] == 4 and json_body["SortOrder"] == "Price"
            if json_body.get("TourOperatorCodes") == ["TUID", "XTUI"]:
                asked.append("tui")
                return pages["tui"]
            return pages["rpb"]
        if "hofer-reisen" in url:
            assert json_body["roomContainer"][0]["adults"] == 4 and headers["Tenant"] == "HOF"
            return pages["hofer"]
        if "lidl-reisen" in url:
            assert "adultCount%3A4" in url and headers["application-domain"] == "Lidl_de_AT"
            return pages["lidl"]
        return pages["tracker"] if "urlaubstracker" in url else pages["billa"]

    opts = search.validate(
        {"date_from": "2027-07-01", "date_to": "2027-08-31", "airports": ["VIE", "GRZ"], "min_stars": 4,
         "wifi": True, "beach": "nah", "price_limit": 3000, "price_mode": "total", "destinations": "Türkei"},
        TODAY,
    )
    data = search.run(opts, get=get, pause=0)
    assert data["offers"] and all(o["price_total"] <= 3000 for o in data["offers"])
    assert any(o["match"] for o in data["offers"]) and len(data["tips"]) == 9
    assert data["errors"] == {}
    # the saved page is full (60), so the next pages are asked too, at most 3
    assert sum("billareisen" in u for u in asked) <= 3
    assert len(data["mega"]) >= 1 and all(m["reason"] for m in data["mega"])  # cheap tips of the feed, whatever the filters
    names = {o["provider"] for o in data["offers"]}
    assert names == {"BILLA Reisen / PENNY Reisen", "restplatzbörse.at", "HOFER REISEN", "Lidl Reisen"}
    assert asked.count("tui") == 1  # asked, but TUI's cheapest (3668 €) is above the limit of 3000 €
    assert sum("lidl-reisen" in u for u in asked) <= 3


def test_saved_settings_get_new_providers_once():
    old = {"providers": ["billa"], "adults": 4}
    assert search.with_new_providers(old)["providers"] == ["billa", "restplatzboerse", "hofer", "lidl", "tui", "flughotel"]
    # from 0.3/0.4: only the providers that came since are added
    known = {"providers": ["billa"], "known_providers": ["billa", "restplatzboerse"]}
    assert search.with_new_providers(known)["providers"] == ["billa", "hofer", "lidl", "tui", "flughotel"]
    # switched off later on purpose: stays off
    chosen = {"providers": ["billa"], "known_providers": ["billa", "restplatzboerse", "hofer", "lidl", "tui", "flughotel"]}
    assert search.with_new_providers(chosen)["providers"] == ["billa"]
    assert search.VERSION[0].isdigit()


def test_flight_hotel_in_the_web_app():
    pages = {
        "airports": (FIXTURES / "ryanair_airports.json").read_text(encoding="utf-8"),
        "fares": (FIXTURES / "ryanair_fares.json").read_text(encoding="utf-8"),
        "hotels": (FIXTURES / "flughotel_hotels.json").read_text(encoding="utf-8"),
    }

    def get(url, json_body=None, headers=None):
        if "ryanair.com" in url:
            return pages["airports"] if "airports" in url else pages["fares"]
        assert json_body["TravelType"] == "Accommodation"
        return pages["hotels"]

    opts = search.validate(
        {"providers": ["flughotel"], "tips": False, "date_from": "2027-06-01", "date_to": "2027-06-30", "luggage": 0, "transfer": 100},
        TODAY,
    )
    assert (opts["luggage"], opts["transfer"]) == (0, 100)
    data = search.run(opts, get=get, pause=0)
    assert data["errors"] == {} and data["offers"]
    o = data["offers"][0]
    assert o["kind"] == "flughotel" and o["provider"] == "Ryanair + Hotel (restplatzbörse.at)"
    assert o["flight"]["url"].startswith("https://www.ryanair.com/") and o["url"].startswith("https://www.restplatzboerse.at/")
    assert o["price_total"] == round(o["flight"]["price"] + o["hotel_price"] + 100, 2)
    assert data["search"]["luggage"] == 0 and data["search"]["transfer"] == 100
    assert search.validate({"luggage": "x", "transfer": -5}, TODAY)["luggage"] == 35


def test_saving_settings_needs_json_and_the_token_when_set(tmp_path, monkeypatch):
    import json
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer

    import app

    monkeypatch.setattr(app, "DATA_DIR", tmp_path)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}/api/settings"

    def post(body: bytes, ctype: str, token=None) -> int:
        headers = {"Content-Type": ctype}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status
        except urllib.error.HTTPError as err:
            return err.code

    try:
        payload = json.dumps({"adults": 2}).encode()
        # no token set: JSON is saved, a text/plain request (what a foreign web page can send) is refused
        monkeypatch.setattr(app, "SETTINGS_TOKEN", "")
        assert post(payload, "text/plain") == 415
        assert post(payload, "application/json; charset=utf-8") == 200
        # token set: missing or wrong token is refused
        monkeypatch.setattr(app, "SETTINGS_TOKEN", "geheim")
        assert post(payload, "application/json") == 401
        assert post(payload, "application/json", "falsch") == 401
        assert post(payload, "application/json", "geheim") == 200
    finally:
        httpd.shutdown()
        httpd.server_close()
