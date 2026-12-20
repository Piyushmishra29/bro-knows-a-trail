#!/usr/bin/env python3
"""
Track 6: Close the remaining observed species photo gap in public.species_catalog.

Passes:
  1. iNaturalist API /v1/taxa/<id1,id2,...> (batches of 30, ~1 req/sec, fallback to taxon_photos)
  2. Wikipedia pageimages (batches of 20) -> Wikimedia Commons imageinfo (batches of 50)
     (+ optional direct Commons file search via --commons-search)
  3. Dead URL cleanup: clear orig_photo_url & photo_attr on remaining observed rows without
     local_photo whose orig_photo_url is in webp_failed.tsv or returns HTTP 403/404/410.

Strict license rule: EVERY stored photo MUST satisfy public.wl_free(photo_attr).
Commits in 200-row batches. Never modifies unrelated columns or rows.
"""

from __future__ import annotations

import argparse
import html
import io
import json
import os
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import psycopg2
import psycopg2.extras
import requests
from PIL import Image, ImageOps
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

REPO_ROOT = Path("/home/piyushmishra/bro-knows-a-trail")
ENV_PATH = REPO_ROOT / "db" / ".env"
CACHE_DIR = REPO_ROOT / "db" / "data" / "wildlife_global" / "photo_backfill"
WEBP_FAILED_TSV = REPO_ROOT / "db" / "data" / "wildlife_global" / "webp_failed.tsv"
IMG_DIR = REPO_ROOT / "db" / "web" / "wildlife" / "img"

USER_AGENT = "BKASWildlife/1.0 (https://broknowsaspot.online)"
DB_BATCH_SIZE = 200
MAX_IMG_BYTES = 15 * 1024 * 1024
MAX_DIM = 420
WEBP_QUALITY = 80

WL_FREE_RE = re.compile(
    r"CC[ -]?BY|CC0|some rights reserved|no rights reserved|public domain|no known copyright",
    re.IGNORECASE,
)

ALLOWED_INAT_LICENSES = {
    "cc0",
    "pd",
    "cc-by",
    "cc-by-sa",
    "cc-by-nc",
    "cc-by-nc-sa",
    "cc-by-nd",
    "cc-by-nc-nd",
}

COMMONS_LIC_ALLOW_RE = re.compile(
    r"^(CC[ -]?BY([ -]?(SA|NC|ND))*|CC0|Public domain|PDM?|No known copyright)\b",
    re.IGNORECASE,
)
COMMONS_LIC_URL_ALLOW_RE = re.compile(
    r"creativecommons\.org/(licenses/by|publicdomain/(zero|mark))",
    re.IGNORECASE,
)
COMMONS_LIC_DENY_RE = re.compile(
    r"non[- ]?free|fair use|copyrighted|all rights reserved|restricted|permission only",
    re.IGNORECASE,
)

BAD_FILENAME_RE = re.compile(
    r"\.(svg|pdf|djvu|ogg|ogv|webm|gif|tif|tiff|wav|mp3|flac)$"
    r"|(?:^|[_\-\s(])(map|range|distribution|locator|icon|logo|stamp|flag|"
    r"coat[_\s]of[_\s]arms|cladogram|phylogen|chart|graph|diagram|blank|disambig|"
    r"commons-logo|wiki|ambox|edit-clear|question_book|symbol|stub)(?:$|[_\-\s).])",
    re.IGNORECASE,
)

HTML_TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")

_thread_local = threading.local()


def log(msg: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with open(CACHE_DIR / "run.log", "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def read_pg_password() -> str:
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        if line.startswith("POSTGRES_PASSWORD="):
            val = line.split("=", 1)[1].strip()
            if (val.startswith('"') and val.endswith('"')) or (
                val.startswith("'") and val.endswith("'")
            ):
                val = val[1:-1]
            return val
    raise RuntimeError(f"POSTGRES_PASSWORD not found in {ENV_PATH}")


def get_conn() -> psycopg2.extensions.connection:
    return psycopg2.connect(
        host="127.0.0.1",
        port=5435,
        dbname="trails",
        user="trails",
        password=read_pg_password(),
        application_name="wildlife_backfill_observed_photos",
    )


def wait_for_pg_dump(conn: psycopg2.extensions.connection) -> None:
    while True:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT pid, left(query, 120)
                FROM pg_stat_activity
                WHERE pid <> pg_backend_pid()
                  AND state = 'active'
                  AND (query ILIKE '%pg_dump%' OR query ILIKE '%COPY%TO STDOUT%')
                """
            )
            rows = cur.fetchall()
        conn.commit()
        if not rows:
            return
        log(f"Waiting for active dump/COPY ({rows[0][0]}: {rows[0][1]})...")
        time.sleep(10)


def get_session() -> requests.Session:
    sess = getattr(_thread_local, "session", None)
    if sess is None:
        sess = requests.Session()
        sess.headers.update({"User-Agent": USER_AGENT})
        retry = Retry(
            total=2,
            backoff_factor=0.5,
            status_forcelist=(500, 502, 503, 504),
            allowed_methods=("GET", "HEAD"),
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry, pool_connections=16, pool_maxsize=16)
        sess.mount("https://", adapter)
        sess.mount("http://", adapter)
        _thread_local.session = sess
    return sess


def api_get_json(url: str, params: dict[str, Any] | None = None, max_attempts: int = 6) -> dict[str, Any] | None:
    sess = get_session()
    delay = 2.0
    for attempt in range(1, max_attempts + 1):
        try:
            resp = sess.get(url, params=params, timeout=30)
        except requests.RequestException as exc:
            log(f"API request error ({attempt}/{max_attempts}) {url}: {exc}")
            time.sleep(delay)
            delay = min(delay * 2, 60.0)
            continue

        if resp.status_code == 200:
            try:
                return resp.json()
            except ValueError as exc:
                log(f"JSON decode error ({attempt}/{max_attempts}) {url}: {exc}")
                time.sleep(delay)
                delay = min(delay * 2, 60.0)
                continue

        if resp.status_code == 429 or 500 <= resp.status_code < 600:
            ra = resp.headers.get("Retry-After")
            wait = delay
            if ra:
                try:
                    wait = max(wait, float(ra))
                except ValueError:
                    pass
            wait = min(wait, 90.0)
            log(f"HTTP {resp.status_code} from {url}; backing off {wait:.1f}s (attempt {attempt}/{max_attempts})")
            time.sleep(wait)
            delay = min(delay * 2, 60.0)
            continue

        log(f"HTTP {resp.status_code} from {url}; skipping")
        return None
    return None


def clean_html_text(val: str | None, max_len: int = 120) -> str:
    if not val:
        return ""
    s = html.unescape(HTML_TAG_RE.sub(" ", val))
    s = WS_RE.sub(" ", s).strip()
    if len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return s


def normalize_inat_attr(attr: str) -> str:
    s = WS_RE.sub(" ", attr).strip()
    if s.lower().startswith("(c) "):
        s = "© " + s[4:]
    return s


def is_free_attr(attr: str | None) -> bool:
    return bool(attr and WL_FREE_RE.search(attr))


def download_and_save_webp(tid: int, urls: list[str]) -> str | None:
    """Try URLs in order; save resized <=420px WebP quality=80. Returns URL used or None."""
    sess = get_session()
    out_path = IMG_DIR / f"{tid}.webp"
    tmp_path = IMG_DIR / f"{tid}.webp.tmp"

    for url in urls:
        if not url or not url.startswith(("https://", "http://")):
            continue
        try:
            resp = sess.get(url, timeout=25, stream=True)
        except requests.RequestException:
            continue
        try:
            if resp.status_code != 200:
                continue
            cl = resp.headers.get("Content-Length")
            if cl:
                try:
                    if int(cl) > MAX_IMG_BYTES:
                        continue
                except ValueError:
                    pass
            chunks = []
            total = 0
            too_big = False
            for chunk in resp.iter_content(chunk_size=65536):
                total += len(chunk)
                if total > MAX_IMG_BYTES:
                    too_big = True
                    break
                chunks.append(chunk)
            if too_big or total < 128:
                continue
            raw = b"".join(chunks)
        finally:
            resp.close()

        try:
            with Image.open(io.BytesIO(raw)) as im:
                im = ImageOps.exif_transpose(im)
                if im.width < 16 or im.height < 16:
                    continue
                if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                    rgba = im.convert("RGBA")
                    bg = Image.new("RGB", rgba.size, (255, 255, 255))
                    bg.paste(rgba, mask=rgba.split()[3])
                    im = bg
                elif im.mode != "RGB":
                    im = im.convert("RGB")
                im.thumbnail((MAX_DIM, MAX_DIM), Image.Resampling.LANCZOS)
                im.save(tmp_path, format="WEBP", quality=WEBP_QUALITY, method=4)
            os.replace(tmp_path, out_path)
            return url
        except Exception:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            continue
    return None


def flush_photo_updates(
    conn: psycopg2.extensions.connection,
    rows: list[tuple[str, str, str, int]],
) -> int:
    if not rows:
        return 0
    for _, _, attr, tid in rows:
        if not is_free_attr(attr):
            raise RuntimeError(f"REFUSING unlicensed photo_attr for taxon {tid}: {attr!r}")
    rows_sorted = sorted(rows, key=lambda r: r[3])
    max_attempts = 10
    for attempt in range(1, max_attempts + 1):
        try:
            wait_for_pg_dump(conn)
            with conn.cursor() as cur:
                psycopg2.extras.execute_batch(
                    cur,
                    """
                    UPDATE public.species_catalog
                    SET local_photo = %s,
                        orig_photo_url = %s,
                        photo_attr = %s
                    WHERE taxon_id = %s
                      AND total_obs > 0
                      AND (local_photo IS NULL OR local_photo = '')
                    """,
                    rows_sorted,
                    page_size=DB_BATCH_SIZE,
                )
                updated = cur.rowcount
            conn.commit()
            return updated
        except (psycopg2.errors.DeadlockDetected, psycopg2.errors.SerializationFailure) as exc:
            conn.rollback()
            if attempt == max_attempts:
                raise
            wait = min(0.25 * (2 ** min(attempt - 1, 4)) + random.uniform(0.05, 0.4), 5.0)
            log(f"DB deadlock/serialization ({attempt}/{max_attempts}) in flush_photo_updates: {exc}; retrying in {wait:.2f}s")
            time.sleep(wait)
    return 0


def flush_clear_dead_urls(
    conn: psycopg2.extensions.connection,
    tids: list[int],
) -> int:
    if not tids:
        return 0
    tids_sorted = sorted(tids)
    max_attempts = 10
    for attempt in range(1, max_attempts + 1):
        try:
            wait_for_pg_dump(conn)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE public.species_catalog
                    SET orig_photo_url = NULL,
                        photo_attr = NULL
                    WHERE taxon_id = ANY(%s)
                      AND total_obs > 0
                      AND (local_photo IS NULL OR local_photo = '')
                    """,
                    (tids_sorted,),
                )
                updated = cur.rowcount
            conn.commit()
            return updated
        except (psycopg2.errors.DeadlockDetected, psycopg2.errors.SerializationFailure) as exc:
            conn.rollback()
            if attempt == max_attempts:
                raise
            wait = min(0.25 * (2 ** min(attempt - 1, 4)) + random.uniform(0.05, 0.4), 5.0)
            log(f"DB deadlock/serialization ({attempt}/{max_attempts}) in flush_clear_dead_urls: {exc}; retrying in {wait:.2f}s")
            time.sleep(wait)
    return 0


def fetch_missing_rows(conn: psycopg2.extensions.connection) -> list[tuple[int, str, str | None, int]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT taxon_id, sci_name, orig_photo_url, total_obs
            FROM public.species_catalog
            WHERE total_obs > 0
              AND (local_photo IS NULL OR local_photo = '')
            ORDER BY total_obs DESC, taxon_id ASC
            """
        )
        rows = cur.fetchall()
    conn.commit()
    return rows


def load_id_set(path: Path) -> set[int]:
    if not path.exists():
        return set()
    out = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.isdigit():
            out.add(int(line))
    return out


def append_ids(path: Path, tids: list[int]) -> None:
    if not tids:
        return
    with open(path, "a", encoding="utf-8") as fh:
        for tid in tids:
            fh.write(f"{tid}\n")


def extract_inat_candidates(taxon_obj: dict[str, Any]) -> list[tuple[list[str], str]]:
    """Return list of ([candidate_urls], cleaned_attr) strictly filtered for CC/PD + wl_free."""
    photos: list[dict[str, Any]] = []
    dp = taxon_obj.get("default_photo")
    if isinstance(dp, dict):
        photos.append(dp)
    for tp in taxon_obj.get("taxon_photos") or []:
        p = tp.get("photo") if isinstance(tp, dict) else None
        if isinstance(p, dict):
            photos.append(p)

    seen_ids = set()
    candidates: list[tuple[list[str], str]] = []
    for p in photos:
        pid = p.get("id")
        if pid is not None:
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
        lic = (p.get("license_code") or "").strip().lower()
        if lic not in ALLOWED_INAT_LICENSES:
            continue
        raw_attr = p.get("attribution") or ""
        if not is_free_attr(raw_attr):
            continue
        attr = normalize_inat_attr(raw_attr)
        if not is_free_attr(attr):
            continue
        urls: list[str] = []
        for k in ("medium_url", "small_url", "large_url", "url"):
            u = p.get(k)
            if u and isinstance(u, str) and u not in urls:
                # Skip square tiny thumbnails if better URLs exist
                if k == "url" and "/square." in u and urls:
                    continue
                urls.append(u)
        if urls:
            candidates.append((urls, attr))
    return candidates


def download_inat_taxon(tid: int, candidates: list[tuple[list[str], str]]) -> tuple[str, str, str, int] | None:
    for urls, attr in candidates:
        used = download_and_save_webp(tid, urls)
        if used:
            return (f"img/{tid}.webp", used, attr, tid)
    return None


def run_pass1_inat(conn: psycopg2.extensions.connection, resume: bool = True) -> dict[str, int]:
    log("=== PASS 1: iNaturalist /v1/taxa ===")
    checked_file = CACHE_DIR / "pass1_checked.txt"
    checked = load_id_set(checked_file) if resume else set()

    missing = fetch_missing_rows(conn)
    todo = [r[0] for r in missing if r[0] not in checked]
    log(f"Pass 1: {len(missing)} missing total, {len(checked)} already checked, {len(todo)} to query.")

    saved_count = 0
    failed_dl = 0
    no_cc_photo = 0
    pending_updates: list[tuple[str, str, str, int]] = []
    pending_checked: list[int] = []
    batch_size = 30
    last_req = 0.0
    t0 = time.time()

    with ThreadPoolExecutor(max_workers=10) as pool:
        for i in range(0, len(todo), batch_size):
            batch_ids = todo[i : i + batch_size]
            elapsed = time.time() - last_req
            if elapsed < 1.05:
                time.sleep(1.05 - elapsed)
            url = "https://api.inaturalist.org/v1/taxa/" + ",".join(str(x) for x in batch_ids)
            last_req = time.time()
            data = api_get_json(url)
            if data is None:
                log(f"Pass 1 batch {i // batch_size + 1}: API failed, leaving unchecked for retry.")
                continue

            results_by_id = {int(t["id"]): t for t in (data.get("results") or []) if "id" in t}
            futures = {}
            for tid in batch_ids:
                t = results_by_id.get(tid)
                if not t:
                    no_cc_photo += 1
                    continue
                cands = extract_inat_candidates(t)
                if not cands:
                    no_cc_photo += 1
                    continue
                futures[pool.submit(download_inat_taxon, tid, cands)] = tid

            batch_ok = 0
            for fut in as_completed(futures):
                res = fut.result()
                if res is not None:
                    pending_updates.append(res)
                    batch_ok += 1
                else:
                    failed_dl += 1

            saved_count += batch_ok
            pending_checked.extend(batch_ids)

            if len(pending_updates) >= DB_BATCH_SIZE:
                flush_photo_updates(conn, pending_updates)
                pending_updates.clear()
                append_ids(checked_file, pending_checked)
                pending_checked.clear()

            done = i + len(batch_ids)
            if done % 300 == 0 or done == len(todo):
                rate = done / max(time.time() - t0, 0.001)
                log(
                    f"Pass 1 progress: {done}/{len(todo)} ({100.0 * done / len(todo):.1f}%) | "
                    f"saved={saved_count} no_cc={no_cc_photo} dl_fail={failed_dl} | "
                    f"{rate:.1f} taxa/s"
                )

    if pending_updates:
        flush_photo_updates(conn, pending_updates)
        pending_updates.clear()
    if pending_checked:
        append_ids(checked_file, pending_checked)
        pending_checked.clear()

    stats = {
        "queried": len(todo),
        "saved": saved_count,
        "no_cc_photo": no_cc_photo,
        "dl_fail": failed_dl,
    }
    log(f"=== PASS 1 DONE: {stats} ===")
    return stats


def parse_commons_imageinfo(page: dict[str, Any]) -> tuple[list[str], str] | None:
    """Validate Commons license & format photo_attr strictly satisfying wl_free()."""
    iis = page.get("imageinfo") or []
    if not iis:
        return None
    ii = iis[0]
    mime = (ii.get("mime") or "").lower()
    if mime not in ("image/jpeg", "image/png", "image/webp"):
        return None

    ext = ii.get("extmetadata") or {}
    lic_short = clean_html_text((ext.get("LicenseShortName") or {}).get("value"), max_len=60)
    lic_url = clean_html_text((ext.get("LicenseUrl") or {}).get("value"), max_len=200)
    usage = clean_html_text((ext.get("UsageTerms") or {}).get("value"), max_len=100)

    if lic_short and COMMONS_LIC_DENY_RE.search(lic_short):
        return None
    if usage and COMMONS_LIC_DENY_RE.search(usage):
        return None

    allowed = False
    if lic_short and COMMONS_LIC_ALLOW_RE.search(lic_short):
        allowed = True
    elif lic_url and COMMONS_LIC_URL_ALLOW_RE.search(lic_url):
        allowed = True
    if not allowed:
        return None

    # Ensure lic_label itself contains a wl_free token
    lic_label = lic_short
    if not lic_label or not WL_FREE_RE.search(lic_label):
        if usage and WL_FREE_RE.search(usage):
            lic_label = usage
        elif "publicdomain/zero" in lic_url.lower():
            lic_label = "CC0"
        elif "publicdomain/mark" in lic_url.lower():
            lic_label = "Public domain"
        elif lic_url and "creativecommons.org/licenses/by" in lic_url.lower():
            lic_label = "CC BY"
        else:
            return None

    artist = clean_html_text((ext.get("Artist") or {}).get("value"), max_len=100)
    if not artist:
        artist = clean_html_text((ext.get("Credit") or {}).get("value"), max_len=100)
    if not artist:
        artist = "Unknown"

    if re.search(r"public domain|cc0|no known copyright|\bpdm?\b", lic_label, re.IGNORECASE):
        attr = f"{artist} ({lic_label}) · Wikimedia Commons"
    else:
        attr = f"© {artist} ({lic_label}) · Wikimedia Commons"

    if not is_free_attr(attr):
        return None

    urls = []
    for k in ("thumburl", "url"):
        u = ii.get(k)
        if u and isinstance(u, str) and u not in urls:
            urls.append(u)
    if not urls:
        return None
    return (urls, attr)


def normalize_wiki_key(s: str) -> str:
    return WS_RE.sub(" ", s.replace("_", " ")).strip().lower()


def fetch_commons_file_metadata(file_titles: list[str]) -> dict[str, tuple[list[str], str]]:
    """Query commons.wikimedia.org for File:... titles in batches of 50."""
    out: dict[str, tuple[list[str], str]] = {}
    unique_titles = list(dict.fromkeys(file_titles))
    for i in range(0, len(unique_titles), 50):
        chunk = unique_titles[i : i + 50]
        time.sleep(0.45)
        data = api_get_json(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "format": "json",
                "titles": "|".join(chunk),
                "prop": "imageinfo",
                "iiprop": "url|mime|extmetadata",
                "iiurlwidth": 500,
            },
        )
        if not data:
            continue
        q = data.get("query") or {}
        norm_map: dict[str, str] = {}
        for item in q.get("normalized") or []:
            norm_map[item["to"]] = item["from"]
        pages = q.get("pages") or {}
        for page in pages.values():
            if "missing" in page:
                continue
            parsed = parse_commons_imageinfo(page)
            if not parsed:
                continue
            t = page.get("title") or ""
            out[normalize_wiki_key(t)] = parsed
            if t in norm_map:
                out[normalize_wiki_key(norm_map[t])] = parsed
    return out


def download_commons_item(tid: int, urls: list[str], attr: str) -> tuple[str, str, str, int] | None:
    used = download_and_save_webp(tid, urls)
    if used:
        return (f"img/{tid}.webp", used, attr, tid)
    return None


def run_pass2_wikipedia(conn: psycopg2.extensions.connection, resume: bool = True) -> dict[str, int]:
    log("=== PASS 2A: Wikipedia pageimages -> Wikimedia Commons ===")
    checked_file = CACHE_DIR / "pass2a_checked.txt"
    checked = load_id_set(checked_file) if resume else set()

    missing = fetch_missing_rows(conn)
    todo = [(r[0], r[1]) for r in missing if r[0] not in checked and r[1]]
    log(f"Pass 2a: {len(missing)} missing total, {len(checked)} already checked, {len(todo)} to query.")

    saved_count = 0
    matched_file = 0
    dl_fail = 0
    pending_updates: list[tuple[str, str, str, int]] = []
    pending_checked: list[int] = []
    batch_size = 20
    t0 = time.time()

    with ThreadPoolExecutor(max_workers=8) as pool:
        for i in range(0, len(todo), batch_size):
            batch = todo[i : i + batch_size]
            titles = [sci for _, sci in batch]
            time.sleep(0.45)
            data = api_get_json(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "format": "json",
                    "redirects": 1,
                    "titles": "|".join(titles),
                    "prop": "pageimages",
                    "piprop": "thumbnail|name",
                    "pithumbsize": 500,
                },
            )
            if data is None:
                log(f"Pass 2a batch {i // batch_size + 1}: Wikipedia API failed, leaving unchecked.")
                continue

            q = data.get("query") or {}
            # Build mapping from original normalized sci_name -> resolved Wikipedia page title
            norm = {item["from"]: item["to"] for item in (q.get("normalized") or [])}
            redir = {item["from"]: item["to"] for item in (q.get("redirects") or [])}
            pages_by_title = {}
            for page in (q.get("pages") or {}).values():
                if "missing" in page:
                    continue
                pages_by_title[normalize_wiki_key(page.get("title") or "")] = page

            tid_to_file: dict[int, str] = {}
            for tid, sci in batch:
                cur = sci
                if cur in norm:
                    cur = norm[cur]
                # follow redirects up to 5 hops
                for _ in range(5):
                    if cur in redir:
                        cur = redir[cur]
                    else:
                        break
                page = pages_by_title.get(normalize_wiki_key(cur))
                if not page:
                    continue
                pi = page.get("pageimage")
                if not pi or BAD_FILENAME_RE.search(pi):
                    continue
                tid_to_file[tid] = "File:" + pi

            if tid_to_file:
                meta = fetch_commons_file_metadata(list(tid_to_file.values()))
                futures = {}
                for tid, ftitle in tid_to_file.items():
                    info = meta.get(normalize_wiki_key(ftitle))
                    if not info:
                        continue
                    matched_file += 1
                    urls, attr = info
                    futures[pool.submit(download_commons_item, tid, urls, attr)] = tid

                for fut in as_completed(futures):
                    res = fut.result()
                    if res is not None:
                        pending_updates.append(res)
                        saved_count += 1
                    else:
                        dl_fail += 1

            pending_checked.extend(tid for tid, _ in batch)
            if len(pending_updates) >= DB_BATCH_SIZE:
                flush_photo_updates(conn, pending_updates)
                pending_updates.clear()
                append_ids(checked_file, pending_checked)
                pending_checked.clear()

            done = i + len(batch)
            if done % 200 == 0 or done == len(todo):
                rate = done / max(time.time() - t0, 0.001)
                log(
                    f"Pass 2a progress: {done}/{len(todo)} ({100.0 * done / len(todo):.1f}%) | "
                    f"matched={matched_file} saved={saved_count} dl_fail={dl_fail} | "
                    f"{rate:.1f} taxa/s"
                )

    if pending_updates:
        flush_photo_updates(conn, pending_updates)
        pending_updates.clear()
    if pending_checked:
        append_ids(checked_file, pending_checked)
        pending_checked.clear()

    stats = {
        "queried": len(todo),
        "matched_cc_file": matched_file,
        "saved": saved_count,
        "dl_fail": dl_fail,
    }
    log(f"=== PASS 2A DONE: {stats} ===")
    return stats


def run_pass2b_commons_search(conn: psycopg2.extensions.connection, limit: int = 0) -> dict[str, int]:
    """Direct Wikimedia Commons search for still-missing species (exact sci_name match)."""
    log("=== PASS 2B: Wikimedia Commons direct search ===")
    checked_file = CACHE_DIR / "pass2b_checked.txt"
    checked = load_id_set(checked_file)

    missing = fetch_missing_rows(conn)
    todo = [(r[0], r[1]) for r in missing if r[0] not in checked and r[1] and " " in r[1]]
    if limit > 0:
        todo = todo[:limit]
    log(f"Pass 2b: {len(missing)} missing total, {len(checked)} already checked, {len(todo)} to search.")

    saved_count = 0
    matched_count = 0
    dl_fail = 0
    pending_updates: list[tuple[str, str, str, int]] = []
    batch_files: list[tuple[int, str]] = []
    t0 = time.time()

    def flush_search_batch(items: list[tuple[int, str]], pool: ThreadPoolExecutor) -> None:
        nonlocal matched_count, saved_count, dl_fail
        if not items:
            return
        meta = fetch_commons_file_metadata([f for _, f in items])
        futures = {}
        for tid, ftitle in items:
            info = meta.get(normalize_wiki_key(ftitle))
            if not info:
                continue
            matched_count += 1
            urls, attr = info
            futures[pool.submit(download_commons_item, tid, urls, attr)] = tid
        for fut in as_completed(futures):
            res = fut.result()
            if res is not None:
                pending_updates.append(res)
                saved_count += 1
            else:
                dl_fail += 1

    with ThreadPoolExecutor(max_workers=8) as pool:
        for idx, (tid, sci) in enumerate(todo, 1):
            time.sleep(0.35)
            data = api_get_json(
                "https://commons.wikimedia.org/w/api.php",
                params={
                    "action": "query",
                    "format": "json",
                    "list": "search",
                    "srnamespace": 6,
                    "srsearch": f'"{sci}" filetype:bitmap',
                    "srlimit": 3,
                },
            )
            if data is None:
                continue
            hits = (data.get("query") or {}).get("search") or []
            chosen = None
            sci_low = sci.lower()
            for h in hits:
                title = h.get("title") or ""
                if not title.startswith("File:") or BAD_FILENAME_RE.search(title):
                    continue
                if sci_low in title.lower():
                    chosen = title
                    break
            if chosen:
                batch_files.append((tid, chosen))
            append_ids(checked_file, [tid])

            if len(batch_files) >= 40:
                flush_search_batch(batch_files, pool)
                batch_files.clear()
            if len(pending_updates) >= DB_BATCH_SIZE:
                flush_photo_updates(conn, pending_updates)
                pending_updates.clear()
            if idx % 100 == 0 or idx == len(todo):
                rate = idx / max(time.time() - t0, 0.001)
                log(
                    f"Pass 2b progress: {idx}/{len(todo)} ({100.0 * idx / len(todo):.1f}%) | "
                    f"matched={matched_count} saved={saved_count} dl_fail={dl_fail} | "
                    f"{rate:.1f} taxa/s"
                )

        if batch_files:
            flush_search_batch(batch_files, pool)
            batch_files.clear()
    if pending_updates:
        flush_photo_updates(conn, pending_updates)
        pending_updates.clear()

    stats = {
        "searched": len(todo),
        "matched_cc_file": matched_count,
        "saved": saved_count,
        "dl_fail": dl_fail,
    }
    log(f"=== PASS 2B DONE: {stats} ===")
    return stats


def check_url_dead(tid: int, url: str) -> tuple[int, bool, int]:
    sess = get_session()
    try:
        r = sess.head(url, timeout=15, allow_redirects=True)
        code = r.status_code
        r.close()
        if code == 405:
            r = sess.get(url, timeout=15, stream=True, allow_redirects=True)
            code = r.status_code
            r.close()
        return (tid, code in (403, 404, 410), code)
    except requests.RequestException:
        return (tid, False, -1)


def run_pass3_cleanup(conn: psycopg2.extensions.connection) -> dict[str, int]:
    log("=== PASS 3: Dead URL Cleanup ===")
    failed_urls: set[str] = set()
    if WEBP_FAILED_TSV.exists():
        with open(WEBP_FAILED_TSV, encoding="utf-8") as fh:
            header = fh.readline()
            for line in fh:
                parts = line.rstrip("\n").split("\t")
                if len(parts) >= 2 and parts[1]:
                    failed_urls.add(parts[1].strip())
    log(f"Loaded {len(failed_urls)} failed URLs from {WEBP_FAILED_TSV.name}.")

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT taxon_id, orig_photo_url
            FROM public.species_catalog
            WHERE total_obs > 0
              AND (local_photo IS NULL OR local_photo = '')
              AND orig_photo_url IS NOT NULL
              AND orig_photo_url <> ''
            """
        )
        rows = cur.fetchall()
    conn.commit()
    log(f"Pass 3: {len(rows)} remaining observed rows without local_photo that still have orig_photo_url.")

    to_clear: list[int] = []
    to_check: list[tuple[int, str]] = []
    cleared_from_tsv = 0
    for tid, url in rows:
        if url.strip() in failed_urls:
            to_clear.append(tid)
            cleared_from_tsv += 1
        else:
            to_check.append((tid, url.strip()))

    cleared_from_http = 0
    if to_check:
        log(f"Pass 3: HEAD-checking {len(to_check)} URLs not in webp_failed.tsv...")
        with ThreadPoolExecutor(max_workers=12) as pool:
            futs = [pool.submit(check_url_dead, tid, url) for tid, url in to_check]
            for fut in as_completed(futs):
                tid, is_dead, _code = fut.result()
                if is_dead:
                    to_clear.append(tid)
                    cleared_from_http += 1

    cleared_total = 0
    for i in range(0, len(to_clear), DB_BATCH_SIZE):
        cleared_total += flush_clear_dead_urls(conn, to_clear[i : i + DB_BATCH_SIZE])

    stats = {
        "candidates": len(rows),
        "matched_tsv": cleared_from_tsv,
        "matched_http_403_404_410": cleared_from_http,
        "cleared_rows": cleared_total,
    }
    log(f"=== PASS 3 DONE: {stats} ===")
    return stats


def verify(conn: psycopg2.extensions.connection) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                count(*) AS total_observed,
                count(*) FILTER (WHERE local_photo IS NOT NULL AND local_photo <> '') AS with_local_photo,
                count(*) FILTER (WHERE local_photo IS NULL OR local_photo = '') AS missing_local_photo,
                count(*) FILTER (WHERE (local_photo IS NULL OR local_photo = '') AND orig_photo_url IS NOT NULL AND orig_photo_url <> '') AS missing_with_orig_url
            FROM public.species_catalog
            WHERE total_obs > 0
            """
        )
        total_obs, with_local, missing_local, missing_orig = cur.fetchone()
        cur.execute(
            """
            SELECT count(*)
            FROM public.species_catalog
            WHERE coalesce(local_photo, orig_photo_url) IS NOT NULL
              AND NOT public.wl_free(photo_attr)
            """
        )
        unlicensed = cur.fetchone()[0]
    conn.commit()
    pct = 100.0 * with_local / total_obs if total_obs else 0.0
    out = {
        "total_observed": total_obs,
        "with_local_photo": with_local,
        "missing_local_photo": missing_local,
        "missing_with_orig_url": missing_orig,
        "observed_coverage_pct": round(pct, 4),
        "unlicensed_count": unlicensed,
    }
    log(f"=== VERIFY: {out} ===")
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--passes", default="1,2a,3", help="Comma-separated passes: 1,2a,2b,3")
    parser.add_argument("--no-resume", action="store_true")
    parser.add_argument("--pass2b-limit", type=int, default=0)
    args = parser.parse_args()

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    passes = [p.strip() for p in args.passes.split(",") if p.strip()]

    conn = get_conn()
    try:
        wait_for_pg_dump(conn)
        summary_path = CACHE_DIR / "summary.json"
        summary: dict[str, Any] = {}
        if summary_path.exists():
            try:
                summary = json.loads(summary_path.read_text(encoding="utf-8"))
            except ValueError:
                summary = {}

        if "before" not in summary:
            summary["before"] = verify(conn)

        resume = not args.no_resume
        if "1" in passes:
            summary["pass1"] = run_pass1_inat(conn, resume=resume)
        if "2a" in passes:
            summary["pass2a"] = run_pass2_wikipedia(conn, resume=resume)
        if "2b" in passes:
            summary["pass2b"] = run_pass2b_commons_search(conn, limit=args.pass2b_limit)
        if "3" in passes:
            summary["pass3"] = run_pass3_cleanup(conn)

        summary["after"] = verify(conn)
        summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

        if summary["after"]["unlicensed_count"] != 0:
            log("ERROR: unlicensed_count != 0!")
            return 2
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
