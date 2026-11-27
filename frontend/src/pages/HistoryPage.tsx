import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Crosshair,
  Download,
  Eraser,
  ExternalLink,
  Eye,
  FileJson,
  FileSpreadsheet,
  Filter,
  History,
  Layers,
  RotateCcw,
  Search,
  Trash2,
  Video,
  X,
} from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, resolveMediaUrl } from '../services/api';
import type { DetectionRecordResponse, ExplorerDetectionRow, HistoryFilterOptions, HistoryListItem } from '../types/api';
import { useApp } from '../context/AppContext';
import { PageHeader } from '../components/layout/PageHeader';
import { DetectionTable } from '../components/common/DetectionTable';
import { DetectionViewer } from '../components/common/DetectionViewer';
import { EmptyState, ErrorBanner, LoadingSkeleton, SuccessBanner } from '../components/common/StatusStates';

const PAGE_SIZE = 15;

export const HistoryPage: React.FC = () => {
  const { setActivePage, setSelectedRecordId, setSelectedBatchId } = useApp();
  const [viewTab, setViewTab] = useState<'sessions' | 'explorer'>('sessions');
  const [records, setRecords] = useState<HistoryListItem[]>([]);
  const [filterOptions, setFilterOptions] = useState<HistoryFilterOptions>({
    available_classes: [],
    available_categories: [],
    available_batches: [],
  });
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);

  // Search & filters (Sessions)
  const [search, setSearch] = useState('');
  const [mediaFilter, setMediaFilter] = useState('');
  const [sessionScope, setSessionScope] = useState<'all' | 'standalone' | 'batch'>('all');
  const [batchIdFilter, setBatchIdFilter] = useState('');
  const [classFilter, setClassFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'completed' | 'enhanced'>('all');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [minConfPct, setMinConfPct] = useState(0);
  const [maxConfPct, setMaxConfPct] = useState(100);
  const [minDetections, setMinDetections] = useState('');
  const [sortBy, setSortBy] = useState<'date' | 'filename' | 'detections' | 'confidence' | 'processing_time'>('date');
  const [sortOrder, setSortOrder] = useState<'asc' | 'desc'>('desc');

  // Smart Object Explorer state (Cross-session detections)
  const [expSearch, setExpSearch] = useState('');
  const [expCategory, setExpCategory] = useState('');
  const [expClass, setExpClass] = useState('');
  const [expSizeBucket, setExpSizeBucket] = useState<'' | 'small' | 'medium' | 'large'>('');
  const [expRegion, setExpRegion] = useState('');
  const [expMediaType, setExpMediaType] = useState<'' | 'image' | 'video'>('');
  const [expTrackId, setExpTrackId] = useState('');
  const [expMinConfPct, setExpMinConfPct] = useState(0);
  const [expMaxConfPct, setExpMaxConfPct] = useState(100);
  const [expSortBy, setExpSortBy] = useState<'id' | 'confidence' | 'object_name' | 'area' | 'width' | 'height' | 'position' | 'timestamp'>('confidence');
  const [expSortOrder, setExpSortOrder] = useState<'asc' | 'desc'>('desc');
  const [expOffset, setExpOffset] = useState(0);
  const [expTotal, setExpTotal] = useState(0);
  const [expItems, setExpItems] = useState<ExplorerDetectionRow[]>([]);
  const [expOptions, setExpOptions] = useState<{ classes: string[]; categories: string[]; regions: string[] }>({
    classes: [],
    categories: [],
    regions: [],
  });
  const [expLoading, setExpLoading] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<DetectionRecordResponse | null>(null);
  const [highlightedDetectionId, setHighlightedDetectionId] = useState<number | null>(null);

  // Multi-select & delete confirmation state
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [confirmDeleteIds, setConfirmDeleteIds] = useState<string[] | null>(null);
  const [deleteMediaFiles, setDeleteMediaFiles] = useState(true);
  const [deleting, setDeleting] = useState(false);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getHistory({
        media_type: mediaFilter || undefined,
        session_scope: sessionScope,
        batch_id: batchIdFilter || undefined,
        class_name: classFilter || undefined,
        category: categoryFilter || undefined,
        search: search || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        min_confidence: minConfPct > 0 ? minConfPct / 100 : undefined,
        max_confidence: maxConfPct < 100 ? maxConfPct / 100 : undefined,
        min_detections: minDetections !== '' ? Math.max(0, Number(minDetections) || 0) : undefined,
        status: statusFilter,
        sort_by: sortBy,
        sort_order: sortOrder,
        limit: PAGE_SIZE,
        offset,
      });
      setRecords(res.records);
      setTotal(res.total);
      if (res.filter_options) {
        setFilterOptions(res.filter_options);
      }
      setSelectedIds((prev) => prev.filter((id) => res.records.some((r) => r.id === id)));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch history.');
    } finally {
      setLoading(false);
    }
  }, [
    mediaFilter,
    sessionScope,
    batchIdFilter,
    classFilter,
    categoryFilter,
    search,
    startDate,
    endDate,
    minConfPct,
    maxConfPct,
    minDetections,
    statusFilter,
    sortBy,
    sortOrder,
    offset,
  ]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  const explorerQueryParams = useMemo(() => {
    const parsedTrack = Number(expTrackId.trim().replace(/^#/, ''));
    return {
      search: expSearch || undefined,
      category: expCategory || undefined,
      class_name: expClass || undefined,
      size_bucket: expSizeBucket || undefined,
      region: expRegion || undefined,
      media_type: expMediaType || undefined,
      track_id: expTrackId.trim() && Number.isInteger(parsedTrack) && parsedTrack > 0 ? parsedTrack : undefined,
      min_confidence: expMinConfPct > 0 ? expMinConfPct / 100 : undefined,
      max_confidence: expMaxConfPct < 100 ? expMaxConfPct / 100 : undefined,
      sort_by: expSortBy,
      sort_order: expSortOrder,
    };
  }, [
    expSearch,
    expCategory,
    expClass,
    expSizeBucket,
    expRegion,
    expMediaType,
    expTrackId,
    expMinConfPct,
    expMaxConfPct,
    expSortBy,
    expSortOrder,
  ]);

  const loadExplorer = useCallback(async () => {
    if (viewTab !== 'explorer') return;
    setExpLoading(true);
    setError(null);
    try {
      const res = await api.getExplorerDetections({
        ...explorerQueryParams,
        limit: PAGE_SIZE,
        offset: expOffset,
      });
      setExpItems(res.items);
      setExpTotal(res.total);
      setExpOptions({
        classes: res.available_classes,
        categories: res.available_categories,
        regions: res.available_regions,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load object explorer detections.');
    } finally {
      setExpLoading(false);
    }
  }, [viewTab, explorerQueryParams, expOffset]);

  useEffect(() => {
    void loadExplorer();
  }, [loadExplorer]);

  const resetAllFilters = () => {
    setOffset(0);
    setSearch('');
    setMediaFilter('');
    setSessionScope('all');
    setBatchIdFilter('');
    setClassFilter('');
    setCategoryFilter('');
    setStatusFilter('all');
    setStartDate('');
    setEndDate('');
    setMinConfPct(0);
    setMaxConfPct(100);
    setMinDetections('');
    setSortBy('date');
    setSortOrder('desc');
  };

  const handleInspect = async (id: string, focusDetectionId: number | null = null) => {
    setError(null);
    try {
      const detail = await api.getRecord(id);
      setSelectedDetail(detail);
      setHighlightedDetectionId(focusDetectionId);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load saved record details.');
    }
  };

  const toggleRowSelection = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const allOnPageSelected = records.length > 0 && records.every((r) => selectedIds.includes(r.id));
  const toggleSelectAllOnPage = () => {
    if (allOnPageSelected) {
      setSelectedIds([]);
    } else {
      setSelectedIds(records.map((r) => r.id));
    }
  };

  const executeConfirmedDelete = async () => {
    if (!confirmDeleteIds || confirmDeleteIds.length === 0) return;
    setDeleting(true);
    setError(null);
    setNotice(null);
    try {
      if (confirmDeleteIds.length === 1) {
        const res = await api.deleteRecord(confirmDeleteIds[0], deleteMediaFiles);
        if (selectedDetail?.id === confirmDeleteIds[0]) setSelectedDetail(null);
        setNotice(`Deleted 1 record (${res.media_files_removed} associated media file(s) removed). Analytics updated.`);
      } else {
        const res = await api.bulkDeleteHistory(confirmDeleteIds, deleteMediaFiles);
        if (selectedDetail && res.deleted_ids.includes(selectedDetail.id)) setSelectedDetail(null);
        setNotice(
          `Deleted ${res.deleted_count} record(s) (${res.media_files_removed} associated media file(s) removed). Analytics updated.`,
        );
      }
      setSelectedIds((prev) => prev.filter((id) => !confirmDeleteIds.includes(id)));
      setConfirmDeleteIds(null);
      await loadHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete selected records.');
    } finally {
      setDeleting(false);
    }
  };

  const handleCleanupOrphans = async () => {
    setError(null);
    try {
      const res = await api.cleanupOrphanedMedia();
      setNotice(`Storage cleanup complete: ${res.orphaned_files_removed} unreferenced temporary/orphaned file(s) removed.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to clean temporary storage.');
    }
  };

  const detailChartData = useMemo(() => {
    if (!selectedDetail) return [];
    return Object.entries(selectedDetail.class_counts || {}).map(([name, count]) => ({
      name,
      count,
    }));
  }, [selectedDetail]);

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Detection History & Record Management"
        subtitle={`Persistent SQLite archive (${total} matching records). Search, filter, sort, inspect saved outputs without rerunning inference, or safely remove records.`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {selectedIds.length > 0 && (
              <button
                type="button"
                onClick={() => setConfirmDeleteIds(selectedIds)}
                className="px-3.5 py-2 rounded-xl bg-[#FF5C68]/20 hover:bg-[#FF5C68]/35 border border-[#FF5C68]/45 text-[#FF5C68] text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Delete Selected ({selectedIds.length})
              </button>
            )}
            <button
              type="button"
              onClick={() => void handleCleanupOrphans()}
              className="px-3.5 py-2 rounded-xl bg-[#082A40] border border-[#075985] hover:bg-[#075985]/60 text-[#EAF6FF] text-xs font-medium flex items-center gap-1.5 cursor-pointer"
              title="Clean unreferenced temporary/orphaned media files from storage"
            >
              <Eraser className="w-3.5 h-3.5 text-[#00E0B8]" />
              Clean Orphan Files
            </button>
          </div>
        }
      />

      {error && <ErrorBanner message={error} onRetry={() => void loadHistory()} />}
      {notice && <SuccessBanner message={notice} />}

      {/* Mode Switcher: Session History vs Smart Object Explorer */}
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setViewTab('sessions')}
          className={`px-4 py-2 rounded-xl text-xs font-semibold inline-flex items-center gap-2 border cursor-pointer ${
            viewTab === 'sessions'
              ? 'bg-[#00D5FF] text-[#061522] border-[#00D5FF]'
              : 'bg-[#082A40] text-[#9DB7C9] border-[#075985] hover:text-[#EAF6FF]'
          }`}
        >
          <History className="w-3.5 h-3.5" />
          Session History ({total})
        </button>
        <button
          type="button"
          onClick={() => setViewTab('explorer')}
          className={`px-4 py-2 rounded-xl text-xs font-semibold inline-flex items-center gap-2 border cursor-pointer ${
            viewTab === 'explorer'
              ? 'bg-[#00D5FF] text-[#061522] border-[#00D5FF]'
              : 'bg-[#082A40] text-[#9DB7C9] border-[#075985] hover:text-[#EAF6FF]'
          }`}
        >
          <Crosshair className="w-3.5 h-3.5" />
          Smart Object Explorer
        </button>
      </div>

      {viewTab === 'explorer' && (
        <div className="space-y-4">
          <div className="glass-panel rounded-2xl p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs font-semibold uppercase tracking-wider text-[#00D5FF]">
                Cross-Session Object Explorer ({expTotal} matching detection(s))
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <a
                  href={api.explorerExportCsvUrl(explorerQueryParams)}
                  className="px-3 py-1.5 rounded-xl bg-[#00D5FF] text-[#061522] text-xs font-semibold inline-flex items-center gap-1.5"
                >
                  <Download className="w-3.5 h-3.5" />
                  Export Filtered Objects CSV ({expTotal})
                </a>
                <button
                  type="button"
                  onClick={() => {
                    setExpOffset(0);
                    setExpSearch('');
                    setExpCategory('');
                    setExpClass('');
                    setExpSizeBucket('');
                    setExpRegion('');
                    setExpMediaType('');
                    setExpTrackId('');
                    setExpMinConfPct(0);
                    setExpMaxConfPct(100);
                    setExpSortBy('confidence');
                    setExpSortOrder('desc');
                  }}
                  className="text-xs text-[#9DB7C9] hover:text-[#00D5FF] inline-flex items-center gap-1 cursor-pointer"
                >
                  <RotateCcw className="w-3 h-3" /> Reset
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
              <div className="relative lg:col-span-2">
                <Search className="w-4 h-4 text-[#9DB7C9] absolute left-3 top-2.5" />
                <input
                  type="text"
                  placeholder="Search object, class, category, filename, #ID, #track..."
                  value={expSearch}
                  onChange={(e) => {
                    setExpOffset(0);
                    setExpSearch(e.target.value);
                  }}
                  className="w-full pl-9 pr-3 py-2 rounded-xl bg-[#061522] border border-[#075985] text-[#EAF6FF]"
                />
              </div>
              <select
                aria-label="Explorer Category"
                value={expCategory}
                onChange={(e) => {
                  setExpOffset(0);
                  setExpCategory(e.target.value);
                }}
                className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
              >
                <option value="">All Categories</option>
                {expOptions.categories.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              <select
                aria-label="Explorer Class"
                value={expClass}
                onChange={(e) => {
                  setExpOffset(0);
                  setExpClass(e.target.value);
                }}
                className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
              >
                <option value="">All Classes</option>
                {expOptions.classes.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              <select
                aria-label="Explorer Media Type"
                value={expMediaType}
                onChange={(e) => {
                  setExpOffset(0);
                  setExpMediaType(e.target.value as '' | 'image' | 'video');
                }}
                className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
              >
                <option value="">All Media (Image & Video)</option>
                <option value="image">Images Only</option>
                <option value="video">Videos Only</option>
              </select>

              <select
                aria-label="Explorer Size Bucket"
                value={expSizeBucket}
                onChange={(e) => {
                  setExpOffset(0);
                  setExpSizeBucket(e.target.value as '' | 'small' | 'medium' | 'large');
                }}
                className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
              >
                <option value="">All Object Sizes</option>
                <option value="small">Small (&lt; 1% image area)</option>
                <option value="medium">Medium (1% – 5%)</option>
                <option value="large">Large (&gt; 5% image area)</option>
              </select>
              <select
                aria-label="Explorer Region"
                value={expRegion}
                onChange={(e) => {
                  setExpOffset(0);
                  setExpRegion(e.target.value);
                }}
                className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
              >
                <option value="">All Spatial Regions</option>
                {expOptions.regions.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
              <input
                type="text"
                aria-label="Explorer Track ID"
                placeholder="Track ID (e.g. 1)"
                value={expTrackId}
                onChange={(e) => {
                  setExpOffset(0);
                  setExpTrackId(e.target.value);
                }}
                className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
              />
              <div className="flex items-center gap-1.5">
                <input
                  type="number"
                  aria-label="Explorer Min Confidence"
                  min={0}
                  max={100}
                  value={expMinConfPct}
                  onChange={(e) => {
                    setExpOffset(0);
                    setExpMinConfPct(Math.max(0, Math.min(100, Number(e.target.value) || 0)));
                  }}
                  className="w-1/2 rounded-xl bg-[#061522] border border-[#075985] px-2 py-2 text-[#EAF6FF]"
                />
                <input
                  type="number"
                  aria-label="Explorer Max Confidence"
                  min={0}
                  max={100}
                  value={expMaxConfPct}
                  onChange={(e) => {
                    setExpOffset(0);
                    setExpMaxConfPct(Math.max(0, Math.min(100, Number(e.target.value) || 100)));
                  }}
                  className="w-1/2 rounded-xl bg-[#061522] border border-[#075985] px-2 py-2 text-[#EAF6FF]"
                />
              </div>
              <div className="flex items-center gap-1.5">
                <select
                  aria-label="Explorer Sort By"
                  value={expSortBy}
                  onChange={(e) => setExpSortBy(e.target.value as typeof expSortBy)}
                  className="w-2/3 rounded-xl bg-[#061522] border border-[#075985] px-2 py-2 text-[#EAF6FF]"
                >
                  <option value="confidence">Sort: Confidence</option>
                  <option value="object_name">Sort: Object Name</option>
                  <option value="area">Sort: Pixel Area</option>
                  <option value="width">Sort: Width</option>
                  <option value="height">Sort: Height</option>
                  <option value="position">Sort: Position</option>
                  <option value="timestamp">Sort: Timestamp</option>
                </select>
                <select
                  aria-label="Explorer Sort Order"
                  value={expSortOrder}
                  onChange={(e) => setExpSortOrder(e.target.value as 'asc' | 'desc')}
                  className="w-1/3 rounded-xl bg-[#061522] border border-[#075985] px-2 py-2 text-[#EAF6FF]"
                >
                  <option value="desc">Desc</option>
                  <option value="asc">Asc</option>
                </select>
              </div>
            </div>
          </div>

          {expLoading ? (
            <LoadingSkeleton lines={5} heightClass="h-12" />
          ) : expItems.length === 0 ? (
            <EmptyState
              icon={<Crosshair className="w-7 h-7" />}
              title="No Matching Objects Found"
              description="Adjust your object explorer filters or analyze new underwater media."
            />
          ) : (
            <div className="glass-panel rounded-2xl overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[#082A40] text-[#9DB7C9] uppercase">
                    <tr>
                      <th className="px-3 py-2.5">Det ID</th>
                      <th className="px-3 py-2.5">Object</th>
                      <th className="px-3 py-2.5">Category</th>
                      <th className="px-3 py-2.5">Conf</th>
                      <th className="px-3 py-2.5">Size / Area</th>
                      <th className="px-3 py-2.5">Region</th>
                      <th className="px-3 py-2.5">Media / Track</th>
                      <th className="px-3 py-2.5 text-right">Inspect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#075985]/35">
                    {expItems.map((obj) => (
                      <tr
                        key={obj.detection_id}
                        onClick={() => void handleInspect(obj.record_id, obj.detection_id)}
                        className={`hover:bg-[#082A40]/40 cursor-pointer ${
                          highlightedDetectionId === obj.detection_id ? 'bg-[#00D5FF]/15' : ''
                        }`}
                      >
                        <td className="px-3 py-2.5 font-mono text-[#00D5FF]">#{obj.detection_id}</td>
                        <td className="px-3 py-2.5 font-semibold text-[#EAF6FF]">{obj.class_name}</td>
                        <td className="px-3 py-2.5 text-[#9DB7C9]">{obj.category}</td>
                        <td className="px-3 py-2.5 font-mono text-[#00E0B8]">{(obj.confidence * 100).toFixed(1)}%</td>
                        <td className="px-3 py-2.5 font-mono text-[#EAF6FF]">
                          {Math.round(obj.measurements.width_px)}×{Math.round(obj.measurements.height_px)}px (
                          {obj.measurements.frame_coverage_pct.toFixed(2)}%)
                        </td>
                        <td className="px-3 py-2.5 text-[#9DB7C9]">{obj.measurements.relative_position}</td>
                        <td className="px-3 py-2.5 text-[#9DB7C9]">
                          <span className="text-[#EAF6FF] truncate block max-w-[160px]">{obj.media_filename}</span>
                          <span className="text-[10px]">
                            {obj.media_type}
                            {obj.timestamp_sec != null ? ` • t=${obj.timestamp_sec.toFixed(2)}s` : ''}
                            {obj.track_id != null ? ` • Track #${obj.track_id}` : ''}
                          </span>
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          <button
                            type="button"
                            onClick={(ev) => {
                              ev.stopPropagation();
                              void handleInspect(obj.record_id, obj.detection_id);
                            }}
                            className="px-2.5 py-1 rounded-lg bg-[#00D5FF]/15 hover:bg-[#00D5FF]/30 text-[#00D5FF] inline-flex items-center gap-1 cursor-pointer"
                          >
                            <Eye className="w-3.5 h-3.5" />
                            Focus
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="px-4 py-3 border-t border-[#075985]/35 flex items-center justify-between text-xs text-[#9DB7C9]">
                <span>
                  Showing {expOffset + 1}–{Math.min(expOffset + expItems.length, expTotal)} of {expTotal} object(s)
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={expOffset === 0}
                    onClick={() => setExpOffset((o) => Math.max(0, o - PAGE_SIZE))}
                    className="p-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-[#EAF6FF] disabled:opacity-40 cursor-pointer"
                  >
                    <ChevronLeft className="w-4 h-4" />
                  </button>
                  <button
                    type="button"
                    disabled={expOffset + PAGE_SIZE >= expTotal}
                    onClick={() => setExpOffset((o) => o + PAGE_SIZE)}
                    className="p-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-[#EAF6FF] disabled:opacity-40 cursor-pointer"
                  >
                    <ChevronRight className="w-4 h-4" />
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Search, Filters & Sort Toolbar */}
      {viewTab === 'sessions' && (
      <div className="glass-panel rounded-2xl p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#00D5FF]">
            <Filter className="w-3.5 h-3.5" />
            Search, Filters & Sorting
          </div>
          <button
            type="button"
            onClick={resetAllFilters}
            className="text-xs text-[#9DB7C9] hover:text-[#00D5FF] flex items-center gap-1 cursor-pointer"
          >
            <RotateCcw className="w-3 h-3" />
            Reset Filters
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
          <div className="relative lg:col-span-2">
            <Search className="w-4 h-4 text-[#9DB7C9] absolute left-3 top-2.5" />
            <input
              type="text"
              placeholder="Search filename..."
              value={search}
              onChange={(e) => {
                setOffset(0);
                setSearch(e.target.value);
              }}
              className="w-full pl-9 pr-3 py-2 rounded-xl bg-[#061522] border border-[#075985] text-[#EAF6FF] placeholder:text-[#9DB7C9]/60"
            />
          </div>

          <select
            aria-label="Filter by Media Type"
            value={mediaFilter}
            onChange={(e) => {
              setOffset(0);
              setMediaFilter(e.target.value);
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
          >
            <option value="">All Media Types</option>
            <option value="image">Images Only</option>
            <option value="video">Videos Only</option>
          </select>

          <select
            aria-label="Filter by Session Scope"
            value={sessionScope}
            onChange={(e) => {
              setOffset(0);
              setSessionScope(e.target.value as 'all' | 'standalone' | 'batch');
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
          >
            <option value="all">All Sessions</option>
            <option value="standalone">Standalone Sessions Only</option>
            <option value="batch">Batch Sessions Only</option>
          </select>

          <select
            aria-label="Filter by Status"
            value={statusFilter}
            onChange={(e) => {
              setOffset(0);
              setStatusFilter(e.target.value as 'all' | 'completed' | 'enhanced');
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
          >
            <option value="all">All Statuses</option>
            <option value="completed">Completed</option>
            <option value="enhanced">Enhanced Applied</option>
          </select>

          <select
            aria-label="Filter by Category"
            value={categoryFilter}
            onChange={(e) => {
              setOffset(0);
              setCategoryFilter(e.target.value);
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
          >
            <option value="">All Categories</option>
            {filterOptions.available_categories.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by Class"
            value={classFilter}
            onChange={(e) => {
              setOffset(0);
              setClassFilter(e.target.value);
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
          >
            <option value="">All Classes</option>
            {filterOptions.available_classes.map((cls) => (
              <option key={cls} value={cls}>
                {cls}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by Batch ID"
            value={batchIdFilter}
            onChange={(e) => {
              setOffset(0);
              setBatchIdFilter(e.target.value);
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
          >
            <option value="">Any Batch ID</option>
            <option value="standalone">No Batch (Standalone)</option>
            {filterOptions.available_batches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name} ({b.id.slice(0, 8)})
              </option>
            ))}
          </select>

          <input
            type="date"
            aria-label="Start Date"
            value={startDate}
            onChange={(e) => {
              setOffset(0);
              setStartDate(e.target.value);
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
          />

          <input
            type="date"
            aria-label="End Date"
            value={endDate}
            onChange={(e) => {
              setOffset(0);
              setEndDate(e.target.value);
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
          />

          <div className="flex items-center gap-1.5">
            <input
              type="number"
              aria-label="Min Confidence %"
              min={0}
              max={100}
              value={minConfPct}
              onChange={(e) => {
                setOffset(0);
                setMinConfPct(Math.max(0, Math.min(100, Number(e.target.value) || 0)));
              }}
              placeholder="Min %"
              className="w-1/2 rounded-xl bg-[#061522] border border-[#075985] px-2.5 py-2 text-[#EAF6FF]"
            />
            <input
              type="number"
              aria-label="Max Confidence %"
              min={0}
              max={100}
              value={maxConfPct}
              onChange={(e) => {
                setOffset(0);
                setMaxConfPct(Math.max(0, Math.min(100, Number(e.target.value) || 100)));
              }}
              placeholder="Max %"
              className="w-1/2 rounded-xl bg-[#061522] border border-[#075985] px-2.5 py-2 text-[#EAF6FF]"
            />
          </div>

          <input
            type="number"
            aria-label="Minimum Detections"
            min={0}
            value={minDetections}
            onChange={(e) => {
              setOffset(0);
              setMinDetections(e.target.value);
            }}
            placeholder="Min detections..."
            className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
          />

          <select
            aria-label="Sort Field"
            value={sortBy}
            onChange={(e) => {
              setOffset(0);
              setSortBy(e.target.value as typeof sortBy);
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
          >
            <option value="date">Sort: Date</option>
            <option value="filename">Sort: Filename</option>
            <option value="detections">Sort: Detections</option>
            <option value="confidence">Sort: Avg Confidence</option>
            <option value="processing_time">Sort: Runtime</option>
          </select>

          <select
            aria-label="Sort Direction"
            value={sortOrder}
            onChange={(e) => {
              setOffset(0);
              setSortOrder(e.target.value as 'asc' | 'desc');
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-2 text-[#EAF6FF]"
          >
            <option value="desc">Descending</option>
            <option value="asc">Ascending</option>
          </select>
        </div>
      </div>
      )}

      {/* History Table */}
      {viewTab === 'sessions' && (loading ? (
        <LoadingSkeleton lines={5} heightClass="h-14" />
      ) : records.length === 0 ? (
        <EmptyState
          icon={<History className="w-7 h-7" />}
          title="No Matching Records"
          description="No persisted analyses match your current filters. Run an image, video, or batch analysis or reset filters."
          action={
            <button
              onClick={() => setActivePage('image-detection')}
              className="px-4 py-2 rounded-xl bg-[#00D5FF] text-[#061522] font-semibold text-sm cursor-pointer"
            >
              Analyze Image
            </button>
          }
        />
      ) : (
        <div className="glass-panel rounded-2xl overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#082A40] text-[#9DB7C9] uppercase">
                <tr>
                  <th className="px-3 py-3 w-8">
                    <input
                      type="checkbox"
                      checked={allOnPageSelected}
                      onChange={toggleSelectAllOnPage}
                      aria-label="Select all records on page"
                      className="accent-[#00D5FF] cursor-pointer"
                    />
                  </th>
                  <th className="px-3 py-3">Thumb</th>
                  <th className="px-4 py-3">Filename</th>
                  <th className="px-3 py-3">Type</th>
                  <th className="px-3 py-3">Date</th>
                  <th className="px-3 py-3">Model</th>
                  <th className="px-3 py-3">Detections</th>
                  <th className="px-3 py-3">Avg Conf</th>
                  <th className="px-3 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#075985]/35">
                {records.map((rec) => (
                  <tr
                    key={rec.id}
                    className={`hover:bg-[#082A40]/40 ${selectedDetail?.id === rec.id ? 'bg-[#00D5FF]/10' : ''}`}
                  >
                    <td className="px-3 py-2.5">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(rec.id)}
                        onChange={() => toggleRowSelection(rec.id)}
                        aria-label={`Select ${rec.media_filename}`}
                        className="accent-[#00D5FF] cursor-pointer"
                      />
                    </td>
                    <td className="px-3 py-2.5">
                      {rec.processed_url && rec.media_type === 'image' ? (
                        <img
                          src={resolveMediaUrl(rec.processed_url)}
                          alt={rec.media_filename}
                          className="w-10 h-10 rounded-lg object-cover bg-[#061522]"
                        />
                      ) : (
                        <div className="w-10 h-10 rounded-lg bg-[#075985]/35 flex items-center justify-center text-[#00D5FF]">
                          <Video className="w-4 h-4" />
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-2.5 font-medium text-[#EAF6FF] max-w-[200px]">
                      <button
                        type="button"
                        onClick={() => void handleInspect(rec.id)}
                        className="text-left hover:text-[#00D5FF] truncate block w-full cursor-pointer"
                        title="Click to inspect saved record"
                      >
                        {rec.media_filename}
                      </button>
                      <div className="flex items-center gap-1.5 mt-0.5 text-[10px] text-[#9DB7C9]">
                        {rec.width_px && rec.height_px && <span>{rec.width_px}×{rec.height_px}</span>}
                        {rec.batch_id && (
                          <span className="px-1.5 py-0.2 rounded bg-[#00D5FF]/15 text-[#00D5FF]">Batch</span>
                        )}
                      </div>
                    </td>
                    <td className="px-3 py-2.5 capitalize text-[#00D5FF]">{rec.media_type}</td>
                    <td className="px-3 py-2.5 text-[#9DB7C9]">
                      {new Date(rec.upload_timestamp).toLocaleString()}
                    </td>
                    <td className="px-3 py-2.5 text-[#9DB7C9] max-w-[160px] truncate" title={rec.model_name}>
                      {rec.model_name}
                    </td>
                    <td className="px-3 py-2.5 font-mono text-[#EAF6FF]">
                      {rec.total_detections} ({rec.unique_classes_count} cls)
                    </td>
                    <td className="px-3 py-2.5 font-mono text-[#00E0B8]">
                      {(rec.avg_confidence * 100).toFixed(1)}%
                    </td>
                    <td className="px-3 py-2.5">
                      <span className="px-2 py-0.5 rounded-full bg-[#35D07F]/15 text-[#35D07F] border border-[#35D07F]/35">
                        {rec.status || (rec.enhanced_applied ? 'Enhanced' : 'Completed')}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => void handleInspect(rec.id)}
                          className="px-2 py-1.5 rounded-lg bg-[#075985]/40 hover:bg-[#075985] text-[#00D5FF] inline-flex items-center gap-1 cursor-pointer"
                          title="Inspect details"
                        >
                          <Eye className="w-3.5 h-3.5" />
                          Details
                        </button>
                        {rec.batch_id && (
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedBatchId(rec.batch_id ?? null);
                              setActivePage('batch-processing');
                            }}
                            className="p-1.5 rounded-lg bg-[#00D5FF]/15 hover:bg-[#00D5FF]/30 text-[#00D5FF] cursor-pointer"
                            title="Reopen Parent Batch Session"
                          >
                            <Layers className="w-3.5 h-3.5" />
                          </button>
                        )}
                        <a
                          href={api.exportCsvUrl(rec.id)}
                          className="p-1.5 rounded-lg bg-[#075985]/40 hover:bg-[#075985] text-[#00E0B8]"
                          title="Download CSV"
                        >
                          <FileSpreadsheet className="w-3.5 h-3.5" />
                        </a>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteIds([rec.id])}
                          className="p-1.5 rounded-lg bg-[#FF5C68]/15 hover:bg-[#FF5C68]/35 text-[#FF5C68] cursor-pointer"
                          title="Delete record"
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

          {/* Pagination Footer */}
          <div className="px-4 py-3 border-t border-[#075985]/35 flex items-center justify-between text-xs text-[#9DB7C9]">
            <span>
              Showing {offset + 1}–{Math.min(offset + records.length, total)} of {total} records
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={offset === 0}
                onClick={() => setOffset((o) => Math.max(0, o - PAGE_SIZE))}
                className="p-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-[#EAF6FF] disabled:opacity-40 cursor-pointer"
                aria-label="Previous history page"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <span>
                Page {currentPage} / {totalPages}
              </span>
              <button
                type="button"
                disabled={offset + PAGE_SIZE >= total}
                onClick={() => setOffset((o) => o + PAGE_SIZE)}
                className="p-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-[#EAF6FF] disabled:opacity-40 cursor-pointer"
                aria-label="Next history page"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      ))}

      {/* Saved Record Detailed Viewer (No auto re-inference) */}
      {selectedDetail && (
        <div className="glass-panel rounded-2xl p-6 space-y-5 border border-[#00D5FF]/35">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-[#EAF6FF]">
                Saved Analysis Details: {selectedDetail.media_filename}
              </h2>
              <p className="text-xs text-[#9DB7C9] mt-0.5">
                Record ID: <span className="font-mono text-[#EAF6FF]">{selectedDetail.id}</span> • Uploaded:{' '}
                {new Date(selectedDetail.upload_timestamp).toLocaleString()} • Model: {selectedDetail.model_name} (
                {selectedDetail.model_version}) • Runtime: {selectedDetail.processing_time_ms.toFixed(0)} ms
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  setSelectedRecordId(selectedDetail.id);
                  setActivePage(selectedDetail.media_type === 'video' ? 'video-detection' : 'image-detection');
                }}
                className="px-3 py-1.5 rounded-lg bg-[#075985]/45 hover:bg-[#075985] text-[#EAF6FF] text-xs inline-flex items-center gap-1.5 cursor-pointer"
              >
                <ExternalLink className="w-3.5 h-3.5" />
                Open in {selectedDetail.media_type === 'video' ? 'Video' : 'Image'} Analyzer
              </button>
              <a
                href={api.exportCsvUrl(selectedDetail.id)}
                className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-[#00E0B8] text-xs inline-flex items-center gap-1.5"
              >
                <FileSpreadsheet className="w-3.5 h-3.5" />
                CSV
              </a>
              <a
                href={api.exportJsonUrl(selectedDetail.id)}
                className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-[#00D5FF] text-xs inline-flex items-center gap-1.5"
              >
                <FileJson className="w-3.5 h-3.5" />
                JSON
              </a>
              <button
                type="button"
                onClick={() => setSelectedDetail(null)}
                className="p-1.5 rounded-lg text-[#9DB7C9] hover:text-[#EAF6FF] cursor-pointer"
                aria-label="Close detail view"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
          </div>

          {/* Processing & Model Info Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
            <div className="glass-subtle rounded-xl p-3">
              <span className="text-[#9DB7C9]">Dimensions / Duration</span>
              <p className="font-semibold text-[#EAF6FF] mt-0.5">
                {selectedDetail.width_px}×{selectedDetail.height_px}px
                {selectedDetail.video_duration_sec ? ` • ${selectedDetail.video_duration_sec.toFixed(1)}s` : ''}
              </p>
            </div>
            <div className="glass-subtle rounded-xl p-3">
              <span className="text-[#9DB7C9]">Detections / Classes</span>
              <p className="font-semibold text-[#00D5FF] mt-0.5">
                {selectedDetail.total_detections} objects ({selectedDetail.unique_classes_count} classes)
              </p>
            </div>
            <div className="glass-subtle rounded-xl p-3">
              <span className="text-[#9DB7C9]">Mean Confidence</span>
              <p className="font-semibold text-[#00E0B8] mt-0.5">{(selectedDetail.avg_confidence * 100).toFixed(1)}%</p>
            </div>
            <div className="glass-subtle rounded-xl p-3">
              <span className="text-[#9DB7C9]">Thresholds (Conf / IoU)</span>
              <p className="font-semibold text-[#EAF6FF] mt-0.5">
                {(selectedDetail.confidence_threshold * 100).toFixed(0)}% / {(selectedDetail.iou_threshold * 100).toFixed(0)}%
              </p>
            </div>
            <div className="glass-subtle rounded-xl p-3">
              <span className="text-[#9DB7C9]">Device / Enhancement</span>
              <p className="font-semibold text-[#EAF6FF] mt-0.5">
                {selectedDetail.device} • {selectedDetail.enhanced_applied ? 'Enhanced' : 'Original'}
              </p>
            </div>
          </div>

          {/* Media Comparison (Interactive DetectionViewer for images, Video player for videos) */}
          {selectedDetail.media_type === 'image' ? (
            <DetectionViewer
              originalUrl={resolveMediaUrl(selectedDetail.original_url)}
              processedUrl={selectedDetail.processed_url ? resolveMediaUrl(selectedDetail.processed_url) : null}
              widthPx={selectedDetail.width_px ?? 1}
              heightPx={selectedDetail.height_px ?? 1}
              items={selectedDetail.items}
              highlightedId={highlightedDetectionId}
              onSelectDetection={setHighlightedDetectionId}
              tracks={selectedDetail.tracks}
            />
          ) : (
            selectedDetail.processed_url && (
              <video
                src={resolveMediaUrl(selectedDetail.processed_url)}
                controls
                className="w-full max-h-96 rounded-xl bg-[#061522]"
              />
            )
          )}

          {/* Saved Scene Summary + Chart */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="glass-subtle rounded-xl p-4 space-y-2">
              <h3 className="text-sm font-semibold text-[#00D5FF]">Scene Summary</h3>
              <p className="text-xs text-[#EAF6FF] leading-relaxed">
                {selectedDetail.scene_understanding?.overall_description || selectedDetail.scene_summary}
              </p>
              {Object.keys(selectedDetail.category_counts || {}).length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-2">
                  {Object.entries(selectedDetail.category_counts).map(([cat, cnt]) => (
                    <span key={cat} className="px-2 py-0.5 rounded-full bg-[#082A40] text-[#9DB7C9] text-[11px]">
                      {cat}: {cnt}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div className="glass-subtle rounded-xl p-4 space-y-2">
              <h3 className="text-sm font-semibold text-[#EAF6FF]">Saved Class Counts Chart</h3>
              {detailChartData.length === 0 ? (
                <p className="text-xs text-[#9DB7C9] py-6">Zero detections stored for this record.</p>
              ) : (
                <div className="h-44">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={detailChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#075985" strokeOpacity={0.35} />
                      <XAxis dataKey="name" stroke="#9DB7C9" fontSize={11} />
                      <YAxis stroke="#9DB7C9" fontSize={11} allowDecimals={false} />
                      <Tooltip contentStyle={{ backgroundColor: '#061522', borderColor: '#075985', color: '#EAF6FF' }} />
                      <Bar dataKey="count" fill="#00D5FF" radius={[5, 5, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>

          <DetectionTable
            items={selectedDetail.items.slice(0, 150)}
            showFrameInfo={selectedDetail.media_type === 'video'}
            highlightedId={highlightedDetectionId}
            onRowClick={(detId) => setHighlightedDetectionId((cur) => (cur === detId ? null : detId))}
            exportCsvHref={api.exportCsvUrl(selectedDetail.id)}
          />
        </div>
      )}

      {/* Safe Deletion Confirmation Modal */}
      {confirmDeleteIds && confirmDeleteIds.length > 0 && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <div className="glass-panel rounded-2xl max-w-md w-full p-6 space-y-4 border border-[#FF5C68]/40">
            <div className="flex items-start gap-3">
              <AlertTriangle className="w-6 h-6 text-[#FF5C68] shrink-0 mt-0.5" />
              <div>
                <h3 className="text-base font-semibold text-[#EAF6FF]">
                  Confirm Deletion ({confirmDeleteIds.length} record{confirmDeleteIds.length > 1 ? 's' : ''})
                </h3>
                <p className="text-xs text-[#9DB7C9] mt-1">
                  This will permanently remove the selected analysis record(s) from the database and update Analytics totals. Unrelated files remain untouched.
                </p>
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs text-[#EAF6FF] glass-subtle rounded-xl p-3 cursor-pointer">
              <input
                type="checkbox"
                checked={deleteMediaFiles}
                onChange={(e) => setDeleteMediaFiles(e.target.checked)}
                className="accent-[#FF5C68]"
              />
              Also delete unreferenced original and annotated media files from storage
            </label>

            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                disabled={deleting}
                onClick={() => setConfirmDeleteIds(null)}
                className="px-4 py-2 rounded-xl bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF] cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deleting}
                onClick={() => void executeConfirmedDelete()}
                className="px-4 py-2 rounded-xl bg-[#FF5C68] hover:bg-[#FF5C68]/85 text-white text-xs font-semibold cursor-pointer"
              >
                {deleting ? 'Deleting...' : 'Confirm Delete'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
