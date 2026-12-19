# Append-only photo attach: match every cached Wikimedia Commons scan cell to trails and places,
# check licences for new titles, and INSERT only photos not already attached or rejected.
# Never drops photos / photo_cats / photos_rejected. Then run photo_cats.py, photo_score.sql, photo_review.sql.
import os, re, json, html, time, urllib.request, urllib.parse, urllib.error, psycopg2
from psycopg2.extras import execute_values
HERE = os.path.dirname(os.path.abspath(__file__)); CACHE = os.path.join(HERE, 'data', 'photos'); MAXP = 6
pw = dict(l.strip().split('=', 1) for l in open(os.path.join(HERE, '.env')))['POSTGRES_PASSWORD']
src = open(os.path.join(HERE, 'photos.py')).read()
BAD = re.compile(re.search(r"^BAD = re\.compile\(r'(.*)', re\.I\)", src, re.M).group(1), re.I)
OKLIC = re.compile(r'^(cc[ -]by|cc0|public domain|pd\b|attribution|fal\b)', re.I)
UA = 'BroKnowsATrail/1.0 (https://github.com/Piyushmishra29/bro-knows-a-trail) python-urllib'; last = [0.0]
def api(params):
    q = urllib.parse.urlencode({'action': 'query', 'format': 'json', **params})
    for _ in range(6):
        w = 1.0 - (time.time() - last[0])
        if w > 0: time.sleep(w)
        last[0] = time.time()
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request('https://commons.wikimedia.org/w/api.php?' + q, headers={'User-Agent': UA}), timeout=60))
            if 'error' in d: time.sleep(10); continue
            return d
        except urllib.error.HTTPError as e: time.sleep(int(e.headers.get('Retry-After') or 30) + 5)
        except Exception: time.sleep(10)
    return None
pts = {}
for fn in os.listdir(CACHE):
    if fn.startswith('c_') and fn.endswith('.json'):
        for t, la, lo in json.load(open(os.path.join(CACHE, fn))):
            if re.search(r'\.jpe?g$', t, re.I) and not BAD.search(t): pts[t] = (la, lo)
print('candidate photos', len(pts), flush=True)
db = psycopg2.connect(host='127.0.0.1', port=5435, dbname='trails', user='trails', password=pw); cur = db.cursor()
cur.execute("drop table if exists commons_att; create unlogged table commons_att (title text, geom geometry(Point,4326))")
execute_values(cur, 'insert into commons_att values %s', [(t, f'SRID=4326;POINT({lo} {la})') for t, (la, lo) in pts.items()], page_size=5000)
cur.execute("create index on commons_att using gist (geom); analyze commons_att"); db.commit()
cur.execute("""select 't', t.id, c.title, c.d from trails t cross join lateral (select title, st_distance(c.geom::geography, t.geom::geography) d from commons_att c
     where st_dwithin(c.geom, t.geom, 0.003) order by c.geom <-> t.geom limit 10) c where t.named or t.length_km >= 2
  union all select 'p', p.id, c.title, c.d from places p cross join lateral (select title, st_distance(c.geom::geography, p.geom::geography) d from commons_att c
     where st_dwithin(c.geom, p.geom, 0.007) order by c.geom <-> p.geom limit 10) c where p.name !~* 'unnamed'""")
match = cur.fetchall(); titles = sorted({m[2] for m in match}); print('matched', len(match), 'unique photos', len(titles), flush=True)
ip = os.path.join(CACHE, 'info.json'); info = json.load(open(ip)) if os.path.exists(ip) else {}
todo = [t for t in titles if t not in info]; print('licence checks to do', len(todo), flush=True)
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
cur.execute("select kind, ref_id, page from photos"); have = {}; 
for k, r, p in cur.fetchall(): have.setdefault((k, r), set()).add(p)
cur.execute("select kind, ref_id, page from photos_rejected"); rej = {(k, r, p) for k, r, p in cur.fetchall()}
cur.execute("select page from photo_score where bad and not good"); badpg = {r[0] for r in cur.fetchall()}
rows = []; newsub = 0
for k, rid, t, dist in sorted(match, key=lambda m: (m[0], m[1], m[3])):
    o = info.get(t)
    if not o or not o.get('thumb') or o['page'] in badpg or (k, rid, o['page']) in rej: continue
    s = have.setdefault((k, rid), set())
    if o['page'] in s or len(s) >= MAXP: continue
    if not s: newsub += 1
    rows.append((k, rid, len(s), o['thumb'], o['page'], re.sub(r'^File:|\.jpe?g$', '', t, flags=re.I)[:120], o['author'], o['license'], 'Wikimedia Commons')); s.add(o['page'])
if rows: execute_values(cur, 'insert into photos (kind, ref_id, rank, thumb, page, title, author, license, source) values %s', rows, page_size=2000)
cur.execute("drop table commons_att"); db.commit()
cur.execute("select count(*), count(distinct (kind, ref_id)) from photos"); print('ADDED', len(rows), 'photos;', newsub, 'newly covered; totals', cur.fetchone(), flush=True)
