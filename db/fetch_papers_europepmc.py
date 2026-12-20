#!/usr/bin/env python3
"""Harvest full-abstract life-science, biodiversity, taxonomy & protected-area
research papers from the Europe PMC REST API.

Output: /home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/europepmc.jsonl.gz
"""

from __future__ import annotations

import concurrent.futures
import gzip
import html
import json
import os
import random
import re
import shutil
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any

import requests

API_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
USER_AGENT = "BKASWildlife/1.0 (https://broknowsaspot.online; mailto:research@broknowsaspot.online)"
HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json"}

OUT_DIR = Path("/home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers")
OUT_FILE = OUT_DIR / "europepmc.jsonl.gz"
PARTS_DIR = OUT_DIR / ".europepmc_parts"

MAX_PER_STREAM = 8000
MAX_WORKERS = 5
REQUEST_TIMEOUT = 25
MAX_RETRIES_PER_PAGE = 6
MAX_ABSTRACT_CHARS = 1200
MAX_TOPICS = 10
INTER_PAGE_DELAY = 0.10
SOFT_DEADLINE_SEC = 480  # 8 minutes safety budget

STREAMS: list[tuple[str, str, str]] = [
    (
        "wildlife_conservation",
        "Wildlife Conservation",
        '(KW:"wildlife" OR KW:"endangered species" OR KW:"conservation biology") AND HAS_ABSTRACT:Y',
    ),
    (
        "biodiversity_taxonomy",
        "Biodiversity & Taxonomy",
        '(KW:"biodiversity" OR KW:"new species" OR KW:"phylogeny") AND HAS_ABSTRACT:Y',
    ),
    (
        "mammals",
        "Mammalogy",
        '(KW:"Mammalia" OR KW:"Chiroptera" OR KW:"carnivore" OR KW:"primates" OR KW:"cetacean") AND HAS_ABSTRACT:Y',
    ),
    (
        "birds",
        "Ornithology",
        '(KW:"ornithology" OR KW:"Aves" OR KW:"avian" OR KW:"migratory birds") AND HAS_ABSTRACT:Y',
    ),
    (
        "herpetology",
        "Herpetology",
        '(KW:"herpetology" OR KW:"Reptilia" OR KW:"Amphibia" OR KW:"snake venom") AND HAS_ABSTRACT:Y',
    ),
    (
        "marine_ichthyology",
        "Marine Biology & Ichthyology",
        '(KW:"ichthyology" OR KW:"coral reef" OR KW:"marine biology" OR KW:"elasmobranch") AND HAS_ABSTRACT:Y',
    ),
    (
        "invertebrates",
        "Entomology & Invertebrates",
        '(KW:"entomology" OR KW:"Arachnida" OR KW:"Mollusca" OR KW:"Crustacea") AND HAS_ABSTRACT:Y',
    ),
    (
        "fungi_botany",
        "Mycology & Botany",
        '(KW:"mycology" OR KW:"Fungi" OR KW:"botany" OR KW:"vascular plants") AND HAS_ABSTRACT:Y',
    ),
    (
        "protected_areas",
        "Protected Areas",
        '("national park" OR "protected area" OR "wildlife sanctuary" OR "biosphere reserve" OR "Ramsar") AND (ecology OR biodiversity OR wildlife) AND HAS_ABSTRACT:Y',
    ),
]

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
_YEAR_RE = re.compile(r"\b(1[5-9]\d{2}|20[0-3]\d)\b")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

_print_lock = threading.Lock()


def log(msg: str) -> None:
    with _print_lock:
        print(msg, flush=True)


def clean_text(val: Any) -> str:
    if not val or not isinstance(val, str):
        return ""
    s = _TAG_RE.sub(" ", val)
    s = html.unescape(s)
    # Second pass in case escaped entities contained tags
    if "<" in s and ">" in s:
        s = _TAG_RE.sub(" ", s)
    return _WS_RE.sub(" ", s).strip()


def clean_abstract(val: Any) -> str | None:
    s = clean_text(val)
    if not s:
        return None
    if len(s) > MAX_ABSTRACT_CHARS:
        cut = s[: MAX_ABSTRACT_CHARS - 3]
        # Avoid breaking mid-word when near the boundary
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
        # Prefer Europe PMC OA/PDF, then any OA/Free URL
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
                score = 0
                if "europepmc" in site or "pmc" in site:
                    score = 2
                preferred.append((score, u))
        if preferred:
            preferred.sort(key=lambda x: x[0], reverse=True)
            oa_url = preferred[0][1]

    # Canonical landing URL (required http(s))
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


def extract_topics(rec: dict[str, Any], stream_topic: str) -> list[str]:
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

    add(stream_topic)

    kw_list = (rec.get("keywordList") or {}).get("keyword") or []
    if isinstance(kw_list, list):
        for kw in kw_list:
            add(kw)

    mesh_list = (rec.get("meshHeadingList") or {}).get("meshHeading") or []
    if isinstance(mesh_list, list):
        # Major MeSH topics first
        for mh in mesh_list:
            if isinstance(mh, dict) and str(mh.get("majorTopic_YN") or "").upper() == "Y":
                add(mh.get("descriptorName"))
        for mh in mesh_list:
            if len(out) >= MAX_TOPICS:
                break
            if isinstance(mh, dict) and str(mh.get("majorTopic_YN") or "").upper() != "Y":
                add(mh.get("descriptorName"))

    return out


def normalize_record(rec: dict[str, Any], stream_topic: str) -> dict[str, Any] | None:
    title = clean_text(rec.get("title"))
    if not title:
        return None

    doi = normalize_doi(rec.get("doi"))
    src = str(rec.get("source") or "").strip() or None
    rid = str(rec.get("id") or "").strip() or None
    pmcid = str(rec.get("pmcid") or "").strip() or None
    if pmcid and not pmcid.upper().startswith("PMC"):
        pmcid = f"PMC{pmcid}"

    if src and rid:
        source_id = f"{src}:{rid}"
    elif rid:
        source_id = rid
    elif pmcid:
        source_id = pmcid
    else:
        source_id = None

    is_oa, oa_url, url = extract_oa_and_url(rec, doi, src, rid, pmcid)
    if not url or not is_http_url(url):
        return None

    try:
        cited_by = int(rec.get("citedByCount") or 0)
        if cited_by < 0:
            cited_by = 0
    except (ValueError, TypeError):
        cited_by = 0

    return {
        "doi": doi,
        "source": "europepmc",
        "source_id": source_id,
        "title": title,
        "authors": normalize_authors(rec),
        "year": parse_year(rec),
        "journal": extract_journal(rec),
        "cited_by": cited_by,
        "is_oa": is_oa,
        "oa_url": oa_url,
        "url": url,
        "abstract": clean_abstract(rec.get("abstractText")),
        "topics": extract_topics(rec, stream_topic),
        "direct_taxon_ids": [],
        "direct_park_ids": [],
        "_pmcid": pmcid,  # stripped before final write
    }


def probe_page_size() -> int:
    """Test pageSize=200 once; fall back to 100 on error or timeout."""
    test_query = STREAMS[0][2]
    try:
        t0 = time.time()
        r = requests.get(
            API_URL,
            params={
                "query": test_query,
                "format": "json",
                "resultType": "core",
                "pageSize": 200,
                "sort": "CITED desc",
                "cursorMark": "*",
            },
            headers=HEADERS,
            timeout=REQUEST_TIMEOUT,
        )
        dt = time.time() - t0
        if r.status_code == 200:
            data = r.json()
            res = (data.get("resultList") or {}).get("result") or []
            if len(res) >= 100:
                log(f"[probe] pageSize=200 OK ({dt:.2f}s, {len(res)} results, {len(r.content)/1e6:.2f} MB)")
                return 200
        log(f"[probe] pageSize=200 returned status={r.status_code} ({dt:.2f}s); falling back to pageSize=100")
    except Exception as e:
        log(f"[probe] pageSize=200 failed ({e}); falling back to pageSize=100")
    return 100


def fetch_stream(
    stream_name: str,
    stream_topic: str,
    query: str,
    initial_page_size: int,
    deadline: float,
) -> dict[str, Any]:
    t0 = time.time()
    part_path = PARTS_DIR / f"{stream_name}.jsonl.gz"
    session = requests.Session()
    session.headers.update(HEADERS)

    page_size = initial_page_size
    cursor = "*"
    hit_count: int | None = None
    raw_count = 0
    kept_count = 0
    retries = 0
    errors: list[str] = []
    pages = 0
    fell_back_100 = False
    stopped_reason = "completed"

    with gzip.open(part_path, "wt", encoding="utf-8", compresslevel=5) as fout:
        while raw_count < MAX_PER_STREAM:
            if time.time() >= deadline:
                stopped_reason = "soft_deadline"
                break

            remaining = MAX_PER_STREAM - raw_count
            req_size = min(page_size, remaining)
            # Europe PMC API expects standard pageSize; keep 100/200 cleanly (slice result list if remaining < page_size)
            req_size = page_size

            data: dict[str, Any] | None = None
            page_failed_200 = 0
            for attempt in range(MAX_RETRIES_PER_PAGE):
                try:
                    r = session.get(
                        API_URL,
                        params={
                            "query": query,
                            "format": "json",
                            "resultType": "core",
                            "pageSize": req_size,
                            "sort": "CITED desc",
                            "cursorMark": cursor,
                        },
                        timeout=REQUEST_TIMEOUT,
                    )
                    if r.status_code == 200:
                        data = r.json()
                        break
                    if r.status_code in (429, 500, 502, 503, 504):
                        retries += 1
                        if req_size == 200:
                            page_failed_200 += 1
                            if page_failed_200 >= 2:
                                req_size = 100
                                page_size = 100
                                fell_back_100 = True
                                log(f"[{stream_name}] HTTP {r.status_code} twice on pageSize=200 -> switching to 100")
                        wait = min(30.0, (1.8 ** (attempt + 1))) + random.uniform(0.2, 1.2)
                        log(f"[{stream_name}] page={pages+1} HTTP {r.status_code}, retry {attempt+1}/{MAX_RETRIES_PER_PAGE} in {wait:.1f}s (ps={req_size})")
                        time.sleep(wait)
                        continue
                    err_msg = f"HTTP {r.status_code} at page {pages+1}"
                    errors.append(err_msg)
                    stopped_reason = err_msg
                    break
                except (requests.RequestException, ValueError) as e:
                    retries += 1
                    if req_size == 200:
                        page_failed_200 += 1
                        if page_failed_200 >= 2:
                            req_size = 100
                            page_size = 100
                            fell_back_100 = True
                            log(f"[{stream_name}] error twice on pageSize=200 ({e}) -> switching to 100")
                    wait = min(30.0, (1.8 ** (attempt + 1))) + random.uniform(0.2, 1.2)
                    log(f"[{stream_name}] page={pages+1} err={type(e).__name__}: {e}, retry {attempt+1}/{MAX_RETRIES_PER_PAGE} in {wait:.1f}s")
                    time.sleep(wait)

            if data is None:
                if not errors:
                    errors.append(f"exhausted retries at page {pages+1}")
                    stopped_reason = "exhausted_retries"
                break

            if hit_count is None:
                hc = data.get("hitCount")
                hit_count = int(hc) if hc is not None else 0

            results = (data.get("resultList") or {}).get("result") or []
            if not results:
                stopped_reason = "empty_page"
                break

            if len(results) > remaining:
                results = results[:remaining]

            pages += 1
            raw_count += len(results)
            for rec in results:
                if not isinstance(rec, dict):
                    continue
                norm = normalize_record(rec, stream_topic)
                if norm is not None:
                    fout.write(json.dumps(norm, ensure_ascii=False) + "\n")
                    kept_count += 1
            fout.flush()

            if pages % 10 == 0 or raw_count >= MAX_PER_STREAM or (hit_count and raw_count >= hit_count):
                log(
                    f"[{stream_name}] progress: {raw_count}/{min(hit_count or MAX_PER_STREAM, MAX_PER_STREAM)} "
                    f"(kept={kept_count}, hitCount={hit_count}, ps={page_size}, elapsed={time.time()-t0:.1f}s)"
                )

            next_cursor = data.get("nextCursorMark")
            if not next_cursor or next_cursor == cursor:
                stopped_reason = "end_of_cursor"
                break
            cursor = next_cursor

            if raw_count < MAX_PER_STREAM:
                time.sleep(INTER_PAGE_DELAY)

    session.close()
    elapsed = time.time() - t0
    log(
        f"[{stream_name}] DONE reason={stopped_reason} raw={raw_count} kept={kept_count} "
        f"hitCount={hit_count} pages={pages} retries={retries} ps_final={page_size} time={elapsed:.1f}s"
    )
    return {
        "stream": stream_name,
        "topic": stream_topic,
        "hit_count": hit_count,
        "raw": raw_count,
        "kept": kept_count,
        "pages": pages,
        "retries": retries,
        "fell_back_100": fell_back_100,
        "stopped_reason": stopped_reason,
        "errors": errors,
        "elapsed": elapsed,
        "part_path": str(part_path),
    }


def norm_title_key(title: str) -> str:
    return _NON_ALNUM_RE.sub("", title.lower())[:120]


def merge_into(target: dict[str, Any], incoming: dict[str, Any]) -> None:
    if incoming["cited_by"] > target["cited_by"]:
        target["cited_by"] = incoming["cited_by"]
    if not target["doi"] and incoming["doi"]:
        target["doi"] = incoming["doi"]
        target["url"] = f"https://doi.org/{incoming['doi']}"
    if not target["source_id"] and incoming["source_id"]:
        target["source_id"] = incoming["source_id"]
    if not target["authors"] and incoming["authors"]:
        target["authors"] = incoming["authors"]
    if target["year"] is None and incoming["year"] is not None:
        target["year"] = incoming["year"]
    if not target["journal"] and incoming["journal"]:
        target["journal"] = incoming["journal"]
    if not target["abstract"] and incoming["abstract"]:
        target["abstract"] = incoming["abstract"]
    if not target.get("_pmcid") and incoming.get("_pmcid"):
        target["_pmcid"] = incoming["_pmcid"]
    if incoming["is_oa"]:
        target["is_oa"] = True
        if not target["oa_url"] and incoming["oa_url"]:
            target["oa_url"] = incoming["oa_url"]
        elif incoming.get("oa_url") and "europepmc.org/article/PMC/" in incoming["oa_url"] and (
            not target["oa_url"] or "europepmc.org/article/PMC/" not in target["oa_url"]
        ):
            target["oa_url"] = incoming["oa_url"]
    # Merge topics preserving order
    existing_low = {t.lower() for t in target["topics"]}
    for t in incoming["topics"]:
        if len(target["topics"]) >= MAX_TOPICS:
            break
        tl = t.lower()
        if tl not in existing_low:
            existing_low.add(tl)
            target["topics"].append(t)


def merge_and_write(stats: list[dict[str, Any]]) -> dict[str, Any]:
    merged: list[dict[str, Any]] = []
    idx_doi: dict[str, int] = {}
    idx_sid: dict[str, int] = {}
    idx_ty: dict[tuple[str, int | None], int] = {}

    total_read = 0
    dupes = 0

    for st in stats:
        pp = Path(st["part_path"])
        if not pp.exists():
            continue
        with gzip.open(pp, "rt", encoding="utf-8") as fin:
            for line in fin:
                line = line.strip()
                if not line:
                    continue
                total_read += 1
                rec = json.loads(line)
                doi = rec.get("doi")
                sid = rec.get("source_id")
                ty = (norm_title_key(rec["title"]), rec.get("year"))

                hit_idx: int | None = None
                if doi and doi in idx_doi:
                    hit_idx = idx_doi[doi]
                elif sid and sid in idx_sid:
                    hit_idx = idx_sid[sid]
                elif ty[0] and ty in idx_ty:
                    hit_idx = idx_ty[ty]

                if hit_idx is not None:
                    dupes += 1
                    tgt = merged[hit_idx]
                    merge_into(tgt, rec)
                    if tgt.get("doi") and tgt["doi"] not in idx_doi:
                        idx_doi[tgt["doi"]] = hit_idx
                    if tgt.get("source_id") and tgt["source_id"] not in idx_sid:
                        idx_sid[tgt["source_id"]] = hit_idx
                else:
                    pos = len(merged)
                    merged.append(rec)
                    if doi:
                        idx_doi[doi] = pos
                    if sid:
                        idx_sid[sid] = pos
                    if ty[0]:
                        idx_ty[ty] = pos

    # Sort descending by cited_by for highest-impact ordering
    merged.sort(key=lambda r: (r["cited_by"], r["year"] or 0), reverse=True)

    # Stats & atomic write
    unique_dois: set[str] = set()
    oa_count = 0
    pmc_count = 0
    abstract_count = 0
    journal_counts: Counter[str] = Counter()
    stream_topic_counts: Counter[str] = Counter()
    stream_topic_set = {s[1] for s in STREAMS}

    tmp_out = OUT_DIR / ".europepmc.jsonl.gz.tmp"
    with gzip.open(tmp_out, "wt", encoding="utf-8", compresslevel=6) as fout:
        for rec in merged:
            if rec.pop("_pmcid", None):
                pmc_count += 1
            if rec.get("doi"):
                unique_dois.add(rec["doi"])
            if rec.get("is_oa"):
                oa_count += 1
            if rec.get("abstract"):
                abstract_count += 1
            if rec.get("journal"):
                journal_counts[rec["journal"]] += 1
            for t in rec.get("topics") or []:
                if t in stream_topic_set:
                    stream_topic_counts[t] += 1
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
        fout.flush()

    os.replace(tmp_out, OUT_FILE)
    file_bytes = OUT_FILE.stat().st_size

    return {
        "total_read": total_read,
        "dupes_removed": dupes,
        "total_unique": len(merged),
        "unique_dois": len(unique_dois),
        "oa_count": oa_count,
        "pmc_count": pmc_count,
        "abstract_count": abstract_count,
        "file_bytes": file_bytes,
        "top_journals": journal_counts.most_common(15),
        "stream_topic_counts": stream_topic_counts.most_common(),
    }


def main() -> int:
    start = time.time()
    deadline = start + SOFT_DEADLINE_SEC

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if PARTS_DIR.exists():
        shutil.rmtree(PARTS_DIR)
    PARTS_DIR.mkdir(parents=True, exist_ok=True)

    page_size = probe_page_size()
    log(
        f"[start] Europe PMC harvest: {len(STREAMS)} streams, max_per_stream={MAX_PER_STREAM}, "
        f"workers={MAX_WORKERS}, initial_pageSize={page_size}, soft_deadline={SOFT_DEADLINE_SEC}s"
    )

    stats: list[dict[str, Any]] = []
    # Submit streams in deterministic order; put largest/capped ones first
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        fut_map = {
            ex.submit(fetch_stream, name, topic, query, page_size, deadline): name
            for name, topic, query in STREAMS
        }
        for fut in concurrent.futures.as_completed(fut_map):
            name = fut_map[fut]
            try:
                stats.append(fut.result())
            except Exception as e:
                log(f"[{name}] FATAL stream exception: {e}")
                stats.append(
                    {
                        "stream": name,
                        "topic": name,
                        "hit_count": None,
                        "raw": 0,
                        "kept": 0,
                        "pages": 0,
                        "retries": 0,
                        "fell_back_100": False,
                        "stopped_reason": f"exception: {e}",
                        "errors": [str(e)],
                        "elapsed": 0.0,
                        "part_path": str(PARTS_DIR / f"{name}.jsonl.gz"),
                    }
                )

    # Restore configured order for reporting & deterministic dedup priority
    order = {s[0]: i for i, s in enumerate(STREAMS)}
    stats.sort(key=lambda s: order.get(s["stream"], 999))

    log("[merge] Deduplicating and writing final gzipped JSONL atomically...")
    summary = merge_and_write(stats)

    # Clean up temporary part files only after successful atomic replace
    shutil.rmtree(PARTS_DIR, ignore_errors=True)

    total_time = time.time() - start
    report = {
        "initial_page_size": page_size,
        "max_per_stream": MAX_PER_STREAM,
        "workers": MAX_WORKERS,
        "runtime_sec": round(total_time, 2),
        "output_file": str(OUT_FILE),
        "streams": stats,
        "summary": summary,
    }
    log("\n=== EUROPE PMC HARVEST SUMMARY ===")
    log(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
