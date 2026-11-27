from __future__ import annotations

import csv
import html
import io
import json
import logging
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.core.config import (
    ALLOWED_IMAGE_EXTENSIONS,
    ALLOWED_VIDEO_EXTENSIONS,
    DEFAULT_MAX_VIDEO_FRAMES,
    LOST_OBJECT_DIR,
)
from app.core.security import ensure_within_directory, resolve_storage_path, to_storage_relative
from app.db.database import SessionLocal
from app.db.models import LostObjectAnalysisRecord, LostObjectDetectionItem
from app.schemas.lost_object import (
    LostObjectCapabilitiesResponse,
    LostObjectCatalogEntry,
    LostObjectDetectionOut,
    LostObjectHistoryItem,
    LostObjectJobStatusResponse,
    LostObjectResultResponse,
    LostObjectTimelineEventOut,
    LostObjectTrackSummaryOut,
)
from app.services.analytics_service import media_url
from app.services.image_processor import clamp_detection_to_frame, enhance_underwater_image, load_image_bgr
from app.services.model_adapter import RawDetection, model_manager
from app.services.object_refiner import clip_object_refiner
from app.services.taxonomy import map_class_to_category
from app.services.tracker import UnderwaterMultiObjectTracker

logger = logging.getLogger("aquavision.lost_object")
MIN_FREE_DISK_BYTES = 100 * 1024 * 1024
MAX_LOST_OBJECT_VIDEO_DURATION_SEC = 600.0
MAX_EVIDENCE_FRAMES_TO_SAVE = 60


# Predefined underwater & lost-item targets requested by users.
# Mapping strictly reflects what active model classes or custom trained weights can actually detect.
PREDEFINED_TARGET_DEFS: List[Tuple[str, str, List[str]]] = [
    ("trash_debris", "Trash / Dropped Debris", ["trash", "debris", "plastic", "waste", "bottle", "can", "bag", "garbage"]),
    ("rov_drone", "Underwater Drone / ROV", ["rov", "drone", "submersible", "robot", "camera rig"]),
    ("shells", "Shell / Pearl Shell", ["shells", "shell", "clam", "oyster", "conch"]),
    ("gold_chain", "Gold Chain", ["gold chain", "chain", "gold necklace"]),
    ("silver_chain", "Silver Chain", ["silver chain", "silver necklace"]),
    ("ring", "Ring", ["ring", "gold ring", "silver ring", "wedding ring"]),
    ("bracelet", "Bracelet", ["bracelet", "bangle", "wristband"]),
    ("necklace", "Necklace / Pendant", ["necklace", "pendant", "locket", "jewelry", "jewellery"]),
    ("watch", "Watch", ["watch", "wristwatch", "smartwatch"]),
    ("earrings", "Earrings", ["earrings", "earring", "stud"]),
    ("key", "Key / Keychain", ["key", "keys", "keychain", "car key"]),
    ("smartphone", "Smartphone", ["smartphone", "phone", "cell phone", "mobile phone", "iphone"]),
    ("wallet", "Wallet", ["wallet", "purse", "cardholder"]),
    ("sunglasses", "Sunglasses", ["sunglasses", "glasses", "eyewear", "goggles"]),
    ("camera", "Camera / Action Cam", ["camera", "gopro", "action camera"]),
    ("metal_object", "Metal Object", ["metal object", "metal", "metallic object"]),
    ("coin", "Coin", ["coin", "coins", "medallion"]),
    ("other", "Other Custom Target", ["other", "custom"]),
]


def format_timestamp(seconds: float) -> str:
    secs = max(0.0, float(seconds))
    hrs = int(secs // 3600)
    rem = secs - hrs * 3600
    mins = int(rem // 60)
    s = rem - mins * 60
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{int(s):02d}"
    return f"{mins:02d}:{s:05.2f}" if s < 10 else f"{mins:02d}:{int(s):02d}"


def _normalize_text(text: str) -> str:
    return " ".join(text.strip().lower().replace("_", " ").replace("-", " ").split())


def resolve_target_match(
    target_object: str,
    supported_classes: List[str],
    has_reference_image: bool,
) -> Tuple[Optional[List[str]], str, str]:
    """
    Determine whether the user's target can be searched using active YOLO weights,
    or via uploaded reference-image visual similarity matching.

    Returns (matched_yolo_classes | None, detection_mode, clean_target_label).
    Never invents class mappings for unsupported personal jewelry/electronics without a custom model or reference image.
    """
    raw = (target_object or "").strip()
    norm = _normalize_text(raw)
    if not norm:
        raise ValueError("Please select or enter a target object to search for.")

    supported_norm: Dict[str, str] = {_normalize_text(c): c for c in supported_classes}

    # 1. Exact or token-level match against currently loaded YOLO weights
    matched: List[str] = []
    if norm in supported_norm:
        matched.append(supported_norm[norm])
    else:
        for def_key, def_label, aliases in PREDEFINED_TARGET_DEFS:
            if norm == _normalize_text(def_key) or norm == _normalize_text(def_label) or norm in [_normalize_text(a) for a in aliases]:
                raw = def_label
                for candidate in [def_key, def_label, *aliases]:
                    c_norm = _normalize_text(candidate)
                    if c_norm in supported_norm and supported_norm[c_norm] not in matched:
                        matched.append(supported_norm[c_norm])
                break

    # Also support substring match for custom class phrases like "my small phone" when custom weights include "cell phone"/"phone"
    if not matched:
        for s_norm, orig_cls in supported_norm.items():
            if len(s_norm) >= 3 and (s_norm in norm or norm in s_norm):
                matched.append(orig_cls)

    if matched:
        return matched, "yolo_target", raw

    if has_reference_image:
        return None, "reference_visual_match", raw

    if clip_object_refiner.is_available() and supported_classes:
        return None, "open_vocab_clip", raw

    return None, "unsupported_target", raw


def build_capabilities_response(max_video_mb: int) -> LostObjectCapabilitiesResponse:
    status = model_manager.get_status()
    supported = list(status.supported_classes)
    open_vocab_ready = bool(status.loaded and clip_object_refiner.is_available())
    predefined: List[LostObjectCatalogEntry] = []

    for key, label, aliases in PREDEFINED_TARGET_DEFS:
        matched_list, mode, _ = resolve_target_match(label, supported, has_reference_image=False)
        is_yolo = bool(matched_list and mode == "yolo_target")
        is_supported = is_yolo or open_vocab_ready
        note = (
            f"Directly supported via active model class '{matched_list[0]}'."
            if is_yolo and matched_list
            else (
                "Supported via OpenCLIP ViT-B/32 + YOLO object recognition (or upload a Reference Photo)."
                if open_vocab_ready
                else "Not in active MBARI underwater weights; upload a reference image or load custom YOLO weights."
            )
        )
        predefined.append(
            LostObjectCatalogEntry(
                key=key,
                label=label,
                aliases=aliases,
                supported_by_active_model=is_supported,
                matched_model_class=matched_list[0] if is_yolo and matched_list else None,
                requires_reference_or_custom=not is_supported,
                support_note=note,
            )
        )

    # Append any remaining active model classes not already covered
    covered = {p.matched_model_class for p in predefined if p.matched_model_class}
    for cls_name in supported:
        if cls_name not in covered:
            predefined.append(
                LostObjectCatalogEntry(
                    key=_normalize_text(cls_name).replace(" ", "_"),
                    label=cls_name.replace("_", " ").title(),
                    aliases=[cls_name],
                    supported_by_active_model=True,
                    matched_model_class=cls_name,
                    requires_reference_or_custom=False,
                    support_note=f"Supported by active model class '{cls_name}'.",
                )
            )

    return LostObjectCapabilitiesResponse(
        active_model_name=status.model_name,
        active_model_version=status.model_version,
        model_loaded=status.loaded,
        device=status.device,
        supported_model_classes=supported,
        supports_reference_image_matching=True,
        supports_open_vocabulary=open_vocab_ready,
        open_vocabulary_note=(
            "OpenCLIP ViT-B/32 semantic object recognition is active alongside YOLO proposals—valuable objects "
            "(rings, chains, watches, phones, coins) and specific waste types are labeled individually."
            if open_vocab_ready
            else "Open-vocabulary CLIP weights unavailable; use YOLO classes or upload a Reference Image."
        ),
        allowed_video_extensions=sorted(ALLOWED_VIDEO_EXTENSIONS),
        allowed_image_extensions=sorted(ALLOWED_IMAGE_EXTENSIONS),
        max_video_upload_mb=max_video_mb,
        max_video_frames=DEFAULT_MAX_VIDEO_FRAMES,
        predefined_targets=predefined,
    )


class ReferenceVisualMatcher:
    """
    Real OpenCV multi-scale visual similarity detector for user-provided reference photos.
    Combines multi-scale normalized cross-correlation (TM_CCOEFF_NORMED), HSV 2D color histogram
    similarity, and ORB descriptor agreement to locate visual matches without fabricating hits.
    """

    def __init__(self, ref_bgr: np.ndarray, target_label: str) -> None:
        self.target_label = target_label
        self.ref_bgr = self._tight_reference_crop(ref_bgr)
        self.ref_gray = cv2.cvtColor(self.ref_bgr, cv2.COLOR_BGR2GRAY)
        self.ref_hsv = cv2.cvtColor(self.ref_bgr, cv2.COLOR_BGR2HSV)
        self.ref_hist = self._calc_hsv_hist(self.ref_hsv)
        self.orb = cv2.ORB_create(nfeatures=250)
        _, self.ref_desc = self.orb.detectAndCompute(self.ref_gray, None)

    @staticmethod
    def _tight_reference_crop(img: np.ndarray) -> np.ndarray:
        h, w = img.shape[:2]
        if max(h, w) > 256:
            scale = 256.0 / max(h, w)
            img = cv2.resize(img, (max(24, int(w * scale)), max(24, int(h * scale))), interpolation=cv2.INTER_AREA)
        return img

    @staticmethod
    def _calc_hsv_hist(hsv_img: np.ndarray) -> np.ndarray:
        hist = cv2.calcHist([hsv_img], [0, 1], None, [18, 16], [0, 180, 0, 256])
        cv2.normalize(hist, hist, alpha=0.0, beta=1.0, norm_type=cv2.NORM_MINMAX)
        return hist

    @staticmethod
    def _nms_boxes(cands: List[Tuple[float, float, float, float, float]], iou_thr: float = 0.35) -> List[Tuple[float, float, float, float, float]]:
        ordered = sorted(cands, key=lambda c: c[4], reverse=True)
        kept: List[Tuple[float, float, float, float, float]] = []
        for cand in ordered:
            ax1, ay1, ax2, ay2, _ = cand
            overlap = False
            for kx1, ky1, kx2, ky2, _ in kept:
                ix1, iy1 = max(ax1, kx1), max(ay1, ky1)
                ix2, iy2 = min(ax2, kx2), min(ay2, ky2)
                inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
                if inter <= 0:
                    continue
                area_a = (ax2 - ax1) * (ay2 - ay1)
                area_k = (kx2 - kx1) * (ky2 - ky1)
                union = max(area_a + area_k - inter, 1.0)
                if inter / union > iou_thr:
                    overlap = True
                    break
            if not overlap:
                kept.append(cand)
        return kept

    def match_frame(self, frame_bgr: np.ndarray, min_confidence: float) -> List[Tuple[RawDetection, float]]:
        fh, fw = frame_bgr.shape[:2]
        rh, rw = self.ref_gray.shape[:2]
        if fh < 24 or fw < 24 or rh < 8 or rw < 8:
            return []

        frame_gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        aspect = rw / max(float(rh), 1.0)
        min_dim = min(fh, fw)
        raw_cands: List[Tuple[float, float, float, float, float]] = []

        # Evaluate realistic underwater target scales (10% to 55% of frame minor dimension)
        for frac in (0.12, 0.20, 0.32, 0.48):
            th = int(min_dim * frac)
            tw = int(th * aspect)
            if th < 20 or tw < 20 or th >= int(fh * 0.85) or tw >= int(fw * 0.85):
                continue
            tmpl = cv2.resize(self.ref_gray, (tw, th), interpolation=cv2.INTER_AREA)
            res = cv2.matchTemplate(frame_gray, tmpl, cv2.TM_CCOEFF_NORMED)
            # Extract up to top-2 peaks per scale above base correlation floor
            _, max_val, _, max_loc = cv2.minMaxLoc(res)
            if max_val >= 0.38:
                x1, y1 = float(max_loc[0]), float(max_loc[1])
                raw_cands.append((x1, y1, x1 + tw, y1 + th, float(max_val)))

        deduped = self._nms_boxes(raw_cands, iou_thr=0.35)
        results: List[Tuple[RawDetection, float]] = []
        bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True) if self.ref_desc is not None else None
        effective_min = max(float(min_confidence), 0.52)

        for x1, y1, x2, y2, ncc_score in deduped[:4]:
            xi1, yi1 = max(0, int(x1)), max(0, int(y1))
            xi2, yi2 = min(fw, int(x2)), min(fh, int(y2))
            if xi2 - xi1 < 12 or yi2 - yi1 < 12:
                continue
            patch_bgr = frame_bgr[yi1:yi2, xi1:xi2]
            patch_hsv = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2HSV)
            patch_hist = self._calc_hsv_hist(patch_hsv)
            bhatt_dist = float(cv2.compareHist(self.ref_hist, patch_hist, cv2.HISTCMP_BHATTACHARYYA))
            hist_sim = max(0.0, min(1.0, 1.0 - bhatt_dist))

            orb_bonus = 0.0
            if bf is not None and self.ref_desc is not None and len(self.ref_desc) >= 6:
                patch_gray = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2GRAY)
                _, patch_desc = self.orb.detectAndCompute(patch_gray, None)
                if patch_desc is not None and len(patch_desc) >= 6:
                    matches = [m for m in bf.match(self.ref_desc, patch_desc) if m.distance < 48.0]
                    ratio = min(1.0, len(matches) / max(10.0, float(min(len(self.ref_desc), 40))))
                    orb_bonus = 0.14 * ratio

            similarity = max(0.0, min(0.99, 0.56 * max(0.0, ncc_score) + 0.44 * hist_sim + orb_bonus))
            if similarity < effective_min:
                continue

            det = RawDetection(
                class_id=999,
                class_name=self.target_label,
                category="Reference Match",
                confidence=round(similarity, 4),
                x1=float(xi1),
                y1=float(yi1),
                x2=float(xi2),
                y2=float(yi2),
            )
            results.append((det, round(similarity, 4)))

        return results


def _draw_evidence_frame(
    frame_bgr: np.ndarray,
    det: RawDetection,
    target_label: str,
    timestamp_formatted: str,
    track_id: Optional[int],
) -> Tuple[np.ndarray, np.ndarray]:
    """Render unmistakable cyan/amber underwater highlight box + target callout + crop image."""
    h, w = frame_bgr.shape[:2]
    canvas = frame_bgr.copy()
    x1, y1, x2, y2 = int(round(det.x1)), int(round(det.y1)), int(round(det.x2)), int(round(det.y2))
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(w - 1, max(x1 + 2, x2)), min(h - 1, max(y1 + 2, y2))

    box_color = (255, 213, 0)  # Bright Aqua Cyan #00D5FF in BGR
    accent_color = (71, 181, 255)  # Warm Amber #FFB547 in BGR

    # Translucent box interior + thick crisp border + subtle target reticle circle
    overlay = canvas.copy()
    cv2.rectangle(overlay, (x1, y1), (x2, y2), box_color, -1)
    cv2.addWeighted(overlay, 0.12, canvas, 0.88, 0, canvas)
    cv2.rectangle(canvas, (x1, y1), (x2, y2), box_color, max(2, w // 320))

    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    rad = max(10, int(0.55 * max(x2 - x1, y2 - y1)))
    cv2.circle(canvas, (cx, cy), min(rad, max(w, h) // 2), accent_color, 1, cv2.LINE_AA)

    label = f"{target_label.upper()} | {det.confidence * 100:.1f}% | {timestamp_formatted}"
    if track_id is not None and track_id > 0:
        label = f"#{track_id} {label}"
    (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
    ly1 = max(0, y1 - th - 10)
    cv2.rectangle(canvas, (x1, ly1), (min(w - 1, x1 + tw + 12), ly1 + th + 10), (34, 21, 6), -1)
    cv2.rectangle(canvas, (x1, ly1), (min(w - 1, x1 + tw + 12), ly1 + th + 10), box_color, 1)
    cv2.putText(canvas, label, (x1 + 6, ly1 + th + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.55, box_color, 2, cv2.LINE_AA)

    # Padded high-clarity object crop
    pad_x = max(14, int((x2 - x1) * 0.25))
    pad_y = max(14, int((y2 - y1) * 0.25))
    cx1, cy1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
    cx2, cy2 = min(w, x2 + pad_x), min(h, y2 + pad_y)
    crop = frame_bgr[cy1:cy2, cx1:cx2].copy()
    return canvas, crop


def _frame_sharpness(frame_bgr: np.ndarray, box: Tuple[int, int, int, int]) -> float:
    x1, y1, x2, y2 = box
    h, w = frame_bgr.shape[:2]
    roi = frame_bgr[max(0, y1) : min(h, y2), max(0, x1) : min(w, x2)]
    if roi.size < 16:
        roi = frame_bgr
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    return round(float(cv2.Laplacian(gray, cv2.CV_32F).var()), 2)


def _quality_label(sharpness: float, confidence: float) -> str:
    if sharpness >= 85.0 and confidence >= 0.55:
        return "High Quality"
    if sharpness >= 35.0 and confidence >= 0.35:
        return "Moderate Quality"
    return "Low / Blurry"


@dataclass
class _LostJobRuntime:
    analysis_id: str
    eta_seconds: Optional[float] = None
    cancel_event: threading.Event = field(default_factory=threading.Event)


class LostObjectJobManager:
    """Asynchronous underwater video recovery analyzer with cancellation, tracking, ranking, and evidence capture."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: Dict[str, _LostJobRuntime] = {}

    def get_eta(self, analysis_id: str) -> Optional[float]:
        with self._lock:
            rt = self._jobs.get(analysis_id)
            return rt.eta_seconds if rt else None

    def cancel_job(self, db: Session, analysis_id: str) -> Optional[LostObjectAnalysisRecord]:
        with self._lock:
            rt = self._jobs.get(analysis_id)
            if rt:
                rt.cancel_event.set()
        rec = db.query(LostObjectAnalysisRecord).filter(LostObjectAnalysisRecord.id == analysis_id).first()
        if rec and rec.status in {"queued", "validating", "processing"}:
            rec.status = "cancelled"
            rec.current_stage = "Cancelled by user"
            db.commit()
            db.refresh(rec)
        return rec

    def _transcode_video_for_browser(self, src_path: Path, dst_path: Path) -> Path:
        try:
            import imageio_ffmpeg

            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
            cmd = [
                ffmpeg_exe,
                "-y",
                "-i",
                str(src_path),
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(dst_path),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if proc.returncode == 0 and dst_path.exists() and dst_path.stat().st_size > 0:
                src_path.unlink(missing_ok=True)
                return dst_path
        except Exception as exc:
            logger.warning("Browser MP4 transcode skipped (%s); serving original video file.", exc)
        return src_path

    def start_analysis(
        self,
        db: Session,
        *,
        video_path: Path,
        video_filename: str,
        video_size_bytes: int,
        media_type: str = "video",
        target_name: str,
        target_category: str,
        target_description: Optional[str],
        detection_mode: str,
        matched_yolo_classes: Optional[List[str]],
        reference_image_path: Optional[Path],
        confidence_threshold: float,
        frame_stride: Optional[int],
        enhance: bool,
        high_res_refine: bool,
    ) -> LostObjectAnalysisRecord:
        LOST_OBJECT_DIR.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(LOST_OBJECT_DIR).free < MIN_FREE_DISK_BYTES:
            raise OSError("Insufficient disk space available for Lost Object Finder analysis.")

        analysis_id = str(uuid.uuid4())
        job_dir = ensure_within_directory(LOST_OBJECT_DIR / analysis_id, LOST_OBJECT_DIR)
        job_dir.mkdir(parents=True, exist_ok=True)

        if media_type == "image":
            try:
                img = load_image_bgr(video_path)
            except Exception as exc:
                shutil.rmtree(job_dir, ignore_errors=True)
                raise ValueError("Uploaded image could not be decoded. Please upload a valid JPG, PNG, or WEBP file.") from exc
            height, width = img.shape[:2]
            if width < 16 or height < 16:
                shutil.rmtree(job_dir, ignore_errors=True)
                raise ValueError(f"Image reported invalid dimensions ({width}x{height} px).")
            fps = 1.0
            total_frames = 1
            est_duration = 0.0
            chosen_stride = 1
            init_stage = "Validating image"
        else:
            # Quick header validation on upload before queuing background task
            cap = cv2.VideoCapture(str(video_path))
            if not cap.isOpened():
                shutil.rmtree(job_dir, ignore_errors=True)
                raise ValueError("Uploaded video could not be decoded. Please upload a valid MP4, MOV, AVI, MKV, or WEBM file.")
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
            if fps <= 0 or fps > 120:
                fps = 24.0
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            cap.release()

            if width < 16 or height < 16:
                shutil.rmtree(job_dir, ignore_errors=True)
                raise ValueError(f"Video reported invalid frame dimensions ({width}x{height} px).")

            est_duration = (total_frames / fps) if total_frames > 0 else 0.0
            if est_duration > MAX_LOST_OBJECT_VIDEO_DURATION_SEC:
                shutil.rmtree(job_dir, ignore_errors=True)
                raise ValueError(
                    f"Video duration ({est_duration:.1f}s) exceeds maximum allowed limit of {int(MAX_LOST_OBJECT_VIDEO_DURATION_SEC)}s."
                )

            # Intelligent adaptive frame stride when caller leaves stride unset or 0
            if frame_stride is None or frame_stride <= 0:
                if est_duration <= 15.0:
                    chosen_stride = 2
                elif est_duration <= 60.0:
                    chosen_stride = 5
                else:
                    chosen_stride = max(6, int(round(fps * 0.5)))
            else:
                chosen_stride = max(1, min(60, int(frame_stride)))
            init_stage = "Validating video"

        status_info = model_manager.get_status()
        model_label = (
            f"Reference Visual Similarity ({status_info.model_name})"
            if detection_mode == "reference_visual_match"
            else status_info.model_name
        )

        rec = LostObjectAnalysisRecord(
            id=analysis_id,
            video_filename=video_filename,
            video_size_bytes=video_size_bytes,
            video_duration_sec=round(est_duration, 2),
            video_fps=round(fps, 2),
            width_px=width,
            height_px=height,
            target_name=target_name,
            target_category=target_category,
            target_description=target_description,
            detection_mode=detection_mode,
            model_name=model_label,
            model_version=status_info.model_version,
            enhance_applied=enhance,
            frame_stride=chosen_stride,
            confidence_threshold=confidence_threshold,
            video_file_path=to_storage_relative(video_path),
            reference_image_path=to_storage_relative(reference_image_path) if reference_image_path else None,
            status="queued",
            current_stage=init_stage,
            progress_pct=2.0,
            total_frames=1 if media_type == "image" else (min(total_frames, DEFAULT_MAX_VIDEO_FRAMES) if total_frames > 0 else 0),
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)

        rt = _LostJobRuntime(analysis_id=analysis_id)
        with self._lock:
            self._jobs[analysis_id] = rt

        thread = threading.Thread(
            target=self._run_worker,
            kwargs={
                "analysis_id": analysis_id,
                "video_path": video_path,
                "media_type": media_type,
                "job_dir": job_dir,
                "matched_yolo_classes": matched_yolo_classes,
                "reference_image_path": reference_image_path,
                "target_name": target_name,
                "detection_mode": detection_mode,
                "confidence_threshold": confidence_threshold,
                "frame_stride": chosen_stride,
                "enhance": enhance,
                "high_res_refine": high_res_refine,
                "rt": rt,
            },
            daemon=True,
        )
        thread.start()
        return rec

    def _update_db_progress(
        self,
        analysis_id: str,
        *,
        status: Optional[str] = None,
        stage: Optional[str] = None,
        progress_pct: Optional[float] = None,
        frames_analyzed: Optional[int] = None,
        eta_seconds: Optional[float] = None,
        rt: Optional[_LostJobRuntime] = None,
    ) -> None:
        if rt is not None:
            rt.eta_seconds = eta_seconds
        db = SessionLocal()
        try:
            rec = db.query(LostObjectAnalysisRecord).filter(LostObjectAnalysisRecord.id == analysis_id).first()
            if not rec:
                return
            if status is not None:
                rec.status = status
            if stage is not None:
                rec.current_stage = stage
            if progress_pct is not None:
                rec.progress_pct = round(progress_pct, 1)
            if frames_analyzed is not None:
                rec.frames_analyzed = frames_analyzed
            db.commit()
        finally:
            db.close()

    @staticmethod
    def _target_aliases(target_name: str) -> set[str]:
        norm_t = _normalize_text(target_name)
        aliases = {norm_t}
        for k, lbl, al in PREDEFINED_TARGET_DEFS:
            all_forms = [_normalize_text(x) for x in (k, lbl, *al)]
            if norm_t in all_forms:
                aliases.update(all_forms)
                break
        return {a for a in aliases if a}

    @classmethod
    def _detect_target_in_frame(
        cls,
        *,
        working: np.ndarray,
        width: int,
        height: int,
        detection_mode: str,
        target_name: str,
        target_classes_norm: set[str],
        confidence_threshold: float,
        ref_matcher: Optional[ReferenceVisualMatcher],
    ) -> List[Tuple[RawDetection, Optional[float]]]:
        if detection_mode == "reference_visual_match" and ref_matcher is not None:
            return [
                (clamp_detection_to_frame(d, width, height), sim)
                for d, sim in ref_matcher.match_frame(working, confidence_threshold)
            ]

        if detection_mode == "open_vocab_clip":
            out = model_manager.predict(
                image_bgr=working,
                confidence_threshold=min(confidence_threshold, 0.22),
                iou_threshold=0.45,
            )
            aliases = cls._target_aliases(target_name)
            hits: List[Tuple[RawDetection, Optional[float]]] = []
            remaining: List[RawDetection] = []
            for det in out.detections:
                clamped = clamp_detection_to_frame(det, width, height)
                det_norm = _normalize_text(clamped.class_name)
                if det_norm in aliases or any(a in det_norm or det_norm in a for a in aliases if len(a) >= 4):
                    if clamped.confidence >= confidence_threshold:
                        hits.append((clamped, None))
                else:
                    remaining.append(clamped)

            if remaining:
                boxes = [(d.x1, d.y1, d.x2, d.y2) for d in remaining]
                clip_scores = clip_object_refiner.score_boxes_for_custom_target(working, boxes, target_name)
                min_clip = max(confidence_threshold, 0.36)
                for det, c_score in zip(remaining, clip_scores):
                    if c_score >= min_clip:
                        blended = round(min(0.99, 0.45 * det.confidence + 0.55 * c_score), 4)
                        hits.append(
                            (
                                RawDetection(
                                    class_id=det.class_id,
                                    class_name=target_name,
                                    category=map_class_to_category(target_name),
                                    confidence=blended,
                                    x1=det.x1,
                                    y1=det.y1,
                                    x2=det.x2,
                                    y2=det.y2,
                                ),
                                c_score,
                            )
                        )
            return hits

        out = model_manager.predict(
            image_bgr=working,
            confidence_threshold=confidence_threshold,
            iou_threshold=0.45,
        )
        return [
            (clamp_detection_to_frame(det, width, height), None)
            for det in out.detections
            if _normalize_text(det.class_name) in target_classes_norm
        ]

    @staticmethod
    def _build_hit_entries(
        raw_hits: List[Tuple[RawDetection, Optional[float]]],
        working: np.ndarray,
        orig_frame: np.ndarray,
        frame_idx: int,
        ts_sec: float,
        ts_fmt: str,
        width: int,
        height: int,
        track_ids: Optional[List[int]] = None,
    ) -> List[Dict[str, Any]]:
        entries: List[Dict[str, Any]] = []
        tids = track_ids if track_ids is not None else [0] * len(raw_hits)
        for (det, sim_score), tid in zip(raw_hits, tids):
            area = max(0.0, (det.x2 - det.x1) * (det.y2 - det.y1))
            cov = round((area / max(width * height, 1)) * 100.0, 2)
            sharp = _frame_sharpness(working, (int(det.x1), int(det.y1), int(det.x2), int(det.y2)))
            sharp_norm = min(1.0, sharp / 200.0)
            size_norm = min(1.0, cov / 12.0)
            rank_score = round((0.62 * det.confidence + 0.23 * sharp_norm + 0.15 * size_norm) * 100.0, 2)
            entries.append(
                {
                    "frame_index": frame_idx,
                    "timestamp_sec": ts_sec,
                    "timestamp_formatted": ts_fmt,
                    "track_id": tid if tid > 0 else None,
                    "det": det,
                    "sim_score": sim_score,
                    "sharpness": sharp,
                    "ranking_score": rank_score,
                    "quality_label": _quality_label(sharp, det.confidence),
                    "area": round(area, 2),
                    "coverage_pct": cov,
                    "frame_bgr": working.copy(),
                    "orig_bgr": orig_frame.copy(),
                }
            )
        return entries

    def _run_worker(
        self,
        *,
        analysis_id: str,
        video_path: Path,
        media_type: str = "video",
        job_dir: Path,
        matched_yolo_classes: Optional[List[str]],
        reference_image_path: Optional[Path],
        target_name: str,
        detection_mode: str,
        confidence_threshold: float,
        frame_stride: int,
        enhance: bool,
        high_res_refine: bool,
        rt: _LostJobRuntime,
    ) -> None:
        t0 = time.perf_counter()
        cap: Optional[cv2.VideoCapture] = None
        try:
            ref_matcher: Optional[ReferenceVisualMatcher] = None
            if detection_mode == "reference_visual_match":
                if not reference_image_path or not reference_image_path.exists():
                    raise ValueError("Reference image missing for visual similarity search.")
                ref_bgr = load_image_bgr(reference_image_path)
                ref_matcher = ReferenceVisualMatcher(ref_bgr, target_name)

            target_classes_norm = {_normalize_text(c) for c in (matched_yolo_classes or [])}
            sampled_hits: List[Dict[str, Any]] = []
            track_summaries: List[Dict[str, Any]] = []

            if media_type == "image":
                frame = load_image_bgr(video_path)
                height, width = frame.shape[:2]
                fps = 1.0
                frame_idx = 1
                frames_analyzed = 1
                playback_path = video_path

                stage_label = "Enhancing & detecting target object" if enhance else "Detecting target object"
                self._update_db_progress(analysis_id, status="processing", stage=stage_label, progress_pct=40.0, rt=rt)

                working = enhance_underwater_image(frame)[0] if enhance else frame
                raw_hits = self._detect_target_in_frame(
                    working=working,
                    width=width,
                    height=height,
                    detection_mode=detection_mode,
                    target_name=target_name,
                    target_classes_norm=target_classes_norm,
                    confidence_threshold=confidence_threshold,
                    ref_matcher=ref_matcher,
                )
                if raw_hits:
                    sampled_hits.extend(
                        self._build_hit_entries(
                            raw_hits, working, frame, frame_idx=0, ts_sec=0.0, ts_fmt="00:00:00", width=width, height=height
                        )
                    )
            else:
                cap = cv2.VideoCapture(str(video_path))
                if not cap.isOpened():
                    self._fail_analysis(analysis_id, "Unable to open uploaded video stream.")
                    return

                fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
                if fps <= 0 or fps > 120:
                    fps = 24.0
                raw_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
                effective_total = min(raw_total, DEFAULT_MAX_VIDEO_FRAMES) if raw_total > 0 else 0

                self._update_db_progress(
                    analysis_id,
                    status="processing",
                    stage="Extracting frames",
                    progress_pct=8.0,
                    rt=rt,
                )

                # Transcode browser playback copy cleanly if not H.264-compatible extension
                playback_path = video_path
                if video_path.suffix.lower() not in {".mp4", ".webm"}:
                    playable_candidate = job_dir / f"playback_{video_path.stem}.mp4"
                    playback_path = self._transcode_video_for_browser(video_path, playable_candidate)

                tracker = UnderwaterMultiObjectTracker(
                    iou_threshold=0.22,
                    high_conf_threshold=max(0.30, confidence_threshold),
                    max_missed=max(4, frame_stride * 2),
                    frame_width=width,
                    frame_height=height,
                )

                frame_idx = 0
                frames_analyzed = 0
                hit_frame_indices: set[int] = set()

                stage_label = "Enhancing & detecting target object" if enhance else "Detecting target object"
                self._update_db_progress(analysis_id, stage=stage_label, progress_pct=14.0, rt=rt)

                # Pass 1: Sampled frame inference (keeping original timestamp per frame)
                while True:
                    if rt.cancel_event.is_set():
                        raise InterruptedError("Cancelled by user.")
                    if frame_idx >= DEFAULT_MAX_VIDEO_FRAMES:
                        break
                    ret, frame = cap.read()
                    if not ret:
                        break

                    if frame_idx % frame_stride == 0:
                        working = enhance_underwater_image(frame)[0] if enhance else frame
                        ts_sec = round(frame_idx / fps, 3)
                        ts_fmt = format_timestamp(ts_sec)

                        raw_hits = self._detect_target_in_frame(
                            working=working,
                            width=width,
                            height=height,
                            detection_mode=detection_mode,
                            target_name=target_name,
                            target_classes_norm=target_classes_norm,
                            confidence_threshold=confidence_threshold,
                            ref_matcher=ref_matcher,
                        )

                        frames_analyzed += 1
                        if raw_hits:
                            hit_frame_indices.add(frame_idx)
                            dets_only = [d for d, _ in raw_hits]
                            track_ids = tracker.update(dets_only, frame_idx=frame_idx, timestamp_sec=ts_sec)
                            sampled_hits.extend(
                                self._build_hit_entries(
                                    raw_hits, working, frame, frame_idx=frame_idx, ts_sec=ts_sec, ts_fmt=ts_fmt, width=width, height=height, track_ids=track_ids
                                )
                            )
                        else:
                            tracker.update([], frame_idx=frame_idx, timestamp_sec=ts_sec)

                        denom = max(effective_total, frame_idx + 1, 1)
                        pct = min(84.0, 14.0 + (frame_idx / denom) * 70.0)
                        elapsed = max(time.perf_counter() - t0, 0.001)
                        rate = (frame_idx + 1) / elapsed
                        eta = round(max(0.0, (effective_total - frame_idx) / rate), 1) if effective_total > 0 and rate > 0 else None
                        if frames_analyzed % 3 == 0:
                            self._update_db_progress(
                                analysis_id,
                                progress_pct=pct,
                                frames_analyzed=frames_analyzed,
                                eta_seconds=eta,
                                rt=rt,
                            )

                    frame_idx += 1

                cap.release()
                cap = None

                if frame_idx == 0:
                    raise ValueError("Uploaded video contained zero readable frames.")

                # Optional local neighbor-frame refinement around detected timestamps when stride > 2
                if high_res_refine and frame_stride > 2 and hit_frame_indices:
                    self._update_db_progress(analysis_id, stage="Refining detections around timestamps", progress_pct=86.0, rt=rt)
                    neighbor_targets: set[int] = set()
                    for hf in hit_frame_indices:
                        for offset in (-2, -1, 1, 2):
                            cand_idx = hf + offset
                            if 0 <= cand_idx < frame_idx and cand_idx % frame_stride != 0:
                                neighbor_targets.add(cand_idx)
                    if neighbor_targets:
                        cap2 = cv2.VideoCapture(str(video_path))
                        if cap2.isOpened():
                            for n_idx in sorted(neighbor_targets)[:24]:
                                if rt.cancel_event.is_set():
                                    break
                                cap2.set(cv2.CAP_PROP_POS_FRAMES, n_idx)
                                ok, n_frame = cap2.read()
                                if not ok:
                                    continue
                                working = enhance_underwater_image(n_frame)[0] if enhance else n_frame
                                ts_sec = round(n_idx / fps, 3)
                                ts_fmt = format_timestamp(ts_sec)
                                frames_analyzed += 1
                                r_hits = self._detect_target_in_frame(
                                    working=working,
                                    width=width,
                                    height=height,
                                    detection_mode=detection_mode,
                                    target_name=target_name,
                                    target_classes_norm=target_classes_norm,
                                    confidence_threshold=confidence_threshold,
                                    ref_matcher=ref_matcher,
                                )
                                if r_hits:
                                    sampled_hits.extend(
                                        self._build_hit_entries(
                                            r_hits, working, n_frame, frame_idx=n_idx, ts_sec=ts_sec, ts_fmt=ts_fmt, width=width, height=height
                                        )
                                    )
                            cap2.release()

                track_summaries = [
                    {
                        "track_id": ts.track_id,
                        "detected_label": ts.class_name,
                        "first_seen_frame": ts.first_seen_frame,
                        "last_seen_frame": ts.last_seen_frame,
                        "first_seen_sec": ts.first_seen_sec,
                        "last_seen_sec": ts.last_seen_sec,
                        "first_seen_formatted": format_timestamp(ts.first_seen_sec),
                        "last_seen_formatted": format_timestamp(ts.last_seen_sec),
                        "duration_sec": ts.duration_sec,
                        "frame_appearances": ts.frame_appearances,
                        "min_confidence": ts.min_confidence,
                        "max_confidence": ts.max_confidence,
                        "avg_confidence": ts.avg_confidence,
                        "movement_direction": ts.movement_direction,
                    }
                    for ts in tracker.build_summaries()
                ]

            self._update_db_progress(analysis_id, stage="Tracking & ranking detections", progress_pct=91.0, frames_analyzed=frames_analyzed, rt=rt)

            # Rank all detections by ranking_score desc, keep top bounded evidence frames on disk
            sampled_hits.sort(key=lambda h: (h["ranking_score"], h["det"].confidence), reverse=True)
            kept_hits = sampled_hits[:MAX_EVIDENCE_FRAMES_TO_SAVE]

            self._update_db_progress(analysis_id, stage="Generating report & evidence images", progress_pct=96.0, rt=rt)

            stored_items: List[LostObjectDetectionItem] = []
            # Re-order kept hits chronologically after ranking top N so timeline & gallery remain intuitive
            for idx, hit in enumerate(kept_hits):
                det: RawDetection = hit["det"]
                ev_img, crop_img = _draw_evidence_frame(
                    hit["frame_bgr"],
                    det,
                    target_name,
                    hit["timestamp_formatted"],
                    hit["track_id"],
                )
                ev_path = job_dir / f"evidence_{idx:03d}_f{hit['frame_index']}.jpg"
                orig_path = job_dir / f"original_{idx:03d}_f{hit['frame_index']}.jpg"
                crop_path = job_dir / f"crop_{idx:03d}_f{hit['frame_index']}.jpg"
                cv2.imwrite(str(ev_path), ev_img, [cv2.IMWRITE_JPEG_QUALITY, 92])
                cv2.imwrite(str(orig_path), hit["orig_bgr"], [cv2.IMWRITE_JPEG_QUALITY, 90])
                cv2.imwrite(str(crop_path), crop_img, [cv2.IMWRITE_JPEG_QUALITY, 92])

                stored_items.append(
                    LostObjectDetectionItem(
                        frame_index=hit["frame_index"],
                        timestamp_sec=hit["timestamp_sec"],
                        timestamp_formatted=hit["timestamp_formatted"],
                        track_id=hit["track_id"],
                        detected_label=det.class_name,
                        confidence=round(det.confidence, 4),
                        similarity_score=hit["sim_score"],
                        sharpness_score=hit["sharpness"],
                        ranking_score=hit["ranking_score"],
                        quality_label=hit["quality_label"],
                        x1=det.x1,
                        y1=det.y1,
                        x2=det.x2,
                        y2=det.y2,
                        area_px2=hit["area"],
                        frame_coverage_pct=hit["coverage_pct"],
                        evidence_image_path=to_storage_relative(ev_path),
                        original_frame_path=to_storage_relative(orig_path),
                        crop_image_path=to_storage_relative(crop_path),
                    )
                )

            duration_sec = 0.0 if media_type == "image" else round(frame_idx / fps, 2)
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            highest_conf = max((it.confidence for it in stored_items), default=0.0)

            db = SessionLocal()
            try:
                rec = db.query(LostObjectAnalysisRecord).filter(LostObjectAnalysisRecord.id == analysis_id).first()
                if rec:
                    rec.video_duration_sec = duration_sec
                    rec.video_fps = round(fps, 2)
                    rec.width_px = width
                    rec.height_px = height
                    rec.total_frames = frame_idx
                    rec.frames_analyzed = frames_analyzed
                    rec.video_file_path = to_storage_relative(playback_path)
                    rec.detection_count = len(stored_items)
                    rec.unique_tracks = len(track_summaries)
                    rec.highest_confidence = round(highest_conf, 4)
                    rec.processing_time_ms = elapsed_ms
                    rec.tracks_summary = track_summaries
                    rec.detections = stored_items
                    rec.status = "completed"
                    rec.current_stage = "Analysis complete"
                    rec.progress_pct = 100.0
                    db.flush()
                    if stored_items:
                        # stored_items[0] is highest ranking_score because kept_hits is sorted desc
                        rec.best_detection_id = stored_items[0].id
                    db.commit()
            finally:
                db.close()

            rt.eta_seconds = 0.0
        except InterruptedError:
            logger.info("Lost Object Finder analysis %s cancelled.", analysis_id)
            self._cleanup_job_files(analysis_id)
        except Exception as exc:
            logger.exception("Lost Object Finder analysis %s failed", analysis_id)
            self._fail_analysis(analysis_id, str(exc))
        finally:
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass

    def _fail_analysis(self, analysis_id: str, error_msg: str) -> None:
        db = SessionLocal()
        try:
            rec = db.query(LostObjectAnalysisRecord).filter(LostObjectAnalysisRecord.id == analysis_id).first()
            if rec:
                rec.status = "failed"
                rec.current_stage = "Processing failed"
                rec.error_message = error_msg
                db.commit()
        finally:
            db.close()

    @staticmethod
    def _cleanup_job_files(analysis_id: str) -> None:
        job_dir = LOST_OBJECT_DIR / analysis_id
        if job_dir.exists():
            shutil.rmtree(job_dir, ignore_errors=True)


lost_object_job_manager = LostObjectJobManager()


def analysis_to_response(rec: LostObjectAnalysisRecord) -> LostObjectResultResponse:
    items_out: List[LostObjectDetectionOut] = []
    for it in rec.detections:
        items_out.append(
            LostObjectDetectionOut(
                id=it.id,
                frame_index=it.frame_index,
                timestamp_sec=it.timestamp_sec,
                timestamp_formatted=it.timestamp_formatted,
                track_id=it.track_id,
                detected_label=it.detected_label,
                confidence=it.confidence,
                similarity_score=it.similarity_score,
                sharpness_score=it.sharpness_score,
                ranking_score=it.ranking_score,
                quality_label=it.quality_label,
                x1=it.x1,
                y1=it.y1,
                x2=it.x2,
                y2=it.y2,
                area_px2=it.area_px2,
                frame_coverage_pct=it.frame_coverage_pct,
                evidence_url=media_url(it.evidence_image_path),
                original_frame_url=media_url(it.original_frame_path),
                crop_url=media_url(it.crop_image_path),
            )
        )

    best_det = None
    if items_out:
        best_det = next((x for x in items_out if x.id == rec.best_detection_id), None)
        if best_det is None:
            best_det = max(items_out, key=lambda x: (x.ranking_score, x.confidence))

    # Chronological timeline markers
    chron = sorted(items_out, key=lambda x: (x.timestamp_sec, -x.confidence))
    timeline = [
        LostObjectTimelineEventOut(
            detection_id=d.id,
            frame_index=d.frame_index,
            timestamp_sec=d.timestamp_sec,
            timestamp_formatted=d.timestamp_formatted,
            confidence=d.confidence,
            track_id=d.track_id,
            quality_label=d.quality_label,
        )
        for d in chron
    ]

    tracks_out = [LostObjectTrackSummaryOut(**t) for t in (rec.tracks_summary or [])]

    notes: List[str] = []
    if rec.detection_mode == "reference_visual_match":
        notes.append(
            "Detection used Reference-Image Visual Similarity Matching (multi-scale normalized correlation + HSV color histogram + ORB descriptors)."
        )
    else:
        notes.append(
            f"Detection searched loaded model '{rec.model_name}' for class matches targeting '{rec.target_name}'."
        )
    if rec.status == "completed" and rec.detection_count == 0:
        notes.append(
            "No matching object was detected in the analyzed frames. Absence of a detection does not confirm the object is absent from the water."
        )

    return LostObjectResultResponse(
        analysis_id=rec.id,
        video_filename=rec.video_filename,
        video_size_bytes=rec.video_size_bytes,
        video_duration_sec=rec.video_duration_sec,
        video_fps=rec.video_fps,
        width_px=rec.width_px,
        height_px=rec.height_px,
        target_name=rec.target_name,
        target_category=rec.target_category,
        target_description=rec.target_description,
        detection_mode=rec.detection_mode,
        model_name=rec.model_name,
        model_version=rec.model_version,
        enhance_applied=rec.enhance_applied,
        frame_stride=rec.frame_stride,
        confidence_threshold=rec.confidence_threshold,
        video_url=media_url(rec.video_file_path),
        reference_image_url=media_url(rec.reference_image_path),
        status=rec.status,
        current_stage=rec.current_stage,
        progress_pct=rec.progress_pct,
        frames_analyzed=rec.frames_analyzed,
        total_frames=rec.total_frames,
        detection_count=rec.detection_count,
        unique_tracks=rec.unique_tracks,
        highest_confidence=rec.highest_confidence,
        processing_time_ms=rec.processing_time_ms,
        best_detection=best_det,
        detections=items_out,
        timeline_events=timeline,
        tracks=tracks_out,
        notes=notes,
        error_message=rec.error_message,
        created_at=rec.created_at,
    )


def delete_lost_object_analysis(db: Session, analysis_id: str) -> bool:
    rec = db.query(LostObjectAnalysisRecord).filter(LostObjectAnalysisRecord.id == analysis_id).first()
    if not rec:
        return False
    for rel_path in (rec.video_file_path, rec.reference_image_path):
        if rel_path:
            p = resolve_storage_path(rel_path)
            if p and p.exists():
                p.unlink(missing_ok=True)
    job_dir = LOST_OBJECT_DIR / analysis_id
    if job_dir.exists():
        shutil.rmtree(job_dir, ignore_errors=True)
    db.delete(rec)
    db.commit()
    return True


def build_lost_object_report_csv(res: LostObjectResultResponse) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "analysis_id",
            "video_filename",
            "target_name",
            "detection_mode",
            "detection_id",
            "frame_index",
            "timestamp_sec",
            "timestamp_formatted",
            "track_id",
            "detected_label",
            "confidence",
            "similarity_score",
            "sharpness_score",
            "ranking_score",
            "quality_label",
            "x1",
            "y1",
            "x2",
            "y2",
            "area_px2",
            "frame_coverage_pct",
        ]
    )
    for d in res.detections:
        writer.writerow(
            [
                res.analysis_id,
                res.video_filename,
                res.target_name,
                res.detection_mode,
                d.id,
                d.frame_index,
                d.timestamp_sec,
                d.timestamp_formatted,
                d.track_id if d.track_id is not None else "",
                d.detected_label,
                d.confidence,
                d.similarity_score if d.similarity_score is not None else "",
                d.sharpness_score,
                d.ranking_score,
                d.quality_label,
                d.x1,
                d.y1,
                d.x2,
                d.y2,
                d.area_px2,
                d.frame_coverage_pct,
            ]
        )
    return buf.getvalue()


def build_lost_object_report_html(res: LostObjectResultResponse) -> str:
    best = res.best_detection
    rows = "\n".join(
        f"<tr><td>{d.frame_index}</td><td>{html.escape(d.timestamp_formatted)}</td><td>{html.escape(d.detected_label)}</td>"
        f"<td>{d.confidence * 100:.1f}%</td><td>{d.track_id or '-'}</td><td>{html.escape(d.quality_label)}</td>"
        f"<td>({int(d.x1)}, {int(d.y1)})–({int(d.x2)}, {int(d.y2)})</td></tr>"
        for d in res.detections
    )
    best_block = (
        f"<p><strong>Best Detection:</strong> Frame {best.frame_index} at <strong>{html.escape(best.timestamp_formatted)}</strong> "
        f"with confidence <strong>{best.confidence * 100:.1f}%</strong> ({html.escape(best.quality_label)})</p>"
        if best
        else "<p>No matching object was detected in the analyzed frames.</p>"
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>AquaVision AI Lost Object Recovery Report</title>
<style>
body{{font-family:system-ui,sans-serif;background:#041827;color:#EAF6FF;padding:28px;max-width:980px;margin:auto;}}
h1,h2{{color:#00D5FF;}} .card{{background:#062338;border:1px solid #075985;border-radius:12px;padding:16px;margin-bottom:16px;}}
table{{width:100%;border-collapse:collapse;font-size:13px;}} th,td{{border-bottom:1px solid #075985;padding:8px;text-align:left;}}
</style></head>
<body>
<h1>AquaVision AI — Lost Object Recovery Report</h1>
<div class="card">
  <p><strong>Target Object:</strong> {html.escape(res.target_name)}</p>
  <p><strong>Video File:</strong> {html.escape(res.video_filename)} ({res.video_duration_sec:.2f}s, {res.width_px}x{res.height_px}px)</p>
  <p><strong>Detection Mode:</strong> {html.escape(res.detection_mode)} | <strong>Model:</strong> {html.escape(res.model_name)}</p>
  <p><strong>Frames Analyzed:</strong> {res.frames_analyzed} / {res.total_frames} | <strong>Matches Found:</strong> {res.detection_count} | <strong>Unique Tracks:</strong> {res.unique_tracks}</p>
  {best_block}
</div>
<div class="card">
  <h2>Detected Occurrences ({len(res.detections)})</h2>
  <table><thead><tr><th>Frame</th><th>Timestamp</th><th>Label</th><th>Confidence</th><th>Track</th><th>Quality</th><th>Bounding Box</th></tr></thead>
  <tbody>{rows or '<tr><td colspan="7">No matching object detected.</td></tr>'}</tbody></table>
</div>
</body></html>"""
