"""Surf and beaches books: one per surf region (Sri Lanka, India West Coast, India East Coast, Andaman and Nicobar).
Same paper, fonts, photo grade and credits as the trail guides.

    python -I /app/surf.py region sri-lanka 1   > surf-sri-lanka.pdf
    python -I /app/surf.py region india-west 2  > surf-india-west.pdf
    python -I /app/surf.py region india-east 3  > surf-india-east.pdf
    python -I /app/surf.py region andamans 4    > surf-andamans.pdf

Data: api.print_surf (surf.sql). Curated covers and Andaman gallery: data/surf_covers.json.
Photos: Wikimedia Commons pictures near each spot (plus the user's own Sri Lanka surf photo for No. 01),
and never a photo another book in the library already printed (photo_claims.json).
"""
import json, math, os, re, sys

import numpy as np
from PIL import Image

sys.path.insert(0, "/app")
import film
import render as R
import magpages
import storycover
import wild as W
from maps import View, esc, MUSTARD
CREAM = R.CREAM
import maps

MON = W.MON
SURF_SITE = R.SITE + "/surf/"
COVERS_FILE = os.path.join(R.HERE, "data", "surf_covers.json")
SURF_COVERS = json.load(open(COVERS_FILE)) if os.path.exists(COVERS_FILE) else {}

# Iconic Andaman beaches & bays paired with the 3 curated surf breaks from Postgres.
ANDAMAN_BEACHES = [
    {
        "slug": "radhanagar-beach-swaraj-dweep",
        "name": "Radhanagar Beach, Swaraj Dweep",
        "area": "Islands",
        "lat": 11.9845, "lon": 92.9511,
        "break": "beach", "level": "beginner", "tide": "all",
        "swell": 270, "face": 270,
        "seasons": [2, 2, 2, 2, 1, 0, 0, 0, 0, 1, 2, 2],
        "note": "Wide west-facing arc of white sand backed by rainforest. Calm turquoise shorebreak in the dry season and clean sunset light.",
        "featured": True, "is_beach": True, "photos": [],
    },
    {
        "slug": "kalapathar-beach-swaraj-dweep",
        "name": "Kalapathar Beach, Swaraj Dweep",
        "area": "Islands",
        "lat": 11.9822, "lon": 93.0058,
        "break": "beach", "level": "beginner", "tide": "high",
        "swell": 120, "face": 110,
        "seasons": [2, 2, 2, 2, 1, 0, 0, 0, 0, 1, 2, 2],
        "note": "East-facing strip fringed with dark basalt boulders and leaning palms. Quietest just after sunrise before the day crowd arrives.",
        "featured": False, "is_beach": True, "photos": [],
    },
    {
        "slug": "laxmanpur-beach-shaheed-dweep",
        "name": "Laxmanpur Beach, Shaheed Dweep",
        "area": "Islands",
        "lat": 11.8415, "lon": 93.0169,
        "break": "beach", "level": "beginner", "tide": "low",
        "swell": 290, "face": 280,
        "seasons": [2, 2, 2, 2, 1, 0, 0, 0, 0, 1, 2, 2],
        "note": "Coral-rubble flats and a natural rock arch on Shaheed Dweep (Neil Island), best explored on a falling tide.",
        "featured": True, "is_beach": True, "photos": [],
    },
    {
        "slug": "bharatpur-reef-shaheed-dweep",
        "name": "Bharatpur Reef, Shaheed Dweep",
        "area": "Islands",
        "lat": 11.8390, "lon": 93.0485,
        "break": "reef", "level": "beginner", "tide": "high",
        "swell": 90, "face": 80,
        "seasons": [2, 2, 2, 2, 1, 0, 0, 0, 0, 1, 2, 2],
        "note": "Shallow lagoon beside the jetty with clear coral gardens. Easy swimming at high tide; watch for boat lanes.",
        "featured": False, "is_beach": True, "photos": [],
    },
    {
        "slug": "chidiya-tapu-south-andaman",
        "name": "Chidiya Tapu, South Andaman",
        "area": "Islands",
        "lat": 11.5096, "lon": 92.7077,
        "break": "beach", "level": "beginner", "tide": "mid",
        "swell": 200, "face": 210,
        "seasons": [2, 2, 2, 2, 1, 0, 0, 0, 0, 1, 2, 2],
        "note": "The southern tip of South Andaman: mangroves, forest headland and wide views toward Rutland Island. Swimming is restricted in creek zones.",
        "featured": False, "is_beach": True, "photos": [],
    },
    {
        "slug": "ross-and-smith-islands-diglipur",
        "name": "Ross and Smith Islands, Diglipur",
        "area": "Islands",
        "lat": 13.3075, "lon": 93.0715,
        "break": "sandbar", "level": "beginner", "tide": "low",
        "swell": 90, "face": 90,
        "seasons": [2, 2, 2, 2, 1, 0, 0, 0, 0, 1, 2, 2],
        "note": "Twin northern islands linked by a white sandbar that emerges at low tide. Reached by permit and boat from Aerial Bay.",
        "featured": False, "is_beach": True, "photos": [],
    },
]

REGIONS = {
    "sri-lanka": {
        "api_reg": "sri-lanka",
        "title": "Sri Lanka",
        "country": "Sri Lanka",
        "ocean": "Indian Ocean",
        "cover_pos": "top",
        "story": ("Two coasts of", "SRI LANKA", "32 breaks from Hikkaduwa to Okanda", "wide"),
        "tagline": "Where to surf on both coasts, month by month: 32 breaks from Hikkaduwa to Okanda.",
        "overview_title": "Two coasts, two seasons",
        "overview_bbox": [79.45, 5.75, 82.05, 9.95],
        "overview_zoom": 10,
        "coast_groups": [
            ("South and west", "#B3242B", lambda s: s["area"] != "Ampara",
             "{n} breaks from Hikkaduwa to Tangalle. Offshore and clean from November to April."),
            ("East", "#2C6E7F", lambda s: s["area"] == "Ampara",
             "{n} breaks around Arugam Bay, Pottuvil and Okanda. Best from May to October."),
        ],
        "area_merge": {"Hambantota": "Matara"},
        "area_order": ["Galle", "Matara", "Ampara"],
        "area_titles": {
            "Galle": "Hikkaduwa to Ahangama",
            "Matara": "Weligama, Midigama and Mirissa",
            "Ampara": "Arugam Bay and the east",
        },
        "area_sort": lambda a, s: (-s["lat"], s["lon"]) if a == "Ampara" else (s["lon"], -s["lat"]),
        "highlights": lambda spots, beg, adv: (
            ("Two coasts", "Nov–Apr south · May–Oct east"),
            (f"{len(spots)} breaks", "reefs, points and beaches"),
            (f"{len(beg)} for learners", "where to start"),
        ),
        "editor_title": "One island, two seasons",
        "editor_paras": lambda spots, beg, adv: [
            "Sri Lanka has surf all year, just never on both coasts at once. From November to April the north-east monsoon blows "
            "offshore on the south and west, and the reefs from Hikkaduwa round to Tangalle get clean groundswell from the Southern Ocean. "
            "From May to October the wind turns, the south goes onshore and messy, and the right-hand points around Arugam Bay come alive.",
            "Travelling surfers on the overland road found Hikkaduwa's reef in the late 1960s, and Arugam Bay's main point became famous "
            "in the decade after. After the 2004 tsunami, surf schools and guesthouses were a large part of how both coasts rebuilt.",
            f"This issue covers {len(spots)} breaks: {len(beg)} gentle enough to learn on, {len(adv)} for experienced surfers only, and the rest "
            "somewhere between. Each one has its best months, tide and swell direction. Read the safety page before you paddle out over reef.",
        ],
        "wear": "Boardshorts or a swimsuit and a long-sleeved rash vest. Reef booties help on the shallow reefs.",
        "getting_between": "Galle to Arugam Bay is about 300 km, most of a day by road through Ella or along the south coast.",
        "safety_rules": [
            ("Reef cuts", "Most breaks on the south coast are over coral and rock. Wear booties, fall flat, never dive. Clean every cut the same day: they get infected fast in the heat."),
            ("Sea urchins", "Thick on the shallow reefs at Hikkaduwa, Midigama and Mirissa. Walk out on the sand channels, not across the reef."),
            ("Rip currents", "Strongest on open beaches in the off-season. If one takes you, paddle across it, parallel to the beach, then come in."),
            ("Wrong-season shorebreak", "When the monsoon wind is onshore the beaches dump hard on the sand. Swim and surf on the other coast."),
            ("Crocodiles", "Mugger crocodiles live in the lagoons near Arugam Bay. Don't paddle near the lagoon mouths after rain or at dusk."),
            ("Sun", "The sun is overhead much of the year. Rash vest, zinc, and surf early or late; the wind is usually best then too."),
        ],
    },
    "india-west": {
        "api_reg": "india-west",
        "title": "India West Coast",
        "country": "India",
        "ocean": "Arabian Sea",
        "cover_pos": "top",
        "story": ("Arabian Sea swells:", "WEST COAST", "Maharashtra · Goa · Karnataka · Kerala", "anton"),
        "tagline": "32 breaks along the Konkan and Malabar coast, from Alibaug to Poovar.",
        "overview_title": "Four states, two windows",
        "overview_bbox": [72.2, 7.8, 77.6, 19.3],
        "overview_zoom": 8,
        "coast_groups": [
            ("Konkan and Goa", "#B3242B", lambda s: s["area"] in ("Maharashtra", "Goa"),
             "{n} breaks from Alibaug to Palolem. Cleanest in April–May and September–November."),
            ("Karnataka and Kerala", "#2C6E7F", lambda s: s["area"] in ("Karnataka", "Kerala"),
             "{n} breaks from Karwar and Mulki down to Varkala and Kovalam. Best before and after the monsoon."),
        ],
        "area_merge": {},
        "area_order": ["Maharashtra", "Goa", "Karnataka", "Kerala"],
        "area_titles": {
            "Maharashtra": "Maharashtra · Konkan",
            "Goa": "Goa",
            "Karnataka": "Karnataka · Karwar to Mangaluru",
            "Kerala": "Kerala · Malabar to Kovalam",
        },
        "area_sort": lambda a, s: (-s["lat"], s["lon"]),
        "highlights": lambda spots, beg, adv: (
            ("Two windows", "Apr–May and Sep–Nov"),
            (f"{len(spots)} breaks", "Alibaug to Poovar"),
            (f"{len(beg)} for learners", "sandy bays to start"),
        ),
        "editor_title": "Between the monsoons",
        "editor_paras": lambda spots, beg, adv: [
            "The Arabian Sea works on shoulder windows. Pre-monsoon April and May and post-monsoon September to November bring the cleanest "
            "south-west groundswell from Alibaug down to Poovar. Between June and August the monsoon turns the whole coast into heavy "
            "storm surf with strong rips, best left to experienced surfers watching the flags.",
            "Surfing on the west coast began in the 1960s and 1970s, when travellers stopping at Kovalam borrowed wooden planks and rode "
            "Lighthouse Beach between the fishing boats. In 2004, Mantra Surf Club opened beside the Shambhavi river mouth in Mulki, "
            "giving India its first permanent surf school and helping build a national scene.",
            f"This issue covers {len(spots)} breaks across Maharashtra, Goa, Karnataka and Kerala: {len(beg)} forgiving enough to learn on "
            f"and {len(spots) - len(beg)} intermediate reef, beach and river-mouth waves. Check the monsoon notes and safety page before you paddle out.",
        ],
        "wear": "Boardshorts or a swimsuit and a long-sleeved rash vest all year. Sun protection matters more than neoprene.",
        "getting_between": "Mumbai to Kovalam is roughly 1,600 km along NH 66; the Konkan Railway links Maharashtra, Goa, Karnataka and Kerala.",
        "safety_rules": [
            ("Monsoon rips", "From June to August the south-west monsoon drives heavy currents and red-flag closures. If caught in a rip, swim parallel to the beach before heading in."),
            ("Laterite boulders", "Headlands in Goa, Karnataka and at Varkala hide submerged laterite rock. Watch the low-tide line-up before you paddle out."),
            ("Fishing nets", "Early-morning boats work close to shore, especially off river mouths and harbours. Give nets and outriggers a wide berth."),
            ("Jellyfish", "Blooms follow monsoon storms and warm spells. A long-sleeved rash vest helps protect against stings."),
            ("River-mouth currents", "At Mulki, Kali, Devbagh and Poovar the outgoing tide pulls hard into the Arabian Sea. Check where the channel runs."),
            ("Sun", "Even under light cloud the UV index stays high all year. Use zinc, wear a rash vest and surf the early or late glass."),
        ],
    },
    "india-east": {
        "api_reg": "india-east-andamans",
        "spot_filter": lambda s: s["area"] != "Andaman and Nicobar",
        "title": "India East Coast",
        "country": "India",
        "ocean": "Bay of Bengal",
        "cover_pos": "top",
        "story": ("Bay of Bengal swells:", "EAST COAST", "Odisha · Andhra Pradesh · Tamil Nadu · Puducherry", "anton"),
        "tagline": "12 mainland breaks from Puri and Rushikonda down to Covelong and Manapad.",
        "overview_title": "Three states, one bay",
        "overview_bbox": [77.6, 8.0, 86.5, 20.3],
        "overview_zoom": 8,
        "coast_groups": [
            ("Odisha and Andhra", "#B3242B", lambda s: s["area"] in ("Odisha", "Andhra Pradesh"),
             "{n} breaks from Puri and Gopalpur to Rushikonda and Yarada. Southerly swell runs from April to August."),
            ("Tamil Nadu and Puducherry", "#2C6E7F", lambda s: s["area"] in ("Tamil Nadu", "Puducherry"),
             "{n} breaks from Chennai and Covelong down to Manapad. Cleanest April to August; cyclones possible October to December."),
        ],
        "area_merge": {"Puducherry": "Tamil Nadu"},
        "area_order": ["Odisha", "Andhra Pradesh", "Tamil Nadu"],
        "area_titles": {
            "Odisha": "Odisha",
            "Andhra Pradesh": "Andhra Pradesh · Visakhapatnam",
            "Tamil Nadu": "Tamil Nadu and Puducherry",
        },
        "area_sort": lambda a, s: (-s["lat"], s["lon"]),
        "highlights": lambda spots, beg, adv: (
            ("Main season", "Apr–Aug southerly swell"),
            (f"{len(spots)} breaks", "Puri to Manapad"),
            (f"{len(beg)} for learners", "Chennai, Pondy, Vizag, Puri"),
        ),
        "editor_title": "Long sandbars, warm bay",
        "editor_paras": lambda spots, beg, adv: [
            "Southerly groundswell marches straight up the Bay of Bengal from April to August, lighting up wide sandbars and headlands "
            "from Manapad and Covelong to Rushikonda and Puri. From October to December the north-east monsoon shifts the wind onshore "
            "and brings cyclone warnings, so check the forecast before planning a late-year trip.",
            "Covelong Point south of Chennai grew into one of India's liveliest surf corridors in the early 2000s, turning a traditional "
            "fishing village into a training ground for young shortboarders. Farther south, Manapad's church-backed right peels along a "
            "curving headland, while Serenity Beach, Vizag and Odisha each hold loyal dawn-patrol communities.",
            f"This issue covers {len(spots)} mainland breaks across Odisha, Andhra Pradesh, Tamil Nadu and Puducherry: {len(beg)} forgiving "
            "enough to learn on, one landmark point break for experienced surfers, and the rest in between.",
        ],
        "wear": "Boardshorts or a swimsuit and a long-sleeved rash vest all year. Reef booties help at Muttukadu.",
        "getting_between": "Chennai to Puri is about 1,200 km up the east coast by train or NH 16; Visakhapatnam sits roughly halfway.",
        "safety_rules": [
            ("Cyclone season", "October to December brings north-east monsoon storms and cyclones in the Bay of Bengal. Stay ashore on storm warnings and watch the harbour flags."),
            ("River-mouth currents", "Ramachandi and Bheemunipatnam shift sandbars and pull strongly on an outgoing tide. Time your session for the push or slack."),
            ("Reef and rock", "Muttukadu Reef and Manapad break over shallow rock and reef. Check the tide chart and ask locals where the entry channel sits."),
            ("Fishing boats", "Catamarans and fibreglass boats launch straight through the surf at dawn from Covelong to Puri. Stay clear of their paths and nets."),
            ("Shorebreak", "Open Bay of Bengal beaches like Gopalpur dump steeply on bigger days. Fall flat and protect your head in shallow water."),
            ("Sun", "Tropical glare off the bay burns fast even before 9 am. Surf early, wear a rash vest and keep zinc on hand."),
        ],
    },
    "andamans": {
        "api_reg": "india-east-andamans",
        "spot_filter": lambda s: s["area"] == "Andaman and Nicobar",
        "extra_beaches": ANDAMAN_BEACHES,
        "title": "Andaman and Nicobar",
        "country": "India",
        "ocean": "Andaman Sea",
        "cover_pos": "bottom",
        "story": ("Reef passes and coral bays:", "Andamans", "Little Andaman · Rutland · Swaraj Dweep · Shaheed Dweep", "serif"),
        "tagline": "3 remote surf breaks and 6 island beaches across the Andaman archipelago.",
        "overview_title": "Reefs and island bays",
        "overview_bbox": [92.0, 10.2, 93.4, 13.7],
        "overview_zoom": 9,
        "coast_groups": [
            ("Surf reefs · Little Andaman and Rutland", "#B3242B", lambda s: not s.get("is_beach"),
             "{n} remote reef breaks facing open Andaman Sea and Bay of Bengal swell. Best in March–April and October–November."),
            ("Island beaches · Havelock, Neil and North", "#2C6E7F", lambda s: s.get("is_beach"),
             "{n} coral bays and sandbars across Swaraj Dweep, Shaheed Dweep, South Andaman and Diglipur. Calmest November to April."),
        ],
        "area_merge": {},
        "area_order": ["Andaman and Nicobar", "Islands"],
        "area_titles": {
            "Andaman and Nicobar": "Little Andaman and Rutland",
            "Islands": "Swaraj Dweep, Shaheed Dweep and North",
        },
        "area_sort": lambda a, s: (-s["lat"], s["lon"]),
        "highlights": lambda spots, beg, adv: (
            ("Two sides", "Surf Mar–Apr · Calm bays Nov–Apr"),
            ("3 surf breaks", "Butler Bay, Kumari and Jahaji"),
            ("6 island beaches", "Swaraj, Shaheed and North"),
        ),
        "editor_title": "Outer reefs, quiet bays",
        "editor_paras": lambda spots, beg, adv: [
            "Two distinct coastlines make up an Andaman trip. Down south on Little Andaman and Rutland Island, exposed coral reefs and "
            "points catch long-period Indian Ocean swell during the calm shoulder windows of March–April and October–November, with "
            "rainforest right behind the sand and almost nobody else in the water.",
            "Farther north, Swaraj Dweep (Havelock), Shaheed Dweep (Neil) and the twin islands off Diglipur sit inside calmer Andaman Sea "
            "bays. From November to April their white coral beaches, natural rock arches and sandbars turn glassy and clear — ideal for "
            "swimming, snorkelling and waiting out a forecast between ferry runs.",
            "Because Little Andaman has no surf shops and limited medical access, self-sufficiency matters here. This issue pairs the "
            "3 curated reef breaks with 6 of the archipelago's finest beaches, plus practical ferry and safety notes before you go.",
        ],
        "wear": "Boardshorts or a swimsuit and a long-sleeved rash vest all year. Reef booties are essential on shallow Andaman coral passes.",
        "getting_between": "Port Blair is the gateway (2-hour flight from Chennai). Catamarans reach Swaraj and Shaheed Dweep in 1.5–2 hours; the ferry to Hut Bay on Little Andaman takes around 8 hours.",
        "safety_rules": [
            ("Shallow live coral", "Butler Bay, Kumari Point and Jahaji Beach break over sharp live coral. Wear booties, fall flat and clean every scrape straight away."),
            ("Saltwater crocodiles", "Crocodiles inhabit remote Andaman creeks, mangroves and river mouths. Stay out of muddy estuaries and follow local beach advisories."),
            ("Remote islands", "There are no surf shops on Little Andaman. Carry spare fins, a leash, wax and a ding repair kit before boarding the ferry."),
            ("Monsoon squalls", "May to September brings heavy rain, rough ferry crossings and onshore wind; cyclones can form late in the year."),
            ("Reef-pass currents", "Outgoing tides pull strongly through breaks between reefs and islands. Never paddle across a pass alone."),
            ("Sun", "Clear turquoise water multiplies glare. Surf early or late, wear a rash vest and keep zinc on hand."),
        ],
        "custom_section_title": "Getting to the islands",
        "custom_section_html": lambda name, n: (
            f'<section class="page wpage">{W.runhead(name, "Getting to the islands")}'
            f'<h2 class="wh">Getting to the islands</h2>'
            f'<p class="wdek">Every trip begins in Port Blair (Sri Vijaya Puram). Ferry schedules change with the weather and tide, so leave buffer days before your flight home.</p>'
            f'<div class="island-grid">'
            f'<div class="icard"><h5>01 · Port Blair hub</h5><p>Daily flights connect from Chennai (about 2 hours), Kolkata and Bengaluru. Stock up on sunscreen, reef booties, medicines and cash before leaving town.</p></div>'
            f'<div class="icard"><h5>02 · Little Andaman ferry</h5><p>Government ferries sail from Haddo or Phoenix Bay to Hut Bay in 7–8 hours (often overnight). Book tickets early in peak season and keep a strap on your boardbag.</p></div>'
            f'<div class="icard"><h5>03 · Swaraj and Shaheed Dweep</h5><p>Fast private catamarans and government ships run daily between Port Blair, Swaraj Dweep (Havelock) and Shaheed Dweep (Neil) in 1.5 to 2.5 hours.</p></div>'
            f'<div class="icard"><h5>04 · Diglipur and North Andaman</h5><p>The road north from Port Blair crosses the Jarawa Tribal Reserve in timed convoys. Ross and Smith Islands require a forest permit from Aerial Bay before crossing by boat.</p></div>'
            f'</div>'
            f'<div class="wacc" style="margin-top:5mm"><h5>Protected and restricted zones</h5>'
            f'<p>Parts of the Andaman archipelago — including North Sentinel Island and the Jarawa and Onge tribal reserves — are strictly off-limits by law. '
            f'Never attempt to enter restricted waters, photograph tribal communities or stop along reserve roads.</p></div>'
            f'<div class="sfacts"><div><b>Pack for surfing</b>Spare fins and key, two leashes, tropical wax, Solarez ding kit, reef booties and a waterproof dry bag.</div>'
            f'<div><b>Cash and signal</b>ATMs and mobile data thin out rapidly outside Port Blair and Havelock. Download offline maps before boarding the ferry.</div></div>'
            f'{foot(name, n)}</section>'
        ),
    },
}

BEACHY = re.compile(
    r"beach|bay|surf|wave|sea|coast|reef|point|sunset|sunrise|lagoon|shore|ocean|rock|cove|palm|coconut|stilt|fishermen|"
    r"cliff|headland|arabian|bengal|sand|"
    r"hikkaduwa|weligama|mirissa|midigama|arugam|hiriketiya|unawatuna|koggala|ahangama|tangalle|okanda|pottuvil|polhena|matara|galle|"
    r"kovalam|varkala|mulki|sasihithlu|gokarna|arambol|ashwem|morjim|vagator|anjuna|agonda|palolem|alibaug|varsoli|kashid|"
    r"diveagar|ganpatipule|tarkarli|malpe|kaup|murudeshwar|bekal|kannur|muzhappilangad|kappad|cherai|poovar|"
    r"puri|gopalpur|ramachandi|rushikonda|yarada|bheemunipatnam|bheemili|chennai|thiruvanmiyur|covelong|"
    r"mahabalipuram|puducherry|serenity|auro|manapad|andaman|butler|rutland|havelock|shaheed|swaraj|radhanagar",
    re.I,
)
NOT_BEACH = re.compile(
    r"college|school|institute|temple|church|mosque|hotel|resort|villa|restaurant|cafe|shop|street|road|station|office|"
    r"bank|hospital|building|house|market|bus|train|kovil|dagoba|stupa|statue|museum|fort\b|lighthouse|interior|room|"
    r"sts\d+|crab|hole|cactus|flora|spider|moth|pony|biryani|briyani|burger|veggie|chhena|old man|girls playing|couple|"
    r"crowd|vendor|sand art|party|hippie|bazaar|performer|singing bowl|shack|kayak|men in a boat|workshop|rly|stn|"
    r"novotel|deformations|leaves|cormorant|door|snack|festival|night|garden house|eutropis|nypa|tridacna|plumbago|"
    r"spoladea|portunus|live art|art gathering|gathering|music|dance|concert|stage|band|"
    r"girl is walking|sand in gosthani|valmiki nagar",
    re.I,
)


def dirname(deg):
    return ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][int(((deg or 0) % 360 + 22.5) // 45) % 8]


def compass(swell, face, size=16, is_beach=False):
    """Swell arrow over a circle for surf breaks; calm bay dial for non-surf beaches."""
    c = size / 2; r = c - 1.2
    a = math.radians(swell or 0); f = math.radians(face or 0)
    fx, fy = c + r * math.sin(f), c - r * math.cos(f)
    if is_beach:
        return (f'<svg width="{size}mm" height="{size}mm" viewBox="0 0 {size} {size}">'
                f'<circle cx="{c}" cy="{c}" r="{r}" fill="none" stroke="#7A6A58" stroke-width=".25" stroke-dasharray="1.1 .7"/>'
                f'<text x="{c}" y="1.6" text-anchor="middle" font-family="Montserrat" font-weight="700" font-size="1.6" fill="#7A6A58">N</text>'
                f'<circle cx="{c}" cy="{c}" r="1.4" fill="#2C6E7F"/>'
                f'<line x1="{c}" y1="{c}" x2="{fx:.2f}" y2="{fy:.2f}" stroke="#2C6E7F" stroke-width=".45"/></svg>')
    sx, sy = c + r * math.sin(a), c - r * math.cos(a)
    return (f'<svg width="{size}mm" height="{size}mm" viewBox="0 0 {size} {size}"><circle cx="{c}" cy="{c}" r="{r}" fill="none" stroke="#7A6A58" stroke-width=".25"/>'
            f'<text x="{c}" y="1.6" text-anchor="middle" font-family="Montserrat" font-weight="700" font-size="1.6" fill="#7A6A58">N</text>'
            f'<line x1="{sx:.2f}" y1="{sy:.2f}" x2="{c}" y2="{c}" stroke="#B3242B" stroke-width=".7"/>'
            f'<circle cx="{c}" cy="{c}" r=".9" fill="#B3242B"/>'
            f'<line x1="{c}" y1="{c}" x2="{fx:.2f}" y2="{fy:.2f}" stroke="#3E4129" stroke-width=".4" stroke-dasharray=".8 .5"/></svg>')


def season_strip(m, w=60):
    m = m or [0] * 12
    cw = w / 12
    cells = "".join(f'<rect x="{i * cw:.2f}" y="0" width="{cw - .4:.2f}" height="3" fill="{["#DDD2B1", "#E9B45A", "#B3242B"][v]}"/>'
                    f'<text x="{i * cw + cw / 2:.2f}" y="5.6" text-anchor="middle" font-family="Montserrat" font-size="1.7" fill="#7A6A58">{MON[i][0]}</text>'
                    for i, v in enumerate(m))
    return f'<svg width="{w}mm" height="6.4mm" viewBox="0 0 {w} 6.4">{cells}</svg>'


def best_months(m):
    m = m or []
    good = [i for i, v in enumerate(m) if v == 2]
    if not good:
        return "—"
    runs, start = [], None
    for i in range(12):
        if i in good and start is None:
            start = i
        if start is not None and (i not in good or i == 11):
            end = i if i in good else i - 1
            runs.append([start, end]); start = None
    if len(runs) > 1 and runs[0][0] == 0 and runs[-1][1] == 11:
        runs[0][0] = runs[-1][0]; runs.pop()
    return ", ".join(MON[a] if a == b else f"{MON[a]}–{MON[b]}" for a, b in runs)


def spot_map(spots, w, h, numbered=True, pad=0.25, cid="sm", min_span=0.12, start_num=1):
    xs = [s["lon"] for s in spots]; ys = [s["lat"] for s in spots]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    span = max(max(xs) - min(xs), (max(ys) - min(ys)) * w / h, min_span) * (1 + pad)
    view = View([cx - span / 2, cy - span * h / w / 2, cx + span / 2, cy + span * h / w / 2], w, h, pad=0)
    lay = ""
    for i, s in enumerate(spots, start_num):
        x, y = view.pt(s["lon"], s["lat"])
        col = "#2C6E7F" if s.get("is_beach") else "#B3242B"
        lay += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.1" fill="{col}" stroke="#F4ECD8" stroke-width=".4"/>'
        if numbered:
            lay += f'<text x="{x:.2f}" y="{y + .75:.2f}" text-anchor="middle" font-family="Montserrat" font-weight="800" font-size="2.1" fill="#F4ECD8">{i}</text>'
    return maps.map_svg(view, px_per_mm=5, exag=2.0, contours=False, parks=[], layers=lay, cid=cid, max_z=12)


def region_map(cfg, spots, w=120, h=168):
    lay = ""
    view = View(cfg["overview_bbox"], w, h, pad=0.02)
    g0_pred = cfg["coast_groups"][0][2]
    c0, c1 = cfg["coast_groups"][0][1], cfg["coast_groups"][1][1]
    for s in spots:
        x, y = view.pt(s["lon"], s["lat"])
        col = c0 if g0_pred(s) else c1
        lay += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="1.5" fill="{col}" stroke="#F4ECD8" stroke-width=".3"/>'
    return maps.map_svg(view, px_per_mm=4, exag=2.2, contours=False, parks=[], layers=lay, cid="im", max_z=cfg.get("overview_zoom", 10))


def clean_caption(title, fallback):
    """Latin-only caption for Commons titles (avoids missing Odia/Devanagari glyphs in print fonts)."""
    t = R.tidy_title(title)
    t = "".join(ch for ch in t if ord(ch) < 0x250)
    t = re.sub(r"\s*[-–—:,;|]+\s*", " ", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" .,-_()")
    return t if len(re.findall(r"[A-Za-z]", t)) >= 4 else fallback


CSS = """
.ssc{display:grid;grid-template-columns:1fr 1fr;gap:4mm 6mm}
.ssc .card{border-top:.5mm solid #241C1A;padding-top:2mm;display:flex;gap:3mm;break-inside:avoid;min-width:0}
.ssc .card .t{flex:1;min-width:0}
.ssc h4{font:400 13pt Anton;text-transform:uppercase;margin:0 0 .6mm;letter-spacing:.01em}
.ssc h4 i{font:normal 400 10pt Anton;color:#B3242B;margin-right:1.6mm}
.ssc .chips{font:700 5.8pt Montserrat;letter-spacing:.12em;text-transform:uppercase;color:#4a3f37;margin-bottom:1mm}
.ssc p{margin:0;font-size:8.4pt;line-height:1.4}
.ssc .bm{font-size:7pt;color:#7A6A58;margin-top:1mm}
.sreg{display:flex;gap:6mm;margin-bottom:5mm}
.sreg .m{flex:none}
.sreg .ph{flex:1;min-width:0;display:flex;flex-direction:column;gap:3mm}
.sreg .ph img{width:100%;height:46mm;object-fit:cover;display:block}
.sreg .ph p{font-size:5.6pt;color:#7A6A58;margin:-2mm 0 0}
.sfind{width:100%;border-collapse:collapse;font-size:7.1pt}
.sfind th{font:700 5.8pt Montserrat;letter-spacing:.16em;text-transform:uppercase;color:#7A6A58;text-align:left;border-bottom:.3mm solid #241C1A;padding:1mm}
.sfind td{border-bottom:.15mm solid #d6cbb0;padding:.45mm 1mm;vertical-align:middle}
.sfind td.n{font:400 10pt Anton;color:#B3242B;width:7mm}
.sfind tr.g td{font:400 12pt Anton;text-transform:uppercase;color:#241C1A;padding-top:2.2mm;border-bottom:.3mm solid #241C1A}
.lvl{display:inline-block;font:800 5.4pt Montserrat;letter-spacing:.1em;color:#F4ECD8;padding:.4mm 1.2mm;border-radius:.6mm;text-transform:uppercase}
.lvl.beginner{background:#4C8B68}.lvl.intermediate{background:#D9772B}.lvl.advanced{background:#8E1B1B}.lvl.beach{background:#2C6E7F}
.two{display:flex;gap:7mm}
.two>div{flex:1;min-width:0}
.coast{border-top:.6mm solid #241C1A;padding-top:2mm;margin-bottom:4mm}
.coast h4{font:400 16pt Anton;text-transform:uppercase;margin:0}
.coast p{font-size:9pt;margin:1mm 0 2mm}
.sfacts{display:grid;grid-template-columns:1fr 1fr;gap:3mm 6mm;margin-top:3mm}
.sfacts div{border-top:.3mm solid #241C1A;padding-top:1.5mm;font-size:8.6pt}
.sfacts b{display:block;font:700 5.8pt Montserrat;letter-spacing:.18em;text-transform:uppercase;color:#7A6A58}
.schools{columns:2;column-gap:8mm;font-size:8.6pt}
.schools div{break-inside:avoid;border-bottom:.15mm solid #d6cbb0;padding:1.4mm 0}
.schools b{font-weight:700}.schools span{color:#4a3f37;font-size:7.4pt}
.island-grid{display:grid;grid-template-columns:1fr 1fr;gap:5mm 7mm;margin-top:3mm}
.icard{border-top:.6mm solid #241C1A;padding-top:2.2mm}
.icard h5{font:400 15pt Anton;text-transform:uppercase;margin:0 0 1.4mm;color:#241C1A}
.icard p{margin:0;font-size:9.2pt;line-height:1.48;color:#3a2f28}
/* Adaptive NatGeo-inspired surf cover */
.wcover .smast{position:absolute;left:12mm;right:12mm;color:#F4ECD8;display:flex;flex-direction:column}
.wcover .smast.top{top:27mm}
.wcover .smast.bottom{bottom:25mm}
.wcover .smast .sm{display:block;font:italic 18pt/1.05 DMSerifI;margin-bottom:1.2mm;color:#F4ECD8}
.wcover .smast .big{display:block;line-height:.88}
.wcover .smast .big.anton{font-family:Anton;font-weight:400;text-transform:uppercase;letter-spacing:.005em}
.wcover .smast .big.serif{font-family:DMSerif;font-weight:400;line-height:.92;letter-spacing:-.01em}
.wcover .smast .big.wide{font-family:Montserrat;font-weight:800;text-transform:uppercase;letter-spacing:.18em;line-height:.96}
.wcover .smast .tail{display:block;font:700 7.6pt Montserrat;letter-spacing:.26em;text-transform:uppercase;color:#F4ECD8;margin-top:2.8mm}
.wcover .smast .stag{margin:2.8mm 0 0;max-width:128mm;color:#F4ECD8;font:italic 12.2pt/1.25 DMSerifI}
.wcover ol.shl{position:absolute;left:12mm;bottom:22mm;margin:0;padding:0;list-style:none;display:flex;gap:6mm}
.wcover ol.shl.upper{bottom:auto;top:27mm;left:auto;right:12mm;flex-direction:column;gap:2.6mm;width:66mm;text-align:right}
.wcover ol.shl.upper li{width:auto;padding-top:1.2mm;border-top-width:.3mm}
.wcover ol.shl li{color:#F4ECD8;width:52mm;border-top:.35mm solid #F2A91E;padding-top:2mm}
.wcover ol.shl li b{display:block;font:400 12.5pt Anton;text-transform:uppercase;letter-spacing:.02em}
.wcover ol.shl li span{font:600 5.8pt Montserrat;letter-spacing:.16em;text-transform:uppercase;color:#DDD2B1}
/* Surf feature page overrides (scoped so wild.py is untouched) */
.wbig .cap{position:absolute;right:14mm;top:12.5mm;margin:0;font-size:5.2pt;color:#E6DCC2;background:rgba(36,28,26,.55);padding:.8mm 1.8mm}
.wbig .txt{top:194mm}
.wbig h2{line-height:.95;margin:0 0 1mm;white-space:nowrap}
.wbig .sci{margin:0 0 4mm}
.wbig .cols{gap:10mm;align-items:start}
.wbig .cols p{flex:1.2}
.wbig dl{flex:1.15;display:grid;grid-template-columns:1fr 1.35fr;gap:2.4mm 5mm;margin:0}
.wbig dl div{min-width:0}
.wbig dt{margin-top:0}
.wbig dd{margin-top:.3mm;white-space:nowrap}
"""


def photo_ok(ph):
    if ph.get("local"):
        return os.path.exists(ph["local"])
    t = ph.get("title") or ""
    if not ph.get("thumb", "").startswith("http") or R.BAD_PHOTO.search(t + ph["thumb"]) or NOT_BEACH.search(t) or W.R.ESSAY_BAD.search(t):
        return False
    if R.claimed(ph):
        return False
    return bool(BEACHY.search(t)) or R.unscored_ok(ph)


def load_img(ph, max_px=1800):
    if ph.get("local"):
        if not os.path.exists(ph["local"]):
            return None
        im = Image.open(ph["local"]).convert("RGB")
        im.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
        return im
    return R.photo_img(ph.get("thumb"), max_px)


def load_uri(ph, max_px=1800, **kw):
    if ph.get("local"):
        im = load_img(ph, max_px)
        if im is None:
            return None
        # keep natural skin/water colour on original user surfing photo, with subtle fades & grain
        a = np.asarray(im, np.float32) / 255.0
        h, w = a.shape[:2]
        fade_top, fade_bottom = kw.get("fade_top", 0.0), kw.get("fade_bottom", 0.0)
        vignette = kw.get("vignette", 0.08)
        if vignette:
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            rad = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2)) / 1.414
            a *= (1 - vignette * np.clip(rad, 0, 1) ** 2.2)[..., None]
        if fade_top or fade_bottom:
            y = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
            k = fade_top * np.clip(1 - y / 0.40, 0, 1) ** 1.6 + fade_bottom * np.clip((y - 0.52) / 0.48, 0, 1) ** 1.5
            a = a * (1 - k) + (np.array([28, 24, 22], np.float32) / 255.0) * k
        rng = np.random.default_rng(7)
        a += rng.normal(0, 0.012, (h, w, 1)).astype(np.float32)
        return film.to_uri(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8), "RGB"))
    return R.photo_uri(ph.get("thumb"), max_px, **kw)


def surf_book(reg, issue=1):
    cfg = REGIONS.get(reg)
    if not cfg:
        raise R.NotFound()
    r = R.api("print_surf", reg=cfg["api_reg"])
    if not r:
        raise R.NotFound()
    slug = f"surf-{reg}"
    R.SKIP_NOW[:] = R.COVER_SKIP.get(slug, [])
    R.CLAIMED.clear(); R.CLAIMED.update(re.sub(r"[-_\s]", "", fn) for fn, o in R.OWNERS.items() if o != slug)

    name = cfg["title"]
    spots = list(r["spots"])
    if cfg.get("spot_filter"):
        spots = [s for s in spots if cfg["spot_filter"](s)]
    if cfg.get("extra_beaches"):
        spots.extend(dict(b) for b in cfg["extra_beaches"])

    cr = R.Credits()
    used = set()
    url = f"{SURF_SITE}#r/{cfg['api_reg']}"
    W.PARK_SHORT[0] = name
    emer = magpages.EMERGENCY.get(cfg["country"])

    def key_of(ph):
        return ph.get("local") or ph.get("thumb")

    def take(ph, px=1400, where="", force=False, **kw):
        k = key_of(ph) if ph else None
        if not ph or not k or k in used:
            return None
        if not force and not photo_ok(ph):
            return None
        if force and not ph.get("local") and R.claimed(ph):
            return None
        u = load_uri(ph, px, **kw)
        if u:
            used.add(k)
            cr.add({
                "thumb": k,
                "title": ph.get("title") or where,
                "author": ph.get("author") or "unknown",
                "license": ph.get("license") or "",
                "source": ph.get("source") or "",
                "page": ph.get("page") or "",
            }, where)
        return u

    def cover_ok(ph):
        im = load_img(ph, 300)
        if im is None:
            return False
        g = np.asarray(im.convert("L"), np.float32) / 255
        return float(np.abs(np.diff(g, axis=1)).mean()) > 0.012

    # curated cover first (from data/surf_covers.json)
    order = sorted(spots, key=lambda s: (bool(s.get("is_beach")), not s.get("featured"), s["level"] == "beginner"))
    cov_spec = SURF_COVERS.get(reg)
    cov_u = cov_ph = cov_im = None
    where = cfg.get("cover_pos") or "top"
    f_top, f_bot = (0.52, 0.62) if where == "top" else (0.38, 0.70)
    if cov_spec:
        u = take(cov_spec, 2200, "Cover", force=True, vignette=.08, fade_top=f_top, fade_bottom=f_bot)
        if u:
            cov_u, cov_ph, cov_im = u, cov_spec, load_img(cov_spec, 900)
    if not cov_u:
        for pat in (r"wave|surf|point|bay|beach", r"sea|coast|shore|sunrise|sunset"):
            for s in order:
                for ph in s["photos"]:
                    if photo_ok(ph) and re.search(pat, ph.get("title") or "", re.I) and cover_ok(ph):
                        cov_u = take(ph, 2200, "Cover", vignette=.08, fade_top=f_top, fade_bottom=f_bot)
                        if cov_u:
                            cov_ph = ph; cov_im = load_img(ph, 900); break
                if cov_u:
                    break
            if cov_u:
                break

    # for Andamans, attach curated scenic Wikimedia gallery photos to spots & features
    gallery = list(SURF_COVERS.get(f"{reg}_gallery") or [])

    # group and order spots by region/coast
    area_merge = cfg["area_merge"]
    area_order = cfg["area_order"]
    area_titles = cfg["area_titles"]
    area_sort = cfg["area_sort"]
    areas = []
    for s in spots:
        a = area_merge.get(s["area"], s["area"])
        if a not in areas:
            areas.append(a)
    areas.sort(key=lambda a: area_order.index(a) if a in area_order else 99)
    by_area = {a: [s for s in spots if area_merge.get(s["area"], s["area"]) == a] for a in areas}
    for a in areas:
        by_area[a].sort(key=lambda s, a=a: area_sort(a, s))
    num = {}
    n = 0
    for a in areas:
        for s in by_area[a]:
            n += 1; num[s["slug"]] = n

    # feature pages (up to 6): featured spots first, then round-robin across subregions
    feat_candidates = [s for s in order if s.get("featured")]
    area_queues = [[s for s in by_area[a] if not s.get("featured")] for a in areas]
    round_idx = 0
    while any(area_queues):
        q = area_queues[round_idx % len(area_queues)]
        if q:
            feat_candidates.append(q.pop(0))
        round_idx += 1

    feats, feat_ph = [], {}
    if reg == "andamans" and gallery:
        # curated 5 iconic features: the 3 surf breaks + Radhanagar + Laxmanpur
        by_slug = {s["slug"]: s for s in spots}
        want = [
            ("butler-bay-little-andaman", None),
            ("kumari-point-little-andaman", None),
            ("radhanagar-beach-swaraj-dweep", gallery[4] if len(gallery) > 4 else None),  # Radhanagar Beach
            ("laxmanpur-beach-shaheed-dweep", gallery[2] if len(gallery) > 2 else None),  # Shaheed coral arch
            ("jahaji-beach-rutland", gallery[0] if len(gallery) > 0 else None),           # Sandy lagoon
        ]
        for sl, gph in want:
            s = by_slug.get(sl)
            if not s:
                continue
            u = None; chosen = None
            if gph:
                u = take(gph, 1800, s["name"], force=True, vignette=.08, fade_bottom=.68)
                chosen = gph
            if not u:
                for ph in s["photos"]:
                    u = take(ph, 1800, s["name"], vignette=.08, fade_bottom=.68)
                    if u:
                        chosen = ph; break
            if not u:
                for gph2 in gallery:
                    u = take(gph2, 1800, s["name"], force=True, vignette=.08, fade_bottom=.68)
                    if u:
                        chosen = gph2; break
            if u:
                feats.append(s); feat_ph[s["slug"]] = (u, chosen)
    else:
        for s in feat_candidates:
            if len(feats) == 6:
                break
            for ph in s["photos"]:
                u = take(ph, 1800, s["name"], vignette=.08, fade_bottom=.70)
                if u:
                    feats.append(s); feat_ph[s["slug"]] = (u, ph); break

    beg = [s for s in spots if s["level"] == "beginner" and not s.get("is_beach")]
    adv = [s for s in spots if s["level"] == "advanced"]

    # adaptive NatGeo-inspired cover
    sm_line, big_word, tail_line, st_font = cfg["story"]
    if cov_im is not None:
        zones, accent = storycover.analyse(cov_im)
        where = cfg.get("cover_pos") or storycover.placement(zones)[0]
        band_rgb = np.mean([zones[(where, c)][2] for c in ("left", "centre", "right")], 0) * .5
    else:
        accent, band_rgb = None, np.array([36.0, 28.0, 26.0])
    vivid = bool(accent) and (
        max(int(accent[i:i + 2], 16) for i in (1, 3, 5))
        - min(int(accent[i:i + 2], 16) for i in (1, 3, 5))
    ) > 110
    hl = storycover.pick_colour([accent if vivid else None, CREAM, MUSTARD], band_rgb, 6.0)
    base_pt = {"serif": 88, "wide": 70}.get(st_font, 94)
    big_txt = big_word.upper() if st_font != "serif" else big_word
    big_pt = magpages.fit_pt(big_txt, 186, base_pt, st_font, lines=2)
    hl_cls = "shl upper" if where == "bottom" else "shl"
    lines = "".join(f'<li><b>{esc(t)}</b><span>{esc(sub)}</span></li>' for t, sub in cfg["highlights"](spots, beg, adv))
    p1 = (
        f'<section class="page wcover">'
        + (f'<img class="bg" src="{cov_u}">' if cov_u else "")
        + f'<img class="logo" src="file://{R.BRAND}/logo-cream.svg">'
        f'<div class="dl">Surf and beaches · No. {issue:02d}<br>{esc(cfg["ocean"])}</div>'
        f'<div class="smast {where}">'
        f'<span class="sm">{esc(sm_line)}</span>'
        f'<span class="big {st_font}" style="font-size:{big_pt:.0f}pt;color:{hl}">{esc(big_txt)}</span>'
        f'<span class="tail">{esc(tail_line)}</span>'
        f'<p class="stag">{esc(cfg["tagline"])}</p>'
        f'</div>'
        f'<ol class="{hl_cls}">{lines}</ol>'
        + (f'<p class="cr">{R.credit_line(cov_ph)}</p>' if cov_ph else "")
        + f'<div class="ft"><span>{esc(R.EDITION)} · free edition</span><span>{esc(url.replace("https://", ""))}</span></div></section>'
    )

    import onecover  # a one-off cover, when one has been designed for this book
    if onecover.has(f"surf-{reg}") and onecover.PHOTOS.get(f"surf-{reg}"):
        oph = onecover.PHOTOS[f"surf-{reg}"]
        cr.items[:] = [it for it in cr.items if not str(it[0]).startswith("Cover")]
        cr.add(oph, "Cover"); cr.items.insert(0, cr.items.pop())
        p1 = onecover.cover(R, f"surf-{reg}", dict(thumb=oph["thumb"], credit=R.credit_line(oph), url=url, foot="Free edition",
                                                   strap=f"Surf and beaches · No. {issue:02d}", region=cfg["ocean"],
                                                   lines=list(cfg["highlights"](spots, beg, adv))))

    # plan page counts dynamically for TOC
    area_pages = {}
    pg = 3
    toc = [(pg, cfg["overview_title"]), (pg + 1, "Every break and beach" if cfg.get("extra_beaches") else "Every break")]
    pg += 2
    for a in areas:
        k = 2 if len(by_area[a]) > 8 else 1
        area_pages[a] = (pg, k); toc.append((pg, area_titles.get(a, a))); pg += k
    feat_start = pg
    for i, s in enumerate(feats):
        toc.append((pg + i, s["name"]))
    pg += len(feats)

    schools = sorted(r.get("schools") or [], key=lambda c: c["name"]) if not cfg.get("custom_section_html") else []
    learn_chunks = []
    if cfg.get("custom_section_html"):
        pg_custom = pg
        toc.append((pg_custom, cfg["custom_section_title"]))
        pg += 1
    else:
        if len(beg) > 12:
            learn_chunks.append((beg[:12], False))
            learn_chunks.append((beg[12:], True))
        elif len(beg) > 8 and schools:
            learn_chunks.append((beg[:8], False))
            learn_chunks.append((beg[8:], True))
        else:
            learn_chunks.append((beg, True))
        pg_learn = pg
        toc.append((pg_learn, "Learning to surf"))
        pg += len(learn_chunks)
    pg_safe = pg
    toc.append((pg_safe, "Before you paddle out"))

    # editor
    ed = cfg["editor_paras"](spots, beg, adv)
    ed_html = ""
    if reg == "andamans" and gallery:
        for gph in gallery:
            u = take(gph, 1400, "From the editor · Andamans", force=True, vignette=.08)
            if u:
                cap = clean_caption(gph.get("title"), "Andaman Islands")
                ed_html = f'<figure class="wedimg2"><img src="{u}"><figcaption>{esc(cap)}. {R.credit_line(gph)}</figcaption></figure>'
                break
    if not ed_html:
        for s in order:
            for ph in s["photos"][1:]:
                u = take(ph, 1400, f"From the editor · {s['name']}", vignette=.08)
                if u:
                    cap = clean_caption(ph.get("title"), s["name"])
                    ed_html = f'<figure class="wedimg2"><img src="{u}"><figcaption>{esc(cap)}. {R.credit_line(ph)}</figcaption></figure>'
                    break
            if ed_html:
                break
    tocli = "".join(f"<li><b>{n_}</b><span>{esc(t)}</span></li>" for n_, t in toc)
    body = "".join(f"<p>{magpages.dropcap(x) if i == 0 else esc(x)}</p>" for i, x in enumerate(ed))
    p2 = (f'<section class="page wpage">{W.runhead(name, "From the editor")}<p class="wkick">Surf and beaches · {esc(name)}</p>'
          f'<h2 class="wh">{esc(cfg["editor_title"])}</h2><div class="wed"><div class="l">{body}{ed_html}</div>'
          f'<div class="r"><p class="wkick">Inside this issue</p><ol class="wtoc">{tocli}</ol></div></div>{foot(name, 2)}</section>')

    # overview: two coast/window groups + region map
    def coast_months(xs):
        return [max(s["seasons"][i] if s.get("seasons") else 0 for s in xs) for i in range(12)] if xs else [0] * 12
    coast_blocks = ""
    for label, col, pred, desc_tpl in cfg["coast_groups"]:
        xs = [s for s in spots if pred(s)]
        coast_blocks += (
            f'<div class="coast"><h4 style="color:{col}">{esc(label)}</h4>'
            f'<p>{esc(desc_tpl.format(n=len(xs)))}</p>{season_strip(coast_months(xs), 56)}</div>'
        )
    p3 = (f'<section class="page wpage">{W.runhead(name, cfg["overview_title"])}<h2 class="wh">{esc(cfg["overview_title"])}</h2>'
          f'<div class="two"><div style="flex:none;width:120mm">{region_map(cfg, spots)}</div><div>'
          f'{coast_blocks}'
          f'<p class="wnote">Red: best months. Amber: rideable, less reliable. The dots on the map are every break and beach in this issue.</p>'
          f'</div></div><div class="sfacts">'
          + "".join(f"<div><b>{esc(k)}</b>{esc(v)}</div>" for k, v in (
              ("Water", f"{r.get('water') or ''}, warm all year"),
              ("What to wear", cfg["wear"]),
              ("Typical swell", r.get("typical_swell") or r.get("swell") or ""),
              ("Getting around", cfg["getting_between"]),
          )) + f'</div>{foot(name, 3)}</section>')

    # every break (and beach)
    rows = ""
    for a in areas:
        rows += f'<tr class="g"><td colspan="7">{esc(area_titles.get(a, a))}</td></tr>'
        for s in by_area[a]:
            lvl_cls = "beach" if s.get("is_beach") else s["level"]
            lvl_txt = "calm bay" if s.get("is_beach") else s["level"]
            sw_txt = "—" if s.get("is_beach") else dirname(s["swell"])
            rows += (f'<tr><td class="n">{num[s["slug"]]}</td><td><b>{esc(s["name"])}</b></td><td>{esc(s["break"])}</td>'
                     f'<td><span class="lvl {esc(lvl_cls)}">{esc(lvl_txt)}</span></td><td>{esc(s["tide"])}</td>'
                     f'<td>{sw_txt}</td><td>{esc(best_months(s.get("seasons")))}</td></tr>')
    ev_title = "Every break and beach" if cfg.get("extra_beaches") else "Every break"
    p4 = (f'<section class="page wpage">{W.runhead(name, ev_title)}<h2 class="wh">{esc(ev_title)}</h2>'
          f'<table class="sfind"><thead><tr><th></th><th>Place</th><th>Type</th><th>Level</th><th>Tide</th><th>Swell</th><th>Best</th></tr></thead>'
          f'<tbody>{rows}</tbody></table>{foot(name, 4)}</section>')

    # area pages
    apages = []
    for a in areas:
        xs = by_area[a]; start, k = area_pages[a]
        phs = []
        for s in xs:
            for ph in s["photos"]:
                if len(phs) >= 2:
                    break
                u = take(ph, 1000, f"{area_titles.get(a, a)} · {s['name']}", vignette=.06)
                if u:
                    phs.append((u, ph, s)); break
        if reg == "andamans" and len(phs) < 2:
            for gph in gallery:
                if len(phs) >= 2:
                    break
                u = take(gph, 1000, f"{area_titles.get(a, a)}", force=True, vignette=.06)
                if u:
                    phs.append((u, gph, {"name": area_titles.get(a, a)}))

        def card(s):
            is_b = bool(s.get("is_beach"))
            badge = '<span class="lvl beach">calm bay</span>' if is_b else f'<span class="lvl {esc(s["level"])}">{esc(s["level"])}</span>'
            meta = f'{esc(s["break"])} · {esc(s["tide"])} tide · faces {dirname(s["face"])}' if is_b else f'{esc(s["break"])} · {esc(s["tide"])} tide · swell {dirname(s["swell"])}'
            return (f'<div class="card"><div>{compass(s["swell"], s["face"], is_beach=is_b)}</div><div class="t"><h4><i>{num[s["slug"]]}</i>{esc(s["name"])}</h4>'
                    f'<div class="chips">{badge} {meta}</div>'
                    f'<p>{esc(s.get("note") or "")}</p><div class="bm">Best: {esc(best_months(s.get("seasons")))}</div></div></div>')

        chunks = [xs[:4], xs[4:]] if k == 2 else [xs]
        first_num = num[xs[0]["slug"]] if xs else 1
        for j, chunk in enumerate(chunks):
            head = ""
            if j == 0:
                ph_html = "".join(
                    f'<img src="{u}"><p>{esc(clean_caption(ph.get("title"), s["name"]))}. {R.credit_line(ph)}</p>'
                    for u, ph, s in phs
                )
                head = (f'<div class="sreg"><div class="m">{spot_map(xs, 100, 100 if phs else 70, cid=f"a{start}", start_num=first_num)}</div><div class="ph">{ph_html}</div></div>')
            apages.append(
                f'<section class="page wpage">{W.runhead(name, area_titles.get(a, a))}<h2 class="wh">{esc(area_titles.get(a, a))}</h2>'
                f'{head}<div class="ssc">{"".join(card(s) for s in chunk)}</div>{foot(name, start + j)}</section>'
            )

    # feature pages: up to 6 full-bleed breaks/beaches with clean photos
    fpages = []
    for i, s in enumerate(feats):
        u, ph_ = feat_ph[s["slug"]]
        is_b = bool(s.get("is_beach"))
        if is_b:
            rows_dl = (
                ("Type", s["break"]), ("Character", "calm bay"), ("Best tide", s["tide"]),
                ("Faces", dirname(s["face"])), ("Region", "Andaman Sea"), ("Best months", best_months(s.get("seasons"))),
            )
            extra = "Ideal for swimming, snorkelling and quiet dry-season days on the sand."
        else:
            rows_dl = (
                ("Break", s["break"]), ("Level", s["level"]), ("Tide", s["tide"]),
                ("Swell", f'{dirname(s["swell"])} ({s["swell"]}°)'), ("Faces", dirname(s["face"])),
                ("Best months", best_months(s.get("seasons"))),
            )
            extra = extra_line(s)
        dl = "".join(f"<div><dt>{esc(k_)}</dt><dd>{esc(v)}</dd></div>" for k_, v in rows_dl)
        h_pt = magpages.fit_pt(s["name"].upper(), 182, 46, "anton", lines=1)
        fpages.append(
            f'<section class="page wbig">' + (f'<img class="hero" src="{u}">' if u else "")
            + f'<div class="num">{feat_start + i:02d}</div>' + (f'<p class="cap">{R.credit_line(ph_)}</p>' if ph_ else "")
            + f'<div class="txt"><h2 style="font-size:{h_pt:.0f}pt">{esc(s["name"])}</h2><p class="sci">{esc(area_titles.get(s["area"], s["area"]))}</p>'
            f'<div class="cols"><p>{esc(s.get("note") or "")} {esc(extra)}</p><dl>{dl}</dl></div></div>'
            f'<div class="ft"><span>Bro Knows A Trail · Surf and beaches · {esc(name)}</span><span>{feat_start + i}</span></div></section>'
        )

    # custom section (Andamans) or Learning to surf (paginated)
    mid_pages = []
    if cfg.get("custom_section_html"):
        mid_pages.append(cfg["custom_section_html"](name, pg_custom))
    else:
        def near(c):
            s = min(spots, key=lambda s: (s["lat"] - c["lat"]) ** 2 + (s["lon"] - c["lon"]) ** 2)
            return s["name"]
        sch = "".join(
            f'<div><b>{esc(c["name"])}</b> <span>· {esc(c["kind"])} near {esc(near(c))}'
            f'{" · " + esc(", ".join(c["services"])) if c.get("services") else ""}</span></div>'
            for c in sorted(schools, key=lambda c: near(c))
        )
        for j, (chunk, show_schools) in enumerate(learn_chunks):
            bl = "".join(
                f'<div class="card"><div>{compass(s["swell"], s["face"])}</div><div class="t"><h4><i>{num[s["slug"]]}</i>{esc(s["name"])}</h4>'
                f'<p>{esc(s.get("note") or "")}</p><div class="bm">Best: {esc(best_months(s.get("seasons")))}</div></div></div>'
                for s in chunk
            )
            intro = (
                f'<p class="wdek">Start on sand, not reef. These {len(beg)} breaks have soft waves over a sandy bottom or a sheltered bay, '
                f'and most have boards for hire on the beach.</p>'
                if j == 0 else
                f'<p class="wdek">More learner breaks, plus surf schools and board hire mapped across {esc(name)}.</p>'
            )
            sch_html = (
                f'<p class="wkick" style="margin-top:6mm">Surf schools and board hire on the map</p><div class="schools">{sch}</div>'
                f'<p class="wnote">From OpenStreetMap. Places open and close: check before you go.</p>'
                if (show_schools and sch) else ""
            )
            mid_pages.append(
                f'<section class="page wpage">{W.runhead(name, "Learning to surf")}<h2 class="wh">Learning to surf</h2>'
                f'{intro}<div class="ssc">{bl}</div>{sch_html}{foot(name, pg_learn + j)}</section>'
            )

    # safety
    rl = "".join(f"<div><h5>{esc(h)}</h5>{esc(t)}</div>" for h, t in cfg["safety_rules"])
    sos = "".join(f"<div><b>{esc(num_)}</b><span>{esc(what)}</span></div>" for num_, what in (emer or [])[:3]) if emer else ""
    p_safe = (
        f'<section class="page wpage">{W.runhead(name, "Before you paddle out")}<h2 class="wh">Before you paddle out</h2>'
        f'<p class="wdek">Check the conditions, know where the channel is, and ask locals before heading into the water at a new spot.</p>'
        f'<div class="wrules">{rl}</div><div class="wsos">{sos}</div>{foot(name, pg_safe)}</section>'
    )

    # pick back cover BEFORE rendering credits so it is always listed!
    back_u = back_ph = None
    if reg == "andamans" and gallery:
        for gph in reversed(gallery):
            u = take(gph, 1800, "Back cover · Andaman Islands", force=True, vignette=.1)
            if u:
                back_u, back_ph = u, gph; break
    if not back_u:
        for s in reversed(order):
            for ph in s["photos"]:
                u = take(ph, 1800, f"Back cover · {s['name']}", vignette=.1)
                if u:
                    back_u, back_ph = u, ph; break
            if back_u:
                break

    cred = (
        f'<section class="flow wcred">{W.runhead(name, "Credits")}<h2 class="wh">Credits</h2>{cr.html()}'
        f'<h3>Data</h3><p>Surf breaks, seasons and notes: Bro Knows A Spot surf map. Surf schools and coastline © OpenStreetMap contributors (ODbL). '
        f'Terrain: Mapzen terrain tiles on AWS Open Data. Photographs: Wikimedia Commons and Bro Knows A Spot, each credited above.</p></section>'
    )
    back = (
        f'<section class="page wback">' + (f'<img class="bg" src="{back_u}">' if back_u else "") + '<div class="wash"></div>'
        f'<h2>Today\'s<br>surf, live.</h2><p class="s">Every break in {esc(name)} on the surf map, with this week\'s swell and wind. Free, no sign-up.</p>'
        f'<div class="q">{R.qr(url, 30)}{esc(url.replace("https://", ""))}</div>'
        + (f'<p class="cr">{R.credit_line(back_ph)}</p>' if back_ph else "")
        + f'<div class="ft"><span>Bro Knows A Trail · Surf and beaches</span><span>{esc(R.EDITION)}</span></div></section>'
    )

    css = (W.CSS + CSS + __import__("onecover").CSS).replace("APPDIR", R.HERE).replace("PAPERURI", R.film.paper_uri(R.CACHE))
    return R.to_pdf(R.page_doc(
        f"{name} · Surf and beaches",
        p1 + p2 + p3 + p4 + "".join(apages) + "".join(fpages) + "".join(mid_pages) + p_safe + cred + back,
        magpages.CSS3 + css,
    ))


def extra_line(s):
    return {
        "beginner": "Good for learning when it is small.",
        "intermediate": "Best for surfers who can already turn and read a line-up.",
        "advanced": "For experienced surfers only: shallow, fast or both.",
    }.get(s["level"], "")


def foot(name, n):
    return f'<div class="wfoot"><span>Bro Knows A Trail · Surf and beaches · {esc(name)}</span><span>{n}</span></div>'


if __name__ == "__main__":
    kind, key = sys.argv[1], sys.argv[2]
    out = {"region": lambda: surf_book(key, int(sys.argv[3]) if len(sys.argv) > 3 else 1)}[kind]()
    sys.stdout.buffer.write(out)
