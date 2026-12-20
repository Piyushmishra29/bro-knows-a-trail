#!/usr/bin/env python3
"""Wave 2 Harvester 2 — Targeted Europe PMC harvest for up to 12,000 unlinked
observed species across all 14 taxon_groups.

Reads READ-ONLY from Postgres (public.species_catalog LEFT JOIN public.species_papers)
and queries Europe PMC in batches of 18-20 quoted binomial sci_names.

Output: /home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/epmc_species_w2.jsonl.gz
"""

from __future__ import annotations

import concurrent.futures
import gzip
import html
import json
import os
import random
import re
import signal
import sys
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import psycopg2
import requests

API_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
USER_AGENT = "BKASWildlife/1.0 (https://broknowsaspot.online; mailto:research@broknowsaspot.online)"
HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json"}

ENV_FILE = Path("/home/piyushmishra/bro-knows-a-trail/db/.env")
OUT_DIR = Path("/home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers")
OUT_FILE = OUT_DIR / "epmc_species_w2.jsonl.gz"

DB_HOST = "127.0.0.1"
DB_PORT = 5435
DB_NAME = "trails"
DB_USER = "trails"

BATCH_SIZE = 20
MAX_WORKERS = 3
REQUEST_TIMEOUT = 25
MAX_RETRIES_PER_BATCH = 6
MAX_ABSTRACT_CHARS = 1200
MAX_TOPICS = 10
PAGE_SIZE = 100
INTER_REQ_DELAY = 0.18
SOFT_DEADLINE_SEC = 660  # 11 minutes

# Target quotas per taxon_group (total ~11,971 <= 12,000)
# Priority order: all Bats & Animals first, then remaining 12 groups interleaved.
GROUP_QUOTAS: list[tuple[str, int | None]] = [
    ("Bats", None),
    ("Animals", None),
    ("Birds", 2500),
    ("Reptiles", 2000),
    ("Amphibians", 1500),
    ("Fish", 1500),
    ("Insects", 288),
    ("Flora", 288),
    ("Fungi", 288),
    ("Mollusks", 288),
    ("Arachnids", 287),
    ("Crustaceans", 287),
    ("Invertebrates", 287),
    ("Microbes & Algae", 287),
]

# Clean 2-word ASCII binomial (optional single-hyphen compounds in specific epithet)
BINOMIAL_RE = re.compile(r"^[A-Z][a-z]+ [a-z]+(?:-[a-z]+)*$")
_TAG_RE = re.compile(r"</?[a-zA-Z][a-zA-Z0-9:_-]*(?:\s+[^<>]*)?/?>")
_WS_RE = re.compile(r"\s+")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([,.;:!?)\]])")
_DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
_YEAR_RE = re.compile(r"\b(1[5-9]\d{2}|20[0-3]\d)\b")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_WORD_TOKEN_RE = re.compile(r"[a-z]+(?:-[a-z]+)*")

EXPECTED_KEYS = {
    "doi",
    "source",
    "source_id",
    "title",
    "authors",
    "year",
    "journal",
    "cited_by",
    "is_oa",
    "oa_url",
    "url",
    "abstract",
    "topics",
    "direct_taxon_ids",
    "direct_park_ids",
}

_print_lock = threading.Lock()
_pause_lock = threading.Lock()
_global_pause_until = 0.0
_thread_local = threading.local()
_stop_event = threading.Event()


def log(msg: str) -> None:
    with _print_lock:
        print(msg, flush=True)


def get_session() -> requests.Session:
    sess = getattr(_thread_local, "session", None)
    if sess is None:
        sess = requests.Session()
        sess.headers.update(HEADERS)
        _thread_local.session = sess
    return sess


def nudge_global_pause(seconds: float) -> None:
    global _global_pause_until
    target = time.monotonic() + seconds
    with _pause_lock:
        if target > _global_pause_until:
            _global_pause_until = target


def wait_global_pause(deadline: float) -> bool:
    """Wait until any global backoff expires. Returns False if stopped or past deadline."""
    while not _stop_event.is_set():
        now = time.monotonic()
        if now >= deadline:
            return False
        with _pause_lock:
            rem = _global_pause_until - now
        if rem <= 0:
            return True
        sleep_for = min(rem, max(0.0, deadline - now), 1.0)
        if sleep_for > 0:
            time.sleep(sleep_for)
    return False


def load_pg_password() -> str:
    if os.environ.get("POSTGRES_PASSWORD"):
        return os.environ["POSTGRES_PASSWORD"]
    with ENV_FILE.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == "POSTGRES_PASSWORD":
                return v.strip().strip('"').strip("'")
    raise RuntimeError(f"POSTGRES_PASSWORD not found in {ENV_FILE}")


def fetch_unlinked_species() -> tuple[
    list[tuple[int, str, str, int, int]],
    dict[str, list[tuple[int, str, str, int, int]]],
]:
    """Read-only Postgres query returning selected species and per-group lists.

    Each tuple: (taxon_id, sci_name, taxon_group, iucn_rank, total_obs)
    """
    pw = load_pg_password()
    conn = psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=pw,
        connect_timeout=15,
    )
    conn.set_session(readonly=True, autocommit=True)
    by_group: dict[str, list[tuple[int, str, str, int, int]]] = {}
    all_selected: list[tuple[int, str, str, int, int]] = []
    try:
        with conn.cursor() as cur:
            for grp, lim in GROUP_QUOTAS:
                cur.execute(
                    """
                    SELECT sc.taxon_id, sc.sci_name, COALESCE(sc.iucn_rank, 4) AS r, sc.total_obs
                    FROM public.species_catalog sc
                    LEFT JOIN (SELECT DISTINCT taxon_id FROM public.species_papers) sp
                      ON sp.taxon_id = sc.taxon_id
                    WHERE sp.taxon_id IS NULL
                      AND sc.total_obs > 0
                      AND sc.taxon_group = %s
                    ORDER BY COALESCE(sc.iucn_rank, 4) ASC, sc.total_obs DESC, sc.taxon_id ASC
                    """,
                    (grp,),
                )
                picked: list[tuple[int, str, str, int, int]] = []
                for tid, sci, r, obs in cur.fetchall():
                    s = (sci or "").strip()
                    if len(s) < 5 or not BINOMIAL_RE.match(s):
                        continue
                    picked.append((int(tid), s, grp, int(r), int(obs)))
                    if lim is not None and len(picked) >= lim:
                        break
                by_group[grp] = picked
                all_selected.extend(picked)
    finally:
        conn.close()
    return all_selected, by_group


def build_batches(
    by_group: dict[str, list[tuple[int, str, str, int, int]]]
) -> list[tuple[int, str, list[tuple[int, str]]]]:
    """Create balanced batches of BATCH_SIZE clean binomials per taxon_group.

    Order: all Bats & Animals batches first, then round-robin across the remaining
    12 groups so every kingdom progresses evenly.
    Returns list of (batch_idx, taxon_group, [(taxon_id, sci_name), ...]).
    """
    grouped_chunks: dict[str, list[list[tuple[int, str]]]] = {}
    for grp, _ in GROUP_QUOTAS:
        items = [(tid, sci) for (tid, sci, _g, _r, _o) in by_group.get(grp, [])]
        chunks = [items[i : i + BATCH_SIZE] for i in range(0, len(items), BATCH_SIZE)]
        grouped_chunks[grp] = chunks

    ordered: list[tuple[str, list[tuple[int, str]]]] = []

    # Priority: Bats and Animals completely first
    for prio_grp in ("Bats", "Animals"):
        for ch in grouped_chunks.get(prio_grp, []):
            ordered.append((prio_grp, ch))

    # Round-robin across the remaining 12 taxon_groups
    rest_groups = [g for g, _ in GROUP_QUOTAS if g not in ("Bats", "Animals")]
    max_len = max((len(grouped_chunks.get(g, [])) for g in rest_groups), default=0)
    for i in range(max_len):
        for g in rest_groups:
            chunks = grouped_chunks.get(g, [])
            if i < len(chunks):
                ordered.append((g, chunks[i]))

    return [(idx, grp, ch) for idx, (grp, ch) in enumerate(ordered)]


def clean_text(val: Any) -> str:
    if not val or not isinstance(val, str):
        return ""
    # Replace closing/opening inline markup without breaking adjacent punctuation,
    # while keeping spaces between separate tags (e.g. <i>Genus</i><i>species</i>).
    s = _TAG_RE.sub(" ", val)
    s = html.unescape(s)
    # Second pass in case HTML entities wrapped tags (e.g. &lt;i&gt;)
    if "<" in s and ">" in s:
        s = _TAG_RE.sub(" ", s)
    s = _WS_RE.sub(" ", s).strip()
    s = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", s)
    return s


def clean_abstract(val: Any) -> str | None:
    s = clean_text(val)
    if not s:
        return None
    if len(s) > MAX_ABSTRACT_CHARS:
        cut = s[: MAX_ABSTRACT_CHARS - 3]
        sp = cut.rfind(" ")
        if sp > MAX_ABSTRACT_CHARS - 120:
            cut = cut[:sp]
        cut = cut.rstrip(" ,;:-")
        s = cut + "..."
    return s


def normalize_doi(raw: Any) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    s = _DOI_PREFIX_RE.sub("", s).strip().rstrip(".").lower()
    if not s or not s.startswith("10.") or "/" not in s:
        return None
    if any(ch.isspace() for ch in s):
        return None
    return s


def normalize_authors(rec: dict[str, Any]) -> str | None:
    raw_str = rec.get("authorString")
    parts: list[str] = []
    if isinstance(raw_str, str) and raw_str.strip():
        cleaned = clean_text(raw_str).rstrip(".")
        parts = [p.strip().rstrip(".") for p in cleaned.split(",") if p.strip().rstrip(".")]
    else:
        auth_list = (rec.get("authorList") or {}).get("author") or []
        if isinstance(auth_list, list):
            for a in auth_list:
                if not isinstance(a, dict):
                    continue
                name = a.get("fullName") or a.get("collectiveName")
                if not name:
                    ln = a.get("lastName") or ""
                    ini = a.get("initials") or a.get("firstName") or ""
                    name = f"{ln} {ini}".strip()
                name = clean_text(name)
                if name:
                    parts.append(name)
    if not parts:
        return None
    if len(parts) > 5:
        return ", ".join(parts[:5]) + " et al."
    return ", ".join(parts)


def parse_year(rec: dict[str, Any]) -> int | None:
    candidates = [
        rec.get("pubYear"),
        (rec.get("journalInfo") or {}).get("yearOfPublication"),
        rec.get("firstPublicationDate"),
        (rec.get("journalInfo") or {}).get("printPublicationDate"),
    ]
    for c in candidates:
        if c is None:
            continue
        if isinstance(c, int) and 1500 <= c <= 2030:
            return c
        m = _YEAR_RE.search(str(c))
        if m:
            y = int(m.group(1))
            if 1500 <= y <= 2030:
                return y
    return None


def extract_journal(rec: dict[str, Any]) -> str | None:
    ji = rec.get("journalInfo") or {}
    j = ji.get("journal") or {}
    candidates = [
        j.get("title"),
        rec.get("journalTitle"),
        j.get("isoabbreviation"),
        j.get("medlineAbbreviation"),
        (rec.get("bookOrReportDetails") or {}).get("publisher"),
    ]
    for c in candidates:
        s = clean_text(c)
        if s:
            return s
    if rec.get("source") == "PPR":
        return "Preprint"
    return None


def is_http_url(url: Any) -> bool:
    return isinstance(url, str) and (url.startswith("https://") or url.startswith("http://"))


def extract_oa_and_url(
    rec: dict[str, Any], doi: str | None, src: str | None, rid: str | None, pmcid: str | None
) -> tuple[bool, str | None, str | None]:
    is_oa = False
    oa_url: str | None = None

    if pmcid:
        is_oa = True
        oa_url = f"https://europepmc.org/article/PMC/{pmcid}"

    if str(rec.get("isOpenAccess") or "").upper() == "Y":
        is_oa = True

    full_urls = ((rec.get("fullTextUrlList") or {}).get("fullTextUrl")) or []
    if not isinstance(full_urls, list):
        full_urls = []

    if is_oa and not oa_url:
        preferred: list[tuple[int, str]] = []
        for entry in full_urls:
            if not isinstance(entry, dict):
                continue
            u = (entry.get("url") or "").strip()
            if not is_http_url(u):
                continue
            avail_code = str(entry.get("availabilityCode") or "").upper()
            avail = str(entry.get("availability") or "").lower()
            doc_style = str(entry.get("documentStyle") or "").lower()
            site = str(entry.get("site") or "").lower()
            if avail_code == "OA" or "open access" in avail:
                score = 1
                if "europepmc" in site or "pmc" in site:
                    score = 5
                elif doc_style == "pdf":
                    score = 4
                elif doc_style == "html":
                    score = 3
                preferred.append((score, u))
            elif avail_code == "F" or "free" in avail:
                score = 2 if ("europepmc" in site or "pmc" in site) else 0
                preferred.append((score, u))
        if preferred:
            preferred.sort(key=lambda x: x[0], reverse=True)
            oa_url = preferred[0][1]

    url: str | None = None
    if doi:
        url = f"https://doi.org/{doi}"
    elif pmcid:
        url = f"https://europepmc.org/article/PMC/{pmcid}"
    elif src and rid:
        url = f"https://europepmc.org/article/{src}/{rid}"
    else:
        for entry in full_urls:
            if isinstance(entry, dict):
                u = (entry.get("url") or "").strip()
                if is_http_url(u):
                    url = u
                    break

    if is_oa and not oa_url and url:
        oa_url = url

    return is_oa, oa_url, url


def extract_topics(rec: dict[str, Any], taxon_group: str) -> list[str]:
    seen_low: set[str] = set()
    out: list[str] = []

    def add(val: Any) -> None:
        if len(out) >= MAX_TOPICS:
            return
        s = clean_text(val)
        if not s or len(s) > 80:
            return
        low = s.lower()
        if low in seen_low:
            return
        seen_low.add(low)
        out.append(s)

    add(taxon_group)

    kw_list = (rec.get("keywordList") or {}).get("keyword") or []
    if isinstance(kw_list, list):
        for kw in kw_list:
            add(kw)

    mesh_list = (rec.get("meshHeadingList") or {}).get("meshHeading") or []
    if isinstance(mesh_list, list):
        # Major MeSH headings first
        for mh in mesh_list:
            if isinstance(mh, dict) and str(mh.get("majorTopic_YN") or "").upper() == "Y":
                add(mh.get("descriptorName"))
        for mh in mesh_list:
            if isinstance(mh, dict) and str(mh.get("majorTopic_YN") or "").upper() != "Y":
                add(mh.get("descriptorName"))

    return out


def match_direct_taxon_ids(
    full_title: str,
    full_abstract: str,
    target_by_low: dict[str, list[int]],
    batch_by_low: dict[str, list[int]],
) -> tuple[list[int], int]:
    """Match lowercase 2-word binomial sci_names in the cleaned full title + abstract.

    Returns (sorted_unique_taxon_ids, count_of_batch_species_hits).
    Uses token bigram sliding window so overlapping pairs are never missed and
    matching against all 11,971 target species runs in microseconds per paper.
    """
    blob = (full_title + " " + full_abstract).lower()
    words = _WORD_TOKEN_RE.findall(blob)
    matched: set[int] = set()
    batch_hits: set[int] = set()

    for i in range(len(words) - 1):
        pair = f"{words[i]} {words[i + 1]}"
        tids = target_by_low.get(pair)
        if tids:
            matched.update(tids)
            if pair in batch_by_low:
                batch_hits.update(batch_by_low[pair])

    return sorted(matched), len(batch_hits)


def transform_record(
    rec: dict[str, Any],
    taxon_group: str,
    target_by_low: dict[str, list[int]],
    batch_by_low: dict[str, list[int]],
) -> tuple[dict[str, Any] | None, int]:
    full_title = clean_text(rec.get("title"))
    if not full_title:
        return None, 0

    full_abstract = clean_text(rec.get("abstractText"))
    abstract = clean_abstract(full_abstract) if full_abstract else None

    doi = normalize_doi(rec.get("doi"))
    src = str(rec.get("source") or "").strip() or None
    rid = str(rec.get("id") or "").strip() or None
    pmcid = str(rec.get("pmcid") or "").strip() or None
    source_id = pmcid or (f"{src}:{rid}" if src and rid else rid)

    is_oa, oa_url, url = extract_oa_and_url(rec, doi, src, rid, pmcid)
    if not url or not is_http_url(url):
        return None, 0

    try:
        cited_by = int(rec.get("citedByCount") or 0)
        if cited_by < 0:
            cited_by = 0
    except (TypeError, ValueError):
        cited_by = 0

    direct_taxon_ids, n_batch_hits = match_direct_taxon_ids(
        full_title, full_abstract, target_by_low, batch_by_low
    )

    out = {
        "doi": doi,
        "source": "europepmc",
        "source_id": source_id,
        "title": full_title,
        "authors": normalize_authors(rec),
        "year": parse_year(rec),
        "journal": extract_journal(rec),
        "cited_by": cited_by,
        "is_oa": bool(is_oa),
        "oa_url": oa_url if is_http_url(oa_url) else None,
        "url": url,
        "abstract": abstract,
        "topics": extract_topics(rec, taxon_group),
        "direct_taxon_ids": direct_taxon_ids,
        "direct_park_ids": [],
    }
    return out, n_batch_hits


def dedup_key(rec: dict[str, Any]) -> str:
    if rec.get("doi"):
        return f"doi:{rec['doi']}"
    if rec.get("source_id"):
        return f"sid:{rec['source_id']}"
    norm_t = _NON_ALNUM_RE.sub(" ", rec["title"].lower()).strip()
    return f"t:{norm_t}:{rec.get('year') or ''}"


def merge_record(dst: dict[str, Any], src: dict[str, Any]) -> None:
    if src["direct_taxon_ids"]:
        if dst["direct_taxon_ids"]:
            merged = set(dst["direct_taxon_ids"])
            merged.update(src["direct_taxon_ids"])
            dst["direct_taxon_ids"] = sorted(merged)
        else:
            dst["direct_taxon_ids"] = list(src["direct_taxon_ids"])

    if not dst["doi"] and src["doi"]:
        dst["doi"] = src["doi"]
        dst["url"] = f"https://doi.org/{src['doi']}"
    if not dst["source_id"] and src["source_id"]:
        dst["source_id"] = src["source_id"]
    if not dst["authors"] and src["authors"]:
        dst["authors"] = src["authors"]
    if dst["year"] is None and src["year"] is not None:
        dst["year"] = src["year"]
    if not dst["journal"] and src["journal"]:
        dst["journal"] = src["journal"]
    if src["cited_by"] > dst["cited_by"]:
        dst["cited_by"] = src["cited_by"]
    if src["is_oa"]:
        dst["is_oa"] = True
    if not dst["oa_url"] and src["oa_url"]:
        dst["oa_url"] = src["oa_url"]
    elif src["oa_url"] and dst["oa_url"] and "europepmc.org/article/PMC/" in src["oa_url"] and "europepmc.org/article/PMC/" not in dst["oa_url"]:
        dst["oa_url"] = src["oa_url"]
    if src["abstract"] and (not dst["abstract"] or len(src["abstract"]) > len(dst["abstract"])):
        dst["abstract"] = src["abstract"]

    if src["topics"] and len(dst["topics"]) < MAX_TOPICS:
        seen = {t.lower() for t in dst["topics"]}
        for t in src["topics"]:
            if t.lower() not in seen:
                dst["topics"].append(t)
                seen.add(t.lower())
                if len(dst["topics"]) >= MAX_TOPICS:
                    break


def fetch_batch(
    batch_idx: int,
    taxon_group: str,
    species_batch: list[tuple[int, str]],
    target_by_low: dict[str, list[int]],
    deadline: float,
    stats: dict[str, Any],
) -> tuple[bool, int, int, str, list[dict[str, Any]], int]:
    """Query Europe PMC for one batch of 18-20 quoted sci_names.

    Returns (ok, batch_idx, hit_count, taxon_group, transformed_records, batch_taxon_hits).
    """
    query = " OR ".join(f'TITLE_ABS:"{sci}"' for _, sci in species_batch)
    params = {
        "query": query,
        "pageSize": PAGE_SIZE,
        "resultType": "core",
        "sort": "CITED desc",
        "format": "json",
    }

    batch_by_low: dict[str, list[int]] = defaultdict(list)
    for tid, sci in species_batch:
        batch_by_low[sci.lower()].append(tid)

    sess = get_session()

    for attempt in range(1, MAX_RETRIES_PER_BATCH + 1):
        if not wait_global_pause(deadline):
            return False, batch_idx, 0, taxon_group, [], 0

        try:
            resp = sess.get(API_URL, params=params, timeout=REQUEST_TIMEOUT)
        except requests.RequestException as exc:
            stats["net_errors"] += 1
            wait = min(30.0, (2.0 ** attempt) + random.uniform(0.3, 1.2))
            if attempt == MAX_RETRIES_PER_BATCH:
                log(f"[batch {batch_idx}] {taxon_group} network error final: {exc}")
                return False, batch_idx, 0, taxon_group, [], 0
            time.sleep(min(wait, max(0.1, deadline - time.monotonic())))
            continue

        status = resp.status_code
        if status == 200:
            try:
                data = resp.json()
            except ValueError:
                stats["json_errors"] += 1
                wait = min(20.0, (2.0 ** attempt) + random.uniform(0.2, 0.8))
                if attempt == MAX_RETRIES_PER_BATCH:
                    return False, batch_idx, 0, taxon_group, [], 0
                time.sleep(min(wait, max(0.1, deadline - time.monotonic())))
                continue

            hit_count = int(data.get("hitCount") or 0)
            results = (data.get("resultList") or {}).get("result") or []
            records: list[dict[str, Any]] = []
            batch_hits_total = 0
            for raw_rec in results:
                if not isinstance(raw_rec, dict):
                    continue
                rec, n_bh = transform_record(raw_rec, taxon_group, target_by_low, batch_by_low)
                if rec is not None:
                    records.append(rec)
                    batch_hits_total += n_bh

            # Polite spacing between requests on this worker
            time.sleep(INTER_REQ_DELAY + random.uniform(0.02, 0.12))
            return True, batch_idx, hit_count, taxon_group, records, batch_hits_total

        if status in (429, 500, 502, 503, 504):
            stats[f"http_{status}"] += 1
            retry_after = resp.headers.get("Retry-After")
            wait = min(40.0, (2.0 ** attempt) * 1.25 + random.uniform(0.4, 1.5))
            if retry_after:
                try:
                    wait = max(wait, min(60.0, float(retry_after)))
                except ValueError:
                    pass
            if status in (429, 503):
                nudge_global_pause(min(wait * 0.6, 15.0))
            if attempt == MAX_RETRIES_PER_BATCH:
                log(f"[batch {batch_idx}] {taxon_group} HTTP {status} exhausted retries")
                return False, batch_idx, 0, taxon_group, [], 0
            time.sleep(min(wait, max(0.1, deadline - time.monotonic())))
            continue

        # Non-retryable client error (e.g. 400)
        stats[f"http_{status}"] += 1
        log(f"[batch {batch_idx}] {taxon_group} non-retryable HTTP {status}: {resp.text[:200]}")
        return False, batch_idx, 0, taxon_group, [], 0

    return False, batch_idx, 0, taxon_group, [], 0


def validate_record(rec: dict[str, Any]) -> None:
    if set(rec.keys()) != EXPECTED_KEYS:
        raise ValueError(f"Key mismatch: {set(rec.keys()) ^ EXPECTED_KEYS}")
    if rec["source"] != "europepmc":
        raise ValueError(f"Bad source: {rec['source']}")
    if not isinstance(rec["title"], str) or not rec["title"].strip():
        raise ValueError("Empty title")
    if rec["doi"] is not None:
        d = rec["doi"]
        if not isinstance(d, str) or d != d.strip().lower() or not d.startswith("10.") or "/" not in d:
            raise ValueError(f"Bad DOI: {d!r}")
    if rec["year"] is not None and not isinstance(rec["year"], int):
        raise ValueError(f"Bad year: {rec['year']!r}")
    if not isinstance(rec["cited_by"], int) or rec["cited_by"] < 0:
        raise ValueError(f"Bad cited_by: {rec['cited_by']!r}")
    if not isinstance(rec["is_oa"], bool):
        raise ValueError(f"Bad is_oa: {rec['is_oa']!r}")
    if rec["oa_url"] is not None and not is_http_url(rec["oa_url"]):
        raise ValueError(f"Bad oa_url: {rec['oa_url']!r}")
    if not is_http_url(rec["url"]):
        raise ValueError(f"Bad url: {rec['url']!r}")
    if rec["abstract"] is not None:
        a = rec["abstract"]
        if not isinstance(a, str) or len(a) > MAX_ABSTRACT_CHARS:
            raise ValueError(f"Bad abstract length: {len(str(a))}")
        if "<" in a and _TAG_RE.search(a):
            raise ValueError(f"Unstripped tag in abstract: {a[:120]!r}")
    if not isinstance(rec["topics"], list) or not all(isinstance(t, str) for t in rec["topics"]):
        raise ValueError("Bad topics")
    if not isinstance(rec["direct_taxon_ids"], list) or not all(isinstance(x, int) for x in rec["direct_taxon_ids"]):
        raise ValueError("Bad direct_taxon_ids")
    if rec["direct_taxon_ids"] != sorted(set(rec["direct_taxon_ids"])):
        raise ValueError("direct_taxon_ids not sorted unique")
    if rec["direct_park_ids"] != []:
        raise ValueError("Bad direct_park_ids")


def write_output_atomic(records: list[dict[str, Any]]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = OUT_DIR / f".{OUT_FILE.name}.tmp.{os.getpid()}"
    try:
        with gzip.open(tmp_path, "wt", encoding="utf-8", compresslevel=6) as gz:
            for rec in records:
                validate_record(rec)
                gz.write(json.dumps(rec, ensure_ascii=False) + "\n")
            gz.flush()
        with tmp_path.open("rb") as f:
            os.fsync(f.fileno())
        os.replace(tmp_path, OUT_FILE)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def handle_sigterm(_signum: int, _frame: Any) -> None:
    log("Signal received; stopping new batches and flushing collected papers...")
    _stop_event.set()


def main() -> int:
    signal.signal(signal.SIGTERM, handle_sigterm)
    signal.signal(signal.SIGINT, handle_sigterm)

    t0 = time.monotonic()
    deadline = t0 + SOFT_DEADLINE_SEC

    log("Querying Postgres READ-ONLY for up to 12,000 unlinked observed species...")
    all_selected, by_group = fetch_unlinked_species()

    tid_to_group: dict[int, str] = {}
    target_by_low: dict[str, list[int]] = defaultdict(list)
    for tid, sci, grp, _rank, _obs in all_selected:
        tid_to_group[tid] = grp
        target_by_low[sci.lower()].append(tid)

    log(f"Selected {len(all_selected)} clean binomial unlinked species across {len(by_group)} taxon_groups:")
    for grp, _ in GROUP_QUOTAS:
        log(f"  {grp:18s}: {len(by_group.get(grp, [])):5d}")

    batches = build_batches(by_group)
    log(f"Built {len(batches)} batches (size <= {BATCH_SIZE}). Starting {MAX_WORKERS} workers (soft deadline {SOFT_DEADLINE_SEC}s)...")

    dedup: dict[str, dict[str, Any]] = {}
    raw_seen = 0
    batches_ok = 0
    batches_failed = 0
    batches_skipped = 0
    batches_ok_by_group: Counter[str] = Counter()
    batches_total_by_group: Counter[str] = Counter(grp for _, grp, _ in batches)
    stats: Counter[str] = Counter()
    stats_lock = threading.Lock()
    zero_hit_batches = 0
    high_hit_batches = 0

    # Clean up unused stats helper note: worker_stats is already per-batch dict

    worker_stats: list[dict[str, int]] = [defaultdict(int) for _ in range(len(batches))]

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        in_flight: dict[concurrent.futures.Future[Any], tuple[int, str]] = {}
        batch_iter = iter(batches)
        exhausted = False

        while in_flight or not exhausted:
            # Submit up to MAX_WORKERS active jobs if before deadline
            while not exhausted and len(in_flight) < MAX_WORKERS:
                if _stop_event.is_set() or time.monotonic() >= deadline:
                    batches_skipped += sum(1 for _ in batch_iter)
                    exhausted = True
                    break
                try:
                    b_idx, b_grp, b_species = next(batch_iter)
                except StopIteration:
                    exhausted = True
                    break
                fut = ex.submit(
                    fetch_batch,
                    b_idx,
                    b_grp,
                    b_species,
                    target_by_low,
                    deadline,
                    worker_stats[b_idx],
                )
                in_flight[fut] = (b_idx, b_grp)

            if not in_flight:
                break

            done, _ = concurrent.futures.wait(
                in_flight.keys(),
                timeout=5.0,
                return_when=concurrent.futures.FIRST_COMPLETED,
            )
            for fut in done:
                b_idx, b_grp = in_flight.pop(fut)
                try:
                    ok, _idx, hit_count, grp, recs, _nbh = fut.result()
                except Exception as exc:
                    batches_failed += 1
                    log(f"[batch {b_idx}] {b_grp} unexpected exception: {exc}")
                    continue

                if ok:
                    batches_ok += 1
                    batches_ok_by_group[grp] += 1
                    if hit_count == 0:
                        zero_hit_batches += 1
                    elif hit_count > PAGE_SIZE:
                        high_hit_batches += 1
                    raw_seen += len(recs)
                    for rec in recs:
                        k = dedup_key(rec)
                        existing = dedup.get(k)
                        if existing is None:
                            dedup[k] = rec
                        else:
                            merge_record(existing, rec)
                else:
                    batches_failed += 1

                total_done = batches_ok + batches_failed
                if total_done % 50 == 0 or total_done == len(batches):
                    elapsed = time.monotonic() - t0
                    log(
                        f"Progress: {total_done}/{len(batches)} batches "
                        f"(ok={batches_ok}, fail={batches_failed}) | "
                        f"raw={raw_seen}, unique={len(dedup)} | elapsed={elapsed:.1f}s"
                    )

    for ws in worker_stats:
        for k, v in ws.items():
            with stats_lock:
                stats[k] += v

    records = list(dedup.values())
    # Stable high-value ordering: cited_by desc, then year desc
    records.sort(key=lambda r: (r["cited_by"], r["year"] or 0), reverse=True)

    log(f"Validating and writing {len(records)} deduplicated records atomically to {OUT_FILE}...")
    write_output_atomic(records)

    # Compute exact verified stats
    unique_dois = len({r["doi"] for r in records if r["doi"]})
    oa_count = sum(1 for r in records if r["is_oa"])
    oa_url_count = sum(1 for r in records if r["oa_url"])
    abs_count = sum(1 for r in records if r["abstract"])
    linked_papers = sum(1 for r in records if r["direct_taxon_ids"])
    all_matched_tids: set[int] = set()
    matched_by_group: Counter[str] = Counter()
    journal_counts: Counter[str] = Counter()
    for r in records:
        if r["journal"]:
            journal_counts[r["journal"]] += 1
        for tid in r["direct_taxon_ids"]:
            if tid not in all_matched_tids:
                all_matched_tids.add(tid)
                g = tid_to_group.get(tid)
                if g:
                    matched_by_group[g] += 1

    elapsed = time.monotonic() - t0
    size_mb = OUT_FILE.stat().st_size / (1024 * 1024)

    summary = {
        "output_file": str(OUT_FILE),
        "file_size_mb": round(size_mb, 2),
        "runtime_sec": round(elapsed, 1),
        "selected_species": len(all_selected),
        "batches_total": len(batches),
        "batches_ok": batches_ok,
        "batches_failed": batches_failed,
        "batches_skipped": batches_skipped,
        "zero_hit_batches": zero_hit_batches,
        "high_hit_batches_gt_100": high_hit_batches,
        "raw_records_seen": raw_seen,
        "unique_records": len(records),
        "unique_dois": unique_dois,
        "oa_count": oa_count,
        "oa_url_count": oa_url_count,
        "abstract_count": abs_count,
        "papers_with_direct_taxon_ids": linked_papers,
        "distinct_direct_taxon_ids_matched": len(all_matched_tids),
        "errors": dict(stats),
        "per_group": {
            grp: {
                "selected": len(by_group.get(grp, [])),
                "batches_done": f"{batches_ok_by_group[grp]}/{batches_total_by_group[grp]}",
                "distinct_matched": matched_by_group[grp],
                "match_pct": round(100.0 * matched_by_group[grp] / max(1, len(by_group.get(grp, []))), 1),
            }
            for grp, _ in GROUP_QUOTAS
        },
        "top_journals": journal_counts.most_common(12),
    }

    log("=== FINAL SUMMARY ===")
    log(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
