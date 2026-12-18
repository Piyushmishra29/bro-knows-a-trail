#!/usr/bin/env python3
"""
Extract & stage hidden South India trails (Karnataka, Coorg, Chikmagalur, Kerala,
Tamil Nadu, Goa, Andhra Pradesh, Telangana, Puducherry) from local OSM PBFs + osm_ways:
  1. OSM hiking/foot/mountaineering relations (si-rels.osm.pbf)
  2. Rescued South India path/footway/steps/bridleway from osm_ways
  3. High-signal forest/hill/peak/waterfall/estate highway=track from si-tracks.osm.pbf
"""
import os, sys, json, re, math, subprocess, io, csv
import psycopg2

SCRATCH = "/home/piyushmishra/.gemini/antigravity-cli/brain/060abdca-14f5-42f4-a2dc-b18b0fe639ec/scratch"
HERE = os.path.dirname(os.path.abspath(__file__))
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

BAD_SURFACE = {"asphalt", "paved", "concrete", "cobblestone", "paving_stones", "interlock", "sett", "metal", "tartan"}
BAD_NAME_RE = re.compile(
    r"\b(bike|biking|cycle|cycling|mtb|bicycle|sidewalk|platform|crusher|quarry|colony|residential|residencial|bypass|cross\s+road|main\s+road|school|college|hospital|canteen|hostel|layout|apartment|industrial|factory|highway|nh\d+|sh\d+|mdr\d+)\b",
    re.I,
)
TRAIL_NAME_RE = re.compile(
    r"(trail|trek|hike|peak|pass|falls|waterfall|fort|ridge|valley|camp|lake|hill|ghat|point|view|forest|jungle|nature|shola|estate|betta|gudda|konda|malai|giri|durg|durga|gad|garh|parvath|motte|abbi|kere|shola|range|safari|reserve)",
    re.I,
)

def clean_name(props):
    nm = (props.get("name:en") or props.get("name") or "").strip()
    if not nm:
        return ""
    # Allow Latin + basic punctuation/accents; drop pure non-Latin road labels unless trail-like
    if not re.match(r"^[\x20-\x7e\u00c0-\u024f]+$", nm):
        return ""
    return nm

def connect():
    return psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)

def load_nature(conn):
    print("Loading South India forest/nature/protected polygons...", flush=True)
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS si_nature_raw, si_nature;")
    cur.execute("CREATE UNLOGGED TABLE si_nature_raw (kind text, gj text);")
    proc = subprocess.Popen(
        ["osmium", "export", "-f", "geojsonseq", f"{SCRATCH}/si-nature.osm.pbf"],
        stdout=subprocess.PIPE, text=True
    )
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    n = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line:
            continue
        f = json.loads(line)
        g = f.get("geometry")
        if not g or g.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        p = f.get("properties", {})
        # Skip plain agricultural orchards; keep woods, forests, heath, scrub, grassland, protected areas, nature reserves
        if p.get("landuse") == "orchard" and not (p.get("natural") or p.get("boundary") or p.get("leisure")):
            continue
        kind = p.get("boundary") or p.get("leisure") or p.get("landuse") or p.get("natural") or "nature"
        w.writerow([kind, json.dumps(g)])
        n += 1
        if n % 5000 == 0:
            buf.seek(0)
            cur.copy_expert("COPY si_nature_raw FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
            buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    proc.wait()
    if buf.tell():
        buf.seek(0)
        cur.copy_expert("COPY si_nature_raw FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
    cur.execute("""
        SET work_mem = '512MB';
        CREATE UNLOGGED TABLE si_nature AS
        SELECT kind, st_subdivide(st_makevalid(st_setsrid(st_geomfromgeojson(gj), 4326)), 128) AS geom
        FROM si_nature_raw;
        CREATE INDEX ON si_nature USING gist (geom);
        DROP TABLE si_nature_raw;
    """)
    conn.commit()
    cur.execute("SELECT count(*) FROM si_nature;")
    print(f"  si_nature polygons loaded: {n} raw -> {cur.fetchone()[0]} subdivided", flush=True)

def load_tracks(conn):
    print("Loading South India unpaved highway=track ways...", flush=True)
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS si_track_ways;")
    cur.execute("""
        CREATE UNLOGGED TABLE si_track_ways (
            oid bigint,
            name text,
            tracktype text,
            surface text,
            sac text,
            vis text,
            trail_named boolean,
            geom geometry(LineString, 4326)
        );
    """)
    proc = subprocess.Popen(
        ["osmium", "export", "-f", "geojsonseq", "-a", "id", f"{SCRATCH}/si-tracks.osm.pbf"],
        stdout=subprocess.PIPE, text=True
    )
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    kept = 0; skipped = 0
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line:
            continue
        f = json.loads(line)
        g = f.get("geometry")
        if not g or g.get("type") != "LineString":
            continue
        coords = g.get("coordinates", [])
        if len(coords) < 2:
            continue
        p = f.get("properties", {})
        if p.get("highway") != "track":
            continue
        surf = (p.get("surface") or "").lower()
        if surf in BAD_SURFACE:
            skipped += 1; continue
        acc = (p.get("access") or "").lower()
        foot = (p.get("foot") or "").lower()
        if acc in ("private", "no") and foot not in ("yes", "permissive", "designated", "permit"):
            skipped += 1; continue
        if foot == "no" or (p.get("bicycle") or "").lower() == "designated":
            skipped += 1; continue
        if p.get("indoor") or p.get("tunnel"):
            skipped += 1; continue
        nm = clean_name(p)
        if nm and BAD_NAME_RE.search(nm):
            skipped += 1; continue
        tt = (p.get("tracktype") or "").lower()
        # Skip grade1 tracks unless explicitly trail-named or sac_scale
        tnamed = bool(nm and TRAIL_NAME_RE.search(nm))
        sac = (p.get("sac_scale") or "").lower()
        vis = (p.get("trail_visibility") or "").lower()
        if tt == "grade1" and not (tnamed or sac):
            skipped += 1; continue
        oid = abs(int(p.get("@id", 0) or 0))
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in coords) + ")"
        w.writerow([oid, nm, tt, surf, sac, vis, "t" if tnamed else "f", wkt])
        kept += 1
        if kept % 10000 == 0:
            buf.seek(0)
            cur.copy_expert("COPY si_track_ways FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
            buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    proc.wait()
    if buf.tell():
        buf.seek(0)
        cur.copy_expert("COPY si_track_ways FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
    cur.execute("CREATE INDEX ON si_track_ways USING gist (geom);")
    conn.commit()
    print(f"  si_track_ways loaded: {kept} kept ({skipped} skipped)", flush=True)

def load_relations(conn):
    print("Loading South India OSM hiking/foot relations...", flush=True)
    # Parse relation metadata + member way IDs from opl, and way geometries from geojsonseq
    def opl_unescape(s):
        return re.sub(r"%([0-9a-fA-F]+)%", lambda m: chr(int(m.group(1), 16)), s)

    # First collect all way geometries in si-rels.osm.pbf
    way_geom = {}
    proc = subprocess.Popen(
        ["osmium", "export", "-f", "geojsonseq", "-a", "id,type", f"{SCRATCH}/si-rels.osm.pbf"],
        stdout=subprocess.PIPE, text=True
    )
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        f = json.loads(line)
        p = f.get("properties", {})
        g = f.get("geometry", {})
        if p.get("@type") == "way" and g.get("type") == "LineString" and len(g.get("coordinates", [])) >= 2:
            way_geom[int(p["@id"])] = g["coordinates"]
    proc.wait()

    # Now parse relations
    res = subprocess.run(["osmium", "cat", "-t", "relation", "-f", "opl", f"{SCRATCH}/si-rels.osm.pbf"],
                         capture_output=True, text=True, check=True)
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS si_rel_trails;")
    cur.execute("""
        CREATE UNLOGGED TABLE si_rel_trails (
            rid bigint,
            name text,
            route text,
            network text,
            geom geometry(MultiLineString, 4326)
        );
    """)
    rows = []
    for line in res.stdout.splitlines():
        parts = line.split(" ")
        rid = int(parts[0][1:])
        tags = {}
        way_ids = []
        for p in parts:
            if p.startswith("T"):
                for kv in p[1:].split(","):
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        tags[k] = opl_unescape(v)
            elif p.startswith("M"):
                for mem in p[1:].split(","):
                    if mem.startswith("w"):
                        wid = int(mem[1:].split("@")[0])
                        way_ids.append(wid)
        route = tags.get("route", "")
        if route not in ("hiking", "foot", "mountaineering"):
            continue
        nm = (tags.get("name:en") or tags.get("name") or "").strip()
        if not nm or BAD_NAME_RE.search(nm):
            continue
        lines = [way_geom[wid] for wid in way_ids if wid in way_geom]
        if not lines:
            continue
        wkt = "SRID=4326;MULTILINESTRING(" + ",".join(
            "(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in l) + ")" for l in lines
        ) + ")"
        rows.append((rid, nm, route, tags.get("network", ""), wkt))
    cur.executemany("INSERT INTO si_rel_trails VALUES (%s,%s,%s,%s,st_geomfromewkt(%s))", rows)
    cur.execute("CREATE INDEX ON si_rel_trails USING gist (geom);")
    conn.commit()
    print(f"  si_rel_trails loaded: {len(rows)} relations with geometry", flush=True)

if __name__ == "__main__":
    conn = connect()
    load_nature(conn)
    load_tracks(conn)
    load_relations(conn)
    conn.close()
    print("DONE staging!", flush=True)
