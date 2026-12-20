# Changelog

All notable changes to **Bro Knows A Spot (BKAS)** wildlife & global biodiversity are documented here, one entry per commit.

## 2026-12-20 — Wildlife UI: live Wave 2 research library counts & PLOS Open Access credit
- Updated `db/web/wildlife/wildlife.js` (`?v=42`) so `#rp-sub` dynamically renders live `research_papers` (**502,050**), `oa_papers` (**199,366**), `species_with_papers` (**102,498**), and `parks_with_papers` (**1,903**) from `api.wildlife_stats`.
- Updated `db/web/wildlife/index.html` fallback copy and footer credits (**52** Crossref journals, **138,277** Europe PMC, **37,741** PLOS Open Access CC-BY 4.0, **31,210** bioRxiv).

## 2026-12-20 — Wave 2 research papers: 502K unique papers, 102.5K species & 1,903 parks linked
- Added 5 parallel Wave 2 harvesters collecting **223,370 net-new papers** (`0` schema errors, `0` API errors):
  - `db/fetch_papers_crossref_w2a.py`: **80,598** net-new Crossref articles (completed remaining Wave 1 journals + 16 new taxon-gap journals; 21/23 complete).
  - `db/fetch_papers_epmc_deep_w2.py`: **63,729** net-new Europe PMC papers across 8 deep taxon/conservation streams (**99.95%** abstracts, **29,689** OA).
  - `db/fetch_papers_biorxiv_plos_w2.py`: **57,568** net-new 100%-OA papers (**40,815** PLOS CC-BY 4.0 + **16,753** bioRxiv 2020–2026 preprints).
  - `db/fetch_papers_epmc_species_w2.py`: **17,057** targeted papers matching **4,652** brand-new unlinked species across all 14 groups.
  - `db/fetch_papers_parks_w2.py`: **4,418** targeted field studies matching **546** brand-new parks across 80 countries (340 UNESCO/Ramsar).
- Upgraded `db/load_wildlife_papers.py` to 100K-row chunked `COPY` and reloaded all 10 archives (**529,272** raw → **`502,050`** unique papers, **`199,366`** OA, **`409,429`** abstracts, **`485,784`** DOIs), doubling species links to **`317,655`** (**`102,498`** distinct species across all 14 groups) and park links to **`12,344`** (**`1,903`** distinct parks).
- Refreshed `public.wildlife_stats_mv` & `public.wildlife_spotlight_mv` (`wildlife_stats` **32.5 ms**, `wildlife_papers` **12.1–233.2 ms**, `wildlife_species` **36.6 ms**).

## 2026-12-20 — Wildlife UI: Global Research Library & linked papers on species/reserves
- Updated `db/web/wildlife/{index.html,wildlife.css,wildlife.js}` (`wildlife.css?v=30`, `wildlife.js?v=41`):
  - Added **Global wildlife research library** (`#research-library`) powered by `api.wildlife_papers` — full-text search, 14-group filter, `Open Access` toggle, `Most cited` / `Most recent` sort, collapsible abstract previews, **Free PDF** buttons, and pagination.
  - Added **Peer-reviewed research (`papers_count`)** section on species detail pages (`openSpecies`) and **Published field research (`papers_count`)** section on reserve detail pages (`openPark`).
  - Added footer credits for **OpenAlex**, **Crossref**, **Europe PMC**, **GBIF Literature**, and **bioRxiv**.

## 2026-12-20 — Wildlife API: research papers RPC & species/park paper links
- Granted `SELECT` on `public.research_papers`, `public.species_papers`, and `public.park_papers` to `web_anon`.
- Extended `public.wildlife_stats_mv` (**26.2 ms**) with `research_papers` (**295,277**), `oa_papers` (**107,737**), `species_with_papers` (**71,107**), and `parks_with_papers` (**1,090**).
- Extended `api.wildlife_species(tid)` (**13.8–33.2 ms**) and `api.wildlife_park(pid)` with `papers_count` and top 8 linked peer-reviewed papers ordered by `title`/`direct` match, citations, and year (merged via `jsonb ||` to stay under Postgres's 100-arg `json_build_object` limit).
- Added `api.wildlife_papers(q, grp, oa_only, sort, lim, off)` with GIN full-text search, `taxon_groups` filtering, Open Access toggle, `cited`/`recent` sorting, and cached unfiltered totals (**15.6 ms** unfiltered, **5.8 ms** FTS `'camera trap tiger'`, **31.3 ms** `Reptiles OA`).

## 2026-12-20 — Global wildlife research library (295K papers, 71K species & 1,090 parks linked)
- Added 5 parallel open-literature harvesters (`db/fetch_papers_openalex.py`, `db/fetch_papers_gbif.py`, `db/fetch_papers_crossref.py`, `db/fetch_papers_europepmc.py`, `db/fetch_papers_biorxiv_parks.py`) collecting **305,902 raw records** (~118 MB gzipped JSONL, `0` schema errors) from **Crossref** (36 premier taxonomy/conservation/ecology journals), **GBIF Literature** (incl. 25,199 IUCN Red List assessments), **Europe PMC** (9 full-abstract biodiversity streams), **OpenAlex** (9 biodiversity subfields + flagship OR-batches), and **bioRxiv + direct reserve studies**.
- Added `db/load_wildlife_papers.py` deduplicating into **`295,277`** unique papers in `public.research_papers` (**`107,737`** Open Access, **`235,381`** abstracts, **`282,688`** DOIs, max cited `78,193`, years `1775–2028`), linking **`157,800`** species-paper edges across **`71,107`** distinct species spanning all 14 living-being groups (`public.species_papers`) and **`6,778`** park-paper edges across **`1,090`** reserves & designations (`public.park_papers`), with GIN FTS, trigram, and `taxon_groups` indexes.

## 2026-12-20 — Observed species photo gap backfilled to 99.75% (+7,351 WebPs, 0 dead URLs)
- Added `db/wildlife_backfill_observed_photos.py` closing the observed species local WebP gap from **98.2150%** (`469,994 / 478,536`) to **99.7511%** (**`477,345 / 478,536`**, exact 1:1 DB-to-disk match, `0` download failures):
  - **Pass 1 — iNaturalist `/v1/taxa`:** **+7,269** CC/PD WebPs saved (incl. high-observation icons like White-tailed Deer, Eastern Gray Squirrel, Red-tailed Hawk).
  - **Pass 2A — Wikipedia `pageimages` → Wikimedia Commons:** **+50** CC/PD WebPs saved.
  - **Pass 2B — Wikimedia Commons direct search:** **+32** CC/PD WebPs saved.
  - **Pass 3 — Dead URL cleanup:** cleared **119** confirmed-dead `orig_photo_url`s (`0` broken URLs left; `1,191` rare taxa remain with no CC/PD photo, median `1` obs).
- Verified **`0`** unlicensed photos (`NOT public.wl_free(photo_attr)`) and refreshed `public.wildlife_stats_mv` & `public.wildlife_spotlight_mv`.

## 2026-12-20 — Wildlife UI: CITES/venomous/audio/invasive filters, instant calls, multilingual names & Ramsar/UNESCO
- Updated `db/web/wildlife/{index.html,wildlife.css,wildlife.js}` (`wildlife.css?v=23`, `wildlife.js?v=31`):
  - **Field Guide Filters & Cards:** Added `CITES`, `Venomous`, `Audio ♪`, and `Invasive` filter toggles; updated `#sp-q` placeholder for multi-language search (`e.g. shark, Felidae, बाघ`); added compact `CITES`, `Venomous`/`Danger`, `Invasive`, and `♪ Call` pills on species cards.
  - **Species Detail Page:** Added **Conservation, trade & safety** callout (`CITES` appendix + listing date, danger flag + note, global invasive country count), **Names around the world** multilingual chip strip, `Growth form` / `Reproduction` / `Venomous` rows in Biology specs, and **instant pre-indexed CC/CC0 `<audio>` playback** (with quality badges & source links; live iNaturalist fallback only when empty).
  - **Protected Designations:** Added `#designations` showcase (**Ramsar wetlands & UNESCO sites** with tabs, search, pagination & reserve links) plus designation badges inside reserve detail pages (`openPark`).
  - **Footer Credits:** Added SeaLifeBase, ReptTraits v1.2, AmphiBIO v1, Kew WCVP, CITES Species+, GRIIS & GISD, Xeno-canto, Ramsar Sites, and UNESCO WHC & MAB.

## 2026-12-20 — Wildlife API: CITES, danger, audio, multi-language search & designations
- Extended `public.wildlife_stats_mv` (**27.7 ms**) with live counters for `species_cites` (**24,786**), `species_danger` (**2,306**), `species_venomous` (**1,570**), `species_invasive` (**6,002**), `audio_recordings` (**42,147**), `species_with_audio` (**15,776**), `multilang_names` (**1,267,905**), `multilang_languages` (**1,120**), `ramsar_sites` (**2,537**), `unesco_wh_sites` (**282**), `unesco_mab_sites` (**797**), and updated `species_with_traits` (**360,371** incl. `reproduction`/`growth_form`).
- Upgraded `api.wildlife_region_species()` with `cites_only`, `venomous_only`, `audio_only`, and `invasive_only` filters, returned badge fields (`cites_appendix`, `danger_flag`, `venomous`, `is_invasive`, `has_audio`), and `UNION` GIN-trigram multi-language search (`q_ids` fast path: **Hindi `बाघ` 27.6 ms**, **Spanish `tigre` 31.2 ms**, **Family `Felidae` 32.2 ms**).
- Upgraded `api.wildlife_species(tid)` with `reproduction`, `growth_form`, `venomous`, `conservation`, pre-indexed `audio` (top 3 CC recordings ordered by quality A–E), and curated `vernaculars` (up to 30 languages prioritizing Indian & global languages).
- Upgraded `api.wildlife_park(pid)` with linked `designations` and added `api.wildlife_designations(src, q, lim, off)` (**49.3 ms**).
- Granted `SELECT` on `species_conservation`, `species_audio`, `protected_designations`, and `species_names` to `web_anon`.

## 2026-12-20 — Wildlife calls & pre-indexed CC audio (42.1K recordings, 15.8K species)
- Added `db/import_wildlife_audio.py` pre-indexing **42,147** Creative Commons / CC0 wildlife audio recordings across **15,776** species (up to 3 highest-quality calls per species, **`0`** non-free licences) into `public.species_audio`:
  - **Xeno-canto DwC-A (via GBIF / Naturalis):** **33,580** recordings across **12,022** species (Birds, Orthoptera, Chiroptera, Anura, plus per-recording-verified land mammals).
  - **iNaturalist Research-Grade sounds:** **8,567** recordings across **4,237** species (Reptilia, Fish, Mammals, Amphibians, Insects, and bird gap-fill).
- Coverage: **10,177** Birds, **2,707** Insects, **1,670** Amphibians, **732** Mammals, **311** Bats, **139** Reptiles, and **40** Fish (**27,112** Quality A, **5,295** Quality B; HTTP 206 playback verified 6/6).

## 2026-12-20 — Conservation, CITES, danger/venomous & global invasive species (32.8K taxa)
- Added `db/import_conservation_danger.py` populating `public.species_conservation` with **32,776** species across 6 open authoritative sources:
  - **CITES Checklist (Species+):** **24,786** protected trade-listed species (`I`: 909, `II`: 23,684, `III`: 162, combined: 31; 24,768 with listing dates).
  - **Venomous / Hazardous / Electric:** **2,306** flagged species (`Venomous`: 1,570, `Poisonous`: 296, `Traumatogenic`: 282, `Hazardous`: 118, `Electric`: 40) from FishBase, SeaLifeBase v21.08, and ReptTraits v1.2.
  - **Global Invasive Species (GISD + 383/383 GRIIS national checklists):** **6,002** invasive species (5,953 with country counts across 241 ISO codes, max 89 countries for *Rattus rattus*).

## 2026-12-20 — Global protected designations (Ramsar, UNESCO) & park catch-up
- Added `db/import_global_designations_catchup.py` (idempotent, supports `--part {all,a,b,b1,b2}`) loading **3,616** global protected designations into `public.protected_designations`: **2,537** Ramsar Wetlands (`rsis.ramsar.org` WFS), **797** active UNESCO MAB Biosphere Reserves, and **282** Natural & Mixed UNESCO World Heritage Sites (`data.unesco.org`).
- Spatially linked **1,825** designations to `public.parks` polygons via PostGIS (`ST_Covers`: 1,018, nearest within 25 km: 807).
- Caught up unseeded parks globally using the NASA POWER 1° climate cache (**5,764 / 5,764** missing climate parks filled) and a 6-worker `pigz -dc` scan across 293.6M iNaturalist observations (**8,325 / 8,667** missing species parks seeded with **+588,214** `park_species` rows, `0` non-CC violations).

## 2026-12-20 — Wildlife traits: SeaLifeBase, ReptTraits, AmphiBIO & Kew WCVP (313K enriched)
- Added `db/import_all_kingdom_traits.py` fetching and ingesting 4 open scientific trait databases: **SeaLifeBase v24.07** (HuggingFace CSV, 41,422 marine matches), **ReptTraits v1.2** (*Scientific Data* 2024, 11,725 reptiles), **AmphiBIO v1** (*Scientific Data* 2017, 5,323 amphibians), and **Kew WCVP** (254,741 vascular plants, accepted + synonym matching).
- Enriched **313,109** `public.species_catalog` rows in `COALESCE` mode (preserving all prior AVONET/COMBINE/FishBase values): `habitat` (+309,643 → **357,463**), `growth_form` (+215,792), `reproduction` (+30,634), `length_cm` (+23,135 → **57,992**), `venomous` (+21,232, incl. **1,315** venomous taxa), `depth_min_m`/`depth_max_m` (+20,146/+20,189), `diet` (+11,145 → **34,360**), `mass_g` (+11,051 → **28,931**), `activity` (+8,180 → **13,390**), and `lifespan_yr` (+2,225 → **8,816**).

## 2026-12-20 — Wildlife multi-language common names (1.27M names, 1,120 languages)
- Added `db/import_multilang_names.py` parsing 1,195 `VernacularNames-*.csv` files from the local `inaturalist-taxonomy.dwca.zip` archive (skipping 22 non-language code/formula CSVs, normalizing Unicode NFC, mapping iNat `und` lexicons to ISO codes/labels, deduplicating intra-language and exact English `common_name` matches).
- Loaded **1,267,905** verified multi-language common names across **295,568** species and **1,120** languages into `public.species_names` (including Hindi, Malayalam, Marathi, Tamil, Kannada, Telugu, Bengali, Gujarati, Nepali, Punjabi, Odia, Urdu, Sanskrit, Chinese, Japanese, Spanish, French, German, Russian, Portuguese, Arabic, Swahili, and more).
- Built `species_names_taxon_idx`, `species_names_lang_idx`, and `pg_trgm` GIN index `species_names_trgm_idx` (**1.7 ms** Hindi `%बाघ%`, **1.4 ms** Spanish `%tigre%`, **2.4 ms** 3-char Japanese `%トラフ%`).

## 2026-12-20 — Wildlife UI: dedicated World Taxonomy Archive section
- Added `#taxonomy-archive` section right below `#species-guide` (`wildlife.css?v=17`, `wildlife.js?v=24`) displaying the **667,089** unobserved taxonomy-only species (`total_obs = 0`, including `EX`/`EW` extinct, rare, deep-sea, microscopic & hybrid taxa) as clean classification ledger cards with zero empty photo frames.
- Added search (`#tx-q`), IUCN filter (`#tx-iucn` incl. `EX`/`EW`), 14-group tabs (`#tx-gtabs`) with live counts, pagination, biological trait pills, and iNat/Wiki links.
- Updated `#species-guide` (`reg='all'`) to display the **478,536** observed species (`observed_by_group`) with a jump link down to `#taxonomy-archive`, and added `Taxonomy archive` to the footer navigation.

## 2026-12-20 — Wildlife API: separate unobserved taxonomy archive (667K taxa)
- Added `unobserved_species` (`667,089`), `observed_by_group`, and `unobserved_by_group` to `public.wildlife_stats_mv` (**17.9 ms** warm).
- Filtered `api.wildlife_region_species(reg='all')` strictly to observed species (`total_obs > 0`, **478,536** species, **98.2%** local WebP cached).
- Added `api.wildlife_unobserved_species(grp, iucn_f, q, lim, off)` (**239–858 ms**) backed by partial indexes (`species_catalog_obs_grp_idx`, `species_catalog_unobs_grp_idx`, `species_catalog_unobs_iucn_idx`), ordering Extinct/Threatened (`EX`, `EW`, `CR`, `EN`, `VU`, `NT`), English-named, and trait-enriched taxa first.

## 2026-12-20 — Wildlife UI: global population badges, biological specs & rarest populations spotlight
- Added **Smallest known wild populations** grid (`#spot-pop`) inside Global Wildlife Spotlight (`wildlife.js?v=23`, `wildlife.css?v=16`).
- Added `Sort: Smallest population` (`pop_asc`) and `Sort: Largest population` (`pop_desc`) options to `#sp-sort` plus `~pop wild` amber pills & diet pills on species cards.
- Expanded the **Global Specs** grid on species full pages (`openSpecies`, integrated with the `9c5673e` research side panel) to display wild population (+ 95% range & source), global biomass, adult weight, max length, max lifespan, fish depth range, habitat, diet, activity cycle, migration, and fishing vulnerability.
- Added AVONET, COMBINE, FishBase v24.07, and PNAS Global Abundance credits to the wildlife footer.

## 2026-12-20 — Wildlife API: global population counts, biological traits & population sorting
- Added `species_with_population` (`13,260`) and `species_with_traits` (`47,913`) to `public.wildlife_stats_mv` (**17.5 ms** warm).
- Added `rarest_by_pop` (12 threatened, photographed species across distinct families with smallest known wild populations) to `public.wildlife_spotlight_mv` (**1.4 ms** warm).
- Upgraded `api.wildlife_region_species()` with `pop_asc` / `pop_desc` sorting, `activity = 'Nocturnal'` support in `nocturnal_only`, and `pop_estimate`, `mass_g`, `length_cm`, `habitat`, `diet` fields on every result.
- Upgraded `api.wildlife_species()` to return full global population (`pop_estimate`, `pop_low`, `pop_high`, `pop_source`, `biomass_tonnes`) and biological trait fields (`mass_g`, `length_cm`, `lifespan_yr`, `depth_min_m`, `depth_max_m`, `habitat`, `diet`, `activity`, `migration`, `vulnerability`, `resilience`).

## 2026-12-20 — Wildlife populations & traits: global birds, mammals & FishBase specs
- Added `db/import_global_populations_traits.py` ingesting 5 peer-reviewed CC-BY 4.0 open datasets (~320 MB local archives, zero auth): **Callaghan et al. 2021 (PNAS)**, **Greenspoon et al. 2023 (PNAS)**, **AVONET (Tobias et al. 2022)**, **COMBINE (Soria et al. 2021)**, and **FishBase v24.07**.
- Matched & enriched **48,297** species in `public.species_catalog`:
  - **13,260** global wild population estimates (**8,822** birds + **3,536** mammals + **902** bats) + **4,413** global mammal biomass estimates (tonnes).
  - **17,880** adult mass records, **34,856** body/max length records, **14,629** fish depth ranges, **47,819** habitats, **23,215** diets, activity cycles, migration & vulnerability.
- Spot-checked: Tiger **3,913**, Blue Whale **27,500** (2.83M t biomass), African Bush Elephant **441,684** (1.33M t), Emperor Penguin **551,142**, Bald Eagle **9,140,160**, House Sparrow **1.62B**, Great White Shark **6.4 m / 1,280 m depth**.
- Added partial BTREE indexes on `pop_estimate` (ASC/DESC) and `activity`.

## 2026-12-20 — Wildlife UI: Global Spotlight, species specs, 3D globe range & 14-biome calendar
- Added **Global Wildlife Spotlight** section (`#spotlight`): interactive 7-continent park bars, Earth's most biodiverse reserves, and Critically Endangered species spanning every kingdom.
- Upgraded species explorer controls with `Peak this month`, `Climate zone`, `IUCN`, `Sort` (`IUCN priority`, `Most observed`, `Rarest`, `A–Z`), `family`/`taxon_order` search placeholder, and `peak_months`/`climate_zone` spec pills on cards.
- Upgraded species field cards (`openSpecies`) with the **Global Specs** grid (`Peak season`, `Climate zone`, `Hemisphere`, `Latitude span`, `Family`), **Show range on 3D Globe** polygon overlay (`spbox`), instant precomputed 12-month sighting charts from `monthly_obs`, and **Related species in same family** cards.
- Globalized remaining Asia-only sections: hero quick-jump chips, 12 global gateway hubs, global wildlife trek theme tabs, 14-biome global season calendar, field ethics copy, and 88-country `TZ_OFFSET` + national park booking portals (`wildlife.css?v=14`, `wildlife.js?v=21`).

## 2026-12-20 — Wildlife API: Global Spotlight MV, 88-country filters, species specs & trigram search
- Added `public.wildlife_spotlight_mv` and `api.wildlife_spotlight()` (**3.3 ms** warm) returning the 12 most biodiverse reserves (max 2/country), 12 Critically Endangered (`CR`) species across taxa, and 7-continent park summaries.
- Expanded `api.wildlife_parks()` and continent mappings to all **88** countries (including newly imported Indonesia and 21 Europe/Asia/Africa/Caribbean/Oceania countries).
- Upgraded `api.wildlife_region_species()` with optional `cz`, `iucn_f`, `peak_month`, and `sort` (`iucn`, `obs`, `rare`, `alpha`) parameters plus index-backed `family`/`taxon_order` trigram search (**7.1 ms** for `q=Felidae`, down from 1,175 ms after removing `coalesce()`).
- Upgraded `api.wildlife_species()` to return `monthly_obs`, `peak_months`, `climate_zone`, `hemisphere`, `lat_min`/`lat_max`/`lon_min`/`lon_max`, and top 8 same-family `relatives`.
- Globalized `api.wildlife_treks()` themes (`bigcats`, `safari`, `bears`, `marine`, `alpine`, `rainforest`, `easy`, preserving legacy aliases).

## 2026-12-20 — Wildlife specs: global seasonality, climate zones, range bboxes & 21-country catch-up
- Added `db/enrich_global_wildlife_specs.py` (reuses local `observations.csv.gz` + `iucn-latest.zip`, zero large downloads).
- Enriched **475,720** observed species with `monthly_obs[12]`, `lat_min`/`lat_max`/`lon_min`/`lon_max`, `climate_zone` (Tropical/Subtropical/Temperate/Subarctic-Alpine/Polar/Widespread), and `hemisphere` (**337,122** with `peak_months`).
- Backfilled **8,258** missing English common names from IUCN (bringing total English names to **177,150**).
- Caught up **1,814 / 1,814** newly added parks across 21 countries with NASA POWER 30-year climate normals and populated **1,718** new parks with **186,305** `park_species` rows (**28,518** parks with species across **86** countries).
- Added BTREE & `pg_trgm` indexes on `family`, `climate_zone`, and `taxon_order`.

## 2026-12-20 — Wildlife photos: DB-safe 96-thread local WebP cache fetcher
- Added `db/wildlife_fetch_all_webp.py`: builds its queue purely from the local `species_catalog.tsv.gz` checkpoint (zero DB connections or locks while downloading so concurrent `pg_dump` / uploads stay unaffected).
- Downloaded and converted **407,264** missing CC/PD photos to 420px WebP (`quality=74`) at **276.2 img/s**, bringing local WebP coverage to **469,994 / 477,425** photographed species (**98.4%**, 11 GB).
- Waits for any active `pg_dump` / `COPY TO STDOUT` session to finish before syncing `species_catalog`, `region_species`, `park_species`, `parks`, and refreshing `public.wildlife_stats_mv`.
- Strict CC/PD licence enforcement: `0` non-CC violations across all tables.

## 2026-12-20 — Deploy safety checks (`b254fa1`)
- Hardened deploy checks: refuses raw or unlicensed data, skips half-downloaded files, and verifies live counts after every push.

## 2026-12-20 — Global wildlife ingestion (`3c1a2a0`)
- Added `db/import_global_wildlife.py` (48-stream HTTP Range downloader, dynamic iNaturalist Taxonomy + headerless IUCN Red List DwC-A parsers, 8-worker fork-COW `pigz` scan across 293.6M observations & 521.1M photo lines, CSV `COPY` bulk load).
- Populated **1,145,625** global species across **14 living-being groups**, **82** world & ocean regions, **175,979** IUCN Red List statuses, and **26,800** parks across **66** countries.
- Added `public.wildlife_stats_mv` materialized view (`~1 ms` warm latency) and stopped tracking `.gstack` logs.
