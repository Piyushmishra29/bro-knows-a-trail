#!/usr/bin/env python3
"""
Track 4: Global Protected Designations (Ramsar + UNESCO WHC + UNESCO MAB)
         & Unseeded Parks Catch-Up (NASA POWER climate + iNaturalist observations).

Exclusive DB targets:
  - public.protected_designations
  - public.parks (climate_monthly, best_months, species_count, threatened_count, flagship)
  - public.park_species

Cache dir: db/data/wildlife_global/designations/
Reuses (read-only):
  - db/data/climate/p_{lat}_{lon}.json (NASA POWER 1° climatology cache)
  - db/data/wildlife_global/taxa.csv.gz
  - db/data/wildlife_global/observations.csv.gz
  - GLOBAL_FLAGSHIPS from db/import_global_wildlife.py
"""
import argparse
import ast
import csv
import gc
import html
import io
import json
import math
import multiprocessing as mp
import os
import re
import subprocess
import sys
import time
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import psycopg2
from psycopg2.extras import execute_values

HERE = os.path.dirname(os.path.abspath(__file__))
DDIR = os.path.join(HERE, "data", "wildlife_global", "designations")
WDIR = os.path.join(HERE, "data", "wildlife_global")
CDIR = os.path.join(HERE, "data", "climate")
os.makedirs(DDIR, exist_ok=True)
os.makedirs(CDIR, exist_ok=True)

PW = dict(
    l.strip().split("=", 1)
    for l in open(os.path.join(HERE, ".env"))
    if "=" in l and not l.strip().startswith("#")
)["POSTGRES_PASSWORD"]

UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-wildlife)"
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
MNAME = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

WL_FREE_RE = re.compile(
    r"CC[ -]?BY|CC0|some rights reserved|no rights reserved|public domain|no known copyright",
    re.I,
)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")

RAMSAR_WFS_URL = (
    "https://rsis.ramsar.org/geoserver/wfs"
    "?service=WFS&version=1.0.0&request=GetFeature"
    "&typeName=ramsar_sdi:features_centroid_published"
    "&outputFormat=application/json"
)
UNESCO_WHC_URL = "https://data.unesco.org/api/explore/v2.1/catalog/datasets/whc001/exports/json"
UNESCO_MAB_URL = "https://data.unesco.org/api/explore/v2.1/catalog/datasets/mab001/exports/json"

if HERE not in sys.path:
    sys.path.insert(0, HERE)
from import_global_wildlife import GLOBAL_FLAGSHIPS  # noqa: E402


def db_connect():
    return psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)


def wait_for_no_dump(conn, label="bulk write"):
    cur = conn.cursor()
    while True:
        cur.execute(
            """
            SELECT pid, left(query, 80)
            FROM pg_stat_activity
            WHERE pid <> pg_backend_pid()
              AND state = 'active'
              AND (query ILIKE '%pg_dump%' OR query ILIKE '%COPY%TO STDOUT%');
            """
        )
        rows = cur.fetchall()
        if not rows:
            cur.close()
            return
        print(f"  [wait] Active dump/COPY detected before {label}: {rows} — waiting 5s...", flush=True)
        time.sleep(5)


def clean_text(s, max_len=1200):
    if not s:
        return None
    txt = html.unescape(str(s))
    txt = TAG_RE.sub(" ", txt)
    txt = WS_RE.sub(" ", txt).strip()
    if not txt:
        return None
    if len(txt) > max_len:
        txt = txt[: max_len - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return txt


def safe_float(v):
    if v is None or v == "":
        return None
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (ValueError, TypeError):
        return None


def safe_year(v):
    if v is None:
        return None
    m = re.search(r"\b(19\d{2}|20\d{2})\b", str(v))
    return int(m.group(1)) if m else None


def safe_parse_obj(v):
    if isinstance(v, (dict, list)):
        return v
    if not v or not isinstance(v, str):
        return None
    s = v.strip()
    if not s:
        return None
    try:
        return json.loads(s)
    except Exception:
        pass
    try:
        return ast.literal_eval(s)
    except Exception:
        return None


def valid_latlon(lat, lon):
    if lat is None or lon is None:
        return False
    return -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0


def download_cached(url, out_path, min_bytes=1024):
    if os.path.exists(out_path) and os.path.getsize(out_path) >= min_bytes:
        print(f"  [cache] Using {os.path.basename(out_path)} ({os.path.getsize(out_path):,} bytes)", flush=True)
        return out_path
    print(f"  [fetch] {url}", flush=True)
    tmp_path = out_path + ".part"
    for att in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90) as r, open(tmp_path, "wb") as f:
                while True:
                    buf = r.read(1024 * 1024)
                    if not buf:
                        break
                    f.write(buf)
            sz = os.path.getsize(tmp_path)
            if sz < min_bytes:
                raise RuntimeError(f"Download too small: {sz} bytes")
            os.replace(tmp_path, out_path)
            print(f"  [saved] {os.path.basename(out_path)} ({sz:,} bytes)", flush=True)
            return out_path
        except Exception as e:
            print(f"  [retry {att+1}/3] {e}", flush=True)
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            time.sleep(2 * (att + 1))
    raise RuntimeError(f"Failed to download {url}")


# ---------- Part A: Protected Designations ----------
def parse_ramsar(path):
    data = json.load(open(path, "r", encoding="utf-8"))
    feats = data.get("features", [])
    by_id = {}
    for ft in feats:
        props = ft.get("properties") or {}
        geom = ft.get("geometry") or {}
        rid = props.get("ramsarid")
        name = clean_text(props.get("officialname"), 400)
        if rid is None or not name:
            continue
        ext_id = str(rid).strip()
        lat = lon = None
        if geom.get("type") == "Point" and isinstance(geom.get("coordinates"), list) and len(geom["coordinates"]) >= 2:
            lon = safe_float(geom["coordinates"][0])
            lat = safe_float(geom["coordinates"][1])
        if not valid_latlon(lat, lon):
            lat = lon = None
        country = clean_text(props.get("country_en"), 200)
        area_ha = safe_float(props.get("area_off"))
        if area_ha is not None and area_ha <= 0:
            area_ha = None
        parts = ["Ramsar Wetland of International Importance"]
        if country:
            parts.append(country)
        if area_ha is not None:
            parts.append(f"{area_ha:,.0f} ha")
        desc = " · ".join(parts) + "."
        url = f"https://rsis.ramsar.org/ris/{ext_id}"
        rec = (
            "ramsar",
            ext_id,
            name,
            country,
            None,
            area_ha,
            None,
            lat,
            lon,
            None,
            desc,
            url,
        )
        prev = by_id.get(ext_id)
        if prev is None:
            by_id[ext_id] = rec
        else:
            # Prefer record with valid coords and larger area
            prev_score = (1 if prev[7] is not None else 0, prev[5] or 0.0)
            cur_score = (1 if lat is not None else 0, area_ha or 0.0)
            if cur_score > prev_score:
                by_id[ext_id] = rec
    rows = list(by_id.values())
    print(f"  [parse] ramsar: {len(rows):,} unique sites (from {len(feats):,} features)", flush=True)
    return rows


def _extract_lonlat_from_geojson(obj):
    if not isinstance(obj, dict):
        return None, None
    geom = obj.get("geometry") if obj.get("type") == "Feature" else obj
    if not isinstance(geom, dict):
        return None, None
    gtype = geom.get("type")
    coords = geom.get("coordinates")
    if gtype == "Point" and isinstance(coords, list) and len(coords) >= 2:
        lon, lat = safe_float(coords[0]), safe_float(coords[1])
        return (lat, lon) if valid_latlon(lat, lon) else (None, None)
    if gtype == "MultiPoint" and isinstance(coords, list) and coords:
        pts = [(safe_float(p[1]), safe_float(p[0])) for p in coords if isinstance(p, list) and len(p) >= 2]
        pts = [(la, lo) for la, lo in pts if valid_latlon(la, lo)]
        if pts:
            return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    return None, None


def parse_unesco_whc(path):
    data = json.load(open(path, "r", encoding="utf-8"))
    by_id = {}
    cats = defaultdict(int)
    for row in data:
        cat = (row.get("category") or "").strip()
        cats[cat] += 1
        if cat.lower() not in ("natural", "mixed"):
            continue
        ext_id = str(row.get("id_no") or "").strip()
        name = clean_text(row.get("name_en"), 400)
        if not ext_id or not name:
            continue
        states = safe_parse_obj(row.get("states_names"))
        if isinstance(states, list):
            country = clean_text(", ".join(str(x).strip() for x in states if x), 300)
        else:
            country = clean_text(row.get("states_names"), 300)
        region = clean_text(row.get("region"), 160)
        area_ha = safe_float(row.get("area_hectares"))
        if area_ha is not None and area_ha <= 0:
            area_ha = None
        year = safe_year(row.get("date_inscribed"))
        lat = lon = None
        gp = safe_parse_obj(row.get("geo_point_2d"))
        if isinstance(gp, dict):
            la, lo = safe_float(gp.get("lat")), safe_float(gp.get("lon"))
            if valid_latlon(la, lo):
                lat, lon = la, lo
        if lat is None:
            cj = safe_parse_obj(row.get("coordinates"))
            lat, lon = _extract_lonlat_from_geojson(cj)
        crit_txt = clean_text(row.get("criteria_txt"), 200)
        criteria = f"{cat} {crit_txt}".strip() if crit_txt else cat
        desc = clean_text(row.get("short_description_en") or row.get("description_en"), 1200)
        url = f"https://whc.unesco.org/en/list/{ext_id}"
        by_id[ext_id] = (
            "unesco_wh",
            ext_id,
            name,
            country,
            region,
            area_ha,
            year,
            lat,
            lon,
            criteria,
            desc,
            url,
        )
    rows = list(by_id.values())
    print(f"  [parse] unesco_wh: {len(rows):,} Natural/Mixed sites (categories seen: {dict(cats)})", flush=True)
    return rows


def parse_unesco_mab(path):
    data = json.load(open(path, "r", encoding="utf-8"))
    by_id = {}
    skipped_withdrawn = 0
    for row in data:
        wd = str(row.get("withdrawal") or "0").strip().lower()
        if wd not in ("", "0", "false", "none", "no"):
            skipped_withdrawn += 1
            continue
        ext_id = str(row.get("mab_id") or row.get("uuid") or "").strip()
        name = clean_text(row.get("title_en"), 400)
        if not ext_id or not name:
            continue
        country = clean_text(row.get("country_title_en"), 300)
        region = clean_text(row.get("regional_group"), 160)
        area_ha = safe_float(row.get("area_total"))
        if area_ha is not None and area_ha <= 0:
            area_ha = None
        year = safe_year(row.get("nomination")) or safe_year(row.get("date"))
        lat = lon = None
        coords = safe_parse_obj(row.get("coordinates"))
        if isinstance(coords, dict):
            la, lo = safe_float(coords.get("lat")), safe_float(coords.get("lon"))
            if valid_latlon(la, lo):
                lat, lon = la, lo
        crit_parts = []
        rnet = clean_text(row.get("regional_network"), 200)
        if rnet:
            crit_parts.append(rnet)
        if str(row.get("tbr") or "").strip().lower() == "true":
            crit_parts.append("Transboundary")
        criteria = " · ".join(crit_parts) if crit_parts else None
        desc = clean_text(row.get("introduction_en") or row.get("ecological_characteristics_en"), 1200)
        url = clean_text(row.get("url"), 500)
        by_id[ext_id] = (
            "unesco_mab",
            ext_id,
            name,
            country,
            region,
            area_ha,
            year,
            lat,
            lon,
            criteria,
            desc,
            url,
        )
    rows = list(by_id.values())
    print(f"  [parse] unesco_mab: {len(rows):,} active biosphere reserves (skipped withdrawn: {skipped_withdrawn})", flush=True)
    return rows


def part_a_designations():
    t0 = time.time()
    print("=== PART A: Global Protected Designations ===", flush=True)
    ramsar_path = download_cached(RAMSAR_WFS_URL, os.path.join(DDIR, "ramsar_centroids_published.geojson"), min_bytes=100_000)
    whc_path = download_cached(UNESCO_WHC_URL, os.path.join(DDIR, "unesco_whc001.json"), min_bytes=100_000)
    mab_path = download_cached(UNESCO_MAB_URL, os.path.join(DDIR, "unesco_mab001.json"), min_bytes=100_000)

    all_rows = []
    all_rows.extend(parse_ramsar(ramsar_path))
    all_rows.extend(parse_unesco_whc(whc_path))
    all_rows.extend(parse_unesco_mab(mab_path))

    conn = db_connect()
    wait_for_no_dump(conn, "Part A upsert")
    cur = conn.cursor()

    upsert_sql = """
        INSERT INTO public.protected_designations (
            source, external_id, name, country, region, area_ha,
            designated_year, lat, lon, criteria, description, url
        ) VALUES %s
        ON CONFLICT (source, external_id) DO UPDATE SET
            name = EXCLUDED.name,
            country = EXCLUDED.country,
            region = COALESCE(EXCLUDED.region, public.protected_designations.region),
            area_ha = COALESCE(EXCLUDED.area_ha, public.protected_designations.area_ha),
            designated_year = COALESCE(EXCLUDED.designated_year, public.protected_designations.designated_year),
            lat = COALESCE(EXCLUDED.lat, public.protected_designations.lat),
            lon = COALESCE(EXCLUDED.lon, public.protected_designations.lon),
            criteria = COALESCE(EXCLUDED.criteria, public.protected_designations.criteria),
            description = COALESCE(EXCLUDED.description, public.protected_designations.description),
            url = COALESCE(EXCLUDED.url, public.protected_designations.url);
    """
    bs = 500
    for i in range(0, len(all_rows), bs):
        batch = all_rows[i : i + bs]
        execute_values(cur, upsert_sql, batch, page_size=bs)
        conn.commit()
    print(f"  [upsert] Upserted {len(all_rows):,} rows into public.protected_designations", flush=True)

    # Spatial linking in small batches: ST_Covers first, then nearest within 25 km
    cur.execute("SELECT id FROM public.protected_designations WHERE lat IS NOT NULL AND lon IS NOT NULL ORDER BY id;")
    ids = [r[0] for r in cur.fetchall()]
    linked_covers = 0
    linked_near = 0
    lbs = 250

    print(f"  [link] Spatial linking {len(ids):,} geolocated designations (ST_Covers -> 25 km nearest)...", flush=True)
    # Pass 1: ST_Covers
    for i in range(0, len(ids), lbs):
        b_ids = ids[i : i + lbs]
        cur.execute(
            """
            UPDATE public.protected_designations d
            SET park_id = sub.park_id
            FROM (
                SELECT d2.id,
                       (
                         SELECT p.id
                         FROM public.parks p
                         WHERE p.geom && ST_SetSRID(ST_MakePoint(d2.lon, d2.lat), 4326)
                           AND ST_Covers(p.geom, ST_SetSRID(ST_MakePoint(d2.lon, d2.lat), 4326))
                         ORDER BY p.prio ASC, p.area_km2 DESC NULLS LAST, p.id ASC
                         LIMIT 1
                       ) AS park_id
                FROM public.protected_designations d2
                WHERE d2.id = ANY(%s)
                  AND d2.lat IS NOT NULL AND d2.lon IS NOT NULL
            ) sub
            WHERE d.id = sub.id
              AND sub.park_id IS NOT NULL;
            """,
            (b_ids,),
        )
        linked_covers += cur.rowcount
        conn.commit()

    # Pass 2: Nearest within 25 km for remaining unlinked rows
    cur.execute(
        """
        SELECT id FROM public.protected_designations
        WHERE park_id IS NULL AND lat IS NOT NULL AND lon IS NOT NULL
        ORDER BY id;
        """
    )
    rem_ids = [r[0] for r in cur.fetchall()]
    for i in range(0, len(rem_ids), lbs):
        b_ids = rem_ids[i : i + lbs]
        cur.execute(
            """
            UPDATE public.protected_designations d
            SET park_id = sub.park_id
            FROM (
                SELECT d2.id,
                       (
                         SELECT p.id
                         FROM public.parks p
                         WHERE p.geom && ST_Expand(ST_SetSRID(ST_MakePoint(d2.lon, d2.lat), 4326), 0.35 / GREATEST(0.15, cos(radians(d2.lat))))
                           AND ST_DWithin(
                                 p.geom::geography,
                                 ST_SetSRID(ST_MakePoint(d2.lon, d2.lat), 4326)::geography,
                                 25000
                               )
                         ORDER BY ST_Distance(
                                    p.geom::geography,
                                    ST_SetSRID(ST_MakePoint(d2.lon, d2.lat), 4326)::geography
                                  ) ASC,
                                  p.prio ASC,
                                  p.id ASC
                         LIMIT 1
                       ) AS park_id
                FROM public.protected_designations d2
                WHERE d2.id = ANY(%s)
                  AND d2.park_id IS NULL
                  AND d2.lat IS NOT NULL AND d2.lon IS NOT NULL
            ) sub
            WHERE d.id = sub.id
              AND sub.park_id IS NOT NULL;
            """,
            (b_ids,),
        )
        linked_near += cur.rowcount
        conn.commit()

    cur.execute("ANALYZE public.protected_designations;")
    conn.commit()
    cur.execute(
        """
        SELECT source, count(*), count(*) FILTER (WHERE lat IS NOT NULL) AS geoloc, count(park_id) AS linked
        FROM public.protected_designations
        GROUP BY 1 ORDER BY 1;
        """
    )
    summary = cur.fetchall()
    conn.close()
    print(f"  [link] ST_Covers={linked_covers:,}, nearest_25km={linked_near:,}", flush=True)
    for src, tot, geo, lnk in summary:
        print(f"  [Part A] {src:12s} total={tot:,} geoloc={geo:,} linked={lnk:,}", flush=True)
    print(f"=== PART A DONE in {time.time()-t0:.1f}s ===", flush=True)


# ---------- Part B1: NASA POWER climate catch-up ----------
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
                # Check for NASA missing fill value (-999)
                if any(x <= -500 for x in rec["tmin"] + rec["tmax"] + rec["rain"]):
                    return cell, None
                tmp = p + ".tmp"
                with open(tmp, "w") as fw:
                    json.dump(rec, fw)
                os.replace(tmp, p)
                return cell, rec
        except Exception:
            time.sleep(1.5 * (att + 1))
    return cell, None


def best_months_only(clim):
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
    return ", ".join(MNAME[a] if a == b else f"{MNAME[a]}-{MNAME[b]}" for a, b in ranges)


def part_b1_climate():
    t0 = time.time()
    print("=== PART B1: Climate Catch-Up (NASA POWER 1° grid) ===", flush=True)
    conn = db_connect()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id,
               round(st_y(st_centroid(st_envelope(geom)))::numeric, 0)::int,
               round(st_x(st_centroid(st_envelope(geom)))::numeric, 0)::int
        FROM public.parks
        WHERE climate_monthly IS NULL AND geom IS NOT NULL
        ORDER BY id;
        """
    )
    rows = cur.fetchall()
    conn.close()
    if not rows:
        print("  All parks already have climate_monthly!", flush=True)
        return
    cells = sorted({(r[1], r[2]) for r in rows})
    cached_hits = sum(1 for la, lo in cells if os.path.exists(os.path.join(CDIR, f"p_{la}_{lo}.json")))
    print(
        f"  {len(rows):,} parks across {len(cells):,} 1° cells ({cached_hits:,} cached, {len(cells)-cached_hits:,} to fetch)...",
        flush=True,
    )
    cache = {}
    with ThreadPoolExecutor(16) as ex:
        for cell, rec in ex.map(fetch_climate_cell, cells):
            if rec:
                cache[cell] = rec
    ups = []
    for pid, clat, clon in rows:
        rec = cache.get((clat, clon))
        if not rec:
            continue
        if any(x <= -500 for x in rec["tmin"] + rec["tmax"] + rec["rain"]):
            continue
        clim = [[round(rec["tmin"][i], 1), round(rec["tmax"][i], 1), int(round(rec["rain"][i]))] for i in range(12)]
        bm = best_months_only(clim)
        ups.append((bm, json.dumps(clim), pid))

    conn = db_connect()
    wait_for_no_dump(conn, "Part B1 climate update")
    cur = conn.cursor()
    bs = 500
    updated = 0
    for i in range(0, len(ups), bs):
        batch = ups[i : i + bs]
        cur.executemany(
            """
            UPDATE public.parks
            SET best_months = %s,
                climate_monthly = %s::jsonb
            WHERE id = %s
              AND climate_monthly IS NULL;
            """,
            batch,
        )
        updated += cur.rowcount
        conn.commit()
    conn.close()
    print(
        f"=== PART B1 DONE in {time.time()-t0:.1f}s: updated {updated:,}/{len(rows):,} parks ({len(cache):,}/{len(cells):,} cells) ===",
        flush=True,
    )


# ---------- Part B2: Observations scan for unseeded parks ----------
def load_rollup():
    t0 = time.time()
    species_tids = set()
    infras = []
    p = subprocess.Popen(
        ["pigz", "-dc", os.path.join(WDIR, "taxa.csv.gz")],
        stdout=subprocess.PIPE,
        bufsize=4 * 1024 * 1024,
    )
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
    print(f"  [rollup] {len(species_tids):,} species, {len(rollup):,} rollup entries ({time.time()-t0:.1f}s)", flush=True)
    return rollup


def load_unseeded_park_grids():
    conn = db_connect()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id,
               st_ymin(st_envelope(geom)), st_xmin(st_envelope(geom)),
               st_ymax(st_envelope(geom)), st_xmax(st_envelope(geom)),
               st_y(st_centroid(st_envelope(geom))), st_x(st_centroid(st_envelope(geom)))
        FROM public.parks
        WHERE geom IS NOT NULL AND COALESCE(species_count, 0) = 0
        ORDER BY id;
        """
    )
    rows = cur.fetchall()
    conn.close()

    tight_grid = defaultdict(list)
    fb_grid = defaultdict(list)
    for pid, y1, x1, y2, x2, cy, cx in rows:
        # Exact enrich_global_wildlife_specs.py tight bbox (clamped 0.03..0.50 deg)
        swlat = max(cy - 0.50, min(cy - 0.03, y1))
        nelat = min(cy + 0.50, max(cy + 0.03, y2))
        swlng = max(cx - 0.50, min(cx - 0.03, x1))
        nelng = min(cx + 0.50, max(cx + 0.03, x2))
        tup = (pid, swlat, swlng, nelat, nelng)
        for ilat in range(math.floor(swlat * 2), math.floor(nelat * 2) + 1):
            for ilon in range(math.floor(swlng * 2), math.floor(nelng * 2) + 1):
                tight_grid[(ilat, ilon)].append(tup)

        # Gentle 0.15 deg (~17 km) regional fallback ONLY used if tight bbox returns 0 observations
        f_swlat = min(swlat, cy - 0.15)
        f_nelat = max(nelat, cy + 0.15)
        f_swlng = min(swlng, cx - 0.15)
        f_nelng = max(nelng, cx + 0.15)
        ftup = (pid, f_swlat, f_swlng, f_nelat, f_nelng)
        for ilat in range(math.floor(f_swlat * 2), math.floor(f_nelat * 2) + 1):
            for ilon in range(math.floor(f_swlng * 2), math.floor(f_nelng * 2) + 1):
                fb_grid[(ilat, ilon)].append(ftup)

    print(
        f"  [grid] {len(rows):,} unseeded parks -> tight={len(tight_grid):,} cells, fb_0.15={len(fb_grid):,} cells",
        flush=True,
    )
    return dict(tight_grid), dict(fb_grid), {r[0] for r in rows}


_G_ROLLUP = None
_G_TGRID = None
_G_FGRID = None


def _scan_worker(in_q, out_q):
    gc.disable()
    rollup = _G_ROLLUP
    tgrid = _G_TGRID
    fgrid = _G_FGRID
    get_ru = rollup.get
    get_tg = tgrid.get
    get_fg = fgrid.get
    mfloor = math.floor

    t_obs = {}
    f_obs = {}
    get_t = t_obs.get
    get_f = f_obs.get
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
            lat_b = parts[2]
            lon_b = parts[3]
            if not lat_b or not lon_b:
                continue
            try:
                lat = float(lat_b)
                lon = float(lon_b)
            except ValueError:
                continue
            cell = (mfloor(lat * 2.0), mfloor(lon * 2.0))
            tcands = get_tg(cell)
            fcands = get_fg(cell) if fgrid else None
            if not tcands and not fcands:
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
            n_kept += 1
            matched_tight = None
            if tcands:
                for pid, y1, x1, y2, x2 in tcands:
                    if y1 <= lat <= y2 and x1 <= lon <= x2:
                        pk = (pid << 24) | sp_tid
                        t_obs[pk] = get_t(pk, 0) + 1
                        if matched_tight is None:
                            matched_tight = {pid}
                        else:
                            matched_tight.add(pid)
            if fcands:
                for pid, y1, x1, y2, x2 in fcands:
                    if matched_tight is not None and pid in matched_tight:
                        continue
                    if y1 <= lat <= y2 and x1 <= lon <= x2:
                        pk = (pid << 24) | sp_tid
                        f_obs[pk] = get_f(pk, 0) + 1

    out_q.put((n_lines, n_kept, t_obs, f_obs))


def scan_observations(rollup, tight_grid, fb_grid, workers=6):
    global _G_ROLLUP, _G_TGRID, _G_FGRID
    _G_ROLLUP = rollup
    _G_TGRID = tight_grid
    _G_FGRID = fb_grid
    path = os.path.join(WDIR, "observations.csv.gz")
    print(f"  [scan] Streaming observations.csv.gz across {workers} fork-COW workers...", flush=True)
    t0 = time.time()

    ctx = mp.get_context("fork")
    in_q = ctx.Queue(maxsize=24)
    out_q = ctx.Queue()
    procs = [ctx.Process(target=_scan_worker, args=(in_q, out_q)) for _ in range(workers)]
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
            leftover = data[nl + 1 :]
            fed_lines += chunk.count(b"\n") + 1
            in_q.put(chunk)
            now = time.time()
            if now - last_log >= 20.0:
                last_log = now
                dt = max(0.5, now - t0)
                print(f"    [scan] fed {fed_lines:,} lines · {fed_lines/dt:,.0f} lines/s", flush=True)
    finally:
        p.wait()
        for _ in range(workers):
            in_q.put(None)

    print("    [scan] Merging worker dicts...", flush=True)
    merged_t = {}
    merged_f = {}
    tot_lines = tot_kept = 0
    for _ in range(workers):
        nl, nk, to, fo = out_q.get()
        tot_lines += nl
        tot_kept += nk
        for k, v in to.items():
            merged_t[k] = merged_t.get(k, 0) + v
        for k, v in fo.items():
            merged_f[k] = merged_f.get(k, 0) + v
        del to, fo
    for pr in procs:
        pr.join()
    gc.collect()
    print(
        f"  [scan] DONE in {time.time()-t0:.1f}s: lines={tot_lines:,}, cell_hits={tot_kept:,}, "
        f"tight_pairs={len(merged_t):,}, fb_pairs={len(merged_f):,}",
        flush=True,
    )
    return merged_t, merged_f


def part_b2_species(workers=6, use_fallback=True):
    t0 = time.time()
    print("=== PART B2: Unseeded Parks Species Catch-Up ===", flush=True)
    rollup = load_rollup()
    tight_grid, fb_grid, target_pids = load_unseeded_park_grids()
    if not target_pids:
        print("  All parks already have species_count > 0!", flush=True)
        return
    if not use_fallback:
        fb_grid = {}
    merged_t, merged_f = scan_observations(rollup, tight_grid, fb_grid, workers=workers)
    del rollup, tight_grid, fb_grid
    gc.collect()

    conn = db_connect()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT taxon_id, common_name, sci_name, taxon_group, iucn_status,
               coalesce(iucn_rank, 4), coalesce(local_photo, orig_photo_url),
               photo_attr, inat_url
        FROM public.species_catalog;
        """
    )
    sp_meta = {r[0]: r[1:] for r in cur.fetchall()}
    conn.close()
    print(f"  [meta] Loaded {len(sp_meta):,} species_catalog entries", flush=True)

    sci_to_flag = {}
    for label, scis in GLOBAL_FLAGSHIPS:
        for s in scis:
            sci_to_flag[s.lower()] = label

    mask = (1 << 24) - 1
    tight_lists = defaultdict(list)
    for packed, cnt in merged_t.items():
        pid = packed >> 24
        tid = packed & mask
        meta = sp_meta.get(tid)
        if not meta:
            continue
        tight_lists[pid].append((tid, cnt, meta[4], meta[2]))
    del merged_t

    fb_lists = defaultdict(list)
    for packed, cnt in merged_f.items():
        pid = packed >> 24
        if pid in tight_lists:
            continue
        tid = packed & mask
        meta = sp_meta.get(tid)
        if not meta:
            continue
        fb_lists[pid].append((tid, cnt, meta[4], meta[2]))
    del merged_f
    gc.collect()

    n_tight_parks = len(tight_lists)
    n_fb_parks = len(fb_lists)
    print(
        f"  [match] tight_parks={n_tight_parks:,}, fb_0.15_only_parks={n_fb_parks:,}, "
        f"still_zero={len(target_pids) - n_tight_parks - n_fb_parks:,}",
        flush=True,
    )

    combined = {}
    combined.update(tight_lists)
    combined.update(fb_lists)
    del tight_lists, fb_lists

    # Build park_species rows + parks update tuples (strictly enforcing WL_FREE_RE for photos)
    ps_rows = []
    pk_rows = []
    for pid, items in combined.items():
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

        for tid, cnt, irank, grp in picked:
            common, sci, grp, iucn, ir, ph_url, ph_attr, inat_url = sp_meta[tid]
            if ph_url and not WL_FREE_RE.search(ph_attr or ""):
                ph_url = None
                ph_attr = None
            ps_rows.append((pid, tid, common, sci, grp, iucn or None, cnt, ph_url or None, ph_attr or None, inat_url or None))
        pk_rows.append((sp_count, thr_count, sorted(flags), pid))

    del sp_meta, combined
    gc.collect()

    print(f"  [write] Inserting {len(ps_rows):,} park_species rows and updating {len(pk_rows):,} parks in small batches...", flush=True)
    conn = db_connect()
    wait_for_no_dump(conn, "Part B2 park_species insert")
    cur = conn.cursor()

    ps_sql = """
        INSERT INTO public.park_species (
            park_id, taxon_id, common_name, sci_name, taxon_group,
            iucn_status, obs_count, photo_url, photo_attr, inat_url
        ) VALUES %s
        ON CONFLICT (park_id, taxon_id) DO NOTHING;
    """
    ps_inserted = 0
    bs_ps = 1500
    for i in range(0, len(ps_rows), bs_ps):
        batch = ps_rows[i : i + bs_ps]
        execute_values(cur, ps_sql, batch, page_size=bs_ps)
        ps_inserted += cur.rowcount
        conn.commit()
        if (i // bs_ps) % 50 == 49:
            print(f"    [park_species] {i + len(batch):,}/{len(ps_rows):,} processed ({ps_inserted:,} inserted)", flush=True)

    pk_sql = """
        UPDATE public.parks p
        SET species_count = %s,
            threatened_count = %s,
            flagship = CASE
                WHEN array_length(%s::text[], 1) IS NULL THEN COALESCE(p.flagship, '{}'::text[])
                ELSE (
                    SELECT array_agg(DISTINCT x ORDER BY x)
                    FROM unnest(COALESCE(p.flagship, '{}'::text[]) || %s::text[]) x
                    WHERE x <> ''
                )
            END
        WHERE p.id = %s
          AND COALESCE(p.species_count, 0) = 0;
    """
    pk_updated = 0
    bs_pk = 500
    for i in range(0, len(pk_rows), bs_pk):
        batch = [(sc, tc, fl, fl, pid) for sc, tc, fl, pid in pk_rows[i : i + bs_pk]]
        cur.executemany(pk_sql, batch)
        pk_updated += cur.rowcount
        conn.commit()

    # Read-only verification on park_species wl_free compliance
    cur.execute(
        """
        SELECT count(*)
        FROM public.park_species
        WHERE photo_url IS NOT NULL AND NOT public.wl_free(photo_attr);
        """
    )
    unlic = cur.fetchone()[0]

    cur.execute("ANALYZE public.parks; ANALYZE public.park_species;")
    conn.commit()
    conn.close()
    print(
        f"=== PART B2 DONE in {time.time()-t0:.1f}s: inserted {ps_inserted:,} park_species rows, "
        f"updated {pk_updated:,} parks (tight={n_tight_parks:,}, fb_0.15={n_fb_parks:,}), "
        f"unlicensed_park_species_total={unlic:,} ===",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--part", choices=["all", "a", "b1", "b2", "b"], default="all")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--no-fallback", action="store_true")
    args = parser.parse_args()

    t0 = time.time()
    if args.part in ("all", "a"):
        part_a_designations()
    if args.part in ("all", "b", "b1"):
        part_b1_climate()
    if args.part in ("all", "b", "b2"):
        part_b2_species(workers=args.workers, use_fallback=not args.no_fallback)
    print(f"=== TRACK 4 COMPLETE ({args.part}) in {time.time()-t0:.1f}s ===", flush=True)


if __name__ == "__main__":
    main()
