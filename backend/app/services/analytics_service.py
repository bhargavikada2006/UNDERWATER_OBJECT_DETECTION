from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import BatchJob, DetectionItem, DetectionRecord, VideoTrack
from app.schemas.analytics import (
    AnalyticsFilterOptions,
    AnalyticsResponse,
    CategoryCountPoint,
    ClassCountPoint,
    ConfidenceBucket,
    ExperimentalWasteIndicator,
    FilterBatchOption,
    FilterSessionOption,
    GlobalSpatialZone,
    MediaComparisonPoint,
    PollutionSummaryResponse,
    RecentActivityItem,
    TrendPoint,
    VideoTrackingStatsOut,
    WasteRecordDetailResponse,
)
from app.schemas.detection import SpatialZoneCell, VideoTimelinePoint, VideoTrackOut
from app.services.model_adapter import model_manager
from app.services.scene_spatial import ZONE_LABELS_3X3, assign_region, item_to_schema
from app.services.taxonomy import (
    CATEGORY_MARINE_LIFE,
    CATEGORY_ORDER,
    CATEGORY_OTHER,
    CATEGORY_WASTE,
    DOMAIN_EXAMPLES,
    is_waste_category,
    map_class_to_category,
)


def media_url(rel_path: str | None) -> str | None:
    if not rel_path:
        return None
    return f"/media/{rel_path.lstrip('/')}"


def _parse_date_bound(date_str: Optional[str], end_of_day: bool = False) -> Optional[datetime]:
    if not date_str or not date_str.strip():
        return None
    dt = datetime.strptime(date_str.strip(), "%Y-%m-%d")
    if end_of_day:
        return dt.replace(hour=23, minute=59, second=59, microsecond=999999)
    return dt.replace(hour=0, minute=0, second=0, microsecond=0)


def _normalize_category(stored_cat: Optional[str], class_name: str) -> str:
    mapped = map_class_to_category(class_name)
    if mapped != CATEGORY_OTHER:
        return mapped
    if stored_cat and stored_cat != "People & Equipment":
        return stored_cat
    return CATEGORY_OTHER


def _build_filter_options(db: Session) -> AnalyticsFilterOptions:
    distinct_item_classes = [
        row[0] for row in db.query(DetectionItem.class_name).distinct().all() if row[0]
    ]
    model_classes = model_manager.get_status().supported_classes or []
    available_classes = sorted({*distinct_item_classes, *model_classes})

    available_categories = list(CATEGORY_ORDER) + [CATEGORY_OTHER]

    batch_rows = (
        db.query(BatchJob.id, BatchJob.name)
        .order_by(BatchJob.created_at.desc())
        .limit(50)
        .all()
    )
    session_rows = (
        db.query(DetectionRecord.id, DetectionRecord.media_filename, DetectionRecord.media_type)
        .order_by(DetectionRecord.upload_timestamp.desc())
        .limit(50)
        .all()
    )
    return AnalyticsFilterOptions(
        available_classes=available_classes,
        available_categories=available_categories,
        available_batches=[FilterBatchOption(id=r[0], name=r[1]) for r in batch_rows],
        available_sessions=[
            FilterSessionOption(id=r[0], media_filename=r[1], media_type=r[2]) for r in session_rows
        ],
    )


def compute_analytics(
    db: Session,
    *,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    media_type: Optional[str] = None,
    class_name: Optional[str] = None,
    category: Optional[str] = None,
    min_confidence: float = 0.0,
    max_confidence: float = 1.0,
    record_id: Optional[str] = None,
    batch_id: Optional[str] = None,
    activity_limit: int = 10,
    activity_offset: int = 0,
) -> AnalyticsResponse:
    """Compute filtered real-data analytics directly from SQLite detection records, items, and tracks."""
    filter_options = _build_filter_options(db)
    applied_filters: Dict[str, Any] = {
        "start_date": start_date or None,
        "end_date": end_date or None,
        "media_type": media_type or None,
        "class_name": class_name or None,
        "category": category or None,
        "min_confidence": round(min_confidence, 3),
        "max_confidence": round(max_confidence, 3),
        "record_id": record_id or None,
        "batch_id": batch_id or None,
    }

    rec_query = db.query(DetectionRecord).order_by(DetectionRecord.upload_timestamp.desc())
    if media_type:
        rec_query = rec_query.filter(DetectionRecord.media_type == media_type)
    if record_id:
        rec_query = rec_query.filter(DetectionRecord.id == record_id)
    if batch_id == "standalone":
        rec_query = rec_query.filter(DetectionRecord.batch_id.is_(None))
    elif batch_id:
        rec_query = rec_query.filter(DetectionRecord.batch_id == batch_id)

    start_dt = _parse_date_bound(start_date, end_of_day=False)
    end_dt = _parse_date_bound(end_date, end_of_day=True)
    if start_dt is not None:
        rec_query = rec_query.filter(DetectionRecord.upload_timestamp >= start_dt)
    if end_dt is not None:
        rec_query = rec_query.filter(DetectionRecord.upload_timestamp <= end_dt)

    candidate_records = rec_query.all()
    if not candidate_records:
        return AnalyticsResponse(
            total_records=0,
            images_processed=0,
            videos_processed=0,
            total_detections=0,
            unique_classes_detected=0,
            unique_categories_detected=0,
            avg_confidence=0.0,
            avg_processing_time_ms=0.0,
            total_waste_detections=0,
            estimated_tracked_objects=0,
            tracked_videos_count=0,
            trend_status_message="No matching detection sessions found for the current filters.",
            recent_activity_total=0,
            applied_filters=applied_filters,
            filter_options=filter_options,
        )

    matched_ids = [r.id for r in candidate_records]
    item_query = db.query(DetectionItem).filter(
        DetectionItem.record_id.in_(matched_ids),
        DetectionItem.confidence >= min_confidence,
        DetectionItem.confidence <= max_confidence,
    )
    if class_name and class_name.strip():
        item_query = item_query.filter(func.lower(DetectionItem.class_name) == class_name.strip().lower())

    items = item_query.all()
    if category and category.strip():
        target_cat = category.strip().lower()
        items = [it for it in items if _normalize_category(it.category, it.class_name).lower() == target_cat]

    has_item_filter = bool(
        (class_name and class_name.strip())
        or (category and category.strip())
        or min_confidence > 0.0
        or max_confidence < 1.0
    )

    items_by_rec: Dict[str, List[DetectionItem]] = defaultdict(list)
    for it in items:
        items_by_rec[it.record_id].append(it)

    if has_item_filter:
        effective_records = [r for r in candidate_records if r.id in items_by_rec]
    else:
        effective_records = candidate_records

    if not effective_records:
        return AnalyticsResponse(
            total_records=0,
            images_processed=0,
            videos_processed=0,
            total_detections=0,
            unique_classes_detected=0,
            unique_categories_detected=0,
            avg_confidence=0.0,
            avg_processing_time_ms=0.0,
            total_waste_detections=0,
            estimated_tracked_objects=0,
            tracked_videos_count=0,
            trend_status_message="No detections matched the active class, category, or confidence filters.",
            recent_activity_total=0,
            applied_filters=applied_filters,
            filter_options=filter_options,
        )

    images_processed = sum(1 for r in effective_records if r.media_type == "image")
    videos_processed = sum(1 for r in effective_records if r.media_type == "video")
    total_detections = len(items)
    avg_confidence = round(sum(float(i.confidence) for i in items) / total_detections, 4) if items else 0.0
    avg_proc_ms = round(sum(float(r.processing_time_ms) for r in effective_records) / len(effective_records), 2)

    class_stats: Dict[str, Dict[str, object]] = {}
    waste_stats: Dict[str, Dict[str, object]] = {}
    category_counts: Dict[str, int] = defaultdict(int)
    bucket_counts = {"0-40%": 0, "40-60%": 0, "60-80%": 0, "80-100%": 0}
    rec_dims = {r.id: (max(int(r.width_px or 1), 1), max(int(r.height_px or 1), 1)) for r in effective_records}
    spatial_map: Dict[str, Dict[str, int]] = {
        label: {"count": 0, "waste": 0, "marine": 0}
        for row in ZONE_LABELS_3X3
        for label in row
    }

    total_waste_detections = 0
    for item in items:
        cat = _normalize_category(item.category, item.class_name)
        category_counts[cat] += 1
        entry = class_stats.setdefault(item.class_name, {"category": cat, "count": 0, "conf_sum": 0.0})
        entry["count"] = int(entry["count"]) + 1
        entry["conf_sum"] = float(entry["conf_sum"]) + float(item.confidence)

        is_waste = is_waste_category(cat, item.class_name)
        if is_waste:
            total_waste_detections += 1
            w_entry = waste_stats.setdefault(item.class_name, {"category": cat, "count": 0, "conf_sum": 0.0})
            w_entry["count"] = int(w_entry["count"]) + 1
            w_entry["conf_sum"] = float(w_entry["conf_sum"]) + float(item.confidence)

        rw, rh = rec_dims.get(item.record_id, (1, 1))
        _r, _c, zlabel = assign_region(float(item.center_x or 0.0), float(item.center_y or 0.0), rw, rh, 3)
        spatial_map[zlabel]["count"] += 1
        if is_waste:
            spatial_map[zlabel]["waste"] += 1
        if cat == CATEGORY_MARINE_LIFE:
            spatial_map[zlabel]["marine"] += 1

        pct = float(item.confidence) * 100.0
        if pct < 40:
            bucket_counts["0-40%"] += 1
        elif pct < 60:
            bucket_counts["40-60%"] += 1
        elif pct < 80:
            bucket_counts["60-80%"] += 1
        else:
            bucket_counts["80-100%"] += 1

    class_distribution = [
        ClassCountPoint(
            name=name,
            category=str(data["category"]),
            count=int(data["count"]),
            avg_confidence=round(float(data["conf_sum"]) / max(int(data["count"]), 1), 4),
        )
        for name, data in sorted(class_stats.items(), key=lambda kv: int(kv[1]["count"]), reverse=True)
    ]

    waste_distribution = [
        ClassCountPoint(
            name=name,
            category=str(data["category"]),
            count=int(data["count"]),
            avg_confidence=round(float(data["conf_sum"]) / max(int(data["count"]), 1), 4),
        )
        for name, data in sorted(waste_stats.items(), key=lambda kv: int(kv[1]["count"]), reverse=True)
    ]

    category_distribution = [
        CategoryCountPoint(category=cat, count=cnt)
        for cat, cnt in sorted(category_counts.items(), key=lambda kv: kv[1], reverse=True)
    ]

    # Trends by UTC date
    trend_map: Dict[str, Dict[str, int]] = defaultdict(lambda: {"detections": 0, "records": 0, "waste": 0})
    for rec in effective_records:
        date_str = rec.upload_timestamp.strftime("%Y-%m-%d")
        rec_items = items_by_rec.get(rec.id, [])
        rec_waste = sum(1 for it in rec_items if is_waste_category(_normalize_category(it.category, it.class_name), it.class_name))
        trend_map[date_str]["records"] += 1
        trend_map[date_str]["detections"] += len(rec_items)
        trend_map[date_str]["waste"] += rec_waste

    detection_trends = [
        TrendPoint(
            date=day,
            detections=vals["detections"],
            records=vals["records"],
            waste_detections=vals["waste"],
        )
        for day, vals in sorted(trend_map.items())
    ]

    if len(detection_trends) < 2:
        trend_status_message = (
            "Stored analyses currently span a single date; multi-day detection trends will expand as sessions are recorded on additional dates."
        )
    else:
        trend_status_message = f"Showing verified daily telemetry across {len(detection_trends)} active date(s)."

    # Image vs Video detection comparison
    media_type_comparison: List[MediaComparisonPoint] = []
    for mtype in ("image", "video"):
        mrecs = [r for r in effective_records if r.media_type == mtype]
        m_items = [it for r in mrecs for it in items_by_rec.get(r.id, [])]
        m_conf = round(sum(float(it.confidence) for it in m_items) / len(m_items), 4) if m_items else 0.0
        m_avg_per = round(len(m_items) / len(mrecs), 2) if mrecs else 0.0
        media_type_comparison.append(
            MediaComparisonPoint(
                media_type=mtype.capitalize(),
                sessions=len(mrecs),
                detections=len(m_items),
                avg_confidence=m_conf,
                avg_detections_per_session=m_avg_per,
            )
        )

    # Video tracking stats from matching video records
    video_ids = [r.id for r in effective_records if r.media_type == "video"]
    video_tracking_stats: Optional[VideoTrackingStatsOut] = None
    estimated_tracked_objects = 0
    tracked_videos_count = 0
    if video_ids:
        track_query = db.query(VideoTrack).filter(VideoTrack.record_id.in_(video_ids))
        if class_name and class_name.strip():
            track_query = track_query.filter(func.lower(VideoTrack.class_name) == class_name.strip().lower())
        tracks = track_query.all()
        if category and category.strip():
            tcat = category.strip().lower()
            tracks = [t for t in tracks if _normalize_category(t.category, t.class_name).lower() == tcat]

        estimated_tracked_objects = len(tracks)
        tracked_videos_count = len({t.record_id for t in tracks})
        if tracks:
            durations = [float(t.duration_sec or 0.0) for t in tracks]
            t_cls: Dict[str, Dict[str, object]] = {}
            mv_breakdown: Dict[str, int] = defaultdict(int)
            for t in tracks:
                tcat_norm = _normalize_category(t.category, t.class_name)
                te = t_cls.setdefault(t.class_name, {"category": tcat_norm, "count": 0, "conf_sum": 0.0})
                te["count"] = int(te["count"]) + 1
                te["conf_sum"] = float(te["conf_sum"]) + float(t.avg_confidence or 0.0)
                mv_breakdown[t.movement_direction or "Unknown"] += 1

            tracks_by_class = [
                ClassCountPoint(
                    name=name,
                    category=str(d["category"]),
                    count=int(d["count"]),
                    avg_confidence=round(float(d["conf_sum"]) / max(int(d["count"]), 1), 4),
                )
                for name, d in sorted(t_cls.items(), key=lambda kv: int(kv[1]["count"]), reverse=True)
            ]
            video_tracking_stats = VideoTrackingStatsOut(
                total_tracks=len(tracks),
                tracked_videos=tracked_videos_count,
                avg_track_duration_sec=round(sum(durations) / len(durations), 2),
                max_track_duration_sec=round(max(durations), 2),
                tracks_by_class=tracks_by_class,
                movement_breakdown=dict(mv_breakdown),
            )

    # Paginated recent activity
    recent_total = len(effective_records)
    sliced_recent = effective_records[activity_offset: activity_offset + activity_limit]
    recent_activity = []
    for rec in sliced_recent:
        rec_items = items_by_rec.get(rec.id, [])
        rec_conf = round(sum(float(it.confidence) for it in rec_items) / len(rec_items), 4) if rec_items else float(rec.avg_confidence)
        rec_cls_counts: Dict[str, int] = defaultdict(int)
        rec_waste = 0
        for it in rec_items:
            rec_cls_counts[it.class_name] += 1
            if is_waste_category(_normalize_category(it.category, it.class_name), it.class_name):
                rec_waste += 1
        top_cls = [k for k, _ in sorted(rec_cls_counts.items(), key=lambda kv: kv[1], reverse=True)[:4]]
        status_label = "Completed • Enhanced" if rec.enhanced_applied else "Completed"
        recent_activity.append(
            RecentActivityItem(
                id=rec.id,
                media_filename=rec.media_filename,
                media_type=rec.media_type,
                upload_timestamp=rec.upload_timestamp,
                total_detections=len(rec_items),
                avg_confidence=rec_conf,
                top_classes=top_cls,
                processed_url=media_url(rec.processed_file_path),
                model_name=rec.model_name,
                status=status_label,
                batch_id=rec.batch_id,
                enhanced_applied=bool(rec.enhanced_applied),
                waste_detections=rec_waste,
            )
        )

    return AnalyticsResponse(
        total_records=len(effective_records),
        images_processed=images_processed,
        videos_processed=videos_processed,
        total_detections=total_detections,
        unique_classes_detected=len(class_stats),
        unique_categories_detected=len(category_counts),
        avg_confidence=avg_confidence,
        avg_processing_time_ms=avg_proc_ms,
        total_waste_detections=total_waste_detections,
        estimated_tracked_objects=estimated_tracked_objects,
        tracked_videos_count=tracked_videos_count,
        trend_status_message=trend_status_message,
        recent_activity_total=recent_total,
        applied_filters=applied_filters,
        class_distribution=class_distribution,
        category_distribution=category_distribution,
        waste_distribution=waste_distribution,
        detection_trends=detection_trends,
        confidence_distribution=[ConfidenceBucket(bucket=k, count=v) for k, v in bucket_counts.items()],
        media_type_comparison=media_type_comparison,
        video_tracking_stats=video_tracking_stats,
        global_spatial_zones=[
            GlobalSpatialZone(
                zone_label=label,
                detection_count=vals["count"],
                waste_count=vals["waste"],
                marine_life_count=vals["marine"],
            )
            for label, vals in spatial_map.items()
        ],
        recent_activity=recent_activity,
        filter_options=filter_options,
    )


def analytics_to_csv(analytics: AnalyticsResponse) -> str:
    """Serialize filtered analytics metrics and distributions as structured CSV."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Section", "Metric / Name", "Value / Count", "Extra"])
    writer.writerow(["KPI", "Total Analysis Sessions", analytics.total_records, ""])
    writer.writerow(["KPI", "Images Analyzed", analytics.images_processed, ""])
    writer.writerow(["KPI", "Videos Analyzed", analytics.videos_processed, ""])
    writer.writerow(["KPI", "Total Detections", analytics.total_detections, ""])
    writer.writerow(["KPI", "Unique Detected Classes", analytics.unique_classes_detected, ""])
    writer.writerow(["KPI", "Average Confidence", f"{analytics.avg_confidence * 100:.2f}%", ""])
    writer.writerow(["KPI", "Total Waste Detections", analytics.total_waste_detections, ""])
    writer.writerow(["KPI", "Estimated Tracked Objects", analytics.estimated_tracked_objects, ""])
    writer.writerow(["KPI", "Avg Processing Time (ms)", analytics.avg_processing_time_ms, ""])

    for k, v in (analytics.applied_filters or {}).items():
        if v not in (None, "", 0.0, 1.0):
            writer.writerow(["Filter", k, str(v), ""])

    for cls in analytics.class_distribution:
        writer.writerow(["Class Distribution", cls.name, cls.count, f"Category={cls.category}; AvgConf={cls.avg_confidence * 100:.1f}%"])
    for cat in analytics.category_distribution:
        writer.writerow(["Category Distribution", cat.category, cat.count, ""])
    for w in analytics.waste_distribution:
        writer.writerow(["Waste Distribution", w.name, w.count, f"AvgConf={w.avg_confidence * 100:.1f}%"])
    for cb in analytics.confidence_distribution:
        writer.writerow(["Confidence Bucket", cb.bucket, cb.count, ""])
    for mc in analytics.media_type_comparison:
        writer.writerow(["Media Comparison", mc.media_type, mc.detections, f"Sessions={mc.sessions}; AvgConf={mc.avg_confidence * 100:.1f}%"])
    for tr in analytics.detection_trends:
        writer.writerow(["Daily Trend", tr.date, tr.detections, f"Sessions={tr.records}; Waste={tr.waste_detections}"])
    for sz in analytics.global_spatial_zones:
        writer.writerow(["Spatial Zone", sz.zone_label, sz.detection_count, f"Marine={sz.marine_life_count}; Waste={sz.waste_count}"])

    return output.getvalue()


def analytics_to_pdf_bytes(analytics: AnalyticsResponse) -> bytes:
    """Render a real vector binary PDF summary report for filtered analytics using Matplotlib PdfPages."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        fig = plt.figure(figsize=(8.27, 11.69))  # A4 portrait
        ax = fig.add_axes([0.06, 0.05, 0.88, 0.90])
        ax.axis("off")

        y = 0.97
        ax.text(0.0, y, "AquaVision AI — Real-Data Analytics Report", fontsize=16, fontweight="bold", color="#0369A1")
        y -= 0.03
        gen_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        ax.text(0.0, y, f"Generated: {gen_time}", fontsize=9, color="#475569")
        y -= 0.025

        active_f = [
            f"{k}={v}" for k, v in (analytics.applied_filters or {}).items()
            if v not in (None, "", 0.0, 1.0)
        ]
        filter_line = "Filters: " + (", ".join(active_f) if active_f else "None (All persisted sessions)")
        ax.text(0.0, y, filter_line[:110], fontsize=8.5, color="#334155")
        y -= 0.035

        ax.text(0.0, y, "Key Performance Indicators", fontsize=12, fontweight="bold", color="#0F172A")
        y -= 0.025
        kpi_lines = [
            f"Total Detections: {analytics.total_detections}    |    Total Sessions: {analytics.total_records}",
            f"Images Analyzed: {analytics.images_processed}    |    Videos Analyzed: {analytics.videos_processed}",
            f"Unique Classes: {analytics.unique_classes_detected}    |    Average Confidence: {analytics.avg_confidence * 100:.1f}%",
            f"Total Waste Detections: {analytics.total_waste_detections}    |    Estimated Tracked Objects: {analytics.estimated_tracked_objects}",
        ]
        for line in kpi_lines:
            ax.text(0.01, y, line, fontsize=9.5, color="#1E293B")
            y -= 0.023

        y -= 0.02
        ax.text(0.0, y, "Category Breakdown", fontsize=12, fontweight="bold", color="#0F172A")
        y -= 0.023
        if analytics.category_distribution:
            for c in analytics.category_distribution[:10]:
                ax.text(0.01, y, f"- {c.category}: {c.count} detection(s)", fontsize=9, color="#1E293B")
                y -= 0.02
        else:
            ax.text(0.01, y, "- No category detections recorded.", fontsize=9, color="#64748B")
            y -= 0.02

        y -= 0.02
        ax.text(0.0, y, "Top Detected Classes", fontsize=12, fontweight="bold", color="#0F172A")
        y -= 0.023
        if analytics.class_distribution:
            for cls in analytics.class_distribution[:14]:
                ax.text(
                    0.01,
                    y,
                    f"- {cls.name} ({cls.category}): {cls.count} detections | Avg conf {cls.avg_confidence * 100:.1f}%",
                    fontsize=9,
                    color="#1E293B",
                )
                y -= 0.02
        else:
            ax.text(0.01, y, "- No class detections recorded.", fontsize=9, color="#64748B")
            y -= 0.02

        y -= 0.02
        ax.text(0.0, y, "Image vs Video & Tracking Summary", fontsize=12, fontweight="bold", color="#0F172A")
        y -= 0.023
        for mc in analytics.media_type_comparison:
            ax.text(
                0.01,
                y,
                f"- {mc.media_type}: {mc.sessions} session(s), {mc.detections} detection(s), Avg conf {mc.avg_confidence * 100:.1f}%",
                fontsize=9,
                color="#1E293B",
            )
            y -= 0.02
        if analytics.video_tracking_stats:
            vt = analytics.video_tracking_stats
            ax.text(
                0.01,
                y,
                f"- Video Tracking: {vt.total_tracks} estimated track(s) across {vt.tracked_videos} video(s), avg duration {vt.avg_track_duration_sec:.2f}s",
                fontsize=9,
                color="#1E293B",
            )
            y -= 0.025

        y -= 0.015
        ax.text(0.0, max(y, 0.04), analytics.trend_status_message[:115], fontsize=8.5, color="#475569")

        pdf.savefig(fig)
        plt.close(fig)

    buf.seek(0)
    return buf.read()


def _compute_waste_indicator(waste_count: int, unique_waste_classes: int, coverage_pct: float) -> ExperimentalWasteIndicator:
    """Deterministic, transparent experimental indicator using only observable image/detection quantities."""
    count_term = min(waste_count * 10.0, 45.0)
    diversity_term = min(unique_waste_classes * 10.0, 20.0)
    area_term = min(coverage_pct * 3.5, 35.0)
    score = round(min(100.0, count_term + diversity_term + area_term), 1)
    return ExperimentalWasteIndicator(
        score=score,
        formula="min(100, min(waste_count * 10, 45) + min(unique_waste_classes * 10, 20) + min(waste_coverage_pct * 3.5, 35))",
        inputs={
            "waste_count": float(waste_count),
            "unique_waste_classes": float(unique_waste_classes),
            "waste_coverage_pct": round(coverage_pct, 3),
        },
    )


def _supported_waste_classes_info() -> tuple[List[str], List[str]]:
    status = model_manager.get_status()
    supported = [c for c in status.supported_classes if is_waste_category(map_class_to_category(c), c)]
    sup_lower = {s.lower().rstrip("s") for s in supported}
    unsupported = [ex for ex in DOMAIN_EXAMPLES[CATEGORY_WASTE] if ex.lower().rstrip("s") not in sup_lower]
    return supported, unsupported


def compute_pollution_summary(db: Session) -> PollutionSummaryResponse:
    """Compute marine waste & pollution statistics from stored detections."""
    supported_waste, unsupported_waste = _supported_waste_classes_info()
    records = db.query(DetectionRecord).order_by(DetectionRecord.upload_timestamp.desc()).all()
    if not records:
        return PollutionSummaryResponse(
            total_records_analyzed=0,
            polluted_records_count=0,
            clean_records_count=0,
            total_detections=0,
            total_waste_detections=0,
            waste_share_pct=0.0,
            supported_waste_classes=supported_waste,
            unsupported_waste_examples=unsupported_waste,
        )

    waste_class_counts: Dict[str, int] = defaultdict(int)
    polluted_records: List[RecentActivityItem] = []
    all_records: List[RecentActivityItem] = []
    trend_map: Dict[str, Dict[str, int]] = defaultdict(lambda: {"detections": 0, "records": 0, "waste": 0})
    waste_spatial: Dict[str, int] = {label: 0 for row in ZONE_LABELS_3X3 for label in row}
    waste_confs: List[float] = []
    waste_covs: List[float] = []
    total_detections = 0
    total_waste = 0

    for rec in records:
        total_detections += int(rec.total_detections)
        rec_waste = 0
        rec_w = max(int(rec.width_px or 1), 1)
        rec_h = max(int(rec.height_px or 1), 1)

        for cls_name, cnt in (rec.class_counts or {}).items():
            if is_waste_category(map_class_to_category(cls_name), cls_name):
                waste_class_counts[cls_name] += int(cnt)
                rec_waste += int(cnt)

        for it in rec.items or []:
            if is_waste_category(it.category, it.class_name):
                waste_confs.append(float(it.confidence))
                waste_covs.append(float(it.frame_coverage_pct or 0.0))
                _, _, zlbl = assign_region(float(it.center_x or 0.0), float(it.center_y or 0.0), rec_w, rec_h, 3)
                waste_spatial[zlbl] += 1

        day = rec.upload_timestamp.strftime("%Y-%m-%d")
        trend_map[day]["records"] += 1
        trend_map[day]["detections"] += int(rec.total_detections)
        trend_map[day]["waste"] += rec_waste

        activity_item = RecentActivityItem(
            id=rec.id,
            media_filename=rec.media_filename,
            media_type=rec.media_type,
            upload_timestamp=rec.upload_timestamp,
            total_detections=rec_waste,
            avg_confidence=rec.avg_confidence,
            top_classes=[
                c for c in (rec.class_counts or {}).keys()
                if is_waste_category(map_class_to_category(c), c)
            ],
            processed_url=media_url(rec.processed_file_path),
        )
        all_records.append(activity_item)

        if rec_waste > 0:
            total_waste += rec_waste
            polluted_records.append(activity_item)

    polluted_count = len(polluted_records)
    clean_count = len(records) - polluted_count
    waste_share_pct = round((total_waste / max(total_detections, 1)) * 100.0, 2) if total_detections > 0 else 0.0
    avg_waste_conf = round(sum(waste_confs) / len(waste_confs), 4) if waste_confs else 0.0
    avg_waste_cov = round(sum(waste_covs) / len(waste_covs), 3) if waste_covs else 0.0

    return PollutionSummaryResponse(
        total_records_analyzed=len(records),
        polluted_records_count=polluted_count,
        clean_records_count=clean_count,
        total_detections=total_detections,
        total_waste_detections=total_waste,
        waste_share_pct=waste_share_pct,
        avg_waste_confidence=avg_waste_conf,
        avg_waste_coverage_pct=avg_waste_cov,
        supported_waste_classes=supported_waste,
        unsupported_waste_examples=unsupported_waste,
        waste_class_counts=dict(waste_class_counts),
        waste_spatial_zones=[
            GlobalSpatialZone(zone_label=lbl, detection_count=cnt, waste_count=cnt, marine_life_count=0)
            for lbl, cnt in waste_spatial.items()
        ],
        experimental_indicator=_compute_waste_indicator(total_waste, len(waste_class_counts), avg_waste_cov),
        polluted_records=polluted_records[:15],
        all_records=all_records[:30],
        trend=[
            TrendPoint(
                date=day,
                detections=v["detections"],
                records=v["records"],
                waste_detections=v["waste"],
            )
            for day, v in sorted(trend_map.items())
        ],
    )


def compute_waste_record_detail(record: DetectionRecord) -> WasteRecordDetailResponse:
    """Build record-level marine waste breakdown, spatial zones, video timeline, and summary."""
    supported_waste, _ = _supported_waste_classes_info()
    w = max(int(record.width_px or 1), 1)
    h = max(int(record.height_px or 1), 1)
    waste_items = [it for it in (record.items or []) if is_waste_category(it.category, it.class_name)]

    waste_counts: Dict[str, int] = defaultdict(int)
    confs: List[float] = []
    total_area = 0.0
    total_cov = 0.0
    grid_classes: List[List[Dict[str, int]]] = [[{} for _ in range(3)] for _ in range(3)]
    timeline_map: Dict[int, Dict[str, object]] = {}

    for it in waste_items:
        waste_counts[it.class_name] += 1
        confs.append(float(it.confidence))
        total_area += float(it.pixel_area or 0.0)
        total_cov += float(it.frame_coverage_pct or 0.0)
        r, c, _ = assign_region(float(it.center_x or 0.0), float(it.center_y or 0.0), w, h, 3)
        grid_classes[r][c][it.class_name] = grid_classes[r][c].get(it.class_name, 0) + 1

        if record.media_type == "video":
            fidx = int(it.frame_index)
            entry = timeline_map.setdefault(
                fidx,
                {"frame_index": fidx, "timestamp_sec": float(it.timestamp_sec or 0.0), "detections": 0, "classes": {}},
            )
            entry["detections"] = int(entry["detections"]) + 1
            cls_dict = entry["classes"]
            cls_dict[it.class_name] = cls_dict.get(it.class_name, 0) + 1

    waste_tracks = [
        VideoTrackOut(
            track_id=t.track_id,
            class_id=t.class_id,
            class_name=t.class_name,
            category=t.category,
            first_seen_frame=t.first_seen_frame,
            last_seen_frame=t.last_seen_frame,
            first_seen_sec=t.first_seen_sec,
            last_seen_sec=t.last_seen_sec,
            duration_sec=t.duration_sec,
            frame_appearances=t.frame_appearances,
            min_confidence=t.min_confidence,
            max_confidence=t.max_confidence,
            avg_confidence=t.avg_confidence,
            movement_direction=t.movement_direction,
            trajectory_points=t.trajectory_points or [],
        )
        for t in (record.tracks or [])
        if is_waste_category(t.category, t.class_name)
    ]

    if not waste_items:
        waste_summary = f"No supported waste objects were detected in {record.media_filename}."
    else:
        parts = [f"{cnt} {cls}" for cls, cnt in sorted(waste_counts.items(), key=lambda kv: kv[1], reverse=True)]
        joined = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + f" and {parts[-1]}"
        waste_summary = f"The model detected {joined} in {record.media_filename}."
        if record.media_type == "video":
            waste_summary += f" Across sampled frames, these correspond to ~{len(waste_tracks)} estimated tracked waste object(s)."

    zone_grid = [
        SpatialZoneCell(
            row=r,
            col=c,
            zone_label=ZONE_LABELS_3X3[r][c],
            detection_count=sum(grid_classes[r][c].values()),
            classes=grid_classes[r][c],
            categories={CATEGORY_WASTE: sum(grid_classes[r][c].values())} if grid_classes[r][c] else {},
        )
        for r in range(3)
        for c in range(3)
    ]

    cov_clamped = round(min(100.0, total_cov), 3)
    waste_share = round((len(waste_items) / max(record.total_detections, 1)) * 100.0, 2) if record.total_detections > 0 else 0.0
    avg_conf = round(sum(confs) / len(confs), 4) if confs else 0.0

    return WasteRecordDetailResponse(
        record_id=record.id,
        media_filename=record.media_filename,
        media_type=record.media_type,
        width_px=w,
        height_px=h,
        total_detections=record.total_detections,
        total_waste_detections=len(waste_items),
        waste_share_pct=waste_share,
        avg_waste_confidence=avg_conf,
        total_waste_area_px2=round(total_area, 2),
        waste_coverage_pct=cov_clamped,
        estimated_tracked_waste_objects=len(waste_tracks) if record.media_type == "video" else None,
        waste_class_counts=dict(waste_counts),
        waste_summary=waste_summary,
        supported_waste_classes=supported_waste,
        spatial_zones=zone_grid,
        video_waste_timeline=[VideoTimelinePoint(**timeline_map[k]) for k in sorted(timeline_map.keys())],
        waste_tracks=waste_tracks,
        experimental_indicator=_compute_waste_indicator(len(waste_items), len(waste_counts), cov_clamped),
        original_url=media_url(record.original_file_path) or "",
        processed_url=media_url(record.processed_file_path),
        heatmap_url=f"/api/analytics/spatial/{record.id}/heatmap?category=Waste+%26+Pollution",
        items=[item_to_schema(it, w, h) for it in waste_items],
    )
