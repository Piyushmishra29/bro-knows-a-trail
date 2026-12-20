#!/usr/bin/env python3
"""
Global Wildlife Populations & Biological Traits Importer.
Ingests 5 peer-reviewed, CC-BY 4.0 open scientific datasets from local archives
in db/data/wildlife_global/traits/ into public.species_catalog:
  1. Callaghan et al. (2021, PNAS) — 9,700 global bird populations + 95% CIs
  2. Greenspoon et al. (2023, PNAS) — ~4,900 wild land & marine mammal
     populations & global biomass (tonnes)
  3. AVONET (Tobias et al. 2022) — 11,009 birds: mass, habitat, diet, migration
  4. COMBINE (Soria et al. 2021) — 6,234 mammals: mass, length, lifespan,
     activity cycle, diet, habitat (reported preferred over imputed)
  5. FishBase v24.07 — 35,000+ fish: length, weight, lifespan, depth range,
     habitat, diet, vulnerability
"""
import csv
import io
import math
import os
import zipfile

import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
TDIR = os.path.join(HERE, "data", "wildlife_global", "traits")
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

MIG_MAP = {"1": "Sedentary", "2": "Partially Migratory", "3": "Migratory"}
ACT_MAP = {"1": "Nocturnal", "2": "Crepuscular / Cathemeral", "3": "Diurnal"}
TROPH_MAP = {"1": "Herbivore", "2": "Omnivore", "3": "Carnivore"}


def norm_sci(s):
    if not s:
        return ""
    pts = s.replace("_", " ").strip().split()
    if len(pts) >= 2:
        return f"{pts[0]} {pts[1]}".lower()
    return s.strip().lower()


def fval(s):
    if s is None:
        return None
    s = str(s).strip()
    if not s or s.upper() in ("NA", "NAN", "NULL", "NONE", "-999", "-999.0"):
        return None
    try:
        v = float(s)
        if math.isnan(v) or math.isinf(v) or v < 0:
            return None
        return v
    except ValueError:
        return None


def ival(s):
    v = fval(s)
    if v is None:
        return None
    try:
        return int(round(v))
    except (ValueError, OverflowError):
        return None


def main():
    # key (lowercase binomial) -> dict of fields
    data = {}

    def rec(sci):
        k = norm_sci(sci)
        if not k:
            return None
        d = data.get(k)
        if d is None:
            d = {}
            data[k] = d
        return d

    # 1) Callaghan 2021 — global bird abundances
    cal_n = 0
    with zipfile.ZipFile(os.path.join(TDIR, "callaghan_Tables.zip")) as zf:
        with zf.open("Tables/all_species_summary_table.csv") as bf:
            for row in csv.DictReader(io.TextIOWrapper(bf, encoding="utf-8", errors="ignore")):
                d = rec(row.get("Scientific name"))
                if d is None:
                    continue
                est = ival(row.get("Abundance estimate"))
                if est is None or est <= 0:
                    continue
                d["pop_estimate"] = est
                d["pop_low"] = ival(row.get("95% Lower CI"))
                d["pop_high"] = ival(row.get("95% Upper CI"))
                d["pop_source"] = "Callaghan et al. 2021 (PNAS)"
                cal_n += 1
    print(f"[Callaghan 2021] Loaded {cal_n:,} bird population estimates", flush=True)

    # 2) COMBINE — mammal traits (read imputed first, overwrite with reported!)
    comb_mass = {}
    for fn, is_rep in [("combine_imputed.csv", False), ("combine_reported.csv", True)]:
        n = 0
        with open(os.path.join(TDIR, fn), encoding="utf-8", errors="ignore") as f:
            for row in csv.DictReader(f):
                d = rec(row.get("iucn2020_binomial") or row.get("phylacine_binomial"))
                if d is None:
                    continue
                k = norm_sci(row.get("iucn2020_binomial") or row.get("phylacine_binomial"))
                mg = fval(row.get("adult_mass_g"))
                if mg is not None and mg > 0 and (is_rep or "mass_g" not in d):
                    d["mass_g"] = mg
                    comb_mass[k] = mg
                bl = fval(row.get("adult_body_length_mm"))
                if bl is not None and bl > 0 and (is_rep or "length_cm" not in d):
                    d["length_cm"] = round(bl / 10.0, 1)
                ml = fval(row.get("max_longevity_d"))
                if ml is not None and ml > 0 and (is_rep or "lifespan_yr" not in d):
                    d["lifespan_yr"] = round(ml / 365.25, 1)
                ac = (row.get("activity_cycle") or "").strip()
                if ac in ACT_MAP and (is_rep or "activity" not in d):
                    d["activity"] = ACT_MAP[ac]
                tl = (row.get("trophic_level") or "").strip()
                if tl in TROPH_MAP and (is_rep or "diet" not in d):
                    d["diet"] = TROPH_MAP[tl]
                if is_rep or "habitat" not in d:
                    habs = []
                    if (row.get("marine") or "").strip() == "1":
                        habs.append("Marine")
                    if (row.get("freshwater") or "").strip() == "1":
                        habs.append("Freshwater")
                    if (row.get("terrestrial_volant") or "").strip() == "1":
                        habs.append("Aerial")
                    if (row.get("terrestrial_non-volant") or "").strip() == "1":
                        habs.append("Terrestrial")
                    fs = (row.get("foraging_stratum") or "").strip().upper()
                    if fs == "AR":
                        habs.append("Arboreal")
                    elif fs == "S":
                        habs.append("Scansorial")
                    elif fs == "M":
                        habs.append("Marine")
                    if habs:
                        d["habitat"] = " · ".join(dict.fromkeys(habs))
                n += 1
        print(f"[COMBINE {'reported' if is_rep else 'imputed'}] Parsed {n:,} mammal rows", flush=True)

    # 3) Greenspoon 2023 — wild land & marine mammal populations + global biomass
    gr_dir = 0
    gr_mod = 0
    with zipfile.ZipFile(os.path.join(TDIR, "greenspoon_mammal_biomass.zip")) as zf:
        # Load adult body mass fallback from all_species_list.csv
        with zf.open("mammal_biomass-master/data/all_species_list.csv") as bf:
            for row in csv.DictReader(io.TextIOWrapper(bf, encoding="utf-8", errors="ignore")):
                k = norm_sci(row.get("binomial"))
                mg = fval(row.get("AdultBodyMass_g"))
                if k and mg and mg > 0 and k not in comb_mass:
                    comb_mass[k] = mg
                    d = rec(k)
                    if "mass_g" not in d:
                        d["mass_g"] = mg

        # Direct land biomass (biomass_g -> metric tonnes = / 1e6)
        with zf.open("mammal_biomass-master/results/wild_land_mammal_biomass.csv") as bf:
            for row in csv.DictReader(io.TextIOWrapper(bf, encoding="utf-8", errors="ignore")):
                k = norm_sci(row.get("binomial"))
                d = rec(k)
                if d is None:
                    continue
                bg = fval(row.get("biomass_g"))
                if bg is not None and bg > 0:
                    d["biomass_tonnes"] = round(bg / 1e6, 2)
                    mg = comb_mass.get(k) or d.get("mass_g")
                    if mg and mg > 0 and "pop_estimate" not in d:
                        est = int(round(bg / mg))
                        if est > 0:
                            d["pop_estimate"] = est
                            lo = fval(row.get("lower"))
                            hi = fval(row.get("upper"))
                            d["pop_low"] = int(round(lo / mg)) if lo and lo > 0 else None
                            d["pop_high"] = int(round(hi / mg)) if hi and hi > 0 else None
                            d["pop_source"] = "Greenspoon et al. 2023 (biomass model)"
                            gr_mod += 1

        # Direct IUCN / literature mammal population reports (overwrite modelled estimates!)
        with zf.open("mammal_biomass-master/data/species_w_pop_reports.csv") as bf:
            for row in csv.DictReader(io.TextIOWrapper(bf, encoding="utf-8", errors="ignore")):
                d = rec(row.get("binomial"))
                if d is None:
                    continue
                est = ival(row.get("total_pop"))
                if est and est > 0:
                    d["pop_estimate"] = est
                    d["pop_low"] = None
                    d["pop_high"] = None
                    d["pop_source"] = "Greenspoon et al. 2023 (PNAS)"
                    gr_dir += 1

        # High mass contributors & synanthropic estimates
        with zf.open("mammal_biomass-master/data/high_mass_contributors_number_of_individuals_from_sources_other_than_IUCN.csv") as bf:
            for row in csv.DictReader(io.TextIOWrapper(bf, encoding="utf-8", errors="ignore")):
                d = rec(row.get("Binomial"))
                est = ival(row.get("total_pop"))
                if d is not None and est and est > 0:
                    d["pop_estimate"] = est
                    d["pop_source"] = "Greenspoon et al. 2023 (PNAS)"
                    gr_dir += 1

        with zf.open("mammal_biomass-master/data/synanthrophic_species_estimates.csv") as bf:
            for row in csv.DictReader(io.TextIOWrapper(bf, encoding="utf-8", errors="ignore")):
                d = rec(row.get("binomial"))
                m_est = fval(row.get("manual_pop_estimate_millions"))
                if d is not None and m_est and m_est > 0:
                    d["pop_estimate"] = int(round(m_est * 1_000_000))
                    d["pop_source"] = "Greenspoon et al. 2023 (PNAS)"
                    gr_dir += 1

        # Marine mammal direct populations & biomass (mass_Mt -> tonnes = * 1e6)
        with zf.open("mammal_biomass-master/data/marine_data/wild_marine_pop_error.csv") as bf:
            for row in csv.DictReader(io.TextIOWrapper(bf, encoding="utf-8", errors="ignore")):
                d = rec(row.get("Binomial"))
                if d is None:
                    continue
                est = ival(row.get("population"))
                mt = fval(row.get("mass_Mt"))
                if est and est > 0:
                    d["pop_estimate"] = est
                    d["pop_low"] = None
                    d["pop_high"] = None
                    d["pop_source"] = "Greenspoon et al. 2023 (PNAS marine)"
                    gr_dir += 1
                if mt and mt > 0:
                    d["biomass_tonnes"] = round(mt * 1e6, 2)
    print(f"[Greenspoon 2023] Direct reports={gr_dir:,}, biomass-modelled={gr_mod:,}", flush=True)

    # 4) AVONET — 11,009 bird traits
    av_n = 0
    with zipfile.ZipFile(os.path.join(TDIR, "avonet_ELEData.zip")) as zf:
        with zf.open("ELEData/TraitData/AVONET1_BirdLife.csv") as bf:
            for row in csv.DictReader(io.TextIOWrapper(bf, encoding="utf-8", errors="ignore")):
                d = rec(row.get("Species1"))
                if d is None:
                    continue
                mg = fval(row.get("Mass"))
                if mg is not None and mg > 0 and "mass_g" not in d:
                    d["mass_g"] = round(mg, 2)
                hab = (row.get("Habitat") or "").strip()
                if hab and hab.upper() != "NA" and "habitat" not in d:
                    d["habitat"] = hab
                mig = MIG_MAP.get((row.get("Migration") or "").strip())
                if mig and "migration" not in d:
                    d["migration"] = mig
                tn = (row.get("Trophic.Niche") or "").strip()
                tl = (row.get("Trophic.Level") or "").strip()
                if tn and tn.upper() != "NA" and "diet" not in d:
                    d["diet"] = f"{tn} ({tl})" if (tl and tl.upper() != "NA" and tl.lower() != tn.lower()) else tn
                elif tl and tl.upper() != "NA" and "diet" not in d:
                    d["diet"] = tl
                av_n += 1
    print(f"[AVONET] Loaded {av_n:,} bird trait records", flush=True)

    # 5) FishBase v24.07 — species.csv + ecology.csv joined on SpecCode
    eco_by_code = {}
    with open(os.path.join(TDIR, "fishbase_ecology.csv"), encoding="utf-8", errors="ignore") as f:
        for row in csv.DictReader(f):
            sc = (row.get("SpecCode") or "").strip()
            if not sc:
                continue
            ft = (row.get("FeedingType") or "").strip()
            tr = fval(row.get("DietTroph")) or fval(row.get("FoodTroph"))
            if ft or tr:
                eco_by_code[sc] = (ft, tr)

    fb_n = 0
    with open(os.path.join(TDIR, "fishbase_species.csv"), encoding="utf-8", errors="ignore") as f:
        for row in csv.DictReader(f):
            g = (row.get("Genus") or "").strip()
            s = (row.get("Species") or "").strip()
            if not g or not s:
                continue
            d = rec(f"{g} {s}")
            if d is None:
                continue
            ln = fval(row.get("Length"))
            if ln and ln > 0:
                d["length_cm"] = round(ln, 1)
            wt = fval(row.get("Weight"))
            if wt and wt > 0:
                d["mass_g"] = round(wt, 2)
            lv = fval(row.get("LongevityWild"))
            if lv and lv > 0:
                d["lifespan_yr"] = round(lv, 1)
            dmin = ival(row.get("DepthRangeShallow"))
            dmax = ival(row.get("DepthRangeDeep"))
            if dmin is not None:
                d["depth_min_m"] = dmin
            if dmax is not None and dmax > 0:
                d["depth_max_m"] = dmax
            vul = fval(row.get("Vulnerability"))
            if vul is not None:
                d["vulnerability"] = round(vul, 1)
            envs = []
            if (row.get("Saltwater") or "").strip() in ("-1", "1"):
                envs.append("Marine")
            if (row.get("Brack") or "").strip() in ("-1", "1"):
                envs.append("Brackish")
            if (row.get("Fresh") or "").strip() in ("-1", "1"):
                envs.append("Freshwater")
            dp = (row.get("DemersPelag") or "").strip()
            if dp:
                envs.append(dp.capitalize())
            if envs:
                d["habitat"] = " · ".join(envs)
            ac = (row.get("AnaCat") or "").strip()
            if ac and ac.lower() != "non-migratory":
                d["migration"] = ac.capitalize()
            sc = (row.get("SpecCode") or "").strip()
            eco = eco_by_code.get(sc)
            if eco:
                ft, tr = eco
                if ft:
                    d["diet"] = f"{ft.capitalize()} (trophic {tr:.1f})" if tr else ft.capitalize()
                elif tr:
                    d["diet"] = f"Trophic level {tr:.1f}"
            fb_n += 1
    print(f"[FishBase v24.07] Loaded {fb_n:,} fish trait records", flush=True)

    # Bulk CSV COPY into Postgres staging table & join onto species_catalog
    print(f"[DB] Loading {len(data):,} unique binomials into staging table...", flush=True)
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()
    cur.execute("SET work_mem = '256MB'; SET maintenance_work_mem = '512MB'; SET synchronous_commit = off;")
    cur.execute("""
        DROP TABLE IF EXISTS public._stg_pop_traits;
        CREATE UNLOGGED TABLE public._stg_pop_traits (
          sci_key text PRIMARY KEY,
          pop_estimate bigint,
          pop_low bigint,
          pop_high bigint,
          pop_source text,
          biomass_tonnes real,
          mass_g real,
          length_cm real,
          lifespan_yr real,
          depth_min_m int,
          depth_max_m int,
          habitat text,
          diet text,
          activity text,
          migration text,
          vulnerability real,
          resilience text
        );
    """)
    cols = [
        "sci_key", "pop_estimate", "pop_low", "pop_high", "pop_source",
        "biomass_tonnes", "mass_g", "length_cm", "lifespan_yr",
        "depth_min_m", "depth_max_m", "habitat", "diet", "activity",
        "migration", "vulnerability", "resilience",
    ]
    buf = io.StringIO()
    cw = csv.writer(buf)
    for k, d in data.items():
        cw.writerow([k] + [d.get(c, "") if d.get(c) is not None else "" for c in cols[1:]])
    buf.seek(0)
    cur.copy_expert(f"COPY public._stg_pop_traits ({', '.join(cols)}) FROM STDIN WITH (FORMAT csv)", buf)
    conn.commit()

    # Match strictly on normalized lowercase binomial (sci_name)
    cur.execute("""
        UPDATE public.species_catalog sc
        SET pop_estimate   = coalesce(t.pop_estimate, sc.pop_estimate),
            pop_low        = CASE WHEN t.pop_estimate IS NOT NULL THEN t.pop_low ELSE sc.pop_low END,
            pop_high       = CASE WHEN t.pop_estimate IS NOT NULL THEN t.pop_high ELSE sc.pop_high END,
            pop_source     = coalesce(t.pop_source, sc.pop_source),
            biomass_tonnes = coalesce(t.biomass_tonnes, sc.biomass_tonnes),
            mass_g         = coalesce(t.mass_g, sc.mass_g),
            length_cm      = coalesce(t.length_cm, sc.length_cm),
            lifespan_yr    = coalesce(t.lifespan_yr, sc.lifespan_yr),
            depth_min_m    = coalesce(t.depth_min_m, sc.depth_min_m),
            depth_max_m    = coalesce(t.depth_max_m, sc.depth_max_m),
            habitat        = coalesce(t.habitat, sc.habitat),
            diet           = coalesce(t.diet, sc.diet),
            activity       = coalesce(t.activity, sc.activity),
            migration      = coalesce(t.migration, sc.migration),
            vulnerability  = coalesce(t.vulnerability, sc.vulnerability),
            resilience     = coalesce(t.resilience, sc.resilience)
        FROM public._stg_pop_traits t
        WHERE lower(sc.sci_name) = t.sci_key;
    """)
    matched = cur.rowcount
    cur.execute("DROP TABLE IF EXISTS public._stg_pop_traits;")
    conn.commit()
    print(f"[DB] Matched & updated {matched:,} species in public.species_catalog!", flush=True)

    for sql in [
        "CREATE INDEX IF NOT EXISTS species_catalog_pop_idx ON public.species_catalog (pop_estimate ASC NULLS LAST) WHERE pop_estimate IS NOT NULL;",
        "CREATE INDEX IF NOT EXISTS species_catalog_pop_desc_idx ON public.species_catalog (pop_estimate DESC NULLS LAST) WHERE pop_estimate IS NOT NULL;",
        "CREATE INDEX IF NOT EXISTS species_catalog_activity_idx ON public.species_catalog (activity) WHERE activity IS NOT NULL;",
    ]:
        cur.execute(sql)
        conn.commit()

    cur.execute("""
        ANALYZE public.species_catalog;
        DO $$ BEGIN
          IF to_regclass('public.wildlife_stats_mv') IS NOT NULL THEN
            REFRESH MATERIALIZED VIEW public.wildlife_stats_mv;
          END IF;
          IF to_regclass('public.wildlife_spotlight_mv') IS NOT NULL THEN
            REFRESH MATERIALIZED VIEW public.wildlife_spotlight_mv;
          END IF;
        END $$;
    """)
    conn.commit()

    # Print verification summary & iconic spot checks
    cur.execute("""
        SELECT taxon_group,
               count(*) FILTER (WHERE pop_estimate IS NOT NULL) AS with_pop,
               count(*) FILTER (WHERE biomass_tonnes IS NOT NULL) AS with_biomass,
               count(*) FILTER (WHERE mass_g IS NOT NULL) AS with_mass,
               count(*) FILTER (WHERE length_cm IS NOT NULL) AS with_len,
               count(*) FILTER (WHERE depth_max_m IS NOT NULL) AS with_depth,
               count(*) FILTER (WHERE habitat IS NOT NULL) AS with_habitat,
               count(*) FILTER (WHERE diet IS NOT NULL) AS with_diet
        FROM public.species_catalog
        WHERE pop_estimate IS NOT NULL OR mass_g IS NOT NULL OR length_cm IS NOT NULL OR habitat IS NOT NULL
        GROUP BY taxon_group
        ORDER BY count(*) DESC;
    """)
    print("\n=== COVERAGE BY GROUP ===")
    for r in cur.fetchall():
        print(" ", r)

    cur.execute("""
        SELECT common_name, sci_name, pop_estimate, pop_source, biomass_tonnes, mass_g, length_cm, depth_max_m, habitat, diet
        FROM public.species_catalog
        WHERE lower(sci_name) IN (
          'panthera tigris', 'loxodonta africana', 'balaenoptera musculus',
          'carcharodon carcharias', 'haliaeetus leucocephalus', 'passer domesticus',
          'aptenodytes forsteri'
        )
        ORDER BY pop_estimate DESC NULLS LAST;
    """)
    print("\n=== ICONIC SPOT CHECKS ===")
    for r in cur.fetchall():
        print(" ", r)

    conn.close()


if __name__ == "__main__":
    main()
