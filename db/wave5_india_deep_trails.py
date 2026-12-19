#!/usr/bin/env python3
r"""
Wave 5A: Deep India OSM Trail Discovery (North, Northeast, East, West/Central, South & Islands).

Extracts 4 previously untapped verified OpenStreetMap trail categories:
  1. Mountain/hill/fort/waterfall/root-bridge highway=steps, bridleway, via_ferrata & sac_scale=* ways (All India)
  2. Additional OSM trail route relations (hiking, foot, mountaineering, running, fitness_trail,
     horse, pilgrimage, piste, mountain mtb, and superroute rescue) (All India)
  3. Unpaved hill/forest/ridge tracks & unclassified/service approaches in East, West/Central India
     (WB, OD, JH, BR, CG, MH, MP, RJ, GJ) + Andaman & Nicobar Islands
  4. Hill-station & named-trail urban-mask rescue from public.osm_ways (All India)

Deduplicates strictly against public.trails (>=60% length within 35 m => rejected), computes
AWS Terrarium DEM elevation profiles, and publishes into public.trails with zero fabricated data.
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

BAD_SURFACE = {
    "asphalt", "paved", "concrete", "cobblestone", "paving_stones",
    "interlock", "sett", "metal", "tartan", "concrete:lanes", "concrete:plates",
}
BAD_NAME_RE = re.compile(
    r"\b(sidewalk|platform|metro|station|railway|rail|airport|mall|market|bazaar|"
    r"overpass|underpass|footbridge|subway|flyover|crusher|quarry|colony|residential|"
    r"residencial|bypass|cross\s+road|main\s+road|school|college|hospital|canteen|"
    r"hostel|layout|apartment|industrial|factory|highway|nh\s*\d+|sh\s*\d+|mdr\s*\d+|"
    r"street|bus\s+stand|junction|nagar|bank|post\s+office|police|parking|driveway|"
    r"service\s+lane|jogging|running\s+track|walkway|promenade|beach\s+road|marine\s+drive|"
    r"bicycle|biking|cycle|cycling|bike\s+lane|ward\b|sector\s*\d+)\b",
    re.I,
)
GOOD_TRAIL_NAME_RE = re.compile(
    r"\b(trail|trek|hike|hiking|peak|summit|pass|la\b|falls|waterfall|fort|gad\b|garh\b|"
    r"killa|durg|ridge|valley|camp|lake|tal\b|kund|hill|hills|ghat|point|view|viewpoint|"
    r"forest|jungle|nature|shola|estate|root\s+bridge|living\s+root|cave|caves|canyon|"
    r"gorge|glacier|meadow|bugyal|parikrama|yatra|sahyadri|parvata|betta|mala|malai|"
    r"konda|giri|dongar|shikhar|top|range|spur|sanctuary|reserve|ghatvaat)\b",
    re.I,
)
URBAN_RESCUE_NAME_RE = re.compile(
    r"\b(trail|trek|hike|hiking|peak|summit|pass|falls|waterfall|fort|gad\b|garh\b|killa|"
    r"durg|ridge|valley|lake|tal\b|hill\s+trail|ghat|viewpoint|sunset\s+point|sunrise\s+point|"
    r"nature\s+trail|forest\s+trail|root\s+bridge|cave|caves|bugyal|meadow|parikrama|yatra|"
    r"parvata|betta|malai|konda|giri|dongar|shikhar|ghatvaat|foot\s*trail)\b",
    re.I,
)
URBAN_BAD_SUFFIX_RE = re.compile(
    r"\b(road|rd|street|st|lane|marg|avenue|ave|highway|hwy|nagar|colony|cross|main|"
    r"bypass|flyover|bridge|canal|pipeline|circle|chowk|square|gate|enclave|vihar|puram)\b\.?\s*$",
    re.I,
)

def opl_unescape(s):
    return re.sub(r"%([0-9a-fA-F]+)%", lambda m: chr(int(m.group(1), 16)), s)

def clean_name(props):
    nm = (props.get("name:en") or props.get("name") or "").strip()
    if not nm or not re.match(r"^[\x20-\x7e\u00c0-\u024f]+$", nm):
        return ""
    return re.sub(r"\s+", " ", nm)[:140]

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
        if len(tiles) > 900:
            tiles.pop(next(iter(tiles)))
    a = tiles[t]
    return None if a is None else float(a[min(255, int((y - t[1]) * 256)), min(255, int((x - t[0]) * 256))])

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

def copy_rows(cur, table, rows):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    w.writerows(rows)
    buf.seek(0)
    cur.copy_expert(f"COPY {table} FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)

def load_steps_bridle(conn):
    pbf = f"{SCRATCH}/in-steps-bridle.osm.pbf"
    if not os.path.exists(pbf):
        raise FileNotFoundError(pbf)
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS w5_steps;")
    cur.execute("""
        CREATE UNLOGGED TABLE w5_steps (
            oid bigint, highway text, name text, sac text, surface text,
            good_name boolean, geom geometry(LineString, 4326)
        );
    """)
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "-a", "id", pbf], stdout=subprocess.PIPE, text=True)
    batch = []; kept = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line:
            continue
        f = json.loads(line)
        g = f.get("geometry")
        if not g or g.get("type") != "LineString" or len(g.get("coordinates", [])) < 2:
            continue
        p = f.get("properties", {})
        hw = (p.get("highway") or "").lower()
        sac = (p.get("sac_scale") or "").lower()
        if hw not in ("steps", "bridleway", "via_ferrata") and not sac:
            continue
        if p.get("indoor") in ("yes", "true") or p.get("tunnel") in ("yes", "building_passage"):
            continue
        if p.get("covered") == "yes" and hw == "steps":
            continue
        if p.get("conveying") or p.get("level") or p.get("layer") in ("-1", "-2", "-3"):
            continue
        if (p.get("foot") or "").lower() == "no":
            continue
        acc = (p.get("access") or "").lower()
        foot = (p.get("foot") or "").lower()
        if acc in ("private", "no") and foot not in ("yes", "permissive", "designated", "permit"):
            continue
        surf = (p.get("surface") or "").lower()
        if hw == "bridleway" and surf in BAD_SURFACE:
            continue
        nm = clean_name(p)
        if nm and BAD_NAME_RE.search(nm):
            continue
        gname = bool(nm and GOOD_TRAIL_NAME_RE.search(nm))
        # Reject tiny stair connectors unless explicitly named trail or sac_scale
        coords = g["coordinates"]
        # Quick length filter (> ~25m) to drop tiny building steps
        if not (gname or sac) and len(coords) == 2 and km_dist(coords[0], coords[1]) < 0.025:
            continue
        # Only India bbox
        lon, lat = coords[0][0], coords[0][1]
        if not (68.0 <= lon <= 97.6 and 6.5 <= lat <= 37.2):
            continue
        oid = abs(int(p.get("@id", 0) or 0))
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in coords) + ")"
        batch.append((oid, hw, nm, sac, surf, "t" if gname else "f", wkt))
        kept += 1
        if len(batch) >= 10000:
            copy_rows(cur, "w5_steps", batch); batch.clear()
    proc.wait()
    if batch:
        copy_rows(cur, "w5_steps", batch)
    cur.execute("CREATE INDEX ON w5_steps USING gist (geom);")
    conn.commit()
    print(f"[w5_steps] loaded {kept} candidate ways", flush=True)

def load_more_rels(conn):
    pbf = f"{SCRATCH}/in-more-rels.osm.pbf"
    if not os.path.exists(pbf):
        raise FileNotFoundError(pbf)
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS w5_rels;")
    cur.execute("""
        CREATE UNLOGGED TABLE w5_rels (
            rid bigint, name text, route text, network text,
            osm_desc text, wiki_hint text, geom geometry(MultiLineString, 4326)
        );
    """)
    way_geom = {}
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "-a", "id,type", pbf], stdout=subprocess.PIPE, text=True)
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line:
            continue
        f = json.loads(line)
        p = f.get("properties", {})
        g = f.get("geometry", {})
        if p.get("@type") == "way" and g.get("type") == "LineString" and len(g.get("coordinates", [])) >= 2:
            way_geom[int(p["@id"])] = g["coordinates"]
    proc.wait()

    res = subprocess.run(["osmium", "cat", "-t", "relation", "-f", "opl", pbf], capture_output=True, text=True, check=True)
    rel_meta = {}
    for line in res.stdout.splitlines():
        parts = line.split(" ")
        rid = int(parts[0][1:])
        tags = {}; way_ids = []; rel_ids = []
        for p in parts:
            if p.startswith("T"):
                for kv in p[1:].split(","):
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        tags[k] = opl_unescape(v)
            elif p.startswith("M"):
                for mem in p[1:].split(","):
                    if mem.startswith("w"):
                        way_ids.append(int(mem[1:].split("@")[0]))
                    elif mem.startswith("r"):
                        rel_ids.append(int(mem[1:].split("@")[0]))
        rel_meta[rid] = (tags, way_ids, rel_ids)

    def collect_ways(rid, seen=None):
        if seen is None:
            seen = set()
        if rid in seen or rid not in rel_meta or len(seen) > 80:
            return []
        seen.add(rid)
        _, wids, rids = rel_meta[rid]
        out = list(wids)
        for crid in rids:
            out.extend(collect_ways(crid, seen))
        return out

    OK_ROUTES = {"hiking", "foot", "mountaineering", "running", "fitness_trail", "horse", "pilgrimage", "piste", "mtb"}
    rows = []
    for rid, (tags, wids, rids) in rel_meta.items():
        route = (tags.get("route") or "").lower()
        rtype = (tags.get("type") or "").lower()
        if route not in OK_ROUTES and rtype != "superroute":
            continue
        if route == "mtb" and (tags.get("foot") or "").lower() == "no":
            continue
        if route == "mtb" and (tags.get("surface") or "").lower() in BAD_SURFACE:
            continue
        nm = (tags.get("name:en") or tags.get("name") or "").strip()
        nm = re.sub(r"\s+", " ", nm)[:140]
        if not nm or not re.match(r"^[\x20-\x7e\u00c0-\u024f]+$", nm):
            continue
        if BAD_NAME_RE.search(nm) and route != "mtb":
            continue
        # For mtb skip explicitly road cycling / urban names
        if route == "mtb" and re.search(r"\b(highway|nh\d+|sh\d+|city\s+ride|commute|urban|bmx|pumptrack|street)\b", nm, re.I):
            continue
        all_wids = wids if rtype != "superroute" else collect_ways(rid)
        lines = [way_geom[wid] for wid in dict.fromkeys(all_wids) if wid in way_geom]
        if not lines:
            continue
        # Quick India check
        lon0, lat0 = lines[0][0][0], lines[0][0][1]
        if not (68.0 <= lon0 <= 97.6 and 6.5 <= lat0 <= 37.2):
            continue
        wkt = "SRID=4326;MULTILINESTRING(" + ",".join(
            "(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in l) + ")" for l in lines
        ) + ")"
        desc_parts = []
        if tags.get("description"):
            desc_parts.append(tags["description"][:260])
        if tags.get("from") and tags.get("to"):
            desc_parts.append(f"Route: {tags['from']} to {tags['to']}" + (f" via {tags['via']}" if tags.get("via") else "") + ".")
        if tags.get("note") and not desc_parts:
            desc_parts.append(tags["note"][:200])
        wh = ""
        if tags.get("wikipedia", "").startswith("en:"):
            wh = tags["wikipedia"][3:120]
        elif tags.get("wikipedia"):
            wh = tags["wikipedia"][:120]
        rows.append((rid, nm, route or rtype, tags.get("network", ""), " ".join(desc_parts)[:360], wh, wkt))

    for i in range(0, len(rows), 200):
        cur.executemany("INSERT INTO w5_rels VALUES (%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s))", rows[i:i+200])
    cur.execute("CREATE INDEX ON w5_rels USING gist (geom);")
    conn.commit()
    print(f"[w5_rels] loaded {len(rows)} relations with geometry", flush=True)

def load_mid_nature_and_ways(conn):
    cur = conn.cursor()
    # 1. Load mid-nature forest/scrub/heath/grassland polygons for East/West/Central India
    nat_pbf = f"{SCRATCH}/mid-nature.osm.pbf"
    cur.execute("DROP TABLE IF EXISTS w5_nature;")
    cur.execute("CREATE UNLOGGED TABLE w5_nature (geom geometry(Geometry, 4326));")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "--geometry-types=polygon", nat_pbf], stdout=subprocess.PIPE, text=True)
    batch = []; nat_n = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line:
            continue
        try:
            f = json.loads(line)
            g = f.get("geometry")
            if not g or g.get("type") not in ("Polygon", "MultiPolygon"):
                continue
            batch.append((json.dumps(g),))
            nat_n += 1
            if len(batch) >= 2000:
                cur.executemany("INSERT INTO w5_nature SELECT st_setsrid(st_geomfromgeojson(%s),4326)", batch)
                batch.clear()
        except Exception:
            continue
    proc.wait()
    if batch:
        cur.executemany("INSERT INTO w5_nature SELECT st_setsrid(st_geomfromgeojson(%s),4326)", batch)
    cur.execute("CREATE INDEX ON w5_nature USING gist (geom);")
    conn.commit()
    print(f"[w5_nature] loaded {nat_n} nature/forest polygons", flush=True)

    # 2. Load mid-unclass-raw + andaman-ways
    cur.execute("DROP TABLE IF EXISTS w5_deep_ways;")
    cur.execute("""
        CREATE UNLOGGED TABLE w5_deep_ways (
            src text, oid bigint, highway text, name text, sac text, surface text,
            trail_named boolean, geom geometry(LineString, 4326)
        );
    """)
    for src, pbf, allow_hw in [
        ("andaman", f"{SCRATCH}/andaman-ways.osm.pbf", {"path", "footway", "track", "unclassified", "service", "steps", "bridleway", "via_ferrata"}),
        ("mid_unclass", f"{SCRATCH}/mid-unclass-raw.osm.pbf", {"unclassified", "service"}),
    ]:
        if not os.path.exists(pbf):
            continue
        proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "-a", "id", pbf], stdout=subprocess.PIPE, text=True)
        batch = []; kept = 0
        for line in proc.stdout:
            line = line.strip().lstrip("\x1e")
            if not line:
                continue
            f = json.loads(line)
            g = f.get("geometry")
            if not g or g.get("type") != "LineString" or len(g.get("coordinates", [])) < 2:
                continue
            p = f.get("properties", {})
            hw = (p.get("highway") or "").lower()
            if hw not in allow_hw:
                continue
            surf = (p.get("surface") or "").lower()
            if surf in BAD_SURFACE and hw not in ("steps", "via_ferrata"):
                continue
            if hw == "footway" and p.get("footway"):
                continue
            if src == "mid_unclass" and hw == "service":
                svc = (p.get("service") or "").lower()
                if svc in ("driveway", "parking_aisle", "alley", "emergency_access", "drive-through"):
                    continue
                # For mid-india unclassified/service, require explicit unpaved surface OR trail name OR sac_scale
                if not (surf in ("unpaved", "dirt", "earth", "gravel", "ground", "rock", "mud", "sand", "grass", "compacted", "fine_gravel", "pebblestone", "stone") or GOOD_TRAIL_NAME_RE.search(clean_name(p)) or p.get("sac_scale")):
                    continue
            acc = (p.get("access") or "").lower(); foot = (p.get("foot") or "").lower()
            if acc in ("private", "no") and foot not in ("yes", "permissive", "designated", "permit"):
                continue
            if foot == "no" or (p.get("bicycle") or "").lower() == "designated" or p.get("indoor") or p.get("tunnel"):
                continue
            nm = clean_name(p)
            if nm and BAD_NAME_RE.search(nm):
                continue
            tnamed = bool(nm and GOOD_TRAIL_NAME_RE.search(nm))
            oid = abs(int(p.get("@id", 0) or 0))
            wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in g["coordinates"]) + ")"
            batch.append((src, oid, hw, nm, (p.get("sac_scale") or "").lower(), surf, "t" if tnamed else "f", wkt))
            kept += 1
            if len(batch) >= 10000:
                copy_rows(cur, "w5_deep_ways", batch); batch.clear()
        proc.wait()
        if batch:
            copy_rows(cur, "w5_deep_ways", batch)
        print(f"[w5_deep_ways] {src}: loaded {kept} ways", flush=True)
    cur.execute("CREATE INDEX ON w5_deep_ways USING gist (geom);")
    conn.commit()

def build_candidates_sql(conn):
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")
    # Prepare simplified parks index table for fast checks
    cur.execute(r"""
        DROP TABLE IF EXISTS w5_parks_sub;
        CREATE UNLOGGED TABLE w5_parks_sub AS
        SELECT name, st_subdivide(st_makevalid(st_simplify(geom, 0.0008)), 256) AS geom
        FROM parks WHERE country = 'India';
        CREATE INDEX ON w5_parks_sub USING gist (geom);

        -- 1. Relations candidates (hiking/foot/mountaineering/running/fitness_trail/horse/pilgrimage/piste/mtb)
        DROP TABLE IF EXISTS w5_cand_rels;
        CREATE UNLOGGED TABLE w5_cand_rels AS
        WITH s AS (
            SELECT r.rid, r.name, r.route, r.network, r.osm_desc,
                   st_multi(st_linemerge(r.geom)) AS geom,
                   (st_length(r.geom::geography)/1000.0)::real AS km,
                   st_pointonsurface(r.geom) AS pt
            FROM w5_rels r
        ),
        st AS (
            SELECT s.*,
                   coalesce(
                     (SELECT CASE sm.iso WHEN 'IN-AN' THEN 'Andaman and Nicobar' WHEN 'IN-JK' THEN 'Jammu and Kashmir' ELSE sm.name END
                      FROM osm_state sm WHERE st_intersects(sm.geom, s.pt) LIMIT 1),
                     CASE WHEN st_x(s.pt) BETWEEN 91.5 AND 97.6 AND st_y(s.pt) BETWEEN 26.6 AND 29.6 THEN 'Arunachal Pradesh'
                          WHEN st_x(s.pt) BETWEEN 92.0 AND 94.5 AND st_y(s.pt) BETWEEN 6.5 AND 14.0 THEN 'Andaman and Nicobar'
                          ELSE NULL END
                   ) AS collection,
                   EXISTS (SELECT 1 FROM w5_parks_sub pk WHERE st_intersects(pk.geom, s.pt)) AS in_park,
                   EXISTS (SELECT 1 FROM osm_urban u WHERE st_intersects(u.geom, s.pt)) AS in_urban
            FROM s
        )
        SELECT 'rel'::text AS src,
               'osm hiking route'::text AS kind,
               name, collection, geom, km, in_park,
               (route <> 'mtb') AS explicit_trail,
               (route = 'mtb') AS is_mtb,
               CASE WHEN osm_desc <> '' THEN osm_desc || ' (OSM ' || route || ' route).'
                    ELSE 'Official OpenStreetMap ' || route || ' route' || CASE WHEN network <> '' THEN ' (' || network || ').' ELSE '.' END
               END AS descr
        FROM st
        WHERE collection IS NOT NULL
          AND km >= 0.8 AND km <= 300
          AND NOT (in_urban AND route IN ('foot','running','fitness_trail') AND name !~* '\m(trail|trek|hike|peak|fort|hill|lake|forest|nature|parikrama|yatra|ghat|falls|valley|ridge|pass)\M');
        CREATE INDEX ON w5_cand_rels USING gist (geom);

        -- 2. Steps / bridleways / via_ferrata / sac_scale clustered routes
        DROP TABLE IF EXISTS w5_steps_keep, w5_steps_cl, w5_cand_steps;
        CREATE UNLOGGED TABLE w5_steps_keep AS
        SELECT w.*, st_lineinterpolatepoint(w.geom, 0.5) AS pt,
               EXISTS (SELECT 1 FROM w5_parks_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5))) AS in_park,
               EXISTS (SELECT 1 FROM osm_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5))) AS in_urban
        FROM w5_steps w;
        CREATE INDEX ON w5_steps_keep USING gist (geom);

        -- Keep non-urban steps/bridleway/sac_scale OR urban only if explicitly trail-named or inside a park
        DELETE FROM w5_steps_keep WHERE in_urban AND NOT (good_name OR in_park OR sac <> '');

        CREATE UNLOGGED TABLE w5_steps_cl AS
        SELECT st_clusterdbscan(geom, 0.00025, 1) OVER () AS cid, *
        FROM w5_steps_keep;

        CREATE UNLOGGED TABLE w5_cand_steps AS
        WITH g AS (
            SELECT cid,
                   st_multi(st_linemerge(st_union(geom))) AS geom,
                   coalesce(
                     (array_agg(name ORDER BY length(name) DESC) FILTER (WHERE good_name AND name <> ''))[1],
                     (array_agg(name ORDER BY length(name) DESC) FILTER (WHERE name <> ''))[1],
                     ''
                   ) AS name,
                   bool_or(good_name) AS good_name,
                   bool_or(sac <> '') AS has_sac,
                   bool_or(in_park) AS in_park,
                   (array_agg(highway ORDER BY (highway='via_ferrata') DESC, (highway='bridleway') DESC))[1] AS top_hw,
                   (array_agg(sac) FILTER (WHERE sac <> ''))[1] AS sac
            FROM w5_steps_cl GROUP BY cid
        ),
        m AS (
            SELECT g.*, (st_length(g.geom::geography)/1000.0)::real AS km, st_pointonsurface(g.geom) AS pt
            FROM g
        )
        SELECT 'steps'::text AS src,
               CASE WHEN good_name OR has_sac OR top_hw = 'via_ferrata' THEN 'trail'::text ELSE 'osm footpath'::text END AS kind,
               name,
               coalesce(
                 (SELECT CASE sm.iso WHEN 'IN-AN' THEN 'Andaman and Nicobar' WHEN 'IN-JK' THEN 'Jammu and Kashmir' ELSE sm.name END
                  FROM osm_state sm WHERE st_intersects(sm.geom, m.pt) LIMIT 1),
                 CASE WHEN st_x(m.pt) BETWEEN 91.5 AND 97.6 AND st_y(m.pt) BETWEEN 26.6 AND 29.6 THEN 'Arunachal Pradesh'
                      WHEN st_x(m.pt) BETWEEN 92.0 AND 94.5 AND st_y(m.pt) BETWEEN 6.5 AND 14.0 THEN 'Andaman and Nicobar'
                      ELSE NULL END
               ) AS collection,
               geom, km, in_park,
               (good_name OR has_sac OR top_hw = 'via_ferrata') AS explicit_trail,
               false AS is_mtb,
               CASE WHEN top_hw = 'bridleway' THEN 'Mountain/forest bridleway mapped by OpenStreetMap contributors.'
                    WHEN top_hw = 'via_ferrata' THEN 'Via ferrata climbing route mapped by OpenStreetMap contributors.'
                    WHEN sac <> '' THEN 'Mountain trail (' || sac || ') mapped by OpenStreetMap contributors.'
                    ELSE 'Hill/forest stairway trail mapped by OpenStreetMap contributors.'
               END AS descr
        FROM m
        WHERE km >= 0.35 AND km <= 45;
        DELETE FROM w5_cand_steps WHERE collection IS NULL;
        CREATE INDEX ON w5_cand_steps USING gist (geom);

        -- 3. Deep ways (Andaman + mid-india unpaved unclassified/service in nature/parks)
        DROP TABLE IF EXISTS w5_deep_keep, w5_deep_cl, w5_cand_deep;
        CREATE UNLOGGED TABLE w5_deep_keep AS
        SELECT w.*, st_lineinterpolatepoint(w.geom, 0.5) AS pt,
               EXISTS (SELECT 1 FROM w5_parks_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5))) AS in_park,
               EXISTS (SELECT 1 FROM w5_nature nt WHERE st_intersects(nt.geom, st_lineinterpolatepoint(w.geom, 0.5))) AS in_nat,
               EXISTS (SELECT 1 FROM osm_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5))) AS in_urban
        FROM w5_deep_ways w;
        CREATE INDEX ON w5_deep_keep USING gist (geom);

        DELETE FROM w5_deep_keep
        WHERE (in_urban AND NOT (trail_named OR in_park OR src = 'andaman'))
           OR (src = 'mid_unclass' AND NOT (in_park OR in_nat OR trail_named OR sac <> ''));

        CREATE UNLOGGED TABLE w5_deep_cl AS
        SELECT st_clusterdbscan(geom, 0.00025, 1) OVER (PARTITION BY src) AS cid, *
        FROM w5_deep_keep;

        CREATE UNLOGGED TABLE w5_cand_deep AS
        WITH g AS (
            SELECT src, cid,
                   st_multi(st_linemerge(st_union(geom))) AS geom,
                   coalesce(
                     (array_agg(name ORDER BY length(name) DESC) FILTER (WHERE trail_named AND name <> ''))[1],
                     (array_agg(name ORDER BY length(name) DESC) FILTER (WHERE name <> ''))[1],
                     ''
                   ) AS name,
                   bool_or(trail_named) AS trail_named,
                   bool_or(sac <> '') AS has_sac,
                   bool_or(in_park) AS in_park,
                   bool_or(in_nat) AS in_nat,
                   (array_agg(highway))[1] AS top_hw
            FROM w5_deep_cl GROUP BY src, cid
        ),
        m AS (
            SELECT g.*, (st_length(g.geom::geography)/1000.0)::real AS km, st_pointonsurface(g.geom) AS pt
            FROM g
        )
        SELECT src,
               CASE WHEN src = 'andaman' AND top_hw IN ('path','footway','steps','bridleway') THEN 'osm footpath'::text
                    WHEN trail_named OR has_sac THEN 'trail'::text
                    ELSE 'forest track'::text END AS kind,
               name,
               coalesce(
                 (SELECT CASE sm.iso WHEN 'IN-AN' THEN 'Andaman and Nicobar' WHEN 'IN-JK' THEN 'Jammu and Kashmir' ELSE sm.name END
                  FROM osm_state sm WHERE st_intersects(sm.geom, m.pt) LIMIT 1),
                 CASE WHEN st_x(m.pt) BETWEEN 92.0 AND 94.5 AND st_y(m.pt) BETWEEN 6.5 AND 14.0 THEN 'Andaman and Nicobar'
                      WHEN st_x(m.pt) BETWEEN 91.5 AND 97.6 AND st_y(m.pt) BETWEEN 26.6 AND 29.6 THEN 'Arunachal Pradesh'
                      ELSE NULL END
               ) AS collection,
               geom, km, (in_park OR in_nat) AS in_park,
               (trail_named OR has_sac) AS explicit_trail,
               false AS is_mtb,
               CASE WHEN src = 'andaman' THEN 'Island forest/hill trail mapped by OpenStreetMap contributors.'
                    ELSE 'Unpaved forest/hill approach track mapped by OpenStreetMap contributors.'
               END AS descr
        FROM m
        WHERE km >= (CASE WHEN src = 'andaman' THEN 0.3 ELSE 0.8 END) AND km <= 40;
        DELETE FROM w5_cand_deep WHERE collection IS NULL;
        CREATE INDEX ON w5_cand_deep USING gist (geom);

        -- 4. Urban-mask rescue from public.osm_ways (only explicitly trail-named ways!)
        DROP TABLE IF EXISTS w5_urban_keep, w5_urban_cl, w5_cand_urban;
        CREATE UNLOGGED TABLE w5_urban_keep AS
        SELECT w.oid, w.highway, w.name, w.geom,
               EXISTS (SELECT 1 FROM w5_parks_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5))) AS in_park
        FROM osm_ways w
        WHERE w.highway IN ('path','footway','track','steps','bridleway')
          AND w.name IS NOT NULL AND w.name <> ''
          AND w.name ~* '\m(trail|trek|hike|hiking|peak|summit|pass|falls|waterfall|fort|gad|garh|killa|durg|ridge|valley|lake|tal|hill\s+trail|ghat|viewpoint|sunset\s+point|sunrise\s+point|nature\s+trail|forest\s+trail|root\s+bridge|cave|caves|bugyal|meadow|parikrama|yatra|parvata|betta|malai|konda|giri|dongar|shikhar|ghatvaat|foot\s*trail)\M'
          AND w.name !~* '\m(road|rd|street|st|lane|marg|avenue|ave|highway|hwy|nagar|colony|cross|main|bypass|flyover|bridge|canal|pipeline|circle|chowk|square|gate|enclave|vihar|puram|sidewalk|metro|station|mall|market|bazaar|school|college|hospital|apartment|parking|bike|biking|cycle|cycling|mtb|bicycle|jogging)\M\.?\s*$'
          AND EXISTS (SELECT 1 FROM osm_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)));
        CREATE INDEX ON w5_urban_keep USING gist (geom);

        CREATE UNLOGGED TABLE w5_urban_cl AS
        SELECT name, st_clusterdbscan(geom, 0.0003, 1) OVER (PARTITION BY lower(name)) AS cid, geom, in_park
        FROM w5_urban_keep;

        CREATE UNLOGGED TABLE w5_cand_urban AS
        WITH g AS (
            SELECT lower(name) AS ln, cid,
                   (array_agg(name ORDER BY length(name) DESC))[1] AS name,
                   st_multi(st_linemerge(st_union(geom))) AS geom,
                   bool_or(in_park) AS in_park
            FROM w5_urban_cl GROUP BY lower(name), cid
        ),
        m AS (
            SELECT g.*, (st_length(g.geom::geography)/1000.0)::real AS km, st_pointonsurface(g.geom) AS pt
            FROM g
        )
        SELECT 'urban_rescue'::text AS src,
               'trail'::text AS kind,
               name,
               (SELECT CASE sm.iso WHEN 'IN-AN' THEN 'Andaman and Nicobar' WHEN 'IN-JK' THEN 'Jammu and Kashmir' ELSE sm.name END
                FROM osm_state sm WHERE st_intersects(sm.geom, m.pt) LIMIT 1) AS collection,
               geom, km, in_park, true AS explicit_trail, false AS is_mtb,
               'Named hill/nature trail mapped by OpenStreetMap contributors.'::text AS descr
        FROM m
        WHERE km >= 0.35 AND km <= 40;
        DELETE FROM w5_cand_urban WHERE collection IS NULL;
        CREATE INDEX ON w5_cand_urban USING gist (geom);

        -- Combine all candidates into w5_all
        DROP TABLE IF EXISTS w5_all;
        CREATE UNLOGGED TABLE w5_all AS
        SELECT row_number() OVER () AS cid, * FROM (
            SELECT src, kind, name, collection, geom, km, in_park, explicit_trail, is_mtb, descr FROM w5_cand_rels
            UNION ALL
            SELECT src, kind, name, collection, geom, km, in_park, explicit_trail, is_mtb, descr FROM w5_cand_steps
            UNION ALL
            SELECT src, kind, name, collection, geom, km, in_park, explicit_trail, is_mtb, descr FROM w5_cand_deep
            UNION ALL
            SELECT src, kind, name, collection, geom, km, in_park, explicit_trail, is_mtb, descr FROM w5_cand_urban
        ) u;
        CREATE INDEX ON w5_all USING gist (geom);
        ANALYZE w5_all;
    """)
    conn.commit()
    cur.execute("SELECT src, count(*), round(sum(km)::numeric,1) FROM w5_all GROUP BY 1 ORDER BY 2 DESC")
    print("[w5_all] raw candidates before dedup & DEM:", cur.fetchall(), flush=True)

    # Deduplicate against existing public.trails using fast sampled-point overlap
    # (reject if >= 7/11 (~64%) points along the trail lie within ~40m of existing India trails)
    cur.execute("""
        SET work_mem = '512MB';
        DROP TABLE IF EXISTS w5_pts, w5_dup_ids, w5_dedup;
        CREATE UNLOGGED TABLE w5_pts AS
        SELECT a.cid, n, st_lineinterpolatepoint(st_geometryn(a.geom, 1), least(1.0, greatest(0.0, n / 10.0))) AS pt
        FROM w5_all a, generate_series(0, 10) n;
        CREATE INDEX ON w5_pts USING gist (pt);

        CREATE UNLOGGED TABLE w5_dup_ids AS
        SELECT p.cid
        FROM w5_pts p
        WHERE EXISTS (
            SELECT 1 FROM trails t
            WHERE t.country = 'India'
              AND st_dwithin(t.geom, p.pt, 0.00038)
        )
        GROUP BY p.cid
        HAVING count(*) >= 7;

        -- Also skip exact-same-name relation duplicates if overlapping within 200m
        INSERT INTO w5_dup_ids
        SELECT DISTINCT a.cid
        FROM w5_all a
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
                 (SELECT adm.name FROM osm_adm adm WHERE st_intersects(adm.geom, st_pointonsurface(a.geom)) ORDER BY st_area(adm.geom) LIMIT 1),
                 a.collection
               ) AS region,
               st_asgeojson(a.geom)::text AS gj
        FROM w5_all a
        WHERE a.cid NOT IN (SELECT cid FROM w5_dup_ids);
    """)
    conn.commit()
    cur.execute("SELECT src, count(*), round(sum(km)::numeric,1) FROM w5_dedup GROUP BY 1 ORDER BY 2 DESC")
    print("[w5_dedup] after dedup against public.trails:", cur.fetchall(), flush=True)

def dem_filter_and_publish(conn):
    cur = conn.cursor()
    cur.execute("SELECT cid, src, kind, name, collection, region, km, in_park, explicit_trail, is_mtb, descr, gj FROM w5_dedup")
    rows = cur.fetchall()
    print(f"[DEM] Processing {len(rows)} deduplicated candidates...", flush=True)

    # Collect required DEM tiles
    needed = set()
    parsed = []
    for r in rows:
        cid, src, kind, name, coll, reg, km_val, in_park, exp_tr, is_mtb, descr, gj = r
        g = json.loads(gj)
        parts = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
        pts = []
        for p in parts:
            if len(p) >= 2:
                pts.append(resample(p, max(0.08, km_val / 100.0)))
        for p in pts:
            for c in p[::max(1, len(p) // 15)]:
                x, y = txy(c[0], c[1])
                needed.add((int(x), int(y)))
        parsed.append((cid, src, kind, name, coll, reg, km_val, in_park, exp_tr, is_mtb, descr, parts, pts))

    missing = [t for t in needed if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
    print(f"[DEM] Tiles needed={len(needed)}, downloading missing={len(missing)}...", flush=True)
    if missing:
        with ThreadPoolExecutor(12) as ex:
            list(ex.map(fetch_tile, missing))

    # Compute elevation profiles & apply terrain gates
    accepted = []
    dropped_flat = 0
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
            # Smoothed gain/descent
            gain = 0.0; desc = 0.0; last = eles[0]
            for e in eles[1:]:
                diff = e - last
                if abs(diff) >= 6:
                    if diff > 0:
                        gain += diff
                    else:
                        desc += -diff
                    last = e
            min_e = int(round(min(eles))); max_e = int(round(max(eles)))
            gain_i = int(round(gain)); desc_i = int(round(desc))
        else:
            min_e = max_e = gain_i = desc_i = 0

        # Downsample profile to <=80 pts
        if len(prof) > 80:
            step = len(prof) / 80.0
            prof = [prof[int(i * step)] for i in range(79)] + [prof[-1]]

        # Apply strict terrain gates (no flat urban stairs or plain farm roads!)
        if src == "rel":
            if is_mtb and not (gain_i >= 150 or in_park or max_e >= 900):
                dropped_flat += 1; continue
        elif src == "steps":
            if not (exp_tr or (km_val >= 0.4 and gain_i >= 80) or (in_park and km_val >= 0.35 and gain_i >= 40) or (max_e >= 800 and gain_i >= 60)):
                dropped_flat += 1; continue
        elif src == "mid_unclass":
            if not ((gain_i >= 100 and km_val >= 0.8) or (in_park and gain_i >= 40) or exp_tr):
                dropped_flat += 1; continue
        elif src == "andaman":
            if not (in_park or exp_tr or gain_i >= 25 or km_val >= 0.5):
                dropped_flat += 1; continue
        elif src == "urban_rescue":
            if not (exp_tr or (gain_i >= 80 and max_e >= 500)):
                dropped_flat += 1; continue

        # Route type (loop vs out-and-back / point-to-point)
        p0 = parts[0][0]; p1 = parts[-1][-1]
        end_d = km_dist(p0, p1)
        rtype = "Loop" if end_d < max(0.3, km_val * 0.12) else "Point to point"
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

        # Clean fallback naming (keeps named=false honest!)
        if not name:
            loc = reg or coll
            if kind == "osm hiking route":
                name = f"Trail in {loc}"
            elif src == "steps":
                name = f"Path near {loc}"
            elif src == "andaman":
                name = f"Path near {loc}"
            else:
                name = f"Forest track near {loc}"

        wkt = "SRID=4326;MULTILINESTRING(" + ",".join(
            "(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in p) + ")" for p in parts if len(p) >= 2
        ) + ")"
        accepted.append((
            name, descr, kind, cls, round(float(km_val), 2), "India", coll, reg, wkt,
            gain_i, desc_i, min_e, max_e, json.dumps(prof), diff_lbl, est_h, rtype
        ))

    print(f"[DEM] Accepted={len(accepted)}, dropped_flat={dropped_flat}", flush=True)
    if len(accepted) > 25000:
        print("ERROR: too many candidates (>25000) - aborting insert for safety!", file=sys.stderr)
        sys.exit(2)

    cur.executemany("""
        INSERT INTO trails (
            name, description, kind, class, length_km, country, collection, region, geom,
            gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
    """, accepted)
    conn.commit()
    print(f"[PUBLISH] Inserted {len(accepted)} new verified India trails!", flush=True)

    # Breakdown
    from collections import Counter
    by_state = Counter(a[6] for a in accepted)
    by_kind = Counter(a[2] for a in accepted)
    print("By kind:", by_kind.most_common())
    print("By state (top 20):", by_state.most_common(20))

    # Cleanup temp tables
    for t in ("w5_steps","w5_rels","w5_nature","w5_deep_ways","w5_parks_sub",
              "w5_cand_rels","w5_steps_keep","w5_steps_cl","w5_cand_steps",
              "w5_deep_keep","w5_deep_cl","w5_cand_deep","w5_urban_keep",
              "w5_urban_cl","w5_cand_urban","w5_all","w5_pts","w5_dup_ids","w5_dedup"):
        cur.execute(f"DROP TABLE IF EXISTS {t};")
    conn.commit()

def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    load_steps_bridle(conn)
    load_more_rels(conn)
    load_mid_nature_and_ways(conn)
    build_candidates_sql(conn)
    dem_filter_and_publish(conn)
    conn.close()

if __name__ == "__main__":
    main()
