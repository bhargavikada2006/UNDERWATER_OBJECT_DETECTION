import React, { useMemo } from 'react';
import { ArrowRight, ShieldAlert } from 'lucide-react';
import type { DetectionItemOut } from '../../types/api';
import { assessDetectionHazards } from '../../data/aquaAwareness';

interface HazardAlertBannerProps {
  items: DetectionItemOut[];
  onOpenAwareness: () => void;
}

export const HazardAlertBanner: React.FC<HazardAlertBannerProps> = ({ items, onOpenAwareness }) => {
  const summary = useMemo(() => assessDetectionHazards(items), [items]);
  if (!summary.hasHazard) return null;

  const isSevere = summary.highestSeverity === 'dangerous';

  return (
    <div
      role="alert"
      className={`rounded-2xl border p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
        isSevere
          ? 'border-[#FF5C68]/55 bg-[#FF5C68]/12 text-[#EAF6FF]'
          : 'border-[#FFB547]/55 bg-[#FFB547]/12 text-[#EAF6FF]'
      }`}
    >
      <div className="flex items-start gap-3">
        <ShieldAlert
          className={`w-5 h-5 shrink-0 mt-0.5 ${isSevere ? 'text-[#FF5C68]' : 'text-[#FFB547]'}`}
        />
        <div className="space-y-1 text-xs">
          <div className="font-semibold text-sm flex flex-wrap items-center gap-2">
            <span>
              {isSevere
                ? 'Dangerous / Harmful Living Being Detected'
                : 'Harmful / Caution Marine Organism Detected'}
            </span>
            <span
              className={`px-2 py-0.5 rounded-full text-[10px] uppercase tracking-wider border ${
                isSevere
                  ? 'bg-[#FF5C68]/20 border-[#FF5C68]/50 text-[#FF5C68]'
                  : 'bg-[#FFB547]/20 border-[#FFB547]/50 text-[#FFB547]'
              }`}
            >
              {summary.totalFlaggedInstances} flagged
            </span>
          </div>
          <ul className="space-y-0.5 text-[#CBE3F4]">
            {summary.flaggedClasses.map((f) => (
              <li key={f.className}>
                <strong className="text-[#EAF6FF]">{f.className}</strong> ({f.count}): {f.info.reason}
              </li>
            ))}
          </ul>
        </div>
      </div>

      <button
        type="button"
        onClick={onOpenAwareness}
        className={`px-3.5 py-2 rounded-xl font-semibold text-xs inline-flex items-center gap-1.5 shrink-0 cursor-pointer ${
          isSevere
            ? 'bg-[#FF5C68] hover:bg-[#ff737d] text-white'
            : 'bg-[#FFB547] hover:bg-[#ffc369] text-[#061522]'
        }`}
      >
        Open AquaAwareness Guide
        <ArrowRight className="w-3.5 h-3.5" />
      </button>
    </div>
  );
};
