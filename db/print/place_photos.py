"""Wikimedia Commons photos for a place book: for each place, read its Commons categories ("cats"), or failing that search its
phrases ("q"), and keep big, freely licensed pictures.

    python3 -I place_photos.py data/places/gokarna_book.json      -> data/places/gokarna_book.photos.json

Run on the host (it calls Commons). Renders read the saved file and never search. Throttled, with back-off on 429.
"""
import html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

UA = {"User-Agent": "BroKnowsATrail-print/1.0 (+https://trails.broknowsaspot.online/)"}
OK = re.compile(r"^(cc0|cc[- ]by(-sa)?( \d\.\d)?|public domain|pd)", re.I)


def search(q):
    u = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search",
        "gsrsearch": q + " filetype:bitmap", "gsrnamespace": 6, "gsrlimit": 30, "prop": "imageinfo",
        "iiprop": "url|size|extmetadata", "iiurlwidth": 1920})
    for t in range(6):
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60))
            if "error" not in d:
                return d
            print("  api error:", d["error"].get("code"), file=sys.stderr)  # a soft rate limit comes back as JSON, not a 429
            if t == 2:
                return {}  # search is busy: give up on this phrase rather than hammer it
            time.sleep(20 * (t + 1))
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            time.sleep(20 * (t + 1))
    return {}


SKIPCAT = re.compile(r"people|event|map|interior|inscription|logo|video|audio|drawing|plan\b|uploaded|quality|taken with", re.I)


def category(c, depth=1, cap=80):
    """Files in a Commons category and, one level down, its subcategories (a category lookup does not touch the search backend)."""
    pages, subs, cont = [], [], {}
    while len(pages) < cap:
        u = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({"action": "query", "format": "json", "generator": "categorymembers",
            "gcmtitle": "Category:" + c, "gcmtype": "file|subcat", "gcmlimit": 50, "prop": "imageinfo", "iiprop": "url|size|extmetadata", "iiurlwidth": 1920, **cont})
        d = {}
        for t in range(4):
            try:
                d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60))
                break
            except urllib.error.HTTPError as e:
                if e.code != 429:
                    raise
                time.sleep(30 * (t + 1))
        time.sleep(1.6)
        for pg in (d.get("query") or {}).get("pages", {}).values():
            (subs if pg["ns"] == 14 else pages).append(pg)
        cont = d.get("continue", {})
        if not cont:
            break
        cont = {k: v for k, v in cont.items() if k != "continue"}
    if depth:
        for sc in subs[:8]:
            if not SKIPCAT.search(sc["title"]):
                pages += category(sc["title"][9:], depth - 1, 30)
    return pages


def keep(pg, seen, got):
    ii = (pg.get("imageinfo") or [{}])[0]; m = ii.get("extmetadata", {})
    lic = (m.get("LicenseShortName") or {}).get("value", "")
    if pg["title"] in seen or not OK.match(lic) or "nd" in lic.lower() or min(ii.get("width", 0), ii.get("height", 0)) < 1200:
        return
    seen.add(pg["title"])
    a = re.sub(r"<[^>]+>", "", html.unescape((m.get("Artist") or {}).get("value", ""))).strip()
    got.append({"title": pg["title"][5:].rsplit(".", 1)[0], "page": ii.get("descriptionurl"), "thumb": ii.get("thumburl"),
                "w": ii["width"], "h": ii["height"], "author": a[:60] or "unknown", "license": lic, "source": "Wikimedia Commons"})


def main(src):
    book = json.load(open(src))
    dst = src.replace(".json", ".photos.json")
    out = json.load(open(dst)) if os.path.exists(dst) else {}  # a rerun only fills the places that came back empty
    for i, p in enumerate(book["places"]):
        if out.get(str(i)):
            continue
        got, seen = [], set()
        for c in p.get("cats") or []:
            for pg in category(c):
                keep(pg, seen, got)
        for q in ([] if got else p.get("q") or [p["name"]]):
            d = search(q)
            time.sleep(3)
            for pg in sorted((d.get("query") or {}).get("pages", {}).values(), key=lambda x: x.get("index", 0)):
                keep(pg, seen, got)
        out[str(i)] = got
        print(f"{p['name']}: {len(got)}", file=sys.stderr)
    json.dump(out, open(dst, "w"), indent=0, ensure_ascii=False)


if __name__ == "__main__":
    main(sys.argv[1])
