#!/usr/bin/env python3
"""
Enrich Mongolia with 100% real open data:
  1. Wikivoyage Mongolia travel note -> public.region_guides
  2. Wikipedia REST summaries (CC BY-SA) -> public.parks, top named public.trails,
     top named public.places (peaks, glaciers, monasteries, waterfalls, volcanoes)
  3. NASA POWER 30-year climate normals -> Mongolia public.parks (matching trails/places)
  4. Verified freely licensed Wikimedia Commons photos (CC BY* / CC0 / Public domain)
     -> public.photos (preserving all existing rows!)
  5. Download 1 crisp CC/PD Mongolia mountain landscape photo -> db/web/photos/r-mg.jpg
     and r-mg.jpg.webp (1200px max width), printing exact attribution JSON for app.js.
"""
import os
import re
import html
import json
import time
import urllib.request
import urllib.parse
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
CDIR = os.path.join(HERE, "data", "climate")
PDIR = os.path.join(HERE, "web", "photos")
os.makedirs(CDIR, exist_ok=True)
os.makedirs(PDIR, exist_ok=True)
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-trails)"
FREE_RE = re.compile(r"^(CC0|CC[- ]BY|Public domain|PD\b)", re.I)
TAG_RE = re.compile(r"<[^>]+>")
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
MNAME = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def strip_html(s):
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", s or ""))).strip()[:140]


def get_json(url, timeout=15):
    for i in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))
        except Exception:
            if i == 0:
                time.sleep(0.5)
    return None


def wiki_summary(title):
    u = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title.replace(" ", "_"))
    d = get_json(u)
    if not d or d.get("type") == "disambiguation":
        return None
    ext = (d.get("extract") or "").strip()
    if len(ext) < 60:
        return None
    url = ((d.get("content_urls") or {}).get("desktop") or {}).get("page") or ""
    return d.get("title") or title, url, ext[:1100]


def wiki_search_summary(query):
    s = get_json("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "list": "search", "srsearch": f"{query} Mongolia", "srlimit": 2, "format": "json"
    }))
    for hit in ((s or {}).get("query") or {}).get("search") or []:
        t = hit.get("title") or ""
        if t:
            res = wiki_summary(t)
            if res and ("mongol" in res[2].lower() or any(w in res[2].lower() for w in ("mountain", "park", "peak", "valley", "monastery", "river", "lake", "glacier", "volcano"))):
                return res
    return None


def commons_photo(query):
    d = get_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": f"{query} Mongolia filetype:bitmap",
        "gsrnamespace": 6, "gsrlimit": 5, "prop": "imageinfo",
        "iiprop": "url|size|extmetadata", "iiurlwidth": 800, "format": "json"
    }))
    pages = ((d or {}).get("query") or {}).get("pages") or {}
    for pg in pages.values():
        title = pg.get("title") or ""
        if re.search(r"(map|locator|coat|flag|logo|diagram|stamp|chart)", title, re.I):
            continue
        ii = (pg.get("imageinfo") or [None])[0]
        if not ii:
            continue
        if (ii.get("width") or 0) < 600 or (ii.get("height") or 0) < 350:
            continue
        em = ii.get("extmetadata") or {}
        lic = strip_html((em.get("LicenseShortName") or {}).get("value", ""))
        if not FREE_RE.search(lic):
            continue
        thumb = ii.get("thumburl") or ii.get("url")
        page = ii.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"
        author = strip_html((em.get("Artist") or {}).get("value", "")) or "Wikimedia Commons contributor"
        return {
            "thumb": thumb, "page": page, "title": title.replace("File:", "").rsplit(".", 1)[0][:120],
            "author": author[:80], "license": lic[:40], "url": ii.get("url") or thumb
        }
    return None


def fetch_nasa_cell(lat, lon):
    p = os.path.join(CDIR, f"p_{lat}_{lon}.json")
    if os.path.exists(p):
        return json.load(open(p))
    url = f"https://power.larc.nasa.gov/api/temporal/climatology/point?parameters=T2M_MAX,T2M_MIN,PRECTOTCORR&community=RE&longitude={lon}&latitude={lat}&format=JSON"
    d = get_json(url, timeout=25)
    if not d:
        return None
    parm = d["properties"]["parameter"]
    rec = {
        "elev_m": float(d["geometry"]["coordinates"][2]),
        "tmin": [round(float(parm["T2M_MIN"][m]), 1) for m in MONTHS],
        "tmax": [round(float(parm["T2M_MAX"][m]), 1) for m in MONTHS],
        "rain": [round(float(parm["PRECTOTCORR"][m]) * 30.4, 0) for m in MONTHS],
    }
    json.dump(rec, open(p, "w"))
    return rec


def best_window(clim):
    good = []
    for i, (tmin, tmax, rain) in enumerate(clim):
        sc = 0
        if 4 <= tmax <= 27: sc += 3
        elif 0 <= tmax <= 32: sc += 1
        elif tmax > 34 or tmax < -4: sc -= 2
        if rain <= 60: sc += 3
        elif rain <= 130: sc += 1
        elif rain >= 220: sc -= 3
        if tmin >= -5: sc += 1
        good.append((i, sc))
    ok = sorted({x[0] for x in good if x[1] >= 4}) or sorted(x[0] for x in sorted(good, key=lambda z: -z[1])[:3])
    ranges = []
    s = e = ok[0]
    for m in ok[1:]:
        if m == e + 1: e = m
        else: ranges.append((s, e)); s = e = m
    ranges.append((s, e))
    bm = ", ".join(MNAME[a] if a == b else f"{MNAME[a]}-{MNAME[b]}" for a, b in ranges)
    tmin_b = min(clim[m][0] for m in ok); tmax_b = max(clim[m][1] for m in ok)
    wet_m = max(range(12), key=lambda i: clim[i][2])
    note = f"Typically driest/clearest in {bm} ({tmin_b:.0f}–{tmax_b:.0f}°C). Wettest around {MNAME[wet_m]} (~{clim[wet_m][2]:.0f} mm/mo). Source: NASA POWER 30-yr climatology."
    return bm, note


def download_region_photo():
    for q in ("Altai Tavan Bogd", "Gorkhi-Terelj National Park", "Khövsgöl Nuur", "Tsambagarav"):
        ph = commons_photo(q)
        if not ph:
            continue
        try:
            req = urllib.request.Request(ph["thumb"], headers={"User-Agent": UA})
            raw = urllib.request.urlopen(req, timeout=20).read()
            im = Image.open(BytesIO(raw)).convert("RGB")
            if im.width < 600:
                continue
            if im.width > 1200:
                im = im.resize((1200, int(im.height * 1200 / im.width)), Image.LANCZOS)
            jpg_p = os.path.join(PDIR, "r-mg.jpg")
            webp_p = os.path.join(PDIR, "r-mg.jpg.webp")
            im.save(jpg_p, "JPEG", quality=82, optimize=True)
            im.save(webp_p, "WEBP", quality=78, method=4)
            meta = {"by": ph["author"], "lic": ph["license"], "url": ph["page"], "t": ph["title"]}
            print(f"[RegionPhoto] Saved r-mg.jpg & r-mg.jpg.webp ({im.size[0]}x{im.size[1]}) -> {json.dumps(meta)}", flush=True)
            return meta
        except Exception:
            continue
    return None


def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()

    # 1. Wikivoyage region guide for Mongolia
    wv = get_json("https://en.wikivoyage.org/api/rest_v1/page/summary/Mongolia")
    if wv and (wv.get("extract") or "").strip():
        ext = wv["extract"].strip()[:1000]
        cur.execute("DELETE FROM public.region_guides WHERE collection = 'Mongolia';")
        cur.execute("""
            INSERT INTO public.region_guides (collection, country, title, url, summary, source)
            VALUES ('Mongolia', 'Mongolia', 'Mongolia', 'https://en.wikivoyage.org/wiki/Mongolia', %s, 'Wikivoyage (CC BY-SA)')
        """, (ext,))
        conn.commit()
        print(f"[Guide] Saved Mongolia Wikivoyage guide ({len(ext)} chars)", flush=True)

    # 2. NASA POWER climate on Mongolia parks
    cur.execute("SELECT id, round(st_y(st_centroid(st_envelope(geom)))::numeric,0)::int, round(st_x(st_centroid(st_envelope(geom)))::numeric,0)::int FROM public.parks WHERE country='Mongolia' AND climate_monthly IS NULL;")
    p_clim = cur.fetchall()
    cells = {(r[1], r[2]) for r in p_clim}
    cmap = {}
    for lat, lon in cells:
        rec = fetch_nasa_cell(lat, lon)
        if rec:
            cmap[(lat, lon)] = rec
    for pid, lat, lon in p_clim:
        rec = cmap.get((lat, lon))
        if not rec:
            continue
        clim = [[rec["tmin"][i], rec["tmax"][i], int(round(rec["rain"][i]))] for i in range(12)]
        bm, note = best_window(clim)
        cur.execute("UPDATE public.parks SET climate_monthly=%s::jsonb, best_months=%s, best_time_note=%s WHERE id=%s", (json.dumps(clim), bm, note, pid))
    conn.commit()
    print(f"[ParksClimate] Updated {len(p_clim)} Mongolia parks with NASA POWER climate", flush=True)

    # 3. Wikipedia stories for Mongolia parks (top 40 by area/kind)
    cur.execute("SELECT id, name FROM public.parks WHERE country='Mongolia' AND (story IS NULL OR story='') ORDER BY prio, area_km2 DESC LIMIT 45;")
    pk_todo = cur.fetchall()
    pk_done = 0
    for pid, nm in pk_todo:
        res = wiki_summary(nm) or wiki_search_summary(nm)
        if res:
            t, u, ext = res
            cur.execute("UPDATE public.parks SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s", (t, u, ext, pid))
            pk_done += 1
        time.sleep(0.12)
    conn.commit()
    print(f"[ParksWiki] Added {pk_done}/{len(pk_todo)} Wikipedia stories to Mongolia parks", flush=True)

    # 4. Wikipedia stories + Commons CC photos for top named Mongolia trails & places
    cur.execute("""
        SELECT id, name FROM public.trails
        WHERE country='Mongolia' AND (story IS NULL OR story='')
          AND kind='osm hiking route'
        ORDER BY length_km DESC LIMIT 40;
    """)
    tr_todo = cur.fetchall()
    tr_wiki = tr_ph = 0
    for tid, nm in tr_todo:
        if "route" not in nm.lower() or len(nm) > 22:
            res = wiki_summary(nm)
            if res:
                t, u, ext = res
                cur.execute("UPDATE public.trails SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s", (t, u, ext, tid))
                tr_wiki += 1
        cur.execute("SELECT count(*) FROM public.photos WHERE kind='t' AND ref_id=%s", (tid,))
        if cur.fetchone()[0] == 0:
            ph = commons_photo(nm)
            if ph:
                cur.execute("""
                    INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                    VALUES ('t', %s, 1, %s, %s, %s, %s, %s, 'Wikimedia Commons')
                """, (tid, ph["thumb"], ph["page"], ph["title"], ph["author"], ph["license"]))
                tr_ph += 1
        time.sleep(0.15)
    conn.commit()
    print(f"[TrailsWiki] Added {tr_wiki} trail stories & {tr_ph} Wikimedia photos", flush=True)

    cur.execute("""
        SELECT id, name, kind FROM public.places
        WHERE country='Mongolia' AND kind IN ('peak','volcano','glacier','waterfall','monastery','cave','hot_spring')
        ORDER BY (kind IN ('peak','volcano','glacier','waterfall','monastery')) DESC, ele_m DESC NULLS LAST
        LIMIT 80;
    """)
    pl_todo = cur.fetchall()
    pl_wiki = pl_ph = 0
    for pid, nm, kind in pl_todo:
        res = wiki_summary(nm) or (wiki_search_summary(nm) if kind in ("peak", "volcano", "glacier", "monastery") else None)
        if res:
            t, u, ext = res
            cur.execute("UPDATE public.places SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s", (t, u, ext, pid))
            pl_wiki += 1
        cur.execute("SELECT count(*) FROM public.photos WHERE kind='p' AND ref_id=%s", (pid,))
        if cur.fetchone()[0] == 0:
            ph = commons_photo(nm)
            if ph:
                cur.execute("""
                    INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                    VALUES ('p', %s, 1, %s, %s, %s, %s, %s, 'Wikimedia Commons')
                """, (pid, ph["thumb"], ph["page"], ph["title"], ph["author"], ph["license"]))
                pl_ph += 1
        time.sleep(0.15)
    conn.commit()
    print(f"[PlacesWiki] Added {pl_wiki} place stories & {pl_ph} Wikimedia photos", flush=True)

    # 5. Inherit park stories onto trails inside those Mongolia parks
    cur.execute("""
        WITH ph AS (
            SELECT DISTINCT ON (name, country) name, country, story, wiki_title, wiki_url
            FROM public.parks WHERE country='Mongolia' AND story IS NOT NULL AND story <> ''
            ORDER BY name, country, area_km2 DESC
        )
        UPDATE public.trails t
        SET story = 'Inside ' || ph.name || ': ' || ph.story,
            wiki_title = ph.wiki_title, wiki_url = ph.wiki_url
        FROM ph
        WHERE t.country='Mongolia' AND t.park_name = ph.name AND (t.story IS NULL OR t.story = '');
    """)
    print(f"[Inherit] Inherited park stories onto {cur.rowcount} Mongolia trails", flush=True)
    conn.commit()

    # 6. Download r-mg.jpg & r-mg.jpg.webp
    download_region_photo()
    conn.close()


if __name__ == "__main__":
    main()
