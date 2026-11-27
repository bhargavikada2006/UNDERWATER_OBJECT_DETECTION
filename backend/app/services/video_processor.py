from __future__ import annotations

import logging
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2

from app.core.config import DEFAULT_MAX_VIDEO_FRAMES, PROCESSED_VIDEOS_DIR
from app.core.security import to_storage_relative
from app.db.database import SessionLocal
from app.db.models import DetectionItem, DetectionRecord, VideoTrack
from app.services.image_processor import (
    clamp_detection_to_frame,
    compute_pixel_measurements,
    draw_detections_on_image,
    enhance_underwater_image,
)
from app.services.model_adapter import RawDetection, model_manager
from app.services.scene_spatial import build_scene_understanding
from app.services.tracker import UnderwaterMultiObjectTracker

logger = logging.getLogger("aquavision.video")
MIN_FREE_DISK_BYTES = 100 * 1024 * 1024  # 100 MB safety margin


@dataclass
class VideoJobState:
    job_id: str
    status: str = "queued"
    progress_pct: float = 0.0
    processed_frames: int = 0
    total_frames: int = 0
    sampled_frames: int = 0
    processing_fps: float = 0.0
    eta_seconds: Optional[float] = None
    message: str = "Queued for processing"
    record_id: Optional[str] = None
    error: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)


def _draw_video_overlays(
    frame_bgr,
    detections: List[RawDetection],
    track_ids: List[int],
    trajectories: Dict[int, List[Tuple[int, int]]],
    frame_idx: int,
    timestamp_sec: float,
    draw_trajectories: bool,
):
    canvas = draw_detections_on_image(frame_bgr, detections, track_ids)
    h, w = canvas.shape[:2]

    if draw_trajectories and trajectories:
        for tid, pts in trajectories.items():
            for i in range(1, len(pts)):
                cv2.line(canvas, pts[i - 1], pts[i], (0, 224, 184), 2, cv2.LINE_AA)
            if pts:
                cv2.circle(canvas, pts[-1], 3, (0, 213, 255), -1)

    # Burn-in frame/timestamp badge
    stamp = f"AquaVision AI | t={timestamp_sec:.2f}s | Frame {frame_idx}"
    cv2.rectangle(canvas, (8, 8), (min(w - 8, 360), 34), (6, 21, 34), -1)
    cv2.putText(
        canvas,
        stamp,
        (14, 26),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (0, 213, 255),
        1,
        cv2.LINE_AA,
    )
    return canvas


class VideoJobManager:
    """Streams video frames one by one through YOLO inference, tracks objects, and writes annotated MP4 output."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: Dict[str, VideoJobState] = {}

    def get_job(self, job_id: str) -> Optional[VideoJobState]:
        with self._lock:
            return self._jobs.get(job_id)

    def cancel_job(self, job_id: str) -> Optional[VideoJobState]:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            if job.status in {"queued", "processing"}:
                job.cancel_event.set()
                job.status = "cancelled"
                job.message = "Cancellation requested by user..."
            return job

    def start_job(
        self,
        video_path: Path,
        original_filename: str,
        file_hash: str,
        file_size_bytes: int,
        confidence_threshold: float,
        iou_threshold: float,
        frame_stride: int,
        enhance: bool,
        draw_trajectories: bool = True,
    ) -> VideoJobState:
        PROCESSED_VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
        free_bytes = shutil.disk_usage(PROCESSED_VIDEOS_DIR).free
        if free_bytes < MIN_FREE_DISK_BYTES:
            raise OSError("Insufficient disk space available for video processing.")

        job_id = str(uuid.uuid4())
        state = VideoJobState(job_id=job_id, status="queued", message="Starting video stream analysis...")
        with self._lock:
            self._jobs[job_id] = state

        thread = threading.Thread(
            target=self._run_job,
            kwargs={
                "job_id": job_id,
                "video_path": video_path,
                "original_filename": original_filename,
                "file_hash": file_hash,
                "file_size_bytes": file_size_bytes,
                "confidence_threshold": confidence_threshold,
                "iou_threshold": iou_threshold,
                "frame_stride": max(1, frame_stride),
                "enhance": enhance,
                "draw_trajectories": draw_trajectories,
            },
            daemon=True,
        )
        thread.start()
        return state

    def _update(self, job_id: str, **kwargs) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                for k, v in kwargs.items():
                    setattr(job, k, v)

    def _transcode_to_h264(self, raw_mp4: Path, final_mp4: Path) -> Path:
        """Transcode OpenCV mp4v output to browser-compatible H.264 MP4 when ffmpeg is available."""
        try:
            import imageio_ffmpeg

            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
            cmd = [
                ffmpeg_exe,
                "-y",
                "-i",
                str(raw_mp4),
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(final_mp4),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if proc.returncode == 0 and final_mp4.exists() and final_mp4.stat().st_size > 0:
                raw_mp4.unlink(missing_ok=True)
                return final_mp4
            logger.warning("ffmpeg transcode fallback: %s", proc.stderr[-300:])
        except Exception as exc:
            logger.warning("Could not transcode video to H.264, keeping raw MP4: %s", exc)
        if raw_mp4.exists():
            raw_mp4.replace(final_mp4)
        return final_mp4

    def _run_job(
        self,
        job_id: str,
        video_path: Path,
        original_filename: str,
        file_hash: str,
        file_size_bytes: int,
        confidence_threshold: float,
        iou_threshold: float,
        frame_stride: int,
        enhance: bool,
        draw_trajectories: bool,
    ) -> None:
        t0 = time.perf_counter()
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            self._update(job_id, status="failed", message="Could not decode video stream.", error="Invalid or unreadable video stream.")
            return

        raw_out_path: Optional[Path] = None
        final_out_path: Optional[Path] = None
        writer: Optional[cv2.VideoWriter] = None

        try:
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
            if fps <= 0 or fps > 120:
                fps = 24.0
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

            if width < 16 or height < 16:
                raise ValueError("Video reported invalid or unsupported frame dimensions.")

            effective_total = min(total_frames, DEFAULT_MAX_VIDEO_FRAMES) if total_frames > 0 else 0
            self._update(
                job_id,
                status="processing",
                total_frames=effective_total,
                message="Streaming frames and running neural network detection + tracking...",
            )

            PROCESSED_VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
            out_stem = f"annotated_{video_path.stem}"
            raw_out_path = PROCESSED_VIDEOS_DIR / f"{out_stem}_raw.mp4"
            final_out_path = PROCESSED_VIDEOS_DIR / f"{out_stem}.mp4"

            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            writer = cv2.VideoWriter(str(raw_out_path), fourcc, fps, (width, height))
            if not writer.isOpened():
                raise RuntimeError("Failed to initialize MP4 video writer (unsupported codec).")

            tracker = UnderwaterMultiObjectTracker(
                iou_threshold=0.25,
                high_conf_threshold=max(0.35, confidence_threshold),
                max_missed=max(4, frame_stride * 2),
                frame_width=width,
                frame_height=height,
            )
            last_detections: List[RawDetection] = []
            last_track_ids: List[int] = []
            last_trajectories: Dict[int, List[Tuple[int, int]]] = {}
            stored_items: List[DetectionItem] = []

            class_counts: Dict[str, int] = {}
            category_counts: Dict[str, int] = {}
            confidences: List[float] = []
            model_name = "Unknown"
            model_version = "Unknown"

            frame_idx = 0
            sampled_count = 0
            job_ref = self.get_job(job_id)

            while True:
                if job_ref and job_ref.cancel_event.is_set():
                    raise InterruptedError("Processing cancelled by user.")
                if frame_idx >= DEFAULT_MAX_VIDEO_FRAMES:
                    break
                ret, frame = cap.read()
                if not ret:
                    break

                working_frame = frame
                if enhance:
                    working_frame, _ = enhance_underwater_image(frame)

                timestamp_sec = round(frame_idx / fps, 3)

                if frame_idx % frame_stride == 0:
                    output = model_manager.predict(
                        image_bgr=working_frame,
                        confidence_threshold=confidence_threshold,
                        iou_threshold=iou_threshold,
                    )
                    model_name = output.model_name
                    model_version = output.model_version
                    last_detections = [clamp_detection_to_frame(d, width, height) for d in output.detections]
                    last_track_ids = tracker.update(last_detections, frame_idx=frame_idx, timestamp_sec=timestamp_sec)
                    last_trajectories = tracker.get_active_trajectories(last_track_ids)
                    sampled_count += 1

                    for det, tid in zip(last_detections, last_track_ids):
                        class_counts[det.class_name] = class_counts.get(det.class_name, 0) + 1
                        category_counts[det.category] = category_counts.get(det.category, 0) + 1
                        confidences.append(det.confidence)
                        pm = compute_pixel_measurements(det, width, height)
                        stored_items.append(
                            DetectionItem(
                                frame_index=frame_idx,
                                timestamp_sec=timestamp_sec,
                                track_id=tid,
                                class_id=det.class_id,
                                class_name=det.class_name,
                                category=det.category,
                                confidence=det.confidence,
                                x1=det.x1,
                                y1=det.y1,
                                x2=det.x2,
                                y2=det.y2,
                                pixel_width=float(pm["pixel_width"]),
                                pixel_height=float(pm["pixel_height"]),
                                pixel_area=float(pm["pixel_area"]),
                                frame_coverage_pct=float(pm["frame_coverage_pct"]),
                                center_x=float(pm["center_x"]),
                                center_y=float(pm["center_y"]),
                            )
                        )

                annotated_frame = _draw_video_overlays(
                    working_frame,
                    last_detections,
                    last_track_ids,
                    last_trajectories,
                    frame_idx,
                    timestamp_sec,
                    draw_trajectories,
                )
                writer.write(annotated_frame)

                frame_idx += 1
                if frame_idx % 5 == 0 or (effective_total > 0 and frame_idx >= effective_total):
                    elapsed_so_far = max(time.perf_counter() - t0, 0.001)
                    proc_fps = round(frame_idx / elapsed_so_far, 2)
                    denom = max(effective_total, frame_idx, 1)
                    pct = min(94.0, round((frame_idx / denom) * 94.0, 1))
                    eta = (
                        round(max(0.0, (effective_total - frame_idx) / proc_fps), 1)
                        if effective_total > 0 and proc_fps > 0
                        else None
                    )
                    self._update(
                        job_id,
                        processed_frames=frame_idx,
                        sampled_frames=sampled_count,
                        progress_pct=pct,
                        processing_fps=proc_fps,
                        eta_seconds=eta,
                    )

            writer.release()
            writer = None
            cap.release()

            if frame_idx == 0:
                raise ValueError("Video contained zero readable frames.")

            if job_ref and job_ref.cancel_event.is_set():
                raise InterruptedError("Processing cancelled by user.")

            self._update(job_id, progress_pct=96.0, eta_seconds=1.0, message="Encoding browser-playable H.264 MP4 output...")
            final_video = self._transcode_to_h264(raw_out_path, final_out_path)

            if model_name == "Unknown":
                status = model_manager.get_status()
                model_name = status.model_name
                model_version = status.model_version

            track_summaries = tracker.build_summaries()
            stored_tracks = [
                VideoTrack(
                    track_id=ts.track_id,
                    class_id=ts.class_id,
                    class_name=ts.class_name,
                    category=ts.category,
                    first_seen_frame=ts.first_seen_frame,
                    last_seen_frame=ts.last_seen_frame,
                    first_seen_sec=ts.first_seen_sec,
                    last_seen_sec=ts.last_seen_sec,
                    duration_sec=ts.duration_sec,
                    frame_appearances=ts.frame_appearances,
                    min_confidence=ts.min_confidence,
                    max_confidence=ts.max_confidence,
                    avg_confidence=ts.avg_confidence,
                    movement_direction=ts.movement_direction,
                    trajectory_points=ts.trajectory_points,
                )
                for ts in track_summaries
            ]

            duration_sec = round(frame_idx / fps, 2)
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else 0.0

            db = SessionLocal()
            try:
                record = DetectionRecord(
                    media_filename=original_filename,
                    media_type="video",
                    file_hash=file_hash,
                    file_size_bytes=file_size_bytes,
                    model_name=model_name,
                    model_version=model_version,
                    confidence_threshold=confidence_threshold,
                    iou_threshold=iou_threshold,
                    width_px=width,
                    height_px=height,
                    video_fps=round(fps, 2),
                    video_duration_sec=duration_sec,
                    video_total_frames=frame_idx,
                    video_sampled_frames=sampled_count,
                    video_frame_stride=frame_stride,
                    total_detections=len(stored_items),
                    unique_classes_count=len(class_counts),
                    avg_confidence=avg_conf,
                    class_counts=class_counts,
                    category_counts=category_counts,
                    processing_time_ms=elapsed_ms,
                    original_file_path=to_storage_relative(video_path),
                    processed_file_path=to_storage_relative(final_video),
                    enhanced_applied=enhance,
                    items=stored_items,
                    tracks=stored_tracks,
                )
                db.add(record)
                db.flush()
                record.notes = build_scene_understanding(record).overall_description
                db.commit()
                db.refresh(record)
                record_id = record.id
            finally:
                db.close()

            self._update(
                job_id,
                status="completed",
                progress_pct=100.0,
                processed_frames=frame_idx,
                sampled_frames=sampled_count,
                eta_seconds=0.0,
                record_id=record_id,
                message="Video analysis complete.",
            )
        except InterruptedError:
            logger.info("Video job %s cancelled cleanly.", job_id)
            if writer is not None:
                writer.release()
            cap.release()
            for p in (raw_out_path, final_out_path, video_path):
                if p and p.exists():
                    p.unlink(missing_ok=True)
            self._update(job_id, status="cancelled", eta_seconds=None, message="Video processing cancelled.")
        except Exception as exc:
            logger.exception("Video job %s failed", job_id)
            if writer is not None:
                writer.release()
            cap.release()
            if raw_out_path and raw_out_path.exists():
                raw_out_path.unlink(missing_ok=True)
            self._update(job_id, status="failed", eta_seconds=None, message=f"Video processing failed: {exc}", error=str(exc))


video_job_manager = VideoJobManager()
