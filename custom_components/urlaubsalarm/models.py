"""Search, offers, tips and the rules that decide which ones raise an alarm.

No Home Assistant imports here: the readers, the web app builder and the tests use this module as is.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
import html
import re
import unicodedata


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
        )


@dataclass
class Offer:
    """A bookable package found by a provider's search for exactly this Search."""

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

    @property
    def id(self) -> str:
        return f"{self.provider}:{self.url.split('?')[0]}:{self.start_date or ''}:{self.nights or ''}"

    @property
    def price_total(self) -> float:
        return round(self.price_per_person * self.adults, 2)

    def as_dict(self) -> dict:
        return {**asdict(self), "id": self.id, "price_total": self.price_total}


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

    def as_dict(self) -> dict:
        return {**asdict(self), "id": self.id}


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
        all(w in haystack for w in words.findall(fold(wish))) for wish in destinations if wish.strip()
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
