#!/usr/bin/env python3
"""
DB-Safe, Resumable Global Wildlife WebP Photo Fetcher.
Downloads all missing freely-licensed (CC/PD) species photos from iNaturalist S3
into db/web/wildlife/img/<taxon_id>.webp (420px max width, quality=74) with ZERO
PostgreSQL connections/writes while downloading so concurrent pg_dump / uploads
are completely untouched.

Queue is built strictly from local checkpoint:
  db/data/wildlife_global/processed/species_catalog.tsv.gz

After all downloads finish (unless --no-db-sync), waits until no pg_dump or
COPY TO STDOUT session is active on Postgres before syncing DB photo paths and
refreshing public.wildlife_stats_mv.

Usage:
  python3 -u db/wildlife_fetch_all_webp.py --workers 96
  python3 -u db/wildlife_fetch_all_webp.py --no-db-sync
  python3 -u db/wildlife_fetch_all_webp.py --sync-only
"""
import argparse
import csv
import gzip
import io
import json
import os
import queue
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from io import BytesIO

import psycopg2
import requests
from PIL import Image
from requests.adapters import HTTPAdapter

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data", "wildlife_global")
CAT_GZ = os.path.join(DATA_DIR, "processed", "species_catalog.tsv.gz")
IMG_DIR = os.path.join(HERE, "web", "wildlife", "img")
STATUS_PATH = os.path.join(DATA_DIR, "webp_status.json")
FAIL_PATH = os.path.join(DATA_DIR, "webp_failed.tsv")
os.makedirs(IMG_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)

PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-wildlife-webp)"
S3_PREFIX = "https://inaturalist-open-data.s3.amazonaws.com/photos/"
FREE_RE = re.compile(r"CC[ -]?BY|CC0|some rights reserved|no rights reserved|public domain|no known copyright", re.I)

TLS = threading.local()
STATUS_LOCK = threading.Lock()
FAIL_LOCK = threading.Lock()
T0 = time.time()


def get_session():
    s = getattr(TLS, "sess", None)
    if s is None:
        s = requests.Session()
        adapter = HTTPAdapter(pool_connections=4, pool_maxsize=4, max_retries=0)
        s.mount("https://", adapter)
        s.headers.update({"User-Agent": UA})
        TLS.sess = s
    return s


def write_status(data):
    data["elapsed_s"] = int(time.time() - T0)
    data["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    tmp = STATUS_PATH + ".tmp"
    with STATUS_LOCK:
        try:
            with open(tmp, "w") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, STATUS_PATH)
        except OSError:
            pass


def scan_existing_webp():
    t0 = time.time()
    existing = set()
    with os.scandir(IMG_DIR) as it:
        for ent in it:
            nm = ent.name
            if not nm.endswith(".webp"):
                continue
            try:
                if ent.stat(follow_symlinks=False).st_size > 400:
                    existing.add(int(nm[:-5]))
            except (ValueError, OSError):
                continue
    print(f"[Scan] Found {len(existing):,} valid WebP files already on disk ({time.time()-t0:.1f}s)", flush=True)
    return existing


def build_queue(existing):
    t0 = time.time()
    items = []
    skipped = 0
    with gzip.open(CAT_GZ, "rt", encoding="utf-8", newline="") as f:
        r = csv.reader(f, delimiter="\t")
        for row in r:
            if len(row) < 16:
                continue
            url = row[11]
            if not url or not url.startswith(S3_PREFIX):
                continue
            attr = row[12]
            if not FREE_RE.search(attr or ""):
                continue
            try:
                tid = int(row[0])
                irank = int(row[10]) if row[10] else 4
                obs = int(row[14]) if row[14] else 0
            except ValueError:
                continue
            if tid in existing:
                skipped += 1
                continue
            items.append((irank, -obs, tid, url))
    items.sort()
    queue_list = [(tid, url) for _, _, tid, url in items]
    print(
        f"[Queue] From local checkpoint: {len(queue_list):,} missing CC/PD S3 photos queued "
        f"({skipped:,} already cached, zero DB queries, {time.time()-t0:.1f}s)",
        flush=True,
    )
    return queue_list


def fetch_one(tid, url):
    dst = os.path.join(IMG_DIR, f"{tid}.webp")
    if os.path.exists(dst):
        try:
            if os.path.getsize(dst) > 400:
                return "ok", ""
        except OSError:
            pass
    sess = get_session()
    last_err = ""
    for att in range(3):
        try:
            r = sess.get(url, timeout=15)
            if r.status_code == 200:
                im = Image.open(BytesIO(r.content)).convert("RGB")
                if im.width > 420:
                    nh = max(1, int(im.height * 420 / im.width))
                    im = im.resize((420, nh), Image.LANCZOS)
                tmp = dst + ".tmp"
                im.save(tmp, "WEBP", quality=74, method=4)
                os.replace(tmp, dst)
                return "ok", ""
            elif r.status_code in (403, 404, 410):
                return "fail", f"HTTP_{r.status_code}"
            elif r.status_code in (429, 500, 502, 503, 504):
                last_err = f"HTTP_{r.status_code}"
                time.sleep((0.8 * (att + 1)) + random.random() * 1.2)
            else:
                return "fail", f"HTTP_{r.status_code}"
        except Exception as e:
            last_err = type(e).__name__
            time.sleep((0.5 * (att + 1)) + random.random() * 0.8)
    return "fail", last_err


def download_all(queue_list, already_cnt, workers):
    total = len(queue_list)
    if total == 0:
        print("[Download] Nothing missing — all S3 CC/PD photos already cached!", flush=True)
        return 0, 0

    state = {
        "state": "downloading",
        "already_on_disk": already_cnt,
        "queue_total": total,
        "done": 0,
        "ok": 0,
        "fail": 0,
        "pct": 0.0,
        "img_per_s": 0.0,
        "eta_s": None,
        "db_synced": False,
        "error": None,
    }
    write_status(dict(state))

    work_q = queue.Queue(maxsize=workers * 4)
    counter_lock = threading.Lock()
    stop_mon = threading.Event()
    t_dl = time.time()
    fail_fh = open(FAIL_PATH, "w", encoding="utf-8", buffering=1)
    fail_fh.write("taxon_id\turl\treason\n")

    def worker():
        while True:
            item = work_q.get()
            if item is None:
                work_q.task_done()
                return
            tid, url = item
            st, reason = fetch_one(tid, url)
            if st == "fail":
                with FAIL_LOCK:
                    fail_fh.write(f"{tid}\t{url}\t{reason}\n")
            with counter_lock:
                state["done"] += 1
                if st == "ok":
                    state["ok"] += 1
                else:
                    state["fail"] += 1
                d = state["done"]
                if d % 2500 == 0 or d == total:
                    dt = max(0.5, time.time() - t_dl)
                    ips = d / dt
                    pct = 100.0 * d / total
                    eta = int((total - d) / ips) if ips > 0 else None
                    eta_s = f"{eta//3600}h{(eta%3600)//60:02d}m" if eta is not None and eta >= 3600 else (f"{eta//60}m{eta%60:02d}s" if eta is not None else "n/a")
                    print(
                        f"  [webp-all] {d:,}/{total:,} ({pct:.1f}%) ok={state['ok']:,} fail={state['fail']:,} "
                        f"| {ips:.1f} img/s | ETA {eta_s}",
                        flush=True,
                    )
            work_q.task_done()

    def monitor():
        while not stop_mon.is_set():
            with counter_lock:
                d = state["done"]
                ok = state["ok"]
                fl = state["fail"]
            dt = max(0.5, time.time() - t_dl)
            ips = d / dt
            pct = 100.0 * d / total
            eta = int((total - d) / ips) if ips > 0 else None
            snap = {
                "state": "downloading",
                "already_on_disk": already_cnt,
                "queue_total": total,
                "done": d,
                "ok": ok,
                "fail": fl,
                "pct": round(pct, 2),
                "img_per_s": round(ips, 1),
                "eta_s": eta,
                "db_synced": False,
                "error": None,
            }
            write_status(snap)
            stop_mon.wait(5.0)

    mt = threading.Thread(target=monitor, daemon=True)
    mt.start()
    threads = [threading.Thread(target=worker, daemon=True) for _ in range(workers)]
    for th in threads:
        th.start()

    try:
        for item in queue_list:
            work_q.put(item)
        for _ in range(workers):
            work_q.put(None)
        for th in threads:
            th.join()
    finally:
        stop_mon.set()
        mt.join(timeout=2)
        fail_fh.close()

    dt = max(0.5, time.time() - t_dl)
    print(
        f"[Download] COMPLETE in {dt:.0f}s: ok={state['ok']:,}, fail={state['fail']:,}, "
        f"avg={total/dt:.1f} img/s",
        flush=True,
    )
    return state["ok"], state["fail"]


def wait_for_dump_clear(state_base):
    while True:
        try:
            conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
            cur = conn.cursor()
            cur.execute("""
                SELECT pid, application_name, left(query, 80)
                FROM pg_stat_activity
                WHERE datname = 'trails'
                  AND pid <> pg_backend_pid()
                  AND (
                    application_name ILIKE '%pg_dump%'
                    OR (state <> 'idle' AND query ILIKE '%COPY % TO STDOUT%')
                  );
            """)
            active = cur.fetchall()
            conn.close()
        except Exception as e:
            print(f"[DB Wait] Check error ({e}), retrying in 30s...", flush=True)
            time.sleep(30)
            continue

        if not active:
            print("[DB Wait] No active pg_dump / COPY TO STDOUT sessions — safe to sync DB!", flush=True)
            return
        print(f"[DB Wait] Dump/upload still active ({active}) — sleeping 30s before DB sync...", flush=True)
        write_status({**state_base, "state": "waiting_for_dump"})
        time.sleep(30)


def sync_db(state_base):
    t0 = time.time()
    write_status({**state_base, "state": "syncing_db"})
    disk_ids = sorted(scan_existing_webp())
    print(f"[DB Sync] Syncing {len(disk_ids):,} local WebP files into Postgres...", flush=True)

    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()
    cur.execute("SET work_mem = '256MB'; SET maintenance_work_mem = '512MB'; SET synchronous_commit = off;")
    cur.execute("CREATE TEMP TABLE _webp_ids (taxon_id int PRIMARY KEY);")

    buf = io.StringIO()
    for i, tid in enumerate(disk_ids, 1):
        buf.write(f"{tid}\n")
        if i % 100000 == 0:
            buf.seek(0)
            cur.copy_expert("COPY _webp_ids (taxon_id) FROM STDIN", buf)
            buf.seek(0)
            buf.truncate(0)
    if buf.tell() > 0:
        buf.seek(0)
        cur.copy_expert("COPY _webp_ids (taxon_id) FROM STDIN", buf)
    conn.commit()

    cur.execute("""
        UPDATE public.species_catalog sc
        SET local_photo = 'img/' || sc.taxon_id || '.webp'
        FROM _webp_ids w
        WHERE sc.taxon_id = w.taxon_id
          AND sc.local_photo IS NULL
          AND public.wl_free(sc.photo_attr);
    """)
    u_cat = cur.rowcount
    conn.commit()
    print(f"  species_catalog updated: {u_cat:,}", flush=True)

    cur.execute("""
        UPDATE public.region_species rs
        SET photo_url = sc.local_photo,
            photo_attr = coalesce(nullif(sc.photo_attr, ''), rs.photo_attr)
        FROM public.species_catalog sc
        WHERE rs.taxon_id = sc.taxon_id
          AND sc.local_photo IS NOT NULL
          AND public.wl_free(sc.photo_attr)
          AND (rs.photo_url IS NULL OR rs.photo_url <> sc.local_photo);
    """)
    u_reg = cur.rowcount
    conn.commit()
    print(f"  region_species updated: {u_reg:,}", flush=True)

    cur.execute("""
        UPDATE public.park_species ps
        SET photo_url = sc.local_photo,
            photo_attr = coalesce(nullif(sc.photo_attr, ''), ps.photo_attr)
        FROM public.species_catalog sc
        WHERE ps.taxon_id = sc.taxon_id
          AND sc.local_photo IS NOT NULL
          AND public.wl_free(sc.photo_attr)
          AND (ps.photo_url IS NULL OR ps.photo_url <> sc.local_photo);
    """)
    u_pk = cur.rowcount
    conn.commit()
    print(f"  park_species updated: {u_pk:,}", flush=True)

    cur.execute("""
        WITH best_ph AS (
            SELECT DISTINCT ON (ps.park_id) ps.park_id, sc.local_photo, sc.photo_attr
            FROM public.park_species ps
            JOIN public.species_catalog sc ON sc.taxon_id = ps.taxon_id
            WHERE sc.local_photo IS NOT NULL AND public.wl_free(sc.photo_attr)
            ORDER BY ps.park_id, (ps.taxon_group IN ('Animals','Birds','Fish','Reptiles')) DESC, ps.obs_count DESC
        )
        UPDATE public.parks pk
        SET photo_url = bp.local_photo,
            photo_attr = coalesce(bp.photo_attr, pk.photo_attr)
        FROM best_ph bp
        WHERE pk.id = bp.park_id
          AND (pk.photo_url IS NULL OR pk.photo_url LIKE 'http%');
    """)
    u_pks = cur.rowcount
    conn.commit()
    print(f"  parks updated: {u_pks:,}", flush=True)

    cur.execute("""
        DO $$ BEGIN
          IF to_regclass('public.wildlife_stats_mv') IS NOT NULL THEN
            REFRESH MATERIALIZED VIEW public.wildlife_stats_mv;
          END IF;
        END $$;
    """)
    conn.commit()
    conn.close()
    print(f"[DB Sync] COMPLETE in {time.time()-t0:.1f}s (stats MV refreshed!)", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=96)
    ap.add_argument("--no-db-sync", action="store_true")
    ap.add_argument("--sync-only", action="store_true")
    args = ap.parse_args()

    try:
        os.nice(10)
    except OSError:
        pass

    try:
        if args.sync_only:
            base = {"already_on_disk": 0, "queue_total": 0, "done": 0, "ok": 0, "fail": 0, "pct": 100.0, "img_per_s": 0.0, "eta_s": 0, "db_synced": False, "error": None}
            wait_for_dump_clear(base)
            sync_db(base)
            write_status({**base, "state": "done", "db_synced": True})
            return

        existing = scan_existing_webp()
        queue_list = build_queue(existing)
        already_cnt = len(existing)
        del existing

        ok, fail = download_all(queue_list, already_cnt, args.workers)
        base = {
            "already_on_disk": already_cnt,
            "queue_total": len(queue_list),
            "done": len(queue_list),
            "ok": ok,
            "fail": fail,
            "pct": 100.0,
            "img_per_s": 0.0,
            "eta_s": 0,
            "db_synced": False,
            "error": None,
        }
        if args.no_db_sync:
            write_status({**base, "state": "done_no_db_sync"})
            print("[Done] Downloads complete (--no-db-sync set; run --sync-only when ready).", flush=True)
            return

        wait_for_dump_clear(base)
        sync_db(base)
        write_status({**base, "state": "done", "db_synced": True})
        print(f"=== ALL MISSING WILDLIFE PHOTOS FETCHED & SYNCED in {time.time()-T0:.0f}s ===", flush=True)
    except Exception as e:
        write_status({"state": "error", "error": str(e)})
        raise


if __name__ == "__main__":
    main()
