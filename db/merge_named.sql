begin;
-- A named route often arrives as many short pieces (one per OpenStreetMap way). Join pieces that share a name and
-- region and touch each other (within about 60 m) into one trail, so "Manaslu Circuit" is one route, not seventy.
create temp table mg as
 select id, name, collection, st_clusterdbscan(geom, 0.0006, 1) over (partition by name, collection) cl
 from trails where coalesce(name,'') <> '' and name !~* '^(trail to |path near |unnamed)' and name !~* '^(forest|foot|hiking|walking|jungle|village)? ?(path|trail|track|footpath|road|route)$';
create temp table mgk as select name, collection, cl, min(id) keep, count(*) n from mg group by 1,2,3 having count(*) > 1;
create temp table mgg as
 select k.keep, st_multi(st_linemerge(st_collect(d.geom))) geom, sum(distinct t.length_km + t.id * 1e-9) km,
        (array_agg(t.description order by length(coalesce(t.description,'')) desc))[1] description,
        (array_agg(t.kind order by (t.kind = 'osm footpath'), t.length_km desc))[1] kind
 from mgk k join mg m using (name, collection, cl) join trails t on t.id = m.id, lateral st_dump(t.geom) d group by 1;
update mgg set km = round((st_length(geom::geography) / 1000)::numeric, 2);
do $$ begin if exists (select 1 from mgg where geom is null or st_isempty(geom) or geometrytype(geom) <> 'MULTILINESTRING') then raise exception 'merge produced an empty or non-line route, nothing changed'; end if; end $$;
do $$ begin if to_regclass('photos') is not null then
 update photos p set ref_id = k.keep from mg m join mgk k using (name, collection, cl) where p.kind = 't' and p.ref_id = m.id and m.id <> k.keep;
end if; end $$;
update trails t set geom = g.geom, length_km = g.km, description = g.description, kind = g.kind from mgg g where t.id = g.keep;
delete from trails t using mg m join mgk k using (name, collection, cl) where t.id = m.id and m.id <> k.keep;
select count(*) merged_routes, sum(n) pieces_before from mgk;
commit;
