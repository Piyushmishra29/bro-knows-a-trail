#!/usr/bin/env python3
"""
Wave 6 Global Iconic Hiking Countries OSM + AWS Terrarium DEM importer (36 countries: 66 -> 102).
  Batch A (24 small/medium countries): Faroe Islands, Bahamas, Fiji, French Polynesia, PNG,
    Dominican Republic, Canary Islands, Madagascar, Jordan, Armenia, Azerbaijan, Uzbekistan,
    Montenegro, Albania, North Macedonia, Bosnia-Herzegovina, Serbia, Bulgaria, Wales, Ireland,
    Slovakia, South Korea, Indonesia, Turkey.
  Batch B (12 giant countries): Finland, Sweden, Norway, Czech Republic, Spain, China,
    England, Japan, Poland, Italy, Germany, France.

Uses:
  - parallel_dl.download_parallel (12-stream HTTP Range downloader)
  - 0.25 x 0.25 deg grid-partitioned st_clusterdbscan
  - pre-merge count(*) <= max_cluster_ways & length BETWEEN 0.30 and 70 km guard
  - st_multi(st_linemerge(st_collect(c.geom))) (zero GEOS noding stalls)
  - tiny indexed w6_rel dedup table scoped ONLY to [country] + dedup_against
  - skip_unnamed_footway fast pre-filter on Batch B giant extracts (preserves 100% of
    relations, named routes/paths/footways/tracks, and sac_scale/trail_visibility trails)
  - min_lon / exclude_bbox filters for shared extracts (Dominican Republic, Indonesia)
  - automatic cleanup of db/data/<slug>/*.osm.pbf after each country commits (--keep-pbf to retain)
  - w6_* unlogged temp tables only, cleaned after every extract (including on error)
"""
import argparse
import csv
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import psycopg2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from parallel_dl import download_parallel  # noqa: E402

DATA_DIR = os.path.join(HERE, "data")
CACHE = os.path.join(DATA_DIR, "dem")
os.makedirs(CACHE, exist_ok=True)
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

Z = 11
N = 2 ** Z

BATCH_A = [
    "faroe-islands", "bahamas", "fiji", "french-polynesia", "papua-new-guinea",
    "dominican-republic", "canary-islands", "madagascar", "jordan", "armenia",
    "azerbaijan", "uzbekistan", "montenegro", "albania", "north-macedonia",
    "bosnia-herzegovina", "serbia", "bulgaria", "wales", "ireland",
    "slovakia", "south-korea", "indonesia", "turkey",
]
BATCH_B = [
    "finland", "sweden", "norway", "czech-republic", "spain", "china",
    "england", "japan", "poland", "italy", "germany", "france",
]

EXTRACTS = {
    # --- Batch A: 24 small/medium countries ---
    "faroe-islands": {
        "country": "Faroe Islands",
        "url": "https://download.geofabrik.de/europe/faroe-islands/faroe-islands-latest.osm.pbf",
        "photo_code": "r-fo",
        "dedup_against": [],
        "town_max_km": 40,
    },
    "bahamas": {
        "country": "Bahamas",
        "url": "https://download.geofabrik.de/central-america/bahamas/bahamas-latest.osm.pbf",
        "photo_code": "r-bs",
        "dedup_against": [],
        "town_max_km": 50,
    },
    "fiji": {
        "country": "Fiji",
        "url": "https://download.geofabrik.de/australia-oceania/fiji/fiji-latest.osm.pbf",
        "photo_code": "r-fj",
        "dedup_against": [],
        "town_max_km": 50,
    },
    "french-polynesia": {
        "country": "French Polynesia",
        "url": "https://download.geofabrik.de/australia-oceania/polynesie-francaise/polynesie-francaise-latest.osm.pbf",
        "photo_code": "r-pf",
        "dedup_against": [],
        "town_max_km": 60,
    },
    "papua-new-guinea": {
        "country": "Papua New Guinea",
        "url": "https://download.geofabrik.de/australia-oceania/papua-new-guinea/papua-new-guinea-latest.osm.pbf",
        "photo_code": "r-pg",
        "dedup_against": [],
        "town_max_km": 80,
    },
    "dominican-republic": {
        "country": "Dominican Republic",
        "url": "https://download.geofabrik.de/central-america/haiti-and-domrep/haiti-and-domrep-latest.osm.pbf",
        "photo_code": "r-do",
        "dedup_against": [],
        "min_lon": -71.75,
        "town_max_km": 40,
    },
    "canary-islands": {
        "country": "Canary Islands",
        "url": "https://download.geofabrik.de/africa/canary-islands/canary-islands-latest.osm.pbf",
        "photo_code": "r-ic",
        "dedup_against": [],
        "town_max_km": 35,
    },
    "madagascar": {
        "country": "Madagascar",
        "url": "https://download.geofabrik.de/africa/madagascar/madagascar-latest.osm.pbf",
        "photo_code": "r-mdg",  # NEVER r-mg (Mongolia)
        "dedup_against": [],
        "town_max_km": 80,
    },
    "jordan": {
        "country": "Jordan",
        "url": "https://download.geofabrik.de/asia/jordan/jordan-latest.osm.pbf",
        "photo_code": "r-jo",
        "dedup_against": [],
        "town_max_km": 50,
    },
    "armenia": {
        "country": "Armenia",
        "url": "https://download.geofabrik.de/asia/armenia/armenia-latest.osm.pbf",
        "photo_code": "r-am",
        "dedup_against": ["Georgia"],
        "town_max_km": 40,
    },
    "azerbaijan": {
        "country": "Azerbaijan",
        "url": "https://download.geofabrik.de/asia/azerbaijan/azerbaijan-latest.osm.pbf",
        "photo_code": "r-az",
        "dedup_against": ["Georgia", "Armenia"],
        "town_max_km": 45,
    },
    "uzbekistan": {
        "country": "Uzbekistan",
        "url": "https://download.geofabrik.de/asia/uzbekistan/uzbekistan-latest.osm.pbf",
        "photo_code": "r-uz",
        "dedup_against": ["Kazakhstan", "Kyrgyzstan", "Tajikistan"],
        "town_max_km": 60,
    },
    "montenegro": {
        "country": "Montenegro",
        "url": "https://download.geofabrik.de/europe/montenegro/montenegro-latest.osm.pbf",
        "photo_code": "r-me",
        "dedup_against": ["Croatia"],
        "town_max_km": 35,
    },
    "albania": {
        "country": "Albania",
        "url": "https://download.geofabrik.de/europe/albania/albania-latest.osm.pbf",
        "photo_code": "r-al",
        "dedup_against": ["Montenegro", "Greece"],
        "town_max_km": 40,
    },
    "north-macedonia": {
        "country": "North Macedonia",
        "url": "https://download.geofabrik.de/europe/macedonia/macedonia-latest.osm.pbf",
        "photo_code": "r-mk",
        "dedup_against": ["Albania", "Greece"],
        "town_max_km": 40,
    },
    "bosnia-herzegovina": {
        "country": "Bosnia-Herzegovina",
        "url": "https://download.geofabrik.de/europe/bosnia-herzegovina/bosnia-herzegovina-latest.osm.pbf",
        "photo_code": "r-ba",
        "dedup_against": ["Croatia", "Montenegro"],
        "town_max_km": 40,
    },
    "serbia": {
        "country": "Serbia",
        "url": "https://download.geofabrik.de/europe/serbia/serbia-latest.osm.pbf",
        "photo_code": "r-rs",
        "dedup_against": ["Croatia", "Bosnia-Herzegovina", "Montenegro", "Romania", "North Macedonia"],
        "town_max_km": 40,
    },
    "bulgaria": {
        "country": "Bulgaria",
        "url": "https://download.geofabrik.de/europe/bulgaria/bulgaria-latest.osm.pbf",
        "photo_code": "r-bg",
        "dedup_against": ["Romania", "Greece", "Serbia", "North Macedonia"],
        "town_max_km": 40,
    },
    "wales": {
        "country": "Wales",
        "url": "https://download.geofabrik.de/europe/united-kingdom/wales/wales-latest.osm.pbf",
        "photo_code": "r-wls",
        "dedup_against": [],
        "town_max_km": 35,
    },
    "ireland": {
        "country": "Ireland",
        "url": "https://download.geofabrik.de/europe/ireland-and-northern-ireland/ireland-and-northern-ireland-latest.osm.pbf",
        "photo_code": "r-ie",
        "dedup_against": [],
        "town_max_km": 40,
    },
    "slovakia": {
        "country": "Slovakia",
        "url": "https://download.geofabrik.de/europe/slovakia/slovakia-latest.osm.pbf",
        "photo_code": "r-svk",  # NEVER r-sk (Sikkim)
        "dedup_against": ["Austria"],
        "town_max_km": 35,
        "max_cluster_ways": 250,
    },
    "south-korea": {
        "country": "South Korea",
        "url": "https://download.geofabrik.de/asia/south-korea/south-korea-latest.osm.pbf",
        "photo_code": "r-kr",
        "dedup_against": [],
        "town_max_km": 40,
        "max_cluster_ways": 250,
    },
    "indonesia": {
        "country": "Indonesia",
        "url": "https://download.geofabrik.de/asia/indonesia/indonesia-latest.osm.pbf",
        "photo_code": "r-id",
        "dedup_against": ["Malaysia", "Papua New Guinea"],
        "exclude_bbox": (125.0, -9.5, 127.4, -8.1),  # exclude East Timor
        "town_max_km": 60,
        "max_cluster_ways": 250,
    },
    "turkey": {
        "country": "Turkey",
        "url": "https://download.geofabrik.de/europe/turkey/turkey-latest.osm.pbf",
        "photo_code": "r-tur",  # NEVER r-tr (Tripura)
        "dedup_against": ["Greece", "Bulgaria", "Georgia", "Armenia", "Azerbaijan"],
        "town_max_km": 50,
        "max_cluster_ways": 250,
    },
    # --- Batch B: 12 giant countries ---
    "finland": {
        "country": "Finland",
        "url": "https://download.geofabrik.de/europe/finland/finland-latest.osm.pbf",
        "photo_code": "r-fi",
        "dedup_against": [],
        "town_max_km": 60,
        "strict_tracks": True,
        "skip_unnamed_footway": True,
        "max_cluster_ways": 220,
        "max_rel_km": 2500,
    },
    "sweden": {
        "country": "Sweden",
        "url": "https://download.geofabrik.de/europe/sweden/sweden-latest.osm.pbf",
        "photo_code": "r-se",
        "dedup_against": ["Finland"],
        "town_max_km": 60,
        "strict_tracks": True,
        "skip_unnamed_footway": True,
        "max_cluster_ways": 220,
        "max_rel_km": 2500,
    },
    "norway": {
        "country": "Norway",
        "url": "https://download.geofabrik.de/europe/norway/norway-latest.osm.pbf",
        "photo_code": "r-no",
        "dedup_against": ["Sweden", "Finland"],
        "town_max_km": 60,
        "strict_tracks": True,
        "skip_unnamed_footway": True,
        "max_cluster_ways": 220,
        "max_rel_km": 2500,
    },
    "czech-republic": {
        "country": "Czech Republic",
        "url": "https://download.geofabrik.de/europe/czech-republic/czech-republic-latest.osm.pbf",
        "photo_code": "r-cz",
        "dedup_against": ["Austria", "Slovakia"],
        "town_max_km": 35,
        "strict_tracks": True,
        "skip_unnamed_footway": True,
        "max_cluster_ways": 220,
        "max_rel_km": 2500,
    },
    "spain": {
        "country": "Spain",
        "url": "https://download.geofabrik.de/europe/spain/spain-latest.osm.pbf",
        "photo_code": "r-es",
        "dedup_against": ["Portugal"],
        "town_max_km": 45,
        "strict_tracks": True,
        "skip_unnamed_footway": True,
        "max_cluster_ways": 220,
        "max_rel_km": 2500,
    },
    "china": {
        "country": "China",
        "url": "https://download.geofabrik.de/asia/china/china-latest.osm.pbf",
        "photo_code": "r-cn",
        "dedup_against": ["India", "Nepal", "Bhutan", "Pakistan", "Tajikistan", "Kyrgyzstan", "Kazakhstan", "Mongolia", "Vietnam", "Laos"],
        "town_max_km": 80,
        "strict_tracks": True,
        "skip_unnamed_footway": True,
        "max_cluster_ways": 220,
        "max_rel_km": 2500,
    },
    "england": {
        "country": "England",
        "url": "https://download.geofabrik.de/europe/united-kingdom/england/england-latest.osm.pbf",
        "photo_code": "r-eng",
        "dedup_against": ["Scotland", "Wales"],
        "town_max_km": 35,
        "strict_tracks": True,
        "skip_unnamed_footway": True,
        "max_cluster_ways": 220,
        "max_rel_km": 2500,
    },
    "japan": {
        "country": "Japan",
        "url": "https://download.geofabrik.de/asia/japan/japan-latest.osm.pbf",
        "photo_code": "r-jp",
        "dedup_against": [],
        "town_max_km": 40,
        "strict_tracks": True,
        "skip_unnamed_footway": True,
        "max_cluster_ways": 220,
        "max_rel_km": 2500,
    },
    "poland": {
        "country": "Poland",
        "url": "https://download.geofabrik.de/europe/poland/poland-latest.osm.pbf",
        "photo_code": "r-pl",
        "dedup_against": ["Slovakia", "Czech Republic"],
        "town_max_km": 40,
        "strict_tracks": True,
        "skip_unnamed_footway": True,
        "max_cluster_ways": 220,
        "max_rel_km": 2500,
    },
    "italy": {
        "country": "Italy",
        "url": "https://download.geofabrik.de/europe/italy/italy-latest.osm.pbf",
        "photo_code": "r-it",
        "dedup_against": ["Switzerland", "Austria", "Slovenia"],
        "town_max_km": 40,
        "strict_tracks": True,
        "skip_unnamed_footway": True,
        "max_cluster_ways": 220,
        "max_rel_km": 2500,
    },
    "germany": {
        "country": "Germany",
        "url": "https://download.geofabrik.de/europe/germany/germany-latest.osm.pbf",
        "photo_code": "r-de",
        "dedup_against": ["Switzerland", "Austria", "Czech Republic", "Poland"],
        "town_max_km": 35,
        "strict_tracks": True,
        "skip_unnamed_footway": True,
        "max_cluster_ways": 220,
        "max_rel_km": 2500,
    },
    "france": {
        "country": "France",
        "url": "https://download.geofabrik.de/europe/france/france-latest.osm.pbf",
        "photo_code": "r-fr",
        "dedup_against": ["Switzerland", "Italy", "Spain", "Germany"],
        "town_max_km": 40,
        "strict_tracks": True,
        "skip_unnamed_footway": True,
        "max_cluster_ways": 220,
        "max_rel_km": 2500,
    },
}

W6_TEMP_TABLES = (
    "w6_urban", "w6_ways", "w6_pk_sub", "w6_keep", "w6_cl",
    "w6_cand", "w6_rel", "w6_pts", "w6_dup", "w6_dedup",
    "w6_towns", "w6_rel_tmp", "w6_nb_rel", "w6_fc",
)

LATIN_OK_RE = re.compile(r"^[\x20-\x7e\u00c0-\u024f\u1e00-\u1eff]+$")
NAME_KEYS = (
    "name:en", "int_name", "alt_name:en",
    "name:ja-Latn", "name:ja_rm", "name:ko-Latn", "name:ko_rm",
    "name:zh-Latn", "name:zh_pinyin", "name:hy-Latn", "name:ar-Latn",
    "name:sr-Latn", "name:mk-Latn", "name:bg-Latn",
    "name:de", "name:fr", "name:it", "name:es", "name:tr",
    "name:no", "name:sv", "name:fi", "name:pl", "name:cs", "name:sk",
    "name:bs", "name:sq", "name:cy", "name:ga", "name:fo", "name:id", "name:mg",
    "name",
)
BAD_SURFACE = {
    "asphalt", "paved", "concrete", "cobblestone", "paving_stones", "interlock", "sett", "metal", "tartan"
}
BAD_NAME_RE = re.compile(
    r"\b(sidewalk|platform|metro|station|railway|rail|airport|mall|market|bazaar|overpass|underpass|"
    r"footbridge|subway|flyover|colony|residential|bypass|school|college|hospital|apartment|"
    r"industrial|factory|highway|street|junction|bank|police|parking|driveway|bicycle|biking|"
    r"cycle|cycling|cycleway|mtb|calle|avenida|rua|estrada|rodovia|ciclovia|ciclorruta|"
    r"radweg|fahrrad|strasse|stra[ßs]e|autobahn|motorway|boulevard|blvd|avenue|piste\s+cyclable|"
    r"vereda\s+urbana|pasaje|puente\s+peatonal|autopista|via\s+urbana|corso|viale|ulica|ul\.)\b",
    re.I,
)
TRAIL_RE = re.compile(
    r"\b(trail|track|trek|hike|hiking|path|wanderweg|weg|steig|berg|spitze|h[uü]tte|pass|joch|"
    r"sentier|col|pic|lac|refuge|sentiero|passo|cima|rifugio|sendero|ruta|cerro|pico|"
    r"trilha|percurso|trilhos|pot|planina|vrh|ko[cč]a|munro|glen|loch|ben|bothy|"
    r"szlak|stezka|staza|stien|sti|led|reitti|polku|tursti|fjell|tind|vatn|fells|"
    r"traseu|v[aâ]rf|cabana|canyon|mesa|summit|ridge|glacier|alpine|yolu|dagi|da[gğ]|"
    r"peak|valley|gorge|waterfall|falls|cave|lake|camino|traves[ií]a|mirador|refugio|"
    r"fjall|foss|j[oö]kull|st[ií]gur|via\s+ferrata|gr\s*\d+|pr\s*\d+|cai\s*\d+|e\d+|kungsleden|kumano)\b",
    re.I,
)

# Simple fallback transliteration for Cyrillic when no Latin name tag exists.
CY_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    "ђ": "dj", "ј": "j", "љ": "lj", "њ": "nj", "ћ": "c", "џ": "dz", "ѓ": "gj", "ќ": "kj", "ѕ": "dz",
}
CYR_RE = re.compile(r"[\u0400-\u04ff]")


def transliterate(s):
    out = []
    for ch in s:
        lo = ch.lower()
        if lo in CY_MAP:
            t = CY_MAP[lo]
            out.append(t.capitalize() if ch != lo else t)
        else:
            out.append(ch)
    return "".join(out)


def clean_name(props, cap=140):
    fallback = ""
    for key in NAME_KEYS:
        val = (props.get(key) or "").strip()
        if not val:
            continue
        val = val.replace("№", "#").replace("–", "-").replace("—", "-").replace("’", "'").replace("‘", "'")
        val = val.replace("\t", " ").replace("\n", " ").replace("\r", " ")
        if LATIN_OK_RE.match(val):
            val = re.sub(r"\s+", " ", val).strip()
            if val:
                return val[:cap]
        elif not fallback and CYR_RE.search(val):
            fallback = val
    if fallback:
        tr = re.sub(r"\s+", " ", transliterate(fallback)).strip()
        if tr and LATIN_OK_RE.match(tr):
            return tr[:cap]
    return ""


def pt_allowed(lon, lat, cfg):
    min_lon = cfg.get("min_lon")
    if min_lon is not None and lon < min_lon:
        return False
    ex = cfg.get("exclude_bbox")
    if ex and ex[0] <= lon <= ex[2] and ex[1] <= lat <= ex[3]:
        return False
    return True


def geom_allowed(coords, cfg):
    if not coords:
        return False
    if cfg.get("min_lon") is None and not cfg.get("exclude_bbox"):
        return True
    mid = coords[len(coords) // 2]
    return pt_allowed(mid[0], mid[1], cfg)


def opl_unescape(s):
    return re.sub(r"%([0-9a-fA-F]+)%", lambda m: chr(int(m.group(1), 16)), s)


def sql_countries(countries):
    return ", ".join("'" + c.replace("'", "''") + "'" for c in countries)


def drop_temp_tables(conn):
    cur = conn.cursor()
    for t in W6_TEMP_TABLES:
        cur.execute(f"DROP TABLE IF EXISTS {t};")
    conn.commit()


def ensure_pbf_and_extracts(slug, cfg):
    cdir = os.path.join(DATA_DIR, slug)
    os.makedirs(cdir, exist_ok=True)
    main_pbf = os.path.join(cdir, f"{slug}-latest.osm.pbf")
    download_parallel(cfg["url"], main_pbf, streams=12, min_ok_bytes=500_000)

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
    t0 = time.time()
    for fname, filters in extracts:
        out_p = os.path.join(cdir, fname)
        if os.path.exists(out_p) and os.path.getsize(out_p) > 0:
            continue
        ts = time.time()
        subprocess.run(["osmium", "tags-filter", "--overwrite", "-o", out_p, main_pbf] + filters, check=True)
        print(f"  [osmium] {fname}: {os.path.getsize(out_p)/1048576:.1f} MB in {time.time()-ts:.1f}s", flush=True)
    print(f"[Extract] {slug} ({cfg['country']}): 6 osmium extracts ready ({time.time()-t0:.1f}s)", flush=True)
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
        if n > 2000:
            n = 2000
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


def load_parks(conn, slug, cdir, cfg):
    country = cfg["country"]
    cur = conn.cursor()
    cur.execute("DELETE FROM public.parks WHERE country = %s;", (country,))
    seen = set()

    pbf = os.path.join(cdir, f"{slug}-parks.osm.pbf")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "--geometry-types=polygon", pbf], stdout=subprocess.PIPE, text=True)
    rows = []
    inserted_total = 0

    def flush_parks():
        nonlocal inserted_total
        if not rows:
            return
        cur.executemany("""
            INSERT INTO public.parks (name, kind, prio, country, collection, protect_class, operator, website, description, geom, area_km2)
            SELECT %s, %s, %s, %s, %s, %s, %s, %s, %s, st_multi(g), 0
            FROM (
                SELECT st_collectionextract(st_makevalid(st_setsrid(st_geomfromgeojson(%s), 4326)), 3) AS g
            ) s
            WHERE s.g IS NOT NULL AND NOT st_isempty(s.g) AND st_dimension(s.g) = 2
        """, rows)
        inserted_total += len(rows)
        rows.clear()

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
        # Quick bbox check for shared extracts
        if cfg.get("min_lon") is not None or cfg.get("exclude_bbox"):
            try:
                ring = g["coordinates"][0] if g["type"] == "Polygon" else g["coordinates"][0][0]
                if not pt_allowed(ring[0][0], ring[0][1], cfg):
                    continue
            except Exception:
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
        if (
            bnd == "national_park" or "national park" in nl or "nationalpark" in nl
            or "parque nacional" in nl or "parc national" in nl or "parco nazionale" in nl
            or "nacionalni park" in nl or "parcul na" in nl or "park narodowy" in nl
            or "národný park" in nl or "národní park" in nl or "milli park" in nl
            or "taman nasional" in nl or "nasjonalpark" in nl or "kansallispuisto" in nl
        ):
            kind, prio = "national_park", 1
        elif pc in ("1", "1a", "1b") or "strict nature" in nl or "wilderness" in nl or "reserva biol" in nl:
            kind, prio = "protected_area", 1
        elif "wildlife" in nl or "sanctuary" in nl or "santuario" in nl or "refugio de vida" in nl:
            kind, prio = "wildlife_sanctuary", 2
        elif (
            ls == "nature_reserve" or "naturpark" in nl or "naturschutzgebiet" in nl
            or "parque natural" in nl or "parco naturale" in nl or "parc naturel" in nl
            or "state park" in nl or "provincial park" in nl or "regional park" in nl
            or "conservation" in nl or "nature reserve" in nl
        ):
            kind, prio = "conservation_area", 2
        elif lu == "forest" or "forest" in nl or "wald" in nl or "forêt" in nl or "bosque" in nl or "hutan" in nl:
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
        if len(rows) >= 250:
            flush_parks()
    proc.wait()
    flush_parks()

    cur.execute("""
        DELETE FROM public.parks WHERE country = %s AND (geom IS NULL OR st_isempty(geom));
        UPDATE public.parks SET geom = st_multi(geom) WHERE country = %s AND geometrytype(geom) = 'POLYGON';
        UPDATE public.parks SET area_km2 = round((st_area(geom::geography) / 1e6)::numeric, 1)
        WHERE country = %s AND (area_km2 IS NULL OR area_km2 = 0);
        DELETE FROM public.parks WHERE country = %s AND coalesce(area_km2, 0) < 1.0;
    """, (country, country, country, country))

    other_dedup = [c for c in cfg["dedup_against"] if c != country]
    if other_dedup:
        in_list = sql_countries(other_dedup)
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
            print(f"[Parks] {slug}: removed {cur.rowcount} border-overlapping parks", flush=True)
    conn.commit()
    cur.execute("SELECT count(*), round(coalesce(sum(area_km2),0)::numeric) FROM public.parks WHERE country = %s;", (country,))
    cnt, km2 = cur.fetchone()
    print(f"[Parks] {slug} -> {country}: total={cnt} protected areas ({km2} km2), staged={inserted_total}", flush=True)


def load_places_and_towns(conn, slug, cdir, cfg):
    country = cfg["country"]
    cur = conn.cursor()
    cur.execute("DELETE FROM public.places WHERE country = %s;", (country,))
    cur.execute("DROP TABLE IF EXISTS w6_towns; CREATE UNLOGGED TABLE w6_towns (name text, kind text, geom geometry(Point,4326));")

    pbf = os.path.join(cdir, f"{slug}-places.osm.pbf")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", pbf], stdout=subprocess.PIPE, text=True)
    p_rows, t_rows = [], []
    pseen, tseen = set(), set()
    p_inserted, t_inserted = 0, 0

    def flush_places():
        nonlocal p_inserted
        if not p_rows:
            return
        cur.executemany("""
            INSERT INTO public.places (name, description, kind, country, collection, region, ele_m, geom)
            VALUES (%s, %s, %s, %s, %s, %s, %s, st_geomfromewkt(%s))
        """, p_rows)
        p_inserted += len(p_rows)
        p_rows.clear()

    def flush_towns():
        nonlocal t_inserted
        if not t_rows:
            return
        cur.executemany("INSERT INTO w6_towns VALUES (%s, %s, st_geomfromewkt(%s))", t_rows)
        t_inserted += len(t_rows)
        t_rows.clear()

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
        lon, lat = g["coordinates"][:2]
        if not pt_allowed(lon, lat, cfg):
            continue
        p = f.get("properties", {})
        nm = clean_name(p, 120)
        if not nm:
            continue
        place_tag = (p.get("place") or "").lower()
        if place_tag in ("city", "town", "village", "hamlet"):
            tk = (nm.lower(), round(lat, 2), round(lon, 2))
            if tk not in tseen:
                tseen.add(tk)
                t_rows.append((nm, place_tag, f"SRID=4326;POINT({lon:.6f} {lat:.6f})"))
                if len(t_rows) >= 2000:
                    flush_towns()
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
        if len(p_rows) >= 2000:
            flush_places()
    proc.wait()
    flush_places()
    flush_towns()

    other_dedup = [c for c in cfg["dedup_against"] if c != country]
    if other_dedup:
        in_list = sql_countries(other_dedup)
        cur.execute(f"""
            DELETE FROM public.places p
            WHERE p.country = %s AND p.collection = %s
              AND EXISTS (
                  SELECT 1 FROM public.places o
                  WHERE o.country IN ({in_list}) AND o.collection IN ({in_list})
                    AND st_dwithin(o.geom, p.geom, 0.002)
              );
        """, (country, country))
        if cur.rowcount:
            print(f"[Places] {slug}: removed {cur.rowcount} border-overlapping places", flush=True)

    cur.execute("CREATE INDEX ON w6_towns USING gist (geom);")
    conn.commit()
    cur.execute("SELECT count(*) FROM public.places WHERE country = %s;", (country,))
    print(f"[Places] {slug} -> {country}: total={cur.fetchone()[0]} places (added={p_inserted}) · {t_inserted} settlements", flush=True)


def load_features(conn, slug, cdir, cfg):
    country = cfg["country"]
    cur = conn.cursor()
    cur.execute("DELETE FROM public.features WHERE country = %s;", (country,))
    cur.execute("LOCK TABLE public.features IN SHARE ROW EXCLUSIVE MODE;")
    cur.execute("SELECT coalesce(max(id), 0) + 1 FROM public.features;")
    next_id = cur.fetchone()[0]

    pbf = os.path.join(cdir, f"{slug}-features.osm.pbf")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", pbf], stdout=subprocess.PIPE, text=True)
    rows = []
    added = 0

    def flush_features():
        nonlocal added
        if not rows:
            return
        cur.executemany("""
            INSERT INTO public.features (id, country, kind, name, ele_m, note, geom)
            VALUES (%s, %s, %s, %s, %s, %s, st_geomfromewkt(%s))
        """, rows)
        added += len(rows)
        rows.clear()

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
        lon, lat = g["coordinates"][:2]
        if not pt_allowed(lon, lat, cfg):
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
        nm = clean_name(p, 100) or None
        ele_raw = str(p.get("ele") or "").replace(",", "").strip()
        ele_m = int(float(ele_raw)) if re.match(r"^-?\d+(?:\.\d+)?$", ele_raw) else None
        rows.append((next_id, country, kind, nm, ele_m, None, f"SRID=4326;POINT({lon:.6f} {lat:.6f})"))
        next_id += 1
        if len(rows) >= 2000:
            flush_features()
    proc.wait()
    flush_features()

    other_dedup = [c for c in cfg["dedup_against"] if c != country]
    if other_dedup:
        in_list = sql_countries(other_dedup)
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
            print(f"[Features] {slug}: removed {cur.rowcount} border-overlapping features", flush=True)

    conn.commit()
    cur.execute("SELECT count(*) FROM public.features WHERE country = %s;", (country,))
    print(f"[Features] {slug} -> {country}: total={cur.fetchone()[0]} (added={added})", flush=True)


def load_relations(conn, slug, cdir, cfg):
    country = cfg["country"]
    max_rel_km = cfg.get("max_rel_km", 1200)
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

    parsed, needed = [], set()
    rproc = subprocess.Popen(["osmium", "cat", "-t", "relation", "-f", "opl", pbf], stdout=subprocess.PIPE, text=True)
    for line in rproc.stdout:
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
        lines = [wg[w] for w in wids if w in wg and geom_allowed(wg[w], cfg)]
        if not lines:
            continue
        km_v = sum(sum(km_dist(a, b) for a, b in zip(l, l[1:])) for l in lines)
        if km_v < 0.35 or km_v > max_rel_km:
            continue
        for l in lines:
            for c in l[::max(1, len(l) // 10)]:
                x, y = txy(c[0], c[1])
                needed.add((int(x), int(y)))
        parsed.append((nm, rt, km_v, lines))
    rproc.wait()
    wg.clear()

    missing = [t for t in needed if not os.path.exists(os.path.join(CACHE, f"{t[0]}_{t[1]}.png"))]
    print(f"[Relations] {slug} -> {country}: {len(parsed)} routes (max {max_rel_km} km) · DEM needed={len(needed)} missing={len(missing)}", flush=True)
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
    parsed.clear()

    inserted = 0
    if ins:
        if cfg["dedup_against"]:
            in_list = sql_countries(cfg["dedup_against"])
            cur.execute("DROP TABLE IF EXISTS w6_rel_tmp, w6_nb_rel;")
            cur.execute(f"CREATE UNLOGGED TABLE w6_nb_rel AS SELECT geom FROM public.trails WHERE country IN ({in_list}) AND collection IN ({in_list}); CREATE INDEX ON w6_nb_rel USING gist (geom);")
            cur.execute("""
                CREATE UNLOGGED TABLE w6_rel_tmp (
                    name text, descr text, kind text, cls text, km real,
                    country text, collection text, region text, geom geometry(MultiLineString,4326),
                    gain_m int, descent_m int, min_ele int, max_ele int, profile jsonb,
                    difficulty text, est_hours real, route_type text
                );
            """)
            for i in range(0, len(ins), 500):
                cur.executemany("""
                    INSERT INTO w6_rel_tmp VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
                """, ins[i:i + 500])
            cur.execute("""
                INSERT INTO public.trails (
                    name, description, kind, class, length_km, country, collection, region, geom,
                    gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type
                )
                SELECT r.name, r.descr, r.kind, r.cls, r.km, r.country, r.collection, r.region, r.geom,
                       r.gain_m, r.descent_m, r.min_ele, r.max_ele, r.profile, r.difficulty, r.est_hours, r.route_type
                FROM w6_rel_tmp r
                WHERE NOT EXISTS (
                    SELECT 1 FROM (
                        SELECT st_lineinterpolatepoint(st_geometryn(r.geom, 1), least(1.0, greatest(0.0, n / 8.0))) AS pt
                        FROM generate_series(0, 8) n
                    ) pts
                    WHERE EXISTS (SELECT 1 FROM w6_nb_rel n WHERE st_dwithin(n.geom, pts.pt, 0.00038))
                    HAVING count(*) >= 5
                );
            """)
            inserted = cur.rowcount
            cur.execute("DROP TABLE IF EXISTS w6_rel_tmp, w6_nb_rel;")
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
    print(f"[Relations] {slug} -> {country}: inserted {inserted} famous/official route relations", flush=True)


def load_paths_and_tracks(conn, slug, cdir, cfg):
    country = cfg["country"]
    max_cl = cfg.get("max_cluster_ways", 300)
    strict_tracks = bool(cfg.get("strict_tracks"))
    skip_unnamed_fw = bool(cfg.get("skip_unnamed_footway"))
    dedup_in = sql_countries([country] + list(cfg["dedup_against"]))

    cur = conn.cursor()
    cur.execute("SET work_mem = '1GB';")
    for t in ("w6_urban", "w6_ways", "w6_pk_sub", "w6_keep", "w6_cl", "w6_cand", "w6_rel", "w6_pts", "w6_dup", "w6_dedup"):
        cur.execute(f"DROP TABLE IF EXISTS {t};")
    conn.commit()

    # 1. Urban polygons
    t0 = time.time()
    cur.execute("CREATE UNLOGGED TABLE w6_urban (geom geometry(Geometry,4326));")
    upbf = os.path.join(cdir, f"{slug}-urban.osm.pbf")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "--geometry-types=polygon", upbf], stdout=subprocess.PIPE, text=True)
    ubatch, ucnt = [], 0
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
            ucnt += 1
            if len(ubatch) >= 2000:
                cur.executemany("INSERT INTO w6_urban VALUES (st_collectionextract(st_makevalid(st_setsrid(st_geomfromgeojson(%s),4326)), 3))", ubatch)
                ubatch.clear()
    proc.wait()
    if ubatch:
        cur.executemany("INSERT INTO w6_urban VALUES (st_collectionextract(st_makevalid(st_setsrid(st_geomfromgeojson(%s),4326)), 3))", ubatch)
    cur.execute("DELETE FROM w6_urban WHERE geom IS NULL OR st_isempty(geom);")
    cur.execute("CREATE INDEX ON w6_urban USING gist (geom);")
    conn.commit()
    print(f"[Stage w6_urban] {slug}: {ucnt} polygons ({time.time()-t0:.1f}s)", flush=True)

    # 2. Unpaved paths, trails, steps, bridleways, via ferrata, and mountain/park tracks
    t0 = time.time()
    cur.execute("""
        CREATE UNLOGGED TABLE w6_ways (
            oid bigint, highway text, name text, sac text, surface text,
            trail_named boolean, geom geometry(LineString, 4326)
        );
    """)
    ppbf = os.path.join(cdir, f"{slug}-paths.osm.pbf")
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "-a", "id", ppbf], stdout=subprocess.PIPE, text=True)
    batch, kept, skipped_fw = [], 0, 0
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
        if not geom_allowed(g["coordinates"], cfg):
            continue
        p = f.get("properties", {})
        hw = (p.get("highway") or "").lower()
        if hw not in ("path", "footway", "bridleway", "steps", "via_ferrata", "track"):
            continue
        surf = (p.get("surface") or "").lower()
        if surf in BAD_SURFACE and hw not in ("steps", "via_ferrata"):
            continue
        if hw == "footway" and (p.get("footway") or "").lower() in ("sidewalk", "crossing", "traffic_island", "access_aisle", "alley"):
            continue
        nm = clean_name(p)
        if nm and BAD_NAME_RE.search(nm):
            continue
        sac = (p.get("sac_scale") or "").lower()
        tvis = (p.get("trail_visibility") or "").lower()
        # Fast pre-filter for giant Batch B countries: drop unnamed urban/park footways/steps lacking trail tags
        if skip_unnamed_fw and hw in ("footway", "steps") and not nm and not sac and not tvis:
            skipped_fw += 1
            continue
        has_sig = bool((nm and TRAIL_RE.search(nm)) or sac or tvis in ("good", "intermediate", "bad", "horrible", "no"))
        if hw == "track" and (p.get("tracktype") or "").lower() == "grade1" and not has_sig:
            continue
        if skip_unnamed_fw and hw == "track" and not nm and not sac and not tvis:
            skipped_fw += 1
            continue
        acc = (p.get("access") or "").lower()
        foot = (p.get("foot") or "").lower()
        if acc in ("private", "no") and foot not in ("yes", "permissive", "designated", "permit"):
            continue
        if foot == "no" or (p.get("bicycle") or "").lower() == "designated" or p.get("indoor") or p.get("tunnel"):
            continue
        oid = abs(int(p.get("@id", 0) or 0))
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in g["coordinates"]) + ")"
        batch.append((oid, hw, nm, sac, surf, "t" if has_sig else "f", wkt))
        kept += 1
        if len(batch) >= 20000:
            copy_rows(cur, "w6_ways", batch)
            batch.clear()
    proc.wait()
    if batch:
        copy_rows(cur, "w6_ways", batch)
    cur.execute("CREATE INDEX ON w6_ways USING gist (geom);")
    conn.commit()
    print(f"[Stage w6_ways] {slug}: {kept} ways (skipped_unnamed_fw_trk={skipped_fw}, {time.time()-t0:.1f}s)", flush=True)

    # 3. Spatial join with parks + urban mask
    t0 = time.time()
    cur.execute("""
        CREATE UNLOGGED TABLE w6_pk_sub AS
        SELECT name, st_subdivide(st_collectionextract(st_makevalid(st_simplify(geom, 0.0008)), 3), 256) AS geom
        FROM public.parks WHERE country = %s;
        DELETE FROM w6_pk_sub WHERE geom IS NULL OR st_isempty(geom);
        CREATE INDEX ON w6_pk_sub USING gist (geom);
    """, (country,))
    conn.commit()

    cur.execute("""
        CREATE UNLOGGED TABLE w6_keep AS
        SELECT w.*,
               (SELECT pk.name FROM w6_pk_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5)) LIMIT 1) AS pname
        FROM w6_ways w
        WHERE w.trail_named
           OR w.sac <> ''
           OR w.highway = 'via_ferrata'
           OR EXISTS (SELECT 1 FROM w6_pk_sub pk WHERE st_intersects(pk.geom, st_lineinterpolatepoint(w.geom, 0.5)))
           OR NOT EXISTS (SELECT 1 FROM w6_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)));
    """)
    conn.commit()
    cur.execute("SELECT count(*) FROM w6_keep;")
    print(f"[Stage w6_keep] {slug}: {cur.fetchone()[0]} ways ({time.time()-t0:.1f}s)", flush=True)

    # 4. 0.25x0.25 deg grid-partitioned DBSCAN
    t0 = time.time()
    cur.execute("""
        CREATE UNLOGGED TABLE w6_cl AS
        SELECT floor(st_x(st_startpoint(geom)) * 4)::int AS gx,
               floor(st_y(st_startpoint(geom)) * 4)::int AS gy,
               st_clusterdbscan(geom, 0.00025, 1) OVER (
                   PARTITION BY floor(st_x(st_startpoint(geom)) * 4)::int,
                                floor(st_y(st_startpoint(geom)) * 4)::int
               ) AS cid,
               *
        FROM w6_keep;
    """)
    conn.commit()
    print(f"[Stage w6_cl] {slug}: clustered ({time.time()-t0:.1f}s)", flush=True)

    # 5. Pre-merge filter + st_collect + st_linemerge
    t0 = time.time()
    cur.execute(f"""
        CREATE UNLOGGED TABLE w6_cand AS
        WITH filt AS (
            SELECT gx, gy, cid
            FROM w6_cl
            GROUP BY gx, gy, cid
            HAVING count(*) <= {int(max_cl)}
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
            FROM w6_cl c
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
    cur.execute("CREATE INDEX ON w6_cand USING gist (geom);")
    conn.commit()
    cur.execute("SELECT count(*) FROM w6_cand;")
    print(f"[Stage w6_cand] {slug}: {cur.fetchone()[0]} candidates (max_cl={max_cl}, {time.time()-t0:.1f}s)", flush=True)

    for t in ("w6_urban", "w6_ways", "w6_pk_sub", "w6_keep", "w6_cl"):
        cur.execute(f"DROP TABLE IF EXISTS {t};")
    conn.commit()

    # 6. Fast indexed dedup scoped ONLY to [country] + dedup_against
    t0 = time.time()
    cur.execute(f"""
        CREATE UNLOGGED TABLE w6_rel AS
        SELECT geom FROM public.trails WHERE country IN ({dedup_in}) AND collection IN ({dedup_in});
        CREATE INDEX ON w6_rel USING gist (geom);
    """)
    conn.commit()

    cur.execute("""
        CREATE UNLOGGED TABLE w6_pts AS
        SELECT c.qid, n, st_lineinterpolatepoint(st_geometryn(c.geom, 1), least(1.0, greatest(0.0, n / 8.0))) AS pt
        FROM w6_cand c, generate_series(0, 8) n;
        CREATE INDEX ON w6_pts USING gist (pt);

        CREATE UNLOGGED TABLE w6_dup AS
        SELECT p.qid FROM w6_pts p
        WHERE EXISTS (SELECT 1 FROM w6_rel r WHERE st_dwithin(r.geom, p.pt, 0.00038))
        GROUP BY p.qid HAVING count(*) >= 5;

        CREATE UNLOGGED TABLE w6_dedup AS
        SELECT c.*, st_asgeojson(c.geom)::text AS gj FROM w6_cand c WHERE c.qid NOT IN (SELECT qid FROM w6_dup);
        CREATE INDEX ON w6_dedup (qid);
    """)
    conn.commit()
    cur.execute("SELECT count(*) FROM w6_dedup;")
    dedup_cnt = cur.fetchone()[0]
    print(f"[Stage w6_dedup] {slug}: {dedup_cnt} candidates to evaluate with DEM ({time.time()-t0:.1f}s)", flush=True)

    for t in ("w6_cand", "w6_rel", "w6_pts", "w6_dup"):
        cur.execute(f"DROP TABLE IF EXISTS {t};")
    conn.commit()

    cur.execute("SELECT name, st_x(geom), st_y(geom) FROM public.places WHERE country=%s AND collection=%s AND name IS NOT NULL;", (country, country))
    pl_list = cur.fetchall()
    cur.execute("SELECT name, st_x(geom), st_y(geom) FROM w6_towns WHERE name IS NOT NULL;")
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

    # 7. Batched DEM evaluation + insert
    BATCH_SZ = 20000
    total_acc = 0
    total_km = 0.0
    total_drop = 0

    def process_batch(batch_rows, batch_idx):
        nonlocal total_acc, total_km, total_drop
        needed, parsed = set(), []
        for qid, kind, name, km_v, in_park, pname, exp_tr, top_hw, surf, gj in batch_rows:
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
        if missing:
            print(f"[DEM] {slug} batch {batch_idx}: fetching {len(missing)}/{len(needed)} tiles...", flush=True)
            with ThreadPoolExecutor(28) as ex:
                list(ex.map(fetch_tile, missing))

        accepted, dropped = [], 0
        for qid, kind, name, km_v, in_park, pname, exp_tr, top_hw, surf, parts in parsed:
            gain_i, desc_i, min_e, max_e, prof = compute_dem_profile(parts, km_v)
            if exp_tr or in_park:
                ok = True
            elif top_hw in ("path", "footway", "bridleway", "steps"):
                ok = (gain_i >= 15) or (km_v >= 0.7)
            elif strict_tracks:
                ok = (gain_i >= 50 and km_v >= 0.7) or (max_e >= 1800 and gain_i >= 30)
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

        wcur = conn.cursor()
        for i in range(0, len(accepted), 2000):
            wcur.executemany("""
                INSERT INTO public.trails (
                    name, description, kind, class, length_km, country, collection, region, geom,
                    gain_m, descent_m, min_ele, max_ele, profile, difficulty, est_hours, route_type,
                    park_name, surface
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s),%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s)
            """, accepted[i:i + 2000])
        conn.commit()
        b_km = sum(a[4] for a in accepted)
        total_acc += len(accepted)
        total_km += b_km
        total_drop += dropped
        print(f"  [DEM batch {batch_idx}] {slug}: +{len(accepted)} (+{round(b_km)} km), dropped_flat={dropped}", flush=True)

    cur.execute("SELECT min(qid), max(qid) FROM w6_dedup;")
    mn, mx = cur.fetchone()
    if mn is not None:
        bidx = 1
        cur_id = mn
        while cur_id <= mx:
            cur.execute("""
                SELECT qid, kind, name, km, in_park, pname, explicit_trail, top_hw, surf, gj
                FROM w6_dedup WHERE qid >= %s AND qid < %s ORDER BY qid;
            """, (cur_id, cur_id + BATCH_SZ))
            b_rows = cur.fetchall()
            if b_rows:
                process_batch(b_rows, bidx)
                bidx += 1
            cur_id += BATCH_SZ

    cur.execute("DROP TABLE IF EXISTS w6_dedup;")
    conn.commit()
    print(f"[Paths] ACCEPTED {slug} -> {country}: +{total_acc} trails (+{round(total_km)} km), dropped_flat={total_drop}", flush=True)


def enrich_local_links(conn, slug, cfg):
    country = cfg["country"]
    town_max_km = cfg["town_max_km"]
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")
    t0 = time.time()
    cur.execute("""
        DROP TABLE IF EXISTS w6_fc;
        CREATE UNLOGGED TABLE w6_fc AS
        SELECT t.id,
               count(f.id) FILTER (WHERE f.kind IN ('water','falls'))::int AS wc,
               count(f.id) FILTER (WHERE f.kind IN ('camp','shelter'))::int AS cc,
               count(f.id) FILTER (WHERE f.kind = 'view')::int AS vc
        FROM public.trails t
        LEFT JOIN public.features f
          ON f.country = %s AND st_dwithin(f.geom, t.geom, 0.003)
        WHERE t.country = %s AND t.collection = %s
        GROUP BY t.id;
        UPDATE public.trails t
        SET water_count = fc.wc, camp_count = fc.cc, viewpoint_count = fc.vc
        FROM w6_fc fc WHERE t.id = fc.id;
        DROP TABLE IF EXISTS w6_fc;
    """, (country, country, country))
    conn.commit()
    cur.execute("""
        WITH nn AS (
            SELECT tr.id, tw.name,
                   round((st_distance(st_centroid(st_envelope(tr.geom))::geography, tw.geom::geography) / 1000.0)::numeric, 1)::real AS dkm
            FROM public.trails tr
            CROSS JOIN LATERAL (
                SELECT name, geom FROM w6_towns tw
                ORDER BY tw.geom <-> st_centroid(st_envelope(tr.geom)) LIMIT 1
            ) tw
            WHERE tr.country = %s AND tr.collection = %s AND (tr.nearest_town IS NULL OR tr.nearest_town = '')
        )
        UPDATE public.trails tr
        SET nearest_town = nn.name, nearest_town_km = nn.dkm
        FROM nn WHERE tr.id = nn.id AND nn.dkm <= %s;
    """, (country, country, town_max_km))
    conn.commit()
    drop_temp_tables(conn)
    print(f"[Links] {slug} -> {country}: feature counts & nearest_town done ({time.time()-t0:.1f}s), all w6_* cleaned", flush=True)


def run_extract(conn, slug, skip_existing=False, keep_pbf=False):
    cfg = EXTRACTS[slug]
    country = cfg["country"]
    if skip_existing:
        cur = conn.cursor()
        cur.execute("SELECT count(*) FROM public.trails WHERE country = %s;", (country,))
        cnt = cur.fetchone()[0]
        if cnt > 0:
            print(f"[Skip] {slug} -> {country}: already has {cnt} trails in public.trails", flush=True)
            return
    t_start = time.time()
    print(f"\n================ {slug.upper()} -> {country.upper()} ================", flush=True)
    cdir = ensure_pbf_and_extracts(slug, cfg)
    try:
        drop_temp_tables(conn)
        cur = conn.cursor()
        cur.execute("DELETE FROM public.trails WHERE country = %s;", (country,))
        conn.commit()
        load_parks(conn, slug, cdir, cfg)
        load_places_and_towns(conn, slug, cdir, cfg)
        load_features(conn, slug, cdir, cfg)
        load_relations(conn, slug, cdir, cfg)
        load_paths_and_tracks(conn, slug, cdir, cfg)
        enrich_local_links(conn, slug, cfg)
    finally:
        try:
            drop_temp_tables(conn)
        except Exception:
            conn.rollback()
            drop_temp_tables(conn)

    cur = conn.cursor()
    cur.execute("""
        SELECT count(*), round(coalesce(sum(length_km),0)::numeric),
               count(*) FILTER (WHERE park_name IS NOT NULL),
               count(*) FILTER (WHERE gain_m > 0)
        FROM public.trails WHERE country = %s;
    """, (country,))
    stats = cur.fetchone()
    print(f"=== {slug.upper()} ({country.upper()}) DONE in {time.time()-t_start:.0f}s (trails, km, in_park, with_gain) === {stats}", flush=True)

    if not keep_pbf and os.path.isdir(cdir):
        shutil.rmtree(cdir, ignore_errors=True)
        print(f"[Cleanup] Removed {cdir}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", choices=["A", "B"], help="Run Batch A (24) or Batch B (12)")
    ap.add_argument("--only", help="Comma-separated extract slugs")
    ap.add_argument("--skip-existing", action="store_true")
    ap.add_argument("--keep-pbf", action="store_true")
    args = ap.parse_args()
    if args.only:
        slugs = [s.strip().lower() for s in args.only.split(",") if s.strip()]
    elif args.batch == "A":
        slugs = BATCH_A
    elif args.batch == "B":
        slugs = BATCH_B
    else:
        slugs = BATCH_A + BATCH_B
    for s in slugs:
        if s not in EXTRACTS:
            raise SystemExit(f"Unknown extract slug: {s}")
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    try:
        for s in slugs:
            run_extract(conn, s, skip_existing=args.skip_existing, keep_pbf=args.keep_pbf)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
