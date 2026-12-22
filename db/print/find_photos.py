"""Find replacement photos on Wikimedia Commons for pages that have none (or a poor one). Runs on the host.

    python3 -I find_photos.py <jobs.json> <out dir>

jobs.json: [{"key": "mongolia/167711", "q": ["Yolyn Am"], "pts": [[lon, lat], ...], "km": 8}, ...]
Writes <out>/<key>.json (candidates, best first) and <out>/<key>.jpg (a numbered contact sheet to choose from by eye).
Skips photos another book already prints (data/photo_claims.json), non-free or ND licences and anything under 1,600 px.
"""
import html, io, json, os, re, sys, threading, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "trail-photo-search/1.0"}
GAP = 1.7
BAD = re.compile(r"view of earth|iss0\d|\bnasa\b|sentinel|landsat|\bmap\b|karte|logo|diagram|sign ?board|\bsign\b|board|plaque|inscription|notice|poster|selfie|portrait|"
                 r"hotel|interior|museum|office|school|hospital|airport|toilet|parking|stamp|coat of arms|flag of|\bcar\b|herbarium|specimen|\bbook\b|page \d", re.I)
FREE = re.compile(r"^(cc[ -]by(-sa)?[ -]|cc0|cc-zero|public domain|pd\b|no restrictions)", re.I)
_api = [0.0]
_last = threading.local()  # each stream keeps its own pace


def get(url, tries=4):
    for i in range(tries):
        time.sleep(max(0, GAP - (time.time() - getattr(_last, 't', 0))))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                _last.t = time.time(); return r.read()
        except urllib.error.HTTPError as e:
            _last.t = time.time()
            sys.stderr.write(f'{e.code} retry-after={e.headers.get("Retry-After")} {url[:90]}\n')
            if e.code != 429 and e.code < 500: return None
            if int(e.headers.get("Retry-After") or 0) > 60: return None  # a long block: asking again only extends it
            time.sleep(min(60, int(e.headers.get("Retry-After") or 0) or 8 * (i + 1)))
        except Exception:
            _last.t = time.time(); time.sleep(3)
    return None


def api(_n=0, **q):
    q.update(action="query", format="json", prop="imageinfo", iiprop="url|size|extmetadata|mime", iiurlwidth=1920,
             iiextmetadatafilter="LicenseShortName|Artist|ImageDescription|GPSLatitude|GPSLongitude|Restrictions")
    time.sleep(max(0, 8 - (time.time() - _api[0]))); _api[0] = time.time()  # lookups are limited more tightly than thumbnails
    b = get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(q))
    if b is None: raise RuntimeError("Commons did not answer")  # never record a failed search as "no photos"
    j = json.loads(b)
    if "error" in j:
        sys.stderr.write(f"api error {j['error'].get('code')}\n")
        if _n < 4: time.sleep(10 * (_n + 1)); return api(_n + 1, **q)
        raise RuntimeError(j["error"].get("code"))
    return sorted((j.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))


strip = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()
norm = lambda t: re.sub(r"[-_ ]", "", urllib.parse.unquote(t).replace("File:", "").lower())


def sized(ii, px):
    """Always the thumbnail server: originals are rate-limited for ten minutes at a time."""
    m = re.match(r"https://upload\.wikimedia\.org/wikipedia/commons/(\w/\w\w)/([^?]+)", ii["url"])
    return f"https://thumb.wikimedia.org/wikipedia/commons/thumb/{m.group(1)}/{m.group(2)}/{px}px-{m.group(2)}" if m else ii["url"]


def row(p, how):
    ii = (p.get("imageinfo") or [None])[0]
    if not ii or ii.get("mime") not in ("image/jpeg", "image/webp") or ii["width"] <= 1280 or max(ii["width"], ii["height"]) < 1600: return None
    m = {k: v.get("value") for k, v in (ii.get("extmetadata") or {}).items()}
    lic = strip(m.get("LicenseShortName")); title = p["title"].replace("File:", "")
    if not FREE.search(lic) or BAD.search(title): return None
    t = re.sub(r"\.\w{3,4}$", "", title)
    return dict(thumb=sized(ii, 1920 if ii["width"] > 1920 else 1280), page=ii["descriptionurl"], title=t, file_title=p["title"], author=strip(m.get("Artist"))[:80] or "Unknown",
                license=lic, source="Wikimedia Commons", w=ii["width"], h=ii["height"], desc=strip(m.get("ImageDescription"))[:220],
                lat=m.get("GPSLatitude"), lon=m.get("GPSLongitude"), how=how)


POOL = ThreadPoolExecutor(4)


def collect(j, got):
    for c in j.get("cat") or []:  # categories and coordinates still answer when the text search is overloaded
        for p in api(0, generator="categorymembers", gcmtitle="Category:" + c, gcmtype="file", gcmlimit=80): got.append(row(p, c))
    for lon, lat in j.get("pts") or []:
        for p in api(0, generator="geosearch", ggscoord=f"{lat}|{lon}", ggsradius=min(10000, int(j.get("km", 8) * 1000)), ggslimit=60, ggsnamespace=6): got.append(row(p, "near"))
    if j.get("enough") and len([r for r in got if r]) >= j["enough"]: return
    for q in j.get("q") or []:
        for p in api(0 if not j.get("enough") else 3, generator="search", gsrsearch=q + " filetype:bitmap", gsrnamespace=6, gsrlimit=30): got.append(row(p, q))


def main():
    jobs, out = json.load(open(sys.argv[1])), sys.argv[2]
    os.makedirs(out, exist_ok=True)
    claimed = {norm(k) for k in json.load(open(os.path.join(HERE, "data", "photo_claims.json")))["owners"]}
    for j in jobs:
        f = os.path.join(out, j["key"].replace("/", "__"))
        if os.path.exists(f + ".json"): continue
        got, seen = [], set()
        try: collect(j, got)
        except Exception as e:
            print(j['key'], 'FAILED', e, flush=True)
            if not [r for r in got if r]: continue
        c = []
        for r in got:
            if r and r["page"] not in seen and norm(r["title"]) not in claimed and norm(r["file_title"]) not in claimed:
                seen.add(r["page"]); c.append(r)
        c = c[:j.get("n", 15)]
        sh = Image.new("RGB", (5 * 250, max(1, -(-len(c) // 5)) * 190), "#222"); d = ImageDraw.Draw(sh)
        for i, (r, b) in enumerate(zip(c, POOL.map(lambda r: get(re.sub(r"/\d+px-", "/330px-", r["thumb"])), c))):
            x, y = (i % 5) * 250, (i // 5) * 190
            try:
                im = Image.open(io.BytesIO(b)).convert("RGB"); im.thumbnail((246, 166)); sh.paste(im, (x, y))
            except Exception: pass
            d.text((x + 2, y + 168), f"{i} {r['title'][:36]}".encode("latin-1", "replace").decode("latin-1"), fill="#fff")
        sh.save(f + ".jpg", quality=82); json.dump(c, open(f + ".json", "w"), ensure_ascii=False, indent=1)
        print(j["key"], len(c), flush=True)


if __name__ == "__main__":
    main()
