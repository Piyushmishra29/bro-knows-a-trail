#!/usr/bin/env python3
"""
Enrich 13 African countries with 100% real open data (Task 2C):
  1. Wikivoyage travel summaries -> public.region_guides (ON CONFLICT DO NOTHING)
  2. NASA POWER 30-year climate normals -> public.parks (where climate_monthly IS NULL)
  3. Wikipedia REST summaries (CC BY-SA) -> public.parks (+ inherit onto park trails),
     top 40 named trails/country, top 50 notable places/country
  4. Verified freely licensed Wikimedia Commons photos (CC0 / CC BY* / Public domain / PD only)
     -> public.photos (omits id so serial sequence assigns safely)
  5. Download 13 crisp CC/PD landscape JPEG hero photos (1200px max width, .jpg + .jpg.webp,
     strict mime=='image/jpeg', w>=1000, 1.25<=w/h<=2.2) into db/web/photos/r-*.jpg(.webp).
"""
import argparse
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import psycopg2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
CDIR = os.path.join(HERE, "data", "climate")
PDIR = os.path.join(HERE, "web", "photos")
META_OUT = os.path.join(HERE, "data", "africa_hero_meta.json")
os.makedirs(CDIR, exist_ok=True)
os.makedirs(PDIR, exist_ok=True)
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-trails)"
FREE_RE = re.compile(r"^(CC0|CC[- ]BY|Public domain|PD\b)", re.I)
TAG_RE = re.compile(r"<[^>]+>")
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
MNAME = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

COUNTRY_META = {
    "Morocco": {
        "photo_code": "r-ma",
        "match_words": ("morocco", "moroccan", "atlas", "toubkal", "rif", "todra", "dades", "mgoun", "m'goun", "mountain", "park", "gorge", "valley", "pass", "peak", "desert"),
        "hero_wiki_titles": ("Toubkal", "Todgha Gorge", "High Atlas", "Toubkal National Park"),
        "hero_queries": ("Mount Toubkal High Atlas Morocco", "Todra Gorge Morocco", "High Atlas Mountains Morocco"),
    },
    "Tanzania": {
        "photo_code": "r-tz",
        "match_words": ("tanzania", "kilimanjaro", "meru", "serengeti", "ngorongoro", "usambara", "udzungwa", "mahale", "mountain", "park", "crater", "volcano", "peak", "forest", "reserve"),
        "hero_wiki_titles": ("Mount Kilimanjaro", "Ngorongoro Conservation Area", "Serengeti National Park", "Mount Meru (Tanzania)"),
        "hero_queries": ("Mount Kilimanjaro Tanzania", "Ngorongoro Crater Tanzania", "Serengeti landscape Tanzania"),
    },
    "Kenya": {
        "photo_code": "r-ke",
        "match_words": ("kenya", "kenyan", "aberdare", "hell's gate", "longonot", "elgon", "rift", "mountain", "park", "gorge", "volcano", "peak", "forest", "reserve", "lake"),
        "hero_wiki_titles": ("Mount Kenya", "Hell's Gate National Park", "Mount Longonot", "Aberdare National Park"),
        "hero_queries": ("Mount Kenya landscape", "Hell's Gate National Park Kenya", "Mount Longonot crater Kenya"),
    },
    "South Africa": {
        "photo_code": "r-za",
        "match_words": ("south africa", "cape", "table mountain", "drakensberg", "cederberg", "tsitsikamma", "kruger", "blyde", "swartberg", "mountain", "park", "nature reserve", "canyon", "pass", "peak", "trail"),
        "hero_wiki_titles": ("Table Mountain", "Drakensberg", "Blyde River Canyon", "Tsitsikamma National Park"),
        "hero_queries": ("Drakensberg Amphitheatre South Africa", "Table Mountain Cape Town", "Blyde River Canyon South Africa"),
    },
    "Ethiopia": {
        "photo_code": "r-et",
        "match_words": ("ethiopia", "ethiopian", "simien", "semien", "bale", "ras dashen", "erta ale", "danakil", "lalibela", "tigray", "mountain", "park", "plateau", "volcano", "peak", "valley", "highlands"),
        "hero_wiki_titles": ("Simien Mountains National Park", "Bale Mountains National Park", "Ras Dashen", "Simien Mountains"),
        "hero_queries": ("Simien Mountains Ethiopia", "Bale Mountains National Park Ethiopia", "Ras Dashen Ethiopia"),
    },
    "Uganda": {
        "photo_code": "r-ug",
        "match_words": ("uganda", "ugandan", "rwenzori", "ruwenzori", "bwindi", "mgahinga", "elgon", "sipi", "virunga", "kibale", "kidepo", "mountain", "park", "forest", "waterfall", "peak", "glacier"),
        "hero_wiki_titles": ("Rwenzori Mountains National Park", "Bwindi Impenetrable National Park", "Rwenzori Mountains", "Sipi Falls"),
        "hero_queries": ("Rwenzori Mountains Uganda", "Bwindi Impenetrable Forest Uganda", "Sipi Falls Uganda"),
    },
    "Namibia": {
        "photo_code": "r-na",
        "match_words": ("namibia", "namibian", "fish river", "sossusvlei", "deadvlei", "spitzkoppe", "brandberg", "waterberg", "naukluft", "etosha", "namib", "canyon", "desert", "dune", "mountain", "park"),
        "hero_wiki_titles": ("Fish River Canyon", "Spitzkoppe", "Sossusvlei", "Namib-Naukluft National Park"),
        "hero_queries": ("Fish River Canyon Namibia", "Spitzkoppe Namibia", "Sossusvlei Namibia"),
    },
    "Rwanda": {
        "photo_code": "r-rw",
        "match_words": ("rwanda", "rwandan", "volcanoes", "virunga", "nyungwe", "akagera", "karisimbi", "bisoke", "kivu", "gishwati", "mountain", "park", "forest", "volcano", "peak", "lake"),
        "hero_wiki_titles": ("Nyungwe National Park", "Virunga Mountains", "Mount Sabyinyo", "Lake Kivu", "Volcanoes National Park"),
        "hero_queries": ("Volcanoes National Park Rwanda", "Nyungwe", "Virunga Mountains Rwanda", "Mount Karisimbi", "Musanze Rwanda mountains"),
    },
    "Lesotho": {
        "photo_code": "r-ls",
        "match_words": ("lesotho", "basotho", "maloti", "maluti", "drakensberg", "sani pass", "sehlabathebe", "tsehlanyane", "maletsunyane", "thabana ntlenyana", "mountain", "park", "pass", "waterfall", "plateau"),
        "hero_wiki_titles": ("Sani Pass", "Maletsunyane Falls", "Maloti-Drakensberg Park", "Sehlabathebe National Park"),
        "hero_queries": ("Sani Pass Lesotho", "Maletsunyane Falls Lesotho", "Maloti Mountains Lesotho"),
    },
    "Malawi": {
        "photo_code": "r-mw",
        "match_words": ("malawi", "malawian", "mulanje", "sapitwa", "zomba", "nyika", "dedza", "liwonde", "majete", "livingstonia", "mountain", "park", "plateau", "peak", "forest", "lake"),
        "hero_wiki_titles": ("Zomba Plateau", "Nyika National Park", "Sapitwa Peak", "Lake Malawi National Park"),
        "hero_queries": ("Mulanje mountain landscape", "Zomba Plateau Malawi", "Nyika Plateau Malawi"),
    },
    "Mauritius": {
        "photo_code": "r-mu",
        "match_words": ("mauritius", "mauritian", "le morne", "brabant", "black river", "gorges", "pieter both", "le pouce", "chamarel", "tamarind", "mountain", "park", "peak", "waterfall", "forest"),
        "hero_wiki_titles": ("Le Morne Brabant", "Black River Gorges National Park", "Pieter Both", "Le Pouce"),
        "hero_queries": ("Le Morne Brabant Mauritius", "Black River Gorges National Park Mauritius", "Pieter Both Mauritius"),
    },
    "Seychelles": {
        "photo_code": "r-sc",
        "match_words": ("seychelles", "mahe", "mahé", "praslin", "la digue", "morne seychellois", "copolia", "vallee de mai", "vallée de mai", "mountain", "park", "forest", "island", "granite", "peak"),
        "hero_wiki_titles": ("Morne Seychellois National Park", "Vallée de Mai", "Mahé, Seychelles", "Morne Seychellois"),
        "hero_queries": ("Morne Seychellois Seychelles", "Mahe Seychelles mountains", "Vallee de Mai Praslin Seychelles"),
    },
    "Cape Verde": {
        "photo_code": "r-cv",
        "match_words": ("cape verde", "cabo verde", "santo antão", "santo antao", "fogo", "pico do fogo", "santiago", "são vicente", "paul", "caldeira", "volcano", "mountain", "park", "valley", "peak", "island"),
        "hero_wiki_titles": ("Pico do Fogo", "Santo Antão, Cape Verde", "Paul, Cape Verde", "Fogo, Cape Verde"),
        "hero_queries": ("Santo Antao Cape Verde", "Pico do Fogo Cape Verde", "Paul Valley Santo Antao"),
    },
}

DEFAULT_COUNTRIES = list(COUNTRY_META.keys())


def strip_html(s):
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", s or ""))).strip()[:140]


def get_json(url, timeout=15):
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = int(e.headers.get("Retry-After") or (3 + i * 3))
                time.sleep(min(wait, 15))
                continue
            if e.code == 404:
                return None
            time.sleep(0.6 * (i + 1))
        except Exception:
            time.sleep(0.6 * (i + 1))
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


def wiki_search_summary(query, country, match_words):
    s = get_json("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "list": "search", "srsearch": f"{query} {country}", "srlimit": 2, "format": "json"
    }))
    for hit in ((s or {}).get("query") or {}).get("search") or []:
        t = hit.get("title") or ""
        if t:
            res = wiki_summary(t)
            if res and any(w in res[2].lower() for w in match_words):
                return res
    return None


def commons_photo(query, country, min_w=600, min_h=350):
    q = query if country.lower() in query.lower() else f"{query} {country}"
    d = get_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": f"{q} filetype:bitmap",
        "gsrnamespace": 6, "gsrlimit": 6, "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1000, "format": "json"
    }))
    pages = ((d or {}).get("query") or {}).get("pages") or {}
    for pg in pages.values():
        title = pg.get("title") or ""
        if re.search(r"(map|locator|coat|flag|logo|diagram|stamp|chart|banner|icon|svg)", title, re.I):
            continue
        ii = (pg.get("imageinfo") or [None])[0]
        if not ii:
            continue
        w = ii.get("width") or 0
        h = ii.get("height") or 0
        if w < min_w or h < min_h:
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
            "author": author[:80], "license": lic[:40], "url": ii.get("url") or thumb, "w": w, "h": h,
        }
    return None


def fetch_nasa_cell(lat, lon):
    p = os.path.join(CDIR, f"p_{lat}_{lon}.json")
    if os.path.exists(p):
        try:
            return json.load(open(p))
        except Exception:
            pass
    url = (
        f"https://power.larc.nasa.gov/api/temporal/climatology/point?"
        f"parameters=T2M_MAX,T2M_MIN,PRECTOTCORR&community=RE&longitude={lon}&latitude={lat}&format=JSON"
    )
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
    tmin_b = min(clim[m][0] for m in ok)
    tmax_b = max(clim[m][1] for m in ok)
    wet_m = max(range(12), key=lambda i: clim[i][2])
    note = f"Typically driest/clearest in {bm} ({tmin_b:.0f}–{tmax_b:.0f}°C). Wettest around {MNAME[wet_m]} (~{clim[wet_m][2]:.0f} mm/mo). Source: NASA POWER 30-yr climatology."
    return bm, note


def save_hero_image(thumb, code, em, title, page):
    req = urllib.request.Request(thumb, headers={"User-Agent": UA})
    raw = urllib.request.urlopen(req, timeout=25).read()
    im = Image.open(BytesIO(raw)).convert("RGB")
    if im.width < 800 or im.height < 420:
        return None
    if im.width > 1200:
        im = im.resize((1200, int(im.height * 1200 / im.width)), Image.LANCZOS)
    im.save(os.path.join(PDIR, f"{code}.jpg"), "JPEG", quality=82, optimize=True)
    im.save(os.path.join(PDIR, f"{code}.jpg.webp"), "WEBP", quality=78, method=4)
    lic = strip_html((em.get("LicenseShortName") or {}).get("value", ""))
    author = strip_html((em.get("Artist") or {}).get("value", "")) or "Wikimedia Commons contributor"
    return {
        "by": author[:80],
        "lic": lic[:40],
        "url": page,
        "t": title.replace("File:", "").rsplit(".", 1)[0].replace("_", " ")[:120],
    }


def download_region_photo(country, meta, existing_meta):
    code = meta["photo_code"]
    jpg_p = os.path.join(PDIR, f"{code}.jpg")
    webp_p = os.path.join(PDIR, f"{code}.jpg.webp")
    if os.path.exists(jpg_p) and os.path.exists(webp_p) and os.path.getsize(jpg_p) > 20000 and code in existing_meta:
        print(f"[RegionPhoto] {country}: {code}.jpg already downloaded, keeping", flush=True)
        return existing_meta[code]

    bad_re = re.compile(
        r"(map|locator|coat|flag|logo|diagram|stamp|chart|banner|icon|svg|animation|gif|"
        r"poster|sign|plaque|ticket|entrance|headquarters|building|office|parking|road|bus|train)",
        re.I,
    )

    # 1. Try Wikipedia pageimages first for iconic landscape photos
    for title in meta.get("hero_wiki_titles", ()):
        wd = get_json("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
            "action": "query", "titles": title, "prop": "pageimages", "piprop": "original|name", "format": "json"
        }))
        pages = ((wd or {}).get("query") or {}).get("pages") or {}
        for pg in pages.values():
            fname = pg.get("pageimage")
            if not fname or bad_re.search(fname):
                continue
            cd = get_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
                "action": "query", "titles": f"File:{fname}", "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1200, "format": "json"
            }))
            for cpg in (((cd or {}).get("query") or {}).get("pages") or {}).values():
                ii = (cpg.get("imageinfo") or [None])[0]
                if not ii or ii.get("mime") != "image/jpeg":
                    continue
                w, h = ii.get("width") or 0, ii.get("height") or 0
                if w < 1000 or h < 500 or not (1.25 <= (w / h) <= 2.2):
                    continue
                em = ii.get("extmetadata") or {}
                lic = strip_html((em.get("LicenseShortName") or {}).get("value", ""))
                if not FREE_RE.search(lic):
                    continue
                try:
                    out = save_hero_image(ii.get("thumburl") or ii.get("url"), code, em, fname, ii.get("descriptionurl") or "")
                    if out:
                        print(f"[RegionPhoto] {country}: saved {code}.jpg & .webp from Wiki({title}) -> {json.dumps(out)}", flush=True)
                        return out
                except Exception:
                    continue
        time.sleep(0.3)

    # 2. Fallback: Commons bitmap search with strict JPEG & aspect ratio checks
    for q in meta["hero_queries"]:
        d = get_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
            "action": "query", "generator": "search", "gsrsearch": f"{q} filetype:bitmap",
            "gsrnamespace": 6, "gsrlimit": 12, "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1200, "format": "json"
        }))
        for pg in (((d or {}).get("query") or {}).get("pages") or {}).values():
            ftitle = pg.get("title") or ""
            if bad_re.search(ftitle):
                continue
            ii = (pg.get("imageinfo") or [None])[0]
            if not ii or ii.get("mime") != "image/jpeg":
                continue
            w, h = ii.get("width") or 0, ii.get("height") or 0
            if w < 1000 or h < 500 or not (1.25 <= (w / h) <= 2.2):
                continue
            em = ii.get("extmetadata") or {}
            lic = strip_html((em.get("LicenseShortName") or {}).get("value", ""))
            if not FREE_RE.search(lic):
                continue
            try:
                out = save_hero_image(ii.get("thumburl") or ii.get("url"), code, em, ftitle, ii.get("descriptionurl") or "")
                if out:
                    print(f"[RegionPhoto] {country}: saved {code}.jpg & .webp -> {json.dumps(out)}", flush=True)
                    return out
            except Exception:
                continue
        time.sleep(0.4)
    print(f"[RegionPhoto] {country}: FAILED to find suitable landscape CC/PD photo", flush=True)
    return None


def enrich_country(conn, country, meta, existing_meta):
    print(f"\n================ ENRICH {country.upper()} ================", flush=True)
    cur = conn.cursor()

    # 1. Wikivoyage region guide
    cur.execute("SELECT 1 FROM public.region_guides WHERE collection = %s;", (country,))
    if not cur.fetchone():
        wv = get_json(f"https://en.wikivoyage.org/api/rest_v1/page/summary/{urllib.parse.quote(country.replace(' ', '_'))}")
        if wv and (wv.get("extract") or "").strip():
            ext = wv["extract"].strip()[:1000]
            cur.execute("""
                INSERT INTO public.region_guides (collection, country, title, url, summary, source)
                VALUES (%s, %s, %s, %s, %s, 'Wikivoyage (CC BY-SA)')
                ON CONFLICT (collection) DO NOTHING;
            """, (country, country, country, f"https://en.wikivoyage.org/wiki/{urllib.parse.quote(country.replace(' ', '_'))}", ext))
            conn.commit()
            print(f"[Guide] {country}: saved Wikivoyage guide ({len(ext)} chars)", flush=True)
        time.sleep(0.3)

    # 2. NASA POWER climate on parks
    cur.execute("""
        SELECT id, round(st_y(st_centroid(st_envelope(geom)))::numeric, 0)::int,
               round(st_x(st_centroid(st_envelope(geom)))::numeric, 0)::int
        FROM public.parks WHERE country = %s AND climate_monthly IS NULL;
    """, (country,))
    p_clim = cur.fetchall()
    cells = {(r[1], r[2]) for r in p_clim}
    cmap = {}
    for lat, lon in cells:
        rec = fetch_nasa_cell(lat, lon)
        if rec:
            cmap[(lat, lon)] = rec
    pup = []
    for pid, lat, lon in p_clim:
        rec = cmap.get((lat, lon))
        if not rec:
            continue
        clim = [[round(rec["tmin"][i], 1), round(rec["tmax"][i], 1), int(round(rec["rain"][i]))] for i in range(12)]
        bm, note = best_window(clim)
        pup.append((bm, note, json.dumps(clim), pid))
    if pup:
        cur.executemany("UPDATE public.parks SET best_months=%s, best_time_note=%s, climate_monthly=%s::jsonb WHERE id=%s", pup)
        conn.commit()
    print(f"[Climate] {country}: updated {len(pup)} parks ({len(cells)} cells)", flush=True)

    # 3. Wikipedia stories on parks
    cur.execute("SELECT id, name FROM public.parks WHERE country = %s AND (story IS NULL OR story = '') ORDER BY area_km2 DESC LIMIT 80;", (country,))
    parks = cur.fetchall()
    pk_hits = 0

    def fetch_pk(item):
        pid, nm = item
        time.sleep(0.18)
        return pid, nm, wiki_search_summary(nm, country, meta["match_words"])

    if parks:
        with ThreadPoolExecutor(2) as ex:
            for pid, nm, res in ex.map(fetch_pk, parks):
                if res:
                    cur.execute("UPDATE public.parks SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s", (res[0], res[1], res[2], pid))
                    pk_hits += 1
        conn.commit()
    print(f"[Wiki Parks] {country}: {pk_hits}/{len(parks)} parks received Wikipedia stories", flush=True)

    # Inherit park stories onto trails inside parks lacking direct story
    cur.execute("""
        WITH ph AS (
            SELECT DISTINCT ON (name, country) name, country, story, wiki_title, wiki_url
            FROM public.parks WHERE country = %s AND story IS NOT NULL AND story <> ''
            ORDER BY name, country, area_km2 DESC
        )
        UPDATE public.trails t
        SET story = 'Inside ' || ph.name || ': ' || ph.story,
            wiki_title = ph.wiki_title, wiki_url = ph.wiki_url
        FROM ph
        WHERE t.country = %s AND t.park_name = ph.name AND (t.story IS NULL OR t.story = '');
    """, (country, country))
    inh = cur.rowcount
    conn.commit()
    print(f"[Wiki Inherit] {country}: inherited park stories onto {inh} trails", flush=True)

    # 4. Wikipedia stories on top 40 named trails
    cur.execute("""
        SELECT id, name FROM public.trails
        WHERE country = %s
          AND (story IS NULL OR story = '')
          AND name NOT LIKE 'Trail in %%'
          AND name NOT LIKE 'Track in %%'
          AND name NOT LIKE 'Path near %%'
          AND name NOT LIKE 'Track near %%'
          AND name NOT LIKE 'Path in %%'
        ORDER BY (kind = 'osm hiking route') DESC, length_km DESC
        LIMIT 40;
    """, (country,))
    tlist = cur.fetchall()
    t_hits = 0

    def fetch_tr(item):
        tid, nm = item
        time.sleep(0.18)
        return tid, nm, wiki_search_summary(nm, country, meta["match_words"])

    if tlist:
        with ThreadPoolExecutor(2) as ex:
            for tid, nm, res in ex.map(fetch_tr, tlist):
                if res:
                    cur.execute("UPDATE public.trails SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s", (res[0], res[1], res[2], tid))
                    t_hits += 1
        conn.commit()
    print(f"[Wiki Trails] {country}: {t_hits}/{len(tlist)} named trails received Wikipedia stories", flush=True)

    # 5. Wikipedia stories on top 50 notable places
    cur.execute("""
        SELECT id, name, kind FROM public.places
        WHERE country = %s AND (story IS NULL OR story = '')
          AND kind IN ('peak', 'volcano', 'glacier', 'pass', 'waterfall', 'monastery', 'castle', 'fort', 'ruins', 'cave', 'hot_spring')
        ORDER BY coalesce(ele_m, 0) DESC, (kind IN ('peak', 'volcano', 'glacier', 'waterfall')) DESC
        LIMIT 50;
    """, (country,))
    plist = cur.fetchall()
    pl_hits = 0

    def fetch_pl(item):
        pid, nm, kind = item
        time.sleep(0.18)
        return pid, nm, kind, wiki_search_summary(nm, country, meta["match_words"])

    if plist:
        with ThreadPoolExecutor(2) as ex:
            for pid, nm, kind, res in ex.map(fetch_pl, plist):
                if res:
                    cur.execute("UPDATE public.places SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s", (res[0], res[1], res[2], pid))
                    pl_hits += 1
        conn.commit()
    print(f"[Wiki Places] {country}: {pl_hits}/{len(plist)} notable places received Wikipedia stories", flush=True)

    # 6. Verified CC/PD Wikimedia Commons photos for notable trails ('t') & places ('p')
    cur.execute("""
        SELECT 't', id, name FROM public.trails
        WHERE country = %s AND story IS NOT NULL
          AND name NOT LIKE 'Trail in %%' AND name NOT LIKE 'Track in %%'
          AND name NOT LIKE 'Path near %%' AND name NOT LIKE 'Track near %%'
          AND name NOT LIKE 'Path in %%'
          AND NOT EXISTS (SELECT 1 FROM public.photos ph WHERE ph.kind = 't' AND ph.ref_id = trails.id)
        ORDER BY (kind = 'osm hiking route') DESC, length_km DESC
        LIMIT 25;
    """, (country,))
    ph_targets = list(cur.fetchall())
    cur.execute("""
        SELECT 'p', id, name FROM public.places
        WHERE country = %s AND story IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM public.photos ph WHERE ph.kind = 'p' AND ph.ref_id = places.id)
        ORDER BY coalesce(ele_m, 0) DESC
        LIMIT 30;
    """, (country,))
    ph_targets.extend(cur.fetchall())
    ph_added = 0

    def fetch_ph(item):
        ent, eid, nm = item
        time.sleep(0.2)
        return ent, eid, commons_photo(nm, country)

    if ph_targets:
        with ThreadPoolExecutor(2) as ex:
            for ent, eid, ph in ex.map(fetch_ph, ph_targets):
                if ph:
                    cur.execute("""
                        INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                        VALUES (%s, %s, 1, %s, %s, %s, %s, %s, 'Wikimedia Commons');
                    """, (ent, eid, ph["thumb"], ph["page"], ph["title"], ph["author"], ph["license"]))
                    ph_added += 1
        conn.commit()
    print(f"[Photos] {country}: added {ph_added} verified CC/PD Wikimedia Commons photos", flush=True)

    # 7. Hero region photo
    return download_region_photo(country, meta, existing_meta)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--countries", default=",".join(DEFAULT_COUNTRIES))
    ap.add_argument("--heroes-only", action="store_true")
    args = ap.parse_args()
    targets = [c.strip() for c in args.countries.split(",") if c.strip()]
    for c in targets:
        if c not in COUNTRY_META:
            raise SystemExit(f"Unknown country: {c}")

    existing_meta = {}
    if os.path.exists(META_OUT):
        try:
            existing_meta = json.load(open(META_OUT))
        except Exception:
            existing_meta = {}

    if args.heroes_only:
        for c in targets:
            code = COUNTRY_META[c]["photo_code"]
            res = download_region_photo(c, COUNTRY_META[c], existing_meta)
            if res:
                existing_meta[code] = res
            json.dump(existing_meta, open(META_OUT, "w"), indent=2)
        print("\n=== HERO PHOTO METADATA ===")
        print(json.dumps(existing_meta, indent=2))
        return

    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    try:
        for c in targets:
            code = COUNTRY_META[c]["photo_code"]
            res = enrich_country(conn, c, COUNTRY_META[c], existing_meta)
            if res:
                existing_meta[code] = res
            json.dump(existing_meta, open(META_OUT, "w"), indent=2)
    finally:
        conn.close()
    print("\n=== HERO PHOTO METADATA ===")
    print(json.dumps(existing_meta, indent=2))


if __name__ == "__main__":
    main()
