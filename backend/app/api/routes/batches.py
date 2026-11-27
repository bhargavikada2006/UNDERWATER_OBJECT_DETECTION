from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_or_create_settings
from app.core.security import resolve_storage_path
from app.db.database import get_db
from app.db.models import BatchJob, DetectionRecord
from app.schemas.detection import BatchHistorySummary, BatchJobResponse
from app.services.batch_service import (
    batch_job_manager,
    batch_to_history_summary,
    batch_to_response,
    batch_to_summary_csv,
    batch_to_zip_bytes,
)

router = APIRouter(prefix="/batches", tags=["batch processing"])


@router.post("", response_model=BatchJobResponse)
async def create_batch_job(
    files: List[UploadFile] = File(...),
    confidence: Optional[float] = Form(default=None),
    iou: Optional[float] = Form(default=None),
    enhance: bool = Form(default=False),
    batch_name: Optional[str] = Form(default=None),
    client_request_id: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
) -> BatchJobResponse:
    settings = get_or_create_settings(db)
    conf = confidence if confidence is not None else settings.confidence_threshold
    iou_val = iou if iou is not None else settings.iou_threshold
    if not (0.05 <= conf <= 0.95) or not (0.1 <= iou_val <= 0.95):
        raise HTTPException(status_code=400, detail="Confidence must be [0.05, 0.95] and IoU must be [0.10, 0.95].")

    max_bytes = int(settings.max_upload_mb) * 1024 * 1024
    batch = await batch_job_manager.enqueue_batch(
        db=db,
        files=files,
        confidence_threshold=conf,
        iou_threshold=iou_val,
        enhance=enhance,
        max_bytes=max_bytes,
        batch_name=batch_name,
        client_request_id=client_request_id,
    )
    return batch_to_response(batch)


@router.get("", response_model=List[BatchHistorySummary])
def list_batch_jobs(
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
) -> List[BatchHistorySummary]:
    batches = db.query(BatchJob).order_by(BatchJob.created_at.desc()).limit(limit).all()
    return [batch_to_history_summary(b) for b in batches]


@router.get("/{batch_id}", response_model=BatchJobResponse)
def get_batch_job(batch_id: str, db: Session = Depends(get_db)) -> BatchJobResponse:
    batch = db.query(BatchJob).filter(BatchJob.id == batch_id).first()
    if batch is None:
        raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found.")
    return batch_to_response(batch)


@router.post("/{batch_id}/cancel", response_model=BatchJobResponse)
def cancel_batch_job(batch_id: str, db: Session = Depends(get_db)) -> BatchJobResponse:
    batch = batch_job_manager.cancel_batch(db, batch_id)
    return batch_to_response(batch)


@router.post("/{batch_id}/retry", response_model=BatchJobResponse)
def retry_batch_job(batch_id: str, db: Session = Depends(get_db)) -> BatchJobResponse:
    batch = batch_job_manager.retry_batch(db, batch_id)
    return batch_to_response(batch)


@router.delete("/{batch_id}")
def delete_batch_job(batch_id: str, db: Session = Depends(get_db)) -> dict[str, object]:
    batch = db.query(BatchJob).filter(BatchJob.id == batch_id).first()
    if batch is None:
        raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found.")

    # Cancel active work first if still running
    if batch.status in {"pending", "processing"}:
        batch_job_manager.cancel_batch(db, batch_id)

    # Clean up batch-owned detection records and their media
    batch_records = db.query(DetectionRecord).filter(DetectionRecord.batch_id == batch_id).all()
    for rec in batch_records:
        for rel in (rec.original_file_path, rec.processed_file_path):
            resolved = resolve_storage_path(rel)
            if resolved and resolved.exists() and resolved.is_file():
                resolved.unlink(missing_ok=True)
        db.delete(rec)

    for it in batch.items or []:
        if it.staged_file_path:
            resolved = resolve_storage_path(it.staged_file_path)
            if resolved and resolved.exists() and resolved.is_file():
                resolved.unlink(missing_ok=True)

    db.delete(batch)
    db.commit()
    return {"deleted": True, "batch_id": batch_id}


@router.get("/{batch_id}/export/csv")
def export_batch_csv(batch_id: str, db: Session = Depends(get_db)) -> Response:
    batch = db.query(BatchJob).filter(BatchJob.id == batch_id).first()
    if batch is None:
        raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found.")
    csv_content = batch_to_summary_csv(batch)
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="batch_{batch_id[:8]}_summary.csv"'},
    )


@router.get("/{batch_id}/export/zip")
def export_batch_zip(batch_id: str, db: Session = Depends(get_db)) -> Response:
    batch = db.query(BatchJob).filter(BatchJob.id == batch_id).first()
    if batch is None:
        raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found.")
    zip_bytes = batch_to_zip_bytes(batch)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="aquavision_batch_{batch_id[:8]}.zip"'},
    )
