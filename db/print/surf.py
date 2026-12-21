"""Surf and beaches books: one per surf region (Sri Lanka first). Same paper, fonts, photo grade and credits as the trail guides.

    python -I /app/surf.py region sri-lanka <issue>  > book.pdf

Data: api.print_surf (surf.sql). Photos: Wikimedia Commons pictures near each spot, through the same filters as the trail books,
and never a photo another book in the library already printed (photo_claims.json).
"""
import math, re, sys

sys.path.insert(0, "/app")
import render as R
import magpages
import wild as W
from maps import View, esc, INK, GREEN, MUSTARD
import maps

MON = W.MON
SURF_SITE = R.SITE + "/surf/"
COAST = {"Ampara": "East", "Galle": "South-west", "Matara": "South", "Hambantota": "South"}
AREA_TITLE = {"Galle": "Hikkaduwa to Ahangama", "Matara": "Weligama, Midigama and Mirissa", "Hambantota": "Tangalle",
              "Ampara": "Arugam Bay and the east"}
BEACHY = re.compile(r"beach|bay|surf|wave|sea|coast|reef|point|sunset|sunrise|lagoon|shore|ocean|rock|cove|palm|coconut|stilt|fishermen|"
                    r"hikkaduwa|weligama|mirissa|midigama|arugam|hiriketiya|unawatuna|koggala|ahangama|tangalle|okanda|pottuvil|polhena|matara|galle", re.I)
NOT_BEACH = re.compile(r"college|school|institute|temple|church|mosque|hotel|resort|villa|restaurant|cafe|shop|street|road|station|office|"
                       r"bank|hospital|building|house|market|bus|train|kovil|dagoba|stupa|statue|museum|fort\b|lighthouse|interior|room", re.I)
EMER = magpages.EMERGENCY.get("Sri Lanka")


def dirname(deg):
    return ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][int(((deg or 0) % 360 + 22.5) // 45) % 8]


def compass(swell, face, size=16):
    """Swell arrow (where the waves come from) over a circle; tick for the way the beach faces."""
    c = size / 2; r = c - 1.2
    a = math.radians(swell or 0); f = math.radians(face or 0)
    sx, sy = c + r * math.sin(a), c - r * math.cos(a)
    fx, fy = c + r * math.sin(f), c - r * math.cos(f)
    return (f'<svg width="{size}mm" height="{size}mm" viewBox="0 0 {size} {size}"><circle cx="{c}" cy="{c}" r="{r}" fill="none" stroke="#7A6A58" stroke-width=".25"/>'
            f'<text x="{c}" y="1.6" text-anchor="middle" font-family="Montserrat" font-weight="700" font-size="1.6" fill="#7A6A58">N</text>'
            f'<line x1="{sx:.2f}" y1="{sy:.2f}" x2="{c}" y2="{c}" stroke="#B3242B" stroke-width=".7"/>'
            f'<circle cx="{c}" cy="{c}" r=".9" fill="#B3242B"/>'
            f'<line x1="{c}" y1="{c}" x2="{fx:.2f}" y2="{fy:.2f}" stroke="#3E4129" stroke-width=".4" stroke-dasharray=".8 .5"/></svg>')


def season_strip(m, w=60):
    m = m or [0] * 12
    cw = w / 12
    cells = "".join(f'<rect x="{i * cw:.2f}" y="0" width="{cw - .4:.2f}" height="3" fill="{["#DDD2B1", "#E9B45A", "#B3242B"][v]}"/>'
                    f'<text x="{i * cw + cw / 2:.2f}" y="5.6" text-anchor="middle" font-family="Montserrat" font-size="1.7" fill="#7A6A58">{MON[i][0]}</text>'
                    for i, v in enumerate(m))
    return f'<svg width="{w}mm" height="6.4mm" viewBox="0 0 {w} 6.4">{cells}</svg>'


def best_months(m):
    m = m or []
    good = [i for i, v in enumerate(m) if v == 2]
    if not good:
        return "—"
    # runs, wrapping round the year
    runs, start = [], None
    order = list(range(12))
    for i in order:
        if i in good and start is None:
            start = i
        if start is not None and (i not in good or i == 11):
            end = i if i in good else i - 1
            runs.append([start, end]); start = None
    if len(runs) > 1 and runs[0][0] == 0 and runs[-1][1] == 11:
        runs[0][0] = runs[-1][0]; runs.pop()
    return ", ".join(MON[a] if a == b else f"{MON[a]}–{MON[b]}" for a, b in runs)


def spot_map(spots, w, h, numbered=True, pad=0.25, cid="sm", min_span=0.12):
    xs = [s["lon"] for s in spots]; ys = [s["lat"] for s in spots]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    span = max(max(xs) - min(xs), (max(ys) - min(ys)) * w / h, min_span) * (1 + pad)
    view = View([cx - span / 2, cy - span * h / w / 2, cx + span / 2, cy + span * h / w / 2], w, h, pad=0)
    lay = ""
    placed = []
    for i, s in enumerate(spots, 1):
        x, y = view.pt(s["lon"], s["lat"])
        lay += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.1" fill="#B3242B" stroke="#F4ECD8" stroke-width=".4"/>'
        if numbered:
            lay += f'<text x="{x:.2f}" y="{y + .75:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="2.1" fill="#F4ECD8">{i}</text>'
        placed.append((x, y))
    return maps.map_svg(view, px_per_mm=5, exag=2.0, contours=False, parks=[], layers=lay, cid=cid, max_z=12)


def island_map(r, spots, w=120, h=168):
    lay = ""
    view = View([79.45, 5.75, 82.05, 9.95], w, h, pad=0.02)
    for s in spots:
        x, y = view.pt(s["lon"], s["lat"])
        col = "#B3242B" if COAST.get(s["area"]) != "East" else "#2C6E7F"
        lay += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="1.5" fill="{col}" stroke="#F4ECD8" stroke-width=".3"/>'
    return maps.map_svg(view, px_per_mm=4, exag=2.2, contours=False, parks=[], layers=lay, cid="im", max_z=10)


CSS = """
.ssc{display:grid;grid-template-columns:1fr 1fr;gap:4mm 6mm}
.ssc .card{border-top:.5mm solid #241C1A;padding-top:2mm;display:flex;gap:3mm;break-inside:avoid;min-width:0}
.ssc .card .t{flex:1;min-width:0}
.ssc h4{font:400 13pt Anton;text-transform:uppercase;margin:0 0 .6mm;letter-spacing:.01em}
.ssc h4 i{font:normal 400 10pt Anton;color:#B3242B;margin-right:1.6mm}
.ssc .chips{font:700 5.8pt Montserrat;letter-spacing:.12em;text-transform:uppercase;color:#4a3f37;margin-bottom:1mm}
.ssc p{margin:0;font-size:8.4pt;line-height:1.4}
.ssc .bm{font-size:7pt;color:#7A6A58;margin-top:1mm}
.sreg{display:flex;gap:6mm;margin-bottom:5mm}
.sreg .m{flex:none}
.sreg .ph{flex:1;min-width:0;display:flex;flex-direction:column;gap:3mm}
.sreg .ph img{width:100%;height:46mm;object-fit:cover;display:block}
.sreg .ph p{font-size:5.6pt;color:#7A6A58;margin:-2mm 0 0}
.sfind{width:100%;border-collapse:collapse;font-size:7.1pt}
.sfind th{font:700 5.8pt Montserrat;letter-spacing:.16em;text-transform:uppercase;color:#7A6A58;text-align:left;border-bottom:.3mm solid #241C1A;padding:1mm}
.sfind td{border-bottom:.15mm solid #d6cbb0;padding:.45mm 1mm;vertical-align:middle}
.sfind td.n{font:400 10pt Anton;color:#B3242B;width:7mm}
.sfind tr.g td{font:400 12pt Anton;text-transform:uppercase;color:#241C1A;padding-top:2.2mm;border-bottom:.3mm solid #241C1A}
.lvl{display:inline-block;font:800 5.4pt Montserrat;letter-spacing:.1em;color:#F4ECD8;padding:.4mm 1.2mm;border-radius:.6mm;text-transform:uppercase}
.lvl.beginner{background:#4C8B68}.lvl.intermediate{background:#D9772B}.lvl.advanced{background:#8E1B1B}
.two{display:flex;gap:7mm}
.two>div{flex:1;min-width:0}
.coast{border-top:.6mm solid #241C1A;padding-top:2mm;margin-bottom:4mm}
.coast h4{font:400 16pt Anton;text-transform:uppercase;margin:0}
.coast p{font-size:9pt;margin:1mm 0 2mm}
.sfacts{display:grid;grid-template-columns:1fr 1fr;gap:3mm 6mm;margin-top:3mm}
.sfacts div{border-top:.3mm solid #241C1A;padding-top:1.5mm;font-size:8.6pt}
.sfacts b{display:block;font:700 5.8pt Montserrat;letter-spacing:.18em;text-transform:uppercase;color:#7A6A58}
.schools{columns:2;column-gap:8mm;font-size:8.6pt}
.schools div{break-inside:avoid;border-bottom:.15mm solid #d6cbb0;padding:1.4mm 0}
.schools b{font-weight:700}.schools span{color:#4a3f37;font-size:7.4pt}
"""


def photo_ok(ph):
    t = ph.get("title") or ""
    if not ph.get("thumb", "").startswith("http") or R.BAD_PHOTO.search(t + ph["thumb"]) or NOT_BEACH.search(t) or W.R.ESSAY_BAD.search(t):
        return False
    if R.claimed(ph):
        return False
    return bool(BEACHY.search(t)) or R.unscored_ok(ph)


def surf_book(reg, issue=1):
    r = R.api("print_surf", reg=reg)
    if not r:
        raise R.NotFound()
    slug = f"surf-{reg}"
    R.SKIP_NOW[:] = R.COVER_SKIP.get(slug, [])
    R.CLAIMED.clear(); R.CLAIMED.update(re.sub(r"[-_\s]", "", fn) for fn, o in R.OWNERS.items() if o != slug)
    name = r["name"]; spots = r["spots"]; cr = R.Credits(); used = set()
    url = f"{SURF_SITE}#r/{reg}"
    W.PARK_SHORT[0] = name

    def take(ph, px=1400, where="", **kw):
        if not ph or ph["thumb"] in used or not photo_ok(ph):
            return None
        u = R.photo_uri(ph["thumb"], px, **kw)
        if u:
            used.add(ph["thumb"]); cr.add(ph, where)
        return u

    def cover_ok(ph):
        im = R.photo_img(ph["thumb"], 300)
        if im is None:
            return False
        import numpy as np
        g = np.asarray(im.convert("L"), np.float32) / 255
        return float(np.abs(np.diff(g, axis=1)).mean()) > 0.012

    # cover: a wave or beach from the most famous spots first
    order = sorted(spots, key=lambda s: (not s.get("featured"), s["level"] == "beginner"))
    cov_u = cov_ph = None
    for s in order:
        for ph in s["photos"]:
            if photo_ok(ph) and re.search(r"wave|surf|point|bay|beach", ph.get("title") or "", re.I) and cover_ok(ph):
                cov_u = take(ph, 2200, "Cover", fade_top=.62, fade_bottom=.8)
                if cov_u:
                    cov_ph = ph; break
        if cov_u:
            break

    areas = []
    for s in spots:
        a = s["area"] if s["area"] != "Hambantota" else "Matara"   # one Tangalle spot joins the deep south
        if a not in areas:
            areas.append(a)
    # west to east along the coast: Galle, Matara, then the east
    areas.sort(key=lambda a: ["Galle", "Matara", "Ampara"].index(a) if a in ("Galle", "Matara", "Ampara") else 9)
    by_area = {a: [s for s in spots if (s["area"] if s["area"] != "Hambantota" else "Matara") == a] for a in areas}
    for a in areas:
        by_area[a].sort(key=lambda s: (-s["lat"], s["lon"]) if a == "Ampara" else (s["lon"], -s["lat"]))
    num = {}
    n = 0
    for a in areas:
        for s in by_area[a]:
            n += 1; num[s["slug"]] = n

    feats, feat_ph = [], {}
    for s in order:
        if len(feats) == 6:
            break
        for ph in s["photos"]:
            u = take(ph, 1800, s["name"], vignette=.1, fade_bottom=.75)
            if u:
                feats.append(s); feat_ph[s["slug"]] = (u, ph); break
    # pages
    beg = [s for s in spots if s["level"] == "beginner"]
    adv = [s for s in spots if s["level"] == "advanced"]
    lines = "".join(f'<li><b>{esc(t)}</b><span>{esc(sub)}</span></li>' for t, sub in (
        ("Two coasts", "Nov–Apr south · May–Oct east"), (f"{len(spots)} breaks", "reefs, points and beaches"), (f"{len(beg)} for learners", "where to start")))
    p1 = (f'<section class="page wcover">' + (f'<img class="bg" src="{cov_u}">' if cov_u else "")
          + f'<img class="logo" src="file://{R.BRAND}/logo-cream.svg">'
          f'<div class="dl">Surf and beaches · No. {issue:02d}<br>Indian Ocean</div>'
          f'<div class="mast"><small>Surf and beaches of</small><b style="font-size:{magpages.fit_pt(name.upper(), 186, 92, "anton", lines=2):.0f}pt">{esc(name)}</b></div>'
          f'<p class="tag">Where to surf on both coasts, month by month: {len(spots)} breaks from Hikkaduwa to Okanda.</p><ol>{lines}</ol>'
          f'<p class="cr">{R.credit_line(cov_ph)}</p>'
          f'<div class="ft"><span>{esc(R.EDITION)} · free edition</span><span>{esc(url.replace("https://", ""))}</span></div></section>')

    # editor
    ed = [
        "Sri Lanka has surf all year, just never on both coasts at once. From November to April the north-east monsoon blows "
        "offshore on the south and west, and the reefs from Hikkaduwa round to Tangalle get clean groundswell from the Southern Ocean. "
        "From May to October the wind turns, the south goes onshore and messy, and the right-hand points around Arugam Bay come alive.",
        "Travelling surfers on the overland road found Hikkaduwa's reef in the late 1960s, and Arugam Bay's main point became famous "
        "in the decade after. After the 2004 tsunami, surf schools and guesthouses were a large part of how both coasts rebuilt.",
        f"This issue covers {len(spots)} breaks: {len(beg)} gentle enough to learn on, {len(adv)} for experienced surfers only, and the rest "
        "somewhere between. Each one has its best months, tide and swell direction. Read the safety page before you paddle out over reef.",
    ]
    ed_html = ""
    for s in order:
        for ph in s["photos"][1:]:
            u = take(ph, 1400, f"From the editor · {s['name']}", vignette=.08)
            if u:
                ed_html = f'<figure class="wedimg2"><img src="{u}"><figcaption>{esc(R.tidy_title(ph.get("title")))}. {R.credit_line(ph)}</figcaption></figure>'
                break
        if ed_html:
            break
    pg = 3
    toc = [(pg, "Two coasts, two seasons"), (pg + 1, "Every break")]
    pg += 2
    area_pages = {}
    for a in areas:
        k = 2 if len(by_area[a]) > 10 else 1
        area_pages[a] = (pg, k); toc.append((pg, AREA_TITLE.get(a, a))); pg += k
    feat_start = pg
    for i, s in enumerate(feats):
        toc.append((pg + i, s["name"]))
    pg += len(feats)
    toc += [(pg, "Learning to surf"), (pg + 1, "Before you paddle out")]
    tocli = "".join(f"<li><b>{n_}</b><span>{esc(t)}</span></li>" for n_, t in toc)
    body = "".join(f"<p>{magpages.dropcap(x) if i == 0 else esc(x)}</p>" for i, x in enumerate(ed))
    p2 = (f'<section class="page wpage">{W.runhead(name, "From the editor")}<p class="wkick">Surf and beaches · {esc(name)}</p>'
          f'<h2 class="wh">One island, two seasons</h2><div class="wed"><div class="l">{body}{ed_html}</div>'
          f'<div class="r"><p class="wkick">Inside this issue</p><ol class="wtoc">{tocli}</ol></div></div>{foot(name, 2)}</section>')

    # two coasts
    south = [s for s in spots if COAST.get(s["area"]) != "East"]; east = [s for s in spots if COAST.get(s["area"]) == "East"]
    def coast_months(xs):
        return [max(s["seasons"][i] if s.get("seasons") else 0 for s in xs) for i in range(12)]
    p3 = (f'<section class="page wpage">{W.runhead(name, "Two coasts")}<h2 class="wh">Two coasts, two seasons</h2>'
          f'<div class="two"><div style="flex:none;width:120mm">{island_map(r, spots)}</div><div>'
          f'<div class="coast"><h4 style="color:#B3242B">South and west</h4><p>{len(south)} breaks from Hikkaduwa to Tangalle. Offshore and clean from November to April.</p>{season_strip(coast_months(south), 56)}</div>'
          f'<div class="coast"><h4 style="color:#2C6E7F">East</h4><p>{len(east)} breaks around Arugam Bay, Pottuvil and Okanda. Best from May to October.</p>{season_strip(coast_months(east), 56)}</div>'
          f'<p class="wnote">Red: best months. Amber: rideable, less reliable. The dots on the map are every break in this issue.</p>'
          f'</div></div><div class="sfacts">'
          + "".join(f"<div><b>{esc(k)}</b>{esc(v)}</div>" for k, v in (("Water", f"{r.get('water') or ''}, warm all year"),
                     ("What to wear", "Boardshorts or a swimsuit and a long-sleeved rash vest. Reef booties help on the shallow reefs."),
                     ("Typical swell", "1 to 2.5 m groundswell from the south-west, south and south-east, with long periods of 11 to 17 seconds."),
                     ("Getting between coasts", "Galle to Arugam Bay is about 300 km, most of a day by road through Ella or along the south coast."))) +
          f'</div>{foot(name, 3)}</section>')

    # every break
    rows = ""
    for a in areas:
        rows += f'<tr class="g"><td colspan="7">{esc(AREA_TITLE.get(a, a))}</td></tr>'
        for s in by_area[a]:
            rows += (f'<tr><td class="n">{num[s["slug"]]}</td><td><b>{esc(s["name"])}</b></td><td>{esc(s["break"])}</td>'
                     f'<td><span class="lvl {esc(s["level"])}">{esc(s["level"])}</span></td><td>{esc(s["tide"])}</td>'
                     f'<td>{dirname(s["swell"])}</td><td>{esc(best_months(s.get("seasons")))}</td></tr>')
    p4 = (f'<section class="page wpage">{W.runhead(name, "Every break")}<h2 class="wh">Every break</h2>'
          f'<table class="sfind"><thead><tr><th></th><th>Break</th><th>Type</th><th>Level</th><th>Tide</th><th>Swell</th><th>Best</th></tr></thead>'
          f'<tbody>{rows}</tbody></table>{foot(name, 4)}</section>')

    # area pages
    apages = []
    for a in areas:
        xs = by_area[a]; start, k = area_pages[a]
        phs = []
        for s in xs:
            for ph in s["photos"]:
                if len(phs) >= 2:
                    break
                u = take(ph, 1000, f"{AREA_TITLE.get(a, a)} · {s['name']}", vignette=.06)
                if u:
                    phs.append((u, ph, s)); break
        def card(s):
            return (f'<div class="card"><div>{compass(s["swell"], s["face"])}</div><div class="t"><h4><i>{num[s["slug"]]}</i>{esc(s["name"])}</h4>'
                    f'<div class="chips"><span class="lvl {esc(s["level"])}">{esc(s["level"])}</span> {esc(s["break"])} · {esc(s["tide"])} tide · swell {dirname(s["swell"])}</div>'
                    f'<p>{esc(s.get("note") or "")}</p><div class="bm">Best: {esc(best_months(s.get("seasons")))}</div></div></div>')
        per = math.ceil(len(xs) / k)
        for j in range(k):
            chunk = xs[j * per:(j + 1) * per]
            head = ""
            if j == 0:
                ph_html = "".join(f'<img src="{u}"><p>{esc(R.tidy_title(ph.get("title")))}. {R.credit_line(ph)}</p>' for u, ph, s in phs)
                head = (f'<div class="sreg"><div class="m">{spot_map(xs, 100, 100 if phs else 70, cid=f"a{start}")}</div><div class="ph">{ph_html}</div></div>')
            apages.append(f'<section class="page wpage">{W.runhead(name, AREA_TITLE.get(a, a))}<h2 class="wh">{esc(AREA_TITLE.get(a, a))}</h2>'
                          f'{head}<div class="ssc">{"".join(card(s) for s in chunk)}</div>{foot(name, start + j)}</section>')

    # feature pages: the best-known breaks, full photo
    fpages = []
    for i, s in enumerate(feats):
        u, ph_ = feat_ph[s["slug"]]
        dl = "".join(f"<dt>{esc(k_)}</dt><dd>{esc(v)}</dd>" for k_, v in (("Break", s["break"]), ("Level", s["level"]), ("Tide", s["tide"]),
                     ("Swell", f'{dirname(s["swell"])} ({s["swell"]}°)'), ("Faces", f'{dirname(s["face"])}'), ("Best months", best_months(s.get("seasons")))))
        fpages.append(f'<section class="page wbig">' + (f'<img class="hero" src="{u}">' if u else "") + ''
                      f'<div class="num">{feat_start + i:02d}</div>' + (f'<p class="cap">{R.credit_line(ph_)}</p>' if ph_ else "")
                      + f'<div class="txt"><h2>{esc(s["name"])}</h2><p class="sci">{esc(AREA_TITLE.get(s["area"], s["area"]))}</p>'
                      f'<div class="cols"><p>{esc(s.get("note") or "")} {esc(extra_line(s))}</p><dl>{dl}</dl></div></div>'
                      f'<div class="ft"><span>Bro Knows A Trail · Surf and beaches · {esc(name)}</span><span>{feat_start + i}</span></div></section>')

    # learning
    def near(c):
        s = min(spots, key=lambda s: (s["lat"] - c["lat"]) ** 2 + (s["lon"] - c["lon"]) ** 2)
        return s["name"]
    sch = "".join(f'<div><b>{esc(c["name"])}</b> <span>· {esc(c["kind"])} near {esc(near(c))}{" · " + esc(", ".join(c["services"])) if c.get("services") else ""}</span></div>'
                  for c in sorted(r.get("schools") or [], key=lambda c: near(c)))
    bl = "".join(f'<div class="card"><div>{compass(s["swell"], s["face"])}</div><div class="t"><h4><i>{num[s["slug"]]}</i>{esc(s["name"])}</h4>'
                 f'<p>{esc(s.get("note") or "")}</p><div class="bm">Best: {esc(best_months(s.get("seasons")))}</div></div></div>' for s in beg)
    pg_learn = feat_start + len(feats)
    p_learn = (f'<section class="page wpage">{W.runhead(name, "Learning to surf")}<h2 class="wh">Learning to surf</h2>'
               f'<p class="wdek">Start on sand, not reef. These {len(beg)} breaks have soft waves over a sandy bottom or a sheltered bay, and most have boards for hire on the beach.</p>'
               f'<div class="ssc">{bl}</div>'
               + (f'<p class="wkick" style="margin-top:6mm">Surf schools and board hire on the map</p><div class="schools">{sch}</div>'
                  f'<p class="wnote">From OpenStreetMap. Places open and close: check before you go.</p>' if sch else "")
               + f'{foot(name, pg_learn)}</section>')

    # safety
    rules = [("Reef cuts", "Most breaks on the south coast are over coral and rock. Wear booties, fall flat, never dive. Clean every cut the same day: they get infected fast in the heat."),
             ("Sea urchins", "Thick on the shallow reefs at Hikkaduwa, Midigama and Mirissa. Walk out on the sand channels, not across the reef."),
             ("Rip currents", "Strongest on open beaches in the off-season. If one takes you, paddle across it, parallel to the beach, then come in."),
             ("Wrong-season shorebreak", "When the monsoon wind is onshore the beaches dump hard on the sand. Swim and surf on the other coast."),
             ("Crocodiles", "Mugger crocodiles live in the lagoons near Arugam Bay. Don't paddle near the lagoon mouths after rain or at dusk."),
             ("Sun", "The sun is overhead much of the year. Rash vest, zinc, and surf early or late; the wind is usually best then too.")]
    rl = "".join(f"<div><h5>{esc(h)}</h5>{esc(t)}</div>" for h, t in rules)
    sos = "".join(f"<div><b>{esc(num_)}</b><span>{esc(what)}</span></div>" for num_, what in (EMER or [])[:3]) if EMER else ""
    p_safe = (f'<section class="page wpage">{W.runhead(name, "Before you paddle out")}<h2 class="wh">Before you paddle out</h2>'
              f'<p class="wdek">Surf with someone, know where the channel is, and ask the locals before you paddle out at a new break.</p>'
              f'<div class="wrules">{rl}</div><div class="wsos">{sos}</div>{foot(name, pg_learn + 1)}</section>')

    cred = (f'<section class="flow wcred">{W.runhead(name, "Credits")}<h2 class="wh">Credits</h2>{cr.html()}'
            f'<h3>Data</h3><p>Surf breaks, seasons and notes: Bro Knows A Spot surf map. Surf schools and coastline © OpenStreetMap contributors (ODbL). '
            f'Terrain: Mapzen terrain tiles on AWS Open Data. Photographs: Wikimedia Commons, each credited above.</p></section>')
    back_u = back_ph = None
    for s in reversed(order):
        for ph in s["photos"]:
            u = take(ph, 1800, f"Back cover · {s['name']}", vignette=.1)
            if u:
                back_u, back_ph = u, ph; break
        if back_u:
            break
    back = (f'<section class="page wback">' + (f'<img class="bg" src="{back_u}">' if back_u else "") + '<div class="wash"></div>'
            f'<h2>Today\'s<br>surf, live.</h2><p class="s">Every break in {esc(name)} on the surf map, with this week\'s swell and wind. Free, no sign-up.</p>'
            f'<div class="q">{R.qr(url, 30)}{esc(url.replace("https://", ""))}</div>'
            + (f'<p class="cr">{R.credit_line(back_ph)}</p>' if back_ph else "")
            + f'<div class="ft"><span>Bro Knows A Trail · Surf and beaches</span><span>{esc(R.EDITION)}</span></div></section>')

    css = (W.CSS + CSS).replace("APPDIR", R.HERE).replace("PAPERURI", R.film.paper_uri(R.CACHE))
    return R.to_pdf(R.page_doc(f"{name} · Surf and beaches", p1 + p2 + p3 + p4 + "".join(apages) + "".join(fpages) + p_learn + p_safe + cred + back,
                               magpages.CSS3 + css))


def extra_line(s):
    lv = {"beginner": "Good for learning when it is small.", "intermediate": "Best for surfers who can already turn and read a line-up.",
          "advanced": "For experienced surfers only: shallow, fast or both."}.get(s["level"], "")
    return lv


def foot(name, n):
    return f'<div class="wfoot"><span>Bro Knows A Trail · Surf and beaches · {esc(name)}</span><span>{n}</span></div>'


if __name__ == "__main__":
    kind, key = sys.argv[1], sys.argv[2]
    out = {"region": lambda: surf_book(key, int(sys.argv[3]) if len(sys.argv) > 3 else 1)}[kind]()
    sys.stdout.buffer.write(out)
