#!/usr/bin/env python3
"""
Wave 4 Trail Expansion:
  1. Official OSM hiking/foot/mountaineering relations across ALL 5 countries
     (Maharashtra/Sahyadris Epic Sahyadri Trail + rest of India, Sri Lanka Pekoe Trail 22 stages,
      Nepal official Himalayan trek relations, Bhutan official Trans-Bhutan / Druk Path relations)
  2. Rescued dropped footpaths from osm_ways (access=no+foot=yes, mtb:scale, rural unpaved footways)
     in remaining India states, Sri Lanka, Nepal, and Bhutan
  3. High-signal forest/hill/mountain highway=track routes in Maharashtra Sahyadris,
     Central/West/East India hills (Satpura, Aravalli, Eastern Ghats Odisha, Gir), and Sri Lanka hill country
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

BAD_SURFACE = {"asphalt","paved","concrete","cobblestone","paving_stones","interlock","sett","metal","tartan"}
BAD_NAME_RE = re.compile(
    r"\b(bike|biking|cycle|cycling|mtb|bicycle|sidewalk|platform|crusher|quarry|colony|residential|residencial|bypass|cross\s+road|main\s+road|school|college|hospital|canteen|hostel|layout|apartment|industrial|factory|highway|nh\d+|sh\d+|mdr\d+|street|streets|darshan|marine\s+drive|walkway|jogging|walking\s+track|bus\s+stand|railway|junction|nagar|bazaar|market|bank|post\s+office|police)\b",
    re.I,
)
TRAIL_NAME_RE = re.compile(
    r"(trail|trek|hike|peak|pass|la\b|falls|waterfall|fort|gad\b|garh\b|killa|ridge|valley|camp|lake|hill|ghat|point|view|forest|jungle|nature|shola|estate|pekoe|sahyadri|knuckles|horton|ella)",
    re.I,
)

def opl_unescape(s):
    return re.sub(r"%([0-9a-fA-F]+)%", lambda m: chr(int(m.group(1), 16)), s)

def clean_name(props):
    nm = (props.get("name:en") or props.get("name") or "").strip()
    return nm if nm and re.match(r"^[\x20-\x7e\u00c0-\u024f]+$", nm) else ""

def txy(lon, lat):
    return (lon + 180) / 360 * N, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * N

def fetch(t):
    p = os.path.join(CACHE, f"{t[0]}_{t[1]}.png")
    if not os.path.exists(p):
        for _ in range(4):
            try:
                d = urllib.request.urlopen(f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{t[0]}/{t[1]}.png", timeout=30).read()
                open(p, "wb").write(d); break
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
        if len(tiles) > 800: tiles.pop(next(iter(tiles)))
    a = tiles[t]
    return None if a is None else float(a[min(255, int((y - t[1]) * 256)), min(255, int((x - t[0]) * 256))])

def km(a, b):
    return math.hypot((a[0] - b[0]) * 111.32 * math.cos(math.radians(a[1])), (a[1] - b[1]) * 110.57)

def resample(part, step):
    out = [part[0]]
    for a, b in zip(part, part[1:]):
        d = km(a, b)
        if d == 0: continue
        n = max(1, int(d / step))
        for k in range(1, n + 1):
            out.append((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n))
    return out

def load_all_relations(conn):
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS w4_rels;")
    cur.execute("""
        CREATE UNLOGGED TABLE w4_rels (
            country text, rid bigint, name text, route text, network text,
            osm_desc text, wiki_hint text, geom geometry(MultiLineString, 4326)
        );
    """)
    rel_sources = [
        ("India", f"{SCRATCH}/in-all-rels.osm.pbf"),
        ("Sri Lanka", f"{SCRATCH}/sl-rels.osm.pbf"),
        ("Nepal", f"{SCRATCH}/np-rels.osm.pbf"),
        ("Bhutan", f"{SCRATCH}/bt-rels.osm.pbf"),
    ]
    total = 0
    for country, pbf in rel_sources:
        if not os.path.exists(pbf): continue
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
        rows = []
        for line in res.stdout.splitlines():
            parts = line.split(" ")
            rid = int(parts[0][1:])
            tags = {}; ways = []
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
            route = tags.get("route", "")
            if route not in ("hiking", "foot", "mountaineering"): continue
            nm = (tags.get("name:en") or tags.get("name") or "").strip()
            if not nm or not re.match(r"^[\x20-\x7e\u00c0-\u024f]+$", nm) or BAD_NAME_RE.search(nm): continue
            lines = [way_geom[wid] for wid in ways if wid in way_geom]
            if not lines: continue
            wkt = "SRID=4326;MULTILINESTRING(" + ",".join(
                "(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in l) + ")" for l in lines
            ) + ")"
            desc = (tags.get("description") or tags.get("note") or "")[:300]
            wh = (tags.get("wikipedia") or "").replace("en:", "")[:120]
            rows.append((country, rid, nm, route, tags.get("network", ""), desc, wh, wkt))
        cur.executemany("INSERT INTO w4_rels VALUES (%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s))", rows)
        print(f"  {country} relations with geometry: {len(rows)}", flush=True)
        total += len(rows)
    cur.execute("CREATE INDEX ON w4_rels USING gist (geom);")
    conn.commit()
    print(f"Total w4_rels loaded: {total}", flush=True)

def load_sahyadri_and_sl_tracks(conn):
    """Extract Maharashtra Sahyadris / Central-West-East India + Sri Lanka hill tracks."""
    print("Extracting Maharashtra/Central/East India + Sri Lanka tracks...", flush=True)
    # Sahyadris + Western/Central/Eastern India bbox (excluding South India already done & N/NE already done):
    # MH/GJ/MP/RJ/OD/CG/JH/WB-south: lon 68.5..88.0, lat 15.6..28.7
    subprocess.run(["osmium", "extract", "--overwrite", "-b", "68.5,15.6,88.0,28.7",
                    "/home/piyushmishra/photo-roads/osrm/india-latest.osm.pbf",
                    "-o", f"{SCRATCH}/mid-india.osm.pbf"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["osmium", "tags-filter", "--overwrite", f"{SCRATCH}/mid-india.osm.pbf",
                    "w/highway=track", "-o", f"{SCRATCH}/mid-tracks.osm.pbf"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["osmium", "tags-filter", "--overwrite", "/home/piyushmishra/photo-roads/osrm-sl/sri-lanka-latest.osm.pbf",
                    "w/highway=track", "-o", f"{SCRATCH}/sl-tracks.osm.pbf"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS w4_tracks;")
    cur.execute("""
        CREATE UNLOGGED TABLE w4_tracks (
            country text, oid bigint, name text, tracktype text, surface text, sac text,
            trail_named boolean, geom geometry(LineString, 4326)
        );
    """)
    for country, pbf in [("India", f"{SCRATCH}/mid-tracks.osm.pbf"), ("Sri Lanka", f"{SCRATCH}/sl-tracks.osm.pbf")]:
        proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "-a", "id", pbf], stdout=subprocess.PIPE, text=True)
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
            tt = (p.get("tracktype") or "").lower(); sac = (p.get("sac_scale") or "").lower()
            tnamed = bool(nm and TRAIL_NAME_RE.search(nm))
            if tt == "grade1" and not (tnamed or sac): continue
            oid = abs(int(p.get("@id", 0) or 0))
            wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in g["coordinates"]) + ")"
            w.writerow([country, oid, nm, tt, surf, sac, "t" if tnamed else "f", wkt]); kept += 1
            if kept % 10000 == 0:
                buf.seek(0); cur.copy_expert("COPY w4_tracks FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
                buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
        proc.wait()
        if buf.tell():
            buf.seek(0); cur.copy_expert("COPY w4_tracks FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
        print(f"  {country} w4_tracks: {kept} unpaved ways", flush=True)
    cur.execute("CREATE INDEX ON w4_tracks USING gist (geom);")
    conn.commit()

def build_and_publish(conn):
    cur = conn.cursor()
    cur.execute("""
        SET work_mem = '512MB';

        -- 1. Official relations not yet in trails (all 5 countries!)
        DROP TABLE IF EXISTS w4_cand_rels;
        CREATE UNLOGGED TABLE w4_cand_rels AS
        WITH s AS (
            SELECT r.country, r.rid, r.name, r.route, r.network, r.osm_desc,
                   st_multi(st_linemerge(r.geom)) AS geom,
                   (st_length(r.geom::geography)/1000)::real AS km,
                   CASE WHEN r.country <> 'India' THEN r.country
                        ELSE (SELECT CASE st.iso WHEN 'IN-AN' THEN 'Andaman and Nicobar' WHEN 'IN-JK' THEN 'Jammu and Kashmir' ELSE st.name END
                              FROM osm_state st WHERE st_intersects(st.geom, st_pointonsurface(r.geom)) LIMIT 1)
                   END AS collection
            FROM w4_rels r
        )
        SELECT country, 'rel'::text AS src, 'osm hiking route'::text AS kind,
               name, collection, geom, km, true AS in_park, true AS explicit_trail,
               CASE WHEN osm_desc <> '' THEN osm_desc || ' — Official OpenStreetMap ' || route || ' route.'
                    ELSE 'Official OpenStreetMap ' || route || ' route' || CASE WHEN network <> '' THEN ' (' || network || ').' ELSE '.' END
               END AS descr
        FROM s
        WHERE collection IS NOT NULL AND km >= 0.3 AND km <= 350
          AND (route IN ('hiking','mountaineering') OR NOT EXISTS (SELECT 1 FROM osm_urban u WHERE st_intersects(u.geom, st_pointonsurface(s.geom))))
          AND NOT EXISTS (SELECT 1 FROM trails t WHERE lower(t.name) = lower(s.name) AND st_dwithin(t.geom, s.geom, 0.02));

        -- 2. Rescued dropped footpaths from osm_ways across ALL remaining areas (Central/West/East India, Sri Lanka, Nepal, Bhutan!)
        DROP TABLE IF EXISTS w4_fp_k, w4_fp_cl, w4_fp_net, w4_cand_fp;
        CREATE UNLOGGED TABLE w4_fp_k AS
        SELECT w.oid, w.country,
               CASE WHEN w.country <> 'India' THEN w.country
                    ELSE (SELECT CASE st.iso WHEN 'IN-AN' THEN 'Andaman and Nicobar' WHEN 'IN-JK' THEN 'Jammu and Kashmir' ELSE st.name END
                          FROM osm_state st WHERE st_intersects(st.geom, st_lineinterpolatepoint(w.geom, 0.5)) LIMIT 1)
               END AS collection,
               coalesce(nullif(w.name_en,''), case when w.name ~ '^[\x20-\x7e\u00c0-\u024f]+$' then w.name end, '') AS name,
               (w.sac <> '') AS sac, w.geom
        FROM osm_ways w
        WHERE w.bicycle <> 'designated' AND w.foot <> 'no' AND w.indoor = '' AND w.tunnel = ''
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
        DELETE FROM w4_fp_k WHERE collection IS NULL;
        CREATE INDEX ON w4_fp_k USING gist (geom);

        CREATE UNLOGGED TABLE w4_fp_cl AS
        SELECT *, st_clusterdbscan(geom, 0.00001, 1) OVER (PARTITION BY country, collection) AS cid FROM w4_fp_k;
        CREATE UNLOGGED TABLE w4_fp_net AS
        SELECT country, collection, cid, st_linemerge(st_collect(geom)) AS geom,
               (sum(st_length(geom::geography))/1000)::real AS km,
               bool_or(sac) AS sac,
               (array_agg(name ORDER BY (name <> '') DESC, st_length(geom) DESC))[1] AS name
        FROM w4_fp_cl GROUP BY 1, 2, 3;

        CREATE UNLOGGED TABLE w4_cand_fp AS
        SELECT country, 'fp'::text AS src, 'osm footpath'::text AS kind,
               name, collection, st_multi(geom) AS geom, km, false AS in_park, (sac OR name <> '') AS explicit_trail,
               'Footpath mapped by OpenStreetMap contributors' || CASE WHEN sac THEN ', tagged as a mountain hiking route.' ELSE '.' END AS descr
        FROM w4_fp_net WHERE km <= 25 AND (km >= 0.5 OR ((sac OR name <> '') AND km >= 0.3))
        UNION ALL
        SELECT n.country, 'fp', 'osm footpath',
               coalesce((SELECT c.name FROM w4_fp_cl c WHERE c.country = n.country AND c.collection = n.collection AND c.cid = n.cid AND c.name <> '' AND st_intersects(c.geom, d.geom) ORDER BY st_length(c.geom) DESC LIMIT 1), ''),
               n.collection, st_multi(d.geom), (st_length(d.geom::geography)/1000)::real, false, n.sac,
               'Footpath mapped by OpenStreetMap contributors' || CASE WHEN n.sac THEN ', tagged as a mountain hiking route.' ELSE '.' END
        FROM w4_fp_net n, LATERAL st_dump(n.geom) d
        WHERE n.km > 25 AND st_length(d.geom::geography) >= 1200;

        -- 3. Hill/forest tracks in Maharashtra Sahyadris, Central/West/East India, and Sri Lanka
        DROP TABLE IF EXISTS w4_parks_sub, w4_tr_k, w4_tr_cl, w4_tr_net, w4_cand_tr;
        CREATE UNLOGGED TABLE w4_parks_sub AS
        SELECT st_subdivide(st_makevalid(st_simplify(d.geom, 0.0005)), 256) AS geom
        FROM parks, LATERAL st_dump(geom) d;
        CREATE INDEX ON w4_parks_sub USING gist (geom);

        CREATE UNLOGGED TABLE w4_tr_k AS
        SELECT w.oid, w.country,
               CASE WHEN w.country <> 'India' THEN w.country
                    ELSE (SELECT CASE st.iso WHEN 'IN-AN' THEN 'Andaman and Nicobar' WHEN 'IN-JK' THEN 'Jammu and Kashmir' ELSE st.name END
                          FROM osm_state st WHERE st_intersects(st.geom, st_lineinterpolatepoint(w.geom, 0.5)) LIMIT 1)
               END AS collection,
               w.name,
               (w.trail_named OR w.sac <> '' OR w.tracktype IN ('grade4','grade5')) AS explicit_trail,
               EXISTS (SELECT 1 FROM w4_parks_sub p WHERE st_intersects(p.geom, st_lineinterpolatepoint(w.geom, 0.5))) AS in_park,
               w.geom
        FROM w4_tracks w
        WHERE NOT EXISTS (SELECT 1 FROM osm_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)))
          AND NOT EXISTS (SELECT 1 FROM trails t WHERE st_dwithin(t.geom, st_lineinterpolatepoint(w.geom, 0.5), 0.0003));
        -- Keep only remaining India states (skip South India, North Himalayas & NE already scanned in Waves 1-3!) + Sri Lanka
        DELETE FROM w4_tr_k WHERE collection IS NULL OR collection IN (
            'Karnataka','Kerala','Tamil Nadu','Goa','Andhra Pradesh','Telangana','Puducherry',
            'Jammu and Kashmir','Ladakh','Himachal Pradesh','Uttarakhand',
            'Sikkim','Arunachal Pradesh','Assam','Meghalaya','Mizoram','Manipur','Nagaland','Tripura'
        );
        CREATE INDEX ON w4_tr_k USING gist (geom);

        CREATE UNLOGGED TABLE w4_tr_cl AS
        SELECT *, st_clusterdbscan(geom, 0.00001, 1) OVER (PARTITION BY country, collection) AS cid FROM w4_tr_k;
        CREATE UNLOGGED TABLE w4_tr_net AS
        SELECT country, collection, cid, st_linemerge(st_collect(geom)) AS geom,
               (sum(st_length(geom::geography))/1000)::real AS km,
               bool_or(in_park) AS in_park, bool_or(explicit_trail) AS explicit_trail,
               (array_agg(name ORDER BY (name <> '') DESC, st_length(geom) DESC))[1] AS name
        FROM w4_tr_cl GROUP BY 1, 2, 3;

        CREATE UNLOGGED TABLE w4_cand_tr AS
        SELECT country, 'track'::text AS src, 'forest track'::text AS kind,
               name, collection, st_multi(geom) AS geom, km, in_park, explicit_trail,
               'Forest/hill track mapped by OpenStreetMap contributors.' AS descr
        FROM w4_tr_net WHERE km <= 25 AND (km >= 0.7 OR ((in_park OR explicit_trail) AND km >= 0.4))
        UNION ALL
        SELECT n.country, 'track', 'forest track', '', n.collection, st_multi(d.geom),
               (st_length(d.geom::geography)/1000)::real, n.in_park, n.explicit_trail,
               'Forest/hill track mapped by OpenStreetMap contributors.'
        FROM w4_tr_net n, LATERAL st_dump(n.geom) d
        WHERE n.km > 25 AND st_length(d.geom::geography) >= 1500;

        -- Combine Wave 4 candidates
        DROP TABLE IF EXISTS w4_candidates;
        CREATE UNLOGGED TABLE w4_candidates (
            cid serial PRIMARY KEY,
            country text, src text, kind text, raw_name text, name text, description text,
            collection text, region text, length_km real, in_park boolean, explicit_trail boolean,
            geom geometry(MultiLineString, 4326),
            gain_m int, min_ele int, max_ele int, profile jsonb,
            difficulty text, est_hours real, route_type text, keep boolean
        );
        INSERT INTO w4_candidates (country, src, kind, raw_name, description, collection, length_km, in_park, explicit_trail, geom)
        SELECT country, src, kind, coalesce(name,''), descr, collection, round(km::numeric, 2),
               coalesce(in_park,false), coalesce(explicit_trail,false), geom
        FROM (
            SELECT * FROM w4_cand_rels
            UNION ALL SELECT * FROM w4_cand_fp
            UNION ALL SELECT * FROM w4_cand_tr
        ) u;
        CREATE INDEX ON w4_candidates USING gist (geom);

        UPDATE w4_candidates c SET region = coalesce(
            (SELECT p.region FROM places p WHERE p.collection = c.collection AND p.region <> '' AND p.region <> 'Well-known treks' AND st_dwithin(p.geom, c.geom, 0.4) ORDER BY p.geom <-> c.geom LIMIT 1),
            'All of ' || c.collection
        );
        UPDATE w4_candidates c SET name = CASE
            WHEN c.raw_name <> '' THEN c.raw_name
            ELSE coalesce(
                (SELECT CASE WHEN c.kind = 'forest track' THEN 'Forest track to ' ELSE 'Trail to ' END || p.name
                 FROM places p WHERE p.country = c.country AND p.name <> '' AND p.name !~* 'unnamed' AND st_dwithin(p.geom, c.geom, 0.007) ORDER BY p.geom <-> c.geom LIMIT 1),
                (SELECT CASE WHEN c.kind = 'forest track' THEN 'Forest track near ' ELSE 'Path near ' END || p.name
                 FROM osm_poi p WHERE p.country = c.country AND st_dwithin(p.geom, c.geom, 0.05) ORDER BY (p.kind = 'village'), p.geom <-> c.geom LIMIT 1),
                CASE WHEN c.kind = 'forest track' THEN 'Unnamed forest track' ELSE 'Unnamed path' END
            )
        END;
    """)
    conn.commit()
    cur.execute("SELECT country, src, count(*), round(sum(length_km)::numeric) FROM w4_candidates GROUP BY 1, 2 ORDER BY 1, 3 DESC;")
    print("Wave 4 raw candidates:", cur.fetchall(), flush=True)

    # DEM elevation
    cur.execute("SELECT cid, st_asgeojson(geom) FROM w4_candidates;")
    rows = [(cid, json.loads(g)["coordinates"]) for cid, g in cur.fetchall()]
    need = {tuple(map(int, txy(c[0], c[1]))) for _, parts in rows for part in parts for c in part}
    missing = [t for t in need if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
    print(f"DEM tiles needed: {len(need)} ({len(missing)} missing)", flush=True)
    if missing:
        with ThreadPoolExecutor(24) as ex: list(ex.map(fetch, missing))

    rows.sort(key=lambda r: txy(*r[1][0][0][:2])[0] // 1)
    up = []
    for cid, parts in rows:
        gain = 0.0; lo = 1e9; hi = -1e9; best = None; total = 0.0
        for part in parts:
            if len(part) < 2: continue
            L = sum(km(a, b) for a, b in zip(part, part[1:])); total += L
            pts = resample(part, 0.05); es = [ele(x, y) for x, y in pts]
            if any(e is None for e in es) or len(es) < 2: continue
            w = 5; sm = np.convolve(np.pad(es, w // 2, mode="edge"), np.ones(w) / w, mode="valid")
            ref = sm[0]
            for e in sm:
                if e - ref >= 6: gain += e - ref; ref = e
                elif e < ref: ref = e
            lo = min(lo, float(sm.min())); hi = max(hi, float(sm.max()))
            if best is None or L > best[0]: best = (L, pts, sm)
        if best is None:
            up.append((0, 0, 0, "[]", "Easy", round(total / 4.0, 2), "Point to point", cid)); continue
        L, pts, sm = best; npts = len(pts); idx = np.linspace(0, npts - 1, min(npts, 140)).astype(int)
        d = [0.0]
        for a, b in zip(pts, pts[1:]): d.append(d[-1] + km(a, b))
        prof = [[round(d[i], 3), round(float(sm[i])), round(pts[i][0], 5), round(pts[i][1], 5)] for i in idx]
        loop = len(parts) == 1 and km(parts[0][0], parts[0][-1]) < 0.15 and total > 0.5
        sc = total + gain / 100.0
        diff = "Easy" if sc < 5 else "Moderate" if sc < 13 else "Hard"
        rtype = "Loop" if loop else ("Trail network" if len(parts) > 1 else "Point to point")
        up.append((int(round(gain)), int(round(lo)), int(round(hi)), json.dumps(prof), diff, round(float(total / 4 + gain / 600), 2), rtype, cid))
    cur.executemany("UPDATE w4_candidates SET gain_m=%s, min_ele=%s, max_ele=%s, profile=%s, difficulty=%s, est_hours=%s, route_type=%s WHERE cid=%s", up)
    conn.commit()

    # Strict hill/park filter for Wave 4 tracks (keep all official relations + rescued footpaths!)
    cur.execute("SELECT cid, src, raw_name, length_km, in_park, explicit_trail, coalesce(gain_m,0), coalesce(max_ele,0) FROM w4_candidates;")
    dec = []
    for cid, src, rnm, lkm, in_pk, expl, gain, max_ele in cur.fetchall():
        slope = gain / max(lkm or 0.5, 0.5)
        if rnm and BAD_NAME_RE.search(rnm):
            keep = False
        elif src == "rel":
            keep = True
        elif src == "fp":
            keep = bool(expl or gain >= 20 or in_pk or (lkm or 0) >= 0.6)
        else:
            # Strict hill/park filter so flat MP/UP/RJ/GJ plains farm tracks are excluded!
            keep = bool(
                expl
                or (in_pk and (gain >= 25 or (lkm or 0) >= 1.2))
                or (gain >= 80)
                or (max_ele >= 700 and gain >= 45)
                or (gain >= 50 and slope >= 40)
            )
        dec.append((keep, cid))
    cur.executemany("UPDATE w4_candidates SET keep=%s WHERE cid=%s", dec)
    conn.commit()

    cur.execute("""
        SELECT country, src, count(*) AS kept, count(*) FILTER (WHERE raw_name <> '') AS named,
               round(sum(length_km)::numeric) AS km, round(avg(gain_m)::numeric) AS avg_gain
        FROM w4_candidates WHERE keep GROUP BY 1, 2 ORDER BY 1, 3 DESC;
    """)
    print("\n=== WAVE 4 KEPT BY SOURCE ===")
    for r in cur.fetchall(): print(" ", r)

    cur.execute("""
        SELECT country, collection, count(*) AS kept,
               count(*) FILTER (WHERE kind='osm hiking route') AS rels,
               round(sum(length_km)::numeric) AS km
        FROM w4_candidates WHERE keep GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 20;
    """)
    print("\n=== WAVE 4 TOP COLLECTIONS ===")
    for r in cur.fetchall(): print(" ", r)

    cur.execute("DELETE FROM trails WHERE description LIKE '%(Wave 4)%';")
    cur.execute("""
        INSERT INTO trails (
            name, description, kind, class, length_km, country, collection, region, geom,
            gain_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
        )
        SELECT
            name, description || ' (Wave 4)', kind,
            CASE WHEN length_km >= 6 THEN 'Trek' WHEN length_km >= 2 THEN 'Hike' ELSE 'Small hike' END,
            length_km, country, collection, region, geom,
            gain_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
        FROM w4_candidates WHERE keep;
    """)
    ins = cur.rowcount
    cur.execute("""
        DROP TABLE IF EXISTS w4_rels, w4_tracks, w4_cand_rels, w4_fp_k, w4_fp_cl, w4_fp_net, w4_cand_fp,
          w4_parks_sub, w4_tr_k, w4_tr_cl, w4_tr_net, w4_cand_tr, w4_candidates;
        ANALYZE trails;
    """)
    conn.commit()
    print(f"\nPUBLISHED Wave 4: +{ins} trails!", flush=True)

if __name__ == "__main__":
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    load_all_relations(conn)
    load_sahyadri_and_sl_tracks(conn)
    build_and_publish(conn)
    conn.close()
