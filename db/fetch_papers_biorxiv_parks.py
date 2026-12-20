#!/usr/bin/env python3
"""
Harvest:
  Part A: bioRxiv open preprints (2022-2026) across 5 wildlife-relevant categories.
  Part B: Direct reserve & park field studies via Europe PMC targeted batch queries
          covering all tiger reserves, top national parks per country, and
          UNESCO WH / UNESCO MAB / Ramsar designated parks (up to 1,000 parks).

Output:
  /home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/biorxiv_parks.jsonl.gz
"""

from __future__ import annotations

import argparse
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

import psycopg2
import requests

OUT_PATH = Path(
    "/home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/biorxiv_parks.jsonl.gz"
)
ENV_PATH = Path("/home/piyushmishra/bro-knows-a-trail/db/.env")

USER_AGENT = (
    "BKASWildlife/1.0 (https://broknowsaspot.online; mailto:research@broknowsaspot.online)"
)

BIORXIV_CATEGORIES = [
    ("ecology", "Ecology"),
    ("evolutionary_biology", "Evolutionary Biology"),
    ("zoology", "Zoology"),
    ("plant_biology", "Plant Biology"),
    ("animal_behavior_and_cognition", "Animal Behavior and Cognition"),
]
BIORXIV_YEARS = [2026, 2025, 2024, 2023, 2022]

BIORXIV_BASE = "https://api.biorxiv.org/details/biorxiv"
EUROPEPMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.I)

GENERIC_EXACT_NAMES = {
    "national park",
    "state park",
    "regional park",
    "nature reserve",
    "wildlife sanctuary",
    "protected area",
    "conservation area",
    "marine park",
    "biosphere reserve",
    "forest reserve",
    "national reserve",
    "zona núcleo",
    "zona nucleo",
    "core zone",
    "buffer zone",
    "buffer area",
    "transition zone",
    "ceinture de verdure",
    "greenbelt",
    "circle x ranch",
    "parque nacional",
    "parc national",
    "national forest",
    "game reserve",
    "wetland reserve",
    "national monument",
}

GENERIC_WORD_RE = re.compile(
    r"^(?:the\s+)?(?:national|state|regional|provincial|local|municipal|nature|"
    r"natural|wildlife|marine|forest|biosphere|protected|conservation|game|wetland|"
    r"park|reserve|sanctuary|area|zone|core|buffer|proposed|esz|parque|parc|reserva|"
    r"parco|naturpark|nationalpark|\s|/|-|&|\(|\))+$",
    re.I,
)

SKIP_NAME_PATTERNS = re.compile(
    r"(?:\bESZ\b|\(Proposed\)|\bBuffer\s+(?:Area|Zone)\b|\bCore\s+Zone\b|"
    r"\bTransition\s+Zone\b|\bExtension\b|\bPhase\s+[IVX0-9]+\b|\bSector\b)",
    re.I,
)

_STOP_EVENT = threading.Event()
_TLS = threading.local()


def get_session() -> requests.Session:
    sess = getattr(_TLS, "session", None)
    if sess is None:
        sess = requests.Session()
        sess.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        _TLS.session = sess
    return sess


def log(msg: str) -> None:
    ts = time.strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def clean_text(val: Any, max_len: int | None = None) -> str | None:
    if val is None:
        return None
    s = str(val)
    if not s:
        return None
    # Unescape entities twice for cases like &amp;lt;i&amp;gt;
    s = html.unescape(s)
    s = TAG_RE.sub(" ", s)
    s = html.unescape(s)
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
    if not s or not s.startswith("10."):
        return None
    return s


def format_authors_biorxiv(raw: Any) -> str | None:
    s = clean_text(raw)
    if not s:
        return None
    parts = [p.strip() for p in s.split(";") if p.strip()]
    if not parts:
        return None
    if len(parts) > 4:
        return ", ".join(parts[:3]) + " et al."
    return ", ".join(parts)


def format_authors_epmc(raw: Any) -> str | None:
    s = clean_text(raw)
    if not s:
        return None
    s = s.rstrip(".")
    parts = [p.strip() for p in s.split(",") if p.strip()]
    if not parts:
        return None
    if len(parts) > 4:
        return ", ".join(parts[:3]) + " et al."
    return ", ".join(parts)


def safe_year(val: Any) -> int | None:
    if val is None:
        return None
    m = re.search(r"(19|20)\d{2}", str(val))
    if m:
        yr = int(m.group(0))
        if 1900 <= yr <= 2030:
            return yr
    return None


def http_get_json(
    url: str,
    params: dict[str, Any] | None = None,
    timeout: float = 22.0,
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
            log(f"HTTP {resp.status_code} for {url} (params={str(params)[:80]})")
            return None
        except (requests.RequestException, ValueError):
            if attempt == max_retries - 1:
                return None
            sleep_s = min(1.5 * (2**attempt) + random.uniform(0.2, 0.8), 15.0)
            if deadline is not None and time.monotonic() + sleep_s >= deadline:
                return None
            time.sleep(sleep_s)
    return None


# ---------------------------------------------------------------------------
# Postgres Read-Only Park Selection
# ---------------------------------------------------------------------------
def load_env_password() -> str:
    pw = os.environ.get("POSTGRES_PASSWORD", "")
    if pw:
        return pw
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() == "POSTGRES_PASSWORD":
                    return v.strip().strip('"').strip("'")
    raise RuntimeError("POSTGRES_PASSWORD not found in db/.env")


def is_distinctive_park_name(name: str) -> bool:
    s = name.strip()
    if len(s) < 8:
        return False
    low = s.lower()
    if low in GENERIC_EXACT_NAMES:
        return False
    if GENERIC_WORD_RE.match(low):
        return False
    if SKIP_NAME_PATTERNS.search(s):
        return False
    # Exclude pure numeric or heavily punctuated junk
    letters = sum(1 for ch in s if ch.isalpha())
    if letters < 6:
        return False
    return True


def expand_park_aliases(name: str, kind: str) -> list[str]:
    """Return 1-2 clean distinctive search aliases for a park name."""
    s = re.sub(r"\s+", " ", name.strip())
    # Drop trailing quotes or slashes
    s = s.strip(" /-&,")

    # Handle Indian tiger reserves with composite labels:
    #   "Achanakmar WLS/Tiger Reserve" -> ["Achanakmar Tiger Reserve", "Achanakmar Wildlife Sanctuary"]
    #   "Rajaji National Park/Tiger Reserve" -> ["Rajaji National Park", "Rajaji Tiger Reserve"]
    #   "Periyar National Park & Tiger Reserve" -> ["Periyar National Park", "Periyar Tiger Reserve"]
    if kind == "tiger_reserve":
        m_np_tr = re.match(
            r"^(.+?)\s+National\s+Park\s*(?:/|&|and)\s*Tiger\s+Reserve$", s, re.I
        )
        if m_np_tr:
            base = m_np_tr.group(1).strip()
            return [f"{base} National Park", f"{base} Tiger Reserve"]
        m_wls_tr = re.match(
            r"^(.+?)\s+(?:WLS|Wildlife\s+Sanctuary)\s*(?:/|&|and)\s*Tiger\s+Reserve$",
            s,
            re.I,
        )
        if m_wls_tr:
            base = m_wls_tr.group(1).strip()
            # Handle hyphenated pair like "Similipal-Hadagarh"
            out = [f"{base} Tiger Reserve"]
            if "-" in base:
                first = base.split("-")[0].strip()
                if len(first) >= 5:
                    out.append(f"{first} Tiger Reserve")
            else:
                out.append(f"{base} Wildlife Sanctuary")
            return out
        # Handle "Sunderban Tiger Reserve" -> also "Sundarbans Tiger Reserve"
        if s.lower() == "sunderban tiger reserve":
            return ["Sundarbans Tiger Reserve", "Sunderban Tiger Reserve"]
        if s.lower() == "corbett tiger reserve":
            return ["Corbett Tiger Reserve", "Jim Corbett National Park"]
        if s.lower() == "pakhui tiger reserve":
            return ["Pakhui Tiger Reserve", "Pakke Tiger Reserve"]
        # Strip suffixes like ESZ (Proposed), Buffer Area, Core Zone for tiger reserves
        cleaned = SKIP_NAME_PATTERNS.sub("", s).strip(" /-&,()")
        if cleaned and len(cleaned) >= 10:
            return [cleaned]
        return [s] if len(s) >= 8 else []

    # Strip designation boilerplate suffixes/prefixes that never appear in papers
    s = re.sub(r"\s*--\s*Ramsar.*$", "", s, flags=re.I).strip()
    s = re.sub(r"\s*\(Ramsar(?:\s+Site)?\)\s*$", "", s, flags=re.I).strip()
    s = re.sub(r"^Site\s+of\s+Community\s+importance\s+", "", s, flags=re.I).strip()
    # Replace abbreviated NP in India etc.
    if re.search(r"\bNP$", s):
        s = re.sub(r"\bNP$", "National Park", s)
    if re.search(r"\bWLS$", s):
        s = re.sub(r"\bWLS$", "Wildlife Sanctuary", s)
    # Remove quotes inside search term to avoid breaking Europe PMC query syntax
    s = s.replace('"', "").replace("“", "").replace("”", "").strip()
    if not is_distinctive_park_name(s):
        return []
    return [s]


def select_parks_from_db(max_parks: int = 1000) -> tuple[list[dict[str, Any]], dict[str, list[int]], dict[str, set[str]]]:
    """
    Query Postgres READ-ONLY and return:
      - selected_parks: ordered list of park dicts (id, name, kind, country, tier, aliases)
      - alias_to_ids: lowercase alias -> list of park_ids
      - alias_to_tags: lowercase alias -> set of designation tags
    """
    pw = load_env_password()
    conn = psycopg2.connect(
        host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw
    )
    conn.set_session(readonly=True)
    cur = conn.cursor()

    park_map: dict[int, dict[str, Any]] = {}
    selected_order: list[int] = []

    def add_park(pid: int, name: str, kind: str, country: str | None, sp_cnt: int, tier: str, tag: str) -> None:
        if pid in park_map:
            park_map[pid]["tags"].add(tag)
            return
        if len(selected_order) >= max_parks and tier != "tiger_reserve":
            return
        aliases = expand_park_aliases(name or "", kind or "")
        if not aliases:
            return
        park_map[pid] = {
            "id": int(pid),
            "name": name,
            "kind": kind,
            "country": country,
            "species_count": int(sp_cnt or 0),
            "tier": tier,
            "aliases": aliases,
            "tags": {tag},
        }
        selected_order.append(int(pid))

    # Tier 1: ALL tiger_reserve parks
    cur.execute(
        """
        SELECT id, name, kind, country, COALESCE(species_count, 0)
        FROM parks
        WHERE kind = 'tiger_reserve' AND name IS NOT NULL
        ORDER BY COALESCE(species_count, 0) DESC, id;
        """
    )
    for pid, name, kind, country, sp_cnt in cur.fetchall():
        add_park(pid, name, kind, country, sp_cnt, "tiger_reserve", "Tiger Reserve")

    # Tier 2: ALL UNESCO World Heritage parks
    cur.execute(
        """
        SELECT p.id, p.name, p.kind, p.country, COALESCE(p.species_count, 0)
        FROM parks p
        JOIN protected_designations pd ON pd.park_id = p.id
        WHERE pd.source = 'unesco_wh' AND length(p.name) >= 8
        GROUP BY p.id, p.name, p.kind, p.country, p.species_count
        ORDER BY COALESCE(p.species_count, 0) DESC, p.id;
        """
    )
    for pid, name, kind, country, sp_cnt in cur.fetchall():
        add_park(pid, name, kind, country, sp_cnt, "unesco_wh", "UNESCO World Heritage")

    # Tier 3: Top 5 national parks per country (global diversity across ~92 countries)
    cur.execute(
        """
        WITH ranked AS (
            SELECT id, name, kind, country, COALESCE(species_count, 0) AS sp_cnt,
                   ROW_NUMBER() OVER (
                       PARTITION BY country
                       ORDER BY COALESCE(species_count, 0) DESC, id
                   ) AS rn
            FROM parks
            WHERE kind = 'national_park'
              AND country IS NOT NULL
              AND length(name) >= 8
        )
        SELECT id, name, kind, country, sp_cnt
        FROM ranked
        WHERE rn <= 5
        ORDER BY sp_cnt DESC, id;
        """
    )
    for pid, name, kind, country, sp_cnt in cur.fetchall():
        add_park(pid, name, kind, country, sp_cnt, "national_park", "National Park")

    # Tier 4: UNESCO MAB Biosphere Reserves (top species_count, up to 240 new slots)
    mab_cap = min(max_parks, len(selected_order) + 240)
    cur.execute(
        """
        SELECT p.id, p.name, p.kind, p.country, COALESCE(p.species_count, 0)
        FROM parks p
        JOIN protected_designations pd ON pd.park_id = p.id
        WHERE pd.source = 'unesco_mab' AND length(p.name) >= 8
        GROUP BY p.id, p.name, p.kind, p.country, p.species_count
        ORDER BY COALESCE(p.species_count, 0) DESC, p.id;
        """
    )
    for pid, name, kind, country, sp_cnt in cur.fetchall():
        if len(selected_order) >= mab_cap and pid not in park_map:
            break
        add_park(pid, name, kind, country, sp_cnt, "unesco_mab", "UNESCO Biosphere Reserve")

    # Tier 5: Ramsar wetlands to fill up to max_parks (1,000)
    cur.execute(
        """
        SELECT p.id, p.name, p.kind, p.country, COALESCE(p.species_count, 0)
        FROM parks p
        JOIN protected_designations pd ON pd.park_id = p.id
        WHERE pd.source = 'ramsar' AND length(p.name) >= 8
        GROUP BY p.id, p.name, p.kind, p.country, p.species_count
        ORDER BY COALESCE(p.species_count, 0) DESC, p.id;
        """
    )
    for pid, name, kind, country, sp_cnt in cur.fetchall():
        if len(selected_order) >= max_parks and pid not in park_map:
            break
        add_park(pid, name, kind, country, sp_cnt, "ramsar", "Ramsar Wetland")

    cur.close()
    conn.close()

    alias_to_ids: dict[str, list[int]] = collections.defaultdict(list)
    alias_to_tags: dict[str, set[str]] = collections.defaultdict(set)
    selected_parks = [park_map[pid] for pid in selected_order]
    for p in selected_parks:
        for al in p["aliases"]:
            key = al.lower().strip()
            if p["id"] not in alias_to_ids[key]:
                alias_to_ids[key].append(p["id"])
            alias_to_tags[key].update(p["tags"])

    tier_counts = collections.Counter(p["tier"] for p in selected_parks)
    countries = {p["country"] for p in selected_parks if p["country"]}
    log(
        f"Selected {len(selected_parks)} parks ({len(alias_to_ids)} unique search aliases) "
        f"across {len(countries)} countries | tiers={dict(tier_counts)}"
    )
    return selected_parks, dict(alias_to_ids), dict(alias_to_tags)


# ---------------------------------------------------------------------------
# Part A: bioRxiv Open Preprints (round-robin chunked across 2026..2022)
# ---------------------------------------------------------------------------
def biorxiv_item_to_record(item: dict[str, Any], cat_slug: str, cat_label: str) -> dict[str, Any] | None:
    title = clean_text(item.get("title"))
    if not title:
        return None
    doi = norm_doi(item.get("doi"))
    version = str(item.get("version") or "1").strip()
    if doi:
        url = f"https://doi.org/{doi}"
        oa_url = f"https://www.biorxiv.org/content/{doi}v{version}.full.pdf"
        source_id = f"{doi}v{version}"
    else:
        return None
    year = safe_year(item.get("date"))
    abstract = clean_text(item.get("abstract"), max_len=1200)
    authors = format_authors_biorxiv(item.get("authors"))
    return {
        "doi": doi,
        "source": "biorxiv",
        "source_id": source_id,
        "title": title,
        "authors": authors,
        "year": year,
        "journal": "bioRxiv",
        "cited_by": 0,
        "is_oa": True,
        "oa_url": oa_url,
        "url": url,
        "abstract": abstract,
        "topics": [cat_label],
        "direct_taxon_ids": [],
        "direct_park_ids": [],
        "_version_num": int(version) if version.isdigit() else 1,
        "_cat_slug": cat_slug,
    }


def harvest_biorxiv(
    per_shard_cap: int = 2500,
    max_workers: int = 6,
    deadline: float | None = None,
    chunk_pages: int = 6,
) -> tuple[dict[str, dict[str, Any]], dict[str, int]]:
    """
    Round-robin chunked bioRxiv harvester across (year, category) shards.
    Deduplicates versions per DOI, keeping highest version number and unioning topics.
    """
    t0 = time.monotonic()
    shards: collections.deque[dict[str, Any]] = collections.deque()
    for yr in BIORXIV_YEARS:
        for slug, label in BIORXIV_CATEGORIES:
            shards.append(
                {
                    "year": yr,
                    "slug": slug,
                    "label": label,
                    "start": f"{yr}-01-01",
                    "end": f"{yr}-12-31",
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

    def process_chunk(shard: dict[str, Any]) -> dict[str, Any]:
        pages_done = 0
        while pages_done < chunk_pages and not shard["done"]:
            if _STOP_EVENT.is_set() or (deadline is not None and time.monotonic() >= deadline):
                break
            if shard["fetched"] >= per_shard_cap:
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
                    prev = records_by_doi.get(doi)
                    if prev is None:
                        records_by_doi[doi] = rec
                    else:
                        # Keep highest version; union topics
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
            if shard["fetched"] >= per_shard_cap:
                shard["done"] = True
                break
            time.sleep(0.15)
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
            if now - last_log >= 25.0:
                log(
                    f"[bioRxiv] shards_done={completed_shards}/{total_shards} "
                    f"queued={len(shards)} in_flight={len(in_flight)} "
                    f"pages={stats['pages']} raw={stats['raw_items']} "
                    f"unique_dois={len(records_by_doi)} errs={stats['api_errors']} "
                    f"elapsed={now-t0:.0f}s"
                )
                last_log = now

    elapsed = time.monotonic() - t0
    log(
        f"[bioRxiv] DONE in {elapsed:.1f}s | shards_done={completed_shards}/{total_shards} "
        f"pages={stats['pages']} raw={stats['raw_items']} "
        f"unique_dois={len(records_by_doi)} errs={stats['api_errors']}"
    )
    stats["elapsed_s"] = int(round(elapsed))
    stats["shards_done"] = completed_shards
    stats["shards_total"] = total_shards
    return records_by_doi, dict(stats)


# ---------------------------------------------------------------------------
# Part B: Europe PMC Direct Reserve & Park Field Studies
# ---------------------------------------------------------------------------
def build_park_batches(
    selected_parks: list[dict[str, Any]],
    alias_to_ids: dict[str, list[int]],
    alias_to_tags: dict[str, set[str]],
) -> list[list[tuple[str, list[int], set[str]]]]:
    """
    Build query batches of unique search aliases:
      - Tiger reserves in smaller batches (5 aliases each) so none are drowned out
      - Other parks sorted by tier priority & species_count in batches of 9 aliases
    """
    tr_aliases: list[str] = []
    other_aliases: list[str] = []
    seen: set[str] = set()

    tier_rank = {
        "tiger_reserve": 0,
        "unesco_wh": 1,
        "national_park": 2,
        "unesco_mab": 3,
        "ramsar": 4,
    }
    ordered = sorted(
        selected_parks,
        key=lambda p: (tier_rank.get(p["tier"], 9), -p["species_count"], p["id"]),
    )
    for p in ordered:
        for al in p["aliases"]:
            key = al.lower().strip()
            if key in seen:
                continue
            seen.add(key)
            if p["tier"] == "tiger_reserve":
                tr_aliases.append(al)
            else:
                other_aliases.append(al)

    batches: list[list[tuple[str, list[int], set[str]]]] = []
    for i in range(0, len(tr_aliases), 5):
        chunk = tr_aliases[i : i + 5]
        batches.append([(a, alias_to_ids[a.lower()], alias_to_tags[a.lower()]) for a in chunk])
    for i in range(0, len(other_aliases), 9):
        chunk = other_aliases[i : i + 9]
        batches.append([(a, alias_to_ids[a.lower()], alias_to_tags[a.lower()]) for a in chunk])
    return batches


def extract_epmc_oa_url(item: dict[str, Any]) -> tuple[bool, str | None]:
    is_oa = str(item.get("isOpenAccess") or "").upper() == "Y"
    ft_list = (item.get("fullTextUrlList") or {}).get("fullTextUrl") or []
    best_pdf = None
    best_html = None
    for entry in ft_list:
        u = (entry.get("url") or "").strip()
        if not u.startswith(("http://", "https://")):
            continue
        code = str(entry.get("availabilityCode") or "").upper()
        style = str(entry.get("documentStyle") or "").lower()
        if code in ("OA", "F"):
            is_oa = True
            if style == "pdf" and best_pdf is None:
                best_pdf = u
            elif style == "html" and best_html is None:
                best_html = u
    if not (best_pdf or best_html):
        pmcid = item.get("pmcid")
        if pmcid and is_oa:
            best_html = f"https://europepmc.org/articles/{pmcid}"
    return is_oa, (best_pdf or best_html)


def extract_epmc_journal(item: dict[str, Any]) -> str | None:
    ji = item.get("journalInfo") or {}
    j = ji.get("journal") or {}
    for cand in (
        j.get("title"),
        item.get("journalTitle"),
        (item.get("bookOrReportDetails") or {}).get("publisher"),
    ):
        cleaned = clean_text(cand)
        if cleaned:
            return cleaned
    return None


def extract_epmc_topics(item: dict[str, Any], park_tags: set[str]) -> list[str]:
    topics: list[str] = []
    mesh_list = (item.get("meshHeadingList") or {}).get("meshHeading") or []
    for mh in mesh_list:
        desc = clean_text(mh.get("descriptorName"))
        if desc and desc not in topics:
            topics.append(desc)
        if len(topics) >= 5:
            break
    for t in sorted(park_tags):
        if t not in topics:
            topics.append(t)
    if not topics:
        topics.append("Protected Area Ecology")
    return topics[:8]


def epmc_item_to_record(
    item: dict[str, Any],
    batch_matchers: list[tuple[re.Pattern[str], list[int], set[str]]],
) -> dict[str, Any] | None:
    title = clean_text(item.get("title"))
    if not title:
        return None
    abstract = clean_text(item.get("abstractText"), max_len=1200)
    haystack = f"{title} {abstract or ''}".lower()

    matched_ids: set[int] = set()
    matched_tags: set[str] = set()
    for pat, pids, tags in batch_matchers:
        if pat.search(haystack):
            matched_ids.update(pids)
            matched_tags.update(tags)

    doi = norm_doi(item.get("doi"))
    src = str(item.get("source") or "").strip()
    rid = str(item.get("id") or "").strip()
    source_id = f"{src}:{rid}" if (src and rid) else (rid or doi)
    is_oa, oa_url = extract_epmc_oa_url(item)
    if doi:
        url = f"https://doi.org/{doi}"
    elif oa_url:
        url = oa_url
    elif src and rid:
        url = f"https://europepmc.org/article/{src}/{rid}"
    else:
        return None

    cited_by = 0
    try:
        cited_by = max(0, int(item.get("citedByCount") or 0))
    except (ValueError, TypeError):
        cited_by = 0

    return {
        "doi": doi,
        "source": "europepmc",
        "source_id": source_id,
        "title": title,
        "authors": format_authors_epmc(item.get("authorString")),
        "year": safe_year(item.get("pubYear") or item.get("firstPublicationDate")),
        "journal": extract_epmc_journal(item),
        "cited_by": cited_by,
        "is_oa": bool(is_oa),
        "oa_url": oa_url,
        "url": url,
        "abstract": abstract,
        "topics": extract_epmc_topics(item, matched_tags),
        "direct_taxon_ids": [],
        "direct_park_ids": sorted(matched_ids),
    }


def harvest_europepmc_parks(
    batches: list[list[tuple[str, list[int], set[str]]]],
    max_workers: int = 4,
    deadline: float | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, int]]:
    t0 = time.monotonic()
    lock = threading.Lock()
    records_by_key: dict[str, dict[str, Any]] = {}
    stats = collections.Counter()

    def run_batch(batch: list[tuple[str, list[int], set[str]]]) -> int:
        if _STOP_EVENT.is_set() or (deadline is not None and time.monotonic() >= deadline):
            return 0
        query = " OR ".join(f'TITLE_ABS:"{alias}"' for alias, _, _ in batch)
        batch_matchers = [
            (
                re.compile(r"(?<!\w)" + re.escape(alias.lower()) + r"(?!\w)"),
                pids,
                tags,
            )
            for alias, pids, tags in batch
        ]
        data = http_get_json(
            EUROPEPMC_URL,
            params={
                "query": query,
                "pageSize": 100,
                "resultType": "core",
                "sort": "CITED desc",
                "format": "json",
            },
            timeout=25.0,
            max_retries=4,
            deadline=deadline,
        )
        if not data:
            with lock:
                stats["api_errors"] += 1
            return 0

        results = (data.get("resultList") or {}).get("result") or []
        hit_count = int(data.get("hitCount") or 0)
        parsed = []
        for item in results:
            rec = epmc_item_to_record(item, batch_matchers)
            if rec:
                parsed.append(rec)

        with lock:
            stats["batches_done"] += 1
            stats["hit_count_sum"] += hit_count
            stats["raw_items"] += len(results)
            for rec in parsed:
                key = f"doi:{rec['doi']}" if rec["doi"] else f"id:{rec['source_id']}"
                prev = records_by_key.get(key)
                if prev is None:
                    records_by_key[key] = rec
                else:
                    merged_ids = sorted(set(prev["direct_park_ids"]) | set(rec["direct_park_ids"]))
                    merged_topics = list(dict.fromkeys(prev["topics"] + rec["topics"]))[:8]
                    prev["direct_park_ids"] = merged_ids
                    prev["topics"] = merged_topics
                    if not prev.get("abstract") and rec.get("abstract"):
                        prev["abstract"] = rec["abstract"]
                    if rec["cited_by"] > prev["cited_by"]:
                        prev["cited_by"] = rec["cited_by"]
                    if not prev.get("oa_url") and rec.get("oa_url"):
                        prev["oa_url"] = rec["oa_url"]
                        prev["is_oa"] = True

        time.sleep(0.2)
        return len(parsed)

    total_batches = len(batches)
    log(f"[EuropePMC] Starting {total_batches} park batches with {max_workers} threads")
    last_log = time.monotonic()

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = [ex.submit(run_batch, b) for b in batches]
        for fut in concurrent.futures.as_completed(futs):
            try:
                fut.result()
            except Exception as exc:
                log(f"[EuropePMC] batch exception: {exc}")
                with lock:
                    stats["api_errors"] += 1
            now = time.monotonic()
            if now - last_log >= 25.0:
                with lock:
                    log(
                        f"[EuropePMC] batches={stats['batches_done']}/{total_batches} "
                        f"raw={stats['raw_items']} unique={len(records_by_key)} "
                        f"errs={stats['api_errors']} elapsed={now-t0:.0f}s"
                    )
                last_log = now

    elapsed = time.monotonic() - t0
    log(
        f"[EuropePMC] DONE in {elapsed:.1f}s | batches={stats['batches_done']}/{total_batches} "
        f"raw={stats['raw_items']} unique={len(records_by_key)} errs={stats['api_errors']}"
    )
    stats["elapsed_s"] = int(round(elapsed))
    stats["batches_total"] = total_batches
    return records_by_key, dict(stats)


# ---------------------------------------------------------------------------
# Merge, Cross-Tag bioRxiv Preprints with Park IDs, Write Atomically
# ---------------------------------------------------------------------------
def build_fast_park_matcher(
    alias_to_ids: dict[str, list[int]],
) -> tuple[re.Pattern[str] | None, dict[str, list[int]]]:
    # Only match distinctive aliases >= 12 chars on bioRxiv preprints to stay fast & precise
    eligible = {k: v for k, v in alias_to_ids.items() if len(k) >= 12}
    if not eligible:
        return None, {}
    # Longest aliases first so specific names win
    keys = sorted(eligible.keys(), key=len, reverse=True)
    pat = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(k) for k in keys) + r")(?!\w)")
    return pat, eligible


def merge_and_write(
    biorxiv_by_doi: dict[str, dict[str, Any]],
    epmc_by_key: dict[str, dict[str, Any]],
    alias_to_ids: dict[str, list[int]],
    out_path: Path,
) -> dict[str, Any]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    park_pat, park_lookup = build_fast_park_matcher(alias_to_ids)

    biorxiv_park_tagged = 0
    for rec in biorxiv_by_doi.values():
        if park_pat is not None:
            hay = f"{rec['title']} {rec.get('abstract') or ''}".lower()
            hits = park_pat.findall(hay)
            if hits:
                ids: set[int] = set()
                for h in hits:
                    ids.update(park_lookup.get(h, ()))
                if ids:
                    rec["direct_park_ids"] = sorted(ids)
                    biorxiv_park_tagged += 1

    # Merge deduplicating on DOI when present (else source_id)
    final_by_key: dict[str, dict[str, Any]] = {}
    overlap_merged = 0

    for rec in epmc_by_key.values():
        key = f"doi:{rec['doi']}" if rec["doi"] else f"id:{rec['source_id']}"
        final_by_key[key] = rec

    for doi, rec in biorxiv_by_doi.items():
        key = f"doi:{doi}"
        if key in final_by_key:
            overlap_merged += 1
            prev = final_by_key[key]
            merged_ids = sorted(set(prev["direct_park_ids"]) | set(rec["direct_park_ids"]))
            merged_topics = list(dict.fromkeys(prev["topics"] + rec["topics"]))[:8]
            prev["direct_park_ids"] = merged_ids
            prev["topics"] = merged_topics
            if not prev.get("abstract") and rec.get("abstract"):
                prev["abstract"] = rec["abstract"]
            if not prev.get("oa_url") and rec.get("oa_url"):
                prev["oa_url"] = rec["oa_url"]
                prev["is_oa"] = True
        else:
            final_by_key[key] = rec

    # Strip internal fields & write atomically via temp file
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    schema_keys = [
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
    ]

    src_counts = collections.Counter()
    biorxiv_cat_counts = collections.Counter()
    unique_dois: set[str] = set()
    oa_count = 0
    abstract_count = 0
    park_tagged_rows = 0
    distinct_park_ids: set[int] = set()
    top_journals = collections.Counter()

    with gzip.open(tmp_path, "wt", encoding="utf-8", compresslevel=6) as fh:
        for rec in final_by_key.values():
            clean_rec = {k: rec.get(k) for k in schema_keys}
            if not clean_rec["title"] or not clean_rec["url"]:
                continue
            clean_rec["cited_by"] = int(clean_rec["cited_by"] or 0)
            clean_rec["is_oa"] = bool(clean_rec["is_oa"])
            clean_rec["topics"] = clean_rec["topics"] or []
            clean_rec["direct_taxon_ids"] = clean_rec["direct_taxon_ids"] or []
            clean_rec["direct_park_ids"] = clean_rec["direct_park_ids"] or []
            fh.write(json.dumps(clean_rec, ensure_ascii=False) + "\n")

            src_counts[clean_rec["source"]] += 1
            if clean_rec["source"] == "biorxiv":
                for t in clean_rec["topics"]:
                    biorxiv_cat_counts[t] += 1
            if clean_rec["doi"]:
                unique_dois.add(clean_rec["doi"])
            if clean_rec["is_oa"]:
                oa_count += 1
            if clean_rec["abstract"]:
                abstract_count += 1
            if clean_rec["direct_park_ids"]:
                park_tagged_rows += 1
                distinct_park_ids.update(clean_rec["direct_park_ids"])
            if clean_rec["journal"]:
                top_journals[clean_rec["journal"]] += 1

    os.replace(tmp_path, out_path)
    return {
        "total_rows": sum(src_counts.values()),
        "source_counts": dict(src_counts),
        "biorxiv_cat_counts": dict(biorxiv_cat_counts),
        "biorxiv_park_tagged": biorxiv_park_tagged,
        "overlap_merged": overlap_merged,
        "unique_dois": len(unique_dois),
        "oa_count": oa_count,
        "abstract_count": abstract_count,
        "park_tagged_rows": park_tagged_rows,
        "distinct_park_ids": len(distinct_park_ids),
        "top_journals": top_journals.most_common(12),
        "file_bytes": out_path.stat().st_size,
    }


def _handle_sigterm(signum: int, frame: Any) -> None:
    log(f"Received signal {signum}, stopping gracefully and flushing...")
    _STOP_EVENT.set()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT_PATH))
    ap.add_argument("--max-parks", type=int, default=1000)
    ap.add_argument("--biorxiv-cap", type=int, default=2500)
    ap.add_argument("--biorxiv-workers", type=int, default=6)
    ap.add_argument("--epmc-workers", type=int, default=4)
    ap.add_argument("--time-budget", type=int, default=410, help="Soft wall-clock budget in seconds")
    args = ap.parse_args()

    signal.signal(signal.SIGTERM, _handle_sigterm)
    signal.signal(signal.SIGINT, _handle_sigterm)

    t_start = time.monotonic()
    deadline = t_start + args.time_budget

    log("Selecting global parks from Postgres (READ-ONLY)...")
    selected_parks, alias_to_ids, alias_to_tags = select_parks_from_db(args.max_parks)
    epmc_batches = build_park_batches(selected_parks, alias_to_ids, alias_to_tags)
    log(f"Built {len(epmc_batches)} Europe PMC query batches")

    # Run Part A (bioRxiv) and Part B (Europe PMC) concurrently for optimal wall-clock time
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as top_ex:
        fut_bio = top_ex.submit(
            harvest_biorxiv,
            args.biorxiv_cap,
            args.biorxiv_workers,
            deadline,
            6,
        )
        fut_epmc = top_ex.submit(
            harvest_europepmc_parks,
            epmc_batches,
            args.epmc_workers,
            deadline,
        )
        biorxiv_by_doi, bio_stats = fut_bio.result()
        epmc_by_key, epmc_stats = fut_epmc.result()

    log("Merging, cross-tagging park IDs, and writing gzipped JSONL atomically...")
    summary = merge_and_write(
        biorxiv_by_doi, epmc_by_key, alias_to_ids, Path(args.out)
    )
    summary["total_elapsed_s"] = round(time.monotonic() - t_start, 1)
    summary["biorxiv_stats"] = bio_stats
    summary["epmc_stats"] = epmc_stats
    summary["selected_parks"] = len(selected_parks)
    print("=== SUMMARY ===")
    print(json.dumps(summary, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
