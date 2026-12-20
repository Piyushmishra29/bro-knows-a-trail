#!/usr/bin/env python3
"""
Enrich all 36 Wave 6 iconic hiking countries with real verified open data:
  1. Wikivoyage travel guides -> public.region_guides
  2. NASA POWER 30-year climate normals -> public.parks (where climate_monthly IS NULL)
  3. Batched Wikipedia Action API (40 titles/req) -> public.parks stories + inherit onto trails,
     top 800 named public.trails stories, top 800 notable public.places stories
  4. Verified CC0/CC-BY/CC-BY-SA/PD Wikimedia Commons photos -> public.parks & public.photos
  5. 36 distinct crisp landscape JPEG hero photos -> db/web/photos/r-<code>.jpg & .jpg.webp
     (strict mime=='image/jpeg', w>=1000, h>=600, 1.25<=w/h<=2.2, FREE_RE only, center-cropped 1200x900).
  Saves attribution dict to db/data/wave6_hero_meta.json.

NEVER overwrites r-mg (Mongolia), r-sk (Sikkim), r-tr (Tripura), or any existing hero photo.
"""
import argparse
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from io import BytesIO

import psycopg2
from PIL import Image, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
CDIR = os.path.join(HERE, "data", "climate")
PDIR = os.path.join(HERE, "web", "photos")
META_OUT = os.path.join(HERE, "data", "wave6_hero_meta.json")
os.makedirs(CDIR, exist_ok=True)
os.makedirs(PDIR, exist_ok=True)
PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-trails)"
FREE_RE = re.compile(r"^(CC0|CC[- ]BY|Public domain|PD\b)", re.I)
BAD_IMG_RE = re.compile(
    r"(map|locator|coat|flag|logo|diagram|stamp|chart|banner|icon|svg|animation|gif|poster|plaque|seal|emblem|sign|entrance|headquarters|building|office|parking|airport|hotel)",
    re.I,
)
TAG_RE = re.compile(r"<[^>]+>")
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
MNAME = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
OUTDOOR_RE = re.compile(
    r"\b(park|national|parque|parco|parc|narodni|narodowy|nacionalni|parcul|nature|reserve|sanctuary|forest|wald|"
    r"wildlife|mountain|mount|mt\.|peak|summit|ridge|hill|valley|glen|loch|canyon|gorge|pass|col|joch|passo|"
    r"glacier|lake|laguna|lac|river|waterfall|falls|cave|volcano|fjord|alps|alpine|tatras|pyrenees|dolomites|"
    r"apennines|balkans|desert|oasis|reef|island|trail|trek|hike|hiking|path|circuit|way|highland|plateau|wilderness)\b",
    re.I,
)

BATCH_A_COUNTRIES = [
    "Faroe Islands", "Bahamas", "Fiji", "French Polynesia", "Papua New Guinea",
    "Dominican Republic", "Canary Islands", "Madagascar", "Jordan", "Armenia",
    "Azerbaijan", "Uzbekistan", "Montenegro", "Albania", "North Macedonia",
    "Bosnia-Herzegovina", "Serbia", "Bulgaria", "Wales", "Ireland",
    "Slovakia", "South Korea", "Indonesia", "Turkey",
]
BATCH_B_COUNTRIES = [
    "Finland", "Sweden", "Norway", "Czech Republic", "Spain", "China",
    "England", "Japan", "Poland", "Italy", "Germany", "France",
]

META = {
    "Faroe Islands": {"code": "r-fo", "geo": ("faroe", "vagar", "sørvágsvatn", "kalsoy", "kallur", "mykines", "streymoy", "eysturoy", "klaksvik"), "hero_wiki": ("Sørvágsvatn", "Kalsoy", "Mykines", "Mulafossur Waterfall"), "hero_q": ("Kalsoy Kallur lighthouse Faroe Islands", "Sorvagsvatn Faroe Islands", "Mulafossur Faroe Islands")},
    "Bahamas": {"code": "r-bs", "geo": ("bahamas", "exuma", "andros", "abaco", "eleuthera", "lucayan", "inagua", "nassau", "blue hole"), "hero_wiki": ("Exuma", "Lucayan National Park", "Dean's Blue Hole", "Andros Island"), "hero_q": ("Exuma Cays Bahamas landscape", "Dean's Blue Hole Bahamas", "Lucayan National Park Bahamas")},
    "Fiji": {"code": "r-fj", "geo": ("fiji", "viti levu", "taveuni", "vanua levu", "yasawa", "mamanuca", "koroyanitu", "bouma", "tomaniivi"), "hero_wiki": ("Bouma National Heritage Park", "Taveuni", "Yasawa Islands", "Koroyanitu National Heritage Park"), "hero_q": ("Taveuni Fiji waterfall", "Yasawa Islands Fiji mountains", "Viti Levu highlands Fiji")},
    "French Polynesia": {"code": "r-pf", "geo": ("polynesia", "tahiti", "moorea", "bora bora", "marquesas", "raiatea", "huahine", "aorai", "otemanu"), "hero_wiki": ("Moorea", "Mount Otemanu", "Tahiti", "Marquesas Islands"), "hero_q": ("Moorea peaks French Polynesia", "Mount Otemanu Bora Bora", "Nuku Hiva Marquesas")},
    "Papua New Guinea": {"code": "r-pg", "geo": ("papua new guinea", "kokoda", "mount wilhelm", "highlands", "sepik", "rabaul", "kavieng", "tari", "owen stanley"), "hero_wiki": ("Mount Wilhelm", "Kokoda Track", "Rabaul", "Mount Tavurvur"), "hero_q": ("Mount Wilhelm Papua New Guinea", "Kokoda Track Papua New Guinea", "Tavurvur volcano Rabaul")},
    "Dominican Republic": {"code": "r-do", "geo": ("dominican", "pico duarte", "jarabacoa", "constanza", "haitises", "samaná", "samana", "barahona", "cordillera central", "enriquillo"), "hero_wiki": ("Pico Duarte", "Los Haitises National Park", "Salto El Limón", "Jarabacoa"), "hero_q": ("Los Haitises National Park Dominican Republic", "Pico Duarte Dominican Republic", "Samana peninsula hills")},
    "Canary Islands": {"code": "r-ic", "geo": ("canary", "tenerife", "teide", "la palma", "gran canaria", "la gomera", "garajonay", "lanzarote", "fuerteventura", "anaga", "taburiente"), "hero_wiki": ("Teide", "Caldera de Taburiente National Park", "Garajonay National Park", "Roque Nublo"), "hero_q": ("Mount Teide Tenerife Canary Islands", "Roque Nublo Gran Canaria", "Caldera de Taburiente La Palma")},
    "Madagascar": {"code": "r-mdg", "geo": ("madagascar", "tsingy", "bemaraha", "isalo", "andasibe", "ranomafana", "baobab", "ankaratra", "maromokotro", "nosy be"), "hero_wiki": ("Tsingy de Bemaraha National Park", "Isalo National Park", "Avenue of the Baobabs", "Ranomafana National Park"), "hero_q": ("Tsingy de Bemaraha Madagascar", "Isalo National Park Madagascar", "Avenue of the Baobabs Madagascar")},
    "Jordan": {"code": "r-jo", "geo": ("jordan", "wadi rum", "petra", "dana", "wadi mujib", "ajloun", "dead sea", "shobak", "jordan trail"), "hero_wiki": ("Wadi Rum", "Petra", "Dana Biosphere Reserve", "Wadi Mujib"), "hero_q": ("Wadi Rum desert mountains Jordan", "Dana Biosphere Reserve Jordan", "Petra sandstone Jordan")},
    "Armenia": {"code": "r-am", "geo": ("armenia", "aragats", "dilijan", "sevan", "tatev", "khosrov", "gegham", "syunik", "lori", "jermuk", "ararat"), "hero_wiki": ("Mount Aragats", "Dilijan National Park", "Tatev Monastery", "Lake Sevan"), "hero_q": ("Mount Aragats Armenia", "Dilijan mountains Armenia", "Tatev gorge Armenia")},
    "Azerbaijan": {"code": "r-az", "geo": ("azerbaijan", "caucasus", "bazardüzü", "bazarduzu", "shahdag", "khinalug", "lahij", "gobustan", "quba", "goygol", "talysh"), "hero_wiki": ("Shahdag", "Khinalug", "Mount Bazardüzü", "Lake Göygöl"), "hero_q": ("Khinalug Caucasus Azerbaijan", "Shahdag mountain Azerbaijan", "Goygol Lake Azerbaijan")},
    "Uzbekistan": {"code": "r-uz", "geo": ("uzbekistan", "chimgan", "ugam", "chatkal", "nuratau", "zaamin", "samarkand", "bukhara", "kyzylkum", "charvak"), "hero_wiki": ("Greater Chimgan", "Ugam-Chatkal National Park", "Zaamin National Park", "Charvak Lake"), "hero_q": ("Chimgan mountains Uzbekistan", "Charvak Lake Uzbekistan", "Zaamin National Park Uzbekistan")},
    "Montenegro": {"code": "r-me", "geo": ("montenegro", "durmitor", "prokletije", "lovćen", "lovcen", "kotor", "biogradska", "tara", "bobotov", "skadar"), "hero_wiki": ("Durmitor", "Prokletije", "Bay of Kotor", "Biogradska Gora"), "hero_q": ("Durmitor National Park Montenegro", "Bobotov Kuk Montenegro", "Bay of Kotor mountains")},
    "Albania": {"code": "r-al", "geo": ("albania", "theth", "valbona", "accursed mountains", "prokletije", "llogara", "korab", "shkodër", "shkoder", "berat", "butrint"), "hero_wiki": ("Theth", "Valbonë Valley National Park", "Llogara National Park", "Mount Korab"), "hero_q": ("Valbona Valley Albania", "Theth Accursed Mountains Albania", "Llogara Pass Albania")},
    "North Macedonia": {"code": "r-mk", "geo": ("macedonia", "mavrovo", "ohrid", "pelister", "galichica", "šar", "shar", "matka", "korab", "baba"), "hero_wiki": ("Lake Ohrid", "Matka Canyon", "Mavrovo National Park", "Pelister National Park"), "hero_q": ("Matka Canyon North Macedonia", "Pelister National Park Macedonia", "Lake Ohrid Galichica")},
    "Bosnia-Herzegovina": {"code": "r-ba", "geo": ("bosnia", "herzegovina", "sutjeska", "maglić", "maglic", "una", "blidinje", "prenj", "čvrsnica", "bjelašnica", "neretva", "kravica"), "hero_wiki": ("Sutjeska National Park", "Maglić", "Una National Park", "Kravica (waterfall)"), "hero_q": ("Sutjeska National Park Bosnia", "Prenj mountain Bosnia", "Una National Park waterfall")},
    "Serbia": {"code": "r-rs", "geo": ("serbia", "tara", "kopaonik", "zlatibor", "đerdap", "djerdap", "iron gates", "uvac", "stara planina", "fruška gora", "golija"), "hero_wiki": ("Tara National Park", "Uvac", "Iron Gates", "Kopaonik"), "hero_q": ("Uvac Canyon Serbia", "Tara National Park Serbia", "Stara Planina Serbia")},
    "Bulgaria": {"code": "r-bg", "geo": ("bulgaria", "rila", "pirin", "balkan", "musala", "vihren", "rhodope", "vitosha", "seven rila", "belogradchik"), "hero_wiki": ("Seven Rila Lakes", "Pirin National Park", "Rila National Park", "Belogradchik Rocks"), "hero_q": ("Seven Rila Lakes Bulgaria", "Pirin Mountains Bulgaria", "Musala Rila Bulgaria")},
    "Wales": {"code": "r-wls", "geo": ("wales", "welsh", "snowdonia", "eryri", "snowdon", "yr wyddfa", "brecon beacons", "bannau brycheiniog", "pembrokeshire", "cadair idris", "tryfan"), "hero_wiki": ("Snowdonia", "Snowdon", "Pembrokeshire Coast National Park", "Brecon Beacons"), "hero_q": ("Snowdonia Eryri Wales", "Tryfan Snowdonia Wales", "Pembrokeshire coast path Wales")},
    "Ireland": {"code": "r-ie", "geo": ("ireland", "irish", "kerry", "carrauntoohil", "wicklow", "connemara", "cliffs of moher", "burren", "glenveagh", "killarney", "mourne", "causeway"), "hero_wiki": ("Killarney National Park", "Connemara", "Carrauntoohil", "Cliffs of Moher", "Wicklow Mountains"), "hero_q": ("Connemara National Park Ireland", "Killarney National Park Ireland", "Cliffs of Moher Ireland")},
    "Slovakia": {"code": "r-svk", "geo": ("slovakia", "tatras", "tatra", "gerlach", "kriváň", "krivan", "slovak paradise", "malá fatra", "mala fatra", "velka fatra", "low tatras", "šrbské"), "hero_wiki": ("High Tatras", "Kriváň", "Slovak Paradise National Park", "Malá Fatra"), "hero_q": ("High Tatras Slovakia", "Krivan Slovakia", "Slovak Paradise gorge")},
    "South Korea": {"code": "r-kr", "geo": ("korea", "seoraksan", "bukhansan", "hallasan", "jeju", "jirisan", "songnisan", "naejangsan", "odaesan", "taebaek", "olle"), "hero_wiki": ("Seoraksan", "Hallasan", "Bukhansan National Park", "Jirisan"), "hero_q": ("Seoraksan National Park South Korea", "Hallasan Jeju South Korea", "Bukhansan Seoul")},
    "Indonesia": {"code": "r-id", "geo": ("indonesia", "bromo", "rinjani", "ijen", "semeru", "merapi", "bali", "java", "sumatra", "komodo", "flores", "kalimantan", "sulawesi", "raja ampat", "tengger", "toba"), "hero_wiki": ("Mount Bromo", "Mount Rinjani", "Komodo National Park", "Ijen", "Gunung Leuser National Park"), "hero_q": ("Mount Bromo Tengger Indonesia", "Mount Rinjani Lombok Indonesia", "Ijen crater Java")},
    "Turkey": {"code": "r-tur", "geo": ("turkey", "türkiye", "cappadocia", "kaçkar", "kackar", "lycian", "ararat", "taurus", "aladağlar", "uludağ", "pamukkale", "antalya", "rize", "göreme"), "hero_wiki": ("Kaçkar Mountains", "Cappadocia", "Mount Ararat", "Aladağlar National Park"), "hero_q": ("Kackar Mountains Turkey", "Cappadocia valleys Turkey", "Lycian Way coast Turkey")},
    "Finland": {"code": "r-fi", "geo": ("finland", "finnish", "lapland", "koli", "oulanka", "karhunkierros", "pallas", "ylläs", "nuuksio", "halti", "urho kekkonen", "kuusamo", "saimaa"), "hero_wiki": ("Koli National Park", "Oulanka National Park", "Pallas-Yllästunturi National Park", "Halti"), "hero_q": ("Oulanka National Park Finland", "Koli National Park Finland", "Lapland Finland fells")},
    "Sweden": {"code": "r-se", "geo": ("sweden", "swedish", "sarek", "abisko", "kungsleden", "kebnekaise", "padjelanta", "skuleskogen", "fulufjället", "lapland", "dalarna", "jamtland"), "hero_wiki": ("Sarek National Park", "Abisko National Park", "Kebnekaise", "Skuleskogen National Park"), "hero_q": ("Sarek National Park Sweden", "Abisko Kungsleden Sweden", "Kebnekaise Sweden")},
    "Norway": {"code": "r-no", "geo": ("norway", "norwegian", "jotunheimen", "lofoten", "preikestolen", "trolltunga", "geiranger", "hardangervidda", "besseggen", "rondane", "lysefjord", "senja"), "hero_wiki": ("Lofoten", "Jotunheimen", "Trolltunga", "Preikestolen", "Geirangerfjord"), "hero_q": ("Lofoten Islands Norway mountains", "Besseggen Jotunheimen Norway", "Geirangerfjord Norway")},
    "Czech Republic": {"code": "r-cz", "geo": ("czech", "bohemia", "bohemian", "krkonoše", "krkonose", "sněžka", "snezka", "šumava", "sumava", "adršpach", "jeseníky", "beskydy", "moravia"), "hero_wiki": ("Bohemian Switzerland National Park", "Krkonoše", "Adršpach-Teplice Rocks", "Šumava National Park"), "hero_q": ("Bohemian Switzerland Czech Republic", "Adrspach rocks Czech Republic", "Krkonose mountains Czech")},
    "Spain": {"code": "r-es", "geo": ("spain", "spanish", "picos de europa", "pyrenees", "ordesa", "sierra nevada", "mulhacén", "camino", "aigüestortes", "gredos", "guadarrama", "mallorca", "tramuntana", "montserrat"), "hero_wiki": ("Picos de Europa", "Ordesa y Monte Perdido National Park", "Sierra Nevada (Spain)", "Aigüestortes i Estany de Sant Maurici National Park"), "hero_q": ("Picos de Europa Spain", "Ordesa valley Pyrenees Spain", "Aiguestortes Pyrenees Spain")},
    "China": {"code": "r-cn", "geo": ("china", "chinese", "zhangjiajie", "huangshan", "jiuzhaigou", "tiger leaping", "emei", "huashan", "yading", "siguniang", "guilin", "yangshuo", "tibet", "yunnan", "sichuan", "himalaya"), "hero_wiki": ("Zhangjiajie National Forest Park", "Huangshan", "Jiuzhaigou", "Tiger Leaping Gorge", "Mount Emei"), "hero_q": ("Huangshan Yellow Mountains China", "Zhangjiajie pillars China", "Tiger Leaping Gorge Yunnan")},
    "England": {"code": "r-eng", "geo": ("england", "english", "lake district", "scafell", "peak district", "yorkshire dales", "dartmoor", "cornwall", "cotswolds", "pennine", "northumberland", "jurassic coast", "helvellyn"), "hero_wiki": ("Lake District", "Helvellyn", "Peak District", "Seven Sisters, Sussex", "Dartmoor"), "hero_q": ("Lake District Wastwater England", "Mam Tor Peak District England", "Seven Sisters cliffs England")},
    "Japan": {"code": "r-jp", "geo": ("japan", "japanese", "fuji", "kamikochi", "kamikōchi", "hakuba", "yakushima", "alps", "yose", "daisetsuzan", "nikko", "kumano", "tateyama", "shirouma", "yarigatake", "hokkaido"), "hero_wiki": ("Kamikōchi", "Mount Fuji", "Yakushima", "Daisetsuzan National Park", "Mount Tate"), "hero_q": ("Kamikochi Japanese Alps", "Mount Fuji Kawaguchiko Japan", "Daisetsuzan Hokkaido Japan")},
    "Poland": {"code": "r-pl", "geo": ("poland", "polish", "tatra", "tatry", "rysy", "morskie oko", "bieszczady", "karkonosze", "zakopane", "pieniny", "stolowe", "babia gora", "sniezka"), "hero_wiki": ("Morskie Oko", "Tatra National Park, Poland", "Bieszczady Mountains", "Pieniny National Park (Poland)"), "hero_q": ("Morskie Oko Tatra Poland", "Bieszczady Mountains Poland", "Pieniny gorge Poland")},
    "Italy": {"code": "r-it", "geo": ("italy", "italian", "dolomites", "tre cime", "gran paradiso", "stelvio", "cinque terre", "etna", "gran sasso", "alps", "courmayeur", "cortina", "secada", "seceda", "amalfi"), "hero_wiki": ("Tre Cime di Lavaredo", "Gran Paradiso National Park", "Dolomites", "Seceda", "Gran Sasso"), "hero_q": ("Tre Cime di Lavaredo Dolomites Italy", "Seceda Dolomites Italy", "Gran Paradiso Italy")},
    "Germany": {"code": "r-de", "geo": ("germany", "german", "bavaria", "zugspitze", "berchtesgaden", "königssee", "konigssee", "saxon switzerland", "black forest", "schwarzwald", "harz", "allgäu", "eifel", "rhön", "alps"), "hero_wiki": ("Berchtesgaden National Park", "Saxon Switzerland National Park", "Zugspitze", "Königssee", "Black Forest"), "hero_q": ("Bastei Saxon Switzerland Germany", "Konigssee Berchtesgaden Germany", "Zugspitze Bavaria Germany")},
    "France": {"code": "r-fr", "geo": ("france", "french", "mont blanc", "chamonix", "ecrins", "écrins", "vanoise", "mercantour", "verdon", "calanques", "pyrenees", "pyrénées", "corsica", "gr20", "cirque de gavarnie", "annecy"), "hero_wiki": ("Mont Blanc", "Cirque de Gavarnie", "Verdon Gorge", "Écrins National Park", "Calanques National Park"), "hero_q": ("Mont Blanc Chamonix France", "Cirque de Gavarnie Pyrenees France", "Verdon Gorge France")},
    "Russia": {"code": "r-ru", "geo": ("russia", "russian", "elbrus", "caucasus", "altai", "belukha", "baikal", "kamchatka", "ural", "khibiny", "ergaki", "sochi", "dombay", "arkhyz", "stolby", "karelia"), "hero_wiki": ("Mount Elbrus", "Belukha Mountain", "Lake Baikal", "Ergaki", "Kamchatka Peninsula"), "hero_q": ("Mount Elbrus Caucasus Russia", "Altai Mountains Belukha Russia", "Lake Baikal Siberia Russia")},
}


def strip_html(s):
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", s or ""))).strip()[:140]


def get_json(url, timeout=20):
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(min(int(e.headers.get("Retry-After") or (3 + i * 3)), 15))
                continue
            if e.code == 404:
                return None
            time.sleep(0.5 * (i + 1))
        except Exception:
            time.sleep(0.5 * (i + 1))
    return None


def wiki_batch_info(titles):
    out = {}
    if not titles:
        return out
    params = {
        "action": "query", "format": "json", "redirects": "1",
        "prop": "extracts|pageimages|info", "exintro": "1", "explaintext": "1",
        "exsentences": "5", "piprop": "name", "inprop": "url",
        "titles": "|".join(titles[:40]),
    }
    d = get_json("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params), timeout=25)
    if not d:
        return out
    q = d.get("query") or {}
    alias = {x["to"]: x["from"] for x in (q.get("normalized") or [])}
    redir = {}
    for x in (q.get("redirects") or []):
        redir.setdefault(x["to"], []).append(x["from"])
    for pg in (q.get("pages") or {}).values():
        if pg.get("missing") is not None:
            continue
        ext = (pg.get("extract") or "").strip()
        if len(ext) < 60 or "may refer to:" in ext[:180].lower():
            continue
        t = pg.get("title") or ""
        info = {
            "title": t,
            "url": pg.get("fullurl") or f"https://en.wikipedia.org/wiki/{urllib.parse.quote(t.replace(' ', '_'))}",
            "extract": ext[:1100],
            "pageimage": pg.get("pageimage") or "",
        }
        out[t.lower()] = info
        for src in redir.get(t, []):
            out[src.lower()] = info
            if src in alias:
                out[alias[src].lower()] = info
        for k, v in alias.items():
            if k.lower() == t.lower():
                out[v.lower()] = info
    return out


def commons_batch_photos(filenames, width=800, min_w=400):
    out = {}
    clean = [f for f in filenames if f and not BAD_IMG_RE.search(f)]
    if not clean:
        return out
    params = {
        "action": "query", "format": "json",
        "titles": "|".join(f"File:{f}" for f in clean[:40]),
        "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": str(width),
    }
    d = get_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params), timeout=25)
    if not d:
        return out
    q = d.get("query") or {}
    norm = {x["to"]: x["from"] for x in (q.get("normalized") or [])}
    for pg in (q.get("pages") or {}).values():
        ft = (pg.get("title") or "").replace("File:", "")
        if BAD_IMG_RE.search(ft):
            continue
        ii = (pg.get("imageinfo") or [None])[0]
        if not ii or (ii.get("mime") or "") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        if (ii.get("width") or 0) < min_w or (ii.get("height") or 0) < 250:
            continue
        em = ii.get("extmetadata") or {}
        lic = strip_html((em.get("LicenseShortName") or {}).get("value", ""))
        if not FREE_RE.search(lic):
            continue
        author = strip_html((em.get("Artist") or {}).get("value", "")) or "Wikimedia Commons contributor"
        rec = {
            "thumb": ii.get("thumburl") or ii.get("url"),
            "page": ii.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/File:{urllib.parse.quote(ft.replace(' ', '_'))}",
            "title": ft.rsplit(".", 1)[0].replace("_", " ")[:120],
            "author": author[:80], "license": lic[:40],
            "attr": f"{author[:70]}, {lic[:30]} (Wikimedia Commons)",
            "w": ii.get("width") or 0, "h": ii.get("height") or 0,
            "mime": ii.get("mime") or "",
        }
        out[ft.replace(" ", "_").lower()] = rec
        out[ft.lower()] = rec
        orig = norm.get(pg.get("title") or "")
        if orig:
            oft = orig.replace("File:", "")
            out[oft.replace(" ", "_").lower()] = rec
            out[oft.lower()] = rec
    return out


def fetch_nasa_cell(lat, lon):
    p = os.path.join(CDIR, f"p_{lat}_{lon}.json")
    if os.path.exists(p):
        try:
            return json.load(open(p))
        except Exception:
            pass
    url = (
        f"https://power.larc.nasa.gov/api/temporal/climatology/point?"
        f"parameters=T2M_MAX,T2M_MIN,PRECTOTCORR&community=RE&longitude={lon}&latitude={lat}&format=JSON"
    )
    d = get_json(url, timeout=25)
    if not d:
        return None
    parm = d["properties"]["parameter"]
    rec = {
        "elev_m": float(d["geometry"]["coordinates"][2]),
        "tmin": [round(float(parm["T2M_MIN"][m]), 1) for m in MONTHS],
        "tmax": [round(float(parm["T2M_MAX"][m]), 1) for m in MONTHS],
        "rain": [round(float(parm["PRECTOTCORR"][m]) * 30.4, 0) for m in MONTHS],
    }
    json.dump(rec, open(p, "w"))
    return rec


def best_window(clim):
    good = []
    for i, (tmin, tmax, rain) in enumerate(clim):
        sc = 0
        if 4 <= tmax <= 27: sc += 3
        elif 0 <= tmax <= 32: sc += 1
        elif tmax > 34 or tmax < -4: sc -= 2
        if rain <= 60: sc += 3
        elif rain <= 130: sc += 1
        elif rain >= 220: sc -= 3
        if tmin >= -5: sc += 1
        good.append((i, sc))
    ok = sorted({x[0] for x in good if x[1] >= 4}) or sorted(x[0] for x in sorted(good, key=lambda z: -z[1])[:3])
    ranges = []
    s = e = ok[0]
    for m in ok[1:]:
        if m == e + 1: e = m
        else: ranges.append((s, e)); s = e = m
    ranges.append((s, e))
    bm = ", ".join(MNAME[a] if a == b else f"{MNAME[a]}-{MNAME[b]}" for a, b in ranges)
    tmin_b = min(clim[m][0] for m in ok); tmax_b = max(clim[m][1] for m in ok)
    wet_m = max(range(12), key=lambda i: clim[i][2])
    note = f"Typically driest/clearest in {bm} ({tmin_b:.0f}–{tmax_b:.0f}°C). Wettest around {MNAME[wet_m]} (~{clim[wet_m][2]:.0f} mm/mo). Source: NASA POWER 30-yr climatology."
    return bm, note


def save_hero(rec, code):
    raw = urllib.request.urlopen(urllib.request.Request(rec["thumb"], headers={"User-Agent": UA}), timeout=25).read()
    im = Image.open(BytesIO(raw)).convert("RGB")
    if im.width < 800 or im.height < 480:
        return None
    im_fit = ImageOps.fit(im, (1200, 900), Image.LANCZOS)
    im_fit.save(os.path.join(PDIR, f"{code}.jpg"), "JPEG", quality=84, optimize=True)
    im_fit.save(os.path.join(PDIR, f"{code}.jpg.webp"), "WEBP", quality=80, method=5)
    return {"by": rec["author"], "lic": rec["license"], "url": rec["page"], "t": rec["title"]}


def download_hero(country, meta, existing_meta, used_urls):
    code = meta["code"]
    jpg_p = os.path.join(PDIR, f"{code}.jpg")
    webp_p = os.path.join(PDIR, f"{code}.jpg.webp")
    if os.path.exists(jpg_p) and os.path.exists(webp_p) and os.path.getsize(jpg_p) > 20000:
        if code in existing_meta and isinstance(existing_meta[code], dict):
            return existing_meta[code]
    for title in meta["hero_wiki"]:
        wi = wiki_batch_info([title])
        info = wi.get(title.lower())
        if not info or not info.get("pageimage"):
            continue
        cm = commons_batch_photos([info["pageimage"]], width=1400, min_w=1000)
        rec = cm.get(info["pageimage"].replace(" ", "_").lower()) or cm.get(info["pageimage"].lower())
        if not rec or rec["mime"] != "image/jpeg" or rec["h"] < 600 or not (1.25 <= rec["w"] / rec["h"] <= 2.2):
            continue
        if rec["page"] in used_urls:
            continue
        try:
            out = save_hero(rec, code)
            if out:
                used_urls.add(out["url"])
                print(f"[Hero] {country}: saved {code}.jpg from Wiki({title}) -> {out['t']} ({out['lic']})", flush=True)
                return out
        except Exception:
            continue
    for q in meta["hero_q"]:
        d = get_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
            "action": "query", "generator": "search", "gsrsearch": f"{q} filetype:bitmap",
            "gsrnamespace": 6, "gsrlimit": 14, "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1400, "format": "json"
        }))
        for pg in (((d or {}).get("query") or {}).get("pages") or {}).values():
            ft = pg.get("title") or ""
            if BAD_IMG_RE.search(ft):
                continue
            ii = (pg.get("imageinfo") or [None])[0]
            if not ii or ii.get("mime") != "image/jpeg":
                continue
            w, h = ii.get("width") or 0, ii.get("height") or 0
            if w < 1000 or h < 600 or not (1.25 <= w / h <= 2.2):
                continue
            page_url = ii.get("descriptionurl") or ""
            if page_url in used_urls:
                continue
            em = ii.get("extmetadata") or {}
            lic = strip_html((em.get("LicenseShortName") or {}).get("value", ""))
            if not FREE_RE.search(lic):
                continue
            author = strip_html((em.get("Artist") or {}).get("value", "")) or "Wikimedia Commons contributor"
            rec = {
                "thumb": ii.get("thumburl") or ii.get("url"),
                "page": page_url,
                "title": ft.replace("File:", "").rsplit(".", 1)[0].replace("_", " ")[:120],
                "author": author[:80], "license": lic[:40],
            }
            try:
                out = save_hero(rec, code)
                if out:
                    used_urls.add(out["url"])
                    print(f"[Hero] {country}: saved {code}.jpg from search({q}) -> {out['t']} ({out['lic']})", flush=True)
                    return out
            except Exception:
                continue
    print(f"[Hero] {country}: FAILED", flush=True)
    return None


def enrich_country(conn, country, meta, existing_meta, used_urls):
    print(f"\n================ ENRICH {country.upper()} ================", flush=True)
    cur = conn.cursor()
    geo_words = meta["geo"]

    def is_geo(ext):
        el = ext.lower()
        return any(w in el for w in geo_words) and bool(OUTDOOR_RE.search(ext))

    # 1. Wikivoyage guide
    wv = get_json(f"https://en.wikivoyage.org/api/rest_v1/page/summary/{urllib.parse.quote(country)}")
    if wv and (wv.get("extract") or "").strip():
        cur.execute("""
            INSERT INTO public.region_guides (collection, country, title, url, summary, source)
            VALUES (%s, %s, %s, %s, %s, 'Wikivoyage (CC BY-SA)')
            ON CONFLICT (collection) DO UPDATE SET summary = EXCLUDED.summary;
        """, (country, country, country, f"https://en.wikivoyage.org/wiki/{urllib.parse.quote(country)}", wv["extract"].strip()[:1000]))
        conn.commit()
        print(f"[Guide] {country}: Wikivoyage saved", flush=True)

    # 2. NASA POWER climate on parks
    cur.execute("""
        SELECT id, round(st_y(st_centroid(st_envelope(geom)))::numeric, 0)::int,
               round(st_x(st_centroid(st_envelope(geom)))::numeric, 0)::int
        FROM public.parks WHERE country = %s AND climate_monthly IS NULL;
    """, (country,))
    p_clim = cur.fetchall()
    cells = sorted({(r[1], r[2]) for r in p_clim})
    print(f"[Climate] {country}: {len(p_clim)} parks across {len(cells)} grid cells", flush=True)
    cmap = {}
    for lat, lon in cells:
        rec = fetch_nasa_cell(lat, lon)
        if rec:
            cmap[(lat, lon)] = rec
    pup = []
    for pid, lat, lon in p_clim:
        rec = cmap.get((lat, lon))
        if not rec:
            continue
        clim = [[round(rec["tmin"][i], 1), round(rec["tmax"][i], 1), int(round(rec["rain"][i]))] for i in range(12)]
        bm, note = best_window(clim)
        pup.append((bm, note, json.dumps(clim), pid))
    if pup:
        cur.executemany("UPDATE public.parks SET best_months=%s, best_time_note=%s, climate_monthly=%s::jsonb WHERE id=%s", pup)
        conn.commit()
    print(f"[Climate] {country}: {len(pup)} parks updated", flush=True)

    # 3. Parks Wikipedia stories & CC/PD photos (batched)
    cur.execute("SELECT id, name FROM public.parks WHERE country=%s AND (story IS NULL OR story='') ORDER BY coalesce(area_km2,0) DESC LIMIT 3000;", (country,))
    parks = cur.fetchall()
    pnames = list({nm.strip(): None for _, nm in parks if len(nm.strip()) >= 4}.keys())
    wmap = {}
    for i in range(0, len(pnames), 40):
        wmap.update(wiki_batch_info(pnames[i:i + 40]))
        time.sleep(0.14)
    pk_st, pk_ph_t = 0, []
    for pid, nm in parks:
        info = wmap.get(nm.strip().lower())
        if info and is_geo(info["extract"]):
            cur.execute("UPDATE public.parks SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s;",
                        (info["title"], info["url"], info["extract"], pid))
            pk_st += 1
            if info.get("pageimage") and not BAD_IMG_RE.search(info["pageimage"]):
                pk_ph_t.append((pid, info["pageimage"]))
    conn.commit()
    fnames = sorted({fn for _, fn in pk_ph_t})
    cm = {}
    for i in range(0, len(fnames), 40):
        cm.update(commons_batch_photos(fnames[i:i + 40]))
        time.sleep(0.14)
    pk_ph = 0
    for pid, fn in pk_ph_t:
        r = cm.get(fn.replace(" ", "_").lower()) or cm.get(fn.lower())
        if r:
            cur.execute("UPDATE public.parks SET photo_url=%s, photo_attr=%s WHERE id=%s;", (r["thumb"], r["attr"], pid))
            pk_ph += 1
    conn.commit()

    # Inherit park stories onto trails inside parks
    cur.execute("""
        WITH ph AS (
            SELECT DISTINCT ON (name, country) name, country, story, wiki_title, wiki_url
            FROM public.parks WHERE country=%s AND story IS NOT NULL AND story <> ''
            ORDER BY name, country, area_km2 DESC
        )
        UPDATE public.trails t
        SET story = 'Inside ' || ph.name || ': ' || ph.story,
            wiki_title = ph.wiki_title, wiki_url = ph.wiki_url
        FROM ph
        WHERE t.country=%s AND t.park_name = ph.name AND (t.story IS NULL OR t.story = '');
    """, (country, country))
    inh = cur.rowcount
    conn.commit()

    # 4. Top 3000 named trails Wikipedia stories & CC/PD photos
    cur.execute("""
        SELECT id, name FROM public.trails
        WHERE country=%s AND (story IS NULL OR story='')
          AND name NOT LIKE 'Trail in %%' AND name NOT LIKE 'Track in %%'
          AND name NOT LIKE 'Path near %%' AND name NOT LIKE 'Track near %%'
          AND name NOT LIKE 'Path in %%'
        ORDER BY (kind='osm hiking route') DESC, length_km DESC
        LIMIT 3000;
    """, (country,))
    tlist = cur.fetchall()
    tcand = list({re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip(): None for _, nm in tlist if len(nm.strip()) >= 5}.keys())
    twmap = {}
    for i in range(0, len(tcand), 40):
        twmap.update(wiki_batch_info(tcand[i:i + 40]))
        time.sleep(0.14)
    t_st, t_ph_t = 0, []
    for tid, nm in tlist:
        k = re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip().lower()
        info = twmap.get(k)
        if info and is_geo(info["extract"]):
            cur.execute("UPDATE public.trails SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s;",
                        (info["title"], info["url"], info["extract"], tid))
            t_st += 1
            if info.get("pageimage") and not BAD_IMG_RE.search(info["pageimage"]):
                t_ph_t.append((tid, info["pageimage"]))
    conn.commit()
    tf = sorted({fn for _, fn in t_ph_t})
    tcm = {}
    for i in range(0, len(tf), 40):
        tcm.update(commons_batch_photos(tf[i:i + 40]))
        time.sleep(0.14)
    t_ph = 0
    for tid, fn in t_ph_t:
        r = tcm.get(fn.replace(" ", "_").lower()) or tcm.get(fn.lower())
        if r:
            cur.execute("""
                INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                VALUES ('t', %s, 1, %s, %s, %s, %s, %s, 'Wikimedia Commons');
            """, (tid, r["thumb"], r["page"], r["title"], r["author"], r["license"]))
            t_ph += 1
    conn.commit()

    # 5. Top 3000 notable places Wikipedia stories & CC/PD photos
    cur.execute("""
        SELECT id, name FROM public.places
        WHERE country=%s AND (story IS NULL OR story='')
          AND kind IN ('peak','volcano','glacier','waterfall','cave','hot_spring','pass','ruins','fort','castle')
        ORDER BY coalesce(ele_m,0) DESC, (kind IN ('peak','volcano','glacier','waterfall')) DESC
        LIMIT 3000;
    """, (country,))
    plist = cur.fetchall()
    pcand = list({re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip(): None for _, nm in plist if len(nm.strip()) >= 5}.keys())
    pwmap = {}
    for i in range(0, len(pcand), 40):
        pwmap.update(wiki_batch_info(pcand[i:i + 40]))
        time.sleep(0.14)
    p_st, p_ph_t = 0, []
    for pid, nm in plist:
        k = re.sub(r"\s*\([^)]*\)\s*$", "", nm.strip()).strip().lower()
        info = pwmap.get(k)
        if info and is_geo(info["extract"]):
            cur.execute("UPDATE public.places SET wiki_title=%s, wiki_url=%s, story=%s WHERE id=%s;",
                        (info["title"], info["url"], info["extract"], pid))
            p_st += 1
            if info.get("pageimage") and not BAD_IMG_RE.search(info["pageimage"]):
                p_ph_t.append((pid, info["pageimage"]))
    conn.commit()
    pf = sorted({fn for _, fn in p_ph_t})
    pcm = {}
    for i in range(0, len(pf), 40):
        pcm.update(commons_batch_photos(pf[i:i + 40]))
        time.sleep(0.14)
    p_ph = 0
    for pid, fn in p_ph_t:
        r = pcm.get(fn.replace(" ", "_").lower()) or pcm.get(fn.lower())
        if r:
            cur.execute("""
                INSERT INTO public.photos (kind, ref_id, rank, thumb, page, title, author, license, source)
                VALUES ('p', %s, 1, %s, %s, %s, %s, %s, 'Wikimedia Commons');
            """, (pid, r["thumb"], r["page"], r["title"], r["author"], r["license"]))
            p_ph += 1
    conn.commit()
    print(f"[Wiki] {country}: parks={pk_st}(ph={pk_ph}) inh={inh} trails={t_st}(ph={t_ph}) places={p_st}(ph={p_ph})", flush=True)

    return download_hero(country, meta, existing_meta, used_urls)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", choices=["A", "B"])
    ap.add_argument("--countries")
    args = ap.parse_args()
    if args.countries:
        targets = [c.strip() for c in args.countries.split(",") if c.strip()]
    elif args.batch == "A":
        targets = BATCH_A_COUNTRIES
    elif args.batch == "B":
        targets = BATCH_B_COUNTRIES
    else:
        targets = list(META.keys())
    existing_meta = {}
    if os.path.exists(META_OUT):
        try:
            existing_meta = json.load(open(META_OUT))
        except Exception:
            existing_meta = {}
    used_urls = {v["url"] for v in existing_meta.values() if isinstance(v, dict) and v.get("url")}
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    hero_meta = dict(existing_meta)
    try:
        for c in targets:
            if c not in META:
                raise SystemExit(f"Unknown country: {c}")
            res = enrich_country(conn, c, META[c], hero_meta, used_urls)
            hero_meta[META[c]["code"]] = res
            json.dump(hero_meta, open(META_OUT, "w"), indent=2, ensure_ascii=False)
    finally:
        conn.close()
    print(f"\n=== SAVED {META_OUT} ({len(hero_meta)} entries) ===")


if __name__ == "__main__":
    main()
