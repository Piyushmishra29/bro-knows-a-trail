"""Shared polymorphic renderer for Bro Knows A Trail Special Collector's Editions.
NatGeo-inspired 21-page dark-room monographs driven by /app/data/special_<slug>.json.

    python -I /app/specials.py <slug> > <slug>.pdf
"""
import base64, json, os, re, sys

sys.path.insert(0, "/app")
import render as R
import magpages
import wild as W
from maps import View, esc
import maps

SITE_URL = R.SITE
ALLOWED_H1_RE = re.compile(r"(</?em>|<br\s*/?>)", re.I)

CSS = """
.cpage{background:url(PAPERURI) #EFE6D2;background-size:120mm;padding:12mm 13mm 0}
.cdark{background:#171311;color:#F4ECD8;padding:12mm 13mm 0}
.cdark .wrun{color:#b8aa92;border-bottom-color:#4a3f37}
.cdark .wh{color:#F4ECD8}
.cdark .wdek{color:#cfc2aa}
.cdark .wfoot{color:#9a8d78}
.cdark .wkick{color:ACCENT1}
/* Cover */
.ccover{background:#171311}
.ccover img.bg{position:absolute;inset:0;width:210mm;height:297mm;object-fit:cover;object-position:COVER_OBJ_POS}
.ccover .logo{position:absolute;left:12mm;top:11mm;height:7mm}
.ccover .dl{position:absolute;right:12mm;top:12.5mm;font:700 6.2pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#F4ECD8;text-align:right}
.ccover .cmast{position:absolute;left:12mm;right:12mm;top:29mm;color:#F4ECD8}
.ccover.pos-bottom .cmast{top:auto;bottom:44mm}
.ccover .cmast .sm{display:block;font:italic 20pt/1.05 DMSerifI;color:#F4ECD8;margin-bottom:1.2mm}
.ccover .cmast h1{font:400 COVER_H1_PT/.88 Anton!important;text-transform:uppercase;color:#F4ECD8;letter-spacing:.005em;margin:0}
.ccover .cmast h1 em{color:ACCENT1;font-style:normal}
.ccover .cmast .tail{display:block;font:700 7.2pt Montserrat;letter-spacing:.28em;text-transform:uppercase;color:#F4ECD8;margin-top:3.4mm}
.ccover .cmast .dek{margin:4mm 0 0;max-width:124mm;font:italic 12.2pt/1.28 DMSerifI;color:#F4ECD8}
.ccover ol.chl{position:absolute;left:12mm;bottom:22mm;margin:0;padding:0;list-style:none;display:flex;gap:6mm}
.ccover ol.chl li{color:#F4ECD8;width:56mm;border-top:.4mm solid ACCENT1;padding-top:2mm}
.ccover ol.chl li b{display:block;font:400 13.2pt Anton;text-transform:uppercase;letter-spacing:.02em;color:ACCENT1}
.ccover ol.chl li span{font:600 5.7pt Montserrat;letter-spacing:.15em;text-transform:uppercase;color:#E6DCC2}
.ccover .cr{position:absolute;right:12mm;bottom:15mm;font-size:5.2pt;color:#DDD2B1;text-align:right;max-width:104mm}
.ccover .ft{position:absolute;left:12mm;right:12mm;bottom:8mm;border-top:.25mm solid rgba(244,236,216,.72);padding-top:1.8mm;display:flex;justify-content:space-between;font:600 5.8pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#F4ECD8}

/* Cover variant: centered_mist (Waterfalls of India) */
.cv-mist{background:#122024}
.cv-mist img.bg{position:absolute;inset:0;width:210mm;height:297mm;object-fit:cover;object-position:COVER_OBJ_POS}
.cv-mist .top{position:absolute;left:12mm;right:12mm;top:11mm;display:flex;justify-content:space-between;align-items:center}
.cv-mist .top img.logo{height:6.4mm}
.cv-mist .top span{font:700 6pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#F4ECD8}
.cv-mist .mid-head{position:absolute;left:12mm;right:12mm;top:27mm;text-align:center}
.cv-mist .mid-head .bar{width:24mm;height:.9mm;background:ACCENT1;margin:0 auto 4mm}
.cv-mist .mid-head h1{font:800 28pt/1.05 Montserrat!important;letter-spacing:.25em;padding-left:.25em;text-transform:uppercase;color:#F4ECD8;margin:0;text-shadow:0 1mm 6mm rgba(0,0,0,.45)}
.cv-mist .mid-head .sub{display:block;font:italic 26pt/1.1 DMSerifI;color:#F4ECD8;margin-top:1.5mm;text-shadow:0 1mm 5mm rgba(0,0,0,.48)}
.cv-mist .mid-head .tag{display:block;font:700 5.8pt Montserrat;letter-spacing:.28em;text-transform:uppercase;color:#F4ECD8;margin-top:3.5mm;text-shadow:0 .6mm 5mm rgba(0,0,0,.78)}
.cv-mist .cr{position:absolute;right:12mm;bottom:14.5mm;font-size:5pt;color:#E8E2D0;text-align:right;text-shadow:0 .4mm 2mm rgba(0,0,0,.7)}
.cv-mist .ft{position:absolute;left:12mm;right:12mm;bottom:8mm;border-top:.25mm solid rgba(244,236,216,.68);padding-top:1.8mm;display:flex;justify-content:space-between;font:600 5.6pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#F4ECD8}

/* Cover variant: portrait_editorial (Wild Cats of India) */
.cv-port{background:#120F0D}
.cv-port img.bg{position:absolute;inset:0;width:210mm;height:297mm;object-fit:cover;object-position:COVER_OBJ_POS}
.cv-port .frame{position:absolute;top:8.5mm;right:8.5mm;bottom:8.5mm;left:8.5mm;border:.55mm solid rgba(242,169,30,.92);pointer-events:none}
.cv-port .toplogo{position:absolute;left:0;right:0;top:14mm;text-align:center}
.cv-port .toplogo img{height:5.8mm;display:inline-block}
.cv-port .bot{position:absolute;left:16mm;right:16mm;bottom:23mm;text-align:center}
.cv-port .bot .ey{display:block;font:700 6pt Montserrat;letter-spacing:.30em;text-transform:uppercase;color:ACCENT1;margin-bottom:2.8mm;text-shadow:0 .5mm 4mm rgba(0,0,0,.85)}
.cv-port .bot h1{font:400 64pt/.90 DMSerif!important;text-transform:none!important;letter-spacing:-.01em!important;color:#F4ECD8;margin:0}
.cv-port .bot .it{display:block;font:italic 40pt/1.0 DMSerifI;color:ACCENT1;margin-top:.5mm}
.cv-port .cr{position:absolute;left:16mm;right:16mm;bottom:12.5mm;font-size:4.9pt;color:#DDD2B1;text-align:center;letter-spacing:.05em}

/* Cover variant: split_band (Snakes & Venom of India) */
.cv-split{background:#0E100E}
.cv-split .band{position:absolute;left:0;right:0;top:0;height:86mm;background:#0E100E;border-bottom:1.5mm solid ACCENT1;padding:10mm 12mm 7mm;display:flex;flex-direction:column;justify-content:space-between;box-sizing:border-box}
.cv-split .band .brow{display:flex;justify-content:space-between;align-items:center}
.cv-split .band .brow img.logo{height:6.2mm}
.cv-split .band .brow span{font:700 5.8pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:ACCENT1}
.cv-split .band h1{font:400 76pt/.88 Anton!important;text-transform:uppercase;letter-spacing:.01em;color:#F4ECD8;margin:0;white-space:nowrap}
.cv-split .band h1 em{color:ACCENT1;font-style:normal}
.cv-split .band .srow{display:flex;justify-content:space-between;border-top:.22mm solid rgba(244,236,216,.28);padding-top:2mm;font:700 5.6pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#CFC8B6}
.cv-split .band .srow b{color:ACCENT1;font-weight:800}
.cv-split .pic{position:absolute;left:0;right:0;top:87.5mm;bottom:0;overflow:hidden;background:#0E100E}
.cv-split .pic img{width:100%;height:100%;object-fit:cover;object-position:COVER_OBJ_POS;display:block}
.cv-split .cr{position:absolute;right:10mm;bottom:9mm;font-size:5pt;color:#EAE3CE;background:rgba(14,16,14,.65);padding:.9mm 2mm;margin:0}

/* Cover variant: natgeo_specimen (Fungi of India) */
.cv-spec{background:#090A09}
.cv-spec img.bg{position:absolute;inset:0;width:210mm;height:297mm;object-fit:cover;object-position:COVER_OBJ_POS}
.cv-spec .top{position:absolute;left:12mm;right:12mm;top:11mm;display:flex;justify-content:space-between;align-items:center}
.cv-spec .top img.logo{height:6.2mm}
.cv-spec .top span{font:700 5.8pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#D6EAE8}
.cv-spec .title{position:absolute;left:12mm;right:12mm;top:31mm;text-align:center}
.cv-spec .title h1{font:400 76pt/.95 Montserrat!important;letter-spacing:.24em;padding-left:.24em;text-transform:uppercase;color:#F4ECD8;margin:0;text-shadow:0 1mm 6mm rgba(0,0,0,.5)}
.cv-spec .spec-lbl{position:absolute;left:12mm;bottom:12.5mm;border-left:.9mm solid ACCENT1;padding-left:2.6mm;color:#F4ECD8}
.cv-spec .spec-lbl b{display:block;font:700 5.5pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:ACCENT1;margin-bottom:.6mm}
.cv-spec .spec-lbl span{font:italic 9.5pt DMSerifI;color:#E8EEEB}
.cv-spec .cr{position:absolute;right:12mm;bottom:12.5mm;font-size:4.9pt;color:#BFCBC8;text-align:right;margin:0}

/* Cover variant: framed_monograph (Forts of India — archival cream jacket) */
.cv-frame{background:url(PAPERURI) #EFE6D2;background-size:120mm;color:#241C1A}
.cv-frame .top{position:absolute;left:12mm;right:12mm;top:11mm;display:flex;justify-content:space-between;align-items:center}
.cv-frame .top img.logo{height:6.3mm}
.cv-frame .top span{font:700 5.8pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#6a5b4a}
.cv-frame .head{position:absolute;left:12mm;right:12mm;top:27mm;text-align:center}
.cv-frame .head .orn{width:20mm;height:.75mm;background:ACCENT2;margin:0 auto 4.5mm}
.cv-frame .head h1{font:800 54pt/.94 Fraunces!important;font-variation-settings:"SOFT" 100,"WONK" 1,"opsz" 144,"wght" 800;text-transform:none!important;letter-spacing:-.015em!important;color:#241C1A;margin:0}
.cv-frame .head .sub{display:block;font:700 6.2pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:ACCENT2;margin-top:4mm}
.cv-frame .head .deck{margin:3mm auto 0;max-width:128mm;font:italic 10.6pt/1.3 DMSerifI;color:#4a3f37}
.cv-frame .mat{position:absolute;left:12mm;right:12mm;top:94mm;bottom:20mm;border:.45mm solid #241C1A;padding:1.5mm;background:#EFE6D2;box-sizing:border-box}
.cv-frame .mat img{width:100%;height:100%;object-fit:cover;object-position:COVER_OBJ_POS;display:block}
.cv-frame .capbar{position:absolute;left:12mm;right:12mm;bottom:9.5mm;border-top:.22mm solid #9c8c72;padding-top:1.8mm;display:flex;justify-content:space-between;font:600 5.1pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#4a3f37}
.cv-frame .capbar em{font-style:normal;text-transform:none;letter-spacing:.02em;color:#6a5b4a}

/* Cover variant: volcano_gods (Volcanoes of Asia) */
.cv-volc{background:#0E0B0A}
.cv-volc img.bg{position:absolute;inset:0;width:210mm;height:297mm;object-fit:cover;object-position:COVER_OBJ_POS}
.cv-volc .top{position:absolute;left:12mm;right:12mm;top:11mm;display:flex;justify-content:space-between;align-items:center}
.cv-volc .top img.logo{height:6.3mm}
.cv-volc .top span{font:700 6pt Montserrat;letter-spacing:.28em;text-transform:uppercase;color:#F4ECD8}
.cv-volc .bot{position:absolute;left:12mm;right:12mm;bottom:16mm;color:#F4ECD8}
.cv-volc .bot h1{font-family:Anton;font-weight:400;line-height:.84;text-transform:uppercase;letter-spacing:.008em;color:#F4ECD8;margin:0;white-space:nowrap}
.cv-volc .bot .rule{height:1.25mm;background:ACCENT1;margin:2.8mm 0 3mm}
.cv-volc .bot .row{display:flex;justify-content:space-between;align-items:baseline}
.cv-volc .bot .row b{font:800 15pt Montserrat;letter-spacing:.28em;text-transform:uppercase;color:ACCENT2}
.cv-volc .bot .row span{font:600 5.8pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#E6DCC2}
.cv-volc .cr{position:absolute;right:12mm;bottom:8.5mm;font-size:4.9pt;color:#CBC0AA;text-align:right;margin:0}

/* Cover variant: everest_depth (Glaciers of the Himalaya — NatGeo July 2020 EVEREST depth-mask homage) */
.cv-ev{background:#EDF2F5;color:#1C2B38}
.cv-ev .ed-top{position:absolute;left:0;right:0;top:2.8mm;text-align:center;font:800 5.6pt Montserrat;letter-spacing:.30em;text-transform:uppercase;color:#243442}
.cv-ev .win{position:absolute;top:8.5mm;right:8.5mm;bottom:8.5mm;left:8.5mm;overflow:hidden;background:#1C2836}
.cv-ev .win img.bg{position:absolute;top:0;left:0;width:100%;height:100%;object-fit:cover;z-index:1}
.cv-ev .win .brand{position:absolute;left:0;right:0;top:7mm;text-align:center;z-index:2}
.cv-ev .win .brand img{height:6mm;display:inline-block}
.cv-ev .win .pbar{position:absolute;left:10mm;right:10mm;top:17mm;height:.85mm;display:flex;z-index:2}
.cv-ev .win .pbar i{flex:1;display:block;height:100%}
.cv-ev .win .mega{position:absolute;left:4mm;right:4mm;top:22mm;height:185mm;z-index:2;display:flex;align-items:flex-start;justify-content:center}
.cv-ev .win .mega svg{width:100%;height:100%;overflow:visible}
.cv-ev .win img.fg{position:absolute;top:0;left:0;width:100%;height:100%;object-fit:cover;z-index:3;pointer-events:none}
.cv-ev .win .scrim{position:absolute;left:0;right:0;bottom:0;height:86mm;background:linear-gradient(to top,rgba(12,20,28,.86) 0%,rgba(12,20,28,.36) 58%,rgba(12,20,28,0) 100%);z-index:4}
.cv-ev .win .lockup{position:absolute;left:12mm;right:12mm;bottom:13mm;text-align:center;z-index:5}
.cv-ev .win .lockup .ey{display:block;font:800 6.2pt Montserrat;letter-spacing:.30em;text-transform:uppercase;color:#F2A91E;margin-bottom:2.2mm}
.cv-ev .win .lockup .sub{font:400 22pt/1.05 DMSerif;letter-spacing:.08em;text-transform:uppercase;color:#F4F6F8;margin:0}
.cv-ev .win .lockup .meta{display:block;font:700 5.4pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#C8D8E4;margin-top:3mm}
.cv-ev .win .tri{position:absolute;left:50%;bottom:0;width:0;height:0;margin-left:-2.4mm;border-left:2.4mm solid transparent;border-right:2.4mm solid transparent;border-bottom:4.4mm solid #C53030;z-index:5}
.cv-ev .win .cr{position:absolute;right:5mm;bottom:3.2mm;font-size:4.6pt;color:#C8D2DC;text-align:right;margin:0;z-index:5}
/* Editor */
.cedimg{margin:4mm 0 0}
.cedimg img{width:100%;height:112mm;object-fit:cover;display:block}
.cedimg figcaption{font-size:5.8pt;color:#6a5b4a;margin-top:1.2mm}
.ctoc{list-style:none;margin:0;padding:0;border-top:.3mm solid #241C1A}
.ctoc li{display:flex;justify-content:space-between;border-bottom:.18mm solid #cbbf9f;padding:1.45mm 0;font:600 8.1pt Archivo}
.ctoc li b{font:400 10.5pt Anton;color:ACCENT2;width:8mm}
.ctoc li span{flex:1}
/* Numbers & science */
.cstats{display:grid;grid-template-columns:repeat(3,1fr);gap:4mm 5mm;margin-bottom:5mm}
.cstats div{border-top:.65mm solid #241C1A;padding-top:2mm}
.cstats b{display:block;font:400 31pt/.95 Anton;color:#241C1A}
.cstats span{display:block;font:700 5.7pt Montserrat;letter-spacing:.16em;text-transform:uppercase;color:#6a5b4a;margin-top:1mm}
.ckbar{display:flex;height:10mm;margin:1.5mm 0 2mm}
.ckbar div{display:flex;align-items:center;padding-left:2.4mm;font:800 5.9pt Montserrat;letter-spacing:.14em;text-transform:uppercase;white-space:nowrap;overflow:hidden}
.ckleg{display:flex;gap:5mm;font:700 6pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#4a3f37;margin-bottom:6mm;flex-wrap:wrap}
.ckleg i{display:inline-block;width:2.8mm;height:2.8mm;margin-right:1.4mm;vertical-align:-.4mm}
.geogrid{display:grid;grid-template-columns:1fr 1fr;gap:4mm 6mm;margin-top:2mm}
.gcard{border-top:.55mm solid #241C1A;background:rgba(244,236,216,.55);padding:3mm}
.gcard h5{font:400 13.6pt Anton;text-transform:uppercase;margin:0 0 1mm;color:#241C1A}
.gcard p{margin:0;font-size:8.5pt;line-height:1.42;color:#3a2f28}
.meghbox{margin-top:6mm;background:#171311;color:#F4ECD8;padding:4.5mm 5.5mm;border-left:1.6mm solid ACCENT1}
.meghbox h6{margin:0 0 1mm;font:800 6.2pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:ACCENT1}
.meghbox p{margin:0;font:italic 10.4pt/1.38 DMSerifI;color:#EFE6D2}
/* Atlas */
.atlas-leg{display:flex;gap:6mm;margin:2.5mm 0 3mm;font:700 6.2pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#4a3f37;flex-wrap:wrap}
.atlas-leg i{display:inline-block;width:3mm;height:3mm;border-radius:50%;margin-right:1.4mm;vertical-align:-.5mm}
.akey{columns:ATLAS_COLS;column-gap:4.5mm;font-size:6.3pt;line-height:1.35;margin-top:1mm}
.akey.cols2{font-size:7.6pt;line-height:1.5}
.akey div{break-inside:avoid;border-bottom:.12mm solid #d0c4aa;padding:.55mm 0;display:flex;gap:1.2mm}
.akey b{font:400 8.2pt Anton;width:4.6mm;flex:none;color:#241C1A}
.akey.cols2 b{font-size:9.6pt;width:5.8mm}
.akey span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* Chapter pages */
.ctop-strip{display:flex;gap:4.5mm;margin-bottom:3.5mm;height:74mm}
.ctop-strip .m{width:84mm;flex:none}
.ctop-strip .ph{flex:1;min-width:0;display:flex;flex-direction:column;gap:2.5mm}
.ctop-strip .ph figure{margin:0;flex:1;min-height:0;overflow:hidden}
.ctop-strip .ph img{width:100%;height:31.5mm;object-fit:cover;display:block}
.ctop-strip .ph figcaption{font-size:5.1pt;color:#6a5b4a;margin-top:.5mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cgrid2{display:grid;grid-template-columns:1fr 1fr;gap:2.8mm 5mm}
.cgrid2.roomy{gap:6mm 6.5mm;margin-top:2.5mm}
.ccard{border-top:.45mm solid #241C1A;padding-top:1.5mm;display:flex;gap:2.2mm;break-inside:avoid;min-width:0}
.ccard .cn{font:400 13pt/1 Anton;width:6.6mm;flex:none;color:#241C1A;padding-top:.3mm}
.ccard .cb{flex:1;min-width:0}
.ccard h4{font:400 11pt/1.02 Anton;text-transform:uppercase;margin:0 0 .6mm;color:#241C1A}
.ccard .cmeta{font:700 5.3pt Montserrat;letter-spacing:.11em;text-transform:uppercase;color:#5a4c3e;margin-bottom:.7mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ccard p{margin:0;font-size:7.35pt;line-height:1.33;color:#2f2622}
.ccard .cm{font:700 5.4pt Montserrat;letter-spacing:.1em;text-transform:uppercase;color:#7A6A58;margin-top:.7mm}
.cgrid2.roomy .ccard{padding-top:2.5mm;border-top-width:.55mm}
.cgrid2.roomy .ccard .cn{font-size:16pt;width:7.8mm}
.cgrid2.roomy .ccard h4{font-size:13.2pt;margin-bottom:1mm}
.cgrid2.roomy .ccard .cmeta{font-size:5.8pt;margin-bottom:1.4mm}
.cgrid2.roomy .ccard p{font-size:8.6pt;line-height:1.45}
.cgrid2.roomy .ccard .cm{font-size:5.9pt;margin-top:1.5mm}
.kchip{display:inline-block;font:800 5pt Montserrat;letter-spacing:.1em;padding:.35mm 1.1mm;border-radius:.5mm;text-transform:uppercase;margin-right:1mm;vertical-align:.2mm}
/* Hero plates */
.wbig .cap{position:absolute;right:14mm;top:12.5mm;margin:0;font-size:5.2pt;color:#E6DCC2;background:rgba(23,19,17,.62);padding:.8mm 1.8mm;max-width:110mm;text-align:right}
.wbig .txt{top:194mm}
.wbig h2{line-height:.95;margin:0 0 1mm;white-space:nowrap}
.wbig .sci{margin:0 0 4mm}
.wbig .cols{gap:10mm;align-items:start}
.wbig .cols p{flex:1.2;font-size:10.5pt;line-height:1.47}
.wbig dl{flex:1.15;display:grid;grid-template-columns:1fr 1.25fr;gap:2.4mm 5mm;margin:0}
.wbig dl div{min-width:0}
.wbig dt{margin-top:0}
.wbig dd{margin-top:.3mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* Bonus dark plate */
.bgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:4.5mm 4.5mm;margin-top:3mm}
.bcard{background:#221C19;border-top:.55mm solid ACCENT1;overflow:hidden}
.bcard img{width:100%;height:48mm;object-fit:cover;display:block;background:#2f2723}
.bcard .bx{padding:2.2mm 2.6mm 2.4mm}
.bcard b{display:block;font:400 11.6pt/1.05 Anton;text-transform:uppercase;color:#F4ECD8}
.bcard i{display:block;font:italic 7.9pt DMSerifI;color:#D6C7AE;margin:.5mm 0 1.2mm}
.bcard p{margin:0;font-size:6.8pt;line-height:1.35;color:#bfb29d}
.bcard .bc{font-size:4.9pt;color:#8e806b;margin-top:1.2mm;line-height:1.2;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fishbox{margin-top:6mm;background:#221C19;border:.35mm solid #4a3f37;border-left:1.6mm solid ACCENT2;padding:4mm 5mm}
.fishbox h5{margin:0 0 1.2mm;font:800 6.2pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:ACCENT1}
.fishbox p{margin:0;font-size:8.5pt;line-height:1.45;color:#E6DCC2}
/* Checklist */
.wsos b{white-space:nowrap}
.wsos span{white-space:normal}
table.cchk{width:100%;border-collapse:collapse;font-size:6.75pt}
table.cchk.roomy{font-size:7.6pt}
table.cchk th{font:700 5.4pt Montserrat;letter-spacing:.15em;text-transform:uppercase;color:#6a5b4a;text-align:left;border-bottom:.35mm solid #241C1A;padding:.9mm 1mm}
table.cchk td{border-bottom:.14mm solid #d2c6ad;padding:1.12mm 1mm;vertical-align:middle}
table.cchk.roomy td{padding:2.3mm 1.2mm}
table.cchk td.box{width:4.5mm;color:#7A6A58}
table.cchk td.n{font:400 9pt Anton;color:ACCENT2;width:6mm}
table.cchk td.m{white-space:nowrap}
"""


def safe_h1(raw):
    """Escape everything except simple <em>, </em>, and <br> tags."""
    import html as _html
    parts = ALLOWED_H1_RE.split(raw or "")
    out = []
    for p in parts:
        if ALLOWED_H1_RE.fullmatch(p):
            out.append(p.lower())
        else:
            out.append(esc(_html.unescape(p)))
    return "".join(out)


def strip_url_query(url):
    if not url:
        return url
    if "wikimedia.org" in url and "?" in url:
        return url.split("?", 1)[0]
    return url


def clean_caption(title, fallback=""):
    t = R.tidy_title(title or "")
    t = "".join(ch for ch in t if ord(ch) < 0x250)
    t = re.sub(r"\s*[-–—:,;|]+\s*", " ", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" .,-_()")
    return t if len(re.findall(r"[A-Za-z]", t)) >= 4 else fallback


def norm_photo(p):
    """Accept Wikimedia photo dicts or iNaturalist dicts with thumb/photo keys."""
    if not p:
        return None
    d = dict(p)
    url = strip_url_query(d.get("thumb") or d.get("photo") or d.get("url") or "")
    d["thumb"] = url
    if d.get("author"):
        d["author"] = R.tidy_author(d["author"])
    if d.get("title"):
        d["title"] = "".join(ch for ch in str(d["title"]) if ord(ch) < 0x250)
    if not d.get("source"):
        d["source"] = "iNaturalist" if "inaturalist" in url else "Wikimedia Commons"
    return d


def kind_chip(kinds, k):
    label, bg, fg = kinds.get(k, next(iter(kinds.values())))
    return f'<span class="kchip" style="background:{bg};color:{fg}">{esc(label)}</span>'


def atlas_svg(items, kinds, bbox, w, h, cid="sat", max_z=5, r=2.0, fs=2.0, subset=False):
    view = View(bbox, w, h, pad=0.04)
    lay = ""
    for it in items:
        x, y = view.pt(it["lon"], it["lat"])
        if not (-2 <= x <= w + 2 and -2 <= y <= h + 2):
            continue
        col = kinds.get(it["kind"], next(iter(kinds.values())))[1]
        tc = kinds.get(it["kind"], next(iter(kinds.values())))[2]
        lay += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{col}" stroke="#171311" stroke-width=".35"/>'
        lay += f'<text x="{x:.2f}" y="{y + fs * .36:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="{fs}" fill="{tc}">{it["num"]}</text>'
    return maps.map_svg(view, px_per_mm=5 if subset else 4, exag=2.4, contours=False, parks=[], layers=lay, cid=cid, max_z=max_z)


def ink_logo_uri():
    """Return logo-cream.svg recoloured to dark ink for archival light jackets."""
    svg = open(os.path.join(R.BRAND, "logo-cream.svg"), "r", encoding="utf-8").read()
    svg = re.sub(r"#F2E9CE", "#241C1A", svg, flags=re.I)
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def render_cover(d, cov_u, cov_meta, cover_h1_pt):
    title = d["title"]
    edition = d["edition"]
    dateline_sub = d.get("dateline_sub", title)
    theme = d.get("theme", {})
    layout = theme.get("cover_layout", "classic")
    bg = f'<img class="bg" src="{cov_u}">' if cov_u else ""
    logo_cream = f"file://{R.BRAND}/logo-cream.svg"
    cred = R.credit_line(cov_meta) if cov_meta else ""
    site = esc(SITE_URL.replace("https://", ""))

    if layout == "centered_mist":
        return (
            f'<section class="page cv-mist">{bg}'
            f'<div class="top"><img class="logo" src="{logo_cream}"><span>{esc(edition)}</span></div>'
            f'<div class="mid-head"><div class="bar"></div>'
            f'<h1>{esc(theme.get("cover_main", "WATERFALLS"))}</h1>'
            f'<span class="sub">{esc(theme.get("cover_sub", "of India"))}</span>'
            f'<span class="tag">{esc(theme.get("cover_tail", ""))}</span></div>'
            f'<p class="cr">{cred}</p>'
            f'<div class="ft"><span>{esc(theme.get("cover_ft_left", dateline_sub))}</span><span>{site}</span></div>'
            f'</section>'
        )

    if layout == "portrait_editorial":
        return (
            f'<section class="page cv-port">{bg}'
            f'<div class="frame"></div>'
            f'<div class="toplogo"><img src="{logo_cream}"></div>'
            f'<div class="bot">'
            f'<span class="ey">{esc(edition)} · {esc(theme.get("cover_eyebrow", dateline_sub))}</span>'
            f'<h1>{esc(theme.get("cover_main", "Wild Cats"))}</h1>'
            f'<span class="it">{esc(theme.get("cover_sub", "of India"))}</span>'
            f'</div>'
            f'<p class="cr">{cred}</p>'
            f'</section>'
        )

    if layout == "split_band":
        return (
            f'<section class="page cv-split">'
            f'<div class="band">'
            f'<div class="brow"><img class="logo" src="{logo_cream}"><span>{esc(edition)} · {esc(dateline_sub)}</span></div>'
            f'<h1>{safe_h1(theme.get("cover_h1_html", title))}</h1>'
            f'<div class="srow"><span>{esc(theme.get("cover_tail", ""))}</span><b>{esc(theme.get("cover_corner", "INDIA"))}</b></div>'
            f'</div>'
            f'<div class="pic">' + (f'<img src="{cov_u}">' if cov_u else "") + '</div>'
            f'<p class="cr">{cred}</p>'
            f'</section>'
        )

    if layout == "natgeo_specimen":
        return (
            f'<section class="page cv-spec">{bg}'
            f'<div class="top"><img class="logo" src="{logo_cream}"><span>{esc(edition)} · {esc(dateline_sub)}</span></div>'
            f'<div class="title"><h1>{esc(theme.get("cover_main", "FUNGI"))}</h1></div>'
            f'<div class="spec-lbl"><b>{esc(theme.get("cover_spec_kicker", "SPECIMEN 01"))}</b>'
            f'<span>{esc(theme.get("cover_spec_name", ""))}</span></div>'
            f'<p class="cr">{cred}</p>'
            f'</section>'
        )

    if layout == "framed_monograph":
        return (
            f'<section class="page cv-frame">'
            f'<div class="top"><img class="logo" src="{ink_logo_uri()}"><span>{esc(edition)}</span></div>'
            f'<div class="head"><div class="orn"></div>'
            f'<h1>{esc(theme.get("cover_main", title))}</h1>'
            f'<span class="sub">{esc(theme.get("cover_tail", ""))}</span>'
            f'<p class="deck">{esc(theme.get("cover_dek", ""))}</p></div>'
            f'<div class="mat">' + (f'<img src="{cov_u}">' if cov_u else "") + '</div>'
            f'<div class="capbar"><span>{esc(theme.get("cover_plate_caption", title))}</span><em>{cred}</em></div>'
            f'</section>'
        )

    if layout == "volcano_gods":
        main = theme.get("cover_main", "VOLCANOES")
        fit = magpages.fit_pt(main.upper(), 186, 136, "anton", lines=1)
        return (
            f'<section class="page cv-volc">{bg}'
            f'<div class="top"><img class="logo" src="{logo_cream}"><span>{esc(edition)} · {esc(dateline_sub)}</span></div>'
            f'<div class="bot"><h1 style="font-size:{fit:.0f}pt">{esc(main)}</h1>'
            f'<div class="rule"></div>'
            f'<div class="row"><b>{esc(theme.get("cover_sub", "OF ASIA"))}</b><span>{esc(theme.get("cover_tail", ""))}</span></div></div>'
            f'<p class="cr">{cred}</p>'
            f'</section>'
        )

    if layout == "everest_depth":
        main = theme.get("cover_main", "GLACIERS").upper()
        fg_file = theme.get("cover_fg", "")
        fg_tag = f'<img class="fg" src="file://{os.path.join(R.HERE, "data", fg_file)}">' if fg_file else ""
        sub_lines = theme.get("cover_sub_lines", ["OF THE", "HIMALAYA"])
        sub_html = "<br>".join(esc(x) for x in sub_lines)
        # 5-colour Tibetan prayer-flag hairline bar echoing NatGeo 2020_07
        pbar = "".join(
            f'<i style="background:{c}"></i>'
            for c in ("#2B6CB0", "#F4ECD8", "#C53030", "#2F855A", "#E6A817")
        )
        # Ultra-tall cathedral pillar letters spanning behind the foreground mountain cutout
        mega_svg = (
            '<svg viewBox="0 0 185 170" preserveAspectRatio="none">'
            f'<text x="92.5" y="72" text-anchor="middle" font-family="Anton" font-size="60" '
            f'letter-spacing="1.2" transform="scale(1, 2.32)" fill="#F4F6F8">{esc(main)}</text>'
            '</svg>'
        )
        return (
            f'<section class="page cv-ev">'
            f'<div class="ed-top">{esc(edition)} · {esc(dateline_sub)}</div>'
            f'<div class="win">'
            + (f'<img class="bg" src="{cov_u}">' if cov_u else "")
            + f'<div class="brand"><img src="{logo_cream}"></div>'
            f'<div class="pbar">{pbar}</div>'
            f'<div class="mega">{mega_svg}</div>'
            f'{fg_tag}'
            f'<div class="scrim"></div>'
            f'<div class="lockup">'
            f'<span class="ey">{esc(theme.get("cover_eyebrow", "The Third Pole"))}</span>'
            f'<p class="sub">{sub_html}</p>'
            f'<span class="meta">{esc(theme.get("cover_tail", ""))}</span>'
            f'</div>'
            f'<div class="tri"></div>'
            f'<p class="cr">{cred}</p>'
            f'</div>'
            f'</section>'
        )

    cover_pos = theme.get("cover_pos", "top")
    hl_html = "".join(
        f'<li><b>{esc(h["big"])}</b><span>{esc(h["sub"])}</span></li>'
        for h in d["highlights"][:3]
    )
    pos_cls = " pos-bottom" if cover_pos == "bottom" else ""
    return (
        f'<section class="page ccover{pos_cls}">{bg}'
        f'<img class="logo" src="{logo_cream}">'
        f'<div class="dl">{esc(edition)}<br>{esc(dateline_sub)}</div>'
        f'<div class="cmast">'
        f'<span class="sm">{esc(theme.get("cover_sm", ""))}</span>'
        f'<h1>{safe_h1(theme.get("cover_h1_html", title))}</h1>'
        f'<span class="tail">{esc(theme.get("cover_tail", ""))}</span>'
        f'<p class="dek">{esc(theme.get("cover_dek", ""))}</p>'
        f'</div>'
        f'<ol class="chl">{hl_html}</ol>'
        f'<p class="cr">{cred}</p>'
        f'<div class="ft"><span>{esc(R.EDITION)} · collector\'s edition</span><span>{site}</span></div>'
        f'</section>'
    )


def foot(title, n):
    return f'<div class="wfoot"><span>Bro Knows A Trail · {esc(title)}</span><span>{n}</span></div>'


def build(slug):
    data_path = os.path.join(R.HERE, "data", f"special_{slug}.json")
    if not os.path.exists(data_path):
        raise SystemExit(f"Missing data file: {data_path}")
    d = json.load(open(data_path))

    title = d["title"]
    edition = d["edition"]
    dateline_sub = d.get("dateline_sub", title)
    theme = d.get("theme", {})
    accent1 = theme.get("accent", "#F2A91E")
    accent2 = theme.get("accent2", "#B3242B")
    cover_pos = theme.get("cover_pos", "top")
    cover_h1_pt = theme.get("cover_h1_pt", 74)
    cover_obj_pos = theme.get("cover_obj_pos", "center center")
    cover_fade_top = float(theme.get("cover_fade_top", 0.36 if cover_pos == "bottom" else 0.64))
    cover_fade_bottom = float(theme.get("cover_fade_bottom", 0.78 if cover_pos == "bottom" else 0.62))

    kinds = d["kinds"]
    chapters = d["chapters"]
    items = d["items"]
    by_slug = {it["slug"]: it for it in items}
    ph = d["photos"]
    hero_list = ph["heroes"]
    hero_labels = d.get("hero_labels", ["Region", "Type", "Scale", "Elevation", "Best months", "Access"])

    cr = R.Credits()
    used = set()

    def take(raw_p, px=1600, where="", **kw):
        p = norm_photo(raw_p)
        if not p or not p.get("thumb"):
            sys.stderr.write(f"[WARN] missing photo slot: {where}\n")
            return None
        if p["thumb"] in used:
            sys.stderr.write(f"[WARN] duplicate photo skipped: {where} {p['thumb']}\n")
            return None
        u = R.photo_uri(p["thumb"], px, **kw)
        if not u:
            sys.stderr.write(f"[WARN] dropped photo: {where} {p['thumb']}\n")
            return None
        used.add(p["thumb"])
        cr.add(p, where)
        return u

    # Page 1: Cover (layout-specific fade tuning)
    cov_layout = theme.get("cover_layout", "classic")
    cov_meta = norm_photo(ph["cover"])
    if cov_layout in ("split_band", "framed_monograph"):
        cov_u = take(cov_meta, 2200, f"Cover · {title}", vignette=.05)
    elif cov_layout == "everest_depth":
        bg_local = theme.get("cover_bg_local")
        if bg_local and os.path.exists(os.path.join(R.HERE, "data", bg_local)):
            cov_u = f"file://{os.path.join(R.HERE, 'data', bg_local)}"
            used.add(cov_meta["thumb"])
            cr.add(cov_meta, f"Cover · {title}")
        else:
            cov_u = take(cov_meta, 2200, f"Cover · {title}", vignette=.04)
    elif cov_layout == "natgeo_specimen":
        cov_u = take(cov_meta, 2200, f"Cover · {title}", vignette=.06, fade_top=.28, fade_bottom=.36)
    elif cov_layout == "centered_mist":
        cov_u = take(cov_meta, 2200, f"Cover · {title}", vignette=.05, fade_top=.46, fade_bottom=.30)
    elif cov_layout == "portrait_editorial":
        cov_u = take(cov_meta, 2200, f"Cover · {title}", vignette=.10, fade_top=.26, fade_bottom=.68)
    elif cov_layout == "volcano_gods":
        cov_u = take(cov_meta, 2200, f"Cover · {title}", vignette=.08, fade_top=.34, fade_bottom=.74)
    else:
        cov_u = take(cov_meta, 2200, f"Cover · {title}", vignette=.08, fade_top=cover_fade_top, fade_bottom=cover_fade_bottom)
    # the cover uses the same full-bleed / framed family as the Wild India covers (the one-off layouts above were dropped)
    import wildcover, onecover
    no = int(re.search(r"No\.\s*(\d+)", d["edition"]).group(1)) if re.search(r"No\.\s*(\d+)", d["edition"]) else 1
    hd = theme.get("cover_head")
    p1 = wildcover.cover(R, {"pid": None, "issue": no, "short": title, "kind": "Special edition", "state": d.get("dateline_sub", ""),
                             "thumb": cov_meta["thumb"] if cov_u else None, "credit": R.credit_line(cov_meta) if cov_u else "",
                             "lines": [(h["big"], h["sub"], None) for h in d["highlights"][:3]], "url": SITE_URL + "/",
                             "tag": "Collector's edition", "series": "Special edition", "foot": "Collector's edition",
                             "head": tuple(hd) if hd else None, "family": theme.get("cover_family")})
    if onecover.has(slug) and onecover.PHOTOS.get(slug):  # a cover photo chosen by eye replaces the data's own
        cr.items[:] = [it for it in cr.items if not it[0].startswith("Cover")]
        cov_meta = norm_photo(onecover.PHOTOS[slug]); cov_u = True; cr.add(cov_meta, f"Cover · {title}")
    if onecover.has(slug):
        p1 = onecover.cover(R, slug, {"thumb": cov_meta["thumb"] if cov_u else None, "credit": R.credit_line(cov_meta) if cov_u else "",
                                      "lines": [(h["big"], h["sub"]) for h in d["highlights"][:3]], "url": SITE_URL + "/",
                                      "strap": d["edition"], "region": d.get("dateline_sub", ""), "foot": "Collector's edition",
                                      "pos": theme.get("cover_pos_xy", "50% 50%")})

    # Dynamic TOC (21 pages)
    toc = [
        (3, d.get("stats_toc", "In numbers & science")),
        (4, d["atlas"]["heading"]),
    ]
    for i, ch in enumerate(chapters):
        toc.append((5 + i, ch["title"]))
    for i, h in enumerate(hero_list):
        toc.append((9 + i, by_slug[h["slug"]]["name"]))
    toc += [
        (17, d["bonus"]["heading"]),
        (18, d["checklist"]["heading"]),
        (19, d["safety"]["heading"]),
        (20, "Credits"),
    ]
    tocli = "".join(f"<li><b>{pg}</b><span>{esc(t)}</span></li>" for pg, t in toc)

    # Page 2: Editor + Contents
    ed_meta = norm_photo(ph["editor"])
    ed_u = take(ed_meta, 1400, f"From the editor · {d['editor'].get('caption', title)}", vignette=.08)
    ed_body = "".join(
        f"<p>{magpages.dropcap(x) if i == 0 else esc(x)}</p>"
        for i, x in enumerate(d["editor"]["paragraphs"])
    )
    ed_cap = d["editor"].get("caption", title).rstrip(". ")
    ed_fig = (
        f'<figure class="cedimg"><img src="{ed_u}"><figcaption>{esc(ed_cap)}. '
        f'{R.credit_line(ed_meta)}</figcaption></figure>' if ed_u else ""
    )
    p2 = (
        f'<section class="page cpage">{W.runhead(title, "From the editor")}'
        f'<p class="wkick">{esc(d["editor"]["kicker"])}</p>'
        f'<h2 class="wh">{esc(d["editor"]["heading"])}</h2>'
        f'<div class="wed"><div class="l">{ed_body}{ed_fig}</div>'
        f'<div class="r"><p class="wkick">Inside this issue</p><ol class="ctoc">{tocli}</ol></div></div>'
        f'{foot(title, "2")}</section>'
    )

    # Page 3: In numbers & science
    stats_html = "".join(f'<div><b>{esc(s["value"])}</b><span>{esc(s["label"])}</span></div>' for s in d["stats"][:6])
    segs = d["bar_segments"]
    tot_count = sum(s.get("count", 0) for s in segs) or len(items)
    bar_html = ""
    leg_html = ""
    for idx, s in enumerate(segs):
        cnt = s.get("count", 0)
        pct = 100.0 * cnt / tot_count if tot_count else 0
        narrow_style = ";padding-left:0;justify-content:center" if pct < 20 else ""
        bar_html += f'<div style="width:{pct:.1f}%;background:{s["bg"]};color:{s["fg"]}{narrow_style}">{esc(s["label"])}</div>'
        leg_html += f'<span><i style="background:{s["bg"]}"></i>{esc(s["legend"])} ({cnt})</span>'
    exp_html = "".join(
        f'<div class="gcard"><h5>{esc(e["title"])}</h5><p>{esc(e["text"])}</p></div>'
        for e in d["explainers"][:4]
    )
    p3 = (
        f'<section class="page cpage">{W.runhead(title, d.get("stats_toc", "In numbers & science"))}'
        f'<h2 class="wh">{esc(d["stats_heading"])}</h2>'
        f'<div class="cstats">{stats_html}</div>'
        f'<p class="wkick">{esc(d["bar_kicker"])}</p>'
        f'<div class="ckbar">{bar_html}</div>'
        f'<div class="ckleg">{leg_html}</div>'
        f'<p class="wkick">{esc(d["explainer_kicker"])}</p>'
        f'<div class="geogrid">{exp_html}</div>'
        f'<div class="meghbox"><h6>{esc(d["callout"]["title"])}</h6><p>{esc(d["callout"]["text"])}</p></div>'
        f'{foot(title, "3")}</section>'
    )

    # Page 4: Full Atlas
    atlas_cfg = d["atlas"]
    atlas_cols = atlas_cfg.get("columns", 2 if len(items) <= 16 else 4)
    akey_cls = "akey cols2" if atlas_cols <= 2 else "akey"
    leg_atlas = "".join(
        f'<span><i style="background:{col}"></i>{esc(lbl)}</span>'
        for _, (lbl, col, _) in kinds.items()
    )
    key_html = "".join(f'<div><b>{it["num"]}</b><span>{esc(it["name"])}</span></div>' for it in items)
    p4 = (
        f'<section class="page cpage">{W.runhead(title, atlas_cfg["heading"])}'
        f'<h2 class="wh">{esc(atlas_cfg["heading"])}</h2>'
        f'<div class="atlas-map">{atlas_svg(items, kinds, atlas_cfg["bbox"], 184, 184, cid=f"{slug[:4]}at", max_z=atlas_cfg.get("max_z", 5), r=2.3, fs=2.0)}</div>'
        f'<div class="atlas-leg">{leg_atlas}</div>'
        f'<div class="{akey_cls}">{key_html}</div>'
        f'{foot(title, "4")}</section>'
    )

    # Pages 5–8: 4 Chapter Spreads
    ch_pages = []
    for idx, ch in enumerate(chapters):
        pg = 5 + idx
        cs = [it for it in items if it["chapter"] == ch["key"]]
        figs = []
        for raw_p in ph["chapters"].get(ch["key"]) or []:
            pm = norm_photo(raw_p)
            u = take(pm, 1100, ch["title"], vignette=.06)
            if u:
                cap = clean_caption(pm["title"], ch["title"])
                if len(cap) > 28:
                    cap = cap[:27].rstrip(" .,-") + "…"
                cred = re.sub(r"<[^>]+>", "", R.credit_line(pm)).replace("Photo: ", "").strip()
                if len(cred) > 44:
                    cred = cred[:43].rstrip(" .,-·") + "…"
                figs.append(f'<figure><img src="{u}"><figcaption>{esc(cap)} · {esc(cred)}</figcaption></figure>')
        grid_cls = "cgrid2 roomy" if len(cs) <= 4 else "cgrid2"
        cards = "".join(
            f'<div class="ccard"><div class="cn">{it["num"]}</div><div class="cb">'
            f'<h4>{esc(it["name"])}</h4>'
            f'<div class="cmeta">{kind_chip(kinds, it["kind"])}{esc(it["region"])} · {esc(it["metric"])}</div>'
            f'<p>{esc(it["note"])}</p>'
            f'<div class="cm">{esc(it.get("foot_lbl", "Best"))}: {esc(it["best"])} · {esc(it["access"])}</div>'
            f'</div></div>'
            for it in cs
        )
        ch_pages.append(
            f'<section class="page cpage">{W.runhead(title, ch["title"])}'
            f'<p class="wkick">{esc(ch["kicker"])}</p>'
            f'<h2 class="wh" style="font-size:29pt">{esc(ch["title"])}</h2>'
            f'<p class="wdek" style="margin-bottom:3mm;font-size:10.5pt">{esc(ch["dek"])}</p>'
            f'<div class="ctop-strip"><div class="m">{atlas_svg(cs, kinds, ch["bbox"], 84, 74, cid=f"{slug[:3]}c{pg}", max_z=ch.get("max_z", 7), r=2.4, fs=2.1, subset=True)}</div>'
            f'<div class="ph">{"".join(figs)}</div></div>'
            f'<div class="{grid_cls}">{cards}</div>'
            f'{foot(title, str(pg))}</section>'
        )

    # Pages 9–16: 8 Full-Bleed Dark-Room Hero Plates
    h_pages = []
    for i, h in enumerate(hero_list):
        it = by_slug[h["slug"]]
        pm = norm_photo(h["photo"])
        pg = 9 + i
        u = take(pm, 1900, it["name"], vignette=.10, fade_bottom=.68)
        h_pt = magpages.fit_pt(it["name"].upper(), 182, 46, "anton", lines=1)
        vals = (
            it["region"],
            kinds[it["kind"]][0],
            it["metric"],
            it["ele"],
            it["best"],
            it["access"],
        )
        dl = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in zip(hero_labels, vals))
        h_pages.append(
            f'<section class="page wbig">' + (f'<img class="hero" src="{u}">' if u else "")
            + f'<div class="num">{it["num"]:02d}</div>'
            + f'<p class="cap">{R.credit_line(pm)}</p>'
            + f'<div class="txt"><h2 style="font-size:{h_pt:.0f}pt">{esc(it["name"])}</h2>'
            f'<p class="sci">{esc(it["tag"])} · {esc(it["region"])}</p>'
            f'<div class="cols"><p>{esc(it["note"])}</p><dl>{dl}</dl></div></div>'
            f'<div class="ft"><span>Bro Knows A Trail · {esc(title)}</span><span>{pg}</span></div></section>'
        )

    # Page 17: Bonus Obsidian Spread
    bonus = d["bonus"]
    b_cards = ""
    for b in bonus["cards"]:
        pm = norm_photo(b["photo"])
        u = take(pm, 900, f'{bonus["heading"]} · {b["name"]}', vignette=.08)
        img_html = f'<img src="{u}">' if u else '<div style="height:48mm;background:#2f2723"></div>'
        sub_html = f'<i>{esc(b["sub"])}</i>' if b.get("sub") else ""
        b_cards += (
            f'<div class="bcard">{img_html}<div class="bx">'
            f'<b>{esc(b["name"])}</b>{sub_html}'
            f'<p>{esc(b["text"])}</p>'
            f'<div class="bc">{R.credit_line(pm) if pm else ""}</div>'
            f'</div></div>'
        )
    p17 = (
        f'<section class="page cdark">{W.runhead(title, bonus["heading"])}'
        f'<p class="wkick">{esc(bonus["kicker"])}</p>'
        f'<h2 class="wh">{esc(bonus["heading"])}</h2>'
        f'<p class="wdek">{esc(bonus["dek"])}</p>'
        f'<div class="bgrid">{b_cards}</div>'
        f'<div class="fishbox"><h5>{esc(bonus["box_title"])}</h5><p>{esc(bonus["box_text"])}</p></div>'
        f'{foot(title, "17")}</section>'
    )

    # Page 18: Checklist
    chk = d["checklist"]
    chk_cols = chk.get("columns", ["Site", "Region", "Type", "Scale", "Best"])
    crows = "".join(
        f'<tr><td class="box">☐</td><td class="n">{it["num"]}</td><td><b>{esc(it["name"])}</b></td>'
        f'<td>{esc(it["region"])}</td><td>{kind_chip(kinds, it["kind"])}</td><td class="m">{esc(it["metric"])}</td>'
        f'<td class="m">{esc(it["best"])}</td></tr>'
        for it in items
    )
    chk_cls = "cchk roomy" if len(items) <= 18 else "cchk"
    thead = "".join(f"<th>{esc(c)}</th>" for c in chk_cols)
    p18 = (
        f'<section class="page cpage">{W.runhead(title, "The checklist")}'
        f'<h2 class="wh">{esc(chk["heading"])}</h2>'
        f'<p class="wdek" style="margin-bottom:3mm">{esc(chk["dek"])}</p>'
        f'<table class="{chk_cls}"><thead><tr><th></th><th></th>{thead}</tr></thead>'
        f'<tbody>{crows}</tbody></table>'
        f'{foot(title, "18")}</section>'
    )

    # Page 19: Before you go
    saf = d["safety"]
    rl = "".join(f"<div><h5>{esc(r['title'])}</h5>{esc(r['text'])}</div>" for r in saf["rules"][:6])
    sos_parts = []
    for s in saf["sos"][:3]:
        st = ' style="font-size:16pt"' if len(s["big"]) > 10 else ""
        sos_parts.append(f'<div><b{st}>{esc(s["big"])}</b><span>{esc(s["sub"])}</span></div>')
    sos = "".join(sos_parts)
    p19 = (
        f'<section class="page cpage">{W.runhead(title, saf["heading"])}'
        f'<h2 class="wh">{esc(saf["heading"])}</h2>'
        f'<p class="wdek">{esc(saf["dek"])}</p>'
        f'<div class="wrules">{rl}</div>'
        f'<div class="wsos">{sos}</div>'
        f'{foot(title, "19")}</section>'
    )

    # Pick back cover BEFORE credits so it is included on Page 20
    back_meta = norm_photo(ph["back"])
    back_u = take(back_meta, 1800, f"Back cover · {title}", vignette=.10)

    # Page 20: Credits
    p20 = (
        f'<section class="flow wcred">{W.runhead(title, "Credits")}'
        f'<h2 class="wh">Credits</h2>{cr.html()}'
        f'<h3>Data &amp; cartography</h3>'
        f'<p>{esc(d.get("credits_note", ""))}</p>'
        f'</section>'
    )

    # Page 21: Back Cover
    back = (
        f'<section class="page wback">'
        + (f'<img class="bg" src="{back_u}">' if back_u else "")
        + '<div class="wash"></div>'
        f'<h2>Explore more<br>on the map.</h2>'
        f'<p class="s">{esc(d.get("back_blurb", "Find trails, parks and field guides on the live map. Free, no sign-up."))}</p>'
        f'<div class="q">{R.qr(SITE_URL, 30)}{esc(SITE_URL.replace("https://", ""))}</div>'
        f'<p class="cr">{R.credit_line(back_meta) if back_meta else ""}</p>'
        f'<div class="ft"><span>Bro Knows A Trail · {esc(title)}</span><span>{esc(R.EDITION)}</span></div>'
        f'</section>'
    )

    css = (
        (W.CSS + CSS)
        .replace("APPDIR", R.HERE)
        .replace("PAPERURI", R.film.paper_uri(R.CACHE))
        .replace("ACCENT1", accent1)
        .replace("ACCENT2", accent2)
        .replace("COVER_H1_PT", f"{cover_h1_pt}pt")
        .replace("COVER_OBJ_POS", cover_obj_pos)
        .replace("ATLAS_COLS", str(atlas_cols))
    )
    html = R.page_doc(
        f"{title} · Special edition",
        p1 + p2 + p3 + p4 + "".join(ch_pages) + "".join(h_pages) + p17 + p18 + p19 + p20 + back,
        magpages.CSS3 + css + wildcover.CSS + onecover.CSS,
    )
    return R.to_pdf(html)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -I /app/specials.py <slug> > <slug>.pdf")
    sys.stdout.buffer.write(build(sys.argv[1]))
