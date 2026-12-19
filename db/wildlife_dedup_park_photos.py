#!/usr/bin/env python3
"""
Assign diverse, non-duplicate, strictly CC/PD local WebP thumbnails to every seeded
park in public.parks (coalesce(species_count,0) > 0).

Previously, wildlife_seed_more_parks.py picked each park's single most-observed
Animal/Bird species on iNaturalist, which caused many Western Ghats reserves to
share the same Bonnet Macaque (img/43448.webp) photo (145 distinct / 280 parks).

This script walks seeded parks in featured display order and scores each park's
free-licensed local-WebP species candidates by:
  0. Unused photo across previously assigned parks (strict uniqueness!)
  1. Animals/Birds excluding ubiquitous tourist macaques (Macaca radiata/mulatta/
     fascicularis/nemestrina) so adjacent cards showcase iconic wildlife variety
  2. Flagship / threatened species boost (CR/EN/VU/NT or matches park's flagship[])
  3. Observation count DESC
"""
import os
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

COMMON_MACAQUES = {
    "macaca radiata",
    "macaca mulatta",
    "macaca fascicularis",
    "macaca nemestrina",
}


def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()

    cur.execute("""
        SELECT id, name, kind, coalesce(flagship, '{}'::text[]), coalesce(species_count, 0)
        FROM public.parks
        WHERE coalesce(species_count, 0) > 0
        ORDER BY
          CASE kind
            WHEN 'tiger_reserve' THEN 0
            WHEN 'national_park' THEN 1
            WHEN 'wildlife_sanctuary' THEN 2
            WHEN 'conservation_area' THEN 3
            ELSE 4
          END,
          coalesce(species_count, 0) DESC,
          id ASC;
    """)
    parks = cur.fetchall()

    used = set()
    updated = 0
    for pid, name, kind, flagship, sp_cnt in parks:
        flag_low = [f.lower() for f in (flagship or []) if f]
        cur.execute("""
            SELECT sc.taxon_id, sc.common_name, sc.sci_name, sc.taxon_group,
                   sc.iucn_status, sc.local_photo, sc.photo_attr, coalesce(ps.obs_count, 0)
            FROM public.park_species ps
            JOIN public.species_catalog sc ON sc.taxon_id = ps.taxon_id
            WHERE ps.park_id = %s
              AND sc.local_photo IS NOT NULL
              AND sc.local_photo <> ''
              AND public.wl_free(sc.photo_attr)
        """, (pid,))
        cands = cur.fetchall()
        if not cands:
            continue

        def rank(row):
            tid, cname, sname, tgrp, iucn, lphoto, pattr, obs = row
            s_low = (sname or "").lower()
            c_low = (cname or "").lower()
            is_used = 1 if lphoto in used else 0
            is_macaque = 1 if s_low in COMMON_MACAQUES else 0
            is_vert = 0 if tgrp in ("Animals", "Birds") else (1 if tgrp in ("Reptiles", "Amphibians", "Bats") else 2)
            is_flag = 0 if any(fl in c_low or fl in s_low for fl in flag_low) else 1
            is_thr = 0 if iucn in ("CR", "EN", "VU", "NT") else 1
            return (is_used, is_macaque, is_vert, is_flag, is_thr, -obs, tid)

        best = min(cands, key=rank)
        tid, cname, sname, tgrp, iucn, lphoto, pattr, obs = best
        cur.execute(
            "UPDATE public.parks SET photo_url = %s, photo_attr = %s WHERE id = %s;",
            (lphoto, pattr, pid),
        )
        used.add(lphoto)
        updated += 1

    conn.commit()

    cur.execute("""
        SELECT count(*) AS total_seeded, count(DISTINCT photo_url) AS distinct_photos,
               count(*) FILTER (WHERE photo_url IS NULL) AS null_photos
        FROM public.parks WHERE coalesce(species_count, 0) > 0;
    """)
    print("[Dedup] (total_seeded, distinct_photos, null_photos) =", cur.fetchone(), flush=True)

    cur.execute("""
        SELECT p.id, p.name, p.kind, p.photo_url, sc.common_name, sc.taxon_group, sc.iucn_status
        FROM public.parks p
        LEFT JOIN public.species_catalog sc ON sc.local_photo = p.photo_url
        WHERE coalesce(p.species_count, 0) > 0
        ORDER BY
          CASE p.kind
            WHEN 'tiger_reserve' THEN 0
            WHEN 'national_park' THEN 1
            WHEN 'wildlife_sanctuary' THEN 2
            WHEN 'conservation_area' THEN 3
            ELSE 4
          END,
          coalesce(p.species_count, 0) DESC,
          p.id ASC
        LIMIT 8;
    """)
    print("[Dedup] Top 8 featured parks:")
    for r in cur.fetchall():
        print(" ", r)

    conn.close()


if __name__ == "__main__":
    main()
