"""Wikimedia Commons photos for a place book: for each place, search its phrases and keep big, freely licensed pictures.

    python3 -I place_photos.py data/places/gokarna_book.json      -> data/places/gokarna_book.photos.json

Run on the host (it calls Commons). Renders read the saved file and never search. Throttled, with back-off on 429.
"""
import html, json, re, sys, time, urllib.error, urllib.parse, urllib.request

UA = {"User-Agent": "bkat-print/1.0 (printed field guides; free)"}
OK = re.compile(r"^(cc0|cc[- ]by(-sa)?( \d\.\d)?|public domain|pd)", re.I)


def search(q):
    u = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search",
        "gsrsearch": q + " filetype:bitmap", "gsrnamespace": 6, "gsrlimit": 30, "prop": "imageinfo",
        "iiprop": "url|size|extmetadata", "iiurlwidth": 1920})
    for t in range(6):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60))
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            time.sleep(20 * (t + 1))
    return {}


def main(src):
    book = json.load(open(src))
    out = {}
    for i, p in enumerate(book["places"]):
        got, seen = [], set()
        for q in p.get("q") or [p["name"]]:
            d = search(q)
            time.sleep(3)
            for pg in sorted((d.get("query") or {}).get("pages", {}).values(), key=lambda x: x.get("index", 0)):
                ii = (pg.get("imageinfo") or [{}])[0]; m = ii.get("extmetadata", {})
                lic = (m.get("LicenseShortName") or {}).get("value", "")
                if pg["title"] in seen or not OK.match(lic) or "nd" in lic.lower() or min(ii.get("width", 0), ii.get("height", 0)) < 1200:
                    continue
                seen.add(pg["title"])
                a = re.sub(r"<[^>]+>", "", html.unescape((m.get("Artist") or {}).get("value", ""))).strip()
                got.append({"title": pg["title"][5:].rsplit(".", 1)[0], "page": ii.get("descriptionurl"), "thumb": ii.get("thumburl"),
                            "w": ii["width"], "h": ii["height"], "author": a[:60] or "unknown", "license": lic, "source": "Wikimedia Commons"})
        out[str(i)] = got
        print(f"{p['name']}: {len(got)}", file=sys.stderr)
    dst = src.replace(".json", ".photos.json")
    json.dump(out, open(dst, "w"), indent=0, ensure_ascii=False)


if __name__ == "__main__":
    main(sys.argv[1])
