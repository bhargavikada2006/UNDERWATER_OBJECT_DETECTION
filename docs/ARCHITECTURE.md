# AquaVision AI — System Architecture

## Modular Backend (`backend/app`)
- `core/config.py`: Storage paths, upload limits, CORS settings, environment variables, and verified model catalog.
- `core/exceptions.py`: Standardized HTTP and unhandled exception JSON handlers (no internal stack trace leaks).
- `core/security.py`: Filename sanitization, image/video magic-byte validation, traversal protection, safe weights validation, and SHA-256 hashing.
- `db/database.py` & `db/models.py`: SQLite WAL engine and ORM models (`DetectionRecord`, `DetectionItem`, `BatchJob`, `BatchItem`, `ReportRecord`, `AppSettings`).
- `services/model_adapter.py`: Pluggable `BaseUnderwaterModelAdapter` + `UltralyticsUnderwaterAdapter` + thread-safe `ModelManager`.
- `services/image_processor.py`: OpenCV decoding, optical restoration (red-channel recovery, gray-world WB, CLAHE, unsharp mask), measurable quality metrics, and bounding-box rendering.
- `services/video_processor.py` & `services/tracker.py`: Memory-safe frame-by-frame video streaming, IoU tracking, and H.264 MP4 encoding.
- `services/batch_service.py` & `services/comparison_service.py`: Background queued batch execution with deduplication/retry/cancellation and dual-image comparison & alignment.
- `services/analytics_service.py`, `services/scene_spatial.py`, `services/report_service.py`, `services/report_pdf.py`: Real SQLite aggregations, 3×3/4×4 spatial grids, ZIP bundles, and Matplotlib `PdfPages` PDF rendering.

## Frontend (`frontend/src`)
- `context/AppContext.tsx`: Shared model readiness, settings, theme/motion preferences, and page navigation state across all views.
- `services/api.ts` & `types/api.ts`: Strongly typed REST client and schemas.
- `components/common/`: Interactive `DetectionViewer`, `DetectionTable`, `VideoPlaybackViewer`, `DataStates`, and `StatusBadge`.
- `pages/`: 15+ distinct views wired strictly to live FastAPI endpoints.
