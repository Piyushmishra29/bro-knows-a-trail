"""Pre-publication checks for the printed trail guides. Runs on the host (needs poppler-utils and aspell).

    python3 -I qa.py <dir with PDFs> [--src <print source dir>]

Checks, per book:
  pages      - page count, A4 size, near-blank pages (overflow spill), pages with stray template text
  text       - leaked code (None, nan, {}, &amp;), doubled words, "1 trails", empty "p. " refs,
               page refs beyond the end of the book, words running past the page edge
  photos     - trail pages with no photo, photos too small for the size they print at, one photo in two books
  layout     - pages with a large empty stretch
  copy       - robotic or unprovable lines ("GPS tracks", "100% safe", "mapped by OpenStreetMap contributors")
  fonts      - every font embedded (no fallback to a system font)
  featured   - which trails got their own page; no trail is featured in two books
Across the source: spelling of our own copy (string literals in the .py files), British English.
Exit code 1 if anything is marked FAIL.
"""
import collections, glob, json, os, re, subprocess, sys

A4 = (595, 842)
LEAKS = re.compile(r"\bNone\b(?! (?:of|is|are|had|have)\b)|\bnan\b|\bnull\b|undefined|\{|\}|&amp;|&#\d+;|&lt;|&gt;|\bNaN\b|Traceback|\b0 trails\b|\b1 trails\b|\bp\.(?!\s*[\d–])|(?<![.…])\.\.(?![.…/])")
DOUBLE = re.compile(r"\b(\w{2,})\s+\1\b", re.I)
TRAIL_URL = re.compile(r"/trail/(\d+)")


ROBOTIC = re.compile(r"postgres|\bGPS tracks?\b|mapped by OpenStreetMap contributors|100\s?%|collector.s (?:volume|edition)|verified (?:creative|field)|\bdatabase\b|quiet local wisdom|"
                     r"rugged trail geography|species per (?:km|square)|\bnestled\b|breathtaking|hidden gem|aquatic predator \(carnivore\)", re.I)
PHOTO_PAGE = re.compile(r"commons\.wikimedia\.org/wiki/File:\S+|inaturalist\.org/(?:photos|observations)/\d+")
QUIET = re.compile(r"\bcredits\b|field notes|every trail in|photographs", re.I)  # pages that are meant to have room


def empty_run(pdf):
    """Per page: the tallest run of rows with nothing on them, as a share of the page (paper grain ignored)."""
    from PIL import Image
    import tempfile
    out = []
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["pdftoppm", "-r", "20", "-gray", pdf, d + "/p"])
        for f in sorted(glob.glob(d + "/*.pgm")):
            im = Image.open(f); w, h = im.size; px = im.load(); best = run = 0
            for y in range(int(h * .04), int(h * .95)):
                row = [px[x, y] for x in range(4, w - 4)]
                run = run + 1 if max(row) - min(row) < 34 else 0
                best = max(best, run)
            out.append(best / h)
    return out


def photo_sizes(pdf):
    """{page: [(width px, height px, ppi)]} for photographs (JPEG) in the file."""
    out = collections.defaultdict(list)
    for l in sh("pdfimages", "-list", pdf).splitlines()[2:]:
        c = l.split()
        if len(c) > 13 and c[8] == "jpeg": out[int(c[0])].append((int(c[3]), int(c[4]), int(c[12])))
    return out


def sh(*a):
    return subprocess.run(a, capture_output=True, text=True).stdout


def pages_text(pdf):
    return sh("pdftotext", "-layout", pdf, "-").split("\f")


def ink(pdf):
    """Standard deviation of grey levels per page at 10 dpi: near 0 means an empty page."""
    from PIL import Image, ImageStat
    tmp = f"/tmp/qa-{os.getpid()}"
    subprocess.run(["pdftoppm", "-r", "10", "-gray", pdf, tmp])
    out = []
    for f in sorted(glob.glob(tmp + "-*.pgm")):
        out.append(ImageStat.Stat(Image.open(f)).stddev[0]); os.remove(f)
    return out


def edge_words(pdf):
    """Words whose box runs past the trimmed page (2 mm inside the edge): overflowing text."""
    html = sh("pdftotext", "-bbox", pdf, "-")
    bad = []
    page = 0
    for line in html.splitlines():
        if "<page " in line:
            page += 1
            w = float(re.search(r'width="([\d.]+)"', line).group(1))
        m = re.search(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>', line)
        # past the 13 mm page margin (covers: 8 mm); map attributions sit inside the map frame by design
        lim = 22 if page == 1 else 36
        if m and not re.search(r"^[NESW]$|\d°|^(©|OpenStreetMap|Contours|\d+|m|Trails|contributors|·|Terrain:|Mapzen/AWS|terrain|tiles|\(SRTM,|GMTED\))$", m.group(5)) and (float(m.group(3)) > w - lim or float(m.group(1)) < lim - 6):
            bad.append((page, m.group(5)))
    return bad


def check_book(pdf):
    issues = []
    name = os.path.basename(pdf)
    info = sh("pdfinfo", pdf)
    m = re.search(r"Pages:\s+(\d+)", info)
    if not m:
        return dict(book=name, pages=0, issues=[("FAIL", "not a readable PDF (render failed?)")], featured=[])
    n = int(m.group(1))
    size = re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", info)
    if abs(float(size.group(1)) - A4[0]) > 2 or abs(float(size.group(2)) - A4[1]) > 2:
        issues.append(("FAIL", f"page size {size.group(1)} x {size.group(2)}, not A4"))
    fonts = sh("pdffonts", pdf).splitlines()[2:]
    for f in fonts:
        cols = f.split()
        if len(cols) > 4 and "no" in cols[-5:-3]:
            issues.append(("FAIL", f"font not embedded: {cols[0]}"))
    for i, sd in enumerate(ink(pdf), 1):
        if sd < 6 and i not in (n,):
            issues.append(("FAIL", f"p{i} looks blank (overflow spill?)"))
    texts = pages_text(pdf)
    raw = sh("pdftotext", pdf, "-").split("\f")  # reading order, for doubled words (layout mode puts side-by-side labels together)
    refs = []
    for i, t in enumerate(texts, 1):
        flat = re.sub(r"\s+", " ", t)
        for m in LEAKS.finditer(flat):
            ctx = flat[max(0, m.start() - 30): m.end() + 30]
            issues.append(("FAIL", f"p{i} leaked/odd text {m.group(0)!r}: …{ctx}…"))
        for m in DOUBLE.finditer(re.sub(r"\s+", " ", raw[i - 1] if i - 1 < len(raw) else "")):
            if m.group(1).lower() not in ("la", "na", "ri", "do", "ha", "bo", "tso", "kang", "chu", "ma", "pa", "best", "good", "quiet", "peak") and not m.group(1).isdigit() and not m.group(1).isupper() and not re.match(r"([A-Z][a-z]+) (?=[a-z])", m.group(0)):  # real names: Kang Kang, Tso Tso
                issues.append(("WARN", f"p{i} doubled word {m.group(0)!r}"))
        refs += [int(x) for x in re.findall(r"\bp\. ?(\d+)", flat)]
    for r in refs:
        if r > n:
            issues.append(("FAIL", f"page reference p. {r} but the book has {n} pages"))
    for p, w in edge_words(pdf)[:10]:
        issues.append(("FAIL", f"p{p} text outside the page margin: {w!r}"))
    for i, t in enumerate(texts, 1):
        flat = re.sub(r"\s+", " ", t)
        for m in ROBOTIC.finditer("" if flat.count("Wikimedia Commons") > 2 else flat):  # photo titles on the credits page are not our words
            issues.append(("FAIL", f"p{i} robotic or unprovable copy {m.group(0)!r}: …{flat[max(0, m.start() - 30): m.end() + 30]}…"))
    for i, e in enumerate(empty_run(pdf), 1):
        if e > .24 and 1 < i < n and not QUIET.search(texts[i - 1][:400]) and texts[i - 1].count("commons.wikimedia") < 3:
            issues.append(("WARN", f"p{i} has an empty stretch, {e:.0%} of the page"))
    sizes = photo_sizes(pdf)
    for i, ps in sizes.items():
        for w, h, ppi in ps:
            if ppi < 110 and w / ppi > 5: issues.append(("WARN", f"p{i} photo prints at {ppi} ppi ({w}x{h})"))
    for i, t in enumerate(texts, 1):
        if "Full route, GPX and live map" in t and "Photo:" not in t:  # every photo prints its credit; a map alone does not
            issues.append(("WARN", f"p{i} trail page without a photo"))
    for i, t in enumerate(texts, 1):
        u = t.upper()
        if all(w in u for w in ("DISTANCE", "HIGH POINT", "WALKING", "GRADE", "BRO TIP")) and "FULL ROUTE" not in u: issues.append(("FAIL", f"p{i} the foot of the trail page is cut off"))
    # featured trails: the trail pages carry the trail's URL in their footer
    feats = []
    for i, t in enumerate(texts, 1):
        if "Full route, GPX and live map" in t:
            m = TRAIL_URL.search(t)
            if m:
                feats.append(int(m.group(1)))
    if len(feats) != len(set(feats)):
        issues.append(("FAIL", f"a trail is featured twice in this book: {[x for x, c in collections.Counter(feats).items() if c > 1]}"))
    return dict(book=name, pages=n, issues=issues, featured=feats,
                photos=sorted({re.sub(r"[.,;)]+$", "", x) for x in PHOTO_PAGE.findall("\n".join(raw))}))


def spell_source(src):
    """Spell-check our own copy: string literals in the print code, not trail or place names from the data."""
    words = collections.Counter()
    for f in glob.glob(os.path.join(src, "*.py")):
        code = open(f).read()
        for lit in re.findall(r"(?<![a-z_])(?:f?\"([^\"\n]{12,})\"|f?'([^'\n]{12,})')", code):
            s = lit[0] or lit[1]
            if re.search(r"[{}<>=;#]|\\b|\(\?|\[a-z|font|px|mm|rgba|svg|http", s):  # CSS, regex, HTML, code
                s = re.sub(r"<[^>]+>|\{[^}]*\}", " ", s)
                if re.search(r"[;#=\\]", s):
                    continue
            for w in re.findall(r"[A-Za-z][a-z']{2,}", s):
                words[w] += 1
    allowed = set(open(os.path.join(src, "qa_words.txt")).read().split()) if os.path.exists(os.path.join(src, "qa_words.txt")) else set()
    out = subprocess.run(["aspell", "--lang=en_GB", "list"], input="\n".join(words), capture_output=True, text=True).stdout.split()
    if not out:  # no en_GB dictionary: fall back to US and allow -ise spellings
        out = subprocess.run(["aspell", "list"], input="\n".join(words), capture_output=True, text=True).stdout.split()
        out = [w for w in out if not re.search(r"is(e|ed|es|ing)$|our$|tre$", w)]
    return sorted(set(w for w in out if w not in allowed and w.lower() not in allowed))


def main():
    d = sys.argv[1]
    src = sys.argv[sys.argv.index("--src") + 1] if "--src" in sys.argv else os.path.dirname(os.path.abspath(__file__))
    from multiprocessing import Pool
    with Pool(7) as pool:
        results = pool.map(check_book, [p for p in sorted(glob.glob(os.path.join(d, "*.pdf"))) if not p.endswith("-covers-32.pdf")], chunksize=1)
    where = collections.defaultdict(list)
    for r in results:
        for x in r.get("photos") or []: where[x].append(r["book"])
    twice = {x: b for x, b in where.items() if len(b) > 1}
    owner = collections.defaultdict(list)
    for r in results:
        for t in r["featured"]:
            owner[t].append(r["book"])
    dup = {t: b for t, b in owner.items() if len(b) > 1}
    fails = 0
    for r in results:
        f = [x for x in r["issues"] if x[0] == "FAIL"]; w = [x for x in r["issues"] if x[0] == "WARN"]
        fails += len(f)
        print(f'{"FAIL" if f else ("warn" if w else " ok ")}  {r["book"]:34} {r["pages"]:3} pages  {len(r["featured"]):2} featured')
        for lvl, msg in r["issues"]:
            print(f"        {lvl}  {msg}")
    print(f"\n{len(results)} books, {sum(r['pages'] for r in results)} pages, {sum(len(r['featured']) for r in results)} featured trails")
    if dup:
        fails += len(dup)
        print(f"FAIL  {len(dup)} trails featured in more than one book:")
        for t, b in list(dup.items())[:30]:
            print(f"        trail {t}: {', '.join(b)}")
    else:
        print(" ok   no trail is featured in two books")
    print(f"{'WARN' if twice else ' ok '}  {len(twice)} photos credited in more than one book")
    for x, b in list(twice.items())[:30]: print(f"        {x}: {', '.join(b)}")
    sp = spell_source(src)
    print(f"\nspelling, our own copy: {len(sp)} unknown words" + (": " + ", ".join(sp) if sp else ""))
    json.dump(dict(results=results, duplicates=dup, spelling=sp), open(os.path.join(d, "qa-report.json"), "w"), indent=1)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
