#!/usr/bin/env python3
"""Load the KML maps in ../maps into PostGIS (tables: places, trails). Run: python3 load.py | docker compose exec -T db psql -U trails -d trails"""
import re, sys, os, csv, io, math
import xml.etree.ElementTree as ET
K = '{http://www.opengis.net/kml/2.2}'
HERE = os.path.dirname(os.path.abspath(__file__)); MAPS = os.path.join(HERE, '..', 'maps')
FILES = [('all-trails.kml', 'India', None), ('nepal-treks.kml', 'Nepal', 'Nepal'), ('bhutan-treks.kml', 'Bhutan', 'Bhutan'),
         ('sri-lanka.kml', 'Sri Lanka', 'Sri Lanka'), ('bagdogra-treks.kml', 'India', 'Bagdogra area'), ('dehradun-treks.kml', 'India', 'Dehradun area')]
KIND = {'n': 'peak / hike', 'w': 'water', 'f': 'fort', 't': 'trail', 'k': 'forest track'}
def clean(n): return re.sub(r'\s*\((?:[^()]|\([^()]*\))*\)\s*$', '', re.sub(r'^\s*(\d+|[A-Z])\.\s+', '', n or '')).strip()
def coll_main(path):
    if not path: return 'BKAS scouted spots', ''
    if path[0].startswith('NEW TRAILS'):
        if len(path) < 2: return 'Karnataka', ''
        p = path[1]
        if re.match(r'^\d+\.', p): return 'Karnataka', clean(p)
        st = clean(p); st = re.sub(r'\s+(statewide|hikes and treks).*$', '', st)
        st = st.split(' (')[0].title().replace(' And ', ' and ')
        return st, clean(path[2]) if len(path) > 2 else ''
    return 'BKAS scouted spots', clean(path[0])
def km(c): return sum(math.hypot((c[i][1]-c[i+1][1])*111, (c[i][0]-c[i+1][0])*111*math.cos(math.radians(c[i][1]))) for i in range(len(c)-1))
places, trails, seen = [], [], set()
for fn, country, fixed in FILES:
    root = ET.parse(os.path.join(MAPS, fn)).getroot()
    def walk(e, path):
        for c in e:
            if c.tag in (K+'Folder', K+'Document'):
                walk(c, path + [c.findtext(K+'name') or ''] if c.tag == K+'Folder' else path)
            elif c.tag == K+'Placemark':
                name = (c.findtext(K+'name') or '').strip(); desc = (c.findtext(K+'description') or '').strip()
                st = (c.findtext(K+'styleUrl') or '').lstrip('#')
                if fixed:
                    p = path[1:] if len(path) > 1 and fn != 'sri-lanka.kml' else path
                    coll, region = fixed, clean(p[0]) if p else ''
                else: coll, region = coll_main(path)
                lines = []
                for ls in c.iter(K+'LineString'):
                    co = [tuple(map(float, x.split(',')[:2])) for x in (ls.findtext(K+'coordinates') or '').split()]
                    if len(co) > 1: lines.append(co)
                if lines:
                    key = ('L', round(lines[0][0][0], 4), round(lines[0][0][1], 4), round(lines[-1][-1][0], 4), round(lines[-1][-1][1], 4), sum(map(len, lines)))
                    if key in seen: continue
                    seen.add(key); L = sum(km(l) for l in lines)
                    cls = 'Trek' if L >= 6 else 'Hike' if L >= 2 else 'Small hike'
                    wkt = 'SRID=4326;MULTILINESTRING(' + ','.join('(' + ','.join(f'{x:.6f} {y:.6f}' for x, y in l) + ')' for l in lines) + ')'
                    trails.append((re.sub(r'\s*\([\d.]+ km\)$', '', name), desc, KIND.get(st, 'trail'), cls, round(L, 2), country, coll, region, wkt))
                else:
                    pt = c.find('.//'+K+'Point/'+K+'coordinates')
                    if pt is None or not pt.text: continue
                    x, y = map(float, pt.text.strip().split(',')[:2]); key = ('P', round(x, 4), round(y, 4))
                    if key in seen: continue
                    seen.add(key)
                    places.append((name, desc, KIND.get(st, 'scouted spot' if coll.startswith('BKAS') else 'place'), country, coll, region, f'SRID=4326;POINT({x:.6f} {y:.6f})'))
    walk(root, [])
w = sys.stdout
w.write("""CREATE EXTENSION IF NOT EXISTS postgis;
DROP TABLE IF EXISTS places, trails CASCADE;
CREATE TABLE places (id serial PRIMARY KEY, name text, description text, kind text, country text, collection text, region text, geom geometry(Point,4326));
CREATE TABLE trails (id serial PRIMARY KEY, name text, description text, kind text, class text, length_km real, country text, collection text, region text, geom geometry(MultiLineString,4326));
""")
def copy(table, cols, rows):
    w.write(f"COPY {table} ({cols}) FROM STDIN WITH (FORMAT csv);\n"); b = io.StringIO(); csv.writer(b, lineterminator='\n', quoting=csv.QUOTE_ALL).writerows([[re.sub(r'\s+', ' ', v).replace('\x00', '') if isinstance(v, str) else v for v in r] for r in rows]); w.write(b.getvalue()); w.write("\\.\n")
copy('places', 'name,description,kind,country,collection,region,geom', places)
copy('trails', 'name,description,kind,class,length_km,country,collection,region,geom', trails)
w.write("""CREATE INDEX ON places USING gist (geom); CREATE INDEX ON trails USING gist (geom);
CREATE INDEX ON places (collection); CREATE INDEX ON trails (collection);
CREATE INDEX ON places USING gin (to_tsvector('simple', name)); 
CREATE OR REPLACE VIEW collection_stats AS
 SELECT country, collection, (SELECT count(*) FROM places p WHERE p.collection=c.collection) AS places,
        (SELECT count(*) FROM trails t WHERE t.collection=c.collection) AS trails,
        (SELECT coalesce(round(sum(length_km)::numeric),0) FROM trails t WHERE t.collection=c.collection) AS trail_km
 FROM (SELECT DISTINCT country, collection FROM places UNION SELECT DISTINCT country, collection FROM trails) c ORDER BY 1,2;
-- stored copy for search (#123); refresh after every import
CREATE MATERIALIZED VIEW IF NOT EXISTS collection_stats_mv AS SELECT * FROM collection_stats;
CREATE UNIQUE INDEX IF NOT EXISTS collection_stats_mv_key ON collection_stats_mv (country, collection);
REFRESH MATERIALIZED VIEW collection_stats_mv;
-- stored worldwide trail list (#125); exists once perf_125.sql has run
-- and the region menu (#126): refresh_site_lists() rebuilds all of them once perf_126.sql has run
DO $$ BEGIN PERFORM refresh_site_lists(); EXCEPTION WHEN undefined_function THEN PERFORM refresh_explore_world(); END $$;
ANALYZE;
""")
sys.stderr.write(f"places {len(places)} trails {len(trails)}\n")
