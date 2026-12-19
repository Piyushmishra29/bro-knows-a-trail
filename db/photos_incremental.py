#!/usr/bin/env python3
"""
Incremental Wikimedia Commons Photo Fill.
  - NEVER drops public.photos, photo_cats, photo_score, or photos_rejected!
  - Reuses all cached cells in db/data/photos/c_*.json and info.json
  - Politely fetches up to MAX_NEW_CELLS uncovered 0.1 deg cells holding high-score named trails without photos
  - Inserts up to 4 verified freely licensed landscape photos per newly covered trail
"""
import os, sys, json, re, html, time, urllib.request, urllib.parse, urllib.error
import psycopg2
from psycopg2.extras import execute_values

MAX_NEW_CELLS = int(sys.argv[1]) if len(sys.argv) > 1 else 200
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data", "photos")
os.makedirs(CACHE, exist_ok=True)
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
BAD = re.compile(r"map|logo|icon|diagram|locator|coat of arms|flag|plan\b|chart|sign ?board|poster|document|scan|stamp|portrait|selfie|passport|\bbus\b|railway|station|school|college|office|hospital|shop|hotel|bank\b", re.I)
OKLIC = re.compile(r"^(cc[ -]by|cc0|public domain|pd\b|attribution|fal\b)", re.I)
last = [0.0]

def api(params):
    q = urllib.parse.urlencode({"action": "query", "format": "json", "maxlag": 5, **params})
    for _ in range(5):
        w = 1.05 - (time.time() - last[0])
        if w > 0: time.sleep(w)
        last[0] = time.time()
        try:
            r = urllib.request.Request(
                "https://commons.wikimedia.org/w/api.php?" + q,
                headers={"User-Agent": "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online)"},
            )
            d = json.load(urllib.request.urlopen(r, timeout=30))
            if "error" in d: time.sleep(5); continue
            return d
        except urllib.error.HTTPError as e:
            time.sleep(min(30, int(e.headers.get("Retry-After") or 10)))
        except Exception:
            time.sleep(4)
    return None

def main():
    db = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = db.cursor()

    # Load rejected pages so we never re-insert rejected photos
    rejected = set()
    cur.execute("SELECT to_regclass('public.photos_rejected');")
    if cur.fetchone()[0]:
        cur.execute("SELECT page FROM photos_rejected WHERE page IS NOT NULL")
        rejected = {r[0] for r in cur.fetchall()}

    # 1. Load all already-cached cells first
    pts = {}
    cached_files = [f for f in os.listdir(CACHE) if f.startswith("c_") and f.endswith(".json")]
    for fn in cached_files:
        try:
            g = json.load(open(os.path.join(CACHE, fn)))
            for t, la, lo in g:
                if re.search(r"\.jpe?g$", t, re.I) and not BAD.search(t):
                    pts[t] = (la, lo)
        except Exception:
            continue
    print(f"[Photos] Loaded {len(cached_files)} cached cells -> {len(pts)} unique candidate images", flush=True)

    # 2. Identify top uncovered 0.1 deg cells holding named trails WITHOUT photos (prioritize India!)
    cur.execute("""
        SELECT round(st_x(st_centroid(st_envelope(t.geom)))::numeric, 1) AS x,
               round(st_y(st_centroid(st_envelope(t.geom)))::numeric, 1) AS y,
               sum(CASE WHEN t.country='India' THEN 10 ELSE 2 END + coalesce(t.score,0)) AS prio
        FROM trails t
        WHERE t.named
          AND NOT EXISTS (SELECT 1 FROM photos p WHERE p.kind='t' AND p.ref_id=t.id)
        GROUP BY 1, 2
        ORDER BY prio DESC
        LIMIT 1200
    """)
    fetched = 0
    for x, y, _ in cur.fetchall():
        if fetched >= MAX_NEW_CELLS: break
        p = os.path.join(CACHE, f"c_{x}_{y}.json")
        if os.path.exists(p): continue
        d = api({"list": "geosearch", "gscoord": f"{y}|{x}", "gsradius": 8000, "gslimit": 250, "gsnamespace": 6})
        if d is None: continue
        g = [(i["title"], i["lat"], i["lon"]) for i in d.get("query", {}).get("geosearch", [])]
        json.dump(g, open(p, "w"))
        for t, la, lo in g:
            if re.search(r"\.jpe?g$", t, re.I) and not BAD.search(t):
                pts[t] = (la, lo)
        fetched += 1
        if fetched % 40 == 0:
            print(f"  fetched {fetched}/{MAX_NEW_CELLS} new cells, total candidates={len(pts)}", flush=True)
    print(f"[Photos] Fetched {fetched} new cells -> {len(pts)} total candidate images", flush=True)

    # 3. Match candidate points ONLY against trails currently missing photos (named OR >=2km)
    cur.execute("DROP TABLE IF EXISTS commons_inc; CREATE UNLOGGED TABLE commons_inc (title text, geom geometry(Point,4326));")
    execute_values(cur, "INSERT INTO commons_inc VALUES %s", [(t, f"SRID=4326;POINT({lo} {la})") for t, (la, lo) in pts.items()], page_size=5000)
    cur.execute("CREATE INDEX ON commons_inc USING gist (geom); ANALYZE commons_inc;")
    cur.execute("""
        SELECT t.id, c.title, c.d
        FROM trails t
        CROSS JOIN LATERAL (
            SELECT title, st_distance(c.geom::geography, t.geom::geography) AS d
            FROM commons_inc c
            WHERE st_dwithin(c.geom, t.geom, 0.004)
            ORDER BY c.geom <-> t.geom
            LIMIT 6
        ) c
        WHERE (t.named OR t.length_km >= 2.0)
          AND NOT EXISTS (SELECT 1 FROM photos p WHERE p.kind='t' AND p.ref_id=t.id)
    """)
    match = cur.fetchall()
    titles = sorted({m[1] for m in match})
    print(f"[Photos] Matched {len(match)} trail-photo pairs ({len(titles)} unique titles)", flush=True)

    # 4. Load info.json cache & fetch metadata only for missing titles (cap at 1500 to stay fast)
    ip = os.path.join(CACHE, "info.json")
    info = json.load(open(ip)) if os.path.exists(ip) else {}
    todo = [t for t in titles if t not in info][:1500]
    for i in range(0, len(todo), 50):
        d = api({"titles": "|".join(todo[i:i+50]), "prop": "imageinfo", "iiprop": "url|extmetadata|mime|size",
                 "iiurlwidth": 960, "iiextmetadatafilter": "Artist|LicenseShortName"})
        if d is None: continue
        norm = {n["to"]: n["from"] for n in d.get("query", {}).get("normalized", [])}
        for pg in d.get("query", {}).get("pages", {}).values():
            ii = (pg.get("imageinfo") or [{}])[0]; em = ii.get("extmetadata", {})
            lic = em.get("LicenseShortName", {}).get("value", "")
            t = norm.get(pg["title"], pg["title"])
            ok = ii.get("mime") == "image/jpeg" and ii.get("width", 0) >= 900 and ii.get("width", 0) >= ii.get("height", 1) * 0.9 and OKLIC.match(lic)
            au = html.unescape(re.sub(r"<[^>]+>", "", em.get("Artist", {}).get("value", ""))).strip()[:80] or "Wikimedia Commons contributor"
            info[t] = {"thumb": ii.get("thumburl", "").split("?")[0], "page": ii.get("descriptionurl", ""), "author": au, "license": lic} if ok else None
    json.dump(info, open(ip, "w"))

    # 5. Insert ONLY new photos into public.photos (append safely!)
    rows = []; per_t = {}
    for tid, t, dist in sorted(match, key=lambda m: (m[0], m[2])):
        o = info.get(t)
        if not o or not o.get("thumb") or o.get("page") in rejected: continue
        c = per_t.get(tid, 0)
        if c >= 4: continue
        per_t[tid] = c + 1
        rows.append(("t", tid, c, o["thumb"], o["page"], re.sub(r"^File:|\.jpe?g$", "", t, flags=re.I)[:120], o["author"], o["license"], "Wikimedia Commons"))
    if rows:
        execute_values(cur, "INSERT INTO photos (kind, ref_id, rank, thumb, page, title, author, license, source) VALUES %s", rows, page_size=2000)
    cur.execute("DROP TABLE IF EXISTS commons_inc;")
    db.commit()
    cur.execute("SELECT count(DISTINCT ref_id), count(*) FROM photos WHERE kind='t'")
    print(f"[Photos] DONE: +{len(rows)} new photos on +{len(per_t)} newly covered trails. Total trails w/ photos={cur.fetchone()}", flush=True)
    db.close()

if __name__ == "__main__":
    main()
