-- Build high-quality candidate trails for South India (KA, KL, TN, GA, AP, TS, PY)
-- Sources:
--   1. OSM hiking/foot/mountaineering relations (si_rel_trails)
--   2. Rescued South India path/footway/bridleway/steps from osm_ways
--   3. Forest / mountain / peak / waterfall / Western Ghats unpaved tracks (si_track_ways)
\timing on
SET work_mem = '512MB';

DROP TABLE IF EXISTS si_state;
CREATE UNLOGGED TABLE si_state AS
SELECT name, iso, geom FROM osm_state
WHERE iso IN ('IN-KA','IN-KL','IN-TN','IN-GA','IN-AP','IN-TS','IN-PY');
CREATE INDEX ON si_state USING gist (geom);

-- Non-village POIs in South India (peaks, waterfalls, forts, viewpoints, scouted spots)
DROP TABLE IF EXISTS si_pois;
CREATE UNLOGGED TABLE si_pois AS
SELECT name, kind, geom FROM places
WHERE collection IN ('Karnataka','Kerala','Tamil Nadu','Goa','Andhra Pradesh','Telangana','Puducherry','BKAS scouted spots')
  AND name <> ''
UNION ALL
SELECT p.name, p.kind, p.geom FROM osm_poi p
WHERE p.country = 'India' AND p.kind <> 'village' AND p.name <> ''
  AND p.geom && st_makeenvelope(73.5, 8.0, 85.0, 20.0, 4326);
CREATE INDEX ON si_pois USING gist (geom);

-- =====================================================================
-- 1. OSM Hiking/Foot/Mountaineering Relations in South India
-- =====================================================================
DROP TABLE IF EXISTS si_cand_rels;
CREATE UNLOGGED TABLE si_cand_rels AS
WITH s AS (
  SELECT r.rid, r.name, r.route, r.network,
         st_multi(st_linemerge(r.geom)) AS geom,
         (st_length(r.geom::geography)/1000)::real AS km,
         st.name AS collection
  FROM si_rel_trails r
  JOIN LATERAL (
    SELECT name FROM si_state s WHERE st_intersects(s.geom, st_pointonsurface(r.geom)) LIMIT 1
  ) st ON true
)
SELECT
  'osm hiking route'::text AS kind,
  name,
  collection,
  geom,
  km,
  true AS in_nature,
  true AS explicit_trail,
  false AS sac,
  ('Official OpenStreetMap ' || route || ' route' || CASE WHEN network <> '' THEN ' (' || network || ').' ELSE '.' END) AS descr
FROM s
WHERE km >= 0.3
  AND (route IN ('hiking','mountaineering') OR NOT EXISTS (SELECT 1 FROM osm_urban u WHERE st_intersects(u.geom, st_pointonsurface(s.geom))))
  AND NOT EXISTS (
    SELECT 1 FROM trails t
    WHERE lower(t.name) = lower(s.name) AND st_dwithin(t.geom, s.geom, 0.01)
  );

-- =====================================================================
-- 2. Rescued South India paths / footways / steps / bridleways from osm_ways
-- =====================================================================
DROP TABLE IF EXISTS si_rescued_ways;
CREATE UNLOGGED TABLE si_rescued_ways AS
SELECT
  w.oid,
  st.name AS collection,
  coalesce(nullif(w.name_en,''), case when w.name ~ '^[\x20-\x7e\u00c0-\u024f]+$' then w.name end, '') AS name,
  (w.sac <> '') AS sac,
  w.highway,
  w.geom
FROM osm_ways w
JOIN LATERAL (
  SELECT name FROM si_state s WHERE st_intersects(s.geom, st_lineinterpolatepoint(w.geom, 0.5)) LIMIT 1
) st ON true
WHERE w.country = 'India'
  AND w.geom && st_makeenvelope(73.5, 8.0, 85.0, 20.0, 4326)
  AND w.bicycle <> 'designated' AND w.foot <> 'no' AND w.indoor = '' AND w.tunnel = ''
  AND coalesce(nullif(w.name_en,''), w.name) !~* '\m(bike|biking|cycle|cycling|mtb|bicycle|sidewalk|platform|crusher|quarry|colony|residential|bypass|canteen|hostel)\M'
  AND (
    (w.highway IN ('path','bridleway','steps') AND (
       (w.access IN ('no','private') AND w.foot IN ('yes','permissive','designated','permit'))
       OR (w.mtb <> '' AND w.access NOT IN ('private','no'))
    ))
    OR (w.highway = 'footway' AND w.footway = ''
        AND w.surface NOT IN ('asphalt','paved','concrete','cobblestone','paving_stones','interlock','sett')
        AND (w.access NOT IN ('private','no') OR w.foot IN ('yes','permissive','designated','permit')))
  )
  AND NOT EXISTS (SELECT 1 FROM osm_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)))
  AND NOT EXISTS (SELECT 1 FROM trails t WHERE st_dwithin(t.geom, st_lineinterpolatepoint(w.geom, 0.5), 0.00025));
CREATE INDEX ON si_rescued_ways USING gist (geom);

DROP TABLE IF EXISTS si_rescued_cl, si_rescued_net, si_cand_rescued;
CREATE UNLOGGED TABLE si_rescued_cl AS
SELECT *, st_clusterdbscan(geom, 0.00001, 1) OVER (PARTITION BY collection) AS cid
FROM si_rescued_ways;

CREATE UNLOGGED TABLE si_rescued_net AS
SELECT collection, cid,
       st_linemerge(st_collect(geom)) AS geom,
       (sum(st_length(geom::geography))/1000)::real AS km,
       bool_or(sac) AS sac,
       (array_agg(name ORDER BY (name <> '') DESC, st_length(geom) DESC))[1] AS name
FROM si_rescued_cl
GROUP BY collection, cid;

CREATE UNLOGGED TABLE si_cand_rescued AS
SELECT
  'osm footpath'::text AS kind,
  name,
  collection,
  st_multi(geom) AS geom,
  km,
  false AS in_nature,
  true AS explicit_trail,
  sac,
  'Footpath mapped by OpenStreetMap contributors' || CASE WHEN sac THEN ', tagged as a mountain hiking route.' ELSE '.' END AS descr
FROM si_rescued_net
WHERE km <= 25 AND (km >= 0.5 OR (name <> '' AND km >= 0.3))
UNION ALL
SELECT
  'osm footpath'::text,
  coalesce((SELECT c.name FROM si_rescued_cl c WHERE c.collection = n.collection AND c.cid = n.cid AND c.name <> '' AND st_intersects(c.geom, d.geom) ORDER BY st_length(c.geom) DESC LIMIT 1), ''),
  n.collection,
  st_multi(d.geom),
  (st_length(d.geom::geography)/1000)::real,
  false,
  true,
  n.sac,
  'Footpath mapped by OpenStreetMap contributors' || CASE WHEN n.sac THEN ', tagged as a mountain hiking route.' ELSE '.' END
FROM si_rescued_net n, LATERAL st_dump(n.geom) d
WHERE n.km > 25 AND st_length(d.geom::geography) >= 1000;

-- =====================================================================
-- 3. High-Signal South India Forest / Hill / Estate Tracks (si_track_ways)
-- =====================================================================
DROP TABLE IF EXISTS si_tracks_keep;
CREATE UNLOGGED TABLE si_tracks_keep AS
WITH base AS (
  SELECT
    w.oid,
    st.name AS collection,
    w.name,
    w.tracktype,
    w.surface,
    (w.sac <> '') AS sac,
    (w.trail_named OR w.sac <> '' OR w.vis <> '' OR w.tracktype IN ('grade4','grade5')) AS explicit_trail,
    st_lineinterpolatepoint(w.geom, 0.5) AS mid,
    w.geom
  FROM si_track_ways w
  JOIN LATERAL (
    SELECT name FROM si_state s WHERE st_intersects(s.geom, st_lineinterpolatepoint(w.geom, 0.5)) LIMIT 1
  ) st ON true
  WHERE NOT EXISTS (SELECT 1 FROM osm_urban u WHERE st_intersects(u.geom, st_lineinterpolatepoint(w.geom, 0.5)))
    AND NOT EXISTS (SELECT 1 FROM trails t WHERE st_dwithin(t.geom, st_lineinterpolatepoint(w.geom, 0.5), 0.00025))
    AND NOT EXISTS (SELECT 1 FROM si_rescued_ways r WHERE st_dwithin(r.geom, st_lineinterpolatepoint(w.geom, 0.5), 0.00025))
)
SELECT
  b.oid, b.collection, b.name, b.sac, b.explicit_trail,
  EXISTS (SELECT 1 FROM si_nature n WHERE st_intersects(n.geom, b.mid)) AS in_nature,
  EXISTS (SELECT 1 FROM si_pois p WHERE st_dwithin(p.geom, b.mid, 0.025)) AS near_poi,
  -- Western Ghats + Malnad + Nilgiris + Eastern Ghats hills bbox for DEM evaluation
  (b.mid && st_makeenvelope(73.5, 8.0, 77.7, 16.0, 4326)
   OR b.mid && st_makeenvelope(77.7, 11.2, 79.2, 13.5, 4326)
   OR b.mid && st_makeenvelope(81.5, 17.0, 84.5, 19.2, 4326)) AS in_hills_zone,
  b.geom
FROM base b;

DELETE FROM si_tracks_keep
WHERE NOT (in_nature OR near_poi OR explicit_trail OR in_hills_zone);
CREATE INDEX ON si_tracks_keep USING gist (geom);

DROP TABLE IF EXISTS si_tracks_cl, si_tracks_net, si_cand_tracks;
CREATE UNLOGGED TABLE si_tracks_cl AS
SELECT *, st_clusterdbscan(geom, 0.00001, 1) OVER (PARTITION BY collection) AS cid
FROM si_tracks_keep;

CREATE UNLOGGED TABLE si_tracks_net AS
SELECT
  collection, cid,
  st_linemerge(st_collect(geom)) AS geom,
  (sum(st_length(geom::geography))/1000)::real AS km,
  bool_or(sac) AS sac,
  bool_or(in_nature) AS in_nature,
  bool_or(explicit_trail) AS explicit_trail,
  bool_or(near_poi) AS near_poi,
  (array_agg(name ORDER BY (name <> '') DESC, st_length(geom) DESC))[1] AS name
FROM si_tracks_cl
GROUP BY collection, cid;

CREATE UNLOGGED TABLE si_cand_tracks AS
SELECT
  'forest track'::text AS kind,
  name,
  collection,
  st_multi(geom) AS geom,
  km,
  in_nature,
  explicit_trail,
  sac,
  CASE
    WHEN in_nature THEN 'Forest or hill track mapped by OpenStreetMap contributors.'
    WHEN sac THEN 'Mountain track mapped by OpenStreetMap contributors.'
    ELSE 'Hill or estate track mapped by OpenStreetMap contributors.'
  END AS descr
FROM si_tracks_net
WHERE km <= 25 AND (km >= 0.7 OR (explicit_trail AND km >= 0.4))
UNION ALL
SELECT
  'forest track'::text,
  coalesce((SELECT c.name FROM si_tracks_cl c WHERE c.collection = n.collection AND c.cid = n.cid AND c.name <> '' AND st_intersects(c.geom, d.geom) ORDER BY st_length(c.geom) DESC LIMIT 1), ''),
  n.collection,
  st_multi(d.geom),
  (st_length(d.geom::geography)/1000)::real,
  n.in_nature,
  n.explicit_trail,
  n.sac,
  CASE WHEN n.in_nature THEN 'Forest or hill track mapped by OpenStreetMap contributors.' ELSE 'Hill or estate track mapped by OpenStreetMap contributors.' END
FROM si_tracks_net n, LATERAL st_dump(n.geom) d
WHERE n.km > 25 AND st_length(d.geom::geography) >= 1200;

-- =====================================================================
-- 4. Combine into si_candidates & assign region + intelligent names
-- =====================================================================
DROP TABLE IF EXISTS si_candidates;
CREATE UNLOGGED TABLE si_candidates (
  cid serial PRIMARY KEY,
  kind text,
  raw_name text,
  name text,
  description text,
  collection text,
  region text,
  length_km real,
  in_nature boolean,
  explicit_trail boolean,
  sac boolean,
  geom geometry(MultiLineString, 4326)
);

INSERT INTO si_candidates (kind, raw_name, description, collection, length_km, in_nature, explicit_trail, sac, geom)
SELECT kind, name, descr, collection, round(km::numeric, 2), in_nature, explicit_trail, sac, geom
FROM (
  SELECT * FROM si_cand_rels
  UNION ALL SELECT * FROM si_cand_rescued
  UNION ALL SELECT * FROM si_cand_tracks
) u;

CREATE INDEX ON si_candidates USING gist (geom);

UPDATE si_candidates c SET region = coalesce(
  (SELECT p.region FROM places p WHERE p.collection = c.collection AND p.region <> '' AND p.region <> 'Well-known treks' AND st_dwithin(p.geom, c.geom, 0.4) ORDER BY p.geom <-> c.geom LIMIT 1),
  'All of ' || c.collection
);

UPDATE si_candidates c SET name = CASE
  WHEN c.raw_name <> '' THEN c.raw_name
  ELSE coalesce(
    (SELECT CASE WHEN c.kind = 'forest track' THEN 'Forest track to ' ELSE 'Trail to ' END || p.name
     FROM si_pois p WHERE st_dwithin(p.geom, c.geom, 0.006) ORDER BY p.geom <-> c.geom LIMIT 1),
    (SELECT CASE WHEN c.kind = 'forest track' THEN 'Forest track near ' ELSE 'Path near ' END || p.name
     FROM si_pois p WHERE st_dwithin(p.geom, c.geom, 0.04) ORDER BY p.geom <-> c.geom LIMIT 1),
    (SELECT CASE WHEN c.kind = 'forest track' THEN 'Forest track near ' ELSE 'Path near ' END || p.name
     FROM osm_poi p WHERE p.country = 'India' AND st_dwithin(p.geom, c.geom, 0.05) ORDER BY (p.kind = 'village'), p.geom <-> c.geom LIMIT 1),
    CASE WHEN c.kind = 'forest track' THEN 'Unnamed forest track' ELSE 'Unnamed path' END
  )
END;

SELECT kind, count(*) AS candidates,
       count(*) FILTER (WHERE raw_name <> '') AS originally_named,
       round(sum(length_km)::numeric) AS total_km
FROM si_candidates GROUP BY 1 ORDER BY 2 DESC;

SELECT collection, count(*) AS candidates,
       count(*) FILTER (WHERE kind = 'osm hiking route') AS rels,
       count(*) FILTER (WHERE kind = 'osm footpath') AS rescued_fp,
       count(*) FILTER (WHERE kind = 'forest track') AS tracks,
       round(sum(length_km)::numeric) AS total_km
FROM si_candidates GROUP BY 1 ORDER BY 2 DESC;

SELECT 'Coorg/Kodagu bbox' AS area, count(*) AS candidates, round(sum(length_km)::numeric) AS km
FROM si_candidates WHERE geom && st_makeenvelope(75.35, 11.90, 76.10, 12.85, 4326)
UNION ALL
SELECT 'Chikmagalur bbox', count(*), round(sum(length_km)::numeric)
FROM si_candidates WHERE geom && st_makeenvelope(75.05, 12.90, 76.35, 13.90, 4326);
