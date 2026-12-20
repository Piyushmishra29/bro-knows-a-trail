-- Crawlable HTML pages and sitemap, rendered in Postgres and served by PostgREST media type handlers.
-- nginx maps /trail/<id>-<slug>, /region/<slug>, /trails and /sitemap.xml to these functions.
do $$ begin
 if not exists (select from pg_type where typname='text/html') then create domain "text/html" as text; end if;
 if not exists (select from pg_type where typname='application/xml') then create domain "application/xml" as text; end if;
end $$;
create or replace function api.h(t text) returns text language sql immutable as $$ select replace(replace(replace(replace(coalesce(t,''),'&','&amp;'),'<','&lt;'),'>','&gt;'),'"','&quot;') $$;
create or replace function api.slug(t text) returns text language sql immutable as $$ select coalesce(nullif(trim(both '-' from lower(regexp_replace(coalesce(t,''),'[^a-zA-Z0-9]+','-','g'))),''),'trail') $$;
create or replace function api.seo_base() returns text language sql immutable as $$ select 'https://trails.broknowsaspot.online' $$;
create or replace function api.seo_kw(n text) returns text language sql immutable as $$ select case when n ~* '\m(trek|trail|hike|walk|path|route|circuit|traverse|way|track|yatra|parikrama)\M' then n else n||' trek' end $$;
create or replace function api.seo_hours(h real) returns text language sql immutable as $$ select case when h is null then null when h<1 then round(h*60)::int||' min' when h>=24 then round(h/7.0)::int||' days' else floor(h)::int||' h'||case when round((h-floor(h))*60)::int>0 then ' '||round((h-floor(h))*60)::int||' min' else '' end end $$;

create or replace function api.seo_shell(title text, descr text, path text, img text, ld text, body text) returns text language sql stable as $$
select '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
 ||'<title>'||api.h(title)||'</title><meta name="description" content="'||api.h(descr)||'">'
 ||'<link rel="canonical" href="'||api.seo_base()||path||'">'
 ||'<meta property="og:type" content="website"><meta property="og:site_name" content="Bro Knows A Trail"><meta property="og:title" content="'||api.h(title)||'"><meta property="og:description" content="'||api.h(descr)||'"><meta property="og:url" content="'||api.seo_base()||path||'">'
 ||'<meta property="og:image" content="'||api.h(coalesce(img,api.seo_base()||'/photos/hero.jpg'))||'"><meta name="twitter:card" content="summary_large_image">'
 ||'<meta name="theme-color" content="#0E120F"><link rel="icon" href="/brand/favicon-cream-32.png" type="image/png"><link rel="stylesheet" href="/seo.css?v=2">'
 ||coalesce('<script type="application/ld+json">'||replace(ld,'</','<\/')||'</script>','')
 ||'</head><body><header class="top"><a class="logo" href="/"><img src="/brand/logo-cream.svg" alt="Bro Knows A Spot" width="220" height="27"></a><nav><a href="/trails">All regions</a><a href="/">Trail map</a></nav></header><main>'
 ||body
 ||'</main><footer class="foot"><p><a href="/">Bro Knows A Trail</a> is the free trail map of Bro Knows A Spot: treks and hikes picked from open data in 100+ countries across Asia, Africa, Europe, the Americas and Oceania.</p><p>Trail data © <a href="https://www.openstreetmap.org/copyright" rel="noopener">OpenStreetMap</a> contributors. Elevation: Mapzen terrain tiles. Check conditions and permits locally before you go.</p><p><a href="/trails">All regions</a> · <a href="/data/">The data</a> · <a href="https://surf.broknowsaspot.online/">Tide charts</a> · <a href="https://broknowsaspot.online/">Trips</a> · <a href="/#about">About</a> · <a href="/#safety">Safety</a> · <a href="/#privacy">Privacy</a></p></footer><script>window.goatcounter={path:function(p){return location.host+p}}</script><script data-goatcounter="https://trails.broknowsaspot.online/stats/count" async src="https://trails.broknowsaspot.online/stats/count.js"></script></body></html>' $$;

create or replace function api.seo_trail(tid int) returns "text/html" language plpgsql stable as $$
declare t trails; n text; kw text; path text; ttl text; d text; facts text; body text; ph record; near text; faq text; faqld text; ld text; hrs text; st geometry; q jsonb := '[]'::jsonb; a text;
begin
 select * into t from trails where id=tid;
 if t.id is null or not coalesce(t.named,false) then
  perform set_config('response.status','404',true);
  return api.seo_shell('Trail not found | Bro Knows A Trail','This trail is not in the map.','/trails',null,null,'<section class="wrap"><h1>Trail not found</h1><p><a class="btn" href="/trails">Browse all regions</a></p></section>');
 end if;
 n := t.name; kw := api.seo_kw(n); path := '/trail/'||t.id||'-'||api.slug(n); hrs := api.seo_hours(t.est_hours); st := st_startpoint(st_geometryn(t.geom,1));
 ttl := kw||': route map, distance and elevation | Bro Knows A Trail';
 d := n||' in '||coalesce(nullif(t.collection,t.country)||', ','')||t.country||': '||round(t.length_km::numeric,1)||' km'||coalesce(', '||t.gain_m||' m of climb','')||coalesce(', about '||hrs,'')||coalesce(', '||lower(t.difficulty),'')||'.'||coalesce(' Best in '||t.best_months||'.','')||' Free route map, GPX download and elevation profile.';
 select thumb,page,author,license into ph from photos where kind='t' and ref_id=t.id order by rank limit 1;
 facts := '<dl class="facts"><div><dt>Distance</dt><dd>'||round(t.length_km::numeric,1)||' km</dd></div>'
  ||coalesce('<div><dt>Climb</dt><dd>'||to_char(t.gain_m,'FM99,999')||' m</dd></div>','')
  ||coalesce('<div><dt>Highest point</dt><dd>'||to_char(t.max_ele,'FM99,999')||' m</dd></div>','')
  ||coalesce('<div><dt>Time</dt><dd>'||hrs||'</dd></div>','')
  ||coalesce('<div><dt>Difficulty</dt><dd>'||api.h(t.difficulty)||'</dd></div>','')
  ||coalesce('<div><dt>Best months</dt><dd>'||api.h(t.best_months)||'</dd></div>','')||'</dl>';
 -- questions people search for, answered from the data
 q := q || jsonb_build_object('q','How long is the '||kw||'?','a','The '||kw||' is '||round(t.length_km::numeric,1)||' km'||case when t.route_type is not null then ' ('||lower(t.route_type)||')' else '' end||coalesce(' with '||t.gain_m||' m of climbing','')||'.'||coalesce(' Most walkers need about '||hrs||'.',''));
 if t.difficulty is not null then q := q || jsonb_build_object('q','How difficult is the '||kw||'?','a','We grade it '||lower(t.difficulty)||', based on distance, total climb'||coalesce(' and gradient (average '||t.avg_grade_pct||'%'||coalesce(', steepest about '||t.max_grade_pct||'%','')||')','')||'.'||coalesce(' It tops out at '||t.max_ele||' m.','')); end if;
 if t.best_months is not null then q := q || jsonb_build_object('q','What is the best time for the '||kw||'?','a','The best months are '||t.best_months||'.'||coalesce(' '||t.best_time_note,'')); end if;
 if t.nearest_town is not null then q := q || jsonb_build_object('q','Where does the '||kw||' start?','a','The start is near '||t.nearest_town||coalesce(' ('||round(t.nearest_town_km::numeric,1)||' km away)','')||', in '||coalesce(t.region||', ','')||t.country||'. The map shows the exact trailhead and gives driving directions.'); end if;
 if t.park_name is not null or t.permit_likely then q := q || jsonb_build_object('q','Do I need a permit for the '||kw||'?','a',coalesce('The route is inside '||t.park_name||'. ','')||'Protected areas often need a permit or entry ticket and some trails close by season, so check with the forest department before you go.'); end if;
 select string_agg('<details><summary>'||api.h(x->>'q')||'</summary><p>'||api.h(x->>'a')||'</p></details>','' ), jsonb_agg(jsonb_build_object('@type','Question','name',x->>'q','acceptedAnswer',jsonb_build_object('@type','Answer','text',x->>'a'))) into faq, a from jsonb_array_elements(q) x;
 select string_agg('<li><a href="/trail/'||x.id||'-'||api.slug(x.name)||'">'||api.h(x.name)||'</a><span>'||round(x.length_km::numeric,1)||' km'||coalesce(' · '||x.gain_m||' m climb','')||coalesce(' · '||x.difficulty,'')||'</span></li>','') into near
  from (select id,name,length_km,gain_m,difficulty from trails x where named and id<>t.id order by x.geom <-> t.geom limit 8) x;
 ld := jsonb_build_object('@context','https://schema.org','@graph',jsonb_build_array(
   jsonb_strip_nulls(jsonb_build_object('@type','TouristAttraction','name',n,'description',d,'url',api.seo_base()||path,'image',ph.thumb,
     'geo',jsonb_build_object('@type','GeoCoordinates','latitude',round(st_y(st)::numeric,5),'longitude',round(st_x(st)::numeric,5)),
     'containedInPlace',jsonb_build_object('@type','Place','name',coalesce(t.collection,t.country)),'isAccessibleForFree',true,'touristType','Hikers')),
   jsonb_build_object('@type','BreadcrumbList','itemListElement',jsonb_build_array(
     jsonb_build_object('@type','ListItem','position',1,'name','Trails','item',api.seo_base()||'/trails'),
     jsonb_build_object('@type','ListItem','position',2,'name',t.collection,'item',api.seo_base()||'/region/'||api.slug(t.collection)),
     jsonb_build_object('@type','ListItem','position',3,'name',n,'item',api.seo_base()||path))),
   jsonb_build_object('@type','FAQPage','mainEntity',a::jsonb)))::text;
 body := '<section class="wrap"><p class="crumbs"><a href="/trails">Trails</a> / <a href="/region/'||api.slug(t.collection)||'">'||api.h(t.collection)||'</a></p>'
  ||'<h1>'||api.h(kw)||'</h1><p class="where">'||api.h(coalesce(t.region||', ','')||case when t.collection<>t.country and position(t.collection in coalesce(t.region,''))=0 then t.collection||', ' else '' end||t.country)||'</p>'
  ||coalesce('<figure class="ph"><img src="'||api.h(ph.thumb)||'" alt="'||api.h(n)||'" loading="eager"><figcaption>Photo: <a href="'||api.h(ph.page)||'" rel="noopener nofollow">'||api.h(ph.author)||', '||api.h(ph.license)||'</a></figcaption></figure>','')
  ||facts
  ||'<p class="cta"><a class="btn" href="/#t/'||t.id||'">Open the route on the map</a>'
  ||'<a class="btn alt" href="/trail/'||t.id||'-'||api.slug(n)||'.gpx" download>Download GPX</a>'
  ||'<a class="btn alt" href="https://www.google.com/maps/dir/?api=1&amp;destination='||round(st_y(st)::numeric,5)||','||round(st_x(st)::numeric,5)||'" rel="noopener" target="_blank">Directions to the start</a>'
  ||'<span>Live map, 3D terrain and elevation profile. The GPX works in Gaia, OsmAnd, Komoot, Strava and most GPS watches. Free, no sign-up.</span></p>'
  ||'<details class="embed"><summary>Embed this map on your site</summary><p>Copy this into your blog or website. The map stays up to date and links back here.</p><textarea readonly rows="3" onclick="this.select()" aria-label="Embed code">'
  ||api.h('<iframe src="'||api.seo_base()||'/embed/trail/'||t.id||'" width="100%" height="420" style="border:0;border-radius:12px" loading="lazy" title="'||n||' map"></iframe>')||'</textarea></details>'
  ||'<h2>About the route</h2><p>'||api.h(coalesce(nullif(t.description,''),'A '||round(t.length_km::numeric,1)||' km '||coalesce(lower(t.route_type)||' ','')||'route'||coalesce(' that climbs '||t.gain_m||' m','')||coalesce(', from about '||t.min_ele||' m to '||t.max_ele||' m','')||'.'))||coalesce(' '||api.h(t.terrain_note),'')||'</p>'
  ||coalesce('<p>'||api.h(t.story)||coalesce(' <a href="'||api.h(t.wiki_url)||'" rel="noopener nofollow">Wikipedia</a> (CC BY-SA).','')||'</p>','')
  ||'<ul class="along">'||coalesce('<li>Surface: '||api.h(t.surface)||'</li>','')||coalesce('<li>Total descent: '||t.descent_m||' m</li>','')
  ||case when coalesce(t.water_count,0)+coalesce(t.camp_count,0)+coalesce(t.viewpoint_count,0)>0 then '<li>Mapped along the way: '||concat_ws(', ',nullif(t.water_count,0)||' water point'||case when t.water_count>1 then 's' else '' end,nullif(t.camp_count,0)||' campsite'||case when t.camp_count>1 then 's' else '' end,nullif(t.viewpoint_count,0)||' viewpoint'||case when t.viewpoint_count>1 then 's' else '' end)||'</li>' else '' end
  ||coalesce('<li>Nearest village: '||api.h(t.nearest_town)||'</li>','')||'</ul>'
  ||coalesce((select '<h2>Latest reports from walkers</h2><ul class="list">'||string_agg('<li><span>'||api.h(coalesce(nullif(array_to_string(array(select api.report_label(x) from json_array_elements_text(r->'tags') x),', '),''),'Report'))
      ||coalesce(': '||api.h(r->>'note'),'')||'</span><span>walked '||api.h(r->>'walked')||'</span></li>','')||'</ul>'
     from (select r from json_array_elements(api.trail_reports(t.id)) r limit 5) z having count(*)>0),'')
  ||'<h2>Questions about the '||api.h(kw)||'</h2>'||coalesce(faq,'')
  ||coalesce('<h2>Trails nearby</h2><ul class="list">'||near||'</ul>','')
  ||coalesce('<h2>Also near here</h2><p class="lede">From our other guides: trails, wildlife reserves and surf breaks close by.</p>'||api.xsite_near_html(st_x(st),st_y(st),'trail',t.id),'')
  ||'<p class="more"><a href="/region/'||api.slug(t.collection)||'">All treks and hikes in '||api.h(t.collection)||'</a> · <a href="/best">Best treks near Bangalore, Mumbai, Pune and more</a></p></section>';
 return api.seo_shell(ttl,d,path,api.seo_base()||'/card/trail/'||t.id||'.jpg',ld,body);
end $$;

create or replace function api.seo_region(s text) returns "text/html" language plpgsql stable as $$
declare c text; cn text; nt int; km int; nn int; np int; items text; subs text; ttl text; d text; ld text; body text; img text;
begin
 select collection into c from (select distinct collection from trails) x where api.slug(collection)=s limit 1;
 if c is null then perform set_config('response.status','404',true);
  return api.seo_shell('Region not found | Bro Knows A Trail','This region is not in the map.','/trails',null,null,'<section class="wrap"><h1>Region not found</h1><p><a class="btn" href="/trails">Browse all regions</a></p></section>'); end if;
 select count(*), round(sum(length_km))::int, count(*) filter (where named), max(country) into nt,km,nn,cn from trails where collection=c;
 select count(*) into np from places where collection=c;
 select string_agg('<li><a href="/trail/'||id||'-'||api.slug(name)||'">'||api.h(name)||'</a><span>'||round(length_km::numeric,1)||' km'||coalesce(' · '||gain_m||' m climb','')||coalesce(' · '||difficulty,'')||coalesce(' · best '||best_months,'')||'</span></li>','' order by score desc nulls last, length_km desc) into items
  from (select * from trails where collection=c and named order by score desc nulls last, length_km desc limit 400) x;
 select string_agg(api.h(region)||' ('||n||')',', ' order by n desc) into subs from (select region,count(*) n from trails where collection=c and region is not null group by 1 order by 2 desc limit 12) x;
 select thumb into img from photos p join trails t on p.kind='t' and p.ref_id=t.id where t.collection=c and t.named order by t.score desc nulls last, p.rank limit 1;
 ttl := 'Treks and hikes in '||c||': '||to_char(nt,'FM999,999')||' trails with maps | Bro Knows A Trail';
 d := 'Every trek, hike and walking trail we could map in '||c||': '||to_char(nt,'FM999,999')||' trails, '||to_char(km,'FM9,999,999')||' km, '||nn||' named routes with distance, climb, difficulty and best season. Free maps and GPX.';
 ld := jsonb_build_object('@context','https://schema.org','@type','CollectionPage','name','Treks and hikes in '||c,'description',d,'url',api.seo_base()||'/region/'||s)::text;
 body := '<section class="wrap"><p class="crumbs"><a href="/trails">Trails</a></p><h1>Treks and hikes in '||api.h(c)||'</h1>'
  ||'<p class="lede">'||to_char(nt,'FM999,999')||' trails covering '||to_char(km,'FM9,999,999')||' km'||case when np>0 then ', and '||to_char(np,'FM999,999')||' peaks, waterfalls and forts' else '' end||'. Each one has its distance, climb and elevation profile worked out.</p>'
  ||'<p class="cta"><a class="btn" href="/#r/'||api.h(replace(c,' ','%20'))||'">Open '||api.h(c)||' on the map</a><span>Filter by length, climb and difficulty. Free, no sign-up.</span></p>'
  ||coalesce('<h2>Where the trails are</h2><p>'||subs||'.</p>','')
  ||coalesce('<h2>Named treks and hikes in '||api.h(c)||'</h2><ul class="list">'||items||'</ul>','<p>No named routes here yet. The map still shows every mapped footpath.</p>')
  ||'</section>';
 return api.seo_shell(ttl,d,'/region/'||s,img,ld,body);
end $$;

create or replace function api.seo_hub() returns "text/html" language sql stable as $$
 select api.seo_shell('Treks and hikes by region across 103 countries | Bro Knows A Trail',
  'Browse '||to_char((select count(*) from trails),'FM999,999')||' mapped trails by state and country. Distance, climb, difficulty and best season for every named trek. Free maps and GPX.',
  '/trails',null,null,
  '<section class="wrap"><h1>Treks and hikes by region</h1><p class="lede">Pick a state or country. Every list links to route pages with distance, climb, difficulty and best season.</p><ul class="list regions">'
  ||(select string_agg('<li><a href="/region/'||api.slug(collection)||'">'||api.h(collection)||'</a><span>'||to_char(n,'FM999,999')||' trails · '||to_char(km,'FM9,999,999')||' km'||case when nn>0 then ' · '||nn||' named routes' else '' end||'</span></li>','' order by km desc)
     from (select collection,count(*) n,round(sum(length_km))::int km,count(*) filter (where named) nn from trails where collection is not null group by 1) x)
  ||'</ul></section>')::"text/html" $$;

-- sitemaps live in seo_sites.sql: one index per site, files of 40,000 addresses each
grant execute on all functions in schema api to web_anon;
notify pgrst, 'reload schema';
