
<div align="center">

# 🌊 AquaVision AI
## Underwater Marine Object, Spatial & Pollution Intelligence Platform

**An intelligent full-stack computer vision platform for underwater object detection, image enhancement, video tracking, spatial analysis and marine pollution intelligence.**

<br/>

<img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white"/>
<img src="https://img.shields.io/badge/React-Frontend-61DAFB?style=for-the-badge&logo=react&logoColor=black"/>
<img src="https://img.shields.io/badge/TypeScript-Language-3178C6?style=for-the-badge&logo=typescript&logoColor=white"/>
<img src="https://img.shields.io/badge/Tailwind-CSS-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white"/>

<img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white"/>
<img src="https://img.shields.io/badge/PyTorch-Deep_Learning-EE4C2C?style=for-the-badge&logo=pytorch&logoColor=white"/>
<img src="https://img.shields.io/badge/YOLOv8-Object_Detection-8B5CF6?style=for-the-badge"/>
<img src="https://img.shields.io/badge/OpenCV-Computer_Vision-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white"/>

<img src="https://img.shields.io/badge/SQLAlchemy-ORM-D71F00?style=for-the-badge"/>
<img src="https://img.shields.io/badge/SQLite-Database-003B57?style=for-the-badge&logo=sqlite&logoColor=white"/>
<img src="https://img.shields.io/badge/Pytest-Testing-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white"/>

<br/><br/>

<a href="https://drive.google.com/file/d/1133YYrwkpGffDTeQFqOt-m7VHgcImsGD/view?usp=sharing">
<img src="https://img.shields.io/badge/▶_WATCH_FULL_PROJECT_DEMO-FF0000?style=for-the-badge&logo=googledrive&logoColor=white" alt="Watch Project Demo"/>
</a>

<br/>

**Explore the complete AquaVision AI project demonstration.**

</div>

---

## 🎬 Project Showcase

<div align="center">

### 🎥 Watch the Project Demonstration

<a href="https://drive.google.com/file/d/1133YYrwkpGffDTeQFqOt-m7VHgcImsGD/view?usp=sharing">
<img src="https://img.shields.io/badge/▶_WATCH_PROJECT_DEMO-FF0000?style=for-the-badge&logo=googledrive&logoColor=white"/>
</a>

</div>

---

## 📌 Project Overview

AquaVision AI is a full-stack underwater computer-vision application built with **React + TypeScript + Tailwind CSS** on the frontend and **FastAPI + SQLAlchemy (SQLite) + PyTorch/Ultralytics YOLOv8 + OpenCV** on the backend.

Every detection, confidence score, pixel measurement, image-quality index, spatial zone count, waste metric, comparison delta, chart, and report is derived strictly from real model inference and persisted database records—never from fake timers, random percentages, or fabricated detections.

---

## ✨ Core Capabilities

### 1. 🖼️ Single Image Detection & Interactive Bounding-Box Viewer
- Real YOLO inference.
- Normalized and pixel bounding boxes.
- Pixel areas and relative image coverage.
- Detection result export.

### 2. 🎨 Image Enhancement & Optical Quality Analysis
- Underwater red-channel recovery.
- Gray-world white balance.
- CLAHE contrast enhancement.
- Unsharp masking.
- Before/after perceptual quality metrics.
- Original vs. Enhanced detection comparison.

### 3. 🎥 Video Detection & Multi-Object Tracking
- Streaming OpenCV frame processing.
- Configurable frame stride.
- Background progress polling.
- IoU multi-object tracking.
- H.264 MP4 annotated playback.
- Timestamped frame scrubbing.

### 4. 🗺️ Underwater Spatial Analysis & Detection Heatmaps
- Configurable 3×3 and 4×4 spatial grids.
- Real bounding-box centroid heatmaps.
- Density and category analysis.
- Class-specific spatial distribution charts.

### 5. ♻️ Marine Pollution & Waste Intelligence
- Real waste detection classification.
- Total waste coverage measurement.
- Waste vs. marine-life share.
- Spatial distribution analysis.

### 6. 🔍 Image Comparison & Change Analysis
- Dual-image upload.
- Side-by-side comparison.
- Interactive comparison slider.
- Optional structural/ORB alignment preview.
- Per-class detection deltas.
- Confidence shifts.

### 7. 📦 Queued Batch Processing
- Multi-file drag-and-drop.
- Duplicate SHA-256 submission protection.
- Background queue states:
  - Pending
  - Processing
  - Completed
  - Failed
  - Cancelled
- Live polling and retry failed items.
- Aggregated batch summaries.

### 8. 📊 Real-Data Analytics Dashboard
- Date, media, class and category filters.
- KPI cards.
- Bar, pie, line, histogram and heatmap visualizations.
- PDF and CSV analytics exports.

### 9. 📚 Persistent History & Smart Object Explorer
- Searchable and sortable session records.
- Paginated history.
- Individual and bulk deletion.
- Automatic cleanup of unreferenced files.
- Full Object Explorer across stored detections.

### 10. 📄 Professional Report & Export Center
- Multi-section binary PDF reports.
- JSON and CSV exports.
- ZIP bundles with annotated media.
- Reports for image, video, batch, comparison, marine waste and analytics.

### 11. ⚙️ Model Controls & Settings
- Live confidence and IoU threshold sliders.
- Configurable confidence bands.
- Custom and catalog model switching.
- GPU/CPU device preference.
- Model health check and warm-up test.
- UI motion settings.

---

## 🧠 Model Scope & Honest Limitations

### Default Model: `mbari-fathomnet-yolov8x`

13 underwater classes:

`trash`, `eel`, `rov`, `starfish`, `fish`, `crab`, `plant`, `animal_misc`, `shells`, `bird`, `shark`, `jellyfish`, `ray`.

### Secondary Model: `yolov8m-marine-trash`

Lightweight underwater marine debris detector using `yolov8m_marine_best.pt`.

### Unsupported Classes
Classes outside the active `.pt` / `.onnx` weights are explicitly displayed as **Not in Weights** in the UI and never fabricated.

### Hardware Support
- CPU inference when CUDA is unavailable.
- GPU inference when PyTorch detects CUDA or a CUDA-capable device is configured.

### Current Limitations
Live RTSP/Webcam streaming is not implemented in this release. Image, batch, comparison and uploaded-video workflows are supported.

---

## 🏗️ Project Architecture

```text
AquaVision AI/
│
├── .env.example
├── start.ps1
├── start.sh
├── datasets/
│   ├── underwater_waste/
│   ├── lost_objects/
│   └── test_samples/
│
├── docs/
│   ├── API reference
│   ├── Architecture notes
│   └── Model evaluation
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── db/
│   │   ├── schemas/
│   │   └── services/
│   │
│   ├── scripts/
│   │   └── download_weights.py
│   ├── storage/
│   ├── tests/
│   ├── weights/
│   └── requirements.txt
│
└── frontend/
    ├── public/
    └── src/
        ├── components/
        ├── context/
        ├── pages/
        ├── services/
        └── types/
```

---

## 🛠️ Technologies Used

| Category | Technologies |
|---|---|
| Frontend | React, TypeScript, Tailwind CSS |
| Backend | Python, FastAPI |
| Database | SQLite, SQLAlchemy |
| Deep Learning | PyTorch, YOLOv8 |
| Computer Vision | OpenCV |
| Testing | Pytest |
| Processing | NumPy, image and video processing |
| Reports | PDF, CSV, JSON, ZIP |
| Development | Node.js, npm, Git |

---

## ⚙️ Prerequisites & Setup

- Python 3.10–3.12
- Node.js 20+
- pip and venv
- CPU or NVIDIA CUDA GPU
- 8+ GB RAM recommended for YOLOv8x

### 1. Clone the Repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd YOUR_PROJECT_FOLDER
```

### 2. Configure Environment (Optional)

```bash
cp .env.example .env
```

Customize upload limits, confidence defaults, database URL and CORS origins if required.

### 3. Install Backend Dependencies

```bash
cd backend

python -m venv .venv
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

Linux/macOS:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Download model weights:

```bash
python scripts/download_weights.py
```

### 4. Install Frontend Dependencies

```bash
cd frontend
npm install
```

### 5. Start the Application

**Windows PowerShell – From Repository Root**

```powershell
.\start.ps1
```

**Linux/macOS – From Repository Root**

```bash
chmod +x start.sh
./start.sh
```

---

## 🧪 Testing & Verification

Backend integration, pipeline and security tests:

```bash
cd backend
pytest -v
```

Frontend lint:

```bash
cd frontend
npm run lint
```

Production TypeScript/Vite build:

```bash
npm run build
```

---

## 🔧 Troubleshooting

**Model Unavailable / Weights Missing**

Ensure `backend/scripts/download_weights.py` completed successfully or use the Download Weights option in the Settings/Home page.

**Binary PDF Export Fails**

Ensure `matplotlib>=3.8.0` is installed from `backend/requirements.txt`.

**CORS Blocked in Browser**

Add the frontend host/port to `AQUAVISION_CORS_ORIGINS`.

**Optional Homepage Hero Background**

Place an underwater photograph at:

`frontend/public/assets/underwater-hero-scene.jpg`

Without it, the Home screen renders the interactive missing-asset fallback card.

---

## 🎯 Project Objectives

- Improve underwater object detection using deep learning.
- Support underwater image and video analysis.
- Identify marine objects and supported waste categories.
- Provide spatial insights and visual analytics.
- Generate downloadable reports from real inference results.
- Maintain transparent and reproducible detection workflows.

---

<div align="center">

## 🌊 AquaVision AI

**Exploring Underwater Environments Through Artificial Intelligence**

Built with React · FastAPI · PyTorch · YOLOv8 · OpenCV

<br/>

<a href="https://drive.google.com/file/d/1133YYrwkpGffDTeQFqOt-m7VHgcImsGD/view?usp=sharing">
<img src="https://img.shields.io/badge/▶_WATCH_PROJECT_DEMO-FF0000?style=for-the-badge&logo=googledrive&logoColor=white"/>
</a>

<br/><br/>

**Designed to make underwater intelligence smarter. 🌊**

</div>
