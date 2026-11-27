import React from 'react';
import {
  Activity,
  ArrowUpRight,
  Columns2,
  Cpu,
  History,
  Layers,
  MapPin,
  Search,
  ShieldAlert,
  Sparkles,
  Trash2,
  Video,
} from 'lucide-react';
import { type NavPageId, useApp } from '../context/AppContext';
import { FEATURES } from '../data/features';
import { ModelUnavailableBanner } from '../components/common/StatusStates';
import { FeatureExplainerPanel } from '../components/visual/FeatureExplainerPanel';
import { UnderwaterHeroScene } from '../components/visual/UnderwaterHeroScene';

const FEATURE_ICONS: Partial<Record<NavPageId, React.ReactNode>> = {
  'aqua-awareness': <ShieldAlert className="w-4 h-4" />,
  'image-detection': <Cpu className="w-4 h-4" />,
  'video-detection': <Video className="w-4 h-4" />,
  'batch-processing': <Layers className="w-4 h-4" />,
  'image-enhancement': <Sparkles className="w-4 h-4" />,
  'lost-object-finder': <Search className="w-4 h-4" />,
  'spatial-analysis': <MapPin className="w-4 h-4" />,
  'pollution-monitoring': <Trash2 className="w-4 h-4" />,
  'image-comparison': <Columns2 className="w-4 h-4" />,
  history: <History className="w-4 h-4" />,
};

export const HomePage: React.FC = () => {
  const { modelStatus, setActivePage } = useApp();

  return (
    <div className="space-y-6">
      <UnderwaterHeroScene
        modelStatus={modelStatus}
        onStartDetection={() => setActivePage('image-detection')}
      />

      <ModelUnavailableBanner />

      {/* Interactive Feature Guide Explaining Every Project Capability */}
      <FeatureExplainerPanel />

      {/* Section Header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-[#00D5FF]" />
          <h2 className="text-base font-semibold text-[#EAF6FF]">Explore All Features</h2>
        </div>
        <span className="text-xs text-[#9DB7C9]">
          {FEATURES.length} Modules · {modelStatus?.supported_classes.length ?? 0} Active Classes
        </span>
      </div>

      {/* Visual Photo Cards for Every Feature */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        {FEATURES.map((feat) => (
          <button
            key={feat.id}
            type="button"
            onClick={() => setActivePage(feat.id)}
            className="group glass-panel rounded-2xl overflow-hidden text-left hover:border-[#00D5FF]/45 transition-all flex flex-col cursor-pointer"
          >
            <div className="relative h-36 overflow-hidden bg-[#031422]">
              <img
                src={feat.image}
                alt={feat.title}
                onError={(e) => {
                  (e.currentTarget as HTMLImageElement).src = '/assets/underwater-hero-scene.jpg';
                }}
                className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-[#031422]/90 via-[#031422]/25 to-transparent" />
              <span
                style={{ color: feat.accent, borderColor: `${feat.accent}44` }}
                className="absolute top-2.5 left-2.5 w-7 h-7 rounded-lg bg-[#031422]/75 border flex items-center justify-center backdrop-blur-sm"
              >
                {FEATURE_ICONS[feat.id]}
              </span>
              <span className="absolute top-2.5 right-2.5 px-2 py-0.5 rounded-md bg-[#031422]/75 border border-[#00D5FF]/15 text-[10px] text-[#9DB7C9] inline-flex items-center gap-1">
                {feat.section}
                <ArrowUpRight className="w-3 h-3 text-[#00D5FF] opacity-80 group-hover:opacity-100" />
              </span>
            </div>

            <div className="p-3.5 space-y-1 flex-1 flex flex-col justify-between">
              <h3 className="font-semibold text-sm text-[#EAF6FF] group-hover:text-[#00D5FF] transition-colors">
                {feat.title}
              </h3>
              <p className="text-xs text-[#9DB7C9] leading-snug line-clamp-2">{feat.shortDesc}</p>
            </div>
          </button>
        ))}
      </div>
    </div>
  );
};
