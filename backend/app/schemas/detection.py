from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class BoundingBox(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float


class PixelMeasurements(BaseModel):
    width_px: float
    height_px: float
    area_px2: float
    frame_coverage_pct: float
    center_x_px: float
    center_y_px: float
    aspect_ratio: float
    relative_position: str = "Mid-Center"
    physical_size_status: str = "Real-world size unavailable — image calibration required."
    calibration_note: str = "Pixel-based uncalibrated measurement (physical units require camera calibration)."


class DetectionItemOut(BaseModel):
    id: Optional[int] = None
    frame_index: int = 0
    timestamp_sec: Optional[float] = None
    track_id: Optional[int] = None
    class_id: int
    class_name: str
    category: str
    confidence: float
    bbox: BoundingBox
    measurements: PixelMeasurements


class SceneMetricsOut(BaseModel):
    width_px: int
    height_px: int
    brightness_mean: float
    contrast_rms: float
    sharpness_laplacian: float
    blur_score: float = 0.0
    blue_green_dominance: float
    red_channel_attenuation: float
    visibility_index: float
    water_color_cast: str
    color_stats: Dict[str, float] = Field(default_factory=dict)
    quality_warnings: List[str] = Field(default_factory=list)
    histogram_rgb: Dict[str, List[int]] = Field(default_factory=dict)


class VideoTrackOut(BaseModel):
    track_id: int
    class_id: int
    class_name: str
    category: str
    first_seen_frame: int
    last_seen_frame: int
    first_seen_sec: float
    last_seen_sec: float
    duration_sec: float
    frame_appearances: int
    min_confidence: float
    max_confidence: float
    avg_confidence: float
    movement_direction: str
    trajectory_points: List[Dict[str, float]] = Field(default_factory=list)


class VideoTimelinePoint(BaseModel):
    frame_index: int
    timestamp_sec: float
    detections: int
    classes: Dict[str, int] = Field(default_factory=dict)


class VideoAnalyticsSummary(BaseModel):
    total_frame_detections: int
    estimated_unique_tracks: int
    per_class_detections: Dict[str, int] = Field(default_factory=dict)
    per_class_estimated_tracks: Dict[str, int] = Field(default_factory=dict)
    frames_with_class: Dict[str, int] = Field(default_factory=dict)
    avg_track_duration_sec: float = 0.0
    max_track_duration_sec: float = 0.0
    confidence_distribution: Dict[str, int] = Field(default_factory=dict)
    detection_timeline: List[VideoTimelinePoint] = Field(default_factory=list)
    tracking_note: str = (
        "Estimated unique tracks use motion/IoU association across sampled frames and are not permanent real-world identities; "
        "occlusion or missed detections can split or reassign track IDs."
    )


class SceneObjectDetail(BaseModel):
    class_name: str
    category: str
    count: int
    min_confidence: float
    avg_confidence: float
    max_confidence: float
    position_distribution: Dict[str, int] = Field(default_factory=dict)
    dominant_position: str
    avg_area_px2: float
    avg_coverage_pct: float
    estimated_tracks: Optional[int] = None
    time_intervals: List[str] = Field(default_factory=list)
    movement_directions: List[str] = Field(default_factory=list)


class ConfidenceOverview(BaseModel):
    mean_confidence: float
    min_confidence: float
    max_confidence: float
    high_conf_count: int
    medium_conf_count: int
    low_conf_count: int
    uncertainty_assessment: str


class UncertaintySeparation(BaseModel):
    model_detections: str
    visual_observations: str
    estimates: str
    unsupported_interpretations: List[str] = Field(default_factory=list)


class SceneUnderstandingOut(BaseModel):
    overall_description: str
    object_details: List[SceneObjectDetail] = Field(default_factory=list)
    categories_summary: Dict[str, int] = Field(default_factory=dict)
    spatial_observations: List[str] = Field(default_factory=list)
    confidence_overview: ConfidenceOverview
    environmental_observations: List[str] = Field(default_factory=list)
    video_observations: List[str] = Field(default_factory=list)
    uncertainty: UncertaintySeparation


class DetectionRecordResponse(BaseModel):
    id: str
    media_filename: str
    media_type: str
    file_hash: Optional[str] = None
    file_size_bytes: int
    upload_timestamp: datetime
    model_name: str
    model_version: str
    confidence_threshold: float
    iou_threshold: float
    width_px: Optional[int] = None
    height_px: Optional[int] = None
    video_fps: Optional[float] = None
    video_duration_sec: Optional[float] = None
    video_total_frames: Optional[int] = None
    video_sampled_frames: Optional[int] = None
    video_frame_stride: Optional[int] = None
    total_detections: int
    unique_classes_count: int
    avg_confidence: float
    class_counts: Dict[str, int] = Field(default_factory=dict)
    category_counts: Dict[str, int] = Field(default_factory=dict)
    scene_metrics: Optional[SceneMetricsOut] = None
    scene_summary: str = ""
    scene_understanding: Optional[SceneUnderstandingOut] = None
    device: str = "cpu"
    processing_time_ms: float
    original_url: str
    processed_url: Optional[str] = None
    enhanced_applied: bool = False
    batch_id: Optional[str] = None
    duplicate_of_existing: bool = False
    items: List[DetectionItemOut] = Field(default_factory=list)
    tracks: List[VideoTrackOut] = Field(default_factory=list)
    video_analytics: Optional[VideoAnalyticsSummary] = None


class HistoryListItem(BaseModel):
    id: str
    media_filename: str
    media_type: str
    upload_timestamp: datetime
    model_name: str
    model_version: str
    width_px: Optional[int] = None
    height_px: Optional[int] = None
    video_duration_sec: Optional[float] = None
    total_detections: int
    unique_classes_count: int
    avg_confidence: float
    class_counts: Dict[str, int] = Field(default_factory=dict)
    category_counts: Dict[str, int] = Field(default_factory=dict)
    processing_time_ms: float
    original_url: str
    processed_url: Optional[str] = None
    enhanced_applied: bool = False
    batch_id: Optional[str] = None
    status: str = "completed"


class HistoryFilterOptions(BaseModel):
    available_classes: List[str] = Field(default_factory=list)
    available_categories: List[str] = Field(default_factory=list)
    available_batches: List[Dict[str, str]] = Field(default_factory=list)


class HistoryListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    records: List[HistoryListItem] = Field(default_factory=list)
    filter_options: HistoryFilterOptions = Field(default_factory=HistoryFilterOptions)


class BulkDeleteRequest(BaseModel):
    record_ids: List[str] = Field(default_factory=list)
    delete_media: bool = True


class BulkDeleteResponse(BaseModel):
    deleted_count: int
    deleted_ids: List[str] = Field(default_factory=list)
    media_files_removed: int = 0


class ExplorerDetectionRow(BaseModel):
    detection_id: int
    record_id: str
    media_filename: str
    media_type: str
    batch_id: Optional[str] = None
    upload_timestamp: datetime
    frame_index: int = 0
    timestamp_sec: Optional[float] = None
    track_id: Optional[int] = None
    class_id: int
    class_name: str
    category: str
    confidence: float
    bbox: BoundingBox
    measurements: PixelMeasurements
    model_name: str = ""
    original_url: str = ""
    processed_url: Optional[str] = None


class ObjectExplorerResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[ExplorerDetectionRow] = Field(default_factory=list)
    available_classes: List[str] = Field(default_factory=list)
    available_categories: List[str] = Field(default_factory=list)
    available_regions: List[str] = Field(default_factory=list)


class VideoJobStatusResponse(BaseModel):
    job_id: str
    status: str  # "queued" | "processing" | "completed" | "failed" | "cancelled"
    progress_pct: float
    processed_frames: int
    total_frames: int
    sampled_frames: int
    processing_fps: float = 0.0
    eta_seconds: Optional[float] = None
    message: str
    record_id: Optional[str] = None
    result: Optional[DetectionRecordResponse] = None
    error: Optional[str] = None


class EnhancementResponse(BaseModel):
    enhancement_id: Optional[str] = None
    original_url: str
    enhanced_url: str
    original_rel_path: str = ""
    enhanced_rel_path: str = ""
    filename: str
    preset_name: str = "Custom"
    width_px: int
    height_px: int
    before_metrics: SceneMetricsOut
    after_metrics: SceneMetricsOut
    operations_applied: List[str]
    config: Dict[str, Any] = Field(default_factory=dict)
    saved: bool = False
    created_at: Optional[datetime] = None


class EnhancementDetectionSide(BaseModel):
    total_detections: int
    avg_confidence: float
    class_counts: Dict[str, int] = Field(default_factory=dict)
    annotated_url: str
    processing_time_ms: float
    items: List[DetectionItemOut] = Field(default_factory=list)


class EnhancementCompareDetectResponse(BaseModel):
    model_name: str
    model_version: str
    device: str
    original: EnhancementDetectionSide
    enhanced: EnhancementDetectionSide
    class_count_diffs: Dict[str, Dict[str, int]] = Field(default_factory=dict)
    confidence_delta: float
    note: str = (
        "Image enhancement modifies contrast and color balance; it does not guarantee improved detection performance."
    )


class BatchFileResult(BaseModel):
    filename: str
    status: str  # "completed" | "failed"
    record_id: Optional[str] = None
    total_detections: int = 0
    avg_confidence: float = 0.0
    class_counts: Dict[str, int] = Field(default_factory=dict)
    processed_url: Optional[str] = None
    error: Optional[str] = None


class BatchDetectionResponse(BaseModel):
    batch_id: Optional[str] = None
    total_files: int
    succeeded: int
    failed: int
    total_detections: int
    aggregate_class_counts: Dict[str, int] = Field(default_factory=dict)
    results: List[BatchFileResult] = Field(default_factory=list)


class BatchQueueItemOut(BaseModel):
    id: int
    item_index: int
    filename: str
    file_size_bytes: int
    status: str  # "pending" | "processing" | "completed" | "failed" | "cancelled"
    record_id: Optional[str] = None
    duplicate_of_record: bool = False
    width_px: Optional[int] = None
    height_px: Optional[int] = None
    total_detections: int = 0
    unique_classes_count: int = 0
    avg_confidence: float = 0.0
    class_counts: Dict[str, int] = Field(default_factory=dict)
    category_counts: Dict[str, int] = Field(default_factory=dict)
    waste_detections: int = 0
    processing_time_ms: float = 0.0
    original_url: Optional[str] = None
    processed_url: Optional[str] = None
    scene_summary: str = ""
    error_message: Optional[str] = None
    items: List[DetectionItemOut] = Field(default_factory=list)


class BatchAggregateStats(BaseModel):
    total_images: int
    pending_images: int
    processing_images: int
    successful_images: int
    failed_images: int
    cancelled_images: int
    total_detections: int
    total_classes: int
    category_counts: Dict[str, int] = Field(default_factory=dict)
    class_counts: Dict[str, int] = Field(default_factory=dict)
    average_confidence: float = 0.0
    most_common_class: Optional[str] = None
    waste_detections: int = 0
    total_processing_time_ms: float = 0.0
    avg_processing_time_ms: float = 0.0


class BatchJobResponse(BaseModel):
    id: str
    name: str
    status: str  # "pending" | "processing" | "completed" | "partial_failed" | "failed" | "cancelled"
    progress_pct: float
    model_name: str
    model_version: str
    device: str
    worker_concurrency: int
    confidence_threshold: float
    iou_threshold: float
    enhanced_applied: bool
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    stats: BatchAggregateStats
    items: List[BatchQueueItemOut] = Field(default_factory=list)


class BatchHistorySummary(BaseModel):
    id: str
    name: str
    status: str
    total_files: int
    completed_count: int
    failed_count: int
    cancelled_count: int
    total_detections: int
    avg_confidence: float
    waste_detections: int
    enhanced_applied: bool
    created_at: datetime
    completed_at: Optional[datetime] = None


class ClassComparisonRow(BaseModel):
    class_name: str
    count_a: int
    count_b: int
    delta: int
    avg_conf_a: float
    avg_conf_b: float
    conf_delta: float
    area_a_px2: float
    area_b_px2: float
    coverage_a_pct: float
    coverage_b_pct: float


class AlignmentResultOut(BaseModel):
    requested: bool
    status: str  # "not_requested" | "aligned" | "skipped_unrelated" | "failed"
    matches_count: int = 0
    inliers_count: int = 0
    aligned_b_url: Optional[str] = None
    message: str


class ImageComparisonResponse(BaseModel):
    record_a: DetectionRecordResponse
    record_b: DetectionRecordResponse
    total_a: int
    total_b: int
    total_delta: int
    avg_confidence_a: float
    avg_confidence_b: float
    confidence_delta: float
    total_area_a_px2: float
    total_area_b_px2: float
    coverage_a_pct: float
    coverage_b_pct: float
    only_in_a: List[str] = Field(default_factory=list)
    only_in_b: List[str] = Field(default_factory=list)
    in_both: List[str] = Field(default_factory=list)
    class_diffs: List[ClassComparisonRow] = Field(default_factory=list)
    category_diffs: Dict[str, Dict[str, int]] = Field(default_factory=dict)
    spatial_diffs: List[Dict[str, object]] = Field(default_factory=list)
    alignment: AlignmentResultOut
    change_summary: str
    detection_changes_note: str
    observed_image_changes_note: str
    confirmed_environmental_note: str = (
        "Confirmed physical environmental changes cannot be established from detection differences alone; "
        "camera distance, angle, lighting, turbidity, and model confidence variability affect detections and pixel areas."
    )


class SpatialZoneCell(BaseModel):
    row: int
    col: int
    zone_label: str
    detection_count: int
    classes: Dict[str, int] = Field(default_factory=dict)
    categories: Dict[str, int] = Field(default_factory=dict)


class SpatialDetectionPoint(BaseModel):
    id: int
    frame_index: int
    timestamp_sec: Optional[float] = None
    track_id: Optional[int] = None
    class_name: str
    category: str
    confidence: float
    center_x_px: float
    center_y_px: float
    norm_center_x: float
    norm_center_y: float
    assigned_region: str
    area_px2: float
    frame_coverage_pct: float


class SpatialSummaryOut(BaseModel):
    most_populated_region: str
    most_waste_region: str
    most_marine_life_region: str
    observations: List[str] = Field(default_factory=list)


class SpatialAnalysisResponse(BaseModel):
    record_id: str
    media_filename: str
    media_type: str
    width_px: int
    height_px: int
    grid_size: int = 3
    total_detections: int
    filtered_detections: int
    estimated_unique_tracks: Optional[int] = None
    total_covered_area_pct: float
    mean_box_area_px2: float
    min_box_area_px2: float
    max_box_area_px2: float
    available_classes: List[str] = Field(default_factory=list)
    available_categories: List[str] = Field(default_factory=list)
    zone_grid: List[SpatialZoneCell] = Field(default_factory=list)
    depth_zone_distribution: Dict[str, int] = Field(default_factory=dict)
    spatial_summary: SpatialSummaryOut
    points: List[SpatialDetectionPoint] = Field(default_factory=list)
    tracks: List[VideoTrackOut] = Field(default_factory=list)
    original_url: str = ""
    processed_url: Optional[str] = None
    calibration_note: str
    items: List[DetectionItemOut] = Field(default_factory=list)
