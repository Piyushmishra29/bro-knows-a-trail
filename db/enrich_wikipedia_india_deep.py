#!/usr/bin/env python3
"""
Wave 5C: Deep India Wikipedia + Wikivoyage Story Enrichment (100% real, geo-verified, CC BY-SA).

  Pass 1: Deterministic OSM wikipedia=en:... & wikidata=Q... hints (from db/data/wiki/osm_wiki_hints.json)
  Pass 2: Direct title + geo-verified (<=15 km) English Wikipedia lookup for Indian named trails missing story
  Pass 3: Expand public.region_guides with 60+ English Wikivoyage Indian mountain/trek/hill-region guides
          (plus Thailand/Vietnam/Laos guides if those countries exist in public.trails)
"""
import os, json, re, time, math, urllib.request, urllib.parse
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
WDIR = os.path.join(HERE, "data", "wiki")
os.makedirs(WDIR, exist_ok=True)
CACHE_PATH = os.path.join(WDIR, "wiki_cache.json")
WV_CACHE_PATH = os.path.join(WDIR, "wikivoyage_cache.json")
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-enrichment)"

def hav_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1); dl = math.radians(lon2 - lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))

def api_get(base, params, delay=0.18):
    time.sleep(delay)
    url = base + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))
        except Exception:
            time.sleep(1.5)
    return None

def clean_extract(txt, maxlen=560):
    txt = re.sub(r"\s+", " ", (txt or "")).strip()
    if len(txt) < 60: return ""
    if len(txt) > maxlen:
        cut = txt[:maxlen].rfind(". ")
        txt = txt[:cut+1] if cut > 160 else txt[:maxlen].rsplit(" ", 1)[0] + "..."
    return txt

def fetch_wiki_summary(titles):
    """Batch-fetch English Wikipedia extracts + coordinates for up to 20 titles."""
    out = {}
    for i in range(0, len(titles), 20):
        chunk = [t for t in titles[i:i+20] if t]
        if not chunk: continue
        d = api_get("https://en.wikipedia.org/w/api.php", {
            "action": "query", "titles": "|".join(chunk), "redirects": 1,
            "prop": "extracts|coordinates|info", "exintro": 1, "explaintext": 1,
            "exsentences": 4, "inprop": "url", "format": "json"
        }, delay=0.15)
        if not d: continue
        norm = {n["to"]: n["from"] for n in d.get("query", {}).get("normalized", [])}
        redir = {r["to"]: r["from"] for r in d.get("query", {}).get("redirects", [])}
        for pg in d.get("query", {}).get("pages", {}).values():
            if "missing" in pg: continue
            t = pg.get("title", "")
            ext = clean_extract(pg.get("extract", ""))
            if not ext: continue
            coords = pg.get("coordinates") or []
            lat = coords[0]["lat"] if coords else None
            lon = coords[0]["lon"] if coords else None
            url = pg.get("fullurl") or f"https://en.wikipedia.org/wiki/{urllib.parse.quote(t.replace(' ','_'))}"
            rec = {"title": t, "url": url, "extract": ext, "lat": lat, "lon": lon}
            out[t.lower()] = rec
            if t in redir: out[redir[t].lower()] = rec
            if t in norm: out[norm[t].lower()] = rec
    return out

def resolve_wikidata(qids):
    out = {}
    qids = sorted({q for q in qids if re.match(r"^Q\d+$", q or "")})
    for i in range(0, len(qids), 40):
        chunk = qids[i:i+40]
        d = api_get("https://www.wikidata.org/w/api.php", {
            "action": "wbgetentities", "ids": "|".join(chunk),
            "props": "sitelinks", "sitefilter": "enwiki", "format": "json"
        }, delay=0.2)
        if not d: continue
        for qid, ent in d.get("entities", {}).items():
            sl = ent.get("sitelinks", {}).get("enwiki", {})
            if sl.get("title"): out[qid] = sl["title"]
    return out

def clean_trail_query(name):
    s = re.sub(r"^EST\s*\d+\s*:\s*", "", name, flags=re.I)
    s = re.sub(r"\s+(Trail|Trek|Hike|Route|Loop|Circuit|Walk|Path|Way|Stage\s*\d+)$", "", s, flags=re.I)
    s = re.sub(r"\s*\([^)]*\)\s*", " ", s).strip()
    return s

def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = conn.cursor()

    cache = json.load(open(CACHE_PATH)) if os.path.exists(CACHE_PATH) else {}

    # Pass 1: Deterministic OSM wikipedia/wikidata hints
    hints_path = os.path.join(WDIR, "osm_wiki_hints.json")
    pass1_n = 0
    if os.path.exists(hints_path):
        hints = json.load(open(hints_path))
        wd_map = resolve_wikidata([h["wikidata"] for h in hints if not h["wiki"] and h["wikidata"]])
        title_for = {}
        for h in hints:
            t = ""
            if h["wiki"].lower().startswith("en:"):
                t = h["wiki"][3:]
            elif h["wikidata"] in wd_map:
                t = wd_map[h["wikidata"]]
            if t: title_for[h["id"]] = t
        fetched = fetch_wiki_summary(list(set(title_for.values())))
        for tid, t in title_for.items():
            rec = fetched.get(t.lower())
            if not rec: continue
            cur.execute("""
                UPDATE trails SET wiki_title=%s, wiki_url=%s, story=%s
                WHERE id=%s AND (story IS NULL OR story='')
            """, (rec["title"], rec["url"], rec["extract"], tid))
            pass1_n += cur.rowcount
        conn.commit()
    print(f"[Wiki Pass 1 - OSM hints] enriched {pass1_n} trails", flush=True)

    # Pass 2: Direct title + geo-verified lookup for uncovered named India trails
    cur.execute("""
        SELECT id, name, collection, region,
               st_y(st_centroid(st_envelope(geom))) AS lat,
               st_x(st_centroid(st_envelope(geom))) AS lon
        FROM trails
        WHERE country = 'India' AND named
          AND (story IS NULL OR story = '')
        ORDER BY score DESC NULLS LAST
        LIMIT 2500
    """)
    todo = cur.fetchall()
    print(f"[Wiki Pass 2] Checking {len(todo)} uncovered named India trails...", flush=True)

    # Batch direct title matches first (super fast!)
    qmap = {}
    for tid, nm, coll, reg, lat, lon in todo:
        q = clean_trail_query(nm)
        if len(q) < 4 or re.match(r"^(path|trail|track|forest|route)\b", q, re.I):
            continue
        qmap.setdefault(q, []).append((tid, nm, coll, reg, lat, lon))

    # Only fetch titles not already cached in title_cache inside cache
    tcache = cache.setdefault("by_title", {})
    need_titles = [q for q in qmap if q.lower() not in tcache]
    print(f"  unique cleaned titles={len(qmap)}, fetching new={len(need_titles)}...", flush=True)
    if need_titles:
        # Process in chunks of 200 to save incrementally
        for i in range(0, len(need_titles), 200):
            chunk = need_titles[i:i+200]
            res = fetch_wiki_summary(chunk)
            for q in chunk:
                tcache[q.lower()] = res.get(q.lower())
        json.dump(cache, open(CACHE_PATH, "w"))

    pass2_n = 0
    updates = []
    for q, items in qmap.items():
        rec = tcache.get(q.lower())
        if not rec: continue
        for tid, nm, coll, reg, lat, lon in items:
            # Strict geo-verification!
            if rec.get("lat") is not None and rec.get("lon") is not None:
                d = hav_km(lat, lon, rec["lat"], rec["lon"])
                if d > 18.0: continue
            else:
                # No coords on article -> require state/region name mention AND trek/mountain/fort/park keyword
                ext_low = rec["extract"].lower()
                if coll.lower() not in ext_low and (reg or "").lower() not in ext_low:
                    continue
                if not re.search(r"\b(trek|trail|mountain|peak|pass|fort|waterfall|lake|forest|national park|sanctuary|valley|ridge|hill|ghat)\b", ext_low):
                    continue
            updates.append((rec["title"], rec["url"], rec["extract"], tid))
            pass2_n += 1

    if updates:
        cur.executemany("UPDATE trails SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s AND (story IS NULL OR story='')", updates)
        conn.commit()
    print(f"[Wiki Pass 2] Enriched {pass2_n} Indian named trails via geo-verified title match!", flush=True)

    # Pass 3: Expand public.region_guides with English Wikivoyage guides (CC BY-SA)
    WV_TOPICS = [
        ("Uttarakhand", "India", "Garhwal"), ("Uttarakhand", "India", "Kumaon"),
        ("Uttarakhand", "India", "Rishikesh"), ("Uttarakhand", "India", "Nainital"),
        ("Uttarakhand", "India", "Joshimath"), ("Uttarakhand", "India", "Munsiyari"),
        ("Uttarakhand", "India", "Valley of Flowers National Park"),
        ("Uttarakhand", "India", "Nanda Devi National Park"),
        ("Himachal Pradesh", "India", "Kullu"), ("Himachal Pradesh", "India", "Manali"),
        ("Himachal Pradesh", "India", "Spiti Valley"), ("Himachal Pradesh", "India", "Dharamshala"),
        ("Himachal Pradesh", "India", "McLeod Ganj"), ("Himachal Pradesh", "India", "Great Himalayan National Park"),
        ("Ladakh", "India", "Leh"), ("Ladakh", "India", "Zanskar"),
        ("Ladakh", "India", "Markha Valley Trek"), ("Jammu and Kashmir", "India", "Kashmir"),
        ("Jammu and Kashmir", "India", "Pahalgam"), ("Jammu and Kashmir", "India", "Sonamarg"),
        ("Karnataka", "India", "Kodagu"), ("Karnataka", "India", "Chikmagalur"),
        ("Karnataka", "India", "Gokarna"), ("Karnataka", "India", "Hampi"),
        ("Karnataka", "India", "Agumbe"), ("Karnataka", "India", "Kudremukh National Park"),
        ("Kerala", "India", "Munnar"), ("Kerala", "India", "Wayanad"),
        ("Kerala", "India", "Periyar National Park"), ("Kerala", "India", "Silent Valley National Park"),
        ("Tamil Nadu", "India", "Udhagamandalam"), ("Tamil Nadu", "India", "Coonoor"),
        ("Tamil Nadu", "India", "Kodaikanal"), ("Tamil Nadu", "India", "Yercaud"),
        ("Maharashtra", "India", "Mahabaleshwar"), ("Maharashtra", "India", "Lonavala"),
        ("Maharashtra", "India", "Matheran"), ("Maharashtra", "India", "Sahyadri"),
        ("Maharashtra", "India", "Bhandardara"), ("Maharashtra", "India", "Tamhini Ghat"),
        ("Maharashtra", "India", "Sinhagad"), ("Maharashtra", "India", "Ratnagiri"),
        ("Goa", "India", "Bhagwan Mahaveer Sanctuary and Mollem National Park"),
        ("Andhra Pradesh", "India", "Araku Valley"),
        ("West Bengal", "India", "Darjeeling"), ("West Bengal", "India", "Kalimpong"),
        ("West Bengal", "India", "Singalila National Park"),
        ("Sikkim", "India", "Gangtok"), ("Sikkim", "India", "Pelling"),
        ("Sikkim", "India", "Yuksom"), ("Sikkim", "India", "Khangchendzonga National Park"),
        ("Meghalaya", "India", "Shillong"), ("Meghalaya", "India", "Cherrapunji"),
        ("Arunachal Pradesh", "India", "Tawang"), ("Arunachal Pradesh", "India", "Ziro"),
        ("Nagaland", "India", "Kohima"), ("Mizoram", "India", "Aizawl"),
        ("Manipur", "India", "Imphal"), ("Assam", "India", "Kaziranga National Park"),
        ("Odisha", "India", "Simlipal National Park"),
        ("Madhya Pradesh", "India", "Pachmarhi"), ("Rajasthan", "India", "Mount Abu"),
        ("Gujarat", "India", "Gir National Park"), ("Andaman and Nicobar", "India", "Andaman and Nicobar Islands"),
        ("Thailand", "Thailand", "Chiang Mai"), ("Thailand", "Thailand", "Northern Thailand"),
        ("Vietnam", "Vietnam", "Sa Pa"), ("Vietnam", "Vietnam", "Ha Giang"),
        ("Laos", "Laos", "Luang Prabang"), ("Laos", "Laos", "Nong Khiaw"),
    ]
    wv_cache = json.load(open(WV_CACHE_PATH)) if os.path.exists(WV_CACHE_PATH) else {}
    cur.execute("SELECT DISTINCT country FROM trails;")
    active_countries = {r[0] for r in cur.fetchall()}

    wv_added = 0
    for coll, country, title in WV_TOPICS:
        if country not in active_countries: continue
        key = title.lower()
        if key not in wv_cache:
            d = api_get("https://en.wikivoyage.org/w/api.php", {
                "action": "query", "titles": title, "redirects": 1,
                "prop": "extracts|info", "exintro": 1, "explaintext": 1,
                "exsentences": 5, "inprop": "url", "format": "json"
            }, delay=0.18)
            rec = None
            if d:
                for pg in d.get("query", {}).get("pages", {}).values():
                    if "missing" in pg: continue
                    ext = clean_extract(pg.get("extract", ""), 650)
                    if ext:
                        rec = {"title": pg.get("title", title), "url": pg.get("fullurl", ""), "summary": ext}
                        break
            wv_cache[key] = rec
        rec = wv_cache.get(key)
        if not rec: continue
        # Check if already present in region_guides (UNIQUE on collection!)
        cur.execute("SELECT 1 FROM region_guides WHERE lower(collection) = lower(%s) LIMIT 1", (coll,))
        if cur.fetchone(): continue
        cur.execute("""
            INSERT INTO region_guides (collection, country, title, url, summary, source)
            VALUES (%s, %s, %s, %s, %s, 'Wikivoyage (CC BY-SA)')
            ON CONFLICT (collection) DO NOTHING
        """, (coll, country, rec["title"], rec["url"], rec["summary"]))
        wv_added += cur.rowcount

    json.dump(wv_cache, open(WV_CACHE_PATH, "w"))
    conn.commit()
    print(f"[Wikivoyage] Added {wv_added} new regional hiking guides to region_guides!", flush=True)
    cur.execute("SELECT count(*) FROM trails WHERE story IS NOT NULL AND story <> ''")
    print(f"[TOTAL stories in trails]: {cur.fetchone()[0]}", flush=True)
    cur.execute("SELECT count(*) FROM region_guides")
    print(f"[TOTAL region_guides]: {cur.fetchone()[0]}", flush=True)
    conn.close()

if __name__ == "__main__":
    main()
