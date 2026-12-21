-- Broken trails (#150). Safe to run again; each step only touches rows that are still broken.
--
-- 1. A trail with a piece made of two identical points is invalid geometry. Drop those zero-length pieces.
-- 2. A trail that is only scraps of a long route (its corner-to-corner span is over 20 km and more than
--    3 times its mapped length) is held back as 'fragment': moved to trails_archive, nothing deleted.
--    curate.sql applies the same rule, so a rebuild keeps them out.
-- Afterwards: select refresh_site_lists(); and clear the nginx api and tile caches on the live server.

begin;

-- 1. zero-length pieces
with fixed as (
  select t.id, st_multi(st_collect(d.geom order by d.path))::geometry(MultiLineString,4326) g
  from trails t, st_dump(t.geom) d
  where exists (select 1 from st_dump(t.geom) z where st_length(z.geom) = 0)
    and st_length(d.geom) > 0
  group by t.id)
update trails t set geom = f.g from fixed f where f.id = t.id;

update trails_major m set geom = st_simplify(t.geom, 0.0008)::geometry(MultiLineString,4326)
from trails t where t.id = m.id and not st_isvalid(m.geom);

-- 2. fragment-only routes
create temp table _frag on commit drop as
select id from trails
where length_km > 0
  and st_distance(st_point(st_xmin(geom), st_ymin(geom))::geography, st_point(st_xmax(geom), st_ymax(geom))::geography) / 1000
      > greatest(20, 3 * length_km);

insert into trails_archive select t.*, 'fragment', now() from trails t join _frag using (id)
on conflict do nothing;
update trail_curation c set verdict = 'fragment' from _frag f where f.id = c.id;
delete from trails_major m using _frag f where f.id = m.id;
delete from trails t using _frag f where f.id = t.id;

commit;

analyze trails; analyze trails_major;
select 'invalid left', count(*) from trails where not st_isvalid(geom);
select 'fragments archived', count(*) from trails_archive where archived_reason = 'fragment';
