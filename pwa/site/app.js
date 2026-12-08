/* UrlaubsAlarm web app: settings and results come from the UrlaubsAlarm server (Docker). */
const AIRPORTS = { VIE: "Wien", GRZ: "Graz", LNZ: "Linz", SZG: "Salzburg", INN: "Innsbruck", KLU: "Klagenfurt", BTS: "Bratislava", MUC: "München", LJU: "Ljubljana" };
const BOARDS = { fs: "Frühstück", hp: "Halbpension", vp: "Vollpension", ai: "All inclusive" };

const card = document.getElementById("card");
const status = document.getElementById("status");
const form = document.getElementById("form");
const goButton = form.querySelector("button.go");
let providers = ["billa"];

function boxes(id, items, name) {
  const set = document.getElementById(id);
  for (const [value, label] of Object.entries(items)) {
    const l = document.createElement("label");
    const i = Object.assign(document.createElement("input"), { type: "checkbox", name, value });
    l.append(i, " " + label);
    set.append(l);
  }
}
boxes("airports", AIRPORTS, "airports");
boxes("boards", BOARDS, "boards");

function fill(s) {
  providers = s.providers || providers;
  for (const key of ["adults", "date_from", "date_to", "nights_min", "nights_max", "price_mode", "beach", "destinations"]) form.elements[key].value = s[key] ?? "";
  form.elements.price_limit.value = s.price_limit ?? "";
  form.elements.min_stars.value = String(s.min_stars || 0);
  form.elements.wifi.checked = !!s.wifi;
  form.elements.tips.checked = s.tips !== false;
  for (const i of form.querySelectorAll('input[name="airports"]')) i.checked = (s.airports || []).includes(i.value);
  for (const i of form.querySelectorAll('input[name="boards"]')) i.checked = (s.boards || []).includes(i.value);
}

function read() {
  const f = form.elements;
  const checked = (name) => [...form.querySelectorAll(`input[name="${name}"]:checked`)].map((i) => i.value);
  return {
    providers, adults: +f.adults.value, date_from: f.date_from.value, date_to: f.date_to.value,
    nights_min: +f.nights_min.value, nights_max: +f.nights_max.value, airports: checked("airports"), boards: checked("boards"),
    min_stars: +f.min_stars.value, wifi: f.wifi.checked, beach: f.beach.value, tips: f.tips.checked,
    price_limit: f.price_limit.value ? +f.price_limit.value : null, price_mode: f.price_mode.value, destinations: f.destinations.value,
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
  const fresh = [...data.offers, ...data.tips].filter((x) => x.match && !seen.has(x.id));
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

if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js");
document.addEventListener("visibilitychange", () => { if (!document.hidden) loadOffers(); });

api("api/settings").then(fill).catch(() => {});
loadOffers();
