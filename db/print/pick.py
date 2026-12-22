"""Record photos chosen by eye. Runs on the host.  python3 -I pick.py <picks.json> <candidates dir>
picks.json: {"page_photos": {slug: {"feats": [...], "photos": {trail: [["file", index, "caption"], ...]}, "fill": [[...]]}},
             "themed_pages": {slug: {..., "photos": {slot: ["file", index, "caption"]}}}}   -> merged into data/<name>.json"""
import fcntl, json, os, sys
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
LOCK = open("/tmp/bkat-pick.lock", "w"); fcntl.flock(LOCK, fcntl.LOCK_EX)  # several people may save picks at once
def ph(x, c):
    if x is None or isinstance(x, dict): return x
    r = json.load(open(os.path.join(c, x[0] + ".json"), encoding="utf-8"))[x[1]]
    return {k: r[k] for k in ("thumb", "page", "title", "file_title", "author", "license", "source", "w", "h")} | {"caption": x[2]}
for name, books in json.load(open(sys.argv[1], encoding="utf-8")).items():
    f = os.path.join(D, name + ".json"); cur = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}
    for s, b in books.items():
        b = dict(b)
        if name == "page_photos":
            b["photos"] = {t: [ph(p, sys.argv[2]) for p in ps] for t, ps in (b.get("photos") or {}).items()}
            if "fill" in b: b["fill"] = [ph(p, sys.argv[2]) for p in b["fill"]]
        else: b["photos"] = {t: ph(p, sys.argv[2]) for t, p in (b.get("photos") or {}).items()}
        old = cur.get(s, {})  # maps (photos, texts, names, notes) merge key by key, so new copy never wipes old photos
        cur[s] = {**old, **{k: {**old.get(k, {}), **v} if isinstance(v, dict) else v for k, v in b.items()}}
    json.dump(cur, open(f + ".new", "w", encoding="utf-8"), ensure_ascii=False, indent=1); os.replace(f + ".new", f)
seen = {}
for n in ("page_photos", "themed_pages", "sanct_pages"):
    f = os.path.join(D, n + ".json")
    if os.path.exists(f):
        for s, b in json.load(open(f, encoding="utf-8")).items():
            ps = b.get("photos") or {}
            for p in [q for v in ps.values() for q in (v if isinstance(v, list) else [v])] + (b.get("fill") or []):
                if p:
                    if p["page"] in seen: print("USED TWICE", p["page"], seen[p["page"]], s)
                    seen[p["page"]] = s
print(len(seen), "hand-picked photos on file")
