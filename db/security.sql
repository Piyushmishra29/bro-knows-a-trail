-- Hardening (#105): the anonymous web role only needs the api schema and the public data tables.
-- PostGIS's bundled geocoder (tiger) and topology schemas are never used by the sites.
do $$declare s text; begin
  foreach s in array array['tiger','tiger_data','topology'] loop
    if exists (select 1 from pg_namespace where nspname=s) then
      execute format('revoke all on all tables in schema %I from public, web_anon', s);
      execute format('revoke usage on schema %I from public, web_anon', s);
    end if;
  end loop;
end$$;
