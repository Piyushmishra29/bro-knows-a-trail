#!/usr/bin/env python3
"""
Global Wildlife Specs & 21-Country Park Catch-Up Enrichment Pipeline.
Zero large downloads — reuses local db/data/wildlife_global/ datasets + NASA POWER cache:
  Stage 1: NASA POWER 30-year climatology normals for all parks missing climate_monthly.
  Stage 2: Single 8-worker fork-COW scan of local observations.csv.gz to compute:
             - per-species monthly_obs[12], peak_months, lat_min/max, lon_min/max,
               climate_zone, hemisphere
             - park checklists, threatened counts & flagships for all unseeded parks
               (including the 21 newly added countries / 1,814 new parks)
           Plus extra English vernacular names from local iucn-latest.zip.
  Stage 3: Bulk CSV COPY into PostgreSQL, backfill English names, create fast
           family/climate/trigram indexes, and ANALYZE.
"""
import csv
import gc
import gzip
import io
import json
import math
import multiprocessing as mp
import os
import subprocess
import sys
import time
import urllib.request
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
CDIR = os.path.join(HERE, "data", "climate")
WDIR = os.path.join(HERE, "data", "wildlife_global")
os.makedirs(CDIR, exist_ok=True)
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-wildlife)"
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
MNAME = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

if HERE not in sys.path:
    sys.path.insert(0, HERE)
from import_global_wildlife import GLOBAL_FLAGSHIPS  # noqa: E402


# ---------- Stage 1: NASA POWER climate normals ----------
def fetch_climate_cell(cell):
    lat, lon = cell
    p = os.path.join(CDIR, f"p_{lat}_{lon}.json")
    if os.path.exists(p):
        try:
            return cell, json.load(open(p))
        except Exception:
            pass
    url = (
        f"https://power.larc.nasa.gov/api/temporal/climatology/point"
        f"?parameters=T2M_MAX,T2M_MIN,PRECTOTCORR&community=RE&longitude={lon}&latitude={lat}&format=JSON"
    )
    for att in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=25) as r:
                d = json.loads(r.read().decode("utf-8", "ignore"))
            if d and "properties" in d:
                parm = d["properties"]["parameter"]
                rec = {
                    "elev_m": float(d["geometry"]["coordinates"][2]),
                    "tmin": [round(float(parm["T2M_MIN"][m]), 1) for m in MONTHS],
                    "tmax": [round(float(parm["T2M_MAX"][m]), 1) for m in MONTHS],
                    "rain": [round(float(parm["PRECTOTCORR"][m]) * 30.4, 0) for m in MONTHS],
                }
                json.dump(rec, open(p, "w"))
                return cell, rec
        except Exception:
            time.sleep(1.5 * (att + 1))
    return cell, None


def best_window(clim):
    good = []
    for i, (tmin, tmax, rain) in enumerate(clim):
        sc = 0
        if 6 <= tmax <= 29:
            sc += 3
        elif 0 <= tmax <= 34:
            sc += 1
        elif tmax > 36 or tmax < -4:
            sc -= 2
        if rain <= 60:
            sc += 3
        elif rain <= 130:
            sc += 1
        elif rain >= 220:
            sc -= 3
        if tmin >= -5:
            sc += 1
        good.append((i, sc))
    ok = sorted({x[0] for x in good if x[1] >= 4})
    if not ok:
        ok = sorted(x[0] for x in sorted(good, key=lambda z: -z[1])[:3])
    ranges = []
    s = e = ok[0]
    for m in ok[1:]:
        if m == e + 1:
            e = m
        else:
            ranges.append((s, e))
            s = e = m
    ranges.append((s, e))
    bm = ", ".join(MNAME[a] if a == b else f"{MNAME[a]}-{MNAME[b]}" for a, b in ranges)
    btmin = min(clim[m][0] for m in ok)
    btmax = max(clim[m][1] for m in ok)
    wet_m = max(range(12), key=lambda i: clim[i][2])
    note = (
        f"Best dry-season viewing typically in {bm} ({btmin:.0f}–{btmax:.0f}°C). "
        f"Wettest around {MNAME[wet_m]} (~{clim[wet_m][2]:.0f} mm/mo). Source: NASA POWER 30-yr climatology."
    )
    return bm, note


def stage1_climate():
    t0 = time.time()
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()
    cur.execute("""
        SELECT id,
               round(st_y(st_centroid(st_envelope(geom)))::numeric, 0)::int,
               round(st_x(st_centroid(st_envelope(geom)))::numeric, 0)::int
        FROM public.parks
        WHERE climate_monthly IS NULL AND geom IS NOT NULL;
    """)
    rows = cur.fetchall()
    if not rows:
        print("[Stage 1] All parks already have climate_monthly!", flush=True)
        conn.close()
        return
    cells = sorted({(r[1], r[2]) for r in rows})
    print(f"[Stage 1] Enriching {len(rows):,} parks across {len(cells):,} 1° NASA POWER cells (20 threads)...", flush=True)
    cache = {}
    with ThreadPoolExecutor(20) as ex:
        for cell, rec in ex.map(fetch_climate_cell, cells):
            if rec:
                cache[cell] = rec
    ups = []
    for pid, clat, clon in rows:
        rec = cache.get((clat, clon))
        if not rec:
            continue
        clim = [[round(rec["tmin"][i], 1), round(rec["tmax"][i], 1), int(round(rec["rain"][i]))] for i in range(12)]
        bm, note = best_window(clim)
        ups.append((bm, note, json.dumps(clim), pid))
    if ups:
        cur.executemany(
            "UPDATE public.parks SET best_months=%s, best_time_note=%s, climate_monthly=%s::jsonb WHERE id=%s",
            ups,
        )
        conn.commit()
    conn.close()
    print(f"[Stage 1] DONE in {time.time()-t0:.1f}s: enriched {len(ups):,}/{len(rows):,} parks ({len(cache):,}/{len(cells):,} cells)", flush=True)


# ---------- Stage 2: IUCN English names + 8-worker observations scan ----------
def load_iucn_english_names():
    t0 = time.time()
    path = os.path.join(WDIR, "iucn-latest.zip")
    names_by_id = {}  # tid_str -> (is_pref, eng_name)
    sci_to_eng = {}
    with zipfile.ZipFile(path, "r") as zf:
        with zf.open("vernacularname.txt", "r") as bf:
            for raw in bf:
                row = raw.decode("utf-8", errors="ignore").rstrip("\r\n").split("\t")
                if len(row) < 3:
                    continue
                if row[1].strip().lower() != "eng":
                    continue
                nm = row[2].strip()
                if not nm:
                    continue
                pref = 1 if (len(row) >= 4 and row[3].strip().lower() == "true") else 0
                prev = names_by_id.get(row[0].strip())
                if prev is None or pref > prev[0]:
                    names_by_id[row[0].strip()] = (pref, nm)

        with zf.open("taxon.txt", "r") as bf:
            for raw in bf:
                row = raw.decode("utf-8", errors="ignore").rstrip("\r\n").split("\t")
                if len(row) < 9:
                    continue
                hit = names_by_id.get(row[0].strip())
                if not hit:
                    continue
                g = row[7].strip()
                sp = row[8].strip()
                if g and sp:
                    sci = f"{g} {sp}".lower()
                else:
                    pts = row[1].strip().split()
                    sci = f"{pts[0]} {pts[1]}".lower() if len(pts) >= 2 else ""
                if not sci:
                    continue
                prev = sci_to_eng.get(sci)
                if prev is None or hit[0] > prev[0]:
                    sci_to_eng[sci] = hit
    out = {k: v[1] for k, v in sci_to_eng.items()}
    print(f"[IUCN Names] Loaded {len(out):,} English vernacular names ({time.time()-t0:.1f}s)", flush=True)
    return out


def load_rollup():
    t0 = time.time()
    species_tids = set()
    infras = []
    p = subprocess.Popen(["pigz", "-dc", os.path.join(WDIR, "taxa.csv.gz")], stdout=subprocess.PIPE, bufsize=4 * 1024 * 1024)
    try:
        header = p.stdout.readline().decode("utf-8", "ignore").rstrip("\n").split("\t")
        idx = {c: i for i, c in enumerate(header)}
        i_tid, i_anc, i_rl, i_rk = idx["taxon_id"], idx["ancestry"], idx["rank_level"], idx["rank"]
        for raw in p.stdout:
            parts = raw.decode("utf-8", "ignore").rstrip("\n").split("\t")
            if len(parts) < 5:
                continue
            try:
                tid = int(parts[i_tid])
                rl = float(parts[i_rl]) if parts[i_rl] else 999.0
            except ValueError:
                continue
            if parts[i_rk] == "species" or rl == 10.0:
                species_tids.add(tid)
            elif rl < 10.0 and parts[i_anc]:
                infras.append((tid, parts[i_anc]))
    finally:
        p.wait()
    rollup = {tid: tid for tid in species_tids}
    for tid, anc in infras:
        for a_s in reversed(anc.split("/")):
            try:
                a_id = int(a_s)
            except ValueError:
                continue
            if a_id in species_tids:
                rollup[tid] = a_id
                break
    print(f"[Rollup] {len(species_tids):,} species, {len(rollup):,} rollup entries ({time.time()-t0:.1f}s)", flush=True)
    return rollup


def load_unseeded_park_grid():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()
    cur.execute("""
        SELECT id,
               st_ymin(st_envelope(geom)), st_xmin(st_envelope(geom)),
               st_ymax(st_envelope(geom)), st_xmax(st_envelope(geom)),
               st_y(st_centroid(st_envelope(geom))), st_x(st_centroid(st_envelope(geom)))
        FROM public.parks
        WHERE geom IS NOT NULL AND coalesce(species_count, 0) = 0;
    """)
    rows = cur.fetchall()
    conn.close()
    park_grid = defaultdict(list)
    for pid, y1, x1, y2, x2, cy, cx in rows:
        swlat = max(cy - 0.50, min(cy - 0.03, y1))
        nelat = min(cy + 0.50, max(cy + 0.03, y2))
        swlng = max(cx - 0.50, min(cx - 0.03, x1))
        nelng = min(cx + 0.50, max(cx + 0.03, x2))
        tup = (pid, swlat, swlng, nelat, nelng)
        for ilat in range(math.floor(swlat * 2), math.floor(nelat * 2) + 1):
            for ilon in range(math.floor(swlng * 2), math.floor(nelng * 2) + 1):
                park_grid[(ilat, ilon)].append(tup)
    print(f"[Parks Grid] {len(rows):,} unseeded parks indexed into {len(park_grid):,} 0.5° cells", flush=True)
    return dict(park_grid), len(rows)


def format_peak_months(monthly):
    tot = sum(monthly)
    if tot < 3:
        return None
    mx = max(monthly)
    if mx <= 0:
        return None
    thresh = mx * 0.65
    peaks = [i for i, v in enumerate(monthly) if v > 0 and v >= thresh]
    if not peaks:
        return None
    if len(peaks) >= 9:
        return "Year-round"
    # Build contiguous ranges
    ranges = []
    s = e = peaks[0]
    for m in peaks[1:]:
        if m == e + 1:
            e = m
        else:
            ranges.append((s, e))
            s = e = m
    ranges.append((s, e))
    # Handle Dec->Jan wraparound cleanly
    if len(ranges) >= 2 and ranges[0][0] == 0 and ranges[-1][1] == 11:
        ranges = [(ranges[-1][0], ranges[0][1])] + ranges[1:-1]
    return ", ".join(MNAME[a] if a == b else f"{MNAME[a]}–{MNAME[b]}" for a, b in ranges)


_G_ROLLUP = None
_G_PGRID = None


def _worker(in_q, out_q):
    gc.disable()
    rollup = _G_ROLLUP
    pgrid = _G_PGRID
    get_ru = rollup.get
    get_pg = pgrid.get
    mfloor = math.floor

    # sp_tid -> [m0..m11, lat_min, lat_max, lon_min, lon_max, sum_abs_lat, n_lat, n_north, n_south]
    stats = {}
    p_obs = {}
    get_pr = p_obs.get
    n_lines = 0
    n_kept = 0

    while True:
        chunk = in_q.get()
        if chunk is None:
            break
        for line in chunk.splitlines():
            n_lines += 1
            parts = line.split(b"\t")
            if len(parts) < 8 or parts[6] != b"research":
                continue
            tid_b = parts[5]
            if not tid_b:
                continue
            try:
                sp_tid = get_ru(int(tid_b))
            except ValueError:
                continue
            if sp_tid is None:
                continue
            lat_b = parts[2]
            lon_b = parts[3]
            if not lat_b or not lon_b:
                continue
            try:
                lat = float(lat_b)
                lon = float(lon_b)
            except ValueError:
                continue
            n_kept += 1

            # Month index from YYYY-MM-DD
            m_idx = -1
            dt_b = parts[7]
            if len(dt_b) >= 7 and dt_b[4] == 45:
                try:
                    m = int(dt_b[5:7])
                    if 1 <= m <= 12:
                        m_idx = m - 1
                except ValueError:
                    pass

            rec = stats.get(sp_tid)
            if rec is None:
                rec = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, lat, lat, lon, lon, abs(lat), 1, 1 if lat >= 0 else 0, 1 if lat < 0 else 0]
                stats[sp_tid] = rec
            else:
                if lat < rec[12]:
                    rec[12] = lat
                if lat > rec[13]:
                    rec[13] = lat
                if lon < rec[14]:
                    rec[14] = lon
                if lon > rec[15]:
                    rec[15] = lon
                rec[16] += abs(lat)
                rec[17] += 1
                if lat >= 0:
                    rec[18] += 1
                else:
                    rec[19] += 1
            if m_idx >= 0:
                rec[m_idx] += 1

            pcands = get_pg((mfloor(lat * 2.0), mfloor(lon * 2.0)))
            if pcands:
                for pid, y1, x1, y2, x2 in pcands:
                    if y1 <= lat <= y2 and x1 <= lon <= x2:
                        pk = (pid << 24) | sp_tid
                        p_obs[pk] = get_pr(pk, 0) + 1

    out_q.put((n_lines, n_kept, stats, p_obs))


def stage2_scan(rollup, park_grid, workers=8):
    global _G_ROLLUP, _G_PGRID
    _G_ROLLUP = rollup
    _G_PGRID = park_grid
    path = os.path.join(WDIR, "observations.csv.gz")
    print(f"[Stage 2] Streaming observations.csv.gz across {workers} fork-COW workers for species specs + unseeded parks...", flush=True)
    t0 = time.time()

    ctx = mp.get_context("fork")
    in_q = ctx.Queue(maxsize=32)
    out_q = ctx.Queue()
    procs = [ctx.Process(target=_worker, args=(in_q, out_q)) for _ in range(workers)]
    for pr in procs:
        pr.start()

    p = subprocess.Popen(["pigz", "-dc", path], stdout=subprocess.PIPE, bufsize=4 * 1024 * 1024)
    p.stdout.readline()  # header
    leftover = b""
    fed_lines = 0
    last_log = 0.0
    try:
        while True:
            buf = p.stdout.read(4 * 1024 * 1024)
            if not buf:
                if leftover:
                    in_q.put(leftover)
                    fed_lines += leftover.count(b"\n") + 1
                break
            data = leftover + buf
            nl = data.rfind(b"\n")
            if nl == -1:
                leftover = data
                continue
            chunk = data[:nl]
            leftover = data[nl + 1:]
            fed_lines += chunk.count(b"\n") + 1
            in_q.put(chunk)
            now = time.time()
            if now - last_log >= 15.0:
                last_log = now
                dt = max(0.5, now - t0)
                print(f"  [scan] fed {fed_lines:,} lines · {fed_lines/dt:,.0f} lines/s", flush=True)
    finally:
        p.wait()
        for _ in range(workers):
            in_q.put(None)

    print("  [scan] Merging worker dicts...", flush=True)
    merged_stats = {}
    merged_pobs = {}
    tot_lines = tot_kept = 0
    for _ in range(workers):
        nl, nk, st, po = out_q.get()
        tot_lines += nl
        tot_kept += nk
        for tid, rec in st.items():
            cur = merged_stats.get(tid)
            if cur is None:
                merged_stats[tid] = rec
            else:
                for i in range(12):
                    cur[i] += rec[i]
                if rec[12] < cur[12]:
                    cur[12] = rec[12]
                if rec[13] > cur[13]:
                    cur[13] = rec[13]
                if rec[14] < cur[14]:
                    cur[14] = rec[14]
                if rec[15] > cur[15]:
                    cur[15] = rec[15]
                cur[16] += rec[16]
                cur[17] += rec[17]
                cur[18] += rec[18]
                cur[19] += rec[19]
        for k, v in po.items():
            merged_pobs[k] = merged_pobs.get(k, 0) + v
        del st, po
    for pr in procs:
        pr.join()
    gc.collect()
    print(
        f"[Stage 2] DONE in {time.time()-t0:.1f}s: lines={tot_lines:,}, kept={tot_kept:,}, "
        f"species_specs={len(merged_stats):,}, new_park_pairs={len(merged_pobs):,}",
        flush=True,
    )
    return merged_stats, merged_pobs


def stage3_load(merged_stats, merged_pobs, iucn_eng):
    t0 = time.time()
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()
    cur.execute("SET work_mem = '256MB'; SET maintenance_work_mem = '1GB'; SET synchronous_commit = off;")

    # 1) Load species specs via CSV COPY
    print(f"[Stage 3.1] Loading {len(merged_stats):,} species specs into public.species_catalog...", flush=True)
    cur.execute("""
        DROP TABLE IF EXISTS public._stg_sp_specs;
        CREATE UNLOGGED TABLE public._stg_sp_specs (
          taxon_id int,
          monthly_obs int[],
          peak_months text,
          lat_min real,
          lat_max real,
          lon_min real,
          lon_max real,
          climate_zone text,
          hemisphere text
        );
    """)
    buf = io.StringIO()
    cw = csv.writer(buf)
    copy_sql = "COPY public._stg_sp_specs (taxon_id, monthly_obs, peak_months, lat_min, lat_max, lon_min, lon_max, climate_zone, hemisphere) FROM STDIN WITH (FORMAT csv)"
    n = 0
    for tid, rec in merged_stats.items():
        monthly = rec[:12]
        lat_min, lat_max, lon_min, lon_max = rec[12], rec[13], rec[14], rec[15]
        sum_abs_lat, n_lat, n_north, n_south = rec[16], rec[17], rec[18], rec[19]
        peak = format_peak_months(monthly) or ""
        if lat_max - lat_min >= 50.0:
            cz = "Widespread"
        else:
            mean_abs = sum_abs_lat / max(1, n_lat)
            if mean_abs < 23.5:
                cz = "Tropical"
            elif mean_abs < 35.0:
                cz = "Subtropical"
            elif mean_abs < 55.0:
                cz = "Temperate"
            elif mean_abs < 66.5:
                cz = "Subarctic / Alpine"
            else:
                cz = "Polar"
        if n_north > 0 and n_south > 0 and (min(n_north, n_south) / (n_north + n_south)) >= 0.15:
            hemi = "Both Hemispheres"
        elif n_north >= n_south:
            hemi = "Northern"
        else:
            hemi = "Southern"
        m_arr = "{" + ",".join(str(x) for x in monthly) + "}"
        cw.writerow([tid, m_arr, peak, round(lat_min, 2), round(lat_max, 2), round(lon_min, 2), round(lon_max, 2), cz, hemi])
        n += 1
        if n % 50000 == 0:
            buf.seek(0)
            cur.copy_expert(copy_sql, buf)
            buf.seek(0)
            buf.truncate(0)
    if buf.tell() > 0:
        buf.seek(0)
        cur.copy_expert(copy_sql, buf)
    conn.commit()

    cur.execute("""
        UPDATE public.species_catalog sc
        SET monthly_obs = s.monthly_obs,
            peak_months = nullif(s.peak_months, ''),
            lat_min = s.lat_min,
            lat_max = s.lat_max,
            lon_min = s.lon_min,
            lon_max = s.lon_max,
            climate_zone = s.climate_zone,
            hemisphere = s.hemisphere
        FROM public._stg_sp_specs s
        WHERE sc.taxon_id = s.taxon_id;
    """)
    u_specs = cur.rowcount
    cur.execute("DROP TABLE IF EXISTS public._stg_sp_specs;")
    conn.commit()
    print(f"  Updated specs on {u_specs:,} species", flush=True)

    # 2) Backfill missing English common names from IUCN
    print("[Stage 3.2] Backfilling missing English common names from IUCN...", flush=True)
    cur.execute("SELECT taxon_id, lower(sci_name) FROM public.species_catalog WHERE common_name = sci_name;")
    missing_en = cur.fetchall()
    en_ups = []
    for tid, lsci in missing_en:
        eng = iucn_eng.get(lsci)
        if not eng:
            pts = lsci.split()
            if len(pts) >= 2:
                eng = iucn_eng.get(f"{pts[0]} {pts[1]}")
        if eng and eng.lower() != lsci:
            en_ups.append((tid, eng))
    if en_ups:
        cur.execute("DROP TABLE IF EXISTS public._stg_en_names; CREATE UNLOGGED TABLE public._stg_en_names (taxon_id int, common_name text);")
        buf = io.StringIO()
        cw = csv.writer(buf)
        for row in en_ups:
            cw.writerow(row)
        buf.seek(0)
        cur.copy_expert("COPY public._stg_en_names (taxon_id, common_name) FROM STDIN WITH (FORMAT csv)", buf)
        cur.execute("""
            UPDATE public.species_catalog sc
            SET common_name = e.common_name
            FROM public._stg_en_names e
            WHERE sc.taxon_id = e.taxon_id AND sc.common_name = sc.sci_name;
        """)
        u_en = cur.rowcount
        cur.execute("""
            UPDATE public.region_species rs
            SET common_name = e.common_name
            FROM public._stg_en_names e
            WHERE rs.taxon_id = e.taxon_id AND rs.common_name = rs.sci_name;
        """)
        cur.execute("DROP TABLE IF EXISTS public._stg_en_names;")
        conn.commit()
        print(f"  Backfilled {u_en:,} English common names from IUCN!", flush=True)
    else:
        print("  No new English names matched.", flush=True)

    # 3) Insert newly matched park_species & update newly added parks
    if merged_pobs:
        print(f"[Stage 3.3] Loading checklists for newly added parks ({len(merged_pobs):,} raw pairs)...", flush=True)
        cur.execute("SELECT taxon_id, common_name, sci_name, taxon_group, iucn_status, coalesce(iucn_rank, 4), coalesce(local_photo, orig_photo_url), photo_attr, inat_url FROM public.species_catalog;")
        sp_meta = {r[0]: r[1:] for r in cur.fetchall()}

        sci_to_flag = {}
        for label, scis in GLOBAL_FLAGSHIPS:
            for s in scis:
                sci_to_flag[s] = label

        mask = (1 << 24) - 1
        park_lists = defaultdict(list)
        for packed, cnt in merged_pobs.items():
            pid = packed >> 24
            tid = packed & mask
            meta = sp_meta.get(tid)
            if not meta:
                continue
            park_lists[pid].append((tid, cnt, meta[4], meta[2]))

        cur.execute("""
            DROP TABLE IF EXISTS public._stg_new_ps;
            DROP TABLE IF EXISTS public._stg_new_pu;
            CREATE UNLOGGED TABLE public._stg_new_ps (
              park_id int, taxon_id int, common_name text, sci_name text,
              taxon_group text, iucn_status text, obs_count int,
              photo_url text, photo_attr text, inat_url text
            );
            CREATE UNLOGGED TABLE public._stg_new_pu (
              park_id int, species_count int, threatened_count int,
              flags text, photo_url text, photo_attr text
            );
        """)
        bps = io.StringIO()
        bpu = io.StringIO()
        wps = csv.writer(bps)
        wpu = csv.writer(bpu)
        ps_cnt = 0
        pk_cnt = 0
        for pid, items in park_lists.items():
            sp_count = len(items)
            thr_count = sum(1 for x in items if x[2] < 4)
            flags = set()
            for tid, cnt, irank, grp in items:
                fl = sci_to_flag.get(sp_meta[tid][1].lower())
                if fl:
                    flags.add(fl)
            thr = sorted([x for x in items if x[2] < 4], key=lambda z: (z[2], -z[1]))
            picked = thr[:100]
            picked_ids = {x[0] for x in picked}
            by_grp = defaultdict(list)
            for x in items:
                if x[0] not in picked_ids:
                    by_grp[x[3]].append(x)
            for g in by_grp:
                by_grp[g].sort(key=lambda z: -z[1])
            ri = 0
            while len(picked) < 200:
                added = False
                for g in sorted(by_grp.keys()):
                    lst = by_grp[g]
                    if ri < len(lst):
                        picked.append(lst[ri])
                        added = True
                        if len(picked) >= 200:
                            break
                if not added:
                    break
                ri += 1

            best_ph = ("", "")
            best_pri = (2, 0)
            for tid, cnt, irank, grp in picked:
                common, sci, grp, iucn, ir, ph_url, ph_attr, inat_url = sp_meta[tid]
                wps.writerow([pid, tid, common, sci, grp, iucn or "", cnt, ph_url or "", ph_attr or "", inat_url or ""])
                ps_cnt += 1
                if ph_url:
                    pri = (0 if grp in ("Animals", "Birds", "Fish", "Reptiles") else 1, -cnt)
                    if pri < best_pri:
                        best_pri = pri
                        best_ph = (ph_url, ph_attr or "")
            wpu.writerow([pid, sp_count, thr_count, "|".join(sorted(flags)), best_ph[0], best_ph[1]])
            pk_cnt += 1

        bps.seek(0)
        cur.copy_expert("COPY public._stg_new_ps FROM STDIN WITH (FORMAT csv)", bps)
        bpu.seek(0)
        cur.copy_expert("COPY public._stg_new_pu FROM STDIN WITH (FORMAT csv)", bpu)

        cur.execute("""
            INSERT INTO public.park_species (
              park_id, taxon_id, common_name, sci_name, taxon_group,
              iucn_status, obs_count, photo_url, photo_attr, inat_url
            )
            SELECT park_id, taxon_id, common_name, sci_name, taxon_group,
                   nullif(iucn_status,''), obs_count, nullif(photo_url,''), nullif(photo_attr,''), inat_url
            FROM public._stg_new_ps
            ON CONFLICT (park_id, taxon_id) DO NOTHING;
        """)
        cur.execute("""
            UPDATE public.parks p
            SET species_count = u.species_count,
                threatened_count = u.threatened_count,
                flagship = CASE
                  WHEN coalesce(u.flags,'') = '' THEN coalesce(p.flagship, '{}'::text[])
                  ELSE (SELECT array_agg(DISTINCT x ORDER BY x) FROM unnest(coalesce(p.flagship,'{}'::text[]) || string_to_array(u.flags, '|')) x WHERE x <> '')
                END,
                photo_url = coalesce(p.photo_url, nullif(u.photo_url,'')),
                photo_attr = CASE WHEN p.photo_url IS NULL AND nullif(u.photo_url,'') IS NOT NULL THEN nullif(u.photo_attr,'') ELSE p.photo_attr END
            FROM public._stg_new_pu u
            WHERE p.id = u.park_id;
        """)
        cur.execute("UPDATE public.park_species SET photo_url=null WHERE photo_url IS NOT NULL AND NOT public.wl_free(photo_attr);")
        cur.execute("UPDATE public.parks SET photo_url=null, photo_attr=null WHERE photo_url IS NOT NULL AND NOT public.wl_free(photo_attr);")
        cur.execute("DROP TABLE IF EXISTS public._stg_new_ps; DROP TABLE IF EXISTS public._stg_new_pu;")
        conn.commit()
        print(f"  Populated {pk_cnt:,} newly added parks ({ps_cnt:,} park_species rows)!", flush=True)

    # 4) Build fast spec/family/climate indexes
    print("[Stage 3.4] Building family, climate & order indexes...", flush=True)
    for sql in [
        "CREATE INDEX IF NOT EXISTS species_catalog_family_idx ON public.species_catalog (family, iucn_rank, total_obs DESC) WHERE family IS NOT NULL;",
        "CREATE INDEX IF NOT EXISTS species_catalog_climate_idx ON public.species_catalog (climate_zone, taxon_group, iucn_rank, total_obs DESC) WHERE climate_zone IS NOT NULL;",
        "CREATE INDEX IF NOT EXISTS species_catalog_family_trgm_idx ON public.species_catalog USING gin (family gin_trgm_ops);",
        "CREATE INDEX IF NOT EXISTS species_catalog_order_trgm_idx ON public.species_catalog USING gin (taxon_order gin_trgm_ops);",
    ]:
        t1 = time.time()
        cur.execute(sql)
        conn.commit()
        print(f"    idx ok ({time.time()-t1:.1f}s): {sql.split('ON')[0].strip()}", flush=True)

    cur.execute("ANALYZE public.species_catalog; ANALYZE public.parks; ANALYZE public.park_species;")
    conn.commit()
    conn.close()
    print(f"[Stage 3] COMPLETE in {time.time()-t0:.1f}s!", flush=True)


def main():
    t0 = time.time()
    stage1_climate()
    iucn_eng = load_iucn_english_names()
    rollup = load_rollup()
    park_grid, n_unseeded = load_unseeded_park_grid()
    merged_stats, merged_pobs = stage2_scan(rollup, park_grid, workers=8)
    del rollup, park_grid
    gc.collect()
    stage3_load(merged_stats, merged_pobs, iucn_eng)
    print(f"=== GLOBAL WILDLIFE SPECS & 21-COUNTRY CATCH-UP DONE in {time.time()-t0:.0f}s ===", flush=True)


if __name__ == "__main__":
    main()
