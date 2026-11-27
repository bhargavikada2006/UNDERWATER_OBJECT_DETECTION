import React, { useMemo, useState } from 'react';
import { ArrowUpDown, Download, FileSpreadsheet, Search } from 'lucide-react';
import type { DetectionItemOut } from '../../types/api';
import { getHazardForClass } from '../../data/aquaAwareness';

const CATEGORY_BADGE: Record<string, string> = {
  'Marine Life': 'bg-[#00D5FF]/15 text-[#00D5FF] border-[#00D5FF]/35',
  'Natural Environment': 'bg-[#00E0B8]/15 text-[#00E0B8] border-[#00E0B8]/35',
  'Waste & Pollution': 'bg-[#FF5C68]/15 text-[#FF5C68] border-[#FF5C68]/35',
  'Human & Diver': 'bg-[#A78BFA]/15 text-[#A78BFA] border-[#A78BFA]/35',
  Equipment: 'bg-[#FFB547]/15 text-[#FFB547] border-[#FFB547]/35',
  'People & Equipment': 'bg-[#FFB547]/15 text-[#FFB547] border-[#FFB547]/35',
  'Structures & Vehicles': 'bg-[#075985]/40 text-[#EAF6FF] border-[#00D5FF]/25',
  'Other Supported': 'bg-[#9DB7C9]/15 text-[#9DB7C9] border-[#9DB7C9]/35',
};

type SortField =
  | 'id'
  | 'class_name'
  | 'confidence'
  | 'pixel_width'
  | 'pixel_height'
  | 'area_px2'
  | 'position'
  | 'timestamp';

interface DetectionTableProps {
  items: DetectionItemOut[];
  showFrameInfo?: boolean;
  highlightedId?: number | null;
  onRowClick?: (id: number) => void;
  cmPerPx?: number | null;
  exportCsvHref?: string;
}

export const DetectionTable: React.FC<DetectionTableProps> = ({
  items,
  showFrameInfo = false,
  highlightedId = null,
  onRowClick,
  cmPerPx = null,
  exportCsvHref,
}) => {
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [classFilter, setClassFilter] = useState('');
  const [regionFilter, setRegionFilter] = useState('');
  const [sizeBucket, setSizeBucket] = useState<'' | 'small' | 'medium' | 'large'>('');
  const [trackFilter, setTrackFilter] = useState('');
  const [minConf, setMinConf] = useState(0);
  const [sortField, setSortField] = useState<SortField>('confidence');
  const [sortAsc, setSortAsc] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  const categories = useMemo(() => Array.from(new Set(items.map((i) => i.category))).sort(), [items]);
  const classes = useMemo(() => Array.from(new Set(items.map((i) => i.class_name))).sort(), [items]);
  const regions = useMemo(
    () => Array.from(new Set(items.map((i) => i.measurements.relative_position).filter(Boolean))).sort(),
    [items],
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const tf = trackFilter.trim().replace(/^#/, '');
    return items
      .map((item, idx) => ({ item, displayId: item.id ?? idx + 1 }))
      .filter(({ item, displayId }) => {
        if (categoryFilter && item.category !== categoryFilter) return false;
        if (classFilter && item.class_name !== classFilter) return false;
        if (regionFilter && item.measurements.relative_position !== regionFilter) return false;

        const cov = item.measurements.frame_coverage_pct;
        if (sizeBucket === 'small' && cov >= 1.0) return false;
        if (sizeBucket === 'medium' && (cov < 1.0 || cov > 5.0)) return false;
        if (sizeBucket === 'large' && cov <= 5.0) return false;

        if (tf) {
          if (tf.toLowerCase() === 'tracked') {
            if (item.track_id == null) return false;
          } else if (String(item.track_id ?? '') !== tf) {
            return false;
          }
        }

        if (item.confidence * 100 < minConf) return false;
        if (q) {
          const matchesName = item.class_name.toLowerCase().includes(q);
          const matchesCat = item.category.toLowerCase().includes(q);
          const matchesId = String(displayId) === q || `#${displayId}` === q;
          const matchesTrack = item.track_id != null && (String(item.track_id) === q || `#${item.track_id}` === q);
          if (!matchesName && !matchesCat && !matchesId && !matchesTrack) return false;
        }
        return true;
      })
      .sort((a, b) => {
        let va: number | string = 0;
        let vb: number | string = 0;
        switch (sortField) {
          case 'id':
            va = a.displayId;
            vb = b.displayId;
            break;
          case 'class_name':
            va = a.item.class_name;
            vb = b.item.class_name;
            break;
          case 'confidence':
            va = a.item.confidence;
            vb = b.item.confidence;
            break;
          case 'pixel_width':
            va = a.item.measurements.width_px;
            vb = b.item.measurements.width_px;
            break;
          case 'pixel_height':
            va = a.item.measurements.height_px;
            vb = b.item.measurements.height_px;
            break;
          case 'area_px2':
            va = a.item.measurements.area_px2;
            vb = b.item.measurements.area_px2;
            break;
          case 'position':
            va = a.item.measurements.relative_position;
            vb = b.item.measurements.relative_position;
            break;
          case 'timestamp':
            va = a.item.timestamp_sec ?? a.item.frame_index;
            vb = b.item.timestamp_sec ?? b.item.frame_index;
            break;
        }
        if (typeof va === 'string' && typeof vb === 'string') {
          return sortAsc ? va.localeCompare(vb) : vb.localeCompare(va);
        }
        return sortAsc ? Number(va) - Number(vb) : Number(vb) - Number(va);
      });
  }, [items, search, categoryFilter, classFilter, regionFilter, sizeBucket, trackFilter, minConf, sortField, sortAsc]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pageRows = filtered.slice((safePage - 1) * pageSize, safePage * pageSize);

  const toggleSort = (field: SortField) => {
    if (sortField === field) {
      setSortAsc((a) => !a);
    } else {
      setSortField(field);
      setSortAsc(false);
    }
  };

  const downloadFilteredCsv = () => {
    const headers = [
      'detection_id',
      'class_name',
      'category',
      'confidence',
      'x1_px',
      'y1_px',
      'x2_px',
      'y2_px',
      'width_px',
      'height_px',
      'area_px2',
      'relative_area_pct',
      'spatial_region',
      'frame_index',
      'timestamp_sec',
      'track_id',
    ];
    const lines = [headers.join(',')];
    for (const { item, displayId } of filtered) {
      lines.push(
        [
          displayId,
          `"${item.class_name.replace(/"/g, '""')}"`,
          `"${item.category.replace(/"/g, '""')}"`,
          item.confidence.toFixed(4),
          item.bbox.x1.toFixed(2),
          item.bbox.y1.toFixed(2),
          item.bbox.x2.toFixed(2),
          item.bbox.y2.toFixed(2),
          item.measurements.width_px.toFixed(2),
          item.measurements.height_px.toFixed(2),
          item.measurements.area_px2.toFixed(2),
          item.measurements.frame_coverage_pct.toFixed(3),
          `"${item.measurements.relative_position}"`,
          item.frame_index,
          item.timestamp_sec != null ? item.timestamp_sec.toFixed(2) : '',
          item.track_id != null ? item.track_id : '',
        ].join(','),
      );
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'filtered_detections_inventory.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  if (items.length === 0) {
    return (
      <div className="rounded-xl border border-[#075985]/40 bg-[#061522]/50 p-6 text-center text-sm text-[#9DB7C9]">
        No objects exceeded the active confidence threshold in this media.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {/* Filter & Search Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex flex-wrap items-center gap-2 flex-1">
          <div className="relative min-w-[180px] flex-1 max-w-xs">
            <Search className="w-3.5 h-3.5 text-[#9DB7C9] absolute left-3 top-2.5" />
            <input
              type="text"
              placeholder="Search name, category, #ID, #track..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              className="w-full pl-8 pr-3 py-1.5 rounded-xl bg-[#061522] border border-[#075985] text-xs text-[#EAF6FF]"
            />
          </div>

          <select
            aria-label="Filter detections by category"
            value={categoryFilter}
            onChange={(e) => {
              setCategoryFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-2.5 py-1.5 text-xs text-[#EAF6FF]"
          >
            <option value="">All Categories</option>
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter detections by class"
            value={classFilter}
            onChange={(e) => {
              setClassFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-2.5 py-1.5 text-xs text-[#EAF6FF]"
          >
            <option value="">All Classes</option>
            {classes.map((cls) => (
              <option key={cls} value={cls}>
                {cls}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter detections by size"
            value={sizeBucket}
            onChange={(e) => {
              setSizeBucket(e.target.value as '' | 'small' | 'medium' | 'large');
              setPage(1);
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-2.5 py-1.5 text-xs text-[#EAF6FF]"
          >
            <option value="">All Sizes</option>
            <option value="small">Small (&lt;1% area)</option>
            <option value="medium">Medium (1–5% area)</option>
            <option value="large">Large (&gt;5% area)</option>
          </select>

          <select
            aria-label="Filter detections by region"
            value={regionFilter}
            onChange={(e) => {
              setRegionFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-2.5 py-1.5 text-xs text-[#EAF6FF]"
          >
            <option value="">All Regions</option>
            {regions.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>

          {showFrameInfo && (
            <input
              type="text"
              placeholder="Track ID..."
              value={trackFilter}
              onChange={(e) => {
                setTrackFilter(e.target.value);
                setPage(1);
              }}
              className="w-24 rounded-xl bg-[#061522] border border-[#075985] px-2.5 py-1.5 text-xs text-[#EAF6FF]"
            />
          )}

          <label className="flex items-center gap-2 text-xs text-[#9DB7C9] bg-[#061522] border border-[#075985] rounded-xl px-2.5 py-1.5">
            <span>Min Conf: {minConf}%</span>
            <input
              type="range"
              min={0}
              max={90}
              step={5}
              value={minConf}
              onChange={(e) => {
                setMinConf(Number(e.target.value));
                setPage(1);
              }}
              className="w-20 accent-[#00D5FF]"
            />
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={pageSize}
            onChange={(e) => {
              setPageSize(Number(e.target.value));
              setPage(1);
            }}
            className="rounded-xl bg-[#061522] border border-[#075985] px-2.5 py-1.5 text-xs text-[#EAF6FF]"
          >
            <option value={10}>10 / page</option>
            <option value={25}>25 / page</option>
            <option value={50}>50 / page</option>
          </select>

          <button
            type="button"
            onClick={downloadFilteredCsv}
            disabled={filtered.length === 0}
            className="px-3 py-1.5 rounded-xl bg-[#00D5FF]/15 border border-[#00D5FF]/40 text-xs text-[#00D5FF] inline-flex items-center gap-1.5 hover:bg-[#00D5FF]/25 disabled:opacity-40 cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
            Export Filtered CSV ({filtered.length})
          </button>

          {exportCsvHref && (
            <a
              href={exportCsvHref}
              className="px-3 py-1.5 rounded-xl bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF] inline-flex items-center gap-1.5 hover:border-[#00D5FF]"
            >
              <FileSpreadsheet className="w-3.5 h-3.5 text-[#00E0B8]" />
              Full CSV
            </a>
          )}
        </div>
      </div>

      {/* Table */}
      <div className="overflow-x-auto rounded-xl border border-[#075985]/45">
        <table className="w-full text-left text-xs">
          <thead className="bg-[#082A40]/90 text-[#9DB7C9] uppercase text-[11px] tracking-wider">
            <tr>
              <th className="px-3 py-2.5">
                <button type="button" onClick={() => toggleSort('id')} className="inline-flex items-center gap-1 cursor-pointer">
                  ID <ArrowUpDown className="w-3 h-3" />
                </button>
              </th>
              {showFrameInfo && (
                <th className="px-3 py-2.5">
                  <button type="button" onClick={() => toggleSort('timestamp')} className="inline-flex items-center gap-1 cursor-pointer">
                    Time / Track <ArrowUpDown className="w-3 h-3" />
                  </button>
                </th>
              )}
              <th className="px-3 py-2.5">
                <button type="button" onClick={() => toggleSort('class_name')} className="inline-flex items-center gap-1 cursor-pointer">
                  Object <ArrowUpDown className="w-3 h-3" />
                </button>
              </th>
              <th className="px-3 py-2.5">Category</th>
              <th className="px-3 py-2.5">
                <button type="button" onClick={() => toggleSort('confidence')} className="inline-flex items-center gap-1 cursor-pointer">
                  Confidence <ArrowUpDown className="w-3 h-3" />
                </button>
              </th>
              <th className="px-3 py-2.5">X</th>
              <th className="px-3 py-2.5">Y</th>
              <th className="px-3 py-2.5">
                <button type="button" onClick={() => toggleSort('pixel_width')} className="inline-flex items-center gap-1 cursor-pointer">
                  Width <ArrowUpDown className="w-3 h-3" />
                </button>
              </th>
              <th className="px-3 py-2.5">
                <button type="button" onClick={() => toggleSort('pixel_height')} className="inline-flex items-center gap-1 cursor-pointer">
                  Height <ArrowUpDown className="w-3 h-3" />
                </button>
              </th>
              <th className="px-3 py-2.5">
                <button type="button" onClick={() => toggleSort('area_px2')} className="inline-flex items-center gap-1 cursor-pointer">
                  Area (px²) <ArrowUpDown className="w-3 h-3" />
                </button>
              </th>
              <th className="px-3 py-2.5">Area %</th>
              <th className="px-3 py-2.5">
                <button type="button" onClick={() => toggleSort('position')} className="inline-flex items-center gap-1 cursor-pointer">
                  Position <ArrowUpDown className="w-3 h-3" />
                </button>
              </th>
              <th className="px-3 py-2.5">Physical Size</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#075985]/30 bg-[#061522]/60">
            {pageRows.map(({ item, displayId }) => {
              const isSelected = highlightedId === displayId;
              const hazard = getHazardForClass(item.class_name);
              return (
                <tr
                  key={displayId}
                  onClick={() => onRowClick?.(displayId)}
                  className={`transition-colors ${onRowClick ? 'cursor-pointer' : ''} ${
                    isSelected ? 'bg-[#00D5FF]/15' : 'hover:bg-[#082A40]/55'
                  }`}
                >
                  <td className="px-3 py-2 text-[#00D5FF] font-mono">#{displayId}</td>
                  {showFrameInfo && (
                    <td className="px-3 py-2 font-mono text-[#9DB7C9]">
                      {item.timestamp_sec != null ? `${item.timestamp_sec.toFixed(2)}s` : `f${item.frame_index}`}
                      {item.track_id != null ? ` · #${item.track_id}` : ''}
                    </td>
                  )}
                  <td className="px-3 py-2 font-semibold text-[#EAF6FF]">
                    <div className="inline-flex items-center gap-1.5 flex-wrap">
                      <span>{item.class_name}</span>
                      {hazard && (
                        <span
                          title={hazard.reason}
                          className={`px-1.5 py-0.5 rounded text-[10px] font-semibold border ${
                            hazard.severity === 'dangerous'
                              ? 'bg-[#FF5C68]/20 text-[#FF5C68] border-[#FF5C68]/45'
                              : 'bg-[#FFB547]/20 text-[#FFB547] border-[#FFB547]/45'
                          }`}
                        >
                          {hazard.badge}
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="px-3 py-2">
                    <span
                      className={`inline-flex px-2 py-0.5 rounded-full text-[11px] border ${
                        CATEGORY_BADGE[item.category] ?? 'bg-[#075985]/30 text-[#EAF6FF] border-[#075985]'
                      }`}
                    >
                      {item.category}
                    </span>
                  </td>
                  <td className="px-3 py-2 font-mono text-[#00E0B8]">{(item.confidence * 100).toFixed(1)}%</td>
                  <td className="px-3 py-2 font-mono text-[#9DB7C9]">{Math.round(item.bbox.x1)}</td>
                  <td className="px-3 py-2 font-mono text-[#9DB7C9]">{Math.round(item.bbox.y1)}</td>
                  <td className="px-3 py-2 font-mono text-[#EAF6FF]">{Math.round(item.measurements.width_px)} px</td>
                  <td className="px-3 py-2 font-mono text-[#EAF6FF]">{Math.round(item.measurements.height_px)} px</td>
                  <td className="px-3 py-2 font-mono text-[#9DB7C9]">{Math.round(item.measurements.area_px2).toLocaleString()}</td>
                  <td className="px-3 py-2 font-mono text-[#00D5FF]">{item.measurements.frame_coverage_pct.toFixed(2)}%</td>
                  <td className="px-3 py-2 text-[#9DB7C9]">{item.measurements.relative_position}</td>
                  <td className="px-3 py-2 text-[#9DB7C9]">
                    {cmPerPx && cmPerPx > 0 ? (
                      <span className="font-mono text-[#FFB547]">
                        {(item.measurements.width_px * cmPerPx).toFixed(1)} × {(item.measurements.height_px * cmPerPx).toFixed(1)} cm
                      </span>
                    ) : (
                      <span className="text-[11px] text-[#9DB7C9]">
                        Real-world size unavailable — image calibration required.
                      </span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Pagination Footer */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#9DB7C9]">
        <span>
          Showing {filtered.length === 0 ? 0 : (safePage - 1) * pageSize + 1}–{Math.min(safePage * pageSize, filtered.length)} of{' '}
          {filtered.length} detection(s)
        </span>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={safePage <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="px-2.5 py-1 rounded-lg border border-[#075985] disabled:opacity-40 cursor-pointer"
          >
            Prev
          </button>
          <span className="font-mono">
            {safePage} / {totalPages}
          </span>
          <button
            type="button"
            disabled={safePage >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            className="px-2.5 py-1 rounded-lg border border-[#075985] disabled:opacity-40 cursor-pointer"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
};
