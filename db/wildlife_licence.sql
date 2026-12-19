-- Wildlife photos: keep only freely licensed ones (Creative Commons or public domain,
-- as stated in the iNaturalist attribution). Everything else loses its photo and the
-- page links to iNaturalist instead. Safe to re-run after any species import.
create or replace function public.wl_free(attr text) returns boolean language sql immutable as $$
  select coalesce(attr,'') ~* 'CC[ -]?BY|CC0|some rights reserved|no rights reserved|public domain|no known copyright'
$$;
update public.species_catalog set local_photo=null, orig_photo_url=null
  where (local_photo is not null or orig_photo_url is not null) and not public.wl_free(photo_attr);
update public.region_species set photo_url=null where photo_url is not null and not public.wl_free(photo_attr);
update public.park_species   set photo_url=null where photo_url is not null and not public.wl_free(photo_attr);
update public.parks set photo_url=null, photo_attr=null where photo_url is not null and not public.wl_free(photo_attr);
