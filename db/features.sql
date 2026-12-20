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
