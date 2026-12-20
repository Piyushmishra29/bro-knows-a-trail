#!/usr/bin/env python3
"""
Wave 2 Harvester 1 — Crossref Mega-Journals Completion + 16 NEW Taxon-Gap Journals.

1. Loads all DOIs/URLs already collected in Wave 1:
     /home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/crossref.jsonl.gz
   so ONLY net-new articles are written.
2. Harvests 23 journals (7 Wave 1 completions + 16 NEW taxon-gap journals)
   via the Crossref polite pool API (rows=1000, cursor=*,
   sort=is-referenced-by-count&order=desc, MAX_WORKERS=3, 0.40s shared interval,
   round-robin scheduling, soft deadline 660s).
3. Caps net-new writes at 25,000 for Zootaxa and 12,000 for all other journals.
4. Writes atomically via .tmp -> os.replace() to:
     /home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/crossref_w2a.jsonl.gz
5. Validates the entire output file (bad_schema=0, zero Wave 1 DOI overlap,
   zero duplicate DOIs) and prints exact per-journal & category stats.
"""

from __future__ import annotations

import collections
import dataclasses
import gzip
import html
import json
import os
import re
import signal
import sys
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from typing import Any, Dict, List, Optional, Set, Tuple

import requests

API_URL = "https://api.crossref.org/works"
MAILTO = "research@broknowsaspot.online"
USER_AGENT = (
    f"BKASWildlife/1.0 (https://broknowsaspot.online; mailto:{MAILTO})"
)
SELECT_FIELDS = (
    "DOI,title,author,published,published-print,published-online,"
    "container-title,is-referenced-by-count,abstract,URL,license,subject"
)

WAVE1_PATH = (
    "/home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/"
    "crossref.jsonl.gz"
)
OUTPUT_PATH = (
    "/home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/"
    "crossref_w2a.jsonl.gz"
)
TMP_OUTPUT_PATH = OUTPUT_PATH + ".tmp"

DEFAULT_MAX_NEW = 12_000
ZOOTAXA_MAX_NEW = 25_000
DEFAULT_PAGE_SIZE = 1_000
FALLBACK_PAGE_SIZE = 250
MAX_WORKERS = 3            # matches Crossref x-concurrency-limit: 3
MIN_REQUEST_INTERVAL = 0.40  # <= 2.5 req/s (safely under 3/s polite limit)
CONNECT_TIMEOUT = 10
READ_TIMEOUT = 25
MAX_RETRIES_PER_PAGE = 4
SOFT_DEADLINE_SECONDS = 660  # 11.0 minutes soft wall-clock bound
FLUSH_EVERY = 2_000
ABSTRACT_MAX_CHARS = 1_200

# (canonical_name, issn, category, is_wave1_completion, max_new)
# Put 16 NEW taxon-gap journals first, then 7 Wave 1 completions.
JOURNALS: List[Tuple[str, str, str, bool, int]] = [
    # 16 NEW taxon-gap journals
    # Fungi
    ("Mycologia", "0027-5514", "Mycology", False, DEFAULT_MAX_NEW),
    ("Persoonia", "0031-5850", "Mycology", False, DEFAULT_MAX_NEW),
    ("Studies in Mycology", "0166-0616", "Mycology", False, DEFAULT_MAX_NEW),
    # Arachnids
    ("Journal of Arachnology", "0161-8202", "Arachnology", False, DEFAULT_MAX_NEW),
    # Mollusks
    ("Journal of Molluscan Studies", "0260-1230", "Malacology", False, DEFAULT_MAX_NEW),
    # Crustaceans
    ("Journal of Crustacean Biology", "0278-0372", "Carcinology", False, DEFAULT_MAX_NEW),
    # Birds
    ("Ornithological Applications", "0010-5422", "Ornithology", False, DEFAULT_MAX_NEW),
    ("Ornithology", "0004-8038", "Ornithology", False, DEFAULT_MAX_NEW),
    ("Journal of Field Ornithology", "0273-8570", "Ornithology", False, DEFAULT_MAX_NEW),
    # Bats
    ("Acta Chiropterologica", "1508-1109", "Mammalogy", False, DEFAULT_MAX_NEW),
    # Insects
    ("Systematic Entomology", "0307-6970", "Entomology", False, DEFAULT_MAX_NEW),
    ("Ecological Entomology", "0307-6946", "Entomology", False, DEFAULT_MAX_NEW),
    (
        "Annals of the Entomological Society of America",
        "0013-8746",
        "Entomology",
        False,
        DEFAULT_MAX_NEW,
    ),
    # Flora
    ("Taxon", "0040-0262", "Botany", False, DEFAULT_MAX_NEW),
    ("American Journal of Botany", "0002-9122", "Botany", False, DEFAULT_MAX_NEW),
    ("New Phytologist", "0028-646X", "Botany", False, DEFAULT_MAX_NEW),
    # 7 Wave 1 completions (skip seen_dois from crossref.jsonl.gz)
    ("Zootaxa", "1175-5326", "Taxonomy", True, ZOOTAXA_MAX_NEW),
    ("Phytotaxa", "1179-3163", "Taxonomy", True, DEFAULT_MAX_NEW),
    ("Journal of Fish Biology", "0022-1112", "Ichthyology", True, DEFAULT_MAX_NEW),
    ("Marine Ecology Progress Series", "0171-8630", "Marine Ecology", True, DEFAULT_MAX_NEW),
    ("Conservation Biology", "0888-8892", "Conservation", True, DEFAULT_MAX_NEW),
    ("Biological Conservation", "0006-3207", "Conservation", True, DEFAULT_MAX_NEW),
    ("ZooKeys", "1313-2970", "Taxonomy", True, DEFAULT_MAX_NEW),
]

REQUIRED_KEYS = {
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

RE_LEADING_ABSTRACT_TITLE = re.compile(
    r"^\s*<(?:[a-zA-Z0-9_-]+:)?title[^>]*>\s*abstract\s*</(?:[a-zA-Z0-9_-]+:)?title>",
    re.IGNORECASE,
)
RE_XML_HTML_TAG = re.compile(r"<[^>]+>")
RE_WHITESPACE = re.compile(r"\s+")
RE_DOI_PREFIX = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
RE_HAS_TAG = re.compile(r"<\/?[a-zA-Z][^>]*>")


def clean_text(raw: Optional[str]) -> str:
    if not raw:
        return ""
    text = RE_XML_HTML_TAG.sub(" ", raw)
    text = html.unescape(text)
    if "<" in text and ">" in text:
        text = RE_XML_HTML_TAG.sub(" ", text)
    return RE_WHITESPACE.sub(" ", text).strip()


def clean_abstract(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    text = RE_LEADING_ABSTRACT_TITLE.sub("", raw, count=1)
    text = clean_text(text)
    if text.lower().startswith("abstract ") and len(text) > 30:
        text = text[9:].lstrip(":-. ")
    if not text:
        return None
    if len(text) > ABSTRACT_MAX_CHARS:
        cut = text[: ABSTRACT_MAX_CHARS - 3]
        last_space = cut.rfind(" ")
        if last_space > ABSTRACT_MAX_CHARS - 120:
            cut = cut[:last_space]
        text = cut.rstrip(" ,;:-") + "..."
    return text


def normalize_doi(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    doi = RE_DOI_PREFIX.sub("", raw.strip()).strip().lower()
    if not doi or not doi.startswith("10."):
        return None
    return doi


def format_authors(raw_authors: Any) -> Optional[str]:
    if not raw_authors or not isinstance(raw_authors, list):
        return None
    names: List[str] = []
    for a in raw_authors:
        if not isinstance(a, dict):
            continue
        given = clean_text(a.get("given"))
        family = clean_text(a.get("family"))
        if given and family:
            names.append(f"{given} {family}")
        elif family:
            names.append(family)
        elif a.get("name"):
            nm = clean_text(a.get("name"))
            if nm:
                names.append(nm)
        if len(names) >= 4:
            break
    if not names:
        return None
    if len(raw_authors) > 3:
        return ", ".join(names[:3]) + " et al."
    return ", ".join(names[:3])


def extract_year(item: Dict[str, Any]) -> Optional[int]:
    for key in ("published", "published-print", "published-online"):
        block = item.get(key)
        if isinstance(block, dict):
            parts = block.get("date-parts")
            if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
                try:
                    yr = int(parts[0][0])
                    if 1900 <= yr <= 2027:
                        return yr
                except (TypeError, ValueError):
                    pass
    return None


def detect_oa(item: Dict[str, Any], canonical_url: str) -> Tuple[bool, Optional[str]]:
    licenses = item.get("license")
    if isinstance(licenses, list):
        for lic in licenses:
            if not isinstance(lic, dict):
                continue
            lic_url = str(lic.get("URL") or "").lower()
            if "creativecommons.org" in lic_url:
                return True, canonical_url
    return False, None


def normalize_item(
    item: Dict[str, Any], fallback_journal: str, category: str
) -> Optional[Dict[str, Any]]:
    raw_titles = item.get("title")
    title = ""
    if isinstance(raw_titles, list):
        for t in raw_titles:
            title = clean_text(t)
            if title:
                break
    elif isinstance(raw_titles, str):
        title = clean_text(raw_titles)
    if not title:
        return None

    doi = normalize_doi(item.get("DOI"))
    raw_url = str(item.get("URL") or "").strip()
    if doi:
        url = f"https://doi.org/{doi}"
    elif raw_url.startswith("http://") or raw_url.startswith("https://"):
        url = raw_url
    else:
        return None

    journal = fallback_journal
    containers = item.get("container-title")
    if isinstance(containers, list):
        for c in containers:
            cleaned = clean_text(c)
            if cleaned:
                journal = cleaned
                break

    try:
        cited_by = max(0, int(item.get("is-referenced-by-count") or 0))
    except (TypeError, ValueError):
        cited_by = 0

    is_oa, oa_url = detect_oa(item, url)
    abstract = clean_abstract(item.get("abstract"))

    topics: List[str] = []
    seen_topics: Set[str] = set()
    for t in [category] + (item.get("subject") if isinstance(item.get("subject"), list) else []):
        ct = clean_text(t)
        if ct and ct.lower() not in seen_topics:
            seen_topics.add(ct.lower())
            topics.append(ct)
            if len(topics) >= 10:
                break

    return {
        "doi": doi,
        "source": "crossref",
        "source_id": doi,
        "title": title,
        "authors": format_authors(item.get("author")),
        "year": extract_year(item),
        "journal": journal,
        "cited_by": cited_by,
        "is_oa": is_oa,
        "oa_url": oa_url,
        "url": url,
        "abstract": abstract,
        "topics": topics,
        "direct_taxon_ids": [],
        "direct_park_ids": [],
    }


def load_wave1_seen() -> Tuple[Set[str], Set[str], int]:
    """Load already-collected DOIs and URLs from Wave 1 crossref.jsonl.gz."""
    seen_dois: Set[str] = set()
    seen_urls: Set[str] = set()
    rows = 0
    if not os.path.exists(WAVE1_PATH):
        print(f"[warn] Wave 1 file not found: {WAVE1_PATH}", flush=True)
        return seen_dois, seen_urls, rows
    with gzip.open(WAVE1_PATH, "rt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows += 1
            rec = json.loads(line)
            doi = normalize_doi(rec.get("doi"))
            if doi:
                seen_dois.add(doi)
            u = rec.get("url")
            if isinstance(u, str) and u:
                seen_urls.add(u)
    return seen_dois, seen_urls, rows


class GlobalRateLimiter:
    """Thread-safe minimum-interval limiter with shared 429 cooldown."""

    def __init__(self, min_interval: float) -> None:
        self._lock = threading.Lock()
        self._min_interval = min_interval
        self._next_allowed = 0.0

    def wait(self, stop_event: threading.Event) -> bool:
        while not stop_event.is_set():
            with self._lock:
                now = time.monotonic()
                delay = self._next_allowed - now
                if delay <= 0:
                    self._next_allowed = now + self._min_interval
                    return True
            stop_event.wait(min(delay, 0.5))
        return False

    def backoff(self, seconds: float) -> None:
        with self._lock:
            target = time.monotonic() + seconds
            if target > self._next_allowed:
                self._next_allowed = target


@dataclasses.dataclass
class JournalState:
    name: str
    issn: str
    category: str
    is_w1: bool
    max_new: int
    cursor: str = "*"
    page_size: int = DEFAULT_PAGE_SIZE
    use_sort: bool = True
    total_available: Optional[int] = None
    fetched_raw: int = 0
    written: int = 0
    skipped_w1: int = 0
    skipped_w2_dupe: int = 0
    oa_count: int = 0
    abstract_count: int = 0
    pages_ok: int = 0
    retries_on_page: int = 0
    done: bool = False
    status: str = "pending"
    last_error: Optional[str] = None


_thread_local = threading.local()


def get_session() -> requests.Session:
    sess = getattr(_thread_local, "session", None)
    if sess is None:
        sess = requests.Session()
        sess.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        _thread_local.session = sess
    return sess


def fetch_one_page(
    state: JournalState,
    limiter: GlobalRateLimiter,
    stop_event: threading.Event,
    deadline: float,
) -> Tuple[JournalState, Optional[List[Dict[str, Any]]], Optional[str], Optional[int], Optional[str]]:
    if time.monotonic() >= deadline or stop_event.is_set():
        return state, None, None, None, "deadline"

    if not limiter.wait(stop_event):
        return state, None, None, None, "stopped"

    params: Dict[str, Any] = {
        "filter": f"issn:{state.issn},type:journal-article,from-pub-date:2000-01-01",
        "rows": state.page_size,
        "cursor": state.cursor,
        "select": SELECT_FIELDS,
        "mailto": MAILTO,
    }
    if state.use_sort:
        params["sort"] = "is-referenced-by-count"
        params["order"] = "desc"

    sess = get_session()
    try:
        resp = sess.get(API_URL, params=params, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
    except requests.RequestException as exc:
        if state.page_size > FALLBACK_PAGE_SIZE:
            state.page_size = FALLBACK_PAGE_SIZE
        backoff_s = min(12.0, 1.5 * (2 ** state.retries_on_page))
        limiter.backoff(min(backoff_s, 2.0))
        return state, None, None, None, f"request_error:{type(exc).__name__}"

    if resp.status_code == 429:
        retry_after = resp.headers.get("Retry-After")
        wait_s = min(30.0, 2.0 * (2 ** state.retries_on_page))
        if retry_after:
            try:
                wait_s = max(wait_s, min(30.0, float(retry_after)))
            except ValueError:
                pass
        limiter.backoff(wait_s)
        return state, None, None, None, f"http_429(backoff={wait_s:.1f}s)"

    if resp.status_code in (500, 502, 503, 504):
        if state.page_size > FALLBACK_PAGE_SIZE:
            state.page_size = FALLBACK_PAGE_SIZE
        backoff_s = min(20.0, 1.5 * (2 ** state.retries_on_page))
        limiter.backoff(min(backoff_s, 3.0))
        return state, None, None, None, f"http_{resp.status_code}"

    if resp.status_code == 400 and state.use_sort and state.cursor == "*":
        state.use_sort = False
        return state, None, None, None, "http_400_sort_fallback"

    if resp.status_code != 200:
        return state, None, None, None, f"http_{resp.status_code}_fatal"

    try:
        msg = resp.json()["message"]
    except (ValueError, KeyError, TypeError) as exc:
        return state, None, None, None, f"json_error:{type(exc).__name__}"

    items = msg.get("items")
    if not isinstance(items, list):
        return state, None, None, None, "bad_items_type"
    next_cursor = msg.get("next-cursor")
    total_results = msg.get("total-results")
    return state, items, next_cursor, total_results, None


def validate_output(path: str, w1_dois: Set[str]) -> Dict[str, Any]:
    rows = 0
    bad_schema = 0
    bad_samples: List[str] = []
    dois_seen: Set[str] = set()
    dup_dois = 0
    w1_overlap = 0
    oa_count = 0
    abs_count = 0
    tag_in_abs = 0
    journal_counts: collections.Counter[str] = collections.Counter()

    with gzip.open(path, "rt", encoding="utf-8") as f:
        for idx, line in enumerate(f, 1):
            rows += 1
            try:
                rec = json.loads(line)
            except ValueError as e:
                bad_schema += 1
                if len(bad_samples) < 5:
                    bad_samples.append(f"line {idx}: json error {e}")
                continue

            err = None
            if not isinstance(rec, dict) or set(rec.keys()) != REQUIRED_KEYS:
                err = "key_mismatch"
            elif rec["source"] != "crossref":
                err = "bad_source"
            elif not isinstance(rec["title"], str) or not rec["title"].strip():
                err = "bad_title"
            elif rec["doi"] is not None and (
                not isinstance(rec["doi"], str)
                or rec["doi"] != rec["doi"].strip().lower()
                or not rec["doi"].startswith("10.")
            ):
                err = "bad_doi"
            elif rec["year"] is not None and not (
                isinstance(rec["year"], int) and not isinstance(rec["year"], bool)
            ):
                err = "bad_year"
            elif not (
                isinstance(rec["cited_by"], int)
                and not isinstance(rec["cited_by"], bool)
                and rec["cited_by"] >= 0
            ):
                err = "bad_cited_by"
            elif not isinstance(rec["is_oa"], bool):
                err = "bad_is_oa"
            elif rec["oa_url"] is not None and not (
                isinstance(rec["oa_url"], str)
                and (rec["oa_url"].startswith("http://") or rec["oa_url"].startswith("https://"))
            ):
                err = "bad_oa_url"
            elif not (
                isinstance(rec["url"], str)
                and (rec["url"].startswith("http://") or rec["url"].startswith("https://"))
            ):
                err = "bad_url"
            elif rec["abstract"] is not None and (
                not isinstance(rec["abstract"], str) or len(rec["abstract"]) > ABSTRACT_MAX_CHARS
            ):
                err = "bad_abstract"
            elif not (
                isinstance(rec["topics"], list)
                and isinstance(rec["direct_taxon_ids"], list)
                and isinstance(rec["direct_park_ids"], list)
            ):
                err = "bad_list_field"

            if err:
                bad_schema += 1
                if len(bad_samples) < 5:
                    bad_samples.append(f"line {idx}: {err}")
                continue

            doi = rec["doi"]
            if doi:
                if doi in dois_seen:
                    dup_dois += 1
                else:
                    dois_seen.add(doi)
                if doi in w1_dois:
                    w1_overlap += 1
            if rec["is_oa"]:
                oa_count += 1
            if rec["abstract"]:
                abs_count += 1
                if RE_HAS_TAG.search(rec["abstract"]):
                    tag_in_abs += 1
            journal_counts[rec["journal"] or "Unknown"] += 1

    return {
        "rows": rows,
        "bad_schema": bad_schema,
        "bad_samples": bad_samples,
        "unique_dois": len(dois_seen),
        "dup_dois": dup_dois,
        "w1_overlap": w1_overlap,
        "oa_count": oa_count,
        "abs_count": abs_count,
        "tag_in_abs": tag_in_abs,
        "top_journals": journal_counts.most_common(10),
    }


def main() -> int:
    start_time = time.monotonic()
    deadline = start_time + SOFT_DEADLINE_SECONDS
    stop_event = threading.Event()

    def handle_signal(signum: int, _frame: Any) -> None:
        print(
            f"\n[signal] Received {signum}; finishing in-flight requests and flushing...",
            flush=True,
        )
        stop_event.set()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    if os.path.exists(TMP_OUTPUT_PATH):
        os.remove(TMP_OUTPUT_PATH)

    print(f"Loading Wave 1 DOIs from {WAVE1_PATH} ...", flush=True)
    t_load = time.monotonic()
    w1_seen_dois, w1_seen_urls, w1_rows = load_wave1_seen()
    print(
        f"Loaded {w1_rows:,} Wave 1 rows ({len(w1_seen_dois):,} unique DOIs, "
        f"{len(w1_seen_urls):,} URLs) in {time.monotonic() - t_load:.2f}s",
        flush=True,
    )

    states: List[JournalState] = [
        JournalState(name=name, issn=issn, category=cat, is_w1=is_w1, max_new=max_new)
        for name, issn, cat, is_w1, max_new in JOURNALS
    ]
    queue: collections.deque[JournalState] = collections.deque(states)
    limiter = GlobalRateLimiter(MIN_REQUEST_INTERVAL)

    w2_seen_dois: Set[str] = set()
    w2_seen_urls: Set[str] = set()
    total_written = 0
    total_oa = 0
    total_abstract = 0
    total_skipped_w1 = 0
    total_skipped_w2 = 0
    total_dropped = 0
    http_429_count = 0
    retry_errors: List[str] = []

    print(
        f"Starting Crossref Wave 2A harvest for {len(states)} journals "
        f"(16 NEW + 7 W1 completions, workers={MAX_WORKERS}, rows={DEFAULT_PAGE_SIZE}, "
        f"interval={MIN_REQUEST_INTERVAL}s, deadline={SOFT_DEADLINE_SECONDS}s)",
        flush=True,
    )

    gz_file = gzip.open(TMP_OUTPUT_PATH, mode="wt", encoding="utf-8", compresslevel=6)
    records_since_flush = 0
    last_progress_log = start_time
    deadline_reached = False

    try:
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            in_flight: Dict[Any, JournalState] = {}

            def submit_available() -> None:
                while len(in_flight) < MAX_WORKERS and queue and not stop_event.is_set():
                    if time.monotonic() >= deadline:
                        break
                    st = queue.popleft()
                    fut = executor.submit(fetch_one_page, st, limiter, stop_event, deadline)
                    in_flight[fut] = st

            submit_available()

            while in_flight:
                done_futs, _ = wait(in_flight.keys(), return_when=FIRST_COMPLETED, timeout=5.0)
                if not done_futs:
                    if time.monotonic() >= deadline:
                        deadline_reached = True
                        stop_event.set()
                    continue

                for fut in done_futs:
                    in_flight.pop(fut)
                    st, items, next_cursor, total_results, err = fut.result()

                    if err is not None:
                        if err in ("deadline", "stopped"):
                            deadline_reached = True
                            st.status = "partial_deadline" if st.written > 0 else "skipped_deadline"
                            continue

                        if err.startswith("http_429"):
                            http_429_count += 1

                        if err == "http_400_sort_fallback":
                            st.last_error = err
                            queue.appendleft(st)
                            continue

                        if err.endswith("_fatal"):
                            st.done = True
                            st.status = f"error:{err}"
                            st.last_error = err
                            retry_errors.append(f"{st.name}({st.issn}): {err}")
                            print(f"  [SKIP] {st.name} ({st.issn}): {err}", flush=True)
                            continue

                        st.retries_on_page += 1
                        st.last_error = err
                        if st.retries_on_page <= MAX_RETRIES_PER_PAGE:
                            queue.append(st)
                        else:
                            st.done = True
                            st.status = "partial_error" if st.written > 0 else "failed"
                            retry_errors.append(
                                f"{st.name}({st.issn}): max_retries({err}) after {st.written} new rows"
                            )
                            print(
                                f"  [SKIP] {st.name} ({st.issn}): gave up after {MAX_RETRIES_PER_PAGE} retries "
                                f"({err}); kept {st.written} new rows",
                                flush=True,
                            )
                        continue

                    # Successful page fetch
                    st.retries_on_page = 0
                    st.pages_ok += 1
                    if st.total_available is None and isinstance(total_results, int):
                        st.total_available = total_results

                    assert items is not None
                    if not items:
                        st.done = True
                        st.status = "complete"
                    else:
                        for item in items:
                            st.fetched_raw += 1
                            if st.written >= st.max_new:
                                continue
                            rec = normalize_item(item, st.name, st.category)
                            if rec is None:
                                total_dropped += 1
                                continue

                            doi = rec["doi"]
                            if doi:
                                if doi in w1_seen_dois:
                                    st.skipped_w1 += 1
                                    total_skipped_w1 += 1
                                    continue
                                if doi in w2_seen_dois:
                                    st.skipped_w2_dupe += 1
                                    total_skipped_w2 += 1
                                    continue
                                w2_seen_dois.add(doi)
                            else:
                                u = rec["url"]
                                if u in w1_seen_urls:
                                    st.skipped_w1 += 1
                                    total_skipped_w1 += 1
                                    continue
                                if u in w2_seen_urls:
                                    st.skipped_w2_dupe += 1
                                    total_skipped_w2 += 1
                                    continue
                                w2_seen_urls.add(u)

                            gz_file.write(json.dumps(rec, ensure_ascii=False) + "\n")
                            st.written += 1
                            total_written += 1
                            records_since_flush += 1
                            if rec["is_oa"]:
                                st.oa_count += 1
                                total_oa += 1
                            if rec["abstract"]:
                                st.abstract_count += 1
                                total_abstract += 1

                        if records_since_flush >= FLUSH_EVERY:
                            gz_file.flush()
                            records_since_flush = 0

                        if st.written >= st.max_new:
                            st.done = True
                            st.status = "capped"
                        elif st.total_available is not None and st.fetched_raw >= st.total_available:
                            st.done = True
                            st.status = "complete"
                        elif not next_cursor or next_cursor == st.cursor or len(items) < st.page_size:
                            st.done = True
                            st.status = "complete"
                        else:
                            st.cursor = next_cursor
                            queue.append(st)

                    if st.done:
                        tag = "W1 " if st.is_w1 else "NEW"
                        print(
                            f"  [DONE {tag}] {st.name:46s} ({st.issn}) status={st.status:8s} "
                            f"new={st.written:6d} skip_w1={st.skipped_w1:5d} avail={str(st.total_available):>6s} "
                            f"oa={st.oa_count:5d} abs={st.abstract_count:5d} pg={st.pages_ok}",
                            flush=True,
                        )

                now = time.monotonic()
                if now >= deadline:
                    deadline_reached = True
                if now - last_progress_log >= 30.0:
                    elapsed = now - start_time
                    done_cnt = sum(1 for s in states if s.done)
                    print(
                        f"[progress {elapsed:5.1f}s] journals_done={done_cnt}/{len(states)} "
                        f"queue={len(queue)} new_written={total_written:,} "
                        f"oa={total_oa:,} abs={total_abstract:,} "
                        f"skip_w1={total_skipped_w1:,} dupes_w2={total_skipped_w2:,} 429s={http_429_count}",
                        flush=True,
                    )
                    last_progress_log = now

                if not deadline_reached:
                    submit_available()

        for st in queue:
            if not st.done:
                st.status = "partial_deadline" if st.written > 0 else "skipped_deadline"

    finally:
        gz_file.flush()
        gz_file.close()

    os.replace(TMP_OUTPUT_PATH, OUTPUT_PATH)
    elapsed_total = time.monotonic() - start_time
    file_size_mb = os.path.getsize(OUTPUT_PATH) / (1024 * 1024)

    print("\nValidating output file...", flush=True)
    val = validate_output(OUTPUT_PATH, w1_seen_dois)

    print("\n" + "=" * 108)
    print(
        f"CROSSREF WAVE 2A HARVEST COMPLETE  runtime={elapsed_total:.1f}s  "
        f"deadline_reached={deadline_reached}"
    )
    print(f"Output: {OUTPUT_PATH} ({file_size_mb:.2f} MB)")
    print(
        f"Totals: net_new_rows={total_written:,} | unique_dois={len(w2_seen_dois):,} | "
        f"oa={total_oa:,} ({(100*total_oa/total_written if total_written else 0):.1f}%) | "
        f"abstracts={total_abstract:,} ({(100*total_abstract/total_written if total_written else 0):.1f}%) | "
        f"skipped_w1={total_skipped_w1:,} | skipped_w2={total_skipped_w2:,} | "
        f"dropped_invalid={total_dropped:,} | 429_hits={http_429_count}"
    )
    print(
        f"Validation: rows={val['rows']:,} | bad_schema={val['bad_schema']} | "
        f"unique_dois={val['unique_dois']:,} | dup_dois={val['dup_dois']} | "
        f"w1_overlap={val['w1_overlap']} | tag_in_abs={val['tag_in_abs']}"
    )
    if val["bad_samples"]:
        print(f"Bad samples: {val['bad_samples']}")
    print("-" * 108)
    print(
        f"{'Tag':3s} {'Journal':46s} {'ISSN':9s} {'New':>7s} {'SkipW1':>7s} "
        f"{'Avail':>7s} {'OA':>6s} {'Abs':>6s} {'Status'}"
    )
    print("-" * 108)
    cat_counts: Dict[str, int] = collections.Counter()
    w1_new_total = 0
    new_j_total = 0
    for st in states:
        cat_counts[st.category] += st.written
        if st.is_w1:
            w1_new_total += st.written
        else:
            new_j_total += st.written
        tag = "W1" if st.is_w1 else "NEW"
        print(
            f"{tag:3s} {st.name:46s} {st.issn:9s} {st.written:7d} {st.skipped_w1:7d} "
            f"{str(st.total_available or 0):>7s} {st.oa_count:6d} {st.abstract_count:6d} {st.status}"
        )
    print("-" * 108)
    print(f"Group totals: 16 NEW journals={new_j_total:,} | 7 W1 completions={w1_new_total:,}")
    print("Category breakdown:")
    for cat, cnt in cat_counts.most_common():
        print(f"  {cat:22s}: {cnt:,}")
    if retry_errors:
        print("-" * 108)
        print("Errors / skipped journals:")
        for e in retry_errors:
            print(f"  - {e}")
    print("=" * 108, flush=True)
    return 0 if val["bad_schema"] == 0 and val["w1_overlap"] == 0 and val["dup_dois"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
