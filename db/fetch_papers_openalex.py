#!/usr/bin/env python3
"""Harvest peer-reviewed wildlife & biodiversity research papers from OpenAlex.

Outputs normalized gzipped JSONL to:
  /home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/openalex.jsonl.gz

Phases:
  1. 9 biodiversity subfields (cursor pagination, per-page=200, 1 credit/call)
  2. Top 2,400 flagship/threatened species OR-batches (title.search, 10 credits/call)
  3. Top 1,200 distinctive parks/reserves/UNESCO/Ramsar OR-batches (title.search, 10 credits/call)

Strict read-only Postgres access for flagship species & park lists.
Checks X-RateLimit-Remaining / X-RateLimit-Reset on every response.
Flushes an atomic checkpoint before any reset wait and atomically at exit.
"""

from __future__ import annotations

import concurrent.futures
import gzip
import html
import json
import os
import re
import sys
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any
from urllib.parse import quote

import psycopg2
import requests

REPO_ROOT = Path("/home/piyushmishra/bro-knows-a-trail")
ENV_PATH = REPO_ROOT / "db" / ".env"
OUT_DIR = REPO_ROOT / "db" / "data" / "wildlife_global" / "papers"
OUT_PATH = OUT_DIR / "openalex.jsonl.gz"

OPENALEX_URL = "https://api.openalex.org/works"
MAILTO = "research@broknowsaspot.online"
USER_AGENT = "BKASWildlife/1.0 (https://broknowsaspot.online; mailto:research@broknowsaspot.online)"
SELECT_FIELDS = (
    "id,doi,title,publication_year,cited_by_count,open_access,"
    "primary_location,authorships,abstract_inverted_index,topics"
)

# (subfield_id, label, max_pages at per-page=200)
# Sized to maximize yield within remaining OpenAlex daily credit budget
# while reserving 60 credits for direct species & park OR-batches.
SUBFIELDS: list[tuple[str, str, int]] = [
    ("1105", "Ecology, Evolution, Behavior and Systematics", 18),
    ("1103", "Animal Science and Zoology", 14),
    ("2309", "Nature and Landscape Conservation", 14),
    ("2303", "Ecology", 14),
    ("1104", "Aquatic Science", 10),
    ("1109", "Insect Science", 8),
    ("1110", "Plant Science", 8),
    ("1107", "Forestry", 6),
    ("1910", "Oceanography", 6),
]

MIN_REMAINING_RESERVE_FOR_OR = 50  # keep >=50 credits after Phase 1 for 4 OR-batches + 10 buffer

MAX_WALL_SECONDS = 470  # ~7.8 min hard cap
MIN_REMAINING_BUFFER = 10
MAX_ABSTRACT_CHARS = 1200

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
TOKEN_RE = re.compile(r"[a-z0-9]+")
DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)

GENERIC_PARK_NAMES = {
    "national park",
    "state park",
    "forest reserve",
    "nature reserve",
    "protected area",
    "conservation area",
    "wildlife sanctuary",
    "tiger reserve",
    "marine park",
    "regional park",
    "game reserve",
    "biosphere reserve",
    "strict nature reserve",
    "national forest",
    "national reserve",
    "sanctuary",
    "reserve forest",
    "wildlife reserve",
    "natural park",
    "botanical garden",
}

PARK_SUFFIX_PATTERNS = [
    re.compile(r"\s+ESZ\s*\(Proposed\)\s*$", re.IGNORECASE),
    re.compile(r"\s*\(Proposed\)\s*$", re.IGNORECASE),
    re.compile(r"\s*--\s*Ramsar\s*$", re.IGNORECASE),
    re.compile(r"\s*-\s*Ramsar\s*$", re.IGNORECASE),
    re.compile(r"\s*/\s*Tiger Reserve\s*$", re.IGNORECASE),
    re.compile(r"\s*\(Core(?:\s+Area|\s+Zone)?\)\s*$", re.IGNORECASE),
    re.compile(r"\s*\(Buffer(?:\s+Area|\s+Zone)?\)\s*$", re.IGNORECASE),
    re.compile(r"\s+Buffer\s+Zone\s*$", re.IGNORECASE),
    re.compile(r"\s+Core\s+Zone\s*$", re.IGNORECASE),
    re.compile(r"\s+Marine\s+Protected\s+Area\s*$", re.IGNORECASE),
    re.compile(r"\s+Wildlife\s+Management\s+Area\s*$", re.IGNORECASE),
]


def log(msg: str) -> None:
    ts = time.strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def load_pg_password() -> str:
    if not ENV_PATH.exists():
        raise FileNotFoundError(f"Missing {ENV_PATH}")
    with ENV_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == "POSTGRES_PASSWORD":
                return v.strip().strip('"').strip("'")
    raise KeyError("POSTGRES_PASSWORD not found in db/.env")


def clean_text(val: str | None) -> str | None:
    if not val:
        return None
    txt = html.unescape(val)
    txt = TAG_RE.sub(" ", txt)
    txt = WS_RE.sub(" ", txt).strip()
    return txt or None


def normalize_doi(raw: str | None) -> str | None:
    if not raw:
        return None
    d = DOI_PREFIX_RE.sub("", raw.strip()).strip().lower()
    if not d or not d.startswith("10."):
        return None
    return d


def reconstruct_abstract(inv_idx: dict[str, list[int]] | None) -> str | None:
    if not inv_idx or not isinstance(inv_idx, dict):
        return None
    pos_words: list[tuple[int, str]] = []
    # Cap position scan to avoid huge inverted indices slowing things down
    max_pos = 400
    for word, positions in inv_idx.items():
        if not isinstance(word, str) or not positions:
            continue
        for p in positions:
            if isinstance(p, int) and 0 <= p <= max_pos:
                pos_words.append((p, word))
    if not pos_words:
        return None
    pos_words.sort(key=lambda x: x[0])
    text = " ".join(w for _, w in pos_words)
    text = clean_text(text)
    if not text:
        return None
    if len(text) > MAX_ABSTRACT_CHARS:
        cut = text[:MAX_ABSTRACT_CHARS]
        last_space = cut.rfind(" ")
        if last_space > MAX_ABSTRACT_CHARS - 120:
            cut = cut[:last_space]
        text = cut.rstrip(" ,;:-") + "…"
    return text


def format_authors(authorships: list[dict[str, Any]] | None) -> str | None:
    if not authorships:
        return None
    names: list[str] = []
    for a in authorships:
        author = a.get("author") or {}
        dn = clean_text(author.get("display_name"))
        if dn:
            names.append(dn)
        if len(names) >= 6:
            break
    if not names:
        return None
    if len(names) > 5 or len(authorships) > 5:
        return ", ".join(names[:5]) + " et al."
    return ", ".join(names[:5])


def normalize_work(w: dict[str, Any]) -> dict[str, Any] | None:
    title = clean_text(w.get("title"))
    if not title:
        return None

    doi = normalize_doi(w.get("doi"))
    raw_id = w.get("id") or ""
    source_id = raw_id.rsplit("/", 1)[-1] if raw_id else None

    if doi:
        url = f"https://doi.org/{doi}"
    elif raw_id.startswith("http"):
        url = raw_id
    else:
        return None

    oa = w.get("open_access") or {}
    is_oa = bool(oa.get("is_oa"))
    oa_url_raw = oa.get("oa_url")
    oa_url = None
    if is_oa and isinstance(oa_url_raw, str) and oa_url_raw.startswith(("http://", "https://")):
        oa_url = oa_url_raw.strip()

    prim = w.get("primary_location") or {}
    src = prim.get("source") or {}
    journal = clean_text(src.get("display_name"))

    yr_raw = w.get("publication_year")
    year = int(yr_raw) if isinstance(yr_raw, int) and 1500 <= yr_raw <= 2100 else None

    cb_raw = w.get("cited_by_count")
    cited_by = max(0, int(cb_raw)) if isinstance(cb_raw, int) else 0

    topics_seen: list[str] = []
    for t in w.get("topics") or []:
        dn = clean_text(t.get("display_name"))
        if dn and dn not in topics_seen:
            topics_seen.append(dn)
            if len(topics_seen) >= 5:
                break

    abstract = reconstruct_abstract(w.get("abstract_inverted_index"))
    authors = format_authors(w.get("authorships"))

    return {
        "doi": doi,
        "source": "openalex",
        "source_id": source_id,
        "title": title,
        "authors": authors,
        "year": year,
        "journal": journal,
        "cited_by": cited_by,
        "is_oa": is_oa,
        "oa_url": oa_url,
        "url": url,
        "abstract": abstract,
        "topics": topics_seen,
        "direct_taxon_ids": [],
        "direct_park_ids": [],
    }


def clean_park_query_name(name: str) -> str:
    s = name.strip()
    s = s.replace('"', "").replace("|", " ").replace(";", " ")
    for pat in PARK_SUFFIX_PATTERNS:
        s = pat.sub("", s).strip()
    # If there's a slash (e.g., "Foo / Bar"), keep first part if meaningful
    if "/" in s:
        first = s.split("/", 1)[0].strip()
        if len(first) >= 8:
            s = first
    s = WS_RE.sub(" ", s).strip(" -–—,:()")
    return s


def load_species_and_parks() -> tuple[list[tuple[int, str]], list[tuple[list[int], str]]]:
    """Read-only Postgres fetch for top 2,400 species and top 1,200 distinctive parks."""
    pw = load_pg_password()
    conn = psycopg2.connect(
        host="127.0.0.1",
        port=5435,
        dbname="trails",
        user="trails",
        password=pw,
        connect_timeout=10,
    )
    conn.set_session(readonly=True, autocommit=True)
    try:
        cur = conn.cursor()

        # 1. Top 2,400 species:
        #    - top 80 observed per all 14 taxon_groups
        #    - CITES Appendix I species (proper regex ^I($|/))
        #    - CR/EN species ordered by total_obs DESC
        cur.execute(
            """
            WITH valid_sp AS (
                SELECT
                    sc.taxon_id,
                    trim(sc.sci_name) AS sci_name,
                    sc.taxon_group,
                    sc.iucn_status,
                    COALESCE(sc.total_obs, 0) AS total_obs,
                    CASE WHEN con.cites_appendix ~ '^I($|/)' THEN 1 ELSE 0 END AS is_cites1,
                    ROW_NUMBER() OVER (
                        PARTITION BY sc.taxon_group
                        ORDER BY COALESCE(sc.total_obs, 0) DESC, sc.taxon_id
                    ) AS grp_rn
                FROM species_catalog sc
                LEFT JOIN species_conservation con ON con.taxon_id = sc.taxon_id
                WHERE sc.sci_name IS NOT NULL
                  AND length(trim(sc.sci_name)) >= 6
                  AND trim(sc.sci_name) ~ '^[A-Z][a-z]+ [a-z][a-z-]+( [a-z][a-z-]+)?$'
                  AND sc.sci_name NOT ILIKE '% sp.%'
                  AND sc.sci_name NOT ILIKE '% spp.%'
            ),
            ranked AS (
                SELECT
                    taxon_id,
                    sci_name,
                    total_obs,
                    CASE
                        WHEN grp_rn <= 85 THEN 1
                        WHEN is_cites1 = 1 THEN 2
                        WHEN iucn_status IN ('CR', 'EN') THEN 3
                        ELSE 4
                    END AS tier
                FROM valid_sp
            )
            SELECT taxon_id, sci_name, total_obs
            FROM ranked
            WHERE tier <= 3
            ORDER BY tier ASC, total_obs DESC, taxon_id
            LIMIT 2800
            """
        )
        seen_sp: set[str] = set()
        species_raw: list[tuple[int, str, int]] = []
        for tid, sci, obs in cur.fetchall():
            low = sci.lower()
            if low in seen_sp:
                continue
            seen_sp.add(low)
            species_raw.append((int(tid), sci, int(obs)))
            if len(species_raw) >= 2400:
                break
        # Sort by total_obs DESC so ultra-flagships are queried first
        species_raw.sort(key=lambda x: (-x[2], x[0]))
        species_list = [(tid, sci) for tid, sci, _ in species_raw]

        # 2. Top 1,200 distinctive parks:
        #    tiger_reserve, UNESCO/WH/MAB/Ramsar, top national_park by species_count,
        #    then top wildlife_sanctuary / conservation_area / protected_area.
        cur.execute(
            """
            WITH tiered AS (
                SELECT
                    id,
                    name,
                    kind,
                    COALESCE(species_count, 0) AS species_count,
                    CASE
                        WHEN kind = 'tiger_reserve' THEN 1
                        WHEN name ILIKE '%UNESCO%' OR name ILIKE '%World Heritage%'
                          OR name ILIKE '%Biosphere%' OR name ILIKE '%Ramsar%'
                          OR description ILIKE '%UNESCO%' OR description ILIKE '%World Heritage%'
                          OR description ILIKE '%Biosphere Reserve%' OR description ILIKE '%Ramsar%'
                          THEN 2
                        WHEN kind = 'national_park' THEN 3
                        ELSE 4
                    END AS tier
                FROM parks
                WHERE name IS NOT NULL
                  AND length(trim(name)) >= 8
                  AND kind IN ('tiger_reserve', 'national_park', 'wildlife_sanctuary',
                               'conservation_area', 'protected_area', 'reserve_forest')
            )
            SELECT id, name, species_count, tier
            FROM tiered
            ORDER BY tier ASC, species_count DESC, id
            LIMIT 2500
            """
        )
        park_map: dict[str, tuple[list[int], str, int, int]] = {}
        for pid, name, sp_cnt, tier in cur.fetchall():
            cleaned = clean_park_query_name(name)
            if len(cleaned) < 8 or len(cleaned) > 90:
                continue
            low = cleaned.lower()
            if low in GENERIC_PARK_NAMES:
                continue
            # Require at least 2 words for distinctiveness
            if len(low.split()) < 2:
                continue
            # Skip names with strange characters that break title.search syntax
            if any(ch in cleaned for ch in ('"', "|", "\\", "\n", "\r", "{", "}")):
                continue
            if low in park_map:
                ids, orig, best_tier, best_sp = park_map[low]
                if pid not in ids and len(ids) < 5:
                    ids.append(int(pid))
                if (tier, -sp_cnt) < (best_tier, -best_sp):
                    park_map[low] = (ids, cleaned, int(tier), int(sp_cnt))
            else:
                if len(park_map) >= 1200:
                    continue
                park_map[low] = ([int(pid)], cleaned, int(tier), int(sp_cnt))

        # Order parks: tier 1 (tiger reserves) & tier 2 (UNESCO/Ramsar) & highest species_count first
        ordered_parks = sorted(park_map.values(), key=lambda x: (x[2], -x[3], x[0][0]))
        parks_list = [(x[0], x[1]) for x in ordered_parks[:1200]]

        return species_list, parks_list
    finally:
        conn.close()


class RateLimiterState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.remaining: int | None = None
        self.limit: int | None = None
        self.reset_s: int | None = None
        self.last_header_ts: float = 0.0
        self.calls_made: int = 0
        self.credits_used_total: int = 0
        self.errors_429: int = 0
        self.errors_5xx: int = 0
        self.errors_other: int = 0
        self.exhausted: bool = False
        self.stop_reason: str | None = None

    def update_from_headers(self, headers: Any) -> None:
        with self.lock:
            self.calls_made += 1
            rem = headers.get("X-RateLimit-Remaining") or headers.get("x-ratelimit-remaining")
            lim = headers.get("X-RateLimit-Limit") or headers.get("x-ratelimit-limit")
            rst = headers.get("X-RateLimit-Reset") or headers.get("x-ratelimit-reset")
            used = headers.get("X-RateLimit-Credits-Used") or headers.get("x-ratelimit-credits-used")
            if rem is not None:
                try:
                    self.remaining = int(float(rem))
                except ValueError:
                    pass
            if lim is not None:
                try:
                    self.limit = int(float(lim))
                except ValueError:
                    pass
            if rst is not None:
                try:
                    self.reset_s = int(float(rst))
                except ValueError:
                    pass
            if used is not None:
                try:
                    self.credits_used_total += int(float(used))
                except ValueError:
                    pass
            self.last_header_ts = time.monotonic()

    def can_spend(self, needed: int = MIN_REMAINING_BUFFER) -> bool:
        with self.lock:
            if self.exhausted:
                return False
            if self.remaining is None:
                return True
            return self.remaining >= needed

    def estimated_reset_remaining(self) -> int | None:
        with self.lock:
            if self.reset_s is None:
                return None
            elapsed = time.monotonic() - self.last_header_ts
            return max(0, int(self.reset_s - elapsed))

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {
                "calls_made": self.calls_made,
                "credits_used_total": self.credits_used_total,
                "remaining": self.remaining,
                "limit": self.limit,
                "reset_s": self.reset_s,
                "errors_429": self.errors_429,
                "errors_5xx": self.errors_5xx,
                "errors_other": self.errors_other,
                "stop_reason": self.stop_reason,
            }


class PaperStore:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.records: dict[str, dict[str, Any]] = {}  # key = doi or source_id
        self.raw_seen = 0
        self.dupes_merged = 0

    def add(self, rec: dict[str, Any], extra_taxa: list[int] | None = None, extra_parks: list[int] | None = None) -> None:
        key = rec["doi"] if rec["doi"] else f"id:{rec['source_id']}"
        with self.lock:
            self.raw_seen += 1
            if key in self.records:
                self.dupes_merged += 1
                cur = self.records[key]
                # Keep richer fields
                if not cur.get("abstract") and rec.get("abstract"):
                    cur["abstract"] = rec["abstract"]
                if not cur.get("authors") and rec.get("authors"):
                    cur["authors"] = rec["authors"]
                if not cur.get("journal") and rec.get("journal"):
                    cur["journal"] = rec["journal"]
                if not cur.get("oa_url") and rec.get("oa_url"):
                    cur["oa_url"] = rec["oa_url"]
                if rec.get("is_oa"):
                    cur["is_oa"] = True
                if rec.get("cited_by", 0) > cur.get("cited_by", 0):
                    cur["cited_by"] = rec["cited_by"]
                for t in rec.get("topics") or []:
                    if t not in cur["topics"] and len(cur["topics"]) < 8:
                        cur["topics"].append(t)
                if extra_taxa:
                    s = set(cur["direct_taxon_ids"])
                    for tid in extra_taxa:
                        if tid not in s:
                            cur["direct_taxon_ids"].append(tid)
                            s.add(tid)
                if extra_parks:
                    s = set(cur["direct_park_ids"])
                    for pid in extra_parks:
                        if pid not in s:
                            cur["direct_park_ids"].append(pid)
                            s.add(pid)
            else:
                if extra_taxa:
                    rec["direct_taxon_ids"] = list(dict.fromkeys(extra_taxa))
                if extra_parks:
                    rec["direct_park_ids"] = list(dict.fromkeys(extra_parks))
                self.records[key] = rec

    def __len__(self) -> int:
        with self.lock:
            return len(self.records)


class TitleTagger:
    """Fast O(tokens) title matcher for 2,400 species and 1,200 parks."""

    def __init__(self, species_list: list[tuple[int, str]], parks_list: list[tuple[list[int], str]]) -> None:
        self.sp_by_bigram: dict[tuple[str, str], list[tuple[int, str]]] = defaultdict(list)
        for tid, sci in species_list:
            low = sci.lower().strip()
            toks = TOKEN_RE.findall(low)
            if len(toks) >= 2:
                self.sp_by_bigram[(toks[0], toks[1])].append((tid, " " + " ".join(toks) + " "))

        self.park_by_bigram: dict[tuple[str, str], list[tuple[list[int], str]]] = defaultdict(list)
        for pids, pname in parks_list:
            low = pname.lower().strip()
            toks = TOKEN_RE.findall(low)
            if len(toks) >= 2:
                self.park_by_bigram[(toks[0], toks[1])].append((pids, " ".join(toks)))

    def tag_title(self, title: str) -> tuple[list[int], list[int]]:
        low = title.lower()
        toks = TOKEN_RE.findall(low)
        if len(toks) < 2:
            return [], []

        matched_taxa: list[int] = []
        seen_t: set[int] = set()
        matched_parks: list[int] = []
        seen_p: set[int] = set()

        joined = " " + " ".join(toks) + " "
        n = len(toks)
        for i in range(n - 1):
            bg = (toks[i], toks[i + 1])
            cands_sp = self.sp_by_bigram.get(bg)
            if cands_sp:
                for tid, sp_norm in cands_sp:
                    if tid in seen_t:
                        continue
                    if sp_norm in joined:
                        matched_taxa.append(tid)
                        seen_t.add(tid)

            cands_pk = self.park_by_bigram.get(bg)
            if cands_pk:
                for pids, pk_norm in cands_pk:
                    if f" {pk_norm} " in joined:
                        for pid in pids:
                            if pid not in seen_p:
                                matched_parks.append(pid)
                                seen_p.add(pid)

        return matched_taxa, matched_parks


_thread_local = threading.local()


def get_session() -> requests.Session:
    sess = getattr(_thread_local, "session", None)
    if sess is None:
        sess = requests.Session()
        # Explicitly exclude 'br' (brotli) to avoid urllib3/brotli decode failures on large OpenAlex pages
        sess.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Accept-Encoding": "gzip, deflate",
        })
        _thread_local.session = sess
    return sess


def fetch_page(
    params: dict[str, Any],
    rl: RateLimiterState,
    t0: float,
    needed_buffer: int = MIN_REMAINING_BUFFER,
) -> dict[str, Any] | None:
    if time.monotonic() - t0 >= MAX_WALL_SECONDS:
        with rl.lock:
            rl.stop_reason = rl.stop_reason or "wall_clock_limit"
        return None
    if not rl.can_spend(needed_buffer):
        return None

    sess = get_session()
    delay = 2.0
    for attempt in range(4):
        try:
            r = sess.get(OPENALEX_URL, params=params, timeout=(10, 25))
        except requests.RequestException as exc:
            with rl.lock:
                rl.errors_other += 1
            if attempt < 3:
                time.sleep(delay)
                delay *= 2
                continue
            log(f"Request failed permanently: {exc}")
            return None

        rl.update_from_headers(r.headers)

        if r.status_code == 200:
            try:
                return r.json()
            except ValueError:
                with rl.lock:
                    rl.errors_other += 1
                return None

        if r.status_code == 429:
            with rl.lock:
                rl.errors_429 += 1
            rem = rl.remaining
            if rem is not None and rem < needed_buffer:
                with rl.lock:
                    rl.exhausted = True
                    rl.stop_reason = rl.stop_reason or "ratelimit_429"
                return None
            retry_after = r.headers.get("Retry-After")
            wait_s = delay
            if retry_after:
                try:
                    wait_s = min(30.0, float(retry_after))
                except ValueError:
                    pass
            if attempt < 3 and (time.monotonic() - t0 + wait_s) < MAX_WALL_SECONDS:
                time.sleep(wait_s)
                delay = min(30.0, delay * 2)
                continue
            with rl.lock:
                rl.exhausted = True
                rl.stop_reason = rl.stop_reason or "ratelimit_429"
            return None

        if 500 <= r.status_code < 600:
            with rl.lock:
                rl.errors_5xx += 1
            if attempt < 3 and (time.monotonic() - t0 + delay) < MAX_WALL_SECONDS:
                time.sleep(delay)
                delay = min(20.0, delay * 2)
                continue
            return None

        with rl.lock:
            rl.errors_other += 1
        log(f"HTTP {r.status_code} for filter={params.get('filter', '')[:80]}: {r.text[:160]}")
        return None

    return None


def harvest_subfield(
    subfield_id: str,
    label: str,
    max_pages: int,
    store: PaperStore,
    rl: RateLimiterState,
    t0: float,
) -> tuple[str, int, int]:
    """Page-paginate a single subfield (page=1..max_pages, works without API key)."""
    pages_done = 0
    works_added = 0
    for page_num in range(1, min(max_pages, 50) + 1):
        if time.monotonic() - t0 >= MAX_WALL_SECONDS:
            break
        if not rl.can_spend(MIN_REMAINING_RESERVE_FOR_OR):
            break
        params = {
            "filter": f"primary_topic.subfield.id:subfields/{subfield_id},has_doi:true",
            "sort": "cited_by_count:desc",
            "per-page": 200,
            "page": page_num,
            "select": SELECT_FIELDS,
            "mailto": MAILTO,
        }
        data = fetch_page(params, rl, t0, needed_buffer=MIN_REMAINING_RESERVE_FOR_OR)
        if not data:
            break
        results = data.get("results") or []
        if not results:
            break
        for w in results:
            rec = normalize_work(w)
            if rec:
                store.add(rec)
                works_added += 1
        pages_done += 1
        if len(results) < 200:
            break
    log(f"  Subfield {subfield_id} ({label}): {pages_done}/{max_pages} pages, {works_added:,} works")
    return subfield_id, pages_done, works_added


def make_batches(items: list[Any], first_chunk_items: int, first_size: int, rest_size: int) -> list[list[Any]]:
    batches: list[list[Any]] = []
    head = items[:first_chunk_items]
    tail = items[first_chunk_items:]
    for i in range(0, len(head), first_size):
        batches.append(head[i : i + first_size])
    for i in range(0, len(tail), rest_size):
        batches.append(tail[i : i + rest_size])
    return batches


def build_or_filter(names: list[str]) -> str:
    quoted = [f'"{n}"' for n in names]
    return f"title.search:{'|'.join(quoted)},has_doi:true"


def harvest_or_batch(
    flt: str,
    store: PaperStore,
    rl: RateLimiterState,
    t0: float,
    needed_buffer: int = 18,
) -> int:
    # Check URL safety
    if len(quote(flt, safe="")) > 6500:
        return 0
    params = {
        "filter": flt,
        "sort": "cited_by_count:desc",
        "per-page": 200,
        "select": SELECT_FIELDS,
        "mailto": MAILTO,
    }
    data = fetch_page(params, rl, t0, needed_buffer=needed_buffer)
    if not data:
        return 0
    cnt = 0
    for w in data.get("results") or []:
        rec = normalize_work(w)
        if rec:
            store.add(rec)
            cnt += 1
    return cnt


def write_jsonl_gz(store: PaperStore, tagger: TitleTagger, out_path: Path) -> dict[str, Any]:
    """Tag all papers against species/parks and atomically write gzipped JSONL."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")

    with store.lock:
        snapshot_recs = list(store.records.values())

    # Sort deterministically by cited_by desc
    snapshot_recs.sort(key=lambda r: (-r["cited_by"], r["url"]))

    oa_cnt = 0
    abs_cnt = 0
    doi_set: set[str] = set()
    tagged_taxa_papers = 0
    tagged_park_papers = 0
    journals: Counter[str] = Counter()
    topics_ctr: Counter[str] = Counter()
    years: Counter[str] = Counter()

    with gzip.open(tmp_path, "wt", encoding="utf-8", compresslevel=5) as gz:
        for rec in snapshot_recs:
            t_ids, p_ids = tagger.tag_title(rec["title"])
            if t_ids:
                existing = set(rec["direct_taxon_ids"])
                for tid in t_ids:
                    if tid not in existing:
                        rec["direct_taxon_ids"].append(tid)
                        existing.add(tid)
            if p_ids:
                existing = set(rec["direct_park_ids"])
                for pid in p_ids:
                    if pid not in existing:
                        rec["direct_park_ids"].append(pid)
                        existing.add(pid)

            if rec["direct_taxon_ids"]:
                tagged_taxa_papers += 1
            if rec["direct_park_ids"]:
                tagged_park_papers += 1
            if rec["doi"]:
                doi_set.add(rec["doi"])
            if rec["is_oa"]:
                oa_cnt += 1
            if rec["abstract"]:
                abs_cnt += 1
            if rec["journal"]:
                journals[rec["journal"]] += 1
            for tp in rec["topics"]:
                topics_ctr[tp] += 1
            if rec["year"]:
                years[str(rec["year"] // 10 * 10) + "s"] += 1

            gz.write(json.dumps(rec, ensure_ascii=False) + "\n")

    os.replace(tmp_path, out_path)
    return {
        "rows": len(snapshot_recs),
        "unique_dois": len(doi_set),
        "oa_count": oa_cnt,
        "abstract_count": abs_cnt,
        "tagged_taxon_papers": tagged_taxa_papers,
        "tagged_park_papers": tagged_park_papers,
        "top_journals": journals.most_common(10),
        "top_topics": topics_ctr.most_common(10),
        "decades": dict(sorted(years.items())),
        "file_bytes": out_path.stat().st_size,
    }


def main() -> int:
    t0 = time.monotonic()
    log("Loading flagship/threatened species and distinctive parks from Postgres (read-only)...")
    species_list, parks_list = load_species_and_parks()
    log(f"Loaded {len(species_list):,} species and {len(parks_list):,} distinctive parks.")

    tagger = TitleTagger(species_list, parks_list)
    store = PaperStore()
    rl = RateLimiterState()

    # Build OR batches:
    # Species: batches of 35 so top flagships are densely covered per 10-credit title.search call
    species_batches = make_batches([sci for _, sci in species_list], 0, 35, 35)
    # Parks: batches of 25
    park_batches = make_batches([nm for _, nm in parks_list], 0, 25, 25)
    log(f"Prepared {len(species_batches)} species OR-batches and {len(park_batches)} park OR-batches.")

    # Phase 1: 9 Biodiversity Subfields (1 credit/page, max 560 calls = up to 112,000 papers)
    log("Phase 1: Harvesting 9 biodiversity subfields (cursor pagination, 4 workers)...")
    sf_results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = [
            ex.submit(harvest_subfield, sid, label, max_p, store, rl, t0)
            for sid, label, max_p in SUBFIELDS
        ]
        for fut in concurrent.futures.as_completed(futs):
            sf_results.append(fut.result())

    snap1 = rl.snapshot()
    log(
        f"Phase 1 complete in {time.monotonic() - t0:.1f}s: "
        f"{len(store):,} unique papers ({store.raw_seen:,} raw, {store.dupes_merged:,} merged), "
        f"RL rem={snap1['remaining']}, reset={snap1['reset_s']}s, calls={snap1['calls_made']}, credits={snap1['credits_used_total']}"
    )

    # Interleave species and park batches in queues so both get represented even if budget runs out
    sp_idx = 0
    pk_idx = 0
    sp_done = 0
    pk_done = 0
    sp_added = 0
    pk_added = 0
    waited_once = False

    # Run OR-batch helper (sequential for exact 10-credit RL tracking)
    def drain_or_batches(max_sp: int | None = None, max_pk: int | None = None) -> None:
        nonlocal sp_idx, pk_idx, sp_done, pk_done, sp_added, pk_added
        sp_target = len(species_batches) if max_sp is None else min(len(species_batches), sp_idx + max_sp)
        pk_target = len(park_batches) if max_pk is None else min(len(park_batches), pk_idx + max_pk)
        pattern = ("sp", "pk", "sp", "pk")
        pat_i = 0

        while sp_idx < sp_target or pk_idx < pk_target:
            if time.monotonic() - t0 >= MAX_WALL_SECONDS:
                with rl.lock:
                    rl.stop_reason = rl.stop_reason or "wall_clock_limit"
                break
            if not rl.can_spend(MIN_REMAINING_BUFFER + 10):
                break

            kind = pattern[pat_i % len(pattern)]
            pat_i += 1
            if kind == "sp" and sp_idx >= sp_target:
                kind = "pk"
            elif kind == "pk" and pk_idx >= pk_target:
                kind = "sp"

            if kind == "sp":
                flt = build_or_filter(species_batches[sp_idx])
                sp_idx += 1
                cnt = harvest_or_batch(flt, store, rl, t0, needed_buffer=MIN_REMAINING_BUFFER + 10)
                sp_done += 1
                sp_added += cnt
            else:
                flt = build_or_filter(park_batches[pk_idx])
                pk_idx += 1
                cnt = harvest_or_batch(flt, store, rl, t0, needed_buffer=MIN_REMAINING_BUFFER + 10)
                pk_done += 1
                pk_added += cnt

            if (sp_done + pk_done) % 20 == 0 and (sp_done + pk_done) > 0:
                s = rl.snapshot()
                log(
                    f"  OR progress: sp {sp_done}/{len(species_batches)}, pk {pk_done}/{len(park_batches)}, "
                    f"unique={len(store):,}, RL rem={s['remaining']}, reset={s['reset_s']}s"
                )

    # Phase 2/3 Pass A (using remaining Window 1 credits)
    log("Phase 2/3 (Window 1): Running guaranteed species & park OR-batches...")
    drain_or_batches()
    snap2 = rl.snapshot()
    log(
        f"Pass A ended at {time.monotonic() - t0:.1f}s: sp {sp_done}/{len(species_batches)} (+{sp_added:,}), "
        f"pk {pk_done}/{len(park_batches)} (+{pk_added:,}), unique={len(store):,}, "
        f"RL rem={snap2['remaining']}, reset={snap2['reset_s']}s"
    )

    # Checkpoint before any wait so zero progress is ever lost
    if (sp_idx < len(species_batches) or pk_idx < len(park_batches)) and not waited_once:
        est_reset = rl.estimated_reset_remaining()
        elapsed = time.monotonic() - t0
        if est_reset is not None and 0 <= est_reset <= 220 and (elapsed + est_reset + 25) < MAX_WALL_SECONDS:
            log(f"Saving mid-run checkpoint to {OUT_PATH.name} before waiting {est_reset + 4}s for rate-limit reset...")
            ckpt = write_jsonl_gz(store, tagger, OUT_PATH)
            log(f"Checkpoint saved: {ckpt['rows']:,} rows ({ckpt['file_bytes'] / 1e6:.1f} MB).")

            wait_s = est_reset + 4
            log(f"Waiting {wait_s}s for OpenAlex rate-limit window reset...")
            time.sleep(wait_s)
            waited_once = True

            # Reset exhausted flag and probe with the next batch!
            with rl.lock:
                rl.exhausted = False
                rl.remaining = None
                rl.stop_reason = None

            log("Phase 2/3 (Window 2): Resuming remaining species & park OR-batches...")
            drain_or_batches()
            snap3 = rl.snapshot()
            log(
                f"Pass B ended at {time.monotonic() - t0:.1f}s: sp {sp_done}/{len(species_batches)} (+{sp_added:,}), "
                f"pk {pk_done}/{len(park_batches)} (+{pk_added:,}), unique={len(store):,}, "
                f"RL rem={snap3['remaining']}, reset={snap3['reset_s']}s"
            )

    log(f"Finalizing & tagging {len(store):,} unique papers -> {OUT_PATH} ...")
    stats = write_jsonl_gz(store, tagger, OUT_PATH)
    elapsed_total = time.monotonic() - t0
    final_rl = rl.snapshot()

    summary = {
        "output_path": str(OUT_PATH),
        "runtime_s": round(elapsed_total, 1),
        "subfields": {sid: {"pages": p, "works": w} for sid, p, w in sorted(sf_results)},
        "species_batches_done": sp_done,
        "species_batches_total": len(species_batches),
        "species_works_seen": sp_added,
        "park_batches_done": pk_done,
        "park_batches_total": len(park_batches),
        "park_works_seen": pk_added,
        "raw_works_seen": store.raw_seen,
        "dupes_merged": store.dupes_merged,
        "ratelimit": final_rl,
        "stats": stats,
    }
    log("SUMMARY JSON: " + json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
