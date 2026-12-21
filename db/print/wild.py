"""Wild India: printable park books (Kaziranga, Kanha, ...). Same paper, fonts, photo grade and credits as the trail guides.

    python -I /app/wild.py park <park id>  > book.pdf

Data: api.print_park (wild.sql). Species photos are iNaturalist's default photo for the species (CC licences, author credited):
they show the animal, not necessarily this park, and captions never claim otherwise.
"""
import json, math, os, re, sys, urllib.parse

sys.path.insert(0, "/app")

import render as R
import magpages
from maps import View, esc, INK, GREEN, PAPER, MUSTARD
import maps

WILD_SITE = R.SITE + "/wildlife/"
_F = os.path.join(R.HERE, "data", "wild_parks.json")
FACTS = json.load(open(_F)) if os.path.exists(_F) else {}
_P = os.path.join(R.HERE, "data", "wild_photos.json")
PARK_PHOTOS = json.load(open(_P)) if os.path.exists(_P) else {}
HERE_PH = {}   # this book's in-park photos, taxon id -> photo (set in park_book)
PARK_SHORT = [""]
IUCN = {"CR": ("Critically endangered", "#8E1B1B"), "EN": ("Endangered", "#B3242B"), "VU": ("Vulnerable", "#D9772B"),
        "NT": ("Near threatened", "#B79A2E"), "LC": ("Least concern", "#6C7A3C"), "DD": ("Data deficient", "#7A6A58")}
THREAT = ("CR", "EN", "VU")
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
GROUP_LABEL = {"Animals": "Mammals", "Birds": "Birds", "Reptiles": "Reptiles", "Amphibians": "Amphibians", "Insects": "Insects",
               "Arachnids": "Spiders and scorpions", "Flora": "Plants", "Fungi": "Fungi", "Bats": "Bats", "Fish": "Fish",
               "Mollusks": "Snails and shellfish", "Crustaceans": "Crabs and prawns", "Invertebrates": "Other small animals",
               "Microbes & Algae": "Algae"}
# well-known animals put first on the "big ones" pages, ahead of anything else threatened
CHARISMA = re.compile(r"tiger|lion|leopard|rhino|elephant|bear|wolf|dhole|wild dog|gaur|buffalo|barasingha|swamp deer|hornbill|dolphin|"
                      r"crocodile|gharial|python|king cobra|otter|pangolin|macaque|langur|gibbon|tahr|snow|panda|bustard|crane|stork|eagle|"
                      r"flamingo|pelican|turtle|tortoise|deer|antelope|blackbuck|nilgai|chinkara|hog deer|fishing cat|hyena|jackal", re.I)


# ---------- species facts into plain sentences ----------
def iucn_name(c):
    return IUCN.get(c or "", (None, None))[0]


def fmt_mass(g):
    if not g:
        return None
    if g >= 1e6:
        return f"{g / 1e6:,.1f} t".replace(".0 t", " t")
    if g >= 1000:
        kg = g / 1000
        return f"{kg:,.0f} kg" if kg >= 10 else f"{kg:,.1f} kg"
    return f"{g:,.0f} g"


def fmt_len(cm):
    if not cm:
        return None
    return f"{cm / 100:,.1f} m" if cm >= 100 else f"{cm:,.0f} cm"


def activity_text(a):
    a = (a or "").lower()
    if not a:
        return None
    if "crepuscular" in a and "cathemeral" in a:
        return "Out at dawn and dusk, and on and off at other hours"
    if "crepuscular" in a:
        return "Out mostly at dawn and dusk"
    if "nocturnal" in a and "diurnal" in a:
        return "Out by day and by night"
    if "nocturnal" in a:
        return "Out mostly at night"
    if "diurnal" in a:
        return "Out by day"
    if "cathemeral" in a:
        return "Out on and off, day and night"
    return None


def diet_text(d):
    d = (d or "").lower()
    if not d:
        return None
    for k, v in (("aquatic predator", "Hunts in and around water"), ("vertivore", "Hunts other animals with backbones"),
                 ("invertivore", "Eats insects and other small animals"), ("frugivore", "Eats mostly fruit"), ("nectar", "Feeds on nectar"),
                 ("granivore", "Eats mostly seeds"), ("scavenger", "Scavenges"), ("omnivore", "Eats plants and animals"),
                 ("herbivore", "Eats plants"), ("carnivore", "Eats other animals"), ("insectivore", "Eats insects")):
        if k in d:
            return v
    return None


def peak_set(p):
    """'Feb–Apr, Nov–Dec' -> {1,2,3,10,11}; 'Year-round' -> all twelve."""
    p = (p or "").replace("–", "-")
    if not p:
        return set()
    if "year" in p.lower():
        return set(range(12))
    out = set()
    for part in p.split(","):
        bits = [b.strip()[:3] for b in part.split("-")]
        if not all(b in MON for b in bits):
            continue
        a, b = MON.index(bits[0]), MON.index(bits[-1])
        i = a
        while True:
            out.add(i)
            if i == b:
                break
            i = (i + 1) % 12
    return out


def months_phrase(p):
    s = peak_set(p)
    if not s:
        return None
    if len(s) == 12:
        return "all year"
    return (p or "").replace("-", "–")


def species_blurb(sp, park_short, rank_in_group, group_label):
    bits = []
    st = iucn_name(sp.get("iucn"))
    m, l = fmt_mass(sp.get("mass_g")), fmt_len(sp.get("length_cm"))
    if m and l:
        bits.append(f"About {l} long and {m}.")
    elif m:
        bits.append(f"About {m}.")
    elif l:
        bits.append(f"About {l} long.")
    for t in (diet_text(sp.get("diet")), activity_text(sp.get("activity"))):
        if t:
            bits.append(t + ".")
    if sp.get("lifespan_yr"):
        bits.append(f"Lives up to about {sp['lifespan_yr']:,.0f} years.")
    if sp.get("venomous"):
        bits.append("Venomous: watch from a distance.")
    if rank_in_group == 1:
        bits.append(f"The most recorded of {park_short}'s {group_label.lower()}.")
    if sp.get("india_parks") and sp["india_parks"] > 1:
        bits.append(f"Recorded in {sp['india_parks']} protected areas across India.")
    if st and sp.get("iucn") in THREAT + ("NT",):
        bits.append(f"{st} worldwide (IUCN).")
    if sp.get("cites") in ("I", "II"):
        bits.append(f"International trade is {'banned' if sp['cites'] == 'I' else 'controlled'} (CITES Appendix {sp['cites']}).")
    return " ".join(bits)


# ---------- photos ----------
LATIN = re.compile(r"[A-Za-z]")


def who_from(attr):
    who = re.sub(r"^\(c\)\s*", "", attr or "").split(",")[0].strip()
    who = re.sub(r"\([^)]*\)", "", "".join(ch for ch in who if ord(ch) < 0x250)).strip(" .-_")  # Latin letters only: the fonts have no others
    return who if LATIN.search(who or "") else "an iNaturalist observer"


def when_text(d):
    if not d or len(d) < 7:
        return ""
    return f"{MON[int(d[5:7]) - 1]} {d[:4]}"


def inat_photo(sp, size="large"):
    """The species photo as a credit-ready dict (same keys as a Commons photo), at the size we print.
    A photo taken inside this park wins; otherwise iNaturalist's photo of the species, taken elsewhere."""
    h = HERE_PH.get(str(sp["id"]))
    if h:
        u = h["url"].replace("/original.", f"/{size}.")
        return {"thumb": u, "title": f"{sp['name']} in {PARK_SHORT[0]}, {when_text(h.get('observed_on'))}".rstrip(", "),
                "author": who_from(h.get("attr")), "license": h["license"].replace("CC-", "CC ").replace("-", "-"), "source": "iNaturalist",
                "page": h.get("obs") or "", "nd": False, "here": True, "when": when_text(h.get("observed_on"))}
    u = sp.get("photo") or ""
    if "inaturalist" in u:
        u = re.sub(r"/(square|small|medium|large|original)\.(jpe?g|png)", f"/{size}.\\2", u)
    elif u and not u.startswith("http"):
        u = "/wildlife/" + u.lstrip("/")
    attr = sp.get("attr") or ""
    lic = "CC0" if re.search(r"no rights reserved|cc0", attr, re.I) else (re.search(r"\((CC[^)]*)\)", attr) or [None, ""])[1]
    who = re.sub(r"^\(c\)\s*", "", attr).split(",")[0].strip()
    who = re.sub(r"\([^)]*\)", "", "".join(ch for ch in who if ord(ch) < 0x250)).strip(" .-_")  # Latin letters only: the fonts have no others
    if not LATIN.search(who or ""):
        who = "an iNaturalist observer"
    return {"thumb": u, "title": f"{sp['name']} ({sp['sci']}), photographed elsewhere", "author": who, "license": lic, "source": "iNaturalist",
            "page": sp.get("inat") or "", "nd": "ND" in lic.upper(), "here": False}


def stamped(url):
    """True when a camera date stamp (bright orange or yellow text) sits in the bottom-right corner."""
    try:
        import numpy as np
        im = R.photo_img(url, 600)
        if im is None:
            return False
        a = np.asarray(im.convert("RGB"), np.int16)
        h, w, _ = a.shape
        c = a[int(h * .82):, int(w * .55):]
        r, g, b = c[..., 0], c[..., 1], c[..., 2]
        hot = (r > 200) & (g > 90) & (g < 215) & (b < 90) & (r - b > 140)
        return hot.mean() > 0.004
    except Exception:
        return False


def sp_uri(sp, px=1000, size="large", **kw):
    ph = inat_photo(sp, size)
    if not ph["thumb"] or stamped(ph["thumb"]):
        return None, ph
    try:
        u = R.photo_uri(ph["thumb"], px, vignette=kw.pop("vignette", 0.06), **kw)
    except Exception:
        u = None
    return u, ph


# ---------- pages ----------
def runhead(left, right):
    return f'<div class="wrun"><span>{esc(left)}</span><span>{esc(right)}</span></div>'


def foot(n_label):
    return f'<div class="wfoot"><span>Bro Knows A Trail · Wild India</span><span>{esc(n_label)}</span></div>'


def status_chip(c):
    n, col = IUCN.get(c or "", (None, None))
    return f'<span class="wchip" style="background:{col}">{esc(c)}</span>' if n else ""


def climate_block(p, w=120, h=40):
    return maps.climate_svg(p.get("climate"), p.get("best_months"), w, h) if p.get("climate") else ""


def season_sentence(p):
    c = p.get("climate") or []
    if len(c) != 12:
        return ""
    wet = max(range(12), key=lambda i: c[i][2]); hot = max(range(12), key=lambda i: c[i][1]); cold = min(range(12), key=lambda i: c[i][0])
    return (f"The wettest month is {MON[wet]}, with about {c[wet][2]:,.0f} mm of rain. Days peak near {c[hot][1]:.0f}°C in {MON[hot]}; "
            f"{MON[cold]} nights drop to about {c[cold][0]:.0f}°C.")


def park_map(p, w=182, h=200):
    bb = p["bbox"]
    view = View([bb[0], bb[1], bb[2], bb[3]], w, h, pad=0.12)
    g = p["outline"]
    rings = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    d = "".join(maps.path_d(view, ring) + "Z" for poly in rings for ring in poly)
    lay = (f'<path d="{d}" fill="{GREEN}" fill-opacity=".22" stroke="{GREEN}" stroke-width=".7" fill-rule="evenodd"/>'
           f'<path d="{d}" fill="none" stroke="#F4ECD8" stroke-width=".25" stroke-dasharray="1 .8"/>')
    for t in p.get("trails") or []:
        if t.get("line"):
            lay += R.route_layer(view, {"type": "MultiLineString", "coordinates": t["line"]}, width=.6, casing=1.2)
    b = view.bounds()
    others = [o for o in (R.api("print_parks", x0=b[0], y0=b[1], x1=b[2], y1=b[3], tol=view.m_per_mm / 111000 * 0.6) or []) if o.get("name") != p["name"]]
    return maps.map_svg(view, px_per_mm=5, exag=2.4, contours=True, parks=others, layers=lay, cid="wm")


def checklist(p, sp_all):
    groups = {}
    for s in sp_all:
        groups.setdefault(GROUP_LABEL.get(s["group"], s["group"]), []).append(s)
    order = sorted(groups, key=lambda g: (["Mammals", "Birds", "Reptiles", "Amphibians", "Fish", "Bats"].index(g)
                                           if g in ("Mammals", "Birds", "Reptiles", "Amphibians", "Fish", "Bats") else 9, -len(groups[g])))
    rows = ""
    for g in order:
        rows += f'<h4 class="wcg">{esc(g)} <small>{len(groups[g])}</small></h4>'
        for s in sorted(groups[g], key=lambda s: s["name"]):
            rows += (f'<div class="wcr"><span class="bx">☐</span><span class="nm"><b>{esc(s["name"])}</b> <i>{esc(s["sci"])}</i></span>'
                     f'<span class="st">{esc(s.get("iucn") or "")}</span><span class="n">{s["obs"]:,}</span></div>')
    return (f'<section class="flow wck">{runhead(p["short"], "The checklist")}<h2 class="wh">Every species, to tick off</h2>'
            f'<p class="wdek">The {len(sp_all)} species most often recorded in {esc(p["short"])}, by group. The last column is how many times '
            f'naturalists have logged each one here on iNaturalist; status is the IUCN Red List category.</p>'
            f'<div class="wcols">{rows}</div></section>')


CSS = """
@font-face{font-family:DMSerif;src:url(file://APPDIR/fonts/DMSerifDisplay.ttf) format("truetype")}
@font-face{font-family:DMSerifI;src:url(file://APPDIR/fonts/DMSerifDisplay-Italic.ttf) format("truetype")}
@font-face{font-family:Anton;src:url(file://APPDIR/fonts/Anton.ttf) format("truetype")}
.wpage{background:url(PAPERURI) #EFE6D2;background-size:120mm;padding:14mm 14mm 0}
.wrun{display:flex;justify-content:space-between;font:700 6pt Montserrat;letter-spacing:.24em;text-transform:uppercase;color:#7A6A58;border-bottom:.25mm solid #241C1A;padding-bottom:1.6mm;margin-bottom:5mm}
.wfoot{position:absolute;left:14mm;right:14mm;bottom:8mm;display:flex;justify-content:space-between;font:700 5.6pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#7A6A58}
.wh{font-family:Anton!important;font-weight:400!important;font-size:34pt;line-height:.95;text-transform:uppercase;letter-spacing:.005em;margin:0 0 3mm;color:#241C1A}
.wdek{font:italic 11.5pt DMSerifI;color:#4a3f37;margin:0 0 5mm;max-width:160mm;line-height:1.3}
.wkick{font:700 6.6pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#B3242B;margin:0 0 1.5mm}
.wchip{display:inline-block;font:800 5.6pt Montserrat;letter-spacing:.12em;color:#F4ECD8;padding:.5mm 1.4mm;border-radius:.8mm;vertical-align:middle}
/* cover */
.wcover{background:#241C1A}
.wcover img.bg{position:absolute;inset:0;width:210mm;height:297mm;object-fit:cover}
.wcover .tf{position:absolute;left:0;top:0;width:210mm;height:120mm;background:linear-gradient(rgba(20,16,14,.72),rgba(20,16,14,0))}
.wcover .bf{position:absolute;left:0;bottom:0;width:210mm;height:150mm;background:linear-gradient(rgba(20,16,14,0),rgba(20,16,14,.55) 45%,rgba(20,16,14,.9))}
.wcover .logo{position:absolute;left:12mm;top:11mm;height:7mm}
.wcover .dl{position:absolute;right:12mm;top:12.5mm;font:700 6.2pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#F4ECD8;text-align:right}
.wcover .mast{position:absolute;left:12mm;right:12mm;top:30mm;color:#F4ECD8}
.wcover .mast small{display:block;font:italic 15pt DMSerifI;margin-bottom:1mm}
.wcover .mast b{display:block;font:400 92pt Anton;line-height:.86;text-transform:uppercase;letter-spacing:.005em}
.wcover .tag{position:absolute;left:12mm;bottom:58mm;width:120mm;color:#F4ECD8;font:italic 14pt DMSerifI;line-height:1.2}
.wcover ol{position:absolute;left:12mm;bottom:22mm;margin:0;padding:0;list-style:none;display:flex;gap:6mm}
.wcover li{color:#F4ECD8;width:44mm;border-top:.35mm solid #F2A91E;padding-top:2mm}
.wcover li b{display:block;font:400 13pt Anton;text-transform:uppercase;letter-spacing:.02em}
.wcover li span{font:600 6pt Montserrat;letter-spacing:.16em;text-transform:uppercase;color:#DDD2B1}
.wcover .cr{position:absolute;right:12mm;bottom:15mm;font-size:5.2pt;color:#DDD2B1;text-align:right;max-width:80mm}
.wcover .ft{position:absolute;left:12mm;right:12mm;bottom:8mm;border-top:.25mm solid rgba(244,236,216,.7);padding-top:1.8mm;display:flex;justify-content:space-between;font:600 5.8pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#F4ECD8}
/* contents + editor */
.wed{display:flex;gap:8mm}
.wed .l{flex:1.15;min-width:0;columns:1}.wed .r{flex:1;min-width:0}
.wed p{font-size:10pt;line-height:1.55;margin:0 0 3mm}
.wtoc{list-style:none;margin:0;padding:0;border-top:.3mm solid #241C1A}
.wtoc li{display:flex;justify-content:space-between;border-bottom:.2mm solid #cbbf9f;padding:2mm 0;font:600 8.6pt Archivo}
.wtoc li b{font:400 11pt Anton;color:#B3242B;width:9mm}
.wtoc li span{flex:1}
.wedimg{width:100%;height:112mm;object-fit:cover;display:block;margin-top:5mm}
.wcap{font-size:6pt;color:#7A6A58;margin-top:1mm}
.wed .dc{float:left;font:400 46pt/1 Anton!important;height:15.6mm;margin:.8mm 2.6mm 0 0;color:#B3242B}
.wedimg2{margin:4mm 0 0}
.wedimg2 img{width:100%;height:84mm;object-fit:cover;display:block}
.wedimg2 figcaption{font-size:6pt;color:#7A6A58;margin-top:1.2mm}
/* numbers */
.wnum{display:grid;grid-template-columns:repeat(3,1fr);gap:4mm;margin-bottom:6mm}
.wnum div{border-top:.6mm solid #241C1A;padding-top:2mm}
.wnum b{display:block;font:400 34pt Anton;line-height:1}
.wnum span{font:700 6.2pt Montserrat;letter-spacing:.18em;text-transform:uppercase;color:#7A6A58}
.wbars{margin:0 0 6mm}
.wbars div{display:flex;align-items:center;gap:2mm;margin:1.1mm 0;font:600 7.6pt Archivo}
.wbars span{width:38mm}
.wbars i{display:block;height:3.4mm;background:#3E4129}
.wbars em{font-style:normal;font:700 7pt Montserrat;color:#4a3f37}
.wclim svg{width:182mm;height:58mm}
.wnote{font-size:8.6pt;color:#4a3f37;margin:2mm 0 0}
/* map */
.wmap svg{display:block}
.wlegend{font:600 6.6pt Montserrat;letter-spacing:.06em;color:#4a3f37;margin-top:2mm}
.wlegend i{display:inline-block;width:5mm;height:3mm;vertical-align:middle;margin:0 1.4mm 0 4mm}
/* big species page */
.wbig{background:#241C1A}
.wbig img.hero{position:absolute;left:0;top:0;width:210mm;height:206mm;object-fit:cover}
.wbig img.hero.nd{object-fit:contain;background:#241C1A}
.wbig .fade{position:absolute;left:0;top:150mm;width:210mm;height:57mm;background:linear-gradient(rgba(36,28,26,0),#241C1A)}
.wbig .num{position:absolute;left:14mm;top:12mm;font:400 12pt Anton;color:#241C1A;background:#F2A91E;padding:1mm 2.4mm}
.wbig .txt{position:absolute;left:14mm;right:14mm;top:192mm;color:#F4ECD8}
.wbig h2{font:400 52pt Anton;line-height:.92;text-transform:uppercase;margin:0}
.wbig .sci{font:italic 13pt DMSerifI;color:#DDD2B1;margin:1mm 0 4mm}
.wbig .cols{display:flex;gap:9mm}
.wbig .cols p{flex:1.4;font-size:11.5pt;line-height:1.55;margin:0}
.wbig dl{flex:1;margin:0;font-size:8.6pt}
.wbig dt{font:700 5.8pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#F2A91E;margin-top:2mm}
.wbig dd{margin:0;color:#F4ECD8}
.wbig .cap{position:absolute;right:14mm;top:200mm;font-size:5.4pt;color:#a99}
.wbig .ft{position:absolute;left:14mm;right:14mm;bottom:8mm;display:flex;justify-content:space-between;font:700 5.6pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#a99}
/* species grid */
.wgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:4mm 4mm;max-height:228mm;overflow:hidden}
.wgrid figure{margin:0;min-width:0}
.wgrid img{width:100%;height:34mm;object-fit:cover;display:block;background:#DDD2B1}
.wgrid img.nd{object-fit:contain}
.wgrid .noimg{height:34mm;background:#DDD2B1}
.wgrid figcaption{padding-top:1.6mm}
.wgrid b{display:block;font:700 8.6pt Archivo;line-height:1.15}
.wgrid i{display:block;font:italic 7.4pt DMSerifI;color:#4a3f37}
.wgrid small{display:block;font-size:6.4pt;color:#4a3f37;margin-top:.8mm;line-height:1.35}
.wgrid .pc{font-size:4.8pt;color:#7A6A58;margin-top:.6mm;line-height:1.2}
/* threatened */
.wthr{width:100%;border-collapse:collapse;font-size:8.2pt}
.wthr td,.wthr th{border-bottom:.2mm solid #cbbf9f;padding:1.25mm 1.5mm;text-align:left;vertical-align:middle}
.wthr th{font:700 6pt Montserrat;letter-spacing:.18em;text-transform:uppercase;color:#7A6A58}
.wthr td.n{text-align:right}
/* months */
.wmo{width:100%;border-collapse:collapse;font-size:7.8pt}
.wmo th{font:400 13pt Anton;text-align:left;width:14mm;padding:1.7mm 0;border-bottom:.2mm solid #cbbf9f;vertical-align:top;color:#B3242B}
.wmo td{border-bottom:.2mm solid #cbbf9f;padding:1.9mm 1.5mm;vertical-align:top}
.wmo tr.best th{color:#3E4129}
.wmo tr.best td:first-of-type::before{content:"Good month to go · ";font:700 6pt Montserrat;letter-spacing:.14em;text-transform:uppercase;color:#3E4129}
/* checklist */
.wck .wtab{width:100%;border-collapse:collapse;font-size:7.2pt;column-count:2}
.wtab th{font:700 5.8pt Montserrat;letter-spacing:.18em;text-transform:uppercase;color:#7A6A58;text-align:left;border-bottom:.3mm solid #241C1A;padding:1mm}
.wtab td{border-bottom:.15mm solid #d6cbb0;padding:.8mm 1mm;vertical-align:top}
.wtab tr.g th{font:400 12pt Anton;letter-spacing:.02em;text-transform:uppercase;color:#B3242B;padding-top:4mm;border-bottom:.3mm solid #241C1A}
.wtab tr.g small{font:700 6pt Montserrat;color:#7A6A58}
.wtab td.bx{width:4mm;color:#7A6A58}
.wtab td.st{width:9mm;font:700 6pt Montserrat}
.wtab td.n{width:13mm;text-align:right;white-space:nowrap}
.wtab i{color:#4a3f37}
.wcols{column-count:2;column-gap:7mm;font-size:6.9pt}
.wcg{font:400 12pt Anton!important;text-transform:uppercase;color:#B3242B;margin:3mm 0 1mm;border-bottom:.3mm solid #241C1A;break-after:avoid}
.wcg small{font:700 6pt Montserrat;color:#7A6A58}
.wcr{display:flex;gap:1.2mm;border-bottom:.15mm solid #d6cbb0;padding:.55mm 0;break-inside:avoid}
.wcr .bx{color:#7A6A58}.wcr .nm{flex:1;min-width:0}.wcr i{color:#4a3f37}
.wcr .st{width:6mm;font:700 5.6pt Montserrat}.wcr .n{width:8mm;text-align:right}
/* research + rules */
.wpap{list-style:none;margin:0;padding:0}
.wpap li{border-bottom:.2mm solid #cbbf9f;padding:2.4mm 0;font-size:8.6pt}
.wpap b{font:italic 10.5pt DMSerifI;display:block;line-height:1.2}
.wrules{display:grid;grid-template-columns:1fr 1fr;gap:4mm 8mm;margin-top:4mm}
.wrules div{border-top:.5mm solid #241C1A;padding-top:2mm;font-size:8.6pt}
.wrules h5{font:400 13pt Anton;text-transform:uppercase;margin:0 0 1mm}
.wacc{background:#3E4129;color:#F4ECD8;padding:5mm 6mm;margin-bottom:5mm}
.wacc h5{font:700 6.4pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#F2A91E;margin:0 0 1.5mm}
.wacc p{font-size:10pt;line-height:1.5;margin:0}
.wsos{display:flex;gap:4mm;margin-top:5mm}
.wsos div{flex:1;background:#B3242B;color:#F4ECD8;padding:3mm 4mm}
.wsos b{display:block;font:400 26pt Anton;white-space:nowrap}
.wsos div:last-child b{font-size:17pt;padding-top:2.6mm}
.wsos span{font:700 6pt Montserrat;letter-spacing:.18em;text-transform:uppercase}
.wkb{display:grid;grid-template-columns:1fr 1fr;gap:3mm 8mm;margin:0 0 5mm;padding:4mm 0;border-top:.6mm solid #241C1A;border-bottom:.3mm solid #241C1A}
.wkb .wkick{grid-column:1/3;margin:0}
.wkb h6{font:700 6.2pt Montserrat;letter-spacing:.2em;text-transform:uppercase;color:#3E4129;margin:0 0 1mm}
.wkb p{margin:0;font-size:9pt;line-height:1.45}
.wkb .wsrc{grid-column:1/3;font-size:6.6pt;color:#7A6A58}
/* back */
.wback{background:#3E4129}
.wback img.bg{position:absolute;inset:0;width:210mm;height:297mm;object-fit:cover;opacity:.92}
.wback .wash{position:absolute;inset:0;background:linear-gradient(#3E4129 0%,#3E4129 22%,rgba(62,65,41,.35) 45%,rgba(62,65,41,.1) 62%,#3E4129 88%)}
.wback h2{position:absolute;left:14mm;top:20mm;font:400 52pt Anton;line-height:.9;text-transform:uppercase;color:#F4ECD8;margin:0}
.wback p.s{position:absolute;left:14mm;top:70mm;width:120mm;font:italic 12pt DMSerifI;color:#F4ECD8}
.wback .q{position:absolute;left:14mm;bottom:22mm;color:#F4ECD8;font:600 6.4pt Montserrat;letter-spacing:.14em}
.wback .q .qr{background:#F4ECD8;padding:1.5mm;margin-bottom:2mm}
.wback .ft{position:absolute;left:14mm;right:14mm;bottom:8mm;display:flex;justify-content:space-between;font:700 5.8pt Montserrat;letter-spacing:.22em;text-transform:uppercase;color:#F4ECD8}
.wback .cr{position:absolute;right:14mm;bottom:22mm;font-size:5.2pt;color:#DDD2B1;max-width:80mm;text-align:right}
.wcred{font-size:5.9pt;line-height:1.32}
.wcred ol.credits li{margin:0}
.wcred ol{padding-left:4mm}
"""


def short_name(n):
    s = re.sub(r"\s*(/.*|National ?Park|Nationalpark|Tiger Reserve|Wildlife Sanctuary|WLS|NP|& Tiger Reserve)\s*$", "", n, flags=re.I).strip()
    s = re.sub(r"\s*(National ?Park|Tiger Reserve)\s*$", "", s, flags=re.I).strip()
    return s or n


def kind_label(k):
    return {"national_park": "National park", "tiger_reserve": "Tiger reserve", "wildlife_sanctuary": "Wildlife sanctuary",
            "conservation_area": "Conservation area", "protected_area": "Protected area"}.get(k, "Protected area")


COVERS = json.load(open(os.path.join(R.HERE, "data", "wild_covers.json"))) if os.path.exists(os.path.join(R.HERE, "data", "wild_covers.json")) else {}


def star_order(p, sp_all):
    """The big ones: flagship animals first, then the threatened mammals, birds and reptiles people come to see."""
    flag = [f.lower() for f in p.get("flagship") or []]
    stem = lambda w: re.sub(r"(es|s)$", "", w)[:5]
    fwords = {stem(f.split()[-1]) for f in flag if f.split()}

    def is_flag(s):
        n = s["name"].lower()
        return bool(n.split()) and (stem(n.split()[-1]) in fwords or any(f in n or n in f for f in flag))
    pool = [s for s in sp_all if s["group"] in ("Animals", "Birds", "Reptiles", "Bats", "Amphibians")]
    pool.sort(key=lambda s: (not is_flag(s), not (s.get("iucn") in THREAT), not CHARISMA.search(s["name"]),
                             str(s["id"]) not in HERE_PH, s["group"] != "Animals", -s["obs"]))
    return pool


def park_book(pid, issue=1):
    p = R.api("print_park", pid=pid)
    if not p:
        raise R.NotFound()
    p["short"] = (FACTS.get(str(pid)) or {}).get("title") or short_name(p["name"])
    PARK_SHORT[0] = p["short"]
    HERE_PH.clear(); HERE_PH.update(PARK_PHOTOS.get(str(pid)) or {})
    sp_all = [s for s in p.get("species") or [] if s.get("name") and LATIN.search(s["name"])]
    cr = R.Credits()
    used = set()
    url = f"{WILD_SITE}#p/{pid}"
    big_pool = star_order(p, sp_all)
    stars = []
    for s in big_pool:
        if len(stars) == 6:
            break
        u, ph = sp_uri(s, 1800, "original", fade_bottom=.75)
        if u:
            stars.append((s, u, ph)); used.add(s["id"])

    # cover: a Commons photo from the park itself when one reads as wildlife or landscape, else the first star
    cx, cy = p["centre"]
    cov_u = cov_ph = None
    key = p["short"].split()[0].lower()
    # a wildlife magazine leads with its star animal: a second in-park photo of a star (wild_covers.json), so the cover
    # never repeats a page inside; failing that the first star's own photo
    import wildcover
    rx = wildcover.COVER_SP.get(pid)
    lead = sorted([x for x in sp_all if rx and re.search(rx, x["name"], re.I)], key=lambda x: -x["obs"])[:2]
    if pid in wildcover.PICKED:
        cov_ph = dict(wildcover.PICKED[pid])
        cov_u = R.photo_uri(cov_ph["thumb"], 2200, vignette=.1, fade_top=.62, fade_bottom=.8)
        if not cov_u:
            cov_ph = None
    for s0 in ([] if cov_u else lead + [x for x, _, _ in stars[:3]]):
        c = (COVERS.get(str(pid)) or {}).get(str(s0["id"]))
        if c and c["photo_id"] not in wildcover.BANNED:
            ph0 = {"thumb": c["url"], "title": f"{s0['name']} in {PARK_SHORT[0]}, {when_text(c.get('observed_on'))}".rstrip(", "),
                   "author": who_from(c.get("attr")), "license": c["license"].replace("CC-", "CC "), "source": "iNaturalist", "page": c.get("obs") or ""}
            if not stamped(ph0["thumb"]):
                cov_u = R.photo_uri(ph0["thumb"], 2200, vignette=.1, fade_top=.62, fade_bottom=.8)
                if cov_u:
                    cov_ph = ph0; break
    if not cov_u and stars:
        s0, _, ph0 = stars[0]
        cov_u, _ = sp_uri(s0, 2200, "original", vignette=.1, fade_top=.62, fade_bottom=.8)
        if cov_u:
            cov_ph = ph0
    for q in ([] if cov_u else (R.api("print_near_photos", lon=cx, lat=cy, km=25, n=30) or [])):
        t = (q.get("title") or "")
        if key in t.lower() and not R.claimed(q) and (q.get("reviewed") or R.unscored_ok(q)) and not R.BAD_PHOTO.search(t + q["thumb"]) \
                and not re.search(r"gate|entrance|sign|board|office|resort|hotel|lodge|map|museum|jeep|gypsy|tourists?", t, re.I):
            u = R.photo_uri(q["thumb"], 2200, fade_top=.5, fade_bottom=.7)
            if u:
                cov_u, cov_ph = u, q
                break
    if not cov_u and stars:
        s, _, ph = stars[0]
        cov_u, _ = sp_uri(s, 2200, "original", vignette=.1, fade_top=.62, fade_bottom=.8)
        cov_ph = ph
    if cov_ph:
        cr.add(cov_ph, "Cover")

    groups = {}
    for s in sp_all:
        groups.setdefault(s["group"], []).append(s)
    gl = lambda g: GROUP_LABEL.get(g, g)

    # ---- cover
    lines = "".join(f'<li><b>{esc(s["name"])}</b><span>{esc(iucn_name(s.get("iucn")) or "")} · p. {6 + i}</span></li>' for i, (s, _, _) in enumerate(stars[:3]))
    tag = (f'{p.get("species_count") or len(sp_all):,} species recorded, {p.get("threatened_count") or 0} of them threatened. '
           f'A field guide to {esc(p["short"])}.')
    import wildcover
    p1 = wildcover.cover(R, {"pid": pid, "issue": issue, "short": p["short"], "kind": kind_label(p["kind"]), "state": p.get("collection") or "",
                             "thumb": (cov_ph or {}).get("thumb"), "credit": R.credit_line(cov_ph) if cov_ph else "",
                             "lines": [(s["name"], iucn_name(s.get("iucn")) or "", 6 + i) for i, (s, _, _) in enumerate(stars[:3])],
                             "url": url, "tag": f'{p.get("species_count") or len(sp_all):,} species'})

    # ---- editor's note + contents
    story = p.get("story") or p.get("description") or ""
    para = [x.strip() for x in re.split(r"(?<=\.)\s+(?=[A-Z])", story) if x.strip()]
    half = max(1, len(para) // 2)
    paras = [" ".join(para[:half]), " ".join(para[half:])] if len(para) > 2 else [" ".join(para)]
    paras = [x for x in paras if x]
    ours = (f"We have {len(sp_all)} of its species in this book, from the {stars[0][0]['name'] if stars else 'big animals'} "
            f"to the {(groups.get('Insects') or groups.get('Flora') or sp_all)[0]['name']}. Each one has been photographed and logged by "
            f"naturalists on iNaturalist; the counts in this book are their records, so they show what people see, not how many live here.")
    body = "".join(f"<p>{magpages.dropcap(x) if i == 0 and len(x) >= 160 else esc(x)}</p>" for i, x in enumerate(paras)) + f"<p>{esc(ours)}</p>"
    if p.get("story"):
        body += f'<p class="wcap">Opening text from Wikipedia, “{esc(p["name"])}”, CC BY-SA 4.0.</p>'
    # editor's photo: one more animal photographed here, wide, under the note
    ed_html = ""
    for s_ in sorted(big_pool, key=lambda x: x["group"] != "Animals"):  # a mammal fills the frame; a bird in a tree is a dot
        if s_["id"] in used or str(s_["id"]) not in HERE_PH:
            continue
        u_, ph_ = sp_uri(s_, 1400, "large", vignette=.08)
        if u_:
            used.add(s_["id"]); cr.add(ph_, f"From the editor · {s_['name']}")
            ed_html = (f'<figure class="wedimg2"><img src="{u_}"><figcaption>{esc(s_["name"])}, {esc(p["short"])}, {esc(ph_["when"])}. '
                       f'{R.credit_line(ph_)}</figcaption></figure>')
            break
    toc = [(3, "In numbers"), (4, "The map"), (5, "Getting in")] + [(6 + i, s["name"]) for i, (s, _, _) in enumerate(stars)]
    nx = 6 + len(stars)
    grid_specs = [("Birds", ["Birds"], "Birds to look for"), ("Herps", ["Reptiles", "Amphibians"], "Reptiles and frogs"),
                  ("Mammals", ["Animals", "Bats"], "More mammals"), ("Small", ["Insects", "Arachnids"], "Insects and spiders"),
                  ("Plants", ["Flora", "Fungi"], "Trees, flowers and fungi")]
    grids = []
    for key_, gs, title in grid_specs:
        xs = [s for g in gs for s in groups.get(g, []) if s["id"] not in used]
        xs.sort(key=lambda s: str(s["id"]) not in HERE_PH)  # stable: photographed here first, then by records
        ok = []
        for s in xs:
            if len(ok) == 12:
                break
            u, ph = sp_uri(s, 700, "medium")
            if u:
                ok.append((s, u, ph))
        if len(ok) >= 6:
            grids.append((title, ok)); toc.append((nx, title)); nx += 1
            used.update(s["id"] for s, _, _ in ok)
    toc += [(nx, "Threatened here"), (nx + 1, "Through the year")]
    nx += 2
    toc += [(nx, "Every species, to tick off")]
    tocli = "".join(f"<li><b>{n}</b><span>{esc(t)}</span></li>" for n, t in toc)
    p2 = (f'<section class="page wpage">{runhead(p["short"], "From the editor")}<p class="wkick">{esc(kind_label(p["kind"]))} · {esc(p.get("collection") or "")}</p>'
          f'<h2 class="wh">{esc(p["short"])}</h2><div class="wed"><div class="l">{body}{ed_html}</div>'
          f'<div class="r"><p class="wkick">Inside this issue</p><ol class="wtoc">{tocli}</ol></div></div>{foot("2")}</section>')

    # ---- in numbers
    total = sum(len(v) for v in groups.values()) or 1
    gbars = "".join(f'<div><span>{esc(gl(g))}</span><i style="width:{max(2, 100 * len(v) / max(len(x) for x in groups.values())):.0f}mm"></i><em>{len(v)}</em></div>'
                    for g, v in sorted(groups.items(), key=lambda kv: -len(kv[1])))
    thr = [s for s in sp_all if s.get("iucn") in THREAT]
    p3 = (f'<section class="page wpage">{runhead(p["short"], "In numbers")}<h2 class="wh">{esc(p["short"])}, in numbers</h2>'
          f'<div class="wnum"><div><b>{p.get("area_km2") or 0:,}</b><span>square kilometres</span></div>'
          f'<div><b>{p.get("species_count") or len(sp_all):,}</b><span>species recorded</span></div>'
          f'<div><b>{p.get("threatened_count") or len(thr):,}</b><span>threatened or near threatened</span></div></div>'
          f'<p class="wkick">The {len(sp_all)} most recorded species, by group</p><div class="wbars">{gbars}</div>'
          f'<p class="wkick">The year here</p><div class="wclim">{climate_block(p, 182, 58)}</div>'
          f'<p class="wnote">Bars: rain each month. Band: night low to day high. Shaded months: the drier, cooler season, the usual time to go. '
          f'{esc(season_sentence(p))} Climate: NASA POWER, 30-year averages.</p>{foot("3")}</section>')

    # ---- map
    p4 = (f'<section class="page wpage">{runhead(p["short"], "The map")}<h2 class="wh">The lie of the land</h2>'
          f'<div class="wmap">{park_map(p, 182, 205)}</div>'
          f'<p class="wlegend"><i style="background:{GREEN};opacity:.5"></i>{esc(p["short"])}<i style="background:{GREEN};opacity:.16"></i>Other protected areas'
          + (f'<i style="background:#B3242B;height:1mm"></i>Mapped paths inside' if p.get("trails") else "") + f'</p>{foot("4")}</section>')

    # ---- getting in
    acc = p.get("access") or {}
    acc_html = (f'<div class="wacc"><h5>How you get in · {esc(acc.get("mode") or "")}</h5><p>{esc(acc.get("note") or "")}</p>'
                + (f'<p style="margin-top:2mm;font-size:8pt">Book: {esc(acc.get("url_label") or "")} · {esc(acc["url"])}</p>' if acc.get("url") else "")
                + '</div>') if acc else ""
    rules = [("Stay in the vehicle", "Inside the park you get out only where the guide says you may. Animals that ignore a jeep will not ignore a person on foot."),
             ("Quiet and slow", "No music, no calling out, no pushing for a closer look. A tiger, rhino or elephant that is crowded can charge."),
             ("Nothing in, nothing out", "Carry your rubbish back. No plastic, no food for animals, no flowers or feathers taken home."),
             ("No drones", "Flying a drone over a protected area needs written permission from the forest department."),
             ("Dress for the bush", "Earth colours, long sleeves, a hat. Early safaris are cold even when the days are hot."),
             ("Book early", "Safari seats are capped per gate and per day, and the best months sell out weeks ahead.")]
    rl = "".join(f"<div><h5>{esc(h)}</h5>{esc(t)}</div>" for h, t in rules)
    fx = FACTS.get(str(pid)) or {}
    kb = "".join(f"<div><h6>{esc(h)}</h6><p>{esc(fx[k])}</p></div>" for k, h in (("season", "When it is open"), ("ranges", "Safari ranges"),
                 ("getting_there", "Getting there"), ("history", "Protected since")) if fx.get(k))
    kb = (f'<div class="wkb"><p class="wkick">Know before you go</p>{kb}<p class="wsrc">Checked December 2026. Fees and safari times change '
          f'every season: confirm them with the forest department before you book.</p></div>') if kb else ""
    p5 = (f'<section class="page wpage">{runhead(p["short"], "Getting in")}<h2 class="wh">Getting in</h2>'
          f'<p class="wdek">{"" if (FACTS.get(str(pid)) or {}).get("season") else "Usually best: " + esc(p.get("best_months") or "") + ". "}'
          f'{esc(season_sentence(p))}</p>{acc_html}{kb}<div class="wrules">{rl}</div>'
          f'<div class="wsos"><div><b>112</b><span>All emergencies</span></div><div><b>108</b><span>Ambulance</span></div>'
          f'<div><b>Range office</b><span>The number is on your safari permit</span></div></div>{foot("5")}</section>')

    # ---- the big ones
    bigs = []
    for i, (s, u, ph) in enumerate(stars):
        cr.add(ph, s["name"])
        rank = [x["id"] for x in groups.get(s["group"], [])].index(s["id"]) + 1
        dl = "".join(f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>" for k, v in (
            ("Status", (iucn_name(s.get("iucn")) or "Not assessed") + (f" ({s['iucn']})" if s.get("iucn") else "")),
            ("Family", s.get("family")), ("Lives in", (s.get("habitat") or "").replace(" · ", ", ")),
            ("Most recorded", months_phrase(s.get("peak"))), ("Records here", f'{s["obs"]:,} on iNaturalist'),
            ("This photo", f'Taken in {p["short"]}, {ph["when"]}' if ph.get("here") else "Taken elsewhere")) if v)
        nd = " nd" if ph.get("nd") else ""
        bigs.append(f'<section class="page wbig"><img class="hero{nd}" src="{u}"><div class="num">{6 + i:02d}</div>'
                    f'<p class="cap">{R.credit_line(ph)}</p><div class="txt"><h2>{esc(s["name"])}</h2><p class="sci">{esc(s["sci"])}</p>'
                    f'<div class="cols"><p>{esc(species_blurb(s, p["short"], rank, gl(s["group"])))}</p><dl>{dl}</dl></div></div>'
                    f'<div class="ft"><span>Bro Knows A Trail · Wild India · {esc(p["short"])}</span><span>{6 + i}</span></div></section>')

    # ---- grids
    gpages = []
    for j, (title, xs) in enumerate(grids):
        figs = ""
        for s, u, ph in xs:
            cr.add(ph, f"{title} · {s['name']}")
            months = months_phrase(s.get("peak"))
            note = " · ".join(x for x in (iucn_name(s.get("iucn")) if s.get("iucn") not in (None, "LC") else None,
                                          f"most recorded {months}" if months and months != "all year" else ("seen all year" if months else None),
                                          f'{s["obs"]:,} records here') if x)
            img = f'<img class="{"nd" if ph.get("nd") else ""}" src="{u}">'
            figs += (f'<figure>{img}<figcaption><b>{esc(s["name"])}</b><i>{esc(s["sci"])}</i><small>{esc(note)}</small>'
                     f'<div class="pc">{"● " + esc(ph["when"]) + " · " if ph.get("here") else ""}{esc(R.tidy_author(ph["author"]))} · {esc(ph["license"])}</div></figcaption></figure>')
        n = 6 + len(stars) + j
        gpages.append(f'<section class="page wpage">{runhead(p["short"], title)}<h2 class="wh">{esc(title)}</h2>'
                      f'<p class="wdek">The {len(xs)} most recorded here after the big ones. Photos by iNaturalist naturalists{", all taken here" if all(ph.get("here") for _, _, ph in xs) else "; a dot marks one taken in " + esc(p["short"])}.</p>'
                      f'<div class="wgrid">{figs}</div>{foot(str(n))}</section>')

    # ---- threatened
    tl = [s for s in sp_all if s.get("iucn") in THREAT + ("NT",)]
    tl.sort(key=lambda s: (THREAT.index(s["iucn"]) if s["iucn"] in THREAT else 3, -s["obs"]))
    trs = "".join(f'<tr><td>{status_chip(s["iucn"])}</td><td><b>{esc(s["name"])}</b> <i>{esc(s["sci"])}</i></td><td>{esc(gl(s["group"]))}</td>'
                  f'<td class="n">{s["obs"]:,}</td></tr>' for s in tl[:30])
    n_thr = 6 + len(stars) + len(grids)
    p_thr = (f'<section class="page wpage">{runhead(p["short"], "Threatened here")}<h2 class="wh">Threatened here</h2>'
             f'<p class="wdek">{len([s for s in tl if s["iucn"] in THREAT])} species in this book are on the IUCN Red List as critically endangered, endangered or vulnerable, '
             f'and {len([s for s in tl if s["iucn"] == "NT"])} more are near threatened.' + (f' The {min(30, len(tl))} most recorded:' if len(tl) > 30 else '') + '</p>'
             f'<table class="wthr"><thead><tr><th>IUCN</th><th>Species</th><th>Group</th><th style="text-align:right">Records</th></tr></thead><tbody>{trs}</tbody></table>'
             f'{foot(str(n_thr))}</section>')

    # ---- through the year
    best = maps.best_set(p.get("best_months"))
    rows = ""
    for m in range(12):
        xs = [s for s in sp_all if m in peak_set(s.get("peak")) and len(peak_set(s.get("peak"))) < 12]
        xs.sort(key=lambda s: (s["group"] not in ("Animals", "Birds", "Reptiles"), -s["obs"]))
        rows += (f'<tr class="{"best" if m in best else ""}"><th>{MON[m]}</th><td>{esc(", ".join(s["name"] for s in xs[:7]) or "—")}</td></tr>')
    p_mo = (f'<section class="page wpage">{runhead(p["short"], "Through the year")}<h2 class="wh">Through the year</h2>'
            f'<p class="wdek">What naturalists record most in each month. The months come from records of each species across its range, so take them as a guide.</p>'
            f'<table class="wmo">{rows}</table>{foot(str(n_thr + 1))}</section>')

    # ---- research
    paps = p.get("papers") or []
    p_res = ""
    if paps:
        li = "".join(f'<li><b>{esc(x["title"])}</b>{esc(", ".join(v for v in (x.get("authors"), x.get("journal"), str(x.get("year") or "")) if v))}'
                     f'{" · cited " + format(x["cited"], ",") + " times" if x.get("cited") else ""}<br><small>{esc(x["url"])}</small></li>' for x in paps)
        p_res = (f'<section class="flow">{runhead(p["short"], "The science")}<h2 class="wh">The science</h2>'
                 f'<p class="wdek">{p.get("papers_n") or len(paps)} research papers name {esc(p["short"])} in their title. The most cited:</p><ol class="wpap">{li}</ol></section>')

    ck = checklist(p, sp_all)

    # ---- back
    back_u = back_ph = None
    for s in sp_all:
        if s["id"] in used or s["group"] not in ("Birds", "Animals"):
            continue
        u, ph = sp_uri(s, 1800, "original", vignette=.1)
        if u and not ph.get("nd"):
            back_u, back_ph = u, ph; cr.add(ph, f"Back cover · {s['name']}")
            break
    cred = (f'<section class="flow wcred">{runhead(p["short"], "Credits")}<h2 class="wh">Credits</h2>{cr.html()}'
            f'<h3>Data</h3><p>Species records: iNaturalist research-grade observations (via the iNaturalist API). Red List categories: IUCN. Trade listings: CITES. '
            f'Sizes and diets: AnAge, EltonTraits, PanTHERIA and FishBase where known. Park boundaries © OpenStreetMap contributors (ODbL) and WDPA. '
            f'Climate: NASA POWER. Terrain: Mapzen terrain tiles on AWS Open Data. Park text: Wikipedia (CC BY-SA 4.0). Research: Europe PMC, OpenAlex.</p></section>')
    back = (f'<section class="page wback">' + (f'<img class="bg" src="{back_u}">' if back_u else "") + '<div class="wash"></div>'
            f'<h2>Every species,<br>live.</h2><p class="s">{esc(p["short"])} on the Wild India map: the full species list, this month\'s sightings and the weather. Free, no sign-up.</p>'
            f'<div class="q">{R.qr(url, 30)}{esc(url.replace("https://", ""))}</div>'
            + (f'<p class="cr">{R.credit_line(back_ph)}</p>' if back_ph else "")
            + f'<div class="ft"><span>Bro Knows A Trail · Wild India</span><span>{esc(R.EDITION)}</span></div></section>')

    css = CSS.replace("APPDIR", R.HERE).replace("PAPERURI", R.film.paper_uri(R.CACHE))
    html = R.page_doc(f"{p['short']} · Wild India", p1 + p2 + p3 + p4 + p5 + "".join(bigs) + "".join(gpages) + p_thr + p_mo + ck + p_res + cred + back,
                      magpages.CSS3 + css + __import__("wildcover").CSS)
    return R.to_pdf(html)


if __name__ == "__main__":
    kind, key = sys.argv[1], sys.argv[2]
    out = {"park": lambda: park_book(int(key), int(sys.argv[3]) if len(sys.argv) > 3 else 1)}[kind]()
    sys.stdout.buffer.write(out)
