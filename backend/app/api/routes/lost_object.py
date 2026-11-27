from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from sqlalchemy.orm import Session

from app.api.deps import get_or_create_settings
from app.core.config import (
    ALLOWED_IMAGE_EXTENSIONS,
    ALLOWED_VIDEO_EXTENSIONS,
    UPLOADS_IMAGES_DIR,
    UPLOADS_VIDEOS_DIR,
)
from app.core.security import resolve_storage_path, save_validated_upload
from app.db.database import get_db
from app.db.models import LostObjectAnalysisRecord
from app.schemas.lost_object import (
    LostObjectCapabilitiesResponse,
    LostObjectHistoryItem,
    LostObjectJobStatusResponse,
    LostObjectResultResponse,
)
from app.services.analytics_service import media_url
from app.services.lost_object_service import (
    analysis_to_response,
    build_capabilities_response,
    build_lost_object_report_csv,
    build_lost_object_report_html,
    delete_lost_object_analysis,
    lost_object_job_manager,
    resolve_target_match,
)
from app.services.model_adapter import model_manager

router = APIRouter(prefix="/lost-object", tags=["lost object finder"])


@router.get("/capabilities", response_model=LostObjectCapabilitiesResponse)
def get_lost_object_capabilities(db: Session = Depends(get_db)) -> LostObjectCapabilitiesResponse:
    settings = get_or_create_settings(db)
    max_video_mb = int(getattr(settings, "max_video_upload_mb", 250) or settings.max_upload_mb)
    return build_capabilities_response(max_video_mb=max_video_mb)


@router.post("/analyze", response_model=LostObjectJobStatusResponse)
async def start_lost_object_analysis(
    video: Optional[UploadFile] = File(default=None),
    media: Optional[UploadFile] = File(default=None),
    target_object: str = Form(...),
    target_category: str = Form(default="predefined"),
    target_description: Optional[str] = Form(default=None),
    confidence: Optional[float] = Form(default=None),
    frame_stride: Optional[int] = Form(default=None),
    enhance: bool = Form(default=True),
    high_res_refine: bool = Form(default=True),
    reference_image: Optional[UploadFile] = File(default=None),
    db: Session = Depends(get_db),
) -> LostObjectJobStatusResponse:
    upload = media or video
    if upload is None or not upload.filename:
        raise HTTPException(status_code=400, detail="Please upload an underwater image or video file.")

    settings = get_or_create_settings(db)
    conf = confidence if confidence is not None else settings.confidence_threshold
    if not (0.05 <= conf <= 0.95):
        raise HTTPException(status_code=400, detail="Confidence threshold must be between 0.05 and 0.95.")

    status = model_manager.get_status()
    has_ref = reference_image is not None and bool(reference_image.filename)

    if not status.loaded and not has_ref:
        raise HTTPException(
            status_code=503,
            detail=status.unavailable_reason
            or "AI model weights are not loaded and no reference image was provided.",
        )

    try:
        matched_classes, detection_mode, clean_target = resolve_target_match(
            target_object=target_object,
            supported_classes=status.supported_classes if status.loaded else [],
            has_reference_image=has_ref,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if detection_mode == "unsupported_target":
        supported_list = ", ".join(status.supported_classes) if status.supported_classes else "None loaded"
        raise HTTPException(
            status_code=422,
            detail=(
                f"Your selected object ('{clean_target}') is not currently supported by the active detection model "
                f"({status.model_name}; active classes: {supported_list}). "
                "Please choose a supported object, upload a reference image for visual similarity search, or configure a compatible custom model."
            ),
        )

    max_video_mb = int(getattr(settings, "max_video_upload_mb", 250) or settings.max_upload_mb)
    upload_ext = Path(upload.filename or "").suffix.lower()
    if upload_ext in ALLOWED_IMAGE_EXTENSIONS:
        media_type = "image"
        video_path, _, video_size = await save_validated_upload(
            upload=upload,
            dest_dir=UPLOADS_IMAGES_DIR,
            allowed_extensions=ALLOWED_IMAGE_EXTENSIONS,
            max_bytes=int(settings.max_upload_mb) * 1024 * 1024,
            media_kind="image",
        )
    else:
        media_type = "video"
        video_path, _, video_size = await save_validated_upload(
            upload=upload,
            dest_dir=UPLOADS_VIDEOS_DIR,
            allowed_extensions=ALLOWED_VIDEO_EXTENSIONS,
            max_bytes=max_video_mb * 1024 * 1024,
            media_kind="video",
        )

    ref_path = None
    if has_ref and reference_image is not None:
        try:
            ref_path, _, _ = await save_validated_upload(
                upload=reference_image,
                dest_dir=UPLOADS_IMAGES_DIR,
                allowed_extensions=ALLOWED_IMAGE_EXTENSIONS,
                max_bytes=int(settings.max_upload_mb) * 1024 * 1024,
                media_kind="image",
            )
        except Exception:
            video_path.unlink(missing_ok=True)
            raise

    try:
        rec = lost_object_job_manager.start_analysis(
            db=db,
            video_path=video_path,
            video_filename=upload.filename or video_path.name,
            video_size_bytes=video_size,
            media_type=media_type,
            target_name=clean_target,
            target_category=target_category,
            target_description=(target_description or "").strip() or None,
            detection_mode=detection_mode,
            matched_yolo_classes=matched_classes,
            reference_image_path=ref_path,
            confidence_threshold=conf,
            frame_stride=frame_stride,
            enhance=enhance,
            high_res_refine=high_res_refine,
        )
    except ValueError as exc:
        video_path.unlink(missing_ok=True)
        if ref_path:
            ref_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        video_path.unlink(missing_ok=True)
        if ref_path:
            ref_path.unlink(missing_ok=True)
        raise HTTPException(status_code=507, detail=str(exc)) from exc

    return LostObjectJobStatusResponse(
        analysis_id=rec.id,
        status=rec.status,
        current_stage=rec.current_stage,
        progress_pct=rec.progress_pct,
        frames_analyzed=rec.frames_analyzed,
        total_frames=rec.total_frames,
        eta_seconds=lost_object_job_manager.get_eta(rec.id),
        detection_count=rec.detection_count,
        error_message=rec.error_message,
        result=None,
    )


@router.get("/jobs/{analysis_id}", response_model=LostObjectJobStatusResponse)
def get_lost_object_job_status(analysis_id: str, db: Session = Depends(get_db)) -> LostObjectJobStatusResponse:
    rec = db.query(LostObjectAnalysisRecord).filter(LostObjectAnalysisRecord.id == analysis_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Lost object analysis job not found.")
    result = analysis_to_response(rec) if rec.status in {"completed", "failed", "cancelled"} else None
    return LostObjectJobStatusResponse(
        analysis_id=rec.id,
        status=rec.status,
        current_stage=rec.current_stage,
        progress_pct=rec.progress_pct,
        frames_analyzed=rec.frames_analyzed,
        total_frames=rec.total_frames,
        eta_seconds=lost_object_job_manager.get_eta(rec.id),
        detection_count=rec.detection_count,
        error_message=rec.error_message,
        result=result,
    )


@router.post("/jobs/{analysis_id}/cancel", response_model=LostObjectJobStatusResponse)
def cancel_lost_object_job(analysis_id: str, db: Session = Depends(get_db)) -> LostObjectJobStatusResponse:
    rec = lost_object_job_manager.cancel_job(db, analysis_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Lost object analysis job not found.")
    return LostObjectJobStatusResponse(
        analysis_id=rec.id,
        status=rec.status,
        current_stage=rec.current_stage,
        progress_pct=rec.progress_pct,
        frames_analyzed=rec.frames_analyzed,
        total_frames=rec.total_frames,
        eta_seconds=None,
        detection_count=rec.detection_count,
        error_message=rec.error_message,
        result=analysis_to_response(rec),
    )


@router.get("/history", response_model=List[LostObjectHistoryItem])
def list_lost_object_history(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> List[LostObjectHistoryItem]:
    rows = (
        db.query(LostObjectAnalysisRecord)
        .order_by(LostObjectAnalysisRecord.created_at.desc())
        .limit(limit)
        .all()
    )
    out: List[LostObjectHistoryItem] = []
    for r in rows:
        best_url = None
        if r.detections:
            best = next((d for d in r.detections if d.id == r.best_detection_id), r.detections[0])
            best_url = media_url(best.evidence_image_path)
        out.append(
            LostObjectHistoryItem(
                analysis_id=r.id,
                video_filename=r.video_filename,
                target_name=r.target_name,
                detection_mode=r.detection_mode,
                status=r.status,
                video_duration_sec=r.video_duration_sec,
                frames_analyzed=r.frames_analyzed,
                detection_count=r.detection_count,
                unique_tracks=r.unique_tracks,
                highest_confidence=r.highest_confidence,
                created_at=r.created_at,
                best_evidence_url=best_url,
            )
        )
    return out


@router.get("/{analysis_id}", response_model=LostObjectResultResponse)
def get_lost_object_analysis(analysis_id: str, db: Session = Depends(get_db)) -> LostObjectResultResponse:
    rec = db.query(LostObjectAnalysisRecord).filter(LostObjectAnalysisRecord.id == analysis_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Lost object analysis record not found.")
    return analysis_to_response(rec)


@router.delete("/{analysis_id}")
def remove_lost_object_analysis(analysis_id: str, db: Session = Depends(get_db)) -> dict:
    deleted = delete_lost_object_analysis(db, analysis_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Lost object analysis record not found.")
    return {"deleted": True, "analysis_id": analysis_id}


@router.get("/{analysis_id}/frames/{item_id}/download")
def download_detection_frame(
    analysis_id: str,
    item_id: int,
    mode: str = Query(default="highlighted", pattern="^(highlighted|original|crop)$"),
    db: Session = Depends(get_db),
):
    rec = db.query(LostObjectAnalysisRecord).filter(LostObjectAnalysisRecord.id == analysis_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Lost object analysis record not found.")
    item = next((d for d in rec.detections if d.id == item_id), None)
    if not item:
        raise HTTPException(status_code=404, detail="Detection frame not found.")

    rel = (
        item.evidence_image_path
        if mode == "highlighted"
        else (item.original_frame_path if mode == "original" else item.crop_image_path)
    )
    resolved = resolve_storage_path(rel)
    if not resolved or not resolved.exists():
        raise HTTPException(status_code=404, detail="Frame image file not found on storage.")
    return FileResponse(
        path=str(resolved),
        media_type="image/jpeg",
        filename=f"lost_object_{mode}_f{item.frame_index}_{analysis_id[:8]}.jpg",
    )


@router.get("/{analysis_id}/export")
def export_lost_object_report(
    analysis_id: str,
    format: str = Query(default="html", pattern="^(html|json|csv)$"),
    db: Session = Depends(get_db),
):
    rec = db.query(LostObjectAnalysisRecord).filter(LostObjectAnalysisRecord.id == analysis_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Lost object analysis record not found.")
    res = analysis_to_response(rec)

    if format == "csv":
        return Response(
            content=build_lost_object_report_csv(res),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="lost_object_report_{analysis_id[:8]}.csv"'},
        )
    if format == "json":
        return Response(
            content=json.dumps(res.model_dump(mode="json"), indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="lost_object_report_{analysis_id[:8]}.json"'},
        )
    return HTMLResponse(
        content=build_lost_object_report_html(res),
        headers={"Content-Disposition": f'attachment; filename="lost_object_report_{analysis_id[:8]}.html"'},
    )
