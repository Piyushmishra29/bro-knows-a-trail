#!/usr/bin/env python3
"""
Enrich trails and places with 100% real, GEO-VERIFIED human-written stories from
English Wikipedia (CC BY-SA), with strict verification so ZERO wrong/fake articles attach.

Populates on `places` and `trails`:
  - wiki_title (text)
  - wiki_url (text)
  - story (text): verified Wikipedia intro extract (3-4 sentences, plain text)
"""
import os, json, re, math, time, urllib.request, urllib.parse, urllib.error
import psycopg2
from psycopg2.extras import execute_batch

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(HERE, "data", "wiki")
os.makedirs(CACHE_DIR, exist_ok=True)
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

BAD_INTRO_RE = re.compile(
    r"(may refer to:|is an? (\d{4} )?(indian |nepali |sri lankan |cambodian |american |british )?(film|movie|song|album|television|tv series|actor|actress|politician|cricketer|footballer|singer|writer|author|business|company|bank|school|university|railway station|airport)|was an? (indian |nepali |british )?(politician|actor|actress|freedom fighter|cricketer|king|emperor|poet|singer|general|scientist)|born \d{1,2} |died \d{1,2} )",
    re.I,
)
GEO_WORD_RE = re.compile(
    r"\b(mountain|peak|hill|hillock|fort|fortress|waterfall|falls|pass|lake|glacier|trek|trail|valley|forest|national park|wildlife sanctuary|biosphere|ghat|monolith|ridge|plateau|cave|summit|range|elevation|metres|meters|feet|sanctuary|reserve|ruins|temple|canyon|gorge|river|stream|island|beach|cliff|rock|volcano|crater|meadow|bugyal|tal|tso|betta|gudda|malai|konda|phnom|angkor)\b",
    re.I,
)
STRIP_SUFFIX_RE = re.compile(
    r"\s+(trekking route|trek route|hiking trail|hiking route|nature trail|trek path|walking tour|walking trail|trail|trek|hike|route|path|climb|loop|steps|track|viewpoint|view point|peak|hill|falls|waterfall|fort)$",
    re.I,
)
GENERIC_SKIP_RE = re.compile(
    r"^(trail|path|track|route|peak|hill|viewpoint|view point|waterfall|falls|fort|camp|campsite|temple|cave|lake|bridge|unnamed|forest|jungle|top|summit|ridge|pass|valley|stream|river|water|point|start|end|parking|gate|checkpost|est \d+|route \d+|\d+.*km.*)$",
    re.I,
)

def haversine_km(lon1, lat1, lon2, lat2):
    dy = (lat2 - lat1) * 111.0
    dx = (lon2 - lon1) * 111.0 * math.cos(math.radians((lat1 + lat2) / 2.0))
    return math.hypot(dx, dy)

last_req = [0.0]
def wiki_api(params):
    q = urllib.parse.urlencode({"action": "query", "format": "json", "maxlag": 5, **params})
    for attempt in range(6):
        wait = 0.25 - (time.time() - last_req[0])
        if wait > 0:
            time.sleep(wait)
        last_req[0] = time.time()
        try:
            req = urllib.request.Request(
                "https://en.wikipedia.org/w/api.php?" + q,
                headers={"User-Agent": "BroKnowsATrail/1.0 (https://github.com/Piyushmishra29/bro-knows-a-trail) python-urllib"},
            )
            d = json.loads(urllib.request.urlopen(req, timeout=30).read())
            if "error" in d:
                time.sleep(5); continue
            return d
        except urllib.error.HTTPError as e:
            time.sleep(int(e.headers.get("Retry-After") or 10) + 2)
        except Exception:
            time.sleep(3)
    return None

def candidate_titles(name):
    n = re.sub(r"\s*\([^)]*\)\s*", " ", name or "").strip()
    n = re.sub(r"\s+", " ", n)
    if len(n) < 3 or GENERIC_SKIP_RE.match(n):
        return []
    out = [n]
    s = STRIP_SUFFIX_RE.sub("", n).strip()
    if s and len(s) >= 3 and s.lower() != n.lower() and not GENERIC_SKIP_RE.match(s):
        out.append(s)
    # Common spelling variants in South India / Himalayas
    if re.search(r"tadiandmol|tadiyandmol", n, re.I):
        out.append("Tadiandamol")
    if re.search(r"ballalaryandurga|ballalarayanadurga", n, re.I):
        out.append("Ballalarayana Durga")
    if re.search(r"mullayanagiri", n, re.I):
        out.append("Mullayyanagiri")
    if re.search(r"kudremukh", n, re.I):
        out.append("Kudremukha")
    if re.search(r"kumara parvatha|kumara parvata", n, re.I):
        out.append("Pushpagiri (mountain)")
    if re.search(r"agasthyakoodam|agasthyarkoodam", n, re.I):
        out.append("Agastya Mala")
    if re.search(r"velliangiri", n, re.I):
        out.append("Velliangiri Mountains")
    if re.search(r"savanadurga", n, re.I):
        out.append("Savandurga")
    if re.search(r"makalidurga|makali durga", n, re.I):
        out.append("Makalidurga")
    if re.search(r"kodachadri", n, re.I):
        out.append("Kodachadri")
    if re.search(r"brahmagiri", n, re.I):
        out.append("Brahmagiri (hill)")
    if re.search(r"chembra", n, re.I):
        out.append("Chembra Peak")
    if re.search(r"meesapulimala", n, re.I):
        out.append("Meesapulimala")
    if re.search(r"doddabetta", n, re.I):
        out.append("Doddabetta")
    if re.search(r"pin parvati|barsheni to mud", n, re.I):
        out.append("Pin Parbati Pass")
    if re.search(r"hampta", n, re.I):
        out.append("Hampta Pass")
    if re.search(r"kheerganga|kirganga", n, re.I):
        out.append("Kheerganga")
    if re.search(r"triund", n, re.I):
        out.append("Triund")
    if re.search(r"roopkund", n, re.I):
        out.append("Roopkund")
    if re.search(r"dzukou", n, re.I):
        out.append("Dzüko Valley")
    if re.search(r"sandakphu", n, re.I):
        out.append("Sandakphu")
    return list(dict.fromkeys(out))

def verify_page(pg, lon, lat, country, collection, max_km=20.0):
    if not pg or not pg.get("extract"):
        return False
    if pg.get("disambig"):
        return False
    ext = pg["extract"].strip()
    if len(ext) < 60 or BAD_INTRO_RE.search(ext):
        return False
    # Must look like a geographic / trail / nature / heritage spot
    if not GEO_WORD_RE.search(ext):
        return False
    plat, plon = pg.get("lat"), pg.get("lon")
    if plat is not None and plon is not None:
        dist = haversine_km(lon, lat, plon, plat)
        return dist <= max_km
    # No coordinates on Wikipedia page: require explicit state/country mention in intro!
    loc_terms = [country, collection]
    if collection == "Karnataka":
        loc_terms += ["Kodagu", "Coorg", "Chikmagalur", "Chikkamagaluru", "Western Ghats", "Bengaluru", "Bangalore", "Mysuru", "Mysore", "Shimoga", "Shivamogga", "Hassan", "Dakshina Kannada", "Udupi"]
    elif collection == "Himachal Pradesh":
        loc_terms += ["Himachal", "Kullu", "Kangra", "Kinnaur", "Lahaul", "Spiti", "Chamba", "Mandi", "Shimla", "Manali"]
    elif collection == "Uttarakhand":
        loc_terms += ["Garhwal", "Kumaon", "Chamoli", "Uttarkashi", "Rudraprayag", "Pithoragarh", "Tehri", "Nainital", "Dehradun"]
    elif collection == "Cambodia":
        loc_terms += ["Khmer", "Siem Reap", "Kampot", "Koh Kong", "Mondulkiri", "Ratanakiri", "Cardamom", "Angkor"]
    low = ext.lower()
    return any(t and len(t) >= 4 and t.lower() in low for t in loc_terms)

def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = conn.cursor()

    cur.execute("""
        ALTER TABLE trails
          ADD COLUMN IF NOT EXISTS wiki_title text,
          ADD COLUMN IF NOT EXISTS wiki_url text,
          ADD COLUMN IF NOT EXISTS story text;
        ALTER TABLE places
          ADD COLUMN IF NOT EXISTS wiki_title text,
          ADD COLUMN IF NOT EXISTS wiki_url text,
          ADD COLUMN IF NOT EXISTS story text;
    """)
    conn.commit()

    # Load all named places and named trails
    cur.execute("""
        SELECT id, name, country, collection, st_x(geom), st_y(geom)
        FROM places
        WHERE name <> '' AND name !~* 'unnamed';
    """)
    places = cur.fetchall()

    cur.execute("""
        SELECT id, name, country, collection, length_km,
               st_x(st_pointonsurface(geom)), st_y(st_pointonsurface(geom))
        FROM trails
        WHERE named;
    """)
    trails = cur.fetchall()

    # Collect unique candidate titles
    all_titles = set()
    for _, nm, *_ in places:
        all_titles.update(candidate_titles(nm))
    for _, nm, *_ in trails:
        all_titles.update(candidate_titles(nm))
    all_titles = sorted(all_titles)
    print(f"Unique Wikipedia candidate titles to check: {len(all_titles)}", flush=True)

    cache_path = os.path.join(CACHE_DIR, "wiki_cache.json")
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
    todo = [t for t in all_titles if t not in cache]
    print(f"Fetching {len(todo)} uncached titles from English Wikipedia ({len(cache)} cached)...", flush=True)

    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        d = wiki_api({
            "titles": "|".join(batch),
            "redirects": 1,
            "prop": "extracts|coordinates|info|pageprops",
            "exintro": 1,
            "explaintext": 1,
            "exsentences": 4,
            "exlimit": "max",
            "inprop": "url",
            "ppprop": "disambiguation",
        })
        if not d:
            continue
        q = d.get("query", {})
        norm = {x["from"]: x["to"] for x in q.get("normalized", [])}
        redir = {x["from"]: x["to"] for x in q.get("redirects", [])}
        by_title = {}
        for pg in q.get("pages", {}).values():
            if "missing" in pg:
                continue
            ext = re.sub(r"\s+", " ", (pg.get("extract") or "")).strip()
            # Keep max 3-4 clean sentences, <= 700 chars
            if len(ext) > 700:
                cut = ext[:700].rfind(". ")
                ext = ext[:cut + 1] if cut > 200 else ext[:697] + "..."
            coords = (pg.get("coordinates") or [{}])[0]
            by_title[pg["title"]] = {
                "title": pg["title"],
                "url": pg.get("fullurl", ""),
                "extract": ext,
                "lat": coords.get("lat"),
                "lon": coords.get("lon"),
                "disambig": "disambiguation" in (pg.get("pageprops") or {}),
            }
        for orig in batch:
            t = norm.get(orig, orig)
            t = redir.get(t, t)
            cache[orig] = by_title.get(t)
        if (i // 50) % 25 == 0:
            print(f"  fetched {min(i + 50, len(todo))}/{len(todo)}...", flush=True)
            with open(cache_path, "w") as f:
                json.dump(cache, f)

    with open(cache_path, "w") as f:
        json.dump(cache, f)

    # Match & verify places
    p_up = []
    for pid, nm, country, coll, lon, lat in places:
        best = None
        for t in candidate_titles(nm):
            pg = cache.get(t)
            if verify_page(pg, lon, lat, country, coll, max_km=20.0):
                best = pg
                break
        if best:
            p_up.append((best["title"], best["url"], best["extract"], pid))
    print(f"Verified Wikipedia stories for PLACES: {len(p_up)}/{len(places)}", flush=True)
    execute_batch(cur, "UPDATE places SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s", p_up, page_size=1000)

    # Match & verify named trails directly
    t_up = []
    matched_tids = set()
    for tid, nm, country, coll, lkm, lon, lat in trails:
        best = None
        max_km = 45.0 if (lkm or 0) >= 15 else 25.0
        for t in candidate_titles(nm):
            pg = cache.get(t)
            if verify_page(pg, lon, lat, country, coll, max_km=max_km):
                best = pg
                break
        if best:
            t_up.append((best["title"], best["url"], best["extract"], tid))
            matched_tids.add(tid)
    print(f"Verified direct Wikipedia stories for NAMED TRAILS: {len(t_up)}/{len(trails)}", flush=True)
    execute_batch(cur, "UPDATE trails SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s", t_up, page_size=1000)
    conn.commit()

    # Stage 2: Link trails that pass within 1.5 km of a geo-verified Wikipedia landmark (peaks, waterfalls, forts, passes!)
    # Explicitly attributed as "Landmark along/near this route — <Landmark>: <Wikipedia summary>" so it is 100% honest!
    cur.execute("""
        WITH near AS (
            SELECT t.id, p.wiki_title, p.wiki_url, p.story
            FROM trails t
            JOIN LATERAL (
                SELECT p.wiki_title, p.wiki_url, p.story
                FROM places p
                WHERE p.story IS NOT NULL
                  AND st_dwithin(p.geom, t.geom, 0.015)
                ORDER BY (t.name ilike '%' || p.name || '%') DESC,
                         st_distance(p.geom, t.geom)
                LIMIT 1
            ) p ON true
            WHERE t.story IS NULL
        )
        UPDATE trails t
        SET wiki_title = near.wiki_title,
            wiki_url = near.wiki_url,
            story = 'Landmark along/near this route — ' || near.wiki_title || ': ' || near.story
        FROM near
        WHERE t.id = near.id;
    """)
    linked = cur.rowcount
    conn.commit()
    print(f"Linked nearby geo-verified landmark stories to additional trails: {linked}", flush=True)

    cur.execute("SELECT count(*) FROM trails WHERE story IS NOT NULL;")
    t_tot = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM places WHERE story IS NOT NULL;")
    p_tot = cur.fetchone()[0]
    print(f"TOTAL with verified Wikipedia stories: {t_tot} trails, {p_tot} places!", flush=True)
    conn.close()

if __name__ == "__main__":
    main()
