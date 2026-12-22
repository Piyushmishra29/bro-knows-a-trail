"""Story covers (#114): one cover per state, built from what that state's trails are about.

Layout rules learned from ~800 photo-era magazine covers (1960-2026), not their branding:
  * the masthead and top rule never change; everything under them does
  * one story per issue: a short headline about the place, not just its name; small connecting words small,
    the key word huge
  * the headline's typeface follows the story (condensed caps, a big serif, or wide-spaced caps)
  * type sits where the photo is quiet, and its colour is often pulled from the photo
  * secondary cover lines stay small, with page numbers
"""
import base64, html, os, re
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
esc = html.escape
CREAM, INK, MUSTARD, TOMATO = "#F4ECD8", "#241C1A", "#F2A91E", "#B3242B"

# ---- the story: which theme the state's own trail names and numbers point to --------------------------
THEMES = [
    # key, name regex, headline pieces (small, BIG, small), font, deck
    ("passes", r"\b(la|pass|jot|gali|dhar)\b", ("The high", "PASSES", "of {name}"), "wide",
     "{n} treks, the highest at {high:,} m"),
    ("glacier", r"\b(glacier|base camp|bc|icefall)\b", ("Walking to the", "ICE", "{name}'s glacier trails"), "anton",
     "Base camps, moraines and {n} routes above the tree line"),
    ("lakes", r"\b(lake|tal|taal|tso|sar|kund|pokhari|cho)\b", ("Lakes above", "THE CLOUDS", "in {name}"), "serif",
     "{k} lake treks among {n} routes"),
    ("falls", r"\b(falls?|waterfall|jalpaat|jharna|kund|abbey|gundi)\b", ("Chasing", "WATERFALLS", "through {name}"), "serif",
     "{k} trails to falling water"),
    ("forts", r"\b(fort|qila|killa|durg|gad|garh|kot)\b", ("Climbing", "FORTS", "of {name}"), "anton",
     "{k} hill forts, one trail at a time"),
    ("caves", r"\b(cave|caves|gufa|guha)\b", ("Into the", "CAVES", "of {name}"), "anton", "{k} trails underground"),
    ("pilgrim", r"\b(temple|mandir|math|dham|yatra|parikrama|dargah|gompa|monastery|gurudwara|sahib)\b",
     ("On the", "PILGRIM TRAILS", "of {name}"), "serif", "{k} walks to temples, shrines and monasteries"),
    ("peaks", r"\b(peak|summit|top|parvatha|betta|gudde|malai|hill|mala|konda|dongar)\b", ("Summit", "FEVER", "in {name}"), "anton",
     "{k} climbs to the top, highest {high:,} m"),
    ("coast", r"\b(beach|coast|cliff|sea|bay|island|point)\b", ("Walking the", "COAST", "of {name}"), "wide",
     "{k} trails by the sea"),
    ("forest", r"\b(forest|jungle|wildlife|sanctuary|national park|shola|reserve|valley)\b", ("Deep in the", "FOREST", "{name}"), "serif",
     "{k} trails under the canopy"),
]


# Written per issue, like a magazine editor would. Real landmarks of each state; the numbers come from the data.
# (small line, BIG word, tail line, typeface)
EDITORS = {
    "Himachal Pradesh": ("Trekking the", "HIGH PASSES", "Himachal Pradesh", "wide"),
    "Maharashtra": ("Monsoon hikes up the", "FORTS", "of the Sahyadri, Maharashtra", "anton"),
    "Uttarakhand": ("Treks in", "GARHWAL & KUMAON", "Uttarakhand", "anton"),
    "Jammu and Kashmir": ("Walking to the", "Kashmir Lakes", "Jammu and Kashmir", "serif"),
    "Ladakh": ("Trekking above", "5,000 M", "Ladakh", "anton"),
    "Karnataka": ("Hikes in the", "Western Ghats", "Karnataka", "serif"),
    "Kerala": ("Tea estates and", "SHOLA", "forest trails in Kerala", "wide"),
    "Tamil Nadu": ("Walks in the", "Nilgiris", "Tamil Nadu", "serif"),
    "Odisha": ("Waterfalls of the", "EASTERN GHATS", "Odisha", "anton"),
    "Sikkim": ("Treks below", "Kangchenjunga", "Sikkim", "serif"),
    "Meghalaya": ("Hikes to the", "Waterfalls", "of the Khasi Hills, Meghalaya", "serif"),
    "Arunachal Pradesh": ("Trekking the", "FAR EAST", "Arunachal Pradesh", "anton"),
    "Andhra Pradesh": ("Hikes in the", "Nallamala", "Andhra Pradesh", "serif"),
    "Goa": ("Away from the", "BEACHES", "Goa's forest trails", "wide"),
    "Manipur": ("Day hikes in the", "HILLS", "of Manipur", "wide"),
    "Rajasthan": ("Forts and hills of the", "ARAVALLI", "Rajasthan", "anton"),
    "West Bengal": ("The trek to", "SANDAKPHU", "West Bengal", "wide"),
    "Gujarat": ("The steps up", "GIRNAR", "Gujarat", "anton"),
    "Telangana": ("Rocks and rivers of", "Telangana", "The Deccan and the Krishna", "serif"),
    "Uttar Pradesh": ("Walking the", "Pilgrim Routes", "Uttar Pradesh", "serif"),
    "Jharkhand": ("Waterfalls and", "FORESTS", "Jharkhand", "anton"),
    "Assam": ("Hills along the", "Brahmaputra", "Assam", "serif"),
    "Madhya Pradesh": ("Walks in", "CENTRAL INDIA", "Madhya Pradesh", "wide"),
    "Bihar": ("Caves and", "Hilltops", "Bihar", "serif"),
    "Haryana": ("Weekend hikes in the", "HILLS", "Haryana", "anton"),
    "Mizoram": ("The climb up", "Blue Mountain", "Mizoram", "serif"),
    "Andaman and Nicobar": ("Jungle walks on the", "Islands", "Andaman and Nicobar", "serif"),
    "Nagaland": ("The walk into", "DZUKOU", "Nagaland", "wide"),
    "Punjab": ("Short walks in", "PUNJAB", "", "anton"),
    "Chandigarh": ("Trails in the", "FOOTHILLS", "Chandigarh", "anton"),
    "Dadra and Nagar Haveli and Daman and Diu": ("Forest walks in", "DADRA", "Dadra and Nagar Haveli, Daman and Diu", "anton"),
    "Delhi": ("Nature trails on", "THE RIDGE", "Delhi", "anton"),
}


def story(name, lst, high, km=0):
    if name in EDITORS:
        sm, big, tail, font = EDITORS[name]
        bits = [f"{len(lst):,} trail{'s' if len(lst) != 1 else ''}"]
        if km: bits.append(f"{int(km):,} km")
        if high > 600: bits.append(f"highest {int(high):,} m")
        return dict(key="editor", small=sm, big=big, tail=tail, font=font, deck=" · ".join(bits))
    return story_from_names(name, lst, high)


def story_from_names(name, lst, high):
    names = [(x.get("name") or "").lower() for x in lst]
    best = None
    for key, rx, head, font, deck in THEMES:
        k = sum(1 for n in names if re.search(rx, n))
        if key == "passes" and high < 4200:
            k = 0
        if key == "glacier" and high < 3800:
            k = 0
        if key == "lakes" and high < 3000:
            head = ("Down to the", "LAKES", "of {name}")
        score = k / max(len(names), 1) * (1.4 if key in ("passes", "glacier", "forts", "caves") else 1.0)
        if k >= 2 and (best is None or score > best[0]):
            best = (score, key, head, font, deck, k)
    if best is None:
        return dict(key="trails", small="Out on the", big=f"TRAILS", tail=f"of {name}", font="anton",
                    deck=f"{len(lst)} walks, mapped and measured")
    _, key, head, font, deck, k = best
    f = dict(name=name, n=len(lst), high=int(high), k=k)
    return dict(key=key, small=head[0].format(**f), big=head[1].format(**f), tail=head[2].format(**f), font=font,
                deck=deck.format(**f))


# ---- the photo: where it is quiet, and which colour it can lend the headline -----------------------------
def analyse(im):
    """Busyness of 9 zones (3x3) and an accent colour pulled from the photo."""
    g = np.asarray(im.convert("L").resize((90, 128)), np.float32) / 255
    e = np.abs(np.diff(g, axis=1))[:-1, :] + np.abs(np.diff(g, axis=0))[:, :-1]
    zones = {}
    for r_, rn in enumerate(("top", "mid", "bottom")):
        for c_, cn in enumerate(("left", "centre", "right")):
            blk = e[r_ * 42:(r_ + 1) * 42, c_ * 29:(c_ + 1) * 29]
            lum = g[r_ * 42:(r_ + 1) * 42, c_ * 29:(c_ + 1) * 29]
            rgb = np.asarray(im.convert("RGB").resize((90, 128)), np.float32)[r_ * 42:(r_ + 1) * 42, c_ * 29:(c_ + 1) * 29]
            zones[(rn, cn)] = (float(blk.mean()), float(lum.mean()), rgb.reshape(-1, 3).mean(0))
    a = np.asarray(im.convert("RGB").resize((60, 80)), np.float32)
    mx, mn = a.max(2), a.min(2)
    sat = (mx - mn) / (mx + 1)
    m = (sat > np.percentile(sat, 92)) & (mx > 90)
    accent = None
    if m.sum() > 20:
        c = a[m].mean(0)
        # push it towards a printable, punchy version of itself
        c = np.clip((c - c.mean()) * 1.5 + c.mean() + 20, 0, 255)
        accent = "#%02X%02X%02X" % tuple(int(v) for v in c)
    return zones, accent


def placement(zones):
    """Where the headline goes: the quietest horizontal band, preferring top or bottom like a cover."""
    band = {rn: np.mean([zones[(rn, c)][0] for c in ("left", "centre", "right")]) for rn in ("top", "bottom")}
    band["top"] *= .85; band["bottom"] *= .9  # covers prefer the ends
    where = min(band, key=band.get)
    lum = np.mean([zones[(where, c)][1] for c in ("left", "centre", "right")])
    side = min(("left", "right"), key=lambda c: zones[(where, c)][0])
    return where, side, lum


def _rel(c):
    c = np.asarray(c, np.float32) / 255
    c = np.where(c <= .03928, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def contrast(hexc, rgb):
    a = _rel([int(hexc[i:i + 2], 16) for i in (1, 3, 5)]); b = _rel(rgb)
    return (max(a, b) + .05) / (min(a, b) + .05)


def pick_colour(cands, rgb, need=3.0):
    for c in cands:
        if c and contrast(c, rgb) >= need:
            return c
    return max((c for c in cands if c), key=lambda c: contrast(c, rgb))


def _lum(hexc):
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return .2126 * r + .7152 * g + .0722 * b


def _logo_path():
    for p in ("/brand/logo-cream.svg", os.path.join(HERE, "..", "web", "brand", "logo-cream.svg")):
        if os.path.exists(p):
            return p


def logo_uri(color):
    svg = open(_logo_path()).read().replace("#F2E9CE", color)
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def story_cover(R, ctx):
    name, r, feats = ctx["name"], ctx["r"], ctx["feats"]
    lst = r.get("list") or []
    high = max((x.get("max_ele") or 0 for x in lst), default=0)
    st = story(name, lst, high, r.get("km") or 0)
    no_n, ed = ctx["edition_no"], R.EDITION
    im, photo = ctx.get("cover_img"), (ctx["photos"][0] if ctx["photos"] else None)
    parts = []
    if photo and im is not None:
        zones, accent = analyse(im)  # noqa
        where, side, lum = placement(zones)
        faded = R.photo_uri(ctx["cover_thumb"], 2000, vignette=0.15, fade_top=.75, fade_bottom=.85) if ctx.get("cover_thumb") else None
        parts.append(f'<img class="s-bg" src="{faded or photo}">')
        light_bg = False
        band_rgb = np.mean([zones[(where, c)][2] for c in ("left", "centre", "right")], 0)
        band_rgb = band_rgb * .5  # the baked-in fade darkens it
        lines_rgb = np.mean([zones[("bottom" if where != "bottom" else "top", c)][2] for c in ("left", "centre", "right")], 0) * .5
    else:  # no usable photo: the map is the picture, like a map-led issue
        from covers import duotone_relief
        v = R.View(ctx["ob"], 210, 297, pad=0.12)
        parts.append(f'<img class="s-bg" src="{duotone_relief(v, (240, 230, 206), (58, 48, 42))}">')
        tr = "".join(R.route_layer(v, x.get("line") or [], width=2.2, casing=4.2, color=MUSTARD, casing_color="#241C1A") for x in lst)
        labels = ""
        for x in feats[:6]:
            if not (x.get("start") and None not in x["start"]):
                continue
            px, py = v.pt(*x["start"])
            if not (15 < px < 195 and 60 < py < 230):
                continue
            anchor, dx = ("end", -4) if px > 120 else ("start", 4)
            labels += (f'<text x="{px + dx:.1f}" y="{py + 1.2:.1f}" text-anchor="{anchor}" font-family="Montserrat" font-weight="800" '
                       f'font-size="3.1" letter-spacing=".5" fill="{CREAM}" stroke="#241C1A" stroke-width=".9" paint-order="stroke">{esc(x["name"].upper()[:28])}</text>'
                       f'<text x="{px + dx:.1f}" y="{py + 1.2:.1f}" text-anchor="{anchor}" font-family="Montserrat" font-weight="800" '
                       f'font-size="3.1" letter-spacing=".5" fill="{CREAM}">{esc(x["name"].upper()[:28])}</text>')
        dots = "".join(f'<circle cx="{v.pt(*x["start"])[0]:.1f}" cy="{v.pt(*x["start"])[1]:.1f}" r="2.2" fill="{MUSTARD}" stroke="#241C1A" stroke-width=".8"/>'
                       for x in lst if x.get("start") and None not in x["start"])
        ol = ""
        if ctx.get("outline"):
            from covers import outline_svg
            ol = outline_svg(v, ctx["outline"], CREAM, .45, dash="1.6 .9")
        parts.append(f'<svg class="s-ov" xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 210 297">{ol}{tr}{dots}{labels}</svg>')
        where, side, light_bg, accent = "bottom", "left", False, None
        band_rgb = lines_rgb = np.array([40, 33, 30])
    txt = INK if light_bg else CREAM
    sub = "#5a4c3e" if light_bg else "#E6DCC2"
    # headline colour from the photo when it reads against the background, else the house mustard / tomato
    vivid = accent and (max(int(accent[i:i + 2], 16) for i in (1, 3, 5)) - min(int(accent[i:i + 2], 16) for i in (1, 3, 5))) > 110
    hl = pick_colour([accent if vivid else None, MUSTARD, CREAM], band_rgb, 6.0)
    txt = CREAM  # top and bottom of every cover are darkened, so the logo and small type are always cream
    ltxt = pick_colour([CREAM, INK], lines_rgb, 4.5)
    lsub = "#E6DCC2" if ltxt == CREAM else "#5a4c3e"
    # scrim only behind the band the type sits in, so the rest of the photo stays clean

    # ---- the logo moves and changes size from issue to issue; the thin strap line stays put
    LOGOS = ["top", "small", "bottom", "top", "bottom", "small", "top", "small"]
    logo = LOGOS[(no_n * 3) % len(LOGOS)]
    if logo == "bottom" and where == "bottom":
        logo = "small"
    if logo in ("top", "small") and where == "top" and (no_n % 2):
        where = "bottom"  # give the logo the top to itself on alternate issues
    lu = logo_uri(txt)
    parts.append(f'<div class="s-strap" style="color:{txt}"><span>{esc(ctx.get("series") or "India")} · No. {no_n:02d}</span><span>{esc(ed)}</span><span>Free trail guide</span></div>')
    if logo == "top":
        parts.append(f'<img class="s-logo" src="{lu}">'); head_top = 42
    elif logo == "small":
        parts.append(f'<img class="s-logo small" src="{lu}">'); head_top = 32
    elif logo == "bottom":
        parts.append(f'<img class="s-logo bottom" src="{lu}">'); head_top = 16
    else:
        parts.append(f'<div class="s-vlogo"><img src="{lu}"></div>'); head_top = 16
    inset = 40 if logo == "side" else 12
    # ---- headline, typeset for the story
    N = name.upper()
    big = st["big"]
    SCALES = [1.0, .62, .85, .5, 1.0, .72, .9, .56]
    scale = SCALES[(no_n * 5) % len(SCALES)]
    avail = 186 - (inset - 12)
    if st["font"] == "serif":
        big_html = f'<span class="b serif" style="color:{hl}">{esc(big.title() if len(big) > 6 else big.title())}</span>'
        fs = min(118, 2.835 * avail / ((.56 if max(len(w) for w in big.split()) > 11 else .5) * max(len(w) for w in big.split())))
    elif st["font"] == "wide":
        big_html = f'<span class="b wide" style="color:{hl}">{esc(big)}</span>'
        fs = min(96, 2.835 * (avail - 6) / ((.74 + .35) * len(big)))
    else:
        big_html = f'<span class="b anton" style="color:{hl}">{esc(big)}</span>'
        fs = min(150, 2.835 * (avail - 2) / (.47 * (len(big) if len(big) <= 11 else max(len(w) for w in big.split()))))
    fs = max(fs * scale, {"serif": 64, "wide": 40}.get(st["font"], 52))
    pos = f"top:{head_top}mm" if where == "top" else "bottom:30mm"
    pos += f";left:{inset}mm"
    head = (f'<div class="s-head {where} {side}" style="color:{txt};{pos}">'
            f'<span class="sm">{esc(st["small"])}</span>'
            f'<span class="bigwrap" style="font-size:{fs:.0f}pt">{big_html}</span>'
            + (f'<span class="tail">{esc(st["tail"])}</span>' if st["tail"] else "")
            + f'<span class="deck" style="color:{sub}">{esc(st["deck"])}</span></div>')
    parts.append(head)
    # ---- cover lines, small, with page numbers, opposite the headline
    cl_where = "bottom" if where != "bottom" else "upper"
    lines = "".join(f'<li><b>{esc(x["name"])}</b> <span style="color:{lsub}">{R.fmt_km(x.get("km"))} · p.&nbsp;{5 + i}</span></li>'
                    for i, x in enumerate(feats[:4], 1))
    lpos = ""
    if cl_where == "bottom" and logo == "bottom":
        lpos = "bottom:46mm;"
    if cl_where == "upper":
        lpos = f"top:{ {'top': 44, 'small': 30}.get(logo, 18)}mm;"
    if logo == "side" and side == "right":
        lpos += f"left:{inset}mm;"
    parts.append(f'<ul class="s-lines {cl_where} {"right" if side == "left" else "left"}" style="{lpos}color:{ltxt}">'
                 f'<li class="h" style="color:{hl}">Inside</li>{lines}</ul>')
    if photo:
        parts.append(f'<p class="s-credit" style="color:{sub};{"bottom:40mm" if logo == "bottom" else ""}">{ctx["credit"]}</p>')
    parts.append(f'<div class="s-foot" style="color:{txt};border-color:{txt}"><span>{esc(ctx["url"].replace("https://", ""))}</span>{R.barcode(ctx["s"], color=txt)}</div>')
    return f'<section class="page s-cover">' + "".join(parts) + "</section>"


CSS = r'''
@font-face{font-family:DMSerif;src:url(file:///app/fonts/DMSerifDisplay.ttf)}
@font-face{font-family:DMSerif;font-style:italic;src:url(file:///app/fonts/DMSerifDisplay-Italic.ttf)}
.s-cover{position:relative;overflow:hidden;background:#EFE6D2}
.s-bg{position:absolute;left:0;top:0;width:210mm;height:297mm;object-fit:cover}
.s-ov{position:absolute;left:0;top:0}
.s-scrim{position:absolute;left:0;right:0;height:120mm}
.s-scrim.top{top:0;height:95mm;background:SCRIMTOP}
.s-scrim.bottom{bottom:0;background:SCRIMBOT}
.s-scrim.mid{top:90mm;height:110mm;background:SCRIMMID}
.s-strap{position:absolute;left:12mm;right:12mm;top:7mm;display:flex;justify-content:space-between;font:700 5.6pt Montserrat;letter-spacing:.3em;text-transform:uppercase}
.s-logo{position:absolute;left:12mm;top:12mm;width:186mm}
.s-logo.small{width:112mm}
.s-logo.bottom{top:auto;bottom:16mm}
.s-vlogo{position:absolute;left:6mm;top:0;width:297mm;height:34mm;transform-origin:0 0;transform:translate(0,272mm) rotate(-90deg)}
.s-vlogo img{width:258mm;margin-top:2mm}
.s-head{position:absolute;left:12mm;right:12mm;display:flex;flex-direction:column}
.s-head.top{top:42mm}
.s-head.mid{top:112mm}
.s-head.bottom{bottom:30mm}
.s-head.right{align-items:flex-end;text-align:right}
.s-head .sm{font:italic 22pt/1 DMSerif;margin-bottom:1mm}
.s-head .bigwrap{line-height:.86}
.s-head .b.anton{font-family:Disp;letter-spacing:.005em}
.s-head .b.serif{font-family:DMSerif;line-height:.9;letter-spacing:-.01em}
.s-head .b.wide{font:800 1em Montserrat;letter-spacing:.35em;margin-right:-.35em}
.s-head .tail{font:800 9pt Montserrat;letter-spacing:.32em;text-transform:uppercase;margin-top:3mm}
.s-head .deck{font:italic 11pt/1.2 DMSerif;margin-top:2mm;max-width:120mm}
.s-lines{position:absolute;margin:0;padding:0;list-style:none;width:78mm}
.s-lines.bottom{bottom:24mm}.s-lines.mid{top:118mm}.s-lines.upper{top:44mm}
.s-lines.left{left:12mm}.s-lines.right{right:12mm;text-align:right}
.s-lines li{font:12pt/1.05 Disp;text-transform:uppercase;margin-top:2.2mm}
.s-lines li span{font:700 5.6pt Montserrat;letter-spacing:.18em;white-space:nowrap}
.s-lines li.h{font:800 6pt Montserrat;letter-spacing:.32em}
.s-credit{position:absolute;right:12mm;bottom:17mm;margin:0;font-size:5pt}
.s-foot{position:absolute;left:12mm;right:12mm;bottom:7mm;display:flex;justify-content:space-between;align-items:flex-start;border-top:.3mm solid;padding-top:2mm;font:800 6pt Montserrat;letter-spacing:.24em;text-transform:uppercase}
'''


def scrim(*stops):
    """Shading as a soft PNG strip: a CSS gradient box leaves a one-pixel dark seam at its edge in PDF viewers."""
    import base64, io
    import numpy as np
    from PIL import Image
    n = 512; x = np.linspace(0, 1, n); a = np.interp(x, [q for q, _ in stops], [v for _, v in stops])
    im = np.zeros((n, 2, 4), np.uint8); im[..., 0], im[..., 1], im[..., 2] = 20, 15, 12; im[..., 3] = (a * 255).round()[:, None]
    b = io.BytesIO(); Image.fromarray(im, "RGBA").save(b, "PNG")
    return "url(data:image/png;base64," + base64.b64encode(b.getvalue()).decode() + ") 0 0/100% 100% no-repeat"


CSS = (CSS.replace("SCRIMTOP", scrim((0, .55), (1, 0))).replace("SCRIMBOT", scrim((0, 0), (1, .72)))
       .replace("SCRIMMID", scrim((0, 0), (.5, .5), (1, 0))))
