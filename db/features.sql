-- Discovery features (#106-#113). Safe to re-run.
do $$ begin
 if not exists (select from pg_type where typname='application/gpx+xml') then create domain "application/gpx+xml" as text; end if;
end $$;

-- #109: GPX file for any trail, served at /trail/<id>.gpx
create or replace function api.trail_gpx(tid int) returns "application/gpx+xml" language plpgsql stable as $$
declare t trails; st geometry; trk text;
begin
 select * into t from trails where id=tid;
 if t.id is null then perform set_config('response.status','404',true); return null; end if;
 st := st_startpoint(st_geometryn(t.geom,1));
 select string_agg('<trkseg>'||pts||'</trkseg>','' order by g.path[1]) into trk from (
   select d.path, string_agg('<trkpt lat="'||round(st_y(p.geom)::numeric,6)||'" lon="'||round(st_x(p.geom)::numeric,6)||'"/>','' order by p.path[1]) pts
   from st_dump(t.geom) d, st_dumppoints(d.geom) p group by d.path) g;
 perform set_config('response.headers',json_build_array(json_build_object('Content-Disposition',
   'attachment; filename="'||coalesce(nullif(api.slug(t.name),''),'trail-'||t.id)||'.gpx"'))::text,true);
 return '<?xml version="1.0" encoding="UTF-8"?>'||chr(10)
  ||'<gpx version="1.1" creator="Bro Knows A Trail" xmlns="http://www.topografix.com/GPX/1/1">'
  ||'<metadata><name>'||api.h(coalesce(t.name,'Trail '||t.id))||'</name>'
  ||'<link href="'||api.seo_base()||'/trail/'||t.id||'"><text>Bro Knows A Trail</text></link>'
  ||'<copyright author="OpenStreetMap contributors"><license>https://opendatacommons.org/licenses/odbl/</license></copyright></metadata>'
  ||'<wpt lat="'||round(st_y(st)::numeric,6)||'" lon="'||round(st_x(st)::numeric,6)||'"><name>Start</name></wpt>'
  ||'<trk><name>'||api.h(coalesce(t.name,'Trail '||t.id))||'</name>'||trk||'</trk></gpx>';
end $$;
grant execute on function api.trail_gpx(int) to web_anon;

-- #113: "Also near here" across the sites. Returns JSON for the apps and HTML for the public pages.
create or replace function api.xsite_near(lon float8, lat float8, here text default '', skip int default null)
returns json language sql stable as $$
 with g as (select st_setsrid(st_makepoint(lon,lat),4326) g, st_setsrid(st_makepoint(lon,lat),4326)::geography gg),
 tr as (select x.id,x.name,x.length_km,x.gain_m,x.difficulty,round((st_distance(x.geom::geography,g.gg)/1000)::numeric,1) km
   from g, lateral (select id,name,length_km,gain_m,difficulty,geom from trails where named and here<>'trail'
     order by geom <-> g.g limit 12) x),
 rs as (select x.id,x.name,x.kind,round((st_distance(x.geom::geography,g.gg)/1000)::numeric,1) km, x.species_count
   from g, lateral (select id,name,kind,geom,species_count from parks where (here<>'reserve' or id<>coalesce(skip,-1))
     and kind in ('national_park','wildlife_sanctuary','tiger_reserve','protected_area','conservation_area') and coalesce(species_count,0)>0
     order by geom <-> g.g limit 12) x),
 br as (select x.slug,x.name,x.break_type,x.level,round((st_distance(x.geom::geography,g.gg)/1000)::numeric,1) km
   from g, lateral (select slug,name,break_type,level,geom from surf_spots where here<>'break' or id<>coalesce(skip,-1)
     order by geom <-> g.g limit 6) x)
 select json_build_object(
  'trails',  case when here='trail' then null else (select json_agg(json_build_object('id',id,'name',name,'km',km,'len',round(length_km::numeric,1),'gain',gain_m,'diff',difficulty,
       'url','https://trails.broknowsaspot.online/trail/'||id||'-'||api.slug(name)) order by km) from (select * from tr where km<=60 order by km limit 6) t) end,
  'reserves',(select json_agg(json_build_object('id',id,'name',name,'km',km,'kind',replace(kind,'_',' '),'species',species_count,
       'url','https://wildlife.broknowsaspot.online/reserve/'||id||'-'||api.slug(name)) order by km) from (select * from rs where km<=80 order by km limit 4) r),
  'breaks',  (select json_agg(json_build_object('slug',slug,'name',name,'km',km,'type',break_type,'level',level,
       'url','https://surf.broknowsaspot.online/break/'||slug) order by km) from (select * from br where km<=120 order by km limit 4) b))
$$;
grant execute on function api.xsite_near(float8,float8,text,int) to web_anon;

create or replace function api.xsite_near_html(lon float8, lat float8, here text, skip int default null) returns text language plpgsql stable as $$
declare j json := api.xsite_near(lon,lat,here,skip); s text := '';
begin
 if j->'reserves' is not null and json_typeof(j->'reserves')='array' then
  s := s||'<h3>Wildlife reserves</h3><ul class="list">'||(select string_agg('<li><a href="'||api.h(x->>'url')||'">'||api.h(x->>'name')||'</a><span>'
     ||case when (x->>'km')::numeric<0.5 then 'right here' else (x->>'km')||' km away' end||' · '||api.h(x->>'kind')||coalesce(' · '||(x->>'species')||' species','')||'</span></li>','') from json_array_elements(j->'reserves') x)||'</ul>';
 end if;
 if j->'trails' is not null and json_typeof(j->'trails')='array' then
  s := s||'<h3>Treks and hikes</h3><ul class="list">'||(select string_agg('<li><a href="'||api.h(x->>'url')||'">'||api.h(x->>'name')||'</a><span>'
     ||(x->>'km')||' km away · '||(x->>'len')||' km'||coalesce(' · '||(x->>'gain')||' m climb','')||'</span></li>','') from json_array_elements(j->'trails') x)||'</ul>';
 end if;
 if j->'breaks' is not null and json_typeof(j->'breaks')='array' then
  s := s||'<h3>Surf breaks</h3><ul class="list">'||(select string_agg('<li><a href="'||api.h(x->>'url')||'">'||api.h(x->>'name')||'</a><span>'
     ||(x->>'km')||' km away'||coalesce(' · '||(x->>'type')||' break','')||coalesce(' · '||(x->>'level'),'')||'</span></li>','') from json_array_elements(j->'breaks') x)||'</ul>';
 end if;
 return nullif(s,'');
end $$;

-- #106: data for share-card images (one row per page kind)
create or replace function api.card_data(k text, ref text) returns json language plpgsql stable as $$
declare t trails; p parks; b surf_spots; ph text; g json;
begin
 if k='trail' then
  select * into t from trails where id=ref::int; if t.id is null then return null; end if;
  select thumb into ph from photos where kind='t' and ref_id=t.id order by rank limit 1;
  return json_build_object('site','trails','title',coalesce(t.name,'Trail '||t.id),
   'sub',concat_ws(', ',nullif(t.collection,t.country),t.country),
   'stats',json_build_array(round(t.length_km::numeric,1)||' km', case when t.gain_m is not null then to_char(t.gain_m,'FM99,999')||' m climb' end, t.difficulty),
   'photo',ph,'geom',st_asgeojson(st_simplify(t.geom,0.0002),5)::json);
 elsif k='reserve' then
  select * into p from parks where id=ref::int; if p.id is null then return null; end if;
  return json_build_object('site','wildlife','title',p.name,'sub',concat_ws(', ',initcap(replace(p.kind,'_',' ')),p.country),
   'stats',json_build_array(case when p.species_count>0 then to_char(p.species_count,'FM99,999')||' species' end,
     case when p.area_km2>0 then to_char(round(p.area_km2),'FM999,999')||' km²' end, case when p.best_months is not null then 'best '||p.best_months end),
   'photo',nullif(p.photo_url,''),'geom',st_asgeojson(st_simplify(p.geom,0.002),4)::json);
 elsif k='break' then
  select * into b from surf_spots where slug=ref; if b.id is null then return null; end if;
  return json_build_object('site','surf','title',b.name,'sub',concat_ws(', ',nullif(b.subregion,''),b.country),
   'stats',json_build_array(initcap(b.break_type)||' break',initcap(b.level),case when b.best_tide is not null and b.best_tide<>'all' then b.best_tide||' tide' end),
   'photo',nullif(b.photo_url,''),'geom',null);
 end if;
 return null;
end $$;
grant execute on function api.card_data(text,text) to web_anon;

-- #107: curated collection pages at /best/<slug>
create table if not exists collections (
 slug text primary key, site text not null default 'trails', title text not null, h1 text not null, intro text not null,
 lon float8, lat float8, radius_km int, near_name text, regions text[], country text, diff text[], month int, min_gain int,
 surf_regions text[], surf_level text, lim int not null default 30, sort int not null default 100);
alter table collections add column if not exists max_len float8, add column if not exists max_ele int;
grant select on collections to web_anon;

create or replace function api.month_in(bm text, m int) returns boolean language sql immutable as $$
 select coalesce(bool_or(case when a<=b then m between a and b else m>=a or m<=b end),false)
 from (select array_position(array['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],split_part(trim(r),'-',1)) a,
              array_position(array['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],coalesce(nullif(split_part(trim(r),'-',2),''),split_part(trim(r),'-',1))) b
       from unnest(string_to_array(replace(coalesce(bm,''),'–','-'),',')) r) x where a is not null and b is not null $$;

create or replace function api.collection_items(s text) returns json language plpgsql stable as $$
declare c collections; pt geometry;
begin
 select * into c from collections where slug=s; if c.slug is null then return null; end if;
 if c.site='surf' then
  return (select json_agg(row_to_json(x)) from (select b.slug,b.name,b.subregion,b.country,b.break_type,b.level,b.best_tide,b.photo_url
    from surf_spots b where (c.surf_regions is null or b.region_slug=any(c.surf_regions)) and (c.country is null or b.country=c.country)
      and (c.surf_level is null or b.level=c.surf_level)
    order by b.is_featured desc nulls last, b.is_curated desc nulls last, (b.photo_url is not null) desc, b.name limit c.lim) x);
 end if;
 pt := case when c.lon is not null then st_setsrid(st_makepoint(c.lon,c.lat),4326) end;
 return (select json_agg(to_jsonb(z) - 'ord' - 'nm' - 'fame' order by z.ord) from (select * from (
  select y.*, row_number() over (partition by lower(regexp_replace(y.name,'(\s+(trek|trail|fort|climb|hike|hill|steps|path|route))+$','','i')) order by y.ord) nm from (
   select x.*, row_number() over (order by x.fame desc, x.score desc) ord from (
    select t.id,t.name,t.collection,t.country,round(t.length_km::numeric,1) len,t.gain_m gain,t.difficulty diff,t.best_months best,t.est_hours,t.score,
     case when pt is not null then round((st_distance(t.geom::geography,pt::geography)/1000)::numeric) end km,
     (select thumb from photos p where p.kind='t' and p.ref_id=t.id order by rank limit 1) thumb,
     (case when t.wiki_title is not null or t.story is not null then 100 else 0 end)
      + least((select count(*) from photos p where p.kind='t' and p.ref_id=t.id),3)*10
      + case when t.name ~* '^(EST [0-9]+:|campsite|view ?point)' or t.name ~ ' to ' then 0 else 5 end fame
    from (select * from trails t0 where t0.named and t0.name !~* '^(untitled|unnamed|no name)'
          and (c.regions is null or t0.collection=any(c.regions)) and (c.country is null or t0.country=c.country)
          and (c.diff is null or t0.difficulty=any(c.diff)) and (c.min_gain is null or t0.gain_m>=c.min_gain)
          and (c.month is null or api.month_in(t0.best_months,c.month))
          and (c.max_len is null or t0.length_km<=c.max_len) and (c.max_ele is null or t0.max_ele<=c.max_ele)
          order by case when pt is not null then t0.geom <-> pt end limit case when pt is not null then 1500 else null end) t
    where pt is null or st_dwithin(t.geom::geography,pt::geography,c.radius_km*1000)) x) y) z
  where z.nm=1 order by z.ord limit c.lim) z);
end $$;
grant execute on function api.collection_items(text) to web_anon;

create or replace function api.seo_best(site text, s text) returns "text/html" language plpgsql stable as $$
declare c collections; j json; items text; ld text; body text; path text; img text; n int;
begin
 select * into c from collections x where x.slug=s and x.site=seo_best.site;
 if c.slug is null then return api.seo_404(site,'List','/best','See all lists'); end if;
 j := api.collection_items(s); n := coalesce(json_array_length(j),0); path := '/best/'||c.slug;
 if site='surf' then
  select string_agg('<li>'||coalesce('<img src="/'||api.h(ltrim(x->>'photo_url','/'))||'" alt="" loading="lazy" width="96" height="72">','<i></i>')||'<div><a href="/break/'||(x->>'slug')||'">'||api.h(x->>'name')||'</a><span>'||api.h(concat_ws(' · ',nullif(x->>'subregion',''),initcap(x->>'break_type')||' break',initcap(x->>'level'),case when coalesce(x->>'best_tide','all')<>'all' then (x->>'best_tide')||' tide' end))||'</span></div></li>','' order by o),
         (select 'https://surf.broknowsaspot.online/card/break/'||(j->0->>'slug')||'.jpg')
    into items, img from json_array_elements(j) with ordinality e(x,o);
 else
  select string_agg('<li>'||coalesce('<img src="'||api.h(regexp_replace(x->>'thumb','/(\d+)px-','/330px-'))||'" alt="" loading="lazy" width="96" height="72">','<i></i>')||'<div><a href="/trail/'||(x->>'id')||'-'||api.slug(x->>'name')||'">'||api.h(x->>'name')||'</a><span>'
     ||api.h(concat_ws(' · ',(x->>'len')||' km',case when x->>'gain' is not null then (x->>'gain')||' m climb' end,x->>'diff',
        case when x->>'km' is not null then (x->>'km')||' km from '||c.near_name else x->>'collection' end,case when x->>'best' is not null then 'best '||(x->>'best') end))||'</span></div></li>','' order by o),
         api.seo_base()||'/card/trail/'||(j->0->>'id')||'.jpg'
    into items, img from json_array_elements(j) with ordinality e(x,o);
 end if;
 ld := jsonb_build_object('@context','https://schema.org','@type','ItemList','name',c.h1,'numberOfItems',n,
   'itemListElement',coalesce((select jsonb_agg(jsonb_build_object('@type','ListItem','position',o,'name',x->>'name',
      'url',case when site='surf' then api.seo_site_base('surf')||'/break/'||(x->>'slug') else api.seo_base()||'/trail/'||(x->>'id')||'-'||api.slug(x->>'name') end) order by o)
      from json_array_elements(j) with ordinality e(x,o)),'[]'::jsonb))::text;
 body := '<section class="wrap"><p class="crumbs"><a href="/best">Lists</a></p><h1>'||api.h(c.h1)||'</h1><p class="lede">'||api.h(c.intro)||'</p>'
  ||case when n=0 then '<p>Nothing matches this list yet.</p>' else '<ol class="list ranked">'||items||'</ol>' end
  ||'<p class="note">Picked from open map data and ranked by how good the route looks on paper: length, climb, views and photos. Check access, permits and the weather before you go.</p>'
  ||'<p class="more"><a href="/best">More lists</a></p></section>';
 return api.seo_page(site,c.title,c.intro,path,img,ld,body);
end $$;

create or replace function api.seo_best_hub(site text) returns "text/html" language plpgsql stable as $$
declare items text;
begin
 select string_agg('<li><a href="/best/'||slug||'">'||api.h(h1)||'</a><span>'||api.h(left(intro,120))||case when length(intro)>120 then '…' else '' end||'</span></li>','' order by sort,slug)
  into items from collections c where c.site=seo_best_hub.site;
 return api.seo_page(site,case when site='surf' then 'Surf spot lists: best breaks by region and level | Bro Knows A Spot Surf' else 'Trek lists: the best treks near your city | Bro Knows A Trail' end,
  'Hand-built lists from our maps, ranked by how good each spot looks on paper.','/best',null,null,
  '<section class="wrap"><h1>'||case when site='surf' then 'Surf spot lists' else 'Trek and hike lists' end||'</h1><ul class="list">'||coalesce(items,'')||'</ul></section>');
end $$;
grant execute on function api.seo_best(text,text), api.seo_best_hub(text) to web_anon;

insert into collections (slug,site,title,h1,intro,lon,lat,radius_km,near_name,regions,country,diff,month,min_gain,surf_regions,surf_level,lim,sort) values
 ('treks-near-bangalore','trails','Best treks near Bangalore (within 200 km) | Bro Knows A Trail','Best treks near Bangalore','The best day and weekend treks within about 200 km of Bangalore, from the Nandi Hills range to the Western Ghats edge. Distance, climb and best season for each.',77.5946,12.9716,200,'Bangalore',null,null,null,null,150,null,null,30,10),
 ('easy-treks-near-bangalore','trails','Easy treks near Bangalore for beginners | Bro Knows A Trail','Easy treks near Bangalore','Gentle treks and hikes within 200 km of Bangalore that suit first-timers and families.',77.5946,12.9716,200,'Bangalore',null,null,array['Easy','Moderate'],null,null,null,null,30,11),
 ('treks-near-mumbai','trails','Best treks near Mumbai (within 150 km) | Bro Knows A Trail','Best treks near Mumbai','Forts, ridges and waterfall trails in the Sahyadris within about 150 km of Mumbai.',72.8777,19.0760,150,'Mumbai',null,null,null,null,150,null,null,30,20),
 ('easy-treks-near-mumbai','trails','Easy treks near Mumbai for beginners | Bro Knows A Trail','Easy treks near Mumbai','Short, beginner-friendly treks within 150 km of Mumbai.',72.8777,19.0760,150,'Mumbai',null,null,array['Easy','Moderate'],null,null,null,null,30,21),
 ('treks-near-pune','trails','Best treks near Pune (within 120 km) | Bro Knows A Trail','Best treks near Pune','Sahyadri forts and ridge walks within about 120 km of Pune.',73.8567,18.5204,120,'Pune',null,null,null,null,150,null,null,30,30),
 ('treks-near-delhi','trails','Best treks near Delhi (within 350 km) | Bro Knows A Trail','Best treks near Delhi','Hill treks you can reach from Delhi in a long day or a weekend, mostly in the lower Himalaya.',77.2090,28.6139,350,'Delhi',null,null,null,null,300,null,null,30,40),
 ('treks-near-hyderabad','trails','Best treks and hikes near Hyderabad | Bro Knows A Trail','Best treks near Hyderabad','Rock hills, forest trails and day hikes within about 250 km of Hyderabad.',78.4867,17.3850,250,'Hyderabad',null,null,null,null,null,null,null,30,50),
 ('treks-near-chennai','trails','Best treks near Chennai (within 250 km) | Bro Knows A Trail','Best treks near Chennai','Hill treks and forest walks within about 250 km of Chennai.',80.2707,13.0827,250,'Chennai',null,null,null,null,100,null,null,30,60),
 ('hard-treks-in-himachal-pradesh','trails','Hard treks in Himachal Pradesh | Bro Knows A Trail','Hard treks in Himachal Pradesh','Big-climb Himalayan routes in Himachal Pradesh for fit, experienced trekkers.',null,null,null,null,array['Himachal Pradesh'],null,array['Hard','Very hard'],null,800,null,null,30,70),
 ('hard-treks-in-uttarakhand','trails','Hard treks in Uttarakhand | Bro Knows A Trail','Hard treks in Uttarakhand','Demanding high-altitude treks in Garhwal and Kumaon.',null,null,null,null,array['Uttarakhand'],null,array['Hard','Very hard'],null,800,null,null,30,80),
 ('winter-treks-in-india','trails','Best winter treks in India (December to February) | Bro Knows A Trail','Best winter treks in India','Treks that are at their best in January: clear skies in the hills of the south and west, and snow routes in the lower Himalaya.',null,null,null,null,null,'India',null,1,500,null,null,40,90),
 ('summer-treks-in-the-himalaya','trails','Best summer treks in the Indian Himalaya | Bro Knows A Trail','Best summer treks in the Indian Himalaya','Routes in Himachal, Uttarakhand, Ladakh, Kashmir and Sikkim that open up in June.',null,null,null,null,array['Himachal Pradesh','Uttarakhand','Ladakh','Jammu and Kashmir','Sikkim'],null,null,6,800,null,null,40,100),
 ('surf-spots-in-india','surf','Surf spots in India: every mapped break | Bro Knows A Spot Surf','Surf spots in India','Beach, reef and point breaks along India''s west coast, the east coast and the Andamans.',null,null,null,null,null,'India',null,null,null,null,null,60,10),
 ('beginner-surf-spots-in-india','surf','Beginner surf spots in India | Bro Knows A Spot Surf','Beginner surf spots in India','Mellow beach breaks in India that suit your first sessions, most with surf schools nearby.',null,null,null,null,null,'India',null,null,null,null,'beginner',40,20),
 ('surf-spots-in-bali','surf','Surf spots in Bali and Lombok | Bro Knows A Spot Surf','Surf spots in Bali and Lombok','The reefs of the Bukit, the beach breaks of Canggu and the waves of Lombok.',null,null,null,null,null,null,null,null,null,array['indonesia-bali-lombok'],null,60,30),
 ('surf-spots-in-sri-lanka','surf','Surf spots in Sri Lanka | Bro Knows A Spot Surf','Surf spots in Sri Lanka','South coast breaks for the northern winter and Arugam Bay for the summer.',null,null,null,null,null,null,null,null,null,array['sri-lanka'],null,40,40)
on conflict (slug) do update set site=excluded.site,title=excluded.title,h1=excluded.h1,intro=excluded.intro,lon=excluded.lon,lat=excluded.lat,radius_km=excluded.radius_km,
 near_name=excluded.near_name,regions=excluded.regions,country=excluded.country,diff=excluded.diff,month=excluded.month,min_gain=excluded.min_gain,
 surf_regions=excluded.surf_regions,surf_level=excluded.surf_level,lim=excluded.lim,sort=excluded.sort;

update collections set max_len=25 where slug like 'treks-near-%' or slug like 'easy-treks-near-%';
update collections set max_len=15 where slug like 'easy-treks-near-%';
update collections set max_len=40, max_ele=3000 where slug='winter-treks-in-india';
update collections set max_len=80 where slug in ('hard-treks-in-himachal-pradesh','hard-treks-in-uttarakhand','summer-treks-in-the-himalaya');

-- #112: trip planner on the trips site
create or replace function api.plan_item(k text, ref text) returns json language sql stable as $$
 select case k
  when 't' then (select json_build_object('k','t','id',id::text,'name',name,'lon',round(st_x(st_startpoint(st_geometryn(geom,1)))::numeric,5),'lat',round(st_y(st_startpoint(st_geometryn(geom,1)))::numeric,5),
     'sub',concat_ws(' · ',round(length_km::numeric,1)||' km',gain_m||' m climb',difficulty),'url','https://trails.broknowsaspot.online/trail/'||id||'-'||api.slug(name),
     'photo',(select thumb from photos p where p.kind='t' and p.ref_id=trails.id order by rank limit 1)) from trails where id=ref::int and named)
  when 'r' then (select json_build_object('k','r','id',id::text,'name',name,'lon',round(st_x(st_pointonsurface(geom))::numeric,5),'lat',round(st_y(st_pointonsurface(geom))::numeric,5),
     'sub',concat_ws(' · ',initcap(replace(kind,'_',' ')),case when species_count>0 then species_count||' species' end),'url','https://wildlife.broknowsaspot.online/reserve/'||id||'-'||api.slug(name),
     'photo',case when photo_url like 'http%' then photo_url when photo_url<>'' then 'https://wildlife.broknowsaspot.online/'||photo_url end) from parks where id=ref::int)
  when 'b' then (select json_build_object('k','b','id',slug,'name',name,'lon',round(lon::numeric,5),'lat',round(lat::numeric,5),
     'sub',concat_ws(' · ',initcap(break_type)||' break',initcap(level)),'url','https://surf.broknowsaspot.online/break/'||slug,
     'photo',case when photo_url like 'http%' then photo_url when photo_url<>'' then 'https://surf.broknowsaspot.online/'||photo_url end) from surf_spots where slug=ref)
 end $$;

create or replace function api.plan_near(lon float8, lat float8, km int default 80) returns json language sql stable as $$
 with g as (select st_setsrid(st_makepoint(lon,lat),4326) g, st_setsrid(st_makepoint(lon,lat),4326)::geography gg, least(greatest(km,10),200)*1000 r)
 select json_build_object(
  'trails',(select coalesce(json_agg(api.plan_item('t',id::text)::jsonb || jsonb_build_object('km',d) order by fame desc, score desc),'[]') from (
     select x.id,x.score,round((st_distance(x.geom::geography,g.gg)/1000)::numeric) d,
       (case when x.wiki_title is not null or x.story is not null then 2 else 0 end)+(case when exists(select 1 from photos p where p.kind='t' and p.ref_id=x.id) then 1 else 0 end) fame
     from g, lateral (select id,geom,score,wiki_title,story from trails where named and name !~* '^(untitled|unnamed)' order by geom <-> g.g limit 400) x
     where st_dwithin(x.geom::geography,g.gg,g.r) order by fame desc, x.score desc limit 25) t),
  'reserves',(select coalesce(json_agg(api.plan_item('r',id::text)::jsonb || jsonb_build_object('km',d) order by d),'[]') from (
     select x.id,round((st_distance(x.geom::geography,g.gg)/1000)::numeric) d
     from g, lateral (select id,geom from parks where coalesce(species_count,0)>0 and kind in ('national_park','wildlife_sanctuary','tiger_reserve','protected_area','conservation_area')
       order by geom <-> g.g limit 40) x where st_dwithin(x.geom::geography,g.gg,g.r) order by d limit 12) r),
  'breaks',(select coalesce(json_agg(api.plan_item('b',slug)::jsonb || jsonb_build_object('km',d) order by d),'[]') from (
     select x.slug,round((st_distance(x.geom::geography,g.gg)/1000)::numeric) d
     from g, lateral (select slug,geom from surf_spots order by geom <-> g.g limit 40) x where st_dwithin(x.geom::geography,g.gg,g.r) order by d limit 12) b))
 from g $$;

create or replace function api.plan_search(q text) returns json language sql stable as $$
 select coalesce(json_agg(r),'[]'::json) from (
  (select 't' k, id::text id, name, collection sub from trails where named and length(q)>=3 and name ilike '%'||q||'%' order by (name ilike q||'%') desc, score desc limit 5)
  union all (select 'r', id::text, name, country from parks where length(q)>=3 and name ilike '%'||q||'%' and coalesce(species_count,0)>0 order by (name ilike q||'%') desc, species_count desc limit 4)
  union all (select 'b', slug, name, country from surf_spots where length(q)>=3 and name ilike '%'||q||'%' order by (name ilike q||'%') desc limit 4)) r $$;

create or replace function api.plan_resolve(items text) returns json language sql stable as $$
 select coalesce(json_agg(j order by o),'[]'::json) from (
  select api.plan_item(left(x,1),substr(x,2)) j, o from unnest(string_to_array(left(items,2000),',')) with ordinality u(x,o)
  where x ~ '^[trb][a-z0-9-]{1,120}$' and (left(x,1)='b' or substr(x,2) ~ '^\d{1,9}$') limit 30) s where j is not null $$;
grant execute on function api.plan_item(text,text), api.plan_near(float8,float8,int), api.plan_search(text), api.plan_resolve(text) to web_anon;

-- #111: trail check-ins and conditions. Anyone can post; nothing personal is stored (the address is kept only as a salted hash for rate limits).
create table if not exists trail_reports (
 id bigserial primary key, trail_id int not null references trails(id) on delete cascade,
 tags text[] not null default '{}', note text, walked_on date, created_at timestamptz not null default now(),
 who text not null, hidden boolean not null default false);
create index if not exists trail_reports_trail on trail_reports (trail_id, created_at desc) where not hidden;
create index if not exists trail_reports_who on trail_reports (who, created_at desc);
revoke all on trail_reports from public, web_anon;

create or replace function api.report_tags() returns text[] language sql immutable as $$
 select array['trail-clear','overgrown','slippery','leeches','water-ok','water-dry','permit-needed','guide-needed','crowded','closed'] $$;

create or replace function api.trail_reports(tid int) returns json language sql stable security definer set search_path=public,api as $$
 select coalesce(json_agg(json_build_object('tags',tags,'note',note,'walked',to_char(walked_on,'Mon YYYY'),'ago',
   case when now()-created_at<interval '1 day' then 'today' when now()-created_at<interval '2 days' then 'yesterday'
        when now()-created_at<interval '30 days' then extract(day from now()-created_at)::int||' days ago'
        else to_char(created_at,'Mon YYYY') end) order by created_at desc),'[]')
 from (select * from trail_reports where trail_id=tid and not hidden and created_at>now()-interval '18 months' order by created_at desc limit 12) r $$;

create or replace function api.report_trail(tid int, tags text[] default '{}', note text default null, walked date default null)
returns json language plpgsql volatile security definer set search_path=public,api as $$
declare h json := coalesce(nullif(current_setting('request.headers',true),''),'{}')::json; ip text; v_who text; n text; t text[];
begin
 ip := coalesce(nullif(split_part(h->>'x-forwarded-for',',',1),''),h->>'x-real-ip','unknown');
 v_who := encode(sha256(convert_to(trim(ip)||coalesce(current_setting('app.report_salt',true),'bkat'),'UTF8')),'hex');
 if not exists (select 1 from trails where id=tid and named) then return json_build_object('ok',false,'why','This trail cannot take reports.'); end if;
 select coalesce(array_agg(distinct x),'{}') into t from unnest(coalesce(tags,'{}')) x where x = any(api.report_tags());
 n := nullif(btrim(regexp_replace(coalesce(note,''),'\s+',' ','g')),'');
 if n is not null and length(n)>280 then return json_build_object('ok',false,'why','Keep the note under 280 characters.'); end if;
 if n ~* '(https?://|www\.|\.(com|in|net|org|io)\b|@[a-z0-9-]+\.|\d[\d\s-]{8,}\d)' then return json_build_object('ok',false,'why','Notes cannot include links, emails or phone numbers.'); end if;
 if n is null and cardinality(t)=0 then return json_build_object('ok',false,'why','Pick at least one condition or write a short note.'); end if;
 if walked is not null and (walked>current_date or walked<current_date-365) then walked := null; end if;
 if (select count(*) from trail_reports where trail_reports.who=v_who and created_at>now()-interval '1 hour')>=5
  or (select count(*) from trail_reports where trail_reports.who=v_who and created_at>now()-interval '1 day')>=20
  or exists (select 1 from trail_reports where trail_reports.who=v_who and trail_id=tid and created_at>now()-interval '12 hours')
 then return json_build_object('ok',false,'why','Thanks, we already have your report. Try again later.'); end if;
 insert into trail_reports(trail_id,tags,note,walked_on,who) values (tid,t,n,coalesce(walked,current_date),v_who);
 return json_build_object('ok',true);
end $$;
revoke all on function api.report_trail(int,text[],text,date) from public;
grant execute on function api.report_trail(int,text[],text,date), api.trail_reports(int), api.report_tags() to web_anon;

-- moderation (run by hand): select * from trail_reports order by id desc limit 50;  update trail_reports set hidden=true where id=...;
create or replace function api.report_label(k text) returns text language sql immutable as $$
 select case k when 'trail-clear' then 'Trail clear' when 'overgrown' then 'Overgrown' when 'slippery' then 'Slippery' when 'leeches' then 'Leeches'
  when 'water-ok' then 'Water on the way' when 'water-dry' then 'Water sources dry' when 'permit-needed' then 'Permit needed'
  when 'guide-needed' then 'Guide needed' when 'crowded' then 'Crowded' when 'closed' then 'Closed' else k end $$;
