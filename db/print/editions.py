"""Unified 19-page Collector's Edition renderer with 16 bespoke cover styles.

    python -I /app/editions.py <slug> > <slug>.pdf

Metadata: /app/data/editions_meta.json
Data:     /app/data/ed_<slug>.json + /app/data/ed_photos/<slug>/*.jpg
"""
import html as _html
import json
import os
import sys

sys.path.insert(0, "/app")
import render as R
import magpages
import storycover
import wild as W
from maps import View, esc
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

/* ======== 16 DISTINCT COVER ARCHITECTURES (no inset:, explicit top/right/bottom/left) ======== */
.ecov{position:relative;width:210mm;height:297mm;overflow:hidden;background:#141210;color:#F4ECD8}
.ecov img.bg{position:absolute;top:0;left:0;width:210mm;height:297mm;object-fit:cover}
.ecov .scrim{position:absolute;top:0;right:0;bottom:0;left:0}
.ecov .logo{height:5.6mm;width:auto}

/* 1. TMB: Swiss Alpine Club cobalt top strip + crimson badge */
.cv-tmb .topb{position:absolute;top:0;left:0;right:0;height:66mm;background:#142B47;padding:11mm 13mm 0;box-sizing:border-box;border-bottom:2.2mm solid #C1272D}
.cv-tmb .trow{display:flex;justify-content:space-between;align-items:center;margin-bottom:6mm}
.cv-tmb .trow span{font:700 5.4pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:#BDD0E4}
.cv-tmb h1{font:400 44pt/.92 Anton;text-transform:uppercase;color:#F4ECD8;margin:0;letter-spacing:.01em}
.cv-tmb .sub{display:flex;justify-content:space-between;align-items:center;margin-top:3mm;font:700 5.6pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#F2A91E}
.cv-tmb .win{position:absolute;top:66mm;left:0;right:0;bottom:0;overflow:hidden}
.cv-tmb .win img{width:100%;height:100%;object-fit:cover;display:block}
.cv-tmb .badge{position:absolute;right:12mm;top:76mm;background:#C1272D;color:#F4ECD8;padding:3mm 4mm;font:800 5.8pt/1.35 Montserrat;letter-spacing:.18em;text-transform:uppercase;text-align:center}
.cv-tmb .cr{position:absolute;left:12mm;right:12mm;bottom:9mm;font-size:4.8pt;color:#F4ECD8;background:rgba(14,22,34,.62);padding:1.1mm 2.2mm;margin:0}

/* 2. Dolomites: Pale limestone high-key gallery mat */
.cv-dolomites{background:#F3EFE6;color:#222831}
.cv-dolomites .mat{position:absolute;top:11mm;left:11mm;right:11mm;height:186mm;overflow:hidden;background:#d8d3c8}
.cv-dolomites .mat img{width:100%;height:100%;object-fit:cover;display:block}
.cv-dolomites .cap{position:absolute;left:13mm;right:13mm;top:205mm;bottom:11mm;display:flex;flex-direction:column;justify-content:space-between;text-align:center}
.cv-dolomites .ey{font:700 5.6pt Montserrat;letter-spacing:.30em;text-transform:uppercase;color:#8C6356}
.cv-dolomites h1{font:400 54pt/.92 DMSerif;color:#1F262E;margin:1.5mm 0}
.cv-dolomites .it{font:italic 19pt DMSerifI;color:#B55C48;margin:0}
.cv-dolomites .ft{border-top:.3mm solid #1F262E;padding-top:2.8mm;display:flex;justify-content:space-between;align-items:center;font:600 4.9pt Montserrat;letter-spacing:.16em;text-transform:uppercase;color:#444D56}

/* 3. Annapurna: Prayer-flag ochre top bar + bottom giant Anton stack */
.cv-annapurna .pflags{position:absolute;top:0;left:0;right:0;height:4mm;display:flex}
.cv-annapurna .pflags i{flex:1;height:100%}
.cv-annapurna .scrim{background:linear-gradient(180deg,rgba(14,18,26,.68) 0%,rgba(14,18,26,.08) 38%,rgba(14,18,26,.22) 55%,rgba(14,18,26,.90) 100%)}
.cv-annapurna .top{position:absolute;top:13mm;left:13mm;right:13mm;display:flex;justify-content:space-between;align-items:center}
.cv-annapurna .top span{font:700 5.4pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:#F4ECD8}
.cv-annapurna .bot{position:absolute;left:13mm;right:13mm;bottom:20mm}
.cv-annapurna .ey{display:block;font:800 5.8pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#F2A91E;margin-bottom:2mm}
.cv-annapurna h1{font:400 72pt/.86 Anton;text-transform:uppercase;color:#F4ECD8;margin:0}
.cv-annapurna .it{display:block;font:italic 18pt DMSerifI;color:#F2A91E;margin-top:2mm}
.cv-annapurna .cr{position:absolute;left:13mm;right:13mm;bottom:9mm;font-size:4.7pt;color:#CFC2AA;margin:0;border-top:.2mm solid rgba(244,236,216,.4);padding-top:1.8mm}

/* 4. Lofoten: Nordic midnight-navy vertical spine + glacial ice-blue accent */
.cv-lofoten{background:#0E1E2E}
.cv-lofoten .spine{position:absolute;top:0;left:0;bottom:0;width:40mm;background:#0E1E2E;border-right:.9mm solid #8ED1E6;box-sizing:border-box}
.cv-lofoten .spine .no{position:absolute;top:13mm;left:0;right:0;text-align:center;font:800 6.2pt Montserrat;letter-spacing:.24em;color:#8ED1E6}
.cv-lofoten .spine .vwrap{position:absolute;left:50%;top:50%;width:155mm;height:26mm;margin-left:-77.5mm;margin-top:-13mm;transform:rotate(-90deg);display:flex;align-items:center;justify-content:center}
.cv-lofoten .spine h1{font:400 52pt/1 Anton;text-transform:uppercase;letter-spacing:.05em;color:#F4ECD8;margin:0;white-space:nowrap}
.cv-lofoten .spine .bt{position:absolute;left:4mm;right:4mm;bottom:11mm;border-top:.25mm solid rgba(142,209,230,.55);padding-top:2mm;text-align:center;font:700 4.9pt/1.45 Montserrat;letter-spacing:.18em;text-transform:uppercase;color:#B8DDE9}
.cv-lofoten .pic{position:absolute;left:40mm;right:0;top:0;bottom:0;overflow:hidden}
.cv-lofoten .pic img{width:100%;height:100%;object-fit:cover;display:block}
.cv-lofoten .pic .lg{position:absolute;right:11mm;top:11mm;height:5.4mm;width:auto}
.cv-lofoten .pic .tag{position:absolute;left:10mm;right:10mm;bottom:10mm;background:rgba(14,30,46,.76);padding:2.6mm 3.4mm;border-left:1.5mm solid #8ED1E6;font:700 5.2pt/1.4 Montserrat;letter-spacing:.16em;text-transform:uppercase;color:#F4ECD8}
.cv-lofoten .pic .tag em{display:block;font:italic 12pt DMSerifI;text-transform:none;letter-spacing:0;color:#8ED1E6}

/* 5. Japan: Off-white gallery top + vermilion hanko seal + Fraunces light */
.cv-japan{background:#F5F1E7;color:#1D1A17}
.cv-japan .head{position:absolute;top:12mm;left:14mm;right:14mm}
.cv-japan .trow{display:flex;justify-content:space-between;align-items:center;border-bottom:.35mm solid #1D1A17;padding-bottom:2.8mm;margin-bottom:5.5mm}
.cv-japan .trow span{font:700 5.3pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#5A4F46}
.cv-japan .hrow{display:flex;justify-content:space-between;align-items:flex-end}
.cv-japan h1{font-family:Fraunces;font-variation-settings:"opsz" 144,"wght" 320,"SOFT" 0;font-weight:320;font-size:68pt;line-height:.86;letter-spacing:-.025em;color:#1D1A17;margin:0}
.cv-japan .hanko{width:15mm;height:15mm;background:#C22E24;color:#F5F1E7;display:flex;align-items:center;justify-content:center;font:800 10.5pt Montserrat;letter-spacing:.08em}
.cv-japan .sub{font:italic 15.5pt DMSerifI;color:#C22E24;margin:2.5mm 0 0}
.cv-japan .pic{position:absolute;top:72mm;left:14mm;right:14mm;bottom:16mm;overflow:hidden;border:.35mm solid #1D1A17}
.cv-japan .pic img{width:100%;height:100%;object-fit:cover;display:block}
.cv-japan .cr{position:absolute;left:14mm;right:14mm;bottom:8mm;display:flex;justify-content:space-between;font:600 4.9pt Montserrat;letter-spacing:.15em;text-transform:uppercase;color:#5A4F46}

/* 6. Peru: Terracotta & cobalt Andean woven-rule band */
.cv-peru .scrim{background:linear-gradient(180deg,rgba(24,14,12,.72) 0%,rgba(24,14,12,.14) 40%,rgba(24,14,12,.22) 60%,rgba(24,14,12,.86) 100%)}
.cv-peru .band{position:absolute;left:0;right:0;top:40mm;padding:5mm 14mm;background:rgba(155,58,34,.88);border-top:1.4mm solid #F2A91E;border-bottom:1.4mm solid #2C6E91}
.cv-peru .band .ey{display:block;font:800 5.6pt Montserrat;letter-spacing:.28em;text-transform:uppercase;color:#F6E3B6;margin-bottom:1.4mm}
.cv-peru .band h1{font:400 62pt/.88 Anton;text-transform:uppercase;color:#F6EED9;margin:0}
.cv-peru .band p{margin:1.6mm 0 0;font:italic 16pt DMSerifI;color:#F6E3B6}
.cv-peru .top{position:absolute;top:12mm;left:14mm;right:14mm;display:flex;justify-content:space-between;align-items:center}
.cv-peru .top span{font:700 5.3pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#F4ECD8}
.cv-peru .ft{position:absolute;left:14mm;right:14mm;bottom:10mm;border-top:.25mm solid rgba(242,169,30,.7);padding-top:2mm;display:flex;justify-content:space-between;font:600 4.9pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#E6DCC2}

/* 7. Bhutan: Saffron & monastery-maroon architectural frame */
.cv-bhutan .frame{position:absolute;top:8mm;right:8mm;bottom:8mm;left:8mm;border:.8mm solid #D97E1A;box-sizing:border-box}
.cv-bhutan .frame2{position:absolute;top:10.5mm;right:10.5mm;bottom:10.5mm;left:10.5mm;border:.25mm solid rgba(217,126,26,.6)}
.cv-bhutan .scrim{background:linear-gradient(180deg,rgba(48,14,16,.76) 0%,rgba(48,14,16,.14) 40%,rgba(48,14,16,.18) 62%,rgba(48,14,16,.88) 100%)}
.cv-bhutan .top{position:absolute;top:16mm;left:16mm;right:16mm;text-align:center}
.cv-bhutan .top span{display:block;font:700 5.5pt Montserrat;letter-spacing:.3em;text-transform:uppercase;color:#F2B84B;margin:3.5mm 0 2mm}
.cv-bhutan h1{font:400 78pt/.88 DMSerif;color:#F6EED9;margin:0}
.cv-bhutan .it{display:block;font:italic 20pt DMSerifI;color:#F2B84B;margin-top:2mm}
.cv-bhutan .bot{position:absolute;left:16mm;right:16mm;bottom:15mm;text-align:center;font:700 5.1pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#E6DCC2;border-top:.22mm solid rgba(242,184,75,.55);padding-top:2.4mm}

/* 8. Nandi: Cloud-sea twilight indigo + geometric circle accent */
.cv-nandi .scrim{background:linear-gradient(180deg,rgba(18,26,48,.74) 0%,rgba(18,26,48,.16) 44%,rgba(18,26,48,.86) 100%)}
.cv-nandi .ring{position:absolute;left:50%;top:118mm;width:128mm;height:128mm;margin-left:-64mm;border-radius:50%;border:.35mm solid rgba(210,224,242,.42);pointer-events:none}
.cv-nandi .top{position:absolute;top:12mm;left:14mm;right:14mm;display:flex;justify-content:space-between;align-items:center}
.cv-nandi .top span{font:700 5.3pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#CBD8EC}
.cv-nandi .bot{position:absolute;left:14mm;right:14mm;bottom:20mm;text-align:center}
.cv-nandi .ey{display:block;font:700 5.6pt Montserrat;letter-spacing:.3em;text-transform:uppercase;color:#AFC6E8;margin-bottom:2mm}
.cv-nandi h1{font:400 60pt/.90 DMSerif;color:#F4F7FC;margin:0}
.cv-nandi .it{display:block;font:italic 18pt DMSerifI;color:#CBD8EC;margin-top:1.8mm}
.cv-nandi .cr{position:absolute;left:14mm;right:14mm;bottom:9mm;text-align:center;font-size:4.7pt;color:#B8C7DD;margin:0}

/* 9. Badami: Terracotta sandstone solid top slab + photo window */
.cv-badami{background:#8E3B25;color:#F6EED9}
.cv-badami .head{position:absolute;top:0;left:0;right:0;height:86mm;background:#8E3B25;padding:12mm 14mm 0;box-sizing:border-box;text-align:center}
.cv-badami .head .ey{display:block;font:700 5.5pt Montserrat;letter-spacing:.28em;text-transform:uppercase;color:#F4CBA0;margin:4mm 0 2mm}
.cv-badami h1{font:400 68pt/.88 DMSerif;color:#F6EED9;margin:0}
.cv-badami .rule{width:46mm;height:.7mm;background:#F4CBA0;margin:4mm auto 3mm}
.cv-badami .it{font:italic 16pt DMSerifI;color:#F4CBA0;margin:0}
.cv-badami .pic{position:absolute;top:86mm;left:12mm;right:12mm;bottom:14mm;border:.5mm solid #F4CBA0;overflow:hidden}
.cv-badami .pic img{width:100%;height:100%;object-fit:cover;display:block}
.cv-badami .cr{position:absolute;left:12mm;right:12mm;bottom:6.5mm;text-align:center;font-size:4.7pt;color:#F4CBA0;margin:0}

/* 10. Himalayan Passes: Altitude ruler left margin */
.cv-passes .ruler{position:absolute;top:0;left:0;bottom:0;width:24mm;background:rgba(16,22,28,.86);border-right:.45mm solid #F2A91E;padding:16mm 0;box-sizing:border-box;display:flex;flex-direction:column;justify-content:space-between;align-items:center}
.cv-passes .ruler span{font:800 6pt Montserrat;letter-spacing:.08em;color:#F2A91E}
.cv-passes .ruler i{width:8mm;height:.25mm;background:rgba(244,236,216,.55);display:block}
.cv-passes .scrim{background:linear-gradient(180deg,rgba(14,20,28,.64) 0%,rgba(14,20,28,.12) 45%,rgba(14,20,28,.86) 100%)}
.cv-passes .top{position:absolute;top:12mm;left:32mm;right:12mm;display:flex;justify-content:space-between;align-items:center}
.cv-passes .top span{font:700 5.3pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#F4ECD8}
.cv-passes .bot{position:absolute;left:32mm;right:12mm;bottom:18mm}
.cv-passes .ey{display:block;font:800 5.8pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#F2A91E;margin-bottom:2mm}
.cv-passes h1{font:400 58pt/.88 Anton;text-transform:uppercase;color:#F4ECD8;margin:0}
.cv-passes .it{display:block;font:italic 16pt DMSerifI;color:#E6DCC2;margin-top:2mm}
.cv-passes .cr{position:absolute;left:32mm;right:12mm;bottom:8mm;font-size:4.7pt;color:#CFC2AA;margin:0}

/* 11. Coffee: Deep espresso framed estate print */
.cv-coffee{background:#231812;color:#F2E4C9}
.cv-coffee .frame{position:absolute;top:9mm;right:9mm;bottom:9mm;left:9mm;border:.45mm solid #C89B5B}
.cv-coffee .scrim{background:linear-gradient(180deg,rgba(35,24,18,.78) 0%,rgba(35,24,18,.20) 42%,rgba(35,24,18,.88) 100%)}
.cv-coffee .mid{position:absolute;top:36mm;left:16mm;right:16mm;text-align:center}
.cv-coffee .ey{display:block;font:700 5.5pt Montserrat;letter-spacing:.28em;text-transform:uppercase;color:#D8AE70;margin:4mm 0 2mm}
.cv-coffee h1{font:400 58pt/.90 DMSerif;color:#F6EED9;margin:0}
.cv-coffee .it{display:block;font:italic 19pt DMSerifI;color:#D8AE70;margin-top:2mm}
.cv-coffee .bot{position:absolute;left:16mm;right:16mm;bottom:14mm;display:flex;justify-content:space-between;font:600 4.9pt Montserrat;letter-spacing:.16em;text-transform:uppercase;color:#E6D2AF;border-top:.22mm solid rgba(200,155,91,.55);padding-top:2.2mm}

/* 12. Tea: Deep emerald split bottom card */
.cv-tea{background:#123328;color:#F4ECD8}
.cv-tea .pic{position:absolute;top:0;left:0;right:0;height:212mm;overflow:hidden}
.cv-tea .pic img{width:100%;height:100%;object-fit:cover;display:block}
.cv-tea .pic .lg{position:absolute;left:13mm;top:12mm;height:5.6mm;width:auto}
.cv-tea .bot{position:absolute;left:0;right:0;top:212mm;bottom:0;background:#123328;border-top:1.6mm solid #D7B668;padding:9mm 14mm 9mm;box-sizing:border-box;display:flex;flex-direction:column;justify-content:space-between}
.cv-tea .ey{font:700 5.5pt Montserrat;letter-spacing:.28em;text-transform:uppercase;color:#D7B668}
.cv-tea h1{font:400 48pt/.92 DMSerif;color:#F4ECD8;margin:1.5mm 0}
.cv-tea .it{font:italic 15.5pt DMSerifI;color:#C8DFCF;margin:0}
.cv-tea .ft{display:flex;justify-content:space-between;font:600 4.8pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#9FC0AD;border-top:.2mm solid rgba(215,182,104,.4);padding-top:2mm}

/* 13. Dark Skies: Celestial star-chart concentric rings */
.cv-darksky{background:#090E1A;color:#F4ECD8}
.cv-darksky .scrim{background:linear-gradient(180deg,rgba(9,14,26,.64) 0%,rgba(9,14,26,.25) 45%,rgba(9,14,26,.88) 100%)}
.cv-darksky .c1{position:absolute;left:50%;top:66mm;width:154mm;height:154mm;margin-left:-77mm;border-radius:50%;border:.25mm solid rgba(242,193,92,.45)}
.cv-darksky .c2{position:absolute;left:50%;top:80mm;width:126mm;height:126mm;margin-left:-63mm;border-radius:50%;border:.18mm dashed rgba(242,193,92,.4)}
.cv-darksky .top{position:absolute;top:12mm;left:14mm;right:14mm;display:flex;justify-content:space-between;align-items:center}
.cv-darksky .top span{font:700 5.3pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#F2C15C}
.cv-darksky .mid{position:absolute;top:114mm;left:18mm;right:18mm;text-align:center}
.cv-darksky .ey{display:block;font:700 5.6pt Montserrat;letter-spacing:.32em;text-transform:uppercase;color:#F2C15C;margin-bottom:2mm}
.cv-darksky h1{font:400 62pt/.90 DMSerif;color:#F6EED9;margin:0}
.cv-darksky .it{display:block;font:italic 17pt DMSerifI;color:#F2C15C;margin-top:2.5mm}
.cv-darksky .ft{position:absolute;left:14mm;right:14mm;bottom:10mm;display:flex;justify-content:space-between;font:600 4.8pt Montserrat;letter-spacing:.16em;text-transform:uppercase;color:#B8C2D6;border-top:.2mm solid rgba(242,193,92,.45);padding-top:2mm}

/* 14. Meghalaya: Misty moss-green botanical Fraunces cover */
.cv-meghalaya .scrim{background:linear-gradient(180deg,rgba(14,28,22,.70) 0%,rgba(14,28,22,.16) 44%,rgba(14,28,22,.86) 100%)}
.cv-meghalaya .top{position:absolute;top:12mm;left:13mm;right:13mm;display:flex;justify-content:space-between;align-items:center}
.cv-meghalaya .top span{font:700 5.3pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:#C8E6D6}
.cv-meghalaya .bot{position:absolute;left:13mm;right:13mm;bottom:20mm;border-left:2.2mm solid #7CE0C3;padding-left:5mm}
.cv-meghalaya .ey{display:block;font:800 5.6pt Montserrat;letter-spacing:.28em;text-transform:uppercase;color:#7CE0C3;margin-bottom:1.6mm}
.cv-meghalaya h1{font-family:Fraunces;font-variation-settings:"opsz" 144,"wght" 700,"SOFT" 60;font-weight:700;font-size:66pt;line-height:.88;color:#F4ECD8;margin:0}
.cv-meghalaya .it{display:block;font:italic 18pt DMSerifI;color:#7CE0C3;margin-top:2mm}
.cv-meghalaya .cr{position:absolute;left:13mm;right:13mm;bottom:9mm;font-size:4.7pt;color:#CFE2D7;margin:0}

/* 15. Monsoon: Rain-slate & marigold almanac */
.cv-monsoon{background:#1B2830}
.cv-monsoon .scrim{background:linear-gradient(180deg,rgba(18,30,38,.78) 0%,rgba(18,30,38,.18) 46%,rgba(18,30,38,.86) 100%)}
.cv-monsoon .top{position:absolute;top:13mm;left:14mm;right:14mm;display:flex;justify-content:space-between;align-items:center;border-bottom:.3mm solid rgba(242,169,30,.65);padding-bottom:3mm}
.cv-monsoon .top span{font:700 5.4pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:#F2A91E}
.cv-monsoon .head{position:absolute;top:36mm;left:14mm;right:14mm}
.cv-monsoon h1{font:400 62pt/.88 Anton;text-transform:uppercase;color:#F4ECD8;margin:0}
.cv-monsoon .it{display:block;font:italic 20pt DMSerifI;color:#F2A91E;margin-top:2mm}
.cv-monsoon .bot{position:absolute;left:14mm;right:14mm;bottom:10mm;display:flex;justify-content:space-between;font:600 4.9pt Montserrat;letter-spacing:.15em;text-transform:uppercase;color:#CBD7DC;border-top:.22mm solid rgba(244,236,216,.45);padding-top:2mm}

/* 16. Weird & Extreme India: Retro field-science specimen card */
.cv-weird{background:url(PAPERURI) #EFE4CC;background-size:120mm;color:#1D1916}
.cv-weird .border{position:absolute;top:9mm;right:9mm;bottom:9mm;left:9mm;border:.8mm solid #1D1916;box-sizing:border-box}
.cv-weird .head{position:absolute;top:14mm;left:15mm;right:15mm;border-bottom:.55mm solid #1D1916;padding-bottom:4mm}
.cv-weird .trow{display:flex;justify-content:space-between;align-items:center;margin-bottom:3.5mm}
.cv-weird .trow span{font:800 5.4pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:#B3242B}
.cv-weird h1{font:400 48pt/.90 Anton;text-transform:uppercase;color:#1D1916;margin:0;letter-spacing:.01em}
.cv-weird .it{display:block;font:italic 16pt DMSerifI;color:#B3242B;margin-top:1.2mm}
.cv-weird .pic{position:absolute;top:66mm;left:15mm;right:15mm;height:186mm;border:.5mm solid #1D1916;padding:1.5mm;background:#F8F2E4;box-sizing:border-box}
.cv-weird .pic img{width:100%;height:100%;object-fit:cover;display:block}
.cv-weird .stamps{position:absolute;left:15mm;right:15mm;bottom:14mm;display:flex;justify-content:space-between;align-items:center;font:700 5pt Montserrat;letter-spacing:.15em;text-transform:uppercase;color:#1D1916}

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


def logo_tint(hex_col):
    import base64, re
    svg = open(os.path.join(R.BRAND, "logo-cream.svg"), "r", encoding="utf-8").read()
    svg = re.sub(r"#F2E9CE", hex_col, svg, flags=re.I)
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def render_cover(m, cov_u, cov_pm):
    st = m["cover_style"]
    lc = f"file://{R.BRAND}/logo-cream.svg"
    bg = f'<img class="bg" src="{cov_u}">' if cov_u else ""
    cred = safe_esc(photo_credit_str(cov_pm))
    t_big = safe_esc(m["short"])
    no_s = f"No. {m['no']}"
    deck = safe_esc(m["title"])

    if st == "tmb":
        return (
            f'<section class="page ecov cv-tmb">'
            f'<div class="topb"><div class="trow"><img class="logo" src="{lc}"><span>Great Crossing · {no_s}</span></div>'
            f'<h1>Tour du Mont Blanc</h1><div class="sub"><span>France · Italy · Switzerland</span><span>170 km · 10,000 m</span></div></div>'
            f'<div class="win">' + (f'<img src="{cov_u}">' if cov_u else '') + '</div>'
            f'<div class="badge">3 Nations<br>11 Cols</div><p class="cr">{cred}</p></section>'
        )
    if st == "dolomites":
        return (
            f'<section class="page ecov cv-dolomites">'
            f'<div class="mat">' + (f'<img src="{cov_u}">' if cov_u else '') + '</div>'
            f'<div class="cap"><div><span class="ey">Great Crossing · {no_s} · Italy</span>'
            f'<h1>Dolomites</h1><p class="it">Alta Via 1 &amp; Limestone Spires</p></div>'
            f'<div class="ft"><img style="height:4.6mm" src="{logo_tint("#1F262E")}"><span>{cred}</span></div></div></section>'
        )
    if st == "annapurna":
        pf = "".join(f'<i style="background:{c}"></i>' for c in ("#1F5A9E","#F4F1EA","#C9312B","#2D6A4F","#F2A91E"))
        return (
            f'<section class="page ecov cv-annapurna">{bg}<div class="scrim"></div><div class="pflags">{pf}</div>'
            f'<div class="top"><img class="logo" src="{lc}"><span>Nepal Himalaya · {no_s}</span></div>'
            f'<div class="bot"><span class="ey">Thorong La · 5,416 m</span><h1>Annapurna</h1><span class="it">Circuit &amp; Mustang High Valley</span></div>'
            f'<p class="cr">{cred}</p></section>'
        )
    if st == "lofoten":
        return (
            f'<section class="page ecov cv-lofoten">'
            f'<div class="spine"><div class="no">{no_s}</div><div class="vwrap"><h1>Lofoten</h1></div>'
            f'<div class="bt">68° North<br>Arctic Norway<br>53 ridges</div></div>'
            f'<div class="pic">' + (f'<img src="{cov_u}">' if cov_u else '') + f'<img class="lg" src="{lc}">'
            f'<div class="tag"><em>Midnight sun &amp; sea spires</em>{cred}</div></div></section>'
        )
    if st == "japan":
        return (
            f'<section class="page ecov cv-japan">'
            f'<div class="head"><div class="trow"><img style="height:5mm" src="{logo_tint("#1D1A17")}"><span>Sacred Paths · {no_s}</span></div>'
            f'<div class="hrow"><h1>Japan</h1><div class="hanko">{m["no"]}</div></div>'
            f'<p class="sub">Kumano Kodo · Nakasendō · Mount Fuji</p></div>'
            f'<div class="pic">' + (f'<img src="{cov_u}">' if cov_u else '') + '</div>'
            f'<div class="cr"><span>575 sacred trails · Honshu</span><span>{cred}</span></div></section>'
        )
    if st == "peru":
        return (
            f'<section class="page ecov cv-peru">{bg}<div class="scrim"></div>'
            f'<div class="top"><img class="logo" src="{lc}"><span>Andes &amp; Cusco · {no_s}</span></div>'
            f'<div class="band"><span class="ey">Qhapaq Ñan · Cordillera Blanca</span><h1>Inca &amp; Andes</h1>'
            f'<p>Machu Picchu, Salkantay &amp; Ausangate</p></div>'
            f'<div class="ft"><span>239 Andean tracks</span><span>{cred}</span></div></section>'
        )
    if st == "bhutan":
        return (
            f'<section class="page ecov cv-bhutan">{bg}<div class="scrim"></div><div class="frame"></div><div class="frame2"></div>'
            f'<div class="top"><img class="logo" src="{lc}"><span>Eastern Himalaya · {no_s}</span>'
            f'<h1>Bhutan</h1><span class="it">Dragon Paths &amp; Tiger’s Nest</span></div>'
            f'<div class="bot">{cred}</div></section>'
        )
    if st == "nandi":
        return (
            f'<section class="page ecov cv-nandi">{bg}<div class="scrim"></div><div class="ring"></div>'
            f'<div class="top"><img class="logo" src="{lc}"><span>Karnataka Rock Trilogy · {no_s}</span></div>'
            f'<div class="bot"><span class="ey">60 km North of Bengaluru · 27 Trails</span><h1>Nandi &amp; Skandagiri</h1>'
            f'<span class="it">Cloud-Sea Forts &amp; Granite Ridges</span></div><p class="cr">{cred}</p></section>'
        )
    if st == "badami":
        return (
            f'<section class="page ecov cv-badami">'
            f'<div class="head"><img class="logo" src="{lc}"><span class="ey">Chalukya Country · {no_s}</span>'
            f'<h1>Badami</h1><div class="rule"></div><p class="it">Red Cliffs, Caves &amp; Pattadakal</p></div>'
            f'<div class="pic">' + (f'<img src="{cov_u}">' if cov_u else '') + f'</div><p class="cr">{cred}</p></section>'
        )
    if st == "passes":
        ticks = "".join(f"<span>{e}</span><i></i>" for e in ("5,798 m", "5,359 m", "4,890 m", "4,551 m", "3,978 m"))
        return (
            f'<section class="page ecov cv-passes">{bg}<div class="scrim"></div>'
            f'<div class="ruler">{ticks}</div>'
            f'<div class="top"><img class="logo" src="{lc}"><span>Special Edition · {no_s}</span></div>'
            f'<div class="bot"><span class="ey">1,283 Saddles · Indian Himalaya</span><h1>High Mountain<br>Passes</h1>'
            f'<span class="it">Umling La · Khardung La · Kunzum · Hampta</span></div><p class="cr">{cred}</p></section>'
        )
    if st == "coffee":
        return (
            f'<section class="page ecov cv-coffee">{bg}<div class="scrim"></div><div class="frame"></div>'
            f'<div class="mid"><img class="logo" src="{lc}"><span class="ey">Coffee, Tea &amp; Spice · {no_s}</span>'
            f'<h1>Coorg &amp;<br>Chikmagalur</h1><span class="it">Shade-Grown Arabica &amp; Shola Peaks</span></div>'
            f'<div class="bot"><span>Mullayanagiri · Kudremukh · Tadiandamol</span><span>{cred}</span></div></section>'
        )
    if st == "tea":
        return (
            f'<section class="page ecov cv-tea">'
            f'<div class="pic">' + (f'<img src="{cov_u}">' if cov_u else '') + f'<img class="lg" src="{lc}"></div>'
            f'<div class="bot"><div><span class="ey">Coffee, Tea &amp; Spice · {no_s} · Kerala &amp; TN</span>'
            f'<h1>Munnar &amp; Nilgiris</h1><p class="it">Emerald Tea Ridges, Cardamom &amp; Shola Peaks</p></div>'
            f'<div class="ft"><span>97 Southern Ghats tracks</span><span>{cred}</span></div></div></section>'
        )
    if st == "darksky":
        return (
            f'<section class="page ecov cv-darksky">{bg}<div class="scrim"></div><div class="c1"></div><div class="c2"></div>'
            f'<div class="top"><img class="logo" src="{lc}"><span>Bortle 1–2 · {no_s}</span></div>'
            f'<div class="mid"><span class="ey">Hanle · Spiti · Kutch · Thar</span><h1>Dark Skies</h1>'
            f'<span class="it">&amp; Deserts of India</span></div>'
            f'<div class="ft"><span>New-Moon Milky Way Atlas</span><span>{cred}</span></div></section>'
        )
    if st == "meghalaya":
        return (
            f'<section class="page ecov cv-meghalaya">{bg}<div class="scrim"></div>'
            f'<div class="top"><img class="logo" src="{lc}"><span>Northeast India · {no_s}</span></div>'
            f'<div class="bot"><span class="ey">Wettest Plateaus on Earth</span><h1>Meghalaya</h1>'
            f'<span class="it">Living Root Bridges, Canyons &amp; Rivers</span></div><p class="cr">{cred}</p></section>'
        )
    if st == "monsoon":
        return (
            f'<section class="page ecov cv-monsoon">{bg}<div class="scrim"></div>'
            f'<div class="top"><img class="logo" src="{lc}"><span>June – September · {no_s}</span></div>'
            f'<div class="head"><h1>Monsoon<br>Western Ghats</h1><span class="it">Andharban · Kaas · Malshej · Devkund</span></div>'
            f'<div class="bot"><span>624 Sahyadri trails</span><span>{cred}</span></div></section>'
        )
    # 16. weird
    return (
        f'<section class="page ecov cv-weird"><div class="border"></div>'
        f'<div class="head"><div class="trow"><img style="height:5mm" src="{logo_tint("#1D1916")}"><span>Field-Science Specimen Atlas · {no_s}</span></div>'
        f'<h1>Weird &amp; Extreme India</h1><span class="it">Craters, Floating Lakes, Basalt Columns &amp; Canyons</span></div>'
        f'<div class="pic">' + (f'<img src="{cov_u}">' if cov_u else '') + '</div>'
        f'<div class="stamps"><span>12 Geological Anomalies</span><span>{cred}</span></div></section>'
    )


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


def map_with_trails(trails, pins, bbox, w=184, h=184, cid="emap", exag=2.2):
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
    meta_all = json.load(open(os.path.join(R.HERE, "data", "editions_meta.json"), encoding="utf-8"))
    m = meta_all[slug]
    d = json.load(open(os.path.join(R.HERE, "data", f"ed_{slug}.json"), encoding="utf-8"))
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

    # P1: Bespoke cover
    cov_u, cov_pm = load_local("cover", f"Cover · {short}", max_px=1950, vignette=.05)
    p1 = render_cover(m, cov_u, cov_pm)
    import onecover, re
    if onecover.has(slug) and onecover.PHOTOS.get(slug):  # vintage one-off cover
        oph = onecover.PHOTOS[slug]
        if oph.get("thumb") != (cov_pm or {}).get("thumb"):
            cr.items[:] = [it for it in cr.items if not str(it[0]).startswith("Cover")]
            cr.add(oph, f"Cover · {short}"); cr.items.insert(0, cr.items.pop())
        p1 = onecover.cover(R, slug, dict(thumb=oph["thumb"], credit=R.credit_line(oph), url=url, foot="Free edition",
                                          strap=m.get("kicker", "").split(" · ")[0] + f" · No. {m['no']}", region=m.get("kicker", "").split(" · ")[-1],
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
        (16, "Culture, geology & table"),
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
        + f'</div><div class="r"><p class="wkick">Inside this edition</p><ol class="ctoc">{tocli}</ol></div></div>'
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
        f'<span><i style="background:{c}"></i>{safe_esc(ch[0][:20])}</span>'
        for ch, c in zip(m["chapters"], ("#B3242B", "#2C6E7F", "#D96B27", "#3E6B48"))
    )
    p3 = (
        f'<section class="page cpage">{W.runhead(short, "In numbers & seasons")}'
        f'<h2 class="wh">{safe_esc(short)} in numbers</h2>'
        f'<div class="cstats">{kpi_html}</div>'
        f'<p class="wkick">Monthly conditions &amp; best window</p>'
        f'<div class="sbar12">{sw_bars}</div>'
        f'<p class="wkick">Four geographic chapters in this edition</p>'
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
        f'<div class="atlas-map">{map_with_trails(trails, pins, d["atlas_bbox"], 184, 184, cid="em_" + m["no"], exag=2.1)}</div>'
        f'<div class="atlas-leg"><span><i style="background:#B3242B"></i>Highest summits &amp; passes</span>'
        f'<span><i style="background:#2C6E7F"></i>Landmarks &amp; valleys</span>'
        f'<span>Real Postgres GPS tracks on Mapzen DEM</span></div>'
        f'<div class="akey">{key_html}</div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(title)}</span><span>4</span></div></section>'
    )

    # P5-P8: 4 Chapters driven cleanly from real Postgres trails & places
    all_items = []
    for t in trails[:18]:
        all_items.append((t["name"], f'{t["length_km"]:.1f} km · +{t["gain_m"]} m · max {t["max_ele"]} m',
                          f'A {t["difficulty"].lower()}-grade {t["kind"].replace("osm ","")} spanning {t["length_km"]:.1f} km with {t["gain_m"]} m elevation gain, climbing up to {t["max_ele"]:,} m.',
                          None, None))
    for p in places[:18]:
        if len(all_items) >= 24:
            break
        el_s = f'{p["ele_m"]:,} m · ' if p.get("ele_m") else ""
        all_items.append((p["name"], f'{el_s}{p["kind"].replace("_"," ")}',
                          f'Mapped {p["kind"].replace("_"," ")} landmark positioned at {p["lat"]:.2f}° N, {p["lon"]:.2f}° E across the {short} relief zone.',
                          p["lon"], p["lat"]))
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
            f'<div class="ctop-strip"><div class="m">{map_with_trails(trails[idx*4:idx*4+8] or trails[:6], cpins, d["atlas_bbox"], 84, 74, cid="ec_" + m["no"] + "_" + str(pg), exag=2.0)}</div>'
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
            ("Region", short), ("Edition", f"No. {m['no']}"),
            ("Best season", m["kpis"][4][0]), ("Database", f"{len(trails)} tracks"),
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
        f'<p class="wdek">Tested plans pairing scenic ridges, cultural hubs and realistic daily pacing.</p>'
        f'<div class="itgrid">{it_html}</div>'
        f'<div class="champbox" style="margin-top:6mm"><h6>Packing &amp; pacing tip</h6>'
        f'<p>Match footwear to local substrate, carry layered weather protection regardless of forecast, start major climbs before peak midday glare and confirm local hut or park bookings ahead.</p></div>'
        f'<div class="wfoot"><span>Bro Knows A Trail · {safe_esc(title)}</span><span>15</span></div></section>'
    )

    # P16: Culture, History, Geology & Table
    cu_html = "".join(
        f'<div class="itcard" style="border-top-color:#B3242B"><span class="ey">Field Note 0{i+1}</span><h4>{safe_esc(h)}</h4>'
        f'<p>{safe_esc(body)}</p></div>'
        for i, (h, body) in enumerate(m["culture"])
    )
    p16 = (
        f'<section class="page cpage">{W.runhead(short, "Culture & field notes")}'
        f'<h2 class="wh">Culture, heritage &amp; field notes</h2>'
        f'<p class="wdek">Local knowledge, traditions, geology and culinary pauses that define {safe_esc(title)}.</p>'
        f'<div class="itgrid">{cu_html}</div>'
        f'<div class="champbox" style="margin-top:6mm;border-left-color:#2C6E7F"><h6>Leave it better than you found it</h6>'
        f'<p>Support small local guides, family-run guesthouses and regional craftspeople. Pack out every scrap of non-biodegradable waste and obey local shrine and sanctuary customs.</p></div>'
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

    # Back cover before credits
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

    css = (storycover.CSS + W.CSS + CSS + __import__('onecover').CSS).replace("APPDIR", R.HERE).replace("PAPERURI", R.film.paper_uri(R.CACHE))
    html = R.page_doc(title, p1 + p2 + p3 + p4 + "".join(ch_pages) + "".join(h_pages) + p13 + p14 + p15 + p16 + p17 + p18 + back, magpages.CSS3 + css)
    return R.to_pdf(html)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -I /app/editions.py <slug>")
    sys.stdout.buffer.write(build(sys.argv[1]))
