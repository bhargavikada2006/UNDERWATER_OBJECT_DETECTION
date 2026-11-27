import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Columns2,
  Download,
  FileSpreadsheet,
  FileText,
  Loader2,
  Play,
  Scan,
  Volume2,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api, resolveMediaUrl } from '../services/api';
import type { HistoryListItem, ImageComparisonResponse } from '../types/api';
import { useApp } from '../context/AppContext';
import { buildComparisonAnnouncement } from '../utils/speech';
import { PageHeader } from '../components/layout/PageHeader';
import { Dropzone } from '../components/common/Dropzone';
import { BeforeAfterSlider } from '../components/common/BeforeAfterSlider';
import { ErrorBanner, ModelUnavailableBanner, SuccessBanner } from '../components/common/StatusStates';

export const ImageComparisonPage: React.FC = () => {
  const {
    modelStatus,
    settings,
    autoReadAloud,
    isSpeaking,
    speechSupported,
    speakAnnouncement,
    stopAnnouncement,
  } = useApp();

  const [sourceMode, setSourceMode] = useState<'upload' | 'stored'>('upload');
  const [fileA, setFileA] = useState<File | null>(null);
  const [fileB, setFileB] = useState<File | null>(null);
  const [previewA, setPreviewA] = useState<string | null>(null);
  const [previewB, setPreviewB] = useState<string | null>(null);

  const [confidence, setConfidence] = useState(settings?.confidence_threshold ?? 0.25);
  const [iou, setIou] = useState(settings?.iou_threshold ?? 0.45);
  const [attemptAlignment, setAttemptAlignment] = useState(false);

  const [records, setRecords] = useState<HistoryListItem[]>([]);
  const [storedA, setStoredA] = useState<string>('');
  const [storedB, setStoredB] = useState<string>('');

  const [visualMode, setVisualMode] = useState<
    'annotated_side' | 'original_side' | 'slider_annotated' | 'slider_original' | 'slider_aligned'
  >('annotated_side');

  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [comparison, setComparison] = useState<ImageComparisonResponse | null>(null);

  useEffect(() => {
    if (settings) {
      setConfidence(settings.confidence_threshold);
      setIou(settings.iou_threshold);
    }
  }, [settings]);

  useEffect(() => {
    const loadStored = async () => {
      try {
        const res = await api.getHistory({ media_type: 'image', limit: 50 });
        setRecords(res.records);
        if (res.records.length > 0) {
          setStoredA(res.records[0].id);
          setStoredB(res.records[1]?.id ?? res.records[0].id);
        }
      } catch {
        // ignore if empty
      }
    };
    void loadStored();
  }, [comparison]);

  useEffect(() => {
    return () => {
      if (previewA) URL.revokeObjectURL(previewA);
    };
  }, [previewA]);

  useEffect(() => {
    return () => {
      if (previewB) URL.revokeObjectURL(previewB);
    };
  }, [previewB]);

  const handleRunUploadComparison = async () => {
    if (!fileA || !fileB) return;
    setRunning(true);
    setError(null);
    try {
      const form = new FormData();
      form.append('file_a', fileA);
      form.append('file_b', fileB);
      form.append('confidence', String(confidence));
      form.append('iou', String(iou));
      form.append('attempt_alignment', String(attemptAlignment));
      const res = await api.compareImages(form);
      setComparison(res);
      setVisualMode('annotated_side');
      if (autoReadAloud) {
        speakAnnouncement(buildComparisonAnnouncement(res));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Image comparison failed.');
    } finally {
      setRunning(false);
    }
  };

  const handleRunStoredComparison = async () => {
    if (!storedA || !storedB) return;
    setRunning(true);
    setError(null);
    try {
      const res = await api.compareStoredRecords(storedA, storedB, attemptAlignment);
      setComparison(res);
      setVisualMode('annotated_side');
      if (autoReadAloud) {
        speakAnnouncement(buildComparisonAnnouncement(res));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to compare stored records.');
    } finally {
      setRunning(false);
    }
  };

  const downloadSummaryTxt = () => {
    if (!comparison) return;
    const text = [
      'AQUAVISION AI — IMAGE COMPARISON & CHANGE SUMMARY',
      `Image A: ${comparison.record_a.media_filename} (${comparison.total_a} detections)`,
      `Image B: ${comparison.record_b.media_filename} (${comparison.total_b} detections)`,
      '',
      `CHANGE SUMMARY: ${comparison.change_summary}`,
      `DETECTION CHANGES: ${comparison.detection_changes_note}`,
      `OBSERVED IMAGE CHANGES: ${comparison.observed_image_changes_note}`,
      `LIMITATION: ${comparison.confirmed_environmental_note}`,
      '',
      'PER-CLASS DIFFERENCES:',
      ...comparison.class_diffs.map(
        (r) => `- ${r.class_name}: A=${r.count_a}, B=${r.count_b}, delta=${r.delta >= 0 ? '+' : ''}${r.delta}`,
      ),
    ].join('\n');
    const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'aquavision_comparison_summary.txt';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Image Comparison & Change Analysis"
        subtitle="Analyze two underwater images with the same neural model and compare detection counts, confidence, pixel areas, and spatial distributions."
      />

      <ModelUnavailableBanner />
      {error && <ErrorBanner message={error} />}

      {/* Input Mode Switcher */}
      <div className="glass-panel rounded-2xl p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setSourceMode('upload')}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium cursor-pointer ${
              sourceMode === 'upload' ? 'bg-[#00D5FF] text-[#061522]' : 'bg-[#082A40] text-[#9DB7C9]'
            }`}
          >
            Upload Image A &amp; Image B
          </button>
          <button
            type="button"
            onClick={() => setSourceMode('stored')}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium cursor-pointer ${
              sourceMode === 'stored' ? 'bg-[#00D5FF] text-[#061522]' : 'bg-[#082A40] text-[#9DB7C9]'
            }`}
          >
            Compare Stored Records ({records.length})
          </button>
        </div>

        <label className="flex items-center gap-2 text-xs text-[#EAF6FF] cursor-pointer">
          <input
            type="checkbox"
            checked={attemptAlignment}
            onChange={(e) => setAttemptAlignment(e.target.checked)}
            className="accent-[#00D5FF]"
          />
          <Scan className="w-3.5 h-3.5 text-[#00E0B8]" />
          Attempt optional ORB scene alignment (only if scenes share keypoints)
        </label>
      </div>

      {sourceMode === 'upload' ? (
        <div className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="glass-panel rounded-2xl p-5 space-y-3">
              <div className="text-sm font-semibold text-[#EAF6FF]">Image A (Baseline)</div>
              <Dropzone
                accept=".jpg,.jpeg,.png,.webp"
                mediaKind="image"
                maxSizeMb={settings?.max_upload_mb ?? 100}
                selectedFile={fileA}
                previewUrl={previewA}
                onFileSelected={(f) => {
                  if (previewA) URL.revokeObjectURL(previewA);
                  setFileA(f);
                  setPreviewA(URL.createObjectURL(f));
                  setError(null);
                }}
                onClear={(keepError = false) => {
                  if (previewA) URL.revokeObjectURL(previewA);
                  setFileA(null);
                  setPreviewA(null);
                  if (!keepError) setError(null);
                }}
                onValidationError={setError}
              />
            </div>

            <div className="glass-panel rounded-2xl p-5 space-y-3">
              <div className="text-sm font-semibold text-[#00D5FF]">Image B (Comparison Target)</div>
              <Dropzone
                accept=".jpg,.jpeg,.png,.webp"
                mediaKind="image"
                maxSizeMb={settings?.max_upload_mb ?? 100}
                selectedFile={fileB}
                previewUrl={previewB}
                onFileSelected={(f) => {
                  if (previewB) URL.revokeObjectURL(previewB);
                  setFileB(f);
                  setPreviewB(URL.createObjectURL(f));
                  setError(null);
                }}
                onClear={(keepError = false) => {
                  if (previewB) URL.revokeObjectURL(previewB);
                  setFileB(null);
                  setPreviewB(null);
                  if (!keepError) setError(null);
                }}
                onValidationError={setError}
              />
            </div>
          </div>

          <div className="glass-panel rounded-2xl p-4 flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-6 text-xs">
              <label className="flex items-center gap-2 text-[#9DB7C9]">
                <span>Confidence: {(confidence * 100).toFixed(0)}%</span>
                <input
                  type="range"
                  min={0.05}
                  max={0.95}
                  step={0.05}
                  value={confidence}
                  onChange={(e) => setConfidence(Number(e.target.value))}
                  className="w-28 accent-[#00D5FF]"
                />
              </label>
              <label className="flex items-center gap-2 text-[#9DB7C9]">
                <span>IoU: {iou.toFixed(2)}</span>
                <input
                  type="range"
                  min={0.1}
                  max={0.95}
                  step={0.05}
                  value={iou}
                  onChange={(e) => setIou(Number(e.target.value))}
                  className="w-28 accent-[#00E0B8]"
                />
              </label>
            </div>

            <button
              type="button"
              onClick={() => void handleRunUploadComparison()}
              disabled={!fileA || !fileB || running || !modelStatus?.loaded}
              className="px-5 py-2.5 rounded-xl bg-[#00D5FF] hover:bg-[#00E0B8] text-[#061522] font-semibold text-sm inline-flex items-center gap-2 disabled:opacity-50 cursor-pointer"
            >
              {running ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
              {running ? 'Analyzing Both Images...' : 'Compare Images'}
            </button>
          </div>
        </div>
      ) : (
        <div className="glass-panel rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={storedA}
              onChange={(e) => setStoredA(e.target.value)}
              className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-xs text-[#EAF6FF]"
            >
              {records.map((r) => (
                <option key={r.id} value={r.id}>
                  A: {r.media_filename} ({r.total_detections} det)
                </option>
              ))}
            </select>
            <select
              value={storedB}
              onChange={(e) => setStoredB(e.target.value)}
              className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-xs text-[#EAF6FF]"
            >
              {records.map((r) => (
                <option key={r.id} value={r.id}>
                  B: {r.media_filename} ({r.total_detections} det)
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            onClick={() => void handleRunStoredComparison()}
            disabled={!storedA || !storedB || running}
            className="px-5 py-2.5 rounded-xl bg-[#00D5FF] hover:bg-[#00E0B8] text-[#061522] font-semibold text-sm inline-flex items-center gap-2 disabled:opacity-50 cursor-pointer"
          >
            {running ? <Loader2 className="w-4 h-4 animate-spin" /> : <Columns2 className="w-4 h-4" />}
            Compare Selected Records
          </button>
        </div>
      )}

      {comparison && (
        <div className="space-y-6">
          <SuccessBanner message={comparison.change_summary} />

          {/* Evidence Separation Card */}
          <div className="glass-panel rounded-2xl p-5 space-y-2 text-xs">
            <div className="flex items-center gap-2 text-[#FFB547] font-semibold">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              Change Interpretation &amp; Evidence Separation
            </div>
            <p className="text-[#EAF6FF]"><strong>Detection Changes:</strong> {comparison.detection_changes_note}</p>
            <p className="text-[#9DB7C9]"><strong>Observed Image Changes:</strong> {comparison.observed_image_changes_note}</p>
            <p className="text-[#9DB7C9]"><strong>Confirmed Environmental Changes:</strong> {comparison.confirmed_environmental_note}</p>
            {comparison.alignment.requested && (
              <p className="text-[#00D5FF]">
                <strong>Alignment ({comparison.alignment.status}):</strong> {comparison.alignment.message}
              </p>
            )}
          </div>

          {/* Count & Area Metrics */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Total Detections (A → B)</div>
              <div className="text-2xl font-bold text-[#EAF6FF] mt-1">
                {comparison.total_a} → {comparison.total_b}{' '}
                <span className={comparison.total_delta >= 0 ? 'text-[#00D5FF] text-base' : 'text-[#FFB547] text-base'}>
                  ({comparison.total_delta >= 0 ? `+${comparison.total_delta}` : comparison.total_delta})
                </span>
              </div>
            </div>
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Mean Confidence (A → B)</div>
              <div className="text-xl font-bold text-[#00E0B8] mt-1">
                {(comparison.avg_confidence_a * 100).toFixed(1)}% → {(comparison.avg_confidence_b * 100).toFixed(1)}%
              </div>
              <div className="text-[11px] text-[#9DB7C9] mt-0.5">
                Δ {comparison.confidence_delta >= 0 ? '+' : ''}
                {(comparison.confidence_delta * 100).toFixed(1)}%
              </div>
            </div>
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Box Area Coverage (A → B)</div>
              <div className="text-xl font-bold text-[#00D5FF] mt-1">
                {comparison.coverage_a_pct}% → {comparison.coverage_b_pct}%
              </div>
              <div className="text-[10px] text-[#9DB7C9] mt-0.5">Not a confirmed physical size change</div>
            </div>
            <div className="glass-subtle rounded-xl p-4">
              <div className="text-xs text-[#9DB7C9]">Class Overlap</div>
              <div className="text-xs text-[#EAF6FF] mt-1 space-y-0.5">
                <div>Both: {comparison.in_both.join(', ') || 'None'}</div>
                <div className="text-[#9DB7C9]">Only A: {comparison.only_in_a.join(', ') || 'None'}</div>
                <div className="text-[#00E0B8]">Only B: {comparison.only_in_b.join(', ') || 'None'}</div>
              </div>
            </div>
          </div>

          {/* Visual Viewer + Exports */}
          <div className="glass-panel rounded-2xl p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap gap-1.5">
                {[
                  { id: 'annotated_side', label: 'Annotated A vs B' },
                  { id: 'original_side', label: 'Original A vs B' },
                  { id: 'slider_annotated', label: 'Slider (Annotated)' },
                  { id: 'slider_original', label: 'Slider (Original)' },
                  ...(comparison.alignment.aligned_b_url ? [{ id: 'slider_aligned', label: 'Slider (Aligned B)' }] : []),
                ].map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setVisualMode(tab.id as typeof visualMode)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-medium cursor-pointer ${
                      visualMode === tab.id ? 'bg-[#00D5FF] text-[#061522]' : 'bg-[#082A40] text-[#9DB7C9]'
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap gap-2">
                {speechSupported && (
                  <button
                    type="button"
                    onClick={() => {
                      if (isSpeaking) stopAnnouncement();
                      else speakAnnouncement(buildComparisonAnnouncement(comparison));
                    }}
                    className="px-2.5 py-1.5 rounded-lg bg-[#00E0B8]/15 border border-[#00E0B8]/40 text-xs text-[#00E0B8] inline-flex items-center gap-1 cursor-pointer"
                  >
                    <Volume2 className="w-3.5 h-3.5" /> {isSpeaking ? 'Stop' : 'Read Aloud'}
                  </button>
                )}
                {comparison.record_a.processed_url && (
                  <a
                    href={resolveMediaUrl(comparison.record_a.processed_url)}
                    download={`annotated_A_${comparison.record_a.media_filename}`}
                    className="px-2.5 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF] inline-flex items-center gap-1"
                  >
                    <Download className="w-3.5 h-3.5 text-[#00D5FF]" /> Annotated A
                  </a>
                )}
                {comparison.record_b.processed_url && (
                  <a
                    href={resolveMediaUrl(comparison.record_b.processed_url)}
                    download={`annotated_B_${comparison.record_b.media_filename}`}
                    className="px-2.5 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF] inline-flex items-center gap-1"
                  >
                    <Download className="w-3.5 h-3.5 text-[#00E0B8]" /> Annotated B
                  </a>
                )}
                <a
                  href={api.compareExportCsvUrl(comparison.record_a.id, comparison.record_b.id)}
                  className="px-2.5 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF] inline-flex items-center gap-1"
                >
                  <FileSpreadsheet className="w-3.5 h-3.5 text-[#00E0B8]" /> CSV
                </a>
                <button
                  type="button"
                  onClick={downloadSummaryTxt}
                  className="px-2.5 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF] inline-flex items-center gap-1 cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5" /> Summary TXT
                </button>
                <a
                  href={api.compareExportReportUrl(comparison.record_a.id, comparison.record_b.id)}
                  className="px-3 py-1.5 rounded-lg bg-[#00D5FF] text-[#061522] font-semibold text-xs inline-flex items-center gap-1"
                >
                  <FileText className="w-3.5 h-3.5" /> Report (Print PDF)
                </a>
              </div>
            </div>

            {visualMode === 'annotated_side' && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {[
                  { label: `Annotated A: ${comparison.record_a.media_filename}`, url: comparison.record_a.processed_url || comparison.record_a.original_url },
                  { label: `Annotated B: ${comparison.record_b.media_filename}`, url: comparison.record_b.processed_url || comparison.record_b.original_url },
                ].map((side) => (
                  <div key={side.label} className="glass-subtle rounded-xl p-3 space-y-2">
                    <div className="text-xs text-[#9DB7C9] truncate">{side.label}</div>
                    <img src={resolveMediaUrl(side.url)} alt={side.label} className="w-full max-h-80 object-contain rounded-lg bg-[#061522]" />
                  </div>
                ))}
              </div>
            )}

            {visualMode === 'original_side' && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {[
                  { label: `Original A: ${comparison.record_a.media_filename}`, url: comparison.record_a.original_url },
                  { label: `Original B: ${comparison.record_b.media_filename}`, url: comparison.record_b.original_url },
                ].map((side) => (
                  <div key={side.label} className="glass-subtle rounded-xl p-3 space-y-2">
                    <div className="text-xs text-[#9DB7C9] truncate">{side.label}</div>
                    <img src={resolveMediaUrl(side.url)} alt={side.label} className="w-full max-h-80 object-contain rounded-lg bg-[#061522]" />
                  </div>
                ))}
              </div>
            )}

            {visualMode === 'slider_annotated' && (
              <BeforeAfterSlider
                leftUrl={resolveMediaUrl(comparison.record_a.processed_url || comparison.record_a.original_url)}
                rightUrl={resolveMediaUrl(comparison.record_b.processed_url || comparison.record_b.original_url)}
                leftLabel={`Annotated A (${comparison.total_a})`}
                rightLabel={`Annotated B (${comparison.total_b})`}
              />
            )}

            {visualMode === 'slider_original' && (
              <BeforeAfterSlider
                leftUrl={resolveMediaUrl(comparison.record_a.original_url)}
                rightUrl={resolveMediaUrl(comparison.record_b.original_url)}
                leftLabel="Original A"
                rightLabel="Original B"
              />
            )}

            {visualMode === 'slider_aligned' && comparison.alignment.aligned_b_url && (
              <BeforeAfterSlider
                leftUrl={resolveMediaUrl(comparison.record_a.original_url)}
                rightUrl={resolveMediaUrl(comparison.alignment.aligned_b_url)}
                leftLabel="Original A"
                rightLabel="Aligned B"
              />
            )}
          </div>

          {/* Class Comparison & Count Difference Charts */}
          {comparison.class_diffs.length > 0 && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="glass-panel rounded-2xl p-5">
                <h2 className="text-base font-semibold text-[#EAF6FF] mb-4">Class Comparison (Image A vs. B)</h2>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={comparison.class_diffs}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#075985" strokeOpacity={0.35} />
                      <XAxis dataKey="class_name" stroke="#9DB7C9" fontSize={11} />
                      <YAxis stroke="#9DB7C9" fontSize={11} allowDecimals={false} />
                      <Tooltip contentStyle={{ backgroundColor: '#061522', borderColor: '#075985', color: '#EAF6FF' }} />
                      <Legend />
                      <Bar dataKey="count_a" name="Image A" fill="#00D5FF" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="count_b" name="Image B" fill="#00E0B8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="glass-panel rounded-2xl p-5">
                <h2 className="text-base font-semibold text-[#EAF6FF] mb-4">Count Difference (B − A)</h2>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={comparison.class_diffs}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#075985" strokeOpacity={0.35} />
                      <XAxis dataKey="class_name" stroke="#9DB7C9" fontSize={11} />
                      <YAxis stroke="#9DB7C9" fontSize={11} allowDecimals={false} />
                      <ReferenceLine y={0} stroke="#9DB7C9" />
                      <Tooltip contentStyle={{ backgroundColor: '#061522', borderColor: '#075985', color: '#EAF6FF' }} />
                      <Bar dataKey="delta" name="Delta (B - A)" fill="#FFB547" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          )}

          {/* Per-Class Comparison Table */}
          <div className="glass-panel rounded-2xl p-5 space-y-3">
            <h2 className="text-base font-semibold text-[#EAF6FF]">Per-Class &amp; Pixel-Area Comparison</h2>
            {comparison.class_diffs.length === 0 ? (
              <p className="text-xs text-[#9DB7C9]">Zero supported detections recorded in either image.</p>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-[#075985]/45">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[#082A40] text-[#9DB7C9] uppercase text-[11px]">
                    <tr>
                      <th className="px-3 py-2.5">Class</th>
                      <th className="px-3 py-2.5">Count A</th>
                      <th className="px-3 py-2.5">Count B</th>
                      <th className="px-3 py-2.5">Delta</th>
                      <th className="px-3 py-2.5">Conf A</th>
                      <th className="px-3 py-2.5">Conf B</th>
                      <th className="px-3 py-2.5">Area A (px²)</th>
                      <th className="px-3 py-2.5">Area B (px²)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#075985]/30 bg-[#061522]/60">
                    {comparison.class_diffs.map((r) => (
                      <tr key={r.class_name}>
                        <td className="px-3 py-2 font-semibold text-[#EAF6FF]">{r.class_name}</td>
                        <td className="px-3 py-2 font-mono">{r.count_a}</td>
                        <td className="px-3 py-2 font-mono">{r.count_b}</td>
                        <td className={`px-3 py-2 font-mono ${r.delta >= 0 ? 'text-[#00D5FF]' : 'text-[#FFB547]'}`}>
                          {r.delta >= 0 ? `+${r.delta}` : r.delta}
                        </td>
                        <td className="px-3 py-2 font-mono">{(r.avg_conf_a * 100).toFixed(1)}%</td>
                        <td className="px-3 py-2 font-mono">{(r.avg_conf_b * 100).toFixed(1)}%</td>
                        <td className="px-3 py-2 font-mono">{Math.round(r.area_a_px2).toLocaleString()}</td>
                        <td className="px-3 py-2 font-mono">{Math.round(r.area_b_px2).toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
