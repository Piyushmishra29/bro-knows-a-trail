#!/usr/bin/env python3
"""Harvest GBIF Literature biodiversity & occurrence-citing research papers.

Queries https://api.gbif.org/v1/literature/search using parallel year-sharded
fetches (limit=500). Automatically sub-shards any slice exceeding 9,500 results
by peerReview -> openAccess -> literatureType -> month so we stay strictly below
GBIF's 10,000 offset limit.

Writes normalized gzipped JSONL to:
  /home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/gbif.jsonl.gz
"""

from __future__ import annotations

import concurrent.futures
import gzip
import html
import json
import os
import random
import re
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any

import requests

API_URL = "https://api.gbif.org/v1/literature/search"
OUTPUT_PATH = Path(
    "/home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/gbif.jsonl.gz"
)
USER_AGENT = (
    "BKASWildlife/1.0 (https://broknowsaspot.online; mailto:research@broknowsaspot.online)"
)

PAGE_LIMIT = 500
SUBSHARD_THRESHOLD = 9500
MAX_OFFSET = 9500  # strictly < GBIF's 10,000 offset cap (9500 + 500 == 10000)
MAX_WORKERS = 8
REQUEST_TIMEOUT = 25
MAX_RETRIES = 6
ABSTRACT_MAX_LEN = 1200

_TAG_RE = re.compile(r"<[^>]+>")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+")
_WS_RE = re.compile(r"\s+")
_DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)

_thread_local = threading.local()
_stats_lock = threading.Lock()
_api_stats = {
    "requests": 0,
    "retries": 0,
    "errors": 0,
    "rate_limits_429": 0,
    "server_errors_5xx": 0,
}


def get_session() -> requests.Session:
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            }
        )
        _thread_local.session = session
    return session


def fetch_json(params: dict[str, Any]) -> dict[str, Any]:
    """GET GBIF Literature API with polite timeout and exponential backoff."""
    session = get_session()
    last_err: Exception | None = None

    for attempt in range(MAX_RETRIES):
        try:
            with _stats_lock:
                _api_stats["requests"] += 1
            resp = session.get(API_URL, params=params, timeout=REQUEST_TIMEOUT)

            if resp.status_code == 200:
                return resp.json()

            if resp.status_code == 429 or 500 <= resp.status_code < 600:
                with _stats_lock:
                    _api_stats["retries"] += 1
                    if resp.status_code == 429:
                        _api_stats["rate_limits_429"] += 1
                    else:
                        _api_stats["server_errors_5xx"] += 1

                retry_after = resp.headers.get("Retry-After")
                if retry_after:
                    try:
                        delay = min(60.0, max(1.0, float(retry_after)))
                    except ValueError:
                        delay = min(60.0, (2 ** attempt) + random.uniform(0.2, 1.0))
                else:
                    delay = min(60.0, (1.5 * (2 ** attempt)) + random.uniform(0.2, 1.0))

                time.sleep(delay)
                last_err = RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
                continue

            # Non-retryable client error
            with _stats_lock:
                _api_stats["errors"] += 1
            raise RuntimeError(
                f"Non-retryable HTTP {resp.status_code} for params={params}: {resp.text[:300]}"
            )

        except (requests.RequestException, ValueError) as exc:
            last_err = exc
            with _stats_lock:
                _api_stats["retries"] += 1
            delay = min(60.0, (1.5 * (2 ** attempt)) + random.uniform(0.2, 1.0))
            time.sleep(delay)

    with _stats_lock:
        _api_stats["errors"] += 1
    raise RuntimeError(
        f"Failed after {MAX_RETRIES} retries for params={params}: {last_err}"
    )


def clean_text(value: Any, max_len: int | None = None) -> str | None:
    if value is None:
        return None
    text = str(value)
    if not text.strip():
        return None
    # Unescape entities (twice handles occasional double-encoded JATS/HTML)
    text = html.unescape(html.unescape(text))
    text = _TAG_RE.sub(" ", text)
    text = _CTRL_RE.sub(" ", text)
    text = _WS_RE.sub(" ", text).strip()
    if not text:
        return None
    if max_len is not None and len(text) > max_len:
        cut = text[:max_len]
        sp = cut.rfind(" ")
        if sp >= int(max_len * 0.8):
            cut = cut[:sp]
        text = cut.rstrip(" ,;:-")
    return text or None


def normalize_doi(raw: Any) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    doi = _DOI_PREFIX_RE.sub("", raw.strip()).strip().lower()
    if not doi or not doi.startswith("10."):
        return None
    # Remove accidental trailing whitespace/punctuation inside DOI
    doi = _WS_RE.sub("", doi)
    return doi or None


def format_authors(raw_authors: Any) -> str | None:
    if not raw_authors or not isinstance(raw_authors, list):
        return None
    names: list[str] = []
    for entry in raw_authors:
        if isinstance(entry, dict):
            first = (entry.get("firstName") or "").strip()
            last = (entry.get("lastName") or "").strip()
            full = f"{first} {last}".strip()
            full = _WS_RE.sub(" ", _TAG_RE.sub(" ", html.unescape(full))).strip()
            if full:
                names.append(full)
        elif isinstance(entry, str):
            full = clean_text(entry)
            if full:
                names.append(full)
    if not names:
        return None
    if len(names) > 5:
        return ", ".join(names[:5]) + " et al."
    return ", ".join(names)


def first_http_url(websites: Any) -> str | None:
    if not websites or not isinstance(websites, list):
        return None
    for w in websites:
        if isinstance(w, str):
            u = w.strip()
            if u.startswith(("http://", "https://")):
                return u
    return None


def parse_year(raw: Any) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        y = int(raw)
    except (TypeError, ValueError):
        return None
    if 1000 <= y <= 2100:
        return y
    return None


def normalize_record(rec: dict[str, Any]) -> dict[str, Any] | None:
    title = clean_text(rec.get("title"))
    if not title:
        return None

    source_id_raw = rec.get("id")
    source_id = str(source_id_raw).strip() if source_id_raw is not None else None
    if not source_id:
        source_id = None

    identifiers = rec.get("identifiers")
    doi = None
    if isinstance(identifiers, dict):
        doi = normalize_doi(identifiers.get("doi"))

    is_oa = bool(rec.get("openAccess"))
    website_url = first_http_url(rec.get("websites"))
    oa_url = website_url if is_oa else None

    if doi:
        url = f"https://doi.org/{doi}"
    elif website_url:
        url = website_url
    elif source_id:
        url = f"https://www.gbif.org/literature/{source_id}"
    else:
        return None

    topics_raw = rec.get("topics")
    topics: list[str] = []
    if isinstance(topics_raw, list):
        for t in topics_raw:
            ct = clean_text(t)
            if ct:
                topics.append(ct)

    return {
        "doi": doi,
        "source": "gbif",
        "source_id": source_id,
        "title": title,
        "authors": format_authors(rec.get("authors")),
        "year": parse_year(rec.get("year")),
        "journal": clean_text(rec.get("source")),
        "cited_by": 0,
        "is_oa": is_oa,
        "oa_url": oa_url,
        "url": url,
        "abstract": clean_text(rec.get("abstract"), max_len=ABSTRACT_MAX_LEN),
        "topics": topics,
        "direct_taxon_ids": [],
        "direct_park_ids": [],
    }


def plan_shards(
    base_params: dict[str, Any], label: str, depth: int = 0
) -> list[tuple[str, dict[str, Any], int]]:
    """Inspect a shard count and recursively split if > SUBSHARD_THRESHOLD."""
    data = fetch_json({**base_params, "limit": 0})
    count = int(data.get("count") or 0)
    if count == 0:
        return []

    if count <= SUBSHARD_THRESHOLD:
        return [(label, base_params, count)]

    # Split dimensions in priority order
    if "peerReview" not in base_params:
        shards: list[tuple[str, dict[str, Any], int]] = []
        for val in ("true", "false"):
            shards.extend(
                plan_shards(
                    {**base_params, "peerReview": val},
                    f"{label}&peerReview={val}",
                    depth + 1,
                )
            )
        return shards

    if "openAccess" not in base_params:
        shards = []
        for val in ("true", "false"):
            shards.extend(
                plan_shards(
                    {**base_params, "openAccess": val},
                    f"{label}&openAccess={val}",
                    depth + 1,
                )
            )
        return shards

    if "literatureType" not in base_params:
        facet_data = fetch_json(
            {**base_params, "limit": 0, "facet": "literatureType", "facetLimit": 100}
        )
        facets = facet_data.get("facets") or []
        counts = facets[0].get("counts", []) if facets else []
        if counts:
            shards = []
            for entry in counts:
                ltype = entry.get("name")
                if ltype:
                    shards.extend(
                        plan_shards(
                            {**base_params, "literatureType": ltype},
                            f"{label}&literatureType={ltype}",
                            depth + 1,
                        )
                    )
            return shards

    if "month" not in base_params:
        shards = []
        for m in range(1, 13):
            shards.extend(
                plan_shards(
                    {**base_params, "month": str(m)},
                    f"{label}&month={m}",
                    depth + 1,
                )
            )
        return shards

    print(
        f"[WARN] Shard {label} still has count={count} > {SUBSHARD_THRESHOLD}; "
        f"capping at offset <= {MAX_OFFSET}",
        file=sys.stderr,
        flush=True,
    )
    return [(label, base_params, count)]


def build_initial_shards() -> tuple[int, list[tuple[str, dict[str, Any], int]]]:
    """Query global count + year facets and build all non-empty shards <= 9500."""
    meta = fetch_json({"limit": 0, "facet": "year", "facetLimit": 200})
    api_total = int(meta.get("count") or 0)

    # Explicit year shards: *,1994, 1995..2026, plus any later years present in facets
    facet_years: set[int] = set()
    for f in meta.get("facets") or []:
        if f.get("field") == "YEAR":
            for entry in f.get("counts") or []:
                try:
                    facet_years.add(int(entry["name"]))
                except (KeyError, TypeError, ValueError):
                    pass

    candidate_specs: list[tuple[str, dict[str, Any]]] = [("year=*,1994", {"year": "*,1994"})]
    max_year = max([2026, *facet_years])
    for y in range(2026, 1994, -1):
        candidate_specs.append((f"year={y}", {"year": str(y)}))
    if max_year >= 2027:
        for y in range(max_year, 2026, -1):
            candidate_specs.append((f"year={y}", {"year": str(y)}))
        candidate_specs.append((f"year={max_year + 1},*", {"year": f"{max_year + 1},*"}))
    else:
        candidate_specs.append(("year=2027,*", {"year": "2027,*"}))

    # Avoid unnecessary 0-count requests for empty historical years outside facets
    # while still keeping explicit year=*,1994 and all facet years covered.
    filtered_specs: list[tuple[str, dict[str, Any]]] = []
    for label, params in candidate_specs:
        yv = params["year"]
        if "," in yv:
            filtered_specs.append((label, params))
        else:
            if not facet_years or int(yv) in facet_years:
                filtered_specs.append((label, params))

    print(
        f"GBIF API reports total={api_total:,}, year facet entries={len(facet_years)}, "
        f"checking {len(filtered_specs)} year shards...",
        flush=True,
    )

    all_shards: list[tuple[str, dict[str, Any], int]] = []
    for label, params in filtered_specs:
        all_shards.extend(plan_shards(params, label))

    planned_sum = sum(c for _, _, c in all_shards)
    print(
        f"Planned {len(all_shards)} fetchable shards covering {planned_sum:,} records "
        f"(API total={api_total:,}, diff={api_total - planned_sum}).",
        flush=True,
    )
    return api_total, all_shards


def fetch_page(
    shard_label: str, base_params: dict[str, Any], offset: int
) -> tuple[str, int, list[dict[str, Any]]]:
    data = fetch_json({**base_params, "limit": PAGE_LIMIT, "offset": offset})
    results = data.get("results") or []
    return shard_label, offset, results


def main() -> int:
    start = time.monotonic()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = OUTPUT_PATH.with_name(OUTPUT_PATH.name + ".tmp")

    api_total, shards = build_initial_shards()

    # Expand shards into (label, params, offset) page jobs
    page_jobs: list[tuple[str, dict[str, Any], int]] = []
    for label, params, count in shards:
        offset = 0
        while offset < count and offset <= MAX_OFFSET:
            page_jobs.append((label, params, offset))
            offset += PAGE_LIMIT

    print(
        f"Fetching {len(page_jobs)} pages (limit={PAGE_LIMIT}) across {MAX_WORKERS} workers...",
        flush=True,
    )

    seen_ids: set[str] = set()
    dup_count = 0
    skipped_invalid = 0
    rows_written = 0
    raw_received = 0
    unique_dois: set[str] = set()
    oa_count = 0
    abstract_count = 0
    year_counts: Counter[int] = Counter()
    null_year_count = 0
    journal_counts: Counter[str] = Counter()
    topic_counts: Counter[str] = Counter()

    completed_pages = 0
    total_pages = len(page_jobs)
    failed_pages: list[str] = []

    with gzip.open(tmp_path, "wt", encoding="utf-8", compresslevel=6) as gz:
        with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            future_map = {
                executor.submit(fetch_page, label, params, offset): (label, offset)
                for label, params, offset in page_jobs
            }
            for fut in concurrent.futures.as_completed(future_map):
                label, offset = future_map[fut]
                completed_pages += 1
                try:
                    _, _, results = fut.result()
                except Exception as exc:
                    failed_pages.append(f"{label}@offset={offset}: {exc}")
                    print(
                        f"[ERROR] Failed {label}@offset={offset}: {exc}",
                        file=sys.stderr,
                        flush=True,
                    )
                    continue

                raw_received += len(results)
                for rec in results:
                    rid = rec.get("id")
                    sid = str(rid).strip() if rid is not None else ""
                    if sid:
                        if sid in seen_ids:
                            dup_count += 1
                            continue
                        seen_ids.add(sid)

                    norm = normalize_record(rec)
                    if norm is None:
                        skipped_invalid += 1
                        continue

                    if not sid:
                        fallback_key = f"__title__:{norm['title'].lower()}|{norm['year']}"
                        if fallback_key in seen_ids:
                            dup_count += 1
                            continue
                        seen_ids.add(fallback_key)

                    gz.write(json.dumps(norm, ensure_ascii=False) + "\n")
                    rows_written += 1

                    if norm["doi"]:
                        unique_dois.add(norm["doi"])
                    if norm["is_oa"]:
                        oa_count += 1
                    if norm["abstract"]:
                        abstract_count += 1
                    if norm["year"] is not None:
                        year_counts[norm["year"]] += 1
                    else:
                        null_year_count += 1
                    if norm["journal"]:
                        journal_counts[norm["journal"]] += 1
                    for t in norm["topics"]:
                        topic_counts[t] += 1

                if completed_pages % 25 == 0 or completed_pages == total_pages:
                    elapsed = time.monotonic() - start
                    print(
                        f"Progress: {completed_pages}/{total_pages} pages | "
                        f"rows={rows_written:,} | dups={dup_count:,} | "
                        f"elapsed={elapsed:.1f}s",
                        flush=True,
                    )

    os.replace(tmp_path, OUTPUT_PATH)
    elapsed = time.monotonic() - start
    file_size = OUTPUT_PATH.stat().st_size

    year_min = min(year_counts) if year_counts else None
    year_max = max(year_counts) if year_counts else None

    summary = {
        "output_path": str(OUTPUT_PATH),
        "file_size_bytes": file_size,
        "api_reported_total": api_total,
        "raw_records_received": raw_received,
        "rows_written": rows_written,
        "duplicates_dropped": dup_count,
        "skipped_invalid": skipped_invalid,
        "unique_dois": len(unique_dois),
        "oa_count": oa_count,
        "abstract_count": abstract_count,
        "year_min": year_min,
        "year_max": year_max,
        "null_year_count": null_year_count,
        "top_journals": journal_counts.most_common(15),
        "top_topics": topic_counts.most_common(15),
        "failed_pages_count": len(failed_pages),
        "failed_pages": failed_pages[:10],
        "api_stats": _api_stats,
        "elapsed_seconds": round(elapsed, 2),
    }

    print("\n=== GBIF HARVEST SUMMARY ===", flush=True)
    print(json.dumps(summary, indent=2, ensure_ascii=False), flush=True)
    return 0 if not failed_pages else 1


if __name__ == "__main__":
    raise SystemExit(main())
