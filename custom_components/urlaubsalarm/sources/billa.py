"""BILLA Reisen (penny-reisen.at leads here too): the package search 'Flug + Hotel'.

The search is a plain page: travellers, period, nights, airports and filters go into the address,
the result lists one hotel per entry with its cheapest bookable offer for exactly this search,
cheapest first, 60 per page (ppn=0, 1, ...).

Address parameters (found from the filter form of the site, Dec 2026):
  psdf / pedf     earliest departure / latest return (ISO dates)
  pnnfl / pnnfh   nights from / to
  psbbr           travellers of the room, 'pna=4&pnc=0' = 4 adults, no children
  pdaf            departure airports 'VIE,GRZ'
  phcf            hotel category from (stars)
  pbtf            boards 'fs,hp,vp,ai'
  pgt             hotel features 'wlan,atbeach' (atbeach = at or near the beach)
  pdm=pp          prices per person
  ppn             page, from 0
"""

from __future__ import annotations

import re
from urllib.parse import quote, urlencode

from ..const import PROVIDER_BILLA
from ..models import Offer, Search, clean, parse_date, parse_price

BASE = "https://www.billareisen.at"
SEARCH_PATH = "/Pauschalreisen/Angebote.html"

_PRODUCT = re.compile(r'<div class="ITS_OBJ_product">(.*?)(?=<div class="ITS_OBJ_product">|</form>|$)', re.S)


def search_url(search: Search, page: int = 0) -> str:
    params = {
        "bdid": "ib",
        "pttid": "PF",  # Flug + Hotel
        "dft": "apx",
        "psdf": search.date_from,
        "pedf": search.date_to,
        "pnnfl": search.nights_min,
        "pnnfh": search.nights_max,
        "ps": "pr",  # sort by price
        "pdm": "pp",
    }
    if search.airports:
        params["pdaf"] = ",".join(search.airports)
    if search.min_stars:
        params["phcf"] = search.min_stars
    if search.boards:
        params["pbtf"] = ",".join(search.boards)
    features = [f for f, on in (("wlan", search.wifi), ("atbeach", bool(search.beach))) if on]
    if features:
        params["pgt"] = ",".join(features)
    if page:
        params["ppn"] = page
    rooms = quote(f"pna={search.adults}&pnc=0", safe="")
    return f"{BASE}{SEARCH_PATH}?{urlencode(params, safe=',')}&psbbr={rooms}"


def _field(block: str, pattern: str) -> str | None:
    m = re.search(pattern, block, re.S)
    return clean(m.group(1)) if m else None


def _absolute(url: str) -> str:
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return BASE + url
    return url


def parse(page: str, adults: int) -> list[Offer]:
    """Offers of one result page. An empty result is fine, a page without the result list is not."""
    if 'class="ITS_MOD_hotellist' not in page and "ITS_OBJ_product" not in page:
        raise ValueError("BILLA Reisen: no result list found, page layout changed?")
    offers: dict[str, Offer] = {}
    for block in _PRODUCT.findall(page):
        offer = _to_offer(block, adults)
        if offer:
            offers.setdefault(offer.id, offer)
    return list(offers.values())


def _to_offer(block: str, adults: int) -> Offer | None:
    price = parse_price(_field(block, r'class="ITS_price">(.*?)</span>'))
    link = re.search(r'product-desc__title">\s*<a href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
    if price is None or not link:
        return None  # no price: nothing bookable for this search
    hotel = clean(link.group(2))
    if not hotel:
        return None
    copy = _field(block, r'product-desc__copy[^"]*">(.*?)</p>') or ""
    # 'z.B. 7 Nächte, ab 1.7.2027, Doppelzimmer, Frühstück, ab Sofia'
    parts = [p.strip() for p in re.sub(r"^z\.\s?B\.\s*", "", copy).split(",")]
    nights = next((int(m.group(1)) for p in parts if (m := re.match(r"(\d+) Nächte?", p))), None)
    start = next((parse_date(p) for p in parts if p.startswith("ab ") and parse_date(p)), None)
    departure = next(
        (p[3:] for p in reversed(parts) if p.startswith("ab ") and not parse_date(p)), None
    )
    rest = [p for p in parts if not re.match(r"\d+ Nächte?", p) and not p.startswith("ab ")]
    features = {t.strip() for t in re.findall(r'role="tooltip">\s*<span>([^<]+)</span>', block)}
    location = _field(block, r'ITS_OBJ_txt--singleline">(.*?)</div>')
    stars = re.search(r'itemprop="ratingValue" content="([\d.]+)"', block)
    rating = _field(block, r'sun--rating-value">(.*?)</span>')
    discount = re.search(r'callout__text">-(\d+)%', block)
    regular = parse_price(_field(block, r'txt-price--strikethrough">.*?txt-price__value">(.*?)</span>'))
    image = re.search(r'<img (?:data-)?src="([^"?]+)', block)
    return Offer(
        provider=PROVIDER_BILLA,
        hotel=hotel,
        price_per_person=price,
        adults=adults,
        url=_absolute(clean(link.group(1)) or ""),
        location=location.replace(" • ", ", ") if location else None,
        stars=float(stars.group(1)) if stars else None,
        nights=nights,
        start_date=start,
        room=rest[0] if rest else None,
        board=rest[1] if len(rest) > 1 else None,
        departure=departure,
        wifi="WLAN" in features,
        beach="direkt" if "Direkte Strandlage" in features else ("nah" if "Strand" in features else None),
        discount_percent=int(discount.group(1)) if discount else None,
        regular_price=regular,
        rating=float(rating.replace(",", ".")) if rating else None,
        image=_absolute(image.group(1)) if image else None,
    )
