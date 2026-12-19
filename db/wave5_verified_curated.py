#!/usr/bin/env python3
r"""
Wave 5B: Official Curated Trail Matching, Rich OSM Tag Extraction & Primary Landmark Promotion.

  1. Official Karnataka Forest Dept (aranyavihaara.karnataka.gov.in — 23 treks in db/data/official/aranya_vihaara.json)
  2. Official Tamil Nadu Forest Dept (trektamilnadu.com — 44 treks in db/data/official/trek_tn.json)
  3. Epic Sahyadri Trail (hikex.in/est — 40 stage titles in db/data/official/hikex_est.json)
  4. Native OSM rich tags (in-rich-ways.osm.pbf + in-more-rels.osm.pbf: wikipedia, wikidata, description,
     from/to/via, sac_scale, trail_visibility)
  5. Conservative primary landmark trail promotion across ALL India: for every named peak, waterfall,
     hill fort, mountain pass, or alpine lake in public.places with no named trail within 1.0 km,
     promote the SINGLE best touching unnamed trail (within 150 m, >=1.2 km or >=90 m gain)
     to '<Landmark Name> Trail' or '<Landmark Name> Trek'.
"""
import os, json, re, html as html_lib, subprocess
from collections import Counter
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
SCRATCH = "/home/piyushmishra/.gemini/antigravity-cli/brain/060abdca-14f5-42f4-a2dc-b18b0fe639ec/scratch"
OFF = os.path.join(HERE, "data", "official")
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

def strip_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html_lib.unescape(re.sub(r"\s+", " ", s)).strip()
    return s

def norm_name(s):
    s = re.sub(r"\b(trek|trekking|trail|falls|waterfall|waterfalls|fort|betta|kote|peak|hill|hills|nature|long|short|via)\b", " ", s, flags=re.I)
    s = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    return s

def apply_hikex_est(cur):
    p = os.path.join(OFF, "hikex_est.json")
    if not os.path.exists(p): return 0
    stages = json.load(open(p))
    updated = 0
    for st in stages:
        n = int(st["stage"])
        title = st["title"].strip()
        new_name = f"EST {n:02d}: {title}"
        desc_add = f"Stage {n} of the Epic Sahyadri Trail across the Maharashtra Western Ghats ({title})."
        cur.execute(r"""
            UPDATE trails
            SET name = %s,
                named = true,
                description = CASE
                    WHEN coalesce(description,'') = '' OR description ~* '^Official OpenStreetMap|^Mapped by OpenStreetMap'
                    THEN %s
                    WHEN position('Epic Sahyadri Trail' in description) = 0
                    THEN description || ' ' || %s
                    ELSE description
                END
            WHERE country = 'India'
              AND collection = 'Maharashtra'
              AND (name ~* %s OR name = %s OR name = %s)
        """, (new_name, desc_add, desc_add, rf'^EST\s*0?{n}\s*$', f"EST {n}", f"EST {n:02d}"))
        updated += cur.rowcount
    print(f"[EST] Updated {updated} Epic Sahyadri Trail stage rows", flush=True)
    return updated

def apply_aranya_vihaara(cur):
    p = os.path.join(OFF, "aranya_vihaara.json")
    if not os.path.exists(p): return 0
    treks = json.load(open(p))
    # Map Kannada/alternate spellings cleanly to canonical search tokens
    matched = 0
    for tr in treks:
        raw_name = re.sub(r"\s+", " ", (tr.get("name") or "")).strip()
        if not raw_name: continue
        # Title-case ALL CAPS names like HULUKUDI BETTA
        clean = raw_name.title() if raw_name.isupper() else raw_name
        clean = re.sub(r"\s*-\s*", " - ", clean).strip(" -")
        desc_plain = strip_html(tr.get("description") or "")[:650]
        dist = tr.get("distance")
        dur = tr.get("duration")
        sp = (tr.get("start_point") or "").strip()
        ep = (tr.get("end_point") or "").strip()
        meta = f"Official Karnataka Forest Department trek (permit & guide booking via aranyavihaara.karnataka.gov.in)."
        if sp and ep:
            meta += f" Route: {sp} to {ep}."
        if dist:
            meta += f" Official distance: {dist} km."
        if dur and dur != "00:00:00":
            meta += f" Typical duration: {dur[:5]} hrs."
        full_note = (desc_plain + " " + meta).strip() if desc_plain else meta

        # Search tokens (handle Tadiyandmole -> Tadiandamol, Kumaraparvatha -> Kumara Parvatha, Nethravathi -> Netravati, Ballalarayandurgakote -> Ballalarayana)
        tokens = [clean, (tr.get("alternate_name") or "").strip()]
        low = clean.lower()
        if "tadiyandmole" in low: tokens += ["Tadiandamol", "Tadiyandamol"]
        if "kumaraparvatha" in low: tokens += ["Kumara Parvatha", "Pushpagiri"]
        if "nethravathi" in low: tokens += ["Netravati", "Netravathi"]
        if "ballalarayandurga" in low: tokens += ["Ballalarayana", "Ballalarayanadurga"]
        if "nishaanimotte" in low: tokens += ["Nishani Motte", "Talacauvery"]
        if "sheshaparvatha" in low: tokens += ["Shesha Parvatha", "Subramanya", "Kumara Parvatha"]
        if "kudremukha" in low: tokens += ["Kudremukh"]
        if "chandrampalli" in low: tokens += ["Chandrampalli"]
        if "kutiyala" in low: tokens += ["Kutiyala", "Sharadhabbi", "Nandigunda"]
        if "hulukudi" in low: tokens += ["Hulukudi"]
        if "karshigudda" in low: tokens += ["Karshigudda", "Karshi"]
        if "merthigudda" in low: tokens += ["Merthigudda", "Merthi"]
        if "bidirukatte" in low: tokens += ["Bidirukatte"]
        tokens = [t for t in tokens if len(t) >= 4]

        # Match existing trails directly by name OR via nearest place in Karnataka within 2.5km
        found_ids = []
        for tok in tokens:
            cur.execute("""
                SELECT id, named, length_km, gain_m FROM trails
                WHERE country = 'India' AND collection = 'Karnataka'
                  AND name ILIKE %s
                ORDER BY named DESC, score DESC NULLS LAST LIMIT 3
            """, (f"%{tok}%",))
            rows = cur.fetchall()
            if rows:
                found_ids = [r[0] for r in rows]
                break
        if not found_ids:
            for tok in tokens:
                cur.execute("""
                    SELECT t.id
                    FROM places p
                    JOIN trails t ON t.collection = 'Karnataka' AND st_dwithin(t.geom, p.geom, 0.025)
                    WHERE p.collection = 'Karnataka' AND p.name ILIKE %s
                    ORDER BY (t.length_km >= 1.5) DESC, coalesce(t.gain_m,0) DESC, st_distance(t.geom, p.geom)
                    LIMIT 1
                """, (f"%{tok}%",))
                r = cur.fetchone()
                if r:
                    found_ids = [r[0]]
                    break
        if found_ids:
            # Update permit_likely + description on matched trails, upgrade name ONLY if currently generic
            cur.execute("""
                UPDATE trails
                SET permit_likely = true,
                    name = CASE WHEN NOT coalesce(named, false) THEN %s ELSE name END,
                    named = true,
                    description = CASE
                        WHEN position('aranyavihaara.karnataka.gov.in' in coalesce(description,'')) = 0
                        THEN %s
                        ELSE description
                    END
                WHERE id = ANY(%s)
            """, (clean, full_note[:1000], found_ids))
            matched += 1
        else:
            print(f"  [KFD unmatched] {clean}", flush=True)
    print(f"[KFD] Matched {matched}/{len(treks)} official Karnataka Forest Dept treks!", flush=True)
    return matched

def apply_trek_tn(cur):
    p = os.path.join(OFF, "trek_tn.json")
    if not os.path.exists(p): return 0
    treks = json.load(open(p))
    matched = 0
    unmatched = []
    for tr in treks:
        title = (tr.get("title") or "").strip()
        dist_name = (tr.get("district") or "").strip()
        url = tr.get("url") or "https://www.trektamilnadu.com/"
        km_off = tr.get("distance_km")
        diff_off = tr.get("difficulty")
        meta_desc = strip_html(tr.get("meta_desc") or "")[:320]
        if not title: continue
        note = f"Official Tamil Nadu Forest Department trail (booking & permit via {url})."
        if km_off: note += f" Official distance: {km_off} km."
        if diff_off: note += f" Official rating: {diff_off}."
        if meta_desc: note = meta_desc + " " + note

        found_id = None
        # 1. Exact coordinates match if available (within 3km)
        if tr.get("lat") and tr.get("lon"):
            cur.execute("""
                SELECT id FROM trails
                WHERE country = 'India' AND collection = 'Tamil Nadu'
                  AND st_dwithin(geom, st_setsrid(st_makepoint(%s,%s), 4326), 0.03)
                ORDER BY (named) DESC, abs(length_km - coalesce(%s, length_km)), coalesce(gain_m,0) DESC
                LIMIT 1
            """, (tr["lon"], tr["lat"], km_off))
            r = cur.fetchone()
            if r: found_id = r[0]

        # 2. Name tokens vs trails and places in Tamil Nadu
        if not found_id:
            parts = [x.strip() for x in re.split(r"[-–,/()]", title) if len(x.strip()) >= 5]
            cands = [title] + parts
            for tok in cands:
                cur.execute("""
                    SELECT id FROM trails
                    WHERE country = 'India' AND collection = 'Tamil Nadu'
                      AND name ILIKE %s
                    ORDER BY named DESC, score DESC NULLS LAST LIMIT 1
                """, (f"%{tok}%",))
                r = cur.fetchone()
                if r: found_id = r[0]; break
            if not found_id:
                for tok in cands:
                    cur.execute("""
                        SELECT t.id
                        FROM places p
                        JOIN trails t ON t.collection = 'Tamil Nadu' AND st_dwithin(t.geom, p.geom, 0.03)
                        WHERE p.collection = 'Tamil Nadu' AND p.name ILIKE %s
                        ORDER BY (t.length_km >= 1.2) DESC, coalesce(t.gain_m,0) DESC, st_distance(t.geom, p.geom)
                        LIMIT 1
                    """, (f"%{tok}%",))
                    r = cur.fetchone()
                    if r: found_id = r[0]; break

        if found_id:
            cur.execute("""
                UPDATE trails
                SET permit_likely = true,
                    name = CASE WHEN NOT coalesce(named, false) THEN %s ELSE name END,
                    named = true,
                    description = CASE
                        WHEN position('trektamilnadu.com' in coalesce(description,'')) = 0
                        THEN %s
                        ELSE description
                    END
                WHERE id = %s
            """, (title, note[:850], found_id))
            matched += 1
        else:
            unmatched.append({"title": title, "district": dist_name, "url": url})
    json.dump(unmatched, open(os.path.join(OFF, "trek_tn_unmatched.json"), "w"), indent=2)
    print(f"[TrekTN] Matched {matched}/{len(treks)} official Tamil Nadu Forest Dept trails (unmatched={len(unmatched)})", flush=True)
    return matched

def apply_osm_rich_tags(cur):
    pbf = f"{SCRATCH}/in-rich-ways.osm.pbf"
    if not os.path.exists(pbf):
        print("[OSM rich] SKIP missing in-rich-ways.osm.pbf", flush=True)
        return 0
    cur.execute("DROP TABLE IF EXISTS w5_rich;")
    cur.execute("""
        CREATE UNLOGGED TABLE w5_rich (
            wiki text, wikidata text, sac text, vis text, osm_desc text,
            geom geometry(LineString, 4326)
        );
    """)
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", pbf], stdout=subprocess.PIPE, text=True)
    rows = []
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        f = json.loads(line); g = f.get("geometry")
        if not g or g.get("type") != "LineString" or len(g.get("coordinates", [])) < 2: continue
        p = f.get("properties", {})
        wiki = (p.get("wikipedia") or "").strip()
        wd = (p.get("wikidata") or "").strip()
        sac = (p.get("sac_scale") or "").strip()
        vis = (p.get("trail_visibility") or "").strip()
        desc = (p.get("description") or p.get("note") or "").strip()[:280]
        if not (wiki or wd or sac or vis or desc): continue
        wkt = "SRID=4326;LINESTRING(" + ",".join(f"{c[0]:.6f} {c[1]:.6f}" for c in g["coordinates"]) + ")"
        rows.append((wiki, wd, sac, vis, desc, wkt))
    proc.wait()
    if rows:
        cur.executemany("INSERT INTO w5_rich VALUES (%s,%s,%s,%s,%s,st_geomfromewkt(%s))", rows)
    cur.execute("CREATE INDEX ON w5_rich USING gist (geom);")
    # Match onto trails using CTE (never UPDATE ... FROM LATERAL directly referencing target!)
    cur.execute("""
        WITH hits AS (
            SELECT DISTINCT ON (t.id)
                t.id, r.wiki, r.wikidata, r.sac, r.vis, r.osm_desc
            FROM w5_rich r
            JOIN trails t ON t.country = 'India' AND st_dwithin(t.geom, st_lineinterpolatepoint(r.geom, 0.5), 0.0003)
            ORDER BY t.id, (r.wiki <> '') DESC, (r.wikidata <> '') DESC, (r.sac <> '') DESC
        )
        UPDATE trails t
        SET wiki_title = CASE WHEN coalesce(t.wiki_title,'') = '' AND h.wiki ~* '^en:' THEN substring(h.wiki from 4) ELSE t.wiki_title END,
            wiki_url = CASE WHEN coalesce(t.wiki_url,'') = '' AND h.wiki ~* '^en:' THEN 'https://en.wikipedia.org/wiki/' || replace(substring(h.wiki from 4), ' ', '_') ELSE t.wiki_url END,
            surface = CASE WHEN coalesce(t.surface,'') = '' AND h.sac <> '' THEN h.sac ELSE t.surface END,
            description = CASE
                WHEN h.osm_desc <> '' AND (coalesce(t.description,'') = '' OR t.description ~* 'mapped by OpenStreetMap|Mapped trail')
                THEN h.osm_desc
                ELSE t.description
            END
        FROM hits h
        WHERE t.id = h.id;
    """)
    updated = cur.rowcount
    # Save wikidata Q-IDs for deterministic lookup in Step 4!
    cur.execute("""
        SELECT DISTINCT t.id, h.wikidata, h.wiki
        FROM (
            SELECT DISTINCT ON (t.id) t.id, r.wikidata, r.wiki
            FROM w5_rich r
            JOIN trails t ON t.country = 'India' AND st_dwithin(t.geom, st_lineinterpolatepoint(r.geom, 0.5), 0.0003)
            WHERE (r.wikidata <> '' OR r.wiki <> '') AND (t.story IS NULL OR t.story = '')
            ORDER BY t.id, (r.wiki <> '') DESC
        ) h JOIN trails t ON t.id = h.id;
    """)
    wd_hints = [{"id": r[0], "wikidata": r[1], "wiki": r[2]} for r in cur.fetchall()]
    os.makedirs(os.path.join(HERE, "data", "wiki"), exist_ok=True)
    json.dump(wd_hints, open(os.path.join(HERE, "data", "wiki", "osm_wiki_hints.json"), "w"), indent=2)
    cur.execute("DROP TABLE IF EXISTS w5_rich;")
    print(f"[OSM rich] Loaded {len(rows)} rich ways, enriched {updated} trails, saved {len(wd_hints)} wiki/wikidata hints", flush=True)
    return updated

def promote_primary_landmarks(cur):
    """For each verified named peak/waterfall/fort/pass/lake with NO named trail within 1 km,
    promote the SINGLE best touching unnamed trail (within 150 m) to '<Landmark> Trail/Trek'."""
    cur.execute(r"""
        WITH good_places AS (
            SELECT p.id, trim(p.name) AS pname, p.kind, p.ele_m, p.collection, p.region, p.geom
            FROM places p
            WHERE p.country = 'India'
              AND p.name IS NOT NULL AND length(trim(p.name)) BETWEEN 4 AND 65
              AND p.name ~ '^[A-Za-z][A-Za-z0-9 ''\-()]+$'
              AND p.name !~* '\m(unnamed|peak|waterfall|fort|lake|pass|viewpoint|temple|church|mosque|school|college|hospital|road|street|village|bus|station|bridge|dam|hotel|resort|camp)\M\s*$'
              AND p.kind IN ('peak','waterfall','fort','pass','saddle','lake','alpine_lake','cliff','viewpoint','cave','peak / hike','water')
              AND NOT EXISTS (
                  SELECT 1 FROM trails tn
                  WHERE tn.country = 'India' AND tn.named
                    AND st_dwithin(tn.geom, p.geom, 0.009)  -- ~1 km
              )
        ),
        best_match AS (
            SELECT DISTINCT ON (gp.id)
                gp.id AS pid, gp.pname, gp.kind, gp.ele_m, gp.collection, gp.region,
                t.id AS tid, t.length_km, t.gain_m
            FROM good_places gp
            JOIN trails t ON t.country = 'India'
              AND NOT coalesce(t.named, false)
              AND (t.length_km >= 1.2 OR coalesce(t.gain_m, 0) >= 90)
              AND st_dwithin(t.geom, gp.geom, 0.0014)  -- ~150 m
            ORDER BY gp.id, (coalesce(t.gain_m,0) >= 150) DESC, t.length_km DESC, coalesce(t.score,0) DESC
        ),
        dedup_trail AS (
            -- ensure one trail gets at most one promoted landmark name (highest ele/gain wins)
            SELECT DISTINCT ON (tid) *
            FROM best_match
            ORDER BY tid, (ele_m IS NOT NULL) DESC, coalesce(ele_m,0) DESC, length_km DESC
        )
        UPDATE trails t
        SET name = dt.pname || CASE
                WHEN dt.pname ~* '\m(trail|trek|hike|path|route|loop|pass|falls|waterfall|fort|gad|garh|durg)\M' THEN ''
                WHEN dt.length_km >= 10 OR coalesce(dt.gain_m,0) >= 600 THEN ' Trek'
                ELSE ' Trail'
            END,
            named = true,
            description = CASE
                WHEN coalesce(t.description,'') = '' OR t.description ~* 'mapped by OpenStreetMap|Mapped trail'
                THEN 'Mapped OSM trail reaching ' || dt.pname
                     || CASE WHEN dt.ele_m IS NOT NULL AND dt.ele_m > 0 THEN ' (' || dt.ele_m || ' m)' ELSE '' END
                     || ' in ' || coalesce(nullif(dt.region,'') || ', ', '') || dt.collection || '.'
                ELSE t.description
            END
        FROM dedup_trail dt
        WHERE t.id = dt.tid
        RETURNING t.collection;
    """)
    promoted = [r[0] for r in cur.fetchall()]
    print(f"[Landmarks] Promoted {len(promoted)} primary landmark trails across India!", flush=True)
    for st, cnt in Counter(promoted).most_common(20):
        print(f"  {st}: +{cnt}", flush=True)
    return len(promoted)

def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")
    apply_hikex_est(cur); conn.commit()
    apply_aranya_vihaara(cur); conn.commit()
    apply_trek_tn(cur); conn.commit()
    apply_osm_rich_tags(cur); conn.commit()
    promote_primary_landmarks(cur); conn.commit()
    conn.close()

if __name__ == "__main__":
    main()
