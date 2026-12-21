# Release and recovery

Only the maintainer changes the live sites. Coding assistants prepare and test a release; they do not run it without the maintainer's go-ahead each time. Keep hostnames, keys, passwords and server logs out of this repository.

Everything here is done by [`db/deploy/deploy.sh`](../db/deploy/deploy.sh). Read it at the commit you are releasing.

## The three modes

| Command | What it does | Downtime |
|---|---|---|
| `deploy.sh <host>` | Syncs `db/web/`, the Compose file and the nginx config, then reloads nginx | None |
| `deploy.sh <host> --db` | The same, plus ships the whole local database | A few seconds during the swap |
| `deploy.sh <host> --rollback` | Swaps the live database back to the previous one | A few seconds |

Every database release is a full rebuild ([decision 0001](decisions/0001-full-rebuild.md)).

### Things to know before running it

- The web sync uses `rsync --delete`: files on the server that are not in your `db/web/` are removed. Set `HOLD="surf wildlife"` to leave those folders on the server untouched, for example while someone else is still working on them.
- The new nginx config is tested in a throwaway container first. A config that fails the test never reaches the live site.
- `--rollback` only swaps the database. It does not bring back the previous web files or config. Check the current code works with the older database before rolling back.

## Before a release

- The change is committed, and you know which commit you are releasing.
- It has been tested locally: pages at desktop and phone width, no console errors, API calls return what you expect.
- For `--db`: the local database is fully rebuilt, curated and licence-checked (see [data](data.md)), and the server has room for a second copy.

## What `--db` checks

1. **Before:** stops if any trail has not been through the clean-up, or any stored wildlife photo fails the licence rule. Nothing is pushed.
2. **Restore:** loads the dump into `trails_new` beside the live database, which keeps serving. Stops if the trail count differs from the local copy; the live site is untouched and `trails_new` is kept for inspection.
3. **Swap:** stops the API and tile services, renames `trails` to `trails_old` and `trails_new` to `trails`, starts them again and clears the nginx caches.
4. **After:** every site must answer with 200, and the live trail and country counts must match the local copy. It prints `POST-DEPLOY CHECKS PASSED` or `FAILED`.

## If something goes wrong

- **Failed before the swap:** nothing changed on the live site. Fix the cause and run again.
- **Failed after the swap:** run `deploy.sh <host> --rollback` (with approval), then run the after-checks again by hand.
- **Partly finished, unclear state:** stop. Check which database is live and which services are running before trying anything else.

## Smaller changes

Not every fix needs a full deploy. A single changed page or asset can be copied to the server on its own. Before you overwrite a live file, compare it with the version in `main`; someone may have changed it since. Bump the `?v=` on changed CSS and JS so browsers fetch the new copy. Changes to API functions are applied to the live database as SQL, and also added to the files `db/build.sh` runs, so the next full rebuild keeps them.
