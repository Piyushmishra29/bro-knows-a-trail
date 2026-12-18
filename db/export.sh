#!/bin/bash
# Writes the small JSON files the map page uses (collection stats + search index) from the database.
cd "$(dirname "$0")"
q(){ docker compose exec -T db psql -U trails -d trails -At -c "$1"; }
q "select json_agg(r) from (select s.*, round(st_xmin(e)::numeric,3) x1, round(st_ymin(e)::numeric,3) y1, round(st_xmax(e)::numeric,3) x2, round(st_ymax(e)::numeric,3) y2
   from collection_stats s, lateral (select st_extent(geom) e from (select geom from places where collection=s.collection union all select geom from trails where collection=s.collection) g) b) r" > web/stats.json
q "select json_agg(json_build_array(name, round(st_x(geom)::numeric,4), round(st_y(geom)::numeric,4), collection)) from places where name<>'' and name !~* 'unnamed'" > web/search.json
q "select json_agg(json_build_array(name||' ('||round(length_km::numeric,1)||' km)', round(st_x(c)::numeric,4), round(st_y(c)::numeric,4), collection)) from (select name,length_km,collection,st_pointonsurface(geom) c from trails where name<>'' and name !~* 'unnamed|^(forest|offbeat|hiking) ') t" > web/search_trails.json
ls -la web/*.json
