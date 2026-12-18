#!/bin/bash
# Rebuild the whole database from ../maps: load KMLs, add elevation, install the API.
set -e; cd "$(dirname "$0")"
python3 load.py | docker compose exec -T db psql -q -U trails -d trails -v ON_ERROR_STOP=1
python3 elev.py          # needs: pip packages numpy, pillow, psycopg2
docker compose exec -T db psql -q -U trails -d trails -v ON_ERROR_STOP=1 < api.sql
docker compose restart tiles api web
