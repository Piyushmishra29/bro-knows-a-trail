"""Cover styles for the state guides (#114). Each one takes its cue from a reference on the moodboard.

all_covers(R, ctx) returns one A4 <section> per style. R is the render module (helpers), ctx the state's data.
"""
import math

import numpy as np
from PIL import Image

import film
import maps
from maps import View, esc

INK, CREAM, PAPER, MUSTARD, TOMATO, FOREST, OLIVE = "#241C1A", "#F4ECD8", "#EFE6D2", "#F2A91E", "#B3242B", "#3E4129", "#7E8C4A"


def _rings(g):
    if not g:
        return []
    return [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]


def outline_svg(view, outline, stroke, width=.5, fill="none", dash=None):
    d = "".join(maps.path_d(view, poly[0]) + "Z" for poly in _rings(outline))
    da = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{width}" stroke-linejoin="round"{da}/>'


def seal(text, size, ring_col, text_col, inner=""):
    """A round stamp with text set around the rim, one glyph at a time (WeasyPrint has no textPath)."""
    c = size / 2; r = c - size * .085; n = len(text)
    glyphs = "".join(
        f'<text x="{c + r * math.sin(math.radians(i * 360 / n)):.2f}" y="{c - r * math.cos(math.radians(i * 360 / n)):.2f}" '
        f'transform="rotate({i * 360 / n:.2f} {c + r * math.sin(math.radians(i * 360 / n)):.2f} {c - r * math.cos(math.radians(i * 360 / n)):.2f})" '
        f'text-anchor="middle" dominant-baseline="central" font-family="Montserrat" font-weight="800" font-size="{size * .052:.2f}" fill="{text_col}">{esc(ch)}</text>'
        for i, ch in enumerate(text))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}mm" height="{size}mm" viewBox="0 0 {size} {size}">'
            f'<circle cx="{c}" cy="{c}" r="{c - .4}" fill="{ring_col}"/>'
            f'<circle cx="{c}" cy="{c}" r="{c - size * .17:.2f}" fill="none" stroke="{text_col}" stroke-width=".35"/>'
            f'<circle cx="{c}" cy="{c}" r="{c - 1.6:.2f}" fill="none" stroke="{text_col}" stroke-width=".25"/>'
            f'{glyphs}{inner}</svg>')


def duotone_relief(view, dark=(36, 28, 26), light=(239, 230, 210), px_per_mm=4):
    """Ink-on-paper shaded relief, no colour: the quiet, technical Arc'teryx look."""
    z, cell = maps.dem(view, px_per_mm)
    land = z > 0.5
    span = float(np.percentile(z[land], 99) - np.percentile(z[land], 1)) if land.any() else 1000.0
    exag = float(np.clip(2500.0 / max(span, 1.0), 0.6, 6.0))  # Himalaya gets gentle shading, the Deccan gets lifted
    hs = maps._hillshade(z, cell, exag)
    land = z > 0.5
    v = np.clip((hs - 0.42) / 0.42, 0, 1) ** 0.9       # flat ground goes to paper, slopes to ink
    v = np.where(land, 0.08 + 0.92 * v, 1.0)
    d, l = np.array(dark, np.float32), np.array(light, np.float32)
    rgb = d + (l - d) * v[..., None]
    rgb = np.clip(rgb + np.random.default_rng(3).normal(0, 3.5, rgb.shape[:2])[..., None], 0, 255)
    return film.to_uri(Image.fromarray(rgb.astype(np.uint8)), q=86)


def all_covers(R, ctx, only=None):
    name, N = ctx["name"], ctx["name"].upper()
    feats, r, url = ctx["feats"], ctx["r"], ctx["url"].replace("https://", "")
    no, ed = f'No. {ctx["edition_no"]:02d}', R.EDITION
    lines3 = feats[:3]
    ph = ctx["photos"]  # graded data URIs, best first
    p0 = ph[0] if ph else None
    cred = ctx["credit"]
    high = max((x.get("max_ele") or 0 for x in r.get("list") or []), default=0)
    star_c, star_i = R.star(9, ink=False), R.star(9, ink=True)

    def tsize(text, width_mm, max_pt, per=0.48):
        return min(max_pt, width_mm * 2.835 / (per * max(len(l) for l in text.split("\n"))))

    def lines_html(cls, numbered=True):
        return f'<ol class="{cls}">' + "".join(
            f'<li>{f"<i>{i}</i>" if numbered else ""}<b>{esc(x["name"])}</b><span>{R.fmt_km(x.get("km"))}'
            f'{" · up to " + R.fmt_m(x.get("max_ele")) if x.get("max_ele") else ""} · p. {3 + i}</span></li>' for i, x in enumerate(lines3, 1)) + "</ol>"

    def bg(uri, cls="bg"):
        return f'<img class="{cls}" src="{uri}">' if uri else '<div class="bg blank"></div>'

    out = []

    # 1. Field poster: the cover we have (full-bleed photo, masthead, white outline)
    out.append(("Field poster", ctx["poster"]))

    # 2. Catalogue: Patagonia catalogue board. Paper, framed photo, big ink title, quiet index on the right.
    out.append(("Catalogue", (
        f'<section class="page paper cv2">'
        f'<div class="top">{star_i}<span>Bro Knows A Trail</span><span class="r">{esc(ed)} · {no}</span></div>'
        f'<div class="frame">{bg(ph[1] if len(ph) > 1 else p0, "ph")}</div>'
        f'<h1 style="font-size:{tsize(N, 182, 120, .5):.0f}pt">{esc(N)}</h1>'
        f'<div class="row"><p class="dek">{r["named"]:,} treks and hikes, mapped and measured. The twelve best, with maps and profiles.</p>'
        f'{lines_html("idx3")}</div><p class="cred">{cred}</p></section>')))

    # 3. Sunset '77: mustard masthead band, photo below, ink cover-line boxes and a flash.
    out.append(("Sunset '77", (
        f'<section class="page cv3">{bg(p0)}'
        f'<div class="band"><span class="kick">The trail guide for India · {no}</span>'
        f'<h1 style="font-size:{tsize(N, 186, 110, .5):.0f}pt">{esc(N)}</h1>'
        f'<span class="kick r">{esc(ed)} · free</span></div>'
        f'<div class="flash"><b>{len(feats)}</b><span>routes<br>inside</span></div>'
        + "".join(f'<div class="cl" style="top:{150 + 24 * i}mm"><b>{esc(x["name"])}</b><span>{R.fmt_km(x.get("km"))} · page {3 + i + 1}</span></div>'
                  for i, x in enumerate(lines3))
        + f'<p class="cred">{cred}</p><div class="cvfoot"><span>Bro Knows A Trail</span><span>{esc(url)}</span>{R.barcode(ctx["s"])}</div></section>')))

    # 4. Swiss: a solid block with a flush-left title on a grid, the photo below, numbers in grid cells.
    cells = [(f'{r["named"]:,}', "named routes"), (f'{r["km"]:,}', "km mapped"), (f'{high:,} m', "highest point"), (f'{r.get("parks") or 0:,}', "protected areas")]
    out.append(("Swiss grid", (
        f'<section class="page cv4"><div class="block">'
        f'<div class="grid"><span>Bro Knows A Trail</span><span>Trail guide</span><span>India</span><span>{no}</span></div>'
        f'<h1 style="font-size:{tsize(N, 186, 150, .5):.0f}pt">{esc(N)}</h1>'
        f'<div class="nums">' + "".join(f'<div><b>{v}</b><span>{k}</span></div>' for v, k in cells) + '</div></div>'
        f'<div class="lower">{bg(p0, "ph")}</div><p class="cred">{cred}</p>'
        f'<div class="foot"><span>{esc(ed)}</span><span>{esc(url)}</span></div></section>')))

    # 5. Keep it wild: a big round stamp over the photo.
    ring = f" {N} ✦ TRAIL GUIDE ✦ {r['named']} TREKS AND HIKES ✦ {ed.upper()} ✦"
    out.append(("Stamp", (
        f'<section class="page cv5">{bg(p0)}'
        f'<div class="stamp">{seal(ring, 118, MUSTARD, INK)}'
        f'<div class="in">{R.star(20, ink=True)}<h1 style="font-size:{tsize(N, 70, 52, .5):.0f}pt">{esc(N)}</h1><span>keep it wild</span></div></div>'
        f'<div class="lines">{lines_html("cl5")}</div>'
        f'<p class="cred">{cred}</p><div class="cvfoot"><span>{esc(ed)} · free edition</span><span>{esc(url)}</span>{R.barcode(ctx["s"])}</div></section>')))

    # 6. Postcard collage: taped snapshots, a postmark, "greetings from".
    snaps = (ph[1:5] if len(ph) >= 5 else ph[:4]) or []
    spots = [(-4, 14, 86, 92, 70), (5, 106, 80, 86, 66), (-3, 22, 168, 80, 60), (6, 110, 176, 78, 58)]
    snap_html = "".join(f'<div class="snap" style="left:{x}mm;top:{y}mm;width:{w}mm;height:{h}mm;transform:rotate({rot}deg)"><img src="{u}"><i class="tape"></i></div>'
                        for u, (rot, x, y, w, h) in zip(snaps, spots))
    pm = seal(f" TRAIL GUIDE · {ed.upper()} · {N} ·", 40, "none", TOMATO,
              f'<text x="20" y="21.5" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="4.2" fill="{TOMATO}">{no.upper()}</text>')
    out.append(("Postcard", (
        f'<section class="page paper cv6"><p class="greet">greetings from</p>'
        f'<h1 style="font-size:{tsize(N, 186, 130, .5):.0f}pt">{esc(N)}</h1>{snap_html}'
        f'<div class="pm">{pm}</div>'
        f'<p class="note">{r["named"]:,} treks and hikes, mapped and measured. Wish you were here.</p>'
        f'<div class="foot"><span>Bro Knows A Trail</span><span>{esc(url)}</span>{R.barcode(ctx["s"], color=INK)}</div></section>')))

    if only is not None and "Topo mono" not in only:
        return out
    # 7. Topo mono: ink-on-paper relief of the whole state, every trail in red. Small, exact type.
    view = View(ctx["ob"], 210, 297, pad=0.1)
    relief = duotone_relief(view)
    trails = "".join(R.route_layer(view, x.get("line") or [], width=1.1, casing=2.2, color=TOMATO, casing_color=PAPER) for x in r.get("list") or [])
    ol = outline_svg(view, ctx["outline"], INK, .4, dash="1.6 .8")
    out.append(("Topo mono", (
        f'<section class="page cv7"><img class="bg" src="{relief}">'
        f'<svg class="ov" xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 210 297">{ol}{trails}</svg>'
        f'<div class="tl"><span>Bro Knows A Trail — {no}</span><h1>{esc(N)}</h1><p>{r["named"]:,} trails · {r["km"]:,} km · {esc(ed)}</p></div>'
        f'<div class="br"><span>{ctx["bbox_txt"]}</span><span>{esc(url)}</span></div></section>')))

    # 8. Redwoods: a dark photo with the state drawn big in white, parks in green, title small and spaced.
    v8 = View(ctx["ob"], 150, 160, pad=0.02)
    pk = ""
    for p in ctx["parks"]:
        g = p.get("geom") or {}
        if g.get("type") in ("Polygon", "MultiPolygon"):
            pk += "".join(maps.path_d(v8, ring) + "Z" for poly in _rings(g) for ring in poly)
    dots = "".join(f'<circle cx="{v8.pt(*x["start"])[0]:.2f}" cy="{v8.pt(*x["start"])[1]:.2f}" r="2.2" fill="{MUSTARD}" stroke="{CREAM}" stroke-width=".4"/>'
                   f'<text x="{v8.pt(*x["start"])[0]:.2f}" y="{v8.pt(*x["start"])[1] + .85:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="2.3" fill="{INK}">{i}</text>'
                   for i, x in enumerate(lines3, 1) if x.get("start") and None not in x["start"])
    big = (f'<svg xmlns="http://www.w3.org/2000/svg" width="150mm" height="160mm" viewBox="0 0 150 160">'
           f'<path d="{pk}" fill="{OLIVE}" fill-opacity=".9" stroke="{CREAM}" stroke-width=".25" fill-rule="evenodd"/>'
           f'{outline_svg(v8, ctx["outline"], CREAM, .9)}{dots}</svg>')
    out.append(("Redwoods", (
        f'<section class="page cv8">{bg(ctx.get("dark") or p0)}<p class="sp">B R O &nbsp; K N O W S &nbsp; A &nbsp; T R A I L</p>'
        f'<h1>{esc(N)}</h1><p class="sub">{r["named"]:,} treks and hikes · {r.get("parks") or 0} protected areas</p>'
        f'<div class="big">{big}</div>{lines_html("cl8")}<p class="cred">{cred}</p></section>')))

    # 9. Vertical: Oakley poster. The name runs up the left edge in mustard, full height.
    out.append(("Vertical", (
        f'<section class="page cv9">{bg(p0)}'
        f'<div class="vert"><h1 style="font-size:{min(200, 280 * 2.835 / (.5 * len(N))):.0f}pt">{esc(N)}</h1></div>'
        f'<div class="side"><span>{no}</span><span>{esc(ed)}</span></div>'
        f'<div class="stack">' + "".join(f'<div><b>{v}</b><span>{k}</span></div>' for v, k in cells[:3]) + '</div>'
        f'<div class="lines">{lines_html("cl9", numbered=False)}</div>'
        f'<p class="cred">{cred}</p><div class="logo">{star_c}<span>Bro Knows A Trail</span></div></section>')))
    return out


CSS = r'''
.cv2{padding:12mm}
.cv2 .top{display:flex;align-items:center;gap:2.4mm;font:800 6.4pt Montserrat;letter-spacing:.26em;text-transform:uppercase;border-bottom:.3mm solid #241C1A;padding-bottom:2.4mm}
.cv2 .top img{width:6mm;height:6mm}.cv2 .top .r{margin-left:auto;letter-spacing:.18em}
.cv2 .frame{margin-top:5mm;height:176mm;border:.4mm solid #241C1A;padding:2.4mm;background:#F4ECD8}
.cv2 .frame .ph{width:100%;height:100%;object-fit:cover;display:block}
.cv2 h1{font-family:Disp;color:#241C1A;line-height:.86;margin:4mm 0 2mm;letter-spacing:.005em}
.cv2 .row{display:flex;gap:8mm;border-top:.3mm solid #241C1A;padding-top:3mm}
.cv2 .dek{flex:1;margin:0;font:italic 12pt/1.3 Fraunces;font-variation-settings:"SOFT" 100,"opsz" 30,"wght" 400}
.idx3{flex:1.2;margin:0;padding:0;list-style:none}
.idx3 li{display:flex;align-items:baseline;gap:2mm;border-bottom:.15mm solid #9b8b72;padding:1mm 0}
.idx3 i{font:normal 800 6.4pt Montserrat;color:#B3242B}.idx3 b{font:12pt Disp;text-transform:uppercase}
.idx3 span{margin-left:auto;font:600 5.6pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#6a5b4a;white-space:nowrap}
.cv2 .cred{position:absolute;right:12mm;bottom:5mm;font-size:5.2pt;color:#6a5b4a;margin:0}

.cv3 .bg{position:absolute;left:0;top:0;width:210mm;height:297mm;object-fit:cover}
.cv3 .band{position:absolute;left:0;top:0;width:210mm;height:74mm;background:#F2A91E;padding:7mm 12mm 0;text-align:center;border-bottom:1.6mm solid #241C1A}
.cv3 .band h1{font-family:Disp;color:#241C1A;line-height:.88;margin:1mm 0 0}
.cv3 .kick{font:800 6.4pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#241C1A}
.cv3 .kick.r{position:absolute;left:0;right:0;bottom:3.4mm;text-align:center;color:#B3242B}
.cv3 .flash{position:absolute;right:12mm;top:84mm;width:34mm;height:34mm;border-radius:50%;background:#B3242B;color:#F4ECD8;text-align:center;transform:rotate(10deg);display:flex;flex-direction:column;justify-content:center;box-shadow:0 0 0 1mm #F4ECD8}
.cv3 .flash b{font:34pt Disp;line-height:.9}.cv3 .flash span{font:800 6.6pt/1.15 Montserrat;letter-spacing:.14em;text-transform:uppercase}
.cv3 .cl{position:absolute;left:12mm;max-width:118mm;background:#241C1A;color:#F4ECD8;padding:2.6mm 4mm 2.2mm}
.cv3 .cl b{display:block;font:17pt/1 Disp;text-transform:uppercase}.cv3 .cl span{font:700 5.8pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#F2A91E}
.cv3 .cred{position:absolute;right:12mm;bottom:22mm;font-size:5.2pt;color:#DDD2B1;margin:0}

.cv4{background:#EFE6D2}
.cv4 .block{position:absolute;left:0;top:0;width:210mm;height:150mm;background:#B3242B;color:#F4ECD8;padding:10mm 12mm}
.cv4 .grid{display:flex;border-top:.35mm solid #F4ECD8;border-bottom:.35mm solid #F4ECD8}
.cv4 .grid span{flex:1;font:800 6.2pt Montserrat;letter-spacing:.2em;text-transform:uppercase;padding:1.6mm 0;border-left:.2mm solid rgba(244,236,216,.6);padding-left:2mm}
.cv4 .grid span:first-child{border-left:0;padding-left:0}
.cv4 h1{font-family:Disp;line-height:.84;margin:8mm 0 0;letter-spacing:-.005em;color:#F4ECD8}
.cv4 .nums{position:absolute;left:12mm;right:12mm;bottom:8mm;display:flex;border-top:.35mm solid #F4ECD8}
.cv4 .nums div{flex:1;padding-top:2mm}.cv4 .nums b{display:block;font:24pt Disp;line-height:1}
.cv4 .nums span{font:700 5.6pt Montserrat;letter-spacing:.2em;text-transform:uppercase}
.cv4 .lower{position:absolute;left:0;top:150mm;width:210mm;height:147mm}.cv4 .lower .ph{width:100%;height:100%;object-fit:cover;display:block}
.cv4 .cred{position:absolute;right:12mm;bottom:15mm;font-size:5.2pt;color:#F4ECD8;margin:0}
.cv4 .foot{position:absolute;left:12mm;right:12mm;bottom:7mm;display:flex;justify-content:space-between;font:800 6pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:#F4ECD8}

.cv5 .bg,.cv8 .bg,.cv9 .bg{position:absolute;left:0;top:0;width:210mm;height:297mm;object-fit:cover}
.cv5 .stamp{position:absolute;left:46mm;top:34mm;width:118mm;height:118mm;transform:rotate(-8deg)}
.cv5 .stamp svg{position:absolute;left:0;top:0}
.cv5 .in{position:absolute;left:20mm;top:22mm;width:78mm;height:74mm;text-align:center;display:flex;flex-direction:column;align-items:center;justify-content:center}
.cv5 .in h1{font-family:Disp;color:#241C1A;line-height:.9;margin:2mm 0 1mm}
.cv5 .in span{font:italic 13pt Fraunces;font-variation-settings:"SOFT" 100,"WONK" 1,"opsz" 30,"wght" 600;color:#B3242B}
.cv5 .lines{position:absolute;left:12mm;bottom:28mm;width:120mm}
.cl5,.cl8,.cl9{margin:0;padding:0;list-style:none}
.cl5 li,.cl8 li,.cl9 li{margin-top:3mm;color:#F4ECD8}
.cl5 i,.cl8 i{display:inline-block;width:5.4mm;height:5.4mm;line-height:5.4mm;text-align:center;border-radius:50%;background:#F2A91E;color:#241C1A;font:normal 800 7pt Montserrat;margin-right:2mm}
.cl5 b,.cl8 b,.cl9 b{font:17pt/1 Disp;text-transform:uppercase}
.cl5 span,.cl8 span,.cl9 span{display:block;margin:.8mm 0 0 7.6mm;font:700 5.8pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#DDD2B1}
.cl9 span{margin-left:0}
.cv5 .cred,.cv8 .cred,.cv9 .cred{position:absolute;right:12mm;bottom:21mm;font-size:5.2pt;color:#DDD2B1;margin:0}

.cv6 .greet{position:absolute;left:12mm;top:12mm;margin:0;font:30pt Shrikhand;color:#B3242B;transform:rotate(-4deg)}
.cv6 h1{position:absolute;left:12mm;right:12mm;top:28mm;font-family:Disp;color:#241C1A;line-height:.86;margin:0}
.cv6 .snap{position:absolute;background:#F7F1E3;padding:2.6mm 2.6mm 9mm;box-shadow:.8mm 1.2mm 0 rgba(36,28,26,.25)}
.cv6 .snap img{width:100%;height:100%;object-fit:cover;display:block}
.cv6 .tape{position:absolute;left:50%;top:-4mm;width:26mm;height:8mm;margin-left:-13mm;background:rgba(242,169,30,.55);transform:rotate(-3deg)}
.cv6 .pm{position:absolute;right:10mm;top:216mm;transform:rotate(-14deg)}
.cv6 .note{position:absolute;left:14mm;bottom:26mm;width:110mm;margin:0;font:italic 13pt/1.3 Fraunces;font-variation-settings:"SOFT" 100,"opsz" 30,"wght" 400}
.cv6 .foot{position:absolute;left:12mm;right:12mm;bottom:9mm;display:flex;align-items:flex-start;justify-content:space-between;border-top:.3mm solid #241C1A;padding-top:2mm;font:800 6pt Montserrat;letter-spacing:.24em;text-transform:uppercase}

.cv7 .bg{position:absolute;left:0;top:0;width:210mm;height:297mm}
.cv7 .ov{position:absolute;left:0;top:0}
.cv7 .tl{position:absolute;left:0;top:0;padding:12mm 10mm 5mm 12mm;color:#241C1A;background:#EFE6D2;border-right:.4mm solid #241C1A;border-bottom:.4mm solid #241C1A}
.cv7 .tl span{font:800 6pt Montserrat;letter-spacing:.3em;text-transform:uppercase}
.cv7 .tl h1{font:46pt Disp;line-height:1.08;margin:2mm 0 2mm;letter-spacing:.04em}
.cv7 .tl p{margin:0;font:600 7pt Montserrat;letter-spacing:.12em;text-transform:uppercase}
.cv7 .br{position:absolute;right:12mm;bottom:10mm;text-align:right;font:600 6pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#241C1A;display:flex;flex-direction:column;gap:1mm}

.cv8 .sp{position:absolute;left:0;right:0;top:12mm;text-align:center;margin:0;font:700 6.4pt Montserrat;color:#F4ECD8}
.cv8 h1{position:absolute;left:0;right:0;top:18mm;text-align:center;font:44pt Disp;letter-spacing:.32em;color:#F4ECD8;margin:0;padding-left:.32em}
.cv8 .sub{position:absolute;left:0;right:0;top:41mm;text-align:center;margin:0;font:italic 11pt Fraunces;color:#F4ECD8}
.cv8 .big{position:absolute;left:30mm;top:54mm}
.cv8 .cl8{position:absolute;left:12mm;bottom:28mm;width:120mm}

.cv9 .vert{position:absolute;left:-2mm;top:0;width:297mm;height:60mm;transform-origin:0 0;transform:translate(0,297mm) rotate(-90deg)}
.cv9 .vert h1{font-family:Disp;color:#F2A91E;line-height:.8;margin:0;padding:4mm 6mm 0;white-space:nowrap}
.cv9 .side{position:absolute;right:12mm;top:12mm;text-align:right;font:800 6.4pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#F4ECD8;display:flex;flex-direction:column;gap:1.2mm}
.cv9 .stack{position:absolute;right:12mm;top:44mm;text-align:right;color:#F4ECD8}
.cv9 .stack div{margin-bottom:3mm}.cv9 .stack b{display:block;font:30pt/1 Disp}.cv9 .stack span{font:700 5.8pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#F2A91E}
.cv9 .lines{position:absolute;right:12mm;bottom:30mm;width:100mm;text-align:right}
.cv9 .logo{position:absolute;right:12mm;bottom:10mm;display:flex;align-items:center;gap:2mm;font:800 6.4pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#F4ECD8}
.cv9 .logo img{width:6mm;height:6mm}
'''


# ---------------------------------------------------------------------------------------------
# Round two: the family Piyush liked (field poster, topo, redwoods, vertical) plus elements from
# a 1971 National Geographic cover, a North Face editorial, a torn-paper travel layout and an
# annotated Great Wall map. Only the look is borrowed: no marks or names of those brands.
import base64, io, random
from PIL import ImageDraw


def _pil(uri):
    return Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))).convert("RGB")


def _png_uri(im):
    b = io.BytesIO(); im.save(b, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def halftone(uri, ink=(62, 65, 41), paper=(239, 230, 210), cell=9, width=1400):
    """Newsprint dot screen in one colour on paper (the North Face editorial print)."""
    im = _pil(uri); im = im.resize((width, int(im.height * width / im.width)))
    g = np.asarray(im.convert("L"), np.float32) / 255
    s = 3  # draw big, shrink for smooth dots
    out = Image.new("RGB", (im.width * s, im.height * s), paper); d = ImageDraw.Draw(out)
    for y in range(0, im.height, cell):
        for x in range(0, im.width, cell):
            v = (1 - g[y:y + cell, x:x + cell].mean()) ** 1.7  # open up the shadows
            r = cell * s * 0.72 * math.sqrt(max(v, 0))
            if r > .6:
                cx, cy = (x + cell / 2) * s, (y + cell / 2) * s
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=ink)
    return film.to_uri(out.resize(im.size, Image.LANCZOS), q=90)


def circle_thumb(uri, px=360):
    im = _pil(uri); m = min(im.size)
    im = im.crop(((im.width - m) // 2, (im.height - m) // 2, (im.width + m) // 2, (im.height + m) // 2)).resize((px, px), Image.LANCZOS)
    mask = Image.new("L", (px * 3, px * 3), 0); ImageDraw.Draw(mask).ellipse([0, 0, px * 3 - 1, px * 3 - 1], fill=255)
    im.putalpha(mask.resize((px, px), Image.LANCZOS))
    return _png_uri(im)


def torn(y, w, amp, seed, step=2.2):
    """A torn-paper edge from left to right around height y (mm)."""
    rnd = random.Random(seed); pts = []; x = -2; yy = y
    while x <= w + 2:
        yy = y + max(-amp, min(amp, (yy - y) * .55 + rnd.uniform(-amp, amp)))
        pts.append((x, yy)); x += rnd.uniform(step * .5, step * 1.4)
    return pts


def _poly(pts):
    return "M" + "L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + "Z"


def more_covers(R, ctx, only=None):
    name, N = ctx["name"], ctx["name"].upper()
    feats, r, url = ctx["feats"], ctx["r"], ctx["url"].replace("https://", "")
    no_n, ed = ctx["edition_no"], R.EDITION
    ph = ctx["photos"]; p0 = ph[0] if ph else None
    cred = ctx["credit"]
    lst = r.get("list") or []
    high = max((x.get("max_ele") or 0 for x in lst), default=0)
    out = []

    def bg(uri):
        return f'<img class="bg" src="{uri}">' if uri else '<div class="bg blank"></div>'

    def route_d(view, line):
        segs = line if line and isinstance(line[0][0], (list, tuple)) else [line or []]
        return "".join(maps.path_d(view, s_) for s_ in segs if len(s_) > 1)

    # 10. Vol. band (1971 geographic cover): yellow dated strip, serif-free masthead, the state outline with
    #     the featured routes as one bold yellow line each, and a long right-hand table of contents.
    v = View(ctx["ob"], 120, 170, pad=0.02)
    rts = "".join(f'<path d="{route_d(v, x.get("line"))}" fill="none" stroke="{MUSTARD}" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>' for x in feats)
    toc = "".join(f'<li><b>{esc(x["name"])}</b><span>{R.fmt_km(x.get("km"))} · up to {R.fmt_m(x.get("max_ele"))} · {esc((x.get("region") or name).split("/")[0].strip())}</span><i>{3 + i}</i></li>'
                  for i, x in enumerate(feats[:6], 1))
    out.append(("Vol. band", (
        f'<section class="page c10">{bg(p0)}'
        f'<div class="vband"><span>Vol. 1, No. {no_n}</span><em>✦ ✦ ✦</em><span>{esc(ed)}</span></div>'
        f'<h1 style="font-size:{min(150, 186 * 2.835 / (.48 * len(N))):.0f}pt">{esc(N)}</h1>'
        f'<svg class="map" xmlns="http://www.w3.org/2000/svg" width="120mm" height="170mm" viewBox="0 0 120 170">'
        f'{outline_svg(v, ctx["outline"], CREAM, .5)}{rts}</svg>'
        f'<ol class="toc">{toc}</ol><p class="cred">{cred}</p>'
        f'<div class="cvfoot"><span>Bro Knows A Trail · the trail guide for India</span><span>{esc(url)}</span>{R.barcode(ctx["s"])}</div></section>')))

    want = lambda n: only is None or n in only
    # 11. Editorial (North Face poster): paper, giant forest quote marks, all-caps paragraph, arrows, a pill label,
    #     a circled star mark, and the photo printed as a one-colour halftone.
    ht = halftone(p0) if p0 and want("Editorial") else None
    lede = (f'{name} has {r["named"]:,} named treks and hikes on our map, {r["km"]:,} km of trail in all. '
            f'We walked the numbers on every one: distance, climb, the best months, the permits. '
            f'Twelve are worth a page of their own. The rest are listed at the back.').upper()
    out.append(("Editorial", (
        f'<section class="page paper c11">'
        f'<div class="q">“”</div><div class="brand">{R.star(16, ink=True)}<b>BRO<br>KNOWS A<br>TRAIL</b></div>'
        f'<p class="lede"><span class="qq">“</span>{esc(lede)}</p>'
        f'<div class="pill">Trail guide</div><div class="arr a1">→</div><div class="arr a2">↙</div><div class="arr a3">←</div>'
        f'<div class="ht">{f"<img src={chr(34)}{ht}{chr(34)}>" if ht else ""}</div>'
        f'<h1 style="font-size:{min(120, 186 * 2.835 / (.48 * len(N))):.0f}pt">{esc(N)}</h1>'
        f'<div class="addr">Bro Knows A Trail<br>{esc(name)}, India<br>{ctx["bbox_txt"]}<br>{esc(url)}</div>'
        f'<div class="yr">[{ed.split()[-1]}] ·</div><div class="circ">{R.star(10, ink=True)}</div>'
        f'<p class="cred">{cred}</p></section>')))

    # 12. Torn layers (travel layout): the photo shows through tears in stacked paper bands, a big sun disc,
    #     a handwritten note and a round badge, plus a row of small stat icons.
    tops = torn(118, 210, 3.2, 1); mid1 = torn(214, 210, 2.6, 2); mid2 = torn(222, 210, 2.8, 3)
    top_paper = _poly([(-2, -2), (212, -2)] + tops[::-1])
    band = _poly(mid1 + mid2[::-1])
    bottom = _poly(mid2 + [(212, 299), (-2, 299)])
    shadow = _poly([(x, y + 1.2) for x, y in tops] + [(212, -2), (-2, -2)])
    stats = [(f'{r["named"]:,}', "routes"), (f'{r["km"]:,} km', "mapped"), (f'{high:,} m', "highest"), (f'{r.get("parks") or 0}', "protected areas")]
    out.append(("Torn layers", (
        f'<section class="page c12">{bg(p0)}'
        f'<svg class="tears" xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 210 297">'
        f'<path d="{shadow}" fill="#000" fill-opacity=".18"/><path d="{top_paper}" fill="{PAPER}"/>'
        f'<path d="{band}" fill="{FOREST}"/><path d="{bottom}" fill="{PAPER}"/></svg>'
        f'<div class="sun"></div>'
        f'<div class="ttl"><span>Bro Knows A Trail · India · No. {no_n:02d}</span><h1 style="font-size:{min(110, 150 * 2.835 / (.48 * len(N))):.0f}pt">{esc(N)}</h1>'
        f'<p>{r["named"]:,} treks and hikes, mapped and measured.</p></div>'
        f'<div class="note">worth<br>the climb</div>'
        f'<div class="badge">{seal(f" FREE · TRAIL GUIDE · {ed.upper()} ·", 30, PAPER, INK, f'<text x="15" y="17" text-anchor="middle" font-family="Disp" font-size="7" fill="{TOMATO}">No.{no_n:02d}</text>')}</div>'
        f'<div class="icons">' + "".join(f'<div><b>{v_}</b><span>{k}</span></div>' for v_, k in stats) + '</div>'
        f'<div class="foot"><span>{esc(url)}</span>{R.barcode(ctx["s"], color=INK)}</div>'
        f'<p class="cred">{cred}</p></section>')))

    # 13. Annotated atlas (Great Wall map): warm relief of the state, featured trails called out to labels in
    #     the margins with leader lines, round photo thumbnails along the foot.
    va = View(ctx["ob"], 130, 205, pad=0.04)
    relief = "" if not want("Annotated atlas") else maps.map_svg(va, px_per_mm=4, contours=False, parks=ctx["parks"], park_labels=False,
                          layers="".join(R.route_layer(va, x.get("line") or [], width=.7, casing=1.3) for x in lst),
                          furniture=False, attribution=False, frame=False, cid="atl")
    marks, labels = "", ""
    pts = [(i, x, va.pt(*x["start"])) for i, x in enumerate(feats[:10], 1) if x.get("start") and None not in x["start"]]
    left = sorted([p for p in pts if p[2][0] < 65], key=lambda p: p[2][1]); right = sorted([p for p in pts if p[2][0] >= 65], key=lambda p: p[2][1])
    for side, group in (("l", left), ("r", right)):
        for k, (i, x, (px_, py_)) in enumerate(group):
            ly = 72 + k * (196 / max(len(group), 1))
            gx, gy = 40 + px_, 58 + py_  # map sits at left 40mm, top 58mm
            lx = 37 if side == "l" else 173
            marks += (f'<path d="M{gx:.1f},{gy:.1f}L{lx + (3 if side == "l" else -3):.1f},{ly:.1f}H{lx:.1f}" fill="none" stroke="{INK}" stroke-width=".22"/>'
                      f'<circle cx="{gx:.1f}" cy="{gy:.1f}" r="2" fill="{TOMATO}" stroke="{CREAM}" stroke-width=".4"/>'
                      f'<text x="{gx:.1f}" y="{gy + .75:.1f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="2.1" fill="{CREAM}">{i}</text>')
            labels += (f'<div class="lab {side}" style="top:{ly - 3:.1f}mm"><i>{i}</i><b>{esc(x["name"])}</b>'
                       f'<span>{R.fmt_km(x.get("km"))} · up to {R.fmt_m(x.get("max_ele"))}</span></div>')
    thumbs = "".join(f'<img src="{circle_thumb(u)}">' for u in (ctx.get("thumbs") or ph)[:6]) if want("Annotated atlas") else ""
    out.append(("Annotated atlas", (
        f'<section class="page paper c13"><div class="hd"><h1>{esc(N)}</h1><p>An annotated map of {r["named"]:,} treks and hikes<br>{esc(ed)} · No. {no_n:02d}</p></div>'
        f'<div class="rel">{relief}</div>'
        f'<svg class="lead" xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 210 297">{marks}</svg>{labels}'
        f'<div class="thumbs">{thumbs}</div>'
        f'<div class="foot"><span>Bro Knows A Trail</span><span>{esc(url)}</span>{R.barcode(ctx["s"], color=INK)}</div></section>')))

    # 14. Vertical+ : the vertical poster with the editorial furniture (quote mark, pill, arrows, circled mark).
    out.append(("Vertical +", (
        f'<section class="page c14">{bg(p0)}'
        f'<div class="vert"><h1 style="font-size:{min(200, 280 * 2.835 / (.5 * len(N))):.0f}pt">{esc(N)}</h1></div>'
        f'<div class="qm">“</div><p class="cap">{esc(lede[:230].rsplit(" ", 1)[0])}…</p>'
        f'<div class="pill">Trail guide · No. {no_n:02d}</div>'
        f'<div class="nums">' + "".join(f'<div><b>{v_}</b><span>{k}</span></div>' for v_, k in stats[:3]) + '</div>'
        f'<div class="arr">↙</div><ol class="cl9 lines">' + "".join(
            f'<li><b>{esc(x["name"])}</b><span>{R.fmt_km(x.get("km"))} · p. {3 + i}</span></li>' for i, x in enumerate(feats[:3], 1)) + '</ol>'
        f'<div class="circ">{R.star(9, ink=False)}</div><p class="cred">{cred}</p>'
        f'<div class="logo"><span>Bro Knows A Trail · {esc(ed)}</span></div></section>')))

    # 15. Redwoods+ : the big white outline, now with callouts from each featured start to its name.
    v8 = View(ctx["ob"], 130, 150, pad=0.02)
    pk = ""
    for p in ctx["parks"]:
        g = p.get("geom") or {}
        if g.get("type") in ("Polygon", "MultiPolygon"):
            pk += "".join(maps.path_d(v8, ring) + "Z" for poly in _rings(g) for ring in poly)
    ox, oy = 18, 62
    calls = ""; labs = ""
    for k, x in enumerate(feats[:5]):
        if not x.get("start") or None in x["start"]:
            continue
        px_, py_ = v8.pt(*x["start"]); gx, gy = ox + px_, oy + py_
        ly = 96 + k * 22
        calls += (f'<path d="M{gx:.1f},{gy:.1f}L150,{ly:.1f}H154" fill="none" stroke="{CREAM}" stroke-width=".25"/>'
                  f'<circle cx="{gx:.1f}" cy="{gy:.1f}" r="1.7" fill="{MUSTARD}" stroke="{CREAM}" stroke-width=".35"/>')
        labs += (f'<div class="lab" style="top:{ly - 3.5:.1f}mm"><b>{esc(x["name"])}</b>'
                 f'<span>{R.fmt_km(x.get("km"))} · up to {R.fmt_m(x.get("max_ele"))} · p. {4 + k}</span></div>')
    big = (f'<svg class="big" xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 210 297">'
           f'<g transform="translate({ox},{oy})"><path d="{pk}" fill="{OLIVE}" fill-opacity=".9" stroke="{CREAM}" stroke-width=".25" fill-rule="evenodd"/>'
           f'{outline_svg(v8, ctx["outline"], CREAM, .9)}</g>{calls}</svg>')
    out.append(("Redwoods +", (
        f'<section class="page c15">{bg(ctx.get("dark") or p0)}<p class="sp">B R O &nbsp; K N O W S &nbsp; A &nbsp; T R A I L &nbsp; · &nbsp; N O . {no_n:02d}</p>'
        f'<h1>{esc(N)}</h1><p class="sub">{r["named"]:,} treks and hikes · {r.get("parks") or 0} protected areas · {esc(ed)}</p>'
        f'{big}{labs}<p class="cred">{cred}</p>'
        f'<div class="cvfoot"><span>{esc(ctx["bbox_txt"])}</span><span>{esc(url)}</span>{R.barcode(ctx["s"])}</div></section>')))
    return out


CSS2 = r'''
.c10 .bg,.c12 .bg,.c14 .bg,.c15 .bg{position:absolute;left:0;top:0;width:210mm;height:297mm;object-fit:cover}
.c10 .vband{position:absolute;left:0;right:0;top:0;height:11mm;background:#F2A91E;border-bottom:.8mm double #241C1A;display:flex;align-items:center;justify-content:space-between;padding:0 10mm;font:20pt Disp;color:#241C1A;letter-spacing:.04em;text-transform:uppercase}
.c10 .vband em{font:normal 10pt Montserrat;letter-spacing:.6em}
.c10 h1{position:absolute;left:0;right:0;top:15mm;text-align:center;font-family:Disp;color:#F4ECD8;line-height:.9;letter-spacing:.02em}
.c10 .map{position:absolute;left:6mm;top:90mm}
.c10 .toc{position:absolute;right:10mm;top:92mm;width:86mm;margin:0;padding:0;list-style:none}
.c10 .toc li{position:relative;margin:0 0 4.4mm;padding-right:9mm;color:#F2A91E}
.c10 .toc b{display:block;font:15pt/1 Disp;text-transform:uppercase}
.c10 .toc span{display:block;margin-top:.7mm;font:700 5.8pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#F4ECD8}
.c10 .toc i{position:absolute;right:0;top:0;font:normal 12pt Disp;color:#F4ECD8}
.c10 .cred,.c14 .cred,.c15 .cred{position:absolute;right:12mm;bottom:21mm;font-size:5.2pt;color:#DDD2B1;margin:0}

.c11 .q{position:absolute;left:10mm;top:6mm;font:150pt/1 Disp;color:#3E4129;letter-spacing:-.06em}
.c11 .brand{position:absolute;right:12mm;top:12mm;display:flex;gap:2.4mm;align-items:flex-start;text-align:right}
.c11 .brand b{font:22pt/.86 Disp;color:#241C1A}
.c11 .lede{position:absolute;left:12mm;top:62mm;width:170mm;margin:0;font:700 7.6pt/1.3 Montserrat;letter-spacing:.04em;color:#241C1A}
.c11 .qq{font:22pt Disp;vertical-align:-5pt;margin-right:1mm}
.c11 .pill{position:absolute;left:40mm;top:88mm;border:.4mm solid #241C1A;border-radius:10mm;padding:1mm 6mm;font:800 7pt Montserrat;letter-spacing:.2em;text-transform:uppercase}
.c11 .arr{position:absolute;font:16pt Montserrat;color:#241C1A}.c11 .a1{left:12mm;top:86mm}.c11 .a2{right:22mm;top:98mm}.c11 .a3{right:16mm;top:170mm}
.c11 .ht{position:absolute;left:0;top:106mm;width:210mm;height:120mm;overflow:hidden}.c11 .ht img{width:210mm;height:120mm;object-fit:cover;display:block}
.c11 h1{position:absolute;left:10mm;right:10mm;top:226mm;font-family:Disp;color:#241C1A;line-height:.9;margin:0}
.c11 .addr{position:absolute;right:12mm;top:118mm;text-align:right;font:700 6.6pt/1.45 Montserrat;color:#F4ECD8;background:rgba(36,28,26,.55);padding:2mm 3mm}
.c11 .yr{position:absolute;right:12mm;top:58mm;font:800 7pt Montserrat;display:none}
.c11 .circ{position:absolute;right:12mm;bottom:12mm;width:16mm;height:16mm;border:.6mm solid #241C1A;border-radius:50%;display:flex;align-items:center;justify-content:center}
.c11 .cred{position:absolute;left:12mm;bottom:8mm;font-size:5.2pt;color:#6a5b4a;margin:0}

.c12 .tears{position:absolute;left:0;top:0}
.c12 .sun{position:absolute;right:14mm;top:62mm;width:62mm;height:62mm;border-radius:50%;background:#B3542F;opacity:.92}
.c12 .ttl{position:absolute;left:12mm;top:14mm;width:150mm}
.c12 .ttl span{font:800 6.2pt Montserrat;letter-spacing:.26em;text-transform:uppercase}
.c12 .ttl h1{font-family:Disp;color:#241C1A;line-height:.88;margin:2mm 0 2mm;position:relative}
.c12 .ttl p{margin:0;font:italic 12pt Fraunces;font-variation-settings:"SOFT" 100,"opsz" 30,"wght" 400}
.c12 .note{position:absolute;right:14mm;top:150mm;font:22pt/1 Shrikhand;color:#F4ECD8;transform:rotate(-8deg);text-align:right}
.c12 .badge{position:absolute;left:14mm;top:188mm;transform:rotate(-10deg)}
.c12 .icons{position:absolute;left:12mm;right:12mm;top:232mm;display:flex;border-top:.3mm solid #241C1A}
.c12 .icons div{flex:1;padding:2.4mm 0 0 2mm;border-left:.2mm solid #9b8b72}.c12 .icons div:first-child{border-left:0;padding-left:0}
.c12 .icons b{display:block;font:22pt/1 Disp;color:#241C1A}.c12 .icons span{font:700 5.8pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#6a5b4a}
.c12 .foot{position:absolute;left:12mm;right:12mm;bottom:9mm;display:flex;justify-content:space-between;align-items:flex-start;border-top:.3mm solid #241C1A;padding-top:2mm;font:800 6pt Montserrat;letter-spacing:.24em;text-transform:uppercase}
.c12 .cred{position:absolute;right:12mm;top:206mm;font-size:5.2pt;color:#DDD2B1;margin:0}

.c13 .hd{position:absolute;left:12mm;top:11mm;right:12mm;display:flex;align-items:flex-end;justify-content:space-between;border-bottom:.3mm solid #241C1A;padding-bottom:2mm}
.c13 .hd h1{font:46pt/.9 Disp;color:#241C1A;margin:0}
.c13 .hd p{margin:0;text-align:right;font:italic 9.5pt/1.3 Fraunces;color:#4a3f37}
.c13 .rel{position:absolute;left:40mm;top:58mm}
.c13 .lead{position:absolute;left:0;top:0}
.c13 .lab{position:absolute;width:30mm;font-size:6pt;line-height:1.2}
.c13 .lab.l{left:6mm;text-align:right}.c13 .lab.r{left:174mm}
.c13 .lab i{font:normal 800 6pt Montserrat;color:#B3242B;margin-right:1mm}.c13 .lab b{font:9.5pt/1 Disp;text-transform:uppercase;color:#241C1A}
.c13 .lab span{display:block;font:600 5.2pt Montserrat;letter-spacing:.1em;text-transform:uppercase;color:#6a5b4a}
.c13 .thumbs{position:absolute;left:12mm;right:12mm;top:268mm;display:flex;justify-content:center;gap:6mm}
.c13 .thumbs img{width:24mm;height:24mm}
.c13 .foot{position:absolute;left:12mm;right:12mm;bottom:-40mm}

.c14 .vert{position:absolute;left:-2mm;top:0;width:297mm;height:60mm;transform-origin:0 0;transform:translate(0,297mm) rotate(-90deg)}
.c14 .vert h1{font-family:Disp;color:#F2A91E;line-height:.8;margin:0;padding:4mm 6mm 0;white-space:nowrap}
.c14 .qm{position:absolute;right:12mm;top:4mm;font:110pt/1 Disp;color:#F2A91E}
.c14 .cap{position:absolute;left:66mm;right:12mm;top:44mm;margin:0;font:700 7pt/1.35 Montserrat;letter-spacing:.04em;color:#F4ECD8}
.c14 .pill{position:absolute;left:66mm;top:14mm;border:.4mm solid #F4ECD8;border-radius:10mm;padding:1mm 5mm;font:800 6.6pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#F4ECD8}
.c14 .nums{position:absolute;right:12mm;top:78mm;text-align:right;color:#F4ECD8}
.c14 .nums div{margin-bottom:2.6mm}.c14 .nums b{display:block;font:30pt/1 Disp}.c14 .nums span{font:700 5.8pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#F2A91E}
.c14 .arr{position:absolute;right:104mm;bottom:72mm;font:26pt Montserrat;color:#F4ECD8}
.c14 .lines{position:absolute;right:12mm;bottom:30mm;width:100mm;text-align:right}
.c14 .circ{position:absolute;right:12mm;bottom:9mm;width:13mm;height:13mm;border:.5mm solid #F4ECD8;border-radius:50%;display:flex;align-items:center;justify-content:center}
.c14 .logo{position:absolute;right:28mm;bottom:13mm;font:800 6.2pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:#F4ECD8}

.c15 .sp{position:absolute;left:0;right:0;top:12mm;text-align:center;margin:0;font:700 6.4pt Montserrat;color:#F4ECD8}
.c15 h1{position:absolute;left:0;right:0;top:18mm;text-align:center;font:44pt Disp;letter-spacing:.32em;color:#F4ECD8;margin:0;padding-left:.32em}
.c15 .sub{position:absolute;left:0;right:0;top:41mm;text-align:center;margin:0;font:italic 11pt Fraunces;color:#F4ECD8}
.c15 .big{position:absolute;left:0;top:0}
.c15 .lab{position:absolute;left:155mm;width:46mm;color:#F4ECD8}
.c15 .lab b{display:block;font:12pt/1 Disp;text-transform:uppercase}.c15 .lab span{font:700 5.4pt Montserrat;letter-spacing:.16em;text-transform:uppercase;color:#F2A91E}
'''


PICK = ["Field poster", "Vertical +", "Torn layers"]  # rotated through the series; Topo mono when a state has no photo


def chosen(R, ctx):
    return issue_cover(R, ctx)  # one composition per issue (see DECK below)


def chosen_rotation(R, ctx):
    name = "Topo mono" if not ctx["photos"] else PICK[(ctx["edition_no"] - 1) % len(PICK)]
    if name == "Field poster":
        return ctx["poster"]
    found = all_covers(R, ctx, only={name}) + (more_covers(R, ctx, only={name}) if name != "Topo mono" else [])
    return next(h for n, h in found if n == name)


# ---------------------------------------------------------------------------------------------
# One cover per issue. A magazine never prints the same cover twice: the frame (issue line, footer, barcode)
# stays, the composition changes. Each state gets its own combination of the pieces Piyush picked from the
# four favourites: base (photo / light relief / night relief / torn paper), title placement, two accents
# (sun, stamp, outline, quote + pill, script note) and an accent colour. Combinations are dealt out in a fixed
# shuffled order by issue number, so no two states share one and a re-render gives the same cover.
import itertools

ACCENT_COLS = [("#F2A91E", "#241C1A"), ("#B3242B", "#F4ECD8"), ("#B3542F", "#F4ECD8"), ("#3E4129", "#F4ECD8"), ("#27708E", "#F4ECD8")]
NOTES = ["worth the climb", "go higher", "into the hills", "start early", "the long way round", "out there",
         "find your trail", "leave no trace", "earn the view", "up and over"]
BASES = {"photo": ("top", "vertical", "bottom", "corner"), "topo": ("corner", "bottom"), "night": ("corner", "vertical"),
         "torn-low": ("top",), "torn-high": ("bottom",)}
ACCENTS = ("sun", "stamp", "outline", "quote", "note")


def _deck():
    deck = []
    for base, titles in BASES.items():
        for title in titles:
            for acc in itertools.combinations(ACCENTS, 2):
                if "outline" in acc and base != "photo":
                    continue
                if "quote" in acc and base in ("topo", "torn-low", "torn-high"):
                    continue
                if "quote" in acc and title not in ("vertical", "top"):
                    continue
                for col in range(len(ACCENT_COLS)):
                    deck.append((base, title, acc, col))
    random.Random(1971).shuffle(deck)
    # spread the bases: deal so neighbouring issues never share a base or a title placement
    out, pool = [], deck[:]
    while pool:
        last = out[-1] if out else None
        pick = next((d for d in pool if not last or (d[0] != last[0] and d[1] != last[1])), pool[0])
        out.append(pick); pool.remove(pick)
    return out


DECK = _deck()


def issue_cover(R, ctx, recipe=None):
    name, N = ctx["name"], ctx["name"].upper()
    feats, r, url = ctx["feats"], ctx["r"], ctx["url"].replace("https://", "")
    no_n, ed = ctx["edition_no"], R.EDITION
    ph = ctx["photos"]; p0 = ph[0] if ph else None
    lst = r.get("list") or []
    high = max((x.get("max_ele") or 0 for x in lst), default=0)
    base, title, acc, ci = recipe or DECK[(no_n - 1) % len(DECK)]
    if not p0 and base in ("photo", "torn-low", "torn-high"):
        base, title = ("topo", "corner") if title != "vertical" else ("night", "vertical")
        acc = tuple(a for a in acc if a not in ("outline",)) or ("stamp",)
    A, A_ink = ACCENT_COLS[ci]
    on_photo = base == "photo"
    txt = CREAM if base in ("photo", "night") else INK
    sub = "#DDD2B1" if txt == CREAM else "#6a5b4a"
    parts = []
    # ---- base
    if base == "photo":
        parts.append(f'<img class="bg" src="{p0}">')
    elif base in ("topo", "night"):
        v = View(ctx["ob"], 210, 297, pad=0.1)
        dark, light, tc, cc = ((36, 28, 26), (239, 230, 210), TOMATO, PAPER) if base == "topo" else ((236, 226, 204), (30, 24, 22), A if ci != 3 else MUSTARD, INK)
        parts.append(f'<img class="bg" src="{duotone_relief(v, dark, light)}">')
        tr = "".join(R.route_layer(v, x.get("line") or [], width=1.1, casing=2.2, color=tc, casing_color=cc) for x in lst)
        parts.append(f'<svg class="ov" xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 210 297">'
                     f'{outline_svg(v, ctx["outline"], txt, .4, dash="1.6 .8")}{tr}</svg>')
    else:
        parts.append(f'<img class="bg" src="{p0}">')
        if base == "torn-low":
            a, b = torn(118, 210, 3.2, no_n), torn(220, 210, 3, no_n + 50)
            shapes = (f'<path d="{_poly([(x, y + 1.2) for x, y in a] + [(212, -2), (-2, -2)])}" fill="#000" fill-opacity=".18"/>'
                      f'<path d="{_poly([(-2, -2), (212, -2)] + a[::-1])}" fill="{PAPER}"/><path d="{_poly(b + [(212, 299), (-2, 299)])}" fill="{PAPER}"/>'
                      f'<path d="{_poly(b + [(x, y + 5) for x, y in torn(220, 210, 2.2, no_n + 99)][::-1])}" fill="{A if ci != 0 else FOREST}"/>')
        else:
            a = torn(176, 210, 3.4, no_n)
            shapes = (f'<path d="{_poly([(x, y - 1.2) for x, y in a] + [(212, 299), (-2, 299)])}" fill="#000" fill-opacity=".18"/>'
                      f'<path d="{_poly(a + [(212, 299), (-2, 299)])}" fill="{PAPER}"/>')
        parts.append(f'<svg class="ov" xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 210 297">{shapes}</svg>')
    # ---- title
    t2 = N
    if title in ("top", "bottom") and len(N) > 11 and " " in N:
        w = N.split(); cut = min(range(1, len(w)), key=lambda k: abs(len(" ".join(w[:k])) - len(" ".join(w[k:]))))
        t2 = " ".join(w[:cut]) + "\n" + " ".join(w[cut:])
    longest = max(len(l) for l in t2.split("\n"))
    h1 = esc(t2).replace("\n", "<br>")
    kick = f'Bro Knows A Trail · Trail guide · India · No. {no_n:02d}'
    busy = set()  # zones taken: tl tr ml mr bl br top bottom left
    if title == "top":
        fs = min(150, 186 * 2.835 / (.56 * longest))
        parts.append(f'<p class="u-kick" style="top:11mm;left:0;right:0;text-align:center;color:{txt}">{kick}</p>'
                     f'<h1 class="u-t" style="top:16mm;left:0;right:0;text-align:center;color:{txt};font-size:{fs:.0f}pt">{h1}</h1>')
        busy |= {"top"}
    elif title == "bottom":
        fs = min(170, 186 * 2.835 / (.56 * longest))
        lines_n = t2.count("\n") + 1
        top_y = 262 - lines_n * fs * .3528 * .9
        parts.append(f'<h1 class="u-t" style="top:{top_y:.0f}mm;left:11mm;right:11mm;color:{txt};font-size:{fs:.0f}pt">{h1}</h1>'
                     f'<p class="u-kick" style="top:{top_y - 6:.0f}mm;left:12mm;color:{txt}">{kick}</p>')
        busy |= {"bottom", "bl", "br"}
    elif title == "vertical":
        fs = min(200, 282 * 2.835 / (.47 * len(N)))
        vcol = A if ci != 3 else (MUSTARD if base in ("photo", "night") else FOREST)
        parts.append(f'<div class="u-vt"><h1 style="color:{vcol};font-size:{fs:.0f}pt">{esc(N)}</h1></div>'
                     f'<p class="u-kick" style="top:12mm;right:12mm;text-align:right;color:{txt}">{kick}</p>')
        busy |= {"left", "tl", "ml", "bl"}
    else:  # corner panel
        fs = min(58, 120 * 2.835 / (.48 * len(N)))
        parts.append(f'<div class="u-corner"><span>{kick}</span><h1 style="font-size:{fs:.0f}pt">{esc(N)}</h1>'
                     f'<p>{r["named"]:,} trails · {r["km"]:,} km · {esc(ed)}</p></div>')
        busy |= {"tl"}
    # ---- accents
    note_txt = NOTES[(no_n * 7) % len(NOTES)]
    for a_ in acc:
        if a_ == "sun":
            if title == "top" or base == "torn-low":
                x, y, d = 120, 40 if base != "torn-low" else 62, 72
            elif title == "vertical":
                x, y, d = 128, 54, 58
            else:
                x, y, d = 118, 18, 70
            parts.insert(1, f'<div class="u-sun" style="left:{x}mm;top:{y}mm;width:{d}mm;height:{d}mm;background:{A if ci in (1, 2) else "#B3542F"}"></div>')
        elif a_ == "stamp":
            pos = "left:14mm;top:196mm" if "bl" not in busy and base != "torn-low" else ("left:14mm;top:186mm" if base == "torn-low" else "right:16mm;top:120mm")
            parts.append(f'<div class="u-bd" style="{pos}">' + seal(f" FREE · TRAIL GUIDE · {ed.upper()} ·", 34, A, A_ink,
                         f'<text x="17" y="19.2" text-anchor="middle" font-family="Disp" font-size="8" fill="{A_ink}">No.{no_n:02d}</text>') + "</div>")
        elif a_ == "outline":
            w, h = 70, 86
            pos = "right:12mm;top:112mm" if title != "bottom" else "right:12mm;top:60mm"
            vv = View(ctx["ob"], w, h, pad=.03)
            dots = "".join(f'<circle cx="{vv.pt(*x["start"])[0]:.2f}" cy="{vv.pt(*x["start"])[1]:.2f}" r="1.5" fill="{A}" stroke="{CREAM}" stroke-width=".3"/>'
                           for x in feats[:3] if x.get("start") and None not in x["start"])
            body = outline_svg(vv, ctx["outline"], CREAM, .5) if ctx["outline"] else "".join(
                R.route_layer(vv, x.get("line") or [], width=.45, casing=0, color=CREAM) for x in lst)
            parts.append(f'<div class="u-ol" style="{pos}"><svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}">{body}{dots}</svg></div>')
        elif a_ == "quote":
            lede = (f'{name} has {r["named"]:,} named treks and hikes on our map, {r["km"]:,} km of trail. '
                    f'Twelve get a page of their own.').upper()
            qpos = "left:66mm;right:12mm;top:30mm" if title == "vertical" else "left:12mm;width:110mm;top:{0}mm".format(80 if title == "top" else 30)
            parts.append(f'<div class="u-q" style="{qpos};color:{txt}"><b style="color:{A}">“</b><p>{esc(lede)}</p>'
                         f'<span class="u-pill" style="border-color:{txt}">Trail guide · No. {no_n:02d}</span></div>')
        elif a_ == "note":
            pos = "right:16mm;top:150mm" if base != "torn-high" else "right:16mm;top:120mm"
            col = CREAM if base in ("photo", "night", "torn-low", "torn-high") else TOMATO
            parts.append(f'<div class="u-note" style="{pos};color:{col}">{esc(note_txt).replace(" ", "<br>", 1)}</div>')
    # ---- contents: three routes, placed where there is room
    lines = "".join(f'<li><i style="background:{A};color:{A_ink}">{i}</i><b>{esc(x["name"])}</b><span style="color:{sub}">{R.fmt_km(x.get("km"))} · up to {R.fmt_m(x.get("max_ele"))} · p. {3 + i}</span></li>'
                    for i, x in enumerate(feats[:3], 1))
    if base == "torn-low":
        stats = [(f'{r["named"]:,}', "routes"), (f'{r["km"]:,} km', "mapped"), (f'{high:,} m', "highest"), (f'{r.get("parks") or 0}', "protected areas")]
        parts.append('<div class="u-srow">' + "".join(f'<div><b>{v_}</b><span>{k}</span></div>' for v_, k in stats) + '</div>')
        cpos, ccol = ("left:12mm;top:126mm;width:100mm", INK) if False else (None, None)
    if title == "bottom":
        cpos, ccol, al = "right:12mm;top:150mm;width:96mm", (INK if base == "topo" else CREAM), "right"
        if base == "torn-high":
            cpos = "right:12mm;top:110mm;width:96mm"
    elif title == "vertical":
        cpos, ccol, al = "right:12mm;bottom:28mm;width:110mm", txt, "right"
    elif base == "torn-low":
        cpos, ccol, al = None, None, None
    else:
        cpos, ccol, al = "left:12mm;bottom:28mm;width:120mm", txt if base != "topo" else INK, "left"
    if cpos:
        bgc = "background:rgba(239,230,210,.86);padding:2mm 3mm 3mm;" if base == "topo" else ""
        parts.append(f'<ol class="u-cl {al}" style="{cpos};color:{ccol};{bgc}">{lines}</ol>')
    # ---- the fixed frame: footer, credit, barcode
    fcol = INK if base in ("topo", "torn-low", "torn-high") else CREAM
    if on_photo or base in ("torn-low", "torn-high"):
        parts.append(f'<p class="u-cr" style="color:{"#DDD2B1" if base == "photo" else "#6a5b4a"};{"bottom:20mm" if base == "photo" else "top:206mm" if base == "torn-low" else "bottom:20mm"}">{ctx["credit"]}</p>')
    parts.append(f'<div class="u-ft" style="color:{fcol};border-color:{fcol}"><span>Bro Knows A Trail · {esc(ed)} · free edition</span>'
                 f'<span>{esc(url)}</span>{R.barcode(ctx["s"], color=fcol)}</div>')
    cls = "paper" if base in ("torn-low", "torn-high") else ""
    return f'<section class="page u {cls}">' + "".join(parts) + "</section>"


CSS4 = r'''
.u .bg{position:absolute;left:0;top:0;width:210mm;height:297mm;object-fit:cover}
.u .ov{position:absolute;left:0;top:0}
.u-kick{position:absolute;margin:0;font:800 6.4pt Montserrat;letter-spacing:.3em;text-transform:uppercase}
.u-t{position:absolute;margin:0;font-family:Disp;line-height:.9;letter-spacing:.005em}
.u-vt{position:absolute;left:-2mm;top:0;width:297mm;height:60mm;transform-origin:0 0;transform:translate(0,297mm) rotate(-90deg)}
.u-vt h1{font-family:Disp;line-height:.8;margin:0;padding:4mm 6mm 0;white-space:nowrap}
.u-corner{position:absolute;left:0;top:0;padding:12mm 10mm 5mm 12mm;color:#241C1A;background:#EFE6D2;border-right:.4mm solid #241C1A;border-bottom:.4mm solid #241C1A}
.u-corner span{font:800 5.8pt Montserrat;letter-spacing:.28em;text-transform:uppercase}
.u-corner h1{font-family:Disp;line-height:1.05;margin:2mm 0 2mm;letter-spacing:.03em}
.u-corner p{margin:0;font:600 6.6pt Montserrat;letter-spacing:.12em;text-transform:uppercase}
.u-sun{position:absolute;border-radius:50%;opacity:.92}
.u-bd{position:absolute;transform:rotate(-10deg)}
.u-ol{position:absolute}
.u-q{position:absolute}
.u-q b{display:block;font:90pt/.7 Disp;height:20mm}
.u-q p{margin:0 0 3mm;font:700 7pt/1.35 Montserrat;letter-spacing:.04em}
.u-pill{display:inline-block;border:.4mm solid;border-radius:10mm;padding:1mm 5mm;font:800 6.4pt Montserrat;letter-spacing:.2em;text-transform:uppercase}
.u-note{position:absolute;font:21pt/1 Shrikhand;transform:rotate(-8deg);text-align:right}
.u-cl{position:absolute;margin:0;padding:0;list-style:none}
.u-cl li{margin-top:2.8mm}
.u-cl i{display:inline-block;width:5mm;height:5mm;line-height:5mm;text-align:center;border-radius:50%;font:normal 800 6.6pt Montserrat;margin-right:2mm}
.u-cl b{font:16pt/1 Disp;text-transform:uppercase}
.u-cl span{display:block;margin:.7mm 0 0 7mm;font:700 5.6pt Montserrat;letter-spacing:.18em;text-transform:uppercase}
.u-cl.right{text-align:right}.u-cl.right i{display:none}.u-cl.right span{margin-left:0}
.u-srow{position:absolute;left:12mm;right:12mm;top:236mm;display:flex;border-top:.3mm solid #241C1A}
.u-srow div{flex:1;padding:2mm 0 0 2mm;border-left:.2mm solid #9b8b72}.u-srow div:first-child{border-left:0;padding-left:0}
.u-srow b{display:block;font:22pt/1 Disp;color:#241C1A}.u-srow span{font:700 5.6pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#6a5b4a}
.u-cr{position:absolute;right:12mm;margin:0;font-size:5.2pt}
.u-ft{position:absolute;left:12mm;right:12mm;bottom:8mm;display:flex;justify-content:space-between;align-items:flex-start;border-top:.3mm solid;padding-top:2mm;font:800 6pt Montserrat;letter-spacing:.24em;text-transform:uppercase}
'''
