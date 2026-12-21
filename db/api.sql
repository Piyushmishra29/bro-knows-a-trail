-- Read-only JSON API served by PostgREST (schema "api", role web_anon).
alter table trails add column if not exists named boolean;
alter table trails add column if not exists story text, add column if not exists wiki_title text, add column if not exists wiki_url text,
 add column if not exists park_name text, add column if not exists surface text, add column if not exists terrain_note text,
 add column if not exists best_months text, add column if not exists best_time_note text, add column if not exists climate_monthly jsonb,
 add column if not exists descent_m int, add column if not exists avg_grade_pct int, add column if not exists max_grade_pct int,
 add column if not exists nearest_town text, add column if not exists nearest_town_km real,
 add column if not exists water_count int, add column if not exists camp_count int, add column if not exists viewpoint_count int,
 add column if not exists permit_likely boolean;
alter table places add column if not exists story text, add column if not exists wiki_title text, add column if not exists wiki_url text,
 add column if not exists park_name text, add column if not exists best_months text, add column if not exists best_time_note text, add column if not exists climate_monthly jsonb;
update trails set named = not (name = '' or name ~* 'unnamed' or name ~* '^(trail|path|hiking path|forest track|forest trail|offbeat path|hike|small hike|trek|footpath)\s+(near|to)\s' or name = 'Unnamed path');
update trails set named = false where named and name ~* '\m(road|rd|street|lane|marg|highway|hwy|nagar|colony|cross|main|bypass|flyover|bridge|canal|pipeline)\M\.?\s*$';
update trails set named = false where named and name ~* '\m(bike|biking|cycle|cycling|mtb|bicycle)\M';
alter table trails add column if not exists score real;
update trails set score = (case when named then 4 else 0 end) + ln(1+length_km)*1.5 + least(coalesce(gain_m,0),2500)/250.0 - (case when length_km < 0.5 then 2 else 0 end) - (case when name ~* '\m(bike|biking|cycle|cycling|mtb|bicycle|drive)\M' then 6 else 0 end);
create index if not exists trails_score on trails (score desc);
create index if not exists trails_diff on trails (difficulty); create index if not exists trails_len on trails (length_km);
create index if not exists trails_name_trgm on trails using gin (to_tsvector('simple', name));
do $$ begin if not exists (select from pg_roles where rolname='web_anon') then create role web_anon nologin; end if; end $$;
create schema if not exists api; grant usage on schema api, public to web_anon; grant select on places, trails, collection_stats to web_anon;

create table if not exists photos (id serial primary key, kind text, ref_id int, rank int, thumb text, page text, title text, author text, license text, source text);
alter table photos add column if not exists source text;
create index if not exists photos_ref on photos (kind, ref_id, rank); grant select on photos to web_anon;
create or replace function api.pics(k text, rid int) returns json language sql stable as $$
 select coalesce(json_agg(json_build_object('thumb',thumb,'page',page,'title',title,'author',author,'license',license,'source',source) order by rank),'[]'::json) from photos where kind=k and ref_id=rid $$;
-- light copy of the bigger trails for zoomed-out map tiles
drop table if exists trails_major;
create table trails_major as select id, name, difficulty, length_km, gain_m, named, collection, st_simplify(geom, 0.0008)::geometry(MultiLineString,4326) geom from trails where named or length_km >= 4;
alter table trails_major add primary key (id); create index on trails_major using gist (geom); grant select on trails_major to web_anon;
create or replace function api.card(t trails) returns json language sql stable as $$
 select json_build_object('id',t.id,'name',t.name,'named',t.named,'collection',t.collection,'region',t.region,'country',t.country,'km',round(t.length_km::numeric,1),
  'photo',(select thumb from photos ph where ph.kind='t' and ph.ref_id=t.id order by rank limit 1),'gain',t.gain_m,'descent',t.descent_m,'min_ele',t.min_ele,'start',json_build_array(round(st_x(st_startpoint(st_geometryn(t.geom,1)))::numeric,5),round(st_y(st_startpoint(st_geometryn(t.geom,1)))::numeric,5)),'max_ele',t.max_ele,'difficulty',t.difficulty,'hours',t.est_hours,'route_type',t.route_type,'kind',t.kind,'best_months',t.best_months,'park',t.park_name,'permit_likely',t.permit_likely,'nearest_town',t.nearest_town,
  'bbox',json_build_array(st_xmin(t.geom),st_ymin(t.geom),st_xmax(t.geom),st_ymax(t.geom)),
  'line',st_asgeojson(st_simplifypreservetopology(t.geom, greatest(st_xmax(t.geom)-st_xmin(t.geom), st_ymax(t.geom)-st_ymin(t.geom))/80.0),5)::json->'coordinates') $$;

drop function if exists api.explore(float,float,float,float,text,text,float,float,float,text,boolean,text,int,int);
create or replace function api.explore(x1 float default -180, y1 float default -90, x2 float default 180, y2 float default 90, q text default '', diff text default '',
  minkm float default 0, maxkm float default 1e9, mingain float default 0, coll text default '', named_only boolean default false, sort text default 'best', lim int default 30, off int default 0, ids text default '')
returns json language sql stable as $$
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
 select json_build_object('total',(select count(*) from f),'km',(select coalesce(round(sum(length_km)),0) from f),'items',coalesce((select json_agg(api.card(o)) from o),'[]'::json)) $$;

create or replace function api.pcard(p places) returns json language sql stable as $$
 select json_build_object('id',p.id,'name',p.name,'kind',p.kind,'collection',p.collection,'region',p.region,'country',p.country,'ele',p.ele_m,'best_months',p.best_months,'park',p.park_name,'photo',(select thumb from photos ph where ph.kind='p' and ph.ref_id=p.id order by rank limit 1),'x',st_x(p.geom),'y',st_y(p.geom)) $$;

create or replace function api.explore_places(x1 float default -180, y1 float default -90, x2 float default 180, y2 float default 90, q text default '', kinds text default '',
  minele float default -1000, coll text default '', sort text default 'highest', lim int default 30, off int default 0)
returns json language sql stable as $$
 with f as (select p.* from places p where p.geom && st_makeenvelope(x1,y1,x2,y2,4326)
   and (q = '' or p.name ilike '%'||q||'%' or p.region ilike '%'||q||'%' or p.collection ilike '%'||q||'%')
   and (kinds = '' or p.kind = any(string_to_array(kinds, ','))) and coalesce(p.ele_m,0) >= minele and (coll = '' or p.collection = coll)),
 o as (select * from f order by case when sort='highest' then -coalesce(ele_m,0) end, case when sort='name' then name end, id limit least(lim,100) offset off)
 select json_build_object('total',(select count(*) from f),'items',coalesce((select json_agg(api.pcard(o)) from o),'[]'::json)) $$;

-- Features along trails: filled by osm_features.sh (optional); the empty table keeps the API working without it.
create table if not exists features (id int primary key, country text, kind text, name text, ele_m int, note text, geom geometry(Point,4326));
grant select on features to web_anon;
-- A few credited photos from inside a box, for the home screen's starting points.
create or replace function api.box_photos(x1 float, y1 float, x2 float, y2 float) returns json language sql stable as $$
 select coalesce(json_agg(json_build_object('thumb',thumb,'author',author,'license',license,'page',page) order by sc desc),'[]'::json) from (
  select * from (select distinct on (p.thumb) p.thumb, p.author, p.license, p.page, coalesce(t.score, 3) sc
   from photos p left join trails t on p.kind='t' and t.id=p.ref_id left join places q on p.kind='p' and q.id=p.ref_id
   where p.rank = 1 and coalesce(t.geom, q.geom) && st_makeenvelope(x1,y1,x2,y2,4326) order by p.thumb, sc desc) d order by sc desc limit 8) s $$;
create or replace function api.trail(tid int) returns json language sql stable as $$
 select json_build_object('card',api.card(t),'photos',api.pics('t',t.id),'description',t.description,
  'story',t.story,'wiki_title',t.wiki_title,'wiki_url',t.wiki_url,
  'terrain_note',t.terrain_note,'park_name',t.park_name,'access',api.park_access(t.park_name,t.country),'surface',t.surface,
  'best_months',t.best_months,'best_time_note',t.best_time_note,'climate_monthly',t.climate_monthly,
  'descent_m',t.descent_m,'avg_grade_pct',t.avg_grade_pct,'max_grade_pct',t.max_grade_pct,
  'nearest_town',t.nearest_town,'nearest_town_km',t.nearest_town_km,
  'water_count',t.water_count,'camp_count',t.camp_count,'viewpoint_count',t.viewpoint_count,'permit_likely',t.permit_likely,
  'min_ele',t.min_ele,'profile',t.profile,'geom',st_asgeojson(t.geom,6)::json,
  'start',json_build_array(st_x(st_startpoint(st_geometryn(t.geom,1))),st_y(st_startpoint(st_geometryn(t.geom,1)))),
  'places',coalesce((select json_agg(x) from (select api.pcard(p)::jsonb || jsonb_build_object('dist_km',round((st_distance(p.geom::geography,t.geom::geography)/1000)::numeric,1)) x
     from places p where st_dwithin(p.geom,t.geom,0.03) order by st_distance(p.geom,t.geom) limit 12) s),'[]'::json),
  'features',coalesce((select json_agg(json_build_object('id',f.id,'kind',f.kind,'name',f.name,'ele',f.ele_m,'note',f.note,'x',round(st_x(f.geom)::numeric,5),'y',round(st_y(f.geom)::numeric,5))) from features f where st_dwithin(f.geom,t.geom,0.0015)),'[]'::json),
  'nearby',coalesce((select json_agg(api.card(n)) from (select n.* from trails n where n.id<>t.id and st_dwithin(n.geom,t.geom,0.08) order by (case when n.named then 0 else 1 end), st_distance(n.geom,t.geom), n.score desc limit 6) n),'[]'::json))
 from trails t where t.id=tid $$;

create or replace function api.place(pid int) returns json language sql stable as $$
 select json_build_object('card',api.pcard(p),'photos',api.pics('p',p.id),'description',p.description,
  'story',p.story,'wiki_title',p.wiki_title,'wiki_url',p.wiki_url,'park_name',p.park_name,'access',api.park_access(p.park_name,p.country),
  'best_months',p.best_months,'best_time_note',p.best_time_note,'climate_monthly',p.climate_monthly,
  'nearby',coalesce((select json_agg(api.card(n)) from (select n.* from trails n where st_dwithin(n.geom,p.geom,0.06) order by st_distance(n.geom,p.geom) limit 10) n),'[]'::json),
  'places',coalesce((select json_agg(x) from (select api.pcard(o)::jsonb || jsonb_build_object('dist_km',round((st_distance(o.geom::geography,p.geom::geography)/1000)::numeric,1)) x
     from places o where o.id<>p.id and st_dwithin(o.geom,p.geom,0.08) order by st_distance(o.geom,p.geom) limit 10) s),'[]'::json))
 from places p where p.id=pid $$;

-- api.suggest, api.card and api.explore are replaced by faster versions in perf_123.sql (#123); build.sh applies it after this file
create or replace function api.suggest(q text) returns json language sql stable as $$
 select coalesce(json_agg(r),'[]'::json) from (
  (select 'trail' t, id, name, collection, round(length_km::numeric,1)::text||' km' meta from trails where named and name ilike '%'||q||'%' order by (name ilike q||'%') desc, length_km desc limit 7)
  union all (select 'place', id, name, collection, kind from places where name ilike '%'||q||'%' and name !~* 'unnamed' order by (name ilike q||'%') desc, ele_m desc nulls last limit 7)
  union all (select 'area', 0, collection, country, (places+trails)::text||' spots' from collection_stats where collection ilike '%'||q||'%' limit 4)) r $$;

create or replace function api.areas() returns json language sql stable as $$
 select json_agg(r) from (select s.country, s.collection, s.places, s.trails, s.trail_km, b.x1, b.y1, b.x2, b.y2
  from collection_stats s, lateral (select percentile_cont(0.02) within group (order by st_x(g)) x1, percentile_cont(0.02) within group (order by st_y(g)) y1,
     percentile_cont(0.98) within group (order by st_x(g)) x2, percentile_cont(0.98) within group (order by st_y(g)) y2
   from (select geom g from places where collection=s.collection union all select st_centroid(geom) from trails where collection=s.collection) g) b) r $$;
create or replace function api.parks(x1 float default -180, y1 float default -90, x2 float default 180, y2 float default 90,
  c text default '', k text default '', coll text default '', lim int default 50)
returns json language sql stable as $$
 select coalesce(json_agg(r),'[]'::json) from (
  select id, name, kind, country, collection, area_km2, trails_count, places_count, wiki_title, wiki_url, story,
         round(st_x(st_pointonsurface(geom))::numeric,5) x, round(st_y(st_pointonsurface(geom))::numeric,5) y,
         json_build_array(st_xmin(geom),st_ymin(geom),st_xmax(geom),st_ymax(geom)) bbox
  from parks
  where geom && st_makeenvelope(x1,y1,x2,y2,4326)
    and (c = '' or country = c) and (k = '' or kind = k) and (coll = '' or collection = coll)
  order by prio, trails_count desc, area_km2 desc limit least(lim, 200)) r $$;

create or replace function api.park(pid int) returns json language sql stable as $$
 select json_build_object(
  'id',p.id,'name',p.name,'kind',p.kind,'country',p.country,'collection',p.collection,'area_km2',p.area_km2,
  'operator',p.operator,'website',p.website,'access',api.park_access(p.name,p.country),'description',p.description,'wiki_title',p.wiki_title,'wiki_url',p.wiki_url,'story',p.story,
  'trails_count',p.trails_count,'places_count',p.places_count,
  'bbox',json_build_array(st_xmin(p.geom),st_ymin(p.geom),st_xmax(p.geom),st_ymax(p.geom)),
  'trails',coalesce((select json_agg(api.card(t)) from (select * from trails where park_name=p.name and country=p.country order by score desc limit 20) t),'[]'::json),
  'places',coalesce((select json_agg(api.pcard(pl)) from (select * from places where park_name=p.name and country=p.country order by ele_m desc nulls last limit 20) pl),'[]'::json))
 from parks p where p.id=pid $$;

create or replace function api.region_guide(coll text default '') returns json language sql stable as $$
 select coalesce(json_agg(json_build_object('collection',collection,'country',country,'title',title,'url',url,'summary',summary,'source',source)),'[]'::json)
 from region_guides where coll = '' or lower(collection) = lower(coll) or lower(country) = lower(coll) $$;

do $$ begin
 if to_regclass('public.parks') is not null then grant select on parks to web_anon; end if;
 if to_regclass('public.region_guides') is not null then grant select on region_guides to web_anon; end if;
end $$;
grant execute on all functions in schema api to web_anon;
notify pgrst, 'reload schema';
