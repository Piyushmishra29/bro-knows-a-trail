#!/usr/bin/env python3
"""usage: photos.py [finish]
Attach freely licensed photos from Wikimedia Commons to trails and places (table: photos).
1. Ask Commons for every geotagged photo in each 0.1 degree cell that holds a trail or place (one polite request a second).
2. Match in PostGIS: photos within 300 m of a trail line or 700 m of a place, nearest first, 6 at most.
3. Fetch author and licence for the matched photos only, and keep the ones under a free licence (CC BY, CC BY-SA, CC0, public domain).
Photos stay on Wikimedia's servers; we store the link, author and licence so the viewer can credit them."""
import os, json, re, html, time, urllib.request, urllib.parse, urllib.error
import sys
import psycopg2
FINISH = 'finish' in sys.argv   # only match what is already downloaded
from psycopg2.extras import execute_values
HERE = os.path.dirname(os.path.abspath(__file__)); CACHE = os.path.join(HERE, 'data', 'photos'); os.makedirs(CACHE, exist_ok=True)
pw = dict(l.strip().split('=', 1) for l in open(os.path.join(HERE, '.env')))['POSTGRES_PASSWORD']
db = psycopg2.connect(host='127.0.0.1', port=5435, dbname='trails', user='trails', password=pw); cur = db.cursor()
BAD = re.compile(r'map|logo|icon|diagram|locator|coat of arms|flag|plan\b|chart|sign ?board|poster|document|scan|stamp|portrait|selfie|passport|\bbus\b|railway|station|school|college|office|hospital|shop|hotel|bank\b', re.I)
OKLIC = re.compile(r'^(cc[ -]by|cc0|public domain|pd\b|attribution|fal\b)', re.I)
last = [0.0]
def api(params):
    q = urllib.parse.urlencode({'action': 'query', 'format': 'json', 'maxlag': 5, **params})
    for i in range(8):
        w = 1.1 - (time.time() - last[0])
        if w > 0: time.sleep(w)
        last[0] = time.time()
        try:
            r = urllib.request.Request('https://commons.wikimedia.org/w/api.php?' + q, headers={'User-Agent': 'BroKnowsATrail/1.0 (https://github.com/Piyushmishra29/bro-knows-a-trail) python-urllib'})
            d = json.load(urllib.request.urlopen(r, timeout=60))
            if 'error' in d: time.sleep(10); continue
            return d
        except urllib.error.HTTPError as e:
            time.sleep(int(e.headers.get('Retry-After') or 30) + 5)
        except Exception:
            time.sleep(10)
    return None
# 1. cells
cur.execute("""select x, y from (select round(st_x(g)::numeric,1) x, round(st_y(g)::numeric,1) y, sum(w) w from
  (select geom g, 1 w from places where name !~* 'unnamed' union all select (st_dumppoints(st_simplify(geom,0.02))).geom, case when named then 6 else 1 end from trails where named or length_km >= 2) q
  group by 1, 2) c order by w desc""")
cells = cur.fetchall(); db.commit(); print('cells', len(cells), flush=True); pts = {}
for n, (x, y) in enumerate(cells):
    p = os.path.join(CACHE, f'c_{x}_{y}.json')
    if os.path.exists(p): g = json.load(open(p))
    elif FINISH: continue
    else:
        d = api({'list': 'geosearch', 'gscoord': f'{y}|{x}', 'gsradius': 8000, 'gslimit': 500, 'gsnamespace': 6})
        if d is None: continue
        g = [(i['title'], i['lat'], i['lon']) for i in d.get('query', {}).get('geosearch', [])]; json.dump(g, open(p, 'w'))
    for t, la, lo in g:
        if re.search(r'\.jpe?g$', t, re.I) and not BAD.search(t): pts[t] = (la, lo)
    if n % 200 == 0: print('cell', n, 'photos so far', len(pts), flush=True)
# 2. match
cur.execute("drop table if exists commons_pts; create table commons_pts (title text, geom geometry(Point,4326))")
execute_values(cur, 'insert into commons_pts values %s', [(t, f'SRID=4326;POINT({lo} {la})') for t, (la, lo) in pts.items()], page_size=5000)
cur.execute("create index on commons_pts using gist (geom); analyze commons_pts")
cur.execute("""select 't', t.id, c.title, c.d from trails t cross join lateral (select title, st_distance(c.geom::geography, t.geom::geography) d from commons_pts c
     where st_dwithin(c.geom, t.geom, 0.003) order by c.geom <-> t.geom limit 10) c where t.named or t.length_km >= 2
  union all select 'p', p.id, c.title, c.d from places p cross join lateral (select title, st_distance(c.geom::geography, p.geom::geography) d from commons_pts c
     where st_dwithin(c.geom, p.geom, 0.007) order by c.geom <-> p.geom limit 10) c where p.name !~* 'unnamed'""")
match = cur.fetchall(); titles = sorted({m[2] for m in match}); print('matched', len(match), 'unique photos', len(titles), flush=True)
# 3. licence and author
info = {}; ip = os.path.join(CACHE, 'info.json')
if os.path.exists(ip): info = json.load(open(ip))
todo = [t for t in titles if t not in info]
for i in range(0, len(todo), 50):
    d = api({'titles': '|'.join(todo[i:i + 50]), 'prop': 'imageinfo', 'iiprop': 'url|extmetadata|mime|size', 'iiurlwidth': 960, 'iiextmetadatafilter': 'Artist|LicenseShortName'})
    if d is None: continue
    norm = {n['to']: n['from'] for n in d.get('query', {}).get('normalized', [])}
    for pg in d.get('query', {}).get('pages', {}).values():
        ii = (pg.get('imageinfo') or [{}])[0]; em = ii.get('extmetadata', {}); lic = em.get('LicenseShortName', {}).get('value', ''); t = norm.get(pg['title'], pg['title'])
        ok = ii.get('mime') == 'image/jpeg' and ii.get('width', 0) >= 900 and ii.get('width', 0) >= ii.get('height', 1) * 0.9 and OKLIC.match(lic)
        au = html.unescape(re.sub(r'<[^>]+>', '', em.get('Artist', {}).get('value', ''))).strip()[:80] or 'Wikimedia Commons contributor'
        info[t] = {'thumb': ii.get('thumburl', '').split('?')[0], 'page': ii.get('descriptionurl', ''), 'author': au, 'license': lic} if ok else None
    if i % 1000 == 0: print('info', i, 'of', len(todo), flush=True); json.dump(info, open(ip, 'w'))
json.dump(info, open(ip, 'w'))
rows = []; n = {}
for k, rid, t, dist in sorted(match, key=lambda m: (m[0], m[1], m[3])):
    o = info.get(t); c = n.get((k, rid), 0)
    if not o or c >= 6: continue
    n[(k, rid)] = c + 1; rows.append((k, rid, c, o['thumb'], o['page'], re.sub(r'^File:|\.jpe?g$', '', t, flags=re.I)[:120], o['author'], o['license'], 'Wikimedia Commons'))
cur.execute("""drop table if exists photos; create table photos (id serial primary key, kind text, ref_id int, rank int, thumb text, page text, title text, author text, license text, source text);
 create index photos_ref on photos (kind, ref_id, rank); drop table commons_pts; grant select on photos to web_anon""")
execute_values(cur, 'insert into photos (kind, ref_id, rank, thumb, page, title, author, license, source) values %s', rows, page_size=2000); db.commit()
print('DONE features with photos', len(n), 'photos', len(rows))
