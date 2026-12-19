#!/usr/bin/env python3
"""
Wildlife Data Enrichment & Regional Species Research Pipeline (100% real, zero fabrication).
  1. Normalize public.parks.kind to snake_case and add climate/wildlife columns.
  2. Create public.park_species, public.wildlife_regions, public.region_species.
  3. Compute NASA POWER 30-year climatology normals for ALL 1,997 parks (from db/data/climate/).
  4. Fetch geo-verified English Wikipedia stories (CC BY-SA) for uncovered major parks.
  5. Research verified iNaturalist Research-Grade species across 16 biogeographic regions for
     ALL 6 wildlife groups: Animals (Mammals excl. bats), Bats (Chiroptera), Birds (Aves),
     Insects (Insecta), Reptiles (Reptilia), and Amphibians (Amphibia).
  6. Pre-seed verified iNaturalist Research-Grade species for top 65 flagship reserves across
     all 8 countries + derive flagship tags & best CC photo per park.
"""
import os, json, re, math, time, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
import psycopg2
from psycopg2.extras import execute_values

HERE = os.path.dirname(os.path.abspath(__file__))
CDIR = os.path.join(HERE, "data", "climate")
WDIR = os.path.join(HERE, "data", "wildlife")
os.makedirs(CDIR, exist_ok=True)
os.makedirs(WDIR, exist_ok=True)
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-wildlife)"
MONTHS = ["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"]
MNAME = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]

# 16 real biogeographic regions spanning all 8 countries: (slug, name, country, subtitle, [swlng, swlat, nelng, nelat])
REGIONS = [
    ("western-ghats-south", "Western Ghats South", "India", "Kerala, Kodagu, Nilgiris & Wayanad shola rainforests", [75.0, 8.2, 77.6, 13.0]),
    ("western-ghats-north", "Sahyadris & Malnad", "India", "Maharashtra, Goa & North Karnataka escarpments", [72.8, 13.0, 76.2, 20.5]),
    ("central-india", "Central India Tiger Belt", "India", "Satpura, Kanha, Tadoba, Pench & Bandhavgarh sal forests", [76.5, 19.5, 83.0, 24.8]),
    ("western-himalayas", "Western Himalayas", "India", "Himachal, Uttarakhand, Kashmir & Ladakh alpine zone", [73.5, 29.0, 81.0, 35.8]),
    ("eastern-himalayas", "Eastern Himalayas", "India", "Darjeeling, Sikkim, Singalila & cloud forests", [87.8, 26.5, 89.2, 28.2]),
    ("northeast-india", "Northeast India", "India", "Kaziranga, Manas, Meghalaya, Arunachal & Indo-Burma hills", [90.0, 22.0, 97.4, 29.3]),
    ("thar-gir-aravalli", "Thar, Aravalli & Gir", "India", "Rajasthan & Gujarat dry scrub, desert & Asiatic lion range", [68.5, 20.5, 77.5, 28.5]),
    ("eastern-ghats-sundarbans", "Eastern Ghats & Sundarbans", "India", "Odisha, Andhra hills & Bengal mangrove delta", [78.5, 14.0, 89.2, 22.8]),
    ("andaman-nicobar", "Andaman & Nicobar Islands", "India", "Isolated island rainforests, mangroves & coastal endemics", [92.1, 6.7, 94.3, 13.8]),
    ("nepal", "Nepal Himalaya & Terai", "Nepal", "Chitwan alluvial grasslands to Sagarmatha high alpine", [80.1, 26.4, 88.2, 30.4]),
    ("sri-lanka", "Sri Lanka", "Sri Lanka", "Yala dry zone, Sinharaja rainforest & central highlands", [79.5, 5.9, 81.9, 9.9]),
    ("bhutan", "Bhutan", "Bhutan", "Royal Manas subtropical valleys to Jigme Dorji peaks", [88.7, 26.7, 92.1, 28.3]),
    ("thailand", "Northern Thailand & WFC", "Thailand", "Doi Inthanon, Khao Yai & Western Forest Complex", [97.4, 14.0, 102.0, 20.5]),
    ("cambodia", "Cambodia", "Cambodia", "Cardamom rainforests & Eastern Plains sanctuaries", [102.4, 10.5, 107.6, 14.7]),
    ("vietnam", "Vietnam Highlands", "Vietnam", "Hoang Lien Son, Phong Nha karst & Cat Tien jungle", [102.2, 11.2, 109.5, 23.4]),
    ("laos", "Laos Annamite Range", "Laos", "Nam Et-Phou Louey & Mekong mountain forests", [100.1, 14.0, 107.6, 22.5]),
]

FLAGSHIPS = [
    ("Tiger", ["panthera tigris"]),
    ("Asian Elephant", ["elephas maximus"]),
    ("Leopard", ["panthera pardus"]),
    ("One-horned Rhino", ["rhinoceros unicornis"]),
    ("Snow Leopard", ["panthera uncia", "uncia uncia"]),
    ("Asiatic Lion", ["panthera leo"]),
    ("Gaur", ["bos gaurus"]),
    ("Sloth Bear", ["melursus ursinus"]),
    ("Red Panda", ["ailurus fulgens"]),
    ("Nilgiri Tahr", ["nilgiritragus hylocrius"]),
    ("Lion-tailed Macaque", ["macaca silenus"]),
    ("Great Hornbill", ["buceros bicornis"]),
    ("Gharial", ["gavialis gangeticus"]),
    ("King Cobra", ["ophiophagus hannah"]),
    ("Clouded Leopard", ["neofelis nebulosa"]),
    ("Dhole", ["cuon alpinus"]),
]

def hav_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1); dl = math.radians(lon2 - lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))

def http_json(url, timeout=25, delay=0.0, retries=3):
    if delay > 0: time.sleep(delay)
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(3.0 * (i + 1))
            elif e.code >= 500:
                time.sleep(1.8 * (i + 1))
            else:
                return None
        except Exception:
            time.sleep(1.5 * (i + 1))
    return None

def inat_species_counts(cache_key, params):
    p = os.path.join(WDIR, f"{cache_key}.json")
    if os.path.exists(p):
        try: return json.load(open(p))
        except Exception: pass
    url = "https://api.inaturalist.org/v1/observations/species_counts?" + urllib.parse.urlencode(params)
    d = http_json(url, timeout=25, delay=0.45, retries=3)
    if d and "results" in d:
        # Store compact version to keep disk light & fast
        compact = {
            "total_results": int(d.get("total_results", 0)),
            "results": [
                {
                    "count": int(r.get("count", 0)),
                    "taxon_id": int(r["taxon"]["id"]),
                    "sci": r["taxon"].get("name", ""),
                    "common": r["taxon"].get("preferred_common_name") or r["taxon"].get("name", ""),
                    "iconic": r["taxon"].get("iconic_taxon_name") or "",
                    "iucn": ((r["taxon"].get("conservation_status") or {}).get("status") or "").upper() or None,
                    "photo": ((r["taxon"].get("default_photo") or {}).get("medium_url") or ""),
                    "attr": ((r["taxon"].get("default_photo") or {}).get("attribution") or ""),
                }
                for r in d.get("results", []) if r.get("taxon")
            ],
        }
        json.dump(compact, open(p, "w"))
        return compact
    return {"total_results": 0, "results": []}

def setup_schema(cur):
    cur.execute("""
        UPDATE parks SET kind = 'national_park' WHERE kind = 'National Park';
        UPDATE parks SET kind = 'wildlife_sanctuary' WHERE kind = 'Wildlife Sanctuary';
        UPDATE parks SET kind = 'conservation_area' WHERE kind = 'Nature Reserve';

        ALTER TABLE parks
          ADD COLUMN IF NOT EXISTS best_months text,
          ADD COLUMN IF NOT EXISTS best_time_note text,
          ADD COLUMN IF NOT EXISTS climate_monthly jsonb,
          ADD COLUMN IF NOT EXISTS species_count int DEFAULT 0,
          ADD COLUMN IF NOT EXISTS threatened_count int DEFAULT 0,
          ADD COLUMN IF NOT EXISTS flagship text[] DEFAULT '{}',
          ADD COLUMN IF NOT EXISTS photo_url text,
          ADD COLUMN IF NOT EXISTS photo_attr text;

        CREATE TABLE IF NOT EXISTS public.park_species (
          park_id int REFERENCES public.parks(id) ON DELETE CASCADE,
          taxon_id int NOT NULL,
          common_name text NOT NULL,
          sci_name text NOT NULL,
          taxon_group text NOT NULL,
          iucn_status text,
          obs_count int NOT NULL,
          photo_url text,
          photo_attr text,
          inat_url text,
          PRIMARY KEY (park_id, taxon_id)
        );
        CREATE INDEX IF NOT EXISTS park_species_park_idx ON public.park_species (park_id, obs_count DESC);
        CREATE INDEX IF NOT EXISTS park_species_name_idx ON public.park_species (lower(common_name));

        CREATE TABLE IF NOT EXISTS public.wildlife_regions (
          slug text PRIMARY KEY,
          name text NOT NULL,
          country text NOT NULL,
          subtitle text,
          bbox jsonb NOT NULL,
          total_species int DEFAULT 0,
          animals_count int DEFAULT 0,
          bats_count int DEFAULT 0,
          birds_count int DEFAULT 0,
          insects_count int DEFAULT 0,
          reptiles_count int DEFAULT 0,
          amphibians_count int DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS public.region_species (
          region_slug text REFERENCES public.wildlife_regions(slug) ON DELETE CASCADE,
          taxon_id int NOT NULL,
          common_name text NOT NULL,
          sci_name text NOT NULL,
          taxon_group text NOT NULL,
          iucn_status text,
          obs_count int NOT NULL,
          is_threatened boolean DEFAULT false,
          photo_url text,
          photo_attr text,
          inat_url text,
          PRIMARY KEY (region_slug, taxon_id)
        );
        CREATE INDEX IF NOT EXISTS region_species_idx ON public.region_species (region_slug, taxon_group, obs_count DESC);
    """)
    print("[Schema] Normalized parks.kind and created wildlife tables", flush=True)

def fetch_climate_cell(cell):
    lat, lon = cell
    p = os.path.join(CDIR, f"p_{lat}_{lon}.json")
    if os.path.exists(p):
        try: return cell, json.load(open(p))
        except Exception: pass
    url = f"https://power.larc.nasa.gov/api/temporal/climatology/point?parameters=T2M_MAX,T2M_MIN,PRECTOTCORR&community=RE&longitude={lon}&latitude={lat}&format=JSON"
    d = http_json(url, timeout=25)
    if d and "properties" in d:
        parm = d["properties"]["parameter"]
        rec = {
            "elev_m": float(d["geometry"]["coordinates"][2]),
            "tmin": [round(float(parm["T2M_MIN"][m]), 1) for m in MONTHS],
            "tmax": [round(float(parm["T2M_MAX"][m]), 1) for m in MONTHS],
            "rain": [round(float(parm["PRECTOTCORR"][m]) * 30.4, 0) for m in MONTHS],
        }
        json.dump(rec, open(p, "w"))
        return cell, rec
    return cell, None

def best_window(clim):
    good = []
    for i, (tmin, tmax, rain) in enumerate(clim):
        sc = 0
        if 6 <= tmax <= 29: sc += 3
        elif 0 <= tmax <= 34: sc += 1
        elif tmax > 36 or tmax < -4: sc -= 2
        if rain <= 60: sc += 3
        elif rain <= 130: sc += 1
        elif rain >= 220: sc -= 3
        if tmin >= -5: sc += 1
        good.append((i, sc))
    ok = sorted({x[0] for x in good if x[1] >= 4})
    if not ok: ok = sorted(x[0] for x in sorted(good, key=lambda z: -z[1])[:3])
    ranges = []; s = e = ok[0]
    for m in ok[1:]:
        if m == e + 1: e = m
        else: ranges.append((s, e)); s = e = m
    ranges.append((s, e))
    bm = ", ".join(MNAME[a] if a == b else f"{MNAME[a]}-{MNAME[b]}" for a, b in ranges)
    btmin = min(clim[m][0] for m in ok); btmax = max(clim[m][1] for m in ok)
    wet_m = max(range(12), key=lambda i: clim[i][2])
    note = f"Best dry-season viewing typically in {bm} ({btmin:.0f}–{btmax:.0f}°C). Wettest around {MNAME[wet_m]} (~{clim[wet_m][2]:.0f} mm/mo). Source: NASA POWER 30-yr climatology."
    return bm, note

def enrich_parks_climate(cur, conn):
    cur.execute("SELECT id, round(st_y(st_centroid(st_envelope(geom)))::numeric,0)::int, round(st_x(st_centroid(st_envelope(geom)))::numeric,0)::int FROM parks WHERE climate_monthly IS NULL")
    rows = cur.fetchall()
    if not rows:
        print("[Climate] All parks already have climate_monthly", flush=True)
        return
    cells = sorted({(r[1], r[2]) for r in rows})
    cache = {}
    with ThreadPoolExecutor(12) as ex:
        for cell, rec in ex.map(fetch_climate_cell, cells):
            if rec: cache[cell] = rec
    ups = []
    for pid, clat, clon in rows:
        rec = cache.get((clat, clon))
        if not rec: continue
        clim = [[round(rec["tmin"][i], 1), round(rec["tmax"][i], 1), int(round(rec["rain"][i]))] for i in range(12)]
        bm, note = best_window(clim)
        ups.append((bm, note, json.dumps(clim), pid))
    cur.executemany("UPDATE parks SET best_months=%s, best_time_note=%s, climate_monthly=%s::jsonb WHERE id=%s", ups)
    conn.commit()
    print(f"[Climate] Enriched {len(ups)}/{len(rows)} parks with NASA POWER climate normals", flush=True)

def enrich_parks_wiki(cur, conn):
    cache_p = os.path.join(WDIR, "park_wiki_cache.json")
    cache = json.load(open(cache_p)) if os.path.exists(cache_p) else {}
    cur.execute("""
        SELECT id, name, country, st_y(st_centroid(st_envelope(geom))), st_x(st_centroid(st_envelope(geom)))
        FROM parks
        WHERE (story IS NULL OR story = '')
          AND kind IN ('tiger_reserve','national_park','wildlife_sanctuary','conservation_area')
        ORDER BY (kind='tiger_reserve') DESC, (kind='national_park') DESC, area_km2 DESC
        LIMIT 220
    """)
    todo = cur.fetchall()
    need = sorted({r[1] for r in todo if r[1].lower() not in cache})
    for i in range(0, len(need), 20):
        chunk = need[i:i+20]
        url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
            "action": "query", "titles": "|".join(chunk), "redirects": 1,
            "prop": "extracts|coordinates|info", "exintro": 1, "explaintext": 1,
            "exsentences": 4, "inprop": "url", "format": "json"
        })
        d = http_json(url, timeout=20, delay=0.15)
        if not d: continue
        norm = {n["to"]: n["from"] for n in d.get("query", {}).get("normalized", [])}
        redir = {r["to"]: r["from"] for r in d.get("query", {}).get("redirects", [])}
        found = {}
        for pg in d.get("query", {}).get("pages", {}).values():
            if "missing" in pg: continue
            t = pg.get("title", "")
            ext = re.sub(r"\s+", " ", (pg.get("extract") or "")).strip()
            if len(ext) < 60: continue
            if len(ext) > 540:
                cut = ext[:540].rfind(". ")
                ext = ext[:cut+1] if cut > 160 else ext[:540].rsplit(" ",1)[0] + "..."
            co = pg.get("coordinates") or []
            rec = {"title": t, "url": pg.get("fullurl",""), "extract": ext,
                   "lat": co[0]["lat"] if co else None, "lon": co[0]["lon"] if co else None}
            found[t.lower()] = rec
            if t in redir: found[redir[t].lower()] = rec
            if t in norm: found[norm[t].lower()] = rec
        for name in chunk:
            cache[name.lower()] = found.get(name.lower())
    json.dump(cache, open(cache_p, "w"))
    ups = []
    for pid, name, country, lat, lon in todo:
        rec = cache.get(name.lower())
        if not rec: continue
        if rec.get("lat") is not None and rec.get("lon") is not None:
            if hav_km(lat, lon, rec["lat"], rec["lon"]) > 40.0: continue
        else:
            if country.lower() not in rec["extract"].lower(): continue
        ups.append((rec["title"], rec["url"], rec["extract"], pid))
    if ups:
        cur.executemany("UPDATE parks SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s AND (story IS NULL OR story='')", ups)
        conn.commit()
    print(f"[Wiki] Added {len(ups)} geo-verified Wikipedia stories to major parks", flush=True)

def research_regions(cur, conn):
    print(f"\n[Regions] Researching verified iNaturalist species across {len(REGIONS)} biogeographic regions...", flush=True)
    GROUP_SPECS = [
        # (group_label, cache_tag, extra_params)
        ("Animals", "animals", {"taxon_id": 40151, "without_taxon_id": 40268, "per_page": 25}),
        ("Animals", "animals_thr", {"taxon_id": 40151, "without_taxon_id": 40268, "threatened": "true", "per_page": 15}),
        ("Bats", "bats", {"taxon_id": 40268, "per_page": 25}),
        ("Birds", "birds", {"taxon_id": 3, "per_page": 25}),
        ("Birds", "birds_thr", {"taxon_id": 3, "threatened": "true", "per_page": 12}),
        ("Insects", "insects", {"taxon_id": 47158, "per_page": 25}),
        ("Reptiles", "reptiles", {"taxon_id": 26036, "per_page": 20}),
        ("Amphibians", "amphibians", {"taxon_id": 20978, "per_page": 20}),
    ]
    for slug, name, country, subtitle, bbox in REGIONS:
        swlng, swlat, nelng, nelat = bbox
        counts = {"Animals": 0, "Bats": 0, "Birds": 0, "Insects": 0, "Reptiles": 0, "Amphibians": 0}
        merged = {}
        for grp, tag, extra in GROUP_SPECS:
            params = {
                "swlat": swlat, "swlng": swlng, "nelat": nelat, "nelng": nelng,
                "quality_grade": "research", **extra
            }
            d = inat_species_counts(f"reg_{slug}_{tag}", params)
            if not tag.endswith("_thr"):
                counts[grp] = d["total_results"]
            for r in d["results"]:
                tid = r["taxon_id"]
                is_thr = tag.endswith("_thr") or r["iucn"] in ("CR", "EN", "VU", "NT")
                if tid not in merged or r["count"] > merged[tid]["obs_count"]:
                    merged[tid] = {
                        "region_slug": slug, "taxon_id": tid,
                        "common_name": r["common"], "sci_name": r["sci"],
                        "taxon_group": grp, "iucn_status": r["iucn"],
                        "obs_count": r["count"], "is_threatened": is_thr,
                        "photo_url": r["photo"], "photo_attr": r["attr"],
                        "inat_url": f"https://www.inaturalist.org/taxa/{tid}",
                    }
                elif is_thr:
                    merged[tid]["is_threatened"] = True
        tot = sum(counts.values())
        cur.execute("""
            INSERT INTO wildlife_regions (slug, name, country, subtitle, bbox, total_species, animals_count, bats_count, birds_count, insects_count, reptiles_count, amphibians_count)
            VALUES (%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (slug) DO UPDATE SET
              name=EXCLUDED.name, country=EXCLUDED.country, subtitle=EXCLUDED.subtitle, bbox=EXCLUDED.bbox,
              total_species=EXCLUDED.total_species, animals_count=EXCLUDED.animals_count,
              bats_count=EXCLUDED.bats_count, birds_count=EXCLUDED.birds_count,
              insects_count=EXCLUDED.insects_count, reptiles_count=EXCLUDED.reptiles_count,
              amphibians_count=EXCLUDED.amphibians_count;
        """, (slug, name, country, subtitle, json.dumps(bbox), tot,
              counts["Animals"], counts["Bats"], counts["Birds"], counts["Insects"], counts["Reptiles"], counts["Amphibians"]))
        cur.execute("DELETE FROM region_species WHERE region_slug=%s", (slug,))
        rows = [(m["region_slug"], m["taxon_id"], m["common_name"], m["sci_name"], m["taxon_group"],
                 m["iucn_status"], m["obs_count"], m["is_threatened"], m["photo_url"], m["photo_attr"], m["inat_url"])
                for m in merged.values()]
        if rows:
            execute_values(cur, "INSERT INTO region_species VALUES %s ON CONFLICT DO NOTHING", rows)
        conn.commit()
        print(f"  [{slug}] total={tot} | Animals={counts['Animals']} Bats={counts['Bats']} Birds={counts['Birds']} Insects={counts['Insects']} Reptiles={counts['Reptiles']} Amph={counts['Amphibians']} | saved={len(rows)}", flush=True)

def seed_top_parks(cur, conn):
    print("\n[Parks Species] Pre-seeding top 65 iconic reserves across all 8 countries...", flush=True)
    # Grab curated priority list + top national parks/tiger reserves by trails & area across all 8 countries
    cur.execute(r"""
        WITH ranked AS (
            SELECT id, name, kind, country, area_km2, trails_count, story,
                   st_xmin(st_envelope(geom)) x1, st_ymin(st_envelope(geom)) y1,
                   st_xmax(st_envelope(geom)) x2, st_ymax(st_envelope(geom)) y2,
                   st_x(st_centroid(st_envelope(geom))) cx, st_y(st_centroid(st_envelope(geom))) cy,
                   CASE
                     WHEN name ~* 'Corbett|Bandipur|Nagarhole|Ranthambore|Kanha|Bandhavgarh|Tadoba|Pench|Kaziranga|Gir\M|Periyar|Silent Valley|Eravikulam|Mudumalai|Anamalai|Sundarbans|Hemis|Great Himalayan|Namdapha|Manas|Keoladeo|Satpura|Panna|Dudhwa|Simlipal|Bhadra|Kali Tiger|Dandeli|BRT|Bannerghatta|Kudremukh|Waynad|Wayanad|Chitwan|Bardia|Sagarmatha|Annapurna|Langtang|Yala|Wilpattu|Udawalawe|Minneriya|Sinharaja|Horton Plains|Jigme Dorji|Royal Manas|Khao Yai|Doi Inthanon|Kaeng Krachan|Huai Kha Khaeng|Cat Tien|Cuc Phuong|Phong Nha|Cardamom|Kulen|Nam Et' THEN 0
                     WHEN kind = 'tiger_reserve' THEN 1
                     WHEN kind = 'national_park' THEN 2
                     ELSE 3
                   END AS p_ord,
                   row_number() OVER (PARTITION BY country ORDER BY (kind='tiger_reserve') DESC, (kind='national_park') DESC, area_km2 DESC) AS crnk
            FROM parks
            WHERE kind IN ('tiger_reserve','national_park','wildlife_sanctuary','conservation_area')
              AND area_km2 >= 15
        )
        SELECT id, name, kind, country, x1, y1, x2, y2, cx, cy, coalesce(story,'')
        FROM ranked
        WHERE p_ord = 0 OR (country = 'India' AND kind = 'tiger_reserve') OR crnk <= 3
        ORDER BY p_ord, (kind='tiger_reserve') DESC, trails_count DESC, area_km2 DESC
        LIMIT 65;
    """)
    parks = cur.fetchall()
    print(f"  Selected {len(parks)} flagship reserves", flush=True)

    seeded = 0
    for pid, name, kind, country, x1, y1, x2, y2, cx, cy, story in parks:
        # Clamp bbox around centroid to max +-0.40 deg so species match the park closely
        swlat = max(y1, cy - 0.40); nelat = min(y2, cy + 0.40)
        swlng = max(x1, cx - 0.40); nelng = min(x2, cx + 0.40)
        if nelat - swlat < 0.08: swlat, nelat = cy - 0.06, cy + 0.06
        if nelng - swlng < 0.08: swlng, nelng = cx - 0.06, cx + 0.06

        # 1. Main animals + birds + reptiles + amphibians + insects
        d_main = inat_species_counts(f"park_{pid}_main", {
            "swlat": round(swlat,4), "swlng": round(swlng,4), "nelat": round(nelat,4), "nelng": round(nelng,4),
            "quality_grade": "research", "iconic_taxa": "Mammalia,Aves,Reptilia,Amphibia,Insecta", "per_page": 40
        })
        # 2. Dedicated bats check (Chiroptera=40268)
        d_bats = inat_species_counts(f"park_{pid}_bats", {
            "swlat": round(swlat,4), "swlng": round(swlng,4), "nelat": round(nelat,4), "nelng": round(nelng,4),
            "quality_grade": "research", "taxon_id": 40268, "per_page": 10
        })
        bat_ids = {r["taxon_id"] for r in d_bats["results"]}
        ICONIC_MAP = {"Mammalia":"Animals", "Aves":"Birds", "Reptilia":"Reptiles", "Amphibia":"Amphibians", "Insecta":"Insects"}
        merged = {}
        for r in d_main["results"] + d_bats["results"]:
            tid = r["taxon_id"]
            grp = "Bats" if tid in bat_ids else ICONIC_MAP.get(r["iconic"], "Animals")
            merged[tid] = (pid, tid, r["common"], r["sci"], grp, r["iucn"], r["count"], r["photo"], r["attr"], f"https://www.inaturalist.org/taxa/{tid}")

        cur.execute("DELETE FROM park_species WHERE park_id=%s", (pid,))
        rows = list(merged.values())
        if rows:
            execute_values(cur, "INSERT INTO park_species VALUES %s ON CONFLICT DO NOTHING", rows)
        thr_cnt = sum(1 for r in rows if r[5] in ("CR","EN","VU","NT"))
        sci_set = {r[3].lower() for r in rows}
        story_low = story.lower()
        flags = []
        for label, scis in FLAGSHIPS:
            if any(s in sci_set for s in scis) or (label.lower() in story_low and len(story_low) > 60):
                flags.append(label)
        # Best CC photo: prefer mammal/bird photo from verified park observations
        photo_url = None; photo_attr = None
        for r in sorted(rows, key=lambda z: (z[4] not in ("Animals","Birds"), -z[6])):
            if r[7]:
                photo_url = r[7].replace("/medium.", "/large.")
                photo_attr = r[8] or "iNaturalist contributor"
                break
        cur.execute("""
            UPDATE parks
            SET species_count=%s, threatened_count=%s, flagship=%s,
                photo_url=coalesce(%s, photo_url), photo_attr=coalesce(%s, photo_attr)
            WHERE id=%s
        """, (d_main["total_results"] or len(rows), thr_cnt, flags, photo_url, photo_attr, pid))
        conn.commit()
        seeded += 1
        if seeded % 10 == 0 or seeded == len(parks):
            print(f"  seeded {seeded}/{len(parks)}: {name} ({len(rows)} sp, {len(bat_ids)} bats, flags={flags[:4]})", flush=True)

    # Also tag flagship species for remaining parks that have verified Wikipedia stories mentioning them
    cur.execute("SELECT id, story FROM parks WHERE coalesce(array_length(flagship,1),0) = 0 AND story IS NOT NULL AND length(story) > 60")
    f_ups = []
    for pid, st in cur.fetchall():
        sl = st.lower()
        fl = [label for label, _ in FLAGSHIPS if label.lower() in sl]
        if fl:
            f_ups.append((fl, pid))
    if f_ups:
        cur.executemany("UPDATE parks SET flagship=%s WHERE id=%s", f_ups)
        conn.commit()
    print(f"[Parks Flagship] Tagged +{len(f_ups)} additional parks from verified Wikipedia stories!", flush=True)

def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = conn.cursor()
    setup_schema(cur); conn.commit()
    enrich_parks_climate(cur, conn)
    enrich_parks_wiki(cur, conn)
    research_regions(cur, conn)
    seed_top_parks(cur, conn)
    cur.execute("SELECT count(*) FROM park_species")
    ps_n = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM region_species")
    rs_n = cur.fetchone()[0]
    cur.execute("SELECT count(*) FILTER (WHERE climate_monthly IS NULL), count(*) FILTER (WHERE array_length(flagship,1)>0) FROM parks")
    cn, fn = cur.fetchone()
    print(f"\n=== WILDLIFE ENRICHMENT DONE === park_species={ps_n} region_species={rs_n} parks_clim_null={cn} parks_with_flagship={fn}", flush=True)
    conn.close()

if __name__ == "__main__":
    main()
