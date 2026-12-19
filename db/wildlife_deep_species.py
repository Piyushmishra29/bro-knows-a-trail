#!/usr/bin/env python3
"""
Deep Regional Species Pull (100% real verified iNaturalist Research-Grade data):
  - Covers 19 biogeographic regions and 12 taxonomic groups (Animals, Bats, Birds,
    Insects, Reptiles, Amphibians, Arachnids, Fish, Mollusks, Crustaceans, Fungi, Flora).
  - Uncaps pagination (up to 20 pages x 500 = 10,000/group/region).
  - Strictly enforces the CC / public-domain photo licence rule (public.wl_free).
  - Never overwrites an existing species_catalog.local_photo or its CC attribution.
"""
import os, sys, re, json, time, urllib.request, urllib.parse
import psycopg2
from psycopg2.extras import execute_values

FREE_RE = re.compile(r"CC[ -]?BY|CC0|some rights reserved|no rights reserved|public domain|no known copyright", re.I)

def is_free_attr(attr):
    return bool(FREE_RE.search(attr or ""))

HERE = os.path.dirname(os.path.abspath(__file__))
WDIR = os.path.join(HERE, "data", "wildlife")
os.makedirs(WDIR, exist_ok=True)
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-wildlife)"

GROUP_SPECS = [
    ("Animals",     "animals",     {"taxon_id": 40151, "without_taxon_id": 40268}, 4),
    ("Bats",        "bats",        {"taxon_id": 40268}, 2),
    ("Reptiles",    "reptiles",    {"taxon_id": 26036}, 4),
    ("Amphibians",  "amphibians",  {"taxon_id": 20978}, 4),
    ("Birds",       "birds",       {"taxon_id": 3}, 4),
    ("Insects",     "insects",     {"taxon_id": 47158}, 20),
    ("Arachnids",   "arachnids",   {"taxon_id": 47119}, 4),
    ("Fish",        "fish",        {"taxon_id": "47178,47273"}, 6),
    ("Mollusks",    "mollusks",    {"taxon_id": 47115}, 6),
    ("Crustaceans", "crustaceans", {"taxon_id": 85493}, 4),
    ("Fungi",       "fungi",       {"taxon_id": 47170}, 4),
    ("Flora",       "flora",       {"taxon_id": 47126}, 16),
]

BACKOFF_429 = (10, 20, 35, 50, 70, 90)

def fetch_page(cache_key, params):
    p = os.path.join(WDIR, f"{cache_key}.json")
    if os.path.exists(p):
        try: return json.load(open(p))
        except Exception: pass
    url = "https://api.inaturalist.org/v1/observations/species_counts?" + urllib.parse.urlencode(params)
    for i in range(6):
        time.sleep(1.0 if i == 0 else 2.5 * (i + 1))
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.loads(r.read().decode("utf-8", "ignore"))
            compact = {
                "total_results": int(d.get("total_results", 0)),
                "results": [
                    {
                        "count": int(x.get("count", 0)),
                        "taxon_id": int(x["taxon"]["id"]),
                        "sci": x["taxon"].get("name", ""),
                        "common": x["taxon"].get("preferred_common_name") or x["taxon"].get("name", ""),
                        "iucn": ((x["taxon"].get("conservation_status") or {}).get("status") or "").upper() or None,
                        "photo": ((x["taxon"].get("default_photo") or {}).get("medium_url") or ""),
                        "attr": ((x["taxon"].get("default_photo") or {}).get("attribution") or ""),
                    }
                    for x in d.get("results", []) if x.get("taxon")
                ],
            }
            json.dump(compact, open(p, "w"))
            return compact
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = BACKOFF_429[min(i, len(BACKOFF_429) - 1)]
                print(f"  429 rate-limit on {cache_key}, backing off {wait}s...", flush=True)
                time.sleep(wait)
            elif e.code >= 500:
                time.sleep(3 * (i + 1))
            else:
                return {"total_results": 0, "results": []}
        except Exception:
            time.sleep(3 * (i + 1))
    return {"total_results": 0, "results": []}

def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS public.species_catalog (
          taxon_id int PRIMARY KEY,
          common_name text NOT NULL,
          sci_name text NOT NULL,
          taxon_group text NOT NULL,
          iucn_status text,
          orig_photo_url text,
          local_photo text,
          photo_attr text,
          inat_url text,
          total_obs bigint DEFAULT 0,
          regions_count int DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS species_catalog_grp_idx ON public.species_catalog (taxon_group, total_obs DESC);
        CREATE INDEX IF NOT EXISTS species_catalog_name_idx ON public.species_catalog USING gin (to_tsvector('simple', common_name || ' ' || sci_name));
        ALTER TABLE public.wildlife_regions
          ADD COLUMN IF NOT EXISTS arachnids_count int DEFAULT 0,
          ADD COLUMN IF NOT EXISTS fish_count int DEFAULT 0,
          ADD COLUMN IF NOT EXISTS mollusks_count int DEFAULT 0,
          ADD COLUMN IF NOT EXISTS crustaceans_count int DEFAULT 0,
          ADD COLUMN IF NOT EXISTS fungi_count int DEFAULT 0,
          ADD COLUMN IF NOT EXISTS flora_count int DEFAULT 0;
        CREATE INDEX IF NOT EXISTS region_species_tid_idx ON public.region_species (taxon_id);
        INSERT INTO public.wildlife_regions (slug, name, country, subtitle, bbox) VALUES
          ('gangetic-plains-terai', 'Gangetic Plains & Terai', 'India', 'Dudhwa, Valmiki, Chambal, Bharatpur wetlands & alluvial grasslands', '[77.5, 24.8, 88.5, 29.0]'::jsonb),
          ('deccan-coromandel', 'Deccan & Coromandel', 'India', 'Deccan scrublands, Nallamala hills, Daroji & Coromandel coast', '[76.2, 8.2, 80.5, 19.5]'::jsonb),
          ('southern-thailand', 'Southern Thailand & Peninsula', 'Thailand', 'Khao Sok, Kaeng Krachan, Sundaic rainforest & Andaman coral reefs', '[98.0, 5.6, 102.2, 14.0]'::jsonb),
          ('mongolia-altai-gobi', 'Mongolia — Altai & Gobi', 'Mongolia', 'Altai Tavan Bogd glaciers, Gobi Gurvansaikhan canyons & desert steppe', '[87.7, 41.5, 106.5, 49.5]'::jsonb),
          ('mongolia-steppe-taiga', 'Mongolia — Khövsgöl, Khentii & Steppe', 'Mongolia', 'Lake Khövsgöl taiga, Hustai, Gorkhi-Terelj, Orkhon Valley & Eastern Steppe', '[97.5, 46.5, 119.9, 52.2]'::jsonb)
        ON CONFLICT (slug) DO NOTHING;
    """)
    conn.commit()

    only = None
    for i, a in enumerate(sys.argv[1:]):
        if a == "--only-slugs" and i + 2 <= len(sys.argv[1:]):
            only = [x.strip() for x in sys.argv[i + 2].split(",") if x.strip()]
    if only:
        cur.execute("SELECT slug, name, bbox FROM wildlife_regions WHERE slug = ANY(%s) ORDER BY slug;", (only,))
    else:
        cur.execute("SELECT slug, name, bbox FROM wildlife_regions ORDER BY slug;")
    regions = cur.fetchall()
    print(f"[Deep Pull] Pulling full checklists across {len(regions)} biogeographic regions x {len(GROUP_SPECS)} groups (per_page=500)...", flush=True)

    for slug, name, bbox in regions:
        swlng, swlat, nelng, nelat = bbox
        merged = {}
        counts = {}
        for grp, tag, extra, max_pages in GROUP_SPECS:
            for pg in range(1, max_pages + 1):
                params = {
                    "swlat": swlat, "swlng": swlng, "nelat": nelat, "nelng": nelng,
                    "quality_grade": "research", "per_page": 500, "page": pg, **extra
                }
                d = fetch_page(f"deep_{slug}_{tag}_p{pg}", params)
                if pg == 1:
                    counts[grp] = d["total_results"]
                for r in d["results"]:
                    tid = r["taxon_id"]
                    is_thr = r["iucn"] in ("CR", "EN", "VU", "NT")
                    ph = r["photo"] if is_free_attr(r["attr"]) else ""
                    at = r["attr"] if is_free_attr(r["attr"]) else ""
                    if tid not in merged or r["count"] > merged[tid]["obs_count"]:
                        merged[tid] = {
                            "region_slug": slug, "taxon_id": tid,
                            "common_name": r["common"], "sci_name": r["sci"],
                            "taxon_group": grp, "iucn_status": r["iucn"],
                            "obs_count": r["count"], "is_threatened": is_thr,
                            "photo_url": ph, "photo_attr": at,
                            "inat_url": f"https://www.inaturalist.org/taxa/{tid}",
                        }
                if not d["results"] or d["total_results"] <= pg * 500:
                    break

        rows = [(m["region_slug"], m["taxon_id"], m["common_name"], m["sci_name"], m["taxon_group"],
                 m["iucn_status"], m["obs_count"], m["is_threatened"], m["photo_url"], m["photo_attr"], m["inat_url"])
                for m in merged.values()]
        if rows:
            execute_values(cur, """
                INSERT INTO region_species (region_slug, taxon_id, common_name, sci_name, taxon_group, iucn_status, obs_count, is_threatened, photo_url, photo_attr, inat_url)
                VALUES %s
                ON CONFLICT (region_slug, taxon_id) DO UPDATE SET
                  common_name=EXCLUDED.common_name,
                  iucn_status=coalesce(EXCLUDED.iucn_status, region_species.iucn_status),
                  obs_count=GREATEST(EXCLUDED.obs_count, region_species.obs_count),
                  is_threatened=EXCLUDED.is_threatened OR region_species.is_threatened,
                  photo_url=CASE WHEN coalesce(region_species.photo_url,'') LIKE 'img/%%' THEN region_species.photo_url ELSE coalesce(nullif(EXCLUDED.photo_url,''), region_species.photo_url) END,
                  photo_attr=CASE WHEN coalesce(region_species.photo_url,'') LIKE 'img/%%' THEN coalesce(nullif(region_species.photo_attr,''), nullif(EXCLUDED.photo_attr,'')) ELSE coalesce(nullif(EXCLUDED.photo_attr,''), region_species.photo_attr) END
            """, rows, page_size=1000)
        tot = sum(counts.values())
        cur.execute("""
            UPDATE wildlife_regions SET
              total_species=%s, animals_count=%s, bats_count=%s, birds_count=%s,
              insects_count=%s, reptiles_count=%s, amphibians_count=%s,
              arachnids_count=%s, fish_count=%s, mollusks_count=%s,
              crustaceans_count=%s, fungi_count=%s, flora_count=%s
            WHERE slug=%s
        """, (tot, counts["Animals"], counts["Bats"], counts["Birds"], counts["Insects"], counts["Reptiles"], counts["Amphibians"],
              counts["Arachnids"], counts["Fish"], counts["Mollusks"], counts["Crustaceans"], counts["Fungi"], counts["Flora"], slug))
        conn.commit()
        print(f"  [{slug}] saved {len(rows)} species (Ani={counts['Animals']} Bat={counts['Bats']} Brd={counts['Birds']} Ins={counts['Insects']} Rep={counts['Reptiles']} Amp={counts['Amphibians']} Ara={counts['Arachnids']} Fsh={counts['Fish']} Mol={counts['Mollusks']} Cru={counts['Crustaceans']} Fun={counts['Fungi']} Flo={counts['Flora']})", flush=True)

    # Rebuild species_catalog from region_species UNION park_species (preserving existing local_photo & CC attrs!)
    print("\n[Catalog] Rebuilding public.species_catalog...", flush=True)
    cur.execute("""
        WITH all_sp AS (
            SELECT taxon_id, common_name, sci_name, taxon_group, iucn_status,
                   CASE WHEN photo_url LIKE 'http%' AND public.wl_free(photo_attr) THEN photo_url ELSE NULL END AS orig_url,
                   CASE WHEN public.wl_free(photo_attr) THEN photo_attr ELSE NULL END AS photo_attr,
                   inat_url, obs_count, region_slug AS reg
            FROM region_species
            UNION ALL
            SELECT taxon_id, common_name, sci_name, taxon_group, iucn_status,
                   CASE WHEN photo_url LIKE 'http%' AND public.wl_free(photo_attr) THEN photo_url ELSE NULL END AS orig_url,
                   CASE WHEN public.wl_free(photo_attr) THEN photo_attr ELSE NULL END AS photo_attr,
                   inat_url, obs_count, NULL AS reg
            FROM park_species
        ),
        agg AS (
            SELECT taxon_id,
                   (array_agg(common_name ORDER BY length(common_name) DESC))[1] AS common_name,
                   (array_agg(sci_name))[1] AS sci_name,
                   (array_agg(taxon_group ORDER BY (taxon_group='Bats') DESC))[1] AS taxon_group,
                   (array_agg(iucn_status ORDER BY (case iucn_status when 'CR' then 0 when 'EN' then 1 when 'VU' then 2 when 'NT' then 3 else 4 end)) FILTER (WHERE iucn_status IS NOT NULL))[1] AS iucn_status,
                   (array_agg(orig_url) FILTER (WHERE orig_url IS NOT NULL))[1] AS orig_photo_url,
                   (array_agg(photo_attr) FILTER (WHERE photo_attr IS NOT NULL AND photo_attr <> ''))[1] AS photo_attr,
                   (array_agg(inat_url) FILTER (WHERE inat_url IS NOT NULL))[1] AS inat_url,
                   sum(obs_count)::bigint AS total_obs,
                   count(DISTINCT reg)::int AS regions_count
            FROM all_sp
            GROUP BY taxon_id
        )
        INSERT INTO species_catalog (taxon_id, common_name, sci_name, taxon_group, iucn_status, orig_photo_url, photo_attr, inat_url, total_obs, regions_count)
        SELECT taxon_id, common_name, sci_name, taxon_group, iucn_status, orig_photo_url, photo_attr, inat_url, total_obs, regions_count
        FROM agg
        ON CONFLICT (taxon_id) DO UPDATE SET
          common_name=EXCLUDED.common_name,
          taxon_group=EXCLUDED.taxon_group,
          iucn_status=coalesce(EXCLUDED.iucn_status, species_catalog.iucn_status),
          orig_photo_url=CASE WHEN species_catalog.local_photo IS NOT NULL THEN species_catalog.orig_photo_url ELSE coalesce(EXCLUDED.orig_photo_url, species_catalog.orig_photo_url) END,
          photo_attr=CASE WHEN species_catalog.local_photo IS NOT NULL THEN species_catalog.photo_attr ELSE coalesce(EXCLUDED.photo_attr, species_catalog.photo_attr) END,
          total_obs=EXCLUDED.total_obs,
          regions_count=EXCLUDED.regions_count;
    """)
    cur.execute("ANALYZE public.species_catalog; ANALYZE public.region_species;")
    conn.commit()
    cur.execute("SELECT taxon_group, count(*), count(*) FILTER (WHERE local_photo IS NOT NULL), count(*) FILTER (WHERE orig_photo_url IS NOT NULL) FROM species_catalog GROUP BY 1 ORDER BY 2 DESC;")
    print("\n[CATALOG BY GROUP (unique species, local_webp, with CC source photo)]:")
    for r in cur.fetchall(): print(" ", r)
    cur.execute("SELECT count(*), count(*) FILTER (WHERE orig_photo_url IS NOT NULL) FROM species_catalog;")
    tot_u, tot_ph = cur.fetchone()
    cur.execute("SELECT count(*) FROM region_species;")
    rs_tot = cur.fetchone()[0]
    print(f"\n=== DEEP PULL DONE === unique_species={tot_u}, with_photo_url={tot_ph}, region_species_rows={rs_tot}", flush=True)
    conn.close()

if __name__ == "__main__":
    main()
