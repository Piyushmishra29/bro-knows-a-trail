"""Extra magazine pages for the state guides (#114): contents, trail picker, skyline, season planner,
kit and safety, field notes and a tick-off list of every trail. Everything is drawn from the trail data;
copy is plain and short.
"""
import html, math, re
import maps

esc = html.escape
INK, CREAM, MUSTARD, TOMATO, FOREST, SLATE, PAPER = "#241C1A", "#F4ECD8", "#F2A91E", "#B3242B", "#3E4129", "#27708E", "#EFE6D2"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
GRADE_COL = {"easy": FOREST, "moderate": SLATE, "hard": TOMATO, "strenuous": TOMATO, "difficult": TOMATO}


def _grade(x):
    g = (x.get("difficulty") or "").lower()
    return next((k for k in GRADE_COL if k in g), "")


def mini_map(R, x, w, h, cid, color=None, width=.9):
    """The route on shaded relief, small: stands in where there is no photo."""
    xs = [p for l in (x.get("line") or []) for p in l] or ([x["start"]] if x.get("start") and None not in x["start"] else [])
    if not xs:
        return ""
    lons = [p[0] for p in xs]; lats = [p[1] for p in xs]
    v = maps.View([min(lons), min(lats), max(lons), max(lats)], w, h, pad=0.16)
    return maps.map_svg(v, px_per_mm=5, layers=R.route_layer(v, x.get("line") or [], width=width, casing=width * 2, **({"color": color} if color else {})),
                        contour_target=6, furniture=False, attribution=False, cid=cid)


def contents_page(R, name, feats, thumbs, first_feat_page, extra):
    """thumbs: list of small image URIs (or None) in feature order. extra: [(page, title)] for the other sections."""
    cells = []
    for i, x in enumerate(feats, 1):
        t = thumbs[i - 1] if i - 1 < len(thumbs) else None
        mm = "" if t else mini_map(R, x, 56.6, 29, f"ct{i}")
        img = f'<img src="{t}">' if t else f'<div class="cmap">{mm}<b>{i:02d}</b></div>' if mm else f'<div class="noimg">{i:02d}</div>'
        cells.append(f'<div class="ct">{img}<div class="ctx"><span class="pg">{first_feat_page + i - 1}</span>'
                     f'<b>{esc(x["name"])}</b><span class="m">{R.fmt_km(x.get("km"))}'
                     f'{" · up to " + R.fmt_m(x["max_ele"]) if x.get("max_ele") else ""}</span></div></div>')
    rest = "".join(f'<li><span>{p}</span>{esc(tt)}</li>' for p, tt in extra)
    return (f'<section class="page paper mag contents">{R.runhead(name, "contents")}'
            f'<h2 class="mh">Inside this issue</h2>'
            f'<div class="cgrid">{"".join(cells)}</div>'
            f'<ul class="crest">{rest}</ul></section>')


def picker_page(R, name, feats, lst, first_feat_page):
    """Distance against height range for every named trail, featured ones numbered; plus a skyline of high points."""
    W, H = 182, 118
    pts = [x for x in lst if x.get("km") and x.get("rise") is not None]
    if not pts:
        return ""
    kmax = max(x["km"] for x in pts) * 1.05
    gmax = max(max(x["rise"] for x in pts) * 1.08, 100)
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
                 f'<text x="12" y="{y + 1:.1f}" text-anchor="end" font-family="Montserrat" font-weight="700" font-size="2.6" fill="{INK}">{g:,}</text>')
        g += step
    dots = "".join(f'<circle cx="{fx(x["km"]):.1f}" cy="{fy(x["rise"]):.1f}" r=".9" fill="{INK}" fill-opacity=".35"/>' for x in pts if x not in feats)
    for i, x in enumerate(feats, 1):
        if not (x.get("km") and x.get("rise") is not None):
            continue
        cx, cy = fx(x["km"]), fy(x["rise"])
        col = GRADE_COL.get(_grade(x), INK)
        dots += (f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3" fill="{col}" stroke="{CREAM}" stroke-width=".5"/>'
                 f'<text x="{cx:.1f}" y="{cy + 1:.1f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="2.8" fill="{CREAM}">{i}</text>')
    corners = (f'<text x="16" y="12" font-family="DMSerif" font-style="italic" font-size="5" fill="{TOMATO}">short and steep</text>'
               f'<text x="{W - 6}" y="12" text-anchor="end" font-family="DMSerif" font-style="italic" font-size="5" fill="{TOMATO}">long and steep</text>'
               f'<text x="16" y="{H - 13}" font-family="DMSerif" font-style="italic" font-size="5" fill="{FOREST}">short and gentle</text>'
               f'<text x="{W - 6}" y="{H - 13}" text-anchor="end" font-family="DMSerif" font-style="italic" font-size="5" fill="{FOREST}">long and gentle</text>')
    chart = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}">{grid}{corners}{dots}'
             f'<text x="{W - 4}" y="{H - 1}" text-anchor="end" font-family="Montserrat" font-weight="800" font-size="2.4" letter-spacing=".4" fill="{INK}">DISTANCE →</text>'
             f'<text x="2" y="4" font-family="Montserrat" font-weight="800" font-size="2.4" letter-spacing=".4" fill="{INK}">METRES, LOW TO HIGH ↑</text></svg>')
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
            f'<h2 class="mh">Pick your trail</h2><p class="lead">Every named trail in {esc(name)} by distance and by height from lowest to highest point. '
            f'The numbers are the {len(feats)} trails with their own page (p. {first_feat_page}–{first_feat_page + len(feats) - 1}).</p>'
            f'<div class="chart">{chart}</div><div class="gkey">{key}<span><i style="background:{INK};opacity:.35"></i>other trails</span></div>{sky}</section>')


MONSOON = {"India", "Nepal", "Bhutan"}  # June to September rain; elsewhere the wet months differ, so we do not mark them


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
    bars = "".join(f'<td><div class="bar" style="height:{24 * v / top:.1f}mm"></div><span>{v}</span></td>' for v in sc)
    best = MONTHS[sc.index(max(sc))] if max(sc) else None
    head = "".join(f"<th>{m}</th>" for m in MONTHS)
    wet = R.SERIES.get(R.NOW.get("slug"), {}).get("country", "India") in MONSOON
    rows = rows if wet else rows.replace(" mon\"", "\"")
    return (f'<section class="page paper mag season">{R.runhead(name, "when to go")}'
            f'<h2 class="mh">When to go</h2>'
            f'<p class="lead">Filled squares are the good months for each trail. {"The hatched columns are the monsoon, when paths get slippery and some areas close." if wet else ""}{" Most trails here are at their best in " + best + "." if best else ""}</p>'
            f'<style>.season table.cal:not(.bars) td{{height:{min(12.5, 132 / max(1, len(feats))):.1f}mm}}</style>'
            f'<table class="cal"><thead><tr><th></th>{head}</tr></thead><tbody>{rows}</tbody></table>'
            f'<h3 class="mh3">All {len(lst):,} trails, by month</h3>'
            f'<table class="cal bars"><tbody><tr><th>trails in season</th>{bars}</tr></tbody><tfoot><tr><th></th>{head}</tr></tfoot></table></section>')


KIT_DAY = ["2 to 3 litres of water", "Snacks and lunch", "Rain jacket", "Warm layer", "Hat and sunscreen", "Head torch",
           "First-aid kit", "Phone, power bank, offline map", "Cash and ID", "Rubbish bag"]
KIT_MORE = ["Sleeping bag for the season", "Tent or booked stay", "Stove and fuel", "Water filter", "Trekking poles",
            "Spare socks", "Gaiters", "Permit papers, copies"]
LNT = [("Plan ahead", "Check the weather, permits and how long the walk takes."),
       ("Stay on the trail", "Shortcuts wear away slopes and kill plants."),
       ("Carry your rubbish out", "All of it, including food scraps and wrappers."),
       ("Leave what you find", "Flowers, stones and old walls stay where they are."),
       ("No fires where it's dry", "Use a stove. Never leave a fire burning."),
       ("Keep away from animals", "Don't feed them. Keep dogs on a lead."),
       ("Keep it quiet", "No speakers. Let other people hear the place.")]


# One safety page per kind of book, so the series doesn't print the same page twenty times.
SAFETY_PAGES = {
    "High Altitude": ("Going high", "Above about 3,000 m the air is thin. Anyone can get altitude sickness, fit or not.", [
        ("Go up slowly", "Above 3,000 m, sleep no more than 300–500 m higher than the night before."),
        ("Rest day", "Take one every 1,000 m or every three or four days."),
        ("Climb high, sleep low", "Walk up in the day if you like, but come back down to sleep."),
        ("Know the signs", "Headache, no appetite, nausea, bad sleep. If they get worse, don't go higher."),
        ("Go down", "Confusion, stumbling or breathlessness at rest means go down now, even at night."),
        ("Water and warmth", "Drink often. Nights are below freezing for much of the year."),
        ("Permits", "Many border areas need an Inner Line or Protected Area permit. Carry copies of your ID."),
    ], ("112", "all emergencies", "108", "ambulance")),
    "Nepal": ("Trekking in Nepal", "Most trekking areas need a permit, and some can only be walked with a licensed guide.", [
        ("Permits", "National park and conservation area fees are paid in Kathmandu or Pokhara, or at the entry post. Restricted areas need a guide and a special permit."),
        ("Teahouses", "Most popular routes have lodges. Off them, carry a tent and food."),
        ("Go up slowly", "Above 3,000 m, sleep no more than 300–500 m higher each night and rest every 1,000 m."),
        ("Insurance", "Buy cover that includes helicopter rescue at the height you are going to."),
        ("Cash", "There are few ATMs past the road head. Carry enough rupees for the whole trek."),
        ("Weather", "Spring and autumn are the main seasons. The monsoon brings leeches and landslides."),
        ("Respect", "Walk clockwise round stupas and mani walls. Ask before you photograph people."),
    ], ("100", "police", "1144", "tourist police")),
    "monsoon": ("Walking in the rain", "These hills are at their greenest from June to September, and at their most slippery.", [
        ("Check the forecast", "Skip the trail on red-alert days. Streams rise within an hour."),
        ("Don't cross fast water", "If a stream is above your knees, wait or turn back."),
        ("Grip", "Wear shoes with a deep tread. Rock and laterite get very slick."),
        ("Leeches", "Salt, tobacco water or leech socks help. Check your ankles at every stop."),
        ("Cliff edges", "Many forts have unfenced drops. Stay back from edges in mist."),
        ("Start early", "Be off the hill before the afternoon rain and before dark."),
        ("Crowds", "Popular forts get very busy on monsoon weekends. Go on a weekday if you can."),
    ], ("112", "all emergencies", "108", "ambulance")),
}


# emergency numbers by country (checked against each government's published numbers before printing)
EMERGENCY = {
    "India": [("112", "all emergencies"), ("108", "ambulance")],
    "Nepal": [("100", "police"), ("1144", "tourist police"), ("102", "ambulance")],
    "Sri Lanka": [("119", "police"), ("1990", "ambulance")],
    "Bhutan": [("113", "police"), ("112", "ambulance")],
    "Japan": [("110", "police"), ("119", "fire and ambulance")],
    "China": [("110", "police"), ("120", "ambulance")],
    "Indonesia": [("112", "all emergencies"), ("118", "ambulance")],
    "Georgia": [("112", "all emergencies")],
    "Philippines": [("911", "all emergencies")],
    "South Korea": [("112", "police"), ("119", "fire and ambulance")],
    "Malaysia": [("999", "all emergencies")],
    "Taiwan": [("110", "police"), ("119", "fire and ambulance")],
    "Kyrgyzstan": [("112", "all emergencies"), ("103", "ambulance")],
    "Thailand": [("191", "police"), ("1669", "ambulance")],
    "Tajikistan": [("112", "all emergencies"), ("103", "ambulance")],
    "Kazakhstan": [("112", "all emergencies"), ("103", "ambulance")],
    "Uzbekistan": [("112", "all emergencies"), ("103", "ambulance")],
    "Mongolia": [("105", "all emergencies"), ("103", "ambulance")],
    "Vietnam": [("113", "police"), ("115", "ambulance")],
    "Laos": [("1191", "police"), ("1195", "ambulance")],
}


def sos_html(country):
    nums = EMERGENCY.get(country or "India", EMERGENCY["India"])
    return "<br>".join(f"<b>{n}</b> {esc(l)}" for n, l in nums)


def safety_page(R, name, kind, country="India"):
    title, lead, rules, _ = SAFETY_PAGES[kind]
    if country != "India":  # Inner Line permits are Indian; elsewhere say it plainly
        rules = [(a, "Border and protected areas often need a permit, and some only with a licensed guide. Check before you go and carry your passport.")
                 if a == "Permits" else (a, b) for a, b in rules]
    rows = "".join(f'<li><b>{esc(a)}</b>{esc(b)}</li>' for a, b in rules)
    box = lambda items: "".join(f'<li><i></i>{esc(t)}</li>' for t in items)
    return (f'<section class="page paper mag kit">{R.runhead(name, "before you go")}'
            f'<h2 class="mh">{esc(title)}</h2><p class="lead">{esc(lead)}</p>'
            f'<div class="kcols"><div><ol class="lnt">{rows}</ol></div>'
            f'<div><h3 class="mh3">Pack</h3><ul class="tick">{box(KIT_DAY)}</ul>'
            f'<div class="sos"><h3>In an emergency</h3><p>{sos_html(country)}</p>'
            f'<p class="small">Tell someone your route and when you will be back. Phone signal is patchy in the hills.</p></div></div></div></section>')


def kit_page(R, name, country="India"):
    box = lambda items: "".join(f'<li><i></i>{esc(t)}</li>' for t in items)
    lnt = "".join(f'<li><b>{esc(a)}</b>{esc(b)}</li>' for a, b in LNT)
    return (f'<section class="page paper mag kit">{R.runhead(name, "before you go")}'
            f'<h2 class="mh">Before you go</h2>'
            f'<div class="kcols"><div><h3 class="mh3">Day hike</h3><ul class="tick">{box(KIT_DAY)}</ul>'
            f'<h3 class="mh3">Overnight, add</h3><ul class="tick">{box(KIT_MORE)}</ul></div>'
            f'<div><h3 class="mh3">On the trail</h3><ol class="lnt">{lnt}</ol>'
            f'<div class="sos"><h3>In an emergency</h3><p>{sos_html(country)}</p>'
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
        f'<td class="r">{R.fmt_km(x.get("km"))}</td><td class="r">{R.fmt_m(x.get("rise")) if x.get("rise") is not None else "–"}</td>'
        f'<td class="r">{R.fmt_m(x.get("max_ele"))}</td><td>{esc((x.get("difficulty") or "–").lower())}</td>'
        f'<td class="n">{x["id"]}</td></tr>' for x in lst)
    return (f'<section class="flow"><h2 class="idxh">Every trail in {esc(name)}</h2>'
            f'<p class="small">Tick them off as you go. Look any of them up at {esc(site.replace("https://", ""))}/trail/<i>number</i>.</p>'
            f'<table class="idx chk"><thead><tr><th class="cb"></th><th>Trail</th><th class="r">Distance</th><th class="r">Low to high</th>'
            f'<th class="r">High</th><th>Grade</th><th class="n">Site no.</th></tr></thead><tbody>{rows}</tbody></table></section>')


CSS = r'''
.mag{padding:12mm 14mm}
.mh{font:400 40pt/1 Disp;text-transform:uppercase;margin:1mm 0 4mm;color:#241C1A}
.mh3{font:800 7pt Montserrat;letter-spacing:.28em;text-transform:uppercase;color:#B3242B;margin:6mm 0 2mm}
.mag .lead{font:italic 11.5pt/1.35 DMSerif;margin:0 0 4mm;max-width:160mm;color:#3a2f28}
.cgrid{display:flex;flex-wrap:wrap;gap:3mm 4mm}
.ct{width:56.6mm;height:47mm;position:relative}
.ct img,.ct .noimg{width:56.6mm;height:29mm;object-fit:cover;display:block}
.ct .noimg{background:#3E4129;color:#F4ECD8;font:28pt/29mm Disp;text-align:center}
.ct .cmap{position:relative;height:29mm;overflow:hidden}.ct .cmap svg{display:block}
.ct .cmap>b{position:absolute;left:0;top:0;background:#F2A91E;color:#241C1A;font:400 13pt/1 Disp;padding:1.3mm 1.8mm .7mm}
.nmap{border:.5mm solid #241C1A;line-height:0}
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
table.cal thead th:first-child,table.cal tfoot th:first-child,table.cal.bars tbody th{width:52mm}
table.cal th{font:700 5.6pt Montserrat;letter-spacing:.12em;text-transform:uppercase;text-align:center}
table.cal tbody th{text-align:left;width:62mm;font:400 9.5pt/1.1 Disp;text-transform:uppercase;letter-spacing:0;white-space:nowrap;overflow:hidden}
table.cal tbody th b{display:inline-block;width:6mm;color:#B3242B;font-weight:400}
table.cal td{height:7.4mm;background:#E2D6BB}
table.cal td.mon{background:repeating-linear-gradient(45deg,#E2D6BB 0 .8mm,#D3C4A3 .8mm 1.6mm)}
table.cal td.on{background:#3E4129}
table.cal td.on.mon{background:#27708E}
table.cal.bars td{background:none;height:30mm!important;vertical-align:bottom;text-align:center}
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
.kit ul.tick li{padding:2.5mm 0}.kit ol.lnt li{font-size:10.4pt;margin-bottom:4.4mm}.kit ol.lnt b{font-size:13pt}
.sos p.small{font:500 8pt/1.3 Archivo;color:#F4ECD8!important;margin-top:2mm}
.nhead{display:flex;gap:4mm;margin-bottom:3mm}
.nhead span{flex:1;border-bottom:.3mm solid #241C1A;padding-top:6mm;font:700 5.6pt Montserrat;letter-spacing:.2em;text-transform:uppercase}
.nl{height:7.6mm;border-bottom:.2mm solid #b9aa88}
.nsketch{margin-top:6mm;height:40mm;border:.3mm dashed #6a5b4a;display:flex;align-items:center;justify-content:center;font:italic 10pt DMSerif;color:#6a5b4a}
table.chk td.cb{width:6mm}
table.chk td.n,table.chk th.n{width:13mm;white-space:nowrap;text-align:right}
table.chk td span{color:#6a5b4a;font-size:.85em}
'''


# ------------------------------------------------------------------------------------------------
# More pages: records, trail of the month, weekend trips, weather and access, parks, places, photo essay.

def _hav(a, b):
    if not a or not b or None in a or None in b:
        return 1e9
    return math.hypot((a[0] - b[0]) * 111 * math.cos(math.radians(a[1])), (a[1] - b[1]) * 111)


def records_page(R, name, lst, feats, trails):
    def top(key, rows=lst):
        xs = [x for x in rows if x.get(key) is not None]
        return max(xs, key=lambda x: x[key]) if xs else None
    recs = []
    hi, lo, cl, hr = top("max_ele"), top("km"), top("rise"), top("hours")
    if hi: recs.append(("Highest", R.fmt_m(hi["max_ele"]), hi["name"]))
    if cl: recs.append(("Biggest height range", R.fmt_m(cl["rise"]), cl["name"]))
    if lo: recs.append(("Longest", R.fmt_km(lo["km"]), lo["name"]))
    if hr: recs.append(("Longest day", R.fmt_h(hr["hours"]), hr["name"]))
    steep = []  # the gradients come from the same noisy heights as the climb totals (some read max 9 %, average 10 %)
    if steep:
        st = max(steep, key=lambda t: t["max_grade_pct"])
        recs.append(("Steepest stretch", f'{st["max_grade_pct"]}%', st["card"]["name"]))
    vw = [t for t in trails.values() if t and t.get("viewpoint_count")]
    if vw:
        v = max(vw, key=lambda t: t["viewpoint_count"])
        recs.append(("Most viewpoints", str(v["viewpoint_count"]), v["card"]["name"]))
    sh = [x for x in lst if x.get("km")]
    if sh:
        s = min(sh, key=lambda x: x["km"])
        recs.append(("Shortest", R.fmt_km(s["km"]), s["name"]))
    cells = "".join(f'<div class="rec"><h5>{esc(a)}</h5><b>{esc(b)}</b><p>{esc(c)}</p></div>' for a, b, c in recs[:len(recs) // 2 * 2][:6])  # in pairs
    n = len(lst)
    loops = sum(1 for x in lst if (x.get("route_type") or "").lower().startswith(("loop", "circular")))
    parks = sum(1 for x in lst if x.get("park"))
    permit = sum(1 for x in lst if str(x.get("permit")).lower() == "true")
    grades = {}
    for x in lst:
        g = _grade(x) or "unrated"
        grades[g] = grades.get(g, 0) + 1
    facts = [(f"{loops}", "loop routes"), (f"{parks}", "inside protected areas"), (f"{permit}", "likely need a permit"),
             (f'{sum(x.get("km") or 0 for x in lst):,.0f} km', "of trail in all")]
    frow = "".join(f'<div><b>{a}</b><span>{esc(b)}</span></div>' for a, b in facts if a != "0")
    def ten(key, f):
        seen, xs = set(), []
        for x in sorted((x for x in lst if x.get(key)), key=lambda x: -x[key]):
            if x["name"] not in seen: seen.add(x["name"]); xs.append(x)
        return "".join(f'<li><b>{esc(x["name"])}</b><span>{f(x[key])}</span></li>' for x in xs[:9])
    tops = (f'<div class="pcols tens"><div class="pk"><h3 class="mh3">The longest</h3><ul>{ten("km", R.fmt_km)}</ul></div>'
            f'<div class="pk"><h3 class="mh3">The highest</h3><ul>{ten("max_ele", R.fmt_m)}</ul></div></div>') if n >= 12 else ""
    gl = "".join(f'<div style="flex:{v};background:{GRADE_COL.get(k, "#9b8b72")}"><span>{esc(k)} {v}</span></div>' for k, v in sorted(grades.items(), key=lambda kv: -kv[1]))
    return (f'<section class="page paper mag records">{R.runhead(name, "records")}'
            f'<h2 class="mh">The records</h2><p class="lead">The extremes among {n:,} named trails in {esc(name)}.</p>'
            f'<div class="recs">{cells}</div><div class="frow">{frow}</div><h3 class="mh3">By grade</h3><div class="gbar">{gl}</div>{tops}</section>')


def month_page(R, name, lst, feats, first_feat_page):
    used, picks = set(), []
    order = list(feats) + [x for x in lst if x not in feats]
    for m in range(12):
        pick = next((x for x in order if x["id"] not in used and m in maps.best_set(x.get("best_months"))), None)
        if pick:
            used.add(pick["id"])
        picks.append(pick)
    if sum(1 for p in picks if p) < 6:
        return ""
    hs = sorted(x.get("max_ele") or 0 for x in feats) or [0]; cold = hs[len(hs) // 2] >= 2800
    cells = ""
    for m, x in enumerate(picks):
        if not x:
            why = "Snow closes most trails here." if cold and m in (10, 11, 0, 1, 2, 3) else "Too wet for most trails here." if cold else "Too wet or too hot for most trails here."
            cells += f'<div class="mcard off"><h5>{MONTHS[m]}</h5><p>{why}</p></div>'
            continue
        pg = f'<span class="pg">p. {first_feat_page + feats.index(x)}</span>' if x in feats else f'<span class="pg">No. {x["id"]}</span>'
        cells += (f'<div class="mcard{" mon" if m in (5, 6, 7, 8) else ""}"><h5>{MONTHS[m]}</h5><b>{esc(x["name"])}</b>'
                  f'<p>{R.fmt_km(x.get("km"))}{" · up to " + R.fmt_m(x["max_ele"]) if x.get("max_ele") else ""} · {esc((x.get("difficulty") or "").lower())}</p>{pg}</div>')
    return (f'<section class="page paper mag months">{R.runhead(name, "a trail for every month")}'
            f'<h2 class="mh">A trail for every month</h2><p class="lead">One trail picked for each month, from the ones in season then. '
            f'Page numbers point to the trail pages; the rest you can look up by number on the website.</p><div class="mgrid">{cells}</div></section>')


def trips_page(R, name, lst, feats, api):
    """Weekend trips: trails whose starts lie within 20 km of each other, with the nearest town as a base."""
    pts = [x for x in lst if x.get("start") and None not in x["start"]]
    order = list(feats) + [x for x in pts if x not in feats]
    taken, groups = set(), []
    for lead in order:
        if lead["id"] in taken or not lead.get("start"):
            continue
        near = [x for x in pts if x["id"] not in taken and x is not lead and _hav(lead["start"], x["start"]) < 20]
        if len(near) < 1:
            continue
        near.sort(key=lambda x: (x not in feats, -(x.get("rise") or 0)))
        grp = [lead] + near[:2]
        for x in grp:
            taken.add(x["id"])
        groups.append(grp)
        if len(groups) == 3:
            break
    if len(groups) < 2:
        return ""
    blocks = ""
    for g in groups:
        t = api("trail", tid=g[0]["id"]) or {}
        base = t.get("nearest_town")
        xs = [p for x in g for line in (x.get("line") or []) for p in line] or [x["start"] for x in g]
        lons = [p[0] for p in xs]; lats = [p[1] for p in xs]
        v = maps.View([min(lons), min(lats), max(lons), max(lats)], 62, 62, pad=0.18)
        cols = [TOMATO, SLATE, FOREST]
        routes = "".join(R.route_layer(v, x.get("line") or [], width=1.1, casing=2.2, color=cols[i]) for i, x in enumerate(g))
        mp = maps.map_svg(v, px_per_mm=5, layers=routes, contour_target=6, cid=f"tr{g[0]['id']}")
        days = "".join(f'<li><i style="background:{cols[i]}"></i><span>Day {i + 1}</span><b>{esc(x["name"])}</b>'
                       f'<em>{R.fmt_km(x.get("km"))}{" · up to " + R.fmt_m(x["max_ele"]) if x.get("max_ele") else ""} · {R.fmt_h(x.get("hours"))}'
                       f'{" · p. " + str(6 + feats.index(x)) if x in feats else ""}</em></li>' for i, x in enumerate(g))
        title = f"Near {base}" if base else esc(g[0].get("region") or name)
        blocks += f'<div class="trip"><div class="tmap">{mp}</div><div class="ttx"><h3>{esc(title)}</h3><ol>{days}</ol></div></div>'
    return (f'<section class="page paper mag trips">{R.runhead(name, "weekend trips")}'
            f'<h2 class="mh">Weekend trips</h2><p class="lead">Trails that start within 20 km of each other, so you can stay in one place and walk a different one each day.</p>{blocks}</section>')


def access_page(R, name, feats, trails, first_feat_page):
    rows = ""
    for i, x in enumerate(feats, 1):
        t = trails.get(x["id"]) or {}
        cm = t.get("climate_monthly") or []
        def cl(m):
            if len(cm) == 12 and cm[m]:
                lo, hi, rain = cm[m]
                return f'<td class="c">{round((lo + hi) / 2)}°<br><span>{rain} mm</span></td>'
            return '<td class="c">–</td>'
        town = t.get("nearest_town")
        dist = t.get("nearest_town_km")
        acc = t.get("access") or {}
        rows += (f'<tr><th><b>{first_feat_page + i - 1}</b>{esc(x["name"])}</th>'
                 f'<td>{esc(town) if town else "–"}{f"<br><span>{dist:g} km to the start</span>" if dist is not None and town else ""}</td>'
                 f'<td>{"Yes" if t.get("permit_likely") else "Not usually"}{"<br><span>" + esc(acc.get("mode")) + "</span>" if acc.get("mode") else ""}</td>'
                 f'{cl(0)}{cl(3)}{cl(6)}{cl(9)}</tr>')
    return (f'<section class="page paper mag access">{R.runhead(name, "getting there")}'
            f'<h2 class="mh">Getting there and the weather</h2><p class="lead">The nearest named place to each start, whether you need a permit, '
            f'and the average temperature and rain in January, April, July and October.</p>'
            f'<style>table.acc td,table.acc tbody th{{padding-top:{(g := min(4.2, max(1.8, 90 / max(1, len(feats)) - 5))):.1f}mm;padding-bottom:{g:.1f}mm}}</style>'
            f'<table class="acc"><thead><tr><th>Trail</th><th>Nearest place</th><th>Permit</th><th>Jan</th><th>Apr</th><th>Jul</th><th>Oct</th></tr></thead>'
            f'<tbody>{rows}</tbody></table><p class="small">Climate: long-term monthly averages (NASA POWER), worked out for a height halfway up the trail. Afternoons are warmer and nights colder. Check the forecast before you go.</p></section>')


def parks_page(R, name, lst, bare=False):
    counts = {}
    for x in lst:
        if x.get("park"):
            counts[x["park"]] = counts.get(x["park"], 0) + 1
    if len(counts) < 2:
        return ""
    top = sorted(counts.items(), key=lambda kv: -kv[1])[:24]
    mx = top[0][1]
    rows = "".join(f'<li><b>{esc(k)}</b><span class="bar" style="width:{60 * v / mx:.1f}mm"></span><em>{v}</em></li>' for k, v in top)
    if (len(top) <= 10) != bare: return ""  # a short list is printed on the places page instead
    if bare: return (f'<h3 class="mh3">Into the parks</h3><p class="pnote">{sum(counts.values())} trails run through protected land. Many of these places ask for a permit or a guide.</p>'
                     f'<ul class="plist">{rows}</ul>')
    return (f'<section class="page paper mag parks">{R.runhead(name, "protected areas")}'
            f'<h2 class="mh">Into the parks</h2><p class="lead">{sum(counts.values())} of the trails here run through national parks, '
            f'wildlife sanctuaries and reserves. Most need a permit or a forest guide, and some close in the monsoon.</p>'
            f'<ul class="plist">{rows}</ul></section>')


def plural(kind):
    k = kind.strip()
    low = k.lower()
    if low.endswith("s") and not low.endswith("pass"):
        return k  # ruins, hot springs
    if low.endswith(("pass", "ch", "sh", "x")):
        return k + "es"
    if low.endswith("o"):
        return k + "es"  # volcanoes
    if low.endswith("y") and low[-2:-1] not in "aeiou":
        return k[:-1] + "ies"
    return k + "s"


DULL_PLACE = __import__("re").compile(r"^(view ?-?point|waterfalls?|rapids|cave|(rock )?peak|pass|treetop|camp(site)?|top|summit|temple|spring|lake|hill|view)\b[\s,\d]*(altitude|altitute)?[\s\d]*m?$|"
                                      r"protected$|unnamed|no name|blocked|obstacle|squeeze|dead end|\bvenue\b|parking|\bhotel\b|resort|restaurant|\btoilet|view ?point,? alt", __import__("re").I)


def places_page(R, name, trails, lst=()):
    seen, by = set(), {}
    for t in trails.values():
        for p in (t or {}).get("places") or []:
            k = p.get("name")
            kk = R.re.sub(r"[^a-z]+", "", (k or "").lower()).rstrip("s"); kk = "shepherdcamp" if "shepherd" in kk else kk
            if DULL_PLACE.search(k) or not R.re.match(r"^[\u0000-\u024F\u1E00-\u1EFF\u2000-\u206F]+$", k): continue
            if not k or kk in seen:
                continue
            seen.add(kk)
            kind = (p.get("kind") or "place").split("/")[0].strip()
            by.setdefault(kind, []).append(p)
    park_n = len({x["park"] for x in lst if x.get("park")})
    if sum(len(v) for v in by.values()) < 4:
        return parks_page(R, name, lst) if park_n > 10 else ""
    park = parks_page(R, name, lst, bare=True)
    room = 56 - (len(park.split("<li>")) * 2 + 4 if park else 0)
    blocks, lines = "", 0
    for kind, ps in sorted(by.items(), key=lambda kv: -len(kv[1])):
        take = min(len(ps), 12, room - lines - 3)  # one page: two columns of about 28 lines
        if take < 2:
            break
        lines += take + 3
        items = "".join(f'<li><b>{esc(R.poi_name(p["name"]))}</b>{"<span>" + R.fmt_m(p["ele"]) + "</span>" if p.get("ele") else ""}</li>'
                        for p in sorted(ps, key=lambda p: -(p.get("ele") or 0))[:take])
        blocks += f'<div class="pk"><h3 class="mh3">{esc(plural(kind))}</h3><ul>{items}</ul></div>'
    return (f'<section class="page paper mag places">{R.runhead(name, "along the way")}'
            f'<h2 class="mh">Along the way</h2><p class="lead">Peaks, waterfalls, forts and other places you pass on the featured trails.</p>'
            f'<style>.places .pk li{{padding:{min(3.2, max(1.2, 50 / max(1, lines))):.1f}mm 0}}</style><div class="pcols">{blocks}</div>{park}</section>')


def essay_page(R, name, shots):
    """shots: [(uri, caption, credit_html)]"""
    if len(shots) < 4:
        return ""
    big, rest = shots[0], shots[1:5]
    cells = "".join(f'<figure><img src="{u}"><figcaption><b>{esc(c)}</b> {cr}</figcaption></figure>' for u, c, cr in rest)
    head = f"{name}, seen from the\u00a0trail"
    return (f'<section class="page mag essay"><figure class="big"><img src="{big[0]}">'
            f'<h2 class="mh light" style="font-size:{fit_pt(head, 186, 30, FONT.get("now", "anton"), lines=2):.1f}pt">{esc(head)}</h2>'
            f'<figcaption><b>{esc(big[1])}</b> {big[2]}</figcaption></figure>'
            f'<div class="egrid">{cells}</div></section>')


CSS2 = r'''
.recs{display:flex;flex-wrap:wrap;gap:4mm}
.rec{width:87mm;border-top:.6mm solid #241C1A;padding-top:2mm}
.rec h5{margin:0;font:800 6pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#B3242B}
.rec b{display:block;font:400 34pt/1 Disp;margin:1mm 0}
.rec p{margin:0;font:400 11pt/1.15 DMSerif}
.frow{display:flex;margin-top:8mm;border-top:.3mm solid #241C1A;border-bottom:.3mm solid #241C1A}
.frow div{flex:1;padding:3mm 2mm}.frow b{display:block;font:400 22pt/1 Disp}.frow span{font:700 5.8pt Montserrat;letter-spacing:.16em;text-transform:uppercase;color:#6a5b4a}
.gbar{display:flex;height:12mm;color:#F4ECD8}
.gbar div{display:flex;align-items:center;padding-left:2mm;overflow:hidden}
.gbar span{font:800 6pt Montserrat;letter-spacing:.16em;text-transform:uppercase;white-space:nowrap}
.mgrid{display:flex;flex-wrap:wrap;gap:3mm}
.ppart{margin:2mm 0 0 11mm;font:600 6.5pt Archivo;color:#5a4c3e}
.mcard{width:42.4mm;height:64mm;background:#E2D6BB;padding:3mm;position:relative}
.mcard.mcardn{background:#d6e0e2}.mcard.off{background:none;border:.3mm dashed #9b8b72}
.mcard h5{margin:0 0 2mm;font:400 22pt/1 Disp;color:#B3242B;text-transform:uppercase}
.mcard b{display:block;font:400 11pt/1.05 Disp;text-transform:uppercase}
.mcard p{margin:1.5mm 0 0;font:600 7pt/1.3 Archivo;color:#5a4c3e}
.mcard .pg{position:absolute;left:3mm;bottom:2.5mm;font:800 6pt Montserrat;letter-spacing:.18em;text-transform:uppercase;color:#241C1A}
.trip{display:flex;gap:6mm;margin-bottom:6mm;border-top:.3mm solid #241C1A;padding-top:4mm}
.tmap{width:62mm;flex:none}
.ttx h3{margin:0 0 2mm;font:400 18pt/1 Disp;text-transform:uppercase}
.ttx ol{list-style:none;margin:0;padding:0}
.ttx li{margin-bottom:3mm;padding-left:6mm;position:relative}
.ttx li i{position:absolute;left:0;top:1.2mm;width:3mm;height:3mm;border-radius:50%}
.ttx li span{display:block;font:800 5.8pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#6a5b4a}
.ttx li b{display:block;font:400 12pt/1.05 Disp;text-transform:uppercase}
.ttx li em{font:600 7.5pt Archivo;font-style:normal;color:#5a4c3e}
table.acc{width:100%;border-collapse:collapse;font:500 7.6pt/1.25 Archivo}
table.acc th{font:800 5.8pt Montserrat;letter-spacing:.18em;text-transform:uppercase;text-align:left;border-bottom:.4mm solid #241C1A;padding:1.5mm}
table.acc tbody th{font:400 10pt/1.05 Disp;letter-spacing:0;border-bottom:.2mm solid #cdbf9f;width:52mm}
table.acc tbody th b{display:inline-block;width:7mm;color:#B3242B;font-weight:400}
table.acc td{border-bottom:.2mm solid #cdbf9f;padding:1.8mm 1.5mm;vertical-align:top}
table.acc td span{color:#6a5b4a;font-size:6.6pt}
table.acc td.c{text-align:center;white-space:nowrap}
.pnote{margin:0 0 2mm;font:500 8.4pt/1.35 Archivo}.tens{margin-top:3mm}.tens .pk li b{font-weight:400;max-width:66mm}
ul.plist{list-style:none;margin:0;padding:0}
ul.plist li{display:flex;align-items:center;gap:3mm;padding:1.6mm 0;border-bottom:.2mm solid #cdbf9f}
ul.plist b{width:92mm;font:400 10.5pt/1.1 Disp;text-transform:uppercase}
ul.plist .bar{height:3mm;background:#3E4129}
ul.plist em{font:800 7pt Montserrat;font-style:normal}
.pcols{columns:2;column-gap:10mm}
.pk{break-inside:avoid;margin-bottom:4mm}
.pk ul{list-style:none;margin:0;padding:0}
.pk li{display:flex;justify-content:space-between;padding:1.2mm 0;border-bottom:.2mm solid #cdbf9f;font:400 10pt/1.1 Disp;text-transform:uppercase}
.pk li span{font:700 6.6pt Montserrat;color:#6a5b4a}
.essay{background:#241C1A;color:#F4ECD8;padding:0}
.essay figure{margin:0;position:relative}
.essay figure.big img{width:210mm;height:150mm;object-fit:cover;display:block}
.essay figcaption{font:500 6.4pt/1.3 Archivo;color:#cdbf9f;padding:1.5mm 12mm}
.essay figcaption b{color:#F4ECD8;font:400 8.5pt Disp;text-transform:uppercase;letter-spacing:.02em}
.essay figcaption a{color:#cdbf9f}
.egrid{display:flex;flex-wrap:wrap;gap:3mm;padding:2mm 12mm 0}
.egrid figure{width:90mm}
.egrid img{width:90mm;height:44mm;object-fit:cover;display:block}
.egrid figcaption{padding:1.5mm 0}
.mh.light{color:#F2A91E;position:absolute;left:12mm;right:12mm;bottom:12mm;margin:0;line-height:.95}
.essay figcaption{max-height:9mm;overflow:hidden}
'''


# ------------------------------------------------------------------------------------------------
# Feature pages in four layouts, so an issue doesn't read like one template repeated twelve times.
LAYOUT_ORDERS = [
    ["bleed", "classic", "column"],
    ["column", "bleed", "classic"],
    ["classic", "column", "bleed"],
    ["bleed", "column", "classic", "column"],
]
ROBOT = __import__("re").compile(r"^(mapped osm|official openstreetmap|footpaths mapped|osm trail|trail character:)|trail network \(|steepest pitch|"
                                 r"mapped along the way|marked openstreetmap|mapped by openstreetmap contributors|mapped trail\.|difficulty:|from openstreetmap|^landmark along|\w_\w", __import__("re").I)


FONT = {}  # the issue's headline face, set by render.state_guide: anton | serif | wide
# average glyph width in em for each face (caps for anton/wide; wide also has .14em tracking)
GLYPH = {"anton": 0.5, "serif": 0.52, "wide": 0.95}


def fit_pt(text, width_mm, base_pt, font="anton", lines=2):
    """Largest size up to base_pt at which `text` fits in `lines` lines of width_mm (no word broken)."""
    words = text.split()
    k = GLYPH.get(font, 0.5) * 0.3528  # mm per pt per character
    for pt in [base_pt - i for i in range(0, int(base_pt) - 9)]:
        cap = width_mm / (k * pt)  # characters per line
        if max(len(w) for w in words) > cap:
            continue
        n, cur = 1, 0
        for w in words:
            add = len(w) + (1 if cur else 0)
            if cur + add > cap:
                n, cur = n + 1, len(w)
            else:
                cur += add
        if n <= lines:
            return pt
    return 10


def commas(text):
    """'up to 3852 m with 37630 m climb' -> 'up to 3,852 m with 37,630 m climb', like the stats row."""
    return re.sub(r"(?<![\d.,])(\d{4,})(?=\s?(?:m|km)\b)", lambda m: f"{int(m.group(1)):,}", text)


def dropcap(text, raw=False):
    """A real floated first letter. WeasyPrint draws ::first-letter floats over the line below."""
    t = text if raw else esc(text)
    if not t or not t[0].isalpha():
        return t
    return f'<span class="dc">{t[0]}</span>{t[1:]}'


def plain_summary(R, c):
    bits = [f'A {R.fmt_km(c.get("km"))} { {"point to point": "one-way walk", "trail network": "network of paths"}.get((c.get("route_type") or "route").lower(), (c.get("route_type") or "route").lower())}']
    if (c.get("rise") or 0) >= 50:
        bits.append(f'between {R.fmt_m(c["max_ele"] - c["rise"])} and {R.fmt_m(c["max_ele"])}')
    elif c.get("max_ele"):
        bits.append(f'at about {R.fmt_m(c["max_ele"])}')
    s = " ".join(bits) + "."
    if c.get("hours"):
        h = c["hours"]; s += f' Allow about {max(1, round(h))} hour{"s" if round(h) > 1 else ""} of walking.'
    return s


def story_bits(R, t, c, near):
    """(pull quote, body, story box html). Prefers the trail's own text, then a nearby place's story."""
    desc = t.get("description") or ""
    if ROBOT.search(desc.strip()):
        desc = ""
    note = t.get("terrain_note") or ""
    if ROBOT.search(note):
        note = ""
    pq, body = R.pull_and_body(commas(desc or note), 200)
    if not (pq or body):
        body = plain_summary(R, c)
    box = ""
    st = R.re.sub(r"^landmark along/near this route\s*[—–-]\s*", "", t.get("story") or "", flags=R.re.I)
    if t.get("wiki_title") == "Jeju Olle Trail" and "Korea" not in str(c.get("country")): st = ""  # its sister trail in Korea, not this one
    dull = R.re.compile(r"\bpopulation\b|\bcensus\b", R.re.I)  # a district's headcount is no story
    if dull.search(st): st = ""
    near = [n for n in near if not dull.search(n.get("story") or "")]
    if st:
        box = (f'<div class="story"><h5>The story</h5><p>{esc(commas(R.trim(st, 230)))}</p>'
               f'<span>From Wikipedia{" · " + esc(t["wiki_title"]) if t.get("wiki_title") else ""} (CC BY-SA)</span></div>')
    elif near:
        n = near[0]
        box = (f'<div class="story"><h5>Nearby: {esc(n["name"])}</h5><p>{esc(commas(R.trim(n["story"], 220)))}</p>'
               f'<span>From Wikipedia (CC BY-SA)</span></div>')
    return pq, body, box


def feature_page(R, i, x, t, c, name, uri, ph, caption, layout, near, page_no):
    where = c.get("region") if c.get("region") and c["region"] != "Trail lines" else name
    where = " · ".join(w.strip() for w in where.split("/")[:2])
    u = R.trail_url(c["id"], c["name"])
    pq, body, story = story_bits(R, t, c, near)
    if x.get("hand_text"): pq, body, story = "", x["hand_text"], ""
    credit = (esc(caption) + " · " if caption else "") + R.credit_line(ph) if ph else "Shaded relief from Mapzen terrain tiles"
    foot = (f'<div class="ffoot">{R.qr(u, 14)}<p><b>Full route, GPX and live map</b><br>{esc(u.replace("https://", ""))}</p>'
            f'<p class="pg">{esc(name.lower())} — {page_no}</p></div>')
    prof = lambda w, h: (f'<div class="profile">{"<p class=ppart>The longest unbroken stretch</p>" if t.get("profile_part") else ""}'
                         f'{maps.profile_svg(t.get("profile"), w, h, compact=True)}</div>') if t.get("profile") else ""
    quote = f'<blockquote>{esc(pq)}</blockquote>' if pq else ""
    f_ = FONT.get("now", "anton")
    width = {"column": 92, "bleed": 182, "maphero": 182}.get(layout, 182)
    size = fit_pt(c["name"], width, {"column": 30, "bleed": 42}.get(layout, 38) * (0.62 if f_ == "wide" else 1), f_)
    two = GLYPH[f_] * size * .3528 * len(c["name"]) > width * .93  # a title on two lines takes its room from the height chart
    less = (14 if two else 0) + (4 if t.get("profile_part") else 0)
    title = f'<p class="kicker">{esc(where)}</p><h2 style="font-size:{size:.1f}pt!important">{esc(c["name"])}</h2>'
    if layout == "bleed":
        m, _ = R.trail_map(t, 92, 70, px_per_mm=6, cid=f"f{i}")
        return (f'<section class="page paper feature lay-bleed">'
                f'<div class="bleed"><img src="{uri}"><span class="num">{i:02d}</span>{R.stickers(t)}'
                f'<div class="btitle">{title}</div></div><p class="fcredit">{credit}</p>'
                f'<div class="inner2">{R.stats_line(c)}<div class="fcols"><div class="fmap">{m}</div><div class="ftext">{quote}<p>{esc(body)}</p>'
                f'{R.bro_tip(t)}</div></div>{story}{prof(182, (26 if story else 44) - (less if not two else 4))}{foot}</div></section>')
    if layout == "column":
        m, _ = R.trail_map(t, 182, 54, px_per_mm=6, cid=f"f{i}")
        return (f'<section class="page paper feature lay-column"><div class="ctop">'
                f'<div class="cimg"><img src="{uri}"><span class="num">{i:02d}</span><p class="fcredit">{credit}</p></div>'
                f'<div class="ctext">{title}{R.stats_line(c)}{quote}<p class="dropcap">{dropcap(body) if len(body) >= 160 else esc(body)}</p>{R.bro_tip(t)}{story}</div></div>'
                f'<div class="fmapw">{m}</div>{prof(182, 34 - less % 14)}{foot}</section>')
    if layout == "maphero":
        facts = R.facts_html(t, compact=True); nf = sum(1 + (len(v) > 32) for v in re.findall(r"<dd>(.*?)</dd>", facts)) + (1 if c.get("park") else 0) + (1 if len(c["name"]) > 34 else 0)
        tall = 0 if story or quote or len(body) > 260 else max(0, min(20, 20 - 7 * (nf - 3)))  # little to read: the map takes the room
        m, _ = R.trail_map(t, 182, 116 + tall, px_per_mm=6, cid=f"f{i}")
        return (f'<section class="page paper feature lay-map"><div class="mhero">{m}<span class="num">{i:02d}</span>{R.stickers(t)}</div>'
                f'{title}{R.stats_line(c)}<div class="fcols"><div class="ftext wide">{quote}<p>{esc(body)}</p>{story}</div>'
                f'<div class="fside">{R.bro_tip(t)}{facts}</div></div>{prof(182, 34 - less)}{foot}</section>')
    # classic
    m, _ = R.trail_map(t, 104, 80, px_per_mm=6, cid=f"f{i}")
    return (f'<section class="page paper feature">'
            f'<div class="fphoto"><img src="{uri}"><span class="num">{i:02d}</span>{R.stickers(t)}</div><p class="fcredit">{credit}</p>'
            f'{title}{R.stats_line(c)}<div class="fcols"><div class="fmap">{m}</div><div class="ftext">{quote}<p>{esc(body)}</p>'
            f'{R.bro_tip(t)}{story or R.facts_html(t, compact=True)}</div></div>{prof(182, max(14, 22 - less))}{foot}</section>')


# ------------------------------------------------------------------------------------------------
# A look for each issue: accent colours and the headline face follow the cover's story.
PALETTES = [("#B3242B", "#F2A91E"), ("#27708E", "#E9C46A"), ("#3E4129", "#E0A43A"), ("#8C2F39", "#E8BE7A"),
            ("#1F6F6A", "#F2C14E"), ("#6B3A5B", "#EBC57A"), ("#C8572B", "#F0D27A")]


def rgba(hexcol, a):
    h = hexcol.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a})"


def theme_css(edition_no, font):
    a, b = PALETTES[(edition_no * 3) % len(PALETTES)]
    head = {"serif": "font-family:DMSerif!important;letter-spacing:-.01em;text-transform:none",
            "wide": "font-family:Montserrat!important;font-weight:800!important;letter-spacing:.14em;font-size:.72em",
            }.get(font, "")
    out = f'''
.kicker,.runhead .r,.mh3,.rec h5,.mcard h5,.crest li span,.ctx .pg,table.cal tbody th b,table.acc tbody th b,.story h5{{color:{a}!important}}
.fphoto .num,.bleed .num,.cimg .num,.mhero .num{{background:{b}!important}}
.tip{{background:{b}!important}}
.ftext blockquote{{border-left-color:{b}!important}}
.ct .noimg,table.cal td.on{{background:{a}!important}}
table.cal.bars .bar{{background:{b}!important}}
.sos{{background:{a}!important}}
.back{{background:{b}!important}}
.back .bwash{{background:linear-gradient(to bottom,{b} 0%,{b} 30%,{rgba(b,.55)} 50%,{rgba(b,.12)} 66%,{rgba(b,.12)} 74%,{b} 90%,{b} 100%)}}
.story{{border-top-color:{a}!important}}
'''
    if head:
        out += f'.feature h2,.mh,.idxh,.nright h2,.trip h3,.ttx h3{{{head}}}\n'
    if font == "wide":  # letter-spaced caps run long: keep titles inside their column
        out += '.mh:not([style]),.idxh{font-size:26pt!important;line-height:1.1}.trip h3,.ttx h3{font-size:13pt!important}\n'
        out += '.nright h2{font-size:17pt!important;line-height:1.15}.edh{font-size:40pt!important}.btitle h2{font-size:30pt!important}\n'
    # a long title must never widen its column and push the page sideways
    out += '.ngrid>div{min-width:0}.nright{overflow:hidden}.nright h2,.feature h2,.mh,.edh{overflow-wrap:break-word;hyphens:manual}\n'
    return out


def editor_page(R, name, r, lst, feats, story, photo_uri, photo, theme_font):
    subs = sorted(r.get("subregions") or [], key=lambda s: -(s.get("n") or 0))
    subs = [s for s in subs if s.get("region") and s["region"] != "Trail lines" and s["region"] not in (r.get("country"), name)
            and not s["region"].lower().startswith((r.get("country") or "~").lower()) and not s["region"].lower().startswith("all of")]
    hi = max((x for x in lst if x.get("max_ele")), key=lambda x: x["max_ele"], default=None)
    cl = max((x for x in lst if x.get("rise")), key=lambda x: x["rise"], default=None)
    sc = [0] * 12
    for x in lst:
        for m in maps.best_set(x.get("best_months")):
            sc[m] += 1
    order = sorted(range(12), key=lambda m: -sc[m])[:3]
    months = [MONTHS[m] for m in sorted(order) if sc[m]]
    paras = [f'This issue covers {len(lst):,} trails, {sum(x.get("km") or 0 for x in lst):,.0f} km of walking in all.']
    if subs:
        top = subs[0]
        paras[-1] += f' The most are around {esc(top["region"])} ({top["n"]})' + (f', then {esc(subs[1]["region"])} ({subs[1]["n"]}).' if len(subs) > 1 else '.')
    if hi:
        p = f'The highest you can walk to is {R.fmt_m(hi["max_ele"])}, on {esc(hi["name"])}.'
        if cl and cl is not hi:
            p += f' The most height on one route is {R.fmt_m(cl["rise"])} from bottom to top, on {esc(cl["name"])}.'
        paras.append(p)
    if months:
        paras.append(f'Most trails here are at their best in {", ".join(months[:-1]) + " and " + months[-1] if len(months) > 1 else months[0]}. '
                     "Check each trail's page for its own months.")
    paras.append(f'We picked {len(feats)} trails for their own pages: well-known ones, ones with good photos, and a spread across the map. '
                 f'The rest are listed at the back with a box to tick. If something on a trail has changed, tell us on the website so the next issue is right.')
    if photo_uri:
        img = f'<figure class="edimg"><img src="{photo_uri}"><figcaption>{photo}</figcaption></figure>'
    else:
        rows = "".join(f'<li><i>{6 + i}</i><b>{esc(x["name"])}</b><span>{R.fmt_km(x.get("km"))}'
                       f'{" · " + R.fmt_m(x["max_ele"]) + " high" if x.get("max_ele") else ""}</span></li>' for i, x in enumerate(feats[:12]))
        img = f'<div class="edlist"><h5>In this issue</h5><ol>{rows}</ol></div>' if rows else ""
    return (f'<section class="page paper mag editor">{R.runhead(name, "from the editor")}'
            f'<p class="edkick">{esc(story["small"])}</p><h2 class="mh edh" style="font-size:{fit_pt(story["big"], 178, 64 * (0.72 if theme_font == "wide" else 1), theme_font, lines=2):.1f}pt!important">{esc(story["big"])}</h2>'
            f'<div class="edcols"><div class="edtext">{"".join(f"<p>{dropcap(p, raw=True) if i == 0 else p}</p>" for i, p in enumerate(paras))}<p class="sig">— Bro Knows A Trail</p></div>{img}</div></section>')


CSS3 = r'''
.sline b{white-space:nowrap}.sline div:last-child{flex:1.5}

.feature{overflow:hidden;break-inside:avoid}
.feature .fcols{max-height:82mm;overflow:hidden}
.lay-map .fcols{max-height:70mm}

.lay-bleed{padding:0}
.bleed{position:relative;height:118mm;overflow:hidden}
.bleed img{width:210mm;height:118mm;object-fit:cover;display:block}
.bleed .num{position:absolute;left:14mm;top:12mm;background:#F2A91E;color:#241C1A;font:30pt Disp;padding:1.6mm 3.6mm 1mm}
.bleed .stk{right:14mm}
.btitle{position:absolute;left:14mm;right:14mm;bottom:8mm;color:#F4ECD8}
.btitle .kicker{color:#F2A91E!important}
.btitle h2{color:#F4ECD8;font-size:42pt!important;margin:0}
.lay-bleed .fcredit{margin:1mm 14mm 0}
.inner2{padding:2mm 14mm 0}
.lay-bleed .fmap{width:92mm}
.lay-column .ctop{display:flex;gap:6mm;height:160mm;overflow:hidden}
.cimg{width:84mm;flex:none;position:relative}
.cimg img{width:84mm;height:152mm;object-fit:cover;display:block}
.cimg .num{position:absolute;left:0;top:0;background:#F2A91E;color:#241C1A;font:28pt Disp;padding:1.6mm 3.4mm 1mm}
.ctext{flex:1;min-width:0;font-size:7.9pt;overflow:hidden;max-height:160mm}
.ctext h2{font-size:30pt!important}
.ctext .sline{flex-wrap:wrap}.ctext .sline div{width:33%;flex:none;margin-bottom:1.5mm}
.ctext p{margin:0 0 2.6mm}
.dc{float:left;font:400 30pt/1 Disp;height:9.4mm;margin:.4mm 1.8mm 0 0;color:#241C1A}
.fmapw{margin-top:3mm}
.lay-map .mhero{position:relative}
.lay-map .mhero .num{position:absolute;left:0;top:0;background:#F2A91E;color:#241C1A;font:28pt Disp;padding:1.6mm 3.4mm 1mm}
.lay-map h2{margin-top:3mm!important}
.ftext.wide{flex:1}.fside{width:70mm;flex:none}
.story{border-top:.8mm solid #B3242B;background:rgba(255,255,255,.35);padding:2.2mm 3mm;margin:2mm 0 3mm;font-size:7.6pt}
.story h5{margin:0 0 1mm;font:800 6pt Montserrat;letter-spacing:.24em;text-transform:uppercase}
.story p{margin:0 0 1mm;font:italic 9pt/1.32 DMSerif}
.story span{font-size:5.6pt;color:#6a5b4a}
.editor .edkick{font:italic 18pt DMSerif;margin:4mm 0 0}
.editor .edh{font-size:64pt!important;line-height:.9;margin:0 0 6mm}
.edcols{display:flex;gap:8mm}
.edtext{flex:1;font:400 11.5pt/1.6 Archivo;columns:1}
.edtext .dc{font-size:42pt;height:13.6mm;margin:.6mm 2.4mm 0 0}
.edtext .sig{font:italic 13pt DMSerif;margin-top:6mm}
.edimg{width:78mm;flex:none;margin:0}
.back .bphoto{position:absolute;left:0;top:0;width:210mm;height:297mm;object-fit:cover}
.back .bwash{position:absolute;left:0;top:0;width:210mm;height:297mm}
.back h2,.back .bsub,.back .bqr,.back .bfoot,.back .bmap{position:relative;z-index:2}
.back .bmap,.back .bqr,.back .bfoot{position:absolute}
.back.withphoto .bstar{opacity:.18;z-index:1}
.edimg img{width:82mm;height:178mm;object-fit:cover;display:block}
.edimg{width:82mm!important}
.edlist{width:82mm;flex:none;border-top:.8mm solid #241C1A;padding-top:3mm}
.edlist h5{margin:0 0 3mm;font:800 6.5pt Montserrat;letter-spacing:.26em;text-transform:uppercase}
.edlist ol{list-style:none;margin:0;padding:0}
.edlist li{display:flex;align-items:baseline;gap:3mm;border-bottom:.25mm solid rgba(36,28,26,.25);padding:2.2mm 0}
.edlist li i{font:400 16pt/1 Disp;font-style:normal;width:9mm;flex:none}
.edlist li b{font:400 12pt/1.05 Disp;text-transform:uppercase;flex:1}
.edlist li span{font:600 6.5pt Archivo;color:#6a5b4a;white-space:nowrap}
.sline b.sm{font-size:.84em!important}
.edimg figcaption{font-size:5.4pt;color:#7A6A58;margin-top:1mm}
'''
