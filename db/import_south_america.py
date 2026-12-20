#!/usr/bin/env python3
"""
Continent-safe South America OSM + AWS Terrarium DEM importer (all 12 countries).
Reuses the proven fast Australia architecture:
  - 0.25 x 0.25 deg grid-partitioned st_clusterdbscan
  - pre-merge count(*) <= 300 & length BETWEEN 0.30 and 70 km guard
  - st_multi(st_linemerge(st_collect(c.geom))) (zero GEOS noding stalls!)
  - tiny indexed sa_rel dedup table scoped ONLY to [country] + dedup_against
  - separate per-stage commits & clear progress logging
  - sa_* unlogged temp tables only, cleaned after every country

Idempotent per country: deletes existing rows for the target country before inserting.
Never modifies or deletes any other country.
"""
import argparse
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
DATA_DIR = os.path.join(HERE, "data")
CACHE = os.path.join(DATA_DIR, "dem")
os.makedirs(CACHE, exist_ok=True)
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

Z = 11
N = 2 ** Z

# Ordered smallest -> largest (Brazil last). Distinct hero photo codes (no r-ar/r-br/r-ch/r-py collisions!).
COUNTRIES = {
    "guyana": {
        "country": "Guyana",
        "url": "https://download.geofabrik.de/south-america/guyana/guyana-latest.osm.pbf",
        "photo_code": "r-gy",
        "dedup_against": [],
        "town_max_km": 80,
    },
    "suriname": {
        "country": "Suriname",
        "url": "https://download.geofabrik.de/south-america/suriname/suriname-latest.osm.pbf",
        "photo_code": "r-sr",
        "dedup_against": ["Guyana"],
        "town_max_km": 80,
    },
    "uruguay": {
        "country": "Uruguay",
        "url": "https://download.geofabrik.de/south-america/uruguay/uruguay-latest.osm.pbf",
        "photo_code": "r-uy",
        "dedup_against": [],
        "town_max_km": 60,
    },
    "ecuador": {
        "country": "Ecuador",
        "url": "https://download.geofabrik.de/south-america/ecuador/ecuador-latest.osm.pbf",
        "photo_code": "r-ec",
        "dedup_against": [],
        "town_max_km": 50,
    },
    "venezuela": {
        "country": "Venezuela",
        "url": "https://download.geofabrik.de/south-america/venezuela/venezuela-latest.osm.pbf",
        "photo_code": "r-ve",
        "dedup_against": ["Guyana"],
        "town_max_km": 60,
    },
    "paraguay": {
        "country": "Paraguay",
        "url": "https://download.geofabrik.de/south-america/paraguay/paraguay-latest.osm.pbf",
        "photo_code": "r-pry",
        "dedup_against": [],
        "town_max_km": 60,
    },
    "bolivia": {
        "country": "Bolivia",
        "url": "https://download.geofabrik.de/south-america/bolivia/bolivia-latest.osm.pbf",
        "photo_code": "r-bo",
        "dedup_against": ["Paraguay"],
        "town_max_km": 60,
    },
    "peru": {
        "country": "Peru",
        "url": "https://download.geofabrik.de/south-america/peru/peru-latest.osm.pbf",
        "photo_code": "r-pe",
        "dedup_against": ["Ecuador", "Bolivia"],
        "town_max_km": 60,
    },
    "colombia": {
        "country": "Colombia",
        "url": "https://download.geofabrik.de/south-america/colombia/colombia-latest.osm.pbf",
        "photo_code": "r-co",
        "dedup_against": ["Ecuador", "Peru", "Venezuela"],
        "town_max_km": 50,
    },
    "chile": {
        "country": "Chile",
        "url": "https://download.geofabrik.de/south-america/chile/chile-latest.osm.pbf",
        "photo_code": "r-chl",
        "dedup_against": ["Peru", "Bolivia"],
        "town_max_km": 60,
    },
    "argentina": {
        "country": "Argentina",
        "url": "https://download.geofabrik.de/south-america/argentina/argentina-latest.osm.pbf",
        "photo_code": "r-arg",
        "dedup_against": ["Chile", "Bolivia", "Paraguay", "Uruguay"],
        "town_max_km": 80,
    },
    "brazil": {
        "country": "Brazil",
        "url": "https://download.geofabrik.de/south-america/brazil/brazil-latest.osm.pbf",
        "photo_code": "r-bra",
        "dedup_against": ["Argentina", "Uruguay", "Paraguay", "Bolivia", "Peru", "Colombia", "Venezuela", "Guyana", "Suriname"],
        "town_max_km": 80,
    },
}

DEFAULT_ORDER = list(COUNTRIES.keys())

LATIN_OK_RE = re.compile(r"^[\x20-\x7e\u00c0-\u024f]+$")
NAME_KEYS = ("name:en", "int_name", "name:es", "name:pt", "alt_name:en", "name")
BAD_SURFACE = {
    "asphalt", "paved", "concrete", "cobblestone", "paving_stones", "interlock", "sett", "metal", "tartan"
}
BAD_NAME_RE = re.compile(
    r"\b(sidewalk|platform|metro|station|railway|rail|airport|mall|market|bazaar|overpass|underpass|"
    r"footbridge|subway|flyover|colony|residential|bypass|school|college|hospital|apartment|"
    r"industrial|factory|highway|street|junction|bank|police|parking|driveway|bicycle|biking|"
    r"cycle|cycling|cycleway|mtb|calle|avenida|rua|estrada|rodovia|ciclovia|ciclorruta|"
    r"vereda\s+urbana|pasaje|puente\s+peatonal|autopista)\b",
    re.I,
)
TRAIL_RE = re.compile(
    r"\b(trail|track|trek|hike|hiking|sendero|camino|trilha|ruta|circuito|traves[ií]a|travessia|"
    r"cumbre|cerro|pico|nevado|volc[aá]n|laguna|cascada|salto|catarata|cachoeira|quebrada|"
    r"ca[ñn][oó]n|mirador|mirante|refugio|paso|abra|cordillera|glaciar|parque\s+nacional|"
    r"serra|morro|chapada|pedra|vale|peak|summit|pass|ridge|valley|canyon|gorge|waterfall|falls|"
    r"cave|lake|inca|salkantay|huayhuash|ausangate|torres\s+del\s+paine|fitz\s+roy|chalt[eé]n|"
    r"aconcagua|roraima|cotopaxi|quilotoa|ciudad\s+perdida|cocora|itatiaia|diamantina)\b",
    re.I,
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


def sql_countries(countries):
    return ", ".join("'" + c.replace("'", "''") + "'" for c in countries)


def ensure_pbf_and_extracts(slug, cfg):
    cdir = os.path.join(DATA_DIR, slug)
    os.makedirs(cdir, exist_ok=True)
    main_pbf = os.path.join(cdir, f"{slug}-latest.osm.pbf")
    if not os.path.exists(main_pbf) or os.path.getsize(main_pbf) < 1_000_000:
        print(f"[Download] {cfg['country']}: {cfg['url']}", flush=True)
        tmp_p = main_pbf + ".tmp"
        ok = False
        for attempt in range(1, 7):
            r = subprocess.run([
                "curl", "-L", "-f", "-C", "-",
                "--speed-time", "25", "--speed-limit", "150000",
                "-sS", "-o", tmp_p, cfg["url"],
            ])
            if r.returncode == 0 and os.path.exists(tmp_p) and os.path.getsize(tmp_p) > 1_000_000:
                ok = True
                break
            if r.returncode == 33 and os.path.exists(tmp_p):
                os.remove(tmp_p)
            sz = os.path.getsize(tmp_p) / 1048576 if os.path.exists(tmp_p) else 0
            print(f"[Download] {cfg['country']}: retry {attempt}/6 (rc={r.returncode}, {sz:.1f} MB so far)", flush=True)
        if not ok:
            raise RuntimeError(f"Failed to download {cfg['url']} after 6 attempts")
        os.replace(tmp_p, main_pbf)
    print(f"[Download] {cfg['country']}: ready ({os.path.getsize(main_pbf) / 1048576:.1f} MB)", flush=True)

    extracts = [
        (f"{slug}-parks.osm.pbf", [
            "wr/boundary=national_park,protected_area",
            "wr/leisure=nature_reserve",
            "wr/landuse=forest",
        ]),
        (f"{slug}-places.osm.pbf", [
            "n/natural=peak,volcano,saddle,cave_entrance,glacier,hot_spring",
            "n/mountain_pass=yes",
            "n/waterway=waterfall",
            "n/tourism=viewpoint,alpine_hut,wilderness_hut",
            "n/historic=monastery,ruins,castle,fort",
            "n/place=city,town,village,hamlet",
        ]),
        (f"{slug}-features.osm.pbf", [
            "n/natural=spring",
            "n/amenity=drinking_water",
            "n/waterway=waterfall",
            "n/tourism=camp_site,alpine_hut,wilderness_hut,viewpoint",
        ]),
        (f"{slug}-rels.osm.pbf", [
            "r/route=hiking,foot,mountaineering,horse",
        ]),
        (f"{slug}-urban.osm.pbf", [
            "wr/landuse=residential,commercial,industrial,retail",
        ]),
        (f"{slug}-paths.osm.pbf", [
            "w/highway=path,footway,bridleway,steps,via_ferrata,track",
        ]),
    ]
    for fname, filters in extracts:
        out_p = os.path.join(cdir, fname)
        if os.path.exists(out_p) and os.path.getsize(out_p) > 0:
            continue
        subprocess.run(["osmium", "tags-filter", "--overwrite", "-o", out_p, main_pbf] + filters, check=True)
    print(f"[Extract] {cfg['country']}: 6 osmium extracts ready", flush=True)
    return cdir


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
        if len(tiles) > 2000:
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
    step = max(0.25, km_val / 80.0) if km_val > 100 else max(0.12, km_val / 50.0)
    pts = [resample(p, step) for p in parts if len(p) >= 2]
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
        st = len(prof) / 70.0
        prof = [prof[int(i * st)] for i in range(69)] + [prof[-1]]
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


def load_parks(cur, slug, cdir, cfg):
    country = cfg["country"]
    cur.execute("DELETE FROM public.parks WHERE country = %s;", (country,))
    pbf = os.path.join(cdir, f"{slug}-parks.osm.pbf")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "--geometry-types=polygon", pbf], stdout=subprocess.PIPE, text=True)
    rows, seen = [], set()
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
        nm = clean_name(p, 120)
        if not nm or nm.lower() in seen:
            continue
        nl = nm.lower()
        bnd = (p.get("boundary") or "").lower()
        ls = (p.get("leisure") or "").lower()
        lu = (p.get("landuse") or "").lower()
        pc = (p.get("protect_class") or "").strip()
        if bnd == "national_park" or "national park" in nl or "parque nacional" in nl:
            kind, prio = "national_park", 1
        elif pc in ("1", "1a", "1b") or "reserva biol" in nl or "reserva integral" in nl:
            kind, prio = "protected_area", 1
        elif "wildlife" in nl or "santuario" in nl or "sanctuary" in nl or "refugio de vida" in nl:
            kind, prio = "wildlife_sanctuary", 2
        elif ls == "nature_reserve" or "parque estadual" in nl or "parque natural" in nl or "reserva nacional" in nl or "monumento natural" in nl or "proteção ambiental" in nl or "protecao ambiental" in nl or "conservation" in nl:
            kind, prio = "conservation_area", 2
        elif lu == "forest" or "bosque" in nl or "floresta" in nl:
            kind, prio = "forest", 3
        else:
            kind, prio = "protected_area", 2
        seen.add(nm.lower())
        rows.append((
            nm, kind, prio, country, country, pc[:20] or None,
            (p.get("operator") or "")[:120] or None,
            (p.get("website") or "")[:200] or None,
            (p.get("description") or "")[:300] or None,
            json.dumps(g),
        ))
    proc.wait()
    for i in range(0, len(rows), 500):
        cur.executemany("""
            INSERT INTO public.parks (name, kind, prio, country, collection, protect_class, operator, website, description, geom, area_km2)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s,
                    st_multi(st_makevalid(st_setsrid(st_geomfromgeojson(%s), 4326))), 0)
        """, rows[i:i + 500])
    cur.execute("""
        UPDATE public.parks SET area_km2 = round((st_area(geom::geography) / 1e6)::numeric, 1)
        WHERE country = %s;
        DELETE FROM public.parks WHERE country = %s AND coalesce(area_km2, 0) < 1.0;
    """, (country, country))
    if cfg["dedup_against"]:
        in_list = sql_countries(cfg["dedup_against"])
        cur.execute(f"""
            DELETE FROM public.parks p
            WHERE p.country = %s
              AND EXISTS (
                  SELECT 1 FROM public.parks o
                  WHERE o.country IN ({in_list})
                    AND st_intersects(o.geom, st_pointonsurface(p.geom))
              );
        """, (country,))
        if cur.rowcount:
            print(f"[Parks] {country}: removed {cur.rowcount} border-overlapping parks", flush=True)
    cur.execute("SELECT count(*), round(coalesce(sum(area_km2),0)::numeric) FROM public.parks WHERE country = %s;", (country,))
    cnt, km2 = cur.fetchone()
    print(f"[Parks] {country}: {cnt} protected areas ({km2} km2)", flush=True)


def load_places_and_towns(cur, slug, cdir, cfg):
    country = cfg["country"]
    cur.execute("DELETE FROM public.places WHERE country = %s;", (country,))
    cur.execute("DROP TABLE IF EXISTS sa_towns; CREATE UNLOGGED TABLE sa_towns (name text, kind text, geom geometry(Point,4326));")
    pbf = os.path.join(cdir, f"{slug}-places.osm.pbf")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", pbf], stdout=subprocess.PIPE, text=True)
    p_rows, t_rows = [], []
    pseen, tseen = set(), set()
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
        nm = clean_name(p, 120)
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
        descr = f"{kind.replace('_', ' ').title()} in {country} (OpenStreetMap)."
        p_rows.append((nm, descr, kind, country, country, country, ele_m, f"SRID=4326;POINT({lon:.6f} {lat:.6f})"))
    proc.wait()
    for i in range(0, len(p_rows), 2000):
        cur.executemany("""
            INSERT INTO public.places (name, description, kind, country, collection, region, ele_m, geom)
            VALUES (%s, %s, %s, %s, %s, %s, %s, st_geomfromewkt(%s))
        """, p_rows[i:i + 2000])
    if cfg["dedup_against"]:
        in_list = sql_countries(cfg["dedup_against"])
        cur.execute(f"""
            DELETE FROM public.places p
            WHERE p.country = %s
              AND EXISTS (
                  SELECT 1 FROM public.places o
                  WHERE o.country IN ({in_list})
                    AND st_dwithin(o.geom, p.geom, 0.002)
              );
        """, (country,))
        if cur.rowcount:
            print(f"[Places] {country}: removed {cur.rowcount} border-overlapping places", flush=True)
    for i in range(0, len(t_rows), 2000):
        cur.executemany("INSERT INTO sa_towns VALUES (%s, %s, st_geomfromewkt(%s))", t_rows[i:i + 2000])
    cur.execute("CREATE INDEX ON sa_towns USING gist (geom);")
    cur.execute("SELECT count(*) FROM public.places WHERE country = %s;", (country,))
    print(f"[Places] {country}: {cur.fetchone()[0]} outdoor places · {len(t_rows)} settlements", flush=True)


def load_features(cur, slug, cdir, cfg):
    country = cfg["country"]
    cur.execute("DELETE FROM public.features WHERE country = %s;", (country,))
    cur.execute("LOCK TABLE public.features IN SHARE ROW EXCLUSIVE MODE;")
    cur.execute("SELECT coalesce(max(id), 0) + 1 FROM public.features;")
    next_id = cur.fetchone()[0]
    pbf = os.path.join(cdir, f"{slug}-features.osm.pbf")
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
        nm = clean_name(p, 100) or None
        ele_raw = str(p.get("ele") or "").replace(",", "").strip()
        ele_m = int(float(ele_raw)) if re.match(r"^-?\d+(?:\.\d+)?$", ele_raw) else None
        rows.append((next_id, country, kind, nm, ele_m, None, f"SRID=4326;POINT({lon:.6f} {lat:.6f})"))
        next_id += 1
    proc.wait()
    for i in range(0, len(rows), 2000):
        cur.executemany("""
            INSERT INTO public.features (id, country, kind, name, ele_m, note, geom)
            VALUES (%s, %s, %s, %s, %s, %s, st_geomfromewkt(%s))
        """, rows[i:i + 2000])
    if cfg["dedup_against"]:
        in_list = sql_countries(cfg["dedup_against"])
        cur.execute(f"""
            DELETE FROM public.features f
            WHERE f.country = %s
              AND EXISTS (
                  SELECT 1 FROM public.features o
                  WHERE o.country IN ({in_list})
                    AND st_dwithin(o.geom, f.geom, 0.002)
              );
        """, (country,))
        if cur.rowcount:
            print(f"[Features] {country}: removed {cur.rowcount} border-overlapping features", flush=True)
    cur.execute("SELECT count(*) FROM public.features WHERE country = %s;", (country,))
    print(f"[Features] {country}: {cur.fetchone()[0]} trailside water/camp/shelter/falls/view points", flush=True)


def load_relations(conn, slug, cdir, cfg):
    country = cfg["country"]
    cur = conn.cursor()
    pbf = os.path.join(cdir, f"{slug}-rels.osm.pbf")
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
    parsed, needed = [], set()
    for line in res.stdout.splitlines():
        parts_s = line.split(" ")
        tags, wids = {}, []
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
        nm = clean_name(tags) or f"{country} {rt} route"
        if BAD_NAME_RE.search(nm):
            continue
        lines = [wg[w] for w in wids if w in wg]
        if not lines:
            continue
        km_v = sum(sum(km_dist(a, b) for a, b in zip(l, l[1:])) for l in lines)
        if km_v < 0.35 or km_v > 1200:
            continue
        for l in lines:
            for c in l[::max(1, len(l) // 10)]:
                x, y = txy(c[0], c[1])
                needed.add((int(x), int(y)))
        parsed.append((nm, rt, km_v, lines))

    missing = [t for t in needed if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
    print(f"[Relations] {country}: {len(parsed)} routes · DEM tiles needed={len(needed)} missing={len(missing)}", flush=True)
    if missing:
        with ThreadPoolExecutor(28) as ex:
            list(ex.map(fetch_tile, missing))

    ins = []
    for nm, rt, km_v, lines in parsed:
        gain_i, desc_i, min_e, max_e, prof = compute_dem_profile(lines, km_v)
        rtype, cls, est_h, diff_lbl = classify_trail(km_v, gain_i, max_e, lines)
        wkt = "SRID=4326;MULTILINESTRING(" + ",".join("(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in l) + ")" for l in lines) + ")"
        descr = f"Official OpenStreetMap {rt} route in {country}."
        ins.append((nm, descr, "osm hiking route", cls, round(float(km_v), 2), country, country, country,
                    wkt, gain_i, desc_i, min_e, max_e, json.dumps(prof), diff_lbl, est_h, rtype))

    inserted = 0
    if ins:
        if cfg["dedup_against"]:
            in_list = sql_countries(cfg["dedup_against"])
            cur.execute("DROP TABLE IF EXISTS sa_rel_tmp, sa_nb_rel;")
            cur.execute(f"CREATE UNLOGGED TABLE sa_nb_rel AS SELECT geom FROM public.trails WHERE country IN ({in_list}); CREATE INDEX ON sa_nb_rel USING gist (geom);")
            cur.execute("""
                CREATE UNLOGGED TABLE sa_rel_tmp (
                    name text, descr text, kind text, cls text, km real,
                    country text, collection text, region text, geom geometry(MultiLineString,4326),
                    gain_m int, descent_m int, min_ele int, max_ele int, profile jsonb,
                    difficulty text, est_hours real, route_type text
                );
            """)
            for i in range(0, len(ins), 500):
                cur.executemany("""
                    INSERT INTO sa_rel_tmp VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
                """, ins[i:i + 500])
            cur.execute("""
                INSERT INTO public.trails (
                    name, description, kind, class, length_km, country, collection, region, geom,
                    gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
                )
                SELECT r.name, r.descr, r.kind, r.cls, r.km, r.country, r.collection, r.region, r.geom,
                       r.gain_m, r.descent_m, r.min_ele, r.max_ele, r.profile, r.difficulty, r.est_hours, r.route_type
                FROM sa_rel_tmp r
                WHERE NOT EXISTS (
                    SELECT 1 FROM (
                        SELECT st_lineinterpolatepoint(st_geometryn(r.geom, 1), least(1.0, greatest(0.0, n / 8.0))) AS pt
                        FROM generate_series(0, 8) n
                    ) pts
                    WHERE EXISTS (SELECT 1 FROM sa_nb_rel n WHERE st_dwithin(n.geom, pts.pt, 0.00038))
                    HAVING count(*) >= 5
                );
            """)
            inserted = cur.rowcount
            cur.execute("DROP TABLE IF EXISTS sa_rel_tmp, sa_nb_rel;")
        else:
            for i in range(0, len(ins), 500):
                cur.executemany("""
                    INSERT INTO public.trails (
                        name, description, kind, class, length_km, country, collection, region, geom,
                        gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
                """, ins[i:i + 500])
            inserted = len(ins)
    conn.commit()
    print(f"[Relations] {country}: inserted {inserted} famous/official route relations", flush=True)


def load_paths_and_tracks(conn, slug, cdir, cfg):
    country = cfg["country"]
    dedup_in = sql_countries([country] + list(cfg["dedup_against"]))

    cur = conn.cursor()
    cur.execute("SET work_mem = '1GB';")
    cur.execute("DROP TABLE IF EXISTS sa_urban, sa_ways, sa_pk_sub, sa_keep, sa_cl, sa_cand, sa_rel, sa_pts, sa_dup, sa_dedup;")

    # Urban polygons
    cur.execute("CREATE UNLOGGED TABLE sa_urban (geom geometry(Geometry,4326));")
    upbf = os.path.join(cdir, f"{slug}-urban.osm.pbf")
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
                cur.executemany("INSERT INTO sa_urban VALUES (st_makevalid(st_setsrid(st_geomfromgeojson(%s),4326)))", ubatch)
                ubatch.clear()
    proc.wait()
    if ubatch:
        cur.executemany("INSERT INTO sa_urban VALUES (st_makevalid(st_setsrid(st_geomfromgeojson(%s),4326)))", ubatch)
    cur.execute("CREATE INDEX ON sa_urban USING gist (geom);")
    conn.commit()

    # Unpaved paths, trails, steps, bridleways, via ferrata, and mountain/park tracks
    cur.execute("""
        CREATE UNLOGGED TABLE sa_ways (
            oid bigint, highway text, name text, sac text, surface text,
            trail_named boolean, geom geometry(LineString, 4326)
        );
    """)
    ppbf = os.path.join(cdir, f"{slug}-paths.osm.pbf")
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
        has_sig = bool(
            (nm and TRAIL_RE.search(nm))
            or p.get("sac_scale")
            or (p.get("trail_visibility") or "").lower() in ("good", "intermediate", "bad", "horrible", "no")
        )
        if hw == "track" and (p.get("tracktype") or "").lower() == "grade1" and not has_sig:
            continue
        acc = (p.get("access") or "").lower()
        foot = (p.get("foot") or "").lower()
        if acc in ("private", "no") and foot not in ("yes", "permissive", "designated", "permit"):
            continue
        if foot == "no" or (p.get("bicycle") or "").lower() == "designated" or p.get("indoor") or p.get("tunnel"):
            continue
        sac = (p.get("sac_scale") or "").lower()
        oid = abs(int(p.get("@id", 0) or 0))
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in g["coordinates"]) + ")"
        batch.append((oid, hw, nm, sac, surf, "t" if has_sig else "f", wkt))
        kept += 1
        if len(batch) >= 20000:
            copy_rows(cur, "sa_ways", batch)
            batch.clear()
    proc.wait()
    if batch:
        copy_rows(cur, "sa_ways", batch)
    cur.execute("CREATE INDEX ON sa_ways USING gist (geom);")
    conn.commit()
    print(f"[Paths] {country}: loaded {kept} unpaved ways", flush=True)

    # Spatial join with parks + urban mask
    cur.execute("""
        CREATE UNLOGGED TABLE sa_pk_sub AS
        SELECT name, st_subdivide(st_makevalid(st_simplify(geom, 0.0008)), 256) AS geom
        FROM public.parks WHERE country = %s;
        CREATE INDEX ON sa_pk_sub USING gist (geom);

        CREATE UNLOGGED TABLE sa_keep AS
        SELECT w.*,
               (SELECT pk.name FROM sa_pk_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5)) LIMIT 1) AS pname
        FROM sa_ways w
        WHERE w.trail_named
           OR w.sac <> ''
           OR w.highway = 'via_ferrata'
           OR EXISTS (SELECT 1 FROM sa_pk_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5)))
           OR NOT EXISTS (SELECT 1 FROM sa_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)));
    """, (country,))
    conn.commit()
    cur.execute("SELECT count(*) FROM sa_keep;")
    print(f"[Cluster] {country}: sa_keep={cur.fetchone()[0]} ways", flush=True)

    # 0.25x0.25 deg grid-partitioned DBSCAN + pre-merge filter + st_collect
    cur.execute("""
        CREATE UNLOGGED TABLE sa_cl AS
        SELECT floor(st_x(st_startpoint(geom)) * 4)::int AS gx,
               floor(st_y(st_startpoint(geom)) * 4)::int AS gy,
               st_clusterdbscan(geom, 0.00025, 1) OVER (
                   PARTITION BY floor(st_x(st_startpoint(geom)) * 4)::int,
                                floor(st_y(st_startpoint(geom)) * 4)::int
               ) AS cid,
               *
        FROM sa_keep;
    """)
    conn.commit()

    cur.execute("""
        CREATE UNLOGGED TABLE sa_cand AS
        WITH filt AS (
            SELECT gx, gy, cid
            FROM sa_cl
            GROUP BY gx, gy, cid
            HAVING count(*) <= 300
               AND (sum(st_length(geom)) * 100.0) BETWEEN 0.30 AND 70
        ),
        g AS (
            SELECT c.gx, c.gy, c.cid,
                   st_multi(st_linemerge(st_collect(c.geom))) AS geom,
                   coalesce(
                     (array_agg(c.name ORDER BY length(c.name) DESC) FILTER (WHERE c.trail_named AND c.name <> ''))[1],
                     (array_agg(c.name ORDER BY length(c.name) DESC) FILTER (WHERE c.name <> ''))[1], ''
                   ) AS name,
                   bool_or(c.trail_named) AS trail_named,
                   bool_or(c.sac <> '') AS has_sac,
                   (array_agg(c.pname) FILTER (WHERE c.pname IS NOT NULL))[1] AS pname,
                   (array_agg(c.highway ORDER BY (c.highway='via_ferrata') DESC, (c.highway='path') DESC, (c.highway='bridleway') DESC, (c.highway='track') DESC))[1] AS top_hw,
                   (array_agg(c.surface) FILTER (WHERE c.surface <> ''))[1] AS surf
            FROM sa_cl c
            JOIN filt f ON f.gx = c.gx AND f.gy = c.gy AND f.cid = c.cid
            GROUP BY c.gx, c.gy, c.cid
        ),
        m AS (SELECT g.*, (st_length(g.geom::geography)/1000.0)::real AS km FROM g)
        SELECT row_number() OVER () AS qid,
               CASE WHEN trail_named OR has_sac OR top_hw='via_ferrata' THEN 'trail'::text
                    WHEN top_hw='track' THEN 'forest track'::text
                    ELSE 'osm footpath'::text END AS kind,
               name, geom, km, (pname IS NOT NULL) AS in_park, pname,
               (trail_named OR has_sac OR top_hw='via_ferrata') AS explicit_trail,
               top_hw, surf
        FROM m
        WHERE km >= 0.35 AND km <= 65
          AND (trail_named OR has_sac OR top_hw='via_ferrata' OR pname IS NOT NULL OR top_hw <> 'track' OR km >= 0.6);
    """)
    cur.execute("CREATE INDEX ON sa_cand USING gist (geom);")
    conn.commit()
    cur.execute("SELECT count(*) FROM sa_cand;")
    print(f"[Cluster] {country}: sa_cand={cur.fetchone()[0]} candidates", flush=True)

    # Fast indexed dedup scoped ONLY to [country] + dedup_against
    cur.execute(f"""
        CREATE UNLOGGED TABLE sa_rel AS
        SELECT geom FROM public.trails WHERE country IN ({dedup_in});
        CREATE INDEX ON sa_rel USING gist (geom);

        CREATE UNLOGGED TABLE sa_pts AS
        SELECT c.qid, n, st_lineinterpolatepoint(st_geometryn(c.geom, 1), least(1.0, greatest(0.0, n / 8.0))) AS pt
        FROM sa_cand c, generate_series(0, 8) n;
        CREATE INDEX ON sa_pts USING gist (pt);

        CREATE UNLOGGED TABLE sa_dup AS
        SELECT p.qid FROM sa_pts p
        WHERE EXISTS (SELECT 1 FROM sa_rel r WHERE st_dwithin(r.geom, p.pt, 0.00038))
        GROUP BY p.qid HAVING count(*) >= 5;

        CREATE UNLOGGED TABLE sa_dedup AS
        SELECT c.*, st_asgeojson(c.geom)::text AS gj FROM sa_cand c WHERE c.qid NOT IN (SELECT qid FROM sa_dup);
    """)
    conn.commit()

    cur.execute("SELECT qid, kind, name, km, in_park, pname, explicit_trail, top_hw, surf, gj FROM sa_dedup;")
    rows = cur.fetchall()
    print(f"[Paths] {country}: deduped candidates to evaluate with DEM: {len(rows)}", flush=True)
    needed, parsed = set(), []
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
    print(f"[DEM] {country}: tiles needed={len(needed)}, fetching missing={len(missing)}...", flush=True)
    if missing:
        with ThreadPoolExecutor(28) as ex:
            list(ex.map(fetch_tile, missing))

    cur.execute("SELECT name, st_x(geom), st_y(geom) FROM public.places WHERE country=%s AND name IS NOT NULL;", (country,))
    pl_list = cur.fetchall()
    cur.execute("SELECT name, st_x(geom), st_y(geom) FROM sa_towns WHERE name IS NOT NULL;")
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
                        sc = d + pri * 8.0
                        if best is None or sc < best[0]:
                            best = (sc, nm)
        return best[1] if best else None

    accepted, dropped = [], 0
    for qid, kind, name, km_v, in_park, pname, exp_tr, top_hw, surf, parts in parsed:
        gain_i, desc_i, min_e, max_e, prof = compute_dem_profile(parts, km_v)
        if exp_tr or in_park:
            ok = True
        elif top_hw in ("path", "footway", "bridleway", "steps"):
            ok = (gain_i >= 15) or (km_v >= 0.7)
        else:
            ok = (gain_i >= 45 and km_v >= 0.6) or (max_e >= 1500 and gain_i >= 25)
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
                name = f"{lbl} near {nb}" if nb else f"{lbl} in {country}"
            name = name[:140]

        rtype, cls, est_h, diff_lbl = classify_trail(km_v, gain_i, max_e, parts)
        descr = (
            f"Unpaved mountain/park track in {country} mapped by OpenStreetMap contributors."
            if kind == "forest track"
            else f"Trail/footpath in {country} mapped by OpenStreetMap contributors."
        )
        wkt = "SRID=4326;MULTILINESTRING(" + ",".join(
            "(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in p) + ")" for p in parts
        ) + ")"
        accepted.append((
            name, descr, kind, cls, round(float(km_v), 2), country, country, country, wkt,
            gain_i, desc_i, min_e, max_e, json.dumps(prof), diff_lbl, est_h, rtype,
            pname or None, surf or None,
        ))

    km_tot = round(sum(a[4] for a in accepted))
    print(f"[Paths] ACCEPTED {country}: +{len(accepted)} trails (+{km_tot} km), dropped_flat={dropped}", flush=True)
    for i in range(0, len(accepted), 2000):
        cur.executemany("""
            INSERT INTO public.trails (
                name, description, kind, class, length_km, country, collection, region, geom,
                gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type,
                park_name, surface
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s)
        """, accepted[i:i + 2000])
    conn.commit()


def enrich_local_links(conn, cfg):
    country = cfg["country"]
    town_max_km = cfg["town_max_km"]
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")
    cur.execute("""
        DROP TABLE IF EXISTS sa_fc;
        CREATE UNLOGGED TABLE sa_fc AS
        SELECT t.id,
               count(f.id) FILTER (WHERE f.kind IN ('water','falls'))::int AS wc,
               count(f.id) FILTER (WHERE f.kind IN ('camp','shelter'))::int AS cc,
               count(f.id) FILTER (WHERE f.kind = 'view')::int AS vc
        FROM public.trails t
        LEFT JOIN public.features f
          ON f.country = %s AND st_dwithin(f.geom, t.geom, 0.003)
        WHERE t.country = %s
        GROUP BY t.id;
        UPDATE public.trails t
        SET water_count = fc.wc, camp_count = fc.cc, viewpoint_count = fc.vc
        FROM sa_fc fc WHERE t.id = fc.id;
        DROP TABLE IF EXISTS sa_fc;
    """, (country, country))
    cur.execute("""
        WITH nn AS (
            SELECT tr.id, tw.name,
                   round((st_distance(st_centroid(st_envelope(tr.geom))::geography, tw.geom::geography) / 1000.0)::numeric, 1)::real AS dkm
            FROM public.trails tr
            CROSS JOIN LATERAL (
                SELECT name, geom FROM sa_towns tw
                ORDER BY tw.geom <-> st_centroid(st_envelope(tr.geom)) LIMIT 1
            ) tw
            WHERE tr.country = %s AND (tr.nearest_town IS NULL OR tr.nearest_town = '')
        )
        UPDATE public.trails tr
        SET nearest_town = nn.name, nearest_town_km = nn.dkm
        FROM nn WHERE tr.id = nn.id AND nn.dkm <= %s;
    """, (country, town_max_km))
    for t in ("sa_urban", "sa_ways", "sa_pk_sub", "sa_keep", "sa_cl", "sa_cand", "sa_rel", "sa_pts", "sa_dup", "sa_dedup", "sa_towns"):
        cur.execute(f"DROP TABLE IF EXISTS {t};")
    conn.commit()
    print(f"[Links] {country}: feature counts & nearest_town done, all sa_* cleaned", flush=True)


def run_country(conn, slug):
    cfg = COUNTRIES[slug]
    country = cfg["country"]
    print(f"\n================ {country.upper()} ================", flush=True)
    cdir = ensure_pbf_and_extracts(slug, cfg)
    cur = conn.cursor()
    cur.execute("DELETE FROM public.trails WHERE country = %s;", (country,))
    conn.commit()
    load_parks(cur, slug, cdir, cfg)
    load_places_and_towns(cur, slug, cdir, cfg)
    load_features(cur, slug, cdir, cfg)
    conn.commit()
    load_relations(conn, slug, cdir, cfg)
    load_paths_and_tracks(conn, slug, cdir, cfg)
    enrich_local_links(conn, cfg)
    cur.execute("""
        SELECT count(*), round(coalesce(sum(length_km),0)::numeric),
               count(*) FILTER (WHERE park_name IS NOT NULL),
               count(*) FILTER (WHERE gain_m > 0)
        FROM public.trails WHERE country = %s;
    """, (country,))
    print(f"=== {country.upper()} DONE (trails, km, in_park, with_gain) === {cur.fetchone()}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--countries", default=",".join(DEFAULT_ORDER))
    args = ap.parse_args()
    slugs = [s.strip().lower() for s in args.countries.split(",") if s.strip()]
    for s in slugs:
        if s not in COUNTRIES:
            raise SystemExit(f"Unknown country slug: {s}")
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    try:
        for s in slugs:
            run_country(conn, s)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
