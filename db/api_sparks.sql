-- Mini elevation profiles for trail cards: 32 evenly spaced elevations per trail.
create or replace function api.sparks(ids int[]) returns jsonb language sql stable as $$
  select coalesce(jsonb_object_agg(t.id,
           (select jsonb_agg((t.profile->(i*(t.n-1)/31))->1 order by i) from generate_series(0,31) i)),'{}'::jsonb)
  from (select id, profile, jsonb_array_length(profile) n from public.trails
        where id = any(ids) and jsonb_typeof(profile)='array' and jsonb_array_length(profile)>3) t
$$;
grant execute on function api.sparks(int[]) to web_anon;
notify pgrst, 'reload schema';
