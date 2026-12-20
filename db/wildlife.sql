-- Wildlife API functions served by PostgREST (schema "api", role web_anon).
do $$ begin
  if not exists (select from pg_roles where rolname='web_anon') then create role web_anon nologin; end if;
end $$;

grant select on public.parks to web_anon;
grant select on public.places to web_anon;
grant select on public.trails to web_anon;
grant select on public.park_species to web_anon;
grant select on public.wildlife_regions to web_anon;
grant select on public.region_species to web_anon;
grant select on public.species_catalog to web_anon;
grant select on public.species_conservation to web_anon;
grant select on public.species_audio to web_anon;
grant select on public.protected_designations to web_anon;
grant select on public.species_names to web_anon;
grant select on public.research_papers to web_anon;
grant select on public.species_papers to web_anon;
grant select on public.park_papers to web_anon;

drop materialized view if exists public.wildlife_stats_mv;
create materialized view public.wildlife_stats_mv as
  with grp_cat as (
    select
      taxon_group,
      count(*) as cnt,
      count(*) filter (where coalesce(total_obs,0) > 0) as obs_cnt,
      count(*) filter (where coalesce(total_obs,0) = 0) as unobs_cnt
    from species_catalog
    group by taxon_group
  ),
  cat_totals as (
    select
      count(*) as unique_species,
      count(*) filter (where coalesce(total_obs,0) > 0) as observed_species,
      count(*) filter (where coalesce(total_obs,0) = 0) as unobserved_species,
      count(*) filter (where local_photo is not null) as webp_photos,
      count(*) filter (where coalesce(local_photo, orig_photo_url) is not null) as photos_total,
      count(*) filter (where pop_estimate is not null) as species_with_population,
      count(*) filter (where mass_g is not null or length_cm is not null or habitat is not null or diet is not null or reproduction is not null or growth_form is not null) as species_with_traits
    from species_catalog
  ),
  cons_totals as (
    select
      count(*) filter (where cites_appendix is not null) as species_cites,
      count(*) filter (where danger_flag is not null) as species_danger,
      count(*) filter (where danger_flag = 'Venomous') as species_venomous,
      count(*) filter (where is_invasive) as species_invasive
    from species_conservation
  ),
  aud_totals as (
    select
      count(*) as audio_recordings,
      count(distinct taxon_id) as species_with_audio
    from species_audio
  ),
  nm_totals as (
    select
      count(*) as multilang_names,
      count(distinct lang) as multilang_languages
    from species_names
  ),
  des_totals as (
    select
      count(*) filter (where source = 'ramsar') as ramsar_sites,
      count(*) filter (where source = 'unesco_wh') as unesco_wh_sites,
      count(*) filter (where source = 'unesco_mab') as unesco_mab_sites
    from protected_designations
  ),
  rp_totals as (
    select
      count(*) as research_papers,
      count(*) filter (where is_oa) as oa_papers,
      (select count(distinct taxon_id) from public.species_papers) as species_with_papers,
      (select count(distinct park_id) from public.park_papers) as parks_with_papers
    from public.research_papers
  ),
  pk_totals as (
    select
      count(*) as parks,
      coalesce(round(sum(area_km2)::numeric),0) as km2,
      count(distinct country) as countries,
      count(*) filter (where kind='tiger_reserve') as tiger_reserves,
      count(*) filter (where kind='national_park') as national_parks,
      count(*) filter (where kind='wildlife_sanctuary') as sanctuaries,
      count(*) filter (where kind='conservation_area') as conservation_areas,
      count(*) filter (where kind in ('reserve_forest','forest','protected_area')) as reserve_forests,
      count(*) filter (where coalesce(species_count,0) > 0) as parks_with_species
    from parks
  ),
  reg_totals as (
    select
      count(*) as regions,
      coalesce(sum(animals_count),0) as "Animals",
      coalesce(sum(bats_count),0) as "Bats",
      coalesce(sum(birds_count),0) as "Birds",
      coalesce(sum(insects_count),0) as "Insects",
      coalesce(sum(reptiles_count),0) as "Reptiles",
      coalesce(sum(amphibians_count),0) as "Amphibians",
      coalesce(sum(arachnids_count),0) as "Arachnids",
      coalesce(sum(fish_count),0) as "Fish",
      coalesce(sum(mollusks_count),0) as "Mollusks",
      coalesce(sum(crustaceans_count),0) as "Crustaceans",
      coalesce(sum(invertebrates_count),0) as "Invertebrates",
      coalesce(sum(fungi_count),0) as "Fungi",
      coalesce(sum(flora_count),0) as "Flora",
      coalesce(sum(microbes_algae_count),0) as "Microbes & Algae"
    from wildlife_regions
  )
  select json_build_object(
    'parks', pk.parks,
    'km2', pk.km2,
    'countries', pk.countries,
    'tiger_reserves', pk.tiger_reserves,
    'national_parks', pk.national_parks,
    'sanctuaries', pk.sanctuaries,
    'conservation_areas', pk.conservation_areas,
    'reserve_forests', pk.reserve_forests,
    'parks_with_species', pk.parks_with_species,
    'park_species_rows', (select count(*) from park_species),
    'region_species_rows', (select count(*) from region_species),
    'unique_species', ct.unique_species,
    'observed_species', ct.observed_species,
    'unobserved_species', ct.unobserved_species,
    'webp_photos', ct.webp_photos,
    'photos_total', ct.photos_total,
    'species_with_population', ct.species_with_population,
    'species_with_traits', ct.species_with_traits,
    'species_cites', co.species_cites,
    'species_danger', co.species_danger,
    'species_venomous', co.species_venomous,
    'species_invasive', co.species_invasive,
    'audio_recordings', au.audio_recordings,
    'species_with_audio', au.species_with_audio,
    'multilang_names', nm.multilang_names,
    'multilang_languages', nm.multilang_languages,
    'ramsar_sites', ds.ramsar_sites,
    'unesco_wh_sites', ds.unesco_wh_sites,
    'unesco_mab_sites', ds.unesco_mab_sites,
    'research_papers', rp.research_papers,
    'oa_papers', rp.oa_papers,
    'species_with_papers', rp.species_with_papers,
    'parks_with_papers', rp.parks_with_papers,
    'catalog_by_group', json_build_object(
      'Animals', coalesce((select cnt from grp_cat where taxon_group='Animals'), 0),
      'Bats', coalesce((select cnt from grp_cat where taxon_group='Bats'), 0),
      'Birds', coalesce((select cnt from grp_cat where taxon_group='Birds'), 0),
      'Insects', coalesce((select cnt from grp_cat where taxon_group='Insects'), 0),
      'Reptiles', coalesce((select cnt from grp_cat where taxon_group='Reptiles'), 0),
      'Amphibians', coalesce((select cnt from grp_cat where taxon_group='Amphibians'), 0),
      'Arachnids', coalesce((select cnt from grp_cat where taxon_group='Arachnids'), 0),
      'Fish', coalesce((select cnt from grp_cat where taxon_group='Fish'), 0),
      'Mollusks', coalesce((select cnt from grp_cat where taxon_group='Mollusks'), 0),
      'Crustaceans', coalesce((select cnt from grp_cat where taxon_group='Crustaceans'), 0),
      'Invertebrates', coalesce((select cnt from grp_cat where taxon_group='Invertebrates'), 0),
      'Fungi', coalesce((select cnt from grp_cat where taxon_group='Fungi'), 0),
      'Flora', coalesce((select cnt from grp_cat where taxon_group='Flora'), 0),
      'Microbes & Algae', coalesce((select cnt from grp_cat where taxon_group='Microbes & Algae'), 0)
    ),
    'observed_by_group', json_build_object(
      'Animals', coalesce((select obs_cnt from grp_cat where taxon_group='Animals'), 0),
      'Bats', coalesce((select obs_cnt from grp_cat where taxon_group='Bats'), 0),
      'Birds', coalesce((select obs_cnt from grp_cat where taxon_group='Birds'), 0),
      'Insects', coalesce((select obs_cnt from grp_cat where taxon_group='Insects'), 0),
      'Reptiles', coalesce((select obs_cnt from grp_cat where taxon_group='Reptiles'), 0),
      'Amphibians', coalesce((select obs_cnt from grp_cat where taxon_group='Amphibians'), 0),
      'Arachnids', coalesce((select obs_cnt from grp_cat where taxon_group='Arachnids'), 0),
      'Fish', coalesce((select obs_cnt from grp_cat where taxon_group='Fish'), 0),
      'Mollusks', coalesce((select obs_cnt from grp_cat where taxon_group='Mollusks'), 0),
      'Crustaceans', coalesce((select obs_cnt from grp_cat where taxon_group='Crustaceans'), 0),
      'Invertebrates', coalesce((select obs_cnt from grp_cat where taxon_group='Invertebrates'), 0),
      'Fungi', coalesce((select obs_cnt from grp_cat where taxon_group='Fungi'), 0),
      'Flora', coalesce((select obs_cnt from grp_cat where taxon_group='Flora'), 0),
      'Microbes & Algae', coalesce((select obs_cnt from grp_cat where taxon_group='Microbes & Algae'), 0)
    ),
    'unobserved_by_group', json_build_object(
      'Animals', coalesce((select unobs_cnt from grp_cat where taxon_group='Animals'), 0),
      'Bats', coalesce((select unobs_cnt from grp_cat where taxon_group='Bats'), 0),
      'Birds', coalesce((select unobs_cnt from grp_cat where taxon_group='Birds'), 0),
      'Insects', coalesce((select unobs_cnt from grp_cat where taxon_group='Insects'), 0),
      'Reptiles', coalesce((select unobs_cnt from grp_cat where taxon_group='Reptiles'), 0),
      'Amphibians', coalesce((select unobs_cnt from grp_cat where taxon_group='Amphibians'), 0),
      'Arachnids', coalesce((select unobs_cnt from grp_cat where taxon_group='Arachnids'), 0),
      'Fish', coalesce((select unobs_cnt from grp_cat where taxon_group='Fish'), 0),
      'Mollusks', coalesce((select unobs_cnt from grp_cat where taxon_group='Mollusks'), 0),
      'Crustaceans', coalesce((select unobs_cnt from grp_cat where taxon_group='Crustaceans'), 0),
      'Invertebrates', coalesce((select unobs_cnt from grp_cat where taxon_group='Invertebrates'), 0),
      'Fungi', coalesce((select unobs_cnt from grp_cat where taxon_group='Fungi'), 0),
      'Flora', coalesce((select unobs_cnt from grp_cat where taxon_group='Flora'), 0),
      'Microbes & Algae', coalesce((select unobs_cnt from grp_cat where taxon_group='Microbes & Algae'), 0)
    ),
    'regions', rt.regions,
    'trails_in_parks', (select count(*) from trails where park_name is not null),
    'group_totals', json_build_object(
      'Animals', rt."Animals",
      'Bats', rt."Bats",
      'Birds', rt."Birds",
      'Insects', rt."Insects",
      'Reptiles', rt."Reptiles",
      'Amphibians', rt."Amphibians",
      'Arachnids', rt."Arachnids",
      'Fish', rt."Fish",
      'Mollusks', rt."Mollusks",
      'Crustaceans', rt."Crustaceans",
      'Invertebrates', rt."Invertebrates",
      'Fungi', rt."Fungi",
      'Flora', rt."Flora",
      'Microbes & Algae', rt."Microbes & Algae"
    ),
    'by_country', coalesce((select json_agg(x order by x.km2 desc) from (
      select country, count(*) as parks, round(sum(area_km2)::numeric) as km2,
             count(*) filter (where kind='tiger_reserve') as tiger_reserves,
             count(*) filter (where kind='national_park') as national_parks
      from parks group by country
    ) x), '[]'::json),
    'flagships', coalesce((select json_agg(x order by x.parks desc) from (
      select sp as name, count(*) as parks
      from parks, unnest(flagship) as sp
      group by sp
    ) x), '[]'::json)
  ) as data
  from pk_totals pk, cat_totals ct, reg_totals rt, cons_totals co, aud_totals au, nm_totals nm, des_totals ds, rp_totals rp;

grant select on public.wildlife_stats_mv to web_anon;

create or replace function api.wildlife_stats() returns json language sql stable as $$
  select data from public.wildlife_stats_mv limit 1;
$$;

-- reserve search matches species through the catalogue, then finds their reserves by this index
create index if not exists park_species_taxon_idx on public.park_species (taxon_id);
create or replace function api.wildlife_parks(
  c text default '',
  k text default '',
  sp text default '',
  q text default '',
  sort text default 'featured',
  lim int default 60,
  off int default 0
) returns json language sql stable as $$
  with f as (
    select p.*
    from parks p
    where (
        c = '' or lower(c) = 'all'
        or (c = 'SEA' and p.country in ('Thailand','Vietnam','Laos','Cambodia','Malaysia','Philippines','Indonesia'))
        or (c = 'Asia' and p.country in ('India','Nepal','Sri Lanka','Bhutan','Thailand','Vietnam','Laos','Cambodia','Mongolia','Pakistan','Malaysia','Philippines','Indonesia','Taiwan','Kazakhstan','Kyrgyzstan','Tajikistan','South Korea','Uzbekistan','Jordan','Armenia','Azerbaijan'))
        or (c = 'Africa' and p.country in ('South Africa','Kenya','Tanzania','Uganda','Namibia','Ethiopia','Malawi','Morocco','Rwanda','Lesotho','Cape Verde','Mauritius','Seychelles','Madagascar','Canary Islands'))
        or (c = 'Europe' and p.country in ('Austria','Romania','Greece','Scotland','Portugal','Croatia','Switzerland','Iceland','Slovenia','Georgia','Slovakia','Bulgaria','Ireland','Serbia','Wales','Montenegro','Albania','Bosnia-Herzegovina','North Macedonia'))
        or (c = 'North America' and p.country in ('United States','Canada','Mexico','Greenland'))
        or (c = 'Central America' and p.country in ('Guatemala','Cuba','Costa Rica','Belize','Honduras','Nicaragua','Panama','El Salvador','Jamaica','Dominican Republic','Bahamas'))
        or (c = 'South America' and p.country in ('Brazil','Argentina','Chile','Colombia','Peru','Venezuela','Ecuador','Bolivia','Paraguay','Uruguay','Suriname','Guyana'))
        or (c = 'Oceania' and p.country in ('Australia','New Zealand','Papua New Guinea','French Polynesia','Fiji'))
        or p.country = c
      )
      and (
        k = '' or lower(k) = 'all'
        or (k = 'forest_other' and p.kind in ('reserve_forest','forest','protected_area'))
        or p.kind = k
      )
      and (
        sp = ''
        or sp = any(p.flagship)
        or p.id in (
          select ps.park_id from park_species ps
          where ps.taxon_id in (select sc.taxon_id from species_catalog sc where sc.common_name ilike '%'||sp||'%' or sc.sci_name ilike '%'||sp||'%')
        )
      )
      and (
        q = ''
        or p.name ilike '%'||q||'%'
        or coalesce(p.collection,'') ilike '%'||q||'%'
        or coalesce(p.country,'') ilike '%'||q||'%'
        or exists (select 1 from unnest(p.flagship) fs where fs ilike '%'||q||'%')
        or p.id in (select ps.park_id from park_species ps where ps.taxon_id in (select sc.taxon_id from species_catalog sc where sc.common_name ilike '%'||q||'%' or sc.sci_name ilike '%'||q||'%'))
      )
  ),
  o as (
    select * from f
    order by
      case when sort='featured' then (case when coalesce(species_count,0)>0 then 0 else 1 end) end,
      case when sort='featured' then (case kind when 'tiger_reserve' then 0 when 'national_park' then 1 when 'wildlife_sanctuary' then 2 when 'conservation_area' then 3 else 4 end) end,
      case when sort='featured' then -coalesce(species_count,0) end,
      case when sort='species' then -coalesce(species_count,0) end,
      case when sort='area' then -coalesce(area_km2,0) end,
      case when sort='trails' then -coalesce(trails_count,0) end,
      -coalesce(area_km2,0), id
    limit least(greatest(lim,1), 200) offset greatest(off,0)
  )
  select json_build_object(
    'total', (select count(*) from f),
    'km2', (select coalesce(round(sum(area_km2)::numeric),0) from f),
    'items', coalesce((select json_agg(json_build_object(
      'id', p.id,
      'name', p.name,
      'kind', p.kind,
      'country', p.country,
      'collection', p.collection,
      'area_km2', round(coalesce(p.area_km2,0)::numeric,1),
      'trails_count', coalesce(p.trails_count,0),
      'places_count', coalesce(p.places_count,0),
      'best_months', p.best_months,
      'species_count', coalesce(p.species_count,0),
      'threatened_count', coalesce(p.threatened_count,0),
      'flagship', coalesce(p.flagship, '{}'::text[]),
      'photo', p.photo_url,
      'x', round(st_x(st_centroid(st_envelope(p.geom)))::numeric,4),
      'y', round(st_y(st_centroid(st_envelope(p.geom)))::numeric,4),
      'bbox', json_build_array(
        round(st_xmin(st_envelope(p.geom))::numeric,4),
        round(st_ymin(st_envelope(p.geom))::numeric,4),
        round(st_xmax(st_envelope(p.geom))::numeric,4),
        round(st_ymax(st_envelope(p.geom))::numeric,4)
      ),
      'has_story', (p.story is not null and p.story <> '')
    )) from o p), '[]'::json)
  );
$$;

create or replace function api.wildlife_park(pid int) returns json language sql stable as $$
  select json_build_object(
    'id', p.id,
    'name', p.name,
    'kind', p.kind,
    'country', p.country,
    'collection', p.collection,
    'area_km2', round(coalesce(p.area_km2,0)::numeric,1),
    'operator', p.operator,
    'website', p.website,
    'description', p.description,
    'wiki_title', p.wiki_title,
    'wiki_url', p.wiki_url,
    'story', p.story,
    'best_months', p.best_months,
    'best_time_note', p.best_time_note,
    'climate_monthly', p.climate_monthly,
    'species_count', coalesce(p.species_count,0),
    'threatened_count', coalesce(p.threatened_count,0),
    'flagship', coalesce(p.flagship, '{}'::text[]),
    'photo_url', p.photo_url,
    'photo_attr', p.photo_attr,
    'trails_count', coalesce(p.trails_count,0),
    'places_count', coalesce(p.places_count,0),
    'x', round(st_x(st_centroid(st_envelope(p.geom)))::numeric,5),
    'y', round(st_y(st_centroid(st_envelope(p.geom)))::numeric,5),
    'bbox', json_build_array(
      round(st_xmin(st_envelope(p.geom))::numeric,4),
      round(st_ymin(st_envelope(p.geom))::numeric,4),
      round(st_xmax(st_envelope(p.geom))::numeric,4),
      round(st_ymax(st_envelope(p.geom))::numeric,4)
    ),
    'species', coalesce((
      select json_agg(json_build_object(
        'taxon_id', s.taxon_id,
        'common_name', s.common_name,
        'sci_name', s.sci_name,
        'taxon_group', s.taxon_group,
        'iucn_status', s.iucn_status,
        'obs_count', s.obs_count,
        'photo_url', s.photo_url,
        'photo_attr', s.photo_attr,
        'inat_url', s.inat_url
      ) order by (s.iucn_status in ('CR','EN','VU')) desc, s.obs_count desc)
      from park_species s where s.park_id = p.id
    ), '[]'::json),
    'trails', coalesce((
      select json_agg(json_build_object(
        'id', t.id, 'name', t.name, 'km', round(t.length_km::numeric,1),
        'gain', t.gain_m, 'difficulty', t.difficulty, 'best_months', t.best_months,
        'water_count', coalesce(t.water_count, 0),
        'permit_likely', coalesce(t.permit_likely, true),
        'avg_grade_pct', t.avg_grade_pct
      ))
      from (
        select * from trails t
        where t.park_name = p.name and t.country = p.country
        order by t.named desc, t.score desc nulls last limit 12
      ) t
    ), '[]'::json),
    'places', coalesce((
      select json_agg(json_build_object(
        'id', pl.id, 'name', pl.name, 'kind', pl.kind, 'ele', pl.ele_m
      ))
      from (
        select * from places pl
        where pl.park_name = p.name and pl.country = p.country
        order by pl.ele_m desc nulls last limit 10
      ) pl
    ), '[]'::json),
    'designations', coalesce((
      select json_agg(json_build_object(
        'source', d.source,
        'external_id', d.external_id,
        'name', d.name,
        'area_ha', d.area_ha,
        'designated_year', d.designated_year,
        'criteria', d.criteria,
        'url', d.url
      ) order by array_position(array['unesco_wh','unesco_mab','ramsar'], d.source), d.name)
      from protected_designations d where d.park_id = p.id
    ), '[]'::json),
    'papers_count', (select count(*) from public.park_papers pp where pp.park_id = p.id),
    'papers', coalesce((
      select json_agg(json_build_object(
        'id', rp.id, 'doi', rp.doi, 'title', rp.title, 'authors', rp.authors,
        'year', rp.year, 'journal', rp.journal, 'cited_by', rp.cited_by,
        'is_oa', rp.is_oa, 'oa_url', rp.oa_url, 'url', rp.url,
        'abstract', rp.abstract, 'source', rp.source, 'match_type', rp.match_type
      ))
      from (
        select r.*, pp.match_type
        from public.park_papers pp
        join public.research_papers r on r.id = pp.paper_id
        where pp.park_id = p.id
        order by (pp.match_type in ('title','direct')) desc, r.cited_by desc, r.year desc nulls last
        limit 8
      ) rp
    ), '[]'::json)
  )
  from parks p where p.id = pid;
$$;

create or replace function api.wildlife_regions() returns json language sql stable as $$
  select coalesce(json_agg(json_build_object(
    'slug', r.slug,
    'name', r.name,
    'country', r.country,
    'subtitle', r.subtitle,
    'bbox', r.bbox,
    'total_species', r.total_species,
    'animals_count', r.animals_count,
    'bats_count', r.bats_count,
    'birds_count', r.birds_count,
    'insects_count', r.insects_count,
    'reptiles_count', r.reptiles_count,
    'amphibians_count', r.amphibians_count,
    'arachnids_count', coalesce(r.arachnids_count, 0),
    'fish_count', coalesce(r.fish_count, 0),
    'mollusks_count', coalesce(r.mollusks_count, 0),
    'crustaceans_count', coalesce(r.crustaceans_count, 0),
    'invertebrates_count', coalesce(r.invertebrates_count, 0),
    'fungi_count', coalesce(r.fungi_count, 0),
    'flora_count', coalesce(r.flora_count, 0),
    'microbes_algae_count', coalesce(r.microbes_algae_count, 0)
  ) order by r.total_species desc, r.name asc
  ), '[]'::json)
  from wildlife_regions r;
$$;

drop function if exists api.wildlife_region_species(text,text,boolean,text,int);
drop function if exists api.wildlife_region_species(text,text,boolean,text,int,int);
drop function if exists api.wildlife_region_species(text,text,boolean,text,int,int,boolean,boolean);
drop function if exists api.wildlife_region_species(text,text,boolean,text,int,int,boolean,boolean,text,text,int,text);
create or replace function api.wildlife_region_species(
  reg text,
  grp text default '',
  threatened_only boolean default false,
  q text default '',
  lim int default 60,
  off int default 0,
  endemic_only boolean default false,
  nocturnal_only boolean default false,
  cz text default '',
  iucn_f text default '',
  peak_month int default -1,
  sort text default 'iucn',
  cites_only boolean default false,
  venomous_only boolean default false,
  audio_only boolean default false,
  invasive_only boolean default false
) returns json language plpgsql stable as $$
declare
  q_ids int[];
begin
  if q <> '' then
    select array_agg(distinct tid) into q_ids from (
      select taxon_id as tid from public.species_catalog where common_name ilike '%'||q||'%'
      union
      select taxon_id from public.species_catalog where sci_name ilike '%'||q||'%'
      union
      select taxon_id from public.species_catalog where family ilike '%'||q||'%'
      union
      select taxon_id from public.species_catalog where taxon_order ilike '%'||q||'%'
      union
      select taxon_id from public.species_names where vernacular_name ilike '%'||q||'%'
    ) m;
    if q_ids is null or array_length(q_ids, 1) is null then
      return json_build_object('total', 0, 'items', '[]'::json);
    end if;
  end if;

  if reg = 'all' or reg = '' then
    return (
      with f as (
        select sc.taxon_id, sc.common_name, sc.sci_name, sc.taxon_group, sc.iucn_status,
               coalesce(sc.iucn_rank, 4) as iucn_rank,
               sc.total_obs::int as obs_count,
               (sc.iucn_status in ('CR','EN','VU','NT')) as is_threatened,
               coalesce(sc.local_photo, sc.orig_photo_url) as photo_url,
               sc.photo_attr, sc.inat_url, sc.regions_count,
               sc.peak_months, sc.climate_zone, sc.family,
               sc.pop_estimate, sc.mass_g, sc.length_cm, sc.habitat, sc.diet,
               c.cites_appendix, c.danger_flag,
               coalesce(sc.venomous, c.danger_flag = 'Venomous', false) as venomous,
               coalesce(c.is_invasive, false) as is_invasive,
               exists (select 1 from public.species_audio a where a.taxon_id = sc.taxon_id) as has_audio
        from species_catalog sc
        left join public.species_conservation c on c.taxon_id = sc.taxon_id
        where coalesce(sc.total_obs, 0) > 0
          and (grp = '' or lower(grp) = 'all' or lower(sc.taxon_group) = lower(grp))
          and (not threatened_only or coalesce(sc.iucn_rank, 4) < 4)
          and (iucn_f = '' or upper(sc.iucn_status) = upper(iucn_f))
          and (cz = '' or sc.climate_zone = cz)
          and (not cites_only or c.cites_appendix is not null)
          and (not venomous_only or sc.venomous is true or c.danger_flag in ('Venomous','Poisonous'))
          and (not invasive_only or c.is_invasive is true)
          and (not audio_only or sc.taxon_id in (select a.taxon_id from public.species_audio a))
          and (peak_month < 0 or (
            sc.monthly_obs is not null
            and array_length(sc.monthly_obs, 1) = 12
            and sc.monthly_obs[peak_month + 1] > 0
            and sc.monthly_obs[peak_month + 1] >= 0.65 * greatest(
              sc.monthly_obs[1], sc.monthly_obs[2], sc.monthly_obs[3], sc.monthly_obs[4],
              sc.monthly_obs[5], sc.monthly_obs[6], sc.monthly_obs[7], sc.monthly_obs[8],
              sc.monthly_obs[9], sc.monthly_obs[10], sc.monthly_obs[11], sc.monthly_obs[12]
            )
          ))
          and (not endemic_only or coalesce(sc.regions_count, 0) = 1)
          and (not nocturnal_only or sc.taxon_group = 'Bats' or sc.activity = 'Nocturnal' or sc.common_name ~* '(owl|nightjar|loris|civet|moth|firefly|pangolin|frogmouth|gecko|krait|viper|toad|tree frog|flying squirrel|leopard cat|hyena|badger|porcupine|bat|scorpion|tarantula|huntsman|wolf spider|orbweaver|glowworm|bioluminescent)')
          and (q = '' or sc.taxon_id = any(q_ids))
      )
      select json_build_object(
        'total', (select count(*) from f),
        'items', coalesce((
          select json_agg(json_build_object(
            'taxon_id', taxon_id, 'common_name', common_name, 'sci_name', sci_name,
            'taxon_group', taxon_group, 'iucn_status', iucn_status,
            'obs_count', obs_count, 'is_threatened', is_threatened,
            'photo_url', photo_url, 'photo_attr', photo_attr, 'inat_url', inat_url,
            'regions_count', regions_count, 'peak_months', peak_months,
            'climate_zone', climate_zone, 'family', family,
            'pop_estimate', pop_estimate, 'mass_g', mass_g,
            'length_cm', length_cm, 'habitat', habitat, 'diet', diet,
            'cites_appendix', cites_appendix, 'danger_flag', danger_flag,
            'venomous', venomous, 'is_invasive', is_invasive, 'has_audio', has_audio
          ))
          from (
            select * from f
            order by
              case when sort='pop_asc' then (case when pop_estimate is not null and pop_estimate > 0 then 0 else 1 end) end,
              case when sort='pop_asc' then pop_estimate end asc,
              case when sort='pop_desc' then (case when pop_estimate is not null and pop_estimate > 0 then 0 else 1 end) end,
              case when sort='pop_desc' then -pop_estimate end,
              case when sort='obs' then -obs_count end,
              case when sort='rare' then (case when obs_count > 0 then 0 else 1 end) end,
              case when sort='rare' then obs_count end,
              case when sort='alpha' then lower(common_name) end,
              case when sort='iucn' or sort='' then iucn_rank end,
              case when sort='iucn' or sort='' then (case when photo_url is not null then 0 else 1 end) end,
              case when sort='iucn' or sort='' then -obs_count end,
              iucn_rank asc, -obs_count
            limit least(greatest(lim,1), 150) offset greatest(off,0)
          ) s
        ), '[]'::json)
      )
    );
  end if;

  return (
    with f as (
      select s.taxon_id, s.common_name, s.sci_name, s.taxon_group, s.iucn_status,
             coalesce(s.iucn_rank, 4) as iucn_rank,
             s.obs_count, s.is_threatened, s.photo_url, s.photo_attr, s.inat_url,
             coalesce(sc.regions_count, 1) as regions_count,
             sc.peak_months, sc.climate_zone, sc.family,
             sc.pop_estimate, sc.mass_g, sc.length_cm, sc.habitat, sc.diet,
             c.cites_appendix, c.danger_flag,
             coalesce(sc.venomous, c.danger_flag = 'Venomous', false) as venomous,
             coalesce(c.is_invasive, false) as is_invasive,
             exists (select 1 from public.species_audio a where a.taxon_id = s.taxon_id) as has_audio
      from region_species s
      left join species_catalog sc on sc.taxon_id = s.taxon_id
      left join public.species_conservation c on c.taxon_id = s.taxon_id
      where s.region_slug = reg
        and (grp = '' or lower(grp) = 'all' or lower(s.taxon_group) = lower(grp))
        and (not threatened_only or s.is_threatened or coalesce(s.iucn_rank, 4) < 4)
        and (iucn_f = '' or upper(s.iucn_status) = upper(iucn_f))
        and (cz = '' or sc.climate_zone = cz)
        and (not cites_only or c.cites_appendix is not null)
        and (not venomous_only or sc.venomous is true or c.danger_flag in ('Venomous','Poisonous'))
        and (not invasive_only or c.is_invasive is true)
        and (not audio_only or s.taxon_id in (select a.taxon_id from public.species_audio a))
        and (peak_month < 0 or (
          sc.monthly_obs is not null
          and array_length(sc.monthly_obs, 1) = 12
          and sc.monthly_obs[peak_month + 1] > 0
          and sc.monthly_obs[peak_month + 1] >= 0.65 * greatest(
            sc.monthly_obs[1], sc.monthly_obs[2], sc.monthly_obs[3], sc.monthly_obs[4],
            sc.monthly_obs[5], sc.monthly_obs[6], sc.monthly_obs[7], sc.monthly_obs[8],
            sc.monthly_obs[9], sc.monthly_obs[10], sc.monthly_obs[11], sc.monthly_obs[12]
          )
        ))
        and (not endemic_only or coalesce(sc.regions_count, 0) = 1)
        and (not nocturnal_only or s.taxon_group = 'Bats' or sc.activity = 'Nocturnal' or s.common_name ~* '(owl|nightjar|loris|civet|moth|firefly|pangolin|frogmouth|gecko|krait|viper|toad|tree frog|flying squirrel|leopard cat|hyena|badger|porcupine|bat|scorpion|tarantula|huntsman|wolf spider|orbweaver|glowworm|bioluminescent)')
        and (q = '' or s.taxon_id = any(q_ids))
    )
    select json_build_object(
      'total', (select count(*) from f),
      'items', coalesce((
        select json_agg(json_build_object(
          'taxon_id', taxon_id, 'common_name', common_name, 'sci_name', sci_name,
          'taxon_group', taxon_group, 'iucn_status', iucn_status,
          'obs_count', obs_count, 'is_threatened', is_threatened,
          'photo_url', photo_url, 'photo_attr', photo_attr, 'inat_url', inat_url,
          'regions_count', regions_count, 'peak_months', peak_months,
          'climate_zone', climate_zone, 'family', family,
          'pop_estimate', pop_estimate, 'mass_g', mass_g,
          'length_cm', length_cm, 'habitat', habitat, 'diet', diet,
          'cites_appendix', cites_appendix, 'danger_flag', danger_flag,
          'venomous', venomous, 'is_invasive', is_invasive, 'has_audio', has_audio
        ))
        from (
          select * from f
          order by
            case when sort='pop_asc' then (case when pop_estimate is not null and pop_estimate > 0 then 0 else 1 end) end,
            case when sort='pop_asc' then pop_estimate end asc,
            case when sort='pop_desc' then (case when pop_estimate is not null and pop_estimate > 0 then 0 else 1 end) end,
            case when sort='pop_desc' then -pop_estimate end,
            case when sort='obs' then -obs_count end,
            case when sort='rare' then (case when obs_count > 0 then 0 else 1 end) end,
            case when sort='rare' then obs_count end,
            case when sort='alpha' then lower(common_name) end,
            case when sort='iucn' or sort='' then iucn_rank end,
            case when sort='iucn' or sort='' then (case when photo_url is not null then 0 else 1 end) end,
            case when sort='iucn' or sort='' then -obs_count end,
            iucn_rank asc, -obs_count
          limit least(greatest(lim,1), 150) offset greatest(off,0)
        ) s
      ), '[]'::json)
    )
  );
end $$;

create or replace function api.wildlife_unobserved_species(
  grp text default '',
  iucn_f text default '',
  q text default '',
  lim int default 48,
  off int default 0
) returns json language sql stable as $$
  with f as (
    select taxon_id, common_name, sci_name, taxon_group,
           kingdom, phylum, taxon_class, taxon_order, family,
           iucn_status, habitat, diet, mass_g, length_cm, pop_estimate, inat_url
    from species_catalog
    where coalesce(total_obs, 0) = 0
      and (grp = '' or lower(grp) = 'all' or lower(taxon_group) = lower(grp))
      and (iucn_f = '' or upper(iucn_status) = upper(iucn_f))
      and (q = '' or common_name ilike '%'||q||'%' or sci_name ilike '%'||q||'%' or family ilike '%'||q||'%' or taxon_order ilike '%'||q||'%')
  )
  select json_build_object(
    'total', (select count(*) from f),
    'items', coalesce((
      select json_agg(json_build_object(
        'taxon_id', taxon_id, 'common_name', common_name, 'sci_name', sci_name,
        'taxon_group', taxon_group, 'kingdom', kingdom, 'phylum', phylum,
        'taxon_class', taxon_class, 'taxon_order', taxon_order, 'family', family,
        'iucn_status', iucn_status, 'habitat', habitat, 'diet', diet,
        'mass_g', mass_g, 'length_cm', length_cm, 'pop_estimate', pop_estimate,
        'inat_url', inat_url
      ))
      from (
        select * from f
        order by
          (case iucn_status when 'EX' then 0 when 'EW' then 1 when 'CR' then 2 when 'EN' then 3 when 'VU' then 4 when 'NT' then 5 else 6 end),
          (common_name <> sci_name) desc,
          (pop_estimate is not null or mass_g is not null or length_cm is not null) desc,
          taxon_id asc
        limit least(greatest(lim,1), 150) offset greatest(off,0)
      ) s
    ), '[]'::json)
  );
$$;

create or replace function api.wildlife_species(tid int) returns json language sql stable as $$
  select (json_build_object(
    'taxon_id', sc.taxon_id,
    'common_name', sc.common_name,
    'sci_name', sc.sci_name,
    'taxon_group', sc.taxon_group,
    'kingdom', sc.kingdom,
    'phylum', sc.phylum,
    'taxon_class', sc.taxon_class,
    'taxon_order', sc.taxon_order,
    'family', sc.family,
    'iucn_status', sc.iucn_status,
    'photo_url', coalesce(sc.local_photo, sc.orig_photo_url),
    'photo_attr', sc.photo_attr,
    'inat_url', sc.inat_url,
    'total_obs', sc.total_obs,
    'regions_count', sc.regions_count,
    'is_endemic', (coalesce(sc.regions_count, 0) = 1),
    'monthly_obs', sc.monthly_obs,
    'peak_months', sc.peak_months,
    'climate_zone', sc.climate_zone,
    'hemisphere', sc.hemisphere,
    'lat_min', sc.lat_min,
    'lat_max', sc.lat_max,
    'lon_min', sc.lon_min,
    'lon_max', sc.lon_max,
    'pop_estimate', sc.pop_estimate,
    'pop_low', sc.pop_low,
    'pop_high', sc.pop_high,
    'pop_source', sc.pop_source,
    'biomass_tonnes', sc.biomass_tonnes,
    'mass_g', sc.mass_g,
    'length_cm', sc.length_cm,
    'lifespan_yr', sc.lifespan_yr,
    'depth_min_m', sc.depth_min_m,
    'depth_max_m', sc.depth_max_m,
    'habitat', sc.habitat,
    'diet', sc.diet,
    'activity', sc.activity,
    'migration', sc.migration,
    'vulnerability', sc.vulnerability,
    'resilience', sc.resilience,
    'reproduction', sc.reproduction,
    'growth_form', sc.growth_form,
    'venomous', sc.venomous,
    'conservation', (
      select json_build_object(
        'cites_appendix', c.cites_appendix,
        'cites_listing_date', c.cites_listing_date,
        'danger_flag', c.danger_flag,
        'danger_note', c.danger_note,
        'is_invasive', c.is_invasive,
        'invasive_countries', c.invasive_countries,
        'sources', c.sources
      )
      from public.species_conservation c where c.taxon_id = sc.taxon_id
    ),
    'audio', coalesce((
      select json_agg(json_build_object(
        'audio_url', a.audio_url,
        'source', a.source,
        'source_url', a.source_url,
        'recordist', a.recordist,
        'license', a.license,
        'country', a.country,
        'call_type', a.call_type,
        'duration_s', a.duration_s,
        'quality', a.quality
      ))
      from (
        select * from public.species_audio
        where taxon_id = sc.taxon_id
        order by array_position(array['A','B','C','D','E'], quality) asc nulls last, id asc
        limit 3
      ) a
    ), '[]'::json),
    'vernaculars', coalesce((
      select json_agg(json_build_object(
        'lang', v.lang,
        'lang_label', v.lang_label,
        'name', v.vernacular_name
      ) order by coalesce(array_position(array['hi','mr','ta','kn','ml','bn','te','gu','ne','pa','ur','es','fr','de','ja','zh-CN','zh-TW','pt','ru','ar','sw','th','id','ko','it','nl','pl','tr','vi','sv'], v.lang), 999), v.lang_label, v.lang)
      from (
        select lang, lang_label, vernacular_name
        from (
          select distinct on (lang) lang, coalesce(lang_label, upper(lang)) as lang_label, vernacular_name
          from public.species_names
          where taxon_id = sc.taxon_id and lang <> 'en'
          order by lang, length(vernacular_name) asc, vernacular_name asc
        ) d
        order by coalesce(array_position(array['hi','mr','ta','kn','ml','bn','te','gu','ne','pa','ur','es','fr','de','ja','zh-CN','zh-TW','pt','ru','ar','sw','th','id','ko','it','nl','pl','tr','vi','sv'], lang), 999), lang_label, lang
        limit 30
      ) v
    ), '[]'::json),
    'relatives', case when sc.family is null then '[]'::json else coalesce((
      select json_agg(json_build_object(
        'taxon_id', r.taxon_id,
        'common_name', r.common_name,
        'sci_name', r.sci_name,
        'taxon_group', r.taxon_group,
        'iucn_status', r.iucn_status,
        'total_obs', r.total_obs,
        'photo_url', coalesce(r.local_photo, r.orig_photo_url)
      ) order by r.total_obs desc)
      from (
        select taxon_id, common_name, sci_name, taxon_group, iucn_status, total_obs, local_photo, orig_photo_url
        from species_catalog
        where family = sc.family
          and taxon_id <> sc.taxon_id
          and coalesce(local_photo, orig_photo_url) is not null
        order by iucn_rank asc, total_obs desc
        limit 8
      ) r
    ), '[]'::json) end,
    'regions', coalesce((
      select json_agg(json_build_object(
        'slug', wr.slug,
        'name', wr.name,
        'country', wr.country,
        'obs_count', rs.obs_count,
        'bbox', wr.bbox
      ) order by rs.obs_count desc)
      from region_species rs
      join wildlife_regions wr on wr.slug = rs.region_slug
      where rs.taxon_id = sc.taxon_id
    ), '[]'::json),
    'parks', coalesce((
      select json_agg(json_build_object(
        'id', p.id,
        'name', p.name,
        'kind', p.kind,
        'country', p.country,
        'collection', p.collection,
        'obs_count', ps.obs_count,
        'best_months', p.best_months
      ) order by ps.obs_count desc)
      from (
        select park_id, obs_count from park_species
        where taxon_id = sc.taxon_id
        order by obs_count desc limit 16
      ) ps
      join parks p on p.id = ps.park_id
    ), '[]'::json)
  )::jsonb || jsonb_build_object(
    'papers_count', (select count(*) from public.species_papers sp where sp.taxon_id = sc.taxon_id),
    'papers', coalesce((
      select json_agg(json_build_object(
        'id', rp.id, 'doi', rp.doi, 'title', rp.title, 'authors', rp.authors,
        'year', rp.year, 'journal', rp.journal, 'cited_by', rp.cited_by,
        'is_oa', rp.is_oa, 'oa_url', rp.oa_url, 'url', rp.url,
        'abstract', rp.abstract, 'source', rp.source, 'match_type', rp.match_type
      ))
      from (
        select r.*, sp.match_type
        from public.species_papers sp
        join public.research_papers r on r.id = sp.paper_id
        where sp.taxon_id = sc.taxon_id
        order by (sp.match_type in ('title','direct')) desc, r.cited_by desc, r.year desc nulls last
        limit 8
      ) rp
    ), '[]'::json)
  ))::json
  from species_catalog sc where sc.taxon_id = tid;
$$;

drop materialized view if exists public.wildlife_spotlight_mv;
create materialized view public.wildlife_spotlight_mv as
  with top_pk as (
    select id, name, kind, country, area_km2, species_count, threatened_count, best_months, photo_url, flagship
    from (
      select p.*,
             row_number() over (partition by p.country order by coalesce(p.species_count,0) desc, coalesce(p.area_km2,0) desc) as crn
      from parks p
      where coalesce(p.species_count, 0) > 0 and p.photo_url is not null
    ) z
    where crn <= 2
    order by species_count desc
    limit 12
  ),
  cr_sp as (
    select taxon_id, common_name, sci_name, taxon_group, total_obs, local_photo, peak_months, climate_zone
    from (
      select sc.*,
             row_number() over (partition by sc.taxon_group order by sc.total_obs desc) as grn
      from species_catalog sc
      where sc.iucn_status = 'CR'
        and sc.local_photo is not null
        and sc.common_name <> sc.sci_name
        and sc.taxon_group in ('Animals','Birds','Fish','Reptiles','Amphibians','Invertebrates','Flora','Insects','Mollusks','Crustaceans','Fungi','Bats')
    ) z
    where grn = 1
    order by total_obs desc
    limit 12
  ),
  rarest_pop as (
    select taxon_id, common_name, sci_name, taxon_group, iucn_status, pop_estimate, pop_source, local_photo, habitat
    from (
      select sc.*,
             row_number() over (partition by coalesce(sc.family, sc.sci_name) order by sc.pop_estimate asc) as frn
      from species_catalog sc
      where sc.pop_estimate is not null
        and sc.pop_estimate > 0
        and sc.local_photo is not null
        and sc.common_name <> sc.sci_name
        and sc.iucn_status in ('CR','EN','VU')
    ) z
    where frn = 1
    order by pop_estimate asc
    limit 12
  ),
  cont as (
    select
      case
        when country in ('India','Nepal','Sri Lanka','Bhutan','Thailand','Vietnam','Laos','Cambodia','Mongolia','Pakistan','Malaysia','Philippines','Indonesia','Taiwan','Kazakhstan','Kyrgyzstan','Tajikistan','South Korea','Uzbekistan','Jordan','Armenia','Azerbaijan') then 'Asia'
        when country in ('South Africa','Kenya','Tanzania','Uganda','Namibia','Ethiopia','Malawi','Morocco','Rwanda','Lesotho','Cape Verde','Mauritius','Seychelles','Madagascar','Canary Islands') then 'Africa'
        when country in ('Austria','Romania','Greece','Scotland','Portugal','Croatia','Switzerland','Iceland','Slovenia','Georgia','Slovakia','Bulgaria','Ireland','Serbia','Wales','Montenegro','Albania','Bosnia-Herzegovina','North Macedonia') then 'Europe'
        when country in ('United States','Canada','Mexico','Greenland') then 'North America'
        when country in ('Guatemala','Cuba','Costa Rica','Belize','Honduras','Nicaragua','Panama','El Salvador','Jamaica','Dominican Republic','Bahamas') then 'Central America'
        when country in ('Brazil','Argentina','Chile','Colombia','Peru','Venezuela','Ecuador','Bolivia','Paraguay','Uruguay','Suriname','Guyana') then 'South America'
        when country in ('Australia','New Zealand','Papua New Guinea','French Polynesia','Fiji') then 'Oceania'
        else 'Other'
      end as continent,
      count(*) as parks,
      count(*) filter (where coalesce(species_count,0) > 0) as parks_with_species,
      round(coalesce(sum(area_km2),0)::numeric) as km2
    from parks
    group by 1
  )
  select json_build_object(
    'top_parks', coalesce((select json_agg(json_build_object(
      'id', id, 'name', name, 'kind', kind, 'country', country,
      'area_km2', round(coalesce(area_km2,0)::numeric),
      'species_count', species_count, 'threatened_count', coalesce(threatened_count,0),
      'best_months', best_months, 'photo', photo_url,
      'flagship', coalesce(flagship, '{}'::text[])
    ) order by species_count desc) from top_pk), '[]'::json),
    'cr_species', coalesce((select json_agg(json_build_object(
      'taxon_id', taxon_id, 'common_name', common_name, 'sci_name', sci_name,
      'taxon_group', taxon_group, 'total_obs', total_obs,
      'photo_url', local_photo, 'peak_months', peak_months, 'climate_zone', climate_zone
    ) order by total_obs desc) from cr_sp), '[]'::json),
    'rarest_by_pop', coalesce((select json_agg(json_build_object(
      'taxon_id', taxon_id, 'common_name', common_name, 'sci_name', sci_name,
      'taxon_group', taxon_group, 'iucn_status', iucn_status,
      'pop_estimate', pop_estimate, 'pop_source', pop_source,
      'photo_url', local_photo, 'habitat', habitat
    ) order by pop_estimate asc) from rarest_pop), '[]'::json),
    'continents', coalesce((select json_agg(json_build_object(
      'name', continent, 'parks', parks, 'parks_with_species', parks_with_species, 'km2', km2
    ) order by parks desc) from cont where continent <> 'Other'), '[]'::json)
  ) as data;

grant select on public.wildlife_spotlight_mv to web_anon;

create or replace function api.wildlife_spotlight() returns json language sql stable as $$
  select data from public.wildlife_spotlight_mv limit 1;
$$;

create or replace function api.wildlife_globe_index() returns json language sql stable as $$
  select coalesce(json_agg(json_build_object(
    'id', p.id,
    'n', p.name,
    'k', p.kind,
    'c', p.country,
    'a', round(coalesce(p.area_km2, 0)::numeric),
    'bm', p.best_months,
    'sp', coalesce(p.species_count, 0),
    'f', coalesce(p.flagship, '{}'::text[]),
    'x', round(st_x(st_centroid(st_envelope(p.geom)))::numeric, 3),
    'y', round(st_y(st_centroid(st_envelope(p.geom)))::numeric, 3)
  )), '[]'::json)
  from parks p;
$$;

create or replace function api.wildlife_treks(
  theme text default 'all',
  lim int default 12
) returns json language sql stable as $$
  with j as (
    select
      t.id, t.name, t.country, t.region,
      round(t.length_km::numeric, 1) as km,
      t.gain_m as gain,
      t.difficulty,
      coalesce(t.water_count, 0) as water_count,
      coalesce(t.permit_likely, true) as permit_likely,
      coalesce(t.best_months, p.best_months) as best_months,
      t.score,
      p.id as park_id, p.name as park_name, p.kind as park_kind,
      coalesce(p.flagship, '{}'::text[]) as flagship,
      coalesce(p.species_count, 0) as species_count,
      p.photo_url as photo
    from trails t
    join parks p on p.name = t.park_name and p.country = t.country
    where t.park_name is not null
      and t.named = true
      and coalesce(t.name, '') <> ''
      and (
        theme = '' or lower(theme) = 'all'
        or (theme in ('bigcats','tiger') and (
          p.flagship && array['Tiger','Lion','Leopard','Jaguar','Snow Leopard','Cougar','Cheetah','Clouded Leopard']
          or p.kind = 'tiger_reserve'
        ))
        or (theme in ('safari','elephant') and (
          p.flagship && array['Asian Elephant','African Elephant','Giraffe','White / Black Rhino','One-horned Rhino','Hippopotamus','Gaur']
        ))
        or (theme = 'bears' and (
          p.flagship && array['Grizzly / Brown Bear','Polar Bear','Sloth Bear','Giant Panda','Wolf','Dhole']
        ))
        or (theme = 'marine' and (
          p.flagship && array['Great White Shark','Whale Shark','Manta Ray','Blue Whale','Humpback Whale','Orca','Green Sea Turtle']
          or p.name ~* '(marine|reef|coastal|fjord|atoll|island)'
        ))
        or (theme in ('alpine','himalaya') and (
          t.country in ('Nepal','Bhutan','Switzerland','Austria','Iceland','Peru','Bolivia','Chile','Argentina')
          or 'Snow Leopard' = any(p.flagship)
          or 'Andean Condor' = any(p.flagship)
          or coalesce(t.gain_m, 0) >= 800
        ))
        or (theme in ('rainforest','hornbill') and (
          t.country in ('Brazil','Costa Rica','Ecuador','Colombia','Peru','Panama','Belize','Madagascar','Malaysia','Philippines','Indonesia','Thailand','Vietnam','Cambodia','Laos','Sri Lanka','Uganda','Rwanda','Papua New Guinea')
          or p.flagship && array['Great Hornbill','Harpy Eagle','Orangutan','Gorilla','Chimpanzee','Jaguar']
        ))
        or (theme = 'easy' and t.length_km <= 8 and coalesce(t.difficulty, 'Easy') = 'Easy')
      )
  ),
  dedup as (
    select distinct on (lower(name), park_id) *
    from j
    order by lower(name), park_id, score desc nulls last
  )
  select coalesce(json_agg(json_build_object(
    'id', id, 'name', name, 'country', country, 'region', region,
    'km', km, 'gain', gain, 'difficulty', difficulty,
    'water_count', water_count, 'permit_likely', permit_likely,
    'best_months', best_months, 'park_id', park_id,
    'park_name', park_name, 'park_kind', park_kind,
    'flagship', flagship, 'species_count', species_count, 'photo', photo
  )), '[]'::json)
  from (
    select * from dedup
    order by (case when coalesce(species_count,0) > 0 then 0 else 1 end),
             (case when photo is not null then 0 else 1 end),
             score desc nulls last, id
    limit least(greatest(lim, 1), 36)
  ) x;
$$;

create or replace function api.wildlife_place_search(
  q text,
  lim int default 8
) returns json language sql stable as $$
  with s as (
    select name, kind, country,
           round(st_y(st_centroid(st_envelope(geom)))::numeric, 4)::float as lat,
           round(st_x(st_centroid(st_envelope(geom)))::numeric, 4)::float as lon,
           case when lower(name) = lower(q) then 0 when lower(name) like lower(q)||'%' then 1 else 2 end as rk,
           0 as src
    from parks
    where q <> '' and name ilike '%'||q||'%'
    union all
    select name, kind, country,
           round(st_y(geom)::numeric, 4)::float as lat,
           round(st_x(geom)::numeric, 4)::float as lon,
           case when lower(name) = lower(q) then 0 when lower(name) like lower(q)||'%' then 1 else 2 end as rk,
           1 as src
    from places
    where q <> '' and name ilike '%'||q||'%'
  ),
  dedup as (
    select distinct on (lower(name), country) *
    from s
    order by lower(name), country, rk, src
  )
  select coalesce(json_agg(json_build_object(
    'name', name, 'kind', kind, 'country', country, 'lat', lat, 'lon', lon
  )), '[]'::json)
  from (
    select * from dedup order by rk, src, length(name), name
    limit least(greatest(lim, 1), 20)
  ) x;
$$;

create or replace function api.wildlife_near(
  lat double precision,
  lon double precision,
  km int default 50
) returns json language sql stable as $$
  with params as (
    select
      st_setsrid(st_makepoint(lon, lat), 4326) as pt,
      st_setsrid(st_makepoint(lon, lat), 4326)::geography as geog,
      least(greatest(km, 10), 150) as rkm
  ),
  np as (
    select
      p.id, p.name, p.kind, p.country, p.collection,
      round(coalesce(p.area_km2, 0)::numeric, 1) as area_km2,
      coalesce(p.species_count, 0) as species_count,
      p.best_months,
      coalesce(p.flagship, '{}'::text[]) as flagship,
      p.photo_url as photo,
      round((st_distance(p.geom::geography, pr.geog) / 1000.0)::numeric, 1) as dist_km,
      round(st_x(st_centroid(st_envelope(p.geom)))::numeric, 4) as x,
      round(st_y(st_centroid(st_envelope(p.geom)))::numeric, 4) as y
    from parks p, params pr
    where st_dwithin(p.geom, pr.pt, pr.rkm::double precision / 90.0)
      and st_distance(p.geom::geography, pr.geog) <= pr.rkm * 1000.0
    order by dist_km asc, p.species_count desc nulls last
    limit 10
  ),
  reg as (
    select slug, name, country, total_species, bbox
    from wildlife_regions
    order by
      (case when lon between (bbox->>0)::double precision and (bbox->>2)::double precision
             and lat between (bbox->>1)::double precision and (bbox->>3)::double precision then 0 else 1 end),
      power((((bbox->>0)::double precision + (bbox->>2)::double precision)/2.0) - lon, 2)
      + power((((bbox->>1)::double precision + (bbox->>3)::double precision)/2.0) - lat, 2)
    limit 1
  ),
  tcnt as (
    select count(*)::int as n
    from trails t, params pr
    where st_dwithin(t.geom, pr.pt, least(pr.rkm, 30)::double precision / 95.0)
      and st_distance(t.geom::geography, pr.geog) <= least(pr.rkm, 30) * 1000.0
  ),
  sp_pool as (
    select distinct on (taxon_id)
      taxon_id, common_name, sci_name, taxon_group, iucn_status, obs_count, photo_url, source, pri
    from (
      select ps.taxon_id, ps.common_name, ps.sci_name, ps.taxon_group, ps.iucn_status,
             ps.obs_count, ps.photo_url, 'park'::text as source, 0 as pri
      from park_species ps
      where ps.park_id in (select id from np)
      union all
      select rs.taxon_id, rs.common_name, rs.sci_name, rs.taxon_group, rs.iucn_status,
             rs.obs_count, rs.photo_url, 'region'::text as source, 1 as pri
      from region_species rs
      where rs.region_slug = (select slug from reg)
    ) u
    order by taxon_id, pri, obs_count desc
  ),
  sp_bal as (
    select * from (
      select *, row_number() over (partition by taxon_group order by pri, (iucn_status in ('CR','EN','VU')) desc, obs_count desc) as rn
      from sp_pool
    ) z
    where rn <= 4
    order by array_position(array['Animals','Bats','Birds','Insects','Reptiles','Amphibians','Arachnids','Fish','Mollusks','Crustaceans','Invertebrates','Fungi','Flora','Microbes & Algae'], taxon_group), rn
  )
  select json_build_object(
    'lat', round(lat::numeric, 4),
    'lon', round(lon::numeric, 4),
    'km', (select rkm from params),
    'trails_nearby', (select n from tcnt),
    'region', (select json_build_object('slug', slug, 'name', name, 'country', country, 'total_species', total_species) from reg),
    'parks', coalesce((select json_agg(json_build_object(
      'id', id, 'name', name, 'kind', kind, 'country', country, 'collection', collection,
      'area_km2', area_km2, 'species_count', species_count, 'best_months', best_months,
      'flagship', flagship, 'photo', photo, 'dist_km', dist_km, 'x', x, 'y', y
    ) order by dist_km asc) from np), '[]'::json),
    'species', coalesce((select json_agg(json_build_object(
      'taxon_id', taxon_id, 'common_name', common_name, 'sci_name', sci_name,
      'taxon_group', taxon_group, 'iucn_status', iucn_status,
      'obs_count', obs_count, 'photo_url', photo_url, 'source', source
    )) from sp_bal), '[]'::json)
  );
$$;

create or replace function api.wildlife_designations(
  src text default 'all',
  q text default '',
  lim int default 60,
  off int default 0
) returns json language sql stable as $$
  with f as (
    select d.id, d.source, d.external_id, d.name, d.country, d.region,
           d.area_ha, d.designated_year, d.lat, d.lon, d.criteria, d.url,
           d.park_id, p.name as park_name
    from public.protected_designations d
    left join public.parks p on p.id = d.park_id
    where (src = '' or lower(src) = 'all' or d.source = lower(src))
      and (q = '' or d.name ilike '%'||q||'%' or d.country ilike '%'||q||'%' or p.name ilike '%'||q||'%')
  ),
  bs as (
    select json_build_object(
      'ramsar', count(*) filter (where source = 'ramsar'),
      'unesco_wh', count(*) filter (where source = 'unesco_wh'),
      'unesco_mab', count(*) filter (where source = 'unesco_mab'),
      'linked_parks', count(*) filter (where park_id is not null)
    ) as obj
    from public.protected_designations
  )
  select json_build_object(
    'total', (select count(*) from f),
    'by_source', (select obj from bs),
    'items', coalesce((
      select json_agg(json_build_object(
        'id', id, 'source', source, 'external_id', external_id,
        'name', name, 'country', country, 'region', region,
        'area_ha', area_ha, 'designated_year', designated_year,
        'lat', lat, 'lon', lon, 'criteria', criteria, 'url', url,
        'park_id', park_id, 'park_name', park_name
      ))
      from (
        select * from f
        order by (park_id is not null) desc,
                 array_position(array['unesco_wh','unesco_mab','ramsar'], source) asc,
                 coalesce(area_ha, 0) desc, name asc
        limit least(greatest(lim, 1), 150) offset greatest(off, 0)
      ) x
    ), '[]'::json)
  );
$$;

-- Search suggestions for the hero search box: species by name, best match first.
create or replace function api.wildlife_suggest(q text, lim int default 7)
returns json language sql stable as $$
  with a as (select btrim(q) as t),
  c as (
    select sc.taxon_id, sc.common_name, sc.sci_name, sc.taxon_group, sc.iucn_status, sc.local_photo, sc.total_obs,
      case when lower(sc.common_name) = lower(a.t) then 0
           when sc.common_name ilike '% ' || a.t or sc.common_name ilike '% ' || a.t || 's' then 1
           when sc.common_name ilike a.t || '%' then 2
           when sc.common_name ilike '% ' || a.t || '%' then 3
           else 4 end as rk
    from public.species_catalog sc, a
    where length(a.t) >= 2 and sc.common_name is not null
      and (sc.common_name ilike a.t || '%' or sc.common_name ilike '% ' || a.t || '%' or sc.sci_name ilike a.t || '%')
    order by rk, (sc.local_photo is null), sc.total_obs desc nulls last
    limit greatest(1, least(coalesce(lim, 7), 12))
  )
  select coalesce(json_agg(json_build_object('id', taxon_id, 'name', common_name, 'sci', sci_name,
    'group', taxon_group, 'iucn', iucn_status, 'photo', local_photo) order by rk, (local_photo is null), total_obs desc nulls last), '[]'::json)
  from c;
$$;

create or replace function api.wildlife_papers(
  q text default '',
  grp text default 'all',
  oa_only boolean default false,
  sort text default 'cited',
  lim int default 24,
  off int default 0
) returns json language plpgsql stable as $$
declare
  qt text := btrim(coalesce(q, ''));
  unfilt boolean := (btrim(coalesce(q, '')) = '' and (grp = '' or lower(grp) = 'all') and not oa_only);
begin
  if unfilt then
    return json_build_object(
      'total', (select (data->>'research_papers')::int from public.wildlife_stats_mv limit 1),
      'oa_total', (select (data->>'oa_papers')::int from public.wildlife_stats_mv limit 1),
      'items', coalesce((
        select json_agg(json_build_object(
          'id', id, 'doi', doi, 'title', title, 'authors', authors,
          'year', year, 'journal', journal, 'cited_by', cited_by,
          'is_oa', is_oa, 'oa_url', oa_url, 'url', url,
          'abstract', abstract, 'source', source,
          'topics', topics, 'taxon_groups', taxon_groups
        ))
        from (
          select * from public.research_papers
          order by
            case when sort = 'recent' then year end desc nulls last,
            case when sort = 'recent' then cited_by end desc,
            cited_by desc,
            year desc nulls last,
            id asc
          limit least(greatest(lim, 1), 100) offset greatest(off, 0)
        ) x
      ), '[]'::json)
    );
  end if;
  return (
    with f as (
      select r.id, r.doi, r.title, r.authors, r.year, r.journal,
             r.cited_by, r.is_oa, r.oa_url, r.url, r.abstract,
             r.source, r.topics, r.taxon_groups
      from public.research_papers r
      where (grp = '' or lower(grp) = 'all' or r.taxon_groups @> array[grp])
        and (not oa_only or r.is_oa)
        and (
          qt = ''
          or to_tsvector('english', coalesce(r.title,'') || ' ' || coalesce(r.abstract,'')) @@ websearch_to_tsquery('english', qt)
        )
    )
    select json_build_object(
      'total', (select count(*) from f),
      'oa_total', (select count(*) from f where is_oa),
      'items', coalesce((
        select json_agg(json_build_object(
          'id', id, 'doi', doi, 'title', title, 'authors', authors,
          'year', year, 'journal', journal, 'cited_by', cited_by,
          'is_oa', is_oa, 'oa_url', oa_url, 'url', url,
          'abstract', abstract, 'source', source,
          'topics', topics, 'taxon_groups', taxon_groups
        ))
        from (
          select * from f
          order by
            case when sort = 'recent' then year end desc nulls last,
            case when sort = 'recent' then cited_by end desc,
            cited_by desc,
            year desc nulls last,
            id asc
          limit least(greatest(lim, 1), 100) offset greatest(off, 0)
        ) x
      ), '[]'::json)
    )
  );
end $$;

grant execute on all functions in schema api to web_anon;
notify pgrst, 'reload schema';
