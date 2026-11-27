from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import record_to_response
from app.core.config import PROCESSED_IMAGES_DIR, PROCESSED_VIDEOS_DIR, UPLOADS_IMAGES_DIR, UPLOADS_VIDEOS_DIR
from app.core.security import resolve_storage_path
from app.db.database import get_db
from app.db.models import BatchJob, BatchJobItem, DetectionRecord, EnhancementRecord
from app.schemas.detection import (
    BulkDeleteRequest,
    BulkDeleteResponse,
    DetectionRecordResponse,
    HistoryFilterOptions,
    HistoryListItem,
    HistoryListResponse,
)
from app.services.analytics_service import media_url
from app.services.taxonomy import CATEGORY_ORDER, CATEGORY_OTHER, map_class_to_category

router = APIRouter(prefix="/history", tags=["history"])


def _parse_date(date_str: Optional[str], end_of_day: bool = False) -> Optional[datetime]:
    if not date_str or not date_str.strip():
        return None
    dt = datetime.strptime(date_str.strip(), "%Y-%m-%d")
    if end_of_day:
        return dt.replace(hour=23, minute=59, second=59, microsecond=999999)
    return dt.replace(hour=0, minute=0, second=0, microsecond=0)


def _is_path_referenced_elsewhere(db: Session, rel_path: str, excluding_ids: set[str]) -> bool:
    """Return True if any surviving DB record still points to rel_path so we never delete shared files."""
    if not rel_path:
        return False
    other_det = (
        db.query(DetectionRecord.id)
        .filter(
            ~DetectionRecord.id.in_(excluding_ids),
            (DetectionRecord.original_file_path == rel_path) | (DetectionRecord.processed_file_path == rel_path),
        )
        .first()
    )
    if other_det is not None:
        return True
    other_batch_item = (
        db.query(BatchJobItem.id)
        .filter(
            BatchJobItem.staged_file_path == rel_path,
            (BatchJobItem.record_id.is_(None)) | (~BatchJobItem.record_id.in_(excluding_ids)),
        )
        .first()
    )
    if other_batch_item is not None:
        return True
    other_enh = (
        db.query(EnhancementRecord.id)
        .filter(
            (EnhancementRecord.original_file_path == rel_path)
            | (EnhancementRecord.enhanced_file_path == rel_path)
        )
        .first()
    )
    return other_enh is not None


def _delete_records_safely(db: Session, records: List[DetectionRecord], delete_media: bool) -> tuple[List[str], int]:
    deleting_ids = {r.id for r in records}
    removed_files = 0
    if delete_media:
        candidate_paths = {
            rel
            for r in records
            for rel in (r.original_file_path, r.processed_file_path)
            if rel
        }
        for rel in candidate_paths:
            if not _is_path_referenced_elsewhere(db, rel, deleting_ids):
                resolved = resolve_storage_path(rel)
                if resolved and resolved.exists() and resolved.is_file():
                    resolved.unlink(missing_ok=True)
                    removed_files += 1

    deleted_ids = [r.id for r in records]
    for r in records:
        db.delete(r)
    db.commit()
    return deleted_ids, removed_files


@router.get("", response_model=HistoryListResponse)
def list_history(
    media_type: Optional[str] = Query(default=None, pattern="^(image|video)$"),
    session_scope: Optional[str] = Query(default=None, pattern="^(all|standalone|batch)$"),
    batch_id: Optional[str] = Query(default=None),
    class_name: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    min_confidence: Optional[float] = Query(default=None, ge=0.0, le=1.0),
    max_confidence: Optional[float] = Query(default=None, ge=0.0, le=1.0),
    min_detections: Optional[int] = Query(default=None, ge=0),
    max_detections: Optional[int] = Query(default=None, ge=0),
    status: Optional[str] = Query(default=None, pattern="^(all|completed|enhanced)$"),
    sort_by: str = Query(default="date", pattern="^(date|filename|detections|confidence|processing_time)$"),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> HistoryListResponse:
    sort_col_map = {
        "date": DetectionRecord.upload_timestamp,
        "filename": DetectionRecord.media_filename,
        "detections": DetectionRecord.total_detections,
        "confidence": DetectionRecord.avg_confidence,
        "processing_time": DetectionRecord.processing_time_ms,
    }
    sort_col = sort_col_map[sort_by]
    order_expr = sort_col.asc() if sort_order == "asc" else sort_col.desc()
    query = db.query(DetectionRecord).order_by(order_expr, DetectionRecord.upload_timestamp.desc())

    if media_type:
        query = query.filter(DetectionRecord.media_type == media_type)
    if batch_id:
        if batch_id == "standalone":
            query = query.filter(DetectionRecord.batch_id.is_(None))
        else:
            query = query.filter(DetectionRecord.batch_id == batch_id)
    elif session_scope == "standalone":
        query = query.filter(DetectionRecord.batch_id.is_(None))
    elif session_scope == "batch":
        query = query.filter(DetectionRecord.batch_id.is_not(None))

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(DetectionRecord.media_filename.ilike(term))

    try:
        start_dt = _parse_date(start_date, end_of_day=False)
        end_dt = _parse_date(end_date, end_of_day=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid date filter (expected YYYY-MM-DD): {exc}") from exc

    if start_dt is not None:
        query = query.filter(DetectionRecord.upload_timestamp >= start_dt)
    if end_dt is not None:
        query = query.filter(DetectionRecord.upload_timestamp <= end_dt)
    if min_confidence is not None:
        query = query.filter(DetectionRecord.avg_confidence >= min_confidence)
    if max_confidence is not None:
        query = query.filter(DetectionRecord.avg_confidence <= max_confidence)
    if min_detections is not None:
        query = query.filter(DetectionRecord.total_detections >= min_detections)
    if max_detections is not None:
        query = query.filter(DetectionRecord.total_detections <= max_detections)
    if status == "enhanced":
        query = query.filter(DetectionRecord.enhanced_applied.is_(True))

    all_matching = query.all()
    if class_name and class_name.strip():
        target = class_name.strip().lower()
        all_matching = [
            rec for rec in all_matching
            if any(k.lower() == target for k in (rec.class_counts or {}).keys())
        ]
    if category and category.strip():
        target_cat = category.strip().lower()
        all_matching = [
            rec for rec in all_matching
            if any(map_class_to_category(cls).lower() == target_cat for cls in (rec.class_counts or {}).keys())
        ]

    total = len(all_matching)
    sliced = all_matching[offset: offset + limit]

    # Lightweight filter options for UI
    all_classes_set = set()
    for row in db.query(DetectionRecord.class_counts).limit(200).all():
        for k in (row[0] or {}).keys():
            all_classes_set.add(k)
    batches_meta = [
        {"id": b[0], "name": b[1]}
        for b in db.query(BatchJob.id, BatchJob.name).order_by(BatchJob.created_at.desc()).limit(50).all()
    ]

    items = [
        HistoryListItem(
            id=rec.id,
            media_filename=rec.media_filename,
            media_type=rec.media_type,
            upload_timestamp=rec.upload_timestamp,
            model_name=rec.model_name,
            model_version=rec.model_version,
            width_px=rec.width_px,
            height_px=rec.height_px,
            video_duration_sec=rec.video_duration_sec,
            total_detections=rec.total_detections,
            unique_classes_count=rec.unique_classes_count,
            avg_confidence=rec.avg_confidence,
            class_counts=rec.class_counts or {},
            category_counts=rec.category_counts or {},
            processing_time_ms=rec.processing_time_ms,
            original_url=media_url(rec.original_file_path) or "",
            processed_url=media_url(rec.processed_file_path),
            enhanced_applied=bool(rec.enhanced_applied),
            batch_id=rec.batch_id,
            status="Enhanced" if rec.enhanced_applied else "Completed",
        )
        for rec in sliced
    ]
    return HistoryListResponse(
        total=total,
        limit=limit,
        offset=offset,
        records=items,
        filter_options=HistoryFilterOptions(
            available_classes=sorted(all_classes_set),
            available_categories=list(CATEGORY_ORDER) + [CATEGORY_OTHER],
            available_batches=batches_meta,
        ),
    )


@router.post("/bulk-delete", response_model=BulkDeleteResponse)
def bulk_delete_history(payload: BulkDeleteRequest, db: Session = Depends(get_db)) -> BulkDeleteResponse:
    ids = [rid for rid in payload.record_ids if rid and rid.strip()]
    if not ids:
        raise HTTPException(status_code=400, detail="At least one record ID is required.")
    records = db.query(DetectionRecord).filter(DetectionRecord.id.in_(ids)).all()
    if not records:
        return BulkDeleteResponse(deleted_count=0, deleted_ids=[], media_files_removed=0)
    deleted_ids, removed = _delete_records_safely(db, records, delete_media=payload.delete_media)
    return BulkDeleteResponse(
        deleted_count=len(deleted_ids),
        deleted_ids=deleted_ids,
        media_files_removed=removed,
    )


@router.post("/maintenance/cleanup-temp")
def cleanup_orphaned_temp_files(db: Session = Depends(get_db)) -> dict[str, int]:
    """Remove temporary/orphaned media files under managed storage directories not referenced in SQLite."""
    referenced: set[str] = set()
    for orig, proc in db.query(DetectionRecord.original_file_path, DetectionRecord.processed_file_path).all():
        if orig:
            referenced.add(orig)
        if proc:
            referenced.add(proc)
    for (staged,) in db.query(BatchJobItem.staged_file_path).all():
        if staged:
            referenced.add(staged)
    for orig_e, enh_e in db.query(EnhancementRecord.original_file_path, EnhancementRecord.enhanced_file_path).all():
        if orig_e:
            referenced.add(orig_e)
        if enh_e:
            referenced.add(enh_e)

    removed_count = 0
    for folder in (UPLOADS_IMAGES_DIR, UPLOADS_VIDEOS_DIR, PROCESSED_IMAGES_DIR, PROCESSED_VIDEOS_DIR):
        if not folder.exists():
            continue
        for p in folder.iterdir():
            if not p.is_file():
                continue
            rel = p.relative_to(folder.parents[1]).as_posix()
            if rel not in referenced:
                p.unlink(missing_ok=True)
                removed_count += 1

    return {"orphaned_files_removed": removed_count}


@router.get("/{record_id}", response_model=DetectionRecordResponse)
def get_history_record(record_id: str, db: Session = Depends(get_db)) -> DetectionRecordResponse:
    record = db.query(DetectionRecord).filter(DetectionRecord.id == record_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail=f"Detection record '{record_id}' not found.")
    return record_to_response(record)


@router.delete("/{record_id}")
def delete_history_record(
    record_id: str,
    delete_media: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    record = db.query(DetectionRecord).filter(DetectionRecord.id == record_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail=f"Detection record '{record_id}' not found.")

    deleted_ids, removed = _delete_records_safely(db, [record], delete_media=delete_media)
    return {"deleted": True, "record_id": deleted_ids[0], "media_files_removed": removed}
