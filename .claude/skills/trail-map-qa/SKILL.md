---
name: trail-map-qa
description: Check a frontend change on the trail, wildlife, surf, trips or Glovebox pages in a real browser. Covers desktop and phone layouts, map interaction, trail details, GPX, saved routes, keyboard use and stale cached files. Use after editing anything in db/web/.
---

Read [AGENTS.md](../../../AGENTS.md) and the checklist in [CONTRIBUTING.md](../../../CONTRIBUTING.md). Test the local stack at `http://localhost:8796` (`cd db && docker compose up -d`). Use a headless browser with a fresh profile.

## Checks

1. **Assets are new.** Every changed CSS or JS file has a bumped `?v=N` in each page that loads it. Load with `?x=<random>` and confirm the new code runs.
2. **Both sizes.** At 1280×800 and 390×844: no sideways scroll (`document.documentElement.scrollWidth <= innerWidth`), nothing overlapping or cut off. Take a screenshot of each and look at it.
3. **No errors.** Zero console errors and no failed requests to `/api/` or `/tiles/`.
4. **The map works.** Pan and zoom; trails draw at low and high zoom. Open a trail: details, elevation chart and photos load. The GPX download (`/trail/<id>.gpx`) returns a file.
5. **Saved routes.** Save a route, go offline, reopen it. It still shows.
6. **Keyboard and motion.** Tab reaches every control with a visible focus ring; Enter opens, Escape closes. With reduced motion turned on, nothing keeps animating.
7. **Shared navigation.** The site switcher and footer links still go to the right site.

Only test the pages the change touches, plus the shared navigation.

## Report

For each check: page, viewport, expected, actual, pass or fail, with screenshot paths. List what you didn't test.
