/* UrlaubsAlarm card: one component for the Home Assistant dashboard and the web app.
 *
 * Home Assistant: type "custom:urlaubsalarm-card" (finds the sensors by itself).
 * Web app: element.setData({offers, tips, search, updated, errors}).
 */
const VERSION = "0.2.1";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safeUrl = (u) => (typeof u === "string" && u.startsWith("https://") ? u : null);
const euro = (v) => (v == null ? "–" : `${Math.round(v).toLocaleString("de-AT")} €`);
const day = (iso) => {
  if (!iso) return "?";
  const [y, m, d] = iso.split("-");
  return `${+d}.${+m}.${y}`;
};
const stars = (n) => (n ? "★".repeat(Math.round(n)) : "");

class UrlaubsAlarmCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._data = null;
    this._sort = "price";
    this._onlyMatches = false;
    this._showTips = false;
    this._sig = "";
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
      this._data = { offers: a.offers || [], search: a.search || {}, errors: a.errors || {}, updated: a.updated, tips: tips?.attributes.tips || [] };
    }
    this._render();
  }

  setData(data) {
    this._data = data;
    this._render();
  }

  _offers() {
    let list = [...(this._data.offers || [])];
    if (this._onlyMatches) list = list.filter((o) => o.match);
    const by = {
      price: (a, b) => a.price_per_person - b.price_per_person,
      rating: (a, b) => (b.rating || 0) - (a.rating || 0) || a.price_per_person - b.price_per_person,
      stars: (a, b) => (b.stars || 0) - (a.stars || 0) || a.price_per_person - b.price_per_person,
      date: (a, b) => (a.start_date || "").localeCompare(b.start_date || "") || a.price_per_person - b.price_per_person,
    }[this._sort];
    return list.sort(by);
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
    if (s.price_limit) parts.push(`bis ${euro(s.price_limit)} ${s.price_mode === "total" ? "gesamt" : "p. P."}`);
    return parts.join(" · ");
  }

  _offerHtml(o) {
    const url = safeUrl(o.url);
    const img = safeUrl(o.image);
    const badges = [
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

  _tipHtml(t) {
    const url = safeUrl(t.url);
    return `<a class="tip ${t.match ? "match" : ""}" ${url ? `href="${esc(url)}" target="_blank" rel="noopener"` : ""}>
      ${t.match ? "🔔 " : "💡 "}${esc(t.title)} <small>${t.published ? day(t.published) : ""}</small></a>`;
  }

  _render() {
    if (!this._data) return;
    const d = this._data;
    let body;
    if (d.missing) {
      body = `<p class="empty">UrlaubsAlarm ist noch nicht eingerichtet (Einstellungen → Geräte & Dienste → Integration hinzufügen).</p>`;
    } else {
      const offers = this._offers();
      const errors = Object.entries(d.errors || {});
      const matches = (d.offers || []).filter((o) => o.match).length;
      body = `
        <div class="search">${esc(this._searchLine(d.search))}</div>
        ${errors.length ? `<div class="err">⚠️ ${errors.map(([k, v]) => `${esc(k)}: ${esc(v)}`).join("<br>")}</div>` : ""}
        <div class="bar">
          <select id="sort">
            <option value="price" ${this._sort === "price" ? "selected" : ""}>günstigste zuerst</option>
            <option value="rating" ${this._sort === "rating" ? "selected" : ""}>beste Bewertung</option>
            <option value="stars" ${this._sort === "stars" ? "selected" : ""}>meiste Sterne</option>
            <option value="date" ${this._sort === "date" ? "selected" : ""}>früheste Abreise</option>
          </select>
          <label><input type="checkbox" id="only" ${this._onlyMatches ? "checked" : ""}> nur Alarme (${matches})</label>
          <button id="tips" class="${this._showTips ? "on" : ""}">💡 Tipps (${(d.tips || []).length})</button>
        </div>
        ${this._showTips ? `<div class="tips">${(d.tips || []).map((t) => this._tipHtml(t)).join("") || `<p class="empty">Keine Tipps.</p>`}</div>` : ""}
        <div class="list">${offers.map((o) => this._offerHtml(o)).join("") || `<p class="empty">Keine buchbaren Angebote für diese Suche.</p>`}</div>
        <div class="foot">${(d.offers || []).length} Angebote${d.updated ? ` · Stand ${new Date(d.updated).toLocaleString("de-AT", { dateStyle: "short", timeStyle: "short" })}` : ""} · v${VERSION}</div>`;
    }
    this.shadowRoot.innerHTML = `<style>${CSS}</style><ha-card><div class="wrap"><h2>🏝️ UrlaubsAlarm</h2>${body}</div></ha-card>`;
    this.shadowRoot.getElementById("sort")?.addEventListener("change", (e) => { this._sort = e.target.value; this._render(); });
    this.shadowRoot.getElementById("only")?.addEventListener("change", (e) => { this._onlyMatches = e.target.checked; this._render(); });
    this.shadowRoot.getElementById("tips")?.addEventListener("click", () => { this._showTips = !this._showTips; this._render(); });
  }
}

const CSS = `
  :host { --accent: var(--primary-color, #0a84ff); --fg: var(--primary-text-color, #eee); --muted: var(--secondary-text-color, #999);
          --bg2: var(--secondary-background-color, rgba(127,127,127,.12)); }
  :host { display: block; min-width: 0; }
  ha-card { display: block; overflow: hidden; }
  .wrap { padding: 12px 14px; color: var(--fg); font-family: var(--paper-font-body1_-_font-family, system-ui, sans-serif); }
  h2 { margin: 0 0 4px; font-size: 1.25em; }
  .search { color: var(--muted); font-size: .85em; margin-bottom: 8px; }
  .err { background: rgba(255,152,0,.15); border-radius: 8px; padding: 6px 8px; font-size: .85em; margin-bottom: 8px; }
  .bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 8px; font-size: .9em; }
  select, button { background: var(--bg2); color: var(--fg); border: 0; border-radius: 8px; padding: 5px 8px; font: inherit; }
  button.on { background: var(--accent); color: #fff; }
  .list, .tips { display: flex; flex-direction: column; gap: 8px; }
  .tips { margin-bottom: 10px; }
  a { color: inherit; text-decoration: none; }
  .offer { display: grid; grid-template-columns: 92px minmax(0, 1fr) auto; gap: 10px; background: var(--bg2); border-radius: 12px; padding: 8px; align-items: center; }
  .offer.match { outline: 2px solid var(--accent); }
  .offer img, .noimg { width: 92px; height: 70px; object-fit: cover; border-radius: 8px; display: flex; align-items: center; justify-content: center; font-size: 2em; background: rgba(127,127,127,.2); }
  .body { min-width: 0; overflow-wrap: anywhere; }
  .hotel { font-weight: 600; }
  .stars { color: #f5b301; font-size: .85em; }
  .loc, .when, .who { color: var(--muted); font-size: .8em; }
  .badges { display: flex; flex-wrap: wrap; gap: 4px; margin: 3px 0; }
  .badges span { font-size: .72em; background: rgba(127,127,127,.22); border-radius: 6px; padding: 1px 6px; }
  .price { text-align: right; display: flex; flex-direction: column; align-items: flex-end; }
  .price b { font-size: 1.25em; }
  .price small, .total { color: var(--muted); font-size: .75em; }
  .disc { background: #e53935; color: #fff; border-radius: 6px; padding: 0 5px; font-size: .75em; margin-bottom: 2px; }
  .tip { background: var(--bg2); border-radius: 10px; padding: 8px; font-size: .9em; }
  .tip.match { outline: 2px solid var(--accent); }
  .tip small { color: var(--muted); }
  .empty { color: var(--muted); }
  .foot { color: var(--muted); font-size: .75em; margin-top: 10px; text-align: right; }
  @media (max-width: 520px) { .offer { grid-template-columns: 70px minmax(0, 1fr); } .offer img, .noimg { width: 70px; height: 56px; }
    .price { grid-column: 1 / -1; flex-direction: row; gap: 6px; align-items: baseline; justify-content: flex-end; } }
`;

if (!customElements.get("urlaubsalarm-card")) {
  customElements.define("urlaubsalarm-card", UrlaubsAlarmCard);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: "urlaubsalarm-card", name: "UrlaubsAlarm", description: "Buchbare Pauschalreisen und Urlaubs-Tipps" });
}
