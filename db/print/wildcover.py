"""Wild India covers: every issue its own cover.

Each park has its own story headline (small words small, the key word huge), and the cover takes one of six layouts,
chosen from the issue number and then checked against the photo, so neighbours on the shelf never look alike:

  full      the photo fills the page, the headline sits where the photo is quiet (top or bottom)
  band      the photo fills the top two thirds, a solid colour band pulled from the photo carries the headline
  journal   cream paper, the photo set in like a plate in a field notebook, the headline in serif above it
  side      the headline runs up the left edge, the photo fills the rest
  duotone   the photo printed in two inks (dark + a colour from the photo), the headline in the light ink
  frame     a thin cream rule inset round the page, the headline across the middle-bottom over the photo

Only the masthead logo and the strap line are fixed (the logo may change colour and size, never its drawing).
"""
import html
import numpy as np
from PIL import Image

import storycover as SC

esc = html.escape
CREAM, INK, MUSTARD, TOMATO = SC.CREAM, SC.INK, SC.MUSTARD, SC.TOMATO

# (small, BIG, font) per park: the story of the place, checked against its history
HEAD = {
    515: ("Kingdom of the", "RHINO", "anton"), 486: ("Where the swamp deer", "CAME BACK", "anton"),
    123: ("The tiger's", "FORT", "anton"), 813: ("Teak, tigers and", "THE JUNGLE BOOK", "serif"),
    1032: ("Tigers by the", "LAKE", "serif"), 884: ("Tigers in the", "RUINS", "anton"),
    256: ("India's first", "NATIONAL PARK", "wide"), 355: ("The last", "LIONS", "anton"),
    817: ("Elephants on the", "LAKE", "serif"), 695: ("The elephants of", "KABINI", "wide"),
    125: ("Below the", "BLUE HILLS", "serif"), 632: ("Golden langurs and", "TALL GRASS", "anton"),
    711: ("Rainforest at the", "EDGE OF INDIA", "serif"), 521: ("A sky full of", "WINGS", "serif"),
    395: ("Ghost of the", "MOUNTAINS", "wide"), 970: ("The forest that was", "SAVED", "serif"),
    366: ("Where four rivers", "BEGIN", "serif"), 1107: ("A valley in", "BLOOM", "serif"),
    943: ("On foot in", "SATPURA", "anton"), 792: ("The tigers'", "RETURN", "anton"),
    301: ("Mist over the", "TERAI", "serif"), 76: ("The monkey with a", "LION'S MANE", "serif"),
    684: ("Where three", "FORESTS MEET", "anton"), 281: ("Life in the", "DUNES", "wide"),
    1137: ("Home of the", "WILD ASS", "anton"), 935: ("A second chance for", "TIGERS", "anton"),
    862: ("Elephants of the", "GANGA", "serif"), 712: ("Where the river leaves", "THE HILLS", "serif"),
    313: ("Home of the", "NILGIRI TAHR", "wide"), 168: ("Kingdom of the", "CROCODILE", "anton"),
    973: ("The great", "SAL FOREST", "serif"), 263: ("Kashmir's", "RED DEER", "wide"),
    577: ("After seventy years,", "CHEETAHS", "anton"), 713: ("Beneath the", "GODDESS", "serif"),
}
# the animal the headline is about, when it isn't simply the park's top star
COVER_SP = {
    515: r"rhinoceros", 486: r"barasingha|swamp deer", 355: r"\blion\b", 817: r"elephant", 695: r"elephant",
    632: r"golden langur", 521: r"crane|stork|pelican|heron|eagle", 395: r"snow leopard", 943: r"sloth bear|leopard",
    792: r"\btiger\b", 301: r"barasingha|swamp deer", 76: r"lion-tailed", 1137: r"wild ass|onager|khur", 862: r"elephant",
    313: r"nilgiri tahr", 168: r"crocodile", 263: r"red deer|hangul|kashmir stag", 577: r"vulture", 935: r"\btiger\b", 281: r"bustard|chinkara|gazelle",
    366: r"monal|tragopan|goral|bharal|tahr", 1107: r"monal|bharal|tahr", 711: r"hornbill|hoolock|gibbon",
    970: r"lion-tailed", 684: r"elephant", 125: r"elephant", 256: r"elephant|\btiger\b", 712: r"hornbill|elephant",
}
# covers picked by eye from Wikimedia Commons, where no in-park iNaturalist photo tells the story
PICKED = {
 263: {
  "title": "The Last Surviving Population of Hangul",
  "page": "https://commons.wikimedia.org/wiki/File:The_Last_Surviving_Population_of_Hangul.jpg",
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/c/c5/The_Last_Surviving_Population_of_Hangul.jpg/1920px-The_Last_Surviving_Population_of_Hangul.jpg",
  "author": "Tahirshawl",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 366: {
  "title": "The old lady cottage",
  "page": "https://commons.wikimedia.org/wiki/File:The_old_lady_cottage.jpg",
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/2/24/The_old_lady_cottage.jpg/1920px-The_old_lady_cottage.jpg",
  "author": "Er.ashu.88",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 817: {
  "title": "Periyar National Park-WUS07573-Verbessert-RR",
  "page": "https://commons.wikimedia.org/wiki/File:Periyar_National_Park-WUS07573-Verbessert-RR.jpg",
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/0/0d/Periyar_National_Park-WUS07573-Verbessert-RR.jpg/1920px-Periyar_National_Park-WUS07573-Verbessert-RR.jpg",
  "author": "Rainer Halama",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 1107: {
  "title": "\"Flowers Blossom At valley of flowers Chamoli, India\" 32",
  "page": "https://commons.wikimedia.org/wiki/File:%22Flowers_Blossom_At_valley_of_flowers_Chamoli,_India%22_32.jpg",
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/5/5f/%22Flowers_Blossom_At_valley_of_flowers_Chamoli%2C_India%22_32.jpg/1920px-%22Flowers_Blossom_At_valley_of_flowers_Chamoli%2C_India%22_32.jpg",
  "author": "Naresh Chandra",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 577: {
  "title": "Chetah (i.e. cheetah) used for hunting, India LCCN2014680378",
  "page": "https://commons.wikimedia.org/wiki/File:Chetah_(i.e._cheetah)_used_for_hunting,_India_LCCN2014680378.jpg",
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/c/c8/Chetah_%28i.e._cheetah%29_used_for_hunting%2C_India_LCCN2014680378.jpg/1920px-Chetah_%28i.e._cheetah%29_used_for_hunting%2C_India_LCCN2014680378.jpg",
  "author": "Bain News Service, publisher",
  "license": "Public domain",
  "source": "Wikimedia Commons"
 },
 632: {
  "title": "Golden Langur @ Assam",
  "page": "https://commons.wikimedia.org/wiki/File:Golden_Langur_@_Assam.jpg",
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/a/aa/Golden_Langur_%40_Assam.jpg/1920px-Golden_Langur_%40_Assam.jpg",
  "author": "M.Swarnali",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 943: {
  "title": "Sloth bear in Bandhavgarh National Park May 2026 by Tisha Mukherjee 03",
  "page": "https://commons.wikimedia.org/wiki/File:Sloth_bear_in_Bandhavgarh_National_Park_May_2026_by_Tisha_Mukherjee_03.jpg",
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/e/ee/Sloth_bear_in_Bandhavgarh_National_Park_May_2026_by_Tisha_Mukherjee_03.jpg/1920px-Sloth_bear_in_Bandhavgarh_National_Park_May_2026_by_Tisha_Mukherjee_03.jpg",
  "author": "Tisha Mukherjee",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 970: {
  "title": "Malabar pit viper silent valley",
  "page": "https://commons.wikimedia.org/wiki/File:Malabar_pit_viper_silent_valley.jpg",
  "thumb": "https://upload.wikimedia.org/wikipedia/commons/4/49/Malabar_pit_viper_silent_valley.jpg",
  "author": "Chinmayisk",
  "license": "CC BY-SA 3.0",
  "source": "Wikimedia Commons"
 },
 301: {
  "title": "Swamps of Dudhwa National Park",
  "page": "https://commons.wikimedia.org/wiki/File:Swamps_of_Dudhwa_National_Park.jpg",
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/4/42/Swamps_of_Dudhwa_National_Park.jpg/1920px-Swamps_of_Dudhwa_National_Park.jpg",
  "author": "Sanjal",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 684: {
  "title": "Milky Way at Masinagudi (Unsplash)",
  "page": "https://commons.wikimedia.org/wiki/File:Milky_Way_at_Masinagudi_(Unsplash).jpg",
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/8/89/Milky_Way_at_Masinagudi_%28Unsplash%29.jpg/1920px-Milky_Way_at_Masinagudi_%28Unsplash%29.jpg",
  "author": "Shashank Acharya sheshenk",
  "license": "CC0",
  "source": "Wikimedia Commons"
 },
 711: {
  "title": "Wreathed Hornbill IMG 5504 01",
  "page": "https://commons.wikimedia.org/wiki/File:Wreathed_Hornbill_IMG_5504_01.jpg",
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/a/a6/Wreathed_Hornbill_IMG_5504_01.jpg/1920px-Wreathed_Hornbill_IMG_5504_01.jpg",
  "author": "Rohit Naniwadekar",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 }
}

# where to centre the crop of a picked photo (CSS object-position)
FOCUS = {711: "78% 40%", 970: "50% 50%"}

# cover photos seen and turned down (text in the picture, subject too small)
BANNED = {440812042, 710216528, 617216632}
FAMILIES = ["full", "band", "journal", "side", "duotone", "frame"]


LIVE = ["full", "frame"]   # band, journal, side and duotone were tried and dropped: covers stay photo-first


def family(issue, zones):
    return LIVE[issue % len(LIVE)]
    f = FAMILIES[(issue * 5 + 1) % len(FAMILIES)]
    busy = np.mean([z[0] for z in zones.values()])
    if f == "side" and min(zones[("mid", "left")][0], zones[("top", "left")][0]) > busy * 1.25:
        f = "band"          # the left edge is full of animal: don't print over it
    return f


def big_size(big, font, avail_mm, cap=150):
    words = big.split()
    if font == "serif":
        return min(cap * .8, 2.835 * avail_mm / (.5 * max(len(w) for w in words)))
    if font == "wide":
        return min(cap * .62, 2.835 * (avail_mm - 6) / ((.74 + .35) * max(len(big) if len(big) <= 12 else max(len(w) for w in words), 1)))
    return min(cap, 2.835 * (avail_mm - 2) / (.47 * (len(big) if len(big) <= 11 else max(len(w) for w in words))))


def duotone(im, dark, light):
    g = np.asarray(im.convert("L"), np.float32) / 255
    g = np.clip((g - g.mean()) * 1.25 + .5, 0, 1)[..., None]
    d = np.array(dark, np.float32); l = np.array(light, np.float32)
    return Image.fromarray((d + (l - d) * g).astype(np.uint8))


def hexrgb(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def cover(R, ctx):
    """ctx: pid, issue, short, kind, state, thumb, credit, lines [(name, note, page or None)], url, tag;
    optional series (strap label), head (small, BIG, font) and family, for books outside Wild India (the special editions)"""
    fpos_ = f' style="object-position:{FOCUS[ctx.get("pid")]}"' if ctx.get("pid") in FOCUS else ""
    pid, issue, short = ctx["pid"], ctx["issue"], ctx["short"]
    small, big, font = ctx.get("head") or HEAD.get(pid, ("The wild side of", short.upper(), "anton"))
    im = R.photo_img(ctx["thumb"], 1400) if ctx.get("thumb") else None
    zones, accent = SC.analyse(im) if im is not None else ({(r, c): (0.1, .4, np.array([60, 50, 40])) for r in ("top", "mid", "bottom")
                                                            for c in ("left", "centre", "right")}, None)
    fam = ctx.get("family") or family(issue, zones)
    where, side, _ = SC.placement(zones)
    vivid = accent and (max(hexrgb(accent)) - min(hexrgb(accent))) > 110
    strap = (f'<div class="wc-strap"><span>{esc(ctx.get("series", "Wild India"))} · No. {issue:02d}</span><span>{esc(ctx["kind"])} · {esc(ctx["state"])}</span>'
             f'<span>{esc(R.EDITION)}</span></div>')
    lines = "".join(f'<li><b>{esc(n)}</b><span>{esc(note)}{" · " if note and p else ""}{f"p.&nbsp;{p}" if p else ""}</span></li>' for n, note, p in ctx["lines"])
    credit = f'<p class="wc-cr">{ctx["credit"]}</p>' if ctx.get("credit") else ""
    foot = f'<div class="wc-ft"><span>{esc(ctx["url"].replace("https://", ""))}</span><span>{esc(ctx.get("foot", "Free field guide"))}</span></div>'

    def headline(colour, avail, align="left", cap=150, tail=True):
        fs = max(big_size(big, font, avail, cap), {"serif": 60, "wide": 34}.get(font, 50))
        cls = {"serif": "serif", "wide": "wide"}.get(font, "anton")
        return (f'<div class="wc-h {align}"><span class="sm">{esc(small)}</span>'
                f'<span class="b {cls}" style="color:{colour};font-size:{fs:.0f}pt">{esc(big)}</span>'
                + (f'<span class="tl">{esc(short)} · {esc(ctx["tag"])}</span>' if tail else "") + '</div>')

    if fam == "full" or fam == "frame":
        top = where == "top"
        bg = R.photo_uri(ctx["thumb"], 2200, vignette=.12, fade_top=.8 if top else .55, fade_bottom=.6 if top else .9)
        band_rgb = np.mean([zones[(where, c)][2] for c in ("left", "centre", "right")], 0) * .5
        hl = SC.pick_colour([accent if vivid else None, MUSTARD, CREAM], band_rgb, 5.0)
        logo = SC.logo_uri(CREAM)
        pos = "top:44mm" if top else "bottom:34mm"
        logo_html = (f'<img class="wc-logo" src="{logo}">' if (issue % 2 or not top) else f'<img class="wc-logo bot" src="{logo}">')
        if not top and "bot" in logo_html:
            logo_html = f'<img class="wc-logo" src="{logo}">'
        frame = '<div class="wc-frame"></div>' if fam == "frame" else ""
        ul = f'<ul class="wc-lines {"bottom" if top else "upper"} {"right" if side == "left" else "left"}">{lines}</ul>'
        body = (f'<img class="wc-bg" src="{bg}"{fpos_}>{frame}{strap}{logo_html}'
                f'<div class="wc-hw" style="{pos}">{headline(hl, 180, "left" if side == "left" else "right")}</div>{ul}{credit}{foot}')
        return f'<section class="page wc wcf-{fam}">{body}</section>'

    if fam == "band":
        band = accent if vivid else "#2B3A2E"
        br = hexrgb(band)
        if SC.contrast(CREAM, br) < 3.2:  # too light a colour to carry cream type: darken it
            band = "#%02X%02X%02X" % tuple(int(v * .55) for v in br)
        bg = R.photo_uri(ctx["thumb"], 2200, vignette=.1, fade_top=.6)
        hl = SC.pick_colour([MUSTARD, CREAM], hexrgb(band), 4.5)
        body = (f'<img class="wc-bg band" src="{bg}"{fpos_}>{strap}<img class="wc-logo" src="{SC.logo_uri(CREAM)}">'
                f'<div class="wc-band" style="background:{band}">{headline(hl, 120, cap=110)}<ul class="wc-lines in">{lines}</ul></div>'
                f'{credit.replace("wc-cr", "wc-cr band")}{foot}')
        return f'<section class="page wc wcf-band">{body}</section>'

    if fam == "journal":
        plate = R.photo_uri(ctx["thumb"], 1800, vignette=.08)
        body = (f'{strap.replace("wc-strap", "wc-strap ink")}<img class="wc-logo ink" src="{SC.logo_uri(INK)}">'
                f'<div class="wc-jh">{headline(TOMATO, 186, cap=120, tail=False)}</div>'
                f'<figure class="wc-plate"><img src="{plate}"></figure>'
                f'<div class="wc-jb"><p class="tl">{esc(short)} · {esc(ctx["tag"])}</p><ul class="wc-lines ink">{lines}</ul></div>'
                f'{credit.replace("wc-cr", "wc-cr ink")}{foot.replace("wc-ft", "wc-ft ink")}')
        return f'<section class="page wc wcf-journal">{body}</section>'

    if fam == "side":
        bg = R.photo_uri(ctx["thumb"], 2200, vignette=.12, fade_top=.6, fade_bottom=.75)
        hl = SC.pick_colour([accent if vivid else None, MUSTARD, CREAM], [40, 32, 28], 5.0)
        fs = max(big_size(big, font, 250, 130), 50)
        cls = {"serif": "serif", "wide": "wide"}.get(font, "anton")
        body = (f'<img class="wc-bg" src="{bg}"{fpos_}><div class="wc-sidebar"></div>{strap}<img class="wc-logo side" src="{SC.logo_uri(CREAM)}">'
                f'<div class="wc-vert"><span class="sm">{esc(small)}</span><span class="b {cls}" style="color:{hl};font-size:{fs:.0f}pt">{esc(big)}</span></div>'
                f'<div class="wc-sidetag"><p class="tl">{esc(short)} · {esc(ctx["tag"])}</p><ul class="wc-lines">{lines}</ul></div>{credit}{foot}')
        return f'<section class="page wc wcf-side">{body}</section>'

    # duotone
    light = hexrgb(accent) if vivid else hexrgb(MUSTARD)
    dark = (28, 22, 20)
    du = duotone(R.photo_img(ctx["thumb"], 2000), dark, light) if im is not None else None
    bg = R.film.to_uri(R.film.grade(du, vignette=.12, fade_top=.5, fade_bottom=.7)) if du is not None else ""
    body = (f'<img class="wc-bg" src="{bg}"{fpos_}>{strap}<img class="wc-logo" src="{SC.logo_uri(CREAM)}">'
            f'<div class="wc-hw" style="bottom:34mm">{headline(CREAM, 186)}</div>'
            f'<ul class="wc-lines upper right">{lines}</ul>{credit}{foot}')
    return f'<section class="page wc wcf-duotone">{body}</section>'


CSS = r'''
@font-face{font-family:DMSerif;src:url(file:///app/fonts/DMSerifDisplay.ttf)}
@font-face{font-family:DMSerif;font-style:italic;src:url(file:///app/fonts/DMSerifDisplay-Italic.ttf)}
.wc{position:relative;overflow:hidden;background:#241C1A;color:#F4ECD8}
.wcf-journal{background:#EFE6D2;color:#241C1A}
.wc-bg{position:absolute;left:0;top:0;width:210mm;height:297mm;object-fit:cover}
.wc-bg.band{height:200mm}
.wc-strap{position:absolute;left:12mm;right:12mm;top:7mm;display:flex;justify-content:space-between;font:700 5.6pt Montserrat;letter-spacing:.3em;text-transform:uppercase;color:#F4ECD8}
.wc-strap.ink{color:#241C1A}
.wc-logo{position:absolute;left:12mm;top:12mm;width:112mm}
.wc-logo.bot{top:auto;bottom:16mm;width:90mm}
.wc-logo.side{left:auto;right:12mm;width:84mm}
.wc-frame{position:absolute;left:6mm;top:5mm;right:6mm;bottom:5mm;border:.5mm solid rgba(244,236,216,.85)}
.wc-hw{position:absolute;left:12mm;right:12mm}
.wc-h{display:flex;flex-direction:column}
.wc-h.right{align-items:flex-end;text-align:right}
.wc-h .sm{font:italic 22pt/1 DMSerif;margin-bottom:1.4mm}
.wc-h .b{line-height:.86}
.wc-h .b.anton,.wc-vert .b.anton{font-family:Anton;letter-spacing:.005em}
.wc-h .b.serif,.wc-vert .b.serif{font-family:DMSerif;line-height:.92;letter-spacing:-.01em}
.wc-h .b.wide,.wc-vert .b.wide{font-family:Montserrat;font-weight:800;letter-spacing:.3em;margin-right:-.3em;line-height:1}
.wc-h .tl,.wc .tl{font:800 7.4pt Montserrat;letter-spacing:.28em;text-transform:uppercase;margin-top:3mm}
.wc-lines{position:absolute;margin:0;padding:0;list-style:none;width:74mm}
.wc-lines li{font:13pt/1.05 Anton;text-transform:uppercase;margin-top:2.2mm}
.wc-lines li span{display:block;font:700 5.6pt Montserrat;letter-spacing:.18em;color:#E6DCC2;margin-top:.6mm}
.wc-lines.bottom{bottom:26mm}.wc-lines.upper{top:42mm}
.wc-lines.left{left:12mm}.wc-lines.right{right:12mm;text-align:right}
.wc-lines.in{position:static;display:flex;gap:6mm;width:auto;margin-top:5mm}
.wc-lines.in li{flex:1;border-top:.4mm solid rgba(244,236,216,.6);padding-top:1.4mm;font-size:12pt}
.wc-band{position:absolute;left:0;right:0;top:200mm;bottom:0;padding:7mm 12mm 0}
.wc-band .wc-h .sm{font-size:16pt}
.wc-jh{position:absolute;left:12mm;right:12mm;top:40mm}
.wc-plate{position:absolute;left:12mm;right:12mm;top:118mm;height:130mm;margin:0;border:.4mm solid #241C1A;padding:2mm;background:#F7F0DF}
.wc-plate img{width:100%;height:100%;object-fit:cover;display:block}
.wc-jb{position:absolute;left:12mm;right:12mm;top:252mm}
.wc-jb .tl{margin:0 0 1mm;color:#B3242B}
.wc-lines.ink{position:static;display:flex;gap:6mm;width:auto}
.wc-lines.ink li{flex:1;font-size:11pt;margin-top:1mm}
.wc-lines.ink li span{color:#5a4c3e}
.wc-sidebar{position:absolute;left:0;top:0;bottom:0;width:52mm;background:linear-gradient(90deg,rgba(20,15,12,.0),rgba(20,15,12,0))}
.wc-vert{position:absolute;left:10mm;bottom:22mm;width:270mm;transform-origin:0 100%;transform:rotate(-90deg) translate(0,100%);display:flex;flex-direction:column}
.wc-vert .sm{font:italic 20pt/1 DMSerif}
.wc-sidetag{position:absolute;right:12mm;bottom:22mm;width:80mm;text-align:right}
.wc-sidetag .wc-lines{position:static;width:auto}
.wc-cr{position:absolute;right:12mm;bottom:13mm;font-size:5pt;color:#cdbfa6;max-width:90mm;text-align:right}
.wc-cr.band{color:#E6DCC2}.wc-cr.ink{color:#7A6A58}
.wc-ft{position:absolute;left:12mm;right:12mm;bottom:7mm;display:flex;justify-content:space-between;font:700 5.6pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#F4ECD8;border-top:.25mm solid rgba(244,236,216,.6);padding-top:1.4mm}
.wc-ft.ink{color:#241C1A;border-color:#241C1A}
'''
