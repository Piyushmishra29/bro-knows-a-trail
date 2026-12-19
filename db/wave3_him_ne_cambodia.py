#!/usr/bin/env python3
"""
Wave 3 Trail Expansion:
  1. North Himalayas (Jammu & Kashmir, Ladakh, Himachal Pradesh, Uttarakhand)
  2. Northeast India (Sikkim, Arunachal Pradesh, Assam, Meghalaya, Mizoram, Manipur, Nagaland, Tripura + North Bengal/Darjeeling)
  3. Cambodia (NEW COUNTRY: trails + peaks/waterfalls/viewpoints/ruins POIs + provinces)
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
    r"\b(bike|biking|cycle|cycling|mtb|bicycle|sidewalk|platform|crusher|quarry|colony|residential|residencial|bypass|cross\s+road|main\s+road|school|college|hospital|canteen|hostel|layout|apartment|industrial|factory|highway|nh\d+|sh\d+|mdr\d+|street|streets|darshan|walkway|jogging|walking\s+track|bus\s+stand|railway|junction|nagar|bazaar|market|bank|post\s+office|police|panchayat|anganwadi)\b",
    re.I,
)
TRAIL_NAME_RE = re.compile(
    r"(trail|trek|hike|peak|pass|la\b|falls|waterfall|fort|ridge|valley|camp|lake|tal\b|tso\b|hill|ghat|point|view|forest|jungle|nature|glacier|kund|bugyal|meadow|kanda|top|dhar|tibba|phnom|waterfall|kbal|angkor|bokor|kulen|cardamom|dzukou)",
    re.I,
)

def opl_unescape(s):
    return re.sub(r"%([0-9a-fA-F]+)%", lambda m: chr(int(m.group(1), 16)), s)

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
        if len(tiles) > 800:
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

def copy_polygons(cur, pbf, table, filter_fn=None):
    cur.execute(f"DROP TABLE IF EXISTS {table}_raw, {table};")
    cur.execute(f"CREATE UNLOGGED TABLE {table}_raw (label text, gj text);")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", pbf], stdout=subprocess.PIPE, text=True)
    buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n"); n = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        f = json.loads(line); g = f.get("geometry")
        if not g or g.get("type") not in ("Polygon", "MultiPolygon"): continue
        p = f.get("properties", {})
        lbl = filter_fn(p) if filter_fn else "ok"
        if lbl is None: continue
        w.writerow([lbl, json.dumps(g)]); n += 1
        if n % 5000 == 0:
            buf.seek(0)
            cur.copy_expert(f"COPY {table}_raw FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
            buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    proc.wait()
    if buf.tell():
        buf.seek(0)
        cur.copy_expert(f"COPY {table}_raw FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
    cur.execute(f"""
        CREATE UNLOGGED TABLE {table} AS
        SELECT label, st_subdivide(st_makevalid(st_setsrid(st_geomfromgeojson(gj), 4326)), 128) AS geom
        FROM {table}_raw;
        CREATE INDEX ON {table} USING gist (geom);
        DROP TABLE {table}_raw;
    """)
    return n

def load_relations_pbf(cur, pbf, table):
    way_geom = {}
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "-a", "id,type", pbf], stdout=subprocess.PIPE, text=True)
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        f = json.loads(line); p = f.get("properties", {}); g = f.get("geometry", {})
        if p.get("@type") == "way" and g.get("type") == "LineString" and len(g.get("coordinates", [])) >= 2:
            way_geom[int(p["@id"])] = g["coordinates"]
    proc.wait()

    res = subprocess.run(["osmium", "cat", "-t", "relation", "-f", "opl", pbf], capture_output=True, text=True, check=True)
    rels = {}
    for line in res.stdout.splitlines():
        parts = line.split(" ")
        rid = int(parts[0][1:])
        tags = {}; ways = []; child_rels = []
        for p in parts:
            if p.startswith("T"):
                for kv in p[1:].split(","):
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        tags[k] = opl_unescape(v)
            elif p.startswith("M"):
                for mem in p[1:].split(","):
                    if mem.startswith("w"):
                        ways.append(int(mem[1:].split("@")[0]))
                    elif mem.startswith("r"):
                        child_rels.append(int(mem[1:].split("@")[0]))
        rels[rid] = (tags, ways, child_rels)

    cur.execute(f"DROP TABLE IF EXISTS {table};")
    cur.execute(f"""
        CREATE UNLOGGED TABLE {table} (
            rid bigint, name text, route text, network text, geom geometry(MultiLineString, 4326)
        );
    """)
    rows = []
    for rid, (tags, ways, child_rels) in rels.items():
        route = tags.get("route", "")
        if route not in ("hiking", "foot", "mountaineering"):
            continue
        nm = (tags.get("name:en") or tags.get("name") or "").strip()
        if not nm or not re.match(r"^[\x20-\x7e\u00c0-\u024f]+$", nm) or BAD_NAME_RE.search(nm):
            continue
        # Only use direct way members (child-relation super-routes like "Great Himalayan Trail India" are huge multi-hundred-km umbrellas whose individual stage relations are already separate rows!)
        lines = [way_geom[wid] for wid in ways if wid in way_geom]
        if not lines:
            continue
        wkt = "SRID=4326;MULTILINESTRING(" + ",".join(
            "(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in l) + ")" for l in lines
        ) + ")"
        rows.append((rid, nm, route, tags.get("network", ""), wkt))
    cur.executemany(f"INSERT INTO {table} VALUES (%s,%s,%s,%s,st_geomfromewkt(%s))", rows)
    cur.execute(f"CREATE INDEX ON {table} USING gist (geom);")
    return len(rows)

def stage_nne_india(conn):
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")
    print("=== PART 1: NORTH HIMALAYAS & NORTHEAST INDIA ===", flush=True)
    n_nat = copy_polygons(cur, f"{SCRATCH}/nne-nature.osm.pbf", "w3_nne_nature")
    conn.commit()
    print(f"  w3_nne_nature: {n_nat} polygons", flush=True)

    n_rel = load_relations_pbf(cur, f"{SCRATCH}/nne-rels.osm.pbf", "w3_nne_rels")
    conn.commit()
    print(f"  w3_nne_rels: {n_rel} relations with geometry", flush=True)

    # Load unpaved highway=track
    cur.execute("DROP TABLE IF EXISTS w3_nne_tracks;")
    cur.execute("""
        CREATE UNLOGGED TABLE w3_nne_tracks (
            oid bigint, name text, tracktype text, surface text, sac text,
            trail_named boolean, geom geometry(LineString, 4326)
        );
    """)
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "-a", "id", f"{SCRATCH}/nne-tracks.osm.pbf"], stdout=subprocess.PIPE, text=True)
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
        sac = (p.get("sac_scale") or "").lower()
        tnamed = bool(nm and TRAIL_NAME_RE.search(nm))
        if tt == "grade1" and not (tnamed or sac): continue
        oid = abs(int(p.get("@id", 0) or 0))
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in g["coordinates"]) + ")"
        w.writerow([oid, nm, tt, surf, sac, "t" if tnamed else "f", wkt]); kept += 1
        if kept % 10000 == 0:
            buf.seek(0); cur.copy_expert("COPY w3_nne_tracks FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
            buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    proc.wait()
    if buf.tell():
        buf.seek(0); cur.copy_expert("COPY w3_nne_tracks FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
    cur.execute("CREATE INDEX ON w3_nne_tracks USING gist (geom);")
    conn.commit()
    print(f"  w3_nne_tracks: {kept} unpaved ways", flush=True)

    # Load unpaved/rough unclassified & service
    cur.execute("DROP TABLE IF EXISTS w3_nne_unclass;")
    cur.execute("""
        CREATE UNLOGGED TABLE w3_nne_unclass (
            oid bigint, highway text, name text, surface text, smoothness text,
            trail_named boolean, geom geometry(LineString, 4326)
        );
    """)
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "-a", "id", f"{SCRATCH}/nne-unclass.osm.pbf"], stdout=subprocess.PIPE, text=True)
    buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n"); kept = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        f = json.loads(line); g = f.get("geometry")
        if not g or g.get("type") != "LineString" or len(g.get("coordinates", [])) < 2: continue
        p = f.get("properties", {})
        hw = p.get("highway", "")
        if hw not in ("unclassified", "service", "road"): continue
        surf = (p.get("surface") or "").lower(); sm = (p.get("smoothness") or "").lower()
        if not (surf in UNPAVED_SURF or sm in ROUGH_SMOOTH or (p.get("4wd_only") or "").lower() == "yes" or p.get("sac_scale")):
            continue
        acc = (p.get("access") or "").lower(); foot = (p.get("foot") or "").lower()
        if acc in ("private", "no") and foot not in ("yes", "permissive", "designated", "permit"): continue
        if foot == "no" or p.get("indoor") or p.get("tunnel"): continue
        if p.get("service") in ("parking_aisle", "driveway", "alley", "drive-through"): continue
        nm = clean_name(p)
        if nm and BAD_NAME_RE.search(nm): continue
        tnamed = bool(nm and TRAIL_NAME_RE.search(nm))
        oid = abs(int(p.get("@id", 0) or 0))
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in g["coordinates"]) + ")"
        w.writerow([oid, hw, nm, surf, sm, "t" if tnamed else "f", wkt]); kept += 1
        if kept % 5000 == 0:
            buf.seek(0); cur.copy_expert("COPY w3_nne_unclass FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
            buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    proc.wait()
    if buf.tell():
        buf.seek(0); cur.copy_expert("COPY w3_nne_unclass FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
    cur.execute("CREATE INDEX ON w3_nne_unclass USING gist (geom);")
    conn.commit()
    print(f"  w3_nne_unclass: {kept} unpaved/rough ways", flush=True)

def stage_cambodia(conn):
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")
    print("=== PART 2: CAMBODIA ===", flush=True)
    n_urb = copy_polygons(cur, f"{SCRATCH}/kh-urban.osm.pbf", "w3_kh_urban")
    n_nat = copy_polygons(cur, f"{SCRATCH}/kh-nature.osm.pbf", "w3_kh_nature")
    n_adm = copy_polygons(
        cur, f"{SCRATCH}/kh-adm.osm.pbf", "w3_kh_adm",
        filter_fn=lambda p: clean_name(p) if str(p.get("admin_level", "")) == "4" and clean_name(p) else None,
    )
    n_rel = load_relations_pbf(cur, f"{SCRATCH}/kh-rels.osm.pbf", "w3_kh_rels")
    conn.commit()
    print(f"  Cambodia: urban={n_urb}, nature={n_nat}, provinces={n_adm}, rels={n_rel}", flush=True)

    # Load Cambodia POIs (both non-village for places + villages for naming)
    cur.execute("DROP TABLE IF EXISTS w3_kh_poi;")
    cur.execute("CREATE UNLOGGED TABLE w3_kh_poi (kind text, name text, geom geometry(Point, 4326));")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", f"{SCRATCH}/kh-poi.osm.pbf"], stdout=subprocess.PIPE, text=True)
    buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n"); n_poi = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        f = json.loads(line); g = f.get("geometry")
        if not g or g.get("type") != "Point": continue
        p = f.get("properties", {})
        nm = clean_name(p)
        if not nm: continue
        if p.get("waterway") == "waterfall": kind = "water"
        elif p.get("historic") in ("fort", "ruins"): kind = "fort"
        elif p.get("natural") in ("peak", "saddle", "cave_entrance") or p.get("tourism") == "viewpoint": kind = "peak / hike"
        elif p.get("place") in ("village", "hamlet", "town"): kind = "village"
        else: continue
        lon, lat = g["coordinates"][:2]
        w.writerow([kind, nm, f"SRID=4326;POINT({lon:.6f} {lat:.6f})"]); n_poi += 1
    proc.wait()
    if buf.tell():
        buf.seek(0); cur.copy_expert("COPY w3_kh_poi FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
    cur.execute("CREATE INDEX ON w3_kh_poi USING gist (geom);")
    conn.commit()
    print(f"  w3_kh_poi: {n_poi} POIs (peaks/falls/ruins/villages)", flush=True)

    # Load Cambodia ways (paths/footways/steps/bridleways + unpaved tracks)
    cur.execute("DROP TABLE IF EXISTS w3_kh_ways;")
    cur.execute("""
        CREATE UNLOGGED TABLE w3_kh_ways (
            oid bigint, highway text, name text, tracktype text, surface text, sac text,
            trail_named boolean, geom geometry(LineString, 4326)
        );
    """)
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "-a", "id", f"{SCRATCH}/kh-ways.osm.pbf"], stdout=subprocess.PIPE, text=True)
    buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n"); kept = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        f = json.loads(line); g = f.get("geometry")
        if not g or g.get("type") != "LineString" or len(g.get("coordinates", [])) < 2: continue
        p = f.get("properties", {})
        hw = p.get("highway", "")
        if hw not in ("path", "footway", "bridleway", "steps", "track"): continue
        if hw == "footway" and p.get("footway"): continue
        surf = (p.get("surface") or "").lower()
        if surf in BAD_SURFACE and hw in ("track", "footway"): continue
        acc = (p.get("access") or "").lower(); foot = (p.get("foot") or "").lower()
        if acc in ("private", "no") and foot not in ("yes", "permissive", "designated", "permit"): continue
        if foot == "no" or (p.get("bicycle") or "").lower() == "designated" or p.get("indoor") or p.get("tunnel"): continue
        nm = clean_name(p)
        if nm and BAD_NAME_RE.search(nm): continue
        tt = (p.get("tracktype") or "").lower(); sac = (p.get("sac_scale") or "").lower()
        tnamed = bool(nm and TRAIL_NAME_RE.search(nm))
        if hw == "track" and tt == "grade1" and not (tnamed or sac): continue
        oid = abs(int(p.get("@id", 0) or 0))
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in g["coordinates"]) + ")"
        w.writerow([oid, hw, nm, tt, surf, sac, "t" if tnamed else "f", wkt]); kept += 1
        if kept % 10000 == 0:
            buf.seek(0); cur.copy_expert("COPY w3_kh_ways FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
            buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    proc.wait()
    if buf.tell():
        buf.seek(0); cur.copy_expert("COPY w3_kh_ways FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
    cur.execute("CREATE INDEX ON w3_kh_ways USING gist (geom);")
    conn.commit()
    print(f"  w3_kh_ways: {kept} paths & tracks", flush=True)

def build_candidates(conn):
    print("Building Wave 3 candidates in PostGIS...", flush=True)
    cur = conn.cursor()
    cur.execute("""
        SET work_mem = '512MB';

        -- Target North Himalayas + Northeast India states (+ Darjeeling/Kalimpong in WB)
        DROP TABLE IF EXISTS w3_nne_state, w3_nne_pois;
        CREATE UNLOGGED TABLE w3_nne_state AS
        SELECT CASE iso WHEN 'IN-JK' THEN 'Jammu and Kashmir' ELSE name END AS name, iso, geom
        FROM osm_state
        WHERE iso IN ('IN-JK','IN-LA','IN-HP','IN-UK','IN-SK','IN-AR','IN-AS','IN-ML','IN-MZ','IN-MN','IN-NL','IN-TR','IN-WB');
        CREATE INDEX ON w3_nne_state USING gist (geom);

        CREATE UNLOGGED TABLE w3_nne_pois AS
        SELECT name, kind, geom FROM places
        WHERE collection IN ('Jammu and Kashmir','Ladakh','Himachal Pradesh','Uttarakhand',
                             'Sikkim','Arunachal Pradesh','Assam','Meghalaya','Mizoram','Manipur','Nagaland','Tripura',
                             'West Bengal','Bagdogra area','Dehradun area')
          AND name <> ''
        UNION ALL
        SELECT p.name, p.kind, p.geom FROM osm_poi p
        WHERE p.country = 'India' AND p.kind <> 'village' AND p.name <> ''
          AND (p.geom && st_makeenvelope(72.5, 28.7, 81.1, 37.2, 4326)
               OR p.geom && st_makeenvelope(87.9, 21.9, 97.5, 29.6, 4326));
        CREATE INDEX ON w3_nne_pois USING gist (geom);

        -- 1A. Official North Himalayas & Northeast OSM Hiking Relations
        DROP TABLE IF EXISTS w3_cand_nne_rels;
        CREATE UNLOGGED TABLE w3_cand_nne_rels AS
        WITH s AS (
          SELECT r.rid, r.name, r.route, r.network,
                 st_multi(st_linemerge(r.geom)) AS geom,
                 (st_length(r.geom::geography)/1000)::real AS km,
                 st.name AS collection, st.iso
          FROM w3_nne_rels r
          JOIN LATERAL (
            SELECT name, iso FROM w3_nne_state s WHERE st_intersects(s.geom, st_pointonsurface(r.geom)) LIMIT 1
          ) st ON true
          WHERE st.iso <> 'IN-WB' OR st_y(st_pointonsurface(r.geom)) >= 26.5
        )
        SELECT 'India'::text AS country, 'nne_rel'::text AS src, 'osm hiking route'::text AS kind,
               name, collection, geom, km, true AS in_nature, true AS near_poi, true AS explicit_trail,
               ('Official OpenStreetMap ' || route || ' route' || CASE WHEN network <> '' THEN ' (' || network || ').' ELSE '.' END) AS descr
        FROM s
        WHERE km >= 0.3 AND km <= 250
          AND (route IN ('hiking','mountaineering') OR NOT EXISTS (SELECT 1 FROM osm_urban u WHERE st_intersects(u.geom, st_pointonsurface(s.geom))))
          AND NOT EXISTS (SELECT 1 FROM trails t WHERE lower(t.name) = lower(s.name) AND st_dwithin(t.geom, s.geom, 0.015));

        -- 1B. Rescued footpaths / paths / steps from osm_ways in North Himalayas & NE
        DROP TABLE IF EXISTS w3_nne_fp_k, w3_nne_fp_cl, w3_nne_fp_net, w3_cand_nne_fp;
        CREATE UNLOGGED TABLE w3_nne_fp_k AS
        SELECT w.oid, st.name AS collection,
               coalesce(nullif(w.name_en,''), case when w.name ~ '^[\x20-\x7e\u00c0-\u024f]+$' then w.name end, '') AS name,
               (w.sac <> '') AS sac,
               EXISTS (SELECT 1 FROM w3_nne_nature n WHERE st_intersects(n.geom, st_lineinterpolatepoint(w.geom, 0.5))) AS in_nature,
               EXISTS (SELECT 1 FROM w3_nne_pois p WHERE st_dwithin(p.geom, st_lineinterpolatepoint(w.geom, 0.5), 0.02)) AS near_poi,
               w.geom
        FROM osm_ways w
        JOIN LATERAL (
          SELECT name, iso FROM w3_nne_state s WHERE st_intersects(s.geom, st_lineinterpolatepoint(w.geom, 0.5)) LIMIT 1
        ) st ON true
        WHERE w.country = 'India'
          AND (w.geom && st_makeenvelope(72.5, 28.7, 81.1, 37.2, 4326)
               OR w.geom && st_makeenvelope(87.9, 21.9, 97.5, 29.6, 4326))
          AND (st.iso <> 'IN-WB' OR st_y(st_lineinterpolatepoint(w.geom, 0.5)) >= 26.5)
          AND w.bicycle <> 'designated' AND w.foot <> 'no' AND w.indoor = '' AND w.tunnel = ''
          AND coalesce(nullif(w.name_en,''), w.name) !~* '\m(bike|biking|cycle|cycling|mtb|bicycle|sidewalk|platform|crusher|quarry|colony|residential|bypass|canteen|hostel)\M'
          AND (
            (w.highway IN ('path','bridleway','steps') AND (
              (w.access IN ('no','private') AND w.foot IN ('yes','permissive','designated','permit'))
              OR (w.mtb <> '' AND w.access NOT IN ('private','no'))
              OR w.sac <> ''
            ))
            OR (w.highway = 'footway' AND w.footway = ''
                AND w.surface NOT IN ('asphalt','paved','concrete','cobblestone','paving_stones','interlock','sett')
                AND (w.access NOT IN ('private','no') OR w.foot IN ('yes','permissive','designated','permit')))
          )
          AND NOT EXISTS (SELECT 1 FROM osm_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)))
          AND NOT EXISTS (SELECT 1 FROM trails t WHERE st_dwithin(t.geom, st_lineinterpolatepoint(w.geom, 0.5), 0.0003));
        CREATE INDEX ON w3_nne_fp_k USING gist (geom);

        CREATE UNLOGGED TABLE w3_nne_fp_cl AS
        SELECT *, st_clusterdbscan(geom, 0.00001, 1) OVER (PARTITION BY collection) AS cid FROM w3_nne_fp_k;
        CREATE UNLOGGED TABLE w3_nne_fp_net AS
        SELECT collection, cid, st_linemerge(st_collect(geom)) AS geom,
               (sum(st_length(geom::geography))/1000)::real AS km,
               bool_or(sac) AS sac, bool_or(in_nature) AS in_nature, bool_or(near_poi) AS near_poi,
               (array_agg(name ORDER BY (name <> '') DESC, st_length(geom) DESC))[1] AS name
        FROM w3_nne_fp_cl GROUP BY 1, 2;

        CREATE UNLOGGED TABLE w3_cand_nne_fp AS
        SELECT 'India'::text AS country, 'nne_fp'::text AS src, 'osm footpath'::text AS kind,
               name, collection, st_multi(geom) AS geom, km, in_nature, near_poi, (sac OR name <> '') AS explicit_trail,
               'Footpath mapped by OpenStreetMap contributors' || CASE WHEN sac THEN ', tagged as a mountain hiking route.' ELSE '.' END AS descr
        FROM w3_nne_fp_net WHERE km <= 25 AND (km >= 0.45 OR ((sac OR name <> '') AND km >= 0.25))
        UNION ALL
        SELECT 'India', 'nne_fp', 'osm footpath',
               coalesce((SELECT c.name FROM w3_nne_fp_cl c WHERE c.collection = n.collection AND c.cid = n.cid AND c.name <> '' AND st_intersects(c.geom, d.geom) ORDER BY st_length(c.geom) DESC LIMIT 1), ''),
               n.collection, st_multi(d.geom), (st_length(d.geom::geography)/1000)::real, n.in_nature, n.near_poi, n.sac,
               'Footpath mapped by OpenStreetMap contributors' || CASE WHEN n.sac THEN ', tagged as a mountain hiking route.' ELSE '.' END
        FROM w3_nne_fp_net n, LATERAL st_dump(n.geom) d
        WHERE n.km > 25 AND st_length(d.geom::geography) >= 1000;

        -- 1C. Unpaved mountain/forest highway=track in North Himalayas & Northeast
        DROP TABLE IF EXISTS w3_nne_tr_k, w3_nne_tr_cl, w3_nne_tr_net, w3_cand_nne_tr;
        CREATE UNLOGGED TABLE w3_nne_tr_k AS
        SELECT u.oid, st.name AS collection, u.name,
               (u.trail_named OR u.sac <> '' OR u.tracktype IN ('grade4','grade5')) AS explicit_trail,
               EXISTS (SELECT 1 FROM w3_nne_nature n WHERE st_intersects(n.geom, st_lineinterpolatepoint(u.geom, 0.5))) AS in_nature,
               EXISTS (SELECT 1 FROM w3_nne_pois p WHERE st_dwithin(p.geom, st_lineinterpolatepoint(u.geom, 0.5), 0.025)) AS near_poi,
               u.geom
        FROM w3_nne_tracks u
        JOIN LATERAL (
          SELECT name, iso FROM w3_nne_state s WHERE st_intersects(s.geom, st_lineinterpolatepoint(u.geom, 0.5)) LIMIT 1
        ) st ON true
        WHERE (st.iso <> 'IN-WB' OR st_y(st_lineinterpolatepoint(u.geom, 0.5)) >= 26.5)
          AND NOT EXISTS (SELECT 1 FROM osm_urban ur WHERE st_intersects(ur.geom, st_lineinterpolatepoint(u.geom, 0.5)))
          AND NOT EXISTS (SELECT 1 FROM trails t WHERE st_dwithin(t.geom, st_lineinterpolatepoint(u.geom, 0.5), 0.0003))
          AND NOT EXISTS (SELECT 1 FROM w3_nne_fp_k f WHERE st_dwithin(f.geom, st_lineinterpolatepoint(u.geom, 0.5), 0.0003));
        CREATE INDEX ON w3_nne_tr_k USING gist (geom);

        CREATE UNLOGGED TABLE w3_nne_tr_cl AS
        SELECT *, st_clusterdbscan(geom, 0.00001, 1) OVER (PARTITION BY collection) AS cid FROM w3_nne_tr_k;
        CREATE UNLOGGED TABLE w3_nne_tr_net AS
        SELECT collection, cid, st_linemerge(st_collect(geom)) AS geom,
               (sum(st_length(geom::geography))/1000)::real AS km,
               bool_or(in_nature) AS in_nature, bool_or(near_poi) AS near_poi, bool_or(explicit_trail) AS explicit_trail,
               (array_agg(name ORDER BY (name <> '') DESC, st_length(geom) DESC))[1] AS name
        FROM w3_nne_tr_cl GROUP BY 1, 2;

        CREATE UNLOGGED TABLE w3_cand_nne_tr AS
        SELECT 'India'::text AS country, 'nne_track'::text AS src, 'forest track'::text AS kind,
               name, collection, st_multi(geom) AS geom, km, in_nature, near_poi, explicit_trail,
               'Mountain/forest track mapped by OpenStreetMap contributors.' AS descr
        FROM w3_nne_tr_net WHERE km <= 25 AND (km >= 0.6 OR (explicit_trail AND km >= 0.4))
        UNION ALL
        SELECT 'India', 'nne_track', 'forest track',
               coalesce((SELECT c.name FROM w3_nne_tr_cl c WHERE c.collection = n.collection AND c.cid = n.cid AND c.name <> '' AND st_intersects(c.geom, d.geom) ORDER BY st_length(c.geom) DESC LIMIT 1), ''),
               n.collection, st_multi(d.geom), (st_length(d.geom::geography)/1000)::real, n.in_nature, n.near_poi, n.explicit_trail,
               'Mountain/forest track mapped by OpenStreetMap contributors.'
        FROM w3_nne_tr_net n, LATERAL st_dump(n.geom) d
        WHERE n.km > 25 AND st_length(d.geom::geography) >= 1200;

        -- 1D. Unpaved/rough unclassified & service mountain dirt roads in North Himalayas & Northeast
        DROP TABLE IF EXISTS w3_nne_un_k, w3_nne_un_cl, w3_nne_un_net, w3_cand_nne_un;
        CREATE UNLOGGED TABLE w3_nne_un_k AS
        SELECT u.oid, st.name AS collection, u.name, u.trail_named AS explicit_trail,
               EXISTS (SELECT 1 FROM w3_nne_nature n WHERE st_intersects(n.geom, st_lineinterpolatepoint(u.geom, 0.5))) AS in_nature,
               EXISTS (SELECT 1 FROM w3_nne_pois p WHERE st_dwithin(p.geom, st_lineinterpolatepoint(u.geom, 0.5), 0.02)) AS near_poi,
               u.geom
        FROM w3_nne_unclass u
        JOIN LATERAL (
          SELECT name, iso FROM w3_nne_state s WHERE st_intersects(s.geom, st_lineinterpolatepoint(u.geom, 0.5)) LIMIT 1
        ) st ON true
        WHERE (st.iso <> 'IN-WB' OR st_y(st_lineinterpolatepoint(u.geom, 0.5)) >= 26.5)
          AND NOT EXISTS (SELECT 1 FROM osm_urban ur WHERE st_intersects(ur.geom, st_lineinterpolatepoint(u.geom, 0.5)))
          AND NOT EXISTS (SELECT 1 FROM trails t WHERE st_dwithin(t.geom, st_lineinterpolatepoint(u.geom, 0.5), 0.0003));
        CREATE INDEX ON w3_nne_un_k USING gist (geom);

        CREATE UNLOGGED TABLE w3_nne_un_cl AS
        SELECT *, st_clusterdbscan(geom, 0.00001, 1) OVER (PARTITION BY collection) AS cid FROM w3_nne_un_k;
        CREATE UNLOGGED TABLE w3_nne_un_net AS
        SELECT collection, cid, st_linemerge(st_collect(geom)) AS geom,
               (sum(st_length(geom::geography))/1000)::real AS km,
               bool_or(in_nature) AS in_nature, bool_or(near_poi) AS near_poi, bool_or(explicit_trail) AS explicit_trail,
               (array_agg(name ORDER BY (name <> '') DESC, st_length(geom) DESC))[1] AS name
        FROM w3_nne_un_cl GROUP BY 1, 2;

        CREATE UNLOGGED TABLE w3_cand_nne_un AS
        SELECT 'India'::text AS country, 'nne_unclass'::text AS src, 'forest track'::text AS kind,
               name, collection, st_multi(geom) AS geom, km, in_nature, near_poi, explicit_trail,
               'Unpaved mountain/forest dirt track mapped by OpenStreetMap contributors.' AS descr
        FROM w3_nne_un_net WHERE km <= 25 AND km >= 0.7
        UNION ALL
        SELECT 'India', 'nne_unclass', 'forest track', '', n.collection, st_multi(d.geom),
               (st_length(d.geom::geography)/1000)::real, n.in_nature, n.near_poi, n.explicit_trail,
               'Unpaved mountain/forest dirt track mapped by OpenStreetMap contributors.'
        FROM w3_nne_un_net n, LATERAL st_dump(n.geom) d
        WHERE n.km > 25 AND st_length(d.geom::geography) >= 1500;

        -- =====================================================================
        -- PART 2: CAMBODIA
        -- =====================================================================
        DROP TABLE IF EXISTS w3_cand_kh_rels;
        CREATE UNLOGGED TABLE w3_cand_kh_rels AS
        SELECT 'Cambodia'::text AS country, 'kh_rel'::text AS src, 'osm hiking route'::text AS kind,
               r.name, 'Cambodia'::text AS collection,
               st_multi(st_linemerge(r.geom)) AS geom,
               (st_length(r.geom::geography)/1000)::real AS km,
               true AS in_nature, true AS near_poi, true AS explicit_trail,
               ('Official OpenStreetMap ' || r.route || ' route.') AS descr
        FROM w3_kh_rels r
        WHERE st_length(r.geom::geography) >= 300;

        -- Cambodia footpaths/paths/steps/bridleways
        DROP TABLE IF EXISTS w3_kh_fp_k, w3_kh_fp_cl, w3_kh_fp_net, w3_cand_kh_fp;
        CREATE UNLOGGED TABLE w3_kh_fp_k AS
        SELECT w.oid, w.name, (w.sac <> '' OR w.trail_named) AS explicit_trail,
               EXISTS (SELECT 1 FROM w3_kh_nature n WHERE st_intersects(n.geom, st_lineinterpolatepoint(w.geom, 0.5))) AS in_nature,
               EXISTS (SELECT 1 FROM w3_kh_poi p WHERE p.kind <> 'village' AND st_dwithin(p.geom, st_lineinterpolatepoint(w.geom, 0.5), 0.025)) AS near_poi,
               w.geom
        FROM w3_kh_ways w
        WHERE w.highway IN ('path','footway','bridleway','steps')
          AND NOT EXISTS (SELECT 1 FROM w3_kh_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)));
        CREATE INDEX ON w3_kh_fp_k USING gist (geom);

        CREATE UNLOGGED TABLE w3_kh_fp_cl AS
        SELECT *, st_clusterdbscan(geom, 0.00001, 1) OVER () AS cid FROM w3_kh_fp_k;
        CREATE UNLOGGED TABLE w3_kh_fp_net AS
        SELECT cid, st_linemerge(st_collect(geom)) AS geom,
               (sum(st_length(geom::geography))/1000)::real AS km,
               bool_or(in_nature) AS in_nature, bool_or(near_poi) AS near_poi, bool_or(explicit_trail) AS explicit_trail,
               (array_agg(name ORDER BY (name <> '') DESC, st_length(geom) DESC))[1] AS name
        FROM w3_kh_fp_cl GROUP BY 1;

        CREATE UNLOGGED TABLE w3_cand_kh_fp AS
        SELECT 'Cambodia'::text AS country, 'kh_fp'::text AS src, 'osm footpath'::text AS kind,
               name, 'Cambodia'::text AS collection, st_multi(geom) AS geom, km, in_nature, near_poi, explicit_trail,
               'Footpath mapped by OpenStreetMap contributors.' AS descr
        FROM w3_kh_fp_net WHERE km <= 25 AND (km >= 0.45 OR (name <> '' AND km >= 0.25))
        UNION ALL
        SELECT 'Cambodia', 'kh_fp', 'osm footpath', '', 'Cambodia', st_multi(d.geom),
               (st_length(d.geom::geography)/1000)::real, n.in_nature, n.near_poi, n.explicit_trail,
               'Footpath mapped by OpenStreetMap contributors.'
        FROM w3_kh_fp_net n, LATERAL st_dump(n.geom) d
        WHERE n.km > 25 AND st_length(d.geom::geography) >= 1000;

        -- Cambodia jungle/hill/mountain highway=track
        DROP TABLE IF EXISTS w3_kh_tr_k, w3_kh_tr_cl, w3_kh_tr_net, w3_cand_kh_tr;
        CREATE UNLOGGED TABLE w3_kh_tr_k AS
        SELECT w.oid, w.name, (w.sac <> '' OR w.trail_named OR w.tracktype IN ('grade4','grade5')) AS explicit_trail,
               EXISTS (SELECT 1 FROM w3_kh_nature n WHERE st_intersects(n.geom, st_lineinterpolatepoint(w.geom, 0.5))) AS in_nature,
               EXISTS (SELECT 1 FROM w3_kh_poi p WHERE p.kind <> 'village' AND st_dwithin(p.geom, st_lineinterpolatepoint(w.geom, 0.5), 0.03)) AS near_poi,
               w.geom
        FROM w3_kh_ways w
        WHERE w.highway = 'track'
          AND NOT EXISTS (SELECT 1 FROM w3_kh_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)))
          AND NOT EXISTS (SELECT 1 FROM w3_kh_fp_k f WHERE st_dwithin(f.geom, st_lineinterpolatepoint(w.geom, 0.5), 0.0003));
        CREATE INDEX ON w3_kh_tr_k USING gist (geom);

        CREATE UNLOGGED TABLE w3_kh_tr_cl AS
        SELECT *, st_clusterdbscan(geom, 0.00001, 1) OVER () AS cid FROM w3_kh_tr_k;
        CREATE UNLOGGED TABLE w3_kh_tr_net AS
        SELECT cid, st_linemerge(st_collect(geom)) AS geom,
               (sum(st_length(geom::geography))/1000)::real AS km,
               bool_or(in_nature) AS in_nature, bool_or(near_poi) AS near_poi, bool_or(explicit_trail) AS explicit_trail,
               (array_agg(name ORDER BY (name <> '') DESC, st_length(geom) DESC))[1] AS name
        FROM w3_kh_tr_cl GROUP BY 1;

        CREATE UNLOGGED TABLE w3_cand_kh_tr AS
        SELECT 'Cambodia'::text AS country, 'kh_track'::text AS src, 'forest track'::text AS kind,
               name, 'Cambodia'::text AS collection, st_multi(geom) AS geom, km, in_nature, near_poi, explicit_trail,
               'Jungle/hill track mapped by OpenStreetMap contributors.' AS descr
        FROM w3_kh_tr_net WHERE km <= 25 AND (km >= 0.7 OR (explicit_trail AND km >= 0.4))
        UNION ALL
        SELECT 'Cambodia', 'kh_track', 'forest track', '', 'Cambodia', st_multi(d.geom),
               (st_length(d.geom::geography)/1000)::real, n.in_nature, n.near_poi, n.explicit_trail,
               'Jungle/hill track mapped by OpenStreetMap contributors.'
        FROM w3_kh_tr_net n, LATERAL st_dump(n.geom) d
        WHERE n.km > 25 AND st_length(d.geom::geography) >= 1200;

        -- Combine all Wave 3 candidates
        DROP TABLE IF EXISTS w3_candidates;
        CREATE UNLOGGED TABLE w3_candidates (
            cid serial PRIMARY KEY,
            country text, src text, kind text, raw_name text, name text, description text,
            collection text, region text, length_km real,
            in_nature boolean, near_poi boolean, explicit_trail boolean,
            geom geometry(MultiLineString, 4326),
            gain_m int, min_ele int, max_ele int, profile jsonb,
            difficulty text, est_hours real, route_type text, keep boolean
        );
        INSERT INTO w3_candidates (country, src, kind, raw_name, description, collection, length_km, in_nature, near_poi, explicit_trail, geom)
        SELECT country, src, kind, coalesce(name,''), descr, collection, round(km::numeric, 2),
               coalesce(in_nature,false), coalesce(near_poi,false), coalesce(explicit_trail,false), geom
        FROM (
            SELECT * FROM w3_cand_nne_rels
            UNION ALL SELECT * FROM w3_cand_nne_fp
            UNION ALL SELECT * FROM w3_cand_nne_tr
            UNION ALL SELECT * FROM w3_cand_nne_un
            UNION ALL SELECT * FROM w3_cand_kh_rels
            UNION ALL SELECT * FROM w3_cand_kh_fp
            UNION ALL SELECT * FROM w3_cand_kh_tr
        ) u;
        CREATE INDEX ON w3_candidates USING gist (geom);

        -- Regions
        UPDATE w3_candidates c SET region = coalesce(
            (SELECT p.region FROM places p WHERE p.collection = c.collection AND p.region <> '' AND p.region <> 'Well-known treks' AND st_dwithin(p.geom, c.geom, 0.4) ORDER BY p.geom <-> c.geom LIMIT 1),
            'All of ' || c.collection
        ) WHERE c.country = 'India';

        UPDATE w3_candidates c SET region = coalesce(
            (SELECT a.label FROM w3_kh_adm a WHERE st_intersects(a.geom, st_pointonsurface(c.geom)) LIMIT 1),
            'All of Cambodia'
        ) WHERE c.country = 'Cambodia';

        -- Names (India)
        UPDATE w3_candidates c SET name = CASE
            WHEN c.raw_name <> '' THEN c.raw_name
            ELSE coalesce(
                (SELECT CASE WHEN c.kind = 'forest track' THEN 'Forest track to ' ELSE 'Trail to ' END || p.name
                 FROM w3_nne_pois p WHERE st_dwithin(p.geom, c.geom, 0.006) ORDER BY p.geom <-> c.geom LIMIT 1),
                (SELECT CASE WHEN c.kind = 'forest track' THEN 'Forest track near ' ELSE 'Path near ' END || p.name
                 FROM w3_nne_pois p WHERE st_dwithin(p.geom, c.geom, 0.04) ORDER BY p.geom <-> c.geom LIMIT 1),
                (SELECT CASE WHEN c.kind = 'forest track' THEN 'Forest track near ' ELSE 'Path near ' END || p.name
                 FROM osm_poi p WHERE p.country = 'India' AND st_dwithin(p.geom, c.geom, 0.05) ORDER BY (p.kind = 'village'), p.geom <-> c.geom LIMIT 1),
                CASE WHEN c.kind = 'forest track' THEN 'Unnamed forest track' ELSE 'Unnamed path' END
            )
        END WHERE c.country = 'India';

        -- Names (Cambodia)
        UPDATE w3_candidates c SET name = CASE
            WHEN c.raw_name <> '' THEN c.raw_name
            ELSE coalesce(
                (SELECT CASE WHEN c.kind = 'forest track' THEN 'Forest track to ' ELSE 'Trail to ' END || p.name
                 FROM w3_kh_poi p WHERE p.kind <> 'village' AND st_dwithin(p.geom, c.geom, 0.008) ORDER BY p.geom <-> c.geom LIMIT 1),
                (SELECT CASE WHEN c.kind = 'forest track' THEN 'Forest track near ' ELSE 'Path near ' END || p.name
                 FROM w3_kh_poi p WHERE st_dwithin(p.geom, c.geom, 0.06) ORDER BY (p.kind = 'village'), p.geom <-> c.geom LIMIT 1),
                CASE WHEN c.kind = 'forest track' THEN 'Unnamed forest track' ELSE 'Unnamed path' END
            )
        END WHERE c.country = 'Cambodia';
    """)
    conn.commit()
    cur.execute("SELECT country, src, count(*), round(sum(length_km)::numeric) FROM w3_candidates GROUP BY 1, 2 ORDER BY 1, 3 DESC;")
    print("  Wave 3 raw candidates:", cur.fetchall(), flush=True)

def eval_and_publish(conn, publish=True):
    cur = conn.cursor()
    cur.execute("SELECT cid, st_asgeojson(geom) FROM w3_candidates;")
    rows = [(cid, json.loads(g)["coordinates"]) for cid, g in cur.fetchall()]
    cur.execute("SELECT name, kind, st_x(geom), st_y(geom) FROM w3_kh_poi WHERE kind <> 'village';")
    kh_places = cur.fetchall()

    need = {tuple(map(int, txy(c[0], c[1]))) for _, parts in rows for part in parts for c in part}
    need |= {tuple(map(int, txy(x, y))) for _, _, x, y in kh_places}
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
    print(f"Updating DEM elevation for {len(up)} Wave 3 candidates...", flush=True)
    cur.executemany(
        "UPDATE w3_candidates SET gain_m=%s, min_ele=%s, max_ele=%s, profile=%s, difficulty=%s, est_hours=%s, route_type=%s WHERE cid=%s",
        up,
    )
    conn.commit()

    # Quality filtering per source
    cur.execute("SELECT cid, country, src, raw_name, length_km, in_nature, near_poi, explicit_trail, coalesce(gain_m,0), coalesce(max_ele,0) FROM w3_candidates;")
    dec = []
    for cid, country, src, rnm, lkm, in_nat, near_poi, expl, gain, max_ele in cur.fetchall():
        slope = gain / max(lkm or 0.5, 0.5)
        if rnm and BAD_NAME_RE.search(rnm):
            keep = False
        elif src in ("nne_rel", "kh_rel"):
            keep = True
        elif src == "nne_fp":
            keep = bool(expl or gain >= 20 or in_nat or near_poi or max_ele >= 400)
        elif src == "nne_track":
            # North Himalayas & Northeast tracks: drop flat Brahmaputra/Ganga plain farm lanes!
            keep = bool(
                expl
                or (in_nat and (gain >= 30 or (max_ele >= 350 and (lkm or 0) >= 0.8)))
                or (near_poi and gain >= 30)
                or (max_ele >= 800 and gain >= 35)
                or (gain >= 65)
                or (gain >= 40 and slope >= 35)
            )
        elif src == "nne_unclass":
            # Unpaved mountain/forest dirt tracks only
            keep = bool(
                (expl and (gain >= 30 or in_nat))
                or (in_nat and gain >= 55)
                or (max_ele >= 1200 and gain >= 65)
                or (gain >= 110 and slope >= 35)
            )
        elif src == "kh_fp":
            # Cambodia rural footpaths (Angkor/Kulen/Cardamom/Bokor/islands/etc.)
            keep = bool(expl or in_nat or near_poi or gain >= 15 or (lkm or 0) >= 0.8)
        elif src == "kh_track":
            # Cambodia jungle/hill/mountain tracks (skip flat rice-paddy plain farm tracks!)
            keep = bool(
                expl
                or (in_nat and (gain >= 15 or (lkm or 0) >= 1.2))
                or (near_poi and gain >= 15)
                or (max_ele >= 250 and gain >= 20)
                or (gain >= 40)
            )
        else:
            keep = False
        dec.append((keep, cid))
    cur.executemany("UPDATE w3_candidates SET keep=%s WHERE cid=%s", dec)
    conn.commit()

    cur.execute("""
        SELECT country, src, count(*) AS kept, count(*) FILTER (WHERE raw_name <> '') AS named,
               round(sum(length_km)::numeric) AS km, round(avg(gain_m)::numeric) AS avg_gain
        FROM w3_candidates WHERE keep GROUP BY 1, 2 ORDER BY 1, 3 DESC;
    """)
    print("\n=== WAVE 3 KEPT BY SOURCE ===")
    for r in cur.fetchall(): print(" ", r)

    cur.execute("""
        SELECT country, collection, count(*) AS kept,
               count(*) FILTER (WHERE kind='osm hiking route') AS rels,
               count(*) FILTER (WHERE kind='osm footpath') AS fp,
               count(*) FILTER (WHERE kind='forest track') AS tracks,
               round(sum(length_km)::numeric) AS km,
               round(avg(gain_m)::numeric) AS avg_gain
        FROM w3_candidates WHERE keep GROUP BY 1, 2 ORDER BY 1, 3 DESC;
    """)
    print("\n=== WAVE 3 KEPT BY COLLECTION ===")
    for r in cur.fetchall(): print(" ", r)

    if publish:
        cur.execute("DELETE FROM trails WHERE description LIKE '%(Wave 3)%';")
        cur.execute("""
            INSERT INTO trails (
                name, description, kind, class, length_km, country, collection, region, geom,
                gain_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
            )
            SELECT
                name,
                description || ' (Wave 3)',
                kind,
                CASE WHEN length_km >= 6 THEN 'Trek' WHEN length_km >= 2 THEN 'Hike' ELSE 'Small hike' END,
                length_km, country, collection, region, geom,
                gain_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
            FROM w3_candidates
            WHERE keep;
        """)
        ins_tr = cur.rowcount

        # Insert Cambodia POIs into public.places (peaks, waterfalls, viewpoints, forts/ruins)
        cur.execute("DELETE FROM places WHERE country = 'Cambodia';")
        cur.execute("""
            INSERT INTO places (name, description, kind, country, collection, region, geom)
            SELECT p.name, 'OpenStreetMap ' || p.kind, p.kind, 'Cambodia', 'Cambodia',
                   coalesce((SELECT a.label FROM w3_kh_adm a WHERE st_intersects(a.geom, p.geom) LIMIT 1), 'All of Cambodia'),
                   p.geom
            FROM w3_kh_poi p
            WHERE p.kind <> 'village';
        """)
        ins_pl = cur.rowcount
        # Populate ele_m for Cambodia places from DEM
        cur.execute("SELECT id, st_x(geom), st_y(geom) FROM places WHERE country = 'Cambodia';")
        pl_up = [(round(e), pid) for pid, x, y in cur.fetchall() for e in [ele(x, y)] if e is not None]
        cur.executemany("UPDATE places SET ele_m=%s WHERE id=%s", pl_up)

        # Clean up all temporary w3_* tables
        cur.execute("""
            DROP TABLE IF EXISTS w3_nne_nature, w3_nne_rels, w3_nne_tracks, w3_nne_unclass,
              w3_nne_state, w3_nne_pois, w3_cand_nne_rels,
              w3_nne_fp_k, w3_nne_fp_cl, w3_nne_fp_net, w3_cand_nne_fp,
              w3_nne_tr_k, w3_nne_tr_cl, w3_nne_tr_net, w3_cand_nne_tr,
              w3_nne_un_k, w3_nne_un_cl, w3_nne_un_net, w3_cand_nne_un,
              w3_kh_urban, w3_kh_nature, w3_kh_adm, w3_kh_rels, w3_kh_poi, w3_kh_ways,
              w3_cand_kh_rels, w3_kh_fp_k, w3_kh_fp_cl, w3_kh_fp_net, w3_cand_kh_fp,
              w3_kh_tr_k, w3_kh_tr_cl, w3_kh_tr_net, w3_cand_kh_tr,
              w3_candidates;
            ANALYZE trails; ANALYZE places;
        """)
        conn.commit()
        print(f"\nPUBLISHED Wave 3: +{ins_tr} trails, +{ins_pl} Cambodia places!", flush=True)

if __name__ == "__main__":
    conn = connect()
    stage_nne_india(conn)
    stage_cambodia(conn)
    build_candidates(conn)
    eval_and_publish(conn, publish=("--publish" in sys.argv))
    conn.close()
