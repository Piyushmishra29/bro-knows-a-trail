import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import pg from 'pg';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const DATA_DIR = path.join(ROOT, 'public', 'data');

const DATABASE_URL =
  process.env.DATABASE_URL || 'postgres://trails:trails_dev@localhost:5432/bro_knows_a_trail';

const BATCH_SIZE = 500;

async function main() {
  const pool = new pg.Pool({ connectionString: DATABASE_URL });
  const client = await pool.connect();

  try {
    const collectionsRaw = await fs.readFile(path.join(DATA_DIR, 'collections.json'), 'utf8');
    const collections = JSON.parse(collectionsRaw);

    console.log(`Seeding ${collections.length} collections into PostgreSQL...`);

    for (const col of collections) {
      await client.query(
        `INSERT INTO collections (id, title, short_title, subtitle, center_lng, center_lat, default_zoom, default_pitch, default_bearing)
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
         ON CONFLICT (id) DO UPDATE SET
           title = EXCLUDED.title,
           short_title = EXCLUDED.short_title,
           subtitle = EXCLUDED.subtitle,
           center_lng = EXCLUDED.center_lng,
           center_lat = EXCLUDED.center_lat,
           default_zoom = EXCLUDED.default_zoom,
           default_pitch = EXCLUDED.default_pitch,
           default_bearing = EXCLUDED.default_bearing`,
        [
          col.id,
          col.title,
          col.shortTitle,
          col.subtitle,
          col.center[0],
          col.center[1],
          col.zoom,
          col.pitch,
          col.bearing,
        ]
      );

      const geojsonRaw = await fs.readFile(path.join(DATA_DIR, `${col.id}.geojson`), 'utf8');
      const geojson = JSON.parse(geojsonRaw);
      const features = geojson.features;

      let inserted = 0;
      await client.query('BEGIN');
      for (let i = 0; i < features.length; i += BATCH_SIZE) {
        const chunk = features.slice(i, i + BATCH_SIZE);
        const values = [];
        const placeholders = [];

        chunk.forEach((f, idx) => {
          const p = f.properties;
          const base = idx * 11;
          placeholders.push(
            `($${base + 1}, $${base + 2}, $${base + 3}, $${base + 4}, $${base + 5}, $${base + 6}, $${base + 7}, $${base + 8}, $${base + 9}, ST_SetSRID(ST_GeomFromGeoJSON($${base + 10}), 4326), ST_SetSRID(ST_MakePoint($${base + 11}, $${base + 12}), 4326)::geography)`
          );
          // Wait: 12 params per row!
        });
        // Use clean 12-param stride below
        values.length = 0;
        placeholders.length = 0;
        chunk.forEach((f, idx) => {
          const p = f.properties;
          const base = idx * 12;
          placeholders.push(
            `($${base + 1}, $${base + 2}, $${base + 3}, $${base + 4}, $${base + 5}, $${base + 6}, $${base + 7}, $${base + 8}, $${base + 9}, ST_SetSRID(ST_GeomFromGeoJSON($${base + 10}), 4326), ST_SetSRID(ST_MakePoint($${base + 11}, $${base + 12}), 4326)::geography)`
          );
          values.push(
            col.id,
            p.id,
            p.name,
            p.category,
            p.region,
            Boolean(p.scouted),
            p.desc || null,
            p.elev ?? null,
            p.distKm ?? null,
            JSON.stringify(f.geometry),
            p.center[0],
            p.center[1]
          );
        });

        await client.query(
          `INSERT INTO trails (
             collection_id, external_id, name, category, region, scouted,
             description, elev_m, dist_km, geom, center
           ) VALUES ${placeholders.join(',')}
           ON CONFLICT (collection_id, external_id) DO NOTHING`,
          values
        );
        inserted += chunk.length;
      }
      await client.query('COMMIT');
      console.log(`  ✓ ${col.id}: seeded ${inserted} features`);
    }

    const { rows } = await client.query('SELECT COUNT(*)::int AS total FROM trails');
    console.log(`Done! Total trails/spots in PostgreSQL: ${rows[0].total.toLocaleString()}`);
  } catch (err) {
    await client.query('ROLLBACK').catch(() => {});
    console.error('Seed failed:', err);
    process.exitCode = 1;
  } finally {
    client.release();
    await pool.end();
  }
}

main();
