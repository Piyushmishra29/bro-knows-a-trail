-- #124: the zoomed-out, unfiltered trail list counted, summed and ranked all 311k trails per request (~1.8 s).
-- Store the worldwide totals and the first 1,000 of each sort order; api.explore serves from them when the map
-- covers every trail and no filter is set. A change counter on trails is stored with them: after any import the
-- list falls back to the live query until refresh_explore_world() runs (load.py and build.sh call it).

create materialized view if not exists explore_world as
 select s.sort, n.named_only, k.id, k.rk
 from (values ('best'),('longest'),('shortest'),('climb'),('highest')) s(sort)
 cross join (values (false),(true)) n(named_only)
 cross join lateral (
   select t.id, row_number() over (order by
     case when s.sort='best' then -t.score end,
     case when s.sort='longest' then -t.length_km end, case when s.sort='shortest' then t.length_km end,
     case when s.sort='climb' then -coalesce(t.gain_m,0) end, case when s.sort='highest' then -coalesce(t.max_ele,0) end, t.id) rk
   from trails t
   where t.length_km >= 0 and t.length_km <= 1e9 and coalesce(t.gain_m,0) >= 0 and (not n.named_only or t.named)
   order by rk limit 1000) k
 with no data;
create unique index if not exists explore_world_key on explore_world (sort, named_only, rk);

create materialized view if not exists explore_world_totals as
 select n.named_only, count(t.*) total, coalesce(round(sum(t.length_km)),0) km,
   (select st_xmin(e) from (select st_extent(geom) e from trails) x) x_min, (select st_ymin(e) from (select st_extent(geom) e from trails) x) y_min,
   (select st_xmax(e) from (select st_extent(geom) e from trails) x) x_max, (select st_ymax(e) from (select st_extent(geom) e from trails) x) y_max,
   (select n_tup_ins + n_tup_upd + n_tup_del from pg_stat_user_tables where relid = 'public.trails'::regclass) stamp
 from (values (false),(true)) n(named_only)
 left join trails t on t.length_km >= 0 and t.length_km <= 1e9 and coalesce(t.gain_m,0) >= 0 and (not n.named_only or t.named)
 group by n.named_only
 with no data;
create unique index if not exists explore_world_totals_key on explore_world_totals (named_only);
grant select on explore_world, explore_world_totals to web_anon;

create or replace function refresh_explore_world() returns void language plpgsql as $$
begin
  refresh materialized view explore_world;
  refresh materialized view explore_world_totals;  -- last, so its stamp is taken after the ranking
end $$;
select refresh_explore_world();

CREATE OR REPLACE FUNCTION api.explore(x1 double precision DEFAULT '-180'::integer, y1 double precision DEFAULT '-90'::integer, x2 double precision DEFAULT 180, y2 double precision DEFAULT 90, q text DEFAULT ''::text, diff text DEFAULT ''::text, minkm double precision DEFAULT 0, maxkm double precision DEFAULT '1000000000'::numeric, mingain double precision DEFAULT 0, coll text DEFAULT ''::text, named_only boolean DEFAULT false, sort text DEFAULT 'best'::text, lim integer DEFAULT 30, off integer DEFAULT 0, ids text DEFAULT ''::text)
 RETURNS json
 LANGUAGE plpgsql
 STABLE
 SET plan_cache_mode TO 'force_custom_plan'
AS $function$
declare r json;
begin
 -- zoomed out with no filters: serve the stored worldwide list (#124) if no import has touched trails since it was built
 if ids = '' and q = '' and diff = '' and minkm <= 0 and maxkm >= 1e9 and mingain <= 0 and coll = '' and off >= 0 and off + least(lim,100) <= 1000 then
  select json_build_object('total', w.total, 'km', w.km, 'items', coalesce((
           select json_agg(api.card(t) order by k.rk) from explore_world k join trails t on t.id = k.id
           where k.sort = explore.sort and k.named_only = explore.named_only and k.rk > off and k.rk <= off + least(lim,100)), '[]'::json))
    into r
    from explore_world_totals w
   where w.named_only = explore.named_only and x1 <= w.x_min and y1 <= w.y_min and x2 >= w.x_max and y2 >= w.y_max
     and explore.sort in ('best','longest','shortest','climb','highest')
     and w.stamp = (select n_tup_ins + n_tup_upd + n_tup_del from pg_stat_user_tables where relid = 'public.trails'::regclass);
  if r is not null then return r; end if;
 end if;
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
