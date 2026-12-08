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
    shown = set(re.findall(r"(\w+): \"", re.search(r"const PROVIDERS = \{([^}]*)\}", app).group(1)))
    assert keys and keys == shown
