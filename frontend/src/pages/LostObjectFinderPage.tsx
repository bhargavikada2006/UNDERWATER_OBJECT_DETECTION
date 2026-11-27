import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Crosshair,
  Download,
  Eye,
  FileSpreadsheet,
  FileText,
  History,
  Image as ImageIcon,
  Info,
  Loader2,
  Pause,
  Play,
  RotateCcw,
  Search,
  Sparkles,
  Trash2,
  Upload,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { api, resolveMediaUrl } from '../services/api';
import type {
  LostObjectCapabilitiesResponse,
  LostObjectDetectionOut,
  LostObjectHistoryItem,
  LostObjectJobStatusResponse,
  LostObjectResultResponse,
} from '../types/api';
import { PageHeader } from '../components/layout/PageHeader';
import { Dropzone } from '../components/common/Dropzone';
import { ErrorBanner, LoadingSkeleton } from '../components/common/StatusStates';

type GallerySortKey = 'confidence' | 'earliest' | 'latest' | 'quality';

const QUALITY_RANK: Record<string, number> = {
  'High Quality': 3,
  'Moderate Quality': 2,
  'Low / Blurry': 1,
};

const PIPELINE_STAGES = [
  'Validating video',
  'Extracting frames',
  'Enhancing & detecting target object',
  'Tracking & ranking detections',
  'Generating report & evidence images',
  'Analysis complete',
];

function formatDuration(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
}

export const LostObjectFinderPage: React.FC = () => {
  const [capabilities, setCapabilities] = useState<LostObjectCapabilitiesResponse | null>(null);
  const [history, setHistory] = useState<LostObjectHistoryItem[]>([]);
  const [loadingInit, setLoadingInit] = useState(true);

  // Target Selection State
  const [targetSearch, setTargetSearch] = useState('');
  const [targetMode, setTargetMode] = useState<'predefined' | 'custom'>('predefined');
  const [selectedPredefinedKey, setSelectedPredefinedKey] = useState<string>('trash_debris');
  const [customTargetName, setCustomTargetName] = useState('');
  const [targetDescription, setTargetDescription] = useState('');

  // Optional Reference Image State
  const [refFile, setRefFile] = useState<File | null>(null);
  const [refPreviewUrl, setRefPreviewUrl] = useState<string | null>(null);

  // Video Upload & Processing Options
  const [videoFile, setVideoFile] = useState<File | null>(null);
  const [videoPreviewUrl, setVideoPreviewUrl] = useState<string | null>(null);
  const [confidence, setConfidence] = useState<number>(0.28);
  const [frameStride, setFrameStride] = useState<number>(0); // 0 = auto adaptive
  const [enhanceFrames, setEnhanceFrames] = useState<boolean>(true);
  const [highResRefine, setHighResRefine] = useState<boolean>(true);

  // Running / Active Result State
  const [submitting, setSubmitting] = useState(false);
  const [activeJob, setActiveJob] = useState<LostObjectJobStatusResponse | null>(null);
  const [result, setResult] = useState<LostObjectResultResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Interactive Results Viewer State
  const [selectedDetId, setSelectedDetId] = useState<number | null>(null);
  const [gallerySort, setGallerySort] = useState<GallerySortKey>('confidence');
  const [viewerMode, setViewerMode] = useState<'highlighted' | 'original'>('highlighted');
  const [showOverlayBox, setShowOverlayBox] = useState(true);
  const [showOverlayLabel, setShowOverlayLabel] = useState(true);
  const [showOverlayConf, setShowOverlayConf] = useState(true);
  const [zoomScale, setZoomScale] = useState<number>(1);
  const [isPlaying, setIsPlaying] = useState(false);
  const resultVideoRef = useRef<HTMLVideoElement | null>(null);

  const loadCapabilitiesAndHistory = useCallback(async () => {
    setLoadingInit(true);
    try {
      const [caps, hist] = await Promise.all([
        api.getLostObjectCapabilities(),
        api.listLostObjectHistory(15),
      ]);
      setCapabilities(caps);
      setHistory(hist);
      const firstSupported = caps.predefined_targets.find((t) => t.supported_by_active_model);
      if (firstSupported) {
        setSelectedPredefinedKey(firstSupported.key);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Lost Object Finder capabilities.');
    } finally {
      setLoadingInit(false);
    }
  }, []);

  useEffect(() => {
    void loadCapabilitiesAndHistory();
  }, [loadCapabilitiesAndHistory]);

  // Clean up local object URLs on unmount/change
  useEffect(() => {
    return () => {
      if (videoPreviewUrl) URL.revokeObjectURL(videoPreviewUrl);
    };
  }, [videoPreviewUrl]);

  useEffect(() => {
    return () => {
      if (refPreviewUrl) URL.revokeObjectURL(refPreviewUrl);
    };
  }, [refPreviewUrl]);

  const filteredTargets = useMemo(() => {
    const items = capabilities?.predefined_targets ?? [];
    const q = targetSearch.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (t) =>
        t.label.toLowerCase().includes(q) ||
        t.aliases.some((a) => a.toLowerCase().includes(q)),
    );
  }, [capabilities, targetSearch]);

  const selectedPredefined = useMemo(
    () =>
      capabilities?.predefined_targets.find((t) => t.key === selectedPredefinedKey) ??
      null,
    [capabilities, selectedPredefinedKey],
  );

  const effectiveTargetName = useMemo(() => {
    if (targetMode === 'custom') return customTargetName.trim();
    return selectedPredefined?.label ?? '';
  }, [targetMode, customTargetName, selectedPredefined]);

  const effectiveTargetSupported = useMemo(() => {
    if (refFile || capabilities?.supports_open_vocabulary) return Boolean(effectiveTargetName);
    if (targetMode === 'predefined' && selectedPredefined) {
      return selectedPredefined.supported_by_active_model;
    }
    if (targetMode === 'custom' && customTargetName.trim() && capabilities) {
      const q = customTargetName.trim().toLowerCase().replaceAll('_', ' ');
      return capabilities.supported_model_classes.some(
        (c) => c.toLowerCase().replaceAll('_', ' ') === q || q.includes(c.toLowerCase()),
      );
    }
    return false;
  }, [refFile, targetMode, selectedPredefined, customTargetName, capabilities, effectiveTargetName]);

  // Background polling loop while job is active
  useEffect(() => {
    if (!activeJob || !['queued', 'validating', 'processing'].includes(activeJob.status)) {
      return;
    }
    const timer = window.setInterval(async () => {
      try {
        const next = await api.getLostObjectJobStatus(activeJob.analysis_id);
        setActiveJob(next);
        if (next.status === 'completed' && next.result) {
          setResult(next.result);
          setSelectedDetId(next.result.best_detection?.id ?? next.result.detections[0]?.id ?? null);
          setZoomScale(1);
          const hist = await api.listLostObjectHistory(15);
          setHistory(hist);
        } else if (next.status === 'failed' || next.status === 'cancelled') {
          if (next.error_message) setError(next.error_message);
          const hist = await api.listLostObjectHistory(15);
          setHistory(hist);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Lost connection while tracking video analysis.');
      }
    }, 900);
    return () => window.clearInterval(timer);
  }, [activeJob]);

  const handleVideoSelected = (file: File) => {
    setError(null);
    if (videoPreviewUrl) URL.revokeObjectURL(videoPreviewUrl);
    setVideoFile(file);
    setVideoPreviewUrl(URL.createObjectURL(file));
  };

  const isSelectedImage = useMemo(() => {
    if (!videoFile) return false;
    const ext = '.' + (videoFile.name.split('.').pop()?.toLowerCase() ?? '');
    return ['.jpg', '.jpeg', '.png', '.webp'].includes(ext);
  }, [videoFile]);

  const isResultImage = useMemo(() => {
    if (!result) return false;
    const ext = '.' + (result.video_filename.split('.').pop()?.toLowerCase() ?? '');
    return (result.total_frames <= 1 && result.video_duration_sec === 0) || ['.jpg', '.jpeg', '.png', '.webp'].includes(ext);
  }, [result]);

  const handleRefImageSelected = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    e.target.value = '';
    if (!f) return;
    const ext = '.' + (f.name.split('.').pop()?.toLowerCase() ?? '');
    if (!['.jpg', '.jpeg', '.png', '.webp'].includes(ext)) {
      setError('Reference image must be JPG, PNG, or WEBP.');
      return;
    }
    if (f.size > 20 * 1024 * 1024) {
      setError('Reference image must be under 20 MB.');
      return;
    }
    if (refPreviewUrl) URL.revokeObjectURL(refPreviewUrl);
    setRefFile(f);
    setRefPreviewUrl(URL.createObjectURL(f));
    setError(null);
  };

  const handleStartSearch = async () => {
    if (!videoFile) {
      setError('Please upload an underwater image or video first.');
      return;
    }
    if (!effectiveTargetName) {
      setError('Please select a target object or enter a custom object name.');
      return;
    }
    setError(null);
    setSubmitting(true);
    setResult(null);
    setSelectedDetId(null);

    try {
      const fd = new FormData();
      fd.append('media', videoFile);
      fd.append('target_object', effectiveTargetName);
      fd.append('target_category', targetMode);
      if (targetDescription.trim()) fd.append('target_description', targetDescription.trim());
      fd.append('confidence', String(confidence));
      fd.append('frame_stride', String(frameStride));
      fd.append('enhance', String(enhanceFrames));
      fd.append('high_res_refine', String(highResRefine));
      if (refFile) fd.append('reference_image', refFile);

      const job = await api.startLostObjectAnalysis(fd);
      setActiveJob(job);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start Lost Object Finder analysis.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancelJob = async () => {
    if (!activeJob) return;
    try {
      const updated = await api.cancelLostObjectJob(activeJob.analysis_id);
      setActiveJob(updated);
    } catch {
      // ignore cancel errors if already done
    }
  };

  const handleLoadSavedAnalysis = async (analysisId: string) => {
    setError(null);
    try {
      const loaded = await api.getLostObjectAnalysis(analysisId);
      setResult(loaded);
      setActiveJob(null);
      setSelectedDetId(loaded.best_detection?.id ?? loaded.detections[0]?.id ?? null);
      setZoomScale(1);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load saved recovery analysis.');
    }
  };

  const handleDeleteSavedAnalysis = async (analysisId: string) => {
    try {
      await api.deleteLostObjectAnalysis(analysisId);
      setHistory((prev) => prev.filter((h) => h.analysis_id !== analysisId));
      if (result?.analysis_id === analysisId) {
        setResult(null);
        setSelectedDetId(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete analysis record.');
    }
  };

  const sortedDetections = useMemo(() => {
    const list = [...(result?.detections ?? [])];
    if (gallerySort === 'confidence') {
      return list.sort((a, b) => b.confidence - a.confidence);
    }
    if (gallerySort === 'earliest') {
      return list.sort((a, b) => a.timestamp_sec - b.timestamp_sec);
    }
    if (gallerySort === 'latest') {
      return list.sort((a, b) => b.timestamp_sec - a.timestamp_sec);
    }
    return list.sort(
      (a, b) =>
        (QUALITY_RANK[b.quality_label] ?? 0) - (QUALITY_RANK[a.quality_label] ?? 0) ||
        b.sharpness_score - a.sharpness_score,
    );
  }, [result, gallerySort]);

  const activeDet: LostObjectDetectionOut | null = useMemo(() => {
    if (!result || result.detections.length === 0) return null;
    return (
      result.detections.find((d) => d.id === selectedDetId) ??
      result.best_detection ??
      result.detections[0]
    );
  }, [result, selectedDetId]);

  const activeDetIndex = useMemo(() => {
    if (!activeDet) return -1;
    return sortedDetections.findIndex((d) => d.id === activeDet.id);
  }, [sortedDetections, activeDet]);

  const jumpToDetection = (det: LostObjectDetectionOut) => {
    setSelectedDetId(det.id);
    if (resultVideoRef.current) {
      resultVideoRef.current.currentTime = det.timestamp_sec;
    }
  };

  const togglePlayPause = () => {
    const vid = resultVideoRef.current;
    if (!vid) return;
    if (vid.paused) {
      void vid.play();
      setIsPlaying(true);
    } else {
      vid.pause();
      setIsPlaying(false);
    }
  };

  if (loadingInit && !capabilities) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Lost Object Finder"
          subtitle="Search underwater photos or video footage for lost objects using AI-powered analysis."
          badge="AI Recovery Analysis"
        />
        <LoadingSkeleton lines={5} heightClass="h-16" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Lost Object Finder"
        subtitle="Search underwater photos or video footage for lost objects using AI-powered analysis."
        badge="AI Recovery Analysis"
        actions={
          capabilities && (
            <span className="px-3 py-1.5 rounded-xl bg-[#031422] border border-[#00D5FF]/30 text-xs text-[#CBE3F4]">
              Active Engine: <strong className="text-[#00D5FF]">{capabilities.active_model_name}</strong> ({capabilities.supported_model_classes.length} classes)
            </span>
          )
        }
      />

      {error && <ErrorBanner message={error} />}

      {/* Target Selection + Video Upload Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left: Target Object Selection & Reference Photo */}
        <div className="lg:col-span-6 glass-panel rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <h2 className="text-base font-semibold text-[#EAF6FF] flex items-center gap-2">
              <Crosshair className="w-4 h-4 text-[#00D5FF]" />
              1. Specify Lost Object Target
            </h2>
            <div className="flex rounded-xl bg-[#031422] p-0.5 border border-[#075985]/60 text-xs">
              <button
                type="button"
                onClick={() => setTargetMode('predefined')}
                className={`px-3 py-1 rounded-lg cursor-pointer transition-colors ${
                  targetMode === 'predefined'
                    ? 'bg-[#00D5FF] text-[#061522] font-semibold'
                    : 'text-[#9DB7C9] hover:text-[#EAF6FF]'
                }`}
              >
                Predefined Objects
              </button>
              <button
                type="button"
                onClick={() => setTargetMode('custom')}
                className={`px-3 py-1 rounded-lg cursor-pointer transition-colors ${
                  targetMode === 'custom'
                    ? 'bg-[#00D5FF] text-[#061522] font-semibold'
                    : 'text-[#9DB7C9] hover:text-[#EAF6FF]'
                }`}
              >
                Custom Search
              </button>
            </div>
          </div>

          {targetMode === 'predefined' ? (
            <div className="space-y-3">
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-[#9DB7C9] absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={targetSearch}
                  onChange={(e) => setTargetSearch(e.target.value)}
                  placeholder="Search target (gold chain, ring, watch, smartphone, debris, shell...)"
                  className="w-full rounded-xl bg-[#031422]/85 border border-[#075985]/70 pl-8 pr-3 py-2 text-xs text-[#EAF6FF] placeholder:text-[#9DB7C9]/60"
                />
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 max-h-56 overflow-y-auto pr-1">
                {filteredTargets.map((item) => {
                  const selected = selectedPredefinedKey === item.key;
                  return (
                    <button
                      key={item.key}
                      type="button"
                      onClick={() => setSelectedPredefinedKey(item.key)}
                      className={`text-left rounded-xl p-2.5 border transition-colors cursor-pointer ${
                        selected
                          ? 'bg-[#00D5FF]/15 border-[#00D5FF] text-[#EAF6FF]'
                          : 'bg-[#031422]/70 border-[#075985]/45 text-[#CBE3F4] hover:border-[#00D5FF]/45'
                      }`}
                    >
                      <div className="text-xs font-semibold truncate">{item.label}</div>
                      <div className="mt-1">
                        {item.matched_model_class ? (
                          <span className="inline-block text-[10px] px-1.5 py-0.5 rounded bg-[#35D07F]/15 text-[#35D07F] border border-[#35D07F]/35">
                            YOLO Ready
                          </span>
                        ) : item.supported_by_active_model ? (
                          <span className="inline-block text-[10px] px-1.5 py-0.5 rounded bg-[#00D5FF]/15 text-[#00D5FF] border border-[#00D5FF]/35">
                            AI Open-Vocab Ready
                          </span>
                        ) : (
                          <span className="inline-block text-[10px] px-1.5 py-0.5 rounded bg-[#FFB547]/15 text-[#FFB547] border border-[#FFB547]/35">
                            Needs Ref Photo / Custom Weights
                          </span>
                        )}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          ) : (
            <div className="space-y-2">
              <label className="block text-xs text-[#9DB7C9]">
                Custom Target Object Name
              </label>
              <input
                type="text"
                value={customTargetName}
                onChange={(e) => setCustomTargetName(e.target.value)}
                placeholder='e.g. "My gold chain", "Small silver ring", "Black smartphone", "trash"'
                className="w-full rounded-xl bg-[#031422]/85 border border-[#075985]/70 px-3 py-2 text-xs text-[#EAF6FF]"
              />
            </div>
          )}

          {/* Optional Description */}
          <div className="space-y-1.5">
            <label className="block text-xs text-[#9DB7C9]">
              Optional Object Description (notes &amp; recovery context)
            </label>
            <input
              type="text"
              value={targetDescription}
              onChange={(e) => setTargetDescription(e.target.value)}
              placeholder="e.g. Thin yellow-gold chain with a small circular pendant near rocks"
              className="w-full rounded-xl bg-[#031422]/85 border border-[#075985]/70 px-3 py-2 text-xs text-[#EAF6FF]"
            />
          </div>

          {/* Optional Reference Image Upload */}
          <div className="rounded-xl bg-[#031422]/75 border border-[#075985]/55 p-3.5 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <div className="text-xs font-semibold text-[#EAF6FF] flex items-center gap-1.5">
                <ImageIcon className="w-3.5 h-3.5 text-[#00E0B8]" />
                Optional Reference Photo of Lost Object
              </div>
              {refFile ? (
                <button
                  type="button"
                  onClick={() => {
                    if (refPreviewUrl) URL.revokeObjectURL(refPreviewUrl);
                    setRefFile(null);
                    setRefPreviewUrl(null);
                  }}
                  className="text-[11px] text-[#FF5C68] hover:underline inline-flex items-center gap-1 cursor-pointer"
                >
                  <X className="w-3 h-3" /> Remove
                </button>
              ) : (
                <label className="px-2.5 py-1 rounded-lg bg-[#082A40] hover:bg-[#075985] text-[11px] text-[#00D5FF] cursor-pointer inline-flex items-center gap-1">
                  <Upload className="w-3 h-3" /> Upload Photo
                  <input
                    type="file"
                    accept=".jpg,.jpeg,.png,.webp"
                    onChange={handleRefImageSelected}
                    className="hidden"
                  />
                </label>
              )}
            </div>

            {refPreviewUrl ? (
              <div className="flex items-center gap-3">
                <img
                  src={refPreviewUrl}
                  alt="Lost object reference"
                  className="w-16 h-16 object-cover rounded-lg border border-[#00E0B8]/50 bg-[#061522]"
                />
                <div className="text-[11px] text-[#B8F4D3] space-y-0.5">
                  <div className="font-semibold">Reference Visual Similarity Search Active</div>
                  <div className="text-[#9DB7C9]">
                    Matches candidate regions across video frames using multi-scale correlation, HSV color profile, and ORB features.
                  </div>
                </div>
              </div>
            ) : (
              <p className="text-[11px] text-[#9DB7C9]">
                Upload a clear photo of jewelry, keys, watch, phone, or custom object to enable visual similarity search when not natively supported by active YOLO weights.
              </p>
            )}
          </div>

          {/* Honest Support Status Indicator */}
          {effectiveTargetName && (
            <div
              className={`rounded-xl p-3 text-xs flex items-start gap-2 border ${
                effectiveTargetSupported
                  ? 'bg-[#35D07F]/10 border-[#35D07F]/40 text-[#D1FAE5]'
                  : 'bg-[#FFB547]/10 border-[#FFB547]/45 text-[#FEF3C7]'
              }`}
            >
              {effectiveTargetSupported ? (
                <CheckCircle2 className="w-4 h-4 text-[#35D07F] shrink-0 mt-0.5" />
              ) : (
                <AlertTriangle className="w-4 h-4 text-[#FFB547] shrink-0 mt-0.5" />
              )}
              <div>
                {effectiveTargetSupported ? (
                  refFile ? (
                    <>Ready to run <strong>Reference Image Visual Similarity Search</strong> for <strong>{effectiveTargetName}</strong>.</>
                  ) : selectedPredefined?.matched_model_class ? (
                    <><strong>{effectiveTargetName}</strong> is directly supported by active model class <code>{selectedPredefined.matched_model_class}</code>.</>
                  ) : (
                    <><strong>{effectiveTargetName}</strong> is ready via <strong>OpenCLIP ViT-B/32 + YOLO</strong> semantic object recognition (optional reference photo can further improve match precision).</>
                  )
                ) : (
                  <>
                    <strong>{effectiveTargetName}</strong> is not in the active MBARI/FathomNet YOLO classes (<code>{capabilities?.supported_model_classes.join(', ')}</code>). Upload a <strong>Reference Photo</strong> above to search visually, choose a YOLO-supported class, or configure custom weights in Settings.
                  </>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Right: Underwater Image / Video Upload & Pipeline Options */}
        <div className="lg:col-span-6 glass-panel rounded-2xl p-5 space-y-4">
          <h2 className="text-base font-semibold text-[#EAF6FF]">2. Upload Underwater Image / Video &amp; Options</h2>

          <Dropzone
            accept=".jpg,.jpeg,.png,.webp,.mp4,.mov,.avi,.mkv,.webm"
            mediaKind="media"
            maxSizeMb={capabilities?.max_video_upload_mb ?? 250}
            selectedFile={videoFile}
            previewUrl={videoPreviewUrl}
            onFileSelected={handleVideoSelected}
            onClear={() => {
              if (videoPreviewUrl) URL.revokeObjectURL(videoPreviewUrl);
              setVideoFile(null);
              setVideoPreviewUrl(null);
            }}
            onValidationError={(msg) => setError(msg)}
          />

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <div className="glass-subtle rounded-xl p-3 space-y-1.5">
              <div className="flex justify-between text-[#9DB7C9]">
                <span>Confidence / Match Floor</span>
                <span className="font-mono text-[#00D5FF]">{Math.round(confidence * 100)}%</span>
              </div>
              <input
                type="range"
                min={0.15}
                max={0.85}
                step={0.05}
                value={confidence}
                onChange={(e) => setConfidence(Number(e.target.value))}
                className="w-full accent-[#00D5FF]"
              />
            </div>

            <div className="glass-subtle rounded-xl p-3 space-y-1.5">
              <label className="block text-[#9DB7C9]">Frame Sampling Strategy</label>
              <select
                value={frameStride}
                disabled={isSelectedImage}
                onChange={(e) => setFrameStride(Number(e.target.value))}
                className="w-full rounded-lg bg-[#031422] border border-[#075985]/70 px-2.5 py-1.5 text-xs text-[#EAF6FF] disabled:opacity-50"
              >
                <option value={0}>Auto Adaptive (Recommended)</option>
                <option value={1}>Every Frame (Highest Accuracy)</option>
                <option value={2}>Every 2nd Frame</option>
                <option value={5}>Every 5th Frame (Balanced)</option>
                <option value={10}>Every 10th Frame (Fast Long-Video Scan)</option>
              </select>
            </div>
          </div>

          <div className="flex flex-wrap gap-4 text-xs text-[#CBE3F4]">
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={enhanceFrames}
                onChange={(e) => setEnhanceFrames(e.target.checked)}
                className="accent-[#00E0B8]"
              />
              <Sparkles className="w-3.5 h-3.5 text-[#00E0B8]" />
              Apply underwater color &amp; contrast enhancement
            </label>
            {!isSelectedImage && (
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={highResRefine}
                  onChange={(e) => setHighResRefine(e.target.checked)}
                  className="accent-[#00D5FF]"
                />
                High-accuracy refinement around detected timestamps
              </label>
            )}
          </div>

          <button
            type="button"
            disabled={submitting || !videoFile || !effectiveTargetName}
            onClick={() => void handleStartSearch()}
            className="w-full py-2.5 rounded-xl bg-gradient-to-r from-[#00D5FF] to-[#00E0B8] hover:brightness-110 text-[#061522] font-semibold text-sm inline-flex items-center justify-center gap-2 disabled:opacity-45 cursor-pointer"
          >
            {submitting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                {isSelectedImage ? 'Starting Image Analysis...' : 'Starting Video Analysis...'}
              </>
            ) : (
              <>
                <Search className="w-4 h-4" />
                {isSelectedImage
                  ? 'Search Image for Lost Object'
                  : videoFile
                    ? 'Search Video for Lost Object'
                    : 'Search Image / Video for Lost Object'}
              </>
            )}
          </button>
        </div>
      </div>

      {/* Real-Time Progress Panel */}
      {activeJob && ['queued', 'validating', 'processing'].includes(activeJob.status) && (
        <div className="glass-panel rounded-2xl p-5 space-y-4 border-[#00D5FF]/40">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <Loader2 className="w-5 h-5 text-[#00D5FF] animate-spin" />
              <div>
                <div className="text-sm font-semibold text-[#EAF6FF]">
                  {activeJob.current_stage}
                </div>
                <div className="text-xs text-[#9DB7C9]">
                  Frames analyzed: {activeJob.frames_analyzed} / {activeJob.total_frames || '?'}
                  {activeJob.eta_seconds != null ? ` · Est. remaining: ${activeJob.eta_seconds.toFixed(1)}s` : ''}
                </div>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <span className="font-mono text-sm font-bold text-[#00D5FF]">
                {activeJob.progress_pct.toFixed(1)}%
              </span>
              <button
                type="button"
                onClick={() => void handleCancelJob()}
                className="px-3 py-1 rounded-lg bg-[#FF5C68]/15 border border-[#FF5C68]/50 text-xs text-[#FFD1D6] cursor-pointer"
              >
                Cancel
              </button>
            </div>
          </div>

          <div className="h-2.5 rounded-full bg-[#031422] overflow-hidden border border-[#075985]/50">
            <div
              className="h-full bg-gradient-to-r from-[#00D5FF] to-[#00E0B8] transition-all duration-300"
              style={{ width: `${Math.min(100, Math.max(2, activeJob.progress_pct))}%` }}
            />
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 text-[11px]">
            {PIPELINE_STAGES.map((st, idx) => {
              const currentIdx = PIPELINE_STAGES.findIndex((s) =>
                activeJob.current_stage.toLowerCase().includes(s.split(' ')[0].toLowerCase()),
              );
              const done = currentIdx > idx;
              const current = currentIdx === idx;
              return (
                <div
                  key={st}
                  className={`rounded-lg px-2.5 py-1.5 border ${
                    done
                      ? 'bg-[#35D07F]/15 border-[#35D07F]/45 text-[#B8F4D3]'
                      : current
                        ? 'bg-[#00D5FF]/15 border-[#00D5FF]/60 text-[#EAF6FF] font-semibold'
                        : 'bg-[#031422]/60 border-[#075985]/35 text-[#9DB7C9]/70'
                  }`}
                >
                  {st}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Analysis Results Dashboard */}
      {result && result.status === 'completed' && (
        <div className="space-y-6">
          {/* A. Summary KPIs */}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
            {[
              { label: 'Target Searched', value: result.target_name, tone: 'text-[#00D5FF] text-sm' },
              {
                label: isResultImage ? 'Media Type' : 'Video Duration',
                value: isResultImage ? 'Image' : formatDuration(result.video_duration_sec),
                tone: 'text-[#EAF6FF] text-xl',
              },
              { label: 'Frames Analyzed', value: `${result.frames_analyzed}`, tone: 'text-[#EAF6FF] text-xl' },
              { label: 'Total Detections', value: `${result.detection_count}`, tone: result.detection_count > 0 ? 'text-[#35D07F] text-xl' : 'text-[#FFB547] text-xl' },
              { label: 'Unique Tracks', value: `${result.unique_tracks}`, tone: 'text-[#00E0B8] text-xl' },
              { label: 'Processing Time', value: `${(result.processing_time_ms / 1000).toFixed(2)}s`, tone: 'text-[#EAF6FF] text-xl' },
              { label: 'Highest Confidence', value: `${(result.highest_confidence * 100).toFixed(1)}%`, tone: 'text-[#00D5FF] text-xl' },
            ].map((kpi) => (
              <div key={kpi.label} className="glass-panel rounded-2xl p-3.5">
                <div className="text-[11px] text-[#9DB7C9]">{kpi.label}</div>
                <div className={`font-bold mt-1 truncate ${kpi.tone}`}>{kpi.value}</div>
              </div>
            ))}
          </div>

          {/* Transparent Analysis Notes */}
          {result.notes.length > 0 && (
            <div className="rounded-xl border border-[#00D5FF]/30 bg-[#00D5FF]/10 p-3.5 text-xs text-[#CBE3F4] space-y-1">
              {result.notes.map((n, i) => (
                <div key={i} className="flex items-start gap-2">
                  <Info className="w-4 h-4 text-[#00D5FF] shrink-0 mt-0.5" />
                  <span>{n}</span>
                </div>
              ))}
            </div>
          )}

          {result.detection_count === 0 ? (
            /* Empty / No-Detection State */
            <div className="glass-panel rounded-2xl p-8 text-center space-y-3">
              <AlertTriangle className="w-9 h-9 mx-auto text-[#FFB547]" />
              <h3 className="text-lg font-bold text-[#EAF6FF]">
                No matching object was detected in the analyzed {isResultImage ? 'image' : 'video'}.
              </h3>
              <p className="text-xs text-[#9DB7C9] max-w-2xl mx-auto">
                The AI model analyzed {result.frames_analyzed} frames and found zero matches meeting the {Math.round(result.confidence_threshold * 100)}% confidence floor. This does not confirm the object is absent from the water.
              </p>
              <div className="flex flex-wrap justify-center gap-2 text-xs pt-2">
                <span className="px-3 py-1 rounded-full bg-[#031422] border border-[#075985]/60 text-[#CBE3F4]">
                  Lower confidence threshold or use Every-Frame sampling
                </span>
                <span className="px-3 py-1 rounded-full bg-[#031422] border border-[#075985]/60 text-[#CBE3F4]">
                  Upload a closer Reference Photo from the same lighting angle
                </span>
                <span className="px-3 py-1 rounded-full bg-[#031422] border border-[#075985]/60 text-[#CBE3F4]">
                  Configure custom trained YOLO weights for specialty items
                </span>
              </div>
            </div>
          ) : (
            <>
              {/* B. Best Detection Spotlight + Downloads */}
              {result.best_detection && (
                <div className="glass-panel rounded-2xl p-5 space-y-4 border-[#00E0B8]/35">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <Award className="w-5 h-5 text-[#00E0B8]" />
                      <h2 className="text-base font-bold text-[#EAF6FF]">
                        Best Detection Frame — Evidence Spotlight
                      </h2>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <a
                        href={api.lostObjectFrameDownloadUrl(result.analysis_id, result.best_detection.id, 'highlighted')}
                        className="px-3 py-1.5 rounded-lg bg-[#00D5FF] text-[#061522] font-semibold text-xs inline-flex items-center gap-1.5"
                      >
                        <Download className="w-3.5 h-3.5" />
                        Download Best Evidence Image
                      </a>
                      <a
                        href={api.lostObjectExportUrl(result.analysis_id, 'html')}
                        className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF] inline-flex items-center gap-1.5"
                      >
                        <FileText className="w-3.5 h-3.5 text-[#00D5FF]" />
                        HTML Report
                      </a>
                      <a
                        href={api.lostObjectExportUrl(result.analysis_id, 'csv')}
                        className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF] inline-flex items-center gap-1.5"
                      >
                        <FileSpreadsheet className="w-3.5 h-3.5 text-[#00E0B8]" />
                        CSV
                      </a>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-center">
                    <div className="lg:col-span-7 rounded-xl overflow-hidden bg-[#031422] border border-[#00D5FF]/35">
                      <img
                        src={resolveMediaUrl(result.best_detection.evidence_url)}
                        alt="Best highlighted lost object detection"
                        className="w-full max-h-80 object-contain mx-auto"
                      />
                    </div>

                    <div className="lg:col-span-5 space-y-3">
                      <div className="rounded-xl bg-[#031422]/90 border border-[#00E0B8]/40 p-4 space-y-2 font-mono text-xs">
                        <div className="text-[#00E0B8] font-bold">TARGET: {result.target_name.toUpperCase()}</div>
                        <div className="text-[#EAF6FF]">DETECTED AT: {result.best_detection.timestamp_formatted}</div>
                        <div className="text-[#00D5FF]">CONFIDENCE: {(result.best_detection.confidence * 100).toFixed(1)}%</div>
                        <div className="text-[#CBE3F4]">FRAME: {result.best_detection.frame_index}</div>
                        <div className="text-[#9DB7C9]">QUALITY: {result.best_detection.quality_label} (Sharpness {result.best_detection.sharpness_score})</div>
                      </div>

                      {result.best_detection.crop_url && (
                        <div className="glass-subtle rounded-xl p-3 flex items-center gap-3">
                          <img
                            src={resolveMediaUrl(result.best_detection.crop_url)}
                            alt="Zoomed object crop"
                            className="w-20 h-20 object-contain rounded-lg bg-[#031422] border border-[#00D5FF]/40"
                          />
                          <div className="text-xs text-[#9DB7C9] space-y-1">
                            <div className="font-semibold text-[#EAF6FF]">Zoomed Target Crop</div>
                            <div>Coverage: {result.best_detection.frame_coverage_pct.toFixed(2)}% of frame</div>
                            <button
                              type="button"
                              onClick={() => jumpToDetection(result.best_detection!)}
                              className="text-[#00D5FF] hover:underline cursor-pointer"
                            >
                              Jump video to {result.best_detection.timestamp_formatted} →
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {/* C. Interactive Detection Timeline + Synchronized Video & Frame Viewer */}
              <div className="glass-panel rounded-2xl p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-base font-semibold text-[#EAF6FF] flex items-center gap-2">
                    <Clock className="w-4 h-4 text-[#00D5FF]" />
                    Interactive Detection Timeline &amp; Frame Viewer
                  </h2>
                  {activeDet && (
                    <div className="flex items-center gap-1.5 text-xs">
                      <button
                        type="button"
                        disabled={activeDetIndex <= 0}
                        onClick={() => activeDetIndex > 0 && jumpToDetection(sortedDetections[activeDetIndex - 1])}
                        className="px-2.5 py-1 rounded-lg bg-[#031422] border border-[#075985] text-[#EAF6FF] disabled:opacity-40 inline-flex items-center gap-1 cursor-pointer"
                      >
                        <ChevronLeft className="w-3.5 h-3.5" /> Prev
                      </button>
                      <button
                        type="button"
                        disabled={activeDetIndex < 0 || activeDetIndex >= sortedDetections.length - 1}
                        onClick={() =>
                          activeDetIndex < sortedDetections.length - 1 &&
                          jumpToDetection(sortedDetections[activeDetIndex + 1])
                        }
                        className="px-2.5 py-1 rounded-lg bg-[#031422] border border-[#075985] text-[#EAF6FF] disabled:opacity-40 inline-flex items-center gap-1 cursor-pointer"
                      >
                        Next <ChevronRight className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  )}
                </div>

                {/* Clickable Detection Timeline Scrubber */}
                <div className="rounded-xl bg-[#031422]/85 border border-[#075985]/60 p-3.5 space-y-2">
                  <div className="flex justify-between text-[11px] font-mono text-[#9DB7C9]">
                    <span>00:00</span>
                    <span>Click any marker to jump video &amp; inspect frame</span>
                    <span>{formatDuration(result.video_duration_sec)}</span>
                  </div>
                  <div className="relative h-7 flex items-center">
                    <div className="w-full h-1.5 rounded-full bg-[#082A40]" />
                    {result.timeline_events.map((ev) => {
                      const pct =
                        result.video_duration_sec > 0
                          ? Math.min(98, Math.max(2, (ev.timestamp_sec / result.video_duration_sec) * 100))
                          : 50;
                      const isSel = activeDet?.id === ev.detection_id;
                      const detObj = result.detections.find((d) => d.id === ev.detection_id);
                      return (
                        <button
                          key={ev.detection_id}
                          type="button"
                          title={`${ev.timestamp_formatted} — ${(ev.confidence * 100).toFixed(1)}%`}
                          onClick={() => detObj && jumpToDetection(detObj)}
                          style={{ left: `${pct}%` }}
                          className={`absolute -translate-x-1/2 rounded-full transition-transform cursor-pointer ${
                            isSel
                              ? 'w-4 h-4 bg-[#00E0B8] ring-4 ring-[#00E0B8]/30 scale-110 z-10'
                              : 'w-3 h-3 bg-[#00D5FF] hover:scale-125'
                          }`}
                        />
                      );
                    })}
                  </div>
                </div>

                {/* Video Player / Source Image (left) + Zoomable Highlighted Frame Viewer (right) */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 items-start">
                  {/* Source Media */}
                  <div className="glass-subtle rounded-xl p-3.5 space-y-2.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-[#EAF6FF]">
                        {isResultImage ? 'Source Underwater Image' : 'Source Underwater Video'}
                      </span>
                      {!isResultImage && (
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={togglePlayPause}
                            className="px-2.5 py-1 rounded-lg bg-[#082A40] border border-[#075985] text-[#00D5FF] inline-flex items-center gap-1 cursor-pointer"
                          >
                            {isPlaying ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}
                            {isPlaying ? 'Pause' : 'Play'}
                          </button>
                          {activeDet && (
                            <button
                              type="button"
                              onClick={() => jumpToDetection(activeDet)}
                              className="px-2.5 py-1 rounded-lg bg-[#00E0B8]/15 border border-[#00E0B8]/50 text-[#00E0B8] cursor-pointer"
                            >
                              Seek {activeDet.timestamp_formatted}
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                    {result.video_url && (
                      isResultImage ? (
                        <img
                          src={resolveMediaUrl(result.video_url)}
                          alt={result.video_filename}
                          className="w-full max-h-80 object-contain rounded-lg bg-[#031422]"
                        />
                      ) : (
                        <video
                          ref={resultVideoRef}
                          src={resolveMediaUrl(result.video_url)}
                          controls
                          onPlay={() => setIsPlaying(true)}
                          onPause={() => setIsPlaying(false)}
                          className="w-full max-h-80 rounded-lg bg-[#031422]"
                        />
                      )
                    )}
                  </div>

                  {/* Interactive Frame Viewer with Dynamic Bounding Box Overlays & Zoom */}
                  {activeDet && (
                    <div className="glass-subtle rounded-xl p-3.5 space-y-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        <span className="font-semibold text-[#EAF6FF]">
                          Frame #{activeDet.frame_index} ({activeDet.timestamp_formatted})
                        </span>
                        <div className="flex flex-wrap items-center gap-1">
                          <button
                            type="button"
                            onClick={() => setViewerMode((m) => (m === 'highlighted' ? 'original' : 'highlighted'))}
                            className={`px-2 py-1 rounded border text-[11px] cursor-pointer ${
                              viewerMode === 'highlighted'
                                ? 'bg-[#00D5FF]/20 border-[#00D5FF]/60 text-[#00D5FF]'
                                : 'bg-[#031422] border-[#075985] text-[#9DB7C9]'
                            }`}
                          >
                            <Eye className="w-3 h-3 inline mr-1" />
                            {viewerMode === 'highlighted' ? 'Highlighted' : 'Original'}
                          </button>
                          <button
                            type="button"
                            onClick={() => setZoomScale((z) => Math.min(2.5, Number((z + 0.25).toFixed(2))))}
                            aria-label="Zoom In"
                            className="p-1 rounded bg-[#031422] border border-[#075985] text-[#EAF6FF] cursor-pointer"
                          >
                            <ZoomIn className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => setZoomScale((z) => Math.max(1, Number((z - 0.25).toFixed(2))))}
                            aria-label="Zoom Out"
                            className="p-1 rounded bg-[#031422] border border-[#075985] text-[#EAF6FF] cursor-pointer"
                          >
                            <ZoomOut className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => setZoomScale(1)}
                            aria-label="Reset Zoom"
                            className="p-1 rounded bg-[#031422] border border-[#075985] text-[#9DB7C9] cursor-pointer"
                          >
                            <RotateCcw className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>

                      <div className="flex flex-wrap gap-3 text-[11px] text-[#9DB7C9]">
                        <label className="inline-flex items-center gap-1 cursor-pointer">
                          <input type="checkbox" checked={showOverlayBox} onChange={(e) => setShowOverlayBox(e.target.checked)} className="accent-[#00D5FF]" />
                          Box &amp; Reticle
                        </label>
                        <label className="inline-flex items-center gap-1 cursor-pointer">
                          <input type="checkbox" checked={showOverlayLabel} onChange={(e) => setShowOverlayLabel(e.target.checked)} className="accent-[#00D5FF]" />
                          Target Label
                        </label>
                        <label className="inline-flex items-center gap-1 cursor-pointer">
                          <input type="checkbox" checked={showOverlayConf} onChange={(e) => setShowOverlayConf(e.target.checked)} className="accent-[#00D5FF]" />
                          Confidence %
                        </label>
                      </div>

                      <div className="overflow-auto max-h-80 rounded-lg bg-[#031422] border border-[#075985]/60">
                        <div
                          className="relative mx-auto transition-transform origin-center"
                          style={{ transform: `scale(${zoomScale})` }}
                        >
                          <img
                            src={resolveMediaUrl(
                              viewerMode === 'original' ? activeDet.original_frame_url : activeDet.original_frame_url,
                            )}
                            alt={`Detection frame ${activeDet.frame_index}`}
                            className="w-full block"
                          />
                          {viewerMode === 'highlighted' && showOverlayBox && (
                            <svg
                              viewBox={`0 0 ${Math.max(1, result.width_px)} ${Math.max(1, result.height_px)}`}
                              className="absolute inset-0 w-full h-full pointer-events-none"
                            >
                              <rect
                                x={activeDet.x1}
                                y={activeDet.y1}
                                width={Math.max(2, activeDet.x2 - activeDet.x1)}
                                height={Math.max(2, activeDet.y2 - activeDet.y1)}
                                fill="#00D5FF22"
                                stroke="#00D5FF"
                                strokeWidth={Math.max(2, result.width_px / 220)}
                                rx={4}
                              />
                              <circle
                                cx={(activeDet.x1 + activeDet.x2) / 2}
                                cy={(activeDet.y1 + activeDet.y2) / 2}
                                r={Math.max(10, Math.max(activeDet.x2 - activeDet.x1, activeDet.y2 - activeDet.y1) * 0.6)}
                                fill="none"
                                stroke="#FFB547"
                                strokeWidth={Math.max(1.5, result.width_px / 320)}
                                strokeDasharray="6 4"
                              />
                              {(showOverlayLabel || showOverlayConf) && (
                                <text
                                  x={activeDet.x1}
                                  y={Math.max(18, activeDet.y1 - 8)}
                                  fill="#00E0B8"
                                  fontSize={Math.max(14, result.width_px / 38)}
                                  fontWeight="700"
                                >
                                  {[
                                    showOverlayLabel ? activeDet.detected_label : null,
                                    showOverlayConf ? `${(activeDet.confidence * 100).toFixed(1)}%` : null,
                                  ]
                                    .filter(Boolean)
                                    .join(' · ')}
                                </text>
                              )}
                            </svg>
                          )}
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#9DB7C9]">
                        <span>
                          Box: ({Math.round(activeDet.x1)}, {Math.round(activeDet.y1)}) → ({Math.round(activeDet.x2)}, {Math.round(activeDet.y2)})
                        </span>
                        <div className="flex gap-2">
                          <a
                            href={api.lostObjectFrameDownloadUrl(result.analysis_id, activeDet.id, 'highlighted')}
                            className="text-[#00D5FF] hover:underline inline-flex items-center gap-1"
                          >
                            <Download className="w-3 h-3" /> Highlighted
                          </a>
                          <a
                            href={api.lostObjectFrameDownloadUrl(result.analysis_id, activeDet.id, 'crop')}
                            className="text-[#00E0B8] hover:underline inline-flex items-center gap-1"
                          >
                            <Download className="w-3 h-3" /> Crop
                          </a>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {/* D. Sortable Detection Gallery */}
              <div className="glass-panel rounded-2xl p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-base font-semibold text-[#EAF6FF]">
                    Detection Gallery ({sortedDetections.length} Frames)
                  </h2>
                  <select
                    value={gallerySort}
                    onChange={(e) => setGallerySort(e.target.value as GallerySortKey)}
                    className="rounded-xl bg-[#031422] border border-[#075985] px-3 py-1.5 text-xs text-[#EAF6FF]"
                  >
                    <option value="confidence">Sort: Highest Confidence</option>
                    <option value="earliest">Sort: Earliest Timestamp</option>
                    <option value="latest">Sort: Latest Timestamp</option>
                    <option value="quality">Sort: Best Image Quality</option>
                  </select>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                  {sortedDetections.map((det) => {
                    const isSel = activeDet?.id === det.id;
                    return (
                      <div
                        key={det.id}
                        className={`rounded-xl overflow-hidden border transition-colors bg-[#031422]/85 ${
                          isSel ? 'border-[#00E0B8] ring-2 ring-[#00E0B8]/30' : 'border-[#075985]/50'
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => jumpToDetection(det)}
                          className="w-full block text-left cursor-pointer"
                        >
                          <img
                            src={resolveMediaUrl(det.evidence_url)}
                            alt={`Detection at ${det.timestamp_formatted}`}
                            className="w-full h-36 object-cover bg-[#061522]"
                          />
                        </button>
                        <div className="p-3 space-y-1.5 text-xs">
                          <div className="flex items-center justify-between">
                            <span className="font-mono font-bold text-[#00D5FF]">{det.timestamp_formatted}</span>
                            <span className="font-semibold text-[#35D07F]">{(det.confidence * 100).toFixed(1)}%</span>
                          </div>
                          <div className="text-[11px] text-[#9DB7C9] flex justify-between">
                            <span>Frame #{det.frame_index}</span>
                            <span>{det.track_id ? `Track #${det.track_id}` : 'Single Hit'}</span>
                          </div>
                          <div className="flex items-center justify-between pt-1">
                            <span className="text-[10px] px-2 py-0.5 rounded bg-[#082A40] text-[#CBE3F4]">
                              {det.quality_label}
                            </span>
                            <a
                              href={api.lostObjectFrameDownloadUrl(result.analysis_id, det.id, 'highlighted')}
                              className="text-[11px] text-[#00D5FF] hover:underline inline-flex items-center gap-1"
                            >
                              <Download className="w-3 h-3" /> Save
                            </a>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* E. Recent Saved Recovery Scans */}
      {history.length > 0 && (
        <div className="glass-panel rounded-2xl p-5 space-y-3">
          <h2 className="text-base font-semibold text-[#EAF6FF] flex items-center gap-2">
            <History className="w-4 h-4 text-[#00D5FF]" />
            Recent Lost Object Recovery Scans
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {history.map((h) => (
              <div
                key={h.analysis_id}
                className="glass-subtle rounded-xl p-3 flex items-center justify-between gap-2 text-xs"
              >
                <button
                  type="button"
                  onClick={() => void handleLoadSavedAnalysis(h.analysis_id)}
                  className="text-left min-w-0 flex-1 cursor-pointer"
                >
                  <div className="font-semibold text-[#EAF6FF] truncate">{h.target_name}</div>
                  <div className="text-[11px] text-[#9DB7C9] truncate">
                    {h.video_filename} · {h.detection_count} hits ({Math.round(h.highest_confidence * 100)}%)
                  </div>
                </button>
                <button
                  type="button"
                  onClick={() => void handleDeleteSavedAnalysis(h.analysis_id)}
                  title="Delete recovery scan"
                  className="p-1.5 rounded-lg text-[#FF5C68] hover:bg-[#FF5C68]/15 cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
