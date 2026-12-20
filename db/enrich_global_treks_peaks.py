#!/usr/bin/env python3
"""
Global trek & peak enrichment + verified CC0/CC-BY/CC-BY-SA/PD Wikimedia Commons photos.
Safe, resumable, idempotent, politely paced (429 Retry-After backoff).

Pass A (SQL — instant):
  1) Inherit verified park Wikipedia stories onto trails inside those parks lacking a story.
  2) Inherit verified place Wikipedia stories onto named trails within 2 km whose name contains the place name.
  3) Copy verified CC/PD place photos (kind='p') onto matching named trails (kind='t') within 1.5 km.

Pass B (Batched Wikipedia Action API — 40 titles/req + Commons imageinfo):
  - Top curated named trails (story IS NULL) & notable places/peaks (story IS NULL, ele_m DESC)
    across all countries (or --countries). Outdoor-keyword verified; inserts CC/PD photos into public.photos.

Pass C (Wikimedia Commons Geosearch — 0.01 deg grid cached, ThreadPoolExecutor(6)):
  - Finds verified CC0/CC-BY/CC-BY-SA/PD landscape photos near curated named trails & notable peaks
    that still have no photo in public.photos. Strictly rejects NC/ND, maps, logos, GIFs, buildings, etc.
"""
import argparse
import html
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-trails)"
FREE_RE = re.compile(r"^(CC0|CC[- ]BY|Public domain|PD\b)", re.I)
NONFREE_RE = re.compile(r"(NC|ND|non[- ]?commercial|no[- ]?deriv)", re.I)
BAD_IMG_RE = re.compile(
    r"(map|locator|coat|flag|logo|diagram|stamp|chart|banner|icon|svg|animation|gif|poster|plaque|seal|emblem|"
    r"sign|board|ticket|parking|toilet|office|station|bus|train|menu|food|plate|selfie|portrait|group\s*photo|grave|tomb)",
    re.I,
)
TAG_RE = re.compile(r"<[^>]+>")
OUTDOOR_RE = re.compile(
    r"\b(park|national|sanctuary|reserve|forest|wildlife|mountain|mount|mt\.|peak|summit|ridge|hill|valley|canyon|gorge|"
    r"pass|col|joch|passo|glacier|lake|river|waterfall|falls|cascade|cave|volcano|crater|fort|castle|monastery|temple|"
    r"ruins|trail|trek|hike|hiking|route|way|circuit|loop|hot\s+spring|island|cliff|plateau|meadow|range|alps|andes|"
    r"himalaya|rockies|cascades|sierra|pyrenees|dolomites|tatras|carpathian|caucasus|fjord|highland|biosphere|wilderness)\b",
    re.I,
)
PEAK_KINDS = ("peak", "peak / hike", "volcano", "glacier", "waterfall", "pass", "fort", "castle", "ruins", "cave", "hot_spring")

_rate_lock = threading.Lock()
_last_req = [0.0]


def strip_html(s):
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", s or ""))).strip()[:140]


def is_free_license(lic):
    if not lic:
        return False
    return bool(FREE_RE.search(lic)) and not bool(NONFREE_RE.search(lic))


def get_json(url, timeout=20, min_gap=0.06):
    for i in range(4):
        with _rate_lock:
            wait = min_gap - (time.time() - _last_req[0])
            if wait > 0:
                time.sleep(wait)
            _last_req[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                ra = e.headers.get("Retry-After")
                time.sleep(min(int(ra) if ra and ra.isdigit() else (4 + i * 4), 20))
                continue
            if e.code == 404:
                return None
            time.sleep(0.5 * (i + 1))
        except Exception:
            time.sleep(0.5 * (i + 1))
    return None


def wiki_batch_info(titles):
    out = {}
    if not titles:
        return out
    params = {
        "action": "query", "format": "json", "redirects": "1",
        "prop": "extracts|pageimages|info", "exintro": "1", "explaintext": "1",
        "exsentences": "5", "piprop": "name", "inprop": "url",
        "titles": "|".join(titles[:40]),
    }
    d = get_json("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params), timeout=25, min_gap=0.12)
    if not d:
        return out
    q = d.get("query") or {}
    alias = {x["to"]: x["from"] for x in (q.get("normalized") or [])}
    redir = {}
    for x in (q.get("redirects") or []):
        redir.setdefault(x["to"], []).append(x["from"])
    for pg in (q.get("pages") or {}).values():
        if pg.get("missing") is not None:
            continue
        ext = (pg.get("extract") or "").strip()
        if len(ext) < 60 or "may refer to:" in ext[:180].lower():
            continue
        t = pg.get("title") or ""
        info = {
            "title": t,
            "url": pg.get("fullurl") or f"https://en.wikipedia.org/wiki/{urllib.parse.quote(t.replace(' ', '_'))}",
            "extract": ext[:1100],
            "pageimage": pg.get("pageimage") or "",
        }
        out[t.lower()] = info
        for src in redir.get(t, []):
            out[src.lower()] = info
            if src in alias:
                out[alias[src].lower()] = info
        for k, v in alias.items():
            if k.lower() == t.lower():
                out[v.lower()] = info
    return out


def commons_batch_photos(filenames, width=800, min_w=500):
    out = {}
    clean = [f for f in filenames if f and not BAD_IMG_RE.search(f)]
    if not clean:
        return out
    params = {
        "action": "query", "format": "json",
        "titles": "|".join(f"File:{f}" for f in clean[:40]),
        "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": str(width),
    }
    d = get_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params), timeout=25, min_gap=0.12)
    if not d:
        return out
    q = d.get("query") or {}
    norm = {x["to"]: x["from"] for x in (q.get("normalized") or [])}
    for pg in (q.get("pages") or {}).values():
        ft = (pg.get("title") or "").replace("File:", "")
        if BAD_IMG_RE.search(ft):
            continue
        ii = (pg.get("imageinfo") or [None])[0]
        if not ii or (ii.get("mime") or "") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        if (ii.get("width") or 0) < min_w or (ii.get("height") or 0) < 300:
            continue
        em = ii.get("extmetadata") or {}
        lic = strip_html((em.get("LicenseShortName") or {}).get("value", ""))
        if not is_free_license(lic):
            continue
        author = strip_html((em.get("Artist") or {}).get("value", "")) or "Wikimedia Commons contributor"
        rec = {
            "thumb": ii.get("thumburl") or ii.get("url"),
            "page": ii.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/File:{urllib.parse.quote(ft.replace(' ', '_'))}",
            "title": ft.rsplit(".", 1)[0].replace("_", " ")[:120],
            "author": author[:80], "license": lic[:40],
        }
        out[ft.replace(" ", "_").lower()] = rec
        out[ft.lower()] = rec
        orig = norm.get(pg.get("title") or "")
        if orig:
            oft = orig.replace("File:", "")
            out[oft.replace(" ", "_").lower()] = rec
            out[oft.lower()] = rec
    return out


def commons_geosearch_cell(cell, radius=1500):
    lat, lon = cell
    params = {
        "action": "query", "generator": "geosearch",
        "ggscoord": f"{lat:.2f}|{lon:.2f}", "ggsradius": str(radius),
        "ggsnamespace": "6", "ggslimit": "8",
        "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "800", "format": "json",
    }
    d = get_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params), timeout=20, min_gap=0.10)
    if not d:
        return cell, None
    cands = []
    for pg in ((d.get("query") or {}).get("pages") or {}).values():
        ft = (pg.get("title") or "").replace("File:", "")
        if BAD_IMG_RE.search(ft):
            continue
        ii = (pg.get("imageinfo") or [None])[0]
        if not ii or (ii.get("mime") or "") not in ("image/jpeg", "image/webp", "image/png"):
            continue
        w, h = ii.get("width") or 0, ii.get("height") or 0
        if w < 500 or h < 300 or h > w * 1.4:
            continue
        em = ii.get("extmetadata") or {}
        lic = strip_html((em.get("LicenseShortName") or {}).get("value", ""))
        if not is_free_license(lic):
            continue
        author = strip_html((em.get("Artist") or {}).get("value", "")) or "Wikimedia Commons contributor"
        ratio_score = 1 if (1.1 <= w / h <= 2.2) else 0
        cands.append((ratio_score, w * h, {
            "thumb": ii.get("thumburl") or ii.get("url"),
            "page": ii.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/File:{urllib.parse.quote(ft.replace(' ', '_'))}",
            "title": ft.rsplit(".", 1)[0].replace("_", " ")[:120],
            "author": author[:80], "license": lic[:40],
        }))
    if not cands:
        return cell, None
    cands.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return cell, cands[0][2]


def pass_a_sql(conn, countries=None):
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")
    t0 = time.time()
    cf = "AND t.country = ANY(%s)" if countries else ""
    pa_args = (countries,) if countries else ()
    # 1. Park story inheritance
    cur.execute(f"""
        WITH ph AS (
            SELECT DISTINCT ON (name, country) name, country, story, wiki_title, wiki_url
            FROM public.parks WHERE story IS NOT NULL AND story <> ''
            ORDER BY name, country, area_km2 DESC NULLS LAST
        )
        UPDATE public.trails t
        SET story = 'Inside ' || ph.name || ': ' || ph.story,
            wiki_title = ph.wiki_title, wiki_url = ph.wiki_url
        FROM ph
        WHERE t.park_name = ph.name AND t.country = ph.country
          AND (t.story IS NULL OR t.story = '') {cf};
    """, pa_args)
    inh_pk = cur.rowcount
    conn.commit()

    # 2. Place story inheritance onto matching named trails within ~2 km
    cur.execute(f"""
        WITH m AS (
            SELECT DISTINCT ON (t.id) t.id AS tid, p.name AS pname, p.story, p.wiki_title, p.wiki_url
            FROM public.trails t
            JOIN public.places p
              ON p.country = t.country
             AND p.story IS NOT NULL AND p.story <> ''
             AND length(p.name) >= 5
             AND st_dwithin(p.geom, t.geom, 0.018)
             AND position(lower(p.name) in lower(t.name)) > 0
            WHERE t.named AND (t.story IS NULL OR t.story = '') {cf}
            ORDER BY t.id, length(p.name) DESC
        )
        UPDATE public.trails t
        SET story = 'Landmark along/near this route — ' || m.pname || ': ' || m.story,
            wiki_title = m.wiki_title, wiki_url = m.wiki_url
        FROM m WHERE t.id = m.tid;
    """, pa_args)
    inh_pl = cur.rowcount
    conn.commit()

    # 3. Copy verified CC/PD place photos onto matching named trails within ~1.5 km
    cur.execute(f"""
        WITH m AS (
            SELECT DISTINCT ON (t.id) t.id AS tid, ph.thumb, ph.page, ph.title, ph.author, ph.license
            FROM public.trails t
            JOIN public.places p
              ON p.country = t.country
             AND length(p.name) >= 5
             AND st_dwithin(p.geom, t.geom, 0.014)
             AND position(lower(p.name) in lower(t.name)) > 0
            JOIN public.photos ph ON ph.kind = 'p' AND ph.ref_id = p.id
            WHERE t.named
              AND NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind = 't' AND e.ref_id = t.id) {cf}
            ORDER BY t.id, ph.rank ASC, length(p.name) DESC
        )
        INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
        SELECT 't', m.tid, 1, m.thumb, m.page, m.title, m.author, m.license, 'Wikimedia Commons'
        FROM m;
    """, pa_args)
    cp_ph = cur.rowcount
    conn.commit()
    print(f"[Pass A SQL] inh_park_stories={inh_pk}, inh_place_stories={inh_pl}, copied_place_photos={cp_ph} ({time.time()-t0:.1f}s)", flush=True)


def pass_b_wiki(conn, countries, max_per_country):
    cur = conn.cursor()
    tot_t_st = tot_t_ph = tot_p_st = tot_p_ph = 0
    for country in countries:
        cl = country.lower()
        # Trails
        cur.execute("""
            SELECT id, name FROM public.trails
            WHERE country = %s AND named AND (story IS NULL OR story = '')
            ORDER BY (kind='osm hiking route') DESC, score DESC NULLS LAST, length_km DESC
            LIMIT %s;
        """, (country, max_per_country))
        tlist = cur.fetchall()
        tcand = list({re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip(): None for _, nm in tlist if len(nm.strip()) >= 5}.keys())
        twmap = {}
        for i in range(0, len(tcand), 40):
            twmap.update(wiki_batch_info(tcand[i:i + 40]))
        t_st, t_ph_t = 0, []
        for tid, nm in tlist:
            k = re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip().lower()
            info = twmap.get(k)
            if info and (cl in info["extract"].lower() or OUTDOOR_RE.search(info["extract"])):
                if OUTDOOR_RE.search(info["extract"]):
                    cur.execute("UPDATE public.trails SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s;",
                                (info["title"], info["url"], info["extract"], tid))
                    t_st += 1
                    if info.get("pageimage") and not BAD_IMG_RE.search(info["pageimage"]):
                        t_ph_t.append((tid, info["pageimage"]))
        conn.commit()
        tf = sorted({fn for _, fn in t_ph_t})
        tcm = {}
        for i in range(0, len(tf), 40):
            tcm.update(commons_batch_photos(tf[i:i + 40]))
        t_ph = 0
        for tid, fn in t_ph_t:
            r = tcm.get(fn.replace(" ", "_").lower()) or tcm.get(fn.lower())
            if r:
                cur.execute("""
                    INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                    SELECT 't', %s, 1, %s, %s, %s, %s, %s, 'Wikimedia Commons'
                    WHERE NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind='t' AND e.ref_id=%s AND e.thumb=%s);
                """, (tid, r["thumb"], r["page"], r["title"], r["author"], r["license"], tid, r["thumb"]))
                t_ph += cur.rowcount
        conn.commit()

        # Notable peaks/places
        cur.execute("""
            SELECT id, name FROM public.places
            WHERE country = %s AND (story IS NULL OR story = '') AND kind = ANY(%s)
            ORDER BY coalesce(ele_m, 0) DESC, (kind IN ('peak','peak / hike','volcano','glacier','waterfall')) DESC
            LIMIT %s;
        """, (country, list(PEAK_KINDS), max_per_country))
        plist = cur.fetchall()
        pcand = list({re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip(): None for _, nm in plist if len(nm.strip()) >= 5}.keys())
        pwmap = {}
        for i in range(0, len(pcand), 40):
            pwmap.update(wiki_batch_info(pcand[i:i + 40]))
        p_st, p_ph_t = 0, []
        for pid, nm in plist:
            k = re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip().lower()
            info = pwmap.get(k)
            if info and cl in info["extract"].lower() and OUTDOOR_RE.search(info["extract"]):
                cur.execute("UPDATE public.places SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s;",
                            (info["title"], info["url"], info["extract"], pid))
                p_st += 1
                if info.get("pageimage") and not BAD_IMG_RE.search(info["pageimage"]):
                    p_ph_t.append((pid, info["pageimage"]))
        conn.commit()
        pf = sorted({fn for _, fn in p_ph_t})
        pcm = {}
        for i in range(0, len(pf), 40):
            pcm.update(commons_batch_photos(pf[i:i + 40]))
        p_ph = 0
        for pid, fn in p_ph_t:
            r = pcm.get(fn.replace(" ", "_").lower()) or pcm.get(fn.lower())
            if r:
                cur.execute("""
                    INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                    SELECT 'p', %s, 1, %s, %s, %s, %s, %s, 'Wikimedia Commons'
                    WHERE NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind='p' AND e.ref_id=%s AND e.thumb=%s);
                """, (pid, r["thumb"], r["page"], r["title"], r["author"], r["license"], pid, r["thumb"]))
                p_ph += cur.rowcount
        conn.commit()

        tot_t_st += t_st; tot_t_ph += t_ph; tot_p_st += p_st; tot_p_ph += p_ph
        if t_st or p_st or t_ph or p_ph:
            print(f"[Pass B] {country}: trails=+{t_st}(ph=+{t_ph}) peaks/places=+{p_st}(ph=+{p_ph})", flush=True)
    print(f"[Pass B TOTAL] trails=+{tot_t_st}(ph=+{tot_t_ph}) peaks/places=+{tot_p_st}(ph=+{tot_p_ph})", flush=True)


def pass_c_geosearch(conn, geo_trails, geo_peaks, countries=None):
    cur = conn.cursor()
    cell_cache = {}

    def fetch_and_attach(kind_code, rows, label):
        unique_cells = sorted({(round(lat, 2), round(lon, 2)) for _, lat, lon in rows if (round(lat, 2), round(lon, 2)) not in cell_cache})
        print(f"[Pass C {label}] {len(rows)} targets across {len(unique_cells)} new 0.01-deg cells...", flush=True)
        done = 0
        t0 = time.time()
        with ThreadPoolExecutor(4) as ex:
            for cell, rec in ex.map(commons_geosearch_cell, unique_cells):
                cell_cache[cell] = rec
                done += 1
                if done % 500 == 0:
                    rate = done / max(1.0, time.time() - t0) * 60
                    print(f"  [Pass C {label}] {done}/{len(unique_cells)} cells ({rate:.0f} cells/min)", flush=True)
        ins = []
        for ref_id, lat, lon in rows:
            rec = cell_cache.get((round(lat, 2), round(lon, 2)))
            if rec:
                ins.append((kind_code, ref_id, 1, rec["thumb"], rec["page"], rec["title"], rec["author"], rec["license"], ref_id))
        added = 0
        for i in range(0, len(ins), 500):
            cur.executemany("""
                INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                SELECT %s, %s, %s, %s, %s, %s, %s, %s, 'Wikimedia Commons'
                WHERE NOT EXISTS (SELECT 1 FROM public.photos e WHERE e.kind=%s AND e.ref_id=%s);
            """, [(a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7], a[0], a[8]) for a in ins[i:i + 500]])
            added += cur.rowcount
            conn.commit()
        print(f"[Pass C {label}] inserted +{added} verified CC/PD photos!", flush=True)

    if geo_trails > 0:
        if countries:
            cur.execute("""
                SELECT t.id, st_y(st_centroid(st_envelope(t.geom))), st_x(st_centroid(st_envelope(t.geom)))
                FROM public.trails t
                WHERE t.named AND t.country = ANY(%s)
                  AND NOT EXISTS (SELECT 1 FROM public.photos ph WHERE ph.kind = 't' AND ph.ref_id = t.id)
                ORDER BY t.score DESC NULLS LAST, t.length_km DESC
                LIMIT %s;
            """, (countries, geo_trails))
        else:
            cur.execute("""
                SELECT t.id, st_y(st_centroid(st_envelope(t.geom))), st_x(st_centroid(st_envelope(t.geom)))
                FROM public.trails t
                WHERE t.named
                  AND NOT EXISTS (SELECT 1 FROM public.photos ph WHERE ph.kind = 't' AND ph.ref_id = t.id)
                ORDER BY t.score DESC NULLS LAST, t.length_km DESC
                LIMIT %s;
            """, (geo_trails,))
        _rows = cur.fetchall()
        conn.commit()
        fetch_and_attach("t", _rows, "trails")

    if geo_peaks > 0:
        if countries:
            cur.execute("""
                SELECT p.id, st_y(p.geom), st_x(p.geom)
                FROM public.places p
                WHERE p.kind = ANY(%s) AND p.country = ANY(%s)
                  AND NOT EXISTS (SELECT 1 FROM public.photos ph WHERE ph.kind = 'p' AND ph.ref_id = p.id)
                ORDER BY coalesce(p.ele_m, 0) DESC, (p.story IS NOT NULL AND p.story <> '') DESC
                LIMIT %s;
            """, (list(PEAK_KINDS), countries, geo_peaks))
        else:
            cur.execute("""
                SELECT p.id, st_y(p.geom), st_x(p.geom)
                FROM public.places p
                WHERE p.kind = ANY(%s)
                  AND NOT EXISTS (SELECT 1 FROM public.photos ph WHERE ph.kind = 'p' AND ph.ref_id = p.id)
                ORDER BY coalesce(p.ele_m, 0) DESC, (p.story IS NOT NULL AND p.story <> '') DESC
                LIMIT %s;
            """, (list(PEAK_KINDS), geo_peaks))
        _rows = cur.fetchall()
        conn.commit()
        fetch_and_attach("p", _rows, "peaks")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--countries", help="Comma-separated country list")
    ap.add_argument("--max-per-country", type=int, default=2000)
    ap.add_argument("--geo-trails", type=int, default=15000)
    ap.add_argument("--geo-peaks", type=int, default=15000)
    ap.add_argument("--skip-sql", action="store_true")
    ap.add_argument("--skip-wiki", action="store_true")
    ap.add_argument("--skip-geo", action="store_true")
    args = ap.parse_args()

    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    with conn.cursor() as _c:
        _c.execute("SET max_parallel_workers_per_gather = 0;")
    conn.commit()
    try:
        countries = [c.strip() for c in args.countries.split(",") if c.strip()] if args.countries else None
        if not args.skip_sql:
            pass_a_sql(conn, countries)
        if not args.skip_wiki:
            target_c = countries
            if not target_c:
                cur = conn.cursor()
                cur.execute("SELECT DISTINCT country FROM public.trails WHERE country IS NOT NULL ORDER BY 1;")
                target_c = [r[0] for r in cur.fetchall()]
            pass_b_wiki(conn, target_c, args.max_per_country)
        if not args.skip_geo:
            pass_c_geosearch(conn, args.geo_trails, args.geo_peaks, countries)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
