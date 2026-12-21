# Data: build, imports and credits

How the database is built, how to add data, and how to keep credits intact. See [architecture](architecture.md) for where the data goes once built.

## The base build

[`db/build.sh`](../db/build.sh) rebuilds the database from [`maps/`](../maps/). Use a local, throwaway database. Read the script before running it; the order matters:

1. `load.py` loads the KML collections, then `extra.sql` adds places from `extra_places.csv`.
2. Optional: `osm_paths.sh` adds every OpenStreetMap footpath when `OSM_DIR` is set.
3. `merge_named.sql` joins pieces with the same name into whole routes.
4. `elev.py` adds elevation and difficulty, `photos.py` adds Wikimedia photos. The first photo run takes hours.
5. `api.sql` and `api_sparks.sql` install the API functions.
6. The `perf_*.sql` files replace some of those functions with faster versions and store ready-made lists. They must run **after** `api.sql`, which would undo them.

The base build does not reproduce the whole live dataset. Regional imports (`import_*.py`), enrichment (`enrich_*.py`), wildlife (`build_parks.py`, `enrich_wildlife.py`) and research papers (`fetch_papers_*.py`) are run separately. [`db/SOUTH_INDIA_IMPORT.md`](../db/SOUTH_INDIA_IMPORT.md) is a worked example of one regional import.

After any import or enrichment, refresh the stored lists so the sites see the change:

```sql
select refresh_site_lists();
```

## Before data can go live

The release script refuses to ship unless both are true (see [deployment](deployment.md)):

- Every listed trail has been through the clean-up: run [`db/curate.sql`](../db/curate.sql) and [`db/curate_apply.sh`](../db/curate_apply.sh).
- Every stored wildlife photo has a free licence: run [`db/wildlife_licence.sql`](../db/wildlife_licence.sql).

## Adding a source

For each new file, download or API, write down in the issue:

- Who provides it, the exact public link, and when you fetched it (UTC).
- Its licence and the credit it requires. Trail data must be compatible with ODbL; photos must be CC BY, CC BY-SA, CC0 or our own.
- Which script imported it, at which commit.

If you don't know when or where something came from, say so. Never make up a date or a source.

## Changing the schema

In the PR, describe the keys, geometry type and SRID, indexes, what `web_anon` is granted, and which API functions, views and tile layers depend on the change. Then check that:

- public trail IDs and links survive a rebuild,
- credits still show on trail, species and photo pages,
- a merged trail still matches the pieces it was built from.

Internal tables stay in `public`. Only vetted views and functions go in the `api` schema.

## Proposed, not built yet

- Ordered, versioned migrations (#133).
- A record for every source behind each trail, with fetch dates and licences (#135).

Until those land, put the source details in the issue or PR.
