---
name: trail-import-review
description: Review a trail, place or wildlife import before it goes live. Checks sources, licences, credits, geometry, counts and that public trail IDs stay the same. Use after running an importer or enrichment script, or before a database release that includes new data.
---

Read [AGENTS.md](../../../AGENTS.md) and [docs/data.md](../../../docs/data.md) first. Work against the local database only (`cd db && docker compose ...`). Never touch the live server.

## 1. Know what came in

- Which script ran, at which commit, with which inputs.
- For each source: provider, public link, fetch date (UTC), licence and required credit. Anything unknown is reported as unknown, never guessed.
- Trail data must be compatible with ODbL. Photos must be CC BY, CC BY-SA, CC0 or our own.

## 2. Compare before and after

Get the counts the release script will compare, plus the affected region:

```sql
select count(*), count(distinct country) from trails;
select country, count(*) from trails group by 1 order by 2 desc limit 20;
```

Then check:

- No duplicate IDs, and no empty or invalid geometry (`st_isempty`, `st_isvalid`), SRID 4326.
- IDs of trails that existed before are unchanged. Spot-check a few known `/trail/<id>` pages.
- Merged routes (`merge_named.sql`) still match their pieces; no route jumps across a valley.
- New photos have an author and licence; credits still show on the trail and species pages.

## 3. The two release gates

`deploy.sh --db` refuses to start unless both pass. Run them now so the release doesn't stop later:

```sql
select count(*) from trails t where not exists (select 1 from trail_curation c where c.id = t.id);  -- must be 0
select count(*) from species_catalog where local_photo is not null and not public.wl_free(photo_attr);  -- must be 0
```

If the first is not 0, run `curate.sql` and `curate_apply.sh`. If the second is not 0, run `wildlife_licence.sql`.

Then `select refresh_site_lists();` so the stored lists include the new data.

## Report

A table: each check, expected, found, pass or fail. Then sources with missing licence or credit, anything unknown, and the next step. Do not publish or deploy anything.
