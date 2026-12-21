#!/usr/bin/env python3
"""Glovebox "look inside" pages, map pins and whole-shelf ZIPs.

  look  : render a few inside pages of each guide to WebP and list them in files.json
          python3 db/glovebox_look.py look --pdfs ~/bkat-print-samples/library --coords pins.json
  refresh: take corrected PDFs: copy them in, redraw covers, update pages and size, redo the pages
          python3 db/glovebox_look.py refresh --pdfs ~/bkat-print-samples/library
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
WIDTH, QUALITY = 900, 74


def page_texts(pdf):
    n = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout).group(1))
    out = []
    for p in range(1, n + 1):
        t = subprocess.run(["pdftotext", "-f", str(p), "-l", str(p), pdf, "-"], capture_output=True, text=True).stdout
        out.append(" ".join(t.split())[:400].lower())
    return out


def pick(texts):
    got, used = [], set()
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
        for n, (key, i) in enumerate(pick(page_texts(str(pdf)))):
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
    tag = lambda f: (f.get("tags") or [""])[0]
    rules = [("states", lambda f: f["kind"] == "trail" and tag(f) == "State issue"),
             ("high", lambda f: f["kind"] == "trail" and tag(f) == "High Altitude"),
             ("nepal", lambda f: f["kind"] == "trail" and f.get("country") == "Nepal"),
             ("city", lambda f: f["kind"] == "trail" and tag(f) == "From the City"),
             ("asia", lambda f: f["kind"] == "trail" and f.get("country") not in (None, "", "India", "Nepal")),
             ("regional", lambda f: f["kind"] == "trail" and tag(f) == "Regional"),
             ("trail", lambda f: f["kind"] == "trail")]
    left, out = list(files), {}
    for sid, m in rules:
        items = [f for f in left if m(f)]
        left = [f for f in left if f not in items]
        if items:
            out[sid] = items
    for f in left:
        out.setdefault(f["kind"], []).append(f)
    return out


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
    sp.add_parser("zips")
    args = ap.parse_args()
    {"look": look, "refresh": refresh, "zips": zips}[args.cmd](args)
