-- Curation: the site lists good spots, not every mapped path.
-- Step 1 (this file): classify every trail into public.trail_curation. Reads trails, changes nothing in it.
-- Step 2 (curate_apply.sql): move everything not kept into public.trails_archive (nothing is deleted).
-- Re-run both after every import. Needs public.urban_areas (Natural Earth 10m urban areas, public domain).

create table if not exists public.trails_archive (like public.trails including defaults, archived_reason text, archived_at timestamptz default now());

drop table if exists public.trail_curation;
create table public.trail_curation as
with base as (
  select t.id, t.country, t.collection, t.kind, t.length_km, coalesce(t.gain_m,0) gain, t.max_ele, t.min_ele,
         t.nearest_town_km, t.viewpoint_count, t.water_count, t.camp_count, t.name, t.geom,
         -- corner-to-corner span; far more than the mapped length means only scraps of a long route exist (#150)
         st_distance(st_point(st_xmin(t.geom), st_ymin(t.geom))::geography, st_point(st_xmax(t.geom), st_ymax(t.geom))::geography) / 1000 span_km,
         (t.name is null or t.name ~* '^(path|forest track|track|trail|footpath|unnamed|service|route|camino|sendero)( (near|to|in|from|a)\M.*)?$'
            or t.name ~* '^(unnamed|service|access|track|path|road)\M' or t.name ~* '^((\w+ ){0,3}(hiking|foot|walking) route|by ?pass)$' or t.name ~ '^[0-9 ./#~-]+( [Tt]rack)?$' or t.name ~* '^((wanderweg|av weg|weg)( nr\.?)? ?[0-9]+ ?[a-z]?|(national )?forest (development |service )?(road|route)\M.*|(fs|fr|nf|nfd|nfsr|fsr)[ -]?[0-9].*|(jeep|winter|quad|tractor|foot|nature|atv|snowmobile|ohv|horse|bike|hiking|ski) trail|trail #?[0-9]+ ?[a-z]?|indian route [0-9]+.*|rblp)$' or t.name ~* '^(untested|possible path|fixme.*|dig|>?adiexodo|camino sin salida|carrera [0-9a-z -]+|carreador .*)$' or t.name ~* '\(unnamed\)'
            or t.name ~* '^(forest trail|offbeat path|hiking path|foot ?path|mountain path|small hike|hike|trek|walk) near\M') generic,
         (t.name ~* '\m(road|rd|street|st|avenue|ave|lane|highway|hwy|drive|access|break|marg|galli|calle|carrera|avenida|rua|ruta)\M\.?( (east|west|north|south))?$' or t.name ~* '(strasse|straße|gasse|allee)$' or t.name ~* '^(rue|avenue|rua|calle|avenida) ') roadish,
         (t.name ~* '\m(trail|track|walk|walking|trek|trekking|hike|hiking|path|circuit|loop|way|route|falls|peak|summit|lookout|sendero|camino|senda)\M') walkword,
         (t.name ~* '^(path|forest track|track|trail) to ') to_dest,
         (t.name ~* '\m(peak|summit|ri|pass|viewpoint|falls|waterfall|glacier|volcano|ridge|base camp)\M') peak_dest,
         (t.name ~* '\m(bike|biking|cycle|cycling|cycleway|mtb|bicycle|moto|drive|driveway|service road|access road|4wd|jeep|atv|ohv|orv|snowmobile|quad|tractor|motorcycle|4x4|management (track|trail|road)|fence ?line)\M') notwalk,
         p.kind pkind, p.protect_class pclass, p.name pname
  from trails t left join lateral (select kind, protect_class, name from parks p where p.name = t.park_name and p.country = t.country
                                   order by (p.kind in ('national_park','wildlife_sanctuary','tiger_reserve')) desc, area_km2 desc nulls last limit 1) p on true),
u as (  -- share of the line that runs through a built-up area
  select b.id, sum(st_length(st_intersection(b.geom, a.geom))) / nullif(max(st_length(b.geom)),0) frac
  from base b join urban_areas a on st_intersects(a.geom, b.geom) group by b.id),
d as (  -- a real destination on the line: peak, falls, viewpoint, pass, fort, cave, hut, hot spring
  select b.id, count(*) n from base b join places pl on st_dwithin(pl.geom, b.geom, 0.0025)
  where (b.generic or b.kind = 'forest track') and pl.kind in ('peak','peak / hike','viewpoint','pass','waterfall','cave','fort','castle','ruins','alpine_hut','wilderness_hut','hot_spring','volcano','saddle')
    and pl.name is not null and pl.name !~* '^unnamed' group by b.id),
f as (
  select b.*, coalesce(u.frac,0) urban_frac, coalesce(d.n,0) dest,
    (b.pkind in ('national_park','wildlife_sanctuary','tiger_reserve') or b.pclass in ('1a','1b','1','2')) strict_park,
    (b.country in ('India','Sri Lanka')
      or (b.country = 'Nepal' and coalesce(b.max_ele,0) < 1200)
      or (b.country in ('Tanzania','Kenya','Uganda','Rwanda','South Africa','Namibia','Ethiopia','Malawi') and b.kind = 'forest track')) closed_country
  from base b left join u using (id) left join d using (id)),
q as (
  select f.*,
    -- terrain quality for unnamed lines: where it goes, how much it climbs, whether it is a footpath or a vehicle track
    least(greatest(dest, case when peak_dest then 1 else 0 end), 2)*2.5 + (case when to_dest then 1 else 0 end)
    + least(gain,1500)/300.0
    + (case when kind <> 'forest track' then 2 else 0 end)
    + least(coalesce(viewpoint_count,0),2) + least(coalesce(camp_count,0),1)*0.5
    + (case when pname is not null then 1 else 0 end)
    + (case when coalesce(nearest_town_km,9) < 1 then -1 else 0 end)
    + (case when length_km > 40 then -2 else 0 end) qual
  from f)
select id, country, collection, generic, qual::real qual,
  case
    when length_km > 0 and span_km > greatest(20, 3 * length_km) then 'fragment'
    -- coarse city outlines also cover hills on the edge of town, so a climb keeps a line out of the city bucket
    when urban_frac >= 0.5 and gain < 150 and (generic or urban_frac >= 0.8) then 'city'
    when notwalk then 'notwalk'
    when generic and strict_park and closed_country then 'reserve'
    when not generic and roadish and kind <> 'osm hiking route' then 'road'
    when not generic and length_km < 0.3 then 'stub'
    when not generic and kind = 'forest track' and not walkword and not (dest > 0 and gain >= 300) then 'track'
    when not generic then 'keep'
    when (length_km < 2 and not (length_km >= 1.0 and gain >= 300 and (dest > 0 or peak_dest or coalesce(viewpoint_count,0) > 0) and kind <> 'forest track')) or length_km > 60 then 'generic'
    when kind = 'forest track' and not (dest > 0 and gain >= 300) then 'generic'
    when kind <> 'forest track' and not (dest > 0 or peak_dest or gain >= 400) then 'generic'
    else 'candidate' end verdict,
  strict_park, pname
from q;
alter table public.trail_curation add primary key (id);

-- "a little bit unnamed": of the unnamed lines that pass the terrain test, keep the best few per region
analyze public.trail_curation;
with n as (select collection, count(*) named_n from trail_curation where verdict = 'keep' group by 1),
r as (select c.id, row_number() over (partition by c.collection order by c.qual desc, c.id) rn, coalesce(n.named_n,0) named_n
      from trail_curation c left join n on n.collection is not distinct from c.collection where c.verdict = 'candidate')
update trail_curation c set verdict = case when r.rn <= greatest(25, least(400, r.named_n / 2)) and c.qual >= 6 then 'keep_unnamed' else 'generic' end
from r where r.id = c.id;

-- How to actually visit a protected area. Every url here was fetched and answered on 2026-12-19.
-- Lookup order: a named park, then the state/region, then the country. No link is better than an unchecked one.
create table if not exists public.park_access (country text not null, collection text, park_like text, mode text not null, note text not null, url text, url_label text, self_ok boolean not null default false);
alter table public.park_access add column if not exists self_ok boolean not null default false;
truncate public.park_access;
insert into public.park_access (country, collection, park_like, mode, note, url, url_label) values
 ('India',null,'%bandipur%','Jeep and bus safari','You cannot walk in on your own. The forest department runs jeep and bus safaris from the reception centre, and the tracks inside are for those vehicles only.','https://bandipurtr.in/','Bandipur Tiger Reserve safari booking'),
 ('India',null,'%nagar%hole%','Jeep, bus and boat safari','You cannot walk in on your own. Entry is by forest department safari; the tracks inside are for those vehicles only.','https://www.nagaraholetigerreserve.com/','Nagarahole Tiger Reserve booking'),
 ('India',null,'%periyar%','Guided nature walk, bamboo rafting, boat','Apart from the Sabarimala pilgrim routes in season, walking is only with the reserve''s own guides, on programmes such as the nature walk, border hiking and bamboo rafting. Book ahead; numbers are capped.','https://www.periyartigerreserve.org/','Periyar Tiger Reserve tickets'),
 ('India',null,'%mudumalai%','Jeep and bus safari','You cannot walk in on your own. Entry is by forest department safari from Theppakadu.','https://mudumalaitigerreserve.tn.gov.in/','Mudumalai Tiger Reserve booking'),
 ('India',null,'%tadoba%','Jeep safari','You cannot walk in on your own. Entry is by booked jeep or canter safari through the reserve gates.','https://mytadoba.mahaforest.gov.in/','Tadoba-Andhari Tiger Reserve booking'),
 ('India','Karnataka',null,'Booked trek with a forest guide, or safari','Karnataka forests are closed to walkers without a booking. Treks that are open run with a forest department guide and a daily cap; everything else inside is safari only.','https://aranyavihaara.karnataka.gov.in/','Aranya Vihaara, Karnataka Forest Department trek booking'),
 ('India','Tamil Nadu',null,'Booked trek with a forest guide, or safari','Walking inside Tamil Nadu reserves is only on the forest department''s guided treks; everything else inside is safari only.','https://www.trektamilnadu.com/','Trek Tamil Nadu, forest department trek booking'),
 ('India','Madhya Pradesh',null,'Jeep safari','You cannot walk in on your own. Entry to the core zones is by booked jeep safari with a registered guide.','https://forest.mponline.gov.in/','Madhya Pradesh Forest Department booking'),
 ('India','Rajasthan',null,'Jeep and canter safari','You cannot walk in on your own. Entry is by booked jeep or canter safari.','https://obms-tourist.rajasthan.gov.in/','Rajasthan official booking portal'),
 ('India',null,null,'Safari or forest department guide','Sanctuaries, national parks and tiger reserves in India are not open to walk in on your own. Entry is by forest department safari or with a registered guide and a permit from the range office.',null,null),
 ('Sri Lanka',null,null,'Jeep safari','National parks in Sri Lanka are entered by jeep with a Department of Wildlife Conservation tracker; walking in on your own is not allowed.','https://www.dwc.gov.lk/','Department of Wildlife Conservation'),
 ('Nepal',null,'%chitwan%','Jeep safari, or a walk with licensed nature guides','You may not go in on your own. Jungle walks need licensed nature guides, and the tracks inside are for park jeeps.','https://dnpwc.gov.np/','Department of National Parks and Wildlife Conservation'),
 ('Nepal',null,'%bardi%a%','Jeep safari, or a walk with licensed nature guides','You may not go in on your own. Jungle walks need licensed nature guides, and the tracks inside are for park jeeps.','https://dnpwc.gov.np/','Department of National Parks and Wildlife Conservation'),
 ('Nepal',null,null,'Entry permit','Every national park in Nepal needs an entry permit, bought at the park gate or in Kathmandu before you start.','https://dnpwc.gov.np/','Department of National Parks and Wildlife Conservation'),
 ('Tanzania',null,null,'Game drive, or walking with an armed ranger','Vehicle tracks inside Tanzania''s national parks are for game drives. Walking is only on set routes with a park ranger, and park fees apply.','https://www.tanzaniaparks.go.tz/','Tanzania National Parks'),
 ('Tanzania',null,'%kilimanjaro%','Guided climb with a licensed operator','You cannot climb on your own. Every route needs a registered guide, and park fees are paid through a licensed operator.','https://www.tanzaniaparks.go.tz/','Tanzania National Parks'),
 ('Namibia',null,null,'Self-drive or guided game drive','Tracks inside Namibia''s national parks are for vehicles. Walking is limited to marked trails and guided hikes that need a booking.','https://www.nwr.com.na/','Namibia Wildlife Resorts'),
 ('Ethiopia',null,null,'Scout and park permit','Ethiopia''s national parks need an entry permit, and trekking is with an official scout arranged at park headquarters.','https://ewca.gov.et/','Ethiopian Wildlife Conservation Authority'),
 ('Kenya',null,null,'Game drive, or walking with a ranger','Vehicle tracks inside Kenya''s national parks are for game drives. Walking is only where the park allows it, usually with a Kenya Wildlife Service ranger, and park fees apply.',null,null),
 ('Uganda',null,null,'Game drive, or guided walk','Tracks inside Uganda''s national parks are for game drives. Walks and treks run with Uganda Wildlife Authority guides and need a permit.',null,null),
 ('Rwanda',null,null,'Guided trek with a permit','All walking inside Rwanda''s national parks is with park guides on a booked permit.',null,null),
 ('South Africa',null,null,'Self-drive, or guided walk','Roads inside the big game parks are for vehicles and you must stay in the car. Walking is on guided bush walks or on marked trails in parks without dangerous game.',null,null),
 ('Malawi',null,null,'Game drive, or walk with a scout','Tracks inside Malawi''s game parks are for vehicles. Walking is with an armed scout arranged at the gate.',null,null);
update public.park_access set self_ok = true where (park_like is null or park_like = '%kilimanjaro%') and country in ('Nepal','Tanzania','Namibia','Ethiopia','Kenya','Uganda','South Africa','Malawi');
create table if not exists public.park_held (park_name text, country text, n int, primary key (park_name, country));
grant select on public.park_access, public.trails_archive, public.park_held to web_anon;

create or replace function api.park_access(pname text, pcountry text) returns json language sql stable as $$
 select case when p.name is null then null else json_build_object(
   'park', p.name, 'kind', p.kind,
   'strict', (p.kind in ('national_park','wildlife_sanctuary','tiger_reserve') or p.protect_class in ('1a','1b','1','2')),
   'mode', a.mode, 'note', a.note, 'url', coalesce(a.url, p.website), 'url_label', case when a.url is not null then a.url_label when p.website is not null then p.name||' website' end,
   'self_ok', coalesce(a.self_ok, true),
   'held_back', coalesce((select h.n from park_held h where h.park_name = p.name and h.country = p.country),0)) end
 from (select 1) one
 left join lateral (select * from parks where name = pname and country = pcountry
                    order by (kind in ('national_park','wildlife_sanctuary','tiger_reserve')) desc, area_km2 desc nulls last limit 1) p on true
 left join lateral (select * from park_access a where a.country = p.country
                      and (p.kind in ('national_park','wildlife_sanctuary','tiger_reserve') or p.protect_class in ('1a','1b','1','2'))
                      and (a.park_like is null or p.name ilike a.park_like) and (a.collection is null or a.collection = p.collection)
                    order by (a.park_like is not null) desc, (a.collection is not null) desc limit 1) a on true $$;
grant execute on function api.park_access(text, text) to web_anon;
