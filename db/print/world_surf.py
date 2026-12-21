"""World Surf — Global Wave Atlases renderer (19 pages per region).
Uses adaptive storycover.py-style covers matching the 24 Asia books:
varying logo placement, quiet-zone headline placement, mixed serif/wide/anton display type,
photo-pulled accent colour, 'Inside' corner contents, and barcode footer.

    python -I /app/world_surf.py <slug> > <slug>.pdf
"""
import json, math, os, re, sys

import numpy as np

sys.path.insert(0, "/app")
import render as R
import magpages
import storycover
import wild as W
from maps import View, esc, INK, MUSTARD
import maps

SITE_URL = R.SITE
CREAM = R.CREAM
MON = ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"]
MON_FULL = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DIRS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]

BREAK_META = {
    "reef":   ("Reef",   "#B3242B", "#F4ECD8"),
    "point":  ("Point",  "#F2A91E", "#171311"),
    "beach":  ("Beach",  "#2C6E7F", "#F4ECD8"),
    "river":  ("River",  "#38B6C9", "#171311"),
    "sandbar": ("Sandbar", "#2C6E7F", "#F4ECD8"),
}

CSS = """
.cpage{background:url(PAPERURI) #EFE6D2;background-size:120mm;padding:12mm 13mm 0}
.cdark{background:#171311;color:#F4ECD8;padding:12mm 13mm 0}
.cdark .wrun{color:#b8aa92;border-bottom-color:#4a3f37}
.cdark .wh{color:#F4ECD8}
.cdark .wdek{color:#cfc2aa}
.cdark .wfoot{color:#9a8d78}
.cdark .wkick{color:#F2A91E}
/* Editor */
.cedimg{margin:4mm 0 0}
.cedimg img{width:100%;height:110mm;object-fit:cover;display:block}
.cedimg figcaption{font-size:5.6pt;color:#6a5b4a;margin-top:1.1mm}
.ctoc{list-style:none;margin:0;padding:0;border-top:.3mm solid #241C1A}
.ctoc li{display:flex;justify-content:space-between;border-bottom:.18mm solid #cbbf9f;padding:1.5mm 0;font:600 8.1pt Archivo}
.ctoc li b{font:400 10.5pt Anton;color:#B3242B;width:8mm}
.ctoc li span{flex:1}
/* Swell & seasons */
.cstats{display:grid;grid-template-columns:repeat(3,1fr);gap:4mm 5mm;margin-bottom:5mm}
.cstats div{border-top:.65mm solid #241C1A;padding-top:2mm}
.cstats b{display:block;font:400 24pt/.98 Anton;color:#241C1A}
.cstats span{display:block;font:700 5.6pt Montserrat;letter-spacing:.15em;text-transform:uppercase;color:#6a5b4a;margin-top:1mm}
.sbar12{display:grid;grid-template-columns:repeat(12,1fr);gap:1.5mm;margin:2mm 0 5mm}
.sbar12 div{height:12mm;display:flex;flex-direction:column;align-items:center;justify-content:center;font:800 6pt Montserrat;letter-spacing:.08em}
.sbar12 div small{font-size:4.4pt;margin-top:.6mm;opacity:.85;text-transform:uppercase}
.ckbar{display:flex;height:9.5mm;margin:1.5mm 0 2mm}
.ckbar div{display:flex;align-items:center;padding-left:2.4mm;font:800 5.8pt Montserrat;letter-spacing:.14em;text-transform:uppercase;white-space:nowrap;overflow:hidden}
.ckleg{display:flex;gap:5mm;font:700 5.9pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#4a3f37;margin-bottom:5mm;flex-wrap:wrap}
.ckleg i{display:inline-block;width:2.8mm;height:2.8mm;margin-right:1.4mm;vertical-align:-.4mm}
.geogrid{display:grid;grid-template-columns:1fr 1fr;gap:4mm 6mm;margin-top:2mm}
.gcard{border-top:.55mm solid #241C1A;background:rgba(244,236,216,.58);padding:3mm}
.gcard h5{font:400 13pt Anton;text-transform:uppercase;margin:0 0 1mm;color:#241C1A}
.gcard p{margin:0;font-size:8.4pt;line-height:1.42;color:#3a2f28}
.oceanbox{margin-top:5.5mm;background:#171311;color:#F4ECD8;padding:4.5mm 5.5mm;border-left:1.6mm solid #F2A91E}
.oceanbox h6{margin:0 0 1mm;font:800 6.2pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:#F2A91E}
.oceanbox p{margin:0;font:italic 10.2pt/1.38 DMSerifI;color:#EFE6D2}
/* Atlas */
.atlas-leg{display:flex;gap:6mm;margin:2.5mm 0 3mm;font:700 6.1pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#4a3f37}
.atlas-leg i{display:inline-block;width:3mm;height:3mm;border-radius:50%;margin-right:1.4mm;vertical-align:-.5mm}
.akey{columns:4;column-gap:4.5mm;font-size:6.3pt;line-height:1.38;margin-top:1mm}
.akey div{break-inside:avoid;border-bottom:.12mm solid #d0c4aa;padding:.55mm 0;display:flex;gap:1.2mm}
.akey b{font:400 8.2pt Anton;width:4.6mm;flex:none;color:#241C1A}
.akey span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* Chapter pages */
.ctop-strip{display:flex;gap:4.5mm;margin-bottom:3.5mm;height:74mm}
.ctop-strip .m{width:84mm;flex:none}
.ctop-strip .ph{flex:1;min-width:0;display:flex;flex-direction:column;gap:2.5mm}
.ctop-strip .ph figure{margin:0;flex:1;min-height:0;overflow:hidden}
.ctop-strip .ph img{width:100%;height:31.5mm;object-fit:cover;display:block}
.ctop-strip .ph figcaption{font-size:5pt;color:#6a5b4a;margin-top:.5mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sgrid2{display:grid;grid-template-columns:1fr 1fr;gap:3mm 5mm}
.scard{border-top:.45mm solid #241C1A;padding-top:1.5mm;display:flex;gap:2.2mm;break-inside:avoid;min-width:0}
.scard .cmp{width:10mm;flex:none;padding-top:.8mm}
.scard .cb{flex:1;min-width:0}
.scard h4{font:400 10.6pt/1.02 Anton;text-transform:uppercase;margin:0 0 .6mm;color:#241C1A}
.scard h4 em{font-style:normal;color:#B3242B;margin-right:1.2mm}
.scard .cmeta{font:700 5.2pt Montserrat;letter-spacing:.1em;text-transform:uppercase;color:#5a4c3e;margin-bottom:.7mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.scard p{margin:0;font-size:7.2pt;line-height:1.33;color:#2f2622}
.scard .cm{font:700 5.3pt Montserrat;letter-spacing:.09em;text-transform:uppercase;color:#7A6A58;margin-top:.7mm}
.kchip{display:inline-block;font:800 4.9pt Montserrat;letter-spacing:.1em;padding:.35mm 1.1mm;border-radius:.5mm;text-transform:uppercase;margin-right:1mm;vertical-align:.2mm}
/* Hero plates */
.wbig .cap{position:absolute;right:14mm;top:12.5mm;margin:0;font-size:5.2pt;color:#E6DCC2;background:rgba(23,19,17,.62);padding:.8mm 1.8mm;max-width:110mm;text-align:right}
.wbig .txt{top:194mm}
.wbig h2{line-height:.95;margin:0 0 1mm;white-space:nowrap}
.wbig .sci{margin:0 0 4mm}
.wbig .cols{gap:10mm;align-items:start}
.wbig .cols p{flex:1.2;font-size:10.4pt;line-height:1.47}
.wbig dl{flex:1.15;display:grid;grid-template-columns:1fr 1.25fr;gap:2.4mm 5mm;margin:0}
.wbig dl div{min-width:0}
.wbig dt{margin-top:0}
.wbig dd{margin-top:.3mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* Stories dark plate */
.stgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:4.5mm;margin-top:3mm}
.stcard{background:#221C19;border-top:.55mm solid #F2A91E;overflow:hidden}
.stcard img{width:100%;height:54mm;object-fit:cover;display:block;background:#2f2723}
.stcard .bx{padding:2.6mm 3mm}
.stcard b{display:block;font:400 12.2pt/1.05 Anton;text-transform:uppercase;color:#F4ECD8;margin-bottom:1.2mm}
.stcard p{margin:0;font-size:7.3pt;line-height:1.4;color:#cfc2aa}
.stbox{margin-top:7mm;background:#221C19;border:.35mm solid #4a3f37;border-left:1.6mm solid #2C6E7F;padding:4.5mm 5.5mm}
.stbox h5{margin:0 0 1.2mm;font:800 6.2pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#F2A91E}
.stbox p{margin:0;font-size:8.6pt;line-height:1.46;color:#E6DCC2}
/* Schools */
.schools{columns:2;column-gap:6mm;margin-top:2.5mm;font-size:7.1pt;line-height:1.45}
.schools div{break-inside:avoid;border-bottom:.12mm solid #d0c4aa;padding:.9mm 0}
.schools b{color:#241C1A}
.schools span{color:#5a4c3e}
/* SOS */
.wsos b{white-space:nowrap}
.wsos span{white-space:normal}
"""


def dirname(deg):
    return DIRS[int(((deg or 0) + 11.25) % 360 // 22.5)]


def best_months(seq):
    seq = seq or []
    good = [MON_FULL[i] for i, v in enumerate(seq[:12]) if v == 2]
    if not good:
        good = [MON_FULL[i] for i, v in enumerate(seq[:12]) if v >= 1]
    if not good:
        return "Year-round"
    if len(good) >= 11:
        return "Year-round"
    return f"{good[0]}–{good[-1]}" if len(good) > 2 else ", ".join(good)


def break_chip(bt):
    lbl, bg, fg = BREAK_META.get(bt, ("Break", "#2C6E7F", "#F4ECD8"))
    return f'<span class="kchip" style="background:{bg};color:{fg}">{esc(lbl)}</span>'


def compass(swell, face, size=9.5):
    def xy(deg, r):
        a = math.radians(deg)
        return 12 + r * math.sin(a), 12 - r * math.cos(a)
    fx, fy = xy(face, 9.2)
    sx, sy = xy(swell, 8.2)
    return (
        f'<svg width="{size}mm" height="{size}mm" viewBox="0 0 24 24">'
        f'<circle cx="12" cy="12" r="10.2" fill="none" stroke="#9e8f76" stroke-width=".8"/>'
        f'<line x1="12" y1="12" x2="{fx:.1f}" y2="{fy:.1f}" stroke="#2C6E7F" stroke-width="2" stroke-linecap="round"/>'
        f'<line x1="12" y1="12" x2="{sx:.1f}" y2="{sy:.1f}" stroke="#B3242B" stroke-width="1.3" stroke-linecap="round"/>'
        f'<circle cx="12" cy="12" r="1.4" fill="#241C1A"/></svg>'
    )


def clean_caption(title, fallback=""):
    t = R.tidy_title(title or "")
    t = "".join(ch for ch in t if ord(ch) < 0x250)
    t = re.sub(r"\s*[-–—:,;|]+\s*", " ", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" .,-_()")
    return t if len(re.findall(r"[A-Za-z]", t)) >= 4 else fallback


def strip_q(u):
    u = str(u or "")
    return u.split("?", 1)[0] if "wikimedia.org" in u else u


def norm_ph(p):
    if not p:
        return None
    d = dict(p)
    d["thumb"] = strip_q(d.get("thumb") or d.get("url") or "")
    if d.get("author"):
        d["author"] = R.tidy_author(d["author"])
    if d.get("title"):
        d["title"] = "".join(ch for ch in str(d["title"]) if ord(ch) < 0x250)
    if not d.get("source"):
        d["source"] = "Wikimedia Commons"
    return d


def atlas_svg(spots, bbox, w, h, cid="wat", max_z=6, r=2.2, fs=2.0, subset=False):
    view = View(bbox, w, h, pad=0.05)
    lay = ""
    for s in spots:
        x, y = view.pt(s["lon"], s["lat"])
        if not (-2 <= x <= w + 2 and -2 <= y <= h + 2):
            continue
        col, fg = BREAK_META.get(s.get("break_type"), ("", "#2C6E7F", "#F4ECD8"))[1:]
        lay += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{col}" stroke="#171311" stroke-width=".35"/>'
        lay += f'<text x="{x:.2f}" y="{y + fs * .36:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="{fs}" fill="{fg}">{s["num"]}</text>'
    return maps.map_svg(view, px_per_mm=5 if subset else 4, exag=2.0, contours=False, parks=[], layers=lay, cid=cid, max_z=max_z)


def adaptive_cover(d, cov_u, cov_im, cov_meta, url):
    """Exact Asia-24 storycover.py grammar: varying logo, quiet-zone placement, mixed fonts, photo-pulled accent."""
    no_n = int(d["issue"])
    sm_line, big_word, tail_line, st_font = d["story"]
    if cov_im is not None:
        zones, accent = storycover.analyse(cov_im)
        where, side, light_bg = storycover.placement(zones)
        band_rgb = np.mean([zones[(where, c)][2] for c in ("left", "centre", "right")], 0) * .5
        lines_rgb = zones[("bottom" if where != "bottom" else "top", "right" if side == "left" else "left")][2] * .5
    else:
        where, side, accent = "bottom", "left", None
        band_rgb = lines_rgb = np.array([36.0, 28.0, 30.0])
    if d.get("cover_where"):
        where = d["cover_where"]
    elif where == "mid":
        where = "bottom"
    vivid = bool(accent) and (
        max(int(accent[i:i + 2], 16) for i in (1, 3, 5))
        - min(int(accent[i:i + 2], 16) for i in (1, 3, 5))
    ) > 110
    hl = storycover.pick_colour([accent if vivid else None, MUSTARD, CREAM], band_rgb, 6.0)
    txt = CREAM
    ltxt = storycover.pick_colour([CREAM, INK], lines_rgb, 4.5)
    lsub = "#E6DCC2" if ltxt == CREAM else "#5a4c3e"

    LOGOS = ["top", "small", "bottom", "top", "small", "bottom", "top", "small"]
    logo = LOGOS[(no_n - 1) % len(LOGOS)]
    if logo == "bottom" and where == "bottom":
        logo = "small"
    if logo in ("top", "small") and where == "top" and (no_n % 2 == 1):
        where = "bottom"
    lu = storycover.logo_uri(txt)

    parts = []
    if cov_u:
        parts.append(f'<img class="s-bg" src="{cov_u}">')
    parts.append('<div class="s-scrim top"></div><div class="s-scrim bottom"></div>')
    parts.append(
        f'<div class="s-strap" style="color:{txt}">'
        f'<span>World surf · No. {no_n:02d}</span><span>{esc(R.EDITION)}</span><span>Free surf guide</span></div>'
    )
    if logo == "top":
        parts.append(f'<img class="s-logo" src="{lu}">')
        head_top = 42
    elif logo == "small":
        parts.append(f'<img class="s-logo small" src="{lu}">')
        head_top = 30
    else:
        parts.append(f'<img class="s-logo bottom" src="{lu}">')
        head_top = 18

    if st_font == "serif":
        big_html = f'<span class="b serif" style="color:{hl}">{esc(big_word)}</span>'
        fs = magpages.fit_pt(big_word, 184, 108, "serif", lines=1)
    elif st_font == "wide":
        big_html = f'<span class="b wide" style="color:{hl}">{esc(big_word.upper())}</span>'
        fs = magpages.fit_pt(big_word.upper(), 168, 72, "wide", lines=1)
    else:
        big_html = f'<span class="b anton" style="color:{hl}">{esc(big_word.upper())}</span>'
        fs = magpages.fit_pt(big_word.upper(), 184, 118, "anton", lines=1)

    pos = f"top:{head_top}mm" if where == "top" else "bottom:30mm"
    pos += ";left:12mm"
    parts.append(
        f'<div class="s-head {where} {side}" style="color:{txt};{pos}">'
        f'<span class="sm">{esc(sm_line)}</span>'
        f'<span class="bigwrap" style="font-size:{fs:.0f}pt">{big_html}</span>'
        f'<span class="tail">{esc(tail_line)}</span>'
        f'<span class="deck" style="color:#E6DCC2">{esc(d["total_spots"])} breaks · {esc(d["ocean_basin"])}</span></div>'
    )

    by_slug = {s["slug"]: s for s in d["spots"]}
    heroes = d["photos"]["heroes"]
    cl_where = "bottom" if where != "bottom" else "upper"
    items_li = "".join(
        f'<li><b>{esc(by_slug[h["slug"]]["name"])}</b> '
        f'<span style="color:{lsub}">{esc(by_slug[h["slug"]]["break_type"])} · p.&nbsp;{9 + i}</span></li>'
        for i, h in enumerate(heroes[:4])
    )
    lpos = ""
    if cl_where == "bottom" and logo == "bottom":
        lpos = "bottom:46mm;"
    if cl_where == "upper":
        lpos = f"top:{ {'top': 44, 'small': 30}.get(logo, 18) }mm;"
    parts.append(
        f'<ul class="s-lines {cl_where} {"right" if side == "left" else "left"}" style="{lpos}color:{ltxt}">'
        f'<li class="h" style="color:{hl}">Inside</li>{items_li}</ul>'
    )
    if cov_meta:
        parts.append(f'<p class="s-credit" style="color:#DDD2B1;{"bottom:40mm" if logo == "bottom" else ""}">{R.credit_line(cov_meta)}</p>')
    parts.append(
        f'<div class="s-foot" style="color:{txt};border-color:{txt}">'
        f'<span>{esc(url.replace("https://", ""))}</span>{R.barcode(d["slug"], color=txt)}</div>'
    )
    return f'<section class="page s-cover">{"".join(parts)}</section>'


def foot(title, n):
    return f'<div class="wfoot"><span>Bro Knows A Trail · World surf · {esc(title)}</span><span>{n}</span></div>'


def build(slug):
    path = os.path.join(R.HERE, "data", f"world_surf_{slug}.json")
    d = json.load(open(path))
    title = d["title"]
    url = f"{SITE_URL}/surf/#r/{d['api_reg']}"
    spots = d["spots"]
    by_slug = {s["slug"]: s for s in spots}
    chapters = d["chapters"]
    ph = d["photos"]
    heroes = ph["heroes"]
    schools = d.get("schools") or []

    cr = R.Credits()
    used = set()

    def take(raw_p, px=1600, where="", **kw):
        p = norm_ph(raw_p)
        if not p or not p.get("thumb"):
            sys.stderr.write(f"[WARN] missing photo: {where}\n")
            return None
        if p["thumb"] in used:
            return None
        u = R.photo_uri(p["thumb"], px, **kw)
        if not u:
            sys.stderr.write(f"[WARN] dropped photo: {where} {p['thumb']}\n")
            return None
        used.add(p["thumb"])
        cr.add(p, where)
        return u

    # Page 1: adaptive Asia-24 storycover (supports pre-graded local_file covers)
    cov_meta = norm_ph(ph["cover"])
    if cov_meta and cov_meta.get("local_file"):
        from PIL import Image
        lp = os.path.join(R.HERE, "data", cov_meta["local_file"])
        cov_im = Image.open(lp).convert("RGB")
        cov_u = f"file://{lp}"
        cr.add(cov_meta, f"Cover · {title}")
    else:
        cov_u = take(cov_meta, 2200, f"Cover · {title}", vignette=.08, fade_top=.48, fade_bottom=.62)
        cov_im = R.photo_img(cov_meta["thumb"], 600) if cov_meta else None
    p1 = adaptive_cover(d, cov_u, cov_im, cov_meta, url)
    import onecover
    if onecover.has(slug) and onecover.PHOTOS.get(slug):  # vintage one-off cover
        oph = onecover.PHOTOS[slug]
        if oph.get('thumb') != (cov_meta or {}).get('thumb') and not oph.get('local_file'):
            cr.items[:] = [it for it in cr.items if not str(it[0]).startswith('Cover')]
            cr.add(oph, f'Cover · {title}' if 'title' in dir() else 'Cover'); cr.items.insert(0, cr.items.pop())
        p1 = onecover.cover(R, slug, dict(thumb=oph['thumb'], credit=R.credit_line(oph), url=url, foot='Free edition', strap=f"{"World surf"} · No. {int(d['issue']):02d}", region=d["ocean_basin"], lines=[(by["name"], f'{by["break_type"]} · p. {9 + i}') for i, by in ((i, {x["slug"]: x for x in d["spots"]}[h["slug"]]) for i, h in enumerate(d["photos"]["heroes"][:3]))]))

    # Dynamic TOC (19 pages)
    toc = [
        (3, "Swell, seasons & water"),
        (4, "The wave atlas"),
    ]
    for i, ch in enumerate(chapters):
        toc.append((5 + i, ch["title"]))
    for i, h in enumerate(heroes):
        toc.append((9 + i, by_slug[h["slug"]]["name"]))
    toc += [
        (15, "Surf culture & stories"),
        (16, "Learning to surf"),
        (17, "Before you paddle out"),
        (18, "Credits"),
    ]
    tocli = "".join(f"<li><b>{pg}</b><span>{esc(t)}</span></li>" for pg, t in toc)

    # Page 2: Editor + Contents
    ed_meta = norm_ph(ph["editor"])
    ed_u = take(ed_meta, 1400, f"From the editor · {title}", vignette=.08)
    paras = []
    if d.get("summary"):
        paras.append(d["summary"])
    if d.get("history"):
        paras.append(d["history"][:560].rsplit(".", 1)[0] + ".")
    if not paras:
        paras.append(d.get("tagline", ""))
    ed_body = "".join(f"<p>{magpages.dropcap(x) if i == 0 else esc(x)}</p>" for i, x in enumerate(paras[:3]))
    ed_cap = clean_caption(ed_meta["title"], title) if ed_meta else title
    if len(ed_cap) > 48:
        ed_cap = ed_cap[:47].rstrip(" .,-") + "…"
    ed_fig = (
        f'<figure class="cedimg"><img src="{ed_u}"><figcaption>{esc(ed_cap)}. {R.credit_line(ed_meta)}</figcaption></figure>'
        if ed_u else ""
    )
    p2 = (
        f'<section class="page cpage">{W.runhead(title, "From the editor")}'
        f'<p class="wkick">World surf · No. {d["issue"]:02d} · {esc(d["ocean_basin"])}</p>'
        f'<h2 class="wh">{esc(d["story"][0])} {esc(d["story"][1].title())}</h2>'
        f'<div class="wed"><div class="l">{ed_body}{ed_fig}</div>'
        f'<div class="r"><p class="wkick">Inside this issue</p><ol class="ctoc">{tocli}</ol></div></div>'
        f'{foot(title, "2")}</section>'
    )

    # Page 3: Swell, seasons & water
    n_reef = sum(1 for s in spots if s["break_type"] == "reef")
    n_point = sum(1 for s in spots if s["break_type"] == "point")
    n_other = len(spots) - n_reef - n_point
    tot = len(spots) or 1
    def fmt_range(s):
        s = str(s or "")
        s = re.sub(r"(\d{2})(\d{2}°C)", r"\1–\2", s)
        s = re.sub(r"(\d\.\d)(\d\.\d)", r"\1–\2", s)
        s = re.sub(r"(\d\.\d)\-(\s*m)", r"\1+\2", s)
        s = re.sub(r"\((\d{1,2})(\d{1,2}\s*s)\)", r"(\1–\2)", s)
        s = re.sub(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b", r"\1–\2", s)
        return s

    wtemp = fmt_range((d.get("water_temp_c") or "22–28°C").split("(")[0].strip()[:16])
    tswell_raw = fmt_range(d.get("typical_swell") or "1–2.5 m")
    tswell = re.sub(r"\s+(NW|SW|W|N|S|E|NE|SE).*$", "", tswell_raw.split(",")[0].strip())[:16]
    peak = best_months(d.get("seasons_m"))
    sw_bars = ""
    for i, m in enumerate(MON):
        v = (d.get("seasons_m") or [1]*12)[i] if i < len(d.get("seasons_m") or []) else 1
        bg, fg, lbl = {2: ("#B3242B", "#F4ECD8", "PEAK"), 1: ("#F2A91E", "#171311", "GOOD"), 0: ("#d8cdb4", "#6a5b4a", "SMALL")}.get(v, ("#d8cdb4", "#6a5b4a", "—"))
        sw_bars += f'<div style="background:{bg};color:{fg}">{m}<small>{lbl}</small></div>'
    segs_html = ""
    for cnt, bg, fg, nm in ((n_reef, "#B3242B", "#F4ECD8", "reef"), (n_point, "#F2A91E", "#171311", "point"), (n_other, "#2C6E7F", "#F4ECD8", "beach")):
        if cnt <= 0:
            continue
        pct = 100.0 * cnt / tot
        ctr = ";padding-left:0;justify-content:center" if pct < 20 else ""
        lbl = f"{cnt}" if pct < 9 else f"{cnt} {nm}"
        segs_html += f'<div style="width:{pct:.1f}%;background:{bg};color:{fg}{ctr}">{lbl}</div>'
    p3 = (
        f'<section class="page cpage">{W.runhead(title, "Swell, seasons & water")}'
        f'<h2 class="wh">Swell, seasons &amp; water</h2>'
        f'<div class="cstats">'
        f'<div><b>{d["total_spots"]}</b><span>mapped surf breaks</span></div>'
        f'<div><b>{d["total_schools"]}</b><span>surf schools &amp; hire</span></div>'
        f'<div><b>{esc(wtemp)}</b><span>water temperature</span></div>'
        f'<div><b>{esc(peak)}</b><span>peak swell window</span></div>'
        f'<div><b>{esc(tswell)}</b><span>typical swell</span></div>'
        f'<div><b>{len(spots)}</b><span>breaks in this issue</span></div>'
        f'</div>'
        f'<p class="wkick">Monthly swell quality</p>'
        f'<div class="sbar12">{sw_bars}</div>'
        f'<p class="wkick">The {len(spots)} breaks in this issue, by bottom type</p>'
        f'<div class="ckbar">{segs_html}</div>'
        f'<div class="ckleg">'
        f'<span><i style="background:#B3242B"></i>Reef ({n_reef})</span>'
        f'<span><i style="background:#F2A91E"></i>Point ({n_point})</span>'
        f'<span><i style="background:#2C6E7F"></i>Beach &amp; other ({n_other})</span>'
        f'</div>'
        f'<div class="geogrid">'
        f'<div class="gcard"><h5>When to go</h5><p>{esc(fmt_range(d.get("season_why") or d.get("tagline"))[:320])}</p></div>'
        f'<div class="gcard"><h5>What to wear</h5><p>{esc(fmt_range(d.get("wetsuit_guide") or "Check seasonal water temperature before packing.")[:320])}</p></div>'
        f'</div>'
        f'<div class="oceanbox"><h6>{esc(d["ocean_basin"])}</h6><p>{esc(tswell_raw[:280])}</p></div>'
        f'{foot(title, "3")}</section>'
    )

    # Page 4: Wave Atlas
    key_html = "".join(f'<div><b>{s["num"]}</b><span>{esc(s["name"])}</span></div>' for s in spots)
    p4 = (
        f'<section class="page cpage">{W.runhead(title, "The wave atlas")}'
        f'<h2 class="wh">The wave atlas</h2>'
        f'<div class="atlas-map">{atlas_svg(spots, d["atlas_bbox"], 184, 184, cid=f"wa{d['issue']}", max_z=6, r=2.3, fs=2.0)}</div>'
        f'<div class="atlas-leg">'
        f'<span><i style="background:#B3242B"></i>Reef</span>'
        f'<span><i style="background:#F2A91E"></i>Point</span>'
        f'<span><i style="background:#2C6E7F"></i>Beach &amp; other</span>'
        f'</div>'
        f'<div class="akey">{key_html}</div>'
        f'{foot(title, "4")}</section>'
    )

    # Pages 5-8: 4 Subregion Chapter Spreads
    ch_pages = []
    for idx, ch in enumerate(chapters):
        pg = 5 + idx
        cs = [s for s in spots if s["chapter"] == ch["key"]]
        figs = []
        for raw_p in ph["chapters"].get(ch["key"]) or []:
            pm = norm_ph(raw_p)
            u = take(pm, 1100, ch["title"], vignette=.06)
            if u:
                cap = clean_caption(pm["title"], ch["title"])
                if len(cap) > 26:
                    cap = cap[:25].rstrip(" .,-") + "…"
                cred = re.sub(r"<[^>]+>", "", R.credit_line(pm)).replace("Photo: ", "").strip()
                if len(cred) > 42:
                    cred = cred[:41].rstrip(" .,-·") + "…"
                figs.append(f'<figure><img src="{u}"><figcaption>{esc(cap)} · {esc(cred)}</figcaption></figure>')
        cards = "".join(
            f'<div class="scard"><div class="cmp">{compass(s["swell"], s["face"])}</div><div class="cb">'
            f'<h4><em>{s["num"]}</em>{esc(s["name"])}</h4>'
            f'<div class="cmeta">{break_chip(s["break_type"])}{esc(s["level"])} · {esc(s["best_tide"])} tide · {dirname(s["swell"])} swell</div>'
            f'<p>{esc(s["note"][:185])}</p>'
            f'<div class="cm">Best: {esc(best_months(s.get("seasons_m")))}</div>'
            f'</div></div>'
            for s in cs
        )
        ch_pages.append(
            f'<section class="page cpage">{W.runhead(title, ch["title"])}'
            f'<p class="wkick">{esc(ch["kicker"])}</p>'
            f'<h2 class="wh" style="font-size:28pt">{esc(ch["title"])}</h2>'
            f'<div class="ctop-strip"><div class="m">{atlas_svg(cs, ch["bbox"], 84, 74, cid=f"wc{d['issue']}{pg}", max_z=8, r=2.5, fs=2.1, subset=True)}</div>'
            f'<div class="ph">{"".join(figs)}</div></div>'
            f'<div class="sgrid2">{cards}</div>'
            f'{foot(title, str(pg))}</section>'
        )

    # Pages 9-14: 6 Full-Bleed Dark-Room Hero Plates
    h_pages = []
    for i, h in enumerate(heroes[:6]):
        s = by_slug[h["slug"]]
        pm = norm_ph(h["photo"])
        pg = 9 + i
        u = take(pm, 1900, s["name"], vignette=.10, fade_bottom=.68)
        h_pt = magpages.fit_pt(s["name"].upper(), 182, 46, "anton", lines=1)
        dl = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in (
            ("Region", s["subregion"][:24]),
            ("Break", s["break_type"].capitalize()),
            ("Level", s["level"].capitalize()),
            ("Best tide", s["best_tide"].capitalize()),
            ("Swell / face", f'{dirname(s["swell"])} / {dirname(s["face"])}'),
            ("Best months", best_months(s.get("seasons_m"))),
        ))
        h_pages.append(
            f'<section class="page wbig">' + (f'<img class="hero" src="{u}">' if u else "")
            + f'<div class="num">{s["num"]:02d}</div>'
            + f'<p class="cap">{R.credit_line(pm)}</p>'
            + f'<div class="txt"><h2 style="font-size:{h_pt:.0f}pt">{esc(s["name"])}</h2>'
            f'<p class="sci">{esc(s["subregion"])} · {esc(title)}</p>'
            f'<div class="cols"><p>{esc(s["note"])}</p><dl>{dl}</dl></div></div>'
            f'<div class="ft"><span>Bro Knows A Trail · World surf · {esc(title)}</span><span>{pg}</span></div></section>'
        )

    # Page 15: Surf Culture & Stories (Obsidian Dark Spread)
    st_cards = ""
    st_phs = ph.get("stories") or []
    stories = d.get("stories") or [{"title": title, "text": d.get("history")[:220]}]
    for i in range(3):
        st = stories[i] if i < len(stories) else {"title": chapters[i]["title"], "text": f"Explore {len([s for s in spots if s['chapter'] == chapters[i]['key']])} mapped breaks across {chapters[i]['title']}."}
        pm = norm_ph(st_phs[i]) if i < len(st_phs) else None
        u = take(pm, 900, f"Stories · {st['title']}", vignette=.08) if pm else None
        img_h = f'<img src="{u}">' if u else '<div style="height:54mm;background:#2f2723"></div>'
        st_cards += f'<div class="stcard">{img_h}<div class="bx"><b>{esc(st["title"][:44])}</b><p>{esc(st["text"][:230])}</p></div></div>'
    p15 = (
        f'<section class="page cdark">{W.runhead(title, "Surf culture & stories")}'
        f'<p class="wkick">{esc(d["ocean_basin"])} heritage</p>'
        f'<h2 class="wh">Surf culture &amp; stories</h2>'
        f'<p class="wdek">Local line-ups, pioneer discoveries and coastal traditions that shaped surfing across {esc(title)}.</p>'
        f'<div class="stgrid">{st_cards}</div>'
        f'<div class="stbox"><h5>Respecting the line-up</h5>'
        f'<p>{esc((d.get("history") or d.get("tagline"))[:420])}</p></div>'
        f'{foot(title, "15")}</section>'
    )

    # Page 16: Learning to Surf & Schools
    beg = [s for s in spots if s["level"] == "beginner"][:6]
    if not beg:
        beg = spots[:4]
    bl = "".join(
        f'<div class="scard"><div class="cmp">{compass(s["swell"], s["face"])}</div><div class="cb">'
        f'<h4><em>{s["num"]}</em>{esc(s["name"])}</h4>'
        f'<div class="cmeta">{break_chip(s["break_type"])}{esc(s["subregion"])}</div>'
        f'<p>{esc(s["note"][:155])}</p><div class="cm">Best: {esc(best_months(s.get("seasons_m")))}</div></div></div>'
        for s in beg
    )
    sch_html = "".join(
        f'<div><b>{esc(c["name"])}</b> <span>· {esc(c.get("kind") or "school")}</span></div>'
        for c in schools[:18]
    )
    p16 = (
        f'<section class="page cpage">{W.runhead(title, "Learning to surf")}'
        f'<h2 class="wh">Learning to surf</h2>'
        f'<p class="wdek">Start on forgiving sandbars or mellow bays before paddling out over shallow reef. Check the tide and ask local instructors where the entry channel sits.</p>'
        f'<div class="sgrid2">{bl}</div>'
        + (f'<p class="wkick" style="margin-top:6mm">Surf schools &amp; board hire on the map</p><div class="schools">{sch_html}</div>' if sch_html else "")
        + f'{foot(title, "16")}</section>'
    )

    # Page 17: Before you paddle out
    rules = [
        ("Read the hazards locally", (d.get("hazards") or "Watch for rips, shallow reef and strong currents. Ask local surfers before entering unfamiliar water.")[:180]),
        ("Check tide and swell window", "Reef passes and river mouths change drastically with the tide. Verify swell period, wind direction and outgoing currents every morning."),
        ("Know your entry channel", "Study two full sets from the beach before paddling out. Spot the deepest exit and keep clear of dry reef shelves."),
        ("Follow line-up etiquette", "Surfer closest to the peak has priority. Never drop in, hold onto your board in whitewater and respect local crews."),
        ("Reef, sun and cold protection", (d.get("wetsuit_guide") or "Pack zinc, spare leash, fins and reef booties where coral or urchins sit shallow.")[:180]),
        ("Respect coastal communities", "Pack out all wax wrappers and plastics, support local boatmen and guides, and leave beaches cleaner than you found them."),
    ]
    rl = "".join(f"<div><h5>{esc(h)}</h5>{esc(t)}</div>" for h, t in rules)
    sos_parts = []
    for s in (d.get("sos") or [])[:3]:
        st = ' style="font-size:16pt"' if len(s["big"]) > 10 else ""
        sos_parts.append(f'<div><b{st}>{esc(s["big"])}</b><span>{esc(s["sub"])}</span></div>')
    p17 = (
        f'<section class="page cpage">{W.runhead(title, "Before you paddle out")}'
        f'<h2 class="wh">Before you paddle out</h2>'
        f'<p class="wdek">Every ocean basin carries its own currents, tides and hazards. Surf within your limits and never paddle out alone in remote breaks.</p>'
        f'<div class="wrules">{rl}</div>'
        f'<div class="wsos">{"".join(sos_parts)}</div>'
        f'{foot(title, "17")}</section>'
    )

    # Back cover BEFORE credits!
    back_meta = norm_ph(ph["back"])
    back_u = take(back_meta, 1800, f"Back cover · {title}", vignette=.10)

    p18 = (
        f'<section class="flow wcred">{W.runhead(title, "Credits")}'
        f'<h2 class="wh">Credits</h2>{cr.html()}'
        f'<h3>Data &amp; cartography</h3>'
        f'<p>Surf breaks, swell windows, hazards and surf schools compiled from Bro Knows A Spot surf atlas, OpenStreetMap © contributors (ODbL) and Wikimedia Commons (credited above). '
        f'Shaded relief terrain: Mapzen terrain tiles on AWS Open Data (SRTM, GMTED). Titles set in Anton, DM Serif Display and Montserrat (SIL Open Font License).</p>'
        f'</section>'
    )

    back = (
        f'<section class="page wback">'
        + (f'<img class="bg" src="{back_u}">' if back_u else "")
        + '<div class="wash"></div>'
        f'<h2>Today\'s<br>surf, live.</h2>'
        f'<p class="s">Every break in {esc(title)} on the live surf map, with this week\'s swell and wind. Free, no sign-up.</p>'
        f'<div class="q">{R.qr(url, 30)}{esc(url.replace("https://", ""))}</div>'
        + (f'<p class="cr">{R.credit_line(back_meta)}</p>' if back_meta else "")
        + f'<div class="ft"><span>Bro Knows A Trail · World surf · {esc(title)}</span><span>{esc(R.EDITION)}</span></div>'
        f'</section>'
    )

    css = (storycover.CSS + W.CSS + CSS + __import__('onecover').CSS).replace("APPDIR", R.HERE).replace("PAPERURI", R.film.paper_uri(R.CACHE))
    html = R.page_doc(
        f"{title} · World surf",
        p1 + p2 + p3 + p4 + "".join(ch_pages) + "".join(h_pages) + p15 + p16 + p17 + p18 + back,
        magpages.CSS3 + css,
    )
    return R.to_pdf(html)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -I /app/world_surf.py <slug> > <slug>.pdf")
    sys.stdout.buffer.write(build(sys.argv[1]))
