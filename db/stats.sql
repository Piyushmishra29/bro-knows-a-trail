-- Public dataset numbers for the /data/ page. Heavy to compute, so it is a
-- materialized view: run  refresh materialized view public.site_stats;  after imports.
drop materialized view if exists public.site_stats cascade;
create materialized view public.site_stats as
with t as (select * from trails),
tot as (select count(*) trails, round(sum(length_km)) km, count(*) filter (where named) named,
  count(*) filter (where gain_m is not null) with_elev, count(*) filter (where story is not null) with_story,
  count(*) filter (where climate_monthly is not null) with_climate,
  max(max_ele) top_m, sum(st_npoints(geom)) points, count(distinct country) countries, count(distinct collection) regions from t),
bkt(o,label,lo,hi) as (values (1,'Under 2 km',0,2),(2,'2 to 5 km',2,5),(3,'5 to 10 km',5,10),(4,'10 to 20 km',10,20),(5,'20 to 50 km',20,50),(6,'Over 50 km',50,1e9)),
alt(o,label,lo,hi) as (values (1,'Below 500 m',-1e9,500),(2,'500 to 1,500 m',500,1500),(3,'1,500 to 3,000 m',1500,3000),(4,'3,000 to 4,500 m',3000,4500),(5,'Above 4,500 m',4500,1e9)),
st(o,rel,label,what) as (values (1,'trails','Trails','Every route line, with its elevation profile, climate and story'),
  (2,'places','Places','Peaks, waterfalls, forts, viewpoints, lakes'),(3,'parks','Parks','National parks, sanctuaries and reserves as outlines'),
  (4,'photos','Photos','Links and credits for openly licensed photos, not the image files'),
  (5,'features','Along the trail','Water, campsites, huts, viewpoints near a route'),(6,'region_guides','Region guides','Short travel notes per region'),
  (7,'species_catalog','Wildlife species','One row per species, with its group, names and photo credit'),(8,'region_species','Species by region','Which species have been recorded in which region'))
select jsonb_build_object(
 'at', now(),
 'totals', (select to_jsonb(tot) from tot) || jsonb_build_object(
    'places',(select count(*) from places),'photos',(select count(*) from photos),
    'photo_subjects',(select count(distinct (kind,ref_id)) from photos),
    'features',(select count(*) from features),'parks',(select count(*) from parks),
    'place_stories',(select count(*) from places where story is not null)),
 'countries',(select jsonb_agg(x order by km desc) from (select country name,count(*) trails,round(sum(length_km)) km,(select count(*) from places p where p.country=t.country) places from t group by country) x),
 'regions',(select jsonb_agg(x order by km desc) from (select collection name,min(country) country,count(*) trails,round(sum(length_km)) km from t group by collection order by sum(length_km) desc limit 14) x),
 'difficulty',(select jsonb_agg(x order by o) from (select coalesce(difficulty,'Not rated') name,count(*) trails,round(sum(length_km)) km,
    min(case lower(coalesce(difficulty,'z')) when 'easy' then 1 when 'moderate' then 2 when 'hard' then 3 when 'strenuous' then 4 else 9 end) o from t group by 1) x),
 'length',(select jsonb_agg(jsonb_build_object('name',label,'trails',(select count(*) from t where length_km>=lo and length_km<hi)) order by o) from bkt),
 'altitude',(select jsonb_agg(jsonb_build_object('name',label,'trails',(select count(*) from t where max_ele>=lo and max_ele<hi)) order by o) from alt),
 'place_kinds',(select jsonb_agg(x order by n desc) from (select kind name,count(*) n from places group by kind order by 2 desc limit 8) x),
 'feature_kinds',(select jsonb_agg(x order by n desc) from (select kind name,count(*) n from features group by kind order by 2 desc limit 8) x),
 'licenses',(select jsonb_agg(x order by n desc) from (select license name,count(*) n from photos group by license order by 2 desc limit 6) x),
 'wildlife',jsonb_build_object('species',(select count(*) from species_catalog),'with_photo',(select count(*) from species_catalog where local_photo is not null),
    'regions',(select count(*) from wildlife_regions),'sightings',(select count(*) from region_species),'people',(api.photo_credits()->>'people')::int,
    'credited_photos',(api.photo_credits()->>'photos')::int,
    'groups',(select jsonb_agg(x order by n desc) from (select taxon_group name,count(*) n,count(local_photo) photo from species_catalog group by 1) x)),
 'stores',(select jsonb_agg(jsonb_build_object('name',label,'what',what,'rows',(xpath('/row/c/text()',query_to_xml(format('select count(*) c from public.%I',rel),false,true,'')))[1]::text::bigint,
    'bytes',pg_total_relation_size(to_regclass('public.'||rel))) order by o) from st where to_regclass('public.'||rel) is not null)
) as j;
create or replace function api.data_stats() returns jsonb language sql stable security definer set search_path=public as $$ select j from public.site_stats $$;
grant execute on function api.data_stats() to web_anon;
notify pgrst, 'reload schema';
