#!/usr/bin/env python3
"""
Pakistan deep pass (task 2A) — strictly APPENDS newly recovered non-duplicate
real trails to public.trails without modifying or deleting any existing rows.

Uses only af_pk_* unlogged temp tables and drops all of them when done.
Reads existing extracts in db/data/pakistan/:
  - pakistan-rels.osm.pbf   (route=hiking|foot|mountaineering|horse|via_ferrata >= 0.25 km)
  - pakistan-paths.osm.pbf  (deeper named & unnamed unpaved paths/tracks >= 0.25 km / 0.45 km)
  - pakistan-urban.osm.pbf  (urban exclusion mask)
  - pakistan-places.osm.pbf (settlements for nearest_town & fallback naming)
Deduplicates strictly against ALL existing country IN ('Pakistan', 'India') trails
(>= 5 of 9 interpolated points within 0.00038 deg).
"""
import csv
import io
import json
import math
import os
import re
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import psycopg2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data", "pakistan")
CACHE = os.path.join(HERE, "data", "dem")
os.makedirs(CACHE, exist_ok=True)
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

Z = 11
N = 2 ** Z
COUNTRY = "Pakistan"
DEDUP_COUNTRIES = ("Pakistan", "India")
DEDUP_SQL = "'Pakistan', 'India'"
TOWN_MAX_KM = 60

LATIN_OK_RE = re.compile(r"^[\x20-\x7e\u00c0-\u024f]+$")
NAME_KEYS = (
    "name:en", "int_name", "name:en-US", "alt_name:en", "name",
    "name:fr", "name:de", "name:pt",
)

BAD_SURFACE = {
    "asphalt", "paved", "concrete", "cobblestone", "paving_stones",
    "interlock", "sett", "metal", "tartan",
}
BAD_NAME_RE = re.compile(
    r"\b(sidewalk|platform|metro|station|railway|rail|airport|mall|market|bazaar|"
    r"overpass|underpass|footbridge|subway|flyover|colony|residential|bypass|"
    r"school|college|hospital|apartment|industrial|factory|highway|street|junction|"
    r"bank|police|parking|driveway|bicycle|biking|cycle|cycling|mtb|jogging|"
    r"ulitsa|prospekt|avenue|road|gali\s+no|lane\s+no|sector\s+[a-z0-9])\b",
    re.I,
)
TRAIL_KW_RE = re.compile(
    r"\b(trail|trek|hike|hiking|peak|summit|pass|ridge|valley|canyon|gorge|glacier|"
    r"meadow|camp|lake|waterfall|falls|cave|hill|sanctuary|reserve|national\s+park|"
    r"monastery|fort|ruins|karakoram|baltoro|gondogoro|concordia|k2|nanga\s+parbat|"
    r"fairy\s+meadows|rakaposhi|hunza|passu|skardu|deosai|margalla|naran|kaghan|"
    r"swat|chitral|tirich|shimshal|snow\s+lake|biafo|hispar|gali|top|galli|sar|dara|"
    r"base\s+camp|viewpoint|track|path|bridle)\b",
    re.I,
)

TEMP_TABLES = (
    "af_pk_rel_tmp", "af_pk_urban", "af_pk_ways", "af_pk_sub", "af_pk_keep",
    "af_pk_cl", "af_pk_cand", "af_pk_pts", "af_pk_dup", "af_pk_dedup",
    "af_pk_towns", "af_pk_fc",
)


def clean_name(props, cap=140):
    for key in NAME_KEYS:
        val = (props.get(key) or "").strip()
        if not val:
            continue
        val = val.replace("№", "#").replace("–", "-").replace("—", "-").replace("’", "'").replace("‘", "'")
        if LATIN_OK_RE.match(val):
            val = re.sub(r"\s+", " ", val).strip()
            if val:
                return val[:cap]
    return ""


def opl_unescape(s):
    return re.sub(r"%([0-9a-fA-F]+)%", lambda m: chr(int(m.group(1), 16)), s)


def txy(lon, lat):
    lat = max(-85.0, min(85.0, lat))
    return (lon + 180) / 360 * N, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * N


def fetch_tile(t):
    p = os.path.join(CACHE, f"{t[0]}_{t[1]}.png")
    if os.path.exists(p) and os.path.getsize(p) > 200:
        return t
    url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{t[0]}/{t[1]}.png"
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "BroKnowsATrail/1.0"})
            d = urllib.request.urlopen(req, timeout=25).read()
            tmp = p + ".tmp"
            with open(tmp, "wb") as f:
                f.write(d)
            os.replace(tmp, p)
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
        if len(tiles) > 1600:
            tiles.pop(next(iter(tiles)))
    a = tiles[t]
    if a is None:
        return None
    return float(a[min(255, max(0, int((y - t[1]) * 256))), min(255, max(0, int((x - t[0]) * 256)))])


def km_dist(a, b):
    return math.hypot((a[0] - b[0]) * 111.32 * math.cos(math.radians(a[1])), (a[1] - b[1]) * 110.57)


def resample(part, step):
    out = [part[0]]
    for a, b in zip(part, part[1:]):
        d = km_dist(a, b)
        if d == 0:
            continue
        n = max(1, int(d / step))
        for k in range(1, n + 1):
            out.append((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n))
    return out


def compute_dem_profile(parts, km_val):
    pts = [resample(p, max(0.12, km_val / 50.0)) for p in parts if len(p) >= 2]
    prof = []
    cum = 0.0
    prev_p = None
    eles = []
    for p in pts:
        for c in p:
            if prev_p is not None:
                cum += km_dist(prev_p, c)
            e = ele(c[0], c[1])
            if e is not None and -500 < e < 9000:
                eles.append(e)
                prof.append([round(cum, 2), int(round(e))])
            prev_p = c
    if len(eles) >= 2:
        gain = desc = 0.0
        last = eles[0]
        for e in eles[1:]:
            d = e - last
            if abs(d) >= 6:
                if d > 0:
                    gain += d
                else:
                    desc += -d
                last = e
        min_e = int(round(min(eles)))
        max_e = int(round(max(eles)))
        gain_i = int(round(gain))
        desc_i = int(round(desc))
    else:
        min_e = max_e = gain_i = desc_i = 0
    if len(prof) > 70:
        step = len(prof) / 70.0
        prof = [prof[int(i * step)] for i in range(69)] + [prof[-1]]
    return gain_i, desc_i, min_e, max_e, prof


def classify_trail(km_val, gain_i, max_e, parts):
    p0, p1 = parts[0][0], parts[-1][-1]
    rtype = "Loop" if km_dist(p0, p1) < max(0.35, km_val * 0.12) else "Point to point"
    cls = "Trek" if km_val >= 6 else "Hike" if km_val >= 2 else "Small hike"
    est_h = round(max(0.25, km_val / 4.0 + gain_i / 600.0), 1)
    if km_val < 5 and gain_i < 300 and max_e < 3500:
        diff_lbl = "Easy"
    elif km_val < 12 and gain_i < 750 and max_e < 4000:
        diff_lbl = "Moderate"
    elif km_val < 22 and gain_i < 1300 and max_e < 4800:
        diff_lbl = "Hard"
    else:
        diff_lbl = "Very hard"
    return rtype, cls, est_h, diff_lbl


def copy_rows(cur, table, rows):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    w.writerows(rows)
    buf.seek(0)
    cur.copy_expert(f"COPY {table} FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)


def drop_temp_tables(conn):
    cur = conn.cursor()
    for t in TEMP_TABLES:
        cur.execute(f"DROP TABLE IF EXISTS {t};")
    conn.commit()


def load_towns(cur):
    cur.execute("DROP TABLE IF EXISTS af_pk_towns;")
    cur.execute("CREATE UNLOGGED TABLE af_pk_towns (name text, kind text, geom geometry(Point,4326));")
    pbf = os.path.join(DATA_DIR, "pakistan-places.osm.pbf")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", pbf], stdout=subprocess.PIPE, text=True)
    rows = []
    seen = set()
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line:
            continue
        try:
            f = json.loads(line)
        except Exception:
            continue
        g = f.get("geometry")
        if not g or g.get("type") != "Point":
            continue
        p = f.get("properties", {})
        place_tag = (p.get("place") or "").lower()
        if place_tag not in ("city", "town", "village", "hamlet"):
            continue
        nm = clean_name(p, 120)
        if not nm:
            continue
        lon, lat = g["coordinates"][:2]
        tk = (nm.lower(), round(lat, 2), round(lon, 2))
        if tk in seen:
            continue
        seen.add(tk)
        rows.append((nm, place_tag, f"SRID=4326;POINT({lon:.6f} {lat:.6f})"))
    proc.wait()
    if rows:
        for i in range(0, len(rows), 2000):
            cur.executemany("INSERT INTO af_pk_towns VALUES (%s, %s, st_geomfromewkt(%s))", rows[i:i + 2000])
    cur.execute("CREATE INDEX ON af_pk_towns USING gist (geom);")
    print(f"[PK Towns] loaded {len(rows)} settlements into af_pk_towns", flush=True)


def append_relations(conn):
    cur = conn.cursor()
    pbf = os.path.join(DATA_DIR, "pakistan-rels.osm.pbf")
    wg = {}
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "-a", "id,type", pbf], stdout=subprocess.PIPE, text=True)
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line:
            continue
        try:
            f = json.loads(line)
        except Exception:
            continue
        p = f.get("properties", {})
        g = f.get("geometry", {})
        if p.get("@type") == "way" and g.get("type") == "LineString" and len(g.get("coordinates", [])) >= 2:
            wg[int(p["@id"])] = g["coordinates"]
    proc.wait()

    res = subprocess.run(["osmium", "cat", "-t", "relation", "-f", "opl", pbf], capture_output=True, text=True)
    parsed = []
    needed = set()
    for line in res.stdout.splitlines():
        parts_s = line.split(" ")
        tags = {}
        wids = []
        for s in parts_s:
            if s.startswith("T"):
                for kv in s[1:].split(","):
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        tags[k] = opl_unescape(v)
            elif s.startswith("M"):
                for mem in s[1:].split(","):
                    if mem.startswith("w"):
                        try:
                            wids.append(int(mem[1:].split("@")[0]))
                        except ValueError:
                            pass
        rt = (tags.get("route") or "").lower()
        if rt not in ("hiking", "foot", "mountaineering", "horse", "via_ferrata"):
            continue
        nm = clean_name(tags) or f"{COUNTRY} {rt} route"
        if BAD_NAME_RE.search(nm):
            continue
        lines = [wg[w] for w in wids if w in wg]
        if not lines:
            continue
        km_v = sum(sum(km_dist(a, b) for a, b in zip(l, l[1:])) for l in lines)
        if km_v < 0.25 or km_v > 300:
            continue
        for l in lines:
            for c in l[::max(1, len(l) // 10)]:
                x, y = txy(c[0], c[1])
                needed.add((int(x), int(y)))
        parsed.append((nm, rt, km_v, lines))

    missing = [t for t in needed if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
    print(f"[PK Relations] {len(parsed)} candidate routes (>=0.25km), DEM missing={len(missing)}", flush=True)
    if missing:
        with ThreadPoolExecutor(24) as ex:
            list(ex.map(fetch_tile, missing))

    ins = []
    for nm, rt, km_v, lines in parsed:
        gain_i, desc_i, min_e, max_e, prof = compute_dem_profile(lines, km_v)
        rtype, cls, est_h, diff_lbl = classify_trail(km_v, gain_i, max_e, lines)
        wkt = "SRID=4326;MULTILINESTRING(" + ",".join("(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in l) + ")" for l in lines) + ")"
        descr = f"Official OpenStreetMap {rt} route in {COUNTRY}."
        ins.append((nm, descr, "osm hiking route", cls, round(float(km_v), 2), COUNTRY, COUNTRY, COUNTRY,
                    wkt, gain_i, desc_i, min_e, max_e, json.dumps(prof), diff_lbl, est_h, rtype))

    new_ids = []
    if ins:
        cur.execute("DROP TABLE IF EXISTS af_pk_rel_tmp;")
        cur.execute("""
            CREATE UNLOGGED TABLE af_pk_rel_tmp (
                name text, descr text, kind text, cls text, km real,
                country text, collection text, region text, geom geometry(MultiLineString,4326),
                gain_m int, descent_m int, min_ele int, max_ele int, profile jsonb,
                difficulty text, est_hours real, route_type text
            );
        """)
        cur.executemany("""
            INSERT INTO af_pk_rel_tmp VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
        """, ins)
        cur.execute(f"""
            WITH dedup AS (
                SELECT r.*
                FROM af_pk_rel_tmp r
                WHERE NOT EXISTS (
                    SELECT 1 FROM (
                        SELECT st_lineinterpolatepoint(st_geometryn(r.geom, 1), least(1.0, greatest(0.0, n / 8.0))) AS pt
                        FROM generate_series(0, 8) n
                    ) pts
                    WHERE EXISTS (
                        SELECT 1 FROM public.trails t
                        WHERE t.country IN ({DEDUP_SQL}) AND st_dwithin(t.geom, pts.pt, 0.00038)
                    )
                    HAVING count(*) >= 5
                )
            )
            INSERT INTO public.trails (
                name, description, kind, class, length_km, country, collection, region, geom,
                gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type,
                park_name
            )
            SELECT d.name, d.descr, d.kind, d.cls, d.km, d.country, d.collection, d.region, d.geom,
                   d.gain_m, d.descent_m, d.min_ele, d.max_ele, d.profile, d.difficulty, d.est_hours, d.route_type,
                   (SELECT pk.name FROM public.parks pk
                    WHERE pk.country = 'Pakistan'
                      AND st_intersects(pk.geom, st_lineinterpolatepoint(st_geometryn(d.geom, 1), 0.5))
                    LIMIT 1)
            FROM dedup d
            RETURNING id;
        """)
        new_ids = [r[0] for r in cur.fetchall()]
        cur.execute("DROP TABLE IF EXISTS af_pk_rel_tmp;")
    conn.commit()
    print(f"[PK Relations] appended {len(new_ids)} new non-duplicate routes", flush=True)
    return new_ids


def append_deep_paths(conn):
    cur = conn.cursor()
    cur.execute("SET work_mem = '1GB';")
    for t in ("af_pk_urban", "af_pk_ways", "af_pk_sub", "af_pk_keep", "af_pk_cl", "af_pk_cand", "af_pk_pts", "af_pk_dup", "af_pk_dedup"):
        cur.execute(f"DROP TABLE IF EXISTS {t};")

    # Urban mask
    cur.execute("CREATE UNLOGGED TABLE af_pk_urban (geom geometry(Geometry,4326));")
    upbf = os.path.join(DATA_DIR, "pakistan-urban.osm.pbf")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "--geometry-types=polygon", upbf], stdout=subprocess.PIPE, text=True)
    ubatch = []
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line:
            continue
        try:
            f = json.loads(line)
        except Exception:
            continue
        g = f.get("geometry")
        if g and g.get("type") in ("Polygon", "MultiPolygon"):
            ubatch.append((json.dumps(g),))
            if len(ubatch) >= 2000:
                cur.executemany("INSERT INTO af_pk_urban VALUES (st_makevalid(st_setsrid(st_geomfromgeojson(%s),4326)))", ubatch)
                ubatch.clear()
    proc.wait()
    if ubatch:
        cur.executemany("INSERT INTO af_pk_urban VALUES (st_makevalid(st_setsrid(st_geomfromgeojson(%s),4326)))", ubatch)
    cur.execute("CREATE INDEX ON af_pk_urban USING gist (geom);")
    conn.commit()

    # Load ways
    cur.execute("""
        CREATE UNLOGGED TABLE af_pk_ways (
            oid bigint, highway text, name text, sac text, surface text,
            trail_named boolean, has_any_name boolean, is_grade1 boolean,
            geom geometry(LineString, 4326)
        );
    """)
    ppbf = os.path.join(DATA_DIR, "pakistan-paths.osm.pbf")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "-a", "id", ppbf], stdout=subprocess.PIPE, text=True)
    batch = []
    kept = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line:
            continue
        try:
            f = json.loads(line)
        except Exception:
            continue
        g = f.get("geometry")
        if not g or g.get("type") != "LineString" or len(g.get("coordinates", [])) < 2:
            continue
        p = f.get("properties", {})
        hw = (p.get("highway") or "").lower()
        if hw not in ("path", "footway", "bridleway", "steps", "via_ferrata", "track"):
            continue
        surf = (p.get("surface") or "").lower()
        if surf in BAD_SURFACE and hw not in ("steps", "via_ferrata"):
            continue
        if hw == "footway" and (p.get("footway") or "").lower() in ("sidewalk", "crossing", "traffic_island"):
            continue
        nm = clean_name(p)
        if nm and BAD_NAME_RE.search(nm):
            continue
        tt = (p.get("tracktype") or "").lower()
        is_g1 = (hw == "track" and tt == "grade1")
        has_sig = bool(
            (nm and TRAIL_KW_RE.search(nm))
            or p.get("sac_scale")
            or (p.get("trail_visibility") or "").lower() in ("good", "intermediate", "bad", "horrible", "no")
        )
        if is_g1 and not has_sig:
            continue
        acc = (p.get("access") or "").lower()
        foot = (p.get("foot") or "").lower()
        if acc in ("private", "no") and foot not in ("yes", "permissive", "designated", "permit"):
            continue
        if foot == "no" or (p.get("bicycle") or "").lower() == "designated" or p.get("indoor") or p.get("tunnel"):
            continue
        has_any_name = bool(nm)
        sac = (p.get("sac_scale") or "").lower()
        oid = abs(int(p.get("@id", 0) or 0))
        coords = g["coordinates"]
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in coords) + ")"
        batch.append((oid, hw, nm, sac, surf, "t" if has_sig else "f", "t" if has_any_name else "f", "t" if is_g1 else "f", wkt))
        kept += 1
        if len(batch) >= 15000:
            copy_rows(cur, "af_pk_ways", batch)
            batch.clear()
    proc.wait()
    if batch:
        copy_rows(cur, "af_pk_ways", batch)
    cur.execute("CREATE INDEX ON af_pk_ways USING gist (geom);")
    conn.commit()
    print(f"[PK Paths] loaded {kept} filtered unpaved ways", flush=True)

    cur.execute(f"""
        CREATE UNLOGGED TABLE af_pk_sub AS
        SELECT name, st_subdivide(st_makevalid(st_simplify(geom, 0.0008)), 256) AS geom
        FROM public.parks WHERE country = %s;
        CREATE INDEX ON af_pk_sub USING gist (geom);

        CREATE UNLOGGED TABLE af_pk_keep AS
        SELECT w.*,
               (SELECT pk.name FROM af_pk_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5)) LIMIT 1) AS pname
        FROM af_pk_ways w
        WHERE w.trail_named
           OR w.sac <> ''
           OR w.highway = 'via_ferrata'
           OR EXISTS (SELECT 1 FROM af_pk_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5)))
           OR NOT EXISTS (SELECT 1 FROM af_pk_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)));
        CREATE INDEX ON af_pk_keep USING gist (geom);

        CREATE UNLOGGED TABLE af_pk_cl AS
        SELECT st_clusterdbscan(geom, 0.00025, 1) OVER () AS cid, * FROM af_pk_keep;

        CREATE UNLOGGED TABLE af_pk_cand AS
        WITH g AS (
            SELECT cid, st_multi(st_linemerge(st_union(geom))) AS geom,
                   coalesce(
                     (array_agg(name ORDER BY length(name) DESC) FILTER (WHERE trail_named AND name <> ''))[1],
                     (array_agg(name ORDER BY length(name) DESC) FILTER (WHERE name <> ''))[1], ''
                   ) AS name,
                   bool_or(trail_named) AS trail_named,
                   bool_or(has_any_name) AS has_any_name,
                   bool_or(sac <> '') AS has_sac,
                   bool_and(is_grade1) AS all_grade1,
                   (array_agg(pname) FILTER (WHERE pname IS NOT NULL))[1] AS pname,
                   (array_agg(highway ORDER BY (highway='via_ferrata') DESC, (highway='path') DESC, (highway='bridleway') DESC, (highway='steps') DESC, (highway='footway') DESC, (highway='track') DESC))[1] AS top_hw,
                   (array_agg(surface) FILTER (WHERE surface <> ''))[1] AS surf
            FROM af_pk_cl GROUP BY cid
        ),
        m AS (SELECT g.*, (st_length(g.geom::geography)/1000.0)::real AS km FROM g)
        SELECT row_number() OVER () AS qid,
               CASE WHEN trail_named OR has_sac OR top_hw='via_ferrata' THEN 'trail'::text
                    WHEN top_hw='track' THEN 'forest track'::text
                    ELSE 'osm footpath'::text END AS kind,
               name, geom, km, (pname IS NOT NULL) AS in_park, pname,
               (trail_named OR has_sac OR top_hw='via_ferrata') AS explicit_trail,
               has_any_name, all_grade1, top_hw, surf
        FROM m WHERE km >= 0.25 AND km <= 65;
        CREATE INDEX ON af_pk_cand USING gist (geom);

        CREATE UNLOGGED TABLE af_pk_pts AS
        SELECT c.qid, n, st_lineinterpolatepoint(st_geometryn(c.geom, 1), least(1.0, greatest(0.0, n / 8.0))) AS pt
        FROM af_pk_cand c, generate_series(0, 8) n;
        CREATE INDEX ON af_pk_pts USING gist (pt);

        CREATE UNLOGGED TABLE af_pk_dup AS
        SELECT p.qid FROM af_pk_pts p
        WHERE EXISTS (SELECT 1 FROM public.trails t WHERE t.country IN ({DEDUP_SQL}) AND st_dwithin(t.geom, p.pt, 0.00038))
        GROUP BY p.qid HAVING count(*) >= 5;

        CREATE UNLOGGED TABLE af_pk_dedup AS
        SELECT c.*, st_asgeojson(c.geom)::text AS gj FROM af_pk_cand c WHERE c.qid NOT IN (SELECT qid FROM af_pk_dup);
    """, (COUNTRY,))
    conn.commit()

    cur.execute("SELECT qid, kind, name, km, in_park, pname, explicit_trail, has_any_name, all_grade1, top_hw, surf, gj FROM af_pk_dedup;")
    rows = cur.fetchall()
    print(f"[PK Paths] deduped candidates to evaluate with DEM: {len(rows)}", flush=True)

    needed = set()
    parsed = []
    for qid, kind, name, km_v, in_park, pname, exp_tr, has_nm, all_g1, top_hw, surf, gj in rows:
        g = json.loads(gj)
        parts = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
        parts = [p for p in parts if len(p) >= 2]
        if not parts:
            continue
        for p in parts:
            for c in p[::max(1, len(p) // 8)]:
                x, y = txy(c[0], c[1])
                needed.add((int(x), int(y)))
        parsed.append((qid, kind, name, km_v, in_park, pname, exp_tr, has_nm, all_g1, top_hw, surf, parts))

    missing = [t for t in needed if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
    print(f"[PK DEM] tiles needed={len(needed)}, fetching missing={len(missing)}", flush=True)
    if missing:
        with ThreadPoolExecutor(24) as ex:
            list(ex.map(fetch_tile, missing))

    cur.execute("SELECT name, st_x(geom), st_y(geom) FROM public.places WHERE country=%s AND name IS NOT NULL;", (COUNTRY,))
    pl_list = cur.fetchall()
    cur.execute("SELECT name, st_x(geom), st_y(geom) FROM af_pk_towns WHERE name IS NOT NULL;")
    tw_list = cur.fetchall()

    grid = {}
    for nm, lon, lat in pl_list:
        grid.setdefault((int(lon * 2), int(lat * 2)), []).append((nm, lon, lat, 0))
    for nm, lon, lat in tw_list:
        grid.setdefault((int(lon * 2), int(lat * 2)), []).append((nm, lon, lat, 1))

    def nearest_label(lon, lat):
        gx, gy = int(lon * 2), int(lat * 2)
        best = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for nm, x, y, pri in grid.get((gx + dx, gy + dy), ()):
                    d = km_dist((lon, lat), (x, y))
                    if d <= 35:
                        score = d + pri * 8.0
                        if best is None or score < best[0]:
                            best = (score, nm)
        return best[1] if best else None

    accepted = []
    dropped = 0
    for qid, kind, name, km_v, in_park, pname, exp_tr, has_nm, all_g1, top_hw, surf, parts in parsed:
        gain_i, desc_i, min_e, max_e, prof = compute_dem_profile(parts, km_v)
        # Task 2A deeper real-trail thresholds:
        if exp_tr or in_park:
            ok = km_v >= 0.25
        elif has_nm and not all_g1:
            # Named footpaths/trails/steps/bridleways/unpaved tracks down to 0.25 km
            ok = km_v >= 0.25
        elif top_hw in ("path", "footway", "bridleway", "steps"):
            # Unnamed unpaved hill/mountain path|footway|bridleway|steps
            ok = (gain_i >= 10) or (km_v >= 0.45)
        else:
            # Unpaved track (not grade1) with gain_m >= 25 or max_ele >= 1400
            ok = (not all_g1) and ((gain_i >= 25) or (max_e >= 1400))

        if not ok:
            dropped += 1
            continue

        if not name:
            cx, cy = parts[0][len(parts[0]) // 2]
            if pname:
                lbl = "Track" if kind == "forest track" else "Trail"
                name = f"{lbl} in {pname}"
            else:
                nb = nearest_label(cx, cy)
                lbl = "Track" if kind == "forest track" else "Path"
                name = f"{lbl} near {nb}" if nb else f"{lbl} in {COUNTRY}"
            name = name[:140]

        rtype, cls, est_h, diff_lbl = classify_trail(km_v, gain_i, max_e, parts)
        descr = (
            f"Unpaved mountain/park track in {COUNTRY} mapped by OpenStreetMap contributors."
            if kind == "forest track"
            else f"Trail/footpath in {COUNTRY} mapped by OpenStreetMap contributors."
        )
        wkt = "SRID=4326;MULTILINESTRING(" + ",".join(
            "(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in p) + ")" for p in parts
        ) + ")"
        accepted.append((
            name, descr, kind, cls, round(float(km_v), 2), COUNTRY, COUNTRY, COUNTRY, wkt,
            gain_i, desc_i, min_e, max_e, json.dumps(prof), diff_lbl, est_h, rtype,
            pname or None, surf or None,
        ))

    km_tot = round(sum(a[4] for a in accepted), 1)
    print(f"[PK Paths] ACCEPTED +{len(accepted)} trails (+{km_tot} km), dropped={dropped}", flush=True)
    new_ids = []
    for i in range(0, len(accepted), 1000):
        chunk = accepted[i:i + 1000]
        cur.executemany("""
            INSERT INTO public.trails (
                name, description, kind, class, length_km, country, collection, region, geom,
                gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type,
                park_name, surface
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s)
        """, chunk)
    conn.commit()
    return len(accepted), km_tot


def refresh_new_links(conn, before_max_id):
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")
    cur.execute("""
        DROP TABLE IF EXISTS af_pk_fc;
        CREATE UNLOGGED TABLE af_pk_fc AS
        SELECT t.id,
               count(f.id) FILTER (WHERE f.kind IN ('water','falls'))::int AS wc,
               count(f.id) FILTER (WHERE f.kind IN ('camp','shelter'))::int AS cc,
               count(f.id) FILTER (WHERE f.kind = 'view')::int AS vc
        FROM public.trails t
        LEFT JOIN public.features f
          ON f.country = %s AND st_dwithin(f.geom, t.geom, 0.003)
        WHERE t.country = %s AND t.id > %s
        GROUP BY t.id;
        UPDATE public.trails t
        SET water_count = fc.wc, camp_count = fc.cc, viewpoint_count = fc.vc
        FROM af_pk_fc fc WHERE t.id = fc.id;
        DROP TABLE IF EXISTS af_pk_fc;
    """, (COUNTRY, COUNTRY, before_max_id))
    cur.execute("""
        WITH nn AS (
            SELECT tr.id, tw.name,
                   round((st_distance(st_centroid(st_envelope(tr.geom))::geography, tw.geom::geography) / 1000.0)::numeric, 1)::real AS dkm
            FROM public.trails tr
            CROSS JOIN LATERAL (
                SELECT name, geom FROM af_pk_towns tw
                ORDER BY tw.geom <-> st_centroid(st_envelope(tr.geom)) LIMIT 1
            ) tw
            WHERE tr.country = %s AND tr.id > %s AND (tr.nearest_town IS NULL OR tr.nearest_town = '')
        )
        UPDATE public.trails tr
        SET nearest_town = nn.name, nearest_town_km = nn.dkm
        FROM nn WHERE tr.id = nn.id AND nn.dkm <= %s;
    """, (COUNTRY, before_max_id, TOWN_MAX_KM))
    conn.commit()
    print(f"[PK Links] refreshed feature counts & nearest_town for id > {before_max_id}", flush=True)


def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    try:
        cur = conn.cursor()
        cur.execute("SELECT count(*), round(coalesce(sum(length_km),0)::numeric,1) FROM public.trails WHERE country = %s;", (COUNTRY,))
        b_cnt, b_km = cur.fetchone()
        cur.execute("SELECT coalesce(max(id), 0) FROM public.trails;")
        before_max_id = cur.fetchone()[0]
        print(f"[PK BEFORE] trails={b_cnt}, km={b_km}, max_id={before_max_id}", flush=True)

        load_towns(cur)
        conn.commit()
        rel_ids = append_relations(conn)
        p_cnt, p_km = append_deep_paths(conn)
        refresh_new_links(conn, before_max_id)

        cur.execute("SELECT count(*), round(coalesce(sum(length_km),0)::numeric,1) FROM public.trails WHERE country = %s;", (COUNTRY,))
        a_cnt, a_km = cur.fetchone()
        print(f"[PK RESULT] +{a_cnt - b_cnt} trails (+{float(a_km) - float(b_km):.1f} km) -> new total: {a_cnt} trails, {a_km} km (rels_added={len(rel_ids)}, paths_added={p_cnt})", flush=True)
    finally:
        drop_temp_tables(conn)
        conn.close()
        print("[PK CLEANUP] dropped all af_pk_* tables", flush=True)


if __name__ == "__main__":
    main()
