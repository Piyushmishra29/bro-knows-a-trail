#!/usr/bin/env python3
"""
Seed park-level verified iNaturalist Research-Grade species checklists for +215
major unseeded reserves (65 -> ~280 parks):
  - Tier 1: ALL unseeded tiger_reserve (29 parks -> 41/41 = 100%)
  - Tier 2: ALL unseeded Mongolia parks (17 parks -> 17/17 = 100%)
  - Tier 3: Top ~125 unseeded national_park across all 9 countries
  - Tier 4: Top ~44 unseeded wildlife_sanctuary & conservation_area

Strictly enforces CC/PD photo licence rule (public.wl_free) and caches every
JSON response in db/data/wildlife/ for resumability.
"""
import os
import re
import json
import time
import urllib.request
import urllib.parse
import urllib.error
import psycopg2
from psycopg2.extras import execute_values

HERE = os.path.dirname(os.path.abspath(__file__))
WDIR = os.path.join(HERE, "data", "wildlife")
os.makedirs(WDIR, exist_ok=True)
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-wildlife)"

FREE_RE = re.compile(r"CC[ -]?BY|CC0|some rights reserved|no rights reserved|public domain|no known copyright", re.I)
ICONIC_MAP = {
    "Mammalia": "Animals", "Aves": "Birds", "Reptilia": "Reptiles",
    "Amphibia": "Amphibians", "Insecta": "Insects", "Arachnida": "Arachnids",
    "Actinopterygii": "Fish", "Mollusca": "Mollusks", "Fungi": "Fungi",
    "Plantae": "Flora",
}

FLAGSHIPS = [
    ("Tiger", ["panthera tigris"]),
    ("Asian Elephant", ["elephas maximus"]),
    ("Snow Leopard", ["panthera uncia"]),
    ("One-horned Rhino", ["rhinoceros unicornis"]),
    ("Asiatic Lion", ["panthera leo persica", "panthera leo"]),
    ("Red Panda", ["ailurus fulgens"]),
    ("Leopard", ["panthera pardus"]),
    ("Clouded Leopard", ["neofelis nebulosa"]),
    ("Gaur", ["bos gaurus"]),
    ("Sloth Bear", ["melursus ursinus"]),
    ("Dhole", ["cuon alpinus"]),
    ("Nilgiri Tahr", ["nilgiritragus hylocrius"]),
    ("Lion-tailed Macaque", ["macaca silenus"]),
    ("Great Hornbill", ["buceros bicornis"]),
    ("Gharial", ["gavialis gangeticus"]),
    ("Przewalski's Horse", ["equus ferus przewalskii", "equus przewalskii"]),
    ("Siberian Ibex", ["capra sibirica"]),
    ("Argali", ["ovis ammon"]),
    ("Wild Bactrian Camel", ["camelus ferus"]),
    ("Pallas's Cat", ["otocolobus manul"]),
    ("Cinereous Vulture", ["aegypius monachus"]),
    ("Red Deer", ["cervus canadensis", "cervus elaphus"]),
]

BACKOFF_429 = (10, 22, 40, 65, 90)


def is_free_attr(attr):
    return bool(FREE_RE.search(attr or ""))


def fetch_sc(cache_key, params):
    p = os.path.join(WDIR, f"{cache_key}.json")
    if os.path.exists(p):
        try:
            return json.load(open(p))
        except Exception:
            pass
    url = "https://api.inaturalist.org/v1/observations/species_counts?" + urllib.parse.urlencode(params)
    for i in range(5):
        time.sleep(0.85 if i == 0 else 2.5 * (i + 1))
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=25) as r:
                d = json.loads(r.read().decode("utf-8", "ignore"))
            compact = {
                "total_results": int(d.get("total_results", 0)),
                "results": [
                    {
                        "count": int(x.get("count", 0)),
                        "taxon_id": int(x["taxon"]["id"]),
                        "sci": x["taxon"].get("name", ""),
                        "common": x["taxon"].get("preferred_common_name") or x["taxon"].get("name", ""),
                        "iconic": x["taxon"].get("iconic_taxon_name") or "",
                        "iucn": ((x["taxon"].get("conservation_status") or {}).get("status") or "").upper() or None,
                        "photo": ((x["taxon"].get("default_photo") or {}).get("medium_url") or "") if is_free_attr((x["taxon"].get("default_photo") or {}).get("attribution")) else "",
                        "attr": ((x["taxon"].get("default_photo") or {}).get("attribution") or "") if is_free_attr((x["taxon"].get("default_photo") or {}).get("attribution")) else "",
                    }
                    for x in d.get("results", []) if x.get("taxon")
                ],
            }
            json.dump(compact, open(p, "w"))
            return compact
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = BACKOFF_429[min(i, len(BACKOFF_429) - 1)]
                print(f"  [429] {cache_key} backing off {wait}s...", flush=True)
                time.sleep(wait)
            elif e.code >= 500:
                time.sleep(3 * (i + 1))
            else:
                return {"total_results": 0, "results": []}
        except Exception:
            time.sleep(3 * (i + 1))
    return {"total_results": 0, "results": []}


def pick_parks(cur):
    cur.execute("""
        WITH unseeded AS (
            SELECT id, name, kind, country, coalesce(story,'') AS story,
                   coalesce(area_km2, 0) AS area_km2, coalesce(trails_count, 0) AS tc,
                   st_x(st_centroid(st_envelope(geom))) AS cx,
                   st_y(st_centroid(st_envelope(geom))) AS cy,
                   st_xmin(st_envelope(geom)) AS x1,
                   st_ymin(st_envelope(geom)) AS y1,
                   st_xmax(st_envelope(geom)) AS x2,
                   st_ymax(st_envelope(geom)) AS y2
            FROM public.parks
            WHERE coalesce(species_count, 0) = 0
        ),
        t1 AS (SELECT *, 1 AS tier FROM unseeded WHERE kind = 'tiger_reserve'),
        t2 AS (SELECT *, 2 AS tier FROM unseeded WHERE country = 'Mongolia' AND id NOT IN (SELECT id FROM t1)),
        t3 AS (
            SELECT *, 3 AS tier FROM unseeded
            WHERE kind = 'national_park'
              AND id NOT IN (SELECT id FROM t1 UNION SELECT id FROM t2)
            ORDER BY (tc > 0) DESC, (story <> '') DESC, area_km2 DESC
            LIMIT 125
        ),
        t4 AS (
            SELECT *, 4 AS tier FROM unseeded
            WHERE kind IN ('wildlife_sanctuary', 'conservation_area')
              AND id NOT IN (SELECT id FROM t1 UNION SELECT id FROM t2 UNION SELECT id FROM t3)
            ORDER BY (tc > 0) DESC, (story <> '') DESC, area_km2 DESC
            LIMIT 44
        )
        SELECT id, name, kind, country, story, cx, cy, x1, y1, x2, y2, tier
        FROM (SELECT * FROM t1 UNION ALL SELECT * FROM t2 UNION ALL SELECT * FROM t3 UNION ALL SELECT * FROM t4) u
        ORDER BY tier, tc DESC, area_km2 DESC;
    """)
    return cur.fetchall()


def clamp_bbox(cx, cy, x1, y1, x2, y2):
    swlng = max(cx - 0.45, min(cx - 0.05, x1))
    nelng = min(cx + 0.45, max(cx + 0.05, x2))
    swlat = max(cy - 0.45, min(cy - 0.05, y1))
    nelat = min(cy + 0.45, max(cy + 0.05, y2))
    return round(swlat, 4), round(swlng, 4), round(nelat, 4), round(nelng, 4)


def main():
    t0 = time.time()
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()
    parks = pick_parks(cur)
    print(f"[Parks Seed] Selected {len(parks)} unseeded reserves to populate...", flush=True)

    seeded = 0
    total_rows = 0
    for idx, (pid, name, kind, country, story, cx, cy, x1, y1, x2, y2, tier) in enumerate(parks, 1):
        swlat, swlng, nelat, nelng = clamp_bbox(cx, cy, x1, y1, x2, y2)
        base = {
            "swlat": swlat, "swlng": swlng, "nelat": nelat, "nelng": nelng,
            "quality_grade": "research",
        }
        d_main = fetch_sc(f"pk2_{pid}_main", {**base, "per_page": 100})
        bat_ids = set()
        bat_res = []
        if d_main["total_results"] >= 5:
            d_bat = fetch_sc(f"pk2_{pid}_bats", {**base, "taxon_id": 40268, "per_page": 25})
            bat_res = d_bat["results"]
            bat_ids = {r["taxon_id"] for r in bat_res}

        merged = {}
        for r in d_main["results"] + bat_res:
            tid = r["taxon_id"]
            grp = "Bats" if tid in bat_ids else ICONIC_MAP.get(r["iconic"], "Animals")
            if tid not in merged or r["count"] > merged[tid][6]:
                merged[tid] = (
                    pid, tid, r["common"], r["sci"], grp, r["iucn"],
                    r["count"], r["photo"], r["attr"], f"https://www.inaturalist.org/taxa/{tid}"
                )

        rows = list(merged.values())
        cur.execute("DELETE FROM public.park_species WHERE park_id = %s;", (pid,))
        if rows:
            execute_values(cur, "INSERT INTO public.park_species VALUES %s ON CONFLICT DO NOTHING;", rows, page_size=200)
        total_rows += len(rows)

        thr_cnt = sum(1 for r in rows if r[5] in ("CR", "EN", "VU", "NT"))
        sci_set = {r[3].lower() for r in rows}
        sl = story.lower()
        flags = []
        for label, scis in FLAGSHIPS:
            if any(s in sci_set for s in scis) or (label.lower() in sl and len(sl) > 60):
                flags.append(label)

        photo_url = photo_attr = None
        for r in sorted(rows, key=lambda z: (z[4] not in ("Animals", "Birds"), -z[6])):
            if r[7] and is_free_attr(r[8]):
                photo_url = r[7]
                photo_attr = r[8]
                break

        cur.execute("""
            UPDATE public.parks
            SET species_count = %s,
                threatened_count = %s,
                flagship = CASE WHEN coalesce(array_length(flagship,1),0) > 0 THEN flagship ELSE %s END,
                photo_url = coalesce(photo_url, %s),
                photo_attr = coalesce(photo_attr, %s)
            WHERE id = %s;
        """, (d_main["total_results"] or len(rows), thr_cnt, flags, photo_url, photo_attr, pid))
        seeded += 1
        if idx % 10 == 0 or idx == len(parks):
            conn.commit()
            print(f"  seeded {idx}/{len(parks)} (tier {tier}): {name[:38]} -> {len(rows)} rows (inat={d_main['total_results']}, bats={len(bat_ids)}) · {time.time()-t0:.0f}s", flush=True)

    # Merge any newly discovered park_species taxa into species_catalog (preserving existing local_photo!)
    cur.execute("""
        WITH ps_agg AS (
            SELECT taxon_id,
                   (array_agg(common_name ORDER BY length(common_name) DESC))[1] AS common_name,
                   (array_agg(sci_name))[1] AS sci_name,
                   (array_agg(taxon_group ORDER BY (taxon_group='Bats') DESC))[1] AS taxon_group,
                   (array_agg(iucn_status ORDER BY (case iucn_status when 'CR' then 0 when 'EN' then 1 when 'VU' then 2 when 'NT' then 3 else 4 end)) FILTER (WHERE iucn_status IS NOT NULL))[1] AS iucn_status,
                   (array_agg(photo_url) FILTER (WHERE photo_url LIKE 'http%' AND public.wl_free(photo_attr)))[1] AS orig_photo_url,
                   (array_agg(photo_attr) FILTER (WHERE photo_attr IS NOT NULL AND public.wl_free(photo_attr)))[1] AS photo_attr,
                   (array_agg(inat_url) FILTER (WHERE inat_url IS NOT NULL))[1] AS inat_url,
                   sum(obs_count)::bigint AS total_obs
            FROM public.park_species
            GROUP BY taxon_id
        )
        INSERT INTO public.species_catalog (taxon_id, common_name, sci_name, taxon_group, iucn_status, orig_photo_url, photo_attr, inat_url, total_obs, regions_count)
        SELECT taxon_id, common_name, sci_name, taxon_group, iucn_status, orig_photo_url, photo_attr, inat_url, total_obs, 0
        FROM ps_agg
        ON CONFLICT (taxon_id) DO NOTHING;
    """)
    new_cat = cur.rowcount
    # Link park_species rows to existing local WebP thumbnails immediately where available
    cur.execute("""
        UPDATE public.park_species ps
        SET photo_url = sc.local_photo, photo_attr = coalesce(nullif(sc.photo_attr,''), ps.photo_attr)
        FROM public.species_catalog sc
        WHERE ps.taxon_id = sc.taxon_id AND sc.local_photo IS NOT NULL AND public.wl_free(sc.photo_attr);
    """)
    conn.commit()
    cur.execute("SELECT count(*) FROM public.parks WHERE coalesce(species_count,0) > 0;")
    pk_tot = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM public.parks WHERE kind='tiger_reserve' AND coalesce(species_count,0) > 0;")
    tr_tot = cur.fetchone()[0]
    print(f"\n=== PARK SEEDING DONE in {time.time()-t0:.0f}s === seeded_now={seeded}, rows_added={total_rows}, new_catalog_taxa={new_cat}, parks_with_species={pk_tot}, tiger_reserves_seeded={tr_tot}/41", flush=True)
    conn.close()


if __name__ == "__main__":
    main()
