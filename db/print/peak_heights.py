"""Published summit heights (Wikidata) for the peaks named in the themed books -> data/peak_heights.json.
The heights in the map data come from a terrain model, which reads sharp summits 1 to 9 % low.
Matched by name and position (within 6 km). Run on the host: python3 -I peak_heights.py <wikidata cache.json>"""
import json, math, os, re, sys, urllib.parse, urllib.request, glob
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
Q = """SELECT ?m ?l ?a ?e ?c WHERE { ?m wdt:P31 ?t; p:P2044/psn:P2044/wikibase:quantityAmount ?e. VALUES ?t { wd:Q8502 wd:Q207326 wd:Q54050 }
 SERVICE wikibase:box { ?m wdt:P625 ?c. bd:serviceParam wikibase:cornerSouthWest "Point(68 8)"^^geo:wktLiteral; wikibase:cornerNorthEast "Point(97.5 36.5)"^^geo:wktLiteral. }
 ?m rdfs:label ?l. FILTER(LANG(?l)="en") OPTIONAL { ?m skos:altLabel ?a. FILTER(LANG(?a)="en") } }"""

HAND = {  # well-known heights Wikidata lacks or has wrong; [height] alone is matched by name only
    "Anamudi": 2695, "Doddabetta Viewpoint": 2637, "Kudremukha": 1894, "Phawngpui Peak": 2157, "Japfii": 3048, "Shirui Kashung": 2835, "Trisul I": 7120,
    "Chaukhamba I": 7138, "Chaukhamba II": 7070, "Chaukhamba IV": 6854, "Kedarnath Dome": 6831, "Tenipu": 2994, "Chamser Kangri": 6622, "Mount Everest": 8849}


def key(n):
    n = re.sub(r"\(.*?\)", "", n.lower()); n = re.sub(r"\b(peak|mount|mt|mountain|main|parbat|parvat|parvath|hill|trek|top)\b", "", n)
    return re.sub(r"[^a-z0-9]", "", n).replace("kanchen", "kangchen").replace("aa", "a").replace("yy", "y").replace("ii", "i").replace("th", "t")


def km(a, b): return math.hypot((a[0] - b[0]) * 111, (a[1] - b[1]) * 111 * math.cos(math.radians(a[0])))


def main():
    c = sys.argv[1]
    if not os.path.exists(c):
        r = urllib.request.Request("https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(Q), headers={"User-Agent": "peak-heights/1.0"})
        open(c, "wb").write(urllib.request.urlopen(r, timeout=90).read())
    W = {}
    for b in json.load(open(c))["results"]["bindings"]:
        lon, lat = map(float, re.findall(r"[-\d.]+", b["c"]["value"])[:2])
        for n in (b["l"]["value"], (b.get("a") or {}).get("value")):
            if n: W.setdefault(key(n), set()).add((lat, lon, float(b["e"]["value"]), b["l"]["value"]))
    out, odd = {}, []
    for f in glob.glob(f"{D}/india54_*.json") + glob.glob(f"{D}/ed_*.json") + glob.glob(f"{D}/obs_*.json") + glob.glob(f"{D}/wave[23]_*.json"):
        d = json.load(open(f))
        for p in d.get("places", []) if isinstance(d, dict) else []:
            if "peak" not in (p.get("kind") or "") or not p.get("ele_m"): continue
            near = [w for w in W.get(key(p["name"]), ()) if km((p["lat"], p["lon"]), w) < 6]
            if not near: continue
            w = min(near, key=lambda w: km((p["lat"], p["lon"]), w)); r = w[2] / p["ele_m"]
            if .97 <= r <= 1.12: out[p["name"]] = [round(w[2]), round(p["lat"], 3), round(p["lon"], 3)]
            else: odd.append((p["name"], p["ele_m"], w[2]))
    out.update({k: [v] for k, v in HAND.items()})
    json.dump(dict(sorted(out.items())), open(f"{D}/peak_heights.json", "w"), ensure_ascii=False, indent=1)
    print(len(W), "names;", len(out), "matched; odd:", sorted(set(odd))[:30])


if __name__ == "__main__":
    main()
