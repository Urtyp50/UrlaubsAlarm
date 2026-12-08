"""Constants for UrlaubsAlarm."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "urlaubsalarm"

# --- search (what a bookable offer must fit)
CONF_PROVIDERS = "providers"
CONF_ADULTS = "adults"
CONF_DATE_FROM = "date_from"  # earliest departure
CONF_DATE_TO = "date_to"  # latest return
CONF_NIGHTS_MIN = "nights_min"
CONF_NIGHTS_MAX = "nights_max"
CONF_AIRPORTS = "airports"
CONF_MIN_STARS = "min_stars"
CONF_BOARDS = "boards"
CONF_WIFI = "wifi"
CONF_BEACH = "beach"  # BEACH_ANY, BEACH_NEAR or BEACH_DIRECT
CONF_TRAVEL_TYPES = "travel_types"  # keys of TRAVEL_TYPES, empty = any
# --- alarm
CONF_PRICE_LIMIT = "price_limit"
CONF_PRICE_MODE = "price_mode"  # PRICE_PER_PERSON or PRICE_TOTAL
CONF_DESTINATIONS = "destinations"  # wished destinations, comma separated ('Kreta, Rotes Meer')
CONF_TIPS = "tips"  # urlaubstracker.at deal tips
CONF_NOTIFY_ENTITY = "notify_entity"
# --- mega deals: shown and announced whatever the filters say (0 = off)
CONF_MEGA_PER_DAY = "mega_per_day"  # at most this price per person and day
CONF_MEGA_DISCOUNT = "mega_discount"  # at least this discount in percent

PROVIDER_BILLA = "billa"
PROVIDER_RESTPLATZBOERSE = "restplatzboerse"
PROVIDER_HOFER = "hofer"
PROVIDER_LIDL = "lidl"
PROVIDER_TUI = "tui"  # read through restplatzbörse.at: tui.at blocks automated searches

PROVIDER_NAMES = {
    PROVIDER_BILLA: "BILLA Reisen / PENNY Reisen",
    PROVIDER_RESTPLATZBOERSE: "restplatzbörse.at",
    PROVIDER_HOFER: "HOFER REISEN",
    PROVIDER_LIDL: "Lidl Reisen",
    PROVIDER_TUI: "TUI (über restplatzbörse.at)",
}

BEACH_ANY = ""
BEACH_NEAR = "nah"
BEACH_DIRECT = "direkt"
BEACHES = {"egal": "egal", BEACH_NEAR: "am Strand oder in Strandnähe", BEACH_DIRECT: "direkte Strandlage"}

TRAVEL_TYPES = {
    "bade": "Badeurlaub",
    "stadt": "Städtetrip",
    "kultur": "Kultur & Rundreise",
    "fern": "Fernreise",
    "wellness": "Wellness",
    "ski": "Winter & Ski",
}

PRICE_PER_PERSON = "per_person"
PRICE_TOTAL = "total"

AIRPORTS = {
    "VIE": "Wien",
    "GRZ": "Graz",
    "LNZ": "Linz",
    "SZG": "Salzburg",
    "INN": "Innsbruck",
    "KLU": "Klagenfurt",
    "BTS": "Bratislava",
    "MUC": "München",
    "LJU": "Ljubljana",
}

BOARDS = {
    "fs": "Frühstück",
    "hp": "Halbpension",
    "vp": "Vollpension",
    "ai": "All inclusive",
}

DEFAULT_PROVIDERS = list(PROVIDER_NAMES)  # all of them
DEFAULT_ADULTS = 4
DEFAULT_NIGHTS = 7
DEFAULT_AIRPORTS = ["VIE"]
DEFAULT_PRICE_MODE = PRICE_PER_PERSON
DEFAULT_MEGA_PER_DAY = 40
DEFAULT_MEGA_DISCOUNT = 40
MEGA_BANNERS = 3  # at most this many mega deal banners at once

UPDATE_INTERVAL = timedelta(hours=6)
REQUEST_TIMEOUT = 60
MAX_PAGES = 3  # 60 hotels per page, cheapest first

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130.0 Safari/537.36 UrlaubsAlarm-HomeAssistant"
)

EVENT_NEW_OFFER = f"{DOMAIN}_new_offer"
EVENT_NEW_TIP = f"{DOMAIN}_new_tip"
EVENT_MEGA_DEAL = f"{DOMAIN}_mega_deal"
SERVICE_REFRESH = "refresh"

STATIC_URL = "/urlaubsalarm_static"

STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}.cache"
