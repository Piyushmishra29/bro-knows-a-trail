#!/usr/bin/env python3
"""
Wave 2 South India trail scanner & publisher:
Finds MORE genuine trails in Karnataka, Coorg, Chikmagalur, Kerala, Tamil Nadu,
Goa, Andhra Pradesh, Telangana & Puducherry from 3 untapped OSM sources:
  2A. Unpaved / rough highway=unclassified & highway=service (forest/hill/waterfall/peak jeep & estate tracks)
  2B. Foothill, highland/coffee-estate, and near-POI highway=track routes missed by Wave 1's strict 80m/700m cutoff
  2C. Short (0.25-0.5 km) steep/POI-linked footpaths & steps missed by osm_paths.sql's 0.5 km floor
  2D. Running / horse / fitness_trail OSM route relations in South India (si-other-rels.osm.pbf)
"""
import os, sys, json, re, math, subprocess, io, csv, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np, psycopg2
from PIL import Image

SCRATCH = "/home/piyushmishra/.gemini/antigravity-cli/brain/060abdca-14f5-42f4-a2dc-b18b0fe639ec/scratch"
HERE = os.path.dirname(os.path.abspath(__file__))
Z = 11; N = 2 ** Z
CACHE = os.path.join(HERE, "data", "dem")
os.makedirs(CACHE, exist_ok=True)
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

UNPAVED_SURF = {"unpaved","dirt","ground","earth","grass","gravel","rock","sand","mud","compacted","pebblestone","fine_gravel","woodchips"}
BAD_SURFACE = {"asphalt","paved","concrete","cobblestone","paving_stones","interlock","sett","metal","tartan"}
ROUGH_SMOOTH = {"bad","very_bad","horrible","very_horrible","impassable"}

BAD_NAME_RE = re.compile(
    r"\b(bike|biking|cycle|cycling|mtb|bicycle|sidewalk|platform|crusher|quarry|colony|residential|residencial|bypass|cross\s+road|main\s+road|school|college|hospital|canteen|hostel|layout|apartment|industrial|factory|highway|nh\d+|sh\d+|mdr\d+|street|streets|darshan|marine\s+drive|walkway|jogging|walking\s+track|bus\s+stand|railway|junction|jn|nagar|pet|bazar|bazaar|market|bank|post\s+office|police|panchayat|anganwadi)\b",
    re.I,
)
TRAIL_NAME_RE = re.compile(
    r"(trail|trek|hike|peak|pass|falls|waterfall|fort|ridge|valley|camp|lake|hill|ghat|point|view|forest|jungle|nature|shola|estate|betta|gudda|konda|malai|giri|durg|durga|gad|garh|parvath|motte|abbi|kere|range|safari|reserve)",
    re.I,
)

def clean_name(props):
    nm = (props.get("name:en") or props.get("name") or "").strip()
    if not nm or not re.match(r"^[\x20-\x7e\u00c0-\u024f]+$", nm):
        return ""
    return nm

def connect():
    return psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)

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

def stage_all(conn):
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")

    # 1. Reload si_nature polygons
    print("1/4 Staging South India nature/forest polygons...", flush=True)
    cur.execute("DROP TABLE IF EXISTS si2_nature_raw, si2_nature;")
    cur.execute("CREATE UNLOGGED TABLE si2_nature_raw (kind text, gj text);")
    proc = subprocess.Popen(
        ["osmium", "export", "-f", "geojsonseq", f"{SCRATCH}/si-nature.osm.pbf"],
        stdout=subprocess.PIPE, text=True,
    )
    buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n"); n = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        f = json.loads(line); g = f.get("geometry")
        if not g or g.get("type") not in ("Polygon", "MultiPolygon"): continue
        p = f.get("properties", {})
        if p.get("landuse") == "orchard" and not (p.get("natural") or p.get("boundary") or p.get("leisure")):
            continue
        kind = p.get("boundary") or p.get("leisure") or p.get("landuse") or p.get("natural") or "nature"
        w.writerow([kind, json.dumps(g)]); n += 1
        if n % 5000 == 0:
            buf.seek(0)
            cur.copy_expert("COPY si2_nature_raw FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
            buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    proc.wait()
    if buf.tell():
        buf.seek(0)
        cur.copy_expert("COPY si2_nature_raw FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
    cur.execute("""
        CREATE UNLOGGED TABLE si2_nature AS
        SELECT kind, st_subdivide(st_makevalid(st_setsrid(st_geomfromgeojson(gj), 4326)), 128) AS geom
        FROM si2_nature_raw;
        CREATE INDEX ON si2_nature USING gist (geom);
        DROP TABLE si2_nature_raw;
    """)
    conn.commit()
    print(f"  si2_nature ready ({n} raw polygons)", flush=True)

    # 2. Load unpaved/rough unclassified & service ways (2A)
    print("2/4 Staging unpaved/rough unclassified & service tracks...", flush=True)
    cur.execute("DROP TABLE IF EXISTS si2_unclass;")
    cur.execute("""
        CREATE UNLOGGED TABLE si2_unclass (
            oid bigint, highway text, name text, surface text, smoothness text,
            trail_named boolean, geom geometry(LineString, 4326)
        );
    """)
    proc = subprocess.Popen(
        ["osmium", "export", "-f", "geojsonseq", "-a", "id", f"{SCRATCH}/si-unclass.osm.pbf"],
        stdout=subprocess.PIPE, text=True,
    )
    buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n"); kept = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        f = json.loads(line); g = f.get("geometry")
        if not g or g.get("type") != "LineString" or len(g.get("coordinates", [])) < 2: continue
        p = f.get("properties", {})
        hw = p.get("highway", "")
        if hw not in ("unclassified", "service", "road"): continue
        surf = (p.get("surface") or "").lower()
        sm = (p.get("smoothness") or "").lower()
        is_4wd = (p.get("4wd_only") or "").lower() == "yes"
        sac = (p.get("sac_scale") or "").lower()
        if not (surf in UNPAVED_SURF or sm in ROUGH_SMOOTH or is_4wd or sac):
            continue
        acc = (p.get("access") or "").lower(); foot = (p.get("foot") or "").lower()
        if acc in ("private", "no") and foot not in ("yes", "permissive", "designated", "permit"):
            continue
        if foot == "no" or p.get("indoor") or p.get("tunnel"):
            continue
        if p.get("service") in ("parking_aisle", "driveway", "alley", "drive-through"):
            continue
        nm = clean_name(p)
        if nm and BAD_NAME_RE.search(nm):
            continue
        tnamed = bool(nm and TRAIL_NAME_RE.search(nm))
        oid = abs(int(p.get("@id", 0) or 0))
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in g["coordinates"]) + ")"
        w.writerow([oid, hw, nm, surf, sm, "t" if tnamed else "f", wkt]); kept += 1
        if kept % 5000 == 0:
            buf.seek(0)
            cur.copy_expert("COPY si2_unclass FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
            buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    proc.wait()
    if buf.tell():
        buf.seek(0)
        cur.copy_expert("COPY si2_unclass FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
    cur.execute("CREATE INDEX ON si2_unclass USING gist (geom);")
    conn.commit()
    print(f"  si2_unclass loaded: {kept} unpaved/rough ways", flush=True)

    # 3. Load remaining unpaved highway=track ways (2B)
    print("3/4 Staging remaining South India highway=track ways...", flush=True)
    cur.execute("DROP TABLE IF EXISTS si2_tracks;")
    cur.execute("""
        CREATE UNLOGGED TABLE si2_tracks (
            oid bigint, name text, tracktype text, surface text,
            trail_named boolean, geom geometry(LineString, 4326)
        );
    """)
    proc = subprocess.Popen(
        ["osmium", "export", "-f", "geojsonseq", "-a", "id", f"{SCRATCH}/si-tracks.osm.pbf"],
        stdout=subprocess.PIPE, text=True,
    )
    buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n"); kept = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        f = json.loads(line); g = f.get("geometry")
        if not g or g.get("type") != "LineString" or len(g.get("coordinates", [])) < 2: continue
        p = f.get("properties", {})
        if p.get("highway") != "track": continue
        surf = (p.get("surface") or "").lower()
        if surf in BAD_SURFACE: continue
        acc = (p.get("access") or "").lower(); foot = (p.get("foot") or "").lower()
        if acc in ("private", "no") and foot not in ("yes", "permissive", "designated", "permit"): continue
        if foot == "no" or (p.get("bicycle") or "").lower() == "designated" or p.get("indoor") or p.get("tunnel"): continue
        nm = clean_name(p)
        if nm and BAD_NAME_RE.search(nm): continue
        tt = (p.get("tracktype") or "").lower()
        tnamed = bool(nm and TRAIL_NAME_RE.search(nm))
        if tt == "grade1" and not tnamed: continue
        oid = abs(int(p.get("@id", 0) or 0))
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in g["coordinates"]) + ")"
        w.writerow([oid, nm, tt, surf, "t" if tnamed else "f", wkt]); kept += 1
        if kept % 10000 == 0:
            buf.seek(0)
            cur.copy_expert("COPY si2_tracks FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
            buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    proc.wait()
    if buf.tell():
        buf.seek(0)
        cur.copy_expert("COPY si2_tracks FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
    cur.execute("CREATE INDEX ON si2_tracks USING gist (geom);")
    conn.commit()
    print(f"  si2_tracks loaded: {kept} ways", flush=True)

def build_candidates(conn):
    print("4/4 Spatial filtering & clustering Wave 2 candidates in PostGIS...", flush=True)
    cur = conn.cursor()
    cur.execute("""
        SET work_mem = '512MB';
        DROP TABLE IF EXISTS si2_state, si2_pois;
        CREATE UNLOGGED TABLE si2_state AS
        SELECT name, iso, geom FROM osm_state
        WHERE iso IN ('IN-KA','IN-KL','IN-TN','IN-GA','IN-AP','IN-TS','IN-PY');
        CREATE INDEX ON si2_state USING gist (geom);

        CREATE UNLOGGED TABLE si2_pois AS
        SELECT name, kind, geom FROM places
        WHERE collection IN ('Karnataka','Kerala','Tamil Nadu','Goa','Andhra Pradesh','Telangana','Puducherry','BKAS scouted spots')
          AND name <> ''
        UNION ALL
        SELECT p.name, p.kind, p.geom FROM osm_poi p
        WHERE p.country = 'India' AND p.kind <> 'village' AND p.name <> ''
          AND p.geom && st_makeenvelope(73.5, 8.0, 85.0, 20.0, 4326);
        CREATE INDEX ON si2_pois USING gist (geom);

        -- 2A: Unpaved/rough unclassified & service ways (outside urban, not in trails)
        DROP TABLE IF EXISTS si2_unclass_k, si2_unclass_cl, si2_unclass_net, si2_cand_unclass;
        CREATE UNLOGGED TABLE si2_unclass_k AS
        SELECT u.oid, st.name AS collection, u.name, u.trail_named,
               EXISTS (SELECT 1 FROM si2_nature n WHERE st_intersects(n.geom, st_lineinterpolatepoint(u.geom, 0.5))) AS in_nature,
               EXISTS (SELECT 1 FROM si2_pois p WHERE st_dwithin(p.geom, st_lineinterpolatepoint(u.geom, 0.5), 0.02)) AS near_poi,
               u.geom
        FROM si2_unclass u
        JOIN LATERAL (SELECT name FROM si2_state s WHERE st_intersects(s.geom, st_lineinterpolatepoint(u.geom, 0.5)) LIMIT 1) st ON true
        WHERE NOT EXISTS (SELECT 1 FROM osm_urban ur WHERE st_intersects(ur.geom, st_lineinterpolatepoint(u.geom, 0.5)))
          AND NOT EXISTS (SELECT 1 FROM trails t WHERE st_dwithin(t.geom, st_lineinterpolatepoint(u.geom, 0.5), 0.0003));
        CREATE INDEX ON si2_unclass_k USING gist (geom);

        CREATE UNLOGGED TABLE si2_unclass_cl AS
        SELECT *, st_clusterdbscan(geom, 0.00001, 1) OVER (PARTITION BY collection) AS cid FROM si2_unclass_k;
        CREATE UNLOGGED TABLE si2_unclass_net AS
        SELECT collection, cid, st_linemerge(st_collect(geom)) AS geom,
               (sum(st_length(geom::geography))/1000)::real AS km,
               bool_or(in_nature) AS in_nature, bool_or(near_poi) AS near_poi, bool_or(trail_named) AS trail_named,
               (array_agg(name ORDER BY (name <> '') DESC, st_length(geom) DESC))[1] AS name
        FROM si2_unclass_cl GROUP BY 1, 2;

        CREATE UNLOGGED TABLE si2_cand_unclass AS
        SELECT 'unclass'::text AS src, name, collection, st_multi(geom) AS geom, km, in_nature, near_poi, trail_named
        FROM si2_unclass_net WHERE km <= 25 AND km >= 0.6
        UNION ALL
        SELECT 'unclass', '', n.collection, st_multi(d.geom), (st_length(d.geom::geography)/1000)::real, n.in_nature, n.near_poi, n.trail_named
        FROM si2_unclass_net n, LATERAL st_dump(n.geom) d
        WHERE n.km > 25 AND st_length(d.geom::geography) >= 1200;

        -- 2B: Remaining unpaved highway=track NOT yet in trails (including 0.4-0.7km short forest/POI tracks & foothill/highland tracks!)
        DROP TABLE IF EXISTS si2_tracks_k, si2_tracks_cl, si2_tracks_net, si2_cand_tracks;
        CREATE UNLOGGED TABLE si2_tracks_k AS
        SELECT u.oid, st.name AS collection, u.name, u.trail_named,
               EXISTS (SELECT 1 FROM si2_nature n WHERE st_intersects(n.geom, st_lineinterpolatepoint(u.geom, 0.5))) AS in_nature,
               EXISTS (SELECT 1 FROM si2_pois p WHERE st_dwithin(p.geom, st_lineinterpolatepoint(u.geom, 0.5), 0.025)) AS near_poi,
               u.geom
        FROM si2_tracks u
        JOIN LATERAL (SELECT name FROM si2_state s WHERE st_intersects(s.geom, st_lineinterpolatepoint(u.geom, 0.5)) LIMIT 1) st ON true
        WHERE NOT EXISTS (SELECT 1 FROM osm_urban ur WHERE st_intersects(ur.geom, st_lineinterpolatepoint(u.geom, 0.5)))
          AND NOT EXISTS (SELECT 1 FROM trails t WHERE st_dwithin(t.geom, st_lineinterpolatepoint(u.geom, 0.5), 0.0003));
        CREATE INDEX ON si2_tracks_k USING gist (geom);

        CREATE UNLOGGED TABLE si2_tracks_cl AS
        SELECT *, st_clusterdbscan(geom, 0.00001, 1) OVER (PARTITION BY collection) AS cid FROM si2_tracks_k;
        CREATE UNLOGGED TABLE si2_tracks_net AS
        SELECT collection, cid, st_linemerge(st_collect(geom)) AS geom,
               (sum(st_length(geom::geography))/1000)::real AS km,
               bool_or(in_nature) AS in_nature, bool_or(near_poi) AS near_poi, bool_or(trail_named) AS trail_named,
               (array_agg(name ORDER BY (name <> '') DESC, st_length(geom) DESC))[1] AS name
        FROM si2_tracks_cl GROUP BY 1, 2;

        CREATE UNLOGGED TABLE si2_cand_tracks AS
        SELECT 'track2'::text AS src, name, collection, st_multi(geom) AS geom, km, in_nature, near_poi, trail_named
        FROM si2_tracks_net WHERE km <= 25 AND km >= 0.4
        UNION ALL
        SELECT 'track2', '', n.collection, st_multi(d.geom), (st_length(d.geom::geography)/1000)::real, n.in_nature, n.near_poi, n.trail_named
        FROM si2_tracks_net n, LATERAL st_dump(n.geom) d
        WHERE n.km > 25 AND st_length(d.geom::geography) >= 900;

        -- 2C: Short (0.25-0.5 km) rural footpaths/paths/steps in South India NOT yet in trails
        DROP TABLE IF EXISTS si2_short_k, si2_short_cl, si2_short_net, si2_cand_short;
        CREATE UNLOGGED TABLE si2_short_k AS
        SELECT w.oid, st.name AS collection,
               coalesce(nullif(w.name_en,''), case when w.name ~ '^[\x20-\x7e\u00c0-\u024f]+$' then w.name end, '') AS name,
               EXISTS (SELECT 1 FROM si2_nature n WHERE st_intersects(n.geom, st_lineinterpolatepoint(w.geom, 0.5))) AS in_nature,
               EXISTS (SELECT 1 FROM si2_pois p WHERE st_dwithin(p.geom, st_lineinterpolatepoint(w.geom, 0.5), 0.015)) AS near_poi,
               (w.sac <> '') AS trail_named,
               w.geom
        FROM osm_ways w
        JOIN LATERAL (SELECT name FROM si2_state s WHERE st_intersects(s.geom, st_lineinterpolatepoint(w.geom, 0.5)) LIMIT 1) st ON true
        WHERE w.country = 'India' AND w.geom && st_makeenvelope(73.5, 8.0, 85.0, 20.0, 4326)
          AND w.highway IN ('path','bridleway','steps','footway')
          AND w.footway = ''
          AND w.surface NOT IN ('asphalt','paved','concrete','cobblestone','paving_stones','interlock','sett')
          AND (w.access NOT IN ('private','no') OR w.foot IN ('yes','permissive','designated','permit'))
          AND w.bicycle <> 'designated' AND w.foot <> 'no' AND w.indoor = '' AND w.tunnel = ''
          AND NOT EXISTS (SELECT 1 FROM osm_urban ur WHERE st_intersects(ur.geom, st_lineinterpolatepoint(w.geom, 0.5)))
          AND NOT EXISTS (SELECT 1 FROM trails t WHERE st_dwithin(t.geom, st_lineinterpolatepoint(w.geom, 0.5), 0.0003));
        CREATE INDEX ON si2_short_k USING gist (geom);

        CREATE UNLOGGED TABLE si2_short_cl AS
        SELECT *, st_clusterdbscan(geom, 0.00001, 1) OVER (PARTITION BY collection) AS cid FROM si2_short_k;
        CREATE UNLOGGED TABLE si2_short_net AS
        SELECT collection, cid, st_linemerge(st_collect(geom)) AS geom,
               (sum(st_length(geom::geography))/1000)::real AS km,
               bool_or(in_nature) AS in_nature, bool_or(near_poi) AS near_poi, bool_or(trail_named) AS trail_named,
               (array_agg(name ORDER BY (name <> '') DESC, st_length(geom) DESC))[1] AS name
        FROM si2_short_cl GROUP BY 1, 2;

        CREATE UNLOGGED TABLE si2_cand_short AS
        SELECT 'short_fp'::text AS src, name, collection, st_multi(geom) AS geom, km, in_nature, near_poi, trail_named
        FROM si2_short_net
        WHERE km >= 0.25 AND km < 0.55 AND (in_nature OR near_poi OR trail_named);

        -- Combine all Wave 2 candidates
        DROP TABLE IF EXISTS si2_candidates;
        CREATE UNLOGGED TABLE si2_candidates (
            cid serial PRIMARY KEY,
            src text,
            raw_name text,
            name text,
            collection text,
            region text,
            length_km real,
            in_nature boolean,
            near_poi boolean,
            trail_named boolean,
            geom geometry(MultiLineString, 4326),
            gain_m int, min_ele int, max_ele int, profile jsonb,
            difficulty text, est_hours real, route_type text, keep boolean
        );
        INSERT INTO si2_candidates (src, raw_name, collection, length_km, in_nature, near_poi, trail_named, geom)
        SELECT src, coalesce(name,''), collection, round(km::numeric, 2),
               coalesce(in_nature,false), coalesce(near_poi,false), coalesce(trail_named,false), geom
        FROM (
            SELECT * FROM si2_cand_unclass
            UNION ALL SELECT * FROM si2_cand_tracks
            UNION ALL SELECT * FROM si2_cand_short
        ) u;
        CREATE INDEX ON si2_candidates USING gist (geom);

        UPDATE si2_candidates c SET region = coalesce(
            (SELECT p.region FROM places p WHERE p.collection = c.collection AND p.region <> '' AND p.region <> 'Well-known treks' AND st_dwithin(p.geom, c.geom, 0.4) ORDER BY p.geom <-> c.geom LIMIT 1),
            'All of ' || c.collection
        );
        UPDATE si2_candidates c SET name = CASE
            WHEN c.raw_name <> '' THEN c.raw_name
            ELSE coalesce(
                (SELECT CASE WHEN c.src = 'short_fp' THEN 'Trail to ' ELSE 'Forest track to ' END || p.name
                 FROM si2_pois p WHERE st_dwithin(p.geom, c.geom, 0.006) ORDER BY p.geom <-> c.geom LIMIT 1),
                (SELECT CASE WHEN c.src = 'short_fp' THEN 'Path near ' ELSE 'Forest track near ' END || p.name
                 FROM si2_pois p WHERE st_dwithin(p.geom, c.geom, 0.04) ORDER BY p.geom <-> c.geom LIMIT 1),
                (SELECT CASE WHEN c.src = 'short_fp' THEN 'Path near ' ELSE 'Forest track near ' END || p.name
                 FROM osm_poi p WHERE p.country = 'India' AND st_dwithin(p.geom, c.geom, 0.05) ORDER BY (p.kind = 'village'), p.geom <-> c.geom LIMIT 1),
                CASE WHEN c.src = 'short_fp' THEN 'Unnamed path' ELSE 'Unnamed forest track' END
            )
        END;
    """)
    conn.commit()
    cur.execute("SELECT src, count(*), round(sum(length_km)::numeric) FROM si2_candidates GROUP BY 1 ORDER BY 2 DESC;")
    print("  Wave 2 raw candidates:", cur.fetchall(), flush=True)

def eval_and_publish(conn, publish=True):
    cur = conn.cursor()
    cur.execute("SELECT cid, st_asgeojson(geom) FROM si2_candidates;")
    rows = [(cid, json.loads(g)["coordinates"]) for cid, g in cur.fetchall()]
    need = {tuple(map(int, txy(c[0], c[1]))) for _, parts in rows for part in parts for c in part}
    missing = [t for t in need if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
    print(f"DEM tiles needed: {len(need)} ({len(missing)} missing)", flush=True)
    if missing:
        with ThreadPoolExecutor(24) as ex:
            list(ex.map(fetch, missing))

    rows.sort(key=lambda r: txy(*r[1][0][0][:2])[0] // 1)
    up = []
    for cid, parts in rows:
        gain = 0.0; lo = 1e9; hi = -1e9; best = None; total = 0.0
        for part in parts:
            if len(part) < 2: continue
            L = sum(km(a, b) for a, b in zip(part, part[1:]))
            total += L
            pts = resample(part, 0.05)
            es = [ele(x, y) for x, y in pts]
            if any(e is None for e in es) or len(es) < 2: continue
            w = 5
            sm = np.convolve(np.pad(es, w // 2, mode="edge"), np.ones(w) / w, mode="valid")
            ref = sm[0]
            for e in sm:
                if e - ref >= 6: gain += e - ref; ref = e
                elif e < ref: ref = e
            lo = min(lo, float(sm.min())); hi = max(hi, float(sm.max()))
            if best is None or L > best[0]: best = (L, pts, sm)
        if best is None:
            up.append((0, 0, 0, "[]", "Easy", round(total / 4.0, 2), "Point to point", cid))
            continue
        L, pts, sm = best
        n = len(pts)
        idx = np.linspace(0, n - 1, min(n, 140)).astype(int)
        d = [0.0]
        for a, b in zip(pts, pts[1:]): d.append(d[-1] + km(a, b))
        prof = [[round(d[i], 3), round(float(sm[i])), round(pts[i][0], 5), round(pts[i][1], 5)] for i in idx]
        loop = len(parts) == 1 and km(parts[0][0], parts[0][-1]) < 0.15 and total > 0.5
        score = total + gain / 100.0
        diff = "Easy" if score < 5 else "Moderate" if score < 13 else "Hard"
        hours = total / 4.0 + gain / 600.0
        rtype = "Loop" if loop else ("Trail network" if len(parts) > 1 else "Point to point")
        up.append((int(round(gain)), int(round(lo)), int(round(hi)), json.dumps(prof), diff, round(float(hours), 2), rtype, cid))
    print(f"Updating DEM elevation for {len(up)} Wave 2 candidates...", flush=True)
    cur.executemany(
        "UPDATE si2_candidates SET gain_m=%s, min_ele=%s, max_ele=%s, profile=%s, difficulty=%s, est_hours=%s, route_type=%s WHERE cid=%s",
        up,
    )
    conn.commit()

    # Strict quality filter for Wave 2 (genuine hills, foothills, forests, coffee-estates, peak/waterfall approaches — NO flat plain roads!)
    cur.execute("SELECT cid, src, raw_name, length_km, in_nature, near_poi, trail_named, coalesce(gain_m,0), coalesce(max_ele,0) FROM si2_candidates;")
    dec = []
    for cid, src, rnm, lkm, in_nat, near_poi, tnamed, gain, max_ele in cur.fetchall():
        slope = gain / max(lkm or 0.5, 0.5)
        if rnm and BAD_NAME_RE.search(rnm):
            keep = False
        elif src == "short_fp":
            # Short waterfall / peak / forest footpaths (0.25-0.55 km): keep if real climb or in forest or named
            keep = bool(tnamed or (in_nat and gain >= 15) or (near_poi and gain >= 20) or gain >= 30)
        elif src == "unclass":
            # Unpaved/rough unclassified & service dirt roads: ONLY keep genuine forest/hill/mountain/waterfall approaches!
            keep = bool(
                (tnamed and (gain >= 20 or in_nat or near_poi))
                or (in_nat and gain >= 35)
                or (near_poi and gain >= 45)
                or (max_ele >= 650 and gain >= 40)
                or (gain >= 75 and slope >= 30)
            )
        else:
            # Remaining highway=track (foothills, rolling highland/estate trails, near-POI, short forest tracks):
            keep = bool(
                (in_nat and (gain >= 15 or (lkm or 0) >= 0.4))
                or (near_poi and gain >= 20)
                or (max_ele >= 550 and gain >= 20)
                or (gain >= 40 and slope >= 25)
                or (gain >= 50)
            )
        dec.append((keep, cid))
    cur.executemany("UPDATE si2_candidates SET keep=%s WHERE cid=%s", dec)
    conn.commit()

    cur.execute("""
        SELECT src, count(*) AS kept, round(sum(length_km)::numeric) AS km, round(avg(gain_m)::numeric) AS avg_gain
        FROM si2_candidates WHERE keep GROUP BY 1 ORDER BY 2 DESC;
    """)
    print("\n=== WAVE 2 KEPT BY SOURCE ===")
    for r in cur.fetchall(): print(" ", r)

    cur.execute("""
        SELECT collection, count(*) AS kept,
               count(*) FILTER (WHERE src='track2') AS tracks,
               count(*) FILTER (WHERE src='unclass') AS unclass_dirt,
               count(*) FILTER (WHERE src='short_fp') AS short_fp,
               round(sum(length_km)::numeric) AS km,
               round(avg(gain_m)::numeric) AS avg_gain
        FROM si2_candidates WHERE keep GROUP BY 1 ORDER BY 2 DESC;
    """)
    print("\n=== WAVE 2 KEPT BY STATE ===")
    for r in cur.fetchall(): print(" ", r)

    cur.execute("""
        SELECT 'Coorg/Kodagu bbox' AS area, count(*) AS kept, round(sum(length_km)::numeric) AS km, round(avg(gain_m)::numeric) AS avg_gain
        FROM si2_candidates WHERE keep AND geom && st_makeenvelope(75.35, 11.90, 76.10, 12.85, 4326)
        UNION ALL
        SELECT 'Chikmagalur bbox', count(*), round(sum(length_km)::numeric), round(avg(gain_m)::numeric)
        FROM si2_candidates WHERE keep AND geom && st_makeenvelope(75.05, 12.90, 76.35, 13.90, 4326);
    """)
    print("\n=== WAVE 2 KEPT IN COORG & CHIKMAGALUR ===")
    for r in cur.fetchall(): print(" ", r)

    if publish:
        cur.execute("""
            DELETE FROM trails WHERE description LIKE '%(South India Wave 2)%';
            INSERT INTO trails (
                name, description, kind, class, length_km, country, collection, region, geom,
                gain_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
            )
            SELECT
                name,
                CASE src
                  WHEN 'short_fp' THEN 'Short hill/forest footpath mapped by OpenStreetMap contributors. (South India Wave 2)'
                  WHEN 'unclass' THEN 'Unpaved hill/forest dirt track mapped by OpenStreetMap contributors. (South India Wave 2)'
                  ELSE 'Hill/estate/forest track mapped by OpenStreetMap contributors. (South India Wave 2)'
                END,
                CASE src WHEN 'short_fp' THEN 'osm footpath' ELSE 'forest track' END,
                CASE WHEN length_km >= 6 THEN 'Trek' WHEN length_km >= 2 THEN 'Hike' ELSE 'Small hike' END,
                length_km, 'India', collection, region, geom,
                gain_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
            FROM si2_candidates
            WHERE keep;
        """)
        ins = cur.rowcount
        cur.execute("""
            DROP TABLE IF EXISTS si2_nature, si2_unclass, si2_tracks, si2_state, si2_pois,
              si2_unclass_k, si2_unclass_cl, si2_unclass_net, si2_cand_unclass,
              si2_tracks_k, si2_tracks_cl, si2_tracks_net, si2_cand_tracks,
              si2_short_k, si2_short_cl, si2_short_net, si2_cand_short, si2_candidates;
            ANALYZE trails;
        """)
        conn.commit()
        print(f"\nINSERTED {ins} Wave 2 South India trails into public.trails!", flush=True)

if __name__ == "__main__":
    conn = connect()
    stage_all(conn)
    build_candidates(conn)
    eval_and_publish(conn, publish=("--publish" in sys.argv))
    conn.close()
