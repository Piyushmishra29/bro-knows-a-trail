-- Search pages and sitemaps for the wildlife and surf sites, plus split sitemaps for every site.
-- Run after seo.sql (uses api.h, api.slug). Safe to re-run.
-- A sitemap file may hold 50,000 addresses at most, so every list is cut into files of 40,000.

create or replace function api.seo_site_base(site text) returns text language sql immutable as $$
 select case site when 'wildlife' then 'https://wildlife.broknowsaspot.online' when 'surf' then 'https://surf.broknowsaspot.online'
   when 'trips' then 'https://broknowsaspot.online' else 'https://trails.broknowsaspot.online' end $$;

create or replace function api.seo_abs(site text, u text) returns text language sql immutable as $$
 select case when u is null or u='' then null when u ~ '^https?://' then u else api.seo_site_base(site)||'/'||ltrim(u,'/') end $$;

create or replace function api.seo_iucn(c text) returns text language sql immutable as $$
 select case upper(btrim(c)) when 'LC' then 'Least concern' when 'NT' then 'Near threatened' when 'VU' then 'Vulnerable' when 'EN' then 'Endangered'
   when 'CR' then 'Critically endangered' when 'EW' then 'Extinct in the wild' when 'EX' then 'Extinct' when 'DD' then 'Data deficient' else null end $$;

create or replace function api.seo_months(m int[], lvl int, hi int default 2) returns text language sql immutable as $$
 select string_agg((array['January','February','March','April','May','June','July','August','September','October','November','December'])[i], ', ' order by i)
 from generate_subscripts(m,1) i where i between 1 and 12 and m[i] between lvl and hi $$;

create or replace function api.seo_page(site text, title text, descr text, path text, img text, ld text, body text) returns text language sql stable as $$
select '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
 ||'<title>'||api.h(title)||'</title><meta name="description" content="'||api.h(descr)||'">'
 ||'<link rel="canonical" href="'||api.seo_site_base(site)||path||'">'
 ||'<meta property="og:type" content="website"><meta property="og:site_name" content="'||case site when 'wildlife' then 'Bro Knows A Spot Wildlife' when 'surf' then 'Bro Knows A Spot Surf' else 'Bro Knows A Trail' end||'"><meta property="og:title" content="'||api.h(title)||'"><meta property="og:description" content="'||api.h(descr)||'"><meta property="og:url" content="'||api.seo_site_base(site)||path||'">'
 ||'<meta property="og:image" content="'||api.h(coalesce(api.seo_abs(site,img),'https://trails.broknowsaspot.online/photos/hero.jpg'))||'"><meta name="twitter:card" content="summary_large_image">'
 ||'<meta name="theme-color" content="#0E120F"><link rel="icon" href="/brand/favicon-cream-32.png" type="image/png"><link rel="stylesheet" href="/seo.css?v=3">'
 ||coalesce('<script type="application/ld+json">'||replace(ld,'</','<\/')||'</script>','')
 ||'</head><body><header class="top"><a class="logo" href="/"><img src="/brand/logo-cream.svg" alt="Bro Knows A Spot" width="220" height="27"></a><nav>'
 ||case site when 'wildlife' then '<a href="/reserves">Reserves</a><a href="/species">Species</a><a href="/">Field guide</a>'
    when 'surf' then '<a href="/breaks">Surf regions</a><a href="/">Swell globe</a>' else '<a href="/trails">All regions</a><a href="/">Trail map</a>' end
 ||'</nav></header><main>'||body||'</main><footer class="foot">'
 ||case site when 'wildlife' then '<p><a href="/">Bro Knows A Spot Wildlife</a> is a free field guide to national parks, reserves and the species recorded in them, built from open data.</p><p>Sightings and photos: <a href="https://www.inaturalist.org" rel="noopener">iNaturalist</a> and <a href="https://www.gbif.org" rel="noopener">GBIF</a> contributors, each photo under its own Creative Commons licence. Park boundaries © <a href="https://www.openstreetmap.org/copyright" rel="noopener">OpenStreetMap</a> contributors. Check rules, permits and seasons with the park before you go.</p><p><a href="/reserves">Reserves by country</a> · <a href="/species">Species</a> · <a href="https://trails.broknowsaspot.online/">Trail map</a> · <a href="https://surf.broknowsaspot.online/">Tide charts</a> · <a href="https://broknowsaspot.online/">Trips</a></p>'
    when 'surf' then '<p><a href="/">Bro Knows A Spot Surf</a> is a free guide to surf breaks around the world: seasons, tides, wave type and surf schools.</p><p>Spot data © <a href="https://www.openstreetmap.org/copyright" rel="noopener">OpenStreetMap</a> contributors and our own notes. The sea changes daily, so check the forecast and ask locally before you paddle out.</p><p><a href="/breaks">Surf regions</a> · <a href="https://trails.broknowsaspot.online/">Trail map</a> · <a href="https://wildlife.broknowsaspot.online/">Wildlife</a> · <a href="https://broknowsaspot.online/">Trips</a></p>'
    else '' end
 ||'</footer><script>window.goatcounter={path:function(p){return location.host+p}}</script><script data-goatcounter="https://trails.broknowsaspot.online/stats/count" async src="https://trails.broknowsaspot.online/stats/count.js"></script></body></html>' $$;

create or replace function api.seo_404(site text, what text, back text, backlabel text) returns text language plpgsql stable as $$
begin
 perform set_config('response.status','404',true);
 return api.seo_page(site, what||' not found | Bro Knows A Spot', 'This page is not in the guide.', back, null, null,
  '<section class="wrap"><h1>'||api.h(what)||' not found</h1><p class="cta"><a class="btn" href="'||back||'">'||api.h(backlabel)||'</a></p></section>');
end $$;

drop function if exists api.seo_months(int[],int);
-- ---------------------------------------------------------------- wildlife: species

create or replace function api.seo_species(tid int) returns "text/html" language plpgsql stable as $$
declare s species_catalog; n text; hasc boolean; path text; ttl text; d text; st text; facts text; parks text; np int; rel text; q jsonb := '[]'::jsonb; faq text; a jsonb; ld text; body text; top text;
begin
 select * into s from species_catalog where taxon_id=tid;
 if s.taxon_id is null then return api.seo_404('wildlife','Species','/species','Browse species'); end if;
 s.local_photo := nullif(s.local_photo,'');
 hasc := s.common_name is not null and lower(s.common_name)<>lower(s.sci_name);
 n := case when hasc then s.common_name else s.sci_name end;
 path := '/species/'||s.taxon_id||'-'||api.slug(n); st := api.seo_iucn(s.iucn_status);
 select count(*) into np from park_species where taxon_id=tid;
 select string_agg('<li><a href="/reserve/'||p.id||'-'||api.slug(p.name)||'">'||api.h(p.name)||'</a><span>'||api.h(p.country)||coalesce(' · '||to_char(x.obs_count,'FM999,999,999')||' sightings','')||'</span></li>','' order by x.obs_count desc nulls last),
        (array_agg(p.name||', '||p.country order by x.obs_count desc nulls last))[1] into parks, top
  from (select park_id,obs_count from park_species where taxon_id=tid order by obs_count desc nulls last limit 15) x join parks p on p.id=x.park_id;
 select string_agg('<li><a href="/species/'||taxon_id||'-'||api.slug(common_name)||'">'||api.h(common_name)||'</a><span><i>'||api.h(sci_name)||'</i></span></li>','' order by total_obs desc) into rel
  from (select taxon_id,common_name,sci_name,total_obs from species_catalog where s.family is not null and family=s.family and taxon_id<>tid order by total_obs desc nulls last limit 8) x;
 ttl := n||case when hasc then ' ('||s.sci_name||')' else '' end||': where to see it, best months and status | Bro Knows A Spot Wildlife';
 d := n||case when hasc then ' ('||s.sci_name||')' else '' end
  ||case when coalesce(s.total_obs,0)>0 then ': recorded '||to_char(s.total_obs,'FM999,999,999')||' times' else ': species profile' end
  ||case when np>0 then ' and found in '||to_char(np,'FM999,999')||' parks and reserves' else '' end||'.'
  ||coalesce(' Conservation status: '||lower(st)||'.','')||coalesce(' Most often seen '||s.peak_months||'.','')||' Free field guide with range map and the reserves where it lives.';
 facts := '<dl class="facts"><div><dt>Group</dt><dd>'||api.h(s.taxon_group)||'</dd></div>'
  ||coalesce('<div><dt>Status</dt><dd>'||st||'</dd></div>','')
  ||case when coalesce(s.total_obs,0)>0 then '<div><dt>Sightings logged</dt><dd>'||to_char(s.total_obs,'FM999,999,999')||'</dd></div>' else '' end
  ||coalesce('<div><dt>Most seen</dt><dd>'||api.h(s.peak_months)||'</dd></div>','')
  ||coalesce('<div><dt>Habitat</dt><dd>'||api.h(s.habitat)||'</dd></div>','')
  ||coalesce('<div><dt>Diet</dt><dd>'||api.h(s.diet)||'</dd></div>','')
  ||coalesce('<div><dt>Active</dt><dd>'||api.h(s.activity)||'</dd></div>','')
  ||coalesce('<div><dt>Weight</dt><dd>'||case when s.mass_g>=1000 then round((s.mass_g/1000)::numeric,case when s.mass_g>=10000 then 0 else 1 end)||' kg' else round(s.mass_g::numeric,case when s.mass_g>=10 then 0 else 1 end)||' g' end||'</dd></div>','')
  ||coalesce('<div><dt>Length</dt><dd>'||case when s.length_cm>=100 then round((s.length_cm/100)::numeric,1)||' m' else round(s.length_cm::numeric,case when s.length_cm>=10 then 0 else 1 end)||' cm' end||'</dd></div>','')
  ||coalesce('<div><dt>Lifespan</dt><dd>'||round(s.lifespan_yr::numeric,case when s.lifespan_yr>=10 then 0 else 1 end)||' years</dd></div>','')||'</dl>';
 if top is not null then q := q || jsonb_build_object('q','Where can I see the '||n||'?','a','The '||n||' is recorded in '||to_char(np,'FM999,999')||' parks and reserves in our guide. The most sightings come from '||top||'.'); end if;
 if s.peak_months is not null then q := q || jsonb_build_object('q','When is the best time to see the '||n||'?','a','Most sightings are logged in '||s.peak_months||'. Sightings follow where and when people go looking, so treat this as a guide and ask the park about the season.'); end if;
 if st is not null then q := q || jsonb_build_object('q','Is the '||n||' endangered?','a','On the IUCN Red List the '||n||' is listed as '||lower(st)||'.'||case when upper(btrim(s.iucn_status)) in ('VU','EN','CR') then ' That puts it among the threatened species.' else '' end); end if;
 if s.habitat is not null or s.diet is not null then q := q || jsonb_build_object('q','What does the '||n||' eat and where does it live?','a',concat_ws(' ',coalesce('Habitat: '||lower(s.habitat)||'.',null),coalesce('Diet: '||lower(s.diet)||'.',null),coalesce('It is mostly '||lower(s.activity)||'.',null))); end if;
 select string_agg('<details><summary>'||api.h(x->>'q')||'</summary><p>'||api.h(x->>'a')||'</p></details>',''), jsonb_agg(jsonb_build_object('@type','Question','name',x->>'q','acceptedAnswer',jsonb_build_object('@type','Answer','text',x->>'a'))) into faq, a from jsonb_array_elements(q) x;
 ld := jsonb_build_object('@context','https://schema.org','@graph',jsonb_build_array(
   jsonb_strip_nulls(jsonb_build_object('@type','Taxon','name',n,'alternateName',case when hasc then s.sci_name end,'scientificName',s.sci_name,'taxonRank','species','parentTaxon',s.family,
     'description',d,'url',api.seo_site_base('wildlife')||path,'image',api.seo_abs('wildlife',s.local_photo))),
   jsonb_build_object('@type','BreadcrumbList','itemListElement',jsonb_build_array(
     jsonb_build_object('@type','ListItem','position',1,'name','Species','item',api.seo_site_base('wildlife')||'/species'),
     jsonb_build_object('@type','ListItem','position',2,'name',n,'item',api.seo_site_base('wildlife')||path)))
   ) || case when a is not null then jsonb_build_array(jsonb_build_object('@type','FAQPage','mainEntity',a)) else '[]'::jsonb end)::text;
 body := '<section class="wrap"><p class="crumbs"><a href="/species">Species</a> / '||api.h(s.taxon_group)||'</p>'
  ||'<h1>'||api.h(n)||'</h1><p class="where">'||case when hasc then '<i>'||api.h(s.sci_name)||'</i>' else '' end
  ||coalesce(case when hasc then ' · ' else '' end||api.h(concat_ws(', ',nullif(s.family,''),nullif(s.taxon_order,''))),'')||'</p>'
  ||coalesce(left(s.local_photo,0)||'<figure class="ph"><img src="/'||api.h(ltrim(s.local_photo,'/'))||'" alt="'||api.h(n)||'" loading="eager"><figcaption>Photo: '||api.h(coalesce(s.photo_attr,'iNaturalist'))||coalesce(' · <a href="'||api.h(s.inat_url)||'" rel="noopener nofollow">iNaturalist</a>','')||'</figcaption></figure>','')
  ||facts
  ||'<p class="cta"><a class="btn" href="/#s/'||s.taxon_id||'">Open '||api.h(n)||' in the field guide</a><span>World range map, sightings by month and every reserve it is recorded in. Free, no sign-up.</span></p>'
  ||coalesce('<h2>Where to see the '||api.h(n)||'</h2><ul class="list">'||parks||'</ul>','')
  ||coalesce('<h2>Questions about the '||api.h(n)||'</h2>'||faq,'')
  ||coalesce('<h2>Related species</h2><ul class="list">'||rel||'</ul>','')
  ||'<p class="more"><a href="/species">Browse all species groups</a></p></section>';
 return api.seo_page('wildlife',ttl,d,path,'/card/species/'||s.taxon_id||'.jpg',ld,body);
end $$;

create or replace function api.seo_species_hub() returns "text/html" language sql stable as $$
 select api.seo_page('wildlife','Wildlife species guide: animals, birds, reptiles, insects and plants | Bro Knows A Spot Wildlife',
  'Browse the most recorded species in every group, from mammals and birds to fungi and flora. Each page has photos, conservation status, best months and the reserves where it lives.',
  '/species',null,null,
  '<section class="wrap"><h1>Species guide</h1><p class="lede">'||to_char((select count(*) from species_catalog),'FM9,999,999')||' species across '||(select count(distinct taxon_group) from species_catalog)||' groups. These are the ones people record most.</p>'
  ||(select string_agg('<h2>'||api.h(g.taxon_group)||'</h2><ul class="list">'||l.items||'</ul>','' order by g.n desc)
     from (select taxon_group,count(*) n from species_catalog group by 1) g
     cross join lateral (select string_agg('<li><a href="/species/'||taxon_id||'-'||api.slug(common_name)||'">'||api.h(common_name)||'</a><span><i>'||api.h(sci_name)||'</i></span></li>','' order by total_obs desc) items
       from (select taxon_id,common_name,sci_name,total_obs from species_catalog c where c.taxon_group=g.taxon_group and c.local_photo is not null order by total_obs desc nulls last limit 40) t) l)
  ||'</section>')::"text/html" $$;

-- ---------------------------------------------------------------- wildlife: reserves

create or replace function api.seo_reserve(pid int) returns "text/html" language plpgsql stable as $$
declare p parks; path text; kind text; ttl text; d text; facts text; sp text; near text; q jsonb := '[]'::jsonb; faq text; a jsonb; ld text; body text; c geometry; fl text;
begin
 select * into p from parks where id=pid;
 if p.id is null then return api.seo_404('wildlife','Reserve','/reserves','Browse reserves'); end if;
 p.photo_url := nullif(p.photo_url,''); path := '/reserve/'||p.id||'-'||api.slug(p.name); kind := replace(p.kind,'_',' '); c := st_centroid(st_envelope(p.geom));
 fl := array_to_string(p.flagship,', ');
 select string_agg('<li><a href="/species/'||taxon_id||'-'||api.slug(common_name)||'">'||api.h(common_name)||'</a><span><i>'||api.h(sci_name)||'</i>'||coalesce(' · '||api.seo_iucn(iucn_status),'')||'</span></li>','' order by obs_count desc nulls last) into sp
  from (select taxon_id,common_name,sci_name,iucn_status,obs_count from park_species where park_id=pid order by obs_count desc nulls last limit 40) x;
 select string_agg('<li><a href="/reserve/'||id||'-'||api.slug(name)||'">'||api.h(name)||'</a><span>'||api.h(country)||case when species_count>0 then ' · '||to_char(species_count,'FM999,999')||' species' else '' end||'</span></li>','') into near
  from (select id,name,country,species_count from parks x where x.id<>pid order by x.geom <-> c limit 8) x;
 ttl := p.name||': wildlife, species list and best time to visit | Bro Knows A Spot Wildlife';
 d := p.name||', a '||kind||' in '||p.country||coalesce(' covering '||to_char(round(p.area_km2::numeric),'FM9,999,999')||' km²','')
  ||case when p.species_count>0 then ': '||to_char(p.species_count,'FM999,999')||' species recorded'||case when p.threatened_count>0 then ', '||to_char(p.threatened_count,'FM999,999')||' of them threatened' else '' end else '' end||'.'
  ||coalesce(' Best months: '||p.best_months||'.','')||case when fl<>'' then ' Look for '||fl||'.' else '' end||' Free field guide and map.';
 facts := '<dl class="facts"><div><dt>Type</dt><dd>'||api.h(initcap(kind))||'</dd></div><div><dt>Country</dt><dd>'||api.h(p.country)||'</dd></div>'
  ||coalesce('<div><dt>Area</dt><dd>'||to_char(round(p.area_km2::numeric,case when p.area_km2>=10 then 0 else 1 end),'FM9,999,990.#')||' km²</dd></div>','')
  ||case when p.species_count>0 then '<div><dt>Species recorded</dt><dd>'||to_char(p.species_count,'FM999,999')||'</dd></div>' else '' end
  ||case when p.threatened_count>0 then '<div><dt>Threatened species</dt><dd>'||to_char(p.threatened_count,'FM999,999')||'</dd></div>' else '' end
  ||coalesce('<div><dt>Best months</dt><dd>'||api.h(p.best_months)||'</dd></div>','')||'</dl>';
 if p.species_count>0 then q := q || jsonb_build_object('q','What animals can I see in '||p.name||'?','a',to_char(p.species_count,'FM999,999')||' species are recorded in '||p.name||'.'||case when fl<>'' then ' The ones most visitors come for are '||fl||'.' else '' end); end if;
 if p.best_months is not null then q := q || jsonb_build_object('q','When is the best time to visit '||p.name||'?','a','The best months are '||p.best_months||'.'||coalesce(' '||p.best_time_note,'')); end if;
 q := q || jsonb_build_object('q','Where is '||p.name||'?','a',p.name||' is a '||kind||' in '||p.country||coalesce(', covering about '||to_char(round(p.area_km2::numeric),'FM9,999,999')||' km²','')||'. The map in the field guide shows its boundary.');
 if p.threatened_count>0 then q := q || jsonb_build_object('q','Are there endangered species in '||p.name||'?','a','Yes. '||to_char(p.threatened_count,'FM999,999')||' of the species recorded here are listed as vulnerable, endangered or critically endangered on the IUCN Red List.'); end if;
 select string_agg('<details><summary>'||api.h(x->>'q')||'</summary><p>'||api.h(x->>'a')||'</p></details>',''), jsonb_agg(jsonb_build_object('@type','Question','name',x->>'q','acceptedAnswer',jsonb_build_object('@type','Answer','text',x->>'a'))) into faq, a from jsonb_array_elements(q) x;
 ld := jsonb_build_object('@context','https://schema.org','@graph',jsonb_build_array(
   jsonb_strip_nulls(jsonb_build_object('@type','Park','name',p.name,'description',d,'url',api.seo_site_base('wildlife')||path,'image',api.seo_abs('wildlife',p.photo_url),'sameAs',p.wiki_url,
     'geo',jsonb_build_object('@type','GeoCoordinates','latitude',round(st_y(c)::numeric,4),'longitude',round(st_x(c)::numeric,4)),
     'containedInPlace',jsonb_build_object('@type','Country','name',p.country))),
   jsonb_build_object('@type','BreadcrumbList','itemListElement',jsonb_build_array(
     jsonb_build_object('@type','ListItem','position',1,'name','Reserves','item',api.seo_site_base('wildlife')||'/reserves'),
     jsonb_build_object('@type','ListItem','position',2,'name',p.country,'item',api.seo_site_base('wildlife')||'/reserves/'||api.slug(p.country)),
     jsonb_build_object('@type','ListItem','position',3,'name',p.name,'item',api.seo_site_base('wildlife')||path))),
   jsonb_build_object('@type','FAQPage','mainEntity',a)))::text;
 body := '<section class="wrap"><p class="crumbs"><a href="/reserves">Reserves</a> / <a href="/reserves/'||api.slug(p.country)||'">'||api.h(p.country)||'</a></p>'
  ||'<h1>'||api.h(p.name)||'</h1><p class="where">'||api.h(initcap(kind))||' in '||api.h(p.country)||'</p>'
  ||coalesce(left(p.photo_url,0)||'<figure class="ph"><img src="'||api.h(case when p.photo_url ~ '^https?://' then p.photo_url else '/'||ltrim(p.photo_url,'/') end)||'" alt="Wildlife of '||api.h(p.name)||'" loading="eager"><figcaption>Photo: '||api.h(coalesce(p.photo_attr,'iNaturalist'))||'</figcaption></figure>','')
  ||facts
  ||'<p class="cta"><a class="btn" href="/#p/'||p.id||'">Open '||api.h(p.name)||' in the field guide</a><span>Boundary map, full species list by group and month-by-month climate. Free, no sign-up.</span></p>'
  ||coalesce('<h2>About '||api.h(p.name)||'</h2><p>'||api.h(coalesce(nullif(p.story,''),nullif(p.description,'')))||coalesce(' <a href="'||api.h(p.wiki_url)||'" rel="noopener nofollow">Wikipedia</a> (CC BY-SA).','')||'</p>','')
  ||case when fl<>'' then '<h2>What people come to see</h2><p>'||api.h(fl)||'.</p>' else '' end
  ||coalesce('<h2>Species recorded in '||api.h(p.name)||'</h2><ul class="list">'||sp||'</ul>','')
  ||case when coalesce(p.trails_count,0)>0 then '<p>'||p.trails_count||' mapped walking trails run through or beside it. <a href="https://trails.broknowsaspot.online/" rel="noopener">See them on the trail map</a>.</p>' else '' end
  ||'<h2>Questions about '||api.h(p.name)||'</h2>'||coalesce(faq,'')
  ||coalesce('<h2>Reserves nearby</h2><ul class="list">'||near||'</ul>','')
  ||coalesce('<h2>Also near here</h2><p class="lede">From our other guides: trails, wildlife reserves and surf breaks close by.</p>'||api.xsite_near_html(st_x(c),st_y(c),'reserve',p.id),'')
  ||'<p class="more"><a href="/reserves/'||api.slug(p.country)||'">All parks and reserves in '||api.h(p.country)||'</a></p></section>';
 return api.seo_page('wildlife',ttl,d,path,api.seo_site_base('wildlife')||'/card/reserve/'||p.id||'.jpg',ld,body);
end $$;

create or replace function api.seo_reserves_hub() returns "text/html" language sql stable as $$
 select api.seo_page('wildlife','National parks and wildlife reserves by country | Bro Knows A Spot Wildlife',
  'Browse '||to_char((select count(*) from parks),'FM999,999')||' national parks, sanctuaries and reserves by country. Species lists, flagship animals and best months for each one. Free field guide.',
  '/reserves',null,null,
  '<section class="wrap"><h1>Parks and reserves by country</h1><p class="lede">Pick a country. Every list links to reserve pages with the species recorded there and the best months to go.</p><ul class="list regions">'
  ||(select string_agg('<li><a href="/reserves/'||api.slug(country)||'">'||api.h(country)||'</a><span>'||to_char(n,'FM999,999')||' reserves'||case when np>0 then ' · '||np||' national parks' else '' end||'</span></li>','' order by n desc)
     from (select country,count(*) n,count(*) filter (where kind='national_park') np from parks group by 1) x)
  ||'</ul></section>')::"text/html" $$;

create or replace function api.seo_reserves_country(s text) returns "text/html" language plpgsql stable as $$
declare c text; n int; np int; items text; d text; img text;
begin
 select country into c from (select distinct country from parks) x where api.slug(country)=s limit 1;
 if c is null then return api.seo_404('wildlife','Country','/reserves','Browse reserves'); end if;
 select count(*), count(*) filter (where kind='national_park') into n,np from parks where country=c;
 select string_agg('<li><a href="/reserve/'||id||'-'||api.slug(name)||'">'||api.h(name)||'</a><span>'||api.h(initcap(replace(kind,'_',' ')))||case when species_count>0 then ' · '||to_char(species_count,'FM999,999')||' species' else '' end||coalesce(' · best '||best_months,'')||'</span></li>','' order by prio, species_count desc nulls last, name) into items
  from (select id,name,kind,prio,species_count,best_months from parks where country=c order by prio, species_count desc nulls last, name limit 800) x;
 select photo_url into img from parks where country=c and photo_url is not null order by prio, species_count desc nulls last limit 1;
 d := to_char(n,'FM999,999')||' national parks, sanctuaries and reserves in '||c||case when np>0 then ', including '||np||' national parks' else '' end||'. Species lists, flagship animals and the best months to visit each one. Free field guide and map.';
 return api.seo_page('wildlife','National parks and wildlife reserves in '||c||' | Bro Knows A Spot Wildlife',d,'/reserves/'||s,img,
  jsonb_build_object('@context','https://schema.org','@type','CollectionPage','name','National parks and wildlife reserves in '||c,'description',d,'url',api.seo_site_base('wildlife')||'/reserves/'||s)::text,
  '<section class="wrap"><p class="crumbs"><a href="/reserves">Reserves</a></p><h1>Parks and reserves in '||api.h(c)||'</h1><p class="lede">'||to_char(n,'FM999,999')||' protected areas'||case when n>800 then ', the 800 richest listed here' else '' end||'. National parks first, then by how many species are recorded.</p>'
  ||'<p class="cta"><a class="btn" href="/">Open the field guide</a><span>Search any reserve or species on the globe. Free, no sign-up.</span></p>'
  ||'<ul class="list">'||coalesce(items,'')||'</ul></section>');
end $$;

-- ---------------------------------------------------------------- surf

create or replace function api.seo_break(s text) returns "text/html" language plpgsql stable as $$
declare b surf_spots; r surf_regions; m int[]; peak text; works text; path text; ttl text; d text; facts text; near text; sch text; q jsonb := '[]'::jsonb; faq text; a jsonb; ld text; body text; lvl text;
begin
 select * into b from surf_spots where slug=s;
 if b.id is null then return api.seo_404('surf','Surf break','/breaks','Browse surf regions'); end if;
 b.photo_url := nullif(b.photo_url,'');
 select * into r from surf_regions where slug=b.region_slug;
 m := coalesce(b.seasons_m, r.seasons_m); peak := api.seo_months(m,2); works := api.seo_months(m,1,1);
 path := '/break/'||b.slug; lvl := case b.level when 'beginner' then 'beginners' when 'advanced' then 'experienced surfers' else 'intermediate surfers' end;
 select string_agg('<li><a href="/break/'||slug||'">'||api.h(name)||'</a><span>'||api.h(concat_ws(' · ',nullif(subregion,''),break_type||' break',level))||'</span></li>','') into near
  from (select slug,name,subregion,break_type,level from surf_spots x where x.id<>b.id order by x.geom <-> b.geom limit 8) x;
 select string_agg('<li>'||case when website ~ '^https?://' then '<a href="'||api.h(website)||'" rel="noopener nofollow">'||api.h(name)||'</a>' else '<b>'||api.h(name)||'</b>' end||'<span>'||api.h(concat_ws(' · ',nullif(city,''),nullif(replace(kind,'_',' '),'')))||'</span></li>','') into sch
  from (select name,website,city,kind from surf_schools x where x.region_slug=b.region_slug and st_dwithin(x.geom::geography,b.geom::geography,60000) order by x.geom <-> b.geom limit 6) x;
 ttl := b.name||' surf guide: best season, tide and wave type | Bro Knows A Spot Surf';
 d := b.name||coalesce(', '||nullif(b.subregion,''),'')||', '||b.country||': a '||b.break_type||' break for '||lvl||coalesce(', best on a '||nullif(b.best_tide,'all')||' tide','')||'.'||coalesce(' Peak season: '||peak||'.','')||' Free tide chart, swell direction and nearby surf schools.';
 facts := '<dl class="facts"><div><dt>Wave type</dt><dd>'||api.h(initcap(b.break_type))||'</dd></div><div><dt>Level</dt><dd>'||api.h(initcap(b.level))||'</dd></div>'
  ||coalesce('<div><dt>Best tide</dt><dd>'||api.h(initcap(case b.best_tide when 'all' then 'any' else b.best_tide end))||'</dd></div>','')
  ||coalesce('<div><dt>Peak season</dt><dd style="font-size:1.05rem">'||peak||'</dd></div>','')
  ||coalesce('<div><dt>Water</dt><dd style="font-size:1.05rem">'||api.h(r.water_temp_c)||'</dd></div>','')||'</dl>';
 q := q || jsonb_build_object('q','When is the best time to surf '||b.name||'?','a',coalesce('The peak months are '||peak||'.','It can work in any month.')||coalesce(' It also works in '||works||'.','')||coalesce(' '||r.season_why,''));
 q := q || jsonb_build_object('q','Is '||b.name||' good for beginners?','a',case b.level when 'beginner' then 'Yes. '||b.name||' is a '||b.break_type||' break we rate as suitable for beginners.' when 'advanced' then 'No. '||b.name||' is a '||b.break_type||' break for experienced surfers.' else b.name||' is a '||b.break_type||' break we rate for intermediate surfers. Beginners should pick a small day and go with a surf school.' end);
 if b.best_tide is not null then q := q || jsonb_build_object('q','What tide is best at '||b.name||'?','a',case b.best_tide when 'all' then b.name||' works on all tides.' else b.name||' is usually best around '||b.best_tide||' tide.' end||' The tide chart on the swell globe shows today''s highs and lows.'); end if;
 if r.wetsuit_guide is not null then q := q || jsonb_build_object('q','Do I need a wetsuit at '||b.name||'?','a',coalesce('Water temperature in the region runs '||r.water_temp_c||'. ','')||r.wetsuit_guide); end if;
 select string_agg('<details><summary>'||api.h(x->>'q')||'</summary><p>'||api.h(x->>'a')||'</p></details>',''), jsonb_agg(jsonb_build_object('@type','Question','name',x->>'q','acceptedAnswer',jsonb_build_object('@type','Answer','text',x->>'a'))) into faq, a from jsonb_array_elements(q) x;
 ld := jsonb_build_object('@context','https://schema.org','@graph',jsonb_build_array(
   jsonb_strip_nulls(jsonb_build_object('@type','Beach','name',b.name,'description',d,'url',api.seo_site_base('surf')||path,'image',api.seo_abs('surf',b.photo_url),'sameAs',b.wiki_url,
     'geo',jsonb_build_object('@type','GeoCoordinates','latitude',round(b.lat::numeric,4),'longitude',round(b.lon::numeric,4)),
     'containedInPlace',jsonb_build_object('@type','Country','name',b.country),'isAccessibleForFree',true)),
   jsonb_build_object('@type','BreadcrumbList','itemListElement',jsonb_build_array(
     jsonb_build_object('@type','ListItem','position',1,'name','Surf regions','item',api.seo_site_base('surf')||'/breaks'),
     jsonb_build_object('@type','ListItem','position',2,'name',coalesce(r.name,b.country),'item',api.seo_site_base('surf')||'/region/'||b.region_slug),
     jsonb_build_object('@type','ListItem','position',3,'name',b.name,'item',api.seo_site_base('surf')||path))),
   jsonb_build_object('@type','FAQPage','mainEntity',a)))::text;
 body := '<section class="wrap"><p class="crumbs"><a href="/breaks">Surf regions</a> / <a href="/region/'||api.h(b.region_slug)||'">'||api.h(coalesce(r.name,b.country))||'</a></p>'
  ||'<h1>'||api.h(b.name)||'</h1><p class="where">'||api.h(concat_ws(', ',nullif(b.subregion,''),b.country))||'</p>'
  ||coalesce(left(b.photo_url,0)||'<figure class="ph"><img src="'||api.h(case when b.photo_url ~ '^https?://' then b.photo_url else '/'||ltrim(b.photo_url,'/') end)||'" alt="'||api.h(b.name)||'" loading="eager"><figcaption>Photo: '
     ||case when b.photo_page ~ '^https?://' then '<a href="'||api.h(b.photo_page)||'" rel="noopener nofollow">'||api.h(coalesce(b.photo_attr,'source'))||'</a>' else api.h(coalesce(b.photo_attr,'')) end||'</figcaption></figure>','')
  ||facts
  ||'<p class="cta"><a class="btn" href="/#s/'||api.h(b.slug)||'">Open '||api.h(b.name)||' on the swell globe</a><span>Tide chart, swell direction, dawn patrol times and surf schools. Free, no sign-up.</span></p>'
  ||coalesce('<h2>About the wave</h2><p>'||api.h(nullif(b.note,''))||'</p>','')
  ||coalesce('<h2>Surf schools and shops nearby</h2><ul class="list">'||sch||'</ul>','')
  ||'<h2>Questions about '||api.h(b.name)||'</h2>'||coalesce(faq,'')
  ||coalesce('<h2>Breaks nearby</h2><ul class="list">'||near||'</ul>','')
  ||coalesce('<h2>Also near here</h2><p class="lede">From our other guides: trails, wildlife reserves and surf breaks close by.</p>'||api.xsite_near_html(b.lon,b.lat,'break',b.id),'')
  ||'<p class="more"><a href="/region/'||api.h(b.region_slug)||'">All surf breaks in '||api.h(coalesce(r.name,b.country))||'</a></p></section>';
 return api.seo_page('surf',ttl,d,path,api.seo_site_base('surf')||'/card/break/'||b.slug||'.jpg',ld,body);
end $$;

create or replace function api.seo_surf_region(s text) returns "text/html" language plpgsql stable as $$
declare r surf_regions; n int; ns int; items text; peak text; ttl text; d text; body text;
begin
 select * into r from surf_regions where slug=s;
 if r.slug is null then return api.seo_404('surf','Surf region','/breaks','Browse surf regions'); end if;
 select count(*) into n from surf_spots where region_slug=s; select count(*) into ns from surf_schools where region_slug=s;
 peak := api.seo_months(r.seasons_m,2); r.photo_url := nullif(r.photo_url,'');
 select string_agg('<li><a href="/break/'||slug||'">'||api.h(name)||'</a><span>'||api.h(concat_ws(' · ',country,break_type||' break',level))||'</span></li>','' order by is_featured desc nulls last, country, name) into items
  from (select slug,name,country,break_type,level,is_featured from surf_spots where region_slug=s order by is_featured desc nulls last, is_curated desc nulls last, name limit 900) x;
 ttl := 'Surfing in '||r.name||': '||to_char(n,'FM999,999')||' surf breaks, best season and water temperature | Bro Knows A Spot Surf';
 d := 'Surf guide to '||r.name||': '||to_char(n,'FM999,999')||' breaks'||case when ns>0 then ' and '||to_char(ns,'FM999,999')||' surf schools and shops' else '' end||'.'||coalesce(' Peak season: '||peak||'.','')||coalesce(' Water: '||r.water_temp_c||'.','')||' Free tide charts and swell globe.';
 body := '<section class="wrap"><p class="crumbs"><a href="/breaks">Surf regions</a></p><h1>Surfing in '||api.h(r.name)||'</h1>'
  ||coalesce('<p class="lede">'||api.h(r.tagline)||'</p>','')
  ||coalesce(left(r.photo_url,0)||'<figure class="ph"><img src="'||api.h(case when r.photo_url ~ '^https?://' then r.photo_url else '/'||ltrim(r.photo_url,'/') end)||'" alt="Surfing in '||api.h(r.name)||'" loading="eager"><figcaption>Photo: '
     ||case when r.photo_page ~ '^https?://' then '<a href="'||api.h(r.photo_page)||'" rel="noopener nofollow">'||api.h(coalesce(r.photo_attr,'source'))||'</a>' else api.h(coalesce(r.photo_attr,'')) end||'</figcaption></figure>','')
  ||'<dl class="facts"><div><dt>Surf breaks</dt><dd>'||to_char(n,'FM999,999')||'</dd></div>'
  ||case when ns>0 then '<div><dt>Schools and shops</dt><dd>'||to_char(ns,'FM999,999')||'</dd></div>' else '' end
  ||coalesce('<div><dt>Peak season</dt><dd style="font-size:1.05rem">'||peak||'</dd></div>','')
  ||coalesce('<div><dt>Water</dt><dd style="font-size:1.05rem">'||api.h(r.water_temp_c)||'</dd></div>','')||'</dl>'
  ||'<p class="cta"><a class="btn" href="/#r/'||api.h(r.slug)||'">Open '||api.h(r.name)||' on the swell globe</a><span>Every break on the map with tides and swell. Free, no sign-up.</span></p>'
  ||coalesce('<h2>The surf</h2><p>'||api.h(r.summary)||'</p>','')
  ||coalesce('<h2>When to go</h2><p>'||api.h(r.season_why)||'</p>','')
  ||case when r.typical_swell is not null or r.wetsuit_guide is not null or r.hazards is not null then '<ul class="along">'||coalesce('<li>Typical swell: '||api.h(r.typical_swell)||'</li>','')||coalesce('<li>Wetsuit: '||api.h(r.wetsuit_guide)||'</li>','')||coalesce('<li>Watch for: '||api.h(r.hazards)||'</li>','')||'</ul>' else '' end
  ||'<h2>Surf breaks in '||api.h(r.name)||'</h2><ul class="list">'||coalesce(items,'')||'</ul></section>';
 return api.seo_page('surf',ttl,d,'/region/'||s,r.photo_url,
  jsonb_build_object('@context','https://schema.org','@type','CollectionPage','name','Surfing in '||r.name,'description',d,'url',api.seo_site_base('surf')||'/region/'||s)::text, body);
end $$;

create or replace function api.seo_breaks_hub() returns "text/html" language sql stable as $$
 select api.seo_page('surf','Surf breaks by region around the world | Bro Knows A Spot Surf',
  'Browse '||to_char((select count(*) from surf_spots),'FM999,999')||' surf breaks in '||(select count(*) from surf_regions)||' regions. Best season, tide, wave type and surf schools for each one. Free tide charts.',
  '/breaks',null,null,
  '<section class="wrap"><h1>Surf breaks by region</h1><p class="lede">Pick a coast. Every list links to break pages with season, tide and wave type.</p><ul class="list regions">'
  ||(select string_agg('<li><a href="/region/'||r.slug||'">'||api.h(r.name)||'</a><span>'||to_char(x.n,'FM999,999')||' breaks'||coalesce(' · peak '||api.seo_months(r.seasons_m,2),'')||'</span></li>','' order by x.n desc)
     from surf_regions r join (select region_slug,count(*) n from surf_spots group by 1) x on x.region_slug=r.slug)
  ||'</ul></section>')::"text/html" $$;

-- ---------------------------------------------------------------- sitemaps

create or replace function api.seo_sitemap_part(site text, kind text, n int default 0) returns "application/xml" language plpgsql stable as $$
declare b text := api.seo_site_base(site); u text; sz int := 40000;
begin
 if site='trails' and kind='pages' then
  select '<url><loc>'||b||'/</loc><priority>1.0</priority></url><url><loc>'||b||'/trails</loc><priority>0.9</priority></url><url><loc>'||b||'/data/</loc><priority>0.5</priority></url>'
   ||coalesce(string_agg('<url><loc>'||b||'/region/'||api.slug(collection)||'</loc><priority>0.8</priority></url>',''),'') into u from (select distinct collection from trails where collection is not null) x;
  u := u||'<url><loc>'||b||'/best</loc><priority>0.8</priority></url>'||coalesce((select string_agg('<url><loc>'||b||'/best/'||slug||'</loc><priority>0.8</priority></url>','') from collections where collections.site='trails'),'');
 elsif site='trails' and kind='trails' then
  select string_agg('<url><loc>'||b||'/trail/'||id||'-'||api.slug(name)||'</loc></url>','') into u from (select id,name from trails where named order by id offset n*sz limit sz) x;
 elsif site='wildlife' and kind='pages' then
  select '<url><loc>'||b||'/</loc><priority>1.0</priority></url><url><loc>'||b||'/reserves</loc><priority>0.9</priority></url><url><loc>'||b||'/species</loc><priority>0.9</priority></url>'
   ||coalesce(string_agg('<url><loc>'||b||'/reserves/'||api.slug(country)||'</loc><priority>0.8</priority></url>',''),'') into u from (select distinct country from parks) x;
 elsif site='wildlife' and kind='reserves' then
  select string_agg('<url><loc>'||b||'/reserve/'||id||'-'||api.slug(name)||'</loc></url>','') into u from (select id,name from parks where species_count>0 or story is not null order by id offset n*sz limit sz) x;
 elsif site='wildlife' and kind='species' then
  select string_agg('<url><loc>'||b||'/species/'||taxon_id||'-'||api.slug(case when lower(common_name)<>lower(sci_name) then common_name else sci_name end)||'</loc></url>','') into u
   from (select taxon_id,common_name,sci_name from species_catalog where local_photo is not null and total_obs>=50 order by taxon_id offset n*sz limit sz) x;
 elsif site='surf' and kind='pages' then
  select '<url><loc>'||b||'/</loc><priority>1.0</priority></url><url><loc>'||b||'/breaks</loc><priority>0.9</priority></url>'
   ||coalesce(string_agg('<url><loc>'||b||'/region/'||slug||'</loc><priority>0.8</priority></url>',''),'') into u from surf_regions;
  u := u||'<url><loc>'||b||'/best</loc><priority>0.8</priority></url>'||coalesce((select string_agg('<url><loc>'||b||'/best/'||slug||'</loc><priority>0.8</priority></url>','') from collections where collections.site='surf'),'');
 elsif site='surf' and kind='breaks' then
  select string_agg('<url><loc>'||b||'/break/'||slug||'</loc></url>','') into u from (select slug from surf_spots order by id offset n*sz limit sz) x;
 end if;
 if u is null then perform set_config('response.status','404',true); end if;
 return ('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'||coalesce(u,'')||'</urlset>')::"application/xml";
end $$;

create or replace function api.seo_sitemap_index(site text default 'trails') returns "application/xml" language sql stable as $$
 with k(kind,total) as (
   select 'trails',(select count(*) from trails where named) where site='trails'
   union all select 'reserves',(select count(*) from parks where species_count>0 or story is not null) where site='wildlife'
   union all select 'species',(select count(*) from species_catalog where local_photo is not null and total_obs>=50) where site='wildlife'
   union all select 'breaks',(select count(*) from surf_spots) where site='surf')
 select ('<?xml version="1.0" encoding="UTF-8"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
  ||'<sitemap><loc>'||api.seo_site_base(site)||'/sitemap-pages-0.xml</loc></sitemap>'
  ||coalesce((select string_agg('<sitemap><loc>'||api.seo_site_base(site)||'/sitemap-'||kind||'-'||i||'.xml</loc></sitemap>','' order by kind,i) from k, generate_series(0,greatest(ceil(total/40000.0)::int-1,0)) i where total>0),'')
  ||'</sitemapindex>')::"application/xml" $$;

-- the old single-file address now serves the index
create or replace function api.seo_sitemap() returns "application/xml" language sql stable as $$ select api.seo_sitemap_index('trails') $$;

grant execute on all functions in schema api to web_anon;
notify pgrst, 'reload schema';
