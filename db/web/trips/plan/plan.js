// Trip planner (#112): treks, wildlife reserves and surf breaks around a base, on one map.
(() => {
const $ = s => document.querySelector(s);
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
const api = (fn, p) => fetch('/api/rpc/' + fn + '?' + new URLSearchParams(p)).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });
const BASES = [['Coorg', 75.74, 12.42], ['Chikmagalur', 75.77, 13.32], ['Gokarna', 74.32, 14.55], ['Goa', 73.83, 15.5], ['Wayanad', 76.08, 11.69],
  ['Ooty', 76.70, 11.41], ['Munnar', 77.06, 10.09], ['Varkala', 76.72, 8.73], ['Lonavala', 73.41, 18.75], ['Manali', 77.19, 32.24],
  ['Rishikesh', 78.27, 30.09], ['Leh', 77.58, 34.15], ['Bali', 115.17, -8.72], ['South Sri Lanka', 80.45, 5.95]];
const KIND = { t: 'trek', r: 'reserve', b: 'surf break' };
const S = { base: null, km: 80, near: null, tab: 't', plan: [] };
const markers = { near: [], plan: [], base: null };
const key = it => it.k + it.id;

const map = new maplibregl.Map({ container: 'map', style: 'https://tiles.openfreemap.org/styles/liberty', center: [78, 18], zoom: 4.2, attributionControl: { compact: true } });
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
const ready = new Promise(r => map.once('load', r));
ready.then(() => {
  map.addSource('route', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
  map.addLayer({ id: 'route', type: 'line', source: 'route', paint: { 'line-color': '#F0A21E', 'line-width': 3, 'line-dasharray': [2, 1.5] } });
});

// rough road distance and drive time between two points
function hav(a, b) { const R = 6371, d = x => x * Math.PI / 180, dl = d(b[1] - a[1]), dn = d(b[0] - a[0]);
  const h = Math.sin(dl / 2) ** 2 + Math.cos(d(a[1])) * Math.cos(d(b[1])) * Math.sin(dn / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(h)); }
const road = km => km * 1.35;
const drive = km => { const m = Math.max(10, Math.round(road(km) / 40 * 60 / 10) * 10), h = Math.floor(m / 60), r = m % 60; return h ? h + ' h' + (r ? ' ' + r + ' min' : '') : m + ' min'; };

// --- bases
const BB = $('#bases');
BASES.forEach(([n, x, y]) => { const b = el('button', null, n); b.type = 'button'; b.onclick = () => setBase([x, y], n); BB.append(b); });
map.on('click', e => { if (e.originalEvent.target.closest('.maplibregl-marker')) return; setBase([+e.lngLat.lng.toFixed(4), +e.lngLat.lat.toFixed(4)]); });
$('#km').oninput = e => { $('#kmv').textContent = e.target.value + ' km'; };
$('#km').onchange = e => { S.km = +e.target.value; if (S.base) loadNear(); save(); };

async function setBase(pt, name) {
  S.base = pt;
  BB.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b.textContent === name));
  await ready;
  if (markers.base) markers.base.remove();
  markers.base = new maplibregl.Marker({ element: el('div', 'basepin') }).setLngLat(pt).addTo(map);
  map.easeTo({ center: pt, zoom: S.km > 120 ? 7 : 8, duration: 600 });
  loadNear(); save();
}

async function loadNear() {
  $('#near').hidden = false; const L = $('#list'); L.replaceChildren(el('li', 'empty', 'Looking around…'));
  try { S.near = await api('plan_near', { lon: S.base[0], lat: S.base[1], km: S.km }); }
  catch (e) { L.replaceChildren(el('li', 'empty', 'Could not load places. Check your connection and try again.')); return; }
  ['t', 'r', 'b'].forEach(k => { $('.tabs [data-k="' + k + '"] span').textContent = (S.near[{ t: 'trails', r: 'reserves', b: 'breaks' }[k]] || []).length; });
  drawNear(); renderList();
}
const nearOf = k => (S.near && S.near[{ t: 'trails', r: 'reserves', b: 'breaks' }[k]]) || [];

document.querySelectorAll('.tabs button').forEach(b => b.onclick = () => {
  S.tab = b.dataset.k; document.querySelectorAll('.tabs button').forEach(x => x.setAttribute('aria-selected', x === b)); renderList(); });

function card(it) {
  const li = el('li'); li.dataset.key = key(it);
  if (it.photo) { const i = el('img'); i.src = it.photo.replace(/\/(\d+)px-/, '/330px-'); i.alt = ''; i.loading = 'lazy'; li.append(i); } else li.append(el('i'));
  const t = el('div'), b = el('b'), a = el('a', null, it.name); a.href = it.url; a.target = '_blank'; a.rel = 'noopener'; b.append(a);
  const d = S.base ? hav(S.base, [it.lon, it.lat]) : null;
  t.append(b, el('small', null, [it.sub, d != null && Math.round(road(d)) + ' km by road, about ' + drive(d)].filter(Boolean).join(' · ')));
  const add = el('button', 'add'); add.type = 'button'; const on = S.plan.some(p => key(p) === key(it));
  add.textContent = on ? '✓' : '+'; add.setAttribute('aria-pressed', on); add.setAttribute('aria-label', (on ? 'Remove ' : 'Add ') + it.name + (on ? ' from' : ' to') + ' your plan');
  add.onclick = () => toggle(it);
  li.append(t, add);
  li.onmouseenter = () => hl(key(it), true); li.onmouseleave = () => hl(key(it), false);
  return li;
}
function renderList() {
  const L = $('#list'), items = nearOf(S.tab);
  L.replaceChildren(...(items.length ? items.map(card) : [el('li', 'empty', 'Nothing of this kind within ' + S.km + ' km. Try a bigger radius.')]));
}
function hl(k, on) { const m = markers.near.find(x => x.k === k); if (m) m.m.getElement().classList.toggle('on', on); }

function drawNear() {
  markers.near.forEach(x => x.m.remove()); markers.near = [];
  ['t', 'r', 'b'].forEach(k => nearOf(k).forEach(it => {
    const e = el('div', 'pin ' + k); e.title = it.name + ' (' + KIND[k] + ')';
    e.onclick = ev => { ev.stopPropagation(); S.tab = k; document.querySelectorAll('.tabs button').forEach(x => x.setAttribute('aria-selected', x.dataset.k === k)); renderList();
      const li = $('#list li[data-key="' + key(it) + '"]'); if (li) { li.scrollIntoView({ block: 'center', behavior: 'smooth' }); li.classList.add('hl'); setTimeout(() => li.classList.remove('hl'), 1500); } };
    markers.near.push({ k: key(it), m: new maplibregl.Marker({ element: e }).setLngLat([it.lon, it.lat]).addTo(map) });
  }));
}

// --- plan
function toggle(it) {
  const i = S.plan.findIndex(p => key(p) === key(it));
  if (i >= 0) S.plan.splice(i, 1); else S.plan.push(it);
  renderPlan(); renderList(); save();
}
function move(i, d) { const j = i + d; if (j < 0 || j >= S.plan.length) return; [S.plan[i], S.plan[j]] = [S.plan[j], S.plan[i]]; renderPlan(); save(); }
function renderPlan() {
  const P = $('#planlist'); $('#plan').hidden = !S.plan.length; P.textContent = '';
  let tot = 0, prev = S.base;
  S.plan.forEach((it, i) => {
    const li = el('li'), t = el('div'), b = el('b'), a = el('a', null, it.name); a.href = it.url; a.target = '_blank'; a.rel = 'noopener'; b.append(a);
    t.append(b, el('small', null, ' · ' + KIND[it.k]));
    const c = el('div', 'ctl');
    [['↑', -1, 'Move up'], ['↓', 1, 'Move down']].forEach(([s, d, l]) => { const x = el('button', 'ico', s); x.type = 'button'; x.setAttribute('aria-label', l + ': ' + it.name); x.onclick = () => move(i, d); c.append(x); });
    const rm = el('button', 'ico', '×'); rm.type = 'button'; rm.setAttribute('aria-label', 'Remove ' + it.name); rm.onclick = () => toggle(it); c.append(rm);
    li.append(t, c);
    if (prev) { const d = hav(prev, [it.lon, it.lat]); tot += d; li.append(el('div', 'leg', (i ? 'From stop ' + i : 'From your base') + ': ' + Math.round(road(d)) + ' km, about ' + drive(d))); }
    prev = [it.lon, it.lat]; P.append(li);
  });
  $('#tot').textContent = S.plan.length > 1 || S.base ? 'Total driving: about ' + Math.round(road(tot)) + ' km, ' + drive(tot) + ' on the road.' : '';
  drawPlan();
}
async function drawPlan() {
  await ready;
  markers.plan.forEach(m => m.remove()); markers.plan = [];
  S.plan.forEach((it, i) => { const e = el('div', 'pin n', String(i + 1)); e.title = it.name; markers.plan.push(new maplibregl.Marker({ element: e }).setLngLat([it.lon, it.lat]).addTo(map)); });
  const coords = [...(S.base ? [S.base] : []), ...S.plan.map(p => [p.lon, p.lat])];
  map.getSource('route').setData({ type: 'FeatureCollection', features: coords.length > 1 ? [{ type: 'Feature', geometry: { type: 'LineString', coordinates: coords } }] : [] });
}

// --- search
const Q = $('#q'), SG = $('#sugg'); let qt, qn = 0;
Q.oninput = () => { clearTimeout(qt); const v = Q.value.trim(); if (v.length < 3) { SG.hidden = true; return; }
  qt = setTimeout(async () => { const n = ++qn; let r = []; try { r = await api('plan_search', { q: v }); } catch (e) {} if (n !== qn) return;
    SG.replaceChildren(...r.map(x => { const li = el('li'); li.setAttribute('role', 'option'); li.append(el('span', null, x.name), el('small', null, KIND[x.k] + (x.sub ? ', ' + x.sub : '')));
      li.onclick = () => pick(x); return li; })); SG.hidden = !r.length; }, 220); };
Q.onkeydown = e => { const o = [...SG.children], i = o.findIndex(x => x.getAttribute('aria-selected') === 'true');
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); o.forEach(x => x.setAttribute('aria-selected', 'false')); const j = (i + (e.key === 'ArrowDown' ? 1 : -1) + o.length) % o.length; if (o[j]) o[j].setAttribute('aria-selected', 'true'); }
  else if (e.key === 'Enter' && i >= 0) o[i].click(); else if (e.key === 'Escape') SG.hidden = true; };
document.addEventListener('click', e => { if (!e.target.closest('.find')) SG.hidden = true; });
async function pick(x) {
  SG.hidden = true; Q.value = x.name;
  const [it] = await api('plan_resolve', { items: x.k + x.id }); if (!it) return;
  if (!S.plan.some(p => key(p) === key(it))) S.plan.push(it);
  renderPlan(); setBase([it.lon, it.lat]);
}

// --- share via the address
function save() {
  const h = (S.base ? '@' + S.base.join(',') + '&km=' + S.km : '') + (S.plan.length ? '&p=' + S.plan.map(key).join(',') : '');
  history.replaceState(null, '', h ? '#' + h.replace(/^&/, '') : location.pathname);
}
$('#share').onclick = async e => { save(); try { await navigator.clipboard.writeText(location.href); e.target.textContent = 'Link copied'; } catch (err) { prompt('Copy this link', location.href); }
  setTimeout(() => e.target.textContent = 'Copy link', 1800); };
(async () => {
  const h = new URLSearchParams(location.hash.slice(1).replace(/^@([-\d.]+),([-\d.]+)/, 'base=$1,$2'));
  if (h.get('km')) { S.km = Math.min(200, Math.max(20, +h.get('km') || 80)); $('#km').value = S.km; $('#kmv').textContent = S.km + ' km'; }
  if (h.get('p')) { try { S.plan = await api('plan_resolve', { items: h.get('p') }); } catch (e) {} renderPlan(); }
  const b = (h.get('base') || '').split(',').map(Number);
  if (b.length === 2 && b.every(isFinite)) setBase(b);
  else if (S.plan.length) setBase([S.plan[0].lon, S.plan[0].lat]);
})();
})();
