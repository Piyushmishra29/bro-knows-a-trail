"""Print cartography (#114): shaded terrain from open elevation tiles, vector contours, parks and routes, as one SVG.

Everything is drawn in millimetres so the SVG drops straight into an A4/A3/A2 page. The terrain is a raster
(soft by nature); contours, routes, symbols and type stay vector, so print output is sharp at any size.
"""
import base64, hashlib, io, math, os, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image
import contourpy

CACHE = os.environ.get("CACHE_DIR", "/cache")
DEM_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
UA = "BroKnowsATrail-print/1.0 (+https://trails.broknowsaspot.online/)"
EARTH = 40075016.686
_lock = threading.Lock()

INK = "#241C1A"; PAPER = "#EFE6D2"; ROUTE = "#B3242B"; GREEN = "#3E4129"; BROWN = "#8A6A48"; WATER = "#27708E"; MUSTARD = "#F2A91E"


# ---------- projection ----------
def merc(lon, lat):
    """Web Mercator in zoom-0 pixel units (0..256)."""
    lat = max(min(lat, 85.0), -85.0)
    x = (lon + 180.0) / 360.0 * 256.0
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * 256.0
    return x, y


def unmerc(x, y):
    lon = x / 256.0 * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / 256.0))))
    return lon, lat


class View:
    """Maps lon/lat to millimetres on a w x h frame that fits bbox with padding."""

    def __init__(self, bbox, w, h, pad=0.08):
        x0, y1 = merc(bbox[0], bbox[1]); x1, y0 = merc(bbox[2], bbox[3])
        bw, bh = max(x1 - x0, 1e-7), max(y1 - y0, 1e-7)
        s = max(bw / w, bh / h) * (1 + 2 * pad)        # merc units per mm
        s = max(s, 0.0016 / w * 256 / 360 * 2)          # never tighter than ~2 km across
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.s, self.w, self.h = s, w, h
        self.mx0, self.my0 = cx - s * w / 2, cy - s * h / 2
        self.lat = unmerc(cx, cy)[1]
        self.m_per_mm = s * EARTH / 256 * math.cos(math.radians(self.lat))

    def pt(self, lon, lat):
        x, y = merc(lon, lat)
        return (x - self.mx0) / self.s, (y - self.my0) / self.s

    def lonlat(self, mmx, mmy):
        return unmerc(self.mx0 + mmx * self.s, self.my0 + mmy * self.s)

    def bounds(self):
        lo0, la1 = self.lonlat(0, 0); lo1, la0 = self.lonlat(self.w, self.h)
        return lo0, la0, lo1, la1


# ---------- elevation ----------
def _tile(z, x, y):
    n = 2 ** z; x %= n
    if y < 0 or y >= n:
        return np.full((256, 256), -50.0, np.float32)
    p = os.path.join(CACHE, "dem", str(z), str(x), f"{y}.png")
    if not os.path.exists(p):
        req = urllib.request.Request(DEM_URL.format(z=z, x=x, y=y), headers={"User-Agent": UA})
        data = None
        for attempt in range(4):  # a dropped tile used to come back as flat sea (a blank band across the map)
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = r.read()
                break
            except Exception:
                time.sleep(1.5 * (attempt + 1))
        if data is None:
            return np.zeros((256, 256), np.float32)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + f".{threading.get_ident()}"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, p)
    a = np.asarray(Image.open(p).convert("RGB"), np.float32)
    return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768


def dem(view, px_per_mm, max_tiles=144, max_z=13):
    """Elevation grid (metres) covering the view at px_per_mm, plus metres per grid pixel."""
    W, H = int(view.w * px_per_mm), int(view.h * px_per_mm)
    need = view.s / px_per_mm                     # merc units per output pixel
    z = max(0, min(max_z, math.ceil(math.log2(1 / need))))
    while z > 0:
        sc = 2 ** z
        tx0, ty0 = int(view.mx0 * sc // 256), int(view.my0 * sc // 256)
        tx1, ty1 = int((view.mx0 + view.s * view.w) * sc // 256), int((view.my0 + view.s * view.h) * sc // 256)
        if (tx1 - tx0 + 1) * (ty1 - ty0 + 1) <= max_tiles:
            break
        z -= 1
    sc = 2 ** z
    tx0, ty0 = int(view.mx0 * sc // 256), int(view.my0 * sc // 256)
    tx1, ty1 = int((view.mx0 + view.s * view.w) * sc // 256), int((view.my0 + view.s * view.h) * sc // 256)
    jobs = [(tx, ty) for ty in range(ty0, ty1 + 1) for tx in range(tx0, tx1 + 1)]
    with ThreadPoolExecutor(8) as ex:
        tiles = list(ex.map(lambda t: _tile(z, *t), jobs))
    mosaic = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256), np.float32)
    for (tx, ty), a in zip(jobs, tiles):
        mosaic[(ty - ty0) * 256:(ty - ty0 + 1) * 256, (tx - tx0) * 256:(tx - tx0 + 1) * 256] = a
    # crop the exact window and resample smoothly to the output grid
    ox, oy = view.mx0 * sc - tx0 * 256, view.my0 * sc - ty0 * 256
    ex_, ey_ = ox + view.s * view.w * sc, oy + view.s * view.h * sc
    img = Image.fromarray(mosaic, "F").transform((W, H), Image.Transform.EXTENT, (ox, oy, ex_, ey_), Image.Resampling.BICUBIC)
    a = np.asarray(img, np.float32)
    f = (1 / sc) / (view.s / px_per_mm)            # output pixels per source pixel
    return _blur(a, int(round(f * 0.5))) if f > 1.6 else a, view.m_per_mm / px_per_mm


def _blur(a, r):
    if r < 1:
        return a
    r = min(r, 12)
    k = np.exp(-0.5 * (np.arange(-3 * r, 3 * r + 1) / r) ** 2); k /= k.sum()
    p = np.pad(a, 3 * r, mode="edge")
    p = np.apply_along_axis(lambda m: np.convolve(m, k, "valid"), 0, p)
    p = np.apply_along_axis(lambda m: np.convolve(m, k, "valid"), 1, p)
    return p


def _hillshade(z, cell, exag):
    gy, gx = np.gradient(z * exag, cell)
    slope = np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    out = np.zeros_like(z)
    for az, alt, wgt in ((315, 45, 0.6), (270, 50, 0.2), (360, 55, 0.2)):
        a, e = math.radians(360 - az + 90), math.radians(alt)
        out += wgt * (np.sin(e) * np.cos(slope) + np.cos(e) * np.sin(slope) * np.cos(a - aspect))
    return np.clip(out, 0, 1)


def terrain_png(z, cell, exag=None):
    """Swiss-style relief (after Imhof): muted sage-to-stone tints, cool blue-grey shadows, warm light, quiet sea."""
    land = z > 0.5
    lo, hi = (np.percentile(z[land], 1), np.percentile(z[land], 99.7)) if land.any() else (0, 1)
    t = np.clip((z - lo) / max(hi - lo, 1), 0, 1)
    stops = np.array([[168, 172, 128], [196, 194, 150], [221, 210, 172], [233, 222, 196], [244, 236, 218]], np.float32)
    pos = t * (len(stops) - 1)
    i = np.clip(pos.astype(int), 0, len(stops) - 2); f = (pos - i)[..., None]
    base = stops[i] * (1 - f) + stops[i + 1] * f
    if exag is None:
        exag = float(np.clip((cell / 20.0) ** 0.72, 1.8, 12.0))
    gy, gx = np.gradient(z * exag, cell)
    slope = np.arctan(np.hypot(gx, gy)); aspect = np.arctan2(-gx, gy)
    az, alt = math.radians(360 - 315 + 90), math.radians(45)
    hs = np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect)
    d = (hs - math.sin(alt))[..., None]
    contrast = (0.65 + 0.35 * t)[..., None]                 # aerial perspective: crisper up high
    shadow = np.array([74, 62, 60], np.float32); light = np.array([255, 246, 222], np.float32)
    k_sh = np.clip(-d / 0.707, 0, 1) * 0.85 * contrast
    k_li = np.clip(d / 0.293, 0, 1) * 0.32 * contrast
    col = base + (shadow - base) * k_sh + (light - base) * k_li
    sea = np.array([170, 196, 196], np.float32)
    col = np.where(land[..., None], col, sea)
    col += np.random.default_rng(5).normal(0, 3.2, col.shape[:2]).astype(np.float32)[..., None]  # film grain
    img = Image.fromarray(np.clip(col, 0, 255).astype(np.uint8), "RGB")
    buf = io.BytesIO(); img.save(buf, "JPEG", quality=90, optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def _nice(x):
    for m in (1, 2, 2.5, 5, 10):
        if x <= m * 10 ** math.floor(math.log10(x)):
            return m * 10 ** math.floor(math.log10(x))
    return 10 ** math.ceil(math.log10(x))


def contours_svg(z, px_per_mm, target=22, min_len_mm=4.0, stroke=0.11):
    land = z[z > 0.5]
    if land.size < 10:
        return "", 0
    lo, hi = float(land.min()), float(land.max())
    if hi - lo < 15:
        return "", 0
    step = _nice((hi - lo) / target)
    sm = _blur(z, max(1, int(px_per_mm * 0.6)))
    gen = contourpy.contour_generator(z=sm, name="serial")
    out = []
    first = math.ceil(lo / step) * step
    lv = first
    while lv <= hi:
        idx = round(lv / step) % 5 == 0
        for seg in gen.lines(lv):
            if len(seg) < 3:
                continue
            pts = seg / px_per_mm
            if np.sum(np.hypot(*np.diff(pts, axis=0).T)) < min_len_mm:
                continue
            pts = pts[:: max(1, len(pts) // 400)]
            d = "M" + "L".join(f"{x:.2f},{y:.2f}" for x, y in pts)
            out.append(f'<path d="{d}" stroke-width="{stroke * (2.0 if idx else 1):.2f}" opacity="{0.42 if idx else 0.24}"/>')
        lv += step
    return f'<g fill="none" stroke="{BROWN}" stroke-linejoin="round">{"".join(out)}</g>', step


# ---------- vector helpers ----------
def path_d(view, coords):
    pts = [view.pt(c[0], c[1]) for c in coords if c and c[0] is not None and c[1] is not None]
    if len(pts) < 2:
        return "M0,0"
    return "M" + "L".join(f"{x:.2f},{y:.2f}" for x, y in pts)


def halo(g_attrs, texts, halo_color=None, width=.6):
    """Readable labels: a stroked copy underneath, then the filled text."""
    body = "".join(texts)
    return (f'<g {g_attrs} fill="none" stroke="{halo_color or PAPER}" stroke-width="{width}" stroke-linejoin="round">{body}</g>'
            f'<g {g_attrs} stroke="none">{body}</g>')


def esc(s):
    return (str(s or "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def scalebar(view, x, y, maxw=32):
    m = _nice(view.m_per_mm * maxw / 1.6)
    while m / view.m_per_mm > maxw:
        m = _nice(m / 2.1)
    w = m / view.m_per_mm
    lab = f"{m / 1000:g} km" if m >= 1000 else f"{m:g} m"
    half = w / 2
    return (f'<g font-family="Montserrat" font-size="2.3" fill="{INK}">'
            f'<rect x="{x}" y="{y}" width="{half:.2f}" height="1" fill="{INK}"/>'
            f'<rect x="{x + half:.2f}" y="{y}" width="{half:.2f}" height="1" fill="#fff" stroke="{INK}" stroke-width=".2"/>'
            f'<text x="{x}" y="{y - 1}">0</text><text x="{x + w:.2f}" y="{y - 1}" text-anchor="end">{lab}</text></g>')


def north(x, y, s=1.0):
    return (f'<g transform="translate({x},{y}) scale({s})"><path d="M0,-5 L2.2,2.5 L0,1.2 L-2.2,2.5Z" fill="{INK}"/>'
            f'<text y="-6.2" text-anchor="middle" font-family="Montserrat" font-weight="700" font-size="2.6" fill="{INK}">N</text></g>')


def graticule(view, n=4):
    lo0, la0, lo1, la1 = view.bounds()
    st = _nice(max(lo1 - lo0, la1 - la0) / n)
    out = []
    def fmt(v, pos, neg):
        d = abs(v); deg = int(d); mi = round((d - deg) * 60)
        if mi == 60: deg, mi = deg + 1, 0
        return f"{deg}°{mi:02d}′{pos if v >= 0 else neg}"
    v = math.ceil(lo0 / st) * st
    while v < lo1:
        x, _ = view.pt(v, la0)
        if 6 < x < view.w - 6:
            out.append(f'<line x1="{x:.2f}" y1="0" x2="{x:.2f}" y2="1.8"/><line x1="{x:.2f}" y1="{view.h}" x2="{x:.2f}" y2="{view.h - 1.8}"/>'
                       f'<text x="{x + .6:.2f}" y="3.6" stroke="none">{fmt(v, "E", "W")}</text>')
        v += st
    v = math.ceil(la0 / st) * st
    while v < la1:
        _, y = view.pt(lo0, v)
        if 6 < y < view.h - 6:
            out.append(f'<line x1="0" y1="{y:.2f}" x2="1.8" y2="{y:.2f}"/><line x1="{view.w}" y1="{y:.2f}" x2="{view.w - 1.8}" y2="{y:.2f}"/>'
                       f'<text x="2.4" y="{y - .6:.2f}" stroke="none">{fmt(v, "N", "S")}</text>')
        v += st
    return f'<g stroke="{INK}" stroke-width=".2" fill="{INK}" font-family="Montserrat" font-size="1.9" opacity=".75">{"".join(out)}</g>'


SYM = {
    "water": lambda x, y: f'<circle cx="{x:.2f}" cy="{y:.2f}" r="1.05" fill="{WATER}" stroke="#fff" stroke-width=".3"/>',
    "falls": lambda x, y: f'<path d="M{x:.2f},{y - 1.4:.2f}l1.1,2.2h-2.2z" fill="{WATER}" stroke="#fff" stroke-width=".3"/>',
    "camp": lambda x, y: f'<path d="M{x:.2f},{y - 1.3:.2f}l1.4,2.4h-2.8z" fill="{GREEN}" stroke="#fff" stroke-width=".3"/>',
    "view": lambda x, y: f'<circle cx="{x:.2f}" cy="{y:.2f}" r="1.15" fill="#fff" stroke="{INK}" stroke-width=".35"/><circle cx="{x:.2f}" cy="{y:.2f}" r=".45" fill="{INK}"/>',
    "shelter": lambda x, y: f'<rect x="{x - .9:.2f}" y="{y - .9:.2f}" width="1.8" height="1.8" fill="{BROWN}" stroke="#fff" stroke-width=".3"/>',
    "peak": lambda x, y: f'<path d="M{x:.2f},{y - 1.2:.2f}l1.2,2h-2.4z" fill="{INK}"/>',
}
LEGEND = [("water", "Water source"), ("falls", "Waterfall"), ("camp", "Camp site"), ("view", "Viewpoint"), ("shelter", "Shelter / hut"), ("peak", "Summit")]


def parks_svg(view, parks, label=True, min_label_mm2=200):
    out, labs = [], []
    for p in parks or []:
        g = p.get("geom") or {}
        polys = g.get("coordinates") or []
        if g.get("type") == "Polygon":
            polys = [polys]
        if g.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        d = "".join(path_d(view, ring) + "Z" for poly in polys for ring in poly)
        out.append(f'<path d="{d}"/>')
        if label and p.get("label") and None not in p["label"] and p.get("name"):
            x, y = view.pt(*p["label"])
            area_mm2 = (p.get("area") or 0) * 1e6 / view.m_per_mm ** 2
            half = len(p["name"]) * 0.85
            if area_mm2 > min_label_mm2 and half + 3 < x < view.w - half - 3 and 6 < y < view.h - 6 and p["name"] not in [l[2] for l in labs]:
                labs.append((x, y, p["name"]))
    g = (f'<g fill="{GREEN}" fill-opacity=".16" stroke="{GREEN}" stroke-width=".25" stroke-opacity=".7" fill-rule="evenodd">{"".join(out)}</g>')
    t = [f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="middle">{esc(n.upper())}</text>' for x, y, n in labs[:6]]
    return g, halo(f'font-family="Montserrat" font-style="italic" font-weight="600" font-size="2.3" letter-spacing=".35" fill="{GREEN}"', t)


def map_svg(view, *, px_per_mm=6, exag=None, contours=True, contour_target=22, parks=None, park_labels=True, layers="", furniture=True, attribution=True, frame=True, max_z=13, cid="m"):
    """Base map + caller's layers. Returns an SVG string sized view.w x view.h mm."""
    z, cell = dem(view, px_per_mm, max_z=max_z)
    jpg = terrain_png(z, cell, exag)
    cont, step = contours_svg(z, px_per_mm, target=contour_target) if contours else ("", 0)
    pk, pl = parks_svg(view, parks, park_labels)
    W, H = view.w, view.h
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}">',
             f'<defs><clipPath id="{cid}c"><rect width="{W}" height="{H}"/></clipPath></defs><g clip-path="url(#{cid}c)">',
             f'<image width="{W}" height="{H}" preserveAspectRatio="none" xlink:href="data:image/jpeg;base64,{jpg}"/>',
             pk, cont, layers, pl, "</g>"]
    if furniture:
        parts.append(f'<rect x="{W - 60}" y="{H - 9.5}" width="60" height="9.5" fill="{PAPER}" fill-opacity=".85"/>' if attribution else "")
        parts.append(scalebar(view, W - 56, H - 4.5, 30))
        parts.append(north(W - 8, 12))
        parts.append(graticule(view))
        if step:
            parts.append(f'<text x="{W - 20}" y="{H - 5.6}" font-family="Montserrat" font-size="1.9" fill="{BROWN}">Contours {step:,g} m</text>')
    if attribution:
        parts.append(f'<text x="{W - 2}" y="{H - 1.2}" text-anchor="end" font-family="Montserrat" font-size="1.6" fill="{INK}" opacity=".7">'
                     f'Trails © OpenStreetMap contributors · Terrain: Mapzen/AWS terrain tiles (SRTM, GMTED)</text>')
    if frame:
        parts.append(f'<rect width="{W}" height="{H}" fill="none" stroke="{INK}" stroke-width=".5"/>')
    parts.append("</svg>")
    return "".join(parts)


# ---------- charts ----------
def profile_svg(profile, w, h, *, color=ROUTE, compact=False):
    pts = [(float(p[0]), float(p[1])) for p in profile or [] if p and p[1] is not None]
    if len(pts) < 2:
        return ""
    L = 13 if not compact else 11; B = 6; T = 3; R = 2
    km = pts[-1][0] or 1
    e0, e1 = min(p[1] for p in pts), max(p[1] for p in pts)
    span = max(e1 - e0, 30)
    st = _nice(span / 4)
    lo = math.floor(e0 / st) * st; hi = max(math.ceil(e1 / st) * st, lo + st)
    X = lambda k: L + (w - L - R) * k / km
    Y = lambda e: T + (h - T - B) * (1 - (e - lo) / (hi - lo))
    line = "M" + "L".join(f"{X(k):.2f},{Y(e):.2f}" for k, e in pts)
    area = line + f"L{X(km):.2f},{h - B}L{X(0):.2f},{h - B}Z"
    g = []
    v = lo
    while v <= hi + 1e-6:
        g.append(f'<line x1="{L}" x2="{w - R}" y1="{Y(v):.2f}" y2="{Y(v):.2f}" stroke="{INK}" stroke-width=".1" opacity=".35"/>'
                 f'<text x="{L - 1.2}" y="{Y(v) + .8:.2f}" text-anchor="end">{v:,.0f} m</text>')
        v += st
    ks = _nice(km / 6)
    k = 0.0
    while k <= km + 1e-6:
        g.append(f'<text x="{X(k):.2f}" y="{h - 1.6}" text-anchor="middle">{k:g}{" km" if k == 0 else ""}</text>')
        k += ks
    gid = f"{abs(hash(tuple(pts))):x}"  # one gradient each: a shared id loses its colour on later pages
    imax = max(range(len(pts)), key=lambda i: pts[i][1])
    mx, my = X(pts[imax][0]), Y(pts[imax][1])
    anchor = "end" if mx > w * 0.8 else ("start" if mx < w * 0.2 else "middle")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}" font-family="Montserrat" font-size="2.1" fill="{INK}">'
            f'<defs><linearGradient id="pg{gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#F2A91E" stop-opacity=".85"/><stop offset="1" stop-color="#F2A91E" stop-opacity=".12"/></linearGradient></defs>'
            f'{"".join(g)}<path d="{area}" fill="#F2A91E" fill-opacity=".45"/><path d="{line}" fill="none" stroke="{color}" stroke-width=".45" stroke-linejoin="round"/>'
            f'<line x1="{L}" x2="{w - R}" y1="{h - B}" y2="{h - B}" stroke="{INK}" stroke-width=".25"/>'
            f'<circle cx="{mx:.2f}" cy="{my:.2f}" r=".8" fill="{INK}"/><text x="{mx:.2f}" y="{my - 1.4:.2f}" text-anchor="{anchor}" font-weight="700">{pts[imax][1]:,.0f} m</text></svg>')


MONTHS = "JFMAMJJASOND"
MON3 = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def best_set(best):
    if not best:
        return set()
    s = set()
    for part in str(best).replace("—", "–").replace("-", "–").split(","):
        bits = [b.strip()[:3] for b in part.split("–")]
        try:
            a = MON3.index(bits[0]); b = MON3.index(bits[-1])
        except ValueError:
            continue
        i = a
        while True:
            s.add(i)
            if i == b: break
            i = (i + 1) % 12
    return s


def climate_svg(clim, best, w, h):
    if not clim or len(clim) != 12:
        return ""
    good = best_set(best)
    L, B, T = 2, 6, 4
    cw = (w - L * 2) / 12
    tmin = min(c[0] for c in clim); tmax = max(c[1] for c in clim)
    tlo, thi = math.floor(min(tmin, 0) / 5) * 5, math.ceil(tmax / 5) * 5 + 5
    rmax = max(max(c[2] for c in clim), 50)
    ch = h - B - T
    Yt = lambda t: T + ch * (1 - (t - tlo) / (thi - tlo))
    g = []
    for i, (lo, hi, rain) in enumerate(clim):
        x = L + i * cw
        if i in good:
            g.append(f'<rect x="{x:.2f}" y="0" width="{cw:.2f}" height="{h - B + 1}" fill="{MUSTARD}" opacity=".28"/>')
        rh = ch * 0.55 * rain / rmax
        g.append(f'<rect x="{x + cw * .18:.2f}" y="{h - B - rh:.2f}" width="{cw * .64:.2f}" height="{rh:.2f}" fill="{WATER}" opacity=".35"/>')
        g.append(f'<rect x="{x + cw * .36:.2f}" y="{Yt(hi):.2f}" width="{cw * .28:.2f}" height="{max(Yt(lo) - Yt(hi), .5):.2f}" rx=".6" fill="{ROUTE}"/>')
        g.append(f'<text x="{x + cw / 2:.2f}" y="{Yt(hi) - .8:.2f}" text-anchor="middle" font-size="1.7">{hi:.0f}°</text>')
        g.append(f'<text x="{x + cw / 2:.2f}" y="{h - 1.6}" text-anchor="middle" font-weight="{700 if i in good else 400}">{MONTHS[i]}</text>')
    g.append(f'<line x1="{L}" x2="{w - L}" y1="{h - B}" y2="{h - B}" stroke="{INK}" stroke-width=".25"/>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}" font-family="Montserrat" font-size="2.1" fill="{INK}">{"".join(g)}</svg>'
