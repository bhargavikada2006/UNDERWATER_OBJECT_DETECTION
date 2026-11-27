from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Any

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
STORAGE_DIR = BACKEND_DIR / "storage"
UPLOADS_IMAGES_DIR = STORAGE_DIR / "uploads" / "images"
UPLOADS_VIDEOS_DIR = STORAGE_DIR / "uploads" / "videos"
PROCESSED_IMAGES_DIR = STORAGE_DIR / "processed" / "images"
PROCESSED_VIDEOS_DIR = STORAGE_DIR / "processed" / "videos"
ENHANCED_IMAGES_DIR = STORAGE_DIR / "processed" / "enhanced"
LOST_OBJECT_DIR = STORAGE_DIR / "processed" / "lost_object"
EXPORTS_DIR = STORAGE_DIR / "exports"
DATA_DIR = BACKEND_DIR / "data"
WEIGHTS_DIR = BACKEND_DIR / "weights"

DATABASE_URL = os.getenv("AQUAVISION_DATABASE_URL", f"sqlite:///{(DATA_DIR / 'aquavision.db').as_posix()}")

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}

DEFAULT_MAX_UPLOAD_MB = int(os.getenv("AQUAVISION_MAX_UPLOAD_MB", "100"))
DEFAULT_CONFIDENCE_THRESHOLD = float(os.getenv("AQUAVISION_CONFIDENCE", "0.25"))
DEFAULT_IOU_THRESHOLD = float(os.getenv("AQUAVISION_IOU", "0.45"))
DEFAULT_VIDEO_FRAME_STRIDE = int(os.getenv("AQUAVISION_VIDEO_STRIDE", "5"))
DEFAULT_MAX_VIDEO_FRAMES = int(os.getenv("AQUAVISION_MAX_VIDEO_FRAMES", "1800"))

ALLOWED_CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "AQUAVISION_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
    ).split(",")
    if origin.strip()
]

MODEL_CATALOG: Dict[str, Dict[str, Any]] = {
    "mbari-fathomnet-yolov8x": {
        "key": "mbari-fathomnet-yolov8x",
        "name": "MBARI / FathomNet Underwater Trash & Marine Life (YOLOv8x)",
        "version": "mbari-09072023-640imgsz-yolov8x",
        "architecture": "Ultralytics YOLOv8x",
        "repo_id": "narsimulujuntupally/trash-detector",
        "filename": "trash_mbari_09072023_640imgsz_50epochs_yolov8.pt",
        "license": "CC-BY-4.0",
        "source_url": "https://huggingface.co/narsimulujuntupally/trash-detector",
        "training_data": "MBARI/FathomNet underwater imagery, TACO, Trash-ICRA19, Deep Plastic, Roboflow marine sets",
        "expected_size_mb": 130.4,
    },
    "yolov8m-marine-trash": {
        "key": "yolov8m-marine-trash",
        "name": "Marine Trash Detector (YOLOv8m)",
        "version": "yolov8m-marine-best-v1",
        "architecture": "Ultralytics YOLOv8m",
        "repo_id": "Krishna-Jaiswal/yolov8m-marine-trash",
        "filename": "yolov8m_marine_best.pt",
        "license": "MIT",
        "source_url": "https://huggingface.co/Krishna-Jaiswal/yolov8m-marine-trash",
        "training_data": "Underwater marine trash and plastic debris dataset",
        "expected_size_mb": 52.3,
    },
    "lost-objects-yolov8n": {
        "key": "lost-objects-yolov8n",
        "name": "AquaVision Lost Objects Recovery (YOLOv8n)",
        "version": "lost-objects-v1",
        "architecture": "Ultralytics YOLOv8n",
        "repo_id": "local/datasets-lost-objects",
        "filename": "lost_objects_custom.pt",
        "license": "CC-BY-4.0",
        "source_url": "https://huggingface.co/datasets/bzcasper/ai-tool-pool-jewelry-vision",
        "training_data": "datasets/lost_objects (14 lost-object classes: ring, chains, watch, key, smartphone, coin, etc.)",
        "expected_size_mb": 6.2,
    },
}

DEFAULT_MODEL_KEY = os.getenv("AQUAVISION_MODEL_KEY", "mbari-fathomnet-yolov8x")
CUSTOM_MODEL_PATH = os.getenv("AQUAVISION_MODEL_PATH", "")


def ensure_directories() -> None:
    """Create required storage, data, and weights directories safely."""
    for directory in (
        UPLOADS_IMAGES_DIR,
        UPLOADS_VIDEOS_DIR,
        PROCESSED_IMAGES_DIR,
        PROCESSED_VIDEOS_DIR,
        ENHANCED_IMAGES_DIR,
        LOST_OBJECT_DIR,
        EXPORTS_DIR,
        DATA_DIR,
        WEIGHTS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
