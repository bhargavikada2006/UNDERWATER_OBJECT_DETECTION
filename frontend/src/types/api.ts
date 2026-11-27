export interface HeroAssetStatus {
  found: boolean;
  url: string | null;
  filename: string | null;
  expected_path: string;
  supported_filenames?: string[];
}

export interface CategoryCoverage {
  category: string;
  supported_classes: string[];
  not_supported_examples: string[];
  is_supported: boolean;
}

export interface ModelCatalogEntry {
  key: string;
  name: string;
  version: string;
  architecture: string;
  repo_id: string;
  filename: string;
  license: string;
  source_url: string;
  training_data: string;
  expected_size_mb: number;
  weights_present: boolean;
  weights_path: string;
}

export interface ModelStatusResponse {
  status: 'ready' | 'unavailable' | 'error';
  loaded: boolean;
  active_model_key: string;
  model_name: string;
  model_version: string;
  architecture: string;
  license: string;
  source_url: string;
  device: string;
  preferred_device?: string;
  cuda_available: boolean;
  weights_path: string;
  weights_exists: boolean;
  last_inference_ms?: number | null;
  avg_inference_ms?: number | null;
  total_inferences?: number;
  supported_classes: string[];
  recognized_valuable_classes?: string[];
  recognized_waste_classes?: string[];
  class_id_map: Record<number, string>;
  taxonomy_coverage: CategoryCoverage[];
  unavailable_reason?: string | null;
  setup_instructions: string[];
  catalog: ModelCatalogEntry[];
}

export interface BoundingBox {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export interface PixelMeasurements {
  width_px: number;
  height_px: number;
  area_px2: number;
  frame_coverage_pct: number;
  center_x_px: number;
  center_y_px: number;
  aspect_ratio: number;
  relative_position: string;
  physical_size_status: string;
  calibration_note: string;
}

export interface DetectionItemOut {
  id?: number;
  frame_index: number;
  timestamp_sec?: number | null;
  track_id?: number | null;
  class_id: number;
  class_name: string;
  category: string;
  confidence: number;
  bbox: BoundingBox;
  measurements: PixelMeasurements;
}

export interface SceneMetricsOut {
  width_px: number;
  height_px: number;
  brightness_mean: number;
  contrast_rms: number;
  sharpness_laplacian: number;
  blur_score?: number;
  blue_green_dominance: number;
  red_channel_attenuation: number;
  visibility_index: number;
  water_color_cast: string;
  color_stats?: { mean_r?: number; mean_g?: number; mean_b?: number };
  quality_warnings?: string[];
  histogram_rgb: {
    r: number[];
    g: number[];
    b: number[];
  };
}

export interface VideoTrackOut {
  track_id: number;
  class_id: number;
  class_name: string;
  category: string;
  first_seen_frame: number;
  last_seen_frame: number;
  first_seen_sec: number;
  last_seen_sec: number;
  duration_sec: number;
  frame_appearances: number;
  min_confidence: number;
  max_confidence: number;
  avg_confidence: number;
  movement_direction: string;
  trajectory_points: Array<{ frame?: number; t?: number; x: number; y: number }>;
}

export interface VideoTimelinePoint {
  frame_index: number;
  timestamp_sec: number;
  detections: number;
  classes: Record<string, number>;
}

export interface VideoAnalyticsSummary {
  total_frame_detections: number;
  estimated_unique_tracks: number;
  per_class_detections: Record<string, number>;
  per_class_estimated_tracks: Record<string, number>;
  frames_with_class: Record<string, number>;
  avg_track_duration_sec: number;
  max_track_duration_sec: number;
  confidence_distribution: Record<string, number>;
  detection_timeline: VideoTimelinePoint[];
  tracking_note: string;
}

export interface SceneObjectDetail {
  class_name: string;
  category: string;
  count: number;
  min_confidence: number;
  avg_confidence: number;
  max_confidence: number;
  position_distribution: Record<string, number>;
  dominant_position: string;
  avg_area_px2: number;
  avg_coverage_pct: number;
  estimated_tracks?: number | null;
  time_intervals: string[];
  movement_directions: string[];
}

export interface ConfidenceOverview {
  mean_confidence: number;
  min_confidence: number;
  max_confidence: number;
  high_conf_count: number;
  medium_conf_count: number;
  low_conf_count: number;
  uncertainty_assessment: string;
}

export interface UncertaintySeparation {
  model_detections: string;
  visual_observations: string;
  estimates: string;
  unsupported_interpretations: string[];
}

export interface SceneUnderstandingOut {
  overall_description: string;
  object_details: SceneObjectDetail[];
  categories_summary: Record<string, number>;
  spatial_observations: string[];
  confidence_overview: ConfidenceOverview;
  environmental_observations: string[];
  video_observations: string[];
  uncertainty: UncertaintySeparation;
}

export interface DetectionRecordResponse {
  id: string;
  media_filename: string;
  media_type: 'image' | 'video';
  file_hash?: string | null;
  file_size_bytes: number;
  upload_timestamp: string;
  model_name: string;
  model_version: string;
  confidence_threshold: number;
  iou_threshold: number;
  width_px?: number | null;
  height_px?: number | null;
  video_fps?: number | null;
  video_duration_sec?: number | null;
  video_total_frames?: number | null;
  video_sampled_frames?: number | null;
  video_frame_stride?: number | null;
  total_detections: number;
  unique_classes_count: number;
  avg_confidence: number;
  class_counts: Record<string, number>;
  category_counts: Record<string, number>;
  scene_metrics?: SceneMetricsOut | null;
  scene_summary: string;
  scene_understanding?: SceneUnderstandingOut | null;
  device: string;
  processing_time_ms: number;
  original_url: string;
  processed_url?: string | null;
  enhanced_applied: boolean;
  batch_id?: string | null;
  duplicate_of_existing: boolean;
  items: DetectionItemOut[];
  tracks: VideoTrackOut[];
  video_analytics?: VideoAnalyticsSummary | null;
}

export interface HistoryListItem {
  id: string;
  media_filename: string;
  media_type: 'image' | 'video';
  upload_timestamp: string;
  model_name: string;
  model_version: string;
  width_px?: number | null;
  height_px?: number | null;
  video_duration_sec?: number | null;
  total_detections: number;
  unique_classes_count: number;
  avg_confidence: number;
  class_counts: Record<string, number>;
  category_counts: Record<string, number>;
  processing_time_ms: number;
  original_url: string;
  processed_url?: string | null;
  enhanced_applied: boolean;
  batch_id?: string | null;
  status?: string;
}

export interface HistoryFilterOptions {
  available_classes: string[];
  available_categories: string[];
  available_batches: Array<{ id: string; name: string }>;
}

export interface HistoryListResponse {
  total: number;
  limit: number;
  offset: number;
  records: HistoryListItem[];
  filter_options?: HistoryFilterOptions;
}

export interface BulkDeleteResponse {
  deleted_count: number;
  deleted_ids: string[];
  media_files_removed: number;
}

export interface ExplorerDetectionRow {
  detection_id: number;
  record_id: string;
  media_filename: string;
  media_type: 'image' | 'video';
  batch_id?: string | null;
  upload_timestamp: string;
  frame_index: number;
  timestamp_sec?: number | null;
  track_id?: number | null;
  class_id: number;
  class_name: string;
  category: string;
  confidence: number;
  bbox: BoundingBox;
  measurements: PixelMeasurements;
  model_name: string;
  original_url: string;
  processed_url?: string | null;
}

export interface ObjectExplorerResponse {
  total: number;
  limit: number;
  offset: number;
  items: ExplorerDetectionRow[];
  available_classes: string[];
  available_categories: string[];
  available_regions: string[];
}

export interface VideoJobStatusResponse {
  job_id: string;
  status: 'queued' | 'processing' | 'completed' | 'failed' | 'cancelled';
  progress_pct: number;
  processed_frames: number;
  total_frames: number;
  sampled_frames: number;
  processing_fps: number;
  eta_seconds?: number | null;
  message: string;
  record_id?: string | null;
  result?: DetectionRecordResponse | null;
  error?: string | null;
}

export interface EnhancementResponse {
  enhancement_id?: string | null;
  original_url: string;
  enhanced_url: string;
  original_rel_path: string;
  enhanced_rel_path: string;
  filename: string;
  preset_name: string;
  width_px: number;
  height_px: number;
  before_metrics: SceneMetricsOut;
  after_metrics: SceneMetricsOut;
  operations_applied: string[];
  config: Record<string, unknown>;
  saved: boolean;
  created_at?: string | null;
}

export interface EnhancementDetectionSide {
  total_detections: number;
  avg_confidence: number;
  class_counts: Record<string, number>;
  annotated_url: string;
  processing_time_ms: number;
  items: DetectionItemOut[];
}

export interface EnhancementCompareDetectResponse {
  model_name: string;
  model_version: string;
  device: string;
  original: EnhancementDetectionSide;
  enhanced: EnhancementDetectionSide;
  class_count_diffs: Record<string, { original: number; enhanced: number; delta: number }>;
  confidence_delta: number;
  note: string;
}

export interface BatchFileResult {
  filename: string;
  status: 'completed' | 'failed';
  record_id?: string | null;
  total_detections: number;
  avg_confidence: number;
  class_counts: Record<string, number>;
  processed_url?: string | null;
  error?: string | null;
}

export interface BatchDetectionResponse {
  batch_id?: string | null;
  total_files: number;
  succeeded: number;
  failed: number;
  total_detections: number;
  aggregate_class_counts: Record<string, number>;
  results: BatchFileResult[];
}

export interface BatchQueueItemOut {
  id: number;
  item_index: number;
  filename: string;
  file_size_bytes: number;
  status: 'pending' | 'processing' | 'completed' | 'failed' | 'cancelled';
  record_id?: string | null;
  duplicate_of_record: boolean;
  width_px?: number | null;
  height_px?: number | null;
  total_detections: number;
  unique_classes_count: number;
  avg_confidence: number;
  class_counts: Record<string, number>;
  category_counts: Record<string, number>;
  waste_detections: number;
  processing_time_ms: number;
  original_url?: string | null;
  processed_url?: string | null;
  scene_summary: string;
  error_message?: string | null;
  items: DetectionItemOut[];
}

export interface BatchAggregateStats {
  total_images: number;
  pending_images: number;
  processing_images: number;
  successful_images: number;
  failed_images: number;
  cancelled_images: number;
  total_detections: number;
  total_classes: number;
  category_counts: Record<string, number>;
  class_counts: Record<string, number>;
  average_confidence: number;
  most_common_class?: string | null;
  waste_detections: number;
  total_processing_time_ms: number;
  avg_processing_time_ms: number;
}

export interface BatchJobResponse {
  id: string;
  name: string;
  status: 'pending' | 'processing' | 'completed' | 'partial_failed' | 'failed' | 'cancelled';
  progress_pct: number;
  model_name: string;
  model_version: string;
  device: string;
  worker_concurrency: number;
  confidence_threshold: number;
  iou_threshold: number;
  enhanced_applied: boolean;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  stats: BatchAggregateStats;
  items: BatchQueueItemOut[];
}

export interface BatchHistorySummary {
  id: string;
  name: string;
  status: string;
  total_files: number;
  completed_count: number;
  failed_count: number;
  cancelled_count: number;
  total_detections: number;
  avg_confidence: number;
  waste_detections: number;
  enhanced_applied: boolean;
  created_at: string;
  completed_at?: string | null;
}

export interface ClassComparisonRow {
  class_name: string;
  count_a: number;
  count_b: number;
  delta: number;
  avg_conf_a: number;
  avg_conf_b: number;
  conf_delta: number;
  area_a_px2: number;
  area_b_px2: number;
  coverage_a_pct: number;
  coverage_b_pct: number;
}

export interface AlignmentResultOut {
  requested: boolean;
  status: 'not_requested' | 'aligned' | 'skipped_unrelated' | 'failed';
  matches_count: number;
  inliers_count: number;
  aligned_b_url?: string | null;
  message: string;
}

export interface ImageComparisonResponse {
  record_a: DetectionRecordResponse;
  record_b: DetectionRecordResponse;
  total_a: number;
  total_b: number;
  total_delta: number;
  avg_confidence_a: number;
  avg_confidence_b: number;
  confidence_delta: number;
  total_area_a_px2: number;
  total_area_b_px2: number;
  coverage_a_pct: number;
  coverage_b_pct: number;
  only_in_a: string[];
  only_in_b: string[];
  in_both: string[];
  class_diffs: ClassComparisonRow[];
  category_diffs: Record<string, { count_a: number; count_b: number; delta: number }>;
  spatial_diffs: Array<{ zone: string; count_a: number; count_b: number; delta: number }>;
  alignment: AlignmentResultOut;
  change_summary: string;
  detection_changes_note: string;
  observed_image_changes_note: string;
  confirmed_environmental_note: string;
}

export interface SpatialZoneCell {
  row: number;
  col: number;
  zone_label: string;
  detection_count: number;
  classes: Record<string, number>;
  categories: Record<string, number>;
}

export interface SpatialDetectionPoint {
  id: number;
  frame_index: number;
  timestamp_sec?: number | null;
  track_id?: number | null;
  class_name: string;
  category: string;
  confidence: number;
  center_x_px: number;
  center_y_px: number;
  norm_center_x: number;
  norm_center_y: number;
  assigned_region: string;
  area_px2: number;
  frame_coverage_pct: number;
}

export interface SpatialSummaryOut {
  most_populated_region: string;
  most_waste_region: string;
  most_marine_life_region: string;
  observations: string[];
}

export interface SpatialAnalysisResponse {
  record_id: string;
  media_filename: string;
  media_type: 'image' | 'video';
  width_px: number;
  height_px: number;
  grid_size: number;
  total_detections: number;
  filtered_detections: number;
  estimated_unique_tracks?: number | null;
  total_covered_area_pct: number;
  mean_box_area_px2: number;
  min_box_area_px2: number;
  max_box_area_px2: number;
  available_classes: string[];
  available_categories: string[];
  zone_grid: SpatialZoneCell[];
  depth_zone_distribution: Record<string, number>;
  spatial_summary: SpatialSummaryOut;
  points: SpatialDetectionPoint[];
  tracks: VideoTrackOut[];
  original_url: string;
  processed_url?: string | null;
  calibration_note: string;
  items: DetectionItemOut[];
}

export interface ClassCountPoint {
  name: string;
  category: string;
  count: number;
  avg_confidence: number;
}

export interface CategoryCountPoint {
  category: string;
  count: number;
}

export interface TrendPoint {
  date: string;
  detections: number;
  records: number;
  waste_detections: number;
}

export interface ConfidenceBucket {
  bucket: string;
  count: number;
}

export interface RecentActivityItem {
  id: string;
  media_filename: string;
  media_type: 'image' | 'video';
  upload_timestamp: string;
  total_detections: number;
  avg_confidence: number;
  top_classes: string[];
  processed_url?: string | null;
  model_name?: string;
  status?: string;
  batch_id?: string | null;
  enhanced_applied?: boolean;
  waste_detections?: number;
}

export interface GlobalSpatialZone {
  zone_label: string;
  detection_count: number;
  waste_count: number;
  marine_life_count: number;
}

export interface MediaComparisonPoint {
  media_type: string;
  sessions: number;
  detections: number;
  avg_confidence: number;
  avg_detections_per_session: number;
}

export interface VideoTrackingStatsOut {
  total_tracks: number;
  tracked_videos: number;
  avg_track_duration_sec: number;
  max_track_duration_sec: number;
  tracks_by_class: ClassCountPoint[];
  movement_breakdown: Record<string, number>;
}

export interface AnalyticsFilterOptions {
  available_classes: string[];
  available_categories: string[];
  available_batches: Array<{ id: string; name: string }>;
  available_sessions: Array<{ id: string; media_filename: string; media_type: string }>;
}

export interface AnalyticsResponse {
  total_records: number;
  images_processed: number;
  videos_processed: number;
  total_detections: number;
  unique_classes_detected: number;
  unique_categories_detected: number;
  avg_confidence: number;
  avg_processing_time_ms: number;
  total_waste_detections: number;
  estimated_tracked_objects: number;
  tracked_videos_count: number;
  trend_status_message: string;
  recent_activity_total: number;
  applied_filters: Record<string, unknown>;
  class_distribution: ClassCountPoint[];
  category_distribution: CategoryCountPoint[];
  waste_distribution: ClassCountPoint[];
  detection_trends: TrendPoint[];
  confidence_distribution: ConfidenceBucket[];
  media_type_comparison: MediaComparisonPoint[];
  video_tracking_stats?: VideoTrackingStatsOut | null;
  global_spatial_zones: GlobalSpatialZone[];
  recent_activity: RecentActivityItem[];
  filter_options?: AnalyticsFilterOptions;
}

export interface ExperimentalWasteIndicator {
  score: number;
  label: string;
  formula: string;
  inputs: Record<string, number>;
  disclaimer: string;
}

export interface PollutionSummaryResponse {
  total_records_analyzed: number;
  polluted_records_count: number;
  clean_records_count: number;
  total_detections: number;
  total_waste_detections: number;
  waste_share_pct: number;
  avg_waste_confidence: number;
  avg_waste_coverage_pct: number;
  supported_waste_classes: string[];
  unsupported_waste_examples: string[];
  waste_class_counts: Record<string, number>;
  waste_spatial_zones: GlobalSpatialZone[];
  experimental_indicator?: ExperimentalWasteIndicator | null;
  polluted_records: RecentActivityItem[];
  all_records: RecentActivityItem[];
  trend: TrendPoint[];
}

export interface WasteRecordDetailResponse {
  record_id: string;
  media_filename: string;
  media_type: 'image' | 'video';
  width_px: number;
  height_px: number;
  total_detections: number;
  total_waste_detections: number;
  waste_share_pct: number;
  avg_waste_confidence: number;
  total_waste_area_px2: number;
  waste_coverage_pct: number;
  estimated_tracked_waste_objects?: number | null;
  waste_class_counts: Record<string, number>;
  waste_summary: string;
  supported_waste_classes: string[];
  spatial_zones: SpatialZoneCell[];
  video_waste_timeline: VideoTimelinePoint[];
  waste_tracks: VideoTrackOut[];
  experimental_indicator: ExperimentalWasteIndicator;
  original_url: string;
  processed_url?: string | null;
  heatmap_url: string;
  items: DetectionItemOut[];
}

export interface SettingsResponse {
  active_model_key: string;
  custom_weights_path: string;
  preferred_device: 'auto' | 'cpu' | 'cuda:0' | string;
  confidence_threshold: number;
  iou_threshold: number;
  conf_high_threshold: number;
  conf_medium_threshold: number;
  max_upload_mb: number;
  max_video_upload_mb: number;
  video_frame_stride: number;
  auto_enhance_default: boolean;
  default_category_filters: string[];
  ui_theme: 'abyss' | 'deep-teal' | 'slate' | string;
  animations_enabled: boolean;
  reduced_motion: boolean;
  default_export_format: 'pdf' | 'csv' | 'json' | 'zip' | string;
  updated_at?: string | null;
}

export interface ReportSummaryResponse {
  generated_at: string;
  scope: string;
  total_records: number;
  images_count: number;
  videos_count: number;
  total_detections: number;
  avg_confidence: number;
  waste_detections: number;
  class_counts: Record<string, number>;
  category_counts: Record<string, number>;
  models_used: string[];
  records_included: string[];
  limitations_note: string;
}

export type ReportTypeId = 'single_image' | 'video' | 'batch' | 'comparison' | 'waste' | 'analytics';

export interface CreateReportPayload {
  report_type: ReportTypeId;
  record_id?: string;
  batch_id?: string;
  record_a_id?: string;
  record_b_id?: string;
  custom_title?: string;
}

export interface ReportExportLink {
  label: string;
  url: string;
  kind: string;
}

export interface GeneratedReportOut {
  id: string;
  report_type: ReportTypeId;
  title: string;
  scope_label: string;
  record_id?: string | null;
  batch_id?: string | null;
  record_a_id?: string | null;
  record_b_id?: string | null;
  total_detections: number;
  waste_detections: number;
  avg_confidence: number;
  pdf_url?: string | null;
  zip_url: string;
  snapshot: {
    kpis?: Record<string, string>;
    class_counts?: Record<string, number>;
    category_counts?: Record<string, number>;
    summary?: string;
    limitations?: string;
    original_url?: string | null;
    processed_url?: string | null;
    heatmap_url?: string | null;
    media_type?: string;
    model_name?: string;
    processing_time_ms?: number;
  };
  created_at: string;
  available_exports: ReportExportLink[];
}

export type AquaSafeRiskLevel = 'red' | 'green' | 'yellow';

export type AquaSafeCategoryKey =
  | 'marine_creatures'
  | 'plastic_debris'
  | 'microplastics'
  | 'oil_spills'
  | 'chemical_pollution'
  | 'sewage_wastewater'
  | 'ghost_nets'
  | 'harmful_algal_blooms'
  | 'other_hazards';

export interface AquaSafeRecordOut {
  id: string;
  source_record_id: string;
  hazard_name: string;
  category: AquaSafeCategoryKey;
  category_label: string;
  risk_level: AquaSafeRiskLevel;
  risk_label: string;
  risk_score?: number | null;
  risk_assessment_status: string;
  location_name: string;
  region_label?: string | null;
  latitude: number;
  longitude: number;
  scientific_name?: string | null;
  common_name?: string | null;
  pollution_type?: string | null;
  observation_value?: string | null;
  measurement_unit?: string | null;
  recorded_date?: string | null;
  date_range?: string | null;
  status_type: string;
  source_org: string;
  dataset_name: string;
  source_url?: string | null;
  data_quality?: string | null;
  coordinate_uncertainty_m?: number | null;
  depth_m?: number | null;
  safety_precautions: string;
  last_updated?: string | null;
  retrieved_at: string;
}

export interface AquaSafeZoneOut {
  zone_id: string;
  label: string;
  risk_level: AquaSafeRiskLevel;
  risk_label: string;
  center_lat: number;
  center_lon: number;
  radius_m: number;
  record_count: number;
  categories: string[];
  time_period: string;
  evidence_summary: string;
  monitoring_coverage: string;
}

export interface AquaSafeSourceStatusOut {
  id: string;
  organization: string;
  dataset_name: string;
  source_url: string;
  data_type: string;
  status: 'connected' | 'partial' | 'unavailable' | 'portal_only';
  status_detail: string;
  retrieved_at?: string | null;
  dataset_updated_at?: string | null;
  geographic_coverage: string;
  record_count: number;
  limitations: string;
  license_attribution: string;
}

export interface AquaSafeSummaryOut {
  verified_hazard_records: number;
  pollution_hotspots: number;
  marine_creature_records: number;
  oil_spill_records: number;
  lower_documented_risk_areas: number;
  unknown_insufficient_data_areas: number;
  category_counts: Record<string, number>;
}

export interface AquaSafeResponse {
  region: string;
  region_label: string;
  center_lat: number;
  center_lon: number;
  zoom: number;
  retrieved_at: string;
  from_cache: boolean;
  summary: AquaSafeSummaryOut;
  records: AquaSafeRecordOut[];
  zones: AquaSafeZoneOut[];
  sources: AquaSafeSourceStatusOut[];
  methodology: string;
  disclaimer: string;
  warnings: string[];
}

export interface GeocodeResultOut {
  display_name: string;
  latitude: number;
  longitude: number;
  boundingbox?: number[] | null;
  place_type?: string | null;
}

export interface LostObjectCatalogEntry {
  key: string;
  label: string;
  aliases: string[];
  supported_by_active_model: boolean;
  matched_model_class?: string | null;
  requires_reference_or_custom: boolean;
  support_note: string;
}

export interface LostObjectCapabilitiesResponse {
  active_model_name: string;
  active_model_version: string;
  model_loaded: boolean;
  device: string;
  supported_model_classes: string[];
  supports_reference_image_matching: boolean;
  supports_open_vocabulary: boolean;
  open_vocabulary_note: string;
  allowed_video_extensions: string[];
  allowed_image_extensions?: string[];
  max_video_upload_mb: number;
  max_video_frames: number;
  predefined_targets: LostObjectCatalogEntry[];
}

export interface LostObjectTrackSummaryOut {
  track_id: number;
  detected_label: string;
  first_seen_frame: number;
  last_seen_frame: number;
  first_seen_sec: number;
  last_seen_sec: number;
  first_seen_formatted: string;
  last_seen_formatted: string;
  duration_sec: number;
  frame_appearances: number;
  min_confidence: number;
  max_confidence: number;
  avg_confidence: number;
  movement_direction: string;
}

export interface LostObjectDetectionOut {
  id: number;
  frame_index: number;
  timestamp_sec: number;
  timestamp_formatted: string;
  track_id?: number | null;
  detected_label: string;
  confidence: number;
  similarity_score?: number | null;
  sharpness_score: number;
  ranking_score: number;
  quality_label: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  area_px2: number;
  frame_coverage_pct: number;
  evidence_url?: string | null;
  original_frame_url?: string | null;
  crop_url?: string | null;
}

export interface LostObjectTimelineEventOut {
  detection_id: number;
  frame_index: number;
  timestamp_sec: number;
  timestamp_formatted: string;
  confidence: number;
  track_id?: number | null;
  quality_label: string;
}

export interface LostObjectResultResponse {
  analysis_id: string;
  video_filename: string;
  video_size_bytes: number;
  video_duration_sec: number;
  video_fps: number;
  width_px: number;
  height_px: number;
  target_name: string;
  target_category: string;
  target_description?: string | null;
  detection_mode: string;
  model_name: string;
  model_version: string;
  enhance_applied: boolean;
  frame_stride: number;
  confidence_threshold: number;
  video_url?: string | null;
  reference_image_url?: string | null;
  status: string;
  current_stage: string;
  progress_pct: number;
  frames_analyzed: number;
  total_frames: number;
  detection_count: number;
  unique_tracks: number;
  highest_confidence: number;
  processing_time_ms: number;
  best_detection?: LostObjectDetectionOut | null;
  detections: LostObjectDetectionOut[];
  timeline_events: LostObjectTimelineEventOut[];
  tracks: LostObjectTrackSummaryOut[];
  notes: string[];
  error_message?: string | null;
  created_at: string;
}

export interface LostObjectJobStatusResponse {
  analysis_id: string;
  status: string;
  current_stage: string;
  progress_pct: number;
  frames_analyzed: number;
  total_frames: number;
  eta_seconds?: number | null;
  detection_count: number;
  error_message?: string | null;
  result?: LostObjectResultResponse | null;
}

export interface LostObjectHistoryItem {
  analysis_id: string;
  video_filename: string;
  target_name: string;
  detection_mode: string;
  status: string;
  video_duration_sec: number;
  frames_analyzed: number;
  detection_count: number;
  unique_tracks: number;
  highest_confidence: number;
  created_at: string;
  best_evidence_url?: string | null;
}

export interface UserProfile {
  id: string;
  full_name: string;
  email: string;
  role: string;
  created_at: string;
  last_login_at?: string | null;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}
