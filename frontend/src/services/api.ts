import type {
  AnalyticsResponse,
  AquaSafeResponse,
  BatchDetectionResponse,
  BatchHistorySummary,
  BatchJobResponse,
  BulkDeleteResponse,
  CreateReportPayload,
  DetectionRecordResponse,
  EnhancementCompareDetectResponse,
  EnhancementResponse,
  GeneratedReportOut,
  GeocodeResultOut,
  HeroAssetStatus,
  HistoryListResponse,
  ImageComparisonResponse,
  LostObjectCapabilitiesResponse,
  LostObjectHistoryItem,
  LostObjectJobStatusResponse,
  LostObjectResultResponse,
  ModelStatusResponse,
  ObjectExplorerResponse,
  PollutionSummaryResponse,
  ReportSummaryResponse,
  SceneMetricsOut,
  SettingsResponse,
  SpatialAnalysisResponse,
  UserProfile,
  AuthTokenResponse,
  VideoJobStatusResponse,
  WasteRecordDetailResponse,
} from '../types/api';

const API_BASE = '/api';

export function resolveMediaUrl(path?: string | null): string {
  if (!path) return '';
  if (path.startsWith('http://') || path.startsWith('https://')) return path;
  return path.startsWith('/') ? path : `/${path}`;
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, init);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) detail = String(errBody.detail);
    } catch {
      // ignore non-json body
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () => requestJson<{ status: string; model_status: string; model_loaded: boolean; device: string }>('/health'),
  getHeroAssetStatus: () => requestJson<HeroAssetStatus>('/assets/hero'),
  getModelStatus: () => requestJson<ModelStatusResponse>('/model'),
  downloadModelWeights: (model_key?: string) =>
    requestJson<ModelStatusResponse>('/model/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(model_key ? { model_key } : {}),
    }),
  loadModel: (payload: { model_key?: string; custom_weights_path?: string; preferred_device?: string }) =>
    requestJson<ModelStatusResponse>('/model/load', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  reloadModel: () =>
    requestJson<ModelStatusResponse>('/model/reload', {
      method: 'POST',
    }),

  checkModelHealth: () =>
    requestJson<{
      healthy: boolean;
      status: string;
      device: string;
      latency_ms: number;
      model_name?: string;
      model_version?: string;
      error?: string | null;
    }>('/model/health-check', {
      method: 'POST',
    }),

  detectImage: (formData: FormData) =>
    requestJson<DetectionRecordResponse>('/detect/image', {
      method: 'POST',
      body: formData,
    }),

  detectVideo: (formData: FormData) =>
    requestJson<VideoJobStatusResponse>('/detect/video', {
      method: 'POST',
      body: formData,
    }),

  getVideoJobStatus: (jobId: string) => requestJson<VideoJobStatusResponse>(`/detect/video/${jobId}`),

  cancelVideoJob: (jobId: string) =>
    requestJson<VideoJobStatusResponse>(`/detect/video/${jobId}/cancel`, {
      method: 'POST',
    }),

  detectBatch: (formData: FormData) =>
    requestJson<BatchDetectionResponse>('/detect/batch', {
      method: 'POST',
      body: formData,
    }),

  createBatch: (formData: FormData) =>
    requestJson<BatchJobResponse>('/batches', {
      method: 'POST',
      body: formData,
    }),

  listBatches: (limit = 30) => requestJson<BatchHistorySummary[]>(`/batches?limit=${limit}`),

  getBatch: (batchId: string) => requestJson<BatchJobResponse>(`/batches/${encodeURIComponent(batchId)}`),

  cancelBatch: (batchId: string) =>
    requestJson<BatchJobResponse>(`/batches/${encodeURIComponent(batchId)}/cancel`, {
      method: 'POST',
    }),

  retryBatch: (batchId: string) =>
    requestJson<BatchJobResponse>(`/batches/${encodeURIComponent(batchId)}/retry`, {
      method: 'POST',
    }),

  deleteBatch: (batchId: string) =>
    requestJson<{ deleted: boolean; batch_id: string }>(`/batches/${encodeURIComponent(batchId)}`, {
      method: 'DELETE',
    }),

  batchExportCsvUrl: (batchId: string) => `${API_BASE}/batches/${encodeURIComponent(batchId)}/export/csv`,

  batchExportZipUrl: (batchId: string) => `${API_BASE}/batches/${encodeURIComponent(batchId)}/export/zip`,

  enhanceImage: (formData: FormData) =>
    requestJson<EnhancementResponse>('/enhance', {
      method: 'POST',
      body: formData,
    }),

  compareEnhanceDetections: (formData: FormData) =>
    requestJson<EnhancementCompareDetectResponse>('/enhance/compare-detect', {
      method: 'POST',
      body: formData,
    }),

  compareImages: (formData: FormData) =>
    requestJson<ImageComparisonResponse>('/compare/analyze', {
      method: 'POST',
      body: formData,
    }),

  compareStoredRecords: (recordAId: string, recordBId: string, attemptAlignment = false) =>
    requestJson<ImageComparisonResponse>(
      `/compare/records?record_a_id=${encodeURIComponent(recordAId)}&record_b_id=${encodeURIComponent(recordBId)}&attempt_alignment=${attemptAlignment}`,
    ),

  compareExportCsvUrl: (recordAId: string, recordBId: string) =>
    `${API_BASE}/compare/export/csv?record_a_id=${encodeURIComponent(recordAId)}&record_b_id=${encodeURIComponent(recordBId)}`,

  compareExportReportUrl: (recordAId: string, recordBId: string) =>
    `${API_BASE}/compare/export/report?record_a_id=${encodeURIComponent(recordAId)}&record_b_id=${encodeURIComponent(recordBId)}`,

  analyzeSceneOnly: (formData: FormData) =>
    requestJson<SceneMetricsOut>('/scene/analyze', {
      method: 'POST',
      body: formData,
    }),

  getHistory: (params?: {
    media_type?: string;
    session_scope?: 'all' | 'standalone' | 'batch';
    batch_id?: string;
    class_name?: string;
    category?: string;
    search?: string;
    start_date?: string;
    end_date?: string;
    min_confidence?: number;
    max_confidence?: number;
    min_detections?: number;
    max_detections?: number;
    status?: 'all' | 'completed' | 'enhanced';
    sort_by?: 'date' | 'filename' | 'detections' | 'confidence' | 'processing_time';
    sort_order?: 'asc' | 'desc';
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.media_type) qs.set('media_type', params.media_type);
    if (params?.session_scope && params.session_scope !== 'all') qs.set('session_scope', params.session_scope);
    if (params?.batch_id) qs.set('batch_id', params.batch_id);
    if (params?.class_name) qs.set('class_name', params.class_name);
    if (params?.category) qs.set('category', params.category);
    if (params?.search) qs.set('search', params.search);
    if (params?.start_date) qs.set('start_date', params.start_date);
    if (params?.end_date) qs.set('end_date', params.end_date);
    if (params?.min_confidence !== undefined && params.min_confidence > 0) {
      qs.set('min_confidence', String(params.min_confidence));
    }
    if (params?.max_confidence !== undefined && params.max_confidence < 1) {
      qs.set('max_confidence', String(params.max_confidence));
    }
    if (params?.min_detections !== undefined) qs.set('min_detections', String(params.min_detections));
    if (params?.max_detections !== undefined) qs.set('max_detections', String(params.max_detections));
    if (params?.status && params.status !== 'all') qs.set('status', params.status);
    if (params?.sort_by) qs.set('sort_by', params.sort_by);
    if (params?.sort_order) qs.set('sort_order', params.sort_order);
    if (params?.limit !== undefined) qs.set('limit', String(params.limit));
    if (params?.offset !== undefined) qs.set('offset', String(params.offset));
    const query = qs.toString();
    return requestJson<HistoryListResponse>(`/history${query ? `?${query}` : ''}`);
  },

  getRecord: (id: string) => requestJson<DetectionRecordResponse>(`/history/${id}`),

  deleteRecord: (id: string, deleteMedia = true) =>
    requestJson<{ deleted: boolean; record_id: string; media_files_removed: number }>(
      `/history/${id}?delete_media=${deleteMedia}`,
      {
        method: 'DELETE',
      },
    ),

  bulkDeleteHistory: (recordIds: string[], deleteMedia = true) =>
    requestJson<BulkDeleteResponse>('/history/bulk-delete', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ record_ids: recordIds, delete_media: deleteMedia }),
    }),

  cleanupOrphanedMedia: () =>
    requestJson<{ orphaned_files_removed: number }>('/history/maintenance/cleanup-temp', {
      method: 'POST',
    }),

  getExplorerDetections: (params?: {
    search?: string;
    category?: string;
    class_name?: string;
    min_confidence?: number;
    max_confidence?: number;
    size_bucket?: '' | 'small' | 'medium' | 'large';
    region?: string;
    media_type?: '' | 'image' | 'video';
    min_timestamp_sec?: number;
    max_timestamp_sec?: number;
    track_id?: number;
    tracked_only?: boolean;
    sort_by?: 'id' | 'confidence' | 'object_name' | 'area' | 'width' | 'height' | 'position' | 'timestamp';
    sort_order?: 'asc' | 'desc';
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.search) qs.set('search', params.search);
    if (params?.category) qs.set('category', params.category);
    if (params?.class_name) qs.set('class_name', params.class_name);
    if (params?.min_confidence !== undefined && params.min_confidence > 0) qs.set('min_confidence', String(params.min_confidence));
    if (params?.max_confidence !== undefined && params.max_confidence < 1) qs.set('max_confidence', String(params.max_confidence));
    if (params?.size_bucket) qs.set('size_bucket', params.size_bucket);
    if (params?.region) qs.set('region', params.region);
    if (params?.media_type) qs.set('media_type', params.media_type);
    if (params?.min_timestamp_sec !== undefined) qs.set('min_timestamp_sec', String(params.min_timestamp_sec));
    if (params?.max_timestamp_sec !== undefined) qs.set('max_timestamp_sec', String(params.max_timestamp_sec));
    if (params?.track_id !== undefined) qs.set('track_id', String(params.track_id));
    if (params?.tracked_only) qs.set('tracked_only', 'true');
    if (params?.sort_by) qs.set('sort_by', params.sort_by);
    if (params?.sort_order) qs.set('sort_order', params.sort_order);
    if (params?.limit !== undefined) qs.set('limit', String(params.limit));
    if (params?.offset !== undefined) qs.set('offset', String(params.offset));
    const q = qs.toString();
    return requestJson<ObjectExplorerResponse>(`/explorer/detections${q ? `?${q}` : ''}`);
  },

  explorerExportCsvUrl: (params?: {
    search?: string;
    category?: string;
    class_name?: string;
    min_confidence?: number;
    max_confidence?: number;
    size_bucket?: '' | 'small' | 'medium' | 'large';
    region?: string;
    media_type?: '' | 'image' | 'video';
    min_timestamp_sec?: number;
    max_timestamp_sec?: number;
    track_id?: number;
    tracked_only?: boolean;
    sort_by?: 'id' | 'confidence' | 'object_name' | 'area' | 'width' | 'height' | 'position' | 'timestamp';
    sort_order?: 'asc' | 'desc';
  }) => {
    const qs = new URLSearchParams();
    if (params?.search) qs.set('search', params.search);
    if (params?.category) qs.set('category', params.category);
    if (params?.class_name) qs.set('class_name', params.class_name);
    if (params?.min_confidence !== undefined && params.min_confidence > 0) qs.set('min_confidence', String(params.min_confidence));
    if (params?.max_confidence !== undefined && params.max_confidence < 1) qs.set('max_confidence', String(params.max_confidence));
    if (params?.size_bucket) qs.set('size_bucket', params.size_bucket);
    if (params?.region) qs.set('region', params.region);
    if (params?.media_type) qs.set('media_type', params.media_type);
    if (params?.min_timestamp_sec !== undefined) qs.set('min_timestamp_sec', String(params.min_timestamp_sec));
    if (params?.max_timestamp_sec !== undefined) qs.set('max_timestamp_sec', String(params.max_timestamp_sec));
    if (params?.track_id !== undefined) qs.set('track_id', String(params.track_id));
    if (params?.tracked_only) qs.set('tracked_only', 'true');
    if (params?.sort_by) qs.set('sort_by', params.sort_by);
    if (params?.sort_order) qs.set('sort_order', params.sort_order);
    const q = qs.toString();
    return `${API_BASE}/explorer/export/csv${q ? `?${q}` : ''}`;
  },

  getAnalytics: (params?: {
    start_date?: string;
    end_date?: string;
    media_type?: string;
    class_name?: string;
    category?: string;
    min_confidence?: number;
    max_confidence?: number;
    record_id?: string;
    batch_id?: string;
    activity_limit?: number;
    activity_offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.start_date) qs.set('start_date', params.start_date);
    if (params?.end_date) qs.set('end_date', params.end_date);
    if (params?.media_type) qs.set('media_type', params.media_type);
    if (params?.class_name) qs.set('class_name', params.class_name);
    if (params?.category) qs.set('category', params.category);
    if (params?.min_confidence !== undefined && params.min_confidence > 0) {
      qs.set('min_confidence', String(params.min_confidence));
    }
    if (params?.max_confidence !== undefined && params.max_confidence < 1) {
      qs.set('max_confidence', String(params.max_confidence));
    }
    if (params?.record_id) qs.set('record_id', params.record_id);
    if (params?.batch_id) qs.set('batch_id', params.batch_id);
    if (params?.activity_limit !== undefined) qs.set('activity_limit', String(params.activity_limit));
    if (params?.activity_offset !== undefined && params.activity_offset > 0) {
      qs.set('activity_offset', String(params.activity_offset));
    }
    const query = qs.toString();
    return requestJson<AnalyticsResponse>(`/analytics${query ? `?${query}` : ''}`);
  },
  analyticsExportUrl: (
    format: 'csv' | 'pdf',
    params?: {
      start_date?: string;
      end_date?: string;
      media_type?: string;
      class_name?: string;
      category?: string;
      min_confidence?: number;
      max_confidence?: number;
      record_id?: string;
      batch_id?: string;
    },
  ) => {
    const qs = new URLSearchParams();
    if (params?.start_date) qs.set('start_date', params.start_date);
    if (params?.end_date) qs.set('end_date', params.end_date);
    if (params?.media_type) qs.set('media_type', params.media_type);
    if (params?.class_name) qs.set('class_name', params.class_name);
    if (params?.category) qs.set('category', params.category);
    if (params?.min_confidence !== undefined && params.min_confidence > 0) {
      qs.set('min_confidence', String(params.min_confidence));
    }
    if (params?.max_confidence !== undefined && params.max_confidence < 1) {
      qs.set('max_confidence', String(params.max_confidence));
    }
    if (params?.record_id) qs.set('record_id', params.record_id);
    if (params?.batch_id) qs.set('batch_id', params.batch_id);
    const query = qs.toString();
    return `${API_BASE}/analytics/export/${format}${query ? `?${query}` : ''}`;
  },
  getPollutionSummary: () => requestJson<PollutionSummaryResponse>('/analytics/pollution'),
  getWasteRecordDetail: (recordId: string) => requestJson<WasteRecordDetailResponse>(`/analytics/pollution/${recordId}`),
  getSpatialAnalysis: (
    recordId: string,
    params?: { grid_size?: number; class_name?: string; category?: string; min_confidence?: number },
  ) => {
    const qs = new URLSearchParams();
    if (params?.grid_size) qs.set('grid_size', String(params.grid_size));
    if (params?.class_name) qs.set('class_name', params.class_name);
    if (params?.category) qs.set('category', params.category);
    if (params?.min_confidence !== undefined && params.min_confidence > 0) {
      qs.set('min_confidence', String(params.min_confidence));
    }
    const query = qs.toString();
    return requestJson<SpatialAnalysisResponse>(`/analytics/spatial/${recordId}${query ? `?${query}` : ''}`);
  },
  spatialHeatmapUrl: (
    recordId: string,
    params?: { class_name?: string; category?: string; min_confidence?: number },
  ) => {
    const qs = new URLSearchParams();
    if (params?.class_name) qs.set('class_name', params.class_name);
    if (params?.category) qs.set('category', params.category);
    if (params?.min_confidence !== undefined && params.min_confidence > 0) {
      qs.set('min_confidence', String(params.min_confidence));
    }
    const query = qs.toString();
    return `${API_BASE}/analytics/spatial/${recordId}/heatmap${query ? `?${query}` : ''}`;
  },

  getReportSummary: (recordId?: string) =>
    requestJson<ReportSummaryResponse>(`/reports/summary${recordId ? `?record_id=${encodeURIComponent(recordId)}` : ''}`),

  createReport: (payload: CreateReportPayload) =>
    requestJson<GeneratedReportOut>('/reports/create', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  listReportHistory: (limit = 30) => requestJson<GeneratedReportOut[]>(`/reports/history?limit=${limit}`),

  getGeneratedReport: (reportId: string) =>
    requestJson<GeneratedReportOut>(`/reports/history/${encodeURIComponent(reportId)}`),

  deleteGeneratedReport: (reportId: string) =>
    requestJson<{ deleted: boolean; report_id: string }>(`/reports/history/${encodeURIComponent(reportId)}`, {
      method: 'DELETE',
    }),

  reportPdfUrl: (reportId: string, inline = false) =>
    `${API_BASE}/reports/history/${encodeURIComponent(reportId)}/pdf${inline ? '?inline=true' : ''}`,

  reportZipUrl: (reportId: string) => `${API_BASE}/reports/history/${encodeURIComponent(reportId)}/zip`,

  exportMediaUrl: (
    recordId: string,
    kind: 'original' | 'annotated' | 'enhanced' | 'heatmap' | 'processed_video',
  ) => `${API_BASE}/export/${encodeURIComponent(recordId)}/media?kind=${kind}`,

  getSettings: () => requestJson<SettingsResponse>('/settings'),
  updateSettings: (payload: Partial<SettingsResponse>) =>
    requestJson<SettingsResponse>('/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  resetSettings: () =>
    requestJson<SettingsResponse>('/settings/reset', {
      method: 'POST',
    }),

  exportCsvUrl: (recordId: string) => `${API_BASE}/export/${recordId}/csv`,
  exportTracksCsvUrl: (recordId: string) => `${API_BASE}/export/${recordId}/tracks/csv`,
  exportSpatialCsvUrl: (recordId: string) => `${API_BASE}/export/${recordId}/spatial/csv`,
  exportWasteCsvUrl: (recordId: string) => `${API_BASE}/export/${recordId}/waste/csv`,
  exportJsonUrl: (recordId: string) => `${API_BASE}/export/${recordId}/json`,
  reportDownloadUrl: (format: 'html' | 'json', recordId?: string) =>
    `${API_BASE}/reports/generate?format=${format}${recordId ? `&record_id=${encodeURIComponent(recordId)}` : ''}`,

  getAquaSafeHazards: (params?: {
    region?: string;
    bbox?: string;
    center_lat?: number;
    center_lon?: number;
    categories?: string[];
    risk_levels?: string[];
    date_from?: string;
    date_to?: string;
    query?: string;
    force_refresh?: boolean;
  }) => {
    const qs = new URLSearchParams();
    if (params?.region) qs.set('region', params.region);
    if (params?.bbox) qs.set('bbox', params.bbox);
    if (params?.center_lat !== undefined) qs.set('center_lat', String(params.center_lat));
    if (params?.center_lon !== undefined) qs.set('center_lon', String(params.center_lon));
    if (params?.categories && params.categories.length > 0) qs.set('categories', params.categories.join(','));
    if (params?.risk_levels && params.risk_levels.length > 0) qs.set('risk_levels', params.risk_levels.join(','));
    if (params?.date_from) qs.set('date_from', params.date_from);
    if (params?.date_to) qs.set('date_to', params.date_to);
    if (params?.query) qs.set('query', params.query);
    if (params?.force_refresh) qs.set('force_refresh', 'true');
    const q = qs.toString();
    return requestJson<AquaSafeResponse>(`/aquasafe/hazards${q ? `?${q}` : ''}`);
  },

  geocodeLocation: (q: string) =>
    requestJson<GeocodeResultOut[]>(`/aquasafe/geocode?q=${encodeURIComponent(q)}`),

  getLostObjectCapabilities: () =>
    requestJson<LostObjectCapabilitiesResponse>('/lost-object/capabilities'),

  startLostObjectAnalysis: (formData: FormData) =>
    requestJson<LostObjectJobStatusResponse>('/lost-object/analyze', {
      method: 'POST',
      body: formData,
    }),

  getLostObjectJobStatus: (analysisId: string) =>
    requestJson<LostObjectJobStatusResponse>(`/lost-object/jobs/${encodeURIComponent(analysisId)}`),

  cancelLostObjectJob: (analysisId: string) =>
    requestJson<LostObjectJobStatusResponse>(`/lost-object/jobs/${encodeURIComponent(analysisId)}/cancel`, {
      method: 'POST',
    }),

  listLostObjectHistory: (limit = 20) =>
    requestJson<LostObjectHistoryItem[]>(`/lost-object/history?limit=${limit}`),

  getLostObjectAnalysis: (analysisId: string) =>
    requestJson<LostObjectResultResponse>(`/lost-object/${encodeURIComponent(analysisId)}`),

  deleteLostObjectAnalysis: (analysisId: string) =>
    requestJson<{ deleted: boolean; analysis_id: string }>(`/lost-object/${encodeURIComponent(analysisId)}`, {
      method: 'DELETE',
    }),

  lostObjectFrameDownloadUrl: (analysisId: string, itemId: number, mode: 'highlighted' | 'original' | 'crop' = 'highlighted') =>
    `${API_BASE}/lost-object/${encodeURIComponent(analysisId)}/frames/${itemId}/download?mode=${mode}`,

  lostObjectExportUrl: (analysisId: string, format: 'html' | 'json' | 'csv' = 'html') =>
    `${API_BASE}/lost-object/${encodeURIComponent(analysisId)}/export?format=${format}`,

  register: (payload: { full_name: string; email: string; password: string; role?: string }) =>
    requestJson<AuthTokenResponse>('/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  login: (payload: { email: string; password: string }) =>
    requestJson<AuthTokenResponse>('/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  resetPassword: (payload: { email: string; new_password: string }) =>
    requestJson<AuthTokenResponse>('/auth/reset-password', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  getMe: (token: string) =>
    requestJson<UserProfile>('/auth/me', {
      headers: { Authorization: `Bearer ${token}` },
    }),

  logout: () =>
    requestJson<{ status: string }>('/auth/logout', {
      method: 'POST',
    }),
};
