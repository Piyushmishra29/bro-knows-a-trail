#!/usr/bin/env python3
"""Glovebox "look inside" pages, map pins and whole-shelf ZIPs.

  look  : render a few inside pages of each guide to WebP and list them in files.json
          python3 db/glovebox_look.py look --pdfs ~/bkat-print-samples/library --coords pins.json
  refresh: take corrected PDFs: copy them in, redraw covers, update pages and size, redo the pages
          python3 db/glovebox_look.py refresh --pdfs ~/bkat-print-samples/library
  share : a page per book at book/<id>/ with its own share card (link previews)
  thumbs: small covers (thumbs/<id>.webp, 240 px) for the cover wall (#154) and covers-m/<id>.webp (360 px) for the shelves (#160)
          python3 db/glovebox_look.py thumbs
  homecard: the home page's share card (card.jpg) from the covers, with the guide count (#157)
          python3 db/glovebox_look.py homecard
  zips  : build one ZIP per shelf next to files.json and write zips.json (run where the PDFs live)
          python3 db/glovebox_look.py zips

GLOVEBOX_DIR points at the folder holding files.json (default db/web/glovebox).
Pages are picked by their running head, so the order is the same in every book:
the area map, the first trail's photo and map pages, the numbers, the photo essay, when to go.
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

GB = Path(os.environ.get("GLOVEBOX_DIR", Path(__file__).resolve().parent / "web" / "glovebox"))
WANT = [("map", r"the lay of the land"), ("trail", None), ("trail2", None),
        ("numbers", r"\bin numbers\b"), ("photos", r"seen from the trail"), ("months", r"^\s*when to go")]
# other editions name their sections differently; pages are taken in this order, first match each
WANT_BY = {
    "wild-": [("map", r"the lie of the land"), ("animal", r"^0?6 "), ("animal2", r"^0?7 "), ("numbers", r"\bin numbers\b"),
              ("birds", r"birds to look for"), ("months", r"through the year")],
    "surf-": [("breaks", r"every break"), ("map", r"°[0-9]+′e"), ("photo", r"^\d\d photo:"), ("photo2", r"^\d\d photo:"),
              ("learn", r"learning to surf")],
    "place-": [("map", r"the map, the season"), ("places", r"the places \d"), ("photo", r"^\d\d [a-z]"), ("walks", r"two walks"),
               ("history", r"\bhistory\b"), ("festivals", r"festivals")],
    "caves-": [("map", r"the underground atlas"), ("numbers", r"\bin numbers\b"), ("chapter", r"chapter 01"),
               ("photo", r"^\d\d photo:"), ("photo2", r"^\d\d photo:"), ("life", r"life in the dark")],
}
WIDTH, QUALITY = 900, 74


def page_texts(pdf):
    n = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout).group(1))
    out = []
    for p in range(1, n + 1):
        t = subprocess.run(["pdftotext", "-f", str(p), "-l", str(p), pdf, "-"], capture_output=True, text=True).stdout
        out.append(" ".join(t.split())[:400].lower())
    return out


def pick(texts, fid=""):
    got, used = [], set()
    rules = next((v for k, v in WANT_BY.items() if fid.startswith(k)), None)
    if rules:
        for key, rx in rules:
            i = next((i for i, t in enumerate(texts) if i > 0 and i not in used and "inside this issue" not in t and re.search(rx, t)), None)
            if i is not None:
                used.add(i); got.append((key, i))
        if len(got) >= 4:
            return got
    # the contents page names every section, so it never counts as one
    first = lambda rx: next((i for i, t in enumerate(texts) if i > 0 and i not in used
                             and "inside this issue" not in t and re.search(rx, t)), None)
    lay = first(WANT[0][1])
    for key, rx in WANT:
        if key == "trail":
            i = lay + 1 if lay is not None and lay + 1 < len(texts) else None
        elif key == "trail2":
            i = lay + 2 if lay is not None and lay + 2 < len(texts) else None
        else:
            i = first(rx)
        if i is not None and i not in used:
            used.add(i); got.append((key, i))
    if len(got) < 4:  # unexpected layout: fall back to the opening pages
        got += [("page", i) for i in range(1, min(len(texts), 7)) if i not in used][:6 - len(got)]
    return got


# covers and pages are cached for a month under fixed names, so links carry the PDF's hash
def ver(f):
    m = re.search(r"[?&]v=(\w+)", f.get("file", ""))
    return f"?v={m.group(1)}" if m else ""


def refresh(args):
    from PIL import Image
    files = json.loads((GB / "files.json").read_text())
    (GB / "pdf").mkdir(exist_ok=True); (GB / "covers").mkdir(exist_ok=True)
    for f in files:
        src = Path(args.pdfs) / f"{f['id']}.pdf"
        if not src.exists():
            print("no pdf", f["id"], file=sys.stderr); continue
        dst = GB / "pdf" / src.name
        shutil.copyfile(src, dst)
        h = hashlib.md5(dst.read_bytes()).hexdigest()[:8]
        info = subprocess.run(["pdfinfo", str(dst)], capture_output=True, text=True).stdout
        f["pages"] = int(re.search(r"^Pages:\s+(\d+)", info, re.M).group(1))
        f["bytes"] = dst.stat().st_size
        f["file"] = f"pdf/{src.name}?v={h}"
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["pdftoppm", "-f", "1", "-l", "1", "-png", "-scale-to-x", "900", "-scale-to-y", "-1", str(dst), f"{td}/c"], check=True)
            Image.open(next(Path(td).glob("c*.png"))).convert("RGB").save(GB / "covers" / f"{f['id']}.webp", "WEBP", quality=82, method=6)
        f["cover"] = f"covers/{f['id']}.webp?v={h}"
        f["look"] = None
        print("refreshed", f["id"], f["pages"], "pages")
    (GB / "files.json").write_text(json.dumps(files, ensure_ascii=False, indent=1) + "\n")
    args.only = None; args.force = True; args.coords = None
    look(args)
    thumbs(args)


def thumbs(args):
    """240 px covers for the hero wall and 360 px ones for the shelves; the 900 px cover is only for the book sheet."""
    from PIL import Image
    files = json.loads((GB / "files.json").read_text())
    (GB / "thumbs").mkdir(exist_ok=True); (GB / "covers-m").mkdir(exist_ok=True)
    for f in files:
        src = GB / "covers" / f"{f['id']}.webp"
        if not src.exists():
            print("no cover", f["id"], file=sys.stderr); continue
        im = Image.open(src).convert("RGB")
        im.resize((240, round(im.height * 240 / im.width)), Image.LANCZOS).save(GB / "thumbs" / f"{f['id']}.webp", "WEBP", quality=72, method=6)
        f["thumb"] = f"thumbs/{f['id']}.webp" + ver(f)
        # shelf cards draw covers about 180 px wide; 360 px covers 2x screens at a sixth of the 900 px file (#160)
        im.resize((360, round(im.height * 360 / im.width)), Image.LANCZOS).save(GB / "covers-m" / f"{f['id']}.webp", "WEBP", quality=76, method=6)
        f["mid"] = f"covers-m/{f['id']}.webp" + ver(f)
    (GB / "files.json").write_text(json.dumps(files, ensure_ascii=False, indent=1) + "\n")
    print("thumbs:", len(files))


def look(args):
    from PIL import Image  # only needed for rendering pages
    files = json.loads((GB / "files.json").read_text())
    pins = json.loads(Path(args.coords).read_text()) if args.coords else {}
    for f in files:
        if f["id"] in pins:
            f["at"] = pins[f["id"]]
        pdf = Path(args.pdfs) / f"{f['id']}.pdf"
        if not pdf.exists():
            print("no pdf", f["id"], file=sys.stderr); continue
        if args.only and f["id"] not in args.only.split(","):
            continue
        if f.get("look") and not (args.force or args.only):
            continue
        dest = GB / "look" / f["id"]; dest.mkdir(parents=True, exist_ok=True)
        for old in dest.glob("*.webp"):
            old.unlink()
        pages = []
        for n, (key, i) in enumerate(pick(page_texts(str(pdf)), f["id"])):
            with tempfile.TemporaryDirectory() as td:
                subprocess.run(["pdftoppm", "-f", str(i + 1), "-l", str(i + 1), "-scale-to-x", str(WIDTH), "-scale-to-y", "-1",
                                "-png", str(pdf), f"{td}/p"], check=True)
                png = next(Path(td).glob("p*.png"))
                out = dest / f"{n + 1}.webp"
                Image.open(png).convert("RGB").save(out, "WEBP", quality=QUALITY, method=6)
            pages.append({"src": f"look/{f['id']}/{n + 1}.webp" + ver(f), "page": i + 1, "what": key})
        f["look"] = pages
        print(f["id"], [p["page"] for p in pages])
    (GB / "files.json").write_text(json.dumps(files, ensure_ascii=False, indent=1) + "\n")


# keep in step with CASES in glovebox.js: a guide sits on the first shelf that takes it
def shelves(files):
    """Seven shelves, first match wins; keep in step with CASES in web/glovebox/glovebox.js (#152)."""
    tag = lambda f: (f.get("tags") or [""])[0]
    trail = lambda f: f["kind"] == "trail" and tag(f) != "Special edition"
    def hills(f):  # Indian guides pinned in the western or eastern Himalaya; same as HILLS in glovebox.js (#163)
        lo, la = f.get("at") or (0, 0)
        return (f.get("country") == "India" and tag(f) not in ("State issue", "Special edition") and not f["id"].startswith("from-")
                and ((la >= 29.3 and 73.3 < lo < 81.5) or (la >= 27 and lo >= 87.9)))
    himal = lambda f: (tag(f) in ("High Altitude", "Himalayan Valleys") or f.get("country") in ("Nepal", "Bhutan")
                       or "himalaya" in f["id"] or hills(f))
    rules = [("himalaya", lambda f: f["kind"] == "trail" and himal(f)),
             ("states", lambda f: f["kind"] == "trail" and tag(f) == "State issue"),
             ("wildlife", lambda f: f["kind"] == "wildlife"),
             ("india", lambda f: trail(f) and f.get("country") in (None, "", "India")),
             ("world", trail),
             ("surf", lambda f: f["kind"] == "surf"),
             ("special", lambda f: True)]
    left, out = list(files), {}
    for sid, m in rules:
        items = [f for f in left if m(f)]
        left = [f for f in left if f not in items]
        if items:
            out[sid] = items
    return out


SHELF_NAME = {"himalaya": "Himalaya", "states": "India, state by state", "wildlife": "Wild India",
              "india": "Weekends and regions", "world": "Across the world", "surf": "Surf and beaches",
              "special": "Special editions"}
SITE = "https://glovebox.broknowsaspot.online"


def card_jpg(f, shelf):
    """1200x630 share card: the cover as a book on the right, title and facts on the left (#130)."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    here = Path(__file__).resolve().parent / "cards"
    W, H, INK, CREAM, DIM, ACC = 1200, 630, (14, 17, 15), (242, 233, 206), (196, 200, 186), (99, 196, 140)

    def font(size, weight=800, width=75):
        ft = ImageFont.truetype(str(here / "fonts" / "archivo.ttf"), size)
        try:
            ft.set_variation_by_axes([weight, width])
        except Exception:
            pass
        return ft

    cov = Image.open(GB / "covers" / f"{f['id']}.webp").convert("RGB")
    # background: the cover, blurred and darkened, heavier on the left where the text sits
    s = max(W / cov.width, H / cov.height)
    bg = cov.resize((round(cov.width * s), round(cov.height * s))).crop((0, 0, W, H)).filter(ImageFilter.GaussianBlur(28))
    mask = Image.linear_gradient("L").rotate(90, expand=True).resize((W, H))  # 255 at left -> 0 at right
    img = Image.composite(Image.new("RGB", (W, H), INK), bg, mask.point(lambda v: int(150 + v * 0.40)))
    # the book: cover with a spine, page edges and a soft shadow
    bh = 520; bw = round(cov.width * bh / cov.height); bx, by = W - bw - 70, (H - bh) // 2
    sh = Image.new("L", (W, H), 0); ImageDraw.Draw(sh).rectangle((bx + 18, by + 22, bx + bw + 22, by + bh + 26), fill=190)
    img.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), sh.filter(ImageFilter.GaussianBlur(18)))
    d = ImageDraw.Draw(img)
    for i in range(7, 0, -1):  # page block peeking out on the right
        d.rectangle((bx + i * 1.6, by + 4 + i * 0.4, bx + bw + i * 1.6, by + bh - 4 - i * 0.4), fill=(232 - i * 6, 226 - i * 6, 210 - i * 6))
    book = cov.resize((bw, bh), Image.LANCZOS)
    sp = Image.new("RGBA", (bw, bh), (0, 0, 0, 0)); spd = ImageDraw.Draw(sp)
    for x in range(26):  # spine shading
        spd.line([(x, 0), (x, bh)], fill=(0, 0, 0, int(120 * (1 - x / 26) ** 1.6)))
    spd.line([(27, 0), (27, bh)], fill=(255, 255, 255, 40))
    book.paste(sp, (0, 0), sp)
    img.paste(book, (bx, by))
    # text
    logo = Image.open(here / "logo.png").convert("RGBA"); lw = 330
    logo = logo.resize((lw, round(logo.height * lw / logo.width)), Image.LANCZOS); img.paste(logo, (60, 60), logo)
    lab, lf = "Glovebox · free printable guide", font(24, 700, 100)
    d.rounded_rectangle((60, 112, 60 + d.textlength(lab, font=lf) + 28, 150), 19, fill=CREAM)
    d.text((74, 131), lab, font=lf, fill=INK, anchor="lm")
    title, textw = re.sub(r"\s+trail guide$", "", f["title"], flags=re.I), bx - 60 - 50
    for size in (96, 84, 74, 64, 56):
        tf = font(size); lines = []; cur = ""
        for w in title.split():
            t = (cur + " " + w).strip()
            if d.textlength(t, font=tf) <= textw: cur = t
            else: lines.append(cur); cur = w
        lines.append(cur)
        if len(lines) <= 2 and all(d.textlength(l, font=tf) <= textw for l in lines): break
    y = 395 - (len(lines) - 1) * size * 0.98
    for ln in lines:
        d.text((58, y), ln, font=tf, fill=CREAM, anchor="ls"); y += size * 0.98
    sub = " · ".join(dict.fromkeys(x for x in (SHELF_NAME.get(shelf), f.get("country")) if x and x != title))
    d.text((60, y + 4), sub, font=font(28, 500, 100), fill=DIM, anchor="lt")
    x, stf = 60, font(34, 800, 85)
    stats = [f"{f['pages']} pages", f.get("paper") or "A4", "Free PDF"]
    for i, s in enumerate(stats):
        d.text((x, 545), s, font=stf, fill=CREAM, anchor="ls"); x += d.textlength(s, font=stf)
        if i < len(stats) - 1:
            d.ellipse((x + 16, 529, x + 26, 539), fill=ACC); x += 42
    d.rectangle((0, H - 10, W, H), fill=ACC)
    return img


def share(args):
    import html
    files = json.loads((GB / "files.json").read_text())
    shelf_of = {f["id"]: sid for sid, items in shelves(files).items() for f in items}
    for f in files:
        out = GB / "book" / f["id"]; out.mkdir(parents=True, exist_ok=True)
        card_jpg(f, shelf_of.get(f["id"])).save(out / "card.jpg", "JPEG", quality=84, optimize=True, progressive=True)
        e = lambda s: html.escape(str(s), quote=True)
        url, img = f"{SITE}/book/{f['id']}/", f"{SITE}/book/{f['id']}/card.jpg{ver(f)}"
        title = f"{f['title']} | Glovebox"
        desc = f"{f.get('blurb') or f['title']} Free printable PDF, {f['pages']} pages, {f.get('paper') or 'A4'}."
        (out / "index.html").write_text(f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{e(url)}">
<meta property="og:type" content="book"><meta property="og:site_name" content="Bro Knows A Spot Glovebox">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{e(url)}">
<meta property="og:image" content="{e(img)}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{e(f['title'])}, a free printable guide"><meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="{e(img)}">
<meta name="theme-color" content="#0E110F"><link rel="icon" href="/brand/favicon-cream-32.png" type="image/png">
<script>location.replace('/#b='+encodeURIComponent({json.dumps(f['id'])}))</script>
<style>body{{margin:0;background:#0E110F;color:#F1EFE6;font:16px/1.5 system-ui,sans-serif}}main{{max-width:40rem;margin:0 auto;padding:2rem 1.25rem}}img{{width:12rem;height:auto;border-radius:3px}}a{{color:#F1EFE6}}</style>
</head><body><main><p><a href="/">Glovebox library</a></p><img src="/{e(f['cover'])}" alt="Cover of {e(f['title'])}" width="300" height="424">
<h1>{e(f['title'])}</h1><p>{e(desc)}</p><p><a href="/{e(f['file'])}" download>Download the PDF</a> · <a href="/#b={e(f['id'])}">Open in Glovebox</a></p></main></body></html>
''')
    print("share pages:", len(files))


def homecard(args):
    """1200x630 share card for the Glovebox home page: a tilted wall of covers and the guide count (#157)."""
    import random
    from PIL import Image, ImageDraw, ImageFont
    here = Path(__file__).resolve().parent / "cards"
    W, H, INK, CREAM, DIM, ACC = 1200, 630, (14, 17, 15), (242, 233, 206), (196, 200, 186), (99, 196, 140)

    def font(size, weight=800, width=75):
        ft = ImageFont.truetype(str(here / "fonts" / "archivo.ttf"), size)
        try:
            ft.set_variation_by_axes([weight, width])
        except Exception:
            pass
        return ft

    files = json.loads((GB / "files.json").read_text())
    covers = [GB / "covers" / f"{f['id']}.webp" for f in files]
    covers = [c for c in covers if c.exists()]
    random.Random(157).shuffle(covers)  # same card on every run unless the library changes
    # the wall: 6 rows of A4 covers with a small gap, rotated like the hero on the site
    cw, ch, gap, cols, rows = 150, 212, 12, 9, 6
    wall = Image.new("RGBA", (cols * (cw + gap), rows * (ch + gap)), (0, 0, 0, 0))
    for i in range(cols * rows):
        c = Image.open(covers[i % len(covers)]).convert("RGB").resize((cw, ch), Image.LANCZOS)
        wall.paste(c, ((i // rows) * (cw + gap), (i % rows) * (ch + gap)))
    wall = wall.rotate(13, resample=Image.BICUBIC)  # no expand: the middle stays full, corners fall off the card
    img = Image.new("RGB", (W, H), INK)
    img.paste(wall, (830 - wall.width // 2, H // 2 - wall.height // 2), wall)
    # fade the wall into ink on the left so the text reads
    ramp = [255 if x < 540 else max(0, int(255 * max(0.0, 1 - (x - 540) / 280) ** 1.5)) for x in range(W)]
    fade = Image.new("L", (W, 1)); fade.putdata(ramp); fade = fade.resize((W, H))
    img.paste(Image.new("RGB", (W, H), INK), (0, 0), fade)
    d = ImageDraw.Draw(img)
    logo = Image.open(here / "logo.png").convert("RGBA"); lw = 330
    logo = logo.resize((lw, round(logo.height * lw / logo.width)), Image.LANCZOS); img.paste(logo, (60, 60), logo)
    lab, lf = "Glovebox", font(26, 700, 100)
    d.rounded_rectangle((60, 112, 60 + d.textlength(lab, font=lf) + 30, 152), 20, fill=CREAM)
    d.text((75, 132), lab, font=lf, fill=INK, anchor="lm")
    hf, y = font(84), 262
    for ln in ("Print it.", "Keep it in", "the glovebox."):
        d.text((56, y), ln, font=hf, fill=CREAM, anchor="ls"); y += 82
    lands = len({f.get("country") for f in files if f.get("country")})
    pages = sum(f.get("pages") or 0 for f in files)
    x, stf = 60, font(34, 800, 85)
    stats = [f"{len(files)} free guides", f"{lands} countries", f"{pages:,} pages"]
    for i, s in enumerate(stats):
        d.text((x, 545), s, font=stf, fill=CREAM, anchor="ls"); x += d.textlength(s, font=stf)
        if i < len(stats) - 1:
            d.ellipse((x + 16, 529, x + 26, 539), fill=ACC); x += 42
    d.rectangle((0, H - 10, W, H), fill=ACC)
    img.save(GB / "card.jpg", "JPEG", quality=86, optimize=True, progressive=True)
    print("home card:", len(files), "guides,", lands, "countries,", pages, "pages")


def zips(args):
    files = json.loads((GB / "files.json").read_text())
    (GB / "zips").mkdir(exist_ok=True)
    meta = {}
    for sid, items in shelves(files).items():
        name = f"zips/bro-knows-a-spot-{sid}-guides.zip"
        tmp = GB / (name + ".part")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:  # PDFs are already compressed
            for f in items:
                fp = f["file"].split("?")[0]
                z.write(GB / fp, arcname=Path(fp).name)
        tmp.replace(GB / name)
        meta[sid] = {"file": name, "bytes": (GB / name).stat().st_size, "count": len(items)}
        print(sid, len(items), meta[sid]["bytes"] // 1048576, "MB")
    (GB / "zips.json").write_text(json.dumps(meta, indent=1) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("look"); a.add_argument("--pdfs", required=True); a.add_argument("--coords"); a.add_argument("--force", action="store_true"); a.add_argument("--only", help="comma-separated ids to redo")
    r = sp.add_parser("refresh"); r.add_argument("--pdfs", required=True)
    sp.add_parser("thumbs")
    sp.add_parser("zips")
    sp.add_parser("share")
    sp.add_parser("homecard")
    args = ap.parse_args()
    {"look": look, "refresh": refresh, "thumbs": thumbs, "zips": zips, "share": share, "homecard": homecard}[args.cmd](args)
