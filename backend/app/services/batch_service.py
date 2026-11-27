from __future__ import annotations

import csv
import html
import io
import json
import logging
import shutil
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import (
    ALLOWED_IMAGE_EXTENSIONS,
    PROCESSED_IMAGES_DIR,
    STORAGE_DIR,
    UPLOADS_IMAGES_DIR,
)
from app.core.security import resolve_storage_path, save_validated_upload, to_storage_relative
from app.db.database import SessionLocal
from app.db.models import BatchJob, BatchJobItem, DetectionItem, DetectionRecord, utcnow
from app.services.analytics_service import media_url
from app.services.image_processor import (
    clamp_detection_to_frame,
    compute_pixel_measurements,
    compute_scene_metrics,
    draw_detections_on_image,
    enhance_underwater_image,
    load_image_bgr,
)
from app.services.model_adapter import _box_iou, model_manager
from app.services.report_service import record_items_to_csv
from app.services.scene_spatial import build_scene_understanding, item_to_schema
from app.services.taxonomy import is_waste_category, map_class_to_category
from app.schemas.detection import (
    BatchAggregateStats,
    BatchHistorySummary,
    BatchJobResponse,
    BatchQueueItemOut,
)

logger = logging.getLogger("aquavision.batch")
MAX_BATCH_FILES = 50
MIN_FREE_DISK_BYTES = 50 * 1024 * 1024


def process_single_image_to_record(
    db: Session,
    image_path: Path,
    original_filename: str,
    file_hash: str,
    file_size_bytes: int,
    confidence_threshold: float,
    iou_threshold: float,
    enhance: bool = False,
    allowed_classes: Optional[List[str]] = None,
    batch_id: Optional[str] = None,
) -> DetectionRecord:
    """Run real YOLO inference + pixel analysis on an image, save annotated image, and persist to SQLite."""
    t0 = time.perf_counter()
    bgr = load_image_bgr(image_path)
    scene_metrics = compute_scene_metrics(bgr)
    height, width = bgr.shape[:2]

    working_bgr = bgr
    if enhance:
        working_bgr, _ = enhance_underwater_image(bgr)

    output = model_manager.predict(
        image_bgr=working_bgr,
        confidence_threshold=confidence_threshold,
        iou_threshold=iou_threshold,
    )

    merged_detections = list(output.detections)
    if enhance:
        # Preserve detections clearly visible in the original frame so color restoration never drops objects
        orig_output = model_manager.predict(
            image_bgr=bgr,
            confidence_threshold=confidence_threshold,
            iou_threshold=iou_threshold,
        )
        for cand in orig_output.detections:
            overlaps = [i for i, ex in enumerate(merged_detections) if _box_iou(cand, ex) >= iou_threshold]
            if not overlaps:
                merged_detections.append(cand)
            else:
                for i in overlaps:
                    if cand.confidence > merged_detections[i].confidence:
                        merged_detections[i] = cand

    clamped_detections = [clamp_detection_to_frame(det, width, height) for det in merged_detections]
    if allowed_classes:
        allowed_set = {c.strip().lower() for c in allowed_classes if c.strip()}
        clamped_detections = [d for d in clamped_detections if d.class_name.lower() in allowed_set]

    annotated = draw_detections_on_image(working_bgr, clamped_detections)
    PROCESSED_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    out_filename = f"annotated_{uuid.uuid4().hex[:8]}_{image_path.stem}.jpg"
    out_path = PROCESSED_IMAGES_DIR / out_filename
    if not cv2.imwrite(str(out_path), annotated):
        raise OSError("Failed to write annotated output image to storage.")

    class_counts: Dict[str, int] = {}
    category_counts: Dict[str, int] = {}
    stored_items = []
    confidences = []

    for det in clamped_detections:
        class_counts[det.class_name] = class_counts.get(det.class_name, 0) + 1
        category_counts[det.category] = category_counts.get(det.category, 0) + 1
        confidences.append(det.confidence)
        pm = compute_pixel_measurements(det, width, height)
        stored_items.append(
            DetectionItem(
                frame_index=0,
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

    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else 0.0

    record = DetectionRecord(
        media_filename=original_filename,
        media_type="image",
        file_hash=file_hash,
        file_size_bytes=file_size_bytes,
        model_name=output.model_name,
        model_version=output.model_version,
        confidence_threshold=confidence_threshold,
        iou_threshold=iou_threshold,
        width_px=width,
        height_px=height,
        total_detections=len(stored_items),
        unique_classes_count=len(class_counts),
        avg_confidence=avg_conf,
        class_counts=class_counts,
        category_counts=category_counts,
        scene_metrics=scene_metrics,
        processing_time_ms=total_ms,
        original_file_path=to_storage_relative(image_path),
        processed_file_path=to_storage_relative(out_path),
        enhanced_applied=enhance,
        batch_id=batch_id,
        items=stored_items,
    )
    db.add(record)
    db.flush()
    record.notes = build_scene_understanding(record).overall_description
    db.commit()
    db.refresh(record)
    return record


def _count_waste_in_record(record: DetectionRecord) -> int:
    count = 0
    for cls_name, cnt in (record.class_counts or {}).items():
        if is_waste_category(map_class_to_category(cls_name), cls_name):
            count += int(cnt)
    return count


def compute_batch_aggregate_stats(batch: BatchJob) -> BatchAggregateStats:
    """Compute genuine aggregate statistics strictly from completed BatchJobItems."""
    items = batch.items or []
    pending_images = sum(1 for it in items if it.status == "pending")
    processing_images = sum(1 for it in items if it.status == "processing")
    successful_items = [it for it in items if it.status == "completed" and it.record is not None]
    failed_images = sum(1 for it in items if it.status == "failed")
    cancelled_images = sum(1 for it in items if it.status == "cancelled")

    class_counts: Dict[str, int] = {}
    category_counts: Dict[str, int] = {}
    all_confidences: List[float] = []
    total_detections = 0
    waste_detections = 0
    total_proc_ms = 0.0

    for it in successful_items:
        rec = it.record
        if rec is None:
            continue
        total_detections += int(rec.total_detections)
        total_proc_ms += float(it.processing_time_ms or rec.processing_time_ms or 0.0)
        for cls_name, cnt in (rec.class_counts or {}).items():
            class_counts[cls_name] = class_counts.get(cls_name, 0) + int(cnt)
        for cat_name, cnt in (rec.category_counts or {}).items():
            category_counts[cat_name] = category_counts.get(cat_name, 0) + int(cnt)
        waste_detections += _count_waste_in_record(rec)
        for det in (rec.items or []):
            all_confidences.append(float(det.confidence))

    sorted_classes = dict(sorted(class_counts.items(), key=lambda kv: kv[1], reverse=True))
    sorted_categories = dict(sorted(category_counts.items(), key=lambda kv: kv[1], reverse=True))
    most_common = next(iter(sorted_classes.keys()), None)
    avg_conf = round(sum(all_confidences) / len(all_confidences), 4) if all_confidences else 0.0
    avg_proc = round(total_proc_ms / len(successful_items), 2) if successful_items else 0.0

    return BatchAggregateStats(
        total_images=len(items),
        pending_images=pending_images,
        processing_images=processing_images,
        successful_images=len(successful_items),
        failed_images=failed_images,
        cancelled_images=cancelled_images,
        total_detections=total_detections,
        total_classes=len(sorted_classes),
        category_counts=sorted_categories,
        class_counts=sorted_classes,
        average_confidence=avg_conf,
        most_common_class=most_common,
        waste_detections=waste_detections,
        total_processing_time_ms=round(total_proc_ms, 2),
        avg_processing_time_ms=avg_proc,
    )


def batch_to_response(batch: BatchJob, include_item_detections: bool = True) -> BatchJobResponse:
    """Serialize a persisted BatchJob and its queue items into a full API response."""
    stats = compute_batch_aggregate_stats(batch)
    terminal_count = stats.successful_images + stats.failed_images + stats.cancelled_images
    total = max(stats.total_images, 1)
    progress_pct = round((terminal_count / total) * 100.0, 1) if stats.total_images > 0 else 0.0

    queue_items: List[BatchQueueItemOut] = []
    for it in sorted(batch.items or [], key=lambda x: x.item_index):
        rec = it.record
        if rec is not None and it.status == "completed":
            w = max(int(rec.width_px or 1), 1)
            h = max(int(rec.height_px or 1), 1)
            det_items = [item_to_schema(d, w, h) for d in (rec.items or [])] if include_item_detections else []
            queue_items.append(
                BatchQueueItemOut(
                    id=it.id,
                    item_index=it.item_index,
                    filename=it.filename,
                    file_size_bytes=it.file_size_bytes,
                    status=it.status,
                    record_id=rec.id,
                    duplicate_of_record=bool(it.duplicate_of_record),
                    width_px=rec.width_px,
                    height_px=rec.height_px,
                    total_detections=rec.total_detections,
                    unique_classes_count=rec.unique_classes_count,
                    avg_confidence=rec.avg_confidence,
                    class_counts=rec.class_counts or {},
                    category_counts=rec.category_counts or {},
                    waste_detections=_count_waste_in_record(rec),
                    processing_time_ms=float(it.processing_time_ms or rec.processing_time_ms or 0.0),
                    original_url=media_url(rec.original_file_path),
                    processed_url=media_url(rec.processed_file_path),
                    scene_summary=rec.notes or "",
                    error_message=it.error_message,
                    items=det_items,
                )
            )
        else:
            staged_url = media_url(it.staged_file_path) if it.staged_file_path else None
            queue_items.append(
                BatchQueueItemOut(
                    id=it.id,
                    item_index=it.item_index,
                    filename=it.filename,
                    file_size_bytes=it.file_size_bytes,
                    status=it.status,
                    record_id=it.record_id,
                    duplicate_of_record=bool(it.duplicate_of_record),
                    total_detections=0,
                    avg_confidence=0.0,
                    processing_time_ms=float(it.processing_time_ms or 0.0),
                    original_url=staged_url,
                    error_message=it.error_message,
                )
            )

    return BatchJobResponse(
        id=batch.id,
        name=batch.name,
        status=batch.status,
        progress_pct=progress_pct,
        model_name=batch.model_name,
        model_version=batch.model_version,
        device=batch.device,
        worker_concurrency=batch.worker_concurrency,
        confidence_threshold=batch.confidence_threshold,
        iou_threshold=batch.iou_threshold,
        enhanced_applied=bool(batch.enhanced_applied),
        created_at=batch.created_at,
        started_at=batch.started_at,
        completed_at=batch.completed_at,
        stats=stats,
        items=queue_items,
    )


def batch_to_history_summary(batch: BatchJob) -> BatchHistorySummary:
    stats = compute_batch_aggregate_stats(batch)
    return BatchHistorySummary(
        id=batch.id,
        name=batch.name,
        status=batch.status,
        total_files=stats.total_images,
        completed_count=stats.successful_images,
        failed_count=stats.failed_images,
        cancelled_count=stats.cancelled_images,
        total_detections=stats.total_detections,
        avg_confidence=stats.average_confidence,
        waste_detections=stats.waste_detections,
        enhanced_applied=bool(batch.enhanced_applied),
        created_at=batch.created_at,
        completed_at=batch.completed_at,
    )


def batch_to_summary_csv(batch: BatchJob) -> str:
    """Export batch summary and per-image metrics as CSV."""
    resp = batch_to_response(batch, include_item_detections=False)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "batch_id",
        "batch_name",
        "batch_status",
        "item_index",
        "filename",
        "status",
        "record_id",
        "duplicate_of_record",
        "file_size_bytes",
        "width_px",
        "height_px",
        "total_detections",
        "waste_detections",
        "unique_classes_count",
        "avg_confidence",
        "processing_time_ms",
        "class_counts",
        "category_counts",
        "scene_summary",
        "error_message",
    ])
    for item in resp.items:
        writer.writerow([
            resp.id,
            resp.name,
            resp.status,
            item.item_index + 1,
            item.filename,
            item.status,
            item.record_id or "",
            "yes" if item.duplicate_of_record else "no",
            item.file_size_bytes,
            item.width_px or "",
            item.height_px or "",
            item.total_detections,
            item.waste_detections,
            item.unique_classes_count,
            round(item.avg_confidence, 4),
            round(item.processing_time_ms, 2),
            json.dumps(item.class_counts),
            json.dumps(item.category_counts),
            item.scene_summary,
            item.error_message or "",
        ])
    return output.getvalue()


def _batch_to_html_report(batch: BatchJob) -> str:
    resp = batch_to_response(batch, include_item_detections=False)
    rows_html = []
    for it in resp.items:
        classes_str = ", ".join(f"{k}: {v}" for k, v in it.class_counts.items()) or (it.error_message or "None")
        rows_html.append(
            f"<tr>"
            f"<td>{it.item_index + 1}</td>"
            f"<td>{html.escape(it.filename)}</td>"
            f"<td>{html.escape(it.status)}</td>"
            f"<td>{it.total_detections}</td>"
            f"<td>{it.waste_detections}</td>"
            f"<td>{(it.avg_confidence * 100):.1f}%</td>"
            f"<td>{it.processing_time_ms:.0f} ms</td>"
            f"<td>{html.escape(classes_str)}</td>"
            f"</tr>"
        )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>AquaVision AI — Batch Survey Report ({html.escape(resp.name)})</title>
  <style>
    body {{ font-family: Arial, sans-serif; color: #0f172a; margin: 28px; }}
    h1 {{ color: #0369a1; margin-bottom: 4px; }}
    .meta {{ color: #475569; font-size: 13px; margin-bottom: 18px; }}
    .cards {{ display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 20px; }}
    .card {{ border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px 14px; min-width: 150px; }}
    .label {{ font-size: 11px; color: #64748b; text-transform: uppercase; }}
    .val {{ font-size: 18px; font-weight: bold; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ border: 1px solid #cbd5e1; padding: 8px; text-align: left; }}
    th {{ background: #f1f5f9; }}
  </style>
</head>
<body>
  <h1>AquaVision AI — Batch Survey Report</h1>
  <div class="meta">Batch: {html.escape(resp.name)} | ID: {resp.id} | Model: {html.escape(resp.model_name)} ({html.escape(resp.device)})</div>
  <div class="cards">
    <div class="card"><div class="label">Total Images</div><div class="val">{resp.stats.total_images}</div></div>
    <div class="card"><div class="label">Succeeded</div><div class="val">{resp.stats.successful_images}</div></div>
    <div class="card"><div class="label">Failed</div><div class="val">{resp.stats.failed_images}</div></div>
    <div class="card"><div class="label">Total Detections</div><div class="val">{resp.stats.total_detections}</div></div>
    <div class="card"><div class="label">Waste Detections</div><div class="val">{resp.stats.waste_detections}</div></div>
    <div class="card"><div class="label">Avg Confidence</div><div class="val">{(resp.stats.average_confidence * 100):.1f}%</div></div>
  </div>
  <table>
    <thead><tr><th>#</th><th>Filename</th><th>Status</th><th>Detections</th><th>Waste</th><th>Avg Conf</th><th>Time</th><th>Classes / Error</th></tr></thead>
    <tbody>{''.join(rows_html)}</tbody>
  </table>
</body>
</html>"""


def batch_to_zip_bytes(batch: BatchJob) -> bytes:
    """Package batch CSV, HTML/JSON reports, per-image CSVs, and annotated images into a ZIP archive."""
    resp = batch_to_response(batch, include_item_detections=False)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("batch_summary.csv", batch_to_summary_csv(batch))
        zf.writestr("batch_report.html", _batch_to_html_report(batch))
        zf.writestr("batch_summary.json", json.dumps(resp.model_dump(mode="json"), indent=2))

        for it in sorted(batch.items or [], key=lambda x: x.item_index):
            if it.status != "completed" or it.record is None:
                continue
            rec = it.record
            safe_stem = Path(it.filename).stem or f"item_{it.item_index + 1}"
            prefix = f"{it.item_index + 1:02d}_{safe_stem}"
            zf.writestr(f"csv_inventories/{prefix}_detections.csv", record_items_to_csv(rec))

            proc_path = resolve_storage_path(rec.processed_file_path)
            if proc_path and proc_path.exists() and proc_path.is_file():
                zf.write(proc_path, arcname=f"annotated_images/{prefix}_annotated{proc_path.suffix or '.jpg'}")

    buf.seek(0)
    return buf.read()


class BatchQueueManager:
    """Manages persistent queued underwater image batches with safe bounded concurrency and cancellation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cancel_events: Dict[str, threading.Event] = {}
        self._batch_hash_locks: Dict[str, threading.Lock] = {}
        self._active_workers: set[str] = set()
        self._worker_threads: Dict[str, threading.Thread] = {}

    def _get_hash_lock(self, batch_id: str) -> threading.Lock:
        with self._lock:
            return self._batch_hash_locks.setdefault(batch_id, threading.Lock())

    def _get_cancel_event(self, batch_id: str) -> threading.Event:
        with self._lock:
            return self._cancel_events.setdefault(batch_id, threading.Event())

    async def enqueue_batch(
        self,
        db: Session,
        files: List[UploadFile],
        confidence_threshold: float,
        iou_threshold: float,
        enhance: bool,
        max_bytes: int,
        batch_name: Optional[str] = None,
        client_request_id: Optional[str] = None,
    ) -> BatchJob:
        if not files:
            raise HTTPException(status_code=400, detail="At least one image file is required for batch processing.")
        if len(files) > MAX_BATCH_FILES:
            raise HTTPException(status_code=400, detail=f"Batch processing supports up to {MAX_BATCH_FILES} images per batch.")

        status_info = model_manager.get_status()
        if not status_info.loaded:
            raise HTTPException(
                status_code=503,
                detail=status_info.unavailable_reason or "AI model weights are not loaded. Download or configure weights first.",
            )

        # Prevent duplicate submission if the same client_request_id was already submitted
        if client_request_id:
            existing_batch = (
                db.query(BatchJob)
                .filter(BatchJob.client_request_id == client_request_id)
                .order_by(BatchJob.created_at.desc())
                .first()
            )
            if existing_batch is not None:
                return existing_batch

        UPLOADS_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
        try:
            if shutil.disk_usage(UPLOADS_IMAGES_DIR).free < MIN_FREE_DISK_BYTES:
                raise HTTPException(status_code=507, detail="Insufficient storage space available for batch upload.")
        except HTTPException:
            raise
        except OSError:
            pass

        device = status_info.device
        concurrency = 2 if device.startswith("cuda") else 1
        batch_id = str(uuid.uuid4())
        resolved_name = (batch_name or "").strip() or f"Batch Survey ({len(files)} images)"

        batch = BatchJob(
            id=batch_id,
            name=resolved_name,
            status="pending",
            model_name=status_info.model_name,
            model_version=status_info.model_version,
            device=device,
            worker_concurrency=concurrency,
            confidence_threshold=confidence_threshold,
            iou_threshold=iou_threshold,
            enhanced_applied=enhance,
            client_request_id=client_request_id,
            total_files=len(files),
        )
        db.add(batch)
        db.flush()

        pending_count = 0
        failed_count = 0

        for idx, up in enumerate(files):
            fname = up.filename or f"image_{idx + 1}"
            try:
                saved_path, file_hash, file_size = await save_validated_upload(
                    upload=up,
                    dest_dir=UPLOADS_IMAGES_DIR,
                    allowed_extensions=ALLOWED_IMAGE_EXTENSIONS,
                    max_bytes=max_bytes,
                    media_kind="image",
                )
                item = BatchJobItem(
                    batch_id=batch_id,
                    item_index=idx,
                    filename=fname,
                    file_size_bytes=file_size,
                    file_hash=file_hash,
                    staged_file_path=to_storage_relative(saved_path),
                    status="pending",
                )
                pending_count += 1
            except Exception as exc:
                detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
                item = BatchJobItem(
                    batch_id=batch_id,
                    item_index=idx,
                    filename=fname,
                    file_size_bytes=0,
                    status="failed",
                    error_message=str(detail),
                    completed_at=utcnow(),
                )
                failed_count += 1
            db.add(item)

        batch.failed_count = failed_count
        if pending_count == 0:
            batch.status = "failed"
            batch.completed_at = utcnow()
        else:
            batch.status = "processing"
            batch.started_at = utcnow()

        db.commit()
        db.refresh(batch)

        if pending_count > 0:
            self._launch_worker(batch_id)

        return batch

    def _launch_worker(self, batch_id: str) -> None:
        old_thread: Optional[threading.Thread] = None
        with self._lock:
            if batch_id in self._active_workers:
                old_thread = self._worker_threads.get(batch_id)
        if old_thread is not None and old_thread.is_alive():
            old_thread.join(timeout=15.0)

        with self._lock:
            if batch_id in self._active_workers:
                return
            self._active_workers.add(batch_id)
            cancel_event = self._cancel_events.setdefault(batch_id, threading.Event())
            cancel_event.clear()

            thread = threading.Thread(
                target=self._run_batch_worker,
                args=(batch_id,),
                daemon=True,
            )
            self._worker_threads[batch_id] = thread
        thread.start()

    def _process_one_item(self, batch_id: str, item_id: int) -> None:
        cancel_event = self._get_cancel_event(batch_id)
        hash_lock = self._get_hash_lock(batch_id)
        db = SessionLocal()
        try:
            batch = db.query(BatchJob).filter(BatchJob.id == batch_id).first()
            item = db.query(BatchJobItem).filter(BatchJobItem.id == item_id).first()
            if batch is None or item is None:
                return

            if cancel_event.is_set() or batch.status == "cancelled":
                if item.status in {"pending", "processing"}:
                    item.status = "cancelled"
                    item.completed_at = utcnow()
                    db.commit()
                return

            item.status = "processing"
            item.started_at = utcnow()
            item.error_message = None
            db.commit()

            staged_path = resolve_storage_path(item.staged_file_path)
            if staged_path is None or not staged_path.exists():
                raise ValueError("Uploaded image file could not be located in storage.")

            # Prevent duplicate DetectionRecord rows for identical repeated images inside the same batch
            with hash_lock:
                existing_in_batch = None
                if item.file_hash:
                    existing_in_batch = (
                        db.query(DetectionRecord)
                        .filter(
                            DetectionRecord.batch_id == batch_id,
                            DetectionRecord.file_hash == item.file_hash,
                        )
                        .order_by(DetectionRecord.upload_timestamp.asc())
                        .first()
                    )
                if existing_in_batch is not None:
                    # Clean redundant staged copy since we reuse the identical batch record
                    staged_path.unlink(missing_ok=True)
                    item.staged_file_path = existing_in_batch.original_file_path
                    item.record_id = existing_in_batch.id
                    item.duplicate_of_record = True
                    item.total_detections = existing_in_batch.total_detections
                    item.avg_confidence = existing_in_batch.avg_confidence
                    item.processing_time_ms = 0.0
                    item.status = "completed"
                    item.completed_at = utcnow()
                    db.commit()
                    return

                # Execute inside hash_lock so two identical concurrent images don't race
                if not model_manager.get_status().loaded:
                    raise RuntimeError("AI model weights are not loaded.")

                record = process_single_image_to_record(
                    db=db,
                    image_path=staged_path,
                    original_filename=item.filename,
                    file_hash=item.file_hash or "",
                    file_size_bytes=item.file_size_bytes,
                    confidence_threshold=batch.confidence_threshold,
                    iou_threshold=batch.iou_threshold,
                    enhance=bool(batch.enhanced_applied),
                    batch_id=batch_id,
                )

            item.record_id = record.id
            item.duplicate_of_record = False
            item.total_detections = record.total_detections
            item.avg_confidence = record.avg_confidence
            item.processing_time_ms = record.processing_time_ms
            item.status = "completed"
            item.completed_at = utcnow()
            db.commit()
        except Exception as exc:
            logger.warning("Batch %s item %s failed: %s", batch_id, item_id, exc)
            db.rollback()
            item = db.query(BatchJobItem).filter(BatchJobItem.id == item_id).first()
            if item is not None:
                item.status = "failed"
                item.error_message = str(exc)
                item.completed_at = utcnow()
                db.commit()
        finally:
            db.close()

    def _finalize_batch_row(self, batch_id: str) -> None:
        db = SessionLocal()
        try:
            batch = db.query(BatchJob).filter(BatchJob.id == batch_id).first()
            if batch is None:
                return
            cancel_event = self._get_cancel_event(batch_id)
            if cancel_event.is_set():
                for it in batch.items or []:
                    if it.status == "pending":
                        it.status = "cancelled"
                        it.completed_at = utcnow()
                db.flush()

            stats = compute_batch_aggregate_stats(batch)
            batch.completed_count = stats.successful_images
            batch.failed_count = stats.failed_images
            batch.cancelled_count = stats.cancelled_images
            batch.total_detections = stats.total_detections

            if stats.pending_images > 0 or stats.processing_images > 0:
                batch.status = "processing"
            else:
                batch.completed_at = utcnow()
                if stats.cancelled_images > 0 and cancel_event.is_set():
                    batch.status = "cancelled"
                elif stats.failed_images > 0 and stats.successful_images > 0:
                    batch.status = "partial_failed"
                elif stats.failed_images > 0 and stats.successful_images == 0:
                    batch.status = "failed"
                else:
                    batch.status = "completed"
            db.commit()
        finally:
            db.close()

    def _run_batch_worker(self, batch_id: str) -> None:
        try:
            db = SessionLocal()
            try:
                batch = db.query(BatchJob).filter(BatchJob.id == batch_id).first()
                if batch is None:
                    return
                concurrency = max(1, min(int(batch.worker_concurrency or 1), 2))
                pending_ids = [
                    it.id for it in sorted(batch.items or [], key=lambda x: x.item_index)
                    if it.status == "pending"
                ]
            finally:
                db.close()

            if pending_ids:
                with ThreadPoolExecutor(max_workers=concurrency) as pool:
                    futures = [pool.submit(self._process_one_item, batch_id, iid) for iid in pending_ids]
                    for fut in futures:
                        try:
                            fut.result()
                        except Exception as exc:
                            logger.error("Unexpected worker exception in batch %s: %s", batch_id, exc)

            self._finalize_batch_row(batch_id)
        finally:
            with self._lock:
                self._active_workers.discard(batch_id)

    def cancel_batch(self, db: Session, batch_id: str) -> BatchJob:
        batch = db.query(BatchJob).filter(BatchJob.id == batch_id).first()
        if batch is None:
            raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found.")

        cancel_event = self._get_cancel_event(batch_id)
        cancel_event.set()

        changed = False
        for it in batch.items or []:
            if it.status == "pending":
                it.status = "cancelled"
                it.completed_at = utcnow()
                changed = True

        with self._lock:
            worker_active = batch_id in self._active_workers

        if batch.status in {"pending", "processing"} or changed:
            stats = compute_batch_aggregate_stats(batch)
            batch.completed_count = stats.successful_images
            batch.failed_count = stats.failed_images
            batch.cancelled_count = stats.cancelled_images
            batch.total_detections = stats.total_detections
            if not worker_active and stats.processing_images == 0:
                batch.status = "cancelled"
                batch.completed_at = utcnow()
            db.commit()
            db.refresh(batch)

        return batch

    def retry_batch(self, db: Session, batch_id: str) -> BatchJob:
        batch = db.query(BatchJob).filter(BatchJob.id == batch_id).first()
        if batch is None:
            raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found.")
        if not model_manager.get_status().loaded:
            raise HTTPException(status_code=503, detail="AI model weights are not loaded.")

        # Signal any finishing worker thread and clear cancel BEFORE launching retry
        with self._lock:
            old_thread = self._worker_threads.get(batch_id)
        if old_thread is not None and old_thread.is_alive():
            old_thread.join(timeout=15.0)

        self._get_cancel_event(batch_id).clear()

        retryable = 0
        for it in batch.items or []:
            if it.status in {"failed", "cancelled"} and it.staged_file_path:
                resolved = resolve_storage_path(it.staged_file_path)
                if resolved and resolved.exists():
                    it.status = "pending"
                    it.error_message = None
                    it.started_at = None
                    it.completed_at = None
                    retryable += 1

        if retryable == 0:
            raise HTTPException(
                status_code=400,
                detail="No retryable items found (invalid or missing uploaded files must be re-uploaded).",
            )

        batch.status = "processing"
        batch.completed_at = None
        stats = compute_batch_aggregate_stats(batch)
        batch.completed_count = stats.successful_images
        batch.failed_count = stats.failed_images
        batch.cancelled_count = stats.cancelled_images
        db.commit()
        db.refresh(batch)

        self._launch_worker(batch_id)
        return batch


batch_job_manager = BatchQueueManager()
