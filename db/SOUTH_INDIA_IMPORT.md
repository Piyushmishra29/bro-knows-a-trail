# South India Trail Expansion (Wave 1 + Wave 2 — Pushed to PostGIS `trails` DB)

**Date:** 2026-12-18  
**Status:** Live in `public.trails` (**67,348 total trails / 154,853 km**), DEM elevation profiles populated, `api.sql` re-applied (`named`, `score`, `trails_major`), and `tiles`, `api`, `web` restarted.

## What was pushed into `public.trails`
Combined **+7,264 new South India trails (+19,658 km)** extracted from local `india-latest.osm.pbf` + `osm_ways` and filtered with Terrarium DEM elevation/climb so flat plain farm roads and urban streets are excluded:

### Wave 1 (+3,848 trails · +12,693 km)
- **`osm hiking route`** (+41 · 198 km · avg 432 m climb): Official OSM `route=hiking/foot/mountaineering` relations (*Subramanya to Kumara Parvatha*, *Valikunja*, *Nandi One*, *Skandagiri*, *Savanadurga*, *Madhugiri Fort*, *Tadiandmol Peak*, *Merthigudda*, *Agasthyakoodam Trail*, *Velliangiri Climb*, *Paderu 50K Ultribe*, etc.)
- **`osm footpath`** (+806 · 1,057 km): Rescued rural South India paths/footways dropped by `osm_paths.sql` (`access=no + foot=yes/permissive/permit`, `mtb:scale`-tagged trails, rural unpaved footways; description ends with `(South India scan)`)
- **`forest track`** (+3,001 · 11,438 km): High-signal forest/shola/reserve and high-climb unpaved `highway=track` routes (`gain_m >= 80`, or `max_ele >= 700 & gain_m >= 40`, or slope `>= 4.5%`, or explicit trail/grade4-5)

### Wave 2 (+3,416 trails · +6,965 km; description ends with `(South India Wave 2)`)
- **Unpaved / rough `highway=unclassified` & `service` hill/forest dirt tracks** (+353 · 1,788 km · avg **141 m climb**)
- **Foothill, coffee-estate, highland (`>= 550 m`), near-POI & short forest `highway=track` routes** (+2,932 · 5,128 km)
- **Short steep / waterfall / peak footpaths (`0.25–0.55 km`)** (+131 · 49 km · avg 40 m climb)

## Before → After South India Totals (Live)

| Area | Before | Live Now | Total km (Before → Now) |
|---|---:|---:|---:|
| **Karnataka** | 819 | **2,894** | 1,320 → **7,377 km** (5.6×) |
| ↳ **Coorg / Kodagu** | 94 | **215** | 129 → **578 km** (4.5×) |
| ↳ **Chikmagalur** | 76 | **410** | 180 → **1,009 km** (5.6×) |
| **Kerala** | 1,277 | **2,824** | 1,491 → **4,930 km** |
| **Tamil Nadu** | 681 | **2,112** | 1,026 → **4,706 km** |
| **Andhra Pradesh** | 614 | **1,704** | 1,132 → **4,730 km** |
| **Telangana** | 262 | **716** | 521 → **2,262 km** |
| **Goa** | 200 | **690** | 258 → **1,392 km** |
| **Puducherry** | 13 | **20** | 27 → **36 km** |

## Scripts Added
- `db/south_india_stage.py`, `db/south_india_filter.sql`, `db/south_india_elev_publish.py` (Wave 1)
- `db/south_india_wave2.py` (Wave 2 — self-contained staging, DEM filter, publish, and cleanup)

## Note for Rebuilds / Other Agents
- All temporary `si_*` and `si2_*` staging tables have been dropped.
- Existing `trails`, `places`, `photos`, `features`, and `merge_named.sql` were left intact.
- If `db/build.sh` is re-run from scratch, re-run Wave 1 & Wave 2 afterward if you want to retain these +7,264 South India trails.

---

## Wave 3: North Himalayas, Northeast India & Cambodia (+9,034 trails · +44,641 km · +567 Cambodia places)

**Scripts Added:**
- `db/wave3_him_ne_cambodia.py` (North Himalayas, Northeast India + Darjeeling, and Cambodia trails + POIs)
- `db/wave3_arunachal.py` (Arunachal Pradesh rescue — `osm_state` had no `IN-AR` polygon, which had dropped nearly all Arunachal OSM trails!)

### What Wave 3 Pushed into `public.trails` & `public.places`
- **North Himalayas (+4,075 trails · +24,205 km, including 742 official OSM hiking route relations averaging 1,357 m climb!)**:
  - **Himachal Pradesh**: 1,429 → **2,892** trails (4,990 → **12,061 km**, +281 official OSM routes incl. *Sach Pass*, *Deo Tibba*, *Barsheni to Mud / Pin Parvati*, *Shrikhand Mahadev*, *Kaliheni Pass*, *Kullu to Aut via Prashar Lake*, *Bhrigu Lake*)
  - **Uttarakhand**: 1,286 → **2,326** trails (5,059 → **11,990 km**, +232 official OSM routes incl. *Jhinji to Wan*, *Kathi to Sundardhunga*, *Taluka to Hanuman Chatti*, *Ransi to Hanumanchatti*, *Brahmatal*)
  - **Jammu and Kashmir**: 500 → **1,611** trails (1,922 → **7,196 km**, +100 official OSM routes incl. *Pir Panjal Traverse*, *Trans Jammu Traverse*)
  - **Ladakh**: 659 → **1,120** trails (3,406 → **8,336 km**, +129 official OSM routes incl. *Stok to Tsomoriri*, *Rangdum to Kanji*, *Sarchu to Tsazar*, *Itchu to Drass*)
- **Northeast India (+2,440 trails · +8,541 km)**:
  - **Arunachal Pradesh**: 17 → **613** trails (105 → **1,761 km**, **36×!** — rescued after fixing missing `IN-AR` boundary)
  - **Mizoram**: 813 → **1,366** trails (1,396 → **3,256 km**)
  - **Assam (hills)**: 466 → **681** trails (750 → **1,625 km**)
  - **Sikkim**: 357 → **574** trails (583 → **1,263 km**, incl. *Goecha La Trek*)
  - **Manipur**: 53 → **426** trails (125 → **1,858 km**, **8×!**)
  - **Meghalaya**: 88 → **331** trails (198 → **919 km**, **3.8×!**, +12 official OSM routes)
  - **Nagaland**: 124 → **299** trails (281 → **977 km**, **2.4×!**)
  - **North Bengal (Darjeeling/Kalimpong)**: +58 trails (+288 km)
  - **Tripura**: 19 → **29** trails (24 → **55 km**)
- **Cambodia — NEW 5th Country! (+2,519 trails · +11,895 km · +567 POIs in `public.places`)**:
  - 6 official OSM hiking routes, 630 rural/jungle footpaths, and 1,883 Cardamom/Bokor/Kulen/Virachey/Mondulkiri/Ratanakiri/Kirirom forest & hill tracks across 25 provinces, plus 567 DEM-elevated POIs (peaks, waterfalls, viewpoints, historic forts/ruins).

### New Database Totals (Live)
- **76,382 trails** (**199,494 km**) across **5 countries** (`Nepal`, `India`, `Sri Lanka`, `Bhutan`, `Cambodia`)
- `api.sql` re-applied and `tiles`, `api`, `web` restarted.

---

## Factual Text, Terrain & Best-Time Enrichment (Zero Fake Info)

**Scripts Added:**
- `db/enrich_climate.py` — 100% real **NASA POWER 30-year monthly climatology** (public domain, 401 1°-grid cells cached in `db/data/climate/`), altitude-adjusted (`-6.5 °C / 1000 m`) to each trail/place's real DEM elevation.
- `db/enrich_wikipedia.py` — Geo-verified human-written **Wikipedia** intros + URLs (CC BY-SA, cached in `db/data/wiki/wiki_cache.json`). Strict coordinate + non-disambiguation + geographic-keyword verification; trails passing within 1.5 km of a verified Wikipedia landmark also link it with explicit attribution (`Landmark along/near this route — <Title>: ...`).
- `db/enrich_terrain_parks.py` — Extracts 1,809 named National Parks / Wildlife Sanctuaries / Tiger Reserves / Reserve Forests from OSM, matches real OSM `surface` & `sac_scale` tags, and generates a measured `terrain_note` ("what the trail is like") strictly from DEM steepness/pitch, OSM tags, park overlap, and mapped landmarks/features.

### New Columns Populated & Exposed in `db/api.sql`
- **`trails`** (all **76,382** rows):
  - `best_months` (76,382/76,382) & `best_time_note` (76,382/76,382) & `climate_monthly` (`jsonb` 12 monthly `[min_c, max_c, rain_mm]`)
  - `terrain_note` (76,382/76,382) — measured steepness/pitch, elevation span, OSM surface/SAC grade, park/permit note, and nearby mapped landmarks/features
  - `park_name` (4,248 trails) & `surface` (9,905 trails)
  - `story`, `wiki_title`, `wiki_url` (**1,765 trails** — 202 direct + 1,563 geo-linked nearby verified landmarks)
- **`places`** (all **21,012** rows):
  - `best_months`, `best_time_note`, `climate_monthly` (21,012/21,012)
  - `park_name` (2,836 places)
  - `story`, `wiki_title`, `wiki_url` (**1,156 places**)

### Exposed in PostgREST (`db/api.sql` updated & `api` restarted)
- `api.card(t)` / `api.pcard(p)`: added `best_months`, `park`
- `api.trail(tid)`: added `story`, `wiki_title`, `wiki_url`, `terrain_note`, `park_name`, `surface`, `best_months`, `best_time_note`, `climate_monthly`
- `api.place(pid)`: added `story`, `wiki_title`, `wiki_url`, `park_name`, `best_months`, `best_time_note`, `climate_monthly`
- `db/web/app.js` was intentionally NOT touched so Claude can wire these new fields cleanly into the UI.

---

## Wave 4 + Mappable `public.parks` Layer + Deep Metrics & Wikivoyage Guides (Live)

**Scripts Added:**
- `db/build_parks.py` — persistent, vector-tile-ready **`public.parks`** table across all 5 countries
- `db/wave4_rest_and_relations.py` — Wave 4 trails (+6,298 trails / +26,467 km)
- `db/enrich_deep_metrics.py` — extra measured trail metrics + **`public.region_guides`** (Wikivoyage CC BY-SA) + park Wikipedia story inheritance

### 1. New Vector-Tile Layer: `public.parks` (Live on `pg_tileserv`: `tiles/public.parks/{z}/{x}/{y}.pbf`)
- **1,472 National Parks, Wildlife Sanctuaries, Tiger Reserves, Conservation Areas, Reserve Forests & Named Forests** covering **370,702 km²** across all 5 countries (**507** with geo-verified Wikipedia stories):
  - **India**: 1,083 parks/reserves (256,012 km², 440 wiki stories, 3,679 trails inside)
  - **Sri Lanka**: 221 parks/reserves (13,338 km², 436 trails)
  - **Nepal**: 106 parks/conservation areas (31,442 km², 2,343 trails)
  - **Cambodia**: 51 parks/wildlife sanctuaries (63,459 km², 1,065 trails)
  - **Bhutan**: 11 national parks/reserves (6,451 km², 117 trails)
- New PostgREST RPCs in `db/api.sql`:
  - `api.parks(x1, y1, x2, y2, c, k, coll, lim)` — list parks/reserves in viewport or by country/kind/collection
  - `api.park(pid)` — full park detail with Wikipedia story, area, operator, website, and top 20 trails & places inside it
  - `api.region_guide(coll)` — Wikivoyage CC BY-SA summary for any state/region/country (`public.region_guides`, 20 guides)

### 2. Wave 4 Trails (+6,298 trails · +26,467 km)
- **Sri Lanka**: +2,060 trails (+6,380 km, incl. 24 official OSM routes — full 22-stage Pekoe Trail)
- **Nepal**: +1,141 trails (+5,200 km, incl. 102 official Himalayan OSM routes, avg 3,363 m climb)
- **Maharashtra / Sahyadris**: +966 trails (+5,530 km, incl. 284 official OSM routes — Epic Sahyadri Trail 40 stages, Rajmachi, Makarandgad, etc.)
- **Central/West/East India** (MP, RJ, GJ, OD, UP, WB, etc.): +2,080 hill/park trails
- **Bhutan**: +51 trails (+819 km, incl. 18 official OSM routes, avg 2,793 m climb)

### 3. Extra Measured Trail Metrics Exposed in `api.trail(tid)` & `api.card(t)`
- `descent_m`, `avg_grade_pct`, `max_grade_pct` (100% of trails)
- `nearest_town`, `nearest_town_km` (**79,846 trails** — nearest mapped basecamp village/town)
- `water_count` (10,735 trails with water), `camp_count` (4,424 trails with shelters/camps), `viewpoint_count`
- `permit_likely` (**5,501 trails** inside NPs/WLS/Tiger Reserves/Reserve Forests)
- Verified Wikipedia `story` now covers **6,739 trails** and **4,884 places** (direct + nearby landmark + park story inheritance, all transparently attributed).

### Final Live Database Totals
- **82,680 trails** (**225,961 km**): Nepal 38,761 · India 32,823 · Sri Lanka 5,531 · Bhutan 3,046 · Cambodia 2,519
- **21,012 places** · **1,472 mappable parks/reserves** · **20 Wikivoyage regional guides**
- `tiles`, `api`, and `web` restarted and verified live.


---

## Wave 5 + Wave 6 Expansion & Website Update (2026-12-19)

### Live Database Totals (verified via `psql` + `http://localhost:8796`)
- **`public.trails`**: **161,388 trails** (**613,377 km**) across **8 countries** (up from 82,680 / 225,963 km):
  - **India**: **61,892** trails (**291,512 km** · 3,440 named · 4,028 stories · 5,143 in parks · 3,564 with photos)
  - **Nepal**: **48,682** trails (**118,189 km** · 916 named · 2,751 stories · 2,723 in parks · 1,398 with photos)
  - **Vietnam** *(new)*: **16,134** trails (**46,448 km** · 86 named · 228 in parks)
  - **Thailand** *(new)*: **14,344** trails (**88,021 km** · 134 named · 1,526 in parks)
  - **Sri Lanka**: **6,991** trails (**15,820 km** · 165 named · 396 stories · 467 in parks · 237 with photos)
  - **Laos** *(new)*: **6,981** trails (**28,598 km** · 27 named · 821 in parks)
  - **Bhutan**: **3,611** trails (**10,905 km** · 126 named · 158 stories · 131 in parks · 133 with photos)
  - **Cambodia**: **2,753** trails (**13,885 km** · 15 named · 692 stories · 1,124 in parks)
- **`public.places`**: **25,982** rows (incl. Thailand +2,479, Vietnam +1,400, Laos +1,091), **0** NULL `climate_monthly`
- **`public.parks`**: **1,997** protected areas covering **553,909 km²** (incl. Thailand +396, Vietnam +94, Laos +35)
- **`public.region_guides`**: **30** English Wikivoyage guides (CC BY-SA)
- **`public.photos`**: **21,242** rows (**5,332** trails with photos, **+4,554** added incrementally without dropping `photos`, `photo_cats`, `photo_score`, or `photos_rejected`)
- **`public.trails_major`**: **44,251** rows (refreshed by `api.sql`)
- **Enrichment coverage**: **0** NULL `climate_monthly`, **0** NULL `terrain_note`, **0** NULL `best_months`, **161,087** with `nearest_town`, **12,163** linked to `public.parks`, **8,025** trails with Wikipedia/park stories.

### India Highlights (Before → Now: 32,823 → 61,892 trails, +29,069 / +185,385 km)
- **Maharashtra**: 2,797 → **7,912** (+5,115 · 41,950 km · 793 named incl. all 40 Epic Sahyadri Trail stage names)
- **Kerala**: 2,831 → **7,084** (+4,253 · 24,943 km)
- **Karnataka**: 2,896 → **5,494** (+2,598 · 22,057 km · 184 named incl. 15/23 official Karnataka Forest Dept treks)
- **Himachal Pradesh**: 2,892 → **4,728** (+1,836 · 21,729 km)
- **Uttarakhand**: 2,331 → **3,852** (+1,521 · 19,995 km)
- **Tamil Nadu**: 2,113 → **3,720** (+1,607 · 18,853 km · 86 named incl. 17/44 official Trek Tamil Nadu trails)
- **Jammu & Kashmir**: 1,613 → **3,099** (+1,486 · 14,218 km)
- **Andhra Pradesh**: 1,707 → **2,781** (+1,074) · **Mizoram**: 1,366 → **2,231** (+865) · **Odisha**: 580 → **1,435** (+855) · **Meghalaya**: 331 → **834** (+503) · **Arunachal Pradesh**: 613 → **1,055** (+442) · **Sikkim**: 574 → **1,011** (+437) · **Andaman & Nicobar**: 36 → **265** (+229)

### Scripts Added
- `db/wave5_india_deep_trails.py` & `db/wave5_finish_publish.py` — untapped steps/bridleway/via_ferrata, OSM trail relations, Andaman & Nicobar, East/Central/West India unpaved tracks (+7,115 India trails, +67,643 km)
- `db/wave6_mh_ka_india_deep.py` — deep Maharashtra, Karnataka & All-India unpaved ways (+7,322 India trails, +27,086 km)
- `db/wave6_region_scale.py` — Nepal (+9,921), Sri Lanka (+1,460), Bhutan (+565), Cambodia (+234), Thailand (+14,336), Vietnam (+16,125), Laos (+6,980)
- `db/wave6_finish_150k.py` — SEA OSM hiking relations (+18) + remaining India hill/mountain tracks (+14,632, +90,653 km)
- `db/import_sea_parks_places.py` — Thailand/Vietnam/Laos protected areas (+525) & POIs (+4,970)
- `db/wave5_verified_curated.py` — Epic Sahyadri Trail (40 stages), Karnataka Forest Dept (`aranyavihaara.karnataka.gov.in`, 15/23 matched), Trek Tamil Nadu (`trektamilnadu.com`, 17/44 matched), OSM rich tags (1,049 enriched), +371 primary landmark trail promotions
- `db/enrich_incremental_all.py` & `db/finish_enrichment_fast.py` — NASA POWER 30-yr climate (100%), parks linking + hash-join counts + park story inheritance, `terrain_note`/grades/counts (100%), per-country GiST KNN `nearest_town`, SE Asia places parks/climate
- `db/enrich_wikipedia_india_deep.py` — OSM wiki hints + geo-verified India Wikipedia stories + Wikivoyage guides (total 30)
- `db/photos_incremental.py` — incremental cached Wikimedia Commons photo match (+4,554 photos on +2,189 trails)

### Website Updates Applied (local `http://localhost:8796` verified live)
- Added verified CC Wikimedia Commons cover photos: `db/web/photos/r-th.jpg` (+`.webp`), `r-vn.jpg` (+`.webp`), `r-lao.jpg` (+`.webp`) (`r-la.jpg` Ladakh untouched) and updated `db/web/photos/credits.json`.
- `db/web/app.js` — added `r-th`, `r-vn`, `r-lao` to `PHOTOS` and `Thailand`, `Vietnam`, `Laos` to `RPH`.
- `db/web/index.html` — updated `<title>`, meta/OG/JSON-LD (`161,000+` trails / `613,000+ km`, 8 countries), hero lede, About, Credits (added Karnataka Forest Dept & Trek Tamil Nadu), stamp (`19 December 2026`), bumped `app.js?v=72`.
- `db/web/data/index.html` — updated meta description, hero aria-label, Step 1 pipeline copy, and added `Thailand`, `Vietnam`, `Laos` hero canvas labels.
- `db/seo.sql` — updated footer countries and `/trails` hub title.
- Re-applied `db/api.sql` & `db/seo.sql`, refreshed `public.site_stats` and `public.site_tech()`, ran `ANALYZE`, restarted `tiles`, `api`, `web`.


---

## Wildlife Section (`/wildlife/`, 2026-12-19)
- Built full **`Wildlife`** product section alongside Trail maps (`/`) and Tide charts (`/surf/`), production-ready for `wildlife.broknowsaspot.online`.
- **Schema & API (`db/wildlife.sql`)**:
  - Normalized `public.parks.kind` (`national_park`, `wildlife_sanctuary`, `conservation_area`, `tiger_reserve`, `reserve_forest`, `forest`, `protected_area`) and added NASA POWER climate + wildlife columns (`best_months`, `best_time_note`, `climate_monthly`, `species_count`, `threatened_count`, `flagship`, `photo_url`, `photo_attr`) to all **1,997** parks (`553,909 km²`, **0** NULL climate).
  - Created `public.wildlife_regions` (**16** biogeographic regions across 8 countries), `public.region_species` (Research-Grade iNaturalist species across **Animals**, **Bats**, **Birds**, **Insects**, **Reptiles**, **Amphibians**), and `public.park_species` (top 65 flagship reserves pre-seeded; live iNaturalist lookup works on any of the 1,997 parks!).
  - Exposed PostgREST RPCs: `api.wildlife_stats()`, `api.wildlife_parks(...)`, `api.wildlife_park(pid)`, `api.wildlife_regions()`, `api.wildlife_region_species(reg, grp, threatened_only, q, lim)`.
- **Frontend**: `db/web/wildlife/{index.html,wildlife.css,wildlife.js}` — **Trails-matching `#lhero` 3D World View home screen** (full-bleed interactive MapLibre GL `projection: 'globe'` + Esri Satellite + AWS Terrarium 3D terrain with all 1,997 glowing park polygons & 16 region pins, left-side directional scrim leaving the right ~60% open for the 3D Earth, `Shrikhand` headline, cream `#hsearch` bar, quick-jump `.hchips` pills, bottom-right `.hlabel` card, compact camera-preset switcher, and full-width bottom `#hstats` with dotted vertical dividers), followed by an **In season right now** 4-card band (`#l-season`), 16-region Species Field Guide (`All 16 Regions` + 6 taxon tabs `Animals`, `Bats`, `Birds`, `Insects`, `Reptiles`, `Amphibians` + IUCN Threatened toggle + pagination), flagship species filter strip, live MapLibre GL vector-tile map of `public.parks` (`Dark` / `Satellite` / `3D Terrain`), slide-over reserve detail sheet (`#p/<id>`) with live Open-Meteo 5-day weather + live iNaturalist sightings + NASA POWER climate chart + park trail links (`../#t/<id>`), and 12-month biome calendar.
- **Navigation & prod config**: updated `db/web/surf/nav-switch.js` (`?v=27`) to 4 products (`Trips`, `Trail maps`, `Tide charts`, `Wildlife`), added footer links in `db/web/index.html` and `db/web/surf/index.html`, and added `wildlife.broknowsaspot.online` server block (with `webp` caching) to `db/deploy/nginx.prod.conf`.
- **Deep species catalog & local WebP storage (verified live 2026-12-19)**:
  - `db/wildlife_deep_species.py` + `db/wildlife_fetch_webp.py` (`quality=74`, 420px max WebP under `db/web/wildlife/img/<taxon_id>.webp`, **0** download failures):
    - `public.species_catalog`: **12,408** unique verified Research-Grade species (**12,405** with local WebP photos — Insects **8,329**, Birds **1,621**, Reptiles **1,226**, Amphibians **710**, Animals/Mammals **379**, Bats **143**)
    - `public.region_species`: **42,519** rows (**42,516** local `img/<taxon_id>.webp`)
    - `public.park_species`: **2,722 / 2,722** local `img/<taxon_id>.webp`
    - `public.parks`: **65** flagship parks with local `img/<taxon_id>.webp`
    - Disk usage: **12,405** `.webp` files (**238 MB** on disk / **213.3 MB** payload).
  - Updated `api.wildlife_stats()` and `api.wildlife_region_species(reg, grp, threatened_only, q, lim, off)` (`reg='all'` + pagination).
- **Enrichment scripts**: `db/enrich_wildlife.py`, `db/wildlife_deep_species.py`, `db/wildlife_fetch_webp.py`.
- **Six interactive features shipped (each tracked via GitHub issue, verified live, committed & pushed to `main`)**:
  1. **#34** (`12a272f`) — In-page **Species Field Card** (`#s/<taxon_id>`, `api.wildlife_species(tid)`): local WebP hero, IUCN & endemic badges, cached Wikipedia REST notes, playable real iNaturalist Research-Grade audio recordings, region/park jump links, and MapLibre sightings mini-map (destroyed on close).
  2. **#36** (`c70dc11`) — **3D World View Globe upgrades** (`api.wildlife_globe_index()`): 12-month Season Scrubber (`Jan–Dec`), flagship Species Range overlay (amber rings + fly-to bounds), and hover tooltips across all 1,997 reserves.
  3. **#37** (`8f2ed96`) — **Best Wildlife Treks bridge** (`api.wildlife_treks(theme, lim)`): themed named park trails (`all`, `tiger`, `elephant`, `himalaya`, `hornbill`, `easy`) linking straight to `../#t/<id>` GPX/elevation pages, plus difficulty/water/permit badges inside reserve sheets.
  4. **#38** (`a5cbd5c`) — **Safari astronomy planner, official portals & Endemic/Nocturnal filters**: NOAA solar math (dawn, sunrise, golden hour, sunset, moon phase & illumination), verified state/country booking links + NASA POWER monsoon closure notes, and `endemic_only` / `nocturnal_only` filters on `api.wildlife_region_species`.
  5. **#39** (`e6c9377`) — **Personal Life List & Saved Reserves** (`localStorage` key `bkw.lifelist.v1`): header badge counter, Spotted/Wishlist toggles, Save Reserve button, 6-group breakdown drawer, CSV & JSON export, and confirmed clear.
  6. **#40** (`045b339`) — **Wildlife near a spot** (`api.wildlife_place_search`, `api.wildlife_near`): PostGIS GiST-indexed radius lookup (0.04s for Coorg 50 km -> 5 reserves, 157 trails, 36 species across 6 groups) with town autocomplete, 9 gateway hub chips, browser GPS, 25/50/100 km pills, Drop-pin-on-map mode, and live iNaturalist sightings.
  - Note: `db/.gitignore` ignores `web/wildlife/img/` (12,405 `.webp` files / 238 MB reproducible via `db/wildlife_fetch_webp.py`).

## Wildlife photo licence rule (19 Dec 2026)

Only photos whose iNaturalist attribution carries a Creative Commons or public-domain
statement are shown or stored. After any species import or photo fetch, re-run
`db/wildlife_licence.sql` (idempotent) and do not download files for species where
`public.wl_free(photo_attr)` is false. 3,717 all-rights-reserved photos were removed;
8,688 remain. `db/web/wildlife/img/` is git-ignored.

## Wave 2 Wildlife Species Expansion (19 Dec 2026 — Fixes #45)

Expanded verified iNaturalist Research-Grade catalog from **12,408 → 44,795 unique species** (**3.6×**) across **19 biogeographic regions** and **12 taxonomic groups** (**158,270** `region_species` rows; `wildlife_regions` gained 6 `*_count` columns + `gangetic-plains-terai`, `deccan-coromandel`, `southern-thailand`; added `region_species_tid_idx`):
- **Breakdown (`species_catalog` / CC+PD local WebP)**: Insects `20,004` (`14,128`), Flora `12,832` (`10,143`), Fish `2,509` (`1,837`), Birds `1,792` (`1,262`), Mollusks `1,668` (`1,292`), Reptiles `1,431` (`893`), Arachnids `1,287` (`843`), Fungi `958` (`830`), Crustaceans `953` (`744`), Amphibians `779` (`463`), Animals `409` (`303`), Bats `173` (`128`).
- **CC-only local WebP cache**: `32,866` valid 420px `.webp` files in `db/web/wildlife/img/` (`603.2 MB` payload / `669 MB` on disk, `0` download failures, `0` non-free photos across all 4 tables verified via `db/wildlife_licence.sql`; `api.photo_credits()` now lists `59,779` photos / `11,121` contributors).
- **API & UI**: Updated `api.wildlife_stats()`, `api.wildlife_regions()`, `api.wildlife_region_species()`, `api.wildlife_near()` (48 balanced species across 12 groups in ~45 ms), and `/wildlife/` (`wildlife.css?v=11`, `wildlife.js?v=12`).

## CC/PD Photo Backfill for Wave 2 Species (19 Dec 2026 — Fixes #51)

Added pipelined [wildlife_backfill_cc_photos.py](wildlife_backfill_cc_photos.py) (Pass 1 batched `/v1/taxa/<30 ids>`, Pass 2 batched multi-taxon `/v1/observations` at `15 ids/req`, 24 concurrent WebP threads) enforcing strict `license_code` allowlist + `public.wl_free(photo_attr)`:
- **Recovered**: **+6,557** freely licensed CC/PD photos (`ok=6,556`, `skip=1`, `fail=0`, `429s=0`), raising coverage from **36,457 → 43,014 / 44,795 (96.0%)**.
- **Per-group coverage**: Birds **100.0%** (`1,792/1,792`), Fungi **99.1%** (`949/958`), Animals **98.5%** (`403/409`), Mollusks **96.8%** (`1,615/1,668`), Fish **96.4%** (`2,418/2,509`), Reptiles **96.2%** (`1,377/1,431`), Insects **95.8%** (`19,160/20,004`), Flora **95.8%** (`12,294/12,832`), Bats **95.4%** (`165/173`), Crustaceans **95.4%** (`909/953`), Amphibians **95.1%** (`741/779`), Arachnids **92.5%** (`1,191/1,287`).
- **Audits**: `db/wildlife_licence.sql` confirmed **0** non-free photos across all 4 tables and **0** drift in `region_species` / `park_species`; Page 1 (`60/60`) and Near Coorg (`48/48`) are 100% covered. `db/web/wildlife/img/`: `43,014` `.webp` files (`882 MB` on disk). `api.photo_credits()`: `69,927` photos / `12,961` contributors.

## 3-Source CC/PD Photo Sweep (19 Dec 2026 — Fixes #57)

Added [wildlife_sweep_remaining_photos.py](wildlife_sweep_remaining_photos.py) targeting the remaining `1,781` species across (1) crowd-free iNaturalist Research-Grade CC (`rare` batch=10 w/ saturation promotion + `busy` 1-by-1), (2) Wikipedia REST + Wikimedia Commons `extmetadata` licence check (no fair-use/SVGs/maps), and (3) GBIF `StillImage` CC0/CC-BY/CC-BY-NC:
- **Recovered**: **+700** freely licensed CC/PD photos (`113` iNat RG + `119` Wikimedia Commons + `468` GBIF; `4` tiny rejected, `134` dead upstream URLs skipped), raising total coverage to **43,714 / 44,795 (97.6%)**.
- **Per-group coverage**: **Animals 100.0%** (`409/409`), **Birds 100.0%** (`1,792/1,792`), **Bats 99.4%** (`172/173`), **Fungi 99.3%** (`951/958`), **Flora 98.8%** (`12,674/12,832`), **Mollusks 98.4%** (`1,642/1,668`), **Fish 98.3%** (`2,466/2,509`), **Crustaceans 97.3%** (`927/953`), **Reptiles 96.9%** (`1,387/1,431`), **Insects 96.7%** (`19,341/20,004`), **Amphibians 96.3%** (`750/779`), **Arachnids 93.5%** (`1,203/1,287`).
- **Audits**: `db/wildlife_licence.sql` verified **0** non-free photos across all 4 tables, **0** drift, exact `43,714` `.webp` files in `db/web/wildlife/img/` (`895 MB` on disk), and `api.photo_credits()` at **70,627 photos / 13,173 contributors**.

## Mongolia Full Import (19 Dec 2026 — Fixes #59)

Added **Mongolia** as the 9th country using Geofabrik's `mongolia-latest.osm.pbf` (`60 MB`) via [import_mongolia.py](import_mongolia.py) (with MNS 5217:2012 Cyrillic→Latin transliteration) and [enrich_mongolia_wiki_photos.py](enrich_mongolia_wiki_photos.py):
- **Mongolia totals**: **2,131 trails** (**22,260 km**, `101` named, `247` in parks, `1,982` with DEM gain, `239` with stories, `100%` NASA POWER climate & terrain notes), **2,243 outdoor places** (`40` Wikipedia stories, `5` Commons CC photos, `100%` climate), **17 protected areas** (`25,603 km²`, `13` Wikipedia stories, `100%` climate), **1,440 trailside features** (`water`, `camp`, `shelter`, `falls`, `view`), and **1 Wikivoyage guide**.
- **Top treks**: *Yolyn Am* (55.7 km), *Munku-Sardyk* (39.5 km, 3,435 m), *Munkhkhairkhan NP* (62.0 km, 4,179 m), *Dugany Am - Ice Canyon* (62.2 km), *Tarniin amralt* (60.8 km), plus offbeat paths & park tracks across Altai Tavan Bogd, Gorkhi-Terelj, Hustai, Great Burkhan Khaldun, Numrug, and Onon-Balj.
- **Region photo**: `db/web/photos/r-mg.jpg` & `r-mg.jpg.webp` (Gorkhi-Terelj NP, Marcin Konsek, CC BY-SA 4.0; avoids Manipur `r-mn.jpg` collision).
- **Platform live totals (`localhost:8796`)**: **9 countries**, **163,519 trails**, **635,643 km**, **45,349** `trails_major`, **28,225 places**, **2,014 parks**, **26,918 photos**. Updated `seo.sql`, `stats.sql`, `web/app.js` (`v=78`), `web/index.html`, `web/data/index.html`, and `web/wildlife/wildlife.js` (`TZ_OFFSET.Mongolia=480`, `v=13`).

## Wildlife Upgrades: Mongolia Regions, +215 Reserves & Sighting Calendars (19 Dec 2026 — Fixes #62)

Shipped all 3 Wildlife upgrades using 100% real iNaturalist Research-Grade data and strict CC/PD licensing:
- **Mongolia Biodiversity Regions** (`db/wildlife_deep_species.py --only-slugs`): added `mongolia-altai-gobi` (**3,272** species) and `mongolia-steppe-taiga` (**4,509** species) -> **21 regions across 9 countries**, **+4,283 new unique species**.
- **+215 Park-Level Checklists** (`db/wildlife_seed_more_parks.py`): **65 → 280 seeded reserves** (**22,750** `park_species` rows, **8.4×**!), incl. **41/41 (100%) Tiger Reserves**, **17/17 (100%) Mongolia parks** (*Gorkhi-Terelj* 598 sp, *Hustai* 510 sp, *Onon-Balj* 421 sp, *Altai Tavan Bogd* 392 sp), top 125 National Parks & 44 Sanctuaries/Conservation Areas. Extended flagship list with Mongolia species (`Przewalski's Horse`, `Siberian Ibex`, `Argali`, `Wild Bactrian Camel`, `Pallas's Cat`, `Cinereous Vulture`, `Red Deer`).
- **12-Month Species Sighting Calendar** (`wildlife.css?v=13`, `wildlife.js?v=14`): live monthly Research-Grade bar chart inside every Species Field Card (`#s/<taxon_id>`) via iNaturalist's CORS-enabled `/v1/observations/histogram` API (Asia bbox with global fallback + peak-month summary). Added **Mongolia** country tab and 3D globe camera preset (`data-cam="mn"`).
- **Verified totals (`localhost:8796`)**: **49,132 unique species**, **47,243** CC/PD local WebP files (**96.2%**, `983 MB` on disk, **0** failures, **0** non-free photos, **0** drift), **166,051** `region_species` rows, **74,161** credited photos across **14,036** contributors.

## Wave 4 Asian Trail Expansion: Kyrgyzstan, Tajikistan, Pakistan & Taiwan (19 Dec 2026 — Fixes #64)

Added **4 more Asian trekking countries** (**9 → 13 countries**, **+19,691 trails**, **+84,363 km**) via reusable Geofabrik OSM + AWS Terrarium Z=11 DEM importer [import_asian_countries.py](import_asian_countries.py) (with extended Mongolian/Kyrgyz/Tajik Cyrillic→Latin transliteration, Taiwan CJK trail-keyword preservation for filtering with Latin/KNN fallback names, and Pakistan↔India border deduplication) and polite Wikimedia/Wikipedia/NASA POWER enricher [enrich_asian_wiki_photos.py](enrich_asian_wiki_photos.py):
- **Kyrgyzstan**: **2,702 trails** (**17,377 km**, `136` named, `234` stories, `100%` climate/terrain), **4,359 places** (`30` stories), **65 parks** (`28,755 km²`, `40` stories), **2,952 features**, **+6** CC/PD Commons photos, Wikivoyage guide, hero `r-kg.jpg` (*Ala-Kul lake*, Ekrem Canli, CC BY-SA 3.0).
- **Tajikistan**: **2,899 trails** (**15,797 km**, `80` named, `357` stories, `100%` climate/terrain), **3,238 places** (`17` stories), **13 parks** (`31,571 km²`, `8` stories), **2,544 features**, **+4** CC/PD Commons photos, Wikivoyage guide, hero `r-tj.jpg` (*Border Pamir highway China*, Benoît Vicart, CC0).
- **Pakistan**: **6,274 trails** (**28,122 km**, `91` named, `211` stories, `100%` climate/terrain; border-deduped against India: `11` parks, `56` places, `6` features, `3` relations dropped), **1,138 places** (`60` stories), **105 parks** (`28,224 km²`, `52` stories), **1,126 features**, **+11** CC/PD Commons photos, Wikivoyage guide, hero `r-pk.jpg` (*Jurjur Khona Sar and Passu Cones*, Hunzavalley, CC BY-SA 4.0).
- **Taiwan**: **7,816 trails** (**23,067 km**, `937` named — #2 after India!, `591` stories, `100%` climate/terrain), **3,644 places** (`44` stories), **45 parks** (`7,838 km²`, `43` stories), **6,557 features**, **+21** CC/PD Commons photos, Wikivoyage guide, hero `r-tw.jpg` (*Rhododendron rubropilosum Hayata in Hehuan Mount*, CC BY-SA 4.0).
- **Verified live totals (`localhost:8796`)**: **13 countries**, **183,210 trails** (**720,005 km**, **0 NULLs** on `climate_monthly`, `best_months`, `best_time_note`, `terrain_note`), **50,875** `trails_major`, **40,604 places** (**0 NULL** climate), **2,242 parks**, **66,267 features**, **26,960 photos** (`+42` CC/PD, **0** new non-free), **35 `region_guides`**. Updated `seo.sql`, `stats.sql`, `web/app.js` (`v=81`), `web/index.html`, `web/data/index.html`, and `web/wildlife/wildlife.js` (`TZ_OFFSET`, `v=15`).

## Wave 5 Asian Trail Expansion: Kazakhstan, Malaysia & Philippines + Wildlife Park Thumbnail Dedup (19 Dec 2026 — Fixes #66)

Added **3 more Asian trekking countries** (**13 → 16 countries**, **+29,885 trails**, **+142,019 km**) via extended [import_asian_countries.py](import_asian_countries.py) (added Kazakh Cyrillic transliteration `Ә/Ұ/Һ/І`, `exclude_bboxes` stripping Singapore & Brunei from Geofabrik's bundled `malaysia-singapore-brunei-latest.osm.pbf`, border dedup for `Kazakhstan↔Kyrgyzstan` & `Malaysia↔Thailand`, `work_mem='1GB'`) and [enrich_asian_wiki_photos.py](enrich_asian_wiki_photos.py) (upgraded hero lookup to Wikipedia `pageimages` with strict JPEG/aspect filtering):
- **Kazakhstan**: **4,028 trails** (**42,445 km**, `133` named, `452` stories, `100%` climate/terrain), **2,515 places** (`25` stories), **90 parks** (`253,468 km²`, `30` stories), **2,231 features**, **+9** CC/PD Commons photos, Wikivoyage guide, hero `r-kz.jpg` (*Charyn Canyon*, Bgag, CC0).
- **Malaysia**: **7,745 trails** (**51,055 km**, `345` named, `411` stories, `100%` climate/terrain; **0** trails inside Singapore/Brunei bboxes after dropping 1 border-spanning relation `id=193547`), **3,590 places** (`70` stories), **216 parks** (`39,324 km²`, `135` stories), **2,229 features**, **+6** CC/PD Commons photos, Wikivoyage guide, hero `r-my.jpg` (*Cameron Highlands tea fields*, Will Ellis, CC BY 2.0).
- **Philippines**: **18,112 trails** (**48,519 km**, `403` named, `1,504` stories, `100%` climate/terrain), **4,374 places** (`70` stories), **136 parks** (`42,800 km²`, `118` stories), **3,357 features**, **+6** CC/PD Commons photos, Wikivoyage guide, hero `r-ph.jpg` (*Mt. Pulag Summit and Grassland*, Bien02, CC BY 4.0).
- **Wildlife duplicate park thumbnail fix**: Previously `wildlife_seed_more_parks.py` chose each park's single most-observed Animal/Bird species on iNaturalist, causing multiple Western Ghats reserves (*Kalakkad Mundanthurai*, *Parambikulam ESZ*, etc.) to share the same Bonnet Macaque thumbnail (`img/43448.webp`; `145` distinct / `280` parks). Added [wildlife_dedup_park_photos.py](wildlife_dedup_park_photos.py) (prefers unused CC/PD local WebPs, deprioritizes ubiquitous tourist macaques `Macaca radiata/mulatta/fascicularis/nemestrina`, boosts flagship/threatened species) → **280 / 280 (100% unique)** reserve thumbnails (top 4: *Nilgiri Langur*, *Lion-tailed Macaque*, *Great Hornbill*, *Asian Elephant*). Also added defensive thumbnail dedup in `renderSeasonCards()` ([wildlife.js](web/wildlife/wildlife.js), `v=16`, plus Wave 5 `TZ_OFFSET` entries). `db/wildlife_licence.sql` confirmed **0** non-free photos.
- **Verified live totals (`localhost:8796`)**: **16 countries**, **213,095 trails** (**862,024 km**, **0 NULLs** on `climate_monthly`, `best_months`, `best_time_note`, `terrain_note`), **59,456** `trails_major`, **51,083 places** (**0 NULL** climate), **2,684 parks**, **74,084 features**, **26,981 photos** (`+21` CC/PD, **0** new non-free), **38 `region_guides`**, **49,132 `species_catalog`**. Updated `seo.sql`, `stats.sql`, `web/app.js` (`v=83`), `web/index.html`, `web/data/index.html`, and `web/wildlife/wildlife.js` (`v=16`).

## Missed Cards Fill & Wildlife 3-Source Photo Sweep (19 Dec 2026 — Fixes #68)

Closed remaining story, guide, and CC/PD photo gaps using 100% verified open data:
- **Missed Trail/Park/Place cards** ([fill_missed_cards.py](fill_missed_cards.py), batched Wikipedia Action API + Commons `extmetadata` CC/PD verification):
  - **Region guides**: **+18 / 18** (`0` missing collections across all 16 Asian countries; `56` total before Africa).
  - **Parks**: **+107** Wikipedia stories (**+457** inherited onto trails inside those parks), **+288** verified CC/PD park photos.
  - **Named trails**: **+176** stories (`64` geo-verified nearby place inheritances + `112` direct Wikipedia articles), **+565** verified CC/PD trail photos.
  - **Notable places**: **+304** verified Wikipedia stories, **+180** verified CC/PD place photos (top `8,000` checked).
- **Wildlife 3-source CC/PD photo sweep** (`db/wildlife_sweep_remaining_photos.py`, `1,889` remaining species):
  - Recovered **+786** new CC/PD local WebP files (`751` iNaturalist RG + `1` Wikimedia Commons + `34` GBIF; `4` tiny rejected, `135` dead URLs skipped, `0` rate limits).
  - Coverage jumped to **48,029 / 49,132 (97.8%)** — **0 drift** vs disk (`48,029` `.webp` files in `db/web/wildlife/img/`, `1,007 MB`), **0** non-free photos (`db/wildlife_licence.sql`), **280 / 280** unique seeded park thumbnails (`db/wildlife_dedup_park_photos.py`).
  - Per-group coverage: **Animals 100.0%** (`539/539`), **Birds 100.0%** (`1,899/1,899`), **Bats 99.5%** (`182/183`), **Fungi 99.4%** (`1,202/1,209`), **Flora 98.9%** (`15,059/15,222`), **Mollusks 98.5%** (`1,656/1,682`), **Fish 98.3%** (`2,516/2,559`), **Crustaceans 97.3%** (`944/970`), **Reptiles 97.0%** (`1,422/1,466`), **Insects 96.8%** (`20,574/21,250`), **Amphibians 96.3%** (`756/785`), **Arachnids 93.6%** (`1,280/1,368`).

## Africa Trekking Expansion (13 Countries) & Pakistan Deep Pass (19 Dec 2026 — Fixes #69)

Added **13 iconic African trekking countries** and deepened **Pakistan** using Geofabrik OSM PBFs, AWS Terrarium Z=11 DEM profiles, NASA POWER 30-year climate normals, Wikipedia/Wikivoyage CC BY-SA stories, and verified CC/PD Wikimedia Commons photos ([deepen_pakistan.py](deepen_pakistan.py), [import_africa.py](import_africa.py), [enrich_africa_wiki_photos.py](enrich_africa_wiki_photos.py)):
- **Pakistan deep pass**: `6,274 → 9,336` trails (**+3,062 trails, +3,843 km**, `31,965 km` total; strictly deduped against existing Pakistan & India rows).
- **Africa (13 countries, +184,138 trails, +733,902 km, 2,733 parks, 11,720 places, 22,235 features, 13/13 Wikivoyage guides, 10,796 Wikipedia stories, +96 CC/PD Commons photos, 13 landscape JPEG hero photos `r-{ma,tz,ke,za,et,ug,na,rw,ls,mw,mu,sc,cv}.jpg`)**:
  - **Tanzania**: 62,434 (220,709 km) · **Uganda**: 25,779 (77,968 km) · **South Africa**: 19,204 (112,979 km) · **Morocco**: 18,563 (103,961 km) · **Kenya**: 15,745 (56,112 km) · **Rwanda**: 11,659 (25,863 km) · **Ethiopia**: 10,760 (48,405 km) · **Malawi**: 10,540 (37,003 km) · **Lesotho**: 5,636 (20,328 km) · **Namibia**: 2,640 (25,021 km) · **Cape Verde**: 816 (3,460 km) · **Mauritius**: 283 (1,891 km) · **Seychelles**: 79 (205 km).
- **Verified live totals (`localhost:8796`, 29 countries across Asia & Africa)**: **400,295 trails** (**1,599,780 km**, **0 NULLs** on `climate_monthly`, `best_months`, `best_time_note`, `terrain_note`), **103,531** `trails_major`, **62,803 places** (**0 NULL** climate), **5,417 parks**, **96,319 features**, **27,822 `public.photos`**, **69 `region_guides`**, **0** leftover `imp_*`/`af_*` tables. Updated `seo.sql`, `stats.sql`, `web/app.js` (`v=84`), `web/index.html`, `web/data/index.html`, and `web/wildlife/wildlife.js` (`TZ_OFFSET`, `v=17`).

## Australia Full Import (19 Dec 2026 — Fixes #72)

Added **Australia** as the 30th country (Asia, Africa & Oceania) using Geofabrik `australia-latest.osm.pbf` (`938.1 MB`), AWS Terrarium Z=11 DEM profiles, NASA POWER 30-year climate normals, Wikivoyage/Wikipedia CC BY-SA stories, and verified CC/PD Wikimedia Commons photos ([import_australia.py](import_australia.py), [enrich_australia_wiki_photos.py](enrich_australia_wiki_photos.py)):
- **Scale safeguards**: 0.25°×0.25° grid-partitioned `st_clusterdbscan` + pre-merge `count(*)<=300` + `st_collect` + indexed `au_rel` dedup table (clustered `515,673` ways → `60,903` candidates in `13s`), plus long multi-day relation support up to `1,200 km`.
- **Australia totals**: **33,792 trails** (**229,958 km**, `700` official route relations, `9,051` named — #1 on the entire platform!, `7,308` stories, `16,166` in parks, `28,078` with DEM gain, `100%` climate/terrain), **7,508 protected areas** (`6,354,380 km²`, `7,496` NASA POWER climate, `+1,228` Wikipedia stories, `+623` CC/PD photos), **24,381 places** (`+229` stories, `+150` CC/PD photos), **28,841 features**, **1** Wikivoyage guide, **`+34` CC/PD trail photos**, hero `r-au.jpg` (*Cradle Mountain Behind Dove Lake*, Bjørn Christian Tørrissen, CC BY-SA 3.0).
- **Top treks**: *Heysen Trail* (1,096.3 km, 37,502 m gain), *Bibbulmun Track* (958.5 km), *Australian Alps Walking Track* (691.6 km, 51,140 m gain), *Hume and Hovell Walking Track* (423.2 km), *Great North Walk* (269.5 km).
- **Verified live totals (`localhost:8796`, 30 countries across Asia, Africa & Oceania)**: **434,087 trails** (**1,829,710 km**, **0 NULLs** on `climate_monthly`, `best_months`, `best_time_note`, `terrain_note`), **120,589** `trails_major`, **87,184 places** (**0 NULL** climate), **12,925 parks**, **125,160 features**, **28,006 `public.photos`**, **70 `region_guides`**, **49,132 `species_catalog`** (**48,029** local CC/PD WebPs, `0` non-free via `wildlife_licence.sql`), **0** leftover `au_*`/`imp_*`/`af_*` tables. Updated `seo.sql`, `stats.sql`, `web/app.js` (`v=87`), `web/index.html`, `web/data/index.html`, and `web/wildlife/wildlife.js` (`TZ_OFFSET.Australia=600`, `v=18`).





## Curation (issue #77): the site lists good spots, not every mapped path

Decision by Piyush, 19 Dec 2026: the public site shows named, worthwhile routes plus a small number of the best
unnamed ones. City walks, generic "Path near X" lines, named roads, bike/4x4 routes and vehicle tracks inside
closed reserves are **archived, not deleted**. The headline trail count drops on purpose (about 434,000 to about
22,000). Do not "restore" the missing rows: they are in `public.trails_archive` with `archived_reason`.

After **every** import, run in this order (only when no import is writing to `trails`):

1. `curate.sql` classifies every row of `trails` into `public.trail_curation` (verdict + terrain quality score).
   It also (re)creates `public.park_access` and `api.park_access()`, the "how to visit" text and checked links
   for protected areas.
2. `curate_apply.sql` moves everything that is not `keep` / `keep_unnamed` into `trails_archive`, recounts
   `parks.trails_count`, and adds city parks and lakes to `places` with kind `park`.
3. `api.sql`, then refresh `site_stats` and `refresh_site_tech()`.

Inputs: `public.urban_areas` (Natural Earth 10m urban areas, public domain, `data/curation/urban_areas.sql`) and
`public.city_parks_src` (Wikidata, CC0, built by `city_parks.py`). New rows from an import stay visible until
step 1 and 2 are run again, so an import is not finished until they have been.

## Global Expansion: South America (12), Central America (9) + NZ (1), Europe (10) & North America (4) (#76, #78)

Expanded the platform from **30 → 66 countries across all 6 habitable continents** using the reusable 12-stream parallel HTTP Range downloader ([parallel_dl.py](parallel_dl.py)), 0.25°×0.25° grid-partitioned `st_clusterdbscan` + `st_collect`, AWS Terrarium Z=11 DEM profiles, NASA POWER 30-year climate normals, Wikivoyage/Wikipedia CC BY-SA stories, and verified CC0/CC-BY/CC-BY-SA/PD Wikimedia Commons photos:
- **South America (12)** — [import_south_america.py](import_south_america.py), [enrich_south_america_wiki_photos.py](enrich_south_america_wiki_photos.py): Guyana (`r-gy`, swapped to *Kaieteur Falls*), Suriname (`r-sr`), Uruguay (`r-uy`), Ecuador (`r-ec`), Venezuela (`r-ve`), Paraguay (`r-pry`), Bolivia (`r-bo`), Peru (`r-pe`), Colombia (`r-co`), Chile (`r-chl`), Argentina (`r-arg`), Brazil (`r-bra`).
- **Central America (9) & New Zealand (1)** — [import_central_america_nz.py](import_central_america_nz.py), [enrich_central_america_nz.py](enrich_central_america_nz.py): New Zealand (`r-nz`), Belize (`r-bz`), El Salvador (`r-sv`), Panama (`r-pa`), Jamaica (`r-jm`), Costa Rica (`r-cr`), Nicaragua (`r-ni`), Cuba (`r-cu`), Honduras (`r-hn`), Guatemala (`r-gt`).
- **Europe (10) & North America (4)** — [import_europe_north_america.py](import_europe_north_america.py), [enrich_europe_north_america.py](enrich_europe_north_america.py): Iceland (`r-is`), Georgia (`r-ge`), Croatia (`r-cro`), Slovenia (`r-si`), Scotland (`r-sct`), Romania (`r-ro`), Greece (`r-gr`), Portugal (`r-pt`), Switzerland (`r-che`), Austria (`r-at`), Greenland (`r-gl`), Mexico (`r-mx`), Canada (`r-ca`), United States (`r-us`, *Tunnel View, Yosemite Valley* — `4,406` US parks climate, `734` park stories, `3,675` inherited trail stories).
- **Verified curated live totals (`localhost:8796`, 66 countries)**: **89,452 active curated trails** (**935,138 km**, `83,709` named, `16,503` with stories, `35,290` inside parks, **0 NULLs** on `climate_monthly`, `best_months`, `terrain_note`), **88,579** `trails_major`, **347,224 places** (**0 NULL** climate — nearest-cell fallback for `2,947` remote/Arctic points), **28,751 parks** (**0 NULL** climate), **406,911 features**, **29,974 `public.photos`**, **106 `region_guides`**, **49,132 `species_catalog`** (**48,029** local CC/PD WebPs, **`UPDATE 0`** from `wildlife_licence.sql`), **0** leftover temp tables.
- **Frontend**: Generated `t-r-*.jpg` (`96×96`) and `t/r-*.webp` (`640×480`) thumbnails for all 36 new heroes (`96/96` complete, `0` missing), wired all 66 countries into `web/app.js` (`CTRY`, `PHOTOS` = `105` entries, `RPH`, `document.title`, `v=90`), updated `seo.sql` (`api.seo_hub`), `web/index.html`, `web/data/index.html`, and `web/wildlife/wildlife.js` (`TZ_OFFSET` + `tzLbl`, `v=19`).

## Wave 6 Part 1: 95 Countries Worldwide + Canada 13/13 & US NE/Midwest + India/Global Photo Sweep (20 Dec 2026 — Progress on #81)

Paused cleanly at a **95-country** curated checkpoint for live production upload (7 Batch B giants — `China`, `England`, `Japan`, `Poland`, `Italy`, `Germany`, `France` — plus `us-south` and global Pass C remain queued for Part 2):
- **Wave 6 Batch A (24 countries)** — [import_wave6_global.py](import_wave6_global.py), [enrich_wave6_global.py](enrich_wave6_global.py): Faroe Islands (`r-fo`), Bahamas (`r-bs`), Fiji (`r-fj`), French Polynesia (`r-pf`), Papua New Guinea (`r-pg`), Dominican Republic (`r-do`, Haiti excluded), Canary Islands (`r-ic`), Madagascar (`r-mdg`), Jordan (`r-jo`), Armenia (`r-am`), Azerbaijan (`r-az`), Uzbekistan (`r-uz`), Montenegro (`r-me`), Albania (`r-al`), North Macedonia (`r-mk`), Bosnia-Herzegovina (`r-ba`), Serbia (`r-rs`), Bulgaria (`r-bg`), Wales (`r-wls`), Ireland (`r-ie`), Slovakia (`r-svk`), South Korea (`r-kr`), Indonesia (`r-id`, East Timor excluded), Turkey (`r-tur`). All 24 heroes + Wikivoyage guides + climate/stories/CC-PD photos complete.
- **Wave 6 Batch B (5 of 12 countries)**: Finland (`r-fi`), Sweden (`r-se`), Norway (`r-no`), Czech Republic (`r-cz`), Spain (`r-es`, `76,790` raw trails). All 5 heroes (`wave6_hero_meta.json`: `29/29` unique CC/PD entries, `0` collisions) + Wikivoyage guides + park climate + Wikipedia stories complete.
- **North America Expansion** — [import_na_east.py](import_na_east.py) (append-only, `nae_*` temp tables):
  - **Canada (all 13 provinces/territories complete)**: `4,339 → 21,014` raw trails (`121,576 km`), `2,724` parks, `21,364` places, `29,480` features.
  - **United States (West + Northeast + Midwest)**: `18,828 → 66,238` raw trails (`424,772 km`), `12,359` parks (`7,955` newly enriched with climate), `72,566` places, `98,673` features, `+4,332` inherited trail stories.
- **Photo & Story Sweeps**:
  - [enrich_india_photos.py](enrich_india_photos.py): **`+16,725`** verified CC/PD photos (`0` NC/ND) — India trails **`38.3% → 90.57%`** (`3,430/3,787`), India places **`13.0% → 71.51%`** (`9,491/13,273`).
  - [enrich_global_treks_peaks.py](enrich_global_treks_peaks.py): Pass A+B across 64 curated countries (`+178` inherited place stories, `+205` copied photos, `+380` trail stories / `+271` photos, `+2,300` peak/place stories / `+1,203` photos; session `max_parallel_workers_per_gather=0` guard added for Docker 64 MB `/dev/shm`).
- **Curation refinement** ([curate.sql](curate.sql)): allowed steep unnamed summit/viewpoint footpaths (`1.0–2.0 km`, `≥300 m` climb, non-`forest track`) and rescued `6,567` previously archived steep approaches (`Trail to Gokyo Ri` and `Path near Chembra peak` now live!).
- **Climate `elev_m` guard** ([enrich_incremental_all.py](enrich_incremental_all.py), [finish_enrichment_fast.py](finish_enrichment_fast.py)): guarded cached NASA POWER JSONs lacking `elev_m`; nearest-valid-cell fallback backfilled the last `86` trails & `2,472` places → **`0` NULL `climate_monthly` across `trails`, `places`, and `parks`**.
- **Frontend**: Generated `29×2` thumbnails (`116/116` Wave 6 files complete), wired all **95 countries** into `web/app.js` (`CTRY` = `95`, `PHOTOS` = `134`, `RPH`, `document.title`), updated `seo.sql` (`90+` / `95 countries`), `web/index.html` (`v=91`), and `web/data/index.html` (`170,000+` curated / `1,676,000+ km` / `95 countries`).

## Wave 6 Part 2: 103 Countries Worldwide + All 50 US States + All 13 Canada Provinces + Russia (9/9 Districts) + Global Photo Sweep (20 Dec 2026 — Fixes #81)

Completed the full **103-country** global open-data dataset:
- **8 new countries** (`China` `r-cn`, `England` `r-eng`, `Japan` `r-jp`, `Poland` `r-pl`, `Italy` `r-it`, `Germany` `r-de`, `France` `r-fr`, `Russia` `r-ru`):
  - **Russia (9/9 undisputed federal districts)** — [import_russia.py](import_russia.py) (excluding `crimean-fed-district`; Kaliningrad deduped against NW district): `48,372` raw trails (`173,130 km`), `2,611` parks, `37,435` places, `54,072` features.
  - **Wave 6 Batch B final 7** — [import_wave6_global.py](import_wave6_global.py): China, England, Japan, Poland, Italy, Germany, France (France alone added `140,492` raw trails / `455,467 km`).
  - **United States (all 50/50 states complete)**: added `us-south` (`nae_*` temp tables cleaned, PBFs removed).
- **Global Trail & Peak Photo Sweep** — [enrich_global_photos.py](enrich_global_photos.py):
  - 4-pass strict CC0/CC-BY/CC-BY-SA/PD pipeline (Pass 0 SQL proximity, Pass 1 batched Wiki `pageimages`, Pass 2 hub-ranked `0.04°` Commons geosearch, Pass 3 2.5 km SQL cascade; `max_parallel_workers_per_gather=0` guard for Docker `/dev/shm`).
  - Global sweep (excl. IT/DE/FR): `+295,482` new verified rows; IT/DE/FR Pass 2 (600 hubs): `+56,338` rows; post-`api.sql` Pass 0+1+3 cascade across all 8 new countries: `+85,723` rows.
  - Cleaned `12,089` archived-trail orphan photo rows (`0` orphans, `0` duplicates, `0` NC/ND).
- **Enrichment & Climate**:
  - [enrich_wave6_global.py](enrich_wave6_global.py) + [enrich_europe_north_america.py](enrich_europe_north_america.py): Wikivoyage guides, Wikipedia stories, and `37/37` unique CC/PD hero images (`wave6_hero_meta.json`, `0` collisions) across all 8 new countries + US South.
  - Nearest-cached-cell fallback across `9,215` valid NASA POWER JSONs (`-6.5°C/km` lapse) cleared all remaining climate NULLs → **`(0, 0, 0)`** across `trails`, `places`, and `parks`.
- **Verified curated live totals (`localhost:8796`, 103 countries)**:
  - **311,338 active curated trails** (**2,812,798 km**, `301,386` named, `311,320` with elevation, `311,338` with climate, `126,345` inside parks, `44,291` trail stories), **309,551** `trails_major`, **859,681 places** (`15,211` stories), **63,143 parks**, **1,006,103 features**, **143 `region_guides`**.
  - **477,439 verified CC/PD `public.photos` rows** (`340,379` photo subjects: **`110,062` unique trails = `35.35%`**, **`109,241` named trails = `36.25%`**, **`230,317` unique places = `26.79%`**).
  - **DB size**: `22 GB` total (`16 GB` active excl. `trails_archive` + `trail_curation`), `0` staging tables, `0` orphan photos, `wildlife_licence.sql` **`UPDATE 0` × 4**.
- **Frontend**: Generated `32` new image/thumb files (`r-*.jpg`, `r-*.webp`, `t-r-*.jpg`, `t/r-*.webp` for the 8 new codes), wired **103 countries** into `web/app.js` (`CTRY` = `103` exact DB match, `PHOTOS` = `142`, `RPH`, `CONTS`, `document.title`), updated `seo.sql` (`100+` / `103 countries`), `web/index.html` (`v=95`), and `web/data/index.html` (`meta description` only, preserving redesign).
