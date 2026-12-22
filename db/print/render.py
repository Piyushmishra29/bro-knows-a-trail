"""Printable products (#114): state guide and trail guide (A4), map poster (A3/A2), rendered with WeasyPrint.

Look: a 1970s outdoor-magazine / field-guide feel taken from the moodboard (see film.py for the measured grade):
film-graded full-bleed photos, Fraunces lowercase titles, Montserrat tracked caps, cream paper with grain,
mustard / tomato / forest accents. Cover photos: the best-ranked featured trail with a usable photo.
"""
import base64, hashlib, io, json, math, os, re, sys, time, urllib.error, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # run with python -I

import segno
from PIL import Image
from weasyprint import HTML
from weasyprint.text.fonts import FontConfiguration

import film, maps
import numpy as np
from maps import View, esc, INK, ROUTE, GREEN, PAPER, MUSTARD

API = os.environ.get("API_BASE", "http://api:3000")
SITE = os.environ.get("SITE_BASE", "https://trails.broknowsaspot.online")
BRAND = os.environ.get("BRAND_DIR", "/brand")
CACHE = maps.CACHE
HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = "5"  # bump to re-render every cached PDF after a layout change
EDITION = "Winter 2026–27"
CREAM, SAND, TOMATO, FOREST = "#F4ECD8", "#DDD2B1", "#B3242B", "#3E4129"
SLATE = "#27708E"


def _load(name):
    try:
        return json.load(open(os.path.join(HERE, "data", name)))
    except Exception:
        return {}


COVERS = _load("covers.json")          # CLIP picks: {"states": {slug: [photo, ...]}, "scores": {thumb: score}}
OUTLINES = _load("india_outlines.json")  # simplified state outlines (J&K and Ladakh left out on purpose)
SCORES = COVERS.get("scores", {})


class NotFound(Exception):
    pass


def api(fn, **q):
    url = f"{API}/rpc/{fn}?" + urllib.parse.urlencode(q)
    for attempt in range(3):  # a busy database under a parallel render: wait and try again
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=60) as r:
                d = json.load(r)
            break
        except (TimeoutError, urllib.error.URLError):
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))
    d = d[0] if isinstance(d, list) and d and fn == "trail" else d
    if fn == "trail" and d and d.get("card"): drop_noisy(d["card"], d)
    return d


def api_post(fn, body):
    req = urllib.request.Request(f"{API}/rpc/{fn}", data=json.dumps(body).encode(),
                                 headers={"Accept": "application/json", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


# the site's landscape test (photo_score.sql), for photos it never reviewed: read from the file title instead of categories
LANDSCAPE = re.compile(r"mountain|\bhills?\b|\bpeaks?\b|trek|trail|waterfall|\bfalls\b|landscape|\bviews?\b|valley|\blakes?\b|\bforts?\b|forest|"
                       r"national park|\brivers?\b|sunrise|sunset|\bpass\b|glacier|ridge|summit|panoram(?!io)|meadow|cliff|gorge|canyon|\brange\b|caves?|"
                       r"\bmt\.?\s|\bmount\b|gunung|\bdake\b|-dake|\byama\b|-san\b|\bshan\b|\bsan\b|\bbong\b|\bdoi\b|\bphu\b|crater|volcano|caldera|"
                       r"\bkora\b|plateau|alpine|snow|\bcamp\b|hiking|scenery|vista", re.I)


def unscored_ok(p):
    t = (p.get("title") or "") + " " + (p.get("page") or "")
    if BAD_PHOTO.search(t):
        return False
    words = LANDSCAPE.search(t)
    unreadable = not re.search(r"[A-Za-z]{4}", re.sub(r"https?://\S+|File:|\.jpe?g", "", p.get("title") or ""))  # e.g. a Japanese title
    if not (words or unreadable):
        return False
    im = photo_img(p["thumb"], 300)
    if im is None:
        return False
    g = np.asarray(im.convert("L"), np.float32) / 255
    ok = float(np.abs(np.diff(g, axis=1)).mean()) > 0.012 and 0.12 < float(g.mean()) < 0.9
    if ok and not words:  # no words to go on: it has to look like an outdoor view (sky above, detail below)
        h = g.shape[0] // 3
        ok = float(g[:h].mean()) > float(g[-h:].mean()) + 0.04 and float(np.abs(np.diff(g[-h:], axis=1)).mean()) > 0.02
    return ok


CLAIMS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "photo_claims.json")
OWNERS = (json.load(open(CLAIMS_FILE)) if os.path.exists(CLAIMS_FILE) else {}).get("owners", {})
CLAIMED = set()  # file names this book must not use: another book printed them first (set per book in state_guide)


def photo_fn(p):
    """The Wikimedia file name of a photo, lower case: the same photo has the same name in every book."""
    page = urllib.parse.unquote(p.get("page") or "")
    if "File:" in page:
        return page.split("File:", 1)[1].replace(" ", "_").lower()
    t = urllib.parse.unquote(p.get("thumb") or "")
    m = re.search(r"/thumb/[0-9a-f]/[0-9a-f]{2}/([^/]+)/", t) or re.search(r"/[0-9a-f]/[0-9a-f]{2}/([^/]+)$", t)
    return (m.group(1) if m else t.rsplit("/", 1)[-1]).replace(" ", "_").lower()


SKIP_NOW = []  # this book's rejects from cover_skip.json: a title match keeps the photo off every page of the book


PHOTO_DROP = set(json.load(open(os.path.join(HERE, "data", "photo_drop.json"))))  # pages of photos that show the wrong place, or nothing worth a page


def claimed(p):
    if p.get("page") in PHOTO_DROP:
        return True
    if SKIP_NOW and any(k.lower() in (p.get("title") or "").lower() for k in SKIP_NOW):
        return True
    return bool(CLAIMED) and re.sub(r"[-_\s]", "", photo_fn(p)) in CLAIMED


def keep_reviewed(*trails):
    """Drop photos that did not pass the landscape review (the site's raw photo set has selfies, cars and huts).
    Photos the review never saw (no categories, mostly abroad) get the print-side check instead."""
    pages = [p.get("page") for t in trails if t for p in (t.get("photos") or []) if p.get("page")]
    good = set(api_post("print_good_photos", {"pages": pages}) or []) if pages else set()
    fresh = set(api_post("print_unscored", {"pages": pages}) or []) if pages else set()
    for t in trails:
        for p in (t or {}).get("photos") or []:
            if p.get("page") in fresh and unscored_ok(p):
                good.add(p["page"])
    for t in trails:
        if t:
            t["photos"] = [p for p in (t.get("photos") or []) if p.get("page") in good and not claimed(p)]


# ---------- photos ----------
def _fetch(url):
    """Cached download. A 404 is remembered (empty file); rate limits and timeouts are retried and never cached."""
    k = hashlib.sha1(url.encode()).hexdigest()
    p = os.path.join(CACHE, "img", k[:2], k)
    if os.path.exists(p):
        return open(p, "rb").read() if os.path.getsize(p) else None
    data, missing = None, False
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": maps.UA}), timeout=25) as r:
                if r.headers.get_content_type().startswith("image/"):
                    data = r.read(25_000_000)
                else:
                    missing = True
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                ra = float(e.headers.get("Retry-After") or 0)
                if ra > 60:  # a long block: stop asking (asking again only extends it); not cached, so a later run retries
                    break
                time.sleep(min(ra or 2 ** attempt, 20)); continue
            missing = e.code in (400, 403, 404, 410); break
        except Exception:
            time.sleep(1 + attempt)
    if data or missing:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = f"{p}.{os.urandom(6).hex()}.tmp"  # every container is process 1, so the pid is not unique
        with open(tmp, "wb") as f:
            f.write(data or b"")
        os.replace(tmp, p)
    return data


def _wider(u):
    """Wikimedia files bigger than the 1,920 px one: the 3,840 px rendition, then the original."""
    m = re.match(r"(https://)(?:upload|thumb)(\.wikimedia\.org/wikipedia/\w+/)thumb/(\w/\w\w/[^/]+)/1920px-", u)
    return [u.replace("/1920px-", "/3840px-"), f"{m[1]}upload{m[2]}{m[3]}"] if m and re.search(r"\.jpe?g$", m[3], re.I) else []


def photo_img(url, max_px=1800, full=False):
    """The photo as a PIL image, trying a larger Wikimedia rendition first.
    full: the photo fills an upright page, so a landscape one is sized by its height and needs a wider file."""
    if not url:
        return None
    if url.startswith("/"):
        url = SITE + url
    tries = [url]
    m = re.search(r"/(\d+)px-", url)
    if m and "wikimedia.org" in url:
        tries = [url.replace(m.group(0), f"/{s}px-") for s in (1920, 1280) if int(m.group(1)) < s] + [url]
    if "inaturalist-open-data" in url and max_px > 700:  # "large" is 1,024 px; the original is up to 2,048
        tries = [re.sub(r"/(large|medium)\.", "/original.", url)] + tries
    for u in tries:
        data = _fetch(u)
        if not data:
            continue
        try:
            im = Image.open(io.BytesIO(data)); im.draft("RGB", (max_px, max_px)); im = im.convert("RGB")
        except Exception:
            continue
        if full and im.width > im.height and max_px >= 1900:
            for b in _wider(u):
                try:
                    z = _fetch(b); z = z and Image.open(io.BytesIO(z)).convert("RGB")
                except Exception:
                    z = None
                if z and z.height > im.height and abs(z.width / z.height - im.width / im.height) < .02:
                    im = z; break
            k = min(1, 1800 / im.height); max_px = max(max_px, int(im.width * k))
        im.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
        return im
    return None


def photo_uri(url, max_px=1800, grade=True, **kw):
    im = photo_img(url, max_px)
    if im is None:
        return None
    return film.to_uri(film.grade(im, **kw) if grade else im)


ESSAY_BAD = re.compile(r"\b(casinos?|by night|night|crowds?|bottles?|plastic|garbage|litter|traffic|\d{6})\b|tunnel", re.I)
BACK_BAD = re.compile(r"\b(horse|pony|mule|cow|cattle|buffalo|yak|dog|goat|sheep|monkey|macaque|langur|bird|butterfly|insect|spider|"
                      r"flower|orchid|close-?up|macro|night|lights|tent|camp ?site|homestay|lodge|guest ?house|people|group|team|temple|church|mosque|shrine|"
                      r"stupa|chorten|gate|gateway|arch|statue|elephant|building|house|street|road|highway|bridge|town|city|village|market|"
                      r"station|tower|ruins?|wall|interior|inside|festival|ceremony|museum|babbler|hornbill|deer|tarsier|camp|pillar|palace|diwan|"
                      r"tunnel|railway|caves?|devi\d*|mandir|tank|church|paul|mahal|motinagar|lizard|calotes|tempal|rampart|kangla|"
                      r"[a-z]+ (beach|morning) tour|mumbai morning|ramparts?|tanks?|bicycles?|bikes?|cycling|caf[eé]|tables?|granary|steps|stairs|"
                      r"structure|lamps?|street ?lights?|roadside|glide|paraglid\w*|unpacking|biratnagar|dams?|loggias?|apartments?|flats)\b", re.I)
BAD_PHOTO = re.compile(r"swings?\b|playground|nature park|pakistan|islamabad|murree|rawalpindi|muzaffarabad|gilgit|skardu|abbottabad|view of earth|\biss0|\bnasa\b|\bmap\b|logo|diagram|sign ?board|\bsign\b|board|plaque|inscription|notice|poster|satellite|selfie|portrait|driving|\bcar\b|bus stand"
                       r"|caf[eé]|restaurant|hotel|lobby|interior|inside|\bshop|market|\bmall\b|\broom\b|kitchen|\bfood|dish|thali|menu|office|school|hospital|museum|"
                       r"railway station|airport|wiki loves schools|\bward\b|toilet|parking|traffic|construction|excavator|digger|truck|bulldozer|crane|lorry|jcb|"
                       r"behind bars|\bcage|\bzoo\b|captive|at night|illuminated|\bextent\b|\barmy\b|soldier|personnel|\.png\b|\.svg\b|\.gif\b", re.I)


def best_photo(photos):
    """CLIP's favourite among a trail's photos when we have scores, else the first sensible one."""
    ok = [p for p in photos or [] if p and p.get("thumb") and not BAD_PHOTO.search((p.get("title") or "") + " " + p["thumb"])]
    if not ok:
        return None
    scored = [p for p in ok if p["thumb"] in SCORES]
    return max(scored, key=lambda p: SCORES[p["thumb"]]) if scored else ok[0]


def tidy_title(t):
    """Commons file titles for the credits: no leading '...', Flickr ids or '- panoramio' tails."""
    t = re.sub(r"^File:\s*", "", t or "Photo")
    if any(ord(ch) >= 0x250 for ch in t) and len(re.findall(r"[A-Za-z]", re.sub(r"\.\w{3,4}$", "", t))) < 4: return "Title not in Latin script"
    t = re.sub(r"^[.…\s_-]+", "", t)
    t = re.sub(r"\s*-\s*panoramio(\s*\(\d+\))?$|\s*\(\d{6,}\)$", "", t, flags=re.I).strip()
    t = re.sub(r"(?<![\d.,])(\d{4,})(?=\s?(?:m|km)\b)", lambda m: f"{int(m.group(1)):,}", t)
    return (t[:88] + "…") if len(t) > 90 else (t or "Photo")


class Credits:
    def __init__(self):
        self.items, self.seen = [], set()

    def add(self, ph, where):
        if not ph or ph.get("thumb") in self.seen:
            return
        self.seen.add(ph.get("thumb")); self.items.append((where, ph))

    def html(self):
        if not self.items:
            return ""
        li = "".join(f'<li><b>{esc(w)}</b> · “{esc(tidy_title(p.get("title")))}” by {esc(tidy_author(p.get("author")))}'
                     f' · {esc(p.get("license") or "")} · {esc(p.get("source") or "")}'
                     f'{" · " + esc(p["page"]) if p.get("page") else ""}</li>' for w, p in self.items)
        return f'<h3>Photographs</h3><ol class="credits">{li}</ol>'


CYR = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяАБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ",
               ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u", "f", "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya",
                "A", "B", "V", "G", "D", "E", "E", "Zh", "Z", "I", "Y", "K", "L", "M", "N", "O", "P", "R", "S", "T", "U", "F", "Kh", "Ts", "Ch", "Sh", "Shch", "", "Y", "", "E", "Yu", "Ya"]))


def latin_name(a):
    """The print fonts have Latin letters only: transliterate Cyrillic, drop other scripts, and say so if nothing is left."""
    a = "".join(CYR.get(ch, ch) for ch in a or "")
    out = "".join(ch for ch in a if ord(ch) < 0x250).strip(" .,-_()")
    return re.sub(r"\(\s*\)|\s{2,}", " ", out).strip() if re.search(r"[A-Za-z]{2}", out) else "a Wikimedia Commons user"


def tidy_author(a):
    """Commons 'author' fields are sometimes a sentence: 'This Photo was taken by X. Feel free to…' -> 'X'."""
    a = re.sub(r"<[^>]+>", "", a or "").strip()
    m = re.search(r"(?:taken|photographed|photo|uploaded|shot)\s+by\s+(.+?[a-z]{2})(?:\.\s|[,;(]|$)", a, re.I)
    if m:
        a = m.group(1)
    a = re.split(r"(?<=[a-z]{3})\.\s|;|\s\(|\n", a)[0].strip(" .,-")
    a = latin_name(a) if a else a
    return (a[:38] + "…") if len(a) > 40 else (a or "unknown")


def credit_line(ph):
    return esc(f'Photo: {tidy_author(ph.get("author"))} · {ph.get("license") or ""} · {ph.get("source") or ""}') if ph else ""


# ---------- small parts ----------
def qr(url, mm, dark=INK):
    s = segno.make(url, error="m").svg_inline(scale=1, border=0, dark=dark, omitsize=True)
    return f'<div class="qr" style="width:{mm}mm;height:{mm}mm">{s}</div>'


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


def trail_url(tid, name=None):
    return f"{SITE}/trail/{tid}" + (f"-{slug(name)}" if name else "")


def trim(text, n):
    t = re.sub(r"\s+", " ", text or "").strip()
    if len(t) <= n:
        return t
    cut = t[:n]
    k = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[:k + 1] if k > n * 0.5 else cut.rsplit(" ", 1)[0] + "…"


def fmt_km(v):
    return "–" if v is None else f"{float(v):g} km"


def fmt_m(v):
    return "–" if v is None else f"{int(v):,} m"


def fmt_h(v):
    if not v:
        return "–"
    h = float(v); hh = int(h); mm = int(round((h - hh) * 60 / 5) * 5)
    if mm == 60: hh, mm = hh + 1, 0
    return f"{hh} h {mm:02d}" if hh else f"{mm} min"


def star(mm, ink=True, cls=""):
    return f'<img class="{cls}" style="width:{mm}mm;height:{mm}mm" src="file://{BRAND}/star-{"ink" if ink else "cream"}.svg" alt="">'


def barcode(seed, w=24, h=9, color=CREAM):
    return f'<div class="bc">{_barcode(seed, w, h, color)}</div>'


def _barcode(seed, w, h, color):
    """Decorative edition barcode (a print-object detail from the moodboard). Not a real code."""
    hx = hashlib.sha1(seed.encode()).digest()
    bars, x = [], 0.0
    for b in hx * 2:
        bw = 0.25 + (b % 4) * 0.22
        if (b >> 3) & 1:
            bars.append(f'<rect x="{x:.2f}" width="{bw:.2f}" height="{h - 2.6}"/>')
        x += bw + 0.18
        if x > w:
            break
    digits = "".join(str(b % 10) for b in hx[:11])
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}" fill="{color}">{"".join(bars)}'
            f'<text x="0" y="{h - .2}" font-family="Montserrat" font-size="2" letter-spacing=".45">{digits[0]} {digits[1:6]} {digits[6:]}</text></svg>')


def title_size(text, width_mm, max_pt, per_char=0.5):
    """Point size that fits the longest line of a lowercase Fraunces title across width_mm."""
    longest = max(len(l) for l in text.split("\n"))
    return min(max_pt, width_mm * 2.835 / (per_char * max(longest, 1)))


def split_title(name, max_chars=12):
    words = name.split()
    if len(name) <= max_chars or len(words) == 1:
        return name
    best = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
    return " ".join(words[:best]) + "\n" + " ".join(words[best:])


def stickers(t):
    """Up to two round badges stuck on the photo, from facts we actually have."""
    import magpages
    c = t["card"]; out = []
    best = maps.best_set(c.get("best_months") or t.get("best_months"))
    if t.get("permit_likely"): out.append(("PERMIT", "NEEDED", TOMATO))
    if (c.get("max_ele") or 0) >= 1500: out.append(("HIGH POINT", fmt_m(c.get("max_ele")), FOREST))
    if best and not (best & {5, 6, 7}) and SERIES.get(NOW.get("slug"), {}).get("country", "India") in magpages.MONSOON: out.append(("SKIP THE", "MONSOON", TOMATO))
    if (t.get("viewpoint_count") or 0) >= 2: out.append(("BIG", "VIEWS", FOREST))
    if (t.get("water_count") or 0) > 0: out.append(("WATER", "ON ROUTE", SLATE))
    if (c.get("route_type") or "").lower().startswith(("loop", "circular")): out.append(("LOOP", "ROUTE", FOREST))
    rot = (-9, 7)
    return "".join(f'<div class="stk" style="background:{col};transform:rotate({rot[i]}deg)"><span>{a}</span><b>{b}</b></div>'
                   for i, (a, b, col) in enumerate(out[:2]))


def bro_tip(t):
    c = t["card"]; h = c.get("hours") or 0; tips = []
    if h >= 11: tips.append(f"About {round(h)} hours of walking in all. Split it over {math.ceil(h / 7)} days.")
    elif h >= 5: tips.append(f"About {fmt_h(h)} of walking. Start by 6 am.")
    elif h >= 2.5: tips.append(f"About {fmt_h(h)} of walking. Start early, it gets hot by noon.")
    elif h: tips.append(f"Short walk, about {fmt_h(h)}. Good at sunrise or sunset.")
    elif (c.get("km") or 0) > 40: tips.append(f"A multi-day route of {fmt_km(c['km'])}. Plan it in stages of 12 to 18 km a day.")
    if (t.get("water_count") or 0) == 0: tips.append("No water on the map. Carry 2 to 3 litres.")
    else: tips.append("There's water on the way. Filter or treat it.")
    if (t.get("descent_m") or 0) >= 600: tips.append(f"{fmt_m(t.get('descent_m'))} of descent. Take poles.")
    elif t.get("nearest_town"): tips.append(f"Nearest village: {t['nearest_town']}. Buy food and water there.")
    return '<div class="tip"><h5>Bro tip</h5><ul>' + "".join(f"<li>{esc(x)}</li>" for x in tips[:3]) + "</ul></div>"


CLICHE = re.compile(r"\bnestled\b|breathtaking|hidden gem|must[- ](?:visit|see)|paradise for|stunning natural beauty", re.I)


def pull_and_body(text, body_len=300):
    text = (text or "").strip()
    if CLICHE.search(text):  # brochure sentences go; the page falls back to the plain facts when nothing is left
        text = " ".join(x for x in re.split(r"(?<=[.!?])\s+", text) if not CLICHE.search(x))
    m = re.match(r"(.{30,150}?[.!?])\s+(.*)", text, re.S)
    if not m:
        return "", trim(text, body_len)
    return m.group(1), trim(m.group(2), body_len)


def did_you_know(lst):
    def top(key):
        xs = [x for x in lst if x.get(key)]
        return max(xs, key=lambda x: x[key]) if xs else None
    hi, lo, cl = top("max_ele"), top("km"), top("rise")
    sc = season_counts(lst); bm = max(range(12), key=lambda i: sc[i])
    months = "January February March April May June July August September October November December".split()
    boxes = []
    if hi: boxes.append(("Highest", fmt_m(hi["max_ele"]), hi["name"]))
    if cl: boxes.append(("Biggest height range", fmt_m(cl["rise"]), cl["name"]))
    if lo: boxes.append(("Longest", fmt_km(lo["km"]), lo["name"]))
    if sc[bm]: boxes.append(("Best month", months[bm][:3].upper(), f"Good for {sc[bm]} routes"))
    return '<div class="dyk">' + "".join(f'<div class="dbox"><h5>{esc(a)}</h5><b>{esc(b)}</b><p>{esc(c)}</p></div>' for a, b, c in boxes[:4]) + "</div>"


MON_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def fmt_months(best):
    """'jan-may, oct-dec' -> 'Oct–May'; at most two ranges, so the stats row never overflows."""
    ms = maps.best_set(str(best).title() if best else best)
    if not ms:
        return "–"
    if len(ms) == 12:
        return "year-round"
    runs = []
    for a in [i for i in range(12) if i in ms and (i - 1) % 12 not in ms]:
        b = a
        while (b + 1) % 12 in ms and (b + 1) % 12 != a:
            b = (b + 1) % 12
        runs.append(MON_ABBR[a] if a == b else f"{MON_ABBR[a]}–{MON_ABBR[b]}")
    return " · ".join(runs[:2]) + (" +" if len(runs) > 2 else "")


def stats_line(c):
    cells = [(fmt_km(c.get("km")), "distance"), (fmt_m(c.get("rise")) if c.get("rise") is not None else "–", "low to high"),
             (fmt_m(c.get("max_ele")), "high point"), (fmt_h(c.get("hours")), "walking"),
             ((c.get("difficulty") or "–").lower(), "grade"), (fmt_months(c.get("best_months")), "best")]
    return '<div class="sline">' + "".join(f'<div><b{" class=sm" if len(v) > 8 else ""}>{esc(v)}</b><span>{esc(k)}</span></div>' for v, k in cells) + "</div>"


def runhead(left, right):
    return f'<header class="runhead">{star(4)}<span>{esc(left)}</span><span class="r">{esc(right)}</span></header>'


# ---------- map layers ----------
def route_layer(view, geom, *, width=0.8, casing=1.8, color=ROUTE, dash=None, casing_color="#FFF8EA"):
    lines = geom.get("coordinates") if isinstance(geom, dict) else geom
    if isinstance(geom, dict) and geom.get("type") == "LineString":
        lines = [lines]
    if lines and lines[0] and isinstance(lines[0][0], (int, float)):  # bare list of points
        lines = [lines]
    ds = [maps.path_d(view, l) for l in lines or [] if len(l) > 1]
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    cas = "".join(f'<path d="{d}" stroke="{casing_color}" stroke-opacity=".95" stroke-width="{casing}"/>' for d in ds) if casing else ""
    return (f'<g fill="none" stroke-linecap="round" stroke-linejoin="round">' + cas
            + "".join(f'<path d="{d}" stroke="{color}" stroke-width="{width}"{dash_attr}/>' for d in ds) + "</g>")


def ends_layer(view, geom, loop=False):
    lines = geom.get("coordinates") or []
    if geom.get("type") == "LineString":
        lines = [lines]
    if not lines or not lines[0]:
        return ""
    sx, sy = view.pt(*lines[0][0][:2]); ex, ey = view.pt(*lines[-1][-1][:2])
    out = '<g font-family="Montserrat" font-weight="800" font-size="2.1" text-anchor="middle">'
    if not loop and math.hypot(ex - sx, ey - sy) > 3:
        out += f'<circle cx="{ex:.2f}" cy="{ey:.2f}" r="2" fill="{ROUTE}" stroke="{CREAM}" stroke-width=".45"/><text x="{ex:.2f}" y="{ey + .75:.2f}" fill="{CREAM}">F</text>'
    out += f'<circle cx="{sx:.2f}" cy="{sy:.2f}" r="2" fill="{FOREST}" stroke="{CREAM}" stroke-width=".45"/><text x="{sx:.2f}" y="{sy + .75:.2f}" fill="{CREAM}">S</text></g>'
    return out


FEAT = {"water": "water", "falls": "falls", "camp": "camp", "view": "view", "shelter": "shelter"}
PLACE_KIND = {"peak": "peak", "peak / hike": "peak", "volcano": "peak", "waterfall": "falls", "viewpoint": "view", "wilderness_hut": "shelter", "alpine_hut": "shelter"}


def symbols_layer(view, features, places, label_places=True):
    out, labs, used = [], [], set()
    for f in features or []:
        k = FEAT.get(f.get("kind"))
        if not k or f.get("x") is None or f.get("y") is None:
            continue
        x, y = view.pt(f["x"], f["y"])
        if 0 < x < view.w and 0 < y < view.h:
            out.append(maps.SYM[k](x, y)); used.add(k)
    for p in places or []:
        k = PLACE_KIND.get(p.get("kind"))
        if not k or p.get("x") is None or p.get("y") is None:
            continue
        x, y = view.pt(p["x"], p["y"])
        if not (3 < x < view.w - 3 and 3 < y < view.h - 3):
            continue
        out.append(maps.SYM[k](x, y)); used.add(k)
        if label_places and p.get("name"):
            lab = esc(poi_name(p["name"])) + (f' <tspan font-weight="400">{int(p["ele"]):,}</tspan>' if p.get("ele") and k == "peak" else "")
            chars = len(poi_name(p["name"])) + (6 if p.get("ele") and k == "peak" else 0)
            width = chars * 1.3
            right = x + 2 + width < view.w - 2
            if not right and x - 2 - width < 2:
                continue  # fits neither side: keep the symbol, drop the label
            if y < view.h * 0.38 and (x + 2 + width if right else x) > view.w * 0.72:
                continue  # the round stickers sit in the top-right corner
            labs.append(f'<text x="{x + 1.8 if right else x - 1.8:.2f}" y="{y + .8:.2f}" text-anchor="{"start" if right else "end"}">{lab}</text>')
    lab = maps.halo(f'font-family="Montserrat" font-weight="700" font-size="2.1" fill="{INK}"', labs[:14], halo_color="#F6EEDC", width=.7)
    return "".join(out) + lab, used


def legend_html(used, route=True, route_label="Route"):
    items = []
    if route:
        items.append(f'<span><svg width="7mm" height="3mm" viewBox="0 0 7 3"><path d="M0,1.5H7" stroke="#FFF8EA" stroke-width="1.8"/><path d="M0,1.5H7" stroke="{ROUTE}" stroke-width=".8"/></svg>{route_label}</span>')
        items.append(f'<span><svg width="3.4mm" height="3.4mm" viewBox="-2.2 -2.2 4.4 4.4"><circle r="2" fill="{FOREST}"/></svg>Start</span>')
    items.append(f'<span><svg width="7mm" height="3mm" viewBox="0 0 7 3"><rect width="7" height="3" fill="{FOREST}" fill-opacity=".2" stroke="{FOREST}" stroke-width=".25"/></svg>Protected area</span>')
    for k, lab in maps.LEGEND:
        if k in used:
            items.append(f'<span><svg width="3.4mm" height="3.4mm" viewBox="-1.7 -1.7 3.4 3.4">{maps.SYM[k](0, 0)}</svg>{lab}</span>')
    return '<div class="legend">' + "".join(items) + "</div>"


def trail_map(t, w, h, *, px_per_mm=6, cid="tm", furniture=True, label_places=True):
    c = t["card"]
    view = View(c["bbox"], w, h, pad=0.12)
    b = view.bounds()
    parks = api("print_parks", x0=b[0], y0=b[1], x1=b[2], y1=b[3], tol=view.m_per_mm / 111000 * 0.4)
    near = "".join(route_layer(view, n.get("line") or [], width=.35, casing=0, color="#6E4B33", dash=".9 .6") for n in (t.get("nearby") or [])[:8] if n.get("line"))
    sym, used = symbols_layer(view, t.get("features"), t.get("places"), label_places)
    loop = (c.get("route_type") or "").lower().startswith(("loop", "circular"))
    layers = near + route_layer(view, t["geom"]) + sym + ends_layer(view, t["geom"], loop)
    return maps.map_svg(view, px_per_mm=px_per_mm, parks=parks, layers=layers, furniture=furniture, cid=cid), used


def overlay_svg(w, h, bbox, polys=None, routes=None, parks=None, dots=(), stroke=CREAM, cid="ov"):
    """White-hairline map drawn over a photo (the redwoods reference): outline, parks in forest, a few dots."""
    view = View(bbox, w, h, pad=0.03)
    outline = ""
    if polys:
        g = polys
        rings = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"] if g["type"] == "MultiPolygon" else []
        d = "".join(maps.path_d(view, ring) + "Z" for poly in rings for ring in poly[:1])
        outline = f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width=".45" stroke-linejoin="round"/>'
        clip = f'<clipPath id="{cid}"><path d="{d}"/></clipPath>'
    else:
        clip = ""
    pk = ""
    for p in parks or []:
        gg = p.get("geom") or {}
        pr = [gg.get("coordinates")] if gg.get("type") == "Polygon" else gg.get("coordinates") or []
        if gg.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        dd = "".join(maps.path_d(view, ring) + "Z" for poly in pr for ring in poly)
        pk += f'<path d="{dd}"/>'
    pk = (f'<g fill="#7E8C4A" fill-opacity=".95" stroke="{stroke}" stroke-width=".3" fill-rule="evenodd">{pk}</g>') if pk else ""
    rt = "".join(route_layer(view, r, width=.45, casing=0, color=stroke) for r in routes or [])
    dt = ""
    for lon, lat, label in dots:
        x, y = view.pt(lon, lat)
        dt += (f'<circle cx="{x:.2f}" cy="{y:.2f}" r="1.6" fill="{MUSTARD}" stroke="{stroke}" stroke-width=".35"/>'
               f'<text x="{x:.2f}" y="{y + .7:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="1.9" fill="{INK}">{esc(label)}</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}"><defs>{clip}</defs>'
            f'{pk}{outline}{rt}{dt}</svg>')


# ---------- documents ----------
def css():
    out = (open(os.path.join(HERE, "print.css")).read().replace("BRAND", BRAND).replace("APPDIR", HERE)
           .replace("PAPERURI", film.paper_uri(CACHE)))
    # display face for every title, number and stat: Anton (chosen from the font trials); DISPLAY_FONT overrides it for trials
    f = os.environ.get("DISPLAY_FONT", os.path.join(HERE, "fonts", "Anton.ttf"))
    out += f'@font-face{{font-family:Shrikhand;src:url(file://{BRAND}/shrikhand.woff2) format("woff2")}}'
    if f:
        w = os.environ.get("DISPLAY_WEIGHT", "400")
        sel = ("h1,h2,h3,.mast h1,.idxh,.back h2,.nright h2,h2 em,.sect,.bn b,.cvstats b,.sline b,.pstats b,.clines b,"
               ".fphoto .num,.stk b,.tip h5,.dbox b")
        out += (f'@font-face{{font-family:Disp;src:url(file://{f}) format("truetype");font-weight:100 900}}'
                f'{sel}{{font-family:Disp!important;font-variation-settings:"wght" {w}!important;font-weight:{w}!important;font-style:normal}}')
    return out


def page_doc(title, body, extra_css=""):
    return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{esc(title)}</title><style>{css()}{extra_css}</style></head><body>{body}</body></html>'


def to_pdf(html):
    return HTML(string=html, base_url=HERE).write_pdf(font_config=FontConfiguration())


def fill_pages(sections, extra_css, photos, cr, min_mm=50, max_mm=150):
    """Lay the short pages out once, measure what is left at the foot of each, and set an unused photo into it."""
    k = [i for i, h in enumerate(sections) if h and h.lstrip().startswith("<section") and "essay" not in h[:80]]
    if not k or not photos:
        return sections
    body = "".join(sections[i][:sections[i].rindex("</section>")] + f'<div id="end{i}" style="clear:both;height:0"></div></section>' for i in k)
    doc = HTML(string=page_doc("measure", body, extra_css), base_url=HERE).render(font_config=FontConfiguration())
    ends = {}
    for pg in doc.pages:
        for b in pg._page_box.descendants():
            i = b.element.get("id") if getattr(b, "element", None) is not None and hasattr(b.element, "get") else None
            if i and i.startswith("end"):
                ends[int(i[3:])] = b.position_y * 25.4 / 96
    out, photos = list(sections), list(photos)
    for i in sorted(ends, key=lambda i: ends[i]):  # emptiest page first
        free = 297 - ends[i] - 9
        if free < min_mm or not photos:
            continue
        h = min(free, max_mm); ph = photos.pop(0)
        u = photo_uri(ph["thumb"], 1900, vignette=.08)
        if not u:
            continue
        cr.add(ph, "Page photo")
        j = out[i].rindex("</section>")
        out[i] = (out[i][:j] + f'<img style="position:absolute;left:0;bottom:0;width:210mm;height:{h:.1f}mm;object-fit:cover" src="{u}">'
                  f'<p style="position:absolute;right:14mm;bottom:{h - 6:.1f}mm;margin:0;padding:.9mm 2mm;background:rgba(23,19,17,.62);color:#F4ECD8;font-size:5.8pt">{esc(ph.get("caption") or tidy_title(ph.get("title")))} · {credit_line(ph)}</p></section>')
    return out


def facts_html(t, compact=False):
    c = t["card"]; acc = t.get("access") or {}
    rows = []
    if c.get("park"): rows.append(("Protected area", c["park"]))
    if t.get("nearest_town"): rows.append(("Nearest town", f'{t["nearest_town"]}' + (f' · {t["nearest_town_km"]:g} km' if t.get("nearest_town_km") is not None else "")))
    if c.get("route_type"): rows.append(("Route", c["route_type"]))
    if t.get("surface") and "_" not in str(t["surface"]): rows.append(("Surface", str(t["surface"]).capitalize()))
    on = [f"{n} {w}{'s' if n > 1 else ''}" for n, w in ((t.get("water_count") or 0, "water point"), (t.get("camp_count") or 0, "camp"), (t.get("viewpoint_count") or 0, "viewpoint")) if n]
    if on: rows.append(("On the way", " · ".join(on)))
    if acc.get("mode") or t.get("permit_likely"):
        mode = acc.get("mode") or "Likely. Ask the park office first"
        rows.append(("Permit", mode.split(", or ")[0] if compact else mode))
    if compact:
        rows = rows[:6]
    return '<dl class="facts">' + "".join(f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>" for k, v in rows) + "</dl>"


def fold():
    return '<div class="fold-v"></div><div class="fold-h"></div>'


def relief_view(t, w, h, cid, scale=1.6):
    """For a trail with no reviewed photo: a dramatic relief view of its country, route in tomato."""
    c = t["card"]; bb = c["bbox"]
    cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
    asp = w / h
    span = max(bb[2] - bb[0], (bb[3] - bb[1]) * asp * 1.2, 0.05) * scale
    view = View([cx - span / 2, cy - span / asp / 2, cx + span / 2, cy + span / asp / 2], w, h, pad=0)
    lay = route_layer(view, t.get("geom") or {}, width=1.1, casing=2.2) + ends_layer(view, t.get("geom") or {})
    return maps.map_svg(view, px_per_mm=7 if w < 200 else 5, exag=3.2, contours=False, parks=[], layers=lay,
                        furniture=False, attribution=False, frame=False, cid=cid)


def cover_base(photo_uri_, dateline, title, tagline, credit):
    t = split_title(title.upper(), 14)
    size = title_size(t, 186, 150, float(os.environ.get("DISPLAY_PER_CHAR", "0.48")))
    bg = ('<div class="bg blank"></div>' if not photo_uri_ else f'<div class="bg relief">{photo_uri_}<div class="rshade"></div></div>'
          if photo_uri_.startswith("<svg") else f'<img class="bg" src="{photo_uri_}">')
    return (bg
            + star(120, ink=False, cls="bigstar")
            + f'<p class="dateline">{dateline}</p>'
            + f'<div class="mast"><h1 style="font-size:{size:.0f}pt;color:inherit;line-height:.86">{esc(t).replace(chr(10), "<br>")}</h1>'
            + f'<p class="tagline">{esc(tagline)}</p></div>'
            + (f'<p class="cvcredit">{credit}</p>' if credit else ""))


SAFETY = ('<div class="safety"><b>Before you go.</b> Routes come from open map data and can be out of date. Weather, landslides and closures '
          'change trails fast. Many forests and parks need a booking or a guide. Check permits and conditions locally, carry water, '
          'a map and a charged phone, tell someone your plan, and turn back if in doubt.</div>')
DATA_CREDITS = ('<h3>Data</h3><p>Routes and places © OpenStreetMap contributors (ODbL). Terrain: Mapzen terrain tiles on AWS Open Data '
                '(SRTM, GMTED, ETOPO1). Climate: NASA POWER 30-year normals. Protected areas: OpenStreetMap / WDPA. '
                'Titles set in Fraunces (SIL Open Font License). Made by Bro Knows A Trail.</p>')


# ----- trail guide (A4, 3 pages) -----
def trail_guide(tid):
    t = api("trail", tid=tid)
    if not t or not t.get("card") or not t["card"].get("named"):
        raise NotFound()
    c = t["card"]; cr = Credits()
    keep_reviewed(t)
    cover = best_photo(t.get("photos"))
    cover_uri = photo_uri(cover["thumb"], 2200, fade_top=.62, fade_bottom=.8) if cover else relief_view(t, 210, 297, "rc", scale=2.2)
    if cover_uri: cr.add(cover, "Cover")
    url = trail_url(tid, c["name"])
    region = c.get("region") if c.get("region") and c["region"] != "Trail lines" else None
    where = " · ".join(x for x in [c.get("collection"), c.get("country")] if x)
    desc = trim(t.get("description") or t.get("story") or t.get("terrain_note"), 700)

    ov = overlay_svg(70, 82, c["bbox"], routes=[t["geom"]], dots=[(c["start"][0], c["start"][1], "S")] if c.get("start") else [])
    cells = "".join(f'<div><b>{esc(v)}</b><span>{esc(k)}</span></div>' for v, k in [
        (fmt_km(c.get("km")), "distance"), (fmt_m(c.get("rise")) if c.get("rise") is not None else "–", "low to high"),
        (fmt_m(c.get("max_ele")), "high point"), (fmt_h(c.get("hours")), "walking"), ((c.get("difficulty") or "–").lower(), "grade")])
    p1 = (f'<section class="page cover">'
          + cover_base(cover_uri, f"Bro Knows A Trail · Trail guide · {esc(EDITION)}", c["name"], (region or where).lower(), credit_line(cover))
          + f'<div class="ovl">{ov}<p>the route, from the start</p></div>'
          + f'<div class="cvstats">{cells}</div>'
          + f'<div class="cvfoot"><span>{esc(where)}</span><span>{esc(url.replace("https://", ""))}</span>{barcode(str(tid))}</div>'
          + fold() + '</section>')

    m, used = trail_map(t, 182, 190, px_per_mm=7, cid="t1")
    p2 = (f'<section class="page paper inner">{runhead(c["name"], "the route")}'
          f'<div class="mapbox">{m}</div>{legend_html(used)}'
          f'<h3 class="sect">elevation profile</h3><div class="profile">{maps.profile_svg(t.get("profile"), 182, 38)}</div>'
          f'<p class="note">{esc(trim(t.get("terrain_note"), 400))}</p></section>')

    acc = t.get("access") or {}
    access = ""
    if acc.get("note") or acc.get("mode") or t.get("permit_likely"):
        access = (f'<h3 class="sect">access &amp; permits</h3><p><b>{esc(acc.get("mode") or "A permit is likely needed.")}</b> '
                  f'{esc(acc.get("note") or "This route runs through a protected area. Check entry rules with the local forest or park office before you go.")}</p>'
                  + (f'<p class="small">Book or check: {esc(acc.get("url_label") or "")} · {esc(acc["url"])}</p>' if acc.get("url") else ""))
    along = [p for p in (t.get("places") or []) if p.get("name") and (p.get("dist_km") or 0) < 3][:8]
    along_html = ("<h3 class='sect'>along the way</h3><ul class='along'>" + "".join(
        f'<li><b>{esc(poi_name(p["name"]))}</b> <span>{esc(p.get("kind"))}{" · " + format(int(p["ele"]), ",") + " m" if p.get("ele") else ""}</span></li>' for p in along) + "</ul>") if along else ""
    nearby = (t.get("nearby") or [])[:5]
    near_html = ("<h3 class='sect'>trails nearby</h3><ul class='along'>" + "".join(
        f'<li><b>{esc(n["name"])}</b> <span>{fmt_km(n.get("km"))}{" · " + n["difficulty"] if n.get("difficulty") else ""} · /trail/{n["id"]}</span></li>' for n in nearby) + "</ul>") if nearby else ""
    p3 = (f'<section class="page paper inner">{runhead(c["name"], "plan your trip")}'
          f'<p class="lede">{esc(desc)}</p>'
          f'<div class="cols"><div class="col">'
          f'<h3 class="sect">when to go</h3><div class="climate">{maps.climate_svg(t.get("climate_monthly"), t.get("best_months"), 86, 34)}</div>'
          f'<p class="small">Shaded months are the best season. Bars: daily high/low °C (red) and monthly rain (blue). {esc(t.get("best_time_note") or "")}</p>'
          f'{access}<h3 class="sect">the facts</h3>{facts_html(t)}</div>'
          f'<div class="col">{along_html}{near_html}'
          f'<div class="qrbox">{qr(url, 26)}<div><b>Live map, GPX and updates</b><p>Scan to open this trail on your phone, download the GPX and check the latest notes.</p><p class="url">{esc(url)}</p></div></div>'
          f'</div></div>{SAFETY}'
          f'<footer class="credits-block">{cr.html()}{DATA_CREDITS}</footer></section>')
    return to_pdf(page_doc(c["name"] + " · Trail guide", p1 + p2 + p3))


# ----- map poster (A3 / A2) -----
def poster(tid, size="a3"):
    t = api("trail", tid=tid)
    if not t or not t.get("card") or not t["card"].get("named"):
        raise NotFound()
    c = t["card"]
    W, H = (297, 420) if size == "a3" else (420, 594)
    k = W / 297
    mw, mh = W - 2 * 16 * k, H - (16 + 122) * k
    view = View(c["bbox"], mw, mh, pad=0.14)
    b = view.bounds()
    parks = api("print_parks", x0=b[0], y0=b[1], x1=b[2], y1=b[3], tol=view.m_per_mm / 111000 * 0.3)
    sym, used = symbols_layer(view, t.get("features"), t.get("places"))
    loop = (c.get("route_type") or "").lower().startswith(("loop", "circular"))
    layers = route_layer(view, t["geom"], width=1.0, casing=2.3) + sym + ends_layer(view, t["geom"], loop)
    m = maps.map_svg(view, px_per_mm=9 if size == "a3" else 7, parks=parks, layers=layers, contour_target=30, cid="pm")
    url = trail_url(tid, c["name"])
    where = " · ".join(x for x in [c.get("region") if c.get("region") != "Trail lines" else None, c.get("collection"), c.get("country")] if x)
    cells = [(fmt_km(c.get("km")), "distance"), (fmt_m(c.get("rise")) if c.get("rise") else "–", "low to high"),
             (fmt_m(c.get("max_ele")), "high point"), (fmt_h(c.get("hours")), "walking"), ((c.get("difficulty") or "–").lower(), "grade"),
             (fmt_months(c.get("best_months")), "best")]
    st = "".join(f'<div><b>{esc(v)}</b><span>{esc(kk)}</span></div>' for v, kk in cells)
    name = c["name"].lower()
    tsize = title_size(name, mw * 0.95, 96 * k, 0.5)
    body = (f'<section class="poster paper" style="width:{W}mm;height:{H}mm;font-size:{k * 10:.2f}pt">'
            f'<div class="pmap" style="left:{16 * k}mm;top:{16 * k}mm">{m}</div>'
            f'<div class="ptitle" style="left:{16 * k}mm;top:{16 * k + mh + 7 * k}mm;width:{mw}mm">'
            f'<p class="kicker">{esc(where)}</p><h1 style="font-size:{tsize:.0f}pt">{esc(name)}</h1>'
            f'<div class="pstats">{st}</div>'
            f'<div class="pprof">{maps.profile_svg(t.get("profile"), mw, 24 * k)}</div></div>'
            f'<div class="pfoot" style="left:{16 * k}mm;right:{16 * k}mm;bottom:{8 * k}mm">{star(6 * k)}<span class="wm">Bro Knows A Trail</span>'
            f'<span class="pcred">Route © OpenStreetMap contributors · Terrain: Mapzen/AWS terrain tiles · {esc(url.replace("https://", ""))}</span>{qr(url, 13 * k)}</div></section>')
    return to_pdf(page_doc(c["name"] + " · Poster", body, f"@page{{size:{W}mm {H}mm;margin:0}}"))


# ----- state guide (A4) -----
FEATURED = 12
MIN_STATE_TRAILS = 3
try:  # issue numbers are fixed once given out, like a magazine's; new states are numbered after the list
    EDITIONS = json.load(open(os.path.join(HERE, "data", "editions.json")))
except (OSError, ValueError):
    EDITIONS = {}


try:  # series books (cities, high altitude, Nepal, regional): frozen trail lists, numbered after the state issues
    SERIES = {b["slug"]: b for b in json.load(open(os.path.join(HERE, "data", "series.json")))["books"]}
except (OSError, ValueError, KeyError):
    SERIES = {}


try:
    COVER_SKIP = json.load(open(os.path.join(HERE, "data", "cover_skip.json")))
except (OSError, ValueError):
    COVER_SKIP = {}


try:
    PAGE_PHOTOS = json.load(open(os.path.join(HERE, "data", "page_photos.json"), encoding="utf-8"))
except (OSError, ValueError):
    PAGE_PHOTOS = {}


NOW = {}  # the issue being rendered


def edition_of(slug):
    lst = EDITIONS.get("India") or []
    if slug in lst:
        return lst.index(slug) + 1
    books = list(SERIES)
    if slug in books:
        return len(lst) + books.index(slug) + 1
    extra = [x["slug"] for x in (api("print_states", cn="India") or []) if x["slug"] not in lst]
    return len(lst) + len(books) + (extra.index(slug) + 1 if slug in extra else 0)


CODE_PREFIX = re.compile(r"^(EST|ET|MT|TR)\s?\d+[a-z]?\s*[:\-–]\s*", re.I)


# trekking companies' names are not part of a trail's name, and we don't print them
OPERATORS = re.compile(r"\b(indiahikes|trek the himalayas|bikat adventures|thrillophilia|trekmunk|bmc trek|tth)\b\s*", re.I)
SMALL = {"to", "of", "and", "the", "via", "from", "in", "on", "at", "ka", "ki", "ke", "se", "da", "la", "ri", "tso", "or", "a", "de", "des", "du", "del", "di", "et", "les"}
# names that are not walks someone would choose: bits of town, farm and station, and placeholders
NAME_BAD = re.compile(r"\b(basti|colony|campus|platform|walkaway|rice mill|cattle|foot?h?path|sarani|exclusively|private|college|school|"
                      r"hospital|apartment|layout|society|sector|phase|block|plot|gate no|ward|restricted|closed|nonaktif|descent|marshrut|hiking route$|"
                      r"main bund|mawatha|office|gaunpalika|municipality|^view (north|south|east|west)|unverified|unnamed|unknown|untitled|no name)\b|\d+\s?km\b|^(trek|trail|hike|walk|loop|ghat|bandha|"
                      r"trek route|trail route|hiking route|route|summit trail|nature trail)$|\w\(", re.I)


def clean_name(n):
    n = CODE_PREFIX.sub("", (n or "").strip())
    n = OPERATORS.sub("", n).strip(" -–:")
    n = re.sub(r"\s*[-–(]?\s*(trail )?hidden gem\)?\s*\d*$", "", n, flags=re.I)
    n = re.sub(r"\s*@\w+$|\s*\((approximate[^)]*|no trail markers)\)|^\[[^\]]+\]\s*", "", n, flags=re.I)  # mappers' notes
    n = re.sub(r"(?<=\w{4}) scenic (spot|area)$", "", n, flags=re.I)
    n = re.sub(r"^jalan (?=gunung|puncak|jalur)", "", n, flags=re.I)
    n = re.sub(r"^jalur (pendakian )?", "", n, flags=re.I)  # Indonesian "climbing route": keep the mountain's name
    n = re.sub(r"(?<!course)(?<!trail)(?<!route)(?<!stage)(?<!part)(?<!day)(?<!section)(?<!phase)(?<!point) 2 (?=[A-Za-z]{3})", " to ", n, flags=re.I)  # "Taluka 2 Hanuman Chatti"
    n = re.sub(r"\s*,\s*", ", ", re.sub(r"\s+", " ", n)).replace("{", "(").replace("}", ")")
    if n.isupper() and len(n) > 4:  # "PANCHI KA PURA, KHANDER"
        n = n.lower()
    words = n.split(" ")
    n = " ".join(w if (w[:1].isupper() or w[:1].isdigit() or (i and w in SMALL)) else w[:1].upper() + w[1:] for i, w in enumerate(words))
    return n


def poi_name(n):
    """OSM names like 'Unnamed peak 2610 m': the height is printed beside the label anyway."""
    n = re.sub(r"\s*\([^)]*above sea level[^)]*\)", "", n or "", flags=re.I)
    n = re.sub(r"\s*\(?\d{3,4}\s?m\.?\)?$", "", n).strip()
    return re.sub(r"^unnamed\s+", "", n, flags=re.I).capitalize() if re.match(r"unnamed\b", n, re.I) else n


NEAR_PHOTOS = _load("near_photos.json")  # {trail id: photo} for trails without a photo of their own
SEASONS = _load("seasons.json")  # {book: [[from this high point in m, months], ...]}, highest first


def season(book, x):
    """The map data calls the driest months the best ones, which puts winter on the high passes of colder countries."""
    return next((m for ele, m in SEASONS.get(book) or [] if (x.get("max_ele") or 0) >= ele), None)


WINTER_TREKS = re.compile(r"kedarkantha|brahmatal|dayara", re.I)  # walked on snow in winter, with a guide


def snow_safe(x):
    """Himalayan months with the snowed-in ones taken out. The map data had Zoji La and Pensi La open in January."""
    best, hi, at = x.get("best_months"), x.get("max_ele") or 0, x.get("start") or []
    if len(at) < 2 or not (68 < at[0] < 98 and 26 < at[1] < 38) or hi < 3400 or WINTER_TREKS.search(x.get("name") or ""):
        return best
    lon, lat = at[:2]
    if lat > 32.5: shut, dflt = {10, 11, 0, 1, 2, 3}, "Jun-Sep"
    elif lon < 81: shut, dflt = ({10, 11, 0, 1, 2, 3} if hi >= 4200 else {11, 0, 1, 2}), "May-Jun, Sep-Oct"
    else: shut, dflt = ({11, 0, 1} if hi < 5000 else {11, 0, 1, 2}) if hi >= 4000 else set(), "Apr-May, Oct-Nov"
    ms = maps.best_set(best)
    if not ms & shut: return best
    ok = [m for m in range(12) if m in ms - shut]
    if not ok: return dflt
    runs = []
    for m in ok:
        if runs and runs[-1][1] == m - 1: runs[-1][1] = m
        else: runs.append([m, m])
    return ", ".join(MON_ABBR[p] if p == q else f"{MON_ABBR[p]}-{MON_ABBR[q]}" for p, q in runs)


COVER_PHOTO = _load("cover_photos.json")  # {book: cover photo chosen by eye}
WRONG_COUNTRY = _load("wrong_country.json")  # {book: [trail ids that start in another country]}
LOW = _load("low_points.json")  # lowest point of each named trail: the list calls leave it out


def true_profile(prof, km):
    """A route mapped in pieces has one profile that jumps the gaps between them, so it runs longer than the route
    (Thousand Year Old Tree Trail: 33 km on the ground, 68 km on the chart). Keep the longest piece without a jump."""
    pts = [p for p in prof or [] if p and p[1] is not None]
    if len(pts) < 3 or not km or pts[-1][0] <= km * 1.08: return pts, False
    steps = sorted(b[0] - a[0] for a, b in zip(pts, pts[1:])); cut = max(steps[len(steps) // 2] * 4, .12)
    runs = [[pts[0]]]
    for a, b in zip(pts, pts[1:]):
        if b[0] - a[0] > cut: runs.append([])
        runs[-1].append(b)
    r = max(runs, key=lambda r: r[-1][0] - r[0][0])
    if len(r) < 10 or r[-1][0] - r[0][0] < .8 or r[-1][0] - r[0][0] > km: return [], False
    return [[p[0] - r[0][0], *p[1:]] for p in r], True


def drop_noisy(x, t=None):
    """The summed climbs in the map data are far too high (Ben Nevis reads 4,151 m; the hill is 1,345 m), and the walking hours and the grade
    were worked out from them. Use the height between the lowest and highest point instead."""
    if "rise" not in x:
        lo, hi, km, g = x.get("min_ele", LOW.get(str(x.get("id")))), x.get("max_ele"), x.get("km") or 0, x.get("gain") or 0
        x["rise"] = rise = hi - lo if lo is not None and hi is not None and hi >= lo else None
        if rise is None: x["hours"] = None
        elif km:
            x["hours"] = km / 4 + rise / 600
            if g > rise * 1.5 + 100:
                score = km + rise / 100
                x["difficulty"] = "Easy" if score < 5 else "Moderate" if score < 13 else "Hard" if score < 40 else "Very hard"
        x["gain"] = x["descent"] = None
    if t is not None:
        t["descent_m"] = None
        if "profile_part" not in t: t["profile"], t["profile_part"] = true_profile(t.get("profile"), x.get("km"))
        for k in ("description", "terrain_note"):
            for d in (t, t.get("card") or {}):
                if re.search(r"\b(climb|ascen[dt]|gain)\w*\b[^.]*\d|\d[^.]*\b(climb|ascent|gain)\b", d.get(k) or "", re.I): d[k] = ""


def clean_list(lst):
    """The trails a book may use: tidy names, no junk, no summit expeditions (a trail guide stops at 6,500 m).
    plan_series.py uses this too, so the planner and the books agree on what is featured."""
    out = []
    for x in lst:
        x["name"] = clean_name(x.get("name"))
        if x.get("region"):
            x["region"] = re.sub(r"\s+,", ",", x["region"])
        if name_ok(x["name"]) and (x.get("max_ele") or 0) <= 6500:
            drop_noisy(x)
            out.append(x)
    return out


def name_ok(n):
    # the print fonts are Latin only: a name in Telugu, Devanagari, Chinese… would print blank
    return bool(n) and bool(re.search(r"[A-Za-z]{2}", n)) and not NAME_BAD.search(n) and not JUNK.search(n)


def safety_kind(slug):
    b = SERIES.get(slug)
    if not b:
        return None
    if b["country"] == "Nepal":
        return "Nepal"
    if b["series"] in ("High Altitude", "Himalayan Valleys") or b["slug"] in ("bhutan", "kyrgyzstan", "china-west", "china-east-tibet", "tajikistan-fann", "tajikistan-pamir", "kazakhstan-almaty", "tian-shan-west"):
        return "High Altitude"
    if any(k in slug for k in ("mumbai", "pune", "kerala", "malnad", "coorg", "deccan")):
        return "monsoon"
    return None


def series_label(slug):
    b = SERIES.get(slug)
    if not b:
        return "India"
    return b["series"] if b["country"] == "India" else b["country"]


def relief_hero(t, i):
    return relief_view(t, 182, 108, f"rh{i}")
MON = "JFMAMJJASOND"


def season_counts(lst):
    n = [0] * 12
    for x in lst:
        for m in maps.best_set(x.get("best_months")):
            n[m] += 1
    return n


def filmstrip(uris):
    frames = "".join(f'<div class="frame"><img src="{u}"></div>' for u in uris)
    holes = '<div class="holes">' + "<i></i>" * 26 + "</div>"
    return f'<div class="filmstrip">{holes}<div class="frames">{frames}</div>{holes}</div>'


def numbers_page(r, lst, name, photo_uri2, photo2, feats_n, strip=""):
    n = len(lst)
    if feats_n == 0:
        intro = f"This issue covers {n} named trail{'s' if n != 1 else ''} so far. More get added as people map them."
    elif feats_n == n:
        intro = f"This issue covers {n} named trail{'s' if n != 1 else ''}, and each one gets a page with a map, an elevation profile and the facts you need."
    else:
        intro = (f"This issue covers {n:,} named trails. The {feats_n} we like best get a page each, with a map, "
                 f"an elevation profile and the facts you need. The rest are listed at the back.")
    diff = {"Easy": 0, "Moderate": 0, "Hard": 0}
    for x in lst:
        k = (x.get("difficulty") or "").replace("Very hard", "Hard")
        if k in diff: diff[k] += 1
    tot = max(sum(diff.values()), 1)
    bar = "".join(f'<div style="width:{100 * v / tot:.1f}%;background:{col}"><span>{v}</span></div>'
                  for (k, v), col in zip(diff.items(), (FOREST, MUSTARD, TOMATO)) if v)
    leg = "".join(f'<span><i style="background:{col}"></i>{k.lower()}</span>' for k, col in zip(diff, (FOREST, MUSTARD, TOMATO)))
    sc = season_counts(lst); mx = max(max(sc), 1)
    dots = "".join(f'<div class="mo"><div class="dcol">' + "".join(
        f'<i class="{"on" if j < round(6 * v / mx) else ""}"></i>' for j in range(6)) + f'</div><span>{MON[i]}</span></div>' for i, v in enumerate(sc))
    high = max((x.get("max_ele") or 0 for x in lst), default=0)
    longest = max((x.get("km") or 0 for x in lst), default=0)
    big = [(f'{len(lst):,}', "named treks &amp; hikes"), (f'{round(sum(x.get("km") or 0 for x in lst)):,}', "km of mapped trail"),
           (f'{high:,}', "m, the highest trail point"), (f'{r.get("parks") or 0:,}', "protected areas")]
    if not r.get("parks"): big.pop()
    nums = "".join(f'<div class="bn"><b>{v}</b><span>{k}</span></div>' for v, k in big)
    framed = (f'<div class="framed"><img src="{photo_uri2}"></div><p class="fcredit">{credit_line(photo2)}</p>') if photo_uri2 else ""
    if not framed:  # no second photo: the highest trail on its own map
        import magpages
        top = max((x for x in lst if x.get("line")), key=lambda x: x.get("max_ele") or 0, default=None)
        mm = magpages.mini_map(sys.modules[__name__], top, 83, 146, "nmap", width=1.1) if top else ""
        if mm: framed = f'<div class="nmap">{mm}</div><p class="fcredit">{esc(top["name"])}, up to {fmt_m(top.get("max_ele"))}</p>'
    return (f'<section class="page paper numbers">{runhead(name, "in numbers")}'
            f'<div class="ngrid"><div class="nleft">{framed}</div>'
            f'<div class="nright"><h2 style="font-size:{min(34, max(19, 34 * 13 / max(len(name), 13))):.0f}pt">{esc(name)},<br><em>in numbers.</em></h2>{nums}'
            f'<h4>how hard</h4><div class="dbar">{bar}</div><div class="dleg">{leg}</div>'
            f'<h4>best months to walk</h4><div class="dots">{dots}</div>'
            f'<p class="small">Each column counts the trails that are at their best that month.</p></div></div>'
            f'{strip or did_you_know(lst)}<p class="intro">{intro}</p></section>')


JUNK = re.compile(r"^(campsite|[a-z] ward|ward no|short ?cut|overpass|underpass|pedestrian path|walking path|walkway|footpath|foot path|path|steps|stairs|trail|track|bridge|road|"
                  r"kacha rasta|kachcha rasta|dirt track|dirt path|walking park|jogging track|way to|ct|pt)\b|\b(path|walkway|overpass|walking park|footpath|jogging track)$|^.{0,3}$", re.I)

# still listed at the back, but no page of their own while better-named trails are left
WEAK_NAME = re.compile(r"^(ladder$|diversion|patrol|first view|approximate|coomon|special eco|shenzhen special|path ?\d|area rumah|setapak|river trekking|.*police way|gh?oreto|pass [a-z0-9]{1,5}$|persimpangan|old runway|south korea foot|village$|pathway$|goreto$|jalan (?!gunung|puncak|jalur|lembah))", re.I)


def _km(a, b):
    if not a or not b or None in a or None in b:
        return 1e9
    return math.hypot((a[0] - b[0]) * 111 * math.cos(math.radians(a[1])), (a[1] - b[1]) * 111)


def same_route(a, b):
    """Two listings of one climb: the same start, or the same summit reached from nearby."""
    d = _km(a.get("start"), b.get("start"))
    ea, eb = a.get("max_ele") or 0, b.get("max_ele") or 0
    return d < 2.5 or (d < 15 and ea > 400 and abs(ea - eb) < 60)


def route_shape_ok(x):
    """A featured trail has to look like a walk, not a street grid or plantation tracks merged into one 'route'."""
    lines = [l for l in (x.get("line") or []) if l and len(l) > 1]
    km = x.get("km") or 0
    if not lines:
        return True
    pts = [p for l in lines for p in l]
    lon0, lat0 = min(p[0] for p in pts), min(p[1] for p in pts)
    lon1, lat1 = max(p[0] for p in pts), max(p[1] for p in pts)
    diag = math.hypot((lon1 - lon0) * 111 * math.cos(math.radians((lat0 + lat1) / 2)), (lat1 - lat0) * 111)
    # lots of track packed into a small area: a street grid, plantation roads or a maze, not a walk.
    # (Real treks are often stored as many short pieces, so the piece count alone says nothing.)
    if km > 3 and diag > 0 and km / diag > 4.5:
        return False
    if len(lines) > 40 and diag > 0 and km / diag > 3.2:
        return False
    return True


def pick_featured(lst, n):
    out = []
    weak = lambda x: bool(WEAK_NAME.search(x.get("name") or ""))
    for want in (lambda x: x.get("photo") and not weak(x), lambda x: str(x.get("id")) in NEAR_PHOTOS and not weak(x),  # own photo, then a chosen photo nearby
                 lambda x: not weak(x), lambda x: True):  # then map only
        for x in lst:
            if len(out) >= n:
                return out
            if x in out or not want(x) or JUNK.search(x.get("name") or ""):
                continue
            if any(same_route(x, y) or x["name"].lower() == y["name"].lower() for y in out) or not route_shape_ok(x):
                continue
            out.append(x)
    return out


def state_guide(s, trials=False):
    SKIP_NOW[:] = COVER_SKIP.get(s, [])
    CLAIMED.clear(); CLAIMED.update(re.sub(r"[-_\s]", "", fn) for fn, o in OWNERS.items() if o != s)
    book = SERIES.get(s)
    if book:
        import storycover
        r = api("print_pool", ids="{" + ",".join(map(str, book["ids"])) + "}", title=book["title"])
        storycover.EDITORS.setdefault(book["title"], tuple(book["headline"]))
        url = SITE
    else:
        r = api("print_region", s=s)
        if not r or r.get("country") != "India":
            raise NotFound()
        url = f"{SITE}/region/{s}"
    name = r["collection"]; cr = Credits()
    out = set(WRONG_COUNTRY.get(s, []))  # map tags put these in this book, but they start across a border
    lst = clean_list([x for x in r.get("list") or [] if x["id"] not in out])
    # every count in the book comes from the cleaned list, so the cover, numbers page and text agree
    r["list"] = lst; r["named"] = len(lst); r["km"] = round(sum(x.get("km") or 0 for x in lst))
    if len(lst) < MIN_STATE_TRAILS:  # a guide with one or two real trails is padding; wait until more are mapped
        raise NotFound()
    feats = pick_featured(lst, FEATURED)
    NOW["slug"] = s
    hand = PAGE_PHOTOS.get(s) or {}  # trails and photos chosen by eye for this book (data/page_photos.json)
    if hand.get("feats"):
        by = {x["id"]: x for x in lst}
        feats = [by[i] for i in hand["feats"] if i in by][:FEATURED]
    for x in lst:  # map-tag names ("Bogd - Khongoryn sand") get a readable one, and a real description
        x["name"] = (hand.get("names") or {}).get(str(x["id"]), x["name"])
        x["best_months"] = (hand.get("months") or {}).get(str(x["id"])) or (hand.get("months") or {}).get("all") or season(s, x) or snow_safe(x)
        x["hand_text"] = (hand.get("texts") or {}).get(str(x["id"]))
    feats.sort(key=lambda x: lst.index(x))
    trails = {x["id"]: api("trail", tid=x["id"]) for x in feats}
    for tid_, t_ in trails.items():
        if t_ and t_.get("card"):
            t_["card"]["name"] = clean_name(t_["card"].get("name"))
            if not re.search(r"[A-Za-z]{2}", t_["card"]["name"] or ""):  # same name as the list, in letters the fonts have
                t_["card"]["name"] = next(x["name"] for x in feats if x["id"] == tid_)
            drop_noisy(t_["card"], t_)
            if t_["card"].get("region"):
                t_["card"]["region"] = re.sub(r"\s+,", ",", t_["card"]["region"])
    keep_reviewed(*trails.values())
    for tid_, ps in (hand.get("photos") or {}).items():
        t_ = trails.get(int(tid_))
        if t_:
            t_["photos"] = [{**p, "reviewed": True, "hand": True} for p in ps] + [p for p in t_.get("photos") or [] if p.get("page") not in {q["page"] for q in ps}]

    picks = [p for p in (COVERS.get("states", {}).get(s) or []) if not BAD_PHOTO.search((p.get("title") or "") + p["thumb"]) and not claimed(p)]
    if not picks:
        # series books: the best-scored landscape among all the featured trails' photos, not just the first trail's
        seen = set(); pool = []
        for x in feats:
            for p in ((trails.get(x["id"]) or {}).get("photos") or [])[:4]:
                if p and p["thumb"] not in seen and not BAD_PHOTO.search((p.get("title") or "") + " " + p["thumb"]):
                    seen.add(p["thumb"]); pool.append(p)
        land = re.compile(r"peak|mount|himal|lake|valley|pass\b|\bla\b|glacier|view|panorama|ridge|range|summit|falls|meadow|forest|river|sunrise|sunset|from ", re.I)
        picks = sorted(pool, key=lambda p: (-SCORES.get(p["thumb"], 0), -bool(land.search(p.get("title") or ""))))
    # a cover photo has to be a place: no gates, banners or statues, and not a near-empty frame (night sky, haze)
    def cover_ok(p):
        if re.search(r"\b(banner|entrance|gate|statue|sculpture|idol|signage|board)\b", (p.get("title") or ""), re.I):
            return False
        im = photo_img(p["thumb"], 300)
        if im is None:
            return False
        g = np.asarray(im.convert("L"), np.float32) / 255
        return float(np.abs(np.diff(g, axis=1)).mean()) > 0.012
    skip = COVER_SKIP.get(s, [])
    picks = [p for p in picks if not any(k.lower() in (p.get("title") or "").lower() for k in skip)]
    good = [p for p in picks if cover_ok(p)]
    if good:
        picks = good + [p for p in picks if p not in good]
    cover = picks[0] if picks else None
    leads = {ps[0]["thumb"] for ps in (hand.get("photos") or {}).values() if ps}  # kept for their own trail pages
    photo2 = next((p for p in picks[1:] if p["thumb"] not in leads), None)
    if hand:
        cover = next((p for p in picks if p["thumb"] not in leads and p is not photo2), None)
    cover = COVER_PHOTO.get(s) or cover  # chosen by eye, of the place the cover names
    cover_uri = photo_uri(cover["thumb"], 2200, fade_top=.62, fade_bottom=.8) if cover else None
    if cover_uri: cr.add(cover, "Cover")
    p2_uri = photo_uri(photo2["thumb"], 1400, vignette=0.08) if photo2 else None
    if p2_uri: cr.add(photo2, "In numbers")

    # cover: CLIP-picked photo, lowercase masthead, white hairline outline with parks in forest, cover lines
    outline = OUTLINES.get(name)
    ob = r["bbox"]
    if outline:
        xs = [p[0] for poly in (outline["coordinates"] if outline["type"] == "MultiPolygon" else [outline["coordinates"]]) for p in poly[0]]
        ys = [p[1] for poly in (outline["coordinates"] if outline["type"] == "MultiPolygon" else [outline["coordinates"]]) for p in poly[0]]
        ob = [min(xs), min(ys), max(xs), max(ys)]
    parks = api("print_parks", x0=ob[0], y0=ob[1], x1=ob[2], y1=ob[3], tol=0.01)
    lines3 = feats[:3]
    parks = [p for p in parks if p.get("collection") == name]
    ov = overlay_svg(86, 104, ob, polys=outline, parks=parks if outline else [], routes=None if outline else [x.get("line") for x in lst],
                     dots=[(x["start"][0], x["start"][1], str(i)) for i, x in enumerate(lines3, 1) if x.get("start") and None not in x["start"]])
    cover_lines = "".join(f'<li><i>{i}</i><b>{esc(x["name"])}</b><span>{fmt_km(x.get("km"))}{" · up to " + fmt_m(x.get("max_ele")) if x.get("max_ele") else ""} · p. {3 + i}</span></li>'
                          for i, x in enumerate(lines3, 1))
    edition_no = edition_of(s)
    p1 = (f'<section class="page cover">'
          + cover_base(cover_uri, f"Bro Knows A Trail · Trail guide · {series_label(s)} · No. {edition_no:02d}", name,
                       f"{r['named']:,} treks and hikes", credit_line(cover))
          + f'<div class="ovl state">{ov}</div><ol class="clines">{cover_lines}</ol>'
          + f'<div class="cvfoot"><span>{esc(EDITION)} · free edition</span><span>{esc(url.replace("https://", ""))}</span>{barcode(s)}</div>'
          + fold() + '</section>')

    # cover: one of the four chosen styles, rotated through the series (covers.PICK); all of them with trials=True
    import covers
    phs = [u for u in (photo_uri(p["thumb"], 1800, vignette=0.1) for p in picks[:5]) if u]
    if cover_uri:
        phs[0:1] = [cover_uri]
    ctx = dict(series=series_label(s), name=name, s=s, r=r, feats=feats, outline=outline, ob=ob, parks=parks, edition_no=edition_no, url=url,
               photos=phs, credit=credit_line(cover), poster=p1, cover_img=photo_img(cover["thumb"], 900) if (cover and cover_uri) else None, cover_thumb=cover["thumb"] if (cover and cover_uri) else None,
               bbox_txt=f"{ob[1]:.1f}°N {ob[0]:.1f}°E — {ob[3]:.1f}°N {ob[2]:.1f}°E")
    if trials:
        ctx["dark"] = photo_uri(cover["thumb"], 2200, vignette=0.3, fade_top=.8, fade_bottom=.9) if cover else None
        ctx["thumbs"] = [u for u in (photo_uri(p["thumb"], 500, vignette=0) for t in trails.values() for p in (t.get("photos") or [])[:1]) if u]
    R = sys.modules[__name__]
    import storycover
    if not trials:
        p1 = storycover.story_cover(R, ctx)
        import onecover
        if onecover.has(s) and onecover.PHOTOS.get(s):  # a one-off cover with a photo chosen by eye
            oph = onecover.PHOTOS[s]
            cr.items[:] = [it for it in cr.items if not str(it[0]).startswith("Cover")]  # the one-off cover replaces the picked one
            cr.add(oph, "Cover"); cr.items.insert(0, cr.items.pop())
            p1 = onecover.cover(R, s, dict(thumb=oph["thumb"], credit=credit_line(oph), url=url, foot="Free edition", count=r["named"],
                                           strap=f"{series_label(s)} · No. {edition_no:02d}", region=name,
                                           lines=[(re.sub(r"[\s_]+", " ", x["name"]).strip(), f'{fmt_km(x.get("km"))} · p. {3 + i}') for i, x in enumerate(lines3, 1)]))
    else:
        first = covers.all_covers(R, ctx)
        more = covers.more_covers(R, ctx, only={"Torn layers", "Vertical +"})
        keep = [first[0], first[6]] + [m for m in more if m[0] in ("Torn layers", "Vertical +")]  # the four picks
        import storycover
        body = storycover.story_cover(R, ctx)
        return to_pdf(page_doc(f"{name} · cover", body, covers.CSS + covers.CSS2 + covers.CSS4 + storycover.CSS))

    used_thumbs = {p["thumb"] for p in (cover, photo2) if p}
    used_pages = {p.get("page") for p in (cover, photo2) if p and p.get("page")}
    strip_ph = []
    # filmstrip: the lead photo of the next-best routes (not featured), so feature pages keep theirs
    more = [api("trail", tid=x["id"]) for x in [y for y in lst if y not in feats and y.get("photo")][:10]]
    for t_ in more:
        if t_ and t_.get("card"):
            t_["card"]["name"] = clean_name(t_["card"].get("name"))
    keep_reviewed(*more)
    for t2 in more:
        if not t2 or not t2.get("photos"):
            continue
        x, ph = t2["card"], best_photo(t2["photos"][:1])
        if ph and ph["thumb"] not in used_thumbs:
            used_thumbs.add(ph["thumb"]); strip_ph.append((x, ph))
        if len(strip_ph) == 4:
            break
    strip_uris = []
    for x, ph in strip_ph:
        u = photo_uri(ph["thumb"], 700, vignette=0.12)
        if u:
            strip_uris.append(u); cr.add(ph, "Filmstrip · " + x["name"])
    p2 = numbers_page(r, lst, name, p2_uri, photo2, len(feats), filmstrip(strip_uris) if len(strip_uris) >= 3 else "")

    # overview map: every named route, featured ones numbered
    view = View(r["bbox"], 182, 214, pad=0.05)
    b = view.bounds()
    oparks = api("print_parks", x0=b[0], y0=b[1], x1=b[2], y1=b[3], tol=view.m_per_mm / 111000 * 0.6)
    lines = "".join(route_layer(view, x.get("line") or [], width=.8, casing=1.6) for x in lst)
    marks = []
    for i, x in enumerate(feats, 1):
        if not x.get("start") or None in x["start"]:
            continue
        px, py = view.pt(*x["start"])
        marks.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="2.7" fill="{TOMATO}" stroke="{CREAM}" stroke-width=".6"/>'
                     f'<text x="{px:.2f}" y="{py + .9:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="2.5" fill="{CREAM}">{i}</text>')
    mask = ""
    if outline:
        polys = outline["coordinates"] if outline["type"] == "MultiPolygon" else [outline["coordinates"]]
        ring = lambda rg: "M" + "L".join(f"{a:.2f},{b:.2f}" for a, b in (view.pt(*p) for p in rg)) + "Z"
        inside = "".join(ring(poly[0]) for poly in polys)
        mask = (f'<path d="M-50,-50H{view.w + 50}V{view.h + 50}H-50Z{inside}" fill="{PAPER}" fill-opacity=".62" fill-rule="evenodd"/>'
                f'<path d="{inside}" fill="none" stroke="{CREAM}" stroke-width="1.6" stroke-linejoin="round"/>'
                f'<path d="{inside}" fill="none" stroke="{INK}" stroke-width=".45" stroke-dasharray="2.2 .9" stroke-linejoin="round"/>')
    om = maps.map_svg(view, px_per_mm=6, parks=oparks, layers=mask + lines + "".join(marks), contour_target=10, park_labels=True, cid="om")
    flist = "".join(f'<li><b>{i}</b>{esc(x["name"])}<span>p. {5 + i}</span></li>' for i, x in enumerate(feats, 1))
    p3 = (f'<section class="page paper inner">{runhead(name, "the lay of the land")}'
          f'<div class="mapbox">{om}</div>{legend_html(set(), route_label="Named trail")}<ol class="flist">{flist}</ol></section>')

    pages = []; thumbs = []; own = []
    import magpages, storycover
    magpages.FONT["now"] = storycover.story(name, lst, max((x.get("max_ele") or 0 for x in lst), default=0), r.get("km") or 0)["font"]
    photo_layouts = magpages.LAYOUT_ORDERS[edition_no % len(magpages.LAYOUT_ORDERS)]
    for i, x in enumerate(feats, 1):
        t = trails.get(x["id"])
        if not t or not t.get("card"):
            continue
        c = t["card"]
        free = [p for p in (t.get("photos") or []) if p["thumb"] not in used_thumbs and p.get("page") not in used_pages]  # one photo can be stored at two sizes
        ph = next((p for p in free if p.get("hand")), None) or best_photo(free)
        caption = (ph or {}).get("caption")
        if x.get("hand_text"): c["name"] = x["name"]
        if hand.get("months") or s in SEASONS or x["best_months"] != c.get("best_months"): c["best_months"] = t["best_months"] = x["best_months"]
        if not ph and str(c["id"]) in NEAR_PHOTOS and NEAR_PHOTOS[str(c["id"])]["thumb"] not in used_thumbs:
            ph = NEAR_PHOTOS[str(c["id"])]; caption = ph["caption"]  # chosen by eye, captioned with what it shows
        if not ph and c.get("start"):
            # no photo of the trail itself: a reviewed photo of a place on or near it, with its own credit
            for q in api("print_near_photos", lon=c["start"][0], lat=c["start"][1], km=8, n=6) or []:
                if q["thumb"] not in used_thumbs and not claimed(q) and not BAD_PHOTO.search((q.get("title") or "") + q["thumb"]) and (q.get("reviewed") or unscored_ok(q)):
                    ph, caption = q, f"Near the trail: {poi_name(q['name'])}"
                    break
        if ph:
            used_thumbs.add(ph["thumb"]); used_pages.add(ph.get("page"))
        layout = photo_layouts[(i - 1) % len(photo_layouts)] if ph else "maphero"
        uri = photo_uri(ph["thumb"], 1900 if layout in ("bleed", "column") else 1700, vignette=0.1,
                        fade_bottom=.7 if layout == "bleed" else 0) if ph else None
        if uri: cr.add(ph, c["name"])
        thumbs.append(photo_uri(ph["thumb"], 420, vignette=0.05) if ph else None)
        near = []
        if not t.get("story") and c.get("start"):
            near = api("print_near_stories", lon=c["start"][0], lat=c["start"][1], km=10) or []
        pages.append(magpages.feature_page(R, i, x, t, c, name, uri, ph, caption, layout, near, 5 + i))
        own.append([p for p in (t.get("photos") or []) if p.get("hand") and p["thumb"] not in used_thumbs][:1])
    # a second photo of the same trail in the space under its page
    fcss = covers.CSS + covers.CSS2 + covers.CSS4 + storycover.CSS + magpages.CSS + magpages.CSS2 + magpages.CSS3 + magpages.theme_css(edition_no, magpages.FONT["now"])
    for i, ps in enumerate(own):
        if ps:
            h = fill_pages([pages[i]], fcss, ps, cr, min_mm=26)[0]
            if h != pages[i]: pages[i] = h; used_thumbs.add(ps[0]["thumb"])

    nf = len(pages); after = 6 + nf
    pk = magpages.picker_page(R, name, feats, lst, 6)
    big = len(feats) >= 4  # small states get a slimmer issue: no charts with one dot in them
    # back cover: one more unused photo, held to the cover's standard, so every book has its own
    def back_ok(p):
        if not p or p["thumb"] in used_thumbs or BAD_PHOTO.search((p.get("title") or "") + p["thumb"]):
            return False
        if BACK_BAD.search(p.get("title") or "") or any(k.lower() in (p.get("title") or "").lower() for k in skip):
            return False
        if not p.get("reviewed", True) and not unscored_ok(p):
            return False
        return cover_ok(p)
    pool = list(picks)
    for t2 in list(trails.values()) + more:
        pool += [p for p in (t2 or {}).get("photos") or [] if p]
    for t2 in list(trails.values()):
        st0 = ((t2 or {}).get("card") or {}).get("start")
        if st0:
            pool += [q for q in (api("print_near_photos", lon=st0[0], lat=st0[1], km=20, n=15) or []) if not claimed(q) and (q.get("reviewed") or unscored_ok(q))]
    seen = set(); pool = [p for p in pool if not (p["thumb"] in seen or seen.add(p["thumb"]))]
    pool_all = list(pool)
    # only scenery: a landscape word in the title, or a photo the site's review scored well
    pool = [p for p in pool if LANDSCAPE.search(p.get("title") or "") or SCORES.get(p["thumb"], 0) > 0
            or (not re.search(r"[A-Za-z]{4}", p.get("title") or "") and unscored_ok(p))]
    pool.sort(key=lambda p: (not LANDSCAPE.search(p.get("title") or ""), -SCORES.get(p["thumb"], 0)))
    back_uri = None
    for ph in pool:
        if back_ok(ph):
            print(f"BACK {s}: {ph.get('title')}", file=sys.stderr)
            back_uri = photo_uri(ph["thumb"], 1800, vignette=0.1)
            if back_uri:
                used_thumbs.add(ph["thumb"]); cr.add(ph, "Back cover")
                break
    if not back_uri:  # fallback: no scenic title, but the picture itself reads as a landscape
        for ph in pool_all:
            if back_ok(ph) and unscored_ok(ph):
                back_uri = photo_uri(ph["thumb"], 1800, vignette=0.1)
                if back_uri:
                    print(f"BACK {s}: (visual) {ph.get('title')}", file=sys.stderr)
                    used_thumbs.add(ph["thumb"]); cr.add(ph, "Back cover"); pool = [ph] + pool
                    break
    if not back_uri:
        print(f"BACK {s}: none of {len(pool_all)}", file=sys.stderr)
    # the editor's page gets the next-best scenic photo, so no note sits on a blank half page
    ed_pick = None
    for ph in pool + [q for q in pool_all if q not in pool and unscored_ok(q)]:
        if back_ok(ph):
            u = photo_uri(ph["thumb"], 1100, vignette=0.08)
            if u:
                used_thumbs.add(ph["thumb"]); cr.add(ph, "From the editor")
                ed_pick = (u, ph.get("title"), credit_line(ph))
                print(f"EDITOR {s}: {ph.get('title')}", file=sys.stderr)
                break
    # photo essay: photos we haven't used yet, from featured and other trails
    shots = []
    # the big lead photo is held to the back-cover standard when one exists
    for t2 in list(trails.values()) + more:
        for ph in (t2 or {}).get("photos") or []:
            if shots or not ph or ESSAY_BAD.search(ph.get("title") or ""):
                continue
            if back_ok(ph) and (LANDSCAPE.search(ph.get("title") or "") or SCORES.get(ph["thumb"], 0) > 0):
                u = photo_uri(ph["thumb"], 1500, vignette=0.08, fade_bottom=.7)
                if u:
                    used_thumbs.add(ph["thumb"]); cr.add(ph, "Photo essay · " + t2["card"]["name"])
                    shots.append((u, t2["card"]["name"], credit_line(ph)))
    for t2 in list(trails.values()) + more:
        for ph in (t2 or {}).get("photos") or []:
            if len(shots) >= 6:
                break
            if not ph or ph["thumb"] in used_thumbs or BAD_PHOTO.search((ph.get("title") or "") + ph["thumb"]):
                continue
            if ESSAY_BAD.search(ph.get("title") or "") or any(k.lower() in (ph.get("title") or "").lower() for k in skip):
                continue
            if not (LANDSCAPE.search(ph.get("title") or "") or SCORES.get(ph["thumb"], 0) > 0 or unscored_ok(ph)):
                continue  # no scenery in the title and the picture doesn't read as a landscape: people, events, rooms
            u = photo_uri(ph["thumb"], 1500 if not shots else 800, vignette=0.08, fade_bottom=.7 if not shots else 0)
            if u:
                used_thumbs.add(ph["thumb"]); cr.add(ph, "Photo essay · " + t2["card"]["name"])
                shots.append((u, t2["card"]["name"], credit_line(ph)))
    extra_spec = [
        ("Pick your trail", pk if big else ""),
        ("The records", magpages.records_page(R, name, lst, feats, trails) if big else ""),
        ("A trail for every month", magpages.month_page(R, name, lst, feats, 6) if big else ""),
        ("When to go", magpages.season_page(R, name, feats, lst) if big else ""),
        ("Getting there and the weather", magpages.access_page(R, name, feats, trails, 6) if feats else ""),
        ("Weekend trips", magpages.trips_page(R, name, lst, feats, api)),
        ("Into the parks", magpages.parks_page(R, name, lst)),
        ("Along the way", magpages.places_page(R, name, trails, lst)),
        ("Seen from the trail", magpages.essay_page(R, name, shots)),
        ("Before you go", magpages.safety_page(R, name, safety_kind(s), r.get("country")) if safety_kind(s) else magpages.kit_page(R, name, r.get("country"))),
        ("Field notes", magpages.notes_page(R, name)),
    ]
    all_css = covers.CSS + covers.CSS2 + covers.CSS4 + storycover.CSS + magpages.CSS + magpages.CSS2 + magpages.CSS3 + magpages.theme_css(edition_no, magpages.FONT["now"]) + __import__('onecover').CSS
    left = [p for ps in [hand.get("fill") or []] + [(t.get("photos") or []) for t in trails.values() if t] for p in ps if (p.get("caption") or p.get("hand")) and p["thumb"] not in used_thumbs]
    extra_pages = fill_pages([h for _, h in extra_spec], all_css, left, cr)
    extra_titles = [t for t, _ in extra_spec]
    extra = [(3, "From the editor"), (4, "In numbers"), (5, "The map")] + [(after + j, t) for j, t in enumerate([t for pg_, t in zip(extra_pages, extra_titles) if pg_])]
    if len(lst) > len(feats):
        extra += [(after + len([p for p in extra_pages if p]), "Every trail, to tick off")]
    contents = magpages.contents_page(R, name, feats, thumbs, 6, extra) if feats else ""
    if not feats:  # nothing to list: shift the page numbers the cover would print
        pass
    end = f'<div class="endcard">{SAFETY}<div class="credits-block">{cr.html()}{DATA_CREDITS}</div></div></section>'
    idx = magpages.checklist(R, name, lst, SITE).removesuffix("</section>") + end if len(lst) > len(feats) else '<section class="flow">' + end  # credits follow the list
    bov = overlay_svg(96, 112, ob, polys=outline, routes=[x.get("line") for x in lst], stroke=INK, cid="bk")
    bimg = f'<img class="bphoto" src="{back_uri}"><div class="bwash"></div>' if back_uri else ""
    back = (f'<section class="page back{" withphoto" if back_uri else ""}">{bimg}{star(150, ink=True, cls="bstar")}<div class="bmap">{bov}</div><h2>see it all<br>on the map.</h2>'
            f'<p class="bsub">Every trail in {esc(name)} on the live map, with photos and GPX downloads. Free, no sign-up.</p>'
            f'<div class="bqr">{qr(url, 34)}<p>{esc(url.replace("https://", ""))}</p></div>'
            f'<div class="bfoot"><span>Bro Knows A Trail</span><span>{esc(EDITION)}</span>{barcode(s + "back", color=INK)}</div></section>')
    st_ = storycover.story(name, lst, max((x.get("max_ele") or 0 for x in lst), default=0), r.get("km") or 0)
    ed_uri = ed_cr = None
    if ed_pick:
        ed_uri, _, ed_cr = ed_pick
    elif len(shots) >= 6:  # the essay uses five; a sixth goes with the editor's note
        ed_uri, _, ed_cr = shots.pop()
    editor = magpages.editor_page(R, name, r, lst, feats, st_, ed_uri, ed_cr, st_["font"])
    theme = magpages.theme_css(edition_no, st_["font"])
    return to_pdf(page_doc(f"{name} · Trail guide", p1 + contents + editor + p2 + p3 + "".join(pages) + "".join(p for p in extra_pages if p) + idx + back,
                           covers.CSS + covers.CSS2 + covers.CSS4 + storycover.CSS + magpages.CSS + magpages.CSS2 + magpages.CSS3 + theme + __import__('onecover').CSS))


if __name__ == "__main__":
    kind, key = sys.argv[1], sys.argv[2]
    out = {"trail": lambda: trail_guide(int(key)), "poster": lambda: poster(int(key), sys.argv[3] if len(sys.argv) > 3 else "a3"),
           "state": lambda: state_guide(key), "covers": lambda: state_guide(key, trials=True)}[kind]()
    sys.stdout.buffer.write(out)
