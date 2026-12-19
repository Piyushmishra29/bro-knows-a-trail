"""Fetch Sentinel-2 cloudless 2016 tiles (EOX, CC BY 4.0) for the trips map's wide views.
Output: web/trips/sat/{z}/{x}/{y}.jpg  (not committed; deployed with the site files)."""
import math, os, sys, urllib.request, concurrent.futures as cf
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'web', 'trips', 'sat')
URL = 'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg'
# (west, south, east, north, zmin, zmax)
AREAS = [(-180, -85, 180, 85, 0, 4), (62, -4, 96, 26, 5, 7), (74, 4, 84, 15, 8, 10)]
def xy(lng, lat, z):
    n = 2 ** z; la = math.radians(lat)
    return (min(n - 1, max(0, int((lng + 180) / 360 * n))), min(n - 1, max(0, int((1 - math.log(math.tan(la) + 1 / math.cos(la)) / math.pi) / 2 * n))))
jobs = set()
for w, s, e, nn, z0, z1 in AREAS:
    for z in range(z0, z1 + 1):
        x0, y0 = xy(w, nn, z); x1, y1 = xy(e, s, z)
        jobs |= {(z, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}
def get(t):
    z, x, y = t; p = os.path.join(OUT, str(z), str(x), f'{y}.jpg')
    if os.path.exists(p) and os.path.getsize(p) > 200: return 0
    os.makedirs(os.path.dirname(p), exist_ok=True)
    for _ in range(3):
        try:
            r = urllib.request.urlopen(urllib.request.Request(URL.format(z=z, x=x, y=y), headers={'User-Agent': 'tile-fetch/1.0'}), timeout=40).read()
            if r[:2] == b'\xff\xd8': open(p, 'wb').write(r); return 1
        except Exception as ex: err = ex
    return -1
print(len(jobs), 'tiles', flush=True)
with cf.ThreadPoolExecutor(4) as ex:
    done = 0
    for i, r in enumerate(ex.map(get, sorted(jobs))):
        done += r == 1
        if i % 200 == 0: print(i, done, flush=True)
print('done', done, flush=True)
# Open-ocean tiles come back empty from the source. Fill each one from its nearest ancestor
# (cropped and enlarged) so the map has no holes; flat sea colour where no ancestor exists.
from PIL import Image
filled = 0
for z, x, y in sorted(jobs):
    p = os.path.join(OUT, str(z), str(x), f'{y}.jpg')
    if os.path.exists(p): continue
    im = None
    for d in range(1, z + 1):
        q = os.path.join(OUT, str(z - d), str(x >> d), f'{y >> d}.jpg')
        if os.path.exists(q):
            s = 256 >> d if d < 8 else 1; ox = (x & ((1 << d) - 1)) * 256 // (1 << d); oy = (y & ((1 << d) - 1)) * 256 // (1 << d)
            im = Image.open(q).convert('RGB').crop((ox, oy, ox + max(1, s), oy + max(1, s))).resize((256, 256), Image.BICUBIC); break
    if im is None: im = Image.new('RGB', (256, 256), (15, 26, 41))
    os.makedirs(os.path.dirname(p), exist_ok=True); im.save(p, quality=80); filled += 1
print('filled', filled, flush=True)
