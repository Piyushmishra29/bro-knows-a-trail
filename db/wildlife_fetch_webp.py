#!/usr/bin/env python3
"""
Download & convert ALL species photos in public.species_catalog to local WebP
under db/web/wildlife/img/<taxon_id>.webp (420px max width, quality=74, resumable).
Then updates species_catalog.local_photo, region_species.photo_url, park_species.photo_url,
and parks.photo_url to serve locally from our own nginx server!
"""
import os, time, urllib.request
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor, as_completed
from PIL import Image
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "web", "wildlife", "img")
os.makedirs(OUT, exist_ok=True)
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online)"

def fetch_one(item):
    tid, url = item
    dst = os.path.join(OUT, f"{tid}.webp")
    if os.path.exists(dst) and os.path.getsize(dst) > 400:
        return tid, "skip"
    # Use smaller medium.jpg if possible for faster download & crisp 420px WebP
    for i in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=15) as r:
                raw = r.read()
            im = Image.open(BytesIO(raw)).convert("RGB")
            if im.width > 420:
                nh = max(1, int(im.height * 420 / im.width))
                im = im.resize((420, nh), Image.LANCZOS)
            tmp = dst + ".tmp"
            im.save(tmp, "WEBP", quality=74, method=4)
            os.replace(tmp, dst)
            return tid, "ok"
        except Exception:
            if i == 0: time.sleep(0.4)
    return tid, "fail"

def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = conn.cursor()
    cur.execute("""
        SELECT taxon_id, orig_photo_url FROM species_catalog
        WHERE orig_photo_url IS NOT NULL AND orig_photo_url LIKE 'http%'
          AND local_photo IS NULL
          AND public.wl_free(photo_attr)
        ORDER BY total_obs DESC;
    """)
    items = cur.fetchall()
    print(f"[WebP] Starting download & conversion for {len(items)} species photos -> {OUT}", flush=True)

    done = ok = skip = fail = 0
    saved_ids = []
    t0 = time.time()
    with ThreadPoolExecutor(20) as ex:
        futs = [ex.submit(fetch_one, it) for it in items]
        for fut in as_completed(futs):
            tid, st = fut.result()
            done += 1
            if st == "ok": ok += 1; saved_ids.append(tid)
            elif st == "skip": skip += 1; saved_ids.append(tid)
            else: fail += 1
            if done % 1000 == 0 or done == len(items):
                elapsed = max(1, time.time() - t0)
                print(f"  {done}/{len(items)} (ok={ok}, skip={skip}, fail={fail}) · {done/elapsed:.1f} img/s", flush=True)

    # Double-check all existing non-empty webp files on disk
    disk_ids = []
    total_bytes = 0
    for fn in os.listdir(OUT):
        if fn.endswith(".webp"):
            p = os.path.join(OUT, fn)
            sz = os.path.getsize(p)
            if sz > 400:
                try:
                    disk_ids.append(int(fn[:-5]))
                    total_bytes += sz
                except ValueError:
                    pass
    print(f"[WebP] On disk: {len(disk_ids)} valid WebP files ({total_bytes / 1048576:.1f} MB)", flush=True)

    # Update DB references to local server WebP path (strictly freely licensed only)
    cur.execute("""
        UPDATE species_catalog SET local_photo = 'img/' || taxon_id || '.webp'
        WHERE taxon_id = ANY(%s) AND public.wl_free(photo_attr);
    """, (disk_ids,))
    u_cat = cur.rowcount
    cur.execute("""
        UPDATE region_species rs SET photo_url = sc.local_photo, photo_attr = coalesce(nullif(sc.photo_attr,''), rs.photo_attr)
        FROM species_catalog sc
        WHERE rs.taxon_id = sc.taxon_id AND sc.local_photo IS NOT NULL AND public.wl_free(sc.photo_attr);
    """)
    u_reg = cur.rowcount
    cur.execute("""
        UPDATE park_species ps SET photo_url = sc.local_photo, photo_attr = coalesce(nullif(sc.photo_attr,''), ps.photo_attr)
        FROM species_catalog sc
        WHERE ps.taxon_id = sc.taxon_id AND sc.local_photo IS NOT NULL AND public.wl_free(sc.photo_attr);
    """)
    u_pk = cur.rowcount
    # Update parks.photo_url for seeded parks to their top mammal/bird local WebP
    cur.execute("""
        WITH best_ph AS (
            SELECT DISTINCT ON (ps.park_id) ps.park_id, sc.local_photo, sc.photo_attr
            FROM park_species ps
            JOIN species_catalog sc ON sc.taxon_id = ps.taxon_id
            WHERE sc.local_photo IS NOT NULL AND public.wl_free(sc.photo_attr)
            ORDER BY ps.park_id, (ps.taxon_group IN ('Animals','Birds')) DESC, ps.obs_count DESC
        )
        UPDATE parks pk
        SET photo_url = bp.local_photo, photo_attr = coalesce(bp.photo_attr, pk.photo_attr)
        FROM best_ph bp
        WHERE pk.id = bp.park_id;
    """)
    u_pks = cur.rowcount
    conn.commit()
    print(f"[WebP DB] updated species_catalog={u_cat}, region_species={u_reg}, park_species={u_pk}, parks={u_pks}", flush=True)
    conn.close()

if __name__ == "__main__":
    main()
