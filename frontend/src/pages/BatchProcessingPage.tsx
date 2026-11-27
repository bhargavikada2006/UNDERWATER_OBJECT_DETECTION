import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Archive,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  Eye,
  FileSpreadsheet,
  Filter,
  FolderOpen,
  Layers,
  Loader2,
  Play,
  RefreshCw,
  RotateCcw,
  Search,
  SlidersHorizontal,
  Square,
  Trash2,
  Upload,
  Volume2,
  X,
  XCircle,
} from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, resolveMediaUrl } from '../services/api';
import type { BatchHistorySummary, BatchJobResponse, BatchQueueItemOut } from '../types/api';
import { useApp } from '../context/AppContext';
import { buildBatchAnnouncement } from '../utils/speech';
import { PageHeader } from '../components/layout/PageHeader';
import { DetectionTable } from '../components/common/DetectionTable';
import { EmptyState, ErrorBanner, ModelUnavailableBanner, SuccessBanner } from '../components/common/StatusStates';

const ALLOWED_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.webp'];
const MAX_BATCH_FILES = 50;

interface StagedBatchFile {
  localId: string;
  file: File;
  previewUrl: string;
  selected: boolean;
  width?: number;
  height?: number;
  validationError?: string;
  duplicateHint?: string;
}

type GalleryFilter = 'all' | 'completed' | 'failed' | 'with_detections' | 'no_detections' | 'waste';
type GallerySort = 'order' | 'detections_desc' | 'confidence_desc' | 'time_desc' | 'filename_asc';

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function statusBadgeClasses(status: string): string {
  switch (status) {
    case 'completed':
      return 'bg-[#35D07F]/15 text-[#35D07F] border-[#35D07F]/35';
    case 'processing':
      return 'bg-[#00D5FF]/15 text-[#00D5FF] border-[#00D5FF]/35';
    case 'pending':
      return 'bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/35';
    case 'partial_failed':
      return 'bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/35';
    case 'cancelled':
      return 'bg-[#9DB7C9]/15 text-[#9DB7C9] border-[#9DB7C9]/35';
    default:
      return 'bg-[#FF5C68]/15 text-[#FF5C68] border-[#FF5C68]/35';
  }
}

export const BatchProcessingPage: React.FC = () => {
  const {
    modelStatus,
    settings,
    selectedBatchId,
    setSelectedBatchId,
    setSelectedRecordId,
    setActivePage,
    autoReadAloud,
    isSpeaking,
    speechSupported,
    speakAnnouncement,
    stopAnnouncement,
  } = useApp();
  const announcedBatchIdRef = useRef<string | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const replaceInputRef = useRef<HTMLInputElement | null>(null);
  const replaceTargetIdRef = useRef<string | null>(null);

  const [staged, setStaged] = useState<StagedBatchFile[]>([]);
  const [dragging, setDragging] = useState(false);
  const [batchName, setBatchName] = useState('');
  const [confidence, setConfidence] = useState(settings?.confidence_threshold ?? 0.25);
  const [iou, setIou] = useState(settings?.iou_threshold ?? 0.45);
  const [enhance, setEnhance] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeBatch, setActiveBatch] = useState<BatchJobResponse | null>(null);
  const [savedBatches, setSavedBatches] = useState<BatchHistorySummary[]>([]);
  const [loadingBatches, setLoadingBatches] = useState(false);

  const [searchQuery, setSearchQuery] = useState('');
  const [filterMode, setFilterMode] = useState<GalleryFilter>('all');
  const [sortMode, setSortMode] = useState<GallerySort>('order');
  const [inspectedItem, setInspectedItem] = useState<BatchQueueItemOut | null>(null);

  const maxUploadBytes = (settings?.max_upload_mb ?? 100) * 1024 * 1024;

  const validateAndStageFile = useCallback(
    (file: File, existingList: StagedBatchFile[]): StagedBatchFile => {
      const ext = '.' + (file.name.split('.').pop()?.toLowerCase() ?? '');
      let validationError: string | undefined;
      if (!ALLOWED_EXTENSIONS.includes(ext)) {
        validationError = `Unsupported format (${ext || 'unknown'}). Allowed: JPG, JPEG, PNG, WEBP.`;
      } else if (file.size === 0) {
        validationError = 'Empty file (0 bytes).';
      } else if (file.size > maxUploadBytes) {
        validationError = `File exceeds limit (${settings?.max_upload_mb ?? 100} MB).`;
      }

      const dup = existingList.find((x) => x.file.name === file.name && x.file.size === file.size);
      const previewUrl = URL.createObjectURL(file);
      const localId = `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;

      return {
        localId,
        file,
        previewUrl,
        selected: !validationError,
        validationError,
        duplicateHint: dup ? `Matches "${dup.file.name}" (${formatBytes(dup.file.size)})` : undefined,
      };
    },
    [maxUploadBytes, settings?.max_upload_mb],
  );

  const probeImageDimensions = useCallback((entry: StagedBatchFile) => {
    if (entry.validationError) return;
    const img = new Image();
    img.onload = () => {
      setStaged((prev) =>
        prev.map((item) =>
          item.localId === entry.localId
            ? { ...item, width: img.naturalWidth, height: img.naturalHeight }
            : item,
        ),
      );
    };
    img.onerror = () => {
      setStaged((prev) =>
        prev.map((item) =>
          item.localId === entry.localId
            ? { ...item, validationError: 'Unreadable/corrupted image stream (backend validation will fail cleanly).' }
            : item,
        ),
      );
    };
    img.src = entry.previewUrl;
  }, []);

  const addFiles = useCallback(
    (incoming: FileList | File[] | null) => {
      if (!incoming || incoming.length === 0) return;
      const incomingFiles = Array.from(incoming);
      if (incomingFiles.length === 0) return;
      setError(null);
      setStaged((prev) => {
        const next = [...prev];
        const added: StagedBatchFile[] = [];
        for (const f of incomingFiles) {
          if (next.length >= MAX_BATCH_FILES) {
            setError(`Maximum ${MAX_BATCH_FILES} images per batch reached.`);
            break;
          }
          const entry = validateAndStageFile(f, next);
          next.push(entry);
          added.push(entry);
        }
        added.forEach(probeImageDimensions);
        return next;
      });
    },
    [probeImageDimensions, validateAndStageFile],
  );

  const removeStagedFile = (localId: string) => {
    setStaged((prev) => {
      const target = prev.find((x) => x.localId === localId);
      if (target) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((x) => x.localId !== localId);
    });
  };

  const clearStagedFiles = () => {
    staged.forEach((x) => URL.revokeObjectURL(x.previewUrl));
    setStaged([]);
    setError(null);
  };

  const handleReplaceFile = (localId: string) => {
    replaceTargetIdRef.current = localId;
    replaceInputRef.current?.click();
  };

  const onReplaceInputChange = (incoming: FileList | File[] | null) => {
    const file = incoming?.[0];
    const targetId = replaceTargetIdRef.current;
    replaceTargetIdRef.current = null;
    if (!file || !targetId) return;

    setStaged((prev) => {
      const others = prev.filter((x) => x.localId !== targetId);
      const old = prev.find((x) => x.localId === targetId);
      if (old) URL.revokeObjectURL(old.previewUrl);
      const entry = validateAndStageFile(file, others);
      probeImageDimensions(entry);
      return prev.map((item) => (item.localId === targetId ? entry : item));
    });
  };

  const toggleSelectAll = (select: boolean) => {
    setStaged((prev) =>
      prev.map((item) => ({
        ...item,
        selected: item.validationError && select ? item.selected : select,
      })),
    );
  };

  const refreshSavedBatches = useCallback(async () => {
    setLoadingBatches(true);
    try {
      const list = await api.listBatches(20);
      setSavedBatches(list);
    } catch {
      // non-fatal
    } finally {
      setLoadingBatches(false);
    }
  }, []);

  const loadBatchById = useCallback(async (batchId: string) => {
    try {
      const data = await api.getBatch(batchId);
      setActiveBatch(data);
      setInspectedItem(null);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load batch session.');
    }
  }, []);

  useEffect(() => {
    void refreshSavedBatches();
  }, [refreshSavedBatches]);

  useEffect(() => {
    if (selectedBatchId) {
      void loadBatchById(selectedBatchId);
      setSelectedBatchId(null);
    }
  }, [selectedBatchId, setSelectedBatchId, loadBatchById]);

  const isRunning = activeBatch?.status === 'pending' || activeBatch?.status === 'processing';

  useEffect(() => {
    if (!activeBatch || !isRunning) return;
    const timer = window.setInterval(async () => {
      try {
        const latest = await api.getBatch(activeBatch.id);
        setActiveBatch(latest);
        if (latest.status !== 'pending' && latest.status !== 'processing') {
          void refreshSavedBatches();
          if (
            (latest.status === 'completed' || latest.status === 'partial_failed') &&
            autoReadAloud &&
            announcedBatchIdRef.current !== latest.id
          ) {
            announcedBatchIdRef.current = latest.id;
            speakAnnouncement(buildBatchAnnouncement(latest));
          }
        }
      } catch {
        // transient poll error ignored
      }
    }, 800);
    return () => window.clearInterval(timer);
  }, [activeBatch, isRunning, refreshSavedBatches, autoReadAloud, speakAnnouncement]);

  const selectedFiles = useMemo(() => staged.filter((x) => x.selected), [staged]);

  const startBatch = async () => {
    if (selectedFiles.length === 0 || submitting || isRunning) return;
    setSubmitting(true);
    setError(null);
    setInspectedItem(null);

    try {
      const form = new FormData();
      selectedFiles.forEach((entry) => form.append('files', entry.file));
      form.append('confidence', String(confidence));
      form.append('iou', String(iou));
      form.append('enhance', String(enhance));
      if (batchName.trim()) form.append('batch_name', batchName.trim());
      form.append('client_request_id', `batch-${Date.now()}-${selectedFiles.length}`);

      const created = await api.createBatch(form);
      setActiveBatch(created);
      void refreshSavedBatches();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start batch analysis.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancelBatch = async () => {
    if (!activeBatch || actionBusy) return;
    setActionBusy(true);
    try {
      const updated = await api.cancelBatch(activeBatch.id);
      setActiveBatch(updated);
      void refreshSavedBatches();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to cancel batch.');
    } finally {
      setActionBusy(false);
    }
  };

  const handleRetryBatch = async () => {
    if (!activeBatch || actionBusy) return;
    setActionBusy(true);
    setError(null);
    try {
      const updated = await api.retryBatch(activeBatch.id);
      setActiveBatch(updated);
      void refreshSavedBatches();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to retry failed items.');
    } finally {
      setActionBusy(false);
    }
  };

  const handleDeleteSavedBatch = async (batchId: string) => {
    try {
      await api.deleteBatch(batchId);
      if (activeBatch?.id === batchId) {
        setActiveBatch(null);
        setInspectedItem(null);
      }
      await refreshSavedBatches();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete batch.');
    }
  };

  const classChartData = useMemo(() => {
    if (!activeBatch) return [];
    return Object.entries(activeBatch.stats.class_counts).map(([name, count]) => ({
      name,
      count,
    }));
  }, [activeBatch]);

  const filteredItems = useMemo(() => {
    if (!activeBatch) return [];
    const q = searchQuery.trim().toLowerCase();
    let list = activeBatch.items.filter((item) => {
      if (filterMode === 'completed' && item.status !== 'completed') return false;
      if (filterMode === 'failed' && item.status !== 'failed' && item.status !== 'cancelled') return false;
      if (filterMode === 'with_detections' && !(item.status === 'completed' && item.total_detections > 0)) return false;
      if (filterMode === 'no_detections' && !(item.status === 'completed' && item.total_detections === 0)) return false;
      if (filterMode === 'waste' && item.waste_detections === 0) return false;

      if (q) {
        const classKeys = Object.keys(item.class_counts).join(' ').toLowerCase();
        const matches =
          item.filename.toLowerCase().includes(q) ||
          classKeys.includes(q) ||
          (item.scene_summary || '').toLowerCase().includes(q);
        if (!matches) return false;
      }
      return true;
    });

    list = [...list].sort((a, b) => {
      switch (sortMode) {
        case 'detections_desc':
          return b.total_detections - a.total_detections;
        case 'confidence_desc':
          return b.avg_confidence - a.avg_confidence;
        case 'time_desc':
          return b.processing_time_ms - a.processing_time_ms;
        case 'filename_asc':
          return a.filename.localeCompare(b.filename);
        default:
          return a.item_index - b.item_index;
      }
    });

    return list;
  }, [activeBatch, filterMode, searchQuery, sortMode]);

  const hasRetryableItems = useMemo(
    () => Boolean(activeBatch?.items.some((x) => (x.status === 'failed' || x.status === 'cancelled') && x.original_url)),
    [activeBatch],
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Batch Underwater Image Processing"
        subtitle="Upload multiple underwater images, run real queued YOLO inference with safe device concurrency, monitor live item status, and export annotated galleries, CSVs, and ZIP reports."
      />

      <ModelUnavailableBanner />
      {error && <ErrorBanner message={error} />}

      {/* 1. Batch Upload & Configuration */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 glass-panel rounded-2xl p-5 space-y-4">
          <input
            ref={inputRef}
            type="file"
            multiple
            accept=".jpg,.jpeg,.png,.webp"
            className="hidden"
            onChange={(e) => {
              const picked = e.target.files ? Array.from(e.target.files) : [];
              e.target.value = '';
              addFiles(picked);
            }}
          />
          <input
            ref={replaceInputRef}
            type="file"
            accept=".jpg,.jpeg,.png,.webp"
            className="hidden"
            onChange={(e) => {
              const picked = e.target.files ? Array.from(e.target.files) : [];
              e.target.value = '';
              onReplaceInputChange(picked);
            }}
          />

          <div
            onClick={() => inputRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              addFiles(e.dataTransfer.files);
            }}
            className={`rounded-2xl border-2 border-dashed p-7 text-center cursor-pointer transition-colors ${
              dragging
                ? 'border-[#00D5FF] bg-[#00D5FF]/10'
                : 'border-[#075985]/70 hover:border-[#00D5FF] bg-[#061522]/50'
            }`}
          >
            <Upload className="w-7 h-7 text-[#00D5FF] mx-auto mb-2" />
            <p className="text-sm font-medium text-[#EAF6FF]">
              Drag & drop underwater images here, or click to browse
            </p>
            <p className="text-xs text-[#9DB7C9] mt-1">
              Supports JPG, JPEG, PNG, WEBP • Up to {MAX_BATCH_FILES} images • Max {settings?.max_upload_mb ?? 100} MB/image
            </p>
          </div>

          {staged.length > 0 && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="text-[#9DB7C9]">
                  {staged.length} staged ({selectedFiles.length} selected for queue)
                </span>
                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    onClick={() => toggleSelectAll(true)}
                    className="text-[#00D5FF] hover:underline cursor-pointer"
                  >
                    Select All
                  </button>
                  <button
                    type="button"
                    onClick={() => toggleSelectAll(false)}
                    className="text-[#9DB7C9] hover:underline cursor-pointer"
                  >
                    Deselect All
                  </button>
                  <button
                    type="button"
                    onClick={clearStagedFiles}
                    className="text-[#FF5C68] hover:underline cursor-pointer"
                  >
                    Clear Batch
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-h-80 overflow-y-auto pr-1">
                {staged.map((item) => (
                  <div
                    key={item.localId}
                    className={`glass-subtle rounded-xl p-2.5 flex items-center gap-3 border ${
                      item.validationError ? 'border-[#FF5C68]/45' : 'border-[#075985]/35'
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={item.selected}
                      onChange={(e) =>
                        setStaged((prev) =>
                          prev.map((x) => (x.localId === item.localId ? { ...x, selected: e.target.checked } : x)),
                        )
                      }
                      aria-label={`Select ${item.file.name}`}
                      className="accent-[#00D5FF] shrink-0 cursor-pointer"
                    />
                    <img
                      src={item.previewUrl}
                      alt={item.file.name}
                      className="w-12 h-12 rounded-lg object-cover bg-[#061522] shrink-0"
                    />
                    <div className="min-w-0 flex-1">
                      <p className="text-xs font-medium text-[#EAF6FF] truncate" title={item.file.name}>
                        {item.file.name}
                      </p>
                      <p className="text-[11px] text-[#9DB7C9]">
                        {formatBytes(item.file.size)}
                        {item.width && item.height ? ` • ${item.width}×${item.height}` : ''}
                      </p>
                      {item.duplicateHint && (
                        <p className="text-[10px] text-[#00E0B8] truncate">{item.duplicateHint} (auto-deduped in DB)</p>
                      )}
                      {item.validationError && (
                        <p className="text-[10px] text-[#FF5C68] truncate" title={item.validationError}>
                          {item.validationError}
                        </p>
                      )}
                    </div>
                    <div className="flex items-center gap-1 shrink-0">
                      <button
                        type="button"
                        onClick={() => handleReplaceFile(item.localId)}
                        title="Replace file"
                        className="p-1.5 rounded-lg bg-[#075985]/40 hover:bg-[#075985] text-[#EAF6FF] cursor-pointer"
                      >
                        <RefreshCw className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => removeStagedFile(item.localId)}
                        title="Remove file"
                        className="p-1.5 rounded-lg bg-[#FF5C68]/15 hover:bg-[#FF5C68]/35 text-[#FF5C68] cursor-pointer"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Batch Configuration Panel */}
        <div className="glass-panel rounded-2xl p-5 space-y-4 flex flex-col justify-between">
          <div className="space-y-4">
            <h2 className="text-base font-semibold text-[#EAF6FF] flex items-center gap-2">
              <SlidersHorizontal className="w-4 h-4 text-[#00D5FF]" />
              Batch Configuration
            </h2>

            <div>
              <label className="block text-xs text-[#9DB7C9] mb-1">Batch Survey Name (Optional)</label>
              <input
                type="text"
                value={batchName}
                onChange={(e) => setBatchName(e.target.value)}
                placeholder="e.g. Coral Transect North"
                className="w-full rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-xs text-[#EAF6FF] placeholder:text-[#9DB7C9]/50"
              />
            </div>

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
                <span className="font-mono text-[#00D5FF]">{(iou * 100).toFixed(0)}%</span>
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

            <label className="flex items-center gap-2 text-xs text-[#EAF6FF] cursor-pointer">
              <input
                type="checkbox"
                checked={enhance}
                onChange={(e) => setEnhance(e.target.checked)}
                className="accent-[#00D5FF]"
              />
              Apply underwater enhancement before inference
            </label>

            <div className="glass-subtle rounded-xl p-3 text-[11px] text-[#9DB7C9] space-y-1">
              <p>
                Model: <span className="text-[#EAF6FF] font-medium">{modelStatus?.model_name ?? 'Checking...'}</span>
              </p>
              <p>
                Device Concurrency:{' '}
                <span className="text-[#00E0B8] font-mono">
                  {modelStatus?.device?.startsWith('cuda') ? '2 workers (CUDA safe mode)' : '1 worker (CPU safe mode)'}
                </span>
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => void startBatch()}
            disabled={selectedFiles.length === 0 || submitting || isRunning || !modelStatus?.loaded}
            className="w-full py-3 rounded-xl bg-[#00D5FF] hover:bg-[#00E0B8] text-[#061522] font-semibold text-sm flex items-center justify-center gap-2 disabled:opacity-50 cursor-pointer"
          >
            {submitting || isRunning ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            {submitting
              ? 'Enqueuing Batch...'
              : isRunning
                ? 'Queue Running...'
                : `Start Batch Analysis (${selectedFiles.length})`}
          </button>
        </div>
      </div>

      {/* 2. Active Batch Queue, Progress, Aggregate Stats, Gallery & Downloads */}
      {activeBatch && (
        <div className="space-y-6">
          {/* Progress Banner */}
          <div className="glass-panel rounded-2xl p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2.5 flex-wrap">
                  <h2 className="text-lg font-semibold text-[#EAF6FF]">{activeBatch.name}</h2>
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-xs font-medium border uppercase ${statusBadgeClasses(
                      activeBatch.status,
                    )}`}
                  >
                    {activeBatch.status.replace('_', ' ')}
                  </span>
                </div>
                <p className="text-xs text-[#9DB7C9] mt-1">
                  Batch ID: <span className="font-mono text-[#EAF6FF]">{activeBatch.id}</span> • Model:{' '}
                  {activeBatch.model_name} • {activeBatch.worker_concurrency} worker ({activeBatch.device})
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {isRunning && (
                  <button
                    type="button"
                    onClick={() => void handleCancelBatch()}
                    disabled={actionBusy}
                    className="px-3 py-2 rounded-xl bg-[#FF5C68]/15 hover:bg-[#FF5C68]/30 border border-[#FF5C68]/40 text-[#FF5C68] text-xs font-medium flex items-center gap-1.5 cursor-pointer"
                  >
                    <Square className="w-3.5 h-3.5" />
                    Cancel Pending
                  </button>
                )}
                {!isRunning && hasRetryableItems && (
                  <button
                    type="button"
                    onClick={() => void handleRetryBatch()}
                    disabled={actionBusy || !modelStatus?.loaded}
                    className="px-3 py-2 rounded-xl bg-[#F59E0B]/15 hover:bg-[#F59E0B]/30 border border-[#F59E0B]/40 text-[#F59E0B] text-xs font-medium flex items-center gap-1.5 cursor-pointer"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    Retry Failed / Cancelled
                  </button>
                )}
                {speechSupported && (activeBatch.status === 'completed' || activeBatch.status === 'partial_failed') && (
                  <button
                    type="button"
                    onClick={() => {
                      if (isSpeaking) stopAnnouncement();
                      else speakAnnouncement(buildBatchAnnouncement(activeBatch));
                    }}
                    className="px-3 py-2 rounded-xl bg-[#00E0B8]/15 border border-[#00E0B8]/40 text-[#00E0B8] text-xs font-medium flex items-center gap-1.5 cursor-pointer"
                  >
                    <Volume2 className="w-3.5 h-3.5" />
                    {isSpeaking ? 'Stop Audio' : 'Read Aloud'}
                  </button>
                )}
                <a
                  href={api.batchExportCsvUrl(activeBatch.id)}
                  className="px-3 py-2 rounded-xl bg-[#075985]/45 hover:bg-[#075985] text-[#EAF6FF] text-xs font-medium flex items-center gap-1.5"
                >
                  <FileSpreadsheet className="w-3.5 h-3.5 text-[#00E0B8]" />
                  Batch CSV Summary
                </a>
                <a
                  href={api.batchExportZipUrl(activeBatch.id)}
                  className="px-3 py-2 rounded-xl bg-[#00D5FF] hover:bg-[#00E0B8] text-[#061522] text-xs font-semibold flex items-center gap-1.5"
                >
                  <Archive className="w-3.5 h-3.5" />
                  Download ZIP Archive
                </a>
              </div>
            </div>

            {/* Real Queue Progress Bar */}
            <div className="space-y-1.5">
              <div className="flex justify-between text-xs text-[#9DB7C9]">
                <span>
                  Queue Progress: {activeBatch.stats.successful_images + activeBatch.stats.failed_images + activeBatch.stats.cancelled_images} /{' '}
                  {activeBatch.stats.total_images} finalized
                  {activeBatch.stats.processing_images > 0 ? ` • ${activeBatch.stats.processing_images} processing` : ''}
                  {activeBatch.stats.pending_images > 0 ? ` • ${activeBatch.stats.pending_images} pending` : ''}
                </span>
                <span className="font-mono text-[#00D5FF]">{activeBatch.progress_pct.toFixed(1)}%</span>
              </div>
              <div className="w-full h-2.5 rounded-full bg-[#061522] overflow-hidden border border-[#075985]/40">
                <div
                  className="h-full bg-gradient-to-r from-[#00D5FF] to-[#00E0B8] transition-all duration-300"
                  style={{ width: `${Math.min(100, Math.max(0, activeBatch.progress_pct))}%` }}
                />
              </div>
            </div>

            {activeBatch.status === 'completed' && (
              <SuccessBanner
                message={`Batch completed: ${activeBatch.stats.successful_images}/${activeBatch.stats.total_images} images succeeded (${activeBatch.stats.total_detections} total detections).`}
              />
            )}
            {activeBatch.status === 'partial_failed' && (
              <div className="rounded-xl bg-[#F59E0B]/10 border border-[#F59E0B]/35 px-4 py-3 text-xs text-[#FDE68A] flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-[#F59E0B] shrink-0" />
                <span>
                  Partial completion: {activeBatch.stats.successful_images} succeeded and {activeBatch.stats.failed_images} failed. Aggregate statistics reflect only successful images.
                </span>
              </div>
            )}
          </div>

          {/* Aggregate Statistics Cards + Chart */}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-3">
            {[
              { label: 'Total Images', value: activeBatch.stats.total_images, tone: 'text-[#EAF6FF]' },
              { label: 'Successful', value: activeBatch.stats.successful_images, tone: 'text-[#35D07F]' },
              { label: 'Failed / Canc.', value: activeBatch.stats.failed_images + activeBatch.stats.cancelled_images, tone: 'text-[#FF5C68]' },
              { label: 'Total Detections', value: activeBatch.stats.total_detections, tone: 'text-[#00D5FF]' },
              { label: 'Classes Found', value: activeBatch.stats.total_classes, tone: 'text-[#00E0B8]' },
              { label: 'Avg Confidence', value: `${(activeBatch.stats.average_confidence * 100).toFixed(1)}%`, tone: 'text-[#EAF6FF]' },
              { label: 'Top Class', value: activeBatch.stats.most_common_class ?? 'None', tone: 'text-[#00D5FF]' },
              { label: 'Waste Items', value: activeBatch.stats.waste_detections, tone: 'text-[#F59E0B]' },
            ].map((kpi) => (
              <div key={kpi.label} className="glass-panel rounded-xl p-3">
                <p className="text-[11px] text-[#9DB7C9]">{kpi.label}</p>
                <p className={`text-lg font-semibold mt-0.5 truncate ${kpi.tone}`}>{kpi.value}</p>
              </div>
            ))}
          </div>

          {(Object.keys(activeBatch.stats.category_counts).length > 0 || classChartData.length > 0) && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="glass-panel rounded-2xl p-5 space-y-3">
                <h3 className="text-sm font-semibold text-[#EAF6FF]">Category Distribution (Successful Images)</h3>
                <div className="space-y-2">
                  {Object.entries(activeBatch.stats.category_counts).map(([cat, cnt]) => (
                    <div key={cat} className="glass-subtle rounded-xl px-3 py-2 flex items-center justify-between text-xs">
                      <span className="text-[#EAF6FF]">{cat}</span>
                      <span className="font-mono text-[#00D5FF] font-semibold">{cnt}</span>
                    </div>
                  ))}
                </div>
                <p className="text-[11px] text-[#9DB7C9]">
                  Avg processing time: {activeBatch.stats.avg_processing_time_ms.toFixed(0)} ms/image • Total:{' '}
                  {(activeBatch.stats.total_processing_time_ms / 1000).toFixed(2)}s
                </p>
              </div>

              <div className="lg:col-span-2 glass-panel rounded-2xl p-5 space-y-3">
                <h3 className="text-sm font-semibold text-[#EAF6FF]">Aggregate Class Counts</h3>
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={classChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#07598544" />
                      <XAxis dataKey="name" stroke="#9DB7C9" fontSize={11} />
                      <YAxis stroke="#9DB7C9" fontSize={11} allowDecimals={false} />
                      <Tooltip
                        contentStyle={{ backgroundColor: '#061522', borderColor: '#075985', borderRadius: 12, fontSize: 12 }}
                      />
                      <Bar dataKey="count" fill="#00D5FF" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          )}

          {/* Processing Queue Table */}
          <div className="glass-panel rounded-2xl overflow-hidden">
            <div className="px-5 py-3.5 border-b border-[#075985]/40 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-[#EAF6FF]">Processing Queue</h3>
              <span className="text-xs text-[#9DB7C9]">{activeBatch.items.length} item(s)</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#082A40] text-[#9DB7C9] uppercase">
                  <tr>
                    <th className="px-4 py-2.5">#</th>
                    <th className="px-4 py-2.5">Preview</th>
                    <th className="px-4 py-2.5">Filename</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5">Detections</th>
                    <th className="px-4 py-2.5">Avg Conf</th>
                    <th className="px-4 py-2.5">Time</th>
                    <th className="px-4 py-2.5">Notes / Error</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#075985]/35">
                  {activeBatch.items.map((it) => (
                    <tr key={it.id} className="hover:bg-[#082A40]/35">
                      <td className="px-4 py-2.5 font-mono text-[#9DB7C9]">{it.item_index + 1}</td>
                      <td className="px-4 py-2.5">
                        {it.processed_url || it.original_url ? (
                          <img
                            src={resolveMediaUrl(it.processed_url || it.original_url)}
                            alt={it.filename}
                            className="w-10 h-10 rounded-lg object-cover bg-[#061522]"
                          />
                        ) : (
                          <div className="w-10 h-10 rounded-lg bg-[#061522] flex items-center justify-center text-[#9DB7C9]">
                            —
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-2.5 font-medium text-[#EAF6FF] max-w-[180px] truncate">
                        {it.filename}
                        <span className="block text-[10px] text-[#9DB7C9]">{formatBytes(it.file_size_bytes)}</span>
                      </td>
                      <td className="px-4 py-2.5">
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border capitalize ${statusBadgeClasses(
                            it.status,
                          )}`}
                        >
                          {it.status === 'processing' && <Loader2 className="w-3 h-3 animate-spin" />}
                          {it.status === 'completed' && <CheckCircle2 className="w-3 h-3" />}
                          {it.status === 'pending' && <Clock className="w-3 h-3" />}
                          {it.status === 'failed' && <XCircle className="w-3 h-3" />}
                          {it.status}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#EAF6FF]">
                        {it.status === 'completed' ? it.total_detections : '—'}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#00E0B8]">
                        {it.status === 'completed' ? `${(it.avg_confidence * 100).toFixed(1)}%` : '—'}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#9DB7C9]">
                        {it.processing_time_ms > 0 ? `${it.processing_time_ms.toFixed(0)} ms` : '—'}
                      </td>
                      <td className="px-4 py-2.5 max-w-[260px]">
                        {it.error_message ? (
                          <span className="text-[#FF5C68]">{it.error_message}</span>
                        ) : it.duplicate_of_record ? (
                          <span className="text-[#00E0B8]">Duplicate image — reused batch record</span>
                        ) : it.status === 'completed' ? (
                          <span className="text-[#9DB7C9] truncate block">{Object.keys(it.class_counts).join(', ') || 'No detections'}</span>
                        ) : (
                          <span className="text-[#9DB7C9]">Waiting in queue</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Search, Filter, Sort Controls for Batch Gallery */}
          <div className="glass-panel rounded-2xl p-4 flex flex-wrap items-center gap-3">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="w-4 h-4 text-[#9DB7C9] absolute left-3 top-2.5" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search filename, class, or summary..."
                className="w-full pl-9 pr-3 py-2 rounded-xl bg-[#061522] border border-[#075985] text-xs text-[#EAF6FF]"
              />
            </div>
            <div className="flex items-center gap-2">
              <Filter className="w-4 h-4 text-[#9DB7C9]" />
              <select
                value={filterMode}
                onChange={(e) => setFilterMode(e.target.value as GalleryFilter)}
                aria-label="Filter batch gallery"
                className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-xs text-[#EAF6FF]"
              >
                <option value="all">All Items ({activeBatch.items.length})</option>
                <option value="completed">Completed Only</option>
                <option value="failed">Failed / Cancelled</option>
                <option value="with_detections">With Detections</option>
                <option value="no_detections">Zero Detections</option>
                <option value="waste">Contains Waste</option>
              </select>
            </div>
            <select
              value={sortMode}
              onChange={(e) => setSortMode(e.target.value as GallerySort)}
              aria-label="Sort batch gallery"
              className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-xs text-[#EAF6FF]"
            >
              <option value="order">Sort: Queue Order</option>
              <option value="detections_desc">Sort: Most Detections</option>
              <option value="confidence_desc">Sort: Highest Confidence</option>
              <option value="time_desc">Sort: Longest Time</option>
              <option value="filename_asc">Sort: Filename (A–Z)</option>
            </select>
          </div>

          {/* Batch Gallery Cards */}
          {filteredItems.length === 0 ? (
            <EmptyState
              icon={<Layers className="w-7 h-7" />}
              title="No Matching Batch Items"
              description="Adjust your search query or gallery filter."
            />
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {filteredItems.map((item) => (
                <div key={item.id} className="glass-panel rounded-2xl p-4 space-y-3 flex flex-col justify-between">
                  <div className="space-y-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium text-[#EAF6FF] truncate" title={item.filename}>
                        {item.filename}
                      </span>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] border capitalize shrink-0 ${statusBadgeClasses(
                          item.status,
                        )}`}
                      >
                        {item.status}
                      </span>
                    </div>

                    {(item.processed_url || item.original_url) && (
                      <img
                        src={resolveMediaUrl(item.processed_url || item.original_url)}
                        alt={item.filename}
                        className="w-full h-44 object-cover rounded-xl bg-[#061522]"
                      />
                    )}

                    {item.status === 'completed' ? (
                      <>
                        <div className="flex flex-wrap items-center gap-2 text-xs text-[#9DB7C9]">
                          <span className="text-[#00D5FF] font-semibold">{item.total_detections} detections</span>
                          <span>•</span>
                          <span>{(item.avg_confidence * 100).toFixed(1)}% conf</span>
                          <span>•</span>
                          <span>{item.processing_time_ms.toFixed(0)} ms</span>
                        </div>
                        <div className="flex flex-wrap gap-1">
                          {Object.entries(item.class_counts).map(([cls, cnt]) => (
                            <span
                              key={cls}
                              className="px-2 py-0.5 rounded-md bg-[#082A40] text-[#EAF6FF] text-[11px]"
                            >
                              {cls}: {cnt}
                            </span>
                          ))}
                          {Object.keys(item.class_counts).length === 0 && (
                            <span className="text-[11px] text-[#9DB7C9]">No objects above threshold</span>
                          )}
                        </div>
                        {item.scene_summary && (
                          <p className="text-[11px] text-[#9DB7C9] line-clamp-2">{item.scene_summary}</p>
                        )}
                      </>
                    ) : (
                      <p className="text-xs text-[#FF5C68]">{item.error_message || `Item status: ${item.status}`}</p>
                    )}
                  </div>

                  {item.status === 'completed' && item.record_id && (
                    <div className="pt-2 border-t border-[#075985]/35 flex items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => setInspectedItem(item)}
                        className="px-2.5 py-1.5 rounded-lg bg-[#00D5FF]/15 hover:bg-[#00D5FF]/25 text-[#00D5FF] text-xs font-medium flex items-center gap-1.5 cursor-pointer"
                      >
                        <Eye className="w-3.5 h-3.5" />
                        Inspect
                      </button>
                      <div className="flex items-center gap-1.5">
                        {item.processed_url && (
                          <a
                            href={resolveMediaUrl(item.processed_url)}
                            download={`annotated_${item.filename}`}
                            title="Download Annotated Image"
                            className="p-1.5 rounded-lg bg-[#075985]/40 hover:bg-[#075985] text-[#EAF6FF]"
                          >
                            <Download className="w-3.5 h-3.5" />
                          </a>
                        )}
                        <a
                          href={api.exportCsvUrl(item.record_id)}
                          title="Download Individual CSV Inventory"
                          className="p-1.5 rounded-lg bg-[#075985]/40 hover:bg-[#075985] text-[#00E0B8]"
                        >
                          <FileSpreadsheet className="w-3.5 h-3.5" />
                        </a>
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* Detailed Item Result Viewer */}
          {inspectedItem && (
            <div className="glass-panel rounded-2xl p-6 space-y-4 border border-[#00D5FF]/40">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="text-lg font-semibold text-[#EAF6FF]">
                    Detailed Result: {inspectedItem.filename}
                  </h3>
                  <p className="text-xs text-[#9DB7C9]">
                    {inspectedItem.width_px}×{inspectedItem.height_px}px • {inspectedItem.total_detections} detections •{' '}
                    {inspectedItem.processing_time_ms.toFixed(0)} ms
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {inspectedItem.record_id && (
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedRecordId(inspectedItem.record_id ?? null);
                        setActivePage('image-detection');
                      }}
                      className="px-3 py-1.5 rounded-lg bg-[#075985]/50 hover:bg-[#075985] text-[#EAF6FF] text-xs flex items-center gap-1.5 cursor-pointer"
                    >
                      <ExternalLink className="w-3.5 h-3.5" />
                      Open in Image Analyzer
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setInspectedItem(null)}
                    className="p-1.5 rounded-lg text-[#9DB7C9] hover:text-[#EAF6FF] cursor-pointer"
                    aria-label="Close detail viewer"
                  >
                    <X className="w-5 h-5" />
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {inspectedItem.original_url && (
                  <div>
                    <p className="text-xs text-[#9DB7C9] mb-1">Original Image</p>
                    <img
                      src={resolveMediaUrl(inspectedItem.original_url)}
                      alt={`Original ${inspectedItem.filename}`}
                      className="w-full max-h-80 object-contain rounded-xl bg-[#061522]"
                    />
                  </div>
                )}
                {inspectedItem.processed_url && (
                  <div>
                    <p className="text-xs text-[#9DB7C9] mb-1">Annotated Detections</p>
                    <img
                      src={resolveMediaUrl(inspectedItem.processed_url)}
                      alt={`Annotated ${inspectedItem.filename}`}
                      className="w-full max-h-80 object-contain rounded-xl bg-[#061522]"
                    />
                  </div>
                )}
              </div>

              {inspectedItem.scene_summary && (
                <div className="glass-subtle rounded-xl p-3 text-xs text-[#EAF6FF]">
                  <span className="font-semibold text-[#00D5FF]">Scene Summary: </span>
                  {inspectedItem.scene_summary}
                </div>
              )}

              <DetectionTable items={inspectedItem.items} />
            </div>
          )}
        </div>
      )}

      {/* 3. Persisted Batch Sessions (Reopen from History) */}
      <div className="glass-panel rounded-2xl p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-[#EAF6FF] flex items-center gap-2">
            <FolderOpen className="w-4 h-4 text-[#00D5FF]" />
            Saved Batch Sessions ({savedBatches.length})
          </h2>
          <button
            type="button"
            onClick={() => void refreshSavedBatches()}
            disabled={loadingBatches}
            className="text-xs text-[#00D5FF] hover:underline flex items-center gap-1 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingBatches ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>

        {savedBatches.length === 0 ? (
          <p className="text-xs text-[#9DB7C9]">
            No persisted batch sessions yet. Run a batch above to save structured batch analytics and exports.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#082A40] text-[#9DB7C9] uppercase">
                <tr>
                  <th className="px-3 py-2">Batch Name</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Images</th>
                  <th className="px-3 py-2">Detections</th>
                  <th className="px-3 py-2">Waste</th>
                  <th className="px-3 py-2">Created</th>
                  <th className="px-3 py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#075985]/35">
                {savedBatches.map((b) => (
                  <tr key={b.id} className="hover:bg-[#082A40]/35">
                    <td className="px-3 py-2 font-medium text-[#EAF6FF]">{b.name}</td>
                    <td className="px-3 py-2">
                      <span className={`px-2 py-0.5 rounded-full border capitalize ${statusBadgeClasses(b.status)}`}>
                        {b.status.replace('_', ' ')}
                      </span>
                    </td>
                    <td className="px-3 py-2 font-mono">
                      {b.completed_count}/{b.total_files}
                      {b.failed_count > 0 ? ` (${b.failed_count} failed)` : ''}
                    </td>
                    <td className="px-3 py-2 font-mono text-[#00D5FF]">{b.total_detections}</td>
                    <td className="px-3 py-2 font-mono text-[#F59E0B]">{b.waste_detections}</td>
                    <td className="px-3 py-2 text-[#9DB7C9]">{new Date(b.created_at).toLocaleString()}</td>
                    <td className="px-3 py-2 text-right">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => void loadBatchById(b.id)}
                          className="px-2.5 py-1 rounded-lg bg-[#00D5FF]/15 hover:bg-[#00D5FF]/30 text-[#00D5FF] font-medium cursor-pointer"
                        >
                          Reopen
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleDeleteSavedBatch(b.id)}
                          title="Delete batch session"
                          className="p-1.5 rounded-lg bg-[#FF5C68]/15 hover:bg-[#FF5C68]/35 text-[#FF5C68] cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
