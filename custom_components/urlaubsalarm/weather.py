"""Beach weather at the destination, for the dates of the trip (Open-Meteo, free, no key).

A beach holiday is only a mega deal when it is warm enough to swim there while you are there:
- departure within the next 16 days: the weather forecast for the days of the trip
- later: the weather of the same days one year earlier (as a guide to the season)

No Home Assistant imports, no network: the engine fetches, these functions build the addresses
and read the answers.
"""

from __future__ import annotations

from datetime import date, timedelta
from urllib.parse import urlencode

from .models import Offer, fold

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

FORECAST_DAYS = 16  # how far the forecast reaches
ARCHIVE_DELAY = 7  # days the archive lags behind
BEACH_MIN_TEMP = 24.0  # °C: the mean of the daily highs during the trip
RAINY_DAY_MM = 2.0  # a day with at least this much rain is a rainy day
BEACH_MAX_RAINY_SHARE = 0.4  # at most this share of the days rainy

# travel types that make a trip something other than a beach holiday ('fern' + 'bade' still is one)
_NOT_BEACH = {"stadt", "kultur", "ski", "wellness"}


def is_beach_holiday(types: list[str]) -> bool:
    return "bade" in types and not _NOT_BEACH & set(types)


def place_names(location: str | None) -> list[str]:
    """'Türkei, Türkische Riviera, Side' -> ['Side', 'Türkische Riviera', 'Türkei']: most precise first."""
    parts = [p.strip() for p in (location or "").split(",") if p.strip()]
    return list(reversed(parts))


def geocode_url(name: str) -> str:
    return f"{GEOCODE_URL}?{urlencode({'name': name, 'count': 10, 'language': 'de', 'format': 'json'})}"


def parse_geocode(data: dict, country: str | None) -> tuple[float, float] | None:
    """The first place found in the offer's country (any country when the offer names none)."""
    wanted = fold(country or "")
    for hit in data.get("results") or []:
        if wanted and fold(hit.get("country") or "") != wanted:
            continue
        if hit.get("latitude") is not None and hit.get("longitude") is not None:
            return float(hit["latitude"]), float(hit["longitude"])
    return None


def trip_days(offer: Offer) -> tuple[date, date] | None:
    if not offer.start_date or not offer.nights:
        return None
    try:
        start = date.fromisoformat(offer.start_date[:10])
    except ValueError:
        return None
    return start, start + timedelta(days=offer.nights)


def weather_url(lat: float, lon: float, start: date, end: date, today: date) -> tuple[str, str]:
    """Address of the daily weather for the trip, and what it is: 'Vorhersage' or 'Vorjahr'."""
    params = {"latitude": round(lat, 2), "longitude": round(lon, 2), "daily": "temperature_2m_max,precipitation_sum", "timezone": "auto"}
    last_forecast = today + timedelta(days=FORECAST_DAYS - 1)
    if start <= last_forecast:
        params |= {"start_date": max(start, today).isoformat(), "end_date": min(end, last_forecast).isoformat()}
        return f"{FORECAST_URL}?{urlencode(params)}", "Vorhersage"
    while end > today - timedelta(days=ARCHIVE_DELAY):  # the same days of an earlier year
        start, end = start - timedelta(days=365), end - timedelta(days=365)
    params |= {"start_date": start.isoformat(), "end_date": end.isoformat()}
    return f"{ARCHIVE_URL}?{urlencode(params)}", "Vorjahr"


def parse_weather(data: dict, source: str) -> dict | None:
    """Mean daily high and rainy days; None when the answer holds no usable days."""
    daily = data.get("daily") or {}
    highs = daily.get("temperature_2m_max") or []
    rain = daily.get("precipitation_sum") or []
    days = [(t, r) for t, r in zip(highs, rain + [None] * (len(highs) - len(rain))) if t is not None]
    if not days:
        return None
    temp = sum(t for t, _ in days) / len(days)
    rainy = sum(1 for _, r in days if r is not None and r >= RAINY_DAY_MM)
    return {"temp": round(temp, 1), "rainy_days": rainy, "days": len(days), "source": source}


def is_beach_weather(weather: dict) -> bool:
    return weather["temp"] >= BEACH_MIN_TEMP and weather["rainy_days"] <= weather["days"] * BEACH_MAX_RAINY_SHARE
