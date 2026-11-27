import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Download,
  FileSpreadsheet,
  FileText,
  Flame,
  ShieldCheck,
  Trash2,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api, resolveMediaUrl } from '../services/api';
import type { PollutionSummaryResponse, WasteRecordDetailResponse } from '../types/api';
import { useApp } from '../context/AppContext';
import { PageHeader } from '../components/layout/PageHeader';
import { DetectionTable } from '../components/common/DetectionTable';
import { EmptyState, ErrorBanner, LoadingSkeleton } from '../components/common/StatusStates';

export const PollutionMonitoringPage: React.FC = () => {
  const { setActivePage } = useApp();
  const [summary, setSummary] = useState<PollutionSummaryResponse | null>(null);
  const [selectedId, setSelectedId] = useState<string>('');
  const [detail, setDetail] = useState<WasteRecordDetailResponse | null>(null);
  const [visualMode, setVisualMode] = useState<'heatmap' | 'annotated'>('heatmap');
  const [loading, setLoading] = useState(true);
  const [removingId, setRemovingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadSummary = async (preferredId?: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getPollutionSummary();
      setSummary(res);
      const nextId =
        (preferredId && res.all_records.some((r) => r.id === preferredId) ? preferredId : null) ??
        res.polluted_records[0]?.id ??
        res.all_records[0]?.id ??
        '';
      setSelectedId(nextId);
      setDetail(nextId ? await api.getWasteRecordDetail(nextId) : null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load pollution monitoring metrics.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadSummary();
  }, []);

  const handleSelectRecord = async (id: string) => {
    setSelectedId(id);
    if (!id) return;
    try {
      setDetail(await api.getWasteRecordDetail(id));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load waste details.');
    }
  };

  const handleRemoveRecord = async (id: string) => {
    setRemovingId(id);
    setError(null);
    try {
      await api.deleteRecord(id, true);
      await loadSummary();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to remove record.');
    } finally {
      setRemovingId(null);
    }
  };

  const wasteChartData = summary
    ? Object.entries(summary.waste_class_counts).map(([name, count]) => ({ name, count }))
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Marine Pollution & Waste Intelligence"
        subtitle="Real model-backed underwater waste detection, spatial heatmaps, video waste tracking, and transparent export reporting."
      />

      {error && <ErrorBanner message={error} />}

      {/* Supported Waste Classes Transparency */}
      {summary && (
        <div className="glass-panel rounded-2xl p-4 flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs">
          <div className="flex items-start gap-2.5">
            <ShieldCheck className="w-4 h-4 text-[#00E0B8] shrink-0 mt-0.5" />
            <div className="space-y-1">
              <div className="text-[#EAF6FF] font-semibold">
                Active Model Waste Classes:{' '}
                <span className="text-[#00D5FF]">
                  {summary.supported_waste_classes.length > 0 ? summary.supported_waste_classes.join(', ') : 'None'}
                </span>
              </div>
              {summary.unsupported_waste_examples.length > 0 && (
                <div className="text-[#9DB7C9]">
                  Not separately labeled in current weights: {summary.unsupported_waste_examples.join(', ')}
                </div>
              )}
            </div>
          </div>
          <button
            type="button"
            onClick={() => setActivePage('settings')}
            className="px-3 py-1.5 rounded-lg border border-[#075985] text-[#EAF6FF] hover:border-[#00D5FF] shrink-0 cursor-pointer"
          >
            Configure Weights
          </button>
        </div>
      )}

      {loading ? (
        <LoadingSkeleton lines={4} heightClass="h-16" />
      ) : !summary || summary.total_records_analyzed === 0 ? (
        <EmptyState
          icon={<Trash2 className="w-7 h-7" />}
          title="No Marine Debris Surveys Yet"
          description="Analyze underwater imagery or video to track real waste detections, spatial density heatmaps, and marine debris reports."
          action={
            <button
              onClick={() => setActivePage('image-detection')}
              className="px-4 py-2 rounded-xl bg-[#00D5FF] text-[#061522] font-semibold text-sm cursor-pointer"
            >
              Upload Survey Media
            </button>
          }
        />
      ) : (
        <>
          {/* Global Overview Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
            <div className="glass-panel rounded-2xl p-4">
              <div className="text-xs text-[#9DB7C9]">Waste Detections</div>
              <div className="text-2xl font-bold text-[#FF5C68] mt-1">{summary.total_waste_detections}</div>
              <div className="text-[11px] text-[#9DB7C9] mt-0.5">
                Mean conf: {(summary.avg_waste_confidence * 100).toFixed(1)}%
              </div>
            </div>
            <div className="glass-panel rounded-2xl p-4">
              <div className="text-xs text-[#9DB7C9]">Waste Share</div>
              <div className="text-2xl font-bold text-[#FFB547] mt-1">{summary.waste_share_pct}%</div>
              <div className="text-[11px] text-[#9DB7C9] mt-0.5">Of {summary.total_detections} detections</div>
            </div>
            <div className="glass-panel rounded-2xl p-4">
              <div className="text-xs text-[#9DB7C9]">Media With Debris</div>
              <div className="text-2xl font-bold text-[#EAF6FF] mt-1">{summary.polluted_records_count}</div>
              <div className="text-[11px] text-[#35D07F] mt-0.5">{summary.clean_records_count} clean record(s)</div>
            </div>
            <div className="glass-panel rounded-2xl p-4">
              <div className="text-xs text-[#9DB7C9]">Avg Waste Coverage</div>
              <div className="text-2xl font-bold text-[#00D5FF] mt-1">{summary.avg_waste_coverage_pct.toFixed(2)}%</div>
              <div className="text-[11px] text-[#9DB7C9] mt-0.5">Image-relative area</div>
            </div>
            <div className="glass-panel rounded-2xl p-4 border-[#FFB547]/40">
              <div className="text-[11px] text-[#FFB547] font-semibold">Experimental Waste Indicator</div>
              <div className="text-2xl font-bold text-[#EAF6FF] mt-1">
                {summary.experimental_indicator?.score ?? 0} / 100
              </div>
              <div className="text-[10px] text-[#9DB7C9] mt-0.5">Not an official pollution index</div>
            </div>
          </div>

          {summary.experimental_indicator && (
            <div className="rounded-xl border border-[#FFB547]/35 bg-[#FFB547]/10 p-3.5 text-xs text-[#EAF6FF] flex items-start gap-2.5">
              <AlertTriangle className="w-4 h-4 text-[#FFB547] shrink-0 mt-0.5" />
              <div className="space-y-0.5">
                <div>
                  <strong>{summary.experimental_indicator.label}</strong>
                </div>
                <div className="text-[#9DB7C9]">
                  Formula: <code>{summary.experimental_indicator.formula}</code> — {summary.experimental_indicator.disclaimer}
                </div>
              </div>
            </div>
          )}

          {/* Record-Level Marine Waste Inspection */}
          <div className="glass-panel rounded-2xl p-5 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3 flex-wrap">
                <h2 className="text-base font-semibold text-[#EAF6FF]">Inspect Media Waste Report:</h2>
                <select
                  value={selectedId}
                  onChange={(e) => void handleSelectRecord(e.target.value)}
                  className="rounded-xl bg-[#061522] border border-[#075985] px-3 py-1.5 text-xs text-[#EAF6FF]"
                >
                  {summary.all_records.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.media_filename} ({r.total_detections} waste • {r.media_type})
                    </option>
                  ))}
                </select>
              </div>

              {detail && (
                <div className="flex flex-wrap items-center gap-2">
                  <a
                    href={api.exportWasteCsvUrl(detail.record_id)}
                    className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF] inline-flex items-center gap-1.5 hover:border-[#FF5C68]"
                  >
                    <FileSpreadsheet className="w-3.5 h-3.5 text-[#FF5C68]" />
                    Waste CSV
                  </a>
                  <button
                    type="button"
                    onClick={() => void handleRemoveRecord(detail.record_id)}
                    disabled={removingId === detail.record_id}
                    className="px-3 py-1.5 rounded-lg bg-[#FF5C68]/15 border border-[#FF5C68]/40 hover:bg-[#FF5C68]/25 text-xs text-[#FF5C68] inline-flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    {removingId === detail.record_id ? 'Removing...' : 'Remove'}
                  </button>
                  <a
                    href={detail.heatmap_url}
                    download={`waste_heatmap_${detail.media_filename}.png`}
                    className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF] inline-flex items-center gap-1.5 hover:border-[#00D5FF]"
                  >
                    <Download className="w-3.5 h-3.5 text-[#00D5FF]" />
                    Waste Heatmap PNG
                  </a>
                  <a
                    href={api.reportDownloadUrl('html', detail.record_id)}
                    className="px-3 py-1.5 rounded-lg bg-[#00D5FF] text-[#061522] font-semibold text-xs inline-flex items-center gap-1.5"
                  >
                    <FileText className="w-3.5 h-3.5" />
                    Export Report
                  </a>
                </div>
              )}
            </div>

            {detail && (
              <div className="space-y-5">
                <div className="rounded-xl bg-[#061522]/80 border border-[#FF5C68]/35 p-4 text-sm text-[#EAF6FF]">
                  {detail.waste_summary}
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                  <div className="glass-subtle rounded-xl p-3.5">
                    <div className="text-xs text-[#9DB7C9]">Waste Instances</div>
                    <div className="text-xl font-bold text-[#FF5C68] mt-1">{detail.total_waste_detections}</div>
                  </div>
                  <div className="glass-subtle rounded-xl p-3.5">
                    <div className="text-xs text-[#9DB7C9]">Waste Area / Coverage</div>
                    <div className="text-base font-bold text-[#EAF6FF] mt-1">
                      {Math.round(detail.total_waste_area_px2).toLocaleString()} px² ({detail.waste_coverage_pct.toFixed(2)}%)
                    </div>
                  </div>
                  <div className="glass-subtle rounded-xl p-3.5">
                    <div className="text-xs text-[#9DB7C9]">Waste Share</div>
                    <div className="text-xl font-bold text-[#FFB547] mt-1">{detail.waste_share_pct}%</div>
                  </div>
                  <div className="glass-subtle rounded-xl p-3.5">
                    <div className="text-xs text-[#9DB7C9]">
                      {detail.media_type === 'video' ? 'Est. Tracked Waste Objects' : 'Record Waste Indicator'}
                    </div>
                    <div className="text-xl font-bold text-[#00D5FF] mt-1">
                      {detail.media_type === 'video'
                        ? detail.estimated_tracked_waste_objects ?? 0
                        : `${detail.experimental_indicator.score} / 100`}
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  {/* Waste Visual Preview: Heatmap vs Waste-Highlighted Media */}
                  <div className="glass-subtle rounded-xl p-4 space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-[#EAF6FF]">Waste Visual Inspection</span>
                      <div className="flex gap-1.5">
                        <button
                          type="button"
                          onClick={() => setVisualMode('heatmap')}
                          className={`px-2.5 py-1 rounded-lg text-xs inline-flex items-center gap-1 cursor-pointer ${
                            visualMode === 'heatmap' ? 'bg-[#FF5C68] text-[#061522] font-semibold' : 'bg-[#061522] text-[#9DB7C9]'
                          }`}
                        >
                          <Flame className="w-3 h-3" /> Waste Heatmap
                        </button>
                        <button
                          type="button"
                          onClick={() => setVisualMode('annotated')}
                          className={`px-2.5 py-1 rounded-lg text-xs cursor-pointer ${
                            visualMode === 'annotated' ? 'bg-[#00D5FF] text-[#061522] font-semibold' : 'bg-[#061522] text-[#9DB7C9]'
                          }`}
                        >
                          Waste Boxes
                        </button>
                      </div>
                    </div>

                    {visualMode === 'heatmap' ? (
                      <img
                        src={detail.heatmap_url}
                        alt="Waste density heatmap"
                        className="w-full max-h-80 object-contain rounded-lg bg-[#061522]"
                      />
                    ) : detail.media_type === 'video' && detail.processed_url ? (
                      <video
                        src={resolveMediaUrl(detail.processed_url)}
                        controls
                        className="w-full max-h-80 rounded-lg bg-[#061522]"
                      />
                    ) : (
                      <div className="relative rounded-lg overflow-hidden bg-[#061522]">
                        <img
                          src={resolveMediaUrl(detail.original_url)}
                          alt={detail.media_filename}
                          className="w-full max-h-80 object-contain block mx-auto"
                        />
                        <svg viewBox={`0 0 ${detail.width_px} ${detail.height_px}`} className="absolute inset-0 w-full h-full pointer-events-none">
                          {detail.items.map((it, idx) => (
                            <rect
                              key={it.id ?? idx}
                              x={it.bbox.x1}
                              y={it.bbox.y1}
                              width={Math.max(1, it.bbox.x2 - it.bbox.x1)}
                              height={Math.max(1, it.bbox.y2 - it.bbox.y1)}
                              fill="#FF5C6822"
                              stroke="#FF5C68"
                              strokeWidth={Math.max(2, detail.width_px / 250)}
                            />
                          ))}
                        </svg>
                      </div>
                    )}
                  </div>

                  {/* Video Waste Timeline OR Record 3x3 Waste Grid */}
                  {detail.media_type === 'video' ? (
                    <div className="glass-subtle rounded-xl p-4 space-y-3">
                      <div className="text-xs font-semibold text-[#EAF6FF]">
                        Video Waste Timeline ({detail.waste_tracks.length} est. waste track(s))
                      </div>
                      {detail.video_waste_timeline.length > 0 ? (
                        <div className="h-64">
                          <ResponsiveContainer width="100%" height="100%">
                            <AreaChart data={detail.video_waste_timeline}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#075985" strokeOpacity={0.35} />
                              <XAxis dataKey="timestamp_sec" stroke="#9DB7C9" fontSize={11} unit="s" />
                              <YAxis stroke="#9DB7C9" fontSize={11} allowDecimals={false} />
                              <Tooltip contentStyle={{ backgroundColor: '#061522', borderColor: '#075985', color: '#EAF6FF' }} />
                              <Area type="monotone" dataKey="detections" stroke="#FF5C68" fill="#FF5C68" fillOpacity={0.25} />
                            </AreaChart>
                          </ResponsiveContainer>
                        </div>
                      ) : (
                        <p className="text-xs text-[#9DB7C9]">Zero waste detections occurred in sampled video frames.</p>
                      )}
                    </div>
                  ) : (
                    <div className="glass-subtle rounded-xl p-4 space-y-3">
                      <div className="text-xs font-semibold text-[#EAF6FF]">Record Waste Spatial Distribution (3×3)</div>
                      <div className="grid grid-cols-3 gap-2">
                        {detail.spatial_zones.map((z) => (
                          <div
                            key={z.zone_label}
                            className={`rounded-lg p-2.5 border ${
                              z.detection_count > 0
                                ? 'bg-[#FF5C68]/15 border-[#FF5C68]/45'
                                : 'bg-[#061522]/70 border-[#075985]/35'
                            }`}
                          >
                            <div className="text-[10px] text-[#9DB7C9]">{z.zone_label}</div>
                            <div className="text-lg font-bold text-[#EAF6FF]">{z.detection_count}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>

                {/* Waste Inventory Table */}
                <div className="space-y-2">
                  <h3 className="text-sm font-semibold text-[#EAF6FF]">
                    Waste Detection Inventory ({detail.items.length})
                  </h3>
                  <DetectionTable
                    items={detail.items}
                    showFrameInfo={detail.media_type === 'video'}
                    exportCsvHref={api.exportWasteCsvUrl(detail.record_id)}
                  />
                </div>
              </div>
            )}
          </div>

          {/* Global Charts & Spatial Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="glass-panel rounded-2xl p-5">
              <h2 className="text-base font-semibold text-[#EAF6FF] mb-4">Waste Class Distribution</h2>
              {wasteChartData.length > 0 ? (
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={wasteChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#075985" strokeOpacity={0.35} />
                      <XAxis dataKey="name" stroke="#9DB7C9" fontSize={12} />
                      <YAxis stroke="#9DB7C9" fontSize={12} allowDecimals={false} />
                      <Tooltip contentStyle={{ backgroundColor: '#061522', borderColor: '#075985', color: '#EAF6FF' }} />
                      <Bar dataKey="count" fill="#FF5C68" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="text-sm text-[#35D07F]">Zero waste detections recorded across analyzed media.</p>
              )}
            </div>

            <div className="glass-panel rounded-2xl p-5">
              <h2 className="text-base font-semibold text-[#EAF6FF] mb-4">Waste Detection Trend</h2>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={summary.trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#075985" strokeOpacity={0.35} />
                    <XAxis dataKey="date" stroke="#9DB7C9" fontSize={11} />
                    <YAxis stroke="#9DB7C9" fontSize={11} allowDecimals={false} />
                    <Tooltip contentStyle={{ backgroundColor: '#061522', borderColor: '#075985', color: '#EAF6FF' }} />
                    <Line type="monotone" dataKey="waste_detections" stroke="#FF5C68" strokeWidth={2} />
                    <Line type="monotone" dataKey="detections" stroke="#00D5FF" strokeWidth={1.5} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="glass-panel rounded-2xl p-5 space-y-3">
              <h2 className="text-base font-semibold text-[#EAF6FF]">Global 3×3 Waste Spatial Density</h2>
              <div className="grid grid-cols-3 gap-2">
                {summary.waste_spatial_zones.map((z) => (
                  <div
                    key={z.zone_label}
                    className={`rounded-xl p-2.5 border ${
                      z.waste_count > 0 ? 'bg-[#FF5C68]/15 border-[#FF5C68]/45' : 'bg-[#061522]/70 border-[#075985]/35'
                    }`}
                  >
                    <div className="text-[10px] text-[#9DB7C9] truncate">{z.zone_label}</div>
                    <div className="text-lg font-bold text-[#EAF6FF]">{z.waste_count}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
