"""Hidden Sanctuaries & Pocket Wild of India — 8-book series renderer (19 pages per book).
Covers:
  - Books 01–06: Hidden Sanctuaries of India (regional series)
  - Book 07: Bird Sanctuaries & Wetlands of India
  - Book 08: Pocket Wild — India's Smallest Parks (<10 km²)

Uses the approved Asia-24 storycover.py adaptive cover grammar.

    python -I /app/sanctuaries.py <slug> > <slug>.pdf
"""
import html as _html
import json
import os
import re
import sys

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

KIND_META = {
    "wildlife_sanctuary": ("Sanctuary",   "#B3242B", "#F4ECD8"),
    "bird_wetland":       ("Wetland",     "#2C6E7F", "#F4ECD8"),
    "pocket_forest":      ("Pocket wood", "#3E6B48", "#F4ECD8"),
    "national_park":      ("Nat. park",   "#F2A91E", "#171311"),
}

IUCN_COL = {
    "CR": ("#8E1B1B", "#F4ECD8"),
    "EN": ("#B3242B", "#F4ECD8"),
    "VU": ("#D9772B", "#F4ECD8"),
    "NT": ("#B79A2E", "#171311"),
    "LC": ("#4E6844", "#F4ECD8"),
    "DD": ("#7A6A58", "#F4ECD8"),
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
.cedimg figcaption{font-size:5.4pt;color:#6a5b4a;margin-top:1.1mm;line-height:1.3}
.ctoc{list-style:none;margin:0;padding:0;border-top:.3mm solid #241C1A}
.ctoc li{display:flex;justify-content:space-between;border-bottom:.18mm solid #cbbf9f;padding:1.45mm 0;font:600 7.9pt Archivo}
.ctoc li b{font:400 10.2pt Anton;color:#B3242B;width:8mm;flex:none}
.ctoc li span{flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* Overview KPIs */
.cstats{display:grid;grid-template-columns:repeat(3,1fr);gap:4mm 5mm;margin-bottom:5mm}
.cstats div{border-top:.65mm solid #241C1A;padding-top:2mm}
.cstats b{display:block;font:400 24pt/.98 Anton;color:#241C1A}
.cstats span{display:block;font:700 5.6pt Montserrat;letter-spacing:.15em;text-transform:uppercase;color:#6a5b4a;margin-top:1mm}
.sbar12{display:grid;grid-template-columns:repeat(12,1fr);gap:1.5mm;margin:2mm 0 5mm}
.sbar12 div{height:12mm;display:flex;flex-direction:column;align-items:center;justify-content:center;font:800 6pt Montserrat;letter-spacing:.08em}
.sbar12 div small{font-size:4.3pt;margin-top:.6mm;opacity:.88;text-transform:uppercase}
.ckbar{display:flex;height:9.5mm;margin:1.5mm 0 2mm}
.ckbar div{display:flex;align-items:center;padding-left:2.4mm;font:800 5.6pt Montserrat;letter-spacing:.12em;text-transform:uppercase;white-space:nowrap;overflow:hidden}
.ckleg{display:flex;gap:4.5mm;font:700 5.7pt Montserrat;letter-spacing:.13em;text-transform:uppercase;color:#4a3f37;margin-bottom:5mm;flex-wrap:wrap}
.ckleg i{display:inline-block;width:2.8mm;height:2.8mm;margin-right:1.4mm;vertical-align:-.4mm}
.geogrid{display:grid;grid-template-columns:1fr 1fr;gap:4mm 6mm;margin-top:2mm}
.gcard{border-top:.55mm solid #241C1A;background:rgba(244,236,216,.58);padding:3.2mm}
.gcard h5{font:400 13pt Anton;text-transform:uppercase;margin:0 0 1mm;color:#241C1A}
.gcard p{margin:0;font-size:8.3pt;line-height:1.44;color:#3a2f28}
.champbox{margin-top:5.5mm;background:#171311;color:#F4ECD8;padding:4.6mm 5.5mm;border-left:1.8mm solid #F2A91E}
.champbox h6{margin:0 0 1.2mm;font:800 6.1pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:#F2A91E}
.champbox p{margin:0;font:italic 10pt/1.38 DMSerifI;color:#EFE6D2}
/* Atlas */
.atlas-leg{display:flex;gap:5.5mm;margin:2.5mm 0 3mm;font:700 5.9pt Montserrat;letter-spacing:.13em;text-transform:uppercase;color:#4a3f37;flex-wrap:wrap}
.atlas-leg i{display:inline-block;width:3mm;height:3mm;border-radius:50%;margin-right:1.4mm;vertical-align:-.5mm}
.akey{columns:3;column-gap:5mm;font-size:6.5pt;line-height:1.42;margin-top:1mm}
.akey div{break-inside:avoid;border-bottom:.12mm solid #d0c4aa;padding:.65mm 0;display:flex;gap:1.3mm}
.akey b{font:400 8.4pt Anton;width:5mm;flex:none;color:#241C1A}
.akey span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* Chapter pages */
.ctop-strip{display:flex;gap:4.5mm;margin-bottom:3.5mm;height:74mm}
.ctop-strip .m{width:84mm;flex:none}
.ctop-strip .ph{flex:1;min-width:0;display:flex;flex-direction:column;gap:2.4mm}
.ctop-strip .ph figure{margin:0;flex:1;min-height:0;overflow:hidden}
.ctop-strip .ph img{width:100%;height:31.5mm;object-fit:cover;display:block}
.ctop-strip .ph figcaption{font-size:4.9pt;color:#6a5b4a;margin-top:.5mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sgrid2{display:grid;grid-template-columns:1fr 1fr;gap:3.2mm 5mm}
.scard{border-top:.48mm solid #241C1A;padding-top:1.7mm;break-inside:avoid;min-width:0}
.scard h4{font:400 10.6pt/1.04 Anton;text-transform:uppercase;margin:0 0 .8mm;color:#241C1A}
.scard h4 em{font-style:normal;color:#B3242B;margin-right:1.4mm}
.scard .cmeta{font:700 5.1pt Montserrat;letter-spacing:.09em;text-transform:uppercase;color:#5a4c3e;margin-bottom:.8mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.scard p{margin:0;font-size:7.2pt;line-height:1.35;color:#2f2622}
.scard .cm{font:700 5.2pt Montserrat;letter-spacing:.08em;text-transform:uppercase;color:#7A6A58;margin-top:.8mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kchip{display:inline-block;font:800 4.7pt Montserrat;letter-spacing:.1em;padding:.35mm 1.1mm;border-radius:.4mm;text-transform:uppercase;margin-right:1.1mm;vertical-align:.2mm}
/* Hero plates */
.wbig .cap{position:absolute;right:14mm;top:12.5mm;margin:0;font-size:5.1pt;color:#E6DCC2;background:rgba(23,19,17,.68);padding:.9mm 2mm;max-width:128mm;text-align:right}
.wbig img.hero{height:222mm}
.wbig .txt{top:206mm}
.chfoot figure{margin:0;width:89mm}.chfoot figcaption{font-size:5pt;color:#6a5b4a;margin-top:.6mm}
.stbox{margin-top:7mm}
.wfoot.onph{z-index:3;color:#F4ECD8;border-color:rgba(244,236,216,.6)}
.wbig h2{line-height:.95;margin:0 0 1mm;white-space:nowrap}
.wbig .sci{margin:0 0 3.8mm}
.wbig .cols{gap:9mm;align-items:start}
.wbig .cols p{flex:1.22;font-size:10.1pt;line-height:1.46}
.wbig dl{flex:1.12;display:grid;grid-template-columns:1fr 1.15fr;gap:2.4mm 4.5mm;margin:0}
.wbig dl div{min-width:0}
.wbig dt{margin-top:0}
.wbig dd{margin-top:.3mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* Stories dark plate */
.stgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:4.5mm;margin-top:3mm}
.stcard{background:#221C19;border-top:.55mm solid #F2A91E;overflow:hidden}
.stgrid.rows{display:block}.stgrid.rows .stcard{display:flex;margin-bottom:4mm}.stgrid.rows .bx{flex:1;padding:6mm}.stgrid.rows .stcard b{font-size:20pt}.stgrid.rows .stcard .sci{font-size:10pt}.stgrid.rows .stcard p{font-size:9.6pt;line-height:1.5}
.stgrid.rows img{width:104mm;flex:none}
.stcard img{width:100%;height:62mm;object-fit:cover;display:block;background:#2f2723}
.stcard .bx{padding:2.8mm 3.2mm}
.stcard .sthead{display:flex;justify-content:space-between;align-items:center;gap:2mm;margin-bottom:1.2mm}
.stcard b{display:block;font:400 12pt/1.05 Anton;text-transform:uppercase;color:#F4ECD8}
.stcard .sci{display:block;font:italic 7.6pt DMSerifI;color:#b8aa92;margin-bottom:1.4mm}
.stcard p{margin:0;font-size:7.3pt;line-height:1.4;color:#cfc2aa}
.ipill{display:inline-block;font:800 4.6pt Montserrat;letter-spacing:.12em;padding:.45mm 1.2mm;border-radius:.4mm;text-transform:uppercase;flex:none}
.stbox{margin-top:7mm;background:#221C19;border:.35mm solid #4a3f37;border-left:1.6mm solid #2C6E7F;padding:4.6mm 5.6mm}
.stbox h5{margin:0 0 1.2mm;font:800 6.2pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#F2A91E}
.stbox p{margin:0;font-size:8.6pt;line-height:1.48;color:#E6DCC2}
/* Density leaderboard & checklist */
.dboard{margin:2.5mm 0 5.5mm;border-top:.55mm solid #241C1A;padding-top:2.5mm}
.drow{display:flex;align-items:center;gap:3mm;margin-bottom:2.1mm}
.drow .dn{width:56mm;flex:none;font:700 7.1pt Archivo;color:#241C1A;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.drow .dbarw{flex:1;height:5.4mm;background:rgba(36,28,26,.09);position:relative}
.drow .dbar{height:100%;background:#B3242B;display:flex;align-items:center;justify-content:flex-end;padding-right:1.6mm;box-sizing:border-box}
.drow .dv{width:28mm;flex:none;text-align:right;font:800 6.2pt Montserrat;letter-spacing:.06em;color:#241C1A}
.drow .dv small{font-weight:600;color:#6a5b4a;margin-left:1mm}
.spchk{columns:2;column-gap:6mm;margin-top:2mm;font-size:7pt;line-height:1.42}
.spchk div{break-inside:avoid;border-bottom:.12mm solid #d0c4aa;padding:.95mm 0;display:flex;justify-content:space-between;gap:2mm;align-items:baseline}
.spchk .nm{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.spchk b{color:#241C1A}
.spchk i{color:#6a5b4a;font-family:DMSerifI;font-size:6.8pt;margin-left:1mm}
.spchk .rt{flex:none;display:flex;align-items:center;gap:1.4mm;font:700 5.2pt Montserrat;color:#5a4c3e}
/* SOS */
.wsos b{white-space:nowrap}
.wsos span{white-space:normal}
/* Back cover legibility scrim */
.wback .wash{position:absolute;top:0;right:0;bottom:0;left:0;background:linear-gradient(125deg,rgba(18,14,12,.76) 0%,rgba(18,14,12,.42) 55%,rgba(18,14,12,.68) 100%)!important}
"""


def safe_esc(s):
    return esc(_html.unescape(str(s or "")))


def kind_chip(tk):
    lbl, bg, fg = KIND_META.get(tk, ("Reserve", "#2C6E7F", "#F4ECD8"))
    return f'<span class="kchip" style="background:{bg};color:{fg}">{safe_esc(lbl)}</span>'


def iucn_pill(code):
    c = (code or "LC").upper()
    bg, fg = IUCN_COL.get(c, ("#4E6844", "#F4ECD8"))
    return f'<span class="ipill" style="background:{bg};color:{fg}">{safe_esc(c)}</span>'


def best_months_lbl(seq):
    seq = seq or []
    good = [MON_FULL[i] for i, v in enumerate(seq[:12]) if v == 2]
    if not good:
        good = [MON_FULL[i] for i, v in enumerate(seq[:12]) if v >= 1]
    if not good or len(good) >= 11:
        return "Year-round"
    ix = [i for i in range(12) if MON_FULL[i] in good]
    a = next((i for i in ix if (i - 1) % 12 not in ix), ix[0])  # a season that runs over the new year reads Nov–Feb, not Jan–Dec
    b = next((i for i in ix if (i + 1) % 12 not in ix and (i - a) % 12 + 1 == len(ix)), None)
    if b is not None and len(good) > 1:
        return f"{MON_FULL[a]}–{MON_FULL[b]}"
    return f"{good[0]}–{good[-1]}" if len(good) > 2 else ", ".join(good)


def span(best):
    """'Jan, Nov-Dec' -> 'Nov–Jan'"""
    ix = R.maps.best_set(best); v = [2 if i in ix else 0 for i in range(12)]
    runs = sum((i - 1) % 12 not in ix for i in ix)
    return best_months_lbl(v) if ix and runs <= 1 else str(best or "")


def short_name(name, maxlen=32):
    s = str(name or "").replace("Wildlife Sanctuary", "WLS").replace("National Park", "NP").replace("Conservation Reserve", "CR")
    return s if len(s) <= maxlen else s[:maxlen - 1].rstrip(" ,.-") + "…"


def atlas_svg(parks, bbox, w, h, cid="sat", max_z=6, r=2.3, fs=2.0, subset=False):
    view = View(bbox, w, h, pad=0.05)
    lay = ""
    for p in parks:
        x, y = view.pt(p["lon"], p["lat"])
        if not (-2 <= x <= w + 2 and -2 <= y <= h + 2):
            continue
        col, fg = KIND_META.get(p.get("type_key"), ("", "#2C6E7F", "#F4ECD8"))[1:]
        lay += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{col}" stroke="#171311" stroke-width=".35"/>'
        lay += f'<text x="{x:.2f}" y="{y + fs * .36:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="{fs}" fill="{fg}">{p["num"]}</text>'
    return maps.map_svg(view, px_per_mm=5 if subset else 4, exag=1.9, contours=False, parks=[], layers=lay, cid=cid, max_z=max_z)


def adaptive_cover(d, cov_u, cov_im, cov_meta, url):
    """Exact Asia-24 storycover.py grammar: rotating logo, quiet-zone headline, mixed fonts, photo-pulled accent."""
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
    if where == "mid":
        where = "bottom"
    vivid = bool(accent) and (
        max(int(accent[i:i + 2], 16) for i in (1, 3, 5))
        - min(int(accent[i:i + 2], 16) for i in (1, 3, 5))
    ) > 105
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
    strap_left = "Collector's edition" if no_n >= 7 else f"Sanctuaries · No. {no_n:02d}"
    parts.append(
        f'<div class="s-strap" style="color:{txt}">'
        f'<span>{strap_left}</span><span>{safe_esc(R.EDITION)}</span><span>Free wildlife guide</span></div>'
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
        big_html = f'<span class="b serif" style="color:{hl}">{safe_esc(big_word)}</span>'
        fs = magpages.fit_pt(big_word, 184, 108, "serif", lines=1)
    elif st_font == "wide":
        big_html = f'<span class="b wide" style="color:{hl}">{safe_esc(big_word.upper())}</span>'
        fs = magpages.fit_pt(big_word.upper(), 168, 68, "wide", lines=1)
    else:
        big_html = f'<span class="b anton" style="color:{hl}">{safe_esc(big_word.upper())}</span>'
        fs = magpages.fit_pt(big_word.upper(), 184, 114, "anton", lines=1)

    pos = f"top:{head_top}mm" if where == "top" else "bottom:30mm"
    pos += ";left:12mm"
    parts.append(
        f'<div class="s-head {where} {side}" style="color:{txt};{pos}">'
        f'<span class="sm">{safe_esc(sm_line)}</span>'
        f'<span class="bigwrap" style="font-size:{fs:.0f}pt">{big_html}</span>'
        f'<span class="tail">{safe_esc(tail_line)}</span>'
        f'<span class="deck" style="color:#E6DCC2">{d["total_parks"]} sanctuaries · {safe_esc(d["region_label"])}</span></div>'
    )

    by_id = {p["id"]: p for p in d["parks"]}
    heroes = d["photos"]["heroes"]
    cl_where = "bottom" if where != "bottom" else "upper"
    items_li = "".join(
        f'<li><b>{safe_esc(short_name(by_id[h["park_id"]]["name"], 22))}</b> '
        f'<span style="color:{lsub}">{by_id[h["park_id"]]["species_count"]:,} sp · p.&nbsp;{9 + i}</span></li>'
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
        cred_bottom = "41mm" if logo == "bottom" else "20.5mm"
        sp_tag = f"{cov_meta.get('common_name', '')} · " if cov_meta.get("common_name") else ""
        parts.append(
            f'<p class="s-credit" style="color:#DDD2B1;bottom:{cred_bottom}">'
            f'{safe_esc(sp_tag)}{R.credit_line(cov_meta)}</p>'
        )
    parts.append(
        f'<div class="s-foot" style="color:{txt};border-color:{txt}">'
        f'<span>{safe_esc(url.replace("https://", ""))}</span>{R.barcode(d["slug"], color=txt)}</div>'
    )
    return f'<section class="page s-cover">{"".join(parts)}</section>'


def foot(title, n):
    return f'<div class="wfoot"><span>Bro Knows A Trail · Hidden sanctuaries · {safe_esc(title)}</span><span>{n}</span></div>'


try:
    PAGES = json.load(open(os.path.join(R.HERE, "data", "sanct_pages.json"), encoding="utf-8"))
except (OSError, ValueError):
    PAGES = {}


def build(slug):
    path = os.path.join(R.HERE, "data", f"sanctuaries_{slug}.json")
    d = json.load(open(path, encoding="utf-8"))
    title = d["title"]
    url = f"{SITE_URL}/wildlife/"
    x = PAGES.get(slug) or {}  # copy, chapters and photos chosen by hand (data/sanct_pages.json)
    xp = x.get("photos") or {}
    if x.get("chapters"):
        byn = {p["num"]: p for p in d["parks"]}; d["chapters"], order = [], []
        for ci, c in enumerate(x["chapters"]):
            cs = [byn[n] for n in c["parks"]]; lo = [p["lon"] for p in cs]; la = [p["lat"] for p in cs]
            px, py = max(1.2, .18 * (max(lo) - min(lo))), max(1.2, .18 * (max(la) - min(la)))
            d["chapters"].append(dict(key=f"c{ci}", title=c["title"], kicker=c["kicker"], bbox=[min(lo) - px, min(la) - py, max(lo) + px, max(la) + py]))
            for p in cs: p["chapter"] = f"c{ci}"; order.append(p)
        d["photos"]["chapters"] = {f"c{i}": [q for q in (xp.get(f"a{i}"), xp.get(f"b{i}")) if q] for i in range(len(x["chapters"]))}
        if x.get("heroes"):
            d["photos"]["heroes"] = [dict(park_id=byn[n]["id"], photo=xp.get(f"hero{n}") or next(h["photo"] for h in d["photos"]["heroes"] if h["park_id"] == byn[n]["id"])) for n in x["heroes"]]
        for p in order: p["note"] = (x.get("notes") or {}).get(str(p["num"]), p["note"])
        for p in order: p["type_key"] = (x.get("types") or {}).get(str(p["num"]), p["type_key"])
        for i, p in enumerate(order, 1): p["num"] = i
        d["parks"] = order
    for st, tx in zip(d.get("stories") or [], x.get("stories") or []): st["text"] = tx
    d["deck"] = x.get("deck") or d["deck"]
    d["subtitle"] = re.sub(r"^Collector.s Edition · ", "Hidden sanctuaries · ", d["subtitle"])
    parks = d["parks"]
    by_id = {p["id"]: p for p in parks}
    chapters = d["chapters"]
    ph = d["photos"]
    heroes = ph["heroes"]
    checklist = d.get("checklist") or []

    cr = R.Credits()
    used = set()

    def take(pm, px=1600, where="", **kw):
        if not pm or not pm.get("thumb"):
            sys.stderr.write(f"[WARN] missing photo: {where}\n")
            return None
        if pm["thumb"] in used:
            return None
        u = R.photo_uri(pm["thumb"], px, **kw)
        if not u:
            sys.stderr.write(f"[WARN] dropped photo: {where} {pm['thumb']}\n")
            return None
        used.add(pm["thumb"])
        cr.add(pm, where)
        return u

    # Page 1: Asia-24 adaptive cover
    cov_meta = ph.get("cover")
    cov_u = take(cov_meta, 2000, f"Cover · {title}", vignette=.08, fade_top=.46, fade_bottom=.64)
    cov_im = R.photo_img(cov_meta["thumb"], 600) if cov_meta else None
    p1 = adaptive_cover(d, cov_u, cov_im, cov_meta, url)
    import onecover
    if onecover.has(slug) and onecover.PHOTOS.get(slug):  # vintage one-off cover
        oph = onecover.PHOTOS[slug]
        if oph.get('thumb') != (cov_meta or {}).get('thumb') and not oph.get('local_file'):
            cr.items[:] = [it for it in cr.items if not str(it[0]).startswith('Cover')]
            cr.add(oph, f'Cover · {title}' if 'title' in dir() else 'Cover'); cr.items.insert(0, cr.items.pop())
        p1 = onecover.cover(R, slug, dict(thumb=oph['thumb'], credit=R.credit_line(oph), url=url, foot='Free edition', strap=f"{"Hidden sanctuaries"} · No. {int(d['issue']):02d}", region=d.get("region_label", ""), lines=[(short_name(by["name"], 24), f'{by["species_count"]:,} species · p. {9 + i}') for i, by in ((i, {x["id"]: x for x in d["parks"]}[h["park_id"]]) for i, h in enumerate(d["photos"]["heroes"][:3]))]))

    # Dynamic TOC
    toc = [
        (3, "Biodiversity, size & seasons"),
        (4, "The sanctuary atlas"),
    ]
    for i, ch in enumerate(chapters):
        toc.append((5 + i, ch["title"]))
    for i, h in enumerate(heroes[:6]):
        toc.append((9 + i, short_name(by_id[h["park_id"]]["name"], 30)))
    toc += [
        (15, "Species spotlights"),
        (16, "Longest lists and what to look for"),
        (17, "Before you visit"),
        (18, "Credits"),
    ]
    tocli = "".join(f"<li><b>{pg}</b><span>{safe_esc(t)}</span></li>" for pg, t in toc)

    # Page 2: Editor + Contents
    ed_meta = ph.get("editor")
    ed_u = take(ed_meta, 1400, f"From the editor · {title}", vignette=.08)
    champ = max(parks, key=lambda q: q["species_count"])
    p_a = (
        f"The big tiger reserves draw the crowds. A lot of India's wildlife lives in smaller places: "
        f"a hill at the edge of a city, a river island, a marsh behind a housing colony. "
        f"This issue maps {len(parks)} of them, {d['combined_area_km2']:,.0f} km² in all."
    )
    if x.get("editor"): p_a = x["editor"][0]
    p_b = (
        f"The longest list belongs to {champ['name']}, where {champ['species_count']:,} species have been "
        f"recorded in and around {champ['area_km2']:.1f} km². Lists like these grow with every visitor who "
        f"writes down what they saw, so a short one often means few people have looked."
    )
    if x.get("editor"): p_b = x["editor"][1]
    ed_body = f"<p>{magpages.dropcap(p_a)}</p><p>{safe_esc(p_b)}</p>"
    ed_cap = f"{ed_meta['common_name']} ({ed_meta['sci_name']}) · recorded in {ed_meta.get('park_name', title)}" if ed_meta else title
    ed_fig = (
        f'<figure class="cedimg"><img src="{ed_u}"><figcaption>{safe_esc(ed_cap)}. {R.credit_line(ed_meta)}</figcaption></figure>'
        if ed_u else ""
    )
    p2 = (
        f'<section class="page cpage">{W.runhead(title, "From the editor")}'
        f'<p class="wkick">{safe_esc(d["subtitle"])} · {safe_esc(d["region_label"])}</p>'
        f'<h2 class="wh" style="font-size:24pt;line-height:1.02">{safe_esc(d["deck"])}</h2>'
        f'<div class="wed"><div class="l">{ed_body}{ed_fig}</div>'
        f'<div class="r"><p class="wkick">Inside this issue</p><ol class="ctoc">{tocli}</ol></div></div>'
        f'{foot(title, "2")}</section>'
    )

    # Page 3: Biodiversity, size & seasons
    n_ws = sum(1 for p in parks if p["type_key"] == "wildlife_sanctuary")
    n_bw = sum(1 for p in parks if p["type_key"] == "bird_wetland")
    n_pf = sum(1 for p in parks if p["type_key"] == "pocket_forest")
    n_np = sum(1 for p in parks if p["type_key"] == "national_park")
    tot = len(parks) or 1
    peak = best_months_lbl(d.get("seasons_m"))
    sw_bars = ""
    for i, m in enumerate(MON):
        v = (d.get("seasons_m") or [1] * 12)[i]
        bg, fg, lbl = {
            2: ("#B3242B", "#F4ECD8", "PEAK"),
            1: ("#F2A91E", "#171311", "GOOD"),
            0: ("#d8cdb4", "#6a5b4a", "QUIET"),
        }.get(v, ("#d8cdb4", "#6a5b4a", "—"))
        sw_bars += f'<div style="background:{bg};color:{fg}">{m}<small>{lbl}</small></div>'
    segs_html = ""
    for cnt, bg, fg, nm in (
        (n_ws, "#B3242B", "#F4ECD8", "sanctuary"),
        (n_bw, "#2C6E7F", "#F4ECD8", "wetland"),
        (n_pf, "#3E6B48", "#F4ECD8", "pocket"),
        (n_np, "#F2A91E", "#171311", "nat. park"),
    ):
        if cnt <= 0:
            continue
        pct = 100.0 * cnt / tot
        ctr = ";padding-left:0;justify-content:center" if pct < 20 else ""
        lbl = f"{cnt}" if pct < 9 else f"{cnt} {nm}"
        segs_html += f'<div style="width:{pct:.1f}%;background:{bg};color:{fg}{ctr}">{lbl}</div>'

    p3 = (
        f'<section class="page cpage">{W.runhead(title, "Biodiversity & seasons")}'
        f'<h2 class="wh">Biodiversity, size &amp; seasons</h2>'
        f'<div class="cstats">'
        f'<div><b>{len(parks)}</b><span>sanctuaries featured</span></div>'
        f'<div><b>{d["combined_area_km2"]:,.0f} km²</b><span>combined area</span></div>'
        f'<div><b>{sorted(p["area_km2"] for p in parks)[0]:.2f} km²</b><span>smallest</span></div>'
        f'<div><b>{d["max_species"]:,}</b><span>richest single list</span></div>'
        f'<div><b>{d["max_threatened"]}</b><span>most threatened taxa</span></div>'
        f'<div><b>{safe_esc(peak)}</b><span>best visiting window</span></div>'
        f'</div>'
        f'<p class="wkick">Seasonal visiting index</p>'
        f'<div class="sbar12">{sw_bars}</div>'
        f'<p class="wkick">The {len(parks)} protected areas in this issue, by habitat type</p>'
        f'<div class="ckbar">{segs_html}</div>'
        f'<div class="ckleg">'
        f'<span><i style="background:#B3242B"></i>Sanctuary ({n_ws})</span>'
        f'<span><i style="background:#2C6E7F"></i>Wetland &amp; bird ({n_bw})</span>'
        f'<span><i style="background:#3E6B48"></i>Pocket wood ({n_pf})</span>'
        f'<span><i style="background:#F2A91E"></i>National park ({n_np})</span>'
        f'</div>'
        f'<div class="geogrid">'
        f'<div class="gcard"><h5>When to visit</h5><p>Post-monsoon and winter months bring migratory birds, clearer visibility and cooler mornings across most reserves. Check individual state forest department notices for monsoon closures and nesting restrictions.</p></div>'
        f'<div class="gcard"><h5>Field craft &amp; permits</h5><p>Smaller reserves reward slow footwork at first light rather than long jeep circuits. Carry binoculars, neutral clothing, drinking water and a forest gate ticket where entry is regulated by state departments.</p></div>'
        f'</div>'
        f'<div class="champbox"><h6>The longest list</h6>'
        f'<p>{safe_esc(champ["name"])}: {champ["species_count"]:,} species recorded in and around '
        f'{champ["area_km2"]:.1f} km².</p></div>'
        f'{foot(title, "3")}</section>'
    )

    # Page 4: Sanctuary Atlas
    key_html = "".join(f'<div><b>{p["num"]}</b><span>{safe_esc(short_name(p["name"], 30))}</span></div>' for p in parks)
    p4 = (
        f'<section class="page cpage">{W.runhead(title, "The sanctuary atlas")}'
        f'<h2 class="wh">The sanctuary atlas</h2>'
        f'<div class="atlas-map">{atlas_svg(parks, d["atlas_bbox"], 184, 184, cid=f"sa{d['issue']}", max_z=6, r=2.3, fs=2.0)}</div>'
        f'<div class="atlas-leg">'
        f'<span><i style="background:#B3242B"></i>Wildlife sanctuary</span>'
        f'<span><i style="background:#2C6E7F"></i>Bird &amp; wetland</span>'
        f'<span><i style="background:#3E6B48"></i>Pocket wood</span>'
        f'<span><i style="background:#F2A91E"></i>National park</span>'
        f'</div>'
        f'<div class="akey">{key_html}</div>'
        f'{foot(title, "4")}</section>'
    )

    # Pages 5-8: 4 Chapter Spreads
    ch_pages = []
    for idx, ch in enumerate(chapters):
        pg = 5 + idx
        cs = [p for p in parks if p["chapter"] == ch["key"]]
        figs = []
        for pm in ph["chapters"].get(ch["key"]) or []:
            u = take(pm, 1100, ch["title"], vignette=.06)
            if u:
                cap = f"{pm.get('caption') or pm.get('common_name') or ''} · {R.tidy_author(pm['author'])} · {pm.get('license') or ''}"
                if len(cap) > 100:
                    cap = cap[:99].rstrip(" .,-·") + "…"
                figs.append(f'<figure><img src="{u}"><figcaption>{safe_esc(cap)}</figcaption></figure>')
        cards = "".join(
            f'<div class="scard">'
            f'<h4><em>{p["num"]}</em>{safe_esc(short_name(p["name"], 32))}</h4>'
            f'<div class="cmeta">{kind_chip(p["type_key"])}{p["area_km2"]:.1f} km² · {p["species_count"]:,} species</div>'
            f'<p>{safe_esc(R.trim(p["note"], 270))}</p>'
            f'<div class="cm">Best: {safe_esc(span(p["best_months"]))} · {p["threatened_count"]} threatened</div>'
            f'</div>'
            for p in cs
        )
        lead = xp.get(f"lead{idx}")
        lu = take(lead, 2000, ch["title"], vignette=.08, fade_top=.55, fade_bottom=.62) if lead else None
        if lu:  # full-width opener; the map sits among the cards
            ch_pages.append(
                f'<section class="page cpage"><img src="{lu}" style="position:absolute;left:0;top:0;width:210mm;height:112mm;object-fit:cover">'
                f'<div style="position:absolute;left:14mm;right:14mm;top:82mm;color:#F4ECD8"><p class="wkick" style="color:#F4ECD8">{safe_esc(ch["kicker"])}</p>'
                f'<h2 class="wh" style="font-size:36pt;color:#F4ECD8;margin:0">{safe_esc(ch["title"])}</h2></div>'
                f'<p style="position:absolute;right:14mm;top:113.5mm;margin:0;font-size:5.2pt;color:#6a5b4a">{safe_esc(lead.get("caption") or "")} · {R.credit_line(lead)}</p>'
                f'<div style="padding-top:104mm"><div style="float:left;width:62mm">{atlas_svg(cs, ch["bbox"], 62, 80, cid=f"sc{d['issue']}{pg}", max_z=8, r=2.3, fs=1.9, subset=True)}</div>'
                f'<div class="sgrid2" style="margin-left:67mm;width:115mm;grid-template-columns:55mm 55mm;gap:3mm 5mm">{cards}</div></div>'
                f'<div class="chfoot" style="position:absolute;left:14mm;bottom:17mm;width:182mm;display:flex;gap:4mm">{"".join(figs).replace("<img ", f'<img style="width:89mm;height:{38 if len(cs) > 6 else 58}mm;object-fit:cover;object-position:50% 75%;display:block" ')}</div>'
                f'{foot(title, str(pg))}</section>')
            continue
        ch_pages.append(
            f'<section class="page cpage">{W.runhead(title, ch["title"])}'
            f'<p class="wkick">{safe_esc(ch["kicker"])}</p>'
            f'<h2 class="wh" style="font-size:27pt">{safe_esc(ch["title"])}</h2>'
            f'<div class="ctop-strip"><div class="m">{atlas_svg(cs, ch["bbox"], 84, 74, cid=f"sc{d['issue']}{pg}", max_z=8, r=2.5, fs=2.1, subset=True)}</div>'
            f'<div class="ph">{"".join(figs)}</div></div>'
            f'<div class="sgrid2">{cards}</div>'
            f'{foot(title, str(pg))}</section>'
        )

    # Pages 9-14: 6 Full-Bleed Dark-Room Hero Plates
    h_pages = []
    for i, h in enumerate(heroes[:6]):
        p = by_id[h["park_id"]]
        pm = h["photo"]
        pg = 9 + i
        u = take(pm, 1900, p["name"], vignette=.10, fade_bottom=.68)
        disp_nm = short_name(p["name"], 28)
        h_pt = magpages.fit_pt(disp_nm.upper(), 180, 44, "anton", lines=1)
        cap_sp = pm["caption"] + " · " if pm and pm.get("caption") else f"Featured species: {pm['common_name']} ({pm['sci_name']}) · " if pm and pm.get("common_name") else ""
        dl = "".join(
            f"<div><dt>{safe_esc(k)}</dt><dd>{safe_esc(v)}</dd></div>"
            for k, v in (
                ("Type", KIND_META.get(p["type_key"], ("Sanctuary",))[0]),
                ("Area", f'{p["area_km2"]:.1f} km²'),
                ("Recorded species", f'{p["species_count"]:,}'),
                ("Threatened", f'{p["threatened_count"]} species'),
                ("Best months", span(p["best_months"])),
            )
        )
        h_pages.append(
            f'<section class="page wbig">' + (f'<img class="hero" src="{u}">' if u else "")
            + f'<div class="num">{p["num"]:02d}</div>'
            + (f'<p class="cap">{safe_esc(cap_sp)}{R.credit_line(pm)}</p>' if pm else "")
            + f'<div class="txt"><h2 style="font-size:{h_pt:.0f}pt">{safe_esc(disp_nm)}</h2>'
            f'<p class="sci">{safe_esc(next((c["title"] for c in chapters if c["key"] == p["chapter"]), title))}</p>'
            f'<div class="cols"><p>{safe_esc(p["note"])}</p><dl>{dl}</dl></div></div>'
            f'<div class="ft"><span>Bro Knows A Trail · Hidden sanctuaries · {safe_esc(title)}</span><span>{pg}</span></div></section>'
        )

    # Page 15: Species Spotlights (Obsidian Dark Spread)
    st_cards = ""
    st_phs = ph.get("stories") or []
    stories = d.get("stories") or []
    for i in range(min(3, len(stories))):
        st = stories[i]
        pm = st_phs[i] if i < len(st_phs) else None
        u = take(pm, 900, f"Spotlight · {st['title']}", vignette=.08) if pm else None
        img_h = f'<img src="{u}">' if u else '<div style="height:56mm;background:#2f2723"></div>'
        st_cards += (
            f'<div class="stcard">{img_h}<div class="bx">'
            f'<div class="sthead"><b>{safe_esc(st["title"][:28])}</b>{iucn_pill(st.get("iucn"))}</div>'
            f'<span class="sci">{safe_esc(st.get("sci_name") or "")}</span>'
            f'<p>{safe_esc(st["text"][:220])}</p></div></div>'
        )
    p15 = (
        f'<section class="page cdark">{W.runhead(title, "Species spotlights")}'
        f'<p class="wkick">Natural history · {safe_esc(d["region_label"])}</p>'
        f'<h2 class="wh">Species spotlights</h2>'
        f'<p class="wdek">Three animals recorded in these reserves.</p>'
        f'<div class="stgrid rows">{st_cards}</div>'
        f'<div class="stbox"><h5>Why small sanctuaries matter</h5>'
        f'<p>A small reserve is somewhere to stop on the way: a tank between fields, a creek behind a city, a wood on a ridge. '
        f'Even one square kilometre keeps its nesting trees and its water, '
        f'and the bigger parks can be hundreds of kilometres away.</p></div>'
        f'{foot(title, "15")}</section>'
    )

    # Page 16: Density Leaderboard & Flagship Checklist
    top_d = sorted(parks, key=lambda q: -q["species_count"])[:10]
    max_d = max((q["species_count"] for q in top_d), default=1) or 1
    drows = "".join(
        f'<div class="drow">'
        f'<span class="dn">{p["num"]}. {safe_esc(short_name(p["name"], 28))}</span>'
        f'<div class="dbarw"><div class="dbar" style="width:{max(6.0, 100.0 * p["species_count"] / max_d):.1f}%"></div></div>'
        f'<span class="dv">{p["species_count"]:,}<small>{p["area_km2"]:.1f} km²</small></span>'
        f'</div>'
        for p in top_d
    )
    chk_html = "".join(
        f'<div><span class="nm"><b>{safe_esc(c["common_name"][:24])}</b><i>{safe_esc(c["sci_name"][:22])}</i></span>'
        f'<span class="rt">{c["parks"]}p {iucn_pill(c["iucn"])}</span></div>'
        for c in ([q for q in checklist if q.get("group") == "Birds"] if slug.startswith("bird") else checklist)[:18]
    )
    p16 = (
        f'<section class="page cpage">{W.runhead(title, "Lists")}'
        f'<h2 class="wh">Longest lists</h2>'
        f'<p class="wdek">Where the most species have been recorded, and some to look for. A long list usually means many visitors as well as many species.</p>'
        f'<p class="wkick">Species recorded in and around each reserve</p>'
        f'<div class="dboard">{drows}</div>'
        f'<p class="wkick" style="margin-top:5mm">What to look for, and how many of these reserves have it</p>'
        f'<div class="spchk">{chk_html}</div>'
        f'{foot(title, "16")}</section>'
    )

    # Page 17: Before you visit
    rules = [
        ("Check entry permits first", "Many smaller sanctuaries open at sunrise and close before dusk; several require online or gate tickets issued by the state forest department."),
        ("Move quietly on foot", "Walk slowly, wear muted earth colours and avoid bright flashes or playback calls so nesting birds and shy mammals stay undisturbed."),
        ("Dress for the micro-climate", "Coastal marshes and western slopes bring humidity, leeches and sudden showers; carry gaiters, dry bags and plenty of water."),
        ("Stay strictly on trails", "Habitat edges around pocket reserves are fragile. Never enter fenced restoration zones, mudflats or restricted nesting islands."),
        ("Leave zero trace", "Pack out every wrapper, bottle and snack packet. Plastic waste in small urban parks and wetlands causes disproportionate harm to wildlife."),
        ("Log sightings responsibly", "Upload non-sensitive observations to iNaturalist, but always obscure exact coordinates for threatened owls, reptiles and orchids."),
    ]
    rl = "".join(f"<div><h5>{safe_esc(h)}</h5>{safe_esc(t)}</div>" for h, t in rules)
    sos_html = (
        '<div><b>112</b><span>India emergency helpline</span></div>'
        '<div><b>1926</b><span>Wildlife &amp; forest helpline (state coverage varies)</span></div>'
        '<div><b style="font-size:17pt">iNaturalist</b><span>Citizen-science sighting log</span></div>'
    )
    p17 = (
        f'<section class="page cpage">{W.runhead(title, "Before you visit")}'
        f'<h2 class="wh">Before you visit</h2>'
        f'<p class="wdek">Small places feel every visitor. A few habits make a difference.</p>'
        f'<div class="wrules">{rl}</div>'
        f'<div class="wsos">{sos_html}</div>'
        f'{foot(title, "17")}</section>'
    )

    # Back cover BEFORE credits!
    back_meta = xp.get("back") or ph.get("back")
    back_u = take(back_meta, 1800, f"Back cover · {title}", vignette=.10)

    p18 = (
        f'<section class="flow wcred">{W.runhead(title, "Credits")}'
        f'<h2 class="wh">Credits</h2>{cr.html()}'
        f'<h3>Data &amp; cartography</h3>'
        f'<p>Boundaries and places: OpenStreetMap © contributors (ODbL) '
        f'and species lists from iNaturalist observations. '
        f'Shaded relief terrain: Mapzen terrain tiles on AWS Open Data (SRTM, GMTED). Titles set in Anton, DM Serif Display and Montserrat (SIL Open Font License).</p>'
        f'</section>'
    )

    back = (
        f'<section class="page wback">'
        + (f'<img class="bg" src="{back_u}">' if back_u else "")
        + '<div class="wash"></div>'
        f'<h2>Small wilds,<br>big life.</h2>'
        f'<p class="s">Explore every sanctuary in {safe_esc(title)} with live species checklists and regional maps. Free, no sign-up.</p>'
        f'<div class="q">{R.qr(url, 30)}{safe_esc(url.replace("https://", ""))}</div>'
        + (f'<p class="cr">{safe_esc((back_meta.get("caption") or back_meta["common_name"]) + " · ") if back_meta and (back_meta.get("caption") or back_meta.get("common_name")) else ""}{R.credit_line(back_meta)}</p>' if back_meta else "")
        + f'<div class="ft"><span>Bro Knows A Trail · Hidden sanctuaries · {safe_esc(title)}</span><span>{safe_esc(R.EDITION)}</span></div>'
        f'</section>'
    )

    css = (storycover.CSS + W.CSS + CSS + __import__('onecover').CSS).replace("APPDIR", R.HERE).replace("PAPERURI", R.film.paper_uri(R.CACHE))
    fills = [xp[k] for k in sorted(xp) if k.startswith("fill")]
    kids = [p2, p3, p15, p16, p17] if fills else None
    if kids:
        done = R.fill_pages([p2, p3, p16, p17], magpages.CSS3 + css, fills, cr, min_mm=45)
        p2, p3, p16, p17 = [h.replace('class="wfoot"', 'class="wfoot onph"') if h != o else h for h, o in zip(done, (p2, p3, p16, p17))]
        p18 = re.sub(r"(<h2 class=\"wh\">Credits</h2>).*?(<h3>Data)", lambda m: m[1] + cr.html() + m[2], p18, flags=re.S)
    html = R.page_doc(
        f"{title} · Hidden sanctuaries",
        p1 + p2 + p3 + p4 + "".join(ch_pages) + "".join(h_pages) + p15 + p16 + p17 + p18 + back,
        magpages.CSS3 + css,
    )
    return R.to_pdf(html)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -I /app/sanctuaries.py <slug> > <slug>.pdf")
    sys.stdout.buffer.write(build(sys.argv[1]))
