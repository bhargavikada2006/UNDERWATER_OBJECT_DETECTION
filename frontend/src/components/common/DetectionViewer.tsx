import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Crosshair,
  Eye,
  Focus,
  Maximize2,
  Minimize2,
  RotateCcw,
  Tag,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import type { DetectionItemOut, VideoTrackOut } from '../../types/api';
import { BeforeAfterSlider } from './BeforeAfterSlider';

const CATEGORY_COLORS: Record<string, string> = {
  'Marine Life': '#00D5FF',
  'Natural Environment': '#00E0B8',
  'Waste & Pollution': '#FF5C68',
  'Valuable / Recoverable Object': '#FFD22D',
  'Human & Diver': '#A78BFA',
  Equipment: '#FFB547',
  'People & Equipment': '#FFB547',
  'Structures & Vehicles': '#60A5FA',
  'Other Supported': '#9DB7C9',
};

const FALLBACK_PALETTE = ['#00D5FF', '#00E0B8', '#FFB547', '#FF5C68', '#35D07F', '#A78BFA'];

function getDetectionColor(item: DetectionItemOut): string {
  if (CATEGORY_COLORS[item.category]) return CATEGORY_COLORS[item.category];
  return FALLBACK_PALETTE[Math.abs(item.class_id) % FALLBACK_PALETTE.length];
}

export interface CalibrationPoint {
  x: number;
  y: number;
}

interface DetectionViewerProps {
  originalUrl: string;
  processedUrl?: string | null;
  widthPx: number;
  heightPx: number;
  items: DetectionItemOut[];
  highlightedId: number | null;
  onSelectDetection: (id: number | null) => void;
  tracks?: VideoTrackOut[];
  cmPerPx?: number | null;
  calibrationPickMode?: boolean;
  calibrationPoints?: CalibrationPoint[];
  onPickCalibrationPoint?: (pt: CalibrationPoint) => void;
}

export const DetectionViewer: React.FC<DetectionViewerProps> = ({
  originalUrl,
  processedUrl,
  widthPx,
  heightPx,
  items,
  highlightedId,
  onSelectDetection,
  tracks = [],
  cmPerPx = null,
  calibrationPickMode = false,
  calibrationPoints = [],
  onPickCalibrationPoint,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);

  const [viewMode, setViewMode] = useState<'interactive' | 'original' | 'compare'>('interactive');
  const [showBoxes, setShowBoxes] = useState(true);
  const [showLabels, setShowLabels] = useState(true);
  const [showConfidence, setShowConfidence] = useState(true);
  const [showIds, setShowIds] = useState(true);
  const [hiddenClasses, setHiddenClasses] = useState<string[]>([]);
  const [hiddenCategories, setHiddenCategories] = useState<string[]>([]);
  const [autoFocus, setAutoFocus] = useState(false);

  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState<{ startX: number; startY: number; origX: number; origY: number } | null>(null);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const safeW = Math.max(widthPx, 1);
  const safeH = Math.max(heightPx, 1);

  const availableClasses = useMemo(() => Array.from(new Set(items.map((i) => i.class_name))).sort(), [items]);
  const availableCategories = useMemo(() => Array.from(new Set(items.map((i) => i.category))).sort(), [items]);

  const visibleItems = useMemo(
    () =>
      items
        .map((item, idx) => ({ item, displayId: item.id ?? idx + 1 }))
        .filter(({ item }) => !hiddenClasses.includes(item.class_name) && !hiddenCategories.includes(item.category)),
    [items, hiddenClasses, hiddenCategories],
  );

  const selectedEntry = useMemo(
    () => (highlightedId !== null ? visibleItems.find((e) => e.displayId === highlightedId) ?? items.map((item, idx) => ({ item, displayId: item.id ?? idx + 1 })).find((e) => e.displayId === highlightedId) ?? null : null),
    [highlightedId, visibleItems, items],
  );

  const selectedTrack = useMemo(() => {
    if (!selectedEntry?.item.track_id || tracks.length === 0) return null;
    return tracks.find((t) => t.track_id === selectedEntry.item.track_id) ?? null;
  }, [selectedEntry, tracks]);

  const focusOnItem = useCallback(
    (item: DetectionItemOut) => {
      const boxW = Math.max(1, item.bbox.x2 - item.bbox.x1);
      const boxH = Math.max(1, item.bbox.y2 - item.bbox.y1);
      const targetZoom = Math.min(3.5, Math.max(1.6, Math.min(safeW / Math.max(boxW * 2.2, 40), safeH / Math.max(boxH * 2.2, 40))));
      const cxNorm = (item.bbox.x1 + boxW / 2) / safeW;
      const cyNorm = (item.bbox.y1 + boxH / 2) / safeH;

      const rect = svgRef.current?.getBoundingClientRect();
      const dispW = rect ? rect.width / Math.max(zoom, 0.25) : 520;
      const dispH = rect ? rect.height / Math.max(zoom, 0.25) : 380;
      setZoom(Number(targetZoom.toFixed(2)));
      setPan({
        x: Math.round((0.5 - cxNorm) * dispW * targetZoom),
        y: Math.round((0.5 - cyNorm) * dispH * targetZoom),
      });
    },
    [safeW, safeH, zoom],
  );

  useEffect(() => {
    if (autoFocus && selectedEntry && viewMode === 'interactive') {
      focusOnItem(selectedEntry.item);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [highlightedId, autoFocus]);

  const resetTransform = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const toggleFullscreen = async () => {
    if (!containerRef.current) return;
    if (!document.fullscreenElement) {
      await containerRef.current.requestFullscreen?.();
      setIsFullscreen(true);
    } else {
      await document.exitFullscreen?.();
      setIsFullscreen(false);
    }
  };

  const handleSvgClick = (e: React.MouseEvent<SVGSVGElement>) => {
    if (!calibrationPickMode || !onPickCalibrationPoint || !svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / Math.max(rect.width, 1)) * safeW;
    const y = ((e.clientY - rect.top) / Math.max(rect.height, 1)) * safeH;
    onPickCalibrationPoint({ x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10 });
  };

  const renderedLabels = useMemo(() => {
    const placed: Array<{ x: number; y: number; w: number; h: number }> = [];
    return visibleItems.map(({ item, displayId }) => {
      const parts: string[] = [];
      if (showIds) parts.push(`#${displayId}`);
      parts.push(item.class_name);
      if (showConfidence) parts.push(`${(item.confidence * 100).toFixed(1)}%`);
      const text = parts.join(' ');
      const fontSize = Math.max(12, Math.min(20, safeW / 55));
      const estW = Math.max(60, text.length * (fontSize * 0.62) + 14);
      const estH = fontSize + 10;

      const lx = Math.max(2, Math.min(safeW - estW - 2, item.bbox.x1));
      let ly = item.bbox.y1 - estH - 2;
      if (ly < 2) {
        ly = Math.min(safeH - estH - 2, item.bbox.y1 + 4);
      }

      for (const prev of placed) {
        const horizOverlap = lx < prev.x + prev.w && lx + estW > prev.x;
        const vertOverlap = ly < prev.y + prev.h && ly + estH > prev.y;
        if (horizOverlap && vertOverlap) {
          ly = Math.min(safeH - estH - 2, prev.y + prev.h + 3);
        }
      }
      placed.push({ x: lx, y: ly, w: estW, h: estH });
      return { text, lx, ly, estW, estH, fontSize };
    });
  }, [visibleItems, showIds, showConfidence, safeW, safeH]);

  const toggleHiddenClass = (cls: string) => {
    setHiddenClasses((prev) => (prev.includes(cls) ? prev.filter((c) => c !== cls) : [...prev, cls]));
  };

  const toggleHiddenCategory = (cat: string) => {
    setHiddenCategories((prev) => (prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]));
  };

  return (
    <div ref={containerRef} className="space-y-3 bg-[#061522]/40 rounded-2xl p-3 border border-[#075985]/40">
      {/* Primary Viewer Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          {(['interactive', 'original', 'compare'] as const).map((mode) => (
            <button
              key={mode}
              type="button"
              disabled={mode === 'compare' && !processedUrl}
              onClick={() => setViewMode(mode)}
              className={`px-2.5 py-1 rounded-lg text-xs font-medium capitalize transition-colors cursor-pointer disabled:opacity-40 ${
                viewMode === mode
                  ? 'bg-[#00D5FF] text-[#061522]'
                  : 'bg-[#082A40] text-[#9DB7C9] hover:text-[#EAF6FF]'
              }`}
            >
              {mode === 'interactive' ? 'Annotated Viewer' : mode === 'original' ? 'Original' : 'Compare Slider'}
            </button>
          ))}
        </div>

        {viewMode === 'interactive' && (
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => setShowBoxes((v) => !v)}
              className={`px-2 py-1 rounded-lg text-xs border cursor-pointer ${
                showBoxes ? 'border-[#00D5FF]/50 bg-[#00D5FF]/15 text-[#00D5FF]' : 'border-[#075985] text-[#9DB7C9]'
              }`}
            >
              Boxes
            </button>
            <button
              type="button"
              onClick={() => setShowLabels((v) => !v)}
              className={`px-2 py-1 rounded-lg text-xs border flex items-center gap-1 cursor-pointer ${
                showLabels ? 'border-[#00E0B8]/50 bg-[#00E0B8]/15 text-[#00E0B8]' : 'border-[#075985] text-[#9DB7C9]'
              }`}
            >
              <Tag className="w-3 h-3" /> Labels
            </button>
            <button
              type="button"
              onClick={() => setShowConfidence((v) => !v)}
              className={`px-2 py-1 rounded-lg text-xs border cursor-pointer ${
                showConfidence ? 'border-[#00D5FF]/50 bg-[#00D5FF]/15 text-[#00D5FF]' : 'border-[#075985] text-[#9DB7C9]'
              }`}
            >
              Conf %
            </button>
            <button
              type="button"
              onClick={() => setShowIds((v) => !v)}
              className={`px-2 py-1 rounded-lg text-xs border cursor-pointer ${
                showIds ? 'border-[#00D5FF]/50 bg-[#00D5FF]/15 text-[#00D5FF]' : 'border-[#075985] text-[#9DB7C9]'
              }`}
            >
              IDs
            </button>
            <button
              type="button"
              onClick={() => setAutoFocus((v) => !v)}
              className={`px-2 py-1 rounded-lg text-xs border inline-flex items-center gap-1 cursor-pointer ${
                autoFocus ? 'border-[#FFB547]/60 bg-[#FFB547]/15 text-[#FFB547]' : 'border-[#075985] text-[#9DB7C9]'
              }`}
              title="Automatically zoom and pan onto selected object"
            >
              <Focus className="w-3 h-3" /> Auto-Focus
            </button>

            <div className="h-4 w-px bg-[#075985]/60 mx-1" />

            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
              className="p-1.5 rounded-lg bg-[#082A40] text-[#EAF6FF] hover:bg-[#075985] cursor-pointer"
              title="Zoom out"
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <span className="text-xs font-mono text-[#9DB7C9] min-w-[42px] text-center">{Math.round(zoom * 100)}%</span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(4, Number((z + 0.25).toFixed(2))))}
              className="p-1.5 rounded-lg bg-[#082A40] text-[#EAF6FF] hover:bg-[#075985] cursor-pointer"
              title="Zoom in"
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={resetTransform}
              className="p-1.5 rounded-lg bg-[#082A40] text-[#9DB7C9] hover:text-[#EAF6FF] cursor-pointer"
              title="Reset zoom & pan"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => void toggleFullscreen()}
              className="p-1.5 rounded-lg bg-[#082A40] text-[#9DB7C9] hover:text-[#EAF6FF] cursor-pointer"
              title="Toggle fullscreen"
            >
              {isFullscreen ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
            </button>
          </div>
        )}
      </div>

      {/* Category & Class Visibility Toggles */}
      {viewMode === 'interactive' && (availableCategories.length > 0 || availableClasses.length > 0) && (
        <div className="flex flex-wrap items-center gap-2 text-[11px] px-1">
          {availableCategories.length > 1 && (
            <div className="flex flex-wrap items-center gap-1">
              <span className="text-[#9DB7C9]">Categories:</span>
              {availableCategories.map((cat) => {
                const visible = !hiddenCategories.includes(cat);
                return (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => toggleHiddenCategory(cat)}
                    className={`px-2 py-0.5 rounded-full border cursor-pointer ${
                      visible
                        ? 'bg-[#00E0B8]/15 border-[#00E0B8]/40 text-[#00E0B8]'
                        : 'bg-[#061522] border-[#075985]/40 text-[#9DB7C9]/50 line-through'
                    }`}
                  >
                    {cat}
                  </button>
                );
              })}
            </div>
          )}
          {availableClasses.length > 1 && (
            <div className="flex flex-wrap items-center gap-1">
              <span className="text-[#9DB7C9]">Classes:</span>
              {availableClasses.map((cls) => {
                const visible = !hiddenClasses.includes(cls);
                return (
                  <button
                    key={cls}
                    type="button"
                    onClick={() => toggleHiddenClass(cls)}
                    className={`px-2 py-0.5 rounded-full border cursor-pointer ${
                      visible
                        ? 'bg-[#00D5FF]/15 border-[#00D5FF]/40 text-[#00D5FF]'
                        : 'bg-[#061522] border-[#075985]/40 text-[#9DB7C9]/50 line-through'
                    }`}
                  >
                    {cls}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}

      {calibrationPickMode && (
        <div className="rounded-lg bg-[#00D5FF]/15 border border-[#00D5FF]/40 px-3 py-2 text-xs text-[#00D5FF] flex items-center gap-2">
          <Crosshair className="w-4 h-4 shrink-0" />
          Calibration Pick Mode active: click two reference points on the image ({calibrationPoints.length}/2 selected).
        </div>
      )}

      {viewMode === 'compare' && processedUrl ? (
        <BeforeAfterSlider
          leftUrl={originalUrl}
          rightUrl={processedUrl}
          leftLabel="Original Image"
          rightLabel="Annotated Output"
        />
      ) : viewMode === 'original' ? (
        <div className="rounded-xl overflow-hidden bg-[#061522] border border-[#075985]/40">
          <img src={originalUrl} alt="Original upload" className="w-full max-h-[520px] object-contain mx-auto" />
        </div>
      ) : (
        <div
          className={`relative rounded-xl overflow-hidden bg-[#061522] border border-[#075985]/40 select-none ${
            calibrationPickMode ? 'cursor-crosshair' : zoom > 1 ? 'cursor-grab active:cursor-grabbing' : 'cursor-default'
          }`}
          onMouseDown={(e) => {
            if (calibrationPickMode || zoom <= 1) return;
            setDragging({ startX: e.clientX, startY: e.clientY, origX: pan.x, origY: pan.y });
          }}
          onMouseMove={(e) => {
            if (!dragging) return;
            setPan({
              x: dragging.origX + (e.clientX - dragging.startX),
              y: dragging.origY + (e.clientY - dragging.startY),
            });
          }}
          onMouseUp={() => setDragging(null)}
          onMouseLeave={() => setDragging(null)}
        >
          <div
            style={{
              transform: `translate3d(${pan.x}px, ${pan.y}px, 0) scale(${zoom})`,
              transformOrigin: 'center center',
            }}
            className="relative w-full flex items-center justify-center transition-transform duration-150"
          >
            <div className="relative inline-block max-w-full">
              <img
                src={originalUrl}
                alt="Analyzed underwater scene"
                draggable={false}
                className="max-h-[520px] w-auto block mx-auto"
              />

              <svg
                ref={svgRef}
                viewBox={`0 0 ${safeW} ${safeH}`}
                onClick={handleSvgClick}
                className="absolute inset-0 w-full h-full"
              >
                {showBoxes &&
                  visibleItems.map(({ item, displayId }, idx) => {
                    const isHighlighted = highlightedId === displayId;
                    const color = getDetectionColor(item);
                    const w = Math.max(1, item.bbox.x2 - item.bbox.x1);
                    const h = Math.max(1, item.bbox.y2 - item.bbox.y1);
                    const strokeW = isHighlighted ? Math.max(4, safeW / 150) : Math.max(2, safeW / 280);
                    const lbl = renderedLabels[idx];

                    return (
                      <g
                        key={displayId}
                        onClick={(ev) => {
                          if (calibrationPickMode) return;
                          ev.stopPropagation();
                          onSelectDetection(isHighlighted ? null : displayId);
                        }}
                        className="cursor-pointer"
                      >
                        <rect
                          x={item.bbox.x1}
                          y={item.bbox.y1}
                          width={w}
                          height={h}
                          fill={isHighlighted ? `${color}32` : 'transparent'}
                          stroke={color}
                          strokeWidth={strokeW}
                          rx={3}
                        />
                        {showLabels && lbl && (
                          <g>
                            <rect
                              x={lbl.lx}
                              y={lbl.ly}
                              width={lbl.estW}
                              height={lbl.estH}
                              fill={color}
                              rx={3}
                            />
                            <text
                              x={lbl.lx + 6}
                              y={lbl.ly + lbl.fontSize}
                              fill="#061522"
                              fontSize={lbl.fontSize}
                              fontWeight="700"
                              fontFamily="Inter, system-ui, sans-serif"
                            >
                              {lbl.text}
                            </text>
                          </g>
                        )}
                      </g>
                    );
                  })}

                {calibrationPoints.length > 0 && (
                  <g>
                    {calibrationPoints.map((pt, i) => (
                      <circle key={i} cx={pt.x} cy={pt.y} r={Math.max(5, safeW / 140)} fill="#FFB547" stroke="#061522" strokeWidth={2} />
                    ))}
                    {calibrationPoints.length === 2 && (
                      <line
                        x1={calibrationPoints[0].x}
                        y1={calibrationPoints[0].y}
                        x2={calibrationPoints[1].x}
                        y2={calibrationPoints[1].y}
                        stroke="#FFB547"
                        strokeWidth={Math.max(2, safeW / 260)}
                        strokeDasharray="6 4"
                      />
                    )}
                  </g>
                )}
              </svg>
            </div>
          </div>
        </div>
      )}

      {/* Selected Object Inspector Panel */}
      {selectedEntry && (
        <div className="rounded-xl bg-[#082A40]/80 border border-[#00D5FF]/40 p-3.5 space-y-2.5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 flex-wrap">
              <Eye className="w-4 h-4 text-[#00D5FF]" />
              <span className="font-semibold text-[#EAF6FF]">
                Selected Detection #{selectedEntry.displayId}: {selectedEntry.item.class_name}
              </span>
              <span className="px-2 py-0.5 rounded-full bg-[#00D5FF]/15 text-[#00D5FF] text-[11px]">
                {selectedEntry.item.category}
              </span>
              <span className="font-mono text-[#00E0B8] font-semibold">
                {(selectedEntry.item.confidence * 100).toFixed(1)}% conf
              </span>
            </div>

            <div className="flex items-center gap-2">
              {viewMode === 'interactive' && (
                <button
                  type="button"
                  onClick={() => focusOnItem(selectedEntry.item)}
                  className="px-2.5 py-1 rounded-lg bg-[#00D5FF] text-[#061522] font-semibold inline-flex items-center gap-1 cursor-pointer"
                >
                  <Focus className="w-3.5 h-3.5" />
                  Focus Object
                </button>
              )}
              <button
                type="button"
                onClick={() => onSelectDetection(null)}
                className="px-2.5 py-1 rounded-lg bg-[#061522] border border-[#075985] text-[#9DB7C9] hover:text-[#EAF6FF] cursor-pointer"
              >
                Clear
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px]">
            <div className="glass-subtle rounded-lg p-2">
              <span className="text-[#9DB7C9]">Bounding Box</span>
              <div className="font-mono text-[#EAF6FF]">
                ({Math.round(selectedEntry.item.bbox.x1)}, {Math.round(selectedEntry.item.bbox.y1)}) → (
                {Math.round(selectedEntry.item.bbox.x2)}, {Math.round(selectedEntry.item.bbox.y2)})
              </div>
            </div>
            <div className="glass-subtle rounded-lg p-2">
              <span className="text-[#9DB7C9]">Dimensions &amp; Area</span>
              <div className="font-mono text-[#EAF6FF]">
                {Math.round(selectedEntry.item.measurements.width_px)}×{Math.round(selectedEntry.item.measurements.height_px)} px (
                {Math.round(selectedEntry.item.measurements.area_px2).toLocaleString()} px²)
                {cmPerPx && cmPerPx > 0
                  ? ` · ${(selectedEntry.item.measurements.width_px * cmPerPx).toFixed(1)}×${(
                      selectedEntry.item.measurements.height_px * cmPerPx
                    ).toFixed(1)} cm`
                  : ''}
              </div>
            </div>
            <div className="glass-subtle rounded-lg p-2">
              <span className="text-[#9DB7C9]">Image-Relative Area &amp; Region</span>
              <div className="font-mono text-[#00D5FF]">
                {selectedEntry.item.measurements.frame_coverage_pct.toFixed(2)}% •{' '}
                {selectedEntry.item.measurements.relative_position}
              </div>
            </div>
            <div className="glass-subtle rounded-lg p-2">
              <span className="text-[#9DB7C9]">Class ID &amp; Video/Track</span>
              <div className="font-mono text-[#EAF6FF]">
                Class #{selectedEntry.item.class_id}
                {selectedEntry.item.track_id != null ? ` • Track #${selectedEntry.item.track_id}` : ''}
                {selectedEntry.item.timestamp_sec != null ? ` • t=${selectedEntry.item.timestamp_sec.toFixed(2)}s` : ''}
              </div>
            </div>
          </div>

          {selectedTrack && (
            <div className="rounded-lg bg-[#061522]/70 px-3 py-2 text-[11px] text-[#00E0B8]">
              <strong>Tracking Details (#{selectedTrack.track_id}):</strong> Seen in {selectedTrack.frame_appearances} frames (
              {selectedTrack.first_seen_sec.toFixed(2)}s → {selectedTrack.last_seen_sec.toFixed(2)}s, duration{' '}
              {selectedTrack.duration_sec.toFixed(2)}s) • Movement: {selectedTrack.movement_direction} • Avg Conf:{' '}
              {(selectedTrack.avg_confidence * 100).toFixed(1)}%
            </div>
          )}
        </div>
      )}
    </div>
  );
};
