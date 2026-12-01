// frontend/public/service-worker.js
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

// App-shell caching only -- no push-event handler. Real Web Push delivery
// depends on Google FCM / Apple APNs (see the design spec's "Decided
// with the owner" item 5), deliberately out of scope. A future
// push handler would live in this same file without needing a rewrite.
//
// Plain JavaScript, not TypeScript: this file is served as-is from
// public/ (Next.js does not run it through its own build/bundle step),
// so a compiled .ts source would just be a second copy to keep in sync --
// simpler and less drift-prone to write it directly as the file that ships.

// v2: v1 answered every visit to / from its cache, so a page kept the HTML,
// CSP nonce and state of the first visit until the cache was cleared.
const CACHE_NAME = "normly-shell-v2";
const OFFLINE_PAGE = "/";
const SHELL_ASSETS = [OFFLINE_PAGE, "/manifest.webmanifest"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS)).then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(names.filter((n) => n !== CACHE_NAME).map((n) => caches.delete(n))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  // Pages always come from the server: each carries its own CSP nonce
  // (REQ-SEC-011) and the visitor's current state. The cached shell is only
  // the fallback when the network is gone.
  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_PAGE)));
    return;
  }
  event.respondWith(caches.match(request).then((cached) => cached ?? fetch(request)));
});
