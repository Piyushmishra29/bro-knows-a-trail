-- #130: species pages share their own card (/card/species/<id>.jpg) instead of the bare photo.
-- Patches the live api.seo_species in place, so it holds whichever version of that function is installed.
do $$
declare src text := pg_get_functiondef('api.seo_species'::regproc);
        old text := 'return api.seo_page(''wildlife'',ttl,d,path,s.local_photo,ld,body);';
begin
  if position(old in src) > 0 then
    execute replace(src, old, 'return api.seo_page(''wildlife'',ttl,d,path,''/card/species/''||s.taxon_id||''.jpg'',ld,body);');
  end if;
end $$;
