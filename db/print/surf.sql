-- Surf and beaches print books (#114 follow-up): read-only data for db/print/surf.py. Touches no surf table.
create or replace function api.print_surf(reg text) returns json language sql stable as $$
 select json_build_object(
  'slug', r.slug, 'name', r.name, 'lat', r.lat, 'lon', r.lon, 'seasons_m', r.seasons_m, 'season_why', r.season_why,
  'water', r.water_temp_c, 'wetsuit', r.wetsuit_guide, 'swell', r.typical_swell, 'hazards', r.hazards, 'history', r.history_md, 'stories', r.stories,
  'spots', (select coalesce(json_agg(json_build_object('slug', s.slug, 'name', s.name, 'area', s.subregion, 'lat', s.lat, 'lon', s.lon,
        'face', s.face, 'swell', s.swell, 'break', s.break_type, 'level', s.level, 'tide', s.best_tide, 'seasons', s.seasons_m, 'note', s.note,
        'featured', s.is_featured,
        'photos', (select coalesce(json_agg(json_build_object('thumb', ph.thumb, 'page', ph.page, 'title', ph.title, 'author', ph.author,
                     'license', ph.license, 'source', ph.source) order by ph.rank), '[]') from surf_photos ph where ph.kind = 'spot' and ph.ref_slug = s.slug))
      order by s.lon, s.lat), '[]') from surf_spots s where s.region_slug = r.slug and s.is_curated),
  'schools', (select coalesce(json_agg(json_build_object('name', c.name, 'kind', c.kind, 'lat', c.lat, 'lon', c.lon, 'services', c.services)), '[]')
              from surf_schools c where c.region_slug = r.slug and c.source = 'OpenStreetMap'))
 from surf_regions r where r.slug = reg
$$;
grant execute on function api.print_surf(text) to web_anon;
