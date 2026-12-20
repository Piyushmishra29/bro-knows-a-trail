"""Extra magazine pages for the state guides (#114): contents, trail picker, skyline, season planner,
kit and safety, field notes and a tick-off list of every trail. Everything is drawn from the trail data;
copy is plain and short.
"""
import html, math
import maps

esc = html.escape
INK, CREAM, MUSTARD, TOMATO, FOREST, SLATE, PAPER = "#241C1A", "#F4ECD8", "#F2A91E", "#B3242B", "#3E4129", "#27708E", "#EFE6D2"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
GRADE_COL = {"easy": FOREST, "moderate": SLATE, "hard": TOMATO, "strenuous": TOMATO, "difficult": TOMATO}


def _grade(x):
    g = (x.get("difficulty") or "").lower()
    return next((k for k in GRADE_COL if k in g), "")


def contents_page(R, name, feats, thumbs, first_feat_page, extra):
    """thumbs: list of small image URIs (or None) in feature order. extra: [(page, title)] for the other sections."""
    cells = []
    for i, x in enumerate(feats, 1):
        t = thumbs[i - 1] if i - 1 < len(thumbs) else None
        img = f'<img src="{t}">' if t else f'<div class="noimg">{i:02d}</div>'
        cells.append(f'<div class="ct">{img}<div class="ctx"><span class="pg">{first_feat_page + i - 1}</span>'
                     f'<b>{esc(x["name"])}</b><span class="m">{R.fmt_km(x.get("km"))}'
                     f'{" · +" + R.fmt_m(x["gain"]) if x.get("gain") else ""}</span></div></div>')
    rest = "".join(f'<li><span>{p}</span>{esc(tt)}</li>' for p, tt in extra)
    return (f'<section class="page paper mag contents">{R.runhead(name, "contents")}'
            f'<h2 class="mh">Inside this issue</h2>'
            f'<div class="cgrid">{"".join(cells)}</div>'
            f'<ul class="crest">{rest}</ul></section>')


def picker_page(R, name, feats, lst, first_feat_page):
    """Distance against climb for every named trail, featured ones numbered; plus a skyline of high points."""
    W, H = 182, 118
    pts = [x for x in lst if x.get("km") and x.get("gain") is not None]
    if not pts:
        return ""
    kmax = max(x["km"] for x in pts) * 1.05
    gmax = max(max(x["gain"] for x in pts) * 1.08, 100)
    # log-ish x so short walks don't all pile up at zero
    fx = lambda k: 14 + (W - 18) * math.log1p(k) / math.log1p(kmax)
    fy = lambda g: H - 10 - (H - 16) * (g / gmax)
    grid = ""
    for k in (1, 2, 5, 10, 20, 50, 100, 200):
        if k <= kmax:
            x = fx(k)
            grid += (f'<line x1="{x:.1f}" y1="6" x2="{x:.1f}" y2="{H - 10}" stroke="{INK}" stroke-opacity=".15" stroke-width=".2"/>'
                     f'<text x="{x:.1f}" y="{H - 5}" text-anchor="middle" font-family="Montserrat" font-weight="700" font-size="2.6" fill="{INK}">{k} km</text>')
    step = 250 if gmax < 1500 else 500 if gmax < 4000 else 1000
    g = step
    while g < gmax:
        y = fy(g)
        grid += (f'<line x1="14" y1="{y:.1f}" x2="{W - 4}" y2="{y:.1f}" stroke="{INK}" stroke-opacity=".15" stroke-width=".2"/>'
                 f'<text x="12" y="{y + 1:.1f}" text-anchor="end" font-family="Montserrat" font-weight="700" font-size="2.6" fill="{INK}">+{g:,}</text>')
        g += step
    dots = "".join(f'<circle cx="{fx(x["km"]):.1f}" cy="{fy(x["gain"]):.1f}" r=".9" fill="{INK}" fill-opacity=".35"/>' for x in pts if x not in feats)
    for i, x in enumerate(feats, 1):
        if not (x.get("km") and x.get("gain") is not None):
            continue
        cx, cy = fx(x["km"]), fy(x["gain"])
        col = GRADE_COL.get(_grade(x), INK)
        dots += (f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3" fill="{col}" stroke="{CREAM}" stroke-width=".5"/>'
                 f'<text x="{cx:.1f}" y="{cy + 1:.1f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="2.8" fill="{CREAM}">{i}</text>')
    corners = (f'<text x="16" y="12" font-family="DMSerif" font-style="italic" font-size="5" fill="{TOMATO}">short and steep</text>'
               f'<text x="{W - 6}" y="12" text-anchor="end" font-family="DMSerif" font-style="italic" font-size="5" fill="{TOMATO}">long and steep</text>'
               f'<text x="16" y="{H - 13}" font-family="DMSerif" font-style="italic" font-size="5" fill="{FOREST}">short and gentle</text>'
               f'<text x="{W - 6}" y="{H - 13}" text-anchor="end" font-family="DMSerif" font-style="italic" font-size="5" fill="{FOREST}">long and gentle</text>')
    chart = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}">{grid}{corners}{dots}'
             f'<text x="{W - 4}" y="{H - 1}" text-anchor="end" font-family="Montserrat" font-weight="800" font-size="2.4" letter-spacing=".4" fill="{INK}">DISTANCE →</text>'
             f'<text x="2" y="4" font-family="Montserrat" font-weight="800" font-size="2.4" letter-spacing=".4" fill="{INK}">CLIMB ↑</text></svg>')
    # skyline: each featured trail's high point as a peak, left to right by height
    sk = sorted([(i, x) for i, x in enumerate(feats, 1) if x.get("max_ele")], key=lambda p: p[1]["max_ele"])
    sky = ""
    if sk:
        SW, SH = 182, 64
        emax = max(x["max_ele"] for _, x in sk) * 1.1
        n = len(sk); w = SW / n
        for j, (i, x) in enumerate(sk):
            cx = w * j + w / 2; top = SH - 12 - (SH - 22) * x["max_ele"] / emax
            col = [FOREST, SLATE, INK][j % 3]
            sky += (f'<path d="M{cx - w * .78:.1f},{SH - 12} L{cx:.1f},{top:.1f} L{cx + w * .78:.1f},{SH - 12} Z" fill="{col}" fill-opacity=".85" stroke="{PAPER}" stroke-width=".4"/>'
                    f'<path d="M{cx - w * .16:.1f},{top + (SH - 12 - top) * .2:.1f} L{cx:.1f},{top:.1f} L{cx + w * .16:.1f},{top + (SH - 12 - top) * .2:.1f} Z" fill="{CREAM}"/>'
                    f'<text x="{cx:.1f}" y="{top - 2:.1f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="2.6" fill="{INK}">{R.fmt_m(x["max_ele"])}</text>'
                    f'<text x="{cx:.1f}" y="{SH - 7}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="2.8" fill="{TOMATO}">{i}</text>')
        sky = (f'<h3 class="mh3">How high they go</h3><svg xmlns="http://www.w3.org/2000/svg" width="{SW}mm" height="{SH}mm" viewBox="0 0 {SW} {SH}">'
               f'<line x1="0" y1="{SH - 12}" x2="{SW}" y2="{SH - 12}" stroke="{INK}" stroke-width=".4"/>{sky}</svg>')
    key = "".join(f'<span><i style="background:{c}"></i>{k}</span>' for k, c in (("easy", FOREST), ("moderate", SLATE), ("hard", TOMATO)))
    return (f'<section class="page paper mag picker">{R.runhead(name, "pick your trail")}'
            f'<h2 class="mh">Pick your trail</h2><p class="lead">Every named trail in {esc(name)} by distance and climb. '
            f'The numbers are the {len(feats)} trails with their own page (p. {first_feat_page}–{first_feat_page + len(feats) - 1}).</p>'
            f'<div class="chart">{chart}</div><div class="gkey">{key}<span><i style="background:{INK};opacity:.35"></i>other trails</span></div>{sky}</section>')


def season_page(R, name, feats, lst, climate=None):
    rows = ""
    for i, x in enumerate(feats, 1):
        bs = maps.best_set(x.get("best_months"))
        cells = "".join(f'<td class="{"on" if m in bs else ""}{" mon" if m in (5, 6, 7, 8) else ""}"></td>' for m in range(12))
        rows += f'<tr><th><b>{i}</b>{esc(x["name"])}</th>{cells}</tr>'
    sc = [0] * 12
    for x in lst:
        for m in maps.best_set(x.get("best_months")):
            sc[m] += 1
    top = max(sc) or 1
    bars = "".join(f'<td><div class="bar" style="height:{14 * v / top:.1f}mm"></div><span>{v}</span></td>' for v in sc)
    best = MONTHS[sc.index(max(sc))] if max(sc) else None
    head = "".join(f"<th>{m}</th>" for m in MONTHS)
    return (f'<section class="page paper mag season">{R.runhead(name, "when to go")}'
            f'<h2 class="mh">When to go</h2>'
            f'<p class="lead">Filled squares are the good months for each trail. The hatched columns are the monsoon, '
            f'when paths get slippery and some areas close.{" Most trails here are at their best in " + best + "." if best else ""}</p>'
            f'<table class="cal"><thead><tr><th></th>{head}</tr></thead><tbody>{rows}</tbody></table>'
            f'<h3 class="mh3">All {len(lst):,} trails, by month</h3>'
            f'<table class="cal bars"><tbody><tr><th>trails in season</th>{bars}</tr></tbody><tfoot><tr><th></th>{head}</tr></tfoot></table></section>')


KIT_DAY = ["2 to 3 litres of water", "Snacks and lunch", "Rain jacket", "Warm layer", "Hat and sunscreen", "Head torch",
           "First-aid kit", "Phone, power bank, offline map", "Cash and ID", "Rubbish bag"]
KIT_MORE = ["Sleeping bag for the season", "Tent or booked stay", "Stove and fuel", "Water filter", "Trekking poles",
            "Spare socks", "Gaiters in the monsoon", "Permit papers, copies"]
LNT = [("Plan ahead", "Check the weather, permits and how long the walk takes."),
       ("Stay on the trail", "Shortcuts wear away slopes and kill plants."),
       ("Carry your rubbish out", "All of it, including food scraps and wrappers."),
       ("Leave what you find", "Flowers, stones and old walls stay where they are."),
       ("No fires where it's dry", "Use a stove. Never leave a fire burning."),
       ("Keep away from animals", "Don't feed them. Keep dogs on a lead."),
       ("Keep it quiet", "No speakers. Let other people hear the place.")]


def kit_page(R, name):
    box = lambda items: "".join(f'<li><i></i>{esc(t)}</li>' for t in items)
    lnt = "".join(f'<li><b>{esc(a)}</b>{esc(b)}</li>' for a, b in LNT)
    return (f'<section class="page paper mag kit">{R.runhead(name, "before you go")}'
            f'<h2 class="mh">Before you go</h2>'
            f'<div class="kcols"><div><h3 class="mh3">Day hike</h3><ul class="tick">{box(KIT_DAY)}</ul>'
            f'<h3 class="mh3">Overnight, add</h3><ul class="tick">{box(KIT_MORE)}</ul></div>'
            f'<div><h3 class="mh3">On the trail</h3><ol class="lnt">{lnt}</ol>'
            f'<div class="sos"><h3>In an emergency</h3><p><b>112</b> all emergencies<br><b>108</b> ambulance</p>'
            f'<p class="small">Tell someone your route and when you will be back. Phone signal is patchy in the hills.</p></div></div></div></section>')


def notes_page(R, name):
    lines = "".join('<div class="nl"></div>' for _ in range(22))
    return (f'<section class="page paper mag notes">{R.runhead(name, "field notes")}'
            f'<h2 class="mh">Field notes</h2>'
            f'<div class="nhead"><span>Trail</span><span>Date</span><span>With</span><span>Weather</span></div>{lines}'
            f'<div class="nsketch"><span>Sketch or stick a ticket here</span></div></section>')


def checklist(R, name, lst, site):
    rows = "".join(
        f'<tr><td class="cb"><i></i></td><td><b>{esc(x["name"])}</b>'
        f'{"<span> · " + esc(x["region"]) + "</span>" if x.get("region") and x["region"] != "Trail lines" else ""}</td>'
        f'<td class="r">{R.fmt_km(x.get("km"))}</td><td class="r">{"+" + R.fmt_m(x.get("gain")) if x.get("gain") is not None else "–"}</td>'
        f'<td class="r">{R.fmt_m(x.get("max_ele"))}</td><td>{esc((x.get("difficulty") or "–").lower())}</td>'
        f'<td class="n">{x["id"]}</td></tr>' for x in lst)
    return (f'<section class="flow"><h2 class="idxh">Every trail in {esc(name)}</h2>'
            f'<p class="small">Tick them off as you go. Look any of them up at {esc(site.replace("https://", ""))}/trail/<i>number</i>.</p>'
            f'<table class="idx chk"><thead><tr><th class="cb"></th><th>Trail</th><th class="r">Distance</th><th class="r">Climb</th>'
            f'<th class="r">High</th><th>Grade</th><th class="n">No.</th></tr></thead><tbody>{rows}</tbody></table></section>')


CSS = r'''
.mag{padding:12mm 14mm}
.mh{font:400 40pt/1 Disp;text-transform:uppercase;margin:1mm 0 4mm;color:#241C1A}
.mh3{font:800 7pt Montserrat;letter-spacing:.28em;text-transform:uppercase;color:#B3242B;margin:6mm 0 2mm}
.mag .lead{font:italic 11.5pt/1.35 DMSerif;margin:0 0 4mm;max-width:160mm;color:#3a2f28}
.cgrid{display:flex;flex-wrap:wrap;gap:3mm 4mm}
.ct{width:56.6mm;height:47mm;position:relative}
.ct img,.ct .noimg{width:56.6mm;height:29mm;object-fit:cover;display:block}
.ct .noimg{background:#3E4129;color:#F4ECD8;font:28pt/29mm Disp;text-align:center}
.ctx{padding-top:1.6mm}
.ctx .pg{float:right;font:400 15pt/1 Disp;color:#B3242B}
.ctx b{display:block;font:400 11pt/1.05 Disp;text-transform:uppercase;padding-right:9mm}
.ctx .m{font:700 5.6pt Montserrat;letter-spacing:.16em;text-transform:uppercase;color:#6a5b4a}
.crest{list-style:none;margin:5mm 0 0;padding:3mm 0 0;border-top:.3mm solid #241C1A;columns:2;column-gap:8mm}
.crest li{font:400 11pt/1.45 Disp;text-transform:uppercase}
.crest li span{display:inline-block;width:10mm;color:#B3242B}
.chart{margin-top:2mm}
.gkey{display:flex;gap:6mm;font:700 6pt Montserrat;letter-spacing:.18em;text-transform:uppercase;margin:1mm 0 0}
.gkey i{display:inline-block;width:2.6mm;height:2.6mm;border-radius:50%;margin-right:1.4mm;vertical-align:-.3mm}
table.cal{width:100%;border-collapse:separate;border-spacing:.7mm;table-layout:fixed}
table.cal th{font:700 5.6pt Montserrat;letter-spacing:.12em;text-transform:uppercase;text-align:center}
table.cal tbody th{text-align:left;width:62mm;font:400 9.5pt/1.1 Disp;text-transform:uppercase;letter-spacing:0;white-space:nowrap;overflow:hidden}
table.cal tbody th b{display:inline-block;width:6mm;color:#B3242B;font-weight:400}
table.cal td{height:7.4mm;background:#E2D6BB}
table.cal td.mon{background:repeating-linear-gradient(45deg,#E2D6BB 0 .8mm,#D3C4A3 .8mm 1.6mm)}
table.cal td.on{background:#3E4129}
table.cal td.on.mon{background:#27708E}
table.cal.bars td{background:none;height:20mm;vertical-align:bottom;text-align:center}
table.cal.bars .bar{background:#F2A91E;width:100%}
table.cal.bars span{font:700 5.6pt Montserrat}
.kcols{display:flex;gap:10mm}.kcols>div{flex:1}
ul.tick{list-style:none;margin:0;padding:0}
ul.tick li{font:500 9.5pt/1.2 Archivo;padding:1.6mm 0;border-bottom:.2mm solid #cdbf9f}
ul.tick i,td.cb i{display:inline-block;width:3.2mm;height:3.2mm;border:.35mm solid #241C1A;margin-right:2.5mm;vertical-align:-.5mm}
ol.lnt{margin:0;padding-left:5mm}
ol.lnt li{font:400 9pt/1.3 Archivo;margin-bottom:2.2mm}
ol.lnt b{display:block;font:400 11pt/1.1 Disp;text-transform:uppercase}
.sos{margin-top:6mm;background:#B3242B;color:#F4ECD8;padding:4mm 5mm}
.sos h3{margin:0 0 2mm;font:800 7pt Montserrat;letter-spacing:.28em;text-transform:uppercase}
.sos p{margin:0;font:400 14pt/1.3 Disp}.sos p b{display:inline-block;width:18mm;color:#F2A91E;font-weight:400}
.sos p.small{font:500 8pt/1.3 Archivo;margin-top:2mm}
.nhead{display:flex;gap:4mm;margin-bottom:3mm}
.nhead span{flex:1;border-bottom:.3mm solid #241C1A;padding-top:6mm;font:700 5.6pt Montserrat;letter-spacing:.2em;text-transform:uppercase}
.nl{height:7.6mm;border-bottom:.2mm solid #b9aa88}
.nsketch{margin-top:6mm;height:40mm;border:.3mm dashed #6a5b4a;display:flex;align-items:center;justify-content:center;font:italic 10pt DMSerif;color:#6a5b4a}
table.chk td.cb{width:6mm}
table.chk td span{color:#6a5b4a;font-size:.85em}
'''
