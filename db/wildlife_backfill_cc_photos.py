#!/usr/bin/env python3
"""
High-speed, strictly CC/public-domain-compliant photo backfill for species in
public.species_catalog where local_photo IS NULL.

Pipeline:
  - Pass 1: Batched /v1/taxa/<30 ids> scanning taxon_photos (prefers most
            permissive CC0/CC-BY licenses first).
  - Pass 2: Batched multi-taxon /v1/observations (15 ids per request) for
            remaining misses with photo_license filter.
  - Downloads & converts to 420px WebP concurrently on 24 threads WHILE API
    batches run, then bulk-syncs species_catalog, region_species, park_species,
    and parks (strictly enforcing public.wl_free(photo_attr)).
"""
import os
import re
import json
import time
import urllib.request
import urllib.parse
import urllib.error
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import psycopg2
from psycopg2.extras import execute_values

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "web", "wildlife", "img")
os.makedirs(OUT, exist_ok=True)
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-wildlife)"

FREE_CODES = ("cc0", "cc-by", "cc-by-sa", "cc-by-nc", "cc-by-nc-sa", "cc-by-nd", "cc-by-nc-nd", "pd")
OBS_LIC = ",".join(c for c in FREE_CODES if c != "pd")
RANK = {c: i for i, c in enumerate(FREE_CODES)}
FREE_RE = re.compile(r"CC[ -]?BY|CC0|some rights reserved|no rights reserved|public domain|no known copyright", re.I)
BACKOFF_429 = (8, 18, 30, 45, 65, 90)


def medium_url(p):
    return p.get("medium_url") or (p.get("url") or "").replace("/square.", "/medium.") or None


def is_free_photo(p):
    if not p:
        return False
    lc = (p.get("license_code") or "").lower()
    attr = p.get("attribution") or ""
    return lc in RANK and bool(FREE_RE.search(attr)) and bool(medium_url(p))


def fetch_json(url, state):
    for i in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                state["hits_429"] += 1
                state["delay"] = min(1.5, state["delay"] + 0.15)
                wait = BACKOFF_429[min(i, len(BACKOFF_429) - 1)]
                print(f"  [429] backing off {wait}s (total 429s={state['hits_429']}, delay={state['delay']:.2f}s)...", flush=True)
                time.sleep(wait)
            elif e.code >= 500:
                time.sleep(3 * (i + 1))
            else:
                return None
        except Exception:
            time.sleep(3 * (i + 1))
    return None


def save_webp(tid, url, attr):
    dst = os.path.join(OUT, f"{tid}.webp")
    if os.path.exists(dst) and os.path.getsize(dst) > 400:
        return tid, url, attr, "skip"
    for i in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = r.read()
            im = Image.open(BytesIO(raw)).convert("RGB")
            if im.width > 420:
                im = im.resize((420, max(1, int(im.height * 420 / im.width))), Image.LANCZOS)
            tmp = dst + ".tmp"
            im.save(tmp, "WEBP", quality=74, method=4)
            os.replace(tmp, dst)
            return tid, url, attr, "ok"
        except Exception:
            if i == 0:
                time.sleep(0.4)
    return tid, url, attr, "fail"


def main():
    t0 = time.time()
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()
    cur.execute("SELECT taxon_id FROM species_catalog WHERE local_photo IS NULL ORDER BY total_obs DESC NULLS LAST;")
    todo = [r[0] for r in cur.fetchall()]
    print(f"[Backfill] Starting pipelined CC/PD photo backfill for {len(todo)} species (24 WebP threads)...", flush=True)

    if not todo:
        print("[Backfill] Nothing to do!", flush=True)
        conn.close()
        return

    found = {}
    futures = []
    api_state = {"hits_429": 0, "delay": 0.65}

    with ThreadPoolExecutor(24) as ex:
        # Pass 1: /v1/taxa/<30 ids>
        n_batches = (len(todo) + 29) // 30
        for b_idx, i in enumerate(range(0, len(todo), 30), 1):
            batch = todo[i:i + 30]
            d = fetch_json("https://api.inaturalist.org/v1/taxa/" + ",".join(map(str, batch)), api_state)
            for t in (d or {}).get("results", []):
                tid = t["id"]
                candidates = []
                for tp in (t.get("taxon_photos") or []):
                    p = tp.get("photo") or {}
                    if is_free_photo(p):
                        lc = (p.get("license_code") or "").lower()
                        candidates.append((RANK[lc], medium_url(p), p["attribution"]))
                if candidates:
                    candidates.sort(key=lambda x: x[0])
                    _, url, attr = candidates[0]
                    found[tid] = (url, attr)
                    futures.append(ex.submit(save_webp, tid, url, attr))
            if b_idx % 20 == 0 or b_idx == n_batches:
                checked = min(i + 30, len(todo))
                done_dl = sum(1 for f in futures if f.done())
                el = max(1, time.time() - t0)
                print(f"  Pass 1: checked {checked}/{len(todo)} ({100*checked/len(todo):.1f}%), found={len(found)}, downloaded={done_dl} · {checked/el:.1f} sp/s · {el:.0f}s", flush=True)
            if b_idx < n_batches:
                time.sleep(api_state["delay"])

        # Pass 2: batched multi-taxon /v1/observations for Pass 1 misses
        rest = [t for t in todo if t not in found]
        print(f"[Backfill] Pass 1 complete: found={len(found)}/{len(todo)}; Pass 2 multi-taxon observations for {len(rest)} misses...", flush=True)
        rest_set = set(rest)
        api_state["delay"] = max(api_state["delay"], 0.7)
        n_b2 = (len(rest) + 14) // 15
        for b_idx, i in enumerate(range(0, len(rest), 15), 1):
            batch = rest[i:i + 15]
            params = {
                "taxon_id": ",".join(map(str, batch)),
                "photo_license": OBS_LIC,
                "quality_grade": "research",
                "photos": "true",
                "per_page": 200,
            }
            d = fetch_json("https://api.inaturalist.org/v1/observations?" + urllib.parse.urlencode(params), api_state)
            batch_set = set(batch)
            for o in (d or {}).get("results", []):
                tid = (o.get("taxon") or {}).get("id")
                if tid in batch_set and tid not in found:
                    for p in (o.get("photos") or []):
                        if is_free_photo(p):
                            url, attr = medium_url(p), p["attribution"]
                            found[tid] = (url, attr)
                            rest_set.discard(tid)
                            futures.append(ex.submit(save_webp, tid, url, attr))
                            break
            if b_idx % 20 == 0 or b_idx == n_b2:
                checked = min(i + 15, len(rest))
                done_dl = sum(1 for f in futures if f.done())
                el = max(1, time.time() - t0)
                print(f"  Pass 2: checked {checked}/{len(rest)} ({100*checked/len(rest):.1f}%), total_found={len(found)}, downloaded={done_dl} · {el:.0f}s", flush=True)
            if b_idx < n_b2:
                time.sleep(api_state["delay"])

        print(f"[Backfill] Waiting for {sum(1 for f in futures if not f.done())} remaining WebP downloads...", flush=True)
        rows = []
        ok = skip = fail = 0
        for f in futures:
            tid, url, attr, st = f.result()
            if st == "ok":
                ok += 1
                rows.append((tid, url, attr))
            elif st == "skip":
                skip += 1
                rows.append((tid, url, attr))
            else:
                fail += 1

    print(f"[Backfill] WebP done: ok={ok}, skip={skip}, fail={fail}, total_saved={len(rows)} (429s={api_state['hits_429']})", flush=True)

    if rows:
        execute_values(cur, """
            UPDATE species_catalog sc
            SET orig_photo_url = v.url,
                local_photo = 'img/' || v.tid || '.webp',
                photo_attr = v.attr
            FROM (VALUES %s) AS v(tid, url, attr)
            WHERE sc.taxon_id = v.tid
              AND sc.local_photo IS NULL
              AND public.wl_free(v.attr)
        """, rows, template="(%s::int, %s::text, %s::text)", page_size=1000)
        u_cat = cur.rowcount

        cur.execute("""
            UPDATE region_species rs
            SET photo_url = sc.local_photo,
                photo_attr = coalesce(nullif(sc.photo_attr, ''), rs.photo_attr)
            FROM species_catalog sc
            WHERE rs.taxon_id = sc.taxon_id
              AND sc.local_photo IS NOT NULL
              AND public.wl_free(sc.photo_attr)
              AND (rs.photo_url IS NULL OR rs.photo_url <> sc.local_photo);
        """)
        u_reg = cur.rowcount

        cur.execute("""
            UPDATE park_species ps
            SET photo_url = sc.local_photo,
                photo_attr = coalesce(nullif(sc.photo_attr, ''), ps.photo_attr)
            FROM species_catalog sc
            WHERE ps.taxon_id = sc.taxon_id
              AND sc.local_photo IS NOT NULL
              AND public.wl_free(sc.photo_attr)
              AND (ps.photo_url IS NULL OR ps.photo_url <> sc.local_photo);
        """)
        u_pk = cur.rowcount

        cur.execute("""
            WITH best_ph AS (
                SELECT DISTINCT ON (ps.park_id) ps.park_id, sc.local_photo, sc.photo_attr
                FROM park_species ps
                JOIN species_catalog sc ON sc.taxon_id = ps.taxon_id
                WHERE sc.local_photo IS NOT NULL AND public.wl_free(sc.photo_attr)
                ORDER BY ps.park_id, (ps.taxon_group IN ('Animals','Birds')) DESC, ps.obs_count DESC
            )
            UPDATE parks pk
            SET photo_url = bp.local_photo,
                photo_attr = coalesce(bp.photo_attr, pk.photo_attr)
            FROM best_ph bp
            WHERE pk.id = bp.park_id AND pk.photo_url IS NULL;
        """)
        u_pks = cur.rowcount
        conn.commit()
        print(f"[Backfill DB] updated species_catalog={u_cat}, region_species={u_reg}, park_species={u_pk}, parks={u_pks}", flush=True)

    cur.execute("""
        SELECT taxon_group, count(*), count(local_photo),
               count(*) FILTER (WHERE local_photo IS NULL),
               round(100.0 * count(local_photo) / count(*), 1)
        FROM species_catalog GROUP BY 1 ORDER BY 4 DESC;
    """)
    print("\n[COVERAGE BY GROUP (total, has_photo, missing, pct)]:")
    for r in cur.fetchall():
        print(f"  {r[0]:12s} total={r[1]:5d} has={r[2]:5d} missing={r[3]:4d} ({r[4]}%)")
    cur.execute("SELECT count(*), count(local_photo) FROM species_catalog;")
    tot, cov = cur.fetchone()
    print(f"\n=== BACKFILL DONE in {time.time()-t0:.0f}s === {cov}/{tot} ({100*cov/tot:.1f}%) with local CC/PD WebP", flush=True)
    conn.close()


if __name__ == "__main__":
    main()
