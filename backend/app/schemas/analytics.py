from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ClassCountPoint(BaseModel):
    name: str
    category: str
    count: int
    avg_confidence: float


class CategoryCountPoint(BaseModel):
    category: str
    count: int


class TrendPoint(BaseModel):
    date: str
    detections: int
    records: int
    waste_detections: int


class ConfidenceBucket(BaseModel):
    bucket: str
    count: int


class RecentActivityItem(BaseModel):
    id: str
    media_filename: str
    media_type: str
    upload_timestamp: datetime
    total_detections: int
    avg_confidence: float
    top_classes: List[str] = Field(default_factory=list)
    processed_url: Optional[str] = None
    model_name: str = ""
    status: str = "Completed"
    batch_id: Optional[str] = None
    enhanced_applied: bool = False
    waste_detections: int = 0


class GlobalSpatialZone(BaseModel):
    zone_label: str
    detection_count: int
    waste_count: int
    marine_life_count: int


class MediaComparisonPoint(BaseModel):
    media_type: str
    sessions: int
    detections: int
    avg_confidence: float
    avg_detections_per_session: float


class VideoTrackingStatsOut(BaseModel):
    total_tracks: int
    tracked_videos: int
    avg_track_duration_sec: float
    max_track_duration_sec: float
    tracks_by_class: List[ClassCountPoint] = Field(default_factory=list)
    movement_breakdown: Dict[str, int] = Field(default_factory=dict)


class FilterSessionOption(BaseModel):
    id: str
    media_filename: str
    media_type: str


class FilterBatchOption(BaseModel):
    id: str
    name: str


class AnalyticsFilterOptions(BaseModel):
    available_classes: List[str] = Field(default_factory=list)
    available_categories: List[str] = Field(default_factory=list)
    available_batches: List[FilterBatchOption] = Field(default_factory=list)
    available_sessions: List[FilterSessionOption] = Field(default_factory=list)


class AnalyticsResponse(BaseModel):
    total_records: int
    images_processed: int
    videos_processed: int
    total_detections: int
    unique_classes_detected: int
    unique_categories_detected: int
    avg_confidence: float
    avg_processing_time_ms: float
    total_waste_detections: int = 0
    estimated_tracked_objects: int = 0
    tracked_videos_count: int = 0
    trend_status_message: str = ""
    recent_activity_total: int = 0
    applied_filters: Dict[str, Any] = Field(default_factory=dict)
    class_distribution: List[ClassCountPoint] = Field(default_factory=list)
    category_distribution: List[CategoryCountPoint] = Field(default_factory=list)
    waste_distribution: List[ClassCountPoint] = Field(default_factory=list)
    detection_trends: List[TrendPoint] = Field(default_factory=list)
    confidence_distribution: List[ConfidenceBucket] = Field(default_factory=list)
    media_type_comparison: List[MediaComparisonPoint] = Field(default_factory=list)
    video_tracking_stats: Optional[VideoTrackingStatsOut] = None
    global_spatial_zones: List[GlobalSpatialZone] = Field(default_factory=list)
    recent_activity: List[RecentActivityItem] = Field(default_factory=list)
    filter_options: AnalyticsFilterOptions = Field(default_factory=AnalyticsFilterOptions)


from app.schemas.detection import DetectionItemOut, SpatialZoneCell, VideoTimelinePoint, VideoTrackOut


class ExperimentalWasteIndicator(BaseModel):
    score: float
    label: str = "Experimental AquaVision Waste Indicator — not an official environmental pollution index."
    formula: str
    inputs: Dict[str, float] = Field(default_factory=dict)
    disclaimer: str = (
        "Single images or short clips do not establish overall environmental pollution severity, "
        "waste mass, chemical toxicity, or ecological damage."
    )


class PollutionSummaryResponse(BaseModel):
    total_records_analyzed: int
    polluted_records_count: int
    clean_records_count: int
    total_detections: int
    total_waste_detections: int
    waste_share_pct: float
    avg_waste_confidence: float = 0.0
    avg_waste_coverage_pct: float = 0.0
    supported_waste_classes: List[str] = Field(default_factory=list)
    unsupported_waste_examples: List[str] = Field(default_factory=list)
    waste_class_counts: Dict[str, int] = Field(default_factory=dict)
    waste_spatial_zones: List[GlobalSpatialZone] = Field(default_factory=list)
    experimental_indicator: Optional[ExperimentalWasteIndicator] = None
    polluted_records: List[RecentActivityItem] = Field(default_factory=list)
    all_records: List[RecentActivityItem] = Field(default_factory=list)
    trend: List[TrendPoint] = Field(default_factory=list)


class WasteRecordDetailResponse(BaseModel):
    record_id: str
    media_filename: str
    media_type: str
    width_px: int
    height_px: int
    total_detections: int
    total_waste_detections: int
    waste_share_pct: float
    avg_waste_confidence: float
    total_waste_area_px2: float
    waste_coverage_pct: float
    estimated_tracked_waste_objects: Optional[int] = None
    waste_class_counts: Dict[str, int] = Field(default_factory=dict)
    waste_summary: str
    supported_waste_classes: List[str] = Field(default_factory=list)
    spatial_zones: List[SpatialZoneCell] = Field(default_factory=list)
    video_waste_timeline: List[VideoTimelinePoint] = Field(default_factory=list)
    waste_tracks: List[VideoTrackOut] = Field(default_factory=list)
    experimental_indicator: ExperimentalWasteIndicator
    original_url: str
    processed_url: Optional[str] = None
    heatmap_url: str
    items: List[DetectionItemOut] = Field(default_factory=list)
