"""One-off covers: each special edition and place book gets a cover designed for it alone.

Studied from the magazine-cover dataset (natgeo-study): one idea per cover, a single huge word that plays against the
photo, a small kicker, a tight column of cover lines, and big jumps in type scale. No yellow border, no borrowed marks;
our own logo is the masthead (recoloured only, never redrawn).

    cover(R, key, ctx) -> '<section class="page oc oc-<key>">...</section>'
    ctx: thumb, credit, lines [(big, small)], url, strap (left of the strap line), region, foot
Add CSS to the document with onecover.CSS.
"""
import html

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import storycover as SC

esc = html.escape
CREAM, INK, MUSTARD, TOMATO = "#F4ECD8", "#241C1A", "#F2A91E", "#E0452B"
PX = 8  # pixels per mm for composited covers
W, H = 210 * PX, 297 * PX
ANTON = "/app/fonts/Anton.ttf"


def fit(im, w, h, fx=.5, fy=.5):
    """Crop a PIL image to w:h around a focus point, then resize."""
    iw, ih = im.size
    if iw / ih > w / h:
        cw = int(ih * w / h); x = int(min(max(fx * iw - cw / 2, 0), iw - cw)); im = im.crop((x, 0, x + cw, ih))
    else:
        ch = int(iw * h / w); y = int(min(max(fy * ih - ch / 2, 0), ih - ch)); im = im.crop((0, y, iw, y + ch))
    return im.resize((w, h), Image.LANCZOS)


def common(R, ctx, ink=CREAM, logo_w=96, logo_left=12, logo_top=12, centred=False):
    logo = SC.logo_uri(ink)
    lg = (f'<img class="oc-logo" src="{logo}" style="width:{logo_w}mm;left:{(210 - logo_w) / 2:.1f}mm;top:{logo_top}mm">' if centred
          else f'<img class="oc-logo" src="{logo}" style="width:{logo_w}mm;left:{logo_left}mm;top:{logo_top}mm">')
    strap = (f'<div class="oc-strap" style="color:{ink}"><span>{esc(ctx["strap"])}</span><span>{esc(ctx.get("region", ""))}</span>'
             f'<span>{esc(R.EDITION)}</span></div>')
    cr = f'<p class="oc-cr" style="color:{ink}">{ctx["credit"]}</p>' if ctx.get("credit") else ""
    ft = (f'<div class="oc-ft" style="color:{ink};border-color:{ink}"><span>{esc(ctx["url"].replace("https://", ""))}</span>'
          f'<span>{esc(ctx.get("foot", "Free edition"))}</span></div>')
    return lg, strap, cr, ft


def lines_html(lines, cls=""):
    return f'<ul class="oc-lines {cls}">' + "".join(f"<li><b>{esc(a)}</b><span>{esc(b)}</span></li>" for a, b in lines) + "</ul>"


def bg(R, ctx, **kw):
    u = R.photo_uri(ctx["thumb"], 2200, **kw) if ctx.get("thumb") else ""
    pos = ctx.get("pos", "50% 50%")
    return f'<img class="oc-bg" src="{u}" style="object-position:{pos}">' if u else ""


# ---------------------------------------------------------------- the designs

def caves(R, ctx):
    """Tall hairline letters spread across the page, the cave mouth behind them."""
    lg, strap, cr, ft = common(R, ctx, logo_w=84)
    word = "".join(f"<span>{c}</span>" for c in "CAVES")
    return (f'{bg(R, ctx, vignette=.16, fade_top=.55, fade_bottom=.85)}{strap}{lg}'
            f'<p class="k" style="top:40mm">Special edition · Underground India</p>'
            f'<div class="word">{word}</div>'
            f'<div class="sub"><i>of India</i><p>Thirty-two caves cut by water, lava, monks and ice, from Meghalaya\'s rivers '
            f'underground to the frozen caves of Ladakh.</p></div>{lines_html(ctx["lines"], "right")}{cr}{ft}')


def waterfalls(R, ctx):
    """Centred masthead, a stacked deck at the foot: kicker in italic, the title in two big condensed lines."""
    lg, strap, cr, ft = common(R, ctx, logo_w=120, logo_top=14, centred=True)
    ln = "".join(f'<span><b>{esc(a)}</b> {esc(b)}</span>' for a, b in ctx["lines"])
    return (f'{bg(R, ctx, vignette=.14, fade_top=.5, fade_bottom=.92)}{strap}{lg}'
            f'<div class="deck"><i>Where the monsoon comes down</i><div class="h">Water<br>falls</div><p class="of">of India</p></div>'
            f'<div class="row">{ln}</div>{cr}{ft}')


def wildcats(R, ctx):
    """A stepped column of type beside the animal: thin small words building to two heavy ones."""
    lg, strap, cr, ft = common(R, ctx, logo_w=90)
    return (f'{bg(R, ctx, vignette=.12, fade_top=.4, fade_bottom=.6)}<div class="shade"></div>{strap}{lg}'
            f'<div class="col"><span class="t">Sixteen species</span><span class="t">one country</span>'
            f'<span class="t">from the snow line</span><span class="t">to the mangroves</span>'
            f'<span class="m">The</span><span class="b">Wild</span><span class="b">Cats</span><span class="m">of India</span></div>'
            f'{lines_html(ctx["lines"], "left")}{cr}{ft}')


def snakes(R, ctx):
    """One enormous word in the bottom corner, a short paragraph beside it."""
    lg, strap, cr, ft = common(R, ctx, logo_w=78)
    return (f'{bg(R, ctx, vignette=.14, fade_top=.45, fade_bottom=.9)}{strap}{lg}'
            f'<p class="k">Snakes of India · Special edition</p>'
            f'<div class="big">Venom</div>'
            f'<p class="para">India loses more people to snakebite than any other country. Meet the 228 species, '
            f'learn the Big Four, and walk the forests safely.</p>{lines_html(ctx["lines"], "top")}{cr}{ft}')


def fungi(R, ctx):
    """Black page; the photo is seen only through the letters."""
    lg, strap, cr, ft = common(R, ctx, logo_w=84)
    im = R.photo_img(ctx["thumb"], 2000) if ctx.get("thumb") else None
    uri = ""
    if im is not None:
        ph = R.film.grade(fit(im, W, H, .5, .45), vignette=.05)
        mask = Image.new("L", (W, 150 * PX), 0)
        f = ImageFont.truetype(ANTON, 400)
        tw = f.getbbox("FUNGI")
        txt = Image.new("L", (tw[2], tw[3]), 0); ImageDraw.Draw(txt).text((0, 0), "FUNGI", font=f, fill=255)
        txt = txt.crop(txt.getbbox()).resize((186 * PX, 150 * PX), Image.LANCZOS)  # stretched tall to fill the page
        mask.paste(txt, (0, 0))
        page = Image.new("RGB", (W, H), (20, 17, 15))
        top = 52 * PX
        crop = ph.crop((12 * PX, top, 12 * PX + 186 * PX, top + 150 * PX))
        page.paste(crop, (12 * PX, top), mask.crop((0, 0, 186 * PX, 150 * PX)))
        uri = R.film.to_uri(page, 86)
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}<p class="k">Special edition · Mycology atlas</p>'
            f'<div class="sub"><i>The hidden kingdom</i><p>Glowing mushrooms, earthstars, termite gardens and the threads that '
            f'hold a forest together: thirty-two fungi of India, and where to find them.</p></div>'
            f'{lines_html(ctx["lines"], "right")}{cr}{ft}')


def forts(R, ctx):
    """The photo cut into a battlement, the title on the black above it."""
    lg, strap, cr, ft = common(R, ctx, logo_w=84)
    im = R.photo_img(ctx["thumb"], 2000) if ctx.get("thumb") else None
    uri = ""
    if im is not None:
        top = 128 * PX
        ph = R.film.grade(fit(im, W, H - top, .5, .5), vignette=.1, fade_bottom=.8)
        mask = Image.new("L", (W, H - top), 255)
        d = ImageDraw.Draw(mask)
        merlon, gap, depth = 21 * PX, 13 * PX, 15 * PX
        x = -6 * PX
        while x < W:  # cut the crenels out of the top edge
            d.rectangle((x + merlon, 0, x + merlon + gap, depth), fill=0)
            x += merlon + gap
        page = Image.new("RGB", (W, H), (22, 18, 16))
        page.paste(ph, (0, top), mask)
        uri = R.film.to_uri(page, 86)
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
            f'<div class="t"><p class="k">Special edition · Thirty-two citadels</p><div class="h">Forts</div>'
            f'<i>of India, shaped by monsoon, desert ridge and tide</i></div>{lines_html(ctx["lines"], "bottom")}{cr}{ft}')


def volcanoes(R, ctx):
    """One very wide word across the lower third, a hairline rule and three columns under it."""
    lg, strap, cr, ft = common(R, ctx, logo_w=90)
    return (f'{bg(R, ctx, vignette=.12, fade_top=.45, fade_bottom=.92)}{strap}{lg}'
            f'<div class="t"><i>Asia\'s ring of</i><div class="h">FIRE</div><div class="rule"><span>Volcanoes of Asia</span>'
            f'<span>Special edition</span></div></div>{lines_html(ctx["lines"], "cols")}{cr}{ft}')


def mysuru(R, ctx):
    """A coloured headline, right-aligned under the masthead, with a column of lines below it."""
    lg, strap, cr, ft = common(R, ctx, logo_w=100)
    return (f'{bg(R, ctx, vignette=.12, fade_top=.62, fade_bottom=.7)}{strap}{lg}'
            f'<div class="t"><div class="h">Mysuru</div><p class="k">Weekends from the palace city</p>'
            f'<p class="d">River islands, Hoysala stone, a waterfall and two hill shrines, all within a morning\'s drive.</p></div>'
            f'{lines_html(ctx["lines"], "right")}{cr}{ft}')


def chennai(R, ctx):
    """A stepped headline at mid-right, small words stacked beside the big one; a quiet paragraph bottom-left."""
    lg, strap, cr, ft = common(R, ctx, logo_w=96)
    return (f'{bg(R, ctx, vignette=.12, fade_top=.5, fade_bottom=.7)}{strap}{lg}'
            f'<div class="t"><span class="a">Weekends</span><div class="r"><span class="s">out<br>of</span>'
            f'<span class="b">Chennai</span></div></div>'
            f'<p class="para">Rock temples on the sea, a lagoon of flamingos, a French town and a holy mountain, '
            f'all within five hours of the city.</p>{lines_html(ctx["lines"], "right")}{cr}{ft}')


def kochi(R, ctx):
    """A thin display serif, very large, over the photo; a line of italic above it."""
    lg, strap, cr, ft = common(R, ctx, logo_w=90)
    return (f'{bg(R, ctx, vignette=.14, fade_top=.45, fade_bottom=1.0)}{strap}{lg}'
            f'<div class="t"><i>Slow weekends from</i><div class="h">Kochi</div>'
            f'<p>Backwaters, a lost Roman port, a roaring waterfall and cool hills.</p></div>'
            f'{lines_html(ctx["lines"], "cols")}{cr}{ft}')


DESIGNS = {"caves-india": caves, "waterfalls-india": waterfalls, "wild-cats-india": wildcats, "snakes-india": snakes,
           "fungi-india": fungi, "forts-india": forts, "volcanoes-asia": volcanoes,
           "place-weekends-mysuru": mysuru, "place-weekends-chennai": chennai, "place-weekends-kochi": kochi}


def has(key):
    return key in DESIGNS


def cover(R, key, ctx):
    return f'<section class="page oc oc-{DESIGNS[key].__name__}">{DESIGNS[key](R, ctx)}</section>'


CSS = r'''
@font-face{font-family:Fraunces;src:url(file:///app/fonts/Fraunces.ttf) format("truetype");font-weight:100 900}
@font-face{font-family:OcSerif;src:url(file:///app/fonts/DMSerifDisplay.ttf)}
@font-face{font-family:OcSerifI;src:url(file:///app/fonts/DMSerifDisplay-Italic.ttf)}
@font-face{font-family:OcAnton;src:url(file:///app/fonts/Anton.ttf)}
.oc{position:relative;overflow:hidden;background:#171311;color:#F4ECD8}
.oc *{margin:0;padding:0}
.oc .oc-bg{position:absolute;left:0;top:0;width:210mm;height:297mm;object-fit:cover}
.oc .oc-logo{position:absolute}
.oc .oc-strap{position:absolute;left:12mm;right:12mm;top:6.5mm;display:flex;justify-content:space-between;font:700 5.4pt Montserrat;letter-spacing:.3em;text-transform:uppercase}
.oc .oc-cr{position:absolute;right:12mm;bottom:13.5mm;font:500 4.8pt Montserrat;opacity:.82;text-align:right;max-width:110mm}
.oc .oc-ft{position:absolute;left:12mm;right:12mm;bottom:7mm;border-top:.2mm solid;padding-top:1.6mm;display:flex;justify-content:space-between;font:700 5.4pt Montserrat;letter-spacing:.22em;text-transform:uppercase}
.oc .oc-lines{position:absolute;list-style:none}
.oc .oc-lines li{margin-bottom:2.6mm}
.oc .oc-lines b{display:block;font:800 11pt Archivo;font-variation-settings:"wdth" 75,"wght" 800;text-transform:uppercase;letter-spacing:.01em;line-height:1}
.oc .oc-lines span{display:block;font:500 6.6pt Montserrat;letter-spacing:.02em;margin-top:.6mm;opacity:.92}
.oc .k{position:absolute;left:12mm;font:700 6.4pt Montserrat;letter-spacing:.32em;text-transform:uppercase;color:#F2A91E}

/* caves: tall hairline letters */
.oc-caves .word{position:absolute;left:10mm;right:10mm;top:50mm;display:flex;justify-content:space-between;
  font-family:Archivo;font-variation-settings:"wdth" 62,"wght" 140;font-weight:140;font-size:290pt;line-height:.8;color:#F4ECD8}
.oc-caves .sub{position:absolute;left:12mm;bottom:26mm;width:88mm}
.oc-caves .sub i{display:block;font:normal 30pt OcSerifI;color:#F2A91E;margin-bottom:2mm}
.oc-caves .sub p{font:400 9pt/1.45 Archivo}
.oc-caves .oc-lines.right{right:12mm;bottom:26mm;width:62mm;text-align:right}

/* waterfalls: centred deck */
.oc-waterfalls .deck{position:absolute;left:0;right:0;bottom:44mm;text-align:center}
.oc-waterfalls .deck i{display:block;font:normal 19pt OcSerifI;color:#F2A91E;margin-bottom:1mm}
.oc-waterfalls .deck .h{font-family:Archivo;font-variation-settings:"wdth" 70,"wght" 800;font-weight:800;font-size:132pt;line-height:.8;letter-spacing:-.01em;color:#F4ECD8;text-transform:none}
.oc-waterfalls .deck .of{font:700 8pt Montserrat;letter-spacing:.5em;text-transform:uppercase;margin-top:3mm}
.oc-waterfalls .row{position:absolute;left:12mm;right:12mm;bottom:22mm;display:flex;justify-content:space-between;gap:5mm;border-top:.2mm solid rgba(244,236,216,.6);padding-top:2mm}
.oc-waterfalls .row span{flex:1;font:500 6.4pt Montserrat;text-align:center}
.oc-waterfalls .row b{font:800 8.4pt Archivo;font-variation-settings:"wdth" 75,"wght" 800;text-transform:uppercase;color:#F2A91E;margin-right:1mm}

/* wild cats: stepped column */
.oc-wildcats .shade{position:absolute;left:0;top:0;width:210mm;height:297mm;background:linear-gradient(90deg,rgba(18,14,12,.7) 0%,rgba(18,14,12,.35) 40%,rgba(18,14,12,0) 62%,rgba(18,14,12,0) 100%)}
.oc-wildcats .col{position:absolute;left:12mm;top:62mm;width:100mm}
.oc-wildcats .col span{display:block;color:#F4ECD8;text-transform:uppercase}
.oc-wildcats .col .t{font-family:Archivo;font-variation-settings:"wdth" 100,"wght" 200;font-size:20pt;line-height:1.02;letter-spacing:.02em}
.oc-wildcats .col .m{font-family:Archivo;font-variation-settings:"wdth" 100,"wght" 500;font-size:26pt;line-height:1;margin-top:5mm;color:#F2A91E}
.oc-wildcats .col .m+.b{margin-top:1mm}
.oc-wildcats .col .b{font-family:Archivo;font-variation-settings:"wdth" 100,"wght" 900;font-size:72pt;line-height:.86}
.oc-wildcats .col .b+.m{margin-top:2mm}
.oc-wildcats .oc-lines.left{left:12mm;bottom:24mm;width:70mm}

/* snakes: corner word */
.oc-snakes .k{top:36mm}
.oc-snakes .big{position:absolute;left:9mm;bottom:20mm;font-family:Archivo;font-variation-settings:"wdth" 62,"wght" 900;font-weight:900;font-size:205pt;line-height:.76;letter-spacing:-.02em;color:#F4ECD8}
.oc-snakes .para{position:absolute;right:12mm;bottom:92mm;width:52mm;font:500 8.4pt/1.42 Archivo}
.oc-snakes .oc-lines.top{right:12mm;top:36mm;width:56mm;text-align:right}

/* fungi: photo through the letters */
.oc-fungi .k{top:44mm}
.oc-fungi .sub{position:absolute;left:12mm;bottom:24mm;width:96mm}
.oc-fungi .sub i{display:block;font:normal 26pt OcSerifI;color:#9BE564;margin-bottom:2mm}
.oc-fungi .sub p{font:400 8.8pt/1.45 Archivo}
.oc-fungi .oc-lines.right{right:12mm;bottom:24mm;width:58mm;text-align:right}
.oc-fungi .oc-lines b{color:#9BE564}

/* forts: battlement */
.oc-forts .t{position:absolute;left:12mm;right:12mm;top:36mm}
.oc-forts .t .k{position:static;margin-bottom:2mm}
.oc-forts .t .h{font:normal 150pt/.84 OcSerif;color:#F4ECD8;letter-spacing:-.02em;text-transform:none}
.oc-forts .t i{display:block;font:normal 17pt OcSerifI;color:#E6DCC2;margin-top:2mm}
.oc-forts .oc-lines.bottom{left:12mm;right:12mm;bottom:22mm;display:flex;gap:8mm}
.oc-forts .oc-lines.bottom li{flex:1;margin:0;border-top:.5mm solid #F2A91E;padding-top:1.6mm}

/* volcanoes: wide word */
.oc-volcanoes .t{position:absolute;left:12mm;right:12mm;bottom:58mm;text-align:center}
.oc-volcanoes .t i{display:block;font:normal 22pt OcSerifI;color:#F2A91E}
.oc-volcanoes .t .h{font-family:Archivo;font-variation-settings:"wdth" 125,"wght" 900;font-weight:900;font-size:128pt;line-height:.9;letter-spacing:.14em;margin-right:-.14em;color:#F4ECD8}
.oc-volcanoes .rule{display:flex;justify-content:space-between;border-top:.3mm solid #F4ECD8;margin-top:3mm;padding-top:1.4mm;font:700 6pt Montserrat;letter-spacing:.3em;text-transform:uppercase}
.oc-volcanoes .oc-lines.cols{left:12mm;right:12mm;bottom:24mm;display:flex;gap:6mm}
.oc-volcanoes .oc-lines.cols li{flex:1;text-align:center;margin:0}

/* mysuru: coloured headline, right */
.oc-mysuru .t{position:absolute;left:12mm;top:34mm;width:120mm}
.oc-mysuru .t .h{font-family:Archivo;font-variation-settings:"wdth" 82,"wght" 900;font-weight:900;font-size:112pt;line-height:.84;color:#F2A91E;text-transform:none;letter-spacing:-.015em}
.oc-mysuru .t .k{position:static;color:#F4ECD8;margin-top:3mm}
.oc-mysuru .t .d{font:normal 12pt/1.3 OcSerifI;margin:3mm 0 0;width:82mm}
.oc-mysuru .oc-lines.right{right:12mm;bottom:24mm;width:60mm;text-align:right}
.oc-mysuru .oc-lines b{color:#F2A91E}

/* chennai: stepped headline */
.oc-chennai .t{position:absolute;right:12mm;top:96mm;text-align:right}
.oc-chennai .t .a{display:block;font-family:Archivo;font-variation-settings:"wdth" 110,"wght" 300;font-size:30pt;letter-spacing:.24em;margin-right:-.24em;text-transform:uppercase;line-height:1}
.oc-chennai .t .r{display:flex;align-items:flex-end;justify-content:flex-end;gap:2.6mm;margin-top:1mm}
.oc-chennai .t .s{font:800 12pt/1 Archivo;font-variation-settings:"wdth" 100,"wght" 800;text-transform:uppercase;text-align:right;padding-bottom:2.2mm;color:#F2A91E}
.oc-chennai .t .b{font-family:Archivo;font-variation-settings:"wdth" 68,"wght" 900;font-weight:900;font-size:104pt;line-height:.8;text-transform:uppercase}
.oc-chennai .para{position:absolute;left:12mm;bottom:24mm;width:66mm;font:normal 11pt/1.32 OcSerifI}
.oc-chennai .oc-lines.right{right:12mm;bottom:24mm;width:60mm;text-align:right}

/* kochi: thin display serif */
.oc-kochi .t{position:absolute;left:12mm;right:12mm;bottom:46mm;text-align:center}
.oc-kochi .t i{display:block;font:normal 22pt OcSerifI;color:#F4ECD8;margin-bottom:-2mm}
.oc-kochi .t .h{font-family:Fraunces;font-variation-settings:"opsz" 144,"wght" 160,"SOFT" 0;font-weight:160;font-size:186pt;line-height:.9;letter-spacing:-.03em;text-transform:none;color:#F4ECD8}
.oc-kochi .t p{font:400 9.6pt Archivo;margin-top:2mm}
.oc-kochi .oc-lines.cols{left:12mm;right:12mm;bottom:24mm;display:flex;gap:6mm;border-top:.2mm solid rgba(244,236,216,.6);padding-top:2mm}
.oc-kochi .oc-lines.cols li{flex:1;text-align:center;margin:0}
'''
