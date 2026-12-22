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
    im = R.photo_img(ctx["thumb"], 2000, True) if ctx.get("thumb") else None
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
    im = R.photo_img(ctx["thumb"], 2000, True) if ctx.get("thumb") else None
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


def lakes(R, ctx):
    """Mirror-horizon minimalist cover: light Fraunces + italic gold serif over calm upper third."""
    lg, strap, cr, ft = common(R, ctx, logo_w=104, logo_top=14, centred=True)
    return (f'{bg(R, ctx, vignette=.10, fade_top=.52, fade_bottom=.78)}{strap}{lg}'
            f'<div class="lk-head">'
            f'<div class="lk-big">Lakes</div>'
            f'<div class="lk-amp">&amp; Backwaters</div>'
            f'<div class="lk-sub"><i></i><span>Of India</span><i></i></div>'
            f'</div>'
            f'{lines_html(ctx["lines"], "cols")}{cr}{ft}')


def rivers(R, ctx):
    """Meridian left-anchored editorial cover: unobstructed gorge above, gold-ruled serif lockup bottom-left."""
    lg, strap, cr, ft = common(R, ctx, logo_w=92, logo_top=13)
    return (f'{bg(R, ctx, vignette=.12, fade_top=.44, fade_bottom=.88)}{strap}{lg}'
            f'<div class="rv-lock">'
            f'<span class="rv-k">Special edition · No. 10</span>'
            f'<div class="rv-big">RIVERS</div>'
            f'<div class="rv-it">of India</div>'
            f'<p>Thirty-two sacred confluences, Himalayan gorges and monsoon lifelines.</p>'
            f'</div>'
            f'{lines_html(ctx["lines"], "right")}{cr}{ft}')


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



# ---------------------------------------------------------------- series books with no photo of their own

# Commons photos chosen by eye for series books whose trails have no usable cover picture
PHOTOS = {
    "china-west": {"title": "Kailash-Tibet-27-Sept-2018", "page": "https://commons.wikimedia.org/wiki/File:Kailash-Tibet-27-Sept-2018.jpg",
                   "thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/2/26/Kailash-Tibet-27-Sept-2018.jpg/1920px-Kailash-Tibet-27-Sept-2018.jpg",
                   "author": "Tibetissimo", "license": "CC BY-SA 4.0", "source": "Wikimedia Commons"},
    "nepal-rukum": {"title": "Transhumance practice in Dhorpatan hunting reserve",
                    "page": "https://commons.wikimedia.org/wiki/File:Transhumance_practice_in_Dhorpatan_hunting_reserve.jpg",
                    "thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b2/Transhumance_practice_in_Dhorpatan_hunting_reserve.jpg/1920px-Transhumance_practice_in_Dhorpatan_hunting_reserve.jpg",
                    "author": "Nirojsedhai", "license": "CC BY-SA 4.0", "source": "Wikimedia Commons"},
}
FRAUNCES = "/app/fonts/Fraunces.ttf"


def behind(im, scale, fx, at, word, font, axes, colour, wy, is_sky, sky_dark=.8, fade_bottom=0.0, blend=0):
    """Photo pinned to the foot of the page with its sky carried up to the top; a huge word set in the sky,
    so whatever stands up out of the sky (a summit, a shepherd's staff) passes in front of the letters."""
    sc = W * scale / im.width
    ph = im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS)
    x = int(min(max(fx * ph.width - W * at, 0), ph.width - W))
    ph = ph.crop((x, 0, x + W, min(ph.height, H)))
    a = np.asarray(ph).astype(np.int32)
    sky = is_sky(a[..., 0], a[..., 1], a[..., 2])
    # per column, sky runs from the top down to the first solid run of land
    m = np.zeros(sky.shape, np.uint8)
    for c in range(sky.shape[1]):
        land = np.where(~sky[:, c])[0]
        y = sky.shape[0]
        for k in land:
            if (~sky[k:k + 8, c]).mean() > .8:
                y = k; break
        m[:y, c] = 255
    from PIL import ImageFilter
    mask = Image.fromarray(m).filter(ImageFilter.GaussianBlur(1.2))
    y0 = H - ph.height
    page = Image.new("RGB", (W, H))
    top = a[:10].mean(0)
    ramp = (sky_dark + (1 - sky_dark) * (np.arange(max(y0, 1)) / max(y0, 1)))[:, None, None]
    if y0 > 0:
        page.paste(Image.fromarray(np.clip(top[None] * ramp, 0, 255).astype(np.uint8)), (0, 0))
    page.paste(ph, (0, y0))
    if y0 > 0 and blend:  # melt the photo's top edge into the carried-up sky
        n = min(blend, ph.height); arr = np.asarray(page, np.float32)
        sky_row = (top[None] * ramp[-1]).astype(np.float32)[0]
        k = np.linspace(0, 1, n)[:, None, None] ** 1.5
        arr[y0:y0 + n] = sky_row[None] * (1 - k) + arr[y0:y0 + n] * k
        page = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
    if not word:
        return page, 0
    f = ImageFont.truetype(font, 600)
    if axes:
        f.set_variation_by_axes(axes)
    t = Image.new("L", (5200, 1500), 0); ImageDraw.Draw(t).text((40, 40), word, font=f, fill=255)
    t = t.crop(t.getbbox()); tw = 188 * PX; th = int(t.height * tw / t.width)
    t = t.resize((tw, th), Image.LANCZOS)
    sky_full = Image.new("L", (W, H), 255); sky_full.paste(mask, (0, y0))
    lay = Image.new("L", (W, H), 0); lay.paste(t, ((W - tw) // 2, int(wy * PX)))
    vis = Image.fromarray((np.asarray(lay, np.int32) * np.asarray(sky_full, np.int32) // 255).astype(np.uint8))
    page.paste(Image.new("RGB", (W, H), colour), (0, 0), vis)
    if fade_bottom:
        g = np.zeros((H, 1), np.float32); n = int(H * .3)
        g[-n:, 0] = np.linspace(0, fade_bottom, n) ** 1.6
        arr = np.asarray(page, np.float32) * (1 - g[..., None])
        page = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
    return page, (y0 + int(wy * PX) + th) / PX


def kailash(R, ctx):
    """The north face stands in front of its own name."""
    lg, strap, cr, ft = common(R, ctx, logo_w=92, centred=True, logo_top=14)
    im = R.photo_img(ctx["thumb"], 2000, True) if ctx.get("thumb") else None
    uri = ""
    if im is not None:
        page, _ = behind(im, 1.0, .5, .5, "KAILASH", FRAUNCES, [144, 500, 0, 0], (242, 178, 58), 164,
                         lambda r, g, b: (b > 90) & (b > r + 45) & (b > g + 12), sky_dark=.62, fade_bottom=.78)
        uri = R.film.to_uri(page, 88)
    n = ctx.get("count")
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
            f'<div class="d"><i>The holy mountain, Manasarovar and the far west of Tibet</i><p>{f"{n} trails · " if n else ""}walked clockwise</p></div>'
            f'<div class="t"><p class="k">The kora round</p></div>{lines_html(ctx["lines"], "row")}{cr}{ft}')


def rukum(R, ctx):
    """A shepherd jumps his flock across a Dhorpatan pasture; his staff cuts through the title."""
    lg, strap, cr, ft = common(R, ctx, ink="#26421D", logo_w=84, centred=True, logo_top=14)
    im = R.photo_img(ctx["thumb"], 2000, True) if ctx.get("thumb") else None
    uri = ""
    if im is not None:
        page, _ = behind(im, 1.9, .49, .62, "Rukum", FRAUNCES, [144, 900, 100, 0], (38, 66, 29), 132,
                         lambda r, g, b: (b > r + 12) & (b > g) & ((r + g + b) > 380), sky_dark=.86, fade_bottom=.7)
        uri = R.film.to_uri(page, 88)
    n = ctx.get("count")
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
            f'<div class="t"><p class="k">The quiet middle hills of</p></div>'
            f'<div class="d"><i>Shepherds, high pasture and the long ridges west of Dhorpatan</i>'
            f'<p>{f"{n} trails · " if n else ""}far western Nepal</p></div>{lines_html(ctx["lines"], "row")}'
            f'<p class="oc-cr">{ctx.get("credit", "")}</p><div class="oc-ft"><span>{esc(ctx["url"].replace("https://", ""))}</span>'
            f'<span>{esc(ctx.get("foot", "Free edition"))}</span></div>')



# ---------------------------------------------------------------- special editions, second pass (Dec 2026)

PHOTOS.update({
    "vietnam": {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/da/Fansipan_cable_car_misty_mountain_valley_Sa_Pa_Vietnam.png/1920px-Fansipan_cable_car_misty_mountain_valley_Sa_Pa_Vietnam.png", "page": "https://commons.wikimedia.org/wiki/File:Fansipan_cable_car_misty_mountain_valley_Sa_Pa_Vietnam.png", "title": "Muong Hoa valley under Fansipan, Sa Pa", "author": "Vivu Vietnam", "license": "CC BY-SA 4.0", "source": "Wikimedia Commons"},
    "tajikistan-fann": {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c8/Alaudin_Lake_in_Fann_Mountains_2.jpg/1920px-Alaudin_Lake_in_Fann_Mountains_2.jpg", "page": "https://commons.wikimedia.org/wiki/File:Alaudin_Lake_in_Fann_Mountains_2.jpg", "title": "Alaudin lakes from above, Fann mountains", "author": "Adam Harangoz\u00f3", "license": "CC BY-SA 4.0", "source": "Wikimedia Commons"},
    "tajikistan-pamir": {"thumb": "https://upload.wikimedia.org/wikipedia/commons/b/bd/Bulunkul_lake_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:Bulunkul_lake_-_panoramio.jpg", "title": "Bulunkul lake, Pamir", "author": "Raki_Man", "license": "CC BY 3.0", "source": "Wikimedia Commons"},
    "laos": {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e5/Nong_Khiaw_pano%282%29.jpg/1920px-Nong_Khiaw_pano%282%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Nong_Khiaw_pano(2).jpg", "title": "The Nam Ou at Nong Khiaw", "author": "Ekrem Canli", "license": "CC BY-SA 4.0", "source": "Wikimedia Commons"},
    "mongolia": {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e2/Gobi_Desert%2C_Mongolia_%2835132070010%29.jpg/1920px-Gobi_Desert%2C_Mongolia_%2835132070010%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:Gobi_Desert,_Mongolia_(35132070010).jpg", "title": "Camels in the Gobi", "author": "Christopher Michel from San Francisco, USA", "license": "CC BY 2.0", "source": "Wikimedia Commons"},
    "surf-india-west": {"thumb": "/app/data/surf-india-west-cover-own.jpg", "page": "", "title": "Dropping in, west coast", "author": "Bro Knows A Spot", "license": "All rights reserved", "source": "Bro Knows A Spot"},
    "surf-india-east": {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e3/Ecstactic_moment.jpg/1920px-Ecstactic_moment.jpg", "page": "https://commons.wikimedia.org/wiki/File:Ecstactic_moment.jpg", "title": "Fishing boat at dawn, Bay of Bengal", "author": "VinodJ", "license": "CC BY-SA 4.0", "source": "Wikimedia Commons"},
    "caves-india": {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/37/Borra_caves_at_Araku_%2825%29.JPG/1920px-Borra_caves_at_Araku_%2825%29.JPG", "page": "https://commons.wikimedia.org/wiki/File:Borra_caves_at_Araku_(25).JPG", "title": "Skylight of the Borra Caves, Araku", "author": "Bhaskaranaidu", "license": "CC BY-SA 3.0", "source": "Wikimedia Commons"},
    "rivers-india": {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/5a/VKdevpryag2.jpg/1920px-VKdevpryag2.jpg", "page": "https://commons.wikimedia.org/wiki/File:VKdevpryag2.jpg", "title": "Bhagirathi meets Alaknanda, Devprayag", "author": "ViGA", "license": "CC BY-SA 4.0", "source": "Wikimedia Commons"},
    "lakes-backwaters-india": {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/30/Pangong_Lake_-_panoramio.jpg/1920px-Pangong_Lake_-_panoramio.jpg", "page": "https://commons.wikimedia.org/wiki/File:Pangong_Lake_-_panoramio.jpg", "title": "Pangong Lake", "author": "tushlalsan", "license": "CC BY 3.0", "source": "Wikimedia Commons"},
    "forts-india": {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/da/Kumbalgarh_fort_from_a_distance.JPG/1920px-Kumbalgarh_fort_from_a_distance.JPG", "page": "https://commons.wikimedia.org/wiki/File:Kumbalgarh_fort_from_a_distance.JPG", "title": "Kumbalgarh fort from a distance", "page": "https://commons.wikimedia.org/wiki/File:Kumbalgarh_fort_from_a_distance.jpg", "author": "Uncle Alf", "license": "CC BY-SA 4.0", "source": "Wikimedia Commons"},
    "glaciers-himalaya": {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f8/Iss069e060266.jpg/1920px-Iss069e060266.jpg", "page": "https://commons.wikimedia.org/wiki/File:Iss069e060266.jpg", "title": "Glaciers of the Karakoram from the International Space Station", "author": "NASA Johnson Space Center", "license": "Public domain", "source": "Wikimedia Commons"},
    "fungi-india": {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/ee/Fungus_DSCN9792.jpg/1920px-Fungus_DSCN9792.jpg", "page": "https://commons.wikimedia.org/wiki/File:Fungus_DSCN9792.jpg", "title": "Bridal Veil Stinkhorn (Phallus indusiatus), Mazhapula, Kerala", "author": "Karthikeyan181189",
                    "license": "CC BY-SA 4.0", "source": "Wikimedia Commons"},
})
DMSERIF, DMSERIF_I = "/app/fonts/DMSerifDisplay.ttf", "/app/fonts/DMSerifDisplay-Italic.ttf"


def _fade(page, top=0.0, bottom=0.0, frac=.3):
    a = np.asarray(page, np.float32); n = int(H * frac); g = np.zeros((H, 1), np.float32)
    if bottom: g[-n:, 0] = np.linspace(0, bottom, n) ** 1.6
    if top: g[:n, 0] = np.maximum(g[:n, 0], np.linspace(top, 0, n) ** 1.6)
    return Image.fromarray((a * (1 - g[..., None])).clip(0, 255).astype(np.uint8))


def forts2(R, ctx):
    """Kumbhalgarh's palace and ramparts stand up into the title."""
    lg, strap, cr, ft = common(R, ctx, ink="#2A1A14", logo_w=84, centred=True, logo_top=14)
    im = R.photo_img(ctx["thumb"], 2000, True) if ctx.get("thumb") else None
    uri = ""
    if im is not None:
        page, _ = behind(im, 1.4, .44, .62, "Forts", DMSERIF, None, (158, 42, 30), 117,
                         lambda r, g, b: (b > 120) & (b > r + 40) & (b > g + 8), sky_dark=.9, fade_bottom=.82)
        uri = R.film.to_uri(page, 88)
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
            f'<div class="d"><i>Thirty-two citadels of stone, desert ridge and tide</i><p>Special edition · Kumbhalgarh, Rajasthan</p></div>'
            f'<div class="t"><p class="k">The walls of India</p></div>{lines_html(ctx["lines"], "row")}'
            f'<p class="oc-cr" style="color:#F4ECD8">{ctx.get("credit", "")}</p><div class="oc-ft" style="color:#F4ECD8;border-color:#F4ECD8">'
            f'<span>{esc(ctx["url"].replace("https://", ""))}</span><span>{esc(ctx.get("foot", ""))}</span></div>')


def glaciers2(R, ctx):
    """Baltoro from the air, its moraines running at the reader; one word in the white sky above."""
    lg, strap, cr, ft = common(R, ctx, ink="#10293A", logo_w=84, centred=True, logo_top=14)
    im = R.photo_img(ctx["thumb"], 2000, True) if ctx.get("thumb") else None
    uri = ""
    if im is not None:
        page, _ = behind(im, 1.0, .5, .5, None, None, None, None, 0, lambda r, g, b: r > 9999, sky_dark=1.0)
        page = _fade(page, bottom=.9, frac=.34)
        uri = R.film.to_uri(page, 88)
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
            f'<div class="t"><p class="k">Rivers of</p><div class="h">ICE</div>'
            f'<i>The great glaciers of the Himalaya and the Karakoram</i></div>{lines_html(ctx["lines"], "row")}'
            f'<p class="oc-cr" style="color:#F4ECD8">{ctx.get("credit", "")}</p><div class="oc-ft" style="color:#F4ECD8;border-color:#F4ECD8">'
            f'<span>{esc(ctx["url"].replace("https://", ""))}</span><span>{esc(ctx.get("foot", ""))}</span></div>')


def fungi2(R, ctx):
    """A bridal-veil stinkhorn from Kerala; the title glows behind its lace and shows through the holes."""
    lg, strap, cr, ft = common(R, ctx, logo_w=84, centred=True, logo_top=14)
    im = R.photo_img(ctx["thumb"], 2000, True) if ctx.get("thumb") else None
    uri = ""
    if im is not None:
        ph = fit(im.convert("RGB"), W, H, .5, .55)
        lum = np.asarray(ph.convert("L"), np.float32)
        dark = np.clip((150 - lum) / 50, 0, 1)  # 1 where dark (holes, forest floor), 0 on the white lace
        f = ImageFont.truetype(DMSERIF_I, 600)
        t = Image.new("L", (3600, 1200), 0); ImageDraw.Draw(t).text((40, 40), "Fungi", font=f, fill=255)
        t = t.crop(t.getbbox()); tw = 196 * PX; th = int(t.height * tw / t.width); t = t.resize((tw, th), Image.LANCZOS)
        lay = np.zeros((H, W), np.float32); y = 112 * PX
        lay[y:y + th, (W - tw) // 2:(W - tw) // 2 + tw] = np.asarray(t, np.float32) / 255
        a = lay * dark
        base = np.asarray(_fade(ph, top=.75, bottom=.85, frac=.28), np.float32)
        glow = np.array([155, 229, 100], np.float32)
        out = base * (1 - a[..., None] * .96) + glow * a[..., None] * .96
        uri = R.film.to_uri(Image.fromarray(out.clip(0, 255).astype(np.uint8)), 88)
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
            f'<div class="d"><p class="k">The hidden kingdom</p><i>Glowing mushrooms, veiled stinkhorns and the threads that hold a forest together</i></div>'
            f'{lines_html(ctx["lines"], "row")}{cr}{ft}')



# ---------------------------------------------------------------- water and stone, third pass (Dec 2026)

def brand_ttf(name):
    """The brand's woff2 fonts as TTF files PIL can draw with (converted once per container)."""
    import os
    out = f"/tmp/{name}.ttf"
    if not os.path.exists(out):
        from fontTools.ttLib import TTFont
        f = TTFont(f"/brand/{name}.woff2"); f.flavor = None; f.save(out)
    return out


def archivo(size, wdth=100, wght=400):
    f = ImageFont.truetype(brand_ttf("archivo"), size)
    try:
        axes = {a["name"].decode() if isinstance(a["name"], bytes) else a["name"]: a for a in f.get_variation_axes()}
        f.set_variation_by_axes([wght if "eight" in n else wdth for n in axes])
    except Exception:
        pass
    return f


def word_img(word, font, width_mm, track=0.0):
    """A word drawn white on black, cropped and scaled to width_mm; track spaces letters (fraction of the size)."""
    big = Image.new("L", (6000, 1400), 0); d = ImageDraw.Draw(big); x = 40
    for ch in word:
        d.text((x, 60), ch, font=font, fill=255); x += font.getlength(ch) + track * font.size
    big = big.crop(big.getbbox()); w = int(width_mm * PX)
    return big.resize((w, int(big.height * w / big.width)), Image.LANCZOS)


def lakes(R, ctx):
    """Pangong in a dead calm: the title rests on the waterline and the lake gives it back, rippled."""
    lg, strap, cr, ft = common(R, ctx, logo_w=84, centred=True, logo_top=14)
    im = R.photo_img(ctx["thumb"], 2000, True) if ctx.get("thumb") else None
    uri = ""
    if im is not None:
        page, _ = behind(im, 1.9, .6, .5, None, None, None, None, 0, lambda r, g, b: r > 9999, sky_dark=.55, blend=160)
        sc = W * 1.9 / im.width; ph_h = int(im.height * sc); y0 = H - ph_h
        wl = y0 + int(.673 * ph_h)  # the waterline
        t = word_img("LAKES", archivo(500, 125, 160), 172, track=.14)
        x0 = (W - t.width) // 2
        a = np.zeros((H, W), np.float32)
        a[wl - t.height - 4 * PX // 2: wl - 4 * PX // 2, x0:x0 + t.width] = np.asarray(t, np.float32) / 255
        # the reflection: flipped, sheared row by row like a light swell, fading with depth
        rf = np.asarray(t.transpose(Image.FLIP_TOP_BOTTOM), np.float32) / 255
        for k in range(rf.shape[0]):
            yy = wl + 2 * PX + k
            if yy >= H: break
            sh = int(round(np.sin(k / 9.0) * (1 + k / 40)))
            row = np.roll(rf[k], sh) * .42 * (1 - k / rf.shape[0]) ** 1.3
            a[yy, x0:x0 + t.width] = np.maximum(a[yy, x0:x0 + t.width], row)
        base = np.asarray(page, np.float32); ink = np.array([246, 240, 226], np.float32)
        out = base * (1 - a[..., None]) + ink * a[..., None]
        uri = R.film.to_uri(_fade(Image.fromarray(out.clip(0, 255).astype(np.uint8)), top=.4, frac=.2), 88)
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
            f'<div class="d"><p class="k">Special edition · Still water</p><i>Mirror lakes of the high passes, crater lakes and the long backwaters of the coast</i></div>'
            f'{lines_html(ctx["lines"], "row")}{cr}{ft}')



def rivers(R, ctx):
    """Devprayag, where the jade Bhagirathi meets the silt of the Alaknanda: the title crosses the seam and swaps colour with it."""
    lg, strap, cr, ft = common(R, ctx, logo_w=84, centred=True, logo_top=14)
    im = R.photo_img(ctx["thumb"], 2000, True) if ctx.get("thumb") else None
    uri = ""
    if im is not None:
        ph = R.film.grade(fit(im.convert("RGB"), W, H, .3, .5), vignette=.03)
        a = np.asarray(ph, np.float32)
        from PIL import ImageFilter
        d = np.clip((a[..., 1] - a[..., 0]) * 3 + 128, 0, 255).astype(np.uint8)  # green minus red: jade water high, silt low
        d = np.asarray(Image.fromarray(d).filter(ImageFilter.GaussianBlur(28)), np.float32)
        jade = 1 / (1 + np.exp(-(d - 210) / 6))  # a clean seam, halfway between silt (g-r ~ -4) and jade (~ +70)
        t = word_img("RIVERS", archivo(600, 62, 800), 190, track=.02)
        lay = np.zeros((H, W), np.float32); y = 172 * PX; x0 = (W - t.width) // 2
        lay[y:y + t.height, x0:x0 + t.width] = np.asarray(t, np.float32) / 255
        c_jade, c_silt = np.array([38, 170, 140], np.float32), np.array([236, 218, 174], np.float32)
        ink = c_silt[None, None] + 0 * jade[..., None]  # the Alaknanda's silt written into the Bhagirathi's jade
        out = a * (1 - lay[..., None]) + ink * lay[..., None]
        page = _fade(Image.fromarray(out.clip(0, 255).astype(np.uint8)), top=.8, bottom=.8, frac=.26)
        uri = R.film.to_uri(page, 88)
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
            f'<div class="d"><p class="k">Special edition · Where the Ganga begins</p><i>Two rivers become one at Devprayag: thirty-two waterways from glacier snout to delta</i></div>'
            f'{lines_html(ctx["lines"], "row")}{cr}{ft}')




def _fill_h(im, fx):
    """Scale a landscape photo to the page height and crop round fx (0-1 across the photo)."""
    sc = H / im.height; ph = im.convert("RGB").resize((int(im.width * sc), H), Image.LANCZOS)
    x = int(min(max(fx * ph.width - W / 2, 0), ph.width - W)); return ph.crop((x, 0, x + W, H))


def _vintage(a, warm=(1.06, 1.0, .86), fade=26, sat=.62, seed=3):
    """Faded film: softer colour, lifted blacks, a warm cast and fine grain."""
    g = a.mean(2, keepdims=True); a = g + (a - g) * sat
    a = a * np.array(warm) * (1 - fade / 255) + fade
    a = a + np.random.default_rng(seed).normal(0, 5.5, a.shape[:2])[..., None]
    return a


def _own_or_web(R, ctx):
    th_ = ctx.get("thumb") or ""
    return Image.open(th_).convert("RGB") if th_.startswith("/app/") else (R.photo_img(th_, 2000) if th_ else None)


def surfwest_film(R, ctx):
    """The ride as one frame on a strip of 35 mm film, the title under it like a caption."""
    lg, strap, cr, ft = common(R, ctx, logo_w=84, centred=True, logo_top=14)
    im = _own_or_web(R, ctx); uri = ""
    if im is not None:
        page = Image.new("RGB", (W, H), (16, 14, 12)); d = ImageDraw.Draw(page)
        sy, sh = int(52 * PX), int(150 * PX)                  # the strip
        d.rectangle((0, sy, W, sy + sh), fill=(34, 24, 16))
        fh = sh - int(34 * PX); fw = int(fh * 1.5)            # 3:2 frame
        fx = (W - fw) // 2 + int(26 * PX); fy = sy + int(17 * PX)
        fr = im.resize((int(im.width * fh / im.height), fh), Image.LANCZOS)
        cx = int(.40 * fr.width - fw / 2); fr = fr.crop((cx, 0, cx + fw, fh))
        a = _vintage(np.asarray(fr, np.float32), warm=(1.05, 1.0, .88), fade=16, sat=.85)
        page.paste(Image.fromarray(a.clip(0, 255).astype(np.uint8)), (fx, fy))
        # the next frame peeking in on the left
        page.paste(Image.fromarray((a[:, -int(40 * PX):] * .55).clip(0, 255).astype(np.uint8)), (fx - int(44 * PX), fy))
        for yy in (sy + int(5 * PX), sy + sh - int(12 * PX)):  # sprocket holes
            for xx in range(int(3 * PX), W, int(9.5 * PX)):
                d.rounded_rectangle((xx, yy, xx + int(5 * PX), yy + int(7 * PX)), radius=int(1.2 * PX), fill=(16, 14, 12))
        f = ImageFont.truetype(brand_ttf("montserrat"), int(3.4 * PX))
        for i, xx in enumerate(range(int(10 * PX), W, int(48 * PX))):
            d.text((xx, sy + int(13 * PX)), f"{12 + i}", font=f, fill=(232, 140, 48))
            d.text((xx + int(20 * PX), sy + sh - int(16.5 * PX)), "BKAS 400  " + f"{12 + i}A", font=f, fill=(232, 140, 48))
        page = Image.fromarray(_vintage(np.asarray(page, np.float32), warm=(1, 1, 1), fade=0, sat=1).clip(0, 255).astype(np.uint8))
        uri = R.film.to_uri(page, 90)
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
            f'<div class="t"><i>West</i><b>COAST</b></div>'
            f'<div class="d"><p class="k">Surf and beaches · Arabian Sea</p><i>Thirty-two breaks from Alibaug to Poovar,<br>and the monsoon swell that feeds them</i></div>'
            f'{lines_html(ctx["lines"], "row")}{cr}{ft}')


def surfwest_mag(R, ctx):
    """A seventies surf magazine: cream paper, the photo as a print with a white edge, a big soft serif title."""
    ink = "#1E2A2A"
    lg, strap, cr, ft = common(R, ctx, ink=ink, logo_w=84, centred=True, logo_top=14)
    im = _own_or_web(R, ctx); uri = ""
    if im is not None:
        page = np.zeros((H, W, 3), np.float32) + np.array([238, 228, 206])
        pw, ph_ = int(180 * PX), int(150 * PX); px_, py_ = (W - pw) // 2, int(34 * PX)
        fr = im.resize((int(im.width * ph_ / im.height), ph_), Image.LANCZOS)
        cx = int(min(max(.40 * fr.width - pw / 2, 0), fr.width - pw)); fr = fr.crop((cx, 0, cx + pw, ph_))
        page[py_ - 8:py_ + ph_ + 8, px_ - 8:px_ + pw + 8] = (250, 246, 236)
        page[py_:py_ + ph_, px_:px_ + pw] = np.asarray(fr, np.float32)
        page = _vintage(page, warm=(1.04, 1.0, .9), fade=12, sat=.85)
        uri = R.film.to_uri(Image.fromarray(page.clip(0, 255).astype(np.uint8)), 90)
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
            f'<div class="t"><b>West Coast</b></div>'
            f'<div class="d"><p class="k">Surf and beaches · Arabian Sea · No. 02</p><i>Thirty-two breaks from Alibaug to Poovar</i></div>'
            f'{lines_html(ctx["lines"], "row")}{cr}{ft}')


def surfwest(R, ctx):
    v = ctx.get("font_variant") or SURFWEST
    if v == "film":
        return surfwest_film(R, ctx)
    if v == "mag":
        return surfwest_mag(R, ctx)
    if v == "ng1":
        return surfwest_wave(R, ctx, zoom=1.3, word="WEST", style="archivo", layout="ng")
    if v == "ng2":
        return surfwest_wave(R, ctx, zoom=1.3, word="West", style="fraunces", layout="ng")
    return surfwest_wave(R, ctx)


SURFWEST = "ng1"


def surfwest_wave(R, ctx, zoom=1.0, word="WEST", style="fraunces", layout="centre"):
    """A surfer drops into a west-coast wave: the title stands in the sea behind it, so the lip, the spray and the rider pass in front."""
    lg, strap, cr, ft = common(R, ctx, logo_w=84, centred=True, logo_top=14)
    im = _own_or_web(R, ctx); uri = ""
    if im is not None:
        sc = H * zoom / im.height; ph = im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS)
        x = int(min(max(.40 * ph.width - W / 2, 0), ph.width - W))
        y = int(min(max(.52 * ph.height - .50 * H, 0), ph.height - H)); ph = ph.crop((x, y, x + W, y + H))
        a = np.asarray(ph, np.float32); L = a.mean(2)
        y_lo = int(H * .30); m = np.zeros((H, W), np.float32); ys = np.zeros(W, int)
        for c in range(W):
            col = L[y_lo:, c]; yy = len(col)
            for k in range(len(col) - 16):
                if col[k] > 172 or (col[k:k + 16] < 88).all():
                    yy = k; break
            ys[c] = yy
        med = np.array([np.percentile(ys[max(0, c - 40):c + 41], 35) for c in range(W)])
        for c in range(W):  # a column that runs on far below its neighbours is a gap in the foam, not open sea
            m[: y_lo + int(min(ys[c], med[c])), c] = 1
        from PIL import ImageFilter
        m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3)), np.float32) / 255
        if style == "archivo":
            t = word_img(word, archivo(600, 70, 820), 192, track=.0)
        else:
            fz = ImageFont.truetype(FRAUNCES, 600); fz.set_variation_by_axes([144, 860, 100, 0]); t = word_img(word, fz, 190, track=.01)
        wave = y_lo + int(np.percentile(ys, 30))
        ty = max(int(34 * PX), wave - int(t.height * .80)); tx = (W - t.width) // 2
        al = np.zeros((H, W), np.float32); al[ty:ty + t.height, tx:tx + t.width] = np.asarray(t, np.float32)[: H - ty] / 255
        al *= m
        a = a * (1 - al[..., None]) + np.array([246, 238, 220]) * al[..., None]
        a = _vintage(a, warm=(1.04, 1.0, .9), fade=14, sat=.85)
        page = _fade(Image.fromarray(a.clip(0, 255).astype(np.uint8)), top=.35, bottom=.7, frac=.34)
        uri = R.film.to_uri(page, 88)
    if layout == "ng":  # one headline line and a deck low on the left, a stack of cover lines, nothing else
        lines = "".join(f'<li><b>{esc(t)}</b><span>{esc(sub)}</span></li>' for t, sub in ctx["lines"])
        return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
                f'<div class="ng"><p class="k">Surf and beaches · Arabian Sea</p><h2>Chasing the monsoon swell</h2>'
                f'<p>Thirty-two breaks on India\'s west coast, from Alibaug to Poovar</p></div>'
                f'<ul class="oc-lines ngl">{lines}</ul>{cr}{ft}')
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
            f'<div class="d"><p class="k">Surf and beaches · Arabian Sea</p><b>COAST</b>'
            f'<i>Thirty-two breaks from Alibaug to Poovar,<br>and the monsoon swell that feeds them</i></div>'
            f'{lines_html(ctx["lines"], "row")}{cr}{ft}')


def surfeast(R, ctx):
    """Dawn on the Bay of Bengal, one boat going out: a quiet serif title in the haze."""
    ink = "#3A2A1C"
    lg, strap, cr, ft = common(R, ctx, ink=ink, logo_w=84, centred=True, logo_top=14)
    im = R.photo_img(ctx["thumb"], 2000, True) if ctx.get("thumb") else None
    uri = ""
    if im is not None:
        ph = _fill_h(im, .44); a = _vintage(np.asarray(ph, np.float32), warm=(1.0, 1.0, .97), fade=8, sat=.9)
        t = word_img("East", ImageFont.truetype(DMSERIF_I, 600), 176)
        al = np.asarray(t, np.float32) / 255; x0 = (W - t.width) // 2; y0 = int(44 * PX)
        a[y0:y0 + t.height, x0:x0 + t.width] = a[y0:y0 + t.height, x0:x0 + t.width] * (1 - al[..., None] * .9) + np.array([58, 42, 28]) * al[..., None] * .9
        n = int(H * .22); g = np.zeros((H, 1, 1), np.float32); g[-n:, 0, 0] = np.linspace(0, .55, n) ** 1.3
        a = a * (1 - g) + np.array([240, 228, 204]) * g
        uri = R.film.to_uri(Image.fromarray(a.clip(0, 255).astype(np.uint8)), 88)
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
            f'<div class="d"><p class="k">Surf and beaches · Bay of Bengal</p><b>COAST</b>'
            f'<i>First light on the water, from Puri<br>down to Covelong and Manapad</i></div>'
            f'{lines_html(ctx["lines"], "row")}{cr}{ft}')



def _sky(r, g, b):
    mx = np.maximum(np.maximum(r, g), b); mn = np.minimum(np.minimum(r, g), b)
    return ((b > r + 18) & (b > 100)) | ((mn > 170) & (mx - mn < 34))


def peaks(word, font, axes, colour, wy, kicker, deck, scale=1.0, fx=.5, at=.5, fade=.75, sky=_sky, sky_dark=.7):
    """A family of NatGeo covers: the country's name set in the sky, its own mountains, karst or dunes standing in front."""
    def design(R, ctx):
        lg, strap, cr, ft = common(R, ctx, logo_w=88, centred=True, logo_top=14)
        im = R.photo_img(ctx["thumb"], 2000, True) if ctx.get("thumb") else None
        uri = ""
        if im is not None:
            page, _ = behind(im.convert("RGB"), scale, fx, at, word, brand_ttf("archivo") if font == "archivo" else font, axes, colour, wy, sky, sky_dark=sky_dark, fade_bottom=fade, blend=120)
            uri = R.film.to_uri(page, 88)
        n = ctx.get("count")
        return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
                f'<div class="pk"><p class="k">{esc(kicker)}</p><i>{esc(deck)}</i><p class="n">{f"{n} trails" if n else ""}</p></div>'
                f'{lines_html(ctx["lines"], "row")}{cr}{ft}')
    design.__name__ = "peaks"
    return design



def plate(word, font, axes, colour, wy, kicker, deck, fx=.5, fy=.5, zoom=1.0, ink=CREAM, fade=.7):
    """A full-bleed photograph with the name laid straight on it, coloured from the picture itself."""
    def design(R, ctx):
        lg, strap, cr, ft = common(R, ctx, ink=ink, logo_w=88, centred=True, logo_top=14)
        im = R.photo_img(ctx["thumb"], 2000, True) if ctx.get("thumb") else None
        uri = ""
        if im is not None:
            sc = max(W / im.width, H / im.height) * zoom; ph = im.convert("RGB").resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS)
            x = int(min(max(fx * ph.width - W / 2, 0), ph.width - W)); y = int(min(max(fy * ph.height - H / 2, 0), ph.height - H))
            a = np.asarray(ph.crop((x, y, x + W, y + H)), np.float32)
            fv = ctx.get("font_variant")
            fo, ax, wd = {"anton": (ANTON, None, word.upper()), "fr900": (FRAUNCES, [144, 900, 100, 0], word.upper()),
                          "wide": ("archivo", [800, 125], word.upper()), "serif": (DMSERIF, None, word),
                          "frlight": (FRAUNCES, [144, 300, 0, 0], word)}.get(fv, (font, axes, word))
            f = ImageFont.truetype(brand_ttf("archivo") if fo == "archivo" else fo, 600)
            if ax:
                f.set_variation_by_axes(ax)
            t = word_img(wd, f, 188); al = np.asarray(t, np.float32)[..., None] / 255
            ty = int(wy * PX); tx = (W - t.width) // 2
            a[ty:ty + t.height, tx:tx + t.width] = a[ty:ty + t.height, tx:tx + t.width] * (1 - al) + np.array(colour) * al
            page = _fade(Image.fromarray(a.clip(0, 255).astype(np.uint8)), top=.45, bottom=fade, frac=.3)
            uri = R.film.to_uri(page, 88)
        n = ctx.get("count")
        return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
                f'<div class="pk"><p class="k">{esc(kicker)}</p><i>{esc(deck)}</i><p class="n">{f"{n} trails" if n else ""}</p></div>'
                f'{lines_html(ctx["lines"], "row")}{cr}{ft}')
    design.__name__ = "peaks"
    return design


GRADES = {"kodak": dict(warm=(1.07, 1.0, .86), fade=10, sat=1.08), "faded": dict(warm=(1.04, 1.0, .9), fade=26, sat=.7),
          "cool": dict(warm=(.95, 1.0, 1.06), fade=14, sat=.85), "sepia": dict(warm=(1.08, 1.0, .8), fade=20, sat=.45),
          "clean": dict(warm=(1.02, 1.0, .96), fade=6, sat=1.0)}
VFONTS = {"anton": (ANTON, None), "condensed": ("archivo", [900, 62]), "wide": ("archivo", [800, 125]), "widethin": ("archivo", [260, 125]),
          "serif": (DMSERIF, None), "italic": (DMSERIF_I, None), "soft": (FRAUNCES, [144, 900, 100, 0]), "light": (FRAUNCES, [144, 300, 0, 0])}


def _sky_mask(a, is_sky, upto):
    """Per column, 1 from the top of the page down to the first solid run of land (no lower than upto), else 0."""
    r, g, b = a[..., 0], a[..., 1], a[..., 2]; sky = is_sky(r, g, b); h = int(min(upto, a.shape[0]))
    m = np.zeros(a.shape[:2], np.float32)
    for c in range(a.shape[1]):
        col = (~sky[:h, c]).astype(np.float32); y = h
        if col.any():
            run = np.convolve(col, np.ones(10) / 10, "valid")
            k = np.nonzero(run > .8)[0]
            if len(k):
                y = int(k[0])
        m[:y, c] = 1
    ys = m.sum(0)
    sm = np.array([np.percentile(ys[max(0, c - 30):c + 31], 40) for c in range(len(ys))])
    m = (np.arange(a.shape[0])[:, None] < np.minimum(ys, sm)[None, :]).astype(np.float32)
    from PIL import ImageFilter
    return np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5)), np.float32) / 255


def vint(word, font, colour, wy, kicker, head, deck, width=186, grade="kodak", zoom=1.0, fx=.5, fy=.5, mask=None,
         ink=CREAM, deck_at="bottom", lines_at="row", track=0.0, fade=.8, text=None):
    """Vintage National Geographic family: one photograph on film stock, one word laid into it, a story in the corner."""
    def design(R, ctx):
        lg, strap, cr, ft = common(R, ctx, ink=ink, logo_w=76, centred=True, logo_top=10)
        th_ = ctx.get("thumb") or ""
        im = None
        if th_.startswith("/app/"):
            im = Image.open(th_).convert("RGB")
        elif th_:
            im = R.photo_img(th_.replace("/large.", "/original.") if "s3.amazonaws.com/photos" in th_ else th_, 2400) or R.photo_img(th_, 2400)
        uri = ""
        if im is not None:
            fv = ctx.get("font_variant")
            fo, ax = VFONTS[fv if fv in VFONTS else font]
            sc = max(W / im.width, H / im.height) * zoom
            ph = im.convert("RGB").resize((int(im.width * sc) + 1, int(im.height * sc) + 1), Image.LANCZOS)
            x = int(min(max(fx * ph.width - W / 2, 0), ph.width - W)); y = int(min(max(fy * ph.height - H / 2, 0), ph.height - H))
            a = np.asarray(ph.crop((x, y, x + W, y + H)), np.float32)
            f = ImageFont.truetype(brand_ttf("archivo") if fo == "archivo" else fo, 600)
            if ax:
                f.set_variation_by_axes(ax)
            t = word_img(ctx.get("word") or word, f, width, track=track); al = np.zeros((H, W), np.float32)
            ty = int(max(wy, 33) * PX) if wy < 100 else int(wy * PX); tx = (W - t.width) // 2; th = min(t.height, H - ty)
            al[ty:ty + th, tx:tx + t.width] = (np.asarray(t, np.float32) / 255)[:th]
            if mask:
                al *= _sky_mask(a, mask, ty + t.height + 2)
            a = a * (1 - al[..., None]) + np.array(colour, np.float32) * al[..., None]
            a = _vintage(a, **GRADES[grade])
            if text:  # a dark-text cover: the foot of the page fades into the paper instead of into shadow
                r_ = np.clip((np.arange(H, dtype=np.float32) / H - .66) / .2, 0, 1)[:, None, None] * .86
                a = np.asarray(a, np.float32) * (1 - r_) + np.array([236, 224, 198], np.float32) * r_
            page = _fade(Image.fromarray(np.asarray(a).clip(0, 255).astype(np.uint8)), top=.4, bottom=fade, frac=.3)
            if not text and deck_at == "bottom": page = _readable(page, 226, 268, goal=74, foot=True)
            uri = R.film.to_uri(page, 88)
        lines = "".join(f'<li><b>{esc(t)}</b><span>{esc(sub)}</span></li>' for t, sub in ctx["lines"][:3])
        tx_ = f' style="color:{text};border-color:{text}"' if text else ""; kc_ = ' style="color:#8A3A1C"' if text else ""
        return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
                f'<div class="vs {deck_at}"{tx_}><p class="k"{kc_}>{esc(kicker)}</p><div class="hd">{esc(ctx.get("head") or head)}</div><p>{esc(ctx.get("deck") or deck)}</p></div>'
                f'<ul class="oc-lines vl {lines_at}"{tx_}>{lines}</ul>{cr}{ft}')
    design.__name__ = "vint"
    return design


CAVES_FONT = "montserrat"


def caves2(R, ctx):
    """Looking up from the floor of the Borra caves at the one hole of daylight; the title below, lit from above."""
    lg, strap, cr, ft = common(R, ctx, logo_w=84, centred=True, logo_top=14)
    im = R.photo_img(ctx["thumb"], 2000, True) if ctx.get("thumb") else None
    uri = ""
    if im is not None:
        sc = W * 1.12 / im.width; ph = im.convert("RGB").resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS)
        x = (ph.width - W) // 2 - int(.04 * ph.width); ph = ph.crop((x, 0, x + W, ph.height))
        page = Image.new("RGB", (W, H), (8, 7, 6)); y0 = 16 * PX
        m = np.ones((ph.height, 1), np.float32); n = int(ph.height * .3)
        m[-n:, 0] = np.linspace(1, 0, n) ** 1.4  # the floor of the photo sinks into the black page
        arr = np.asarray(page, np.float32); seg = np.asarray(ph, np.float32)
        h = min(ph.height, H - y0)
        arr[y0:y0 + h] = arr[y0:y0 + h] * (1 - m[:h, :, None]) + seg[:h] * m[:h, :, None]
        v = ctx.get("font_variant", CAVES_FONT)
        if v == "condensed":
            t = word_img("CAVES", archivo(600, 62, 900), 150, track=.03)
        elif v == "fraunces":
            fz = ImageFont.truetype(FRAUNCES, 600); fz.set_variation_by_axes([144, 250, 0, 1])
            t = word_img("Caves", fz, 172)
        elif v in ("fr900", "frcaps", "frsoft", "frwonk"):
            fz = ImageFont.truetype(FRAUNCES, 600)
            ax = {"fr900": [144, 900, 0, 0], "frcaps": [144, 560, 0, 0], "frsoft": [144, 700, 100, 0], "frwonk": [144, 380, 50, 1]}[v]
            fz.set_variation_by_axes(ax)
            word = {"fr900": "CAVES", "frcaps": "CAVES", "frsoft": "Caves", "frwonk": "caves"}[v]
            t = word_img(word, fz, {"fr900": 176, "frcaps": 172, "frsoft": 172, "frwonk": 160}[v], track={"frcaps": .18, "fr900": .02}.get(v, 0))
        elif v == "dmitalic":
            t = word_img("Caves", ImageFont.truetype(DMSERIF.replace("Display.ttf", "Display-Italic.ttf"), 600), 172)
        elif v == "montserrat":
            t = word_img("CAVES", ImageFont.truetype(brand_ttf("montserrat"), 600), 176, track=.12)
        elif v == "wide":
            t = word_img("CAVES", archivo(600, 125, 120), 184, track=.16)
        else:
            t = word_img("Caves", ImageFont.truetype(DMSERIF, 600), 176)
        ty = 232 * PX - t.height; tx = (W - t.width) // 2
        g = (np.linspace(0, 1, t.height) ** 1.1)[:, None, None]
        lit, dim = np.array([246, 236, 214], np.float32), np.array([70, 52, 38], np.float32)
        col = lit * (1 - g) + dim * g
        al = np.asarray(t, np.float32)[..., None] / 255
        arr[ty:ty + t.height, tx:tx + t.width] = arr[ty:ty + t.height, tx:tx + t.width] * (1 - al) + col * al
        uri = R.film.to_uri(Image.fromarray(arr.clip(0, 255).astype(np.uint8)), 88)
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
            f'<div class="d"><p class="k">Special edition · Bring a torch</p><i>Thirty-two places where the daylight runs out and the stories begin</i></div>'
            f'{lines_html(ctx["lines"], "row")}{cr}{ft}')



def glaciers3(R, ctx):
    """The Karakoram's glaciers seen from the space station, turned upright so the ice runs down the page like roads."""
    lg, strap, cr, ft = common(R, ctx, logo_w=84, centred=True, logo_top=14)
    im = R.photo_img(ctx["thumb"], 2000, True) if ctx.get("thumb") else None
    uri = ""
    if im is not None:
        ph = fit(im.convert("RGB").transpose(Image.ROTATE_270), W, H, .5, .5)
        a = np.asarray(ph, np.float32); g = a.mean(2, keepdims=True)
        a = g + (a - g) * .55; a = a * np.array([.94, .98, 1.06])  # cooler, quieter colour
        page = _fade(Image.fromarray(a.clip(0, 255).astype(np.uint8)), top=.9, bottom=.85, frac=.36)
        t = word_img("GLACIERS", archivo(500, 125, 140), 186, track=.08)
        arr = np.asarray(page, np.float32); al = np.asarray(t, np.float32)[..., None] / 255
        ty = 44 * PX; tx = (W - t.width) // 2
        arr[ty:ty + t.height, tx:tx + t.width] = arr[ty:ty + t.height, tx:tx + t.width] * (1 - al) + np.array([246, 244, 238]) * al
        uri = R.film.to_uri(Image.fromarray(arr.clip(0, 255).astype(np.uint8)), 88)
    return (f'<img class="oc-bg" src="{uri}">{strap}{lg}'
            f'<div class="d"><p class="k">Special edition · Seen from 420 km up</p><i>Not highways but rivers of ice, carving through the Karakoram</i></div>'
            f'{lines_html(ctx["lines"], "row")}{cr}{ft}')


DESIGNS = {"caves-india": caves2, "waterfalls-india": waterfalls, "wild-cats-india": wildcats, "snakes-india": snakes,
           "fungi-india": fungi2, "forts-india": forts2, "volcanoes-asia": volcanoes, "glaciers-himalaya": glaciers3,
           "lakes-backwaters-india": lakes, "rivers-india": rivers,
           "place-weekends-mysuru": mysuru, "place-weekends-chennai": chennai, "place-weekends-kochi": kochi,
           "china-west": kailash, "nepal-rukum": rukum, "lakes-backwaters-india": lakes, "rivers-india": rivers, "surf-india-west": surfwest, "surf-india-east": surfeast}
DESIGNS.update({
    "vietnam": plate("VIETNAM", "archivo", [800, 125], (240, 200, 96), 112, "Rice terraces and limestone", "Fansipan, Ta Xua and the hills of the north, down to the southern highlands", fx=.58, fy=.5, fade=.8),
    "tajikistan-fann": plate("FANN", "archivo", [900, 125], (18, 150, 178), 40, "Turquoise lakes of the", "Seven lakes, the Yaghnob valley and passes over four thousand metres", fx=.55, fy=.55, zoom=1.15, fade=.88),
    "tajikistan-pamir": peaks("PAMIR", FRAUNCES, [144, 900, 100, 0], (250, 246, 238), 104, "The roof of the world", "Bartang, Wakhan and the high passes of Tajikistan's far east"),
    "laos": peaks("LAOS", DMSERIF, None, (24, 44, 34), 70, "Waterfalls and karst", "The Nam Ou at Nong Khiaw, Luang Namtha and the Bolaven plateau"),
    "mongolia": peaks("MONGOLIA", "archivo", [900, 62], (92, 52, 30), 64, "Steppe, Gobi and Altai", "Singing dunes, ice canyons and the far horizons of Mongolia", scale=1.7, fx=.62, sky_dark=.92),
})


def has(key):
    return key in DESIGNS


def cover(R, key, ctx):
    v = ctx.get("font_variant") or (SURFWEST if key == "surf-india-west" else "")
    return f'<section class="page oc oc-{DESIGNS[key].__name__} {v}">{DESIGNS[key](R, ctx)}</section>'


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


/* lakes: mirror-horizon minimalist */
.oc-lakes .lk-head{position:absolute;left:16mm;right:16mm;top:46mm;text-align:center}
.oc-lakes .lk-big{font-family:Fraunces;font-variation-settings:"opsz" 144,"wght" 320,"SOFT" 0;font-weight:320;font-size:84pt;line-height:.88;letter-spacing:-.02em;color:#F4ECD8;text-shadow:0 .8mm 6mm rgba(12,18,22,.45)}
.oc-lakes .lk-amp{font:normal 30pt/1.05 OcSerifI;color:#F2A91E;margin-top:.5mm;text-shadow:0 .6mm 5mm rgba(12,18,22,.82)}
.oc-lakes .lk-sub{display:flex;align-items:center;gap:4mm;margin:4mm 26mm 0}
.oc-lakes .lk-sub i{flex:1;height:.22mm;background:rgba(244,236,216,.78);display:block}
.oc-lakes .lk-sub span{font:700 7.6pt Montserrat;letter-spacing:.44em;padding-left:.44em;text-transform:uppercase;color:#F4ECD8;white-space:nowrap;text-shadow:0 .5mm 4mm rgba(12,18,22,.72)}
.oc-lakes .oc-lines.cols{left:12mm;right:12mm;bottom:23mm;display:flex;gap:6mm;border-top:.22mm solid rgba(244,236,216,.52);padding-top:2mm}
.oc-lakes .oc-lines.cols li{flex:1;text-align:center;margin:0}

/* rivers: meridian left-anchored editorial */
.oc-rivers .rv-lock{position:absolute;left:12mm;bottom:26mm;width:106mm;border-left:.9mm solid #F2A91E;padding-left:4.5mm}
.oc-rivers .rv-k{display:block;font:700 5.8pt Montserrat;letter-spacing:.28em;text-transform:uppercase;color:#F2A91E;margin-bottom:2mm}
.oc-rivers .rv-big{font:normal 74pt/.86 OcSerif;letter-spacing:.02em;color:#F4ECD8}
.oc-rivers .rv-it{font:normal 28pt/1.02 OcSerifI;color:#F2A91E;margin-top:.5mm}
.oc-rivers .rv-lock p{font:400 8.6pt/1.42 Archivo;color:#E6DCC2;margin-top:2.8mm;max-width:86mm}
.oc-rivers .oc-lines.right{right:12mm;bottom:26mm;width:64mm;text-align:right}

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

/* kailash: the summit in front of the word */
.oc-kailash .t{position:absolute;left:12mm;right:12mm;top:154mm;text-align:center}
.oc-kailash .d{position:absolute;left:26mm;right:26mm;top:62mm;text-align:center;color:#F4ECD8}
.oc-kailash .d i{display:block;font:normal 17pt/1.2 OcSerifI}
.oc-kailash .d p{font:700 6pt Montserrat;letter-spacing:.3em;text-transform:uppercase;margin-top:3mm;color:#F2B23A}
.oc-kailash .t .k{position:static;color:#F4ECD8;font-size:8pt}
.oc-kailash .oc-lines.row{left:12mm;right:12mm;bottom:24mm;display:flex;gap:6mm}
.oc-kailash .oc-lines.row li{flex:1;border-top:.25mm solid #F2A91E;padding-top:2mm}
/* rukum: a shepherd's staff through the title */
.oc-rukum .t{position:absolute;left:12mm;right:12mm;top:122mm;text-align:center}
.oc-rukum .t .k{position:static;color:#9A3B22;font-size:8pt}
.oc-rukum .d{position:absolute;left:24mm;right:24mm;top:54mm;text-align:center;color:#26421D}
.oc-rukum .d i{display:block;font:normal 17pt/1.2 OcSerifI}
.oc-rukum .d p{font:700 6pt Montserrat;letter-spacing:.3em;text-transform:uppercase;margin-top:3mm;color:#9A3B22}
.oc-rukum .oc-lines.row{left:12mm;right:12mm;bottom:24mm;display:flex;gap:6mm;color:#F4ECD8}
.oc-rukum .oc-lines.row li{flex:1;border-top:.25mm solid #F4ECD8;padding-top:2mm}
.oc-rukum .oc-cr{color:#F4ECD8}
.oc-rukum .oc-ft{color:#F4ECD8;border-color:#F4ECD8}

/* forts2: Kumbhalgarh into the title */
.oc-forts2 .t{position:absolute;left:12mm;right:12mm;top:106mm;text-align:center}
.oc-forts2 .t .k{position:static;color:#9E2A1E;font-size:8pt}
.oc-forts2 .d{position:absolute;left:26mm;right:26mm;top:50mm;text-align:center;color:#2A1A14}
.oc-forts2 .d i{display:block;font:normal 17pt/1.2 OcSerifI}
.oc-forts2 .d p{font:700 6pt Montserrat;letter-spacing:.3em;text-transform:uppercase;margin-top:3mm;color:#9E2A1E}
.oc-forts2 .oc-lines.row{left:12mm;right:12mm;bottom:24mm;display:flex;gap:6mm}
.oc-forts2 .oc-lines.row li{flex:1;border-top:.25mm solid #E0A040;padding-top:2mm}
/* glaciers2: one word in the white sky */
.oc-glaciers2 .t{position:absolute;left:10mm;right:10mm;top:27mm;text-align:center;color:#10293A}
.oc-glaciers2 .t .k{position:static;color:#2E6E8E;font-size:8pt;letter-spacing:.5em}
.oc-glaciers2 .t .h{font-family:Archivo;font-variation-settings:"wdth" 125,"wght" 900;font-weight:900;font-size:200pt;line-height:.82;letter-spacing:.04em;margin-top:2mm}
.oc-glaciers2 .t i{display:block;font:normal 14pt/1.25 OcSerifI;margin:3mm 22mm 0}
.oc-glaciers2 .oc-lines.row{left:12mm;right:12mm;bottom:24mm;display:flex;gap:6mm;color:#F4ECD8}
.oc-glaciers2 .oc-lines.row li{flex:1;border-top:.25mm solid #9FD3E8;padding-top:2mm}
/* fungi2: the title behind the lace */
.oc-fungi2 .t{position:absolute;left:12mm;right:12mm;top:104mm;text-align:center}
.oc-fungi2 .t .k{position:static;color:#9BE564;font-size:8pt}
.oc-fungi2 .d{position:absolute;left:30mm;right:30mm;top:30mm;text-align:center}
.oc-fungi2 .d .k{position:static;color:#9BE564;font-size:7pt;margin-bottom:2mm}
.oc-fungi2 .d i{font:normal 15pt/1.25 OcSerifI;color:#F4ECD8}
.oc-fungi2 .oc-lines.row{left:12mm;right:12mm;bottom:24mm;display:flex;gap:6mm}
.oc-fungi2 .oc-lines.row li{flex:1;border-top:.25mm solid #9BE564;padding-top:2mm}
.oc-fungi2 .oc-lines b{color:#9BE564}

/* lakes: the title on the waterline */
.oc-lakes .d{position:absolute;left:30mm;right:30mm;top:36mm;text-align:center}
.oc-lakes .d .k{position:static;color:#9FD3E8;font-size:7pt;margin-bottom:2.5mm}
.oc-lakes .d i{font:normal 16pt/1.25 OcSerifI;color:#F4ECD8}
.oc-lakes .oc-lines.row{left:12mm;right:12mm;top:76mm;display:flex;gap:6mm}
.oc-lakes .oc-lines.row li{flex:1;border-top:.25mm solid #9FD3E8;padding-top:2mm;text-align:center}

/* rivers: the title crosses the confluence */
.oc-rivers .d{position:absolute;left:30mm;right:30mm;top:34mm;text-align:center}
.oc-rivers .d .k{position:static;color:#7FE0C4;font-size:7pt;margin-bottom:2.5mm}
.oc-rivers .d i{font:normal 16pt/1.25 OcSerifI;color:#F4ECD8}
.oc-rivers .oc-lines.row{left:12mm;right:12mm;bottom:24mm;display:flex;gap:6mm}
.oc-rivers .oc-lines.row li{flex:1;border-top:.25mm solid #7FE0C4;padding-top:2mm}

/* caves2: one hole of daylight */
.oc-caves2 .d{position:absolute;left:30mm;right:30mm;top:236mm;text-align:center}
.oc-caves2 .d .k{position:static;color:#E0A040;font-size:7pt;margin-bottom:2mm}
.oc-caves2 .d i{font:normal 13pt/1.25 OcSerifI;color:#D8CCB4}
.oc-caves2 .oc-lines.row{left:12mm;right:12mm;bottom:22mm;display:flex;gap:6mm;text-align:center}
.oc-caves2 .oc-lines.row li{flex:1;border-top:.25mm solid #6A5440;padding-top:2mm}
.oc-caves2 .oc-lines b{font-size:9pt}

/* glaciers3: rivers of ice from orbit */
.oc-glaciers3 .d{position:absolute;left:30mm;right:30mm;top:70mm;text-align:center}
.oc-glaciers3 .d .k{position:static;color:#A8D8EC;font-size:7pt;margin-bottom:2.5mm}
.oc-glaciers3 .d i{font:normal 15pt/1.25 OcSerifI;color:#F4F2EC}
.oc-glaciers3 .oc-lines.row{left:12mm;right:12mm;bottom:24mm;display:flex;gap:6mm}
.oc-glaciers3 .oc-lines.row li{flex:1;border-top:.25mm solid #A8D8EC;padding-top:2mm}

/* surf west: the title behind the wave */
.oc-surfwest .d{position:absolute;left:20mm;right:20mm;top:212mm;text-align:center;color:#2E2A24}
.oc-surfwest .d .k{position:static;color:#0F3B40;font-size:6.6pt;margin-bottom:1mm}
.oc-surfwest .d b{display:block;font:500 15pt Montserrat;letter-spacing:1.1em;margin-right:-1.1em;margin:1mm 0 2mm}
.oc-surfwest .d i{font:normal 14pt/1.25 OcSerifI}
.oc-surfwest .oc-lines.row{left:12mm;right:12mm;bottom:24mm;display:flex;gap:6mm;color:#F7F1E4}
.oc-surfwest .oc-lines.row li{flex:1;border-top:.25mm solid #F7F1E4;padding-top:2mm}
/* surf east: first light */
.oc-surfeast{color:#3A2A1C}
.oc-surfeast .d{position:absolute;left:24mm;right:24mm;top:118mm;text-align:center;color:#3A2A1C}
.oc-surfeast .d .k{position:static;color:#8A4B1C;font-size:6.6pt;margin-bottom:1mm}
.oc-surfeast .d b{display:block;font:500 15pt Montserrat;letter-spacing:1.1em;margin-right:-1.1em;margin:1mm 0 2mm}
.oc-surfeast .d i{font:normal 14pt/1.25 OcSerifI}
.oc-surfeast .oc-lines.row{left:12mm;right:12mm;bottom:24mm;display:flex;gap:6mm;color:#3A2A1C}
.oc-surfeast .oc-lines.row li{flex:1;border-top:.25mm solid #3A2A1C;padding-top:2mm}

/* surf west variants */
.oc-surfwest .t{position:absolute;left:0;right:0;top:206mm;text-align:center;color:#F4ECD8}
.oc-surfwest .t i{display:block;font:normal 74pt/.9 OcSerifI}
.oc-surfwest .t b{display:block;font:500 13pt Montserrat;letter-spacing:1.1em;margin:2mm -1.1em 0 0}
.oc-surfwest.mag .t{top:190mm;color:#1E2A2A}
.oc-surfwest.mag .t b{font:normal 60pt/1 OcSerif;letter-spacing:-.01em;margin:0}
.oc-surfwest.film .d{top:238mm;color:#F4ECD8}
.oc-surfwest.film .d .k{color:#E88C30}
.oc-surfwest.film .t{top:203mm}
.oc-surfwest.mag .d{top:214mm}
.oc-surfwest.mag .oc-lines.row{color:#1E2A2A}
.oc-surfwest.mag .oc-lines.row li{border-color:#1E2A2A}
.oc-surfwest .ng{position:absolute;left:12mm;right:60mm;bottom:30mm;color:#F7F1E4}
.oc-surfwest .ng .k{position:static;color:#F2C36B;margin-bottom:1.5mm}
.oc-surfwest .ng h2{font:normal 30pt/1.02 OcSerif;margin-bottom:2mm}
.oc-surfwest .ng p{font:500 8.4pt/1.35 Montserrat}
.oc-surfwest .ngl{right:12mm;bottom:30mm;width:42mm;text-align:right;color:#F7F1E4}
.oc-surfwest .ngl li{border-top:.25mm solid #F7F1E4;padding-top:1.6mm}

/* peaks: country name behind its own mountains */
.oc-peaks .pk{position:absolute;left:12mm;right:12mm;bottom:40mm;text-align:center}
.oc-peaks .pk .k{position:static;margin-bottom:1.5mm}
.oc-peaks .pk i{font:normal 15pt/1.25 OcSerifI}
.oc-peaks .pk .n{font:700 6pt Montserrat;letter-spacing:.3em;text-transform:uppercase;margin-top:2mm;opacity:.85}
.oc-peaks .oc-lines.row{left:12mm;right:12mm;bottom:20mm;display:flex;gap:6mm}
.oc-peaks .oc-lines.row li{flex:1;border-top:.25mm solid;padding-top:2mm}
/* vint: vintage NatGeo family */
.oc-vint .vs{position:absolute;left:12mm;width:118mm;color:#F7F1E4}
.oc-vint .vs.bottom{bottom:31mm}
.oc-vint .vs.top{top:34mm}
.oc-vint .vs .k{position:static;margin-bottom:1.6mm}
.oc-vint .vs .hd{font:normal 25pt/1.04 OcSerif;margin:0 0 1.8mm;text-transform:none;letter-spacing:0}
.oc-vint .vs p{font:500 8.2pt/1.4 Montserrat;margin:0}
.oc-vint .vl{right:12mm;bottom:31mm;width:46mm;text-align:right;color:#F7F1E4}
.oc-vint .vl.top{top:34mm;bottom:auto}
.oc-vint .vl li{border-top:.25mm solid currentColor;padding-top:1.6mm}
'''


# the World Surf and Hidden Sanctuaries books bring their own cover photographs
_GREY = lambda r, g, b: (np.minimum(np.minimum(r, g), b) > 140) & (np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b) < 42)
_BLUE = lambda r, g, b: ((b > r + 25) & (b > 110)) | ((np.minimum(np.minimum(r, g), b) > 185) & (np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b) < 34))
_WHITE = lambda r, g, b: np.minimum(np.minimum(r, g), b) > 190

DESIGNS.update({
    "world-surf-bali-lombok": vint("Bali", "italic", (250, 242, 222), 26, "Reef breaks of the Bukit", "Inside the green room",
        "Uluwatu, Padang Padang, Lombok and Sumbawa: the reefs that made Indonesia famous", width=120, fx=.55, fy=.6, zoom=1.15),
    "world-surf-hawaii": vint("HAWAI'I", "condensed", (244, 120, 52), 30, "The Seven-Mile Miracle", "Where surfing was born",
        "Oahu's North Shore, Maui, Kauai and the Big Island, and the waves that wrote the rules", fx=.42, zoom=1.15),
    "world-surf-australia-east": vint("AUSTRALIA", "widethin", (250, 246, 236), 34, "Point-break highways", "Riding the Superbank",
        "Noosa, the Gold Coast, Byron and the long sand points south to Sydney and Bells", grade="faded", fx=.38, zoom=1.1, mask=_GREY),
    "world-surf-japan-korea": vint("JAPAN", "serif", (178, 36, 34), 30, "Typhoon swell", "Dawn patrol in Chiba",
        "Chiba, Miyazaki, Okinawa and Korea's Jeju: waves that arrive with the storms", width=150, grade="cool", fx=.42, zoom=1.2, ink="#2A2422", track=.08),
    "world-surf-maldives": vint("MALDIVES", "soft", (18, 46, 74), 30, "Atoll passes", "Ninety islands, one swell",
        "North and South Male atolls, the channel waves and the outer reefs", grade="clean", fx=.4, mask=_BLUE),
    "world-surf-mentawais-java": vint("MENTAWAI", "condensed", (34, 40, 44), 36, "Boat trips to the", "The perfect barrel",
        "Charter boats through the Mentawai chain, Nias, and the jungle reef at G-Land", grade="cool", fx=.62, mask=_GREY, ink="#1F2629"),
    "world-surf-morocco": vint("MOROCCO", "serif", (196, 86, 44), 40, "Desert right points", "Where the Sahara meets the swell",
        "Taghazout, Imsouane and the points of the Atlantic coast, down to Dakar", fx=.55, mask=_BLUE),
    "world-surf-portugal": vint("PORTUGAL", "anton", (34, 78, 150), 26, "Atlantic walls", "The giants of Nazaré",
        "Nazaré's canyon, Ericeira's reef reserve, Peniche and the Algarve", grade="faded", fy=.3, ink="#22324A"),
    "sanctuaries-sahyadri-konkan": vint("SAHYADRI", "wide", (250, 246, 232), 214, "Hidden sanctuaries · No. 01", "Small forests, big lives",
        "Reserves of the Sahyadri and the Konkan coast, and what lives in them", width=166, grade="faded", fy=.4, deck_at="top", lines_at="top"),
    "sanctuaries-malabar-southern-ghats": vint("Malabar", "italic", (112, 172, 236), 30, "Cloud and shola sanctuaries", "The blue of the high forest",
        "The southern Western Ghats, from Wayanad to the Agasthyamalai", width=160, fy=.55),
    "sanctuaries-goa-karavali": vint("KARAVALI", "soft", (232, 158, 72), 28, "Coastal wilds", "Night watch on the coast",
        "Goa, Coorg and the Malnad: sanctuaries between the sea and the Ghats", fy=.55),
    "sanctuaries-eastern-himalaya-ne": vint("EAST HIMALAYA", "condensed", (240, 228, 200), 28, "Cloud forests", "India's only ape",
        "Sanctuaries of Sikkim, Arunachal and the hill states of the north-east", grade="faded", fx=.6),
    "sanctuaries-western-himalaya": vint("WEST HIMALAYA", "condensed", (84, 58, 38), 34, "Alpine refuges", "On the edge of the sky",
        "Garhwal, Himachal and Kashmir: high sanctuaries of ibex, bharal and snow leopard", width=176, grade="faded", fx=.5, ink="#3A2A1C"),
    "sanctuaries-deccan-drylands": vint("DECCAN", "widethin", (246, 240, 222), 30, "Peninsular wilds", "Eyes in the scrub",
        "Coasts, scrub and the dry forests of the Deccan plateau", fy=.48, zoom=1.08),
    "bird-sanctuaries-india": vint("WETLANDS", "light", (250, 246, 238), 214, "Bird sanctuaries of India", "The great gathering",
        "From Bharatpur to Vedanthangal: the wetlands where India's birds come to winter", grade="faded", fx=.45, deck_at="top", lines_at="top"),
    "pocket-wild-india": vint("Pocket Wild", "italic", (246, 238, 214), 200, "India's smallest parks", "Wild, under ten square kilometres",
        "Tiny sanctuaries that hold more than their size suggests", width=170, zoom=1.18, fy=.38, deck_at="top", lines_at="top"),
})


def _series_photos():
    import glob, json, os
    d0 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    for f in glob.glob(os.path.join(d0, "world_surf_*.json")) + glob.glob(os.path.join(d0, "sanctuaries_*.json")):
        try:
            d = json.load(open(f)); c = dict(d["photos"]["cover"])
        except Exception:
            continue
        if c.get("local_file"):
            c["thumb"] = os.path.join(d0, c["local_file"])
        PHOTOS.setdefault(d["slug"], c)


_series_photos()

PHOTOS["bird-sanctuaries-india"] = {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/7/71/Dawn_at_Bharatpur.jpg/1920px-Dawn_at_Bharatpur.jpg", "page": "https://commons.wikimedia.org/wiki/File:Dawn_at_Bharatpur.jpg", "title": "Dawn at Bharatpur", "author": "Nagarjun", "license": "CC BY 2.0", "source": "Wikimedia Commons"}
DESIGNS["bird-sanctuaries-india"] = vint("WETLANDS", "light", (236, 132, 82), 30, "Bird sanctuaries of India", "Dawn at Bharatpur",
    "From Bharatpur to Vedanthangal: the wetlands where India's birds come to winter", grade="kodak", fx=.42)

# boulder editions: Hampi and Ramanagara
PHOTOS["hampi-hikes-ruins"] = {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f8/Hampi%2C_Karnataka%2C_India_1.jpg/1920px-Hampi%2C_Karnataka%2C_India_1.jpg", "page": "https://commons.wikimedia.org/wiki/File:Hampi,_Karnataka,_India_1.jpg", "title": "Virupaksha gopuram over the Manmatha tank, Hampi", "author": "Naveen R Gowda", "license": "CC BY-SA 4.0", "source": "Wikimedia Commons"}
PHOTOS["_ramanagara_photo_unused"] = {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/98/Ramadevara_Betta_Hill_%281%29%2C_Karnataka.png/1920px-Ramadevara_Betta_Hill_%281%29%2C_Karnataka.png", "page": "https://commons.wikimedia.org/wiki/File:Ramadevara_Betta_Hill_(1),_Karnataka.png", "title": "Ramadevara Betta, Ramanagara", "author": "Srishti Sethi", "license": "CC BY-SA 4.0", "source": "Wikimedia Commons"}
PHOTOS["ramanagara-boulders-hikes"] = PHOTOS["raman-daniell"] = {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/4/45/South_view_of_Sewandroog_%28South_view_of_Sewan-Droog%29_%28cropped%29.jpg/1920px-South_view_of_Sewandroog_%28South_view_of_Sewan-Droog%29_%28cropped%29.jpg", "page": "https://commons.wikimedia.org/wiki/File:South_view_of_Sewandroog_(South_view_of_Sewan-Droog)_(cropped).jpg", "title": "South view of Sewandroog (South view of Sewan-Droog) (cropped)", "author": "John William Edy / After Robert Hyde Colebrooke", "license": "Public domain", "source": "Wikimedia Commons"}
DESIGNS["hampi-hikes-ruins"] = vint("HAMPI", "soft", (236, 168, 72), 34, "Hikes, lakes and ruins", "The city of victory",
    "Matanga at dawn, Anjanadri's steps, Sanapur lake and the boulders of the Tungabhadra", width=176, grade="kodak", fx=.5, fy=.4, mask=_BLUE)
DESIGNS["ramanagara-boulders-hikes"] = vint("RAMANAGARA", "condensed", (70, 44, 28), 30, "Boulders and hikes", "The great rocks of the south",
    "Savandurga in a 1790s engraving, and the granite hills an hour from Bengaluru", grade="sepia", fx=.5, fy=.5, zoom=1.1, ink="#3A2A1C", fade=0, text="#2E2118")

# the World Crossings and India special editions (editions.py)
DESIGNS.update({
    "annapurna-circuit": vint("ANNAPURNA", "condensed", (52, 44, 36), 28, "Great crossing · Nepal", "Round the massif on foot",
        "Manang, the Thorong La at 5,416 metres and down the Kali Gandaki", grade="faded"),
    "badami-sandstone-cliffs": vint("BADAMI", "soft", (250, 240, 222), 26, "Special edition · Karnataka", "The sandstone kingdom",
        "Red cliffs, cave temples and the Chalukya towns of Pattadakal and Aihole", width=170, fx=.55),
    "bhutan-dragon-paths": vint("BHUTAN", "condensed", (250, 244, 228), 33, "Sacred paths · Himalaya", "Up to the Tiger's Nest",
        "Druk Path, Jomolhari and the cliff monasteries of the thunder dragon", fx=.45, grade="faded"),
    "coorg-chikmagalur-coffee": vint("COORG", "wide", (248, 244, 230), 40, "Special edition · Coffee country", "Where the coffee grows",
        "Abbey Falls, Mullayanagiri and the estate trails of Coorg and Chikmagalur", width=160, grade="faded", fx=.45),
    "dark-sky-deserts-india": vint("DARK SKIES", "widethin", (240, 236, 226), 28, "Special edition · After dark", "Under the Milky Way",
        "Hanle's telescopes, the white Rann and the darkest skies in India", grade="cool", fx=.5),
    "dolomites-alta-via": vint("DOLOMITES", "anton", (196, 84, 44), 26, "Great crossing · Italy", "The pale mountains",
        "Alta Via 1, hut to hut beneath the limestone towers", width=176, grade="faded", fx=.5),
    "himalayan-passes-india": vint("HIGH PASSES", "condensed", (26, 44, 76), 24, "Special edition · Himalaya", "Over the top of India",
        "Khardung La, Chang La, Kunzum and Rohtang: the roads that cross the range", fx=.5, mask=_BLUE, ink="#1A2C4C"),
    "japan-sacred-trails": vint("JAPAN", "serif", (178, 36, 34), 24, "Sacred paths · Japan", "Pilgrims' roads",
        "The Kumano Kodo, the Nakasendo and the climb to Fuji's summit", width=150, grade="kodak", fx=.42, mask=_BLUE, track=.08),
    "lofoten-arctic-fjords": vint("LOFOTEN", "wide", (166, 40, 34), 26, "Great crossing · Norway", "Above the Arctic Circle",
        "Reine, Kvalvika and the sea peaks of the Lofoten islands", width=170, grade="cool", fx=.4),
    "meghalaya-root-bridges": vint("Meghalaya", "italic", (246, 238, 214), 28, "Special edition · North-east", "Bridges that grow",
        "Nongriat's double-decker, the Umngot's clear water and the caves of the Khasi hills", width=170, grade="faded"),
    "monsoon-western-ghats": vint("MONSOON", "wide", (34, 60, 46), 26, "Special edition · June to September", "When the Ghats turn white",
        "Dudhsagar, Malshej, Amboli and the waterfalls that only run in the rains", grade="faded", fx=.5),
    "munnar-nilgiris-tea": vint("MUNNAR", "soft", (30, 78, 46), 30, "Special edition · Tea country", "The high tea hills",
        "Munnar, Wayanad and the Nilgiris, from Anamudi's rock to the shola", width=176, fx=.5, mask=_BLUE),
    "nandi-skandagiri-hills": vint("Nandi Hills", "light", (250, 248, 244), 24, "Special edition · Bengaluru", "Above the clouds",
        "Sunrise on Nandi, Skandagiri by night and the granite hills north of the city", width=176, grade="cool", fx=.55),
    "peru-inca-andes": vint("ANDES", "anton", (238, 176, 84), 26, "Sacred paths · Peru", "Roads of the Inca",
        "The Inca Trail to Machu Picchu, Salkantay and the Ausangate circuit", width=150, grade="faded", fx=.5),
    "tour-du-mont-blanc": vint("MONT BLANC", "condensed", (250, 248, 242), 26, "Great crossing · Three countries", "Round the white mountain",
        "France, Italy and Switzerland in 170 kilometres and eleven cols", fx=.5, mask=_BLUE),
    "weird-extreme-india": vint("WEIRD", "anton", (214, 70, 44), 33, "Special edition · Strange India", "A meteor made this lake",
        "Lonar's crater, floating lakes, basalt columns and the canyons nobody expects", width=150, grade="kodak", fx=.5, fy=.55, zoom=1.0),
})

PHOTOS.update({
 "annapurna-circuit": {
  "file_title": "File:Along the wire of Annapurna Circuit.JPG",
  "thumb": "/app/data/ed_photos/annapurna-circuit/cover.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Along_the_wire_of_Annapurna_Circuit.JPG",
  "width": 4608,
  "height": 3456,
  "author": "Pratapsagar",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons",
  "title": "Along the wire of Annapurna Circuit",
  "local_file": "ed_photos/annapurna-circuit/cover.jpg",
  "dl_w": 1920,
  "dl_h": 1440
 },
 "himalayan-passes-india": {
  "file_title": "File:3 Peak(leh-khardungla).jpg",
  "thumb": "/app/data/ed_photos/himalayan-passes-india/cover.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:3_Peak(leh-khardungla).jpg",
  "width": 6000,
  "height": 4000,
  "author": "Addy6697",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons",
  "title": "3 Peak(leh-khardungla)",
  "local_file": "ed_photos/himalayan-passes-india/cover.jpg",
  "dl_w": 1920,
  "dl_h": 1280
 },
 "lofoten-arctic-fjords": {
  "file_title": "File:Lofoten - Fischerdorf Reine.jpg",
  "thumb": "/app/data/ed_photos/lofoten-arctic-fjords/ch3_b.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Lofoten_-_Fischerdorf_Reine.jpg",
  "width": 5114,
  "height": 3836,
  "author": "Ralf Hüsges",
  "license": "CC BY 4.0",
  "source": "Wikimedia Commons",
  "title": "Lofoten - Fischerdorf Reine",
  "local_file": "ed_photos/lofoten-arctic-fjords/ch3_b.jpg",
  "dl_w": 1920,
  "dl_h": 1440
 },
 "nandi-skandagiri-hills": {
  "file_title": "File:Nandhi hills, Bangalore.jpg",
  "thumb": "/app/data/ed_photos/nandi-skandagiri-hills/ch3_b.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Nandhi_hills,_Bangalore.jpg",
  "width": 2048,
  "height": 1366,
  "author": "Deensonu",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons",
  "title": "Nandhi hills, Bangalore",
  "local_file": "ed_photos/nandi-skandagiri-hills/ch3_b.jpg",
  "dl_w": 1920,
  "dl_h": 1281
 },
 "peru-inca-andes": {
  "file_title": "File:Machu Picchu station, Aguas Calientes, Peru (Unsplash).jpg",
  "thumb": "/app/data/ed_photos/peru-inca-andes/ch1_a.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Machu_Picchu_station,_Aguas_Calientes,_Peru_(Unsplash).jpg",
  "width": 3072,
  "height": 2048,
  "author": "Ashim D’Silva randomlies",
  "license": "CC0",
  "source": "Wikimedia Commons",
  "title": "Machu Picchu station, Aguas Calientes, Peru (Unsplash)",
  "local_file": "ed_photos/peru-inca-andes/ch1_a.jpg",
  "dl_w": 1920,
  "dl_h": 1280
 },
 "tour-du-mont-blanc": {
  "file_title": "File:Aiguille d'Estelette Col du Mont Fortin.jpg",
  "thumb": "/app/data/ed_photos/tour-du-mont-blanc/cover.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Aiguille_d%27Estelette_Col_du_Mont_Fortin.jpg",
  "width": 4608,
  "height": 3456,
  "author": "Rémih",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons",
  "title": "Aiguille d'Estelette Col du Mont Fortin",
  "local_file": "ed_photos/tour-du-mont-blanc/cover.jpg",
  "dl_w": 1920,
  "dl_h": 1440
 },
 "bhutan-dragon-paths": {
  "thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/1a/Bhutan_%288026023699%29.jpg/1920px-Bhutan_%288026023699%29.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Bhutan_%288026023699%29.jpg",
  "title": "Bhutan (8026023699)",
  "author": "hristopher Michel",
  "license": "CC BY 2.0",
  "source": "Wikimedia Commons"
 },
 "dolomites-alta-via": {
  "thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/04/Torre_dei_Scarperi_in_the_Dolomites.jpg/1920px-Torre_dei_Scarperi_in_the_Dolomites.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Torre_dei_Scarperi_in_the_Dolomites.jpg",
  "title": "Torre dei Scarperi in the Dolomites",
  "author": "Robert J Heath",
  "license": "CC BY 2.0",
  "source": "Wikimedia Commons"
 },
 "japan-sacred-trails": {
  "thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/0c/273_Mt._Fuji_und_Heiwa_no_Torii_vom_Motohakone_Port.jpg/1920px-273_Mt._Fuji_und_Heiwa_no_Torii_vom_Motohakone_Port.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:273_Mt._Fuji_und_Heiwa_no_Torii_vom_Motohakone_Port.jpg",
  "title": "273 Mt. Fuji und Heiwa no Torii vom Motohakone Port",
  "author": "Ekki3",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "coorg-chikmagalur-coffee": {
  "thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f2/A_waterfall_at_Coorg.jpg/1920px-A_waterfall_at_Coorg.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:A_waterfall_at_Coorg.jpg",
  "title": "A waterfall at Coorg",
  "author": "Srichakra Pranav",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "monsoon-western-ghats": {
  "thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e3/Dudhsagar_Fall.jpg/1920px-Dudhsagar_Fall.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Dudhsagar_Fall.jpg",
  "title": "Dudhsagar Fall",
  "author": "Ameya Clicks",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "dark-sky-deserts-india": {
  "thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d4/IAO-Hanle-high_energy_gamma-ray_telescope-AtNight.jpg/1920px-IAO-Hanle-high_energy_gamma-ray_telescope-AtNight.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:IAO-Hanle-high_energy_gamma-ray_telescope-AtNight.jpg",
  "title": "IAO-Hanle-high energy gamma-ray telescope-AtNight",
  "author": "Indiajoe",
  "license": "CC BY-SA 3.0",
  "source": "Wikimedia Commons"
 },
 "weird-extreme-india": {
  "thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3f/Lonar.jpg/1920px-Lonar.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Lonar.jpg",
  "title": "Lonar",
  "author": "Pranabk",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "munnar-nilgiris-tea": {
  "thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/e/ee/Eravikulam_National_Park-Anamudi-WUS07191.jpg/1920px-Eravikulam_National_Park-Anamudi-WUS07191.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Eravikulam_National_Park-Anamudi-WUS07191.jpg",
  "title": "Eravikulam National Park-Anamudi-WUS07191",
  "author": "Rainer Halama",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "meghalaya-root-bridges": {
  "thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/37/Living_root_bridge%2C_Maghalaya%2C_India1.jpg/1920px-Living_root_bridge%2C_Maghalaya%2C_India1.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Living_root_bridge,_Maghalaya,_India1.jpg",
  "title": "Living root bridge, Maghalaya, India1",
  "author": "Joydeep Chakraborty",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "badami-sandstone-cliffs": {
  "thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8f/6th_-_7th_century_Badami_cave_temples_layout_exterior.jpg/1920px-6th_-_7th_century_Badami_cave_temples_layout_exterior.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:6th_-_7th_century_Badami_cave_temples_layout_exterior.jpg",
  "title": "6th - 7th century Badami cave temples layout exterior",
  "author": "Ms Sarah Welch",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 }
})
PHOTOS["weird-extreme-india"] = {"thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/9/90/Lonar_Crater_d8_1.JPG/1920px-Lonar_Crater_d8_1.JPG", "page": "https://commons.wikimedia.org/wiki/File:Lonar_Crater_d8_1.JPG", "title": "Lonar Crater d8 1", "author": "Dupisingh", "license": "CC BY-SA 3.0", "source": "Wikimedia Commons"}

PHOTOS["bhutan-dragon-paths"]["author"] = "Christopher Michel"

def _readable(page, y0, y1, goal=92, foot=False):
    """Pale lettering over a pale or busy photo cannot be read: shade that end of it just enough, easing out beyond the text."""
    a = np.asarray(page, np.float32); h = a.shape[0]; mm = h / 297
    lum = np.percentile(a[int(y0 * mm):int(y1 * mm)].mean(axis=2), 85)
    if lum <= goal:
        return page
    k = max(goal / lum, .34); y = np.arange(h, dtype=np.float32) / mm
    t = np.clip((y0 - y if foot else y - y1) / 62, 0, 1); t = t * t * (3 - 2 * t)
    return Image.fromarray((a * (k + (1 - k) * t)[:, None, None]).clip(0, 255).astype(np.uint8))


def vint2(word, font, colour, kicker, head, deck, layout="classic", width=186, grade="kodak", zoom=1.0, fx=.5, fy=.5, mask=None,
          wy=None, align="center", text="#F7F1E4", kc="#F2A91E", ink=CREAM, track=0.0, head_pt=25, top=.4, fade=.8, vs_pos=None, vl_pos=None, foot_ink=None):
    """The vintage family with its own layouts: classic (word at the head), foot (word at the foot, story up top),
    mid (word across the middle), stack (word on several lines, flush left or right), corner (word bottom-left),
    plate (the photograph set into a paper page like a printed plate), paperfoot (photo fading into paper, word printed
    on the paper) and story (no big word: the headline leads)."""
    PAPER = (236, 224, 198)
    def design(R, ctx):
        lg, strap, cr, ft = common(R, ctx, ink=ink, logo_w=76, centred=True, logo_top=10)
        if layout == "paperfoot":
            cr, ft = common(R, ctx, ink="#2E2118")[2:]
        if foot_ink:
            cr, ft = common(R, ctx, ink=foot_ink)[2:]
        th_ = ctx.get("thumb") or ""
        im = Image.open(th_).convert("RGB") if th_.startswith("/app/") else (R.photo_img(th_, 2400) if th_ else None)
        uri = ""; ty_mm = 0; wh_mm = 0
        if im is not None:
            fo, ax = VFONTS[font]
            if layout == "plate":
                X0, Y0, PW, PH = 12 * PX, 28 * PX, 186 * PX, 158 * PX
            else:
                X0, Y0, PW, PH = 0, 0, W, H
            sc = max(PW / im.width, PH / im.height) * zoom
            ph = im.resize((int(im.width * sc) + 1, int(im.height * sc) + 1), Image.LANCZOS)
            x = int(min(max(fx * ph.width - PW / 2, 0), ph.width - PW)); y = int(min(max(fy * ph.height - PH / 2, 0), ph.height - PH))
            a = np.asarray(ph.crop((x, y, x + PW, y + PH)), np.float32)
            f = ImageFont.truetype(brand_ttf("archivo") if fo == "archivo" else fo, 600)
            if ax:
                f.set_variation_by_axes(ax)
            ws = [word_img(w_, f, width, track) for w_ in (ctx.get("word") or word).split("\n")] if layout != "story" else []
            gap = int(1.6 * PX); tot = sum(t.height for t in ws) + gap * max(len(ws) - 1, 0); wh_mm = tot / PX
            ty_mm = {"classic": 33, "stack": 33, "mid": wy or 120, "plate": 190, "foot": 266 - wh_mm, "corner": 266 - wh_mm,
                     "paperfoot": 268 - wh_mm}.get(layout, wy or 33) if wy is None or layout in ("foot", "corner", "paperfoot", "plate") else wy
            def paint(arr, x0=0, y0=0):
                al = np.zeros(arr.shape[:2], np.float32); yy = int(ty_mm * PX) - y0
                for t in ws:
                    xx = {"left": 12 * PX, "right": W - 12 * PX - t.width}.get(align, (W - t.width) // 2) - x0
                    tt = np.asarray(t, np.float32) / 255
                    y1, y2 = max(yy, 0), min(yy + t.height, arr.shape[0]); x1, x2 = max(xx, 0), min(xx + t.width, arr.shape[1])
                    if y2 > y1 and x2 > x1:
                        al[y1:y2, x1:x2] = np.maximum(al[y1:y2, x1:x2], tt[y1 - yy:y2 - yy, x1 - xx:x2 - xx])
                    yy += t.height + gap
                if mask:
                    al *= _sky_mask(arr, mask, int((ty_mm + wh_mm) * PX) - y0 + 2)
                return arr * (1 - al[..., None]) + np.array(colour, np.float32) * al[..., None]
            if layout == "plate":
                a = np.asarray(_vintage(a, **GRADES[grade]), np.float32)
                pg = np.empty((H, W, 3), np.float32); pg[:] = PAPER
                pg[Y0 - 3:Y0 + PH + 3, X0 - 3:X0 + PW + 3] = (58, 42, 28); pg[Y0:Y0 + PH, X0:X0 + PW] = a
                page = Image.fromarray(paint(pg).clip(0, 255).astype(np.uint8))
            else:
                if layout != "paperfoot":
                    a = paint(a)
                a = np.asarray(_vintage(a, **GRADES[grade]), np.float32)
                if layout == "paperfoot":
                    r_ = np.clip((np.arange(H, dtype=np.float32) / H - .58) / .16, 0, 1)[:, None, None]
                    a = paint(a * (1 - r_) + np.array(PAPER, np.float32) * r_)
                page = _fade(Image.fromarray(a.clip(0, 255).astype(np.uint8)), top=top, bottom=0 if layout == "paperfoot" else fade, frac=.3)
                if layout in ("foot", "corner") and vs_pos is None and int(text[1:3], 16) > 170:
                    page = _readable(page, 32, 76)
                elif layout in ("classic", "mid", "stack") and (vs_pos is None or "Neist" in deck) and int(text[1:3], 16) > 170:
                    page = _readable(page, 226, 268, goal=74, foot=True)
            uri = R.film.to_uri(page, 88)
        lines = "".join(f'<li><b>{esc(t)}</b><span>{esc(sub)}</span></li>' for t, sub in ctx["lines"][:3])
        side = "right:12mm;left:auto;text-align:right" if align == "right" else "left:12mm"
        vs = {"classic": "bottom:31mm", "mid": "bottom:31mm", "foot": "top:36mm", "corner": f"bottom:{297 - ty_mm + 4:.0f}mm",
              "stack": f"top:{ty_mm + wh_mm + 5:.0f}mm;{side}", "plate": f"top:{ty_mm + wh_mm + 4:.0f}mm",
              "paperfoot": f"bottom:{297 - ty_mm + 3:.0f}mm", "story": "top:40mm;width:150mm"}[layout]
        vl = {"foot": "top:36mm;bottom:auto", "corner": "top:36mm;bottom:auto", "plate": f"top:{ty_mm + wh_mm + 4:.0f}mm;bottom:auto",
              "paperfoot": f"bottom:{297 - ty_mm + 3:.0f}mm", "stack": ("left:12mm;right:auto;text-align:left;bottom:31mm" if align == "right" else "bottom:31mm")}.get(layout, "bottom:31mm")
        vs = vs_pos or vs; vl = vl_pos or vl
        sw = (f'<div style="position:absolute;left:12mm;top:33mm;font:800 8pt Archivo;letter-spacing:.5em;color:{kc}">{esc(word)}</div>'
              if layout == "story" else "")
        return (f'<img class="oc-bg" src="{uri}">{strap}{lg}{sw}'
                f'<div class="vs" style="{vs};color:{text};border-color:{text}"><p class="k" style="color:{kc}">{esc(kicker)}</p>'
                f'<div class="hd" style="font-size:{head_pt}pt">{esc(ctx.get("head") or head)}</div><p>{esc(ctx.get("deck") or deck)}</p></div>'
                f'<ul class="oc-lines vl" style="{vl};color:{text}">{lines}</ul>{cr}{ft}')
    design.__name__ = "vint"
    return design

INK = "#2E2118"
# polish pass: the weakest older covers, each in a layout of its own
DESIGNS.update({
    "from-goa": vint2("AMBOLI", "condensed", (246, 240, 222), "From the city · Monsoon weekends from Goa", "When the ghats turn green",
        "Amboli, Chorla, the forests above Dudhsagar and the beaches between the storms", layout="story", head_pt=46, grade="faded", top=.7),
    "assam": vint2("ASSAM", "condensed", (240, 214, 170), "India · Assam", "The great river",
        "Majuli, the Brahmaputra's sandbars and the hills along the north bank", layout="foot", width=186, grade="kodak", top=.75),
    "from-pune": vint2("PUNE", "anton", (166, 50, 28), "From the city · Sahyadri forts", "Forts within reach",
        "Rajgad, Torna, Sinhagad and the Sahyadri weekends within 150 km of the city", width=140, grade="faded", mask=_BLUE),
    "china-south": vint2("Huang\nshan", "italic", (250, 246, 236), "China · South and Hong Kong", "Ridges of south China",
        "Huangshan's granite, the grass ridges of Wugong and the Hong Kong trails", layout="stack", align="left", width=110, grade="faded", vs_pos="bottom:31mm", vl_pos="top:36mm;bottom:auto"),
    "indonesia-east": vint2("PAPUA", "anton", (52, 40, 28), "Indonesia · Maluku and Papua", "Into the highlands",
        "The Baliem valley, its honai villages and the spice islands of Maluku", layout="paperfoot", width=150, grade="kodak", ink=CREAM, text=INK, kc="#8A3A1C"),
    "malaysia-peninsula": vint2("TAMAN\nNEGARA", "condensed", (236, 168, 72), "Malaysia · The peninsula", "Rainforest of the Main Range",
        "Taman Negara, the Cameron Highlands and the long walk up Gunung Tahan", layout="stack", align="right", width=96, grade="faded", vs_pos="bottom:31mm;left:12mm", vl_pos="bottom:31mm;right:12mm;left:auto;text-align:right"),
    "philippines-south": vint2("APO", "anton", (250, 244, 228), "Philippines · Visayas and Mindanao", "Up the highest peak",
        "Mount Apo, the Chocolate Hills and the volcanoes of the south", layout="mid", wy=178, width=112, grade="kodak", vs_pos="top:36mm", vl_pos="top:36mm;bottom:auto"),
    "karnataka": vint2("KARNATAKA", "condensed", (34, 62, 38), "India · Karnataka", "Hikes in the Western Ghats",
        "Kudremukh, Kodachadri and the grass hills of the Malnad", layout="paperfoot", width=186, grade="faded", text=INK, kc="#8A3A1C"),
    "madhya-pradesh": vint2("CENTRAL\nINDIA", "condensed", (58, 42, 28), "India · Madhya Pradesh", "Walks in the heart of India",
        "Pachmarhi's gorges, Bhimbetka's painted rocks and the Satpura hills", layout="stack", align="left", width=120, grade="faded"),
    "meghalaya": vint2("Waterfalls", "italic", (246, 240, 224), "India · Meghalaya", "Hikes to the falls",
        "Nohkalikai, the Seven Sisters and the gorges of the Khasi hills", layout="foot", width=186, grade="faded", top=.75),
    "kerala-south": vint2("AGASTHYAMALA", "condensed", (30, 44, 62), "Regional · South Kerala", "Where the Ghats end",
        "Agasthyarkoodam, Ponmudi and the hills of Gavi", grade="faded"),
    "gujarat": vint2("GIRNAR", "wide", (250, 240, 220), "India · Gujarat", "Ten thousand steps",
        "Girnar at dawn, Saputara, Pavagadh and the forest of the last lions", layout="mid", wy=128, width=170, grade="faded"),
    "place-gokarna": vint2("GOKARNA", "condensed", (250, 244, 228), "Places · Uttara Kannada", "A temple town with beaches",
        "Five beaches on one coastal walk, and the black rocks of Yana", layout="corner", align="left", width=150, grade="kodak", top=.7),
    "place-weekends-chennai": vint2("CHENNAI", "condensed", (28, 44, 66), "Weekends · Tamil Nadu", "Weekends out of Chennai",
        "Rock temples on the sea, a lagoon of flamingos, a French town and a holy mountain", width=150, grade="kodak", fx=.7),
})

PHOTOS.update({
 "from-goa": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/b/b3/Amboli_ghat%2C_sun_rays.jpg/1920px-Amboli_ghat%2C_sun_rays.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Amboli_ghat,_sun_rays.jpg",
  "title": "Amboli ghat, sun rays",
  "author": "Yashhegde",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "assam": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/7/72/Boatman_at_Majuli.jpg/1920px-Boatman_at_Majuli.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Boatman_at_Majuli.jpg",
  "title": "Boatman at Majuli",
  "author": "Shikhers",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "from-pune": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/5/56/...._Rajgad_16.JPG/1920px-...._Rajgad_16.JPG",
  "page": "https://commons.wikimedia.org/wiki/File:...._Rajgad_16.JPG",
  "title": "...",
  "author": "Abhijeet Safai",
  "license": "CC BY-SA 3.0",
  "source": "Wikimedia Commons"
 },
 "from-nashik": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/8/85/Hariharfort.jpg/1920px-Hariharfort.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Hariharfort.jpg",
  "title": "Hariharfort",
  "author": "Ccmarathe",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "china-south": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/a/ae/20230903_Huangshan.jpg/1920px-20230903_Huangshan.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:20230903_Huangshan.jpg",
  "title": "20230903 Huangshan",
  "author": "Yumeto",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "indonesia-east": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/a/ac/20170905_Papouasie_Baliem_valley_3.jpg/1920px-20170905_Papouasie_Baliem_valley_3.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:20170905_Papouasie_Baliem_valley_3.jpg",
  "title": "20170905 Papouasie Baliem valley 3",
  "author": "Lasthib",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "malaysia-peninsula": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/4/41/Cameron_Highlands%2C_Malaysia%2C_Waterfall.jpg/1920px-Cameron_Highlands%2C_Malaysia%2C_Waterfall.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Cameron_Highlands,_Malaysia,_Waterfall.jpg",
  "title": "Cameron Highlands, Malaysia, Waterfall",
  "author": "Vyacheslav Argenberg",
  "license": "CC BY 4.0",
  "source": "Wikimedia Commons"
 },
 "philippines-south": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/b/bb/Philippines_Highest_Summit.jpg/1920px-Philippines_Highest_Summit.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Philippines_Highest_Summit.jpg",
  "title": "Philippines Highest Summit",
  "author": "Margareth16",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "karnataka": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/e/e4/Kuduremukha-NationalPark_Grassland.jpg/1920px-Kuduremukha-NationalPark_Grassland.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Kuduremukha-NationalPark_Grassland.jpg",
  "title": "Kuduremukha-NationalPark Grassland",
  "author": "Manu gangadhar",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "madhya-pradesh": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/a/aa/..._Handi_Khoh_%289933731704%29.jpg/1920px-..._Handi_Khoh_%289933731704%29.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:..._Handi_Khoh_(9933731704).jpg",
  "title": "..",
  "author": "Dinesh Valke from Thane, India",
  "license": "CC BY-SA 2.0",
  "source": "Wikimedia Commons"
 },
 "meghalaya": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/b/be/Nohkalikai_falls_bikash.jpg/1920px-Nohkalikai_falls_bikash.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Nohkalikai_falls_bikash.jpg",
  "title": "Nohkalikai falls bikash",
  "author": "Bikash9c",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "goa": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/3/3e/Cabo_da_Rama_Fort%2C_South_Goa.jpg/1920px-Cabo_da_Rama_Fort%2C_South_Goa.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Cabo_da_Rama_Fort,_South_Goa.jpg",
  "title": "Cabo da Rama Fort, South Goa",
  "author": "Rupeshsarkar",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "kerala-south": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/0/06/Agasthyarkoodam_4.jpg/1920px-Agasthyarkoodam_4.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Agasthyarkoodam_4.jpg",
  "title": "Agasthyarkoodam 4",
  "author": "Sai Nath Jayan",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "gujarat": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/c/c9/Beautiful_moonrise_over_clouds_at_girnar_mountain.jpeg/1920px-Beautiful_moonrise_over_clouds_at_girnar_mountain.jpeg",
  "page": "https://commons.wikimedia.org/wiki/File:Beautiful_moonrise_over_clouds_at_girnar_mountain.jpeg",
  "title": "Beautiful moonrise over clouds at girnar mountain",
  "author": "Jay jadeja",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 }
})

PHOTOS["from-pune"]["title"] = "Rajgad 16"
PHOTOS["madhya-pradesh"]["title"] = "Handi Khoh"
DESIGNS.update({  # the word-at-the-head versions Piyush picked
    "from-nashik": vint("NASHIK", "wide", (150, 58, 34), 28, "From the city · Forts", "The flat-topped forts",
        "Salher, Harihar, Anjaneri and the climb to Saptashrungi", width=170, fx=.5, mask=_BLUE),
    "goa": vint("GOA", "serif", (176, 58, 38), 30, "India · Goa", "The coast and the forest",
        "Cabo de Rama, the southern coves and the forest trails behind them", width=120, grade="kodak"),
})

# the 18 launch-collection editions (obsessions.py): each its own word and layout
DESIGNS.update({
    "wild-water-western-ghats": vint2("PLUNGE", "anton", (250, 244, 228), "Wild Water · Vol. 01 · Western Ghats", "Pools below the falls",
        "Jog, the Sharavathi gorges and the swimming holes of the Malnad", layout="foot", width=150, grade="kodak", top=.75),
    "wild-water-konkan-coves": vint2("Coves", "italic", (252, 246, 232), "Wild Water · Vol. 02 · Konkan coast", "Secret bays of the Arabian Sea",
        "Ratnagiri's beaches, the quiet arcs of south Goa and the capes of Gokarna", width=130, grade="kodak", top=.7, fade=.9),
    "bikepacking-ladakh-spiti": vint2("ZANSKAR", "wide", (250, 244, 228), "Two Wheels · Vol. 01 · Trans-Himalaya", "Pedalling the high passes",
        "Leh's loops, the Zanskar and Suru valleys and the Pin river road", width=180, grade="faded"),
    "bikepacking-deccan-ghats": vint2("RED\nDIRT", "condensed", (250, 242, 222), "Two Wheels · Vol. 02 · South India", "Gravel loops of the Deccan",
        "Bengaluru's granite bunds, the Cauvery flats and the cols of Coorg and Chikmagalur", layout="stack", align="left", width=82, grade="kodak", kc="#F7F1E4"),
    "kayak-kerala-mangroves": vint2("KAYAK", "condensed", (246, 240, 222), "Kayak & Drift · Vol. 01 · Backwaters and estuaries", "Paddling into the mangroves",
        "Kuttanad's canals, the Munroe islands and the estuary at Kavvayi", layout="story", head_pt=33, grade="kodak", top=.7),
    "kayak-norway-fjords": vint2("FJORD", "anton", (250, 246, 236), "Kayak & Drift · Vol. 02 · Western Norway", "A paddle into the Nærøyfjord",
        "Aurland, Geiranger, the orchards of Hardanger and the islands off Nordfjord", layout="foot", width=186, grade="cool", top=.75),
    "thermal-himalaya-springs": vint2("HOT\nSPRINGS", "condensed", (242, 178, 70), "Cold Plunge & Hot Steam · Vol. 01 · Indian Himalaya", "Steam on the Parvati",
        "Manikaran, Kheerganga, the hot pools of Ladakh and the cold tarns above them", layout="stack", align="right", width=104, grade="faded", vs_pos="bottom:31mm;left:12mm", vl_pos="bottom:31mm;right:12mm;left:auto;text-align:right"),
    "thermal-iceland-geothermal": vint2("STEAM", "wide", (30, 44, 66), "Cold Plunge & Hot Steam · Vol. 02 · Iceland", "Where the ground boils",
        "Strokkur, the hot river at Reykjadalur, Landmannalaugar and the pools of Mývatn", width=176, grade="cool"),
    "underground-meghalaya-karst": vint2("KREM", "anton", (250, 244, 228), "Underground · Vol. 01 · Khasi and Jaintia hills", "Krem is Khasi for cave",
        "Mawsmai, the long caves of the Jaintia hills and the river caves of Siju", layout="foot", width=150, grade="kodak", top=.75),
    "underground-alpine-karst": vint2("Underworld", "italic", (40, 30, 24), "Underground · Vol. 02 · Classical karst", "Under the limestone",
        "Škocjan's canyon, Postojna and Predjama and the ice caves of the Dachstein", width=176, grade="faded", top=0, fade=.95, ink=INK, foot_ink=CREAM),
    "fishing-himalaya-rivers": vint2("MAHSEER", "condensed", (240, 186, 76), "Fish the Current · Vol. 01 · Himachal and Kumaon", "Golden fish of the hill rivers",
        "Tirthan, Pabbar, the Ramganga pools and the side streams of the Beas", width=176, grade="kodak"),
    "fishing-scotland-lochs": vint2("GLENS", "wide", (250, 244, 228), "Fish the Current · Vol. 02 · Scottish Highlands", "Peat water and snow",
        "The burns of Glen Coe, the Spey, the sea lochs of Argyll and Skye", layout="mid", wy=120, width=170, grade="faded"),
    "storms-arctic-aurora": vint2("Polar\nNight", "italic", (214, 240, 200), "Storm Chasers · Vol. 01 · Arctic Norway", "Chasing the aurora",
        "Tromsø, the ice walls of the Lyngen Alps, Senja and the Finnmark plateau", layout="stack", align="left", width=118, grade="clean"),
    "storms-monsoon-ghats": vint2("LANDFALL", "condensed", (246, 240, 222), "Storm Chasers · Vol. 02 · Sahyadri", "When the monsoon lands",
        "Malshej, Naneghat, Amboli, Kaas and the storm swell on the Konkan", layout="story", head_pt=48, grade="faded", top=.75),
    "sacred-groves-india": vint2("SACRED", "condensed", (244, 230, 186), "Sacred Forests · Vol. 01 · India", "The groves of the gods",
        "Devarakadus of Kodagu, the devrais of the Sahyadri and the kavus of Kerala", layout="mid", wy=150, width=186, grade="kodak"),
    "ancient-trees-redwoods": vint2("GIANTS", "condensed", (52, 34, 24), "Ancient Trees · Vol. 02 · California", "Under the redwoods",
        "Prairie Creek, Big Sur, the Giant Forest and the Mariposa grove", layout="paperfoot", width=186, grade="kodak", text=INK, kc="#8A3A1C"),
    "forage-himalaya-harvest": vint2("GUCCHI", "anton", (244, 232, 206), "Forage & Harvest · Vol. 01 · Kinnaur, Kullu and Spiti", "The spring morel hunt",
        "Gucchi in the deodar, Kullu's orchards, Kinnaur apricots and Spiti's sea buckthorn", width=150, grade="faded", zoom=1.5, fy=.52, top=.6, fade=.95),
    "forage-ghats-spice": vint2("PEPPER", "wide", (120, 36, 24), "Forage & Harvest · Vol. 02 · Idukki, Wayanad and Kodagu", "Black gold of the Ghats",
        "Cardamom in Idukki, pepper forests in Wayanad and the wild greens of the monsoon", layout="plate", width=176, grade="clean", ink=INK, text=INK, kc="#8A3A1C"),
})

PHOTOS.update({
 "bikepacking-deccan-ghats": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/f/f9/KODACHADRI.jpg/1920px-KODACHADRI.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:KODACHADRI.jpg",
  "title": "KODACHADRI",
  "author": "Adityaprasad42",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "kayak-kerala-mangroves": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/7/7c/Evening_Sunset_kayaking_view.jpg/1920px-Evening_Sunset_kayaking_view.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Evening_Sunset_kayaking_view.jpg",
  "title": "Evening Sunset kayaking view",
  "author": "Prahallads",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "kayak-norway-fjords": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/8/8f/DSC3671_-_panoramio.jpg/1920px-DSC3671_-_panoramio.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:DSC3671_-_panoramio.jpg",
  "title": "Kayak on the Nærøyfjord",
  "author": "Robert Dimov",
  "license": "CC BY-SA 3.0",
  "source": "Wikimedia Commons"
 },
 "thermal-iceland-geothermal": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/1/1a/Stroker_geyser%2C_Iceland_March_2013_%288586195167%29.jpg/1920px-Stroker_geyser%2C_Iceland_March_2013_%288586195167%29.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Stroker_geyser,_Iceland_March_2013_(8586195167).jpg",
  "title": "Stroker geyser, Iceland March 2013 (8586195167)",
  "author": "Winniepix",
  "license": "CC BY 2.0",
  "source": "Wikimedia Commons"
 },
 "storms-monsoon-ghats": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/f/f1/%281%29_Agriculture_and_rural_farms_of_India.jpg/1920px-%281%29_Agriculture_and_rural_farms_of_India.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:(1)_Agriculture_and_rural_farms_of_India.jpg",
  "title": "(1) Agriculture and rural farms of India",
  "author": "Rajarshi MITRA",
  "license": "CC BY 2.0",
  "source": "Wikimedia Commons"
 },
 "forage-ghats-spice": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/d/d0/031_R%C3%A9colte_de_poivre_Inde.jpg/1920px-031_R%C3%A9colte_de_poivre_Inde.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:031_R%C3%A9colte_de_poivre_Inde.jpg",
  "title": "The pepper harvest at Quilon, Livre des merveilles (c. 1410)",
  "author": "Boucicaut Master workshop",
  "license": "Public domain",
  "source": "Wikimedia Commons"
 },
 "fishing-scotland-lochs": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/6/64/39_Cascades_del_torrent_de_Lairig_Eilde%2C_amb_el_cim_nevat_de_l%27Stob_Coire_Raineach_al_fons.jpg/1920px-39_Cascades_del_torrent_de_Lairig_Eilde%2C_amb_el_cim_nevat_de_l%27Stob_Coire_Raineach_al_fons.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:39_Cascades_del_torrent_de_Lairig_Eilde,_amb_el_cim_nevat_de_l%27Stob_Coire_Raineach_al_fons.jpg",
  "title": "Cascades of the Lairig Eilde burn, Glen Coe",
  "author": "Enric",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "fishing-himalaya-rivers": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/8/84/Nearly_2_kg_golden_mahseer_caught_and_released_in_Kolu_river._September_2012._Bivash_Pandav_DSC_0150.jpg/1920px-Nearly_2_kg_golden_mahseer_caught_and_released_in_Kolu_river._September_2012._Bivash_Pandav_DSC_0150.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Nearly_2_kg_golden_mahseer_caught_and_released_in_Kolu_river._September_2012._Bivash_Pandav_DSC_0150.jpg",
  "title": "Nearly 2 kg golden mahseer caught and released in Kolu river. September 2012. Bivash Pandav DSC 0150",
  "author": "Ajtjohnsingh",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "underground-meghalaya-karst": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/1/13/Light_after_Darkness.jpg/1920px-Light_after_Darkness.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Light_after_Darkness.jpg",
  "title": "Light after Darkness",
  "author": "Arkadeep Bhattacharya",
  "license": "CC BY 4.0",
  "source": "Wikimedia Commons"
 },
 "forage-himalaya-harvest": {
  "thumb": "https://upload.wikimedia.org/wikipedia/commons/2/22/Nouvel_atlas_de_poche_des_champignons_comestibles_et_v%C3%A9n%C3%A9neux_%28Pl._60%29_BHL3895032.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Nouvel_atlas_de_poche_des_champignons_comestibles_et_v%C3%A9n%C3%A9neux_(Pl._60)_BHL3895032.jpg",
  "title": "Morels, Nouvel atlas de poche des champignons (1905)",
  "author": "Dumée, Paul.",
  "license": "Public domain",
  "source": "Wikimedia Commons"
 },
 "sacred-groves-india": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/7/72/%E0%B4%95%E0%B4%AE%E0%B5%8D%E0%B4%AE%E0%B4%BE%E0%B4%9F%E0%B4%82_%E0%B4%95%E0%B4%BE%E0%B4%B5%E0%B5%8D_Kammadam_Kaavu.jpg/1920px-%E0%B4%95%E0%B4%AE%E0%B5%8D%E0%B4%AE%E0%B4%BE%E0%B4%9F%E0%B4%82_%E0%B4%95%E0%B4%BE%E0%B4%B5%E0%B5%8D_Kammadam_Kaavu.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:%E0%B4%95%E0%B4%AE%E0%B5%8D%E0%B4%AE%E0%B4%BE%E0%B4%9F%E0%B4%82_%E0%B4%95%E0%B4%BE%E0%B4%B5%E0%B5%8D_Kammadam_Kaavu.jpg",
  "title": "Kammadam Kavu sacred grove, Kasaragod",
  "author": "Deepa Chandran2014",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "wild-water-western-ghats": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/4/45/Gerosoppa_Falls_or_Jog_Falls.jpg/1920px-Gerosoppa_Falls_or_Jog_Falls.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Gerosoppa_Falls_or_Jog_Falls.jpg",
  "title": "Gerosoppa Falls or Jog Falls",
  "author": "ShveataMishra",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "wild-water-konkan-coves": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/f/f5/Aare_Ware_Beach.jpg/1920px-Aare_Ware_Beach.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Aare_Ware_Beach.jpg",
  "title": "Aare Ware Beach",
  "author": "Amankr3081",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "bikepacking-ladakh-spiti": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/6/69/Bridge_connecting_Mud_village_in_Pin_Valley.jpg/1920px-Bridge_connecting_Mud_village_in_Pin_Valley.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Bridge_connecting_Mud_village_in_Pin_Valley.jpg",
  "title": "Bridge connecting Mud village in Pin Valley",
  "author": "Sumita Roy Dutta",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "thermal-himalaya-springs": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/2/29/Gurdwara_Manikaran.jpg/1920px-Gurdwara_Manikaran.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Gurdwara_Manikaran.jpg",
  "title": "Gurdwara Manikaran",
  "author": "Shrayash29",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "underground-alpine-karst": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/5/53/Below_Predjama_Castle_%2814014450130%29.jpg/1920px-Below_Predjama_Castle_%2814014450130%29.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Below_Predjama_Castle_(14014450130).jpg",
  "title": "Below Predjama Castle (14014450130)",
  "author": "Gord Webster from Victoria, Canada",
  "license": "CC BY-SA 2.0",
  "source": "Wikimedia Commons"
 },
 "storms-arctic-aurora": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/1/17/Aurora_borealis_substorm_at_Brosmetinden_Kval%C3%B8ya_Troms%C3%B8_by_Alshemal_Norway_%28September_2025%29.jpg/1920px-Aurora_borealis_substorm_at_Brosmetinden_Kval%C3%B8ya_Troms%C3%B8_by_Alshemal_Norway_%28September_2025%29.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Aurora_borealis_substorm_at_Brosmetinden_Kval%C3%B8ya_Troms%C3%B8_by_Alshemal_Norway_(September_2025).jpg",
  "title": "Aurora borealis substorm at Brosmetinden Kvaløya Tromsø by Alshemal Norway (September 2025)",
  "author": "Alshemal Norway",
  "license": "CC BY 4.0",
  "source": "Wikimedia Commons"
 },
 "ancient-trees-redwoods": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/2/21/In_the_Land_of_the_Giants_%287975508659%29.jpg/1920px-In_the_Land_of_the_Giants_%287975508659%29.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:In_the_Land_of_the_Giants_(7975508659).jpg",
  "title": "In the Land of the Giants (7975508659)",
  "author": "Justin Vidamo from Fremont, United Sta",
  "license": "CC BY 2.0",
  "source": "Wikimedia Commons"
 }
})

# wave 2 (wave2.py): 20 more launch editions, each its own word and layout
DESIGNS.update({
    "wild-water-meghalaya-rivers": vint2("GLASS", "wide", (250, 246, 236), "Wild Water · Vol. 03 · Meghalaya", "A river clear as glass",
        "The Umngot at Dawki and Shnongpdeng, Krang Suri and the gorges of the west Khasi hills", layout="foot", width=170, grade="kodak", top=.75, vs_pos="bottom:62mm", vl_pos="bottom:62mm", kc="#F7F1E4"),
    "bikepacking-rajasthan-forts": vint2("THAR", "anton", (242, 182, 84), "Two Wheels · Vol. 05 · Rajasthan", "Gravel to the forts",
        "Udaipur's lake ridges, Kumbhalgarh's wall, Chittorgarh and the desert edge at Pushkar", width=150, grade="faded"),
    "roads-atlas-caravans": vint2("KASBAH", "anton", (250, 238, 214), "Ancient Roads · Vol. 06 · High Atlas", "Salt roads to the Sahara",
        "Imlil, the earthen villages of Azzaden, Telouet and the Ourika valley", width=176, grade="kodak", top=.85),
    "capes-india-lighthouses": vint2("BEACONS", "wide", (120, 36, 24), "Edge of the Earth · Vol. 01 · Konkan and Goa", "Lamps above the Arabian Sea",
        "Kennery, Korlai and Janjira, the bluffs at Jaigad, Sindhudurg and Aguada", layout="paperfoot", width=176, grade="sepia", ink=INK, text=INK, kc="#8A3A1C"),
    "capes-scottish-hebrides": vint2("Outer\nIsles", "italic", (34, 44, 52), "Edge of the Earth · Vol. 02 · Skye, Harris and Lewis", "Storm lights of the west",
        "Neist Point, the sands of Luskentyre, the Butt of Lewis and Barra", layout="stack", align="right", width=110, grade="faded", top=0, ink=INK, foot_ink=CREAM, vs_pos="bottom:31mm;left:12mm", vl_pos="bottom:31mm;right:12mm;left:auto;text-align:right", kc="#F7F1E4"),
    "capes-brittany-atlantic": vint2("FINISTÈRE", "wide", (250, 244, 228), "Edge of the Earth · Vol. 03 · Brittany", "Where the land ends",
        "The Pointe du Raz, the pink granite coast, Crozon and Belle-Île", width=186, grade="kodak")
})

PHOTOS.update({
 "wild-water-meghalaya-rivers": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/2/2e/Boating_in_Dawki.jpg/1920px-Boating_in_Dawki.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Boating_in_Dawki.jpg",
  "title": "Boating in Dawki",
  "author": "Jyotishkardey",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "bikepacking-rajasthan-forts": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/a/a7/Jaisalmer%2C_Rajasthan%2C_India_-_panoramio_%283%29.jpg/1920px-Jaisalmer%2C_Rajasthan%2C_India_-_panoramio_%283%29.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Jaisalmer,_Rajasthan,_India_-_panoramio_(3).jpg",
  "title": "A desert road near Jaisalmer",
  "author": "Blue cab",
  "license": "CC BY 3.0",
  "source": "Wikimedia Commons"
 },
 "roads-atlas-caravans": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/9/9c/%22Hervorragendes_Beispiel_marokkanischer_Lehmbauarchitektur%22._05.jpg/1920px-%22Hervorragendes_Beispiel_marokkanischer_Lehmbauarchitektur%22._05.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:%22Hervorragendes_Beispiel_marokkanischer_Lehmbauarchitektur%22._05.jpg",
  "title": "Aït Benhaddou, a ksar on the old caravan route",
  "author": "Holger Uwe Schmitt",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "capes-brittany-atlantic": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/e/e1/20150924_FishingAt_PointeDuRaz_DSC06958-2_PtrQs_PtrQs.jpg/1920px-20150924_FishingAt_PointeDuRaz_DSC06958-2_PtrQs_PtrQs.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:20150924_FishingAt_PointeDuRaz_DSC06958-2_PtrQs_PtrQs.jpg",
  "title": "Fishing at the Pointe du Raz",
  "author": "PtrQs",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "capes-india-lighthouses": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/c/ca/Lighthouse_on_Kennery_Island.jpg/1920px-Lighthouse_on_Kennery_Island.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Lighthouse_on_Kennery_Island.jpg",
  "title": "Lighthouse on Kennery Island (19th-century engraving)",
  "author": "Unknown author",
  "license": "Public domain",
  "source": "Wikimedia Commons"
 },
 "capes-scottish-hebrides": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/9/97/Cliffs_and_Neist_Point_Lighthouse_%282013%29.jpg/1920px-Cliffs_and_Neist_Point_Lighthouse_%282013%29.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Cliffs_and_Neist_Point_Lighthouse_(2013).jpg",
  "title": "Cliffs and Neist Point Lighthouse (2013)",
  "author": "JoachimKohler-HB",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 }
})

# wave 3 (wave3.py): 6 picked launch-edition covers
DESIGNS.update({
    "thermal-nordic-saunas": vint2("SAUNA", "wide", (250, 244, 228), "Cold Plunge & Hot Steam · Vol. 04 · Scandinavia", "Heat, then the fjord",
        "Oslo's floating baths, the warm rocks of the Swedish coast and ice holes in Dalarna", width=176, grade="cool", top=.75),
    "thermal-new-zealand-rotorua": vint2("SULPHUR", "wide", (44, 32, 24), "Cold Plunge & Hot Steam · Vol. 06 · Taupō volcanic zone", "Boiling water in the fern",
        "Rotorua's bush streams, Waimangu, Wai-O-Tapu, Taupō and the Tongariro ridge", width=176, grade="kodak", top=0, fade=.9, ink=INK, foot_ink=CREAM),
    "underground-lava-tubes": vint2("MOLTEN", "anton", (250, 236, 210), "Underground · Vol. 04 · Hawaiʻi Island", "Rivers of cooled basalt",
        "Nāhuku, the Kaūmana conduits, the Kazumura system and the dark fields of Mauna Loa", layout="foot", width=160, grade="kodak", top=.6),
    "canyons-india-gorges": vint2("PENNAR", "wide", (52, 28, 18), "Canyons & Gorges · Vol. 01 · Deccan and central India", "Red walls above the river",
        "The Gandikota gorge, the marble rocks of Bhedaghat, Araku and the Chambal ravines", width=170, grade="kodak", top=0, fade=.9, ink=INK, foot_ink=CREAM),
    "canyons-europe-limestone": vint2("Emerald", "italic", (250, 246, 236), "Canyons & Gorges · Vol. 03 · Haute-Provence", "Green water 700 metres down",
        "The Sentier Blanc-Martel, Sainte-Croix, Moustiers and the Imbut", layout="corner", align="left", width=150, grade="kodak", top=.7),
    "ruins-mediterranean-villages": vint2("ROCCA", "anton", (250, 240, 220), "Ruins & Forgotten Forts · Vol. 03 · Central Italy", "Stone hamlets above the clouds",
        "Rocca Calascio, Civita di Bagnoregio, Santo Stefano and the abbeys of Umbria", width=140, grade="kodak", top=.5),
})

PHOTOS.update({
 "thermal-nordic-saunas": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/b/b3/Sauna_at_%C3%98ye_and_summits_behind_Hj%C3%B8rundfjorden%2C_%C3%98rsta%2C_M%C3%B8re_og_Romsdal%2C_Norway%2C_2025_May.jpg/1920px-Sauna_at_%C3%98ye_and_summits_behind_Hj%C3%B8rundfjorden%2C_%C3%98rsta%2C_M%C3%B8re_og_Romsdal%2C_Norway%2C_2025_May.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Sauna_at_%C3%98ye_and_summits_behind_Hj%C3%B8rundfjorden,_%C3%98rsta,_M%C3%B8re_og_Romsdal,_Norway,_2025_May.jpg",
  "title": "Sauna at Øye under the summits of the Hjørundfjord",
  "author": "Ximonic (Simo Räsänen)",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "thermal-new-zealand-rotorua": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/3/39/Champagne_Pool_Wai-O-Tapu_2_%2831082101254%29.jpg/1920px-Champagne_Pool_Wai-O-Tapu_2_%2831082101254%29.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Champagne_Pool_Wai-O-Tapu_2_(31082101254).jpg",
  "title": "Champagne Pool Wai-O-Tapu 2 (31082101254)",
  "author": "Tony Hisgett from Birmingham, UK",
  "license": "CC BY 2.0",
  "source": "Wikimedia Commons"
 },
 "canyons-india-gorges": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/5/57/View_at_Gandikota.jpg/1920px-View_at_Gandikota.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:View_at_Gandikota.jpg",
  "title": "Sunset over the Gandikota gorge",
  "author": "Mithil Byri",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "ruins-mediterranean-villages": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/f/f4/Alba_al_Castello.jpg/1920px-Alba_al_Castello.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Alba_al_Castello.jpg",
  "title": "Dawn at Rocca Calascio",
  "author": "NicolaCafaro.ph",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "underground-lava-tubes": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/2/25/1959_eruption_of_Kilauea_Volcano.jpg/1920px-1959_eruption_of_Kilauea_Volcano.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:1959_eruption_of_Kilauea_Volcano.jpg",
  "title": "1959 eruption of Kilauea Volcano",
  "author": "Hawaii Volcano Observatory, USGS",
  "license": "Public domain",
  "source": "Wikimedia Commons"
 },
 "canyons-europe-limestone": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/e/e2/101_D952%2C_04360_La_Palud-sur-Verdon%2C_France_-_panoramio.jpg/1920px-101_D952%2C_04360_La_Palud-sur-Verdon%2C_France_-_panoramio.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:101_D952,_04360_La_Palud-sur-Verdon,_France_-_panoramio.jpg",
  "title": "101 D952, 04360 La Palud-sur-Verdon, France - panoramio",
  "author": "michel3333FR",
  "license": "CC BY-SA 3.0",
  "source": "Wikimedia Commons"
 }
})

# india54 batch 2 (india54.py): 12 picked covers
DESIGNS.update({
    "ghats-karnataka-rainforest": vint2("BISLE", "wide", (250, 244, 228), "Old Ghat Roads & Hairpin Passes · Vol. 03 · Hassan, Kodagu & DK", "Old ghat roads through the rain",
        " across Hassan, Kodagu & DK.", width=150, grade="cool"),
    "ghats-nilgiri-wayanad": vint2("HORNBILL", "condensed", (244, 196, 110), "Old Ghat Roads & Hairpin Passes · Vol. 04 · TN & Kerala Hairpins", "Forty hairpins through lion-tail forest",
        "Valparai 40 bends, Sigur 36 hairpins and Wayanad ghats", width=186, grade="kodak"),
    "ghats-vindhya-aravalli": vint2("MEWAR", "condensed", (70, 34, 20), "Old Ghat Roads & Hairpin Passes · Vol. 06 · Rajasthan & Madhya Pradesh", "Ochre passes and stone palaces",
        "Goram Ghat, Haldighati turmeric earth and Mandu escarpment", width=150, grade="kodak", top=0, fade=.9, ink=INK, foot_ink=CREAM),
    "coast-kutch-saurashtra": vint2("Kathiawar", "italic", (120, 36, 24), "India's Forgotten Coast · Vol. 01 · Gujarat Coast", "White dunes and carved sea caves",
        "Diu limestone cliffs, Mandvi dhows and Dwarka edges", layout="paperfoot", width=170, grade="sepia", ink=INK, text=INK, kc="#8A3A1C"),
    "coast-karavali-karnataka": vint2("ESTUARY", "anton", (250, 206, 130), "India's Forgotten Coast · Vol. 02 · Uttara & Dakshina Kannada", "Hexagonal basalt and calm estuaries",
        "Karwar, Honnavar, Maravanthe and St. Mary’s Islands", layout="foot", width=170, grade="kodak", top=.7),
    "craft-bababudangiri-coffee": vint2("Arabica", "italic", (250, 240, 216), "India's Living Crafts, Estates & Villages · Vol. 01 · Chikmagalur & Coorg", "Shade-grown beans beneath mist",
        "Chikmagalur heritage plots, Coorg estates and estate walks", layout="mid", wy=110, width=160, grade="kodak"),
    "craft-darjeeling-assam-tea": vint2("FIRST FLUSH", "condensed", (40, 50, 30), "India's Living Crafts, Estates & Villages · Vol. 02 · Bengal, Assam & Kangra", "Two leaves and a tender bud",
        "Darjeeling slopes, Jorhat gardens and Kangra family plots", width=186, grade="kodak", top=0, fade=.9, ink=INK, foot_ink=CREAM),
    "craft-kutch-shekhawati": vint2("INDIGO", "wide", (36, 44, 100), "India's Living Crafts, Estates & Villages · Vol. 03 · Gujarat & Rajasthan", "Indigo stamps and painted havelis",
        "Bhujodi looms, Ajrakhpur dye vats and Shekhawati murals", width=170, grade="kodak"),
    "craft-chettinad-malabar-spice": vint2("SPICE", "anton", (250, 244, 228), "India's Living Crafts, Estates & Villages · Vol. 05 · Tamil Nadu & Kerala", "Lime plaster, teak and pepper ports",
        "Athangudi tile kilns, Karaikudi mansions and Kochi warehouses", layout="foot", width=140, grade="kodak", top=.7),
    "seasons-firefly-forests": vint2("SPARKS", "wide", (40, 46, 30), "India's Micro-Seasons · Vol. 01 · Sahyadri Foothills", "Ten thousand sparks before the rain",
        "Purushwadi, Bhandardara, Rajmachi and Prabalmachi in May–June", width=170, grade="kodak", top=0, fade=.9, ink=INK, foot_ink=CREAM),
    "seasons-monsoon-blooms": vint2("BLOOM", "anton", (34, 44, 40), "India's Micro-Seasons · Vol. 02 · Chamoli & Western Ghats", "Six hundred colours after snowmelt",
        "Valley of Flowers, Hemkund, Kaas and rare Neelakurinji cycles", width=150, grade="kodak", top=0, fade=.9, ink=INK, foot_ink=CREAM),
    "seasons-spring-rhododendrons": vint2("Burans", "italic", (150, 30, 40), "India's Micro-Seasons · Vol. 06 · Garhwal, Sikkim & Bengal", "Scarlet canopies below fresh snow",
        "Chopta–Deoriatal, Barsey, Singalila and March mountain fire", width=150, grade="faded", top=0, fade=.9, ink=INK, foot_ink=CREAM),
})

PHOTOS.update({
 "ghats-karnataka-rainforest": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/2/2c/Bisle_Ghat_%286586797333%29.jpg/1920px-Bisle_Ghat_%286586797333%29.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Bisle_Ghat_(6586797333).jpg",
  "title": "Bisle Ghat",
  "author": "Ashwin Kumar from Bangalore, India",
  "license": "CC BY-SA 2.0",
  "source": "Wikimedia Commons"
 },
 "ghats-nilgiri-wayanad": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/2/28/Great_Hornbill_%28Buceros_bicornis%29_Valparai_Ficus_microcarpa_DSCN3999%2C_Western_Ghats%2C_Tamil_Nadu%2C_India_05.jpg/1920px-Great_Hornbill_%28Buceros_bicornis%29_Valparai_Ficus_microcarpa_DSCN3999%2C_Western_Ghats%2C_Tamil_Nadu%2C_India_05.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Great_Hornbill_(Buceros_bicornis)_Valparai_Ficus_microcarpa_DSCN3999,_Western_Ghats,_Tamil_Nadu,_India_05.jpg",
  "title": "Great hornbill near Valparai",
  "author": "Rohitjahnavi",
  "license": "CC BY 4.0",
  "source": "Wikimedia Commons"
 },
 "ghats-vindhya-aravalli": {
  "thumb": "/app/data/india54_photos/ghats-vindhya-aravalli/cover.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Gate_in_Mandu_01.jpg",
  "title": "Gate in Mandu 01",
  "author": "Bernard Gagnon",
  "license": "CC BY-SA 3.0",
  "source": "Wikimedia Commons"
 },
 "coast-kutch-saurashtra": {
  "thumb": "/app/data/india54_photos/coast-kutch-saurashtra/cover.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:%22The_Temple_Fort_of_Dwarka,_at_the_entrance_of_the_Gulf_of_Kutch,%22_from_the_Illustrated_London_News,_1860.jpg",
  "title": "\"The Temple Fort of Dwarka, at the entrance of the Gulf of Kutch,\" from the Illustrated London News, 1860",
  "author": "Unknown artist Unknown artist , ILN St",
  "license": "Public domain",
  "source": "Wikimedia Commons"
 },
 "coast-karavali-karnataka": {
  "thumb": "/app/data/india54_photos/coast-karavali-karnataka/ch4_b.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Maravanthe_Beach.jpg",
  "title": "Maravanthe Beach",
  "author": "Bharath Badakere",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "craft-bababudangiri-coffee": {
  "thumb": "/app/data/india54_photos/craft-bababudangiri-coffee/cover.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Coffee_shots.jpg",
  "title": "Coffee shots",
  "author": "Rishita Bhattacharya",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "craft-darjeeling-assam-tea": {
  "thumb": "/app/data/india54_photos/craft-darjeeling-assam-tea/cover.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:A_tea_estate_in_Dibrugarh_district,_Assam.jpg",
  "title": "A tea estate in Dibrugarh district, Assam",
  "author": "Joli",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "craft-kutch-shekhawati": {
  "thumb": "/app/data/india54_photos/craft-kutch-shekhawati/cover.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:1100_Khidkiyon_Ki_Haveli.jpg",
  "title": "1100 Khidkiyon Ki Haveli",
  "author": "Sharvarism",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "craft-chettinad-malabar-spice": {
  "thumb": "/app/data/india54_photos/craft-chettinad-malabar-spice/editor.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Cheenavala_Fort_Kochi.jpg",
  "title": "Cheenavala Fort Kochi",
  "author": "Tamanpreet Kaur",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "seasons-firefly-forests": {
  "thumb": "/app/data/india54_photos/seasons-firefly-forests/cover.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Bhandardara_mountain_way,nashik.jpg",
  "title": "Bhandardara mountain way,nashik",
  "author": "Mahi29",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "seasons-monsoon-blooms": {
  "thumb": "/app/data/india54_photos/seasons-monsoon-blooms/cover.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:%22Flowers_Blossom_At_valley_of_flowers_Chamoli,_India%22_15.jpg",
  "title": "\"Flowers Blossom At valley of flowers Chamoli, India\" 15",
  "author": "Naresh Chandra",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "seasons-spring-rhododendrons": {
  "thumb": "/app/data/india54_photos/seasons-spring-rhododendrons/hero_1.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Gurans_Ghorepaani_10.jpg",
  "title": "Gurans Ghorepaani 10",
  "author": "Pratap Baniya",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 }
})

# india54 batch 1 (india54.py): 6 picked covers
DESIGNS.update({
    "grasslands-uttarakhand-bugyals": vint2("Bugyals", "italic", (250, 244, 228), "Bugyals & Sholas · Vol. 01 · Garhwal & Kumaon", "Velvet meadows under Nanda Devi",
        "Dayara, Bedni, Ali and Panwali alpine pastures of Garhwal", layout="foot", width=150, grade="kodak", top=.7),
    "grasslands-kudremukh-sholas": vint2("KUDREMUKH", "condensed", (250, 244, 228), "Bugyals & Sholas · Vol. 05 · Chikmagalur & Hassan", "Rolling green folds of Malnad",
        "Kudremukh, Netravathi, Tadiandamol and Pushpagiri crests", layout="foot", width=186, grade="kodak", top=.7),
    "grasslands-northeast-meadows": vint2("Dz\u00fckou", "italic", (250, 246, 236), "Bugyals & Sholas · Vol. 06 · Nagaland, Manipur & Sikkim", "Bamboo valleys above the clouds",
        "Dzukou lilies, Shirui Kashong and Singalila ridge walks", layout="mid", wy=110, width=150, grade="faded"),
    "parikrama-nallamala-shrines": vint2("SRISAILAM", "wide", (70, 34, 20), "India's Sacred Mountain Parikramas · Vol. 03 · Andhra & Telangana", "Forest canyons and stone stairs",
        "Ahobilam, Srisailam, Srivari Mettu and Tirumala hill paths", width=180, grade="kodak", top=0, fade=.9, ink=INK, foot_ink=CREAM),
    "northeast-assam-rainforests": vint2("MAJULI", "condensed", (250, 244, 228), "The Unmapped Northeast · Vol. 05 · Brahmaputra & Upper Assam", "River islands and rain canopy",
        "Majuli satras, Dehing Patkai, Haflong and Jatinga hills", layout="mid", wy=105, width=170, grade="kodak"),
    "rail-overnight-express-weekends": vint2("OVERNIGHT", "condensed", (250, 236, 180), "India by Rail & Trail · Vol. 06 · BLR, BOM & DEL Hubs", "Board Friday night, hike at dawn",
        "Hampi, Gokarna, Kotdwara, Abu Road and classic hub hops", width=186, grade="kodak"),
})

PHOTOS.update({
 "grasslands-uttarakhand-bugyals": {
  "thumb": "/app/data/india54_photos/grasslands-uttarakhand-bugyals/cover.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:En_route_to_Dayara_Bugyal_at_Gui_camp_01.jpg",
  "title": "En route to Dayara Bugyal at Gui camp 01",
  "author": "Satdeep Gill",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "grasslands-kudremukh-sholas": {
  "thumb": "https://thumb.wikimedia.org/wikipedia/commons/thumb/0/08/Kudremukha_National_Park.jpg/1920px-Kudremukha_National_Park.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Kudremukha_National_Park.jpg",
  "title": "Kudremukh ridges",
  "author": "Shahid Nawaz Landge",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "grasslands-northeast-meadows": {
  "thumb": "/app/data/india54_photos/grasslands-northeast-meadows/ch3_b.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:2024-03-10_Kumbhakarna,_Kangchenjunga_and_Pandim_mountains_seen_from_Sandakphu_1.jpg",
  "title": "2024-03-10 Kumbhakarna, Kangchenjunga and Pandim mountains seen from Sandakphu 1",
  "author": "Alexkom000",
  "license": "CC BY 4.0",
  "source": "Wikimedia Commons"
 },
 "parikrama-nallamala-shrines": {
  "thumb": "/app/data/india54_photos/parikrama-nallamala-shrines/back.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:Nallamala_Hills_near_Srisailam_01.jpg",
  "title": "Nallamala Hills near Srisailam 01",
  "author": "Rajib Ghosh",
  "license": "CC BY 2.0",
  "source": "Wikimedia Commons"
 },
 "northeast-assam-rainforests": {
  "thumb": "/app/data/india54_photos/northeast-assam-rainforests/ch4_b.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:A_bamboo_bridge_on_Luhit_river,_Majuli,_Assam1.jpg",
  "title": "A bamboo bridge on Luhit river, Majuli, Assam1",
  "author": "Joli Rumi",
  "license": "CC BY-SA 4.0",
  "source": "Wikimedia Commons"
 },
 "rail-overnight-express-weekends": {
  "thumb": "/app/data/india54_photos/rail-overnight-express-weekends/ch1_a.jpg",
  "page": "https://commons.wikimedia.org/wiki/File:A_train_in_Barog_station_in_India.jpg",
  "title": "A train in Barog station in India",
  "author": "oatsy40",
  "license": "CC BY 2.0",
  "source": "Wikimedia Commons"
 }
})
