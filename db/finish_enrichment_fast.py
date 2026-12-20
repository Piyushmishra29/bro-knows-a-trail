#!/usr/bin/env python3
"""
Fast completion of remaining enrichments on all 161k+ trails and newly added SE Asia places:
  1. Fill terrain_note, descent_m, avg_grade_pct, max_grade_pct, water_count, camp_count,
     viewpoint_count, permit_likely on all trails where NULL/empty.
  2. Fast per-country nearest_town / nearest_town_km via pure GiST KNN (no extra WHERE filter!).
  3. Link places in Thailand, Vietnam, Laos to public.parks (park_name) + refresh parks.places_count
     via hash-join CTE.
  4. Fill climate_monthly, best_months, best_time_note on all places where climate_monthly IS NULL
     using cached db/data/climate/p_<lat>_<lon>.json cells (fetching any missing cell if needed).
"""
import os, json, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
CDIR = os.path.join(HERE, "data", "climate")
os.makedirs(CDIR, exist_ok=True)
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
MONTHS = ["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"]
MNAME = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]

def fetch_cell(cell):
    lat, lon = cell
    p = os.path.join(CDIR, f"p_{lat}_{lon}.json")
    if os.path.exists(p):
        try: return cell, json.load(open(p))
        except Exception: pass
    url = (
        f"https://power.larc.nasa.gov/api/temporal/climatology/point?"
        f"parameters=T2M_MAX,T2M_MIN,PRECTOTCORR&community=RE&longitude={lon}&latitude={lat}&format=JSON"
    )
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "BroKnowsATrail/1.0"})
            d = json.loads(urllib.request.urlopen(req, timeout=25).read().decode("utf-8"))
            parm = d["properties"]["parameter"]
            elev = float(d["geometry"]["coordinates"][2])
            rec = {
                "elev_m": elev,
                "tmin": [round(float(parm["T2M_MIN"][m]), 1) for m in MONTHS],
                "tmax": [round(float(parm["T2M_MAX"][m]), 1) for m in MONTHS],
                "rain": [round(float(parm["PRECTOTCORR"][m]) * 30.4, 0) for m in MONTHS],
            }
            json.dump(rec, open(p, "w"))
            return cell, rec
        except Exception:
            time.sleep(1.0)
    return cell, None

def best_window(clim):
    good = []
    for i, (tmin, tmax, rain) in enumerate(clim):
        score = 0
        if 4 <= tmax <= 27: score += 3
        elif 0 <= tmax <= 32: score += 1
        elif tmax > 34 or tmax < -4: score -= 2
        if rain <= 60: score += 3
        elif rain <= 130: score += 1
        elif rain >= 220: score -= 3
        if tmin >= -5: score += 1
        good.append((i, score))
    ok = [x[0] for x in good if x[1] >= 4]
    if not ok:
        ok = [x[0] for x in sorted(good, key=lambda z: -z[1])[:3]]
    ok = sorted(set(ok))
    ranges = []
    s = e = ok[0]
    for m in ok[1:]:
        if m == e + 1: e = m
        else: ranges.append((s, e)); s = e = m
    ranges.append((s, e))
    bm = ", ".join(MNAME[a] if a == b else f"{MNAME[a]}-{MNAME[b]}" for a, b in ranges)
    best_tmin = min(clim[m][0] for m in ok); best_tmax = max(clim[m][1] for m in ok)
    wet_m = max(range(12), key=lambda i: clim[i][2])
    note = f"Typically driest/clearest in {bm} ({best_tmin:.0f}–{best_tmax:.0f}°C). Wettest around {MNAME[wet_m]} (~{clim[wet_m][2]:.0f} mm/mo). Source: NASA POWER 30-yr climatology (elevation-adjusted)."
    return bm, note

def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")

    # 1. Fill terrain_note, grades, counts, permit_likely
    cur.execute("""
        UPDATE trails
        SET water_count = coalesce(water_count, 0),
            camp_count = coalesce(camp_count, 0),
            viewpoint_count = coalesce(viewpoint_count, 0),
            descent_m = coalesce(descent_m, gain_m, 0),
            avg_grade_pct = coalesce(avg_grade_pct, CASE WHEN length_km > 0.05 THEN least(60, round((coalesce(gain_m,0) + coalesce(descent_m,0)) / (length_km * 1000.0) * 100)::int) ELSE 0 END),
            max_grade_pct = coalesce(max_grade_pct, least(75, greatest(coalesce(avg_grade_pct,0), round(CASE WHEN length_km > 0.05 THEN coalesce(gain_m,0)/(length_km*500.0)*100 ELSE 0 END)::int))),
            terrain_note = CASE
                WHEN coalesce(terrain_note,'') <> '' THEN terrain_note
                ELSE (
                    CASE
                        WHEN coalesce(max_ele,0) >= 4000 THEN 'High-altitude alpine terrain (peaks at ' || max_ele || ' m) with ' || coalesce(gain_m,0) || ' m total climb.'
                        WHEN coalesce(max_ele,0) >= 2500 THEN 'High mountain terrain up to ' || max_ele || ' m with ' || coalesce(gain_m,0) || ' m climb.'
                        WHEN coalesce(gain_m,0) >= 600 THEN 'Steep hill/mountain trail climbing ' || gain_m || ' m (up to ' || coalesce(max_ele,0) || ' m).'
                        WHEN coalesce(gain_m,0) >= 200 THEN 'Rolling hill/forest terrain with ' || gain_m || ' m climb (max ' || coalesce(max_ele,0) || ' m).'
                        WHEN coalesce(max_ele,0) >= 500 THEN 'Upland/plateau trail around ' || max_ele || ' m elevation.'
                        ELSE 'Lowland forest/hill trail with ' || coalesce(gain_m,0) || ' m climb.'
                    END
                    || CASE WHEN coalesce(surface,'') <> '' THEN ' Surface/grade: ' || surface || '.' ELSE '' END
                )
            END,
            permit_likely = coalesce(permit_likely, false) OR (park_name IS NOT NULL)
        WHERE terrain_note IS NULL OR terrain_note = ''
           OR avg_grade_pct IS NULL OR max_grade_pct IS NULL OR descent_m IS NULL
           OR water_count IS NULL OR camp_count IS NULL OR viewpoint_count IS NULL
           OR permit_likely IS NULL;
    """)
    print(f"[Metrics] Updated {cur.rowcount} trails with terrain_note/grades/counts/permit_likely", flush=True)
    conn.commit()

    # 2. Fast per-country GiST KNN nearest_town (no extra WHERE inside LATERAL!)
    cur.execute("SELECT DISTINCT country FROM trails WHERE nearest_town IS NULL OR nearest_town = '' ORDER BY 1;")
    countries = [r[0] for r in cur.fetchall()]
    total_nt = 0
    for c in countries:
        cur.execute("DROP TABLE IF EXISTS enr_ctowns, enr_cneed;")
        # Seed from existing nearest_town points in this country (if any), else from places
        cur.execute("""
            CREATE UNLOGGED TABLE enr_ctowns AS
            SELECT DISTINCT ON (nearest_town) nearest_town AS name, st_centroid(st_envelope(geom)) AS pt
            FROM trails
            WHERE country = %s AND nearest_town IS NOT NULL AND nearest_town <> '';
        """, (c,))
        cur.execute("SELECT count(*) FROM enr_ctowns;")
        cnt = cur.fetchone()[0]
        if cnt < 10:
            cur.execute("DROP TABLE IF EXISTS enr_ctowns;")
            cur.execute("""
                CREATE UNLOGGED TABLE enr_ctowns AS
                SELECT name, geom AS pt FROM places
                WHERE country = %s AND name IS NOT NULL AND name <> '';
            """, (c,))
        cur.execute("CREATE INDEX ON enr_ctowns USING gist (pt); ANALYZE enr_ctowns;")
        cur.execute("SELECT count(*) FROM enr_ctowns;")
        seed_cnt = cur.fetchone()[0]
        if seed_cnt == 0:
            cur.execute("DROP TABLE IF EXISTS enr_ctowns;")
            continue
        cur.execute("""
            CREATE UNLOGGED TABLE enr_cneed AS
            SELECT id, st_centroid(st_envelope(geom)) AS pt
            FROM trails
            WHERE country = %s AND (nearest_town IS NULL OR nearest_town = '');
            CREATE INDEX ON enr_cneed USING gist (pt); ANALYZE enr_cneed;
        """, (c,))
        cur.execute("""
            WITH nn AS (
                SELECT n.id, t.name AS town,
                       round((st_distance(n.pt::geography, t.pt::geography)/1000.0)::numeric, 1)::real AS dkm
                FROM enr_cneed n
                CROSS JOIN LATERAL (
                    SELECT name, pt FROM enr_ctowns ORDER BY pt <-> n.pt LIMIT 1
                ) t
            )
            UPDATE trails tr
            SET nearest_town = nn.town, nearest_town_km = nn.dkm
            FROM nn
            WHERE tr.id = nn.id AND nn.dkm <= 60;
        """)
        u = cur.rowcount
        total_nt += u
        cur.execute("DROP TABLE IF EXISTS enr_ctowns, enr_cneed;")
        conn.commit()
        print(f"  [nearest_town] {c}: seed={seed_cnt}, updated={u}", flush=True)
    print(f"[nearest_town] Total updated: {total_nt}", flush=True)

    # 3. Link places in Thailand, Vietnam, Laos (and any unlinked) to public.parks + refresh parks.places_count
    cur.execute("""
        DROP TABLE IF EXISTS enr_pk_sub2;
        CREATE UNLOGGED TABLE enr_pk_sub2 AS
        SELECT name, kind, country, st_subdivide(st_makevalid(st_simplify(geom, 0.001)), 256) AS geom
        FROM parks;
        CREATE INDEX ON enr_pk_sub2 USING gist (geom);

        WITH hits AS (
            SELECT DISTINCT ON (p.id) p.id AS pid, pk.name AS pname
            FROM places p
            JOIN enr_pk_sub2 pk ON pk.country = p.country AND st_intersects(pk.geom, p.geom)
            WHERE p.park_name IS NULL
            ORDER BY p.id, (pk.kind = 'National Park') DESC
        )
        UPDATE places p SET park_name = h.pname FROM hits h WHERE p.id = h.pid;
    """)
    pl_linked = cur.rowcount
    cur.execute("""
        UPDATE parks SET places_count = 0;
        WITH pc AS (SELECT park_name, country, count(*)::int AS n FROM places WHERE park_name IS NOT NULL GROUP BY 1, 2)
        UPDATE parks pk SET places_count = pc.n FROM pc WHERE pk.name = pc.park_name AND pk.country = pc.country;
        DROP TABLE IF EXISTS enr_pk_sub2;
    """)
    conn.commit()
    print(f"[Places Parks] Linked +{pl_linked} places to parks & refreshed parks.places_count!", flush=True)

    # 4. Fill climate_monthly on all places where NULL using cached NASA POWER cells
    cur.execute("""
        SELECT id, round(st_y(geom)::numeric, 0)::int AS clat,
               round(st_x(geom)::numeric, 0)::int AS clon,
               coalesce(ele_m, 0) AS ele
        FROM places WHERE climate_monthly IS NULL
    """)
    prows = cur.fetchall()
    print(f"[Places Climate] {len(prows)} places need climate_monthly", flush=True)
    if prows:
        cells = sorted({(r[1], r[2]) for r in prows})
        cache = {}
        with ThreadPoolExecutor(12) as ex:
            for cell, rec in ex.map(fetch_cell, cells):
                if rec: cache[cell] = rec
        pup = []
        for pid, clat, clon, ele_m in prows:
            rec = cache.get((clat, clon))
            if not rec or "elev_m" not in rec: continue
            lapse = (float(ele_m) - rec["elev_m"]) / 1000.0 * -6.5
            clim = [[round(rec["tmin"][i] + lapse, 1), round(rec["tmax"][i] + lapse, 1), int(round(rec["rain"][i]))] for i in range(12)]
            bm, note = best_window(clim)
            pup.append((bm, note, json.dumps(clim), pid))
        for i in range(0, len(pup), 2000):
            cur.executemany("UPDATE places SET best_months=%s, best_time_note=%s, climate_monthly=%s::jsonb WHERE id=%s", pup[i:i+2000])
            conn.commit()
        print(f"[Places Climate] Updated {len(pup)} places!", flush=True)

    # 5. Final null checks
    cur.execute("""
        SELECT count(*) AS total,
               count(*) FILTER (WHERE climate_monthly IS NULL) AS clim_null,
               count(*) FILTER (WHERE terrain_note IS NULL OR terrain_note='') AS terr_null,
               count(*) FILTER (WHERE best_months IS NULL OR best_months='') AS bm_null,
               count(*) FILTER (WHERE nearest_town IS NOT NULL AND nearest_town<>'') AS with_town,
               count(*) FILTER (WHERE park_name IS NOT NULL) AS in_parks
        FROM trails;
    """)
    print("[TRAILS CHECK]", cur.fetchone(), flush=True)
    cur.execute("SELECT count(*), count(*) FILTER (WHERE climate_monthly IS NULL) FROM places;")
    print("[PLACES CHECK]", cur.fetchone(), flush=True)
    conn.close()

if __name__ == "__main__":
    main()
