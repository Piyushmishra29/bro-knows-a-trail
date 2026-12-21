# How a trail reaches a phone

The README has the full [system diagram](../README.md#system-architecture) and [database structure](../README.md#database-structure-postgresql--postgis). This page is the short version, and the place to record decisions.

```mermaid
flowchart TD
  Browser --> Edge[Front proxy, TLS]
  Edge --> Nginx[nginx: site-trails]
  Browser --> Providers[Basemaps, terrain, tides, weather, Wikimedia]
  Nginx --> Static[db/web pages, photos, PDFs]
  Nginx --> API[PostgREST: schema api]
  Nginx --> Tiles[pg_tileserv]
  Nginx --> Cards[cards: share images]
  Nginx --> Stats[stats: visit counts]
  API --> DB[(PostgreSQL + PostGIS)]
  Tiles --> DB
  Cards --> DB
  Build[Local build: db/build.sh] --> LocalDB[(Local database)]
  LocalDB -->|deploy.sh --db: restore, check, swap| DB
```

## The sites

One nginx container serves all of them, chosen by hostname in [`db/deploy/nginx.prod.conf`](../db/deploy/nginx.prod.conf):

| Site | Files |
|---|---|
| Trails | `db/web/` |
| Wildlife | `db/web/wildlife/` |
| Surf | `db/web/surf/` |
| Trips (apex domain) | `db/web/trips/` |
| Glovebox | `db/web/glovebox/` |

Trail, region and species pages that search engines see are HTML built in the database (`seo_*` functions) and served through PostgREST. Share images come from the `cards` service in [`db/cards/`](../db/cards/).

## Follow a change

A trail goes from [`db/load.py`](../db/load.py) through [`db/merge_named.sql`](../db/merge_named.sql), then elevation and photos, to the functions in [`db/api.sql`](../db/api.sql) and the `perf_*.sql` files [`db/build.sh`](../db/build.sh) applies after it. The browser side starts in [`db/web/app.js`](../db/web/app.js) and [`db/web/sw.js`](../db/web/sw.js).

Some lists are stored ahead of time and refreshed by `refresh_site_lists()`. If a list looks stale after a data change, run that function.

## Local and live differ

| | Local ([`db/docker-compose.yml`](../db/docker-compose.yml)) | Live ([`db/deploy/docker-compose.prod.yml`](../db/deploy/docker-compose.prod.yml)) |
|---|---|---|
| Web | `localhost:8796`, one site at a time by path | One server block per hostname |
| Database GUI | pgweb on `localhost:8797` | Not deployed |
| Extra services | `cards` | `cards`, `stats` |

## Decisions

Record a decision when it changes service boundaries, what data is public, deployment or recovery. One file per decision in [`docs/decisions/`](decisions/), numbered in order, linking its issue. Mark anything not built yet as a proposal.

- [0001: Every database release is a full rebuild](decisions/0001-full-rebuild.md)
