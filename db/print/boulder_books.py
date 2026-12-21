"""Bespoke Karnataka Collector's Editions (19 pages each):
  - hampi       -> Hampi: Hikes, Lakes & Ruins   (Vijayanagara Temple-Gold Double-Frame cover)
  - ramanagara  -> Ramanagara: Hikes & Boulders  (Granite Monolith Asymmetric Editorial cover)

    python -I /app/boulder_books.py hampi > hampi-hikes-ruins.pdf
    python -I /app/boulder_books.py ramanagara > ramanagara-boulders-hikes.pdf
"""
import html as _html
import json
import os
import re
import sys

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

CSS = """
.cpage{background:url(PAPERURI) #EFE6D2;background-size:120mm;padding:12mm 13mm 0}
.cdark{background:#151210;color:#F4ECD8;padding:12mm 13mm 0}
.cdark .wrun{color:#b8aa92;border-bottom-color:#4a3f37}
.cdark .wh{color:#F4ECD8}
.cdark .wdek{color:#cfc2aa}
.cdark .wfoot{color:#9a8d78}
.cdark .wkick{color:#F2A91E}

/* ======== COVER 1: HAMPI — VIJAYANAGARA TEMPLE-GOLD DOUBLE FRAME ======== */
.hcov{background:#1B140E;color:#F6EED9}
.hcov img.bg{position:absolute;top:0;left:0;width:210mm;height:297mm;object-fit:cover;object-position:center center}
.hcov .scrim{position:absolute;top:0;right:0;bottom:0;left:0;background:linear-gradient(180deg,rgba(20,14,9,.72) 0%,rgba(20,14,9,.18) 38%,rgba(20,14,9,.15) 62%,rgba(20,14,9,.82) 100%)}
.hcov .frame-o{position:absolute;top:8mm;right:8mm;bottom:8mm;left:8mm;border:.55mm solid #E6B655;pointer-events:none}
.hcov .frame-i{position:absolute;top:10.6mm;right:10.6mm;bottom:10.6mm;left:10.6mm;border:.18mm solid rgba(230,182,85,.58);pointer-events:none}
.hcov .topblk{position:absolute;left:16mm;right:16mm;top:16mm;text-align:center}
.hcov .topblk img{height:6.2mm;width:auto;display:inline-block;margin-bottom:4.5mm}
.hcov .topblk .ey{display:block;font:700 5.6pt Montserrat;letter-spacing:.30em;text-transform:uppercase;color:#E6B655;margin-bottom:3mm}
.hcov .topblk h1{font:400 84pt/.88 DMSerif;letter-spacing:-.015em;color:#F6EED9;margin:0}
.hcov .orn{display:flex;align-items:center;justify-content:center;gap:4mm;margin:4mm auto 3mm;width:82mm}
.hcov .orn i{flex:1;height:.28mm;background:#E6B655;opacity:.85}
.hcov .orn span{font-size:8pt;color:#E6B655;line-height:1}
.hcov .topblk .sub{display:block;font:italic 22pt/1.08 DMSerifI;color:#F2B94B;margin:0}
.hcov .botblk{position:absolute;left:16mm;right:16mm;bottom:15mm;text-align:center}
.hcov .strip{border-top:.22mm solid rgba(230,182,85,.55);border-bottom:.22mm solid rgba(230,182,85,.55);padding:2.2mm 0;font:700 5.5pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#F6EED9;margin-bottom:2.8mm}
.hcov .meta{display:flex;justify-content:space-between;align-items:center;font:600 4.9pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#D9C9A8}
.hcov .meta em{font-style:normal;letter-spacing:.03em;text-transform:none;color:#CFC0A2;font-size:4.7pt}

/* ======== COVER 2: RAMANAGARA — GRANITE MONOLITH ASYMMETRIC EDITORIAL ======== */
.rcov{background:#161311;color:#F4ECD8}
.rcov img.bg{position:absolute;top:0;left:0;width:210mm;height:297mm;object-fit:cover;object-position:center center}
.rcov .scrim{position:absolute;top:0;right:0;bottom:0;left:0;background:linear-gradient(180deg,rgba(18,15,13,.56) 0%,rgba(18,15,13,.08) 36%,rgba(18,15,13,.22) 56%,rgba(18,15,13,.88) 100%)}
.rcov .topbar{position:absolute;left:13mm;right:13mm;top:12mm;display:flex;justify-content:space-between;align-items:center}
.rcov .topbar img{height:5.8mm;width:auto}
.rcov .topbar span{font:700 5.4pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#F4ECD8}
.rcov .block{position:absolute;left:13mm;right:13mm;bottom:23mm;border-left:2.4mm solid #D96B27;padding-left:5.5mm}
.rcov .block .ey{display:block;font:800 5.9pt Montserrat;letter-spacing:.28em;text-transform:uppercase;color:#F2A91E;margin-bottom:2.2mm}
.rcov .block h1{font-family:Fraunces;font-variation-settings:"opsz" 144,"wght" 800,"SOFT" 35,"WONK" 0;font-weight:800;line-height:.88;letter-spacing:-.02em;color:#F4ECD8;margin:0}
.rcov .block .it{display:block;font:italic 18.5pt/1.12 DMSerifI;color:#F2A91E;margin-top:2.4mm}
.rcov .block .pks{display:block;font:700 5.3pt/1.5 Montserrat;letter-spacing:.20em;text-transform:uppercase;color:#DDD2B1;margin-top:3.5mm}
.rcov .ft{position:absolute;left:13mm;right:13mm;bottom:10.5mm;border-top:.22mm solid rgba(244,236,216,.5);padding-top:2mm;display:flex;justify-content:space-between;align-items:center;font:600 4.9pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#CFC2AA}
.rcov .ft em{font-style:normal;text-transform:none;letter-spacing:.02em;font-size:4.7pt;max-width:110mm;text-align:right}

/* Interior shared styles */
.cedimg{margin:4mm 0 0}
.cedimg img{width:100%;height:110mm;object-fit:cover;display:block}
.cedimg figcaption{font-size:5.2pt;color:#6a5b4a;margin-top:1.1mm;line-height:1.3}
.ctoc{list-style:none;margin:0;padding:0;border-top:.3mm solid #241C1A}
.ctoc li{display:flex;justify-content:space-between;border-bottom:.16mm solid #cbbf9f;padding:1.4mm 0;font:600 7.8pt Archivo}
.ctoc li b{font:400 10pt Anton;color:#B3242B;width:7.5mm;flex:none}
.ctoc li span{flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cstats{display:grid;grid-template-columns:repeat(3,1fr);gap:3.8mm 5mm;margin-bottom:4.6mm}
.cstats div{border-top:.65mm solid #241C1A;padding-top:1.8mm}
.cstats b{display:block;font:400 23pt/.98 Anton;color:#241C1A}
.cstats span{display:block;font:700 5.4pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#6a5b4a;margin-top:.9mm}
.sbar12{display:grid;grid-template-columns:repeat(12,1fr);gap:1.4mm;margin:1.8mm 0 4.8mm}
.sbar12 div{height:11.5mm;display:flex;flex-direction:column;align-items:center;justify-content:center;font:800 5.8pt Montserrat;letter-spacing:.08em}
.sbar12 div small{font-size:4.2pt;margin-top:.5mm;opacity:.9;text-transform:uppercase}
.ckbar{display:flex;height:9.2mm;margin:1.5mm 0 2mm}
.ckbar div{display:flex;align-items:center;padding-left:2.4mm;font:800 5.6pt Montserrat;letter-spacing:.12em;text-transform:uppercase;white-space:nowrap;overflow:hidden}
.ckleg{display:flex;gap:4.5mm;font:700 5.7pt Montserrat;letter-spacing:.13em;text-transform:uppercase;color:#4a3f37;margin-bottom:5mm;flex-wrap:wrap}
.ckleg i{display:inline-block;width:2.8mm;height:2.8mm;margin-right:1.4mm;vertical-align:-.4mm}
.geogrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4mm 5.5mm;margin-top:2mm;box-sizing:border-box}
.gcard{border-top:.55mm solid #241C1A;background:rgba(244,236,216,.62);padding:3.2mm;box-sizing:border-box;min-width:0}
.gcard h5{font:400 12.6pt Anton;text-transform:uppercase;margin:0 0 1mm;color:#241C1A}
.gcard p{margin:0;font-size:8.2pt;line-height:1.44;color:#3a2f28}
.champbox{margin-top:5mm;background:#171311;color:#F4ECD8;padding:4.4mm 5.5mm;border-left:2mm solid #D96B27}
.champbox h6{margin:0 0 1.2mm;font:800 6pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:#F2A91E}
.champbox p{margin:0;font:italic 9.8pt/1.38 DMSerifI;color:#EFE6D2}
/* Atlas */
.atlas-leg{display:flex;gap:5mm;margin:2.5mm 0 2.8mm;font:700 5.8pt Montserrat;letter-spacing:.12em;text-transform:uppercase;color:#4a3f37;flex-wrap:wrap}
.atlas-leg i{display:inline-block;width:3mm;height:3mm;border-radius:50%;margin-right:1.4mm;vertical-align:-.5mm}
.akey{columns:3;column-gap:5mm;font-size:6.4pt;line-height:1.4}
.akey div{break-inside:avoid;border-bottom:.12mm solid #d0c4aa;padding:.6mm 0;display:flex;gap:1.3mm}
.akey b{font:400 8.2pt Anton;width:4.8mm;flex:none;color:#B3242B}
.akey span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* Chapters */
.ctop-strip{display:flex;gap:4.5mm;margin-bottom:3.5mm;height:74mm}
.ctop-strip .m{width:84mm;flex:none}
.ctop-strip .ph{flex:1;min-width:0;display:flex;flex-direction:column;gap:2.4mm}
.ctop-strip .ph figure{margin:0;flex:1;min-height:0;overflow:hidden}
.ctop-strip .ph img{width:100%;height:31.5mm;object-fit:cover;display:block}
.ctop-strip .ph figcaption{font-size:4.9pt;color:#6a5b4a;margin-top:.5mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sgrid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:3.2mm 5mm;box-sizing:border-box}
.scard{border-top:.48mm solid #241C1A;padding-top:1.7mm;break-inside:avoid;min-width:0;box-sizing:border-box}
.scard h4{font:400 10.6pt/1.04 Anton;text-transform:uppercase;margin:0 0 .8mm;color:#241C1A}
.scard h4 em{font-style:normal;color:#B3242B;margin-right:1.4mm}
.scard .cmeta{font:700 5.1pt Montserrat;letter-spacing:.09em;text-transform:uppercase;color:#5a4c3e;margin-bottom:.8mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.scard p{margin:0;font-size:7.3pt;line-height:1.36;color:#2f2622}
.kchip{display:inline-block;font:800 4.6pt Montserrat;letter-spacing:.1em;padding:.35mm 1.1mm;border-radius:.4mm;text-transform:uppercase;margin-right:1.1mm;vertical-align:.2mm}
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
/* Elevation profiles (P14) */
.pstack{display:flex;flex-direction:column;gap:3.2mm;margin-top:2mm}
.pitem{background:rgba(255,252,244,.65);border:.2mm solid #cbbf9f;border-left:1.8mm solid #B3242B;padding:2.2mm 2.8mm 1.5mm}
.pitem .phd{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:1mm}
.pitem .phd b{font:400 11.4pt Anton;text-transform:uppercase;color:#241C1A}
.pitem .phd span{font:700 5.3pt Montserrat;letter-spacing:.12em;text-transform:uppercase;color:#5a4c3e}
/* Wildlife Dark Spread (P15) */
.wlgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:3.8mm 4.2mm;margin-top:2.8mm}
.wlcard{background:#221C19;border-top:.55mm solid #F2A91E;overflow:hidden}
.wlcard img{width:100%;height:42mm;object-fit:cover;display:block;background:#2f2723}
.wlcard .bx{padding:2.4mm 2.8mm}
.wlcard .whd{display:flex;justify-content:space-between;align-items:center;gap:1.5mm;margin-bottom:.6mm}
.wlcard b{font:400 10.6pt/1.05 Anton;text-transform:uppercase;color:#F4ECD8}
.wlcard .sci{display:block;font:italic 7.2pt DMSerifI;color:#b8aa92;margin-bottom:.8mm}
.wlcard p{margin:0;font-size:6.8pt;line-height:1.35;color:#cfc2aa}
.ipill{display:inline-block;font:800 4.4pt Montserrat;letter-spacing:.12em;padding:.35mm 1mm;border-radius:.35mm;text-transform:uppercase;flex:none}
.stbox{margin-top:5mm;background:#221C19;border:.35mm solid #4a3f37;border-left:1.8mm solid #D96B27;padding:4mm 5mm}
.stbox h5{margin:0 0 1mm;font:800 6pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#F2A91E}
.stbox p{margin:0;font-size:8.2pt;line-height:1.45;color:#E6DCC2}
/* Itineraries (P16) */
.itgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4mm 5mm;margin-top:3mm;box-sizing:border-box}
.itcard{background:rgba(255,252,244,.72);border:.22mm solid #cbbf9f;border-top:1.8mm solid #241C1A;padding:3.4mm 4mm;box-sizing:border-box}
.itcard .ey{font:800 5.3pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#B3242B;display:block;margin-bottom:.8mm}
.itcard h4{font:400 14pt/1.02 Anton;text-transform:uppercase;color:#241C1A;margin:0 0 1.4mm}
.itcard p{margin:0;font-size:7.8pt;line-height:1.42;color:#2f2622}
.itcard .tip{margin-top:2mm;padding-top:1.6mm;border-top:.16mm solid #d0c4aa;font:700 5.5pt Montserrat;letter-spacing:.08em;text-transform:uppercase;color:#5a4c3e}
/* Back cover */
.wback .wash{position:absolute;top:0;right:0;bottom:0;left:0;background:linear-gradient(125deg,rgba(18,14,12,.76) 0%,rgba(18,14,12,.42) 55%,rgba(18,14,12,.68) 100%)!important}
"""


def safe_esc(s):
    return esc(_html.unescape(str(s or "")))


def iucn_pill(code):
    c = (code or "LC").upper()
    bg, fg = {"CR": ("#8E1B1B", "#F4ECD8"), "EN": ("#B3242B", "#F4ECD8"), "VU": ("#D9772B", "#F4ECD8"),
              "NT": ("#B79A2E", "#171311"), "LC": ("#4E6844", "#F4ECD8")}.get(c, ("#4E6844", "#F4ECD8"))
    return f'<span class="ipill" style="background:{bg};color:{fg}">{safe_esc(c)}</span>'


def photo_credit_str(ph):
    if not ph:
        return ""
    ft = ph.get("file_title") or ""
    if ft and ph.get("source") == "Wikimedia Commons":
        return f"Photo: {ph.get('author')} · {ph.get('license')} · Wikimedia Commons ({ft})"
    return f"Photo: {ph.get('author')} · {ph.get('license')} · {ph.get('source')}"


def elev_ribbon_svg(trail, w_mm=176, h_mm=34, accent="#B3242B"):
    prof = trail.get("profile") or []
    if len(prof) < 2:
        return ""
    max_d = max(pt[0] for pt in prof) or float(trail.get("length_km") or 1)
    es = [pt[1] for pt in prof]
    lo, hi = min(es), max(es)
    pad_e = max(25.0, (hi - lo) * 0.18)
    min_e, max_e = max(0, lo - pad_e), hi + pad_e
    pl, pr, pt_p, pb = 14, 10, 6, 7.5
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
        f'<text x="{tx:.2f}" y="{max(3.6, hy - 1.8):.2f}" text-anchor="{anc}" font-family="Montserrat" font-weight="800" font-size="2.0" fill="#171311">PEAK {int(round(he))} m</text>'
        f'<text x="{pl}" y="{h_mm - 2.0}" font-family="Montserrat" font-weight="700" font-size="1.8" fill="#5a4c3e">0 km</text>'
        f'<text x="{w_mm - pr}" y="{h_mm - 2.0}" text-anchor="end" font-family="Montserrat" font-weight="700" font-size="1.8" fill="#5a4c3e">{max_d:.1f} km</text>'
        f'</svg>'
    )


def map_with_trails(trails, pins, bbox, w=184, h=184, cid="bmap", exag=2.2):
    view = View(bbox, w, h, pad=0.05)
    lay = ""
    cols = ["#B3242B", "#D96B27", "#2A9D8F", "#F2A91E", "#457B9D", "#9B5DE5"]
    for i, t in enumerate(trails):
        gj = t.get("geojson")
        if gj:
            lay += R.route_layer(view, gj, color=cols[i % len(cols)], width=.95, casing=1.7)
    for num, lon, lat, col in pins:
        x, y = view.pt(lon, lat)
        if not (-1 <= x <= w + 1 and -1 <= y <= h + 1):
            continue
        lay += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.5" fill="{col}" stroke="#F4ECD8" stroke-width=".42"/>'
        lay += f'<text x="{x:.2f}" y="{y + .78:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="1.9" fill="#F4ECD8">{num}</text>'
    return maps.map_svg(view, px_per_mm=5, exag=exag, contours=True, parks=[], layers=lay, cid=cid, max_z=12)


def render_hampi_cover(cov_u, cov_pm):
    logo = f"file://{R.BRAND}/logo-cream.svg"
    return (
        '<section class="page hcov">'
        + (f'<img class="bg" src="{cov_u}">' if cov_u else "")
        + '<div class="scrim"></div><div class="frame-o"></div><div class="frame-i"></div>'
        f'<div class="topblk"><img src="{logo}">'
        '<span class="ey">Vijayanagara · Karnataka · Tungabhadra</span>'
        '<h1>Hampi</h1>'
        '<div class="orn"><i></i><span>◆</span><i></i></div>'
        '<p class="sub">Hikes, Lakes &amp; Ruins</p></div>'
        '<div class="botblk">'
        '<div class="strip">Matanga · Anjanadri · Sanapur Lake · Anegundi · Vittala</div>'
        f'<div class="meta"><span>Special Edition · No. 12</span><em>{safe_esc(photo_credit_str(cov_pm))}</em><span>{safe_esc(R.EDITION)}</span></div>'
        '</div></section>'
    )


def render_ramanagara_cover(cov_u, cov_pm):
    logo = f"file://{R.BRAND}/logo-cream.svg"
    return (
        '<section class="page rcov">'
        + (f'<img class="bg" src="{cov_u}">' if cov_u else "")
        + '<div class="scrim"></div>'
        f'<div class="topbar"><img src="{logo}"><span>12.72° N · 77.28° E · 50 km SW of Bengaluru</span></div>'
        '<div class="block">'
        '<span class="ey">Karnataka Granite Country · Special Edition No. 13</span>'
        '<h1 style="font-size:66pt">Ramanagara</h1>'
        '<span class="it">Hikes, Boulders &amp; Monolith Ridges</span>'
        '<span class="pks">Savandurga · Ramadevara Betta · Handigundi · Bhimana Khindi · Kabbaladurga</span>'
        '</div>'
        f'<div class="ft"><span>trails.broknowsaspot.online</span><em>{safe_esc(photo_credit_str(cov_pm))}</em></div>'
        '</section>'
    )


def build_config(mode):
    if mode == "hampi":
        return {
            "data_file": "hampi.json",
            "book_title": "Hampi: Hikes, Lakes & Ruins",
            "short": "Hampi",
            "kicker": "Special Edition · No. 12 · Vijayanagara & Tungabhadra",
            "ed_h": "Granite empires, sunrise ridges & mirror lakes",
            "ed_p1": "Few landscapes on Earth stack 2.5-billion-year-old granite boulders beneath the ruins of a medieval capital beside a living river valley. Hampi rewards early walkers: climb Matanga or Anjanadri before dawn, drift across Sanapur Lake or Pampa Sarovar, then trace royal bazaars on foot before the afternoon heat arrives.",
            "ed_p2": "This bespoke 19-page guide combines 15 real GPS trail tracks from Postgres, 19 granite peaks, caves and lakes, Daroji Sloth Bear Sanctuary wildlife, DEM elevation profiles, and a walking-and-lake three-day itinerary across both banks of the Tungabhadra.",
            "kpis": [("15", "GPS trails mapped"), ("19", "peaks, caves & lakes"), ("684 m", "highest point (Kammata)"), ("14th C.", "Vijayanagara capital"), ("Nov–Feb", "prime walking season"), ("70+", "bouldering sectors")],
            "seasons": [2, 2, 1, 0, 0, 0, 0, 1, 1, 1, 2, 2],
            "champ_h": "Why Hampi is India’s bouldering & walking capital",
            "champ_p": "Two banks, one unforgettable world: the south bank delivers monumental UNESCO temple bazaars and Matanga Hill, while the northern Anegundi bank preserves paddy fields, quiet lake cliffs, prehistoric rock art and world-class granite bouldering.",
            "chips": [("Hike", "#B3242B", "#F4ECD8"), ("Lake", "#2C6E7F", "#F4ECD8"), ("Ruins", "#D96B27", "#F4ECD8"), ("Cave", "#3E6B48", "#F4ECD8")],
            "chapters": [
                ("Sunrise Hills & Boulder Hikes", "Chapter 01 · Granite ridges", "ch1_a", "ch1_b", [76.43, 15.30, 76.50, 15.38], [
                    ("Matanga Hill", "Hike", "481 m · 30–40 min", "Central 360° vantage over Virupaksha, Hampi Bazaar and the boulder sea. Start 45 minutes before dawn with a headlamp."),
                    ("Anjanadri Hill", "Hike", "529 m · 575 steps", "North-bank summit ridge linked to Hanuman’s birthplace; sweeping sunset views across paddy fields and Tungabhadra bends."),
                    ("Hemakuta Hill", "Hike", "458 m · easy sunset", "Broad granite whaleback studded with early-era stone pavilions and triple-shrined shrines just above Virupaksha Temple."),
                    ("Malayavanta Hill", "Hike", "478 m · quiet ridge", "Eastern sunrise viewpoint built around a giant boulder shrine, far quieter than Matanga with dramatic golden-hour silhouettes."),
                    ("Rushyamuka Hill", "Hike", "468 m · 6 km loop", "Boulder-strewn river ridge north of Virupaksha following scenic shoreline paths and historic stepping stones."),
                    ("Kammata Durga Fort", "Hike", "684 m · summit fort", "The highest hill in the wider Hampi region, rewarding a brisk half-day detour with ruined battlements and panoramic plateau views."),
                ]),
                ("Lakes, River & Coracle Bends", "Chapter 02 · Tungabhadra & reservoirs", "ch2_a", "ch2_b", [76.41, 15.31, 76.49, 15.39], [
                    ("Sanapur Lake", "Lake", "North bank · cliff & water", "Turquoise rocky reservoir tucked among golden boulders — famed for sunrise reflections, quiet shore paths and cliff views."),
                    ("Pampa Sarovar", "Lake", "Anegundi edge", "Sacred lotus lake tucked inside a granite amphitheatre below Anjanadri; cool shaded stone mandapas make an ideal mid-morning halt."),
                    ("Tungabhadra River Walk", "Lake", "2.5 km riverside", "Links Virupaksha ghats eastward past river-carved Shiva lingams and boulder rapids straight toward the Vittala precinct."),
                    ("Vittalaraya Pushkarani", "Ruins", "Stepped tank", "Monumental square stepped tank beside Vittala’s bazaar street, designed for royal processions and mirror-still morning light."),
                    ("Swimming Spot Boulders", "Lake", "North-bank pool", "Deep granite-lined bend off Sanapur’s lower canal — confirm currents and water release levels locally before dipping."),
                    ("Kamalapur Tank", "Lake", "South edge", "Historic Vijayanagara irrigation reservoir feeding banana and sugarcane fields beneath the Royal Enclosure hills."),
                ]),
                ("Vijayanagara Ruins on Foot", "Chapter 03 · Temples & bazaars", "ch3_a", "ch3_b", [76.44, 15.31, 76.50, 15.35], [
                    ("Vittala Temple & Chariot", "Ruins", "UNESCO centrepiece", "Famous carved stone chariot and musical colonnade overlooking the eastern river corridor — arrive at 08:30 opening light."),
                    ("Krishna Bazaar", "Ruins", "0.4 km walk", "Wide pillared 16th-century market avenue descending from Krishna Temple toward a sunlit stepped tank and green paddies."),
                    ("Sule Bazaar & Achyutaraya", "Ruins", "0.3 km walk", "Atmospheric valley boulevard framed by Matanga Hill behind you and twin granite spurs glowing amber at dusk."),
                    ("Kampabhupa Pathway", "Ruins", "1.6 km track", "Ancient stone-flagged trail connecting the Royal Enclosure across quiet granite outcrops toward the river’s northern bend."),
                    ("Lotus Mahal & Zanana", "Ruins", "Royal Enclosure", "Indo-Islamic stucco pavilion set inside walled gardens, cooled by stone water channels engineered five centuries ago."),
                    ("Virupaksha Gopuram", "Ruins", "Active shrine", "Towering 50-metre gateway anchoring Hampi’s living bazaar — the starting landmark for nearly every south-bank foot circuit."),
                ]),
                ("Anegundi, Caves & Daroji Edge", "Chapter 04 · Beyond the main ruins", "ch4_a", "ch4_b", [76.45, 15.25, 76.59, 15.38], [
                    ("Anegundi Fort", "Ruins", "484 m · north bank", "Older than Hampi itself: stone gates, hilltop shrines and sweeping views over palm-lined coracle channels."),
                    ("Prehistoric Cave Paintings", "Cave", "422 m · rock art", "Neolithic ochre paintings tucked beneath giant overhanging slabs near Anegundi — carry respectful curiosity and never touch pigment."),
                    ("Sugriva’s Cave", "Cave", "425 m · river edge", "Natural boulder cavern streaked with red and white bands beside the ancient Tungabhadra crossing and ritual flagstones."),
                    ("Vali Cave Hike", "Cave", "0.5 km · +30 m", "Short rocky scramble weaving past mossy granite slabs and sculpted overhangs along the northern ridge."),
                    ("Daroji Sloth Bear Trail", "Hike", "4.1 km · 572 m", "Scrub-covered boulder hills 15 km southeast of Hampi protecting India’s richest sloth bear population, peafowl and wild boar."),
                    ("Nisani Gudda", "Hike", "598 m · wild ridge", "Remote eastern granite crest looking straight toward Daroji’s drythorn hills and quiet agricultural plains."),
                ]),
            ],
            "heroes": [
                ("hero_matanga", "01", "Matanga Hill", "481 m · Dawn above the ruined empire", "The single highest viewpoint inside the central Hampi bowl — watching mist lift off Virupaksha and Achyutaraya as thousands of granite tors turn burnt gold.", [("Elevation", "481 m"), ("Climb time", "30–40 min"), ("Best light", "05:45–07:00"), ("Access", "Steps & boulder path"), ("Views", "360° Hampi"), ("Carry", "Headlamp & water")]),
                ("hero_anjana", "02", "Anjanadri Hill", "529 m · The sunset spire of the north bank", "Reached via 575 whitewashed steps rising out of emerald rice paddies, Anjanadri commands the broadest panorama across Anegundi, Sanapur and the river valley.", [("Elevation", "529 m"), ("Steps", "~575"), ("Best light", "17:00–18:30"), ("Side of river", "North (Anegundi)"), ("Summit", "Hanuman shrine"), ("Crowd tip", "Go on weekdays")]),
                ("hero_sanapur", "03", "Sanapur Lake", "North bank · Granite reservoir & calm water", "Sheltered behind bare boulder domes, Sanapur offers cool morning reflections, quiet shore scrambles and breezy sunset perches away from busy temple roads.", [("Setting", "Boulder reservoir"), ("Best time", "Sunrise / dusk"), ("Activity", "Walk & paddle"), ("Safety", "Heed water alerts"), ("Nearest hub", "Sanapur village"), ("Season", "Oct–Feb")]),
                ("hero_vittala", "04", "Vittala Precinct", "15th–16th C. · Peak Vijayanagara stonework", "Set at the end of a long granite avenue beside the river, Vittala pairs intricate musical pillars with its world-famous monolithic stone chariot.", [("Period", "15th–16th C."), ("Status", "UNESCO World Heritage"), ("Walk in", "River path 2.5 km"), ("Key icon", "Stone Chariot"), ("Best light", "Early morning"), ("Ticket", "ASI entry pass")]),
                ("hero_anegundi", "05", "Anegundi & River", "Older than Hampi · Coracles & rock forts", "Across the Tungabhadra, Anegundi slows the tempo to village lanes, ancient fort walls, shaded sacred lakes and quiet sandstone trails.", [("Altitude", "484 m fort"), ("Crossing", "Road bridge / boat"), ("Highlights", "Pampa Sarovar & art"), ("Pace", "Half-day bicycle"), ("Flora", "Paddy & palms"), ("Vibe", "Quiet & rural")]),
            ],
            "profile_keys": [(26319, "Rushyamuka Hill Track"), (6582, "Hike to Durga Shrine"), (67754, "Daroji Sloth Bear Trail")],
            "boulder_title": "Bouldering & Granite Ethics",
            "boulder_note": "Hampi’s high-friction golden granite draws climbers worldwide between November and February. Crash-pad sectors spread across the north bank around Sanapur, Virupapur Gaddi and Anegundi hills. Always brush chalk off rock, avoid heritage monuments completely, stay off sacred temple boulders, and check local conservation rules before climbing.",
            "wl_title": "Wildlife of Daroji & Tungabhadra",
            "wl_sub": "Verified CC observations from Daroji Bear Sanctuary & neighbouring Karnataka scrub",
            "wl_box_h": "Sloth bear country · Daroji Sanctuary",
            "wl_box_p": "Just 15 kilometres from Hampi’s ruins, Daroji’s drythorn boulders shelter one of India’s densest sloth bear populations alongside leopards, Indian foxes, painted spurfowl and yellow-throated bulbuls. Arrive by 15:00 at the watchtower for quiet dusk sightings.",
            "itins": [
                ("Day 1 · South Bank", "Matanga dawn to Vittala dusk", "05:30 Matanga sunrise → Virupaksha Bazaar breakfast → Hemakuta pavilions → Krishna Bazaar & Sule Bazaar → 15:30 Tungabhadra River Walk → Vittala sunset.", "Start: Hampi Bazaar · Easy–Moderate · ~10 km on foot"),
                ("Day 2 · North Bank", "Paddy trails, lakes & Anjanadri", "Cross to Anegundi early → Anegundi Fort & Pampa Sarovar → Prehistoric cave paintings → Sanapur Lake cliff walk → Anjanadri Hill golden-hour climb.", "Rent scooter or bicycle · ~18 km circuit"),
                ("Day 3 · Wild Edge", "Malayavanta & Daroji Bear Sanctuary", "06:00 Malayavanta quiet sunrise → Royal Enclosure & Lotus Mahal → relaxed afternoon transfer to Daroji Bear Sanctuary watchtower for dusk wildlife viewing.", "Car/auto needed for Daroji · 15 km SE"),
                ("Base & Season", "Where to stay & heat strategy", "Base in Hampi town/Kamalapur for ruins access or Anegundi/Sanapur for lakes & quiet ridges. Between March and May afternoon granite exceeds 40°C — strictly walk 05:30–10:00 and 16:30–18:30.", "Nearest rail: Hosapete Jn (13 km) · Hubballi airport"),
            ],
            "back_h": "Walk the<br>granite empire.",
            "back_s": "Explore every Hampi ridge, reservoir, ruin track and Daroji wildlife record live. Free, no sign-up.",
            "sos_3": ("Hosapete", "Rail hub & district hospitals (13 km)"),
            "url": f"{SITE_URL}/parks/daroji/",
        }
    else:
        return {
            "data_file": "ramanagara.json",
            "book_title": "Ramanagara: Hikes & Boulders",
            "short": "Ramanagara",
            "kicker": "Special Edition · No. 13 · 50 km SW of Bengaluru",
            "ed_h": "Small hills, giant monoliths & backyard granite",
            "ed_p1": "Fifty kilometres southwest of Bengaluru’s glass towers, the Deccan plateau erupts into a chaotic playground of sheer granite domes, fortified hilltops, hidden forest passes and boulder-strewn scrub. Ramanagara is where Bangaloreans learn to hike, scramble, boulder and chase sunrise — often back home in time for second coffee.",
            "ed_p2": "This dedicated 19-page guide celebrates Ramanagara’s famous monoliths AND its beloved small scouted hills — from Puppy Betta (Kunagalu), Bhimana Khindi and Bananthimari to Handigundi, Vademalleshwara and Krishi Vihara — powered by 39 real Postgres GPS tracks, DEM elevation ribbons and vulture sanctuary wildlife.",
            "kpis": [("39", "GPS tracks in region"), ("35", "mapped hills & spots"), ("1,211 m", "Savandurga summit"), ("50 km", "from Bengaluru"), ("Oct–Feb", "best granite friction"), ("152", "vulture WLS species")],
            "seasons": [2, 2, 1, 0, 0, 0, 1, 1, 1, 2, 2, 2],
            "champ_h": "Why Ramanagara has so many irresistible small hikes",
            "champ_p": "Unlike single-summit hill stations, Ramanagara packs dozens of 1–4 km granite outcrops within a 30-minute radius — letting you link a crisp sunrise scramble up Puppy Betta or Ramadevara Betta with a second ridge, a reservoir stop, and hot Bidadi thatte idli before 10:00 AM.",
            "chips": [("Monolith", "#B3242B", "#F4ECD8"), ("Small hike", "#D96B27", "#F4ECD8"), ("Boulder", "#3E6B48", "#F4ECD8"), ("Water", "#2C6E7F", "#F4ECD8")],
            "chapters": [
                ("Classic Monoliths & Fort Ridges", "Chapter 01 · The heavyweight icons", "ch1_a", "ch1_b", [77.08, 12.48, 77.54, 12.98], [
                    ("Savandurga (Biligudda)", "Monolith", "1,211 m · 1.9 km · +352 m", "One of Asia’s largest monolithic granite hills — sweeping bare-rock slabs guarded by Kempegowda fort ruins and Manchanabele vistas."),
                    ("Bilikal Rangaswamy Betta", "Monolith", "1,159 m · dense scrub", "Highest wooded ridge in the Kanakapura belt, crowned by a granite overhang shrine overlooking endless rolling hills."),
                    ("Hutridurga Fort", "Monolith", "1,110 m · 1.5 km", "Seven concentric stone fortifications wrapping a steep granite cone west of Magadi — fast, historic and airy at dawn."),
                    ("Kabbaladurga", "Monolith", "1,069 m · 1.3 km · +317 m", "Exposed iron-rung and bare-slab scramble above Kanakapura famous for starry views — avoid strictly in wet or misty conditions."),
                    ("Kempegowda Fort (Magadi)", "Monolith", "867 m · heritage hill", "16th-century granite hill citadel built by Bengaluru’s founder, pairing easy walking paths with broad tank views."),
                    ("Huliyurudurga", "Monolith", "815 m · inverted bowl", "Compact fortified boulder peak south of Kunigal offering steep rock staircases and quiet rural panoramas."),
                ]),
                ("Ramadevara & Handigundi", "Chapter 02 · The Sholay & vulture belt", "ch2_a", "ch2_b", [77.26, 12.69, 77.35, 12.79], [
                    ("Ramadevara Betta", "Monolith", "873 m · 1.3 km · +74 m", "India’s first designated vulture sanctuary and iconic Sholay film ridge — stepped granite trail ending at a serene hilltop temple."),
                    ("Handigundi Betta", "Small hike", "967 m · 1.4 km · +212 m", "Underrated jewel west of Ramanagara town with dramatic cave-like rock gaps, sheer cliff edges and zero weekend crowds."),
                    ("Muthurayaswamy Betta", "Small hike", "891 m · 1.0 km", "Short, breezy rock hike facing Handigundi — effortless sunrise warm-up with clean boulder-slab footing."),
                    ("Channappaji Trail", "Small hike", "2.4 km · +139 m", "Winding scrub-and-slab ridge south of town linking quiet saddle viewpoints and rolling granite knolls."),
                    ("Achhalu Betta", "Small hike", "830 m · 2.5 km · +317 m", "Lively morning climb up undulating sheet rock beside Ramanagara’s classic southern bouldering belt."),
                    ("Narikallu Trail", "Small hike", "4.1 km · forest track", "Gentle rolling trail winding between rocky outcrops and thorny acacias — great for easy trail running."),
                ]),
                ("Small Scouted Hills & Pocket Hikes", "Chapter 03 · Local favourites near BLR", "ch3_a", "ch3_b", [77.22, 12.46, 77.42, 12.84], [
                    ("Kunagalu / Puppy Betta", "Small hike", "828 m · 1.1 km · +170 m", "Fan-favourite 40-minute sunrise climb named for its crouching boulder profile — big-sky views for minimal effort."),
                    ("Bhimana Khindi", "Small hike", "1,049 m · 1.7 km · +404 m", "Punchy vertical climb (+404 m in 1.7 km!) past jagged granite spires and dramatic forest clefts — one of Ramanagara’s best workouts."),
                    ("Bananthimari Betta", "Small hike", "1,034 m · 3.1 km · +327 m", "Scenic Kanakapura-belt ridge flanked by Chikkabananthamari and shaded forest paths bursting with post-monsoon greens."),
                    ("Shanuboganahalli Trek", "Small hike", "1.4 km · +219 m", "Compact, quiet rock-and-scrub ridge tucked away off the highway for crowd-free dawn sessions."),
                    ("Krishi Vihara Betta", "Small hike", "1.3 km · +69 m", "Accessible entry-level hill hike with smooth slabs, low gradient and gentle sunrise panoramas."),
                    ("Vademalleshwara Betta", "Boulder", "887 m · 0.7 km · +147 m", "Short craggy climb near Channapatna combining rock-climbing lines with a tucked-away granite shrine."),
                ]),
                ("Crags, Reservoirs & Hidden Valleys", "Chapter 04 · Water & rock edges", "ch4_a", "ch4_b", [77.18, 12.42, 77.56, 12.96], [
                    ("Manchanabele Reservoir", "Water", "Below Savandurga", "Arkavathy backwater shimmering right beneath Savandurga’s sheer eastern face — unforgettable mirror light at sunrise."),
                    ("Kanva Reservoir", "Water", "Channapatna belt", "Broad serene lake ringed by low rocky hills; ideal cool-down walk after climbing Ramadevara or Vademalleshwara."),
                    ("Thenginakallu Betta", "Small hike", "946 m · quiet cone", "Forested coconut-shaped granite dome off Kanakapura Road with gentle solitude and sweeping southern valley vistas."),
                    ("Siddheshwara Trek", "Small hike", "1.5 km · +124 m", "Mellow hillside trail woven through thorny scrub and rounded boulders — ideal for beginners and families."),
                    ("Bettadamana Trail", "Small hike", "1.7 km · +112 m", "Peaceful rural ridge loop tracing traditional cattle paths between rocky granite domes."),
                    ("Ramdevarabetta (Hosdurga)", "Small hike", "953 m · 0.7 km · +143 m", "Steep southern rock outcrop offering crisp sunrise sightlines toward the Cauvery valley hills."),
                ]),
            ],
            "heroes": [
                ("hero_savandurga", "01", "Savandurga", "1,211 m · Monolith giant west of Bengaluru", "Rising sharply from Arkavathy forest and Manchanabele water, Savandurga’s immense grey granite dome is the landmark every Karnataka hiker cuts their teeth on.", [("Elevation", "1,211 m"), ("Trail", "1.9 km · +352 m"), ("Rock", "Peninsular gneiss"), ("Best light", "05:45–07:30"), ("Base hub", "Magadi / Manchanabele"), ("Permit", "Forest check-post")]),
                ("hero_ramadevara", "02", "Ramadevara Betta", "873 m · India’s first vulture sanctuary", "A compact, stepped climb straight into rugged Sholay-country cliffs protecting rare long-billed and Egyptian vultures amid timeless golden boulders.", [("Elevation", "873 m"), ("Area", "1.8 km² WLS"), ("Species", "152 recorded"), ("Best light", "Morning / golden hr"), ("Entry", "Gate ticket required"), ("Drive", "50 km from BLR")]),
                ("hero_kabbalu", "03", "Kabbaladurga", "1,069 m · Raw granite slab scramble", "Steep, exposed and wildly atmospheric, Kabbaladurga demands solid grip and dry rock — rewarding confident climbers with sweeping Kanakapura ridges.", [("Elevation", "1,069 m"), ("Trail", "1.3 km · +317 m"), ("Grip", "Dry rock essential"), ("Difficulty", "Moderate scramble"), ("Avoid", "Rain / wet slabs"), ("Drive", "75 km from BLR")]),
                ("hero_manch", "04", "Manchanabele", "Arkavathy backwater beneath Savandurga", "Calm morning water framed directly by Savandurga’s massive granite spine — the classic post-hike exhale before driving back to Bengaluru.", [("Feature", "Dam & reservoir"), ("Elevation", "~730 m"), ("Best time", "06:30–08:30"), ("Birding", "Kingfishers & herons"), ("Safety", "No swimming"), ("Pair with", "Savandurga sunrise")]),
                ("hero_boulders", "05", "Ramanagara Crags", "Granite domes & backyard bouldering", "Tens of thousands of textured gneiss boulders scatter across these valleys — offering crisp friction, highballs and hundreds of sport lines minutes off the Mysore Expressway.", [("Rock type", "Textured granite"), ("Season", "Oct–Feb cool air"), ("Classic areas", "Sholay / Handigundi"), ("Skill range", "V0–V10+ / hikes"), ("Breakfast", "Bidadi thatte idli"), ("Vibe", "Raw & immediate")]),
            ],
            "profile_keys": [(68282, "Bhimana Khindi (+404 m)"), (68285, "Savandurga (+352 m)"), (68433, "Bananthimari Betta (+327 m)"), (10, "Kunagalu / Puppy Betta (+170 m)")],
            "boulder_title": "Bouldering & Granite Ethics",
            "boulder_note": "Ramanagara is one of South India’s premier granite climbing playgrounds (cool, dry friction peaks October–February). Sectors span Ramadevara outer crags, Handigundi and Vademalleshwara. Never climb wet slabs after rain, keep noise low inside Ramadevarabetta Vulture Sanctuary, brush chalk marks, and carry every wrapper out.",
            "wl_title": "Wildlife of Ramanagara’s Hills",
            "wl_sub": "Verified CC observations from Ramadevarabetta Vulture WLS & surrounding reserve forests",
            "wl_box_h": "Saving the vultures of Ramadevara Betta",
            "wl_box_p": "Designated India’s first vulture sanctuary in 2012 (1.8 km²), Ramadevara Betta’s vertical granite ledges provide critical cliff-nesting sites for endangered long-billed vultures alongside yellow-throated bulbuls, rock agamas and shy sloth bears in neighbouring Handigundi.",
            "itins": [
                ("Combo 1 · Classic", "Savandurga + Manchanabele", "04:45 leave BLR → 06:00 Savandurga hike → 09:00 Manchanabele dam viewpoint → 10:00 hot Bidadi thatte idli → home by noon.", "Drive: 55–70 min · Moderate · 3.8 km RT"),
                ("Combo 2 · Small Faves", "Puppy Betta + Handigundi", "05:00 leave BLR → 06:15 Kunagalu (Puppy Betta) sunrise → 08:00 Handigundi cave-ridge scramble → Ramanagara coffee stop.", "Zero crowds · Two hikes in 4 hours"),
                ("Combo 3 · Leg Burner", "Bhimana Khindi + Kanva Lake", "05:00 drive to Kanakapura belt → steep Bhimana Khindi (+404 m in 1.7 km) → scenic backroad drive past Kanva Reservoir for a calm finish.", "Best cardio hike in Ramanagara"),
                ("Combo 4 · Culture & Birds", "Ramadevara Betta + Channapatna", "06:30 Ramadevara Betta sanctuary walk (bring binoculars for vultures) → Channapatna lacquer-toy town → breakfast off Mysore Expressway.", "Beginner friendly · Great with friends"),
            ],
            "back_h": "Fifty kilometres<br>to raw granite.",
            "back_s": "Every monolith, pocket ridge, DEM profile and sanctuary species around Ramanagara. Free, no sign-up.",
            "sos_3": ("Ramanagara", "Mysore Expressway clinics & police"),
            "url": f"{SITE_URL}/parks/ramadevarabetta/",
        }


def build(mode):
    cfg = build_config(mode)
    d = json.load(open(os.path.join(R.HERE, "data", cfg["data_file"]), encoding="utf-8"))
    trails = d["trails"]
    places = d["places"]
    wildlife = d["wildlife"]
    ph = d["photos"]
    short = cfg["short"]
    cr = R.Credits()

    def load_local(slot, where, max_px=1950, **kw):
        pm = ph.get(slot)
        if not pm:
            sys.stderr.write(f"[WARN] missing slot: {slot}\n")
            return None, None
        from PIL import Image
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

    # Page 1: bespoke cover per book!
    cov_u, cov_pm = load_local("cover", f"Cover · {short}", max_px=2000, vignette=.06)
    p1 = render_hampi_cover(cov_u, cov_pm) if mode == "hampi" else render_ramanagara_cover(cov_u, cov_pm)
    import onecover
    oslug = "hampi-hikes-ruins" if mode == "hampi" else "ramanagara-boulders-hikes"
    if onecover.has(oslug) and onecover.PHOTOS.get(oslug):  # vintage one-off cover
        oph = onecover.PHOTOS[oslug]
        cr.items[:] = [it for it in cr.items if not str(it[0]).startswith("Cover")]
        cr.add(oph, f"Cover · {short}"); cr.items.insert(0, cr.items.pop())
        p1 = onecover.cover(R, oslug, dict(thumb=oph["thumb"], credit=R.credit_line(oph), url=f"{R.SITE}/", foot="Free edition",
                                           strap="Special edition · Boulder country", region="Karnataka",
                                           lines=[(re.sub(r"[\s_]+", " ", x["name"]).strip(), f'{x["length_km"]:.1f} km · {x.get("difficulty") or "trail"}' if x.get("length_km") else (x.get("difficulty") or "Trail")) for x in trails[:3]]))

    # Dynamic TOC (19 pages)
    toc = [
        (3, f"{short} in numbers & seasons"),
        (4, "Complete shaded-relief atlas"),
    ]
    for i, ch in enumerate(cfg["chapters"]):
        toc.append((5 + i, ch[0]))
    for i, h in enumerate(cfg["heroes"]):
        toc.append((9 + i, f"Plate: {h[2]}"))
    toc += [
        (14, "Elevation profiles & bouldering"),
        (15, "Wildlife of the granite hills"),
        (16, "Curated itineraries & combos"),
        (17, "Before you walk or scramble"),
        (18, "Credits & cartography"),
    ]
    tocli = "".join(f"<li><b>{pg}</b><span>{safe_esc(t)}</span></li>" for pg, t in toc)

    # Page 2: Editor
    ed_u, ed_pm = load_local("editor", f"From the editor · {short}", max_px=1500, vignette=.08)
    p2 = (
        f'<section class="page cpage">{W.runhead(short, "From the editor")}'
        f'<p class="wkick">{safe_esc(cfg["kicker"])}</p>'
        f'<h2 class="wh" style="font-size:24pt;line-height:1.04">{safe_esc(cfg["ed_h"])}</h2>'
        f'<div class="wed"><div class="l"><p>{magpages.dropcap(cfg["ed_p1"])}</p><p>{safe_esc(cfg["ed_p2"])}</p>'
        + (f'<figure class="cedimg"><img src="{ed_u}"><figcaption>{safe_esc(ed_pm["title"][:62])}. {safe_esc(photo_credit_str(ed_pm))}</figcaption></figure>' if ed_u else "")
        + f'</div><div class="r"><p class="wkick">Inside this edition</p><ol class="ctoc">{tocli}</ol></div></div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(cfg["book_title"])}</span><span>2</span></div></section>'
    )

    # Page 3: Region in numbers & seasons
    kpi_html = "".join(f"<div><b>{safe_esc(a)}</b><span>{safe_esc(b)}</span></div>" for a, b in cfg["kpis"])
    sw_bars = "".join(
        f'<div style="background:{bg};color:{fg}">{m}<small>{lbl}</small></div>'
        for m, v in zip(MON, cfg["seasons"])
        for bg, fg, lbl in [{2: ("#B3242B", "#F4ECD8", "PEAK"), 1: ("#F2A91E", "#171311", "GOOD"), 0: ("#d8cdb4", "#6a5b4a", "HOT/WET")}[v]]
    )
    # Breakdown bar across chapters
    segs = ""
    leg = ""
    for (cttl, _, _, _, _, cards), (lbl, bg, fg) in zip(cfg["chapters"], cfg["chips"]):
        segs += f'<div style="width:25%;background:{bg};color:{fg};padding-left:0;justify-content:center">{len(cards)} {safe_esc(lbl)}</div>'
        leg += f'<span><i style="background:{bg}"></i>{safe_esc(lbl)} ({len(cards)})</span>'
    p3 = (
        f'<section class="page cpage">{W.runhead(short, "In numbers & seasons")}'
        f'<h2 class="wh">{safe_esc(short)} in numbers</h2>'
        f'<div class="cstats">{kpi_html}</div>'
        f'<p class="wkick">Monthly hiking &amp; friction window</p>'
        f'<div class="sbar12">{sw_bars}</div>'
        f'<p class="wkick">24 highlighted hikes, lakes &amp; landmarks across 4 chapters</p>'
        f'<div class="ckbar">{segs}</div>'
        f'<div class="ckleg">{leg}</div>'
        f'<div class="geogrid">'
        f'<div class="gcard"><h5>Early light rule</h5><p>Deccan granite stores heat fast. Start ridge climbs before 06:00 for crisp traction, golden shadow relief across boulders, and calm morning air.</p></div>'
        f'<div class="gcard"><h5>Post-monsoon contrast</h5><p>October through February brings the cleanest skies, emerald scrub contrast beneath bare grey/amber rock, and comfortable temperatures below 28°C.</p></div>'
        f'</div>'
        f'<div class="champbox"><h6>{safe_esc(cfg["champ_h"])}</h6><p>{safe_esc(cfg["champ_p"])}</p></div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(cfg["book_title"])}</span><span>3</span></div></section>'
    )

    # Page 4: Master Atlas
    key_places = [p for p in places if p.get("name")][:21]
    pins = [(i + 1, p["lon"], p["lat"], "#B3242B" if i < 6 else "#2C6E7F") for i, p in enumerate(key_places)]
    key_html = "".join(f'<div><b>{i + 1}</b><span>{safe_esc(p["name"][:28])}</span></div>' for i, p in enumerate(key_places))
    p4 = (
        f'<section class="page cpage">{W.runhead(short, "Shaded-relief atlas")}'
        f'<h2 class="wh">Complete relief atlas</h2>'
        f'<div class="atlas-map">{map_with_trails(trails, pins, d["atlas_bbox"], 184, 184, cid=f"bm_{mode}", exag=2.3)}</div>'
        f'<div class="atlas-leg">'
        f'<span><i style="background:#B3242B"></i>Headline peaks &amp; forts</span>'
        f'<span><i style="background:#2C6E7F"></i>Lakes, trails &amp; smaller hills</span>'
        f'<span>Real Postgres GPS tracks plotted on Mapzen DEM</span>'
        f'</div>'
        f'<div class="akey">{key_html}</div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(cfg["book_title"])}</span><span>4</span></div></section>'
    )

    # Pages 5-8: 4 Chapters
    ch_pages = []
    for idx, (cttl, ckicker, sa, sb, cbbox, cards) in enumerate(cfg["chapters"]):
        pg = 5 + idx
        c_trails = [t for t in trails if t.get("geojson")]
        # Subset pins inside chapter bbox
        x0, y0, x1, y1 = cbbox
        cpins = [(i + 1, p["lon"], p["lat"], "#B3242B") for i, p in enumerate([p for p in places if x0 <= p["lon"] <= x1 and y0 <= p["lat"] <= y1][:10])]
        figs = []
        for sl in (sa, sb):
            u, pm = load_local(sl, cttl, max_px=1100, vignette=.06)
            if u:
                cap = f"{pm['title'][:36]} · {pm['author']}"
                figs.append(f'<figure><img src="{u}"><figcaption>{safe_esc(cap)}</figcaption></figure>')
        c_html = "".join(
            f'<div class="scard"><h4><em>{i + 1}</em>{safe_esc(nm)}</h4>'
            f'<div class="cmeta"><span class="kchip" style="background:{bg};color:{fg}">{safe_esc(kind)}</span>{safe_esc(meta)}</div>'
            f'<p>{safe_esc(R.trim(desc, 175))}</p></div>'
            for i, (nm, kind, meta, desc) in enumerate(cards)
            for bg, fg in [next(((b, f) for l, b, f in cfg["chips"] if l.lower() in kind.lower()), ("#2C6E7F", "#F4ECD8"))]
        )
        ch_pages.append(
            f'<section class="page cpage">{W.runhead(short, cttl)}'
            f'<p class="wkick">{safe_esc(ckicker)}</p>'
            f'<h2 class="wh" style="font-size:26pt">{safe_esc(cttl)}</h2>'
            f'<div class="ctop-strip"><div class="m">{map_with_trails(c_trails, cpins, cbbox, 84, 74, cid=f"bc_{mode}_{pg}", exag=2.2)}</div>'
            f'<div class="ph">{"".join(figs)}</div></div>'
            f'<div class="sgrid2">{c_html}</div>'
            f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(cfg["book_title"])}</span><span>{pg}</span></div></section>'
        )

    # Pages 9-13: 5 Hero Plates
    h_pages = []
    for i, (slot, num, nm, sub, note, dls) in enumerate(cfg["heroes"]):
        pg = 9 + i
        hu, hpm = load_local(slot, nm, max_px=1950, vignette=.10, fade_bottom=.68)
        h_pt = magpages.fit_pt(nm.upper(), 180, 44, "anton", lines=1)
        dl = "".join(f"<div><dt>{safe_esc(k)}</dt><dd>{safe_esc(v)}</dd></div>" for k, v in dls)
        h_pages.append(
            f'<section class="page wbig">' + (f'<img class="hero" src="{hu}">' if hu else "")
            + f'<div class="num">{num}</div>'
            + (f'<p class="cap">{safe_esc(photo_credit_str(hpm))}</p>' if hpm else "")
            + f'<div class="txt"><h2 style="font-size:{h_pt:.0f}pt">{safe_esc(nm)}</h2>'
            f'<p class="sci">{safe_esc(sub)}</p>'
            f'<div class="cols"><p>{safe_esc(note)}</p><dl>{dl}</dl></div></div>'
            f'<div class="ft"><span>Bro Knows A Trail · {safe_esc(cfg["book_title"])}</span><span>{pg}</span></div></section>'
        )

    # Page 14: Elevation Profiles & Bouldering
    t_by_id = {t["id"]: t for t in trails}
    cols = ["#B3242B", "#D96B27", "#2A9D8F", "#457B9D"]
    pitems = ""
    for idx, (tid, lbl) in enumerate(cfg["profile_keys"]):
        tr = t_by_id.get(tid)
        if not tr or len(tr.get("profile") or []) < 2:
            continue
        col = cols[idx % len(cols)]
        pitems += (
            f'<div class="pitem" style="border-left-color:{col}">'
            f'<div class="phd"><b>{safe_esc(lbl)}</b>'
            f'<span>{tr["length_km"]:.1f} km · +{tr["gain_m"]} m · max {tr["max_ele"]} m · {safe_esc(tr["difficulty"])}</span></div>'
            f'{elev_ribbon_svg(tr, 176, 30 if len(cfg["profile_keys"]) >= 4 else 38, accent=col)}'
            f'</div>'
        )
    p14 = (
        f'<section class="page cpage">{W.runhead(short, "Profiles & bouldering")}'
        f'<h2 class="wh">Elevation profiles &amp; bouldering</h2>'
        f'<p class="wdek">Real Postgres DEM elevation profiles plotted across {safe_esc(short)}’s signature walks and granite scrambles.</p>'
        f'<div class="pstack">{pitems}</div>'
        f'<div class="champbox" style="margin-top:4.5mm;border-left-color:#3E6B48"><h6>{safe_esc(cfg["boulder_title"])}</h6>'
        f'<p>{safe_esc(cfg["boulder_note"])}</p></div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(cfg["book_title"])}</span><span>14</span></div></section>'
    )

    # Page 15: Wildlife (Obsidian Dark Spread)
    wl_cards = ""
    for sp in wildlife[:6]:
        pm = sp["photo"]
        u = R.photo_uri(pm["thumb"], 900, vignette=.06)
        cr.add(pm, f"Wildlife · {sp['common_name']}")
        desc = f"Habitat: {sp['habitat'][:70]}." if sp.get("habitat") else f"{sp['obs_count']} verified research-grade observations recorded in nearby granite reserves."
        if sp.get("peak_months"):
            desc += f" Peak: {sp['peak_months']}."
        wl_cards += (
            f'<div class="wlcard">' + (f'<img src="{u}">' if u else '<div style="height:42mm;background:#2f2723"></div>')
            + f'<div class="bx"><div class="whd"><b>{safe_esc(sp["common_name"][:24])}</b>{iucn_pill(sp["iucn"])}</div>'
            f'<span class="sci">{safe_esc(sp["sci_name"])}</span>'
            f'<p>{safe_esc(desc[:155])}</p></div></div>'
        )
    p15 = (
        f'<section class="page cdark">{W.runhead(short, "Granite wildlife")}'
        f'<p class="wkick">Biodiversity of Karnataka’s rocky hills</p>'
        f'<h2 class="wh">{safe_esc(cfg["wl_title"])}</h2>'
        f'<p class="wdek">{safe_esc(cfg["wl_sub"])}.</p>'
        f'<div class="wlgrid">{wl_cards}</div>'
        f'<div class="stbox"><h5>{safe_esc(cfg["wl_box_h"])}</h5><p>{safe_esc(cfg["wl_box_p"])}</p></div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(cfg["book_title"])}</span><span>15</span></div></section>'
    )

    # Page 16: Curated Itineraries / Half-day combos
    it_html = "".join(
        f'<div class="itcard"><span class="ey">{safe_esc(ey)}</span><h4>{safe_esc(h)}</h4>'
        f'<p>{safe_esc(body)}</p><div class="tip">{safe_esc(tip)}</div></div>'
        for ey, h, body, tip in cfg["itins"]
    )
    p16 = (
        f'<section class="page cpage">{W.runhead(short, "Itineraries & combos")}'
        f'<h2 class="wh">Curated itineraries</h2>'
        f'<p class="wdek">Tested combinations linking sunrise ridges, calm water stops and local food without wasting the midday heat.</p>'
        f'<div class="itgrid">{it_html}</div>'
        f'<div class="champbox" style="margin-top:6mm"><h6>Footwear &amp; pack tips</h6>'
        f'<p>Grippy rubber trail shoes outperform heavy leather boots on smooth granite slabs. Carry 2 litres of water per hike, electrolytes, headlamp for dawn descents, and a light layer for breezy pre-dawn summits.</p></div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(cfg["book_title"])}</span><span>16</span></div></section>'
    )

    # Page 17: Safety & Ethics
    rules = [
        ("Never climb wet granite", "Deccan gneiss turns glass-slick after even brief drizzle. Postpone steep slabs like Kabbaladurga or Savandurga during rain or dense dew."),
        ("Carry headlamp & backup", "Dawn hikers often scramble in low light before 06:00. Phone torches drain fast and leave both hands off the rock — bring a real headlamp."),
        ("Hydrate before heat hits", "Exposed granite radiates heat sharply by 09:30. Start early, sip electrolytes steadily and step off open slabs well before noon."),
        ("Respect temples & monuments", "Remove shoes where signed, never place crash pads on carved shrines or heritage masonry, and keep voices low near cliff nests."),
        ("Check sanctuary timings", "Daroji Bear Sanctuary and Ramadevarabetta Vulture Sanctuary enforce strict sunrise/sunset gates and forest tickets."),
        ("Pack out every scrap", "Tiny hill summits collect wrappers fast. Bring a spare pouch for banana peels, plastic bottles and spent tape."),
    ]
    rl = "".join(f"<div><h5>{safe_esc(h)}</h5>{safe_esc(t)}</div>" for h, t in rules)
    p17 = (
        f'<section class="page cpage">{W.runhead(short, "Before you walk")}'
        f'<h2 class="wh">Before you walk or scramble</h2>'
        f'<p class="wdek">Smooth granite looks forgiving at a glance — treat steep slabs, heat and protected wildlife zones with quiet respect.</p>'
        f'<div class="wrules">{rl}</div>'
        f'<div class="wsos"><div><b>112</b><span>India emergency helpline</span></div>'
        f'<div><b>1926</b><span>Karnataka forest &amp; wildlife</span></div>'
        f'<div><b style="font-size:17pt">{safe_esc(cfg["sos_3"][0])}</b><span>{safe_esc(cfg["sos_3"][1])}</span></div></div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(cfg["book_title"])}</span><span>17</span></div></section>'
    )

    # Back cover before credits so cr.html() captures every photo
    back_u, back_pm = load_local("back", f"Back cover · {short}", max_px=1850, vignette=.10)

    p18 = (
        f'<section class="flow wcred">{W.runhead(short, "Credits")}'
        f'<h2 class="wh">Credits</h2>{cr.html()}'
        f'<h3>Data &amp; cartography</h3>'
        f'<p>Trail geometries, DEM elevation profiles, landmarks and wildlife observations compiled from Bro Knows A Trail database, '
        f'OpenStreetMap © contributors (ODbL), iNaturalist research-grade observations (Creative Commons licences credited above) and Wikimedia Commons (filenames &amp; licences credited above). '
        f'Shaded relief terrain: Mapzen terrain tiles on AWS Open Data (SRTM, GMTED). Titles set in DM Serif Display, Fraunces, Anton and Montserrat (SIL Open Font License).</p>'
        f'</section>'
    )

    back = (
        f'<section class="page wback">'
        + (f'<img class="bg" src="{back_u}">' if back_u else "")
        + '<div class="wash"></div>'
        f'<h2>{cfg["back_h"]}</h2>'
        f'<p class="s">{safe_esc(cfg["back_s"])}</p>'
        f'<div class="q">{R.qr(cfg["url"], 30)}{safe_esc(cfg["url"].replace("https://", ""))}</div>'
        + (f'<p class="cr">{safe_esc(photo_credit_str(back_pm))}</p>' if back_pm else "")
        + f'<div class="ft"><span>Bro Knows A Trail · {safe_esc(cfg["book_title"])}</span><span>{safe_esc(R.EDITION)}</span></div>'
        f'</section>'
    )

    css = (storycover.CSS + W.CSS + CSS + __import__('onecover').CSS).replace("APPDIR", R.HERE).replace("PAPERURI", R.film.paper_uri(R.CACHE))
    html = R.page_doc(cfg["book_title"], p1 + p2 + p3 + p4 + "".join(ch_pages) + "".join(h_pages) + p14 + p15 + p16 + p17 + p18 + back, magpages.CSS3 + css)
    return R.to_pdf(html)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("hampi", "ramanagara"):
        raise SystemExit("Usage: python -I /app/boulder_books.py hampi|ramanagara")
    sys.stdout.buffer.write(build(sys.argv[1]))
