#!/usr/bin/env python3
r"""
Wave 6B: Deep Nepal, Sri Lanka, Bhutan, Cambodia trail sweep
         (+ optional Thailand / Vietnam / Laos expansion if below 150k trails / 350k km).
"""
import os, sys, json, re, math, subprocess, io, csv, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import numpy as np, psycopg2
from PIL import Image

SCRATCH = "/home/piyushmishra/.gemini/antigravity-cli/brain/060abdca-14f5-42f4-a2dc-b18b0fe639ec/scratch"
HERE = os.path.dirname(os.path.abspath(__file__))
Z = 11; N = 2 ** Z
CACHE = os.path.join(HERE, "data", "dem")
os.makedirs(CACHE, exist_ok=True)
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

BAD_SURFACE = {"asphalt", "paved", "concrete", "cobblestone", "paving_stones", "interlock", "sett", "metal", "tartan"}
BAD_NAME_RE = re.compile(
    r"\b(sidewalk|platform|metro|station|railway|rail|airport|mall|market|bazaar|overpass|underpass|footbridge|subway|flyover|colony|residential|bypass|school|college|hospital|apartment|industrial|factory|highway|street|junction|bank|police|parking|driveway|bicycle|biking|cycle|cycling|mtb|jogging)\b",
    re.I,
)
TRAIL_NAME_RE = re.compile(
    r"\b(trail|trek|hike|hiking|peak|summit|pass|la\b|falls|waterfall|fort|ridge|valley|camp|lake|hill|point|view|viewpoint|forest|jungle|nature|cave|canyon|gorge|glacier|meadow|sanctuary|reserve|national\s+park|doi\b|khao\b|phou\b|fan\s*si\s*pan|sapa)\b",
    re.I,
)

def clean_name(props):
    nm = (props.get("name:en") or props.get("name") or "").strip()
    if not nm or not re.match(r"^[\x20-\x7e\u00c0-\u024f]+$", nm): return ""
    return re.sub(r"\s+", " ", nm)[:140]

def txy(lon, lat):
    return (lon + 180) / 360 * N, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * N

def fetch_tile(t):
    p = os.path.join(CACHE, f"{t[0]}_{t[1]}.png")
    if not os.path.exists(p):
        for _ in range(4):
            try:
                d = urllib.request.urlopen(f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{t[0]}/{t[1]}.png", timeout=30).read()
                with open(p, "wb") as f: f.write(d)
                break
            except Exception: pass
    return t

tiles = {}
def ele(lon, lat):
    x, y = txy(lon, lat); t = (int(x), int(y))
    if t not in tiles:
        try:
            a = np.asarray(Image.open(os.path.join(CACHE, f"{t[0]}_{t[1]}.png")).convert("RGB"), dtype=np.float32)
            tiles[t] = a[:, :, 0] * 256 + a[:, :, 1] + a[:, :, 2] / 256 - 32768
        except Exception: tiles[t] = None
        if len(tiles) > 1000: tiles.pop(next(iter(tiles)))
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

def copy_rows(cur, table, rows):
    buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n"); w.writerows(rows); buf.seek(0)
    cur.copy_expert(f"COPY {table} FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)

def process_country(conn, country, pbf, allow_hw, min_gain, min_ele_hill, include_urban_check=False, is_new_country=False):
    print(f"\n=== Processing {country} ({os.path.basename(pbf)}) ===", flush=True)
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")
    cur.execute("DROP TABLE IF EXISTS wr_ways, wr_parks_sub, wr_keep, wr_cl, wr_cand, wr_pts, wr_dup, wr_dedup;")
    cur.execute("""
        CREATE UNLOGGED TABLE wr_ways (
            oid bigint, highway text, name text, sac text, surface text,
            trail_named boolean, geom geometry(LineString, 4326)
        );
    """)
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "-a", "id", pbf], stdout=subprocess.PIPE, text=True)
    batch = []; kept = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        f = json.loads(line); g = f.get("geometry")
        if not g or g.get("type") != "LineString" or len(g.get("coordinates", [])) < 2: continue
        p = f.get("properties", {})
        hw = (p.get("highway") or "").lower()
        if hw not in allow_hw: continue
        surf = (p.get("surface") or "").lower()
        if surf in BAD_SURFACE and hw not in ("steps", "via_ferrata"): continue
        if hw == "footway" and p.get("footway") in ("sidewalk", "crossing", "traffic_island"): continue
        if hw in ("unclassified", "service"):
            if (p.get("service") or "").lower() in ("driveway", "parking_aisle", "alley", "drive-through"): continue
            if not (surf in ("unpaved","dirt","earth","gravel","ground","rock","mud","sand","grass","compacted","fine_gravel","stone","pebblestone") or p.get("sac_scale") or TRAIL_NAME_RE.search(clean_name(p))):
                continue
        if hw == "track" and (p.get("tracktype") or "").lower() == "grade1" and not (p.get("sac_scale") or TRAIL_NAME_RE.search(clean_name(p))):
            continue
        acc = (p.get("access") or "").lower(); foot = (p.get("foot") or "").lower()
        if acc in ("private", "no") and foot not in ("yes", "permissive", "designated", "permit"): continue
        if foot == "no" or (p.get("bicycle") or "").lower() == "designated" or p.get("indoor") or p.get("tunnel"): continue
        nm = clean_name(p)
        if nm and BAD_NAME_RE.search(nm): continue
        tnamed = bool(nm and TRAIL_NAME_RE.search(nm))
        sac = (p.get("sac_scale") or "").lower()
        oid = abs(int(p.get("@id", 0) or 0))
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in g["coordinates"]) + ")"
        batch.append((oid, hw, nm, sac, surf, "t" if tnamed else "f", wkt)); kept += 1
        if len(batch) >= 15000:
            copy_rows(cur, "wr_ways", batch); batch.clear()
    proc.wait()
    if batch: copy_rows(cur, "wr_ways", batch)
    cur.execute("CREATE INDEX ON wr_ways USING gist (geom);")
    conn.commit()
    print(f"  loaded {kept} unpaved ways", flush=True)

    cur.execute("""
        CREATE UNLOGGED TABLE wr_parks_sub AS
        SELECT name, st_subdivide(st_makevalid(st_simplify(geom, 0.0008)), 256) AS geom
        FROM parks WHERE country = %s;
        CREATE INDEX ON wr_parks_sub USING gist (geom);
    """, (country,))
    cur.execute("""
        CREATE UNLOGGED TABLE wr_keep AS
        SELECT w.*, EXISTS (SELECT 1 FROM wr_parks_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5))) AS in_park
        FROM wr_ways w;
        CREATE INDEX ON wr_keep USING gist (geom);

        CREATE UNLOGGED TABLE wr_cl AS
        SELECT st_clusterdbscan(geom, 0.00025, 1) OVER () AS cid, * FROM wr_keep;

        CREATE UNLOGGED TABLE wr_cand AS
        WITH g AS (
            SELECT cid, st_multi(st_linemerge(st_union(geom))) AS geom,
                   coalesce(
                     (array_agg(name ORDER BY length(name) DESC) FILTER (WHERE trail_named AND name <> ''))[1],
                     (array_agg(name ORDER BY length(name) DESC) FILTER (WHERE name <> ''))[1], ''
                   ) AS name,
                   bool_or(trail_named) AS trail_named,
                   bool_or(sac <> '') AS has_sac,
                   bool_or(in_park) AS in_park,
                   (array_agg(highway ORDER BY (highway='via_ferrata') DESC, (highway='path') DESC, (highway='track') DESC))[1] AS top_hw
            FROM wr_cl GROUP BY cid
        ),
        m AS (SELECT g.*, (st_length(g.geom::geography)/1000.0)::real AS km FROM g)
        SELECT row_number() OVER () AS qid,
               CASE WHEN trail_named OR has_sac OR top_hw='via_ferrata' THEN 'trail'::text
                    WHEN top_hw IN ('track','unclassified','service') THEN 'forest track'::text
                    ELSE 'osm footpath'::text END AS kind,
               name, geom, km, in_park, (trail_named OR has_sac) AS explicit_trail, top_hw
        FROM m WHERE km >= 0.35 AND km <= 45;
        CREATE INDEX ON wr_cand USING gist (geom);
    """)
    conn.commit()

    if not is_new_country:
        cur.execute("""
            CREATE UNLOGGED TABLE wr_pts AS
            SELECT c.qid, n, st_lineinterpolatepoint(st_geometryn(c.geom, 1), least(1.0, greatest(0.0, n / 8.0))) AS pt
            FROM wr_cand c, generate_series(0, 8) n;
            CREATE INDEX ON wr_pts USING gist (pt);

            CREATE UNLOGGED TABLE wr_dup AS
            SELECT p.qid FROM wr_pts p
            WHERE EXISTS (SELECT 1 FROM trails t WHERE t.country = %s AND st_dwithin(t.geom, p.pt, 0.00038))
            GROUP BY p.qid HAVING count(*) >= 5;

            CREATE UNLOGGED TABLE wr_dedup AS
            SELECT c.*, st_asgeojson(c.geom)::text AS gj FROM wr_cand c WHERE c.qid NOT IN (SELECT qid FROM wr_dup);
        """, (country,))
    else:
        cur.execute("CREATE UNLOGGED TABLE wr_dedup AS SELECT c.*, st_asgeojson(c.geom)::text AS gj FROM wr_cand c;")
    conn.commit()
    cur.execute("SELECT count(*), round(coalesce(sum(km),0)::numeric,0) FROM wr_dedup")
    print("  dedup candidates:", cur.fetchone(), flush=True)

    cur.execute("SELECT qid, kind, name, km, in_park, explicit_trail, top_hw, gj FROM wr_dedup")
    rows = cur.fetchall()
    needed = set(); parsed = []
    for qid, kind, name, km_val, in_park, exp_tr, top_hw, gj in rows:
        g = json.loads(gj)
        parts = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
        pts = [resample(p, max(0.10, km_val / 50.0)) for p in parts if len(p) >= 2]
        if not pts: continue
        for p in pts:
            for c in p[::max(1, len(p) // 10)]:
                x, y = txy(c[0], c[1]); needed.add((int(x), int(y)))
        parsed.append((qid, kind, name, km_val, in_park, exp_tr, top_hw, parts, pts))

    missing = [t for t in needed if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
    print(f"  DEM tiles needed={len(needed)}, fetching missing={len(missing)}...", flush=True)
    if missing:
        with ThreadPoolExecutor(16) as ex: list(ex.map(fetch_tile, missing))

    accepted = []; dropped = 0
    for qid, kind, name, km_val, in_park, exp_tr, top_hw, parts, pts in parsed:
        prof = []; cum = 0.0; prev_p = None; eles = []
        for p in pts:
            for c in p:
                if prev_p is not None: cum += km_dist(prev_p, c)
                e = ele(c[0], c[1])
                if e is not None:
                    eles.append(e)
                    prof.append([round(cum, 2), int(round(e))])
                prev_p = c
        if len(eles) >= 2:
            gain = 0.0; desc = 0.0; last = eles[0]
            for e in eles[1:]:
                d = e - last
                if abs(d) >= 6:
                    if d > 0: gain += d
                    else: desc += -d
                    last = e
            min_e = int(round(min(eles))); max_e = int(round(max(eles)))
            gain_i = int(round(gain)); desc_i = int(round(desc))
        else:
            min_e = max_e = gain_i = desc_i = 0

        if len(prof) > 70:
            step = len(prof) / 70.0
            prof = [prof[int(i * step)] for i in range(69)] + [prof[-1]]

        ok = exp_tr or in_park or (gain_i >= min_gain and km_val >= 0.4) or (max_e >= min_ele_hill and gain_i >= 20)
        if not ok:
            dropped += 1; continue

        p0 = parts[0][0]; p1 = parts[-1][-1]
        rtype = "Loop" if km_dist(p0, p1) < max(0.3, km_val * 0.12) else "Point to point"
        cls = "Trek" if km_val >= 6 else "Hike" if km_val >= 2 else "Small hike"
        est_h = round(max(0.25, km_val / 4.0 + gain_i / 600.0), 1)
        if km_val < 5 and gain_i < 300 and max_e < 3500: diff_lbl = "Easy"
        elif km_val < 12 and gain_i < 750 and max_e < 4000: diff_lbl = "Moderate"
        elif km_val < 22 and gain_i < 1300 and max_e < 4800: diff_lbl = "Hard"
        else: diff_lbl = "Very hard"

        if not name:
            name = f"Forest track near {country}" if kind == "forest track" else f"Path near {country}"
        descr = (
            "Unpaved hill/mountain track mapped by OpenStreetMap contributors. (Wave 6)"
            if kind == "forest track"
            else "Mountain/hill trail mapped by OpenStreetMap contributors. (Wave 6)"
        )
        wkt = "SRID=4326;MULTILINESTRING(" + ",".join(
            "(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in p) + ")" for p in parts if len(p) >= 2
        ) + ")"
        accepted.append((
            name, descr, kind, cls, round(float(km_val), 2), country, country, country, wkt,
            gain_i, desc_i, min_e, max_e, json.dumps(prof), diff_lbl, est_h, rtype
        ))

    km_tot = round(sum(a[4] for a in accepted))
    print(f"  ACCEPTED {country}: +{len(accepted)} trails (+{km_tot} km), dropped_flat={dropped}", flush=True)
    for i in range(0, len(accepted), 2000):
        cur.executemany("""
            INSERT INTO trails (
                name, description, kind, class, length_km, country, collection, region, geom,
                gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
        """, accepted[i:i+2000])
    conn.commit()
    for t in ("wr_ways", "wr_parks_sub", "wr_keep", "wr_cl", "wr_cand", "wr_pts", "wr_dup", "wr_dedup"):
        cur.execute(f"DROP TABLE IF EXISTS {t};")
    conn.commit()
    return len(accepted), km_tot

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "existing"
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    if mode == "existing":
        process_country(conn, "Nepal", f"{SCRATCH}/np-deep.osm.pbf", {"track","steps","bridleway","via_ferrata","unclassified","service"}, 35, 800)
        process_country(conn, "Sri Lanka", f"{SCRATCH}/sl-deep.osm.pbf", {"steps","bridleway","via_ferrata","unclassified","service"}, 30, 500)
        process_country(conn, "Bhutan", f"{SCRATCH}/bt-deep.osm.pbf", {"track","steps","bridleway","via_ferrata","unclassified","service"}, 35, 900)
        process_country(conn, "Cambodia", f"{SCRATCH}/kh-deep.osm.pbf", {"steps","bridleway","via_ferrata","unclassified","service"}, 25, 300)
    else:
        # Process downloaded SE Asia country passed as args: country pbf
        c = sys.argv[1]; pbf = sys.argv[2]
        process_country(conn, c, pbf, {"path","footway","track","steps","bridleway","via_ferrata"}, 35, 450, is_new_country=True)

    cur = conn.cursor()
    cur.execute("SELECT count(*), round(sum(length_km)::numeric,0) FROM trails;")
    print("\n=== LIVE TOTAL ===", cur.fetchone(), flush=True)
    cur.execute("SELECT country, count(*), round(sum(length_km)::numeric,0) FROM trails GROUP BY 1 ORDER BY 2 DESC;")
    for r in cur.fetchall(): print(" ", r, flush=True)
    conn.close()

if __name__ == "__main__":
    main()
