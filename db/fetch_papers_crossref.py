#!/usr/bin/env python3
"""
Harvest peer-reviewed wildlife, taxonomy, conservation & ecology articles
from 36 premier journals via the Crossref polite pool API.

Outputs normalized, deduplicated gzipped JSONL records to:
  /home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/crossref.jsonl.gz

Strategy:
- Respects Crossref polite pool limits (x-rate-limit-limit: 3/1s,
  x-concurrency-limit: 3) using a shared rate limiter and 3 worker threads.
- Uses rows=1000 (with automatic fallback to rows=250 on timeout/5xx),
  cursor=* pagination, and sort=is-referenced-by-count&order=desc (falling
  back to default sort if a journal rejects sort+cursor).
- Round-robin scheduling fetches 1 page per journal per cycle so every
  journal's highest-impact papers are collected first and all 36 journals
  progress evenly within the bounded wall-clock runtime (~7 min).
- Streams atomically via a .tmp file and replaces the target file cleanly
  even if interrupted or when the soft deadline is reached.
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

OUTPUT_PATH = (
    "/home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/"
    "crossref.jsonl.gz"
)
TMP_OUTPUT_PATH = OUTPUT_PATH + ".tmp"

MAX_PER_JOURNAL = 12_000
DEFAULT_PAGE_SIZE = 1_000
FALLBACK_PAGE_SIZE = 250
MAX_WORKERS = 3            # matches Crossref x-concurrency-limit: 3
MIN_REQUEST_INTERVAL = 0.40  # <= 2.5 req/s (safely under 3/s limit)
CONNECT_TIMEOUT = 10
READ_TIMEOUT = 25
MAX_RETRIES_PER_PAGE = 3
SOFT_DEADLINE_SECONDS = 420  # 7.0 minutes soft wall-clock bound
FLUSH_EVERY = 2_000
ABSTRACT_MAX_CHARS = 1_200

# 36 target premier journals: (canonical_name, issn, category)
JOURNALS: List[Tuple[str, str, str]] = [
    # Taxonomy
    ("Zootaxa", "1175-5326", "Taxonomy"),
    ("ZooKeys", "1313-2970", "Taxonomy"),
    ("PhytoKeys", "1314-2003", "Taxonomy"),
    ("MycoKeys", "1314-4049", "Taxonomy"),
    ("Phytotaxa", "1179-3163", "Taxonomy"),
    ("European Journal of Taxonomy", "2118-9773", "Taxonomy"),
    ("Check List", "1809-127X", "Taxonomy"),
    ("Biodiversity Data Journal", "1314-2828", "Taxonomy"),
    # Conservation & Reserves
    ("Biological Conservation", "0006-3207", "Conservation"),
    ("Conservation Biology", "0888-8892", "Conservation"),
    ("Oryx", "0030-6053", "Conservation"),
    ("Biodiversity and Conservation", "0960-3115", "Conservation"),
    ("Diversity and Distributions", "1366-9516", "Conservation"),
    ("Conservation Letters", "1755-263X", "Conservation"),
    ("Global Ecology and Conservation", "2351-9894", "Conservation"),
    ("Journal for Nature Conservation", "1617-1381", "Conservation"),
    ("PARKS", "0960-233X", "Protected Areas"),
    # Ecology & Biogeography
    ("Ecology Letters", "1461-023X", "Ecology"),
    ("Journal of Biogeography", "0305-0270", "Biogeography"),
    ("Global Ecology and Biogeography", "1466-822X", "Biogeography"),
    ("Global Change Biology", "1354-1013", "Ecology"),
    ("Journal of Animal Ecology", "0021-8790", "Ecology"),
    ("Journal of Applied Ecology", "0021-8901", "Ecology"),
    # Taxon-group flagships
    ("Journal of Mammalogy", "0022-2372", "Mammalogy"),
    ("Mammal Review", "0305-1838", "Mammalogy"),
    ("Ibis", "0019-1019", "Ornithology"),
    ("Bird Conservation International", "0959-2709", "Ornithology"),
    ("Journal of Fish Biology", "0022-1112", "Ichthyology"),
    ("Marine Ecology Progress Series", "0171-8630", "Marine Ecology"),
    ("Coral Reefs", "0722-4028", "Marine Ecology"),
    ("Amphibia-Reptilia", "0173-5373", "Herpetology"),
    ("Herpetologica", "0018-0831", "Herpetology"),
    ("Insect Conservation and Diversity", "1752-458X", "Entomology"),
    ("Fungal Diversity", "1560-2745", "Mycology"),
    ("Botanical Journal of the Linnean Society", "0024-4074", "Botany"),
    ("Journal of Wildlife Management", "0022-541X", "Wildlife Management"),
]

# Precompiled regexes for fast cleaning of JATS/XML/HTML tags & whitespace
RE_LEADING_ABSTRACT_TITLE = re.compile(
    r"^\s*<(?:[a-zA-Z0-9_-]+:)?title[^>]*>\s*abstract\s*</(?:[a-zA-Z0-9_-]+:)?title>",
    re.IGNORECASE,
)
RE_XML_HTML_TAG = re.compile(r"<[^>]+>")
RE_WHITESPACE = re.compile(r"\s+")
RE_DOI_PREFIX = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)


def clean_text(raw: Optional[str]) -> str:
    if not raw:
        return ""
    text = RE_XML_HTML_TAG.sub(" ", raw)
    text = html.unescape(text)
    # Run once more in case entities encoded tags
    if "<" in text and ">" in text:
        text = RE_XML_HTML_TAG.sub(" ", text)
    return RE_WHITESPACE.sub(" ", text).strip()


def clean_abstract(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    text = RE_LEADING_ABSTRACT_TITLE.sub("", raw, count=1)
    text = clean_text(text)
    # Remove redundant bare leading "Abstract " if present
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
    cursor: str = "*"
    page_size: int = DEFAULT_PAGE_SIZE
    use_sort: bool = True
    total_available: Optional[int] = None
    fetched_raw: int = 0
    written: int = 0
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
    """
    Fetch a single cursor page for `state`.
    Returns: (state, items_or_none, next_cursor, total_results, error_msg)
    """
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
        # Fallback to unsorted cursor pagination for this journal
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


def main() -> int:
    start_time = time.monotonic()
    deadline = start_time + SOFT_DEADLINE_SECONDS
    stop_event = threading.Event()

    def handle_signal(signum: int, _frame: Any) -> None:
        print(f"\n[signal] Received {signum}; finishing in-flight requests and flushing...", flush=True)
        stop_event.set()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    if os.path.exists(TMP_OUTPUT_PATH):
        os.remove(TMP_OUTPUT_PATH)

    states: List[JournalState] = [
        JournalState(name=name, issn=issn, category=cat) for name, issn, cat in JOURNALS
    ]
    queue: collections.deque[JournalState] = collections.deque(states)
    limiter = GlobalRateLimiter(MIN_REQUEST_INTERVAL)

    seen_dois: Set[str] = set()
    seen_urls: Set[str] = set()
    total_written = 0
    total_oa = 0
    total_abstract = 0
    total_dupes = 0
    total_dropped = 0
    http_429_count = 0
    retry_errors: List[str] = []

    print(
        f"Starting Crossref harvest for {len(states)} journals "
        f"(workers={MAX_WORKERS}, rows={DEFAULT_PAGE_SIZE}, max_per_journal={MAX_PER_JOURNAL}, "
        f"deadline={SOFT_DEADLINE_SECONDS}s)",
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
                            if st.written > 0:
                                st.status = "partial_deadline"
                            else:
                                st.status = "skipped_deadline"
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
                            # Put back at end of queue so other journals make progress during backoff
                            queue.append(st)
                        else:
                            st.done = True
                            st.status = "partial_error" if st.written > 0 else "failed"
                            retry_errors.append(
                                f"{st.name}({st.issn}): max_retries({err}) after {st.written} rows"
                            )
                            print(
                                f"  [SKIP] {st.name} ({st.issn}): gave up after {MAX_RETRIES_PER_PAGE} retries "
                                f"({err}); kept {st.written} rows",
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
                        continue

                    page_written = 0
                    for item in items:
                        if st.written >= MAX_PER_JOURNAL:
                            break
                        rec = normalize_item(item, st.name, st.category)
                        st.fetched_raw += 1
                        if rec is None:
                            total_dropped += 1
                            continue

                        doi = rec["doi"]
                        if doi:
                            if doi in seen_dois:
                                total_dupes += 1
                                continue
                            seen_dois.add(doi)
                        else:
                            u = rec["url"]
                            if u in seen_urls:
                                total_dupes += 1
                                continue
                            seen_urls.add(u)

                        gz_file.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        page_written += 1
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

                    # Check completion conditions for this journal
                    if st.written >= MAX_PER_JOURNAL:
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
                        print(
                            f"  [DONE] {st.name:40s} ({st.issn}) status={st.status:10s} "
                            f"written={st.written:6d} / avail={str(st.total_available):>6s} "
                            f"oa={st.oa_count:5d} abs={st.abstract_count:5d} pages={st.pages_ok}",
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
                        f"queue={len(queue)} total_written={total_written:,} "
                        f"oa={total_oa:,} abs={total_abstract:,} dupes={total_dupes:,} 429s={http_429_count}",
                        flush=True,
                    )
                    last_progress_log = now

                if not deadline_reached:
                    submit_available()

        # Mark remaining queued journals if deadline hit
        for st in queue:
            if not st.done:
                st.status = "partial_deadline" if st.written > 0 else "skipped_deadline"

    finally:
        gz_file.flush()
        gz_file.close()

    # Atomically promote temp file to final output
    os.replace(TMP_OUTPUT_PATH, OUTPUT_PATH)
    elapsed_total = time.monotonic() - start_time
    file_size_mb = os.path.getsize(OUTPUT_PATH) / (1024 * 1024)

    print("\n" + "=" * 96)
    print(f"CROSSREF HARVEST COMPLETE  runtime={elapsed_total:.1f}s  deadline_reached={deadline_reached}")
    print(f"Output: {OUTPUT_PATH} ({file_size_mb:.2f} MB)")
    print(
        f"Totals: rows={total_written:,} | unique_dois={len(seen_dois):,} | "
        f"oa={total_oa:,} ({(100*total_oa/total_written if total_written else 0):.1f}%) | "
        f"abstracts={total_abstract:,} ({(100*total_abstract/total_written if total_written else 0):.1f}%) | "
        f"dupes_skipped={total_dupes:,} | dropped_invalid={total_dropped:,} | 429_hits={http_429_count}"
    )
    print("-" * 96)
    print(f"{'Journal':42s} {'ISSN':10s} {'Written':>7s} {'Avail':>7s} {'OA':>6s} {'Abs':>6s} {'Status'}")
    print("-" * 96)
    cat_counts: Dict[str, int] = collections.Counter()
    for st in states:
        cat_counts[st.category] += st.written
        print(
            f"{st.name:42s} {st.issn:10s} {st.written:7d} {str(st.total_available or 0):>7s} "
            f"{st.oa_count:6d} {st.abstract_count:6d} {st.status}"
        )
    print("-" * 96)
    print("Category breakdown:")
    for cat, cnt in cat_counts.most_common():
        print(f"  {cat:22s}: {cnt:,}")
    if retry_errors:
        print("-" * 96)
        print("Errors / skipped journals:")
        for e in retry_errors:
            print(f"  - {e}")
    print("=" * 96, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
