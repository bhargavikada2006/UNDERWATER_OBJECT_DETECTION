import React, { useMemo, useState } from 'react';
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  LayoutGrid,
  ListChecks,
  Volume2,
} from 'lucide-react';
import { type NavPageId, useApp } from '../../context/AppContext';
import { FEATURE_GUIDE_ITEMS, type FeatureGuideEntry } from '../../data/features';

type CategoryFilter = 'All' | FeatureGuideEntry['category'];

const CATEGORIES: CategoryFilter[] = ['All', 'Detection', 'Analysis', 'Intelligence', 'Voice & System'];

export const FeatureExplainerPanel: React.FC = () => {
  const { setActivePage, speechSupported, isSpeaking, speakAnnouncement, stopAnnouncement } = useApp();

  const [category, setCategory] = useState<CategoryFilter>('All');
  const [selectedKey, setSelectedKey] = useState<string>(FEATURE_GUIDE_ITEMS[0].key);
  const [showAllMode, setShowAllMode] = useState<boolean>(false);

  const visibleItems = useMemo(() => {
    if (category === 'All') return FEATURE_GUIDE_ITEMS;
    return FEATURE_GUIDE_ITEMS.filter((item) => item.category === category);
  }, [category]);

  const activeIndex = useMemo(() => {
    const idx = visibleItems.findIndex((item) => item.key === selectedKey);
    return idx >= 0 ? idx : 0;
  }, [visibleItems, selectedKey]);

  const activeItem = visibleItems[activeIndex] ?? visibleItems[0];

  const handleSpeakItem = (item: FeatureGuideEntry) => {
    if (isSpeaking) {
      stopAnnouncement();
      return;
    }
    const text = `${item.title}. ${item.summary} How to use it: First, ${item.steps[0]} Second, ${item.steps[1]} Third, ${item.steps[2]}`;
    speakAnnouncement(text);
  };

  const handleSpeakProjectOverview = () => {
    if (isSpeaking) {
      stopAnnouncement();
      return;
    }
    const summaryText =
      'AquaVision AI includes 13 integrated modules: ' +
      FEATURE_GUIDE_ITEMS.map((item, idx) => `${idx + 1}, ${item.title}: ${item.summary}`).join(' ');
    speakAnnouncement(summaryText);
  };

  const openPage = (pageId: NavPageId) => {
    setActivePage(pageId);
  };

  return (
    <section className="glass-panel rounded-2xl p-5 sm:p-6 space-y-5" aria-label="Project Feature Guide">
      {/* Header & Controls */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <BookOpen className="w-4 h-4 text-[#00D5FF]" />
            <h2 className="text-base font-semibold text-[#EAF6FF]">
              Project Feature Guide — How Every Module Works
            </h2>
          </div>
          <p className="text-xs text-[#9DB7C9] mt-0.5">
            Select any capability below for a clear walkthrough of its purpose, workflow, and outputs, or hear it read aloud.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {speechSupported && (
            <button
              type="button"
              onClick={handleSpeakProjectOverview}
              className="px-3 py-1.5 rounded-xl bg-[#00E0B8]/15 border border-[#00E0B8]/35 hover:bg-[#00E0B8]/25 text-xs text-[#00E0B8] font-medium inline-flex items-center gap-1.5 cursor-pointer"
            >
              <Volume2 className="w-3.5 h-3.5" />
              {isSpeaking ? 'Stop Voice Guide' : 'Listen to Full Guide'}
            </button>
          )}
          <button
            type="button"
            onClick={() => setShowAllMode((v) => !v)}
            className="px-3 py-1.5 rounded-xl bg-[#031422]/70 border border-[#00D5FF]/25 hover:border-[#00D5FF]/50 text-xs text-[#EAF6FF] inline-flex items-center gap-1.5 cursor-pointer"
          >
            {showAllMode ? <LayoutGrid className="w-3.5 h-3.5 text-[#00D5FF]" /> : <ListChecks className="w-3.5 h-3.5 text-[#00D5FF]" />}
            {showAllMode ? 'Interactive Spotlight' : `Show All (${FEATURE_GUIDE_ITEMS.length})`}
          </button>
        </div>
      </div>

      {/* Category Filter Pills */}
      <div className="flex flex-wrap gap-1.5">
        {CATEGORIES.map((cat) => (
          <button
            key={cat}
            type="button"
            onClick={() => {
              setCategory(cat);
              const first = cat === 'All' ? FEATURE_GUIDE_ITEMS[0] : FEATURE_GUIDE_ITEMS.find((x) => x.category === cat);
              if (first) setSelectedKey(first.key);
            }}
            className={`px-3 py-1 rounded-full text-xs border transition-colors cursor-pointer ${
              category === cat
                ? 'bg-[#00D5FF] text-[#061522] border-[#00D5FF] font-semibold'
                : 'bg-[#031422]/60 text-[#9DB7C9] border-[#00D5FF]/15 hover:text-[#EAF6FF]'
            }`}
          >
            {cat}
          </button>
        ))}
      </div>

      {showAllMode ? (
        /* Complete Scannable Overview Grid of All Project Features */
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {visibleItems.map((item) => (
            <div key={item.key} className="glass-subtle rounded-xl p-4 space-y-3 flex flex-col justify-between">
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <span className="text-[10px] uppercase tracking-wider text-[#00E0B8] font-semibold">
                      {item.category}
                    </span>
                    <h3 className="text-sm font-semibold text-[#EAF6FF]">{item.title}</h3>
                  </div>
                  {item.image && (
                    <img
                      src={item.image}
                      alt={item.title}
                      className="w-16 h-10 rounded-lg object-cover border border-[#00D5FF]/20 shrink-0"
                    />
                  )}
                </div>

                <p className="text-xs text-[#CBE3F4] leading-relaxed">{item.summary}</p>

                <ul className="space-y-1 text-[11px] text-[#9DB7C9]">
                  {item.steps.map((step, idx) => (
                    <li key={idx} className="flex items-start gap-1.5">
                      <span className="text-[#00D5FF] font-semibold">{idx + 1}.</span>
                      <span>{step}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#00D5FF]/10">
                <div className="flex flex-wrap gap-1">
                  {item.outputs.map((out) => (
                    <span
                      key={out}
                      className="px-2 py-0.5 rounded bg-[#031422]/75 border border-[#00D5FF]/15 text-[10px] text-[#9DB7C9]"
                    >
                      {out}
                    </span>
                  ))}
                </div>
                <div className="flex items-center gap-1.5">
                  {speechSupported && (
                    <button
                      type="button"
                      onClick={() => handleSpeakItem(item)}
                      className="px-2 py-1 rounded-lg bg-[#00E0B8]/15 border border-[#00E0B8]/30 text-[11px] text-[#00E0B8] inline-flex items-center gap-1 cursor-pointer"
                    >
                      <Volume2 className="w-3 h-3" /> Read
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => openPage(item.targetPage)}
                    className="px-2.5 py-1 rounded-lg bg-[#00D5FF] text-[#061522] font-semibold text-[11px] inline-flex items-center gap-1 cursor-pointer"
                  >
                    Open <ArrowRight className="w-3 h-3" />
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : (
        /* Interactive 2-Pane Feature Spotlight (compact, clean, image-highlighted) */
        activeItem && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
            {/* Feature Selector List */}
            <div className="lg:col-span-5 flex flex-col gap-1.5 max-h-[340px] overflow-y-auto pr-1">
              {visibleItems.map((item, idx) => {
                const selected = item.key === activeItem.key;
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => setSelectedKey(item.key)}
                    className={`w-full text-left px-3 py-2 rounded-xl border transition-colors flex items-center justify-between gap-2 cursor-pointer ${
                      selected
                        ? 'bg-[#00D5FF]/15 border-[#00D5FF]/45 text-[#EAF6FF]'
                        : 'bg-[#031422]/45 border-[#00D5FF]/10 text-[#9DB7C9] hover:text-[#EAF6FF] hover:border-[#00D5FF]/30'
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-medium truncate">
                        <span className="text-[#00D5FF] font-mono mr-1.5">{String(idx + 1).padStart(2, '0')}</span>
                        {item.title}
                      </div>
                    </div>
                    <span className="text-[10px] text-[#00E0B8] shrink-0">{item.category}</span>
                  </button>
                );
              })}
            </div>

            {/* Selected Feature Explanation Card */}
            <div className="lg:col-span-7 glass-subtle rounded-2xl p-4 sm:p-5 flex flex-col justify-between gap-4">
              <div className="space-y-3">
                <div className="flex flex-col sm:flex-row gap-4 items-start">
                  {activeItem.image && (
                    <img
                      src={activeItem.image}
                      alt={activeItem.title}
                      className="w-full sm:w-44 h-28 rounded-xl object-cover border border-[#00D5FF]/25 shrink-0"
                    />
                  )}
                  <div className="space-y-1.5 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="px-2 py-0.5 rounded-full bg-[#00E0B8]/15 border border-[#00E0B8]/30 text-[10px] font-medium text-[#00E0B8]">
                        {activeItem.category}
                      </span>
                      <span className="text-[11px] text-[#9DB7C9] font-mono">
                        {activeIndex + 1} / {visibleItems.length}
                      </span>
                    </div>
                    <h3 className="text-lg font-bold text-[#EAF6FF]">{activeItem.title}</h3>
                    <p className="text-xs text-[#CBE3F4] leading-relaxed">{activeItem.summary}</p>
                  </div>
                </div>

                <div className="rounded-xl bg-[#031422]/55 border border-[#00D5FF]/12 p-3 space-y-1.5">
                  <div className="text-[11px] font-semibold text-[#00D5FF] uppercase tracking-wider">
                    Workflow Steps
                  </div>
                  {activeItem.steps.map((step, i) => (
                    <div key={i} className="flex items-start gap-2 text-xs text-[#EAF6FF]">
                      <CheckCircle2 className="w-3.5 h-3.5 text-[#00E0B8] shrink-0 mt-0.5" />
                      <span>{step}</span>
                    </div>
                  ))}
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] text-[#9DB7C9] mr-1">Outputs:</span>
                  {activeItem.outputs.map((out) => (
                    <span
                      key={out}
                      className="px-2 py-0.5 rounded-md bg-[#031422]/75 border border-[#00D5FF]/20 text-[11px] text-[#EAF6FF]"
                    >
                      {out}
                    </span>
                  ))}
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#00D5FF]/12">
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => {
                      const prevIdx = (activeIndex - 1 + visibleItems.length) % visibleItems.length;
                      setSelectedKey(visibleItems[prevIdx].key);
                    }}
                    className="px-2.5 py-1.5 rounded-lg bg-[#031422]/70 border border-[#00D5FF]/20 text-xs text-[#EAF6FF] hover:border-[#00D5FF] inline-flex items-center gap-1 cursor-pointer"
                  >
                    <ChevronLeft className="w-3.5 h-3.5" /> Prev
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      const nextIdx = (activeIndex + 1) % visibleItems.length;
                      setSelectedKey(visibleItems[nextIdx].key);
                    }}
                    className="px-2.5 py-1.5 rounded-lg bg-[#031422]/70 border border-[#00D5FF]/20 text-xs text-[#EAF6FF] hover:border-[#00D5FF] inline-flex items-center gap-1 cursor-pointer"
                  >
                    Next <ChevronRight className="w-3.5 h-3.5" />
                  </button>
                </div>

                <div className="flex items-center gap-2">
                  {speechSupported && (
                    <button
                      type="button"
                      onClick={() => handleSpeakItem(activeItem)}
                      className="px-3 py-1.5 rounded-xl bg-[#00E0B8]/15 border border-[#00E0B8]/35 text-xs text-[#00E0B8] inline-flex items-center gap-1.5 cursor-pointer"
                    >
                      <Volume2 className="w-3.5 h-3.5" />
                      {isSpeaking ? 'Stop Audio' : 'Read Explanation'}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => openPage(activeItem.targetPage)}
                    className="px-4 py-1.5 rounded-xl bg-[#00D5FF] hover:bg-[#00E0B8] text-[#061522] font-semibold text-xs inline-flex items-center gap-1.5 cursor-pointer"
                  >
                    Open Feature <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        )
      )}
    </section>
  );
};
