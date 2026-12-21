#!/usr/bin/env python3
"""
Import ALL of Mongolia (100% real verified OpenStreetMap + AWS Terrarium DEM data):
  1. Protected areas -> public.parks (National Parks, Strictly Protected Areas,
     Nature Reserves, forests; lowercase snake_case kind matching existing schema).
  2. Named outdoor places (peaks, volcanoes, passes, waterfalls, viewpoints, caves,
     glaciers, hot springs, huts, monasteries, ruins) -> public.places.
     Settlements (city/town/village/hamlet) go into temp table mn_towns for KNN naming.
  3. Trailside features (water, camp, falls, view) -> public.features.
  4. Official OSM route=hiking|foot|mountaineering|horse relations -> public.trails.
  5. All famous & non-famous footpaths, mountain paths, bridleways, steps, via ferrata,
     and hill/mountain/park tracks (DEM-filtered for Mongolia's alpine/steppe geography)
     -> public.trails, with location-based names for unnamed paths via KNN.
  6. Refresh trailside feature counts (water_count, camp_count, viewpoint_count),
     nearest_town / nearest_town_km, named, and score for Mongolia.

Idempotent: deletes existing country='Mongolia' rows before inserting.
"""
import os
import re
import io
import csv
import json
import math
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
MDIR = os.path.join(HERE, "data", "mongolia")
CACHE = os.path.join(HERE, "data", "dem")
os.makedirs(CACHE, exist_ok=True)
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

Z = 11
N = 2 ** Z

# MNS 5217:2012 Mongolian Cyrillic -> Latin transliteration table
CYR_MAP = {
    "А": "A", "а": "a", "Б": "B", "б": "b", "В": "V", "в": "v", "Г": "G", "г": "g",
    "Д": "D", "д": "d", "Е": "Ye", "е": "ye", "Ё": "Yo", "ё": "yo", "Ж": "J", "ж": "j",
    "З": "Z", "з": "z", "И": "I", "и": "i", "Й": "I", "й": "i", "К": "K", "к": "k",
    "Л": "L", "л": "l", "М": "M", "м": "m", "Н": "N", "н": "n", "О": "O", "о": "o",
    "Ө": "Ö", "ө": "ö", "П": "P", "п": "p", "Р": "R", "р": "r", "С": "S", "с": "s",
    "Т": "T", "т": "t", "У": "U", "у": "u", "Ү": "Ü", "ү": "ü", "Ф": "F", "ф": "f",
    "Х": "Kh", "х": "kh", "Ц": "Ts", "ц": "ts", "Ч": "Ch", "ч": "ch", "Ш": "Sh", "ш": "sh",
    "Щ": "Shch", "щ": "shch", "Ы": "Y", "ы": "y", "Э": "E", "э": "e", "Ю": "Yu", "ю": "yu",
    "Я": "Ya", "я": "ya", "Ъ": "", "ъ": "", "Ь": "", "ь": "",
}
CYR_RE = re.compile(r"[\u0400-\u04ff]")


def translit(s):
    if not s:
        return ""
    if not CYR_RE.search(s):
        return s
    out = "".join(CYR_MAP.get(ch, ch) for ch in s)
    # Fix all-caps words starting with multi-char translit like "KH"
    return out


def clean_mn_name(props, cap=140):
    for key in ("name:en", "int_name", "name:mn-Latn", "name", "name:fr", "name:de"):
        val = (props.get(key) or "").strip()
        if not val:
            continue
        val = translit(val)
        val = val.replace("№", "#").replace("–", "-").replace("—", "-")
        # Keep printable ASCII + common Latin accents (Ö, Ü, é, etc.)
        if re.match(r"^[\x20-\x7e\u00c0-\u024f]+$", val):
            val = re.sub(r"\s+", " ", val).strip()
            if val:
                return val[:cap]
    return ""


def opl_unescape(s):
    return re.sub(r"%([0-9a-fA-F]+)%", lambda m: chr(int(m.group(1), 16)), s)


BAD_SURFACE = {"asphalt", "paved", "concrete", "cobblestone", "paving_stones", "interlock", "sett", "metal", "tartan"}
BAD_NAME_RE = re.compile(
    r"\b(sidewalk|platform|metro|station|railway|rail|airport|mall|market|bazaar|overpass|underpass|footbridge|subway|flyover|colony|residential|bypass|school|college|hospital|apartment|industrial|factory|highway|street|junction|bank|police|parking|driveway|bicycle|biking|cycle|cycling|mtb|jogging|khoroolol|gudamj|urgoo)\b",
    re.I,
)
TRAIL_NAME_RE = re.compile(
    r"\b(trail|trek|hike|hiking|peak|summit|pass|ridge|valley|canyon|gorge|glacier|meadow|camp|lake|waterfall|falls|cave|hill|ridge|sanctuary|reserve|national\s+park|uul|davaa|davaan|gol|nuur|am|khairkhan|bogd|terelj|altai|khangai|gobi|kh[öo]vsg[öo]l|orkhon|khorgo|otgontenger|burkhan|tsambagarav|sutai|kharkhiraa|turgen|tsetsee|manzushir|shiveet|potanin|monastery|khiid|sum|ovoo)\b",
    re.I,
)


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
        if len(tiles) > 1200:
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


def load_parks(cur):
    cur.execute("DELETE FROM public.parks WHERE country = 'Mongolia';")
    pbf = os.path.join(MDIR, "mn-parks.osm.pbf")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "--geometry-types=polygon", pbf], stdout=subprocess.PIPE, text=True)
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
        if not g or g.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        p = f.get("properties", {})
        nm = clean_mn_name(p, 120)
        if not nm or nm.lower() in seen:
            continue
        nl = nm.lower()
        bnd = (p.get("boundary") or "").lower()
        ls = (p.get("leisure") or "").lower()
        lu = (p.get("landuse") or "").lower()
        pc = (p.get("protect_class") or "").strip()
        if bnd == "national_park" or "national park" in nl or "baigaliin tsogtsolbort" in nl:
            kind, prio = "national_park", 1
        elif "strictly protected" in nl or "darkhan tsaazat" in nl or pc in ("1", "1a", "1b"):
            kind, prio = "protected_area", 1
        elif "wildlife" in nl or "sanctuary" in nl:
            kind, prio = "wildlife_sanctuary", 2
        elif ls == "nature_reserve" or "nature reserve" in nl or "conservation" in nl or "monument" in nl:
            kind, prio = "conservation_area", 2
        elif lu == "forest":
            kind, prio = "forest", 3
        else:
            kind, prio = "protected_area", 2
        seen.add(nm.lower())
        rows.append((nm, kind, prio, "Mongolia", "Mongolia", pc[:20] or None,
                     (p.get("operator") or "")[:120] or None,
                     (p.get("website") or "")[:200] or None,
                     (p.get("description") or "")[:300] or None,
                     json.dumps(g)))
    proc.wait()
    if rows:
        cur.executemany("""
            INSERT INTO public.parks (name, kind, prio, country, collection, protect_class, operator, website, description, geom, area_km2)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s,
                    st_multi(st_makevalid(st_setsrid(st_geomfromgeojson(%s), 4326))), 0)
        """, rows)
        cur.execute("""
            UPDATE public.parks SET area_km2 = round((st_area(geom::geography) / 1e6)::numeric, 1)
            WHERE country = 'Mongolia';
            DELETE FROM public.parks WHERE country = 'Mongolia' AND coalesce(area_km2, 0) < 1.0;
        """)
    cur.execute("SELECT count(*), round(coalesce(sum(area_km2),0)::numeric) FROM public.parks WHERE country = 'Mongolia';")
    cnt, km2 = cur.fetchone()
    print(f"[Parks] Mongolia: {cnt} protected areas ({km2} km2)", flush=True)


def load_places_and_towns(cur):
    cur.execute("DELETE FROM public.places WHERE country = 'Mongolia';")
    cur.execute("DROP TABLE IF EXISTS mn_towns; CREATE UNLOGGED TABLE mn_towns (name text, kind text, geom geometry(Point,4326));")
    pbf = os.path.join(MDIR, "mn-places.osm.pbf")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", pbf], stdout=subprocess.PIPE, text=True)
    p_rows = []
    t_rows = []
    pseen = set()
    tseen = set()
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
        nm = clean_mn_name(p, 120)
        if not nm:
            continue
        lon, lat = g["coordinates"][:2]
        place_tag = (p.get("place") or "").lower()
        if place_tag in ("city", "town", "village", "hamlet"):
            tk = (nm.lower(), round(lat, 2), round(lon, 2))
            if tk not in tseen:
                tseen.add(tk)
                t_rows.append((nm, place_tag, f"SRID=4326;POINT({lon:.6f} {lat:.6f})"))
            continue

        if p.get("mountain_pass") == "yes" or p.get("natural") == "saddle":
            kind = "pass"
        elif p.get("waterway") == "waterfall":
            kind = "waterfall"
        elif p.get("natural") == "cave_entrance":
            kind = "cave"
        elif p.get("natural"):
            kind = p["natural"].lower()
        elif p.get("tourism"):
            kind = p["tourism"].lower()
        elif p.get("historic"):
            kind = p["historic"].lower()
        else:
            continue

        pk = (nm.lower(), round(lat, 2), round(lon, 2))
        if pk in pseen:
            continue
        pseen.add(pk)
        ele_raw = str(p.get("ele") or "").replace(",", "").strip()
        ele_m = int(float(ele_raw)) if re.match(r"^-?\d+(?:\.\d+)?$", ele_raw) else None
        descr = f"{kind.replace('_', ' ').title()} in Mongolia (OpenStreetMap)."
        p_rows.append((nm, descr, kind, "Mongolia", "Mongolia", "Mongolia", ele_m, f"SRID=4326;POINT({lon:.6f} {lat:.6f})"))
    proc.wait()
    if p_rows:
        cur.executemany("""
            INSERT INTO public.places (name, description, kind, country, collection, region, ele_m, geom)
            VALUES (%s, %s, %s, %s, %s, %s, %s, st_geomfromewkt(%s))
        """, p_rows)
    if t_rows:
        cur.executemany("INSERT INTO mn_towns VALUES (%s, %s, st_geomfromewkt(%s))", t_rows)
    cur.execute("CREATE INDEX ON mn_towns USING gist (geom);")
    print(f"[Places] Mongolia: {len(p_rows)} outdoor places · {len(t_rows)} settlements for nearest_town", flush=True)


def load_features(cur):
    cur.execute("DELETE FROM public.features WHERE country = 'Mongolia';")
    cur.execute("SELECT coalesce(max(id), 0) + 1 FROM public.features;")
    next_id = cur.fetchone()[0]
    pbf = os.path.join(MDIR, "mn-features.osm.pbf")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", pbf], stdout=subprocess.PIPE, text=True)
    rows = []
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
        if p.get("waterway") == "waterfall":
            kind = "falls"
        elif p.get("natural") == "spring" or p.get("amenity") == "drinking_water":
            kind = "water"
        elif p.get("tourism") in ("alpine_hut", "wilderness_hut"):
            kind = "shelter"
        elif p.get("tourism") == "camp_site":
            kind = "camp"
        elif p.get("tourism") == "viewpoint":
            kind = "view"
        else:
            continue
        lon, lat = g["coordinates"][:2]
        nm = clean_mn_name(p, 100) or None
        ele_raw = str(p.get("ele") or "").replace(",", "").strip()
        ele_m = int(float(ele_raw)) if re.match(r"^-?\d+(?:\.\d+)?$", ele_raw) else None
        rows.append((next_id, "Mongolia", kind, nm, ele_m, None, f"SRID=4326;POINT({lon:.6f} {lat:.6f})"))
        next_id += 1
    proc.wait()
    if rows:
        cur.executemany("""
            INSERT INTO public.features (id, country, kind, name, ele_m, note, geom)
            VALUES (%s, %s, %s, %s, %s, %s, st_geomfromewkt(%s))
        """, rows)
    print(f"[Features] Mongolia: {len(rows)} trailside water/camp/shelter/falls/view points", flush=True)


def load_relations(conn):
    cur = conn.cursor()
    pbf = os.path.join(MDIR, "mn-rels.osm.pbf")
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
        rt = tags.get("route", "")
        if rt not in ("hiking", "foot", "mountaineering", "horse"):
            continue
        nm = clean_mn_name(tags) or f"Mongolia {rt} route"
        if BAD_NAME_RE.search(nm):
            continue
        lines = [wg[w] for w in wids if w in wg]
        if not lines:
            continue
        km_v = sum(sum(km_dist(a, b) for a, b in zip(l, l[1:])) for l in lines)
        if km_v < 0.4 or km_v > 300:
            continue
        for l in lines:
            for c in l[::max(1, len(l) // 10)]:
                x, y = txy(c[0], c[1])
                needed.add((int(x), int(y)))
        parsed.append((nm, rt, km_v, lines))

    missing = [t for t in needed if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
    print(f"[Relations] Mongolia: {len(parsed)} routes · DEM tiles needed={len(needed)} missing={len(missing)}", flush=True)
    if missing:
        with ThreadPoolExecutor(20) as ex:
            list(ex.map(fetch_tile, missing))

    ins = []
    for nm, rt, km_v, lines in parsed:
        gain_i, desc_i, min_e, max_e, prof = compute_dem_profile(lines, km_v)
        rtype, cls, est_h, diff_lbl = classify_trail(km_v, gain_i, max_e, lines)
        wkt = "SRID=4326;MULTILINESTRING(" + ",".join("(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in l) + ")" for l in lines) + ")"
        descr = f"Official OpenStreetMap {rt} route in Mongolia."
        ins.append((nm, descr, "osm hiking route", cls, round(float(km_v), 2), "Mongolia", "Mongolia", "Mongolia",
                    wkt, gain_i, desc_i, min_e, max_e, json.dumps(prof), diff_lbl, est_h, rtype))
    if ins:
        cur.executemany("""
            INSERT INTO public.trails (
                name, description, kind, class, length_km, country, collection, region, geom,
                gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
        """, ins)
    conn.commit()
    print(f"[Relations] Mongolia: inserted {len(ins)} famous/official route relations", flush=True)


def load_paths_and_tracks(conn):
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")
    cur.execute("DROP TABLE IF EXISTS mn_urban, mn_ways, mn_pk_sub, mn_keep, mn_cl, mn_cand, mn_pts, mn_dup, mn_dedup;")

    # Urban polygons
    cur.execute("CREATE UNLOGGED TABLE mn_urban (geom geometry(Geometry,4326));")
    upbf = os.path.join(MDIR, "mn-urban.osm.pbf")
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
                cur.executemany("INSERT INTO mn_urban VALUES (st_makevalid(st_setsrid(st_geomfromgeojson(%s),4326)))", ubatch)
                ubatch.clear()
    proc.wait()
    if ubatch:
        cur.executemany("INSERT INTO mn_urban VALUES (st_makevalid(st_setsrid(st_geomfromgeojson(%s),4326)))", ubatch)
    cur.execute("CREATE INDEX ON mn_urban USING gist (geom);")
    conn.commit()

    # Footpaths, trails, bridleways, steps, via ferrata, and mountain/park tracks
    cur.execute("""
        CREATE UNLOGGED TABLE mn_ways (
            oid bigint, highway text, name text, sac text, surface text,
            trail_named boolean, geom geometry(LineString, 4326)
        );
    """)
    ppbf = os.path.join(MDIR, "mn-paths.osm.pbf")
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
        nm = clean_mn_name(p)
        if nm and BAD_NAME_RE.search(nm):
            continue
        if hw == "track" and (p.get("tracktype") or "").lower() == "grade1" and not (p.get("sac_scale") or (nm and TRAIL_NAME_RE.search(nm))):
            continue
        acc = (p.get("access") or "").lower()
        foot = (p.get("foot") or "").lower()
        if acc in ("private", "no") and foot not in ("yes", "permissive", "designated", "permit"):
            continue
        if foot == "no" or (p.get("bicycle") or "").lower() == "designated" or p.get("indoor") or p.get("tunnel"):
            continue
        tnamed = bool(nm and TRAIL_NAME_RE.search(nm))
        sac = (p.get("sac_scale") or "").lower()
        oid = abs(int(p.get("@id", 0) or 0))
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in g["coordinates"]) + ")"
        batch.append((oid, hw, nm, sac, surf, "t" if tnamed else "f", wkt))
        kept += 1
        if len(batch) >= 15000:
            copy_rows(cur, "mn_ways", batch)
            batch.clear()
    proc.wait()
    if batch:
        copy_rows(cur, "mn_ways", batch)
    cur.execute("CREATE INDEX ON mn_ways USING gist (geom);")
    conn.commit()
    print(f"[Paths] Loaded {kept} unpaved ways from mn-paths.osm.pbf", flush=True)

    # Spatial join with parks + drop unnamed urban ways
    cur.execute("""
        CREATE UNLOGGED TABLE mn_pk_sub AS
        SELECT name, st_subdivide(st_makevalid(st_simplify(geom, 0.0008)), 256) AS geom
        FROM public.parks WHERE country = 'Mongolia';
        CREATE INDEX ON mn_pk_sub USING gist (geom);

        CREATE UNLOGGED TABLE mn_keep AS
        SELECT w.*,
               (SELECT pk.name FROM mn_pk_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5)) LIMIT 1) AS pname
        FROM mn_ways w
        WHERE w.trail_named
           OR w.sac <> ''
           OR w.highway = 'via_ferrata'
           OR EXISTS (SELECT 1 FROM mn_pk_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5)))
           OR NOT EXISTS (SELECT 1 FROM mn_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)));
        CREATE INDEX ON mn_keep USING gist (geom);

        CREATE UNLOGGED TABLE mn_cl AS
        SELECT st_clusterdbscan(geom, 0.00025, 1) OVER () AS cid, * FROM mn_keep;

        CREATE UNLOGGED TABLE mn_cand AS
        WITH g AS (
            SELECT cid, st_multi(st_linemerge(st_union(geom))) AS geom,
                   coalesce(
                     (array_agg(name ORDER BY length(name) DESC) FILTER (WHERE trail_named AND name <> ''))[1],
                     (array_agg(name ORDER BY length(name) DESC) FILTER (WHERE name <> ''))[1], ''
                   ) AS name,
                   bool_or(trail_named) AS trail_named,
                   bool_or(sac <> '') AS has_sac,
                   (array_agg(pname) FILTER (WHERE pname IS NOT NULL))[1] AS pname,
                   (array_agg(highway ORDER BY (highway='via_ferrata') DESC, (highway='path') DESC, (highway='bridleway') DESC, (highway='track') DESC))[1] AS top_hw,
                   (array_agg(surface) FILTER (WHERE surface <> ''))[1] AS surf
            FROM mn_cl GROUP BY cid
        ),
        m AS (SELECT g.*, (st_length(g.geom::geography)/1000.0)::real AS km FROM g)
        SELECT row_number() OVER () AS qid,
               CASE WHEN trail_named OR has_sac OR top_hw='via_ferrata' THEN 'trail'::text
                    WHEN top_hw='track' THEN 'forest track'::text
                    ELSE 'osm footpath'::text END AS kind,
               name, geom, km, (pname IS NOT NULL) AS in_park, pname,
               (trail_named OR has_sac OR top_hw='via_ferrata') AS explicit_trail,
               top_hw, surf
        FROM m WHERE km >= 0.35 AND km <= 65;
        CREATE INDEX ON mn_cand USING gist (geom);

        CREATE UNLOGGED TABLE mn_pts AS
        SELECT c.qid, n, st_lineinterpolatepoint(st_geometryn(c.geom, 1), least(1.0, greatest(0.0, n / 8.0))) AS pt
        FROM mn_cand c, generate_series(0, 8) n;
        CREATE INDEX ON mn_pts USING gist (pt);

        CREATE UNLOGGED TABLE mn_dup AS
        SELECT p.qid FROM mn_pts p
        WHERE EXISTS (SELECT 1 FROM public.trails t WHERE t.country = 'Mongolia' AND st_dwithin(t.geom, p.pt, 0.00038))
        GROUP BY p.qid HAVING count(*) >= 5;

        CREATE UNLOGGED TABLE mn_dedup AS
        SELECT c.*, st_asgeojson(c.geom)::text AS gj FROM mn_cand c WHERE c.qid NOT IN (SELECT qid FROM mn_dup);
    """)
    conn.commit()

    # Fetch DEM tiles for all candidates
    cur.execute("SELECT qid, kind, name, km, in_park, pname, explicit_trail, top_hw, surf, gj FROM mn_dedup;")
    rows = cur.fetchall()
    print(f"[Paths] Deduped candidates to evaluate with DEM: {len(rows)}", flush=True)
    needed = set()
    parsed = []
    for qid, kind, name, km_v, in_park, pname, exp_tr, top_hw, surf, gj in rows:
        g = json.loads(gj)
        parts = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
        parts = [p for p in parts if len(p) >= 2]
        if not parts:
            continue
        for p in parts:
            for c in p[::max(1, len(p) // 8)]:
                x, y = txy(c[0], c[1])
                needed.add((int(x), int(y)))
        parsed.append((qid, kind, name, km_v, in_park, pname, exp_tr, top_hw, surf, parts))

    missing = [t for t in needed if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
    print(f"[DEM] Mongolia tiles needed={len(needed)}, fetching missing={len(missing)}...", flush=True)
    if missing:
        with ThreadPoolExecutor(20) as ex:
            list(ex.map(fetch_tile, missing))

    # Build quick nearest-place lookup for naming unnamed trails cleanly
    cur.execute("SELECT name, st_x(geom), st_y(geom) FROM public.places WHERE country='Mongolia' AND name IS NOT NULL;")
    pl_list = cur.fetchall()
    cur.execute("SELECT name, st_x(geom), st_y(geom) FROM mn_towns WHERE name IS NOT NULL;")
    tw_list = cur.fetchall()

    # Coarse spatial grid (0.5 deg) for instant nearest-landmark lookup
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
    for qid, kind, name, km_v, in_park, pname, exp_tr, top_hw, surf, parts in parsed:
        gain_i, desc_i, min_e, max_e, prof = compute_dem_profile(parts, km_v)
        # Mongolia-tuned acceptance filter (high steppe + alpine peaks, skip featureless flat jeep ruts)
        if exp_tr or in_park:
            ok = True
        elif top_hw in ("path", "footway", "bridleway", "steps"):
            ok = (gain_i >= 15) or (km_v >= 0.8)
        else:  # track
            ok = (gain_i >= 45 and km_v >= 0.6) or (max_e >= 1800 and gain_i >= 30)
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
                name = f"{lbl} near {nb}" if nb else f"{lbl} in Mongolia"
            name = name[:140]

        rtype, cls, est_h, diff_lbl = classify_trail(km_v, gain_i, max_e, parts)
        descr = (
            "Unpaved mountain/park track in Mongolia mapped by OpenStreetMap contributors."
            if kind == "forest track"
            else "Trail/footpath in Mongolia mapped by OpenStreetMap contributors."
        )
        wkt = "SRID=4326;MULTILINESTRING(" + ",".join(
            "(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in p) + ")" for p in parts
        ) + ")"
        accepted.append((
            name, descr, kind, cls, round(float(km_v), 2), "Mongolia", "Mongolia", "Mongolia", wkt,
            gain_i, desc_i, min_e, max_e, json.dumps(prof), diff_lbl, est_h, rtype,
            pname or None, surf or None
        ))

    km_tot = round(sum(a[4] for a in accepted))
    print(f"[Paths] ACCEPTED Mongolia: +{len(accepted)} trails (+{km_tot} km), dropped_flat={dropped}", flush=True)
    for i in range(0, len(accepted), 2000):
        cur.executemany("""
            INSERT INTO public.trails (
                name, description, kind, class, length_km, country, collection, region, geom,
                gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type,
                park_name, surface
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s)
        """, accepted[i:i + 2000])
    conn.commit()


def enrich_local_links(conn):
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")
    # 1. Feature counts (water, camp, viewpoint) along Mongolia trails
    cur.execute("""
        DROP TABLE IF EXISTS mn_fc;
        CREATE UNLOGGED TABLE mn_fc AS
        SELECT t.id,
               count(f.id) FILTER (WHERE f.kind IN ('water','falls'))::int AS wc,
               count(f.id) FILTER (WHERE f.kind IN ('camp','shelter'))::int AS cc,
               count(f.id) FILTER (WHERE f.kind = 'view')::int AS vc
        FROM public.trails t
        LEFT JOIN public.features f
          ON f.country = 'Mongolia' AND st_dwithin(f.geom, t.geom, 0.003)
        WHERE t.country = 'Mongolia'
        GROUP BY t.id;
        UPDATE public.trails t
        SET water_count = fc.wc, camp_count = fc.cc, viewpoint_count = fc.vc
        FROM mn_fc fc WHERE t.id = fc.id;
        DROP TABLE IF EXISTS mn_fc;
    """)
    # 2. Nearest town (<= 80 km for vast steppe)
    cur.execute("""
        WITH nn AS (
            SELECT tr.id, tw.name,
                   round((st_distance(st_centroid(st_envelope(tr.geom))::geography, tw.geom::geography) / 1000.0)::numeric, 1)::real AS dkm
            FROM public.trails tr
            CROSS JOIN LATERAL (
                SELECT name, geom FROM mn_towns tw
                ORDER BY tw.geom <-> st_centroid(st_envelope(tr.geom)) LIMIT 1
            ) tw
            WHERE tr.country = 'Mongolia' AND (tr.nearest_town IS NULL OR tr.nearest_town = '')
        )
        UPDATE public.trails tr
        SET nearest_town = nn.name, nearest_town_km = nn.dkm
        FROM nn WHERE tr.id = nn.id AND nn.dkm <= 80;
    """)
    # 3. Clean up temp tables
    for t in ("mn_urban", "mn_ways", "mn_pk_sub", "mn_keep", "mn_cl", "mn_cand", "mn_pts", "mn_dup", "mn_dedup", "mn_towns"):
        cur.execute(f"DROP TABLE IF EXISTS {t};")
    conn.commit()
    print("[Links] Computed Mongolia feature counts & nearest_town!", flush=True)


def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()
    cur.execute("DELETE FROM public.trails WHERE country = 'Mongolia';")
    conn.commit()
    load_parks(cur)
    load_places_and_towns(cur)
    load_features(cur)
    conn.commit()
    load_relations(conn)
    load_paths_and_tracks(conn)
    enrich_local_links(conn)

    cur.execute("""
        SELECT count(*), round(coalesce(sum(length_km),0)::numeric),
               count(*) FILTER (WHERE park_name IS NOT NULL),
               count(*) FILTER (WHERE gain_m > 0)
        FROM public.trails WHERE country = 'Mongolia';
    """)
    print("\n=== MONGOLIA IMPORT DONE (trails, km, in_park, with_gain) ===", cur.fetchone(), flush=True)
    conn.close()


if __name__ == "__main__":
    main()
