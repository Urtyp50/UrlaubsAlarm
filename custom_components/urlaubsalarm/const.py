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
# --- Flug + Hotel: added to flight and hotel, so the price is the whole trip
CONF_LUGGAGE = "luggage"  # € per person and flight (there and back = 2 flights)
CONF_TRANSFER = "transfer"  # € for the group, airport - hotel and back

PROVIDER_BILLA = "billa"
PROVIDER_RESTPLATZBOERSE = "restplatzboerse"
PROVIDER_HOFER = "hofer"
PROVIDER_LIDL = "lidl"
PROVIDER_FLIGHT_HOTEL = "flughotel"  # Ryanair flight + hotel of restplatzbörse.at, booked separately
PROVIDER_TUI = "tui"  # read through restplatzbörse.at: tui.at blocks automated searches

PROVIDER_NAMES = {
    PROVIDER_BILLA: "BILLA Reisen / PENNY Reisen",
    PROVIDER_RESTPLATZBOERSE: "restplatzbörse.at",
    PROVIDER_HOFER: "HOFER REISEN",
    PROVIDER_LIDL: "Lidl Reisen",
    PROVIDER_TUI: "TUI (über restplatzbörse.at)",
    PROVIDER_FLIGHT_HOTEL: "Ryanair + Hotel (restplatzbörse.at)",
}
PACKAGE_PROVIDERS = [PROVIDER_BILLA, PROVIDER_RESTPLATZBOERSE, PROVIDER_HOFER, PROVIDER_LIDL, PROVIDER_TUI]
FLIGHT_HOTEL_PROVIDERS = [PROVIDER_FLIGHT_HOTEL]

# the two kinds of trips (tabs of the card)
KIND_PACKAGE = "pauschal"
KIND_FLIGHT_HOTEL = "flughotel"
KINDS = {KIND_PACKAGE: "Pauschalreise", KIND_FLIGHT_HOTEL: "Flug + Hotel"}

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
DEFAULT_LUGGAGE = 35  # a checked bag of about 20 kg at Ryanair, per person and flight
DEFAULT_TRANSFER = 80  # taxi or shuttle for the group, there and back
FLIGHT_HOTEL_DESTINATIONS = 12  # the cheapest flight destinations that get a hotel search
FLIGHT_HOTEL_RADIUS_KM = 50  # hotels at most this far from the destination airport
FLIGHT_HOTEL_PER_FLIGHT = 5  # cheapest hotels kept per flight
MIN_HOTEL_NIGHT = 8  # € per person and night: below this, a hotel price is a data error, not an offer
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
