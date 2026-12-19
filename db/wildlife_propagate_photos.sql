-- Copy each species' stored free photo to the per-region and per-park rows that have none.
-- Run after wildlife_free_photos.py (and after wildlife_licence.sql on any new import).
update public.region_species r set photo_url=s.local_photo, photo_attr=s.photo_attr
  from public.species_catalog s where s.taxon_id=r.taxon_id and r.photo_url is null and s.local_photo is not null and public.wl_free(s.photo_attr);
update public.park_species r set photo_url=s.local_photo, photo_attr=s.photo_attr
  from public.species_catalog s where s.taxon_id=r.taxon_id and r.photo_url is null and s.local_photo is not null and public.wl_free(s.photo_attr);
