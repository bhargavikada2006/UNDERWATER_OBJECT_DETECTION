from __future__ import annotations

import logging
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from app.core.config import (
    BACKEND_DIR,
    CUSTOM_MODEL_PATH,
    DEFAULT_MODEL_KEY,
    MODEL_CATALOG,
    WEIGHTS_DIR,
)
from app.schemas.common import ModelCatalogEntry, ModelStatusResponse
from app.services.object_refiner import (
    VALUABLE_REFINED_CLASSES,
    WASTE_REFINED_CLASSES,
    clip_object_refiner,
)
from app.services.taxonomy import build_taxonomy_coverage, map_class_to_category

logger = logging.getLogger("aquavision.model")


@dataclass
class RawDetection:
    class_id: int
    class_name: str
    category: str
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float


@dataclass
class InferenceOutput:
    detections: List[RawDetection]
    inference_time_ms: float
    model_name: str
    model_version: str
    device: str


class BaseUnderwaterModelAdapter(ABC):
    """Pluggable adapter interface so weights or detector backends can be swapped cleanly."""

    @abstractmethod
    def load(self, weights_path: Path) -> None:
        ...

    @abstractmethod
    def is_loaded(self) -> bool:
        ...

    @abstractmethod
    def predict(
        self,
        image_bgr: np.ndarray,
        confidence_threshold: float,
        iou_threshold: float,
    ) -> InferenceOutput:
        ...

    @abstractmethod
    def get_supported_classes(self) -> Dict[int, str]:
        ...


def _box_iou(a: RawDetection, b: RawDetection) -> float:
    ix1, iy1 = max(a.x1, b.x1), max(a.y1, b.y1)
    ix2, iy2 = min(a.x2, b.x2), min(a.y2, b.y2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0:
        return 0.0
    area_a = max(1.0, (a.x2 - a.x1) * (a.y2 - a.y1))
    area_b = max(1.0, (b.x2 - b.x1) * (b.y2 - b.y1))
    return inter / max(area_a + area_b - inter, 1.0)


class UltralyticsUnderwaterAdapter(BaseUnderwaterModelAdapter):
    """Ultralytics YOLO-compatible adapter supporting CPU and CUDA inference."""

    def __init__(self, model_name: str, model_version: str) -> None:
        self.model_name = model_name
        self.model_version = model_version
        self._model: Any = None
        self._aux_lost_model: Any = None
        self._aux_class_map: Dict[int, str] = {}
        self._device: str = "cpu"
        self._cuda_available: bool = False
        self._class_map: Dict[int, str] = {}
        self._weights_path: Optional[Path] = None
        self._predict_lock = threading.Lock()

    def load(self, weights_path: Path, preferred_device: str = "auto") -> None:
        import torch
        from ultralytics import YOLO

        if not weights_path.exists() or not weights_path.is_file():
            raise FileNotFoundError(f"Model weights not found at: {weights_path}")

        self._cuda_available = bool(torch.cuda.is_available())
        req_dev = (preferred_device or "auto").strip().lower()
        if req_dev == "cuda:0" and not self._cuda_available:
            raise ValueError("Unsupported device 'cuda:0' — CUDA GPU is not available on this host.")
        if req_dev not in {"auto", "cpu", "cuda:0"}:
            raise ValueError(f"Unsupported device selection '{preferred_device}'. Allowed: auto, cpu, cuda:0.")

        self._device = "cuda:0" if (req_dev == "cuda:0" or (req_dev == "auto" and self._cuda_available)) else "cpu"
        model = YOLO(str(weights_path))
        names = getattr(model, "names", None) or {}
        if isinstance(names, list):
            self._class_map = {idx: str(name) for idx, name in enumerate(names)}
        elif isinstance(names, dict):
            self._class_map = {int(k): str(v) for k, v in names.items()}
        else:
            self._class_map = {}

        self._model = model
        self._weights_path = weights_path

        # Load dataset-trained Lost Objects auxiliary YOLO weights when available
        self._aux_lost_model = None
        self._aux_class_map = {}
        aux_path = WEIGHTS_DIR / "lost_objects_custom.pt"
        if aux_path.exists() and aux_path.resolve() != weights_path.resolve():
            try:
                aux_model = YOLO(str(aux_path))
                aux_names = getattr(aux_model, "names", None) or {}
                if isinstance(aux_names, list):
                    self._aux_class_map = {idx: str(name) for idx, name in enumerate(aux_names)}
                elif isinstance(aux_names, dict):
                    self._aux_class_map = {int(k): str(v) for k, v in aux_names.items()}
                self._aux_lost_model = aux_model
                logger.info(
                    "Loaded dataset auxiliary Lost Objects YOLO (%s) with %d classes.",
                    aux_path.name,
                    len(self._aux_class_map),
                )
            except Exception as exc:
                logger.warning("Could not load auxiliary dataset model (%s): %s", aux_path.name, exc)

        logger.info(
            "Loaded model '%s' on device=%s with %d classes: %s",
            self.model_name,
            self._device,
            len(self._class_map),
            list(self._class_map.values()),
        )

    def is_loaded(self) -> bool:
        return self._model is not None

    def get_supported_classes(self) -> Dict[int, str]:
        return dict(self._class_map)

    @property
    def device(self) -> str:
        return self._device

    @property
    def cuda_available(self) -> bool:
        return self._cuda_available

    def predict(
        self,
        image_bgr: np.ndarray,
        confidence_threshold: float,
        iou_threshold: float,
    ) -> InferenceOutput:
        if self._model is None:
            raise RuntimeError("AI model weights are not loaded.")

        start = time.perf_counter()
        with self._predict_lock:
            results = self._model.predict(
                source=image_bgr,
                conf=confidence_threshold,
                iou=iou_threshold,
                device=self._device,
                verbose=False,
            )
        elapsed_ms = (time.perf_counter() - start) * 1000.0

        detections: List[RawDetection] = []
        if results:
            res = results[0]
            boxes = getattr(res, "boxes", None)
            if boxes is not None and len(boxes) > 0:
                xyxy_list = boxes.xyxy.cpu().tolist()
                conf_list = boxes.conf.cpu().tolist()
                cls_list = boxes.cls.cpu().tolist()
                for coords, conf, cls_idx_raw in zip(xyxy_list, conf_list, cls_list):
                    cls_id = int(cls_idx_raw)
                    cls_name = self._class_map.get(cls_id, f"class_{cls_id}")
                    detections.append(
                        RawDetection(
                            class_id=cls_id,
                            class_name=cls_name,
                            category=map_class_to_category(cls_name),
                            confidence=round(float(conf), 4),
                            x1=round(float(coords[0]), 2),
                            y1=round(float(coords[1]), 2),
                            x2=round(float(coords[2]), 2),
                            y2=round(float(coords[3]), 2),
                        )
                    )

        # Refine generic 'trash' / 'trash_*' predictions using CLIP ViT-B/32 + dataset visual prototypes
        generic_trash_names = {"trash", "trash_etc", "trash_metal", "trash_plastic", "trash_rubber", "trash_fabric", "trash_paper"}
        trash_indices = [i for i, d in enumerate(detections) if d.class_name.strip().lower() in generic_trash_names]
        if trash_indices:
            trash_boxes = [(detections[i].x1, detections[i].y1, detections[i].x2, detections[i].y2) for i in trash_indices]
            refined = clip_object_refiner.refine_trash_boxes(image_bgr, trash_boxes)
            for idx, outcome in zip(trash_indices, refined):
                if outcome is not None:
                    new_label, new_cat, _ = outcome
                    detections[idx].class_name = new_label
                    detections[idx].category = new_cat

        # Also run dataset-trained Lost Objects YOLO head to detect rings, chains, watches, keys, phones, coins, etc.
        if self._aux_lost_model is not None:
            aux_conf = max(confidence_threshold, 0.35)
            with self._predict_lock:
                aux_results = self._aux_lost_model.predict(
                    source=image_bgr,
                    conf=aux_conf,
                    iou=iou_threshold,
                    imgsz=320,
                    device=self._device,
                    verbose=False,
                )
            if aux_results:
                aux_boxes = getattr(aux_results[0], "boxes", None)
                if aux_boxes is not None and len(aux_boxes) > 0:
                    for coords, conf, cls_idx_raw in zip(
                        aux_boxes.xyxy.cpu().tolist(),
                        aux_boxes.conf.cpu().tolist(),
                        aux_boxes.cls.cpu().tolist(),
                    ):
                        cid = int(cls_idx_raw)
                        raw_lbl = self._aux_class_map.get(cid, f"class_{cid}").replace("_", " ").strip()
                        cand = RawDetection(
                            class_id=100 + cid,
                            class_name=raw_lbl,
                            category=map_class_to_category(raw_lbl),
                            confidence=round(float(conf), 4),
                            x1=round(float(coords[0]), 2),
                            y1=round(float(coords[1]), 2),
                            x2=round(float(coords[2]), 2),
                            y2=round(float(coords[3]), 2),
                        )
                        overlapping = [i for i, existing in enumerate(detections) if _box_iou(cand, existing) >= 0.45]
                        if not overlapping:
                            detections.append(cand)
                        else:
                            # Replace lower-confidence or generic/ambiguous overlaps with the dataset-trained lost-object class
                            replaced_any = False
                            for i in sorted(overlapping, reverse=True):
                                ex = detections[i]
                                if ex.confidence < cand.confidence or ex.class_name.lower() in generic_trash_names | {"rov", "animal_misc", "animal_etc"}:
                                    detections.pop(i)
                                    replaced_any = True
                            if replaced_any:
                                detections.append(cand)

        return InferenceOutput(
            detections=detections,
            inference_time_ms=round(elapsed_ms, 2),
            model_name=self.model_name,
            model_version=self.model_version,
            device=self._device,
        )


class ModelManager:
    """Thread-safe singleton managing active underwater model loading, switching, and downloads."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._adapter: Optional[UltralyticsUnderwaterAdapter] = None
        self._active_key: str = DEFAULT_MODEL_KEY
        self._custom_path: str = CUSTOM_MODEL_PATH
        self._preferred_device: str = "auto"
        self._unavailable_reason: Optional[str] = None
        self._last_inference_ms: Optional[float] = None
        self._inference_time_sum_ms: float = 0.0
        self._total_inferences: int = 0
        self._cuda_available: bool = False
        try:
            import torch
            self._cuda_available = bool(torch.cuda.is_available())
        except Exception:
            self._cuda_available = False

    def _resolve_model_metadata(self, model_key: str, custom_weights_path: str = "") -> Dict[str, Any]:
        if custom_weights_path.strip():
            custom = Path(custom_weights_path.strip()).expanduser()
            if not custom.is_absolute():
                custom = WEIGHTS_DIR / custom
            return {
                "key": "custom",
                "name": f"Custom Underwater Model ({custom.name})",
                "version": custom.stem,
                "architecture": "Custom YOLO (.pt/.onnx)",
                "license": "User-supplied",
                "source_url": "",
                "weights_path": custom.resolve(),
            }

        entry = MODEL_CATALOG.get(model_key) or MODEL_CATALOG[DEFAULT_MODEL_KEY]
        return {
            **entry,
            "weights_path": (WEIGHTS_DIR / entry["filename"]).resolve(),
        }

    def initialize(
        self,
        model_key: str | None = None,
        custom_weights_path: str = "",
        preferred_device: str | None = None,
    ) -> ModelStatusResponse:
        with self._lock:
            self._active_key = model_key or DEFAULT_MODEL_KEY
            self._custom_path = custom_weights_path or ""
            if preferred_device is not None:
                self._preferred_device = preferred_device.strip().lower() or "auto"
            meta = self._resolve_model_metadata(self._active_key, self._custom_path)
            weights_path: Path = meta["weights_path"]

            if not weights_path.exists():
                self._adapter = None
                self._unavailable_reason = (
                    f"Weights file '{weights_path.name}' is not installed at {weights_path}. "
                    "Use the Download Weights action or run `python backend/scripts/download_weights.py`."
                )
                return self.get_status()

            try:
                adapter = UltralyticsUnderwaterAdapter(
                    model_name=meta["name"],
                    model_version=meta["version"],
                )
                adapter.load(weights_path, preferred_device=self._preferred_device)
                self._adapter = adapter
                self._unavailable_reason = None
            except Exception as exc:
                logger.exception("Failed to load weights from %s", weights_path)
                self._adapter = None
                self._unavailable_reason = f"Failed to load model weights: {exc}"

            return self.get_status()

    def reload(self) -> ModelStatusResponse:
        with self._lock:
            return self.initialize(
                model_key=self._active_key,
                custom_weights_path=self._custom_path,
                preferred_device=self._preferred_device,
            )

    def run_health_check(self) -> Dict[str, Any]:
        with self._lock:
            if self._adapter is None or not self._adapter.is_loaded():
                return {
                    "healthy": False,
                    "status": "unavailable",
                    "device": self._preferred_device if self._preferred_device != "auto" else ("cuda:0" if self._cuda_available else "cpu"),
                    "latency_ms": 0.0,
                    "error": self._unavailable_reason or "AI model weights are not loaded.",
                }
            try:
                probe = np.zeros((64, 64, 3), dtype=np.uint8)
                out = self.predict(probe, confidence_threshold=0.5, iou_threshold=0.45)
                return {
                    "healthy": True,
                    "status": "ready",
                    "device": out.device,
                    "latency_ms": out.inference_time_ms,
                    "model_name": out.model_name,
                    "model_version": out.model_version,
                    "error": None,
                }
            except Exception as exc:
                return {
                    "healthy": False,
                    "status": "error",
                    "device": self._adapter.device,
                    "latency_ms": 0.0,
                    "error": f"Model health check failed: {exc}",
                }

    def download_catalog_weights(self, model_key: str | None = None) -> ModelStatusResponse:
        with self._lock:
            target_key = model_key or self._active_key
            if target_key not in MODEL_CATALOG:
                raise ValueError(f"Unknown model key '{target_key}'.")

            entry = MODEL_CATALOG[target_key]
            WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
            target_file = (WEIGHTS_DIR / entry["filename"]).resolve()

            if not target_file.exists():
                from huggingface_hub import hf_hub_download

                logger.info("Downloading %s/%s to %s", entry["repo_id"], entry["filename"], WEIGHTS_DIR)
                hf_hub_download(
                    repo_id=entry["repo_id"],
                    filename=entry["filename"],
                    local_dir=str(WEIGHTS_DIR),
                )

            return self.initialize(model_key=target_key, custom_weights_path="")

    def predict(
        self,
        image_bgr: np.ndarray,
        confidence_threshold: float,
        iou_threshold: float,
    ) -> InferenceOutput:
        with self._lock:
            if self._adapter is None or not self._adapter.is_loaded():
                raise RuntimeError(self._unavailable_reason or "AI model is not loaded.")
            out = self._adapter.predict(
                image_bgr=image_bgr,
                confidence_threshold=confidence_threshold,
                iou_threshold=iou_threshold,
            )
            self._last_inference_ms = out.inference_time_ms
            self._total_inferences += 1
            self._inference_time_sum_ms += float(out.inference_time_ms)
            return out

    @staticmethod
    def _safe_display_weights_path(path: Path) -> str:
        try:
            rel = path.resolve().relative_to(BACKEND_DIR.resolve())
            return f"backend/{rel.as_posix()}"
        except Exception:
            return path.name

    def get_status(self) -> ModelStatusResponse:
        with self._lock:
            meta = self._resolve_model_metadata(self._active_key, self._custom_path)
            weights_path: Path = meta["weights_path"]
            loaded = self._adapter is not None and self._adapter.is_loaded()
            class_map = self._adapter.get_supported_classes() if loaded and self._adapter else {}
            supported_classes = [class_map[k] for k in sorted(class_map.keys())]
            device = self._adapter.device if loaded and self._adapter else ("cuda:0" if self._cuda_available else "cpu")

            catalog_entries = [
                ModelCatalogEntry(
                    key=entry["key"],
                    name=entry["name"],
                    version=entry["version"],
                    architecture=entry["architecture"],
                    repo_id=entry["repo_id"],
                    filename=entry["filename"],
                    license=entry["license"],
                    source_url=entry["source_url"],
                    training_data=entry["training_data"],
                    expected_size_mb=entry["expected_size_mb"],
                    weights_present=(WEIGHTS_DIR / entry["filename"]).exists(),
                    weights_path=self._safe_display_weights_path(WEIGHTS_DIR / entry["filename"]),
                )
                for entry in MODEL_CATALOG.values()
            ]

            instructions = []
            if not loaded:
                instructions = [
                    "Click 'Download Underwater Model Weights' in the UI or Settings page to fetch the verified HuggingFace weights.",
                    "Or run in terminal: python backend/scripts/download_weights.py",
                    "Or place custom YOLO .pt weights inside backend/weights and select them in Settings.",
                ]

            return ModelStatusResponse(
                status="ready" if loaded else "unavailable",
                loaded=loaded,
                active_model_key=meta["key"],
                model_name=meta["name"],
                model_version=meta["version"],
                architecture=meta["architecture"],
                license=meta["license"],
                source_url=meta["source_url"],
                device=device,
                preferred_device=self._preferred_device,
                cuda_available=self._cuda_available,
                weights_path=self._safe_display_weights_path(weights_path),
                weights_exists=weights_path.exists(),
                last_inference_ms=self._last_inference_ms,
                avg_inference_ms=round(self._inference_time_sum_ms / self._total_inferences, 2) if self._total_inferences else None,
                total_inferences=self._total_inferences,
                supported_classes=supported_classes,
                recognized_valuable_classes=(
                    list(VALUABLE_REFINED_CLASSES) if loaded and clip_object_refiner.is_available() else []
                ),
                recognized_waste_classes=(
                    list(WASTE_REFINED_CLASSES) if loaded and clip_object_refiner.is_available() else []
                ),
                class_id_map=class_map,
                taxonomy_coverage=build_taxonomy_coverage(
                    [
                        *supported_classes,
                        *(VALUABLE_REFINED_CLASSES if loaded and clip_object_refiner.is_available() else []),
                        *(WASTE_REFINED_CLASSES if loaded and clip_object_refiner.is_available() else []),
                    ]
                ),
                unavailable_reason=None if loaded else (self._unavailable_reason or "Model weights not loaded."),
                setup_instructions=instructions,
                catalog=catalog_entries,
            )


model_manager = ModelManager()
