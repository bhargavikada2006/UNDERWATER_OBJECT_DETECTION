import React, { useState } from 'react';
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  Download,
  Eye,
  FileText,
  ShieldAlert,
} from 'lucide-react';
import { api } from '../../services/api';
import type { DetectionRecordResponse } from '../../types/api';

function buildPlainTextReport(record: DetectionRecordResponse): string {
  const su = record.scene_understanding;
  if (!su) return record.scene_summary;

  const lines = [
    `AQUAVISION AI — INTELLIGENT SCENE UNDERSTANDING REPORT`,
    `File: ${record.media_filename} (${record.media_type})`,
    `Model: ${record.model_name} (${record.model_version})`,
    `Timestamp: ${new Date(record.upload_timestamp).toISOString()}`,
    ``,
    `OVERALL SCENE SUMMARY`,
    su.overall_description,
    ``,
    `OBJECT INVENTORY`,
    ...(su.object_details.length > 0
      ? su.object_details.map(
          (o) =>
            `- ${o.class_name} [${o.category}]: ${o.count} detection(s), conf ${(o.min_confidence * 100).toFixed(
              1,
            )}%–${(o.max_confidence * 100).toFixed(1)}% (avg ${(o.avg_confidence * 100).toFixed(1)}%), dominant region: ${
              o.dominant_position
            }${o.estimated_tracks != null ? `, ~${o.estimated_tracks} track(s)` : ''}`,
        )
      : ['- No supported objects detected above threshold.']),
    ``,
    `SPATIAL OBSERVATIONS`,
    ...su.spatial_observations.map((s) => `- ${s}`),
    ``,
    `CONFIDENCE & UNCERTAINTY`,
    `- ${su.confidence_overview.uncertainty_assessment}`,
    ``,
    `ENVIRONMENTAL / OPTICAL OBSERVATIONS`,
    ...su.environmental_observations.map((e) => `- ${e}`),
    ``,
    `EVIDENCE SEPARATION & UNSUPPORTED INTERPRETATIONS`,
    `- Model Detections: ${su.uncertainty.model_detections}`,
    `- Visual Observations: ${su.uncertainty.visual_observations}`,
    `- Estimates: ${su.uncertainty.estimates}`,
    `- Unsupported (Not Inferred): ${su.uncertainty.unsupported_interpretations.join('; ')}`,
  ];
  return lines.join('\n');
}

export const SceneUnderstandingCard: React.FC<{ record: DetectionRecordResponse }> = ({ record }) => {
  const su = record.scene_understanding;
  const [copied, setCopied] = useState(false);
  const [expanded, setExpanded] = useState(false);

  if (!su) return null;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(buildPlainTextReport(record));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // clipboard fallback ignored
    }
  };

  const handleDownloadTxt = () => {
    const blob = new Blob([buildPlainTextReport(record)], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${record.media_filename.replace(/\.[^/.]+$/, '')}_scene_summary.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="glass-panel rounded-2xl p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Eye className="w-5 h-5 text-[#00D5FF]" />
          <div>
            <h2 className="text-base font-semibold text-[#EAF6FF]">Intelligent Scene Understanding</h2>
            <p className="text-xs text-[#9DB7C9]">
              Generated strictly from verified detections, spatial regions, and optical image measurements.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void handleCopy()}
            className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF] inline-flex items-center gap-1.5 hover:border-[#00D5FF] cursor-pointer"
          >
            {copied ? <Check className="w-3.5 h-3.5 text-[#35D07F]" /> : <Copy className="w-3.5 h-3.5 text-[#00D5FF]" />}
            {copied ? 'Copied' : 'Copy Summary'}
          </button>
          <button
            type="button"
            onClick={handleDownloadTxt}
            className="px-3 py-1.5 rounded-lg bg-[#082A40] border border-[#075985] text-xs text-[#EAF6FF] inline-flex items-center gap-1.5 hover:border-[#00E0B8] cursor-pointer"
          >
            <Download className="w-3.5 h-3.5 text-[#00E0B8]" />
            Download Summary
          </button>
          <a
            href={api.reportDownloadUrl('html', record.id)}
            className="px-3 py-1.5 rounded-lg bg-[#00D5FF] text-[#061522] font-semibold text-xs inline-flex items-center gap-1.5"
          >
            <FileText className="w-3.5 h-3.5" />
            Export to Report
          </a>
        </div>
      </div>

      {/* Overall Natural-Language Description */}
      <div className="rounded-xl bg-[#061522]/80 border border-[#00D5FF]/30 p-4 text-sm text-[#EAF6FF] leading-relaxed">
        {su.overall_description}
      </div>

      {/* Categories & Confidence Overview */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="glass-subtle rounded-xl p-4 space-y-2">
          <div className="text-xs font-semibold uppercase tracking-wider text-[#9DB7C9]">Category Summary</div>
          {Object.keys(su.categories_summary).length > 0 ? (
            <div className="flex flex-wrap gap-2">
              {Object.entries(su.categories_summary).map(([cat, cnt]) => (
                <span key={cat} className="px-2.5 py-1 rounded-full bg-[#00E0B8]/15 border border-[#00E0B8]/35 text-xs text-[#EAF6FF]">
                  {cat}: <strong className="text-[#00E0B8]">{cnt}</strong>
                </span>
              ))}
            </div>
          ) : (
            <p className="text-xs text-[#9DB7C9]">No categories detected.</p>
          )}
        </div>

        <div className="glass-subtle rounded-xl p-4 space-y-1.5">
          <div className="text-xs font-semibold uppercase tracking-wider text-[#9DB7C9]">Confidence &amp; Uncertainty</div>
          <p className="text-xs text-[#EAF6FF]">{su.confidence_overview.uncertainty_assessment}</p>
          <div className="flex flex-wrap gap-3 text-[11px] text-[#9DB7C9] pt-1">
            <span>High (≥70%): <strong className="text-[#35D07F]">{su.confidence_overview.high_conf_count}</strong></span>
            <span>Med (40–70%): <strong className="text-[#00D5FF]">{su.confidence_overview.medium_conf_count}</strong></span>
            <span>Low (&lt;40%): <strong className="text-[#FFB547]">{su.confidence_overview.low_conf_count}</strong></span>
          </div>
        </div>
      </div>

      {/* Per-Class Object Details */}
      {su.object_details.length > 0 && (
        <div className="space-y-2">
          <div className="text-xs font-semibold uppercase tracking-wider text-[#9DB7C9]">Detected Object Details</div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {su.object_details.map((obj) => (
              <div key={obj.class_name} className="glass-subtle rounded-xl p-3 space-y-1.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-[#EAF6FF]">{obj.class_name}</span>
                  <span className="font-mono text-[#00D5FF]">{obj.count} instance(s)</span>
                </div>
                <div className="text-[11px] text-[#9DB7C9]">Category: {obj.category}</div>
                <div className="text-[11px] text-[#00E0B8] font-mono">
                  Conf: {(obj.min_confidence * 100).toFixed(0)}%–{(obj.max_confidence * 100).toFixed(0)}% (avg{' '}
                  {(obj.avg_confidence * 100).toFixed(1)}%)
                </div>
                <div className="text-[11px] text-[#9DB7C9]">
                  Dominant region: <span className="text-[#EAF6FF]">{obj.dominant_position}</span> • Avg area:{' '}
                  {Math.round(obj.avg_area_px2).toLocaleString()} px² ({obj.avg_coverage_pct.toFixed(2)}%)
                </div>
                {obj.estimated_tracks != null && (
                  <div className="text-[11px] text-[#FFB547]">
                    ~{obj.estimated_tracks} est. track(s)
                    {obj.time_intervals.length > 0 ? ` • ${obj.time_intervals.slice(0, 2).join(', ')}` : ''}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Spatial & Environmental Observations */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
        <div className="glass-subtle rounded-xl p-4 space-y-1.5">
          <div className="font-semibold text-[#EAF6FF]">Spatial Observations</div>
          <ul className="list-disc list-inside space-y-1 text-[#9DB7C9]">
            {su.spatial_observations.map((obs, i) => (
              <li key={i}>{obs}</li>
            ))}
          </ul>
        </div>

        <div className="glass-subtle rounded-xl p-4 space-y-1.5">
          <div className="font-semibold text-[#EAF6FF]">Optical &amp; Environmental Observations</div>
          <ul className="list-disc list-inside space-y-1 text-[#9DB7C9]">
            {su.environmental_observations.map((obs, i) => (
              <li key={i}>{obs}</li>
            ))}
          </ul>
        </div>
      </div>

      {/* Expandable Evidence & Uncertainty Separation */}
      <div className="border-t border-[#075985]/40 pt-3">
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          className="text-xs text-[#00D5FF] inline-flex items-center gap-1.5 hover:underline cursor-pointer"
        >
          <ShieldAlert className="w-4 h-4" />
          {expanded ? 'Hide Evidence & Uncertainty Breakdown' : 'Expand Evidence & Uncertainty Details'}
          {expanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
        </button>

        {expanded && (
          <div className="mt-3 rounded-xl bg-[#061522]/80 border border-[#075985]/50 p-4 space-y-2.5 text-xs text-[#9DB7C9]">
            {su.video_observations.length > 0 && (
              <div>
                <div className="font-semibold text-[#00D5FF] mb-1">Video Temporal &amp; Motion Summary</div>
                <ul className="list-disc list-inside space-y-0.5">
                  {su.video_observations.map((v, i) => (
                    <li key={i}>{v}</li>
                  ))}
                </ul>
              </div>
            )}
            <p><strong className="text-[#EAF6FF]">Model Detections:</strong> {su.uncertainty.model_detections}</p>
            <p><strong className="text-[#EAF6FF]">Visual Observations:</strong> {su.uncertainty.visual_observations}</p>
            <p><strong className="text-[#EAF6FF]">Estimates:</strong> {su.uncertainty.estimates}</p>
            <div className="flex items-start gap-2 text-[#FFB547] pt-1">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>
                <strong>Unsupported / Not Inferred:</strong> {su.uncertainty.unsupported_interpretations.join(' · ')}
              </span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
