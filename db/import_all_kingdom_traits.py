#!/usr/bin/env python3
"""
Track 1 — Remaining Kingdoms' Biological Traits Ingestion.

Fetches (if absent) and ingests biological/ecological traits from 4 open datasets
into public.species_catalog using COALESCE(existing, new) so existing
AVONET / COMBINE / FishBase values are NEVER overwritten:

  1. ReptTraits v1.2 (Scientific Data 2024, CC-BY 4.0) via Figshare API (24572683)
     -> Reptiles: mass_g, length_cm, lifespan_yr, habitat, diet, activity,
                  reproduction, venomous
  2. AmphiBIO v1 (Scientific Data 2017, CC-BY 4.0) via Figshare API (4644424)
     -> Amphibians: mass_g, length_cm, lifespan_yr, habitat, diet, activity,
                    reproduction
  3. SeaLifeBase v24.07 (CSV) via HuggingFace (cboettig/fishbase)
     -> Marine/aquatic species (Mollusks, Crustaceans, Invertebrates, Microbes & Algae,
        plus marine gaps on Reptiles/Animals/Birds/etc.):
        mass_g, length_cm, lifespan_yr, depth_min_m, depth_max_m, habitat, diet,
        reproduction, venomous
  4. Kew WCVP (World Checklist of Vascular Plants, CC-BY) via Kew SFTP
     -> Flora: growth_form (from lifeform_description),
               habitat (from climate_description)

Only updates these 11 columns:
  mass_g, length_cm, lifespan_yr, depth_min_m, depth_max_m,
  habitat, diet, activity, reproduction, growth_form, venomous

Commits in 2,000-row batches ordered by taxon_id.
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import sys
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import openpyxl
import psycopg2
from psycopg2.extras import execute_values
import requests

REPO_ROOT = Path("/home/piyushmishra/bro-knows-a-trail")
ENV_PATH = REPO_ROOT / "db" / ".env"
CACHE_DIR = REPO_ROOT / "db" / "data" / "wildlife_global" / "traits_extra"

SLB_BASE = "https://huggingface.co/datasets/cboettig/fishbase/resolve/main/data/slb/v24.07/csv"
SOURCES = {
    "slb/slbapp_species.csv": f"{SLB_BASE}/slbapp_species.csv",
    "slb/slbapp_ecology.csv": f"{SLB_BASE}/slbapp_ecology.csv",
    "slb/slbapp_estimatedepth.csv": f"{SLB_BASE}/slbapp_estimatedepth.csv",
    "slb/slbapp_popchar.csv": f"{SLB_BASE}/slbapp_popchar.csv",
    "slb/slbapp_reproduc.csv": f"{SLB_BASE}/slbapp_reproduc.csv",
    "repttraits/ReptTraits_v1-2.xlsx": "https://ndownloader.figshare.com/files/45408133",
    "amphibio/AmphiBIO_v1.zip": "https://ndownloader.figshare.com/files/8828578",
    "wcvp/wcvp.zip": "https://sftp.kew.org/pub/data-repositories/WCVP/wcvp.zip",
}

BATCH_SIZE = 2000

TRAIT_COLS = (
    "mass_g",
    "length_cm",
    "lifespan_yr",
    "depth_min_m",
    "depth_max_m",
    "habitat",
    "diet",
    "activity",
    "reproduction",
    "growth_form",
    "venomous",
)


def norm_sci(name: str | None) -> str:
    if not name:
        return ""
    return " ".join(str(name).strip().lower().split())


def parse_pos_float(val: Any, *, max_val: float | None = None) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.upper() in ("NA", "N/A", "NULL", "NONE", "NAN"):
        return None
    try:
        f = float(s)
    except ValueError:
        return None
    if not math.isfinite(f) or f <= 0:
        return None
    if max_val is not None and f > max_val:
        return None
    return f


def parse_depth(val: Any) -> int | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.upper() in ("NA", "N/A", "NULL", "NONE", "NAN"):
        return None
    try:
        f = float(s)
    except ValueError:
        return None
    if not math.isfinite(f) or f < 0 or f > 12000:
        return None
    return int(round(f))


def cap_first(s: str) -> str:
    s = s.strip()
    if not s:
        return ""
    return s[0].upper() + s[1:]


def read_pg_password() -> str:
    pw = os.environ.get("POSTGRES_PASSWORD")
    if pw:
        return pw
    with open(ENV_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("POSTGRES_PASSWORD="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError(f"POSTGRES_PASSWORD not found in {ENV_PATH}")


def wait_for_backups(conn) -> None:
    for attempt in range(60):
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT pid, state, left(query, 100)
                FROM pg_stat_activity
                WHERE pid <> pg_backend_pid()
                  AND state <> 'idle'
                  AND (query ILIKE '%%pg_dump%%' OR query ILIKE '%%COPY %% TO STDOUT%%')
                """
            )
            blockers = cur.fetchall()
        if not blockers:
            return
        print(f"[wait] Active backup/export detected ({len(blockers)}): {blockers[0]}; sleeping 5s...", flush=True)
        time.sleep(5)
    raise RuntimeError("Timed out waiting for pg_dump / COPY TO STDOUT to finish.")


def ensure_downloads() -> None:
    session = requests.Session()
    session.headers.update({"User-Agent": "BKAS-wildlife-ingestion/1.0"})
    for rel, url in SOURCES.items():
        dest = CACHE_DIR / rel
        if dest.exists() and dest.stat().st_size > 0:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        print(f"[download] {url} -> {dest}", flush=True)
        with session.get(url, stream=True, timeout=180) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)
        tmp.rename(dest)


def merge_traits(store: dict[str, dict[str, Any]], key: str, new: dict[str, Any]) -> None:
    """Merge non-None values into store[key] without overwriting existing values."""
    if not key:
        return
    clean = {k: v for k, v in new.items() if v is not None and v != ""}
    if not clean:
        return
    cur = store.get(key)
    if cur is None:
        store[key] = clean
    else:
        for k, v in clean.items():
            if k not in cur or cur[k] is None or cur[k] == "":
                cur[k] = v


# ---------------------------------------------------------------------------
# 1. ReptTraits v1.2 (Reptiles)
# ---------------------------------------------------------------------------
def load_repttraits() -> dict[str, dict[str, Any]]:
    path = CACHE_DIR / "repttraits" / "ReptTraits_v1-2.xlsx"
    print(f"[parse] ReptTraits: {path}", flush=True)
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb["Data"]
    rows = ws.iter_rows(values_only=True)
    hdr = list(next(rows))
    idx = {h: i for i, h in enumerate(hdr) if h}

    diet_map = {
        "carnivorous": "Carnivore",
        "herbivorous": "Herbivore",
        "omnivorous": "Omnivore",
    }
    act_map = {
        "diurnal": "Diurnal",
        "nocturnal": "Nocturnal",
        "cathemeral": "Cathemeral",
        "crepuscular": "Crepuscular",
    }
    repro_map = {
        "oviparous": "Oviparous",
        "viviparous": "Viviparous",
        "ovoviviparous": "Ovoviviparous",
    }

    def get(row, col):
        ci = idx.get(col)
        if ci is None or ci >= len(row):
            return None
        return row[ci]

    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not row or not row[0]:
            continue
        key = norm_sci(row[0])
        if not key:
            continue

        mass_g = parse_pos_float(get(row, "Maximum body mass (g)"), max_val=1e7)
        tl_mm = parse_pos_float(get(row, 'Maximum total length ("TL", mm)'), max_val=20000)
        svl_mm = parse_pos_float(
            get(row, 'Maximum length ("SVL", mm)/straight carapace length for turtles ("SCL", mm)'),
            max_val=20000,
        )
        length_cm = round(tl_mm / 10.0, 2) if tl_mm else (round(svl_mm / 10.0, 2) if svl_mm else None)
        lifespan_yr = parse_pos_float(get(row, "Maximum Longevity (years)"), max_val=400)

        # Combine Habitat type + Microhabitat cleanly, preserving order and deduplicating
        hab_parts: list[str] = []
        seen_hab: set[str] = set()
        for col in ("Habitat type", "Microhabitat"):
            raw = get(row, col)
            if raw is None:
                continue
            s = str(raw).strip()
            if not s or s.upper() == "NA":
                continue
            for p in s.split("/"):
                p = cap_first(p.strip())
                if p and p.upper() != "NA" and p.lower() not in seen_hab:
                    seen_hab.add(p.lower())
                    hab_parts.append(p)
        habitat = " · ".join(hab_parts) if hab_parts else None

        raw_diet = str(get(row, "Diet ") or "").strip().lower()
        diet = diet_map.get(raw_diet)

        raw_act = str(get(row, "Active time") or "").strip().lower()
        activity = act_map.get(raw_act)

        raw_repro = str(get(row, "Reproductive mode") or "").strip().lower()
        reproduction = repro_map.get(raw_repro)

        raw_ven = str(get(row, "Venomous (yes or no)") or "").strip().lower()
        venomous = True if raw_ven == "yes" else (False if raw_ven == "no" else None)

        merge_traits(
            out,
            key,
            {
                "mass_g": mass_g,
                "length_cm": length_cm,
                "lifespan_yr": lifespan_yr,
                "habitat": habitat,
                "diet": diet,
                "activity": activity,
                "reproduction": reproduction,
                "venomous": venomous,
            },
        )
    wb.close()
    print(f"  -> {len(out):,} ReptTraits species loaded", flush=True)
    return out


# ---------------------------------------------------------------------------
# 2. AmphiBIO v1 (Amphibians)
# ---------------------------------------------------------------------------
def load_amphibio() -> dict[str, dict[str, Any]]:
    path = CACHE_DIR / "amphibio" / "AmphiBIO_v1.zip"
    print(f"[parse] AmphiBIO: {path}", flush=True)
    out: dict[str, dict[str, Any]] = {}
    with zipfile.ZipFile(path) as z:
        with z.open("AmphiBIO_v1.csv") as f:
            text = f.read().decode("utf-8", errors="replace")
    reader = csv.DictReader(text.splitlines())
    for row in reader:
        key = norm_sci(row.get("Species"))
        if not key:
            continue

        mass_g = parse_pos_float(row.get("Body_mass_g"), max_val=1e6)
        size_mm = parse_pos_float(row.get("Body_size_mm"), max_val=5000)
        length_cm = round(size_mm / 10.0, 2) if size_mm else None
        lifespan_yr = parse_pos_float(row.get("Longevity_max_y"), max_val=200)

        hab_parts = []
        for col, label in (("Ter", "Terrestrial"), ("Aqu", "Aquatic"), ("Arb", "Arboreal"), ("Fos", "Fossorial")):
            if str(row.get(col) or "").strip() == "1":
                hab_parts.append(label)
        habitat = " · ".join(hab_parts) if hab_parts else None

        has_animal = any(str(row.get(c) or "").strip() == "1" for c in ("Arthro", "Vert"))
        has_plant = any(str(row.get(c) or "").strip() == "1" for c in ("Leaves", "Flowers", "Seeds", "Fruits"))
        if has_animal and has_plant:
            diet = "Omnivore"
        elif has_animal:
            diet = "Carnivore"
        elif has_plant:
            diet = "Herbivore"
        else:
            diet = None

        diu = str(row.get("Diu") or "").strip() == "1"
        noc = str(row.get("Noc") or "").strip() == "1"
        cre = str(row.get("Crepu") or "").strip() == "1"
        if diu and noc and cre:
            activity = "Cathemeral"
        else:
            act_parts = []
            if diu:
                act_parts.append("Diurnal")
            if noc:
                act_parts.append("Nocturnal")
            if cre:
                act_parts.append("Crepuscular")
            activity = " / ".join(act_parts) if act_parts else None

        rep_parts = []
        for col, label in (
            ("Dir", "Direct development"),
            ("Lar", "Larval development"),
            ("Viv", "Viviparous"),
        ):
            if str(row.get(col) or "").strip() == "1":
                rep_parts.append(label)
        reproduction = " · ".join(rep_parts) if rep_parts else None

        merge_traits(
            out,
            key,
            {
                "mass_g": mass_g,
                "length_cm": length_cm,
                "lifespan_yr": lifespan_yr,
                "habitat": habitat,
                "diet": diet,
                "activity": activity,
                "reproduction": reproduction,
            },
        )
    print(f"  -> {len(out):,} AmphiBIO species loaded", flush=True)
    return out


# ---------------------------------------------------------------------------
# 3. SeaLifeBase v24.07
# ---------------------------------------------------------------------------
def load_sealifebase() -> dict[str, dict[str, Any]]:
    slb_dir = CACHE_DIR / "slb"
    print(f"[parse] SeaLifeBase v24.07: {slb_dir}", flush=True)

    # 3a. Estimate depth fallback keyed by SpecCode
    est_depth: dict[str, tuple[int | None, int | None]] = {}
    with open(slb_dir / "slbapp_estimatedepth.csv", encoding="utf-8", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            sc = (row.get("Speccode") or row.get("SpecCode") or "").strip()
            if not sc:
                continue
            dmin = parse_depth(row.get("DepthMin"))
            dmax = parse_depth(row.get("DepthMax"))
            if dmin is not None or dmax is not None:
                prev = est_depth.get(sc)
                if prev is None:
                    est_depth[sc] = (dmin, dmax)
                else:
                    nmin = min(x for x in (prev[0], dmin) if x is not None) if (prev[0] is not None or dmin is not None) else None
                    nmax = max(x for x in (prev[1], dmax) if x is not None) if (prev[1] is not None or dmax is not None) else None
                    est_depth[sc] = (nmin, nmax)

    # 3b. PopChar fallback (Wmax in g, Lmax in cm, tmax in yr) keyed by SpecCode
    popchar: dict[str, dict[str, float]] = {}
    with open(slb_dir / "slbapp_popchar.csv", encoding="utf-8", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            sc = (row.get("Speccode") or row.get("SpecCode") or "").strip()
            if not sc:
                continue
            rec = popchar.setdefault(sc, {})
            tw = (row.get("TypeWeight") or "").strip().lower()
            if tw in ("", "total weight"):
                wm = parse_pos_float(row.get("Wmax"), max_val=2e8)
                if wm is not None and wm > rec.get("mass_g", 0):
                    rec["mass_g"] = wm
            lm = parse_pos_float(row.get("Lmax"), max_val=10000)
            if lm is not None and lm > rec.get("length_cm", 0):
                rec["length_cm"] = lm
            tm = parse_pos_float(row.get("tmax"), max_val=2000)
            if tm is not None and tm > rec.get("lifespan_yr", 0):
                rec["lifespan_yr"] = tm

    # 3c. Reproduction mode keyed by SpecCode
    repro_map = {
        "dioecism": "Dioecious",
        "protandry": "Protandrous hermaphrodite",
        "protogyny": "Protogynous hermaphrodite",
        "true hermaphroditism": "Hermaphroditic",
        "parthenogenesis": "Parthenogenetic",
        "binary fission": "Binary fission",
    }
    repro_by_sc: dict[str, str] = {}
    with open(slb_dir / "slbapp_reproduc.csv", encoding="utf-8", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            sc = (row.get("SpecCode") or "").strip()
            if not sc or sc in repro_by_sc:
                continue
            rm = (row.get("ReproMode") or "").strip().lower()
            mapped = repro_map.get(rm)
            if mapped:
                repro_by_sc[sc] = mapped

    # 3d. Ecology / Diet keyed by SpecCode (pick richest entry per SpecCode)
    herb_map = {
        "mainly plants/detritus (troph. 2-2.19)": "Herbivore / Detritivore",
        "mainly animals (troph. 2.8 and up)": "Carnivore",
        "plants/detritus+animals (troph. 2.2-2.79)": "Omnivore",
    }
    diet_by_sc: dict[str, tuple[int, str]] = {}  # (priority, label)
    with open(slb_dir / "slbapp_ecology.csv", encoding="utf-8", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            sc = (row.get("SpecCode") or "").strip()
            if not sc:
                continue
            ft_raw = (row.get("FeedingType") or "").strip()
            ft_low = ft_raw.lower()
            troph = parse_pos_float(row.get("DietTroph"), max_val=6.0) or parse_pos_float(row.get("FoodTroph"), max_val=6.0)
            herb_raw = (row.get("Herbivory2") or "").strip().lower()

            cand = None
            prio = 0
            if ft_low and ft_low not in ("other", "variable"):
                lbl = cap_first(ft_raw)
                if troph is not None:
                    lbl = f"{lbl} (trophic {troph:.1f})"
                    prio = 3
                else:
                    prio = 2
                cand = lbl
            elif herb_raw in herb_map:
                lbl = herb_map[herb_raw]
                if troph is not None:
                    lbl = f"{lbl} (trophic {troph:.1f})"
                prio = 1
                cand = lbl
            elif troph is not None:
                cand = f"Trophic {troph:.1f}"
                prio = 0

            if cand:
                prev = diet_by_sc.get(sc)
                if prev is None or prio > prev[0]:
                    diet_by_sc[sc] = (prio, cand)

    # 3e. Main species table
    out: dict[str, dict[str, Any]] = {}
    with open(slb_dir / "slbapp_species.csv", encoding="utf-8", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            sc = (row.get("SpecCode") or "").strip()
            genus = (row.get("Genus") or "").strip()
            sp = (row.get("Species") or "").strip()
            key = norm_sci(f"{genus} {sp}")
            if not key:
                continue

            pc = popchar.get(sc, {})
            mass_g = parse_pos_float(row.get("Weight"), max_val=2e8) or pc.get("mass_g")
            length_cm = (
                parse_pos_float(row.get("Length"), max_val=10000)
                or parse_pos_float(row.get("LengthFemale"), max_val=10000)
                or parse_pos_float(row.get("CommonLength"), max_val=10000)
                or pc.get("length_cm")
            )
            lifespan_yr = (
                parse_pos_float(row.get("LongevityWild"), max_val=2000)
                or parse_pos_float(row.get("LongevityCaptive"), max_val=2000)
                or pc.get("lifespan_yr")
            )

            dmin = parse_depth(row.get("DepthRangeShallow"))
            dmax = parse_depth(row.get("DepthRangeDeep"))
            if dmin is None and dmax is None and sc in est_depth:
                dmin, dmax = est_depth[sc]
            if dmin is not None and dmax is not None and dmax < dmin:
                dmin, dmax = dmax, dmin

            hab_parts: list[str] = []
            if (row.get("Saltwater") or "").strip() == "1":
                hab_parts.append("Marine")
            if (row.get("Brack") or "").strip() == "1":
                hab_parts.append("Brackish")
            if (row.get("Fresh") or "").strip() == "1":
                hab_parts.append("Freshwater")
            if (row.get("Land") or "").strip() == "1":
                hab_parts.append("Terrestrial")
            dp = (row.get("DemersPelag") or "").strip()
            if dp and dp.lower() not in ("others", "other", "host"):
                dp_fmt = cap_first(dp.lower())
                if dp_fmt not in hab_parts:
                    hab_parts.append(dp_fmt)
            habitat = " · ".join(hab_parts) if hab_parts else None

            diet = diet_by_sc[sc][1] if sc in diet_by_sc else None
            reproduction = repro_by_sc.get(sc)

            danger = (row.get("Dangerous") or "").strip().lower()
            venomous = True if danger == "venomous" else (False if danger == "harmless" else None)

            merge_traits(
                out,
                key,
                {
                    "mass_g": mass_g,
                    "length_cm": length_cm,
                    "lifespan_yr": lifespan_yr,
                    "depth_min_m": dmin,
                    "depth_max_m": dmax,
                    "habitat": habitat,
                    "diet": diet,
                    "reproduction": reproduction,
                    "venomous": venomous,
                },
            )
    print(f"  -> {len(out):,} SeaLifeBase species loaded", flush=True)
    return out


# ---------------------------------------------------------------------------
# 4. Kew WCVP (Flora)
# ---------------------------------------------------------------------------
def load_wcvp() -> dict[str, dict[str, Any]]:
    path = CACHE_DIR / "wcvp" / "wcvp.zip"
    print(f"[parse] Kew WCVP: {path}", flush=True)

    accepted_by_id: dict[str, dict[str, str]] = {}
    accepted_by_name: dict[str, dict[str, str]] = {}
    synonyms: list[tuple[str, str]] = []  # (syn_name_norm, accepted_plant_name_id)

    with zipfile.ZipFile(path) as z:
        with z.open("wcvp_names.csv") as f:
            reader = csv.DictReader((line.decode("utf-8", errors="replace") for line in f), delimiter="|")
            for row in reader:
                status = (row.get("taxon_status") or "").strip()
                rank = (row.get("taxon_rank") or "").strip()
                if rank not in ("Species", "Subspecies", "Variety"):
                    continue
                tname = norm_sci(row.get("taxon_name"))
                if not tname:
                    continue
                pid = (row.get("plant_name_id") or "").strip()
                lf = cap_first((row.get("lifeform_description") or "").strip())
                cl = cap_first((row.get("climate_description") or "").strip())

                if status == "Accepted":
                    rec: dict[str, str] = {}
                    if lf:
                        rec["growth_form"] = lf
                    if cl:
                        rec["habitat"] = cl
                    if rec:
                        if pid:
                            accepted_by_id[pid] = rec
                        # Prefer Species rank if duplicate normalized name
                        if tname not in accepted_by_name or rank == "Species":
                            accepted_by_name[tname] = rec
                elif status == "Synonym" and rank == "Species":
                    acc_id = (row.get("accepted_plant_name_id") or "").strip()
                    if acc_id:
                        synonyms.append((tname, acc_id))

    out: dict[str, dict[str, Any]] = dict(accepted_by_name)
    syn_added = 0
    for syn_name, acc_id in synonyms:
        if syn_name in out:
            continue
        rec = accepted_by_id.get(acc_id)
        if rec:
            out[syn_name] = rec
            syn_added += 1

    print(f"  -> {len(accepted_by_name):,} accepted + {syn_added:,} synonym WCVP names loaded ({len(out):,} total)", flush=True)
    return out


# ---------------------------------------------------------------------------
# Main DB Matcher & Batch Updater
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Report matches without writing to DB")
    args = parser.parse_args()

    ensure_downloads()

    rept_traits = load_repttraits()
    amph_traits = load_amphibio()
    slb_traits = load_sealifebase()
    wcvp_traits = load_wcvp()

    pw = read_pg_password()
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    conn.autocommit = False

    if not args.dry_run:
        wait_for_backups(conn)

    print("[db] Streaming public.species_catalog to match traits...", flush=True)
    updates: list[tuple] = []
    src_hits: Counter[str] = Counter()
    grp_hits: Counter[str] = Counter()
    col_new_hits: Counter[str] = Counter()
    grp_col_hits: dict[str, Counter[str]] = defaultdict(Counter)

    select_sql = f"""
        SELECT taxon_id, lower(btrim(sci_name)), taxon_group,
               {", ".join(TRAIT_COLS)}
        FROM public.species_catalog
        ORDER BY taxon_id
    """
    with conn.cursor(name="wl_traits_scan") as cur:
        cur.itersize = 50000
        cur.execute(select_sql)
        for row in cur:
            taxon_id = row[0]
            sci_raw = row[1]
            tgroup = row[2]
            existing = dict(zip(TRAIT_COLS, row[3:]))
            sci = norm_sci(sci_raw)
            if not sci:
                continue

            merged: dict[str, Any] = {}
            matched_sources: list[str] = []

            # Priority 1: kingdom-specific curated databases
            if tgroup == "Reptiles" and sci in rept_traits:
                for k, v in rept_traits[sci].items():
                    if v is not None and k not in merged:
                        merged[k] = v
                matched_sources.append("ReptTraits")

            if tgroup == "Amphibians" and sci in amph_traits:
                for k, v in amph_traits[sci].items():
                    if v is not None and k not in merged:
                        merged[k] = v
                matched_sources.append("AmphiBIO")

            if tgroup == "Flora" and sci in wcvp_traits:
                for k, v in wcvp_traits[sci].items():
                    if v is not None and k not in merged:
                        merged[k] = v
                matched_sources.append("WCVP")

            # Priority 2: SeaLifeBase for marine/aquatic traits & gaps
            # Skip Flora from SLB unless it's not in WCVP? Wait: SLB has seagrasses & algae;
            # Microbes & Algae are in taxon_group='Microbes & Algae'. For Flora, WCVP only
            # sets growth_form/habitat; SLB can add depth/length for marine seagrasses if present!
            if sci in slb_traits and tgroup not in ("Insects", "Fungi", "Arachnids"):
                added_slb = False
                for k, v in slb_traits[sci].items():
                    if k == "venomous" and tgroup == "Flora":
                        continue
                    if v is not None and k not in merged:
                        merged[k] = v
                        added_slb = True
                if added_slb:
                    matched_sources.append("SeaLifeBase")

            if not merged:
                continue

            # Only emit columns that are currently NULL in DB AND non-None in merged
            to_set: dict[str, Any] = {}
            for col in TRAIT_COLS:
                if existing[col] is None and merged.get(col) is not None:
                    to_set[col] = merged[col]

            if not to_set:
                continue

            for s in matched_sources:
                src_hits[s] += 1
            grp_hits[tgroup] += 1
            for col in to_set:
                col_new_hits[col] += 1
                grp_col_hits[tgroup][col] += 1

            updates.append(
                (
                    taxon_id,
                    to_set.get("mass_g"),
                    to_set.get("length_cm"),
                    to_set.get("lifespan_yr"),
                    to_set.get("depth_min_m"),
                    to_set.get("depth_max_m"),
                    to_set.get("habitat"),
                    to_set.get("diet"),
                    to_set.get("activity"),
                    to_set.get("reproduction"),
                    to_set.get("growth_form"),
                    to_set.get("venomous"),
                )
            )

    print(f"\n[match] Total species rows to update: {len(updates):,}", flush=True)
    print("  By source (species matched with >=1 new NULL column filled):", dict(src_hits.most_common()))
    print("  By taxon_group:", dict(grp_hits.most_common()))
    print("  New non-null values by column:", dict(col_new_hits.most_common()))
    for tg, c in sorted(grp_col_hits.items(), key=lambda x: -grp_hits[x[0]]):
        print(f"    {tg}: {dict(c)}")

    if args.dry_run:
        print("\n[dry-run] Exiting without modifying DB.")
        conn.close()
        return

    # Already ordered by taxon_id from cursor scan; enforce just in case
    updates.sort(key=lambda r: r[0])

    update_sql = """
        UPDATE public.species_catalog AS sc
        SET
            mass_g       = COALESCE(sc.mass_g,       v.mass_g::real),
            length_cm    = COALESCE(sc.length_cm,    v.length_cm::real),
            lifespan_yr  = COALESCE(sc.lifespan_yr,  v.lifespan_yr::real),
            depth_min_m  = COALESCE(sc.depth_min_m,  v.depth_min_m::integer),
            depth_max_m  = COALESCE(sc.depth_max_m,  v.depth_max_m::integer),
            habitat      = COALESCE(sc.habitat,      v.habitat::text),
            diet         = COALESCE(sc.diet,         v.diet::text),
            activity     = COALESCE(sc.activity,     v.activity::text),
            reproduction = COALESCE(sc.reproduction, v.reproduction::text),
            growth_form  = COALESCE(sc.growth_form,  v.growth_form::text),
            venomous     = COALESCE(sc.venomous,     v.venomous::boolean)
        FROM (VALUES %s) AS v (
            taxon_id, mass_g, length_cm, lifespan_yr, depth_min_m, depth_max_m,
            habitat, diet, activity, reproduction, growth_form, venomous
        )
        WHERE sc.taxon_id = v.taxon_id::integer
    """

    total = len(updates)
    t0 = time.time()
    for start in range(0, total, BATCH_SIZE):
        batch = updates[start : start + BATCH_SIZE]
        with conn.cursor() as cur:
            execute_values(cur, update_sql, batch, page_size=BATCH_SIZE)
        conn.commit()
        done = min(start + BATCH_SIZE, total)
        if done % 20000 == 0 or done == total:
            elapsed = time.time() - t0
            print(f"[write] {done:,}/{total:,} ({done * 100.0 / total:.1f}%) in {elapsed:.1f}s", flush=True)

    conn.close()
    print(f"[done] Updated {total:,} species rows in {time.time() - t0:.1f}s.", flush=True)


if __name__ == "__main__":
    main()
