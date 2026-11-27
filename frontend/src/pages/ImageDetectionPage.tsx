import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  Cpu,
  Crosshair,
  Download,
  FileJson,
  FileSpreadsheet,
  Filter,
  Loader2,
  Play,
  RotateCcw,
  Ruler,
  Save,
  Sparkles,
  Trash2,
  Volume2,
} from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, resolveMediaUrl } from '../services/api';
import type { DetectionRecordResponse } from '../types/api';
import { useApp } from '../context/AppContext';
import { buildDetectionAnnouncement } from '../utils/speech';
import { PageHeader } from '../components/layout/PageHeader';
import { Dropzone } from '../components/common/Dropzone';
import { DetectionTable } from '../components/common/DetectionTable';
import { type CalibrationPoint, DetectionViewer } from '../components/common/DetectionViewer';
import { SceneUnderstandingCard } from '../components/common/SceneUnderstandingCard';
import { HazardAlertBanner } from '../components/common/HazardAlertBanner';
import { ErrorBanner, ModelUnavailableBanner, SuccessBanner } from '../components/common/StatusStates';

export const ImageDetectionPage: React.FC = () => {
  const {
    setActivePage,
    modelStatus,
    settings,
    refreshModelAndSettings,
    selectedRecordId,
    setSelectedRecordId,
    pendingDetectionFile,
    setPendingDetectionFile,
    autoReadAloud,
    isSpeaking,
    speechSupported,
    speakAnnouncement,
    stopAnnouncement,
  } = useApp();
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [confidence, setConfidence] = useState<number>(settings?.confidence_threshold ?? 0.25);
  const [iou, setIou] = useState<number>(settings?.iou_threshold ?? 0.45);
  const [enhance, setEnhance] = useState<boolean>(settings?.auto_enhance_default ?? false);
  const [forceReanalyze, setForceReanalyze] = useState<boolean>(false);
  const [selectedClasses, setSelectedClasses] = useState<string[]>([]);
  const [savingDefaultConf, setSavingDefaultConf] = useState(false);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);

  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DetectionRecordResponse | null>(null);

  // Interactive viewer, live post-inference display filter & calibration state
  const [highlightedId, setHighlightedId] = useState<number | null>(null);
  const [viewerClassFilter, setViewerClassFilter] = useState<string>('ALL');
  const [displayMinConf, setDisplayMinConf] = useState<number>(0);
  const [calibrationPickMode, setCalibrationPickMode] = useState(false);
  const [calibrationPoints, setCalibrationPoints] = useState<CalibrationPoint[]>([]);
  const [referencePx, setReferencePx] = useState<string>('');
  const [referenceLengthCm, setReferenceLengthCm] = useState<string>('');

  useEffect(() => {
    if (settings) {
      setConfidence(settings.confidence_threshold);
      setIou(settings.iou_threshold);
      setEnhance(settings.auto_enhance_default);
    }
  }, [settings]);

  useEffect(() => {
    if (!pendingDetectionFile) return;
    handleSelectFile(pendingDetectionFile);
    setPendingDetectionFile(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingDetectionFile]);

  // Support reopening a saved record directly from Detection History
  useEffect(() => {
    if (!selectedRecordId) return;
    let cancelled = false;
    const loadSaved = async () => {
      try {
        const rec = await api.getRecord(selectedRecordId);
        if (!cancelled && rec.media_type === 'image') {
          setResult(rec);
          setHighlightedId(null);
          setViewerClassFilter('ALL');
          setError(null);
        }
      } catch {
        // ignore if deleted or video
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

  const handleSelectFile = (file: File) => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(file);
    setPreviewUrl(URL.createObjectURL(file));
    setSelectedRecordId(null);
    setError(null);
    setResult(null);
    setHighlightedId(null);
    setViewerClassFilter('ALL');
  };

  const handleClear = (keepError = false) => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(null);
    setPreviewUrl(null);
    setResult(null);
    setSelectedRecordId(null);
    setHighlightedId(null);
    if (!keepError) setError(null);
  };

  const toggleClassFilter = (cls: string) => {
    setSelectedClasses((prev) => (prev.includes(cls) ? prev.filter((c) => c !== cls) : [...prev, cls]));
  };

  const handleDetect = async () => {
    if (!selectedFile) return;
    setRunning(true);
    setError(null);
    setHighlightedId(null);
    try {
      const form = new FormData();
      form.append('file', selectedFile);
      form.append('confidence', String(confidence));
      form.append('iou', String(iou));
      form.append('enhance', String(enhance));
      form.append('force_reanalyze', String(forceReanalyze));
      if (selectedClasses.length > 0) {
        form.append('classes_filter', selectedClasses.join(','));
      }
      const data = await api.detectImage(form);
      setResult(data);
      setViewerClassFilter('ALL');
      setDisplayMinConf(data.confidence_threshold);
      setStatusNotice(null);
      if (autoReadAloud) {
        speakAnnouncement(buildDetectionAnnouncement(data));
      }
      void refreshModelAndSettings();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Image inference failed.');
    } finally {
      setRunning(false);
    }
  };

  const handleDeleteCurrentResult = async () => {
    if (!result) return;
    try {
      await api.deleteRecord(result.id);
      setResult(null);
      setSelectedRecordId(null);
      setHighlightedId(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete record.');
    }
  };

  const handlePickCalibrationPoint = (pt: CalibrationPoint) => {
    setCalibrationPoints((prev) => {
      const next = prev.length >= 2 ? [pt] : [...prev, pt];
      if (next.length === 2) {
        const dx = next[1].x - next[0].x;
        const dy = next[1].y - next[0].y;
        const dist = Math.hypot(dx, dy);
        setReferencePx(dist.toFixed(1));
        setCalibrationPickMode(false);
      }
      return next;
    });
  };

  const cmPerPx = useMemo(() => {
    const px = Number(referencePx);
    const cm = Number(referenceLengthCm);
    if (Number.isFinite(px) && Number.isFinite(cm) && px > 0 && cm > 0) {
      return cm / px;
    }
    return null;
  }, [referencePx, referenceLengthCm]);

  const handleSaveDefaultConfidence = async () => {
    setSavingDefaultConf(true);
    setStatusNotice(null);
    setError(null);
    try {
      await api.updateSettings({ confidence_threshold: confidence });
      await refreshModelAndSettings();
      setStatusNotice(`Saved ${(confidence * 100).toFixed(0)}% as default confidence threshold.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save default confidence.');
    } finally {
      setSavingDefaultConf(false);
    }
  };

  const handleRerunAtThreshold = async () => {
    if (!selectedFile) return;
    setRunning(true);
    setError(null);
    try {
      const form = new FormData();
      form.append('file', selectedFile);
      form.append('confidence', String(confidence));
      form.append('iou', String(iou));
      form.append('enhance', String(enhance));
      form.append('force_reanalyze', 'true');
      if (selectedClasses.length > 0) {
        form.append('classes_filter', selectedClasses.join(','));
      }
      const data = await api.detectImage(form);
      setResult(data);
      setDisplayMinConf(data.confidence_threshold);
      setViewerClassFilter('ALL');
      if (autoReadAloud) {
        speakAnnouncement(buildDetectionAnnouncement(data));
      }
      void refreshModelAndSettings();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Re-inference failed.');
    } finally {
      setRunning(false);
    }
  };

  const visibleViewerItems = useMemo(() => {
    if (!result) return [];
    return result.items.filter((i) => {
      if (viewerClassFilter !== 'ALL' && i.class_name !== viewerClassFilter) return false;
      if (i.confidence < displayMinConf) return false;
      return true;
    });
  }, [result, viewerClassFilter, displayMinConf]);

  const qualitySummary = useMemo(() => {
    const highCut = settings?.conf_high_threshold ?? 0.75;
    const medCut = settings?.conf_medium_threshold ?? 0.45;
    let high = 0;
    let medium = 0;
    let low = 0;
    const buckets: Record<string, number> = {
      '0–25%': 0,
      '25–50%': 0,
      '50–75%': 0,
      '75–100%': 0,
    };
    for (const it of visibleViewerItems) {
      if (it.confidence >= highCut) high += 1;
      else if (it.confidence >= medCut) medium += 1;
      else low += 1;

      const pct = it.confidence * 100;
      if (pct < 25) buckets['0–25%'] += 1;
      else if (pct < 50) buckets['25–50%'] += 1;
      else if (pct < 75) buckets['50–75%'] += 1;
      else buckets['75–100%'] += 1;
    }
    return {
      highCut,
      medCut,
      high,
      medium,
      low,
      chartData: Object.entries(buckets).map(([band, count]) => ({ band, count })),
    };
  }, [visibleViewerItems, settings?.conf_high_threshold, settings?.conf_medium_threshold]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Image Detection"
        subtitle="Upload underwater photography (JPG, JPEG, PNG, WEBP) for real neural inference, interactive inspection, pixel geometry, and optional calibration."
        badge={modelStatus?.loaded ? `${modelStatus.device.toUpperCase()} Ready` : 'Unavailable'}
      />

      <ModelUnavailableBanner />
      {error && <ErrorBanner message={error} />}
      {statusNotice && <SuccessBanner message={statusNotice} />}

      {/* Upload + Inference Controls */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 glass-panel rounded-2xl p-5">
          <Dropzone
            accept=".jpg,.jpeg,.png,.webp"
            mediaKind="image"
            maxSizeMb={settings?.max_upload_mb ?? 100}
            selectedFile={selectedFile}
            previewUrl={previewUrl}
            onFileSelected={handleSelectFile}
            onClear={handleClear}
            onValidationError={(msg) => setError(msg)}
          />
        </div>

        <div className="glass-panel rounded-2xl p-5 space-y-4 flex flex-col justify-between">
          <div className="space-y-4">
            <h2 className="text-base font-semibold text-[#EAF6FF]">Inference Controls</h2>

            <div className="space-y-2">
              <div className="flex justify-between items-center text-xs">
                <span className="text-[#9DB7C9]">Confidence Threshold</span>
                <div className="flex items-center gap-1.5">
                  <input
                    type="number"
                    aria-label="Confidence Threshold Numeric"
                    min={0.05}
                    max={0.95}
                    step={0.05}
                    value={confidence}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      if (Number.isFinite(val)) setConfidence(Math.max(0.05, Math.min(0.95, val)));
                    }}
                    className="w-16 rounded-lg bg-[#061522] border border-[#075985] px-2 py-0.5 text-right font-mono text-[#00D5FF] text-xs"
                  />
                  <span className="font-mono text-[#9DB7C9] text-[11px]">({(confidence * 100).toFixed(0)}%)</span>
                </div>
              </div>
              <input
                type="range"
                aria-label="Confidence Threshold Slider"
                min={0.05}
                max={0.95}
                step={0.05}
                value={confidence}
                onChange={(e) => setConfidence(Number(e.target.value))}
                className="w-full accent-[#00D5FF]"
              />
              <div className="flex flex-wrap items-center gap-1.5">
                {[
                  { label: 'Sensitive (0.15)', val: 0.15 },
                  { label: 'Balanced (0.25)', val: 0.25 },
                  { label: 'Standard (0.45)', val: 0.45 },
                  { label: 'Strict (0.65)', val: 0.65 },
                ].map((preset) => (
                  <button
                    key={preset.label}
                    type="button"
                    onClick={() => setConfidence(preset.val)}
                    className={`px-2 py-0.5 rounded text-[10px] border cursor-pointer ${
                      Math.abs(confidence - preset.val) < 0.005
                        ? 'bg-[#00D5FF] text-[#061522] border-[#00D5FF] font-semibold'
                        : 'bg-[#061522] text-[#9DB7C9] border-[#075985]/60'
                    }`}
                  >
                    {preset.label}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => setConfidence(settings?.confidence_threshold ?? 0.25)}
                  className="px-2 py-0.5 rounded text-[10px] border border-[#075985] text-[#9DB7C9] hover:text-[#EAF6FF] inline-flex items-center gap-1 cursor-pointer"
                >
                  <RotateCcw className="w-2.5 h-2.5" />
                  Reset
                </button>
                <button
                  type="button"
                  disabled={savingDefaultConf}
                  onClick={() => void handleSaveDefaultConfidence()}
                  className="px-2 py-0.5 rounded text-[10px] border border-[#00E0B8]/50 text-[#00E0B8] hover:bg-[#00E0B8]/15 inline-flex items-center gap-1 cursor-pointer"
                >
                  <Save className="w-2.5 h-2.5" />
                  Save Default
                </button>
              </div>
              <p className="text-[10px] text-[#9DB7C9]">
                Passed directly to YOLO inference &amp; NMS on Analyze Image (use Display Filter below to tighten results without rerunning inference).
              </p>
            </div>

            <div>
              <div className="flex justify-between text-xs mb-1">
                <span className="text-[#9DB7C9]">NMS IoU Threshold</span>
                <span className="font-mono text-[#00E0B8]">{iou.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min={0.1}
                max={0.95}
                step={0.05}
                value={iou}
                onChange={(e) => setIou(Number(e.target.value))}
                className="w-full accent-[#00E0B8]"
              />
            </div>

            {modelStatus?.supported_classes && modelStatus.supported_classes.length > 0 && (
              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-[#9DB7C9] inline-flex items-center gap-1">
                    <Filter className="w-3 h-3" /> Optional Class Filter
                  </span>
                  {selectedClasses.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setSelectedClasses([])}
                      className="text-[11px] text-[#00D5FF] hover:underline cursor-pointer"
                    >
                      All ({modelStatus.supported_classes.length + (modelStatus.recognized_valuable_classes?.length ?? 0)})
                    </button>
                  )}
                </div>
                <div className="flex flex-wrap gap-1 max-h-24 overflow-y-auto">
                  {modelStatus.supported_classes.map((cls) => {
                    const active = selectedClasses.includes(cls);
                    return (
                      <button
                        key={cls}
                        type="button"
                        onClick={() => toggleClassFilter(cls)}
                        className={`px-2 py-0.5 rounded-md text-[11px] border transition-colors cursor-pointer ${
                          active
                            ? 'bg-[#00D5FF] text-[#061522] border-[#00D5FF] font-semibold'
                            : 'bg-[#061522]/70 text-[#9DB7C9] border-[#075985]/60 hover:text-[#EAF6FF]'
                        }`}
                      >
                        {cls}
                      </button>
                    );
                  })}
                </div>
                {modelStatus.recognized_valuable_classes && modelStatus.recognized_valuable_classes.length > 0 && (
                  <div className="space-y-1 pt-1 border-t border-[#075985]/35">
                    <div className="text-[10px] text-[#FFD22D] font-medium">
                      Valuable &amp; Specific Waste Names (CLIP Semantic Classifier):
                    </div>
                    <div className="flex flex-wrap gap-1 max-h-20 overflow-y-auto">
                      {[...modelStatus.recognized_valuable_classes, ...(modelStatus.recognized_waste_classes ?? []).filter((w) => w !== 'trash')].map((cls) => {
                        const active = selectedClasses.includes(cls);
                        const isValuable = modelStatus.recognized_valuable_classes?.includes(cls);
                        return (
                          <button
                            key={cls}
                            type="button"
                            onClick={() => toggleClassFilter(cls)}
                            className={`px-2 py-0.5 rounded-md text-[10px] border transition-colors cursor-pointer ${
                              active
                                ? 'bg-[#FFD22D] text-[#061522] border-[#FFD22D] font-semibold'
                                : isValuable
                                  ? 'bg-[#FFD22D]/10 text-[#FDE68A] border-[#FFD22D]/35 hover:border-[#FFD22D]'
                                  : 'bg-[#FF5C68]/10 text-[#FFD1D6] border-[#FF5C68]/30 hover:border-[#FF5C68]'
                            }`}
                          >
                            {cls}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            )}

            <label className="flex items-center gap-2.5 text-xs text-[#EAF6FF] cursor-pointer">
              <input
                type="checkbox"
                checked={enhance}
                onChange={(e) => setEnhance(e.target.checked)}
                className="accent-[#00D5FF] rounded"
              />
              <Sparkles className="w-3.5 h-3.5 text-[#00E0B8]" />
              Apply underwater color restoration before inference
            </label>

            <label className="flex items-center gap-2.5 text-xs text-[#9DB7C9] cursor-pointer">
              <input
                type="checkbox"
                checked={forceReanalyze}
                onChange={(e) => setForceReanalyze(e.target.checked)}
                className="accent-[#00D5FF] rounded"
              />
              Force new record even if identical image was already analyzed
            </label>
          </div>

          <button
            onClick={() => void handleDetect()}
            disabled={!selectedFile || running || !modelStatus?.loaded}
            className="w-full py-3 rounded-xl bg-[#00D5FF] hover:bg-[#00E0B8] text-[#061522] font-semibold text-sm transition-colors flex items-center justify-center gap-2 disabled:opacity-50 cursor-pointer"
          >
            {running ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            {running ? 'Analyzing Image...' : 'Analyze Image'}
          </button>
        </div>
      </div>

      {/* Results Section */}
      {result && (
        <div className="space-y-6">
          {result.items.some((it) => it.category === 'Valuable / Recoverable Object') && (
            <div className="rounded-2xl border border-[#FFD22D]/50 bg-[#FFD22D]/12 p-3.5 text-xs text-[#FEF3C7] flex items-start gap-2.5">
              <Award className="w-4 h-4 text-[#FFD22D] shrink-0 mt-0.5" />
              <div>
                <strong>Valuable / Recoverable Object(s) Identified:</strong>{' '}
                {result.items
                  .filter((it) => it.category === 'Valuable / Recoverable Object')
                  .map((it) => `${it.class_name} (${(it.confidence * 100).toFixed(1)}%)`)
                  .join(', ')}
                {' — separated from plastic/waste debris.'}
              </div>
            </div>
          )}

          <HazardAlertBanner
            items={result.items}
            onOpenAwareness={() => setActivePage('aqua-awareness')}
          />

          <SuccessBanner
            message={`${result.scene_summary}${
              result.duplicate_of_existing ? ' (Reused matching saved analysis to prevent duplicate database records.)' : ''
            }`}
          />

          {/* Model + Run Telemetry */}
          <div className="glass-panel rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex flex-wrap items-center gap-4 text-[#9DB7C9]">
              <span className="inline-flex items-center gap-1.5 text-[#EAF6FF] font-medium">
                <Cpu className="w-4 h-4 text-[#00D5FF]" />
                {result.model_name} ({result.model_version})
              </span>
              <span>Device: <strong className="text-[#00E0B8] uppercase">{result.device}</strong></span>
              <span>Runtime: <strong className="text-[#EAF6FF]">{result.processing_time_ms.toFixed(1)} ms</strong></span>
              <span>Timestamp: <strong className="text-[#EAF6FF]">{new Date(result.upload_timestamp).toLocaleString()}</strong></span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {result.processed_url && (
                <a
                  href={resolveMediaUrl(result.processed_url)}
                  download={`annotated_${result.media_filename}`}
                  className="px-3 py-1.5 rounded-lg bg-[#00D5FF] text-[#061522] font-semibold text-xs inline-flex items-center gap-1.5"
                >
                  <Download className="w-3.5 h-3.5" />
                  Annotated Image
                </a>
              )}
              <a
                href={api.exportCsvUrl(result.id)}
                className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-[#EAF6FF] text-xs inline-flex items-center gap-1.5 hover:border-[#00D5FF]"
              >
                <FileSpreadsheet className="w-3.5 h-3.5 text-[#00E0B8]" />
                CSV
              </a>
              <a
                href={api.exportJsonUrl(result.id)}
                className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-[#EAF6FF] text-xs inline-flex items-center gap-1.5 hover:border-[#00D5FF]"
              >
                <FileJson className="w-3.5 h-3.5 text-[#00D5FF]" />
                JSON
              </a>
              {speechSupported && (
                <button
                  type="button"
                  onClick={() => {
                    if (isSpeaking) stopAnnouncement();
                    else speakAnnouncement(buildDetectionAnnouncement(result));
                  }}
                  className="px-3 py-1.5 rounded-lg bg-[#00E0B8]/15 border border-[#00E0B8]/40 hover:bg-[#00E0B8]/25 text-[#00E0B8] text-xs inline-flex items-center gap-1.5 cursor-pointer"
                >
                  <Volume2 className="w-3.5 h-3.5" />
                  {isSpeaking ? 'Stop Audio' : 'Read Aloud'}
                </button>
              )}
              <button
                type="button"
                onClick={() => void handleDeleteCurrentResult()}
                className="px-3 py-1.5 rounded-lg bg-[#FF5C68]/15 border border-[#FF5C68]/40 text-[#FF5C68] text-xs inline-flex items-center gap-1 cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Delete
              </button>
            </div>
          </div>

          {/* Object Counts & Category Breakdown */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Total Instances</div>
              <div className="text-2xl font-bold text-[#EAF6FF] mt-1">{result.total_detections}</div>
            </div>
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Unique Detected Classes</div>
              <div className="text-2xl font-bold text-[#00D5FF] mt-1">{result.unique_classes_count}</div>
            </div>
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Average Confidence</div>
              <div className="text-2xl font-bold text-[#00E0B8] mt-1">
                {result.total_detections > 0 ? `${(result.avg_confidence * 100).toFixed(1)}%` : '0.0%'}
              </div>
            </div>
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Image Dimensions</div>
              <div className="text-2xl font-bold text-[#EAF6FF] mt-1">
                {result.width_px} × {result.height_px} px
              </div>
            </div>
          </div>

          {(Object.keys(result.class_counts).length > 0 || Object.keys(result.category_counts).length > 0) && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="glass-panel rounded-2xl p-4 space-y-2">
                <div className="text-xs font-semibold uppercase tracking-wider text-[#9DB7C9]">Counts Per Class</div>
                <div className="flex flex-wrap gap-2">
                  {Object.entries(result.class_counts).map(([cls, count]) => (
                    <button
                      key={cls}
                      type="button"
                      onClick={() => setViewerClassFilter((cur) => (cur === cls ? 'ALL' : cls))}
                      className={`px-3 py-1 rounded-full text-xs border cursor-pointer transition-colors ${
                        viewerClassFilter === cls
                          ? 'bg-[#00D5FF] text-[#061522] border-[#00D5FF] font-semibold'
                          : 'bg-[#00D5FF]/15 border-[#00D5FF]/35 text-[#EAF6FF]'
                      }`}
                    >
                      {cls}: <strong>{count}</strong>
                    </button>
                  ))}
                </div>
              </div>
              <div className="glass-panel rounded-2xl p-4 space-y-2">
                <div className="text-xs font-semibold uppercase tracking-wider text-[#9DB7C9]">Counts Per Category</div>
                <div className="flex flex-wrap gap-2">
                  {Object.entries(result.category_counts).map(([cat, count]) => (
                    <span
                      key={cat}
                      className="px-3 py-1 rounded-full bg-[#00E0B8]/15 border border-[#00E0B8]/35 text-xs text-[#EAF6FF]"
                    >
                      {cat}: <strong className="text-[#00E0B8]">{count}</strong>
                    </span>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* Interactive Detection Viewer */}
          <div className="glass-panel rounded-2xl p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-[#EAF6FF]">Interactive Detection Viewer</h2>
              {viewerClassFilter !== 'ALL' && (
                <button
                  type="button"
                  onClick={() => setViewerClassFilter('ALL')}
                  className="text-xs text-[#00D5FF] hover:underline cursor-pointer"
                >
                  Showing &quot;{viewerClassFilter}&quot; only · Reset filter
                </button>
              )}
            </div>

            <DetectionViewer
              originalUrl={resolveMediaUrl(result.original_url)}
              processedUrl={result.processed_url ? resolveMediaUrl(result.processed_url) : null}
              widthPx={result.width_px ?? 1}
              heightPx={result.height_px ?? 1}
              items={visibleViewerItems}
              highlightedId={highlightedId}
              onSelectDetection={setHighlightedId}
              cmPerPx={cmPerPx}
              calibrationPickMode={calibrationPickMode}
              calibrationPoints={calibrationPoints}
              onPickCalibrationPoint={handlePickCalibrationPoint}
            />
          </div>

          <SceneUnderstandingCard record={result} />

          {/* Optional Reference Scale Calibration Tool */}
          <div className="glass-panel rounded-2xl p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <Ruler className="w-5 h-5 text-[#FFB547]" />
                <div>
                  <h2 className="text-base font-semibold text-[#EAF6FF]">Optional Physical Calibration</h2>
                  <p className="text-xs text-[#9DB7C9]">
                    {cmPerPx
                      ? `Calibrated scale active: ${(cmPerPx * 10).toFixed(3)} mm/px (${cmPerPx.toFixed(4)} cm/px).`
                      : 'Real-world size unavailable — image calibration required.'}
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setCalibrationPoints([]);
                    setCalibrationPickMode((m) => !m);
                  }}
                  className={`px-3 py-1.5 rounded-lg text-xs border inline-flex items-center gap-1.5 cursor-pointer ${
                    calibrationPickMode
                      ? 'bg-[#FFB547] text-[#061522] border-[#FFB547] font-semibold'
                      : 'bg-[#082A40] text-[#EAF6FF] border-[#075985]'
                  }`}
                >
                  <Crosshair className="w-3.5 h-3.5" />
                  {calibrationPickMode ? 'Cancel Pick' : 'Pick 2 Points on Image'}
                </button>
                {cmPerPx && (
                  <button
                    type="button"
                    onClick={() => {
                      setCalibrationPoints([]);
                      setReferencePx('');
                      setReferenceLengthCm('');
                    }}
                    className="px-3 py-1.5 rounded-lg text-xs border border-[#FF5C68]/40 text-[#FF5C68] cursor-pointer"
                  >
                    Clear Calibration
                  </button>
                )}
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs text-[#9DB7C9] mb-1">Known Reference Span (pixels)</label>
                <input
                  type="number"
                  min={1}
                  step="0.1"
                  placeholder="e.g. 240 (or pick 2 points)"
                  value={referencePx}
                  onChange={(e) => setReferencePx(e.target.value)}
                  className="w-full rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-xs text-[#EAF6FF]"
                />
              </div>
              <div>
                <label className="block text-xs text-[#9DB7C9] mb-1">Actual Reference Length (cm)</label>
                <input
                  type="number"
                  min={0.1}
                  step="0.1"
                  placeholder="e.g. 30 (known laser/scale bar)"
                  value={referenceLengthCm}
                  onChange={(e) => setReferenceLengthCm(e.target.value)}
                  className="w-full rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-xs text-[#EAF6FF]"
                />
              </div>
            </div>
            <p className="text-[11px] text-[#9DB7C9]">
              Calibration assumption: linear scale applies only to planar targets at the exact same camera-to-subject depth as the reference object; perspective foreshortening and lens refraction are not corrected.
            </p>
          </div>

          {/* Detection Quality, Confidence Bands & Measured Image Quality */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="glass-panel rounded-2xl p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-[#EAF6FF]">Detection Quality &amp; Live Display Filter</h2>
                <span className="text-xs font-mono text-[#00D5FF]">
                  Inference Floor: {(result.confidence_threshold * 100).toFixed(0)}%
                </span>
              </div>

              <div className="grid grid-cols-3 gap-3 text-xs">
                <div className="glass-subtle rounded-xl p-3 border border-[#35D07F]/30">
                  <div className="text-[#9DB7C9]">High (&ge;{(qualitySummary.highCut * 100).toFixed(0)}%)</div>
                  <div className="text-xl font-bold text-[#35D07F] mt-0.5">{qualitySummary.high}</div>
                </div>
                <div className="glass-subtle rounded-xl p-3 border border-[#FFB547]/30">
                  <div className="text-[#9DB7C9]">
                    Medium ({(qualitySummary.medCut * 100).toFixed(0)}–{(qualitySummary.highCut * 100).toFixed(0)}%)
                  </div>
                  <div className="text-xl font-bold text-[#FFB547] mt-0.5">{qualitySummary.medium}</div>
                </div>
                <div className="glass-subtle rounded-xl p-3 border border-[#FF5C68]/30">
                  <div className="text-[#9DB7C9]">Low (&lt;{(qualitySummary.medCut * 100).toFixed(0)}%)</div>
                  <div className="text-xl font-bold text-[#FF5C68] mt-0.5">{qualitySummary.low}</div>
                </div>
              </div>

              <div className="space-y-1.5 glass-subtle rounded-xl p-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="text-[#EAF6FF] font-medium">Post-Inference Display Filter</span>
                  <span className="font-mono text-[#00E0B8]">
                    &ge;{(displayMinConf * 100).toFixed(0)}% ({visibleViewerItems.length} / {result.items.length} shown)
                  </span>
                </div>
                <input
                  type="range"
                  aria-label="Post-Inference Display Confidence Filter"
                  min={0}
                  max={0.95}
                  step={0.05}
                  value={displayMinConf}
                  onChange={(e) => setDisplayMinConf(Number(e.target.value))}
                  className="w-full accent-[#00E0B8]"
                />
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#9DB7C9]">
                  <span>Filters currently returned detections client-side without rerunning YOLO.</span>
                  {selectedFile && (
                    <button
                      type="button"
                      disabled={running}
                      onClick={() => void handleRerunAtThreshold()}
                      className="px-2.5 py-1 rounded-lg bg-[#00D5FF]/15 border border-[#00D5FF]/40 text-[#00D5FF] font-medium cursor-pointer"
                    >
                      Re-run Inference at {(confidence * 100).toFixed(0)}%
                    </button>
                  )}
                </div>
              </div>

              <div className="h-36">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={qualitySummary.chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#075985" strokeOpacity={0.35} />
                    <XAxis dataKey="band" stroke="#9DB7C9" fontSize={11} />
                    <YAxis stroke="#9DB7C9" fontSize={11} allowDecimals={false} />
                    <Tooltip contentStyle={{ backgroundColor: '#061522', borderColor: '#075985', color: '#EAF6FF' }} />
                    <Bar dataKey="count" name="Objects" fill="#00E0B8" radius={[5, 5, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <p className="text-[11px] text-[#9DB7C9]">
                Confidence reflects model score calibration, not a guarantee of correctness—turbidity, lighting attenuation, and occlusion can produce confident false positives.
              </p>
            </div>

            {result.scene_metrics && (
              <div className="glass-panel rounded-2xl p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-base font-semibold text-[#EAF6FF]">Measured Image Quality Diagnostics</h2>
                  <span className="text-xs text-[#00D5FF]">{result.scene_metrics.water_color_cast}</span>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                  <div className="glass-subtle rounded-xl p-3">
                    <div className="text-[#9DB7C9]">Resolution</div>
                    <div className="font-semibold text-[#EAF6FF] mt-0.5">
                      {result.scene_metrics.width_px} × {result.scene_metrics.height_px} px
                    </div>
                  </div>
                  <div className="glass-subtle rounded-xl p-3">
                    <div className="text-[#9DB7C9]">Brightness Mean</div>
                    <div className="font-semibold text-[#EAF6FF] mt-0.5">
                      {result.scene_metrics.brightness_mean.toFixed(1)} / 255
                    </div>
                  </div>
                  <div className="glass-subtle rounded-xl p-3">
                    <div className="text-[#9DB7C9]">RMS Contrast</div>
                    <div className="font-semibold text-[#EAF6FF] mt-0.5">
                      {result.scene_metrics.contrast_rms.toFixed(1)}
                    </div>
                  </div>
                  <div className="glass-subtle rounded-xl p-3">
                    <div className="text-[#9DB7C9]">Sharpness (Laplacian)</div>
                    <div className="font-semibold text-[#00D5FF] mt-0.5">
                      {result.scene_metrics.sharpness_laplacian.toFixed(1)}
                    </div>
                  </div>
                  <div className="glass-subtle rounded-xl p-3">
                    <div className="text-[#9DB7C9]">Blur Estimate</div>
                    <div className="font-semibold text-[#FFB547] mt-0.5">
                      {(result.scene_metrics.blur_score ?? 0).toFixed(1)} / 100
                    </div>
                  </div>
                  <div className="glass-subtle rounded-xl p-3">
                    <div className="text-[#9DB7C9]">RGB Channel Means</div>
                    <div className="font-mono text-[11px] text-[#EAF6FF] mt-0.5">
                      {result.scene_metrics.color_stats
                        ? `${result.scene_metrics.color_stats.mean_r ?? 0}/${result.scene_metrics.color_stats.mean_g ?? 0}/${result.scene_metrics.color_stats.mean_b ?? 0}`
                        : `Red atten ${(result.scene_metrics.red_channel_attenuation * 100).toFixed(0)}%`}
                    </div>
                  </div>
                </div>

                {result.scene_metrics.quality_warnings && result.scene_metrics.quality_warnings.length > 0 ? (
                  <div className="rounded-xl bg-[#FFB547]/10 border border-[#FFB547]/40 p-3 space-y-1.5">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-[#FFB547]">
                      <AlertTriangle className="w-4 h-4" />
                      Image Quality Warnings
                    </div>
                    <ul className="list-disc pl-5 text-xs text-[#FDE68A] space-y-0.5">
                      {result.scene_metrics.quality_warnings.map((w) => (
                        <li key={w}>{w}</li>
                      ))}
                    </ul>
                  </div>
                ) : (
                  <div className="rounded-xl bg-[#35D07F]/10 border border-[#35D07F]/35 p-3 flex items-center gap-2 text-xs text-[#35D07F]">
                    <CheckCircle2 className="w-4 h-4 shrink-0" />
                    No low-resolution, excessive blur, low-brightness, or low-contrast warnings triggered.
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Interactive Detection Inventory Table */}
          <div className="glass-panel rounded-2xl p-5 space-y-3">
            <h2 className="text-base font-semibold text-[#EAF6FF]">
              Detection Inventory ({visibleViewerItems.length} of {result.items.length} instances shown)
            </h2>
            <DetectionTable
              items={visibleViewerItems}
              highlightedId={highlightedId}
              onRowClick={(id) => setHighlightedId((cur) => (cur === id ? null : id))}
              cmPerPx={cmPerPx}
              exportCsvHref={api.exportCsvUrl(result.id)}
            />
          </div>
        </div>
      )}
    </div>
  );
};
