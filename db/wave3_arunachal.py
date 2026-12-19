#!/usr/bin/env python3
"""
Rescue Arunachal Pradesh trails!
osm_state had no IN-AR polygon (Geofabrik admin boundary gap), so osm_paths.sql
and Wave 3 dropped every Arunachal Pradesh trail. Here we grab all trails from
india-latest.osm.pbf inside the Arunachal Pradesh bbox (91.5..97.5, 26.6..29.6)
that do not fall inside Assam (IN-AS) or Nagaland (IN-NL).
"""
import os, json, re, math, subprocess, io, csv, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np, psycopg2
from PIL import Image

SCRATCH = "/home/piyushmishra/.gemini/antigravity-cli/brain/060abdca-14f5-42f4-a2dc-b18b0fe639ec/scratch"
HERE = os.path.dirname(os.path.abspath(__file__))
Z = 11; N = 2 ** Z
CACHE = os.path.join(HERE, "data", "dem")
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

BAD_SURFACE = {"asphalt","paved","concrete","cobblestone","paving_stones","interlock","sett","metal","tartan"}
BAD_NAME_RE = re.compile(r"\b(bike|biking|cycle|cycling|mtb|bicycle|sidewalk|platform|crusher|quarry|colony|residential|bypass|highway|nh\d+|sh\d+|street)\b", re.I)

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

def main():
    # Extract Arunachal slice from northeast.osm.pbf
    subprocess.run(["osmium", "extract", "--overwrite", "-b", "91.5,26.6,97.5,29.6",
                    f"{SCRATCH}/northeast.osm.pbf", "-o", f"{SCRATCH}/arunachal.osm.pbf"],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["osmium", "tags-filter", "--overwrite", f"{SCRATCH}/arunachal.osm.pbf",
                    "w/highway=path,footway,bridleway,steps,track", "-o", f"{SCRATCH}/ar-ways.osm.pbf"],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")
    cur.execute("DROP TABLE IF EXISTS ar_ways;")
    cur.execute("CREATE UNLOGGED TABLE ar_ways (oid bigint, highway text, name text, sac text, geom geometry(LineString, 4326));")

    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "-a", "id", f"{SCRATCH}/ar-ways.osm.pbf"], stdout=subprocess.PIPE, text=True)
    buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n"); n = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        f = json.loads(line); g = f.get("geometry")
        if not g or g.get("type") != "LineString" or len(g.get("coordinates", [])) < 2: continue
        p = f.get("properties", {})
        hw = p.get("highway", "")
        if hw not in ("path","footway","bridleway","steps","track"): continue
        if hw == "footway" and p.get("footway"): continue
        surf = (p.get("surface") or "").lower()
        if surf in BAD_SURFACE and hw in ("track","footway"): continue
        acc = (p.get("access") or "").lower(); foot = (p.get("foot") or "").lower()
        if acc in ("private","no") and foot not in ("yes","permissive","designated","permit"): continue
        if foot == "no" or (p.get("bicycle") or "").lower() == "designated" or p.get("indoor") or p.get("tunnel"): continue
        nm = clean_name(p)
        if nm and BAD_NAME_RE.search(nm): continue
        oid = abs(int(p.get("@id", 0) or 0))
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in g["coordinates"]) + ")"
        w.writerow([oid, hw, nm, (p.get("sac_scale") or ""), wkt]); n += 1
        if n % 5000 == 0:
            buf.seek(0); cur.copy_expert("COPY ar_ways FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
            buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    proc.wait()
    if buf.tell():
        buf.seek(0); cur.copy_expert("COPY ar_ways FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
    cur.execute("CREATE INDEX ON ar_ways USING gist (geom);")
    conn.commit()
    print(f"Loaded {n} ways in Arunachal bbox", flush=True)

    # Keep only ways NOT in Assam/Nagaland/other osm_state polygons (meaning they are inside Arunachal Pradesh!)
    cur.execute("""
        DROP TABLE IF EXISTS ar_keep, ar_cl, ar_net, ar_cand;
        CREATE UNLOGGED TABLE ar_keep AS
        SELECT w.*, (w.highway = 'track') AS is_track
        FROM ar_ways w
        WHERE NOT EXISTS (SELECT 1 FROM osm_state s WHERE st_intersects(s.geom, st_lineinterpolatepoint(w.geom, 0.5)))
          AND NOT EXISTS (SELECT 1 FROM osm_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)))
          AND NOT EXISTS (SELECT 1 FROM trails t WHERE st_dwithin(t.geom, st_lineinterpolatepoint(w.geom, 0.5), 0.0003));
        CREATE INDEX ON ar_keep USING gist (geom);

        CREATE UNLOGGED TABLE ar_cl AS
        SELECT *, st_clusterdbscan(geom, 0.00001, 1) OVER (PARTITION BY is_track) AS cid FROM ar_keep;
        CREATE UNLOGGED TABLE ar_net AS
        SELECT is_track, cid, st_linemerge(st_collect(geom)) AS geom,
               (sum(st_length(geom::geography))/1000)::real AS km,
               bool_or(sac <> '') AS sac,
               (array_agg(name ORDER BY (name <> '') DESC, st_length(geom) DESC))[1] AS name
        FROM ar_cl GROUP BY 1, 2;

        CREATE UNLOGGED TABLE ar_cand (
            cid serial PRIMARY KEY, is_track boolean, raw_name text, name text,
            length_km real, sac boolean, geom geometry(MultiLineString, 4326),
            gain_m int, min_ele int, max_ele int, profile jsonb,
            difficulty text, est_hours real, route_type text, keep boolean
        );
        INSERT INTO ar_cand (is_track, raw_name, length_km, sac, geom)
        SELECT is_track, coalesce(name,''), round(km::numeric, 2), sac, st_multi(geom)
        FROM ar_net WHERE km <= 25 AND (km >= 0.5 OR (name <> '' AND km >= 0.3))
        UNION ALL
        SELECT n.is_track, '', round((st_length(d.geom::geography)/1000)::numeric, 2), n.sac, st_multi(d.geom)
        FROM ar_net n, LATERAL st_dump(n.geom) d
        WHERE n.km > 25 AND st_length(d.geom::geography) >= 1000;
        CREATE INDEX ON ar_cand USING gist (geom);

        UPDATE ar_cand c SET name = CASE
            WHEN c.raw_name <> '' THEN c.raw_name
            ELSE coalesce(
                (SELECT CASE WHEN c.is_track THEN 'Forest track to ' ELSE 'Trail to ' END || p.name
                 FROM osm_poi p WHERE p.country = 'India' AND p.kind <> 'village' AND st_dwithin(p.geom, c.geom, 0.008) ORDER BY p.geom <-> c.geom LIMIT 1),
                (SELECT CASE WHEN c.is_track THEN 'Forest track near ' ELSE 'Path near ' END || p.name
                 FROM osm_poi p WHERE p.country = 'India' AND st_dwithin(p.geom, c.geom, 0.08) ORDER BY (p.kind = 'village'), p.geom <-> c.geom LIMIT 1),
                CASE WHEN c.is_track THEN 'Unnamed forest track' ELSE 'Unnamed path' END
            )
        END;
    """)
    conn.commit()
    cur.execute("SELECT is_track, count(*), round(sum(length_km)::numeric) FROM ar_cand GROUP BY 1;")
    print("Arunachal raw candidates:", cur.fetchall(), flush=True)

    cur.execute("SELECT cid, st_asgeojson(geom) FROM ar_cand;")
    rows = [(cid, json.loads(g)["coordinates"]) for cid, g in cur.fetchall()]
    need = {tuple(map(int, txy(c[0], c[1]))) for _, parts in rows for part in parts for c in part}
    missing = [t for t in need if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
    if missing:
        with ThreadPoolExecutor(24) as ex: list(ex.map(fetch, missing))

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
            up.append((0, 0, 0, "[]", "Easy", round(total/4, 2), "Point to point", cid)); continue
        L, pts, sm = best; npts = len(pts); idx = np.linspace(0, npts-1, min(npts, 140)).astype(int)
        d = [0.0]
        for a, b in zip(pts, pts[1:]): d.append(d[-1] + km(a, b))
        prof = [[round(d[i], 3), round(float(sm[i])), round(pts[i][0], 5), round(pts[i][1], 5)] for i in idx]
        loop = len(parts) == 1 and km(parts[0][0], parts[0][-1]) < 0.15 and total > 0.5
        sc = total + gain / 100.0
        diff = "Easy" if sc < 5 else "Moderate" if sc < 13 else "Hard"
        rtype = "Loop" if loop else ("Trail network" if len(parts) > 1 else "Point to point")
        up.append((int(round(gain)), int(round(lo)), int(round(hi)), json.dumps(prof), diff, round(float(total/4 + gain/600), 2), rtype, cid))
    cur.executemany("UPDATE ar_cand SET gain_m=%s, min_ele=%s, max_ele=%s, profile=%s, difficulty=%s, est_hours=%s, route_type=%s WHERE cid=%s", up)
    cur.execute("UPDATE ar_cand SET keep = (NOT is_track OR sac OR raw_name <> '' OR gain_m >= 40 OR max_ele >= 400);")
    cur.execute("DELETE FROM trails WHERE description LIKE '%(Wave 3 Arunachal)%';")
    cur.execute("""
        INSERT INTO trails (
            name, description, kind, class, length_km, country, collection, region, geom,
            gain_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
        )
        SELECT
            name,
            CASE WHEN is_track THEN 'Mountain/forest track mapped by OpenStreetMap contributors. (Wave 3 Arunachal)'
                 ELSE 'Footpath mapped by OpenStreetMap contributors. (Wave 3 Arunachal)' END,
            CASE WHEN is_track THEN 'forest track' ELSE 'osm footpath' END,
            CASE WHEN length_km >= 6 THEN 'Trek' WHEN length_km >= 2 THEN 'Hike' ELSE 'Small hike' END,
            length_km, 'India', 'Arunachal Pradesh', 'All of Arunachal Pradesh', geom,
            gain_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
        FROM ar_cand WHERE keep;
    """)
    ins = cur.rowcount
    cur.execute("DROP TABLE IF EXISTS ar_ways, ar_keep, ar_cl, ar_net, ar_cand; ANALYZE trails;")
    conn.commit()
    print(f"PUBLISHED Arunachal Pradesh: +{ins} trails!", flush=True)

if __name__ == "__main__":
    main()
