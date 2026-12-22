"""Wished destinations: resolving a name to the same place at every provider."""

import asyncio
import json

from urlaubsalarm import engine
from urlaubsalarm.models import Search, matches_destination
from urlaubsalarm import places
from urlaubsalarm.sources import hofer, lidl, restplatzboerse

# answers of the destination searches, shortened (Dec 2026)
RPB_GLASGOW = {"elements": [
    {"type": "city", "id": "1483", "title": "New <b>Glasgow</b>", "subtitle": "Nova Scotia, Kanada",
     "location": {"northwest": {"lat": 45.57735, "lng": -62.665928}, "southeast": {"lat": 45.57735, "lng": -62.665928}}},
    {"type": "city", "id": "4571", "title": "<b>Glasgow</b>", "subtitle": "Schottland, Großbritannien & Nordirland",
     "location": {"northwest": {"lat": 55.88447, "lng": -4.311652}, "southeast": {"lat": 55.832405, "lng": -4.240045}}},
    {"type": "city", "id": "38212", "title": "Clydebank (Glasgow)", "subtitle": "Schottland, Großbritannien & Nordirland"},
    {"type": "hotel", "id": "230501", "title": "Moxy <b>Glasgow</b> SEC", "subtitle": "Glasgow, Schottland"},
]}
RPB_DUBAI = {"elements": [
    {"type": "region", "id": "353", "title": "<b>Dubai</b>", "subtitle": "Dubai, Arabische Halbinsel",
     "location": {"northwest": {"lat": 25.301018, "lng": 55.109867}, "southeast": {"lat": 25.072569, "lng": 55.332947}}},
    {"type": "city", "id": "62883", "title": "<b>Dubai</b> - Downtown <b>Dubai</b>", "subtitle": "Dubai, Vereinigte Arabische Emirate"},
]}
HOFER_GLASGOW = [
    {"code": "113038", "countryName": "Kanada", "name": "New Glasgow", "regionName": "Nova Scotia", "type": "LOCATION"},
    {"code": "108733", "countryName": "Großbritannien", "name": "Glasgow", "regionName": "Schottland", "type": "LOCATION"},
    {"countryName": "Kanada", "id": "5961716_de", "name": "Glasgow"},
]
HOFER_DUBAI = [
    {"code": "127985", "countryName": "Vereinigte Arabische Emirate", "name": "Dubai", "regionName": "Dubai", "type": "LOCATION"},
    {"code": "2915", "countryName": "Vereinigte Arabische Emirate", "name": "Dubai", "regionName": "Dubai", "type": "AREA"},
]


def test_glasgow_is_in_scotland_not_canada():
    place = places.resolve("Glasgow", RPB_GLASGOW)
    assert (place.rpb_id, place.kind, place.name) == (4571, "city", "Glasgow")
    assert "Schottland" in place.detail
    assert place.near(55.87, -4.43)  # Glasgow airport
    assert not place.near(45.6, -62.6)


def test_brackets_narrow_the_wish_down():
    place = places.resolve("Glasgow (Kanada)", RPB_GLASGOW)
    assert place.rpb_id == 1483 and "Kanada" in place.detail
    assert places.resolve("Glasgow (Australien)", RPB_GLASGOW) is None


def test_region_before_place_and_no_hotels():
    assert places.resolve("Dubai", RPB_DUBAI).rpb_id == 353
    assert places.resolve("Moxy", RPB_GLASGOW) is None  # only a hotel has that name
    assert places.resolve("", RPB_DUBAI) is None


def test_hofer_takes_the_same_place():
    glasgow = places.resolve("Glasgow", RPB_GLASGOW)
    assert places.hofer_reference(glasgow, HOFER_GLASGOW) == {"typeCode": "LOCATION", "code": "108733"}
    canada = places.resolve("Glasgow (Kanada)", RPB_GLASGOW)
    assert places.hofer_reference(canada, HOFER_GLASGOW) == {"typeCode": "LOCATION", "code": "113038"}  # New Glasgow there too
    edinburgh = places.Place("Edinburgh", "Edinburgh", "Schottland, Großbritannien", "city", 1)
    assert places.hofer_reference(edinburgh, HOFER_GLASGOW) is None  # nothing of that name at HOFER
    dubai = places.resolve("Dubai", RPB_DUBAI)
    assert places.hofer_reference(dubai, HOFER_DUBAI) == {"typeCode": "AREA", "code": "2915"}  # the whole area first


def test_billa_destination_list():
    page = ('<input type="checkbox" name="destinations[]" value="3380180" data-destination-label="Dubai" data-destination-type="reiseziel">'
            '<input type="checkbox" name="destinations[]" value="3380042" data-destination-label="Kreta" data-destination-type="reiseziel">')
    known = places.billa_destinations(page)
    assert places.billa_id(places.resolve("Dubai", RPB_DUBAI), known) == "3380180"
    assert places.billa_id(places.resolve("Glasgow", RPB_GLASGOW), known) is None  # BILLA has no Glasgow


def test_alarm_ignores_the_brackets():
    assert matches_destination("Großbritannien, Glasgow", ["Glasgow (Schottland)"])
    assert not matches_destination("Großbritannien, Edinburgh", ["Glasgow (Schottland)"])


def test_lidl_free_text_only_keeps_the_place():
    glasgow = places.resolve("Glasgow", RPB_GLASGOW)
    assert places.in_place("Vereinigtes Königreich, Glasgow", "Hotel X", glasgow)
    assert not places.in_place("Vereinigtes Königreich, Edinburgh", "Hotel Y", glasgow)
    url = lidl.search_url(Search.from_options({"date_from": "2027-06-01", "date_to": "2027-06-30"}), destination="Glasgow")
    assert "destination%3A%22Glasgow%22" in url


def test_search_reads_the_wishes():
    s = Search.from_options({"date_from": "2027-06-01", "date_to": "2027-06-30", "destinations": "Dubai, Glasgow (Schottland)"})
    assert s.destinations == ["Dubai", "Glasgow (Schottland)"]


def test_engine_searches_at_the_wished_places():
    asked = []

    async def fetch(url, json_body=None, headers=None):
        asked.append((url, json_body))
        if url.startswith(places.RPB_SUGGEST):
            return json.dumps(RPB_GLASGOW if "Glasgow" in url else {"elements": []})
        if url.startswith(places.HOFER_SUGGEST):
            return json.dumps(HOFER_GLASGOW)
        if url == hofer.URL:
            return json.dumps({"packages": []})
        return json.dumps({"Offers": []})  # restplatzbörse.at

    search = Search.from_options({"date_from": "2027-06-01", "date_to": "2027-06-30", "destinations": "Glasgow, Nirgendwo"})
    result = asyncio.run(engine.run(fetch, search, ["restplatzboerse", "hofer"], False, None, "per_person", pause=0))
    assert result.places[0]["found"] and "Schottland" in result.places[0]["detail"]
    assert result.places[1] == {"wish": "Nirgendwo", "found": False}
    rpb = [b for u, b in asked if u.startswith(restplatzboerse.URL) and b and "Cities" in b]
    assert rpb and rpb[0]["Cities"] == [4571] and "RegionGroups" not in rpb[0]
    hof = [b for u, b in asked if u == hofer.URL and b and "destinationReference" in b]
    assert hof and hof[0]["destinationReference"] == {"typeCode": "LOCATION", "code": "108733"}


def test_a_failing_wish_keeps_the_general_search():
    async def fetch(url, json_body=None, headers=None):
        if url.startswith(places.RPB_SUGGEST):
            return json.dumps(RPB_DUBAI)
        if json_body and "Regions" in json_body:
            raise OSError("timeout")  # the wished destination fails
        return json.dumps({"Offers": []})

    search = Search.from_options({"date_from": "2027-06-01", "date_to": "2027-06-30", "destinations": "Dubai"})
    result = asyncio.run(engine.run(fetch, search, ["restplatzboerse"], False, None, "per_person", pause=0))
    assert result.errors == {} and result.offers["restplatzboerse"] == []


def test_greek_islands_are_a_group_even_misspelt():
    assert places.group("Griechische Inseln")[0] == "Griechische Inseln"
    name, members = places.group("grichische inseln")
    assert name == "Griechische Inseln" and "Kreta" in members and "Rhodos" in members
    assert places.group("Glasgow") is None
    assert "Korfu" in places.alarm_names(["grichische inseln", "Dubai"]) and "Dubai" in places.alarm_names(["Dubai"])
    assert matches_destination("Griechenland, Rhodos, Lindos", places.alarm_names(["Griechische Inseln"]))


def test_engine_searches_every_island_of_a_group():
    asked = []

    async def fetch(url, json_body=None, headers=None):
        asked.append(url)
        if url.startswith(places.RPB_SUGGEST):
            island = url.rsplit("=", 1)[1]
            return json.dumps({"elements": [{"type": "region", "id": str(len(island)), "title": island, "subtitle": "Griechenland"}]})
        return json.dumps({"Offers": []})

    search = Search.from_options({"date_from": "2027-06-01", "date_to": "2027-06-30", "destinations": "grichische inseln"})
    result = asyncio.run(engine.run(fetch, search, ["restplatzboerse"], False, None, "per_person", pause=0))
    assert result.places == [{"wish": "grichische inseln", "found": True, "name": "Griechische Inseln",
                              "detail": ", ".join(places.GROUPS["Griechische Inseln"])}]
    assert sum(u.startswith(places.RPB_SUGGEST) for u in asked) == len(places.GROUPS["Griechische Inseln"])


def test_groups_stand_for_places_the_alarm_can_find():
    # the offer's location names the island or region, not the group
    assert places.alarm_names(["Balearen"]) == ["Mallorca", "Ibiza", "Menorca", "Formentera"]
    assert "Teneriffa" in places.alarm_names(["kanaren"]) and "Teneriffa" in places.alarm_names(["Kanarische Inseln"])
    assert places.alarm_names(["Emirate", "Zypern"]) == ["Dubai", "Abu Dhabi", "Ras Al-Khaimah", "Fujairah", "Zypern"]


def test_web_app_groups_are_known():
    import re
    from pathlib import Path
    app = (Path(__file__).parents[1] / "pwa/site/app.js").read_text(encoding="utf-8")
    names = re.findall(r'"([^"]+)"', re.search(r"const GROUPS = \[([^\]]*)\]", app).group(1))
    assert "Griechische Inseln" in names and "Balearen" in names and len(names) == len(set(names))
