from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LostObjectCatalogEntry(BaseModel):
    key: str
    label: str
    aliases: List[str] = Field(default_factory=list)
    supported_by_active_model: bool
    matched_model_class: Optional[str] = None
    requires_reference_or_custom: bool
    support_note: str


class LostObjectCapabilitiesResponse(BaseModel):
    active_model_name: str
    active_model_version: str
    model_loaded: bool
    device: str
    supported_model_classes: List[str] = Field(default_factory=list)
    supports_reference_image_matching: bool = True
    supports_open_vocabulary: bool = False
    open_vocabulary_note: str
    allowed_video_extensions: List[str] = Field(default_factory=list)
    allowed_image_extensions: List[str] = Field(default_factory=list)
    max_video_upload_mb: int
    max_video_frames: int
    predefined_targets: List[LostObjectCatalogEntry] = Field(default_factory=list)


class LostObjectTrackSummaryOut(BaseModel):
    track_id: int
    detected_label: str
    first_seen_frame: int
    last_seen_frame: int
    first_seen_sec: float
    last_seen_sec: float
    first_seen_formatted: str
    last_seen_formatted: str
    duration_sec: float
    frame_appearances: int
    min_confidence: float
    max_confidence: float
    avg_confidence: float
    movement_direction: str


class LostObjectDetectionOut(BaseModel):
    id: int
    frame_index: int
    timestamp_sec: float
    timestamp_formatted: str
    track_id: Optional[int] = None
    detected_label: str
    confidence: float
    similarity_score: Optional[float] = None
    sharpness_score: float
    ranking_score: float
    quality_label: str
    x1: float
    y1: float
    x2: float
    y2: float
    area_px2: float
    frame_coverage_pct: float
    evidence_url: Optional[str] = None
    original_frame_url: Optional[str] = None
    crop_url: Optional[str] = None


class LostObjectTimelineEventOut(BaseModel):
    detection_id: int
    frame_index: int
    timestamp_sec: float
    timestamp_formatted: str
    confidence: float
    track_id: Optional[int] = None
    quality_label: str


class LostObjectResultResponse(BaseModel):
    analysis_id: str
    video_filename: str
    video_size_bytes: int
    video_duration_sec: float
    video_fps: float
    width_px: int
    height_px: int

    target_name: str
    target_category: str
    target_description: Optional[str] = None
    detection_mode: str
    model_name: str
    model_version: str
    enhance_applied: bool
    frame_stride: int
    confidence_threshold: float

    video_url: Optional[str] = None
    reference_image_url: Optional[str] = None

    status: str
    current_stage: str
    progress_pct: float
    frames_analyzed: int
    total_frames: int
    detection_count: int
    unique_tracks: int
    highest_confidence: float
    processing_time_ms: float
    best_detection: Optional[LostObjectDetectionOut] = None
    detections: List[LostObjectDetectionOut] = Field(default_factory=list)
    timeline_events: List[LostObjectTimelineEventOut] = Field(default_factory=list)
    tracks: List[LostObjectTrackSummaryOut] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None
    created_at: datetime


class LostObjectJobStatusResponse(BaseModel):
    analysis_id: str
    status: str
    current_stage: str
    progress_pct: float
    frames_analyzed: int
    total_frames: int
    eta_seconds: Optional[float] = None
    detection_count: int = 0
    error_message: Optional[str] = None
    result: Optional[LostObjectResultResponse] = None


class LostObjectHistoryItem(BaseModel):
    analysis_id: str
    video_filename: str
    target_name: str
    detection_mode: str
    status: str
    video_duration_sec: float
    frames_analyzed: int
    detection_count: int
    unique_tracks: int
    highest_confidence: float
    created_at: datetime
    best_evidence_url: Optional[str] = None
