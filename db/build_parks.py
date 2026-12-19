#!/usr/bin/env python3
"""
Build persistent, vector-tile-ready `public.parks` table of National Parks,
Wildlife Sanctuaries, Tiger Reserves, Conservation Areas, Nature Reserves,
and Named Reserve Forests across all 5 countries (India, Nepal, Bhutan, Sri Lanka, Cambodia).

Also pulls real OSM tags (wikipedia, wikidata, operator, website, protect_class, description),
computes area_km2, fetches verified Wikipedia stories for parks, and updates `park_name`
on `trails` and `places` across all 5 countries.
"""
import os, json, re, time, math, subprocess, io, csv, urllib.request, urllib.parse
import psycopg2
from psycopg2.extras import execute_batch

SCRATCH = "/home/piyushmishra/.gemini/antigravity-cli/brain/060abdca-14f5-42f4-a2dc-b18b0fe639ec/scratch"
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(HERE, "data", "wiki")
os.makedirs(CACHE_DIR, exist_ok=True)
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

SOURCES = [
    ("India", f"{SCRATCH}/in-parks.osm.pbf"),
    ("Nepal", f"{SCRATCH}/np-parks.osm.pbf"),
    ("Bhutan", f"{SCRATCH}/bt-parks.osm.pbf"),
    ("Sri Lanka", f"{SCRATCH}/sl-parks.osm.pbf"),
    ("Cambodia", f"{SCRATCH}/kh-parks.osm.pbf"),
]

def clean_name(props):
    nm = (props.get("name:en") or props.get("name") or "").strip()
    if not nm or len(nm) < 3 or not re.match(r"^[\x20-\x7e\u00c0-\u024f]+$", nm):
        return ""
    return nm

def classify_park(p, nm):
    b = (p.get("boundary") or "").lower()
    l = (p.get("leisure") or "").lower()
    pt = (p.get("protection_title") or "").lower()
    low = (nm + " " + pt).lower()
    if "tiger reserve" in low:
        return "tiger_reserve", 1
    if b == "national_park" or "national park" in low:
        return "national_park", 1
    if "wildlife sanctuary" in low or "bird sanctuary" in low or "sanctuary" in low:
        return "wildlife_sanctuary", 1
    if "biosphere" in low or "conservation area" in low or "conservation forest" in low:
        return "conservation_area", 2
    if "reserve forest" in low or "reserved forest" in low or re.search(r"\b(rf|r\.f\.|state forest|protected forest)\b", low):
        return "reserve_forest", 2
    if b == "protected_area" or l == "nature_reserve":
        return "protected_area", 2
    return "forest", 3

def parse_wiki_tag(w):
    if not w:
        return ""
    w = w.strip()
    if w.startswith("en:"):
        return w[3:].strip()
    if ":" not in w:
        return w
    return ""

def load_parks(conn):
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")
    cur.execute("""
        DROP TABLE IF EXISTS parks_raw, parks CASCADE;
        CREATE UNLOGGED TABLE parks_raw (
            country text, name text, kind text, prio int,
            protect_class text, operator text, website text,
            osm_desc text, wiki_hint text, wikidata text, gj text
        );
    """)
    total = 0
    for country, pbf in SOURCES:
        if not os.path.exists(pbf):
            print(f"  WARNING: missing {pbf}", flush=True)
            continue
        proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", pbf], stdout=subprocess.PIPE, text=True)
        buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n"); n = 0
        for line in proc.stdout:
            line = line.strip().lstrip("\x1e")
            if not line: continue
            f = json.loads(line); g = f.get("geometry")
            if not g or g.get("type") not in ("Polygon", "MultiPolygon"): continue
            p = f.get("properties", {})
            nm = clean_name(p)
            if not nm: continue
            kind, prio = classify_park(p, nm)
            w.writerow([
                country, nm, kind, prio,
                (p.get("protect_class") or "")[:16],
                (p.get("operator") or "")[:120],
                (p.get("website") or "")[:200],
                (p.get("description") or p.get("note") or "")[:400],
                parse_wiki_tag(p.get("wikipedia") or ""),
                (p.get("wikidata") or "")[:32],
                json.dumps(g),
            ])
            n += 1; total += 1
            if n % 2000 == 0:
                buf.seek(0)
                cur.copy_expert("COPY parks_raw FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
                buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
        proc.wait()
        if buf.tell():
            buf.seek(0)
            cur.copy_expert("COPY parks_raw FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
        print(f"  {country}: loaded {n} named park/reserve/forest polygons", flush=True)

    # Deduplicate/dissolve multi-part polygons sharing (country, name, kind) and compute area_km2 + state collection
    cur.execute("""
        CREATE TABLE parks (
            id serial PRIMARY KEY,
            name text NOT NULL,
            kind text NOT NULL,
            prio int NOT NULL,
            country text NOT NULL,
            collection text,
            area_km2 real,
            protect_class text,
            operator text,
            website text,
            description text,
            wiki_title text,
            wiki_url text,
            story text,
            trails_count int DEFAULT 0,
            places_count int DEFAULT 0,
            geom geometry(MultiPolygon, 4326) NOT NULL
        );

        WITH valid AS (
            SELECT country, name, kind, min(prio) AS prio,
                   max(nullif(protect_class,'')) AS protect_class,
                   max(nullif(operator,'')) AS operator,
                   max(nullif(website,'')) AS website,
                   max(nullif(osm_desc,'')) AS osm_desc,
                   max(nullif(wiki_hint,'')) AS wiki_hint,
                   st_collectionextract(st_makevalid(st_setsrid(st_geomfromgeojson(gj), 4326)), 3) AS g
            FROM parks_raw
            GROUP BY country, name, kind, gj
        ),
        grouped AS (
            SELECT country, name, kind, min(prio) AS prio,
                   max(protect_class) AS protect_class,
                   max(operator) AS operator,
                   max(website) AS website,
                   max(osm_desc) AS osm_desc,
                   max(wiki_hint) AS wiki_hint,
                   st_multi(st_collectionextract(st_makevalid(st_unaryunion(st_collect(g))), 3)) AS geom
            FROM valid
            WHERE NOT st_isempty(g)
            GROUP BY country, name, kind
        )
        INSERT INTO parks (name, kind, prio, country, area_km2, protect_class, operator, website, description, wiki_title, geom)
        SELECT name, kind, prio, country,
               round((st_area(geom::geography) / 1e6)::numeric, 2)::real,
               protect_class, operator, website, osm_desc, wiki_hint, geom
        FROM grouped
        WHERE NOT st_isempty(geom)
          AND st_area(geom::geography) >= 50000;  -- >= 0.05 km² (5 hectares)

        DROP TABLE parks_raw;
        CREATE INDEX parks_geom_idx ON parks USING gist (geom);
        CREATE INDEX parks_country_idx ON parks (country, collection);
        CREATE INDEX parks_kind_idx ON parks (kind);
        GRANT SELECT ON parks TO web_anon;
    """)

    # Assign collection (state for India, country name otherwise)
    cur.execute("""
        UPDATE parks p SET collection = CASE
            WHEN p.country <> 'India' THEN p.country
            ELSE coalesce(
                (SELECT CASE s.iso WHEN 'IN-AN' THEN 'Andaman and Nicobar' WHEN 'IN-JK' THEN 'Jammu and Kashmir' ELSE s.name END
                 FROM osm_state s WHERE st_intersects(s.geom, st_pointonsurface(p.geom)) LIMIT 1),
                CASE WHEN st_x(st_pointonsurface(p.geom)) BETWEEN 91.5 AND 97.5 AND st_y(st_pointonsurface(p.geom)) BETWEEN 26.6 AND 29.6
                     THEN 'Arunachal Pradesh' ELSE 'India' END
            )
        END;
    """)
    conn.commit()
    cur.execute("SELECT country, kind, count(*), round(sum(area_km2)::numeric) AS km2 FROM parks GROUP BY 1, 2 ORDER BY 1, 3 DESC;")
    print("\n=== public.parks SUMMARY ===")
    for r in cur.fetchall():
        print(" ", r)

def enrich_parks_wiki(conn):
    cur = conn.cursor()
    cur.execute("SELECT id, name, country, collection, wiki_title, st_x(st_pointonsurface(geom)), st_y(st_pointonsurface(geom)) FROM parks;")
    parks = cur.fetchall()
    cache_path = os.path.join(CACHE_DIR, "wiki_cache.json")
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}

    titles = set()
    for _, nm, _, _, wh, _, _ in parks:
        if wh: titles.add(wh)
        titles.add(nm)
    todo = sorted(t for t in titles if t not in cache)
    print(f"Fetching Wikipedia summaries for {len(todo)} uncached park titles...", flush=True)
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        q = urllib.parse.urlencode({
            "action": "query", "format": "json", "redirects": 1,
            "prop": "extracts|coordinates|info|pageprops",
            "exintro": 1, "explaintext": 1, "exsentences": 4, "exlimit": "max",
            "inprop": "url", "ppprop": "disambiguation", "titles": "|".join(batch),
        })
        try:
            req = urllib.request.Request(
                "https://en.wikipedia.org/w/api.php?" + q,
                headers={"User-Agent": "BroKnowsATrail/1.0 (https://github.com/Piyushmishra29/bro-knows-a-trail)"},
            )
            d = json.loads(urllib.request.urlopen(req, timeout=30).read())
            qq = d.get("query", {})
            norm = {x["from"]: x["to"] for x in qq.get("normalized", [])}
            redir = {x["from"]: x["to"] for x in qq.get("redirects", [])}
            by_t = {}
            for pg in qq.get("pages", {}).values():
                if "missing" in pg: continue
                ext = re.sub(r"\s+", " ", (pg.get("extract") or "")).strip()
                if len(ext) > 700:
                    cut = ext[:700].rfind(". ")
                    ext = ext[:cut + 1] if cut > 200 else ext[:697] + "..."
                coords = (pg.get("coordinates") or [{}])[0]
                by_t[pg["title"]] = {
                    "title": pg["title"], "url": pg.get("fullurl", ""), "extract": ext,
                    "lat": coords.get("lat"), "lon": coords.get("lon"),
                    "disambig": "disambiguation" in (pg.get("pageprops") or {}),
                }
            for orig in batch:
                t = redir.get(norm.get(orig, orig), norm.get(orig, orig))
                cache[orig] = by_t.get(t)
        except Exception:
            pass
        time.sleep(0.2)
    with open(cache_path, "w") as f:
        json.dump(cache, f)

    PARK_RE = re.compile(r"\b(national park|wildlife sanctuary|tiger reserve|biosphere|forest|conservation|sanctuary|reserve|protected area|mountain|hill|valley|wetland|mangrove|park)\b", re.I)
    up = []
    for pid, nm, country, coll, wh, lon, lat in parks:
        cand = [wh, nm] if wh else [nm]
        best = None
        for t in cand:
            pg = cache.get(t)
            if not pg or pg.get("disambig") or not pg.get("extract") or len(pg["extract"]) < 60:
                continue
            if not PARK_RE.search(pg["extract"]):
                continue
            plat, plon = pg.get("lat"), pg.get("lon")
            if plat is not None and plon is not None:
                dy = (plat - lat) * 111.0; dx = (plon - lon) * 111.0 * math.cos(math.radians(lat))
                if math.hypot(dx, dy) > 80:
                    continue
            else:
                low = pg["extract"].lower()
                if country.lower() not in low and (not coll or coll.lower() not in low):
                    continue
            best = pg; break
        if best:
            up.append((best["title"], best["url"], best["extract"], pid))
        elif wh:
            up.append((None, None, None, pid))
    execute_batch(cur, "UPDATE parks SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s", up, page_size=500)
    conn.commit()
    print(f"Verified Wikipedia stories attached to parks: {sum(1 for x in up if x[2])}", flush=True)

def link_parks_to_trails_and_places(conn):
    cur = conn.cursor()
    cur.execute("""
        SET work_mem = '512MB';
        DROP TABLE IF EXISTS parks_sub;
        CREATE UNLOGGED TABLE parks_sub AS
        SELECT id, name, prio, st_subdivide(geom, 128) AS geom FROM parks;
        CREATE INDEX ON parks_sub USING gist (geom);

        WITH tp AS (
            SELECT t.id, p.name
            FROM trails t
            JOIN LATERAL (
                SELECT name FROM parks_sub p
                WHERE st_intersects(p.geom, st_pointonsurface(t.geom))
                ORDER BY p.prio, length(p.name) DESC LIMIT 1
            ) p ON true
        )
        UPDATE trails t SET park_name = tp.name FROM tp WHERE t.id = tp.id;

        WITH pp AS (
            SELECT pl.id, p.name
            FROM places pl
            JOIN LATERAL (
                SELECT name FROM parks_sub p
                WHERE st_intersects(p.geom, pl.geom)
                ORDER BY p.prio, length(p.name) DESC LIMIT 1
            ) p ON true
        )
        UPDATE places pl SET park_name = pp.name FROM pp WHERE pl.id = pp.id;

        -- Update trail & place counts per park (fast grouped CTE)
        WITH tc AS (SELECT country, park_name, count(*) n FROM trails WHERE park_name IS NOT NULL GROUP BY 1,2),
             pc AS (SELECT country, park_name, count(*) n FROM places WHERE park_name IS NOT NULL GROUP BY 1,2)
        UPDATE parks pk SET
            trails_count = coalesce((SELECT n FROM tc WHERE tc.country = pk.country AND tc.park_name = pk.name), 0),
            places_count = coalesce((SELECT n FROM pc WHERE pc.country = pk.country AND pc.park_name = pk.name), 0);

        DROP TABLE parks_sub;
        ANALYZE parks; ANALYZE trails; ANALYZE places;
    """)
    conn.commit()
    cur.execute("SELECT count(*) FROM trails WHERE park_name IS NOT NULL;")
    tc = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM places WHERE park_name IS NOT NULL;")
    pc = cur.fetchone()[0]
    print(f"Linked park_name across all 5 countries: {tc} trails, {pc} places!", flush=True)

if __name__ == "__main__":
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    load_parks(conn)
    enrich_parks_wiki(conn)
    link_parks_to_trails_and_places(conn)
    conn.close()
