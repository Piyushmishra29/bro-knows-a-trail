"""Choose the six animals each themed book prints, from parks its own trails and places actually reach. Runs on the host.

    python3 -I pick_wildlife.py            # audit the current picks and write data/themed_wildlife.json

A species qualifies only if it is recorded in a protected area near the book's routes (25 km, widened to 60 and 120 km when a region has
few parks). No species photo is used in two books. Each pick keeps the park and the number of sightings, so the caption can say where.
"""
import collections, json, math, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FAMS = (("editions", "ed_"), ("obsessions", "obs_"), ("wave2", "wave2_"), ("wave3", "wave3_"), ("india54", "india54_"))
SKIP = re.compile(r" × | x |^sheep$|^llama$|^goat$|wallaby|cane toad|american mink|eastern gray squirrel|swan goose|java sparrow|pacific ridley|\bdzo\b|domestic|feral|house sparrow|rock pigeon|\bhuman|house crow|cattle egret|house gecko|\brat\b|\bdog\b|\bcat$|common myna|red junglefowl \(dom|mosquito|cockroach|house mouse|american bullfrog", re.I)
RANK = {"CR": 5, "EN": 4.5, "VU": 3.5, "NT": 2}
GROUP = {"Animals": 3.2, "Bats": .4, "Birds": 1.2, "Reptiles": 1.4, "Amphibians": 1.2}


# Japan, France and Italy have no species lists in the parks data: picked by hand from species that live in each book's area
HAND = {
    "wild-water-himalayan-gorges": ["Naemorhedus goral", "Semnopithecus schistaceus", "Macaca mulatta", "Enicurus maculatus", "Myophonus caeruleus", "Vanellus duvaucelii"],
    "japan-sacred-trails": ["Capricornis crispus", "Andrias japonicus", "Syrmaticus soemmerringii", "Martes melampus", "Megaceryle lugubris", "Zosterops japonicus"],
    "thermal-japan-onsen": ["Macaca fuscata", "Ursus thibetanus", "Lagopus muta", "Sciurus lis", "Cinclus pallasii", "Larvivora akahige"],
    "ancient-trees-yakushima": ["Cervus nippon", "Caretta caretta", "Halcyon coromanda", "Garrulus glandarius", "Yungipicus kizuki", "Plestiodon japonicus"],
    "ruins-japan-mountain-castles": ["Nyctereutes viverrinus", "Phasianus versicolor", "Elaphe climacophora", "Alcedo atthis", "Vulpes vulpes", "Monticola solitarius"],
    "wild-water-mediterranean-coves": ["Ichthyaetus audouinii", "Calonectris diomedea", "Gypaetus barbatus", "Testudo hermanni", "Gulosus aristotelis", "Merops apiaster"],
    "underground-med-sea-caves": ["Rhinolophus ferrumequinum", "Falco eleonorae", "Tachymarptis melba", "Ptyonoprogne rupestris", "Athene noctua", "Upupa epops"],
    "capes-brittany-atlantic": ["Halichoerus grypus", "Fratercula arctica", "Morus bassanus", "Lutra lutra", "Haematopus ostralegus", "Pyrrhocorax pyrrhocorax"],
    "canyons-europe-limestone": ["Rupicapra rupicapra", "Gyps fulvus", "Bubo bubo", "Tichodroma muraria", "Timon lepidus", "Salamandra salamandra"],
    "ruins-mediterranean-villages": ["Sciurus vulgaris", "Canis lupus", "Coracias garrulus", "Otus scops", "Lacerta bilineata", "Streptopelia turtur"],
}


def catalog(names):
    q = "select json_build_object('id',taxon_id,'c',common_name,'s',sci_name,'g',taxon_group,'i',iucn_status,'u',orig_photo_url,'a',photo_attr,'inat',inat_url,'h',habitat,'m',peak_months,'pn',0,'n',total_obs) from species_catalog where sci_name in (" + ",".join(f"'{n}'" for n in names) + ");"
    return {x["s"]: x for x in (json.loads(l) for l in psql(q).splitlines() if l)}


def attr(a):
    """'(c) A Name, some rights reserved (CC BY-NC), uploaded by …' -> (author, licence)"""
    lic = re.search(r"\(\s*(CC[^)]*)\)", a, re.I)
    if lic: lic = re.sub(r"^CC-?\s*", "CC ", lic.group(1).strip().upper()).replace("CC 0", "CC0")
    elif re.search(r"no rights reserved|public domain", a, re.I): lic = "CC0"
    who = re.sub(r"^\s*(\(c\)|©)\s*", "", a, flags=re.I)
    who = re.split(r",\s*(?:some|no|all) rights reserved", who)[0].strip()
    if re.match(r"no rights reserved", who): who = (re.search(r"uploaded by (.+)$", a) or [0, "Unknown"])[1]
    return who[:80], lic


def psql(q):
    p = subprocess.run(["docker", "exec", "-i", "trails-db-1", "sh", "-c", "psql -U $POSTGRES_USER -d $POSTGRES_DB -At -q"], input=q, capture_output=True, text=True)
    if p.returncode or "ERROR" in p.stderr: raise RuntimeError(p.stderr[:400])
    return p.stdout


def points(d):
    pts = [(p["lon"], p["lat"]) for p in d["places"] if p.get("lon") is not None]
    for t in d["trails"]:
        c = (t.get("geojson") or {})
        c = c.get("coordinates") if isinstance(c, dict) else c
        while c and isinstance(c[0], list) and isinstance(c[0][0], list): c = c[len(c) // 2]
        if c: pts.append(tuple(c[len(c) // 2][:2]) if isinstance(c[0], list) else tuple(c[:2]))
    return sorted({(round(x, 2), round(y, 2)) for x, y in pts})


def species(d, india):
    pts = points(d)
    for km in (25, 60, 120):
        arr = ",".join(f"st_buffer(st_setsrid(st_makepoint({x},{y}),4326),{km / 111:.3f},2)" for x, y in pts)
        q = f"""with a as materialized (select st_union(array[{arr}]) g),
 k as materialized (select p.id,p.name from parks p,a where """ + ("p.country='India' and " if india else "") + f"""p.geom && a.g and st_intersects(p.geom,a.g) and p.species_count>0)
 select json_build_object('id',s.taxon_id,'c',s.common_name,'s',s.sci_name,'g',s.taxon_group,'i',s.iucn_status,'n',sum(s.obs_count),
  'park',(array_agg(k.name order by s.obs_count desc))[1],'pn',max(s.obs_count),'u',(select orig_photo_url from species_catalog c where c.taxon_id=s.taxon_id),'a',(select photo_attr from species_catalog c where c.taxon_id=s.taxon_id),
  'inat',max(s.inat_url),'h',(select habitat from species_catalog c where c.taxon_id=s.taxon_id),'m',(select peak_months from species_catalog c where c.taxon_id=s.taxon_id),
  'inv',(select bool_or(is_invasive) from species_conservation v where v.taxon_id=s.taxon_id))
 from park_species s join k on k.id=s.park_id where s.taxon_group in ('Birds','Animals','Bats','Reptiles','Amphibians') group by s.taxon_id,s.common_name,s.sci_name,s.taxon_group,s.iucn_status;"""
        r = [json.loads(l) for l in psql(q).splitlines() if l]
        if len({x["g"] for x in r}) >= 2 and len(r) >= 60: break
    return km, r


def main():
    books = []
    for f, p in FAMS:
        for s in json.load(open(f"{D}/{f}_meta.json")): books.append((f, s, json.load(open(f"{D}/{p}{s}.json"))))
    ids = {b[1]: [t["id"] for t in b[2]["trails"] if t.get("id")] for b in books}
    ind = {int(x) for x in psql("select id from trails where country='India' and id in (" + ",".join(str(i) for v in ids.values() for i in v) + ");").split()}
    india = {s for f, s, _ in books if f == "india54" or (ids[s] and sum(i in ind for i in ids[s]) > .7 * len(ids[s]))}
    cat = catalog([n for v in HAND.values() for n in v])
    miss = [n for v in HAND.values() for n in v if n not in cat or not cat[n]["u"]]
    if miss: print("hand picks with no photo:", miss)
    with ThreadPoolExecutor(6) as ex: found = list(ex.map(lambda b: species(b[2], b[1] in india), books))
    used, out, wrong, tot = collections.Counter(), {}, collections.Counter(), collections.Counter()
    spread = collections.Counter(x["s"] for _, r in found for x in r)
    detail = {}
    for (f, s, d), (km, r) in zip(books, found):
        names = {x["s"] for x in r}
        bad = [w["common_name"] for w in d["wildlife"][:6] if w["sci_name"] not in names]
        tot[f] += len(d["wildlife"][:6]); wrong[f] += len(bad); detail[s] = bad
    for s, v in HAND.items():
        for n in v: used[n] += 1
    keep = {}
    for (f, s, d), (km, r) in zip(books, found):  # current picks that check out stay
        names = {x["s"]: x for x in r}
        keep[s] = []
        for w in d["wildlife"][:6]:
            x = names.get(w["sci_name"])
            if x and "inaturalist" in (x["u"] or "") and x["a"] and x["c"] not in [k["c"] for k in keep[s]] and x["s"] not in [k["s"] for k in keep[s]] and km < 120 and not used[x["s"]] and s not in HAND and not SKIP.search(x["c"]) and "ND" not in x["a"].upper().replace("LAND", ""): keep[s].append(x); used[x["s"]] += 1
    cn = {x["c"] for v in keep.values() for x in v}
    order = sorted(range(len(books)), key=lambda i: len(found[i][1]))  # books with the fewest species choose first
    for i in order:
        f, s, d = books[i]; km, r = found[i]
        def score(x):
            n = min(math.log10(1 + x["n"]), 2.6)
            return RANK.get(x["i"] or "", 0) * .55 + GROUP[x["g"]] + n * 1.5 + (1 - spread[x["s"]] / len(books)) * 2
        c = [x for x in r if x["u"] and "inaturalist" in x["u"] and x["a"] and "ND" not in x["a"].upper().replace("LAND", "") and re.search(r"cc", x["a"], re.I) and x["c"].lower() != x["s"].lower() and not SKIP.search(x["c"]) and not x["inv"] and x["pn"] >= 2 and not used[x["s"]]]
        c.sort(key=lambda x: -score(x)); pick = [cat[n] for n in HAND[s] if n in cat] if s in HAND else list(keep[s])
        g = collections.Counter(x["g"] for x in pick)
        if s in HAND: c = []
        for x in c:
            if len(pick) >= 6: break
            if x["c"] in cn or x["s"] in [k["s"] for k in pick]: continue  # one animal can sit in the table under two names
            if g[x["g"]] >= {"Birds": 2, "Animals": 3}.get(x["g"], 1): continue
            pick.append(x); g[x["g"]] += 1
            if len(pick) == 6: break
        for x in c:  # not enough groups here: fill with the next best
            if len(pick) >= 6: break
            if x["s"] not in [k["s"] for k in pick]: pick.append(x)
        for x in pick:
            cn.add(x["c"])
            if s not in HAND and x not in keep[s]: used[x["s"]] += 1
            x["author"], x["lic"] = attr(x["a"])
        out[s] = dict(km=km, species=pick)
    if sys.argv[1:]: out = {**json.load(open(f"{D}/themed_wildlife.json")), **{s: out[s] for s in sys.argv[1:]}}  # only these books change
    json.dump(out, open(f"{D}/themed_wildlife.json", "w"), ensure_ascii=False, indent=1)
    for f, _ in FAMS: print(f"{f:11} current picks not recorded near the book: {wrong[f]} of {tot[f]}")
    print("short books:", {k: len(v["species"]) for k, v in out.items() if len(v["species"]) < 6})
    for s in list(out)[::9]: print(s, out[s]["km"], "|", ", ".join(f'{x["c"]} ({x.get("park", "by hand")} {x["pn"]})' for x in out[s]["species"]), "| was wrong:", detail[s])
    print("konkan", [(x["c"], x["park"], x["pn"], x["a"]) for x in out["rail-konkan-western-ghats"]["species"]], detail["rail-konkan-western-ghats"])


if __name__ == "__main__":
    main()
