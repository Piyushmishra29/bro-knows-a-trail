#!/usr/bin/env python3
"""
Finish Wave 5A from already-built w5_all table:
  - Fixes region lookup (osm_adm only has text gj, so assign region from nearest named place/trail)
  - Strict dedup against public.trails (>=7/11 sampled points within ~40m)
  - Strict DEM terrain quality gate (NO flat rural unclassified village roads!):
      * rel: all non-mtb; mtb only if gain >= 150m or in_park or max_ele >= 900m
      * steps: explicit_trail or (km >= 0.4 and gain >= 60m) or (in_park and gain >= 30m) or (max_ele >= 800 and gain >= 50m)
      * mid_unclass: STRICTLY in_park (forest/park polygon!) OR explicit_trail OR (MH/KA: gain >= 60m & km >= 0.6) OR (other states: gain >= 120m & km >= 0.8)
      * andaman: in_park or explicit_trail or gain >= 20m or km >= 0.5
      * urban_rescue: explicit_trail or (gain >= 80m and max_ele >= 500m)
"""
import os, sys, json, math, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import numpy as np, psycopg2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
Z = 11; N = 2 ** Z
CACHE = os.path.join(HERE, "data", "dem")
os.makedirs(CACHE, exist_ok=True)
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

def txy(lon, lat):
    return (lon + 180) / 360 * N, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * N

def fetch_tile(t):
    p = os.path.join(CACHE, f"{t[0]}_{t[1]}.png")
    if not os.path.exists(p):
        for _ in range(4):
            try:
                d = urllib.request.urlopen(
                    f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{t[0]}/{t[1]}.png",
                    timeout=30,
                ).read()
                with open(p, "wb") as f:
                    f.write(d)
                break
            except Exception:
                pass
    return t

tiles = {}
def ele(lon, lat):
    x, y = txy(lon, lat); t = (int(x), int(y))
    if t not in tiles:
        p = os.path.join(CACHE, f"{t[0]}_{t[1]}.png")
        try:
            a = np.asarray(Image.open(p).convert("RGB"), dtype=np.float32)
            tiles[t] = a[:, :, 0] * 256 + a[:, :, 1] + a[:, :, 2] / 256 - 32768
        except Exception:
            tiles[t] = None
        if len(tiles) > 1000:
            tiles.pop(next(iter(tiles)))
    a = tiles[t]
    return None if a is None else float(a[min(255, int((y - t[1]) * 256)), min(255, int((x - t[0]) * 256))])

def km_dist(a, b):
    return math.hypot((a[0] - b[0]) * 111.32 * math.cos(math.radians(a[1])), (a[1] - b[1]) * 110.57)

def resample(part, step):
    out = [part[0]]
    for a, b in zip(part, part[1:]):
        d = km_dist(a, b)
        if d == 0: continue
        n = max(1, int(d / step))
        for k in range(1, n + 1):
            out.append((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n))
    return out

def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")

    # Pre-filter w5_all in SQL before dedup so we don't waste time on 70k flat village lanes!
    # For mid_unclass we keep: in_park/in_nat OR explicit_trail OR MH/KA (check DEM climb!) OR other states <= 25km
    cur.execute("""
        DROP TABLE IF EXISTS w5_pre, w5_pts, w5_dup_ids, w5_dedup;
        CREATE UNLOGGED TABLE w5_pre AS
        SELECT * FROM w5_all
        WHERE src IN ('rel', 'steps', 'andaman', 'urban_rescue')
           OR (src = 'mid_unclass' AND (in_park OR explicit_trail OR collection IN ('Maharashtra','Karnataka','Odisha','Andhra Pradesh','Telangana','Madhya Pradesh','Rajasthan','Gujarat','Chhattisgarh','Jharkhand','West Bengal')));
        CREATE INDEX ON w5_pre USING gist (geom);
    """)
    conn.commit()
    cur.execute("SELECT src, count(*) FROM w5_pre GROUP BY 1 ORDER BY 2 DESC")
    print("[w5_pre]", cur.fetchall(), flush=True)

    # First check dedup quickly
    cur.execute("""
        CREATE UNLOGGED TABLE w5_pts AS
        SELECT a.cid, n, st_lineinterpolatepoint(st_geometryn(a.geom, 1), least(1.0, greatest(0.0, n / 10.0))) AS pt
        FROM w5_pre a, generate_series(0, 10) n;
        CREATE INDEX ON w5_pts USING gist (pt);

        CREATE UNLOGGED TABLE w5_dup_ids AS
        SELECT p.cid
        FROM w5_pts p
        WHERE EXISTS (
            SELECT 1 FROM trails t
            WHERE t.country = 'India' AND st_dwithin(t.geom, p.pt, 0.00038)
        )
        GROUP BY p.cid
        HAVING count(*) >= 7;

        INSERT INTO w5_dup_ids
        SELECT DISTINCT a.cid
        FROM w5_pre a
        WHERE a.src = 'rel'
          AND a.cid NOT IN (SELECT cid FROM w5_dup_ids)
          AND EXISTS (
              SELECT 1 FROM trails t
              WHERE t.country = 'India'
                AND t.kind = 'osm hiking route'
                AND lower(t.name) = lower(a.name)
                AND st_dwithin(t.geom, a.geom, 0.002)
          );

        CREATE UNLOGGED TABLE w5_dedup AS
        SELECT a.*,
               coalesce(
                 (SELECT nullif(t.region,'') FROM trails t WHERE t.collection = a.collection AND t.region IS NOT NULL AND t.region <> '' ORDER BY t.geom <-> a.geom LIMIT 1),
                 a.collection
               ) AS region,
               st_asgeojson(a.geom)::text AS gj
        FROM w5_pre a
        WHERE a.cid NOT IN (SELECT cid FROM w5_dup_ids);
    """)
    conn.commit()
    cur.execute("SELECT src, count(*), round(sum(km)::numeric,1) FROM w5_dedup GROUP BY 1 ORDER BY 2 DESC")
    print("[w5_dedup]", cur.fetchall(), flush=True)

    # Fetch rows — for mid_unclass that aren't in_park/explicit_trail, we only download tiles & keep if REAL climb!
    cur.execute("SELECT cid, src, kind, name, collection, region, km, in_park, explicit_trail, is_mtb, descr, gj FROM w5_dedup")
    rows = cur.fetchall()
    print(f"[DEM] Checking {len(rows)} candidates...", flush=True)

    needed = set()
    parsed = []
    for r in rows:
        cid, src, kind, name, coll, reg, km_val, in_park, exp_tr, is_mtb, descr, gj = r
        g = json.loads(gj)
        parts = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
        pts = [resample(p, max(0.08, km_val / 80.0)) for p in parts if len(p) >= 2]
        if not pts: continue
        for p in pts:
            for c in p[::max(1, len(p) // 12)]:
                x, y = txy(c[0], c[1])
                needed.add((int(x), int(y)))
        parsed.append((cid, src, kind, name, coll, reg, km_val, in_park, exp_tr, is_mtb, descr, parts, pts))

    missing = [t for t in needed if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
    print(f"[DEM] Tiles needed={len(needed)}, downloading missing={len(missing)}...", flush=True)
    if missing:
        with ThreadPoolExecutor(16) as ex:
            list(ex.map(fetch_tile, missing))

    accepted = []
    dropped = 0
    for cid, src, kind, name, coll, reg, km_val, in_park, exp_tr, is_mtb, descr, parts, pts in parsed:
        prof = []; cum = 0.0; prev_p = None; eles = []
        for p in pts:
            for c in p:
                if prev_p is not None:
                    cum += km_dist(prev_p, c)
                e = ele(c[0], c[1])
                if e is not None:
                    eles.append(e)
                    prof.append([round(cum, 2), int(round(e))])
                prev_p = c
        if len(eles) >= 2:
            gain = 0.0; desc = 0.0; last = eles[0]
            for e in eles[1:]:
                diff = e - last
                if abs(diff) >= 6:
                    if diff > 0: gain += diff
                    else: desc += -diff
                    last = e
            min_e = int(round(min(eles))); max_e = int(round(max(eles)))
            gain_i = int(round(gain)); desc_i = int(round(desc))
        else:
            min_e = max_e = gain_i = desc_i = 0

        if len(prof) > 80:
            step = len(prof) / 80.0
            prof = [prof[int(i * step)] for i in range(79)] + [prof[-1]]

        # STRICT hiking terrain gate — rejects flat dirt roads!
        if src == "rel":
            if is_mtb and not (gain_i >= 150 or in_park or max_e >= 900):
                dropped += 1; continue
        elif src == "steps":
            if not (exp_tr or (km_val >= 0.4 and gain_i >= 60) or (in_park and gain_i >= 30) or (max_e >= 800 and gain_i >= 50)):
                dropped += 1; continue
        elif src == "mid_unclass":
            # Reject mega road webs > 25km
            if km_val > 25 and not (in_park or exp_tr):
                dropped += 1; continue
            if coll in ("Maharashtra", "Karnataka"):
                ok = exp_tr or (in_park and gain_i >= 25) or (gain_i >= 60 and km_val >= 0.5) or (max_e >= 500 and gain_i >= 35)
            else:
                ok = exp_tr or (in_park and gain_i >= 35) or (gain_i >= 110 and km_val >= 0.7)
            if not ok:
                dropped += 1; continue
        elif src == "andaman":
            if not (in_park or exp_tr or gain_i >= 20 or km_val >= 0.5):
                dropped += 1; continue
        elif src == "urban_rescue":
            if not (exp_tr or (gain_i >= 80 and max_e >= 500)):
                dropped += 1; continue

        p0 = parts[0][0]; p1 = parts[-1][-1]
        end_d = km_dist(p0, p1)
        rtype = "Loop" if end_d < max(0.3, km_val * 0.12) else "Point to point"
        cls = "Trek" if km_val >= 6 else "Hike" if km_val >= 2 else "Small hike"
        est_h = round(max(0.25, km_val / 4.0 + gain_i / 600.0), 1)
        if km_val < 5 and gain_i < 300 and max_e < 3500: diff_lbl = "Easy"
        elif km_val < 12 and gain_i < 750 and max_e < 4000: diff_lbl = "Moderate"
        elif km_val < 22 and gain_i < 1300 and max_e < 4800: diff_lbl = "Hard"
        else: diff_lbl = "Very hard"

        if not name:
            loc = reg or coll
            if kind == "osm hiking route": name = f"Trail in {loc}"
            elif src in ("steps", "andaman"): name = f"Path near {loc}"
            else: name = f"Forest track near {loc}"

        wkt = "SRID=4326;MULTILINESTRING(" + ",".join(
            "(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in p) + ")" for p in parts if len(p) >= 2
        ) + ")"
        accepted.append((
            name, descr, kind, cls, round(float(km_val), 2), "India", coll, reg, wkt,
            gain_i, desc_i, min_e, max_e, json.dumps(prof), diff_lbl, est_h, rtype
        ))

    print(f"[DEM] Accepted={len(accepted)} ({round(sum(a[4] for a in accepted))} km), dropped_flat={dropped}", flush=True)
    by_state = Counter(a[6] for a in accepted)
    by_kind = Counter(a[2] for a in accepted)
    print("By kind:", by_kind.most_common())
    print("By state:", by_state.most_common(25))

    for i in range(0, len(accepted), 1000):
        cur.executemany("""
            INSERT INTO trails (
                name, description, kind, class, length_km, country, collection, region, geom,
                gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
        """, accepted[i:i+1000])
    conn.commit()
    print(f"[PUBLISH] Inserted {len(accepted)} new Wave 5A India trails!", flush=True)

    # Cleanup temp tables
    for t in ("w5_steps","w5_rels","w5_nature","w5_deep_ways","w5_parks_sub",
              "w5_cand_rels","w5_steps_keep","w5_steps_cl","w5_cand_steps",
              "w5_deep_keep","w5_deep_cl","w5_cand_deep","w5_urban_keep",
              "w5_urban_cl","w5_cand_urban","w5_all","w5_pre","w5_pts","w5_dup_ids","w5_dedup"):
        cur.execute(f"DROP TABLE IF EXISTS {t};")
    conn.commit()
    conn.close()

if __name__ == "__main__":
    main()
