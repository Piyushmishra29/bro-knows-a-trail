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
