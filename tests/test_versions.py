"""Integration, card and web app share one version number."""

import json
from pathlib import Path
import re

ROOT = Path(__file__).parents[1]


def test_one_version_everywhere():
    integration = json.loads((ROOT / "custom_components/urlaubsalarm/manifest.json").read_text(encoding="utf-8"))["version"]
    card = re.search(r'const VERSION = "([^"]+)"', (ROOT / "custom_components/urlaubsalarm/frontend/urlaubsalarm-card.js").read_text(encoding="utf-8")).group(1)
    web = re.search(r'const VERSION = "urlaubsalarm-([^"]+)"', (ROOT / "pwa/site/sw.js").read_text(encoding="utf-8")).group(1)
    assert integration == card == web, f"Integration {integration}, Karte {card}, Web-App {web}"


def test_translations_have_every_field():
    base = ROOT / "custom_components/urlaubsalarm"
    strings = json.loads((base / "strings.json").read_text(encoding="utf-8"))
    for lang in ("de", "en"):
        t = json.loads((base / f"translations/{lang}.json").read_text(encoding="utf-8"))
        assert t["config"]["step"]["user"]["data"].keys() == strings["config"]["step"]["user"]["data"].keys(), lang
        assert t["entity"]["sensor"].keys() == strings["entity"]["sensor"].keys(), lang


def test_web_app_knows_every_provider():
    const = (ROOT / "custom_components/urlaubsalarm/const.py").read_text(encoding="utf-8")
    app = (ROOT / "pwa/site/app.js").read_text(encoding="utf-8")
    keys = set(re.findall(r'^PROVIDER_\w+ = "(\w+)"', const, re.M))
    shown = set()
    for name in ("PROVIDERS", "FLIGHT_HOTEL"):  # package providers and flight + hotel
        shown |= set(re.findall(r"(\w+): \"", re.search(rf"const {name} = \{{([^}}]*)\}}", app).group(1)))
    assert keys and keys == shown


def test_every_screen_knows_the_travel_types():
    const = (ROOT / "custom_components/urlaubsalarm/const.py").read_text(encoding="utf-8")
    keys = re.findall(r'^    "(\w+)": "[^"]+",$', const.split("TRAVEL_TYPES = {")[1].split("}")[0], re.M)
    for file in ("pwa/site/app.js", "custom_components/urlaubsalarm/frontend/urlaubsalarm-card.js"):
        js = (ROOT / file).read_text(encoding="utf-8")
        block = re.search(r"(?:TRAVEL_TYPES|TYPES) = \{([^}]*)\}", js).group(1)
        assert re.findall(r"(\w+): \"", block) == keys, file
