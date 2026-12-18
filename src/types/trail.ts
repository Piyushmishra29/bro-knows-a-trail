export type TrailCategory =
  | 'trail'
  | 'peak'
  | 'waterfall'
  | 'fort'
  | 'pass'
  | 'lake'
  | 'viewpoint'
  | 'cave'
  | 'beach'
  | 'camp'
  | 'spot';

export interface TrailProperties {
  id: number;
  name: string;
  category: TrailCategory;
  region: string;
  scouted: boolean;
  center: [number, number];
  desc?: string;
  elev?: number;
  distKm?: number;
}

export type TrailGeometry =
  | {
      type: 'Point';
      coordinates: [number, number];
    }
  | {
      type: 'LineString';
      coordinates: [number, number][];
    };

export interface TrailFeature {
  type: 'Feature';
  geometry: TrailGeometry;
  properties: TrailProperties;
}

export interface TrailCollectionGeoJSON {
  type: 'FeatureCollection';
  features: TrailFeature[];
}

export interface CollectionMeta {
  id: string;
  title: string;
  shortTitle: string;
  subtitle: string;
  center: [number, number];
  zoom: number;
  pitch: number;
  bearing: number;
  stats: {
    total: number;
    points: number;
    trails: number;
    scouted: number;
  };
  regions: { name: string; count: number }[];
}

export type BasemapStyleId = 'dark-topo' | 'open-topo' | 'satellite';
