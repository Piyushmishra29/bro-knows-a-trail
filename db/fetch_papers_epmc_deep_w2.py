#!/usr/bin/env python3
"""Wave 2 Harvester 3 — Deep Europe PMC Taxonomic & Conservation Streams.

Loads already-collected identifiers from Wave 1 (`europepmc.jsonl.gz`) and
fetches ONLY net-new papers across 8 non-overlapping deep taxonomic and
conservation streams using max 3 concurrent worker threads.

Output:
  /home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/epmc_deep_w2.jsonl.gz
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
WAVE1_FILE = OUT_DIR / "europepmc.jsonl.gz"
OUT_FILE = OUT_DIR / "epmc_deep_w2.jsonl.gz"
PARTS_DIR = OUT_DIR / ".epmc_deep_w2_parts"

MAX_NEW_PER_STREAM = 9000
MAX_RAW_PER_STREAM = 30000  # Safety guard against endlessly scanning heavily-overlapping streams
MAX_WORKERS = 3  # Strictly capped: 2 other Wave 2 harvesters hit Europe PMC concurrently
INITIAL_PAGE_SIZE = 200
REQUEST_TIMEOUT = 25
MAX_RETRIES_PER_PAGE = 7
MAX_ABSTRACT_CHARS = 1200
MAX_TOPICS = 10
INTER_PAGE_DELAY = 0.22
SOFT_DEADLINE_SEC = 660  # 11 minutes

STREAMS: list[tuple[str, str, str]] = [
    (
        "insects_orders",
        "Insects & Orders",
        '(TITLE_ABS:"Lepidoptera" OR TITLE_ABS:"Coleoptera" OR TITLE_ABS:"Hymenoptera" OR TITLE_ABS:"Odonata" OR TITLE_ABS:"Hemiptera") AND HAS_ABSTRACT:Y',
    ),
    (
        "flora_families",
        "Flora & Plant Families",
        '(TITLE_ABS:"Orchidaceae" OR TITLE_ABS:"Fabaceae" OR TITLE_ABS:"Asteraceae" OR TITLE_ABS:"bryophyte" OR TITLE_ABS:"angiosperm") AND (taxonomy OR flora OR phylogeny OR species) AND HAS_ABSTRACT:Y',
    ),
    (
        "fungi_lichens",
        "Fungi & Lichens",
        '(TITLE_ABS:"Ascomycota" OR TITLE_ABS:"Basidiomycota" OR TITLE_ABS:"lichen" OR TITLE_ABS:"Agaricomycetes") AND (species OR taxonomy OR ecology OR phylogeny) AND HAS_ABSTRACT:Y',
    ),
    (
        "marine_inverts",
        "Marine Invertebrates",
        '(TITLE_ABS:"Gastropoda" OR TITLE_ABS:"Bivalvia" OR TITLE_ABS:"Cephalopoda" OR TITLE_ABS:"Decapoda" OR TITLE_ABS:"Echinodermata" OR TITLE_ABS:"Cnidaria") AND HAS_ABSTRACT:Y',
    ),
    (
        "arachnids",
        "Arachnids",
        '(TITLE_ABS:"Araneae" OR TITLE_ABS:"Scorpiones" OR TITLE_ABS:"Opiliones" OR TITLE_ABS:"Mygalomorphae") AND HAS_ABSTRACT:Y',
    ),
    (
        "fish_sharks",
        "Fishes & Sharks",
        '(TITLE_ABS:"Chondrichthyes" OR TITLE_ABS:"Actinopterygii" OR TITLE_ABS:"Cichlidae" OR TITLE_ABS:"Cyprinidae" OR TITLE_ABS:"Siluriformes") AND HAS_ABSTRACT:Y',
    ),
    (
        "new_species_2015_2026",
        "New Species & Taxonomy",
        '("sp. nov." OR "n. sp." OR "new species" OR "taxonomic revision") AND (holotype OR paratype OR phylogeny) AND PUB_YEAR:[2015 TO 2026] AND HAS_ABSTRACT:Y',
    ),
    (
        "invasives_cites_iucn",
        "Invasives, CITES & IUCN",
        '("invasive species" OR "CITES" OR "IUCN Red List" OR "wildlife trade" OR "poaching") AND (biodiversity OR conservation OR species) AND HAS_ABSTRACT:Y',
    ),
]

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
    if "<" in s and ">" in s:
        s = _TAG_RE.sub(" ", s)
    # Strip any stray XML/JATS tag remnants if unclosed
    if "<jats:" in s.lower() or "</jats:" in s.lower():
        s = re.sub(r"</?jats:[^>]*>", " ", s, flags=re.IGNORECASE)
    return _WS_RE.sub(" ", s).strip()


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


def norm_title_key(title: str) -> str:
    return _NON_ALNUM_RE.sub("", title.lower())[:120]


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
                score = 0
                if "europepmc" in site or "pmc" in site:
                    score = 2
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
        "is_oa": bool(is_oa),
        "oa_url": oa_url,
        "url": url,
        "abstract": clean_abstract(rec.get("abstractText")),
        "topics": extract_topics(rec, stream_topic),
        "direct_taxon_ids": [],
        "direct_park_ids": [],
    }


class DedupeRegistry:
    """Thread-safe registry seeded with Wave 1 Europe PMC identifiers."""

    def __init__(
        self,
        wave1_dois: set[str],
        wave1_sids: set[str],
        wave1_ty: set[tuple[str, int | None]],
    ) -> None:
        self._wave1_dois = wave1_dois
        self._wave1_sids = wave1_sids
        self._wave1_ty = wave1_ty
        self._w2_dois: set[str] = set()
        self._w2_sids: set[str] = set()
        self._w2_ty: set[tuple[str, int | None]] = set()
        self._lock = threading.Lock()

    def try_claim(self, norm: dict[str, Any]) -> str:
        """Return 'wave1', 'cross_stream', or 'claimed'."""
        doi = norm.get("doi")
        sid = norm.get("source_id")
        tk = norm_title_key(norm["title"])
        ty = (tk, norm.get("year")) if tk else None

        if (doi and doi in self._wave1_dois) or (sid and sid in self._wave1_sids) or (ty and ty in self._wave1_ty):
            return "wave1"

        with self._lock:
            if (doi and doi in self._w2_dois) or (sid and sid in self._w2_sids) or (ty and ty in self._w2_ty):
                return "cross_stream"
            if doi:
                self._w2_dois.add(doi)
            if sid:
                self._w2_sids.add(sid)
            if ty:
                self._w2_ty.add(ty)
            return "claimed"


def load_wave1_index(path: Path) -> tuple[set[str], set[str], set[tuple[str, int | None]], int]:
    seen_dois: set[str] = set()
    seen_sids: set[str] = set()
    seen_ty: set[tuple[str, int | None]] = set()
    rows = 0
    if not path.exists():
        raise FileNotFoundError(f"Wave 1 baseline file not found: {path}")
    with gzip.open(path, "rt", encoding="utf-8") as fin:
        for line in fin:
            line = line.strip()
            if not line:
                continue
            rows += 1
            rec = json.loads(line)
            doi = normalize_doi(rec.get("doi"))
            if doi:
                seen_dois.add(doi)
            sid = rec.get("source_id")
            if isinstance(sid, str) and sid.strip():
                seen_sids.add(sid.strip())
            title = rec.get("title")
            if isinstance(title, str) and title.strip():
                tk = norm_title_key(title)
                if tk:
                    seen_ty.add((tk, rec.get("year")))
    return seen_dois, seen_sids, seen_ty, rows


def probe_page_size() -> int:
    """Verify pageSize=200 works cleanly; fall back to 100 on error."""
    test_query = STREAMS[0][2]
    try:
        t0 = time.time()
        r = requests.get(
            API_URL,
            params={
                "query": test_query,
                "format": "json",
                "resultType": "core",
                "pageSize": INITIAL_PAGE_SIZE,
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
                log(
                    f"[probe] pageSize={INITIAL_PAGE_SIZE} OK ({dt:.2f}s, "
                    f"{len(res)} results, {len(r.content)/1e6:.2f} MB)"
                )
                return INITIAL_PAGE_SIZE
        log(
            f"[probe] pageSize={INITIAL_PAGE_SIZE} status={r.status_code} "
            f"({dt:.2f}s); falling back to 100"
        )
    except Exception as e:
        log(f"[probe] pageSize={INITIAL_PAGE_SIZE} failed ({e}); falling back to 100")
    return 100


def _retry_delay(resp: requests.Response | None, attempt: int) -> float:
    if resp is not None:
        ra = resp.headers.get("Retry-After")
        if ra:
            try:
                val = float(ra.strip())
                return min(45.0, max(1.0, val)) + random.uniform(0.2, 1.0)
            except ValueError:
                pass
    return min(40.0, (2.0 ** (attempt + 1))) + random.uniform(0.3, 1.5)


def fetch_stream(
    stream_name: str,
    stream_topic: str,
    query: str,
    initial_page_size: int,
    deadline: float,
    registry: DedupeRegistry,
) -> dict[str, Any]:
    t0 = time.time()
    part_path = PARTS_DIR / f"{stream_name}.jsonl.gz"
    session = requests.Session()
    session.headers.update(HEADERS)

    page_size = initial_page_size
    cursor = "*"
    hit_count: int | None = None
    raw_count = 0
    invalid_count = 0
    skipped_wave1 = 0
    skipped_cross = 0
    net_new_count = 0
    retries = 0
    pages = 0
    errors: list[str] = []
    fell_back_100 = False
    stopped_reason = "completed"

    with gzip.open(part_path, "wt", encoding="utf-8", compresslevel=5) as fout:
        while net_new_count < MAX_NEW_PER_STREAM and raw_count < MAX_RAW_PER_STREAM:
            if time.time() >= deadline:
                stopped_reason = "soft_deadline"
                break

            data: dict[str, Any] | None = None
            page_failed_200 = 0
            for attempt in range(MAX_RETRIES_PER_PAGE):
                if time.time() >= deadline:
                    stopped_reason = "soft_deadline"
                    break
                try:
                    r = session.get(
                        API_URL,
                        params={
                            "query": query,
                            "format": "json",
                            "resultType": "core",
                            "pageSize": page_size,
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
                        if page_size == 200:
                            page_failed_200 += 1
                            if page_failed_200 >= 2:
                                page_size = 100
                                fell_back_100 = True
                                log(
                                    f"[{stream_name}] HTTP {r.status_code} twice on pageSize=200 "
                                    "-> switching to 100"
                                )
                        wait = _retry_delay(r, attempt)
                        log(
                            f"[{stream_name}] page={pages+1} HTTP {r.status_code}, "
                            f"retry {attempt+1}/{MAX_RETRIES_PER_PAGE} in {wait:.1f}s (ps={page_size})"
                        )
                        time.sleep(wait)
                        continue
                    err_msg = f"HTTP {r.status_code} at page {pages+1}"
                    errors.append(err_msg)
                    stopped_reason = err_msg
                    break
                except (requests.RequestException, ValueError) as e:
                    retries += 1
                    if page_size == 200:
                        page_failed_200 += 1
                        if page_failed_200 >= 2:
                            page_size = 100
                            fell_back_100 = True
                            log(
                                f"[{stream_name}] error twice on pageSize=200 ({type(e).__name__}) "
                                "-> switching to 100"
                            )
                    wait = _retry_delay(None, attempt)
                    log(
                        f"[{stream_name}] page={pages+1} err={type(e).__name__}: {e}, "
                        f"retry {attempt+1}/{MAX_RETRIES_PER_PAGE} in {wait:.1f}s"
                    )
                    time.sleep(wait)

            if data is None:
                if stopped_reason == "completed":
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

            pages += 1
            for rec in results:
                if net_new_count >= MAX_NEW_PER_STREAM:
                    break
                raw_count += 1
                if not isinstance(rec, dict):
                    invalid_count += 1
                    continue
                norm = normalize_record(rec, stream_topic)
                if norm is None:
                    invalid_count += 1
                    continue
                status = registry.try_claim(norm)
                if status == "wave1":
                    skipped_wave1 += 1
                    continue
                if status == "cross_stream":
                    skipped_cross += 1
                    continue
                fout.write(json.dumps(norm, ensure_ascii=False) + "\n")
                net_new_count += 1

            fout.flush()

            if net_new_count >= MAX_NEW_PER_STREAM:
                stopped_reason = "max_new_cap"
                log(
                    f"[{stream_name}] progress: net_new={net_new_count}/{MAX_NEW_PER_STREAM} "
                    f"raw={raw_count} w1_skip={skipped_wave1} x_skip={skipped_cross} "
                    f"hitCount={hit_count} pages={pages} elapsed={time.time()-t0:.1f}s"
                )
                break

            if raw_count >= MAX_RAW_PER_STREAM:
                stopped_reason = "max_raw_cap"
                break

            if pages % 8 == 0 or (hit_count and raw_count >= hit_count):
                log(
                    f"[{stream_name}] progress: net_new={net_new_count}/{MAX_NEW_PER_STREAM} "
                    f"raw={raw_count} w1_skip={skipped_wave1} x_skip={skipped_cross} "
                    f"hitCount={hit_count} pages={pages} ps={page_size} elapsed={time.time()-t0:.1f}s"
                )

            next_cursor = data.get("nextCursorMark")
            if not next_cursor or next_cursor == cursor:
                stopped_reason = "end_of_cursor"
                break
            cursor = next_cursor

            time.sleep(INTER_PAGE_DELAY)

    session.close()
    elapsed = time.time() - t0
    log(
        f"[{stream_name}] DONE reason={stopped_reason} net_new={net_new_count} raw={raw_count} "
        f"w1_skip={skipped_wave1} x_skip={skipped_cross} invalid={invalid_count} "
        f"hitCount={hit_count} pages={pages} retries={retries} ps_final={page_size} time={elapsed:.1f}s"
    )
    return {
        "stream": stream_name,
        "topic": stream_topic,
        "hit_count": hit_count,
        "raw": raw_count,
        "net_new": net_new_count,
        "skipped_wave1": skipped_wave1,
        "skipped_cross_stream": skipped_cross,
        "invalid": invalid_count,
        "pages": pages,
        "retries": retries,
        "fell_back_100": fell_back_100,
        "stopped_reason": stopped_reason,
        "errors": errors,
        "elapsed": round(elapsed, 2),
        "part_path": str(part_path),
    }


def validate_record(rec: dict[str, Any]) -> None:
    if set(rec.keys()) != EXPECTED_KEYS:
        raise ValueError(f"Schema mismatch: {set(rec.keys()) ^ EXPECTED_KEYS}")
    if rec["source"] != "europepmc":
        raise ValueError(f"Invalid source: {rec['source']}")
    if not isinstance(rec["title"], str) or not rec["title"].strip():
        raise ValueError("Empty title")
    if not isinstance(rec["url"], str) or not (rec["url"].startswith("https://") or rec["url"].startswith("http://")):
        raise ValueError(f"Invalid url: {rec['url']}")
    if not isinstance(rec["cited_by"], int) or rec["cited_by"] < 0:
        raise ValueError(f"Invalid cited_by: {rec['cited_by']}")
    if not isinstance(rec["is_oa"], bool):
        raise ValueError(f"Invalid is_oa: {rec['is_oa']}")
    if rec["doi"] is not None:
        d = rec["doi"]
        if d != d.strip().lower() or not d.startswith("10."):
            raise ValueError(f"Invalid normalized doi: {d}")
    if rec["year"] is not None and not isinstance(rec["year"], int):
        raise ValueError(f"Invalid year type: {type(rec['year'])}")
    ab = rec["abstract"]
    if ab is not None and (len(ab) > MAX_ABSTRACT_CHARS or "<jats:" in ab.lower()):
        raise ValueError(f"Invalid abstract (len={len(ab)})")
    if not isinstance(rec["topics"], list) or not isinstance(rec["direct_taxon_ids"], list) or not isinstance(rec["direct_park_ids"], list):
        raise ValueError("topics/direct_*_ids must be lists")


def merge_and_write(
    stats: list[dict[str, Any]],
    wave1_dois: set[str],
) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    seen_dois_out: set[str] = set()
    seen_sids_out: set[str] = set()
    defensive_dupes = 0
    wave1_leaks = 0

    for st in stats:
        pp = Path(st["part_path"])
        if not pp.exists():
            continue
        with gzip.open(pp, "rt", encoding="utf-8") as fin:
            for line in fin:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                doi = rec.get("doi")
                sid = rec.get("source_id")
                if doi and doi in wave1_dois:
                    wave1_leaks += 1
                    continue
                if (doi and doi in seen_dois_out) or (sid and sid in seen_sids_out):
                    defensive_dupes += 1
                    continue
                validate_record(rec)
                if doi:
                    seen_dois_out.add(doi)
                if sid:
                    seen_sids_out.add(sid)
                records.append(rec)

    records.sort(key=lambda r: (r["cited_by"], r["year"] or 0), reverse=True)

    oa_count = 0
    pmc_oa_count = 0
    abstract_count = 0
    journal_counts: Counter[str] = Counter()
    stream_topic_counts: Counter[str] = Counter()
    year_counts: Counter[str] = Counter()
    stream_topic_set = {s[1] for s in STREAMS}

    tmp_out = OUT_DIR / ".epmc_deep_w2.jsonl.gz.tmp"
    with gzip.open(tmp_out, "wt", encoding="utf-8", compresslevel=6) as fout:
        for rec in records:
            if rec["is_oa"]:
                oa_count += 1
                if rec.get("oa_url") and "europepmc.org/article/PMC/" in rec["oa_url"]:
                    pmc_oa_count += 1
            if rec.get("abstract"):
                abstract_count += 1
            if rec.get("journal"):
                journal_counts[rec["journal"]] += 1
            y = rec.get("year")
            if isinstance(y, int):
                decade = f"{(y // 10) * 10}s"
                year_counts[decade] += 1
            for t in rec["topics"]:
                if t in stream_topic_set:
                    stream_topic_counts[t] += 1
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
        fout.flush()

    os.replace(tmp_out, OUT_FILE)
    file_bytes = OUT_FILE.stat().st_size

    return {
        "total_net_new": len(records),
        "unique_dois": len(seen_dois_out),
        "no_doi_count": len(records) - len(seen_dois_out),
        "oa_count": oa_count,
        "pmc_oa_count": pmc_oa_count,
        "abstract_count": abstract_count,
        "defensive_dupes": defensive_dupes,
        "wave1_leaks": wave1_leaks,
        "file_bytes": file_bytes,
        "top_journals": journal_counts.most_common(15),
        "stream_topic_counts": stream_topic_counts.most_common(),
        "decades": year_counts.most_common(),
    }


def main() -> int:
    start = time.time()
    deadline = start + SOFT_DEADLINE_SEC

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if PARTS_DIR.exists():
        shutil.rmtree(PARTS_DIR)
    PARTS_DIR.mkdir(parents=True, exist_ok=True)

    log(f"[init] Loading Wave 1 baseline from {WAVE1_FILE} ...")
    t_load = time.time()
    wave1_dois, wave1_sids, wave1_ty, wave1_rows = load_wave1_index(WAVE1_FILE)
    log(
        f"[init] Loaded Wave 1: rows={wave1_rows} dois={len(wave1_dois)} "
        f"sids={len(wave1_sids)} ty={len(wave1_ty)} in {time.time()-t_load:.2f}s"
    )

    registry = DedupeRegistry(wave1_dois, wave1_sids, wave1_ty)
    page_size = probe_page_size()
    log(
        f"[start] Europe PMC Wave 2 Deep harvest: {len(STREAMS)} streams, "
        f"max_new_per_stream={MAX_NEW_PER_STREAM}, max_raw_per_stream={MAX_RAW_PER_STREAM}, "
        f"workers={MAX_WORKERS}, initial_pageSize={page_size}, soft_deadline={SOFT_DEADLINE_SEC}s"
    )

    stats: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        fut_map = {
            ex.submit(fetch_stream, name, topic, query, page_size, deadline, registry): name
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
                        "net_new": 0,
                        "skipped_wave1": 0,
                        "skipped_cross_stream": 0,
                        "invalid": 0,
                        "pages": 0,
                        "retries": 0,
                        "fell_back_100": False,
                        "stopped_reason": f"exception: {e}",
                        "errors": [str(e)],
                        "elapsed": 0.0,
                        "part_path": str(PARTS_DIR / f"{name}.jsonl.gz"),
                    }
                )

    order = {s[0]: i for i, s in enumerate(STREAMS)}
    stats.sort(key=lambda s: order.get(s["stream"], 999))

    log("[merge] Validating schema, verifying zero Wave 1 overlap, and writing atomically...")
    summary = merge_and_write(stats, wave1_dois)

    shutil.rmtree(PARTS_DIR, ignore_errors=True)

    total_time = time.time() - start
    report = {
        "wave1_file": str(WAVE1_FILE),
        "wave1_rows": wave1_rows,
        "wave1_dois": len(wave1_dois),
        "initial_page_size": page_size,
        "max_new_per_stream": MAX_NEW_PER_STREAM,
        "workers": MAX_WORKERS,
        "soft_deadline_sec": SOFT_DEADLINE_SEC,
        "runtime_sec": round(total_time, 2),
        "output_file": str(OUT_FILE),
        "streams": stats,
        "summary": summary,
    }
    log("\n=== EUROPE PMC WAVE 2 DEEP SUMMARY ===")
    log(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
