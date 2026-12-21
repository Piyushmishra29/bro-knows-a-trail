-- Park names (#151): typos, doubled spaces, and German names used outside German-speaking countries.
-- Source of each new name: dewiki = German Wikipedia's English language link for the old (German) name,
-- wikidata = English label of the Wikidata item whose German label is the old name,
-- known = the park's official English name, set by hand where neither lookup matched exactly.
-- Renames are by park id and only apply while the old name is still there, so the file is safe to run again.
-- Every table that copies a park name (trails, archive, places, curation, held counts) follows the rename.
-- Afterwards: select refresh_site_lists(); and clear the nginx api cache on the live server.

begin;

create temp table _rn (id int primary key, old text not null, new text not null, src text not null) on commit drop;
insert into _rn values
-- typos
(395,    'Hemis Naional Park', 'Hemis National Park', 'typo'),
(486,    'Kanha Nationalpark', 'Kanha National Park', 'typo'),
(158551, 'Big Colewa Bayou Wildife Management Area', 'Big Colewa Bayou Wildlife Management Area', 'typo'),
(159367, 'Happy Hollow Wildlfe Management Area', 'Happy Hollow Wildlife Management Area', 'typo'),
-- German names
(51005,  'Kluane-Nationalpark', 'Kluane National Park and Reserve', 'dewiki'),
(35343,  'Naturpark Biokovo', 'Biokovo Nature Park', 'dewiki'),
(34944,  'Naturpark Telašćica', 'Telašćica Nature Park', 'dewiki'),
(34751,  'Naturpark Učka', 'Učka Nature Park', 'wikidata'),
(35372,  'Nationalpark Una', 'Una National Park', 'known'),
(34937,  'Naturpark Bärenberg', 'Medvednica Nature Park', 'known'),
(35340,  'Naturpark Sichelgebirge und die Samobor-Berge', 'Žumberak - Samobor Hills Nature Park', 'known'),
(230095, 'Nationalpark Cevennen', 'Cévennes National Park', 'dewiki'),
(231051, 'Nationalpark Pyrenäen', 'Pyrénées National Park', 'dewiki'),
(231613, 'Regionaler Naturpark Ardennen', 'Ardennes Regional Natural Park', 'dewiki'),
(231907, 'Regionaler Naturpark Haut-Languedoc', 'Haut-Languedoc Regional Natural Park', 'dewiki'),
(231575, 'Regionaler Naturpark Alpillen', 'Alpilles Regional Natural Park', 'wikidata'),
(231758, 'Regionaler Naturpark Doubs-Horloger', 'Doubs Horloger Regional Natural Park', 'wikidata'),
(230927, 'Regionaler Naturpark Luberon', 'Luberon Regional Natural Park', 'wikidata'),
(231930, 'Regionaler Naturpark Nordvogesen', 'Northern Vosges Regional Natural Park', 'wikidata'),
(230815, 'Regionaler Naturpark Perche', 'Perche Regional Natural Park', 'wikidata'),
(230850, 'Regionaler Naturpark Belchen der Vogesen', 'Ballons des Vosges Regional Natural Park', 'known'),
(231290, 'Regionaler Naturpark Vulkane der Auvergne', 'Volcans d''Auvergne Regional Natural Park', 'known'),
(231896, 'Meeresnaturpark der Gironde-Mündung und des Pertuis-Meeres', 'Gironde Estuary and Pertuis Sea Marine Nature Park', 'known'),
(222045, 'Nationales Jagd- und Wildtierschutzgebiet von Lützelstein', 'La Petite-Pierre National Hunting and Wildlife Reserve', 'known'),
(227626, 'Naturschutzgebiet Delmer Rücken', 'Côte de Delme Nature Reserve', 'known'),
(221579, 'Naturschutzgebiet der Felsen und Torfmoore des Bitscherlandes', 'Rocks and Peat Bogs of the Pays de Bitche Nature Reserve', 'known'),
(41329,  'Nationalpark Prespes', 'Prespa National Park', 'wikidata'),
(41767,  'Naturpark Skouries-Kasteli-Kakavos (Megali Panagia-Gomati-Stagira-Ierissos)', 'Skouries-Kasteli-Kakavos Nature Park (Megali Panagia-Gomati-Stagira-Ierissos)', 'known'),
(41770,  'Naturschutzgebiet Chavrias Arnea und Megali Panagia', 'Chavrias Arnea and Megali Panagia Nature Reserve', 'known'),
(2713,   'Wildschutzgebiet Schildkröteninseln', 'Turtle Islands Park', 'known'),
(3182,   'Wildschutzgebiet Schildkröteninseln', 'Turtle Islands Wildlife Sanctuary', 'known'),
(50321,  'Nationalpark Pico de Orizaba', 'Pico de Orizaba National Park', 'wikidata'),
(3447,   'Mangetti-Nationalpark', 'Mangetti National Park', 'dewiki'),
(3485,   'Mudumu-Nationalpark', 'Mudumu National Park', 'dewiki'),
(3427,   'Nkasa-Rupara-Nationalpark', 'Nkasa Rupara National Park', 'dewiki'),
(3400,   'Okonjima-Naturschutzgebiet', 'Okonjima Nature Reserve', 'known'),
(42435,  'Naturschutzgebiet der Formigas-Inseln', 'Formigas Islets Nature Reserve', 'known'),
(153230, 'Naturschutzgebiet "Saporoschskaja-Tamanski"', 'Zaporozhsko-Tamansky Nature Reserve', 'known'),
(171304, 'Sebescher Nationalpark', 'Sebezhsky National Park', 'known'),
(171507, 'Wischtynezki-Naturpark', 'Vishtynetsky Nature Park', 'known'),
(36185,  'Regionales Naturschutzgebiet Monte Orsario', 'Monte Orsario Regional Nature Reserve', 'known'),
(6613,   'Camdeboo-Nationalpark', 'Camdeboo National Park', 'dewiki'),
(7404,   'Naturschutzgebiet Anysberg', 'Anysberg Nature Reserve', 'known'),
(5092,   'Naturschutzgebiet Gamkaberg', 'Gamkaberg Nature Reserve', 'known'),
(6438,   'Naturschutzgebiet Kogelberg', 'Kogelberg Nature Reserve', 'known'),
(5845,   'Naturschutzgebiet Steenbras', 'Steenbras Nature Reserve', 'known'),
(5970,   'Naturschutzgebiet Swartberg', 'Swartberg Nature Reserve', 'known'),
(5118,   'Naturschutzgebiet Towerkop', 'Towerkop Nature Reserve', 'known'),
(137884, 'Naturpark Duratón-Flussschluchten', 'Hoces del Río Duratón Natural Park', 'known'),
(139734, 'Naturpark Sierra Morena bei Sevilla', 'Sierra Norte de Sevilla Natural Park', 'known'),
(3723,   'Arusha-Nationalpark', 'Arusha National Park', 'dewiki'),
(3908,   'Tarangire-Nationalpark', 'Tarangire National Park', 'dewiki'),
(62437,  'Joshua-Tree-Nationalpark', 'Joshua Tree National Park', 'dewiki'),
(55440,  'Katmai-Nationalpark', 'Katmai National Park and Preserve', 'dewiki'),
(61714,  'Kings-Canyon-Nationalpark', 'Kings Canyon National Park', 'known'),
(61713,  'Sequoia-Nationalpark', 'Sequoia National Park', 'known'),
(61551,  'White-Sands-Nationalpark', 'White Sands National Park', 'dewiki'),
(55381,  'Wrangell-St.-Elias-Nationalpark', 'Wrangell-St. Elias National Park and Preserve', 'dewiki'),
(59815,  'Yellowstone-Nationalpark', 'Yellowstone National Park', 'dewiki'),
(58239,  'Nationalpark Kanalinseln', 'Channel Islands National Park', 'known'),
(61540,  'Nationalpark Nordkaskaden', 'North Cascades National Park', 'known'),
(61751,  'Nationalpark Tal des Todes', 'Death Valley National Park', 'known'),
(62959,  'Yosemite Nationalpark', 'Yosemite National Park', 'known');

-- doubled spaces anywhere
insert into _rn select id, name, regexp_replace(trim(name), '\s{2,}', ' ', 'g'), 'spaces'
from parks where name ~ '\s{2,}' or name <> trim(name)
on conflict (id) do nothing;

-- only rows still carrying the old name
create temp table _go on commit drop as
select r.id, r.old, r.new, p.country from _rn r join parks p on p.id = r.id and p.name = r.old;

-- skip a rename whose new name already belongs to another park in the same country: that park is a
-- duplicate record, and renaming would merge two trail lists. Duplicates need their own clean-up.
select 'skipped (duplicate park)', g.id, g.old, p.id from _go g join parks p on p.country = g.country and p.name = g.new and p.id <> g.id;
delete from _go g using parks p where p.country = g.country and p.name = g.new and p.id <> g.id;

update parks p set name = g.new from _go g where g.id = p.id;
update trails t set park_name = g.new from _go g where t.park_name = g.old and t.country = g.country;
update trails_archive t set park_name = g.new from _go g where t.park_name = g.old and t.country = g.country;
update places t set park_name = g.new from _go g where t.park_name = g.old and t.country = g.country;
update park_held t set park_name = g.new from _go g where t.park_name = g.old and t.country = g.country;
update trail_curation t set pname = g.new from _go g where t.pname = g.old and t.country = g.country;

select 'renamed', count(*) from _go;
commit;
