import { useEffect, useRef } from 'react';
import maplibregl, { type FilterSpecification, type Map as MapLibreMap } from 'maplibre-gl';
import type {
  BasemapStyleId,
  CollectionMeta,
  TrailCategory,
  TrailCollectionGeoJSON,
  TrailFeature,
} from '../types/trail';

interface TrailMap3DProps {
  geojson: TrailCollectionGeoJSON | null;
  activeCollection: CollectionMeta | null;
  selectedFeature: TrailFeature | null;
  onSelectFeature: (feature: TrailFeature | null) => void;
  basemap: BasemapStyleId;
  exaggeration: number;
  isOrbiting: boolean;
  onStopOrbit: () => void;
  categoryFilter: 'all' | 'scouted' | TrailCategory;
  regionFilter: string;
  searchQuery: string;
  mapRefOut: React.MutableRefObject<MapLibreMap | null>;
}

const BASEMAP_TILES: Record<BasemapStyleId, { tiles: string[]; attribution: string; maxzoom: number }> = {
  'dark-topo': {
    tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
    attribution: '&copy; OpenStreetMap contributors',
    maxzoom: 19,
  },
  'open-topo': {
    tiles: ['https://a.tile.opentopomap.org/{z}/{x}/{y}.png'],
    attribution: '&copy; OpenStreetMap &copy; OpenTopoMap (CC-BY-SA)',
    maxzoom: 17,
  },
  satellite: {
    tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
    attribution: 'Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics',
    maxzoom: 18,
  },
};

export function TrailMap3D({
  geojson,
  activeCollection,
  selectedFeature,
  onSelectFeature,
  basemap,
  exaggeration,
  isOrbiting,
  onStopOrbit,
  categoryFilter,
  regionFilter,
  searchQuery,
  mapRefOut,
}: TrailMap3DProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const popupRef = useRef<maplibregl.Popup | null>(null);
  const onSelectRef = useRef(onSelectFeature);
  const onStopOrbitRef = useRef(onStopOrbit);
  const featuresByIdRef = useRef<Map<number, TrailFeature>>(new Map());

  onSelectRef.current = onSelectFeature;
  onStopOrbitRef.current = onStopOrbit;

  // Initialize MapLibre 3D terrain instance once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      center: [77.5946, 12.9716],
      zoom: 6.8,
      pitch: 58,
      bearing: -18,
      maxPitch: 80,
      canvasContextAttributes: { antialias: true },
      style: {
        version: 8,
        glyphs: 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
        sources: {
          'basemap-dark-topo': {
            type: 'raster',
            tiles: BASEMAP_TILES['dark-topo'].tiles,
            tileSize: 256,
            maxzoom: BASEMAP_TILES['dark-topo'].maxzoom,
            attribution: BASEMAP_TILES['dark-topo'].attribution,
          },
          'basemap-open-topo': {
            type: 'raster',
            tiles: BASEMAP_TILES['open-topo'].tiles,
            tileSize: 256,
            maxzoom: BASEMAP_TILES['open-topo'].maxzoom,
            attribution: BASEMAP_TILES['open-topo'].attribution,
          },
          'basemap-satellite': {
            type: 'raster',
            tiles: BASEMAP_TILES['satellite'].tiles,
            tileSize: 256,
            maxzoom: BASEMAP_TILES['satellite'].maxzoom,
            attribution: BASEMAP_TILES['satellite'].attribution,
          },
          'terrain-dem': {
            type: 'raster-dem',
            tiles: ['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'],
            encoding: 'terrarium',
            tileSize: 256,
            maxzoom: 14,
          },
          'trails-source': {
            type: 'geojson',
            data: { type: 'FeatureCollection', features: [] },
          },
        },
        layers: [
          {
            id: 'layer-dark-topo',
            type: 'raster',
            source: 'basemap-dark-topo',
            layout: { visibility: 'visible' },
            paint: {
              'raster-saturation': -0.75,
              'raster-contrast': 0.25,
              'raster-brightness-min': 0.04,
              'raster-brightness-max': 0.36,
            },
          },
          {
            id: 'layer-open-topo',
            type: 'raster',
            source: 'basemap-open-topo',
            layout: { visibility: 'none' },
          },
          {
            id: 'layer-satellite',
            type: 'raster',
            source: 'basemap-satellite',
            layout: { visibility: 'none' },
          },
          {
            id: 'terrain-hillshade',
            type: 'hillshade',
            source: 'terrain-dem',
            paint: {
              'hillshade-exaggeration': 0.45,
              'hillshade-shadow-color': '#020605',
              'hillshade-highlight-color': '#34d399',
              'hillshade-accent-color': '#064e3b',
            },
          },
          {
            id: 'trails-glow',
            type: 'line',
            source: 'trails-source',
            filter: ['==', ['geometry-type'], 'LineString'],
            layout: { 'line-join': 'round', 'line-cap': 'round' },
            paint: {
              'line-color': '#10b981',
              'line-width': ['interpolate', ['linear'], ['zoom'], 6, 3, 12, 7, 16, 11],
              'line-opacity': 0.22,
              'line-blur': 3,
            },
          },
          {
            id: 'trails-line',
            type: 'line',
            source: 'trails-source',
            filter: ['==', ['geometry-type'], 'LineString'],
            layout: { 'line-join': 'round', 'line-cap': 'round' },
            paint: {
              'line-color': '#34d399',
              'line-width': ['interpolate', ['linear'], ['zoom'], 6, 1.3, 12, 2.8, 16, 4.5],
              'line-opacity': 0.9,
            },
          },
          {
            id: 'trails-selected-line',
            type: 'line',
            source: 'trails-source',
            filter: ['==', ['get', 'id'], -1],
            layout: { 'line-join': 'round', 'line-cap': 'round' },
            paint: {
              'line-color': '#fbbf24',
              'line-width': ['interpolate', ['linear'], ['zoom'], 6, 4, 12, 6, 16, 8],
              'line-opacity': 1,
            },
          },
          {
            id: 'spots-halo',
            type: 'circle',
            source: 'trails-source',
            filter: ['==', ['geometry-type'], 'Point'],
            paint: {
              'circle-radius': ['interpolate', ['linear'], ['zoom'], 6, 5, 12, 9, 16, 14],
              'circle-color': [
                'case',
                ['==', ['get', 'scouted'], true],
                '#fbbf24',
                '#10b981',
              ],
              'circle-opacity': ['case', ['==', ['get', 'scouted'], true], 0.35, 0.16],
              'circle-blur': 0.6,
            },
          },
          {
            id: 'spots-circle',
            type: 'circle',
            source: 'trails-source',
            filter: ['==', ['geometry-type'], 'Point'],
            paint: {
              'circle-radius': [
                'interpolate',
                ['linear'],
                ['zoom'],
                5,
                ['case', ['==', ['get', 'scouted'], true], 4, 2.5],
                11,
                ['case', ['==', ['get', 'scouted'], true], 6.5, 4.5],
                15,
                ['case', ['==', ['get', 'scouted'], true], 9, 7],
              ],
              'circle-color': [
                'case',
                ['==', ['get', 'scouted'], true],
                '#fbbf24',
                [
                  'match',
                  ['get', 'category'],
                  'peak', '#34d399',
                  'waterfall', '#38bdf8',
                  'fort', '#fb7185',
                  'pass', '#a78bfa',
                  'lake', '#60a5fa',
                  'viewpoint', '#a3e635',
                  'cave', '#f59e0b',
                  'beach', '#22d3ee',
                  'camp', '#fb923c',
                  '#d6d3d1',
                ],
              ],
              'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 6, 0.8, 12, 1.5],
              'circle-stroke-color': '#070b0a',
              'circle-opacity': 0.92,
            },
          },
          {
            id: 'spots-selected-ring',
            type: 'circle',
            source: 'trails-source',
            filter: ['==', ['get', 'id'], -1],
            paint: {
              'circle-radius': 14,
              'circle-color': 'transparent',
              'circle-stroke-width': 2.5,
              'circle-stroke-color': '#fbbf24',
            },
          },
          {
            id: 'spots-labels',
            type: 'symbol',
            source: 'trails-source',
            minzoom: 10.5,
            layout: {
              'text-field': ['get', 'name'],
              'text-font': ['Noto Sans Regular'],
              'text-size': 11,
              'text-offset': [0, 1.3],
              'text-anchor': 'top',
              'text-max-width': 12,
            },
            paint: {
              'text-color': '#f5f5f4',
              'text-halo-color': 'rgba(7, 11, 10, 0.9)',
              'text-halo-width': 1.5,
            },
          },
        ],
      },
    });

    map.on('load', () => {
      map.setTerrain({ source: 'terrain-dem', exaggeration: 1.45 });
      map.setSky({
        'sky-color': '#0b1815',
        'horizon-color': '#18362c',
        'horizon-fog-blend': 0.65,
        'fog-color': '#09110f',
        'fog-ground-blend': 0.35,
        'atmosphere-blend': 0.8,
      });
    });

    const popup = new maplibregl.Popup({
      closeButton: false,
      closeOnClick: false,
      offset: 12,
    });
    popupRef.current = popup;

    const handleHover = (e: maplibregl.MapLayerMouseEvent) => {
      const feat = e.features?.[0];
      if (!feat || !feat.properties) return;
      map.getCanvas().style.cursor = 'pointer';
      const p = feat.properties;
      const metaParts: string[] = [String(p.category || 'spot').toUpperCase()];
      if (p.distKm) metaParts.push(`${p.distKm} km`);
      if (p.elev) metaParts.push(`${p.elev} m`);
      popup
        .setLngLat(e.lngLat)
        .setHTML(
          `<div class="text-xs leading-snug">
            <div class="font-semibold text-stone-100">${p.name}</div>
            <div class="text-[10px] text-emerald-300/90 mt-0.5">${metaParts.join(' · ')}</div>
          </div>`
        )
        .addTo(map);
    };

    const handleLeave = () => {
      map.getCanvas().style.cursor = '';
      popup.remove();
    };

    const handleClick = (e: maplibregl.MapLayerMouseEvent) => {
      const feat = e.features?.[0];
      if (!feat || !feat.properties) return;
      const id = Number(feat.properties.id);
      const fullFeature = featuresByIdRef.current.get(id);
      if (fullFeature) {
        onSelectRef.current(fullFeature);
      }
    };

    for (const layerId of ['spots-circle', 'trails-line']) {
      map.on('mousemove', layerId, handleHover);
      map.on('mouseleave', layerId, handleLeave);
      map.on('click', layerId, handleClick);
    }

    // Stop auto-orbit if user interacts manually
    const stopOrbit = () => onStopOrbitRef.current();
    map.on('dragstart', stopOrbit);
    map.on('wheel', stopOrbit);
    map.on('touchstart', stopOrbit);

    mapRef.current = map;
    mapRefOut.current = map;

    return () => {
      popup.remove();
      map.remove();
      mapRef.current = null;
      mapRefOut.current = null;
    };
  }, [mapRefOut]);

  // Update GeoJSON data when collection loads
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !geojson) return;

    const index = new Map<number, TrailFeature>();
    for (const f of geojson.features) {
      index.set(f.properties.id, f);
    }
    featuresByIdRef.current = index;

    const applyData = () => {
      const src = map.getSource('trails-source') as maplibregl.GeoJSONSource | undefined;
      if (src) {
        src.setData(geojson as unknown as GeoJSON.FeatureCollection);
      }
    };

    if (map.isStyleLoaded()) {
      applyData();
    } else {
      map.once('load', applyData);
    }
  }, [geojson]);

  // Fly to collection center when switching collections
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !activeCollection) return;
    map.flyTo({
      center: activeCollection.center,
      zoom: activeCollection.zoom,
      pitch: activeCollection.pitch,
      bearing: activeCollection.bearing,
      duration: 1600,
      essential: true,
    });
  }, [activeCollection]);

  // Switch basemap visibility
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    const mapping: Record<BasemapStyleId, string> = {
      'dark-topo': 'layer-dark-topo',
      'open-topo': 'layer-open-topo',
      satellite: 'layer-satellite',
    };
    (Object.keys(mapping) as BasemapStyleId[]).forEach((id) => {
      const layerId = mapping[id];
      if (map.getLayer(layerId)) {
        map.setLayoutProperty(layerId, 'visibility', id === basemap ? 'visible' : 'none');
      }
    });
    if (map.getLayer('terrain-hillshade')) {
      map.setPaintProperty('terrain-hillshade', 'hillshade-exaggeration', basemap === 'dark-topo' ? 0.45 : 0.25);
    }
  }, [basemap]);

  // Update 3D terrain exaggeration
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    map.setTerrain({ source: 'terrain-dem', exaggeration });
  }, [exaggeration]);

  // Apply category + region + search filters to WebGL layers
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const baseConditions: FilterSpecification[] = [];
    if (categoryFilter === 'scouted') {
      baseConditions.push(['==', ['get', 'scouted'], true]);
    } else if (categoryFilter !== 'all') {
      baseConditions.push(['==', ['get', 'category'], categoryFilter]);
    }
    if (regionFilter !== 'all') {
      baseConditions.push(['==', ['get', 'region'], regionFilter]);
    }
    if (searchQuery.trim()) {
      const q = searchQuery.trim().toLowerCase();
      baseConditions.push([
        'any',
        ['in', q, ['downcase', ['get', 'name']]],
        ['in', q, ['downcase', ['get', 'region']]],
      ]);
    }

    const buildFilter = (geomType: 'Point' | 'LineString'): FilterSpecification => {
      return ['all', ['==', ['geometry-type'], geomType], ...baseConditions] as FilterSpecification;
    };

    const lineFilter = buildFilter('LineString');
    const pointFilter = buildFilter('Point');

    if (map.getLayer('trails-glow')) map.setFilter('trails-glow', lineFilter);
    if (map.getLayer('trails-line')) map.setFilter('trails-line', lineFilter);
    if (map.getLayer('spots-halo')) map.setFilter('spots-halo', pointFilter);
    if (map.getLayer('spots-circle')) map.setFilter('spots-circle', pointFilter);
  }, [categoryFilter, regionFilter, searchQuery, geojson]);

  // Highlight & flyTo selected feature
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const selId = selectedFeature?.properties.id ?? -1;
    if (map.getLayer('trails-selected-line')) {
      map.setFilter('trails-selected-line', [
        'all',
        ['==', ['geometry-type'], 'LineString'],
        ['==', ['get', 'id'], selId],
      ]);
    }
    if (map.getLayer('spots-selected-ring')) {
      map.setFilter('spots-selected-ring', [
        'all',
        ['==', ['geometry-type'], 'Point'],
        ['==', ['get', 'id'], selId],
      ]);
    }

    if (!selectedFeature) return;

    if (selectedFeature.geometry.type === 'Point') {
      map.flyTo({
        center: selectedFeature.geometry.coordinates,
        zoom: 13.5,
        pitch: 65,
        bearing: map.getBearing() + 18,
        duration: 1500,
        essential: true,
      });
    } else {
      const coords = selectedFeature.geometry.coordinates;
      const bounds = coords.reduce(
        (b, coord) => b.extend(coord as [number, number]),
        new maplibregl.LngLatBounds(coords[0], coords[0])
      );
      map.fitBounds(bounds, {
        padding: { top: 100, bottom: 140, left: 390, right: 390 },
        pitch: 60,
        maxZoom: 14.5,
        duration: 1500,
      });
    }
  }, [selectedFeature]);

  // Smooth 3D Drone Orbit animation loop
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !isOrbiting) return;

    let rafId = 0;
    let lastTime = performance.now();

    const step = (now: number) => {
      const dt = Math.min((now - lastTime) / 1000, 0.1);
      lastTime = now;
      if (mapRef.current) {
        const nextBearing = (mapRef.current.getBearing() + dt * 11) % 360;
        mapRef.current.setBearing(nextBearing);
      }
      rafId = requestAnimationFrame(step);
    };

    rafId = requestAnimationFrame(step);
    return () => cancelAnimationFrame(rafId);
  }, [isOrbiting]);

  return <div ref={containerRef} className="absolute inset-0 w-full h-full" />;
}
