import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Download,
  FileSpreadsheet,
  FileText,
  Flame,
  Grid,
  MapPin,
  RotateCcw,
  Route,
  Square,
  Trash2,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts';
import { api, resolveMediaUrl } from '../services/api';
import type { HistoryListItem, SpatialAnalysisResponse } from '../types/api';
import { useApp } from '../context/AppContext';
import { PageHeader } from '../components/layout/PageHeader';
import { EmptyState, ErrorBanner, LoadingSkeleton } from '../components/common/StatusStates';
import { DetectionTable } from '../components/common/DetectionTable';

export const SpatialAnalysisPage: React.FC = () => {
  const { selectedRecordId, setSelectedRecordId, setActivePage } = useApp();
  const [records, setRecords] = useState<HistoryListItem[]>([]);
  const [spatial, setSpatial] = useState<SpatialAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Interactive Spatial Controls
  const [gridSize, setGridSize] = useState<3 | 4>(3);
  const [classFilter, setClassFilter] = useState<string>('');
  const [categoryFilter, setCategoryFilter] = useState<string>('');
  const [minConf, setMinConf] = useState<number>(0);
  const [selectedRegion, setSelectedRegion] = useState<string | null>(null);
  const [showHeatmap, setShowHeatmap] = useState<boolean>(true);
  const [showBoxes, setShowBoxes] = useState<boolean>(true);
  const [showTrajectories, setShowTrajectories] = useState<boolean>(true);
  const [highlightedId, setHighlightedId] = useState<number | null>(null);
  const [removingId, setRemovingId] = useState<string | null>(null);

  const fetchSpatial = useCallback(
    async (recordId: string, gs: number, cls: string, cat: string, mc: number) => {
      try {
        const sp = await api.getSpatialAnalysis(recordId, {
          grid_size: gs,
          class_name: cls || undefined,
          category: cat || undefined,
          min_confidence: mc,
        });
        setSpatial(sp);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to compute spatial distribution.');
      }
    },
    [],
  );

  useEffect(() => {
    const loadRecords = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await api.getHistory({ limit: 50 });
        setRecords(res.records);
        const targetId =
          selectedRecordId && res.records.some((r) => r.id === selectedRecordId)
            ? selectedRecordId
            : res.records[0]?.id;
        if (targetId) {
          setSelectedRecordId(targetId);
          await fetchSpatial(targetId, gridSize, classFilter, categoryFilter, minConf);
        } else {
          setSpatial(null);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load spatial data.');
      } finally {
        setLoading(false);
      }
    };
    void loadRecords();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedRecordId]);

  useEffect(() => {
    if (!spatial?.record_id) return;
    void fetchSpatial(spatial.record_id, gridSize, classFilter, categoryFilter, minConf);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gridSize, classFilter, categoryFilter, minConf]);

  const handleSelectRecord = async (id: string) => {
    setSelectedRecordId(id);
    setSelectedRegion(null);
    setHighlightedId(null);
    setClassFilter('');
    setCategoryFilter('');
    setLoading(true);
    await fetchSpatial(id, gridSize, '', '', minConf);
    setLoading(false);
  };

  const handleRemoveRecord = async (id: string) => {
    setRemovingId(id);
    setError(null);
    try {
      await api.deleteRecord(id, true);
      const remaining = records.filter((r) => r.id !== id);
      setRecords(remaining);
      setSelectedRegion(null);
      setHighlightedId(null);
      const nextId = remaining[0]?.id ?? null;
      setSelectedRecordId(nextId);
      if (nextId) {
        await fetchSpatial(nextId, gridSize, classFilter, categoryFilter, minConf);
      } else {
        setSpatial(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to remove record.');
    } finally {
      setRemovingId(null);
    }
  };

  const resetFilters = () => {
    setClassFilter('');
    setCategoryFilter('');
    setMinConf(0);
    setSelectedRegion(null);
    setHighlightedId(null);
  };

  const regionFilteredIds = useMemo(() => {
    if (!spatial || !selectedRegion) return null;
    return new Set(spatial.points.filter((p) => p.assigned_region === selectedRegion).map((p) => p.id));
  }, [spatial, selectedRegion]);

  const visibleItems = useMemo(() => {
    if (!spatial) return [];
    if (!regionFilteredIds) return spatial.items;
    return spatial.items.filter((it, idx) => regionFilteredIds.has(it.id ?? idx + 1));
  }, [spatial, regionFilteredIds]);

  const heatmapUrl = spatial
    ? api.spatialHeatmapUrl(spatial.record_id, {
        class_name: classFilter || undefined,
        category: categoryFilter || undefined,
        min_confidence: minConf,
      })
    : '';

  const zoneChartData = (spatial?.zone_grid ?? []).map((cell) => ({
    zone: cell.zone_label,
    count: cell.detection_count,
  }));

  const maxZoneCount = Math.max(1, ...(spatial?.zone_grid.map((z) => z.detection_count) ?? [1]));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Spatial Analysis & Detection Heatmap"
        subtitle="Image-relative coordinate mapping, 3×3 / 4×4 spatial zones, real Gaussian density heatmaps, and region filtering."
      />

      {error && <ErrorBanner message={error} />}

      {loading ? (
        <LoadingSkeleton lines={4} heightClass="h-16" />
      ) : records.length === 0 ? (
        <EmptyState
          icon={<MapPin className="w-7 h-7" />}
          title="No Analyzed Records Available"
          description="Run an image or video detection first to inspect spatial coordinates, region heatmaps, and object distributions."
          action={
            <button
              onClick={() => setActivePage('image-detection')}
              className="px-4 py-2 rounded-xl bg-[#00D5FF] text-[#061522] font-semibold text-sm cursor-pointer"
            >
              Go to Image Detection
            </button>
          }
        />
      ) : (
        <>
          {/* Record + Interactive Filter Controls */}
          <div className="glass-panel rounded-2xl p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3 flex-wrap">
                <span className="text-xs text-[#9DB7C9]">Analyzed Media:</span>
                <select
                  value={spatial?.record_id ?? ''}
                  onChange={(e) => void handleSelectRecord(e.target.value)}
                  className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-1.5 text-xs text-[#EAF6FF]"
                >
                  {records.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.media_filename} ({r.total_detections} det • {r.media_type})
                    </option>
                  ))}
                </select>
              </div>

              {spatial && (
                <div className="flex flex-wrap items-center gap-2">
                  <a
                    href={api.exportSpatialCsvUrl(spatial.record_id)}
                    className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF] inline-flex items-center gap-1.5 hover:border-[#00D5FF]"
                  >
                    <FileSpreadsheet className="w-3.5 h-3.5 text-[#00E0B8]" />
                    Spatial CSV
                  </a>
                  <a
                    href={heatmapUrl}
                    download={`heatmap_${spatial.media_filename}.png`}
                    className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF] inline-flex items-center gap-1.5 hover:border-[#00D5FF]"
                  >
                    <Download className="w-3.5 h-3.5 text-[#00D5FF]" />
                    Heatmap PNG
                  </a>
                  <a
                    href={api.reportDownloadUrl('html', spatial.record_id)}
                    className="px-3 py-1.5 rounded-lg bg-[#00D5FF] text-[#061522] font-semibold text-xs inline-flex items-center gap-1.5"
                  >
                    <FileText className="w-3.5 h-3.5" />
                    Report (Print PDF)
                  </a>
                  <button
                    type="button"
                    onClick={() => void handleRemoveRecord(spatial.record_id)}
                    disabled={removingId === spatial.record_id}
                    className="px-3 py-1.5 rounded-lg bg-[#FF5C68]/15 border border-[#FF5C68]/40 hover:bg-[#FF5C68]/25 text-xs text-[#FF5C68] inline-flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    {removingId === spatial.record_id ? 'Removing...' : 'Remove'}
                  </button>
                </div>
              )}
            </div>

            {spatial && (
              <div className="flex flex-wrap items-center gap-2.5 pt-2 border-t border-[#075985]/35 text-xs">
                <div className="inline-flex rounded-lg overflow-hidden border border-[#075985]">
                  <button
                    type="button"
                    onClick={() => {
                      setGridSize(3);
                      setSelectedRegion(null);
                    }}
                    className={`px-2.5 py-1 inline-flex items-center gap-1 cursor-pointer ${
                      gridSize === 3 ? 'bg-[#00D5FF] text-[#061522] font-semibold' : 'bg-[#061522] text-[#9DB7C9]'
                    }`}
                  >
                    <Grid className="w-3 h-3" /> 3×3
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setGridSize(4);
                      setSelectedRegion(null);
                    }}
                    className={`px-2.5 py-1 inline-flex items-center gap-1 cursor-pointer ${
                      gridSize === 4 ? 'bg-[#00D5FF] text-[#061522] font-semibold' : 'bg-[#061522] text-[#9DB7C9]'
                    }`}
                  >
                    4×4
                  </button>
                </div>

                <select
                  value={classFilter}
                  onChange={(e) => setClassFilter(e.target.value)}
                  className="rounded-lg bg-[#061522] border border-[#075985] px-2.5 py-1 text-xs text-[#EAF6FF]"
                >
                  <option value="">All Classes</option>
                  {spatial.available_classes.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>

                <select
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
                  className="rounded-lg bg-[#061522] border border-[#075985] px-2.5 py-1 text-xs text-[#EAF6FF]"
                >
                  <option value="">All Categories</option>
                  {spatial.available_categories.map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </select>

                <label className="flex items-center gap-1.5 text-[#9DB7C9] bg-[#061522] border border-[#075985] rounded-lg px-2.5 py-1">
                  <span>Conf ≥ {Math.round(minConf * 100)}%</span>
                  <input
                    type="range"
                    min={0}
                    max={0.9}
                    step={0.05}
                    value={minConf}
                    onChange={(e) => setMinConf(Number(e.target.value))}
                    className="w-20 accent-[#00D5FF]"
                  />
                </label>

                <button
                  type="button"
                  onClick={() => setShowHeatmap((v) => !v)}
                  className={`px-2.5 py-1 rounded-lg border inline-flex items-center gap-1 cursor-pointer ${
                    showHeatmap ? 'border-[#FF5C68]/60 bg-[#FF5C68]/15 text-[#FFB547]' : 'border-[#075985] text-[#9DB7C9]'
                  }`}
                >
                  <Flame className="w-3 h-3" /> Heatmap
                </button>

                <button
                  type="button"
                  onClick={() => setShowBoxes((v) => !v)}
                  className={`px-2.5 py-1 rounded-lg border inline-flex items-center gap-1 cursor-pointer ${
                    showBoxes ? 'border-[#00D5FF]/60 bg-[#00D5FF]/15 text-[#00D5FF]' : 'border-[#075985] text-[#9DB7C9]'
                  }`}
                >
                  <Square className="w-3 h-3" /> Boxes
                </button>

                {spatial.media_type === 'video' && (
                  <button
                    type="button"
                    onClick={() => setShowTrajectories((v) => !v)}
                    className={`px-2.5 py-1 rounded-lg border inline-flex items-center gap-1 cursor-pointer ${
                      showTrajectories ? 'border-[#00E0B8]/60 bg-[#00E0B8]/15 text-[#00E0B8]' : 'border-[#075985] text-[#9DB7C9]'
                    }`}
                  >
                    <Route className="w-3 h-3" /> Trajectories
                  </button>
                )}

                <button
                  type="button"
                  onClick={resetFilters}
                  className="px-2.5 py-1 rounded-lg border border-[#075985] text-[#9DB7C9] hover:text-[#EAF6FF] inline-flex items-center gap-1 cursor-pointer"
                >
                  <RotateCcw className="w-3 h-3" /> Reset
                </button>
              </div>
            )}
          </div>

          {spatial && (
            <div className="space-y-6">
              {/* Summary Metrics */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                <div className="glass-subtle rounded-xl p-4">
                  <div className="text-xs text-[#9DB7C9]">Filtered / Total Detections</div>
                  <div className="text-xl font-bold text-[#EAF6FF] mt-1">
                    {spatial.filtered_detections} / {spatial.total_detections}
                  </div>
                  {spatial.estimated_unique_tracks != null && (
                    <div className="text-[11px] text-[#00E0B8] mt-0.5">
                      ~{spatial.estimated_unique_tracks} est. unique track(s)
                    </div>
                  )}
                </div>
                <div className="glass-subtle rounded-xl p-4">
                  <div className="text-xs text-[#9DB7C9]">Most Populated Region</div>
                  <div className="text-lg font-bold text-[#00D5FF] mt-1">{spatial.spatial_summary.most_populated_region}</div>
                </div>
                <div className="glass-subtle rounded-xl p-4">
                  <div className="text-xs text-[#9DB7C9]">Most Marine Life Region</div>
                  <div className="text-lg font-bold text-[#00E0B8] mt-1">{spatial.spatial_summary.most_marine_life_region}</div>
                </div>
                <div className="glass-subtle rounded-xl p-4">
                  <div className="text-xs text-[#9DB7C9]">Most Waste Region</div>
                  <div className="text-lg font-bold text-[#FF5C68] mt-1">{spatial.spatial_summary.most_waste_region}</div>
                </div>
              </div>

              {/* Spatial Map + Clickable Grid */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="glass-panel rounded-2xl p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <h2 className="text-base font-semibold text-[#EAF6FF]">
                      Detection Location Map &amp; Density Heatmap
                    </h2>
                    {selectedRegion && (
                      <button
                        type="button"
                        onClick={() => setSelectedRegion(null)}
                        className="text-xs text-[#00D5FF] hover:underline cursor-pointer"
                      >
                        Region: {selectedRegion} · Clear
                      </button>
                    )}
                  </div>

                  <div className="relative rounded-xl overflow-hidden bg-[#061522] border border-[#075985]/50">
                    {showHeatmap ? (
                      <img
                        src={heatmapUrl}
                        alt="Spatial density heatmap"
                        className="w-full max-h-96 object-contain block mx-auto"
                      />
                    ) : spatial.media_type === 'image' && spatial.original_url ? (
                      <img
                        src={resolveMediaUrl(spatial.original_url)}
                        alt={spatial.media_filename}
                        className="w-full max-h-96 object-contain block mx-auto"
                      />
                    ) : (
                      <div
                        className="w-full bg-[#061522]"
                        style={{ aspectRatio: `${spatial.width_px} / ${spatial.height_px}`, maxHeight: '384px' }}
                      />
                    )}

                    <svg
                      viewBox={`0 0 ${spatial.width_px} ${spatial.height_px}`}
                      className="absolute inset-0 w-full h-full pointer-events-none"
                    >
                      {/* Grid Lines */}
                      {Array.from({ length: gridSize - 1 }).map((_, idx) => {
                        const frac = (idx + 1) / gridSize;
                        return (
                          <g key={`grid-${idx}`}>
                            <line
                              x1={spatial.width_px * frac}
                              y1={0}
                              x2={spatial.width_px * frac}
                              y2={spatial.height_px}
                              stroke="#EAF6FF"
                              strokeOpacity={0.22}
                              strokeDasharray="4 4"
                            />
                            <line
                              x1={0}
                              y1={spatial.height_px * frac}
                              x2={spatial.width_px}
                              y2={spatial.height_px * frac}
                              stroke="#EAF6FF"
                              strokeOpacity={0.22}
                              strokeDasharray="4 4"
                            />
                          </g>
                        );
                      })}

                      {/* Video Trajectories */}
                      {showTrajectories &&
                        spatial.tracks.map((trk) => {
                          if (trk.trajectory_points.length < 2) return null;
                          const pts = trk.trajectory_points.map((p) => `${p.x},${p.y}`).join(' ');
                          return (
                            <polyline
                              key={`trk-${trk.track_id}`}
                              points={pts}
                              fill="none"
                              stroke="#00E0B8"
                              strokeWidth={Math.max(2, spatial.width_px / 300)}
                              strokeOpacity={0.75}
                            />
                          );
                        })}

                      {/* Bounding Boxes & Centers */}
                      {showBoxes &&
                        visibleItems.map((it, idx) => {
                          const idNum = it.id ?? idx + 1;
                          const isHigh = highlightedId === idNum;
                          return (
                            <g key={idNum}>
                              <rect
                                x={it.bbox.x1}
                                y={it.bbox.y1}
                                width={Math.max(1, it.bbox.x2 - it.bbox.x1)}
                                height={Math.max(1, it.bbox.y2 - it.bbox.y1)}
                                fill={isHigh ? '#00D5FF33' : 'transparent'}
                                stroke={isHigh ? '#FFB547' : '#00D5FF'}
                                strokeWidth={isHigh ? Math.max(4, spatial.width_px / 150) : Math.max(1.5, spatial.width_px / 340)}
                              />
                              <circle
                                cx={it.measurements.center_x_px}
                                cy={it.measurements.center_y_px}
                                r={Math.max(3, spatial.width_px / 180)}
                                fill="#FFB547"
                              />
                            </g>
                          );
                        })}
                    </svg>
                  </div>
                </div>

                {/* Clickable Region Grid */}
                <div className="glass-panel rounded-2xl p-5 space-y-3">
                  <h2 className="text-base font-semibold text-[#EAF6FF]">
                    Interactive {gridSize}×{gridSize} Region Occupancy (Click to Filter)
                  </h2>
                  <div
                    className={`grid gap-2 ${gridSize === 4 ? 'grid-cols-4' : 'grid-cols-3'}`}
                  >
                    {spatial.zone_grid.map((cell) => {
                      const ratio = cell.detection_count / maxZoneCount;
                      const isSel = selectedRegion === cell.zone_label;
                      return (
                        <button
                          key={cell.zone_label}
                          type="button"
                          onClick={() =>
                            setSelectedRegion((cur) => (cur === cell.zone_label ? null : cell.zone_label))
                          }
                          style={{
                            backgroundColor:
                              cell.detection_count > 0
                                ? `rgba(0, 213, 255, ${(0.08 + ratio * 0.28).toFixed(2)})`
                                : 'rgba(6, 21, 34, 0.7)',
                          }}
                          className={`rounded-xl p-3 border text-left transition-all cursor-pointer ${
                            isSel
                              ? 'border-[#FFB547] ring-1 ring-[#FFB547]'
                              : cell.detection_count > 0
                                ? 'border-[#00D5FF]/40 hover:border-[#00D5FF]'
                                : 'border-[#075985]/35'
                          }`}
                        >
                          <div className="text-[11px] text-[#9DB7C9] truncate">{cell.zone_label}</div>
                          <div className="text-lg font-bold text-[#EAF6FF] mt-0.5">{cell.detection_count}</div>
                          <div className="text-[10px] text-[#00E0B8] truncate">
                            {Object.entries(cell.classes)
                              .map(([k, v]) => `${k}:${v}`)
                              .join(', ') || 'Empty'}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                  <div className="space-y-1 text-xs text-[#9DB7C9] pt-1">
                    {spatial.spatial_summary.observations.map((obs, idx) => (
                      <div key={idx}>• {obs}</div>
                    ))}
                    <div className="text-[11px] text-[#FFB547]">{spatial.calibration_note}</div>
                  </div>
                </div>
              </div>

              {/* Charts: Region Count Bar + Video Positions Over Time */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="glass-panel rounded-2xl p-5">
                  <h2 className="text-base font-semibold text-[#EAF6FF] mb-4">Region Distribution</h2>
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={zoneChartData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#075985" strokeOpacity={0.35} />
                        <XAxis dataKey="zone" stroke="#9DB7C9" fontSize={10} />
                        <YAxis stroke="#9DB7C9" fontSize={11} allowDecimals={false} />
                        <Tooltip contentStyle={{ backgroundColor: '#061522', borderColor: '#075985', color: '#EAF6FF' }} />
                        <Bar dataKey="count" fill="#00D5FF" radius={[5, 5, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="glass-panel rounded-2xl p-5">
                  <h2 className="text-base font-semibold text-[#EAF6FF] mb-4">
                    {spatial.media_type === 'video'
                      ? 'Normalized X-Position Over Video Time'
                      : 'Normalized Image Coordinates (X vs. Y)'}
                  </h2>
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <ScatterChart>
                        <CartesianGrid strokeDasharray="3 3" stroke="#075985" strokeOpacity={0.35} />
                        {spatial.media_type === 'video' ? (
                          <XAxis type="number" dataKey="timestamp_sec" name="Time" unit="s" stroke="#9DB7C9" fontSize={11} />
                        ) : (
                          <XAxis type="number" dataKey="norm_center_x" name="Norm X" domain={[0, 1]} stroke="#9DB7C9" fontSize={11} />
                        )}
                        <YAxis
                          type="number"
                          dataKey={spatial.media_type === 'video' ? 'norm_center_x' : 'norm_center_y'}
                          name={spatial.media_type === 'video' ? 'Norm X' : 'Norm Y'}
                          domain={[0, 1]}
                          stroke="#9DB7C9"
                          fontSize={11}
                        />
                        <ZAxis type="number" dataKey="area_px2" range={[40, 240]} />
                        <Tooltip contentStyle={{ backgroundColor: '#061522', borderColor: '#075985', color: '#EAF6FF' }} />
                        <Scatter data={spatial.points} fill="#00E0B8" />
                      </ScatterChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>

              {/* Filtered Spatial Inventory */}
              <div className="glass-panel rounded-2xl p-5 space-y-3">
                <h2 className="text-base font-semibold text-[#EAF6FF]">
                  Spatial Object Inventory ({visibleItems.length} detection(s))
                </h2>
                <DetectionTable
                  items={visibleItems}
                  showFrameInfo={spatial.media_type === 'video'}
                  highlightedId={highlightedId}
                  onRowClick={(id) => setHighlightedId((cur) => (cur === id ? null : id))}
                  exportCsvHref={api.exportSpatialCsvUrl(spatial.record_id)}
                />
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
};
