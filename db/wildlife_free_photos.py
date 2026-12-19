#!/usr/bin/env python3
"""Find a freely licensed photo for every species that has none.

Looks first at the other iNaturalist taxon photos (30 species per request), then at
research-grade observations with a Creative Commons / CC0 photo licence. Saves a 420px
WebP under web/wildlife/img/<taxon_id>.webp, records the attribution, and writes every
change to data/wildlife_free_photos.tsv so the same rows can be applied to another
database. Resumable; only touches species whose local_photo is null.
"""
import os, sys, time, json, csv, urllib.request, urllib.parse
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "web", "wildlife", "img")
TSV = os.path.join(HERE, "data", "wildlife_free_photos.tsv")
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online)"
FREE = ("cc0", "cc-by", "cc-by-sa", "cc-by-nc", "cc-by-nc-sa", "cc-by-nd", "cc-by-nc-nd", "pd")
RANK = {c: i for i, c in enumerate(FREE)}

def get(url):
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except Exception as e:
            time.sleep(3 + 6 * i)
    return None

def medium(p):
    u = p.get("medium_url") or (p.get("url") or "").replace("/square.", "/medium.")
    return u or None

def save(tid, url):
    dst = os.path.join(OUT, f"{tid}.webp")
    for i in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=25) as r:
                raw = r.read()
            im = Image.open(BytesIO(raw)).convert("RGB")
            if im.width > 420:
                im = im.resize((420, max(1, int(im.height * 420 / im.width))), Image.LANCZOS)
            im.save(dst + ".tmp", "WEBP", quality=74, method=4)
            os.replace(dst + ".tmp", dst)
            return True
        except Exception:
            time.sleep(0.5)
    return False

def main():
    db = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = db.cursor()
    cur.execute("select taxon_id from species_catalog where local_photo is null order by total_obs desc nulls last")
    todo = [r[0] for r in cur.fetchall()]
    print("species without a photo:", len(todo), flush=True)
    found = {}
    for i in range(0, len(todo), 30):
        d = get("https://api.inaturalist.org/v1/taxa/" + ",".join(map(str, todo[i:i + 30])))
        for t in (d or {}).get("results", []):
            best = None
            for k, tp in enumerate(t.get("taxon_photos") or []):
                p = tp.get("photo") or {}
                lc = (p.get("license_code") or "").lower()
                if lc in RANK and medium(p) and p.get("attribution"):
                    best = (medium(p), p["attribution"]); break
            if best: found[t["id"]] = best
        time.sleep(1.1)
        if (i // 30) % 20 == 0: print(f"  taxon photos {i + 30}/{len(todo)} found {len(found)}", flush=True)
    rest = [t for t in todo if t not in found]
    print("taxon photos found", len(found), "; trying observations for", len(rest), flush=True)
    lic = ",".join(c for c in FREE if c != "pd")
    for n, tid in enumerate(rest):
        d = get("https://api.inaturalist.org/v1/observations?" + urllib.parse.urlencode(
            {"taxon_id": tid, "photo_license": lic, "quality_grade": "research", "photos": "true",
             "order_by": "votes", "per_page": 3}))
        for o in (d or {}).get("results", []):
            hit = None
            for p in o.get("photos") or []:
                if (p.get("license_code") or "").lower() in RANK and medium(p) and p.get("attribution"):
                    hit = (medium(p), p["attribution"]); break
            if hit: found[tid] = hit; break
        time.sleep(1.1)
        if n % 100 == 0: print(f"  observations {n}/{len(rest)} found {len(found)}", flush=True)
    print("total found", len(found), "; downloading", flush=True)
    with ThreadPoolExecutor(8) as ex:
        ok = dict(zip(found, ex.map(lambda kv: save(kv[0], kv[1][0]), found.items())))
    rows = [(tid, u, a) for tid, (u, a) in found.items() if ok.get(tid)]
    os.makedirs(os.path.dirname(TSV), exist_ok=True)
    with open(TSV, "w", newline="") as f:
        csv.writer(f, delimiter="\t").writerows(rows)
    for tid, u, a in rows:
        cur.execute("update species_catalog set orig_photo_url=%s, local_photo='img/'||taxon_id||'.webp', photo_attr=%s "
                    "where taxon_id=%s and local_photo is null and public.wl_free(%s)", (u, a, tid, a))
    db.commit()
    print("saved", len(rows), "of", len(todo), "; still without a photo:", len(todo) - len(rows), flush=True)

if __name__ == "__main__":
    main()
