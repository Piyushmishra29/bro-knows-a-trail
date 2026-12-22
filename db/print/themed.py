"""The inside pages of every themed book (editions, obsessions, wave2, wave3, india54): one builder, six looks.

    python -I /app/themed.py <slug> > <slug>.pdf

Covers still come from each family's own module (or onecover). What changed from the old shared template (#167):
  - six chapter layouts and three plate layouts; the six volumes of a series never share a look
  - wildlife from data/themed_wildlife.json (recorded in parks beside the book's own routes)
  - photos, titles and captions from data/themed_pages.json where a person has checked them; a photo is always captioned as what it shows
  - route notes from the trail's own record (nearest village, days, months, water), not a restated table row
"""
import unicodedata, html, importlib, json, math, os, re, sys

from PIL import Image

sys.path.insert(0, "/app")
import render as R
import magpages, onecover, storycover
import wild as W
import maps
from maps import View

FAMS = (("editions", "ed_"), ("obsessions", "obs_"), ("wave2", "wave2_"), ("wave3", "wave3_"), ("india54", "india54_"))
CREAM, INK, PAPER = "#F4ECD8", "#241C1A", "#EFE6D2"
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
COLS = ["#B3242B", "#27708E", "#C8772B", "#3E6B48", "#6B3A5B", "#241C1A"]
# accent, second colour, headline face, the two chapter layouts, plate layouts
LOOKS = [
    ("#B3242B", "#F2A91E", "anton", ("lead", "strip"), ("full", "split")),
    ("#1F6F6A", "#E9B44C", "serif", ("column", "mapfirst"), ("split", "framed")),
    ("#C8572B", "#F0D27A", "wide", ("inset", "mosaic"), ("full", "framed")),
    ("#3E4129", "#E0A43A", "anton", ("mapfirst", "lead"), ("framed", "full")),
    ("#8C2F39", "#E8BE7A", "serif", ("mosaic", "column"), ("split", "full")),
    ("#27506E", "#E9C46A", "anton", ("strip", "inset"), ("framed", "split")),
]
FACE = {"anton": "400 {}pt/{} Anton", "serif": "400 {}pt/{} DMSerif", "wide": "900 {}pt/{} Montserrat"}
E = lambda s: maps.esc(html.unescape(str(s or "")))


def load(name):
    try:
        return json.load(open(os.path.join(R.HERE, "data", name), encoding="utf-8"))
    except OSError:
        return {}


def find(slug):
    for f, p in FAMS:
        m = load(f"{f}_meta.json")
        if slug in m:
            return f, p, m[slug], list(m)
    raise SystemExit(f"unknown book {slug}")


# ---------- words ----------
NUM = "no one two three four five six seven eight nine ten eleven twelve".split()
nw = lambda n: NUM[n] if n < len(NUM) else f"{n:,}"
clean = lambda n: R.clean_name(re.sub(r"^\s*EST\s*\d+\s*:\s*", "", n or "")) or n


# (lon west, east, lat south, north, [[from this high point in m, snow-free months], ...]), highest first
SNOW = [(-2, 17.5, 42, 48.9, [[2600, "Jul-Sep"], [2000, "Jun-Sep"], [1300, "May-Oct"], [1000, "Apr-Oct"]]),          # Alps, Pyrenees
        (4, 31, 60, 72, [[900, "Jul-Sep"], [300, "Jun-Sep"], [0, "May-Sep"]]), (-25, -13, 63, 67, [[500, "Jul-Sep"], [0, "Jun-Sep"]]),  # Scandinavia, Iceland
        (-8, -1, 55, 60, [[600, "May-Sep"], [0, "Apr-Oct"]]), (135, 146, 34.5, 46, [[2400, "Jul-Sep"], [1500, "Jun-Oct"]]),  # Scotland, Japan
        (-82, -64, -20, 0, [[2500, "May-Sep"]]), (-76, -62, -56, -38, [[0, "Nov-Mar"]]), (166, 179, -47.5, -34, [[1200, "Dec-Mar"]]),    # Andes (dry season), Patagonia, New Zealand
        (-125, -103, 41, 60, [[1500, "Jul-Sep"]]), (-125, -103, 34, 41, [[2800, "Jul-Sep"], [2200, "Jun-Sep"]]), (-10, -2, 30, 33, [[3000, "Jun-Sep"]])]  # Rockies and Cascades, Atlas


def months_for(c):
    """The map data gives the driest months, which put Alta Via 9 (3,099 m) in March. Mountain regions get their snow-free ones."""
    at, hi = c.get("start") or [], c.get("max_ele") or 0
    if len(at) > 1 and None not in at[:2]:
        for w, e, so, n, rows in SNOW:
            if w <= at[0] <= e and so <= at[1] <= n:
                m = next((m for ele, m in rows if hi >= ele), None)
                if m: return m
    return R.snow_safe(c)


def kind_word(t):
    """What a place is, in one word. The map calls some caves, temples and forts peaks."""
    k = t["kind"].split("/")[0].strip().replace("_", " ")
    m = re.search(r"\b(cave|temple|fort)s?\b", t["name"], re.I) if k == "peak" else None
    return m[1].lower() if m else k


def route_note(c, i):
    """Two short sentences a walker can use, from the trail's own record."""
    bits, h = [], c.get("est_hours") or 0
    town, km = c.get("nearest_town"), c.get("nearest_town_km")
    if town and re.search(r"petrol|\bpump\b|hospital|\bschool\b|\bshop\b|hotel|resort|toll ?plaza", town, re.I): town = None  # map junk, not a settlement
    if town: town = re.sub(r" colony$", " Colony", town.title() if town.isupper() and len(town) > 3 else town)
    if town and re.search(r"[A-Za-z]{3}", town) and town.lower() not in ("hamlet", "house", "home", "village", "building") and km is not None and km < 25:
        bits.append((f"Passes {town}." if km < .6 else f"{town} is the nearest settlement, {km:.0f} km off." if km >= 1.5 else f"Runs close by {town}."))
    if h:
        days = math.ceil(h / 7)
        t = (f"about {max(1, round(h))} hour{'s' if round(h) > 1 else ''}" if h < 7.5 else f"{nw(days)} days")
        mo = c["months"] if "months" in c else months_for(c)
        if mo and not re.search(r"\d", mo) and len(mo) < 24:
            mo = mo.replace("–", " to ").replace(",", " and")
            bits.append([f"Allow {t}; best in {mo}.", f"Best in {mo}. Allow {t}."][i % 2])
        else:
            bits.append(f"Allow {t}.")
    w, v, k = c.get("water_count") or 0, c.get("viewpoint_count") or 0, c.get("camp_count") or 0
    if w and v: bits.append(f"{nw(w).capitalize()} water point{'s' * (w > 1)} and {nw(v)} viewpoint{'s' * (v > 1)} are mapped along it.")
    elif w: bits.append(f"{nw(w).capitalize()} water point{'s are' if w > 1 else ' is'} mapped along it.")
    elif not w and h > 3: bits.append("No water is mapped on the line, so carry it all.")
    if k and len(bits) < 3: bits.append(f"{nw(k).capitalize()} camping spot{'s' * (k > 1)} mapped.")
    return " ".join(bits)


BAD_HEIGHTS = {"544430": (524, 900)}  # height data gone wrong: 6,910 m in Los Alerces, where nothing is that high


def level(t):
    """Coastal routes dip below the sea in the height data. No route in these books really does."""
    lo, hi = BAD_HEIGHTS.get(str(t.get("id")), (t.get("min_ele"), t.get("max_ele")))
    return {**t, "max_ele": hi, "min_ele": max(0, lo) if lo is not None else lo, "profile": [[p[0], max(0, p[1])] if len(p) > 1 and p[1] is not None else p for p in t.get("profile") or []]}


def rise(t):  # lowest to highest point; the climb totals in the data are far too high, so they are not printed
    return max(0, (t.get("max_ele") or 0) - (t.get("min_ele") or 0)) if t.get("max_ele") and t.get("min_ele") is not None else 0


def facts_line(t):
    s = f'{t["length_km"]:.1f} km'
    if rise(t): return s + f' · {t["min_ele"]:,} to {t["max_ele"]:,} m'
    if t.get("max_ele"): s += f' · high point {t["max_ele"]:,} m'
    return s


# ---------- geography ----------
def mid(t):
    c = t.get("geojson"); c = c.get("coordinates") if isinstance(c, dict) else c
    while c and isinstance(c[0], list) and isinstance(c[0][0], list): c = c[len(c) // 2]
    return tuple(c[len(c) // 2][:2]) if c else None


def bbox_of(ts, pins=()):
    xs, ys = [p[0] for p in pins], [p[1] for p in pins]
    def walk(c):
        if c and isinstance(c[0], (int, float)): xs.append(c[0]); ys.append(c[1])
        else:
            for q in c: walk(q)
    for t in ts:
        g = t.get("geojson"); g = g.get("coordinates") if isinstance(g, dict) else g
        if g: walk(g)
    if not xs: return None
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    m = max(.02, .06 * max(x1 - x0, y1 - y0))
    return [x0 - m, y0 - m, x1 + m, y1 + m]


def chapters_by_place(trails, places, k=4, per=6):
    """Split the routes into k groups that sit together on the ground, so a chapter's map, routes and title agree."""
    items = [dict(kind="t", t=t, p=mid(t)) for t in trails if mid(t)]
    items += [dict(kind="p", t=p, p=(p["lon"], p["lat"])) for p in places if p.get("lon") is not None and not re.match(r"unnamed|\W*$", p.get("name") or "unnamed", re.I)]
    seen, u = set(), []
    for it in items:
        n = (it["t"].get("name") or "").lower()
        if n not in seen: seen.add(n); u.append(it)
    items = u
    if not items: return []
    f = math.cos(math.radians(sum(i["p"][1] for i in items) / len(items)))
    D = lambda a, b: ((a[0] - b[0]) * f) ** 2 + (a[1] - b[1]) ** 2
    k = min(k, len(items)); cs = [items[0]["p"]]
    while len(cs) < k: cs.append(max((i["p"] for i in items), key=lambda p: min(D(p, c) for c in cs)))
    cap = max(per, -(-len(items) // k))
    for _ in range(12):
        g = [[] for _ in cs]
        for it in sorted(items, key=lambda i: min(D(i["p"], c) for c in cs)):
            for j in sorted(range(k), key=lambda j: D(it["p"], cs[j])):
                if len(g[j]) < cap: g[j].append(it); break
        cs = [(sum(i["p"][0] for i in q) / len(q), sum(i["p"][1] for i in q) / len(q)) if q else c for q, c in zip(g, cs)]
    g = [sorted(q, key=lambda i: (i["kind"] == "p", -(i["t"].get("length_km") or 0)))[:per] for q in g if q]
    return sorted(g, key=lambda q: -sum(i["p"][1] for i in q) / len(q))  # north to south


def chapter_name(q, info, used):
    n = {}
    for i in q:
        c = info.get(i["t"].get("id")) if i["kind"] == "t" else None
        for w, name in ((3, i["t"]["name"] if i["kind"] == "p" else None), (2, (c or {}).get("nearest_town"))):
            if name and re.fullmatch(r"[A-Za-zÀ-ÿ' .-]{4,22}", name) and not re.search(r"unnamed|hamlet|wasti|point\b", name, re.I): n[name] = n.get(name, 0) + w
    for name in sorted(n, key=lambda x: -n[x]):
        if name not in used: used.add(name); return f"Around {name}"
    return "More to walk"


HEIGHTS = load("peak_heights.json")
# park names as the map data has them: in another language, or a plantation or city garden that says nothing to a reader
PARKS = {**{k: "" for k in ("Community Forest", "Forest Park", "Bhadrakali mandir", "Hari Parbat", "Nehru Park", "Love Jungle", "Teak Plantation", "Bavapura Forest", "Chilka Nagar Scrub Forest", "Madapanahalli Plantation", "Durgam Cheruvu",
         "Dolphin's Nose", "kanan devan hills", "Nagaramalai", "Purandhar", "Akurey", "Kühschwalb", "Runde dyrelivsfredning", "Periastiko dasos Ioanninon", "Limni - Vouno Kastorias", "Charadra Aoou (Konitsas-Eleftherou-Papingou)",
         "Steirische Grenzmur mit Gamlitzbach und Gnasbach", "Streuewiesenbiotopverbund Rheintal - Walgau", "Boland Mountain Complex", "Radhanagari - Goa Tiger Corridor", "ZEC Río Zadorra")},
         "Desert National Park (Thar)": "Desert National Park", "Lawkyntang (Sacred Grove)": "the Lawkyntang sacred grove", "Parc national de Cairngorms": "Cairngorms National Park", "Parco nazionale degli Arches": "Arches National Park", "Nationalforst Coconino": "Coconino National Forest", "Nationalforst Dixie": "Dixie National Forest",
         "Nationalforst Los Padres": "Los Padres National Forest", "Nationalforst Tonto": "Tonto National Forest", "Tèarmann Nàdair Nàiseanta Beinn Eighe": "Beinn Eighe National Nature Reserve", "Pàirc Dhùthchail Phollag": "Pollok Country Park",
         "Lofotodden nasjonalpark": "Lofotodden National Park", "Bergens fjellstrekninger dyrelivsfredning": "the Bergen mountains wildlife reserve", "Jostedalsbreen nasjonalpark": "Jostedalsbreen National Park", "Grindøysundet naturreservat": "the Grindøysundet nature reserve",
         "Borgværet landskapsvernområde": "the Borgværet protected landscape", "Lyngsalpan landskapsvernområde / Ittugáissáid Suodjemeahcci": "the Lyngen Alps protected landscape", "Karlsøyfjorden marine verneområde": "the Karlsøyfjorden marine reserve",
         "Skaupsjøen / Hardangerjøkulen landskapsvernområde": "the Hardangerjøkulen protected landscape", "Reserva de Biósfera Torres del Paine": "the Torres del Paine biosphere reserve", "Parque Nacional Yendegaia": "Yendegaia National Park",
         "ZEPA-ZEC Roncesvalles-Sierra de Irati": "the Sierra de Irati", "Regional park Mura-Drava": "the Mura-Drava Regional Park", "Bhagwan Mahaveer WLS and Mollem NP Core Zone": "Mollem National Park"}
HABITAT = {"forest": "in forest", "woodland": "in woodland", "riverine": "along rivers", "rock": "on rocky ground", "saxicolous": "on rocky ground", "wetland": "in wetlands", "wetlands": "in wetlands", "grassland": "in grassland", "shrubland": "in scrub", "rocky areas": "on rocky ground", "rocky": "on rocky ground",
           "desert": "in desert", "savanna": "in savanna", "coastal": "along the coast", "marine": "along the coast", "freshwater": "in and around fresh water", "alpine": "on high ground", "urban": "around towns", "caves": "in caves"}
FACTS = load("themed_facts.json")  # {trail id: facts} for the illustrated books, read straight from the trail table


def height(q, el):
    """The published height of a peak. The map data reads sharp summits low, so a height nobody has checked is rounded and printed as "about"."""
    n, h = q["name"], q.get("ele_m")
    if n in el: return {**q, "ele_m": el[n]}
    if not h or "peak" not in (q.get("kind") or ""): return q
    p, own = HEIGHTS.get(n), re.search(r"\b(\d{4}) m\b", n)
    if p and (len(p) == 1 or abs(q["lat"] - p[1]) + abs(q["lon"] - p[2]) < .1): return {**q, "ele_m": p[0]}
    if own and .9 < int(own[1]) / h < 1.12: return {**q, "ele_m": int(own[1])}
    k = 100 if h >= 4000 else 10
    return {**q, "ele_m": round(h / k) * k, "about": True}


# ---------- the book ----------
class Book:
    def __init__(self, slug):
        self.slug = slug
        self.fam, pre, self.m, order = find(slug)
        self.d = load(f"{pre}{slug}.json")
        self.x = load("themed_pages.json").get(slug, {})  # hand-checked photos, titles and copy
        self.m = {**self.m, **(self.x.get("meta") or {})}  # corrected numbers, seasons, cover and back-cover lines
        def plain(t):  # the map holds a few names in scripts the print fonts lack, and some hills with only a number
            n, km = t["name"], t.get("length_km")
            if re.match(r"unnamed (peak|pass) \d+ m$", n, re.I): return n.rsplit(" ", 2)[0]
            z = re.sub(r"[^\x00-\u024f\u1e00-\u1eff\u2010-\u2026]", "", n).strip(" -·,()") if re.search(r"[^\x00-\u024f\u1e00-\u1eff\u2010-\u2026]", n) else n
            if re.fullmatch(r"\d+", z): return f"Hill {z}"
            return z if len(re.findall(r"[^\W\d_]", z)) > 0 else ("Unnamed path" if km else "Unnamed peak")
        nm, el, drop = self.x.get("names") or {}, self.x.get("ele") or {}, set(self.x.get("drop") or [])  # corrections to the map data
        self.d = {**self.d,
                  "places": [height(q, el) for q in self.d["places"]]}; self.drop = drop
        self.named = lambda t: {**level(t), "name": nm.get(str(t.get("id"))) or nm.get(t["name"]) or plain(t)}
        sib = [s for s in order]
        v = int(re.sub(r"\D", "", str(self.m.get("vol") or self.m.get("no") or sib.index(slug) + 1)) or 1)
        self.look = LOOKS[self.x.get("look", (v - 1 + sum(map(ord, str(self.m.get("series") or self.m.get("shelf") or "")))) % len(LOOKS))]
        self.acc, self.acc2, self.face, self.chl, self.pll = self.look
        self.cr = R.Credits(); self.short, self.title = self.m["short"], self.m["title"]
        self.url = f"{R.SITE}{self.m['url_path']}"
        ids = [t["id"] for t in self.d["trails"] if t.get("id")]
        self.info = {}
        for i in ids:
            own = {"months": self.x["months"][str(i)]} if str(i) in (self.x.get("months") or {}) else {}  # set by hand for one route
            if str(i) in FACTS: self.info[i] = {**FACTS[str(i)], **own}; continue  # the full record of a 3,000 km route takes minutes to load
            t = R.api("trail", tid=i) or {}
            c = dict(t.get("card") or {}); c.update({k: v for k, v in t.items() if k not in ("card", "photos", "geojson", "profile")}); c.update(own)
            self.info[i] = c
        self.n = 1

    def ph(self, slot):
        o = (self.x.get("photos") or {})
        return o[slot] if slot in o else self.d["photos"].get(slot)

    def img(self, slot, where, px=1900, full=False, **kw):
        p = self.ph(slot)
        if not p: return None, None
        if p.get("local_file"):
            im = Image.open(os.path.join(R.HERE, "data", p["local_file"])).convert("RGB")
        else:
            im = R.photo_img(p["thumb"], px, full)
            if im and full: px = max(px, im.width)
        if im is None:
            sys.stderr.write(f"[WARN] photo missing: {self.slug} {slot}\n"); return None, None
        im.thumbnail((px, px), Image.Resampling.LANCZOS)
        c = dict(p); c["title"] = p.get("file_title") or p.get("title")
        self.cr.add(c, where)
        return R.film.to_uri(R.film.grade(im, **kw)), p

    def cap(self, p):
        return f'{E(self.name(p))}<i>{E(R.tidy_author(p.get("author")))} · {E(p.get("license"))}</i>' if p else ""

    def name(self, p):
        t = p.get("caption") or re.sub(r"\.(jpe?g|png)$", "", re.sub(r"^File:", "", p.get("title") or p.get("file_title") or ""), flags=re.I)
        return R.tidy_title(re.sub(r"[_]+", " ", t))[:70]

    def h(self, text, w, pt, tag="h2", lines=2, style=""):
        s = magpages.fit_pt(text if self.face == "serif" else text.upper(), w, pt * (.6 if self.face == "wide" else 1), self.face, lines=lines)
        return f'<{tag} class="th" style="font-size:{s:.1f}pt;{style}">{E(text)}</{tag}>'

    def page(self, body, cls="", run=None, dark=False):
        self.n += 1
        rh = f'<div class="trun"><span>{E(self.short)}</span><span>{E(run)}</span></div>' if run else ""
        ft = self.title.split(": ", 1)[-1] if "rightft" in cls and len(self.title) > 50 else self.title  # half-width footer: a long title ran into the page number
        return (f'<section class="page tp {cls}{" dk" if dark else ""}">{rh}{body}'
                f'<div class="tft"><span>Bro Knows A Trail · {E(ft)}</span><b>{self.n}</b></div></section>')

    def map(self, ts, pins, w, h, bbox=None, cid="m", labels=False):
        b = bbox or bbox_of(ts, [p[1:3] for p in pins]) or self.d["atlas_bbox"]
        v = View(b, w, h, pad=.05); lay = ""
        for _ in range(6):  # the scale bar sits along the foot: move the map up until no number is under it
            if bbox or not any(v.pt(p[1], p[2])[1] > h - 14 for p in pins): break
            b = [b[0], b[1] - max(b[3] - b[1], .01) * .09, b[2], b[3]]; v = View(b, w, h, pad=.05)
        for i, t in enumerate(ts):
            if t.get("geojson"): lay += R.route_layer(v, t["geojson"], color=COLS[i % len(COLS)], width=1.0, casing=1.7)
        placed = []
        for num, lon, lat, col in pins:
            x, y = v.pt(lon, lat)
            if not (2 <= x <= w - 2 and 2 <= y <= h - 2): continue
            for _ in range(8):  # nudge numbers off each other
                hit = next(((a, b_) for a, b_ in placed if (a - x) ** 2 + (b_ - y) ** 2 < 23), None)
                if not hit: break
                dx, dy = (x - hit[0]) or .7, (y - hit[1]) or .7; q = 4.9 / math.hypot(dx, dy); x, y = hit[0] + dx * q, hit[1] + dy * q
            x, y = min(max(x, 3), w - 3), min(max(y, 3), h - 3); placed.append((x, y))
            lay += (f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.5" fill="{col}" stroke="{CREAM}" stroke-width=".45"/>'
                    f'<text x="{x:.2f}" y="{y + .85:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="2.2" fill="{CREAM}">{num}</text>')
        return maps.map_svg(v, px_per_mm=6, exag=2.0, contours=True, parks=[], layers=lay, cid=cid, max_z=11)

    # ---- chapter layouts ----
    def chapter(self, i, q, title, dek, kind, start):
        a, pa = self.img(f"ch{i + 1}_a", title, 2000 if kind in ("lead", "inset", "column") else 1500, full=kind in ("lead", "inset", "column"), vignette=.06, fade_bottom=.45 if kind == "lead" else 0) if kind != "mapfirst" or not self.ph(f"ch{i + 1}_b") else (None, None)  # not printed, so not credited
        b, pb = self.img(f"ch{i + 1}_b", title, 1500, vignette=.06) if kind in ("strip", "mapfirst", "mosaic") else (None, None)
        if not a: kind = "mapfirst"
        if kind == "mapfirst" and not b: b, pb = a, pa
        ts = [x["t"] for x in q if x["kind"] == "t"]
        pins = [(start + j, x["p"][0], x["p"][1], COLS[j % len(COLS)] if x["kind"] == "t" else INK) for j, x in enumerate(q)]
        def card(j, x):
            t = x["t"]
            if x["kind"] == "t":
                f, n = facts_line(t), route_note(self.info.get(t["id"]) or {}, j)
            else:
                f = " · ".join(z for z in ((f'{"about " if t.get("about") else ""}{t["ele_m"]:,} m' if t.get("ele_m") else ""), kind_word(t)) if z)
                n = R.trim(magpages.commas(t["story"]), 150) if t.get("story") else ""
            return f'<div class="rt"><h4><em style="background:{pins[j][3]}">{start + j}</em>{E(clean(t["name"]))}</h4><p class="f">{E(f)}</p>' + (f'<p>{E(n)}</p>' if n else "") + '</div>'
        cards = [card(j, x) for j, x in enumerate(q)]
        cid = f"c{i}"; k = f'<p class="tk">Part {nw(i + 1)}</p>'; dk = f'<p class="td">{E(dek)}</p>' if dek else ""
        fig = lambda u, p, c: f'<figure class="{c}"><img src="{u}"><figcaption>{self.cap(p)}</figcaption></figure>' if u else ""
        if kind == "lead":
            need = 13 * ((len(q) + 1) // 2) + 13 * ((sum(x["kind"] == "t" or bool(x["t"].get("story")) for x in q) + 1) // 2)
            H = min(max(297 - 30 - max(need, 74), 142), 184)  # few cards: a taller photo, not a blank foot
            body = (f'<img class="ab" style="top:0;left:0;width:210mm;height:{H}mm" src="{a}"><div class="ab onp" style="left:13mm;right:13mm;bottom:{301 - H}mm">{k}{self.h(title, 180, 54)}</div>'
                    f'<p class="ab cr" style="top:{H + 1.5}mm;right:13mm">{self.cap(pa)}</p><div class="ab" style="left:13mm;top:{H + 9}mm;width:70mm">{dk}{self.map(ts, pins, 70, 250 - H if not dek else 236 - H, cid=cid)}</div>'
                    f'<div class="ab g2" style="left:89mm;right:13mm;top:{H + 9}mm">{"".join(cards)}</div>')
            return self.page(body)
        if kind == "column":
            mh = min(max(202 - sum(17 if x["kind"] == "t" else 13 for x in q), 78), 165)  # few cards: a taller map
            body = (f'<img class="ab" style="top:0;left:0;width:80mm;height:297mm" src="{a}"><p class="ab cr vb" style="left:11mm;bottom:7mm;width:62mm">{self.cap(pa)}</p>'
                    f'<div class="ab" style="left:88mm;right:13mm;top:14mm">{k}{self.h(title, 108, 40)}{dk}{self.map(ts, pins, 109, mh, cid=cid)}<div class="g1">{"".join(cards)}</div></div>')
            return self.page(body, "rightft")
        if kind == "strip":
            body = (f'<div class="hd">{k}{self.h(title, 184, 46)}{dk}</div><div class="two">{fig(a, pa, "h82")}{fig(b, pb, "h82")}</div>'
                    f'<div class="g3" style="margin-top:5mm">{"".join(cards)}</div><div class="ab" style="left:0;bottom:16mm;width:210mm;height:78mm">{self.map(ts, pins, 210, 78, cid=cid)}</div>')
            return self.page(body, run=title)
        if kind == "mapfirst":
            body = (f'<div class="ab" style="left:0;top:0;width:210mm;height:112mm">{self.map(ts, pins, 210, 112, cid=cid)}</div>'
                    f'<div class="ab" style="left:13mm;right:13mm;top:117mm">{k}{self.h(title, 184, 44, lines=1)}{dk}<div class="g3">{"".join(cards)}</div></div>'
                    + (f'<img class="ab" style="left:0;bottom:0;width:210mm;height:76mm" src="{b}"><p class="ab cr vb" style="right:13mm;bottom:15mm">{self.cap(pb)}</p>' if b else ""))
            return self.page(body, "onph")
        if kind == "inset":
            body = (f'<img class="ab" style="top:0;left:0;width:210mm;height:297mm" src="{a}"><p class="ab cr vb" style="right:12mm;top:10mm">{self.cap(pa)}</p>'
                    f'<div class="ab panel" style="left:12mm;right:12mm;bottom:17mm">{k}{self.h(title, 170, 40, lines=1)}{dk}<div class="pin"><div>{self.map(ts, pins, 62, 92, cid=cid)}</div><div class="g2">{"".join(cards)}</div></div></div>')
            return self.page(body, "onph")
        body = (f'<div class="ab" style="left:13mm;top:14mm;width:66mm">{k}{self.h(title, 64, 38, lines=3)}{dk}{fig(b, pb, "h58")}</div>'  # mosaic
                f'<figure class="ab" style="right:0;top:0;width:124mm"><img style="width:124mm;height:150mm" src="{a}"><figcaption>{self.cap(pa)}</figcaption></figure>'
                f'<div class="ab" style="left:13mm;right:13mm;top:161mm;display:flex;gap:6mm"><div style="flex:none;width:60mm">{self.map(ts, pins, 60, 114, cid=cid)}</div><div class="g2" style="flex:none;width:118mm;grid-template-columns:56mm 56mm">{"".join(cards)}</div></div>')
        return self.page(body)

    # ---- plates ----
    def plate(self, i, kind):
        slot = f"hero_{i + 1}"; p = self.ph(slot)
        if not p: return ""
        t = (self.x.get("plates") or [{}] * 4)[i] if len(self.x.get("plates") or []) > i else {}
        title, text = t.get("title") or self.name(p), t.get("text") or ""
        full = kind == "full"
        u, p = self.img(slot, title, 2300, full=full, vignette=.1, fade_bottom=.75 if full else 0)
        if not u: return ""
        tx = f'<p class="pt">{E(text)}</p>' if text else ""
        if full:
            return self.page(f'<img class="ab" style="top:0;left:0;width:210mm;height:297mm" src="{u}"><div class="ab onp" style="left:13mm;right:13mm;bottom:20mm">{self.h(title, 182, 50)}{tx}<p class="cr">{self.cr_(p)}</p></div>', "onph")
        if kind == "split":
            return self.page(f'<img class="ab" style="top:0;left:0;width:210mm;height:216mm" src="{u}"><div class="ab" style="left:13mm;right:13mm;top:223mm">{self.h(title, 184, 42, lines=1)}{tx}<p class="cr">{self.cr_(p)}</p></div>')
        return self.page(f'<img class="ab" style="top:14mm;left:13mm;width:184mm;height:206mm" src="{u}"><div class="ab" style="left:13mm;right:13mm;top:226mm;text-align:center">{self.h(title, 184, 38, lines=1)}{tx}<p class="cr">{self.cr_(p)}</p></div>')

    cr_ = lambda self, p: R.credit_line({**p, "title": p.get("title") or ""})

    def cover(self):
        import importlib
        m, mod = self.m, importlib.import_module(self.fam); cv = dict(self.x.get("cover") or {})  # cover words that match the photo, or a new photo
        own = cv.pop("onecover_photo", None); pm = cv.pop("photo", None) or self.d["photos"].get("cover"); u = im = lp = None
        if pm:
            lp = os.path.join(R.HERE, "data", pm["local_file"]); im = Image.open(lp).convert("RGB"); im.thumbnail((2000, 2000), Image.Resampling.LANCZOS)
        lines = [(c if len(c) <= 34 else c[:35].rsplit(" ", 1)[0].rstrip(" ,&"), f"p. {5 + i}") for i, c in enumerate(self.ch_titles[:3])]
        oph = (own or onecover.PHOTOS.get(self.slug)) if onecover.has(self.slug) else None
        if oph:
            same = pm and oph.get("thumb") in (pm.get("thumb"), f"/app/data/{pm.get('local_file')}")
            self.cr.add({**pm, "title": pm.get("file_title") or pm.get("title")} if same else oph, f"Cover · {self.short}")
            strap = f'{m["series"]} · Vol. {m["vol"]}' if m.get("series") else m.get("kicker", "").split(" · ")[0] + f' · No. {m["no"]}'
            return onecover.cover(R, self.slug, dict(thumb=oph["thumb"], credit=mod.safe_esc(mod.photo_credit_str(pm)) if same else R.credit_line(oph), url=self.url,
                                                     foot="Free edition", strap=strap, region=m["short"], lines=lines, **cv))
        if pm: self.cr.add({**pm, "title": pm.get("file_title") or pm.get("title")}, f"Cover · {self.short}")
        m2 = {**m, "chapters": [[c, ""] for c in self.ch_titles]}
        if cv and m2.get("vint"): m2["vint"] = {**m2["vint"], **cv}
        if cv and m2.get("story"): m2["story"] = [cv.get("line") or m2["story"][0], cv.get("word") or m2["story"][1]] + list(m2["story"][2:])
        if cv.get("deck"): m2["cover_deck"] = cv["deck"]
        if self.fam == "editions": return mod.render_cover(m2, R.film.to_uri(R.film.grade(im, vignette=.05)), pm)
        if self.fam == "obsessions": return mod.adaptive_cover(m2, self.slug, R.film.to_uri(R.film.grade(im, vignette=.14, fade_top=.70, fade_bottom=.82)), im, pm, self.url)
        return getattr(mod, f"render_{self.fam}_cover", None) and getattr(mod, f"render_{self.fam}_cover")(m2, self.slug, lp, im, pm, self.url) or mod.render_cover(m2, self.slug, lp, im, pm, self.url)

    def build(self):
        m, d, x = self.m, self.d, self.x
        trails, places = d["trails"], d["places"]
        if x.get("groups"):  # chapters set by hand: lists of trail ids and exact place names
            by = {**{str(t["id"]): dict(kind="t", t=t, p=mid(t)) for t in trails}, **{q["name"]: dict(kind="p", t=q, p=(q["lon"], q["lat"])) for q in places}}
            qs = [[by[str(k)] for k in g] for g in x["groups"]]
        else: qs = chapters_by_place(trails, places)
        used = set()
        if self.drop:  # after the grouping, so the chapters keep the places their titles name
            gone = lambda t: t.get("id") in self.drop or t["name"] in self.drop
            qs = [[i for i in q if not gone(i["t"])] for q in qs]; trails = [t for t in trails if not gone(t)]; places = [q for q in places if not gone(q)]
        seen = []  # the same summit is sometimes on the map twice
        def twice(i):
            if i["kind"] == "t": return False
            t = i["t"]; k = re.sub(r"kanch", "kangch", re.sub(r"[^a-z0-9]", "", re.sub(r"\b(peak|main|mount|hill)\b", "", unicodedata.normalize("NFKD", t["name"]).encode("ascii", "ignore").decode().lower())))
            if k and any(k == a and abs(t["lat"] - b) + abs(t["lon"] - c) < .05 for a, b, c in seen): return True
            seen.append((k, t["lat"], t["lon"])); return False
        qs = [[i for i in q if not twice(i)] for q in qs]
        qs = [[{**i, "t": self.named(i["t"])} for i in q] for q in qs]; trails = [self.named(t) for t in trails]  # also after the grouping
        ct = x.get("chapters") or []
        self.ch_titles = [(ct[i].get("title") if i < len(ct) else None) or chapter_name(q, self.info, used) for i, q in enumerate(qs)]
        p1 = self.cover()
        n_routes = len(trails); km = sum(t.get("length_km") or 0 for t in trails)
        plates = [i for i in range(4) if self.ph(f"hero_{i + 1}")]
        toc = [(3, "The region in numbers"), (4, "The map")] + [(5 + i, c) for i, c in enumerate(self.ch_titles)]
        pg = 5 + len(qs)
        for i in plates:
            t = (x.get("plates") or [])[i] if len(x.get("plates") or []) > i else {}
            toc.append((pg, t.get("title") or self.name(self.ph(f"hero_{i + 1}")))); pg += 1
        for t in trails:  # a route mapped in pieces: chart its longest unbroken stretch and say so
            q, part = R.true_profile([p[:2] for p in t.get("profile") or []], t.get("length_km"))
            t["profile"] = q
            if part and q: t["pf_part"] = True
        pf = sorted([t for t in trails if rise(t) >= 15 and t.get("length_km") and len(t.get("profile") or []) >= 4], key=lambda t: -t["length_km"])[:6]
        for lab in (["Ups and downs"] if len(pf) > 1 else []) + ["Wildlife", "Trips and field notes", "Before you go", "Credits"]:
            toc.append((pg, lab)); pg += 1
        tl = "".join(f"<li><b>{a}</b><span>{E(b)}</span></li>" for a, b in toc)

        # 2: editor's page
        u, p = self.img("editor", "From the editor", 1700, vignette=.08)
        e1, e2 = x.get("editor") or (R.trim(m["deck"], 200) + ".", f"This issue maps {n_routes} routes, {km:,.0f} km in all, and groups them by where they are, so each part of the book works as a trip. The wildlife pages list only animals recorded in reserves close to these trails.")
        head = x.get("ed_h") or m["ed_h"]
        p2 = self.page(f'<img class="ab" style="top:0;right:0;width:92mm;height:200mm" src="{u}"><p class="ab cr" style="top:201.5mm;right:13mm;width:75mm">{self.cap(p)}</p>'
                       f'<div class="ab" style="left:13mm;top:20mm;width:96mm"><p class="tk">From the editor</p>{self.h(head, 94, 40, lines=4)}<div class="ed"><p>{magpages.dropcap(e1) if len(e1) >= 160 else E(e1)}</p><p>{E(e2)}</p></div></div>'
                       f'<div class="ab" style="left:13mm;right:13mm;top:212mm"><p class="tk">In this issue</p><ol class="toc">{tl}</ol></div>')

        # 3: numbers, seasons and every route on one chart
        ts = sorted([t for t in trails if rise(t) and t.get("length_km")], key=lambda t: -t["length_km"])
        kp = [k for k in m["kpis"] if not re.search(r"100\s*%|safe|verified|free", " ".join(k), re.I) and not re.match(r"[02-4]$|zero|360|ILP$|(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)", k[0], re.I)]  # filler, or already in the season strip
        kp = kp[:3] if len(kp) >= 3 else []  # full rows of three only
        ks = [(f"{n_routes}", "routes mapped"), (f"{km:,.0f} km", "in all"), (f'{max((t.get("max_ele") or 0) for t in trails):,} m' if trails else "", "highest on a route")] + [tuple(k) for k in kp]
        ks_ = ks
        ks = "".join(f"<div><b>{E(a)}</b><span>{E(b)}</span></div>" for a, b in ks if a)
        se = "".join(f'<div class="s{v}"><b>{mo}</b><span>{("quiet", "good", "best")[v]}</span></div>' for mo, v in zip(MON, m["seasons"]))
        mx = max([t["length_km"] for t in ts] or [1]); mg = max([rise(t) for t in ts] or [1])
        rows = ts[:16]
        bars = "".join(f'<div class="br"><span>{E(clean(t["name"]))}</span><i><u style="width:{max(1, 100 * t["length_km"] / mx):.1f}%"></u></i><b>{t["length_km"]:.{0 if t["length_km"] >= 10 else 1}f} km</b><i><u class="g" style="width:{max(1, 100 * rise(t) / mg):.1f}%"></u></i><b>{rise(t):,} m</b></div>' for t in rows)
        rh = min(11.5, 150 / max(6, len(rows)))
        chart = len(rows) > 1
        top = 78 + 19 * (len(ks_) // 3) + (20 + rh * len(rows) if chart else 0)  # what is left at the foot takes a photograph
        nu3, np3 = self.img("numbers", "In numbers", 1900, vignette=.08) if 297 - top > 60 and self.ph("numbers") else (None, None)
        foot3 = f'<img class="ab" style="left:0;bottom:0;width:210mm;height:{297 - top:.0f}mm" src="{nu3}"><p class="ab cr vb" style="right:13mm;top:{top + 4:.0f}mm">{self.cap(np3)}</p>' if nu3 else ""
        p3 = self.page(f'{self.h(self.short + " in numbers", 184, 46, lines=1)}<div class="ks">{ks}</div><p class="tk">When to go</p><div class="se">{se}</div>' + (""if not chart else
                       f'<p class="tk" style="margin-top:7mm">Every route, longest first</p><div class="brh"><span></span><span>distance</span><span>low to high</span></div><div style="--r:0" class="bars">{bars.replace(chr(60) + "div class=" + chr(34) + "br" + chr(34), f"<div class={chr(34)}br{chr(34)} style={chr(34)}height:{rh:.1f}mm{chr(34)}")}</div>') + foot3, "onph" if nu3 else "", run="In numbers")

        # 4: the map, with the same numbers the chapters use
        short = lambda z: z if len(z) <= 27 else z[:27].rsplit(" ", 1)[0]
        pins, key, n0, starts = [], "", 1, []
        for q in qs:
            starts.append(n0)
            for j, it in enumerate(q):
                pins.append((n0 + j, it["p"][0], it["p"][1], self.acc if it["kind"] == "t" else INK)); key += f'<div><b>{n0 + j}</b><span>{E(short(clean(it["t"]["name"])))}</span></div>'
            n0 += len(q)
        p4 = self.page(f'<div class="ab" style="left:0;top:0">{self.map([i["t"] for q in qs for i in q if i["kind"] == "t"], pins, 210, 214, cid="atl")}</div>'
                       f'<div class="ab" style="left:13mm;right:13mm;top:219mm"><div class="mh">{self.h("The map", 60, 30, lines=1)}<p class="td">Coloured numbers are routes, black ones are places. The numbers match the chapters.</p></div><div class="key">{key}</div></div>')

        ch = "".join(self.chapter(i, q, self.ch_titles[i], (ct[i].get("dek") if i < len(ct) else "") or "", self.chl[i % 2], starts[i]) for i, q in enumerate(qs))
        pl = "".join(self.plate(i, self.pll[j % 2]) for j, i in enumerate(plates))

        # profiles: as many as fill the page
        mod = importlib.import_module(self.fam); hh = {2: 88, 3: 58}.get(len(pf)) or min(44, 214 / max(4, len(pf)) - 9)
        ps = "".join(f'<div class="pf"><div><b>{E(clean(t["name"]))}</b><span>{E(facts_line(t))}{" · longest unbroken stretch shown" if t.get("pf_part") else ""}</span></div>{mod.elev_ribbon_svg(t, 184, hh, accent=COLS[i % 5])}</div>' for i, t in enumerate(pf))
        p5 = self.page(f'{self.h("Ups and downs", 184, 46, lines=1)}<p class="td">The climbs on the longer routes, drawn to fit the page. Check the height scale on the left before you compare two of them.</p>{ps}', run="Profiles") if len(pf) > 1 else ""

        # wildlife
        wl = (load("themed_wildlife.json").get(self.slug) or {}).get("species") or []
        seen = set(); wl = [w for w in wl if not (w.get("s") or w["c"]) in seen and not seen.add(w.get("s") or w["c"])]  # one animal, one card
        cards = ""
        for s in wl[:6]:
            ph = dict(thumb=s["u"], title=f'{s["c"]} ({s["s"]})', author=s["author"], license=s["lic"], source="iNaturalist", page=s.get("inat") or "")
            iu = R.photo_uri(s["u"], 1300, vignette=.06)
            if not iu: sys.stderr.write(f"[WARN] wildlife photo: {self.slug} {s['c']}\n"); continue
            self.cr.add(ph, f"Wildlife · {s['c']}")
            s["park"] = PARKS.get(s.get("park") or "", s.get("park") or "")
            park = re.sub(r"\s*\(?(ESZ|proposed)\)?|\s*\((?:north|south)\)", "", s.get("park") or "", flags=re.I).replace("WLS", "Wildlife Sanctuary").replace("NP", "National Park").strip(" ()")
            st = {"CR": "critically endangered", "EN": "endangered", "VU": "vulnerable", "NT": "near threatened"}.get(s.get("i") or "")
            n = (f"Recorded in {park}" + (f", {s['pn']:,} sightings." if s["pn"] > 4 else ".")) if park else (f"Recorded near these routes, {s['pn']:,} sightings." if s["pn"] > 4 else "Lives in the country this book covers.")
            if st: n += f" Listed as {st}."
            hb = next((h.strip().lower() for h in re.split(r"[,·]", s.get("h") or "") if h.strip().lower() in HABITAT), None)
            if hb: n += f" Look {HABITAT[hb]}."
            cards += f'<div><img src="{iu}" style="object-position:50% {s.get('pos', 17 if s.get('g') in ('Birds', 'Animals') else 48)}%"><h4>{E(re.sub(r"(^|(?<= ))[a-z]", lambda m: m[0].upper(), s["c"]))}</h4><i>{E(s["s"])}</i><p>{E(n)}</p></div>'
        p6 = self.page(f'{self.h("Who lives here", 184, 46, lines=1)}<p class="td">Six animals recorded near the routes in this issue. Sightings are from iNaturalist.</p><div class="wl">{cards}</div>', run="Wildlife", dark=True)

        # trips + notes on one page
        it = "".join(f'<div class="tc"><span>{E(a)}</span><h4>{E(b)}</h4><p>{E(c)}</p><u>{E(t)}</u></div>' for a, b, c, t in (x.get("itins") or m["itins"]))
        cu = "".join(f'<div class="nt"><h4>{E(a)}</h4><p>{E(b)}</p></div>' for a, b in (x.get("culture") or m["culture"]))
        nu, np_ = self.img("notes", "Field notes", 1700, vignette=.08) if self.ph("notes") else (self.img("ch2_b", "Field notes", 1700, vignette=.08) if self.chl[1] not in ("strip", "mapfirst", "mosaic") else (None, None))
        p7 = self.page(f'{self.h("Trips worth taking", 184, 44, lines=1)}<div class="g2 tr">{it}</div>' + (f'<figure class="wide"><img src="{nu}"><figcaption>{self.cap(np_)}</figcaption></figure>' if nu else "")
                       + f'<p class="tk" style="margin-top:6mm">Field notes</p><div class="g2 nts{"" if nu else " big"}">{cu}</div>', run="Trips and field notes")

        # before you go
        gu, gp = self.img("go", "Before you go", 1900, vignette=.08) if self.ph("go") else (self.img("ch4_b", "Before you go", 1900, vignette=.08) if self.chl[1] not in ("strip", "mapfirst", "mosaic") or len(qs) < 4 else (None, None))
        rl = "".join(f"<div><h4>{E(a)}</h4><p>{E(b)}</p></div>" for a, b in (x.get("rules") or m["rules"]))
        so = "".join(f"<div><b>{E(a)}</b><span>{E(b)}</span></div>" for a, b in m["sos"])
        pk = f'<div class="nt" style="margin-top:7mm"><h4>{E(m["champ_h"])}</h4><p>{E(m["champ_p"])}</p></div>'
        p8 = self.page((f'<img class="ab" style="top:0;left:0;width:210mm;height:108mm" src="{gu}"><p class="ab cr" style="top:109.5mm;right:13mm">{self.cap(gp)}</p><div style="height:104mm"></div>' if gu else "")
                       + f'{self.h("Before you go", 184, 44, lines=1)}<div class="g2 rl{"" if gu else " big"}">{rl}</div><div class="so">{so}</div>' + (pk if not gu else ""), "nohd" if gu else "", run=None if gu else "Before you go")

        bu, bp = self.img("back", "Back cover", 2000, full=True, vignette=.1, fade_top=.6, fade_bottom=.5)
        cred = (f'<section class="flow wcred"><h2 class="th" style="font-size:30pt">Credits</h2>{self.cr.html()}<h3>Data and maps</h3><p>Trails and places: OpenStreetMap contributors (ODbL), as mapped on Bro Knows A Trail. '
                f'Wildlife records: iNaturalist. Relief: Mapzen terrain tiles (SRTM, GMTED). Type: Anton, DM Serif Display, Montserrat and Archivo (SIL Open Font License). Check conditions locally before you set out; trails, permits and opening dates change.</p></section>')
        back = (f'<section class="page bk">' + (f'<img class="ab" style="top:0;left:0;width:210mm;height:297mm" src="{bu}">' if bu else "") + f'<div class="ab onp" style="left:13mm;top:18mm;width:170mm"><h2 class="th" style="font-size:{34 if self.face == "wide" else 50}pt">{m["back_h"]}</h2><p class="pt">{E(m["back_s"])}</p></div>'
                f'<div class="ab onp q" style="left:13mm;bottom:20mm">{R.qr(self.url, 30)}<span>{E(self.url.replace("https://", ""))}</span></div>' + (f'<p class="ab onp cr" style="right:13mm;bottom:20mm;width:90mm;text-align:right">{self.cr_(bp)}</p>' if bp else "")
                + f'<div class="tft onp"><span>Bro Knows A Trail · {E(self.title)}</span><span>{E(R.EDITION)}</span></div></section>')
        tf = "none" if self.face == "serif" else "uppercase"
        css = CSS.replace("ACC2", self.acc2).replace("ACC", self.acc).replace("FFACE", {"anton": "Anton", "serif": "DMSerif", "wide": "Montserrat"}[self.face]).replace("FWT", "900" if self.face == "wide" else "400").replace("TFORM", tf)
        base = onecover.CSS + storycover.CSS + W.CSS + mod.CSS
        css = (base + css).replace("APPDIR", R.HERE).replace("PAPERURI", R.film.paper_uri(R.CACHE))
        return R.to_pdf(R.page_doc(self.title, p1 + p2 + p3 + p4 + ch + pl + p5 + p6 + p7 + p8 + cred + back, magpages.CSS3 + css))


CSS = """
.tp{background:url(PAPERURI) #EFE6D2;background-size:120mm;padding:12mm 13mm 0;color:#241C1A;font-family:Archivo}
.tp.dk{background:#171311;color:#F4ECD8}
.ab{position:absolute;margin:0}.tp img,.bk img{object-fit:cover;display:block}
.th{font-family:FFACE!important;font-weight:FWT!important;line-height:1;text-transform:TFORM;margin:0 0 2.5mm;letter-spacing:0;color:#241C1A}
.dk .th,.onp .th{color:#F4ECD8}
.trun{display:flex;justify-content:space-between;font:700 6pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#6a5b4a;border-bottom:.25mm solid #241C1A;padding-bottom:1.6mm;margin-bottom:6mm}
.dk .trun{color:#b8aa92;border-color:#5a4c3e}
.tft{position:absolute;left:13mm;right:13mm;bottom:7mm;display:flex;justify-content:space-between;font:700 5.6pt Montserrat;letter-spacing:.18em;text-transform:uppercase;color:#6a5b4a}
.dk .tft,.onph .tft,.tft.onp{color:#F4ECD8}.rightft .tft{left:88mm;letter-spacing:.08em;white-space:nowrap}
.tft b{font:400 9pt Anton;letter-spacing:0}
.tk{font:800 6.8pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:ACC;margin:0 0 2mm}
.onp .tk{color:ACC2}
.td{font:italic 11.5pt/1.32 DMSerifI;color:#4a3f37;margin:0 0 4mm;max-width:172mm}.dk .td{color:#cfc2aa}
.cr{font-size:5.6pt;line-height:1.35;color:#6a5b4a;margin:1.5mm 0 0}.cr i,.tp figcaption i{font-style:normal;opacity:.8;margin-left:1.6mm}
.onp .cr,.onp.cr{color:#E6DCC2}.cr.vb{background:rgba(23,19,17,.62);color:#F4ECD8;padding:.9mm 2mm}
.tp figure{margin:0}.tp figcaption{font-size:5.6pt;line-height:1.35;color:#6a5b4a;margin-top:1.2mm}
.two{display:flex;gap:4mm}.two figure{flex:1;min-width:0}.h82 img{width:100%;height:82mm}.h58 img{width:66mm;height:58mm}
.g1{margin-top:4mm}.g2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4.4mm 6mm;align-content:start}.g3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:4mm 5.5mm}
.rt{border-top:.4mm solid #241C1A;padding-top:1.6mm;min-width:0}.g1 .rt{padding-bottom:3mm}
.rt h4{font:700 9.6pt/1.15 Archivo;margin:0 0 .8mm}.rt h4 em{font:800 6.4pt Montserrat;color:#F4ECD8;border-radius:3mm;padding:.5mm 1.5mm;margin-right:1.5mm;vertical-align:.3mm}
.rt p{font-size:7.9pt;line-height:1.38;margin:0;color:#3a2f28}.rt .f{font:700 6.3pt/1.4 Montserrat;color:ACC;margin-bottom:.7mm}
.panel{background:#EFE6D2;padding:7mm 7mm 6mm}.pin{display:flex;gap:6mm}.pin>div:first-child{flex:none;width:62mm}.pin .g2{flex:none;width:104mm;grid-template-columns:49.5mm 49.5mm}
.pt{font-size:11pt;line-height:1.5;margin:0;max-width:165mm}.onp .pt{color:#F4ECD8}.tp div[style*=center] .pt{margin:0 auto}
.ed{margin-top:4mm}.ed p{font-size:10.6pt;line-height:1.52;margin:0 0 3mm}.ed .dc{float:left;font:400 44pt/1 FFACE;color:ACC;height:15mm;margin:.6mm 2.4mm 0 0}
.toc{list-style:none;margin:0;padding:0;columns:3;column-gap:6mm}.toc li{display:flex;gap:2.4mm;border-top:.2mm solid #b9ab8d;padding:1.5mm 0;font:600 8pt/1.2 Archivo;break-inside:avoid}.toc b{font:400 10pt Anton;color:ACC;width:6mm;flex:none}.toc span{flex:1;min-width:0}
.ks{display:grid;grid-template-columns:repeat(3,1fr);gap:4mm 6mm;margin:3mm 0 7mm}.ks div{border-top:.6mm solid ACC;padding-top:2mm}.ks b{display:block;font:400 25pt/1 Anton}.ks span{font:600 8pt Archivo;color:#4a3f37}
.se{display:grid;grid-template-columns:repeat(12,1fr);gap:1.2mm}.se div{height:13mm;text-align:center;padding-top:2.6mm;background:#dccfb2;color:#4a3f37}.se b{display:block;font:800 7pt Montserrat}.se span{font-size:6.2pt}.se .s2{background:ACC;color:#F4ECD8}.se .s1{background:ACC2;color:#241C1A}
.brh{display:flex;font:700 6pt Montserrat;color:#6a5b4a}.brh span{width:64mm}.brh span+span{width:62mm}
.br{display:flex;align-items:center;gap:2mm;border-top:.15mm solid #cbbf9f;font-size:8pt}.br span{width:62mm;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.br i{width:44mm;height:3.4mm;background:#e0d5bb;display:block}.br u{display:block;height:3.4mm;background:ACC}.br u.g{background:ACC2}.br b{width:13mm;font:700 7pt Montserrat;text-align:right;margin-right:1mm}
.mh{display:flex;align-items:baseline;gap:7mm}.mh .td{margin:0;font-size:10.2pt}.key{columns:4;column-gap:5mm;font-size:7pt}.key div{display:flex;gap:1.5mm;padding:.75mm 0;border-bottom:.12mm solid #cbbf9f;break-inside:avoid}.key b{font:400 8.4pt Anton;color:ACC;width:5mm;flex:none}.key span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pf{border-top:.35mm solid #241C1A;padding-top:1.5mm;margin-bottom:1.5mm}.pf>div{display:flex;justify-content:space-between}.pf b{font:700 10pt Archivo}.pf span{font:700 6.4pt Montserrat;color:#4a3f37}
.wl{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:5mm 6mm}.wl img{width:100%;height:48mm}.wl h4{font:400 14pt/1.05 FFACE;font-weight:FWT;margin:2mm 0 .3mm;color:#F4ECD8}.wl i{font:italic 8.6pt DMSerifI;color:ACC2}.wl p{font-size:8.2pt;line-height:1.4;margin:.6mm 0 0;color:#e0d5bb}
.tr{margin-top:2mm}.tc{border-top:1.2mm solid ACC;padding-top:2mm}.tc span{font:800 6.4pt Montserrat;letter-spacing:.1em;text-transform:uppercase;color:ACC}.tc h4,.nt h4,.rl h4{font:700 12pt/1.15 Archivo;margin:.8mm 0 1mm}.tc p,.nt p,.rl p{font-size:9pt;line-height:1.45;margin:0}.tc u{display:block;text-decoration:none;font:700 6.6pt Montserrat;color:#6a5b4a;margin-top:1.4mm}
.wide{margin-top:6mm!important}.wide img{width:184mm;height:80mm}.nts.big p,.rl.big p{font-size:10.6pt}.nts.big h4,.rl.big h4{font-size:14pt}.nts.big{gap:8mm}.rl.big{gap:8mm 8mm;margin-top:5mm}
.rl{margin-top:3mm}.rl>div{border-top:.4mm solid #241C1A;padding-top:1.8mm}
.so{display:flex;gap:4mm;margin-top:8mm}.so div{flex:1;background:ACC;color:#F4ECD8;padding:3.5mm 4mm}.so b{display:block;font:400 25pt/1.05 Anton}.so span{font:600 7.6pt Archivo}
.wcred ol.credits{font-size:7pt!important;line-height:1.5!important}.wcred p{font-size:7.6pt!important;line-height:1.5!important}.wcred h3{font-size:12pt!important;margin:5mm 0 2mm}
.bk{background:#241C1A}.bk .q{color:#F4ECD8;font:600 7.4pt Montserrat}.bk .q .qr{background:#F4ECD8;padding:1.5mm;margin-bottom:2mm}
"""

if __name__ == "__main__":
    sys.stdout.buffer.write(Book(sys.argv[1]).build())
