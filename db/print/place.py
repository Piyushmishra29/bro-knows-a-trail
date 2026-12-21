"""Place books: one town or small area, written by hand (data/places/<name>_book.json) with photos from Wikimedia Commons
(data/places/<name>_book.photos.json, made by place_photos.py on the host).

    python -I /app/place.py gokarna > place-gokarna.pdf

Same paper, fonts, grade and credits as the trail guides; never a photo another book already printed.
"""
import json, os, re, sys

sys.path.insert(0, "/app")
import render as R
import magpages
import wild as W
from maps import View, esc
import maps

KIND = {"beach": "Beach", "temple": "Temple", "rocks": "Rock and cave shrine", "falls": "Waterfall", "fort": "Fort", "estuary": "River mouth"}
NOT_HERE = re.compile(r"hotel|resort|restaurant|cafe|shop|bus\b|station|map\b|sign|board|selfie|portrait|wedding|logo|menu|room|interior|"
                      r"car\b|bike|scooter|crowd|garbage|plastic|construction|farm|cottage|guest|homestay|stay\b|hut|shack|shop|store|lodge", re.I)

CSS = """
.pl2{display:flex;flex-direction:column;gap:9mm}
.plc{display:flex;gap:6mm;break-inside:avoid;border-top:.6mm solid #241C1A;padding-top:3mm}
.plc .im{flex:none;width:92mm}
.plc .im img{width:92mm;height:108mm;object-fit:cover;display:block}
.plc .im p{font-size:5.4pt;color:#7A6A58;margin:1mm 0 0}
.plc .t{flex:1;min-width:0}
.plc h3{font:400 22pt Anton;text-transform:uppercase;margin:0;line-height:1}
.plc h3 i{font:normal 400 14pt Anton;color:#B3242B;margin-right:2mm;vertical-align:.25em}
.plc .k{font:700 6pt Montserrat;letter-spacing:.18em;text-transform:uppercase;color:#7A6A58;margin:1.2mm 0 2mm}
.plc .t p{font-size:10.4pt;line-height:1.55;margin:0}
.plc .w{margin-top:2.4mm;font-size:8pt;color:#3E4129;border-left:.8mm solid #F2A91E;padding-left:2mm}
.pfacts{display:grid;grid-template-columns:1fr 1fr;gap:3.4mm 7mm;margin-top:4mm}
.pfacts div{border-top:.3mm solid #241C1A;padding-top:1.6mm;font-size:8.8pt;line-height:1.45}
.pfacts b{display:block;font:700 5.8pt Montserrat;letter-spacing:.18em;text-transform:uppercase;color:#7A6A58;margin-bottom:.6mm}
.pwalk{border-top:.6mm solid #241C1A;padding-top:2.4mm;margin-top:5mm}
.pwalk h3{font:400 20pt Anton;text-transform:uppercase;margin:0}
.pwalk .k{font:700 6pt Montserrat;letter-spacing:.18em;text-transform:uppercase;color:#B3242B;margin:1mm 0 2mm}
.pwalk p{font-size:9.6pt;line-height:1.5;margin:0}
.pfest{display:flex;gap:6mm;margin:3mm 0 6mm}
.pfest div{flex:1;border-top:.3mm solid #241C1A;padding-top:1.6mm;font-size:8.6pt}
.pfest b{display:block;font:400 13pt Anton;text-transform:uppercase}
.pfest i{display:block;font:700 5.8pt Montserrat;font-style:normal;letter-spacing:.16em;text-transform:uppercase;color:#B3242B;margin:.6mm 0 1.2mm}
.sbig img.hero{height:297mm}
.sbig .cap{top:auto;bottom:16mm;right:14mm;left:auto;text-align:right;max-width:80mm}
.sbig .txt{top:auto;bottom:26mm}
.sbig h2{font-size:58pt}
"""


def area_map(places, w, h, cid, route=None, pad=0.18, min_span=0.05):
    xs = [p["lon"] for p in places]; ys = [p["lat"] for p in places]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    span = max(max(xs) - min(xs), (max(ys) - min(ys)) * w / h, min_span) * (1 + pad)
    view = View([cx - span / 2, cy - span * h / w / 2, cx + span / 2, cy + span * h / w / 2], w, h, pad=0)
    lay = ""
    if route:
        pts = " ".join(f"{view.pt(p['lon'], p['lat'])[0]:.2f},{view.pt(p['lon'], p['lat'])[1]:.2f}" for p in route)
        lay += f'<polyline points="{pts}" fill="none" stroke="#B3242B" stroke-width=".8" stroke-dasharray="2 1.2"/>'
    for p in places:
        x, y = view.pt(p["lon"], p["lat"])
        lay += (f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.3" fill="#B3242B" stroke="#F4ECD8" stroke-width=".4"/>'
                f'<text x="{x:.2f}" y="{y + .8:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="2.2" fill="#F4ECD8">{p["n"]}</text>')
    return maps.map_svg(view, px_per_mm=5, exag=2.0, contours=False, parks=[], layers=lay, cid=cid, max_z=14)


def cap(ph, fallback):
    t = R.tidy_title(ph.get("title") or "")
    return fallback if not t or re.search(r"\b(IMG|PXL|DSC|DCIM|KW\d|MP)\b|\d{6,}", t) else t


def foot(title, n):
    return f'<div class="wfoot"><span>Bro Knows A Trail · {esc(title)}</span><span>{n}</span></div>'


def place_book(name, issue=1):
    b = json.load(open(os.path.join(R.HERE, "data", "places", f"{name}_book.json")))
    pf = os.path.join(R.HERE, "data", "places", f"{name}_book.photos.json")
    cands = json.load(open(pf)) if os.path.exists(pf) else {}
    slug = b["slug"]; title = b["title"]
    away = re.compile(b["exclude"], re.I) if b.get("exclude") else None  # other places' names, so a search hit from next door is not printed
    series = b.get("series", "Places")
    R.SKIP_NOW[:] = R.COVER_SKIP.get(slug, [])
    R.CLAIMED.clear(); R.CLAIMED.update(re.sub(r"[-_\s]", "", fn) for fn, o in R.OWNERS.items() if o != slug)
    W.PARK_SHORT[0] = title
    places = b["places"]
    for i, p in enumerate(places, 1):
        p["n"] = i
    cr = R.Credits(); used = set()

    def ok(ph):
        t = ph.get("title") or ""
        return (ph["thumb"] not in used and not R.BAD_PHOTO.search(t + ph["thumb"]) and not NOT_HERE.search(t) and not (away and away.search(t)) and not R.claimed(ph))

    P = b.get("picks") or {}

    def take(i, where, px=1500, landscape=None, pick=None, **kw):
        """A photo for a page. With picks (chosen by eye, "place:candidate"), only that photo; else the first that passes the filters."""
        if P and pick is None:
            return None, None
        pool = [cands[pick.split(":")[0]][int(pick.split(":")[1])]] if pick else cands.get(str(i), [])
        for ph in pool:
            if not ok(ph) or (landscape is True and ph["w"] < ph["h"] * 1.15):
                continue
            u = R.photo_uri(ph["thumb"], px, **kw)
            if u:
                used.add(ph["thumb"]); cr.add(ph, where)
                return u, ph
        return None, None

    # the big pictures first: cover, then two full-page features, so the small cards can't use them up
    cov_u, cov_ph = None, None
    for i in ([None] if P else (2, 0, 1, 4)):
        cov_u, cov_ph = take(i, "Cover", 2200, pick=P.get("cover"), vignette=.1, fade_top=.62, fade_bottom=.8)
        if cov_u:
            break
    feats = []
    for i, pk in ([(int(x.split(":")[0]), x) for x in P["feat"]] if P else [(7, None), (4, None), (9, None)]):
        u, ph = take(i, places[i]["name"], 2000, pick=pk, vignette=.08, fade_top=.25, fade_bottom=.93)
        if u:
            feats.append((i, u, ph))
        if len(feats) == 2:
            break
    feat_ids = {i for i, _, _ in feats}

    # page numbers
    order = [i for i in range(len(places)) if i not in feat_ids]
    pairs = [order[k:k + 2] for k in range(0, len(order), 2)]
    pg_hist, pg_map = 3, 4
    pg_places = 5
    pg_feat = pg_places + len(pairs)
    pg_walk = pg_feat + len(feats)
    pg_safe = pg_walk + 1
    toc = [(pg_hist, b["history_title"]), (pg_map, "The map, the season, getting there"), (pg_places, "The places")] + \
          [(pg_feat + k, places[i]["name"]) for k, (i, _, _) in enumerate(feats)] + [(pg_walk, b.get("walks_title", "Two walks")), (pg_safe, "Festivals and staying safe")]

    # cover
    lines = "".join(f"<li><b>{esc(a)}</b><span>{esc(s)}</span></li>" for a, s in b["cover_lines"])
    url = R.SITE + "/"
    p1 = (f'<section class="page wcover">' + (f'<img class="bg" src="{cov_u}">' if cov_u else "")
          + f'<img class="logo" src="file://{R.BRAND}/logo-cream.svg">'
          f'<div class="dl">{esc(series)} · No. {issue:02d}<br>{esc(b["state"])}</div>'
          f'<div class="mast"><small>The guide to</small><b style="font-size:{magpages.fit_pt(title.upper(), 186, 84, "anton", lines=2):.0f}pt">{esc(title)}</b></div>'
          f'<p class="tag">{esc(b["kicker"])}.</p><ol>{lines}</ol>'
          + (f'<p class="cr">{R.credit_line(cov_ph)}</p>' if cov_ph else "")
          + f'<div class="ft"><span>{esc(R.EDITION)} · free edition</span><span>{esc(url.replace("https://", ""))}</span></div></section>')

    if b.get("cover_head") and cov_ph:  # a cover of its own, from the same family as the Wild India covers
        import wildcover
        p1 = wildcover.cover(R, {"pid": None, "issue": issue, "short": b.get("cover_short", title), "kind": b.get("cover_kind", series),
                                 "state": b["state"], "thumb": cov_ph["thumb"], "credit": R.credit_line(cov_ph),
                                 "lines": [(a2, s2, None) for a2, s2 in b["cover_lines"]], "url": url, "tag": b.get("cover_tag", "free edition"),
                                 "series": series, "foot": "Free edition", "head": tuple(b["cover_head"]), "family": b.get("cover_family")})

    import onecover
    if onecover.has(slug) and cov_ph:  # a cover designed for this book alone
        p1 = onecover.cover(R, slug, {"thumb": cov_ph["thumb"], "credit": R.credit_line(cov_ph), "lines": [tuple(x) for x in b["cover_lines"]],
                                      "url": url, "strap": f"{series} · No. {issue:02d}", "region": b["state"], "foot": "Free edition",
                                      "pos": b.get("cover_pos_xy", "50% 50%")})

    # editor
    ed_u, ed_ph = take(1, "From the editor", 1400, pick=P.get("editor"), vignette=.06)
    if not ed_u:
        ed_u, ed_ph = take(0, "From the editor", 1400, vignette=.06)
    body = "".join(f"<p>{magpages.dropcap(x) if k == 0 else esc(x)}</p>" for k, x in enumerate(b["intro"]))
    edimg = (f'<figure class="wedimg2"><img src="{ed_u}"><figcaption>{esc(cap(ed_ph, b.get("editor_caption", title)))}. {R.credit_line(ed_ph)}</figcaption></figure>' if ed_u else "")
    tocli = "".join(f"<li><b>{n}</b><span>{esc(t)}</span></li>" for n, t in toc)
    p2 = (f'<section class="page wpage">{W.runhead(title, "From the editor")}<p class="wkick">{esc(series)} · {esc(title)}</p>'
          f'<h2 class="wh">{esc(b["editor_title"])}</h2><div class="wed"><div class="l">{body}{edimg}</div>'
          f'<div class="r"><p class="wkick">Inside this issue</p><ol class="wtoc">{tocli}</ol></div></div>{foot(title, 2)}</section>')

    # history
    h_u, h_ph = take(5, b["history_title"], 1600, landscape=None if P else True, pick=P.get("history"), vignette=.06)
    hbody = "".join(f"<p>{esc(x)}</p>" for x in b["history"])
    p3 = (f'<section class="page wpage">{W.runhead(title, "History")}<h2 class="wh">{esc(b["history_title"])}</h2>'
          + (f'<figure class="wfig" style="margin:0 0 5mm"><img src="{h_u}" style="width:100%;height:110mm;object-fit:cover;display:block">'
             f'<figcaption style="font-size:5.6pt;color:#7A6A58">{esc(cap(h_ph, title))}. {R.credit_line(h_ph)}</figcaption></figure>' if h_u else "")
          + f'<div style="columns:2;column-gap:8mm;font-size:10pt;line-height:1.55">{hbody}</div>{foot(title, pg_hist)}</section>')

    # map, season, getting there
    s = b["season"]
    facts = [("Best time", s["best"]), ("Monsoon", s["monsoon"]), ("Hot months", s["hot"]), ("Crowds", s["crowds"])] + [(m, t) for m, t in b["getting_there"]]
    p4 = (f'<section class="page wpage">{W.runhead(title, "The map")}<h2 class="wh">The map, the season, getting there</h2>'
          f'{area_map(places, 182, 120, "pm", pad=.08)}'
          f'<div class="pfacts">{"".join(f"<div><b>{esc(k)}</b>{esc(v)}</div>" for k, v in facts)}</div>{foot(title, pg_map)}</section>')

    # the places, two to a page; a place without a photo gets a close-up map instead
    ppages = []
    for k, pair in enumerate(pairs):
        cards = ""
        for i in pair:
            p = places[i]
            u, ph = take(i, p["name"], 1300, pick=(P.get("card") or {}).get(str(i)), vignette=.06)
            if u:
                im = f'<img src="{u}"><p>{esc(cap(ph, p["name"]))}. {R.credit_line(ph)}</p>'
            else:
                near = [q for q in places if abs(q["lat"] - p["lat"]) < .05 and abs(q["lon"] - p["lon"]) < .05]
                im = area_map(near, 92, 108, f"pc{i}", pad=.6, min_span=.03)
            cards += (f'<div class="plc"><div class="im">{im}</div><div class="t"><h3><i>{p["n"]}</i>{esc(p["name"])}</h3>'
                      f'<div class="k">{esc(KIND.get(p["kind"], p["kind"]))}</div><p>{esc(p["text"])}</p>'
                      + (f'<div class="w">{esc(p["walk"])}</div>' if p.get("walk") else "") + '</div></div>')
        ppages.append(f'<section class="page wpage">{W.runhead(title, "The places")}' + ('<h2 class="wh">The places</h2>' if k == 0 else "")
                      + f'<div class="pl2">{cards}</div>{foot(title, pg_places + k)}</section>')

    # full-page features
    fpages = []
    for k, (i, u, ph) in enumerate(feats):
        p = places[i]
        fpages.append(f'<section class="page wbig sbig"><img class="hero" src="{u}"><div class="num">{pg_feat + k:02d}</div>'
                      f'<p class="cap">{R.credit_line(ph)}</p><div class="txt"><h2>{esc(p["name"])}</h2>'
                      f'<p class="sci">{esc(KIND.get(p["kind"], p["kind"]))}</p><div class="cols"><p>{esc(p["text"])}</p></div></div>'
                      f'<div class="ft"><span>Bro Knows A Trail · {esc(title)}</span><span>{pg_feat + k}</span></div></section>')

    # walks
    wl = ""
    for k, wk in enumerate(b["walks"]):
        rp = [places[i] for i in wk["route"]]
        wl += (f'<div class="pwalk"><h3>{esc(wk["name"])}</h3><div class="k">{esc(wk["km"])} · {esc(wk["time"])}</div>'
               f'<div style="display:flex;gap:6mm"><div style="flex:none">{area_map(rp, 86, 70, f"wk{k}", route=rp if k == 0 else None, pad=.35, min_span=.03)}</div>'
               f'<p>{esc(wk["text"])}</p></div></div>')
    p_walk = f'<section class="page wpage">{W.runhead(title, b.get("walks_title", "Two walks"))}<h2 class="wh">{esc(b.get("walks_title", "Two walks"))}</h2>{wl}{foot(title, pg_walk)}</section>'

    # festivals and safety
    fe = "".join(f"<div><b>{esc(n)}</b><i>{esc(w)}</i>{esc(t)}</div>" for n, w, t in b["festivals"])
    rl = "".join(f"<div><h5>{esc(h)}</h5>{esc(t)}</div>" for h, t in b["safety"])
    sos = "".join(f"<div><b>{n}</b><span>{w}</span></div>" for n, w in (("112", "Police, fire, ambulance"), ("108", "Ambulance")))
    p_safe = (f'<section class="page wpage">{W.runhead(title, "Festivals and safety")}<h2 class="wh">Festivals</h2><div class="pfest">{fe}</div>'
              f'<h2 class="wh">Staying safe</h2><div class="wrules">{rl}</div><div class="wsos">{sos}</div>{foot(title, pg_safe)}</section>')

    cred = (f'<section class="flow wcred">{W.runhead(title, "Credits")}<h2 class="wh">Credits</h2>{cr.html()}'
            f'<h3>Facts</h3><p>{esc(b["sources"])} Distances and times differ between sources; the figures here are the most common ones. '
            f'Check temple hours, fees and monsoon notices locally.</p>'
            f'<h3>Maps</h3><p>© OpenStreetMap contributors (ODbL). Terrain: Mapzen terrain tiles on AWS Open Data.</p></section>')
    back_u, back_ph = None, None
    for i in ([None] if P else (3, 4, 2, 1, 0)):
        back_u, back_ph = take(i, "Back cover", 1800, pick=P.get("back"), vignette=.1)
        if back_u:
            break
    back = (f'<section class="page wback">' + (f'<img class="bg" src="{back_u}">' if back_u else "") + '<div class="wash"></div>'
            f'<h2>Every trail,<br>mapped.</h2><p class="s">{esc(b.get("back_line") or f"Walks around {title} and across India on the trail map.")} Free, no sign-up.</p>'
            f'<div class="q">{R.qr(url, 30)}{esc(url.replace("https://", ""))}</div>'
            + (f'<p class="cr">{R.credit_line(back_ph)}</p>' if back_ph else "")
            + f'<div class="ft"><span>Bro Knows A Trail · {esc(series)}</span><span>{esc(R.EDITION)}</span></div></section>')

    css = (W.CSS + CSS).replace("APPDIR", R.HERE).replace("PAPERURI", R.film.paper_uri(R.CACHE))
    return R.to_pdf(R.page_doc(f"{title} · Bro Knows A Trail", p1 + p2 + p3 + p4 + "".join(ppages) + "".join(fpages) + p_walk + p_safe + cred + back,
                               magpages.CSS3 + css + (__import__("wildcover").CSS if b.get("cover_head") else "") + __import__("onecover").CSS))


if __name__ == "__main__":
    sys.stdout.buffer.write(place_book(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1))
