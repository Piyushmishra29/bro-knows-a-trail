#!/bin/bash
# Things you meet along a trail (water, shelter, camps, stays, food, viewpoints, shrines, parking, toilets, signposts),
# taken from OpenStreetMap extracts and kept only where they sit within about 150 m of a trail.
# usage: osm_features.sh WORKDIR Country=file.osm.pbf [Country=file.osm.pbf ...]     (needs osmium and python3)
set -e; HERE="$(cd "$(dirname "$0")" && pwd)"; W=$1; shift; mkdir -p "$W"
F="nw/amenity=drinking_water,shelter,place_of_worship,parking,toilets,restaurant,cafe nw/natural=spring nw/man_made=water_tap,water_well nw/tourism=camp_site,wilderness_hut,alpine_hut,guest_house,hostel,viewpoint,information,picnic_site n/highway=trailhead nw/waterway=waterfall n/ford"
: > "$W/features.tsv"
for a in "$@"; do c=${a%%=*}; f=${a#*=}; echo "filter $c"
  osmium tags-filter -O -o "$W/feat.osm.pbf" "$f" $F
  osmium export -O -f geojsonseq -x print_record_separator=false -a type,id -o "$W/feat.geojsonl" "$W/feat.osm.pbf"
  python3 -I - "$c" "$W/feat.geojsonl" >> "$W/features.tsv" <<'PY'
import json,sys
c,src=sys.argv[1:3]
def kind(p):
    a,t,n,m=p.get('amenity'),p.get('tourism'),p.get('natural'),p.get('man_made')
    if a=='drinking_water' or n=='spring' or m in('water_tap','water_well'): return 'water'
    if t in('wilderness_hut','alpine_hut') or a=='shelter': return 'shelter'
    if t=='camp_site': return 'camp'
    if t in('guest_house','hostel'): return 'stay'
    if a in('restaurant','cafe'): return 'food'
    if t=='viewpoint': return 'view'
    if a=='place_of_worship': return 'shrine'
    if a=='parking' or p.get('highway')=='trailhead': return 'parking'
    if a=='toilets': return 'toilet'
    if t=='picnic_site': return 'picnic'
    if t=='information' and p.get('information') in('guidepost','map','board','route_marker'): return 'sign'
    if p.get('waterway')=='waterfall': return 'falls'
    if p.get('ford') in('yes','stepping_stones'): return 'ford'
def pts(g):
    t,co=g['type'],g['coordinates']
    if t=='Point': return [co]
    if t=='LineString': return co
    if t=='Polygon': return co[0]
    if t=='MultiPolygon': return co[0][0]
    return []
for l in open(src):
    f=json.loads(l); p=f['properties']; k=kind(p)
    if not k: continue
    q=pts(f['geometry'])
    if not q: continue
    x=sum(a[0] for a in q)/len(q); y=sum(a[1] for a in q)/len(q)
    nm=(p.get('name:en') or p.get('name') or '').replace('\t',' ').replace('\n',' ').replace('\r',' ')[:120]
    note=', '.join(v for v in (p.get('drinking_water')=='no' and 'not for drinking', p.get('seasonal') in('yes','summer','winter') and 'seasonal', p.get('fee')=='yes' and 'fee', p.get('religion')) if v)
    print(c,k,nm,(p.get('ele') or '')[:12],note,f'{x:.6f}',f'{y:.6f}',sep='\t')
PY
done
rm -f "$W/feat.osm.pbf" "$W/feat.geojsonl"; wc -l "$W/features.tsv"
P="docker compose exec -T db psql -q -U trails -d trails -v ON_ERROR_STOP=1"; cd "$HERE"
$P -c "drop table if exists osm_feat; create unlogged table osm_feat (country text, kind text, name text, ele text, note text, lon float, lat float);"
$P -c "\copy osm_feat from stdin with (format csv, delimiter E'\t', quote E'\b', null '~~')" < "$W/features.tsv"
$P <<'SQL'
alter table osm_feat add column geom geometry(Point,4326); update osm_feat set geom = st_setsrid(st_makepoint(lon,lat),4326);
create index on osm_feat using gist (geom);
drop table if exists features;
create table features as
 select row_number() over ()::int id, f.country, f.kind, nullif(f.name,'') name, nullif(substring(f.ele from '^[0-9]+'),'')::int ele_m, nullif(f.note,'') note, f.geom
 from osm_feat f where exists (select 1 from trails t where st_dwithin(t.geom, f.geom, 0.0015));
alter table features add primary key (id); create index features_g on features using gist (geom); create index features_k on features (kind);
do $g$ begin if exists (select 1 from pg_roles where rolname='web_anon') then grant select on features to web_anon; end if; end $g$;
drop table osm_feat; analyze features;
select kind, count(*) from features group by 1 order by 2 desc;
SQL
