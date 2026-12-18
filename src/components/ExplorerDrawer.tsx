import { useMemo, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  ChevronLeft,
  ChevronRight,
  Compass,
  Mountain,
  Route,
  Sparkles,
  ArrowUpDown,
  MapPin,
} from 'lucide-react';
import { CATEGORY_META, FILTER_CATEGORIES } from '../lib/categories';
import type { CollectionMeta, TrailCategory, TrailFeature } from '../types/trail';

interface ExplorerDrawerProps {
  features: TrailFeature[];
  filteredFeatures: TrailFeature[];
  activeCollection: CollectionMeta | null;
  selectedFeature: TrailFeature | null;
  onSelectFeature: (feature: TrailFeature) => void;
  categoryFilter: 'all' | 'scouted' | TrailCategory;
  onCategoryChange: (cat: 'all' | 'scouted' | TrailCategory) => void;
  regionFilter: string;
  onRegionChange: (region: string) => void;
  sortBy: 'featured' | 'distance' | 'elevation' | 'name';
  onSortChange: (sort: 'featured' | 'distance' | 'elevation' | 'name') => void;
  isLoading: boolean;
}

const PAGE_SIZE = 50;

export function ExplorerDrawer({
  filteredFeatures,
  activeCollection,
  selectedFeature,
  onSelectFeature,
  categoryFilter,
  onCategoryChange,
  regionFilter,
  onRegionChange,
  sortBy,
  onSortChange,
  isLoading,
}: ExplorerDrawerProps) {
  const [isOpen, setIsOpen] = useState(true);
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);

  const visibleItems = useMemo(
    () => filteredFeatures.slice(0, visibleCount),
    [filteredFeatures, visibleCount]
  );

  const handleCategoryClick = (id: 'all' | 'scouted' | TrailCategory) => {
    setVisibleCount(PAGE_SIZE);
    onCategoryChange(id);
  };

  return (
    <>
      {/* Collapsed reopen pill */}
      <AnimatePresence>
        {!isOpen && (
          <motion.button
            initial={{ opacity: 0, x: -24 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -24 }}
            transition={{ type: 'spring', stiffness: 360, damping: 28 }}
            onClick={() => setIsOpen(true)}
            className="fixed left-4 top-24 z-20 flex items-center gap-2 rounded-full bg-stone-950/80 backdrop-blur-xl border border-white/12 px-3.5 py-2 text-xs font-medium text-stone-100 shadow-2xl hover:border-emerald-400/40 hover:bg-stone-900/90 transition-colors cursor-pointer"
          >
            <Compass className="w-4 h-4 text-emerald-400" />
            <span>Explore ({filteredFeatures.length.toLocaleString()})</span>
            <ChevronRight className="w-3.5 h-3.5 text-stone-400" />
          </motion.button>
        )}
      </AnimatePresence>

      {/* Main Left Glass Drawer */}
      <AnimatePresence>
        {isOpen && (
          <motion.aside
            initial={{ opacity: 0, x: -32 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -32 }}
            transition={{ type: 'spring', stiffness: 320, damping: 30 }}
            className="fixed left-3 sm:left-4 top-20 sm:top-22 bottom-4 z-20 w-[calc(100vw-1.5rem)] sm:w-[356px] flex flex-col rounded-2xl bg-stone-950/78 backdrop-blur-2xl border border-white/10 shadow-[0_24px_60px_rgba(0,0,0,0.65)] overflow-hidden"
          >
            {/* Header */}
            <div className="px-4 pt-3.5 pb-2.5 border-b border-white/8 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wider text-emerald-400">
                    {activeCollection?.shortTitle ?? 'Loading...'}
                  </span>
                  <span className="text-[11px] font-mono-tech text-stone-400">
                    {filteredFeatures.length.toLocaleString()} results
                  </span>
                </div>
                <p className="text-[11px] text-stone-400 truncate mt-0.5">
                  {activeCollection?.subtitle}
                </p>
              </div>
              <button
                onClick={() => setIsOpen(false)}
                title="Collapse panel"
                className="p-1.5 rounded-lg text-stone-400 hover:text-stone-100 hover:bg-white/8 transition-colors cursor-pointer"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
            </div>

            {/* Category Filter Chips */}
            <div className="px-3.5 py-2.5 border-b border-white/8 space-y-2.5">
              <div className="flex gap-1.5 overflow-x-auto pb-1 custom-scrollbar">
                {FILTER_CATEGORIES.map((cat) => {
                  const active = categoryFilter === cat.id;
                  return (
                    <button
                      key={cat.id}
                      onClick={() => handleCategoryClick(cat.id)}
                      className={`shrink-0 flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium border transition-all cursor-pointer ${
                        active
                          ? 'bg-emerald-500/20 border-emerald-400/50 text-emerald-200 shadow-[0_0_14px_rgba(16,185,129,0.2)]'
                          : 'bg-white/4 border-white/8 text-stone-300 hover:bg-white/8 hover:text-white'
                      }`}
                    >
                      {cat.id === 'scouted' && <Sparkles className="w-3 h-3 text-amber-400" />}
                      {cat.label}
                    </button>
                  );
                })}
              </div>

              {/* Region + Sort Row */}
              <div className="flex items-center gap-2">
                <select
                  value={regionFilter}
                  onChange={(e) => {
                    setVisibleCount(PAGE_SIZE);
                    onRegionChange(e.target.value);
                  }}
                  className="flex-1 min-w-0 bg-stone-900/90 border border-white/10 rounded-lg px-2.5 py-1.5 text-[11px] text-stone-200 focus:outline-none focus:border-emerald-400/50"
                >
                  <option value="all">All regions</option>
                  {activeCollection?.regions.map((r) => (
                    <option key={r.name} value={r.name}>
                      {r.name} ({r.count})
                    </option>
                  ))}
                </select>

                <div className="relative flex items-center">
                  <ArrowUpDown className="w-3 h-3 text-stone-400 absolute left-2 pointer-events-none" />
                  <select
                    value={sortBy}
                    onChange={(e) =>
                      onSortChange(e.target.value as 'featured' | 'distance' | 'elevation' | 'name')
                    }
                    className="bg-stone-900/90 border border-white/10 rounded-lg pl-6 pr-2 py-1.5 text-[11px] text-stone-200 focus:outline-none focus:border-emerald-400/50"
                  >
                    <option value="featured">Featured</option>
                    <option value="distance">Longest</option>
                    <option value="elevation">Highest</option>
                    <option value="name">A – Z</option>
                  </select>
                </div>
              </div>
            </div>

            {/* Trail / Spot List */}
            <div className="flex-1 overflow-y-auto p-2.5 space-y-1.5 custom-scrollbar">
              {isLoading ? (
                <div className="space-y-2 p-2">
                  {Array.from({ length: 6 }).map((_, idx) => (
                    <div
                      key={idx}
                      className="h-16 rounded-xl bg-white/5 animate-pulse border border-white/5"
                    />
                  ))}
                </div>
              ) : visibleItems.length === 0 ? (
                <div className="py-12 px-4 text-center">
                  <Mountain className="w-8 h-8 text-stone-600 mx-auto mb-2" />
                  <p className="text-xs text-stone-300 font-medium">No trails or spots match</p>
                  <p className="text-[11px] text-stone-500 mt-1">
                    Try clearing your search or switching regions.
                  </p>
                </div>
              ) : (
                <>
                  {visibleItems.map((feat) => {
                    const p = feat.properties;
                    const meta = CATEGORY_META[p.category] ?? CATEGORY_META.spot;
                    const isSelected = selectedFeature?.properties.id === p.id;
                    return (
                      <motion.button
                        key={p.id}
                        whileHover={{ x: 2 }}
                        whileTap={{ scale: 0.99 }}
                        onClick={() => onSelectFeature(feat)}
                        className={`w-full text-left p-2.5 rounded-xl border transition-all cursor-pointer group ${
                          isSelected
                            ? 'bg-emerald-500/14 border-emerald-400/50 shadow-[0_0_20px_rgba(16,185,129,0.14)]'
                            : 'bg-white/[0.03] border-white/[0.06] hover:bg-white/[0.07] hover:border-white/15'
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-1.5">
                              {p.scouted && (
                                <Sparkles className="w-3 h-3 text-amber-400 shrink-0" />
                              )}
                              <span className="text-[13px] font-medium text-stone-100 truncate group-hover:text-emerald-200 transition-colors">
                                {p.name}
                              </span>
                            </div>
                            <p className="text-[11px] text-stone-400 truncate mt-0.5">{p.region}</p>
                          </div>

                          <span
                            className={`shrink-0 px-2 py-0.5 rounded-full text-[10px] font-medium border ${meta.badgeBg} ${meta.badgeText}`}
                          >
                            {meta.label}
                          </span>
                        </div>

                        {(p.distKm || p.elev) && (
                          <div className="flex items-center gap-3 mt-2 text-[11px] font-mono-tech text-stone-300/90">
                            {p.distKm ? (
                              <span className="flex items-center gap-1">
                                <Route className="w-3 h-3 text-emerald-400" />
                                {p.distKm} km
                              </span>
                            ) : null}
                            {p.elev ? (
                              <span className="flex items-center gap-1">
                                <Mountain className="w-3 h-3 text-teal-400" />
                                {p.elev.toLocaleString()} m
                              </span>
                            ) : null}
                            <span className="ml-auto flex items-center gap-0.5 text-[10px] text-stone-500 group-hover:text-emerald-400 transition-colors">
                              <MapPin className="w-2.5 h-2.5" />
                              Fly 3D
                            </span>
                          </div>
                        )}
                      </motion.button>
                    );
                  })}

                  {visibleCount < filteredFeatures.length && (
                    <button
                      onClick={() => setVisibleCount((c) => c + PAGE_SIZE)}
                      className="w-full py-2.5 mt-1 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-xs font-medium text-emerald-300 transition-colors cursor-pointer"
                    >
                      Load more ({(filteredFeatures.length - visibleCount).toLocaleString()} remaining)
                    </button>
                  )}
                </>
              )}
            </div>
          </motion.aside>
        )}
      </AnimatePresence>
    </>
  );
}
