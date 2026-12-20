#!/usr/bin/env python3
"""Wave 2 Harvester 4 — Targeted Europe PMC harvest for up to 3,000 unlinked
parks, reserves, UNESCO & Ramsar sites.

Queries Postgres READ-ONLY to select:
  1. ALL remaining unlinked `tiger_reserve` parks
  2. ALL remaining unlinked parks linked to `protected_designations`
     (`unesco_wh`, `unesco_mab`, `ramsar`)
  3. Top remaining unlinked `national_park`, `wildlife_sanctuary`, and
     `conservation_area` parks ordered by coalesce(species_count,0) DESC,
     coalesce(area_km2,0) DESC, balanced round-robin across countries.

Batches 10 parks per Europe PMC query (MAX 3 worker threads, soft deadline 660s),
tags `direct_park_ids` on normalized title/abstract match, deduplicates, and
writes atomically to:
  /home/piyushmishra/bro-knows-a-trail/db/data/wildlife_global/papers/parks_w2.jsonl.gz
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
import unicodedata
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
OUT_FILE = OUT_DIR / "parks_w2.jsonl.gz"

TARGET_PARKS = 3000
BATCH_SIZE = 10
PAGE_SIZE = 100
MAX_WORKERS = 3
REQUEST_TIMEOUT = 25
MAX_RETRIES = 5
INTER_REQ_DELAY = (0.12, 0.25)
SOFT_DEADLINE_SEC = 660  # 11 min hard soft budget
SUBMIT_CUTOFF_SEC = 625  # stop starting new batches ~35s early for clean flush
CHECKPOINT_EVERY_BATCHES = 50
MAX_ABSTRACT_CHARS = 1200
MAX_TOPICS = 12
MIN_NAME_LEN = 8
MAX_T3_NAME_LEN = 85

GENERIC_EXACT = {
    "forest reserve",
    "national park",
    "state park",
    "nature reserve",
    "wildlife sanctuary",
    "protected area",
    "conservation area",
    "regional park",
    "game reserve",
    "biosphere reserve",
    "marine park",
    "national forest",
    "reserve forest",
    "state forest",
    "national reserve",
    "provincial park",
    "country park",
    "natural park",
    "city park",
    "local nature reserve",
    "forest area",
    "forest park",
    "conservation park",
    "special area of conservation",
    "special protection area",
    "site of community importance",
    "nature forest",
    "country forest",
    "natural monument",
    "strict nature reserve",
    "nature park",
    "marine reserve",
    "ecological reserve",
    "heritage park",
    "wetland reserve",
    "bird sanctuary",
    "community forest",
    "municipal park",
    "national monument",
    "wilderness area",
    "coral reef",
    "coral reefs",
    "managed forest",
    "mangrove forest",
    "mangrove forest planting",
    "mangrove reserve",
    "grass land",
    "grassland",
    "reserva natural",
    "parque natural",
    "parque nacional",
    "parque estadual",
    "cold desert",
    "rain forest",
    "rainforest",
    "tropical forest",
    "dry forest",
    "coastal forest",
    "mountain forest",
    "secondary forest",
    "primary forest",
    "urban forest",
    "old growth forest",
    "natural forest",
    "protected forest",
    "reserved forest",
    "wetland area",
    "salt marsh",
    "sand dunes",
    "botanical garden",
    "national park area",
    "wildlife reserve",
    "nature sanctuary",
    "forest sanctuary",
    "hunting reserve",
    "fishing reserve",
    "public forest",
    "private reserve",
    "santa lucía",
    "santa lucia",
    "atlas cedar",
}

# Broad regional, urban, or ambiguous aliases unsuitable for bare TITLE_ABS queries
BAD_ALIAS_EXACT = {
    "québec city",
    "quebec city",
    "sunshine coast",
    "north karelia",
    "gran canaria",
    "channel islands",
    "black forest",
    "cold desert",
    "atlas cedar",
    "río blanco",
    "rio blanco",
    "santa lucía",
    "santa lucia",
    "dublin bay",
    "cork harbour",
    "great sandy",
    "sonoran desert",
    "sierra nevada",
    "red river delta",
    "severn estuary",
    "firth of forth",
    "mata atlântica",
    "mata atlantica",
}

GENERIC_RE = re.compile(
    r"^(?:unnamed\b|"
    r"(?:forest|national|state|nature|wildlife|protected|conservation|regional|"
    r"game|biosphere|marine|reserve|provincial|country|natural|city|local|"
    r"municipal|community|public|private|strict|wetland|bird|ecological|"
    r"heritage|wilderness|managed|mangrove|coral|grass|rain|tropical|dry|"
    r"coastal|mountain|urban|primary|secondary|old[- ]growth|hunting|fishing|"
    r"recreation|experimental|demonstration|research)\s+(?:park|reserve|sanctuary|area|forest|monument|reef|land|marsh|wetland|planting)$|"
    r"(?:reserva|parque)\s+(?:natural|nacional|estadual|regional|municipal|forestal|biológica|ecológica)$|"
    r"(?:lot|block|parcel|unit|section|compartment|plot|tr)\s*[#-]?\d+|"
    r"block\s+[a-z0-9]+[- ]\s*\d)",
    re.IGNORECASE,
)

BAD_ALIAS_SUFFIX_RE = re.compile(
    r"\b(?:city|metropolitan|municipality|county|province|prefecture|district|canton)$",
    re.IGNORECASE,
)

# Tiger reserves whose DB names use slash abbreviations ("WLS/Tiger Reserve")
EXTRA_TIGER_ALIASES: dict[str, list[str]] = {
    "achanakmar": ["Achanakmar Biosphere Reserve"],
    "pachmarhi": ["Pachmarhi Biosphere Reserve"],
}

_ALPHA_WORD_RE = re.compile(r"[a-zA-Z\u00C0-\u024F]{4,}")
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_PUNCT_SEP_RE = re.compile(r"[-–—/'’‘`\"“”«»()\[\],;:]+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
_YEAR_RE = re.compile(r"\b(1[5-9]\d{2}|20[0-3]\d)\b")
_WORD_CHAR_RE = re.compile(r"[a-z0-9]")

_print_lock = threading.Lock()
_thread_local = threading.local()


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


def load_pg_password() -> str:
    env_pw = os.environ.get("POSTGRES_PASSWORD")
    if env_pw:
        return env_pw
    with ENV_FILE.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() == "POSTGRES_PASSWORD":
                    return v.strip().strip('"').strip("'")
    raise RuntimeError(f"POSTGRES_PASSWORD not found in {ENV_FILE}")


def is_valid_park_name(name: str | None) -> bool:
    if not name:
        return False
    s = name.strip()
    if len(s) < MIN_NAME_LEN:
        return False
    if s.lower() in GENERIC_EXACT:
        return False
    if GENERIC_RE.match(s):
        return False
    if not _ALPHA_WORD_RE.search(s):
        return False
    return True


def sanitize_query_term(term: str) -> str:
    """Remove characters that break Europe PMC quoted phrases."""
    s = term.replace('"', " ").replace("\\", " ")
    s = _WS_RE.sub(" ", s).strip()
    return s


def fold_for_match(text: str) -> str:
    """Lowercase and normalize hyphens/slashes/apostrophes/spaces."""
    s = _PUNCT_SEP_RE.sub(" ", text.lower())
    return _WS_RE.sub(" ", s).strip()


def fold_ascii(text: str) -> str:
    """ASCII accent-folded lowercase string for secondary diacritic-insensitive matching."""
    nfd = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in nfd if not unicodedata.combining(ch))
    return fold_for_match(stripped)


def build_park_entry(
    park_id: int,
    name: str,
    country: str,
    kind: str,
    tier: int,
    designations: list[str],
    species_count: int,
    area_km2: float,
    extra_aliases: list[str] | None = None,
) -> dict[str, Any]:
    clean_name = name.strip()
    query_terms: list[str] = []
    match_terms: list[str] = []

    def add_term(t: str, for_query: bool = True, for_match: bool = True) -> None:
        st = sanitize_query_term(t)
        if not st or len(st) < 6:
            return
        if for_query and st.lower() not in {q.lower() for q in query_terms}:
            query_terms.append(st)
        if for_match and st.lower() not in {m.lower() for m in match_terms}:
            match_terms.append(st)

    if tier == 1 and "WLS/Tiger Reserve" in clean_name:
        base = clean_name.replace("WLS/Tiger Reserve", "").strip()
        add_term(clean_name, for_query=False, for_match=True)
        add_term(f"{base} Tiger Reserve")
        add_term(f"{base} Wildlife Sanctuary")
        for extra in EXTRA_TIGER_ALIASES.get(base.lower(), []):
            add_term(extra)
    elif tier == 1:
        add_term(clean_name)
        base = re.sub(r"\s+Tiger Reserve$", "", clean_name, flags=re.IGNORECASE).strip()
        for extra in EXTRA_TIGER_ALIASES.get(base.lower(), []):
            add_term(extra)
    else:
        add_term(clean_name)
        if clean_name.lower() not in {m.lower() for m in match_terms}:
            match_terms.append(clean_name)

    if extra_aliases:
        for alias in extra_aliases[:2]:
            add_term(alias)

    if not query_terms:
        query_terms.append(sanitize_query_term(clean_name))

    exact_lows = sorted({m.lower() for m in match_terms if m})
    folded_terms = sorted({fold_for_match(m) for m in match_terms if len(fold_for_match(m)) >= 7})
    ascii_terms = sorted({fold_ascii(m) for m in match_terms if len(fold_ascii(m)) >= 7})

    return {
        "id": park_id,
        "name": clean_name,
        "country": country,
        "kind": kind,
        "tier": tier,
        "designations": designations,
        "species_count": species_count,
        "area_km2": area_km2,
        "query_terms": query_terms,
        "exact_lows": exact_lows,
        "folded_terms": folded_terms,
        "ascii_terms": ascii_terms,
    }


def select_parks_from_db() -> list[dict[str, Any]]:
    pw = load_pg_password()
    conn = psycopg2.connect(
        host="127.0.0.1",
        port=5435,
        dbname="trails",
        user="trails",
        password=pw,
        connect_timeout=15,
    )
    conn.set_session(readonly=True, autocommit=True)
    selected: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    seen_names_low: set[str] = set()

    try:
        cur = conn.cursor()

        # Tier 1: ALL remaining unlinked tiger_reserve parks
        cur.execute(
            """
            SELECT p.id, trim(p.name), coalesce(p.country, 'Unknown'), p.kind,
                   coalesce(p.species_count, 0), coalesce(p.area_km2, 0.0),
                   coalesce(
                       (SELECT string_agg(DISTINCT pd.source, ',' ORDER BY pd.source)
                        FROM public.protected_designations pd
                        WHERE pd.park_id = p.id
                          AND pd.source IN ('unesco_wh', 'unesco_mab', 'ramsar')),
                       ''
                   )
            FROM public.parks p
            WHERE NOT EXISTS (
                SELECT 1 FROM public.park_papers pp WHERE pp.park_id = p.id
            )
              AND p.kind = 'tiger_reserve'
            ORDER BY coalesce(p.species_count, 0) DESC, coalesce(p.area_km2, 0) DESC
            """
        )
        t1_count = 0
        for pid, name, country, kind, sp_cnt, area, desig_str in cur.fetchall():
            if not is_valid_park_name(name):
                continue
            desigs = [d for d in desig_str.split(",") if d]
            selected.append(
                build_park_entry(pid, name, country, kind, 1, desigs, int(sp_cnt), float(area))
            )
            seen_ids.add(pid)
            seen_names_low.add(name.strip().lower())
            t1_count += 1

        # Tier 2: ALL remaining unlinked UNESCO WH / MAB / Ramsar parks
        # Also pull unique official designation names (len >= 10) linked 1:1 to a park_id
        cur.execute(
            """
            SELECT pd.park_id, trim(pd.name)
            FROM public.protected_designations pd
            JOIN public.parks p ON p.id = pd.park_id
            WHERE pd.source IN ('unesco_wh', 'unesco_mab', 'ramsar')
              AND NOT EXISTS (
                  SELECT 1 FROM public.park_papers pp WHERE pp.park_id = p.id
              )
              AND length(trim(pd.name)) >= 10
            """
        )
        dname_to_pids: dict[str, set[int]] = defaultdict(set)
        raw_pd_names: list[tuple[int, str]] = []
        for pid, dname in cur.fetchall():
            dlow = dname.lower()
            if (
                is_valid_park_name(dname)
                and len(dname) <= 90
                and dlow not in BAD_ALIAS_EXACT
                and not BAD_ALIAS_SUFFIX_RE.search(dname)
            ):
                dname_to_pids[dlow].add(pid)
                raw_pd_names.append((pid, dname))
        pd_aliases_by_pid: dict[int, list[str]] = defaultdict(list)
        for pid, dname in raw_pd_names:
            if len(dname_to_pids[dname.lower()]) == 1:
                if dname.lower() not in {x.lower() for x in pd_aliases_by_pid[pid]}:
                    pd_aliases_by_pid[pid].append(dname)

        cur.execute(
            """
            SELECT p.id, trim(p.name), coalesce(p.country, 'Unknown'), p.kind,
                   coalesce(p.species_count, 0), coalesce(p.area_km2, 0.0),
                   string_agg(DISTINCT pd.source, ',' ORDER BY pd.source) AS desig_str
            FROM public.parks p
            JOIN public.protected_designations pd ON pd.park_id = p.id
            WHERE pd.source IN ('unesco_wh', 'unesco_mab', 'ramsar')
              AND NOT EXISTS (
                  SELECT 1 FROM public.park_papers pp WHERE pp.park_id = p.id
              )
            GROUP BY p.id, p.name, p.country, p.kind, p.species_count, p.area_km2
            ORDER BY coalesce(p.species_count, 0) DESC, coalesce(p.area_km2, 0) DESC
            """
        )
        t2_count = 0
        t2_aliases_added = 0
        for pid, name, country, kind, sp_cnt, area, desig_str in cur.fetchall():
            if pid in seen_ids or not is_valid_park_name(name):
                continue
            desigs = [d for d in (desig_str or "").split(",") if d]
            extras = [
                a for a in pd_aliases_by_pid.get(pid, [])
                if a.lower() != name.strip().lower()
            ][:2]
            t2_aliases_added += len(extras)
            selected.append(
                build_park_entry(
                    pid, name, country, kind, 2, desigs, int(sp_cnt), float(area), extra_aliases=extras
                )
            )
            seen_ids.add(pid)
            seen_names_low.add(name.strip().lower())
            t2_count += 1

        # Tier 3: Top remaining unlinked np / ws / ca parks balanced round-robin by country
        remaining_slots = max(0, TARGET_PARKS - len(selected))
        t3_count = 0
        if remaining_slots > 0:
            cur.execute(
                """
                SELECT p.id, trim(p.name), coalesce(p.country, 'Unknown'), p.kind,
                       coalesce(p.species_count, 0), coalesce(p.area_km2, 0.0)
                FROM public.parks p
                WHERE NOT EXISTS (
                    SELECT 1 FROM public.park_papers pp WHERE pp.park_id = p.id
                )
                  AND p.kind IN ('national_park', 'wildlife_sanctuary', 'conservation_area')
                  AND length(trim(p.name)) >= %s
                ORDER BY coalesce(p.species_count, 0) DESC, coalesce(p.area_km2, 0) DESC
                """,
                (MIN_NAME_LEN,),
            )
            by_country: dict[str, list[tuple[int, str, str, str, int, float]]] = defaultdict(list)
            for pid, name, country, kind, sp_cnt, area in cur.fetchall():
                if pid in seen_ids or not is_valid_park_name(name):
                    continue
                if len(name) > MAX_T3_NAME_LEN or '"' in name:
                    continue
                by_country[country].append((pid, name, country, kind, int(sp_cnt), float(area)))

            countries = sorted(by_country.keys(), key=lambda c: -len(by_country[c]))
            cursors: dict[str, int] = defaultdict(int)
            while t3_count < remaining_slots:
                added_round = 0
                for c in countries:
                    lst = by_country[c]
                    i = cursors[c]
                    while i < len(lst) and (
                        lst[i][0] in seen_ids or lst[i][1].lower() in seen_names_low
                    ):
                        i += 1
                    cursors[c] = i
                    if i < len(lst):
                        pid, name, country, kind, sp_cnt, area = lst[i]
                        cursors[c] = i + 1
                        seen_ids.add(pid)
                        seen_names_low.add(name.lower())
                        selected.append(
                            build_park_entry(pid, name, country, kind, 3, [], sp_cnt, area)
                        )
                        t3_count += 1
                        added_round += 1
                        if t3_count >= remaining_slots:
                            break
                if added_round == 0:
                    break

        cur.close()
    finally:
        conn.close()

    countries_cnt = len({p["country"] for p in selected})
    log(
        f"Selected {len(selected)} parks across {countries_cnt} countries "
        f"(T1 tiger_reserve={t1_count}, T2 unesco/ramsar={t2_count} [+{t2_aliases_added} desig aliases], T3 balanced={t3_count})"
    )
    return selected


def clean_text(val: Any) -> str:
    if not val or not isinstance(val, str):
        return ""
    s = _TAG_RE.sub(" ", val)
    s = html.unescape(s)
    if "<" in s and ">" in s:
        s = _TAG_RE.sub(" ", s)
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


def designation_topic_label(code: str) -> str | None:
    return {
        "unesco_wh": "UNESCO World Heritage",
        "unesco_mab": "UNESCO Biosphere Reserve",
        "ramsar": "Ramsar Wetland",
    }.get(code)


def extract_topics(rec: dict[str, Any], matched_parks: list[dict[str, Any]]) -> list[str]:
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

    add("Protected Areas")
    for p in matched_parks:
        if p["kind"] == "tiger_reserve":
            add("Tiger Reserve")
        for d in p["designations"]:
            lbl = designation_topic_label(d)
            if lbl:
                add(lbl)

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


def boundary_contains(haystack: str, needle: str) -> bool:
    """Return True if needle appears in haystack with non-alphanumeric boundaries."""
    start = 0
    nlen = len(needle)
    hlen = len(haystack)
    while True:
        idx = haystack.find(needle, start)
        if idx == -1:
            return False
        left_ok = idx == 0 or not _WORD_CHAR_RE.match(haystack[idx - 1])
        end = idx + nlen
        right_ok = end == hlen or not _WORD_CHAR_RE.match(haystack[end])
        if left_ok and right_ok:
            return True
        start = idx + 1


def match_batch_parks(
    title_clean: str, abstract_clean: str | None, batch: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    raw_text = f"{title_clean} {abstract_clean or ''}".strip()
    low_text = raw_text.lower()
    folded_text = fold_for_match(raw_text)
    ascii_text = fold_ascii(raw_text)

    matched: list[dict[str, Any]] = []
    for p in batch:
        hit = False
        for t in p["exact_lows"]:
            if boundary_contains(low_text, t):
                hit = True
                break
        if not hit:
            for t in p["folded_terms"]:
                if boundary_contains(folded_text, t):
                    hit = True
                    break
        if not hit:
            for t in p["ascii_terms"]:
                if boundary_contains(ascii_text, t):
                    hit = True
                    break
        if hit:
            matched.append(p)
    return matched


def build_query(batch: list[dict[str, Any]]) -> str:
    terms: list[str] = []
    seen: set[str] = set()
    for p in batch:
        for t in p["query_terms"]:
            st = sanitize_query_term(t)
            if not st:
                continue
            low = st.lower()
            if low in seen:
                continue
            seen.add(low)
            terms.append(f'TITLE_ABS:"{st}"')
    return " OR ".join(terms)


def fetch_europepmc(
    query: str,
    cursor_mark: str | None,
    deadline_ts: float,
    stats: dict[str, Any],
    stats_lock: threading.Lock,
) -> tuple[dict[str, Any] | None, str | None]:
    params: dict[str, Any] = {
        "query": query,
        "pageSize": PAGE_SIZE,
        "resultType": "core",
        "sort": "CITED desc",
        "format": "json",
    }
    if cursor_mark:
        params["cursorMark"] = cursor_mark

    sess = get_session()
    use_post = len(query) > 1200

    for attempt in range(MAX_RETRIES):
        if time.time() >= deadline_ts:
            return None, "deadline"

        time.sleep(random.uniform(*INTER_REQ_DELAY))
        try:
            if use_post:
                resp = sess.post(API_URL, data=params, timeout=REQUEST_TIMEOUT)
            else:
                resp = sess.get(API_URL, params=params, timeout=REQUEST_TIMEOUT)
        except requests.RequestException as exc:
            with stats_lock:
                stats["req_errors"] += 1
            if attempt == MAX_RETRIES - 1:
                return None, f"exc:{type(exc).__name__}"
            sleep_s = min(30.0, 1.5 * (2**attempt) + random.uniform(0.2, 1.2))
            time.sleep(sleep_s)
            continue

        if resp.status_code == 200:
            try:
                return resp.json(), None
            except ValueError:
                with stats_lock:
                    stats["req_errors"] += 1
                if attempt == MAX_RETRIES - 1:
                    return None, "bad_json"
                time.sleep(1.5 * (2**attempt))
                continue

        if resp.status_code in (429, 500, 502, 503, 504):
            with stats_lock:
                stats[f"http_{resp.status_code}"] += 1
            if attempt == MAX_RETRIES - 1:
                return None, f"http_{resp.status_code}"
            ra = resp.headers.get("Retry-After")
            if ra and ra.isdigit():
                sleep_s = min(45.0, float(ra) + random.uniform(0.2, 1.0))
            else:
                sleep_s = min(35.0, 2.0 * (2**attempt) + random.uniform(0.3, 1.5))
            time.sleep(sleep_s)
            continue

        if resp.status_code == 414 and not use_post:
            use_post = True
            continue

        with stats_lock:
            stats[f"http_{resp.status_code}"] += 1
        return None, f"http_{resp.status_code}"

    return None, "retries_exhausted"


def normalize_record(
    rec: dict[str, Any], batch: list[dict[str, Any]]
) -> tuple[dict[str, Any] | None, list[int]]:
    title = clean_text(rec.get("title"))
    if not title:
        return None, []

    raw_abstract_clean = clean_text(rec.get("abstractText") or rec.get("abstract"))
    abstract = clean_abstract(raw_abstract_clean)
    doi = normalize_doi(rec.get("doi"))
    src = str(rec.get("source") or "").strip() or None
    rid = str(rec.get("id") or "").strip() or None
    pmcid = str(rec.get("pmcid") or "").strip().upper() or None
    if pmcid and not pmcid.startswith("PMC"):
        pmcid = "PMC" + pmcid

    source_id: str | None = None
    if src and rid:
        source_id = f"{src}:{rid}"
    elif rid:
        source_id = rid
    elif pmcid:
        source_id = pmcid

    is_oa, oa_url, url = extract_oa_and_url(rec, doi, src, rid, pmcid)
    if not url or not is_http_url(url):
        return None, []

    try:
        cited_by = max(0, int(rec.get("citedByCount") or 0))
    except (ValueError, TypeError):
        cited_by = 0

    # Match against FULL cleaned abstract before truncation!
    matched_parks = match_batch_parks(title, raw_abstract_clean or None, batch)
    direct_park_ids = sorted({p["id"] for p in matched_parks})
    topics = extract_topics(rec, matched_parks)

    out = {
        "doi": doi,
        "source": "europepmc",
        "source_id": source_id,
        "title": title,
        "authors": normalize_authors(rec),
        "year": parse_year(rec),
        "journal": extract_journal(rec),
        "cited_by": cited_by,
        "is_oa": bool(is_oa),
        "oa_url": oa_url if is_http_url(oa_url) else None,
        "url": url,
        "abstract": abstract,
        "topics": topics,
        "direct_taxon_ids": [],
        "direct_park_ids": direct_park_ids,
    }
    return out, direct_park_ids


def dedup_key(row: dict[str, Any]) -> tuple[Any, ...]:
    if row["doi"]:
        return ("doi", row["doi"])
    if row["source_id"]:
        return ("sid", row["source_id"])
    t_norm = _NON_ALNUM_RE.sub(" ", row["title"].lower()).strip()
    return ("ty", t_norm, row["year"])


def merge_into(dst: dict[str, Any], src: dict[str, Any]) -> None:
    if not dst["doi"] and src["doi"]:
        dst["doi"] = src["doi"]
        dst["url"] = src["url"]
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
    if src["is_oa"] and not dst["is_oa"]:
        dst["is_oa"] = True
    if src["oa_url"] and not dst["oa_url"]:
        dst["oa_url"] = src["oa_url"]
    elif (
        src["oa_url"]
        and dst["oa_url"]
        and "europepmc.org/article/PMC/" in src["oa_url"]
        and "europepmc.org/article/PMC/" not in dst["oa_url"]
    ):
        dst["oa_url"] = src["oa_url"]
    if src["abstract"] and (
        not dst["abstract"] or len(src["abstract"]) > len(dst["abstract"])
    ):
        dst["abstract"] = src["abstract"]

    # Merge topics preserving order
    seen_t = {t.lower() for t in dst["topics"]}
    for t in src["topics"]:
        if len(dst["topics"]) >= MAX_TOPICS:
            break
        if t.lower() not in seen_t:
            seen_t.add(t.lower())
            dst["topics"].append(t)

    # Merge direct_park_ids
    if src["direct_park_ids"]:
        merged_pids = set(dst["direct_park_ids"]) | set(src["direct_park_ids"])
        dst["direct_park_ids"] = sorted(merged_pids)


def validate_row(row: dict[str, Any]) -> None:
    assert set(row.keys()) == {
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
    }, f"Bad keys: {row.keys()}"
    assert row["source"] == "europepmc"
    assert isinstance(row["title"], str) and row["title"]
    assert isinstance(row["url"], str) and (
        row["url"].startswith("http://") or row["url"].startswith("https://")
    )
    assert isinstance(row["cited_by"], int) and row["cited_by"] >= 0
    assert isinstance(row["is_oa"], bool)
    if row["doi"] is not None:
        assert row["doi"] == row["doi"].strip().lower() and row["doi"].startswith("10.")
    if row["oa_url"] is not None:
        assert row["oa_url"].startswith("http://") or row["oa_url"].startswith("https://")
    if row["abstract"] is not None:
        assert len(row["abstract"]) <= MAX_ABSTRACT_CHARS
    if row["year"] is not None:
        assert isinstance(row["year"], int)
    assert isinstance(row["topics"], list)
    assert isinstance(row["direct_taxon_ids"], list)
    assert isinstance(row["direct_park_ids"], list)
    assert all(isinstance(x, int) for x in row["direct_park_ids"])


def write_atomic(records: dict[tuple[Any, ...], dict[str, Any]], out_path: Path) -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".jsonl.gz.tmp")
    count = 0
    with gzip.open(tmp_path, "wt", encoding="utf-8", compresslevel=6) as gz:
        for row in records.values():
            validate_row(row)
            gz.write(json.dumps(row, ensure_ascii=False) + "\n")
            count += 1
    os.replace(tmp_path, out_path)
    return count


def process_batch(
    batch_idx: int,
    batch: list[dict[str, Any]],
    deadline_ts: float,
    stats: dict[str, Any],
    stats_lock: threading.Lock,
    cursor_mark: str | None = None,
) -> tuple[int, list[dict[str, Any]], int, str | None, str | None]:
    if time.time() >= deadline_ts:
        return batch_idx, [], 0, None, "deadline"

    query = build_query(batch)
    data, err = fetch_europepmc(query, cursor_mark, deadline_ts, stats, stats_lock)

    # If a 10-park query returns HTTP 400 (unlikely syntax quirk), split into two 5-park halves
    if err == "http_400" and len(batch) > 1 and not cursor_mark:
        mid = len(batch) // 2
        rows_all: list[dict[str, Any]] = []
        hits_all = 0
        sub_err: str | None = None
        for sub in (batch[:mid], batch[mid:]):
            sq = build_query(sub)
            sdata, serr = fetch_europepmc(sq, None, deadline_ts, stats, stats_lock)
            if serr or not sdata:
                sub_err = serr or "no_data"
                continue
            hits_all += int(sdata.get("hitCount") or 0)
            for rec in (sdata.get("resultList") or {}).get("result") or []:
                row, _ = normalize_record(rec, sub)
                if row:
                    rows_all.append(row)
        return batch_idx, rows_all, hits_all, None, sub_err

    if err or not data:
        return batch_idx, [], 0, None, err or "no_data"

    hit_count = int(data.get("hitCount") or 0)
    results = (data.get("resultList") or {}).get("result") or []
    next_cursor = data.get("nextCursorMark")
    rows: list[dict[str, Any]] = []
    for rec in results:
        if not isinstance(rec, dict):
            continue
        row, _ = normalize_record(rec, batch)
        if row:
            rows.append(row)
    if len(results) < PAGE_SIZE or hit_count <= PAGE_SIZE or next_cursor == cursor_mark:
        next_cursor = None
    return batch_idx, rows, hit_count, next_cursor, None


def main() -> int:
    t0 = time.time()
    deadline_ts = t0 + SOFT_DEADLINE_SEC
    submit_cutoff_ts = t0 + SUBMIT_CUTOFF_SEC

    parks = select_parks_from_db()
    if not parks:
        log("ERROR: No eligible parks selected.")
        return 1

    batches: list[list[dict[str, Any]]] = [
        parks[i : i + BATCH_SIZE] for i in range(0, len(parks), BATCH_SIZE)
    ]
    total_batches = len(batches)
    log(f"Prepared {total_batches} batches of up to {BATCH_SIZE} parks (MAX_WORKERS={MAX_WORKERS})")

    records: dict[tuple[Any, ...], dict[str, Any]] = {}
    stats: dict[str, Any] = defaultdict(int)
    stats_lock = threading.Lock()

    batches_completed = 0
    batches_failed = 0
    raw_rows_seen = 0
    saturated_batches: list[tuple[int, str]] = []
    errors_counter: Counter[str] = Counter()

    def ingest_rows(rows: list[dict[str, Any]]) -> int:
        nonlocal raw_rows_seen
        added = 0
        for row in rows:
            raw_rows_seen += 1
            key = dedup_key(row)
            existing = records.get(key)
            if existing is None:
                records[key] = row
                added += 1
            else:
                merge_into(existing, row)
        return added

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        in_flight: dict[concurrent.futures.Future[Any], int] = {}
        next_idx = 0

        # Submit up to MAX_WORKERS at a time so we respect submit_cutoff cleanly
        while next_idx < total_batches or in_flight:
            while (
                next_idx < total_batches
                and len(in_flight) < MAX_WORKERS
                and time.time() < submit_cutoff_ts
            ):
                fut = ex.submit(
                    process_batch, next_idx, batches[next_idx], deadline_ts, stats, stats_lock, None
                )
                in_flight[fut] = next_idx
                next_idx += 1

            if not in_flight:
                break

            done, _ = concurrent.futures.wait(
                in_flight.keys(), return_when=concurrent.futures.FIRST_COMPLETED
            )
            for fut in done:
                bidx = in_flight.pop(fut)
                try:
                    _, rows, hit_count, next_cursor, err = fut.result()
                except Exception as exc:  # pragma: no cover
                    batches_failed += 1
                    errors_counter[f"worker_exc:{type(exc).__name__}"] += 1
                    continue

                if err:
                    batches_failed += 1
                    errors_counter[err] += 1
                else:
                    batches_completed += 1
                    ingest_rows(rows)
                    if next_cursor and hit_count > PAGE_SIZE:
                        saturated_batches.append((bidx, next_cursor))

                done_total = batches_completed + batches_failed
                if done_total % 25 == 0 or done_total == total_batches:
                    matched_pids = set()
                    for r in records.values():
                        matched_pids.update(r["direct_park_ids"])
                    elapsed = time.time() - t0
                    log(
                        f"[{done_total}/{total_batches}] elapsed={elapsed:.1f}s "
                        f"raw={raw_rows_seen} unique={len(records)} "
                        f"matched_parks={len(matched_pids)} failed={batches_failed} "
                        f"saturated={len(saturated_batches)}"
                    )

                if done_total % CHECKPOINT_EVERY_BATCHES == 0 and records:
                    snapshot = dict(records)
                    cp_path = OUT_FILE.with_suffix(".partial.jsonl.gz")
                    write_atomic(snapshot, cp_path)
                    log(f"  checkpoint saved: {len(snapshot)} unique rows -> {cp_path}")

    # Optional page 2 for saturated batches if time remains
    extra_pages_done = 0
    if saturated_batches and time.time() < submit_cutoff_ts - 15:
        log(
            f"Fetching page 2 for {len(saturated_batches)} saturated batches "
            f"(time left: {submit_cutoff_ts - time.time():.1f}s)..."
        )
        with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
            in_flight2: dict[concurrent.futures.Future[Any], int] = {}
            s_idx = 0
            while s_idx < len(saturated_batches) or in_flight2:
                while (
                    s_idx < len(saturated_batches)
                    and len(in_flight2) < MAX_WORKERS
                    and time.time() < submit_cutoff_ts
                ):
                    bidx, cm = saturated_batches[s_idx]
                    s_idx += 1
                    fut = ex.submit(
                        process_batch, bidx, batches[bidx], deadline_ts, stats, stats_lock, cm
                    )
                    in_flight2[fut] = bidx
                if not in_flight2:
                    break
                done, _ = concurrent.futures.wait(
                    in_flight2.keys(), return_when=concurrent.futures.FIRST_COMPLETED
                )
                for fut in done:
                    in_flight2.pop(fut)
                    try:
                        _, rows, _, _, err = fut.result()
                    except Exception:
                        continue
                    if not err:
                        extra_pages_done += 1
                        ingest_rows(rows)

    # Final atomic write and full verification
    final_count = write_atomic(records, OUT_FILE)
    cp_path = OUT_FILE.with_suffix(".partial.jsonl.gz")
    if cp_path.exists():
        cp_path.unlink()

    unique_dois = {r["doi"] for r in records.values() if r["doi"]}
    oa_count = sum(1 for r in records.values() if r["is_oa"])
    abs_count = sum(1 for r in records.values() if r["abstract"])
    matched_park_ids = set()
    tier_matched = Counter()
    park_tier_map = {p["id"]: p["tier"] for p in parks}
    park_country_map = {p["id"]: p["country"] for p in parks}
    journal_counts = Counter()
    country_matched = Counter()
    unmatched_papers = 0

    for r in records.values():
        if r["journal"]:
            journal_counts[r["journal"]] += 1
        if not r["direct_park_ids"]:
            unmatched_papers += 1
        for pid in r["direct_park_ids"]:
            if pid not in matched_park_ids:
                matched_park_ids.add(pid)
                tier_matched[park_tier_map.get(pid, 0)] += 1
                country_matched[park_country_map.get(pid, "Unknown")] += 1

    # Re-read gzipped file to verify integrity
    verified_lines = 0
    with gzip.open(OUT_FILE, "rt", encoding="utf-8") as gz:
        for line in gz:
            obj = json.loads(line)
            validate_row(obj)
            verified_lines += 1

    elapsed = time.time() - t0
    file_mb = OUT_FILE.stat().st_size / (1024 * 1024)

    summary = {
        "out_file": str(OUT_FILE),
        "file_mb": round(file_mb, 2),
        "parks_selected": len(parks),
        "batches_total": total_batches,
        "batches_completed": batches_completed,
        "batches_failed": batches_failed,
        "extra_pages_done": extra_pages_done,
        "raw_rows_seen": raw_rows_seen,
        "unique_rows": final_count,
        "verified_lines": verified_lines,
        "unique_dois": len(unique_dois),
        "oa_count": oa_count,
        "abstract_count": abs_count,
        "distinct_direct_park_ids": len(matched_park_ids),
        "tier_matched_parks": dict(sorted(tier_matched.items())),
        "countries_with_matched_parks": len(country_matched),
        "top_countries_matched": country_matched.most_common(12),
        "papers_without_direct_park_match": unmatched_papers,
        "top_journals": journal_counts.most_common(10),
        "http_stats": dict(stats),
        "errors": dict(errors_counter),
        "elapsed_sec": round(elapsed, 1),
    }

    log("=== FINAL SUMMARY ===")
    log(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
