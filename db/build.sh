#!/bin/bash
# Rebuild the whole database from ../maps: load KMLs, add elevation, install the API.
set -e; cd "$(dirname "$0")"
python3 load.py | docker compose exec -T db psql -q -U trails -d trails -v ON_ERROR_STOP=1
docker compose cp extra_places.csv db:/tmp/extra_places.csv && sed 's|extra_places.csv|/tmp/extra_places.csv|' extra.sql | docker compose exec -T db psql -q -U trails -d trails
[ -n "$OSM_DIR" ] && ./osm_paths.sh "$OSM_DIR"   # optional: every OSM footpath, see README
docker compose exec -T db psql -q -U trails -d trails -v ON_ERROR_STOP=1 < merge_named.sql   # join same-name pieces into whole routes
python3 elev.py && python3 photos.py   # photos.py takes hours the first time (polite to Wikimedia)
#          # needs: pip packages numpy, pillow, psycopg2
docker compose exec -T db psql -q -U trails -d trails -v ON_ERROR_STOP=1 < api.sql
docker compose exec -T db psql -q -U trails -d trails -v ON_ERROR_STOP=1 < api_sparks.sql
docker compose exec -T db psql -q -U trails -d trails < trails_fix_174.sql   # Ettina Bhuja time and grade (#174); before the stored lists below are built
docker compose exec -T db psql -q -U trails -d trails < perf_123.sql   # speed-ups (#123); after api.sql, which would undo them
docker compose exec -T db psql -q -U trails -d trails < perf_125.sql   # stored worldwide trail list (#125); rebuilt here after the data changes
docker compose exec -T db psql -q -U trails -d trails < perf_126.sql   # stored region menu (#126); then refresh_site_lists() covers every stored list
docker compose exec -T db psql -q -U trails -d trails < perf_127.sql   # stored wildlife globe list (#127)
docker compose exec -T db psql -q -U trails -d trails < perf_128.sql   # slim stored parks list (#128)
docker compose restart tiles api web
