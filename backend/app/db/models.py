from __future__ import annotations

import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DetectionRecord(Base):
    """Persisted media analysis session for an uploaded image or video."""

    __tablename__ = "detection_records"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    media_filename = Column(String(255), nullable=False)
    media_type = Column(String(16), nullable=False, index=True)  # "image" | "video"
    file_hash = Column(String(64), nullable=True, index=True)
    file_size_bytes = Column(Integer, nullable=False, default=0)

    upload_timestamp = Column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    model_name = Column(String(255), nullable=False)
    model_version = Column(String(128), nullable=False)
    confidence_threshold = Column(Float, nullable=False, default=0.25)
    iou_threshold = Column(Float, nullable=False, default=0.45)

    width_px = Column(Integer, nullable=True)
    height_px = Column(Integer, nullable=True)
    video_fps = Column(Float, nullable=True)
    video_duration_sec = Column(Float, nullable=True)
    video_total_frames = Column(Integer, nullable=True)
    video_sampled_frames = Column(Integer, nullable=True)
    video_frame_stride = Column(Integer, nullable=True)

    total_detections = Column(Integer, nullable=False, default=0)
    unique_classes_count = Column(Integer, nullable=False, default=0)
    avg_confidence = Column(Float, nullable=False, default=0.0)
    class_counts = Column(JSON, nullable=False, default=dict)
    category_counts = Column(JSON, nullable=False, default=dict)
    scene_metrics = Column(JSON, nullable=True)
    processing_time_ms = Column(Float, nullable=False, default=0.0)

    original_file_path = Column(String(512), nullable=False)
    processed_file_path = Column(String(512), nullable=True)
    enhanced_applied = Column(Boolean, nullable=False, default=False)
    batch_id = Column(
        String(36),
        ForeignKey("batch_jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    notes = Column(Text, nullable=True)

    items = relationship(
        "DetectionItem",
        back_populates="record",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    tracks = relationship(
        "VideoTrack",
        back_populates="record",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class DetectionItem(Base):
    """Individual bounding box detection belonging to a DetectionRecord."""

    __tablename__ = "detection_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    record_id = Column(
        String(36),
        ForeignKey("detection_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    frame_index = Column(Integer, nullable=False, default=0)
    timestamp_sec = Column(Float, nullable=True)
    track_id = Column(Integer, nullable=True)

    class_id = Column(Integer, nullable=False)
    class_name = Column(String(128), nullable=False, index=True)
    category = Column(String(64), nullable=False, index=True)
    confidence = Column(Float, nullable=False)

    x1 = Column(Float, nullable=False)
    y1 = Column(Float, nullable=False)
    x2 = Column(Float, nullable=False)
    y2 = Column(Float, nullable=False)

    pixel_width = Column(Float, nullable=False)
    pixel_height = Column(Float, nullable=False)
    pixel_area = Column(Float, nullable=False)
    frame_coverage_pct = Column(Float, nullable=False, default=0.0)
    center_x = Column(Float, nullable=False)
    center_y = Column(Float, nullable=False)

    record = relationship("DetectionRecord", back_populates="items")


class VideoTrack(Base):
    """Estimated multi-frame object track belonging to a video DetectionRecord."""

    __tablename__ = "video_tracks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    record_id = Column(
        String(36),
        ForeignKey("detection_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    track_id = Column(Integer, nullable=False)
    class_id = Column(Integer, nullable=False)
    class_name = Column(String(128), nullable=False)
    category = Column(String(64), nullable=False)

    first_seen_frame = Column(Integer, nullable=False)
    last_seen_frame = Column(Integer, nullable=False)
    first_seen_sec = Column(Float, nullable=False)
    last_seen_sec = Column(Float, nullable=False)
    duration_sec = Column(Float, nullable=False, default=0.0)
    frame_appearances = Column(Integer, nullable=False, default=1)

    min_confidence = Column(Float, nullable=False)
    max_confidence = Column(Float, nullable=False)
    avg_confidence = Column(Float, nullable=False)
    movement_direction = Column(String(64), nullable=False, default="Stationary / Low Motion")
    trajectory_points = Column(JSON, nullable=False, default=list)

    record = relationship("DetectionRecord", back_populates="tracks")


class EnhancementRecord(Base):
    """Persisted underwater image enhancement configuration and before/after quality metrics."""

    __tablename__ = "enhancement_records"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    filename = Column(String(255), nullable=False)
    preset_name = Column(String(64), nullable=False, default="Natural")
    config = Column(JSON, nullable=False, default=dict)
    operations_applied = Column(JSON, nullable=False, default=list)
    before_metrics = Column(JSON, nullable=False, default=dict)
    after_metrics = Column(JSON, nullable=False, default=dict)
    original_file_path = Column(String(512), nullable=False)
    enhanced_file_path = Column(String(512), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class AppSettings(Base):
    """Singleton persisted runtime configuration for AquaVision AI."""

    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True, default=1)
    active_model_key = Column(String(128), nullable=False, default="mbari-fathomnet-yolov8x")
    custom_weights_path = Column(String(512), nullable=False, default="")
    preferred_device = Column(String(32), nullable=False, default="auto")
    confidence_threshold = Column(Float, nullable=False, default=0.25)
    iou_threshold = Column(Float, nullable=False, default=0.45)
    conf_high_threshold = Column(Float, nullable=False, default=0.75)
    conf_medium_threshold = Column(Float, nullable=False, default=0.45)
    max_upload_mb = Column(Integer, nullable=False, default=100)
    max_video_upload_mb = Column(Integer, nullable=False, default=250)
    video_frame_stride = Column(Integer, nullable=False, default=5)
    auto_enhance_default = Column(Boolean, nullable=False, default=False)
    default_category_filters = Column(JSON, nullable=False, default=list)
    ui_theme = Column(String(32), nullable=False, default="abyss")
    animations_enabled = Column(Boolean, nullable=False, default=True)
    reduced_motion = Column(Boolean, nullable=False, default=False)
    default_export_format = Column(String(16), nullable=False, default="pdf")
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class BatchJob(Base):
    """Persisted batch underwater image analysis job with queue tracking."""

    __tablename__ = "batch_jobs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), nullable=False)
    status = Column(String(32), nullable=False, default="pending", index=True)
    model_name = Column(String(255), nullable=False)
    model_version = Column(String(128), nullable=False)
    device = Column(String(32), nullable=False, default="cpu")
    worker_concurrency = Column(Integer, nullable=False, default=1)
    confidence_threshold = Column(Float, nullable=False, default=0.25)
    iou_threshold = Column(Float, nullable=False, default=0.45)
    enhanced_applied = Column(Boolean, nullable=False, default=False)
    client_request_id = Column(String(128), nullable=True, index=True)

    total_files = Column(Integer, nullable=False, default=0)
    completed_count = Column(Integer, nullable=False, default=0)
    failed_count = Column(Integer, nullable=False, default=0)
    cancelled_count = Column(Integer, nullable=False, default=0)
    total_detections = Column(Integer, nullable=False, default=0)

    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    items = relationship(
        "BatchJobItem",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="BatchJobItem.item_index",
        lazy="selectin",
    )


class BatchJobItem(Base):
    """Individual image queue item belonging to a BatchJob."""

    __tablename__ = "batch_job_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    batch_id = Column(
        String(36),
        ForeignKey("batch_jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_index = Column(Integer, nullable=False, default=0)
    filename = Column(String(255), nullable=False)
    file_size_bytes = Column(Integer, nullable=False, default=0)
    file_hash = Column(String(64), nullable=True, index=True)
    staged_file_path = Column(String(512), nullable=True)
    status = Column(String(32), nullable=False, default="pending", index=True)
    record_id = Column(
        String(36),
        ForeignKey("detection_records.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    duplicate_of_record = Column(Boolean, nullable=False, default=False)
    total_detections = Column(Integer, nullable=False, default=0)
    avg_confidence = Column(Float, nullable=False, default=0.0)
    processing_time_ms = Column(Float, nullable=False, default=0.0)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    batch = relationship("BatchJob", back_populates="items")
    record = relationship("DetectionRecord", foreign_keys=[record_id], lazy="selectin")


class GeneratedReport(Base):
    """Persisted Report Center artifact record with stored vector PDF path and snapshot metadata."""

    __tablename__ = "generated_reports"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    report_type = Column(String(32), nullable=False, index=True)  # single_image|video|batch|comparison|waste|analytics
    title = Column(String(255), nullable=False)
    scope_label = Column(String(255), nullable=False)
    record_id = Column(String(36), nullable=True, index=True)
    batch_id = Column(String(36), nullable=True, index=True)
    record_a_id = Column(String(36), nullable=True)
    record_b_id = Column(String(36), nullable=True)

    total_detections = Column(Integer, nullable=False, default=0)
    waste_detections = Column(Integer, nullable=False, default=0)
    avg_confidence = Column(Float, nullable=False, default=0.0)
    pdf_file_path = Column(String(512), nullable=True)
    snapshot = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class AquaSafeCache(Base):
    """Persistent TTL cache for verified external AquaSafe hazard source fetches."""

    __tablename__ = "aquasafe_cache"

    cache_key = Column(String(255), primary_key=True)
    source_name = Column(String(64), nullable=False, index=True)
    payload = Column(JSON, nullable=False, default=dict)
    fetched_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)


class LostObjectAnalysisRecord(Base):
    """Persisted underwater Lost Object Finder recovery scan session."""

    __tablename__ = "lost_object_analyses"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    video_filename = Column(String(255), nullable=False)
    video_size_bytes = Column(Integer, nullable=False, default=0)
    video_duration_sec = Column(Float, nullable=False, default=0.0)
    video_fps = Column(Float, nullable=False, default=24.0)
    width_px = Column(Integer, nullable=False, default=0)
    height_px = Column(Integer, nullable=False, default=0)

    target_name = Column(String(128), nullable=False)
    target_category = Column(String(64), nullable=False, default="predefined")
    target_description = Column(Text, nullable=True)
    detection_mode = Column(String(48), nullable=False, default="yolo_target")
    model_name = Column(String(255), nullable=False, default="")
    model_version = Column(String(128), nullable=False, default="")

    enhance_applied = Column(Boolean, nullable=False, default=True)
    frame_stride = Column(Integer, nullable=False, default=5)
    confidence_threshold = Column(Float, nullable=False, default=0.25)

    video_file_path = Column(String(512), nullable=True)
    reference_image_path = Column(String(512), nullable=True)

    status = Column(String(32), nullable=False, default="queued", index=True)
    current_stage = Column(String(64), nullable=False, default="Uploading video")
    progress_pct = Column(Float, nullable=False, default=0.0)
    frames_analyzed = Column(Integer, nullable=False, default=0)
    total_frames = Column(Integer, nullable=False, default=0)
    detection_count = Column(Integer, nullable=False, default=0)
    unique_tracks = Column(Integer, nullable=False, default=0)
    highest_confidence = Column(Float, nullable=False, default=0.0)
    processing_time_ms = Column(Float, nullable=False, default=0.0)
    best_detection_id = Column(Integer, nullable=True)
    tracks_summary = Column(JSON, nullable=False, default=list)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    detections = relationship(
        "LostObjectDetectionItem",
        back_populates="analysis",
        cascade="all, delete-orphan",
        order_by="LostObjectDetectionItem.id",
        lazy="selectin",
    )


class LostObjectDetectionItem(Base):
    """Individual frame match detected during a Lost Object Finder scan."""

    __tablename__ = "lost_object_detections"

    id = Column(Integer, primary_key=True, autoincrement=True)
    analysis_id = Column(
        String(36),
        ForeignKey("lost_object_analyses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    frame_index = Column(Integer, nullable=False, default=0)
    timestamp_sec = Column(Float, nullable=False, default=0.0)
    timestamp_formatted = Column(String(32), nullable=False, default="00:00:00")
    track_id = Column(Integer, nullable=True)
    detected_label = Column(String(128), nullable=False)
    confidence = Column(Float, nullable=False, default=0.0)
    similarity_score = Column(Float, nullable=True)
    sharpness_score = Column(Float, nullable=False, default=0.0)
    ranking_score = Column(Float, nullable=False, default=0.0)
    quality_label = Column(String(32), nullable=False, default="Moderate Quality")

    x1 = Column(Float, nullable=False)
    y1 = Column(Float, nullable=False)
    x2 = Column(Float, nullable=False)
    y2 = Column(Float, nullable=False)
    area_px2 = Column(Float, nullable=False, default=0.0)
    frame_coverage_pct = Column(Float, nullable=False, default=0.0)

    evidence_image_path = Column(String(512), nullable=True)
    original_frame_path = Column(String(512), nullable=True)
    crop_image_path = Column(String(512), nullable=True)

    analysis = relationship("LostObjectAnalysisRecord", back_populates="detections")


class UserAccount(Base):
    """Registered AquaVision AI operator / researcher account."""

    __tablename__ = "user_accounts"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    full_name = Column(String(128), nullable=False)
    email = Column(String(255), nullable=False, unique=True, index=True)
    role = Column(String(64), nullable=False, default="Marine Researcher")
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_login_at = Column(DateTime(timezone=True), nullable=True)

