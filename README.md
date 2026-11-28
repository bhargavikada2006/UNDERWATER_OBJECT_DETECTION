
<div align="center">

# 🌊 AquaVision AI
### Underwater Marine Object, Spatial & Pollution Intelligence Platform

**AI-powered underwater object detection, image enhancement, spatial analysis, and marine pollution intelligence.**

<p>
  <img src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB" />
  <img src="https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white" />
  <img src="https://img.shields.io/badge/Tailwind_CSS-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white" />
  <img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" />
</p>

<p>
  <img src="https://img.shields.io/badge/PyTorch-EE4C2C?style=for-the-badge&logo=pytorch&logoColor=white" />
  <img src="https://img.shields.io/badge/YOLOv8-111F68?style=for-the-badge&logo=ultralytics&logoColor=white" />
  <img src="https://img.shields.io/badge/OpenCV-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white" />
  <img src="https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white" />
  <img src="https://img.shields.io/badge/SQLAlchemy-D71F00?style=for-the-badge&logo=sqlalchemy&logoColor=white" />
</p>

<p>
  <img src="https://img.shields.io/badge/Testing-Pytest-0A9EDC?style=flat-square&logo=pytest&logoColor=white" />
  <img src="https://img.shields.io/badge/Computer_Vision-AI-purple?style=flat-square" />
  <img src="https://img.shields.io/badge/Marine_Conservation-00A896?style=flat-square" />
</p>

</div>

---

## 🎬 Project Showcase

<div align="center">

### 🎥 Watch the Project Demonstration

<a href="https://drive.google.com/file/d/1133YYrwkpGffDTeQFqOt-m7VHgcImsGD/view?usp=sharing">
  <img src="https://img.shields.io/badge/▶_WATCH_FULL_PROJECT_DEMO-FF0000?style=for-the-badge&logo=google-drive&logoColor=white" alt="Watch Full Project Demo"/>
</a>

<p>Explore the complete AquaVision AI project demonstration.</p>

</div>

---

## 🌍 About the Project

**AquaVision AI** is a full-stack underwater computer vision application designed to detect marine objects, analyze underwater environments, enhance underwater images, and identify marine pollution.

The platform combines deep learning, computer vision, image processing, spatial analytics, and data visualization to transform underwater images and videos into meaningful insights.

It uses YOLOv8-based object detection and OpenCV-based image and video processing to provide an interactive marine intelligence platform.

### 🎯 Project Objectives

- Detect and classify underwater marine objects.
- Improve underwater image visibility and quality.
- Analyze object distribution across spatial regions.
- Identify and measure supported marine waste detections.
- Compare original and enhanced underwater images.
- Process multiple images and underwater videos.
- Generate analytical reports and export results.

---

## 🚀 Key Features

### 1. 🐠 Underwater Object Detection

- Detects underwater objects using YOLOv8.
- Displays bounding boxes around detected objects.
- Provides object class and confidence scores.
- Calculates normalized and pixel-based bounding-box measurements.
- Computes object pixel area and relative image coverage.
- Supports annotated detection results and exports.

### 2. 🖼️ Underwater Image Enhancement

Improves underwater image visibility using image-processing techniques.

**Enhancement techniques:**
- Red-channel recovery.
- Gray-world white balance.
- CLAHE (Contrast Limited Adaptive Histogram Equalization).
- Unsharp masking.

**Image quality analysis:**
- Brightness.
- Contrast.
- Sharpness.
- Turbidity and color cast.
- Noise and haze.

Also supports object detection on original and enhanced images for comparison.

### 3. 🎞️ Underwater Video Detection

- Processes uploaded underwater videos using OpenCV.
- Supports configurable frame-stride processing.
- Tracks multiple objects using IoU-based matching.
- Displays annotated video output.
- Supports background processing and progress polling.
- Generates H.264 MP4 annotated videos.
- Provides timestamp-based video navigation.

### 4. 🗺️ Spatial Distribution Analysis

Analyzes the distribution of detected objects across underwater image regions.

- Supports 3×3 and 4×4 spatial grids.
- Generates object-density heatmaps.
- Calculates bounding-box centroid positions.
- Displays class-specific and category-specific distributions.
- Provides charts for spatial analysis.

### 5. ♻️ Marine Pollution Analysis

Provides insights into supported underwater waste detections.

- Waste detection and classification.
- Waste coverage measurement.
- Waste versus marine-life distribution.
- Spatial waste distribution.
- Pollution-related charts and metrics.

Only supported detection classes are included in pollution calculations.

### 6. 🔍 Image Comparison

- Displays two underwater images side by side.
- Supports comparison slider functionality.
- Provides optional ORB-based image alignment.
- Compares object counts and classes.
- Calculates area differences.
- Analyzes confidence-score changes.

### 7. 📦 Batch Processing

Process multiple underwater images in one workflow.

- Multi-file upload.
- Drag-and-drop support.
- SHA-256 duplicate protection.
- Background processing queue.
- Pending, Processing, Completed, Failed, and Cancelled states.
- Progress polling and retry support.
- Batch summaries and results.

### 8. 📊 Analytics Dashboard

Provides analytical insights from stored detection records.

**Available analytics:**
- Key performance indicators.
- Object-class distribution.
- Category distribution.
- Detection trends over time.
- Confidence histograms.
- Spatial heatmaps.

Supports filtering by date, media type, class, and category.

Exports analytics in PDF and CSV formats.

### 9. 🕘 Detection History

- Stores detection sessions in the database.
- Searchable and sortable history.
- Paginated session records.
- Session deletion and cleanup.
- Object Explorer for reviewing detected objects.

### 10. 📄 Report Generation

Generate downloadable reports containing project analysis and detection results.

**Supported formats:**
- PDF
- JSON
- CSV
- ZIP report bundles

Reports can include annotated media and results from image detection, video detection, batch processing, comparison, pollution analysis, and analytics.

### 11. ⚙️ Settings and Configuration

- Confidence threshold configuration.
- IoU threshold configuration.
- Detection bands and custom weights.
- Model catalog configuration.
- CPU/GPU preference.
- Backend health checks.
- Model warm-up.
- Motion-processing settings.

---

## 🧠 AI Models and Detection Classes

AquaVision AI supports two model configurations.

### Default Model

`mbari-fathomnet-yolov8x`

The default model supports 13 classes:

| No. | Detection Class |
|---|---|
| 1 | Trash |
| 2 | Eel |
| 3 | ROV |
| 4 | Starfish |
| 5 | Fish |
| 6 | Crab |
| 7 | Plant |
| 8 | Animal Miscellaneous |
| 9 | Shells |
| 10 | Bird |
| 11 | Shark |
| 12 | Jellyfish |
| 13 | Ray |

### Secondary Model

`yolov8m-marine-trash`

Uses the `yolov8m_marine_best.pt` model weights for marine-trash detection.

**Model Scope:** Detection classes depend on the active model weights. Unsupported classes are reported as *Not in Weights*. Divers, shipwrecks, coral reefs, and surface boats are not assumed to be supported by the default model.

---

## 🏗️ System Architecture

AquaVision AI follows a full-stack architecture connecting the frontend, backend, AI models, image-processing services, and database.

```text
              ┌────────────────────────────┐
              │       React Frontend       │
              │   TypeScript + Tailwind    │
              └─────────────┬──────────────┘
                            │
                            ▼
              ┌────────────────────────────┐
              │       FastAPI Backend      │
              │       REST API Layer       │
              └─────────────┬──────────────┘
                            │
             ┌──────────────┼──────────────┐
             │              │              │
             ▼              ▼              ▼
       ┌──────────┐   ┌───────────┐   ┌──────────┐
       │ YOLOv8   │   │  OpenCV   │   │Analytics │
       │Detection │   │Processing │   │ Services │
       └──────────┘   └───────────┘   └──────────┘
             │              │              │
             └──────────────┼──────────────┘
                            │
                            ▼
              ┌────────────────────────────┐
              │   SQLAlchemy + SQLite      │
              │   Detection Records        │
              └────────────────────────────┘
```

### Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React, TypeScript |
| Styling | Tailwind CSS |
| Backend | Python, FastAPI |
| AI / Deep Learning | PyTorch, Ultralytics YOLOv8 |
| Computer Vision | OpenCV |
| Database | SQLite |
| ORM | SQLAlchemy |
| Data Visualization | Frontend charts and analytics |
| Testing | Pytest |

---

## 📁 Project Structure

```text
AquaVision-AI/
│
├── .env.example
├── start.ps1
├── start.sh
│
├── datasets/
│
├── docs/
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
│   │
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

## 💻 Installation and Setup

### Prerequisites

Install the following before running the project:

- Python 3.10–3.12
- Node.js 20+
- npm
- pip
- Git
- Virtual environment support

**Recommended:** 8 GB or more RAM for the YOLOv8x model.

CPU execution is supported when CUDA is unavailable. GPU execution can be used when a compatible GPU is detected and configured.

### 1. Clone the Repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd YOUR_PROJECT_FOLDER
```

Replace the placeholders with your actual GitHub repository URL and folder name.

### 2. Configure Environment Variables

Copy the example environment file and configure the required settings.

```bash
cp .env.example .env
```

On Windows, you can copy the file manually if needed.

### 3. Set Up the Backend

```bash
cd backend

python -m venv venv
```

Activate the virtual environment.

**Windows:**

```powershell
venv\Scripts\activate
```

**Linux / macOS:**

```bash
source venv/bin/activate
```

Install backend dependencies:

```bash
pip install -r requirements.txt
```

Download the required model weights:

```bash
python scripts/download_weights.py
```

### 4. Set Up the Frontend

Open a terminal in the project root and run:

```bash
cd frontend

npm install
```

### 5. Start the Application

From the project root, use the provided startup script.

**Windows:**

```powershell
.\start.ps1
```

**Linux / macOS:**

```bash
chmod +x start.sh
./start.sh
```

The startup scripts handle launching the application components according to the project configuration.

---

## 🧪 Testing

### Backend Tests

Activate the backend virtual environment and run:

```bash
cd backend

pytest -v
```

### Frontend Linting

```bash
cd frontend

npm run lint
```

### Frontend Production Build

```bash
npm run build
```

---

## 🔧 Troubleshooting

| Issue | Possible Solution |
|---|---|
| Model weights missing | Run the model download script. |
| CUDA unavailable | Use CPU execution or configure compatible CUDA support. |
| PDF export error | Check the Matplotlib version; PDF export requires Matplotlib 3.8 or later. |
| CORS error | Verify the configured frontend origins in backend settings. |
| Image processing issue | Verify the uploaded image format and processing dependencies. |
| Optional hero image missing | Check the expected frontend public assets directory. |

Optional hero image location:

```text
frontend/public/assets/underwater-hero-scene.jpg
```

---

## 🔒 Important Implementation Notes

- Detection results are based on the active AI model and its actual inference output.
- Detection measurements are derived from image dimensions and bounding-box coordinates.
- Analytics use persisted detection records.
- Unsupported model classes are not presented as valid detections.
- Webcam and RTSP-stream detection are not currently implemented.
- Supported input workflows include image detection, batch processing, image comparison, and uploaded video processing.

---

## 🌱 Future Enhancements

Potential future development directions include:

- Expanded marine species detection models.
- Improved underwater image restoration.
- Advanced multi-object tracking.
- Real-time underwater camera integration.
- More detailed marine ecosystem analytics.
- Additional pollution monitoring capabilities.

---

## 🌊 Project Impact

AquaVision AI demonstrates how artificial intelligence and computer vision can support underwater exploration and marine environmental monitoring.

By combining object detection, image enhancement, spatial analysis, and pollution intelligence, the platform provides a unified approach to understanding underwater visual data.

**AI for Ocean Intelligence. Technology for a Better Marine Future.**

---

<div align="center">

### 🌊 AquaVision AI

**Explore • Detect • Analyze • Protect**

<sub>Built with React, Python, FastAPI, YOLOv8, PyTorch and OpenCV.</sub>

</div>
