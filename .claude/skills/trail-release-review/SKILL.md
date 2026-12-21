---
name: trail-release-review
description: Decide whether a web or database release is ready, without running it. Checks the commit, release mode, test evidence, the before and after checks in deploy.sh, and the way back if it fails. Use before asking the maintainer to deploy.
---

Read [AGENTS.md](../../../AGENTS.md), [docs/deployment.md](../../../docs/deployment.md) and `db/deploy/deploy.sh` at the commit being released. This review never connects to the live server, deploys or rolls back.

## 1. What is being released

- The commit, and the issues it closes.
- The mode: web only (`deploy.sh <host>`), database (`--db`), or a single file copied by hand.
- Folders someone else is still working on. They need `HOLD="<folder>"`, because the web sync deletes server files that aren't in your copy.
- For a single file: has it been compared with the version in `main`?

## 2. Evidence it works

- Local tests for this change: browser checks (see the trail-map-qa skill) and API or tile checks.
- `?v=` bumped on every changed CSS and JS file.
- For `--db`: both release gates return 0 (see the trail-import-review skill), the local trail and country counts are known, and the server has room for a second database.
- SQL function changes are also in the files `db/build.sh` runs, so the next full rebuild keeps them.

## 3. The way back

- Database: `--rollback` swaps back to `trails_old`. Is the current code compatible with that older database?
- Web files: rollback does not restore them. The way back is redeploying the previous commit.

Anything without evidence is reported as unknown.

## Report

Ready or not ready. Then blockers, the evidence for each check, and the exact command for the maintainer to run, with any `HOLD`.
