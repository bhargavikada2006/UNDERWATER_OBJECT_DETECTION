import React, { useState } from 'react';

interface BeforeAfterSliderProps {
  leftUrl: string;
  rightUrl: string;
  leftLabel?: string;
  rightLabel?: string;
}

export const BeforeAfterSlider: React.FC<BeforeAfterSliderProps> = ({
  leftUrl,
  rightUrl,
  leftLabel = 'Original',
  rightLabel = 'Processed',
}) => {
  const [splitPct, setSplitPct] = useState(50);

  return (
    <div className="space-y-3">
      <div className="relative w-full overflow-hidden rounded-2xl border border-[#075985]/60 bg-[#061522] select-none">
        <img src={rightUrl} alt={rightLabel} className="w-full max-h-[460px] object-contain block mx-auto" />
        <div
          className="absolute inset-0 overflow-hidden"
          style={{ clipPath: `inset(0 ${100 - splitPct}% 0 0)` }}
        >
          <img src={leftUrl} alt={leftLabel} className="w-full h-full max-h-[460px] object-contain block mx-auto" />
        </div>
        <div
          className="absolute top-0 bottom-0 w-0.5 bg-[#00D5FF] shadow-[0_0_8px_#00D5FF]"
          style={{ left: `${splitPct}%` }}
        />
        <span className="absolute top-3 left-3 px-2.5 py-1 rounded-md bg-[#061522]/85 border border-[#075985] text-xs text-[#EAF6FF]">
          {leftLabel}
        </span>
        <span className="absolute top-3 right-3 px-2.5 py-1 rounded-md bg-[#061522]/85 border border-[#00D5FF]/50 text-xs text-[#00D5FF]">
          {rightLabel}
        </span>
      </div>
      <div className="flex items-center gap-3">
        <span className="text-xs text-[#9DB7C9] shrink-0">{leftLabel}</span>
        <input
          type="range"
          min={0}
          max={100}
          value={splitPct}
          onChange={(e) => setSplitPct(Number(e.target.value))}
          aria-label="Comparison split slider"
          className="w-full accent-[#00D5FF] cursor-pointer"
        />
        <span className="text-xs text-[#00D5FF] shrink-0">{rightLabel}</span>
      </div>
    </div>
  );
};
