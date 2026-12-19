#!/usr/bin/env python3
r"""
Wave 6A: Deep Maharashtra, Karnataka & All-India Hill/Forest/Coastal Trail Expansion.

Unlocks previously filtered non-urban unpaved trails in:
  1. Maharashtra (Sahyadris, Konkan coast, Satpuda, Melghat, Deccan hills)
  2. Karnataka (Western Ghats, Kodagu/Coorg, Chikmagalur, Malnad, Uttara Kannada, Gokarna,
     Shivamogga, Hassan, BR/MM Hills, Nandi/Skandagiri/Madhugiri/Savandurga/Hampi)
  3. All other Indian states (track + path + rural footway in parks/nature/hill zones)

Strictly excludes urban city streets, paved surfaces, driveways, and flat plain farm roads
via AWS Terrarium DEM climb/elevation + OSM nature/park polygons + strict dedup vs public.trails.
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
    r"service\s+lane|jogging|walkway|promenade|bicycle|biking|cycle|cycling|mtb|bike\s+lane)\b",
    re.I,
)
TRAIL_NAME_RE = re.compile(
    r"\b(trail|trek|hike|hiking|peak|summit|pass|la\b|falls|waterfall|fort|gad\b|garh\b|"
    r"killa|durg|ridge|valley|camp|lake|tal\b|kund|hill|hills|ghat|point|view|viewpoint|"
    r"forest|jungle|nature|shola|estate|root\s+bridge|cave|caves|canyon|gorge|glacier|"
    r"meadow|bugyal|parikrama|yatra|sahyadri|parvata|betta|mala|malai|konda|giri|"
    r"dongar|shikhar|top|range|spur|sanctuary|reserve|ghatvaat|beach|cliff|coast)\b",
    re.I,
)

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
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    w.writerows(rows)
    buf.seek(0)
    cur.copy_expert(f"COPY {table} FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)

def load_pbf_ways(cur, table, src, pbf, allow_hw, seen_oids):
    if not os.path.exists(pbf):
        print(f"  SKIP missing {pbf}", flush=True)
        return 0
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "-a", "id", pbf], stdout=subprocess.PIPE, text=True)
    batch = []; kept = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        f = json.loads(line)
        g = f.get("geometry")
        if not g or g.get("type") != "LineString" or len(g.get("coordinates", [])) < 2: continue
        p = f.get("properties", {})
        oid = abs(int(p.get("@id", 0) or 0))
        if oid in seen_oids: continue
        hw = (p.get("highway") or "").lower()
        if hw not in allow_hw: continue
        surf = (p.get("surface") or "").lower()
        if surf in BAD_SURFACE and hw not in ("steps", "via_ferrata"): continue
        if hw == "footway" and p.get("footway") in ("sidewalk", "crossing", "traffic_island", "access_aisle"): continue
        if hw == "track" and (p.get("tracktype") or "").lower() == "grade1" and not (p.get("sac_scale") or TRAIL_NAME_RE.search(clean_name(p))):
            continue
        acc = (p.get("access") or "").lower(); foot = (p.get("foot") or "").lower()
        if acc in ("private", "no") and foot not in ("yes", "permissive", "designated", "permit"): continue
        if foot == "no" or (p.get("bicycle") or "").lower() == "designated" or p.get("indoor") or p.get("tunnel"): continue
        if p.get("conveying") or p.get("level"): continue
        nm = clean_name(p)
        if nm and BAD_NAME_RE.search(nm): continue
        tnamed = bool(nm and TRAIL_NAME_RE.search(nm))
        sac = (p.get("sac_scale") or "").lower()
        seen_oids.add(oid)
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in g["coordinates"]) + ")"
        batch.append((src, oid, hw, nm, sac, surf, "t" if tnamed else "f", wkt))
        kept += 1
        if len(batch) >= 15000:
            copy_rows(cur, table, batch); batch.clear()
    proc.wait()
    if batch: copy_rows(cur, table, batch)
    print(f"  [{src}] loaded {kept} unique unpaved ways", flush=True)
    return kept

def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")

    cur.execute("DROP TABLE IF EXISTS w6_ways;")
    cur.execute("""
        CREATE UNLOGGED TABLE w6_ways (
            src text, oid bigint, highway text, name text, sac text, surface text,
            trail_named boolean, geom geometry(LineString, 4326)
        );
    """)
    conn.commit()

    seen = set()
    hw_full = {"path", "footway", "track", "steps", "bridleway", "via_ferrata"}
    # Priority 1: Maharashtra & Karnataka full unpaved network
    load_pbf_ways(cur, "w6_ways", "mh", f"{SCRATCH}/mh-all-trails.osm.pbf", hw_full, seen)
    load_pbf_ways(cur, "w6_ways", "ka", f"{SCRATCH}/ka-all-trails.osm.pbf", hw_full, seen)
    # Priority 2: Remaining India unpaved tracks (South India, Mid/East/West India, North/Northeast India)
    load_pbf_ways(cur, "w6_ways", "si_trk", f"{SCRATCH}/si-tracks.osm.pbf", {"track"}, seen)
    load_pbf_ways(cur, "w6_ways", "mid_trk", f"{SCRATCH}/mid-tracks.osm.pbf", {"track"}, seen)
    load_pbf_ways(cur, "w6_ways", "nne_trk", f"{SCRATCH}/nne-tracks.osm.pbf", {"track"}, seen)
    conn.commit()

    print("Indexing w6_ways...", flush=True)
    cur.execute("CREATE INDEX ON w6_ways USING gist (geom);")
    conn.commit()

    # Load simplified India parks for fast nature check
    cur.execute(r"""
        DROP TABLE IF EXISTS w6_parks_sub, w6_keep, w6_cl, w6_cand, w6_pts, w6_dup, w6_dedup;
        CREATE UNLOGGED TABLE w6_parks_sub AS
        SELECT name, st_subdivide(st_makevalid(st_simplify(geom, 0.0008)), 256) AS geom
        FROM parks WHERE country = 'India';
        CREATE INDEX ON w6_parks_sub USING gist (geom);

        -- Keep non-urban ways (unless explicitly trail-named or inside park/sac_scale)
        CREATE UNLOGGED TABLE w6_keep AS
        SELECT w.*, st_lineinterpolatepoint(w.geom, 0.5) AS pt,
               EXISTS (SELECT 1 FROM w6_parks_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5))) AS in_park
        FROM w6_ways w
        WHERE NOT EXISTS (SELECT 1 FROM osm_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)))
           OR w.trail_named OR w.sac <> ''
           OR EXISTS (SELECT 1 FROM w6_parks_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5)));
        CREATE INDEX ON w6_keep USING gist (geom);
    """)
    conn.commit()
    cur.execute("SELECT src, count(*) FROM w6_keep GROUP BY 1 ORDER BY 2 DESC")
    print("[w6_keep] after urban mask:", cur.fetchall(), flush=True)

    # Cluster into coherent trails (25m snap) — fast per-src partition!
    cur.execute(r"""
        CREATE UNLOGGED TABLE w6_cl AS
        SELECT st_clusterdbscan(geom, 0.00025, 1) OVER (PARTITION BY src) AS cid, *
        FROM w6_keep;

        CREATE UNLOGGED TABLE w6_cand AS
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
                   (array_agg(highway ORDER BY (highway='via_ferrata') DESC, (highway='path') DESC, (highway='bridleway') DESC, (highway='track') DESC))[1] AS top_hw,
                   (array_agg(surface) FILTER (WHERE surface <> ''))[1] AS surf
            FROM w6_cl GROUP BY src, cid
        ),
        m AS (
            SELECT g.*, (st_length(g.geom::geography)/1000.0)::real AS km, st_pointonsurface(g.geom) AS pt
            FROM g
        )
        SELECT row_number() OVER () AS qid,
               src,
               CASE WHEN trail_named OR has_sac OR top_hw = 'via_ferrata' THEN 'trail'::text
                    WHEN top_hw = 'track' THEN 'forest track'::text
                    ELSE 'osm footpath'::text END AS kind,
               name,
               coalesce(
                 (SELECT CASE sm.iso WHEN 'IN-AN' THEN 'Andaman and Nicobar' WHEN 'IN-JK' THEN 'Jammu and Kashmir' ELSE sm.name END
                  FROM osm_state sm WHERE st_intersects(sm.geom, m.pt) LIMIT 1),
                 CASE WHEN st_x(m.pt) BETWEEN 91.5 AND 97.6 AND st_y(m.pt) BETWEEN 26.6 AND 29.6 THEN 'Arunachal Pradesh'
                      ELSE NULL END
               ) AS collection,
               geom, km, in_park, (trail_named OR has_sac) AS explicit_trail, top_hw, coalesce(surf,'') AS surf
        FROM m
        WHERE km >= 0.35 AND km <= 45;
        DELETE FROM w6_cand WHERE collection IS NULL;
        CREATE INDEX ON w6_cand USING gist (geom);
    """)
    conn.commit()
    cur.execute("SELECT collection, count(*), round(sum(km)::numeric,0) FROM w6_cand GROUP BY 1 ORDER BY 2 DESC LIMIT 20")
    print("[w6_cand] clustered raw (top 20 states):", cur.fetchall(), flush=True)

    # Deduplicate strictly against public.trails (reject if >= 6/10 sampled points within ~40m)
    cur.execute("""
        CREATE UNLOGGED TABLE w6_pts AS
        SELECT c.qid, n, st_lineinterpolatepoint(st_geometryn(c.geom, 1), least(1.0, greatest(0.0, n / 8.0))) AS pt
        FROM w6_cand c, generate_series(0, 8) n;
        CREATE INDEX ON w6_pts USING gist (pt);

        CREATE UNLOGGED TABLE w6_dup AS
        SELECT p.qid
        FROM w6_pts p
        WHERE EXISTS (
            SELECT 1 FROM trails t WHERE t.country = 'India' AND st_dwithin(t.geom, p.pt, 0.00038)
        )
        GROUP BY p.qid
        HAVING count(*) >= 5;

        CREATE UNLOGGED TABLE w6_dedup AS
        SELECT c.*,
               coalesce(
                 (SELECT nullif(t.region,'') FROM trails t WHERE t.collection = c.collection AND t.region IS NOT NULL AND t.region <> '' ORDER BY t.geom <-> c.geom LIMIT 1),
                 c.collection
               ) AS region,
               st_asgeojson(c.geom)::text AS gj
        FROM w6_cand c
        WHERE c.qid NOT IN (SELECT qid FROM w6_dup);
    """)
    conn.commit()
    cur.execute("SELECT count(*), round(sum(km)::numeric,0) FROM w6_dedup")
    print("[w6_dedup] total new candidates:", cur.fetchone(), flush=True)
    cur.execute("SELECT collection, count(*), round(sum(km)::numeric,0) FROM w6_dedup GROUP BY 1 ORDER BY 2 DESC LIMIT 15")
    print("[w6_dedup] top states:", cur.fetchall(), flush=True)

    # DEM elevation computation & terrain filter
    cur.execute("SELECT qid, kind, name, collection, region, km, in_park, explicit_trail, top_hw, surf, gj FROM w6_dedup")
    rows = cur.fetchall()
    needed = set(); parsed = []
    for r in rows:
        qid, kind, name, coll, reg, km_val, in_park, exp_tr, top_hw, surf, gj = r
        g = json.loads(gj)
        parts = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
        pts = [resample(p, max(0.10, km_val / 50.0)) for p in parts if len(p) >= 2]
        if not pts: continue
        for p in pts:
            for c in p[::max(1, len(p) // 10)]:
                x, y = txy(c[0], c[1]); needed.add((int(x), int(y)))
        parsed.append((qid, kind, name, coll, reg, km_val, in_park, exp_tr, top_hw, surf, parts, pts))

    missing = [t for t in needed if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
    print(f"[DEM] Needed={len(needed)}, downloading missing={len(missing)}...", flush=True)
    if missing:
        with ThreadPoolExecutor(16) as ex:
            list(ex.map(fetch_tile, missing))

    accepted = []; dropped = 0
    for qid, kind, name, coll, reg, km_val, in_park, exp_tr, top_hw, surf, parts, pts in parsed:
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

        # Terrain quality gates (deep MH & KA + crisp hill/forest gate for rest of India)
        if coll == "Maharashtra":
            ok = exp_tr or in_park or (top_hw == "path" and gain_i >= 15) or (gain_i >= 35 and km_val >= 0.4) or (max_e >= 450 and gain_i >= 20) or (min_e <= 25 and km_val >= 0.6 and top_hw in ("path","footway"))
        elif coll == "Karnataka":
            ok = exp_tr or in_park or (top_hw == "path" and gain_i >= 15) or (gain_i >= 30 and km_val >= 0.4) or (max_e >= 600 and gain_i >= 18) or (min_e <= 25 and km_val >= 0.6 and top_hw in ("path","footway"))
        else:
            ok = exp_tr or in_park or (gain_i >= 45 and km_val >= 0.5) or (max_e >= 650 and gain_i >= 25)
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
            loc = reg or coll
            name = f"Forest track near {loc}" if kind == "forest track" else f"Path near {loc}"

        descr = (
            "Unpaved hill/forest track mapped by OpenStreetMap contributors. (Wave 6)"
            if kind == "forest track"
            else "Footpath mapped by OpenStreetMap contributors. (Wave 6)"
        )
        wkt = "SRID=4326;MULTILINESTRING(" + ",".join(
            "(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in p) + ")" for p in parts if len(p) >= 2
        ) + ")"
        accepted.append((
            name, descr, kind, cls, round(float(km_val), 2), "India", coll, reg, wkt,
            gain_i, desc_i, min_e, max_e, json.dumps(prof), diff_lbl, est_h, rtype
        ))

    print(f"[DEM] Accepted={len(accepted)} ({round(sum(a[4] for a in accepted))} km), dropped_flat={dropped}", flush=True)
    by_state = Counter(a[6] for a in accepted)
    km_state = Counter()
    for a in accepted: km_state[a[6]] += a[4]
    print("Top states added (count, km):")
    for st, cnt in by_state.most_common(20):
        print(f"  {st}: +{cnt} trails (+{round(km_state[st])} km)")

    for i in range(0, len(accepted), 2000):
        cur.executemany("""
            INSERT INTO trails (
                name, description, kind, class, length_km, country, collection, region, geom,
                gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
        """, accepted[i:i+2000])
    conn.commit()
    print(f"[PUBLISH] Inserted {len(accepted)} new Wave 6A India trails!", flush=True)

    for t in ("w6_ways","w6_parks_sub","w6_keep","w6_cl","w6_cand","w6_pts","w6_dup","w6_dedup"):
        cur.execute(f"DROP TABLE IF EXISTS {t};")
    conn.commit()
    conn.close()

if __name__ == "__main__":
    main()
