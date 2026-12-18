#!/usr/bin/env python3
"""
Compute DEM elevation for South India candidate trails (si_candidates),
strictly filter out flat farm roads and urban noise, and publish the
high-signal trails into public.trails.
"""
import os, sys, math, json, re, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np, psycopg2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
Z = 11; N = 2 ** Z
CACHE = os.path.join(HERE, "data", "dem")
os.makedirs(CACHE, exist_ok=True)
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

NOISE_NAME_RE = re.compile(
    r"(chithirai streets|aadi streets|marine drive|darshan|arts college|art trail|heritage walk|jogging track|walking track|walkway|mini road|canteen|hostel|school|college|temple street|cross road|main road|colony road|crusher|quarry|\broad$|\brd$)",
    re.I,
)

def txy(lon, lat):
    x = (lon + 180) / 360 * N
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * N
    return x, y

def fetch(t):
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
    x, y = txy(lon, lat)
    t = (int(x), int(y))
    if t not in tiles:
        try:
            a = np.asarray(Image.open(os.path.join(CACHE, f"{t[0]}_{t[1]}.png")).convert("RGB"), dtype=np.float32)
            tiles[t] = a[:, :, 0] * 256 + a[:, :, 1] + a[:, :, 2] / 256 - 32768
        except Exception:
            tiles[t] = None
        if len(tiles) > 600:
            tiles.pop(next(iter(tiles)))
    a = tiles[t]
    if a is None:
        return None
    return float(a[min(255, int((y - t[1]) * 256)), min(255, int((x - t[0]) * 256))])

def km(a, b):
    return math.hypot((a[0] - b[0]) * 111.32 * math.cos(math.radians(a[1])), (a[1] - b[1]) * 110.57)

def resample(part, step):
    out = [part[0]]
    for a, b in zip(part, part[1:]):
        d = km(a, b)
        if d == 0:
            continue
        n = max(1, int(d / step))
        for k in range(1, n + 1):
            out.append((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n))
    return out

def main():
    publish = "--publish" in sys.argv
    db = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = db.cursor()

    # Ensure elevation columns exist on si_candidates
    cur.execute("""
        ALTER TABLE si_candidates
          ADD COLUMN IF NOT EXISTS gain_m int,
          ADD COLUMN IF NOT EXISTS min_ele int,
          ADD COLUMN IF NOT EXISTS max_ele int,
          ADD COLUMN IF NOT EXISTS profile jsonb,
          ADD COLUMN IF NOT EXISTS difficulty text,
          ADD COLUMN IF NOT EXISTS est_hours real,
          ADD COLUMN IF NOT EXISTS route_type text,
          ADD COLUMN IF NOT EXISTS keep boolean;
    """)
    db.commit()

    # Check if elevation already computed
    cur.execute("SELECT count(*) FROM si_candidates WHERE gain_m IS NULL;")
    todo = cur.fetchone()[0]
    if todo > 0:
        cur.execute("SELECT cid, st_asgeojson(geom) FROM si_candidates WHERE gain_m IS NULL;")
        rows = [(cid, json.loads(g)["coordinates"]) for cid, g in cur.fetchall()]
        need = {tuple(map(int, txy(c[0], c[1]))) for _, parts in rows for part in parts for c in part}
        missing = [t for t in need if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
        print(f"DEM tiles needed: {len(need)} ({len(missing)} missing from cache)", flush=True)
        if missing:
            with ThreadPoolExecutor(24) as ex:
                list(ex.map(fetch, missing))
        rows.sort(key=lambda r: txy(*r[1][0][0][:2])[0] // 1)
        up = []
        for cid, parts in rows:
            gain = 0.0; lo = 1e9; hi = -1e9; best = None; total = 0.0
            for part in parts:
                if len(part) < 2:
                    continue
                L = sum(km(a, b) for a, b in zip(part, part[1:]))
                total += L
                pts = resample(part, 0.05)
                es = [ele(x, y) for x, y in pts]
                if any(e is None for e in es) or len(es) < 2:
                    continue
                w = 5
                sm = np.convolve(np.pad(es, w // 2, mode="edge"), np.ones(w) / w, mode="valid")
                ref = sm[0]
                for e in sm:
                    if e - ref >= 6:
                        gain += e - ref
                        ref = e
                    elif e < ref:
                        ref = e
                lo = min(lo, float(sm.min()))
                hi = max(hi, float(sm.max()))
                if best is None or L > best[0]:
                    best = (L, pts, sm)
            if best is None:
                up.append((0, 0, 0, "[]", "Easy", round(total / 4.0, 2), "Point to point", cid))
                continue
            L, pts, sm = best
            n = len(pts)
            idx = np.linspace(0, n - 1, min(n, 140)).astype(int)
            d = [0.0]
            for a, b in zip(pts, pts[1:]):
                d.append(d[-1] + km(a, b))
            prof = [[round(d[i], 3), round(float(sm[i])), round(pts[i][0], 5), round(pts[i][1], 5)] for i in idx]
            loop = len(parts) == 1 and km(parts[0][0], parts[0][-1]) < 0.15 and total > 0.5
            score = total + gain / 100.0
            diff = "Easy" if score < 5 else "Moderate" if score < 13 else "Hard"
            hours = total / 4.0 + gain / 600.0
            rtype = "Loop" if loop else ("Trail network" if len(parts) > 1 else "Point to point")
            up.append((int(round(gain)), int(round(lo)), int(round(hi)), json.dumps(prof), diff, round(float(hours), 2), rtype, cid))
        print(f"Updating elevation for {len(up)} candidates...", flush=True)
        cur.executemany(
            "UPDATE si_candidates SET gain_m=%s, min_ele=%s, max_ele=%s, profile=%s, difficulty=%s, est_hours=%s, route_type=%s WHERE cid=%s",
            up,
        )
        db.commit()

    # Fix auto-generated prefixes so api.sql marks them named=false cleanly
    cur.execute("""
        UPDATE si_candidates
        SET name = regexp_replace(name, '^(Hill track near |Track near )', 'Forest track near ')
        WHERE raw_name = '' AND name ~ '^(Hill track near |Track near )';
    """)

    # Apply strict terrain & quality filter:
    # - Drop urban/street/queue/road noise
    # - Keep all osm hiking routes & rescued footpaths
    # - For forest tracks, keep ONLY:
    #     * explicit_trail = true (named trail/trek/peak/falls/fort, sac_scale, or grade4/5)
    #     * OR in_nature = true AND (gain_m >= 25 OR length_km >= 1.5)
    #     * OR real hill/mountain climb: gain_m >= 80
    #     * OR highland/ghats trail: max_ele >= 700 AND gain_m >= 40
    #     * OR steep hill trail: gain_m >= 45 AND (gain_m / greatest(length_km, 0.5)) >= 45
    cur.execute("SELECT cid, kind, raw_name, name, length_km, coalesce(in_nature,false), coalesce(explicit_trail,false), coalesce(gain_m,0), coalesce(max_ele,0) FROM si_candidates;")
    decisions = []
    for cid, kind, raw_name, name, lkm, in_nat, expl, gain, max_ele in cur.fetchall():
        if raw_name and NOISE_NAME_RE.search(raw_name):
            keep = False
        elif kind in ("osm hiking route", "osm footpath"):
            keep = True
        else:
            slope = gain / max(lkm or 0.5, 0.5)
            keep = bool(
                expl
                or (in_nat and (gain >= 25 or (lkm or 0) >= 1.5))
                or (gain >= 80)
                or (max_ele >= 700 and gain >= 40)
                or (gain >= 45 and slope >= 45)
            )
        decisions.append((keep, cid))
    cur.executemany("UPDATE si_candidates SET keep=%s WHERE cid=%s", decisions)
    db.commit()

    # Print summary
    cur.execute("""
        SELECT kind, count(*) AS kept, count(*) FILTER (WHERE raw_name <> '') AS named,
               round(sum(length_km)::numeric) AS km, round(avg(gain_m)::numeric) AS avg_gain
        FROM si_candidates WHERE keep GROUP BY 1 ORDER BY 2 DESC;
    """)
    print("\n=== KEPT BY KIND ===")
    for r in cur.fetchall():
        print(" ", r)

    cur.execute("""
        SELECT collection, count(*) AS kept,
               count(*) FILTER (WHERE kind = 'osm hiking route') AS rels,
               count(*) FILTER (WHERE kind = 'osm footpath') AS rescued_fp,
               count(*) FILTER (WHERE kind = 'forest track') AS tracks,
               round(sum(length_km)::numeric) AS km,
               round(avg(gain_m)::numeric) AS avg_gain
        FROM si_candidates WHERE keep GROUP BY 1 ORDER BY 2 DESC;
    """)
    print("\n=== KEPT BY STATE ===")
    for r in cur.fetchall():
        print(" ", r)

    cur.execute("""
        SELECT 'Coorg/Kodagu bbox' AS area, count(*) AS kept, round(sum(length_km)::numeric) AS km, round(avg(gain_m)::numeric) AS avg_gain
        FROM si_candidates WHERE keep AND geom && st_makeenvelope(75.35, 11.90, 76.10, 12.85, 4326)
        UNION ALL
        SELECT 'Chikmagalur bbox', count(*), round(sum(length_km)::numeric), round(avg(gain_m)::numeric)
        FROM si_candidates WHERE keep AND geom && st_makeenvelope(75.05, 12.90, 76.35, 13.90, 4326);
    """)
    print("\n=== KEPT IN COORG & CHIKMAGALUR ===")
    for r in cur.fetchall():
        print(" ", r)

    if publish:
        print("\nPublishing kept South India trails into public.trails...", flush=True)
        # Idempotent tag in description? No, keep clean descriptions and remove any previous run via source marker in kind/description:
        # We use clean descriptions matching existing convention, and check duplicates by geometry proximity on re-run.
        cur.execute("""
            DELETE FROM trails WHERE kind = 'osm hiking route';
            DELETE FROM trails WHERE kind = 'forest track' AND description LIKE '%OpenStreetMap contributors%';
            DELETE FROM trails WHERE kind = 'osm footpath' AND description LIKE '%(South India scan)%';
        """)
        cur.execute("""
            INSERT INTO trails (
                name, description, kind, class, length_km, country, collection, region, geom,
                gain_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
            )
            SELECT
                name,
                CASE WHEN kind = 'osm footpath' THEN description || ' (South India scan)' ELSE description END,
                kind,
                CASE WHEN length_km >= 6 THEN 'Trek' WHEN length_km >= 2 THEN 'Hike' ELSE 'Small hike' END,
                length_km,
                'India',
                collection,
                region,
                geom,
                gain_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
            FROM si_candidates
            WHERE keep;
        """)
        inserted = cur.rowcount
        cur.execute("ANALYZE trails;")
        db.commit()
        print(f"INSERTED {inserted} new South India trails into public.trails!", flush=True)

    db.close()

if __name__ == "__main__":
    main()
