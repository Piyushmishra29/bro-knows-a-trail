#!/usr/bin/env python3
"""Import National Parks / Protected Areas and named POIs (peaks, waterfalls, viewpoints, caves)
for Thailand, Vietnam, and Laos into public.parks and public.places (zero fabrication)."""
import os, json, re, subprocess
import psycopg2

SCR = "/home/piyushmishra/.gemini/antigravity-cli/brain/060abdca-14f5-42f4-a2dc-b18b0fe639ec/scratch"
HERE = os.path.dirname(os.path.abspath(__file__))
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

def clean(p):
    nm = (p.get("name:en") or p.get("name") or "").strip()
    if not nm or not re.match(r"^[\x20-\x7e\u00c0-\u024f]+$", nm): return ""
    return re.sub(r"\s+", " ", nm)[:120]

def load_country(cur, country, park_pbf, poi_pbf):
    # Parks
    cur.execute("DELETE FROM parks WHERE country=%s", (country,))
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", "--geometry-types=polygon", park_pbf], stdout=subprocess.PIPE, text=True)
    p_rows = []; seen = set()
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        try: f = json.loads(line)
        except Exception: continue
        g = f.get("geometry")
        if not g or g.get("type") not in ("Polygon", "MultiPolygon"): continue
        p = f.get("properties", {})
        nm = clean(p)
        if not nm or nm.lower() in seen: continue
        seen.add(nm.lower())
        kind = "National Park" if (p.get("boundary") == "national_park" or "national park" in nm.lower()) else (
            "Wildlife Sanctuary" if "wildlife" in nm.lower() or "sanctuary" in nm.lower() else "Nature Reserve"
        )
        prio = 1 if kind == "National Park" else 2
        p_rows.append((nm, kind, country, country, prio, p.get("operator","")[:120], p.get("website","")[:200], p.get("description","")[:300], json.dumps(g)))
    proc.wait()
    if p_rows:
        cur.executemany("""
            INSERT INTO parks (name, kind, country, collection, prio, operator, website, description, geom, area_km2)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,
                    st_multi(st_makevalid(st_setsrid(st_geomfromgeojson(%s),4326))),
                    0)
        """, p_rows)
        cur.execute("""
            UPDATE parks SET area_km2 = round((st_area(geom::geography)/1e6)::numeric, 1)
            WHERE country=%s AND area_km2 = 0
        """, (country,))
    print(f"[Parks] {country}: inserted {len(p_rows)} protected areas", flush=True)

    # POIs -> places
    cur.execute("DELETE FROM places WHERE country=%s", (country,))
    proc = subprocess.Popen(["osmium", "export", "-f", "geojsonseq", poi_pbf], stdout=subprocess.PIPE, text=True)
    q_rows = []; qseen = set()
    for line in proc.stdout:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        try: f = json.loads(line)
        except Exception: continue
        g = f.get("geometry")
        if not g or g.get("type") != "Point": continue
        p = f.get("properties", {})
        nm = clean(p)
        if not nm: continue
        lon, lat = g["coordinates"][:2]
        key = (nm.lower(), round(lat, 2), round(lon, 2))
        if key in qseen: continue
        qseen.add(key)
        kind = p.get("natural") or p.get("tourism") or p.get("historic") or "place"
        if kind == "cave_entrance": kind = "cave"
        ele_raw = (p.get("ele") or "").replace(",", "").strip()
        ele_m = int(float(ele_raw)) if re.match(r"^-?\d+(?:\.\d+)?$", ele_raw) else None
        q_rows.append((nm, f"{kind.title()} in {country} (OpenStreetMap).", kind, country, country, country, ele_m, f"SRID=4326;POINT({lon:.6f} {lat:.6f})"))
    proc.wait()
    if q_rows:
        cur.executemany("""
            INSERT INTO places (name, description, kind, country, collection, region, ele_m, geom)
            VALUES (%s,%s,%s,%s,%s,%s,%s,st_geomfromewkt(%s))
        """, q_rows)
    print(f"[Places] {country}: inserted {len(q_rows)} named peaks/waterfalls/viewpoints/caves", flush=True)

def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT country FROM trails;")
    active = {r[0] for r in cur.fetchall()}
    for c, pre in [("Thailand", "th"), ("Vietnam", "vn"), ("Laos", "la")]:
        if c not in active: continue
        pp = f"{SCR}/{pre}-parks.osm.pbf"; qp = f"{SCR}/{pre}-poi.osm.pbf"
        if os.path.exists(pp) and os.path.exists(qp):
            load_country(cur, c, pp, qp)
            conn.commit()
    conn.close()

if __name__ == "__main__":
    main()
