#!/usr/bin/env python3
"""
Reusable Africa OpenStreetMap + AWS Terrarium DEM importer (Task 2B).
100% real verified open data (OSM ODbL via Geofabrik + AWS Terrarium Z=11 DEM).

Uses ONLY af_* unlogged temp tables (never imp_*) and drops every af_* table
after each country and in finally.
Idempotent per country: deletes existing rows ONLY for the target country before
inserting. Never modifies or deletes any other country.
Uses LOCK TABLE public.features IN SHARE ROW EXCLUSIVE MODE when allocating
explicit public.features.id PKs.
Uses PARTITION BY floor(st_y(st_startpoint(geom)))::int in st_clusterdbscan
whenever af_keep > 100,000 rows.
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

COUNTRIES = {
    "morocco": {
        "country": "Morocco",
        "url": "https://download.geofabrik.de/africa/morocco/morocco-latest.osm.pbf",
        "photo_code": "r-ma",
        "extra_kw": (
            r"toubkal|atlas|high\s+atlas|middle\s+atlas|anti-atlas|rif|todra|dades|draa|"
            r"mgoun|m'goun|siroua|jebel|djebel|tizi|imlil|ourika|chefchaouen|akchour|"
            r"ouzoud|taghia|paradise\s+valley|ait\s+bougmez|saghro|sentier|piste"
        ),
        "dedup_against": [],
        "town_max_km": 60,
    },
    "tanzania": {
        "country": "Tanzania",
        "url": "https://download.geofabrik.de/africa/tanzania/tanzania-latest.osm.pbf",
        "photo_code": "r-tz",
        "extra_kw": (
            r"kilimanjaro|meru|marangu|machame|lemosho|rongai|umbwe|shira|northern\s+circuit|"
            r"ol\s+doinyo\s+lengai|usambara|pare|udzungwa|uluguru|mahale|gombe|ngorongoro|"
            r"serengeti|empakaai|olmoti|kitulo|hanang|mbeya|mlima|njia|kibo|mawenzi"
        ),
        "dedup_against": [],
        "town_max_km": 70,
    },
    "kenya": {
        "country": "Kenya",
        "url": "https://download.geofabrik.de/africa/kenya/kenya-latest.osm.pbf",
        "photo_code": "r-ke",
        "extra_kw": (
            r"mount\s+kenya|mt\.?\s*kenya|sirimon|naro\s+moru|chogoria|burguret|kamweti|"
            r"aberdare|hell's\s+gate|longonot|suswa|menengai|elgon|satima|kinangop|ngong|"
            r"chyulu|cherangani|kakamega|mathews|ndoto|karura|oloolua|kijabe|lenana|batian|nelion"
        ),
        "dedup_against": ["Tanzania"],
        "town_max_km": 60,
    },
    "south-africa": {
        "country": "South Africa",
        "url": "https://download.geofabrik.de/africa/south-africa/south-africa-latest.osm.pbf",
        "photo_code": "r-za",
        "extra_kw": (
            r"table\s+mountain|drakensberg|lion's\s+head|platteklip|skeleton\s+gorge|"
            r"otter\s+trail|tsitsikamma|cederberg|amphitheatre|tugela|sentinel|giants\s+cup|"
            r"swartberg|blyde|god's\s+window|mac-mac|fanie\s+botha|outeniqwa|amatola|"
            r"hogeback|wild\s+coast|whale\s+trail|hoerikwaggo|kirstenbosch|devils\s+peak|"
            r"kloof|berg|kop|krans|nek|poort|hoek|voetpad|hiking\s+trail"
        ),
        "dedup_against": [],
        "town_max_km": 60,
    },
    "ethiopia": {
        "country": "Ethiopia",
        "url": "https://download.geofabrik.de/africa/ethiopia/ethiopia-latest.osm.pbf",
        "photo_code": "r-et",
        "extra_kw": (
            r"simien|semien|ras\s+dashen|bale|sanetti|tullu\s+dimtu|erta\s+ale|danakil|"
            r"wenchi|zuqualla|entoto|menagesha|lalibela|tigray|gheralta|abuna|harar|"
            r"nechisar|awash|omo|mago|dejen|buhit|imet\s+gogo|gich|ambageorgis"
        ),
        "dedup_against": [],
        "town_max_km": 70,
    },
    "uganda": {
        "country": "Uganda",
        "url": "https://download.geofabrik.de/africa/uganda/uganda-latest.osm.pbf",
        "photo_code": "r-ug",
        "extra_kw": (
            r"rwenzori|ruwenzori|margherita|stanley|speke|baker|kilembe|nyakalengija|"
            r"bwindi|mgahinga|sabinyo|muhavura|gahinga|elgon|sipi|kibale|murchison|"
            r"queen\s+elizabeth|kidepo|moroto|kadam|lake\s+mburo|batwa|virunga|bujuku|kitandara"
        ),
        "dedup_against": ["Kenya", "Tanzania"],
        "town_max_km": 60,
    },
    "namibia": {
        "country": "Namibia",
        "url": "https://download.geofabrik.de/africa/namibia/namibia-latest.osm.pbf",
        "photo_code": "r-na",
        "extra_kw": (
            r"fish\s+river|sossusvlei|deadvlei|spitzkoppe|brandberg|waterberg|naukluft|"
            r"tok\s+tokkie|ugab|olive\s+trail|koenigstein|sesriem|elim|big\s+daddy|"
            r"tsondab|erongo|auas|daan\s+viljoen|skeleton\s+coast|etosha|damaraland"
        ),
        "dedup_against": [],
        "town_max_km": 90,
    },
    "rwanda": {
        "country": "Rwanda",
        "url": "https://download.geofabrik.de/africa/rwanda/rwanda-latest.osm.pbf",
        "photo_code": "r-rw",
        "extra_kw": (
            r"volcanoes|virunga|karisimbi|bisoke|sabyinyo|muhabura|gahinga|nyungwe|"
            r"congo\s+nile|igishigishigi|bigugu|akagera|gishwati|mukura|kivu|kigali|"
            r"musanze|canopy\s+walk"
        ),
        "dedup_against": ["Uganda", "Tanzania"],
        "town_max_km": 40,
    },
    "lesotho": {
        "country": "Lesotho",
        "url": "https://download.geofabrik.de/africa/lesotho/lesotho-latest.osm.pbf",
        "photo_code": "r-ls",
        "extra_kw": (
            r"maloti|maluti|drakensberg|sani\s+pass|thabana\s+ntlenyana|sehlabathebe|"
            r"tsehlanyane|bokong|maletsunyane|semonkong|qiloane|thaba\s+bosiu|afri-ski|"
            r"katse|mafika\s+lisiu|hodgson|qacha|mokhotlong|berg|pass"
        ),
        "dedup_against": ["South Africa"],
        "town_max_km": 50,
    },
    "malawi": {
        "country": "Malawi",
        "url": "https://download.geofabrik.de/africa/malawi/malawi-latest.osm.pbf",
        "photo_code": "r-mw",
        "extra_kw": (
            r"mulanje|sapitwa|zomba|nyika|dedza|ntchisi|dowa|viphya|livingstonia|"
            r"manchewe|mulanje\s+massif|chambe|lichenya|madzeka|thuchila|liponde|liwonde|"
            r"majete|nkhotakota|lake\s+malawi|chongoni|micha"
        ),
        "dedup_against": ["Tanzania"],
        "town_max_km": 60,
    },
    "mauritius": {
        "country": "Mauritius",
        "url": "https://download.geofabrik.de/africa/mauritius/mauritius-latest.osm.pbf",
        "photo_code": "r-mu",
        "extra_kw": (
            r"le\s+morne|brabant|black\s+river|gorges|piton\s+de\s+la\s+petite|pieter\s+both|"
            r"le\s+pouce|corps\s+de\s+garde|tamarind\s+falls|sept\s+cascades|maccabee|"
            r"lion\s+mountain|tourelle|chamarel|rochester|grand\s+bassin|sentier"
        ),
        "dedup_against": [],
        "town_max_km": 30,
    },
    "seychelles": {
        "country": "Seychelles",
        "url": "https://download.geofabrik.de/africa/seychelles/seychelles-latest.osm.pbf",
        "photo_code": "r-sc",
        "extra_kw": (
            r"morne\s+seychellois|copolia|trois\s+freres|anse\s+major|glacis|dans\s+gallas|"
            r"mare\s+aux\s+cochons|vallee\s+de\s+mai|fond\s+ferdinand|salazie|nid\s+d'aigle|"
            r"mahe|praslin|la\s+digue|mission\s+lodge|casse\s+dent|sentier"
        ),
        "dedup_against": [],
        "town_max_km": 25,
    },
    "cape-verde": {
        "country": "Cape Verde",
        "url": "https://download.geofabrik.de/africa/cape-verde/cape-verde-latest.osm.pbf",
        "photo_code": "r-cv",
        "extra_kw": (
            r"santo\s+antao|santo\s+antão|fogo|pico\s+do\s+fogo|paul|cova|ribeira\s+grande|"
            r"ponta\s+do\s+sol|cruzinha|fontainhas|cha\s+das\s+caldeiras|serra\s+malagueta|"
            r"pico\s+da\s+antonia|trilho|vereda|caminho|monte\s+verde|monte\s+cara|brava"
        ),
        "dedup_against": [],
        "town_max_km": 35,
    },
}

DEFAULT_ORDER = (
    "seychelles,mauritius,cape-verde,namibia,ethiopia,morocco,"
    "tanzania,kenya,uganda,rwanda,malawi,south-africa,lesotho"
)

LATIN_OK_RE = re.compile(r"^[\x20-\x7e\u00c0-\u024f]+$")
NAME_KEYS = (
    "name:en", "int_name", "name:en-US", "alt_name:en",
    "name:fr", "name:pt", "name:de", "name:es", "name:sw", "name",
)

BAD_SURFACE = {
    "asphalt", "paved", "concrete", "cobblestone", "paving_stones",
    "interlock", "sett", "metal", "tartan",
}
BAD_NAME_RE = re.compile(
    r"\b(sidewalk|platform|metro|station|railway|rail|airport|mall|market|bazaar|"
    r"overpass|underpass|footbridge|subway|flyover|colony|residential|bypass|"
    r"school|college|hospital|apartment|industrial|factory|highway|street|junction|"
    r"bank|police|parking|driveway|bicycle|biking|cycle|cycling|mtb|jogging|"
    r"avenue|road|rue\s+|boulevard|estrada|rua\s+)\b",
    re.I,
)
BASE_TRAIL_KW = (
    r"trail|trek|hike|hiking|peak|summit|pass|ridge|valley|canyon|gorge|glacier|"
    r"meadow|camp|lake|waterfall|falls|cave|hill|sanctuary|reserve|national\s+park|"
    r"monastery|fort|ruins|mont|monte|mt\.|mount|sentier|trilho|vereda|caminho"
)

AF_TEMP_TABLES = (
    "af_towns", "af_rel_tmp", "af_urban", "af_urban_sub", "af_ways",
    "af_pk_sub", "af_keep", "af_cl", "af_cand", "af_pts", "af_dup", "af_dedup", "af_fc",
)


def sanitize_tag(s, cap=60):
    if not s:
        return ""
    return re.sub(r"[\t\r\n\x00]+", " ", str(s)).strip()[:cap]


def clean_name(props, cap=140):
    for key in NAME_KEYS:
        val = (props.get(key) or "").strip()
        if not val:
            continue
        val = (
            val.replace("№", "#")
               .replace("–", "-").replace("—", "-")
               .replace("’", "'").replace("‘", "'")
               .replace("\t", " ").replace("\r", " ").replace("\n", " ").replace("\x00", "")
        )
        if LATIN_OK_RE.match(val):
            val = re.sub(r"\s+", " ", val).strip()
            if val:
                return val[:cap]
    return ""


def opl_unescape(s):
    return re.sub(r"%([0-9a-fA-F]+)%", lambda m: chr(int(m.group(1), 16)), s)


def drop_af_tables(conn):
    cur = conn.cursor()
    for t in AF_TEMP_TABLES:
        cur.execute(f"DROP TABLE IF EXISTS {t};")
    conn.commit()


def ensure_pbf_and_extracts(slug, cfg):
    cdir = os.path.join(DATA_DIR, slug)
    os.makedirs(cdir, exist_ok=True)
    main_pbf = os.path.join(cdir, f"{slug}-latest.osm.pbf")
    if not os.path.exists(main_pbf) or os.path.getsize(main_pbf) < 500_000:
        print(f"[Download] {cfg['country']}: {cfg['url']} -> {main_pbf}", flush=True)
        subprocess.run(
            ["curl", "-L", "-f", "--retry", "4", "--retry-delay", "3", "-sS", "-o", main_pbf + ".tmp", cfg["url"]],
            check=True,
        )
        os.replace(main_pbf + ".tmp", main_pbf)
        mb = os.path.getsize(main_pbf) / (1024 * 1024)
        print(f"[Download] {cfg['country']}: saved {mb:.1f} MB", flush=True)
    else:
        mb = os.path.getsize(main_pbf) / (1024 * 1024)
        print(f"[Download] {cfg['country']}: cached {mb:.1f} MB", flush=True)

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
            "r/route=hiking,foot,mountaineering,horse,via_ferrata",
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
        cmd = ["osmium", "tags-filter", "--overwrite", "-o", out_p, main_pbf] + filters
        subprocess.run(cmd, check=True)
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
        if len(tiles) > 1600:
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


def sql_countries(countries):
    return ", ".join("'" + c.replace("'", "''") + "'" for c in countries)


def load_parks(conn, slug, cdir, cfg):
    country = cfg["country"]
    cur = conn.cursor()
    cur.execute("DELETE FROM public.parks WHERE country = %s;", (country,))
    pbf = os.path.join(cdir, f"{slug}-parks.osm.pbf")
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
        nm = clean_name(p, 120)
        if not nm or nm.lower() in seen:
            continue
        nl = nm.lower()
        bnd = (p.get("boundary") or "").lower()
        ls = (p.get("leisure") or "").lower()
        lu = (p.get("landuse") or "").lower()
        pc = sanitize_tag(p.get("protect_class"), 20)
        if bnd == "national_park" or "national park" in nl or "parc national" in nl or "parque nacional" in nl:
            kind, prio = "national_park", 1
        elif "strictly protected" in nl or "strict nature" in nl or pc in ("1", "1a", "1b"):
            kind, prio = "protected_area", 1
        elif "wildlife" in nl or "sanctuary" in nl or "game reserve" in nl or "faunal" in nl:
            kind, prio = "wildlife_sanctuary", 2
        elif ls == "nature_reserve" or "nature reserve" in nl or "conservation" in nl or "reserve" in nl or "monument" in nl:
            kind, prio = "conservation_area", 2
        elif lu == "forest":
            kind, prio = "forest", 3
        else:
            kind, prio = "protected_area", 2
        seen.add(nm.lower())
        rows.append((
            nm, kind, prio, country, country, pc or None,
            sanitize_tag(p.get("operator"), 120) or None,
            sanitize_tag(p.get("website"), 200) or None,
            sanitize_tag(p.get("description"), 300) or None,
            json.dumps(g),
        ))
    proc.wait()
    if rows:
        for i in range(0, len(rows), 200):
            cur.executemany("""
                INSERT INTO public.parks (name, kind, prio, country, collection, protect_class, operator, website, description, geom, area_km2)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s,
                        st_multi(st_makevalid(st_setsrid(st_geomfromgeojson(%s), 4326))), 0)
            """, rows[i:i + 200])
        cur.execute("""
            DELETE FROM public.parks WHERE country = %s AND (geom IS NULL OR st_isempty(geom));
            UPDATE public.parks SET area_km2 = round((st_area(geom::geography) / 1e6)::numeric, 1)
            WHERE country = %s;
            DELETE FROM public.parks WHERE country = %s AND coalesce(area_km2, 0) < 1.0;
        """, (country, country, country))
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
    conn.commit()
    cur.execute("SELECT count(*), round(coalesce(sum(area_km2),0)::numeric) FROM public.parks WHERE country = %s;", (country,))
    cnt, km2 = cur.fetchone()
    print(f"[Parks] {country}: {cnt} protected areas ({km2} km2)", flush=True)


def load_places_and_towns(conn, slug, cdir, cfg):
    country = cfg["country"]
    cur = conn.cursor()
    cur.execute("DELETE FROM public.places WHERE country = %s;", (country,))
    cur.execute("DROP TABLE IF EXISTS af_towns; CREATE UNLOGGED TABLE af_towns (name text, kind text, geom geometry(Point,4326));")
    pbf = os.path.join(cdir, f"{slug}-places.osm.pbf")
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
            kind = sanitize_tag(p["natural"].lower(), 40)
        elif p.get("tourism"):
            kind = sanitize_tag(p["tourism"].lower(), 40)
        elif p.get("historic"):
            kind = sanitize_tag(p["historic"].lower(), 40)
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
    if p_rows:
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
    if t_rows:
        for i in range(0, len(t_rows), 2000):
            cur.executemany("INSERT INTO af_towns VALUES (%s, %s, st_geomfromewkt(%s))", t_rows[i:i + 2000])
    cur.execute("CREATE INDEX ON af_towns USING gist (geom);")
    conn.commit()
    cur.execute("SELECT count(*) FROM public.places WHERE country = %s;", (country,))
    final_p = cur.fetchone()[0]
    print(f"[Places] {country}: {final_p} outdoor places · {len(t_rows)} settlements for nearest_town", flush=True)


def load_features(conn, slug, cdir, cfg):
    country = cfg["country"]
    # Parse OSM extract BEFORE acquiring table lock so lock hold time is minimal!
    pbf = os.path.join(cdir, f"{slug}-features.osm.pbf")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", pbf], stdout=subprocess.PIPE, text=True)
    parsed = []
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
        parsed.append((country, kind, nm, ele_m, None, f"SRID=4326;POINT({lon:.6f} {lat:.6f})"))
    proc.wait()

    cur = conn.cursor()
    cur.execute("LOCK TABLE public.features IN SHARE ROW EXCLUSIVE MODE;")
    cur.execute("DELETE FROM public.features WHERE country = %s;", (country,))
    cur.execute("SELECT coalesce(max(id), 0) + 1 FROM public.features;")
    next_id = cur.fetchone()[0]
    if parsed:
        rows = [(next_id + idx,) + rec for idx, rec in enumerate(parsed)]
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
    conn.commit()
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
        rt = (tags.get("route") or "").lower()
        if rt not in ("hiking", "foot", "mountaineering", "horse", "via_ferrata"):
            continue
        nm = clean_name(tags) or f"{country} {rt} route"
        if BAD_NAME_RE.search(nm):
            continue
        lines = [wg[w] for w in wids if w in wg]
        if not lines:
            continue
        km_v = sum(sum(km_dist(a, b) for a, b in zip(l, l[1:])) for l in lines)
        if km_v < 0.35 or km_v > 300:
            continue
        for l in lines:
            for c in l[::max(1, len(l) // 10)]:
                x, y = txy(c[0], c[1])
                needed.add((int(x), int(y)))
        parsed.append((nm, rt, km_v, lines))

    missing = [t for t in needed if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
    print(f"[Relations] {country}: {len(parsed)} routes · DEM tiles needed={len(needed)} missing={len(missing)}", flush=True)
    if missing:
        with ThreadPoolExecutor(24) as ex:
            list(ex.map(fetch_tile, missing))

    ins = []
    for nm, rt, km_v, lines in parsed:
        gain_i, desc_i, min_e, max_e, prof = compute_dem_profile(lines, km_v)
        rtype, cls, est_h, diff_lbl = classify_trail(km_v, gain_i, max_e, lines)
        wkt = "SRID=4326;MULTILINESTRING(" + ",".join("(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in l) + ")" for l in lines) + ")"
        descr = f"Official OpenStreetMap {rt} route in {country}."
        ins.append((nm, descr, "osm hiking route", cls, round(float(km_v), 2), country, country, country,
                    wkt, gain_i, desc_i, min_e, max_e, json.dumps(prof), diff_lbl, est_h, rtype))

    if ins:
        if cfg["dedup_against"]:
            cur.execute("DROP TABLE IF EXISTS af_rel_tmp;")
            cur.execute("""
                CREATE UNLOGGED TABLE af_rel_tmp (
                    name text, descr text, kind text, cls text, km real,
                    country text, collection text, region text, geom geometry(MultiLineString,4326),
                    gain_m int, descent_m int, min_ele int, max_ele int, profile jsonb,
                    difficulty text, est_hours real, route_type text
                );
            """)
            cur.executemany("""
                INSERT INTO af_rel_tmp VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
            """, ins)
            in_list = sql_countries(cfg["dedup_against"])
            cur.execute(f"""
                INSERT INTO public.trails (
                    name, description, kind, class, length_km, country, collection, region, geom,
                    gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type,
                    park_name
                )
                SELECT r.name, r.descr, r.kind, r.cls, r.km, r.country, r.collection, r.region, r.geom,
                       r.gain_m, r.descent_m, r.min_ele, r.max_ele, r.profile, r.difficulty, r.est_hours, r.route_type,
                       (SELECT pk.name FROM public.parks pk
                        WHERE pk.country = %s
                          AND st_intersects(pk.geom, st_lineinterpolatepoint(st_geometryn(r.geom, 1), 0.5))
                        LIMIT 1)
                FROM af_rel_tmp r
                WHERE NOT EXISTS (
                    SELECT 1 FROM (
                        SELECT st_lineinterpolatepoint(st_geometryn(r.geom, 1), least(1.0, greatest(0.0, n / 8.0))) AS pt
                        FROM generate_series(0, 8) n
                    ) pts
                    WHERE EXISTS (
                        SELECT 1 FROM public.trails t
                        WHERE t.country IN ({in_list}) AND st_dwithin(t.geom, pts.pt, 0.00038)
                    )
                    HAVING count(*) >= 5
                );
            """, (country,))
            inserted = cur.rowcount
            cur.execute("DROP TABLE IF EXISTS af_rel_tmp;")
        else:
            cur.executemany("""
                INSERT INTO public.trails (
                    name, description, kind, class, length_km, country, collection, region, geom,
                    gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
            """, ins)
            inserted = len(ins)
            cur.execute("""
                UPDATE public.trails t
                SET park_name = (
                    SELECT pk.name FROM public.parks pk
                    WHERE pk.country = %s
                      AND st_intersects(pk.geom, st_lineinterpolatepoint(st_geometryn(t.geom, 1), 0.5))
                    LIMIT 1
                )
                WHERE t.country = %s AND t.park_name IS NULL;
            """, (country, country))
    else:
        inserted = 0
    conn.commit()
    print(f"[Relations] {country}: inserted {inserted} official route relations", flush=True)


def load_paths_and_tracks(conn, slug, cdir, cfg):
    country = cfg["country"]
    trail_re = re.compile(rf"\b({BASE_TRAIL_KW}|{cfg['extra_kw']})\b", re.I)
    dedup_countries = [country] + list(cfg["dedup_against"])
    dedup_in = sql_countries(dedup_countries)

    cur = conn.cursor()
    cur.execute("SET work_mem = '1GB';")
    for t in ("af_urban", "af_urban_sub", "af_ways", "af_pk_sub", "af_keep", "af_cl", "af_cand", "af_pts", "af_dup", "af_dedup"):
        cur.execute(f"DROP TABLE IF EXISTS {t};")

    # Urban polygons (subdivided for fast spatial index checks)
    cur.execute("CREATE UNLOGGED TABLE af_urban (geom geometry(Geometry,4326));")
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
                cur.executemany("INSERT INTO af_urban VALUES (st_makevalid(st_setsrid(st_geomfromgeojson(%s),4326)))", ubatch)
                ubatch.clear()
    proc.wait()
    if ubatch:
        cur.executemany("INSERT INTO af_urban VALUES (st_makevalid(st_setsrid(st_geomfromgeojson(%s),4326)))", ubatch)
    cur.execute("""
        CREATE UNLOGGED TABLE af_urban_sub AS
        SELECT st_subdivide(geom, 256) AS geom FROM af_urban WHERE geom IS NOT NULL AND NOT st_isempty(geom);
        DROP TABLE IF EXISTS af_urban;
        CREATE INDEX ON af_urban_sub USING gist (geom);
    """)
    conn.commit()

    # Unpaved paths, footways, bridleways, steps, via ferrata, tracks
    cur.execute("""
        CREATE UNLOGGED TABLE af_ways (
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
        surf = sanitize_tag((p.get("surface") or "").lower(), 40)
        if surf in BAD_SURFACE and hw not in ("steps", "via_ferrata"):
            continue
        if hw == "footway" and (p.get("footway") or "").lower() in ("sidewalk", "crossing", "traffic_island"):
            continue
        nm = clean_name(p)
        if nm and BAD_NAME_RE.search(nm):
            continue
        has_sig = bool(
            (nm and trail_re.search(nm))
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
        sac = sanitize_tag((p.get("sac_scale") or "").lower(), 40)
        oid = abs(int(p.get("@id", 0) or 0))
        coords = g["coordinates"]
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in coords) + ")"
        batch.append((oid, hw, nm, sac, surf, "t" if has_sig else "f", wkt))
        kept += 1
        if len(batch) >= 15000:
            copy_rows(cur, "af_ways", batch)
            batch.clear()
    proc.wait()
    if batch:
        copy_rows(cur, "af_ways", batch)
    cur.execute("CREATE INDEX ON af_ways USING gist (geom);")
    conn.commit()
    print(f"[Paths] {country}: loaded {kept} unpaved ways", flush=True)

    cur.execute("""
        CREATE UNLOGGED TABLE af_pk_sub AS
        SELECT name, st_subdivide(st_makevalid(st_simplify(geom, 0.0008)), 256) AS geom
        FROM public.parks WHERE country = %s;
        CREATE INDEX ON af_pk_sub USING gist (geom);

        CREATE UNLOGGED TABLE af_keep AS
        WITH wm AS (SELECT *, st_lineinterpolatepoint(geom, 0.5) AS mid FROM af_ways)
        SELECT w.oid, w.highway, w.name, w.sac, w.surface, w.trail_named, w.geom,
               (SELECT pk.name FROM af_pk_sub pk WHERE st_intersects(pk.geom, w.mid) LIMIT 1) AS pname
        FROM wm w
        WHERE w.trail_named
           OR w.sac <> ''
           OR w.highway = 'via_ferrata'
           OR EXISTS (SELECT 1 FROM af_pk_sub pk WHERE st_intersects(pk.geom, w.mid))
           OR NOT EXISTS (SELECT 1 FROM af_urban_sub u WHERE st_intersects(u.geom, w.mid));
        CREATE INDEX ON af_keep USING gist (geom);
    """, (country,))
    cur.execute("SELECT count(*) FROM af_keep;")
    keep_n = cur.fetchone()[0]
    print(f"[Paths] {country}: af_keep={keep_n} ways", flush=True)

    if keep_n > 100000:
        print(f"[Paths] {country}: using latitude-partitioned st_clusterdbscan (af_keep > 100k)", flush=True)
        cur.execute("""
            CREATE UNLOGGED TABLE af_cl AS
            WITH raw AS (
                SELECT floor(st_y(st_startpoint(geom)))::int AS py,
                       st_clusterdbscan(geom, 0.00025, 1) OVER (PARTITION BY floor(st_y(st_startpoint(geom)))::int) AS scid,
                       oid, highway, name, sac, surface, trail_named, geom, pname
                FROM af_keep
            )
            SELECT (py::bigint * 10000000 + coalesce(scid, 0)::bigint) AS cid,
                   oid, highway, name, sac, surface, trail_named, geom, pname
            FROM raw;
        """)
    else:
        cur.execute("""
            CREATE UNLOGGED TABLE af_cl AS
            SELECT st_clusterdbscan(geom, 0.00025, 1) OVER ()::bigint AS cid,
                   oid, highway, name, sac, surface, trail_named, geom, pname
            FROM af_keep;
        """)
    conn.commit()

    cur.execute(f"""
        CREATE UNLOGGED TABLE af_cand AS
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
            FROM af_cl GROUP BY cid
            HAVING sum(st_length(geom::geography))/1000.0 BETWEEN 0.35 AND 65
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
        CREATE INDEX ON af_cand USING gist (geom);

        CREATE UNLOGGED TABLE af_pts AS
        SELECT c.qid, n, st_lineinterpolatepoint(st_geometryn(c.geom, 1), least(1.0, greatest(0.0, n / 8.0))) AS pt
        FROM af_cand c, generate_series(0, 8) n;
        CREATE INDEX ON af_pts USING gist (pt);

        CREATE UNLOGGED TABLE af_dup AS
        SELECT p.qid FROM af_pts p
        WHERE EXISTS (SELECT 1 FROM public.trails t WHERE t.country IN ({dedup_in}) AND st_dwithin(t.geom, p.pt, 0.00038))
        GROUP BY p.qid HAVING count(*) >= 5;

        CREATE UNLOGGED TABLE af_dedup AS
        SELECT c.*, st_asgeojson(c.geom)::text AS gj FROM af_cand c WHERE c.qid NOT IN (SELECT qid FROM af_dup);
    """)
    conn.commit()

    cur.execute("SELECT qid, kind, name, km, in_park, pname, explicit_trail, top_hw, surf, gj FROM af_dedup;")
    rows = cur.fetchall()
    print(f"[Paths] {country}: deduped candidates to evaluate with DEM: {len(rows)}", flush=True)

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
    print(f"[DEM] {country}: tiles needed={len(needed)}, fetching missing={len(missing)}...", flush=True)
    if missing:
        with ThreadPoolExecutor(24) as ex:
            list(ex.map(fetch_tile, missing))

    cur.execute("SELECT name, st_x(geom), st_y(geom) FROM public.places WHERE country=%s AND name IS NOT NULL;", (country,))
    pl_list = cur.fetchall()
    cur.execute("SELECT name, st_x(geom), st_y(geom) FROM af_towns WHERE name IS NOT NULL;")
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
                        score = d + pri * 8.0
                        if best is None or score < best[0]:
                            best = (score, nm)
        return best[1] if best else None

    accepted = []
    dropped = 0
    for qid, kind, name, km_v, in_park, pname, exp_tr, top_hw, surf, parts in parsed:
        gain_i, desc_i, min_e, max_e, prof = compute_dem_profile(parts, km_v)
        if exp_tr or in_park:
            ok = True
        elif top_hw in ("path", "footway", "bridleway", "steps"):
            ok = (gain_i >= 15) or (km_v >= 0.7)
        else:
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
        DROP TABLE IF EXISTS af_fc;
        CREATE UNLOGGED TABLE af_fc AS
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
        FROM af_fc fc WHERE t.id = fc.id;
        DROP TABLE IF EXISTS af_fc;
    """, (country, country))
    cur.execute("""
        WITH nn AS (
            SELECT tr.id, tw.name,
                   round((st_distance(st_centroid(st_envelope(tr.geom))::geography, tw.geom::geography) / 1000.0)::numeric, 1)::real AS dkm
            FROM public.trails tr
            CROSS JOIN LATERAL (
                SELECT name, geom FROM af_towns tw
                ORDER BY tw.geom <-> st_centroid(st_envelope(tr.geom)) LIMIT 1
            ) tw
            WHERE tr.country = %s AND (tr.nearest_town IS NULL OR tr.nearest_town = '')
        )
        UPDATE public.trails tr
        SET nearest_town = nn.name, nearest_town_km = nn.dkm
        FROM nn WHERE tr.id = nn.id AND nn.dkm <= %s;
    """, (country, town_max_km))
    conn.commit()
    drop_af_tables(conn)
    print(f"[Links] {country}: computed feature counts & nearest_town, dropped all af_* tables", flush=True)


def run_country(conn, slug):
    cfg = COUNTRIES[slug]
    country = cfg["country"]
    print(f"\n================ {country.upper()} ================", flush=True)
    cdir = ensure_pbf_and_extracts(slug, cfg)
    cur = conn.cursor()
    cur.execute("DELETE FROM public.trails WHERE country = %s;", (country,))
    conn.commit()
    load_parks(conn, slug, cdir, cfg)
    load_places_and_towns(conn, slug, cdir, cfg)
    load_features(conn, slug, cdir, cfg)
    load_relations(conn, slug, cdir, cfg)
    load_paths_and_tracks(conn, slug, cdir, cfg)
    enrich_local_links(conn, cfg)
    cur.execute("""
        SELECT count(*), round(coalesce(sum(length_km),0)::numeric),
               count(*) FILTER (WHERE name NOT LIKE 'Trail in %%' AND name NOT LIKE 'Track in %%'
                                  AND name NOT LIKE 'Path near %%' AND name NOT LIKE 'Track near %%'
                                  AND name NOT LIKE 'Path in %%'),
               count(*) FILTER (WHERE park_name IS NOT NULL),
               count(*) FILTER (WHERE gain_m > 0)
        FROM public.trails WHERE country = %s;
    """, (country,))
    print(f"=== {country.upper()} DONE (trails, km, named, in_park, with_gain) === {cur.fetchone()}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--countries", default=DEFAULT_ORDER)
    ap.add_argument("--download-only", action="store_true")
    args = ap.parse_args()
    slugs = [s.strip().lower() for s in args.countries.split(",") if s.strip()]
    for s in slugs:
        if s not in COUNTRIES:
            raise SystemExit(f"Unknown country slug: {s}")
    if args.download_only:
        def dl(s):
            ensure_pbf_and_extracts(s, COUNTRIES[s])
        with ThreadPoolExecutor(3) as ex:
            list(ex.map(dl, slugs))
        return
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    try:
        for s in slugs:
            run_country(conn, s)
    finally:
        try:
            drop_af_tables(conn)
        except Exception:
            pass
        conn.close()


if __name__ == "__main__":
    main()
