/* UrlaubsAlarm card: one component for the Home Assistant dashboard and the web app.
 *
 * Home Assistant: type "custom:urlaubsalarm-card" (finds the sensors by itself).
 * Web app: element.setData({offers, tips, search, updated, errors}).
 */
const VERSION = "0.8.1";

/* for the quick filter: lower case, without accents ("Málaga" = "malaga") */
const norm = (s) => String(s ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ß/g, "ss").toLowerCase().trim();
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safeUrl = (u) => (typeof u === "string" && u.startsWith("https://") ? u : null);
const euro = (v) => (v == null ? "–" : `${Math.round(v).toLocaleString("de-AT")} €`);
const day = (iso) => {
  if (!iso) return "?";
  const [y, m, d] = iso.split("-");
  return `${+d}.${+m}.${y}`;
};
const TYPES = { bade: "Badeurlaub", stadt: "Städtetrip", kultur: "Kultur & Rundreise", fern: "Fernreise", wellness: "Wellness", ski: "Winter & Ski" };
const MEGA_BANNERS = 3;
const stars = (n) => (n ? "★".repeat(Math.round(n)) : "");
const KINDS = { pauschal: { label: "Pauschalreise", icon: "🧳", sub: "Buchbare Pauschalreisen" }, flughotel: { label: "Flug + Hotel", icon: "✈️", sub: "Flug und Hotel getrennt gebucht, Preis für die ganze Reise" } };
const kindOf = (o) => (o.kind === "flughotel" ? "flughotel" : "pauschal");
const time = (iso) => (iso && iso.length >= 16 ? iso.slice(11, 16) : "");
const dayShort = (iso) => {
  if (!iso) return "?";
  const [, m, d] = iso.slice(0, 10).split("-");
  return `${+d}.${+m}.`;
};

class UrlaubsAlarmCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._data = null;
    this._sort = "price";
    this._onlyMatches = false;
    this._showTips = false;
    this._sig = "";
    this._megaType = "";
    this._megaAll = false;
    this._place = "";  // quick filter: country, region or place
    let tab = "pauschal";
    try { tab = localStorage.getItem("ua_tab") || tab; } catch { /* no storage */ }
    this._tab = KINDS[tab] ? tab : "pauschal";
  }

  setConfig(config) {
    this._config = config || {};
  }

  getCardSize() {
    return 8;
  }

  static getStubConfig() {
    return {};
  }

  /* Home Assistant passes its state object on every change */
  set hass(hass) {
    const states = Object.values(hass.states);
    const offers = this._config?.entity
      ? hass.states[this._config.entity]
      : states.find((s) => s.entity_id.startsWith("sensor.urlaubsalarm") && Array.isArray(s.attributes.offers));
    const tips = states.find((s) => s.entity_id.startsWith("sensor.urlaubsalarm") && Array.isArray(s.attributes.tips));
    const sig = `${offers?.last_updated}|${tips?.last_updated}`;
    if (sig === this._sig) return;
    this._sig = sig;
    if (!offers) {
      this._data = { missing: true };
    } else {
      const a = offers.attributes;
      this._data = { offers: a.offers || [], mega: a.mega || [], search: a.search || {}, errors: a.errors || {}, updated: a.updated, tips: tips?.attributes.tips || [] };
    }
    this._render();
  }

  setData(data) {
    this._data = data;
    this._render();
  }

  _offers() {
    let list = (this._data.offers || []).filter((o) => kindOf(o) === this._tab);
    if (this._onlyMatches) list = list.filter((o) => o.match);
    const q = norm(this._place);
    if (q) list = list.filter((o) => norm(o.location).includes(q));
    const by = {
      price: (a, b) => a.price_per_person - b.price_per_person,
      rating: (a, b) => (b.rating || 0) - (a.rating || 0) || a.price_per_person - b.price_per_person,
      stars: (a, b) => (b.stars || 0) - (a.stars || 0) || a.price_per_person - b.price_per_person,
      date: (a, b) => (a.start_date || "").localeCompare(b.start_date || "") || a.price_per_person - b.price_per_person,
    }[this._sort];
    return list.sort(by);
  }

  /* places of the offers in this tab (country, region, place) that contain the typed text, with their count */
  _suggestions() {
    const q = norm(this._place);
    const count = new Map();
    for (const o of (this._data.offers || []).filter((x) => kindOf(x) === this._tab)) {
      const seen = new Set();
      for (const part of String(o.location || "").split(",").map((x) => x.trim()).filter(Boolean)) {
        if (seen.has(part)) continue;
        seen.add(part);
        count.set(part, (count.get(part) || 0) + 1);
      }
    }
    return [...count.entries()]
      .filter(([name]) => !q || (norm(name).includes(q) && norm(name) !== q))
      .sort((a, b) => (q ? Number(norm(b[0]).startsWith(q)) - Number(norm(a[0]).startsWith(q)) : 0) || b[1] - a[1] || a[0].localeCompare(b[0], "de"))
      .slice(0, 8);
  }

  /* what each wished destination was resolved to: 'Glasgow' is Glasgow in Scotland */
  _placesHtml(places) {
    if (!places || !places.length) return "";
    const one = (p) => p.found
      ? `<span class="pl" title="${esc(p.detail || "")}">📍 <b>${esc(p.name)}</b>${p.detail ? ` <em>${esc(p.detail)}</em>` : ""}</span>`
      : `<span class="pl miss">📍 <b>${esc(p.wish)}</b> <em>nicht gefunden</em></span>`;
    return `<div class="places"><span class="plh">Wunschziele, dort wird gezielt gesucht:</span>${places.map(one).join("")}</div>`;
  }

  _listHtml() {
    const offers = this._offers();
    if (offers.length) return offers.map((o) => this._offerHtml(o)).join("");
    const empty = this._place
      ? `Keine Angebote in „${this._place}“ für diese Suche.`
      : this._tab === "flughotel"
        ? "Keine buchbare Kombination aus Flug und Hotel für diese Suche. Ist der Anbieter „Ryanair + Hotel“ eingeschaltet?"
        : "Keine buchbaren Pauschalreisen für diese Suche.";
    return `<p class="empty">${esc(empty)}</p>`;
  }

  _searchLine(s) {
    if (!s || !s.date_from) return "";
    const nights = s.nights_min === s.nights_max ? `${s.nights_min} Nächte` : `${s.nights_min}–${s.nights_max} Nächte`;
    const parts = [
      `${s.adults} Erwachsene`,
      `${day(s.date_from)} – ${day(s.date_to)}`,
      nights,
      `ab ${(s.airports || []).join(", ")}`,
    ];
    if (s.min_stars) parts.push(`ab ${s.min_stars}★`);
    if ((s.boards || []).length) parts.push(s.boards.join(" / "));
    if (s.wifi) parts.push("WLAN");
    if (s.beach) parts.push(s.beach === "direkt" ? "direkt am Strand" : "Strand");
    if ((s.travel_types || []).length) parts.push(s.travel_types.join(" / "));
    if (s.price_limit) parts.push(`bis ${euro(s.price_limit)} ${s.price_mode === "total" ? "gesamt" : "p. P."}`);
    if (this._tab === "flughotel" && s.luggage != null) {
      parts.push(s.luggage ? `Koffer ${euro(s.luggage)} p. P. und Flug` : "nur Handgepäck");
      parts.push(s.transfer ? `Transfer ${euro(s.transfer)}` : "ohne Transfer");
    }
    return parts.join(" · ");
  }

  _offerHtml(o) {
    if (kindOf(o) === "flughotel") return this._tripHtml(o);
    const url = safeUrl(o.url);
    const img = safeUrl(o.image);
    const badges = [
      ...(o.types || []).map((t) => TYPES[t] || t),
      o.board,
      o.wifi ? "WLAN" : null,
      o.beach === "direkt" ? "direkt am Strand" : o.beach ? "Strand" : null,
      o.rating ? `${String(o.rating).replace(".", ",")}/6 HolidayCheck` : null,
    ].filter(Boolean);
    return `
      <a class="offer ${o.match ? "match" : ""}" ${url ? `href="${esc(url)}" target="_blank" rel="noopener"` : ""}>
        ${img ? `<img loading="lazy" src="${esc(img)}" alt="">` : `<div class="noimg">🏝️</div>`}
        <div class="body">
          <div class="hotel">${o.match ? "🔔 " : ""}${esc(o.hotel)} <span class="stars">${stars(o.stars)}</span></div>
          <div class="loc">${esc(o.location || "")}</div>
          <div class="when">${esc(o.nights)} Nächte ab ${day(o.start_date)}${o.departure ? `, Flug ab ${esc(o.departure)}` : ""}${o.room ? ` · ${esc(o.room)}` : ""}</div>
          <div class="badges">${badges.map((b) => `<span>${esc(b)}</span>`).join("")}</div>
          <div class="who">${esc(o.provider)}</div>
        </div>
        <div class="price">
          ${o.discount_percent ? `<span class="disc">−${esc(o.discount_percent)} %</span>` : ""}
          <b>${euro(o.price_per_person)}</b><small>p. P.</small>
          <span class="total">${euro(o.price_total)} für ${esc(o.adults)}</span>
        </div>
      </a>`;
  }

  /* flight + hotel booked separately: both parts with their own booking link, the price is the whole trip */
  _tripHtml(o) {
    const f = o.flight || {};
    const hotelUrl = safeUrl(o.url);
    const flightUrl = safeUrl(f.url);
    const img = safeUrl(o.image);
    const badges = [
      ...(o.types || []).map((t) => TYPES[t] || t),
      o.board,
      o.wifi ? "WLAN" : null,
      o.beach === "direkt" ? "direkt am Strand" : o.beach ? "Strand" : null,
      o.airport_km != null ? `${Math.round(o.airport_km)} km vom Flughafen` : null,
    ].filter(Boolean);
    const parts = [
      `Flug ${euro(f.price)}`,
      `Hotel ${euro(o.hotel_price)}`,
      o.luggage ? `Gepäck ${euro(o.luggage)}` : "nur Handgepäck",
      o.transfer ? `Transfer ${euro(o.transfer)}` : null,
    ].filter(Boolean);
    return `
      <div class="offer trip ${o.match ? "match" : ""}">
        ${img ? `<img loading="lazy" src="${esc(img)}" alt="">` : `<div class="noimg">🏨</div>`}
        <div class="body">
          <div class="hotel">${o.match ? "🔔 " : ""}${esc(o.hotel)} <span class="stars">${stars(o.stars)}</span></div>
          <div class="loc">${esc(o.location || "")}</div>
          <div class="when">✈️ ${esc(f.airline || "")} ${esc(f.origin || "")} → ${esc(f.destination || "")} · hin ${dayShort(f.out_departure)} ${time(f.out_departure)} · zurück ${dayShort(f.back_departure)} ${time(f.back_departure)} · ${esc(o.nights)} Nächte</div>
          <div class="badges">${badges.map((b) => `<span>${esc(b)}</span>`).join("")}</div>
          <div class="who">${parts.map(esc).join(" + ")}</div>
          <div class="book">
            ${flightUrl ? `<a class="btn" href="${esc(flightUrl)}" target="_blank" rel="noopener">✈️ Flug buchen</a>` : ""}
            ${hotelUrl ? `<a class="btn" href="${esc(hotelUrl)}" target="_blank" rel="noopener">🏨 Hotel buchen</a>` : ""}
          </div>
        </div>
        <div class="price">
          <b>${euro(o.price_per_person)}</b><small>p. P.</small>
          <span class="total">${euro(o.price_total)} für ${esc(o.adults)}</span>
        </div>
      </div>`;
  }

  _tabsHtml(all) {
    return `<div class="tabs">${Object.entries(KINDS).map(([k, v]) => {
      const n = all.filter((o) => kindOf(o) === k).length;
      return `<button class="tab ${k === this._tab ? "on" : ""}" data-tab="${k}">${v.icon} ${esc(v.label)} <span>${n}</span></button>`;
    }).join("")}</div>`;
  }

  /* mega deals: whatever the filters, 3 banners by travel type; the rest folds out */
  _megaHtml(list) {
    if (!list.length) return "";
    const present = Object.keys(TYPES).filter((t) => list.some((m) => (m.types || []).includes(t)));
    if (this._megaType && !present.includes(this._megaType)) this._megaType = "";
    const matching = list.filter((m) => !this._megaType || (m.types || []).includes(this._megaType));
    const shown = this._megaAll ? matching : matching.slice(0, MEGA_BANNERS);
    const hidden = matching.length - MEGA_BANNERS;
    const more = hidden > 0
      ? `<button class="more" id="megamore">${this._megaAll ? "▴ weniger anzeigen" : `▾ ${hidden} weitere${hidden === 1 ? "r" : ""} Mega-Deal${hidden === 1 ? "" : "s"}`}</button>`
      : "";
    const chips = present.length > 1
      ? `<div class="mtypes">${["", ...present].map((t) => `<button class="mt ${t === this._megaType ? "on" : ""}" data-mt="${t}">${t ? esc(TYPES[t]) : "Alle"}</button>`).join("")}</div>`
      : "";
    // beach weather during the trip: forecast, or the same days last year
    const weather = (w) => w && Number.isFinite(+w.temp)
      ? ` · ☀️ ${esc(Math.round(+w.temp))} °C <span title="${w.source === "Vorhersage" ? "Wettervorhersage für die Reisetage" : "Wetter derselben Tage im Vorjahr"}">(${esc(w.source)})</span>`
      : "";
    const banner = (m) => {
      const url = safeUrl(m.url);
      const what = m.kind === "offer"
        ? `${m.flight ? "✈️ Flug + Hotel · " : ""}${euro(m.price_per_person)} p. P. · ${euro(m.price_total)} für ${esc(m.adults)} · ${esc(m.nights)} Nächte ab ${day(m.start_date)} · ${esc(m.provider)}`
        : `Tipp von urlaubstracker.at${m.published ? ` · ${day(m.published)}` : ""}`;
      return `<a class="promo" ${url ? `href="${esc(url)}" target="_blank" rel="noopener"` : ""}>
        <span class="fire">🔥</span>
        <span class="pt"><b>${esc(m.hotel || m.title)}</b>
          <em>${(m.types || []).map((t) => esc(TYPES[t] || t)).join(" · ")}${m.location ? ` · ${esc(m.location)}` : ""}${weather(m.weather)}</em>
          <em>${what}</em></span>
        <span class="why">${esc(m.reason)}</span></a>`;
    };
    return `<div class="sec"><div class="lbl">Mega-Deals <span>unabhängig von deinen Filtern</span></div>${chips}${shown.map(banner).join("")}${more}</div>`;
  }

  _tipHtml(t) {
    const url = safeUrl(t.url);
    return `<a class="tip ${t.match ? "match" : ""}" ${url ? `href="${esc(url)}" target="_blank" rel="noopener"` : ""}>
      ${t.match ? "🔔 " : "💡 "}${esc(t.title)} <small>${t.published ? day(t.published) : ""}</small></a>`;
  }

  _render() {
    if (!this._data) return;
    const d = this._data;
    let body;
    let pill = "";
    let sub = KINDS[this._tab].sub;
    if (d.missing) {
      body = `<p class="empty sec">UrlaubsAlarm ist noch nicht eingerichtet (Einstellungen → Geräte & Dienste → Integration hinzufügen).</p>`;
    } else {
      const all = d.offers || [];
      const inTab = all.filter((o) => kindOf(o) === this._tab);
      const errors = Object.entries(d.errors || {});
      const allMatches = all.filter((o) => o.match).length;
      const matches = inTab.filter((o) => o.match).length;
      const best = inTab.length ? Math.min(...inTab.map((o) => o.price_per_person)) : null;
      pill = allMatches ? `<span class="pill alarm"><span class="dot"></span>${allMatches} Alarm${allMatches > 1 ? "e" : ""}</span>`
        : `<span class="pill ${all.length ? "ok" : "idle"}"><span class="dot"></span>${all.length} Angebote</span>`;
      sub = this._searchLine(d.search);
      body = `
        ${this._megaHtml(d.mega || [])}
        ${errors.length ? `<div class="sec"><div class="err">⚠️ ${errors.map(([k, v]) => `${esc(k)}: ${esc(v)}`).join("<br>")}</div></div>` : ""}
        <div class="sec">
          ${this._placesHtml((d.search || {}).places)}
          ${this._tabsHtml(all)}
          <div class="big">
            <div class="end k"><em>ab pro Person</em><b>${euro(best)}</b></div>
            <div class="end"><em>${esc(KINDS[this._tab].label)}</em><b>${inTab.length}</b></div>
            <div class="end"><em>Tipps</em><b>${(d.tips || []).length}</b></div>
          </div>
        </div>
        <div class="sec">
          <div class="bar">
            <select id="sort">
              <option value="price" ${this._sort === "price" ? "selected" : ""}>günstigste zuerst</option>
              <option value="rating" ${this._sort === "rating" ? "selected" : ""}>beste Bewertung</option>
              <option value="stars" ${this._sort === "stars" ? "selected" : ""}>meiste Sterne</option>
              <option value="date" ${this._sort === "date" ? "selected" : ""}>früheste Abreise</option>
            </select>
            <button id="only" class="mode ${this._onlyMatches ? "on" : ""}">🔔 nur Alarme (${matches})</button>
            <button id="tips" class="mode ${this._showTips ? "on" : ""}">💡 Tipps (${(d.tips || []).length})</button>
          </div>
          <div class="place">
            <input id="place" type="search" enterkeyhint="search" autocomplete="off" spellcheck="false"
                   placeholder="🔎 Land, Region oder Ort, z. B. Dubai oder Schottland" value="${esc(this._place)}">
            <div class="sugg" id="sugg" hidden></div>
          </div>
          ${this._showTips ? `<div class="tips">${(d.tips || []).map((t) => this._tipHtml(t)).join("") || `<p class="empty">Keine Tipps.</p>`}</div>` : ""}
          <div class="list" id="list">${this._listHtml()}</div>
          <div class="foot">${d.updated ? `Stand ${new Date(d.updated).toLocaleString("de-AT", { dateStyle: "short", timeStyle: "short" })} · ` : ""}v${VERSION}</div>
        </div>`;
    }
    this.shadowRoot.innerHTML = `<style>${CSS}</style><ha-card>
      <div class="hdr"><div class="ic">🏝️</div><div class="ttl"><div class="nmh">UrlaubsAlarm</div><div class="sb">${esc(sub)}</div></div>${pill}</div>
      ${body}</ha-card>`;
    this.shadowRoot.getElementById("sort")?.addEventListener("change", (e) => { this._sort = e.target.value; this._render(); });
    this.shadowRoot.getElementById("only")?.addEventListener("click", () => { this._onlyMatches = !this._onlyMatches; this._render(); });
    this.shadowRoot.querySelectorAll("[data-mt]").forEach((b) => b.addEventListener("click", () => { this._megaType = b.dataset.mt; this._megaAll = false; this._render(); }));
    this.shadowRoot.getElementById("megamore")?.addEventListener("click", () => { this._megaAll = !this._megaAll; this._render(); });
    this.shadowRoot.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => {
      this._tab = b.dataset.tab;
      try { localStorage.setItem("ua_tab", this._tab); } catch { /* no storage */ }
      this._render();
    }));
    this.shadowRoot.getElementById("tips")?.addEventListener("click", () => { this._showTips = !this._showTips; this._render(); });
    this._bindPlace();
  }

  /* the quick filter updates only the list and the suggestions: the field keeps its focus while typing */
  _bindPlace() {
    const root = this.shadowRoot;
    const input = root.getElementById("place");
    const sugg = root.getElementById("sugg");
    const list = root.getElementById("list");
    if (!input || !sugg || !list) return;
    const showList = () => { list.innerHTML = this._listHtml(); };
    const showSugg = () => {
      const items = this._suggestions();
      sugg.innerHTML = items.map(([name, n]) => `<button type="button" data-place="${esc(name)}">${esc(name)} <span>${n}</span></button>`).join("");
      sugg.hidden = !items.length || root.activeElement !== input;
    };
    const pick = (name) => {
      this._place = name;
      input.value = name;
      sugg.hidden = true;
      showList();
    };
    input.addEventListener("input", () => { this._place = input.value.trim(); showList(); showSugg(); });
    input.addEventListener("focus", showSugg);
    input.addEventListener("blur", () => setTimeout(() => { sugg.hidden = true; }, 150));
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        const first = sugg.hidden ? null : sugg.querySelector("[data-place]");
        if (first) pick(first.dataset.place);
        input.blur();
      } else if (e.key === "Escape") {
        sugg.hidden = true;
      }
    });
    sugg.addEventListener("mousedown", (e) => e.preventDefault());  // keep the focus in the field
    sugg.addEventListener("click", (e) => {
      const b = e.target.closest("[data-place]");
      if (b) pick(b.dataset.place);
    });
  }
}

const CSS = `
  /* the look of the BierAlarm and SpritAlarm cards */
  :host { display:block; min-width:0; --ua:#e65100; --fg:var(--primary-text-color, #e1e1e1); --muted:var(--secondary-text-color, #9b9b9b);
          --bg2:var(--secondary-background-color, #282828); --line:var(--divider-color, rgba(225,225,225,.12)); }
  ha-card { display:block; overflow:hidden; padding:0; color:var(--fg); }
  .hdr { display:flex; align-items:center; gap:12px; padding:16px 16px 12px; }
  .ic { width:44px; height:44px; border-radius:50%; display:flex; align-items:center; justify-content:center; flex:0 0 auto;
        background:rgba(230,81,0,.15); font-size:22px; }
  .ttl { flex:1; min-width:0; }
  .nmh { font-size:1.05rem; font-weight:600; line-height:1.25; }
  .sb { font-size:.78rem; color:var(--muted); overflow-wrap:anywhere; }
  .pill { display:flex; align-items:center; gap:6px; padding:5px 10px; border-radius:14px; font-size:.78rem; font-weight:600; white-space:nowrap; }
  .dot { width:8px; height:8px; border-radius:50%; background:currentColor; }
  .ok { color:#2e7d32; background:rgba(46,125,50,.14); }
  .alarm { color:var(--ua); background:rgba(230,81,0,.15); }
  .idle { color:var(--muted); background:var(--line); }
  .sec { padding:12px 16px; border-top:1px solid var(--line); }
  .big { display:flex; align-items:center; gap:6px; }
  .end { flex:1; min-width:0; text-align:center; }
  .end em { display:block; font-style:normal; font-size:.72rem; color:var(--muted); }
  .end b { display:block; font-size:1.25rem; font-weight:600; font-variant-numeric:tabular-nums; line-height:1.3; white-space:nowrap; }
  .end.k b { color:var(--ua); }
  .lbl { display:flex; align-items:baseline; gap:8px; font-size:.72rem; letter-spacing:.06em; text-transform:uppercase; color:var(--muted); margin-bottom:9px; }
  .lbl span { margin-left:auto; letter-spacing:0; text-transform:none; }
  .mtypes { display:flex; flex-wrap:wrap; gap:6px; margin-bottom:8px; }
  .mt { height:30px; border:1px solid var(--line); border-radius:14px; background:var(--bg2); color:var(--muted); font:inherit;
        font-size:.75rem; padding:0 12px; cursor:pointer; }
  .mt.on { color:var(--ua); border-color:var(--ua); background:rgba(230,81,0,.12); font-weight:600; }
  .more { display:block; width:100%; height:34px; margin-top:6px; border:1px dashed rgba(230,81,0,.45); border-radius:12px; background:transparent;
          color:var(--ua); font:inherit; font-size:.8rem; font-weight:600; cursor:pointer; }
  .places { display:flex; flex-wrap:wrap; gap:6px; align-items:center; margin-bottom:10px; font-size:.78rem; }
  .plh { width:100%; color:var(--muted); font-size:.72rem; }
  .pl { border:1px solid var(--line); border-radius:12px; padding:4px 9px; background:var(--bg2); }
  .pl em { font-style:normal; color:var(--muted); }
  .pl.miss { border-style:dashed; color:var(--muted); }
  .place { position:relative; margin-bottom:10px; }
  .place input { -webkit-appearance:none; appearance:none; box-sizing:border-box; width:100%; height:38px; border:1px solid var(--line);
                 border-radius:12px; background:var(--bg2); color:inherit; font:inherit; font-size:.85rem; padding:0 12px; }
  .place input:focus { outline:none; border-color:var(--ua); }
  .sugg { position:absolute; z-index:5; left:0; right:0; top:42px; background:var(--bg2); border:1px solid var(--line); border-radius:12px;
          box-shadow:0 8px 24px rgba(0,0,0,.35); overflow:hidden; }
  .sugg[hidden] { display:none; }
  .sugg button { display:flex; width:100%; justify-content:space-between; gap:8px; border:0; background:transparent; color:inherit;
                 font:inherit; font-size:.85rem; text-align:left; padding:9px 12px; cursor:pointer; }
  .sugg button:hover { background:rgba(230,81,0,.12); }
  .sugg button span { color:var(--muted); }
  .promo { display:flex; align-items:center; gap:10px; padding:10px 12px; border-radius:12px; margin-top:6px;
           background:linear-gradient(90deg, rgba(230,81,0,.22), rgba(230,81,0,.08)); border:1px solid rgba(230,81,0,.45); }
  .fire { font-size:24px; flex:0 0 auto; }
  .pt { flex:1; min-width:0; }
  .pt b { display:block; font-size:.92rem; font-weight:600; overflow-wrap:anywhere; }
  .pt em { display:block; font-style:normal; font-size:.74rem; color:var(--muted); overflow-wrap:anywhere; }
  .why { flex:0 0 auto; color:#fff; background:var(--ua); border-radius:10px; padding:4px 8px; font-size:.74rem; font-weight:700; white-space:nowrap; }
  .err { color:#ef6c00; background:rgba(239,108,0,.16); border-radius:12px; padding:8px 10px; font-size:.82rem; }
  .bar { display:grid; grid-template-columns:minmax(0, 1.4fr) minmax(0, 1fr) minmax(0, 1fr); gap:6px; margin-bottom:10px; }
  select, .mode { -webkit-appearance:none; appearance:none; box-sizing:border-box; height:38px; border:1px solid var(--line); border-radius:12px;
          background:var(--bg2); color:var(--muted); font:inherit; font-size:.8rem; padding:0 10px; cursor:pointer; min-width:0;
          white-space:nowrap; overflow:hidden; text-overflow:ellipsis; transition:all .2s ease; }
  select { color:var(--fg); padding-right:28px; background-repeat:no-repeat; background-position:right 10px center; background-size:10px;
           background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 8'%3E%3Cpath d='M1 1l5 5 5-5' fill='none' stroke='%239b9b9b' stroke-width='2'/%3E%3C/svg%3E"); }
  .mode.on { color:var(--ua); border-color:var(--ua); background:rgba(230,81,0,.12); font-weight:600; }
  .list, .tips { display:flex; flex-direction:column; gap:6px; }
  .tips { margin-bottom:10px; }
  a { color:inherit; text-decoration:none; }
  .offer { display:grid; grid-template-columns:84px minmax(0, 1fr) auto; gap:10px; background:var(--bg2); border-radius:12px; padding:8px 10px 8px 8px;
           align-items:center; border:1px solid transparent; }
  .offer.match { border-color:var(--ua); background:rgba(230,81,0,.10); }
  .offer img, .noimg { width:84px; height:64px; object-fit:cover; border-radius:9px; display:flex; align-items:center; justify-content:center;
           font-size:1.8em; background:var(--line); }
  .body { min-width:0; overflow-wrap:anywhere; }
  .hotel { font-size:.9rem; font-weight:600; }
  .stars { color:#f5b301; font-size:.8em; }
  .loc, .when, .who { color:var(--muted); font-size:.72rem; }
  .badges { display:flex; flex-wrap:wrap; gap:4px; margin:3px 0; }
  .badges span { font-size:.66rem; font-weight:600; background:var(--line); color:var(--fg); border-radius:8px; padding:2px 7px; }
  .price { text-align:right; display:flex; flex-direction:column; align-items:flex-end; }
  .price b { font-size:1.05rem; font-weight:600; font-variant-numeric:tabular-nums; }
  .offer.match .price b { color:var(--ua); }
  .price small, .total { color:var(--muted); font-size:.7rem; font-variant-numeric:tabular-nums; }
  .disc { background:#c62828; color:#fff; border-radius:8px; padding:1px 6px; font-size:.66rem; font-weight:700; margin-bottom:2px; }
  .tabs { display:grid; grid-template-columns:1fr 1fr; gap:6px; margin-bottom:12px; }
  .tab { height:42px; border:1px solid var(--line); border-radius:12px; background:var(--bg2); color:var(--muted); font:inherit;
         font-size:.85rem; cursor:pointer; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; transition:all .2s ease; }
  .tab span { font-size:.75rem; opacity:.8; margin-left:2px; }
  .tab.on { color:var(--ua); border-color:var(--ua); background:rgba(230,81,0,.12); font-weight:600; }
  .book { display:flex; flex-wrap:wrap; gap:6px; margin-top:6px; }
  .btn { display:inline-flex; align-items:center; height:30px; padding:0 12px; border-radius:10px; background:var(--ua); color:#fff;
         font-size:.75rem; font-weight:600; white-space:nowrap; }
  .tip { background:var(--bg2); border-radius:12px; padding:9px 10px; font-size:.85rem; border:1px solid transparent; }
  .tip.match { border-color:var(--ua); }
  .tip small { color:var(--muted); }
  .empty { color:var(--muted); font-size:.85rem; text-align:center; margin:10px 0; }
  .foot { color:var(--muted); font-size:.72rem; margin-top:10px; text-align:center; }
  @media (max-width:520px) { .offer { grid-template-columns:64px minmax(0, 1fr); } .offer img, .noimg { width:64px; height:52px; }
    .price { grid-column:1 / -1; flex-direction:row; gap:6px; align-items:baseline; justify-content:flex-end; }
    .bar { grid-template-columns:1fr 1fr; } .bar select { grid-column:1 / -1; } }
`;

if (!customElements.get("urlaubsalarm-card")) {
  customElements.define("urlaubsalarm-card", UrlaubsAlarmCard);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: "urlaubsalarm-card", name: "UrlaubsAlarm", description: "Buchbare Pauschalreisen, Flug + Hotel und Urlaubs-Tipps" });
}
