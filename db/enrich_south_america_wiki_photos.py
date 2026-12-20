#!/usr/bin/env python3
"""
Enrich all 12 South American countries with 100% real verified open data:
  1. Wikivoyage travel guides -> public.region_guides
  2. NASA POWER 30-year climate normals -> public.parks (where climate_monthly IS NULL)
  3. Batched Wikipedia Action API (40 titles/req) -> public.parks stories + inherit onto trails,
     top named public.trails stories, top notable public.places stories
  4. Verified CC0/CC-BY/PD Wikimedia Commons photos -> public.parks (photo_url/photo_attr)
     and public.photos (kind='t' and 'p')
  5. 12 crisp landscape JPEG hero photos -> db/web/photos/r-{gy,sr,uy,ec,ve,pry,bo,pe,co,chl,arg,bra}.jpg
     & .jpg.webp (strict mime=='image/jpeg', w>=1000, 1.25<=w/h<=2.2, CC0/CC-BY/PD only).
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
os.makedirs(CDIR, exist_ok=True)
os.makedirs(PDIR, exist_ok=True)
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-trails)"
FREE_RE = re.compile(r"^(CC0|CC[- ]BY|Public domain|PD\b)", re.I)
BAD_IMG_RE = re.compile(r"(map|locator|coat|flag|logo|diagram|stamp|chart|banner|icon|svg|animation|gif|poster|plaque|seal|emblem|sign|entrance|headquarters|building|office|parking)", re.I)
TAG_RE = re.compile(r"<[^>]+>")
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
MNAME = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
OUTDOOR_RE = re.compile(
    r"\b(park|national|parque|reserva|sanctuary|reserve|forest|wildlife|mountain|peak|summit|ridge|hill|valley|"
    r"canyon|gorge|pass|glacier|lake|laguna|river|waterfall|falls|cascada|cachoeira|catarata|cave|volcano|cerro|"
    r"pico|nevado|serra|morro|chapada|andes|cordillera|trail|trek|sendero|trilha|patagonia|amazon|plateau|island)\b",
    re.I,
)

META = {
    "Guyana": {
        "code": "r-gy",
        "geo": ("guyana", "kaieteur", "roraima", "iwokrama", "essequibo", "pakaraima"),
        "hero_wiki": ("Kaieteur Falls", "Mount Roraima", "Iwokrama Forest"),
        "hero_q": ("Kaieteur Falls", "Mount Roraima Guyana"),
    },
    "Suriname": {
        "code": "r-sr",
        "geo": ("suriname", "brownsberg", "voltzberg", "paramaribo", "guiana"),
        "hero_wiki": ("Central Suriname Nature Reserve", "Voltzberg", "Brownsberg Nature Park"),
        "hero_q": ("Brownsberg Suriname", "Voltzberg Suriname", "Suriname rainforest"),
    },
    "Uruguay": {
        "code": "r-uy",
        "geo": ("uruguay", "maldonado", "rocha", "montevideo", "cerro pan de", "quebrada"),
        "hero_wiki": ("Cabo Polonio", "Cerro Pan de Azúcar", "Quebrada de los Cuervos"),
        "hero_q": ("Cabo Polonio Uruguay", "Cerro Pan de Azúcar Uruguay"),
    },
    "Ecuador": {
        "code": "r-ec",
        "geo": ("ecuador", "cotopaxi", "chimborazo", "quilotoa", "cajas", "quito", "baños", "galápagos", "galapagos", "andes"),
        "hero_wiki": ("Cotopaxi", "Chimborazo", "Quilotoa"),
        "hero_q": ("Cotopaxi volcano", "Quilotoa lake Ecuador"),
    },
    "Venezuela": {
        "code": "r-ve",
        "geo": ("venezuela", "roraima", "angel falls", "canaima", "mérida", "merida", "bolívar", "bolivar", "avila", "andes"),
        "hero_wiki": ("Mount Roraima", "Angel Falls", "Pico Bolívar", "Canaima National Park"),
        "hero_q": ("Mount Roraima", "Angel Falls Venezuela"),
    },
    "Paraguay": {
        "code": "r-pry",
        "geo": ("paraguay", "ybycuí", "ybycui", "tres kandú", "monday", "cordillera", "alto paraná", "asunción"),
        "hero_wiki": ("Ybycuí National Park", "Cerro Tres Kandú", "Saltos del Monday"),
        "hero_q": ("Saltos del Monday Paraguay", "Ybycuí National Park"),
    },
    "Bolivia": {
        "code": "r-bo",
        "geo": ("bolivia", "illimani", "sajama", "uyuni", "la paz", "cordillera real", "huayna potosí", "madidi", "titicaca", "andes"),
        "hero_wiki": ("Illimani", "Sajama", "Salar de Uyuni", "Huayna Potosí"),
        "hero_q": ("Illimani Bolivia", "Salar de Uyuni"),
    },
    "Peru": {
        "code": "r-pe",
        "geo": ("peru", "cusco", "machu picchu", "huayhuash", "ausangate", "salkantay", "huascarán", "huascaran", "ancash", "arequipa", "colca", "andes"),
        "hero_wiki": ("Machu Picchu", "Cordillera Huayhuash", "Ausangate", "Salkantay"),
        "hero_q": ("Machu Picchu Peru", "Cordillera Huayhuash"),
    },
    "Colombia": {
        "code": "r-co",
        "geo": ("colombia", "cocora", "santa marta", "cocuy", "quindío", "quindio", "tayrona", "antiquia", "antioquia", "cundinamarca", "andes"),
        "hero_wiki": ("Cocora Valley", "Sierra Nevada de Santa Marta", "El Cocuy", "Tayrona National Natural Park"),
        "hero_q": ("Cocora Valley Colombia", "Sierra Nevada del Cocuy"),
    },
    "Chile": {
        "code": "r-chl",
        "geo": ("chile", "torres del paine", "patagonia", "atacama", "ojos del salado", "villarrica", "osorno", "magallanes", "los lagos", "andes"),
        "hero_wiki": ("Torres del Paine National Park", "Ojos del Salado", "Atacama Desert", "Villarrica (volcano)"),
        "hero_q": ("Torres del Paine Chile", "Ojos del Salado"),
    },
    "Argentina": {
        "code": "r-arg",
        "geo": ("argentina", "fitz roy", "chaltén", "chalten", "aconcagua", "perito moreno", "patagonia", "mendoza", "bariloche", "nahuel huapi", "salta", "jujuy", "ushuaia", "andes"),
        "hero_wiki": ("Fitz Roy", "Aconcagua", "Perito Moreno Glacier", "Nahuel Huapi National Park"),
        "hero_q": ("Mount Fitz Roy Argentina", "Aconcagua Argentina"),
    },
    "Brazil": {
        "code": "r-bra",
        "geo": ("brazil", "brasil", "chapada", "diamantina", "veadeiros", "itatiaia", "órgãos", "orgaos", "iguazu", "iguaçu", "rio de janeiro", "minas gerais", "bahia", "amazon", "mantiqueira", "sugarloaf"),
        "hero_wiki": ("Chapada Diamantina National Park", "Serra dos Órgãos", "Sugarloaf Mountain", "Iguazu Falls", "Pico da Bandeira"),
        "hero_q": ("Chapada Diamantina Brazil", "Serra dos Órgãos Brazil"),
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


def download_hero(country, meta):
    code = meta["code"]
    jpg_p = os.path.join(PDIR, f"{code}.jpg")
    webp_p = os.path.join(PDIR, f"{code}.jpg.webp")
    if os.path.exists(jpg_p) and os.path.exists(webp_p) and os.path.getsize(jpg_p) > 20000:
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


def enrich_country(conn, country, meta):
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

    # 2. NASA POWER climate on parks
    cur.execute("""
        SELECT id, round(st_y(st_centroid(st_envelope(geom)))::numeric, 0)::int,
               round(st_x(st_centroid(st_envelope(geom)))::numeric, 0)::int
        FROM public.parks WHERE country = %s AND climate_monthly IS NULL;
    """, (country,))
    p_clim = cur.fetchall()
    cmap = {}
    for lat, lon in sorted({(r[1], r[2]) for r in p_clim}):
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

    # 4. Top named trails Wikipedia stories & CC/PD photos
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

    # 5. Top notable places Wikipedia stories & CC/PD photos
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

    return download_hero(country, meta)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--countries", default=",".join(META.keys()))
    args = ap.parse_args()
    targets = [c.strip() for c in args.countries.split(",") if c.strip()]
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    hero_meta = {}
    try:
        for c in targets:
            if c not in META:
                raise SystemExit(f"Unknown country: {c}")
            hero_meta[META[c]["code"]] = enrich_country(conn, c, META[c])
    finally:
        conn.close()
    out_p = os.path.join(HERE, "data", "south_america_hero_meta.json")
    json.dump(hero_meta, open(out_p, "w"), indent=2)
    print(f"\n=== SAVED {out_p} ===")
    print(json.dumps(hero_meta, indent=2))


if __name__ == "__main__":
    main()
