#!/usr/bin/env python3
"""
Enrich all 14 Europe & North America countries with real verified open data:
  1. Wikivoyage travel guides -> public.region_guides (ON CONFLICT (collection) DO UPDATE)
  2. NASA POWER 30-year climate normals -> public.parks (where climate_monthly IS NULL)
  3. Batched Wikipedia Action API (40 titles/req) -> public.parks stories + inherit onto trails,
     top 800 named public.trails stories, top 800 notable public.places stories
  4. Verified CC0/CC-BY/PD Wikimedia Commons photos -> public.parks (photo_url/photo_attr)
     and public.photos (kind='t' and 'p', serial id omitted)
  5. 14 crisp landscape JPEG hero photos -> db/web/photos/
     r-{is,ge,cro,si,sct,ro,gr,pt,che,at,gl,mx,ca,us}.jpg & .jpg.webp
     (strict mime=='image/jpeg', w>=1000, 1.25<=w/h<=2.2, CC0/CC-BY/PD only).
  Saves attribution dict to db/data/eu_na_hero_meta.json.

NEVER overwrites r-ch (Chandigarh), r-sc (Seychelles), or any existing hero photo.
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
from io import BytesIO

import psycopg2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
CDIR = os.path.join(HERE, "data", "climate")
PDIR = os.path.join(HERE, "web", "photos")
META_OUT = os.path.join(HERE, "data", "eu_na_hero_meta.json")
os.makedirs(CDIR, exist_ok=True)
os.makedirs(PDIR, exist_ok=True)
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-trails)"
FREE_RE = re.compile(r"^(CC0|CC[- ]BY|Public domain|PD\b)", re.I)
BAD_IMG_RE = re.compile(
    r"(map|locator|coat|flag|logo|diagram|stamp|chart|banner|icon|svg|animation|gif|poster|plaque|seal|emblem|sign|entrance|headquarters|building|office|parking)",
    re.I,
)
TAG_RE = re.compile(r"<[^>]+>")
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
MNAME = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
OUTDOOR_RE = re.compile(
    r"\b(park|national|parque|parco|parc|narodni|nacionalni|parcul|nature|reserve|sanctuary|forest|wald|wildlife|"
    r"mountain|mount|mt\.|peak|summit|ridge|hill|valley|glen|loch|canyon|gorge|pass|col|joch|passo|"
    r"glacier|jökull|jokull|lake|laguna|lac|river|waterfall|falls|foss|cave|volcano|fjall|fjord|"
    r"alps|alpine|carpathian|caucasus|pyrenees|rockies|sierra|cascade|dolomite|trail|trek|hike|hiking|"
    r"path|wanderweg|sentier|sentiero|sendero|trilha|traseu|mesa|island|highland|munro|plateau|wilderness)\b",
    re.I,
)

META = {
    "Iceland": {
        "code": "r-is",
        "geo": ("iceland", "vatnajökull", "vatnajokull", "landmannalaugar", "laugavegur", "thingvellir", "þingvellir", "skógafoss", "highlands", "fjord", "glacier", "reykjavik", "snæfellsjökull"),
        "hero_wiki": ("Landmannalaugar", "Laugavegur", "Vatnajökull National Park", "Skógafoss"),
        "hero_q": ("Landmannalaugar Iceland", "Laugavegur trail Iceland", "Kirkjufell Iceland"),
    },
    "Georgia": {
        "code": "r-ge",
        "geo": ("georgia", "caucasus", "svaneti", "kazbegi", "kazbek", "ushguli", "mestia", "tusheti", "borjomi", "stepantsminda", "gergeti", "khevsureti"),
        "hero_wiki": ("Mount Kazbek", "Ushguli", "Gergeti Trinity Church", "Svaneti"),
        "hero_q": ("Mount Kazbek Georgia", "Svaneti Georgia mountains", "Ushguli Georgia"),
    },
    "Croatia": {
        "code": "r-cro",
        "geo": ("croatia", "plitvice", "velebit", "paklenica", "biokovo", "risnjak", "krka", "dalmatia", "dinara", "istria", "kornati"),
        "hero_wiki": ("Plitvice Lakes National Park", "Paklenica", "Biokovo", "Northern Velebit National Park"),
        "hero_q": ("Plitvice Lakes Croatia", "Paklenica Velebit Croatia"),
    },
    "Slovenia": {
        "code": "r-si",
        "geo": ("slovenia", "triglav", "julian alps", "soča", "soca", "bohinj", "bled", "kranjska gora", "kamnik", "logar", "karawanks", "vintgar"),
        "hero_wiki": ("Triglav", "Triglav National Park", "Lake Bohinj", "Logar Valley"),
        "hero_q": ("Triglav National Park Slovenia", "Lake Bohinj Slovenia", "Julian Alps Slovenia"),
    },
    "Scotland": {
        "code": "r-sct",
        "geo": ("scotland", "scottish", "highlands", "skye", "glencoe", "glen coe", "ben nevis", "cairngorms", "lochlomond", "loch lomond", "trossachs", "torridon", "west highland", "munro", "hebrides", "arran", "cuillin"),
        "hero_wiki": ("Glen Coe", "Ben Nevis", "Quiraing", "Cuillin", "Cairngorms National Park"),
        "hero_q": ("Glen Coe Scotland", "Quiraing Isle of Skye Scotland", "Ben Nevis Scotland"),
    },
    "Romania": {
        "code": "r-ro",
        "geo": ("romania", "carpathian", "făgăraș", "fagaras", "retezat", "bucegi", "piatra craiului", "apuseni", "transylvania", "moldoveanu", "babele", "transfăgărășan", "rodna", "bicaz"),
        "hero_wiki": ("Retezat National Park", "Piatra Craiului Mountains", "Făgăraș Mountains", "Bucegi Mountains"),
        "hero_q": ("Fagaras Mountains Romania", "Retezat National Park Romania", "Piatra Craiului Romania"),
    },
    "Greece": {
        "code": "r-gr",
        "geo": ("greece", "greek", "olympus", "vikos", "zagori", "samaria", "crete", "meteora", "pindus", "parnassus", "peloponnese", "taygetus", "epirus", "lefkas"),
        "hero_wiki": ("Mount Olympus", "Vikos Gorge", "Samariá Gorge", "Meteora"),
        "hero_q": ("Vikos Gorge Greece", "Mount Olympus Greece", "Samaria Gorge Crete"),
    },
    "Portugal": {
        "code": "r-pt",
        "geo": ("portugal", "madeira", "azores", "gerês", "geres", "peneda", "serra da estrela", "sintra", "algarve", "douro", "pico", "levada", "setúbal", "arrábida"),
        "hero_wiki": ("Peneda-Gerês National Park", "Pico Ruivo", "Serra da Estrela", "Mount Pico"),
        "hero_q": ("Madeira Pico Ruivo Portugal", "Peneda-Geres National Park Portugal", "Mount Pico Azores"),
    },
    "Switzerland": {
        "code": "r-che",  # NEVER r-ch (Chandigarh)
        "geo": ("switzerland", "swiss", "alps", "matterhorn", "zermatt", "jungfrau", "eiger", "interlaken", "grindelwald", "lauterbrunnen", "engadin", "graubünden", "valais", "berner oberland", "bernese", "gotthard", "pilatus", "aiguille", "aletsch"),
        "hero_wiki": ("Matterhorn", "Eiger", "Lauterbrunnen", "Aletsch Glacier", "Swiss National Park"),
        "hero_q": ("Matterhorn Zermatt Switzerland", "Lauterbrunnen Valley Switzerland", "Oeschinen Lake Switzerland"),
    },
    "Austria": {
        "code": "r-at",
        "geo": ("austria", "austrian", "alps", "tyrol", "tirol", "salzburg", "grossglockner", "großglockner", "hohe tauern", "carinthia", "vorarlberg", "styria", "dachstein", "zillertal", "ötztal", "oetztal", "schladming", "hallstatt", "innsbruck"),
        "hero_wiki": ("Grossglockner", "Hohe Tauern", "Dachstein", "Hallstatt", "Zillertal"),
        "hero_q": ("Grossglockner Austria", "Hohe Tauern National Park Austria", "Dachstein Alps Austria"),
    },
    "Greenland": {
        "code": "r-gl",
        "geo": ("greenland", "ilulissat", "kangerlussuaq", "nuuk", "tasilaq", "tasiilaq", "scoresby", "arctic circle trail", "sisimiut", "qaqortoq", "disko", "narsarsuaq", "ice sheet", "fjord"),
        "hero_wiki": ("Ilulissat Icefjord", "Scoresby Sund", "Northeast Greenland National Park", "Arctic Circle Trail"),
        "hero_q": ("Ilulissat Icefjord Greenland", "Scoresby Sund Greenland", "Greenland mountains fjord"),
    },
    "Mexico": {
        "code": "r-mx",
        "geo": ("mexico", "mexican", "iztaccíhuatl", "iztaccihuatl", "popocatépetl", "orizaba", "citlaltépetl", "nevado de toluca", "copper canyon", "barranca del cobre", "chiapas", "oaxaca", "baja", "yucatán", "sierra madre", "chihuahua", "jalisco", "malinche"),
        "hero_wiki": ("Iztaccíhuatl", "Pico de Orizaba", "Copper Canyon", "Nevado de Toluca"),
        "hero_q": ("Iztaccihuatl volcano Mexico", "Copper Canyon Mexico", "Pico de Orizaba Mexico"),
    },
    "Canada": {
        "code": "r-ca",
        "geo": ("canada", "canadian", "banff", "jasper", "yoho", "kootenay", "rockies", "rocky mountains", "british columbia", "alberta", "yukon", "kluane", "garibaldi", "joffre", "lake louise", "moraine lake", "tombstone", "whistler", "waterton", "robson", "vancouver island"),
        "hero_wiki": ("Moraine Lake", "Banff National Park", "Jasper National Park", "Kluane National Park and Reserve", "Garibaldi Lake"),
        "hero_q": ("Moraine Lake Banff Canada", "Jasper National Park Canada", "Tombstone Territorial Park Yukon"),
    },
    "United States": {
        "code": "r-us",
        "geo": ("united states", "yosemite", "grand canyon", "glacier national park", "yellowstone", "zion", "grand teton", "mount rainier", "olympic", "rocky mountain", "denali", "sierra nevada", "cascades", "california", "colorado", "montana", "wyoming", "utah", "washington", "oregon", "alaska", "hawaii", "pacific crest", "arches", "bryce", "sequoia", "haleakalā", "kauai"),
        "hero_wiki": ("Yosemite Valley", "Glacier National Park (U.S.)", "Grand Teton National Park", "Grand Canyon", "Mount Rainier"),
        "hero_q": ("Yosemite Valley California", "Grand Teton National Park Wyoming", "Glacier National Park Montana"),
    },
}


def strip_html(s):
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", s or ""))).strip()[:140]


def get_json(url, timeout=20):
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(min(int(e.headers.get("Retry-After") or (3 + i * 3)), 15))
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
    d = get_json("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params), timeout=25)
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


def commons_batch_photos(filenames, width=800, min_w=400):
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
    d = get_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params), timeout=25)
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
        if (ii.get("width") or 0) < min_w or (ii.get("height") or 0) < 250:
            continue
        em = ii.get("extmetadata") or {}
        lic = strip_html((em.get("LicenseShortName") or {}).get("value", ""))
        if not FREE_RE.search(lic):
            continue
        author = strip_html((em.get("Artist") or {}).get("value", "")) or "Wikimedia Commons contributor"
        rec = {
            "thumb": ii.get("thumburl") or ii.get("url"),
            "page": ii.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/File:{urllib.parse.quote(ft.replace(' ', '_'))}",
            "title": ft.rsplit(".", 1)[0].replace("_", " ")[:120],
            "author": author[:80], "license": lic[:40],
            "attr": f"{author[:70]}, {lic[:30]} (Wikimedia Commons)",
            "w": ii.get("width") or 0, "h": ii.get("height") or 0,
            "mime": ii.get("mime") or "",
        }
        out[ft.replace(" ", "_").lower()] = rec
        out[ft.lower()] = rec
        orig = norm.get(pg.get("title") or "")
        if orig:
            oft = orig.replace("File:", "")
            out[oft.replace(" ", "_").lower()] = rec
            out[oft.lower()] = rec
    return out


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
    tmin_b = min(clim[m][0] for m in ok); tmax_b = max(clim[m][1] for m in ok)
    wet_m = max(range(12), key=lambda i: clim[i][2])
    note = f"Typically driest/clearest in {bm} ({tmin_b:.0f}–{tmax_b:.0f}°C). Wettest around {MNAME[wet_m]} (~{clim[wet_m][2]:.0f} mm/mo). Source: NASA POWER 30-yr climatology."
    return bm, note


def save_hero(rec, code):
    raw = urllib.request.urlopen(urllib.request.Request(rec["thumb"], headers={"User-Agent": UA}), timeout=25).read()
    im = Image.open(BytesIO(raw)).convert("RGB")
    if im.width < 800 or im.height < 480:
        return None
    if im.width > 1200:
        im = im.resize((1200, int(im.height * 1200 / im.width)), Image.LANCZOS)
    im.save(os.path.join(PDIR, f"{code}.jpg"), "JPEG", quality=82, optimize=True)
    im.save(os.path.join(PDIR, f"{code}.jpg.webp"), "WEBP", quality=78, method=4)
    return {"by": rec["author"], "lic": rec["license"], "url": rec["page"], "t": rec["title"]}


def download_hero(country, meta, existing_meta):
    code = meta["code"]
    jpg_p = os.path.join(PDIR, f"{code}.jpg")
    webp_p = os.path.join(PDIR, f"{code}.jpg.webp")
    if os.path.exists(jpg_p) and os.path.exists(webp_p) and os.path.getsize(jpg_p) > 20000:
        if code in existing_meta and isinstance(existing_meta[code], dict):
            return existing_meta[code]
        return "EXISTING"
    for title in meta["hero_wiki"]:
        wi = wiki_batch_info([title])
        info = wi.get(title.lower())
        if not info or not info.get("pageimage"):
            continue
        cm = commons_batch_photos([info["pageimage"]], width=1200, min_w=1000)
        rec = cm.get(info["pageimage"].replace(" ", "_").lower()) or cm.get(info["pageimage"].lower())
        if not rec or rec["mime"] != "image/jpeg" or rec["h"] < 600 or not (1.25 <= rec["w"] / rec["h"] <= 2.2):
            continue
        try:
            out = save_hero(rec, code)
            if out:
                print(f"[Hero] {country}: saved {code}.jpg from Wiki({title}) -> {json.dumps(out)}", flush=True)
                return out
        except Exception:
            continue
    for q in meta["hero_q"]:
        d = get_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
            "action": "query", "generator": "search", "gsrsearch": f"{q} filetype:bitmap",
            "gsrnamespace": 6, "gsrlimit": 12, "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1200, "format": "json"
        }))
        for pg in (((d or {}).get("query") or {}).get("pages") or {}).values():
            ft = pg.get("title") or ""
            if BAD_IMG_RE.search(ft):
                continue
            ii = (pg.get("imageinfo") or [None])[0]
            if not ii or ii.get("mime") != "image/jpeg":
                continue
            w, h = ii.get("width") or 0, ii.get("height") or 0
            if w < 1000 or h < 600 or not (1.25 <= w / h <= 2.2):
                continue
            em = ii.get("extmetadata") or {}
            lic = strip_html((em.get("LicenseShortName") or {}).get("value", ""))
            if not FREE_RE.search(lic):
                continue
            author = strip_html((em.get("Artist") or {}).get("value", "")) or "Wikimedia Commons contributor"
            rec = {
                "thumb": ii.get("thumburl") or ii.get("url"),
                "page": ii.get("descriptionurl") or "",
                "title": ft.replace("File:", "").rsplit(".", 1)[0].replace("_", " ")[:120],
                "author": author[:80], "license": lic[:40],
            }
            try:
                out = save_hero(rec, code)
                if out:
                    print(f"[Hero] {country}: saved {code}.jpg from search({q}) -> {json.dumps(out)}", flush=True)
                    return out
            except Exception:
                continue
    print(f"[Hero] {country}: FAILED", flush=True)
    return None


def enrich_country(conn, country, meta, existing_meta):
    print(f"\n================ ENRICH {country.upper()} ================", flush=True)
    cur = conn.cursor()
    geo_words = meta["geo"]

    def is_geo(ext):
        el = ext.lower()
        return any(w in el for w in geo_words) and bool(OUTDOOR_RE.search(ext))

    # 1. Wikivoyage guide
    wv = get_json(f"https://en.wikivoyage.org/api/rest_v1/page/summary/{urllib.parse.quote(country)}")
    if wv and (wv.get("extract") or "").strip():
        cur.execute("""
            INSERT INTO public.region_guides (collection, country, title, url, summary, source)
            VALUES (%s, %s, %s, %s, %s, 'Wikivoyage (CC BY-SA)')
            ON CONFLICT (collection) DO UPDATE SET summary = EXCLUDED.summary;
        """, (country, country, country, f"https://en.wikivoyage.org/wiki/{urllib.parse.quote(country)}", wv["extract"].strip()[:1000]))
        conn.commit()
        print(f"[Guide] {country}: Wikivoyage saved", flush=True)

    # 2. NASA POWER climate on parks
    cur.execute("""
        SELECT id, round(st_y(st_centroid(st_envelope(geom)))::numeric, 0)::int,
               round(st_x(st_centroid(st_envelope(geom)))::numeric, 0)::int
        FROM public.parks WHERE country = %s AND climate_monthly IS NULL;
    """, (country,))
    p_clim = cur.fetchall()
    cells = sorted({(r[1], r[2]) for r in p_clim})
    print(f"[Climate] {country}: {len(p_clim)} parks across {len(cells)} grid cells", flush=True)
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
    print(f"[Climate] {country}: {len(pup)} parks updated", flush=True)

    # 3. Parks Wikipedia stories & CC/PD photos (batched)
    cur.execute("SELECT id, name FROM public.parks WHERE country=%s AND (story IS NULL OR story='') ORDER BY coalesce(area_km2,0) DESC LIMIT 2000;", (country,))
    parks = cur.fetchall()
    pnames = list({nm.strip(): None for _, nm in parks if len(nm.strip()) >= 4}.keys())
    wmap = {}
    for i in range(0, len(pnames), 40):
        wmap.update(wiki_batch_info(pnames[i:i + 40]))
        time.sleep(0.14)
    pk_st, pk_ph_t = 0, []
    for pid, nm in parks:
        info = wmap.get(nm.strip().lower())
        if info and is_geo(info["extract"]):
            cur.execute("UPDATE public.parks SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s;",
                        (info["title"], info["url"], info["extract"], pid))
            pk_st += 1
            if info.get("pageimage") and not BAD_IMG_RE.search(info["pageimage"]):
                pk_ph_t.append((pid, info["pageimage"]))
    conn.commit()
    fnames = sorted({fn for _, fn in pk_ph_t})
    cm = {}
    for i in range(0, len(fnames), 40):
        cm.update(commons_batch_photos(fnames[i:i + 40]))
        time.sleep(0.14)
    pk_ph = 0
    for pid, fn in pk_ph_t:
        r = cm.get(fn.replace(" ", "_").lower()) or cm.get(fn.lower())
        if r:
            cur.execute("UPDATE public.parks SET photo_url=%s, photo_attr=%s WHERE id=%s;", (r["thumb"], r["attr"], pid))
            pk_ph += 1
    conn.commit()

    # Inherit park stories onto trails inside parks
    cur.execute("""
        WITH ph AS (
            SELECT DISTINCT ON (name, country) name, country, story, wiki_title, wiki_url
            FROM public.parks WHERE country=%s AND story IS NOT NULL AND story <> ''
            ORDER BY name, country, area_km2 DESC
        )
        UPDATE public.trails t
        SET story = 'Inside ' || ph.name || ': ' || ph.story,
            wiki_title = ph.wiki_title, wiki_url = ph.wiki_url
        FROM ph
        WHERE t.country=%s AND t.park_name = ph.name AND (t.story IS NULL OR t.story = '');
    """, (country, country))
    inh = cur.rowcount
    conn.commit()

    # 4. Top 800 named trails Wikipedia stories & CC/PD photos
    cur.execute("""
        SELECT id, name FROM public.trails
        WHERE country=%s AND (story IS NULL OR story='')
          AND name NOT LIKE 'Trail in %%' AND name NOT LIKE 'Track in %%'
          AND name NOT LIKE 'Path near %%' AND name NOT LIKE 'Track near %%'
          AND name NOT LIKE 'Path in %%'
        ORDER BY (kind='osm hiking route') DESC, length_km DESC
        LIMIT 800;
    """, (country,))
    tlist = cur.fetchall()
    tcand = list({re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip(): None for _, nm in tlist if len(nm.strip()) >= 5}.keys())
    twmap = {}
    for i in range(0, len(tcand), 40):
        twmap.update(wiki_batch_info(tcand[i:i + 40]))
        time.sleep(0.14)
    t_st, t_ph_t = 0, []
    for tid, nm in tlist:
        k = re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip().lower()
        info = twmap.get(k)
        if info and is_geo(info["extract"]):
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
        time.sleep(0.14)
    t_ph = 0
    for tid, fn in t_ph_t:
        r = tcm.get(fn.replace(" ", "_").lower()) or tcm.get(fn.lower())
        if r:
            cur.execute("""
                INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                VALUES ('t', %s, 1, %s, %s, %s, %s, %s, 'Wikimedia Commons');
            """, (tid, r["thumb"], r["page"], r["title"], r["author"], r["license"]))
            t_ph += 1
    conn.commit()

    # 5. Top 800 notable places Wikipedia stories & CC/PD photos
    cur.execute("""
        SELECT id, name FROM public.places
        WHERE country=%s AND (story IS NULL OR story='')
          AND kind IN ('peak','volcano','glacier','waterfall','cave','hot_spring','pass','ruins','fort','castle')
        ORDER BY coalesce(ele_m,0) DESC, (kind IN ('peak','volcano','glacier','waterfall')) DESC
        LIMIT 800;
    """, (country,))
    plist = cur.fetchall()
    pcand = list({re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip(): None for _, nm in plist if len(nm.strip()) >= 5}.keys())
    pwmap = {}
    for i in range(0, len(pcand), 40):
        pwmap.update(wiki_batch_info(pcand[i:i + 40]))
        time.sleep(0.14)
    p_st, p_ph_t = 0, []
    for pid, nm in plist:
        k = re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip().lower()
        info = pwmap.get(k)
        if info and is_geo(info["extract"]):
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
        time.sleep(0.14)
    p_ph = 0
    for pid, fn in p_ph_t:
        r = pcm.get(fn.replace(" ", "_").lower()) or pcm.get(fn.lower())
        if r:
            cur.execute("""
                INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                VALUES ('p', %s, 1, %s, %s, %s, %s, %s, 'Wikimedia Commons');
            """, (pid, r["thumb"], r["page"], r["title"], r["author"], r["license"]))
            p_ph += 1
    conn.commit()
    print(f"[Wiki] {country}: parks={pk_st}(ph={pk_ph}) inh={inh} trails={t_st}(ph={t_ph}) places={p_st}(ph={p_ph})", flush=True)

    return download_hero(country, meta, existing_meta)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--countries", default=",".join(META.keys()))
    args = ap.parse_args()
    targets = [c.strip() for c in args.countries.split(",") if c.strip()]
    existing_meta = {}
    if os.path.exists(META_OUT):
        try:
            existing_meta = json.load(open(META_OUT))
        except Exception:
            existing_meta = {}
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    hero_meta = dict(existing_meta)
    try:
        for c in targets:
            if c not in META:
                raise SystemExit(f"Unknown country: {c}")
            res = enrich_country(conn, c, META[c], hero_meta)
            hero_meta[META[c]["code"]] = res
            # Persist incrementally after each country
            json.dump(hero_meta, open(META_OUT, "w"), indent=2)
    finally:
        conn.close()
    print(f"\n=== SAVED {META_OUT} ===")
    print(json.dumps(hero_meta, indent=2))


if __name__ == "__main__":
    main()
