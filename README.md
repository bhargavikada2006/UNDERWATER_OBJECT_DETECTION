# AquaVision AI — Underwater Marine Object, Spatial, & Pollution Intelligence Platform

AquaVision AI is a full-stack underwater computer-vision application built with **React + TypeScript + Tailwind CSS** on the frontend and **FastAPI + SQLAlchemy (SQLite) + PyTorch/Ultralytics YOLOv8 + OpenCV** on the backend.

Every detection, confidence score, pixel measurement, image-quality index, spatial zone count, waste metric, comparison delta, chart, and report is derived strictly from real model inference and persisted database records—never from fake timers, random percentages, or fabricated detections.

---

## Core Capabilities

- **Single Image Detection & Interactive Bounding-Box Viewer** (`/detect-image`): Run real YOLO inference, inspect normalized & pixel bounding boxes, pixel areas, relative image coverage, and export results.
- **Image Enhancement & Optical Quality Analysis** (`/enhance`): Underwater red-channel recovery, gray-world white balance, CLAHE contrast, unsharp masking, before/after perceptual quality metrics (brightness, contrast, sharpness, turbidity/color cast, noise/haze), and **Run Detection on Original vs. Enhanced** comparison.
- **Video Detection & Multi-Object Tracking** (`/detect-video`): Streaming OpenCV frame processing with configurable frame stride, background progress polling, IoU multi-object tracking, H.264 MP4 annotated playback, and timestamped frame scrubbing.
- **Underwater Spatial Analysis & Detection Heatmaps** (`/spatial`): Configurable **3×3** and **4×4** spatial grids, real bounding-box centroid heatmaps (density, category, class-specific), and spatial distribution charts.
- **Marine Pollution & Waste Intelligence** (`/pollution`): Classifies real waste detections supported by the loaded model, quantifies total waste coverage, waste-vs-marine-life share, and spatial distribution without inventing unsupported waste classes.
- **Image Comparison & Change Analysis** (`/compare`): Dual-image upload, side-by-side & interactive slider inspection, optional structural/ORB alignment preview, per-class deltas, image-relative area comparisons, and confidence shifts.
- **Queued Batch Processing** (`/batch`): Multi-file drag-and-drop with duplicate SHA-256 submission protection, real background queue states (`Pending`, `Processing`, `Completed`, `Failed`, `Cancelled`), live polling, retry failed items, and aggregated batch summaries.
- **Real-Data Analytics Dashboard** (`/analytics`): Date/media/class/category filters, KPI cards, bar/pie/line/histogram/heatmap visualizations, and binary PDF/CSV analytics exports.
- **Persistent History & Smart Object Explorer** (`/history`): Searchable, sortable, paginated session records with individual and multi-select bulk deletion (including automatic cleanup of unreferenced files) plus a full **Object Explorer** across all stored detections.
- **Professional Report & Export Center** (`/reports`): Generates multi-section binary PDFs, JSON, CSV, and ZIP bundles (including annotated media) for Single Image, Video, Batch, Comparison, Marine Waste, and Analytics Summary reports.
- **Model Controls, Quality Bands & Settings** (`/settings`): Live confidence & IoU threshold sliders with presets, configurable high/medium/low confidence bands, custom/catalog model weight switching, GPU/CPU device preference, model health check & warm-up test, and UI motion settings.

---

## Model Scope & Honest Limitations

- **Default Model (`mbari-fathomnet-yolov8x`)**: 13 underwater classes trained on MBARI/FathomNet & marine debris datasets:
  `trash`, `eel`, `rov`, `starfish`, `fish`, `crab`, `plant`, `animal_misc`, `shells`, `bird`, `shark`, `jellyfish`, `ray`.
- **Secondary Model (`yolov8m-marine-trash`)**: Lightweight underwater marine debris detector (`yolov8m_marine_best.pt`).
- **Unsupported Classes**: Classes outside the active `.pt`/`.onnx` weights (for example scuba divers, shipwrecks, coral reefs, or surface boats unless provided by custom weights) are explicitly displayed as **Not in Weights** in the UI and never fabricated.
- **Live RTSP/Webcam Streaming**: Not implemented in this release (only image, batch, comparison, and uploaded video file workflows are active).
- **Hardware**: Runs on CPU cleanly when CUDA is unavailable; GPU inference automatically activates when PyTorch detects CUDA or when `preferred_device` is set to `cuda` on a CUDA-capable host.

---

## Project Structure

```text
Aqua Vision AI/
├── .env.example                 # Environment configuration template
├── start.ps1                    # Windows PowerShell startup script (backend + frontend)
├── start.sh                     # Linux/macOS startup script (backend + frontend)
├── datasets/                    # YOLO datasets (underwater_waste, lost_objects) & test samples
├── docs/                        # API reference, architecture notes, model evaluation
├── backend/
│   ├── app/
│   │   ├── api/                 # FastAPI routers & request dependency injection
│   │   ├── core/                # Config, custom JSON exception handlers, security/magic-bytes
│   │   ├── db/                  # SQLite WAL SQLAlchemy engine & ORM models
│   │   ├── schemas/             # Pydantic v2 request & response contracts
│   │   └── services/            # Model adapter, image/video/batch/comparison/analytics/PDF services
│   ├── scripts/download_weights.py
│   ├── storage/                 # Runtime uploads, processed media, and exports
│   ├── tests/                   # Pytest API, pipeline, and security test suite
│   ├── weights/                 # Local YOLO `.pt`/`.onnx` weights directory
│   └── requirements.txt
└── frontend/
    ├── public/                  # Static favicon and icons (optional hero image in assets/)
    └── src/
        ├── components/          # Reusable viewers, navigation shell, visual components
        ├── context/             # Global app readiness, settings, and navigation state
        ├── pages/               # 15 feature pages + home + about
        ├── services/            # Typed REST API client
        └── types/               # TypeScript contracts mirroring backend schemas
```

---

## Prerequisites & Setup

- **Python**: 3.10 – 3.12 (`pip` & `venv` recommended)
- **Node.js**: 20+ with `npm`
- **CPU / GPU**: Multi-core CPU (8+ GB RAM recommended for YOLOv8x) or NVIDIA CUDA GPU

### 1. Configure Environment (Optional)

Copy `.env.example` to `.env` if you wish to customize upload limits, confidence defaults, database URL, or CORS origins:

```bash
cp .env.example .env
```

### 2. Install Backend Dependencies & Download Model Weights

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS:        source .venv/bin/activate
pip install -r requirements.txt
python scripts/download_weights.py
```

### 3. Install Frontend Dependencies

```bash
cd frontend
npm install
```

### 4. Start the Application

**Quick Launch (Windows PowerShell from repo root):**

```powershell
.\start.ps1
```

**Quick Launch (Linux/macOS from repo root):**

```bash
chmod +x start.sh
./start.sh
```

**Manual Two-Terminal Launch:**

```bash
# Terminal 1 (Backend on :8000)
cd backend
uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 (Frontend on :5173)
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Open **http://127.0.0.1:5173** in Chrome/Edge/Firefox. FastAPI interactive docs are available at **http://127.0.0.1:8000/docs**.

---

## Testing & Verification

```bash
# Backend integration, pipeline & security tests
cd backend
pytest -v

# Frontend lint & production TypeScript/Vite build
cd frontend
npm run lint
npm run build
```

---

## Troubleshooting

- **Model shows Unavailable / Weights Missing**: Ensure `backend/scripts/download_weights.py` succeeded or click **Download Weights** on the Settings/Home page (requires internet access to `huggingface.co`).
- **Binary PDF Export Fails**: Ensure `matplotlib>=3.8.0` from `backend/requirements.txt` is installed in the active Python environment.
- **CORS Blocked in Browser**: Add your frontend host/port to `AQUAVISION_CORS_ORIGINS`.
- **Optional Homepage Hero Background**: Place a custom underwater photograph at `frontend/public/assets/underwater-hero-scene.jpg` or load one interactively on the Home screen. Without it, the Home screen cleanly renders the interactive missing-asset fallback card.
