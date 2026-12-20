#!/usr/bin/env python3
"""
Global All-Life Wildlife Ingestion Pipeline for BKAS Wildlife.
Fetches & ingests ALL living beings worldwide (Animals, Bats, Birds, Fish,
Reptiles, Amphibians, Insects, Arachnids, Mollusks, Crustaceans,
Invertebrates, Fungi, Flora, Microbes & Algae) from bulk open datasets:
  - iNaturalist Taxonomy DwC-A (Cloudflare)
  - Official IUCN Red List DwC-A (GBIF)
  - iNaturalist AWS S3 Open Data (taxa, observers, observations, photos)

Uses max-parallel HTTP Range streams, 8-worker fork-COW pigz streaming scans,
atomic status.json telemetry (for 60s monitoring), CSV COPY bulk loading into
PostgreSQL, strict CC/PD licence enforcement (public.wl_free), trigram/BTREE
indexing, and 64-thread local WebP caching.

Stages (idempotent & resumable):
  --stage download | process | load | webp | all
"""
import argparse
import csv
import gc
import gzip
import io
import json
import math
import multiprocessing as mp
import os
import pickle
import random
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from io import BytesIO

import psycopg2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data", "wildlife_global")
PROC_DIR = os.path.join(DATA_DIR, "processed")
IMG_DIR = os.path.join(HERE, "web", "wildlife", "img")
STATUS_PATH = os.path.join(DATA_DIR, "status.json")
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(PROC_DIR, exist_ok=True)
os.makedirs(IMG_DIR, exist_ok=True)

PW = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]
UA = "BroKnowsATrail/1.0 (https://trails.broknowsaspot.online; open-data-wildlife-global)"

SOURCES = [
    ("inaturalist-taxonomy.dwca.zip", "https://www.inaturalist.org/taxa/inaturalist-taxonomy.dwca.zip", 8),
    ("iucn-latest.zip", "https://hosted-datasets.gbif.org/datasets/iucn/iucn-latest.zip", 4),
    ("taxa.csv.gz", "https://inaturalist-open-data.s3.amazonaws.com/taxa.csv.gz", 8),
    ("observers.csv.gz", "https://inaturalist-open-data.s3.amazonaws.com/observers.csv.gz", 4),
    ("observations.csv.gz", "https://inaturalist-open-data.s3.amazonaws.com/observations.csv.gz", None),
    ("photos.csv.gz", "https://inaturalist-open-data.s3.amazonaws.com/photos.csv.gz", None),
]

IUCN_RANK = {"CR": 0, "EN": 1, "VU": 2, "NT": 3}
IUCN_NAME_MAP = {
    "CR": "CR", "CRITICALLY ENDANGERED": "CR", "CRITICALLY_ENDANGERED": "CR",
    "EN": "EN", "ENDANGERED": "EN",
    "VU": "VU", "VULNERABLE": "VU",
    "NT": "NT", "NEAR THREATENED": "NT", "NEAR_THREATENED": "NT", "LR/NT": "NT",
    "EX": "EX", "EXTINCT": "EX",
    "EW": "EW", "EXTINCT IN THE WILD": "EW", "EXTINCT_IN_THE_WILD": "EW",
    "LC": "LC", "LEAST CONCERN": "LC", "LEAST_CONCERN": "LC", "LR/LC": "LC",
    "DD": "DD", "DATA DEFICIENT": "DD", "DATA_DEFICIENT": "DD",
}

FISH_CLASSES = {
    "Actinopterygii", "Elasmobranchii", "Holocephali", "Sarcopterygii",
    "Myxini", "Petromyzonti", "Cephalaspidomorphi", "Chondrichthyes",
    "Coelacanthi", "Dipneusti", "Teleostei", "Cladistia", "Actinistia",
    "Leptocardii", "Hyperoartia", "Hyperotreti", "Osteichthyes",
}
INSECT_CLASSES = {"Insecta", "Entognatha", "Collembola", "Diplura", "Protura"}
CRUST_CLASSES = {
    "Malacostraca", "Maxillopoda", "Branchiopoda", "Ostracoda", "Thecostraca",
    "Hexanauplia", "Copepoda", "Cirripedia", "Remipedia", "Cephalocarida",
    "Ichthyostraca", "Pentastomida", "Tantulocarida",
}

FREE_LICENSE_SCORES = {
    "cc0": 6,
    "pd": 6,
    "cc-by": 5,
    "cc-by-sa": 4,
    "cc-by-nc": 3,
    "cc-by-nc-sa": 2,
    "cc-by-nd": 1,
    "cc-by-nc-nd": 0,
}

# Preserve ALL 21 existing Asian regions verbatim + ~55 global regions + 3 oceanic/polar marine realms
# (slug, name, country_or_region, subtitle, [swlng, swlat, nelng, nelat], is_marine_fallback)
GLOBAL_REGIONS = [
    # --- Existing 21 Asian regions (DO NOT rename slugs) ---
    ("western-ghats-south", "Western Ghats South", "India", "Kerala, Kodagu, Nilgiris & Wayanad shola rainforests", [75.0, 8.2, 77.6, 13.0], False),
    ("western-ghats-north", "Sahyadris & Malnad", "India", "Maharashtra, Goa & North Karnataka escarpments", [72.8, 13.0, 76.2, 20.5], False),
    ("central-india", "Central India Tiger Belt", "India", "Satpura, Kanha, Tadoba, Pench & Bandhavgarh sal forests", [76.5, 19.5, 83.0, 24.8], False),
    ("western-himalayas", "Western Himalayas", "India", "Himachal, Uttarakhand, Kashmir & Ladakh alpine zone", [73.5, 29.0, 81.0, 35.8], False),
    ("eastern-himalayas", "Eastern Himalayas", "India", "Darjeeling, Sikkim, Singalila & cloud forests", [87.8, 26.5, 89.2, 28.2], False),
    ("northeast-india", "Northeast India", "India", "Kaziranga, Manas, Meghalaya, Arunachal & Indo-Burma hills", [90.0, 22.0, 97.4, 29.3], False),
    ("thar-gir-aravalli", "Thar, Aravalli & Gir", "India", "Rajasthan & Gujarat dry scrub, desert & Asiatic lion range", [68.5, 20.5, 77.5, 28.5], False),
    ("eastern-ghats-sundarbans", "Eastern Ghats & Sundarbans", "India", "Odisha, Andhra hills & Bengal mangrove delta", [78.5, 14.0, 89.2, 22.8], False),
    ("andaman-nicobar", "Andaman & Nicobar Islands", "India", "Isolated island rainforests, mangroves & coastal endemics", [92.1, 6.7, 94.3, 13.8], False),
    ("gangetic-plains-terai", "Gangetic Plains & Terai", "India", "Dudhwa, Valmiki, Chambal, Bharatpur wetlands & alluvial grasslands", [77.5, 24.8, 88.5, 29.0], False),
    ("deccan-coromandel", "Deccan & Coromandel", "India", "Deccan scrublands, Nallamala hills, Daroji & Coromandel coast", [76.2, 8.2, 80.5, 19.5], False),
    ("nepal", "Nepal Himalaya & Terai", "Nepal", "Chitwan alluvial grasslands to Sagarmatha high alpine", [80.1, 26.4, 88.2, 30.4], False),
    ("sri-lanka", "Sri Lanka", "Sri Lanka", "Yala dry zone, Sinharaja rainforest & central highlands", [79.5, 5.9, 81.9, 9.9], False),
    ("bhutan", "Bhutan", "Bhutan", "Royal Manas subtropical valleys to Jigme Dorji peaks", [88.7, 26.7, 92.1, 28.3], False),
    ("thailand", "Northern Thailand & WFC", "Thailand", "Doi Inthanon, Khao Yai & Western Forest Complex", [97.4, 14.0, 102.0, 20.5], False),
    ("southern-thailand", "Southern Thailand & Peninsula", "Thailand", "Khao Sok, Kaeng Krachan, Sundaic rainforest & Andaman coral reefs", [98.0, 5.6, 102.2, 14.0], False),
    ("cambodia", "Cambodia", "Cambodia", "Cardamom rainforests & Eastern Plains sanctuaries", [102.4, 10.5, 107.6, 14.7], False),
    ("vietnam", "Vietnam Highlands", "Vietnam", "Hoang Lien Son, Phong Nha karst & Cat Tien jungle", [102.2, 11.2, 109.5, 23.4], False),
    ("laos", "Laos Annamite Range", "Laos", "Nam Et-Phou Louey & Mekong mountain forests", [100.1, 14.0, 107.6, 22.5], False),
    ("mongolia-altai-gobi", "Mongolia — Altai & Gobi", "Mongolia", "Altai Tavan Bogd glaciers, Gobi Gurvansaikhan canyons & desert steppe", [87.7, 41.5, 106.5, 49.5], False),
    ("mongolia-steppe-taiga", "Mongolia — Khövsgöl, Khentii & Steppe", "Mongolia", "Lake Khövsgöl taiga, Hustai, Gorkhi-Terelj, Orkhon Valley & Eastern Steppe", [97.5, 46.5, 119.9, 52.2], False),

    # --- Rest of Asia ---
    ("pakistan-karakoram", "Pakistan & Karakoram", "Pakistan", "K2, Deosai plateau, Hingol & Indus valley reserves", [60.8, 23.6, 77.8, 37.1], False),
    ("central-asia-pamir", "Central Asia & Tien Shan", "Kazakhstan", "Pamir, Tien Shan, Kazakh steppe & Kyrgyz alpine lakes", [46.5, 35.5, 87.3, 55.4], False),
    ("china-east-south", "East & South China", "China", "Yunnan mountains, Sichuan panda reserves, Qinling & coastal wetlands", [97.5, 18.0, 124.5, 42.0], False),
    ("tibet-qinghai", "Tibetan Plateau & Qinghai", "China", "High-altitude steppe, Yarlung Tsangpo & Changtang", [78.0, 27.5, 103.5, 39.8], False),
    ("japan-korea", "Japan & Korea", "Japan", "Hokkaido taiga, Honshu Alps, Ryukyu islands & DMZ wetlands", [124.5, 24.0, 146.5, 45.8], False),
    ("taiwan-islands", "Taiwan", "Taiwan", "Yushan alpine ridges, Taroko gorges & endemic cloud forests", [119.8, 21.8, 122.2, 25.4], False),
    ("malaysia-borneo", "Malaysia & Borneo", "Malaysia", "Taman Negara, Kinabalu, Danum Valley & Sundaland reefs", [99.5, -4.0, 119.5, 7.6], False),
    ("philippines", "Philippines Archipelago", "Philippines", "Palawan, Luzon cordilleras, Tubbataha reefs & island endemics", [116.8, 4.5, 127.0, 21.2], False),
    ("indonesia-wallacea", "Indonesia, Sumatra & Wallacea", "Indonesia", "Leuser, Komodo, Sulawesi, Raja Ampat & Coral Triangle", [94.8, -11.2, 141.0, 6.2], False),
    ("middle-east-arabia", "Middle East & Arabian Peninsula", "Middle East", "Levant, Zagros, Arabian deserts, Socotra & Red Sea reefs", [34.0, 12.0, 60.5, 38.0], False),
    ("siberia-russia-east", "Siberia & Russian Far East", "Russia", "Baikal, Kamchatka volcanoes, Amur taiga & Arctic tundra", [60.0, 42.0, 179.9, 77.8], False),
    ("russia-west-ural", "European Russia & Urals", "Russia", "Karelia forests, Caucasus borderlands, Volga delta & Ural peaks", [28.0, 45.0, 60.5, 71.0], False),

    # --- Africa & Indian Ocean Islands ---
    ("kenya-tanzania", "Kenya & Tanzania Savanna", "Tanzania", "Serengeti, Masai Mara, Ngorongoro, Tsavo & Kilimanjaro", [29.3, -11.8, 42.0, 5.2], False),
    ("south-africa-lesotho", "South Africa & Cape Floral", "South Africa", "Kruger, Fynbos, Drakensberg, Lesotho & Karoo", [16.3, -35.0, 33.0, -22.0], False),
    ("namibia-botswana", "Namibia, Botswana & Kalahari", "Namibia", "Etosha, Namib desert, Okavango Delta & Skeleton Coast", [11.5, -29.0, 29.5, -17.0], False),
    ("ethiopia-horn", "Ethiopia & Horn of Africa", "Ethiopia", "Simien & Bale highlands, Rift Valley lakes & Danakil", [32.9, 2.5, 51.5, 15.0], False),
    ("uganda-rwanda", "Albertine Rift (Uganda & Rwanda)", "Uganda", "Bwindi, Volcanoes, Kibale, Queen Elizabeth & Virungas", [28.8, -3.0, 35.1, 4.3], False),
    ("malawi-zambia-zim", "Malawi, Zambia & Zimbabwe", "Malawi", "Lake Malawi cichlids, Luangwa, Victoria Falls & Nyika", [21.9, -22.5, 36.2, -8.2], False),
    ("congo-central-africa", "Congo Basin Rainforest", "Central Africa", "Tropical lowland rainforests, Gabon coast & forest elephants", [8.4, -13.5, 31.3, 6.5], False),
    ("west-africa", "West Africa & Guinea Forests", "West Africa", "Sahel savannas, Upper Guinea rainforest & Bijagos coast", [-17.6, 4.2, 16.0, 20.0], False),
    ("morocco-north-africa", "Morocco & Maghreb", "Morocco", "Atlas Mountains, Mediterranean coast & Sahara edge", [-17.2, 20.5, 12.0, 37.5], False),
    ("sahara-nile", "Sahara & Nile Valley", "North Africa", "Eastern Sahara, Nile delta, Red Sea coast & desert oases", [12.0, 15.0, 36.9, 32.5], False),
    ("madagascar", "Madagascar", "Madagascar", "Lemur rainforests, spiny deserts, baobabs & island endemics", [43.1, -25.8, 50.6, -11.8], False),
    ("mauritius-seychelles", "Indian Ocean Islands", "Mauritius", "Mauritius, Seychelles, Réunion & coral atoll endemics", [45.0, -21.5, 64.0, -3.5], False),
    ("cape-verde", "Macaronesia & Cape Verde", "Cape Verde", "Volcanic islands, Canary & Cape Verde pelagic seabirds", [-25.5, 14.5, -13.0, 33.5], False),

    # --- Europe & Caucasus ---
    ("alps-switzerland-austria", "Alps (Switzerland & Austria)", "Switzerland", "Swiss Alps, Tyrol, Hohe Tauern & glacial valleys", [5.9, 45.8, 17.2, 49.1], False),
    ("balkans-slovenia-croatia", "Balkans, Adriatic & Dinarics", "Croatia", "Triglav, Plitvice, Adriatic karst & Dinaric forests", [13.3, 40.8, 22.8, 46.9], False),
    ("romania-carpathians", "Carpathians & Romania", "Romania", "Transylvanian mountains, Danube delta & old-growth forests", [20.2, 43.6, 29.8, 48.3], False),
    ("greece-aegean", "Greece & Aegean", "Greece", "Pindus peaks, Olympus, Crete & Mediterranean marine caves", [19.3, 34.7, 29.7, 41.8], False),
    ("iberia-portugal", "Iberia & Portugal", "Portugal", "Atlantic coast, Pyrenees, Peneda-Gerês & cork oak dehesas", [-9.6, 35.9, 3.4, 43.8], False),
    ("uk-scotland-ireland", "Scotland, Britain & Ireland", "Scotland", "Highlands, Cairngorms, Hebrides & Atlantic kelp forests", [-10.6, 49.8, 2.1, 61.0], False),
    ("iceland-greenland", "Iceland & Greenland", "Iceland", "Arctic fjords, glaciers, geothermal valleys & seabird cliffs", [-73.5, 59.5, -13.0, 83.7], False),
    ("caucasus-georgia", "Caucasus & Georgia", "Georgia", "Greater & Lesser Caucasus, Colchic rainforest & Black Sea", [39.9, 38.4, 50.5, 43.6], False),
    ("scandinavia-nordics", "Scandinavia & Nordic Boreal", "Scandinavia", "Norwegian fjords, boreal taiga, Lapland & Baltic coast", [4.5, 54.5, 31.6, 71.3], False),
    ("western-central-europe", "Western & Central Europe", "Europe", "France, Germany, Benelux, Italy, Poland & temperate woodlands", [-5.2, 36.5, 24.5, 55.2], False),

    # --- North America ---
    ("us-west-pacific", "US West & Pacific Coast", "United States", "Cascades, Sierra Nevada, Yosemite, Redwoods & Mojave", [-125.0, 32.5, -114.0, 49.0], False),
    ("us-rockies-southwest", "US Rockies & Southwest", "United States", "Yellowstone, Glacier, Grand Canyon, Utah & Sonoran desert", [-115.0, 31.0, -102.0, 49.0], False),
    ("us-east-appalachians", "US East & Appalachians", "United States", "Great Smoky Mountains, Everglades, Adirondacks & Atlantic coast", [-90.0, 24.4, -66.8, 47.5], False),
    ("us-plains-midwest", "US Great Plains & Midwest", "United States", "Prairies, Great Lakes, Ozarks & Texas Hill Country", [-104.5, 25.8, -82.0, 49.0], False),
    ("alaska-yukon", "Alaska & Yukon", "United States", "Denali, Kenai Fjords, Tongass rainforest & Bering Sea", [-179.0, 51.0, -124.0, 71.6], False),
    ("canada-west-rockies", "Western Canada & Rockies", "Canada", "Banff, Jasper, BC temperate rainforest & Haida Gwaii", [-139.0, 48.2, -102.0, 62.0], False),
    ("canada-east-arctic", "Eastern Canada & Arctic", "Canada", "Algonquin, Laurentians, Maritimes, Hudson Bay & Nunavut", [-102.0, 41.6, -52.5, 83.2], False),
    ("mexico", "Mexico & Baja California", "Mexico", "Baja reefs, Sierra Madre, Yucatan cenotes & Lacandon jungle", [-118.4, 14.5, -86.6, 32.7], False),

    # --- Central America & Caribbean ---
    ("costa-rica-panama", "Costa Rica & Panama", "Costa Rica", "Monteverde cloud forest, Corcovado, Darien & dual oceans", [-86.0, 7.1, -77.1, 11.3], False),
    ("mesoamerica-north", "Guatemala, Belize & Honduras", "Guatemala", "Tikal, Belize Barrier Reef, cloud forests & Mosquitia", [-92.3, 10.7, -83.1, 18.5], False),
    ("caribbean-islands", "Caribbean & Greater Antilles", "Cuba", "Cuba, Jamaica, Hispaniola, Puerto Rico & reef ecosystems", [-85.2, 10.0, -59.4, 27.3], False),

    # --- South America ---
    ("amazon-basin", "Amazon Basin", "Brazil", "World's largest tropical rainforest, flooded várzea & rivers", [-74.0, -14.0, -49.0, 5.5], False),
    ("brazil-atlantic-cerrado", "Brazil Atlantic Forest, Cerrado & Pantanal", "Brazil", "Iguazu, Chapada Diamantina, Pantanal wetlands & coastal forest", [-59.0, -33.8, -34.6, -1.0], False),
    ("andes-north-colombia", "Northern Andes (Colombia & Venezuela)", "Colombia", "Páramos, Sierra Nevada, Tepuis & Chocó cloud forests", [-79.2, -4.3, -59.7, 12.6], False),
    ("andes-central-peru-bolivia", "Central Andes (Peru, Ecuador & Bolivia)", "Peru", "Manu, Yasuní, Altiplano, Salar de Uyuni & Lake Titicaca", [-81.5, -22.9, -57.4, 1.5], False),
    ("galapagos", "Galápagos Islands", "Ecuador", "Volcanic archipelago of endemic iguanas, tortoises & marine life", [-92.2, -1.7, -89.0, 1.8], False),
    ("patagonia-chile-argentina", "Patagonia, Pampas & Southern Andes", "Argentina", "Torres del Paine, Los Glaciares, Atacama, Iberá & Valdivia", [-75.8, -56.0, -53.0, -17.5], False),
    ("guianas-suriname", "Guianas & Suriname", "Suriname", "Guyana Shield rainforest, Kaieteur Falls & untouched rivers", [-61.5, 1.1, -51.5, 8.6], False),

    # --- Oceania (Australia, New Zealand & Pacific) ---
    ("australia-east-gbr", "Australia — East Coast & Great Barrier Reef", "Australia", "Daintree, GBR coral reefs, Blue Mountains & Fraser Island", [141.0, -38.0, 154.0, -9.5], False),
    ("australia-outback-west", "Australia — Outback, Kimberley & WA", "Australia", "Ningaloo Reef, Kakadu, Uluru, Kimberley & SW hotspot", [112.5, -35.5, 141.0, -10.5], False),
    ("australia-tasmania", "Tasmania & Bass Strait", "Australia", "Temperate wilderness, Gondwanan rainforest & kelp reefs", [143.5, -43.9, 148.6, -39.5], False),
    ("new-zealand", "New Zealand (Aotearoa)", "New Zealand", "Fiordland, Tongariro, Stewart Island & endemic kiwi forests", [166.0, -47.5, 178.9, -34.0], False),
    ("hawaii-pacific-islands", "Pacific Islands & Hawaii", "Oceania", "Papua New Guinea, Fiji, Hawaii, Samoa & Polynesia reefs", [141.0, -25.0, -150.0, 23.0], False),

    # --- Oceanic & Polar Marine Realms (fallback when outside land regions) ---
    ("antarctica-southern-ocean", "Antarctica & Southern Ocean", "Antarctica", "Penguins, whales, krill ecosystems & circumpolar sea ice", [-180.0, -90.0, 180.0, -55.0], True),
    ("pacific-ocean-marine", "Pacific Ocean Pelagic & Reefs", "Ocean", "Open-ocean whales, sharks, pelagic birds, plankton & coral atolls", [-180.0, -55.0, 180.0, 70.0], True),
    ("atlantic-indian-ocean-marine", "Atlantic & Indian Ocean Marine", "Ocean", "Pelagic marine fauna, turtles, tuna, coral seas & deep life", [-100.0, -55.0, 145.0, 78.0], True),
]

GLOBAL_FLAGSHIPS = [
    ("Tiger", ["panthera tigris"]),
    ("Asian Elephant", ["elephas maximus"]),
    ("African Elephant", ["loxodonta africana", "loxodonta cyclotis"]),
    ("Lion", ["panthera leo"]),
    ("Leopard", ["panthera pardus"]),
    ("Snow Leopard", ["panthera uncia"]),
    ("Jaguar", ["panthera onca"]),
    ("Cheetah", ["acinonyx jubatus"]),
    ("Cougar", ["puma concolor"]),
    ("Wolf", ["canis lupus"]),
    ("Grizzly / Brown Bear", ["ursus arctos"]),
    ("Polar Bear", ["ursus maritimus"]),
    ("Giant Panda", ["ailuropoda melanoleuca"]),
    ("Red Panda", ["ailurus fulgens"]),
    ("Gorilla", ["gorilla gorilla", "gorilla beringei"]),
    ("Chimpanzee", ["pan troglodytes"]),
    ("Orangutan", ["pongo pygmaeus", "pongo abelii"]),
    ("One-horned Rhino", ["rhinoceros unicornis"]),
    ("White / Black Rhino", ["ceratotherium simum", "diceros bicornis"]),
    ("Giraffe", ["giraffa camelopardalis", "giraffa reticulata", "giraffa tippelskirchi"]),
    ("Hippopotamus", ["hippopotamus amphibius"]),
    ("Gaur", ["bos gaurus"]),
    ("Sloth Bear", ["melursus ursinus"]),
    ("Clouded Leopard", ["neofelis nebulosa"]),
    ("Dhole", ["cuon alpinus"]),
    ("Koala", ["phascolarctos cinereus"]),
    ("Platypus", ["ornithorhynchus anatinus"]),
    ("Red Kangaroo", ["osphranter rufus", "macropus rufus"]),
    ("Kiwi", ["apteryx mantelli", "apteryx australis", "apteryx owenii"]),
    ("Great Hornbill", ["buceros bicornis"]),
    ("Harpy Eagle", ["harpia harpyja"]),
    ("Bald Eagle", ["haliaeetus leucocephalus"]),
    ("Andean Condor", ["vultur gryphus"]),
    ("King Cobra", ["ophiophagus hannah"]),
    ("Gharial", ["gavialis gangeticus"]),
    ("Komodo Dragon", ["varanus komodoensis"]),
    ("Great White Shark", ["carcharodon carcharias"]),
    ("Whale Shark", ["rhincodon typus"]),
    ("Manta Ray", ["mobula birostris", "mobula alfredi"]),
    ("Blue Whale", ["balaenoptera musculus"]),
    ("Humpback Whale", ["megaptera novaeangliae"]),
    ("Orca", ["orcinus orca"]),
    ("Green Sea Turtle", ["chelonia mydas"]),
    ("Nilgiri Tahr", ["nilgiritragus hylocrius"]),
    ("Lion-tailed Macaque", ["macaca silenus"]),
]

# ---------- Global status tracker ----------
T0 = time.time()
STATUS_LOCK = threading.Lock()
STATUS = {
    "state": "running",
    "stage": "init",
    "current_file": "",
    "downloaded_bytes": 0,
    "total_bytes": 0,
    "pct": 0.0,
    "speed_mbps": 0.0,
    "eta_s": None,
    "obs_lines": 0,
    "photos_lines": 0,
    "unique_species": 0,
    "observed_species": 0,
    "regions_count": len(GLOBAL_REGIONS),
    "parks_with_species": 0,
    "webp_done": 0,
    "webp_total": 0,
    "elapsed_s": 0,
    "updated_at": "",
    "error": None,
}


def write_status(**updates):
    with STATUS_LOCK:
        STATUS.update(updates)
        STATUS["elapsed_s"] = int(time.time() - T0)
        STATUS["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        tmp = STATUS_PATH + ".tmp"
        try:
            with open(tmp, "w") as f:
                json.dump(STATUS, f, indent=2)
            os.replace(tmp, STATUS_PATH)
        except OSError:
            pass


# ---------- Stage A: Max-Parallel HTTP Range Downloader ----------
def head_info(url):
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        total = int(r.headers.get("Content-Length") or 0)
        rng = (r.headers.get("Accept-Ranges") or "").lower() == "bytes"
        return total, rng


def download_file_parallel(name, url, streams):
    final_path = os.path.join(DATA_DIR, name)
    total, accept_ranges = 0, False
    for att in range(5):
        try:
            total, accept_ranges = head_info(url)
            if total > 0:
                break
        except Exception as e:
            print(f"[DL] HEAD retry {att+1} for {name}: {e}", flush=True)
            time.sleep(2 * (att + 1))

    if total > 0 and os.path.exists(final_path) and os.path.getsize(final_path) == total:
        print(f"[DL] Already complete: {name} ({total/1048576:.1f} MB)", flush=True)
        write_status(current_file=name, downloaded_bytes=total, total_bytes=total, pct=100.0, speed_mbps=0.0, eta_s=0)
        return final_path

    if total < 10 * 1024 * 1024 or not accept_ranges or streams <= 1:
        tmp_p = final_path + ".tmp"
        write_status(current_file=name, downloaded_bytes=0, total_bytes=total, pct=0.0, speed_mbps=0.0, eta_s=None)
        t_start = time.time()
        for att in range(1, 9):
            rc = subprocess.run([
                "curl", "-L", "-f", "-C", "-",
                "--speed-time", "25", "--speed-limit", "50000",
                "--retry", "3", "-A", UA, "-sS", "-o", tmp_p, url,
            ]).returncode
            if rc == 0 and os.path.exists(tmp_p) and (total == 0 or os.path.getsize(tmp_p) == total):
                os.replace(tmp_p, final_path)
                sz = os.path.getsize(final_path)
                dt = max(0.1, time.time() - t_start)
                print(f"[DL] Done (1-stream): {name} ({sz/1048576:.1f} MB in {dt:.1f}s, {(sz/1048576)/dt:.2f} MB/s)", flush=True)
                write_status(current_file=name, downloaded_bytes=sz, total_bytes=sz, pct=100.0, speed_mbps=round((sz/1048576)/dt, 2), eta_s=0)
                return final_path
            time.sleep(min(10, 1.5 * att + random.random()))
        raise RuntimeError(f"Single-stream download failed for {name}")

    n = min(streams, max(2, total // (4 * 1024 * 1024)))
    chunk = (total + n - 1) // n
    parts = [os.path.join(DATA_DIR, f".{name}.part_{i:03d}") for i in range(n)]
    print(f"[DL] Starting {n}-stream Range download: {name} ({total/1073741824:.2f} GB, chunk={chunk/1048576:.1f} MB)", flush=True)

    stop_mon = threading.Event()
    t_start = time.time()

    def count_bytes():
        tot = 0
        for p in parts:
            try:
                tot += os.path.getsize(p)
            except OSError:
                pass
        return min(tot, total)

    init_bytes = count_bytes()

    def monitor():
        last_log = 0.0
        while not stop_mon.is_set():
            cur_b = count_bytes()
            now = time.time()
            dt = max(0.5, now - t_start)
            delta_b = max(0, cur_b - init_bytes)
            mbps = (delta_b / 1048576.0) / dt
            pct = (100.0 * cur_b / total) if total else 0.0
            eta = int((total - cur_b) / (mbps * 1048576.0)) if mbps > 0.05 else None
            write_status(
                current_file=name,
                downloaded_bytes=cur_b,
                total_bytes=total,
                pct=round(pct, 2),
                speed_mbps=round(mbps, 2),
                eta_s=eta,
            )
            if now - last_log >= 10.0:
                last_log = now
                eta_str = f"{eta//60}m{eta%60:02d}s" if eta is not None else "n/a"
                print(
                    f"  [DL {name}] {cur_b/1073741824:.2f}/{total/1073741824:.2f} GB ({pct:.1f}%) "
                    f"| {mbps:.2f} MB/s | ETA {eta_str}",
                    flush=True,
                )
            stop_mon.wait(5.0)

    mt = threading.Thread(target=monitor, daemon=True)
    mt.start()

    def dl_part(i):
        s = i * chunk
        e = min(total - 1, s + chunk - 1)
        want = e - s + 1
        p = parts[i]
        for att in range(1, 9):
            if os.path.exists(p) and os.path.getsize(p) == want:
                return p
            rc = subprocess.run([
                "curl", "-L", "-f", "-r", f"{s}-{e}",
                "--speed-time", "25", "--speed-limit", "50000",
                "--retry", "3", "--retry-delay", "2",
                "-A", UA, "-sS", "-o", p, url,
            ]).returncode
            if rc == 0 and os.path.exists(p) and os.path.getsize(p) == want:
                return p
            # Remove partial chunk on failure before retry
            try:
                if os.path.exists(p) and os.path.getsize(p) != want:
                    os.remove(p)
            except OSError:
                pass
            time.sleep(min(15, (1.2 * att) + random.random() * 2.0))
        raise RuntimeError(f"Part {i}/{n} failed for {name} after 8 attempts")

    try:
        with ThreadPoolExecutor(n) as ex:
            list(ex.map(dl_part, range(n)))
    finally:
        stop_mon.set()
        mt.join(timeout=2)

    print(f"[DL] Assembling {n} parts -> {name}...", flush=True)
    assembled = final_path + ".assembled"
    with open(assembled, "wb") as out_f:
        for p in parts:
            with open(p, "rb") as in_f:
                while True:
                    buf = in_f.read(16 * 1024 * 1024)
                    if not buf:
                        break
                    out_f.write(buf)
    got = os.path.getsize(assembled)
    if got != total:
        os.remove(assembled)
        raise RuntimeError(f"Size mismatch for {name}: got {got}, expected {total}")
    os.replace(assembled, final_path)
    for p in parts:
        try:
            os.remove(p)
        except OSError:
            pass
    dt = max(0.1, time.time() - t_start)
    mbps = ((got - init_bytes) / 1048576.0) / dt if got >= init_bytes else (got / 1048576.0) / dt
    print(f"[DL] VERIFIED: {name} ({got/1073741824:.2f} GB in {dt:.0f}s, {mbps:.2f} MB/s)", flush=True)
    write_status(current_file=name, downloaded_bytes=got, total_bytes=got, pct=100.0, speed_mbps=round(mbps, 2), eta_s=0)
    return final_path


def stage_download(streams):
    write_status(stage="download", current_file="small metadata files", pct=0.0, speed_mbps=0.0, eta_s=None)
    small = SOURCES[:4]
    large = SOURCES[4:]
    print(f"[Stage A] Downloading 4 metadata files concurrently...", flush=True)
    with ThreadPoolExecutor(4) as ex:
        futs = [ex.submit(download_file_parallel, nm, url, st) for nm, url, st in small]
        for f in as_completed(futs):
            f.result()
    for nm, url, _ in large:
        download_file_parallel(nm, url, streams)
    print("[Stage A] All global datasets downloaded & verified!", flush=True)


# ---------- Stage B: Taxonomy + IUCN + Multi-Core Streaming Scan ----------
def classify_group(kingdom, phylum, tclass, torder, anc_set):
    if torder == "Chiroptera" or "40268" in anc_set:
        return "Bats"
    if tclass == "Mammalia" or "40151" in anc_set:
        return "Animals"
    if tclass == "Aves" or "3" in anc_set:
        return "Birds"
    if tclass == "Reptilia" or "26036" in anc_set:
        return "Reptiles"
    if tclass == "Amphibia" or "20978" in anc_set:
        return "Amphibians"
    if tclass in FISH_CLASSES or "47178" in anc_set or "47273" in anc_set or "47177" in anc_set:
        return "Fish"
    if tclass in INSECT_CLASSES or "47158" in anc_set:
        return "Insects"
    if tclass == "Arachnida" or "47119" in anc_set:
        return "Arachnids"
    if phylum == "Mollusca" or "47115" in anc_set:
        return "Mollusks"
    if tclass in CRUST_CLASSES or "85493" in anc_set:
        return "Crustaceans"
    if kingdom == "Animalia" or "1" in anc_set:
        return "Invertebrates"
    if kingdom == "Fungi" or "47170" in anc_set:
        return "Fungi"
    if kingdom == "Plantae" or "47126" in anc_set:
        return "Flora"
    return "Microbes & Algae"


def open_pigz(path):
    return subprocess.Popen(["pigz", "-dc", path], stdout=subprocess.PIPE, bufsize=4 * 1024 * 1024)


def parse_taxa_and_rollup():
    path = os.path.join(DATA_DIR, "taxa.csv.gz")
    print("[Stage B.1] Parsing taxa.csv.gz for species & infraspecific rollup...", flush=True)
    t0 = time.time()
    species_raw = {}  # tid -> (name, ancestry, active)
    species_tids = set()
    infras = []  # (tid, ancestry_str)
    p = open_pigz(path)
    try:
        header = p.stdout.readline().decode("utf-8", "ignore").rstrip("\n").split("\t")
        idx = {c: i for i, c in enumerate(header)}
        i_tid = idx["taxon_id"]
        i_anc = idx["ancestry"]
        i_rl = idx["rank_level"]
        i_rk = idx["rank"]
        i_nm = idx["name"]
        i_ac = idx["active"]
        for raw in p.stdout:
            parts = raw.decode("utf-8", "ignore").rstrip("\n").split("\t")
            if len(parts) < 6:
                continue
            rk = parts[i_rk]
            rl_s = parts[i_rl]
            try:
                tid = int(parts[i_tid])
                rl = float(rl_s) if rl_s else 999.0
            except ValueError:
                continue
            if rk == "species" or rl == 10.0:
                species_tids.add(tid)
                species_raw[tid] = (parts[i_nm], parts[i_anc], parts[i_ac].lower() == "true")
            elif rl < 10.0 and parts[i_anc]:
                infras.append((tid, parts[i_anc]))
    finally:
        p.wait()

    rollup = {tid: tid for tid in species_tids}
    for tid, anc in infras:
        for a_s in reversed(anc.split("/")):
            try:
                a_id = int(a_s)
            except ValueError:
                continue
            if a_id in species_tids:
                rollup[tid] = a_id
                break
    del infras
    print(f"  Parsed {len(species_raw):,} species, rollup map={len(rollup):,} entries ({time.time()-t0:.1f}s)", flush=True)
    return species_raw, rollup


def detect_delim(first_line):
    return "\t" if first_line.count("\t") >= first_line.count(",") else ","


def parse_dwca_taxonomy(species_raw):
    path = os.path.join(DATA_DIR, "inaturalist-taxonomy.dwca.zip")
    print("[Stage B.2] Parsing inaturalist-taxonomy.dwca.zip...", flush=True)
    t0 = time.time()
    tax_info = {}  # tid -> (kingdom, phylum, class, order, family, sci_name)
    vern = {}  # tid -> english common name
    with zipfile.ZipFile(path, "r") as zf:
        names = zf.namelist()
        print(f"  DwC-A members: {names}", flush=True)
        # Find taxa file
        taxa_member = next((n for n in names if os.path.basename(n).lower() in ("taxa.csv", "taxon.csv", "taxa.txt", "taxon.txt")), None)
        if taxa_member is None:
            raise RuntimeError(f"No taxa file found in DwC-A: {names}")
        with zf.open(taxa_member, "r") as bf:
            tf = io.TextIOWrapper(bf, encoding="utf-8", errors="ignore", newline="")
            first = tf.readline()
            delim = detect_delim(first)
            header = [h.strip() for h in next(csv.reader([first], delimiter=delim))]
            print(f"  {taxa_member} delim={repr(delim)} cols={header}", flush=True)
            cidx = {c: i for i, c in enumerate(header)}
            def col(*cands):
                for c in cands:
                    if c in cidx:
                        return cidx[c]
                return None
            i_id = col("id", "taxonID")
            i_sci = col("scientificName", "name")
            i_k = col("kingdom")
            i_p = col("phylum")
            i_c = col("class")
            i_o = col("order")
            i_f = col("family")
            if i_id is None:
                raise RuntimeError(f"Missing id/taxonID in {taxa_member}: {header}")
            reader = csv.reader(tf, delimiter=delim)
            for row in reader:
                if len(row) <= i_id:
                    continue
                try:
                    tid = int(row[i_id])
                except ValueError:
                    continue
                if tid not in species_raw:
                    continue
                def gv(i):
                    return row[i].strip() if (i is not None and i < len(row)) else ""
                tax_info[tid] = (gv(i_k), gv(i_p), gv(i_c), gv(i_o), gv(i_f), gv(i_sci))

        # Find English vernacular names
        vern_member = next((n for n in names if "vernacular" in n.lower() and "english" in n.lower()), None)
        if vern_member is None:
            vern_member = next((n for n in names if "vernacular" in n.lower()), None)
        if vern_member:
            with zf.open(vern_member, "r") as bf:
                tf = io.TextIOWrapper(bf, encoding="utf-8", errors="ignore", newline="")
                first = tf.readline()
                delim = detect_delim(first)
                header = [h.strip() for h in next(csv.reader([first], delimiter=delim))]
                print(f"  {vern_member} delim={repr(delim)} cols={header}", flush=True)
                cidx = {c: i for i, c in enumerate(header)}
                i_id = cidx.get("id", cidx.get("taxonID"))
                i_vn = cidx.get("vernacularName")
                i_lg = cidx.get("language")
                if i_id is not None and i_vn is not None:
                    for row in csv.reader(tf, delimiter=delim):
                        if len(row) <= max(i_id, i_vn):
                            continue
                        if i_lg is not None and i_lg < len(row) and row[i_lg].strip().lower() not in ("en", "english", ""):
                            continue
                        try:
                            tid = int(row[i_id])
                        except ValueError:
                            continue
                        if tid in species_raw and tid not in vern:
                            nm = row[i_vn].strip()
                            if nm:
                                vern[tid] = nm

    print(f"  Matched taxonomy={len(tax_info):,}, English names={len(vern):,} ({time.time()-t0:.1f}s)", flush=True)
    return tax_info, vern


def parse_iucn_dwca():
    path = os.path.join(DATA_DIR, "iucn-latest.zip")
    print("[Stage B.3] Parsing iucn-latest.zip (headerless TSV per meta.xml)...", flush=True)
    t0 = time.time()
    # Map lowercase binomial -> best (rank, code)
    # Use most urgent code if duplicates exist (prefer CR<EN<VU<NT)
    iucn_by_sci = {}
    with zipfile.ZipFile(path, "r") as zf:
        names = zf.namelist()
        print(f"  IUCN DwC-A members: {names}", flush=True)
        # 1) Read distribution.txt (0=id, 5=threatStatus, tab-separated, no header)
        id_to_status = {}
        with zf.open("distribution.txt", "r") as bf:
            for raw in bf:
                row = raw.decode("utf-8", errors="ignore").rstrip("\r\n").split("\t")
                if len(row) < 6:
                    continue
                code = IUCN_NAME_MAP.get(row[5].strip().upper())
                if not code:
                    continue
                tid_s = row[0].strip()
                prev = id_to_status.get(tid_s)
                if prev is None or IUCN_RANK.get(code, 4) < IUCN_RANK.get(prev, 4):
                    id_to_status[tid_s] = code

        # 2) Read taxon.txt (0=id, 1=scientificName, 7=genus, 8=specificEpithet, tab-separated, no header)
        with zf.open("taxon.txt", "r") as bf:
            for raw in bf:
                row = raw.decode("utf-8", errors="ignore").rstrip("\r\n").split("\t")
                if len(row) < 9:
                    continue
                tid_s = row[0].strip()
                code = id_to_status.get(tid_s)
                if not code:
                    continue
                g = row[7].strip()
                sp = row[8].strip()
                if g and sp:
                    sci = f"{g} {sp}"
                else:
                    pts = row[1].strip().split()
                    sci = f"{pts[0]} {pts[1]}" if len(pts) >= 2 else ""
                if not sci:
                    continue
                key = sci.lower()
                prev = iucn_by_sci.get(key)
                if prev is None or IUCN_RANK.get(code, 4) < IUCN_RANK.get(prev, 4):
                    iucn_by_sci[key] = code

    print(f"  Loaded {len(iucn_by_sci):,} IUCN Red List species statuses ({time.time()-t0:.1f}s)", flush=True)
    return iucn_by_sci


def build_region_grid():
    land_grid = defaultdict(list)  # (ilat, ilon) -> [(reg_idx, swlng, swlat, nelng, nelat)]
    for idx, (slug, name, ctr, sub, bbox, is_mar) in enumerate(GLOBAL_REGIONS):
        if is_mar:
            continue
        swlng, swlat, nelng, nelat = bbox
        # Handle antimeridian wrap (e.g. hawaii-pacific-islands: 141 -> -150)
        lon_ranges = [(swlng, nelng)] if swlng <= nelng else [(swlng, 180.0), (-180.0, nelng)]
        la0 = max(-90, math.floor(swlat))
        la1 = min(89, math.floor(nelat))
        for a, b in lon_ranges:
            lo0 = max(-180, math.floor(a))
            lo1 = min(179, math.floor(b))
            for ilat in range(la0, la1 + 1):
                for ilon in range(lo0, lo1 + 1):
                    land_grid[(ilat, ilon)].append((idx, a, swlat, b, nelat))
    return dict(land_grid)


def build_park_grid():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()
    cur.execute("""
        SELECT id,
               st_ymin(st_envelope(geom)), st_xmin(st_envelope(geom)),
               st_ymax(st_envelope(geom)), st_xmax(st_envelope(geom)),
               st_y(st_centroid(st_envelope(geom))), st_x(st_centroid(st_envelope(geom)))
        FROM public.parks
        WHERE geom IS NOT NULL;
    """)
    rows = cur.fetchall()
    conn.close()
    park_grid = defaultdict(list)  # (floor(lat*2), floor(lon*2)) -> [(pid, swlat, swlng, nelat, nelng)]
    for pid, y1, x1, y2, x2, cy, cx in rows:
        swlat = max(cy - 0.50, min(cy - 0.03, y1))
        nelat = min(cy + 0.50, max(cy + 0.03, y2))
        swlng = max(cx - 0.50, min(cx - 0.03, x1))
        nelng = min(cx + 0.50, max(cx + 0.03, x2))
        la0 = math.floor(swlat * 2)
        la1 = math.floor(nelat * 2)
        lo0 = math.floor(swlng * 2)
        lo1 = math.floor(nelng * 2)
        tup = (pid, swlat, swlng, nelat, nelng)
        for ilat in range(la0, la1 + 1):
            for ilon in range(lo0, lo1 + 1):
                park_grid[(ilat, ilon)].append(tup)
    print(f"  Built 0.5° spatial grid for {len(rows):,} parks ({len(park_grid):,} cells)", flush=True)
    return dict(park_grid)


# Shared fork-COW globals for multiprocessing workers
_G_ROLLUP = None
_G_LAND_GRID = None
_G_PARK_GRID = None
_G_ANT_IDX = None
_G_PAC_IDX = None
_G_ATL_IDX = None
_G_OBS_TO_TID = None


def _obs_worker(q, out_q):
    gc.disable()
    rollup = _G_ROLLUP
    lgrid = _G_LAND_GRID
    pgrid = _G_PARK_GRID
    ant_idx = _G_ANT_IDX
    pac_idx = _G_PAC_IDX
    atl_idx = _G_ATL_IDX

    g_obs = {}
    r_obs = {}
    p_obs = {}
    samp = {}  # sp_tid -> list of raw 16-byte uuid (max 4 per worker)
    n_lines = 0
    n_kept = 0
    bytes_fromhex = bytes.fromhex
    mfloor = math.floor
    get_r = g_obs.get
    get_rr = r_obs.get
    get_pr = p_obs.get
    get_ru = rollup.get
    get_lg = lgrid.get
    get_pg = pgrid.get

    while True:
        chunk = q.get()
        if chunk is None:
            break
        for line in chunk.splitlines():
            n_lines += 1
            parts = line.split(b"\t")
            if len(parts) < 7:
                continue
            if parts[6] != b"research":
                continue
            tid_b = parts[5]
            if not tid_b:
                continue
            try:
                sp_tid = get_ru(int(tid_b))
            except ValueError:
                continue
            if sp_tid is None:
                continue
            lat_b = parts[2]
            lon_b = parts[3]
            if not lat_b or not lon_b:
                continue
            try:
                lat = float(lat_b)
                lon = float(lon_b)
            except ValueError:
                continue
            n_kept += 1
            g_obs[sp_tid] = get_r(sp_tid, 0) + 1

            # Sample up to 4 observation UUIDs per species per worker
            lst = samp.get(sp_tid)
            if lst is None:
                ub = parts[0]
                if len(ub) == 36:
                    try:
                        samp[sp_tid] = [bytes_fromhex(ub.replace(b"-", b"").decode("ascii"))]
                    except Exception:
                        pass
            elif len(lst) < 4:
                ub = parts[0]
                if len(ub) == 36:
                    try:
                        lst.append(bytes_fromhex(ub.replace(b"-", b"").decode("ascii")))
                    except Exception:
                        pass

            # Region lookup (all matching land regions; else marine fallback)
            matched = False
            cands = get_lg((mfloor(lat), mfloor(lon)))
            if cands:
                for ridx, a, y1, b, y2 in cands:
                    if y1 <= lat <= y2 and a <= lon <= b:
                        k = (ridx << 24) | sp_tid
                        r_obs[k] = get_rr(k, 0) + 1
                        matched = True
            if not matched:
                if lat < -55.0:
                    ridx = ant_idx
                elif -100.0 <= lon <= 145.0:
                    ridx = atl_idx
                else:
                    ridx = pac_idx
                k = (ridx << 24) | sp_tid
                r_obs[k] = get_rr(k, 0) + 1

            # Park lookup (0.5 deg grid)
            pcands = get_pg((mfloor(lat * 2.0), mfloor(lon * 2.0)))
            if pcands:
                for pid, y1, x1, y2, x2 in pcands:
                    if y1 <= lat <= y2 and x1 <= lon <= x2:
                        pk = (pid << 24) | sp_tid
                        p_obs[pk] = get_pr(pk, 0) + 1

    out_q.put((n_lines, n_kept, g_obs, r_obs, p_obs, samp))


def stream_observations(rollup, land_grid, park_grid, workers):
    global _G_ROLLUP, _G_LAND_GRID, _G_PARK_GRID, _G_ANT_IDX, _G_PAC_IDX, _G_ATL_IDX
    slug_to_idx = {r[0]: i for i, r in enumerate(GLOBAL_REGIONS)}
    _G_ROLLUP = rollup
    _G_LAND_GRID = land_grid
    _G_PARK_GRID = park_grid
    _G_ANT_IDX = slug_to_idx["antarctica-southern-ocean"]
    _G_PAC_IDX = slug_to_idx["pacific-ocean-marine"]
    _G_ATL_IDX = slug_to_idx["atlantic-indian-ocean-marine"]

    path = os.path.join(DATA_DIR, "observations.csv.gz")
    print(f"[Stage B.4] Streaming observations.csv.gz across {workers} fork-COW workers...", flush=True)
    write_status(stage="process_observations", current_file="observations.csv.gz", obs_lines=0)
    t0 = time.time()

    ctx = mp.get_context("fork")
    in_q = ctx.Queue(maxsize=32)
    out_q = ctx.Queue()
    procs = [ctx.Process(target=_obs_worker, args=(in_q, out_q)) for _ in range(workers)]
    for pr in procs:
        pr.start()

    p = open_pigz(path)
    p.stdout.readline()  # skip header
    leftover = b""
    fed_lines = 0
    fed_bytes = 0
    last_log = 0.0
    try:
        while True:
            buf = p.stdout.read(4 * 1024 * 1024)
            if not buf:
                if leftover:
                    in_q.put(leftover)
                    fed_lines += leftover.count(b"\n") + 1
                break
            fed_bytes += len(buf)
            data = leftover + buf
            nl = data.rfind(b"\n")
            if nl == -1:
                leftover = data
                continue
            chunk = data[:nl]
            leftover = data[nl + 1:]
            fed_lines += chunk.count(b"\n") + 1
            in_q.put(chunk)
            now = time.time()
            if now - last_log >= 5.0:
                last_log = now
                write_status(obs_lines=fed_lines)
                if fed_lines >= 0:
                    dt = max(0.5, now - t0)
                    print(f"  [obs] fed {fed_lines:,} lines ({fed_bytes/1073741824:.2f} GB uncompressed) · {fed_lines/dt:,.0f} lines/s", flush=True)
    finally:
        p.wait()
        for _ in range(workers):
            in_q.put(None)

    print("  [obs] Waiting for workers & merging counts...", flush=True)
    global_obs = {}
    region_obs = {}
    park_obs = {}
    obs_to_tid = {}
    samp_counts = {}
    tot_lines = 0
    tot_kept = 0
    for _ in range(workers):
        nl, nk, go, ro, po, sp = out_q.get()
        tot_lines += nl
        tot_kept += nk
        for k, v in go.items():
            global_obs[k] = global_obs.get(k, 0) + v
        for k, v in ro.items():
            region_obs[k] = region_obs.get(k, 0) + v
        for k, v in po.items():
            park_obs[k] = park_obs.get(k, 0) + v
        for tid, ulist in sp.items():
            cur_c = samp_counts.get(tid, 0)
            if cur_c >= 12:
                continue
            for u16 in ulist:
                if cur_c >= 12:
                    break
                if u16 not in obs_to_tid:
                    obs_to_tid[u16] = tid
                    cur_c += 1
            samp_counts[tid] = cur_c
        del go, ro, po, sp

    for pr in procs:
        pr.join()
    del samp_counts
    gc.collect()
    print(
        f"  [obs] DONE in {time.time()-t0:.1f}s: lines={tot_lines:,}, kept_rg={tot_kept:,}, "
        f"observed_species={len(global_obs):,}, region_pairs={len(region_obs):,}, "
        f"park_pairs={len(park_obs):,}, sample_uuids={len(obs_to_tid):,}",
        flush=True,
    )
    write_status(obs_lines=tot_lines, observed_species=len(global_obs))
    return global_obs, region_obs, park_obs, obs_to_tid


def parse_observers():
    path = os.path.join(DATA_DIR, "observers.csv.gz")
    print("[Stage B.5] Parsing observers.csv.gz...", flush=True)
    t0 = time.time()
    obs_names = {}
    p = open_pigz(path)
    try:
        p.stdout.readline()
        for raw in p.stdout:
            parts = raw.decode("utf-8", "ignore").rstrip("\n").split("\t")
            if len(parts) < 2:
                continue
            try:
                oid = int(parts[0])
            except ValueError:
                continue
            nm = (parts[2].strip() if len(parts) >= 3 else "") or parts[1].strip()
            if nm:
                obs_names[oid] = nm
    finally:
        p.wait()
    print(f"  Loaded {len(obs_names):,} observers ({time.time()-t0:.1f}s)", flush=True)
    return obs_names


def _photo_worker(q, out_q):
    gc.disable()
    ott = _G_OBS_TO_TID
    get_tid = ott.get
    lscore = FREE_LICENSE_SCORES
    get_ls = lscore.get
    bytes_fromhex = bytes.fromhex
    best = {}  # sp_tid -> (score, photo_id_str, ext_str, observer_id_int, lic_lower_str)
    n_lines = 0
    while True:
        chunk = q.get()
        if chunk is None:
            break
        for line in chunk.splitlines():
            n_lines += 1
            parts = line.split(b"\t")
            if len(parts) < 9:
                continue
            ub = parts[2]
            if len(ub) != 36:
                continue
            try:
                sp_tid = get_tid(bytes_fromhex(ub.replace(b"-", b"").decode("ascii")))
            except Exception:
                continue
            if sp_tid is None:
                continue
            lic_s = parts[5].decode("ascii", "ignore").strip().lower()
            ls = get_ls(lic_s)
            if ls is None:
                continue
            ext_s = parts[4].decode("ascii", "ignore").strip().lower()
            if ext_s not in ("jpg", "jpeg", "png"):
                continue
            try:
                w = int(parts[6]) if parts[6] else 0
                h = int(parts[7]) if parts[7] else 0
            except ValueError:
                w = h = 0
            score = ls + (4 if parts[8] == b"0" else 0) + (2 if w >= h and w > 0 else 0) + (1 if w >= 500 else 0)
            prev = best.get(sp_tid)
            if prev is None or score > prev[0]:
                try:
                    oid = int(parts[3]) if parts[3] else 0
                except ValueError:
                    oid = 0
                best[sp_tid] = (score, parts[1].decode("ascii", "ignore"), ext_s, oid, lic_s)
    out_q.put((n_lines, best))


def stream_photos(obs_to_tid, observers, workers):
    global _G_OBS_TO_TID
    _G_OBS_TO_TID = obs_to_tid
    path = os.path.join(DATA_DIR, "photos.csv.gz")
    print(f"[Stage B.6] Streaming photos.csv.gz across {workers} fork-COW workers...", flush=True)
    write_status(stage="process_photos", current_file="photos.csv.gz", photos_lines=0)
    t0 = time.time()

    ctx = mp.get_context("fork")
    in_q = ctx.Queue(maxsize=32)
    out_q = ctx.Queue()
    procs = [ctx.Process(target=_photo_worker, args=(in_q, out_q)) for _ in range(workers)]
    for pr in procs:
        pr.start()

    p = open_pigz(path)
    p.stdout.readline()  # header
    leftover = b""
    fed_lines = 0
    fed_bytes = 0
    last_log = 0.0
    try:
        while True:
            buf = p.stdout.read(4 * 1024 * 1024)
            if not buf:
                if leftover:
                    in_q.put(leftover)
                    fed_lines += leftover.count(b"\n") + 1
                break
            fed_bytes += len(buf)
            data = leftover + buf
            nl = data.rfind(b"\n")
            if nl == -1:
                leftover = data
                continue
            chunk = data[:nl]
            leftover = data[nl + 1:]
            fed_lines += chunk.count(b"\n") + 1
            in_q.put(chunk)
            now = time.time()
            if now - last_log >= 5.0:
                last_log = now
                write_status(photos_lines=fed_lines)
                dt = max(0.5, now - t0)
                print(f"  [photos] fed {fed_lines:,} lines ({fed_bytes/1073741824:.2f} GB uncompressed) · {fed_lines/dt:,.0f} lines/s", flush=True)
    finally:
        p.wait()
        for _ in range(workers):
            in_q.put(None)

    print("  [photos] Merging best CC/PD photo per species...", flush=True)
    merged = {}
    tot_lines = 0
    for _ in range(workers):
        nl, bdict = out_q.get()
        tot_lines += nl
        for tid, tup in bdict.items():
            prev = merged.get(tid)
            if prev is None or tup[0] > prev[0]:
                merged[tid] = tup
        del bdict
    for pr in procs:
        pr.join()

    # Format final URL & wl_free-compliant attribution
    photos = {}
    for tid, (sc, pid_s, ext_s, oid, lic_s) in merged.items():
        if not pid_s:
            continue
        url = f"https://inaturalist-open-data.s3.amazonaws.com/photos/{pid_s}/medium.{ext_s}"
        who = (observers.get(oid) or "iNaturalist observer").replace("\n", " ").replace("\r", " ").strip()
        if lic_s == "cc0":
            attr = f"© {who}, no rights reserved (CC0)"
        elif lic_s == "pd":
            attr = f"© {who}, no known copyright (PD)"
        else:
            attr = f"© {who}, some rights reserved ({lic_s.upper()})"
        photos[tid] = (url, attr)

    print(f"  [photos] DONE in {time.time()-t0:.1f}s: lines={tot_lines:,}, matched_cc_photos={len(photos):,}", flush=True)
    write_status(photos_lines=tot_lines)
    return photos


def stage_process(workers):
    t0 = time.time()
    write_status(stage="process_taxonomy", current_file="taxa.csv.gz", pct=0.0)
    species_raw, rollup = parse_taxa_and_rollup()
    tax_info, vern = parse_dwca_taxonomy(species_raw)
    iucn_by_sci = parse_iucn_dwca()

    # Build final species metadata dict
    print("[Stage B.3b] Classifying all global species into 14 living-being groups...", flush=True)
    species_meta = {}  # tid -> (common, sci, grp, k, p, c, o, f, iucn_code, iucn_rank)
    for tid, (raw_name, anc, active) in species_raw.items():
        ti = tax_info.get(tid)
        if ti:
            k, ph, tc, to, fam, sci = ti
            sci = sci or raw_name
        else:
            k = ph = tc = to = fam = ""
            sci = raw_name
        if not sci:
            continue
        anc_set = set(anc.split("/")) if anc else set()
        grp = classify_group(k, ph, tc, to, anc_set)
        common = vern.get(tid) or sci
        pts = sci.split()
        bkey = f"{pts[0]} {pts[1]}".lower() if len(pts) >= 2 else sci.lower()
        iucn = iucn_by_sci.get(bkey)
        irank = IUCN_RANK.get(iucn, 4) if iucn else 4
        species_meta[tid] = (common, sci, grp, k, ph, tc, to, fam, iucn or "", irank, active)

    del tax_info, vern, iucn_by_sci, species_raw
    gc.collect()
    print(f"  Classified {len(species_meta):,} global species", flush=True)

    land_grid = build_region_grid()
    park_grid = build_park_grid()

    global_obs, region_obs, park_obs, obs_to_tid = stream_observations(rollup, land_grid, park_grid, workers)
    del rollup, land_grid, park_grid
    gc.collect()

    observers = parse_observers()
    photos = stream_photos(obs_to_tid, observers, workers)
    del obs_to_tid, observers
    gc.collect()

    # Count distinct regions per species & per-region 14-group counts
    print("[Stage B.7] Writing processed checkpoints to db/data/wildlife_global/processed/...", flush=True)
    write_status(stage="process_checkpoint", current_file="processed/")
    reg_cnt_per_sp = {}
    grp_col_map = {
        "Animals": "animals_count", "Bats": "bats_count", "Birds": "birds_count",
        "Insects": "insects_count", "Reptiles": "reptiles_count", "Amphibians": "amphibians_count",
        "Arachnids": "arachnids_count", "Fish": "fish_count", "Mollusks": "mollusks_count",
        "Crustaceans": "crustaceans_count", "Invertebrates": "invertebrates_count",
        "Fungi": "fungi_count", "Flora": "flora_count", "Microbes & Algae": "microbes_algae_count",
    }
    region_counts = {r[0]: {"total_species": 0, **{v: 0 for v in grp_col_map.values()}} for r in GLOBAL_REGIONS}

    # 1) region_species.tsv.gz
    mask = (1 << 24) - 1
    rs_rows_written = 0
    with gzip.open(os.path.join(PROC_DIR, "region_species.tsv.gz"), "wt", encoding="utf-8", compresslevel=1) as f:
        w = csv.writer(f, delimiter="\t")
        for packed, cnt in region_obs.items():
            ridx = packed >> 24
            tid = packed & mask
            meta = species_meta.get(tid)
            if not meta:
                continue
            slug = GLOBAL_REGIONS[ridx][0]
            common, sci, grp, k, ph, tc, to, fam, iucn, irank, active = meta
            rc = region_counts[slug]
            rc["total_species"] += 1
            rc[grp_col_map[grp]] += 1
            reg_cnt_per_sp[tid] = reg_cnt_per_sp.get(tid, 0) + 1
            ph_url, ph_attr = photos.get(tid, ("", ""))
            is_thr = "t" if irank < 4 else "f"
            w.writerow([slug, tid, common, sci, grp, iucn, irank, cnt, is_thr, ph_url, ph_attr, f"https://www.inaturalist.org/taxa/{tid}"])
            rs_rows_written += 1

    with open(os.path.join(PROC_DIR, "regions_counts.json"), "w") as f:
        json.dump(region_counts, f)
    del region_obs
    gc.collect()

    # 2) species_catalog.tsv.gz (ALL active species + any observed species)
    cat_written = 0
    with gzip.open(os.path.join(PROC_DIR, "species_catalog.tsv.gz"), "wt", encoding="utf-8", compresslevel=1) as f:
        w = csv.writer(f, delimiter="\t")
        for tid, meta in species_meta.items():
            common, sci, grp, k, ph, tc, to, fam, iucn, irank, active = meta
            gcnt = global_obs.get(tid, 0)
            if not active and gcnt == 0:
                continue
            ph_url, ph_attr = photos.get(tid, ("", ""))
            w.writerow([
                tid, common, sci, grp, k, ph, tc, to, fam, iucn, irank,
                ph_url, ph_attr, f"https://www.inaturalist.org/taxa/{tid}",
                gcnt, reg_cnt_per_sp.get(tid, 0),
            ])
            cat_written += 1
    del reg_cnt_per_sp
    gc.collect()

    # 3) Park aggregations & capped top 200 species per park (all threatened + balanced groups)
    print("  Aggregating park checklists (top 200 species/park, keeping all threatened)...", flush=True)
    park_lists = defaultdict(list)  # pid -> [(tid, cnt, irank, grp)]
    for packed, cnt in park_obs.items():
        pid = packed >> 24
        tid = packed & mask
        meta = species_meta.get(tid)
        if not meta:
            continue
        park_lists[pid].append((tid, cnt, meta[9], meta[2]))
    del park_obs
    gc.collect()

    sci_to_flag = {}
    for label, scis in GLOBAL_FLAGSHIPS:
        for s in scis:
            sci_to_flag[s] = label

    ps_written = 0
    pk_written = 0
    with gzip.open(os.path.join(PROC_DIR, "park_species.tsv.gz"), "wt", encoding="utf-8", compresslevel=1) as fps, \
         gzip.open(os.path.join(PROC_DIR, "park_updates.tsv.gz"), "wt", encoding="utf-8", compresslevel=1) as fpk:
        wps = csv.writer(fps, delimiter="\t")
        wpk = csv.writer(fpk, delimiter="\t")
        for pid, items in park_lists.items():
            sp_count = len(items)
            thr_count = sum(1 for x in items if x[2] < 4)
            flags = set()
            for tid, cnt, irank, grp in items:
                sc = species_meta[tid][1].lower()
                fl = sci_to_flag.get(sc)
                if fl:
                    flags.add(fl)
            # Pick all threatened (up to 100) + top by obs across groups, cap 200
            thr = sorted([x for x in items if x[2] < 4], key=lambda z: (z[2], -z[1]))
            picked = thr[:100]
            picked_ids = {x[0] for x in picked}
            rest = [x for x in items if x[0] not in picked_ids]
            by_grp = defaultdict(list)
            for x in rest:
                by_grp[x[3]].append(x)
            for g in by_grp:
                by_grp[g].sort(key=lambda z: -z[1])
            # Round-robin across groups for balanced biodiversity checklists
            round_i = 0
            while len(picked) < 200:
                added_any = False
                for g in sorted(by_grp.keys()):
                    lst = by_grp[g]
                    if round_i < len(lst):
                        picked.append(lst[round_i])
                        added_any = True
                        if len(picked) >= 200:
                            break
                if not added_any:
                    break
                round_i += 1

            best_ph = ("", "")
            best_ph_pri = (2, 0)
            for tid, cnt, irank, grp in picked:
                common, sci, grp, k, ph, tc, to, fam, iucn, irank, active = species_meta[tid]
                ph_url, ph_attr = photos.get(tid, ("", ""))
                wps.writerow([pid, tid, common, sci, grp, iucn, cnt, ph_url, ph_attr, f"https://www.inaturalist.org/taxa/{tid}"])
                ps_written += 1
                if ph_url:
                    pri = (0 if grp in ("Animals", "Birds", "Fish", "Reptiles") else 1, -cnt)
                    if pri < best_ph_pri:
                        best_ph_pri = pri
                        best_ph = (ph_url, ph_attr)
            wpk.writerow([pid, sp_count, thr_count, "|".join(sorted(flags)), best_ph[0], best_ph[1]])
            pk_written += 1

    print(
        f"[Stage B] COMPLETE in {time.time()-t0:.1f}s! "
        f"species_catalog={cat_written:,}, region_species={rs_rows_written:,}, "
        f"park_species={ps_written:,}, parks_with_species={pk_written:,}",
        flush=True,
    )
    write_status(
        unique_species=cat_written,
        observed_species=len(global_obs),
        regions_count=len(GLOBAL_REGIONS),
        parks_with_species=pk_written,
    )


# ---------- Stage C: High-Speed Bulk CSV COPY into PostgreSQL ----------
def _csv_copy_from_tsv_gz(cur, table_sql, cols, gz_path, transform_fn=None, log_tag="copy"):
    buf = io.StringIO()
    cw = csv.writer(buf)
    copy_sql = f"COPY {table_sql} ({', '.join(cols)}) FROM STDIN WITH (FORMAT csv)"
    n = 0
    t0 = time.time()
    with gzip.open(gz_path, "rt", encoding="utf-8", newline="") as f:
        r = csv.reader(f, delimiter="\t")
        for row in r:
            if transform_fn is not None:
                row = transform_fn(row)
                if row is None:
                    continue
            cw.writerow(row)
            n += 1
            if n % 50000 == 0:
                buf.seek(0)
                cur.copy_expert(copy_sql, buf)
                buf.seek(0)
                buf.truncate(0)
                print(f"    [{log_tag}] copied {n:,} rows ({time.time()-t0:.1f}s)", flush=True)
    if buf.tell() > 0:
        buf.seek(0)
        cur.copy_expert(copy_sql, buf)
    print(f"  [{log_tag}] finished COPY {n:,} rows ({time.time()-t0:.1f}s)", flush=True)
    return n


def stage_load():
    t0 = time.time()
    write_status(stage="load_db", current_file="postgresql COPY", pct=0.0, speed_mbps=0.0, eta_s=None)
    print("[Stage C] Loading processed global biodiversity into PostgreSQL...", flush=True)

    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()
    cur.execute("SET work_mem = '256MB'; SET maintenance_work_mem = '1GB'; SET synchronous_commit = off;")

    # Ensure schema columns & pg_trgm exist
    cur.execute("""
        CREATE EXTENSION IF NOT EXISTS pg_trgm;
        ALTER TABLE public.species_catalog
          ADD COLUMN IF NOT EXISTS kingdom text,
          ADD COLUMN IF NOT EXISTS phylum text,
          ADD COLUMN IF NOT EXISTS taxon_class text,
          ADD COLUMN IF NOT EXISTS taxon_order text,
          ADD COLUMN IF NOT EXISTS family text,
          ADD COLUMN IF NOT EXISTS iucn_rank smallint DEFAULT 4;
        ALTER TABLE public.wildlife_regions
          ADD COLUMN IF NOT EXISTS invertebrates_count int DEFAULT 0,
          ADD COLUMN IF NOT EXISTS microbes_algae_count int DEFAULT 0;
        ALTER TABLE public.region_species
          ADD COLUMN IF NOT EXISTS iucn_rank smallint DEFAULT 4;
    """)
    conn.commit()

    # 1) Upsert all ~78 global wildlife_regions (preserving existing 21 slugs)
    rc_path = os.path.join(PROC_DIR, "regions_counts.json")
    region_counts = json.load(open(rc_path))
    for slug, name, ctr, sub, bbox, is_mar in GLOBAL_REGIONS:
        rc = region_counts.get(slug, {})
        cur.execute("""
            INSERT INTO public.wildlife_regions (
              slug, name, country, subtitle, bbox, total_species,
              animals_count, bats_count, birds_count, insects_count,
              reptiles_count, amphibians_count, arachnids_count, fish_count,
              mollusks_count, crustaceans_count, invertebrates_count,
              fungi_count, flora_count, microbes_algae_count
            ) VALUES (%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (slug) DO UPDATE SET
              name=EXCLUDED.name, country=EXCLUDED.country, subtitle=EXCLUDED.subtitle, bbox=EXCLUDED.bbox,
              total_species=GREATEST(EXCLUDED.total_species, wildlife_regions.total_species),
              animals_count=GREATEST(EXCLUDED.animals_count, wildlife_regions.animals_count),
              bats_count=GREATEST(EXCLUDED.bats_count, wildlife_regions.bats_count),
              birds_count=GREATEST(EXCLUDED.birds_count, wildlife_regions.birds_count),
              insects_count=GREATEST(EXCLUDED.insects_count, wildlife_regions.insects_count),
              reptiles_count=GREATEST(EXCLUDED.reptiles_count, wildlife_regions.reptiles_count),
              amphibians_count=GREATEST(EXCLUDED.amphibians_count, wildlife_regions.amphibians_count),
              arachnids_count=GREATEST(EXCLUDED.arachnids_count, wildlife_regions.arachnids_count),
              fish_count=GREATEST(EXCLUDED.fish_count, wildlife_regions.fish_count),
              mollusks_count=GREATEST(EXCLUDED.mollusks_count, wildlife_regions.mollusks_count),
              crustaceans_count=GREATEST(EXCLUDED.crustaceans_count, wildlife_regions.crustaceans_count),
              invertebrates_count=EXCLUDED.invertebrates_count,
              fungi_count=GREATEST(EXCLUDED.fungi_count, wildlife_regions.fungi_count),
              flora_count=GREATEST(EXCLUDED.flora_count, wildlife_regions.flora_count),
              microbes_algae_count=EXCLUDED.microbes_algae_count;
        """, (
            slug, name, ctr, sub, json.dumps(bbox), rc.get("total_species", 0),
            rc.get("animals_count", 0), rc.get("bats_count", 0), rc.get("birds_count", 0), rc.get("insects_count", 0),
            rc.get("reptiles_count", 0), rc.get("amphibians_count", 0), rc.get("arachnids_count", 0), rc.get("fish_count", 0),
            rc.get("mollusks_count", 0), rc.get("crustaceans_count", 0), rc.get("invertebrates_count", 0),
            rc.get("fungi_count", 0), rc.get("flora_count", 0), rc.get("microbes_algae_count", 0),
        ))
    conn.commit()
    print(f"  Upserted {len(GLOBAL_REGIONS)} global wildlife_regions", flush=True)

    # 2) Staging tables (UNLOGGED)
    cur.execute("""
        DROP TABLE IF EXISTS public._stg_species_catalog;
        DROP TABLE IF EXISTS public._stg_region_species;
        DROP TABLE IF EXISTS public._stg_park_species;
        DROP TABLE IF EXISTS public._stg_park_updates;

        CREATE UNLOGGED TABLE public._stg_species_catalog (
          taxon_id int, common_name text, sci_name text, taxon_group text,
          kingdom text, phylum text, taxon_class text, taxon_order text, family text,
          iucn_status text, iucn_rank smallint,
          orig_photo_url text, photo_attr text, inat_url text,
          total_obs bigint, regions_count int
        );
        CREATE UNLOGGED TABLE public._stg_region_species (
          region_slug text, taxon_id int, common_name text, sci_name text,
          taxon_group text, iucn_status text, iucn_rank smallint,
          obs_count int, is_threatened boolean,
          photo_url text, photo_attr text, inat_url text
        );
        CREATE UNLOGGED TABLE public._stg_park_species (
          park_id int, taxon_id int, common_name text, sci_name text,
          taxon_group text, iucn_status text, obs_count int,
          photo_url text, photo_attr text, inat_url text
        );
        CREATE UNLOGGED TABLE public._stg_park_updates (
          park_id int, species_count int, threatened_count int,
          flags text, photo_url text, photo_attr text
        );
    """)
    conn.commit()

    def empty_to_null(row, idxs):
        for i in idxs:
            if row[i] == "":
                row[i] = None
        return row

    _csv_copy_from_tsv_gz(
        cur, "public._stg_species_catalog",
        ["taxon_id", "common_name", "sci_name", "taxon_group", "kingdom", "phylum", "taxon_class", "taxon_order", "family", "iucn_status", "iucn_rank", "orig_photo_url", "photo_attr", "inat_url", "total_obs", "regions_count"],
        os.path.join(PROC_DIR, "species_catalog.tsv.gz"),
        transform_fn=lambda r: r if len(r) == 16 else None,
        log_tag="species_catalog",
    )
    conn.commit()

    print("  Merging _stg_species_catalog -> public.species_catalog (preserving existing local_photo)...", flush=True)
    cur.execute("""
        INSERT INTO public.species_catalog (
          taxon_id, common_name, sci_name, taxon_group,
          kingdom, phylum, taxon_class, taxon_order, family,
          iucn_status, iucn_rank, orig_photo_url, photo_attr, inat_url,
          total_obs, regions_count
        )
        SELECT
          taxon_id, common_name, sci_name, taxon_group,
          nullif(kingdom,''), nullif(phylum,''), nullif(taxon_class,''), nullif(taxon_order,''), nullif(family,''),
          nullif(iucn_status,''), coalesce(iucn_rank, 4),
          nullif(orig_photo_url,''), nullif(photo_attr,''), inat_url,
          total_obs, regions_count
        FROM public._stg_species_catalog
        ON CONFLICT (taxon_id) DO UPDATE SET
          common_name = CASE WHEN EXCLUDED.common_name <> EXCLUDED.sci_name THEN EXCLUDED.common_name ELSE species_catalog.common_name END,
          sci_name = EXCLUDED.sci_name,
          taxon_group = EXCLUDED.taxon_group,
          kingdom = coalesce(EXCLUDED.kingdom, species_catalog.kingdom),
          phylum = coalesce(EXCLUDED.phylum, species_catalog.phylum),
          taxon_class = coalesce(EXCLUDED.taxon_class, species_catalog.taxon_class),
          taxon_order = coalesce(EXCLUDED.taxon_order, species_catalog.taxon_order),
          family = coalesce(EXCLUDED.family, species_catalog.family),
          iucn_status = CASE WHEN coalesce(EXCLUDED.iucn_rank,4) < coalesce(species_catalog.iucn_rank,4) THEN EXCLUDED.iucn_status ELSE coalesce(species_catalog.iucn_status, EXCLUDED.iucn_status) END,
          iucn_rank = LEAST(coalesce(EXCLUDED.iucn_rank,4), coalesce(species_catalog.iucn_rank,4)),
          orig_photo_url = CASE WHEN species_catalog.local_photo IS NOT NULL THEN species_catalog.orig_photo_url ELSE coalesce(EXCLUDED.orig_photo_url, species_catalog.orig_photo_url) END,
          photo_attr = CASE WHEN species_catalog.local_photo IS NOT NULL THEN species_catalog.photo_attr ELSE coalesce(EXCLUDED.photo_attr, species_catalog.photo_attr) END,
          total_obs = GREATEST(coalesce(EXCLUDED.total_obs,0), coalesce(species_catalog.total_obs,0)),
          regions_count = GREATEST(coalesce(EXCLUDED.regions_count,0), coalesce(species_catalog.regions_count,0));
    """)
    conn.commit()
    print(f"  species_catalog merged ({cur.rowcount:,} rows touched)", flush=True)

    _csv_copy_from_tsv_gz(
        cur, "public._stg_region_species",
        ["region_slug", "taxon_id", "common_name", "sci_name", "taxon_group", "iucn_status", "iucn_rank", "obs_count", "is_threatened", "photo_url", "photo_attr", "inat_url"],
        os.path.join(PROC_DIR, "region_species.tsv.gz"),
        transform_fn=lambda r: r if len(r) == 12 else None,
        log_tag="region_species",
    )
    conn.commit()

    print("  Merging _stg_region_species -> public.region_species...", flush=True)
    cur.execute("""
        INSERT INTO public.region_species (
          region_slug, taxon_id, common_name, sci_name, taxon_group,
          iucn_status, iucn_rank, obs_count, is_threatened, photo_url, photo_attr, inat_url
        )
        SELECT
          region_slug, taxon_id, common_name, sci_name, taxon_group,
          nullif(iucn_status,''), coalesce(iucn_rank, 4), obs_count, is_threatened,
          nullif(photo_url,''), nullif(photo_attr,''), inat_url
        FROM public._stg_region_species
        ON CONFLICT (region_slug, taxon_id) DO UPDATE SET
          common_name = CASE WHEN EXCLUDED.common_name <> EXCLUDED.sci_name THEN EXCLUDED.common_name ELSE region_species.common_name END,
          taxon_group = EXCLUDED.taxon_group,
          iucn_status = CASE WHEN coalesce(EXCLUDED.iucn_rank,4) < coalesce(region_species.iucn_rank,4) THEN EXCLUDED.iucn_status ELSE coalesce(region_species.iucn_status, EXCLUDED.iucn_status) END,
          iucn_rank = LEAST(coalesce(EXCLUDED.iucn_rank,4), coalesce(region_species.iucn_rank,4)),
          obs_count = GREATEST(EXCLUDED.obs_count, region_species.obs_count),
          is_threatened = EXCLUDED.is_threatened OR region_species.is_threatened,
          photo_url = CASE WHEN coalesce(region_species.photo_url,'') LIKE 'img/%' THEN region_species.photo_url ELSE coalesce(EXCLUDED.photo_url, region_species.photo_url) END,
          photo_attr = CASE WHEN coalesce(region_species.photo_url,'') LIKE 'img/%' THEN coalesce(nullif(region_species.photo_attr,''), EXCLUDED.photo_attr) ELSE coalesce(EXCLUDED.photo_attr, region_species.photo_attr) END;
    """)
    conn.commit()
    print(f"  region_species merged ({cur.rowcount:,} rows touched)", flush=True)

    _csv_copy_from_tsv_gz(
        cur, "public._stg_park_species",
        ["park_id", "taxon_id", "common_name", "sci_name", "taxon_group", "iucn_status", "obs_count", "photo_url", "photo_attr", "inat_url"],
        os.path.join(PROC_DIR, "park_species.tsv.gz"),
        transform_fn=lambda r: r if len(r) == 10 else None,
        log_tag="park_species",
    )
    conn.commit()

    print("  Merging _stg_park_species -> public.park_species...", flush=True)
    cur.execute("""
        INSERT INTO public.park_species (
          park_id, taxon_id, common_name, sci_name, taxon_group,
          iucn_status, obs_count, photo_url, photo_attr, inat_url
        )
        SELECT
          park_id, taxon_id, common_name, sci_name, taxon_group,
          nullif(iucn_status,''), obs_count, nullif(photo_url,''), nullif(photo_attr,''), inat_url
        FROM public._stg_park_species
        ON CONFLICT (park_id, taxon_id) DO UPDATE SET
          taxon_group = EXCLUDED.taxon_group,
          iucn_status = coalesce(EXCLUDED.iucn_status, park_species.iucn_status),
          obs_count = GREATEST(EXCLUDED.obs_count, park_species.obs_count),
          photo_url = CASE WHEN coalesce(park_species.photo_url,'') LIKE 'img/%' THEN park_species.photo_url ELSE coalesce(EXCLUDED.photo_url, park_species.photo_url) END,
          photo_attr = CASE WHEN coalesce(park_species.photo_url,'') LIKE 'img/%' THEN coalesce(nullif(park_species.photo_attr,''), EXCLUDED.photo_attr) ELSE coalesce(EXCLUDED.photo_attr, park_species.photo_attr) END;
    """)
    conn.commit()
    print(f"  park_species merged ({cur.rowcount:,} rows touched)", flush=True)

    _csv_copy_from_tsv_gz(
        cur, "public._stg_park_updates",
        ["park_id", "species_count", "threatened_count", "flags", "photo_url", "photo_attr"],
        os.path.join(PROC_DIR, "park_updates.tsv.gz"),
        transform_fn=lambda r: r if len(r) == 6 else None,
        log_tag="park_updates",
    )
    conn.commit()

    print("  Updating public.parks species counts, flagships & CC photos...", flush=True)
    cur.execute("""
        UPDATE public.parks p
        SET
          species_count = GREATEST(coalesce(p.species_count,0), u.species_count),
          threatened_count = GREATEST(coalesce(p.threatened_count,0), u.threatened_count),
          flagship = CASE
            WHEN coalesce(u.flags,'') = '' THEN coalesce(p.flagship, '{}'::text[])
            ELSE (SELECT array_agg(DISTINCT x ORDER BY x) FROM unnest(coalesce(p.flagship,'{}'::text[]) || string_to_array(u.flags, '|')) x WHERE x <> '')
          END,
          photo_url = coalesce(p.photo_url, nullif(u.photo_url,'')),
          photo_attr = CASE WHEN p.photo_url IS NULL AND nullif(u.photo_url,'') IS NOT NULL THEN nullif(u.photo_attr,'') ELSE p.photo_attr END
        FROM public._stg_park_updates u
        WHERE p.id = u.park_id;
    """)
    pk_updated = cur.rowcount
    conn.commit()
    print(f"  Updated {pk_updated:,} parks", flush=True)

    # Drop staging tables
    cur.execute("""
        DROP TABLE IF EXISTS public._stg_species_catalog;
        DROP TABLE IF EXISTS public._stg_region_species;
        DROP TABLE IF EXISTS public._stg_park_species;
        DROP TABLE IF EXISTS public._stg_park_updates;
    """)
    conn.commit()

    # Enforce strict CC/PD photo licence rule & propagate local WebP paths
    print("  Enforcing public.wl_free() & propagating local WebPs...", flush=True)
    cur.execute("""
        UPDATE public.species_catalog SET local_photo=null, orig_photo_url=null
          WHERE (local_photo IS NOT NULL OR orig_photo_url IS NOT NULL) AND NOT public.wl_free(photo_attr);
        UPDATE public.region_species SET photo_url=null WHERE photo_url IS NOT NULL AND NOT public.wl_free(photo_attr);
        UPDATE public.park_species   SET photo_url=null WHERE photo_url IS NOT NULL AND NOT public.wl_free(photo_attr);
        UPDATE public.parks SET photo_url=null, photo_attr=null WHERE photo_url IS NOT NULL AND NOT public.wl_free(photo_attr);

        UPDATE public.region_species r SET photo_url=s.local_photo, photo_attr=s.photo_attr
          FROM public.species_catalog s
          WHERE s.taxon_id=r.taxon_id AND s.local_photo IS NOT NULL AND public.wl_free(s.photo_attr)
            AND (r.photo_url IS NULL OR r.photo_url <> s.local_photo);
        UPDATE public.park_species r SET photo_url=s.local_photo, photo_attr=s.photo_attr
          FROM public.species_catalog s
          WHERE s.taxon_id=r.taxon_id AND s.local_photo IS NOT NULL AND public.wl_free(s.photo_attr)
            AND (r.photo_url IS NULL OR r.photo_url <> s.local_photo);
    """)
    conn.commit()

    # Build performance indexes
    print("  Creating fast BTREE & pg_trgm indexes...", flush=True)
    write_status(stage="indexing", current_file="postgres indexes")
    idx_sqls = [
        "CREATE INDEX IF NOT EXISTS species_catalog_grp_iucn_idx ON public.species_catalog (taxon_group, iucn_rank, total_obs DESC);",
        "CREATE INDEX IF NOT EXISTS species_catalog_iucn_obs_idx ON public.species_catalog (iucn_rank, total_obs DESC);",
        "CREATE INDEX IF NOT EXISTS species_catalog_common_trgm_idx ON public.species_catalog USING gin (common_name gin_trgm_ops);",
        "CREATE INDEX IF NOT EXISTS species_catalog_sci_trgm_idx ON public.species_catalog USING gin (sci_name gin_trgm_ops);",
        "CREATE INDEX IF NOT EXISTS region_species_reg_grp_iucn_idx ON public.region_species (region_slug, taxon_group, iucn_rank, obs_count DESC);",
        "CREATE INDEX IF NOT EXISTS region_species_reg_iucn_idx ON public.region_species (region_slug, iucn_rank, obs_count DESC);",
        "CREATE INDEX IF NOT EXISTS region_species_common_trgm_idx ON public.region_species USING gin (common_name gin_trgm_ops);",
        "CREATE INDEX IF NOT EXISTS region_species_sci_trgm_idx ON public.region_species USING gin (sci_name gin_trgm_ops);",
    ]
    for sql in idx_sqls:
        t1 = time.time()
        cur.execute(sql)
        conn.commit()
        print(f"    idx ok ({time.time()-t1:.1f}s): {sql.split('ON')[0].strip()}", flush=True)

    cur.execute("""
        ANALYZE public.species_catalog;
        ANALYZE public.region_species;
        ANALYZE public.park_species;
        ANALYZE public.wildlife_regions;
        ANALYZE public.parks;
        DO $$ BEGIN
          IF to_regclass('public.wildlife_stats_mv') IS NOT NULL THEN
            REFRESH MATERIALIZED VIEW public.wildlife_stats_mv;
          END IF;
        END $$;
    """)
    conn.commit()

    cur.execute("SELECT count(*), count(*) FILTER (WHERE total_obs > 0) FROM public.species_catalog;")
    u_tot, o_tot = cur.fetchone()
    cur.execute("SELECT count(*) FROM public.parks WHERE coalesce(species_count,0) > 0;")
    pk_tot = cur.fetchone()[0]
    conn.close()
    print(f"[Stage C] COMPLETE in {time.time()-t0:.1f}s: unique_species={u_tot:,}, observed={o_tot:,}, parks_with_species={pk_tot:,}", flush=True)
    write_status(unique_species=u_tot, observed_species=o_tot, parks_with_species=pk_tot)


# ---------- Stage D: 64-Thread Local WebP Cache Top-Up ----------
def fetch_webp_one(item):
    tid, url = item
    dst = os.path.join(IMG_DIR, f"{tid}.webp")
    if os.path.exists(dst) and os.path.getsize(dst) > 400:
        return tid, "skip"
    for att in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=18) as r:
                raw = r.read()
            im = Image.open(BytesIO(raw)).convert("RGB")
            if im.width > 420:
                nh = max(1, int(im.height * 420 / im.width))
                im = im.resize((420, nh), Image.LANCZOS)
            tmp = dst + ".tmp"
            im.save(tmp, "WEBP", quality=74, method=4)
            os.replace(tmp, dst)
            return tid, "ok"
        except Exception:
            if att == 0:
                time.sleep(0.3)
    return tid, "fail"


def stage_webp(top_n):
    if top_n <= 0:
        return
    t0 = time.time()
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=PW)
    cur = conn.cursor()
    cur.execute("""
        SELECT taxon_id, orig_photo_url
        FROM public.species_catalog
        WHERE local_photo IS NULL
          AND orig_photo_url IS NOT NULL
          AND orig_photo_url LIKE 'https://inaturalist-open-data.s3.amazonaws.com/photos/%%'
          AND public.wl_free(photo_attr)
        ORDER BY iucn_rank ASC, total_obs DESC
        LIMIT %s;
    """, (top_n,))
    items = cur.fetchall()
    print(f"[Stage D] Caching top {len(items):,} global species photos to local WebP (64 threads)...", flush=True)
    write_status(stage="webp", current_file="s3 -> webp", webp_done=0, webp_total=len(items), pct=0.0)
    if not items:
        conn.close()
        return

    ok = skip = fail = done = 0
    saved_ids = []
    with ThreadPoolExecutor(64) as ex:
        futs = [ex.submit(fetch_webp_one, it) for it in items]
        for fut in as_completed(futs):
            tid, st = fut.result()
            done += 1
            if st == "ok":
                ok += 1
                saved_ids.append(tid)
            elif st == "skip":
                skip += 1
                saved_ids.append(tid)
            else:
                fail += 1
            if done % 500 == 0 or done == len(items):
                el = max(0.5, time.time() - t0)
                pct = 100.0 * done / len(items)
                write_status(webp_done=done, webp_total=len(items), pct=round(pct, 1), speed_mbps=round(done / el, 1))
                print(f"  [webp] {done:,}/{len(items):,} ({pct:.1f}%) ok={ok:,} skip={skip:,} fail={fail:,} · {done/el:.1f} img/s", flush=True)

    if saved_ids:
        cur.execute("""
            UPDATE public.species_catalog
            SET local_photo = 'img/' || taxon_id || '.webp'
            WHERE taxon_id = ANY(%s) AND public.wl_free(photo_attr);
        """, (saved_ids,))
        u_cat = cur.rowcount
        cur.execute("""
            UPDATE public.region_species rs
            SET photo_url = sc.local_photo, photo_attr = coalesce(nullif(sc.photo_attr,''), rs.photo_attr)
            FROM public.species_catalog sc
            WHERE rs.taxon_id = sc.taxon_id AND sc.taxon_id = ANY(%s) AND sc.local_photo IS NOT NULL AND public.wl_free(sc.photo_attr);
        """, (saved_ids,))
        u_reg = cur.rowcount
        cur.execute("""
            UPDATE public.park_species ps
            SET photo_url = sc.local_photo, photo_attr = coalesce(nullif(sc.photo_attr,''), ps.photo_attr)
            FROM public.species_catalog sc
            WHERE ps.taxon_id = sc.taxon_id AND sc.taxon_id = ANY(%s) AND sc.local_photo IS NOT NULL AND public.wl_free(sc.photo_attr);
        """, (saved_ids,))
        u_pk = cur.rowcount
        cur.execute("""
            DO $$ BEGIN
              IF to_regclass('public.wildlife_stats_mv') IS NOT NULL THEN
                REFRESH MATERIALIZED VIEW public.wildlife_stats_mv;
              END IF;
            END $$;
        """)
        conn.commit()
        print(f"  [webp DB] synced species_catalog={u_cat:,}, region_species={u_reg:,}, park_species={u_pk:,}", flush=True)
    conn.close()
    print(f"[Stage D] COMPLETE in {time.time()-t0:.1f}s (ok={ok:,}, skip={skip:,}, fail={fail:,})", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="all", choices=["all", "download", "process", "load", "webp"])
    ap.add_argument("--streams", type=int, default=48)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--webp-top", type=int, default=15000)
    args = ap.parse_args()

    try:
        if args.stage in ("all", "download"):
            stage_download(args.streams)
        if args.stage in ("all", "process"):
            stage_process(args.workers)
        if args.stage in ("all", "load"):
            stage_load()
        if args.stage in ("all", "webp"):
            stage_webp(args.webp_top)
        write_status(state="done", stage="done", pct=100.0, eta_s=0)
        print(f"=== GLOBAL WILDLIFE IMPORT DONE in {time.time()-T0:.0f}s ===", flush=True)
    except Exception as e:
        write_status(state="error", error=str(e))
        raise


if __name__ == "__main__":
    main()
