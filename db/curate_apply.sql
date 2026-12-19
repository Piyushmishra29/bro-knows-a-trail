-- Curation step 2, second half. Run through curate_apply.sh, after curate.sql.
-- Trails that are not kept move to public.trails_archive with the reason. Nothing is deleted for good:
--   insert into trails select <trails columns> from trails_archive where id = ...;  brings one back.
-- Afterwards re-run api.sql (scores, trails_major), then refresh site_stats and site_tech.
-- (the move itself is done in small batches by curate_apply.sh, which then runs this file)
-- recount in one pass, in its own short transaction so other writers to parks are not held up
create temp table _pc as select park_name, country, count(*) n from public.trails where park_name is not null group by 1, 2;
update public.parks p set trails_count = coalesce(c.n, 0) from (select p2.id, c.n from public.parks p2 left join _pc c on c.park_name = p2.name and c.country = p2.country) c
 where c.id = p.id and p.trails_count is distinct from coalesce(c.n, 0);
begin;

-- City parks and lakes become Park spots (public.city_parks_src is built by city_parks.py; Wikidata, CC0).
-- Skipped when that table has not been loaded yet; safe to run again later.
do $do$ begin if to_regclass('public.city_parks_src') is not null then
insert into public.places (name, description, kind, country, collection, region, geom, wiki_title, wiki_url, best_months, best_time_note, climate_monthly)
select s.name,
       case when s.kind = 'lake' then 'Lake in the city, with a walk around it. An easy outing, not a trek.' else 'City park. An easy outing, not a trek.' end,
       'park', s.country, n.collection, n.region, s.geom, s.wiki_title, s.wiki_url, n.best_months, n.best_time_note, n.climate_monthly
from public.city_parks_src s
cross join lateral (select collection, region, best_months, best_time_note, climate_monthly from public.places p
                    where p.country = s.country and p.kind <> 'park' order by p.geom <-> s.geom limit 1) n
where exists (select 1 from public.urban_areas u where st_intersects(u.geom, s.geom))
  and not exists (select 1 from public.places p where p.kind = 'park' and st_dwithin(p.geom, s.geom, 0.003));
end if; end $do$;
commit;
-- small per-park count of held-back reserve tracks, so the live server does not need the archive rows
truncate public.park_held;
insert into public.park_held select park_name, country, count(*) from public.trails_archive where archived_reason='reserve' and park_name is not null group by 1,2;
analyze public.trails; analyze public.places; analyze public.trails_archive;
select archived_reason, count(*) from public.trails_archive group by 1 order by 2 desc;
select count(*) trails_left from public.trails;
select count(*) park_spots from public.places where kind = 'park';
