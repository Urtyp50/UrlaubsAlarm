/* UrlaubsAlarm service worker: the app works offline with the last loaded offers. */
const VERSION = "urlaubsalarm-0.8.1";  // same number as the integration
const SHELL = ["./", "index.html", "app.js", "urlaubsalarm-card.js", "manifest.webmanifest", "icons/icon-192.png", "icons/icon-512.png", "icons/apple-touch-icon.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL.map((u) => new Request(u, { cache: "reload" })))).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.includes("/api/")) {
    if (url.pathname.endsWith("/settings")) return;  // settings always from the server
    // offers: network first, the cached copy only when offline
    event.respondWith(
      fetch(event.request).then((resp) => {
        const copy = resp.clone();
        if (resp.ok) caches.open(VERSION).then((c) => c.put(url.pathname, copy));
        return resp;
      }).catch(() => caches.match(url.pathname)),
    );
    return;
  }
  event.respondWith(caches.match(event.request, { ignoreSearch: true }).then((hit) => hit || fetch(event.request)));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(self.clients.matchAll({ type: "window" }).then((list) => (list[0] ? list[0].focus() : self.clients.openWindow("./"))));
});
