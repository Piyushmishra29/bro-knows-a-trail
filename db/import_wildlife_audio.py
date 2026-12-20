#!/usr/bin/env python3
"""
Track 3: Import CC-licensed wildlife audio recordings into public.species_audio.

Sources:
  1. Xeno-canto DwC-A bulk archives via GBIF / Naturalis (biodiversitydata.nl):
       - Birds       (b1047888-ae52-4179-9dd5-5448ea342a24)
       - Orthoptera  (ecce3417-d4fd-4fab-9009-09ad3f3f62b3)
       - Chiroptera  (6bd8ad26-218d-4657-8549-c30d69356664)
       - Anura       (bcf8d1fc-6bf0-4f57-9076-7d9ae2828ec2)
  2. iNaturalist Research-Grade CC Sound Observations (/v1/observations):
       - Mammalia (40151), Amphibia (20978), Reptilia (26036),
         Insecta (47158), Actinopterygii (47178)
       - Plus missing bird species from Aves (3) if Xeno-canto had none.
  3. Xeno-canto Land Mammals (80f94317-a61f-477f-af06-037632ad6e3b):
       - Because biodiversitydata.nl exports a mismatched Multimedia.txt for this
         dataset and Occurrence.txt hardcodes 'CC BY-NC', we fetch each selected
         recording's actual xeno-canto.org/<id> page to verify exact license,
         quality rating, and duration before including it.

Every recording is strictly verified against public.wl_free(...) regex both in
Python and inside SQL before insertion. Up to 3 highest-quality recordings per
taxon_id are kept.
"""

from __future__ import annotations

import csv
import heapq
import io
import json
import os
import re
import sys
import time
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import psycopg2
import requests

REPO_ROOT = Path("/home/piyushmishra/bro-knows-a-trail")
ENV_PATH = REPO_ROOT / "db" / ".env"
CACHE_DIR = REPO_ROOT / "db" / "data" / "wildlife_global" / "audio"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

USER_AGENT = "BKAS-Wildlife-Audio/1.0 (+https://broknowsatrail.local)"
MAX_PER_TAXON = 3

WL_FREE_RE = re.compile(
    r"CC[ -]?BY|CC0|some rights reserved|no rights reserved|public domain|no known copyright",
    re.IGNORECASE,
)

AUDIO_EXT_RE = re.compile(r"\.(mp3|wav|ogg|oga|opus|m4a|mp4|aac|flac)(?:\?.*)?$", re.IGNORECASE)
XC_DOWNLOAD_RE = re.compile(r"^https?://(?:www\.)?xeno-canto\.org/\d+/download/?$", re.IGNORECASE)
DURATION_RE = re.compile(r"(\d+(?:\.\d+)?)\s*s\b", re.IGNORECASE)
MMSS_RE = re.compile(r"\b(\d+):(\d{2})(?::(\d{2}))?\b")
CC_URL_RE = re.compile(r"creativecommons\.org/(licenses|publicdomain)/([^\"'\s<>?#]+)", re.IGNORECASE)

XC_ARCHIVES = [
    ("birds", "https://api.biodiversitydata.nl/v2/specimen/dwca/getDataSet/wildlife-sounds-birds", "Aves"),
    ("orthoptera", "https://api.biodiversitydata.nl/v2/specimen/dwca/getDataSet/wildlife-sounds-grasshoppers", "Insecta"),
    ("chiroptera", "https://api.biodiversitydata.nl/v2/specimen/dwca/getDataSet/wildlife-sounds-bats", "Mammalia"),
    ("anura", "https://api.biodiversitydata.nl/v2/specimen/dwca/getDataSet/wildlife-sounds-frogs", "Amphibia"),
]

XC_LANDMAMMALS_URL = "https://api.biodiversitydata.nl/v2/specimen/dwca/getDataSet/wildlife-sounds-landmammals"

RATING_TO_QUALITY = {
    "5": "A",
    "4": "B",
    "3": "C",
    "2": "D",
    "1": "E",
    "A": "A",
    "B": "B",
    "C": "C",
    "D": "D",
    "E": "E",
}

QUALITY_SCORE = {
    "A": 50,
    "B": 40,
    "C": 30,
    "D": 20,
    "E": 10,
}

INAT_LICENSE_MAP = {
    "cc0": "CC0",
    "cc-by": "CC BY",
    "cc-by-sa": "CC BY-SA",
    "cc-by-nc": "CC BY-NC",
    "cc-by-nc-sa": "CC BY-NC-SA",
    "cc-by-nd": "CC BY-ND",
    "cc-by-nc-nd": "CC BY-NC-ND",
    "pd": "Public Domain",
}

INAT_GROUPS = [
    ("Reptilia", 26036, 15),
    ("Actinopterygii", 47178, 10),
    ("Mammalia", 40151, 90),
    ("Amphibia", 20978, 110),
    ("Insecta", 47158, 110),
]

INAT_SOUND_LICENSES = "cc0,cc-by,cc-by-sa,cc-by-nc,cc-by-nc-sa"


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def read_pg_password() -> str:
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("POSTGRES_PASSWORD="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError(f"POSTGRES_PASSWORD not found in {ENV_PATH}")


def db_connect():
    return psycopg2.connect(
        host="127.0.0.1",
        port=5435,
        dbname="trails",
        user="trails",
        password=read_pg_password(),
    )


def wait_for_pg_dump(conn) -> None:
    with conn.cursor() as cur:
        while True:
            cur.execute(
                """
                SELECT pid, state, left(query, 80)
                FROM pg_stat_activity
                WHERE pid <> pg_backend_pid()
                  AND state = 'active'
                  AND (query ILIKE '%pg_dump%' OR query ILIKE '%COPY %TO STDOUT%')
                """
            )
            rows = cur.fetchall()
            if not rows:
                return
            log(f"Waiting for active dump/COPY: {rows}")
            time.sleep(5)


def normalize_url(url: str | None) -> str:
    if not url:
        return ""
    u = url.strip()
    if u.startswith("//"):
        u = "https:" + u
    return u


def is_playable_audio_url(url: str, fmt: str = "") -> bool:
    if not url or not (url.startswith("https://") or url.startswith("http://")):
        return False
    if AUDIO_EXT_RE.search(url) or XC_DOWNLOAD_RE.match(url):
        return True
    if fmt and fmt.lower().startswith("audio/"):
        return True
    return False


def is_free_license(lic: str | None) -> bool:
    return bool(lic and WL_FREE_RE.search(lic))


def clean_text(val: str | None, max_len: int = 300) -> str | None:
    if not val:
        return None
    s = re.sub(r"[\t\r\n]+", " ", str(val)).strip()
    if not s:
        return None
    return s[:max_len]


def normalize_sci(name: str | None) -> str:
    if not name:
        return ""
    s = re.sub(r"\s+", " ", name.strip()).lower()
    return s


def parse_duration_s(desc: str | None) -> float | None:
    if not desc:
        return None
    m = DURATION_RE.search(desc)
    if m:
        try:
            v = float(m.group(1))
            if 0 < v < 86400:
                return round(v, 2)
        except ValueError:
            pass
    m2 = MMSS_RE.search(desc)
    if m2:
        try:
            if m2.group(3):
                v = int(m2.group(1)) * 3600 + int(m2.group(2)) * 60 + int(m2.group(3))
            else:
                v = int(m2.group(1)) * 60 + int(m2.group(2))
            if 0 < v < 86400:
                return float(v)
        except ValueError:
            pass
    return None


def license_score(lic: str) -> int:
    u = lic.upper()
    if "CC0" in u or "PUBLIC DOMAIN" in u:
        return 4
    if "ND" in u:
        return 0
    if "NC" in u:
        return 1
    if "BY-SA" in u:
        return 2
    if "BY" in u:
        return 3
    return 1


def format_score(url: str, fmt: str = "") -> int:
    u = url.lower()
    f = (fmt or "").lower()
    if re.search(r"\.(mp3|m4a|mp4|ogg|oga|opus|aac)(\?|$)", u) or any(
        x in f for x in ("mpeg", "mp3", "mp4", "ogg", "opus", "aac")
    ):
        return 2
    if re.search(r"\.(wav|flac)(\?|$)", u) or "wav" in f or "flac" in f:
        return 1
    return 0


def duration_score(dur: float | None) -> int:
    if dur is None:
        return 1
    if 4.0 <= dur <= 180.0:
        return 2
    if 1.0 <= dur <= 360.0:
        return 1
    return 0


def rec_rank(rec: dict[str, Any]) -> tuple[int, int, int, int, str]:
    src = rec["source"]
    q = rec.get("quality")
    if q in QUALITY_SCORE:
        qs = QUALITY_SCORE[q]
    elif src == "inaturalist":
        # Prefer A/B/C Xeno-canto over iNat, and iNat RG over D/E XC recordings
        qs = 25
    else:
        qs = 5
    fs = format_score(rec["audio_url"], rec.get("_fmt", ""))
    ds = duration_score(rec.get("duration_s"))
    ls = license_score(rec["license"])
    # Deterministic tie-breaker using source_id
    return (qs, fs, ds, ls, rec["source_id"])


class TopKAudioStore:
    """Keep up to MAX_PER_TAXON best distinct recordings per taxon_id."""

    def __init__(self, k: int = MAX_PER_TAXON):
        self.k = k
        self.items: dict[int, list[dict[str, Any]]] = defaultdict(list)
        self.seen_keys: set[tuple[int, str, str]] = set()
        self.seen_urls: set[tuple[int, str]] = set()

    def count(self, taxon_id: int) -> int:
        return len(self.items.get(taxon_id, ()))

    def has_full(self, taxon_id: int) -> bool:
        return len(self.items.get(taxon_id, ())) >= self.k

    def add(self, rec: dict[str, Any]) -> bool:
        tid = rec["taxon_id"]
        lic = rec.get("license") or ""
        if not is_free_license(lic):
            return False
        url = rec.get("audio_url") or ""
        if not is_playable_audio_url(url, rec.get("_fmt", "")):
            return False
        key = (tid, rec["source"], rec["source_id"])
        url_key = (tid, url)
        if key in self.seen_keys or url_key in self.seen_urls:
            return False

        rk = rec_rank(rec)
        rec["_rank"] = rk
        bucket = self.items[tid]
        if len(bucket) < self.k:
            bucket.append(rec)
            self.seen_keys.add(key)
            self.seen_urls.add(url_key)
            return True

        # Replace worst existing if strictly better
        worst_idx = min(range(len(bucket)), key=lambda i: bucket[i]["_rank"])
        if rk > bucket[worst_idx]["_rank"]:
            old = bucket[worst_idx]
            self.seen_keys.discard((tid, old["source"], old["source_id"]))
            self.seen_urls.discard((tid, old["audio_url"]))
            bucket[worst_idx] = rec
            self.seen_keys.add(key)
            self.seen_urls.add(url_key)
            return True
        return False

    def total_records(self) -> int:
        return sum(len(v) for v in self.items.values())

    def total_species(self) -> int:
        return len(self.items)

    def iter_all(self):
        for tid, bucket in self.items.items():
            for rec in sorted(bucket, key=lambda r: r["_rank"], reverse=True):
                yield rec


def load_catalog(conn):
    log("Loading public.species_catalog...")
    valid_taxa: set[int] = set()
    by_class_sci: dict[tuple[str, str], tuple[int, int]] = {}
    by_sci: dict[str, tuple[int, int, int]] = {}  # sci -> (is_animal, total_obs, taxon_id)
    taxon_class_map: dict[int, str] = {}

    animal_groups = {"Birds", "Amphibians", "Bats", "Animals", "Reptiles", "Insects", "Fish", "Arachnids", "Mollusks", "Crustaceans", "Invertebrates"}

    with conn.cursor() as cur:
        cur.execute("SELECT taxon_id, sci_name, taxon_group, taxon_class, coalesce(total_obs, 0) FROM public.species_catalog")
        for tid, sci, grp, cls, obs in cur:
            valid_taxa.add(tid)
            tcls = cls or ""
            taxon_class_map[tid] = tcls
            nsci = normalize_sci(sci)
            if not nsci:
                continue
            if tcls:
                prev = by_class_sci.get((tcls, nsci))
                if prev is None or obs > prev[0]:
                    by_class_sci[(tcls, nsci)] = (obs, tid)
            is_anim = 1 if grp in animal_groups else 0
            prev2 = by_sci.get(nsci)
            if prev2 is None or (is_anim, obs) > (prev2[0], prev2[1]):
                by_sci[nsci] = (is_anim, obs, tid)

    sci_exact = {k: v[2] for k, v in by_sci.items()}
    class_exact = {k: v[1] for k, v in by_class_sci.items()}
    log(f"Loaded {len(valid_taxa):,} taxa ({len(sci_exact):,} distinct sci_names)")
    return valid_taxa, sci_exact, class_exact, taxon_class_map


def match_taxon(
    sci_name: str,
    genus: str,
    specific: str,
    expected_class: str,
    sci_exact: dict[str, int],
    class_exact: dict[tuple[str, str], int],
) -> int | None:
    candidates = []
    nsci = normalize_sci(sci_name)
    if nsci:
        candidates.append(nsci)
    if genus and specific:
        binom = normalize_sci(f"{genus} {specific}")
        if binom and binom != nsci:
            candidates.append(binom)
    elif nsci:
        parts = nsci.split()
        if len(parts) >= 3:
            candidates.append(f"{parts[0]} {parts[1]}")

    for c in candidates:
        tid = class_exact.get((expected_class, c))
        if tid is not None:
            return tid
    for c in candidates:
        tid = sci_exact.get(c)
        if tid is not None:
            return tid
    return None


def download_file(url: str, dest: Path, timeout: int = 300) -> None:
    if dest.exists() and dest.stat().st_size > 10000:
        if dest.suffix == ".zip":
            try:
                with zipfile.ZipFile(dest) as z:
                    names = z.namelist()
                if "Occurrence.txt" in names:
                    log(f"Using cached {dest.name} ({dest.stat().st_size/1e6:.1f} MB)")
                    return
            except zipfile.BadZipFile:
                log(f"Cached {dest.name} is corrupt, re-downloading...")
    log(f"Downloading {dest.name} from {url} ...")
    t0 = time.time()
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=timeout, headers={"User-Agent": USER_AGENT}) as r:
        r.raise_for_status()
        n = 0
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(262144):
                f.write(chunk)
                n += len(chunk)
    tmp.replace(dest)
    log(f"Downloaded {dest.name}: {n/1e6:.1f} MB in {time.time()-t0:.1f}s")


def process_xc_archive(
    name: str,
    url: str,
    expected_class: str,
    sci_exact: dict[str, int],
    class_exact: dict[tuple[str, str], int],
    store: TopKAudioStore,
) -> None:
    zip_path = CACHE_DIR / f"xc_{name}.zip"
    download_file(url, zip_path)
    t0 = time.time()
    log(f"Parsing {zip_path.name} (expected_class={expected_class})...")

    occ_map: dict[str, tuple[int, str, str | None, str | None, str | None]] = {}
    matched_occ = 0
    total_occ = 0

    with zipfile.ZipFile(zip_path) as z:
        with z.open("Occurrence.txt") as f:
            reader = csv.DictReader(io.TextIOWrapper(f, "utf-8-sig"))
            for row in reader:
                total_occ += 1
                tid = match_taxon(
                    row.get("scientificName", ""),
                    row.get("genus", ""),
                    row.get("specificEpithet", ""),
                    expected_class,
                    sci_exact,
                    class_exact,
                )
                if tid is None:
                    continue
                matched_occ += 1
                oid = row["id"]
                cat = clean_text(row.get("catalogNumber"), 40) or oid.split("@")[0]
                country = clean_text(row.get("country"), 120)
                rec_by = clean_text(row.get("recordedBy"), 200)
                beh = clean_text(row.get("behavior"), 160)
                occ_map[oid] = (tid, cat, country, rec_by, beh)

        log(f"  {name}: matched {matched_occ:,}/{total_occ:,} occurrences to catalog taxa")

        mm_sound = 0
        mm_matched = 0
        mm_free = 0
        added = 0
        with z.open("Multimedia.txt") as f:
            reader = csv.DictReader(io.TextIOWrapper(f, "utf-8-sig"))
            for row in reader:
                if row.get("type") != "Sound":
                    continue
                mm_sound += 1
                cid = row.get("CoreId", "")
                occ = occ_map.get(cid)
                if occ is None:
                    continue
                mm_matched += 1
                lic = clean_text(row.get("license"), 120) or ""
                if not is_free_license(lic):
                    continue
                audio_url = normalize_url(row.get("accessURI") or row.get("Identifier"))
                fmt = row.get("format") or ""
                if not is_playable_audio_url(audio_url, fmt):
                    continue
                mm_free += 1
                tid, cat, country, occ_rec, beh = occ
                num_id = cat.replace("XC", "").strip()
                source_url = f"https://xeno-canto.org/{num_id}" if num_id.isdigit() else normalize_url(
                    row.get("associatedObservationReference")
                )
                recordist = clean_text(row.get("creator") or row.get("rightsHolder") or occ_rec, 200)
                rating_raw = (row.get("Rating") or "").strip().upper()
                quality = RATING_TO_QUALITY.get(rating_raw)
                dur = parse_duration_s(row.get("description"))
                rec = {
                    "taxon_id": tid,
                    "audio_url": audio_url,
                    "source": "xeno-canto",
                    "source_id": cat,
                    "source_url": source_url,
                    "recordist": recordist,
                    "license": lic,
                    "country": country,
                    "call_type": beh,
                    "duration_s": dur,
                    "quality": quality,
                    "_fmt": fmt,
                }
                if store.add(rec):
                    added += 1

    log(
        f"  {name} done in {time.time()-t0:.1f}s | sound={mm_sound:,} matched={mm_matched:,} "
        f"free={mm_free:,} accepted_updates={added:,} | total_store={store.total_records():,} ({store.total_species():,} species)"
    )


def inat_get(session: requests.Session, url: str, params: dict[str, Any], retries: int = 4) -> dict[str, Any]:
    for attempt in range(retries):
        try:
            r = session.get(url, params=params, timeout=30)
            if r.status_code == 429:
                wait = 10 * (attempt + 1)
                log(f"  iNat 429 rate limit, sleeping {wait}s...")
                time.sleep(wait)
                continue
            r.raise_for_status()
            return r.json()
        except Exception as e:
            if attempt == retries - 1:
                raise
            wait = 2 * (attempt + 1)
            log(f"  iNat retry {attempt+1} after error: {e}")
            time.sleep(wait)
    return {}


def extract_inat_recordist(sound: dict[str, Any], obs: dict[str, Any]) -> str | None:
    attr = sound.get("attribution") or ""
    m = re.match(r"^\(c\)\s*([^,]+)", attr.strip(), re.I)
    if m:
        name = m.group(1).strip()
        if name and name.lower() != "unknown":
            return clean_text(name, 200)
    u = obs.get("user") or {}
    return clean_text(u.get("name") or u.get("login"), 200)


def extract_country_from_place(place_guess: str | None) -> str | None:
    if not place_guess:
        return None
    parts = [p.strip() for p in place_guess.split(",") if p.strip()]
    if not parts:
        return None
    last = parts[-1]
    if last == "US":
        return "United States"
    if last == "GB":
        return "United Kingdom"
    if last == "CA":
        return "Canada"
    if last == "AU":
        return "Australia"
    return clean_text(last, 120)


def parse_inat_obs(obs: dict[str, Any], valid_taxa: set[int]) -> list[dict[str, Any]]:
    taxon = obs.get("taxon") or {}
    tid = taxon.get("id")
    if tid not in valid_taxa:
        return []
    out = []
    obs_id = obs.get("id")
    source_url = f"https://www.inaturalist.org/observations/{obs_id}" if obs_id else None
    country = extract_country_from_place(obs.get("place_guess"))
    for s in obs.get("sounds") or []:
        if s.get("hidden"):
            continue
        lc = (s.get("license_code") or "").strip().lower()
        lic = INAT_LICENSE_MAP.get(lc)
        if not lic and s.get("attribution"):
            if is_free_license(s["attribution"]):
                lic = clean_text(s["attribution"], 120)
        if not lic or not is_free_license(lic):
            continue
        file_url = normalize_url(s.get("file_url"))
        fmt = s.get("file_content_type") or ""
        if not is_playable_audio_url(file_url, fmt):
            continue
        sid = s.get("id")
        if not sid:
            continue
        out.append(
            {
                "taxon_id": tid,
                "audio_url": file_url,
                "source": "inaturalist",
                "source_id": str(sid),
                "source_url": source_url,
                "recordist": extract_inat_recordist(s, obs),
                "license": lic,
                "country": country,
                "call_type": None,
                "duration_s": None,
                "quality": None,
                "_fmt": fmt,
            }
        )
    return out


def fetch_inat_group(
    session: requests.Session,
    label: str,
    group_tid: int,
    max_requests: int,
    valid_taxa: set[int],
    store: TopKAudioStore,
    cache_fp,
) -> None:
    log(f"iNaturalist: scanning species_counts for {label} (taxon_id={group_tid})...")
    species_counts: list[tuple[int, int]] = []  # (count, taxon_id)
    page = 1
    while True:
        d = inat_get(
            session,
            "https://api.inaturalist.org/v1/observations/species_counts",
            {
                "sounds": "true",
                "quality_grade": "research",
                "sound_license": INAT_SOUND_LICENSES,
                "taxon_id": group_tid,
                "per_page": 500,
                "page": page,
            },
        )
        time.sleep(0.85)
        results = d.get("results") or []
        if not results:
            break
        for r in results:
            tid = (r.get("taxon") or {}).get("id")
            if tid in valid_taxa:
                species_counts.append((int(r.get("count") or 0), tid))
        if len(results) < 500 or page * 500 >= int(d.get("total_results") or 0):
            break
        page += 1

    species_counts.sort(reverse=True)
    log(f"  {label}: {len(species_counts):,} CC-sound species in catalog")

    # Dynamically exclude highest-count species once they have MAX_PER_TAXON recordings
    group_tids = [tid for _, tid in species_counts]
    seen_obs_ids: set[int] = set()
    added = 0
    reqs = 0
    empty_streak = 0
    id_below: int | None = None
    prev_excluded_set: tuple[int, ...] = ()

    while reqs < max_requests:
        # Exclude up to 200 most abundant already-full species (keeps URL compact)
        excluded = [tid for tid in group_tids if store.has_full(tid)][:200]
        excl_tuple = tuple(excluded)
        if excl_tuple != prev_excluded_set:
            prev_excluded_set = excl_tuple

        params: dict[str, Any] = {
            "sounds": "true",
            "quality_grade": "research",
            "sound_license": INAT_SOUND_LICENSES,
            "taxon_id": group_tid,
            "per_page": 200,
            "order": "desc",
            "order_by": "id",
        }
        if excluded:
            params["without_taxon_id"] = ",".join(str(x) for x in excluded)
        if id_below is not None:
            params["id_below"] = id_below

        d = inat_get(session, "https://api.inaturalist.org/v1/observations", params)
        reqs += 1
        time.sleep(0.95)
        results = d.get("results") or []
        if not results:
            break

        batch_added = 0
        min_id = None
        for obs in results:
            oid = obs.get("id")
            if oid is not None:
                if min_id is None or oid < min_id:
                    min_id = oid
                if oid in seen_obs_ids:
                    continue
                seen_obs_ids.add(oid)
            recs = parse_inat_obs(obs, valid_taxa)
            for rec in recs:
                cache_fp.write(json.dumps({k: v for k, v in rec.items() if k != "_rank"}) + "\n")
                if store.add(rec):
                    batch_added += 1
                    added += 1

        if reqs % 15 == 0 or batch_added == 0:
            full_cnt = sum(1 for tid in group_tids if store.has_full(tid))
            any_cnt = sum(1 for tid in group_tids if store.count(tid) > 0)
            log(
                f"  {label} req {reqs}/{max_requests}: batch_added={batch_added} tot_added={added} "
                f"excl={len(excluded)} covered={any_cnt}/{len(group_tids)} full={full_cnt}"
            )

        if batch_added == 0:
            empty_streak += 1
            if empty_streak >= 6:
                log(f"  {label}: stopping early after {empty_streak} empty batches")
                break
        else:
            empty_streak = 0

        if len(results) < 200 or min_id is None:
            break
        id_below = min_id

    full_cnt = sum(1 for tid in group_tids if store.has_full(tid))
    any_cnt = sum(1 for tid in group_tids if store.count(tid) > 0)
    log(
        f"  {label} finished ({reqs} reqs): added={added:,} | covered={any_cnt}/{len(group_tids)} "
        f"full={full_cnt} | total_store={store.total_records():,} ({store.total_species():,} species)"
    )


def fetch_inat_missing_birds(
    session: requests.Session,
    valid_taxa: set[int],
    store: TopKAudioStore,
    cache_fp,
) -> None:
    log("iNaturalist: checking Aves (taxon_id=3) species missing from Xeno-canto...")
    missing: list[int] = []
    page = 1
    while True:
        d = inat_get(
            session,
            "https://api.inaturalist.org/v1/observations/species_counts",
            {
                "sounds": "true",
                "quality_grade": "research",
                "sound_license": INAT_SOUND_LICENSES,
                "taxon_id": 3,
                "per_page": 500,
                "page": page,
            },
        )
        time.sleep(0.85)
        results = d.get("results") or []
        if not results:
            break
        for r in results:
            tid = (r.get("taxon") or {}).get("id")
            if tid in valid_taxa and store.count(tid) == 0:
                missing.append(tid)
        if len(results) < 500 or page * 500 >= int(d.get("total_results") or 0):
            break
        page += 1
        if page > 15:
            break

    log(f"  Aves missing from Xeno-canto: {len(missing):,} species")
    added = 0
    for i in range(0, len(missing), 30):
        chunk = missing[i : i + 30]
        d = inat_get(
            session,
            "https://api.inaturalist.org/v1/observations",
            {
                "sounds": "true",
                "quality_grade": "research",
                "sound_license": INAT_SOUND_LICENSES,
                "taxon_id": ",".join(str(x) for x in chunk),
                "per_page": 200,
            },
        )
        time.sleep(0.95)
        for obs in d.get("results") or []:
            for rec in parse_inat_obs(obs, valid_taxa):
                cache_fp.write(json.dumps({k: v for k, v in rec.items() if k != "_rank"}) + "\n")
                if store.add(rec):
                    added += 1
    log(f"  Aves backfill added {added:,} recordings | total_store={store.total_records():,} ({store.total_species():,} species)")


def load_inat_cache(cache_path: Path, store: TopKAudioStore) -> bool:
    if not cache_path.exists() or cache_path.stat().st_size == 0:
        return False
    n = 0
    added = 0
    with open(cache_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                n += 1
                if store.add(rec):
                    added += 1
            except json.JSONDecodeError:
                continue
    log(f"Loaded {n:,} cached iNat sound records ({added:,} accepted into top-{MAX_PER_TAXON})")
    return n > 0


def parse_cc_license_from_url(m_group1: str, m_group2: str) -> str | None:
    g1 = m_group1.lower()
    g2 = m_group2.lower().strip("/")
    if g1 == "publicdomain" and g2.startswith("zero"):
        return "CC0"
    parts = g2.split("/")
    if len(parts) >= 2:
        code = parts[0].upper()
        ver = parts[1]
        if code in ("BY", "BY-SA", "BY-NC", "BY-NC-SA", "BY-ND", "BY-NC-ND"):
            return f"CC {code} {ver}"
    elif len(parts) == 1:
        code = parts[0].upper()
        if code in ("BY", "BY-SA", "BY-NC", "BY-NC-SA", "BY-ND", "BY-NC-ND"):
            return f"CC {code}"
    return None


def enrich_xc_landmammals(
    sci_exact: dict[str, int],
    class_exact: dict[tuple[str, str], int],
    store: TopKAudioStore,
    max_pages: int = 350,
) -> None:
    zip_path = CACHE_DIR / "xc_landmammals.zip"
    download_file(XC_LANDMAMMALS_URL, zip_path)
    cache_path = CACHE_DIR / "xc_landmammals_verified.jsonl"

    # Load any previously verified rows
    verified_ids: set[str] = set()
    if cache_path.exists():
        added_cached = 0
        with open(cache_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                verified_ids.add(rec["source_id"])
                if rec.get("license") and store.add(rec):
                    added_cached += 1
        log(f"Loaded {len(verified_ids):,} verified XC landmammal records ({added_cached:,} accepted)")

    candidates: dict[int, list[dict[str, Any]]] = defaultdict(list)
    with zipfile.ZipFile(zip_path) as z:
        with z.open("Occurrence.txt") as f:
            for row in csv.DictReader(io.TextIOWrapper(f, "utf-8-sig")):
                tid = match_taxon(
                    row.get("scientificName", ""),
                    row.get("genus", ""),
                    row.get("specificEpithet", ""),
                    "Mammalia",
                    sci_exact,
                    class_exact,
                )
                if tid is None:
                    continue
                if store.count(tid) >= MAX_PER_TAXON:
                    continue
                cat = clean_text(row.get("catalogNumber"), 40) or ""
                if not cat.startswith("XC"):
                    continue
                num_id = cat[2:].strip()
                if not num_id.isdigit():
                    continue
                if cat in verified_ids:
                    continue
                if len(candidates[tid]) < 3:
                    candidates[tid].append(
                        {
                            "taxon_id": tid,
                            "cat": cat,
                            "num_id": num_id,
                            "country": clean_text(row.get("country"), 120),
                            "recordist": clean_text(row.get("recordedBy"), 200),
                            "call_type": clean_text(row.get("behavior"), 160),
                        }
                    )

    # Prioritize species with 0 recordings first, then 1, then 2
    todo = []
    for tid, lst in sorted(candidates.items(), key=lambda kv: store.count(kv[0])):
        need = MAX_PER_TAXON - store.count(tid)
        for item in lst[:need]:
            todo.append(item)
    todo = todo[:max_pages]
    log(f"XC landmammals: {len(candidates):,} mammal species still < {MAX_PER_TAXON}; verifying {len(todo)} recording pages...")
    if not todo:
        return

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    added = 0
    fetched = 0
    with open(cache_path, "a", encoding="utf-8") as cf:
        for item in todo:
            num_id = item["num_id"]
            page_url = f"https://xeno-canto.org/{num_id}"
            try:
                r = session.get(page_url, timeout=20)
                fetched += 1
                if r.status_code in (403, 429):
                    log(f"  XC returned HTTP {r.status_code}; stopping landmammal verification early.")
                    break
                if r.status_code != 200:
                    time.sleep(0.35)
                    continue
                html = r.text
                m_cc = CC_URL_RE.search(html)
                lic = parse_cc_license_from_url(m_cc.group(1), m_cc.group(2)) if m_cc else None
                if not lic or not is_free_license(lic):
                    # Mark checked with empty license so we don't refetch
                    cf.write(json.dumps({"source_id": item["cat"], "license": ""}) + "\n")
                    time.sleep(0.3)
                    continue

                # Quality badge: <div class='rating'>...<li id='...' class='selected'><span>A</span></li>
                q = None
                mq = re.search(
                    r"class=['\"]rating['\"][^>]*>.*?<li[^>]*class=['\"]selected['\"][^>]*>\s*(?:<span>)?\s*([A-E])\s*(?:</span>)?\s*</li>",
                    html,
                    re.S | re.I,
                )
                if mq:
                    q = mq.group(1).upper()

                # Duration from length cell e.g. 2.5 (s) or 0:42
                dur = None
                md = re.search(r"<td[^>]*>\s*Length\s*</td>\s*<td[^>]*>\s*([^<]+)", html, re.I)
                if md:
                    ltxt = md.group(1).strip()
                    m_num = re.search(r"(\d+(?:\.\d+)?)\s*\(?s\)?", ltxt, re.I)
                    if m_num:
                        try:
                            v = float(m_num.group(1))
                            if 0 < v < 86400:
                                dur = round(v, 2)
                        except ValueError:
                            pass
                    if dur is None:
                        dur = parse_duration_s(ltxt)

                rec = {
                    "taxon_id": item["taxon_id"],
                    "audio_url": f"https://xeno-canto.org/{num_id}/download",
                    "source": "xeno-canto",
                    "source_id": item["cat"],
                    "source_url": page_url,
                    "recordist": item["recordist"],
                    "license": lic,
                    "country": item["country"],
                    "call_type": item["call_type"],
                    "duration_s": dur,
                    "quality": q,
                    "_fmt": "",
                }
                cf.write(json.dumps(rec) + "\n")
                if store.add(rec):
                    added += 1
            except Exception as e:
                log(f"  XC {item['cat']} err: {e}")
            time.sleep(0.35)
            if fetched % 50 == 0:
                log(f"  XC landmammals verified {fetched}/{len(todo)} (added={added})")

    log(f"XC landmammals done: fetched={fetched}, added={added} | total_store={store.total_records():,} ({store.total_species():,} species)")


def tsv_escape(val: Any) -> str:
    if val is None:
        return r"\N"
    s = str(val).replace("\\", "\\\\").replace("\t", " ").replace("\r", " ").replace("\n", " ")
    return s


def load_into_db(conn, store: TopKAudioStore) -> None:
    wait_for_pg_dump(conn)
    log(f"Writing {store.total_records():,} recordings for {store.total_species():,} species into public.species_audio...")

    cols = [
        "taxon_id",
        "audio_url",
        "source",
        "source_id",
        "source_url",
        "recordist",
        "license",
        "country",
        "call_type",
        "duration_s",
        "quality",
    ]

    batch_size = 2000
    rows = list(store.iter_all())
    total_inserted = 0

    for start in range(0, len(rows), batch_size):
        chunk = rows[start : start + batch_size]
        buf = io.StringIO()
        for rec in chunk:
            buf.write("\t".join(tsv_escape(rec.get(c)) for c in cols) + "\n")
        buf.seek(0)

        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TEMP TABLE tmp_species_audio (
                    taxon_id integer,
                    audio_url text,
                    source text,
                    source_id text,
                    source_url text,
                    recordist text,
                    license text,
                    country text,
                    call_type text,
                    duration_s real,
                    quality text
                ) ON COMMIT DROP
                """
            )
            cur.copy_expert(
                f"COPY tmp_species_audio ({', '.join(cols)}) FROM STDIN",
                buf,
            )
            cur.execute(
                f"""
                INSERT INTO public.species_audio ({', '.join(cols)})
                SELECT {', '.join(cols)}
                FROM tmp_species_audio
                WHERE public.wl_free(license)
                ON CONFLICT (taxon_id, source, source_id) DO NOTHING
                """
            )
            total_inserted += cur.rowcount
        conn.commit()
        if (start + batch_size) % 10000 < batch_size or start + batch_size >= len(rows):
            log(f"  Committed {min(start + batch_size, len(rows)):,}/{len(rows):,} staged (inserted={total_inserted:,})")

    log(f"DB load complete. Newly inserted rows: {total_inserted:,}")


def run_verification(conn) -> None:
    log("Running DB verification queries...")
    with conn.cursor() as cur:
        cur.execute("SELECT count(*), count(DISTINCT taxon_id) FROM public.species_audio")
        tot, sp = cur.fetchone()
        log(f"Total recordings: {tot:,} | Distinct species: {sp:,}")

        cur.execute("SELECT count(*) FROM public.species_audio WHERE NOT public.wl_free(license)")
        bad = cur.fetchone()[0]
        log(f"Non-free license rows (MUST be 0): {bad}")

        cur.execute(
            """
            SELECT c.taxon_group, count(*), count(DISTINCT a.taxon_id)
            FROM public.species_audio a
            JOIN public.species_catalog c ON c.taxon_id = a.taxon_id
            GROUP BY c.taxon_group
            ORDER BY count(*) DESC
            """
        )
        log("By taxon_group:")
        for grp, cnt, dsp in cur.fetchall():
            log(f"  {grp:20s}: {cnt:>6,} recordings | {dsp:>6,} species")

        cur.execute(
            """
            SELECT source, count(*), count(DISTINCT taxon_id)
            FROM public.species_audio
            GROUP BY source
            ORDER BY count(*) DESC
            """
        )
        log("By source:")
        for src, cnt, dsp in cur.fetchall():
            log(f"  {src:20s}: {cnt:>6,} recordings | {dsp:>6,} species")

        cur.execute(
            """
            SELECT quality, count(*)
            FROM public.species_audio
            GROUP BY quality
            ORDER BY quality NULLS LAST
            """
        )
        log("By quality:")
        for q, cnt in cur.fetchall():
            log(f"  {str(q):10s}: {cnt:>6,}")


def main() -> None:
    skip_inat = "--skip-inat" in sys.argv
    refresh_inat = "--refresh-inat" in sys.argv
    skip_xc_lm = "--skip-xc-lm" in sys.argv

    conn = db_connect()
    try:
        valid_taxa, sci_exact, class_exact, _ = load_catalog(conn)
        store = TopKAudioStore(MAX_PER_TAXON)

        # 1. Xeno-canto DwC-A bulk archives
        for name, url, exp_cls in XC_ARCHIVES:
            process_xc_archive(name, url, exp_cls, sci_exact, class_exact, store)

        # 2. iNaturalist CC sound observations
        inat_cache = CACHE_DIR / "inat_sounds_cache.jsonl"
        if not skip_inat:
            if not refresh_inat and load_inat_cache(inat_cache, store):
                pass
            else:
                session = requests.Session()
                session.headers["User-Agent"] = USER_AGENT
                mode = "w" if refresh_inat or not inat_cache.exists() else "a"
                with open(inat_cache, mode, encoding="utf-8") as cf:
                    for label, gtid, max_req in INAT_GROUPS:
                        fetch_inat_group(session, label, gtid, max_req, valid_taxa, store, cf)
                    fetch_inat_missing_birds(session, valid_taxa, store, cf)

        # 3. Xeno-canto Land Mammals (with verified per-recording license)
        if not skip_xc_lm:
            enrich_xc_landmammals(sci_exact, class_exact, store, max_pages=350)

        # 4. Bulk load into Postgres
        load_into_db(conn, store)

        # 5. Verify
        run_verification(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
