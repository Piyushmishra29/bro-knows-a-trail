-- #127: api.wildlife_globe_index built an 11.6 MB list of every park per cache miss (3.3 s; visitors saw up to 18 s).
-- Store it with a change counter on parks: if parks changed since the last refresh it falls back to the live
-- query, so it is never stale. refresh_site_lists() rebuilds it. Also drops trails_geom_tmp, a copy of trails_geom_idx.

create materialized view if not exists wildlife_globe_mv as
 select (
  select coalesce(json_agg(json_build_object(
    'id', p.id,
    'n', p.name,
    'k', p.kind,
    'c', p.country,
    'a', round(coalesce(p.area_km2, 0)::numeric),
    'bm', p.best_months,
    'sp', coalesce(p.species_count, 0),
    'f', coalesce(p.flagship, '{}'::text[]),
    'x', round(st_x(st_centroid(st_envelope(p.geom)))::numeric, 3),
    'y', round(st_y(st_centroid(st_envelope(p.geom)))::numeric, 3)
  )), '[]'::json)
  from parks p
 ) j, (select n_tup_ins + n_tup_upd + n_tup_del from pg_stat_user_tables where relid = 'public.parks'::regclass) stamp
 with no data;
grant select on wildlife_globe_mv to web_anon;

create or replace function api.wildlife_globe_index() returns json language plpgsql stable as $$
declare r json;
begin
  select g.j into r from wildlife_globe_mv g
   where g.stamp = (select n_tup_ins + n_tup_upd + n_tup_del from pg_stat_user_tables where relid = 'public.parks'::regclass);
  if r is not null then return r; end if;
  return (
  select coalesce(json_agg(json_build_object(
    'id', p.id,
    'n', p.name,
    'k', p.kind,
    'c', p.country,
    'a', round(coalesce(p.area_km2, 0)::numeric),
    'bm', p.best_months,
    'sp', coalesce(p.species_count, 0),
    'f', coalesce(p.flagship, '{}'::text[]),
    'x', round(st_x(st_centroid(st_envelope(p.geom)))::numeric, 3),
    'y', round(st_y(st_centroid(st_envelope(p.geom)))::numeric, 3)
  )), '[]'::json)
  from parks p
  );
end $$;

create or replace function refresh_site_lists() returns void language plpgsql as $$
begin
  refresh materialized view collection_stats_mv;
  refresh materialized view areas_mv;
  refresh materialized view wildlife_globe_mv;
  perform refresh_explore_world();
end $$;
refresh materialized view wildlife_globe_mv;

drop index concurrently if exists trails_geom_tmp;
