#!/usr/bin/env python3
"""
Reusable multi-country OpenStreetMap + AWS Terrarium DEM importer.
Supports Kyrgyzstan, Tajikistan, Pakistan, and Taiwan (100% real verified open data):
  1. Download Geofabrik OSM PBF into db/data/<slug>/ and extract 6 filtered layers with osmium.
  2. Protected areas -> public.parks (lowercase snake_case kind, prio NOT NULL, >= 1.0 km2).
  3. Named outdoor places -> public.places; settlements -> temp table imp_towns for KNN naming.
  4. Trailside features (water, camp, shelter, falls, view) -> public.features (explicit id PK).
  5. Official OSM route=hiking|foot|mountaineering|horse relations -> public.trails.
  6. Unpaved footpaths, mountain paths, bridleways, steps, via ferrata, and mountain/park tracks
     (urban-masked + DEM-filtered) -> public.trails, with KNN English landmark names for unnamed
     or non-Latin-only paths.
  7. Refresh feature counts (water_count, camp_count, viewpoint_count) and nearest_town.

Idempotent per country: deletes existing rows for the target country before inserting.
Never modifies or deletes any other country.
Pakistan cross-deduplicates against India (border/J&K/Ladakh Geofabrik overlap).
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
    "kyrgyzstan": {
        "country": "Kyrgyzstan",
        "url": "https://download.geofabrik.de/asia/kyrgyzstan-latest.osm.pbf",
        "photo_code": "r-kg",
        "extra_kw": (
            r"ala-kul|karakol|arashan|song-kul|suusamyr|lenin|tian\s+shan|ashuu|"
            r"bel|tor|suu|kol|jailoo|jyrgalan|arslanbob|sary-chelek|chong-kemin"
        ),
        "dedup_against": [],
        "town_max_km": 60,
        "keep_non_latin_as_named": False,
        "park_match_extra": r"national park|strictly protected|zapovednik|nature reserve|zakaznik",
    },
    "tajikistan": {
        "country": "Tajikistan",
        "url": "https://download.geofabrik.de/asia/tajikistan-latest.osm.pbf",
        "photo_code": "r-tj",
        "extra_kw": (
            r"pamir|fann|iskanderkul|kulikalon|allaudin|wakhan|bartang|yagnob|"
            r"haft\s+kul|marguzor|kuh|dara|kul|dovon|kotal"
        ),
        "dedup_against": [],
        "town_max_km": 60,
        "keep_non_latin_as_named": False,
        "park_match_extra": r"national park|strictly protected|zapovednik|nature reserve|zakaznik",
    },
    "pakistan": {
        "country": "Pakistan",
        "url": "https://download.geofabrik.de/asia/pakistan-latest.osm.pbf",
        "photo_code": "r-pk",
        "extra_kw": (
            r"karakoram|baltoro|gondogoro|concordia|k2|nanga\s+parbat|fairy\s+meadows|"
            r"rakaposhi|hunza|passu|skardu|deosai|margalla|naran|kaghan|swat|chitral|"
            r"tirich|shimshal|snow\s+lake|biafo|hispar|gali|top|galli|sar|dara"
        ),
        "dedup_against": ["India"],
        "town_max_km": 60,
        "keep_non_latin_as_named": False,
        "park_match_extra": r"national park|game reserve|wildlife sanctuary|nature reserve",
    },
    "taiwan": {
        "country": "Taiwan",
        "url": "https://download.geofabrik.de/asia/taiwan-latest.osm.pbf",
        "photo_code": "r-tw",
        "extra_kw": (
            r"yushan|jade\s+mountain|xueshan|snow\s+mountain|taroko|alishan|hehuanshan|"
            r"yangmingshan|nenggao|qilai|dabajian|beidawu|taipingshan|zhuilu|shakadang|"
            r"xiangshan|shan|historic\s+trail|old\s+trail|ancient\s+trail"
        ),
        "dedup_against": [],
        "town_max_km": 40,
        "keep_non_latin_as_named": True,
        "park_match_extra": r"national park|forest recreation|nature reserve|wildlife refuge|scenic area",
    },
    "kazakhstan": {
        "country": "Kazakhstan",
        "url": "https://download.geofabrik.de/asia/kazakhstan-latest.osm.pbf",
        "photo_code": "r-kz",
        "extra_kw": (
            r"alatau|ile-alatau|almaty|charyn|kolsai|kaindy|altai|belukha|koton-karagai|"
            r"katon-karagay|burabay|borovoe|bayanaul|aksu|zhabagly|karkaraly|shymbulak|"
            r"kok-zhailau|furmanov|pik|shyn|kol|say|ushchelye|pereval"
        ),
        "dedup_against": ["Kyrgyzstan"],
        "town_max_km": 80,
        "keep_non_latin_as_named": False,
        "park_match_extra": r"national park|strictly protected|zapovednik|nature reserve|zakaznik",
    },
    "malaysia": {
        "country": "Malaysia",
        "url": "https://download.geofabrik.de/asia/malaysia-singapore-brunei-latest.osm.pbf",
        "photo_code": "r-my",
        "extra_kw": (
            r"kinabalu|taman\s+negara|cameron|tahan|fraser|mulu|penang\s+hill|trusmadi|"
            r"korbu|gayong|yong\s+belar|yong\s+yap|bintang|nuang|ledang|ophir|broga|"
            r"tabur|santubong|bako|crocker|maliau|danum|gunung|bukit|air\s+terjun|laluan|denai|hutan"
        ),
        "dedup_against": ["Thailand"],
        "exclude_bboxes": [(103.58, 1.15, 104.09, 1.475), (114.05, 4.00, 115.37, 5.06)],
        "town_max_km": 50,
        "keep_non_latin_as_named": False,
        "park_match_extra": r"national park|state park|forest reserve|wildlife reserve|nature reserve",
    },
    "philippines": {
        "country": "Philippines",
        "url": "https://download.geofabrik.de/asia/philippines-latest.osm.pbf",
        "photo_code": "r-ph",
        "extra_kw": (
            r"pulag|apo|pinatubo|batad|banaue|ulap|kitanglad|halcon|mayon|sagada|kanlaon|"
            r"guiting-guiting|banahaw|makiling|maculot|batulao|pico\s+de\s+loro|talamitam|"
            r"daraitan|marami|tapulao|amuyao|dulang-dulang|kalatungan|hibok|taal|mt\.|mount|"
            r"bundok|falls|ridge|summit"
        ),
        "dedup_against": [],
        "town_max_km": 40,
        "keep_non_latin_as_named": False,
        "park_match_extra": r"national park|natural park|protected landscape|forest reserve|wildlife sanctuary",
    },
}

# Extended Cyrillic -> Latin transliteration (Mongolian + Kyrgyz + Tajik + Kazakh + Russian)
CYR_MAP = {
    "А": "A", "а": "a", "Ә": "Ä", "ә": "ä", "Б": "B", "б": "b", "В": "V", "в": "v", "Г": "G", "г": "g",
    "Ғ": "Gh", "ғ": "gh", "Д": "D", "д": "d", "Е": "Ye", "е": "ye", "Ё": "Yo", "ё": "yo",
    "Ж": "J", "ж": "j", "З": "Z", "з": "z", "И": "I", "и": "i", "Ӣ": "Ī", "ӣ": "ī",
    "Й": "I", "й": "i", "І": "I", "і": "i", "К": "K", "к": "k", "Қ": "Q", "қ": "q", "Л": "L", "л": "l",
    "М": "M", "м": "m", "Н": "N", "н": "n", "Ң": "Ng", "ң": "ng", "О": "O", "о": "o",
    "Ө": "Ö", "ө": "ö", "П": "P", "п": "p", "Р": "R", "р": "r", "С": "S", "с": "s",
    "Т": "T", "т": "t", "У": "U", "у": "u", "Ӯ": "Ū", "ӯ": "ū", "Ұ": "Ū", "ұ": "ū", "Ү": "Ü", "ү": "ü",
    "Ф": "F", "ф": "f", "Х": "Kh", "х": "kh", "Ҳ": "H", "ҳ": "h", "Һ": "H", "һ": "h", "Ц": "Ts", "ц": "ts",
    "Ч": "Ch", "ч": "ch", "Ҷ": "J", "ҷ": "j", "Ш": "Sh", "ш": "sh", "Щ": "Shch", "щ": "shch",
    "Ы": "Y", "ы": "y", "Э": "E", "э": "e", "Ю": "Yu", "ю": "yu", "Я": "Ya", "я": "ya",
    "Ъ": "", "ъ": "", "Ь": "", "ь": "",
}
CYR_RE = re.compile(r"[\u0400-\u04ff]")
LATIN_OK_RE = re.compile(r"^[\x20-\x7e\u00c0-\u024f]+$")
NAME_KEYS = (
    "name:en", "int_name", "name:en-US", "alt_name:en", "name",
    "name:zh-Latn-pinyin", "name:zh-Latn", "name:zh_pinyin", "name:ky-Latn", "name:tg-Latn", "name:fr", "name:de",
)

BAD_SURFACE = {
    "asphalt", "paved", "concrete", "cobblestone", "paving_stones", "interlock", "sett", "metal", "tartan"
}
BAD_NAME_RE = re.compile(
    r"\b(sidewalk|platform|metro|station|railway|rail|airport|mall|market|bazaar|overpass|underpass|"
    r"footbridge|subway|flyover|colony|residential|bypass|school|college|hospital|apartment|"
    r"industrial|factory|highway|street|junction|bank|police|parking|driveway|bicycle|biking|"
    r"cycle|cycling|mtb|jogging|ulitsa|prospekt|avenue|road)\b",
    re.I,
)
BASE_TRAIL_KW = (
    r"trail|trek|hike|hiking|peak|summit|pass|ridge|valley|canyon|gorge|glacier|meadow|camp|"
    r"lake|waterfall|falls|cave|hill|sanctuary|reserve|national\s+park|monastery|fort|ruins"
)
# Taiwan CJK hiking-trail / peak indicators (used solely as a boolean filter signal, never stored as CJK)
CJK_TRAIL_RE = re.compile(r"(步道|古道|越嶺|山徑|登山|步徑|山|峰|瀑布|湖|嶺|坪|谷|峽|國家公園|自然保留)")


def translit(s):
    if not s or not CYR_RE.search(s):
        return s or ""
    return "".join(CYR_MAP.get(ch, ch) for ch in s)


def clean_name(props, cap=140):
    for key in NAME_KEYS:
        val = (props.get(key) or "").strip()
        if not val:
            continue
        val = translit(val)
        val = val.replace("№", "#").replace("–", "-").replace("—", "-").replace("’", "'").replace("‘", "'")
        if LATIN_OK_RE.match(val):
            val = re.sub(r"\s+", " ", val).strip()
            if val:
                return val[:cap]
    return ""


def opl_unescape(s):
    return re.sub(r"%([0-9a-fA-F]+)%", lambda m: chr(int(m.group(1), 16)), s)


def ensure_pbf_and_extracts(slug, cfg):
    cdir = os.path.join(DATA_DIR, slug)
    os.makedirs(cdir, exist_ok=True)
    main_pbf = os.path.join(cdir, f"{slug}-latest.osm.pbf")
    if not os.path.exists(main_pbf) or os.path.getsize(main_pbf) < 1_000_000:
        print(f"[Download] {cfg['country']}: {cfg['url']} -> {main_pbf}", flush=True)
        subprocess.run(["curl", "-L", "-f", "--retry", "3", "-sS", "-o", main_pbf + ".tmp", cfg["url"]], check=True)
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


def in_excluded_bbox(lon, lat, bboxes):
    for x1, y1, x2, y2 in bboxes or ():
        if x1 <= lon <= x2 and y1 <= lat <= y2:
            return True
    return False


def exclude_sql_clause(col, bboxes):
    if not bboxes:
        return ""
    parts = [
        f"st_intersects({col}, st_makeenvelope({x1}, {y1}, {x2}, {y2}, 4326))"
        for x1, y1, x2, y2 in bboxes
    ]
    return " OR ".join(parts)


def load_parks(cur, slug, cdir, cfg):
    country = cfg["country"]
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
        pc = (p.get("protect_class") or "").strip()
        if bnd == "national_park" or "national park" in nl:
            kind, prio = "national_park", 1
        elif "strictly protected" in nl or "zapovednik" in nl or pc in ("1", "1a", "1b"):
            kind, prio = "protected_area", 1
        elif "wildlife" in nl or "sanctuary" in nl or "game reserve" in nl:
            kind, prio = "wildlife_sanctuary", 2
        elif ls == "nature_reserve" or "nature reserve" in nl or "conservation" in nl or "zakaznik" in nl or "monument" in nl:
            kind, prio = "conservation_area", 2
        elif lu == "forest":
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
    if rows:
        cur.executemany("""
            INSERT INTO public.parks (name, kind, prio, country, collection, protect_class, operator, website, description, geom, area_km2)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s,
                    st_multi(st_makevalid(st_setsrid(st_geomfromgeojson(%s), 4326))), 0)
        """, rows)
        cur.execute("""
            UPDATE public.parks SET area_km2 = round((st_area(geom::geography) / 1e6)::numeric, 1)
            WHERE country = %s;
            DELETE FROM public.parks WHERE country = %s AND coalesce(area_km2, 0) < 1.0;
        """, (country, country))
        ex_sql = exclude_sql_clause("st_pointonsurface(geom)", cfg.get("exclude_bboxes"))
        if ex_sql:
            cur.execute(f"DELETE FROM public.parks WHERE country = %s AND ({ex_sql});", (country,))
            if cur.rowcount:
                print(f"[Parks] {country}: excluded {cur.rowcount} parks in excluded bboxes", flush=True)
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
    cur.execute("DROP TABLE IF EXISTS imp_towns; CREATE UNLOGGED TABLE imp_towns (name text, kind text, geom geometry(Point,4326));")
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
        if in_excluded_bbox(lon, lat, cfg.get("exclude_bboxes")):
            continue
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
            cur.executemany("INSERT INTO imp_towns VALUES (%s, %s, st_geomfromewkt(%s))", t_rows[i:i + 2000])
    cur.execute("CREATE INDEX ON imp_towns USING gist (geom);")
    cur.execute("SELECT count(*) FROM public.places WHERE country = %s;", (country,))
    final_p = cur.fetchone()[0]
    print(f"[Places] {country}: {final_p} outdoor places · {len(t_rows)} settlements for nearest_town", flush=True)


def load_features(cur, slug, cdir, cfg):
    country = cfg["country"]
    cur.execute("DELETE FROM public.features WHERE country = %s;", (country,))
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
        if in_excluded_bbox(lon, lat, cfg.get("exclude_bboxes")):
            continue
        nm = clean_name(p, 100) or None
        ele_raw = str(p.get("ele") or "").replace(",", "").strip()
        ele_m = int(float(ele_raw)) if re.match(r"^-?\d+(?:\.\d+)?$", ele_raw) else None
        rows.append((next_id, country, kind, nm, ele_m, None, f"SRID=4326;POINT({lon:.6f} {lat:.6f})"))
        next_id += 1
    proc.wait()
    if rows:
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
        nm = clean_name(tags) or f"{country} {rt} route"
        if BAD_NAME_RE.search(nm):
            continue
        lines = [wg[w] for w in wids if w in wg]
        if not lines:
            continue
        mid = lines[0][len(lines[0]) // 2]
        if in_excluded_bbox(mid[0], mid[1], cfg.get("exclude_bboxes")):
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
            # Insert via temp table so we can drop border duplicates overlapping India
            cur.execute("DROP TABLE IF EXISTS imp_rel_tmp;")
            cur.execute("""
                CREATE UNLOGGED TABLE imp_rel_tmp (
                    name text, descr text, kind text, cls text, km real,
                    country text, collection text, region text, geom geometry(MultiLineString,4326),
                    gain_m int, descent_m int, min_ele int, max_ele int, profile jsonb,
                    difficulty text, est_hours real, route_type text
                );
            """)
            cur.executemany("""
                INSERT INTO imp_rel_tmp VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
            """, ins)
            in_list = sql_countries(cfg["dedup_against"])
            cur.execute(f"""
                INSERT INTO public.trails (
                    name, description, kind, class, length_km, country, collection, region, geom,
                    gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
                )
                SELECT r.name, r.descr, r.kind, r.cls, r.km, r.country, r.collection, r.region, r.geom,
                       r.gain_m, r.descent_m, r.min_ele, r.max_ele, r.profile, r.difficulty, r.est_hours, r.route_type
                FROM imp_rel_tmp r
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
            """)
            inserted = cur.rowcount
            cur.execute("DROP TABLE IF EXISTS imp_rel_tmp;")
        else:
            cur.executemany("""
                INSERT INTO public.trails (
                    name, description, kind, class, length_km, country, collection, region, geom,
                    gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
            """, ins)
            inserted = len(ins)
    else:
        inserted = 0
    conn.commit()
    print(f"[Relations] {country}: inserted {inserted} famous/official route relations", flush=True)


def load_paths_and_tracks(conn, slug, cdir, cfg):
    country = cfg["country"]
    trail_re = re.compile(rf"\b({BASE_TRAIL_KW}|{cfg['extra_kw']})\b", re.I)
    keep_cjk_sig = cfg["keep_non_latin_as_named"]
    dedup_countries = [country] + list(cfg["dedup_against"])
    dedup_in = sql_countries(dedup_countries)

    cur = conn.cursor()
    cur.execute("SET work_mem = '1GB';")
    cur.execute("DROP TABLE IF EXISTS imp_urban, imp_ways, imp_pk_sub, imp_keep, imp_cl, imp_cand, imp_pts, imp_dup, imp_dedup;")

    # Urban polygons
    cur.execute("CREATE UNLOGGED TABLE imp_urban (geom geometry(Geometry,4326));")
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
                cur.executemany("INSERT INTO imp_urban VALUES (st_makevalid(st_setsrid(st_geomfromgeojson(%s),4326)))", ubatch)
                ubatch.clear()
    proc.wait()
    if ubatch:
        cur.executemany("INSERT INTO imp_urban VALUES (st_makevalid(st_setsrid(st_geomfromgeojson(%s),4326)))", ubatch)
    cur.execute("CREATE INDEX ON imp_urban USING gist (geom);")
    conn.commit()

    # Unpaved paths, footways, bridleways, steps, via ferrata, tracks
    cur.execute("""
        CREATE UNLOGGED TABLE imp_ways (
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
        raw_nm = (p.get("name") or "").strip()
        if nm and BAD_NAME_RE.search(nm):
            continue
        has_sig = bool(
            (nm and trail_re.search(nm))
            or (keep_cjk_sig and raw_nm and CJK_TRAIL_RE.search(raw_nm))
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
        tnamed = bool(has_sig)
        sac = (p.get("sac_scale") or "").lower()
        oid = abs(int(p.get("@id", 0) or 0))
        coords = g["coordinates"]
        mid = coords[len(coords) // 2]
        if in_excluded_bbox(mid[0], mid[1], cfg.get("exclude_bboxes")):
            continue
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in coords) + ")"
        batch.append((oid, hw, nm, sac, surf, "t" if tnamed else "f", wkt))
        kept += 1
        if len(batch) >= 15000:
            copy_rows(cur, "imp_ways", batch)
            batch.clear()
    proc.wait()
    if batch:
        copy_rows(cur, "imp_ways", batch)
    cur.execute("CREATE INDEX ON imp_ways USING gist (geom);")
    conn.commit()
    print(f"[Paths] {country}: loaded {kept} unpaved ways", flush=True)

    cur.execute(f"""
        CREATE UNLOGGED TABLE imp_pk_sub AS
        SELECT name, st_subdivide(st_makevalid(st_simplify(geom, 0.0008)), 256) AS geom
        FROM public.parks WHERE country = %s;
        CREATE INDEX ON imp_pk_sub USING gist (geom);

        CREATE UNLOGGED TABLE imp_keep AS
        SELECT w.*,
               (SELECT pk.name FROM imp_pk_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5)) LIMIT 1) AS pname
        FROM imp_ways w
        WHERE w.trail_named
           OR w.sac <> ''
           OR w.highway = 'via_ferrata'
           OR EXISTS (SELECT 1 FROM imp_pk_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5)))
           OR NOT EXISTS (SELECT 1 FROM imp_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)));
        CREATE INDEX ON imp_keep USING gist (geom);

        CREATE UNLOGGED TABLE imp_cl AS
        SELECT st_clusterdbscan(geom, 0.00025, 1) OVER () AS cid, * FROM imp_keep;

        CREATE UNLOGGED TABLE imp_cand AS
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
            FROM imp_cl GROUP BY cid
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
        CREATE INDEX ON imp_cand USING gist (geom);

        CREATE UNLOGGED TABLE imp_pts AS
        SELECT c.qid, n, st_lineinterpolatepoint(st_geometryn(c.geom, 1), least(1.0, greatest(0.0, n / 8.0))) AS pt
        FROM imp_cand c, generate_series(0, 8) n;
        CREATE INDEX ON imp_pts USING gist (pt);

        CREATE UNLOGGED TABLE imp_dup AS
        SELECT p.qid FROM imp_pts p
        WHERE EXISTS (SELECT 1 FROM public.trails t WHERE t.country IN ({dedup_in}) AND st_dwithin(t.geom, p.pt, 0.00038))
        GROUP BY p.qid HAVING count(*) >= 5;

        CREATE UNLOGGED TABLE imp_dedup AS
        SELECT c.*, st_asgeojson(c.geom)::text AS gj FROM imp_cand c WHERE c.qid NOT IN (SELECT qid FROM imp_dup);
    """, (country,))
    conn.commit()

    cur.execute("SELECT qid, kind, name, km, in_park, pname, explicit_trail, top_hw, surf, gj FROM imp_dedup;")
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
    cur.execute("SELECT name, st_x(geom), st_y(geom) FROM imp_towns WHERE name IS NOT NULL;")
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
        DROP TABLE IF EXISTS imp_fc;
        CREATE UNLOGGED TABLE imp_fc AS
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
        FROM imp_fc fc WHERE t.id = fc.id;
        DROP TABLE IF EXISTS imp_fc;
    """, (country, country))
    cur.execute("""
        WITH nn AS (
            SELECT tr.id, tw.name,
                   round((st_distance(st_centroid(st_envelope(tr.geom))::geography, tw.geom::geography) / 1000.0)::numeric, 1)::real AS dkm
            FROM public.trails tr
            CROSS JOIN LATERAL (
                SELECT name, geom FROM imp_towns tw
                ORDER BY tw.geom <-> st_centroid(st_envelope(tr.geom)) LIMIT 1
            ) tw
            WHERE tr.country = %s AND (tr.nearest_town IS NULL OR tr.nearest_town = '')
        )
        UPDATE public.trails tr
        SET nearest_town = nn.name, nearest_town_km = nn.dkm
        FROM nn WHERE tr.id = nn.id AND nn.dkm <= %s;
    """, (country, town_max_km))
    for t in ("imp_urban", "imp_ways", "imp_pk_sub", "imp_keep", "imp_cl", "imp_cand", "imp_pts", "imp_dup", "imp_dedup", "imp_towns"):
        cur.execute(f"DROP TABLE IF EXISTS {t};")
    conn.commit()
    print(f"[Links] {country}: computed feature counts & nearest_town, cleaned temp tables", flush=True)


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
    ap.add_argument("--countries", default="kyrgyzstan,tajikistan,pakistan,taiwan")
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
