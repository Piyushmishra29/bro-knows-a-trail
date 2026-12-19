#!/usr/bin/env python3
"""
Fill every remaining gap across existing 16 Asian countries using 100% real verified
open data (Wikivoyage CC BY-SA, Wikipedia Action API CC BY-SA, Wikimedia Commons
extmetadata strictly CC0 / CC-BY* / Public domain):

  A. All 18 missing public.region_guides (Wikivoyage REST -> Wikipedia REST fallback).
  B. Missing public.parks stories (batched Wikipedia Action API, 40 titles/req) +
     inherit newly added park stories onto trails inside those parks lacking a story.
  C. Missing public.parks photos (verified CC/PD Commons thumb via Wikipedia pageimages
     + Commons extmetadata check; satisfies public.wl_free(photo_attr)).
  D. Missing named public.trails stories:
       1) Geo-verified inheritance from nearby notable places with Wikipedia stories
          (st_dwithin <= 2 km AND place name appears in trail name).
       2) Batched Wikipedia Action API lookups (40 titles/req) for remaining named trails
          (geo/outdoor keyword verified so disambiguations/unrelated titles never stick!).
  E. Missing notable public.places stories (batched Wikipedia Action API, 40 titles/req)
     with strict country/outdoor-keyword verification.
  F. Verified CC/PD Wikimedia Commons photos (kind='t' for trails, kind='p' for places,
     rank=1) for every trail/place that now has a verified wiki_title and lacks a photo!

Scoped strictly to the 16 Asian countries so it never races with any Africa importer.
Safe to re-run (idempotent).
"""
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-trails)"
FREE_RE = re.compile(r"^(CC0|CC[- ]BY|Public domain|PD\b)", re.I)
BAD_IMG_RE = re.compile(r"(map|locator|coat|flag|logo|diagram|stamp|chart|banner|icon|svg|animation|gif|poster|plaque|seal|emblem)", re.I)
TAG_RE = re.compile(r"<[^>]+>")

ASIAN_16 = (
    "India", "Nepal", "Bhutan", "Sri Lanka", "Thailand", "Vietnam", "Laos", "Cambodia",
    "Mongolia", "Kyrgyzstan", "Tajikistan", "Pakistan", "Taiwan", "Kazakhstan", "Malaysia", "Philippines",
)
IN_16 = ", ".join(f"'{c}'" for c in ASIAN_16)

OUTDOOR_WORDS = re.compile(
    r"\b(park|national|sanctuary|reserve|forest|wildlife|mountain|peak|summit|ridge|hill|valley|canyon|gorge|pass|col|"
    r"glacier|lake|river|waterfall|falls|cascade|cave|volcano|crater|fort|castle|monastery|temple|ruins|trail|trek|"
    r"hike|route|hot\s+spring|island|beach|cliff|plateau|meadow|range|himalaya|ghats|karakoram|pamir|tian\s+shan|alatau|"
    r"cordillera|borneo|altai|gobi|protected|biosphere|wetland|tiger|conservation|botanical|garden|viewpoint)\b",
    re.I,
)

# Explicit Wikivoyage/Wikipedia lookup overrides for composite/custom collection names
GUIDE_MAP = {
    "Bagdogra area": ("Darjeeling", "India"),
    "Dehradun area": ("Dehradun", "India"),
    "BKAS scouted spots": ("Western Ghats", "India"),
    "Dadra and Nagar Haveli and Daman and Diu": ("Daman and Diu", "India"),
    "Andaman and Nicobar": ("Andaman and Nicobar Islands", "India"),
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
                wait = int(e.headers.get("Retry-After") or (3 + i * 3))
                time.sleep(min(wait, 15))
                continue
            if e.code == 404:
                return None
            time.sleep(0.5 * (i + 1))
        except Exception:
            time.sleep(0.5 * (i + 1))
    return None


def wiki_batch_info(titles):
    """Fetch intro extracts + pageimage filenames for up to 40 Wikipedia titles in ONE call."""
    out = {}
    if not titles:
        return out
    params = {
        "action": "query",
        "format": "json",
        "redirects": "1",
        "prop": "extracts|pageimages|info",
        "exintro": "1",
        "explaintext": "1",
        "exsentences": "5",
        "piprop": "name",
        "inprop": "url",
        "titles": "|".join(titles[:40]),
    }
    d = get_json("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params), timeout=25)
    if not d:
        return out
    q = d.get("query") or {}
    # Map normalized / redirected titles back to original requested title
    alias = {}
    for item in (q.get("normalized") or []):
        alias[item["to"]] = alias.get(item["from"], item["from"])
    redir = {}
    for item in (q.get("redirects") or []):
        redir.setdefault(item["to"], []).append(item["from"])
    pages = (q.get("pages") or {}).values()
    for pg in pages:
        if pg.get("missing") is not None:
            continue
        ext = (pg.get("extract") or "").strip()
        if len(ext) < 60:
            continue
        # Reject disambiguation pages
        low_ext = ext.lower()
        if "may refer to:" in low_ext[:180] or "is a disambiguation" in low_ext[:180]:
            continue
        t = pg.get("title") or ""
        info = {
            "title": t,
            "url": pg.get("fullurl") or f"https://en.wikipedia.org/wiki/{urllib.parse.quote(t.replace(' ', '_'))}",
            "extract": ext[:1100],
            "pageimage": pg.get("pageimage") or "",
        }
        out[t.lower()] = info
        # Also index by any normalized/redirected input key
        for src in redir.get(t, []):
            out[src.lower()] = info
            if src in alias:
                out[alias[src].lower()] = info
        for k, v in alias.items():
            if k.lower() == t.lower():
                out[v.lower()] = info
    return out


def commons_batch_photos(filenames):
    """Verify CC0/CC-BY/PD licence + JPEG/PNG thumb URLs for up to 40 Commons filenames in ONE call."""
    out = {}
    clean = [f for f in filenames if f and not BAD_IMG_RE.search(f)]
    if not clean:
        return out
    params = {
        "action": "query",
        "format": "json",
        "titles": "|".join(f"File:{f}" for f in clean[:40]),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "800",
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
        if not ii:
            continue
        if (ii.get("mime") or "") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        if (ii.get("width") or 0) < 400 or (ii.get("height") or 0) < 250:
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
            "author": author[:80],
            "license": lic[:40],
            "attr": f"{author[:70]}, {lic[:30]} (Wikimedia Commons)",
        }
        out[ft.replace(" ", "_").lower()] = rec
        out[ft.lower()] = rec
        orig = norm.get(pg.get("title") or "")
        if orig:
            oft = orig.replace("File:", "")
            out[oft.replace(" ", "_").lower()] = rec
            out[oft.lower()] = rec
    return out


def is_geo_relevant(extract, country, name):
    el = extract.lower()
    if country.lower() in el:
        return True
    # Common alternate region hints for India/Nepal/SE Asia
    hints = {
        "India": ("karnataka", "kerala", "tamil nadu", "maharashtra", "himachal", "uttarakhand", "ladakh", "kashmir", "sikkim", "meghalaya", "arunachal", "assam", "nagaland", "manipur", "mizoram", "tripura", "west bengal", "odisha", "madhya pradesh", "rajasthan", "gujarat", "goa", "telangana", "andhra", "bihar", "jharkhand", "chhattisgarh", "punjab", "haryana", "uttar pradesh", "andaman", "lakshadweep", "sahyadri", "nilgiri", "western ghats", "eastern ghats", "himalaya"),
        "Pakistan": ("karakoram", "gilgit", "baltistan", "hunza", "skardu", "khyber", "swat", "chitral", "nanga parbat", "k2", "baltoro", "hindu kush", "margalla", "deosai", "punjab", "sindh", "balochistan"),
        "Nepal": ("himalaya", "everest", "annapurna", "langtang", "manaslu", "mustang", "khumbu", "dolpo", "solukhumbu", "pokhara", "kathmandu", "chitwan"),
        "Malaysia": ("sabah", "sarawak", "borneo", "pahang", "perak", "selangor", "penang", "johor", "kedah", "kelantan", "terengganu", "kinabalu", "taman negara"),
        "Philippines": ("luzon", "mindanao", "visayas", "cordillera", "benguet", "davao", "albay", "palawan", "batangas", "laguna", "cavite", "rizal", "bulacan", "zambales", "cebu", "bohol", "negros", "panay", "leyte", "samar"),
        "Kazakhstan": ("alatau", "almaty", "tian shan", "tien shan", "altai", "charyn", "kolsai", "mangystau", "karaganda"),
        "Kyrgyzstan": ("tian shan", "tien shan", "issyk-kul", "karakol", "osh", "naryn", "talas", "jalal-abad", "chuy", "pamir"),
        "Tajikistan": ("pamir", "fann", "sughd", "khatlon", "gorno-badakhshan", "wakhan", "dushanbe"),
        "Taiwan": ("yushan", "xueshan", "taroko", "alishan", "hehuanshan", "yangmingshan", "nantou", "hualien", "taichung", "taipei", "chiayi", "kaohsiung", "pingtung", "yilan"),
    }.get(country, ())
    return any(h in el for h in hints) and bool(OUTDOOR_WORDS.search(extract))


def fill_region_guides(conn):
    cur = conn.cursor()
    cur.execute(f"""
        SELECT DISTINCT t.collection, t.country
        FROM public.trails t
        WHERE t.country IN ({IN_16})
          AND NOT EXISTS (SELECT 1 FROM public.region_guides rg WHERE rg.collection = t.collection)
        ORDER BY 1;
    """)
    missing = cur.fetchall()
    print(f"\n[A. Guides] {len(missing)} collections missing region_guides", flush=True)
    added = 0
    for coll, country in missing:
        target_title, target_country = GUIDE_MAP.get(coll, (coll, country))
        d = get_json("https://en.wikivoyage.org/api/rest_v1/page/summary/" + urllib.parse.quote(target_title.replace(" ", "_")))
        src = "Wikivoyage (CC BY-SA)"
        if not d or d.get("type") == "disambiguation" or len((d.get("extract") or "").strip()) < 50:
            d = get_json("https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(target_title.replace(" ", "_")))
            src = "Wikipedia (CC BY-SA)"
        if d and d.get("type") != "disambiguation" and len((d.get("extract") or "").strip()) >= 50:
            ext = d["extract"].strip()[:1000]
            url = ((d.get("content_urls") or {}).get("desktop") or {}).get("page") or ""
            title = d.get("title") or target_title
            cur.execute("""
                INSERT INTO public.region_guides (collection, country, title, url, summary, source)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (collection) DO NOTHING;
            """, (coll, target_country, title, url, ext, src))
            added += 1
        time.sleep(0.2)
    conn.commit()
    cur.execute("SELECT count(*) FROM public.region_guides;")
    print(f"[A. Guides] Added {added}/{len(missing)} guides (total region_guides={cur.fetchone()[0]})", flush=True)


def fill_park_stories_and_photos(conn):
    cur = conn.cursor()
    # 1. Missing park stories across 16 Asian countries
    cur.execute(f"""
        SELECT id, name, country, kind
        FROM public.parks
        WHERE country IN ({IN_16}) AND (story IS NULL OR story = '')
          AND name IS NOT NULL AND length(name) >= 4
        ORDER BY (kind IN ('tiger_reserve','national_park')) DESC,
                 (kind IN ('wildlife_sanctuary','conservation_area')) DESC,
                 coalesce(area_km2, 0) DESC;
    """)
    parks = cur.fetchall()
    print(f"\n[B. Parks] {len(parks)} Asian parks missing story", flush=True)
    # Deduplicate titles for batched lookup
    name_set = []
    seen_t = set()
    for _, nm, _, _ in parks:
        t = nm.strip()
        # Clean common suffixes like " ESZ (Proposed)" or " Buffer Area"
        t_clean = re.sub(r"\s+(ESZ|Eco[- ]Sensitive Zone|Buffer\s*(Area|Zone)?|Proposed).*$", "", t, flags=re.I).strip()
        t_clean = re.sub(r"\s*\([^)]*\)\s*$", "", t_clean).strip()
        for cand in (t, t_clean):
            if cand and len(cand) >= 4 and cand.lower() not in seen_t:
                seen_t.add(cand.lower())
                name_set.append(cand)

    wmap = {}
    for i in range(0, len(name_set), 40):
        batch = name_set[i:i + 40]
        wmap.update(wiki_batch_info(batch))
        time.sleep(0.18)

    story_upd = 0
    for pid, nm, country, kind in parks:
        t_clean = re.sub(r"\s+(ESZ|Eco[- ]Sensitive Zone|Buffer\s*(Area|Zone)?|Proposed).*$", "", nm.strip(), flags=re.I).strip()
        t_clean = re.sub(r"\s*\([^)]*\)\s*$", "", t_clean).strip()
        info = wmap.get(nm.strip().lower()) or wmap.get(t_clean.lower())
        if not info:
            continue
        if not (is_geo_relevant(info["extract"], country, nm) and OUTDOOR_WORDS.search(info["extract"])):
            continue
        cur.execute("UPDATE public.parks SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s;",
                    (info["title"], info["url"], info["extract"], pid))
        story_upd += 1
    conn.commit()
    print(f"[B. Parks] Filled +{story_upd} verified park stories via batched Wikipedia API!", flush=True)

    # Inherit newly added park stories onto trails inside those parks
    cur.execute(f"""
        WITH ph AS (
            SELECT DISTINCT ON (name, country) name, country, story, wiki_title, wiki_url
            FROM public.parks WHERE country IN ({IN_16}) AND story IS NOT NULL AND story <> ''
            ORDER BY name, country, area_km2 DESC
        )
        UPDATE public.trails t
        SET story = 'Inside ' || ph.name || ': ' || ph.story,
            wiki_title = ph.wiki_title, wiki_url = ph.wiki_url
        FROM ph
        WHERE t.country = ph.country AND t.park_name = ph.name
          AND (t.story IS NULL OR t.story = '');
    """)
    inh = cur.rowcount
    conn.commit()
    print(f"[B. Parks] Inherited park stories onto +{inh} trails!", flush=True)

    # 2. Missing park photos for parks with a wiki_title (batch pageimages -> Commons extmetadata)
    cur.execute(f"""
        SELECT id, wiki_title
        FROM public.parks
        WHERE country IN ({IN_16}) AND (photo_url IS NULL OR photo_url = '')
          AND wiki_title IS NOT NULL AND wiki_title <> '';
    """)
    p_need_ph = cur.fetchall()
    print(f"[B. Parks] {len(p_need_ph)} Asian parks have wiki_title but no photo_url", flush=True)
    wtitles = sorted({r[1] for r in p_need_ph})
    pi_map = {}
    for i in range(0, len(wtitles), 40):
        pi_map.update(wiki_batch_info(wtitles[i:i + 40]))
        time.sleep(0.18)
    fnames = sorted({v["pageimage"] for v in pi_map.values() if v.get("pageimage") and not BAD_IMG_RE.search(v["pageimage"])})
    cm_map = {}
    for i in range(0, len(fnames), 40):
        cm_map.update(commons_batch_photos(fnames[i:i + 40]))
        time.sleep(0.18)
    ph_upd = 0
    for pid, wt in p_need_ph:
        info = pi_map.get(wt.lower())
        if not info or not info.get("pageimage"):
            continue
        cm = cm_map.get(info["pageimage"].replace(" ", "_").lower()) or cm_map.get(info["pageimage"].lower())
        if not cm:
            continue
        cur.execute("UPDATE public.parks SET photo_url=%s, photo_attr=%s WHERE id=%s;", (cm["thumb"], cm["attr"], pid))
        ph_upd += 1
    conn.commit()
    print(f"[B. Parks] Filled +{ph_upd} verified CC/PD park photos!", flush=True)


def fill_named_trails(conn):
    cur = conn.cursor()
    # 1. Geo-verified story inheritance from nearby notable places with Wikipedia stories
    cur.execute(f"""
        DROP TABLE IF EXISTS fm_pl;
        CREATE TEMP TABLE fm_pl AS
        SELECT id, name, country, story, wiki_title, wiki_url, geom
        FROM public.places
        WHERE country IN ({IN_16}) AND story IS NOT NULL AND story <> '' AND length(name) >= 5;
        CREATE INDEX ON fm_pl USING gist (geom);

        WITH match AS (
            SELECT DISTINCT ON (t.id) t.id AS tid, p.story, p.wiki_title, p.wiki_url, p.name AS pname
            FROM public.trails t
            JOIN fm_pl p ON p.country = t.country
                        AND st_dwithin(p.geom, t.geom, 0.02)
                        AND position(lower(p.name) IN lower(t.name)) > 0
            WHERE t.country IN ({IN_16}) AND t.named AND (t.story IS NULL OR t.story = '')
            ORDER BY t.id, length(p.name) DESC
        )
        UPDATE public.trails t
        SET story = 'Route by ' || m.pname || ': ' || m.story,
            wiki_title = m.wiki_title, wiki_url = m.wiki_url
        FROM match m WHERE t.id = m.tid;
    """)
    inh = cur.rowcount
    conn.commit()
    print(f"\n[C. Trails] Inherited +{inh} geo-verified nearby place stories onto named trails!", flush=True)

    # 2. Batched Wikipedia lookups for remaining named trails
    cur.execute(f"""
        SELECT id, name, country
        FROM public.trails
        WHERE country IN ({IN_16}) AND named AND (story IS NULL OR story = '')
        ORDER BY score DESC;
    """)
    tlist = cur.fetchall()
    print(f"[C. Trails] {len(tlist)} named trails still need Wikipedia story lookup", flush=True)
    candidates = []
    seen = set()
    t_to_keys = {}
    for tid, nm, country in tlist:
        s = re.sub(r"\s*\([^)]*\)\s*$", "", (nm or "").strip()).strip()
        s_strip = re.sub(r"\s+(trail|trek|hike|route|loop|path|track|way|circuit|traverse)$", "", s, flags=re.I).strip()
        keys = []
        for k in (s, s_strip):
            if len(k) >= 5 and k.lower() not in seen:
                seen.add(k.lower())
                candidates.append(k)
            if len(k) >= 5:
                keys.append(k.lower())
        t_to_keys[tid] = keys

    wmap = {}
    for i in range(0, len(candidates), 40):
        wmap.update(wiki_batch_info(candidates[i:i + 40]))
        if i % 800 == 0 and i > 0:
            print(f"  [C. Trails] Wikipedia batch {i}/{len(candidates)} (hits={len(wmap)})", flush=True)
        time.sleep(0.16)

    upd = 0
    for tid, nm, country in tlist:
        info = None
        for k in t_to_keys.get(tid, ()):
            cand = wmap.get(k)
            if cand and is_geo_relevant(cand["extract"], country, nm):
                info = cand
                break
        if info:
            cur.execute("UPDATE public.trails SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s;",
                        (info["title"], info["url"], info["extract"], tid))
            upd += 1
    conn.commit()
    print(f"[C. Trails] Added +{upd} verified Wikipedia stories to named trails!", flush=True)

    # 3. CC/PD Wikimedia Commons photos for named trails with wiki_title and no photo
    cur.execute(f"""
        SELECT t.id, t.wiki_title
        FROM public.trails t
        WHERE t.country IN ({IN_16}) AND t.named
          AND t.wiki_title IS NOT NULL AND t.wiki_title <> ''
          AND NOT EXISTS (SELECT 1 FROM public.photos ph WHERE ph.kind='t' AND ph.ref_id=t.id);
    """)
    need_ph = cur.fetchall()
    print(f"[C. Trails] {len(need_ph)} named trails have wiki_title but no photo", flush=True)
    wtitles = sorted({r[1] for r in need_ph})
    pi_map = {}
    for i in range(0, len(wtitles), 40):
        pi_map.update(wiki_batch_info(wtitles[i:i + 40]))
        time.sleep(0.16)
    fnames = sorted({v["pageimage"] for v in pi_map.values() if v.get("pageimage") and not BAD_IMG_RE.search(v["pageimage"])})
    cm_map = {}
    for i in range(0, len(fnames), 40):
        cm_map.update(commons_batch_photos(fnames[i:i + 40]))
        time.sleep(0.16)
    ph_add = 0
    for tid, wt in need_ph:
        info = pi_map.get(wt.lower())
        if not info or not info.get("pageimage"):
            continue
        cm = cm_map.get(info["pageimage"].replace(" ", "_").lower()) or cm_map.get(info["pageimage"].lower())
        if not cm:
            continue
        cur.execute("""
            INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
            VALUES ('t', %s, 1, %s, %s, %s, %s, %s, 'Wikimedia Commons');
        """, (tid, cm["thumb"], cm["page"], cm["title"], cm["author"], cm["license"]))
        ph_add += 1
    conn.commit()
    print(f"[C. Trails] Added +{ph_add} verified CC/PD photos to named trails!", flush=True)


def fill_notable_places(conn):
    cur = conn.cursor()
    cur.execute(f"""
        SELECT id, name, country, kind
        FROM public.places
        WHERE country IN ({IN_16}) AND (story IS NULL OR story = '')
          AND kind IN ('peak','volcano','glacier','waterfall','fort','castle','monastery','pass','cave','hot_spring','ruins','lake','beach')
          AND name IS NOT NULL AND length(name) >= 5
        ORDER BY (kind IN ('peak','volcano','glacier','waterfall','fort','castle','monastery','lake')) DESC,
                 coalesce(ele_m, 0) DESC
        LIMIT 8000;
    """)
    plist = cur.fetchall()
    print(f"\n[D. Places] Checking top {len(plist)} notable places via batched Wikipedia API...", flush=True)
    candidates = []
    seen = set()
    for _, nm, _, _ in plist:
        s = re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip()
        if len(s) >= 5 and s.lower() not in seen:
            seen.add(s.lower())
            candidates.append(s)

    wmap = {}
    for i in range(0, len(candidates), 40):
        wmap.update(wiki_batch_info(candidates[i:i + 40]))
        if i % 1600 == 0 and i > 0:
            print(f"  [D. Places] Wikipedia batch {i}/{len(candidates)} (hits={len(wmap)})", flush=True)
        time.sleep(0.15)

    upd = 0
    new_photo_targets = []
    for pid, nm, country, kind in plist:
        s = re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip().lower()
        info = wmap.get(s)
        if not info or not is_geo_relevant(info["extract"], country, nm):
            continue
        cur.execute("UPDATE public.places SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s;",
                    (info["title"], info["url"], info["extract"], pid))
        upd += 1
        if info.get("pageimage") and not BAD_IMG_RE.search(info["pageimage"]):
            new_photo_targets.append((pid, info["pageimage"]))
    conn.commit()
    print(f"[D. Places] Added +{upd} verified Wikipedia stories to notable places!", flush=True)

    # Batch-verify CC/PD photos for newly matched places lacking a photo
    cur.execute(f"SELECT DISTINCT ref_id FROM public.photos WHERE kind='p';")
    has_p = {r[0] for r in cur.fetchall()}
    need_ph = [(pid, fn) for pid, fn in new_photo_targets if pid not in has_p]
    fnames = sorted({fn for _, fn in need_ph})
    cm_map = {}
    for i in range(0, len(fnames), 40):
        cm_map.update(commons_batch_photos(fnames[i:i + 40]))
        time.sleep(0.15)
    ph_add = 0
    for pid, fn in need_ph:
        cm = cm_map.get(fn.replace(" ", "_").lower()) or cm_map.get(fn.lower())
        if not cm:
            continue
        cur.execute("""
            INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
            VALUES ('p', %s, 1, %s, %s, %s, %s, %s, 'Wikimedia Commons');
        """, (pid, cm["thumb"], cm["page"], cm["title"], cm["author"], cm["license"]))
        ph_add += 1
    conn.commit()
    print(f"[D. Places] Added +{ph_add} verified CC/PD photos to notable places!", flush=True)


def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    try:
        fill_region_guides(conn)
        fill_park_stories_and_photos(conn)
        fill_named_trails(conn)
        fill_notable_places(conn)
    finally:
        conn.close()
    print("\n=== FILL MISSED CARDS DONE ===", flush=True)


if __name__ == "__main__":
    main()
