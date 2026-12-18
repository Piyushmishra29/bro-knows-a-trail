# Bro Knows A Spot — Trails, Tides & Trips

> **Worth the detour.**

Open-source **3D trail explorer**, **live tide & surf forecast console**, and **small-group trip hub** for **India, Nepal, Bhutan, Sri Lanka, and Cambodia** — backed by **PostgreSQL + PostGIS**, **pg_tileserv** vector tiles, **PostgREST**, **MapLibre GL JS**, **TPXO10** harmonic tides, and **Open-Meteo**.

[![PostGIS 17](https://img.shields.io/badge/PostGIS-17--3.5-336791?logo=postgresql&logoColor=white)](db/docker-compose.yml)
[![MapLibre GL JS](https://img.shields.io/badge/MapLibre-GL%20JS-396CB2?logo=maplibre&logoColor=white)](https://maplibre.org)
[![PostgREST](https://img.shields.io/badge/PostgREST-v12.2.3-221A12)](db/api.sql)
[![pg_tileserv](https://img.shields.io/badge/pg__tileserv-MVT-0F4C5C)](https://github.com/CrunchyData/pg_tileserv)
[![Code Licence: MIT](https://img.shields.io/badge/Code-MIT-B4502A)](#privacy-safety--licences)
[![Map Data: ODbL 1.0](https://img.shields.io/badge/Data-ODbL%201.0-5B7F4B)](https://opendatacommons.org/licenses/odbl/1-0/)

---

## Table of Contents

- [Visual Showcase](#visual-showcase)
- [Three Products, One Stack](#three-products-one-stack)
- [Product Deep-Dives](#product-deep-dives)
- [Live Dataset Breakdown](#live-dataset-breakdown)
- [System Architecture](#system-architecture)
- [Database Structure (PostgreSQL + PostGIS)](#database-structure-postgresql--postgis)
- [HTTP API & Vector Tile Reference](#http-api--vector-tile-reference)
- [Data Ingestion & Enrichment Pipeline](#data-ingestion--enrichment-pipeline)
- [Surf Tide Prediction & Ocean Layer Architecture](#surf-tide-prediction--ocean-layer-architecture)
- [KML Collections (`maps/`)](#kml-collections-maps)
- [Quick Start (Local Development)](#quick-start-local-development)
- [Production Deployment](#production-deployment)
- [Repository Structure](#repository-structure)
- [Privacy, Safety & Licences](#privacy-safety--licences)

---

## Visual Showcase

<table>
  <tr>
    <td width="50%" align="center">
      <a href="docs/images/trails-hero.jpg"><img src="docs/images/trails-hero.jpg" alt="Bro Knows A Trail — 3D Terrain Hero (Annapurna Base Camp Trek)" width="100%"></a>
      <br><sub><b>Trail Maps Hero</b> — Live 3D MapLibre terrain showcase featuring a famous trek on every load (Annapurna Base Camp shown).</sub>
    </td>
    <td width="50%" align="center">
      <a href="docs/images/trails-detail.jpg"><img src="docs/images/trails-detail.jpg" alt="Kudremukh Trek Detail Page" width="100%"></a>
      <br><sub><b>Trail Detail View</b> — Kudremukh Trek (8.5 km, 1,037 m gain) with photo hero, metrics, park permit notice, and colour-graded route line.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <a href="docs/images/surf-hero.jpg"><img src="docs/images/surf-hero.jpg" alt="Tide Charts & Surf Spots Hero" width="100%"></a>
      <br><sub><b>Tide Charts Hero</b> — Live Surf Dispatch (#1 spotlight + TPXO10 tide curve + #2/#3 breaks) over animated Gerstner waves and swash foam.</sub>
    </td>
    <td width="50%" align="center">
      <a href="docs/images/surf-ocean-map.jpg"><img src="docs/images/surf-ocean-map.jpg" alt="Windy-Style Live Ocean Map" width="100%"></a>
      <br><sub><b>Live Ocean Console</b> — Bilinear wave/period/wind colour field, animated flow streamlines, 3-day playback slider, and 80 scored surf pins.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <a href="docs/images/surf-tide-chart.jpg"><img src="docs/images/surf-tide-chart.jpg" alt="Mulki Interactive TPXO10 Tide Chart & 7-Day Surf Forecast" width="100%"></a>
      <br><sub><b>Spot Tide &amp; Forecast Sheet</b> — Sasihithlu, Mulki: 7-day interactive TPXO10 tide curve, daylight shading, and 3-hourly surf/wind tape.</sub>
    </td>
    <td width="50%" align="center">
      <a href="docs/images/trips-hero.jpg"><img src="docs/images/trips-hero.jpg" alt="Bro Knows A Spot — South Coast Sri Lanka Trip" width="100%"></a>
      <br><sub><b>Trips Hub</b> — Editorial boarding-pass site for small-group trips (Trip 001: 8 days along Sri Lanka's south coast, Feb 2027).</sub>
    </td>
  </tr>
</table>

---

## Three Products, One Stack

All three web apps live in [`db/web/`](db/web/) and share a single header switcher ([`db/web/surf/nav-switch.js`](db/web/surf/nav-switch.js)) that automatically adapts between local sub-paths and production hostnames:

| Product | Local URL | Production Host | Entry Files | Data Backend |
|---|---|---|---|---|
| **Trail Maps** | `http://localhost:8796/` | `https://trails.broknowsaspot.online` | [`db/web/index.html`](db/web/index.html), [`app.js`](db/web/app.js), [`app.css`](db/web/app.css) | PostGIS + `pg_tileserv` + PostgREST + Open-Meteo |
| **Tide Charts** | `http://localhost:8796/surf/` | `https://surf.broknowsaspot.online` | [`db/web/surf/index.html`](db/web/surf/index.html), [`surf.js`](db/web/surf/surf.js), [`oceanmap.js`](db/web/surf/oceanmap.js), [`waves.js`](db/web/surf/waves.js) | ODB Open Tide API (TPXO10) + Open-Meteo Marine/Forecast |
| **Trips** | `http://localhost:8796/trips/` | `https://broknowsaspot.online` | [`db/web/trips/index.html`](db/web/trips/index.html), [`trips.js`](db/web/trips/trips.js), [`trips.css`](db/web/trips/trips.css) | Static editorial hub + WhatsApp waitlist flow |

---

## Product Deep-Dives

### 1. Trail Maps (`db/web/`)
- **Scale:** **82,680 trails** (**225,961 km**), **21,012 peaks/waterfalls/forts/places**, **51,648 along-the-way features**, **1,472 protected areas**, **16,688 Wikimedia photos**, and **20 Wikivoyage region guides** across **43 collections** in **5 countries**.
- **3D MapLibre Explorer:** Vector tiles from `pg_tileserv` (`trails`, `trails_major`, `places`, `features`, `parks`), OpenFreeMap / OpenTopoMap / Esri Satellite basemaps, AWS Terrarium 3D terrain + `maplibre-contour` contour lines, and a visitor-started **3D Fly-Along** animation.
- **Trail Detail Pages (`#t/<id>`):** Distance, elevation gain/descent, min/max elevation, walking-time estimate (`length_km / 4 + gain_m / 600`), difficulty band (`Easy` / `Moderate` / `Hard`), interactive elevation profile with mapped water/shelter/camp markers, **water-gap analysis**, **NASA POWER 30-year monthly climate chart**, **Open-Meteo 5-day trailhead forecast**, Wikipedia background excerpts, protected-area permit notices, and **one-click GPX export**.
- **Zero Accounts, Zero Cookies:** Saved trails (`bkat.saved`) and theme preference (`bkat.theme`, dark by default) stay in `localStorage`.

### 2. Tide Charts & Surf Spots (`db/web/surf/`)
- **80 Surf Spots:** **47 in India** (Maharashtra, Goa, Karnataka, Kerala, Tamil Nadu, Puducherry, Andhra Pradesh, Odisha, Andaman Islands) and **33 in Sri Lanka** (Galle, Matara, Hambantota, Ampara / Arugam Bay) defined in [`db/web/surf/spots.js`](db/web/surf/spots.js).
- **Live Surf Dispatch Hero & Animated Beach Canvas:** [`waves.js`](db/web/surf/waves.js) renders layered Gerstner (trochoidal) swells, peeling breaking bores, asymmetric swash run-up/backwash, lingering bubbles, and drying wet sand; pauses off-screen and respects `prefers-reduced-motion`.
- **Windy-Style Ocean Map:** [`oceanmap.js`](db/web/surf/oceanmap.js) overlays a bilinear Web-Mercator raster field (`Waves`, `Swell period`, `Wind`), animated flow streamlines masked cleanly by Natural Earth 1:10m land polygons ([`land.json`](db/web/surf/land.json)), a 3-day playback/scrub bar, and cursor readout.
- **TPXO10 Harmonic Tide Charts:** Computes 15-constituent astronomical tides + server residual matching in the browser (`refineTide`), interactive scrubbing across 7 days, sunrise/sunset night shading, high/low badges, a 7-day 3-hourly forecast tape, a break orientation compass, and a monsoon season calendar.

### 3. Trips (`db/web/trips/`)
- Editorial boarding-pass site for small-group adventures (**Trip 001: Eight days on Sri Lanka's south coast**, Feb 2027, 21 seats, ₹50,000 across Ahangama, Weligama, Mirissa, and Hiriketiya).
- Interactive day-by-day itinerary with photo swaps, fare receipt breakdown, split-flap departures board, FAQ accordion, and a boarding-pass waitlist form that composes a structured WhatsApp message.

---

## Live Dataset Breakdown

All counts below are queried directly from the running PostgreSQL 17 + PostGIS 3.5 database (`trails`):

### Country Coverage

| Country | Trails | Total Distance | Named Trails |
|---|---:|---:|---:|
| **India** | 32,823 | 106,128 km | 2,953 |
| **Nepal** | 38,761 | 87,870 km | 755 |
| **Cambodia** | 2,519 | 11,895 km | 12 |
| **Sri Lanka** | 5,531 | 10,842 km | 161 |
| **Bhutan** | 3,046 | 9,227 km | 108 |
| **Total (5 countries, 43 regions)** | **82,680** | **225,961 km** | **3,989** |

### Production Table Sizes & Counts

| Table | Rows | Total Relation Size | Purpose |
|---|---:|---:|---|
| `public.trails` | 82,680 | 3,302 MB | Full-resolution `MultiLineString` routes, 140-pt elevation profiles, climate normals, Wikipedia & deep metrics |
| `public.trails_major` | 15,787 | 9,768 kB | Simplified (`0.0008°`) subset (`named OR length_km >= 4`) for fast low-zoom vector tiles |
| `public.places` | 21,012 | 49 MB | Peaks, waterfalls, forts, lakes, passes, viewpoints, beaches, surf spots |
| `public.features` | 51,648 | 8,320 kB | OSM trailside amenities within ~150 m (`0.0015°`) of any trail |
| `public.parks` | 1,472 | 15 MB | National parks, tiger reserves, wildlife sanctuaries, reserve forests, conservation areas |
| `public.photos` | 16,688 | 11 MB | Ranked, licence-verified Wikimedia Commons photos (`kind='t'` or `'p'`) |
| `public.region_guides` | 20 | 80 kB | Wikivoyage summaries matched to collections |

<details>
<summary><b>Breakdown by Feature Kind (51,648) &amp; Protected Area Kind (1,472)</b></summary>

| Feature `kind` | Count | | Protected Area `kind` | Count |
|---|---:|---|---|---:|
| `ford` (stream crossing) | 11,668 | | `protected_area` | 547 |
| `shrine` | 10,758 | | `forest` | 425 |
| `water` | 6,237 | | `national_park` | 176 |
| `food` | 6,132 | | `reserve_forest` | 137 |
| `stay` | 4,887 | | `wildlife_sanctuary` | 126 |
| `parking` | 2,740 | | `tiger_reserve` | 41 |
| `shelter` | 2,604 | | `conservation_area` | 20 |
| `view` | 1,955 | | | |
| `toilet` | 1,899 | | | |
| `camp` | 1,686 | | | |
| `falls` | 496 | | | |
| `sign` | 475 | | | |
| `picnic` | 111 | | | |

</details>

---

## System Architecture

```mermaid
flowchart TB
    Browser["Browser Clients (MapLibre GL JS · Canvas 2D · SVG)"]

    subgraph Edge["Docker Edge (db/deploy/nginx.prod.conf or db/nginx.conf)"]
        Nginx["nginx:alpine (site-trails) · gzip · 20 r/s API rate limit · 4 GB / 7d MVT cache"]
    end

    subgraph Data["Data & Tile Tier (internal Docker network)"]
        PostgREST["PostgREST v12.2.3 (schema: api, role: web_anon)"]
        Tileserv["pg_tileserv (ST_AsMVT, max 60k features/tile)"]
        Postgres[("PostgreSQL 17 + PostGIS 3.5 (trails DB)")]
        Pgweb["pgweb (dev only, :8797 read-only)"]
    end

    subgraph External["Browser-Direct External Open APIs"]
        ODB["ODB Open Tide API (TPXO10-atlas harmonic constituents)"]
        OM["Open-Meteo (Marine + Weather Forecast)"]
        Basemaps["Esri / OpenFreeMap / OpenTopoMap / Mapzen AWS Terrarium"]
        Wiki["Wikimedia Commons (trail & place photos)"]
    end

    Browser -->|"HTTPS :80 / :8796"| Nginx
    Nginx -->|"Static / , /surf/ , /trips/"| Browser
    Nginx -->|"/api/rpc/*"| PostgREST
    Nginx -->|"/tiles/*.pbf"| Tileserv
    PostgREST --> Postgres
    Tileserv --> Postgres
    Pgweb -.->|"dev :8797"| Postgres

    Browser -->|"Tide constituents & hourly match"| ODB
    Browser -->|"Weather, waves, wind, SST"| OM
    Browser -->|"Raster/vector basemaps & DEM"| Basemaps
    Browser -->|"Photos"| Wiki
```

### Local vs. Production Containers

| Service | Image | Local (`db/docker-compose.yml`) | Production (`db/deploy/docker-compose.prod.yml`) |
|---|---|---|---|
| `db` | `postgis/postgis:17-3.5` | Exposed `127.0.0.1:5435:5432`, volume `trails_pg` | Internal `inner` network only, `shm_size: 1g` |
| `tiles` | `pramsey/pg_tileserv:latest` | `TS_MAXFEATURESPERTILE=60000` | Internal `inner` network only |
| `api` | `postgrest/postgrest:v12.2.3` | `PGRST_DB_SCHEMAS=api`, `web_anon` | Internal `inner` network only |
| `web` | `nginx:alpine` | Exposed `127.0.0.1:8796:80` | `container_name: site-trails`, `inner` + `web` networks, 4 GB `tile_cache` |
| `dbview` | `sosedoff/pgweb:latest` | Exposed `127.0.0.1:8797:8081` (read-only) | Not deployed |

---

## Database Structure (PostgreSQL + PostGIS)

### Entity-Relationship Diagram

```mermaid
erDiagram
    TRAILS {
        int id PK
        text name
        text difficulty
        real length_km
        int gain_m
        int descent_m
        int min_ele
        int max_ele
        real est_hours
        text route_type
        boolean named
        real score
        text country
        text collection
        text region
        text park_name
        text surface
        text best_months
        jsonb profile
        jsonb climate_monthly
        geometry geom "MultiLineString 4326"
    }

    TRAILS_MAJOR {
        int id PK
        text name
        text difficulty
        real length_km
        int gain_m
        boolean named
        text collection
        geometry geom "Simplified 0.0008 deg"
    }

    PLACES {
        int id PK
        text name
        text kind
        int ele_m
        text country
        text collection
        text region
        text park_name
        text best_months
        jsonb climate_monthly
        geometry geom "Point 4326"
    }

    FEATURES {
        int id PK
        text country
        text kind
        text name
        int ele_m
        text note
        geometry geom "Point 4326"
    }

    PARKS {
        int id PK
        text name
        text kind
        int prio
        text country
        text collection
        real area_km2
        text protect_class
        int trails_count
        int places_count
        geometry geom "MultiPolygon 4326"
    }

    PHOTOS {
        int id PK
        text kind "t or p"
        int ref_id
        int rank
        text thumb
        text page
        text author
        text license
        text source
    }

    REGION_GUIDES {
        int id PK
        text collection UK
        text country
        text title
        text url
        text summary
        text source
    }

    TRAILS ||--o{ PHOTOS : "kind='t', ref_id=id"
    PLACES ||--o{ PHOTOS : "kind='p', ref_id=id"
    TRAILS ||--o| TRAILS_MAJOR : "filtered & simplified"
    TRAILS }o--o{ FEATURES : "ST_DWithin 0.0015 deg (~150 m)"
    TRAILS }o--o{ PLACES : "ST_DWithin 0.03 deg"
    PARKS ||--o{ TRAILS : "park_name + country / spatial"
    PARKS ||--o{ PLACES : "park_name + country / spatial"
    REGION_GUIDES ||--o{ TRAILS : "collection"
```

### Schema Details

<details>
<summary><b><code>public.trails</code> — All 37 Columns</b></summary>

| Column | Type | Description |
|---|---|---|
| `id` | `integer` (`PK`) | Unique trail ID |
| `name` | `text` | Route name (cleaned from KML or OSM `name` / `"Trail to ..."` / `"Path near ..."`) |
| `description` | `text` | Route summary / OSM source description |
| `kind` | `text` | Source classification (`trail`, `forest track`, `osm footpath`, relation type) |
| `class` | `text` | Trail class metadata |
| `length_km` | `real` | Geodesic route length in km |
| `country` | `text` | `India`, `Nepal`, `Bhutan`, `Sri Lanka`, or `Cambodia` |
| `collection` | `text` | State / region / curated collection name (43 distinct collections) |
| `region` | `text` | Sub-region or KML folder name |
| `geom` | `geometry(MultiLineString, 4326)` | Full-resolution route geometry |
| `gain_m` | `integer` | Cumulative ascent in metres (6 m hysteresis filter on 50 m resampled Terrarium DEM) |
| `min_ele` | `integer` | Minimum elevation (m) |
| `max_ele` | `integer` | Peak elevation (m) |
| `profile` | `jsonb` | Up to 140 `[dist_km, ele_m, lon, lat]` samples along the longest segment |
| `difficulty` | `text` | `Easy` (`score < 5`), `Moderate` (`< 13`), or `Hard` (`>= 13`) where `score = length_km + gain_m / 100` |
| `est_hours` | `real` | Estimated walking time (`length_km / 4 + gain_m / 600`) |
| `route_type` | `text` | `Loop`, `Point to point`, or `Trail network` |
| `named` | `boolean` | `true` for genuine named routes (excludes unnamed paths, roads, cycling/MTB tracks) |
| `score` | `real` | Ranking score combining `named`, `ln(1 + length_km)`, `gain_m`, and penalties for `<0.5 km` or bike tracks |
| `best_months` | `text` | Formatted ideal season range (e.g. `Dec–Apr`) |
| `best_time_note` | `text` | Human-readable seasonal guidance derived from NASA POWER + altitude lapse |
| `climate_monthly` | `jsonb` | 12-month `[min_temp_c, max_temp_c, rain_mm]` climatology array |
| `wiki_title` | `text` | Matched Wikipedia article title |
| `wiki_url` | `text` | Matched Wikipedia URL |
| `story` | `text` | Geographically verified Wikipedia opening excerpt |
| `park_name` | `text` | Enclosing protected area name (if inside `parks`) |
| `surface` | `text` | Trail surface tag (e.g. `gravel`, `dirt`, `rock`) |
| `terrain_note` | `text` | Steepest pitch & nearby landmark notes |
| `descent_m` | `integer` | Cumulative descent in metres |
| `avg_grade_pct` | `integer` | Average slope percentage |
| `max_grade_pct` | `integer` | Steepest pitch percentage |
| `nearest_town` | `text` | Nearest village/town name (`0.15°` search radius) |
| `nearest_town_km` | `real` | Distance from trailhead to nearest town (km) |
| `water_count` | `integer` | Count of mapped `water` features within `0.002°` |
| `camp_count` | `integer` | Count of mapped `camp` features within `0.002°` |
| `viewpoint_count` | `integer` | Count of mapped `view` features within `0.002°` |
| `permit_likely` | `boolean` | True when inside a protected area or permit-flagged zone |

</details>

<details>
<summary><b>Supporting Production Tables &amp; Views (<code>places</code>, <code>features</code>, <code>parks</code>, <code>photos</code>, <code>region_guides</code>, <code>trails_major</code>, <code>collection_stats</code>)</b></summary>

- **`public.trails_major`**: `id`, `name`, `difficulty`, `length_km`, `gain_m`, `named`, `collection`, `geom` (`ST_Simplify(geom, 0.0008)` for routes where `named OR length_km >= 4`).
- **`public.places`**: `id`, `name`, `description`, `kind`, `country`, `collection`, `region`, `geom` (`Point, 4326`), `ele_m`, `best_months`, `best_time_note`, `climate_monthly`, `wiki_title`, `wiki_url`, `story`, `park_name`.
- **`public.features`**: `id`, `country`, `kind` (`ford`, `shrine`, `water`, `food`, `stay`, `parking`, `shelter`, `view`, `toilet`, `camp`, `falls`, `sign`, `picnic`), `name`, `ele_m`, `note`, `geom` (`Point, 4326`).
- **`public.parks`**: `id`, `name`, `kind`, `prio`, `country`, `collection`, `area_km2`, `protect_class`, `operator`, `website`, `description`, `wiki_title`, `wiki_url`, `story`, `trails_count`, `places_count`, `geom`.
- **`public.photos`**: `id`, `kind` (`'t'` or `'p'`), `ref_id`, `rank`, `thumb`, `page`, `title`, `author`, `license`, `source`.
- **`public.region_guides`**: `id`, `collection` (`UNIQUE`), `country`, `title`, `url`, `summary`, `source`.
- **`public.collection_stats`** (View): Live per-collection aggregates (`country`, `collection`, `places`, `trails`, `trail_km`) powering `api.areas()`.
- **Staging / Review Tables (local build only, excluded from `deploy.sh --db` dumps):** `osm_urban` (518 MB), `osm_ways` (446 MB), `osm_new` (336 MB), `osm_keep` (179 MB), `osm_cl` (166 MB), `osm_net` (157 MB), `osm_poi` (66 MB), `trails_src` (20 MB), `osm_state` (18 MB), `osm_adm` (9.8 MB), `photo_cats` (4.1 MB), `photo_score` (2.1 MB), `photos_rejected` (1.1 MB).

</details>

<details>
<summary><b>All 25 Production Indexes (<code>GIST</code>, <code>GIN</code>, <code>B-Tree</code>)</b></summary>

| Table | Index Name | Method &amp; Definition |
|---|---|---|
| `trails` | `trails_pkey` | `btree (id)` |
| `trails` | `trails_geom_idx` / `trails_geom_tmp` | `gist (geom)` |
| `trails` | `trails_name_trgm` | `gin (to_tsvector('simple', name))` |
| `trails` | `trails_score` | `btree (score DESC)` |
| `trails` | `trails_collection_idx` | `btree (collection)` |
| `trails` | `trails_diff` | `btree (difficulty)` |
| `trails` | `trails_len` | `btree (length_km)` |
| `trails_major` | `trails_major_pkey` | `btree (id)` |
| `trails_major` | `trails_major_geom_idx` | `gist (geom)` |
| `places` | `places_pkey` | `btree (id)` |
| `places` | `places_geom_idx` | `gist (geom)` |
| `places` | `places_to_tsvector_idx` | `gin (to_tsvector('simple', name))` |
| `places` | `places_collection_idx` | `btree (collection)` |
| `features` | `features_pkey` | `btree (id)` |
| `features` | `features_g` | `gist (geom)` |
| `features` | `features_k` | `btree (kind)` |
| `parks` | `parks_pkey` | `btree (id)` |
| `parks` | `parks_geom_idx` | `gist (geom)` |
| `parks` | `parks_country_idx` | `btree (country, collection)` |
| `parks` | `parks_kind_idx` | `btree (kind)` |
| `photos` | `photos_pkey` | `btree (id)` |
| `photos` | `photos_ref` | `btree (kind, ref_id, rank)` |
| `region_guides` | `region_guides_pkey` | `btree (id)` |
| `region_guides` | `region_guides_collection_key` | `btree (collection)` |

</details>

---

## HTTP API & Vector Tile Reference

### PostgREST RPC Endpoints (`/api/rpc/*`)

Defined in [`db/api.sql`](db/api.sql) and [`db/api_sparks.sql`](db/api_sparks.sql) (executed as `web_anon`):

| Endpoint | Parameters | Returns |
|---|---|---|
| `api.explore` | `x1, y1, x2, y2, q, diff, minkm, maxkm, mingain, coll, named_only, sort, lim, off, ids` | `{total, km, items: [card...]}` sorted by `best`, `longest`, `shortest`, `climb`, or `highest` |
| `api.explore_places` | `x1, y1, x2, y2, q, kinds, minele, coll, sort, lim, off` | `{total, items: [pcard...]}` sorted by `highest` or `name` |
| `api.trail` | `tid` | Full trail payload: `card`, `photos`, `profile`, `geom`, `start`, `climate_monthly`, `story`, `places` (`0.03°`), `features` (`0.0015°`), `nearby` (`0.08°`) |
| `api.place` | `pid` | Full place payload: `card`, `photos`, `story`, `climate_monthly`, `nearby` trails (`0.06°`), nearby `places` (`0.08°`) |
| `api.suggest` | `q` | Top 7 named trails + 7 places + 4 collections matching substring/prefix |
| `api.areas` | *(none)* | All 43 regions with `places`, `trails`, `trail_km`, and 2nd–98th percentile bounding box |
| `api.parks` | `x1, y1, x2, y2, c, k, coll, lim` | Protected areas inside viewport with centroid, bbox, and trail/place counts |
| `api.park` | `pid` | Park metadata, Wikipedia excerpt, top 20 trails, and top 20 places inside the park |
| `api.region_guide` | `coll` | Wikivoyage guide summary for a collection or country |
| `api.box_photos` | `x1, y1, x2, y2` | Up to 8 highest-scoring credited photos inside a bounding box |
| `api.sparks` | `ids int[]` | 32-point mini elevation arrays keyed by trail ID for list cards |
| `api.card` / `api.pcard` / `api.pics` | row / `(kind, rid)` | Helper functions composing trail cards (with 80-vertex simplified GeoJSON line), place cards, and photo lists |

### `pg_tileserv` Vector Tile Layers (`/tiles/*`)

| Layer URL | Properties Requested by Frontend | Usage |
|---|---|---|
| `/tiles/public.trails_major/{z}/{x}/{y}.pbf` | *(default table props)* | Low-zoom overview of named trails & routes ≥ 4 km |
| `/tiles/public.trails/{z}/{x}/{y}.pbf` | `id,name,difficulty,length_km,gain_m,named,collection` | Full 82,680-trail network at mid/high zoom |
| `/tiles/public.places/{z}/{x}/{y}.pbf` | `id,name,kind,ele_m,collection` | Peaks, waterfalls, forts, passes, viewpoints |
| `/tiles/public.features/{z}/{x}/{y}.pbf` | `id,name,kind,ele_m,note` | Water, shelters, camps, stays, food, fords (zoom ≥ 12) |
| `/tiles/public.parks/{z}/{x}/{y}.pbf` | `id,name,kind,area_km2` | National parks, sanctuaries, tiger reserves, forests |

---

## Data Ingestion & Enrichment Pipeline

```mermaid
flowchart LR
    KML["Curated KMLs (maps/*.kml)"] --> Load["load.py + extra.sql"]
    PBF["Geofabrik OSM PBFs"] --> Paths["osm_paths.sh + osm_paths.sql"]
    PBF --> Waves["South India / Himalayas / NE / Cambodia / Relations Waves"]
    Load --> TrailsDB[("PostGIS: trails & places")]
    Paths --> TrailsDB
    Waves --> TrailsDB

    TrailsDB --> Merge["merge_named.sql (60 m DBSCAN route join)"]
    Merge --> Elev["elev.py (AWS Terrarium Z11 DEM)"]
    PBF --> Feat["osm_features.sh (within 150 m)"]
    PBF --> Parks["build_parks.py (protected areas)"]
    Elev --> Enrich["enrich_climate.py + enrich_wikipedia.py + enrich_deep_metrics.py"]
    Feat --> Enrich
    Parks --> Enrich

    TrailsDB --> Photos["photos.py (Wikimedia Commons 300 m / 700 m)"]
    Photos --> PhotoQA["photo_cats.py + photo_score.sql + photo_review.sql"]
    Enrich --> API["api.sql + api_sparks.sql (PostgREST + trails_major)"]
    PhotoQA --> API
```

### Script Reference (`db/`)

1. **`build.sh`**: Master orchestrator running `load.py` → `extra.sql` → optional `osm_paths.sh` → `merge_named.sql` → `elev.py` → `photos.py` → `api.sql` → `api_sparks.sql` → container restart.
2. **`osm_paths.sh` / `osm_paths.sql` & Regional Wave Scripts** (`south_india_stage.py`, `south_india_wave2.py`, `wave3_him_ne_cambodia.py`, `wave3_arunachal.py`, `wave4_rest_and_relations.py`): Extract `highway=path,footway,steps,bridleway`, OSM hiking route relations (e.g. Pekoe Trail, Trans-Bhutan, Druk Path, Epic Sahyadri Trail), and highland/forest tracks while filtering urban areas (`osm_urban`) and cycleways.
3. **`merge_named.sql`**: Uses `ST_ClusterDBSCAN(geom, 0.0006, 1)` (~60 m) + `ST_LineMerge` to unify fragmented OSM ways with the same name and collection into single routes.
4. **`elev.py`**: Downloads and caches Zoom-11 AWS Terrarium PNG tiles (`db/data/dem/`), resamples paths every 50 m, applies a 5-point moving average and 6 m climb hysteresis, writes 140-point `profile` JSONB, and derives `difficulty`, `est_hours`, and `route_type`.
5. **`osm_features.sh`**: Extracts 13 types of trailside POIs from OSM PBFs and keeps points within `0.0015°` (~150 m) of any trail.
6. **`build_parks.py`**: Loads OSM protected area polygons into `parks`, links Wikipedia metadata, and assigns `park_name`, `trails_count`, and `places_count`.
7. **`enrich_climate.py` / `enrich_wikipedia.py` / `enrich_deep_metrics.py`**: Fetches NASA POWER climatology (lapse-rate adjusted to trail elevation), geographically verified Wikipedia excerpts + Wikivoyage region guides, and computes `descent_m`, `avg_grade_pct`, `max_grade_pct`, `nearest_town`, `surface`, and `water_count`/`camp_count`/`viewpoint_count`.
8. **`photos.py` + `photo_cats.py` / `photo_score.sql` / `photo_review.sql`**: Fetches CC-licensed Wikimedia Commons photos near trails (300 m) and places (700 m), inspects Commons categories to reject off-topic close-ups/signs (`photos_rejected`), and ranks landscape shots first.

---

## Surf Tide Prediction & Ocean Layer Architecture

```mermaid
sequenceDiagram
    participant U as Browser (surf.js + oceanmap.js)
    participant ODB as ODB Open Tide API (TPXO10)
    participant OM as Open-Meteo Marine & Forecast

    par Parallel Initial Load
        U->>ODB: GET /api/tide/const (80 spots, seaward step 0.03..0.25 deg)
        ODB-->>U: 15 harmonic constituents (amp & ph per spot)
    and
        U->>OM: GET /v1/marine (80 spots, 7d swell + fallback sea level)
        OM-->>U: Hourly wave, swell & sea_level_height_msl
    and
        U->>OM: GET /v1/forecast (80 spots, 7d wind + sunrise/sunset)
        OM-->>U: Hourly 10m wind & daily sun times
    end

    Note over U: Browser synthesizes 10-min TPXO10 curves (15 Doodson args + nodal f/u)
    U->>ODB: refineTop() / refineTide(sp) GET /api/tide (hourly series)
    ODB-->>U: Server z(t) with minor constituents inferred
    Note over U: Cubic Catmull-Rom residual match -> under 1.5 min typical accuracy

    Note over U: When ocean map scrolls into view (IntersectionObserver)
    U->>OM: Fetch 79-point 3 deg Arabian Sea + Bay of Bengal grid (3d)
    OM-->>U: Bilinear colour field + Web-Mercator flow particles (Natural Earth land mask)
```

- **Harmonic Tide Engine ([`db/web/surf/surf.js`](db/web/surf/surf.js)):** Evaluates 15 tidal constituents (`m2`, `s2`, `n2`, `k2`, `2n2`, `k1`, `o1`, `p1`, `q1`, `s1`, `m4`, `ms4`, `mn4`, `mf`, `mm`) using Doodson arguments and astronomical nodal corrections (`f`, `u`). Spots sitting on land in TPXO10's 1/30° grid automatically step seaward along their beach-facing bearing (`0.03° → 0.25°`).
- **Residual Server Matching (`refineTide`):** Refines the top 3 Dispatch spots on load and any spot on open against ODB's `/api/tide` hourly output via cubic interpolation (verified within **0.6–5.6 min** and **0.13 cm** of ODB's UTC forecast). Note: ODB's `/api/tide/forecast` endpoint truncates `+05:30` to `+06:00`, so in-browser UTC synthesis avoids that 30-minute offset.
- **Resilience:** If ODB is unreachable, `surf.js` falls back to Open-Meteo `sea_level_height_msl`; if Open-Meteo is down, all 80 TPXO10 tide charts still render and the footer status bar flags swell/wind as unavailable.

---

## KML Collections (`maps/`)

| File | Size | Contents |
|---|---:|---|
| [`maps/all-trails.kml`](maps/all-trails.kml) | 19 MB | Combined set: BKAS scouted spots around Bengaluru + India statewide layers (Karnataka, Maharashtra, Tamil Nadu, Himachal Pradesh, Ladakh, Uttarakhand, Kerala, J&K, Goa, East & Northeast) |
| [`maps/new-trails-only.kml`](maps/new-trails-only.kml) | 19 MB | Statewide and regional layers excluding BKAS scouted spots |
| [`maps/nepal-treks.kml`](maps/nepal-treks.kml) | 5.6 MB | Named Himalayan trekking routes (Everest, Annapurna, Manaslu, Langtang, Kanchenjunga, etc.), peaks, passes, lakes, huts |
| [`maps/dehradun-treks.kml`](maps/dehradun-treks.kml) | 1.8 MB | Routes and spots within 100 km of Dehradun (Mussoorie, Rishikesh, Dhanaulti, Chakrata, Nag Tibba) |
| [`maps/bhutan-treks.kml`](maps/bhutan-treks.kml) | 1.3 MB | Bhutan treks, routes, passes, and mountain spots |
| [`maps/sri-lanka.kml`](maps/sri-lanka.kml) | 852 KB | Sri Lanka hill country trails, peaks, waterfalls, beaches, and 15+ OSM surf spots |
| [`maps/bagdogra-treks.kml`](maps/bagdogra-treks.kml) | 450 KB | Everything within 125 km of Bagdogra (Darjeeling, Sandakphu, Kalimpong, Sikkim / Dzongri / Goecha La) |
| [`maps/mysore-weekend.kml`](maps/mysore-weekend.kml) | 116 KB | Weekend hikes and spots within 85 km of Mysore |

---

## Quick Start (Local Development)

Prerequisites: **Docker + Docker Compose** (and **Python 3** with `numpy`, `pillow`, `psycopg2` if rebuilding the database from KML/OSM data).

```bash
cd db
echo "POSTGRES_PASSWORD=$(openssl rand -hex 16)" > .env
docker compose up -d
```

Once the database is populated (or if rebuilding from `maps/*.kml`):

```bash
cd db
./build.sh                  # loads KMLs, adds elevation & photos, installs api.sql + api_sparks.sql
# Optional: OSM_DIR=/path/to/tsvs ./build.sh   # add full Geofabrik footpath network
```

Open locally:
- **Trail Maps:** `http://localhost:8796/`
- **Tide Charts:** `http://localhost:8796/surf/`
- **Trips:** `http://localhost:8796/trips/`
- **Database Browser (`pgweb`, read-only):** `http://localhost:8797/`

---

## Production Deployment

Production configs live in [`db/deploy/`](db/deploy/) and deploy to any Docker-enabled VPS over SSH via [`db/deploy/deploy.sh`](db/deploy/deploy.sh):

```bash
# Sync static web assets & restart nginx only:
./db/deploy/deploy.sh <ssh-host>

# Sync web assets AND dump/restore the PostGIS database (excludes osm_* & trails_src staging tables):
./db/deploy/deploy.sh <ssh-host> --db
```

- [`db/deploy/nginx.prod.conf`](db/deploy/nginx.prod.conf) routes `trails.broknowsaspot.online` (`/`), `surf.broknowsaspot.online` (`/surf/`), and `broknowsaspot.online` (`/trips/`), enforces read-only `GET`/`HEAD` on `/api/` and `/tiles/`, rate-limits `/api/` at `20r/s`, and caches `.pbf` vector tiles for 7 days (`4g` disk cache).

---

## Repository Structure

```text
bro-knows-a-trail/
├── README.md
├── docs/images/                 # Live UI screenshots for documentation
├── maps/                        # Curated & regional KML collections (8 files)
├── archive/                     # Historical/legacy project files
└── db/
    ├── docker-compose.yml       # Local stack: PostGIS, pg_tileserv, PostgREST, nginx, pgweb
    ├── nginx.conf               # Local reverse proxy (:8796 -> web, /api/, /tiles/)
    ├── build.sh                 # End-to-end DB rebuild script
    ├── api.sql / api_sparks.sql # PostgREST schema, indexes, RPC functions, trails_major
    ├── load.py / extra.sql      # KML & well-known trek ingestion
    ├── osm_paths.sh / .sql      # Geofabrik OSM footpath ingestion & urban/cycle filtering
    ├── merge_named.sql          # DBSCAN clustering to join fragmented named routes
    ├── elev.py                  # AWS Terrarium DEM elevation, difficulty & profile generator
    ├── osm_features.sh          # Trailside amenity ingestion (13 feature kinds)
    ├── build_parks.py           # Protected area polygon loader & Wikipedia linker
    ├── enrich_climate.py        # NASA POWER 30-year climate normals
    ├── enrich_wikipedia.py      # Verified Wikipedia stories for trails & places
    ├── enrich_deep_metrics.py   # Surface, grades, nearest town, Wikivoyage guides
    ├── photos.py / photo_*      # Wikimedia Commons fetcher + category-based QA filter
    ├── wave*_*.py / south_india_* # Regional OSM relation & footpath expansion scripts
    ├── deploy/                  # Production Docker Compose, multi-host nginx & deploy.sh
    └── web/
        ├── index.html, app.js, app.css       # Trail Maps web app
        ├── brand/                            # Logos, seals, contours, Archivo & Shrikhand fonts
        ├── photos/                           # Regional & hero photos + credits.json
        ├── vendor/                           # Self-hosted MapLibre GL JS + maplibre-contour
        ├── surf/                             # Tide Charts app (surf.js, oceanmap.js, waves.js, spots.js, land.json, nav-switch.js)
        └── trips/                            # Trips editorial app (index.html, trips.js, trips.css, img/, fonts/)
```

---

## Privacy, Safety & Licences

### Privacy
- No accounts, no analytics, no advertising, and no cookies. Saved trails (`bkat.saved`) and theme preference (`bkat.theme`) remain strictly in your browser's `localStorage`.

### Safety Disclaimers
- **Trails:** Footpath lines and POIs come from volunteer OpenStreetMap & Wikidata contributions and have mostly not been ground-verified. Many routes cross reserve forests, national parks, tiger reserves, or border zones requiring permits or guides. Always check local conditions and carry an offline map.
- **Tides & Surf:** TPXO10 predictions are astronomical tides for the nearest ~3.7 km ocean grid cell and exclude storm surge; swell and wind are numerical forecasts. **Never use for marine navigation.**

### Open-Source & Data Licences

| Component | Licence / Terms |
|---|---|
| Web apps, SQL & pipeline scripts | MIT License |
| Trail lines, places, features & parks (`maps/*.kml`, DB) | © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) ([ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)) |
| Extra peaks & places | [Wikidata](https://www.wikidata.org) (CC0) |
| Elevation & terrain tiles | Mapzen / AWS Open Data Terrarium tiles; NASA POWER climatology |
| Photos & background stories | Wikimedia Commons (CC BY, CC BY-SA, CC0, Public Domain); Wikipedia & Wikivoyage (CC BY-SA 4.0) |
| Tide model & API | [TPXO10-atlas](https://www.tpxo.net/global) (free for non-commercial use; commercial use requires OSU licence) via [ODB Open Tide API](https://github.com/cywhale/tide) (`cywhale/tide`) |
| Weather, marine waves & wind | [Open-Meteo](https://open-meteo.com) (AGPL-3.0, data CC BY 4.0) |
| Coastline mask & basemaps | Natural Earth 1:10m (Public Domain); OpenFreeMap / OpenMapTiles; OpenTopoMap (CC BY-SA 3.0); Esri World Imagery & Dark Gray Canvas |
| Software & typography | MapLibre GL JS (BSD-3-Clause), `maplibre-contour` (BSD-3-Clause), PostgreSQL, PostGIS, `pg_tileserv` (Apache-2.0), PostgREST (MIT), nginx (BSD-2-Clause), Archivo & Shrikhand (SIL OFL 1.1) |
