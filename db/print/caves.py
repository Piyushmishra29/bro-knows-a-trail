"""Special Collector's Edition: Caves of India (#114 special).
NatGeo-inspired dark-room monograph covering 32 landmark karst, rock-cut, prehistoric, and glacial caves,
plus a Life in the Dark cave-bats & blind-cavefish spread drawn from Postgres.

    python -I /app/caves.py india > caves-india.pdf
"""
import json, os, re, sys

import numpy as np

sys.path.insert(0, "/app")
import render as R
import magpages
import wild as W
from maps import View, esc, INK, MUSTARD
import maps

DATA_PATH = os.path.join(R.HERE, "data", "caves_india.json")
CREAM = R.CREAM
SITE_URL = R.SITE

KIND_META = {
    "karst":   ("Natural karst", "#F2A91E", "#1E1816"),
    "rockcut": ("Rock-cut",      "#B3242B", "#F4ECD8"),
    "ancient": ("Prehistoric",   "#2C6E7F", "#F4ECD8"),
    "glacial": ("Glacial / ice", "#4A7C9B", "#F4ECD8"),
}

CHAPTERS = [
    {
        "key": "ne_karst",
        "title": "Northeast & island karst",
        "kicker": "Chapter 01 · Meghalaya & Andamans",
        "dek": "Limestone and sandstone giants beneath the wettest plateau on Earth, plus Baratang's tidal mangrove caves.",
        "bbox": [89.4, 11.4, 93.8, 26.2],
        "max_z": 7,
    },
    {
        "key": "pen_karst",
        "title": "Peninsular, coast & ice caves",
        "kicker": "Chapter 02 · Deccan, Diu & Himalaya",
        "dek": "From Andhra's subterranean rivers and Bastar's blind cavefish to Diu's sandstone arches and the snout of Gangotri.",
        "bbox": [69.5, 13.6, 84.5, 32.0],
        "max_z": 7,
    },
    {
        "key": "sahyadri",
        "title": "Sahyadri basalt monasteries",
        "kicker": "Chapter 03 · Maharashtra",
        "dek": "Two thousand years of Buddhist, Hindu and Jain sanctuaries chiselled straight into volcanic Deccan Trap cliffs.",
        "bbox": [72.4, 17.8, 76.2, 21.0],
        "max_z": 9,
    },
    {
        "key": "mauryan_ancient",
        "title": "Mauryan, prehistoric & Ladakh",
        "kicker": "Chapter 04 · Bihar to Wayanad & Indus",
        "dek": "Mirror-polished granite, 30,000-year-old quartzite rock art, Chalukyan cliff shrines and painted Ladakh caves.",
        "bbox": [74.0, 10.6, 87.2, 35.4],
        "max_z": 6,
    },
]

CSS = """
.cpage{background:url(PAPERURI) #EFE6D2;background-size:120mm;padding:12mm 13mm 0}
.cdark{background:#171311;color:#F4ECD8;padding:12mm 13mm 0}
.cdark .wrun{color:#b8aa92;border-bottom-color:#4a3f37}
.cdark .wh{color:#F4ECD8}
.cdark .wdek{color:#cfc2aa}
.cdark .wfoot{color:#9a8d78}
.cdark .wkick{color:#F2A91E}
/* Cover: vertical obsidian spine + full-bleed cavern */
.ccover{background:#14110F}
.ccover .spine{position:absolute;left:0;top:0;bottom:0;width:38mm;background:#14110F;border-right:.85mm solid #F2A91E;box-sizing:border-box}
.ccover .spine .no{position:absolute;left:0;right:0;top:12mm;text-align:center;font:800 6.8pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#F2A91E}
.ccover .spine .vwrap{position:absolute;left:50%;top:50%;width:160mm;height:26mm;margin-left:-80mm;margin-top:-13mm;transform:rotate(-90deg);display:flex;align-items:center;justify-content:center}
.ccover .spine .vwrap h1{font:400 48pt/1 Anton!important;text-transform:uppercase;letter-spacing:.025em;color:#F4ECD8;margin:0;white-space:nowrap}
.ccover .spine .vwrap h1 em{color:#F2A91E;font-style:normal}
.ccover .spine .bot{position:absolute;left:4mm;right:4mm;bottom:11mm;border-top:.3mm solid rgba(242,169,30,.65);padding-top:2.2mm;text-align:center;font:700 5pt/1.45 Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#CFC2AA}
.ccover .cav{position:absolute;left:38mm;right:0;top:0;bottom:0;overflow:hidden;background:#171311}
.ccover .cav img.hero-cav{width:100%;height:100%;object-fit:cover;display:block}
.ccover .cav .logo{position:absolute;right:10mm;top:11mm;height:5.4mm;width:auto}
.ccover .cav .tag{position:absolute;left:10mm;right:10mm;bottom:10mm;border-top:.25mm solid rgba(244,236,216,.7);padding-top:1.8mm;display:flex;justify-content:space-between;align-items:baseline;font:700 5.4pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#F4ECD8}
.ccover .cav .tag em{font:italic 9.5pt DMSerifI;text-transform:none;letter-spacing:.01em;color:#F2A91E}
.ccover .cav .cr{position:absolute;right:10mm;bottom:16mm;font-size:4.9pt;color:#E6DCC2;background:rgba(20,17,15,.55);padding:.7mm 1.8mm;margin:0}
/* Editor */
.cedimg{margin:4mm 0 0}
.cedimg img{width:100%;height:112mm;object-fit:cover;display:block}
.cedimg figcaption{font-size:5.8pt;color:#6a5b4a;margin-top:1.2mm}
.ctoc{list-style:none;margin:0;padding:0;border-top:.3mm solid #241C1A}
.ctoc li{display:flex;justify-content:space-between;border-bottom:.18mm solid #cbbf9f;padding:1.45mm 0;font:600 8.1pt Archivo}
.ctoc li b{font:400 10.5pt Anton;color:#B3242B;width:8mm}
.ctoc li span{flex:1}
/* Numbers & geology */
.cstats{display:grid;grid-template-columns:repeat(3,1fr);gap:4mm 5mm;margin-bottom:5mm}
.cstats div{border-top:.65mm solid #241C1A;padding-top:2mm}
.cstats b{display:block;font:400 32pt/.95 Anton;color:#241C1A}
.cstats span{display:block;font:700 5.8pt Montserrat;letter-spacing:.18em;text-transform:uppercase;color:#6a5b4a;margin-top:1mm}
.ckbar{display:flex;height:10mm;margin:1.5mm 0 2mm}
.ckbar div{display:flex;align-items:center;padding-left:2.4mm;font:800 6pt Montserrat;letter-spacing:.16em;text-transform:uppercase;white-space:nowrap}
.ckleg{display:flex;gap:5mm;font:700 6pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#4a3f37;margin-bottom:6mm}
.ckleg i{display:inline-block;width:2.8mm;height:2.8mm;margin-right:1.4mm;vertical-align:-.4mm}
.geogrid{display:grid;grid-template-columns:1fr 1fr;gap:4mm 6mm;margin-top:2mm}
.gcard{border-top:.55mm solid #241C1A;padding-top:2mm;background:rgba(244,236,216,.55);padding:3mm}
.gcard h5{font:400 14pt Anton;text-transform:uppercase;margin:0 0 1mm;color:#241C1A}
.gcard p{margin:0;font-size:8.6pt;line-height:1.42;color:#3a2f28}
.meghbox{margin-top:6mm;background:#171311;color:#F4ECD8;padding:4.5mm 5.5mm;border-left:1.6mm solid #F2A91E}
.meghbox h6{margin:0 0 1mm;font:800 6.2pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:#F2A91E}
.meghbox p{margin:0;font:italic 10.6pt/1.38 DMSerifI;color:#EFE6D2}
/* Atlas */
.atlas-leg{display:flex;gap:6mm;margin:2.5mm 0 3mm;font:700 6.2pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#4a3f37}
.atlas-leg i{display:inline-block;width:3mm;height:3mm;border-radius:50%;margin-right:1.4mm;vertical-align:-.5mm}
.akey{columns:4;column-gap:4.5mm;font-size:6.3pt;line-height:1.35;margin-top:1mm}
.akey div{break-inside:avoid;border-bottom:.12mm solid #d0c4aa;padding:.55mm 0;display:flex;gap:1.2mm}
.akey b{font:400 8.2pt Anton;width:4.6mm;flex:none;color:#241C1A}
.akey span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* Chapter pages */
.ctop-strip{display:flex;gap:4.5mm;margin-bottom:3.5mm;height:74mm}
.ctop-strip .m{width:84mm;flex:none}
.ctop-strip .ph{flex:1;min-width:0;display:flex;flex-direction:column;gap:2.5mm}
.ctop-strip .ph figure{margin:0;flex:1;min-height:0;overflow:hidden}
.ctop-strip .ph img{width:100%;height:31.5mm;object-fit:cover;display:block}
.ctop-strip .ph figcaption{font-size:5.1pt;color:#6a5b4a;margin-top:.5mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cgrid2{display:grid;grid-template-columns:1fr 1fr;gap:2.8mm 5mm}
.ccard{border-top:.45mm solid #241C1A;padding-top:1.5mm;display:flex;gap:2.2mm;break-inside:avoid;min-width:0}
.ccard .cn{font:400 13pt/1 Anton;width:6.6mm;flex:none;color:#241C1A;padding-top:.3mm}
.ccard .cb{flex:1;min-width:0}
.ccard h4{font:400 11pt/1.02 Anton;text-transform:uppercase;margin:0 0 .6mm;color:#241C1A}
.ccard .cmeta{font:700 5.3pt Montserrat;letter-spacing:.11em;text-transform:uppercase;color:#5a4c3e;margin-bottom:.7mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ccard p{margin:0;font-size:7.35pt;line-height:1.33;color:#2f2622}
.ccard .cm{font:700 5.4pt Montserrat;letter-spacing:.1em;text-transform:uppercase;color:#7A6A58;margin-top:.7mm}
.kchip{display:inline-block;font:800 5pt Montserrat;letter-spacing:.1em;padding:.35mm 1.1mm;border-radius:.5mm;text-transform:uppercase;margin-right:1mm;vertical-align:.2mm}
/* Hero plates */
.wbig .cap{position:absolute;right:14mm;top:12.5mm;margin:0;font-size:5.2pt;color:#E6DCC2;background:rgba(23,19,17,.62);padding:.8mm 1.8mm}
.wbig .txt{top:194mm}
.wbig h2{line-height:.95;margin:0 0 1mm;white-space:nowrap}
.wbig .sci{margin:0 0 4mm}
.wbig .cols{gap:10mm;align-items:start}
.wbig .cols p{flex:1.2;font-size:10.6pt;line-height:1.48}
.wbig dl{flex:1.15;display:grid;grid-template-columns:1fr 1.25fr;gap:2.4mm 5mm;margin:0}
.wbig dl div{min-width:0}
.wbig dt{margin-top:0}
.wbig dd{margin-top:.3mm;white-space:nowrap}
/* Life in the dark (bats) */
.bgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:4.5mm 4.5mm;margin-top:3mm}
.bcard{background:#221C19;border-top:.55mm solid #F2A91E;overflow:hidden}
.bcard img{width:100%;height:48mm;object-fit:cover;display:block;background:#2f2723}
.bcard .bx{padding:2.2mm 2.6mm 2.4mm}
.bcard b{display:block;font:400 12pt/1.05 Anton;text-transform:uppercase;color:#F4ECD8}
.bcard i{display:block;font:italic 8pt DMSerifI;color:#D6C7AE;margin:.5mm 0 1.2mm}
.bcard p{margin:0;font-size:6.8pt;line-height:1.35;color:#bfb29d}
.bcard .bc{font-size:4.9pt;color:#8e806b;margin-top:1.2mm;line-height:1.2}
.fishbox{margin-top:6mm;background:#221C19;border:.35mm solid #4a3f37;border-left:1.6mm solid #2C6E7F;padding:4mm 5mm}
.fishbox h5{margin:0 0 1.2mm;font:800 6.2pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#F2A91E}
.fishbox p{margin:0;font-size:8.6pt;line-height:1.45;color:#E6DCC2}
/* Checklist */
table.cchk{width:100%;border-collapse:collapse;font-size:6.75pt}
table.cchk th{font:700 5.4pt Montserrat;letter-spacing:.15em;text-transform:uppercase;color:#6a5b4a;text-align:left;border-bottom:.35mm solid #241C1A;padding:.9mm 1mm}
table.cchk td{border-bottom:.14mm solid #d2c6ad;padding:1.15mm 1mm;vertical-align:middle}
table.cchk td.box{width:4.5mm;color:#7A6A58}
table.cchk td.n{font:400 9pt Anton;color:#B3242B;width:6mm}
table.cchk td.m{white-space:nowrap}
"""


def load_data():
    return json.load(open(DATA_PATH))


def clean_caption(title, fallback):
    t = R.tidy_title(title)
    t = "".join(ch for ch in t if ord(ch) < 0x250)
    t = re.sub(r"\s*[-–—:,;|]+\s*", " ", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" .,-_()")
    return t if len(re.findall(r"[A-Za-z]", t)) >= 4 else fallback


def kind_chip(k):
    label, bg, fg = KIND_META.get(k, KIND_META["karst"])
    return f'<span class="kchip" style="background:{bg};color:{fg}">{esc(label)}</span>'


def atlas_svg(caves, bbox, w, h, cid="cat", max_z=5, r=2.0, fs=2.0, subset=False):
    view = View(bbox, w, h, pad=0.04)
    lay = ""
    for c in caves:
        x, y = view.pt(c["lon"], c["lat"])
        if not (-2 <= x <= w + 2 and -2 <= y <= h + 2):
            continue
        col = KIND_META.get(c["kind"], KIND_META["karst"])[1]
        lay += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{col}" stroke="#171311" stroke-width=".35"/>'
        tc = "#171311" if c["kind"] == "karst" else "#F4ECD8"
        lay += f'<text x="{x:.2f}" y="{y + fs * .36:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="{fs}" fill="{tc}">{c["num"]}</text>'
    return maps.map_svg(view, px_per_mm=5 if subset else 4, exag=2.4, contours=False, parks=[], layers=lay, cid=cid, max_z=max_z)


def foot(n):
    return f'<div class="wfoot"><span>Bro Knows A Trail · Caves of India</span><span>{n}</span></div>'


def build_india():
    d = load_data()
    caves = d["caves"]
    ph = d["photos"]
    bats = d["bats"]
    by_slug = {c["slug"]: c for c in caves}
    cr = R.Credits()
    used = set()

    def take(p, px=1600, where="", **kw):
        if not p or not p.get("thumb") or p["thumb"] in used:
            return None
        u = R.photo_uri(p["thumb"], px, **kw)
        if u:
            used.add(p["thumb"])
            cr.add(p, where)
        return u

    def take_inat(url, meta, px=900, where=""):
        if not url or url in used:
            return None
        u = R.photo_uri(url, px, vignette=.08)
        if u:
            used.add(url)
            cr.add(meta, where)
        return u

    # Page 1: Cover (vertical obsidian spine + full-bleed Belum Caves)
    cov_u = take(ph["cover"], 2200, "Cover · Belum Caves", vignette=.06, fade_top=.24, fade_bottom=.42)
    # cover: the same full-bleed / framed family as the Wild India covers
    import wildcover
    p1 = wildcover.cover(R, {"pid": None, "issue": 1, "short": "Caves of India", "kind": "Special edition", "state": "Underground India",
                             "thumb": ph["cover"]["thumb"] if cov_u else None, "credit": R.credit_line(ph["cover"]) if cov_u else "",
                             "lines": [("32 caves", "karst, basalt, granite and ice", None), ("Belum", "the great cave of the Deccan plains", None),
                                       ("Ajanta", "and the rock-cut monasteries", None)],
                             "url": R.SITE + "/", "tag": "Collector's edition", "series": "Special edition", "foot": "Collector's edition",
                             "head": ("Into the", "DARK", "anton"), "family": "full"})
    import onecover
    if onecover.PHOTOS.get("caves-india"):  # the cover photo chosen by eye replaces the data's own
        cr.items[:] = [it for it in cr.items if not it[0].startswith("Cover")]
        ph = dict(ph); ph["cover"] = onecover.PHOTOS["caves-india"]; cov_u = True; cr.add(ph["cover"], "Cover · Borra Caves skylight")
    p1 = onecover.cover(R, "caves-india", {"thumb": ph["cover"]["thumb"] if cov_u else None, "credit": R.credit_line(ph["cover"]) if cov_u else "",
                                           "lines": [("32 caves", "karst, basalt, granite and ice"), ("Belum", "the great cave of the Deccan plains"),
                                                     ("Ajanta", "and the rock-cut monasteries")],
                                           "url": R.SITE + "/", "strap": "Special edition · No. 01", "region": "Underground India",
                                           "foot": "Collector's edition"})

    # Dynamic TOC (21 pages)
    toc = [
        (3, "In numbers & geology"),
        (4, "The underground atlas"),
        (5, "Northeast & island karst"),
        (6, "Peninsular, coast & ice caves"),
        (7, "Sahyadri basalt monasteries"),
        (8, "Mauryan, prehistoric & Ladakh"),
    ]
    hero_list = ph["heroes"]
    for i, h in enumerate(hero_list):
        toc.append((9 + i, by_slug[h["slug"]]["name"]))
    toc += [
        (17, "Life in the dark"),
        (18, "Every cave, to tick off"),
        (19, "Before you go underground"),
        (20, "Credits"),
    ]
    tocli = "".join(f"<li><b>{pg}</b><span>{esc(t)}</span></li>" for pg, t in toc)

    # Page 2: Editor + Contents
    ed_u = take(ph["editor"], 1400, "From the editor · Naida Caves", vignette=.08)
    ed_paras = [
        "Beneath India's monsoonal hills, volcanic cliffs and coral islands lies a second geography carved in stone, water and shadow. "
        "On the Shnongrim Ridge in Meghalaya, acidic rain has hollowed out more than 1,700 limestone and sandstone passages — including "
        "Krem Liat Prah, the longest cave in India, and Krem Mawmluh, whose stalagmite lent its name to Earth's current geological age.",
        "Across the Deccan, stonecutters reversed the process: rather than waiting for water, they drove chisels straight into basalt "
        "and granite, carving acoustic prayer halls at Karla and Bhaja, mirror-polished vaults at Barabar, and entire freestanding temples "
        "downward out of single cliffs at Ellora.",
        "This special edition maps thirty-two of India's most remarkable natural, rock-cut, prehistoric and glacial caves, pairs eight of "
        "them with full-bleed dark-room plates, and closes underground with the bats and blind cavefish that never see daylight.",
    ]
    ed_body = "".join(f"<p>{magpages.dropcap(x) if i == 0 else esc(x)}</p>" for i, x in enumerate(ed_paras))
    ed_fig = (
        f'<figure class="cedimg"><img src="{ed_u}"><figcaption>{esc(clean_caption(ph["editor"]["title"], "Naida Caves, Diu"))}. '
        f'{R.credit_line(ph["editor"])}</figcaption></figure>' if ed_u else ""
    )
    p2 = (
        f'<section class="page cpage">{W.runhead("Caves of India", "From the editor")}'
        f'<p class="wkick">Special edition · Underground India</p>'
        f'<h2 class="wh">Down into the dark</h2>'
        f'<div class="wed"><div class="l">{ed_body}{ed_fig}</div>'
        f'<div class="r"><p class="wkick">Inside this issue</p><ol class="ctoc">{tocli}</ol></div></div>'
        f'{foot("2")}</section>'
    )

    # Page 3: In numbers & geology
    n_karst = sum(1 for c in caves if c["kind"] == "karst")
    n_rock = sum(1 for c in caves if c["kind"] == "rockcut")
    n_other = len(caves) - n_karst - n_rock
    tot = len(caves)
    p3 = (
        f'<section class="page cpage">{W.runhead("Caves of India", "In numbers & geology")}'
        f'<h2 class="wh">Underground India, in numbers</h2>'
        f'<div class="cstats">'
        f'<div><b>31.0 km</b><span>longest cave · Krem Liat Prah</span></div>'
        f'<div><b>24.5 km</b><span>longest sandstone cave · Krem Puri</span></div>'
        f'<div><b>4,063 m</b><span>highest ice cave · Gomukh</span></div>'
        f'<div><b>30,000 BCE</b><span>oldest rock art · Bhimbetka</span></div>'
        f'<div><b>260 BCE</b><span>oldest rock-cut · Barabar</span></div>'
        f'<div><b>1,700+</b><span>mapped caves in Meghalaya</span></div>'
        f'</div>'
        f'<p class="wkick">The 32 caves in this issue, by origin</p>'
        f'<div class="ckbar">'
        f'<div style="width:{100 * n_karst / tot:.1f}%;background:#F2A91E;color:#171311">{n_karst} karst</div>'
        f'<div style="width:{100 * n_rock / tot:.1f}%;background:#B3242B;color:#F4ECD8">{n_rock} rock-cut</div>'
        f'<div style="width:{100 * n_other / tot:.1f}%;background:#2C6E7F;color:#F4ECD8;padding-left:0;justify-content:center">{n_other} other</div>'
        f'</div>'
        f'<div class="ckleg">'
        f'<span><i style="background:#F2A91E"></i>Natural karst ({n_karst})</span>'
        f'<span><i style="background:#B3242B"></i>Rock-cut architecture ({n_rock})</span>'
        f'<span><i style="background:#2C6E7F"></i>Prehistoric &amp; glacial ({n_other})</span>'
        f'</div>'
        f'<p class="wkick">How India\'s caves formed</p>'
        f'<div class="geogrid">'
        f'<div class="gcard"><h5>01 · Solutional karst</h5><p>Slightly acidic rainwater seeps through fractures in limestone and dolomite, slowly dissolving rock into river tunnels, chambers and dripstone formations across Meghalaya, Andhra Pradesh, Bastar and the Andamans.</p></div>'
        f'<div class="gcard"><h5>02 · Basalt &amp; granite excavation</h5><p>Between the 3rd century BCE and the 10th century CE, artisans carved monasteries and temples into solid Deccan Trap basalt (Ajanta, Ellora, Karla) and granite domes (Barabar), working top-down with no mortar.</p></div>'
        f'<div class="gcard"><h5>03 · Sandstone &amp; tectonic clefts</h5><p>Weathering, ancient quarrying and fault-line splitting produced sandstone labyrinths (Naida, Krem Puri), shelter overhangs (Bhimbetka) and towering split-granite clefts like Edakkal in Wayanad.</p></div>'
        f'<div class="gcard"><h5>04 · Glacial ice &amp; alpine alcoves</h5><p>Meltwater rushing beneath Himalayan glaciers carves shifting blue-ice snouts such as Gomukh at 4,063 metres, while freeze-thaw drips build seasonal ice stalagmites in high karst alcoves like Amarnath.</p></div>'
        f'</div>'
        f'<div class="meghbox"><h6>The Meghalayan Age</h6>'
        f'<p>In 2018, geologists formally named the Earth\'s current geological stage — beginning 4,200 years ago — after a stalagmite taken from Krem Mawmluh cave in Meghalaya, which preserved a sharp global drought signal in its calcite rings.</p></div>'
        f'{foot("3")}</section>'
    )

    # Page 4: India Underground Atlas
    key_html = "".join(f'<div><b>{c["num"]}</b><span>{esc(c["name"])}</span></div>' for c in caves)
    p4 = (
        f'<section class="page cpage">{W.runhead("Caves of India", "The underground atlas")}'
        f'<h2 class="wh">The underground atlas</h2>'
        f'<div class="atlas-map">{atlas_svg(caves, [68.0, 7.6, 97.4, 35.6], 184, 184, cid="catlas", max_z=5, r=2.3, fs=2.0)}</div>'
        f'<div class="atlas-leg">'
        f'<span><i style="background:#F2A91E"></i>Natural karst</span>'
        f'<span><i style="background:#B3242B"></i>Rock-cut</span>'
        f'<span><i style="background:#2C6E7F"></i>Prehistoric &amp; glacial</span>'
        f'</div>'
        f'<div class="akey">{key_html}</div>'
        f'{foot("4")}</section>'
    )

    # Pages 5–8: 4 Regional Chapter Spreads
    ch_pages = []
    for idx, ch in enumerate(CHAPTERS):
        pg = 5 + idx
        cs = [c for c in caves if c["chapter"] == ch["key"]]
        figs = []
        for p in ph["chapters"].get(ch["key"]) or []:
            u = take(p, 1100, f"{ch['title']}", vignette=.06)
            if u:
                cap = clean_caption(p["title"], ch["title"])
                figs.append(f'<figure><img src="{u}"><figcaption>{esc(cap)} · {R.credit_line(p)}</figcaption></figure>')
        cards = "".join(
            f'<div class="ccard"><div class="cn">{c["num"]}</div><div class="cb">'
            f'<h4>{esc(c["name"])}</h4>'
            f'<div class="cmeta">{kind_chip(c["kind"])}{esc(c["state"])} · {esc(c["metric"])}</div>'
            f'<p>{esc(c["note"])}</p>'
            f'<div class="cm">Best: {esc(c["best"])} · {esc(c["access"])}</div>'
            f'</div></div>'
            for c in cs
        )
        ch_pages.append(
            f'<section class="page cpage">{W.runhead("Caves of India", ch["title"])}'
            f'<p class="wkick">{esc(ch["kicker"])}</p>'
            f'<h2 class="wh" style="font-size:29pt">{esc(ch["title"])}</h2>'
            f'<p class="wdek" style="margin-bottom:3mm;font-size:10.5pt">{esc(ch["dek"])}</p>'
            f'<div class="ctop-strip"><div class="m">{atlas_svg(cs, ch["bbox"], 84, 74, cid=f"ch{pg}", max_z=ch["max_z"], r=2.4, fs=2.1, subset=True)}</div>'
            f'<div class="ph">{"".join(figs)}</div></div>'
            f'<div class="cgrid2">{cards}</div>'
            f'{foot(str(pg))}</section>'
        )

    # Pages 9–16: 8 Full-Bleed Dark-Room Hero Plates
    h_pages = []
    for i, h in enumerate(hero_list):
        c = by_slug[h["slug"]]
        p = h["photo"]
        pg = 9 + i
        u = take(p, 1900, c["name"], vignette=.10, fade_bottom=.68)
        h_pt = magpages.fit_pt(c["name"].upper(), 182, 46, "anton", lines=1)
        dl = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in (
            ("State", c["state"]),
            ("Origin", KIND_META[c["kind"]][0]),
            ("Scale / era", c["metric"]),
            ("Elevation", c["ele"]),
            ("Best months", c["best"]),
            ("Access", c["access"]),
        ))
        h_pages.append(
            f'<section class="page wbig">' + (f'<img class="hero" src="{u}">' if u else "")
            + f'<div class="num">{c["num"]:02d}</div>'
            + f'<p class="cap">{R.credit_line(p)}</p>'
            + f'<div class="txt"><h2 style="font-size:{h_pt:.0f}pt">{esc(c["name"])}</h2>'
            f'<p class="sci">{esc(c["tag"])} · {esc(c["state"])}</p>'
            f'<div class="cols"><p>{esc(c["note"])}</p><dl>{dl}</dl></div></div>'
            f'<div class="ft"><span>Bro Knows A Trail · Caves of India</span><span>{pg}</span></div></section>'
        )

    # Page 17: Life in the Dark (Cave bats & blind cavefish)
    bat_cards = ""
    for b in bats:
        meta = {
            "thumb": b["photo"], "title": f'{b["name"]} ({b["sci"]})',
            "author": b["author"], "license": b["license"], "source": "iNaturalist", "page": b["page"],
        }
        u = take_inat(b["photo"], meta, px=900, where=f'Life in the dark · {b["name"]}')
        mass = f'{b["mass_g"]} g' if b.get("mass_g") else "—"
        img_html = f'<img src="{u}">' if u else '<div style="height:48mm;background:#2f2723"></div>'
        bat_cards += (
            f'<div class="bcard">{img_html}<div class="bx">'
            f'<b>{esc(b["name"])}</b><i>{esc(b["sci"])}</i>'
            f'<p>{esc(b["diet"])} · ~{esc(mass)} · {b["obs"]:,} park records · IUCN {esc(b["iucn"])}</p>'
            f'<div class="bc">{esc(R.tidy_author(b["author"]))} · {esc(b["license"])} · iNaturalist</div>'
            f'</div></div>'
        )
    p17 = (
        f'<section class="page cdark">{W.runhead("Caves of India", "Life in the dark")}'
        f'<p class="wkick">Subterranean ecology</p>'
        f'<h2 class="wh">Life in the dark</h2>'
        f'<p class="wdek">India\'s caves shelter dozens of roosting bat species — vital pollinators and night-time insect predators — from Siju and Robber\'s Cave to the Sahyadri basalt halls.</p>'
        f'<div class="bgrid">{bat_cards}</div>'
        f'<div class="fishbox"><h5>Blind fish of the deep karst</h5>'
        f'<p>In total darkness beneath Meghalaya\'s Jaintia Hills swims <i>Neolissochilus pnar</i> — the largest known subterranean cavefish on Earth, '
        f'pale pink and completely eyeless, discovered over 400 metres inside limestone stream passages. Far south in Chhattisgarh\'s Kotumsar Cave, '
        f'the cave loach <i>Indoreonectes evezardi</i> has similarly lost pigment and sight to survive in nutrient-poor pools fed only by monsoon floods and bat guano.</p></div>'
        f'{foot("17")}</section>'
    )

    # Page 18: Checklist
    crows = "".join(
        f'<tr><td class="box">☐</td><td class="n">{c["num"]}</td><td><b>{esc(c["name"])}</b></td>'
        f'<td>{esc(c["state"])}</td><td>{kind_chip(c["kind"])}</td><td class="m">{esc(c["metric"])}</td>'
        f'<td class="m">{esc(c["best"])}</td></tr>'
        for c in caves
    )
    p18 = (
        f'<section class="page cpage">{W.runhead("Caves of India", "The checklist")}'
        f'<h2 class="wh">Every cave, to tick off</h2>'
        f'<p class="wdek" style="margin-bottom:3mm">All thirty-two caves in this special edition, numbered to match the atlas on page 4.</p>'
        f'<table class="cchk"><thead><tr><th></th><th></th><th>Cave</th><th>State</th><th>Origin</th><th>Scale / era</th><th>Best</th></tr></thead>'
        f'<tbody>{crows}</tbody></table>'
        f'{foot("18")}</section>'
    )

    # Page 19: Before you go underground
    rules = [
        ("Carry three lights", "For any unlit wild cave, carry a primary headlamp, a backup torch and spare batteries per person. Darkness underground is absolute."),
        ("Skip the monsoon", "Wild karst systems in Meghalaya, Bastar and Uttarakhand can flash-flood in minutes during heavy rain. Check the forecast and cave strictly in the dry season."),
        ("Do not touch formations", "Natural oils from bare fingers stop calcite stalactites and stalagmites from growing permanently. Keep hands off flowstone and cave walls."),
        ("Protect roosting bats", "Shining bright beams or shouting wakes sleeping colonies and drains critical energy reserves. Stay quiet, dim your lamp and keep moving."),
        ("Helmet and firm grip", "Limestone and basalt floors stay slick with mud and guano. Wear a sturdy helmet, closed shoes with deep tread and tell someone your return time."),
        ("Respect rock-cut heritage", "Never use flash photography on Ajanta's murals, never lean on carved pillars and follow ASI timings and guide rules at every protected site."),
    ]
    rl = "".join(f"<div><h5>{esc(h)}</h5>{esc(t)}</div>" for h, t in rules)
    p19 = (
        f'<section class="page cpage">{W.runhead("Caves of India", "Before you go underground")}'
        f'<h2 class="wh">Before you go underground</h2>'
        f'<p class="wdek">Caves preserve fragile geology, rare wildlife and thousands of years of human art. Leave nothing inside, take nothing out and never enter a wild cave alone.</p>'
        f'<div class="wrules">{rl}</div>'
        f'<div class="wsos"><div><b>112</b><span>All emergencies</span></div><div><b>108</b><span>Ambulance</span></div>'
        f'<div><b>ASI / Guide</b><span>Verify entry and cave closures locally</span></div></div>'
        f'{foot("19")}</section>'
    )

    # Pick back cover BEFORE credits so it is included!
    back_u = take(ph["back"], 1800, "Back cover · Bhimbetka Rock Shelters", vignette=.10)

    # Page 20: Credits
    p20 = (
        f'<section class="flow wcred">{W.runhead("Caves of India", "Credits")}'
        f'<h2 class="wh">Credits</h2>{cr.html()}'
        f'<h3>Data &amp; cartography</h3>'
        f'<p>Cave locations and traits compiled from OpenStreetMap © contributors (ODbL), Wikipedia (CC BY-SA), Meghalayan caving surveys and '
        f'Bro Knows A Trail records. Bat records and photographs: iNaturalist research-grade observations (credited above). '
        f'Shaded relief terrain: Mapzen terrain tiles on AWS Open Data (SRTM, GMTED). Titles set in Anton and DM Serif Display (SIL Open Font License).</p>'
        f'</section>'
    )

    # Page 21: Back Cover
    back = (
        f'<section class="page wback">'
        + (f'<img class="bg" src="{back_u}">' if back_u else "")
        + '<div class="wash"></div>'
        f'<h2>Explore more<br>on the map.</h2>'
        f'<p class="s">Find trails, caves, parks and field guides across India on the live map. Free, no sign-up.</p>'
        f'<div class="q">{R.qr(SITE_URL, 30)}{esc(SITE_URL.replace("https://", ""))}</div>'
        f'<p class="cr">{R.credit_line(ph["back"])}</p>'
        f'<div class="ft"><span>Bro Knows A Trail · Caves of India</span><span>{esc(R.EDITION)}</span></div>'
        f'</section>'
    )

    css = (W.CSS + CSS).replace("APPDIR", R.HERE).replace("PAPERURI", R.film.paper_uri(R.CACHE))
    html = R.page_doc(
        "Caves of India · Special edition",
        p1 + p2 + p3 + p4 + "".join(ch_pages) + "".join(h_pages) + p17 + p18 + p19 + p20 + back,
        magpages.CSS3 + css + wildcover.CSS + __import__('onecover').CSS,
    )
    return R.to_pdf(html)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] == "india":
        sys.stdout.buffer.write(build_india())
    else:
        raise SystemExit("Usage: python -I /app/caves.py india > caves-india.pdf")
