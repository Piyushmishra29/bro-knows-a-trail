#!/usr/bin/env python3
"""
Enrich EVERY trail and place with 100% measured, factual terrain & protected-area info:
  - park_name (text): exact named National Park / Wildlife Sanctuary / Reserve Forest from OSM
  - surface (text): real OSM surface tag where mapped
  - terrain_note (text): factual "What the trail is like" computed strictly from:
      1. Measured DEM elevation profile (start -> summit, climb, avg grade, steepest 250 m pitch)
      2. Real OSM surface / SAC hiking grade / permit tags
      3. Named National Park / Wildlife Sanctuary / Reserve Forest overlap
      4. Real mapped peaks, waterfalls, forts, viewpoints, water sources & shelters along the route
ZERO invented claims or fabricated stories.
"""
import os, json, re, subprocess, io, csv
import psycopg2
from psycopg2.extras import execute_batch

SCRATCH = "/home/piyushmishra/.gemini/antigravity-cli/brain/060abdca-14f5-42f4-a2dc-b18b0fe639ec/scratch"
HERE = os.path.dirname(os.path.abspath(__file__))
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

SAC_LABELS = {
    "hiking": "T1 hiking trail",
    "mountain_hiking": "T2 mountain hiking trail",
    "demanding_mountain_hiking": "T3 demanding mountain trail",
    "alpine_hiking": "T4 alpine trail",
    "demanding_alpine_hiking": "T5 demanding alpine route",
    "difficult_alpine_hiking": "T6 difficult alpine route",
}

def clean_name(props):
    nm = (props.get("name:en") or props.get("name") or "").strip()
    if not nm or len(nm) < 3 or not re.match(r"^[\x20-\x7e\u00c0-\u024f]+$", nm):
        return ""
    return nm

def load_parks(conn):
    cur = conn.cursor()
    cur.execute("SET work_mem = '512MB';")
    cur.execute("DROP TABLE IF EXISTS enr_parks_raw, enr_parks;")
    cur.execute("CREATE UNLOGGED TABLE enr_parks_raw (prio int, name text, gj text);")
    n = 0
    for pbf in [f"{SCRATCH}/in-parks.osm.pbf", f"{SCRATCH}/sl-parks.osm.pbf", f"{SCRATCH}/kh-parks.osm.pbf"]:
        if not os.path.exists(pbf):
            continue
        proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", pbf], stdout=subprocess.PIPE, text=True)
        buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
        for line in proc.stdout:
            line = line.strip().lstrip("\x1e")
            if not line: continue
            f = json.loads(line); g = f.get("geometry")
            if not g or g.get("type") not in ("Polygon", "MultiPolygon"): continue
            p = f.get("properties", {})
            nm = clean_name(p)
            if not nm: continue
            # Priority: 1 = national park / wildlife sanctuary / tiger reserve, 2 = protected_area / nature_reserve, 3 = named forest
            b = (p.get("boundary") or "").lower()
            l = (p.get("leisure") or "").lower()
            if b == "national_park" or re.search(r"(national park|wildlife sanctuary|tiger reserve|biosphere)", nm, re.I):
                prio = 1
            elif b == "protected_area" or l == "nature_reserve":
                prio = 2
            else:
                prio = 3
            w.writerow([prio, nm, json.dumps(g)]); n += 1
            if n % 2000 == 0:
                buf.seek(0)
                cur.copy_expert("COPY enr_parks_raw FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
                buf = io.StringIO(); w = csv.writer(buf, delimiter="\t", lineterminator="\n")
        proc.wait()
        if buf.tell():
            buf.seek(0)
            cur.copy_expert("COPY enr_parks_raw FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t')", buf)
    cur.execute("""
        CREATE UNLOGGED TABLE enr_parks AS
        SELECT prio, name, st_subdivide(st_makevalid(st_setsrid(st_geomfromgeojson(gj), 4326)), 128) AS geom
        FROM enr_parks_raw;
        CREATE INDEX ON enr_parks USING gist (geom);
        DROP TABLE enr_parks_raw;
    """)
    conn.commit()
    print(f"Loaded {n} named parks/sanctuaries/forests into enr_parks.", flush=True)

def max_pitch_pct(prof):
    """Compute steepest ~250 m section gradient (%) from measured DEM profile [[d_km, ele_m, lon, lat], ...]."""
    if not prof or len(prof) < 3:
        return 0
    best = 0.0
    j = 0
    for i in range(len(prof)):
        while j < len(prof) and (prof[j][0] - prof[i][0]) < 0.25:
            j += 1
        if j < len(prof):
            dd = (prof[j][0] - prof[i][0]) * 1000.0
            if dd >= 150:
                grade = abs(prof[j][1] - prof[i][1]) / dd * 100.0
                if grade > best:
                    best = grade
    return min(int(round(best)), 65)

def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = conn.cursor()
    cur.execute("""
        ALTER TABLE trails
          ADD COLUMN IF NOT EXISTS park_name text,
          ADD COLUMN IF NOT EXISTS surface text,
          ADD COLUMN IF NOT EXISTS terrain_note text;
        ALTER TABLE places
          ADD COLUMN IF NOT EXISTS park_name text;
    """)
    conn.commit()

    load_parks(conn)

    # 1. Tag park_name on trails & places
    print("Tagging park_name on trails & places...", flush=True)
    cur.execute("""
        SET work_mem = '512MB';
        WITH tp AS (
            SELECT t.id, p.name
            FROM trails t
            JOIN LATERAL (
                SELECT name FROM enr_parks p
                WHERE st_intersects(p.geom, st_pointonsurface(t.geom))
                ORDER BY p.prio, length(p.name) DESC LIMIT 1
            ) p ON true
        )
        UPDATE trails t SET park_name = tp.name FROM tp WHERE t.id = tp.id;
    """)
    t_parks = cur.rowcount
    cur.execute("""
        WITH pp AS (
            SELECT pl.id, p.name
            FROM places pl
            JOIN LATERAL (
                SELECT name FROM enr_parks p
                WHERE st_intersects(p.geom, pl.geom)
                ORDER BY p.prio, length(p.name) DESC LIMIT 1
            ) p ON true
        )
        UPDATE places pl SET park_name = pp.name FROM pp WHERE pl.id = pp.id;
    """)
    p_parks = cur.rowcount
    conn.commit()
    print(f"Tagged park_name: {t_parks} trails, {p_parks} places.", flush=True)

    # 2. Pull real OSM surface, sac_scale & foot=permit tags from osm_ways where present
    print("Matching OSM surface/SAC tags from osm_ways...", flush=True)
    cur.execute("""
        DROP TABLE IF EXISTS enr_ways_tagged, enr_osm_tags;
        CREATE UNLOGGED TABLE enr_ways_tagged AS
        SELECT surface, sac, foot, geom FROM osm_ways
        WHERE surface <> '' OR sac <> '' OR foot = 'permit';
        CREATE INDEX ON enr_ways_tagged USING gist (geom);

        CREATE UNLOGGED TABLE enr_osm_tags AS
        SELECT t.id,
               (SELECT w.surface FROM enr_ways_tagged w
                WHERE w.surface <> '' AND st_dwithin(w.geom, st_pointonsurface(t.geom), 0.0004)
                ORDER BY w.geom <-> st_pointonsurface(t.geom) LIMIT 1) AS surface,
               (SELECT w.sac FROM enr_ways_tagged w
                WHERE w.sac <> '' AND st_dwithin(w.geom, st_pointonsurface(t.geom), 0.0004)
                ORDER BY w.geom <-> st_pointonsurface(t.geom) LIMIT 1) AS sac,
               EXISTS (SELECT 1 FROM enr_ways_tagged w
                WHERE w.foot = 'permit' AND st_dwithin(w.geom, st_pointonsurface(t.geom), 0.0004)) AS permit_tag
        FROM trails t;
        UPDATE trails t SET surface = e.surface FROM enr_osm_tags e WHERE t.id = e.id AND e.surface IS NOT NULL;
        DROP TABLE enr_ways_tagged;
    """)
    conn.commit()

    # 3. Precompute nearby landmarks (within 400 m) and feature counts (within 200 m) per trail in SQL
    print("Aggregating real nearby landmarks & trail features...", flush=True)
    cur.execute("""
        DROP TABLE IF EXISTS enr_landmarks, enr_feats;
        CREATE UNLOGGED TABLE enr_landmarks AS
        SELECT t.id,
               array_agg(p.name ORDER BY st_distance(p.geom, t.geom)) AS names
        FROM trails t
        JOIN LATERAL (
            SELECT DISTINCT ON (lower(name)) name, geom
            FROM places p
            WHERE p.name <> '' AND p.name !~* 'unnamed' AND st_dwithin(p.geom, t.geom, 0.004)
            ORDER BY lower(name), st_distance(p.geom, t.geom)
            LIMIT 3
        ) p ON true
        GROUP BY t.id;
        CREATE INDEX ON enr_landmarks (id);
    """)
    # Check if features table exists and has rows
    cur.execute("SELECT to_regclass('public.features');")
    has_feats = cur.fetchone()[0] is not None
    if has_feats:
        cur.execute("""
            CREATE UNLOGGED TABLE enr_feats AS
            SELECT t.id,
                   count(*) FILTER (WHERE f.kind IN ('water','ford')) AS water_n,
                   count(*) FILTER (WHERE f.kind IN ('shelter','camp','stay')) AS shelter_n,
                   count(*) FILTER (WHERE f.kind IN ('view','falls')) AS scenic_n
            FROM trails t
            JOIN features f ON st_dwithin(f.geom, t.geom, 0.002)
            GROUP BY t.id;
            CREATE INDEX ON enr_feats (id);
        """)
    else:
        cur.execute("CREATE UNLOGGED TABLE enr_feats (id int PRIMARY KEY, water_n int, shelter_n int, scenic_n int);")
    conn.commit()

    # 4. Build measured factual terrain_note for every trail
    print("Building factual terrain_note for all trails...", flush=True)
    cur.execute("""
        SELECT t.id, t.kind, t.route_type, t.length_km, t.gain_m, t.min_ele, t.max_ele,
               t.profile, t.park_name, e.surface, e.sac, coalesce(e.permit_tag, false),
               l.names, f.water_n, f.shelter_n, f.scenic_n
        FROM trails t
        LEFT JOIN enr_osm_tags e ON e.id = t.id
        LEFT JOIN enr_landmarks l ON l.id = t.id
        LEFT JOIN enr_feats f ON f.id = t.id;
    """)
    up = []
    for (tid, kind, rtype, lkm, gain, lo, hi, prof, park, surf, sac, perm, lnames, wn, sn, scn) in cur.fetchall():
        parts = []
        lkm = float(lkm or 0)
        gain = int(gain or 0)
        avg_grade = round(gain / (lkm * 10.0)) if lkm > 0.1 else 0
        max_g = max_pitch_pct(prof) if prof else 0

        # 1. Measured elevation & steepness feel
        rlabel = "Loop" if rtype == "Loop" else ("Connected trail network" if rtype == "Trail network" else "Point-to-point route")
        if gain < 40:
            feel = f"{rlabel} ({lkm:.1f} km) over mostly level terrain"
        elif avg_grade >= 12 or max_g >= 25:
            feel = f"Steep {rlabel.lower()} ({lkm:.1f} km, +{gain:,} m climb, avg ~{avg_grade}% grade" + (f", steepest pitch ~{max_g}%)" if max_g >= 12 else ")")
        elif avg_grade >= 6 or max_g >= 15:
            feel = f"Steady uphill {rlabel.lower()} ({lkm:.1f} km, +{gain:,} m climb, avg ~{avg_grade}% grade" + (f", steepest pitch ~{max_g}%)" if max_g >= 10 else ")")
        else:
            feel = f"Rolling {rlabel.lower()} ({lkm:.1f} km, +{gain:,} m climb, avg ~{avg_grade}% grade)"

        if lo is not None and hi is not None and hi > 0:
            feel += f", ranging from {lo:,} m to {hi:,} m."
        else:
            feel += "."
        parts.append(feel)

        # Altitude note if high
        if hi and hi >= 4000:
            parts.append(f"High-altitude route topping out at {hi:,} m — allow acclimatisation time.")
        elif hi and hi >= 2800:
            parts.append(f"High-mountain elevation reaching {hi:,} m.")

        # 2. Real OSM surface / SAC grade / route kind
        tag_bits = []
        if surf:
            tag_bits.append(f"{surf.replace('_', ' ')} surface")
        if sac and sac in SAC_LABELS:
            tag_bits.append(f"OSM grade: {SAC_LABELS[sac]}")
        elif kind == "forest track":
            tag_bits.append("unpaved forest/hill track")
        elif kind == "osm hiking route":
            tag_bits.append("marked OpenStreetMap hiking route")
        if tag_bits:
            parts.append("Trail character: " + "; ".join(tag_bits) + ".")

        # 3. Protected area / permit note
        if park:
            perm_hint = " — check forest department permit rules before going." if re.search(r"(national park|wildlife sanctuary|tiger reserve|reserve forest|biosphere|protected)", park, re.I) or perm else "."
            parts.append(f"Passes through {park}{perm_hint}")
        elif perm:
            parts.append("Tagged permit-required on OpenStreetMap.")

        # 4. Mapped landmarks & along-the-way features
        if lnames:
            clean_l = [x for x in lnames if x][:3]
            if clean_l:
                parts.append("Passes near " + ", ".join(clean_l) + ".")
        fbits = []
        if wn: fbits.append(f"{wn} water/stream point{'s' if wn > 1 else ''}")
        if sn: fbits.append(f"{sn} shelter/camp spot{'s' if sn > 1 else ''}")
        if scn: fbits.append(f"{scn} viewpoint/waterfall{'s' if scn > 1 else ''}")
        if fbits:
            parts.append("Mapped along the way: " + ", ".join(fbits) + ".")

        up.append((" ".join(parts), tid))

    execute_batch(cur, "UPDATE trails SET terrain_note=%s WHERE id=%s", up, page_size=2000)
    cur.execute("DROP TABLE IF EXISTS enr_parks, enr_osm_tags, enr_landmarks, enr_feats; ANALYZE trails; ANALYZE places;")
    conn.commit()
    print(f"Updated factual terrain_note for {len(up)} trails!", flush=True)

    cur.execute("""
        SELECT collection, name, park_name, terrain_note
        FROM trails
        WHERE name ~* '(Kudremukh Trek|Tadiandmol|Mullayanagiri|Goecha La Trek|Agasthyakoodam|Trail to Phnom Aural)'
        LIMIT 8;
    """)
    print("\n=== SAMPLE MEASURED TERRAIN NOTES ===")
    for r in cur.fetchall():
        print(" ", r)
    conn.close()

if __name__ == "__main__":
    main()
