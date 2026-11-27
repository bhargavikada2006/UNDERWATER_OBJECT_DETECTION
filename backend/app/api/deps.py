from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import (
    CUSTOM_MODEL_PATH,
    DEFAULT_CONFIDENCE_THRESHOLD,
    DEFAULT_IOU_THRESHOLD,
    DEFAULT_MAX_UPLOAD_MB,
    DEFAULT_MODEL_KEY,
    DEFAULT_VIDEO_FRAME_STRIDE,
)
from app.db.models import AppSettings, DetectionRecord
from app.schemas.detection import (
    DetectionRecordResponse,
    SceneMetricsOut,
    VideoAnalyticsSummary,
    VideoTimelinePoint,
    VideoTrackOut,
)
from app.services.analytics_service import media_url
from app.services.model_adapter import model_manager
from app.services.scene_spatial import build_scene_summary, build_scene_understanding, item_to_schema


def get_or_create_settings(db: Session) -> AppSettings:
    """Fetch singleton runtime settings row or initialize defaults."""
    row = db.query(AppSettings).filter(AppSettings.id == 1).first()
    if row is None:
        row = AppSettings(
            id=1,
            active_model_key=DEFAULT_MODEL_KEY,
            custom_weights_path=CUSTOM_MODEL_PATH,
            confidence_threshold=DEFAULT_CONFIDENCE_THRESHOLD,
            iou_threshold=DEFAULT_IOU_THRESHOLD,
            max_upload_mb=DEFAULT_MAX_UPLOAD_MB,
            video_frame_stride=DEFAULT_VIDEO_FRAME_STRIDE,
            auto_enhance_default=False,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def _build_video_analytics(record: DetectionRecord) -> VideoAnalyticsSummary | None:
    if record.media_type != "video":
        return None
    items = record.items or []
    tracks = record.tracks or []
    per_class_tracks: dict[str, int] = {}
    durations: list[float] = []
    for t in tracks:
        per_class_tracks[t.class_name] = per_class_tracks.get(t.class_name, 0) + 1
        durations.append(float(t.duration_sec or 0.0))

    frames_map: dict[int, dict] = {}
    frames_with_class: dict[str, set[int]] = {}
    conf_buckets = {"0-40%": 0, "40-60%": 0, "60-80%": 0, "80-100%": 0}
    for it in items:
        fidx = int(it.frame_index)
        entry = frames_map.setdefault(
            fidx,
            {"frame_index": fidx, "timestamp_sec": float(it.timestamp_sec or 0.0), "detections": 0, "classes": {}},
        )
        entry["detections"] += 1
        entry["classes"][it.class_name] = entry["classes"].get(it.class_name, 0) + 1
        frames_with_class.setdefault(it.class_name, set()).add(fidx)

        pct = float(it.confidence) * 100.0
        if pct < 40:
            conf_buckets["0-40%"] += 1
        elif pct < 60:
            conf_buckets["40-60%"] += 1
        elif pct < 80:
            conf_buckets["60-80%"] += 1
        else:
            conf_buckets["80-100%"] += 1

    timeline = [
        VideoTimelinePoint(**frames_map[k]) for k in sorted(frames_map.keys())
    ]

    return VideoAnalyticsSummary(
        total_frame_detections=record.total_detections,
        estimated_unique_tracks=len(tracks),
        per_class_detections=record.class_counts or {},
        per_class_estimated_tracks=per_class_tracks,
        frames_with_class={k: len(v) for k, v in frames_with_class.items()},
        avg_track_duration_sec=round(sum(durations) / len(durations), 3) if durations else 0.0,
        max_track_duration_sec=round(max(durations), 3) if durations else 0.0,
        confidence_distribution=conf_buckets,
        detection_timeline=timeline,
    )


def record_to_response(record: DetectionRecord, duplicate_of_existing: bool = False) -> DetectionRecordResponse:
    """Serialize a DetectionRecord ORM instance to API response schema."""
    scene_metrics = SceneMetricsOut(**record.scene_metrics) if record.scene_metrics else None
    w = max(int(record.width_px or 1), 1)
    h = max(int(record.height_px or 1), 1)
    class_counts = record.class_counts or {}
    tracks_out = [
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
    ]
    return DetectionRecordResponse(
        id=record.id,
        media_filename=record.media_filename,
        media_type=record.media_type,
        file_hash=record.file_hash,
        file_size_bytes=record.file_size_bytes,
        upload_timestamp=record.upload_timestamp,
        model_name=record.model_name,
        model_version=record.model_version,
        confidence_threshold=record.confidence_threshold,
        iou_threshold=record.iou_threshold,
        width_px=record.width_px,
        height_px=record.height_px,
        video_fps=record.video_fps,
        video_duration_sec=record.video_duration_sec,
        video_total_frames=record.video_total_frames,
        video_sampled_frames=record.video_sampled_frames,
        video_frame_stride=record.video_frame_stride,
        total_detections=record.total_detections,
        unique_classes_count=record.unique_classes_count,
        avg_confidence=record.avg_confidence,
        class_counts=class_counts,
        category_counts=record.category_counts or {},
        scene_metrics=scene_metrics,
        scene_summary=record.notes or build_scene_summary(class_counts, record.total_detections),
        scene_understanding=build_scene_understanding(record),
        device=model_manager.get_status().device,
        processing_time_ms=record.processing_time_ms,
        original_url=media_url(record.original_file_path) or "",
        processed_url=media_url(record.processed_file_path),
        enhanced_applied=bool(record.enhanced_applied),
        batch_id=record.batch_id,
        duplicate_of_existing=duplicate_of_existing,
        items=[item_to_schema(item, w, h) for item in (record.items or [])],
        tracks=tracks_out,
        video_analytics=_build_video_analytics(record),
    )
