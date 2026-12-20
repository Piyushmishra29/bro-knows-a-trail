#!/usr/bin/env python3
"""
India Photo Harvester (Engine #5)
Maximizes verified CC0 / CC-BY / CC-BY-SA / Public Domain Wikimedia Commons photo
coverage for India trails (kind='t') and places (kind='p') in public.photos.

Safety guarantees:
  - Strictly scoped to country = 'India' ref_ids.
  - Inserts into public.photos ONLY (never touches trails/places/parks/temp tables).
  - Strictly free licenses ONLY (CC0, CC-BY, CC BY, CC-BY-SA, Public domain, PD);
    strictly rejects NC, ND, non-commercial, no-deriv, all rights reserved.
  - Respects public.photos_rejected (never re-inserts rejected page URLs).
  - Strictly filters out maps, diagrams, flags, icons, SVGs, GIFs, portraits, food,
    stations, buses, trains, signs, boards, graves, tombs, etc.
  - Requires mime in ('image/jpeg', 'image/webp', 'image/png'), w >= 500, h >= 300,
    h <= w * 1.4.
  - Never mutates db/data/photos/info.json (stores own cache in db/data/photos_india/).

Passes:
  1. Commons Geosearch (cache-accelerated + live radius=2000m, fallback radius=5000m),
     attaching up to 2 distinct verified CC/PD photos (rank=1, 2) per feature.
  2. Commons Title Search for still-missing named India trails & notable places,
     requiring a meaningful >=4-char non-stopword token match with filename/title.
  3. SQL Inheritance:
       3A) Nearby verified CC/PD India place photos within 2.5 km onto missing trails.
       3B) Free-licensed park photos onto still-missing trails inside those parks.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

import psycopg2
from psycopg2.extras import execute_values

HERE = os.path.dirname(os.path.abspath(__file__))
OLD_CACHE = os.path.join(HERE, "data", "photos")
MY_CACHE = os.path.join(HERE, "data", "photos_india")
os.makedirs(MY_CACHE, exist_ok=True)
INFO_EXTRA_PATH = os.path.join(MY_CACHE, "info_extra.json")
GEO_CACHE_PATH = os.path.join(MY_CACHE, "geo_cache.jsonl")
SEARCH_CACHE_PATH = os.path.join(MY_CACHE, "search_cache.jsonl")

PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
DB_KW = dict(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)

UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; india-photo-harvester)"
API_URL = "https://commons.wikimedia.org/w/api.php"
WORKERS = 4

ALLOWED_MIMES = {"image/jpeg", "image/webp", "image/png"}
EXT_OK_RE = re.compile(r"\.(jpe?g|png|webp)$", re.I)

# Strictly allow CC0, CC-BY, CC BY, CC-BY-SA, Public domain, PD; strictly deny NC/ND/etc.
FREE_LIC_ALLOW = re.compile(
    r"\b(cc0|cc[- ]by(?:[- ]sa)?(?:\s*\d(?:\.\d)?)?|public\s+domain|pd(?:-[a-z0-9.]+)?)\b",
    re.I,
)
FREE_LIC_DENY = re.compile(
    r"\b(nc|nd)\b|non[- ]?commercial|no[- ]?deriv|all rights reserved|fair use|copyrighted",
    re.I,
)

# Reject non-scenic / junk / non-photo / document / transit / people / food images.
# Use (?<![a-z]) / (?![a-z]) because Wikimedia titles use '_' as a separator where \b fails.
BAD_RE = re.compile(
    r"(?<![a-z])("
    r"maps?|locator|coat[ _-]?of[ _-]?arms|flags?|logos?|diagrams?|stamps?|charts?|"
    r"banners?|icons?|animations?|posters?|plaques?|seals?|emblems?|signs?|signboards?|"
    r"boards?|tickets?|parking|toilets?|restrooms?|wc|washrooms?|offices?|stations?|"
    r"bus|buses|trains?|railway|railroads?|metro|menus?|food|plates?|meals?|dishes?|curry|"
    r"selfies?|portraits?|group[ _-]?photos?|graves?|tombs?|graveyards?|cemeter(?:y|ies)|"
    r"headstones?|plan|floorplan|scans?|documents?|passports?|schools?|colleges?|"
    r"universit(?:y|ies)|hospitals?|clinics?|shops?|stores?|banks?|screenshots?|"
    r"graphs?|brochures?|flyers?|pamphlets?|invoices?|receipts?|certificates?|"
    r"newspapers?|magazines?|covers?|manuscripts?|charts?|tables?|elevation[ _-]?profile|"
    r"infographics?|route[ _-]?map|topo[ _-]?map|heatmap|svg|gif|pdf|djvu|tiff?|ogv|webm|mp4|"
    r"airports?|aircraft|airplanes?|airliners?|boeing|airbus|helicopters?|funeral|autograph"
    r")(?![a-z])",
    re.I,
)
TAG_RE = re.compile(r"<[^>]+>")

STOPWORDS = {
    "peak", "hill", "hills", "lake", "lakes", "falls", "fall", "fort", "trek", "trail",
    "trails", "india", "indian", "near", "path", "paths", "mountain", "mountains",
    "mount", "pass", "ridge", "valley", "forest", "river", "stream", "creek", "camp",
    "campsite", "view", "point", "viewpoint", "route", "road", "track", "loop", "cave",
    "caves", "ruins", "ruin", "castle", "park", "wildlife", "sanctuary", "national",
    "reserve", "north", "south", "east", "west", "upper", "lower", "great", "high",
    "summit", "climb", "hike", "hiking", "walk", "from", "with", "into", "over",
    "across", "water", "waterfall", "waterfalls", "rock", "rocks", "cliff", "glacier",
    "pond", "spring", "springs", "bridge", "gate", "tower", "wall", "temple", "mandir",
    "shrine", "church", "mosque", "area", "spot", "place", "trekking", "nature",
    "scenic", "small", "little", "state", "district", "town", "village", "city",
    "station", "range", "plateau", "meadow", "meadows", "basin", "gorge", "canyon",
    "desert", "beach", "island", "cove", "cape", "head", "back", "circuit", "spur",
    "link", "main", "side", "dirt", "foot", "unnamed", "unknown", "entry", "exit",
    "start", "base", "lower", "middle", "front", "east", "west", "northern", "southern",
    "diversion", "winter", "summer", "only", "alternate", "bypass", "access", "connector",
    "eastern", "western", "central", "pradesh", "nadu", "bengal", "kerala", "karnataka",
    "maharashtra", "gujarat", "rajasthan", "punjab", "haryana", "himachal", "uttarakhand",
    "sikkim", "assam", "meghalaya", "manipur", "mizoram", "nagaland", "tripura",
    "arunachal", "odisha", "orissa", "bihar", "jharkhand", "chhattisgarh", "telangana",
    "andhra", "goa", "jammu", "kashmir", "ladakh", "uttar", "madhya", "tamil",
    "andaman", "nicobar", "lakshadweep", "delhi", "chandigarh", "puducherry", "pondicherry",
}

NOTABLE_PLACE_KINDS = (
    "peak", "peak / hike", "water", "waterfall", "fort", "castle",
    "ruins", "pass", "glacier", "cave", "scouted spot",
)


def is_free_license(lic: str | None) -> bool:
    if not lic:
        return False
    return bool(FREE_LIC_ALLOW.search(lic) and not FREE_LIC_DENY.search(lic))


def clean_title(raw: str) -> str:
    t = re.sub(r"^File:", "", raw or "", flags=re.I)
    t = re.sub(r"\.(jpe?g|png|webp)$", "", t, flags=re.I)
    t = t.replace("_", " ").strip()
    return t[:120]


def clean_author(raw: str | None) -> str:
    if not raw:
        return "Wikimedia Commons contributor"
    txt = html.unescape(TAG_RE.sub("", raw))
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:80] if txt else "Wikimedia Commons contributor"


def is_bad_title(title: str) -> bool:
    if not title:
        return True
    if not EXT_OK_RE.search(title):
        return True
    return bool(BAD_RE.search(title))


def ratio_ok(w: int, h: int) -> bool:
    return w >= 500 and h >= 300 and h <= w * 1.4


def landscape_pref(ratio: float | None) -> int:
    if ratio is None:
        return 1
    return 0 if 1.1 <= ratio <= 2.2 else 1


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    coslat = math.cos(math.radians((lat1 + lat2) * 0.5))
    return math.hypot((lat2 - lat1) * 111.0, (lon2 - lon1) * 111.0 * coslat)


def meaningful_tokens(text: str) -> set[str]:
    toks = set(re.findall(r"[a-z0-9]+", (text or "").lower()))
    return {t for t in toks if len(t) >= 4 and t not in STOPWORDS and not t.isdigit()}


def clean_search_name(name: str) -> str:
    s = re.sub(r"\([^)]*\)", " ", name or "")
    # Strip leading route codes like "EST 09:" or "NH-44:"
    s = re.sub(r"^[A-Z]{2,5}\s*\d{1,3}\s*[:\-–]\s*", "", s.strip())
    # Remove punctuation that hurts Commons AND search
    s = re.sub(r"[,;/|•\"'`]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" -–—:.")
    return s


def parse_imageinfo_page(pg: dict, rejected_pages: set[str]) -> dict | None:
    title = pg.get("title", "")
    if not title or is_bad_title(title):
        return None
    ii_list = pg.get("imageinfo") or []
    if not ii_list:
        return None
    ii = ii_list[0]
    mime = (ii.get("mime") or "").lower()
    if mime not in ALLOWED_MIMES:
        return None
    w = int(ii.get("width") or 0)
    h = int(ii.get("height") or 0)
    if not ratio_ok(w, h):
        return None
    em = ii.get("extmetadata") or {}
    lic = (em.get("LicenseShortName") or {}).get("value") or ""
    if not is_free_license(lic):
        return None
    thumb = (ii.get("thumburl") or ii.get("url") or "").split("?")[0]
    page = (ii.get("descriptionurl") or "").strip()
    if not thumb or not thumb.startswith("http"):
        return None
    if page and page in rejected_pages:
        return None
    author = clean_author((em.get("Artist") or {}).get("value"))
    return {
        "thumb": thumb,
        "page": page,
        "title": clean_title(title),
        "author": author,
        "license": lic.strip()[:80],
        "w": w,
        "h": h,
        "ratio": round(w / h, 3) if h else 1.5,
    }


class RateLimitedCommons:
    """Thread-safe polite Wikimedia Commons API client with adaptive 429 backoff."""

    def __init__(self, min_gap: float = 0.08):
        self._lock = threading.Lock()
        self._next_ts = 0.0
        self.min_gap = min_gap
        self.req_count = 0
        self.err_429 = 0
        self._consec_ok = 0

    def _wait_slot(self):
        with self._lock:
            now = time.monotonic()
            if now < self._next_ts:
                delay = self._next_ts - now
                self._next_ts += self.min_gap
            else:
                delay = 0.0
                self._next_ts = now + self.min_gap
            self.req_count += 1
        if delay > 0:
            time.sleep(delay)

    def _note_429(self, retry_after: float):
        with self._lock:
            self.err_429 += 1
            self._consec_ok = 0
            # Step down pacing automatically when 429s hit repeatedly
            if self.min_gap < 0.25:
                self.min_gap = 0.25
            elif self.min_gap < 0.5:
                self.min_gap = 0.5
            elif self.min_gap < 1.0:
                self.min_gap = 1.0
            else:
                self.min_gap = min(2.0, self.min_gap + 0.25)
            self._next_ts = max(self._next_ts, time.monotonic() + retry_after)

    def _note_ok(self):
        with self._lock:
            self._consec_ok += 1
            if self._consec_ok >= 120 and self.min_gap > 0.12:
                self.min_gap = max(0.08, self.min_gap * 0.75)
                self._consec_ok = 0

    def query(self, params: dict, retries: int = 5) -> dict | None:
        base = {"action": "query", "format": "json", "maxlag": 5}
        base.update(params)
        url = API_URL + "?" + urllib.parse.urlencode(base)
        for attempt in range(retries):
            self._wait_slot()
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            try:
                with urllib.request.urlopen(req, timeout=25) as resp:
                    data = json.load(resp)
                if "error" in data:
                    code = (data["error"].get("code") or "").lower()
                    if any(tok in code for tok in ("maxlag", "ratelimit", "too-busy", "busy", "timeout")):
                        self._note_429(8 + attempt * 6)
                        time.sleep(8 + attempt * 5)
                        continue
                    return None
                self._note_ok()
                return data
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    ra = e.headers.get("Retry-After")
                    try:
                        wait = float(ra) if ra else 15.0 + attempt * 10.0
                    except ValueError:
                        wait = 15.0 + attempt * 10.0
                    wait = min(90.0, max(5.0, wait))
                    self._note_429(wait)
                    time.sleep(wait)
                    continue
                if e.code in (500, 502, 503, 504):
                    time.sleep(4 + attempt * 4)
                    continue
                return None
            except Exception:
                time.sleep(3 + attempt * 3)
        return None


def load_rejected_pages(cur) -> set[str]:
    cur.execute("SELECT to_regclass('public.photos_rejected')")
    if not cur.fetchone()[0]:
        return set()
    cur.execute("SELECT page FROM public.photos_rejected WHERE page IS NOT NULL AND page <> ''")
    return {r[0] for r in cur.fetchall()}


def load_missing_features(cur):
    """Returns (trails_list, places_list).
    Each trail: (id, name, region, score, length_km, named, wiki_title, pts_list)
      where pts_list is [(lat, lon), ...] sampled along trail geometry.
    Each place: (id, name, region, kind, wiki_title, lat, lon).
    """
    cur.execute("""
        SELECT t.id, coalesce(t.name,''), coalesce(t.region,''),
               coalesce(t.score, 0), coalesce(t.length_km, 0),
               coalesce(t.named, false), t.wiki_title,
               st_y(st_pointonsurface(t.geom))::float,
               st_x(st_pointonsurface(t.geom))::float,
               CASE WHEN st_geometrytype(t.geom) = 'ST_LineString' THEN
                 ARRAY[
                   ARRAY[st_y(st_startpoint(t.geom)), st_x(st_startpoint(t.geom))],
                   ARRAY[st_y(st_lineinterpolatepoint(t.geom, 0.25)), st_x(st_lineinterpolatepoint(t.geom, 0.25))],
                   ARRAY[st_y(st_lineinterpolatepoint(t.geom, 0.75)), st_x(st_lineinterpolatepoint(t.geom, 0.75))],
                   ARRAY[st_y(st_endpoint(t.geom)), st_x(st_endpoint(t.geom))]
                 ]
               ELSE NULL END
        FROM public.trails t
        WHERE t.country = 'India'
          AND NOT EXISTS (SELECT 1 FROM public.photos p WHERE p.kind = 't' AND p.ref_id = t.id)
        ORDER BY t.named DESC, t.score DESC NULLS LAST, t.length_km DESC
    """)
    trails = []
    for tid, name, region, score, lkm, named, wt, lat, lon, extra in cur.fetchall():
        pts = [(lat, lon)]
        if extra:
            for pair in extra:
                if pair and pair[0] is not None and pair[1] is not None:
                    pts.append((float(pair[0]), float(pair[1])))
        # Dedupe points closer than ~0.002 deg
        dedup = []
        for la, lo in pts:
            if not any(abs(la - a) < 0.002 and abs(lo - b) < 0.002 for a, b in dedup):
                dedup.append((la, lo))
        trails.append((tid, name, region, score, lkm, named, wt, dedup))

    cur.execute("""
        SELECT pl.id, coalesce(pl.name,''), coalesce(pl.region,''),
               coalesce(pl.kind,''), pl.wiki_title,
               st_y(pl.geom)::float, st_x(pl.geom)::float
        FROM public.places pl
        WHERE pl.country = 'India'
          AND NOT EXISTS (SELECT 1 FROM public.photos p WHERE p.kind = 'p' AND p.ref_id = pl.id)
        ORDER BY
          CASE pl.kind
            WHEN 'fort' THEN 1
            WHEN 'waterfall' THEN 2
            WHEN 'castle' THEN 3
            WHEN 'ruins' THEN 4
            WHEN 'glacier' THEN 5
            WHEN 'pass' THEN 6
            WHEN 'cave' THEN 7
            WHEN 'water' THEN 8
            WHEN 'scouted spot' THEN 9
            WHEN 'peak' THEN 10
            WHEN 'peak / hike' THEN 11
            ELSE 12
          END, pl.id
    """)
    places = cur.fetchall()
    return trails, places


def insert_feature_photos(db, cur, batch: list[tuple[str, int, list[dict]]]) -> tuple[int, int]:
    """Idempotently insert up to 2 distinct photos (rank=1, 2) per feature.
    Returns (features_newly_covered, total_rows_inserted).
    """
    if not batch:
        return 0, 0
    rows_r1 = []
    rows_r2 = []
    for kind, ref_id, photos in batch:
        seen_thumbs = set()
        picked = []
        for ph in photos:
            th = ph.get("thumb") or ""
            if not th or th in seen_thumbs:
                continue
            seen_thumbs.add(th)
            picked.append(ph)
            if len(picked) >= 2:
                break
        if not picked:
            continue
        p1 = picked[0]
        rows_r1.append((kind, ref_id, p1["thumb"], p1["page"], p1["title"], p1["author"], p1["license"], p1.get("source", "Wikimedia Commons")))
        if len(picked) >= 2:
            p2 = picked[1]
            rows_r2.append((kind, ref_id, p2["thumb"], p2["page"], p2["title"], p2["author"], p2["license"], p2.get("source", "Wikimedia Commons")))

    inserted_r1 = 0
    inserted_r2 = 0
    if rows_r1:
        cur.execute("""
            CREATE TEMP TABLE _ins_r1 (
                kind text, ref_id int, thumb text, page text, title text, author text, license text, source text
            ) ON COMMIT DROP
        """)
        execute_values(cur, "INSERT INTO _ins_r1 VALUES %s", rows_r1, page_size=1000)
        cur.execute("""
            INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
            SELECT i.kind, i.ref_id, 1, i.thumb, i.page, i.title, i.author, i.license, i.source
            FROM _ins_r1 i
            WHERE NOT EXISTS (
                SELECT 1 FROM public.photos e WHERE e.kind = i.kind AND e.ref_id = i.ref_id
            )
        """)
        inserted_r1 = cur.rowcount

    if rows_r2:
        cur.execute("""
            CREATE TEMP TABLE _ins_r2 (
                kind text, ref_id int, thumb text, page text, title text, author text, license text, source text
            ) ON COMMIT DROP
        """)
        execute_values(cur, "INSERT INTO _ins_r2 VALUES %s", rows_r2, page_size=1000)
        cur.execute("""
            INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
            SELECT i.kind, i.ref_id, 2, i.thumb, i.page, i.title, i.author, i.license, i.source
            FROM _ins_r2 i
            WHERE EXISTS (
                SELECT 1 FROM public.photos e WHERE e.kind = i.kind AND e.ref_id = i.ref_id AND e.rank = 1
            )
            AND NOT EXISTS (
                SELECT 1 FROM public.photos e WHERE e.kind = i.kind AND e.ref_id = i.ref_id AND e.thumb = i.thumb
            )
            AND NOT EXISTS (
                SELECT 1 FROM public.photos e WHERE e.kind = i.kind AND e.ref_id = i.ref_id AND e.rank = 2
            )
        """)
        inserted_r2 = cur.rowcount

    db.commit()
    return inserted_r1, inserted_r1 + inserted_r2


def load_cache_info(rejected_pages: set[str]) -> tuple[dict[str, dict | None], dict[tuple[int, int], list[tuple[float, float, str]]], set[tuple[float, float]], set[tuple[float, float]]]:
    """Load read-only db/data/photos/c_*.json + info.json + own info_extra.json."""
    info: dict[str, dict | None] = {}

    old_info_path = os.path.join(OLD_CACHE, "info.json")
    if os.path.exists(old_info_path):
        raw_info = json.load(open(old_info_path))
        for t, v in raw_info.items():
            if not v:
                info[t] = None
                continue
            lic = v.get("license") or ""
            page = v.get("page") or ""
            thumb = (v.get("thumb") or "").split("?")[0]
            if is_bad_title(t) or not is_free_license(lic) or not thumb or (page and page in rejected_pages):
                info[t] = None
                continue
            # photos.py already enforced mime=image/jpeg, w>=900, h<=w/0.9
            info[t] = {
                "thumb": thumb,
                "page": page,
                "title": clean_title(t),
                "author": clean_author(v.get("author")),
                "license": lic.strip()[:80],
                "ratio": None,
                "source": "Wikimedia Commons",
            }

    if os.path.exists(INFO_EXTRA_PATH):
        try:
            extra = json.load(open(INFO_EXTRA_PATH))
            for t, v in extra.items():
                if not v:
                    info[t] = None
                    continue
                if is_bad_title(t) or not is_free_license(v.get("license")) or (v.get("page") and v["page"] in rejected_pages):
                    info[t] = None
                    continue
                info[t] = v
        except Exception as exc:
            print(f"[warn] could not read {INFO_EXTRA_PATH}: {exc}", flush=True)

    grid: dict[tuple[int, int], list[tuple[float, float, str]]] = defaultdict(list)
    cached_c01: set[tuple[float, float]] = set()
    truncated_c01: set[tuple[float, float]] = set()
    if os.path.isdir(OLD_CACHE):
        for fn in os.listdir(OLD_CACHE):
            if not (fn.startswith("c_") and fn.endswith(".json")):
                continue
            parts = fn[2:-5].split("_")
            ckey = None
            if len(parts) == 2:
                try:
                    ckey = (float(parts[0]), float(parts[1]))
                    cached_c01.add(ckey)
                except ValueError:
                    ckey = None
            try:
                pts = json.load(open(os.path.join(OLD_CACHE, fn)))
            except Exception:
                continue
            if ckey is not None and len(pts) >= 480:
                truncated_c01.add(ckey)
            for t, la, lo in pts:
                if 6.0 <= la <= 38.0 and 67.0 <= lo <= 98.0 and not is_bad_title(t):
                    grid[(int(la * 20), int(lo * 20))].append((float(la), float(lo), t))

    return info, grid, cached_c01, truncated_c01


def save_info_extra(info_extra: dict[str, dict | None]):
    tmp = INFO_EXTRA_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(info_extra, f)
    os.replace(tmp, INFO_EXTRA_PATH)


def find_candidates_for_points(
    pts: list[tuple[float, float]],
    grid: dict[tuple[int, int], list[tuple[float, float, str]]],
    max_km: float,
    limit: int = 8,
    only_verified: dict[str, dict | None] | None = None,
) -> list[tuple[float, str]]:
    """Return sorted list of (dist_km, title) within max_km of any point in pts."""
    best: dict[str, float] = {}
    span = 1 if max_km <= 3.0 else 2
    for lat, lon in pts:
        cy, cx = int(lat * 20), int(lon * 20)
        coslat = math.cos(math.radians(lat))
        for dy in range(-span, span + 1):
            for dx in range(-span, span + 1):
                bucket = grid.get((cy + dy, cx + dx))
                if not bucket:
                    continue
                for pla, plo, t in bucket:
                    if only_verified is not None:
                        if not only_verified.get(t):
                            continue
                    d = math.hypot((pla - lat) * 111.0, (plo - lon) * 111.0 * coslat)
                    if d <= max_km:
                        prev = best.get(t)
                        if prev is None or d < prev:
                            best[t] = d
    if not best:
        return []
    return sorted(((d, t) for t, d in best.items()), key=lambda x: x[0])[:limit]


def batch_fetch_imageinfo(
    client: RateLimitedCommons,
    titles: list[str],
    info: dict[str, dict | None],
    info_extra: dict[str, dict | None],
    rejected_pages: set[str],
    label: str,
):
    todo = [t for t in titles if t not in info]
    if not todo:
        return
    print(f"  [{label}] Fetching imageinfo for {len(todo)} unique titles ({(len(todo)+49)//50} batches)...", flush=True)
    batches = [todo[i : i + 50] for i in range(0, len(todo), 50)]
    done = 0

    def _work(batch: list[str]):
        d = client.query({
            "titles": "|".join(batch),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": 800,
            "iiextmetadatafilter": "Artist|LicenseShortName",
        })
        if d is None:
            return batch, None
        norm = {n["to"]: n["from"] for n in d.get("query", {}).get("normalized", [])}
        res = {t: None for t in batch}
        for pg in (d.get("query") or {}).get("pages", {}).values():
            orig = norm.get(pg.get("title", ""), pg.get("title", ""))
            parsed = parse_imageinfo_page(pg, rejected_pages)
            res[orig] = parsed
            res[pg.get("title", "")] = parsed
        return batch, res

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(_work, b) for b in batches]
        for fut in as_completed(futs):
            batch, res = fut.result()
            done += 1
            if res is not None:
                for k, v in res.items():
                    info[k] = v
                    info_extra[k] = v
            if done % 25 == 0 or done == len(batches):
                print(
                    f"    [{label}] batch {done}/{len(batches)} | reqs={client.req_count} 429s={client.err_429} gap={client.min_gap:.2f}s",
                    flush=True,
                )
    save_info_extra(info_extra)


def pick_best_two(cands: list[tuple[float, str]], info: dict[str, dict | None]) -> list[dict]:
    """Select up to 2 distinct verified photos, preferring 1.1 <= w/h <= 2.2 landscape shots."""
    scored = []
    for d_km, t in cands:
        v = info.get(t)
        if not v:
            continue
        pref = landscape_pref(v.get("ratio"))
        # Boost landscape shots within ~0.5 km over portrait shots
        rank_score = d_km + (0.6 if pref == 1 else 0.0)
        scored.append((rank_score, d_km, v))
    scored.sort(key=lambda x: (x[0], x[1]))
    picked = []
    seen = set()
    for _, _, v in scored:
        th = v.get("thumb") or ""
        if th in seen:
            continue
        seen.add(th)
        picked.append(v)
        if len(picked) >= 2:
            break
    return picked


def live_geosearch_cells(
    client: RateLimitedCommons,
    cells: list[tuple[float, float]],
    radius_m: int,
    grid: dict[tuple[int, int], list[tuple[float, float, str]]],
    seen_titles_set: set[tuple[int, int, str]],
    info: dict[str, dict | None],
    info_extra: dict[str, dict | None],
    rejected_pages: set[str],
    geo_cache: dict[str, list[tuple[float, float, str]]],
    label: str,
) -> tuple[set[tuple[float, float]], int]:
    """Run generator=geosearch on cells (cached to GEO_CACHE_PATH).
    Returns (empty_cells_with_0_valid_photos, newly_queried_count).
    """
    todo = []
    already_good = 0
    empty_cells: set[tuple[float, float]] = set()
    for lat, lon in cells:
        key = f"{radius_m}|{lat:.2f}|{lon:.2f}"
        if key in geo_cache:
            pts = geo_cache[key]
            valid_here = 0
            for pla, plo, t in pts:
                if info.get(t):
                    valid_here += 1
            if valid_here == 0:
                empty_cells.add((lat, lon))
            else:
                already_good += 1
        else:
            todo.append((lat, lon, key))

    print(
        f"  [{label}] total_cells={len(cells)} cached_with_valid={already_good} cached_empty={len(empty_cells)} to_fetch={len(todo)}",
        flush=True,
    )
    if not todo:
        return empty_cells, 0

    def _work(item):
        lat, lon, key = item
        d = client.query({
            "generator": "geosearch",
            "ggscoord": f"{lat:.4f}|{lon:.4f}",
            "ggsradius": radius_m,
            "ggslimit": 50,
            "ggsnamespace": 6,
            "prop": "imageinfo|coordinates",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": 800,
            "iiextmetadatafilter": "Artist|LicenseShortName",
            "colimit": 50,
        })
        if d is None:
            return item, None, None
        pages = (d.get("query") or {}).get("pages", {})
        pts = []
        meta = {}
        for pg in pages.values():
            t = pg.get("title", "")
            parsed = parse_imageinfo_page(pg, rejected_pages)
            if not parsed:
                continue
            # geosearch generator does not always return coords inside imageinfo,
            # so use queried cell center if missing.
            coords = pg.get("coordinates") or []
            if coords and coords[0].get("lat") is not None:
                pla, plo = float(coords[0]["lat"]), float(coords[0]["lon"])
            else:
                pla, plo = lat, lon
            pts.append([pla, plo, t])
            meta[t] = parsed
        return item, pts, meta

    done = 0
    newly_valid_cells = 0
    new_lines = []
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(_work, it) for it in todo]
        for fut in as_completed(futs):
            (lat, lon, key), pts, meta = fut.result()
            done += 1
            if pts is not None:
                geo_cache[key] = pts
                new_lines.append(json.dumps({"k": key, "p": pts}))
                if meta:
                    for t, v in meta.items():
                        info[t] = v
                        info_extra[t] = v
                if pts:
                    newly_valid_cells += 1
                    for pla, plo, t in pts:
                        bk = (int(pla * 20), int(plo * 20))
                        sig = (bk[0], bk[1], t)
                        if sig not in seen_titles_set:
                            seen_titles_set.add(sig)
                            grid[bk].append((pla, plo, t))
                else:
                    empty_cells.add((lat, lon))
            if len(new_lines) >= 40 or done == len(todo):
                with open(GEO_CACHE_PATH, "a") as gf:
                    for ln in new_lines:
                        gf.write(ln + "\n")
                new_lines.clear()
                save_info_extra(info_extra)
            if done % 100 == 0 or done == len(todo):
                print(
                    f"    [{label}] {done}/{len(todo)} cells | hits={newly_valid_cells} empty={len(empty_cells)} | reqs={client.req_count} 429s={client.err_429} gap={client.min_gap:.2f}s",
                    flush=True,
                )

    return empty_cells, len(todo)


def match_and_insert_from_grid(
    db, cur, trails, places, grid, info, max_km: float, covered_t: set[int], covered_p: set[int]
) -> tuple[int, int, int, int]:
    batch = []
    new_t_feat = new_p_feat = 0
    for tid, name, region, score, lkm, named, wt, pts in trails:
        if tid in covered_t:
            continue
        cands = find_candidates_for_points(pts, grid, max_km, limit=12, only_verified=info)
        picked = pick_best_two(cands, info)
        if picked:
            batch.append(("t", tid, picked))
            covered_t.add(tid)
            new_t_feat += 1
    for pid, name, region, kind, wt, lat, lon in places:
        if pid in covered_p:
            continue
        cands = find_candidates_for_points([(lat, lon)], grid, max_km, limit=12, only_verified=info)
        picked = pick_best_two(cands, info)
        if picked:
            batch.append(("p", pid, picked))
            covered_p.add(pid)
            new_p_feat += 1
    f_ins, r_ins = insert_feature_photos(db, cur, batch)
    return new_t_feat, new_p_feat, f_ins, r_ins


def print_coverage(cur, label: str):
    cur.execute("""
        SELECT count(*),
               count(*) FILTER (WHERE EXISTS (SELECT 1 FROM public.photos p WHERE p.kind='t' AND p.ref_id=t.id))
        FROM public.trails t WHERE t.country = 'India'
    """)
    ttot, tcov = cur.fetchone()
    cur.execute("""
        SELECT count(*),
               count(*) FILTER (WHERE EXISTS (SELECT 1 FROM public.photos p WHERE p.kind='p' AND p.ref_id=pl.id))
        FROM public.places pl WHERE pl.country = 'India'
    """)
    ptot, pcov = cur.fetchone()
    print(
        f"[{label}] India trails: {tcov:,} / {ttot:,} ({100.0*tcov/ttot:.2f}%) | "
        f"India places: {pcov:,} / {ptot:,} ({100.0*pcov/ptot:.2f}%)",
        flush=True,
    )
    return tcov, ttot, pcov, ptot


FOREIGN_RE = re.compile(
    r"(?<![a-z])("
    r"usa|united[ _]states|canada|europe|africa|china|japan|korea|france|germany|england|"
    r"scotland|wales|ireland|australia|new[ _]zealand|brazil|mexico|russia|italy|spain|"
    r"switzerland|austria|norway|sweden|poland|greece|turkey|egypt|morocco|kenya|"
    r"tanzania|pakistan|bangladesh|sri[ _]lanka|indonesia|thailand|vietnam|malaysia|"
    r"philippines|peru|chile|argentina|colombia|california|oregon|colorado|alaska|utah|"
    r"texas|florida|washington|montana|wyoming|arizona|nevada|ontario|quebec|alberta|"
    r"london|paris|berlin|tokyo|sydney|toronto|vancouver|chicago|boston|seattle|nyc|"
    r"new[ _]york|hawaii|scotia|alps|andes|pyrenees|rockies|sierra[ _]nevada|dolomites"
    r")(?![a-z])",
    re.I,
)

GENERIC_SUFFIX_RE = re.compile(
    r"\s+(peak|peaks|hill|hills|falls|fall|waterfalls?|lake|lakes|trek|trail|route|"
    r"pass|river|valley|ghat|point|viewpoint|caves?|ruins?|temple|mandir|beach|"
    r"island|dam|gorge|forest|national\s+park|wildlife\s+sanctuary|sanctuary|wls|"
    r"fort|castle|cliff|rock|ridge|meadows?|camp|campsite|circuit|loop|hike|climb|"
    r"top|summit|dam|reservoir|pond|spring|kund|tal|jheel|betta|giri|malai|konda|"
    r"pahar|parbat|parvat|durg|gad|garh)\s*$",
    re.I,
)

ALLIMAGES_CACHE_PATH = os.path.join(MY_CACHE, "allimages_cache.jsonl")


def make_allimages_prefix(name: str) -> str | None:
    """Build a distinctive Commons gaiprefix (zero CirrusSearch load)."""
    s = clean_search_name(name)
    if not s or re.search(r"unnamed", s, re.I):
        return None
    # Strip trailing generic descriptors repeatedly when name stays long & specific
    base = s
    for _ in range(2):
        stripped = GENERIC_SUFFIX_RE.sub("", base).strip()
        if len(stripped) >= 6 and meaningful_tokens(stripped):
            base = stripped
        else:
            break
    # Skip route descriptions like "X to Y" or "X - Y" (use first place name only if long & clean)
    if re.search(r"\s+to\s+", base, re.I):
        return None
    toks = [t for t in re.findall(r"[A-Za-z]+", base)]
    if not toks:
        return None
    first = toks[0]
    if len(first) >= 7 and first.lower() not in STOPWORDS:
        # Capitalize first letter to match Wikimedia Title canonicalization
        return first[0].upper() + first[1:].lower() if first.isupper() else first[0].upper() + first[1:]
    if len(toks) >= 2:
        combined = " ".join(toks[:2])
        if len(combined) >= 9 and meaningful_tokens(combined):
            return combined[0].upper() + combined[1:]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-pass1", action="store_true", help="Skip Pass 1 (use existing DB state and run Pass 2 + Pass 3)")
    ap.add_argument("--skip-cirrus", action="store_true", help="Skip CirrusSearch if currently returning too-busy errors")
    ap.add_argument("--max-p2", type=int, default=1600, help="Max unique Pass 2B CirrusSearch queries (0 = unlimited)")
    ap.add_argument("--workers", type=int, default=WORKERS, help="Concurrent HTTP workers")
    ap.add_argument("--min-gap", type=float, default=0.12, help="Initial min seconds between API calls")
    args = ap.parse_args()

    t0 = time.time()
    db = psycopg2.connect(**DB_KW)
    cur = db.cursor()
    client = RateLimitedCommons(min_gap=args.min_gap)

    print("=== India Photo Harvester (Engine #5) START ===", flush=True)
    t_start, t_tot, p_start, p_tot = print_coverage(cur, "BASELINE")
    rejected_pages = load_rejected_pages(cur)
    print(f"Loaded {len(rejected_pages):,} rejected photo pages to avoid.", flush=True)

    trails, places = load_missing_features(cur)
    print(f"Missing India features: {len(trails):,} trails, {len(places):,} places", flush=True)

    covered_t: set[int] = set()
    covered_p: set[int] = set()
    stats = {
        "pass1_rows": 0,
        "pass1_trails": 0,
        "pass1_places": 0,
        "pass2_rows": 0,
        "pass2_trails": 0,
        "pass2_places": 0,
        "pass3a_rows": 0,
        "pass3a_trails": 0,
        "pass3b_rows": 0,
        "pass3b_trails": 0,
    }

    if not args.skip_pass1:
        info, grid, cached_c01, truncated_c01 = load_cache_info(rejected_pages)
        info_extra: dict[str, dict | None] = {}
        if os.path.exists(INFO_EXTRA_PATH):
            try:
                info_extra = json.load(open(INFO_EXTRA_PATH))
            except Exception:
                info_extra = {}

        # Track already-indexed (bucket, title) pairs so live updates never duplicate
        seen_grid_sig: set[tuple[int, int, str]] = set()
        for bk, items in grid.items():
            for _, _, t in items:
                seen_grid_sig.add((bk[0], bk[1], t))

        geo_cache: dict[str, list] = {}
        if os.path.exists(GEO_CACHE_PATH):
            with open(GEO_CACHE_PATH) as gf:
                for ln in gf:
                    try:
                        obj = json.loads(ln)
                        key = obj["k"]
                        pts = obj["p"]
                        geo_cache[key] = pts
                        for pla, plo, t in pts:
                            if info.get(t):
                                bk = (int(pla * 20), int(plo * 20))
                                sig = (bk[0], bk[1], t)
                                if sig not in seen_grid_sig:
                                    seen_grid_sig.add(sig)
                                    grid[bk].append((pla, plo, t))
                    except Exception:
                        continue
        print(
            f"Loaded cache: {len(info):,} info entries ({sum(1 for v in info.values() if v):,} valid), "
            f"{len(seen_grid_sig):,} grid pts, {len(cached_c01):,} 0.1deg cached cells ({len(truncated_c01):,} truncated), {len(geo_cache):,} live geo cells",
            flush=True,
        )

        # ------------------------------------------------------------------
        # PASS 1A: Cache 2km matches + batch imageinfo for unverified titles
        # ------------------------------------------------------------------
        print("\n--- PASS 1A: Cache 2km match & batch verify ---", flush=True)
        need_titles_2k: set[str] = set()
        for tid, name, region, score, lkm, named, wt, pts in trails:
            cands = find_candidates_for_points(pts, grid, 2.0, limit=8)
            for _, t in cands:
                if t not in info:
                    need_titles_2k.add(t)
        for pid, name, region, kind, wt, lat, lon in places:
            cands = find_candidates_for_points([(lat, lon)], grid, 2.0, limit=6)
            for _, t in cands:
                if t not in info:
                    need_titles_2k.add(t)

        batch_fetch_imageinfo(client, sorted(need_titles_2k), info, info_extra, rejected_pages, "P1A-2km")
        nt, np_, fi, ri = match_and_insert_from_grid(db, cur, trails, places, grid, info, 2.0, covered_t, covered_p)
        stats["pass1_trails"] += nt
        stats["pass1_places"] += np_
        stats["pass1_rows"] += ri
        print(f"  [P1A done] +{nt} trails, +{np_} places (+{ri} rows inserted)", flush=True)

        # ------------------------------------------------------------------
        # PASS 1B: Live Commons Geosearch (radius=2000m) for uncached or truncated 0.1° cells
        #   (Non-truncated c_*.json files already queried radius=8000m completely.)
        # ------------------------------------------------------------------
        print("\n--- PASS 1B: Live Commons Geosearch (radius=2000m) ---", flush=True)
        cells_2k_prio: dict[tuple[float, float], int] = {}
        for tid, name, region, score, lkm, named, wt, pts in trails:
            if tid in covered_t:
                continue
            la, lo = pts[0]
            c01 = (round(lo, 1), round(la, 1))
            if c01 not in cached_c01 or c01 in truncated_c01:
                key = (round(la, 2), round(lo, 2))
                cells_2k_prio[key] = max(cells_2k_prio.get(key, 0), 100 + (20 if named else 0))

        for pid, name, region, kind, wt, lat, lon in places:
            if pid in covered_p:
                continue
            c01 = (round(lon, 1), round(lat, 1))
            if c01 not in cached_c01 or c01 in truncated_c01:
                key = (round(lat, 2), round(lon, 2))
                cells_2k_prio[key] = max(cells_2k_prio.get(key, 0), 60 if kind in NOTABLE_PLACE_KINDS else 30)

        ordered_2k_cells = [k for k, _ in sorted(cells_2k_prio.items(), key=lambda x: (-x[1], x[0]))]
        empty_2k, _ = live_geosearch_cells(
            client, ordered_2k_cells, 2000, grid, seen_grid_sig,
            info, info_extra, rejected_pages, geo_cache, "P1B-live-2km"
        )
        nt, np_, fi, ri = match_and_insert_from_grid(db, cur, trails, places, grid, info, 2.0, covered_t, covered_p)
        stats["pass1_trails"] += nt
        stats["pass1_places"] += np_
        stats["pass1_rows"] += ri
        print(f"  [P1B done] +{nt} trails, +{np_} places (+{ri} rows inserted)", flush=True)

        # ------------------------------------------------------------------
        # PASS 1C: Cache 5km fallback match + batch verify
        # ------------------------------------------------------------------
        print("\n--- PASS 1C: Cache 5km fallback & batch verify ---", flush=True)
        need_titles_5k: set[str] = set()
        for tid, name, region, score, lkm, named, wt, pts in trails:
            if tid in covered_t:
                continue
            cands = find_candidates_for_points(pts, grid, 5.0, limit=8)
            for _, t in cands:
                if t not in info:
                    need_titles_5k.add(t)
        for pid, name, region, kind, wt, lat, lon in places:
            if pid in covered_p:
                continue
            cands = find_candidates_for_points([(lat, lon)], grid, 5.0, limit=5)
            for _, t in cands:
                if t not in info:
                    need_titles_5k.add(t)

        batch_fetch_imageinfo(client, sorted(need_titles_5k), info, info_extra, rejected_pages, "P1C-5km")
        nt, np_, fi, ri = match_and_insert_from_grid(db, cur, trails, places, grid, info, 5.0, covered_t, covered_p)
        stats["pass1_trails"] += nt
        stats["pass1_places"] += np_
        stats["pass1_rows"] += ri
        print(f"  [P1C done] +{nt} trails, +{np_} places (+{ri} rows inserted)", flush=True)

        # ------------------------------------------------------------------
        # PASS 1D: Live Commons Geosearch (radius=5000m) fallback for empty uncached/truncated cells
        #   Deduplicate centers within ~2.5km so overlapping 5km circles aren't repeated.
        # ------------------------------------------------------------------
        print("\n--- PASS 1D: Live Commons Geosearch fallback (radius=5000m) ---", flush=True)
        still_need_5k: list[tuple[int, float, float]] = []
        for tid, name, region, score, lkm, named, wt, pts in trails:
            if tid not in covered_t:
                la, lo = pts[0]
                c01 = (round(lo, 1), round(la, 1))
                if c01 not in cached_c01 or c01 in truncated_c01:
                    still_need_5k.append((100, round(la, 2), round(lo, 2)))
        for pid, name, region, kind, wt, lat, lon in places:
            if pid in covered_p:
                continue
            ck = (round(lat, 2), round(lon, 2))
            if ck in empty_2k:
                still_need_5k.append((50 if kind in NOTABLE_PLACE_KINDS else 10, ck[0], ck[1]))

        still_need_5k.sort(key=lambda x: (-x[0], x[1], x[2]))
        chosen_5k: list[tuple[float, float]] = []
        chosen_buckets: dict[tuple[int, int], list[tuple[float, float]]] = defaultdict(list)
        for _, la, lo in still_need_5k:
            bk = (int(la * 20), int(lo * 20))
            too_close = False
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    for cla, clo in chosen_buckets.get((bk[0] + dy, bk[1] + dx), ()):
                        if haversine_km(la, lo, cla, clo) < 2.5:
                            too_close = True
                            break
                    if too_close:
                        break
                if too_close:
                    break
            if not too_close:
                chosen_5k.append((la, lo))
                chosen_buckets[bk].append((la, lo))

        live_geosearch_cells(
            client, chosen_5k, 5000, grid, seen_grid_sig,
            info, info_extra, rejected_pages, geo_cache, "P1D-live-5km"
        )
        nt, np_, fi, ri = match_and_insert_from_grid(db, cur, trails, places, grid, info, 5.0, covered_t, covered_p)
        stats["pass1_trails"] += nt
        stats["pass1_places"] += np_
        stats["pass1_rows"] += ri
        print(f"  [P1D done] +{nt} trails, +{np_} places (+{ri} rows inserted)", flush=True)
        # ------------------------------------------------------------------
        # PASS 1D summary + after-Pass-1 snapshot
        # ------------------------------------------------------------------
        t_p1, _, p_p1, _ = print_coverage(cur, "AFTER PASS 1")
    else:
        print("\n--- PASS 1 SKIPPED (--skip-pass1) ---", flush=True)
        t_p1, p_p1 = t_start, p_start

    # ------------------------------------------------------------------
    # PASS 2A: Batch Wikipedia pageimages -> Commons imageinfo verify
    #   (Zero CirrusSearch load! Uses exact wiki_title in batches of 50.)
    # ------------------------------------------------------------------
    print("\n--- PASS 2A: Batch Wikipedia pageimages -> Commons verify ---", flush=True)
    wiki_targets: list[tuple[str, int, str]] = []
    for tid, name, region, score, lkm, named, wt, pts in trails:
        if tid not in covered_t and wt:
            wiki_targets.append(("t", tid, wt.strip()))
    for pid, name, region, kind, wt, lat, lon in places:
        if pid not in covered_p and wt:
            wiki_targets.append(("p", pid, wt.strip()))

    wt_to_items: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for k, rid, wt in wiki_targets:
        wt_to_items[wt].append((k, rid))
    all_wts = sorted(wt_to_items.keys())
    print(f"  [P2A] {len(wiki_targets)} wiki-linked missing features ({len(all_wts)} unique wiki titles)", flush=True)

    wt_to_file: dict[str, str] = {}
    for i in range(0, len(all_wts), 50):
        batch = all_wts[i : i + 50]
        params = {
            "action": "query",
            "format": "json",
            "redirects": 1,
            "titles": "|".join(batch),
            "prop": "pageimages",
            "piprop": "name",
            "pilimit": 50,
        }
        url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=25) as resp:
                wd = json.load(resp)
            q = wd.get("query") or {}
            norm_map = {x["to"]: x["from"] for x in q.get("normalized", [])}
            redir_map = {x["to"]: x["from"] for x in q.get("redirects", [])}
            for pg in (q.get("pages") or {}).values():
                pi = pg.get("pageimage")
                if not pi:
                    continue
                fn = "File:" + pi.replace(" ", "_")
                if is_bad_title(fn):
                    continue
                title = pg.get("title", "")
                orig = title
                # Walk back redirects & normalization to match input wt keys
                seen_origs = {orig}
                if orig in redir_map:
                    seen_origs.add(redir_map[orig])
                for o in list(seen_origs):
                    if o in norm_map:
                        seen_origs.add(norm_map[o])
                for o in seen_origs:
                    if o in wt_to_items:
                        wt_to_file[o] = fn
        except Exception as exc:
            print(f"    [P2A] wiki batch {i//50+1} err: {exc}", flush=True)
        time.sleep(0.25)

    file_titles = sorted(set(wt_to_file.values()))
    print(f"  [P2A] Found {len(wt_to_file)} wiki lead images ({len(file_titles)} unique files) -> verifying on Commons...", flush=True)
    file_meta: dict[str, dict] = {}
    for i in range(0, len(file_titles), 50):
        batch = file_titles[i : i + 50]
        d = client.query({
            "titles": "|".join(batch),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": 800,
            "iiextmetadatafilter": "Artist|LicenseShortName",
        })
        if d is None:
            continue
        q = d.get("query") or {}
        norm = {n["to"]: n["from"] for n in q.get("normalized", [])}
        for pg in (q.get("pages") or {}).values():
            parsed = parse_imageinfo_page(pg, rejected_pages)
            if parsed:
                t = pg.get("title", "")
                file_meta[t] = parsed
                file_meta[norm.get(t, t)] = parsed
                file_meta[t.replace(" ", "_")] = parsed

    p2a_t = []
    p2a_p = []
    for wt, fn in wt_to_file.items():
        parsed = file_meta.get(fn) or file_meta.get(fn.replace("_", " "))
        if not parsed:
            continue
        for k, rid in wt_to_items[wt]:
            if k == "t" and rid not in covered_t:
                p2a_t.append(("t", rid, [parsed]))
                covered_t.add(rid)
            elif k == "p" and rid not in covered_p:
                p2a_p.append(("p", rid, [parsed]))
                covered_p.add(rid)
    ft2a, rt2a = insert_feature_photos(db, cur, p2a_t)
    fp2a, rp2a = insert_feature_photos(db, cur, p2a_p)
    stats["pass2_trails"] += ft2a
    stats["pass2_places"] += fp2a
    stats["pass2_rows"] += rt2a + rp2a
    print(f"  [P2A done] +{ft2a} trails, +{fp2a} places (+{rt2a+rp2a} rows inserted)", flush=True)

    # ------------------------------------------------------------------
    # PASS 2B: Commons Title Search (skipped cleanly if --skip-cirrus or busy)
    # ------------------------------------------------------------------
    if not args.skip_cirrus:
        print("\n--- PASS 2B: Commons Title Search ---", flush=True)
    else:
        print("\n--- PASS 2B: SKIPPED (--skip-cirrus) ---", flush=True)
    search_targets: list[tuple[int, str, int, str, str, set[str]]] = []
    if args.skip_cirrus:
        q_order = []
        q_todo = []
        q_to_items = defaultdict(list)
        search_cache = {}
        def _search_one(q: str): return q, None
        def _apply_search_result(q: str, cands: list, pending_batch: list): pass
        def _flush_p2(pending_batch: list): pass
    else:

        for tid, name, region, score, lkm, named, wt, pts in trails:
            if tid in covered_t or not named:
                continue
            base_name = wt if wt and clean_search_name(wt) else name
            clean = clean_search_name(base_name)
            toks = meaningful_tokens(clean)
            if not toks:
                continue
            # Avoid long regional route-corridor strings (CirrusSearch uses AND semantics)
            q = f"{clean} India filetype:bitmap"
            prio = 1 if wt else 2
            search_targets.append((prio, "t", tid, clean, q, toks))

        for pid, name, region, kind, wt, lat, lon in places:
            if pid in covered_p:
                continue
            if kind not in NOTABLE_PLACE_KINDS:
                continue
            if re.search(r"unnamed", name, re.I):
                continue
            base_name = wt if wt and clean_search_name(wt) else name
            clean = clean_search_name(base_name)
            toks = meaningful_tokens(clean)
            if not toks:
                continue
            q = f"{clean} India filetype:bitmap"
            is_peak = kind in ("peak", "peak / hike")
            if wt and not is_peak:
                prio = 3
            elif wt and is_peak:
                prio = 4
            elif not is_peak:
                prio = 5
            else:
                prio = 6
            search_targets.append((prio, "p", pid, clean, q, toks))

        search_targets.sort(key=lambda x: (x[0], x[2]))

        # Deduplicate identical queries while keeping all matching ref_ids
        q_to_items: dict[str, list[tuple[str, int, set[str]]]] = defaultdict(list)
        q_order: list[str] = []
        for prio, k, rid, clean, q, toks in search_targets:
            if q not in q_to_items:
                q_order.append(q)
            q_to_items[q].append((k, rid, toks))

        if args.max_p2 and args.max_p2 > 0 and len(q_order) > args.max_p2:
            print(f"  [P2] Capping queries from {len(q_order)} -> {args.max_p2} highest-priority queries", flush=True)
            q_order = q_order[: args.max_p2]

        search_cache: dict[str, list] = {}
        if os.path.exists(SEARCH_CACHE_PATH):
            with open(SEARCH_CACHE_PATH) as sf:
                for ln in sf:
                    try:
                        obj = json.loads(ln)
                        search_cache[obj["q"]] = obj["c"]
                    except Exception:
                        continue

        q_todo = [q for q in q_order if q not in search_cache]
        print(
            f"  [P2] {len(search_targets)} still-missing named features -> {len(q_order)} unique queries ({len(q_order)-len(q_todo)} cached, {len(q_todo)} to fetch)",
            flush=True,
        )

        def _search_one(q: str):
            d = client.query({
                "generator": "search",
                "gsrnamespace": 6,
                "gsrsearch": q,
                "gsrlimit": 6,
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "iiurlwidth": 800,
                "iiextmetadatafilter": "Artist|LicenseShortName",
            })
            if d is None:
                return q, None
            pages = (d.get("query") or {}).get("pages", {})
            cands = []
            for pg in sorted(pages.values(), key=lambda x: x.get("index", 99)):
                parsed = parse_imageinfo_page(pg, rejected_pages)
                if not parsed:
                    continue
                cand_toks = sorted(meaningful_tokens(pg.get("title", "") + " " + parsed["title"]))
                cands.append([parsed, cand_toks])
            return q, cands

        def _apply_search_result(q: str, cands: list, pending_batch: list):
            if not cands:
                return
            for k, rid, need_toks in q_to_items[q]:
                matched = []
                for parsed, cand_toks in cands:
                    overlap = need_toks & set(cand_toks)
                    if overlap:
                        pref = landscape_pref(parsed.get("ratio"))
                        matched.append((pref, -len(overlap), parsed))
                if matched:
                    matched.sort(key=lambda x: (x[0], x[1]))
                    picked = [m[2] for m in matched[:2]]
                    pending_batch.append((k, rid, picked))
                    if k == "t":
                        covered_t.add(rid)
                    else:
                        covered_p.add(rid)

        def _flush_p2(pending_batch: list):
            if not pending_batch:
                return
            t_items = [x for x in pending_batch if x[0] == "t"]
            p_items = [x for x in pending_batch if x[0] == "p"]
            ft, rt = insert_feature_photos(db, cur, t_items)
            fp, rp = insert_feature_photos(db, cur, p_items)
            stats["pass2_trails"] += ft
            stats["pass2_places"] += fp
            stats["pass2_rows"] += rt + rp
            pending_batch.clear()

        pending_batch: list[tuple[str, int, list[dict]]] = []
        # Apply any cached search results first
        for q in q_order:
            if q in search_cache:
                _apply_search_result(q, search_cache[q], pending_batch)
        _flush_p2(pending_batch)

        done_q = 0
        consec_none = 0
        cache_lines = []
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = [ex.submit(_search_one, q) for q in q_todo]
            for fut in as_completed(futs):
                q, cands = fut.result()
                done_q += 1
                if cands is not None:
                    consec_none = 0
                    search_cache[q] = cands
                    cache_lines.append(json.dumps({"q": q, "c": cands}))
                    _apply_search_result(q, cands, pending_batch)
                else:
                    consec_none += 1

                if len(cache_lines) >= 25 or done_q == len(q_todo):
                    if cache_lines:
                        with open(SEARCH_CACHE_PATH, "a") as sf:
                            for ln in cache_lines:
                                sf.write(ln + "\n")
                        cache_lines.clear()

                if len(pending_batch) >= 25 or done_q == len(q_todo):
                    _flush_p2(pending_batch)

                if done_q % 50 == 0 or done_q == len(q_todo):
                    print(
                        f"    [P2B] {done_q}/{len(q_todo)} queries | +t={stats['pass2_trails']} +p={stats['pass2_places']} (+{stats['pass2_rows']} rows) | reqs={client.req_count} 429s={client.err_429} gap={client.min_gap:.2f}s consec_err={consec_none}",
                        flush=True,
                    )
                if consec_none >= 30:
                    print(f"    [P2B] Stopping early: {consec_none} consecutive CirrusSearch errors/timeouts. Proceeding to Pass 3.", flush=True)
                    _flush_p2(pending_batch)
                    if cache_lines:
                        with open(SEARCH_CACHE_PATH, "a") as sf:
                            for ln in cache_lines:
                                sf.write(ln + "\n")
                        cache_lines.clear()
                    ex.shutdown(wait=False, cancel_futures=True)
                    break

    t_p2, _, p_p2, _ = print_coverage(cur, "AFTER PASS 2")

    # ------------------------------------------------------------------
    # PASS 3A: Inherit verified CC/PD India place photos within 2.5 km
    #          onto still-missing India trails
    # ------------------------------------------------------------------
    print("\n--- PASS 3A: Inherit nearby India place photos (2.5 km) ---", flush=True)
    cur.execute("""
        WITH ranked AS (
            SELECT
                t.id AS tid,
                pp.thumb,
                pp.page,
                pp.title,
                pp.author,
                pp.license,
                pp.source,
                row_number() OVER (
                    PARTITION BY t.id
                    ORDER BY st_distance(pl.geom, t.geom), pp.rank, pp.id
                ) AS rn
            FROM public.trails t
            JOIN public.places pl
              ON pl.country = 'India'
             AND st_dwithin(pl.geom, t.geom, 0.0225)
            JOIN public.photos pp
              ON pp.kind = 'p'
             AND pp.ref_id = pl.id
            WHERE t.country = 'India'
              AND NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind = 't' AND e.ref_id = t.id)
              AND pp.license ~* '\\y(cc0|cc[- ]by|public domain|pd)\\y'
              AND pp.license !~* '(\\y(nc|nd)\\y|non[- ]?commercial|no[- ]?deriv|all rights reserved|fair use)'
              AND NOT EXISTS (SELECT 1 FROM public.photos_rejected r WHERE r.page IS NOT NULL AND r.page = pp.page)
        )
        SELECT tid, rn, thumb, page, title, author, license, source
        FROM ranked
        WHERE rn <= 2
        ORDER BY tid, rn
    """)
    inh_by_t: dict[int, list[dict]] = defaultdict(list)
    for tid, rn, thumb, page, title, author, lic, src in cur.fetchall():
        inh_by_t[tid].append({
            "thumb": thumb,
            "page": page or "",
            "title": (title or "")[:120],
            "author": (author or "Wikimedia Commons contributor")[:80],
            "license": (lic or "")[:80],
            "source": src or "Wikimedia Commons",
        })
    inh_batch = [("t", tid, phs) for tid, phs in inh_by_t.items()]
    f3a, r3a = insert_feature_photos(db, cur, inh_batch)
    stats["pass3a_trails"] = f3a
    stats["pass3a_rows"] = r3a
    print(f"  [P3A done] +{f3a} trails (+{r3a} rows inserted)", flush=True)

    # ------------------------------------------------------------------
    # PASS 3B: Inherit free-licensed park photos onto still-missing trails
    #          inside those parks (strict CC0/CC-BY/CC-BY-SA/PD only, NO NC/ND!)
    # ------------------------------------------------------------------
    print("\n--- PASS 3B: Inherit free-licensed park photos ---", flush=True)
    cur.execute("""
        SELECT DISTINCT ON (t.id)
            t.id,
            pk.name,
            pk.photo_url,
            pk.photo_attr,
            coalesce(pk.wiki_url, ''),
            sc.orig_photo_url,
            coalesce(sc.inat_url, '')
        FROM public.trails t
        JOIN public.parks pk
          ON pk.country = 'India'
         AND pk.photo_url IS NOT NULL
         AND st_intersects(pk.geom, t.geom)
        LEFT JOIN public.species_catalog sc
          ON sc.local_photo = pk.photo_url
        WHERE t.country = 'India'
          AND NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind = 't' AND e.ref_id = t.id)
          AND pk.photo_attr ~* '\\y(cc0|cc[- ]by|public domain|pd)\\y'
          AND pk.photo_attr !~* '(\\y(nc|nd)\\y|non[- ]?commercial|no[- ]?deriv|all rights reserved|fair use)'
        ORDER BY t.id, pk.area_km2 ASC NULLS LAST
    """)
    park_batch = []
    for tid, pk_name, purl, pattr, pwiki, orig_url, inat_url in cur.fetchall():
        if not is_free_license(pattr):
            continue
        if purl.startswith("http"):
            thumb = purl.split("?")[0]
            page = pwiki
            src = "Wikimedia Commons" if "wikimedia.org" in purl else "Park Photo"
        elif orig_url and orig_url.startswith("http"):
            thumb = orig_url.split("?")[0]
            page = inat_url or pwiki
            src = "iNaturalist"
        else:
            continue
        # Extract license token & author cleanly from pattr
        m_lic = FREE_LIC_ALLOW.search(pattr or "")
        lic_str = m_lic.group(0).upper().replace("PUBLIC DOMAIN", "Public domain") if m_lic else "CC BY"
        author = re.sub(r"^\(c\)\s*", "", pattr or "", flags=re.I)
        author = author.split(",")[0].strip()[:80] or "Contributor"
        if page and page in rejected_pages:
            continue
        park_batch.append(("t", tid, [{
            "thumb": thumb,
            "page": page,
            "title": (pk_name or "Protected Area")[:120],
            "author": author,
            "license": lic_str,
            "source": src,
        }]))

    f3b, r3b = insert_feature_photos(db, cur, park_batch)
    stats["pass3b_trails"] = f3b
    stats["pass3b_rows"] = r3b
    print(f"  [P3B done] +{f3b} trails (+{r3b} rows inserted)", flush=True)

    # ------------------------------------------------------------------
    # FINAL REPORT
    # ------------------------------------------------------------------
    t_end, t_tot, p_end, p_tot = print_coverage(cur, "FINAL")
    elapsed = time.time() - t0
    total_new_rows = stats["pass1_rows"] + stats["pass2_rows"] + stats["pass3a_rows"] + stats["pass3b_rows"]
    print("\n=== SUMMARY ===", flush=True)
    print(f"Elapsed: {elapsed:.1f}s | Total API reqs: {client.req_count} | 429s: {client.err_429} | Final gap: {client.min_gap:.2f}s", flush=True)
    print(f"India Trails: {t_start:,} -> {t_end:,} / {t_tot:,} ({100.0*t_end/t_tot:.2f}%, net +{t_end-t_start:,})", flush=True)
    print(f"India Places: {p_start:,} -> {p_end:,} / {p_tot:,} ({100.0*p_end/p_tot:.2f}%, net +{p_end-p_start:,})", flush=True)
    print(f"New rows inserted: total={total_new_rows:,}", flush=True)
    print(f"  Pass 1 (Geosearch):     +{stats['pass1_rows']:,} rows (+{stats['pass1_trails']:,} trails, +{stats['pass1_places']:,} places)", flush=True)
    print(f"  Pass 2 (Title Search):  +{stats['pass2_rows']:,} rows (+{stats['pass2_trails']:,} trails, +{stats['pass2_places']:,} places)", flush=True)
    print(f"  Pass 3A (Place 2.5km):  +{stats['pass3a_rows']:,} rows (+{stats['pass3a_trails']:,} trails)", flush=True)
    print(f"  Pass 3B (Park photo):   +{stats['pass3b_rows']:,} rows (+{stats['pass3b_trails']:,} trails)", flush=True)

    cur.close()
    db.close()


if __name__ == "__main__":
    main()
