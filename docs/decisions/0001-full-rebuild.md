# 0001: Every database release is a full rebuild

Decided 20 Dec 2026 in #83. Builds on #73.

## Decision

A database release ships the whole local database. There is no add-only or patch mode. Each release checks itself before and after:

- **Before:** refuse to start if any listed trail has not been through the clean-up, or any stored wildlife photo fails the licence rule.
- **During:** restore into a second database (`trails_new`) while the live one keeps serving. Swap only if the trail count matches.
- **After:** every site must answer, and the live trail and country counts must match the local copy. The previous database stays as `trails_old` for rollback.

## Why

Partial updates left the live data in states that matched no local build, which made problems hard to reproduce. A full rebuild means the live site is always a copy of a database someone has tested.

## Where it lives

[`db/deploy/deploy.sh`](../../db/deploy/deploy.sh). See [deployment](../deployment.md) for how to run it.
