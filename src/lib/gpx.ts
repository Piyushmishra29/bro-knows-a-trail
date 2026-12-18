import type { TrailFeature } from '../types/trail';

function escapeXml(str: string): string {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;');
}

export function downloadFeatureAsGpx(feature: TrailFeature): void {
  const { name, desc, region, elev } = feature.properties;
  const safeName = escapeXml(name);
  const safeDesc = escapeXml(desc || `${region} — Bro Knows A Trail`);

  let body = '';
  if (feature.geometry.type === 'Point') {
    const [lon, lat] = feature.geometry.coordinates;
    const eleTag = elev ? `<ele>${elev}</ele>` : '';
    body = `  <wpt lat="${lat}" lon="${lon}">${eleTag}<name>${safeName}</name><desc>${safeDesc}</desc></wpt>`;
  } else {
    const trkpts = feature.geometry.coordinates
      .map(([lon, lat]) => `      <trkpt lat="${lat}" lon="${lon}"></trkpt>`)
      .join('\n');
    body = `  <trk>\n    <name>${safeName}</name>\n    <desc>${safeDesc}</desc>\n    <trkseg>\n${trkpts}\n    </trkseg>\n  </trk>`;
  }

  const gpx = `<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="Bro Knows A Trail (Open Source)" xmlns="http://www.topografix.com/GPX/1/1">
  <metadata>
    <name>${safeName}</name>
    <desc>${safeDesc}</desc>
  </metadata>
${body}
</gpx>`;

  const blob = new Blob([gpx], { type: 'application/gpx+xml;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'trail'}.gpx`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
