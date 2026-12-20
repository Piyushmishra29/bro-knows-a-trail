-- Every photographer credited on the site, built from the photo tables.
-- Trail and place photos come from Wikimedia Commons; species photos from iNaturalist.
create or replace function public.wl_author(a text) returns text language sql immutable as $$
  select btrim(coalesce(
    substring(a from '\([cс]\) (.*?)(?:,|，| สงวน| некоторые)'),
    substring(a from 'uploaded by (.*)$'),
    split_part(a, ',', 1)))
$$;
-- The full list is built once into a materialized view (about 20 s over ~550k photos) and served instantly.
-- Refresh after imports:  refresh materialized view public.photo_credits_mv;  (deploy.sh does this)
drop materialized view if exists public.photo_credits_mv;
create materialized view public.photo_credits_mv as
  with w as (
    select coalesce(nullif(btrim(split_part(author, E'\n', 1)),''),'Unknown author') n, license l, 'Wikimedia Commons' s from public.photos
    union all
    select coalesce(nullif(public.wl_author(photo_attr),''),'iNaturalist contributor'),
           coalesce(substring(photo_attr from '\((CC[^)]*)\)'), 'Public domain'), 'iNaturalist'
    from public.species_catalog where local_photo is not null
    union all
    select coalesce(nullif(btrim(split_part(author, E'\n', 1)),''),'Wikimedia Commons contributor') n,
           coalesce(nullif(btrim(license),''), 'CC') l,
           'Wikimedia Commons' s
    from public.surf_photos
  ), g as (
    select n, s, count(*) c, string_agg(distinct l, ', ' order by l) l from w group by n, s
  )
  select json_build_object(
    'photos', (select sum(c) from g), 'people', (select count(*) from g),
    'list', (select json_agg(json_build_array(n, c, l, case s when 'iNaturalist' then 1 else 0 end) order by lower(n)) from g)) as j;
create or replace function api.photo_credits() returns json language sql stable security definer set search_path=public as $$
  select j from public.photo_credits_mv
$$;
grant execute on function api.photo_credits() to web_anon;
notify pgrst, 'reload schema';
