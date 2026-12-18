-- Technical numbers for the /data/ page: versions, storage per table, indexes and
-- real query plans. EXPLAIN cannot run in a read-only API call, so the result is
-- captured into a one-row table:  select public.refresh_site_tech();  after imports.
create table if not exists public.site_tech (id int primary key default 1 check (id = 1), j jsonb not null);

create or replace function public.refresh_site_tech() returns void language plpgsql as $$
declare q record; p jsonb; plans jsonb := '[]'::jsonb; warm jsonb;
begin
  for q in select * from (values
    (1, 'viewport', 'Trails in the map view',
     'The list beside the map: every trail whose bounding box overlaps the screen, best first.',
     $q$select id, name, length_km, gain_m
from trails
where geom && st_makeenvelope(75.0, 12.6, 75.9, 13.6, 4326)
order by score desc nulls last
limit 30$q$),
    (2, 'nearest', 'Nearest trails to a point',
     'K-nearest-neighbour straight off the spatial index, no distance computed for rows it never visits.',
     $q$select id, name
from trails
order by geom <-> st_setsrid(st_makepoint(77.5946, 12.9716), 4326)
limit 10$q$),
    (3, 'search', 'Search by name',
     'Full-text match on the name, answered from an inverted index.',
     $q$select id, name
from trails
where to_tsvector('simple', name) @@ plainto_tsquery('simple', 'kumara')
limit 20$q$),
    (4, 'tile', 'Cut one vector tile',
     'What the tile server asks for: clip the lines to one square, quantise to a 4096 grid, encode as protobuf.',
     $q$select st_asmvt(q, 'trails', 4096, 'g')
from (
  select id, st_asmvtgeom(st_transform(geom, 3857),
           st_tileenvelope(11, 1452, 948), 4096, 64, true) g
  from trails
  where geom && st_transform(st_tileenvelope(11, 1452, 948), 4326)
) q$q$)) v(o, key, title, what, sql) order by o
  loop
    execute 'explain (analyze, format json) ' || q.sql into warm;
    execute 'explain (analyze, buffers, format json) ' || q.sql into p;
    plans := plans || jsonb_build_object('key', q.key, 'title', q.title, 'what', q.what, 'sql', q.sql, 'plan', p->0);
  end loop;
  insert into public.site_tech (id, j) values (1, jsonb_build_object(
    'at', now(),
    'pg', current_setting('server_version'),
    'postgis', postgis_lib_version(), 'geos', postgis_geos_version(), 'proj', split_part(postgis_proj_version(), ' ', 1),
    'geom', (select jsonb_build_object('avg_pts', round(avg(st_npoints(geom))), 'max_pts', max(st_npoints(geom)),
              'p50_pts', percentile_disc(0.5) within group (order by st_npoints(geom)),
              'p99_pts', percentile_disc(0.99) within group (order by st_npoints(geom)),
              'parts', sum(st_numgeometries(geom))) from trails),
    'tables', (select jsonb_agg(jsonb_build_object('name', c.relname, 'rows',
                 (xpath('/row/c/text()', query_to_xml(format('select count(*) c from public.%I', c.relname), false, true, '')))[1]::text::bigint,
                 'cols', (select count(*) from pg_attribute a where a.attrelid = c.oid and a.attnum > 0 and not a.attisdropped),
                 'heap', pg_relation_size(c.oid),
                 'toast', coalesce(pg_total_relation_size(nullif(c.reltoastrelid, 0)), 0),
                 'idx', pg_indexes_size(c.oid)) order by pg_total_relation_size(c.oid) desc)
               from pg_class c where c.relnamespace = 'public'::regnamespace and c.relkind = 'r'
                 and c.relname in ('trails','trails_major','places','parks','features','photos','region_guides')),
    'indexes', (select jsonb_agg(jsonb_build_object('name', i.relname, 'table', t.relname, 'method', am.amname,
                  'bytes', pg_relation_size(i.oid), 'def', regexp_replace(pg_get_indexdef(i.oid), '^.* USING \w+ ', '')) order by pg_relation_size(i.oid) desc)
                from pg_index x join pg_class i on i.oid = x.indexrelid join pg_class t on t.oid = x.indrelid join pg_am am on am.oid = i.relam
                where t.relnamespace = 'public'::regnamespace and t.relname in ('trails','trails_major','places','parks','features','photos')),
    'plans', plans))
  on conflict (id) do update set j = excluded.j;
end $$;

select public.refresh_site_tech();
create or replace function api.data_tech() returns jsonb language sql stable security definer set search_path = public as $$ select j from public.site_tech $$;
grant execute on function api.data_tech() to web_anon;
notify pgrst, 'reload schema';
