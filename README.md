# Bro Knows A Trail

Open-source **3D interactive trail & peak explorer** (like AllTrails, built for the community) from [Bro Knows A Spot](https://github.com/Piyushmishra29) — 24,000+ treks, hills, forts, waterfalls, passes, and viewpoints across India, Nepal, and Sri Lanka.

> Worth the detour.

## Features

- **Real 3D Terrain & Motion-First UI**: Powered by **MapLibre GL JS** + open AWS Terrarium elevation tiles, hillshade, atmospheric sky, smooth 3D `flyTo`, and a **3D Drone Orbit** mode.
- **Basemap Switcher**: Switch between **Dark 3D**, **OpenTopoMap**, and **Satellite Imagery** right in the browser to verify terrain and access.
- **Instant Search & Filtering**: Filter by Scouted Spots, Mapped Trails, Peaks, Waterfalls, Forts, Passes, Lakes, Viewpoints, or Region (`⌘K` / `Ctrl+K` to search).
- **One-Click GPX Export**: Export any trail or pin as a standard `.gpx` file for OsmAnd, Garmin, or mobile trail apps.
- **PostgreSQL + PostGIS Ready (100M+ Scale Architecture)**: Includes `docker-compose.yml`, PostGIS schema (`db/init.sql`) with `GIST` spatial + `GIN` trigram indexes, and a live `ST_AsMVT` Vector Tile server (`server/index.mjs`).

## Quick Start (Frontend)

```bash
npm install
npm run build:data   # converts maps/*.kml into public/data/*.geojson
npm run dev          # opens the 3D trail explorer
```

## PostgreSQL + PostGIS Setup (Database & Vector Tiles)

```bash
# 1. Start PostGIS 17
docker compose up -d

# 2. Seed all KML collections into PostgreSQL
npm run db:seed

# 3. Start the API + ST_AsMVT Vector Tile server (port 4000)
npm run server
```

## KML Collections (`maps/`)

| File | What's in it |
|---|---|
| `maps/all-trails.kml` | Everything in one file: our scouted spots around Bengaluru plus statewide layers for Karnataka, Maharashtra, Tamil Nadu, Himachal Pradesh, Ladakh, Uttarakhand, Kerala, Jammu & Kashmir, Goa and the East and Northeast states |
| `maps/new-trails-only.kml` | The statewide and regional layers without our own scouted spots |
| `maps/sri-lanka.kml` | All of Sri Lanka: hill country trails, peaks, waterfalls, beaches and surf spots, split by region |
| `maps/bagdogra-treks.kml` | Everything within 125 km of Bagdogra airport: Darjeeling, Sandakphu, Kalimpong and Sikkim up to Dzongri and Goecha La, sorted by distance |
| `maps/dehradun-treks.kml` | Everything within 100 km of Dehradun: Mussoorie, Rishikesh, Dhanaulti, Chakrata, Nag Tibba side, sorted by distance |
| `maps/nepal-treks.kml` | Nepal: named trekking routes (Everest, Annapurna, Manaslu, Langtang, Kanchenjunga and more), peaks, passes, lakes and huts, split by region |
| `maps/mysore-weekend.kml` | Everything within 85 km of Mysore, sorted by distance from the city |

## Read this before you go

- **Pins are not routes.** Most pins mark a hill, peak, fort or waterfall that exists at that spot. A pin does not mean there is a known or legal way up.
- **Lines are unverified.** Trail lines are paths mapped by OpenStreetMap volunteers. Nobody here has walked most of them.
- **Positions can be off.** Places taken from Wikidata can be a few hundred metres out. Check satellite view first.
- **Forests need permission.** Many spots are inside reserve forests, wildlife sanctuaries, national parks and tiger reserves. Get forest-department permission or go with a local guide. Elephants are a real risk in the Cauvery, Melagiri, BR Hills and MM Hills forests.

## Data and licence

- **Web App & Backend Code**: [MIT License](LICENSE)
- **Map Data (`maps/*.kml`)**: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/).
- Hill, mountain and waterfall names and positions also come from [Wikidata](https://www.wikidata.org) (CC0).
- The scouted spots under "Places to Explore" are by Bro Knows A Spot.

## PostGIS database and trail explorer

`db/` holds a small Docker setup that loads every map above into PostgreSQL + PostGIS and serves a trail-explorer web app from it: trail cards with satellite thumbnails, filters for difficulty, length and climb, trail pages with an elevation profile, nearby peaks and waterfalls, GPX download and a 3D terrain view.

```bash
cd db
echo "POSTGRES_PASSWORD=$(openssl rand -hex 16)" > .env
docker compose up -d
./build.sh        # load KMLs, add elevation from public terrain tiles, install the API
# open http://localhost:8796
```

- Tables: `places` (points, with `ele_m`) and `trails` (multi-line strings, with `length_km`, `gain_m`, `max_ele`, `difficulty`, `est_hours`, `profile`), both EPSG:4326. View `collection_stats` gives per-state totals.
- Services: PostGIS, pg_tileserv (vector tiles), PostgREST (JSON API from the SQL functions in `api.sql`) and nginx. Only nginx (8796) and Postgres (5435) are exposed, on 127.0.0.1.
- Difficulty and walking time are estimates computed from length and climb; climb comes from a roughly 60 m terrain grid.


### Looking at the data

`docker compose up -d` in `db/` also starts a read-only table browser (pgweb) at http://localhost:8797, already connected to the `trails` database. Tables: `places` (points) and `trails` (lines with length, climb, difficulty, elevation profile).

### Every footpath (optional, big)

The KML maps hold the curated set. To add every walking path OpenStreetMap has for India, Nepal, Bhutan and Sri Lanka:

1. Download the country extracts from [Geofabrik](https://download.geofabrik.de/asia.html) (`india`, `nepal`, `bhutan`, `sri-lanka`).
2. With `osmium`, filter `w/highway=path,footway,steps,bridleway`, built-up `landuse` areas, `admin_level=4` state borders and named peaks, passes, falls, forts, viewpoints and villages, and write them as `paths.tsv`, `urban.tsv`, `adm.tsv`, `poi.tsv`.
3. `OSM_DIR=/path/to/those/files ./build.sh`

`osm_paths.sql` drops paths inside towns, bike routes and anything already in the curated set, joins touching paths into trails, and names unnamed ones after the nearest peak or village ("Trail to ...", "Path near ...").

### Photos

`photos.py` attaches photos from Wikimedia Commons that were taken within 300 m of a trail or 700 m of a place. Only free licences are kept (CC BY, CC BY-SA, CC0, public domain) and every photo is shown with its author and licence. Wikimedia limits anonymous lookups to a few a minute, so a full run takes many hours; `python3 photos.py finish` attaches whatever has been downloaded so far.

### Well-known treks checklist

`extra_places.csv` adds pins for well-known treks that had no pin or line (found by comparing against a checklist of about 225 popular trek names).

## Features along the way (optional)

`db/osm_features.sh WORKDIR India=india-latest.osm.pbf Nepal=nepal-latest.osm.pbf ...` pulls water points, shelters, campsites, guest houses, food, viewpoints, shrines, parking, toilets, signposts and stream crossings from OpenStreetMap extracts and keeps the ones within about 150 m of a trail (table `features`). Run it after the trails are loaded, then re-run `api.sql`. The explorer lists them in walking order on each trail page and draws them on the map from zoom 12. Needs `osmium`.

`db/merge_named.sql` (run by `build.sh`) joins pieces of a named route that touch each other into one trail, so a long trek is one entry instead of dozens.
