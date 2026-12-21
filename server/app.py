"""UrlaubsAlarm server for Docker (e.g. a Synology NAS): the web app plus a live search.

Browsers may not query the travel shops themselves, so the web app asks this server.

    GET  /                      the web app
    GET  /api/settings          the saved search (shared by everyone using this server)
    POST /api/settings          save the search (JSON), answers with the checked settings
    GET  /api/offers            result for the saved search (cached, refreshed in the background)
    GET  /api/offers?fresh=1    search again now

Only the Python standard library is used. Settings and the last result are kept in DATA_DIR.
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import logging
import mimetypes
import os
from pathlib import Path
import threading
import time
from typing import Any

import search

WEB_DIR = Path(os.environ.get("WEB_DIR", Path(__file__).parent / "web")).resolve()
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
PORT = int(os.environ.get("PORT", "8080"))
REFRESH_HOURS = float(os.environ.get("REFRESH_HOURS", "6"))
SETTINGS_TOKEN = os.environ.get("SETTINGS_TOKEN", "").strip()  # empty: saving needs no token (home network)
MIN_FRESH_SECONDS = 120  # a new search at most every 2 minutes per setting, protects the providers

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
_LOG = logging.getLogger("urlaubsalarm")

_lock = threading.Lock()  # one search at a time
_state: dict[str, Any] = {"result": None, "key": None, "at": 0.0}


def _settings_path() -> Path:
    return DATA_DIR / "settings.json"


def load_settings() -> dict[str, Any]:
    try:
        raw = json.loads(_settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return search.defaults()
    return search.validate(search.with_new_providers(raw))


def save_settings(raw: dict[str, Any]) -> dict[str, Any]:
    opts = search.validate(raw)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = _settings_path().with_suffix(".tmp")
    stored = {**opts, "known_providers": list(search.PROVIDER_NAMES)}  # new providers later start switched on
    tmp.write_text(json.dumps(stored, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(_settings_path())
    return opts


def _key(opts: dict[str, Any]) -> str:
    return json.dumps(opts, sort_keys=True)


def result(fresh: bool = False) -> dict[str, Any]:
    """The result for the saved settings: from memory, from disk, or a new search."""
    opts = load_settings()
    key = _key(opts)
    with _lock:
        if _state["result"] is None:
            try:  # result of the last run survives a container restart
                cached = json.loads((DATA_DIR / "result.json").read_text(encoding="utf-8"))
                _state.update(result=cached["result"], key=cached["key"], at=cached["at"])
            except (OSError, ValueError, KeyError):
                pass
        age = time.time() - _state["at"]
        same = _state["key"] == key
        if same and _state["result"] is not None and (age < MIN_FRESH_SECONDS or (not fresh and age < REFRESH_HOURS * 3600)):
            return _state["result"]
        _LOG.info("Suche: %s Erwachsene, %s bis %s", opts["adults"], opts["date_from"], opts["date_to"])
        data = search.run(opts)
        _state.update(result=data, key=key, at=time.time())
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            (DATA_DIR / "result.json").write_text(json.dumps({"result": data, "key": key, "at": _state["at"]}, ensure_ascii=False), encoding="utf-8")
        except OSError as err:
            _LOG.warning("Ergebnis nicht gespeichert: %s", err)
        _LOG.info("%d Angebote, %d Tipps, Fehler: %s", len(data["offers"]), len(data["tips"]), list(data["errors"]) or "-")
        return data


def _background() -> None:
    """Search the saved settings regularly, so the app opens with a fresh result."""
    while True:
        try:
            result(fresh=True)
        except Exception:  # noqa: BLE001
            _LOG.exception("Hintergrundsuche fehlgeschlagen")
        time.sleep(REFRESH_HOURS * 3600)


class Handler(BaseHTTPRequestHandler):
    server_version = "UrlaubsAlarm"

    def log_message(self, fmt: str, *args) -> None:  # quieter than the default
        if not self.path.startswith(("/icons", "/urlaubsalarm-card.js", "/app.js", "/sw.js")):
            _LOG.info("%s %s", self.command, self.path.split("?")[0])

    def _send(self, status: int, body: bytes, ctype: str, cache: str = "no-cache") -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: Any, status: int = 200) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        path, _, query = self.path.partition("?")
        if path == "/api/settings":
            return self._json(load_settings())
        if path == "/api/offers":
            try:
                return self._json(result(fresh="fresh=1" in query.split("&")))
            except Exception:  # noqa: BLE001
                _LOG.exception("Suche fehlgeschlagen")
                return self._json({"error": "Suche fehlgeschlagen, siehe Container-Log"}, 500)
        if path == "/api/health":
            return self._json({"ok": True, "version": search.VERSION})
        file = (WEB_DIR / (path.lstrip("/") or "index.html")).resolve()
        if WEB_DIR not in file.parents and file != WEB_DIR or not file.is_file():
            return self._send(404, b"Nicht gefunden", "text/plain; charset=utf-8")
        ctype = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        if file.suffix == ".webmanifest":
            ctype = "application/manifest+json"
        if ctype.startswith("text/") or ctype.endswith(("javascript", "json")):
            ctype += "; charset=utf-8"
        body = file.read_bytes()
        if file.suffix == ".html":  # scripts carry the version, so an old copy in a cache (e.g. Cloudflare) is never used
            body = body.replace(b"__VERSION__", search.VERSION.encode())
        self._send(200, body, ctype)

    def do_POST(self) -> None:  # noqa: N802
        if self.path.split("?")[0] != "/api/settings":
            return self._send(404, b"Nicht gefunden", "text/plain; charset=utf-8")
        # a browser sends a text/plain form without a preflight: only JSON is accepted, so other sites cannot save
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            return self._json({"error": "Content-Type muss application/json sein"}, 415)
        if SETTINGS_TOKEN:
            given = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
            if not hmac.compare_digest(given.encode(), SETTINGS_TOKEN.encode()):
                return self._json({"error": "Anmeldung nötig"}, 401)
        length = int(self.headers.get("Content-Length") or 0)
        if length > 20000:
            return self._json({"error": "zu groß"}, 413)
        try:
            raw = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(raw, dict):
                raise ValueError
        except ValueError:
            return self._json({"error": "ungültige Einstellungen"}, 400)
        return self._json(save_settings(raw))


def main() -> None:
    threading.Thread(target=_background, daemon=True).start()
    _LOG.info("UrlaubsAlarm läuft auf Port %d (Web-App aus %s, Daten in %s)", PORT, WEB_DIR, DATA_DIR)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
