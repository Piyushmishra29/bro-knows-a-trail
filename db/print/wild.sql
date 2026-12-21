-- Wild India print books (#114 follow-up): read-only data for db/print/wild.py. Touches no wildlife table.

-- One park: facts, outline, climate, access, the trails inside, its species with their catalogue facts, and research.
create or replace function api.print_park(pid int) returns json language sql stable as $$
 select json_build_object(
  'id', p.id, 'name', p.name, 'kind', p.kind, 'collection', p.collection, 'country', p.country,
  'area_km2', round(p.area_km2::numeric), 'protect_class', p.protect_class, 'operator', p.operator, 'website', p.website,
  'description', p.description, 'story', p.story, 'wiki_url', p.wiki_url,
  'best_months', p.best_months, 'best_time_note', p.best_time_note, 'climate', p.climate_monthly,
  'species_count', p.species_count, 'threatened_count', p.threatened_count, 'flagship', p.flagship,
  'bbox', json_build_array(st_xmin(p.geom), st_ymin(p.geom), st_xmax(p.geom), st_ymax(p.geom)),
  'centre', json_build_array(round(st_x(st_pointonsurface(p.geom))::numeric, 4), round(st_y(st_pointonsurface(p.geom))::numeric, 4)),
  'outline', st_asgeojson(st_simplify(p.geom, 0.002), 4)::json,
  'access', (select json_build_object('mode', a.mode, 'note', a.note, 'url', a.url, 'url_label', a.url_label, 'self_ok', a.self_ok)
             from park_access a where a.country = p.country and (a.collection is null or a.collection = p.collection)
               and (a.park_like is null or lower(p.name) like a.park_like)
             order by (a.park_like is null), (a.collection is null), length(coalesce(a.park_like, '')) desc limit 1),
  'trails', (select coalesce(json_agg(json_build_object('id', t.id, 'name', t.name, 'km', round(t.length_km::numeric, 1), 'gain', t.gain_m,
                 'line', st_asgeojson(st_simplify(t.geom, 0.0008), 4)::json->'coordinates') order by t.length_km desc), '[]')
             from trails t where t.named and st_intersects(t.geom, p.geom)),
  'groups', (select json_object_agg(g, n) from (select taxon_group g, count(*) n from park_species where park_id = p.id group by 1) x),
  'species', (select coalesce(json_agg(json_build_object(
        'id', s.taxon_id, 'name', s.common_name, 'sci', s.sci_name, 'group', s.taxon_group, 'iucn', s.iucn_status, 'obs', s.obs_count,
        'photo', coalesce(c.orig_photo_url, s.photo_url), 'attr', coalesce(c.photo_attr, s.photo_attr), 'inat', s.inat_url,
        'family', c.family, 'order', c.taxon_order, 'class', c.taxon_class,
        'mass_g', c.mass_g, 'length_cm', c.length_cm, 'lifespan_yr', c.lifespan_yr, 'habitat', c.habitat, 'diet', c.diet,
        'activity', c.activity, 'migration', c.migration, 'peak', c.peak_months, 'venomous', c.venomous, 'growth_form', c.growth_form,
        'cites', k.cites_appendix, 'danger', k.danger_note, 'invasive', k.is_invasive,
        'india_parks', (select count(*) from park_species q join parks pq on pq.id = q.park_id where q.taxon_id = s.taxon_id and pq.country = 'India'))
      order by s.obs_count desc), '[]')
     from park_species s left join species_catalog c using (taxon_id) left join species_conservation k using (taxon_id) where s.park_id = p.id),
  'papers', (select coalesce(json_agg(json_build_object('title', r.title, 'year', r.year, 'journal', r.journal, 'authors', r.authors, 'cited', r.cited_by, 'url', r.url)
             order by r.cited_by desc), '[]')
             from (select r.* from park_papers pp join research_papers r on r.id = pp.paper_id where pp.park_id = p.id
                     -- the paper must name this park (the links also hold papers about the region)
                     and r.title ilike '%' || split_part(regexp_replace(p.name, '^(the )', '', 'i'), ' ', 1) || '%'
                   order by r.cited_by desc limit 8) r),
  'papers_n', (select count(*) from park_papers pp join research_papers r on r.id = pp.paper_id where pp.park_id = p.id
                and r.title ilike '%' || split_part(regexp_replace(p.name, '^(the )', '', 'i'), ' ', 1) || '%'))
 from parks p where p.id = pid
$$;

-- Every protected area in a country, light: for planning the series and the regional atlases.
create or replace function api.print_wild_index(cn text) returns json language sql stable as $$
 select coalesce(json_agg(json_build_object('id', id, 'name', name, 'kind', kind, 'collection', collection, 'area_km2', round(area_km2::numeric),
        'species', species_count, 'threatened', threatened_count, 'flagship', flagship, 'story', story is not null,
        'centre', json_build_array(round(st_x(st_pointonsurface(geom))::numeric, 3), round(st_y(st_pointonsurface(geom))::numeric, 3)))
        order by species_count desc), '[]')
 from parks where country = cn and kind in ('national_park', 'wildlife_sanctuary', 'tiger_reserve', 'conservation_area', 'protected_area')
$$;

grant execute on function api.print_park(int), api.print_wild_index(text) to web_anon;
