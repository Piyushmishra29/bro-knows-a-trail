-- Level-of-detail trail tiles. The further out the map is, the fewer and coarser the lines:
-- a country-zoom tile carried every named trail at full detail (up to 800 KB); now it carries
-- only what can be seen at that zoom. Served by pg_tileserv as function layers.
--   /tiles/public.trails_lo/{z}/{x}/{y}.pbf   zooms 3-8, MVT layer "public.trails_major"
--   /tiles/public.trails_hi/{z}/{x}/{y}.pbf   zooms 9-14, MVT layer "public.trails"
create or replace function public.trails_lo(z integer, x integer, y integer) returns bytea
language sql stable parallel safe as $$
 with b as (select st_tileenvelope(z,x,y) e, st_transform(st_tileenvelope(z,x,y,margin=>0.03),4326) e4,
                   360.0/(512*2^z)*0.6 tol,
                   case when z<=4 then 20 when z=5 then 12 when z=6 then 6 else 0 end minkm),
 q as (select t.id as fid, t.id, case when z>=7 then t.name end as name, t.difficulty, t.length_km, t.gain_m, t.named, t.collection,
          st_asmvtgeom(st_transform(st_simplify(t.geom,b.tol),3857),b.e,4096,64,true) geom
        from trails_major t, b
       where t.geom && b.e4 and (t.length_km>=b.minkm or (t.named and t.length_km>=b.minkm/2.0)))
 select coalesce(st_asmvt(q,'public.trails_major',4096,'geom','fid'),''::bytea) from q where geom is not null $$;

create or replace function public.trails_hi(z integer, x integer, y integer) returns bytea
language sql stable parallel safe as $$
 with b as (select st_tileenvelope(z,x,y) e, st_transform(st_tileenvelope(z,x,y,margin=>0.03),4326) e4,
                   case when z>=14 then 0 else 360.0/(512*2^z)*0.5 end tol,
                   case when z<=9 then 0.5 when z=10 then 0.25 else 0 end minkm),
 q as (select t.id as fid, t.id, t.name, t.difficulty, t.length_km, t.gain_m, t.named, t.collection,
          st_asmvtgeom(st_transform(case when b.tol>0 then st_simplify(t.geom,b.tol) else t.geom end,3857),b.e,4096,64,true) geom
        from trails t, b
       where t.geom && b.e4 and (t.length_km>=b.minkm or t.named))
 select coalesce(st_asmvt(q,'public.trails',4096,'geom','fid'),''::bytea) from q where geom is not null $$;
comment on function public.trails_lo is 'Zoomed-out trail tiles, thinned and simplified by zoom';
comment on function public.trails_hi is 'Close-up trail tiles, simplified by zoom';
