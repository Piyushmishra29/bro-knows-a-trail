-- #126: api.areas (trails region menu) computed percentile bounds over every place and trail per call: ~20 s.
-- Keep the answer in a one-row stored view; api.areas reads it. refresh_site_lists() rebuilds every stored
-- list the site serves (search areas, world trail list, region menu); load.py and build.sh call it after imports.

create materialized view if not exists areas_mv as
 select json_agg(r) j from (select s.country, s.collection, s.places, s.trails, s.trail_km, b.x1, b.y1, b.x2, b.y2
  from collection_stats s, lateral (select percentile_cont(0.02) within group (order by st_x(g)) x1, percentile_cont(0.02) within group (order by st_y(g)) y1,
     percentile_cont(0.98) within group (order by st_x(g)) x2, percentile_cont(0.98) within group (order by st_y(g)) y2
   from (select geom g from places where collection=s.collection union all select st_centroid(geom) from trails where collection=s.collection) g) b) r
 with no data;
grant select on areas_mv to web_anon;

create or replace function api.areas() returns json language sql stable as $$ select j from areas_mv $$;

create or replace function refresh_site_lists() returns void language plpgsql as $$
begin
  refresh materialized view collection_stats_mv;
  refresh materialized view areas_mv;
  perform refresh_explore_world();
end $$;
refresh materialized view areas_mv;
