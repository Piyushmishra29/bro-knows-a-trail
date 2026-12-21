"""Plan the series books (city, high-altitude, Nepal, regional) so that no trail is in two books.

Run once:  python -I /app/plan_series.py > data/series.json
The trail lists are frozen in that file, so the books stay the same as the data grows; rerun only to plan new books.

Rules
- A trail featured in one of the 25 state issues is never used again.
- Books are filled in the order below; a trail goes to the first book that wants it, so pools never overlap.
- A book needs at least MIN trails, or it is dropped and its trails stay free.
"""
import json, math, sys
sys.path.insert(0, "/app")
import render as R

MIN = 12
CITIES = {"Delhi": (77.21, 28.61), "Mumbai": (72.88, 19.08), "Pune": (73.86, 18.52), "Bengaluru": (77.59, 12.97), "Chennai": (80.27, 13.08)}
KTM = (85.32, 27.71)


def km(a, b):
    dx = (a[0] - b[0]) * 111.32 * math.cos(math.radians((a[1] + b[1]) / 2)); dy = (a[1] - b[1]) * 110.57
    return math.hypot(dx, dy)


def pt(x): return (x["lon"], x["lat"])
def coll(*cs): return lambda x: x["collection"] in cs
def reg(*parts): return lambda x: any(p.lower() in (x.get("region") or "").lower() for p in parts)
def alt(m): return lambda x: (x.get("max_ele") or 0) >= m
def near(c, r, rivals=()): return lambda x: km(pt(x), CITIES[c]) <= r and all(km(pt(x), CITIES[c]) < km(pt(x), CITIES[o]) for o in rivals)
def both(*fs): return lambda x: all(f(x) for f in fs)


def kmeans(items, k, seed_order):
    """Tiny deterministic k-means on start points; seeds are the items furthest apart along seed_order."""
    pts = sorted(items, key=seed_order)
    cents = [pt(pts[int(i * (len(pts) - 1) / (k - 1))]) for i in range(k)]
    for _ in range(30):
        groups = [[] for _ in range(k)]
        for x in items:
            groups[min(range(k), key=lambda j: km(pt(x), cents[j]))].append(x)
        cents = [(sum(p["lon"] for p in g) / len(g), sum(p["lat"] for p in g) / len(g)) if g else cents[j] for j, g in enumerate(groups)]
    return groups


# (slug, title, series, small, BIG, tail, font, filter)
BOOKS = [
    # high altitude, India
    ("high-ladakh", "Ladakh above 5,000 m", "High Altitude", "The passes of", "LADAKH", "every trail here tops 5,000 m", "anton", both(coll("Ladakh"), alt(5000))),
    ("high-spiti", "Himachal and Spiti, high", "High Altitude", "Over the top in", "SPITI", "and the high passes of Himachal", "wide", both(coll("Himachal Pradesh"), alt(4000))),
    ("high-kashmir", "Kashmir and Kishtwar, high", "High Altitude", "High lakes of", "Kashmir", "and the Kishtwar ranges", "serif", both(coll("Jammu and Kashmir"), alt(3500))),
    ("high-garhwal", "Garhwal high country", "High Altitude", "Glaciers and meadows of", "GARHWAL", "Uttarakhand above 3,500 m", "anton", both(coll("Uttarakhand"), alt(3500))),
    ("high-east", "The eastern Himalaya", "High Altitude", "Up in the", "EAST", "Sikkim, Arunachal and the Darjeeling hills", "wide", both(coll("Sikkim", "Arunachal Pradesh", "Bagdogra area", "West Bengal"), alt(3000))),
    # Nepal
    ("nepal-everest", "Everest and Makalu", "Nepal", "Walking to", "EVEREST", "Khumbu, Gokyo and Makalu", "anton", reg("Everest")),
    ("nepal-kanchenjunga", "Kanchenjunga and the far east", "Nepal", "The long walk to", "Kanchenjunga", "far eastern Nepal", "serif", reg("Kanchenjunga")),
    ("nepal-manaslu", "Manaslu and Tsum", "Nepal", "Around", "MANASLU", "Tsum valley and Ganesh Himal", "anton", reg("Manaslu")),
    ("nepal-langtang", "Langtang and Rolwaling", "Nepal", "Valleys of", "LANGTANG", "Helambu, Gosainkund and Rolwaling", "wide", both(reg("Langtang"), lambda x: x["lat"] >= 27.9)),
    ("nepal-kathmandu", "Day hikes from Kathmandu", "Nepal", "Day hikes from", "Kathmandu", "the rim of the valley", "serif", lambda x: x["country"] == "Nepal" and km(pt(x), KTM) <= 45),
    ("nepal-mustang", "Mustang", "Nepal", "Into the", "MUSTANG", "Lo Manthang, Muktinath and the dry side", "anton", both(reg("Annapurna"), lambda x: x["lat"] >= 28.7)),
    ("nepal-annapurna", "Annapurna and Mardi", "Nepal", "Under", "Annapurna", "Mardi, Poon Hill and the sanctuary", "serif", reg("Annapurna")),
    # Dolpo / Dhaulagiri / Dhorpatan and the Far West are split by where the trails are (below)
    # Kerala, regional
    ("kerala-north", "North Kerala", "Regional", "Hills of", "WAYANAD", "and Nilambur, North Kerala", "anton", both(coll("Kerala"), reg("Wayanad", "Nilambur"))),
    ("kerala-high-range", "The High Range", "Regional", "Tea country and the", "High Range", "Munnar, Idukki and the coast", "serif", both(coll("Kerala"), reg("Munnar", "Coast"))),
    ("kerala-south", "South Kerala", "Regional", "Down south to", "AGASTHYAMALA", "Ponmudi, Gavi and the southern hills", "wide", both(coll("Kerala"), reg("South"))),
    # Karnataka, regional
    ("karnataka-malnad", "Malnad", "Regional", "Rain country:", "MALNAD", "Chikmagalur, Shivamogga and Sharavathi", "anton", both(coll("Karnataka"), reg("Chikmagalur", "Shivamogga"))),
    ("karnataka-coorg", "Coorg and the south", "Regional", "Coffee hills of", "Coorg", "Kodagu, Mysuru and the Cauvery", "serif", both(coll("Karnataka"), reg("Kodagu", "Mysuru", "Mysore", "MM Hills", "Denkanikottai"))),
    ("karnataka-north", "North Karnataka", "Regional", "Rocks and ruins of", "THE NORTH", "Hampi, Badami and the Deccan edge", "wide", both(coll("Karnataka"), reg("North Karnataka", "Central", "Hills, caves"))),
    # weekends from the cities (after the regional books, so these are the trails left nearest each city)
    ("from-delhi", "Weekends from Delhi", "From the City", "Weekends from", "DELHI", "hills within 300 km", "anton", near("Delhi", 300)),
    ("from-mumbai", "Weekends from Mumbai", "From the City", "Monsoon weekends from", "MUMBAI", "the Sahyadri edge within 150 km", "anton", near("Mumbai", 150, ["Pune"])),
    ("from-pune", "Weekends from Pune", "From the City", "Forts within reach of", "PUNE", "Sahyadri weekends within 150 km", "wide", near("Pune", 150, ["Mumbai"])),
    ("from-bengaluru", "Weekends from Bengaluru", "From the City", "Weekends from", "Bengaluru", "boulders and hills within 250 km", "serif", near("Bengaluru", 250, ["Chennai"])),
    ("from-chennai", "Weekends from Chennai", "From the City", "Out of", "CHENNAI", "the Eastern Ghats within 400 km", "anton", near("Chennai", 400, ["Bengaluru"])),
    # the Deccan: forts and boulders left over across the plateau
    ("deccan", "Forts of the Deccan", "Regional", "Forts and boulders of the", "DECCAN", "Maharashtra, Karnataka, Telangana and Andhra", "anton",
     lambda x: x["collection"] in ("Maharashtra", "Karnataka", "Telangana", "Andhra Pradesh") and __import__("re").search(r"fort|durg|gad\b|gadh|killa|qila|betta|rock|boulder", (x["name"] or ""), __import__("re").I)),
]


# Himalayan valleys, planned Dec 2026 with --append: only trails no earlier book uses, claimed in this order
def around(lon, lat, r): return lambda x: x["country"] == "India" and km(pt(x), (lon, lat)) <= r
VALLEYS = [
    ("valley-parvati", "Parvati valley and Kasol", "Himalayan Valleys", "Above the river at", "Kasol", "the Parvati valley to Malana", "serif", around(77.35, 32.02, 18)),
    ("valley-manali", "Manali and the side valleys", "Himalayan Valleys", "The walks round", "MANALI", "Hampta, Solang, Jagatsukh and Rumsu", "anton", around(77.17, 32.28, 20)),
    ("valley-lahaul", "Lahaul", "Himalayan Valleys", "Past the tunnel:", "LAHAUL", "lakes and high dhars", "wide", around(77.0, 32.62, 40)),
    ("valley-dhauladhar", "The Dhauladhar", "Himalayan Valleys", "Snow above McLeodganj:", "DHAULADHAR", "Triund, Kareri and Indrahar", "anton", around(76.35, 32.27, 22)),
    ("valley-bir", "Bir Billing and Bara Bhangal", "Himalayan Valleys", "Shepherd passes behind", "BIR", "Bara Bhangal, Jalsu and Sari", "wide", around(76.75, 32.05, 25)),
    ("valley-tirthan", "Tirthan, Jalori and Seraj", "Himalayan Valleys", "Quiet villages of", "Tirthan", "Jalori, Seraj and the park edge", "serif", around(77.4, 31.6, 30)),
    ("valley-chamba", "Chamba and Pangi", "Himalayan Valleys", "The far side of Himachal:", "CHAMBA", "Pangi and the Pir Panjal", "anton", around(76.2, 32.7, 45)),
    ("valley-kullu", "Kullu and Malana", "Himalayan Valleys", "Temple treks of", "KULLU", "Prashar, Bijli Mahadev and Malana", "anton", around(77.15, 31.95, 25)),
    ("valley-kashmir", "Kashmir valley day hikes", "Himalayan Valleys", "Green", "Kashmir", "Kolahoi, Tosamaidan and Yousmarg", "serif", around(74.95, 34.1, 50)),
    ("valley-kishtwar", "Kishtwar and Doda", "Himalayan Valleys", "The untouched corner:", "KISHTWAR", "Doda and Bhaderwah", "wide", around(75.75, 33.3, 45)),
    ("valley-leh", "Leh and the Indus", "Himalayan Valleys", "Day hikes from", "LEH", "Stok, Matho and the Indus valley", "anton", around(77.6, 34.1, 45)),
    ("valley-munsiyari", "Munsiyari and Darma", "Himalayan Valleys", "Kumaon's far east:", "MUNSIYARI", "Darma and the Panchachuli", "wide", around(80.3, 30.1, 45)),
]


# (country, number of books, [(sort key, slug, title, small, BIG, tail, font) in that sort order: south->north by "lat", west->east by "lon"])
ABROAD = [
    ("Sri Lanka", 1, [("lat", "sri-lanka", "Sri Lanka", "Tea trails of", "Sri Lanka", "the hill country and the Knuckles", "serif")]),
    ("Bhutan", 1, [("lat", "bhutan", "Bhutan", "High passes of", "BHUTAN", "the Snowman, Jomolhari and the Druk Path", "wide")]),
    ("Japan", 3, [("lat", "japan-south", "Southern Japan", "Shrines and volcanoes of", "Southern Japan", "Kyushu, Shikoku and the Kii peninsula", "serif"),
                  ("lat", "japan-alps", "Fuji and the Japan Alps", "Up", "FUJI", "and the Japan Alps", "anton"),
                  ("lat", "japan-north", "Northern Japan", "Wild country of", "THE NORTH", "Tohoku and Hokkaido", "wide")]),
    ("China", 4, [("lon", "china-west", "Kailash and the far west", "The kora round", "KAILASH", "and the far west", "anton"),
                  ("lon", "china-east-tibet", "Lhasa, Sichuan and central China", "Pilgrim trails from", "LHASA", "through Kham to the sacred peaks of central China", "anton"),
                  ("lon", "china-south", "South China and Hong Kong", "Ridges of", "SOUTH CHINA", "Huangshan, Wugong and the Hong Kong trails", "wide"),
                  ("lon", "china-north", "North China", "Peaks and walls of", "THE NORTH", "Changbai and the hills round Beijing", "anton")]),
    ("Indonesia", 4, [("lon", "indonesia-sumatra", "Sumatra", "Volcanoes of", "SUMATRA", "Kerinci, Marapi and the Barisan range", "anton"),
                      ("lon", "indonesia-java", "Java", "The fire mountains of", "JAVA", "Semeru, Slamet and the Bromo massif", "wide"),
                      ("lon", "indonesia-lombok", "Bali, Lombok and Sulawesi", "Crater rim to crater lake:", "Rinjani", "Bali, Lombok and Sulawesi", "serif"),
                      ("lon", "indonesia-east", "Maluku and Papua", "Into the highlands of", "PAPUA", "and the Maluku islands", "anton")]),
    ("Georgia", 2, [("lon", "georgia-svaneti", "Svaneti and the west", "Towers and glaciers of", "SVANETI", "Racha and western Georgia", "anton"),
                    ("lon", "georgia-kazbegi", "Kazbegi, Tusheti and the east", "Under", "Kazbek", "Tusheti, Khevsureti and the east", "serif")]),
    ("Philippines", 2, [("lat", "philippines-south", "Visayas and Mindanao", "Up", "APO", "the Visayas and Mindanao", "anton"),
                        ("lat", "philippines-luzon", "Luzon", "The sea of clouds:", "Pulag", "and the Cordillera of Luzon", "serif")]),
    ("South Korea", 2, [("lat", "korea-south", "Jeju and the south", "Volcano to", "JIRISAN", "Hallasan, Jeju and the south", "wide"),
                        ("lat", "korea-north", "Seoraksan and the north", "Granite ridges of", "Seoraksan", "and the hills round Seoul", "serif")]),
    ("Malaysia", 2, [("lon", "malaysia-peninsula", "Peninsular Malaysia", "Rainforest of", "TAMAN NEGARA", "and the Main Range", "wide"),
                     ("lon", "malaysia-borneo", "Malaysian Borneo", "Up", "KINABALU", "Sabah and Sarawak", "anton")]),
    ("Taiwan", 1, [("lat", "taiwan", "Taiwan", "The high peaks of", "TAIWAN", "Yushan, Xueshan and the central range", "anton")]),
    ("Kyrgyzstan", 1, [("lat", "kyrgyzstan", "Kyrgyzstan", "Yurts and high lakes of", "Kyrgyzstan", "the Tian Shan and the Alay", "serif")]),
    ("Thailand", 1, [("lat", "thailand", "Thailand", "Forest trails of", "THAILAND", "Doi Inthanon and the northern hills", "wide")]),
]


# more weekends from the city, planned Dec 2026 with --append-cities: only trails no earlier book uses
CITIES.update({"Chandigarh": (76.78, 30.73), "Guwahati": (91.74, 26.14), "Goa": (73.83, 15.49), "Nashik": (73.79, 20.0),
               "Srinagar": (74.8, 34.08), "Madurai": (78.12, 9.93), "Thiruvananthapuram": (76.94, 8.52)})
NOTRAIL = __import__("re").compile(r"\bline\b|railway|footbridge|^odr-", __import__("re").I)
def trail(f): return lambda x: f(x) and not NOTRAIL.search(x["name"] or "")
CITY2 = [
    ("from-chandigarh", "Weekends from Chandigarh", "From the City", "Up from the plains at", "CHANDIGARH", "temple hills of lower Himachal", "wide", trail(near("Chandigarh", 160))),
    ("from-guwahati", "Weekends from Guwahati", "From the City", "Up from Guwahati to", "Shillong", "root bridges and canyons of Meghalaya", "serif", trail(near("Guwahati", 250))),
    ("from-goa", "Weekends from Goa", "From the City", "Monsoon weekends from", "Goa", "beaches, Dudhsagar and Amboli", "serif", trail(near("Goa", 150))),
    ("from-nashik", "Weekends from Nashik", "From the City", "Forts within reach of", "NASHIK", "Salher, Dhodap and Saptashrungi", "wide", trail(near("Nashik", 260))),
    ("from-srinagar", "Weekends from Srinagar", "From the City", "Meadows above", "SRINAGAR", "Gulmarg, Sonamarg and the Sindh valley", "anton", trail(near("Srinagar", 90))),
    ("from-madurai", "Weekends from Madurai", "From the City", "Up from the temple town to", "Kodaikanal", "the Palani hills and the far south of the Ghats", "serif", trail(near("Madurai", 250))),
]



# Central Asia, Pakistan and Indochina, planned Dec 2026 with --append-abroad: only trails no earlier book uses
JUNK = __import__("re").compile(r"k[öo]shyesi|\bstre*e?t|strret|prospyekt|nabyeryejnaya|allyeya|caminho|canal side|stadium|golf|power pole|"
                                r"needs verification|difficult to follow|^way down$|^go up$|^free (trail|way)|^line \d|^cesta$|piste|sadak|jyugiuj|"
                                r"\bvmm|^cc trail|^route 66|bus #|^ford$|^(cbc|ogdcl|ali wah|zain|pashtun nullah|kamar|dhok)|^footprints$|^jhambra$|^grunt$|^herber|^red-white$|^di ao ech|"
                                r"^chastnaya|^brevna$|myeliorator|vodoprovodchik|goluboi|fistashkovyi|^gornyakov|lyoshkin|^smagh|^jağaj|^sport ", __import__("re").I)
def good(c, minkm=1.5): return lambda x: x["country"] == c and (x.get("km") or 0) >= minkm and not JUNK.search(x["name"] or "") and not NOTRAIL.search(x["name"] or "")
def box(lo1, lo2, la1, la2): return lambda x: lo1 <= x["lon"] < lo2 and la1 <= x["lat"] < la2
ABROAD2 = [
    ("pakistan-karakoram", "Karakoram and Hindu Kush", "Pakistan", "Glaciers and passes of the", "KARAKORAM", "Hunza, Baltistan and the Hindu Kush", "anton", both(good("Pakistan"), lambda x: x["lat"] >= 35)),
    ("pakistan-galiyat", "Margalla, Galiyat and Swat", "Pakistan", "Pine ridges of the", "Galiyat", "Margalla, Murree hills and Swat", "serif", both(good("Pakistan"), box(71, 74.5, 33.3, 35))),
    ("tajikistan-fann", "Fann mountains and Yaghnob", "Tajikistan", "Turquoise lakes of the", "FANN", "mountains, Yaghnob and the Zarafshon", "anton", both(good("Tajikistan"), lambda x: x["lon"] < 71)),
    ("tajikistan-pamir", "Pamir", "Tajikistan", "The roof of the world:", "PAMIR", "Bartang, Wakhan and the high passes", "wide", both(good("Tajikistan"), lambda x: x["lon"] >= 71)),
    ("kazakhstan-almaty", "Almaty and the Zailiysky Alatau", "Kazakhstan", "Lakes above", "ALMATY", "the Zailiysky Alatau and Kolsai", "anton", both(good("Kazakhstan"), box(75.5, 79, 42.8, 43.5))),
    ("tian-shan-west", "Chimgan, Ugam and Aksu-Zhabagly", "Uzbekistan", "Horse trails of the western", "TIAN SHAN", "Chimgan, Ugam and Aksu-Zhabagly", "wide",
     lambda x: (good("Uzbekistan")(x) or good("Kazakhstan", 0.5)(x)) and box(69.5, 71, 41, 42.3)(x)),
    ("mongolia", "Mongolia", "Mongolia", "Steppe, Gobi and", "ALTAI", "the far horizons of Mongolia", "anton", good("Mongolia", 1)),
    ("vietnam", "Vietnam", "Vietnam", "Rice terraces and limestone of", "Vietnam", "Fansipan, Ta Xua and the southern hills", "serif", good("Vietnam")),
    ("laos", "Laos", "Laos", "Waterfalls and karst of", "LAOS", "Nong Khiaw, Luang Namtha and the Bolaven", "wide", good("Laos")),
]


def main():
    if "--append-cities" in sys.argv:
        return append(CITY2)
    if "--append-abroad" in sys.argv:
        return append(ABROAD2, cns=["Pakistan", "Tajikistan", "Kazakhstan", "Uzbekistan", "Mongolia", "Vietnam", "Laos"])
    if "--append" in sys.argv:
        return append(VALLEYS)
    # 1. trails already featured in the 25 state issues
    taken = set()
    for s in R.EDITIONS["India"]:
        r = R.api("print_region", s=s)
        lst = R.clean_list(r["list"])
        if len(lst) < R.MIN_STATE_TRAILS:
            continue
        for x in R.pick_featured(lst, R.FEATURED):
            taken.add(x["id"])
    state_feats = len(taken)
    cns = ["India", "Nepal"] + [c for c, _, _ in ABROAD]
    idx = R.clean_list(R.api("print_index", cns="{" + ",".join(f'"{c}"' for c in cns) + "}"))
    free = lambda x: x["id"] not in taken

    out = []
    def claim(slug, title, series, sm, big, tail, font, members):
        members = [x for x in members if free(x)]
        if len(members) < MIN:
            print(f"skip {slug}: only {len(members)}", file=sys.stderr); return
        for x in members: taken.add(x["id"])
        out.append(dict(slug=slug, title=title, series=series, headline=[sm, big, tail, font], country=members[0]["country"],
                        ids=sorted(x["id"] for x in members)))

    for b in BOOKS:
        slug, title, series, sm, big, tail, font, f = b
        claim(slug, title, series, sm, big, tail, font, [x for x in idx if f(x)])
        if slug == "nepal-annapurna":
            # west Nepal: split by where the trails actually are
            dd = [x for x in idx if free(x) and "Dolpo" in (x.get("region") or "")]
            g = kmeans(dd, 3, lambda x: (x["lat"], x["lon"]))
            g.sort(key=lambda gr: -sum(p["lat"] for p in gr) / len(gr))       # north first
            claim("nepal-jumla", "Jumla and Kanjiroba", "Nepal", "Apple country and the high pastures of", "JUMLA", "Kanjiroba and the Tila valley", "anton", g[0])
            claim("nepal-dolpo", "Dolpo", "Nepal", "Beyond the mountains:", "DOLPO", "Dunai, Phoksundo and the hidden valleys", "wide", g[1])
            claim("nepal-rukum", "Rukum and the middle hills", "Nepal", "The quiet middle hills of", "Rukum", "west of Dhorpatan", "serif", g[2])
            fw = [x for x in idx if free(x) and "Far West" in (x.get("region") or "")]
            g = kmeans(fw, 2, lambda x: (x["lon"], x["lat"]))
            g.sort(key=lambda gr: -sum(p["lon"] for p in gr) / len(gr))       # east first
            claim("nepal-rara", "Rara and Karnali", "Nepal", "Lakes of the", "KARNALI", "Rara and the far west", "anton", g[0])
            claim("nepal-far-west", "Api, Saipal and Khaptad", "Nepal", "Nepal's far", "WEST", "Api, Saipal and Khaptad", "wide", g[1])
            # Nepal trails with only the country as their region: to the nearest Nepal book already made
            nepal = [o for o in out if o["country"] == "Nepal"]
            byid = {x["id"]: x for x in idx}
            cents = [(o, (sum(byid[i]["lon"] for i in o["ids"]) / len(o["ids"]), sum(byid[i]["lat"] for i in o["ids"]) / len(o["ids"]))) for o in nepal]
            for x in idx:
                if free(x) and x["country"] == "Nepal":
                    o = min(cents, key=lambda c: km(pt(x), c[1]))[0]
                    o["ids"].append(x["id"]); o["ids"].sort(); taken.add(x["id"])

    # abroad: countries with no useful regions in the data, split by where the trails are, named by hand
    for c, k, names in ABROAD:
        xs = [x for x in idx if free(x) and x["country"] == c]
        gs = kmeans(xs, k, lambda x: (x["lon"], x["lat"])) if k > 1 else [xs]
        gs.sort(key=lambda g: (sum(p["lat"] for p in g) / len(g)) if names[0][0] == "lat" else (sum(p["lon"] for p in g) / len(g)))
        for g, (_, slug, title, sm, big, tail, font) in zip(gs, names):
            claim(slug, title, c, sm, big, tail, font, g)

    print(json.dumps(dict(note="Frozen trail lists for the series books. Built by plan_series.py; a trail is in at most one book, never one featured in a state issue.",
                          state_featured=state_feats, books=out), indent=1))
    for o in out:
        print(f'{o["slug"]:22} {len(o["ids"]):4}  {o["title"]}', file=sys.stderr)


def append(books, cns=("India",)):
    """Add new books to the frozen plan without touching it: every trail already in a book or featured in a state issue stays taken."""
    plan = json.load(open("/app/data/series.json"))
    taken = {i for b in plan["books"] for i in b["ids"]}
    for s in R.EDITIONS["India"]:
        r = R.api("print_region", s=s)
        lst = R.clean_list(r["list"])
        if len(lst) >= R.MIN_STATE_TRAILS:
            taken |= {x["id"] for x in R.pick_featured(lst, R.FEATURED)}
    have = {b["slug"] for b in plan["books"]}
    idx = R.clean_list(R.api("print_index", cns="{" + ",".join(f'"{c}"' for c in cns) + "}"))
    for slug, title, series, sm, big, tail, font, f in books:
        if slug in have:
            print(f"keep {slug}", file=sys.stderr); continue
        members = [x for x in idx if x["id"] not in taken and f(x)]
        if len(members) < MIN:
            print(f"skip {slug}: only {len(members)}", file=sys.stderr); continue
        taken |= {x["id"] for x in members}
        ctry = __import__("collections").Counter(x["country"] for x in members).most_common(1)[0][0]
        plan["books"].append(dict(slug=slug, title=title, series=series, headline=[sm, big, tail, font], country=ctry, ids=sorted(x["id"] for x in members)))
        print(f"{slug}: {len(members)} trails", file=sys.stderr)
    print(json.dumps(plan, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
