import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  Download,
  FileJson,
  FileSpreadsheet,
  Loader2,
  Play,
  Route,
  Sparkles,
  Square,
  Volume2,
} from 'lucide-react';
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, resolveMediaUrl } from '../services/api';
import type { DetectionItemOut, DetectionRecordResponse, VideoJobStatusResponse } from '../types/api';
import { useApp } from '../context/AppContext';
import { buildDetectionAnnouncement } from '../utils/speech';
import { PageHeader } from '../components/layout/PageHeader';
import { Dropzone } from '../components/common/Dropzone';
import { DetectionTable } from '../components/common/DetectionTable';
import { SceneUnderstandingCard } from '../components/common/SceneUnderstandingCard';
import { VideoPlaybackViewer } from '../components/common/VideoPlaybackViewer';
import { HazardAlertBanner } from '../components/common/HazardAlertBanner';
import { ErrorBanner, ModelUnavailableBanner, SuccessBanner } from '../components/common/StatusStates';

export const VideoDetectionPage: React.FC = () => {
  const {
    setActivePage,
    modelStatus,
    settings,
    selectedRecordId,
    setSelectedRecordId,
    autoReadAloud,
    isSpeaking,
    speechSupported,
    speakAnnouncement,
    stopAnnouncement,
  } = useApp();
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [confidence, setConfidence] = useState(settings?.confidence_threshold ?? 0.25);
  const [iou, setIou] = useState(settings?.iou_threshold ?? 0.45);
  const [stride, setStride] = useState(settings?.video_frame_stride ?? 5);
  const [enhance, setEnhance] = useState(false);
  const [drawTrajectories, setDrawTrajectories] = useState(true);

  const [job, setJob] = useState<VideoJobStatusResponse | null>(null);
  const [reopenedResult, setReopenedResult] = useState<DetectionRecordResponse | null>(null);
  const [currentFrameDetCount, setCurrentFrameDetCount] = useState<number>(0);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pollTimer = useRef<number | null>(null);

  useEffect(() => {
    if (settings) {
      setConfidence(settings.confidence_threshold);
      setIou(settings.iou_threshold);
      setStride(settings.video_frame_stride);
    }
  }, [settings]);

  // Support reopening a saved video record from Detection History
  useEffect(() => {
    if (!selectedRecordId) return;
    let cancelled = false;
    const loadSaved = async () => {
      try {
        const rec = await api.getRecord(selectedRecordId);
        if (!cancelled && rec.media_type === 'video') {
          setReopenedResult(rec);
          setJob(null);
          setError(null);
        }
      } catch {
        // ignore if not found
      }
    };
    void loadSaved();
    return () => {
      cancelled = true;
    };
  }, [selectedRecordId]);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  useEffect(() => {
    return () => {
      if (pollTimer.current) window.clearInterval(pollTimer.current);
    };
  }, []);

  const handleSelect = (file: File) => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(file);
    setPreviewUrl(URL.createObjectURL(file));
    setSelectedRecordId(null);
    setReopenedResult(null);
    setJob(null);
    setError(null);
  };

  const handleClear = (keepError = false) => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    if (pollTimer.current) window.clearInterval(pollTimer.current);
    setSelectedFile(null);
    setPreviewUrl(null);
    setSelectedRecordId(null);
    setReopenedResult(null);
    setJob(null);
    if (!keepError) setError(null);
  };

  const stopPolling = () => {
    if (pollTimer.current) {
      window.clearInterval(pollTimer.current);
      pollTimer.current = null;
    }
  };

  const handleCancelJob = async () => {
    if (!job?.job_id) return;
    try {
      const updated = await api.cancelVideoJob(job.job_id);
      setJob(updated);
      stopPolling();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not cancel video processing.');
    }
  };

  const startVideoAnalysis = async () => {
    if (!selectedFile) return;
    setSubmitting(true);
    setReopenedResult(null);
    setError(null);
    try {
      const form = new FormData();
      form.append('file', selectedFile);
      form.append('confidence', String(confidence));
      form.append('iou', String(iou));
      form.append('frame_stride', String(stride));
      form.append('enhance', String(enhance));
      form.append('draw_trajectories', String(drawTrajectories));
      const initial = await api.detectVideo(form);
      setJob(initial);

      stopPolling();
      pollTimer.current = window.setInterval(async () => {
        try {
          const status = await api.getVideoJobStatus(initial.job_id);
          setJob(status);
          if (status.status === 'completed' || status.status === 'failed' || status.status === 'cancelled') {
            stopPolling();
            if (status.status === 'completed' && status.result && autoReadAloud) {
              speakAnnouncement(buildDetectionAnnouncement(status.result));
            }
            if (status.status === 'failed') {
              setError(status.error || status.message);
            }
          }
        } catch (err) {
          stopPolling();
          setError(err instanceof Error ? err.message : 'Lost connection while polling video job.');
        }
      }, 900);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start video processing.');
    } finally {
      setSubmitting(false);
    }
  };

  const result = job?.result ?? reopenedResult;
  const va = result?.video_analytics;
  const confData = va
    ? Object.entries(va.confidence_distribution).map(([bucket, count]) => ({ bucket, count }))
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Video Detection & Tracking"
        subtitle="Stream underwater video (MP4, MOV, AVI, MKV, WEBM) frame-by-frame with ByteTrack-style multi-object tracking, trajectory analytics, and MP4/CSV/JSON exports."
      />

      <ModelUnavailableBanner />
      {error && <ErrorBanner message={error} />}

      {/* Upload + Stream Controls */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 glass-panel rounded-2xl p-5">
          <Dropzone
            accept=".mp4,.avi,.mov,.mkv,.webm"
            mediaKind="video"
            maxSizeMb={settings?.max_upload_mb ?? 100}
            selectedFile={selectedFile}
            previewUrl={previewUrl}
            onFileSelected={handleSelect}
            onClear={handleClear}
            onValidationError={(msg) => setError(msg)}
          />
        </div>

        <div className="glass-panel rounded-2xl p-5 space-y-4 flex flex-col justify-between">
          <div className="space-y-4">
            <h2 className="text-base font-semibold text-[#EAF6FF]">Stream &amp; Tracking Controls</h2>

            <div>
              <div className="flex justify-between text-xs mb-1">
                <span className="text-[#9DB7C9]">Confidence Threshold</span>
                <span className="font-mono text-[#00D5FF]">{(confidence * 100).toFixed(0)}%</span>
              </div>
              <input
                type="range"
                min={0.05}
                max={0.95}
                step={0.05}
                value={confidence}
                onChange={(e) => setConfidence(Number(e.target.value))}
                className="w-full accent-[#00D5FF]"
              />
            </div>

            <div>
              <div className="flex justify-between text-xs mb-1">
                <span className="text-[#9DB7C9]">NMS IoU Threshold</span>
                <span className="font-mono text-[#00D5FF]">{iou.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min={0.1}
                max={0.95}
                step={0.05}
                value={iou}
                onChange={(e) => setIou(Number(e.target.value))}
                className="w-full accent-[#00D5FF]"
              />
            </div>

            <div>
              <div className="flex justify-between text-xs mb-1">
                <span className="text-[#9DB7C9]">Frame Sample Stride (every N frames)</span>
                <span className="font-mono text-[#00E0B8]">{stride}</span>
              </div>
              <input
                type="range"
                min={1}
                max={30}
                step={1}
                value={stride}
                onChange={(e) => setStride(Number(e.target.value))}
                className="w-full accent-[#00E0B8]"
              />
            </div>

            <label className="flex items-center gap-2.5 text-xs text-[#EAF6FF] cursor-pointer">
              <input
                type="checkbox"
                checked={drawTrajectories}
                onChange={(e) => setDrawTrajectories(e.target.checked)}
                className="accent-[#00D5FF]"
              />
              <Route className="w-3.5 h-3.5 text-[#00D5FF]" />
              Draw object movement trajectories on output video
            </label>

            <label className="flex items-center gap-2.5 text-xs text-[#EAF6FF] cursor-pointer">
              <input
                type="checkbox"
                checked={enhance}
                onChange={(e) => setEnhance(e.target.checked)}
                className="accent-[#00D5FF]"
              />
              <Sparkles className="w-3.5 h-3.5 text-[#00E0B8]" />
              Apply underwater enhancement per frame
            </label>
          </div>

          <button
            onClick={() => void startVideoAnalysis()}
            disabled={!selectedFile || submitting || !modelStatus?.loaded || job?.status === 'processing'}
            className="w-full py-3 rounded-xl bg-[#00D5FF] hover:bg-[#00E0B8] text-[#061522] font-semibold text-sm flex items-center justify-center gap-2 disabled:opacity-50 cursor-pointer"
          >
            {submitting || job?.status === 'processing' ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Play className="w-4 h-4" />
            )}
            {job?.status === 'processing' ? 'Streaming Video...' : 'Process Underwater Video'}
          </button>
        </div>
      </div>

      {/* Processing Progress with FPS, ETA & Cancel */}
      {job && job.status !== 'completed' && job.status !== 'failed' && (
        <div className="glass-panel rounded-2xl p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="font-medium text-[#EAF6FF]">{job.message}</span>
            <div className="flex items-center gap-3">
              <span className="font-mono text-[#00D5FF]">{job.progress_pct.toFixed(1)}%</span>
              {(job.status === 'queued' || job.status === 'processing') && (
                <button
                  type="button"
                  onClick={() => void handleCancelJob()}
                  className="px-2.5 py-1 rounded-lg bg-[#FF5C68]/15 border border-[#FF5C68]/40 text-xs text-[#FF5C68] inline-flex items-center gap-1 cursor-pointer"
                >
                  <Square className="w-3 h-3" /> Cancel
                </button>
              )}
            </div>
          </div>
          <div className="w-full h-2.5 rounded-full bg-[#061522] overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-[#00D5FF] to-[#00E0B8] transition-all duration-300"
              style={{ width: `${job.progress_pct}%` }}
            />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#9DB7C9]">
            <span>
              Frames: {job.processed_frames} {job.total_frames ? `/ ${job.total_frames}` : ''} • Sampled inferences:{' '}
              {job.sampled_frames}
            </span>
            <span>
              Speed: <strong className="text-[#00E0B8]">{job.processing_fps.toFixed(1)} FPS</strong>
              {job.eta_seconds !== null && job.eta_seconds !== undefined
                ? ` • ETA: ~${job.eta_seconds.toFixed(1)} s`
                : ''}
            </span>
          </div>
        </div>
      )}

      {/* Video Results, Playback, Distinguished Counts, Tracks & Analytics */}
      {result && (
        <div className="space-y-6">
          <HazardAlertBanner
            items={result.items}
            onOpenAwareness={() => setActivePage('aqua-awareness')}
          />

          <SuccessBanner
            message={`Video processed (${result.video_total_frames ?? 0} frames at ${result.video_fps ?? 24} FPS, ${result.video_sampled_frames ?? 0
              } sampled) in ${(result.processing_time_ms / 1000).toFixed(1)} s. ${va ? `${va.estimated_unique_tracks} estimated unique track(s) across ${va.total_frame_detections} frame detection(s).` : ''
              }`}
          />

          {/* Distinguished Counts Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Detections in Current Frame</div>
              <div className="text-2xl font-bold text-[#00D5FF] mt-1">{currentFrameDetCount}</div>
              <div className="text-[11px] text-[#9DB7C9] mt-0.5">Live playback readout</div>
            </div>
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Total Frame Detections</div>
              <div className="text-2xl font-bold text-[#EAF6FF] mt-1">{result.total_detections}</div>
              <div className="text-[11px] text-[#9DB7C9] mt-0.5">Across {result.video_sampled_frames ?? 0} sampled frames</div>
            </div>
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Estimated Unique Tracks</div>
              <div className="text-2xl font-bold text-[#00E0B8] mt-1">{va?.estimated_unique_tracks ?? result.tracks.length}</div>
              <div className="text-[11px] text-[#FFB547] mt-0.5">Estimate (not permanent ID)</div>
            </div>
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Avg / Max Track Duration</div>
              <div className="text-2xl font-bold text-[#EAF6FF] mt-1">
                {va ? `${va.avg_track_duration_sec.toFixed(1)}s / ${va.max_track_duration_sec.toFixed(1)}s` : '0.0s'}
              </div>
              <div className="text-[11px] text-[#9DB7C9] mt-0.5">
                {result.width_px}×{result.height_px} • {result.video_duration_sec ?? 0}s clip
              </div>
            </div>
          </div>

          {va && (
            <div className="rounded-xl border border-[#FFB547]/35 bg-[#FFB547]/10 px-4 py-2.5 text-xs text-[#EAF6FF]">
              <strong>Tracking Note:</strong> {va.tracking_note}
            </div>
          )}

          {/* Playback Viewer & Export Actions */}
          <div className="glass-panel rounded-2xl p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-semibold text-[#EAF6FF]">Video Playback &amp; Overlay Viewer</h2>
              <div className="flex flex-wrap gap-2">
                {speechSupported && (
                  <button
                    type="button"
                    onClick={() => {
                      if (isSpeaking) stopAnnouncement();
                      else speakAnnouncement(buildDetectionAnnouncement(result));
                    }}
                    className="px-3 py-1.5 rounded-lg bg-[#00E0B8]/15 border border-[#00E0B8]/40 text-[#00E0B8] text-xs flex items-center gap-1.5 cursor-pointer"
                  >
                    <Volume2 className="w-3.5 h-3.5" />
                    {isSpeaking ? 'Stop Audio' : 'Read Aloud'}
                  </button>
                )}
                {result.processed_url && (
                  <a
                    href={resolveMediaUrl(result.processed_url)}
                    download={`annotated_${result.media_filename}.mp4`}
                    className="px-3 py-1.5 rounded-lg bg-[#00D5FF] text-[#061522] font-semibold text-xs flex items-center gap-1.5"
                  >
                    <Download className="w-3.5 h-3.5" />
                    Processed MP4
                  </a>
                )}
                <a
                  href={api.exportCsvUrl(result.id)}
                  className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-[#EAF6FF] text-xs flex items-center gap-1.5 hover:border-[#00D5FF]"
                >
                  <FileSpreadsheet className="w-3.5 h-3.5 text-[#00E0B8]" />
                  Detection CSV
                </a>
                <a
                  href={api.exportTracksCsvUrl(result.id)}
                  className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-[#EAF6FF] text-xs flex items-center gap-1.5 hover:border-[#00D5FF]"
                >
                  <Activity className="w-3.5 h-3.5 text-[#FFB547]" />
                  Tracking CSV
                </a>
                <a
                  href={api.exportJsonUrl(result.id)}
                  className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-[#EAF6FF] text-xs flex items-center gap-1.5 hover:border-[#00D5FF]"
                >
                  <FileJson className="w-3.5 h-3.5 text-[#00D5FF]" />
                  Summary JSON
                </a>
              </div>
            </div>

            <VideoPlaybackViewer
              originalUrl={resolveMediaUrl(result.original_url)}
              processedUrl={result.processed_url ? resolveMediaUrl(result.processed_url) : null}
              widthPx={result.width_px ?? 1}
              heightPx={result.height_px ?? 1}
              fps={result.video_fps ?? 24}
              items={result.items}
              tracks={result.tracks}
              onCurrentTimeChange={(_t, curDets: DetectionItemOut[]) => setCurrentFrameDetCount(curDets.length)}
            />
          </div>

          <SceneUnderstandingCard record={result} />

          {/* Per-Class Detections vs Estimated Tracks + Charts */}
          {va && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="glass-panel rounded-2xl p-5 space-y-3">
                <h2 className="text-base font-semibold text-[#EAF6FF]">Detection Timeline</h2>
                {va.detection_timeline.length > 0 ? (
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={va.detection_timeline}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#075985" strokeOpacity={0.35} />
                        <XAxis dataKey="timestamp_sec" stroke="#9DB7C9" fontSize={11} unit="s" />
                        <YAxis stroke="#9DB7C9" fontSize={11} allowDecimals={false} />
                        <Tooltip contentStyle={{ backgroundColor: '#061522', borderColor: '#075985', color: '#EAF6FF' }} />
                        <Area type="monotone" dataKey="detections" stroke="#00D5FF" fill="#00D5FF" fillOpacity={0.25} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p className="text-xs text-[#9DB7C9]">No objects detected in sampled frames.</p>
                )}
              </div>

              <div className="glass-panel rounded-2xl p-5 space-y-3">
                <h2 className="text-base font-semibold text-[#EAF6FF]">Confidence Distribution</h2>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={confData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#075985" strokeOpacity={0.35} />
                      <XAxis dataKey="bucket" stroke="#9DB7C9" fontSize={11} />
                      <YAxis stroke="#9DB7C9" fontSize={11} allowDecimals={false} />
                      <Tooltip contentStyle={{ backgroundColor: '#061522', borderColor: '#075985', color: '#EAF6FF' }} />
                      <Bar dataKey="count" fill="#00E0B8" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          )}

          {/* Per-Class Summary + Track Table */}
          <div className="glass-panel rounded-2xl p-5 space-y-4">
            <h2 className="text-base font-semibold text-[#EAF6FF]">
              Estimated Object Tracks ({result.tracks.length})
            </h2>

            {va && Object.keys(va.per_class_detections).length > 0 && (
              <div className="flex flex-wrap gap-2">
                {Object.entries(va.per_class_detections).map(([cls, detCnt]) => (
                  <span key={cls} className="px-3 py-1 rounded-full bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF]">
                    <strong className="text-[#00D5FF]">{cls}</strong>: {detCnt} frame det(s) ·{' '}
                    <strong className="text-[#00E0B8]">{va.per_class_estimated_tracks[cls] ?? 0}</strong> est. track(s) ·{' '}
                    {va.frames_with_class[cls] ?? 0} frame(s)
                  </span>
                ))}
              </div>
            )}

            {result.tracks.length === 0 ? (
              <p className="text-xs text-[#9DB7C9]">No multi-frame tracks recorded (zero detections exceeded confidence threshold).</p>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-[#075985]/45">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[#082A40] text-[#9DB7C9] uppercase text-[11px]">
                    <tr>
                      <th className="px-3 py-2.5">Track ID</th>
                      <th className="px-3 py-2.5">Class</th>
                      <th className="px-3 py-2.5">Category</th>
                      <th className="px-3 py-2.5">First Seen</th>
                      <th className="px-3 py-2.5">Last Seen</th>
                      <th className="px-3 py-2.5">Duration</th>
                      <th className="px-3 py-2.5">Appearances</th>
                      <th className="px-3 py-2.5">Conf (Min / Avg / Max)</th>
                      <th className="px-3 py-2.5">Direction</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#075985]/30 bg-[#061522]/60">
                    {result.tracks.map((trk) => (
                      <tr key={trk.track_id} className="hover:bg-[#082A40]/45">
                        <td className="px-3 py-2 font-mono text-[#FFB547]">#{trk.track_id}</td>
                        <td className="px-3 py-2 font-semibold text-[#EAF6FF]">{trk.class_name}</td>
                        <td className="px-3 py-2 text-[#9DB7C9]">{trk.category}</td>
                        <td className="px-3 py-2 font-mono">{trk.first_seen_sec.toFixed(2)}s (f{trk.first_seen_frame})</td>
                        <td className="px-3 py-2 font-mono">{trk.last_seen_sec.toFixed(2)}s (f{trk.last_seen_frame})</td>
                        <td className="px-3 py-2 font-mono text-[#00D5FF]">{trk.duration_sec.toFixed(2)}s</td>
                        <td className="px-3 py-2 font-mono">{trk.frame_appearances}</td>
                        <td className="px-3 py-2 font-mono text-[#00E0B8]">
                          {(trk.min_confidence * 100).toFixed(0)}% / {(trk.avg_confidence * 100).toFixed(0)}% /{' '}
                          {(trk.max_confidence * 100).toFixed(0)}%
                        </td>
                        <td className="px-3 py-2 text-[#EAF6FF]">{trk.movement_direction}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="glass-panel rounded-2xl p-5 space-y-3">
            <h2 className="text-base font-semibold text-[#EAF6FF]">
              Frame Detection Inventory ({result.items.length} frame detections)
            </h2>
            <DetectionTable items={result.items} showFrameInfo exportCsvHref={api.exportCsvUrl(result.id)} />
          </div>
        </div>
      )}
    </div>
  );
};
