// w3rkraum Board · Service Worker (ab 1.18)
// Hält die Programmdateien bereit, damit das Board auch ohne Netz startet.
// Immer zuerst aus dem Netz laden (damit neue Versionen sofort ankommen),
// nur wenn das scheitert, den zuletzt geladenen Stand nehmen.
// Daten aus der Datenbank (andere Adresse) werden hier nicht behandelt.
const CACHE = "w3board-v1";

self.addEventListener("install", e => { self.skipWaiting(); });
self.addEventListener("activate", e => { e.waitUntil(self.clients.claim()); });

self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  e.respondWith(
    fetch(req).then(res => {
      if (res && res.ok) {
        const copy = res.clone();
        caches.open(CACHE).then(c => c.put(req, copy)).catch(() => {});
      }
      return res;
    }).catch(() => caches.match(req, { ignoreSearch: true }).then(r => r || caches.match("index.html")))
  );
});
