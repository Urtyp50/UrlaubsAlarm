"""urlaubstracker.at: deal tips from the RSS feed (a blog, so tips, not bookable offers)."""

from __future__ import annotations

from email.utils import parsedate_to_datetime
import re
import xml.etree.ElementTree as ET

from ..models import Tip, clean

URL = "https://www.urlaubstracker.at/feed/"
SOURCE = "urlaubstracker"


def _price(title: str) -> float | None:
    """'... nur 1896 €' / 'ab nur 118€' / 'für 72€' -> the price in the title."""
    m = re.search(r"(\d{1,3}(?:\.\d{3})+|\d+)\s?€", title)
    return float(m.group(1).replace(".", "")) if m else None


def parse(feed: str) -> list[Tip]:
    try:
        root = ET.fromstring(feed.encode("utf-8") if isinstance(feed, str) else feed)
    except ET.ParseError as err:
        raise ValueError(f"urlaubstracker.at: feed unreadable ({err})") from err
    tips = []
    for item in root.iter("item"):
        title = clean(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        if not title or not link.startswith("https://"):
            continue
        published = None
        if raw := item.findtext("pubDate"):
            try:
                published = parsedate_to_datetime(raw).date().isoformat()
            except (TypeError, ValueError):
                published = None
        tips.append(
            Tip(
                source=SOURCE,
                title=title,
                url=link,
                published=published,
                price=_price(title),
                categories=[c for c in (clean(x.text) for x in item.findall("category")) if c],
            )
        )
    return tips
