# Contributing to Bro Knows A Trail

Welcome! This project is intentionally lightweight: **no Node bundler, no React, no build step** on the frontend, paired with a straightforward **PostGIS + PostgREST + `pg_tileserv` + Nginx** backend in Docker. Every map, canvas wave engine, harmonic tide synthesizer, and SSR SEO template lives directly in source files you can inspect, edit, and refresh immediately in your browser.

---

## Ways to Contribute

| Area | What helps most | Starting files |
|---|---|---|
| **Surf spots & local notes** | Missing Indian or Sri Lankan breaks, accurate facing orientation (`face`), best swell direction (`swell`), tide preference, and seasonal local tips | [`db/web/surf/spots.js`](db/web/surf/spots.js) |
| **Trail fixes & places** | Missing named trails, peak/town coordinates, typo fixes in regional names, or new KML/GPX overlays | [`db/extra_places.csv`](db/extra_places.csv), [`db/osm_paths.sh`](db/osm_paths.sh), [`maps/`](maps/) |
| **Frontend UI & visualizations** | Accessibility (`aria-*`, keyboard nav), `prefers-reduced-motion` parity, mobile `390×844` layout polish, and canvas/SVG chart enhancements | [`db/web/`](db/web/), [`db/web/surf/`](db/web/surf/), [`db/web/trips/`](db/web/trips/) |
| **Ocean & tide modeling** | Better spot-level TPXO/harmonics calibration, swell refraction scoring tweaks, or Open-Meteo fallback handling | [`db/web/surf/oceanmap.js`](db/web/surf/oceanmap.js), [`db/web/surf/surf.js`](db/web/surf/surf.js), [`db/web/surf/waves.js`](db/web/surf/waves.js) |
| **SQL APIs, MVT tiles & SEO** | Faster PostGIS queries, new `api.*` RPCs, enriched `/trail/<id>` or `/region/<slug>` SSR snippets | [`db/api.sql`](db/api.sql), [`db/api_sparks.sql`](db/api_sparks.sql), [`db/seo.sql`](db/seo.sql) |
| **Documentation & guides** | Region guides, developer how-tos, diagrams, and bug reproductions | [`README.md`](README.md), [`CONTRIBUTING.md`](CONTRIBUTING.md) |

---

## Local Development Setup

### Prerequisites
- **Docker** & **Docker Compose** (v2+)
- **Python 3.10+** (only needed when running pipeline ingestion/enrichment scripts such as `load.py`, `elev.py`, or `photos.py`, or Playwright verification scripts)
- **Git**

### 1. Start the local stack

```bash
git clone https://github.com/Piyushmishra29/bro-knows-a-trail.git
cd bro-knows-a-trail/db
docker compose up -d
```

Services started by [`db/docker-compose.yml`](db/docker-compose.yml):

| Service | Local URL / Port | Purpose |
|---|---|---|
| `web` (Nginx Alpine) | [`http://localhost:8796`](http://localhost:8796) | Serves [`db/web/`](db/web/) live (`./web:/usr/share/nginx/html:ro`) + proxies `/api/` and `/tiles/` |
| `dbview` (`pgweb`) | [`http://localhost:8797`](http://localhost:8797) | Browser GUI to inspect PostGIS tables and run ad-hoc SQL |
| `db` (`postgis/postgis:17-3.5`) | `127.0.0.1:5435` | PostgreSQL 17 + PostGIS 3.5 database |
| `api` (`postgrest/postgrest:v12.2.3`) | Internal port `3000` (proxied at `/api/`) | Auto-REST + RPCs over the `api` schema |
| `tiles` (`pramsey/pg_tileserv:latest`) | Internal port `7800` (proxied at `/tiles/`) | Vector MVT tiles over `api` spatial tables/functions |

> [!TIP]
> Nginx mounts `./web:/usr/share/nginx/html:ro` and `./nginx.conf:/etc/nginx/conf.d/default.conf:ro`. **No rebuild is ever required for frontend edits** — save your HTML, CSS, or JS file and reload [`http://localhost:8796`](http://localhost:8796).

### 2. Reloading SQL / schema changes

When you edit [`db/api.sql`](db/api.sql), [`db/api_sparks.sql`](db/api_sparks.sql), or [`db/seo.sql`](db/seo.sql), apply the SQL to the running Postgres container and notify PostgREST to reload its schema cache:

```bash
cd bro-knows-a-trail/db
docker compose exec -T db psql -U postgres -d trails -f /dev/stdin < api.sql
docker compose restart api tiles
```

*(Note: [`db/api.sql`](db/api.sql) ends with `notify pgrst, 'reload schema';`, and restarting `api` and `tiles` ensures both PostgREST and `pg_tileserv` pick up new functions and layers cleanly.)*

### 3. Running the full data pipeline (optional)

If you are working on ingestion or elevation/photo enrichment rather than UI/API changes, see [`db/build.sh`](db/build.sh) for the canonical step order:

```bash
cd bro-knows-a-trail/db
./build.sh
```

[`db/build.sh`](db/build.sh) executes `load.py` → `extra.sql` → optional `osm_paths.sh` (`$OSM_DIR`) → `merge_named.sql` → `elev.py && photos.py` → `api.sql` → `api_sparks.sql` → restarts `tiles`, `api`, and `web`.

---

## Coding Conventions & Guardrails

### Frontend (Vanilla JS, HTML, CSS)
- **Zero-build ESM / classic scripts:** Do not introduce `package.json`, bundlers, TypeScript build steps, or third-party CSS frameworks without strong justification. Keep external dependencies pinned to exact versions or lightweight CDN/vendored assets matching existing pages.
- **Cache-busting query strings:** Static `<script>` and `<link>` tags use `?v=N` query strings (for example `surf.js?v=19`, `oceanmap.js?v=15`). Whenever you modify a static asset referenced with `?v=N`, bump its `?v=` integer in the corresponding `index.html` so browsers and Nginx caches pick up your change immediately.
- **Accessibility & Reduced Motion:**
  - Any animation loop (`requestAnimationFrame` in canvas waves or ocean wind/wave streamlines) must check `window.matchMedia('(prefers-reduced-motion: reduce)').matches` and degrade gracefully to a crisp static frame or slower gentle state.
  - Keep interactive buttons keyboard-focusable (`<button>`, proper `aria-label` on icon-only controls, `aria-pressed` or `aria-expanded` for toggles).
- **Mobile-first testing (`390×844`):**
  - Always check your changes at both desktop (`1280×800`) and mobile (`390×844`) viewports with zero horizontal overflow (`document.documentElement.scrollWidth <= window.innerWidth`).
- **Host-aware navigation:**
  - Multi-surface links across Trails (`/`), Surf (`/surf/`), and Trips (`/trips/`) use [`db/web/surf/nav-switch.js`](db/web/surf/nav-switch.js) so links route cleanly across both production subdomains (`trails.broknowsaspot.online`, `surf.broknowsaspot.online`, `broknowsaspot.online`) and local Docker ports (`/` vs `/surf/` vs `/trips/`). Never hardcode production-only URLs inside shared navigation components.

### Backend SQL & Python
- **Least-privilege `web_anon` role:** Keep internal tables (`trails_src`, `osm_*`, etc.) in `public` and expose only vetted views and `SECURITY DEFINER` / read-only RPCs in the `api` schema granted to `web_anon`.
- **Keep `pg_tileserv` payloads small:** Use simplified geometries (like `trails_major` via `ST_Simplify(..., 0.0008)`) for low-zoom vector tiles and clamp bounding boxes / `LIMIT` clauses in RPCs.
- **No external runtime secrets required:** Client-side weather/ocean/tide calls use public endpoints (Open-Meteo Marine & Weather, Ocean Data Buoy / TPXO10 harmonics, Wikimedia Commons) with graceful offline/cache fallbacks. Never commit `.env` files, API tokens, or server credentials.

---

## Pre-PR Verification Checklist

Before opening a pull request, verify every item that applies to your change:

1. **No console or network errors:** Open [`http://localhost:8796/`](http://localhost:8796/), [`http://localhost:8796/surf/`](http://localhost:8796/surf/), and [`http://localhost:8796/trips/`](http://localhost:8796/trips/) in DevTools (or Playwright) and confirm zero uncaught JS exceptions and zero unexpected `4xx`/`5xx` requests.
2. **Responsive layout check:** Verify desktop (`1280×800`) and mobile (`390×844`) have no horizontal scrollbar (`scrollWidth <= innerWidth`), overlapping badges, or clipped controls.
3. **Motion & accessibility check:** Confirm `prefers-reduced-motion: reduce` disables continuous animation loops cleanly and interactive sheets/buttons work via keyboard (`Tab`, `Enter`, `Escape`).
4. **SQL / PostgREST smoke test (if backend touched):** Verify `/api/<rpc>` returns expected JSON and `/tiles/api.<layer>/<z>/<x>/<y>.pbf` returns HTTP `200` (or `204` for empty tiles).
5. **Docs & links check:** If you edited `README.md` or added screenshots/GIFs under `docs/images/`, confirm every relative path resolves on disk and any Mermaid diagram renders without raw HTML tags.
6. **Commit hygiene:** Keep commits focused, with clear imperative messages (e.g., `Add Kovalam Reef surf spot metadata`, `Fix elevation chart hover offset on mobile`). Do not commit `db/data/` raw raster downloads, temporary scratch files, or secrets.

---

## Data Licensing & Attribution

When contributing map data, surf spots, or media:
- **Code** in this repository is licensed under the **MIT License**.
- **Trail geometry & POIs** derive from OpenStreetMap (c) OpenStreetMap contributors (**ODbL 1.0**) and curated regional KML files. Any imported trail data must be ODbL-compatible or explicitly redistributable.
- **Photography & thumbnails** link to Wikimedia Commons (CC BY / CC BY-SA / CC0) with author attribution preserved, or original project-owned photography. Never submit copyrighted photos without a compatible open license.

---

## From Issue to Handoff

1. **Start from an issue.** Search for an existing one first. Describe the page, dataset or service affected and what should happen. For a large change, agree the scope in the issue before writing code.
2. **Branch from current `main`.** One topic per branch. Stage only the files you changed.
3. **Link the work.** Use `Closes #N` only for the issue the change fully resolves. Use `Refs #N` for related issues and trackers.
4. **Say what you checked.** List what you ran, what passed, and anything you did not test.
5. **Merged is not deployed.** A merged change reaches the live sites only when the maintainer releases it (see [docs/deployment.md](docs/deployment.md)). Keep an issue open until its checks pass on the live site, if that is what it asks for.

If you hand off unfinished work, leave a comment on the issue with the branch, last commit, files changed, checks run and the next step.

Coding assistants follow the same rules; see [AGENTS.md](AGENTS.md).

---

## Keeping Documentation Current

When you change a route, SQL entry point, build order, service or deploy option, update the matching guide in the same PR.

Before review, run the documentation check. It is the same check GitHub runs on every PR that touches Markdown or skills:

```bash
python3 .github/check_docs.py
```

It reports each problem with its file and line: relative links and `#section` anchors that don't resolve (letter case counts), repository paths in backticks that don't exist, and skills whose name doesn't match their folder or that lack a description. It never fetches web links or runs anything from the Markdown. Preview Mermaid diagrams by hand.
