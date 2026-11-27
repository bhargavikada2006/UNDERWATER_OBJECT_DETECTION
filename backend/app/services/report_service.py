from __future__ import annotations

import csv
import html
import io
from datetime import datetime, timezone
from typing import Dict, List

from sqlalchemy.orm import Session

from app.db.models import DetectionRecord
from app.schemas.report import ReportSummaryResponse
from app.services.image_processor import compute_relative_position
from app.services.scene_spatial import assign_region
from app.services.taxonomy import CATEGORY_WASTE, is_waste_category, map_class_to_category


def record_items_to_csv(record: DetectionRecord) -> str:
    """Export a detection record's inventory and pixel measurements as CSV."""
    output = io.StringIO()
    writer = csv.writer(output)
    w = max(int(record.width_px or 1), 1)
    h = max(int(record.height_px or 1), 1)
    writer.writerow([
        "record_id",
        "media_filename",
        "media_type",
        "model_name",
        "model_version",
        "frame_index",
        "timestamp_sec",
        "track_id",
        "class_id",
        "class_name",
        "category",
        "confidence",
        "x1_px",
        "y1_px",
        "x2_px",
        "y2_px",
        "width_px",
        "height_px",
        "area_px2",
        "frame_coverage_pct",
        "center_x_px",
        "center_y_px",
        "relative_position",
        "physical_size_status",
    ])
    for item in record.items or []:
        rel_pos = compute_relative_position(float(item.center_x or 0.0), float(item.center_y or 0.0), w, h)
        writer.writerow([
            record.id,
            record.media_filename,
            record.media_type,
            record.model_name,
            record.model_version,
            item.frame_index,
            item.timestamp_sec if item.timestamp_sec is not None else "",
            item.track_id if item.track_id is not None else "",
            item.class_id,
            item.class_name,
            item.category,
            round(item.confidence, 4),
            round(item.x1, 2),
            round(item.y1, 2),
            round(item.x2, 2),
            round(item.y2, 2),
            round(item.pixel_width, 2),
            round(item.pixel_height, 2),
            round(item.pixel_area, 2),
            round(item.frame_coverage_pct, 3),
            round(item.center_x, 2),
            round(item.center_y, 2),
            rel_pos,
            "Real-world size unavailable — image calibration required.",
        ])
    return output.getvalue()


def record_waste_to_csv(record: DetectionRecord) -> str:
    """Export only Waste & Pollution detections for a record."""
    output = io.StringIO()
    writer = csv.writer(output)
    w = max(int(record.width_px or 1), 1)
    h = max(int(record.height_px or 1), 1)
    writer.writerow([
        "record_id",
        "media_filename",
        "frame_index",
        "timestamp_sec",
        "track_id",
        "class_name",
        "confidence",
        "x1_px",
        "y1_px",
        "x2_px",
        "y2_px",
        "width_px",
        "height_px",
        "area_px2",
        "frame_coverage_pct",
        "spatial_region_3x3",
    ])
    for it in record.items or []:
        if not is_waste_category(it.category, it.class_name):
            continue
        _, _, reg = assign_region(float(it.center_x or 0.0), float(it.center_y or 0.0), w, h, 3)
        writer.writerow([
            record.id,
            record.media_filename,
            it.frame_index,
            it.timestamp_sec if it.timestamp_sec is not None else "",
            it.track_id if it.track_id is not None else "",
            it.class_name,
            round(it.confidence, 4),
            round(it.x1, 2),
            round(it.y1, 2),
            round(it.x2, 2),
            round(it.y2, 2),
            round(it.pixel_width, 2),
            round(it.pixel_height, 2),
            round(it.pixel_area, 2),
            round(it.frame_coverage_pct, 3),
            reg,
        ])
    return output.getvalue()


def record_spatial_to_csv(record: DetectionRecord) -> str:
    """Export normalized coordinates and 3x3 / 4x4 region assignments for every detection."""
    output = io.StringIO()
    writer = csv.writer(output)
    w = max(int(record.width_px or 1), 1)
    h = max(int(record.height_px or 1), 1)
    writer.writerow([
        "record_id",
        "media_filename",
        "frame_index",
        "track_id",
        "class_name",
        "category",
        "confidence",
        "center_x_px",
        "center_y_px",
        "norm_center_x",
        "norm_center_y",
        "region_3x3",
        "region_4x4",
        "area_px2",
        "frame_coverage_pct",
        "coordinate_note",
    ])
    for it in record.items or []:
        cx = float(it.center_x or 0.0)
        cy = float(it.center_y or 0.0)
        _, _, r3 = assign_region(cx, cy, w, h, 3)
        _, _, r4 = assign_region(cx, cy, w, h, 4)
        writer.writerow([
            record.id,
            record.media_filename,
            it.frame_index,
            it.track_id if it.track_id is not None else "",
            it.class_name,
            it.category,
            round(it.confidence, 4),
            round(cx, 2),
            round(cy, 2),
            round(max(0.0, min(1.0, cx / w)), 4),
            round(max(0.0, min(1.0, cy / h)), 4),
            r3,
            r4,
            round(float(it.pixel_area or 0.0), 2),
            round(float(it.frame_coverage_pct or 0.0), 3),
            "Image-relative coordinates only (not geographic)",
        ])
    return output.getvalue()


def record_tracks_to_csv(record: DetectionRecord) -> str:
    """Export estimated multi-frame video tracks as CSV."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "record_id",
        "media_filename",
        "track_id",
        "class_id",
        "class_name",
        "category",
        "first_seen_frame",
        "last_seen_frame",
        "first_seen_sec",
        "last_seen_sec",
        "duration_sec",
        "frame_appearances",
        "min_confidence",
        "max_confidence",
        "avg_confidence",
        "movement_direction",
        "tracking_note",
    ])
    for trk in record.tracks or []:
        writer.writerow([
            record.id,
            record.media_filename,
            trk.track_id,
            trk.class_id,
            trk.class_name,
            trk.category,
            trk.first_seen_frame,
            trk.last_seen_frame,
            trk.first_seen_sec,
            trk.last_seen_sec,
            trk.duration_sec,
            trk.frame_appearances,
            trk.min_confidence,
            trk.max_confidence,
            trk.avg_confidence,
            trk.movement_direction,
            "Estimated motion-based track ID (not permanent identity)",
        ])
    return output.getvalue()


def record_waste_to_csv(record: DetectionRecord) -> str:
    """Export only Waste & Pollution detections for a record."""
    output = io.StringIO()
    writer = csv.writer(output)
    w = max(int(record.width_px or 1), 1)
    h = max(int(record.height_px or 1), 1)
    writer.writerow([
        "record_id",
        "media_filename",
        "frame_index",
        "timestamp_sec",
        "track_id",
        "class_name",
        "confidence",
        "x1_px",
        "y1_px",
        "x2_px",
        "y2_px",
        "width_px",
        "height_px",
        "area_px2",
        "frame_coverage_pct",
        "spatial_region_3x3",
    ])
    for it in record.items or []:
        if not is_waste_category(it.category, it.class_name):
            continue
        _, _, reg = assign_region(float(it.center_x or 0.0), float(it.center_y or 0.0), w, h, 3)
        writer.writerow([
            record.id,
            record.media_filename,
            it.frame_index,
            it.timestamp_sec if it.timestamp_sec is not None else "",
            it.track_id if it.track_id is not None else "",
            it.class_name,
            round(it.confidence, 4),
            round(it.x1, 2),
            round(it.y1, 2),
            round(it.x2, 2),
            round(it.y2, 2),
            round(it.pixel_width, 2),
            round(it.pixel_height, 2),
            round(it.pixel_area, 2),
            round(it.frame_coverage_pct, 3),
            reg,
        ])
    return output.getvalue()


def record_spatial_to_csv(record: DetectionRecord) -> str:
    """Export normalized coordinates and 3x3 / 4x4 region assignments for every detection."""
    output = io.StringIO()
    writer = csv.writer(output)
    w = max(int(record.width_px or 1), 1)
    h = max(int(record.height_px or 1), 1)
    writer.writerow([
        "record_id",
        "media_filename",
        "frame_index",
        "track_id",
        "class_name",
        "category",
        "confidence",
        "center_x_px",
        "center_y_px",
        "norm_center_x",
        "norm_center_y",
        "region_3x3",
        "region_4x4",
        "area_px2",
        "frame_coverage_pct",
        "coordinate_note",
    ])
    for it in record.items or []:
        cx = float(it.center_x or 0.0)
        cy = float(it.center_y or 0.0)
        _, _, r3 = assign_region(cx, cy, w, h, 3)
        _, _, r4 = assign_region(cx, cy, w, h, 4)
        writer.writerow([
            record.id,
            record.media_filename,
            it.frame_index,
            it.track_id if it.track_id is not None else "",
            it.class_name,
            it.category,
            round(it.confidence, 4),
            round(cx, 2),
            round(cy, 2),
            round(max(0.0, min(1.0, cx / w)), 4),
            round(max(0.0, min(1.0, cy / h)), 4),
            r3,
            r4,
            round(float(it.pixel_area or 0.0), 2),
            round(float(it.frame_coverage_pct or 0.0), 3),
            "Image-relative coordinates only (not geographic)",
        ])
    return output.getvalue()


def build_report_summary(db: Session, record_id: str | None = None) -> ReportSummaryResponse:
    """Aggregate real SQLite records into a structured report summary."""
    query = db.query(DetectionRecord).order_by(DetectionRecord.upload_timestamp.desc())
    if record_id:
        records = query.filter(DetectionRecord.id == record_id).all()
        scope = f"Single record ({record_id})"
    else:
        records = query.all()
        scope = "All stored detection records"

    class_counts: Dict[str, int] = {}
    category_counts: Dict[str, int] = {}
    models_used: List[str] = []
    confidences: List[float] = []
    total_detections = 0
    waste_detections = 0

    for rec in records:
        if rec.model_name not in models_used:
            models_used.append(rec.model_name)
        total_detections += int(rec.total_detections)
        for cls_name, cnt in (rec.class_counts or {}).items():
            class_counts[cls_name] = class_counts.get(cls_name, 0) + int(cnt)
            if is_waste_category(map_class_to_category(cls_name), cls_name):
                waste_detections += int(cnt)
        for cat_name, cnt in (rec.category_counts or {}).items():
            category_counts[cat_name] = category_counts.get(cat_name, 0) + int(cnt)
        for item in rec.items or []:
            confidences.append(float(item.confidence))

    avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else 0.0

    return ReportSummaryResponse(
        generated_at=datetime.now(timezone.utc),
        scope=scope,
        total_records=len(records),
        images_count=sum(1 for r in records if r.media_type == "image"),
        videos_count=sum(1 for r in records if r.media_type == "video"),
        total_detections=total_detections,
        avg_confidence=avg_conf,
        waste_detections=waste_detections,
        class_counts=class_counts,
        category_counts=category_counts,
        models_used=models_used,
        records_included=[r.id for r in records],
        limitations_note=(
            "All object counts and bounding boxes reflect actual detections produced by the loaded neural network weights. "
            "Spatial sizes are reported in uncalibrated pixel units."
        ),
    )


def render_html_report(summary: ReportSummaryResponse, records: List[DetectionRecord]) -> str:
    """Render a standalone printable HTML report from real database records."""
    rows_html = ""
    for rec in records:
        top_classes = ", ".join(f"{k}: {v}" for k, v in (rec.class_counts or {}).items()) or "None"
        summary_note = html.escape(rec.notes or "")
        w = max(int(rec.width_px or 1), 1)
        h = max(int(rec.height_px or 1), 1)
        reg_counts: Dict[str, int] = {}
        for it in rec.items or []:
            _, _, rlabel = assign_region(float(it.center_x or 0.0), float(it.center_y or 0.0), w, h, 3)
            reg_counts[rlabel] = reg_counts.get(rlabel, 0) + 1
        top_reg = max(reg_counts.items(), key=lambda kv: kv[1])[0] if reg_counts else "N/A"
        rows_html += (
            f"<tr>"
            f"<td>{html.escape(rec.media_filename)}</td>"
            f"<td>{html.escape(rec.media_type)}</td>"
            f"<td>{rec.upload_timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}</td>"
            f"<td>{rec.total_detections}</td>"
            f"<td>{rec.avg_confidence * 100:.1f}%</td>"
            f"<td>{html.escape(top_reg)}</td>"
            f"<td>{html.escape(top_classes)}<br/><span class='muted'>{summary_note}</span></td>"
            f"</tr>"
        )

    class_rows = "".join(
        f"<li><strong>{html.escape(k)}</strong>: {v}</li>"
        for k, v in sorted(summary.class_counts.items(), key=lambda kv: kv[1], reverse=True)
    ) or "<li>No detections recorded.</li>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>AquaVision AI Inspection Report</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background: #061522; color: #EAF6FF; margin: 32px; }}
  .card {{ background: #082A40; border: 1px solid #075985; border-radius: 12px; padding: 20px; margin-bottom: 20px; }}
  h1, h2 {{ color: #00D5FF; margin-top: 0; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 12px; }}
  th, td {{ border-bottom: 1px solid #075985; padding: 10px; text-align: left; font-size: 14px; }}
  th {{ color: #00E0B8; }}
  .muted {{ color: #9DB7C9; font-size: 13px; }}
</style>
</head>
<body>
  <div class="card">
    <h1>AquaVision AI — Underwater Inspection Report</h1>
    <p class="muted">Generated: {summary.generated_at.strftime('%Y-%m-%d %H:%M:%S UTC')} | Scope: {html.escape(summary.scope)}</p>
    <p><strong>Records:</strong> {summary.total_records} ({summary.images_count} images, {summary.videos_count} videos) |
       <strong>Total Detections:</strong> {summary.total_detections} |
       <strong>Avg Confidence:</strong> {summary.avg_confidence * 100:.1f}% |
       <strong>Waste Detections:</strong> {summary.waste_detections}</p>
    <p class="muted">{html.escape(summary.limitations_note)}</p>
  </div>
  <div class="card">
    <h2>Detected Classes</h2>
    <ul>{class_rows}</ul>
  </div>
  <div class="card">
    <h2>Analyzed Media Records</h2>
    <table>
      <thead><tr><th>Filename</th><th>Type</th><th>Timestamp</th><th>Detections</th><th>Avg Conf</th><th>Top Spatial Zone</th><th>Classes &amp; Summary</th></tr></thead>
      <tbody>{rows_html or '<tr><td colspan="7">No records found.</td></tr>'}</tbody>
    </table>
  </div>
</body>
</html>"""


def global_waste_to_csv(db: Session) -> str:
    """Export all Waste & Pollution detections across persisted DB records as CSV."""
    from app.services.analytics_service import compute_pollution_summary

    summary = compute_pollution_summary(db)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Section", "Name / Record", "Value / Count", "Details"])
    writer.writerow(["Summary", "Total Records Analyzed", summary.total_records_analyzed, ""])
    writer.writerow(["Summary", "Polluted Records", summary.polluted_records_count, ""])
    writer.writerow(["Summary", "Total Waste Detections", summary.total_waste_detections, f"WasteShare={summary.waste_share_pct}%"])
    writer.writerow(["Summary", "Avg Waste Confidence", f"{summary.avg_waste_confidence * 100:.2f}%", ""])
    writer.writerow(["Summary", "Avg Waste Frame Coverage", f"{summary.avg_waste_coverage_pct}%", ""])
    for cls_name, cnt in summary.waste_class_counts.items():
        writer.writerow(["Waste Class", cls_name, cnt, ""])
    for z in summary.waste_spatial_zones:
        writer.writerow(["Spatial Waste Zone", z.zone_label, z.waste_count, ""])
    for rec in summary.polluted_records:
        writer.writerow([
            "Polluted Media Record",
            rec.media_filename,
            rec.total_detections,
            f"ID={rec.id}; Type={rec.media_type}; Classes={','.join(rec.top_classes)}",
        ])
    return output.getvalue()


def find_matching_enhanced_path(db: Session, record: DetectionRecord) -> str | None:
    """Find latest persisted enhanced image matching this record's original upload path or filename."""
    from app.db.models import EnhancementRecord
    from app.core.security import resolve_storage_path

    candidates = (
        db.query(EnhancementRecord)
        .filter(
            (EnhancementRecord.original_file_path == record.original_file_path)
            | (EnhancementRecord.filename == record.media_filename)
        )
        .order_by(EnhancementRecord.created_at.desc())
        .all()
    )
    for c in candidates:
        p = resolve_storage_path(c.enhanced_file_path)
        if p and p.exists() and p.is_file():
            return c.enhanced_file_path
    return None


def _build_available_exports(db: Session, report: "GeneratedReport") -> List[Dict[str, str]]:
    from app.db.models import DetectionRecord

    exports: List[Dict[str, str]] = [
        {"label": "Download PDF Report", "url": f"/api/reports/history/{report.id}/pdf", "kind": "pdf"},
        {"label": "Download ZIP Package", "url": f"/api/reports/history/{report.id}/zip", "kind": "zip"},
    ]
    rtype = report.report_type
    if rtype in {"single_image", "video", "waste"} and report.record_id:
        rec = db.query(DetectionRecord).filter(DetectionRecord.id == report.record_id).first()
        if rec:
            exports.append({"label": "Detection Inventory CSV", "url": f"/api/export/{rec.id}/csv", "kind": "csv"})
            exports.append({"label": "Spatial Regions CSV", "url": f"/api/export/{rec.id}/spatial/csv", "kind": "csv"})
            exports.append({"label": "Waste CSV", "url": f"/api/export/{rec.id}/waste/csv", "kind": "csv"})
            exports.append({"label": "JSON Summary", "url": f"/api/export/{rec.id}/json", "kind": "json"})
            if rec.media_type == "image":
                exports.append({"label": "Original Image", "url": f"/api/export/{rec.id}/media?kind=original", "kind": "image"})
                if rec.processed_file_path:
                    exports.append({"label": "Annotated Image", "url": f"/api/export/{rec.id}/media?kind=annotated", "kind": "image"})
                if find_matching_enhanced_path(db, rec):
                    exports.append({"label": "Enhanced Image", "url": f"/api/export/{rec.id}/media?kind=enhanced", "kind": "image"})
                exports.append({"label": "Spatial Heatmap PNG", "url": f"/api/export/{rec.id}/media?kind=heatmap", "kind": "image"})
            else:
                if rec.processed_file_path:
                    exports.append({"label": "Processed Video", "url": f"/api/export/{rec.id}/media?kind=processed_video", "kind": "video"})
                exports.append({"label": "Video Tracking CSV", "url": f"/api/export/{rec.id}/tracks/csv", "kind": "csv"})
    elif rtype == "waste":
        exports.append({"label": "Global Marine Waste CSV", "url": "/api/reports/export/waste/csv", "kind": "csv"})
    elif rtype == "batch" and report.batch_id:
        exports.append({"label": "Batch Summary CSV", "url": f"/api/batches/{report.batch_id}/export/csv", "kind": "csv"})
        exports.append({"label": "Full Batch Media ZIP", "url": f"/api/batches/{report.batch_id}/export/zip", "kind": "zip"})
    elif rtype == "comparison" and report.record_a_id and report.record_b_id:
        exports.append({
            "label": "Comparison CSV",
            "url": f"/api/compare/export/csv?record_a_id={report.record_a_id}&record_b_id={report.record_b_id}",
            "kind": "csv",
        })
        exports.append({
            "label": "Comparison HTML",
            "url": f"/api/compare/export/report?record_a_id={report.record_a_id}&record_b_id={report.record_b_id}",
            "kind": "html",
        })
    elif rtype == "analytics":
        exports.append({"label": "Analytics CSV", "url": "/api/analytics/export/csv", "kind": "csv"})
        exports.append({"label": "Analytics Binary PDF", "url": "/api/analytics/export/pdf", "kind": "pdf"})
    return exports


def report_to_schema(db: Session, report: "GeneratedReport") -> "GeneratedReportOut":
    from app.schemas.report import GeneratedReportOut

    return GeneratedReportOut(
        id=report.id,
        report_type=report.report_type,
        title=report.title,
        scope_label=report.scope_label,
        record_id=report.record_id,
        batch_id=report.batch_id,
        record_a_id=report.record_a_id,
        record_b_id=report.record_b_id,
        total_detections=report.total_detections,
        waste_detections=report.waste_detections,
        avg_confidence=report.avg_confidence,
        pdf_url=f"/api/reports/history/{report.id}/pdf" if report.pdf_file_path else None,
        zip_url=f"/api/reports/history/{report.id}/zip",
        snapshot=report.snapshot or {},
        created_at=report.created_at,
        available_exports=_build_available_exports(db, report),
    )


def create_and_persist_report(db: Session, req: "CreateReportRequest") -> "GeneratedReport":
    """Build real report data + multi-page vector PDF for any of the 6 supported report types and store in SQLite."""
    import uuid
    from fastapi import HTTPException
    from app.core.config import EXPORTS_DIR
    from app.core.security import sanitize_filename, to_storage_relative
    from app.db.models import BatchJob, GeneratedReport
    from app.services.analytics_service import compute_analytics, compute_pollution_summary, compute_waste_record_detail, media_url
    from app.services.batch_service import batch_to_response
    from app.services.comparison_service import compare_detection_records
    from app.services.model_adapter import model_manager
    from app.services.report_pdf import LIMITATIONS_STANDARD, _load_rgb_thumbnail, render_professional_pdf_bytes
    from app.services.scene_spatial import build_scene_understanding, compute_spatial_analysis, render_spatial_heatmap_png

    valid_types = {"single_image", "video", "batch", "comparison", "waste", "analytics"}
    rtype = req.report_type.strip().lower()
    if rtype not in valid_types:
        raise HTTPException(status_code=400, detail=f"Unsupported report type '{req.report_type}'.")

    report_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    device = model_manager.get_status().device
    heatmap_bytes = None
    image_panels = []
    tracking_lines: List[str] = []
    spatial_lines: List[str] = []
    waste_summary_text: str | None = None
    table_title = "Detection Inventory"
    table_headers: List[str] = []
    table_rows: List[List[str]] = []
    snapshot: Dict[str, object] = {}
    waste_count = 0
    total_det = 0
    avg_conf = 0.0
    class_counts: Dict[str, int] = {}
    category_counts: Dict[str, int] = {}
    metadata_pairs = []
    kpis = []
    summary_text = ""

    if rtype in {"single_image", "video"}:
        if not req.record_id:
            raise HTTPException(status_code=400, detail="record_id is required for single image or video reports.")
        rec = db.query(DetectionRecord).filter(DetectionRecord.id == req.record_id).first()
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Record '{req.record_id}' not found.")
        if rtype == "single_image" and rec.media_type != "image":
            raise HTTPException(status_code=400, detail="Selected record is not an image.")
        if rtype == "video" and rec.media_type != "video":
            raise HTTPException(status_code=400, detail="Selected record is not a video.")

        su = build_scene_understanding(rec)
        sp = compute_spatial_analysis(rec, grid_size=3)
        heatmap_bytes = render_spatial_heatmap_png(rec)
        w = max(int(rec.width_px or 1), 1)
        h = max(int(rec.height_px or 1), 1)

        class_counts = dict(rec.class_counts or {})
        category_counts = dict(rec.category_counts or {})
        total_det = int(rec.total_detections)
        avg_conf = float(rec.avg_confidence)
        waste_count = sum(
            int(cnt) for cls_n, cnt in class_counts.items()
            if is_waste_category(map_class_to_category(cls_n), cls_n)
        )
        title = (req.custom_title or "").strip() or (
            f"{'Image Analysis' if rtype == 'single_image' else 'Video Analysis'} Report — {rec.media_filename}"
        )
        scope_label = rec.media_filename
        summary_text = rec.notes or su.overall_description
        spatial_lines = list(sp.spatial_summary.observations or [])
        if waste_count > 0:
            waste_detail = compute_waste_record_detail(rec)
            waste_summary_text = waste_detail.waste_summary

        metadata_pairs = [
            ("Filename", rec.media_filename),
            ("Media Type", rec.media_type.upper()),
            ("Dimensions", f"{w} × {h} px"),
            ("Model", rec.model_name),
            ("Model Version", rec.model_version),
            ("Device", device),
            ("Processing Time", f"{rec.processing_time_ms:.0f} ms"),
            ("Enhanced Applied", "Yes" if rec.enhanced_applied else "No"),
        ]
        if rec.media_type == "video":
            metadata_pairs.append(("Video Duration", f"{(rec.video_duration_sec or 0.0):.2f} s ({rec.video_fps or 0:.1f} FPS)"))
            metadata_pairs.append(("Sampled Frames", f"{rec.video_sampled_frames or 0} / {rec.video_total_frames or 0}"))
            tracks = rec.tracks or []
            if tracks:
                durations = [float(t.duration_sec or 0.0) for t in tracks]
                tracking_lines = [
                    f"Estimated Unique Tracks: {len(tracks)}",
                    f"Average Track Duration: {sum(durations)/len(durations):.2f}s (Max: {max(durations):.2f}s)",
                ]

        confs = [float(it.confidence) for it in (rec.items or [])]
        conf_range = f"{min(confs)*100:.0f}%–{max(confs)*100:.0f}%" if confs else "N/A"
        kpis = [
            ("Total Detections", str(total_det)),
            ("Unique Classes", str(rec.unique_classes_count)),
            ("Avg Confidence", f"{avg_conf * 100:.1f}%"),
            ("Confidence Range", conf_range),
            ("Waste Detections", str(waste_count)),
            ("Covered Area", f"{sp.total_covered_area_pct:.1f}%"),
            ("Mean Box Area", f"{sp.mean_box_area_px2:.0f} px²"),
            ("Runtime", f"{rec.processing_time_ms:.0f} ms"),
        ]

        if rec.media_type == "image":
            image_panels = [
                ("Original Image", _load_rgb_thumbnail(rec.original_file_path)),
                ("Annotated Result", _load_rgb_thumbnail(rec.processed_file_path)),
            ]

        table_headers = ["ID", "Class", "Category", "Conf %", "Box W×H (px)", "Area (px²)", "Rel %", "Region", "Frame/Track"]
        for idx, it in enumerate((rec.items or [])[:120], start=1):
            _, _, reg = assign_region(float(it.center_x or 0.0), float(it.center_y or 0.0), w, h, 3)
            ft = f"F{it.frame_index}/T{it.track_id}" if it.track_id is not None else (f"F{it.frame_index}" if rec.media_type == "video" else "-")
            table_rows.append([
                str(idx),
                it.class_name,
                it.category,
                f"{it.confidence * 100:.1f}%",
                f"{it.pixel_width:.0f}×{it.pixel_height:.0f}",
                f"{it.pixel_area:.0f}",
                f"{it.frame_coverage_pct:.2f}%",
                reg,
                ft,
            ])

        snapshot = {
            "kpis": dict(kpis),
            "class_counts": class_counts,
            "category_counts": category_counts,
            "summary": summary_text,
            "limitations": LIMITATIONS_STANDARD,
            "original_url": media_url(rec.original_file_path),
            "processed_url": media_url(rec.processed_file_path),
            "heatmap_url": f"/api/analytics/spatial/{rec.id}/heatmap",
            "media_type": rec.media_type,
            "model_name": rec.model_name,
            "processing_time_ms": rec.processing_time_ms,
        }

    elif rtype == "batch":
        if not req.batch_id:
            raise HTTPException(status_code=400, detail="batch_id is required for batch reports.")
        batch = db.query(BatchJob).filter(BatchJob.id == req.batch_id).first()
        if batch is None:
            raise HTTPException(status_code=404, detail=f"Batch '{req.batch_id}' not found.")
        b_resp = batch_to_response(batch, include_item_detections=False)
        title = (req.custom_title or "").strip() or f"Batch Survey Report — {b_resp.name}"
        scope_label = f"{b_resp.name} ({b_resp.stats.total_images} images)"
        total_det = b_resp.stats.total_detections
        waste_count = b_resp.stats.waste_detections
        avg_conf = b_resp.stats.average_confidence
        class_counts = dict(b_resp.stats.class_counts)
        category_counts = dict(b_resp.stats.category_counts)
        summary_text = (
            f"Batch '{b_resp.name}' processed {b_resp.stats.successful_images}/{b_resp.stats.total_images} images successfully "
            f"({b_resp.stats.failed_images} failed, {b_resp.stats.cancelled_images} cancelled), detecting {total_det} objects "
            f"across {b_resp.stats.total_classes} classes."
        )
        metadata_pairs = [
            ("Batch Name", b_resp.name),
            ("Batch Status", b_resp.status.upper()),
            ("Model", b_resp.model_name),
            ("Model Version", b_resp.model_version),
            ("Device / Workers", f"{b_resp.device} ({b_resp.worker_concurrency} worker)"),
            ("Threshold (Conf/IoU)", f"{b_resp.confidence_threshold:.2f} / {b_resp.iou_threshold:.2f}"),
        ]
        kpis = [
            ("Total Images", str(b_resp.stats.total_images)),
            ("Succeeded", str(b_resp.stats.successful_images)),
            ("Failed", str(b_resp.stats.failed_images)),
            ("Total Detections", str(total_det)),
            ("Waste Items", str(waste_count)),
            ("Avg Confidence", f"{avg_conf * 100:.1f}%"),
            ("Top Class", b_resp.stats.most_common_class or "None"),
            ("Avg Runtime/Img", f"{b_resp.stats.avg_processing_time_ms:.0f} ms"),
        ]
        # Up to 2 sample annotated previews
        for b_item in b_resp.items[:3]:
            if b_item.processed_url:
                rel_p = b_item.processed_url.replace("/media/", "", 1)
                image_panels.append((b_item.filename[:24], _load_rgb_thumbnail(rel_p)))
        table_title = "Batch Image Results"
        table_headers = ["#", "Filename", "Status", "Detections", "Waste", "Avg Conf", "Runtime", "Classes / Error"]
        for it in b_resp.items:
            cls_summary = ", ".join(f"{k}:{v}" for k, v in it.class_counts.items()) or (it.error_message or "None")
            table_rows.append([
                str(it.item_index + 1),
                it.filename[:24],
                it.status,
                str(it.total_detections),
                str(it.waste_detections),
                f"{it.avg_confidence * 100:.1f}%",
                f"{it.processing_time_ms:.0f} ms",
                cls_summary[:34],
            ])
        snapshot = {"kpis": dict(kpis), "class_counts": class_counts, "category_counts": category_counts, "summary": summary_text, "limitations": LIMITATIONS_STANDARD}

    elif rtype == "comparison":
        if not req.record_a_id or not req.record_b_id:
            raise HTTPException(status_code=400, detail="record_a_id and record_b_id are required for comparison reports.")
        rec_a = db.query(DetectionRecord).filter(DetectionRecord.id == req.record_a_id).first()
        rec_b = db.query(DetectionRecord).filter(DetectionRecord.id == req.record_b_id).first()
        if rec_a is None or rec_b is None:
            raise HTTPException(status_code=404, detail="One or both comparison records were not found.")
        cmp = compare_detection_records(rec_a, rec_b, attempt_alignment=False)
        title = (req.custom_title or "").strip() or f"Image Comparison Report — {rec_a.media_filename} vs {rec_b.media_filename}"
        scope_label = f"{rec_a.media_filename} vs {rec_b.media_filename}"
        total_det = cmp.total_a + cmp.total_b
        avg_conf = round((cmp.avg_confidence_a + cmp.avg_confidence_b) / 2.0, 4)
        for row in cmp.class_diffs:
            class_counts[row.class_name] = row.count_a + row.count_b
        for cat_k, cat_vals in cmp.category_diffs.items():
            category_counts[cat_k] = int(cat_vals.get("count_a", 0)) + int(cat_vals.get("count_b", 0))
        summary_text = f"{cmp.detection_changes_note} {cmp.confirmed_environmental_note}"
        metadata_pairs = [
            ("Image A", rec_a.media_filename),
            ("Image B", rec_b.media_filename),
            ("Model", rec_a.model_name),
            ("Device", device),
        ]
        kpis = [
            ("Detections A", str(cmp.total_a)),
            ("Detections B", str(cmp.total_b)),
            ("Delta (B − A)", f"{cmp.total_delta:+d}"),
            ("Conf A / B", f"{cmp.avg_confidence_a*100:.1f}% / {cmp.avg_confidence_b*100:.1f}%"),
            ("Coverage A", f"{cmp.coverage_a_pct:.1f}%"),
            ("Coverage B", f"{cmp.coverage_b_pct:.1f}%"),
            ("Only in A", ", ".join(cmp.only_in_a) or "None"),
            ("Only in B", ", ".join(cmp.only_in_b) or "None"),
        ]
        image_panels = [
            (f"Annotated A ({rec_a.media_filename[:16]})", _load_rgb_thumbnail(rec_a.processed_file_path)),
            (f"Annotated B ({rec_b.media_filename[:16]})", _load_rgb_thumbnail(rec_b.processed_file_path)),
        ]
        table_title = "Per-Class Comparison (A vs B)"
        table_headers = ["Class", "Count A", "Count B", "Delta", "Conf A", "Conf B", "Area A px²", "Area B px²"]
        for r in cmp.class_diffs:
            table_rows.append([
                r.class_name,
                str(r.count_a),
                str(r.count_b),
                f"{r.delta:+d}",
                f"{r.avg_conf_a * 100:.1f}%",
                f"{r.avg_conf_b * 100:.1f}%",
                f"{r.area_a_px2:.0f}",
                f"{r.area_b_px2:.0f}",
            ])
        snapshot = {
            "kpis": dict(kpis),
            "class_counts": class_counts,
            "category_counts": category_counts,
            "summary": summary_text,
            "limitations": LIMITATIONS_STANDARD,
            "original_url": media_url(rec_a.processed_file_path),
            "processed_url": media_url(rec_b.processed_file_path),
        }

    elif rtype == "waste":
        if req.record_id:
            rec = db.query(DetectionRecord).filter(DetectionRecord.id == req.record_id).first()
            if rec is None:
                raise HTTPException(status_code=404, detail=f"Record '{req.record_id}' not found.")
            wd = compute_waste_record_detail(rec)
            title = (req.custom_title or "").strip() or f"Marine Waste Report — {rec.media_filename}"
            scope_label = rec.media_filename
            total_det = wd.total_detections
            waste_count = wd.total_waste_detections
            avg_conf = wd.avg_waste_confidence
            class_counts = dict(wd.waste_class_counts)
            category_counts = {CATEGORY_WASTE: waste_count} if waste_count else {}
            summary_text = wd.waste_summary
            waste_summary_text = f"{wd.experimental_indicator.label} Score={wd.experimental_indicator.score}/100. {wd.experimental_indicator.disclaimer}"
            heatmap_bytes = render_spatial_heatmap_png(rec, category=CATEGORY_WASTE)
            metadata_pairs = [("Target Media", rec.media_filename), ("Media Type", rec.media_type.upper()), ("Model", rec.model_name), ("Device", device)]
            kpis = [
                ("Total Detections", str(total_det)),
                ("Waste Detections", str(waste_count)),
                ("Waste Share", f"{wd.waste_share_pct:.1f}%"),
                ("Waste Avg Conf", f"{avg_conf * 100:.1f}%"),
                ("Waste Coverage", f"{wd.waste_coverage_pct:.2f}%"),
                ("Tracked Waste", str(wd.estimated_tracked_waste_objects or 0)),
            ]
            if rec.media_type == "image":
                image_panels = [("Original", _load_rgb_thumbnail(rec.original_file_path)), ("Annotated", _load_rgb_thumbnail(rec.processed_file_path))]
            table_title = "Marine Waste Inventory"
            table_headers = ["#", "Waste Class", "Confidence", "Box W×H (px)", "Area (px²)", "Rel Area %", "Region"]
            for idx, it in enumerate(wd.items[:120], start=1):
                table_rows.append([
                    str(idx),
                    it.class_name,
                    f"{it.confidence * 100:.1f}%",
                    f"{it.measurements.width_px:.0f}×{it.measurements.height_px:.0f}",
                    f"{it.measurements.area_px2:.0f}",
                    f"{it.measurements.frame_coverage_pct:.2f}%",
                    it.measurements.relative_position,
                ])
            snapshot = {"kpis": dict(kpis), "class_counts": class_counts, "category_counts": category_counts, "summary": summary_text, "limitations": LIMITATIONS_STANDARD, "original_url": media_url(rec.original_file_path), "processed_url": media_url(rec.processed_file_path), "heatmap_url": wd.heatmap_url}
        else:
            ps = compute_pollution_summary(db)
            title = (req.custom_title or "").strip() or "Global Marine Waste & Pollution Report"
            scope_label = f"All Stored Records ({ps.total_records_analyzed})"
            total_det = ps.total_detections
            waste_count = ps.total_waste_detections
            avg_conf = ps.avg_waste_confidence
            class_counts = dict(ps.waste_class_counts)
            category_counts = {CATEGORY_WASTE: waste_count} if waste_count else {}
            summary_text = f"Detected {waste_count} waste items across {ps.polluted_records_count}/{ps.total_records_analyzed} analyzed sessions ({ps.waste_share_pct:.1f}% of all detections)."
            waste_summary_text = f"Supported waste model classes: {', '.join(ps.supported_waste_classes) or 'None'}. Experimental indicator: {ps.experimental_indicator.score if ps.experimental_indicator else 0}/100."
            metadata_pairs = [("Scope", scope_label), ("Supported Waste Classes", ", ".join(ps.supported_waste_classes)), ("Device", device)]
            kpis = [
                ("Records Analyzed", str(ps.total_records_analyzed)),
                ("Polluted Records", str(ps.polluted_records_count)),
                ("Total Waste Items", str(waste_count)),
                ("Waste Share", f"{ps.waste_share_pct:.1f}%"),
                ("Avg Waste Conf", f"{avg_conf * 100:.1f}%"),
                ("Avg Waste Cov", f"{ps.avg_waste_coverage_pct:.2f}%"),
            ]
            table_title = "Polluted Media Records"
            table_headers = ["Filename", "Type", "Waste Items", "Avg Conf", "Waste Classes"]
            for rec_item in ps.polluted_records:
                table_rows.append([rec_item.media_filename[:28], rec_item.media_type, str(rec_item.total_detections), f"{rec_item.avg_confidence*100:.1f}%", ", ".join(rec_item.top_classes)])
            snapshot = {"kpis": dict(kpis), "class_counts": class_counts, "category_counts": category_counts, "summary": summary_text, "limitations": LIMITATIONS_STANDARD}

    else:  # analytics
        an = compute_analytics(db, activity_limit=25)
        title = (req.custom_title or "").strip() or "AquaVision AI Analytics Summary Report"
        scope_label = f"All Persisted Sessions ({an.total_records})"
        total_det = an.total_detections
        waste_count = an.total_waste_detections
        avg_conf = an.avg_confidence
        class_counts = {c.name: c.count for c in an.class_distribution}
        category_counts = {c.category: c.count for c in an.category_distribution}
        summary_text = f"Global database summary: {an.total_records} sessions ({an.images_processed} images, {an.videos_processed} videos), {total_det} total detections across {an.unique_classes_detected} classes. {an.trend_status_message}"
        metadata_pairs = [("Scope", scope_label), ("Device", device), ("Avg Processing Time", f"{an.avg_processing_time_ms:.0f} ms")]
        kpis = [
            ("Total Sessions", str(an.total_records)),
            ("Images / Videos", f"{an.images_processed} / {an.videos_processed}"),
            ("Total Detections", str(total_det)),
            ("Unique Classes", str(an.unique_classes_detected)),
            ("Avg Confidence", f"{avg_conf * 100:.1f}%"),
            ("Waste Detections", str(waste_count)),
            ("Tracked Objects", str(an.estimated_tracked_objects)),
        ]
        table_title = "Recent Analysis Sessions"
        table_headers = ["Filename", "Type", "Detections", "Waste", "Avg Conf", "Model"]
        for ra in an.recent_activity:
            table_rows.append([ra.media_filename[:28], ra.media_type, str(ra.total_detections), str(ra.waste_detections), f"{ra.avg_confidence*100:.1f}%", (ra.model_name or "")[:24]])
        snapshot = {"kpis": dict(kpis), "class_counts": class_counts, "category_counts": category_counts, "summary": summary_text, "limitations": LIMITATIONS_STANDARD}

    pdf_bytes = render_professional_pdf_bytes(
        report_id=report_id,
        report_type=rtype,
        title=title,
        scope_label=scope_label,
        generated_at=now,
        metadata_pairs=metadata_pairs,
        kpis=kpis,
        summary_text=summary_text,
        class_counts=class_counts,
        category_counts=category_counts,
        spatial_summary_lines=spatial_lines,
        waste_summary_text=waste_summary_text,
        tracking_summary_lines=tracking_lines,
        table_title=table_title,
        table_headers=table_headers,
        table_rows=table_rows,
        image_panels=image_panels,
        heatmap_png_bytes=heatmap_bytes,
    )

    reports_dir = EXPORTS_DIR / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    safe_name = sanitize_filename(f"aquavision_{rtype}_{report_id[:8]}.pdf", default_ext=".pdf")
    pdf_path = reports_dir / safe_name
    pdf_path.write_bytes(pdf_bytes)

    report = GeneratedReport(
        id=report_id,
        report_type=rtype,
        title=title,
        scope_label=scope_label,
        record_id=req.record_id,
        batch_id=req.batch_id,
        record_a_id=req.record_a_id,
        record_b_id=req.record_b_id,
        total_detections=total_det,
        waste_detections=waste_count,
        avg_confidence=avg_conf,
        pdf_file_path=to_storage_relative(pdf_path),
        snapshot=snapshot,
        created_at=now,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def build_report_zip_bytes(db: Session, report: "GeneratedReport") -> bytes:
    """Create a ZIP bundle containing the PDF report, JSON summary, CSV exports, and relevant media."""
    import json
    import zipfile
    from app.core.security import resolve_storage_path
    from app.db.models import BatchJob
    from app.services.analytics_service import analytics_to_csv, compute_analytics
    from app.services.batch_service import batch_to_summary_csv
    from app.services.comparison_service import compare_detection_records, comparison_to_csv, comparison_to_html_report
    from app.services.scene_spatial import render_spatial_heatmap_png

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("report_metadata.json", json.dumps({
            "report_id": report.id,
            "report_type": report.report_type,
            "title": report.title,
            "scope_label": report.scope_label,
            "created_at": report.created_at.isoformat(),
            "snapshot": report.snapshot,
        }, indent=2))

        pdf_disk = resolve_storage_path(report.pdf_file_path)
        if pdf_disk and pdf_disk.exists():
            zf.write(pdf_disk, arcname=f"AquaVision_{report.report_type}_{report.id[:8]}.pdf")

        if report.record_id:
            rec = db.query(DetectionRecord).filter(DetectionRecord.id == report.record_id).first()
            if rec:
                zf.writestr("data/detections_inventory.csv", record_items_to_csv(rec))
                zf.writestr("data/spatial_regions.csv", record_spatial_to_csv(rec))
                zf.writestr("data/waste_detections.csv", record_waste_to_csv(rec))
                if rec.media_type == "video":
                    zf.writestr("data/video_tracks.csv", record_tracks_to_csv(rec))
                for m_label, rel_p in [
                    ("original", rec.original_file_path),
                    ("annotated", rec.processed_file_path),
                    ("enhanced", find_matching_enhanced_path(db, rec)),
                ]:
                    mp = resolve_storage_path(rel_p)
                    if mp and mp.exists() and mp.is_file():
                        zf.write(mp, arcname=f"media/{m_label}_{mp.name}")
                zf.writestr("media/spatial_heatmap.png", render_spatial_heatmap_png(rec))

        if report.report_type == "batch" and report.batch_id:
            b = db.query(BatchJob).filter(BatchJob.id == report.batch_id).first()
            if b:
                zf.writestr("data/batch_summary.csv", batch_to_summary_csv(b))
        elif report.report_type == "comparison" and report.record_a_id and report.record_b_id:
            ra = db.query(DetectionRecord).filter(DetectionRecord.id == report.record_a_id).first()
            rb = db.query(DetectionRecord).filter(DetectionRecord.id == report.record_b_id).first()
            if ra and rb:
                cmp = compare_detection_records(ra, rb, attempt_alignment=False)
                zf.writestr("data/comparison.csv", comparison_to_csv(cmp))
                zf.writestr("comparison_report.html", comparison_to_html_report(cmp))
                for lbl, rel in [("annotated_a", ra.processed_file_path), ("annotated_b", rb.processed_file_path)]:
                    p = resolve_storage_path(rel)
                    if p and p.exists():
                        zf.write(p, arcname=f"media/{lbl}_{p.name}")
        elif report.report_type == "waste" and not report.record_id:
            zf.writestr("data/global_marine_waste.csv", global_waste_to_csv(db))
        elif report.report_type == "analytics":
            zf.writestr("data/analytics_summary.csv", analytics_to_csv(compute_analytics(db)))

    buf.seek(0)
    return buf.read()
