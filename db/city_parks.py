#!/usr/bin/env python3
"""City parks and lakes as Park spots (issue #77).
Pull parks, gardens, lakes and reservoirs that have a Wikipedia article from Wikidata (CC0), one country at a
time, and write data/curation/city_parks.sql, which creates public.city_parks_src. curate_apply.sql then keeps
only the ones that sit inside a built-up area and adds them to places with kind 'park'."""
import json, os, sys, time, urllib.request, urllib.parse
C = {"India":"Q668","Nepal":"Q837","Philippines":"Q928","Vietnam":"Q881","Thailand":"Q869","Pakistan":"Q843","Taiwan":"Q865","Malaysia":"Q833",
     "Sri Lanka":"Q854","Laos":"Q819","Kazakhstan":"Q232","Bhutan":"Q917","Tajikistan":"Q863","Cambodia":"Q424","Kyrgyzstan":"Q813","Mongolia":"Q711",
     "Tanzania":"Q924","Uganda":"Q1036","South Africa":"Q258","Morocco":"Q1028","Kenya":"Q114","Rwanda":"Q1037","Ethiopia":"Q115","Malawi":"Q1020",
     "Lesotho":"Q1013","Namibia":"Q1030","Cape Verde":"Q1011","Mauritius":"Q1027","Seychelles":"Q1042","Australia":"Q408",
     "Bolivia":"Q750","Ecuador":"Q736","Venezuela":"Q717","Paraguay":"Q733","Uruguay":"Q77","Suriname":"Q730","Guyana":"Q734","Peru":"Q419","Colombia":"Q739","Chile":"Q298"}
KINDS = {"Q22698":"park","Q22746":"park","Q167346":"park","Q1107656":"park","Q23397":"lake","Q131681":"lake","Q3253281":"lake"}
Q = """SELECT ?i ?iLabel ?k ?c WHERE { VALUES ?k { %s } ?i wdt:P31 ?k; wdt:P17 wd:%s; wdt:P625 ?c; wikibase:sitelinks ?sl. FILTER(?sl > 0)
 SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }"""
UA = "BroKnowsATrail/1.0 (https://github.com/Piyushmishra29/bro-knows-a-trail) python-urllib"
here = os.path.dirname(os.path.abspath(__file__)); out = os.path.join(here, "data", "curation"); os.makedirs(out, exist_ok=True)
rows = {}
for name, qid in C.items():
    for attempt in range(3):
        try:
            u = "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(Q % (" ".join("wd:" + k for k in KINDS), qid))
            d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=70))
            n = 0
            for b in d["results"]["bindings"]:
                wid = b["i"]["value"].rsplit("/", 1)[1]; lab = b.get("iLabel", {}).get("value", "")
                if not lab or lab == wid or not b["c"]["value"].startswith("Point("): continue
                lon, lat = b["c"]["value"][6:-1].split()
                rows[wid] = (name, lab, KINDS[b["k"]["value"].rsplit("/", 1)[1]], float(lon), float(lat), b.get("t", {}).get("value")); n += 1
            print(name, n, flush=True); break
        except Exception as ex:
            print(name, "retry", attempt, str(ex)[:80], flush=True); time.sleep(15 * (attempt + 1))
    time.sleep(1.5)
q = lambda s: "null" if s is None else "'" + s.replace("'", "''") + "'"
with open(os.path.join(out, "city_parks.sql"), "w") as f:
    f.write("drop table if exists public.city_parks_src;\ncreate table public.city_parks_src (wikidata text primary key, country text, name text, kind text, geom geometry(Point,4326), wiki_title text, wiki_url text);\n")
    for wid, (c, lab, k, lon, lat, t) in sorted(rows.items()):
        url = None if t is None else "https://en.wikipedia.org/wiki/" + urllib.parse.quote(t.replace(" ", "_"))
        f.write("insert into public.city_parks_src values (%s,%s,%s,%s,st_setsrid(st_makepoint(%.6f,%.6f),4326),%s,%s);\n" % (q(wid), q(c), q(lab), q(k), lon, lat, q(t), q(url)))
print("rows", len(rows))
