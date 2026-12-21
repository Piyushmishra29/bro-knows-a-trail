-- #123: faster trail search, park pages and trail lists. Additive: new indexes, a stored area list,
-- and new bodies for api.suggest and api.card. Run with psql (not in a transaction: the indexes
-- are built CONCURRENTLY so the site keeps serving while they build).

-- name search uses ilike '%word%', which only a trigram index can serve
create index concurrently if not exists trails_name_gtrgm on trails using gin (name gin_trgm_ops);
create index concurrently if not exists places_name_gtrgm on places using gin (name gin_trgm_ops);
-- park pages list a park's trails and places by park name
create index concurrently if not exists trails_park_idx on trails (park_name, country) where park_name is not null;
create index concurrently if not exists places_park_idx on places (park_name, country) where park_name is not null;

-- the area list behind search: collection_stats is a view that scans 1.2M rows per call.
-- A stored copy; refresh it after imports (load.py does):  refresh materialized view concurrently collection_stats_mv;
create materialized view if not exists collection_stats_mv as select * from collection_stats;
create unique index if not exists collection_stats_mv_key on collection_stats_mv (country, collection);
create index if not exists collection_stats_mv_trgm on collection_stats_mv using gin (collection gin_trgm_ops);
grant select on collection_stats_mv to web_anon;

create or replace function api.suggest(q text) returns json language sql stable as $$
 select coalesce(json_agg(r),'[]'::json) from (
  (select 'trail' t, id, name, collection, round(length_km::numeric,1)::text||' km' meta from trails where named and name ilike '%'||q||'%' order by (name ilike q||'%') desc, length_km desc limit 7)
  union all (select 'place', id, name, collection, kind from places where name ilike '%'||q||'%' and name !~* 'unnamed' order by (name ilike q||'%') desc, ele_m desc nulls last limit 7)
  union all (select 'area', 0, collection, country, (places+trails)::text||' spots' from collection_stats_mv where collection ilike '%'||q||'%' limit 4)) r $$;

-- card thumbnails: long routes are stored as thousands of short pieces, and simplifying keeps two points
-- per piece. Join the pieces first, then simplify: Monarch's Way goes from 157 KB to 7 KB.
CREATE OR REPLACE FUNCTION api.card(t trails)
 RETURNS json
 LANGUAGE sql
 STABLE
AS $function$
 select json_build_object('id',t.id,'name',t.name,'named',t.named,'collection',t.collection,'region',t.region,'country',t.country,'km',round(t.length_km::numeric,1),
  'photo',(select thumb from photos ph where ph.kind='t' and ph.ref_id=t.id order by rank limit 1),'gain',t.gain_m,'descent',t.descent_m,'min_ele',t.min_ele,'start',json_build_array(round(st_x(st_startpoint(st_geometryn(t.geom,1)))::numeric,5),round(st_y(st_startpoint(st_geometryn(t.geom,1)))::numeric,5)),'max_ele',t.max_ele,'difficulty',t.difficulty,'hours',t.est_hours,'route_type',t.route_type,'kind',t.kind,'best_months',t.best_months,'park',t.park_name,'permit_likely',t.permit_likely,'nearest_town',t.nearest_town,
  'bbox',json_build_array(st_xmin(t.geom),st_ymin(t.geom),st_xmax(t.geom),st_ymax(t.geom)),
  'line',(select st_asgeojson(st_simplifypreservetopology(coalesce(
      (select st_collect(d.geom) from st_dump(st_linemerge(st_collectionextract(st_snaptogrid(t.geom, z.tol/4),2))) d where st_npoints(d.geom)>=2),
      t.geom), z.tol),5)::json->'coordinates'
    from (select greatest(st_xmax(t.geom)-st_xmin(t.geom), st_ymax(t.geom)-st_ymin(t.geom))/80.0 tol) z)) $function$;

-- one or two letters: trigrams need three, so match the start of the name with a plain index instead
create index concurrently if not exists trails_name_prefix on trails (lower(name) text_pattern_ops) where named;
create index concurrently if not exists places_name_prefix on places (lower(name) text_pattern_ops);

-- plpgsql planned with the real word each call (force_custom_plan): a prefix index can only be used
-- when the planner sees the letters, which a plain SQL function never lets it do
create or replace function api.suggest(q text) returns json language plpgsql stable
set plan_cache_mode = force_custom_plan as $$
declare r json;
begin
 if length(q) < 3 then
  select coalesce(json_agg(x),'[]'::json) into r from (
   (select 'trail' t, id, name, collection, round(length_km::numeric,1)::text||' km' meta from trails
      where named and lower(name) like lower(q)||'%' order by lower(name) limit 7)
   union all (select 'place', id, name, collection, kind from places
      where lower(name) like lower(q)||'%' and name !~* 'unnamed' order by lower(name) limit 7)
   union all (select 'area', 0, collection, country, (places+trails)::text||' spots' from collection_stats_mv where collection ilike q||'%' limit 4)) x;
 else
  select coalesce(json_agg(x),'[]'::json) into r from (
   (select 'trail' t, id, name, collection, round(length_km::numeric,1)::text||' km' meta from trails
      where named and name ilike '%'||q||'%' order by (name ilike q||'%') desc, length_km desc limit 7)
   union all (select 'place', id, name, collection, kind from places
      where name ilike '%'||q||'%' and name !~* 'unnamed' order by (name ilike q||'%') desc, ele_m desc nulls last limit 7)
   union all (select 'area', 0, collection, country, (places+trails)::text||' spots' from collection_stats_mv where collection ilike '%'||q||'%' limit 4)) x;
 end if;
 return r;
end $$;

-- the trail list: same plan problem; the saved-trails/map-area CASE forced a scan of every trail. Planned
-- with real values it reads only the map area (India view 1.4 s -> 0.13 s). Output unchanged.
CREATE OR REPLACE FUNCTION api.explore(x1 double precision DEFAULT '-180'::integer, y1 double precision DEFAULT '-90'::integer, x2 double precision DEFAULT 180, y2 double precision DEFAULT 90, q text DEFAULT ''::text, diff text DEFAULT ''::text, minkm double precision DEFAULT 0, maxkm double precision DEFAULT '1000000000'::numeric, mingain double precision DEFAULT 0, coll text DEFAULT ''::text, named_only boolean DEFAULT false, sort text DEFAULT 'best'::text, lim integer DEFAULT 30, off integer DEFAULT 0, ids text DEFAULT ''::text)
 RETURNS json
 LANGUAGE plpgsql
 STABLE
 SET plan_cache_mode TO force_custom_plan
AS $function$
declare r json;
begin
 r := (
with f as (select t.* from trails t where (case when ids <> '' then t.id = any(string_to_array(ids, ',')::int[]) else t.geom && st_makeenvelope(x1,y1,x2,y2,4326) end)
   and (q = '' or t.name ilike '%'||q||'%' or t.region ilike '%'||q||'%' or t.collection ilike '%'||q||'%')
   and (diff = '' or t.difficulty = any(string_to_array(diff, ',')))
   and t.length_km >= minkm and t.length_km <= maxkm and coalesce(t.gain_m,0) >= mingain
   and (coll = '' or t.collection = coll) and (not named_only or t.named)),
 o as (select * from f order by
   case when sort='best' then -score end,
   case when sort='longest' then -length_km end, case when sort='shortest' then length_km end,
   case when sort='climb' then -coalesce(gain_m,0) end, case when sort='highest' then -coalesce(max_ele,0) end, id
   limit least(lim,100) offset off)
 select json_build_object('total',(select count(*) from f),'km',(select coalesce(round(sum(length_km)),0) from f),'items',coalesce((select json_agg(api.card(o)) from o),'[]'::json))
 );
 return r;
end $function$;
