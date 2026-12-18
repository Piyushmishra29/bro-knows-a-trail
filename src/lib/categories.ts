import type { TrailCategory } from '../types/trail';

export interface CategoryMeta {
  id: TrailCategory;
  label: string;
  color: string;
  badgeBg: string;
  badgeText: string;
}

export const CATEGORY_META: Record<TrailCategory, CategoryMeta> = {
  trail: {
    id: 'trail',
    label: 'Mapped Trail',
    color: '#10b981',
    badgeBg: 'bg-emerald-500/15 border-emerald-500/30',
    badgeText: 'text-emerald-300',
  },
  peak: {
    id: 'peak',
    label: 'Peak / Hill',
    color: '#34d399',
    badgeBg: 'bg-teal-500/15 border-teal-500/30',
    badgeText: 'text-teal-300',
  },
  waterfall: {
    id: 'waterfall',
    label: 'Waterfall',
    color: '#38bdf8',
    badgeBg: 'bg-sky-500/15 border-sky-500/30',
    badgeText: 'text-sky-300',
  },
  fort: {
    id: 'fort',
    label: 'Fort / Ruin',
    color: '#fb7185',
    badgeBg: 'bg-rose-500/15 border-rose-500/30',
    badgeText: 'text-rose-300',
  },
  pass: {
    id: 'pass',
    label: 'Mountain Pass',
    color: '#a78bfa',
    badgeBg: 'bg-violet-500/15 border-violet-500/30',
    badgeText: 'text-violet-300',
  },
  lake: {
    id: 'lake',
    label: 'Alpine Lake',
    color: '#60a5fa',
    badgeBg: 'bg-blue-500/15 border-blue-500/30',
    badgeText: 'text-blue-300',
  },
  viewpoint: {
    id: 'viewpoint',
    label: 'Viewpoint',
    color: '#a3e635',
    badgeBg: 'bg-lime-500/15 border-lime-500/30',
    badgeText: 'text-lime-300',
  },
  cave: {
    id: 'cave',
    label: 'Cave',
    color: '#f59e0b',
    badgeBg: 'bg-amber-500/15 border-amber-500/30',
    badgeText: 'text-amber-300',
  },
  beach: {
    id: 'beach',
    label: 'Coast / Surf',
    color: '#22d3ee',
    badgeBg: 'bg-cyan-500/15 border-cyan-500/30',
    badgeText: 'text-cyan-300',
  },
  camp: {
    id: 'camp',
    label: 'Camp / Hut',
    color: '#fb923c',
    badgeBg: 'bg-orange-500/15 border-orange-500/30',
    badgeText: 'text-orange-300',
  },
  spot: {
    id: 'spot',
    label: 'Spot / Landmark',
    color: '#e7e5e4',
    badgeBg: 'bg-stone-500/20 border-stone-400/30',
    badgeText: 'text-stone-300',
  },
};

export const FILTER_CATEGORIES: { id: 'all' | 'scouted' | TrailCategory; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'scouted', label: 'Scouted' },
  { id: 'trail', label: 'Trails' },
  { id: 'peak', label: 'Peaks' },
  { id: 'waterfall', label: 'Waterfalls' },
  { id: 'fort', label: 'Forts' },
  { id: 'pass', label: 'Passes' },
  { id: 'lake', label: 'Lakes' },
  { id: 'viewpoint', label: 'Viewpoints' },
];
