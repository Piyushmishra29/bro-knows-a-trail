"""Share-card images (#106): 1200x630 JPEGs for trail, reserve and surf break links.

GET /card/trail/<id>.jpg   /card/reserve/<id>.jpg   /card/break/<slug>.jpg   /card/species/<taxon id>.jpg
Data comes from the API (api.card_data); images are cached on disk.
"""
import io, json, math, os, re, threading, urllib.request, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from PIL import Image, ImageDraw, ImageFilter, ImageFont

API = os.environ.get('API', 'http://api:3000')
WEB = os.environ.get('WEB', '/web')
CACHE = os.environ.get('CACHE', '/cache')
HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1200, 630
INK, CREAM, DIM = (14, 18, 15), (242, 233, 206), (201, 205, 190)
ACC = {'trails': (99, 196, 140), 'wildlife': (224, 160, 58), 'surf': (143, 198, 196)}
LABEL = {'trails': 'Trail', 'wildlife': 'Wildlife reserve', 'surf': 'Surf break'}
SITE_DIR = {'trails': '', 'wildlife': 'wildlife', 'surf': 'surf'}
REMOTE_OK = ('thumb.wikimedia.org', 'upload.wikimedia.org')
UA = 'BroKnowsASpot-cards/1.0'
ROUTE = re.compile(r'^/card/(trail|reserve|break|species)/([a-z0-9-]{1,120})\.jpg$')
LOGO = Image.open(os.path.join(HERE, 'logo.png')).convert('RGBA')
_locks, _lk = {}, threading.Lock()


def font(size, weight=800, width=75):
    f = ImageFont.truetype(os.path.join(HERE, 'fonts', 'archivo.ttf'), size)
    try:
        f.set_variation_by_axes([weight, width])
    except Exception:
        pass
    return f


def fetch_json(kind, ref):
    q = urllib.parse.urlencode({'k': kind, 'ref': ref})
    with urllib.request.urlopen(urllib.request.Request(f'{API}/rpc/card_data?{q}', headers={'User-Agent': UA}), timeout=8) as r:
        return json.loads(r.read() or b'null')


def load_photo(site, src):
    if not src:
        return None
    try:
        if src.startswith('http'):
            u = urllib.parse.urlparse(src)
            if u.scheme != 'https' or u.hostname not in REMOTE_OK:
                return None
            with urllib.request.urlopen(urllib.request.Request(src, headers={'User-Agent': UA}), timeout=8) as r:
                data = r.read(8_000_000)
            return Image.open(io.BytesIO(data)).convert('RGB')
        rel = os.path.normpath(os.path.join(SITE_DIR[site], src.lstrip('/')))
        if rel.startswith('..'):
            return None
        p = os.path.join(WEB, rel)
        return Image.open(p).convert('RGB') if os.path.isfile(p) else None
    except Exception:
        return None


def cover(im, w, h):
    s = max(w / im.width, h / im.height)
    im = im.resize((max(w, round(im.width * s)), max(h, round(im.height * s))), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def shade(img):
    """Dark wash from the left and bottom so text always reads."""
    g = Image.new('L', (W, H))
    px = g.load()
    for x in range(W):
        a = max(0.25, 0.92 - 0.75 * (x / W) ** 1.3)
        for y in range(H):
            b = 0.55 * max(0, (y - H * 0.45) / (H * 0.55)) ** 1.5
            px[x, y] = int(255 * min(0.95, a + b))
    img.paste(Image.new('RGB', (W, H), INK), (0, 0), g)


def lines_of(geom):
    if not geom:
        return []
    t, c = geom['type'], geom['coordinates']
    if t == 'LineString':
        return [c]
    if t == 'MultiLineString':
        return c
    if t == 'Polygon':
        return [c[0]]
    if t == 'MultiPolygon':
        return [p[0] for p in c]
    return []


def draw_shape(img, geom, acc, box, polygon):
    segs = [s for s in lines_of(geom) if len(s) > 1]
    if not segs:
        return False
    pts = [p for s in segs for p in s]
    lat0 = sum(p[1] for p in pts) / len(pts)
    k = math.cos(math.radians(lat0))
    xs, ys = [p[0] * k for p in pts], [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    bx, by, bw, bh = box
    sc = min(bw / max(x1 - x0, 1e-9), bh / max(y1 - y0, 1e-9))
    ox = bx + (bw - (x1 - x0) * sc) / 2
    oy = by + (bh - (y1 - y0) * sc) / 2
    P = lambda p: (ox + (p[0] * k - x0) * sc, oy + (y1 - p[1]) * sc)
    big = Image.new('RGBA', (W * 2, H * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    S = lambda q: (q[0] * 2, q[1] * 2)
    for s in segs:
        xy = [S(P(p)) for p in s]
        if polygon:
            d.polygon(xy, fill=acc + (60,))
        d.line(xy, fill=(10, 12, 10, 230), width=22, joint='curve')
    for s in segs:
        d.line([S(P(p)) for p in s], fill=acc + (255,), width=10, joint='curve')
    if not polygon:
        st = S(P(segs[0][0]))
        d.ellipse((st[0] - 16, st[1] - 16, st[0] + 16, st[1] + 16), fill=CREAM + (255,), outline=(10, 12, 10, 255), width=6)
    img.paste(big.resize((W, H), Image.LANCZOS), (0, 0), big.resize((W, H), Image.LANCZOS))
    return True


def wrap(d, text, f, maxw, maxlines):
    words, out, cur = text.split(), [], ''
    for w in words:
        t = (cur + ' ' + w).strip()
        if d.textlength(t, font=f) <= maxw:
            cur = t
        else:
            if cur:
                out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    if len(out) > maxlines:
        out = out[:maxlines]
        while out[-1] and d.textlength(out[-1] + '…', font=f) > maxw:
            out[-1] = out[-1][:-1]
        out[-1] = out[-1].rstrip() + '…'
    return out


def render(data):
    site = data.get('site', 'trails')
    acc = ACC.get(site, ACC['trails'])
    img = Image.new('RGB', (W, H), INK)
    ph = load_photo(site, data.get('photo'))
    geom = data.get('geom')
    if ph:
        img.paste(cover(ph, W, H))
        shade(img)
    else:
        d0 = ImageDraw.Draw(img)
        for i in range(0, W + H, 28):  # quiet contour texture
            d0.line([(i, 0), (i - H, H)], fill=(20, 26, 21), width=2)
    textw = 660 if geom else 1060
    if geom:
        panel = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(panel).rounded_rectangle((760, 70, 1150, 560), 28, fill=(10, 13, 11, 170 if ph else 255), outline=acc + (90,), width=2)
        img.paste(panel, (0, 0), panel)
        draw_shape(img, geom, acc, (790, 100, 330, 430), site == 'wildlife')
    d = ImageDraw.Draw(img)
    lw = 330
    logo = LOGO.resize((lw, round(LOGO.height * lw / LOGO.width)), Image.LANCZOS)
    img.paste(logo, (60, 60), logo)
    lab = data.get('label') or LABEL.get(site, '')
    d.rounded_rectangle((60, 112, 60 + d.textlength(lab, font=font(24, 700, 100)) + 28, 150), 19, fill=acc)
    d.text((74, 131), lab, font=font(24, 700, 100), fill=INK, anchor='lm')
    title = data.get('title') or ''
    for size in (92, 80, 70, 60, 52):
        tf = font(size)
        tl = wrap(d, title, tf, textw, 2)
        if len(tl) <= 2 and not tl[-1].endswith('…'):
            break
    y = 395 - (len(tl) - 1) * size * 0.98
    for ln in tl:
        d.text((58, y), ln, font=tf, fill=CREAM, anchor='ls')
        y += size * 0.98
    sub = data.get('sub') or ''
    sf = font(28, 500, 100)
    sl = wrap(d, sub, sf, textw, 1)
    if sl:
        d.text((60, y + 4), sl[0], font=sf, fill=DIM, anchor='lt')
    stats = [s for s in (data.get('stats') or []) if s]
    x, stf = 60, font(34, 800, 85)
    for i, s in enumerate(stats[:3]):
        tw = d.textlength(s, font=stf)
        if x + tw > 60 + textw + 40:
            break
        d.text((x, 545), s, font=stf, fill=CREAM, anchor='ls')
        x += tw
        if i < len(stats[:3]) - 1:
            d.ellipse((x + 16, 529, x + 26, 539), fill=acc)
            x += 42
    d.rectangle((0, H - 10, W, H), fill=acc)
    out = io.BytesIO()
    img.save(out, 'JPEG', quality=84, optimize=True, progressive=True)
    return out.getvalue()


def get_card(kind, ref):
    path = os.path.join(CACHE, kind, ref + '.jpg')
    if os.path.isfile(path):
        return open(path, 'rb').read()
    with _lk:
        lock = _locks.setdefault(path, threading.Lock())
    with lock:
        if os.path.isfile(path):
            return open(path, 'rb').read()
        data = fetch_json(kind, ref)
        if not data:
            return None
        jpg = render(data)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + '.tmp%d' % threading.get_ident()
        with open(tmp, 'wb') as f:
            f.write(jpg)
        os.replace(tmp, path)
        return jpg


class H_(BaseHTTPRequestHandler):
    def do_GET(self):
        m = ROUTE.match(urllib.parse.urlparse(self.path).path)
        if not m or (m.group(1) != 'break' and not m.group(2).isdigit()):
            return self.send_error(404)
        try:
            jpg = get_card(m.group(1), m.group(2))
        except Exception:
            return self.send_error(502)
        if not jpg:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', 'image/jpeg')
        self.send_header('Content-Length', str(len(jpg)))
        self.send_header('Cache-Control', 'public, max-age=604800')
        self.end_headers()
        self.wfile.write(jpg)

    def log_message(self, *a):
        pass


if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', 8080), H_).serve_forever()
