-- Printable guides (#114): data for the print service (db/print). Read-only, called through the API.

-- One state or region: totals, every named trail (with a light line for the overview map) and cover photos.
create or replace function api.print_region(s text) returns json language plpgsql stable as $$
declare c text;
begin
 select collection into c from (select distinct collection from trails) x where api.slug(collection)=s limit 1;
 if c is null then return null; end if;
 return (select json_build_object(
  'collection', c, 'slug', s,
  'country', (select max(country) from trails where collection=c),
  'trails', (select count(*) from trails where collection=c),
  'km', (select round(sum(length_km))::int from trails where collection=c),
  'named', (select count(*) from trails where collection=c and named),
  'places', (select count(*) from places where collection=c),
  'parks', (select count(*) from parks where collection=c),
  'subregions', (select json_agg(json_build_object('region',region,'n',n) order by n desc) from
     (select region, count(*) n from trails where collection=c and named and region is not null group by 1 order by 2 desc limit 12) x),
  'bbox', (select json_build_array(st_xmin(e),st_ymin(e),st_xmax(e),st_ymax(e)) from (select st_extent(geom)::geometry e from trails where collection=c and named) x),
  'list', (select coalesce(json_agg(json_build_object('id',id,'name',name,'region',region,'km',round(length_km::numeric,1),'gain',gain_m,'descent',descent_m,
        'max_ele',max_ele,'difficulty',difficulty,'hours',est_hours,'route_type',route_type,'best_months',best_months,'park',park_name,'permit',permit_likely,
        'photo',(select thumb from photos ph where ph.kind='t' and ph.ref_id=t.id order by rank limit 1),
        'start',json_build_array(round(st_x(st_startpoint(st_geometryn(geom,1)))::numeric,4),round(st_y(st_startpoint(st_geometryn(geom,1)))::numeric,4)),
        'line',st_asgeojson(st_simplify(geom,0.0015),4)::json->'coordinates')
      order by score desc nulls last, length_km desc),'[]'::json) from trails t where collection=c and named)
 ));
end $$;

-- Protected areas inside a box, simplified for the map tint.
create or replace function api.print_parks(x0 float, y0 float, x1 float, y1 float, tol float default 0.001) returns json language sql stable as $$
 select coalesce(json_agg(json_build_object('name',name,'kind',kind,'collection',collection,'area',round(area_km2),'geom',st_asgeojson(st_simplify(st_intersection(geom,b),tol),4)::json,
   'label',(select json_build_array(round(st_x(pt)::numeric,4),round(st_y(pt)::numeric,4)) from st_pointonsurface(st_intersection(geom,b)) pt)) order by area_km2 desc nulls last),'[]'::json)
 from parks, st_makeenvelope(x0,y0,x1,y1,4326) b
 where geom && b and st_area(geom) > (x1-x0)*(y1-y0)/40000.0
 limit 400 $$;

-- States and regions of one country that get a printed guide: real states only, not the working groups.
create or replace function api.print_states(cn text) returns json language sql stable as $$
 select coalesce(json_agg(json_build_object('collection',collection,'slug',api.slug(collection),'named',n) order by n desc),'[]'::json)
 from (select collection, count(*) filter (where named) n from trails where country=cn and collection is not null
        and collection !~* '(area|scouted|trail lines)' group by 1) x where n > 0 $$;

grant execute on function api.print_states(text) to web_anon;
grant execute on function api.print_region(text) to web_anon;
grant execute on function api.print_parks(float,float,float,float,float) to web_anon;


-- Which of these Commons pages passed the photo review as clear landscapes (photo_score.good).
-- The print guides use only these: an unreviewed photo can be a selfie or a car interior.
create or replace function api.print_good_photos(pages text[]) returns text[]
language sql stable security definer set search_path = public, pg_temp as $$
  select coalesce(array_agg(page), '{}') from photo_score where page = any(pages) and good and not coalesce(bad, false)
$$;
revoke all on function api.print_good_photos(text[]) from public;
grant execute on function api.print_good_photos(text[]) to web_anon;

-- State guides exist only for states with enough real trails (issue list fixed in print/data/editions.json).
create or replace function api.print_editions() returns text[] language sql immutable as $$
  select array['himachal-pradesh','maharashtra','uttarakhand','jammu-and-kashmir','ladakh','karnataka','kerala','tamil-nadu','odisha','sikkim','meghalaya','arunachal-pradesh','andhra-pradesh','goa','manipur','rajasthan','west-bengal','gujarat','telangana','uttar-pradesh','jharkhand','assam','madhya-pradesh','bihar','andaman-and-nicobar']::text[]
$$;
grant execute on function api.print_editions() to web_anon;

-- Photos near a point (places and trails), only ones the photo review marked good, with full credits.
drop function if exists api.print_near_photos(float8, float8, float8, int);
create or replace function api.print_near_photos(lon float8, lat float8, km float8 default 8, n int default 6)
returns table(name text, kind text, thumb text, page text, title text, author text, license text, source text, dist_km float8, reviewed boolean)
language sql stable security definer set search_path = public, pg_temp as $$
  with pt as (select st_setsrid(st_makepoint(lon, lat), 4326) g)
  select x.name, x.kind, ph.thumb, ph.page, ph.title, ph.author, ph.license, ph.source, x.d, sc.page is not null
  from (
    select p.id, p.name, 'p'::text k, p.kind, st_distance(p.geom::geography, pt.g::geography) / 1000 d
    from places p, pt where st_dwithin(p.geom::geography, pt.g::geography, km * 1000)
  ) x
  join photos ph on ph.kind = x.k and ph.ref_id = x.id
  left join photo_score sc on sc.page = ph.page
  where sc.page is null or (sc.good and not coalesce(sc.bad, false))  -- unreviewed photos are checked by the print code
  order by x.d, ph.rank
  limit n
$$;
revoke all on function api.print_near_photos(float8, float8, float8, int) from public;
grant execute on function api.print_near_photos(float8, float8, float8, int) to web_anon;

-- Short stories about places near a trail (from Wikipedia, credited on the page).
create or replace function api.print_near_stories(lon float8, lat float8, km float8 default 10)
returns table(name text, kind text, ele_m int, story text, wiki_url text, dist_km float8)
language sql stable as $$
  select p.name, p.kind, p.ele_m, p.story, p.wiki_url,
         st_distance(p.geom::geography, st_setsrid(st_makepoint(lon, lat), 4326)::geography) / 1000
  from places p
  where p.story is not null and length(p.story) > 80
    and st_dwithin(p.geom::geography, st_setsrid(st_makepoint(lon, lat), 4326)::geography, km * 1000)
  order by 6 limit 3
$$;
grant execute on function api.print_near_stories(float8, float8, float8) to web_anon;

-- Every named trail in a set of countries, light: used once to plan the series books.
create or replace function api.print_index(cns text[]) returns json language sql stable as $$
 select coalesce(json_agg(json_build_object('id',id,'name',name,'collection',collection,'region',region,'country',country,'max_ele',max_ele,'km',round(length_km::numeric,1),
   'lon',round(st_x(st_startpoint(st_geometryn(geom,1)))::numeric,4),'lat',round(st_y(st_startpoint(st_geometryn(geom,1)))::numeric,4))),'[]'::json)
 from trails where named and country = any(cns) $$;

-- A series book: the same shape as print_region, for a fixed list of trails.
create or replace function api.print_pool(ids int[], title text) returns json language sql stable as $$
 with t as (select * from trails where id = any(ids) and named)
 select json_build_object(
  'collection', title, 'country', (select max(country) from t),
  'trails', (select count(*) from t), 'named', (select count(*) from t),
  'km', (select round(sum(length_km))::int from t),
  'parks', (select count(distinct park_name) from t where park_name is not null),
  'places', 0,
  'subregions', (select json_agg(json_build_object('region',region,'n',n) order by n desc) from
     (select coalesce(region, collection) region, count(*) n from t group by 1 order by 2 desc limit 12) x),
  'bbox', (select json_build_array(st_xmin(e),st_ymin(e),st_xmax(e),st_ymax(e)) from (select st_extent(geom)::geometry e from t) x),
  'list', (select coalesce(json_agg(json_build_object('id',id,'name',name,'region',region,'km',round(length_km::numeric,1),'gain',gain_m,'descent',descent_m,
        'max_ele',max_ele,'difficulty',difficulty,'hours',est_hours,'route_type',route_type,'best_months',best_months,'park',park_name,'permit',permit_likely,
        'photo',(select thumb from photos ph where ph.kind='t' and ph.ref_id=t.id order by rank limit 1),
        'start',json_build_array(round(st_x(st_startpoint(st_geometryn(geom,1)))::numeric,4),round(st_y(st_startpoint(st_geometryn(geom,1)))::numeric,4)),
        'line',st_asgeojson(st_simplify(geom,0.0015),4)::json->'coordinates')
      order by score desc nulls last, length_km desc),'[]'::json) from t)
 ) $$;
grant execute on function api.print_index(text[]) to web_anon;
grant execute on function api.print_pool(int[], text) to web_anon;

-- Photos the site's review never saw (no Wikimedia categories fetched, mostly outside India and Nepal): the print code checks these itself.
create or replace function api.print_unscored(pages text[]) returns text[]
language sql stable security definer set search_path = public, pg_temp as $$
  select coalesce(array_agg(p), '{}') from unnest(pages) p where not exists (select 1 from photo_score s where s.page = p)
$$;
revoke all on function api.print_unscored(text[]) from public;
grant execute on function api.print_unscored(text[]) to web_anon;
