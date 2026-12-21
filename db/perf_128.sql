-- #128: api.wildlife_parks read every park outline (800 MB) on each call just to count and sort, and was planned
-- before seeing the search words, so the species name indexes went unused (sp=tiger: 7.8 s).
-- parks_list_v holds only the list fields; parks_list_mv stores it with a change counter on parks (any change to
-- parks falls back to the live view until refresh_site_lists() runs). The query runs through EXECUTE, so it is
-- planned with the real values. Output is unchanged.

create or replace view parks_list_v as
 select p.id, p.name, p.kind, p.country, p.collection, p.area_km2, p.trails_count, p.places_count, p.best_months,
   p.species_count, p.threatened_count, p.flagship, p.photo_url,
   round(st_x(st_centroid(st_envelope(p.geom)))::numeric,4) x, round(st_y(st_centroid(st_envelope(p.geom)))::numeric,4) y,
   round(st_xmin(st_envelope(p.geom))::numeric,4) bx1, round(st_ymin(st_envelope(p.geom))::numeric,4) by1,
   round(st_xmax(st_envelope(p.geom))::numeric,4) bx2, round(st_ymax(st_envelope(p.geom))::numeric,4) by2,
   (p.story is not null and p.story <> '') has_story
 from parks p;

create materialized view if not exists parks_list_mv as select * from parks_list_v with no data;
create unique index if not exists parks_list_mv_id on parks_list_mv (id);
create index if not exists parks_list_mv_country on parks_list_mv (country);
create materialized view if not exists parks_list_stamp as
 select (select n_tup_ins + n_tup_upd + n_tup_del from pg_stat_user_tables where relid = 'public.parks'::regclass) stamp with no data;
grant select on parks_list_v, parks_list_mv, parks_list_stamp to web_anon;

create or replace function api.wildlife_parks(c text default '', k text default '', sp text default '', q text default '', sort text default 'featured', lim integer default 60, off integer default 0)
returns json language plpgsql stable as $fn$
declare src text := 'parks_list_v'; r json;
begin
  if (select stamp from parks_list_stamp) = (select n_tup_ins + n_tup_upd + n_tup_del from pg_stat_user_tables where relid = 'public.parks'::regclass) then
    src := 'parks_list_mv';
  end if;
  execute format('  with f as (
    select p.*
    from %I p
    where (
        $1 = '''' or lower($1) = ''all''
        or ($1 = ''SEA'' and p.country in (''Thailand'',''Vietnam'',''Laos'',''Cambodia'',''Malaysia'',''Philippines'',''Indonesia''))
        or ($1 = ''Asia'' and p.country in (''India'',''Nepal'',''Sri Lanka'',''Bhutan'',''Thailand'',''Vietnam'',''Laos'',''Cambodia'',''Mongolia'',''Pakistan'',''Malaysia'',''Philippines'',''Indonesia'',''Taiwan'',''Kazakhstan'',''Kyrgyzstan'',''Tajikistan'',''South Korea'',''Uzbekistan'',''Jordan'',''Armenia'',''Azerbaijan''))
        or ($1 = ''Africa'' and p.country in (''South Africa'',''Kenya'',''Tanzania'',''Uganda'',''Namibia'',''Ethiopia'',''Malawi'',''Morocco'',''Rwanda'',''Lesotho'',''Cape Verde'',''Mauritius'',''Seychelles'',''Madagascar'',''Canary Islands''))
        or ($1 = ''Europe'' and p.country in (''Austria'',''Romania'',''Greece'',''Scotland'',''Portugal'',''Croatia'',''Switzerland'',''Iceland'',''Slovenia'',''Georgia'',''Slovakia'',''Bulgaria'',''Ireland'',''Serbia'',''Wales'',''Montenegro'',''Albania'',''Bosnia-Herzegovina'',''North Macedonia''))
        or ($1 = ''North America'' and p.country in (''United States'',''Canada'',''Mexico'',''Greenland''))
        or ($1 = ''Central America'' and p.country in (''Guatemala'',''Cuba'',''Costa Rica'',''Belize'',''Honduras'',''Nicaragua'',''Panama'',''El Salvador'',''Jamaica'',''Dominican Republic'',''Bahamas''))
        or ($1 = ''South America'' and p.country in (''Brazil'',''Argentina'',''Chile'',''Colombia'',''Peru'',''Venezuela'',''Ecuador'',''Bolivia'',''Paraguay'',''Uruguay'',''Suriname'',''Guyana''))
        or ($1 = ''Oceania'' and p.country in (''Australia'',''New Zealand'',''Papua New Guinea'',''French Polynesia'',''Fiji''))
        or p.country = $1
      )
      and (
        $2 = '''' or lower($2) = ''all''
        or ($2 = ''forest_other'' and p.kind in (''reserve_forest'',''forest'',''protected_area''))
        or p.kind = $2
      )
      and (
        $3 = ''''
        or $3 = any(p.flagship)
        or p.id in (
          select ps.park_id from park_species ps
          where ps.taxon_id in (select sc.taxon_id from species_catalog sc where sc.common_name ilike ''%%''||$3||''%%'' or sc.sci_name ilike ''%%''||$3||''%%'')
        )
      )
      and (
        $4 = ''''
        or p.name ilike ''%%''||$4||''%%''
        or coalesce(p.collection,'''') ilike ''%%''||$4||''%%''
        or coalesce(p.country,'''') ilike ''%%''||$4||''%%''
        or exists (select 1 from unnest(p.flagship) fs where fs ilike ''%%''||$4||''%%'')
        or p.id in (select ps.park_id from park_species ps where ps.taxon_id in (select sc.taxon_id from species_catalog sc where sc.common_name ilike ''%%''||$4||''%%'' or sc.sci_name ilike ''%%''||$4||''%%''))
      )
  ),
  o as (
    select * from f
    order by
      case when $5=''featured'' then (case when coalesce(species_count,0)>0 then 0 else 1 end) end,
      case when $5=''featured'' then (case kind when ''tiger_reserve'' then 0 when ''national_park'' then 1 when ''wildlife_sanctuary'' then 2 when ''conservation_area'' then 3 else 4 end) end,
      case when $5=''featured'' then -coalesce(species_count,0) end,
      case when $5=''species'' then -coalesce(species_count,0) end,
      case when $5=''area'' then -coalesce(area_km2,0) end,
      case when $5=''trails'' then -coalesce(trails_count,0) end,
      -coalesce(area_km2,0), id
    limit least(greatest($6,1), 200) offset greatest($7,0)
  )
  select json_build_object(
    ''total'', (select count(*) from f),
    ''km2'', (select coalesce(round(sum(area_km2)::numeric),0) from f),
    ''items'', coalesce((select json_agg(json_build_object(
      ''id'', p.id, ''name'', p.name, ''kind'', p.kind, ''country'', p.country, ''collection'', p.collection,
      ''area_km2'', round(coalesce(p.area_km2,0)::numeric,1),
      ''trails_count'', coalesce(p.trails_count,0), ''places_count'', coalesce(p.places_count,0),
      ''best_months'', p.best_months, ''species_count'', coalesce(p.species_count,0),
      ''threatened_count'', coalesce(p.threatened_count,0), ''flagship'', coalesce(p.flagship, ''{}''::text[]),
      ''photo'', p.photo_url, ''x'', p.x, ''y'', p.y, ''bbox'', json_build_array(p.bx1, p.by1, p.bx2, p.by2),
      ''has_story'', p.has_story
    )) from o p), ''[]''::json)
  )', src) into r using c, k, sp, q, sort, lim, off;
  return r;
end $fn$;

create or replace function refresh_site_lists() returns void language plpgsql as $$
begin
  refresh materialized view collection_stats_mv;
  refresh materialized view areas_mv;
  refresh materialized view wildlife_globe_mv;
  refresh materialized view parks_list_mv;
  refresh materialized view parks_list_stamp;
  perform refresh_explore_world();
end $$;
refresh materialized view parks_list_mv;
refresh materialized view parks_list_stamp;
