# Contributing to Bro Knows A Trail

Thanks for helping make open-source trail exploration better!

## Ways to Contribute

1. **Add or improve trails & spots**:
   - Update or add KML files in `maps/` and re-run `npm run build:data`.
   - Or submit community trails via the PostgreSQL API (`POST /api/trails`).
2. **Improve the 3D Map & UI**:
   - Frontend lives in `src/` (React 19 + TypeScript + Tailwind CSS + MapLibre GL JS + Framer Motion).
   - Backend + PostGIS vector tile server lives in `server/index.mjs` and `db/init.sql`.
3. **Report inaccurate pins or forest closures**:
   - Open an issue with the spot name, coordinates, and reason.

## Local Development

```bash
npm install
npm run build:data   # converts maps/*.kml -> public/data/*.geojson
npm run dev          # starts Vite 3D explorer
```

### With PostgreSQL + PostGIS (recommended for large datasets)

```bash
docker compose up -d
npm run db:seed
npm run server
```
