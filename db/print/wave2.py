"""Wave 2 Collection renderer (20 Collector's Editions, 19 pp each)
featuring the vintage National Geographic / NASHIK, GOA & BEACHES airy cover system.

    python -I /app/wave2.py <slug> > <slug>.pdf

Metadata: /app/data/wave2_meta.json
Data:     /app/data/wave2_<slug>.json + /app/data/wave2_photos/<slug>/*.jpg
"""
import html as _html
import json
import os
import re
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, "/app")
import render as R
import magpages
import onecover
import storycover
import wild as W
from maps import View, esc
import maps

SITE_URL = R.SITE
CREAM = R.CREAM
INK = "#241C1A"
MUSTARD = "#F2A91E"
MON = ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"]

CSS = """
.cpage{background:url(PAPERURI) #EFE6D2;background-size:120mm;padding:12mm 13mm 0}
.cdark{background:#151210;color:#F4ECD8;padding:12mm 13mm 0}
.cdark .wrun{color:#b8aa92;border-bottom-color:#4a3f37}
.cdark .wh{color:#F4ECD8}
.cdark .wdek{color:#cfc2aa}
.cdark .wfoot{color:#9a8d78}
.cdark .wkick{color:#F2A91E}

/* Subtle overrides for airy BEACHES-style story covers */
.s-cover.airy .s-scrim.top{height:104mm;opacity:.92}
.s-cover.airy .s-scrim.bottom{height:98mm;opacity:1}
.s-cover.airy .s-logo.bottom{top:auto;bottom:16mm;width:186mm;left:12mm}

/* Interior shared styles */
.cedimg{margin:4mm 0 0}
.cedimg img{width:100%;height:110mm;object-fit:cover;display:block}
.cedimg figcaption{font-size:5.1pt;color:#6a5b4a;margin-top:1.1mm;line-height:1.3}
.ctoc{list-style:none;margin:0;padding:0;border-top:.3mm solid #241C1A}
.ctoc li{display:flex;justify-content:space-between;border-bottom:.16mm solid #cbbf9f;padding:1.35mm 0;font:600 7.7pt Archivo}
.ctoc li b{font:400 9.8pt Anton;color:#B3242B;width:7.5mm;flex:none}
.ctoc li span{flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cstats{display:grid;grid-template-columns:repeat(3,1fr);gap:3.6mm 5mm;margin-bottom:4.6mm}
.cstats div{border-top:.65mm solid #241C1A;padding-top:1.8mm}
.cstats b{display:block;font:400 22pt/.98 Anton;color:#241C1A}
.cstats span{display:block;font:700 5.3pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#6a5b4a;margin-top:.8mm}
.sbar12{display:grid;grid-template-columns:repeat(12,1fr);gap:1.4mm;margin:1.8mm 0 4.6mm}
.sbar12 div{height:11.5mm;display:flex;flex-direction:column;align-items:center;justify-content:center;font:800 5.8pt Montserrat;letter-spacing:.08em}
.sbar12 div small{font-size:4.1pt;margin-top:.5mm;opacity:.9;text-transform:uppercase}
.ckbar{display:flex;height:9.2mm;margin:1.5mm 0 2mm}
.ckbar div{display:flex;align-items:center;justify-content:center;font:800 5.4pt Montserrat;letter-spacing:.1em;text-transform:uppercase;white-space:nowrap;overflow:hidden}
.ckleg{display:flex;gap:4mm;font:700 5.5pt Montserrat;letter-spacing:.12em;text-transform:uppercase;color:#4a3f37;margin-bottom:5mm;flex-wrap:wrap}
.ckleg i{display:inline-block;width:2.8mm;height:2.8mm;margin-right:1.4mm;vertical-align:-.4mm}
.geogrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4mm 5.5mm;margin-top:2mm;box-sizing:border-box}
.gcard{border-top:.55mm solid #241C1A;background:rgba(244,236,216,.62);padding:3.2mm;box-sizing:border-box;min-width:0}
.gcard h5{font:400 12.6pt Anton;text-transform:uppercase;margin:0 0 1mm;color:#241C1A}
.gcard p{margin:0;font-size:8.1pt;line-height:1.44;color:#3a2f28}
.champbox{margin-top:5mm;background:#171311;color:#F4ECD8;padding:4.4mm 5.5mm;border-left:2mm solid #F2A91E}
.champbox h6{margin:0 0 1.2mm;font:800 6pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:#F2A91E}
.champbox p{margin:0;font:italic 9.8pt/1.38 DMSerifI;color:#EFE6D2}
/* Atlas */
.atlas-leg{display:flex;gap:5mm;margin:2.5mm 0 2.8mm;font:700 5.7pt Montserrat;letter-spacing:.12em;text-transform:uppercase;color:#4a3f37;flex-wrap:wrap}
.atlas-leg i{display:inline-block;width:3mm;height:3mm;border-radius:50%;margin-right:1.4mm;vertical-align:-.5mm}
.akey{columns:3;column-gap:5mm;font-size:6.3pt;line-height:1.38}
.akey div{break-inside:avoid;border-bottom:.12mm solid #d0c4aa;padding:.6mm 0;display:flex;gap:1.3mm}
.akey b{font:400 8.2pt Anton;width:4.8mm;flex:none;color:#B3242B}
.akey span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* Chapters */
.ctop-strip{display:flex;gap:4.5mm;margin-bottom:3.5mm;height:74mm}
.ctop-strip .m{width:84mm;flex:none}
.ctop-strip .ph{flex:1;min-width:0;display:flex;flex-direction:column;gap:2.4mm}
.ctop-strip .ph figure{margin:0;flex:1;min-height:0;overflow:hidden}
.ctop-strip .ph img{width:100%;height:31.5mm;object-fit:cover;display:block}
.ctop-strip .ph figcaption{font-size:4.8pt;color:#6a5b4a;margin-top:.5mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sgrid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:3.2mm 5mm;box-sizing:border-box}
.scard{border-top:.48mm solid #241C1A;padding-top:1.7mm;break-inside:avoid;min-width:0;box-sizing:border-box}
.scard h4{font:400 10.6pt/1.04 Anton;text-transform:uppercase;margin:0 0 .8mm;color:#241C1A}
.scard h4 em{font-style:normal;color:#B3242B;margin-right:1.4mm}
.scard .cmeta{font:700 5pt Montserrat;letter-spacing:.09em;text-transform:uppercase;color:#5a4c3e;margin-bottom:.8mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.scard p{margin:0;font-size:7.3pt;line-height:1.36;color:#2f2622}
/* Hero plates */
.wbig .cap{position:absolute;right:14mm;top:12.5mm;margin:0;font-size:5.1pt;color:#E6DCC2;background:rgba(23,19,17,.68);padding:.9mm 2mm;max-width:128mm;text-align:right}
.wbig .txt{top:194mm}
.wbig h2{line-height:.95;margin:0 0 1mm;white-space:nowrap}
.wbig .sci{margin:0 0 3.8mm}
.wbig .cols{gap:9mm;align-items:start}
.wbig .cols p{flex:1.22;font-size:10.1pt;line-height:1.46}
.wbig dl{flex:1.12;display:grid;grid-template-columns:1fr 1.15fr;gap:2.4mm 4.5mm;margin:0}
.wbig dl div{min-width:0}
.wbig dt{margin-top:0}
.wbig dd{margin-top:.3mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* Profiles (P13) */
.pstack{display:flex;flex-direction:column;gap:3.6mm;margin-top:2mm}
.pitem{background:rgba(255,252,244,.65);border:.2mm solid #cbbf9f;border-left:1.8mm solid #B3242B;padding:2.5mm 3mm 1.8mm}
.pitem .phd{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:1.2mm}
.pitem .phd b{font:400 11.4pt Anton;text-transform:uppercase;color:#241C1A}
.pitem .phd span{font:700 5.2pt Montserrat;letter-spacing:.12em;text-transform:uppercase;color:#5a4c3e}
/* Wildlife Dark (P14) */
.wlgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:3.8mm 4.2mm;margin-top:2.8mm}
.wlcard{background:#221C19;border-top:.55mm solid #F2A91E;overflow:hidden}
.wlcard img{width:100%;height:42mm;object-fit:cover;display:block;background:#2f2723}
.wlcard .bx{padding:2.4mm 2.8mm}
.wlcard .whd{display:flex;justify-content:space-between;align-items:center;gap:1.5mm;margin-bottom:.6mm}
.wlcard b{font:400 10.4pt/1.05 Anton;text-transform:uppercase;color:#F4ECD8}
.wlcard .sci{display:block;font:italic 7.2pt DMSerifI;color:#b8aa92;margin-bottom:.8mm}
.wlcard p{margin:0;font-size:6.8pt;line-height:1.35;color:#cfc2aa}
.ipill{display:inline-block;font:800 4.4pt Montserrat;letter-spacing:.12em;padding:.35mm 1mm;border-radius:.35mm;text-transform:uppercase;flex:none}
.stbox{margin-top:5mm;background:#221C19;border:.35mm solid #4a3f37;border-left:1.8mm solid #F2A91E;padding:4mm 5mm}
.stbox h5{margin:0 0 1mm;font:800 6pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#F2A91E}
.stbox p{margin:0;font-size:8.2pt;line-height:1.45;color:#E6DCC2}
/* Itineraries & Culture cards (P15-16) */
.itgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4.2mm 5mm;margin-top:3mm;box-sizing:border-box}
.itcard{background:rgba(255,252,244,.74);border:.22mm solid #cbbf9f;border-top:1.8mm solid #241C1A;padding:3.8mm 4.2mm;box-sizing:border-box}
.itcard .ey{font:800 5.2pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#B3242B;display:block;margin-bottom:.8mm}
.itcard h4{font:400 13.8pt/1.04 Anton;text-transform:uppercase;color:#241C1A;margin:0 0 1.4mm}
.itcard p{margin:0;font-size:8pt;line-height:1.44;color:#2f2622}
.itcard .tip{margin-top:2.2mm;padding-top:1.6mm;border-top:.16mm solid #d0c4aa;font:700 5.4pt Montserrat;letter-spacing:.08em;text-transform:uppercase;color:#5a4c3e}
/* Back cover */
.wback .wash{position:absolute;top:0;right:0;bottom:0;left:0;background:linear-gradient(125deg,rgba(18,14,12,.76) 0%,rgba(18,14,12,.42) 55%,rgba(18,14,12,.68) 100%)!important}
"""


def safe_esc(s):
    return esc(_html.unescape(str(s or "")))


def iucn_pill(code):
    c = (code or "LC").upper()
    bg, fg = {
        "CR": ("#8E1B1B", "#F4ECD8"), "EN": ("#B3242B", "#F4ECD8"),
        "VU": ("#D9772B", "#F4ECD8"), "NT": ("#B79A2E", "#171311"),
        "LC": ("#4E6844", "#F4ECD8"),
    }.get(c, ("#4E6844", "#F4ECD8"))
    return f'<span class="ipill" style="background:{bg};color:{fg}">{safe_esc(c)}</span>'


def photo_credit_str(ph):
    if not ph:
        return ""
    ft = ph.get("file_title") or ""
    if ft and ph.get("source") == "Wikimedia Commons":
        return f"Photo: {ph.get('author')} · {ph.get('license')} · Wikimedia Commons ({ft})"
    return f"Photo: {ph.get('author')} · {ph.get('license')} · {ph.get('source')}"


def smart_sky_colour(im, preferred_rgb):
    """Pick crisp terracotta/rust on bright skies, warm cream on dark moody skies."""
    if im is None:
        return tuple(preferred_rgb)
    w, h = im.size
    band = np.asarray(im.crop((0, int(h * 0.08), w, int(h * 0.34))).convert("L"), np.float32)
    lum = float(band.mean())
    if lum > 140:
        # Bright airy sky: rich terracotta/rust pops cleanly like NASHIK & GOA
        pr = tuple(preferred_rgb)
        if sum(pr) > 580:  # cream wouldn't read well on bright sky
            return (156, 52, 34)
        return pr
    if lum < 95:
        # Deep moody sky: warm parchment cream pops cleanly
        pr = tuple(preferred_rgb)
        if sum(pr) < 340:
            return (244, 236, 216)
        return pr
    return tuple(preferred_rgb)


def render_wave2_cover(m, slug, cov_lp, cov_im, cov_pm, url):
    """Render either NASHIK/GOA vintage word-in-sky (onecover.vint) or airy BEACHES cover."""
    mode = m.get("cover_mode", "vint")
    cred_line = safe_esc(photo_credit_str(cov_pm))

    if mode == "vint" and cov_pm and cov_lp and os.path.exists(cov_lp):
        vc = m["vint"]
        colour = tuple(vc["colour"]) if vc.get("fixed") else smart_sky_colour(cov_im, vc["colour"])  # fixed: chosen by eye
        fn = onecover.vint(
            vc["word"], vc["font"], colour, vc.get("wy", 29),
            vc["kicker"], vc["head"], vc["deck"],
            width=vc.get("width", 168), grade=vc.get("grade", "kodak"),
            ink=CREAM, deck_at="bottom", lines_at="row", fade=.76,
        )
        lines = [(ch[0] if len(ch[0]) <= 34 else ch[0][:35].rsplit(" ", 1)[0].rstrip(" ,&"), f"p. {5 + i}") for i, ch in enumerate(m["chapters"][:3])]
        ctx = dict(
            thumb=f"/app/data/{cov_pm['local_file']}",
            credit=cred_line,
            url=url,
            strap=f'{m["series"]} · Vol. {m["vol"]}',
            region=m["short"],
            foot="Free edition",
            lines=lines,
        )
        return f'<section class="page oc oc-vint">{fn(R, ctx)}</section>'

    # Airy BEACHES-style cover: wide display headline high in clean sky, bottom-anchored logo
    sm_line, big_word, tail_line, st_font = m["story"]
    cov_u = ""
    if cov_im is not None:
        cov_u = R.film.to_uri(R.film.grade(cov_im, vignette=.10, fade_top=.38, fade_bottom=.70))
    txt = CREAM
    lu = storycover.logo_uri(txt)
    if st_font == "wide":
        big_html = f'<span class="b wide" style="color:{txt}">{safe_esc(big_word.upper())}</span>'
        fs = magpages.fit_pt(big_word.upper(), 170, 74, "wide", lines=1)
    elif st_font == "serif":
        big_html = f'<span class="b serif" style="color:{txt}">{safe_esc(big_word)}</span>'
        fs = magpages.fit_pt(big_word, 184, 108, "serif", lines=1)
    else:
        big_html = f'<span class="b anton" style="color:{txt}">{safe_esc(big_word.upper())}</span>'
        fs = magpages.fit_pt(big_word.upper(), 184, 118, "anton", lines=1)

    items_li = "".join(
        f'<li><b>{safe_esc(ch[0] if len(ch[0]) <= 32 else ch[0][:33].rsplit(" ", 1)[0].rstrip(" ,&"))}</b> <span style="color:#E6DCC2">p.&nbsp;{5 + i}</span></li>'
        for i, ch in enumerate(m["chapters"][:4])
    )
    k_deck = f'{m["kpis"][0][0]} {m["kpis"][0][1]} · {(m["kpis"][3:] or m["kpis"][-1:])[0][0]}'
    parts = [
        f'<img class="s-bg" src="{cov_u}">' if cov_u else "",
        '<div class="s-scrim top"></div><div class="s-scrim bottom"></div>',
        f'<div class="s-strap" style="color:{txt}"><span>{safe_esc(m["series"])} · Vol. {safe_esc(m["vol"])}</span><span>{safe_esc(R.EDITION)}</span><span>Free field guide</span></div>',
        f'<div class="s-head top left" style="color:{txt};top:19mm;left:12mm">'
        f'<span class="sm">{safe_esc(sm_line)}</span>'
        f'<span class="bigwrap" style="font-size:{fs:.0f}pt">{big_html}</span>'
        f'<span class="tail">{safe_esc(tail_line)}</span>'
        f'<span class="deck" style="color:#E6DCC2">{safe_esc(re.sub(r"(?<=\w) ?– ?(?=\w)", " to ", k_deck))}</span></div>',
        f'<ul class="s-lines bottom right" style="bottom:46mm;color:{txt}"><li class="h" style="color:{MUSTARD}">Inside</li>{items_li}</ul>',
        f'<img class="s-logo bottom" src="{lu}">',
        f'<p class="s-credit" style="color:#DDD2B1;bottom:40mm">{cred_line}</p>' if cov_pm else "",
        f'<div class="s-foot" style="color:{txt};border-color:{txt}"><span>{safe_esc(url.replace("https://", ""))}</span>{R.barcode(slug, color=txt)}</div>',
    ]
    return f'<section class="page s-cover airy">{"".join(parts)}</section>'


def elev_ribbon_svg(trail, w_mm=176, h_mm=34, accent="#B3242B"):
    prof = trail.get("profile") or []
    if len(prof) < 2:
        return ""
    max_d = max(pt[0] for pt in prof) or float(trail.get("length_km") or 1)
    es = [pt[1] for pt in prof]
    lo, hi = min(es), max(es)
    pad_e = max(25.0, (hi - lo) * 0.18)
    min_e, max_e = max(0, lo - pad_e), hi + pad_e
    pl, pr, pt_p, pb = 15, 10, 6.5, 7.5
    iw, ih = w_mm - pl - pr, h_mm - pt_p - pb

    def xy(d, e):
        return pl + (d / max_d) * iw, pt_p + (1.0 - (e - min_e) / max(max_e - min_e, 1)) * ih

    pts = " ".join(f"{xy(d, e)[0]:.2f},{xy(d, e)[1]:.2f}" for d, e in prof)
    bx0, by0 = xy(0, min_e)
    bx1, _ = xy(max_d, min_e)
    area = f"M {bx0:.2f},{by0:.2f} " + " ".join(f"L {xy(d, e)[0]:.2f},{xy(d, e)[1]:.2f}" for d, e in prof) + f" L {bx1:.2f},{by0:.2f} Z"
    hd, he = max(prof, key=lambda x: x[1])
    hx, hy = xy(hd, he)
    anc = "end" if hx > w_mm - pr - 22 else ("start" if hx < pl + 16 else "middle")
    tx = min(w_mm - pr - 1, max(pl + 1, hx))
    mid_e = (lo + hi) / 2
    grid = ""
    for ev in (lo, mid_e, hi):
        _, yy = xy(0, ev)
        grid += f'<line x1="{pl}" y1="{yy:.2f}" x2="{w_mm - pr}" y2="{yy:.2f}" stroke="#9e8f76" stroke-width=".16" opacity=".6"/>'
        grid += f'<text x="{pl - 1.4}" y="{yy + .8:.2f}" text-anchor="end" font-family="Montserrat" font-weight="700" font-size="1.9" fill="#5a4c3e">{int(round(ev))} m</text>'
    return (
        f'<svg width="{w_mm}mm" height="{h_mm}mm" viewBox="0 0 {w_mm} {h_mm}">'
        f'{grid}<path d="{area}" fill="{accent}" opacity=".20"/>'
        f'<polyline points="{pts}" fill="none" stroke="{accent}" stroke-width=".9" stroke-linejoin="round" stroke-linecap="round"/>'
        f'<circle cx="{hx:.2f}" cy="{hy:.2f}" r="1.3" fill="#F2A91E" stroke="#171311" stroke-width=".35"/>'
        f'<text x="{tx:.2f}" y="{max(3.8, hy - 1.8):.2f}" text-anchor="{anc}" font-family="Montserrat" font-weight="800" font-size="2.0" fill="#171311">PEAK {int(round(he))} m</text>'
        f'<text x="{pl}" y="{h_mm - 2.0}" font-family="Montserrat" font-weight="700" font-size="1.8" fill="#5a4c3e">0 km</text>'
        f'<text x="{w_mm - pr}" y="{h_mm - 2.0}" text-anchor="end" font-family="Montserrat" font-weight="700" font-size="1.8" fill="#5a4c3e">{max_d:.1f} km</text>'
        f'</svg>'
    )


def map_with_trails(trails, pins, bbox, w=184, h=184, cid="w2map", exag=2.2):
    view = View(bbox, w, h, pad=0.05)
    lay = ""
    cols = ["#B3242B", "#D96B27", "#2A9D8F", "#F2A91E", "#457B9D", "#9B5DE5"]
    for i, t in enumerate(trails[:20]):
        gj = t.get("geojson")
        if gj:
            lay += R.route_layer(view, gj, color=cols[i % len(cols)], width=.9, casing=1.55)
    for num, lon, lat, col in pins:
        x, y = view.pt(lon, lat)
        if not (-1 <= x <= w + 1 and -1 <= y <= h + 1):
            continue
        lay += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.4" fill="{col}" stroke="#F4ECD8" stroke-width=".4"/>'
        lay += f'<text x="{x:.2f}" y="{y + .76:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="1.85" fill="#F4ECD8">{num}</text>'
    return maps.map_svg(view, px_per_mm=5, exag=exag, contours=True, parks=[], layers=lay, cid=cid, max_z=10)


def build(slug):
    meta_all = json.load(open(os.path.join(R.HERE, "data", "wave2_meta.json"), encoding="utf-8"))
    m = meta_all[slug]
    d = json.load(open(os.path.join(R.HERE, "data", f"wave2_{slug}.json"), encoding="utf-8"))
    trails = d["trails"]
    places = d["places"]
    wildlife = d["wildlife"]
    ph = d["photos"]
    short = m["short"]
    title = m["title"]
    url = f"{SITE_URL}{m['url_path']}"
    cr = R.Credits()

    def load_local(slot, where, max_px=1900, **kw):
        pm = ph.get(slot)
        if not pm:
            return None, None
        lp = os.path.join(R.HERE, "data", pm["local_file"])
        im = Image.open(lp).convert("RGB")
        if max(im.size) > max_px:
            im.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
        u = R.film.to_uri(R.film.grade(im, **kw))
        cr_meta = dict(pm)
        if pm.get("file_title"):
            cr_meta["title"] = pm["file_title"]
        cr.add(cr_meta, where)
        return u, pm

    # P1: Vintage NASHIK / GOA film-stock or airy BEACHES cover
    cov_pm = ph.get("cover")
    cov_lp, cov_im = None, None
    if cov_pm:
        cov_lp = os.path.join(R.HERE, "data", cov_pm["local_file"])
        cov_im = Image.open(cov_lp).convert("RGB")
        if max(cov_im.size) > 2000:
            cov_im.thumbnail((2000, 2000), Image.Resampling.LANCZOS)
        cr_meta = dict(cov_pm)
        if cov_pm.get("file_title"):
            cr_meta["title"] = cov_pm["file_title"]
        cr.add(cr_meta, f"Cover · {short}")
    p1 = render_wave2_cover(m, slug, cov_lp, cov_im, cov_pm, url)
    if onecover.has(slug) and onecover.PHOTOS.get(slug):  # vintage one-off cover
        oph = onecover.PHOTOS[slug]
        if oph.get("thumb") != (cov_pm or {}).get("thumb"):
            cr.items[:] = [it for it in cr.items if not str(it[0]).startswith("Cover")]
            cr.add(oph, f"Cover · {short}"); cr.items.insert(0, cr.items.pop())
        p1 = onecover.cover(R, slug, dict(thumb=oph["thumb"], credit=R.credit_line(oph), url=url, foot="Collector's edition",
                                          strap=f'{m["series"]} · Vol. {m["vol"]}', region=m.get("kicker", "").split(" · ")[-1],
                                          lines=[(re.sub(r"[\s_]+", " ", x["name"]).strip(), f'{x["length_km"]:.1f} km' if x.get("length_km") else (x.get("difficulty") or "Trail")) for x in trails[:3]]))

    # Dynamic TOC (19 pp)
    toc = [
        (3, f"{short} in numbers & seasons"),
        (4, "Complete shaded-relief atlas"),
    ]
    for i, ch in enumerate(m["chapters"]):
        toc.append((5 + i, ch[0]))
    for i, h in enumerate(m["heroes"]):
        toc.append((9 + i, f"Plate: {h[0]}"))
    toc += [
        (13, "Elevation profiles & terrain"),
        (14, "Wildlife & regional ecology"),
        (15, "Curated itineraries"),
        (16, "Craft, gear & field notes"),
        (17, "Before you go"),
        (18, "Credits & cartography"),
    ]
    tocli = "".join(f"<li><b>{pg}</b><span>{safe_esc(t)}</span></li>" for pg, t in toc)

    # P2: Editor
    ed_u, ed_pm = load_local("editor", f"From the editor · {short}", max_px=1450, vignette=.08)
    p2 = (
        f'<section class="page cpage">{W.runhead(short, "From the editor")}'
        f'<p class="wkick">{safe_esc(m["kicker"])}</p>'
        f'<h2 class="wh" style="font-size:24pt;line-height:1.04">{safe_esc(m["ed_h"])}</h2>'
        f'<div class="wed"><div class="l"><p>{magpages.dropcap(m["ed_p1"])}</p><p>{safe_esc(m["ed_p2"])}</p>'
        + (f'<figure class="cedimg"><img src="{ed_u}"><figcaption>{safe_esc(ed_pm["title"][:60])}. {safe_esc(photo_credit_str(ed_pm))}</figcaption></figure>' if ed_u else "")
        + f'</div><div class="r"><p class="wkick">Inside this volume</p><ol class="ctoc">{tocli}</ol></div></div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(title)}</span><span>2</span></div></section>'
    )

    # P3: Numbers & seasons
    kpi_html = "".join(f"<div><b>{safe_esc(a)}</b><span>{safe_esc(b)}</span></div>" for a, b in m["kpis"])
    sw_bars = "".join(
        f'<div style="background:{bg};color:{fg}">{mo}<small>{lbl}</small></div>'
        for mo, v in zip(MON, m["seasons"])
        for bg, fg, lbl in [{2: ("#B3242B", "#F4ECD8", "PEAK"), 1: ("#F2A91E", "#171311", "GOOD"), 0: ("#d8cdb4", "#6a5b4a", "OFF")}[v]]
    )
    segs = "".join(
        f'<div style="width:25%;background:{c};color:#F4ECD8">{safe_esc(ch[0].split(" ")[0][:10])}</div>'
        for ch, c in zip(m["chapters"], ("#B3242B", "#2C6E7F", "#D96B27", "#3E6B48"))
    )
    leg = "".join(
        f'<span><i style="background:{c}"></i>{safe_esc(ch[0][:22])}</span>'
        for ch, c in zip(m["chapters"], ("#B3242B", "#2C6E7F", "#D96B27", "#3E6B48"))
    )
    p3 = (
        f'<section class="page cpage">{W.runhead(short, "In numbers & seasons")}'
        f'<h2 class="wh">{safe_esc(short)} in numbers</h2>'
        f'<div class="cstats">{kpi_html}</div>'
        f'<p class="wkick">Monthly conditions &amp; best window</p>'
        f'<div class="sbar12">{sw_bars}</div>'
        f'<p class="wkick">Four geographic chapters in this volume</p>'
        f'<div class="ckbar">{segs}</div><div class="ckleg">{leg}</div>'
        f'<div class="geogrid">'
        f'<div class="gcard"><h5>Field strategy</h5><p>{safe_esc(R.trim(m["deck"], 175))}</p></div>'
        f'<div class="gcard"><h5>Mapped database assets</h5><p>This guide draws directly on {len(trails)} real Postgres GPS tracks, {len(places)} mapped landmarks and {len(wildlife)} verified research-grade wildlife observations.</p></div>'
        f'</div>'
        f'<div class="champbox"><h6>{safe_esc(m["champ_h"])}</h6><p>{safe_esc(m["champ_p"])}</p></div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(title)}</span><span>3</span></div></section>'
    )

    # P4: Master Atlas
    kp = [p for p in places if p.get("name")][:21]
    pins = [(i + 1, p["lon"], p["lat"], "#B3242B" if i < 6 else "#2C6E7F") for i, p in enumerate(kp)]
    key_html = "".join(f'<div><b>{i + 1}</b><span>{safe_esc(p["name"][:26])}</span></div>' for i, p in enumerate(kp))
    p4 = (
        f'<section class="page cpage">{W.runhead(short, "Shaded-relief atlas")}'
        f'<h2 class="wh">Complete relief atlas</h2>'
        f'<div class="atlas-map">{map_with_trails(trails, pins, d["atlas_bbox"], 184, 184, cid="w2m_" + slug[:8] + "_" + m["vol"], exag=2.1)}</div>'
        f'<div class="atlas-leg"><span><i style="background:#B3242B"></i>Priority sites</span>'
        f'<span><i style="background:#2C6E7F"></i>Landmarks &amp; valleys</span>'
        f'<span>Real Postgres GPS tracks on Mapzen DEM</span></div>'
        f'<div class="akey">{key_html}</div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(title)}</span><span>4</span></div></section>'
    )

    # P5-P8: 4 Chapters
    all_items = []
    for t in trails[:18]:
        all_items.append((
            t["name"],
            f'{t["length_km"]:.1f} km · +{t["gain_m"]} m · max {t["max_ele"]} m',
            f'A {t["difficulty"].lower()}-grade {t["kind"].replace("osm ", "")} spanning {t["length_km"]:.1f} km with {t["gain_m"]} m elevation gain, climbing up to {t["max_ele"]:,} m.',
            None, None,
        ))
    for p in places[:18]:
        if len(all_items) >= 24:
            break
        el_s = f'{p["ele_m"]:,} m · ' if p.get("ele_m") else ""
        ns_p = "N" if p["lat"] >= 0 else "S"
        ew_p = "E" if p["lon"] >= 0 else "W"
        all_items.append((
            p["name"],
            f'{el_s}{p["kind"].replace("_", " ")}',
            f'Mapped {p["kind"].replace("_", " ")} landmark positioned at {abs(p["lat"]):.2f}° {ns_p}, {abs(p["lon"]):.2f}° {ew_p} across the {short} relief zone.',
            p["lon"], p["lat"],
        ))
    while len(all_items) < 24:
        ref = kp[len(all_items) % max(len(kp), 1)]
        all_items.append((ref["name"], ref["kind"].replace("_", " "), m["deck"][:130], ref["lon"], ref["lat"]))

    ch_pages = []
    for idx, (cttl, ckicker) in enumerate(m["chapters"]):
        pg = 5 + idx
        chunk = all_items[idx * 6:(idx + 1) * 6]
        sa, sb = f"ch{idx+1}_a", f"ch{idx+1}_b"
        figs = []
        for sl in (sa, sb):
            u, pm = load_local(sl, cttl, max_px=1050, vignette=.06)
            if u:
                figs.append(f'<figure><img src="{u}"><figcaption>{safe_esc(pm["title"][:34])} · {safe_esc(pm["author"])}</figcaption></figure>')
        c_html = "".join(
            f'<div class="scard"><h4><em>{idx*6+i+1}</em>{safe_esc(nm[:30])}</h4>'
            f'<div class="cmeta">{safe_esc(mt)}</div>'
            f'<p>{safe_esc(R.trim(ds, 165))}</p></div>'
            for i, (nm, mt, ds, _, _) in enumerate(chunk)
        )
        cpins = pins[idx*4:(idx+1)*4]
        ch_pages.append(
            f'<section class="page cpage">{W.runhead(short, cttl)}'
            f'<p class="wkick">{safe_esc(ckicker)}</p>'
            f'<h2 class="wh" style="font-size:25pt">{safe_esc(cttl)}</h2>'
            f'<div class="ctop-strip"><div class="m">{map_with_trails(trails[idx*4:idx*4+8] or trails[:6], cpins, d["atlas_bbox"], 84, 74, cid="w2c_" + slug[:6] + "_" + str(pg), exag=2.0)}</div>'
            f'<div class="ph">{"".join(figs)}</div></div>'
            f'<div class="sgrid2">{c_html}</div>'
            f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(title)}</span><span>{pg}</span></div></section>'
        )

    # P9-P12: 4 Full-Bleed Dark-Room Hero Plates
    h_pages = []
    for i, (hnm, hsub) in enumerate(m["heroes"][:4]):
        pg = 9 + i
        hu, hpm = load_local(f"hero_{i+1}", hnm, max_px=1900, vignette=.10, fade_bottom=.68)
        h_pt = magpages.fit_pt(hnm.upper(), 180, 44, "anton", lines=1)
        note = m["culture"][i % len(m["culture"])][1]
        dl = "".join(f"<div><dt>{safe_esc(k)}</dt><dd>{safe_esc(v)}</dd></div>" for k, v in (
            ("Series", m["series"]), ("Volume", f"Vol. {m['vol']}"),
            ("Best season", m["kpis"][2][0]), ("Database", f"{len(trails)} tracks"),
            ("Highlight", hsub[:24]), ("Access", "Verify local rules"),
        ))
        h_pages.append(
            f'<section class="page wbig">' + (f'<img class="hero" src="{hu}">' if hu else "")
            + f'<div class="num">0{i+1}</div>'
            + (f'<p class="cap">{safe_esc(photo_credit_str(hpm))}</p>' if hpm else "")
            + f'<div class="txt"><h2 style="font-size:{h_pt:.0f}pt">{safe_esc(hnm)}</h2>'
            f'<p class="sci">{safe_esc(hsub)}</p>'
            f'<div class="cols"><p>{safe_esc(note)}</p><dl>{dl}</dl></div></div>'
            f'<div class="ft"><span>Bro Knows A Trail · {safe_esc(title)}</span><span>{pg}</span></div></section>'
        )

    # P13: Elevation Profiles & Terrain
    prof_trails = [t for t in trails if len(t.get("profile") or []) >= 4][:3]
    pitems = "".join(
        f'<div class="pitem" style="border-left-color:{col}">'
        f'<div class="phd"><b>{safe_esc(t["name"][:38])}</b>'
        f'<span>{t["length_km"]:.1f} km · +{t["gain_m"]} m · max {t["max_ele"]} m</span></div>'
        f'{elev_ribbon_svg(t, 176, 36, accent=col)}</div>'
        for t, col in zip(prof_trails, ("#B3242B", "#D96B27", "#2A9D8F"))
    )
    p13 = (
        f'<section class="page cpage">{W.runhead(short, "Elevation profiles")}'
        f'<h2 class="wh">Elevation profiles &amp; terrain</h2>'
        f'<p class="wdek">Real Postgres DEM elevation profiles plotted across headline routes inside {safe_esc(title)}.</p>'
        f'<div class="pstack">{pitems}</div>'
        f'<div class="champbox" style="margin-top:5mm"><h6>{safe_esc(m["champ_h"])}</h6><p>{safe_esc(m["champ_p"])}</p></div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(title)}</span><span>13</span></div></section>'
    )

    # P14: Wildlife & Ecology (Obsidian Dark Spread)
    wl_cards = ""
    for sp in wildlife[:6]:
        pm = sp["photo"]
        u = R.photo_uri(pm["thumb"], 880, vignette=.06)
        cr.add(pm, f"Wildlife · {sp['common_name']}")
        desc = f"Habitat: {sp['habitat'][:70]}." if sp.get("habitat") else f"{sp['obs_count']} research-grade sightings recorded in nearby protected reserves."
        if sp.get("peak_months"):
            desc += f" Peak: {sp['peak_months']}."
        wl_cards += (
            f'<div class="wlcard">' + (f'<img src="{u}">' if u else '<div style="height:42mm;background:#2f2723"></div>')
            + f'<div class="bx"><div class="whd"><b>{safe_esc(sp["common_name"][:24])}</b>{iucn_pill(sp["iucn"])}</div>'
            f'<span class="sci">{safe_esc(sp["sci_name"])}</span>'
            f'<p>{safe_esc(desc[:155])}</p></div></div>'
        )
    p14 = (
        f'<section class="page cdark">{W.runhead(short, "Wildlife & ecology")}'
        f'<p class="wkick">Biodiversity of {safe_esc(short)}</p>'
        f'<h2 class="wh">Wildlife &amp; ecology</h2>'
        f'<p class="wdek">Verified Creative Commons observations recorded across protected habitats in this region.</p>'
        f'<div class="wlgrid">{wl_cards}</div>'
        f'<div class="stbox"><h5>{safe_esc(m["wl_box_h"])}</h5><p>{safe_esc(m["wl_box_p"])}</p></div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(title)}</span><span>14</span></div></section>'
    )

    # P15: Curated Itineraries
    it_html = "".join(
        f'<div class="itcard"><span class="ey">{safe_esc(ey)}</span><h4>{safe_esc(h)}</h4>'
        f'<p>{safe_esc(body)}</p><div class="tip">{safe_esc(tip)}</div></div>'
        for ey, h, body, tip in m["itins"]
    )
    p15 = (
        f'<section class="page cpage">{W.runhead(short, "Curated itineraries")}'
        f'<h2 class="wh">Curated itineraries</h2>'
        f'<p class="wdek">Tested plans pairing scenic corridors, local pacing and realistic weather windows.</p>'
        f'<div class="itgrid">{it_html}</div>'
        f'<div class="champbox" style="margin-top:6mm"><h6>Packing &amp; pacing tip</h6>'
        f'<p>Match footwear to local substrate, carry layered weather protection regardless of forecast, start major approaches before peak midday glare and confirm local hut or park bookings ahead.</p></div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(title)}</span><span>15</span></div></section>'
    )

    # P16: Series-Specific Craft, Gear & Ethics
    cu_html = "".join(
        f'<div class="itcard" style="border-top-color:#B3242B"><span class="ey">Field Craft 0{i+1}</span><h4>{safe_esc(h)}</h4>'
        f'<p>{safe_esc(body)}</p></div>'
        for i, (h, body) in enumerate(m["culture"])
    )
    p16 = (
        f'<section class="page cpage">{W.runhead(short, "Craft, gear & field notes")}'
        f'<h2 class="wh">Craft, gear &amp; field notes</h2>'
        f'<p class="wdek">Series-specific knowledge, kit habits, etiquette and local lore that define {safe_esc(title)}.</p>'
        f'<div class="itgrid">{cu_html}</div>'
        f'<div class="champbox" style="margin-top:6mm;border-left-color:#2C6E7F"><h6>Leave it better than you found it</h6>'
        f'<p>Support small local guides, family-run homestays and regional craftspeople. Pack out every scrap of non-biodegradable waste and honour local sanctuary customs.</p></div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(title)}</span><span>16</span></div></section>'
    )

    # P17: Before You Go
    rl = "".join(f"<div><h5>{safe_esc(h)}</h5>{safe_esc(t)}</div>" for h, t in m["rules"])
    sos = "".join(f'<div><b{(" style=\'font-size:16pt\'" if len(a) > 6 else "")}>{safe_esc(a)}</b><span>{safe_esc(b)}</span></div>' for a, b in m["sos"])
    p17 = (
        f'<section class="page cpage">{W.runhead(short, "Before you go")}'
        f'<h2 class="wh">Before you go</h2>'
        f'<p class="wdek">Essential safety, permit, weather and low-impact ethics for {safe_esc(title)}.</p>'
        f'<div class="wrules">{rl}</div>'
        f'<div class="wsos">{sos}</div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(title)}</span><span>17</span></div></section>'
    )

    back_u, back_pm = load_local("back", f"Back cover · {short}", max_px=1800, vignette=.10)

    p18 = (
        f'<section class="flow wcred">{W.runhead(short, "Credits")}'
        f'<h2 class="wh">Credits</h2>{cr.html()}'
        f'<h3>Data &amp; cartography</h3>'
        f'<p>Trail geometries, DEM elevation profiles, landmarks and wildlife observations compiled from Bro Knows A Trail database, '
        f'OpenStreetMap © contributors (ODbL), iNaturalist research-grade observations (Creative Commons licences credited above) and Wikimedia Commons (filenames &amp; licences credited above). '
        f'Shaded relief terrain: Mapzen terrain tiles on AWS Open Data (SRTM, GMTED). Titles set in Anton, DM Serif Display, Fraunces and Montserrat (SIL Open Font License).</p>'
        f'</section>'
    )

    back = (
        f'<section class="page wback">'
        + (f'<img class="bg" src="{back_u}">' if back_u else "")
        + '<div class="wash"></div>'
        f'<h2>{m["back_h"]}</h2>'
        f'<p class="s">{safe_esc(m["back_s"])}</p>'
        f'<div class="q">{R.qr(url, 30)}{safe_esc(url.replace("https://", ""))}</div>'
        + (f'<p class="cr">{safe_esc(photo_credit_str(back_pm))}</p>' if back_pm else "")
        + f'<div class="ft"><span>Bro Knows A Trail · {safe_esc(title)}</span><span>{safe_esc(R.EDITION)}</span></div>'
        f'</section>'
    )

    css = (onecover.CSS + storycover.CSS + W.CSS + CSS).replace("APPDIR", R.HERE).replace("PAPERURI", R.film.paper_uri(R.CACHE))
    html = R.page_doc(title, p1 + p2 + p3 + p4 + "".join(ch_pages) + "".join(h_pages) + p13 + p14 + p15 + p16 + p17 + p18 + back, magpages.CSS3 + css)
    return R.to_pdf(html)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -I /app/wave2.py <slug>")
    sys.stdout.buffer.write(build(sys.argv[1]))
