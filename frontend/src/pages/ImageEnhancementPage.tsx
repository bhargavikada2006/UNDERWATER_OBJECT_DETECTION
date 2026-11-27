import React, { useEffect, useRef, useState } from 'react';
import {
  ArrowRight,
  Cpu,
  Download,
  Loader2,
  Maximize2,
  Minimize2,
  RotateCcw,
  Save,
  Sparkles,
  Undo2,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { api, resolveMediaUrl } from '../services/api';
import type { EnhancementCompareDetectResponse, EnhancementResponse } from '../types/api';
import { useApp } from '../context/AppContext';
import { PageHeader } from '../components/layout/PageHeader';
import { Dropzone } from '../components/common/Dropzone';
import { BeforeAfterSlider } from '../components/common/BeforeAfterSlider';
import { ErrorBanner, SuccessBanner } from '../components/common/StatusStates';

interface EnhancementParams {
  presetName: string;
  whiteBalance: boolean;
  redComp: number;
  claheClip: number;
  hazeRemoval: number;
  brightness: number;
  contrast: number;
  saturation: number;
  gamma: number;
  denoise: number;
  sharpen: number;
  intensity: number;
}

const DEFAULT_PARAMS: EnhancementParams = {
  presetName: 'Natural',
  whiteBalance: true,
  redComp: 0.25,
  claheClip: 1.6,
  hazeRemoval: 0.1,
  brightness: 0,
  contrast: 1.0,
  saturation: 1.05,
  gamma: 1.0,
  denoise: 0.0,
  sharpen: 0.15,
  intensity: 0.85,
};

const PRESETS: Record<string, EnhancementParams> = {
  Natural: DEFAULT_PARAMS,
  'Low Visibility': {
    presetName: 'Low Visibility',
    whiteBalance: true,
    redComp: 0.45,
    claheClip: 2.8,
    hazeRemoval: 0.45,
    brightness: 12,
    contrast: 1.15,
    saturation: 1.1,
    gamma: 0.85,
    denoise: 0.25,
    sharpen: 0.25,
    intensity: 1.0,
  },
  'Color Recovery': {
    presetName: 'Color Recovery',
    whiteBalance: true,
    redComp: 0.65,
    claheClip: 2.0,
    hazeRemoval: 0.2,
    brightness: 4,
    contrast: 1.05,
    saturation: 1.25,
    gamma: 0.95,
    denoise: 0.1,
    sharpen: 0.2,
    intensity: 1.0,
  },
  'Contrast Boost': {
    presetName: 'Contrast Boost',
    whiteBalance: true,
    redComp: 0.3,
    claheClip: 3.4,
    hazeRemoval: 0.3,
    brightness: 0,
    contrast: 1.25,
    saturation: 1.1,
    gamma: 0.95,
    denoise: 0.0,
    sharpen: 0.35,
    intensity: 1.0,
  },
  'Noise Reduction': {
    presetName: 'Noise Reduction',
    whiteBalance: true,
    redComp: 0.25,
    claheClip: 1.4,
    hazeRemoval: 0.1,
    brightness: 0,
    contrast: 1.0,
    saturation: 1.0,
    gamma: 1.0,
    denoise: 0.65,
    sharpen: 0.05,
    intensity: 1.0,
  },
};

export const ImageEnhancementPage: React.FC = () => {
  const {
    modelStatus,
    setActivePage,
    setPendingDetectionFile,
    autoReadAloud,
    speakAnnouncement,
  } = useApp();
  const viewerRef = useRef<HTMLDivElement | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [params, setParams] = useState<EnhancementParams>(DEFAULT_PARAMS);
  const [undoStack, setUndoStack] = useState<EnhancementParams[]>([]);

  const [viewMode, setViewMode] = useState<'slider' | 'side-by-side' | 'original' | 'enhanced'>('slider');
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState<{ sx: number; sy: number; ox: number; oy: number } | null>(null);
  const [fullscreen, setFullscreen] = useState(false);

  const [running, setRunning] = useState(false);
  const [saving, setSaving] = useState(false);
  const [comparing, setComparing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [result, setResult] = useState<EnhancementResponse | null>(null);
  const [cmpDetect, setCmpDetect] = useState<EnhancementCompareDetectResponse | null>(null);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const updateParam = <K extends keyof EnhancementParams>(key: K, value: EnhancementParams[K]) => {
    setUndoStack((prev) => [...prev.slice(-14), params]);
    setParams((prev) => ({
      ...prev,
      [key]: value,
      presetName: key === 'presetName' ? String(value) : 'Custom',
    }));
  };

  const applyPreset = (name: string) => {
    const preset = PRESETS[name];
    if (!preset) return;
    setUndoStack((prev) => [...prev.slice(-14), params]);
    setParams(preset);
  };

  const handleUndo = () => {
    setUndoStack((prev) => {
      if (prev.length === 0) return prev;
      const last = prev[prev.length - 1];
      setParams(last);
      return prev.slice(0, -1);
    });
  };

  const handleReset = () => {
    setUndoStack((prev) => [...prev.slice(-14), params]);
    setParams(DEFAULT_PARAMS);
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const executeEnhance = async (saveRecord: boolean) => {
    if (!file && !result?.original_rel_path) return;
    if (saveRecord) setSaving(true);
    else setRunning(true);
    setError(null);
    setSaveMessage(null);
    try {
      const form = new FormData();
      if (result?.original_rel_path) {
        form.append('original_rel_path', result.original_rel_path);
      } else if (file) {
        form.append('file', file);
      }
      form.append('preset_name', params.presetName);
      form.append('white_balance', String(params.whiteBalance));
      form.append('red_compensation', String(params.redComp));
      form.append('clahe_clip', String(params.claheClip));
      form.append('haze_removal', String(params.hazeRemoval));
      form.append('brightness', String(params.brightness));
      form.append('contrast', String(params.contrast));
      form.append('saturation', String(params.saturation));
      form.append('gamma', String(params.gamma));
      form.append('denoise_strength', String(params.denoise));
      form.append('sharpen_amount', String(params.sharpen));
      form.append('intensity', String(params.intensity));
      form.append('save_record', String(saveRecord));

      const res = await api.enhanceImage(form);
      setResult(res);
      setCmpDetect(null);
      if (saveRecord && res.saved) {
        setSaveMessage(`Enhanced configuration saved (${res.preset_name}) while preserving the untouched original.`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Enhancement failed.');
    } finally {
      setRunning(false);
      setSaving(false);
    }
  };

  const handleCompareDetections = async () => {
    if (!result?.original_rel_path || !result?.enhanced_rel_path) return;
    setComparing(true);
    setError(null);
    try {
      const form = new FormData();
      form.append('original_rel_path', result.original_rel_path);
      form.append('enhanced_rel_path', result.enhanced_rel_path);
      const cmp = await api.compareEnhanceDetections(form);
      setCmpDetect(cmp);
      if (autoReadAloud) {
        speakAnnouncement(
          `Enhancement comparison complete. Original image detected ${cmp.original.total_detections} objects; enhanced image detected ${cmp.enhanced.total_detections} objects.`,
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to run detection comparison.');
    } finally {
      setComparing(false);
    }
  };

  const handleSendToDetector = async () => {
    if (!result?.enhanced_url) return;
    try {
      const resp = await fetch(resolveMediaUrl(result.enhanced_url));
      const blob = await resp.blob();
      const baseName = result.filename.replace(/\.[^/.]+$/, '');
      const enhancedFile = new File([blob], `${baseName}_enhanced.png`, { type: 'image/png' });
      setPendingDetectionFile(enhancedFile);
      setActivePage('image-detection');
    } catch {
      setError('Unable to load enhanced image into the detector.');
    }
  };

  const toggleFullscreen = async () => {
    if (!viewerRef.current) return;
    if (!document.fullscreenElement) {
      await viewerRef.current.requestFullscreen?.();
      setFullscreen(true);
    } else {
      await document.exitFullscreen?.();
      setFullscreen(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Image Enhancement Studio"
        subtitle="Real OpenCV underwater optical restoration with presets, full parameter sliders, quality metrics, and direct detection comparison."
      />

      {error && <ErrorBanner message={error} />}
      {saveMessage && <SuccessBanner message={saveMessage} />}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 glass-panel rounded-2xl p-5 space-y-4">
          <Dropzone
            accept=".jpg,.jpeg,.png,.webp"
            mediaKind="image"
            maxSizeMb={100}
            selectedFile={file}
            previewUrl={previewUrl}
            onFileSelected={(f) => {
              if (previewUrl) URL.revokeObjectURL(previewUrl);
              setFile(f);
              setPreviewUrl(URL.createObjectURL(f));
              setResult(null);
              setCmpDetect(null);
              setSaveMessage(null);
              setError(null);
            }}
            onClear={(keepError = false) => {
              if (previewUrl) URL.revokeObjectURL(previewUrl);
              setFile(null);
              setPreviewUrl(null);
              setResult(null);
              setCmpDetect(null);
              setSaveMessage(null);
              if (!keepError) setError(null);
            }}
            onValidationError={setError}
          />

          {/* Presets Bar */}
          <div className="space-y-2">
            <div className="text-xs font-semibold uppercase tracking-wider text-[#9DB7C9]">Enhancement Presets</div>
            <div className="flex flex-wrap gap-2">
              {[...Object.keys(PRESETS), 'Custom'].map((preset) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => (preset !== 'Custom' ? applyPreset(preset) : undefined)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-medium border transition-colors cursor-pointer ${
                    params.presetName === preset
                      ? 'bg-[#00D5FF] text-[#061522] border-[#00D5FF]'
                      : 'bg-[#082A40]/70 text-[#EAF6FF] border-[#075985]/60 hover:border-[#00D5FF]'
                  }`}
                >
                  {preset}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Controls Sidebar */}
        <div className="glass-panel rounded-2xl p-5 space-y-3.5">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-[#EAF6FF]">Adjustment Controls</h2>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={handleUndo}
                disabled={undoStack.length === 0}
                className="px-2 py-1 rounded-lg border border-[#075985] text-xs text-[#9DB7C9] hover:text-[#EAF6FF] disabled:opacity-40 inline-flex items-center gap-1 cursor-pointer"
                title="Undo last adjustment"
              >
                <Undo2 className="w-3.5 h-3.5" /> Undo
              </button>
              <button
                type="button"
                onClick={handleReset}
                className="px-2 py-1 rounded-lg border border-[#075985] text-xs text-[#9DB7C9] hover:text-[#EAF6FF] inline-flex items-center gap-1 cursor-pointer"
              >
                <RotateCcw className="w-3.5 h-3.5" /> Reset
              </button>
            </div>
          </div>

          <label className="flex items-center gap-2 text-xs text-[#EAF6FF] cursor-pointer">
            <input
              type="checkbox"
              checked={params.whiteBalance}
              onChange={(e) => updateParam('whiteBalance', e.target.checked)}
              className="accent-[#00D5FF]"
            />
            Gray-world white balance
          </label>

          {[
            { label: 'Brightness', key: 'brightness' as const, min: -50, max: 50, step: 2, fmt: (v: number) => `${v > 0 ? '+' : ''}${v}` },
            { label: 'Contrast', key: 'contrast' as const, min: 0.5, max: 2.0, step: 0.05, fmt: (v: number) => `${v.toFixed(2)}×` },
            { label: 'Saturation', key: 'saturation' as const, min: 0.3, max: 2.0, step: 0.05, fmt: (v: number) => `${v.toFixed(2)}×` },
            { label: 'Gamma', key: 'gamma' as const, min: 0.5, max: 2.2, step: 0.05, fmt: (v: number) => v.toFixed(2) },
            { label: 'Enhancement Intensity', key: 'intensity' as const, min: 0, max: 1, step: 0.05, fmt: (v: number) => `${Math.round(v * 100)}%` },
            { label: 'Red-Channel Recovery', key: 'redComp' as const, min: 0, max: 1, step: 0.05, fmt: (v: number) => v.toFixed(2) },
            { label: 'CLAHE Local Contrast', key: 'claheClip' as const, min: 0, max: 5, step: 0.2, fmt: (v: number) => v.toFixed(1) },
            { label: 'Underwater Haze Removal', key: 'hazeRemoval' as const, min: 0, max: 1, step: 0.05, fmt: (v: number) => v.toFixed(2) },
            { label: 'Denoising Intensity', key: 'denoise' as const, min: 0, max: 1, step: 0.05, fmt: (v: number) => v.toFixed(2) },
            { label: 'Sharpening Intensity', key: 'sharpen' as const, min: 0, max: 0.8, step: 0.05, fmt: (v: number) => v.toFixed(2) },
          ].map((ctl) => (
            <div key={ctl.key}>
              <div className="flex justify-between text-[11px] mb-0.5">
                <span className="text-[#9DB7C9]">{ctl.label}</span>
                <span className="font-mono text-[#00D5FF]">{ctl.fmt(params[ctl.key])}</span>
              </div>
              <input
                type="range"
                min={ctl.min}
                max={ctl.max}
                step={ctl.step}
                value={params[ctl.key]}
                onChange={(e) => updateParam(ctl.key, Number(e.target.value))}
                className="w-full accent-[#00D5FF]"
              />
            </div>
          ))}

          <div className="grid grid-cols-2 gap-2 pt-2">
            <button
              type="button"
              onClick={() => void executeEnhance(false)}
              disabled={(!file && !result?.original_rel_path) || running}
              className="py-2.5 px-3 rounded-xl bg-[#00D5FF] hover:bg-[#00E0B8] text-[#061522] font-semibold text-xs flex items-center justify-center gap-1.5 disabled:opacity-50 cursor-pointer"
            >
              {running ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
              Apply Enhancement
            </button>
            <button
              type="button"
              onClick={() => void executeEnhance(true)}
              disabled={(!file && !result?.original_rel_path) || saving}
              className="py-2.5 px-3 rounded-xl bg-[#082A40] border border-[#075985] hover:border-[#00E0B8] text-[#EAF6FF] font-semibold text-xs flex items-center justify-center gap-1.5 disabled:opacity-50 cursor-pointer"
            >
              {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5 text-[#00E0B8]" />}
              Save Result
            </button>
          </div>
        </div>
      </div>

      {result && (
        <div className="space-y-6">
          <SuccessBanner message={`Operations applied (${result.preset_name}): ${result.operations_applied.join(' • ')}`} />

          {/* Quality Metrics */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Resolution</div>
              <div className="text-base font-bold text-[#EAF6FF] mt-1">
                {result.width_px} × {result.height_px}
              </div>
            </div>
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Visibility Index</div>
              <div className="text-lg font-bold text-[#00D5FF] mt-1">
                {result.before_metrics.visibility_index} → {result.after_metrics.visibility_index}
              </div>
            </div>
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Brightness Mean</div>
              <div className="text-lg font-bold text-[#EAF6FF] mt-1">
                {result.before_metrics.brightness_mean} → {result.after_metrics.brightness_mean}
              </div>
            </div>
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">RMS Contrast</div>
              <div className="text-lg font-bold text-[#00E0B8] mt-1">
                {result.before_metrics.contrast_rms} → {result.after_metrics.contrast_rms}
              </div>
            </div>
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Sharpness</div>
              <div className="text-lg font-bold text-[#EAF6FF] mt-1">
                {result.before_metrics.sharpness_laplacian} → {result.after_metrics.sharpness_laplacian}
              </div>
            </div>
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Water Cast</div>
              <div className="text-xs font-semibold text-[#00D5FF] mt-1">
                {result.before_metrics.water_color_cast} → {result.after_metrics.water_color_cast}
              </div>
            </div>
          </div>

          {/* Interactive Comparison Viewer */}
          <div ref={viewerRef} className="glass-panel rounded-2xl p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-1.5">
                {(['slider', 'side-by-side', 'original', 'enhanced'] as const).map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setViewMode(m)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize cursor-pointer ${
                      viewMode === m ? 'bg-[#00D5FF] text-[#061522]' : 'bg-[#082A40] text-[#9DB7C9]'
                    }`}
                  >
                    {m.replaceAll('-', ' ')}
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {viewMode !== 'slider' && (
                  <>
                    <button
                      type="button"
                      onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
                      className="p-1.5 rounded-lg bg-[#082A40] text-[#EAF6FF] cursor-pointer"
                    >
                      <ZoomOut className="w-3.5 h-3.5" />
                    </button>
                    <span className="text-xs font-mono text-[#9DB7C9]">{Math.round(zoom * 100)}%</span>
                    <button
                      type="button"
                      onClick={() => setZoom((z) => Math.min(4, Number((z + 0.25).toFixed(2))))}
                      className="p-1.5 rounded-lg bg-[#082A40] text-[#EAF6FF] cursor-pointer"
                    >
                      <ZoomIn className="w-3.5 h-3.5" />
                    </button>
                  </>
                )}
                <button
                  type="button"
                  onClick={() => void toggleFullscreen()}
                  className="p-1.5 rounded-lg bg-[#082A40] text-[#EAF6FF] cursor-pointer"
                  title="Fullscreen"
                >
                  {fullscreen ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
                </button>

                <a
                  href={resolveMediaUrl(result.enhanced_url)}
                  download={`enhanced_${result.filename}.png`}
                  className="px-3 py-1.5 rounded-lg bg-[#00D5FF] text-[#061522] font-semibold text-xs inline-flex items-center gap-1.5"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download PNG
                </a>

                <button
                  type="button"
                  onClick={() => void handleSendToDetector()}
                  className="px-3 py-1.5 rounded-lg bg-[#00E0B8]/20 border border-[#00E0B8]/50 text-[#00E0B8] font-semibold text-xs inline-flex items-center gap-1.5 cursor-pointer"
                >
                  Use Enhanced Image for Detection
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>

                <button
                  type="button"
                  onClick={() => void handleCompareDetections()}
                  disabled={!modelStatus?.loaded || comparing}
                  className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] hover:border-[#00D5FF] text-[#EAF6FF] font-medium text-xs inline-flex items-center gap-1.5 disabled:opacity-45 cursor-pointer"
                >
                  {comparing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Cpu className="w-3.5 h-3.5 text-[#00D5FF]" />}
                  Compare Model Detections
                </button>
              </div>
            </div>

            {viewMode === 'slider' ? (
              <BeforeAfterSlider
                leftUrl={resolveMediaUrl(result.original_url)}
                rightUrl={resolveMediaUrl(result.enhanced_url)}
                leftLabel="Original (Preserved)"
                rightLabel={`Enhanced (${result.preset_name})`}
              />
            ) : viewMode === 'side-by-side' ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {[
                  { label: 'Original (Preserved)', url: result.original_url },
                  { label: `Enhanced (${result.preset_name})`, url: result.enhanced_url },
                ].map((side) => (
                  <div key={side.label} className="space-y-2 overflow-hidden rounded-xl bg-[#061522] border border-[#075985]/40 p-2">
                    <div className="text-xs text-[#9DB7C9] px-1">{side.label}</div>
                    <img
                      src={resolveMediaUrl(side.url)}
                      alt={side.label}
                      style={{ transform: `translate3d(${pan.x}px, ${pan.y}px, 0) scale(${zoom})` }}
                      className="w-full max-h-96 object-contain mx-auto transition-transform"
                    />
                  </div>
                ))}
              </div>
            ) : (
              <div
                className={`overflow-hidden rounded-xl bg-[#061522] border border-[#075985]/40 ${
                  zoom > 1 ? 'cursor-grab active:cursor-grabbing' : ''
                }`}
                onMouseDown={(e) => {
                  if (zoom <= 1) return;
                  setDragging({ sx: e.clientX, sy: e.clientY, ox: pan.x, oy: pan.y });
                }}
                onMouseMove={(e) => {
                  if (!dragging) return;
                  setPan({ x: dragging.ox + (e.clientX - dragging.sx), y: dragging.oy + (e.clientY - dragging.sy) });
                }}
                onMouseUp={() => setDragging(null)}
                onMouseLeave={() => setDragging(null)}
              >
                <img
                  src={resolveMediaUrl(viewMode === 'original' ? result.original_url : result.enhanced_url)}
                  alt={viewMode}
                  draggable={false}
                  style={{ transform: `translate3d(${pan.x}px, ${pan.y}px, 0) scale(${zoom})` }}
                  className="w-full max-h-[480px] object-contain mx-auto transition-transform"
                />
              </div>
            )}
          </div>

          {/* Model Detection Comparison Before vs After Enhancement */}
          {cmpDetect && (
            <div className="glass-panel rounded-2xl p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-[#EAF6FF]">
                    Detection Comparison: Original vs. Enhanced
                  </h2>
                  <p className="text-xs text-[#9DB7C9]">{cmpDetect.note}</p>
                </div>
                <span className="text-xs font-mono text-[#00D5FF]">
                  Confidence Δ: {cmpDetect.confidence_delta >= 0 ? '+' : ''}
                  {(cmpDetect.confidence_delta * 100).toFixed(1)}%
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="glass-subtle rounded-xl p-4 space-y-2">
                  <div className="flex justify-between text-xs">
                    <span className="font-semibold text-[#EAF6FF]">Original Image Detections</span>
                    <span className="font-mono text-[#9DB7C9]">
                      {cmpDetect.original.total_detections} objects • {(cmpDetect.original.avg_confidence * 100).toFixed(1)}% avg
                    </span>
                  </div>
                  <img
                    src={resolveMediaUrl(cmpDetect.original.annotated_url)}
                    alt="Original detections"
                    className="w-full max-h-72 object-contain rounded-lg bg-[#061522]"
                  />
                </div>

                <div className="glass-subtle rounded-xl p-4 space-y-2">
                  <div className="flex justify-between text-xs">
                    <span className="font-semibold text-[#00D5FF]">Enhanced Image Detections</span>
                    <span className="font-mono text-[#00E0B8]">
                      {cmpDetect.enhanced.total_detections} objects • {(cmpDetect.enhanced.avg_confidence * 100).toFixed(1)}% avg
                    </span>
                  </div>
                  <img
                    src={resolveMediaUrl(cmpDetect.enhanced.annotated_url)}
                    alt="Enhanced detections"
                    className="w-full max-h-72 object-contain rounded-lg bg-[#061522]"
                  />
                </div>
              </div>

              {Object.keys(cmpDetect.class_count_diffs).length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {Object.entries(cmpDetect.class_count_diffs).map(([cls, d]) => (
                    <span key={cls} className="px-3 py-1 rounded-full bg-[#082A40] border border-[#075985] text-xs">
                      <strong>{cls}</strong>: {d.original} → {d.enhanced} (
                      <span className={d.delta >= 0 ? 'text-[#35D07F]' : 'text-[#FFB547]'}>
                        {d.delta >= 0 ? `+${d.delta}` : d.delta}
                      </span>
                      )
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
