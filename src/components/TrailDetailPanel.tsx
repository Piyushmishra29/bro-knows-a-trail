import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  X,
  Orbit,
  Download,
  ExternalLink,
  Copy,
  Check,
  AlertTriangle,
  Route,
  Mountain,
  MapPin,
  Sparkles,
} from 'lucide-react';
import { CATEGORY_META } from '../lib/categories';
import { downloadFeatureAsGpx } from '../lib/gpx';
import type { TrailFeature } from '../types/trail';

interface TrailDetailPanelProps {
  feature: TrailFeature | null;
  onClose: () => void;
  isOrbiting: boolean;
  onToggleOrbit: () => void;
}

export function TrailDetailPanel({
  feature,
  onClose,
  isOrbiting,
  onToggleOrbit,
}: TrailDetailPanelProps) {
  const [copied, setCopied] = useState(false);

  if (!feature) return null;

  const p = feature.properties;
  const meta = CATEGORY_META[p.category] ?? CATEGORY_META.spot;
  const [lon, lat] = p.center;
  const coordText = `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
  const isLine = feature.geometry.type === 'LineString';

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(coordText);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard errors
    }
  };

  return (
    <AnimatePresence>
      <motion.div
        key={p.id}
        initial={{ opacity: 0, y: 24, scale: 0.97 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: 24, scale: 0.97 }}
        transition={{ type: 'spring', stiffness: 340, damping: 28 }}
        className="fixed right-3 sm:right-4 bottom-16 sm:bottom-20 z-20 w-[calc(100vw-1.5rem)] sm:w-[370px] rounded-2xl bg-stone-950/84 backdrop-blur-2xl border border-white/12 shadow-[0_24px_60px_rgba(0,0,0,0.75)] overflow-hidden"
      >
        {/* Top Accent Strip */}
        <div
          className="h-1 w-full"
          style={{
            background: p.scouted
              ? 'linear-gradient(90deg, #f59e0b, #fbbf24, #10b981)'
              : `linear-gradient(90deg, ${meta.color}, #10b981)`,
          }}
        />

        <div className="p-4 space-y-3.5">
          {/* Header */}
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-1.5 mb-1.5">
                <span
                  className={`px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wider border ${meta.badgeBg} ${meta.badgeText}`}
                >
                  {meta.label}
                </span>
                {p.scouted && (
                  <span className="flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-500/15 border border-amber-400/35 text-amber-300">
                    <Sparkles className="w-2.5 h-2.5" />
                    Scouted Spot
                  </span>
                )}
              </div>
              <h2 className="text-base font-bold text-stone-50 leading-snug">{p.name}</h2>
              <p className="text-xs text-stone-400 mt-0.5">{p.region}</p>
            </div>

            <button
              onClick={onClose}
              className="p-1.5 rounded-lg text-stone-400 hover:text-white hover:bg-white/10 transition-colors cursor-pointer shrink-0"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* Metrics Grid */}
          <div className="grid grid-cols-3 gap-2">
            <div className="rounded-xl bg-white/[0.04] border border-white/[0.07] p-2.5">
              <div className="text-[10px] text-stone-400 flex items-center gap-1">
                <Route className="w-3 h-3 text-emerald-400" />
                Length
              </div>
              <div className="text-sm font-semibold font-mono-tech text-stone-100 mt-0.5">
                {p.distKm ? `${p.distKm} km` : 'Pin'}
              </div>
            </div>

            <div className="rounded-xl bg-white/[0.04] border border-white/[0.07] p-2.5">
              <div className="text-[10px] text-stone-400 flex items-center gap-1">
                <Mountain className="w-3 h-3 text-teal-400" />
                Elevation
              </div>
              <div className="text-sm font-semibold font-mono-tech text-stone-100 mt-0.5">
                {p.elev ? `${p.elev.toLocaleString()} m` : '—'}
              </div>
            </div>

            <button
              onClick={handleCopy}
              title="Copy coordinates"
              className="rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.07] p-2.5 text-left transition-colors cursor-pointer"
            >
              <div className="text-[10px] text-stone-400 flex items-center justify-between">
                <span className="flex items-center gap-1">
                  <MapPin className="w-3 h-3 text-sky-400" />
                  Coords
                </span>
                {copied ? (
                  <Check className="w-3 h-3 text-emerald-400" />
                ) : (
                  <Copy className="w-3 h-3 text-stone-500" />
                )}
              </div>
              <div className="text-[11px] font-mono-tech text-stone-200 mt-0.5 truncate">
                {lat.toFixed(3)}, {lon.toFixed(3)}
              </div>
            </button>
          </div>

          {/* Description */}
          {p.desc && (
            <p className="text-xs text-stone-300 leading-relaxed bg-white/[0.03] rounded-xl p-2.5 border border-white/[0.06]">
              {p.desc}
            </p>
          )}

          {/* Safety Advisory (from repo README) */}
          <div className="flex items-start gap-2 rounded-xl bg-amber-500/10 border border-amber-400/20 px-3 py-2 text-[11px] text-amber-200/90 leading-snug">
            <AlertTriangle className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
            <span>
              {isLine
                ? 'OSM trail lines are unverified. Check satellite view & forest-department rules before heading out.'
                : 'Pins mark a location, not a guaranteed route. Verify access in satellite view & check forest permissions.'}
            </span>
          </div>

          {/* Action Buttons */}
          <div className="flex items-center gap-2 pt-0.5">
            <button
              onClick={onToggleOrbit}
              className={`flex-1 flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl text-xs font-semibold border transition-all cursor-pointer ${
                isOrbiting
                  ? 'bg-amber-500/20 border-amber-400/50 text-amber-200 shadow-[0_0_20px_rgba(245,158,11,0.2)]'
                  : 'bg-emerald-500 hover:bg-emerald-400 border-emerald-400 text-stone-950'
              }`}
            >
              <Orbit className={`w-3.5 h-3.5 ${isOrbiting ? 'animate-spin' : ''}`} />
              {isOrbiting ? 'Stop 3D Orbit' : '3D Orbit'}
            </button>

            <button
              onClick={() => downloadFeatureAsGpx(feature)}
              className="flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl text-xs font-medium bg-white/8 hover:bg-white/14 border border-white/10 text-stone-100 transition-colors cursor-pointer"
              title="Download GPX file"
            >
              <Download className="w-3.5 h-3.5 text-emerald-400" />
              GPX
            </button>

            <a
              href={`https://www.google.com/maps/search/?api=1&query=${lat},${lon}`}
              target="_blank"
              rel="noreferrer"
              className="flex items-center justify-center gap-1 py-2 px-2.5 rounded-xl text-xs font-medium bg-white/8 hover:bg-white/14 border border-white/10 text-stone-200 transition-colors"
              title="Open in Google Maps"
            >
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          </div>
        </div>
      </motion.div>
    </AnimatePresence>
  );
}
