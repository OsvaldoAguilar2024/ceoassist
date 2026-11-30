// Service worker de CEO Assistant (base: el de AcompañApp): guarda lo básico para abrir sin internet y recibe los avisos.
const CACHE = 'ceo-{{ VERSION }}';
const P = '{{ PREFIJO }}';
const BASICOS = [P + '/static/css/app.css', P + '/static/js/app.js', P + '/static/js/flowbite.min.js', P + '/static/marca/simbolo.png', P + '/static/marca/icono-192.png'];

self.addEventListener('install', (e) => { e.waitUntil(caches.open(CACHE).then((c) => c.addAll(BASICOS)).catch(() => {}).then(() => self.skipWaiting())); });
self.addEventListener('activate', (e) => { e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())); });

// Archivos estáticos (CSS, JS, imágenes): primero lo guardado, así cambiar de pantalla no los vuelve a bajar.
// Llevan ?v=<versión>, así que cada despliegue nuevo los baja una sola vez.
// Páginas: primero la red; si no hay internet, la última que se vio.
self.addEventListener('fetch', (e) => {
  const req = e.request; const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== location.origin || !url.pathname.startsWith(P + '/')) return;
  if (url.pathname.startsWith(P + '/api/') || url.pathname.startsWith(P + '/admin')) return;
  if (url.pathname.startsWith(P + '/static/')) {
    e.respondWith(caches.open(CACHE).then((c) => c.match(req).then((guardado) => guardado || fetch(req).then((r) => { if (r.ok) c.put(req, r.clone()); return r; }))));
    return;
  }
  e.respondWith(fetch(req).then((r) => {
    if (r.ok && (url.pathname.startsWith(P + '/static/') || req.mode === 'navigate')) { const copia = r.clone(); caches.open(CACHE).then((c) => c.put(req, copia)); }
    return r;
  }).catch(() => caches.match(req).then((r) => r || caches.match(P + '/'))));
});

self.addEventListener('push', (event) => {
  let d = {};
  try { d = event.data ? event.data.json() : {}; } catch (_) { d = { texto: event.data && event.data.text() }; }
  event.waitUntil(self.registration.showNotification(d.titulo || 'CEO Assistant', {
    body: d.texto || 'Tienes un recordatorio', icon: P + '/static/marca/icono-192.png', badge: P + '/static/marca/icono-192.png',
    tag: d.tag || 'ceo', data: { url: d.url || P + '/' },
  }));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || P + '/';
  event.waitUntil((async () => {
    const lista = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    for (const c of lista) { if ('focus' in c) { c.navigate(url).catch(() => {}); return c.focus(); } }
    return self.clients.openWindow(url);
  })());
});
