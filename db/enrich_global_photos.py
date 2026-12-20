#!/usr/bin/env python3
"""
Global Trail & Peak Photo Harvester (4-pass, strictly CC0 / CC-BY / CC-BY-SA / Public Domain).

Safety & isolation guarantees:
  - Always runs `SET max_parallel_workers_per_gather = 0;` + commit on every DB connection.
  - Commits immediately after every read fetchall() BEFORE any HTTP loop (zero idle-in-tx locks).
  - Modifies ONLY `public.photos` using idempotent inserts:
      WHERE NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind=%s AND e.ref_id=%s AND e.thumb=%s)
  - Never touches trails, places, parks, w6_* temp tables, SQL files, Docker, web files, or git.
  - Respects `public.photos_rejected` (read-only).
  - STRICT license filter (ZERO NC/ND/non-commercial/no-deriv/fair-use/copyrighted/restricted/FAL/unknown).
  - Separate persistent cache under `db/data/photos_global/` (read-only reuse of `db/data/photos/info.json`).

4-pass pipeline:
  Pass 0: Instant local SQL proximity propagation (country-by-country):
            - Verified CC/PD Commons kind='p' -> uncovered named trails (kind='t') within 3 km (rank=1).
            - Verified CC/PD Commons kind='t' -> uncovered prominent places (kind='p') within 2 km (rank=1).
  Pass 1: Batched Wikipedia `pageimages` (50 titles/req) -> batched Commons `imageinfo` (50 files/req)
          for all uncovered named trails & prominent places with wiki_title. Commit every 500 rows.
  Pass 2: Dense hub-ranked 0.04° (~4.4 km) / 5 km Commons `list=geosearch` (gslimit=25, gsradius=5000)
          across top --max-cells cells (default 12000), batched `imageinfo` (50/req), up to 2 best
          verified landscape photos per uncovered entity within 5 km. Commit & flush cache every 200 cells.
  Pass 3: Final SQL proximity propagation (2.5 km) country-by-country cascading verified CC/PD
          Commons photos onto remaining uncovered named trails & prominent places.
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
OLD_INFO_PATH = os.path.join(HERE, "data", "photos", "info.json")
CACHE_DIR = os.path.join(HERE, "data", "photos_global")
os.makedirs(CACHE_DIR, exist_ok=True)

WIKI_PI_CACHE_PATH = os.path.join(CACHE_DIR, "wiki_pageimages.json")
IMG_INFO_CACHE_PATH = os.path.join(CACHE_DIR, "imageinfo.json")
GEO_CACHE_PATH = os.path.join(CACHE_DIR, "geosearch_done.jsonl")

ENV_PATH = os.path.join(HERE, ".env")
PW = dict(l.strip().split("=", 1) for l in open(ENV_PATH) if "=" in l)["POSTGRES_PASSWORD"]
DB_KW = dict(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)

UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; global-photo-harvester)"
WIKI_API = "https://en.wikipedia.org/w/api.php"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"

PROMINENT_KINDS = (
    "peak",
    "peak / hike",
    "volcano",
    "pass",
    "saddle",
    "glacier",
    "waterfall",
    "viewpoint",
    "ridge",
)

ALLOWED_MIMES = {"image/jpeg", "image/webp", "image/png"}
EXT_OK_RE = re.compile(r"\.(jpe?g|png|webp)$", re.I)

# Strict CC0 / Public domain / PD-* / CC BY * / CC BY-SA * filter — ZERO NC/ND/non-free.
FREE_LIC_ALLOW = re.compile(
    r"^(?:"
    r"CC0(?:\s+1\.0(?:\s+Universal)?)?|"
    r"Public\s+domain|"
    r"PD(?:[-_ ][a-z0-9._-]+)*|"
    r"CC[- ]BY(?:[- ]SA)?(?:[- ]\d(?:\.\d)?)?(?:\s+(?:[a-z]{2,4}|Unported|International|Generic|IGO|ported))?"
    r")$",
    re.I,
)
FREE_LIC_DENY = re.compile(
    r"(?:^|[^a-z])(?:nc|nd)(?:$|[^a-z])|"
    r"non[- ]?commercial|no[- ]?deriv|"
    r"fair[- ]?use|copyrighted|restricted|"
    r"all rights reserved|unknown|permission|gfdl|"
    r"(?:^|[^a-z])fal(?:$|[^a-z])",
    re.I,
)

# SQL-side mirror of the strict license filter for Pass 0 / Pass 3 propagation.
SQL_LIC_ALLOW = (
    r"^(CC0(\s+1\.0(\s+Universal)?)?|Public\s+domain|PD([-_ ][a-z0-9._-]+)*|"
    r"CC[- ]BY([- ]SA)?([- ]\d(\.\d)?)?(\s+([a-z]{2,4}|Unported|International|Generic|IGO|ported))?)$"
)
SQL_LIC_DENY = (
    r"((^|[^a-z])(nc|nd)([^a-z]|$)|non[- ]?commercial|no[- ]?deriv|fair[- ]?use|"
    r"copyrighted|restricted|all rights reserved|unknown|permission|gfdl|(^|[^a-z])fal([^a-z]|$))"
)

# Reject non-scenic / junk / non-photo / map / logo / sign / portrait / document files.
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
    r"newspapers?|magazines?|covers?|manuscripts?|tables?|elevation[ _-]?profile|"
    r"infographics?|route[ _-]?map|topo[ _-]?map|heatmap|svg|gif|pdf|djvu|tiff?|ogv|webm|mp4|"
    r"airports?|aircraft|airplanes?|airliners?|boeing|airbus|helicopters?|funeral|autograph"
    r")(?![a-z])",
    re.I,
)
TAG_RE = re.compile(r"<[^>]+>")


def db_connect():
    conn = psycopg2.connect(**DB_KW)
    with conn.cursor() as cur:
        cur.execute("SET max_parallel_workers_per_gather = 0;")
    conn.commit()
    return conn


def is_free_license(lic: str | None) -> bool:
    s = (lic or "").strip()
    if not s:
        return False
    return bool(FREE_LIC_ALLOW.match(s) and not FREE_LIC_DENY.search(s))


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
    # Reject width < 500, height < 300, or extreme portrait ratios (w < h * 0.7).
    return w >= 500 and h >= 300 and w >= h * 0.7


def landscape_pref(ratio: float | None) -> int:
    if ratio is None:
        return 1
    return 0 if 1.1 <= ratio <= 2.2 else 1


def norm_file_key(title: str) -> str:
    t = (title or "").strip()
    if not t.lower().startswith("file:"):
        t = "File:" + t
    return t.replace("_", " ").strip()


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    coslat = math.cos(math.radians((lat1 + lat2) * 0.5))
    return math.hypot((lat2 - lat1) * 111.0, (lon2 - lon1) * 111.0 * coslat)


def parse_imageinfo_page(pg: dict, rejected_pages: set[str]) -> dict | None:
    title = pg.get("title", "")
    if not title or is_bad_title(title):
        return None
    if pg.get("missing") is not None:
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
    lic = html.unescape(TAG_RE.sub("", (em.get("LicenseShortName") or {}).get("value") or "")).strip()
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
        "license": lic[:80],
        "w": w,
        "h": h,
        "ratio": round(w / h, 3) if h else 1.5,
        "source": "Wikimedia Commons",
    }


class RateLimitedClient:
    """Thread-safe polite MediaWiki API client with adaptive 429/maxlag backoff."""

    def __init__(self, api_url: str, min_gap: float = 0.20):
        self.api_url = api_url
        self.base_gap = min_gap
        self.min_gap = min_gap
        self._lock = threading.Lock()
        self._next_ts = 0.0
        self.req_count = 0
        self.err_429 = 0
        self.err_other = 0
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

    def _note_cirrus_busy(self, wait_s: float):
        with self._lock:
            self.err_429 += 1
            self._consec_ok = 0
            if self.min_gap < 0.35:
                self.min_gap = 0.35
            elif self.min_gap < 0.50:
                self.min_gap = 0.50
            target = time.monotonic() + wait_s
            if target > self._next_ts:
                self._next_ts = target
            if self.err_429 <= 5 or self.err_429 % 25 == 0:
                print(
                    f"    [cirrus-busy] #{self.err_429}: wait={wait_s:.1f}s gap={self.min_gap:.2f}s",
                    flush=True,
                )

    def _note_429(self, retry_after: float):
        with self._lock:
            self.err_429 += 1
            self._consec_ok = 0
            if self.min_gap < 0.35:
                self.min_gap = 0.35
            elif self.min_gap < 0.60:
                self.min_gap = 0.60
            elif self.min_gap < 1.00:
                self.min_gap = 1.00
            else:
                self.min_gap = min(2.0, self.min_gap + 0.20)
            target = time.monotonic() + retry_after
            if target > self._next_ts:
                self._next_ts = target
            if self.err_429 <= 5 or self.err_429 % 10 == 0:
                print(
                    f"    [rate-limit] 429/maxlag #{self.err_429}: wait={retry_after:.1f}s gap={self.min_gap:.2f}s",
                    flush=True,
                )

    def _note_ok(self):
        with self._lock:
            self._consec_ok += 1
            if self._consec_ok >= 150 and self.min_gap > self.base_gap:
                self.min_gap = max(self.base_gap, round(self.min_gap * 0.85, 3))
                self._consec_ok = 0

    def query(self, params: dict, retries: int = 5, use_post: bool = False) -> dict | None:
        base = {"action": "query", "format": "json", "maxlag": 15}
        base.update(params)
        encoded = urllib.parse.urlencode(base)
        for attempt in range(retries):
            self._wait_slot()
            if use_post or len(encoded) > 5500:
                req = urllib.request.Request(
                    self.api_url,
                    data=encoded.encode("utf-8"),
                    headers={"User-Agent": UA, "Content-Type": "application/x-www-form-urlencoded"},
                )
            else:
                req = urllib.request.Request(self.api_url + "?" + encoded, headers={"User-Agent": UA})
            try:
                with urllib.request.urlopen(req, timeout=25) as resp:
                    data = json.load(resp)
                if "error" in data:
                    code = (data["error"].get("code") or "").lower()
                    if "cirrussearch" in code or code in ("too-busy", "busy"):
                        self._note_cirrus_busy(min(6.0, 1.5 + attempt * 1.5))
                        continue
                    if any(tok in code for tok in ("maxlag", "ratelimit", "timeout")):
                        self._note_429(min(20.0, 4.0 + attempt * 4.0))
                        continue
                    self.err_other += 1
                    if self.err_other <= 5 or self.err_other % 25 == 0:
                        print(f"    [api-err] {code}: {data['error'].get('info','')[:100]}", flush=True)
                    return None
                self._note_ok()
                return data
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    ra = e.headers.get("Retry-After")
                    try:
                        wait = float(ra) if ra else 8.0 + attempt * 6.0
                    except ValueError:
                        wait = 8.0 + attempt * 6.0
                    wait = min(45.0, max(3.0, wait))
                    self._note_429(wait)
                    continue
                if e.code in (500, 502, 503, 504):
                    self._note_429(min(25.0, 4.0 + attempt * 4.0))
                    continue
                self.err_other += 1
                if self.err_other <= 5 or self.err_other % 25 == 0:
                    print(f"    [http-err] {e.code} (len={len(encoded)})", flush=True)
                return None
            except Exception as exc:
                self.err_other += 1
                if self.err_other <= 5 or self.err_other % 25 == 0:
                    print(f"    [net-err] {type(exc).__name__}: {exc}", flush=True)
                time.sleep(2.0 + attempt * 2.0)
        return None


def atomic_json_save(path: str, obj: dict):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, separators=(",", ":"))
    os.replace(tmp, path)


def load_json_dict(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    try:
        with open(path) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception as exc:
        print(f"[warn] could not read {path}: {exc}", flush=True)
        return {}


def load_rejected_pages(conn) -> set[str]:
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('public.photos_rejected')")
        if not cur.fetchone()[0]:
            conn.commit()
            return set()
        cur.execute("SELECT page FROM public.photos_rejected WHERE page IS NOT NULL AND page <> ''")
        rej = {r[0] for r in cur.fetchall()}
    conn.commit()
    return rej


def load_old_info_readonly(rejected_pages: set[str]) -> dict[str, dict | None]:
    """Read-only reuse of db/data/photos/info.json (strictly re-filtered)."""
    out: dict[str, dict | None] = {}
    if not os.path.exists(OLD_INFO_PATH):
        return out
    try:
        raw = json.load(open(OLD_INFO_PATH))
    except Exception as exc:
        print(f"[warn] could not read {OLD_INFO_PATH}: {exc}", flush=True)
        return out
    for t, v in raw.items():
        k = norm_file_key(t)
        if not v:
            out[k] = None
            continue
        lic = (v.get("license") or "").strip()
        page = (v.get("page") or "").strip()
        thumb = (v.get("thumb") or "").split("?")[0].strip()
        if is_bad_title(k) or not is_free_license(lic) or not thumb.startswith("http"):
            continue
        if page and page in rejected_pages:
            out[k] = None
            continue
        out[k] = {
            "thumb": thumb,
            "page": page,
            "title": clean_title(k),
            "author": clean_author(v.get("author")),
            "license": lic[:80],
            "ratio": None,
            "source": "Wikimedia Commons",
        }
    return out


def country_filter_sql(alias: str, include: list[str] | None, exclude: list[str] | None) -> tuple[str, list]:
    clauses = []
    params: list = []
    if include:
        clauses.append(f"{alias}.country = ANY(%s)")
        params.append(include)
    if exclude:
        clauses.append(f"coalesce({alias}.country, '') <> ALL(%s)")
        params.append(exclude)
    return (" AND ".join(clauses) if clauses else "TRUE"), params


def get_target_countries(conn, include: list[str] | None, exclude: list[str] | None) -> list[str]:
    cf_t, pt = country_filter_sql("t", include, exclude)
    cf_p, pp = country_filter_sql("p", include, exclude)
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT DISTINCT country FROM (
                SELECT t.country FROM public.trails t WHERE t.country IS NOT NULL AND {cf_t}
                UNION
                SELECT p.country FROM public.places p WHERE p.country IS NOT NULL AND {cf_p}
            ) s
            ORDER BY 1
            """,
            pt + pp,
        )
        rows = [r[0] for r in cur.fetchall()]
    conn.commit()
    return rows


def print_coverage(conn, include: list[str] | None, exclude: list[str] | None, label: str) -> dict:
    cf_t, pt = country_filter_sql("t", include, exclude)
    cf_p, pp = country_filter_sql("pl", include, exclude)
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT count(*),
                   count(*) FILTER (WHERE t.named),
                   count(*) FILTER (WHERE EXISTS (SELECT 1 FROM public.photos ph WHERE ph.kind='t' AND ph.ref_id=t.id)),
                   count(*) FILTER (WHERE t.named AND EXISTS (SELECT 1 FROM public.photos ph WHERE ph.kind='t' AND ph.ref_id=t.id))
            FROM public.trails t
            WHERE {cf_t}
            """,
            pt,
        )
        t_tot, t_named, t_cov, t_named_cov = cur.fetchone()
        cur.execute(
            f"""
            SELECT count(*),
                   count(*) FILTER (WHERE pl.kind = ANY(%s)),
                   count(*) FILTER (WHERE EXISTS (SELECT 1 FROM public.photos ph WHERE ph.kind='p' AND ph.ref_id=pl.id)),
                   count(*) FILTER (WHERE pl.kind = ANY(%s) AND EXISTS (SELECT 1 FROM public.photos ph WHERE ph.kind='p' AND ph.ref_id=pl.id))
            FROM public.places pl
            WHERE {cf_p}
            """,
            [list(PROMINENT_KINDS), list(PROMINENT_KINDS)] + pp,
        )
        p_tot, p_prom, p_cov, p_prom_cov = cur.fetchone()
        cur.execute("SELECT count(*), count(*) FILTER (WHERE kind='t'), count(*) FILTER (WHERE kind='p') FROM public.photos")
        ph_tot, ph_t, ph_p = cur.fetchone()
    conn.commit()

    def pct(a, b):
        return (100.0 * a / b) if b else 0.0

    print(
        f"[{label}] trails: {t_cov:,}/{t_tot:,} ({pct(t_cov, t_tot):.2f}%) | "
        f"named trails: {t_named_cov:,}/{t_named:,} ({pct(t_named_cov, t_named):.2f}%) | "
        f"places: {p_cov:,}/{p_tot:,} ({pct(p_cov, p_tot):.2f}%) | "
        f"prom peaks/places: {p_prom_cov:,}/{p_prom:,} ({pct(p_prom_cov, p_prom):.2f}%) | "
        f"photos rows: {ph_tot:,} (t={ph_t:,}, p={ph_p:,})",
        flush=True,
    )
    return {
        "t_tot": t_tot, "t_named": t_named, "t_cov": t_cov, "t_named_cov": t_named_cov,
        "p_tot": p_tot, "p_prom": p_prom, "p_cov": p_cov, "p_prom_cov": p_prom_cov,
        "ph_tot": ph_tot, "ph_t": ph_t, "ph_p": ph_p,
    }


def insert_photo_rows(conn, rows: list[tuple], chunk_size: int = 500) -> int:
    """Idempotently insert rows into public.photos ONLY.
    Each tuple: (kind, ref_id, rank, thumb, page, title, author, license, source).
    Deduplicates (kind, ref_id, thumb) within the batch before inserting.
    """
    if not rows:
        return 0
    seen = set()
    clean = []
    for r in rows:
        kind, ref_id, rank, thumb, page, title, author, lic, source = r
        if not thumb or not is_free_license(lic):
            continue
        sig = (kind, int(ref_id), thumb)
        if sig in seen:
            continue
        seen.add(sig)
        clean.append((kind, int(ref_id), int(rank), thumb, page or "", title[:120], author[:80], lic[:80], source))
    if not clean:
        return 0
    inserted = 0
    sql = """
        INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
        SELECT v.kind, v.ref_id::int, v.rank::int, v.thumb, v.page, v.title, v.author, v.license, v.source
        FROM (VALUES %s) AS v(kind, ref_id, rank, thumb, page, title, author, license, source)
        WHERE NOT EXISTS (
            SELECT 1 FROM public.photos e
            WHERE e.kind = v.kind AND e.ref_id = v.ref_id::int AND e.thumb = v.thumb
        )
    """
    with conn.cursor() as cur:
        for i in range(0, len(clean), chunk_size):
            batch = clean[i : i + chunk_size]
            execute_values(cur, sql, batch, page_size=chunk_size)
            inserted += cur.rowcount
            conn.commit()
    return inserted


def batch_fetch_wiki_pageimages(
    client: RateLimitedClient,
    titles: list[str],
    cache: dict[str, str | None],
    workers: int = 2,
) -> int:
    todo = sorted({t for t in titles if t and t not in cache})
    if not todo:
        return 0
    batches = [todo[i : i + 50] for i in range(0, len(todo), 50)]
    print(f"  [Pass 1 wiki] Fetching pageimages for {len(todo):,} unique titles ({len(batches)} batches)...", flush=True)
    done = 0
    found = 0

    def _work(batch: list[str]):
        d = client.query({
            "redirects": "1",
            "prop": "pageimages",
            "piprop": "original|thumbnail|name",
            "pithumbsize": 800,
            "titles": "|".join(batch),
        })
        if d is None:
            return batch, None
        q = d.get("query") or {}
        norm = {}
        for x in q.get("normalized") or []:
            norm.setdefault(x["to"], []).append(x["from"])
        redir = {}
        for x in q.get("redirects") or []:
            redir.setdefault(x["to"], []).append(x["from"])

        def _aliases(title: str) -> set[str]:
            seen = {title}
            stack = [title]
            while stack:
                cur_t = stack.pop()
                for src in redir.get(cur_t, []) + norm.get(cur_t, []):
                    if src not in seen:
                        seen.add(src)
                        stack.append(src)
            return seen

        res = {t: None for t in batch}
        for pg in (q.get("pages") or {}).values():
            pg_title = pg.get("title") or ""
            fname = pg.get("pageimage") or ""
            if not fname:
                # Fallback only if pageimage missing
                for k in ("original", "thumbnail"):
                    src_url = (pg.get(k) or {}).get("source") or ""
                    if "/wikipedia/commons/" in src_url:
                        tail = src_url.split("/")[-1]
                        tail = re.sub(r"^\d+px-", "", tail)
                        fname = urllib.parse.unquote(tail)
                        break
            val = norm_file_key(fname) if fname else None
            if val and is_bad_title(val):
                val = None
            for alias in _aliases(pg_title):
                if alias in res:
                    res[alias] = val
        return batch, res

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(_work, b) for b in batches]
        for fut in as_completed(futs):
            _, res = fut.result()
            done += 1
            if res is not None:
                for k, v in res.items():
                    cache[k] = v
                    if v:
                        found += 1
            if done % 20 == 0 or done == len(batches):
                print(
                    f"    [Pass 1 wiki] {done}/{len(batches)} batches | hits={found:,} | "
                    f"reqs={client.req_count} 429s={client.err_429} gap={client.min_gap:.2f}s",
                    flush=True,
                )
    atomic_json_save(WIKI_PI_CACHE_PATH, cache)
    return found


def batch_fetch_commons_imageinfo(
    client: RateLimitedClient,
    titles: list[str],
    img_cache: dict[str, dict | None],
    old_info: dict[str, dict | None],
    rejected_pages: set[str],
    workers: int = 3,
    label: str = "imageinfo",
    save_after: bool = True,
) -> int:
    """Batch-verify File: titles against Commons imageinfo (50/req) with strict no-NC/ND filter."""
    needed = []
    seen = set()
    for raw in titles:
        k = norm_file_key(raw)
        if not k or k in seen or is_bad_title(k):
            continue
        seen.add(k)
        if k in img_cache:
            continue
        if k in old_info:
            img_cache[k] = old_info[k]
            continue
        needed.append(k)
    if not needed:
        return 0
    batches = [needed[i : i + 50] for i in range(0, len(needed), 50)]
    if len(batches) >= 10 or label.startswith("Pass 1"):
        print(f"  [{label}] Verifying {len(needed):,} unique files ({len(batches)} batches)...", flush=True)
    verified = 0
    done = 0

    def _work(batch: list[str]):
        d = client.query(
            {
                "titles": "|".join(batch),
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "iiurlwidth": 800,
                "iiextmetadatafilter": "Artist|LicenseShortName",
            },
            use_post=True,
        )
        if d is None:
            return None
        q = d.get("query") or {}
        norm = {}
        for x in q.get("normalized") or []:
            norm.setdefault(norm_file_key(x["to"]), []).append(norm_file_key(x["from"]))
        res = {t: None for t in batch}
        for pg in (q.get("pages") or {}).values():
            pg_k = norm_file_key(pg.get("title") or "")
            parsed = parse_imageinfo_page(pg, rejected_pages)
            res[pg_k] = parsed
            for orig in norm.get(pg_k, []):
                res[orig] = parsed
        return res

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(_work, b) for b in batches]
        for fut in as_completed(futs):
            res = fut.result()
            done += 1
            if res is not None:
                for k, v in res.items():
                    img_cache[k] = v
                    if v:
                        verified += 1
            if done % 30 == 0 or done == len(batches):
                print(
                    f"    [{label}] {done}/{len(batches)} batches | verified={verified:,} | "
                    f"reqs={client.req_count} 429s={client.err_429} errs={client.err_other} gap={client.min_gap:.2f}s",
                    flush=True,
                )
    if save_after:
        atomic_json_save(IMG_INFO_CACHE_PATH, img_cache)
    return verified


def pass_0_sql_propagation(conn, countries: list[str]) -> tuple[int, int]:
    """Pass 0: country-by-country SQL proximity propagation.
    - kind='p' verified CC/PD Commons -> uncovered named trails (kind='t') within 3 km (rank=1).
    - kind='t' verified CC/PD Commons -> uncovered prominent places (kind='p') within 2 km (rank=1).
    """
    t0 = time.time()
    ins_t = 0
    ins_p = 0
    prom_list = list(PROMINENT_KINDS)
    has_rej = False
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('public.photos_rejected')")
        has_rej = bool(cur.fetchone()[0])
    conn.commit()
    rej_clause = "AND NOT EXISTS (SELECT 1 FROM public.photos_rejected r WHERE r.page = ph.page)" if has_rej else ""

    print(f"\n=== PASS 0: SQL Proximity Propagation ({len(countries)} countries) ===", flush=True)
    for idx, country in enumerate(countries, 1):
        with conn.cursor() as cur:
            # 1) Verified CC/PD place photos -> uncovered named trails within 3 km
            cur.execute(
                f"""
                WITH src AS MATERIALIZED (
                    SELECT p.id, p.geom, st_y(p.geom) AS lat,
                           ph.thumb, ph.page, ph.title, ph.author, ph.license, ph.rank,
                           LEAST(0.5, 0.0271 / GREATEST(0.12, cos(radians(st_y(p.geom))))) AS ddeg
                    FROM public.places p
                    JOIN public.photos ph ON ph.kind = 'p' AND ph.ref_id = p.id
                    WHERE p.country = %s
                      AND ph.source = 'Wikimedia Commons'
                      AND ph.thumb IS NOT NULL AND ph.thumb <> ''
                      AND ph.license IS NOT NULL
                      AND ph.license ~* %s
                      AND ph.license !~* %s
                      {rej_clause}
                ),
                matches AS (
                    SELECT DISTINCT ON (t.id)
                           t.id AS ref_id, src.thumb, src.page, src.title, src.author, src.license
                    FROM src
                    JOIN public.trails t
                      ON t.country = %s
                     AND t.named
                     AND t.geom && ST_Expand(src.geom, src.ddeg)
                     AND NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind = 't' AND e.ref_id = t.id)
                     AND ST_DistanceSphere(src.geom, ST_ClosestPoint(t.geom, src.geom)) <= 3000
                    ORDER BY t.id,
                             ST_DistanceSphere(src.geom, ST_ClosestPoint(t.geom, src.geom)) ASC,
                             src.rank ASC
                )
                INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                SELECT 't', m.ref_id, 1, m.thumb, m.page, m.title, m.author, m.license, 'Wikimedia Commons'
                FROM matches m
                WHERE NOT EXISTS (
                    SELECT 1 FROM public.photos e
                    WHERE e.kind = 't' AND e.ref_id = m.ref_id AND e.thumb = m.thumb
                )
                """,
                (country, SQL_LIC_ALLOW, SQL_LIC_DENY, country),
            )
            dt = cur.rowcount
            conn.commit()

            # 2) Verified CC/PD trail photos (anchored at ST_PointOnSurface) -> uncovered prominent places within 2 km
            cur.execute(
                f"""
                WITH src AS MATERIALIZED (
                    SELECT t.id, ST_PointOnSurface(t.geom) AS pt,
                           ph.thumb, ph.page, ph.title, ph.author, ph.license, ph.rank
                    FROM public.trails t
                    JOIN public.photos ph ON ph.kind = 't' AND ph.ref_id = t.id
                    WHERE t.country = %s
                      AND ph.source = 'Wikimedia Commons'
                      AND ph.thumb IS NOT NULL AND ph.thumb <> ''
                      AND ph.license IS NOT NULL
                      AND ph.license ~* %s
                      AND ph.license !~* %s
                      {rej_clause}
                ),
                matches AS (
                    SELECT DISTINCT ON (p.id)
                           p.id AS ref_id, src.thumb, src.page, src.title, src.author, src.license
                    FROM src
                    JOIN public.places p
                      ON p.country = %s
                     AND p.kind = ANY(%s)
                     AND p.geom && ST_Expand(src.pt, LEAST(0.5, 0.0181 / GREATEST(0.12, cos(radians(st_y(src.pt))))))
                     AND NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind = 'p' AND e.ref_id = p.id)
                     AND ST_DistanceSphere(src.pt, p.geom) <= 2000
                    ORDER BY p.id, ST_DistanceSphere(src.pt, p.geom) ASC, src.rank ASC
                )
                INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                SELECT 'p', m.ref_id, 1, m.thumb, m.page, m.title, m.author, m.license, 'Wikimedia Commons'
                FROM matches m
                WHERE NOT EXISTS (
                    SELECT 1 FROM public.photos e
                    WHERE e.kind = 'p' AND e.ref_id = m.ref_id AND e.thumb = m.thumb
                )
                """,
                (country, SQL_LIC_ALLOW, SQL_LIC_DENY, country, prom_list),
            )
            dp = cur.rowcount
            conn.commit()

        ins_t += dt
        ins_p += dp
        if dt or dp or idx % 25 == 0:
            print(f"  [Pass 0] {idx}/{len(countries)} {country}: +t={dt:,} +p={dp:,}", flush=True)

    print(
        f"[Pass 0 DONE] +{ins_t:,} trail photos, +{ins_p:,} place photos (total +{ins_t+ins_p:,}) in {time.time()-t0:.1f}s",
        flush=True,
    )
    return ins_t, ins_p


def pass_1_wiki_pageimages(
    conn,
    include: list[str] | None,
    exclude: list[str] | None,
    old_info: dict[str, dict | None],
    img_cache: dict[str, dict | None],
    rejected_pages: set[str],
    gap: float,
) -> tuple[int, int]:
    """Pass 1: Batched Wikipedia pageimages (50/req) -> Commons imageinfo verify (50/req)."""
    t0 = time.time()
    print("\n=== PASS 1: Batched Wikipedia pageimages -> Commons Licence Verify ===", flush=True)
    cf_t, pt = country_filter_sql("t", include, exclude)
    cf_p, pp = country_filter_sql("pl", include, exclude)
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT t.id, t.wiki_title
            FROM public.trails t
            WHERE t.named
              AND t.wiki_title IS NOT NULL AND t.wiki_title <> ''
              AND {cf_t}
              AND NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind = 't' AND e.ref_id = t.id)
            """,
            pt,
        )
        t_targets = cur.fetchall()
        cur.execute(
            f"""
            SELECT pl.id, pl.wiki_title
            FROM public.places pl
            WHERE pl.kind = ANY(%s)
              AND pl.wiki_title IS NOT NULL AND pl.wiki_title <> ''
              AND {cf_p}
              AND NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind = 'p' AND e.ref_id = pl.id)
            """,
            [list(PROMINENT_KINDS)] + pp,
        )
        p_targets = cur.fetchall()
    conn.commit()

    unique_titles = sorted({wt for _, wt in t_targets} | {wt for _, wt in p_targets})
    print(
        f"  [Pass 1] Targets: {len(t_targets):,} trails, {len(p_targets):,} prominent places | "
        f"{len(unique_titles):,} unique wiki_titles",
        flush=True,
    )
    if not unique_titles:
        return 0, 0

    wiki_cache = load_json_dict(WIKI_PI_CACHE_PATH)
    wiki_client = RateLimitedClient(WIKI_API, min_gap=gap)
    batch_fetch_wiki_pageimages(wiki_client, unique_titles, wiki_cache, workers=2)

    cand_files = sorted({wiki_cache.get(wt) for wt in unique_titles if wiki_cache.get(wt)})
    print(f"  [Pass 1] Candidate non-bad pageimage files: {len(cand_files):,}", flush=True)
    commons_client = RateLimitedClient(COMMONS_API, min_gap=gap)
    batch_fetch_commons_imageinfo(
        commons_client, cand_files, img_cache, old_info, rejected_pages, workers=3, label="Pass 1 commons", save_after=True
    )

    # Assemble rows and commit every 500
    t_rows = []
    for tid, wt in t_targets:
        fn = wiki_cache.get(wt)
        if not fn:
            continue
        rec = img_cache.get(norm_file_key(fn))
        if not rec:
            continue
        t_rows.append(("t", tid, 1, rec["thumb"], rec["page"], rec["title"], rec["author"], rec["license"], "Wikimedia Commons"))
    p_rows = []
    for pid, wt in p_targets:
        fn = wiki_cache.get(wt)
        if not fn:
            continue
        rec = img_cache.get(norm_file_key(fn))
        if not rec:
            continue
        p_rows.append(("p", pid, 1, rec["thumb"], rec["page"], rec["title"], rec["author"], rec["license"], "Wikimedia Commons"))

    ins_t = insert_photo_rows(conn, t_rows, chunk_size=500)
    ins_p = insert_photo_rows(conn, p_rows, chunk_size=500)
    print(
        f"[Pass 1 DONE] +{ins_t:,} trail photos, +{ins_p:,} place photos (total +{ins_t+ins_p:,}) in {time.time()-t0:.1f}s",
        flush=True,
    )
    return ins_t, ins_p


def load_geo_cache() -> dict[str, list[list]]:
    cache: dict[str, list[list]] = {}
    if not os.path.exists(GEO_CACHE_PATH):
        return cache
    with open(GEO_CACHE_PATH) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                cache[rec["k"]] = rec["p"]
            except Exception:
                continue
    return cache


def pass_2_geosearch(
    conn,
    include: list[str] | None,
    exclude: list[str] | None,
    old_info: dict[str, dict | None],
    img_cache: dict[str, dict | None],
    rejected_pages: set[str],
    max_cells: int,
    gap: float,
) -> tuple[int, int]:
    """Pass 2: Dense hub-ranked 0.04° / 5 km Commons geosearch (top max_cells cells)."""
    t0 = time.time()
    print(f"\n=== PASS 2: Dense Hub-Ranked 0.04° / 5 km Commons Geosearch (max_cells={max_cells:,}) ===", flush=True)
    cf_t, pt = country_filter_sql("t", include, exclude)
    cf_p, pp = country_filter_sql("pl", include, exclude)

    # Fetch all still-uncovered named trails + prominent places (commit immediately!)
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT t.id, st_y(st_pointonsurface(t.geom))::float, st_x(st_pointonsurface(t.geom))::float
            FROM public.trails t
            WHERE t.named
              AND t.geom IS NOT NULL
              AND {cf_t}
              AND NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind = 't' AND e.ref_id = t.id)
            """,
            pt,
        )
        uncov_t = cur.fetchall()
        cur.execute(
            f"""
            SELECT pl.id, st_y(pl.geom)::float, st_x(pl.geom)::float
            FROM public.places pl
            WHERE pl.kind = ANY(%s)
              AND pl.geom IS NOT NULL
              AND {cf_p}
              AND NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind = 'p' AND e.ref_id = pl.id)
            """,
            [list(PROMINENT_KINDS)] + pp,
        )
        uncov_p = cur.fetchall()
    conn.commit()

    print(
        f"  [Pass 2] Still uncovered: {len(uncov_t):,} named trails, {len(uncov_p):,} prominent places",
        flush=True,
    )
    if not uncov_t and not uncov_p:
        return 0, 0

    CELL_DEG = 0.04
    cells_ent: dict[tuple[int, int], list[tuple[str, int, float, float]]] = defaultdict(list)
    for tid, lat, lon in uncov_t:
        if lat is None or lon is None:
            continue
        cells_ent[(math.floor(lat / CELL_DEG), math.floor(lon / CELL_DEG))].append(("t", tid, lat, lon))
    for pid, lat, lon in uncov_p:
        if lat is None or lon is None:
            continue
        cells_ent[(math.floor(lat / CELL_DEG), math.floor(lon / CELL_DEG))].append(("p", pid, lat, lon))

    ranked = sorted(cells_ent.items(), key=lambda kv: len(kv[1]), reverse=True)
    total_cells = len(ranked)
    top_cells = [k for k, _ in ranked[:max_cells]]
    top_entity_cov = sum(len(v) for _, v in ranked[:max_cells])
    print(
        f"  [Pass 2] Total 0.04° cells: {total_cells:,} | Processing top {len(top_cells):,} cells "
        f"(direct entities inside={top_entity_cov:,}, max_cell_density={len(ranked[0][1]) if ranked else 0})",
        flush=True,
    )

    geo_cache = load_geo_cache()
    print(f"  [Pass 2] Loaded {len(geo_cache):,} cached geosearch cells from {GEO_CACHE_PATH}", flush=True)

    # Track already attached thumbs per entity so we attach up to 2 distinct photos max.
    entity_thumbs: dict[tuple[str, int], set[str]] = defaultdict(set)
    # Keep track of entities per cell so we only scan nearby cells for each chunk.
    # Separate rate limiters: geosearch hits CirrusSearch; imageinfo hits MariaDB directly.
    geo_client = RateLimitedClient(COMMONS_API, min_gap=gap)
    ii_client = RateLimitedClient(COMMONS_API, min_gap=max(0.15, gap))

    ins_t_total = 0
    ins_p_total = 0
    live_queries = 0
    cache_hits = 0
    chunk_size = 200

    def _fetch_cell(ckey: tuple[int, int]):
        cy, cx = ckey
        lat = (cy + 0.5) * CELL_DEG
        lon = (cx + 0.5) * CELL_DEG
        sk = f"{cy},{cx}"
        d = geo_client.query(
            {
                "list": "geosearch",
                "gscoord": f"{lat:.4f}|{lon:.4f}",
                "gsradius": 5000,
                "gslimit": 25,
                "gsnamespace": 6,
            },
            retries=4,
        )
        if d is None:
            return ckey, sk, None
        gs = (d.get("query") or {}).get("geosearch") or []
        pts = []
        for item in gs:
            t = item.get("title") or ""
            pla = item.get("lat")
            plo = item.get("lon")
            if not t or pla is None or plo is None or is_bad_title(t):
                continue
            pts.append([round(float(pla), 5), round(float(plo), 5), norm_file_key(t)])
        return ckey, sk, pts

    for start in range(0, len(top_cells), chunk_size):
        chunk = top_cells[start : start + chunk_size]
        chunk_results: dict[tuple[int, int], list[list]] = {}
        to_fetch = []
        for ck in chunk:
            sk = f"{ck[0]},{ck[1]}"
            if sk in geo_cache:
                chunk_results[ck] = geo_cache[sk]
                cache_hits += 1
            else:
                to_fetch.append(ck)

        new_geo_lines = []
        if to_fetch:
            fetched_in_chunk = 0
            with ThreadPoolExecutor(max_workers=2) as ex:
                futs = [ex.submit(_fetch_cell, ck) for ck in to_fetch]
                for fut in as_completed(futs):
                    ck, sk, pts = fut.result()
                    fetched_in_chunk += 1
                    if pts is not None:
                        geo_cache[sk] = pts
                        chunk_results[ck] = pts
                        new_geo_lines.append(json.dumps({"k": sk, "p": pts}))
                        live_queries += 1
                    if len(new_geo_lines) >= 50:
                        with open(GEO_CACHE_PATH, "a") as gf:
                            for ln in new_geo_lines:
                                gf.write(ln + "\n")
                        new_geo_lines.clear()
                    if fetched_in_chunk % 50 == 0 or fetched_in_chunk == len(to_fetch):
                        print(
                            f"    [Pass 2 geo] chunk {start+1}-{min(start+chunk_size, len(top_cells))}: "
                            f"{fetched_in_chunk}/{len(to_fetch)} fetched | "
                            f"reqs={geo_client.req_count} busy/429={geo_client.err_429} gap={geo_client.min_gap:.2f}s",
                            flush=True,
                        )
            # Flush remaining geosearch cache lines IMMEDIATELY before imageinfo.
            if new_geo_lines:
                with open(GEO_CACHE_PATH, "a") as gf:
                    for ln in new_geo_lines:
                        gf.write(ln + "\n")
                new_geo_lines.clear()

        # Gather all unique candidate files in this chunk for batched imageinfo verify (50/req)
        cand_titles = []
        all_pts_in_chunk = []
        for ck, pts in chunk_results.items():
            for pla, plo, t in pts:
                cand_titles.append(t)
                all_pts_in_chunk.append((pla, plo, t))

        if cand_titles:
            batch_fetch_commons_imageinfo(
                ii_client, cand_titles, img_cache, old_info, rejected_pages, workers=3, label="Pass 2 ii", save_after=False
            )

        # Index verified photos in this chunk into a local 0.04° grid for exact 5 km matching
        photo_grid: dict[tuple[int, int], list[tuple[float, float, dict]]] = defaultdict(list)
        seen_cell_thumb = set()
        for pla, plo, t in all_pts_in_chunk:
            rec = img_cache.get(norm_file_key(t))
            if not rec:
                continue
            pck = (math.floor(pla / CELL_DEG), math.floor(plo / CELL_DEG))
            sig = (pck[0], pck[1], rec["thumb"])
            if sig in seen_cell_thumb:
                continue
            seen_cell_thumb.add(sig)
            photo_grid[pck].append((pla, plo, rec))

        # Gather candidate entities in cells covered by chunk photos (+ neighbors within 5 km)
        ent_cells_to_check: set[tuple[int, int]] = set()
        for pck in photo_grid:
            cy, cx = pck
            mid_lat = (cy + 0.5) * CELL_DEG
            dlon_cells = min(5, max(1, math.ceil(5.0 / (111.0 * max(0.10, math.cos(math.radians(mid_lat))) * CELL_DEG))))
            for dy in (-1, 0, 1):
                for dx in range(-dlon_cells, dlon_cells + 1):
                    nc = (cy + dy, cx + dx)
                    if nc in cells_ent:
                        ent_cells_to_check.add(nc)

        rows_to_insert = []
        chunk_t_new = 0
        chunk_p_new = 0
        for eck in ent_cells_to_check:
            for kind, eid, elat, elon in cells_ent[eck]:
                already = entity_thumbs.get((kind, eid))
                if already and len(already) >= 2:
                    continue
                dlon_cells = min(5, max(1, math.ceil(5.0 / (111.0 * max(0.10, math.cos(math.radians(elat))) * CELL_DEG))))
                cands = []
                for dy in (-1, 0, 1):
                    for dx in range(-dlon_cells, dlon_cells + 1):
                        plist = photo_grid.get((eck[0] + dy, eck[1] + dx))
                        if not plist:
                            continue
                        for pla, plo, rec in plist:
                            if already and rec["thumb"] in already:
                                continue
                            d_km = haversine_km(elat, elon, pla, plo)
                            if d_km <= 5.0:
                                # Strongly prefer landscape ratios (1.1..2.2) within ~0.8 km
                                score = d_km + (0.8 if landscape_pref(rec.get("ratio")) == 1 else 0.0)
                                cands.append((score, d_km, rec))
                if not cands:
                    continue
                cands.sort(key=lambda x: (x[0], x[1]))
                if already is None:
                    already = entity_thumbs[(kind, eid)]
                for _, _, rec in cands:
                    if rec["thumb"] in already:
                        continue
                    rank = len(already) + 1
                    if rank > 2:
                        break
                    already.add(rec["thumb"])
                    rows_to_insert.append(
                        (kind, eid, rank, rec["thumb"], rec["page"], rec["title"], rec["author"], rec["license"], "Wikimedia Commons")
                    )
                    if kind == "t":
                        chunk_t_new += 1
                    else:
                        chunk_p_new += 1
                    if len(already) >= 2:
                        break

        # Commit rows & flush disk cache every 200 cells!
        ins_chunk = insert_photo_rows(conn, rows_to_insert, chunk_size=500)
        # Split approximate counts by actual ratio for logging
        if chunk_t_new + chunk_p_new > 0:
            ins_t_total += sum(1 for r in rows_to_insert if r[0] == "t")
            ins_p_total += sum(1 for r in rows_to_insert if r[0] == "p")
        atomic_json_save(IMG_INFO_CACHE_PATH, img_cache)

        done_cells = min(start + chunk_size, len(top_cells))
        elapsed = time.time() - t0
        rate = done_cells / max(1.0, elapsed) * 60.0
        print(
            f"  [Pass 2] cells {done_cells:,}/{len(top_cells):,} ({rate:.0f} cells/min) | "
            f"live={live_queries:,} cached={cache_hits:,} | "
            f"chunk_ins={ins_chunk:,} (t_rows={ins_t_total:,} p_rows={ins_p_total:,}) | "
            f"geo_reqs={geo_client.req_count:,}(busy={geo_client.err_429}) ii_reqs={ii_client.req_count:,}(429={ii_client.err_429}) | "
            f"elapsed={elapsed/60:.1f}m",
            flush=True,
        )

    print(
        f"[Pass 2 DONE] +{ins_t_total:,} trail photo rows, +{ins_p_total:,} place photo rows "
        f"(total +{ins_t_total+ins_p_total:,}) in {(time.time()-t0)/60:.1f}m",
        flush=True,
    )
    return ins_t_total, ins_p_total


def pass_3_final_propagation(conn, countries: list[str]) -> tuple[int, int]:
    """Pass 3: Cascade newly harvested verified CC/PD Wikimedia Commons photos within 2.5 km
    in the same country onto remaining uncovered named trails & prominent places.
    """
    t0 = time.time()
    ins_t = 0
    ins_p = 0
    prom_list = list(PROMINENT_KINDS)
    has_rej = False
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('public.photos_rejected')")
        has_rej = bool(cur.fetchone()[0])
    conn.commit()
    rej_clause = "AND NOT EXISTS (SELECT 1 FROM public.photos_rejected r WHERE r.page = ph.page)" if has_rej else ""

    print(f"\n=== PASS 3: Final SQL Proximity Propagation 2.5 km ({len(countries)} countries) ===", flush=True)
    for idx, country in enumerate(countries, 1):
        with conn.cursor() as cur:
            # 1) All verified Commons place+trail photos (anchor point) -> uncovered named trails within 2.5 km
            cur.execute(
                f"""
                WITH src AS MATERIALIZED (
                    SELECT p.geom AS pt,
                           ph.thumb, ph.page, ph.title, ph.author, ph.license, ph.rank,
                           LEAST(0.5, 0.0226 / GREATEST(0.12, cos(radians(st_y(p.geom))))) AS ddeg
                    FROM public.places p
                    JOIN public.photos ph ON ph.kind = 'p' AND ph.ref_id = p.id
                    WHERE p.country = %s
                      AND ph.source = 'Wikimedia Commons'
                      AND ph.rank = 1
                      AND ph.thumb IS NOT NULL AND ph.thumb <> ''
                      AND ph.license IS NOT NULL
                      AND ph.license ~* %s
                      AND ph.license !~* %s
                      {rej_clause}
                    UNION ALL
                    SELECT ST_PointOnSurface(t.geom) AS pt,
                           ph.thumb, ph.page, ph.title, ph.author, ph.license, ph.rank,
                           LEAST(0.5, 0.0226 / GREATEST(0.12, cos(radians(st_y(ST_PointOnSurface(t.geom)))))) AS ddeg
                    FROM public.trails t
                    JOIN public.photos ph ON ph.kind = 't' AND ph.ref_id = t.id
                    WHERE t.country = %s
                      AND ph.source = 'Wikimedia Commons'
                      AND ph.rank = 1
                      AND ph.thumb IS NOT NULL AND ph.thumb <> ''
                      AND ph.license IS NOT NULL
                      AND ph.license ~* %s
                      AND ph.license !~* %s
                      {rej_clause}
                ),
                matches AS (
                    SELECT DISTINCT ON (t.id)
                           t.id AS ref_id, src.thumb, src.page, src.title, src.author, src.license
                    FROM src
                    JOIN public.trails t
                      ON t.country = %s
                     AND t.named
                     AND t.geom && ST_Expand(src.pt, src.ddeg)
                     AND NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind = 't' AND e.ref_id = t.id)
                     AND ST_DistanceSphere(src.pt, ST_ClosestPoint(t.geom, src.pt)) <= 2500
                    ORDER BY t.id, ST_DistanceSphere(src.pt, ST_ClosestPoint(t.geom, src.pt)) ASC
                )
                INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                SELECT 't', m.ref_id, 1, m.thumb, m.page, m.title, m.author, m.license, 'Wikimedia Commons'
                FROM matches m
                WHERE NOT EXISTS (
                    SELECT 1 FROM public.photos e
                    WHERE e.kind = 't' AND e.ref_id = m.ref_id AND e.thumb = m.thumb
                )
                """,
                (country, SQL_LIC_ALLOW, SQL_LIC_DENY, country, SQL_LIC_ALLOW, SQL_LIC_DENY, country),
            )
            dt = cur.rowcount
            conn.commit()

            # 2) All verified Commons place+trail photos (anchor point) -> uncovered prominent places within 2.5 km
            cur.execute(
                f"""
                WITH src AS MATERIALIZED (
                    SELECT p.geom AS pt,
                           ph.thumb, ph.page, ph.title, ph.author, ph.license,
                           LEAST(0.5, 0.0226 / GREATEST(0.12, cos(radians(st_y(p.geom))))) AS ddeg
                    FROM public.places p
                    JOIN public.photos ph ON ph.kind = 'p' AND ph.ref_id = p.id
                    WHERE p.country = %s
                      AND ph.source = 'Wikimedia Commons'
                      AND ph.rank = 1
                      AND ph.thumb IS NOT NULL AND ph.thumb <> ''
                      AND ph.license IS NOT NULL
                      AND ph.license ~* %s
                      AND ph.license !~* %s
                      {rej_clause}
                    UNION ALL
                    SELECT ST_PointOnSurface(t.geom) AS pt,
                           ph.thumb, ph.page, ph.title, ph.author, ph.license,
                           LEAST(0.5, 0.0226 / GREATEST(0.12, cos(radians(st_y(ST_PointOnSurface(t.geom)))))) AS ddeg
                    FROM public.trails t
                    JOIN public.photos ph ON ph.kind = 't' AND ph.ref_id = t.id
                    WHERE t.country = %s
                      AND ph.source = 'Wikimedia Commons'
                      AND ph.rank = 1
                      AND ph.thumb IS NOT NULL AND ph.thumb <> ''
                      AND ph.license IS NOT NULL
                      AND ph.license ~* %s
                      AND ph.license !~* %s
                      {rej_clause}
                ),
                matches AS (
                    SELECT DISTINCT ON (pl.id)
                           pl.id AS ref_id, src.thumb, src.page, src.title, src.author, src.license
                    FROM src
                    JOIN public.places pl
                      ON pl.country = %s
                     AND pl.kind = ANY(%s)
                     AND pl.geom && ST_Expand(src.pt, src.ddeg)
                     AND NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind = 'p' AND e.ref_id = pl.id)
                     AND ST_DistanceSphere(src.pt, pl.geom) <= 2500
                    ORDER BY pl.id, ST_DistanceSphere(src.pt, pl.geom) ASC
                )
                INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                SELECT 'p', m.ref_id, 1, m.thumb, m.page, m.title, m.author, m.license, 'Wikimedia Commons'
                FROM matches m
                WHERE NOT EXISTS (
                    SELECT 1 FROM public.photos e
                    WHERE e.kind = 'p' AND e.ref_id = m.ref_id AND e.thumb = m.thumb
                )
                """,
                (country, SQL_LIC_ALLOW, SQL_LIC_DENY, country, SQL_LIC_ALLOW, SQL_LIC_DENY, country, prom_list),
            )
            dp = cur.rowcount
            conn.commit()

        ins_t += dt
        ins_p += dp
        if dt or dp or idx % 25 == 0:
            print(f"  [Pass 3] {idx}/{len(countries)} {country}: +t={dt:,} +p={dp:,}", flush=True)

    print(
        f"[Pass 3 DONE] +{ins_t:,} trail photos, +{ins_p:,} place photos (total +{ins_t+ins_p:,}) in {time.time()-t0:.1f}s",
        flush=True,
    )
    return ins_t, ins_p


def run_final_audit(conn):
    print("\n=== FINAL SQL AUDIT (public.photos) ===", flush=True)
    with conn.cursor() as cur:
        cur.execute("SELECT count(*), count(*) FILTER (WHERE kind='t'), count(*) FILTER (WHERE kind='p') FROM public.photos")
        tot, nt, np = cur.fetchone()
        cur.execute(
            f"""
            SELECT count(*) FROM public.photos
            WHERE license IS NULL OR license = ''
               OR license ~* '((^|[^a-z])(nc|nd)([^a-z]|$)|non[- ]?commercial|no[- ]?deriv|fair[- ]?use|copyrighted|restricted|all rights reserved|unknown)'
            """
        )
        nonfree = cur.fetchone()[0]
        cur.execute(
            f"""
            SELECT license, count(*) FROM public.photos
            WHERE license IS NULL OR license = ''
               OR license !~* %s
               OR license ~* %s
            GROUP BY 1 ORDER BY 2 DESC LIMIT 20
            """,
            (SQL_LIC_ALLOW, SQL_LIC_DENY),
        )
        non_strict = cur.fetchall()
        cur.execute(
            """
            SELECT count(*) FROM (
                SELECT kind, ref_id, thumb FROM public.photos
                GROUP BY 1, 2, 3 HAVING count(*) > 1
            ) s
            """
        )
        dups = cur.fetchone()[0]
    conn.commit()
    print(f"  total rows: {tot:,} (kind='t': {nt:,}, kind='p': {np:,})", flush=True)
    print(f"  NC/ND/non-free/null rows: {nonfree}", flush=True)
    print(f"  duplicate (kind, ref_id, thumb) rows: {dups}", flush=True)
    if non_strict:
        print(f"  licenses outside strict CC0/PD/CC-BY/CC-BY-SA regex (pre-existing): {non_strict}", flush=True)
    else:
        print("  all rows strictly match CC0/PD/CC-BY/CC-BY-SA regex", flush=True)


def main():
    ap = argparse.ArgumentParser(description="4-pass Global Trail & Peak Photo Harvester (strict CC/PD)")
    ap.add_argument("--countries", help="Comma-separated country include list")
    ap.add_argument(
        "--exclude-countries",
        default=None,
        help="Comma-separated country exclude list (default: Italy,Germany,France unless --countries is given)",
    )
    ap.add_argument("--max-cells", type=int, default=12000, help="Max 0.04° cells for Pass 2 geosearch")
    ap.add_argument("--gap", type=float, default=0.20, help="Minimum API request gap in seconds")
    ap.add_argument("--skip-pass0", action="store_true")
    ap.add_argument("--skip-pass1", action="store_true")
    ap.add_argument("--skip-pass2", action="store_true")
    ap.add_argument("--skip-pass3", action="store_true")
    args = ap.parse_args()

    include = [c.strip() for c in args.countries.split(",") if c.strip()] if args.countries else None
    if args.exclude_countries is None:
        exclude = None if include else ["Italy", "Germany", "France"]
    else:
        exclude = [c.strip() for c in args.exclude_countries.split(",") if c.strip()] or None

    print(
        f"Starting Global Photo Harvester | include={include} exclude={exclude} "
        f"max_cells={args.max_cells:,} gap={args.gap:.2f}s",
        flush=True,
    )
    t_all = time.time()
    conn = db_connect()
    try:
        rejected_pages = load_rejected_pages(conn)
        print(f"Loaded {len(rejected_pages):,} rejected page URLs (read-only)", flush=True)
        old_info = load_old_info_readonly(rejected_pages)
        print(f"Loaded {len(old_info):,} strict-filtered entries from db/data/photos/info.json (read-only)", flush=True)
        img_cache = load_json_dict(IMG_INFO_CACHE_PATH)
        print(f"Loaded {len(img_cache):,} cached entries from {IMG_INFO_CACHE_PATH}", flush=True)

        countries = get_target_countries(conn, include, exclude)
        print(f"Target countries: {len(countries)}", flush=True)

        before = print_coverage(conn, include, exclude, "BEFORE")

        p0 = (0, 0)
        p1 = (0, 0)
        p2 = (0, 0)
        p3 = (0, 0)

        if not args.skip_pass0:
            p0 = pass_0_sql_propagation(conn, countries)
            print_coverage(conn, include, exclude, "AFTER PASS 0")

        if not args.skip_pass1:
            p1 = pass_1_wiki_pageimages(conn, include, exclude, old_info, img_cache, rejected_pages, args.gap)
            print_coverage(conn, include, exclude, "AFTER PASS 1")

        if not args.skip_pass2:
            p2 = pass_2_geosearch(conn, include, exclude, old_info, img_cache, rejected_pages, args.max_cells, args.gap)
            print_coverage(conn, include, exclude, "AFTER PASS 2")

        if not args.skip_pass3:
            p3 = pass_3_final_propagation(conn, countries)
            print_coverage(conn, include, exclude, "AFTER PASS 3")

        after = print_coverage(conn, include, exclude, "AFTER")
        print(
            f"\n=== SUMMARY (elapsed {(time.time()-t_all)/60:.1f}m) ===\n"
            f"  Pass 0 SQL prop (3km/2km):  +t={p0[0]:,} +p={p0[1]:,} (total {sum(p0):,})\n"
            f"  Pass 1 Wiki pageimages:     +t={p1[0]:,} +p={p1[1]:,} (total {sum(p1):,})\n"
            f"  Pass 2 Commons geosearch:   +t={p2[0]:,} +p={p2[1]:,} (total {sum(p2):,})\n"
            f"  Pass 3 Final prop (2.5km):  +t={p3[0]:,} +p={p3[1]:,} (total {sum(p3):,})\n"
            f"  Total new rows inserted:    {after['ph_tot'] - before['ph_tot']:,}",
            flush=True,
        )
        run_final_audit(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
