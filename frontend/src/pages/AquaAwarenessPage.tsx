import React, { useMemo, useState } from 'react';
import {
  Camera,
  CheckCircle2,
  ExternalLink,
  Info,
  Map as MapIcon,
  Search,
  ShieldAlert,
  Volume2,
  X,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { DANGEROUS_SPECIES, type DangerousSpeciesProfile } from '../data/aquaAwareness';
import { PageHeader } from '../components/layout/PageHeader';

type FilterMode = 'all' | 'extreme' | 'harmful' | 'model_flagged';

export const AquaAwarenessPage: React.FC = () => {
  const { setActivePage, modelStatus, speechSupported, isSpeaking, speakAnnouncement, stopAnnouncement } = useApp();
  const [search, setSearch] = useState('');
  const [filterMode, setFilterMode] = useState<FilterMode>('all');
  const [selectedSpecies, setSelectedSpecies] = useState<DangerousSpeciesProfile | null>(null);

  const activeClassesSet = useMemo(
    () => new Set((modelStatus?.supported_classes ?? []).map((c) => c.toLowerCase())),
    [modelStatus],
  );

  const filteredSpecies = useMemo(() => {
    const q = search.trim().toLowerCase();
    return DANGEROUS_SPECIES.filter((sp) => {
      if (filterMode === 'extreme' && sp.riskTier !== 'Extreme Danger') return false;
      if (filterMode === 'harmful' && sp.severity !== 'harmful') return false;
      if (
        filterMode === 'model_flagged' &&
        !sp.matchedModelClasses.some((cls) => activeClassesSet.has(cls.toLowerCase()))
      ) {
        return false;
      }
      if (q) {
        const hay = `${sp.name} ${sp.scientificName} ${sp.hazardSummary} ${sp.riskTier}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [search, filterMode, activeClassesSet]);

  const handleSpeakSpecies = (sp: DangerousSpeciesProfile) => {
    if (isSpeaking) {
      stopAnnouncement();
      return;
    }
    speakAnnouncement(
      `${sp.name}, risk level ${sp.riskTier}. ${sp.hazardSummary} Safety precaution: ${sp.precaution}`,
    );
  };

  const handleSpeakSafetyOverview = () => {
    if (isSpeaking) {
      stopAnnouncement();
      return;
    }
    speakAnnouncement(
      'AquaAwareness Safety Guide covers 10 dangerous marine animals: Box Jellyfish, Portuguese Man o War, Stingray, Reef Stonefish, Red Lionfish, Sea Snake, Sea Urchin, Cone Snail, Blue-Ringed Octopus, and Saltwater Crocodile. When Image or Video Detection identifies sharks, jellyfish, rays, eels, or unfamiliar marine shells, AquaVision warns harmful or dangerous immediately.',
    );
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="AquaAwareness — Dangerous Marine Living Beings"
        subtitle="Visual recognition guide for venomous & dangerous marine animals with automated harmful/dangerous alerts during AI image and video detection."
        badge="10 High-Risk Species"
        actions={
          <>
            {speechSupported && (
              <button
                type="button"
                onClick={handleSpeakSafetyOverview}
                className="px-3.5 py-2 rounded-xl bg-[#00E0B8]/15 border border-[#00E0B8]/35 text-[#00E0B8] text-xs font-medium inline-flex items-center gap-1.5 cursor-pointer"
              >
                <Volume2 className="w-3.5 h-3.5" />
                {isSpeaking ? 'Stop Audio' : 'Read Safety Briefing'}
              </button>
            )}
            <button
              type="button"
              onClick={() => setActivePage('aquasafe-map')}
              className="px-3.5 py-2 rounded-xl bg-[#031422]/80 border border-[#00D5FF]/40 text-[#00D5FF] text-xs font-medium inline-flex items-center gap-1.5 cursor-pointer"
            >
              <MapIcon className="w-3.5 h-3.5" />
              Open AquaSafe Map
            </button>
            <button
              type="button"
              onClick={() => setActivePage('image-detection')}
              className="px-4 py-2 rounded-xl bg-[#00D5FF] hover:bg-[#00E0B8] text-[#061522] font-semibold text-xs inline-flex items-center gap-1.5 cursor-pointer"
            >
              <Camera className="w-3.5 h-3.5" />
              Scan Photo in AI Detector
            </button>
          </>
        }
      />

      {/* Transparent AI Detection vs Visual Reference Notice */}
      <div className="glass-panel rounded-2xl p-4 flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs">
        <div className="flex items-start gap-2.5">
          <ShieldAlert className="w-4 h-4 text-[#FF5C68] shrink-0 mt-0.5" />
          <div className="space-y-0.5 text-[#CBE3F4]">
            <div>
              <strong className="text-[#EAF6FF]">Live Hazard Detection Alerts:</strong> Whenever Image or Video Detection finds{' '}
              <span className="text-[#FF5C68] font-medium">shark</span>,{' '}
              <span className="text-[#FF5C68] font-medium">jellyfish</span>,{' '}
              <span className="text-[#FFB547] font-medium">ray</span>,{' '}
              <span className="text-[#FFB547] font-medium">eel</span>, or{' '}
              <span className="text-[#FFB547] font-medium">shells</span>, AquaVision automatically flags them{' '}
              <strong className="text-[#EAF6FF]">Dangerous / Harmful</strong> in the UI and reads the warning aloud.
            </div>
            <div className="text-[#9DB7C9]">
              Species without dedicated classes in the active 13-class MBARI weights (such as Stonefish, Lionfish, Sea Snake, Sea Urchin, Blue-Ringed Octopus, and Saltwater Crocodile) are provided as visual identification cards with transparent coverage notes.
            </div>
          </div>
        </div>
      </div>

      {/* Filter & Search Bar */}
      <div className="glass-panel rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-sm">
          <Search className="w-4 h-4 text-[#9DB7C9] absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search species (e.g. jellyfish, stonefish, snake)..."
            className="w-full rounded-xl bg-[#031422]/80 border border-[#075985]/70 pl-9 pr-3 py-2 text-xs text-[#EAF6FF] placeholder:text-[#9DB7C9]/60"
          />
        </div>

        <div className="flex flex-wrap gap-1.5">
          {[
            { id: 'all', label: `All Species (${DANGEROUS_SPECIES.length})` },
            { id: 'extreme', label: 'Extreme / High Danger' },
            { id: 'harmful', label: 'Harmful / Spines' },
            { id: 'model_flagged', label: 'Active Model-Flagged' },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setFilterMode(tab.id as FilterMode)}
              className={`px-3 py-1.5 rounded-full text-xs border transition-colors cursor-pointer ${
                filterMode === tab.id
                  ? 'bg-[#FF5C68] text-white border-[#FF5C68] font-semibold'
                  : 'bg-[#031422]/65 text-[#9DB7C9] border-[#00D5FF]/15 hover:text-[#EAF6FF]'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Species Photo Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
        {filteredSpecies.map((sp) => {
          const modelCovered = sp.matchedModelClasses.some((cls) => activeClassesSet.has(cls.toLowerCase()));
          const isExtreme = sp.severity === 'dangerous';

          return (
            <div
              key={sp.slug}
              className="glass-panel rounded-2xl overflow-hidden flex flex-col justify-between border hover:border-[#FF5C68]/45 transition-all"
            >
              <div>
                <button
                  type="button"
                  onClick={() => setSelectedSpecies(sp)}
                  className="relative w-full h-52 overflow-hidden bg-[#031422] block text-left cursor-pointer group"
                >
                  <img
                    src={sp.image}
                    alt={`${sp.name} (${sp.scientificName})`}
                    className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-[#031422] via-transparent to-[#031422]/30" />

                  <span
                    className={`absolute top-3 left-3 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border backdrop-blur-sm ${
                      isExtreme
                        ? 'bg-[#FF5C68]/25 border-[#FF5C68]/60 text-[#FFD1D6]'
                        : 'bg-[#FFB547]/25 border-[#FFB547]/60 text-[#FFE5B8]'
                    }`}
                  >
                    {sp.riskTier}
                  </span>

                  {modelCovered && (
                    <span className="absolute top-3 right-3 px-2 py-0.5 rounded-full bg-[#35D07F]/20 border border-[#35D07F]/50 text-[10px] text-[#35D07F] inline-flex items-center gap-1 backdrop-blur-sm">
                      <CheckCircle2 className="w-3 h-3" /> Model-Flagged
                    </span>
                  )}

                  <div className="absolute bottom-3 left-3 right-3">
                    <h2 className="text-base font-bold text-[#EAF6FF] leading-tight">{sp.name}</h2>
                    <div className="text-[11px] italic text-[#00D5FF]">{sp.scientificName}</div>
                  </div>
                </button>

                <div className="p-4 space-y-3 text-xs">
                  <div>
                    <div className="text-[10px] uppercase tracking-wider text-[#FF5C68] font-semibold mb-0.5">
                      Why Harmful / Dangerous
                    </div>
                    <p className="text-[#CBE3F4] leading-relaxed">{sp.hazardSummary}</p>
                  </div>

                  <div>
                    <div className="text-[10px] uppercase tracking-wider text-[#00E0B8] font-semibold mb-0.5">
                      Safety &amp; First-Aid Precaution
                    </div>
                    <p className="text-[#9DB7C9] leading-relaxed">{sp.precaution}</p>
                  </div>

                  <div className="rounded-xl bg-[#031422]/65 border border-[#00D5FF]/15 p-2.5 flex items-start gap-2 text-[11px] text-[#9DB7C9]">
                    <Info className="w-3.5 h-3.5 text-[#00D5FF] shrink-0 mt-0.5" />
                    <span>{sp.modelCoverageNote}</span>
                  </div>
                </div>
              </div>

              <div className="px-4 py-3 border-t border-[#00D5FF]/12 flex items-center justify-between gap-2 text-[11px] text-[#9DB7C9]">
                <a
                  href={sp.commonsUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 hover:text-[#00D5FF] truncate"
                  title={`${sp.attribution} (${sp.license})`}
                >
                  <ExternalLink className="w-3 h-3 shrink-0" />
                  <span className="truncate">
                    Wikimedia · {sp.license}
                  </span>
                </a>

                <div className="flex items-center gap-1.5 shrink-0">
                  {speechSupported && (
                    <button
                      type="button"
                      onClick={() => handleSpeakSpecies(sp)}
                      className="px-2.5 py-1 rounded-lg bg-[#00E0B8]/15 border border-[#00E0B8]/35 text-[#00E0B8] inline-flex items-center gap-1 cursor-pointer"
                    >
                      <Volume2 className="w-3 h-3" /> Read Warning
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setSelectedSpecies(sp)}
                    className="px-2.5 py-1 rounded-lg bg-[#031422]/80 border border-[#00D5FF]/25 text-[#EAF6FF] hover:border-[#00D5FF] cursor-pointer"
                  >
                    Inspect
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Enlarged Photo & Safety Modal */}
      {selectedSpecies && (
        <div
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={() => setSelectedSpecies(null)}
        >
          <div
            className="glass-panel rounded-2xl max-w-2xl w-full overflow-hidden border border-[#FF5C68]/40"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="relative h-72 sm:h-80 bg-[#031422]">
              <img
                src={selectedSpecies.image}
                alt={selectedSpecies.name}
                className="w-full h-full object-contain"
              />
              <button
                type="button"
                onClick={() => setSelectedSpecies(null)}
                aria-label="Close modal"
                className="absolute top-3 right-3 p-1.5 rounded-lg bg-[#031422]/80 border border-[#00D5FF]/30 text-[#EAF6FF] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-lg font-bold text-[#EAF6FF]">{selectedSpecies.name}</h3>
                  <div className="text-[#00D5FF] italic">{selectedSpecies.scientificName}</div>
                </div>
                <span className="px-3 py-1 rounded-full bg-[#FF5C68]/20 border border-[#FF5C68]/50 text-[#FF5C68] font-semibold">
                  {selectedSpecies.riskTier}
                </span>
              </div>
              <p className="text-[#CBE3F4] leading-relaxed">{selectedSpecies.hazardSummary}</p>
              <p className="text-[#00E0B8] leading-relaxed">
                <strong>Precaution:</strong> {selectedSpecies.precaution}
              </p>
              <div className="text-[11px] text-[#9DB7C9] pt-2 border-t border-[#00D5FF]/15 flex flex-wrap justify-between gap-2">
                <span>
                  Photo credit: {selectedSpecies.attribution} ({selectedSpecies.license})
                </span>
                <a
                  href={selectedSpecies.commonsUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="text-[#00D5FF] hover:underline inline-flex items-center gap-1"
                >
                  Wikimedia Source <ExternalLink className="w-3 h-3" />
                </a>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
