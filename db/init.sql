-- PostgreSQL + PostGIS schema for Bro Knows A Trail
-- Designed for spatial indexing, trigram search, and live MVT vector tiles at 100M+ scale.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS collections (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  short_title TEXT NOT NULL,
  subtitle TEXT NOT NULL,
  center_lng DOUBLE PRECISION NOT NULL,
  center_lat DOUBLE PRECISION NOT NULL,
  default_zoom DOUBLE PRECISION NOT NULL DEFAULT 7.5,
  default_pitch DOUBLE PRECISION NOT NULL DEFAULT 58,
  default_bearing DOUBLE PRECISION NOT NULL DEFAULT -18,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS trails (
  id BIGSERIAL PRIMARY KEY,
  collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
  external_id INTEGER,
  name TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT 'spot',
  region TEXT NOT NULL DEFAULT 'General',
  scouted BOOLEAN NOT NULL DEFAULT FALSE,
  description TEXT,
  elev_m INTEGER,
  dist_km DOUBLE PRECISION,
  source TEXT NOT NULL DEFAULT 'osm',
  geom GEOMETRY(Geometry, 4326) NOT NULL,
  -- Pre-projected Web Mercator geometry for zero-reprojection MVT tile generation
  geom_3857 GEOMETRY(Geometry, 3857) GENERATED ALWAYS AS (ST_Transform(geom, 3857)) STORED,
  center GEOGRAPHY(Point, 4326) NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (collection_id, external_id)
);

-- Spatial GiST indexes for bounding-box, vector tile, and radius queries
CREATE INDEX IF NOT EXISTS idx_trails_geom_3857 ON trails USING GIST (geom_3857);
CREATE INDEX IF NOT EXISTS idx_trails_center_geog ON trails USING GIST (center);

-- Fast filtering & sorting indexes
CREATE INDEX IF NOT EXISTS idx_trails_collection_cat ON trails (collection_id, category, scouted);
CREATE INDEX IF NOT EXISTS idx_trails_collection_region ON trails (collection_id, region);

-- Trigram GIN index for fast ILIKE / fuzzy search across millions of trail names
CREATE INDEX IF NOT EXISTS idx_trails_name_trgm ON trails USING GIN (name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_trails_region_trgm ON trails USING GIN (region gin_trgm_ops);

-- Mapbox Vector Tile (MVT) generator function for MapLibre GL JS
-- Simplifies LineStrings based on zoom level so even 100M+ trails render at 60fps
CREATE OR REPLACE FUNCTION get_trail_mvt(
  z INTEGER,
  x INTEGER,
  y INTEGER,
  p_collection_id TEXT DEFAULT NULL
)
RETURNS BYTEA
LANGUAGE plpgsql
STABLE
PARALLEL SAFE
AS $$
DECLARE
  tile_bbox GEOMETRY := ST_TileEnvelope(z, x, y);
  simplify_tol DOUBLE PRECISION;
  mvt BYTEA;
BEGIN
  -- Progressive geometry simplification by zoom level
  simplify_tol := CASE
    WHEN z <= 6 THEN 400.0
    WHEN z <= 9 THEN 80.0
    WHEN z <= 12 THEN 15.0
    ELSE 2.0
  END;

  WITH mvt_geom AS (
    SELECT
      id,
      name,
      category,
      region,
      scouted,
      elev_m AS "elev",
      dist_km AS "distKm",
      ST_AsMVTGeom(
        CASE
          WHEN GeometryType(geom_3857) = 'LINESTRING'
            THEN ST_SimplifyPreserveTopology(geom_3857, simplify_tol)
          ELSE geom_3857
        END,
        tile_bbox,
        4096,
        256,
        true
      ) AS geom
    FROM trails
    WHERE (p_collection_id IS NULL OR collection_id = p_collection_id)
      AND geom_3857 && tile_bbox
      -- At low zooms, prioritize scouted spots & longer trails to keep tiles light
      AND (
        z >= 9
        OR scouted = TRUE
        OR GeometryType(geom_3857) = 'LINESTRING'
        OR (elev_m IS NOT NULL AND elev_m >= 3500)
      )
    LIMIT 15000
  )
  SELECT ST_AsMVT(mvt_geom.*, 'trails', 4096, 'geom', 'id')
  INTO mvt
  FROM mvt_geom
  WHERE geom IS NOT NULL;

  RETURN COALESCE(mvt, ''::bytea);
END;
$$;
