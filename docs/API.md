# AquaVision AI — REST API Reference

Base URL: `http://127.0.0.1:8000/api` (Interactive Swagger UI at `/docs`).

## Health, Model & Settings
- `GET /api/health` — Database and model readiness check.
- `GET /api/assets/hero` — Checks whether optional static homepage hero asset exists.
- `GET /api/model` — Active model metadata, device, supported classes, taxonomy coverage, and catalog.
- `POST /api/model/download` — Download verified Hugging Face underwater weights and load them.
- `POST /api/model/load` — Load a catalog model or custom `.pt`/`.onnx` weights inside `backend/weights/`.
- `POST /api/model/reload` — Reload active model weights.
- `POST /api/model/health-check` — Execute a diagnostic dry-run pass against loaded weights.
- `GET /api/settings`, `PUT /api/settings`, `POST /api/settings/reset` — Read, update, and reset persisted settings.

## Detection, Enhancement, Comparison & Batches
- `POST /api/detect/image` — Run real image object detection, store record + individual detections, and return annotated image + spatial/waste metrics.
- `POST /api/detect/video` & `GET /api/detect/video/{job_id}` — Queue background video detection + IoU tracking job and poll progress/result.
- `POST /api/detect/batch` — Synchronous batch detection convenience endpoint.
- `POST /api/batches`, `GET /api/batches/{batch_id}`, `POST /api/batches/{batch_id}/cancel`, `POST /api/batches/{batch_id}/retry`, `GET /api/batches` — Persistent queued batch lifecycle with SHA-256 deduplication and background processing.
- `POST /api/enhance` & `POST /api/enhance/compare-detect` — Optical restoration, scene quality metrics, and before/after enhancement detection comparison.
- `POST /api/scene/analyze` — Compute optical water cast, sharpness, contrast, noise, and RGB histogram.
- `POST /api/compare/analyze` — Dual-image inference comparison with optional ORB alignment preview and spatial/area/class deltas.

## Analytics, History, Object Explorer & Reports
- `GET /api/analytics` — Real SQLite aggregations with date, media type, class, and category filters.
- `GET /api/analytics/pollution` — Waste-only analytics derived strictly from persisted detections.
- `GET /api/analytics/spatial/{record_id}` — Configurable 3×3 or 4×4 spatial zone aggregation & detection centroids.
- `GET /api/analytics/export/csv`, `GET /api/analytics/export/pdf` — Filtered analytics exports.
- `GET /api/history`, `GET /api/history/{record_id}`, `DELETE /api/history/{record_id}`, `POST /api/history/bulk-delete` — Searchable/sortable/paginated history with safe unreferenced file cleanup.
- `GET /api/explorer/detections`, `GET /api/explorer/export/csv` — Global detection inventory explorer with multi-criteria search/filters/sorting.
- `POST /api/reports/create`, `GET /api/reports/history`, `GET /api/reports/history/{report_id}/pdf`, `GET /api/reports/history/{report_id}/zip` — Persistent report generation across all 6 report types.
- `GET /api/reports/summary`, `GET /api/reports/generate`, `GET /api/export/{record_id}/csv`, `GET /api/export/{record_id}/json` — Direct record & summary export endpoints.
