#!/usr/bin/env python3
"""
Track 2: Conservation (CITES), Danger/Venomous & Global Invasive Species (GRIIS/GISD)
Target table: public.species_conservation ONLY

Sources:
  1. CITES Checklist (official live API: https://www.speciesplus.net/checklist/taxon_concepts)
  2. FishBase species.csv (already on disk in db/data/wildlife_global/traits/fishbase_species.csv)
  3. SeaLifeBase species.tsv.gz (ropensci/rfishbase release slb-21.08)
  4. ReptTraits v1.2 xlsx (Figshare article 24572683, file 45408133)
  5. Global Invasive Species Database (GISD DwC-A, GBIF dataset b351a324-77c4-41c9-a909-f30f77268bc4)
  6. GRIIS national & island checklists (all checklists from GBIF publishing org
     cdef28b1-db4e-4c58-aa71-3c5238c2d0b5)
"""

import csv
import gzip
import io
import json
import os
import re
import sys
import time
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

import openpyxl
import pandas as pd
import psycopg2
import requests

REPO_ROOT = "/home/piyushmishra/bro-knows-a-trail"
CACHE_DIR = os.path.join(REPO_ROOT, "db", "data", "wildlife_global", "conservation")
GRIIS_ZIP_DIR = os.path.join(CACHE_DIR, "griis_zips")
FISHBASE_CSV = os.path.join(REPO_ROOT, "db", "data", "wildlife_global", "traits", "fishbase_species.csv")
ENV_PATH = os.path.join(REPO_ROOT, "db", ".env")

CITES_CACHE = os.path.join(CACHE_DIR, "cites_checklist.json.gz")
SLB_CACHE = os.path.join(CACHE_DIR, "sealifebase_species.tsv.gz")
REPTTRAITS_CACHE = os.path.join(CACHE_DIR, "repttraits_v1_2.xlsx")
GISD_CACHE = os.path.join(CACHE_DIR, "gisd_dwca.zip")
GRIIS_META_CACHE = os.path.join(CACHE_DIR, "griis_datasets.json")

SLB_URL = "https://github.com/ropensci/rfishbase/releases/download/slb-21.08/species.tsv.gz"
REPTTRAITS_URL = "https://ndownloader.figshare.com/files/45408133"
GISD_URL = "https://hosted-datasets.gbif.org/datasets/gisd_2011-11-20.zip"
GRIIS_ORG_KEY = "cdef28b1-db4e-4c58-aa71-3c5238c2d0b5"
CITES_API = "https://www.speciesplus.net/checklist/taxon_concepts"

UA = {"User-Agent": "bkas-wildlife-conservation/1.0 (https://broknowsatrail.com)"}

DANGER_PRIORITY = {
    "Venomous": 5,
    "Poisonous": 4,
    "Electric": 3,
    "Traumatogenic": 2,
    "Hazardous": 1,
}

# Match binomial (e.g. "Panthera tigris") or trinomial with optional subsp./var./f.
RE_HYBRID_X = re.compile(r"\s*[×]\s*")
RE_BINOMIAL = re.compile(r"^([A-Za-z][A-Za-z\-]+)\s+([a-z][a-z\-]+)(?:\s+(?:(?:subsp|ssp|var|f|forma)\.\s+)?([a-z][a-z\-]+))?")
RE_DDMMYYYY = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def load_db_password() -> str:
    with open(ENV_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() == "POSTGRES_PASSWORD":
                    return v.strip().strip('"').strip("'")
    raise RuntimeError("POSTGRES_PASSWORD not found in db/.env")


def get_conn():
    return psycopg2.connect(
        host="127.0.0.1",
        port=5435,
        dbname="trails",
        user="trails",
        password=load_db_password(),
    )


def wait_for_pg_dump(conn) -> None:
    while True:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT pid, left(query, 100)
                FROM pg_stat_activity
                WHERE pid <> pg_backend_pid()
                  AND state = 'active'
                  AND (query ILIKE '%pg_dump%' OR query ILIKE '%COPY%TO%STDOUT%')
                """
            )
            rows = cur.fetchall()
        if not rows:
            return
        log(f"Waiting for active pg_dump/COPY TO STDOUT: {rows}")
        time.sleep(5)


def norm_clean(name: str) -> str:
    if not name:
        return ""
    s = name.strip().replace("\xa0", " ")
    s = re.sub(r"\s+", " ", s)
    return s.lower()


def extract_sci_candidates(raw: str) -> list[str]:
    """Return ordered candidate normalized names (exact, trinomial, binomial) skipping authors & genus-only."""
    if not raw:
        return []
    s = raw.strip().replace("\xa0", " ")
    s = re.sub(r"\s+", " ", s)
    if not s or " " not in s:
        return []
    # Strip trailing parenthetical if at end after epithets
    s_no_hyb = RE_HYBRID_X.sub(" ", s)
    low = s.lower()
    # Skip uncertain genus-only names like "Acacia sp.", "Acacia spp.", "Acacia cf. ..."
    toks = low.split()
    if len(toks) >= 2 and toks[1] in ("sp.", "sp", "spp.", "spp", "x", "cf.", "aff.", "hybrid"):
        return []
    cands = []
    # 1. Exact lower name (for CITES subspecies/varieties or clean binomials)
    cands.append(low)
    # 2. Clean binomial/trinomial via regex
    m = RE_BINOMIAL.match(s_no_hyb)
    if m:
        g, sp, sub = m.group(1).lower(), m.group(2).lower(), m.group(3)
        if sp in ("sp", "spp", "indet", "unidentified", "hybrid", "cf", "aff"):
            return []
        if sub and sub.lower() not in ("l", "linnaeus", "de", "ex", "in", "non", "sensu", "et", "var", "subsp", "ssp", "f", "auct", "hort"):
            # Only keep trinomial candidate if lowercase epithet (not author initial)
            tri = f"{g} {sp} {sub.lower()}"
            if tri not in cands:
                cands.append(tri)
        bi = f"{g} {sp}"
        if bi not in cands:
            cands.append(bi)
    return cands


def match_taxon_ids(raw: str, name_index: dict[str, list[int]], allow_binomial_fallback: bool = True) -> list[int]:
    cands = extract_sci_candidates(raw)
    if not cands:
        return []
    # First check exact full name
    if cands[0] in name_index:
        return name_index[cands[0]]
    if not allow_binomial_fallback:
        return []
    for c in cands[1:]:
        if c in name_index:
            return name_index[c]
    return []


def download_file(url: str, dest: str, timeout: int = 120) -> None:
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return
    tmp = dest + ".part"
    log(f"Downloading {url} -> {os.path.basename(dest)}")
    with requests.get(url, stream=True, timeout=timeout, headers=UA) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(65536):
                if chunk:
                    f.write(chunk)
    os.replace(tmp, dest)
    log(f"Saved {os.path.basename(dest)} ({os.path.getsize(dest):,} bytes)")


def fetch_cites_page(page: int, per_page: int = 1000, retries: int = 5) -> dict:
    params = {
        "per_page": per_page,
        "page": page,
        "output_layout": "alphabetical",
        "show_synonyms": 0,
    }
    last_err = None
    for attempt in range(retries):
        try:
            r = requests.get(CITES_API, params=params, timeout=60, headers=UA)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list) and data:
                    return data[0]
            elif r.status_code in (429, 500, 502, 503, 504):
                time.sleep(2 ** attempt)
                continue
            last_err = RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        except Exception as e:
            last_err = e
            time.sleep(2 ** attempt)
    raise RuntimeError(f"CITES page {page} failed after {retries} attempts: {last_err}")


def fetch_or_load_cites() -> list[dict]:
    if os.path.exists(CITES_CACHE) and os.path.getsize(CITES_CACHE) > 100_000:
        log(f"Loading cached CITES checklist from {CITES_CACHE}")
        with gzip.open(CITES_CACHE, "rt", encoding="utf-8") as f:
            return json.load(f)

    log("Fetching CITES Checklist from official speciesplus.net/checklist API...")
    per_page = 1000
    first = fetch_cites_page(1, per_page=per_page)
    total_cnt = int(first.get("total_cnt", 0))
    total_pages = (total_cnt + per_page - 1) // per_page
    log(f"CITES total_cnt={total_cnt:,}, pages={total_pages} (per_page={per_page})")

    items = []

    def extract_slim(page_obj: dict) -> list[dict]:
        out = []
        for bucket in ("animalia", "plantae"):
            for it in page_obj.get(bucket, []) or []:
                dates = []
                for add in it.get("current_additions", []) or []:
                    eff = add.get("effective_at_formatted")
                    if eff:
                        dates.append(eff)
                out.append(
                    {
                        "id": it.get("id"),
                        "full_name": it.get("full_name"),
                        "rank_name": it.get("rank_name"),
                        "cites_accepted": it.get("cites_accepted"),
                        "current_listing": it.get("current_listing"),
                        "effective_dates": dates,
                        "kingdom_name": it.get("kingdom_name"),
                    }
                )
        return out

    items.extend(extract_slim(first))
    if total_pages > 1:
        pages_left = list(range(2, total_pages + 1))
        done = 1
        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = {ex.submit(fetch_cites_page, p, per_page): p for p in pages_left}
            for fut in as_completed(futs):
                p = futs[fut]
                res = fut.result()
                items.extend(extract_slim(res))
                done += 1
                if done % 5 == 0 or done == total_pages:
                    log(f"  CITES fetched {done}/{total_pages} pages ({len(items):,} taxa)")

    # Deduplicate by CITES id
    dedup = {}
    for it in items:
        dedup[it["id"]] = it
    items = list(dedup.values())

    tmp = CITES_CACHE + ".part"
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(items, f)
    os.replace(tmp, CITES_CACHE)
    log(f"Cached {len(items):,} CITES taxa -> {CITES_CACHE}")
    return items


def to_iso_date(ddmmyyyy: str) -> str | None:
    if not ddmmyyyy:
        return None
    m = RE_DDMMYYYY.match(ddmmyyyy.strip())
    if not m:
        return ddmmyyyy.strip()[:10]
    d, mo, y = m.group(1), m.group(2), m.group(3)
    return f"{y}-{mo}-{d}"


def norm_appendix(val: str | None) -> str | None:
    if not val:
        return None
    s = val.strip().upper()
    if s in ("", "NC", "NONE", "NULL"):
        return None
    # Keep canonical order I, II, III joined by '/'
    parts = [p.strip() for p in s.split("/") if p.strip() in ("I", "II", "III")]
    if not parts:
        return None
    order = {"I": 1, "II": 2, "III": 3}
    uniq = sorted(set(parts), key=lambda x: order[x])
    return "/".join(uniq)


def merge_appendix(existing: str | None, new_val: str | None) -> str | None:
    if not existing:
        return new_val
    if not new_val:
        return existing
    order = {"I": 1, "II": 2, "III": 3}
    parts = set(existing.split("/")) | set(new_val.split("/"))
    return "/".join(sorted(parts, key=lambda x: order[x]))


def fetch_or_load_griis_list() -> list[dict]:
    if os.path.exists(GRIIS_META_CACHE) and os.path.getsize(GRIIS_META_CACHE) > 1000:
        log(f"Loading cached GRIIS dataset list from {GRIIS_META_CACHE}")
        with open(GRIIS_META_CACHE, "r", encoding="utf-8") as f:
            return json.load(f)

    log(f"Fetching GRIIS dataset list from GBIF org {GRIIS_ORG_KEY}...")
    r0 = requests.get(
        f"https://api.gbif.org/v1/organization/{GRIIS_ORG_KEY}/publishedDataset",
        params={"limit": 1, "offset": 0},
        timeout=30,
        headers=UA,
    )
    r0.raise_for_status()
    total = int(r0.json().get("count", 0))
    log(f"GRIIS org reports {total} published datasets")

    datasets = []
    for offset in range(0, total, 100):
        rr = requests.get(
            f"https://api.gbif.org/v1/organization/{GRIIS_ORG_KEY}/publishedDataset",
            params={"limit": 100, "offset": offset},
            timeout=30,
            headers=UA,
        )
        rr.raise_for_status()
        res = rr.json().get("results", [])
        for ds in res:
            if ds.get("type") != "CHECKLIST":
                continue
            dwca_url = None
            for ep in ds.get("endpoints", []) or []:
                if ep.get("type") == "DWC_ARCHIVE" and ep.get("url"):
                    dwca_url = ep["url"]
                    break
            if dwca_url:
                datasets.append(
                    {
                        "key": ds["key"],
                        "title": ds.get("title", ""),
                        "url": dwca_url,
                    }
                )
    with open(GRIIS_META_CACHE, "w", encoding="utf-8") as f:
        json.dump(datasets, f, indent=2)
    log(f"Cached {len(datasets)} GRIIS checklist endpoints -> {GRIIS_META_CACHE}")
    return datasets


def download_griis_zip(ds: dict) -> tuple[str, str | None]:
    os.makedirs(GRIIS_ZIP_DIR, exist_ok=True)
    key = ds["key"]
    dest = os.path.join(GRIIS_ZIP_DIR, f"{key}.zip")
    if os.path.exists(dest) and os.path.getsize(dest) > 500:
        return key, dest
    tmp = dest + ".part"
    for attempt in range(3):
        try:
            r = requests.get(ds["url"], timeout=45, headers=UA)
            if r.status_code == 200 and len(r.content) > 200 and r.content[:2] == b"PK":
                with open(tmp, "wb") as f:
                    f.write(r.content)
                os.replace(tmp, dest)
                return key, dest
            time.sleep(1.5 ** attempt)
        except Exception:
            time.sleep(1.5 ** attempt)
    return key, None


def read_dwca_tsv(zf: zipfile.ZipFile, target_name: str) -> tuple[list[str], list[list[str]]]:
    match = None
    for n in zf.namelist():
        if os.path.basename(n).lower() == target_name.lower():
            match = n
            break
    if not match:
        return [], []
    raw = zf.read(match).decode("utf-8", errors="replace")
    # Remove any NUL bytes that could break csv.reader
    raw = raw.replace("\x00", "")
    reader = csv.reader(io.StringIO(raw), delimiter="\t")
    rows = list(reader)
    if not rows:
        return [], []
    return rows[0], rows[1:]


def get_record(records: dict[int, dict], tid: int) -> dict:
    rec = records.get(tid)
    if rec is None:
        rec = {
            "cites_appendix": None,
            "cites_listing_date": None,
            "danger_flag": None,
            "danger_notes": [],
            "is_invasive": False,
            "invasive_countries_set": set(),
            "sources": set(),
        }
        records[tid] = rec
    return rec


def apply_danger(rec: dict, flag: str, note: str, source: str) -> None:
    rec["sources"].add(source)
    if note and note not in rec["danger_notes"]:
        rec["danger_notes"].append(note)
    cur = rec["danger_flag"]
    if cur is None or DANGER_PRIORITY.get(flag, 0) > DANGER_PRIORITY.get(cur, 0):
        rec["danger_flag"] = flag


def parse_fishbase_like(path: str, sep: str, source_name: str, name_index: dict, records: dict) -> dict:
    stats = Counter()
    usecols = ["Genus", "Species", "Dangerous", "Electrogenic"]
    df = pd.read_csv(path, sep=sep, usecols=usecols, dtype=str, low_memory=False)
    for row in df.itertuples(index=False):
        genus = (row.Genus or "").strip() if isinstance(row.Genus, str) else ""
        species = (row.Species or "").strip() if isinstance(row.Species, str) else ""
        if not genus or not species:
            continue
        sci = f"{genus} {species}"
        dang = (row.Dangerous or "").strip().lower() if isinstance(row.Dangerous, str) else ""
        elec = (row.Electrogenic or "").strip().lower() if isinstance(row.Electrogenic, str) else ""

        flag = None
        note = None
        if dang == "venomous":
            flag = "Venomous"
            note = f"Venomous ({source_name})"
        elif dang == "poisonous to eat":
            flag = "Poisonous"
            note = f"Poisonous to eat ({source_name})"
        elif dang == "reports of ciguatera poisoning":
            flag = "Poisonous"
            note = f"Reports of ciguatera poisoning ({source_name})"
        elif dang == "traumatogenic":
            flag = "Traumatogenic"
            note = f"Traumatogenic ({source_name})"
        elif dang == "potential pest":
            flag = "Hazardous"
            note = f"Potential pest ({source_name})"
        elif dang == "other":
            flag = "Hazardous"
            note = f"Other hazard ({source_name})"
        elif dang in ("", "harmless"):
            pass
        else:
            # Skip numeric garbage values like '293', '82'
            stats["skipped_unknown"] += 1

        is_strong_electric = elec == "strongly discharging"
        if not flag and not is_strong_electric:
            continue

        tids = match_taxon_ids(sci, name_index, allow_binomial_fallback=True)
        if not tids:
            stats["unmatched"] += 1
            continue

        for tid in tids:
            rec = get_record(records, tid)
            if flag:
                apply_danger(rec, flag, note, source_name)
            if is_strong_electric:
                apply_danger(rec, "Electric", f"Strongly electric discharge ({source_name})", source_name)
        stats["matched_species"] += 1
        if flag:
            stats[f"flag_{flag}"] += 1
        if is_strong_electric:
            stats["strongly_electric"] += 1
    return dict(stats)


def parse_repttraits(path: str, name_index: dict, records: dict) -> dict:
    stats = Counter()
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb["Data"]
    rows = ws.iter_rows(values_only=True)
    hdr = next(rows)
    si = hdr.index("Species")
    vi = hdr.index("Venomous (yes or no)")
    fi = hdr.index("Fangs")
    for row in rows:
        if not row or not row[si]:
            continue
        venom = str(row[vi]).strip().lower() if row[vi] is not None else ""
        if venom != "yes":
            continue
        sci = str(row[si]).strip()
        fangs = str(row[fi]).strip().lower() if row[fi] is not None else ""
        if fangs in ("front-fanged", "rear-fanged"):
            note = f"Venomous reptile, {fangs} (ReptTraits)"
        else:
            note = "Venomous reptile (ReptTraits)"
        tids = match_taxon_ids(sci, name_index, allow_binomial_fallback=True)
        if not tids:
            stats["unmatched"] += 1
            continue
        for tid in tids:
            rec = get_record(records, tid)
            apply_danger(rec, "Venomous", note, "ReptTraits")
        stats["matched_species"] += 1
    wb.close()
    return dict(stats)


def parse_gisd(path: str, name_index: dict, records: dict) -> dict:
    stats = Counter()
    with zipfile.ZipFile(path) as zf:
        taxon_member = None
        for n in zf.namelist():
            if os.path.basename(n).lower() == "taxon.txt":
                taxon_member = n
                break
        if not taxon_member:
            raise RuntimeError("taxon.txt not found in GISD archive")
        raw = zf.read(taxon_member).decode("utf-8", errors="replace").replace("\x00", "")
        for line in raw.splitlines():
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            sci = parts[1].strip()
            tids = match_taxon_ids(sci, name_index, allow_binomial_fallback=True)
            if not tids:
                stats["unmatched"] += 1
                continue
            for tid in tids:
                rec = get_record(records, tid)
                rec["is_invasive"] = True
                rec["sources"].add("GISD")
            stats["matched_rows"] += 1
    return dict(stats)


def parse_griis_zip(zip_path: str, ds_title: str) -> tuple[list[tuple[str, str, set[str]]], dict]:
    """Return list of (scientificName, acceptedNameUsage, country_codes_set) for invasive entries."""
    out = []
    meta = {"invasive_ids": 0, "total_ids": 0, "has_profile": False, "countries": set()}
    fallback_country = ""
    if " - " in ds_title:
        fallback_country = ds_title.split(" - ", 1)[1].strip()

    try:
        with zipfile.ZipFile(zip_path) as zf:
            t_hdr, t_rows = read_dwca_tsv(zf, "taxon.txt")
            if not t_hdr:
                return [], meta
            t_idx = {h.strip().lower(): i for i, h in enumerate(t_hdr)}
            id_col = t_idx.get("id", t_idx.get("taxonid", 0))
            sci_col = t_idx.get("scientificname")
            acc_col = t_idx.get("acceptednameusage")
            rank_col = t_idx.get("taxonrank")
            if sci_col is None:
                return [], meta

            # speciesprofile.txt -> which IDs are marked Invasive
            sp_hdr, sp_rows = read_dwca_tsv(zf, "speciesprofile.txt")
            invasive_ids = set()
            has_profile = False
            if sp_hdr:
                sp_idx = {h.strip().lower(): i for i, h in enumerate(sp_hdr)}
                sp_id_col = sp_idx.get("id", 0)
                inv_col = sp_idx.get("isinvasive")
                if inv_col is not None:
                    has_profile = True
                    for r in sp_rows:
                        if len(r) <= max(sp_id_col, inv_col):
                            continue
                        val = r[inv_col].strip().lower()
                        if val in ("invasive", "true", "yes", "1"):
                            invasive_ids.add(r[sp_id_col].strip())
            meta["has_profile"] = has_profile
            meta["invasive_ids"] = len(invasive_ids)

            # distribution.txt -> country codes per ID (and invasive flag from degreeOfEstablishment)
            d_hdr, d_rows = read_dwca_tsv(zf, "distribution.txt")
            id_countries: dict[str, set[str]] = defaultdict(set)
            has_deg_inv = False
            if d_hdr:
                d_idx = {h.strip().lower(): i for i, h in enumerate(d_hdr)}
                d_id_col = d_idx.get("id", 0)
                cc_col = d_idx.get("countrycode")
                loc_col = d_idx.get("locality")
                est_col = d_idx.get("establishmentmeans")
                deg_col = d_idx.get("degreeofestablishment")
                if deg_col is not None:
                    has_deg_inv = True
                for r in d_rows:
                    if len(r) <= d_id_col:
                        continue
                    rid = r[d_id_col].strip()
                    if deg_col is not None and len(r) > deg_col:
                        deg = r[deg_col].strip().lower()
                        if "invasive" in deg:
                            invasive_ids.add(rid)
                    if est_col is not None and len(r) > est_col:
                        est = r[est_col].strip().lower()
                        if est and est not in ("alien", "introduced", "invasive", "naturalised", "naturalized", "uncertain", "null"):
                            if est == "native" and rid not in invasive_ids:
                                continue
                    cc = ""
                    if cc_col is not None and len(r) > cc_col:
                        cc = r[cc_col].strip().upper()
                    if not cc and loc_col is not None and len(r) > loc_col:
                        cc = r[loc_col].strip().upper()[:20]
                    if cc and cc not in ("NULL", "NA"):
                        id_countries[rid].add(cc)
                        meta["countries"].add(cc)

            meta["total_ids"] = len(t_rows)
            meta["invasive_ids"] = len(invasive_ids)
            meta["has_profile"] = has_profile or has_deg_inv
            # Only keep explicitly Invasive rows when speciesprofile.isInvasive or distribution.degreeOfEstablishment exists
            if not (has_profile or has_deg_inv):
                return [], meta
            for r in t_rows:
                if len(r) <= max(id_col, sci_col):
                    continue
                rid = r[id_col].strip()
                if rid not in invasive_ids:
                    continue
                if rank_col is not None and len(r) > rank_col:
                    rnk = r[rank_col].strip().upper()
                    if rnk in ("KINGDOM", "PHYLUM", "CLASS", "ORDER", "FAMILY", "GENUS"):
                        continue
                sci = r[sci_col].strip()
                acc = r[acc_col].strip() if acc_col is not None and len(r) > acc_col else ""
                ccs = id_countries.get(rid)
                if not ccs and fallback_country:
                    ccs = {f"TITLE:{fallback_country}"}
                out.append((sci, acc, set(ccs) if ccs else set()))
    except Exception as e:
        meta["error"] = str(e)
        return [], meta
    return out, meta


def main() -> None:
    t_start = time.time()
    os.makedirs(CACHE_DIR, exist_ok=True)
    os.makedirs(GRIIS_ZIP_DIR, exist_ok=True)

    # 1. Download/load caches
    download_file(SLB_URL, SLB_CACHE)
    download_file(REPTTRAITS_URL, REPTTRAITS_CACHE)
    download_file(GISD_URL, GISD_CACHE)

    cites_items = fetch_or_load_cites()
    griis_datasets = fetch_or_load_griis_list()

    log(f"Downloading {len(griis_datasets)} GRIIS DwC-A archives (16 threads, cached)...")
    griis_files = []
    failed_griis = 0
    with ThreadPoolExecutor(max_workers=16) as ex:
        futs = {ex.submit(download_griis_zip, ds): ds for ds in griis_datasets}
        done = 0
        for fut in as_completed(futs):
            ds = futs[fut]
            _, path = fut.result()
            done += 1
            if path:
                griis_files.append((ds, path))
            else:
                failed_griis += 1
            if done % 50 == 0 or done == len(griis_datasets):
                log(f"  GRIIS downloaded {done}/{len(griis_datasets)} (ok={len(griis_files)}, failed={failed_griis})")

    # 2. Load species_catalog index from Postgres
    log("Loading lower(sci_name) -> taxon_id index from public.species_catalog...")
    conn = get_conn()
    name_index: dict[str, list[int]] = defaultdict(list)
    with conn.cursor() as cur:
        cur.execute("SELECT taxon_id, lower(sci_name) FROM public.species_catalog")
        for tid, lsci in cur:
            if lsci:
                name_index[lsci].append(tid)
    log(f"Loaded {len(name_index):,} distinct normalized scientific names")

    records: dict[int, dict] = {}

    # 3. Parse CITES
    log("Parsing CITES Checklist...")
    cites_matched = 0
    cites_skipped_rank = 0
    cites_skipped_nc = 0
    cites_unmatched = 0
    for it in cites_items:
        if not it.get("cites_accepted"):
            continue
        rnk = (it.get("rank_name") or "").upper()
        if rnk not in ("SPECIES", "SUBSPECIES", "VARIETY"):
            cites_skipped_rank += 1
            continue
        app = norm_appendix(it.get("current_listing"))
        if not app:
            cites_skipped_nc += 1
            continue
        fname = it.get("full_name") or ""
        # Strict match for subspecies/variety so we never overwrite a parent species
        allow_fb = (rnk == "SPECIES")
        tids = match_taxon_ids(fname, name_index, allow_binomial_fallback=allow_fb)
        if not tids:
            cites_unmatched += 1
            continue
        iso_dates = sorted(filter(None, (to_iso_date(d) for d in (it.get("effective_dates") or []))))
        l_date = iso_dates[0] if iso_dates else None
        for tid in tids:
            rec = get_record(records, tid)
            rec["cites_appendix"] = merge_appendix(rec["cites_appendix"], app)
            if l_date:
                if not rec["cites_listing_date"] or l_date < rec["cites_listing_date"]:
                    rec["cites_listing_date"] = l_date
            rec["sources"].add("CITES")
        cites_matched += 1
    log(f"CITES: matched={cites_matched:,}, unmatched={cites_unmatched:,}, skipped_rank={cites_skipped_rank:,}, skipped_nc={cites_skipped_nc:,}")

    # 4. Parse FishBase
    log("Parsing FishBase species.csv Dangerous + Electrogenic...")
    fb_stats = parse_fishbase_like(FISHBASE_CSV, ",", "FishBase", name_index, records)
    log(f"FishBase: {fb_stats}")

    # 5. Parse SeaLifeBase
    log("Parsing SeaLifeBase species.tsv.gz Dangerous + Electrogenic...")
    slb_stats = parse_fishbase_like(SLB_CACHE, "\t", "SeaLifeBase", name_index, records)
    log(f"SeaLifeBase: {slb_stats}")

    # 6. Parse ReptTraits
    log("Parsing ReptTraits v1.2 Venomous + Fangs...")
    rt_stats = parse_repttraits(REPTTRAITS_CACHE, name_index, records)
    log(f"ReptTraits: {rt_stats}")

    # 7. Parse GISD
    log("Parsing GISD DwC-A...")
    gisd_stats = parse_gisd(GISD_CACHE, name_index, records)
    log(f"GISD: {gisd_stats}")

    # 8. Parse GRIIS checklists
    log(f"Parsing {len(griis_files)} GRIIS DwC-A checklists...")
    griis_matched_links = 0
    griis_checklists_with_inv = 0
    griis_no_profile = 0
    griis_errors = 0
    all_countries = set()
    for ds, zpath in griis_files:
        entries, meta = parse_griis_zip(zpath, ds.get("title", ""))
        if "error" in meta:
            griis_errors += 1
            continue
        if not meta["has_profile"]:
            griis_no_profile += 1
            continue
        if entries:
            griis_checklists_with_inv += 1
        all_countries.update(meta["countries"])
        for sci, acc, ccs in entries:
            tids = match_taxon_ids(sci, name_index, allow_binomial_fallback=True)
            if not tids and acc:
                tids = match_taxon_ids(acc, name_index, allow_binomial_fallback=True)
            if not tids:
                continue
            for tid in tids:
                rec = get_record(records, tid)
                rec["is_invasive"] = True
                rec["invasive_countries_set"].update(ccs)
                rec["sources"].add("GRIIS")
            griis_matched_links += 1
    log(
        f"GRIIS: checklists_with_invasive={griis_checklists_with_inv}/{len(griis_files)}, "
        f"no_profile={griis_no_profile}, errors={griis_errors}, "
        f"distinct_country_codes={len(all_countries)}, matched_links={griis_matched_links:,}"
    )

    # 9. Prepare rows for bulk COPY into temp table
    rows_to_write = []
    for tid, rec in records.items():
        if not rec["cites_appendix"] and not rec["danger_flag"] and not rec["is_invasive"]:
            continue
        note = "; ".join(rec["danger_notes"])[:240] if rec["danger_notes"] else None
        inv_cnt = len(rec["invasive_countries_set"])
        srcs = ",".join(sorted(rec["sources"])) if rec["sources"] else None
        rows_to_write.append(
            (
                tid,
                rec["cites_appendix"],
                rec["cites_listing_date"],
                rec["danger_flag"],
                note,
                bool(rec["is_invasive"]),
                inv_cnt,
                srcs,
            )
        )
    log(f"Prepared {len(rows_to_write):,} rows for public.species_conservation")

    # 10. Bulk COPY into temp table + batched INSERT ... ON CONFLICT
    wait_for_pg_dump(conn)
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TEMP TABLE tmp_species_conservation (
                taxon_id           integer NOT NULL,
                cites_appendix     text,
                cites_listing_date text,
                danger_flag        text,
                danger_note        text,
                is_invasive        boolean NOT NULL,
                invasive_countries integer NOT NULL,
                sources            text
            )
            """
        )
        def pg_esc(val: str | None) -> str:
            if val is None:
                return r"\N"
            return (
                val.replace("\\", "\\\\")
                .replace("\t", " ")
                .replace("\n", " ")
                .replace("\r", " ")
            )

        buf = io.StringIO()
        for r in rows_to_write:
            buf.write(
                f"{r[0]}\t{pg_esc(r[1])}\t{pg_esc(r[2])}\t{pg_esc(r[3])}\t"
                f"{pg_esc(r[4])}\t{'t' if r[5] else 'f'}\t{r[6]}\t{pg_esc(r[7])}\n"
            )
        buf.seek(0)
        cur.copy_expert("COPY tmp_species_conservation FROM STDIN WITH (FORMAT text, NULL '\\N')", buf)
        cur.execute("CREATE INDEX ON tmp_species_conservation (taxon_id)")
    conn.commit()
    log("Loaded temp table via COPY; upserting in batches of 2,000 rows...")

    # Fetch taxon_id ranges in batches to keep locks very short
    batch_size = 2000
    tids_sorted = sorted(r[0] for r in rows_to_write)
    upserted = 0
    for i in range(0, len(tids_sorted), batch_size):
        wait_for_pg_dump(conn)
        chunk = tids_sorted[i : i + batch_size]
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.species_conservation
                    (taxon_id, cites_appendix, cites_listing_date, danger_flag, danger_note,
                     is_invasive, invasive_countries, sources)
                SELECT taxon_id, cites_appendix, cites_listing_date, danger_flag, danger_note,
                       is_invasive, invasive_countries, sources
                FROM tmp_species_conservation
                WHERE taxon_id = ANY(%s)
                ON CONFLICT (taxon_id) DO UPDATE SET
                    cites_appendix     = COALESCE(EXCLUDED.cites_appendix, public.species_conservation.cites_appendix),
                    cites_listing_date = COALESCE(EXCLUDED.cites_listing_date, public.species_conservation.cites_listing_date),
                    danger_flag        = COALESCE(EXCLUDED.danger_flag, public.species_conservation.danger_flag),
                    danger_note        = COALESCE(EXCLUDED.danger_note, public.species_conservation.danger_note),
                    is_invasive        = (EXCLUDED.is_invasive OR public.species_conservation.is_invasive),
                    invasive_countries = GREATEST(EXCLUDED.invasive_countries, public.species_conservation.invasive_countries),
                    sources            = EXCLUDED.sources
                """,
                (chunk,),
            )
            upserted += cur.rowcount
        conn.commit()

    with conn.cursor() as cur:
        cur.execute("ANALYZE public.species_conservation")
    conn.commit()
    log(f"Upserted {upserted:,} rows and ran ANALYZE in {time.time() - t_start:.1f}s")

    # 11. Verification summary
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM public.species_conservation")
        print("\n=== TOTAL ROWS ===", cur.fetchone()[0])

        cur.execute(
            """
            SELECT cites_appendix, count(*)
            FROM public.species_conservation
            WHERE cites_appendix IS NOT NULL
            GROUP BY 1 ORDER BY 2 DESC
            """
        )
        print("\n=== CITES APPENDIX BREAKDOWN ===")
        for row in cur.fetchall():
            print(f"  {row[0]:10s} {row[1]:>8,}")

        cur.execute(
            """
            SELECT danger_flag, count(*)
            FROM public.species_conservation
            WHERE danger_flag IS NOT NULL
            GROUP BY 1 ORDER BY 2 DESC
            """
        )
        print("\n=== DANGER FLAG BREAKDOWN ===")
        for row in cur.fetchall():
            print(f"  {row[0]:15s} {row[1]:>8,}")

        cur.execute(
            """
            SELECT count(*),
                   count(*) FILTER (WHERE invasive_countries > 0),
                   max(invasive_countries),
                   round(avg(invasive_countries) FILTER (WHERE invasive_countries > 0), 1)
            FROM public.species_conservation
            WHERE is_invasive
            """
        )
        inv_tot, inv_with_c, inv_max, inv_avg = cur.fetchone()
        print(f"\n=== INVASIVE === total={inv_tot:,}, with_countries={inv_with_c:,}, max_countries={inv_max}, avg_countries={inv_avg}")

        cur.execute(
            """
            SELECT c.sci_name, c.common_name, sc.cites_appendix, sc.cites_listing_date,
                   sc.danger_flag, sc.danger_note, sc.is_invasive, sc.invasive_countries, sc.sources
            FROM public.species_catalog c
            LEFT JOIN public.species_conservation sc ON sc.taxon_id = c.taxon_id
            WHERE lower(c.sci_name) IN (
              'panthera tigris', 'ophiophagus hannah', 'pterois volitans', 'pterois miles',
              'carcharodon carcharias', 'python bivittatus', 'loxodonta africana',
              'electrophorus electricus', 'synanceia verrucosa', 'hapalochlaena lunulata',
              'naja naja', 'crotalus atrox', 'heloderma suspectum', 'varanus komodoensis',
              'rhinella marina', 'boiga irregularis', 'sus scrofa', 'dreissena polymorpha',
              'dendrobates tinctorius'
            )
            ORDER BY c.sci_name
            """
        )
        print("\n=== SAMPLE WELL-KNOWN SPECIES ===")
        for row in cur.fetchall():
            print(" ", row)

    conn.close()


if __name__ == "__main__":
    main()
