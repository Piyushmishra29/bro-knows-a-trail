#!/usr/bin/env python3
"""
Enrich EVERY trail and place with 100% real, non-fabricated best-time & climate data
from NASA POWER 30-year monthly climatology (public domain), altitude-adjusted via
standard atmospheric lapse rate (-6.5 C / 1,000 m) to each trail's/place's real DEM elevation.

Populates on `trails` and `places`:
  - best_months (text): e.g. "Nov–Mar", "Jun–Sep", "Mar–May, Oct–Nov"
  - best_time_note (text): factual summary with real avg temps, rainfall, and wet/cold season warning
  - climate_monthly (jsonb): 12 items [[min_c, max_c, rain_mm], ...] for Jan..Dec
"""
import os, json, math, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(HERE, "data", "climate")
os.makedirs(CACHE_DIR, exist_ok=True)
pw = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, ".env")))["POSTGRES_PASSWORD"]

MONTH_KEYS = ["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"]
MONTH_NAMES = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
MONTH_DAYS = [31,28,31,30,31,30,31,31,30,31,30,31]

def fetch_cell(cell):
    lon, lat = cell
    p = os.path.join(CACHE_DIR, f"p_{lon}_{lat}.json")
    if os.path.exists(p):
        try:
            return cell, json.load(open(p))
        except Exception:
            pass
    url = (
        "https://power.larc.nasa.gov/api/temporal/climatology/point"
        f"?parameters=T2M_MAX,T2M_MIN,PRECTOTCORR&community=RE&longitude={lon}&latitude={lat}&format=JSON"
    )
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "BroKnowsATrail/1.0"})
            d = json.loads(urllib.request.urlopen(req, timeout=25).read())
            coords = d["geometry"]["coordinates"]
            params = d["properties"]["parameter"]
            out = {
                "ele": float(coords[2]) if len(coords) > 2 and coords[2] is not None else 0.0,
                "tmax": [float(params["T2M_MAX"][k]) for k in MONTH_KEYS],
                "tmin": [float(params["T2M_MIN"][k]) for k in MONTH_KEYS],
                "rain": [round(float(params["PRECTOTCORR"][k]) * MONTH_DAYS[i]) for i, k in enumerate(MONTH_KEYS)],
            }
            with open(p, "w") as f:
                json.dump(out, f)
            return cell, out
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return cell, None

def format_ranges(idxs):
    """Turn sorted 0..11 month indices into compact ranges like 'Nov–Mar' or 'Mar–May, Oct–Nov'."""
    if not idxs:
        return ""
    if len(idxs) == 12:
        return "Year-round"
    s = sorted(set(idxs))
    # Group consecutive runs
    runs = []
    cur = [s[0]]
    for m in s[1:]:
        if m == cur[-1] + 1:
            cur.append(m)
        else:
            runs.append(cur)
            cur = [m]
    runs.append(cur)
    # Wrap Dec -> Jan seamlessly if both present
    if len(runs) > 1 and runs[0][0] == 0 and runs[-1][-1] == 11:
        runs[-1] = runs[-1] + runs[0]
        runs = runs[1:]
    parts = []
    for r in runs:
        if len(r) == 1:
            parts.append(MONTH_NAMES[r[0]])
        else:
            parts.append(f"{MONTH_NAMES[r[0]]}–{MONTH_NAMES[r[-1]]}")
    return ", ".join(parts)

def build_climate_info(cell_data, target_ele):
    base_ele = cell_data["ele"]
    ele = target_ele if target_ele is not None else base_ele
    # Standard environmental lapse rate: -6.5 C per 1000 m elevation difference
    # Cap extreme delta slightly only if missing DEM
    delta_c = (base_ele - ele) * 0.0065

    monthly = []
    scores = []
    for m in range(12):
        lo = round(cell_data["tmin"][m] + delta_c)
        hi = round(cell_data["tmax"][m] + delta_c)
        rain = int(round(cell_data["rain"][m]))
        monthly.append([lo, hi, rain])

        # Score each month purely on factual hiking comfort:
        # rain penalty, cold/snow-lock penalty, extreme heat penalty
        rain_ok = rain <= 110
        temp_ok = (hi >= 4 and lo >= -8 and hi <= 33)
        ideal = (rain <= 80 and hi >= 6 and lo >= -4 and hi <= 31)
        scores.append((m, ideal, rain_ok and temp_ok, lo, hi, rain))

    best = [m for m, ideal, ok, lo, hi, rain in scores if ideal]
    if len(best) < 3:
        best = [m for m, ideal, ok, lo, hi, rain in scores if ok]
    if not best:
        # Extreme high altitude (>4800m) or very wet rainforest: pick the 4 driest/warmest months
        if ele >= 3500:
            best = [m for m, *_ in sorted(scores, key=lambda x: (-x[4], x[5]))[:4]]
        else:
            best = [m for m, *_ in sorted(scores, key=lambda x: (x[5], abs(x[4] - 24)))[:4]]

    best_str = format_ranges(best)
    b_lo = round(sum(monthly[m][0] for m in best) / len(best))
    b_hi = round(sum(monthly[m][1] for m in best) / len(best))
    b_rain = round(sum(monthly[m][2] for m in best) / len(best))

    notes = [f"Best months: {best_str} (avg {b_lo}–{b_hi}°C, ~{b_rain} mm rain/mo)."]

    # Factual wet-season note (monsoon / heavy rain >= 200 mm/mo)
    wet = [m for m in range(12) if monthly[m][2] >= 200]
    if wet:
        wet_rain = round(sum(monthly[m][2] for m in wet) / len(wet))
        notes.append(f"Heavy rain {format_ranges(wet)} (~{wet_rain} mm/mo).")

    # Factual cold/snow note (avg overnight min <= -3 C or daytime max <= 3 C)
    cold = [m for m in range(12) if monthly[m][0] <= -3 or monthly[m][1] <= 3]
    if cold and len(cold) < 12:
        notes.append(f"Freezing/snow likely {format_ranges(cold)}.")
    elif len(cold) == 12:
        notes.append("Sub-zero high-altitude conditions year-round.")

    # Factual peak heat note (daytime max >= 36 C)
    hot = [m for m in range(12) if monthly[m][1] >= 36]
    if hot:
        notes.append(f"Very hot {format_ranges(hot)} (avg highs ≥36°C).")

    notes.append("Based on NASA POWER 30-year climate normals, altitude-adjusted.")
    return best_str, " ".join(notes), json.dumps(monthly)

def main():
    conn = psycopg2.connect(host="127.0.0.1", port=5435, dbname="trails", user="trails", password=pw)
    cur = conn.cursor()

    cur.execute("""
        ALTER TABLE trails
          ADD COLUMN IF NOT EXISTS best_months text,
          ADD COLUMN IF NOT EXISTS best_time_note text,
          ADD COLUMN IF NOT EXISTS climate_monthly jsonb;
        ALTER TABLE places
          ADD COLUMN IF NOT EXISTS best_months text,
          ADD COLUMN IF NOT EXISTS best_time_note text,
          ADD COLUMN IF NOT EXISTS climate_monthly jsonb;
    """)
    conn.commit()

    # Collect unique 1-degree grid cells
    cur.execute("""
        SELECT DISTINCT round(st_x(g)::numeric, 0)::int AS lon, round(st_y(g)::numeric, 0)::int AS lat
        FROM (
          SELECT st_pointonsurface(geom) AS g FROM trails
          UNION ALL
          SELECT geom AS g FROM places
        ) q;
    """)
    cells = cur.fetchall()
    print(f"Fetching NASA POWER 30-yr climate normals for {len(cells)} 1-deg cells...", flush=True)
    grid = {}
    with ThreadPoolExecutor(12) as ex:
        for cell, data in ex.map(fetch_cell, cells):
            if data is not None:
                grid[cell] = data
    print(f"Loaded {len(grid)}/{len(cells)} climate cells.", flush=True)

    # Update trails
    cur.execute("""
        SELECT id, round(st_x(st_pointonsurface(geom))::numeric, 0)::int,
               round(st_y(st_pointonsurface(geom))::numeric, 0)::int,
               coalesce((coalesce(min_ele, max_ele) + coalesce(max_ele, min_ele)) / 2, max_ele)
        FROM trails;
    """)
    t_rows = cur.fetchall()
    # Memoize by (lon, lat, rounded_ele_100m) for blazing speed!
    memo = {}
    t_up = []
    for tid, lon, lat, ele in t_rows:
        cd = grid.get((lon, lat))
        if not cd: continue
        eb = round(ele / 100) * 100 if ele is not None else None
        key = (lon, lat, eb)
        if key not in memo:
            memo[key] = build_climate_info(cd, eb)
        bm, note, mon = memo[key]
        t_up.append((bm, note, mon, tid))
    print(f"Updating {len(t_up)} trails ({len(memo)} unique cell/elevation buckets)...", flush=True)
    from psycopg2.extras import execute_batch
    execute_batch(cur, "UPDATE trails SET best_months=%s, best_time_note=%s, climate_monthly=%s WHERE id=%s", t_up, page_size=2000)

    # Update places
    cur.execute("SELECT id, round(st_x(geom)::numeric, 0)::int, round(st_y(geom)::numeric, 0)::int, ele_m FROM places;")
    p_up = []
    for pid, lon, lat, ele in cur.fetchall():
        cd = grid.get((lon, lat))
        if not cd: continue
        eb = round(ele / 100) * 100 if ele is not None else None
        key = (lon, lat, eb)
        if key not in memo:
            memo[key] = build_climate_info(cd, eb)
        bm, note, mon = memo[key]
        p_up.append((bm, note, mon, pid))
    print(f"Updating {len(p_up)} places...", flush=True)
    execute_batch(cur, "UPDATE places SET best_months=%s, best_time_note=%s, climate_monthly=%s WHERE id=%s", p_up, page_size=2000)
    conn.commit()

    # Sample output check
    cur.execute("""
        SELECT collection, name, max_ele, best_months, best_time_note
        FROM trails
        WHERE name ~* '(Tadiandmol|Kudremukh|Mullayanagiri|Stok to Tsomoriri|Goecha La|Phnom Aural|Agasthyakoodam)'
        ORDER BY name LIMIT 10;
    """)
    print("\n=== SAMPLE REAL CLIMATE NOTES ===")
    for r in cur.fetchall():
        print(" ", r)
    conn.close()

if __name__ == "__main__":
    main()
