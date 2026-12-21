"""Mount Kilimanjaro — 21-page Collector's Expedition Dossier.
Powered by real Postgres GPS routes (7), 70-point elevation profiles, landmarks (10),
Kilimanjaro National Park species records (park_id=3866), and verified CC photography.

    python -I /app/kilimanjaro.py > kilimanjaro.pdf
"""
import html as _html
import json
import math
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
SEASON_VEC = [2, 2, 1, 0, 0, 1, 2, 2, 2, 2, 0, 1]  # Dry climbing windows: Jan-Feb, Jul-Oct

ROUTE_DOSSIERS = [
    {
        "key": "lemosho", "title": "Lemosho Route", "pg": 6, "slot": "route_lemosho",
        "kicker": "Route 01 · West approach · Gold standard",
        "days": "7–8 days", "accomm": "Camping", "diff": "Moderate–Hard",
        "acclim": "Excellent", "success": "85–90%", "scenery": "5 / 5",
        "verdict": "Widely regarded as Kilimanjaro's finest all-round climb: quiet western rainforest start, sweeping Shira Plateau crossings, optimal climb-high-sleep-low profile past Lava Tower, and panoramic Barranco Wall drama.",
        "camps": [
            ("Day 1", "Londorossi Gate → Mti Mkubwa", "2,100 → 2,750 m", "3–4 h", "Rainforest"),
            ("Day 2", "Mti Mkubwa → Shira 1 Camp", "2,750 → 3,505 m", "5–6 h", "Moorland"),
            ("Day 3", "Shira 1 → Shira 2 Camp", "3,505 → 3,840 m", "3–4 h", "Shira Plateau"),
            ("Day 4", "Shira 2 → Lava Tower → Barranco", "3,840 → 4,630 → 3,950 m", "6–8 h", "Acclim. day"),
            ("Day 5", "Barranco → Karanga Camp", "3,950 → 4,035 m", "4–5 h", "Barranco Wall"),
            ("Day 6", "Karanga → Barafu Camp", "4,035 → 4,673 m", "4–5 h", "Alpine desert"),
            ("Day 7–8", "Barafu → Uhuru Peak → Mweka", "4,673 → 5,895 → 1,640 m", "12–14 h", "Summit night"),
        ],
    },
    {
        "key": "machame", "title": "Machame Route", "pg": 7, "slot": "route_machame",
        "kicker": "Route 02 · Southwest approach · The Whiskey Route",
        "days": "6–7 days", "accomm": "Camping", "diff": "Challenging",
        "acclim": "Very good", "success": "80–85%", "scenery": "5 / 5",
        "verdict": "Kilimanjaro's most popular scenic itinerary. Choose the 7-day version (splitting Karanga) over 6 days — that extra night before Barafu noticeably raises summit odds and reduces fatigue.",
        "camps": [
            ("Day 1", "Machame Gate → Machame Camp", "1,800 → 3,010 m", "5–7 h", "Lush rainforest"),
            ("Day 2", "Machame → Shira Cave Camp", "3,010 → 3,845 m", "4–6 h", "Heather & ridge"),
            ("Day 3", "Shira → Lava Tower → Barranco", "3,845 → 4,630 → 3,950 m", "6–8 h", "Key acclim. day"),
            ("Day 4", "Barranco → Karanga Camp", "3,950 → 4,035 m", "4–5 h", "Barranco Wall"),
            ("Day 5", "Karanga → Barafu Camp", "4,035 → 4,673 m", "4–5 h", "High desert"),
            ("Day 6", "Barafu → Uhuru Peak → Mweka Camp", "4,673 → 5,895 → 3,100 m", "12–14 h", "Summit push"),
            ("Day 7", "Mweka Camp → Mweka Gate", "3,100 → 1,640 m", "3–4 h", "Forest descent"),
        ],
    },
    {
        "key": "northern", "title": "Northern Circuit", "pg": 8, "slot": "route_northern",
        "kicker": "Route 03 · 360° high traverse · Longest & quietest",
        "days": "8–9 days", "accomm": "Camping", "diff": "Moderate–Hard",
        "acclim": "Highest", "success": "90–95%", "scenery": "5 / 5",
        "verdict": "The longest route on the mountain and the only one that circumnavigates Kibo's desolate northern flank facing Kenya's Amboseli plains. Unmatched acclimatisation and solitude away from the southern crowds.",
        "camps": [
            ("Day 1–2", "Londorossi → Mti Mkubwa → Shira 1", "2,100 → 3,505 m", "4–6 h", "Western entry"),
            ("Day 3", "Shira 1 → Moir Hut", "3,505 → 4,200 m", "5–7 h", "North spur"),
            ("Day 4", "Moir Hut → Buffalo Camp", "4,200 → 4,020 m", "5–7 h", "Amboseli views"),
            ("Day 5", "Buffalo → Third Cave Camp", "4,020 → 3,870 m", "5–7 h", "Quiet north face"),
            ("Day 6", "Third Cave → School Hut", "3,870 → 4,800 m", "4–5 h", "High saddle"),
            ("Day 7", "School Hut → Uhuru → Millennium", "4,800 → 5,895 → 3,820 m", "12–14 h", "Gilman's & summit"),
            ("Day 8–9", "Millennium → Mweka Gate", "3,820 → 1,640 m", "5–6 h", "Final descent"),
        ],
    },
    {
        "key": "marangu", "title": "Marangu Route", "pg": 9, "slot": "route_marangu",
        "kicker": "Route 04 · Southeast approach · The Coca-Cola Route",
        "days": "5–6 days", "accomm": "A-frame huts", "diff": "Moderate",
        "acclim": "Fair (6-day best)", "success": "60–65%", "scenery": "3.5 / 5",
        "verdict": "The oldest established track and the only route with dormitory hut accommodation. Its lower success rate comes from rushing in 5 days — always book the 6-day itinerary with an acclimatisation night at Horombo.",
        "camps": [
            ("Day 1", "Marangu Gate → Mandara Hut", "1,860 → 2,720 m", "4–5 h", "Maundi Crater"),
            ("Day 2", "Mandara → Horombo Hut", "2,720 → 3,720 m", "6–7 h", "Giant lobelias"),
            ("Day 3", "Acclimatisation day (Zebra Rocks)", "3,720 → 4,100 → 3,720 m", "3–4 h", "Essential day"),
            ("Day 4", "Horombo → Kibo Hut", "3,720 → 4,703 m", "6–8 h", "The Saddle"),
            ("Day 5", "Kibo → Gilman's → Uhuru → Horombo", "4,703 → 5,895 → 3,720 m", "13–15 h", "Scree ascent"),
            ("Day 6", "Horombo → Marangu Gate", "3,720 → 1,860 m", "5–6 h", "Same-way return"),
        ],
    },
    {
        "key": "rongai", "title": "Rongai Route", "pg": 10, "slot": "route_rongai",
        "kicker": "Route 05 · North approach · Dry & quiet",
        "days": "6–7 days", "accomm": "Camping", "diff": "Moderate",
        "acclim": "Good", "success": "75–80%", "scenery": "4 / 5",
        "verdict": "The only approach from the drier Kenyan side in the mountain's rain shadow — ideal during shoulder months when southern trails are muddy. Features dramatic camp views below Mawenzi's jagged spires.",
        "camps": [
            ("Day 1", "Nale Moru → Simba Camp", "1,950 → 2,600 m", "3–4 h", "Pine & maize edge"),
            ("Day 2", "Simba → Second Cave Camp", "2,600 → 3,450 m", "4–5 h", "Open moorland"),
            ("Day 3", "Second Cave → Kikelewa Camp", "3,450 → 3,600 m", "3–4 h", "Mawenzi views"),
            ("Day 4", "Kikelewa → Mawenzi Tarn", "3,600 → 4,330 m", "4 h", "Crater tarn"),
            ("Day 5", "Mawenzi Tarn → Kibo Hut", "4,330 → 4,703 m", "5–6 h", "High Saddle"),
            ("Day 6–7", "Kibo → Uhuru → Horombo → Marangu", "4,703 → 5,895 → 1,860 m", "14–16 h", "Down Marangu"),
        ],
    },
    {
        "key": "umbwe", "title": "Umbwe & Mweka", "pg": 11, "slot": "route_umbwe",
        "kicker": "Route 06 · Direct south ridge · Steepest climb",
        "days": "6–7 days", "accomm": "Camping", "diff": "Very hard",
        "acclim": "Demanding", "success": "60–70%", "scenery": "4.5 / 5",
        "verdict": "Umbwe is Kilimanjaro's boldest, steepest direct line up a knife-edge forest ridge joining Barranco Camp in just two days. Strictly for well-acclimatised hikers. Mweka serves solely as the steep southern descent highway.",
        "camps": [
            ("Day 1", "Umbwe Gate → Umbwe Cave Camp", "1,666 → 2,850 m", "5–7 h", "Steep mossy ridge"),
            ("Day 2", "Umbwe Cave → Barranco Camp", "2,850 → 3,950 m", "4–5 h", "Rapid height gain"),
            ("Day 3", "Barranco → Karanga Camp", "3,950 → 4,035 m", "4–5 h", "Barranco Wall"),
            ("Day 4", "Karanga → Barafu Camp", "4,035 → 4,673 m", "4–5 h", "High desert"),
            ("Day 5", "Barafu → Uhuru Peak → Mweka Camp", "4,673 → 5,895 → 3,100 m", "12–14 h", "Summit night"),
            ("Day 6", "Mweka Camp → Mweka Gate", "3,100 → 1,640 m", "3–4 h", "Descent only"),
        ],
    },
]

CSS = """
.cpage{background:url(PAPERURI) #EFE6D2;background-size:120mm;padding:12mm 13mm 0}
.cdark{background:#151210;color:#F4ECD8;padding:12mm 13mm 0}
.cdark .wrun{color:#b8aa92;border-bottom-color:#4a3f37}
.cdark .wh{color:#F4ECD8}
.cdark .wdek{color:#cfc2aa}
.cdark .wfoot{color:#9a8d78}
.cdark .wkick{color:#F2A91E}
/* Editor */
.cedimg{margin:4mm 0 0}
.cedimg img{width:100%;height:110mm;object-fit:cover;display:block}
.cedimg figcaption{font-size:5.3pt;color:#6a5b4a;margin-top:1.1mm;line-height:1.3}
.ctoc{list-style:none;margin:0;padding:0;border-top:.3mm solid #241C1A}
.ctoc li{display:flex;justify-content:space-between;border-bottom:.16mm solid #cbbf9f;padding:1.25mm 0;font:600 7.6pt Archivo}
.ctoc li b{font:400 9.8pt Anton;color:#B3242B;width:7.5mm;flex:none}
.ctoc li span{flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* Overview KPIs & matrix */
.cstats{display:grid;grid-template-columns:repeat(3,1fr);gap:3.6mm 5mm;margin-bottom:4.4mm}
.cstats div{border-top:.65mm solid #241C1A;padding-top:1.8mm}
.cstats b{display:block;font:400 23pt/.98 Anton;color:#241C1A}
.cstats span{display:block;font:700 5.4pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#6a5b4a;margin-top:.9mm}
.sbar12{display:grid;grid-template-columns:repeat(12,1fr);gap:1.4mm;margin:1.8mm 0 4.8mm}
.sbar12 div{height:11.5mm;display:flex;flex-direction:column;align-items:center;justify-content:center;font:800 5.8pt Montserrat;letter-spacing:.08em}
.sbar12 div small{font-size:4.2pt;margin-top:.5mm;opacity:.9;text-transform:uppercase}
table.ktbl{width:100%;border-collapse:collapse;font-size:7.1pt;margin-top:1.4mm}
table.ktbl th{font:800 5.1pt Montserrat;letter-spacing:.14em;text-transform:uppercase;text-align:left;color:#6a5b4a;border-bottom:.45mm solid #241C1A;padding:1.6mm 1.5mm}
table.ktbl td{border-bottom:.16mm solid #cbbf9f;padding:1.8mm 1.5mm;color:#241C1A;vertical-align:middle}
table.ktbl td b{font:400 9.6pt Anton;text-transform:uppercase;letter-spacing:.01em}
.swdot{display:inline-block;width:2.8mm;height:2.8mm;border-radius:50%;margin-right:1.4mm;vertical-align:-.4mm}
.glbox{margin-top:5mm;background:#151210;color:#F4ECD8;padding:4.6mm 5.5mm;border-left:2mm solid #6FB3C9}
.glbox h6{margin:0 0 1.2mm;font:800 6pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:#6FB3C9}
.glbox p{margin:0;font:italic 9.8pt/1.38 DMSerifI;color:#EFE6D2}
/* Master Atlas */
.atlas-leg{display:flex;gap:4mm 6mm;margin:2.5mm 0 3mm;font:700 5.8pt Montserrat;letter-spacing:.12em;text-transform:uppercase;color:#4a3f37;flex-wrap:wrap}
.atlas-leg i{display:inline-block;width:6mm;height:1.8mm;margin-right:1.4mm;vertical-align:.4mm}
.akey{columns:2;column-gap:7mm;font-size:6.9pt;line-height:1.42;margin-top:1mm}
.akey div{break-inside:avoid;border-bottom:.12mm solid #d0c4aa;padding:.75mm 0;display:flex;justify-content:space-between;gap:2mm}
.akey b{font:400 8.6pt Anton;color:#B3242B;width:5mm;flex:none}
.akey span.nm{flex:1;font-weight:600;color:#241C1A}
.akey span.el{font:700 5.6pt Montserrat;color:#6a5b4a;flex:none}
/* Climate Zones */
.zgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:3.6mm 5mm;margin-top:4mm;width:100%;box-sizing:border-box}
.zcard{background:rgba(255,252,244,.65);border:.2mm solid #cbbf9f;border-left:2mm solid #241C1A;padding:2.8mm 3.4mm;box-sizing:border-box;min-width:0;overflow:hidden}
.zcard.full{grid-column:1 / span 2;display:flex;gap:6mm;align-items:center;box-sizing:border-box}
.zcard .zh{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:.9mm}
.zcard h5{font:400 12.2pt/1 Anton;text-transform:uppercase;margin:0;color:#241C1A}
.zcard .alt{font:800 5.6pt Montserrat;letter-spacing:.14em;color:#5a4c3e}
.zcard .zm{font:700 5.3pt Montserrat;letter-spacing:.11em;text-transform:uppercase;color:#7A6A58;margin-bottom:.9mm}
.zcard p{margin:0;font-size:7.6pt;line-height:1.38;color:#2f2622}
/* Route Dossier Pages (6-11) */
.rtop{display:flex;gap:4.5mm;margin-bottom:3.5mm;height:68mm}
.rtop .m{width:84mm;flex:none}
.rtop .ph{flex:1;min-width:0;display:flex;flex-direction:column}
.rtop .ph img{width:100%;height:61mm;object-fit:cover;display:block}
.rtop .ph figcaption{font-size:4.9pt;color:#6a5b4a;margin-top:1mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rmeta6{display:grid;grid-template-columns:repeat(6,1fr);gap:2.5mm;margin:2.5mm 0 3.2mm;border-top:.45mm solid #241C1A;border-bottom:.22mm solid #b8aa92;padding:2mm 0}
.rmeta6 div b{display:block;font:400 10.6pt/1.05 Anton;color:#241C1A}
.rmeta6 div span{display:block;font:700 4.6pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#6a5b4a;margin-top:.5mm}
.profbox{margin:1.5mm 0 3.5mm;background:rgba(255,252,244,.55);border:.2mm solid #cbbf9f;padding:2mm 2mm 1mm}
table.ctbl{width:100%;border-collapse:collapse;font-size:7.1pt;margin-top:1.5mm}
table.ctbl th{font:800 4.9pt Montserrat;letter-spacing:.14em;text-transform:uppercase;text-align:left;color:#6a5b4a;border-bottom:.4mm solid #241C1A;padding:1.2mm 1.4mm}
table.ctbl td{border-bottom:.14mm solid #d0c4aa;padding:1.35mm 1.4mm;color:#241C1A}
table.ctbl td.d{font:400 8.8pt Anton;color:#B3242B;width:14mm}
.verdict{margin-top:3.5mm;background:#171311;color:#F4ECD8;padding:3.2mm 4.2mm;border-left:1.8mm solid #F2A91E}
.verdict b{font:800 5.3pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#F2A91E;margin-right:2mm}
.verdict span{font-size:7.8pt;line-height:1.38;color:#EFE6D2}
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
/* Wildlife Dark Spread (P16) */
.wlgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:3.8mm 4.2mm;margin-top:2.8mm}
.wlcard{background:#221C19;border-top:.55mm solid #F2A91E;overflow:hidden}
.wlcard img{width:100%;height:42mm;object-fit:cover;display:block;background:#2f2723}
.wlcard .bx{padding:2.4mm 2.8mm}
.wlcard .whd{display:flex;justify-content:space-between;align-items:center;gap:1.5mm;margin-bottom:.6mm}
.wlcard b{font:400 10.6pt/1.05 Anton;text-transform:uppercase;color:#F4ECD8}
.wlcard .sci{display:block;font:italic 7.2pt DMSerifI;color:#b8aa92;margin-bottom:.8mm}
.wlcard p{margin:0;font-size:6.8pt;line-height:1.35;color:#cfc2aa}
.ipill{display:inline-block;font:800 4.4pt Montserrat;letter-spacing:.12em;padding:.35mm 1mm;border-radius:.35mm;text-transform:uppercase;flex:none}
.stbox{margin-top:5mm;background:#221C19;border:.35mm solid #4a3f37;border-left:1.8mm solid #52B788;padding:4mm 5mm}
.stbox h5{margin:0 0 1mm;font:800 6pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#F2A91E}
.stbox p{margin:0;font-size:8.2pt;line-height:1.45;color:#E6DCC2}
/* Summit Night & Altitude Medicine (P17) */
.timeline{display:grid;grid-template-columns:repeat(6,1fr);gap:2mm;margin:2mm 0 5mm}
.tstep{background:#171311;color:#F4ECD8;border-top:1.4mm solid #F2A91E;padding:2.6mm 2.2mm 3.4mm;min-height:31mm;box-sizing:border-box}
.tstep b{display:block;font:400 12.5pt/1 Anton;color:#F2A91E}
.tstep small{display:block;font:700 4.7pt Montserrat;letter-spacing:.12em;text-transform:uppercase;color:#b8aa92;margin:.8mm 0 1mm}
.tstep p{margin:0;font-size:6.3pt;line-height:1.34;color:#EFE6D2}
/* Gear & KPAP (P18) */
.kitgrid{display:grid;grid-template-columns:1fr 1fr;gap:3.6mm 5mm;margin:2mm 0 4.6mm}
.kcard{border-top:.55mm solid #241C1A;background:rgba(255,252,244,.65);padding:3mm 3.6mm}
.kcard h5{font:400 12pt Anton;text-transform:uppercase;color:#241C1A;margin:0 0 1.2mm}
.kcard ul{margin:0;padding-left:3.8mm;font-size:7.6pt;line-height:1.42;color:#2f2622}
.kpap{background:#171311;color:#F4ECD8;padding:4mm 5mm;border-left:2mm solid #2A9D8F;margin-top:3mm}
.kpap h5{margin:0 0 1.2mm;font:800 6pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#7CE0C3}
.kpap p{margin:0;font-size:7.9pt;line-height:1.44;color:#EFE6D2}
/* History & Chagga (P19) */
.hgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:4.5mm;margin-top:3mm}
.hcard{background:rgba(255,252,244,.72);border:.2mm solid #cbbf9f;border-top:1.8mm solid #B3242B;overflow:hidden}
.hcard img{width:100%;height:56mm;object-fit:cover;display:block}
.hcard .bx{padding:2.8mm 3.2mm}
.hcard .yr{font:800 5.4pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#B3242B}
.hcard b{display:block;font:400 12.6pt/1.05 Anton;text-transform:uppercase;color:#241C1A;margin:.8mm 0 1.2mm}
.hcard p{margin:0;font-size:7.4pt;line-height:1.42;color:#3a2f28}
/* Back cover dark scrim */
.wback .wash{position:absolute;top:0;right:0;bottom:0;left:0;background:linear-gradient(125deg,rgba(18,14,12,.76) 0%,rgba(18,14,12,.42) 55%,rgba(18,14,12,.68) 100%)!important}
"""


def safe_esc(s):
    return esc(_html.unescape(str(s or "")))


def iucn_pill(code):
    c = (code or "LC").upper()
    bg, fg = {"CR": ("#8E1B1B", "#F4ECD8"), "EN": ("#B3242B", "#F4ECD8"), "VU": ("#D9772B", "#F4ECD8"),
              "NT": ("#B79A2E", "#171311"), "LC": ("#4E6844", "#F4ECD8")}.get(c, ("#4E6844", "#F4ECD8"))
    return f'<span class="ipill" style="background:{bg};color:{fg}">{safe_esc(c)}</span>'


def elev_profile_svg(route, w_mm=180, h_mm=44, accent="#B3242B"):
    prof = route.get("profile") or []
    if len(prof) < 2:
        return ""
    max_d = max(pt[0] for pt in prof) or float(route.get("length_km") or 1)
    min_e, max_e = 1400.0, 6100.0
    pl, pr, pt_pad, pb = 15, 8, 7, 9
    iw, ih = w_mm - pl - pr, h_mm - pt_pad - pb

    def xy(d, e):
        x = pl + (d / max_d) * iw
        y = pt_pad + (1.0 - (max(min_e, min(max_e, e)) - min_e) / (max_e - min_e)) * ih
        return x, y

    # Shaded altitude zone bands
    zones = [
        (1400, 2800, "#3E6B48", "Rainforest"),
        (2800, 4000, "#8B8445", "Moorland"),
        (4000, 5000, "#B79A6B", "Alpine desert"),
        (5000, 6100, "#8DA9B8", "Arctic"),
    ]
    z_svg = ""
    for e0, e1, col, lbl in zones:
        _, y1 = xy(0, e1)
        _, y0 = xy(0, e0)
        z_svg += f'<rect x="{pl}" y="{y1:.2f}" width="{iw:.2f}" height="{max(0, y0 - y1):.2f}" fill="{col}" opacity=".16"/>'
        z_svg += f'<text x="{w_mm - pr - 1}" y="{(y0 + y1)/2 + .8:.2f}" text-anchor="end" font-family="Montserrat" font-weight="700" font-size="1.8" fill="#5a4c3e" opacity=".82">{lbl.upper()}</text>'

    # Grid lines
    grid = ""
    for e in (2000, 3000, 4000, 5000, 5895):
        _, yy = xy(0, e)
        dash = ' stroke-dasharray="1.4,1"' if e == 5895 else ''
        col = "#B3242B" if e == 5895 else "#9e8f76"
        sw = ".35" if e == 5895 else ".16"
        grid += f'<line x1="{pl}" y1="{yy:.2f}" x2="{w_mm - pr}" y2="{yy:.2f}" stroke="{col}" stroke-width="{sw}"{dash} opacity=".65"/>'
        grid += f'<text x="{pl - 1.5}" y="{yy + .8:.2f}" text-anchor="end" font-family="Montserrat" font-weight="700" font-size="1.9" fill="{col if e == 5895 else "#5a4c3e"}">{e:,} m</text>'

    pts_str = " ".join(f"{xy(d, e)[0]:.2f},{xy(d, e)[1]:.2f}" for d, e in prof)
    bx0, by0 = xy(0, min_e)
    bx1, _ = xy(max_d, min_e)
    area = f"M {bx0:.2f},{by0:.2f} " + " ".join(f"L {xy(d, e)[0]:.2f},{xy(d, e)[1]:.2f}" for d, e in prof) + f" L {bx1:.2f},{by0:.2f} Z"

    # High point dot
    hi_d, hi_e = max(prof, key=lambda x: x[1])
    hx, hy = xy(hi_d, hi_e)
    x_ticks = ""
    step = 10 if max_d >= 30 else 5
    for dd in range(0, int(max_d) + 1, step):
        tx, _ = xy(dd, min_e)
        x_ticks += f'<text x="{tx:.2f}" y="{h_mm - 2.6}" text-anchor="middle" font-family="Montserrat" font-weight="700" font-size="1.9" fill="#5a4c3e">{dd} km</text>'

    hi_anchor = "end" if hx > w_mm - pr - 20 else ("start" if hx < pl + 16 else "middle")
    hi_x = min(w_mm - pr - 1, max(pl + 1, hx))
    return (
        f'<svg width="{w_mm}mm" height="{h_mm}mm" viewBox="0 0 {w_mm} {h_mm}">'
        f'{z_svg}{grid}'
        f'<path d="{area}" fill="{accent}" opacity=".20"/>'
        f'<polyline points="{pts_str}" fill="none" stroke="{accent}" stroke-width=".95" stroke-linejoin="round" stroke-linecap="round"/>'
        f'<circle cx="{hx:.2f}" cy="{hy:.2f}" r="1.4" fill="#F2A91E" stroke="#171311" stroke-width=".35"/>'
        f'<text x="{hi_x:.2f}" y="{max(3.6, hy - 2.1):.2f}" text-anchor="{hi_anchor}" font-family="Montserrat" font-weight="800" font-size="2.0" fill="#171311">UHURU {int(round(hi_e)):,} m</text>'
        f'{x_ticks}</svg>'
    )


def zones_svg(w_mm=184, h_mm=78):
    """Custom vector mountain cross-section illustrating Kilimanjaro's 5 climate zones."""
    bands = [
        (60, 74, "#6C7A3C", "1. CULTIVATION ZONE · 800–1,800 m", "O₂ ~86% · 18–28°C"),
        (46, 60, "#2E5B3E", "2. RAINFOREST · 1,800–2,800 m", "O₂ ~74% · 10–22°C"),
        (32, 46, "#8D8442", "3. HEATH & MOORLAND · 2,800–4,000 m", "O₂ ~63% · 0–14°C"),
        (18, 32, "#B08962", "4. ALPINE DESERT · 4,000–5,000 m", "O₂ ~56% · −10–10°C"),
        (4,  18, "#6D9BB3", "5. ARCTIC SUMMIT · 5,000–5,895 m", "O₂ ~50% · −20–0°C"),
    ]
    clip = (
        '<defs><clipPath id="kmtn">'
        '<polygon points="6,74 26,53 42,35 58,13 68,6 79,13 96,33 108,24 119,45 128,74"/>'
        '</clipPath></defs>'
    )
    rects = "".join(f'<rect x="0" y="{y0}" width="{w_mm}" height="{y1 - y0 + .3}" fill="{col}"/>' for y0, y1, col, _, _ in bands)
    labels = ""
    for y0, y1, col, ttl, sub in bands:
        ym = (y0 + y1) / 2
        labels += (
            f'<line x1="6" y1="{y0}" x2="{w_mm - 4}" y2="{y0}" stroke="#241C1A" stroke-width=".16" stroke-dasharray="1.2,1.2" opacity=".4"/>'
            f'<text x="180" y="{ym - .4:.1f}" text-anchor="end" font-family="Montserrat" font-weight="800" font-size="2.3" fill="#171311">{ttl}</text>'
            f'<text x="180" y="{ym + 2.7:.1f}" text-anchor="end" font-family="Montserrat" font-weight="600" font-size="1.85" fill="#5a4c3e">{sub}</text>'
        )
    peaks = (
        '<text x="68" y="4.2" text-anchor="middle" font-family="Anton" font-size="2.9" fill="#171311">KIBO · UHURU 5,895 m</text>'
        '<text x="108" y="21.6" text-anchor="middle" font-family="Anton" font-size="2.4" fill="#171311">MAWENZI 5,149 m</text>'
        '<text x="24" y="49.5" text-anchor="middle" font-family="Anton" font-size="2.2" fill="#171311">SHIRA 3,962 m</text>'
    )
    return (
        f'<svg width="{w_mm}mm" height="{h_mm}mm" viewBox="0 0 {w_mm} {h_mm}">'
        f'<rect x="0" y="0" width="{w_mm}" height="{h_mm}" fill="#EFE6D2"/>'
        f'{clip}<g clip-path="url(#kmtn)">{rects}</g>'
        f'<polygon points="6,74 26,53 42,35 58,13 68,6 79,13 96,33 108,24 119,45 128,74" fill="none" stroke="#171311" stroke-width=".65"/>'
        f'{labels}{peaks}</svg>'
    )


def master_map_svg(routes, landmarks, bbox, w=184, h=184, cid="kmap"):
    view = View(bbox, w, h, pad=0.05)
    lay = ""
    for r in routes:
        gj = r.get("geojson")
        if not gj:
            continue
        lay += R.route_layer(view, gj, color=r["colour"], width=1.15, casing=2.0)
    for i, lm in enumerate(landmarks, 1):
        x, y = view.pt(lm["lon"], lm["lat"])
        if not (0 <= x <= w and 0 <= y <= h):
            continue
        is_pk = lm["id"] == 57435
        rr = 3.1 if is_pk else 2.2
        fill = "#B3242B" if is_pk else "#171311"
        lay += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{rr}" fill="{fill}" stroke="#F4ECD8" stroke-width=".45"/>'
        lay += f'<text x="{x:.2f}" y="{y + 0.72:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="{"2.2" if is_pk else "1.8"}" fill="#F4ECD8">{i}</text>'
    return maps.map_svg(view, px_per_mm=5, exag=2.4, contours=True, parks=[], layers=lay, cid=cid, max_z=11)


def route_map_svg(route, landmarks, w=84, h=68, cid="kr"):
    gj = route.get("geojson") or {}
    lons, lats = [], []
    coords = gj.get("coordinates") or []
    if gj.get("type") == "LineString":
        for pt in coords:
            lons.append(pt[0]); lats.append(pt[1])
    elif gj.get("type") == "MultiLineString":
        for seg in coords:
            for pt in seg:
                lons.append(pt[0]); lats.append(pt[1])
    if not lons:
        return ""
    x0, x1, y0, y1 = min(lons), max(lons), min(lats), max(lats)
    dx, dy = max((x1 - x0) * 0.22, 0.04), max((y1 - y0) * 0.24, 0.04)
    bbox = [x0 - dx, y0 - dy, x1 + dx, y1 + dy]
    view = View(bbox, w, h, pad=0.06)
    lay = R.route_layer(view, gj, color=route["colour"], width=1.6, casing=2.8)
    uh = next((lm for lm in landmarks if lm["id"] == 57435), None)
    if uh:
        ux, uy = view.pt(uh["lon"], uh["lat"])
        lay += f'<circle cx="{ux:.2f}" cy="{uy:.2f}" r="2.8" fill="#B3242B" stroke="#F4ECD8" stroke-width=".5"/>'
        lay += f'<text x="{ux:.2f}" y="{uy - 3.6:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="2.0" fill="#171311">UHURU</text>'
    return maps.map_svg(view, px_per_mm=5, exag=2.4, contours=True, parks=[], layers=lay, cid=cid, max_z=11)


def foot(n):
    return f'<div class="wfoot"><span>Bro Knows A Trail · Mount Kilimanjaro · 5,895 m</span><span>{n}</span></div>'


def photo_credit_str(ph):
    if not ph:
        return ""
    ft = ph.get("file_title") or ""
    if ft and ph.get("source") == "Wikimedia Commons":
        return f"Photo: {ph.get('author')} · {ph.get('license')} · Wikimedia Commons ({ft})"
    return f"Photo: {ph.get('author')} · {ph.get('license')} · {ph.get('source')}"


def build():
    data_path = os.path.join(R.HERE, "data", "kilimanjaro.json")
    d = json.load(open(data_path, encoding="utf-8"))
    routes = d["routes"]
    r_by_key = {r["key"]: r for r in routes}
    landmarks = d["landmarks"]
    wildlife = d["wildlife"]
    ph = d["photos"]
    url = f"{SITE_URL}/parks/kilimanjaro/"

    cr = R.Credits()

    def load_local(slot, where, max_px=1900, **kw):
        pm = ph.get(slot)
        if not pm:
            sys.stderr.write(f"[WARN] missing slot: {slot}\n")
            return None, None
        lp = os.path.join(R.HERE, "data", pm["local_file"])
        from PIL import Image
        im = Image.open(lp).convert("RGB")
        if max(im.size) > max_px:
            im.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
        u = R.film.to_uri(R.film.grade(im, **kw))
        cr_meta = dict(pm)
        if pm.get("file_title"):
            cr_meta["page"] = pm.get("page") or ""
            cr_meta["title"] = pm["file_title"]
        cr.add(cr_meta, where)
        return u, pm

    # Page 1: Asia-24 adaptive cover
    cov_u, cov_pm = load_local("cover", "Cover · Mount Kilimanjaro", max_px=2000, vignette=.08, fade_top=.46, fade_bottom=.62)
    cov_im = None
    if cov_pm:
        from PIL import Image
        cov_im = Image.open(os.path.join(R.HERE, "data", cov_pm["local_file"])).convert("RGB")
    zones, accent = storycover.analyse(cov_im) if cov_im else ({}, None)
    where, side, _ = storycover.placement(zones) if zones else ("bottom", "left", False)
    if where == "mid":
        where = "bottom"
    band_rgb = np.mean([zones[(where, c)][2] for c in ("left", "centre", "right")], 0) * .5 if zones else np.array([32.0, 28.0, 26.0])
    lines_rgb = zones[("bottom" if where != "bottom" else "top", "right" if side == "left" else "left")][2] * .5 if zones else np.array([32.0, 28.0, 26.0])
    hl = storycover.pick_colour([MUSTARD, CREAM], band_rgb, 6.0)
    ltxt = storycover.pick_colour([CREAM, INK], lines_rgb, 4.5)
    lsub = "#E6DCC2" if ltxt == CREAM else "#5a4c3e"
    lu = storycover.logo_uri(CREAM)
    fs = magpages.fit_pt("KILIMANJARO", 184, 96, "anton", lines=1)
    pos = "top:42mm;left:12mm" if where == "top" else "bottom:30mm;left:12mm"
    cl_where = "bottom" if where != "bottom" else "upper"
    lpos = "top:44mm;" if cl_where == "upper" else "bottom:27mm;"
    p1 = (
        '<section class="page s-cover">'
        + (f'<img class="s-bg" src="{cov_u}">' if cov_u else "")
        + '<div class="s-scrim top" style="height:140mm;background:linear-gradient(rgba(18,16,14,.68) 0%,rgba(18,16,14,.28) 65%,rgba(18,16,14,0) 100%)"></div>'
        + '<div class="s-scrim bottom"></div>'
        f'<div class="s-strap" style="color:{CREAM}"><span>Great Crossing · Roof of Africa</span><span>{safe_esc(R.EDITION)}</span><span>Free expedition dossier</span></div>'
        f'<img class="s-logo" src="{lu}">'
        f'<div class="s-head {where} {side}" style="color:{CREAM};{pos}">'
        f'<span class="sm">Mount</span>'
        f'<span class="bigwrap" style="font-size:{fs:.0f}pt"><span class="b anton" style="color:{hl}">KILIMANJARO</span></span>'
        f'<span class="tail">5,895 m · Tanzania</span>'
        f'<span class="deck" style="color:#E6DCC2">7 routes · 5 climate zones · Equator to Arctic</span></div>'
        f'<ul class="s-lines {cl_where} {"right" if side == "left" else "left"}" style="{lpos}color:{ltxt}">'
        f'<li class="h" style="color:{hl}">Inside</li>'
        f'<li><b>Lemosho Traverse</b> <span style="color:{lsub}">p.&nbsp;6</span></li>'
        f'<li><b>Machame Route</b> <span style="color:{lsub}">p.&nbsp;7</span></li>'
        f'<li><b>Five Climate Zones</b> <span style="color:{lsub}">p.&nbsp;5</span></li>'
        f'<li><b>Summit Night</b> <span style="color:{lsub}">p.&nbsp;17</span></li></ul>'
        + (f'<p class="s-credit" style="color:#DDD2B1;left:12mm;right:auto;bottom:19.5mm;text-align:left;max-width:118mm">{safe_esc(photo_credit_str(cov_pm))}</p>' if cov_pm else "")
        + f'<div class="s-foot" style="color:{CREAM};border-color:{CREAM}">'
        f'<span>{safe_esc(url.replace("https://", ""))}</span>{R.barcode("kilimanjaro", color=CREAM)}</div>'
        '</section>'
    )

    # Dynamic TOC (21 pages)
    toc = [
        (3, "Mountain in numbers & routes"),
        (4, "Complete relief atlas"),
        (5, "Five climate zones"),
        (6, "Lemosho Route (7–8 days)"),
        (7, "Machame Route (6–7 days)"),
        (8, "Northern Circuit (8–9 days)"),
        (9, "Marangu Route (5–6 days)"),
        (10, "Rongai Route (6–7 days)"),
        (11, "Umbwe & Mweka descent"),
        (12, "Plate: Uhuru Peak & Kibo"),
        (13, "Plate: Mawenzi spires"),
        (14, "Plate: Barranco Wall"),
        (15, "Plate: Shira & Lava Tower"),
        (16, "Wildlife & Afro-alpine flora"),
        (17, "Summit night & altitude medicine"),
        (18, "Gear, permits & porter welfare"),
        (19, "History & Chagga foothills"),
        (20, "Credits & cartography"),
    ]
    tocli = "".join(f"<li><b>{pg}</b><span>{safe_esc(t)}</span></li>" for pg, t in toc)

    # Page 2: Editor
    ed_u, ed_pm = load_local("editor", "From the editor · Kilimanjaro", max_px=1500, vignette=.08)
    ed_p1 = (
        "Rising nearly five vertical kilometres above the East African savannah, Mount Kilimanjaro is the tallest "
        "free-standing mountain on Earth. You need no technical ropes or crampons to reach Uhuru Peak — only patience, "
        "steady hydration, respect for thin air, and the Swahili rhythm repeated by every guide on the slopes: pole, pole."
    )
    ed_p2 = (
        "This 21-page expedition dossier maps all seven real GPS tracks across Kibo, Mawenzi and Shira directly over "
        "shaded-relief terrain, paired with continuous elevation ribbons from Postgres, five ecological climate zones, "
        "wildlife observations from Kilimanjaro National Park, and practical altitude medicine."
    )
    p2 = (
        f'<section class="page cpage">{W.runhead("Kilimanjaro", "From the editor")}'
        f'<p class="wkick">Great Crossing Dossier · Roof of Africa · Tanzania</p>'
        f'<h2 class="wh" style="font-size:25pt;line-height:1.02">Five vertical worlds on one volcano</h2>'
        f'<div class="wed"><div class="l"><p>{magpages.dropcap(ed_p1)}</p><p>{safe_esc(ed_p2)}</p>'
        + (f'<figure class="cedimg"><img src="{ed_u}"><figcaption>{safe_esc(ed_pm["title"][:68])}. {safe_esc(photo_credit_str(ed_pm))}</figcaption></figure>' if ed_u else "")
        + f'</div><div class="r"><p class="wkick">Inside this dossier</p><ol class="ctoc">{tocli}</ol></div></div>'
        f'{foot("2")}</section>'
    )

    # Page 3: Mountain in Numbers, Seasons & Route Matrix
    sw_bars = ""
    for i, m in enumerate(MON):
        bg, fg, lbl = {2: ("#B3242B", "#F4ECD8", "PEAK"), 1: ("#F2A91E", "#171311", "GOOD"), 0: ("#d8cdb4", "#6a5b4a", "WET")}[SEASON_VEC[i]]
        sw_bars += f'<div style="background:{bg};color:{fg}">{m}<small>{lbl}</small></div>'
    matrix_rows = "".join(
        f'<tr><td><i class="swdot" style="background:{r_by_key[rd["key"]]["colour"]}"></i><b>{safe_esc(rd["title"].replace(" Route",""))}</b></td>'
        f'<td>{rd["days"]}</td><td>{r_by_key[rd["key"]]["length_km"]:.1f} km</td>'
        f'<td>{rd["accomm"]}</td><td>{rd["acclim"]}</td><td>{rd["success"]}</td></tr>'
        for rd in ROUTE_DOSSIERS
    )
    p3 = (
        f'<section class="page cpage">{W.runhead("Kilimanjaro", "Mountain in numbers")}'
        f'<h2 class="wh">Kilimanjaro in numbers</h2>'
        f'<div class="cstats">'
        f'<div><b>5,895 m</b><span>Uhuru Peak (Kibo summit)</span></div>'
        f'<div><b>4,900 m</b><span>topographic prominence</span></div>'
        f'<div><b>7</b><span>real GPS routes mapped</span></div>'
        f'<div><b>5</b><span>distinct climate zones</span></div>'
        f'<div><b>685</b><span>recorded park species</span></div>'
        f'<div><b>Jan–Feb · Jul–Oct</b><span>dry climbing windows</span></div>'
        f'</div>'
        f'<p class="wkick">Monthly weather &amp; trail conditions</p>'
        f'<div class="sbar12">{sw_bars}</div>'
        f'<p class="wkick">At-a-glance route comparison</p>'
        f'<table class="ktbl"><thead><tr><th>Route</th><th>Days</th><th>Track</th><th>Sleep</th><th>Acclimatisation</th><th>Success</th></tr></thead>'
        f'<tbody>{matrix_rows}</tbody></table>'
        f'<div class="glbox"><h6>Vanishing equatorial ice · 1912 → Present</h6>'
        f'<p>Kilimanjaro’s summit icefields shrank from roughly 12.1 km² in 1912 to under 1.5 km² today — an 85%+ retreat '
        f'driven by shifting atmospheric moisture, reduced snowfall and intense high-altitude sublimation.</p></div>'
        f'{foot("3")}</section>'
    )

    # Page 4: Complete Kilimanjaro Relief Atlas
    leg_html = "".join(f'<span><i style="background:{r["colour"]}"></i>{safe_esc(r["label"])}</span>' for r in routes)
    key_html = "".join(
        f'<div><b>{i}</b><span class="nm">{safe_esc(lm["name"])}</span><span class="el">{(str(lm["ele_m"]) + " m") if lm["ele_m"] else safe_esc(lm["kind"].replace("_"," "))}</span></div>'
        for i, lm in enumerate(landmarks, 1)
    )
    p4 = (
        f'<section class="page cpage">{W.runhead("Kilimanjaro", "Complete relief atlas")}'
        f'<h2 class="wh">Complete relief atlas</h2>'
        f'<div class="atlas-map">{master_map_svg(routes, landmarks, d["atlas_bbox"], 184, 184, cid="kmast")}</div>'
        f'<div class="atlas-leg">{leg_html}</div>'
        f'<p class="wkick" style="margin-top:2mm">Volcanic cones, caves &amp; key landmarks</p>'
        f'<div class="akey">{key_html}</div>'
        f'{foot("4")}</section>'
    )

    # Page 5: Five Climate Zones
    zcards = (
        '<div class="zcard" style="border-left-color:#6C7A3C"><div class="zh"><h5>1. Cultivation Zone</h5><span class="alt">800–1,800 m</span></div>'
        '<div class="zm">Chagga foothills · Rich volcanic soil</div><p>Banana groves, shade-grown Arabica coffee and lush river valleys fed by glacier melt. Home to Materuni Waterfall and the historic Chagga kihamba farming system.</p></div>'
        '<div class="zcard" style="border-left-color:#2E5B3E"><div class="zh"><h5>2. Montane Rainforest</h5><span class="alt">1,800–2,800 m</span></div>'
        '<div class="zm">2,000+ mm annual rain · Cloud belt</div><p>Towering camphorwoods, bearded lichens and dense mossy ferns shelter blue monkeys, colobus monkeys, bushbucks and endemic two-horned chamaeleons.</p></div>'
        '<div class="zcard" style="border-left-color:#8D8442"><div class="zh"><h5>3. Heath &amp; Moorland</h5><span class="alt">2,800–4,000 m</span></div>'
        '<div class="zm">Big diurnal swings · Giant flora</div><p>Open ridges studded with giant erica heaths, Protea afra blooms, everlasting Helichrysum flowers and the first surreal stands of giant groundsels.</p></div>'
        '<div class="zcard" style="border-left-color:#B08962"><div class="zh"><h5>4. Alpine Desert</h5><span class="alt">4,000–5,000 m</span></div>'
        '<div class="zm">Intense UV · Sub-zero nights</div><p>Wind-scoured volcanic scree between Mawenzi and Kibo supporting sparse lichens, tussock grasses and soaring bearded vultures (lammergeiers).</p></div>'
        '<div class="zcard full" style="border-left-color:#6D9BB3"><div style="flex:1"><div class="zh"><h5>5. Arctic Summit Zone</h5><span class="alt">5,000–5,895 m</span></div>'
        '<div class="zm">~50% sea-level oxygen · −20°C windchill</div><p>Permanent remnant glaciers — Furtwängler, Rebmann and Heim — frame Kibo’s vast ash caldera around Reusch Crater and Uhuru Peak, the highest point in Africa.</p></div></div>'
    )
    p5 = (
        f'<section class="page cpage">{W.runhead("Kilimanjaro", "Five climate zones")}'
        f'<p class="wkick">Ecology &amp; altitude · Equator to Arctic</p>'
        f'<h2 class="wh">Five climate zones</h2>'
        f'<p class="wdek">Climbing Kilimanjaro compresses an entire journey from the equator to the Arctic pole into roughly forty kilometres of trail.</p>'
        f'<div style="margin:2mm 0 2mm;border:.2mm solid #cbbf9f;background:#EFE6D2">{zones_svg()}</div>'
        f'<div class="zgrid">{zcards}</div>'
        f'{foot("5")}</section>'
    )

    # Pages 6-11: 6 Dedicated Route Dossiers
    route_pages = []
    for rd in ROUTE_DOSSIERS:
        rt = r_by_key[rd["key"]]
        ru, rpm = load_local(rd["slot"], rd["title"], max_px=1400, vignette=.06)
        rows = "".join(
            f'<tr><td class="d">{safe_esc(dy)}</td><td><b>{safe_esc(st)}</b></td><td>{safe_esc(el)}</td><td>{safe_esc(hr)}</td><td>{safe_esc(zn)}</td></tr>'
            for dy, st, el, hr, zn in rd["camps"]
        )
        route_pages.append(
            f'<section class="page cpage">{W.runhead("Kilimanjaro", rd["title"])}'
            f'<p class="wkick">{safe_esc(rd["kicker"])}</p>'
            f'<h2 class="wh" style="font-size:27pt">{safe_esc(rd["title"])}</h2>'
            f'<div class="rtop">'
            f'<div class="m">{route_map_svg(rt, landmarks, 84, 68, cid="kr" + str(rd["pg"]))}</div>'
            + (f'<figure class="ph"><img src="{ru}"><figcaption>{safe_esc(rpm["title"][:54])} · {safe_esc(rpm["author"])}</figcaption></figure>' if ru else '<div class="ph"></div>')
            + f'</div>'
            f'<div class="rmeta6">'
            f'<div><b>{rd["days"]}</b><span>duration</span></div>'
            f'<div><b>{rt["length_km"]:.1f} km</b><span>GPS track</span></div>'
            f'<div><b>{rt["min_ele"]:,} m</b><span>start gate</span></div>'
            f'<div><b>{rd["accomm"]}</b><span>shelter</span></div>'
            f'<div><b>{rd["acclim"]}</b><span>acclim.</span></div>'
            f'<div><b>{rd["success"]}</b><span>summit odds</span></div>'
            f'</div>'
            f'<p class="wkick">Elevation profile &amp; ecological bands (Postgres 70-pt DEM)</p>'
            f'<div class="profbox">{elev_profile_svg(rt, 180, 44, accent=rt["colour"])}</div>'
            f'<p class="wkick">Stage-by-stage itinerary</p>'
            f'<table class="ctbl"><thead><tr><th>Stage</th><th>Route segment</th><th>Altitude</th><th>Time</th><th>Zone / note</th></tr></thead>'
            f'<tbody>{rows}</tbody></table>'
            f'<div class="verdict"><b>Field verdict</b><span>{safe_esc(rd["verdict"])}</span></div>'
            f'{foot(str(rd["pg"]))}</section>'
        )

    # Pages 12-15: 4 Full-Bleed Dark-Room Hero Plates
    heroes_spec = [
        ("hero_uhuru", 12, "01", "Uhuru Peak & Kibo", "5,895 m · Tanzania’s volcanic crown",
         "Standing on the southern rim of Kibo Crater, Uhuru Peak looks across towering blue ice walls to the sun rising over Kenya. Reached via Stella Point (5,756 m) or Gilman’s Point (5,685 m) after a midnight push on frozen scree.",
         [("Elevation", "5,895 m (19,341 ft)"), ("Crater rim", "2.4 km wide caldera"), ("O₂ vs sea level", "~49–50%"), ("Summit temp", "−10°C to −20°C"), ("First ascent", "6 Oct 1889"), ("Glaciers", "Rebmann & Furtwängler")]),
        ("hero_mawenzi", 13, "02", "Mawenzi Spires", "5,149 m · The shattered eastern cone",
         "Kilimanjaro’s jagged second peak is a crumbling cathedral of basalt dykes and rotten scree, far steeper than Kibo. Its western face cradles Mawenzi Tarn — one of East Africa’s most dramatic high-altitude camps along Rongai.",
         [("Elevation", "5,149 m (16,893 ft)"), ("Peak name", "Hans Meyer Peak"), ("Geology", "Eroded stratovolcano"), ("Best view", "Rongai / Mawenzi Tarn"), ("Access", "Technical · Closed"), ("Distance to Kibo", "11 km across Saddle")]),
        ("hero_barranco", 14, "03", "Barranco Wall", "3,950 m → 4,250 m · The Breakfast Wall",
         "Towering 257 vertical metres above Great Barranco Camp, this imposing basalt cliff looks vertical from the tents below — yet yields a thrilling, hands-on scramble with zero ropes and unforgettable views of the Heim Glacier.",
         [("Camp height", "3,950 m (12,960 ft)"), ("Scramble gain", "~257 m vertical"), ("Time to crest", "60–90 minutes"), ("Key feature", "Kissing Rock ledge"), ("Routes", "Machame, Lemosho, Umbwe"), ("Exposure", "Moderate · guided")]),
        ("hero_shira", 15, "04", "Shira & Lava Tower", "3,962 m / 4,689 m · The acclimatisation spine",
         "Shira is the oldest of Kilimanjaro’s three volcanic cones, collapsed into a high moorland plateau swept by cloud. Beyond it rises Shark’s Tooth and Lava Tower (4,689 m) — the classic climb-high lunch stop before dropping into Barranco.",
         [("Shira rim", "3,962 m"), ("Lava Tower", "4,689 m volcanic plug"), ("Habitat", "Heath & alpine desert"), ("Role", "Climb high, sleep low"), ("Routes", "Lemosho, Machame, N. Circ."), ("Panorama", "Kibo west breach")]),
    ]
    hero_pages = []
    for slot, pg, num, nm, sub, note, dl_items in heroes_spec:
        hu, hpm = load_local(slot, nm, max_px=1950, vignette=.10, fade_bottom=.68)
        h_pt = magpages.fit_pt(nm.upper(), 180, 44, "anton", lines=1)
        dl = "".join(f"<div><dt>{safe_esc(k)}</dt><dd>{safe_esc(v)}</dd></div>" for k, v in dl_items)
        hero_pages.append(
            f'<section class="page wbig">' + (f'<img class="hero" src="{hu}">' if hu else "")
            + f'<div class="num">{num}</div>'
            + (f'<p class="cap">{safe_esc(photo_credit_str(hpm))}</p>' if hpm else "")
            + f'<div class="txt"><h2 style="font-size:{h_pt:.0f}pt">{safe_esc(nm)}</h2>'
            f'<p class="sci">{safe_esc(sub)}</p>'
            f'<div class="cols"><p>{safe_esc(note)}</p><dl>{dl}</dl></div></div>'
            f'<div class="ft"><span>Bro Knows A Trail · Mount Kilimanjaro · 5,895 m</span><span>{pg}</span></div></section>'
        )

    # Page 16: Wildlife & Afro-Alpine Flora (Obsidian Dark Spread)
    wl_cards = ""
    for sp in wildlife[:6]:
        pm = sp["photo"]
        u = R.photo_uri(pm["thumb"], 900, vignette=.06)
        cr.add(pm, f"Wildlife · {sp['common_name']}")
        facts = []
        if sp.get("habitat"):
            facts.append(f"Habitat: {sp['habitat'][:65]}.")
        if sp.get("peak_months"):
            facts.append(f"Peak sightings: {sp['peak_months']}.")
        if not facts:
            facts.append(f"{sp['obs_count']} verified research-grade sightings inside Kilimanjaro National Park.")
        desc = " ".join(facts)
        disp_sp = sp["common_name"].replace("Kilimanjaro two-horned chamaeleon", "Two-horned Chamaeleon")
        wl_cards += (
            f'<div class="wlcard">'
            + (f'<img src="{u}">' if u else '<div style="height:42mm;background:#2f2723"></div>')
            + f'<div class="bx"><div class="whd"><b>{safe_esc(disp_sp[:26])}</b>{iucn_pill(sp["iucn"])}</div>'
            f'<span class="sci">{safe_esc(sp["sci_name"])}</span>'
            f'<p>{safe_esc(desc[:165])}</p></div></div>'
        )
    p16 = (
        f'<section class="page cdark">{W.runhead("Kilimanjaro", "Wildlife & flora")}'
        f'<p class="wkick">Kilimanjaro National Park · 1,712.7 km² · 685 species</p>'
        f'<h2 class="wh">Wildlife &amp; Afro-alpine flora</h2>'
        f'<p class="wdek">Verified Creative Commons observations recorded across Kilimanjaro’s rainforest, heath and high moorland zones.</p>'
        f'<div class="wlgrid">{wl_cards}</div>'
        f'<div class="stbox"><h5>Icon of the moorland · Giant Groundsels (Dendrosenecio kilimanjari)</h5>'
        f'<p>Found nowhere on Earth outside Kilimanjaro’s upper valleys, these prehistoric sunflower relatives grow up to 6 metres tall, '
        f'folding their water-rich leaves shut at night and retaining dead leaf skirts as insulation against sub-zero alpine frost.</p></div>'
        f'{foot("16")}</section>'
    )

    # Page 17: Summit Night & Altitude Medicine
    tsteps = [
        ("23:30", "Wake & tea", "Porridge, ginger tea, fleece & shell. Check headlamp batteries and insulated bottles."),
        ("00:30", "Depart camp", "Slow switchbacks out of Barafu or Kibo Hut. Strict pole, pole pace with hourly stops."),
        ("05:15", "Final scree", "Coldest hour (−12°C to −20°C). Keep fingers moving; sip warm water inside jacket."),
        ("06:15", "Stella Point", "5,756 m rim at sunrise. Steep climb ends; 45-min snow-rimmed walk leads to Uhuru."),
        ("07:15", "Uhuru Peak", "5,895 m — summit photos and turnaround within 15–20 min before cold deepens."),
        ("14:30", "Base descent", "Long plunge down scree to Barafu for soup, then Mweka (3,100 m) for thick air."),
    ]
    tl_html = "".join(f'<div class="tstep"><b>{t}</b><small>{safe_esc(h)}</small><p>{safe_esc(txt)}</p></div>' for t, h, txt in tsteps)
    med_rows = (
        '<tr><td><b>AMS</b></td><td>Headache, nausea, poor sleep, mild dizziness, fatigue</td><td>Stop ascending, rest, hydrate, ibuprofen/acetazolamide per doctor; descend if worsening.</td></tr>'
        '<tr><td><b>HAPE</b></td><td>Breathlessness at rest, persistent wet cough, blue lips, gurgling chest</td><td><strong>LIFE-THREATENING:</strong> Immediate descent (600–1,000 m minimum), supplemental oxygen, Gamow bag.</td></tr>'
        '<tr><td><b>HACE</b></td><td>Ataxia (staggering), confusion, slurred speech, irrational behaviour</td><td><strong>LIFE-THREATENING:</strong> Immediate assisted descent, dexamethasone if prescribed, emergency evacuation.</td></tr>'
    )
    p17 = (
        f'<section class="page cpage">{W.runhead("Kilimanjaro", "Summit night & altitude")}'
        f'<h2 class="wh">Summit night &amp; altitude medicine</h2>'
        f'<p class="wdek">Altitude is Kilimanjaro’s true challenge. Respecting pace, hydration and early warning signs turns a punishing night into a safe ascent.</p>'
        f'<p class="wkick">Typical summit-night timeline (Barafu / Stella Point)</p>'
        f'<div class="timeline">{tl_html}</div>'
        f'<p class="wkick">Recognising altitude illness (Lake Louise guidance)</p>'
        f'<table class="ktbl"><thead><tr><th>Condition</th><th>Warning signs</th><th>Action required</th></tr></thead><tbody>{med_rows}</tbody></table>'
        f'<div class="geogrid" style="margin-top:5mm">'
        f'<div class="gcard"><h5>Golden acclimatisation rules</h5><p>Walk at conversation pace (“pole, pole”), drink 4–5 litres daily, eat calories even without appetite, sleep warm, and monitor resting pulse oximetry with your lead guide morning and evening.</p></div>'
        f'<div class="gcard"><h5>Evacuation &amp; insurance</h5><p>Verify travel insurance explicitly covers trekking to 6,000 m and helicopter evacuation (e.g. AMREF Flying Doctors / Kilimanjaro Search &amp; Rescue). Rangers maintain wheeled stretchers on major descent trails.</p></div>'
        f'</div>'
        f'{foot("17")}</section>'
    )

    # Page 18: Gear, Permits & Porter Welfare (KPAP)
    kit = [
        ("Layering & Summit Shell", ["Moisture-wicking merino base layers (×2)", "Mid-weight fleece or synthetic hoody", "800-fill down parka (rated −15°C to −20°C)", "Windproof Gore-Tex hardshell jacket & trousers"]),
        ("Footwear & Extremities", ["Broken-in waterproof mid/high trekking boots", "Thermal liner + thick expedition wool socks", "Liner gloves + insulated waterproof summit mitts", "Warm beanie, buff/balaclava & Category 4 sunglasses"]),
        ("Sleep & Hydration", ["4-season sleeping bag (−10°C comfort rating)", "Insulated sleeping mat (R-value 4.0+)", "2× wide-mouth Nalgene bottles (never rely on hoses)", "Electrolyte sachets & 2× headlamps + spare batteries"]),
        ("Health & Essentials", ["High-SPF lip balm & broad-spectrum zinc", "Blister kit, kinesiology tape & personal meds", "Water purification tablets / filter backup", "Soft waterproof duffel (strict 15 kg porter limit)"]),
    ]
    kit_html = "".join(
        f'<div class="kcard"><h5>{safe_esc(h)}</h5><ul>{"".join(f"<li>{safe_esc(x)}</li>" for x in xs)}</ul></div>'
        for h, xs in kit
    )
    p18 = (
        f'<section class="page cpage">{W.runhead("Kilimanjaro", "Gear, permits & KPAP")}'
        f'<h2 class="wh">Gear, permits &amp; porter welfare</h2>'
        f'<p class="wdek">Independent unguided trekking is prohibited on Kilimanjaro. All climbs require licensed guides registered with KINAPA (Kilimanjaro National Park).</p>'
        f'<p class="wkick">Essential 4-zone kit checklist</p>'
        f'<div class="kitgrid">{kit_html}</div>'
        f'<div class="kpap"><h5>Ethical climbing · KPAP (Kilimanjaro Porters Assistance Project)</h5>'
        f'<p>Your summit depends entirely on Tanzanian porters, cooks and guides. Choose a KPAP-partnered operator guaranteeing: '
        f'<strong>strict 20 kg maximum pack weight</strong> (15 kg client duffel + 5 kg personal gear), proper waterproof tents, '
        f'three hot meals daily, fair wages paid in full, medical evacuation access, and transparent tip distribution.</p></div>'
        f'<div class="geogrid" style="margin-top:4.5mm">'
        f'<div class="gcard"><h5>Getting there &amp; staging</h5><p>Fly into Kilimanjaro International Airport (JRO). Most trekkers stay in Moshi (45 min east, closest to trail gates) or Arusha (90 min west, ideal if pairing with Serengeti or Ngorongoro safari).</p></div>'
        f'<div class="gcard"><h5>Permits &amp; typical fees</h5><p>KINAPA charges daily conservation, camping/hut, and rescue fees included in licensed operator packages. Check yellow-fever entry rules if transiting affected countries and carry cash USD (post-2009 bills) for crew tips.</p></div>'
        f'</div>'
        f'{foot("18")}</section>'
    )

    # Page 19: History & Chagga Foothills
    hist_items = [
        ("hist_ascent", "1889 → Present", "Porters & pioneers", "In 1889, Chagga guide Yohani Kinyala Lauwo led Hans Meyer and Ludwig Purtscheller to Kibo’s summit rim. Today, Tanzanian porters and guides remain the true backbone of every ascent across Barranco Wall and beyond."),
        ("hist_chagga", "Endemic moorland", "Giant groundsels", "Rising above the misty Chagga forest belt, Kilimanjaro’s iconic Dendrosenecio kilimanjari towers up to six metres tall, storing water inside insulated woody trunks built to survive nightly alpine frosts."),
        ("hist_glacier", "Climate benchmark", "Retreating icefields", "First described to Europe by missionary Johannes Rebmann in 1848 (initially dismissed as impossible near the equator), Kibo’s remnant glaciers now serve as one of Africa’s clearest high-altitude climate records."),
    ]
    hcards = ""
    for slot, yr, ttl, txt in hist_items:
        u, _ = load_local(slot, f"History · {ttl}", max_px=1100, vignette=.06)
        hcards += (
            f'<div class="hcard">'
            + (f'<img src="{u}">' if u else '<div style="height:56mm;background:#d8cdb4"></div>')
            + f'<div class="bx"><span class="yr">{safe_esc(yr)}</span><b>{safe_esc(ttl)}</b><p>{safe_esc(txt)}</p></div></div>'
        )
    p19 = (
        f'<section class="page cpage">{W.runhead("Kilimanjaro", "History & foothills")}'
        f'<p class="wkick">People, ice &amp; mountain culture</p>'
        f'<h2 class="wh">History &amp; the Chagga foothills</h2>'
        f'<p class="wdek">Long before mountaineers named Kibo’s crater rim, Kilimanjaro anchored the mythology, watersheds and gardens of northern Tanzania.</p>'
        f'<div class="hgrid">{hcards}</div>'
        f'<div class="verdict" style="margin-top:6mm;border-left-color:#2A9D8F"><b>After the summit</b>'
        f'<span>Spend a recovery day touring a smallholder coffee co-op above Moshi, soaking in Kikuletwa (Chemka) geothermal springs, '
        f'or walking beneath Materuni Waterfall (80 m) before flying home or heading west to Tarangire and Ngorongoro.</span></div>'
        f'{foot("19")}</section>'
    )

    # Back cover before credits so cr.html() captures every photo
    back_u, back_pm = load_local("back", "Back cover · Kilimanjaro", max_px=1850, vignette=.10)

    p20 = (
        f'<section class="flow wcred">{W.runhead("Kilimanjaro", "Credits")}'
        f'<h2 class="wh">Credits</h2>{cr.html()}'
        f'<h3>Data &amp; cartography</h3>'
        f'<p>Route geometries (7 GPS tracks), 70-point elevation profiles, landmarks and park species compiled from Bro Knows A Trail database, '
        f'OpenStreetMap © contributors (ODbL), iNaturalist research-grade observations (Creative Commons licences credited above) and Wikimedia Commons (filenames &amp; licences credited above). '
        f'Shaded relief terrain: Mapzen terrain tiles on AWS Open Data (SRTM, GMTED). Titles set in Anton, DM Serif Display and Montserrat (SIL Open Font License).</p>'
        f'</section>'
    )

    back = (
        f'<section class="page wback">'
        + (f'<img class="bg" src="{back_u}">' if back_u else "")
        + '<div class="wash"></div>'
        f'<h2>Pole, pole<br>to the roof.</h2>'
        f'<p class="s">Explore every Kilimanjaro route, elevation profile and park wildlife record live. Free, no sign-up.</p>'
        f'<div class="q">{R.qr(url, 30)}{safe_esc(url.replace("https://", ""))}</div>'
        + (f'<p class="cr">{safe_esc(photo_credit_str(back_pm))}</p>' if back_pm else "")
        + f'<div class="ft"><span>Bro Knows A Trail · Mount Kilimanjaro · 5,895 m</span><span>{safe_esc(R.EDITION)}</span></div>'
        f'</section>'
    )

    css = (storycover.CSS + W.CSS + CSS).replace("APPDIR", R.HERE).replace("PAPERURI", R.film.paper_uri(R.CACHE))
    html = R.page_doc(
        "Mount Kilimanjaro · Great Crossing Dossier",
        p1 + p2 + p3 + p4 + p5 + "".join(route_pages) + "".join(hero_pages) + p16 + p17 + p18 + p19 + p20 + back,
        magpages.CSS3 + css,
    )
    return R.to_pdf(html)


if __name__ == "__main__":
    sys.stdout.buffer.write(build())
