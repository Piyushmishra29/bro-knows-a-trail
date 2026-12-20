#!/usr/bin/env python3
"""
Wave 2 Harvester 5:
  Part A: PLOS 100% Open Access Solr API (https://api.plos.org/search)
          Targeting biodiversity, wildlife, ecology, taxonomy, conservation,
          marine biology, botany/plant science, mycology/fungi, entomology,
          ornithology, herpetology (amphibians + reptiles), ichthyology (fish),
          and protected-area research (CC-BY 4.0 full abstracts & free PDFs).
          Target: 30,000–50,000 unique 100%-OA papers.
  Part B: bioRxiv Continuation (2020–2021 full + remaining 2022–2026 windows)
          across ecology, evolutionary_biology, zoology, plant_biology,
          animal_behavior_and_cognition. Deduplicates against existing
          biorxiv_parks.jsonl.gz so only net-new preprints are written.

Output (atomic os.replace):
  /home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/biorxiv_plos_w2.jsonl.gz
"""

from __future__ import annotations

import collections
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
from pathlib import Path
from typing import Any

import requests

EXISTING_BIORXIV_PATH = Path(
    "/home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/biorxiv_parks.jsonl.gz"
)
OUT_PATH = Path(
    "/home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/biorxiv_plos_w2.jsonl.gz"
)

USER_AGENT = (
    "BKASWildlife/1.0 (https://broknowsaspot.online; mailto:research@broknowsaspot.online)"
)

PLOS_URL = "https://api.plos.org/search"
PLOS_FIELDS = (
    "id,title_display,author_display,publication_date,journal,"
    "abstract,subject,counter_total_all"
)

BIORXIV_BASE = "https://api.biorxiv.org/details/biorxiv"

# (stream_label, solr_query, per_stream_cap)
# Ordered highest-purity wildlife/biodiversity streams first.
PLOS_STREAMS: list[tuple[str, str, int]] = [
    ("Biodiversity", 'subject:"Biodiversity"', 2500),
    ("Conservation science", 'subject:"Conservation science"', 4000),
    ("Wildlife", 'subject:"Wildlife"', 1500),
    ("Endangered species", 'subject:"Endangered species"', 500),
    ("Protected areas", 'title:"national park" OR title:"protected area" OR title:"wildlife sanctuary" OR title:"nature reserve" OR title:"biosphere reserve" OR abstract:"national park" OR abstract:"protected area"', 3000),
    ("Ornithology", 'subject:"Ornithology"', 1000),
    ("Coral reefs", 'subject:"Coral reefs"', 1500),
    ("Wetlands", 'subject:"Wetlands"', 1000),
    ("Amphibians", 'subject:"Amphibians"', 1600),
    ("Reptiles", 'subject:"Reptiles"', 1500),
    ("Species diversity", 'subject:"Species diversity"', 5000),
    ("Marine biology", 'subject:"Marine biology"', 5000),
    ("Forests", 'subject:"Forests"', 4000),
    ("Ecosystems", 'subject:"Ecosystems"', 7000),
    ("Birds", 'subject:"Birds"', 3500),
    ("Fish", 'subject:"Fish"', 3000),
    ("Taxonomy", 'subject:"Taxonomy"', 4500),
    ("Ecology", 'subject:"Ecology"', 6500),
    ("Mycology", 'subject:"Mycology"', 2500),
    ("Fungi", 'subject:"Fungi"', 2000),
    ("Entomology", 'subject:"Entomology"', 3000),
    ("Invertebrates", 'subject:"Invertebrates"', 3000),
    ("Plant science", 'subject:"Plant science"', 3000),
    ("Animal behavior", 'subject:"Animal behavior"', 2500),
    ("Evolutionary biology", 'subject:"Evolutionary biology"', 2500),
    ("Phylogenetics", 'subject:"Phylogenetics"', 2500),
    ("Zoology", 'subject:"Zoology"', 3000),
]

# bioRxiv continuation shards:
# - Full 2020 & 2021 for all 5 categories
# - Remaining 2022–2026 tail windows where biorxiv_parks.jsonl.gz stopped early
#   (zoology already covered through Dec for 2022–2026)
BIORXIV_SHARDS: list[tuple[str, str, str, str, int]] = [
    # (slug, label, start_date, end_date, per_shard_cap)
    # --- Priority 1: Full 2020 & 2021 ---
    ("ecology", "Ecology", "2020-01-01", "2020-12-31", 3000),
    ("evolutionary_biology", "Evolutionary Biology", "2020-01-01", "2020-12-31", 3000),
    ("zoology", "Zoology", "2020-01-01", "2020-12-31", 2000),
    ("plant_biology", "Plant Biology", "2020-01-01", "2020-12-31", 3000),
    ("animal_behavior_and_cognition", "Animal Behavior and Cognition", "2020-01-01", "2020-12-31", 2000),
    ("ecology", "Ecology", "2021-01-01", "2021-12-31", 3000),
    ("evolutionary_biology", "Evolutionary Biology", "2021-01-01", "2021-12-31", 3000),
    ("zoology", "Zoology", "2021-01-01", "2021-12-31", 2000),
    ("plant_biology", "Plant Biology", "2021-01-01", "2021-12-31", 3000),
    ("animal_behavior_and_cognition", "Animal Behavior and Cognition", "2021-01-01", "2021-12-31", 2000),
    # --- Priority 2: Remaining 2022–2026 tail windows ---
    ("ecology", "Ecology", "2026-04-01", "2026-12-31", 3000),
    ("evolutionary_biology", "Evolutionary Biology", "2026-04-01", "2026-12-31", 3000),
    ("plant_biology", "Plant Biology", "2026-05-01", "2026-12-31", 3000),
    ("animal_behavior_and_cognition", "Animal Behavior and Cognition", "2026-09-01", "2026-12-31", 1500),
    ("ecology", "Ecology", "2025-05-01", "2025-12-31", 3000),
    ("evolutionary_biology", "Evolutionary Biology", "2025-05-01", "2025-12-31", 3000),
    ("plant_biology", "Plant Biology", "2025-06-01", "2025-12-31", 3000),
    ("animal_behavior_and_cognition", "Animal Behavior and Cognition", "2025-10-01", "2025-12-31", 1500),
    ("ecology", "Ecology", "2024-05-01", "2024-12-31", 3000),
    ("evolutionary_biology", "Evolutionary Biology", "2024-04-01", "2024-12-31", 3000),
    ("plant_biology", "Plant Biology", "2024-05-01", "2024-12-31", 3000),
    ("animal_behavior_and_cognition", "Animal Behavior and Cognition", "2024-10-01", "2024-12-31", 1500),
    ("ecology", "Ecology", "2023-05-01", "2023-12-31", 3000),
    ("evolutionary_biology", "Evolutionary Biology", "2023-04-01", "2023-12-31", 3000),
    ("plant_biology", "Plant Biology", "2023-05-01", "2023-12-31", 3000),
    ("animal_behavior_and_cognition", "Animal Behavior and Cognition", "2023-11-01", "2023-12-31", 1500),
    ("ecology", "Ecology", "2022-05-01", "2022-12-31", 3000),
    ("evolutionary_biology", "Evolutionary Biology", "2022-04-01", "2022-12-31", 3000),
    ("plant_biology", "Plant Biology", "2022-06-01", "2022-12-31", 3000),
    ("animal_behavior_and_cognition", "Animal Behavior and Cognition", "2022-11-01", "2022-12-31", 1500),
]

TAG_RE = re.compile(r"</?[a-zA-Z!][^>]*>")
WS_RE = re.compile(r"\s+")
DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.I)

SCHEMA_KEYS = (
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
)

_STOP_EVENT = threading.Event()
_TLS = threading.local()


def _handle_signal(signum: int, _frame: Any) -> None:
    log(f"Received signal {signum}; shutting down gracefully and writing collected records...")
    _STOP_EVENT.set()


def log(msg: str) -> None:
    ts = time.strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def get_session() -> requests.Session:
    sess = getattr(_TLS, "session", None)
    if sess is None:
        sess = requests.Session()
        sess.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        _TLS.session = sess
    return sess


def clean_text(val: Any, max_len: int | None = None) -> str | None:
    if val is None:
        return None
    if isinstance(val, list):
        val = " ".join(str(x) for x in val if x is not None)
    s = str(val)
    if not s:
        return None
    s = html.unescape(s)
    s = TAG_RE.sub(" ", s)
    s = html.unescape(s)
    s = TAG_RE.sub(" ", s)
    s = WS_RE.sub(" ", s).strip()
    if not s:
        return None
    if max_len is not None and len(s) > max_len:
        cut = s[: max_len - 1]
        sp = cut.rfind(" ")
        if sp > max_len * 0.7:
            cut = cut[:sp]
        s = cut.rstrip(" ,;:-") + "…"
    return s


def norm_doi(val: Any) -> str | None:
    if not val:
        return None
    s = str(val).strip()
    s = DOI_PREFIX_RE.sub("", s).strip().lower()
    if not s or not s.startswith("10.") or "/" not in s:
        return None
    return s


def safe_year(val: Any) -> int | None:
    if val is None:
        return None
    m = re.search(r"(19|20)\d{2}", str(val))
    if m:
        yr = int(m.group(0))
        if 1900 <= yr <= 2030:
            return yr
    return None


def format_authors_list(authors: Any) -> str | None:
    if not authors:
        return None
    if isinstance(authors, str):
        parts = [clean_text(p) for p in re.split(r"[;]", authors)]
    elif isinstance(authors, list):
        parts = [clean_text(p) for p in authors]
    else:
        return None
    clean_parts = [p for p in parts if p]
    if not clean_parts:
        return None
    if len(clean_parts) > 4:
        return ", ".join(clean_parts[:3]) + " et al."
    return ", ".join(clean_parts)


def http_get_json(
    url: str,
    params: dict[str, Any] | None = None,
    timeout: float = 24.0,
    max_retries: int = 4,
    deadline: float | None = None,
) -> dict[str, Any] | None:
    sess = get_session()
    for attempt in range(max_retries):
        if _STOP_EVENT.is_set():
            return None
        if deadline is not None and time.monotonic() >= deadline:
            return None
        try:
            resp = sess.get(url, params=params, timeout=timeout)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (429, 500, 502, 503, 504):
                ra = resp.headers.get("Retry-After")
                if ra and ra.isdigit():
                    sleep_s = min(float(ra), 25.0)
                else:
                    sleep_s = min(2.0 * (2**attempt) + random.uniform(0.2, 1.0), 25.0)
                if deadline is not None and time.monotonic() + sleep_s >= deadline:
                    return None
                time.sleep(sleep_s)
                continue
            log(f"HTTP {resp.status_code} for {url} params={str(params)[:100]}")
            return None
        except (requests.RequestException, ValueError) as exc:
            if attempt == max_retries - 1:
                log(f"Request failed ({type(exc).__name__}): {url} params={str(params)[:80]}")
                return None
            sleep_s = min(1.5 * (2**attempt) + random.uniform(0.2, 0.8), 15.0)
            if deadline is not None and time.monotonic() + sleep_s >= deadline:
                return None
            time.sleep(sleep_s)
    return None


def load_seen_dois(path: Path) -> set[str]:
    seen: set[str] = set()
    if not path.exists():
        log(f"WARNING: existing file not found: {path}")
        return seen
    total_lines = 0
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            total_lines += 1
            try:
                rec = json.loads(line)
                d = norm_doi(rec.get("doi"))
                if d:
                    seen.add(d)
            except ValueError:
                continue
    log(f"Loaded {len(seen):,} seen DOIs from {path.name} ({total_lines:,} lines)")
    return seen


def normalize_record(rec: dict[str, Any]) -> dict[str, Any]:
    return {k: rec[k] for k in SCHEMA_KEYS}


def write_jsonl_atomic(out_path: Path, records: list[dict[str, Any]]) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(out_path.name + f".tmp.{os.getpid()}")
    with gzip.open(tmp_path, "wt", encoding="utf-8", compresslevel=6) as f:
        for rec in records:
            f.write(json.dumps(normalize_record(rec), ensure_ascii=False) + "\n")
    os.replace(tmp_path, out_path)
    sz_mb = out_path.stat().st_size / (1024 * 1024)
    log(f"Atomically wrote {len(records):,} records to {out_path} ({sz_mb:.2f} MB)")


# ---------------------------------------------------------------------------
# Part A: PLOS 100% Open Access Solr API
# ---------------------------------------------------------------------------
def extract_plos_topics(stream_label: str, raw_subjects: Any) -> list[str]:
    topics: list[str] = [stream_label]
    if isinstance(raw_subjects, list):
        for s in raw_subjects:
            if not isinstance(s, str):
                continue
            leaf = clean_text(s.split("/")[-1])
            if leaf and leaf not in topics:
                topics.append(leaf)
            if len(topics) >= 10:
                break
    return topics


def plos_doc_to_record(doc: dict[str, Any], stream_label: str) -> dict[str, Any] | None:
    doi = norm_doi(doc.get("id"))
    if not doi:
        return None
    title = clean_text(doc.get("title_display"))
    if not title:
        return None
    journal = clean_text(doc.get("journal"))
    is_plos_one = bool(journal and journal.strip().lower() == "plos one")
    oa_url = (
        f"https://journals.plos.org/plosone/article/file?id={doi}&type=printable"
        if is_plos_one
        else f"https://doi.org/{doi}"
    )
    abstract = clean_text(doc.get("abstract"), max_len=1200)
    authors = format_authors_list(doc.get("author_display"))
    year = safe_year(doc.get("publication_date"))
    topics = extract_plos_topics(stream_label, doc.get("subject"))
    return {
        "doi": doi,
        "source": "plos",
        "source_id": doi,
        "title": title,
        "authors": authors,
        "year": year,
        "journal": journal,
        "cited_by": 0,
        "is_oa": True,
        "oa_url": oa_url,
        "url": f"https://doi.org/{doi}",
        "abstract": abstract,
        "topics": topics,
        "direct_taxon_ids": [],
        "direct_park_ids": [],
        "_stream": stream_label,
    }


def harvest_plos(
    seen_dois: set[str],
    max_unique: int = 50000,
    rows_per_page: int = 500,
    max_workers: int = 3,
    deadline: float | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    t0 = time.monotonic()
    stats = collections.Counter()
    stream_new_counts: collections.Counter[str] = collections.Counter()
    stream_raw_counts: collections.Counter[str] = collections.Counter()
    stream_num_found: dict[str, int] = {}

    # Quick probe to verify api.plos.org availability
    probe = http_get_json(
        PLOS_URL,
        params={
            "q": 'subject:"Biodiversity"',
            "fq": "doc_type:full",
            "fl": "id",
            "rows": 1,
            "wt": "json",
        },
        timeout=20.0,
        max_retries=3,
        deadline=deadline,
    )
    if not probe or "response" not in probe:
        log("[PLOS] Probe failed — api.plos.org unavailable; skipping Part A.")
        return {}, {
            "status": "probe_failed",
            "elapsed_s": round(time.monotonic() - t0, 1),
            "stream_new": {},
            "stream_raw": {},
            "stream_num_found": {},
            "stats": dict(stats),
        }

    records_by_doi: dict[str, dict[str, Any]] = {}
    lock = threading.Lock()
    cap_reached = threading.Event()

    def run_stream(stream_label: str, query: str, cap: int) -> None:
        start = 0
        consecutive_errs = 0
        num_found: int | None = None
        while not _STOP_EVENT.is_set() and not cap_reached.is_set():
            if deadline is not None and time.monotonic() >= deadline:
                break
            if start >= cap:
                break
            rows = min(rows_per_page, cap - start)
            data = http_get_json(
                PLOS_URL,
                params={
                    "q": query,
                    "fq": "doc_type:full",
                    "fl": PLOS_FIELDS,
                    "rows": rows,
                    "start": start,
                    "wt": "json",
                    "sort": "counter_total_all desc",
                },
                timeout=25.0,
                max_retries=4,
                deadline=deadline,
            )
            if not data or "response" not in data:
                consecutive_errs += 1
                with lock:
                    stats["api_errors"] += 1
                if consecutive_errs >= 3:
                    log(f"[PLOS:{stream_label}] aborting after {consecutive_errs} errors at start={start}")
                    break
                continue
            consecutive_errs = 0

            resp = data["response"]
            if num_found is None:
                num_found = int(resp.get("numFound") or 0)
                with lock:
                    stream_num_found[stream_label] = num_found
            docs = resp.get("docs") or []
            if not docs:
                break

            batch: list[dict[str, Any]] = []
            for doc in docs:
                rec = plos_doc_to_record(doc, stream_label)
                if rec:
                    batch.append(rec)

            with lock:
                stats["pages"] += 1
                stats["raw_docs"] += len(docs)
                stream_raw_counts[stream_label] += len(docs)
                for rec in batch:
                    doi = rec["doi"]
                    if doi in seen_dois:
                        stats["skipped_seen"] += 1
                        continue
                    prev = records_by_doi.get(doi)
                    if prev is None:
                        if len(records_by_doi) >= max_unique:
                            cap_reached.set()
                            break
                        records_by_doi[doi] = rec
                        stream_new_counts[stream_label] += 1
                    else:
                        stats["dedup_internal"] += 1
                        if stream_label not in prev["topics"] and len(prev["topics"]) < 12:
                            prev["topics"].append(stream_label)

            start += len(docs)
            if start >= num_found or len(docs) < rows:
                break
            time.sleep(0.18)

        log(
            f"[PLOS:{stream_label}] done: new={stream_new_counts[stream_label]:,} "
            f"raw={stream_raw_counts[stream_label]:,} numFound={num_found} "
            f"total_unique={len(records_by_doi):,}"
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = [
            ex.submit(run_stream, label, query, cap)
            for label, query, cap in PLOS_STREAMS
        ]
        concurrent.futures.wait(futs)

    elapsed = time.monotonic() - t0
    log(
        f"[PLOS] COMPLETE: unique={len(records_by_doi):,} pages={stats['pages']} "
        f"raw={stats['raw_docs']:,} dedup_internal={stats['dedup_internal']:,} "
        f"skipped_seen={stats['skipped_seen']:,} errors={stats['api_errors']} "
        f"elapsed={elapsed:.1f}s"
    )
    return records_by_doi, {
        "status": "ok",
        "elapsed_s": round(elapsed, 1),
        "unique": len(records_by_doi),
        "stream_new": dict(stream_new_counts),
        "stream_raw": dict(stream_raw_counts),
        "stream_num_found": stream_num_found,
        "stats": dict(stats),
    }


# ---------------------------------------------------------------------------
# Part B: bioRxiv Continuation (2020–2021 full + remaining 2022–2026 tails)
# ---------------------------------------------------------------------------
def biorxiv_item_to_record(
    item: dict[str, Any], cat_slug: str, cat_label: str
) -> dict[str, Any] | None:
    title = clean_text(item.get("title"))
    if not title:
        return None
    doi = norm_doi(item.get("doi"))
    if not doi:
        return None
    version = str(item.get("version") or "1").strip()
    year = safe_year(item.get("date"))
    abstract = clean_text(item.get("abstract"), max_len=1200)
    authors = format_authors_list(item.get("authors"))
    return {
        "doi": doi,
        "source": "biorxiv",
        "source_id": f"{doi}v{version}",
        "title": title,
        "authors": authors,
        "year": year,
        "journal": "bioRxiv",
        "cited_by": 0,
        "is_oa": True,
        "oa_url": f"https://www.biorxiv.org/content/{doi}v{version}.full.pdf",
        "url": f"https://doi.org/{doi}",
        "abstract": abstract,
        "topics": [cat_label],
        "direct_taxon_ids": [],
        "direct_park_ids": [],
        "_version_num": int(version) if version.isdigit() else 1,
        "_cat_slug": cat_slug,
        "_cat_label": cat_label,
    }


def harvest_biorxiv(
    seen_dois: set[str],
    max_workers: int = 6,
    chunk_pages: int = 5,
    deadline: float | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    t0 = time.monotonic()
    shards: collections.deque[dict[str, Any]] = collections.deque()
    for slug, label, start_d, end_d, cap in BIORXIV_SHARDS:
        shards.append(
            {
                "slug": slug,
                "label": label,
                "start": start_d,
                "end": end_d,
                "cap": cap,
                "cursor": 0,
                "fetched": 0,
                "total": None,
                "done": False,
                "errors": 0,
            }
        )

    lock = threading.Lock()
    records_by_doi: dict[str, dict[str, Any]] = {}
    stats = collections.Counter()
    cat_new_counts: collections.Counter[str] = collections.Counter()
    year_new_counts: collections.Counter[int] = collections.Counter()

    def process_chunk(shard: dict[str, Any]) -> dict[str, Any]:
        pages_done = 0
        while pages_done < chunk_pages and not shard["done"]:
            if _STOP_EVENT.is_set() or (deadline is not None and time.monotonic() >= deadline):
                break
            if shard["fetched"] >= shard["cap"]:
                shard["done"] = True
                break
            url = (
                f"{BIORXIV_BASE}/{shard['start']}/{shard['end']}/"
                f"{shard['cursor']}/json"
            )
            data = http_get_json(
                url,
                params={"category": shard["slug"]},
                timeout=22.0,
                max_retries=4,
                deadline=deadline,
            )
            if not data:
                shard["errors"] += 1
                with lock:
                    stats["api_errors"] += 1
                if shard["errors"] >= 3:
                    shard["done"] = True
                break
            shard["errors"] = 0

            msgs = data.get("messages") or []
            if msgs:
                m0 = msgs[0]
                if m0.get("status") not in ("ok", None):
                    shard["done"] = True
                    break
                tot = m0.get("total")
                if tot is not None:
                    try:
                        shard["total"] = int(tot)
                    except (ValueError, TypeError):
                        pass

            coll = data.get("collection") or []
            if not coll:
                shard["done"] = True
                break

            batch_recs = []
            for item in coll:
                rec = biorxiv_item_to_record(item, shard["slug"], shard["label"])
                if rec:
                    batch_recs.append(rec)

            with lock:
                stats["raw_items"] += len(coll)
                stats["pages"] += 1
                for rec in batch_recs:
                    doi = rec["doi"]
                    if doi in seen_dois:
                        stats["skipped_seen"] += 1
                        continue
                    prev = records_by_doi.get(doi)
                    if prev is None:
                        records_by_doi[doi] = rec
                        cat_new_counts[shard["label"]] += 1
                        if rec["year"]:
                            year_new_counts[rec["year"]] += 1
                    else:
                        stats["dedup_internal"] += 1
                        merged_topics = list(dict.fromkeys(prev["topics"] + rec["topics"]))
                        if rec["_version_num"] >= prev["_version_num"]:
                            rec["topics"] = merged_topics
                            records_by_doi[doi] = rec
                        else:
                            prev["topics"] = merged_topics

            step = len(coll)
            shard["cursor"] += step
            shard["fetched"] += step
            pages_done += 1

            if shard["total"] is not None and shard["cursor"] >= shard["total"]:
                shard["done"] = True
                break
            if shard["fetched"] >= shard["cap"]:
                shard["done"] = True
                break
            time.sleep(0.12)
        return shard

    in_flight: set[concurrent.futures.Future] = set()
    completed_shards = 0
    total_shards = len(shards)
    last_log = time.monotonic()

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        while (shards or in_flight) and not _STOP_EVENT.is_set():
            if deadline is not None and time.monotonic() >= deadline and not in_flight:
                break
            while len(in_flight) < max_workers and shards:
                if deadline is not None and time.monotonic() >= deadline:
                    shards.clear()
                    break
                sh = shards.popleft()
                in_flight.add(ex.submit(process_chunk, sh))
            if not in_flight:
                break
            done, in_flight = concurrent.futures.wait(
                in_flight, timeout=10.0, return_when=concurrent.futures.FIRST_COMPLETED
            )
            for fut in done:
                sh = fut.result()
                if sh["done"]:
                    completed_shards += 1
                elif not _STOP_EVENT.is_set() and (deadline is None or time.monotonic() < deadline):
                    shards.append(sh)

            now = time.monotonic()
            if now - last_log >= 30.0:
                log(
                    f"[bioRxiv] shards_done={completed_shards}/{total_shards} "
                    f"unique_new={len(records_by_doi):,} pages={stats['pages']} "
                    f"raw={stats['raw_items']:,} skipped_seen={stats['skipped_seen']:,} "
                    f"errors={stats['api_errors']} elapsed={now - t0:.1f}s"
                )
                last_log = now

    elapsed = time.monotonic() - t0
    log(
        f"[bioRxiv] COMPLETE: shards_done={completed_shards}/{total_shards} "
        f"unique_new={len(records_by_doi):,} pages={stats['pages']} "
        f"raw={stats['raw_items']:,} skipped_seen={stats['skipped_seen']:,} "
        f"dedup_internal={stats['dedup_internal']:,} errors={stats['api_errors']} "
        f"elapsed={elapsed:.1f}s"
    )
    return records_by_doi, {
        "status": "ok",
        "elapsed_s": round(elapsed, 1),
        "shards_done": completed_shards,
        "total_shards": total_shards,
        "unique_new": len(records_by_doi),
        "by_category": dict(cat_new_counts),
        "by_year": dict(sorted(year_new_counts.items())),
        "stats": dict(stats),
    }


# ---------------------------------------------------------------------------
# Validation & Summary
# ---------------------------------------------------------------------------
def validate_output(path: Path) -> dict[str, Any]:
    total = 0
    bad = 0
    bad_examples: list[str] = []
    sources: collections.Counter[str] = collections.Counter()
    journals: collections.Counter[str] = collections.Counter()
    dois: set[str] = set()
    oa_count = 0
    abs_count = 0
    html_left = 0
    tag_check = re.compile(r"</?(?:p|div|span|i|b|em|strong|sup|sub|sec|title|italic|bold|xref|mml:[^>]+)\b[^>]*>", re.I)
    expected_keys = set(SCHEMA_KEYS)

    with gzip.open(path, "rt", encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            total += 1
            try:
                r = json.loads(line)
            except ValueError:
                bad += 1
                if len(bad_examples) < 5:
                    bad_examples.append(f"line {i}: invalid JSON")
                continue
            if set(r.keys()) != expected_keys:
                bad += 1
                if len(bad_examples) < 5:
                    bad_examples.append(f"line {i}: keys mismatch {set(r.keys()) ^ expected_keys}")
                continue
            if not isinstance(r["title"], str) or not r["title"].strip():
                bad += 1
                if len(bad_examples) < 5:
                    bad_examples.append(f"line {i}: empty title")
            if not isinstance(r["url"], str) or not r["url"].startswith(("http://", "https://")):
                bad += 1
                if len(bad_examples) < 5:
                    bad_examples.append(f"line {i}: bad url {r['url']!r}")
            if not isinstance(r["is_oa"], bool):
                bad += 1
            if not isinstance(r["cited_by"], int) or r["cited_by"] < 0:
                bad += 1
            if r["doi"] is not None:
                if r["doi"] != r["doi"].lower().strip():
                    bad += 1
                dois.add(r["doi"])
            if r["is_oa"]:
                oa_count += 1
            if r["abstract"]:
                abs_count += 1
                if len(r["abstract"]) > 1200:
                    bad += 1
                    if len(bad_examples) < 5:
                        bad_examples.append(f"line {i}: abstract len {len(r['abstract'])} > 1200")
                if tag_check.search(r["abstract"]):
                    html_left += 1
            sources[r["source"]] += 1
            journals[r["journal"] or "(null)"] += 1

    return {
        "total_rows": total,
        "unique_dois": len(dois),
        "oa_count": oa_count,
        "abstract_count": abs_count,
        "bad_records": bad,
        "bad_examples": bad_examples,
        "html_tag_warnings": html_left,
        "sources": dict(sources),
        "top_journals": journals.most_common(12),
    }


def main() -> int:
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    script_t0 = time.monotonic()
    total_deadline = script_t0 + 660.0  # 11 min combined soft deadline
    plos_deadline = min(script_t0 + 300.0, total_deadline)  # 5 min max for Part A

    log("=== Wave 2 Harvester 5: PLOS OA + bioRxiv Continuation ===")
    seen_dois = load_seen_dois(EXISTING_BIORXIV_PATH)

    plos_recs: dict[str, dict[str, Any]] = {}
    plos_meta: dict[str, Any] = {}
    bx_recs: dict[str, dict[str, Any]] = {}
    bx_meta: dict[str, Any] = {}

    try:
        # Part A: PLOS
        log("--- Starting Part A: PLOS 100% Open Access Solr API ---")
        plos_recs, plos_meta = harvest_plos(
            seen_dois=seen_dois,
            max_unique=50000,
            rows_per_page=500,
            max_workers=3,
            deadline=plos_deadline,
        )
        # Checkpoint Part A immediately so progress is never lost
        if plos_recs:
            write_jsonl_atomic(OUT_PATH, list(plos_recs.values()))
            # Also add PLOS DOIs to seen_dois so bioRxiv can't duplicate any DOI
            seen_dois.update(plos_recs.keys())

        # Part B: bioRxiv continuation
        remaining = total_deadline - time.monotonic()
        if not _STOP_EVENT.is_set() and remaining > 20.0:
            log(f"--- Starting Part B: bioRxiv Continuation (remaining={remaining:.0f}s) ---")
            bx_recs, bx_meta = harvest_biorxiv(
                seen_dois=seen_dois,
                max_workers=6,
                chunk_pages=5,
                deadline=total_deadline,
            )
        else:
            log(f"Skipping Part B (stopped={_STOP_EVENT.is_set()}, remaining={remaining:.1f}s)")
    finally:
        combined: list[dict[str, Any]] = list(plos_recs.values()) + list(bx_recs.values())
        if combined:
            write_jsonl_atomic(OUT_PATH, combined)

    if not OUT_PATH.exists():
        log("ERROR: no output file written!")
        return 1

    val = validate_output(OUT_PATH)
    total_elapsed = round(time.monotonic() - script_t0, 1)
    summary = {
        "output_path": str(OUT_PATH),
        "file_size_mb": round(OUT_PATH.stat().st_size / (1024 * 1024), 2),
        "total_runtime_s": total_elapsed,
        "validation": val,
        "plos": plos_meta,
        "biorxiv": bx_meta,
    }
    print("\n=== SUMMARY_JSON ===")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if val["bad_records"] == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
