/* UrlaubsAlarm web app: settings and results come from the UrlaubsAlarm server (Docker). */
const AIRPORTS = { VIE: "Wien", GRZ: "Graz", LNZ: "Linz", SZG: "Salzburg", INN: "Innsbruck", KLU: "Klagenfurt", BTS: "Bratislava", MUC: "München", LJU: "Ljubljana" };
const BOARDS = { fs: "Frühstück", hp: "Halbpension", vp: "Vollpension", ai: "All inclusive" };

const card = document.getElementById("card");
const status = document.getElementById("status");
const form = document.getElementById("form");
const goButton = form.querySelector("button.go");
const TRAVEL_TYPES = { bade: "Badeurlaub", stadt: "Städtetrip", kultur: "Kultur & Rundreise", fern: "Fernreise", wellness: "Wellness", ski: "Winter & Ski" };
const PROVIDERS = { billa: "BILLA Reisen / PENNY Reisen", restplatzboerse: "restplatzbörse.at", hofer: "HOFER REISEN", lidl: "Lidl Reisen", tui: "TUI (über restplatzbörse.at)" };
const FLIGHT_HOTEL = { flughotel: "Ryanair + Hotel (restplatzbörse.at)" };  // also providers: one list in the settings

function boxes(id, items, name) {
  const set = document.getElementById(id);
  for (const [value, label] of Object.entries(items)) {
    const l = Object.assign(document.createElement("label"), { className: "chip" });
    l.append(Object.assign(document.createElement("input"), { type: "checkbox", name, value }), label);
    set.append(l);
  }
}
boxes("travel_types", TRAVEL_TYPES, "travel_types");
boxes("providers", PROVIDERS, "providers");
boxes("flight_hotel", FLIGHT_HOTEL, "providers");
boxes("airports", AIRPORTS, "airports");
boxes("boards", BOARDS, "boards");

/* Austrian school holidays: [name, first day, last day, states, note].
   2026/27 as published by the Bildungsministerium:
   https://www.bmb.gv.at/Themen/schule/schulpraxis/termine/ferientermine_26_27.html
   2027/28 worked out from Schulzeitgesetz 1985 § 2 (RIS), which gives the same dates for 2026/27.
   Semesterferien may be moved by a week per state (§ 2 Abs. 2a, ordinance before the year before):
   2026/27 Salzburg, Tirol, Vorarlberg (BGBl. II 343, 322 and 297/2025). None for 2027/28 yet (checked
   22.12.2026, deadline 31.12.2026): their week is the one of the law, marked as preliminary. */
const STATES = { B: "Burgenland", K: "Kärnten", N: "Niederösterreich", O: "Oberösterreich", S: "Salzburg", St: "Steiermark", T: "Tirol", V: "Vorarlberg", W: "Wien" };
const ALL = Object.keys(STATES);
const HOLIDAYS = [
  ["Herbst 2026", "2026-10-27", "2026-10-31", ALL],
  ["Weihnachten", "2026-12-24", "2027-01-06", ALL],
  ["Semester 2027", "2027-02-01", "2027-02-06", ["N", "W"]],
  ["Semester 2027", "2027-02-08", "2027-02-13", ["B", "K"]],
  ["Semester 2027", "2027-02-15", "2027-02-20", ["O", "S", "St", "T", "V"]],
  ["Ostern 2027", "2027-03-20", "2027-03-29", ALL],
  ["Pfingsten 2027", "2027-05-15", "2027-05-17", ALL],
  ["Sommer 2027", "2027-07-03", "2027-09-05", ["B", "N", "W"]],
  ["Sommer 2027", "2027-07-10", "2027-09-12", ["K", "O", "S", "St", "T", "V"]],
  ["Herbst 2027", "2027-10-27", "2027-10-31", ALL],
  ["Weihnachten 27/28", "2027-12-24", "2028-01-06", ALL],
  ["Semester 2028", "2028-02-07", "2028-02-12", ["N", "W"]],
  ["Semester 2028", "2028-02-14", "2028-02-19", ["B", "K"]],
  ["Semester 2028", "2028-02-14", "2028-02-19", ["S", "T", "V"], "vorläufig"],
  ["Semester 2028", "2028-02-21", "2028-02-26", ["O", "St"]],
  ["Ostern 2028", "2028-04-08", "2028-04-17", ALL],
  ["Pfingsten 2028", "2028-06-03", "2028-06-05", ALL],
  ["Sommer 2028", "2028-07-01", "2028-09-03", ["B", "N", "W"]],
  ["Sommer 2028", "2028-07-08", "2028-09-10", ["K", "O", "S", "St", "T", "V"]],
];
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const shift = (s, days) => { const d = new Date(`${s}T12:00:00`); d.setDate(d.getDate() + days); return iso(d); };
/* the free weekend days next to the holidays belong to them (Semesterferien Mo–Sa: from Saturday to Sunday) */
function withWeekend(from, to) {
  while ([0, 6].includes(new Date(`${shift(from, -1)}T12:00:00`).getDay())) from = shift(from, -1);
  while ([0, 6].includes(new Date(`${shift(to, 1)}T12:00:00`).getDay())) to = shift(to, 1);
  return [from, to];
}
const stateSelect = document.getElementById("state");
for (const [k, v] of Object.entries(STATES)) stateSelect.append(new Option(v, k));
try { stateSelect.value = localStorage.getItem("ua_state") || ""; } catch { /* no storage */ }

function showHolidays() {
  const box = document.getElementById("holidays");
  box.replaceChildren();
  const today = iso(new Date());
  const day = (s) => s.split("-").reverse().slice(0, 2).map(Number).join(".") + ".";
  for (const [name, first, last, states, note] of HOLIDAYS) {
    if (!stateSelect.value || !states.includes(stateSelect.value)) continue;
    let [from, to] = withWeekend(first, last);
    if (to <= today) continue;  // over
    if (from < today) from = today;  // already running: from today
    const b = Object.assign(document.createElement("button"), { type: "button", className: "chip btn" });
    b.innerHTML = `<span>${name}</span><small>${day(from)} – ${day(to)}${note ? ` · ${note}` : ""}</small>`;
    if (note) b.title = "Kann sich noch um eine Woche verschieben";
    b.classList.toggle("on", form.elements.date_from.value === from && form.elements.date_to.value === to);
    b.addEventListener("click", () => {
      form.elements.date_from.value = from;
      form.elements.date_to.value = to;
      showHolidays();
    });
    box.append(b);
  }
  document.getElementById("holidays_hint").textContent = stateSelect.value
    ? (box.children.length ? "Tipp setzt Abflug und Rückkehr (mit dem Wochenende davor und danach). Gespeichert wird mit „Suchen“." : "Keine bekannten Ferien mehr.")
    : "Bundesland wählen: ein Tipp auf die Ferien setzt Abflug und Rückkehr.";
}
stateSelect.addEventListener("change", () => {
  try { localStorage.setItem("ua_state", stateSelect.value); } catch { /* no storage */ }
  showHolidays();
});
form.elements.date_from.addEventListener("change", showHolidays);
form.elements.date_to.addEventListener("change", showHolidays);

/* groups and regions: a tick adds the name to the wished destinations, no tick removes it.
   Every name is either a group of the server (places.py GROUPS) or a destination restplatzbörse.at knows. */
const GROUPS = ["Griechische Inseln", "Balearen", "Kanaren", "Zypern", "Kroatien", "Dalmatien", "Istrien", "Türkei", "Ägypten", "Rotes Meer", "Emirate", "Malediven", "Karibik", "Sizilien", "Sardinien", "Madeira", "Algarve", "Costa Brava", "Costa del Sol"];
const fold = (s) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\s+/g, " ").trim();
const wishes = () => form.elements.destinations.value.split(",").map((w) => w.trim()).filter(Boolean);
for (const name of GROUPS) {
  const l = Object.assign(document.createElement("label"), { className: "chip" });
  l.append(Object.assign(document.createElement("input"), { type: "checkbox", name: "group", value: name }), name);
  document.getElementById("groups").append(l);
}
function syncGroups() {
  const have = new Set(wishes().map(fold));
  let n = 0;
  for (const i of form.querySelectorAll('input[name="group"]')) {
    i.checked = have.has(fold(i.value));
    i.parentElement.classList.toggle("on", i.checked);  // also styled when set by script
    n += i.checked;
  }
  document.getElementById("groups_count").textContent = n ? `· ${n} gewählt` : "";
}
form.addEventListener("change", (e) => {
  if (e.target.name !== "group") return;
  const rest = wishes().filter((w) => fold(w) !== fold(e.target.value));
  form.elements.destinations.value = (e.target.checked ? [...rest, e.target.value] : rest).join(", ");
  syncGroups();
});
form.elements.destinations.addEventListener("input", syncGroups);

document.getElementById("clear_destinations").addEventListener("click", () => {
  form.elements.destinations.value = "";
  syncGroups();
  form.elements.destinations.focus();
});

function fill(s) {
  if (!s || !s.date_from) return;
  localStorage.setItem("ua_settings", JSON.stringify(s));  // shown at once next time, also offline
  for (const key of ["adults", "date_from", "date_to", "nights_min", "nights_max", "price_mode", "beach", "destinations", "mega_per_day", "mega_discount", "luggage", "transfer"]) form.elements[key].value = s[key] ?? "";
  form.elements.price_limit.value = s.price_limit ?? "";
  form.elements.min_stars.value = String(s.min_stars || 0);
  form.elements.wifi.checked = !!s.wifi;
  form.elements.tips.checked = s.tips !== false;
  for (const i of form.querySelectorAll('input[name="travel_types"]')) i.checked = (s.travel_types || []).includes(i.value);
  for (const i of form.querySelectorAll('input[name="providers"]')) i.checked = (s.providers || []).includes(i.value);
  for (const i of form.querySelectorAll('input[name="airports"]')) i.checked = (s.airports || []).includes(i.value);
  for (const i of form.querySelectorAll('input[name="boards"]')) i.checked = (s.boards || []).includes(i.value);
  showHolidays();
  syncGroups();
  const day = (iso) => iso.split("-").reverse().map(Number).join(".");
  document.getElementById("summary").textContent =
    `${s.adults} Erwachsene · ${day(s.date_from)} – ${day(s.date_to)} · ${s.nights_min === s.nights_max ? s.nights_min : `${s.nights_min}–${s.nights_max}`} Nächte`;
}

function read() {
  const f = form.elements;
  const checked = (name) => [...form.querySelectorAll(`input[name="${name}"]:checked`)].map((i) => i.value);
  return {
    providers: checked("providers"), adults: +f.adults.value, date_from: f.date_from.value, date_to: f.date_to.value,
    nights_min: +f.nights_min.value, nights_max: +f.nights_max.value, airports: checked("airports"), boards: checked("boards"),
    min_stars: +f.min_stars.value, wifi: f.wifi.checked, beach: f.beach.value, tips: f.tips.checked,
    price_limit: f.price_limit.value ? +f.price_limit.value : null, price_mode: f.price_mode.value, destinations: f.destinations.value,
    travel_types: checked("travel_types"), mega_per_day: +f.mega_per_day.value || 0, mega_discount: +f.mega_discount.value || 0,
    luggage: +f.luggage.value || 0, transfer: +f.transfer.value || 0,
  };
}

async function api(path, options) {
  const resp = await fetch(path, { cache: "no-store", ...options });
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  return resp.json();
}

async function loadOffers(fresh = false) {
  status.textContent = fresh ? "Sucht bei den Anbietern … (bis zu einer Minute)" : "Lädt …";
  goButton.disabled = true;
  try {
    const data = await api(`api/offers${fresh ? "?fresh=1" : ""}`);
    card.setData(data);
    status.textContent = "";
    notifyNew(data);
  } catch (err) {
    status.textContent = navigator.onLine ? `Suche fehlgeschlagen (${err.message}).` : "Offline: letzter Stand.";
  } finally {
    goButton.disabled = false;
  }
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const s = read();
  if (!s.providers.length) { status.textContent = "Bitte mindestens einen Anbieter wählen."; return; }
  if (!s.airports.length) { status.textContent = "Bitte mindestens einen Abflughafen wählen."; return; }
  if (s.date_to <= s.date_from) { status.textContent = "Die späteste Rückkehr muss nach dem frühesten Abflug liegen."; return; }
  try {
    fill(await api("api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s) }));
  } catch (err) {
    status.textContent = `Einstellungen nicht gespeichert (${err.message}).`;
    return;
  }
  document.getElementById("settings").open = false;
  loadOffers(true);
});

/* remember which alarms were seen; a new one shows a notification if allowed */
function notifyNew(data) {
  const seen = new Set(JSON.parse(localStorage.getItem("ua_seen") || "[]"));
  const mega = (data.mega || []).map((m) => ({ ...m, id: `mega:${m.id}`, match: true }));
  const fresh = [...data.offers, ...data.tips, ...mega].filter((x) => x.match && !seen.has(x.id));
  fresh.forEach((x) => seen.add(x.id));
  localStorage.setItem("ua_seen", JSON.stringify([...seen].slice(-2000)));
  if (!fresh.length || !("Notification" in window) || Notification.permission !== "granted") return;
  navigator.serviceWorker?.ready.then((reg) =>
    reg.showNotification("UrlaubsAlarm", { body: fresh.map((x) => x.hotel || x.title).slice(0, 4).join("\n"), icon: "icons/icon-192.png" }),
  );
}

document.addEventListener("click", () => {
  if ("Notification" in window && Notification.permission === "default") Notification.requestPermission();
}, { once: true });

if ("serviceWorker" in navigator) navigator.serviceWorker.register(`sw.js?v=${document.currentScript?.src.split("v=")[1] || ""}`);
document.addEventListener("visibilitychange", () => { if (!document.hidden) loadOffers(); });

try { fill(JSON.parse(localStorage.getItem("ua_settings") || "null")); } catch { /* none yet */ }
api("api/settings").then(fill).catch(() => {});
loadOffers();

/* version of the server (= release) below the settings */
api("api/health").then((h) => { document.getElementById("version").textContent = `UrlaubsAlarm v${h.version}`; }).catch(() => {});
