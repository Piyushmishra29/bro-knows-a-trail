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

## PostGIS database and map viewer

`db/` holds a small Docker setup that loads every map above into PostgreSQL + PostGIS and serves a browser map from it.

```bash
cd db
echo "POSTGRES_PASSWORD=$(openssl rand -hex 16)" > .env
docker compose up -d
python3 load.py | docker compose exec -T db psql -q -U trails -d trails
./export.sh
# open http://localhost:8796
```

- Tables: `places` (points) and `trails` (multi-line strings), both EPSG:4326, with `collection`, `region`, `kind`; trails also have `class` and `length_km`. View `collection_stats` gives per-state totals.
- Everything binds to 127.0.0.1 only: Postgres on 5435, vector tiles (pg_tileserv) on 7801, the map page on 8796.
