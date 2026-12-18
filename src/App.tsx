import { useEffect, useMemo, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import type { Map as MapLibreMap } from 'maplibre-gl';
import {
  Compass,
  Github,
  Layers,
  Mountain,
  Orbit,
  Plus,
  Minus,
  Search,
  X,
  Box,
} from 'lucide-react';
import { TrailMap3D } from './components/TrailMap3D';
import { ExplorerDrawer } from './components/ExplorerDrawer';
import { TrailDetailPanel } from './components/TrailDetailPanel';
import type {
  BasemapStyleId,
  CollectionMeta,
  TrailCategory,
  TrailCollectionGeoJSON,
  TrailFeature,
} from './types/trail';

export function App() {
  const [collections, setCollections] = useState<CollectionMeta[]>([]);
  const [activeCollectionId, setActiveCollectionId] = useState<string>('all-trails');
  const [geojson, setGeojson] = useState<TrailCollectionGeoJSON | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  const [selectedFeature, setSelectedFeature] = useState<TrailFeature | null>(null);
  const [categoryFilter, setCategoryFilter] = useState<'all' | 'scouted' | TrailCategory>('all');
  const [regionFilter, setRegionFilter] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [sortBy, setSortBy] = useState<'featured' | 'distance' | 'elevation' | 'name'>('featured');

  const [basemap, setBasemap] = useState<BasemapStyleId>('dark-topo');
  const [exaggeration, setExaggeration] = useState<number>(1.45);
  const [isOrbiting, setIsOrbiting] = useState<boolean>(false);

  const mapRef = useRef<MapLibreMap | null>(null);
  const cacheRef = useRef<Map<string, TrailCollectionGeoJSON>>(new Map());
  const searchInputRef = useRef<HTMLInputElement | null>(null);

  // Load collections manifest
  useEffect(() => {
    fetch('/data/collections.json')
      .then((res) => res.json())
      .then((data: CollectionMeta[]) => {
        setCollections(data);
        if (data.length > 0 && !data.some((c) => c.id === activeCollectionId)) {
          setActiveCollectionId(data[0].id);
        }
      })
      .catch((err) => console.error('Failed to load collections.json:', err));
  }, []);

  // Load active GeoJSON with in-memory cache
  useEffect(() => {
    if (!activeCollectionId) return;
    let cancelled = false;

    const cached = cacheRef.current.get(activeCollectionId);
    if (cached) {
      setGeojson(cached);
      setIsLoading(false);
      return;
    }

    setIsLoading(true);
    fetch(`/data/${activeCollectionId}.geojson`)
      .then((res) => res.json())
      .then((data: TrailCollectionGeoJSON) => {
        if (cancelled) return;
        cacheRef.current.set(activeCollectionId, data);
        setGeojson(data);
        setIsLoading(false);
      })
      .catch((err) => {
        if (!cancelled) {
          console.error('Failed to load geojson:', err);
          setIsLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [activeCollectionId]);

  // Keyboard shortcut Cmd/Ctrl + K for search
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const activeCollection = useMemo(
    () => collections.find((c) => c.id === activeCollectionId) ?? null,
    [collections, activeCollectionId]
  );

  const handleSelectCollection = (id: string) => {
    if (id === activeCollectionId) return;
    setIsOrbiting(false);
    setSelectedFeature(null);
    setCategoryFilter('all');
    setRegionFilter('all');
    setSearchQuery('');
    setActiveCollectionId(id);
  };

  const filteredFeatures = useMemo(() => {
    if (!geojson) return [];
    const q = searchQuery.trim().toLowerCase();

    const list = geojson.features.filter((f) => {
      const p = f.properties;
      if (categoryFilter === 'scouted' && !p.scouted) return false;
      if (categoryFilter !== 'all' && categoryFilter !== 'scouted' && p.category !== categoryFilter) {
        return false;
      }
      if (regionFilter !== 'all' && p.region !== regionFilter) return false;
      if (q && !p.name.toLowerCase().includes(q) && !p.region.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });

    if (sortBy === 'distance') {
      return [...list].sort((a, b) => (b.properties.distKm ?? 0) - (a.properties.distKm ?? 0));
    }
    if (sortBy === 'elevation') {
      return [...list].sort((a, b) => (b.properties.elev ?? 0) - (a.properties.elev ?? 0));
    }
    if (sortBy === 'name') {
      return [...list].sort((a, b) => a.properties.name.localeCompare(b.properties.name));
    }
    // Featured: scouted spots first, then trails with distance, then rest
    return [...list].sort((a, b) => {
      const sa = a.properties.scouted ? 2 : a.properties.distKm ? 1 : 0;
      const sb = b.properties.scouted ? 2 : b.properties.distKm ? 1 : 0;
      return sb - sa;
    });
  }, [geojson, categoryFilter, regionFilter, searchQuery, sortBy]);

  const handleTogglePitch = () => {
    const map = mapRef.current;
    if (!map) return;
    const is3D = map.getPitch() > 25;
    map.easeTo({ pitch: is3D ? 0 : 62, duration: 700 });
  };

  const handleResetNorth = () => {
    const map = mapRef.current;
    if (!map) return;
    setIsOrbiting(false);
    map.easeTo({ bearing: 0, pitch: 55, duration: 700 });
  };

  return (
    <div className="relative w-screen h-screen overflow-hidden bg-[#070b0a] select-none">
      {/* Full-Bleed 3D Terrain Map */}
      <TrailMap3D
        geojson={geojson}
        activeCollection={activeCollection}
        selectedFeature={selectedFeature}
        onSelectFeature={(feat) => {
          setIsOrbiting(false);
          setSelectedFeature(feat);
        }}
        basemap={basemap}
        exaggeration={exaggeration}
        isOrbiting={isOrbiting}
        onStopOrbit={() => setIsOrbiting(false)}
        categoryFilter={categoryFilter}
        regionFilter={regionFilter}
        searchQuery={searchQuery}
        mapRefOut={mapRef}
      />

      {/* Top Floating Glass Bar */}
      <motion.header
        initial={{ opacity: 0, y: -20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ type: 'spring', stiffness: 300, damping: 28 }}
        className="fixed top-3 left-3 right-3 sm:top-4 sm:left-4 sm:right-4 z-30 flex flex-wrap items-center justify-between gap-2.5 pointer-events-none"
      >
        {/* Brand + Search */}
        <div className="flex items-center gap-2.5 pointer-events-auto">
          <div className="flex items-center gap-2.5 rounded-2xl bg-stone-950/80 backdrop-blur-2xl border border-white/10 px-3.5 py-2 shadow-2xl">
            <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-emerald-400 to-teal-600 flex items-center justify-center shadow-[0_0_20px_rgba(16,185,129,0.35)]">
              <Mountain className="w-4 h-4 text-stone-950 stroke-[2.5]" />
            </div>
            <div className="hidden sm:block">
              <h1 className="text-sm font-bold tracking-tight text-stone-50 leading-none">
                Bro Knows A Trail
              </h1>
              <p className="text-[10px] text-emerald-400/90 font-medium mt-0.5">
                Worth the detour · Open Source 3D
              </p>
            </div>
          </div>

          {/* Search Input */}
          <div className="relative flex items-center rounded-2xl bg-stone-950/80 backdrop-blur-2xl border border-white/10 shadow-2xl focus-within:border-emerald-400/50 transition-colors">
            <Search className="w-3.5 h-3.5 text-stone-400 ml-3 shrink-0" />
            <input
              ref={searchInputRef}
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search peaks, forts, trails… (⌘K)"
              className="w-44 sm:w-64 bg-transparent px-2.5 py-2 text-xs text-stone-100 placeholder:text-stone-500 focus:outline-none"
            />
            {searchQuery && (
              <button
                onClick={() => setSearchQuery('')}
                className="p-1.5 mr-1 text-stone-400 hover:text-white cursor-pointer"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>

        {/* Collection Switcher Pills + GitHub */}
        <div className="flex items-center gap-2 pointer-events-auto overflow-x-auto max-w-full">
          <div className="flex items-center gap-1 rounded-2xl bg-stone-950/80 backdrop-blur-2xl border border-white/10 p-1 shadow-2xl">
            {collections.map((col) => {
              const active = col.id === activeCollectionId;
              return (
                <button
                  key={col.id}
                  onClick={() => handleSelectCollection(col.id)}
                  className={`relative px-3 py-1.5 rounded-xl text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
                    active ? 'text-stone-950 font-semibold' : 'text-stone-300 hover:text-white'
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="collectionPill"
                      transition={{ type: 'spring', stiffness: 380, damping: 30 }}
                      className="absolute inset-0 rounded-xl bg-gradient-to-r from-emerald-400 to-teal-400 shadow-[0_0_18px_rgba(52,211,153,0.4)]"
                    />
                  )}
                  <span className="relative z-10">{col.shortTitle}</span>
                </button>
              );
            })}
          </div>

          <a
            href="https://github.com/Piyushmishra29/bro-knows-a-trail"
            target="_blank"
            rel="noreferrer"
            title="Open Source on GitHub"
            className="hidden md:flex items-center gap-1.5 rounded-2xl bg-stone-950/80 backdrop-blur-2xl border border-white/10 hover:border-emerald-400/40 px-3 py-2 text-xs font-medium text-stone-200 hover:text-white shadow-2xl transition-colors"
          >
            <Github className="w-4 h-4 text-emerald-400" />
            <span>Open Source</span>
          </a>
        </div>
      </motion.header>

      {/* Left Explorer Drawer */}
      <ExplorerDrawer
        features={geojson?.features ?? []}
        filteredFeatures={filteredFeatures}
        activeCollection={activeCollection}
        selectedFeature={selectedFeature}
        onSelectFeature={(feat) => {
          setIsOrbiting(false);
          setSelectedFeature(feat);
        }}
        categoryFilter={categoryFilter}
        onCategoryChange={setCategoryFilter}
        regionFilter={regionFilter}
        onRegionChange={setRegionFilter}
        sortBy={sortBy}
        onSortChange={setSortBy}
        isLoading={isLoading}
      />

      {/* Right Selected Trail / Spot Detail Card */}
      <TrailDetailPanel
        feature={selectedFeature}
        onClose={() => {
          setIsOrbiting(false);
          setSelectedFeature(null);
        }}
        isOrbiting={isOrbiting}
        onToggleOrbit={() => setIsOrbiting((o) => !o)}
      />

      {/* Bottom-Right 3D Camera & Basemap Controls */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.15, type: 'spring', stiffness: 300, damping: 28 }}
        className="fixed right-3 sm:right-4 bottom-3 sm:bottom-4 z-20 flex items-center gap-2"
      >
        {/* Basemap Switcher */}
        <div className="flex items-center gap-1 rounded-xl bg-stone-950/82 backdrop-blur-2xl border border-white/10 p-1 shadow-2xl">
          <Layers className="w-3.5 h-3.5 text-stone-400 ml-1.5 mr-0.5 hidden sm:block" />
          {(
            [
              { id: 'dark-topo', label: 'Dark 3D' },
              { id: 'open-topo', label: 'Topo' },
              { id: 'satellite', label: 'Satellite' },
            ] as { id: BasemapStyleId; label: string }[]
          ).map((bm) => (
            <button
              key={bm.id}
              onClick={() => setBasemap(bm.id)}
              className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition-colors cursor-pointer ${
                basemap === bm.id
                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-400/40'
                  : 'text-stone-400 hover:text-stone-100'
              }`}
            >
              {bm.label}
            </button>
          ))}
        </div>

        {/* 3D Controls */}
        <div className="flex items-center gap-1 rounded-xl bg-stone-950/82 backdrop-blur-2xl border border-white/10 p-1 shadow-2xl">
          <button
            onClick={() => setIsOrbiting((o) => !o)}
            title="Toggle 3D Drone Orbit"
            className={`p-1.5 rounded-lg transition-colors cursor-pointer ${
              isOrbiting
                ? 'bg-amber-500/20 text-amber-300'
                : 'text-stone-300 hover:text-white hover:bg-white/8'
            }`}
          >
            <Orbit className={`w-4 h-4 ${isOrbiting ? 'animate-spin' : ''}`} />
          </button>

          <button
            onClick={() => setExaggeration((e) => (e === 1.45 ? 2.2 : 1.45))}
            title={`Terrain Exaggeration (${exaggeration}x)`}
            className="px-2 py-1 rounded-lg text-[11px] font-mono-tech text-stone-300 hover:text-white hover:bg-white/8 transition-colors cursor-pointer"
          >
            {exaggeration}x
          </button>

          <button
            onClick={handleTogglePitch}
            title="Toggle 3D Tilt / 2D Top-Down"
            className="p-1.5 rounded-lg text-stone-300 hover:text-white hover:bg-white/8 transition-colors cursor-pointer"
          >
            <Box className="w-4 h-4" />
          </button>

          <button
            onClick={handleResetNorth}
            title="Reset North"
            className="p-1.5 rounded-lg text-stone-300 hover:text-white hover:bg-white/8 transition-colors cursor-pointer"
          >
            <Compass className="w-4 h-4" />
          </button>

          <button
            onClick={() => mapRef.current?.zoomIn({ duration: 300 })}
            title="Zoom in"
            className="p-1.5 rounded-lg text-stone-300 hover:text-white hover:bg-white/8 transition-colors cursor-pointer hidden sm:block"
          >
            <Plus className="w-4 h-4" />
          </button>

          <button
            onClick={() => mapRef.current?.zoomOut({ duration: 300 })}
            title="Zoom out"
            className="p-1.5 rounded-lg text-stone-300 hover:text-white hover:bg-white/8 transition-colors cursor-pointer hidden sm:block"
          >
            <Minus className="w-4 h-4" />
          </button>
        </div>
      </motion.div>
    </div>
  );
}

export default App;
