#!/usr/bin/env python3
"""Add elevation to the database from the public Terrarium DEM tiles (AWS Open Data):
places.ele_m, trails.gain_m / min_ele / max_ele / profile (elevations along the longest part) / difficulty / est_hours / route_type."""
import os, math, json, io, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np, psycopg2
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); Z = 11; N = 2 ** Z; CACHE = os.path.join(HERE, 'data', 'dem'); os.makedirs(CACHE, exist_ok=True)
pw = dict(l.strip().split('=', 1) for l in open(os.path.join(HERE, '.env')))['POSTGRES_PASSWORD']
db = psycopg2.connect(host='127.0.0.1', port=5435, dbname='trails', user='trails', password=pw); cur = db.cursor()
def txy(lon, lat):
    x = (lon + 180) / 360 * N; y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * N
    return x, y
def fetch(t):
    p = os.path.join(CACHE, f'{t[0]}_{t[1]}.png')
    if not os.path.exists(p):
        for _ in range(4):
            try:
                d = urllib.request.urlopen(f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{t[0]}/{t[1]}.png', timeout=30).read()
                open(p, 'wb').write(d); break
            except Exception: pass
    return t
tiles = {}
def ele(lon, lat):
    x, y = txy(lon, lat); t = (int(x), int(y))
    if t not in tiles:
        try:
            a = np.asarray(Image.open(os.path.join(CACHE, f'{t[0]}_{t[1]}.png')).convert('RGB'), dtype=np.float32)
            tiles[t] = a[:, :, 0] * 256 + a[:, :, 1] + a[:, :, 2] / 256 - 32768
        except Exception: tiles[t] = None
        if len(tiles) > 600: tiles.pop(next(iter(tiles)))
    a = tiles[t]
    if a is None: return None
    return float(a[min(255, int((y - t[1]) * 256)), min(255, int((x - t[0]) * 256))])
def km(a, b): return math.hypot((a[0] - b[0]) * 111.32 * math.cos(math.radians(a[1])), (a[1] - b[1]) * 110.57)
cur.execute("select id, st_x(geom), st_y(geom) from places"); P = cur.fetchall()
cur.execute("select id, st_asgeojson(geom) from trails"); T = [(i, json.loads(g)['coordinates']) for i, g in cur.fetchall()]
need = {tuple(map(int, txy(x, y))) for _, x, y in P} | {tuple(map(int, txy(c[0], c[1]))) for _, parts in T for part in parts for c in part}
print('tiles', len(need), flush=True)
with ThreadPoolExecutor(24) as ex: list(ex.map(fetch, need))
print('downloaded', flush=True)
cur.execute("""alter table places add column if not exists ele_m int;
alter table trails add column if not exists gain_m int, add column if not exists min_ele int, add column if not exists max_ele int,
 add column if not exists profile jsonb, add column if not exists difficulty text, add column if not exists est_hours real, add column if not exists route_type text""")
P.sort(key=lambda r: txy(r[1], r[2])[0] // 1)
rows = [(e, i) for i, x, y in P for e in [ele(x, y)] if e is not None]
cur.executemany("update places set ele_m=%s where id=%s", [(round(e), i) for e, i in rows])
def resample(part, step):
    out = [part[0]]; acc = 0
    for a, b in zip(part, part[1:]):
        d = km(a, b)
        if d == 0: continue
        n = max(1, int(d / step))
        for k in range(1, n + 1): out.append((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n))
    return out
up = []
T.sort(key=lambda r: txy(*r[1][0][0][:2])[0] // 1)
for tid, parts in T:
    gain = 0; lo = 1e9; hi = -1e9; best = None; total = 0
    for part in parts:
        L = sum(km(a, b) for a, b in zip(part, part[1:])); total += L
        pts = resample(part, 0.05); es = [ele(x, y) for x, y in pts]
        if any(e is None for e in es) or len(es) < 2: continue
        w = 5; sm = np.convolve(np.pad(es, w // 2, mode='edge'), np.ones(w) / w, mode='valid')
        ref = sm[0]
        for e in sm:   # hysteresis: only count climbs of 6 m or more
            if e - ref >= 6: gain += e - ref; ref = e
            elif e < ref: ref = e
        lo = min(lo, sm.min()); hi = max(hi, sm.max())
        if best is None or L > best[0]: best = (L, pts, sm)
    if best is None: continue
    L, pts, sm = best; n = len(pts); idx = np.linspace(0, n - 1, min(n, 140)).astype(int)
    d = [0]
    for a, b in zip(pts, pts[1:]): d.append(d[-1] + km(a, b))
    prof = [[round(d[i], 3), round(float(sm[i])), round(pts[i][0], 5), round(pts[i][1], 5)] for i in idx]
    loop = len(parts) == 1 and km(parts[0][0], parts[0][-1]) < 0.15 and total > 0.5
    score = total + gain / 100
    diff = 'Easy' if score < 5 else 'Moderate' if score < 13 else 'Hard'
    hours = total / 4 + gain / 600
    up.append((int(round(gain)), int(round(lo)), int(round(hi)), json.dumps(prof), diff, round(float(hours), 2), 'Loop' if loop else ('Trail network' if len(parts) > 1 else 'Point to point'), tid))
cur.executemany("update trails set gain_m=%s,min_ele=%s,max_ele=%s,profile=%s,difficulty=%s,est_hours=%s,route_type=%s where id=%s", up)
cur.execute("update trails set difficulty=case when length_km<5 then 'Easy' when length_km<13 then 'Moderate' else 'Hard' end, route_type=coalesce(route_type,'Point to point'), est_hours=coalesce(est_hours,length_km/4) where difficulty is null")
db.commit(); print('places', len(rows), 'trails', len(up))
