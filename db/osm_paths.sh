#!/bin/bash
# Load the footpath extracts (made with osmium from Geofabrik .osm.pbf files, see README) and build trails from them.
# usage: osm_paths.sh DIR   where DIR holds paths.tsv, urban.tsv, adm.tsv and poi.tsv
set -e; cd "$(dirname "$0")"; D=$1; P="docker compose exec -T db psql -q -U trails -d trails -v ON_ERROR_STOP=1"
$P -c "drop table if exists osm_ways, osm_urban, osm_adm, osm_poi;
 create unlogged table osm_ways (country text, otype text, oid bigint, highway text, name text, name_en text, surface text, footway text, bicycle text, mtb text, access text, sac text, vis text, indoor text, tunnel text, foot text, route text, ref text, wkt text);
 create unlogged table osm_urban (gj text); create unlogged table osm_adm (name text, iso text, gj text);
 create unlogged table osm_poi (country text, kind text, name text, ele text, lon float, lat float);"
for t in ways:paths urban:urban adm:adm poi:poi; do $P -c "\copy osm_${t%%:*} from stdin with (format csv, delimiter E'\t', null '~~')" < $D/${t##*:}.tsv; done
$P < osm_paths.sql
