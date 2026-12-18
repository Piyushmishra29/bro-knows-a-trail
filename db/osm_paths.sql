-- Build trails from every OpenStreetMap footpath in India, Nepal, Bhutan and Sri Lanka (inputs: osm_ways, osm_urban, osm_adm, osm_poi, loaded by osm_paths.sh).
\timing on
set work_mem = '512MB';
alter table osm_ways add column if not exists geom geometry(LineString,4326);
update osm_ways set geom = st_geomfromtext(wkt, 4326), wkt = null where geom is null;
alter table osm_urban add column if not exists geom geometry;
update osm_urban set geom = st_makevalid(st_setsrid(st_geomfromgeojson(gj), 4326)), gj = null where geom is null;
drop table if exists osm_state; create table osm_state as select name, iso, st_subdivide(st_makevalid(st_setsrid(st_geomfromgeojson(gj), 4326)), 256) geom from osm_adm;
create index on osm_state using gist (geom);
create index if not exists osm_urban_g on osm_urban using gist (geom);
alter table osm_poi add column if not exists geom geometry(Point,4326); update osm_poi set geom = st_setsrid(st_makepoint(lon, lat), 4326) where geom is null;
create index if not exists osm_poi_g on osm_poi using gist (geom);

-- 1. keep real walking paths, away from towns, not already in the trails table
drop table if exists osm_keep;
create table osm_keep as
select w.oid, w.country, coalesce(nullif(w.name_en,''), case when w.name ~ '^[ -~]+$' then w.name end, '') name, w.sac, w.geom
from osm_ways w
where (w.highway in ('path','bridleway','steps') or (w.highway = 'footway' and w.footway = '' and (w.surface ~ 'ground|dirt|earth|grass|gravel|unpaved|rock|sand|compacted|mud' or w.sac <> '')))
  and w.bicycle <> 'designated' and w.mtb = '' and w.access not in ('private','no') and w.indoor = '' and w.tunnel = '' and w.foot <> 'no'
  and coalesce(nullif(w.name_en,''), w.name) !~* '\m(bike|cycle|cycling|mtb|bicycle|sidewalk|platform)\M'
  and not exists (select 1 from osm_urban u where st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)))
  and not exists (select 1 from trails t where st_dwithin(t.geom, st_lineinterpolatepoint(w.geom, 0.5), 0.00025));
create index on osm_keep using gist (geom);

-- 2. join touching ways into networks
drop table if exists osm_cl;
create table osm_cl as select *, st_clusterdbscan(geom, 0.00001, 1) over (partition by country) cid from osm_keep;
drop table if exists osm_net;
create table osm_net as
select country, cid, st_linemerge(st_collect(geom)) geom, sum(st_length(geom::geography))/1000 km, bool_or(sac <> '') sac,
  (array_agg(name order by (name <> '') desc, st_length(geom) desc))[1] name
from osm_cl group by country, cid;

-- 3. small networks become one trail; sprawling village-path networks are cut into their junction-to-junction pieces
drop table if exists osm_new;
create table osm_new as
select country, name, sac, st_multi(geom) geom, km::real km from osm_net where km <= 25 and (km >= 0.5 or (name <> '' and km >= 0.3))
union all
select n.country, '', n.sac, st_multi(d.geom), (st_length(d.geom::geography)/1000)::real from osm_net n, lateral st_dump(n.geom) d
 where n.km > 25 and st_length(d.geom::geography) >= 1500;
alter table osm_new add column nid serial; create index on osm_new using gist (geom);

-- 4. state, region and a name
alter table osm_new add column collection text, add column region text, add column label text;
update osm_new n set collection = case when n.country <> 'India' then n.country else (select case s.iso when 'IN-AN' then 'Andaman and Nicobar' when 'IN-JK' then 'Jammu and Kashmir' when 'IN-DN' then 'Dadra and Nagar Haveli and Daman and Diu' when 'IN-DH' then 'Dadra and Nagar Haveli and Daman and Diu' else s.name end
   from osm_state s where st_intersects(s.geom, st_pointonsurface(n.geom)) limit 1) end;
delete from osm_new where collection is null;
update osm_new n set region = coalesce((select p.region from places p where p.collection = n.collection and p.region <> 'Well-known treks' and st_dwithin(p.geom, n.geom, 0.4) order by p.geom <-> n.geom limit 1), 'All of ' || n.collection);
update osm_new n set label = case when n.name <> '' then n.name else coalesce(
   (select 'Trail to ' || p.name from osm_poi p where p.kind <> 'village' and st_dwithin(p.geom, n.geom, 0.004) order by p.geom <-> n.geom limit 1),
   (select 'Path near ' || p.name from osm_poi p where st_dwithin(p.geom, n.geom, 0.05) order by (p.kind = 'village'), p.geom <-> n.geom limit 1),
   'Unnamed path') end;

-- 5. into trails (replacing any earlier run) and new peaks, passes, falls, forts and viewpoints into places
delete from trails where kind = 'osm footpath';
insert into trails (name, description, kind, class, length_km, country, collection, region, geom)
select label, 'Footpath mapped by OpenStreetMap contributors' || case when sac then ', tagged as a mountain hiking route.' else '.' end, 'osm footpath',
  case when km >= 6 then 'Trek' when km >= 2 then 'Hike' else 'Small hike' end, round(km::numeric, 2), country, collection, region, geom from osm_new;
delete from places where description like 'OpenStreetMap %';
insert into places (name, description, kind, country, collection, region, geom)
select p.name, 'OpenStreetMap ' || p.kind, case p.kind when 'falls' then 'water' when 'fort' then 'fort' else 'peak / hike' end, p.country,
  c.collection, coalesce((select q.region from places q where q.collection = c.collection and st_dwithin(q.geom, p.geom, 0.4) order by q.geom <-> p.geom limit 1), 'All of ' || c.collection), p.geom
from osm_poi p, lateral (select case when p.country <> 'India' then p.country else (select case s.iso when 'IN-AN' then 'Andaman and Nicobar' when 'IN-JK' then 'Jammu and Kashmir' else s.name end from osm_state s where st_intersects(s.geom, p.geom) limit 1) end collection) c
where p.kind <> 'village' and c.collection is not null and not exists (select 1 from places q where st_dwithin(q.geom, p.geom, 0.003));
analyze trails; analyze places;
select count(*) trails, round(sum(length_km)) km from trails; select count(*) places from places;
