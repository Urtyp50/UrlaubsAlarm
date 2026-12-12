<img src="custom_components/urlaubsalarm/brand/icon@2x.png" width="128" align="right" alt="">

# UrlaubsAlarm

[![Home Assistant Marketplace](https://img.shields.io/badge/Home%20Assistant-Marketplace-41BDF5.svg?logo=homeassistant&logoColor=white)](https://www.home-assistant.io/integrations/marketplace/)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2025.8%2B-18BCF2.svg?logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![Tests](https://github.com/Urtyp50/UrlaubsAlarm/actions/workflows/tests.yml/badge.svg)](https://github.com/Urtyp50/UrlaubsAlarm/actions/workflows/tests.yml)

Home-Assistant-Integration und Web-App, die für deine Reisenden, deinen Zeitraum, deine Dauer und deine Filter **buchbare Reisen** sucht. Sie schlägt Alarm, wenn ein Angebot in deinem Preislimit oder an deinem Wunschziel auftaucht. Es gibt zwei Bereiche (Reiter in der Karte):

- **Pauschalreise**: Flug + Hotel als ein Paket, bei österreichischen Reiseanbietern
- **Flug + Hotel**: Flug und Hotel **getrennt gebucht**, mit dem Preis der ganzen Reise (Flug + Hotel + Koffer + Transfer)

Die Schwester von [BierAlarm](https://github.com/Urtyp50/BierAlarm).

## Was es kann

### Pauschalreise

| Quelle | Was gelesen wird | Stand |
|---|---|---|
| BILLA Reisen / PENNY Reisen | Die Suche „Flug + Hotel“ von billareisen.at (penny-reisen.at leitet dorthin weiter), mit allen Filtern, nach Preis sortiert | ✅ |
| restplatzbörse.at | Die Pauschalreise-Suche von restplatzbörse.at über alle Reiseziele der Seite, günstigstes Angebot je Hotel, mit allen Filtern | ✅ |
| urlaubstracker.at | Deal-Tipps aus dem RSS-Feed. Das sind **Hinweise, keine buchbaren Angebote** für deine Suche. | ✅ |
| HOFER REISEN | Die Pauschalreise-Suche „Flug + Hotel“ von hofer-reisen.at, günstigstes Angebot je Hotel, mit allen Filtern (auch „direkt am Strand“) | ✅ |
| Lidl Reisen | Die Pauschalreise-Suche von lidl-reisen.at, mit allen Filtern. Lidl nennt den Abflughafen erst bei der Buchung, und „direkt am Strand“ kennt Lidl nicht (nur „Strand“). | ✅ |
| TUI | Die Pauschalreisen von TUI aus der Suche von restplatzbörse.at (nur Veranstalter TUI), mit allen Filtern. tui.at selbst sperrt automatische Abfragen, deshalb wird über restplatzbörse.at gebucht. | ✅ |

### Flug + Hotel

| Teil | Quelle | Was gelesen wird |
|---|---|---|
| Flug | Ryanair | Der günstigste Hin- und Rückflug je Ziel ab deinen Abflughäfen, für genau deine Reisenden, Nächte und deinen Zeitraum (die Tarifsuche von ryanair.com). Ein Ziel kommt nur, wenn auf dem Flug noch Plätze für alle frei sind. |
| Hotel | restplatzbörse.at | Für die 12 günstigsten Flugziele die Hotels im Umkreis von 50 km um den Zielflughafen, nur Hotel, für genau die Flugtermine und deine Reisenden, mit allen Hotel-Filtern (Sterne, Verpflegung, WLAN, Strand). Je Flug die 5 günstigsten. |

Der Preis ist **die ganze Reise** für alle Reisenden: Flug + Hotel (alle Nächte) + Aufgabegepäck (einstellbar, Standard 35 € je Person und Flug, also hin und zurück) + Transfer Flughafen–Hotel und zurück (einstellbar, Standard 80 € für alle). Ryanair-Preise enthalten nur ein kleines Handgepäck; 0 € beim Koffer heißt „nur Handgepäck“. Jede Kombination zeigt Flugzeiten, Entfernung des Hotels zum Flughafen und die Preisaufteilung, und hat **zwei Buchungsknöpfe**: „Flug buchen“ öffnet bei Ryanair genau diesen Flug für alle Reisenden, „Hotel buchen“ bei restplatzbörse.at genau dieses Hotel für die Flugtermine. Hotels mit offensichtlich falschem Preis (unter 8 € pro Person und Nacht) werden aussortiert.

Bucht ihr getrennt, gibt es keinen Pauschalreise-Schutz: Fällt der Flug aus, muss das Hotel trotzdem bezahlt werden (und umgekehrt).

**Nicht dabei**, weil sie automatische Abfragen sperren oder in ihrer robots.txt verbieten: Booking.com, Skyscanner, checkfelix, swoodoo (beide KAYAK), Opodo, Wizz Air. Dazu kommt: Preisvergleichsseiten verkaufen selbst nichts, ihre Preise sind nicht garantiert buchbar. Mit einem offiziellen Partner-Zugang (Booking.com Demand API, Skyscanner Travel API, KAYAK Affiliate) lassen sie sich nachrüsten.

### Für beide

**Nur buchbar:** Übernommen wird ein Angebot nur, wenn die Suche des Anbieters es für genau deine Angaben mit Preis liefert. Danach prüft UrlaubsAlarm selbst noch einmal Sterne, WLAN, Strand, Dauer und Zeitraum. Startseiten-Teaser („z. B. 2 Erwachsene …“) werden nie übernommen. Der Preis ist der Stand der letzten Suche und wird beim Buchen beim Anbieter bestätigt.

### Einstellungen

- **Reisende**: Anzahl Erwachsene (Standard 4)
- **Zeitraum**: frühester Abflug und späteste Rückkehr
- **Dauer**: mindestens und höchstens so viele Nächte (z. B. 7–10)
- **Abflughäfen**: Wien, Graz, Linz, Salzburg, Innsbruck, Klagenfurt, Bratislava, München, Ljubljana
- **Filter**: Mindest-Sterne, Verpflegung (Frühstück, Halbpension, Vollpension, All inclusive), WLAN, Strand (egal / am Strand oder in Strandnähe / direkte Strandlage)
- **Reiseart**: Badeurlaub, Städtetrip, Kultur & Rundreise, Fernreise, Wellness, Winter & Ski (keine Auswahl = alle). Jedes Angebot und jeder Tipp wird nach Ziel, Hotel und den Kategorien von urlaubstracker.at eingeordnet. Die Pauschalreisen von BILLA und restplatzbörse.at sind fast immer Badeurlaub, Städtetrips und Kultur kommen vor allem über die Tipps.
- **Mega-Deals**: 3 Banner ganz oben (weitere, bis zu 12, lassen sich ausklappen), **unabhängig von Reiseart, Preislimit und Wunschzielen**. Ein Mega-Deal kostet höchstens X € pro Person und Tag (Standard 40 €) oder hat mindestens Y % Rabatt (Standard 40 %), dazu „Schnapper“ und „Preisfehler“ von urlaubstracker.at. Die Chips im Banner wählen die Reiseart der gezeigten Deals. Jeder Mega-Deal wird einmal gemeldet. 0 schaltet die jeweilige Grenze aus.
- **Badewetter**: Ein Badeurlaub kommt nur dann als Mega-Deal, wenn am Urlaubsort in den Reisetagen auch Badewetter ist: im Schnitt mindestens 24 °C am Tag und höchstens 40 % Regentage (ab 2 mm). Bei einer Abreise in den nächsten 16 Tagen zählt die Wettervorhersage, sonst das Wetter derselben Tage im Vorjahr. Das Banner zeigt die Temperatur (z. B. „☀️ 31 °C (Vorjahr)“). Das Wetter kommt von [Open-Meteo](https://open-meteo.com/) (kostenlos, ohne Schlüssel). Lässt sich der Ort oder sein Wetter nicht finden, bleibt der Deal stehen, nur ohne Temperatur. Städte-, Kultur-, Ski- und Wellnessreisen sowie die Tipps von urlaubstracker.at werden nicht geprüft.
- **Preislimit**: wahlweise **pro Person** oder **für alle zusammen**. Teurere Angebote werden nicht angezeigt.
- **Wunschziele** (z. B. `Kreta, Dubai, Glasgow`): Dort wird **zusätzlich gezielt gesucht**, damit sie auch erscheinen, wenn sie teurer sind als die günstigsten Reisen der allgemeinen Suche. Und es gibt Alarm, sobald dort ein Angebot im Limit auftaucht. Ohne Wunschziel, aber mit Preislimit: Alarm für jedes Angebot im Limit. Tipps lösen nur bei einem Wunschziel Alarm aus.
  - Sammelnamen, die kein Anbieter als ein Ziel kennt, stehen für ihre Orte, auch mit Tippfehler: `Griechische Inseln` (Kreta, Rhodos, Kos, Korfu, Zakynthos, Kefalonia, Santorin, Mykonos), `Kanarische Inseln`, `Karibik`, `Emirate`. Gesucht wird dann auf jeder dieser Inseln, Alarm gibt es für jede.
  - Jedes Wunschziel wird einmal mit der Zielsuche von restplatzbörse.at aufgelöst. Der genaue Name hat Vorrang vor einem Namen, der ihn nur enthält, ein Land oder eine Region vor einem Ort: `Glasgow` ist Glasgow in Schottland, nicht New Glasgow in Kanada. Bei gleichnamigen Orten engt das Land in Klammern ein: `Glasgow (Schottland)`. Die Karte zeigt über den Reitern, was aus jedem Wunschziel wurde, oder „nicht gefunden“.
  - Gezielt gesucht wird bei restplatzbörse.at und TUI (Region oder Ort), bei HOFER REISEN (HOFERs eigenes Ziel, nur wenn es im selben Land bzw. derselben Region liegt), bei BILLA Reisen (wenn das Ziel in BILLAs Zielliste steht, dort sind es Länder, Regionen und einige Städte), bei Lidl Reisen (Freitextsuche; behalten wird nur, was wirklich dort liegt) und bei Flug + Hotel (Zielflughäfen in der Nähe werden immer mitgesucht).
- **Benachrichtigung** über eine `notify`-Entität (z. B. dein Handy), sonst als Home-Assistant-Meldung. Jedes Angebot wird nur einmal gemeldet.

### In Home Assistant

- `sensor.urlaubsalarm_angebote`: Anzahl buchbarer Angebote (Pauschalreise und Flug + Hotel), mit Liste (Art, Hotel, Ort, Sterne, Verpflegung, Abflug, Termin, Preis p. P. und gesamt, Link; bei Flug + Hotel dazu Flug, Preisaufteilung und Entfernung zum Flughafen)
- `sensor.urlaubsalarm_bester_preis_pro_person` und `sensor.urlaubsalarm_bester_gesamtpreis`
- `sensor.urlaubsalarm_tipps`: Tipps von urlaubstracker.at
- Dashboard-Karte `custom:urlaubsalarm-card` (siehe unten)
- Events `urlaubsalarm_new_offer`, `urlaubsalarm_new_tip` und `urlaubsalarm_mega_deal` für eigene Automationen
- Aktion `urlaubsalarm.refresh`: sofort neu suchen

Gesucht wird alle 6 Stunden, bei allen gewählten Anbietern gleichzeitig. Je Anbieter werden höchstens 3 Seiten gelesen (BILLA Reisen 180, restplatzbörse.at und TUI je 150 Hotels, günstigste zuerst). Findet restplatzbörse.at dasselbe TUI-Angebot (gleiches Hotel, gleicher Termin, gleicher Preis), steht es nur einmal da, als TUI.

Bei restplatzbörse.at und TUI wirkt der Verpflegungs-Filter als „mindestens“ (z. B. Halbpension oder besser); UrlaubsAlarm behält danach nur die Verpflegungen, die du angehakt hast. Wer von 0.2.x aktualisiert, bekommt restplatzbörse.at automatisch dazugeschaltet; abwählen kannst du es in den Optionen. Genauso kommt TUI ab 0.6.0 automatisch dazu.

## Installation

UrlaubsAlarm gibt es im **Marketplace** von Home Assistant (ab Home Assistant 2026.11, ersetzt HACS):

1. **Einstellungen → Marketplace**, nach **UrlaubsAlarm** suchen
2. **Installieren** wählen und bestätigen; die Einrichtung öffnet sich danach von selbst, ohne Neustart
3. Später einrichten: Einstellungen → Geräte & Dienste → Integration hinzufügen → **UrlaubsAlarm**

Updates kommen ebenfalls über den Marketplace; danach Home Assistant neu starten (eine Reparaturmeldung erinnert daran). Wer UrlaubsAlarm früher über HACS installiert hatte, muss nichts tun: Home Assistant übernimmt es beim Update auf 2026.11 automatisch in den Marketplace.

Ältere Home-Assistant-Versionen (ab 2025.8): `urlaubsalarm.zip` aus dem [neuesten Release](https://github.com/Urtyp50/UrlaubsAlarm/releases/latest) nach `config/custom_components/urlaubsalarm/` entpacken, Home Assistant neu starten und die Integration wie in Schritt 3 hinzufügen.

## Dashboard-Karte

Die Karte `custom:urlaubsalarm-card` kommt mit der Integration mit, es muss keine Ressource eingetragen werden. Sie findet ihre Sensoren selbst und steht auch in der Kartenauswahl des Dashboards („UrlaubsAlarm“):

```yaml
type: custom:urlaubsalarm-card
```

Sie zeigt oben die Mega-Deals (aus beiden Bereichen, Badeurlaube nur mit Badewetter), darunter die Reiter **Pauschalreise** und **Flug + Hotel** (die Wahl wird gemerkt), deine Suche, alle buchbaren Angebote mit Bild, Sternen, Verpflegung, Termin, Preis pro Person und gesamt, sortierbar nach Preis, Bewertung, Sternen oder Abreise, ein Schnellfilter nach Land, Region oder Ort mit Vorschlägen beim Tippen (z. B. „Dubai“ oder „Schottland“; Groß-/Kleinschreibung und Akzente egal), dazu „nur Alarme“ und die Tipps von urlaubstracker.at. Ganz unten steht die Versionsnummer.

## Web-App fürs Handy (Docker auf der Synology)

Die Web-App läuft als Container auf der Synology, so wie bei BierAlarm. Alle Suchparameter sind dort unter **⚙️ Suche einstellen** änderbar: Reiseart, Anbieter, Flug + Hotel mit Koffer und Transfer, Reisende, Zeitraum, Nächte, Abflughäfen, Sterne, Verpflegung, WLAN, Strand, Preislimit (pro Person oder gesamt), Wunschziele, Tipps und die Grenzen für Mega-Deals. Die Einstellungen liegen auf der Synology und zusätzlich im Browser. Der Container sucht dann **live** bei den Anbietern (ca. 10–40 Sekunden) und im Hintergrund alle 6 Stunden noch einmal. Die Einstellungen gelten für alle, die die Web-App dieser Synology öffnen.

1. Synology: **Container Manager → Projekt → Erstellen**, Name `urlaubsalarm`, Quelle „docker-compose.yml erstellen“, Inhalt von [`docker-compose.yml`](docker-compose.yml) einfügen
2. Solange das Repository privat ist: bei `GITHUB_TOKEN` einen GitHub-Token mit Lesezugriff auf das Repository eintragen (GitHub → Settings → Developer settings → Fine-grained tokens → Repository access: UrlaubsAlarm, Permissions: Contents *Read-only*)
3. Im Browser **http://&lt;NAS-IP&gt;:18766** öffnen und „Zum Home-Bildschirm“ wählen

Unter der Ergebnisliste steht die Version, die der Container gerade ausführt.

`URLAUBSALARM_REF`: `latest` (neuestes Release), ein Release wie `v0.7.0` oder `main` (neuester Code). Der Container prüft alle 6 Stunden auf eine neue Version und startet den Server dann selbst neu. Einstellungen und das letzte Ergebnis liegen im Volume `urlaubsalarm-data`.

Für unterwegs: die Synology-Freigabe über HTTPS (Reverse Proxy in DSM: Systemsteuerung → Anmeldeportal → Erweitert → Reverse Proxy, Ziel `localhost:18766`). Benachrichtigungen im Browser gibt es nur über HTTPS.

## Entwicklung

```sh
python -m pytest -q                                   # Leser, Server-Suche (ohne Netz) und HA-Integration
DATA_DIR=/tmp/ua WEB_DIR=pwa/site python server/app.py  # Server lokal auf Port 8080 (Karte vorher nach pwa/site kopieren)
```

Neue Quelle: Leser in `custom_components/urlaubsalarm/sources/` (Seite → `Offer`-Liste, ohne Home Assistant), gespeicherte Seite in `tests/fixtures/`, Test in `tests/test_parsers.py`, dann in `engine.py` (`PROVIDERS`), `const.py` und in `pwa/site/app.js` (`PROVIDERS`) eintragen. Home Assistant und die Web-App nutzen dieselbe Suche (`engine.py`).
