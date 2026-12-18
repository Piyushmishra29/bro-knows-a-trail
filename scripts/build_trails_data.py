#!/usr/bin/env python3
"""
Convert KML trail maps in maps/*.kml into compact GeoJSON + collection metadata
in public/data/ for the 3D WebGL map explorer.
"""

import json
import math
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAPS_DIR = ROOT / "maps"
OUT_DIR = ROOT / "public" / "data"

KML_NS = {"k": "http://www.opengis.net/kml/2.2"}

COLLECTIONS = [
    {
        "id": "all-trails",
        "file": "all-trails.kml",
        "title": "All India & Scouted",
        "shortTitle": "India + Scouted",
        "subtitle": "Scouted spots around Bengaluru + 12 state & Himalayan layers",
        "center": [77.5946, 12.9716],
        "zoom": 7.5,
        "pitch": 58,
        "bearing": -18,
    },
    {
        "id": "nepal-treks",
        "file": "nepal-treks.kml",
        "title": "Nepal Himalayas",
        "shortTitle": "Nepal",
        "subtitle": "Everest, Annapurna, Manaslu, Langtang, Dolpo & Kanchenjunga",
        "center": [84.9, 28.15],
        "zoom": 7.2,
        "pitch": 62,
        "bearing": 12,
    },
    {
        "id": "sri-lanka",
        "file": "sri-lanka.kml",
        "title": "Sri Lanka",
        "shortTitle": "Sri Lanka",
        "subtitle": "Hill country, Knuckles, Ella, waterfalls & surf coasts",
        "center": [80.65, 7.45],
        "zoom": 8.2,
        "pitch": 54,
        "bearing": -10,
    },
    {
        "id": "dehradun-treks",
        "file": "dehradun-treks.kml",
        "title": "Dehradun 100 km",
        "shortTitle": "Dehradun",
        "subtitle": "Mussoorie, Rishikesh, Dhanaulti, Chakrata & Nag Tibba",
        "center": [78.15, 30.42],
        "zoom": 9.3,
        "pitch": 62,
        "bearing": 20,
    },
    {
        "id": "bagdogra-treks",
        "file": "bagdogra-treks.kml",
        "title": "Bagdogra & Sikkim",
        "shortTitle": "Sikkim",
        "subtitle": "Darjeeling, Sandakphu, Kalimpong, Dzongri & Goecha La",
        "center": [88.35, 27.18],
        "zoom": 9.0,
        "pitch": 60,
        "bearing": -15,
    },
    {
        "id": "mysore-weekend",
        "file": "mysore-weekend.kml",
        "title": "Mysore Weekend",
        "shortTitle": "Mysore",
        "subtitle": "Hills, forts, rivers & forests within 85 km of Mysore",
        "center": [76.64, 12.3],
        "zoom": 9.3,
        "pitch": 55,
        "bearing": -12,
    },
]

COUNT_SUFFIX_RE = re.compile(r"\s*\(\d+(?:\s+(?:places|paths|trail lines|lines))?(?:,\s*\d+\s+(?:places|paths|trail lines|lines))?\)\s*$", re.I)
ELEV_RE = re.compile(r"(\d{3,4})\s*m\b")
DIST_RE = re.compile(r"(\d+(?:\.\d+)?)\s*km\b", re.I)


def clean_folder_name(name: str) -> str:
    cleaned = COUNT_SUFFIX_RE.sub("", name.strip())
    return re.sub(r"\s+", " ", cleaned).strip()


def haversine_km(coords: list[list[float]]) -> float:
    if len(coords) < 2:
        return 0.0
    total = 0.0
    r = 6371.0
    for i in range(1, len(coords)):
        lon1, lat1 = math.radians(coords[i - 1][0]), math.radians(coords[i - 1][1])
        lon2, lat2 = math.radians(coords[i][0]), math.radians(coords[i][1])
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        total += 2 * r * math.asin(math.sqrt(a))
    return round(total, 2)


def parse_coords_text(text: str) -> list[list[float]]:
    pts: list[list[float]] = []
    for token in text.strip().split():
        parts = token.split(",")
        if len(parts) >= 2:
            try:
                lon = round(float(parts[0]), 5)
                lat = round(float(parts[1]), 5)
                pts.append([lon, lat])
            except ValueError:
                continue
    return pts


def classify_feature(name: str, desc: str, is_line: bool, region: str) -> str:
    if is_line:
        return "trail"
    blob = f"{name} {desc} {region}".lower()
    if any(k in blob for k in ("waterfall", "falls", "jalapatha", "cascade", "jhora")):
        return "waterfall"
    if any(k in blob for k in ("fort", "kote", "gad", "durg", "citadel")):
        return "fort"
    if any(k in blob for k in ("pass", " la ", "la,", "col", "khal")):
        return "pass"
    if any(k in blob for k in ("lake", "tal", "tso", "kere", "pond", "reservoir")):
        return "lake"
    if any(k in blob for k in ("viewpoint", "view point", "sunset", "sunrise", "scenic")):
        return "viewpoint"
    if any(k in blob for k in ("cave", "gufa")):
        return "cave"
    if any(k in blob for k in ("beach", "surf", "cove", "bay")):
        return "beach"
    if any(k in blob for k in ("camp", "hut", "shelter", "basecamp")):
        return "camp"
    if any(k in blob for k in ("peak", "betta", "hill", "mountain", "summit", "ridge", "konda", "mudi", "giri", "parvat", "top")):
        return "peak"
    return "spot"


def extract_elevation(desc: str, raw_coords_text: str) -> int | None:
    m = ELEV_RE.search(desc)
    if m:
        val = int(m.group(1))
        if 50 <= val <= 8849:
            return val
    first_token = raw_coords_text.strip().split()[:1]
    if first_token:
        parts = first_token[0].split(",")
        if len(parts) >= 3:
            try:
                z = float(parts[2])
                if 10 <= z <= 8849:
                    return int(round(z))
            except ValueError:
                pass
    return None


def walk_folder(folder_el, trail_path: list[str], features: list[dict], region_counts: dict[str, int], idx_counter: list[int]):
    fname = clean_folder_name(folder_el.findtext("k:name", "", KML_NS))
    current_path = trail_path + ([fname] if fname else [])

    for pm in folder_el.findall("k:Placemark", KML_NS):
        name = re.sub(r"\s+", " ", (pm.findtext("k:name", "", KML_NS) or "").strip())
        if not name:
            continue
        desc = re.sub(r"\s+", " ", (pm.findtext("k:description", "", KML_NS) or "").strip())
        # Strip HTML tags if any
        desc = re.sub(r"<[^>]+>", " ", desc).strip()

        scouted = any("places to explore" in p.lower() for p in current_path)
        region = current_path[-1] if current_path else "General"
        if len(current_path) >= 2 and current_path[0].lower().startswith("new trails"):
            region = current_path[1]
        elif len(current_path) >= 2 and ("treks and peaks" in current_path[0].lower() or "trails and spots" in current_path[0].lower()):
            region = current_path[1]

        pt_el = pm.find(".//k:Point/k:coordinates", KML_NS)
        line_el = pm.find(".//k:LineString/k:coordinates", KML_NS)

        if line_el is not None and line_el.text:
            coords = parse_coords_text(line_el.text)
            if len(coords) < 2:
                continue
            dist_km = haversine_km(coords)
            if dist_km == 0:
                m_dist = DIST_RE.search(f"{name} {desc}")
                if m_dist:
                    dist_km = float(m_dist.group(1))
            category = "trail"
            geometry = {"type": "LineString", "coordinates": coords}
            elev = extract_elevation(desc, line_el.text)
            center = coords[len(coords) // 2]
        elif pt_el is not None and pt_el.text:
            coords = parse_coords_text(pt_el.text)
            if not coords:
                continue
            dist_km = None
            category = classify_feature(name, desc, False, region)
            geometry = {"type": "Point", "coordinates": coords[0]}
            elev = extract_elevation(desc, pt_el.text)
            center = coords[0]
        else:
            continue

        idx_counter[0] += 1
        region_counts[region] = region_counts.get(region, 0) + 1

        props = {
            "id": idx_counter[0],
            "name": name,
            "category": category,
            "region": region,
            "scouted": scouted,
            "center": center,
        }
        if desc:
            props["desc"] = desc[:240]
        if elev is not None:
            props["elev"] = elev
        if dist_km is not None:
            props["distKm"] = dist_km

        features.append({
            "type": "Feature",
            "geometry": geometry,
            "properties": props,
        })

    for sub in folder_el.findall("k:Folder", KML_NS):
        walk_folder(sub, current_path, features, region_counts, idx_counter)


def build_collection(col: dict) -> dict:
    kml_path = MAPS_DIR / col["file"]
    tree = ET.parse(kml_path)
    root = tree.getroot()
    doc = root.find("k:Document", KML_NS)

    features: list[dict] = []
    region_counts: dict[str, int] = {}
    idx_counter = [0]

    if doc is not None:
        for folder in doc.findall("k:Folder", KML_NS):
            walk_folder(folder, [], features, region_counts, idx_counter)
        # Also catch any top-level Placemarks outside folders
        for pm in doc.findall("k:Placemark", KML_NS):
            pass

    out_path = OUT_DIR / f"{col['id']}.geojson"
    geojson = {"type": "FeatureCollection", "features": features}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(geojson, f, separators=(",", ":"), ensure_ascii=False)

    pts_count = sum(1 for feat in features if feat["geometry"]["type"] == "Point")
    lines_count = sum(1 for feat in features if feat["geometry"]["type"] == "LineString")
    scouted_count = sum(1 for feat in features if feat["properties"].get("scouted"))
    top_regions = [
        {"name": k, "count": v}
        for k, v in sorted(region_counts.items(), key=lambda kv: -kv[1])
    ]

    size_mb = round(out_path.stat().st_size / (1024 * 1024), 2)
    print(f"Built {col['id']}.geojson: {len(features)} features ({pts_count} pts, {lines_count} lines, {scouted_count} scouted) -> {size_mb} MB")

    return {
        "id": col["id"],
        "title": col["title"],
        "shortTitle": col["shortTitle"],
        "subtitle": col["subtitle"],
        "center": col["center"],
        "zoom": col["zoom"],
        "pitch": col["pitch"],
        "bearing": col["bearing"],
        "stats": {
            "total": len(features),
            "points": pts_count,
            "trails": lines_count,
            "scouted": scouted_count,
        },
        "regions": top_regions,
    }


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    meta = []
    for col in COLLECTIONS:
        if (MAPS_DIR / col["file"]).exists():
            meta.append(build_collection(col))
    with open(OUT_DIR / "collections.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    print("Wrote collections.json")


if __name__ == "__main__":
    main()
