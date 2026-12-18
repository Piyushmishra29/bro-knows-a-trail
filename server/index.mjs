import http from 'node:http';
import { URL } from 'node:url';
import pg from 'pg';

const PORT = Number(process.env.PORT || 4000);
const DATABASE_URL =
  process.env.DATABASE_URL || 'postgres://trails:trails_dev@localhost:5432/bro_knows_a_trail';

const pool = new pg.Pool({
  connectionString: DATABASE_URL,
  max: 20,
});

function sendJson(res, status, data) {
  const body = JSON.stringify(data);
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type',
  });
  res.end(body);
}

function readJsonBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on('data', (chunk) => {
      size += chunk.length;
      if (size > 2 * 1024 * 1024) {
        reject(new Error('Payload too large'));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => {
      try {
        resolve(JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}'));
      } catch (e) {
        reject(e);
      }
    });
    req.on('error', reject);
  });
}

const server = http.createServer(async (req, res) => {
  if (req.method === 'OPTIONS') {
    res.writeHead(204, {
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type',
    });
    res.end();
    return;
  }

  const url = new URL(req.url || '/', `http://${req.headers.host || 'localhost'}`);
  const pathname = url.pathname;

  try {
    // Health check
    if (pathname === '/api/health') {
      const { rows } = await pool.query('SELECT COUNT(*)::int AS trails FROM trails');
      return sendJson(res, 200, { ok: true, db: 'postgresql+postgis', trails: rows[0].trails });
    }

    // List collections with live stats & regions from Postgres
    if (pathname === '/api/collections' && req.method === 'GET') {
      const { rows: cols } = await pool.query('SELECT * FROM collections ORDER BY id');
      const result = [];
      for (const c of cols) {
        const { rows: statsRows } = await pool.query(
          `SELECT
             COUNT(*)::int AS total,
             COUNT(*) FILTER (WHERE GeometryType(geom) = 'POINT')::int AS points,
             COUNT(*) FILTER (WHERE GeometryType(geom) = 'LINESTRING')::int AS trails,
             COUNT(*) FILTER (WHERE scouted = TRUE)::int AS scouted
           FROM trails WHERE collection_id = $1`,
          [c.id]
        );
        const { rows: regions } = await pool.query(
          `SELECT region AS name, COUNT(*)::int AS count
           FROM trails WHERE collection_id = $1
           GROUP BY region ORDER BY count DESC`,
          [c.id]
        );
        result.push({
          id: c.id,
          title: c.title,
          shortTitle: c.short_title,
          subtitle: c.subtitle,
          center: [c.center_lng, c.center_lat],
          zoom: c.default_zoom,
          pitch: c.default_pitch,
          bearing: c.default_bearing,
          stats: statsRows[0],
          regions,
        });
      }
      return sendJson(res, 200, result);
    }

    // Vector Tiles (MVT .pbf) generated directly by PostGIS ST_AsMVT
    const tileMatch = pathname.match(/^\/api\/tiles\/([^/]+)\/(\d+)\/(\d+)\/(\d+)\.pbf$/);
    if (tileMatch && req.method === 'GET') {
      const [, collectionId, zStr, xStr, yStr] = tileMatch;
      const z = Number(zStr);
      const x = Number(xStr);
      const y = Number(yStr);
      const colParam = collectionId === 'all' ? null : collectionId;
      const { rows } = await pool.query('SELECT get_trail_mvt($1, $2, $3, $4) AS mvt', [
        z,
        x,
        y,
        colParam,
      ]);
      const buf = rows[0]?.mvt || Buffer.alloc(0);
      res.writeHead(200, {
        'Content-Type': 'application/x-protobuf',
        'Access-Control-Allow-Origin': '*',
        'Cache-Control': 'public, max-age=300',
      });
      res.end(buf);
      return;
    }

    // Nearby trails via PostGIS ST_DWithin
    if (pathname === '/api/trails/nearby' && req.method === 'GET') {
      const lat = Number(url.searchParams.get('lat'));
      const lng = Number(url.searchParams.get('lng'));
      const radiusKm = Math.min(Number(url.searchParams.get('radiusKm') || 50), 250);
      const limit = Math.min(Number(url.searchParams.get('limit') || 50), 200);

      if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
        return sendJson(res, 400, { error: 'lat and lng query params are required' });
      }

      const { rows } = await pool.query(
        `SELECT
           id, name, category, region, scouted, description AS desc,
           elev_m AS "elev", dist_km AS "distKm",
           ST_AsGeoJSON(geom)::json AS geometry,
           ARRAY[ST_X(center::geometry), ST_Y(center::geometry)] AS center,
           ROUND((ST_Distance(center, ST_SetSRID(ST_MakePoint($1, $2), 4326)::geography) / 1000.0)::numeric, 2) AS distance_from_you_km
         FROM trails
         WHERE ST_DWithin(center, ST_SetSRID(ST_MakePoint($1, $2), 4326)::geography, $3 * 1000.0)
         ORDER BY distance_from_you_km ASC
         LIMIT $4`,
        [lng, lat, radiusKm, limit]
      );
      return sendJson(res, 200, { count: rows.length, items: rows });
    }

    // Paginated, filtered trail search
    if (pathname === '/api/trails' && req.method === 'GET') {
      const collection = url.searchParams.get('collection') || 'all-trails';
      const category = url.searchParams.get('category') || 'all';
      const region = url.searchParams.get('region') || 'all';
      const q = (url.searchParams.get('q') || '').trim();
      const sort = url.searchParams.get('sort') || 'featured';
      const limit = Math.min(Number(url.searchParams.get('limit') || 50), 200);
      const offset = Math.max(Number(url.searchParams.get('offset') || 0), 0);

      const where = ['collection_id = $1'];
      const params = [collection];

      if (category === 'scouted') {
        where.push('scouted = TRUE');
      } else if (category !== 'all') {
        params.push(category);
        where.push(`category = $${params.length}`);
      }

      if (region !== 'all') {
        params.push(region);
        where.push(`region = $${params.length}`);
      }

      if (q) {
        params.push(`%${q}%`);
        where.push(`(name ILIKE $${params.length} OR region ILIKE $${params.length})`);
      }

      const orderSql =
        sort === 'distance'
          ? 'COALESCE(dist_km, 0) DESC'
          : sort === 'elevation'
          ? 'COALESCE(elev_m, 0) DESC'
          : sort === 'name'
          ? 'name ASC'
          : 'scouted DESC, COALESCE(dist_km, 0) DESC, id ASC';

      const whereClause = where.join(' AND ');
      const countRes = await pool.query(
        `SELECT COUNT(*)::int AS total FROM trails WHERE ${whereClause}`,
        params
      );

      params.push(limit, offset);
      const { rows } = await pool.query(
        `SELECT
           id, name, category, region, scouted, description AS desc,
           elev_m AS "elev", dist_km AS "distKm",
           ST_AsGeoJSON(geom)::json AS geometry,
           ARRAY[ST_X(center::geometry), ST_Y(center::geometry)] AS center
         FROM trails
         WHERE ${whereClause}
         ORDER BY ${orderSql}
         LIMIT $${params.length - 1} OFFSET $${params.length}`,
        params
      );

      const features = rows.map((r) => ({
        type: 'Feature',
        geometry: r.geometry,
        properties: {
          id: r.id,
          name: r.name,
          category: r.category,
          region: r.region,
          scouted: r.scouted,
          center: r.center,
          desc: r.desc ?? undefined,
          elev: r.elev ?? undefined,
          distKm: r.distKm ?? undefined,
        },
      }));

      return sendJson(res, 200, {
        total: countRes.rows[0].total,
        features,
      });
    }

    // Create a new community trail / spot
    if (pathname === '/api/trails' && req.method === 'POST') {
      const body = await readJsonBody(req);
      const { collection_id = 'all-trails', name, category = 'spot', region = 'Community', geometry, description, elev_m } = body;

      if (!name || !geometry || !geometry.type || !geometry.coordinates) {
        return sendJson(res, 400, { error: 'name and valid GeoJSON geometry are required' });
      }

      const centerCoord =
        geometry.type === 'Point'
          ? geometry.coordinates
          : geometry.coordinates[Math.floor(geometry.coordinates.length / 2)];

      const { rows } = await pool.query(
        `INSERT INTO trails (collection_id, name, category, region, scouted, description, elev_m, source, geom, center)
         VALUES ($1, $2, $3, $4, FALSE, $5, $6, 'community', ST_SetSRID(ST_GeomFromGeoJSON($7), 4326), ST_SetSRID(ST_MakePoint($8, $9), 4326)::geography)
         RETURNING id, name, category, region, created_at`,
        [
          collection_id,
          name,
          category,
          region,
          description || null,
          elev_m ?? null,
          JSON.stringify(geometry),
          centerCoord[0],
          centerCoord[1],
        ]
      );

      return sendJson(res, 201, rows[0]);
    }

    return sendJson(res, 404, { error: 'Not found' });
  } catch (err) {
    console.error('API Error:', err);
    return sendJson(res, 500, { error: 'Internal server error' });
  }
});

server.listen(PORT, () => {
  console.log(`Bro Knows A Trail API + PostGIS Vector Tile server listening on http://localhost:${PORT}`);
});
