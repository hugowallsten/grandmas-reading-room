/*
 * Skalet sparas så att telefonen kan öppna läsesalen utan nät. Servern ger sidan och manifestet på
 * telefonens språk (svenska eller engelska), så varje språk får sin egen kopia av manifestet.
 * Byt siffran när skalet ändras, så att gamla kopior städas bort.
 */
const CACHE = "reading-room-lasesal-2";
const SHELL = [
  "/",
  "/i18n.js",
  "/mormor.js",
  "/app.js",
  "/styles.css",
  "/manifest.webmanifest?lang=en",
  "/manifest.webmanifest?lang=sv",
  "/icon.png",
  "/room.svg",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(names.filter((name) => name !== CACHE).map((name) => caches.delete(name))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  event.respondWith(
    fetch(event.request)
      .then((response) => {
        const copy = response.clone();
        caches.open(CACHE).then((cache) => cache.put(event.request, copy));
        return response;
      })
      .catch(() => caches.match(event.request))
  );
});
