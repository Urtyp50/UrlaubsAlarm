"""Search, offers, tips and the rules that decide which ones raise an alarm.

No Home Assistant imports here: the readers, the web app builder and the tests use this module as is.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
import html
import re
import unicodedata

from .const import DEFAULT_LUGGAGE, DEFAULT_TRANSFER, KIND_FLIGHT_HOTEL, KIND_PACKAGE


@dataclass
class Search:
    """What the user wants to book. Every provider turns this into its own search request."""

    date_from: str  # ISO date, earliest departure
    date_to: str  # ISO date, latest return
    adults: int = 4
    nights_min: int = 7
    nights_max: int = 7
    airports: list[str] = field(default_factory=lambda: ["VIE"])
    min_stars: int = 0
    boards: list[str] = field(default_factory=list)  # empty = any
    wifi: bool = False
    beach: str = ""  # '' any, 'nah' beach nearby, 'direkt' directly at the beach
    travel_types: list[str] = field(default_factory=list)  # keys of const.TRAVEL_TYPES, empty = any
    # Flug + Hotel: what comes on top of flight and hotel, so the price is the whole trip
    luggage: float = DEFAULT_LUGGAGE  # checked bag, € per person and flight (there, back)
    transfer: float = DEFAULT_TRANSFER  # airport - hotel and back, € for the whole group
    # wished destinations ('Dubai', 'Glasgow (Schottland)'): searched there on top of the general search
    destinations: list[str] = field(default_factory=list)

    @classmethod
    def from_options(cls, opts: dict, today: date | None = None) -> "Search":
        today = today or date.today()
        start = opts.get("date_from") or (today + timedelta(days=1)).isoformat()
        end = opts.get("date_to") or (date.fromisoformat(start) + timedelta(days=90)).isoformat()
        nights_min = int(opts.get("nights_min") or 7)
        return cls(
            date_from=start,
            date_to=end,
            adults=int(opts.get("adults") or 4),
            nights_min=nights_min,
            nights_max=max(nights_min, int(opts.get("nights_max") or nights_min)),
            airports=list(opts.get("airports") or ["VIE"]),
            min_stars=int(opts.get("min_stars") or 0),
            boards=list(opts.get("boards") or []),
            wifi=bool(opts.get("wifi")),
            beach=opts.get("beach") if opts.get("beach") in ("nah", "direkt") else "",
            travel_types=list(opts.get("travel_types") or []),
            luggage=_money(opts.get("luggage"), DEFAULT_LUGGAGE),
            transfer=_money(opts.get("transfer"), DEFAULT_TRANSFER),
            destinations=split_list(opts.get("destinations")),
        )


def _money(value, default: float) -> float:
    """An amount from the settings; missing = default, 0 = nothing added."""
    if value is None or value == "":
        return float(default)
    try:
        return max(0.0, round(float(value), 2))
    except (TypeError, ValueError):
        return float(default)


@dataclass
class Offer:
    """A bookable trip found for exactly this Search.

    kind 'pauschal': a package of one provider. kind 'flughotel': a flight and a hotel booked
    separately; then `flight` holds the flight, `url` is the hotel, and the price is the whole
    trip: flight + hotel + luggage + transfer (each part as a total for the group).
    """

    provider: str
    hotel: str
    price_per_person: float
    adults: int
    url: str
    location: str | None = None  # 'Italien, Kalabrien, Capo Vaticano'
    stars: float | None = None
    nights: int | None = None
    start_date: str | None = None  # ISO date of the cheapest departure in the period
    room: str | None = None
    board: str | None = None
    departure: str | None = None
    wifi: bool = False
    beach: str | None = None  # 'direkt' (Direkte Strandlage) or 'nah' (Strand nearby)
    discount_percent: int | None = None
    regular_price: float | None = None  # per person, before the discount
    rating: float | None = None  # HolidayCheck suns (of 6)
    image: str | None = None
    kind: str = KIND_PACKAGE
    flight: dict | None = None  # sources/ryanair.parse_fares
    hotel_price: float | None = None  # all travellers, all nights
    luggage: float | None = None
    transfer: float | None = None
    airport_km: float | None = None  # hotel - destination airport
    coordinates: list[float] | None = None  # [latitude, longitude] of the hotel

    @property
    def id(self) -> str:
        return f"{self.provider}:{self.url.split('?')[0]}:{self.start_date or ''}:{self.nights or ''}"

    @property
    def price_total(self) -> float:
        return round(self.price_per_person * self.adults, 2)

    @property
    def types(self) -> list[str]:
        return offer_types(self)

    @property
    def price_per_day(self) -> float | None:
        """Per person and day: n nights are n + 1 travel days."""
        return round(self.price_per_person / (self.nights + 1), 2) if self.nights else None

    def as_dict(self) -> dict:
        return {
            **asdict(self), "id": self.id, "price_total": self.price_total,
            "types": self.types, "price_per_day": self.price_per_day,
        }


@dataclass
class Tip:
    """A deal tip from a travel blog: not bookable as such, a hint to look at."""

    source: str
    title: str
    url: str
    published: str | None = None  # ISO date
    price: float | None = None  # the price named in the title, if any
    categories: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return f"{self.source}:{self.url}"

    @property
    def types(self) -> list[str]:
        return tip_types(self)

    @property
    def days(self) -> int | None:
        """'8 Tage …' in the title; '3 Nächte' counts as 4 days."""
        m = re.search(r"(\d{1,2})\s*(Tage|Nächte|Naechte)", self.title)
        if not m:
            return None
        return int(m.group(1)) + (1 if m.group(2) != "Tage" else 0) or None

    @property
    def price_per_day(self) -> float | None:
        return round(self.price / self.days, 2) if self.price and self.days else None

    def as_dict(self) -> dict:
        return {**asdict(self), "id": self.id, "types": self.types, "price_per_day": self.price_per_day}


# ------------------------------------------------------------------ parsing helpers
def clean(text: str | None) -> str | None:
    """Text of an HTML fragment: tags out, entities decoded, spaces collapsed."""
    if text is None:
        return None
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    return text or None


def parse_price(text: str | None) -> float | None:
    """'€ 1.274,-' -> 1274.0, '520,50' -> 520.5"""
    if not text:
        return None
    m = re.search(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}|-+))?", text)
    if not m:
        return None
    euros = int(m.group(1).replace(".", ""))
    cents = m.group(2) if m.group(2) and m.group(2)[0].isdigit() else "0"
    return round(euros + int(cents.ljust(2, "0")) / 100, 2)


def parse_date(text: str | None) -> str | None:
    """First date in the text as ISO: '1.7.2027' or '22.09.27'."""
    m = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2})\b", text or "")
    if not m:
        return None
    day, month, year = int(m.group(1)), int(m.group(2)), m.group(3)
    year_n = int(year) + (2000 if len(year) == 2 else 0)
    try:
        return date(year_n, month, day).isoformat()
    except ValueError:
        return None


# ------------------------------------------------------------------ alarm rules
def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def split_list(raw: str | None) -> list[str]:
    return [x.strip() for x in (raw or "").split(",") if x.strip()]


def matches_destination(text: str, destinations: list[str]) -> bool:
    """True if every word of one wish ('Kreta', 'Rotes Meer') is in the text."""
    haystack = fold(text)
    words = re.compile(r"[\w-]+")
    return any(
        all(w in haystack for w in words.findall(fold(re.sub(r"\([^)]*\)", " ", wish))))
        for wish in destinations if re.sub(r"\([^)]*\)", " ", wish).strip()
    )


def within_limit(offer: Offer, limit: float | None, mode: str) -> bool:
    if not limit:
        return True
    price = offer.price_total if mode == "total" else offer.price_per_person
    return price <= limit


def board_code(board: str | None) -> str | None:
    """'Halbpension Plus' -> 'hp', 'Alles Inklusive' -> 'ai', 'Ohne Verpflegung' -> None."""
    text = fold(board or "")
    if "inklusiv" in text or "inclusive" in text:
        return "ai"
    if "vollpension" in text:
        return "vp"
    if "halbpension" in text:
        return "hp"
    if "fruhstuck" in text:
        return "fs"
    return None


def fits_search(offer: Offer, search: Search) -> bool:
    """Check again what the provider's filter should already have done: only what was asked for."""
    if search.min_stars and (offer.stars or 0) < search.min_stars:
        return False
    if search.wifi and not offer.wifi:
        return False
    if search.beach == "direkt" and offer.beach != "direkt":
        return False
    if search.beach == "nah" and offer.beach is None:
        return False
    if search.boards and board_code(offer.board) not in search.boards:
        return False
    if not fits_types(offer.types, search.travel_types):
        return False
    if offer.nights and not (search.nights_min <= offer.nights <= search.nights_max):
        return False
    if offer.start_date and not (search.date_from <= offer.start_date <= search.date_to):
        return False
    return True


def is_match(offer: Offer, destinations: list[str], limit: float | None, mode: str) -> bool:
    """Alarm rule for offers: in a wished destination (if any) and within the price limit (if set).

    Neither set: no alarm, the offers are only listed.
    """
    if not destinations and not limit:
        return False
    if destinations and not matches_destination(f"{offer.hotel} {offer.location or ''}", destinations):
        return False
    return within_limit(offer, limit, mode)


def tip_matches(tip: Tip, destinations: list[str]) -> bool:
    """A tip raises an alarm only for a wished destination: tips have no reliable price per person."""
    return bool(destinations) and matches_destination(f"{tip.title} {' '.join(tip.categories)}", destinations)


# ------------------------------------------------------------------ travel types
# words (folded: lower case, no accents) that put an offer or a tip into a travel type
_CITIES = (
    "rom", "paris", "london", "barcelona", "madrid", "lissabon", "prag", "budapest", "amsterdam", "berlin", "athen",
    "istanbul", "krakau", "kopenhagen", "stockholm", "oslo", "dublin", "edinburgh", "florenz", "venedig", "mailand",
    "neapel", "porto", "sevilla", "valencia", "brussel", "hamburg", "munchen", "nurnberg", "dresden", "leipzig",
    "koln", "new york", "helsinki", "riga", "tallinn", "vilnius", "zagreb", "belgrad", "sofia", "bukarest",
    "warschau", "danzig", "marrakesch", "dubai", "wien", "salzburg", "verona", "bologna", "malaga",
)
_TYPE_WORDS = {
    "stadt": ("stadtetrip", "stadtereise", "stadtreise", "citytrip", "city trip", "kurztrip", "stadtzentrum", "altstadt"),
    "kultur": ("rundreise", "kultur", "museum", "festival", "christkind", "weihnachtsmarkt", "adventmarkt", " oper ",
               "konzert", "musical", "sightseeing", "ausstellung", "of lights"),
    # words with spaces around them count only as whole words (" kos " is not "kosten")
    "fern": ("fernreise", "asien", "indischer ozean", "karibik", "thailand", "malediven", "mauritius", "seychellen",
             "sri lanka", "bali", "indonesien", "vietnam", "mexiko", "dominikanische", "kuba", "jamaika", "bahamas",
             "kenia", "tansania", "sansibar", "sudafrika", " usa ", "kanada", "brasilien", "japan", "china", "indien",
             "philippinen", "new york", "florida", "kalifornien", "australien"),
    "wellness": ("wellness", "therme", " spa ", "sauna", "kurhotel", "beauty"),
    "ski": ("skiurlaub", " ski ", "skigebiet", "piste", "winterurlaub", "schnee", "skipass"),
    "bade": ("strand", "beach", "badeurlaub", "baden", "insel", "meer", "all inclusive", "sonnenstrand", "kreta",
             "mallorca", "rhodos", " kos ", "zypern", "antalya", "hurghada", "kanaren", "teneriffa", "gran canaria",
             "fuerteventura", "lanzarote", "ibiza", "korfu", "zakynthos", "mykonos", "santorini", "sardinien",
             "sizilien", "kroatien", "riviera", "costa", "algarve", "malta", "madeira", "kapverden"),
}
# countries of the package holidays that are beach holidays as a rule
_BEACH_COUNTRIES = (
    "turkei", "griechenland", "spanien", "agypten", "zypern", "bulgarien", "kroatien", "italien", "portugal",
    "tunesien", "malta", "kap verde", "montenegro", "albanien", "marokko", "vereinigte arabische emirate",
)


def _words_in(text: str) -> list[str]:
    haystack = " " + re.sub(r"[^\w]+", " ", fold(text)) + " "  # words between single spaces
    found = [key for key, words in _TYPE_WORDS.items() if any(w in haystack for w in words)]
    if "stadt" not in found and any(re.search(rf"\b{re.escape(c)}\b", haystack) for c in _CITIES):
        found.append("stadt")
    return found


def offer_types(offer: Offer) -> list[str]:
    """Package holiday (flight + hotel): a beach holiday unless it is clearly a city trip."""
    text = f"{offer.hotel} {offer.location or ''}"
    types = _words_in(text)
    country = fold((offer.location or "").split(",")[0])
    if offer.beach or any(country.startswith(c) for c in _BEACH_COUNTRIES):
        types.append("bade")
    if not types:
        types.append("bade")
    types = [t for t in types if not (t == "stadt" and offer.beach)]  # a beach hotel in Antalya is no city trip
    return sorted(set(types), key=list(_TYPE_WORDS).index)


def tip_types(tip: Tip) -> list[str]:
    """From the blog's categories and the title; none found = no travel type."""
    types = _words_in(f"{tip.title} {' '.join(tip.categories)}")
    return sorted(set(types), key=list(_TYPE_WORDS).index)


def fits_types(types: list[str], wished: list[str]) -> bool:
    return not wished or bool(set(types) & set(wished))


# ------------------------------------------------------------------ mega deals
_MEGA_WORDS = ("schnapper", "preisfehler", "error fare", "mega-deal", "megadeal", "mega deal", "knaller", "hammer")


def mega_reason(item: Offer | Tip, per_day: float | None, discount: int | None) -> str | None:
    """Why this is a mega deal, or None. Filters, price limit and destinations do not matter here."""
    if discount and isinstance(item, Offer) and (item.discount_percent or 0) >= discount:
        return f"−{item.discount_percent} %"
    if per_day and item.price_per_day is not None and item.price_per_day <= per_day:
        return f"{item.price_per_day:.0f} € pro Tag"
    if per_day and isinstance(item, Tip) and any(w in fold(item.title) for w in _MEGA_WORDS):
        return "Schnapper"
    return None
