import React, { useMemo, useRef, useState } from 'react';
import { Route, Tag } from 'lucide-react';
import type { DetectionItemOut, VideoTrackOut } from '../../types/api';

interface VideoPlaybackViewerProps {
  originalUrl: string;
  processedUrl?: string | null;
  widthPx: number;
  heightPx: number;
  fps: number;
  items: DetectionItemOut[];
  tracks: VideoTrackOut[];
  onCurrentTimeChange?: (timeSec: number, currentFrameDetections: DetectionItemOut[]) => void;
}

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

export const VideoPlaybackViewer: React.FC<VideoPlaybackViewerProps> = ({
  originalUrl,
  processedUrl,
  widthPx,
  heightPx,
  fps,
  items,
  tracks,
  onCurrentTimeChange,
}) => {
  const origVideoRef = useRef<HTMLVideoElement | null>(null);
  const procVideoRef = useRef<HTMLVideoElement | null>(null);

  const [mode, setMode] = useState<'processed' | 'original' | 'dual'>(processedUrl ? 'processed' : 'original');
  const [currentTime, setCurrentTime] = useState(0);
  const [showBoxes, setShowBoxes] = useState(true);
  const [showLabels, setShowLabels] = useState(true);
  const [showConf, setShowConf] = useState(true);
  const [showTrackIds, setShowTrackIds] = useState(true);
  const [showPaths, setShowPaths] = useState(true);

  const safeW = Math.max(widthPx, 1);
  const safeH = Math.max(heightPx, 1);
  const safeFps = fps > 0 ? fps : 24;

  // Group detections by sampled timestamp
  const sampledTimestamps = useMemo(() => {
    const map = new Map<number, DetectionItemOut[]>();
    for (const item of items) {
      const t = item.timestamp_sec ?? item.frame_index / safeFps;
      const arr = map.get(t) ?? [];
      arr.push(item);
      map.set(t, arr);
    }
    return Array.from(map.entries()).sort((a, b) => a[0] - b[0]);
  }, [items, safeFps]);

  const activeDetections = useMemo(() => {
    if (sampledTimestamps.length === 0) return [];
    let chosen = sampledTimestamps[0][1];
    for (const [ts, list] of sampledTimestamps) {
      if (ts <= currentTime + 0.05) {
        chosen = list;
      } else {
        break;
      }
    }
    return chosen;
  }, [sampledTimestamps, currentTime]);

  const activeTrackMap = useMemo(() => {
    const m = new Map<number, VideoTrackOut>();
    for (const trk of tracks) m.set(trk.track_id, trk);
    return m;
  }, [tracks]);

  const handleTimeUpdate = (t: number) => {
    setCurrentTime(t);
    if (onCurrentTimeChange) {
      let chosen: DetectionItemOut[] = [];
      for (const [ts, list] of sampledTimestamps) {
        if (ts <= t + 0.05) chosen = list;
        else break;
      }
      onCurrentTimeChange(t, chosen);
    }
  };

  const renderOverlayPlayer = () => (
    <div className="space-y-2">
      <div className="relative rounded-xl overflow-hidden bg-[#061522] border border-[#075985]/50">
        <video
          ref={origVideoRef}
          src={originalUrl}
          controls
          onTimeUpdate={(e) => handleTimeUpdate(e.currentTarget.currentTime)}
          className="w-full max-h-[420px] block mx-auto"
        />
        <svg
          viewBox={`0 0 ${safeW} ${safeH}`}
          className="absolute inset-0 w-full h-full pointer-events-none"
        >
          {showPaths &&
            activeDetections.map((det, idx) => {
              if (!det.track_id) return null;
              const trk = activeTrackMap.get(det.track_id);
              if (!trk || trk.trajectory_points.length < 2) return null;
              const pts = trk.trajectory_points
                .filter((p) => (p.t ?? 0) <= currentTime + 0.1)
                .slice(-20)
                .map((p) => `${p.x},${p.y}`)
                .join(' ');
              if (!pts) return null;
              return (
                <polyline
                  key={`path-${det.track_id}-${idx}`}
                  points={pts}
                  fill="none"
                  stroke="#00E0B8"
                  strokeWidth={Math.max(2, safeW / 320)}
                  strokeOpacity={0.85}
                />
              );
            })}

          {showBoxes &&
            activeDetections.map((det, idx) => {
              const color = CATEGORY_COLORS[det.category] ?? '#00D5FF';
              const w = Math.max(1, det.bbox.x2 - det.bbox.x1);
              const h = Math.max(1, det.bbox.y2 - det.bbox.y1);
              const fontSize = Math.max(12, Math.min(18, safeW / 55));
              const parts: string[] = [];
              if (showTrackIds && det.track_id != null) parts.push(`#${det.track_id}`);
              if (showLabels) parts.push(det.class_name);
              if (showConf) parts.push(`${(det.confidence * 100).toFixed(0)}%`);
              const labelText = parts.join(' ');
              const estW = Math.max(48, labelText.length * (fontSize * 0.62) + 12);
              const ly = det.bbox.y1 > fontSize + 12 ? det.bbox.y1 - fontSize - 8 : det.bbox.y1 + 4;

              return (
                <g key={det.id ?? idx}>
                  <rect
                    x={det.bbox.x1}
                    y={det.bbox.y1}
                    width={w}
                    height={h}
                    fill="transparent"
                    stroke={color}
                    strokeWidth={Math.max(2, safeW / 280)}
                    rx={3}
                  />
                  {labelText && (
                    <>
                      <rect x={det.bbox.x1} y={ly} width={estW} height={fontSize + 8} fill={color} rx={3} />
                      <text
                        x={det.bbox.x1 + 5}
                        y={ly + fontSize}
                        fill="#061522"
                        fontSize={fontSize}
                        fontWeight="700"
                      >
                        {labelText}
                      </text>
                    </>
                  )}
                </g>
              );
            })}
        </svg>
      </div>
      <div className="flex flex-wrap items-center justify-between text-xs text-[#9DB7C9] px-1">
        <span>
          Timestamp: <strong className="font-mono text-[#00D5FF]">{currentTime.toFixed(2)}s</strong> • Frame:{' '}
          <strong className="font-mono text-[#EAF6FF]">{Math.round(currentTime * safeFps)}</strong>
        </span>
        <span>
          Current Frame Detections:{' '}
          <strong className="font-mono text-[#00E0B8]">{activeDetections.length}</strong>
        </span>
      </div>
    </div>
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          {processedUrl && (
            <button
              type="button"
              onClick={() => setMode('processed')}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium cursor-pointer ${
                mode === 'processed' ? 'bg-[#00D5FF] text-[#061522]' : 'bg-[#082A40] text-[#9DB7C9]'
              }`}
            >
              Processed Output Video
            </button>
          )}
          <button
            type="button"
            onClick={() => setMode('original')}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium cursor-pointer ${
              mode === 'original' ? 'bg-[#00D5FF] text-[#061522]' : 'bg-[#082A40] text-[#9DB7C9]'
            }`}
          >
            Original + Interactive Overlays
          </button>
          {processedUrl && (
            <button
              type="button"
              onClick={() => setMode('dual')}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium cursor-pointer ${
                mode === 'dual' ? 'bg-[#00D5FF] text-[#061522]' : 'bg-[#082A40] text-[#9DB7C9]'
              }`}
            >
              Side-by-Side Players
            </button>
          )}
        </div>

        {(mode === 'original' || mode === 'dual') && (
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
              className={`px-2 py-1 rounded-lg text-xs border inline-flex items-center gap-1 cursor-pointer ${
                showLabels ? 'border-[#00E0B8]/50 bg-[#00E0B8]/15 text-[#00E0B8]' : 'border-[#075985] text-[#9DB7C9]'
              }`}
            >
              <Tag className="w-3 h-3" /> Labels
            </button>
            <button
              type="button"
              onClick={() => setShowConf((v) => !v)}
              className={`px-2 py-1 rounded-lg text-xs border cursor-pointer ${
                showConf ? 'border-[#00D5FF]/50 bg-[#00D5FF]/15 text-[#00D5FF]' : 'border-[#075985] text-[#9DB7C9]'
              }`}
            >
              Conf %
            </button>
            <button
              type="button"
              onClick={() => setShowTrackIds((v) => !v)}
              className={`px-2 py-1 rounded-lg text-xs border cursor-pointer ${
                showTrackIds ? 'border-[#FFB547]/50 bg-[#FFB547]/15 text-[#FFB547]' : 'border-[#075985] text-[#9DB7C9]'
              }`}
            >
              Track IDs
            </button>
            <button
              type="button"
              onClick={() => setShowPaths((v) => !v)}
              className={`px-2 py-1 rounded-lg text-xs border inline-flex items-center gap-1 cursor-pointer ${
                showPaths ? 'border-[#00E0B8]/50 bg-[#00E0B8]/15 text-[#00E0B8]' : 'border-[#075985] text-[#9DB7C9]'
              }`}
            >
              <Route className="w-3 h-3" /> Paths
            </button>
          </div>
        )}
      </div>

      {mode === 'processed' && processedUrl && (
        <div className="space-y-2">
          <video
            ref={procVideoRef}
            src={processedUrl}
            controls
            onTimeUpdate={(e) => handleTimeUpdate(e.currentTarget.currentTime)}
            className="w-full max-h-[460px] rounded-xl bg-[#061522] border border-[#075985]/50"
          />
          <div className="flex flex-wrap items-center justify-between text-xs text-[#9DB7C9] px-1">
            <span>
              Timestamp: <strong className="font-mono text-[#00D5FF]">{currentTime.toFixed(2)}s</strong> • Frame:{' '}
              <strong className="font-mono text-[#EAF6FF]">{Math.round(currentTime * safeFps)}</strong>
            </span>
            <span>
              Sampled Frame Detections:{' '}
              <strong className="font-mono text-[#00E0B8]">{activeDetections.length}</strong>
            </span>
          </div>
        </div>
      )}

      {mode === 'original' && renderOverlayPlayer()}

      {mode === 'dual' && processedUrl && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <div className="text-xs font-medium text-[#9DB7C9]">Original + Interactive Overlays</div>
            {renderOverlayPlayer()}
          </div>
          <div className="space-y-1.5">
            <div className="text-xs font-medium text-[#00D5FF]">Rendered Annotated MP4</div>
            <video
              src={processedUrl}
              controls
              className="w-full max-h-[420px] rounded-xl bg-[#061522] border border-[#075985]/50"
            />
          </div>
        </div>
      )}
    </div>
  );
};
