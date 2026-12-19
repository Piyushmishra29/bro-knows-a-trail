#!/usr/bin/env python3
"""
Enrich Australia with 100% real verified open data:
  1. Wikivoyage Australia travel guide -> public.region_guides
  2. NASA POWER 30-year climate normals -> public.parks (where climate_monthly IS NULL)
  3. Batched Wikipedia Action API (40 titles/req) -> public.parks stories + inherit onto trails,
     top named public.trails stories, top notable public.places stories
  4. Verified CC0/CC-BY/PD Wikimedia Commons photos -> public.parks (photo_url/photo_attr)
     and public.photos (kind='t' and 'p')
  5. Crisp landscape JPEG hero photo -> db/web/photos/r-au.jpg & r-au.jpg.webp
     (1200px max width, mime=='image/jpeg', w>=1000, 1.25<=w/h<=2.2, CC0/CC-BY/PD only).
"""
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
    r"\b(park|national|sanctuary|reserve|forest|wildlife|mountain|peak|summit|ridge|hill|valley|canyon|gorge|pass|"
    r"lake|river|waterfall|falls|cascade|cave|volcano|track|trail|walk|bushwalk|range|cape|island|plateau|bluff|outback|alpine)\b",
    re.I,
)
AU_GEO_RE = re.compile(
    r"\b(australia|new south wales|nsw|victoria|queensland|tasmania|south australia|western australia|"
    r"northern territory|australian capital|canberra|sydney|melbourne|brisbane|perth|hobart|adelaide|darwin|"
    r"blue mountains|snowy mountains|grampians|flinders|kimberley|pilbara|kakadu|daintree|uluru|kosciuszko)\b",
    re.I,
)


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


def download_hero():
    for title in ("Cradle Mountain", "Blue Mountains (New South Wales)", "Freycinet National Park", "Mount Kosciuszko", "Uluru"):
        wi = wiki_batch_info([title])
        info = wi.get(title.lower())
        if not info or not info.get("pageimage"):
            continue
        cm = commons_batch_photos([info["pageimage"]], width=1200, min_w=1000)
        rec = cm.get(info["pageimage"].replace(" ", "_").lower()) or cm.get(info["pageimage"].lower())
        if not rec or rec["mime"] != "image/jpeg" or rec["h"] < 600 or not (1.25 <= rec["w"] / rec["h"] <= 2.2):
            continue
        try:
            raw = urllib.request.urlopen(urllib.request.Request(rec["thumb"], headers={"User-Agent": UA}), timeout=25).read()
            im = Image.open(BytesIO(raw)).convert("RGB")
            if im.width > 1200:
                im = im.resize((1200, int(im.height * 1200 / im.width)), Image.LANCZOS)
            im.save(os.path.join(PDIR, "r-au.jpg"), "JPEG", quality=82, optimize=True)
            im.save(os.path.join(PDIR, "r-au.jpg.webp"), "WEBP", quality=78, method=4)
            meta = {"by": rec["author"], "lic": rec["license"], "url": rec["page"], "t": rec["title"]}
            print(f"[Hero] Saved r-au.jpg & .webp from Wiki({title}) {im.size} -> {json.dumps(meta)}", flush=True)
            return meta
        except Exception:
            continue
    print("[Hero] FAILED to download r-au.jpg", flush=True)
    return None


def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()

    # 1. Wikivoyage guide
    wv = get_json("https://en.wikivoyage.org/api/rest_v1/page/summary/Australia")
    if wv and (wv.get("extract") or "").strip():
        cur.execute("""
            INSERT INTO public.region_guides (collection, country, title, url, summary, source)
            VALUES ('Australia', 'Australia', 'Australia', 'https://en.wikivoyage.org/wiki/Australia', %s, 'Wikivoyage (CC BY-SA)')
            ON CONFLICT (collection) DO UPDATE SET summary = EXCLUDED.summary;
        """, (wv["extract"].strip()[:1000],))
        conn.commit()
        print("[Guide] Australia Wikivoyage guide saved", flush=True)

    # 2. NASA POWER climate on AU parks
    cur.execute("""
        SELECT id, round(st_y(st_centroid(st_envelope(geom)))::numeric, 0)::int,
               round(st_x(st_centroid(st_envelope(geom)))::numeric, 0)::int
        FROM public.parks WHERE country = 'Australia' AND climate_monthly IS NULL;
    """)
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
    print(f"[Climate] Australia: updated {len(pup)} parks ({len(cmap)} 1-deg cells)", flush=True)

    # 3. Batched Wikipedia stories & photos for AU parks
    cur.execute("SELECT id, name FROM public.parks WHERE country = 'Australia' AND (story IS NULL OR story = '') ORDER BY coalesce(area_km2,0) DESC;")
    parks = cur.fetchall()
    names = []
    seen = set()
    for _, nm in parks:
        t = nm.strip()
        if len(t) >= 4 and t.lower() not in seen:
            seen.add(t.lower())
            names.append(t)
    wmap = {}
    for i in range(0, len(names), 40):
        wmap.update(wiki_batch_info(names[i:i + 40]))
        time.sleep(0.15)
    pk_st = 0
    pk_ph_targets = []
    for pid, nm in parks:
        info = wmap.get(nm.strip().lower())
        if info and AU_GEO_RE.search(info["extract"]) and OUTDOOR_RE.search(info["extract"]):
            cur.execute("UPDATE public.parks SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s;",
                        (info["title"], info["url"], info["extract"], pid))
            pk_st += 1
            if info.get("pageimage") and not BAD_IMG_RE.search(info["pageimage"]):
                pk_ph_targets.append((pid, info["pageimage"]))
    conn.commit()
    fnames = sorted({fn for _, fn in pk_ph_targets})
    cm_map = {}
    for i in range(0, len(fnames), 40):
        cm_map.update(commons_batch_photos(fnames[i:i + 40]))
        time.sleep(0.15)
    pk_ph = 0
    for pid, fn in pk_ph_targets:
        cm = cm_map.get(fn.replace(" ", "_").lower()) or cm_map.get(fn.lower())
        if cm:
            cur.execute("UPDATE public.parks SET photo_url=%s, photo_attr=%s WHERE id=%s;", (cm["thumb"], cm["attr"], pid))
            pk_ph += 1
    conn.commit()
    print(f"[Parks] Australia: +{pk_st} Wikipedia stories, +{pk_ph} CC/PD photos", flush=True)

    # Inherit park stories onto trails inside parks
    cur.execute("""
        WITH ph AS (
            SELECT DISTINCT ON (name, country) name, country, story, wiki_title, wiki_url
            FROM public.parks WHERE country = 'Australia' AND story IS NOT NULL AND story <> ''
            ORDER BY name, country, area_km2 DESC
        )
        UPDATE public.trails t
        SET story = 'Inside ' || ph.name || ': ' || ph.story,
            wiki_title = ph.wiki_title, wiki_url = ph.wiki_url
        FROM ph
        WHERE t.country = 'Australia' AND t.park_name = ph.name AND (t.story IS NULL OR t.story = '');
    """)
    inh = cur.rowcount
    conn.commit()
    print(f"[Inherit] Australia: inherited park stories onto {inh} trails", flush=True)

    # 4. Batched Wikipedia stories & CC/PD photos for top named AU trails
    cur.execute("""
        SELECT id, name FROM public.trails
        WHERE country = 'Australia' AND (story IS NULL OR story = '')
          AND name NOT LIKE 'Trail in %%' AND name NOT LIKE 'Track in %%'
          AND name NOT LIKE 'Path near %%' AND name NOT LIKE 'Track near %%'
          AND name NOT LIKE 'Path in %%'
        ORDER BY (kind = 'osm hiking route') DESC, length_km DESC
        LIMIT 2500;
    """)
    tlist = cur.fetchall()
    tcand, tseen, tkeys = [], set(), {}
    for tid, nm in tlist:
        s = re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip()
        if len(s) >= 5 and s.lower() not in tseen:
            tseen.add(s.lower())
            tcand.append(s)
        tkeys[tid] = s.lower()
    twmap = {}
    for i in range(0, len(tcand), 40):
        twmap.update(wiki_batch_info(tcand[i:i + 40]))
        time.sleep(0.15)
    t_st = 0
    t_ph_targets = []
    for tid, nm in tlist:
        info = twmap.get(tkeys[tid])
        if info and AU_GEO_RE.search(info["extract"]) and OUTDOOR_RE.search(info["extract"]):
            cur.execute("UPDATE public.trails SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s;",
                        (info["title"], info["url"], info["extract"], tid))
            t_st += 1
            if info.get("pageimage") and not BAD_IMG_RE.search(info["pageimage"]):
                t_ph_targets.append((tid, info["pageimage"]))
    conn.commit()
    tfnames = sorted({fn for _, fn in t_ph_targets})
    tcm = {}
    for i in range(0, len(tfnames), 40):
        tcm.update(commons_batch_photos(tfnames[i:i + 40]))
        time.sleep(0.15)
    t_ph = 0
    for tid, fn in t_ph_targets:
        cm = tcm.get(fn.replace(" ", "_").lower()) or tcm.get(fn.lower())
        if cm:
            cur.execute("""
                INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                VALUES ('t', %s, 1, %s, %s, %s, %s, %s, 'Wikimedia Commons');
            """, (tid, cm["thumb"], cm["page"], cm["title"], cm["author"], cm["license"]))
            t_ph += 1
    conn.commit()
    print(f"[Trails] Australia: +{t_st} Wikipedia stories, +{t_ph} CC/PD photos", flush=True)

    # 5. Batched Wikipedia stories & CC/PD photos for top notable AU places
    cur.execute("""
        SELECT id, name FROM public.places
        WHERE country = 'Australia' AND (story IS NULL OR story = '')
          AND kind IN ('peak','volcano','waterfall','cave','hot_spring','pass','ruins','fort','castle')
        ORDER BY coalesce(ele_m, 0) DESC, (kind IN ('peak','volcano','waterfall')) DESC
        LIMIT 3000;
    """)
    plist = cur.fetchall()
    pcand, pseen = [], set()
    for _, nm in plist:
        s = re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip()
        if len(s) >= 5 and s.lower() not in pseen:
            pseen.add(s.lower())
            pcand.append(s)
    pwmap = {}
    for i in range(0, len(pcand), 40):
        pwmap.update(wiki_batch_info(pcand[i:i + 40]))
        time.sleep(0.15)
    p_st = 0
    p_ph_targets = []
    for pid, nm in plist:
        info = pwmap.get(re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip().lower())
        if info and AU_GEO_RE.search(info["extract"]) and OUTDOOR_RE.search(info["extract"]):
            cur.execute("UPDATE public.places SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s;",
                        (info["title"], info["url"], info["extract"], pid))
            p_st += 1
            if info.get("pageimage") and not BAD_IMG_RE.search(info["pageimage"]):
                p_ph_targets.append((pid, info["pageimage"]))
    conn.commit()
    pfnames = sorted({fn for _, fn in p_ph_targets})
    pcm = {}
    for i in range(0, len(pfnames), 40):
        pcm.update(commons_batch_photos(pfnames[i:i + 40]))
        time.sleep(0.15)
    p_ph = 0
    for pid, fn in p_ph_targets:
        cm = pcm.get(fn.replace(" ", "_").lower()) or pcm.get(fn.lower())
        if cm:
            cur.execute("""
                INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                VALUES ('p', %s, 1, %s, %s, %s, %s, %s, 'Wikimedia Commons');
            """, (pid, cm["thumb"], cm["page"], cm["title"], cm["author"], cm["license"]))
            p_ph += 1
    conn.commit()
    print(f"[Places] Australia: +{p_st} Wikipedia stories, +{p_ph} CC/PD photos", flush=True)

    # 6. Hero photo
    hero = download_hero()
    print("\n=== AUSTRALIA HERO JSON ===")
    print(json.dumps({"r-au": hero}, indent=2))
    conn.close()


if __name__ == "__main__":
    main()
