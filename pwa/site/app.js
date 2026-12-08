/* UrlaubsAlarm web app: loads the search result that GitHub Actions builds three times a day. */
const card = document.getElementById("card");
const status = document.getElementById("status");

async function load() {
  try {
    const resp = await fetch(`data/offers.json?t=${Date.now()}`, { cache: "no-store" });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();
    card.setData(data);
    status.textContent = "";
    notifyNew(data);
  } catch (err) {
    status.textContent = navigator.onLine ? `Daten nicht geladen (${err.message}).` : "Offline: letzter Stand.";
  }
}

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
document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
load();
