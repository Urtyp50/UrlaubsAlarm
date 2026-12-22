"""Wished destinations: what a typed name ('Dubai', 'Glasgow (Schottland)') means at each provider.

A wish is resolved once, with the destination search of restplatzbörse.at (countries, regions and
places with their map area). The other providers' own destinations are then chosen so that they are
the same place: 'Glasgow' is Glasgow in Scotland, not New Glasgow in Canada.

Rules for a wish:
- the exact name wins over a name that only contains it; then a country or region wins over a place
- words in brackets narrow it down: 'Glasgow (Schottland)', 'Paris (Frankreich)'

No Home Assistant imports, no network: the engine fetches, these functions read the answers.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import difflib
import re
from urllib.parse import quote

from .models import fold

RPB_SUGGEST = "https://www.restplatzboerse.at/index.php?eID=rpb_destinations_suggest&q="
HOFER_SUGGEST = "https://www.hofer-reisen.at/api/search/suggest?travelType=PACKAGE&q="

# restplatzbörse.at result types, broadest first
_RPB_RANK = {"regiongroup": 0, "region_group": 0, "topregiongroup": 0, "country": 0, "region": 1, "city": 2}
# search body key of restplatzbörse.at for each type
RPB_KEYS = {"region": "Regions", "city": "Cities"}  # every other type: RegionGroups

# names that no provider knows as one destination: the places they stand for
# (checked against the destination search of restplatzbörse.at). Islands rather than 'Balearen': the
# alarm compares names with the offer's location, which says 'Spanien, Mallorca', not 'Balearen'.
_BALEARIC = ["Mallorca", "Ibiza", "Menorca", "Formentera"]
_CANARY = ["Teneriffa", "Gran Canaria", "Fuerteventura", "Lanzarote", "La Palma"]
GROUPS = {
    "Griechische Inseln": ["Kreta", "Rhodos", "Kos", "Korfu", "Zakynthos", "Kefalonia", "Santorin", "Mykonos"],
    "Balearen": _BALEARIC,
    "Kanaren": _CANARY,
    "Kanarische Inseln": _CANARY,
    "Dalmatien": ["Norddalmatien", "Mitteldalmatien", "Süddalmatien"],
    "Rotes Meer": ["Hurghada", "Marsa Alam", "Sharm el Sheikh"],
    "Karibik": ["Dominikanische Republik", "Kuba", "Jamaika", "Mexiko"],
    "Emirate": ["Dubai", "Abu Dhabi", "Ras Al-Khaimah", "Fujairah"],  # 'Vereinigte Arabische Emirate' is unknown there
}

_WORDS = re.compile(r"[\w-]+")
_BRACKETS = re.compile(r"\(([^)]*)\)")


@dataclass
class Place:
    """One resolved wish."""

    wish: str  # as typed
    name: str  # as the site names it: 'Glasgow'
    detail: str  # where it is: 'Schottland, Großbritannien & Nordirland'
    kind: str  # restplatzbörse.at type: region_group, country, region, city
    rpb_id: int
    box: tuple[float, float, float, float] | None = None  # south, west, north, east

    def as_dict(self) -> dict:
        return asdict(self)

    def near(self, lat: float, lon: float, margin: float = 0.8) -> bool:
        """Inside the map area of the place, with about `margin` degrees (~ 90 km) around it."""
        if not self.box:
            return False
        south, west, north, east = self.box
        return south - margin <= lat <= north + margin and west - margin <= lon <= east + margin


def group(wish: str) -> tuple[str, list[str]] | None:
    """A group name ('Griechische Inseln', also misspelt 'grichische inseln') and its places."""
    name = fold(split_wish(wish)[0])
    names = {fold(k): k for k in GROUPS}
    hit = names.get(name) or next(iter(difflib.get_close_matches(name, list(names), n=1, cutoff=0.85)), None)
    if hit in names:
        hit = names[hit]
    return (hit, GROUPS[hit]) if hit else None


def alarm_names(destinations: list[str]) -> list[str]:
    """The wishes for the alarm rule: a group stands for its places."""
    found: list[str] = []
    for wish in destinations:
        g = group(wish)
        found += g[1] if g else [wish]
    return found


def split_wish(wish: str) -> tuple[str, list[str]]:
    """'Glasgow (Schottland)' -> ('Glasgow', ['schottland'])."""
    qualifier = " ".join(_BRACKETS.findall(wish))
    name = _BRACKETS.sub(" ", wish).strip()
    return " ".join(name.split()), _WORDS.findall(fold(qualifier))


def rpb_url(wish: str) -> str:
    return RPB_SUGGEST + quote(split_wish(wish)[0][:40])


def hofer_url(place: Place) -> str:
    return HOFER_SUGGEST + quote(place.name[:40])


def _clean(text: str | None) -> str:
    return re.sub(r"<[^>]+>", "", text or "").strip()


def _name_score(title: str, name: str) -> int | None:
    """0: the same name, 1: the name with something in brackets ('Chania (Kreta)'), 2: contains it."""
    t, n = fold(title), fold(name)
    if t == n:
        return 0
    if t.startswith(n + " ("):
        return 1
    if all(w in t for w in _WORDS.findall(n)):
        return 2
    return None


def resolve(wish: str, answer: dict) -> Place | None:
    """The place of a wish from the answer of the destination search of restplatzbörse.at."""
    name, qualifier = split_wish(wish)
    if not name:
        return None
    best: tuple[tuple[int, int, int], Place] | None = None
    for pos, item in enumerate((answer or {}).get("elements") or []):
        kind = str(item.get("type") or "").lower()
        if kind not in _RPB_RANK:
            continue  # hotels and pages are no destination
        title, detail = _clean(item.get("title")), _clean(item.get("subtitle"))
        score = _name_score(title, name)
        if score is None:
            continue
        where = fold(f"{title} {detail}")
        if not all(w in where for w in qualifier):
            continue
        try:
            rpb_id = int(item.get("id"))
        except (TypeError, ValueError):
            continue
        loc = item.get("location") or {}
        nw, se = loc.get("northwest") or {}, loc.get("southeast") or {}
        box = None
        if all(isinstance(v, (int, float)) for v in (nw.get("lat"), nw.get("lng"), se.get("lat"), se.get("lng"))):
            box = (se["lat"], nw["lng"], nw["lat"], se["lng"])
        place = Place(wish=wish, name=title, detail=detail, kind=kind, rpb_id=rpb_id, box=box)
        rank = (score, _RPB_RANK[kind], pos)
        if best is None or rank < best[0]:
            best = (rank, place)
    return best[1] if best else None


def _same_area(place: Place, *names: str | None) -> bool:
    """A name of the other site's result (country, region) appears in where the place is."""
    where = fold(f"{place.name} {place.detail}")
    return any(n and all(w in where for w in _WORDS.findall(fold(n))) for n in names)


def hofer_reference(place: Place, answer) -> dict | None:
    """destinationReference for the HOFER REISEN search: the same place in HOFER's own catalogue."""
    best = None
    for pos, item in enumerate(answer if isinstance(answer, list) else []):
        kind, code = item.get("type"), item.get("code")
        if kind not in ("AREA", "LOCATION") or not code:
            continue
        score = _name_score(str(item.get("name") or ""), place.name)
        if score is None or score > 1:
            continue
        if not _same_area(place, item.get("regionName"), item.get("countryName")):
            continue  # same name somewhere else (New Glasgow, Kanada)
        rank = (score, 0 if kind == "AREA" else 1, pos)
        if best is None or rank < best[0]:
            best = (rank, {"typeCode": kind, "code": str(code)})
    return best[1] if best else None


_BILLA_DEST = re.compile(r'value="(\d+)"\s+data-destination-label="([^"]+)"')


def billa_destinations(page: str) -> dict[str, str]:
    """BILLA Reisen's destination list of a search page: folded name -> id."""
    import html as _html

    return {fold(_html.unescape(label)): did for did, label in _BILLA_DEST.findall(page or "")}


def billa_id(place: Place, destinations: dict[str, str]) -> str | None:
    return destinations.get(fold(place.name)) or destinations.get(fold(split_wish(place.wish)[0]))


def in_place(location: str | None, hotel: str | None, place: Place) -> bool:
    """An offer of a free text search (Lidl) that is really in the place: its name is in the location."""
    text = fold(f"{hotel or ''} {location or ''}")
    return all(w in text for w in _WORDS.findall(fold(place.name)))
