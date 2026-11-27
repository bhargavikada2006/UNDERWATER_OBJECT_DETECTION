from __future__ import annotations

import uuid
from typing import List, Optional

import cv2
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from app.api.deps import get_or_create_settings, record_to_response
from app.core.config import (
    ALLOWED_IMAGE_EXTENSIONS,
    ALLOWED_VIDEO_EXTENSIONS,
    ENHANCED_IMAGES_DIR,
    UPLOADS_IMAGES_DIR,
    UPLOADS_VIDEOS_DIR,
)
from app.core.security import resolve_storage_path, save_validated_upload, to_storage_relative
from app.db.database import get_db
from app.db.models import DetectionRecord, EnhancementRecord
from app.schemas.detection import (
    BatchDetectionResponse,
    BatchFileResult,
    BoundingBox,
    DetectionItemOut,
    DetectionRecordResponse,
    EnhancementCompareDetectResponse,
    EnhancementDetectionSide,
    EnhancementResponse,
    ImageComparisonResponse,
    PixelMeasurements,
    SceneMetricsOut,
    VideoJobStatusResponse,
)
from app.services.analytics_service import media_url
from app.services.batch_service import process_single_image_to_record
from app.services.comparison_service import (
    compare_detection_records,
    comparison_to_csv,
    comparison_to_html_report,
)
from app.services.image_processor import (
    clamp_detection_to_frame,
    compute_pixel_measurements,
    compute_scene_metrics,
    draw_detections_on_image,
    enhance_underwater_image,
    load_image_bgr,
)
from app.services.model_adapter import model_manager
from app.services.video_processor import video_job_manager

router = APIRouter(tags=["detection & enhancement"])


def _ensure_model_ready() -> None:
    status = model_manager.get_status()
    if not status.loaded:
        raise HTTPException(
            status_code=503,
            detail=status.unavailable_reason or "AI model weights are not loaded. Download or configure weights first.",
        )


@router.post("/detect/image", response_model=DetectionRecordResponse)
async def detect_image(
    file: UploadFile = File(...),
    confidence: Optional[float] = Form(default=None),
    iou: Optional[float] = Form(default=None),
    enhance: bool = Form(default=False),
    force_reanalyze: bool = Form(default=False),
    classes_filter: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
) -> DetectionRecordResponse:
    _ensure_model_ready()
    settings = get_or_create_settings(db)
    conf = confidence if confidence is not None else settings.confidence_threshold
    iou_val = iou if iou is not None else settings.iou_threshold
    if not (0.05 <= conf <= 0.95) or not (0.1 <= iou_val <= 0.95):
        raise HTTPException(status_code=400, detail="Confidence must be [0.05, 0.95] and IoU must be [0.10, 0.95].")

    allowed_classes = (
        [c.strip() for c in classes_filter.split(",") if c.strip()]
        if classes_filter and classes_filter.strip()
        else None
    )

    max_bytes = int(settings.max_upload_mb) * 1024 * 1024
    saved_path, file_hash, file_size = await save_validated_upload(
        upload=file,
        dest_dir=UPLOADS_IMAGES_DIR,
        allowed_extensions=ALLOWED_IMAGE_EXTENSIONS,
        max_bytes=max_bytes,
        media_kind="image",
    )

    if not force_reanalyze and not allowed_classes:
        existing = (
            db.query(DetectionRecord)
            .filter(
                DetectionRecord.media_type == "image",
                DetectionRecord.file_hash == file_hash,
                DetectionRecord.confidence_threshold == conf,
                DetectionRecord.iou_threshold == iou_val,
                DetectionRecord.enhanced_applied == enhance,
                DetectionRecord.model_version == model_manager.get_status().model_version,
            )
            .order_by(DetectionRecord.upload_timestamp.desc())
            .first()
        )
        if existing is not None:
            saved_path.unlink(missing_ok=True)
            return record_to_response(existing, duplicate_of_existing=True)

    try:
        record = process_single_image_to_record(
            db=db,
            image_path=saved_path,
            original_filename=file.filename or saved_path.name,
            file_hash=file_hash,
            file_size_bytes=file_size,
            confidence_threshold=conf,
            iou_threshold=iou_val,
            enhance=enhance,
            allowed_classes=allowed_classes,
        )
    except ValueError as exc:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return record_to_response(record)


@router.post("/detect/video", response_model=VideoJobStatusResponse)
async def detect_video(
    file: UploadFile = File(...),
    confidence: Optional[float] = Form(default=None),
    iou: Optional[float] = Form(default=None),
    frame_stride: Optional[int] = Form(default=None),
    enhance: bool = Form(default=False),
    draw_trajectories: bool = Form(default=True),
    db: Session = Depends(get_db),
) -> VideoJobStatusResponse:
    _ensure_model_ready()
    settings = get_or_create_settings(db)
    conf = confidence if confidence is not None else settings.confidence_threshold
    iou_val = iou if iou is not None else settings.iou_threshold
    stride = frame_stride if frame_stride is not None else settings.video_frame_stride
    if stride < 1 or stride > 60:
        raise HTTPException(status_code=400, detail="Frame stride must be between 1 and 60.")

    max_bytes = int(getattr(settings, "max_video_upload_mb", 250) or settings.max_upload_mb) * 1024 * 1024
    saved_path, file_hash, file_size = await save_validated_upload(
        upload=file,
        dest_dir=UPLOADS_VIDEOS_DIR,
        allowed_extensions=ALLOWED_VIDEO_EXTENSIONS,
        max_bytes=max_bytes,
        media_kind="video",
    )

    try:
        job = video_job_manager.start_job(
            video_path=saved_path,
            original_filename=file.filename or saved_path.name,
            file_hash=file_hash,
            file_size_bytes=file_size,
            confidence_threshold=conf,
            iou_threshold=iou_val,
            frame_stride=stride,
            enhance=enhance,
            draw_trajectories=draw_trajectories,
        )
    except OSError as exc:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=507, detail=str(exc)) from exc

    return VideoJobStatusResponse(
        job_id=job.job_id,
        status=job.status,
        progress_pct=job.progress_pct,
        processed_frames=job.processed_frames,
        total_frames=job.total_frames,
        sampled_frames=job.sampled_frames,
        processing_fps=job.processing_fps,
        eta_seconds=job.eta_seconds,
        message=job.message,
    )


@router.get("/detect/video/{job_id}", response_model=VideoJobStatusResponse)
def get_video_job_status(job_id: str, db: Session = Depends(get_db)) -> VideoJobStatusResponse:
    job = video_job_manager.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Video processing job '{job_id}' not found.")

    result_payload: Optional[DetectionRecordResponse] = None
    if job.status == "completed" and job.record_id:
        record = db.query(DetectionRecord).filter(DetectionRecord.id == job.record_id).first()
        if record:
            result_payload = record_to_response(record)

    return VideoJobStatusResponse(
        job_id=job.job_id,
        status=job.status,
        progress_pct=job.progress_pct,
        processed_frames=job.processed_frames,
        total_frames=job.total_frames,
        sampled_frames=job.sampled_frames,
        processing_fps=job.processing_fps,
        eta_seconds=job.eta_seconds,
        message=job.message,
        record_id=job.record_id,
        result=result_payload,
        error=job.error,
    )


@router.post("/detect/video/{job_id}/cancel", response_model=VideoJobStatusResponse)
def cancel_video_job(job_id: str) -> VideoJobStatusResponse:
    job = video_job_manager.cancel_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Video processing job '{job_id}' not found.")
    return VideoJobStatusResponse(
        job_id=job.job_id,
        status=job.status,
        progress_pct=job.progress_pct,
        processed_frames=job.processed_frames,
        total_frames=job.total_frames,
        sampled_frames=job.sampled_frames,
        processing_fps=job.processing_fps,
        eta_seconds=job.eta_seconds,
        message=job.message,
        record_id=job.record_id,
        error=job.error,
    )


@router.post("/detect/batch", response_model=BatchDetectionResponse)
async def detect_batch(
    files: List[UploadFile] = File(...),
    confidence: Optional[float] = Form(default=None),
    iou: Optional[float] = Form(default=None),
    enhance: bool = Form(default=False),
    db: Session = Depends(get_db),
) -> BatchDetectionResponse:
    _ensure_model_ready()
    if not files:
        raise HTTPException(status_code=400, detail="At least one image file is required for batch processing.")
    if len(files) > 25:
        raise HTTPException(status_code=400, detail="Batch processing supports up to 25 images per request.")

    settings = get_or_create_settings(db)
    conf = confidence if confidence is not None else settings.confidence_threshold
    iou_val = iou if iou is not None else settings.iou_threshold
    max_bytes = int(settings.max_upload_mb) * 1024 * 1024

    results: List[BatchFileResult] = []
    agg_counts: dict[str, int] = {}
    succeeded = 0
    failed = 0
    total_det = 0

    for up in files:
        fname = up.filename or "unknown"
        try:
            saved_path, file_hash, file_size = await save_validated_upload(
                upload=up,
                dest_dir=UPLOADS_IMAGES_DIR,
                allowed_extensions=ALLOWED_IMAGE_EXTENSIONS,
                max_bytes=max_bytes,
                media_kind="image",
            )
            record = process_single_image_to_record(
                db=db,
                image_path=saved_path,
                original_filename=fname,
                file_hash=file_hash,
                file_size_bytes=file_size,
                confidence_threshold=conf,
                iou_threshold=iou_val,
                enhance=enhance,
            )
            succeeded += 1
            total_det += record.total_detections
            for cls_name, cnt in (record.class_counts or {}).items():
                agg_counts[cls_name] = agg_counts.get(cls_name, 0) + int(cnt)
            results.append(
                BatchFileResult(
                    filename=fname,
                    status="completed",
                    record_id=record.id,
                    total_detections=record.total_detections,
                    avg_confidence=record.avg_confidence,
                    class_counts=record.class_counts or {},
                    processed_url=media_url(record.processed_file_path),
                )
            )
        except Exception as exc:
            failed += 1
            detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
            results.append(BatchFileResult(filename=fname, status="failed", error=str(detail)))

    return BatchDetectionResponse(
        total_files=len(files),
        succeeded=succeeded,
        failed=failed,
        total_detections=total_det,
        aggregate_class_counts=agg_counts,
        results=results,
    )


@router.post("/enhance", response_model=EnhancementResponse)
async def enhance_image(
    file: Optional[UploadFile] = File(default=None),
    original_rel_path: Optional[str] = Form(default=None),
    preset_name: str = Form(default="Custom"),
    white_balance: bool = Form(default=True),
    red_compensation: float = Form(default=0.35),
    clahe_clip: float = Form(default=2.2),
    sharpen_amount: float = Form(default=0.25),
    brightness: float = Form(default=0.0),
    contrast: float = Form(default=1.0),
    saturation: float = Form(default=1.0),
    gamma: float = Form(default=1.0),
    denoise_strength: float = Form(default=0.0),
    haze_removal: float = Form(default=0.0),
    intensity: float = Form(default=1.0),
    save_record: bool = Form(default=False),
    db: Session = Depends(get_db),
) -> EnhancementResponse:
    settings = get_or_create_settings(db)
    max_bytes = int(settings.max_upload_mb) * 1024 * 1024

    if file is not None:
        saved_path, _hash, _size = await save_validated_upload(
            upload=file,
            dest_dir=UPLOADS_IMAGES_DIR,
            allowed_extensions=ALLOWED_IMAGE_EXTENSIONS,
            max_bytes=max_bytes,
            media_kind="image",
        )
        source_filename = file.filename or saved_path.name
    elif original_rel_path:
        resolved = resolve_storage_path(original_rel_path)
        if resolved is None or not resolved.exists():
            raise HTTPException(status_code=404, detail="Original image file could not be located.")
        saved_path = resolved
        source_filename = resolved.name
    else:
        raise HTTPException(status_code=400, detail="An uploaded image file or existing original_rel_path is required.")

    try:
        bgr = load_image_bgr(saved_path)
    except ValueError as exc:
        if file is not None:
            saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    config_payload = {
        "preset_name": preset_name,
        "white_balance": white_balance,
        "red_compensation": max(0.0, min(1.0, red_compensation)),
        "clahe_clip": max(0.0, min(6.0, clahe_clip)),
        "sharpen_amount": max(0.0, min(1.0, sharpen_amount)),
        "brightness": max(-60.0, min(60.0, brightness)),
        "contrast": max(0.4, min(2.2, contrast)),
        "saturation": max(0.2, min(2.2, saturation)),
        "gamma": max(0.4, min(2.5, gamma)),
        "denoise_strength": max(0.0, min(1.0, denoise_strength)),
        "haze_removal": max(0.0, min(1.0, haze_removal)),
        "intensity": max(0.0, min(1.0, intensity)),
    }

    before_metrics = compute_scene_metrics(bgr)
    enhanced_bgr, ops = enhance_underwater_image(
        bgr,
        white_balance=config_payload["white_balance"],
        red_compensation=config_payload["red_compensation"],
        clahe_clip=config_payload["clahe_clip"],
        sharpen_amount=config_payload["sharpen_amount"],
        brightness=config_payload["brightness"],
        contrast=config_payload["contrast"],
        saturation=config_payload["saturation"],
        gamma=config_payload["gamma"],
        denoise_strength=config_payload["denoise_strength"],
        haze_removal=config_payload["haze_removal"],
        intensity=config_payload["intensity"],
    )
    after_metrics = compute_scene_metrics(enhanced_bgr)

    ENHANCED_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    enh_name = f"enhanced_{uuid.uuid4().hex[:8]}_{saved_path.stem}.png"
    enh_path = ENHANCED_IMAGES_DIR / enh_name
    cv2.imwrite(str(enh_path), enhanced_bgr)

    orig_rel = to_storage_relative(saved_path)
    enh_rel = to_storage_relative(enh_path)

    enhancement_id = None
    created_at = None
    if save_record:
        rec = EnhancementRecord(
            filename=source_filename,
            preset_name=preset_name,
            config=config_payload,
            operations_applied=ops,
            before_metrics=before_metrics,
            after_metrics=after_metrics,
            original_file_path=orig_rel,
            enhanced_file_path=enh_rel,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        enhancement_id = rec.id
        created_at = rec.created_at

    h, w = enhanced_bgr.shape[:2]
    return EnhancementResponse(
        enhancement_id=enhancement_id,
        original_url=media_url(orig_rel) or "",
        enhanced_url=media_url(enh_rel) or "",
        original_rel_path=orig_rel,
        enhanced_rel_path=enh_rel,
        filename=source_filename,
        preset_name=preset_name,
        width_px=w,
        height_px=h,
        before_metrics=SceneMetricsOut(**before_metrics),
        after_metrics=SceneMetricsOut(**after_metrics),
        operations_applied=ops,
        config=config_payload,
        saved=save_record,
        created_at=created_at,
    )


@router.get("/enhance/history")
def list_saved_enhancements(db: Session = Depends(get_db)) -> dict[str, object]:
    rows = db.query(EnhancementRecord).order_by(EnhancementRecord.created_at.desc()).limit(25).all()
    return {
        "records": [
            {
                "id": r.id,
                "filename": r.filename,
                "preset_name": r.preset_name,
                "operations_applied": r.operations_applied,
                "original_url": media_url(r.original_file_path),
                "enhanced_url": media_url(r.enhanced_file_path),
                "created_at": r.created_at,
            }
            for r in rows
        ]
    }


def _run_side_inference(bgr, confidence: float, iou_val: float, prefix: str) -> tuple[EnhancementDetectionSide, str, str, str]:
    h, w = bgr.shape[:2]
    output = model_manager.predict(image_bgr=bgr, confidence_threshold=confidence, iou_threshold=iou_val)
    clamped = [clamp_detection_to_frame(d, w, h) for d in output.detections]
    annotated = draw_detections_on_image(bgr, clamped)

    ENHANCED_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    out_path = ENHANCED_IMAGES_DIR / f"{prefix}_{uuid.uuid4().hex[:8]}.jpg"
    cv2.imwrite(str(out_path), annotated)

    class_counts: dict[str, int] = {}
    confs: list[float] = []
    items_out: list[DetectionItemOut] = []
    for idx, det in enumerate(clamped, start=1):
        class_counts[det.class_name] = class_counts.get(det.class_name, 0) + 1
        confs.append(det.confidence)
        pm = compute_pixel_measurements(det, w, h)
        items_out.append(
            DetectionItemOut(
                id=idx,
                frame_index=0,
                class_id=det.class_id,
                class_name=det.class_name,
                category=det.category,
                confidence=det.confidence,
                bbox=BoundingBox(x1=det.x1, y1=det.y1, x2=det.x2, y2=det.y2),
                measurements=PixelMeasurements(
                    width_px=float(pm["pixel_width"]),
                    height_px=float(pm["pixel_height"]),
                    area_px2=float(pm["pixel_area"]),
                    frame_coverage_pct=float(pm["frame_coverage_pct"]),
                    center_x_px=float(pm["center_x"]),
                    center_y_px=float(pm["center_y"]),
                    aspect_ratio=float(pm["aspect_ratio"]),
                    relative_position=str(pm["relative_position"]),
                ),
            )
        )

    avg_conf = round(sum(confs) / len(confs), 4) if confs else 0.0
    side = EnhancementDetectionSide(
        total_detections=len(items_out),
        avg_confidence=avg_conf,
        class_counts=class_counts,
        annotated_url=media_url(to_storage_relative(out_path)) or "",
        processing_time_ms=output.inference_time_ms,
        items=items_out,
    )
    return side, output.model_name, output.model_version, output.device


@router.post("/enhance/compare-detect", response_model=EnhancementCompareDetectResponse)
def compare_detections_before_after(
    original_rel_path: str = Form(...),
    enhanced_rel_path: str = Form(...),
    confidence: Optional[float] = Form(default=None),
    iou: Optional[float] = Form(default=None),
    db: Session = Depends(get_db),
) -> EnhancementCompareDetectResponse:
    """Run the active AI model on both the original and enhanced images to compare real detection outcomes."""
    _ensure_model_ready()
    settings = get_or_create_settings(db)
    conf = confidence if confidence is not None else settings.confidence_threshold
    iou_val = iou if iou is not None else settings.iou_threshold

    orig_path = resolve_storage_path(original_rel_path)
    enh_path = resolve_storage_path(enhanced_rel_path)
    if orig_path is None or not orig_path.exists() or enh_path is None or not enh_path.exists():
        raise HTTPException(status_code=404, detail="Original or enhanced image file could not be located.")

    orig_bgr = load_image_bgr(orig_path)
    enh_bgr = load_image_bgr(enh_path)

    orig_side, model_name, model_version, device = _run_side_inference(orig_bgr, conf, iou_val, "cmp_orig")
    enh_side, _, _, _ = _run_side_inference(enh_bgr, conf, iou_val, "cmp_enh")

    all_classes = sorted(set(orig_side.class_counts.keys()) | set(enh_side.class_counts.keys()))
    diffs = {
        cls: {
            "original": orig_side.class_counts.get(cls, 0),
            "enhanced": enh_side.class_counts.get(cls, 0),
            "delta": enh_side.class_counts.get(cls, 0) - orig_side.class_counts.get(cls, 0),
        }
        for cls in all_classes
    }

    return EnhancementCompareDetectResponse(
        model_name=model_name,
        model_version=model_version,
        device=device,
        original=orig_side,
        enhanced=enh_side,
        class_count_diffs=diffs,
        confidence_delta=round(enh_side.avg_confidence - orig_side.avg_confidence, 4),
    )


@router.post("/scene/analyze", response_model=SceneMetricsOut)
async def analyze_scene_only(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> SceneMetricsOut:
    """Compute real optical & color-cast metrics on an uploaded image (works even without model weights)."""
    settings = get_or_create_settings(db)
    max_bytes = int(settings.max_upload_mb) * 1024 * 1024
    saved_path, _hash, _size = await save_validated_upload(
        upload=file,
        dest_dir=UPLOADS_IMAGES_DIR,
        allowed_extensions=ALLOWED_IMAGE_EXTENSIONS,
        max_bytes=max_bytes,
        media_kind="image",
    )
    try:
        bgr = load_image_bgr(saved_path)
        metrics = compute_scene_metrics(bgr)
    finally:
        saved_path.unlink(missing_ok=True)
    return SceneMetricsOut(**metrics)


async def _get_or_process_compare_image(
    upload: UploadFile,
    conf: float,
    iou_val: float,
    max_bytes: int,
    db: Session,
) -> DetectionRecord:
    saved_path, file_hash, file_size = await save_validated_upload(
        upload=upload,
        dest_dir=UPLOADS_IMAGES_DIR,
        allowed_extensions=ALLOWED_IMAGE_EXTENSIONS,
        max_bytes=max_bytes,
        media_kind="image",
    )
    existing = (
        db.query(DetectionRecord)
        .filter(
            DetectionRecord.media_type == "image",
            DetectionRecord.file_hash == file_hash,
            DetectionRecord.confidence_threshold == conf,
            DetectionRecord.iou_threshold == iou_val,
            DetectionRecord.enhanced_applied == False,  # noqa: E712
            DetectionRecord.model_version == model_manager.get_status().model_version,
        )
        .order_by(DetectionRecord.upload_timestamp.desc())
        .first()
    )
    if existing is not None:
        saved_path.unlink(missing_ok=True)
        return existing

    try:
        return process_single_image_to_record(
            db=db,
            image_path=saved_path,
            original_filename=upload.filename or saved_path.name,
            file_hash=file_hash,
            file_size_bytes=file_size,
            confidence_threshold=conf,
            iou_threshold=iou_val,
            enhance=False,
        )
    except ValueError as exc:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/compare/analyze", response_model=ImageComparisonResponse)
async def compare_two_images(
    file_a: UploadFile = File(...),
    file_b: UploadFile = File(...),
    confidence: Optional[float] = Form(default=None),
    iou: Optional[float] = Form(default=None),
    attempt_alignment: bool = Form(default=False),
    db: Session = Depends(get_db),
) -> ImageComparisonResponse:
    """Independently run real inference on Image A and Image B and return structured comparison."""
    _ensure_model_ready()
    settings = get_or_create_settings(db)
    conf = confidence if confidence is not None else settings.confidence_threshold
    iou_val = iou if iou is not None else settings.iou_threshold
    max_bytes = int(settings.max_upload_mb) * 1024 * 1024

    rec_a = await _get_or_process_compare_image(file_a, conf, iou_val, max_bytes, db)
    rec_b = await _get_or_process_compare_image(file_b, conf, iou_val, max_bytes, db)
    return compare_detection_records(rec_a, rec_b, attempt_alignment=attempt_alignment)


@router.get("/compare/records", response_model=ImageComparisonResponse)
def compare_stored_records(
    record_a_id: str = Query(...),
    record_b_id: str = Query(...),
    attempt_alignment: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> ImageComparisonResponse:
    rec_a = db.query(DetectionRecord).filter(DetectionRecord.id == record_a_id).first()
    rec_b = db.query(DetectionRecord).filter(DetectionRecord.id == record_b_id).first()
    if rec_a is None or rec_b is None:
        raise HTTPException(status_code=404, detail="One or both comparison records were not found.")
    return compare_detection_records(rec_a, rec_b, attempt_alignment=attempt_alignment)


@router.get("/compare/export/csv")
def export_comparison_csv(
    record_a_id: str = Query(...),
    record_b_id: str = Query(...),
    db: Session = Depends(get_db),
) -> Response:
    rec_a = db.query(DetectionRecord).filter(DetectionRecord.id == record_a_id).first()
    rec_b = db.query(DetectionRecord).filter(DetectionRecord.id == record_b_id).first()
    if rec_a is None or rec_b is None:
        raise HTTPException(status_code=404, detail="One or both comparison records were not found.")
    cmp = compare_detection_records(rec_a, rec_b, attempt_alignment=False)
    return Response(
        content=comparison_to_csv(cmp),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="aquavision_comparison.csv"'},
    )


@router.get("/compare/export/report")
def export_comparison_report(
    record_a_id: str = Query(...),
    record_b_id: str = Query(...),
    db: Session = Depends(get_db),
) -> Response:
    rec_a = db.query(DetectionRecord).filter(DetectionRecord.id == record_a_id).first()
    rec_b = db.query(DetectionRecord).filter(DetectionRecord.id == record_b_id).first()
    if rec_a is None or rec_b is None:
        raise HTTPException(status_code=404, detail="One or both comparison records were not found.")
    cmp = compare_detection_records(rec_a, rec_b, attempt_alignment=False)
    return HTMLResponse(
        content=comparison_to_html_report(cmp),
        headers={"Content-Disposition": 'attachment; filename="aquavision_comparison_report.html"'},
    )
