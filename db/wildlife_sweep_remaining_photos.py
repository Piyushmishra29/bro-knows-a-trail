#!/usr/bin/env python3
"""
Final 3-source CC/public-domain photo sweep for remaining species in
public.species_catalog where local_photo IS NULL:

  Stage 1: Crowd-free iNaturalist Research-Grade CC
           - rare (total_obs < 3) in batches of 10; any saturated batch
             (len(results) >= 195) promotes its misses to single-taxon lookup.
           - busy (total_obs >= 3) + promoted misses queried 1-by-1.
  Stage 2: Wikipedia REST summary + Wikimedia Commons extmetadata licence check
           (accepts ONLY CC0 / CC-BY* / Public domain; rejects fair-use/maps/SVGs).
  Stage 3: GBIF StillImage occurrence media (CC0 / CC-BY* / Public domain;
           prefers HUMAN_OBSERVATION/OBSERVATION over PRESERVED_SPECIMEN).

Downloads & converts to 420px WebP concurrently on 24 threads (rejecting any
image with min(w, h) < 120), then bulk-syncs species_catalog, region_species,
park_species, and parks strictly enforcing public.wl_free(photo_attr).
"""
import os
import re
import html
import json
import time
import urllib.request
import urllib.parse
import urllib.error
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor, as_completed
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
WIKI_FREE_RE = re.compile(r"^(CC0|CC[- ]BY|Public domain|PD\b)", re.I)
BAD_URL_RE = re.compile(r"\.(svg|pdf|tif|tiff)(\?|$)|/(map|range|distribution|logo|icon|flag|diagram|chart)[^/]*\.(png|jpe?g|webp)|(_|\b)(map|range|distribution|diagram|cladogram|herbarium_label)(\b|_)", re.I)
TAG_RE = re.compile(r"<[^>]+>")
BACKOFF_429 = (8, 18, 30, 45, 65, 90)


def medium_url(p):
    return p.get("medium_url") or (p.get("url") or "").replace("/square.", "/medium.") or None


def is_free_inat(p):
    if not p:
        return False
    lc = (p.get("license_code") or "").lower()
    attr = p.get("attribution") or ""
    return lc in RANK and bool(FREE_RE.search(attr)) and bool(medium_url(p))


def is_bad_url(url):
    if not url or not url.startswith("http"):
        return True
    return bool(BAD_URL_RE.search(url))


def strip_html(s):
    s = html.unescape(TAG_RE.sub(" ", s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s[:120]


def format_attr(author, lic_label, via):
    clean = re.sub(r"[,，]", " ", strip_html(author)).strip() or f"{via} contributor"
    lic = lic_label.strip()
    if re.search(r"cc0", lic, re.I):
        return f"(c) {clean}, no rights reserved (CC0) via {via}"
    if re.search(r"public domain|^pd\b", lic, re.I):
        return f"(c) {clean}, Public domain via {via}"
    return f"(c) {clean}, some rights reserved ({lic}) via {via}"


def parse_gbif_license(raw):
    if not raw:
        return None
    s = str(raw).strip().lower()
    if "publicdomain/zero" in s or s in ("cc0", "cc0_1_0", "cc0-1.0"):
        return "CC0"
    if "publicdomain/mark" in s or "public domain" in s:
        return "Public domain"
    m = re.search(r"licenses/(by(?:-nc)?(?:-sa)?(?:-nd)?)/([0-9.]+)", s)
    if m:
        return f"CC {m.group(1).upper()} {m.group(2)}"
    m2 = re.match(r"^(cc)[_-](by(?:[_-]nc)?(?:[_-]sa)?(?:[_-]nd)?)(?:[_-]([0-9_]+))?$", s)
    if m2:
        ver = (" " + m2.group(3).replace("_", ".")) if m2.group(3) else ""
        return f"CC {m2.group(2).replace('_', '-').upper()}{ver}"
    return None


def fetch_json(url, state=None, timeout=25):
    for i in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code == 429:
                if state is not None:
                    state["hits_429"] += 1
                    state["delay"] = min(1.5, state["delay"] + 0.15)
                wait = BACKOFF_429[min(i, len(BACKOFF_429) - 1)]
                print(f"  [429] backing off {wait}s...", flush=True)
                time.sleep(wait)
            elif e.code >= 500:
                time.sleep(2 * (i + 1))
            else:
                return None
        except Exception:
            time.sleep(2 * (i + 1))
    return None


def save_webp(tid, url, attr, src):
    dst = os.path.join(OUT, f"{tid}.webp")
    if os.path.exists(dst) and os.path.getsize(dst) > 400:
        return tid, url, attr, src, "skip"
    for i in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = r.read()
            im = Image.open(BytesIO(raw)).convert("RGB")
            if min(im.width, im.height) < 120:
                return tid, url, attr, src, "tiny"
            if im.width > 420:
                im = im.resize((420, max(1, int(im.height * 420 / im.width))), Image.LANCZOS)
            tmp = dst + ".tmp"
            im.save(tmp, "WEBP", quality=74, method=4)
            os.replace(tmp, dst)
            return tid, url, attr, src, "ok"
        except Exception:
            if i == 0:
                time.sleep(0.4)
    return tid, url, attr, src, "fail"


def extract_commons_title(img_url):
    # Matches .../commons/thumb/a/ab/FileName.jpg/640px-FileName.jpg or .../commons/a/ab/FileName.jpg
    m = re.search(r"/commons/thumb/[0-9a-f]/[0-9a-f]{2}/([^/]+)/", img_url)
    if m:
        return "File:" + urllib.parse.unquote(m.group(1))
    m2 = re.search(r"/commons/[0-9a-f]/[0-9a-f]{2}/([^/?#]+)", img_url)
    if m2:
        return "File:" + urllib.parse.unquote(m2.group(1))
    return None


def lookup_wikimedia(item):
    tid, sci = item
    u = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(sci.replace(" ", "_"))
    d = fetch_json(u, timeout=15)
    if not d:
        return None
    cand = (d.get("originalimage") or {}).get("source") or (d.get("thumbnail") or {}).get("source")
    if not cand or is_bad_url(cand):
        return None
    file_title = extract_commons_title(cand)
    if not file_title:
        return None
    api_u = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query",
        "titles": file_title,
        "prop": "imageinfo",
        "iiprop": "extmetadata|url",
        "iiurlwidth": 640,
        "format": "json",
    })
    cd = fetch_json(api_u, timeout=15)
    if not cd:
        return None
    pages = (cd.get("query") or {}).get("pages") or {}
    for pg in pages.values():
        ii = (pg.get("imageinfo") or [None])[0]
        if not ii:
            continue
        em = ii.get("extmetadata") or {}
        lic_short = strip_html((em.get("LicenseShortName") or {}).get("value", ""))
        if not WIKI_FREE_RE.search(lic_short):
            continue
        dl_url = ii.get("thumburl") or ii.get("url")
        if not dl_url or is_bad_url(dl_url):
            continue
        artist = (em.get("Artist") or {}).get("value", "") or (em.get("Credit") or {}).get("value", "")
        attr = format_attr(artist, lic_short, "Wikimedia Commons")
        if FREE_RE.search(attr):
            return tid, dl_url, attr, "Wikimedia"
    return None


def lookup_gbif(item):
    tid, sci = item
    u = "https://api.gbif.org/v1/occurrence/search?" + urllib.parse.urlencode({
        "scientificName": sci,
        "mediaType": "StillImage",
        "limit": 8,
    })
    d = fetch_json(u, timeout=15)
    if not d:
        return None
    candidates = []
    for occ in (d.get("results") or []):
        basis = (occ.get("basisOfRecord") or "").upper()
        pri = 0 if basis in ("HUMAN_OBSERVATION", "OBSERVATION", "MACHINE_OBSERVATION") else 1
        occ_lic = occ.get("license")
        for m in (occ.get("media") or []):
            mtype = (m.get("type") or "").lower()
            if mtype and mtype != "stillimage":
                continue
            url = m.get("identifier") or ""
            if is_bad_url(url):
                continue
            lic = parse_gbif_license(m.get("license")) or parse_gbif_license(occ_lic)
            if not lic:
                continue
            author = m.get("creator") or m.get("rightsHolder") or occ.get("recordedBy") or occ.get("institutionCode") or "GBIF contributor"
            attr = format_attr(author, lic, "GBIF")
            if FREE_RE.search(attr):
                candidates.append((pri, url, attr))
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0])
    _, url, attr = candidates[0]
    return tid, url, attr, "GBIF"


def main():
    t0 = time.time()
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()
    cur.execute("""
        SELECT taxon_id, sci_name, coalesce(total_obs, 0)
        FROM species_catalog
        WHERE local_photo IS NULL
        ORDER BY total_obs DESC NULLS LAST;
    """)
    todo = cur.fetchall()
    sci_map = {tid: sci for tid, sci, _ in todo}
    print(f"[Sweep] Starting 3-source CC/PD photo sweep for {len(todo)} remaining species...", flush=True)

    if not todo:
        print("[Sweep] Nothing to do!", flush=True)
        conn.close()
        return

    found = {}
    futures = []
    api_state = {"hits_429": 0, "delay": 0.68}

    with ThreadPoolExecutor(24) as dl_ex:
        # ── STAGE 1: Crowd-free iNaturalist Research-Grade CC ──
        rare = [tid for tid, _, obs in todo if obs < 3]
        busy = [tid for tid, _, obs in todo if obs >= 3]
        print(f"[Stage 1] iNaturalist RG CC: {len(rare)} rare (batch=10 w/ saturation promotion) + {len(busy)} busy (1-by-1)...", flush=True)

        promoted = []
        n_rb = (len(rare) + 9) // 10
        for b_idx, i in enumerate(range(0, len(rare), 10), 1):
            batch = rare[i:i + 10]
            bset = set(batch)
            params = {
                "taxon_id": ",".join(map(str, batch)),
                "photo_license": OBS_LIC,
                "quality_grade": "research",
                "photos": "true",
                "per_page": 200,
            }
            d = fetch_json("https://api.inaturalist.org/v1/observations?" + urllib.parse.urlencode(params), api_state)
            results = (d or {}).get("results") or []
            for o in results:
                tid = (o.get("taxon") or {}).get("id")
                if tid in bset and tid not in found:
                    for p in (o.get("photos") or []):
                        if is_free_inat(p):
                            url, attr = medium_url(p), p["attribution"]
                            found[tid] = (url, attr, "iNat_RG")
                            futures.append(dl_ex.submit(save_webp, tid, url, attr, "iNat_RG"))
                            break
            if len(results) >= 195:
                promoted.extend([t for t in batch if t not in found])
            if b_idx % 20 == 0 or b_idx == n_rb:
                print(f"  Stage 1a (rare): batch {b_idx}/{n_rb}, found={len(found)}, promoted={len(promoted)} · {time.time()-t0:.0f}s", flush=True)
            if b_idx < n_rb:
                time.sleep(api_state["delay"])

        busy_all = list(dict.fromkeys(busy + promoted))
        print(f"[Stage 1b] Single-taxon iNat RG lookup for {len(busy_all)} busy+promoted species...", flush=True)
        for idx, tid in enumerate(busy_all, 1):
            if tid in found:
                continue
            params = {
                "taxon_id": tid,
                "photo_license": OBS_LIC,
                "quality_grade": "research",
                "photos": "true",
                "order_by": "votes",
                "per_page": 3,
            }
            d = fetch_json("https://api.inaturalist.org/v1/observations?" + urllib.parse.urlencode(params), api_state)
            for o in ((d or {}).get("results") or []):
                for p in (o.get("photos") or []):
                    if is_free_inat(p):
                        url, attr = medium_url(p), p["attribution"]
                        found[tid] = (url, attr, "iNat_RG")
                        futures.append(dl_ex.submit(save_webp, tid, url, attr, "iNat_RG"))
                        break
                if tid in found:
                    break
            if idx % 20 == 0 or idx == len(busy_all):
                print(f"  Stage 1b (busy): {idx}/{len(busy_all)}, total_found={len(found)} · {time.time()-t0:.0f}s", flush=True)
            if idx < len(busy_all):
                time.sleep(api_state["delay"])

        # ── STAGE 2: Wikipedia + Wikimedia Commons ──
        rem2 = [(tid, sci_map[tid]) for tid, _, _ in todo if tid not in found]
        print(f"[Stage 2] Wikipedia + Wikimedia Commons for {len(rem2)} remaining species...", flush=True)
        s2_found = 0
        with ThreadPoolExecutor(6) as w_ex:
            wfuts = [w_ex.submit(lookup_wikimedia, it) for it in rem2]
            for idx, fut in enumerate(as_completed(wfuts), 1):
                res = fut.result()
                if res:
                    tid, url, attr, src = res
                    found[tid] = (url, attr, src)
                    s2_found += 1
                    futures.append(dl_ex.submit(save_webp, tid, url, attr, src))
                if idx % 100 == 0 or idx == len(rem2):
                    print(f"  Stage 2 (Wikimedia): {idx}/{len(rem2)}, found={s2_found}, total_found={len(found)} · {time.time()-t0:.0f}s", flush=True)

        # ── STAGE 3: GBIF StillImage CC0/CC-BY/CC-BY-NC ──
        rem3 = [(tid, sci_map[tid]) for tid, _, _ in todo if tid not in found]
        print(f"[Stage 3] GBIF CC/PD StillImage for {len(rem3)} remaining species...", flush=True)
        s3_found = 0
        with ThreadPoolExecutor(8) as g_ex:
            gfuts = [g_ex.submit(lookup_gbif, it) for it in rem3]
            for idx, fut in enumerate(as_completed(gfuts), 1):
                res = fut.result()
                if res:
                    tid, url, attr, src = res
                    found[tid] = (url, attr, src)
                    s3_found += 1
                    futures.append(dl_ex.submit(save_webp, tid, url, attr, src))
                if idx % 100 == 0 or idx == len(rem3):
                    print(f"  Stage 3 (GBIF): {idx}/{len(rem3)}, found={s3_found}, total_found={len(found)} · {time.time()-t0:.0f}s", flush=True)

        print(f"[Sweep] Waiting for {sum(1 for f in futures if not f.done())} remaining WebP downloads...", flush=True)
        rows = []
        src_counts = {"iNat_RG": 0, "Wikimedia": 0, "GBIF": 0}
        stats = {"ok": 0, "skip": 0, "tiny": 0, "fail": 0}
        for f in futures:
            tid, url, attr, src, st = f.result()
            stats[st] = stats.get(st, 0) + 1
            if st in ("ok", "skip"):
                rows.append((tid, url, attr))
                src_counts[src] = src_counts.get(src, 0) + 1

    print(f"[Sweep] WebP done: {stats} · saved_by_source={src_counts} · 429s={api_state['hits_429']}", flush=True)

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
        """, rows, template="(%s::int, %s::text, %s::text)", page_size=500)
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
        print(f"[Sweep DB] updated species_catalog={u_cat}, region_species={u_reg}, park_species={u_pk}, parks={u_pks}", flush=True)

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
    print(f"\n=== 3-SOURCE SWEEP DONE in {time.time()-t0:.0f}s === {cov}/{tot} ({100*cov/tot:.1f}%) with local CC/PD WebP", flush=True)
    conn.close()


if __name__ == "__main__":
    main()
