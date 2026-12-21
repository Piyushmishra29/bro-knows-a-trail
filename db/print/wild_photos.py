"""Photos taken inside each park, for the Wild India books.

For every species a park book may print, find research-grade iNaturalist observations made inside the park outline,
with a CC licence that allows reuse (BY, BY-SA, CC0, BY-NC, BY-NC-SA; never ND, never all-rights-reserved), and keep the
best-voted one. A photo is used by one book only. Results go to data/wild_photos.json, so renders never call iNaturalist.

    python -I /app/wild_photos.py 515 486 123 ...   (park ids, in issue order; earlier books get first pick)

Throttled to about one request a second, as iNaturalist asks.
"""
import json, os, sys, time, urllib.parse, urllib.request

sys.path.insert(0, "/app")
import render as R

MAIN = os.path.join(R.HERE, "data", "wild_photos.json")
OUT = os.environ.get("WILD_OUT") or MAIN   # parallel runs each write their own shard; merge with --merge
UA = {"User-Agent": "bkat-print/1.0 (printed field guides; free)", "Accept": "application/json"}
LIC = "cc-by,cc-by-sa,cc0,cc-by-nc,cc-by-nc-sa"
BIG = ("Animals", "Birds", "Reptiles", "Amphibians", "Bats")


def inside(pt, geom):
    x, y = pt
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    for poly in polys:
        hit = False
        for ring in poly:
            for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
                if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1:
                    hit = not hit
        if hit:
            return True
    return False


def get(url):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return json.load(r)
        except Exception as e:
            time.sleep(5 * (attempt + 1))
            last = e
    raise last


def main(pids):
    store = json.load(open(OUT)) if os.path.exists(OUT) else {}
    main_ = json.load(open(MAIN)) if os.path.exists(MAIN) and OUT != MAIN else {}
    taken = {v["photo_id"] for d in (store, main_) for park in d.values() for v in park.values()}
    for pid in pids:
        if str(pid) in store:
            print(f"{pid}: kept ({len(store[str(pid)])} photos)", file=sys.stderr)
            continue
        p = R.api("print_park", pid=pid)
        sp = p.get("species") or []
        want = [s for s in sp if s["group"] in BIG]
        for g in ("Insects", "Arachnids", "Flora", "Fungi", "Mollusks", "Fish", "Crustaceans"):
            want += [s for s in sp if s["group"] == g][:20]
        x0, y0, x1, y1 = p["bbox"]
        got = {}
        for i in range(0, len(want), 10):
            batch = want[i:i + 10]
            q = urllib.parse.urlencode(dict(taxon_id=",".join(str(s["id"]) for s in batch), swlat=y0, swlng=x0, nelat=y1, nelng=x1,
                                            photos="true", quality_grade="research", photo_license=LIC, order_by="votes", per_page=200))
            d = get("https://api.inaturalist.org/v1/observations?" + q)
            time.sleep(1.1)
            for o in d.get("results") or []:
                tid = (o.get("taxon") or {}).get("id")
                # observations of a subspecies count for the species
                anc = set((o.get("taxon") or {}).get("ancestor_ids") or []) | {tid}
                s = next((s for s in batch if s["id"] in anc), None)
                if not s or s["id"] in got or not o.get("location"):  # threatened species have blurred spots; the public spot must still fall inside
                    continue
                lat, lon = map(float, o["location"].split(","))
                if not inside((lon, lat), p["outline"]):
                    continue
                for ph in o.get("photos") or []:
                    dims = ph.get("original_dimensions") or {}
                    if ph["id"] in taken or ph.get("license_code") not in LIC.split(",") or min(dims.get("width", 0), dims.get("height", 0)) < 600:
                        continue
                    got[s["id"]] = dict(photo_id=ph["id"], url=ph["url"].replace("/square.", "/original."), w=dims.get("width"), h=dims.get("height"),
                                        attr=ph.get("attribution"), license=ph["license_code"].upper().replace("CC0", "CC0"),
                                        obs=o.get("uri"), observed_on=o.get("observed_on"), name=s["name"])
                    taken.add(ph["id"])
                    break
        store[str(pid)] = {str(k): v for k, v in got.items()}
        json.dump(store, open(OUT, "w"), indent=0, ensure_ascii=False)
        print(f"{pid} {p['name']}: {len(got)} of {len(want)} species photographed inside the park", file=sys.stderr)


def covers(pids):
    """A second in-park photo of each park's top three stars, big enough for a cover, never one a page already prints."""
    import wild as W
    cf = os.path.join(R.HERE, "data", "wild_covers.json")
    store = json.load(open(cf)) if os.path.exists(cf) else {}
    main_ = json.load(open(MAIN)) if os.path.exists(MAIN) else {}
    import wildcover
    taken = {v["photo_id"] for park in list(main_.values()) + list(store.values()) for v in park.values()} | wildcover.BANNED
    for pid in pids:
        p = R.api("print_park", pid=pid)
        W.HERE_PH.clear(); W.HERE_PH.update(main_.get(str(pid)) or {})
        sp_all = [s for s in p.get("species") or [] if s.get("name")]
        import wildcover, re as _re
        rx = wildcover.COVER_SP.get(pid)
        lead = sorted([s for s in sp_all if rx and _re.search(rx, s["name"], _re.I)], key=lambda s: -s["obs"])[:2]
        top = (lead + [s for s in W.star_order(p, sp_all) if s not in lead])[:4]
        x0, y0, x1, y1 = p["bbox"]
        q = urllib.parse.urlencode(dict(taxon_id=",".join(str(s["id"]) for s in top), swlat=y0, swlng=x0, nelat=y1, nelng=x1,
                                        photos="true", quality_grade="research", photo_license=LIC, order_by="votes", per_page=200))
        d = get("https://api.inaturalist.org/v1/observations?" + q)
        time.sleep(1.1)
        got = {}
        for o in d.get("results") or []:
            anc = set((o.get("taxon") or {}).get("ancestor_ids") or []) | {(o.get("taxon") or {}).get("id")}
            s = next((s for s in top if s["id"] in anc), None)
            if not s or s["id"] in got or not o.get("location"):
                continue
            lat, lon = map(float, o["location"].split(","))
            if not inside((lon, lat), p["outline"]):
                continue
            for ph in o.get("photos") or []:
                dims = ph.get("original_dimensions") or {}
                if ph["id"] in taken or ph.get("license_code") not in LIC.split(",") or min(dims.get("width", 0), dims.get("height", 0)) < 1200:
                    continue
                got[s["id"]] = dict(photo_id=ph["id"], url=ph["url"].replace("/square.", "/original."), w=dims.get("width"), h=dims.get("height"),
                                    attr=ph.get("attribution"), license=ph["license_code"].upper(), obs=o.get("uri"),
                                    observed_on=o.get("observed_on"), name=s["name"])
                taken.add(ph["id"])
                break
        store[str(pid)] = {str(k): v for k, v in got.items()}
        json.dump(store, open(cf, "w"), indent=0, ensure_ascii=False)
        print(f"{pid} {p['name']}: cover photos for {', '.join(v['name'] for v in got.values()) or 'none'}", file=sys.stderr)


def merge(shards):
    """Fold shard files into the main file; a photo two shards both took stays with the first park only."""
    store = json.load(open(MAIN)) if os.path.exists(MAIN) else {}
    taken = {v["photo_id"] for park in store.values() for v in park.values()}
    for f in shards:
        for pid, park in json.load(open(f)).items():
            if pid in store:
                continue
            keep = {}
            for tid, v in park.items():
                if v["photo_id"] not in taken:
                    keep[tid] = v; taken.add(v["photo_id"])
            store[pid] = keep
    json.dump(store, open(MAIN, "w"), indent=0, ensure_ascii=False)
    print(f"merged: {len(store)} parks", file=sys.stderr)


if __name__ == "__main__":
    if sys.argv[1] == "--merge":
        merge(sys.argv[2:])
    elif sys.argv[1] == "--covers":
        covers([int(a) for a in sys.argv[2:]])
    else:
        main([int(a) for a in sys.argv[1:]])
