// Offline trails (#110). Keeps the app shell, and for each saved trail its data,
// photos and map tiles, so saved trails open with no signal.
const V = 'v1';
const SHELL = 'bkat-shell-' + V, DATA = 'bkat-data', TILES = 'bkat-tiles', STYLE = 'bkat-style-' + V;
const SHELL_URLS = ['/', '/vendor/maplibre-gl.js', '/vendor/maplibre-gl.css', '/vendor/maplibre-contour.js',
  '/brand/logo-cream.svg', '/brand/archivo.woff2', '/brand/montserrat.woff2', '/brand/favicon-cream-32.png'];

self.addEventListener('install', e => {
  e.waitUntil((async () => {
    const c = await caches.open(SHELL);
    await c.addAll(SHELL_URLS);
    // also keep the versioned app files the home page links to
    try {
      const html = await (await c.match('/')).text();
      const urls = [...html.matchAll(/(?:src|href)="((?:app|trek)\.(?:css|js)\?v=\d+|surf\/nav-switch\.js\?v=\d+)"/g)].map(m => '/' + m[1]);
      await c.addAll([...new Set(urls)]);
    } catch (err) {}
    await self.skipWaiting();
  })());
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => (k.startsWith('bkat-shell-') && k !== SHELL) || (k.startsWith('bkat-style-') && k !== STYLE)).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

const isTile = u => /\/tiles\/public\.[a-z_]+\/\d+\/\d+\/\d+\.pbf/.test(u.pathname) || (u.hostname === 'tiles.openfreemap.org' && /\/\d+\/\d+\/\d+\.pbf$/.test(u.pathname));
const isStyle = u => u.hostname === 'tiles.openfreemap.org' && !isTile(u);
const isData = u => u.origin === location.origin && /^\/api\/rpc\/(trail|explore)$/.test(u.pathname);
const isShellAsset = u => u.origin === location.origin && /^\/(app\.(css|js)|trek\.js|surf\/nav-switch\.js|vendor\/|brand\/)/.test(u.pathname);

async function networkFirst(req, cacheName, keep) {
  try {
    const r = await fetch(req);
    if (r.ok && keep) (await caches.open(cacheName)).put(req, r.clone());
    return r;
  } catch (err) {
    const hit = await caches.match(req, { ignoreVary: true });
    if (hit) return hit;
    throw err;
  }
}

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const u = new URL(req.url);
  if (req.mode === 'navigate' && u.origin === location.origin && (u.pathname === '/' || u.pathname === '/index.html')) {
    e.respondWith(networkFirst(req, SHELL, true).catch(() => caches.match('/')));
  } else if (isShellAsset(u)) {
    e.respondWith(networkFirst(req, SHELL, true));
  } else if (isData(u)) {
    // keep trail data only for trails that were saved offline (stored by the save message)
    e.respondWith(networkFirst(req, DATA, u.pathname.endsWith('/explore') && u.searchParams.has('ids')));
  } else if (isStyle(u)) {
    e.respondWith(networkFirst(req, STYLE, true));
  } else if (isTile(u)) {
    e.respondWith(networkFirst(req, TILES, false));
  } else if (req.destination === 'image' && u.origin !== location.origin) {
    e.respondWith(fetch(req).catch(() => caches.match(req, { ignoreVary: true }).then(r => r || Response.error())));
  }
});

// Tile maths for the trail's bounding box
const lon2x = (lon, z) => Math.floor((lon + 180) / 360 * 2 ** z);
const lat2y = (lat, z) => { const r = lat * Math.PI / 180; return Math.floor((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * 2 ** z); };
function tileUrls(templates, bbox) {
  const out = [];
  const pad = 0.01, [w, s, e2, n] = [bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad];
  for (const t of templates) {
    for (let z = t.minzoom; z <= t.maxzoom; z++) {
      const x0 = lon2x(w, z), x1 = lon2x(e2, z), y0 = lat2y(n, z), y1 = lat2y(s, z);
      if ((x1 - x0 + 1) * (y1 - y0 + 1) > 64) break;
      for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) out.push(t.url.replace('{z}', z).replace('{x}', x).replace('{y}', y));
    }
  }
  return out;
}
async function putAll(cacheName, urls, opts) {
  const c = await caches.open(cacheName);
  let ok = 0;
  await Promise.all(urls.map(async u => {
    try { const r = await fetch(u, opts); if (r.ok || r.type === 'opaque') { await c.put(u, r); ok++; } } catch (e) {}
  }));
  return ok;
}

self.addEventListener('message', e => {
  const m = e.data || {};
  if (m.type === 'offline-save') e.waitUntil((async () => {
    const id = +m.id;
    const dataUrl = new URL('/api/rpc/trail?tid=' + id, location.origin).href;
    const r = await fetch(dataUrl);
    if (!r.ok) return;
    const j = await r.clone().json();
    await (await caches.open(DATA)).put(dataUrl, r);
    const card = j.card || {};
    const photos = [card.photo, ...((j.photos || []).slice(0, 4).map(p => p.thumb || p.url))].filter(Boolean);
    await putAll(DATA, [...new Set(photos)], { mode: 'no-cors' });
    const bbox = card.bbox;
    const n = bbox ? await putAll(TILES, tileUrls(m.templates || [], bbox), {}) : 0;
    const meta = await caches.open(DATA);
    await meta.put('/offline/' + id, new Response(JSON.stringify({ id, name: card.name, tiles: n, at: Date.now() }), { headers: { 'Content-Type': 'application/json' } }));
    const cl = await self.clients.matchAll();
    cl.forEach(c => c.postMessage({ type: 'offline-ready', id }));
  })());
  if (m.type === 'offline-drop') e.waitUntil((async () => {
    const c = await caches.open(DATA);
    await c.delete(new URL('/api/rpc/trail?tid=' + (+m.id), location.origin).href);
    await c.delete('/offline/' + (+m.id));
  })());
});
