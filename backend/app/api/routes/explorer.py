from __future__ import annotations

import csv
import io
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import DetectionItem, DetectionRecord
from app.schemas.detection import (
    BoundingBox,
    ExplorerDetectionRow,
    ObjectExplorerResponse,
    PixelMeasurements,
)
from app.services.analytics_service import media_url
from app.services.image_processor import compute_relative_position
from app.services.scene_spatial import ZONE_LABELS_3X3, assign_region
from app.services.taxonomy import CATEGORY_ORDER, CATEGORY_OTHER, map_class_to_category

router = APIRouter(prefix="/explorer", tags=["object explorer"])


def _query_filtered_explorer_rows(
    db: Session,
    *,
    search: Optional[str] = None,
    category: Optional[str] = None,
    class_name: Optional[str] = None,
    min_confidence: float = 0.0,
    max_confidence: float = 1.0,
    size_bucket: Optional[str] = None,
    region: Optional[str] = None,
    media_type: Optional[str] = None,
    min_timestamp_sec: Optional[float] = None,
    max_timestamp_sec: Optional[float] = None,
    track_id: Optional[int] = None,
    tracked_only: bool = False,
    sort_by: str = "confidence",
    sort_order: str = "desc",
) -> List[ExplorerDetectionRow]:
    query = (
        db.query(DetectionItem, DetectionRecord)
        .join(DetectionRecord, DetectionItem.record_id == DetectionRecord.id)
        .filter(
            DetectionItem.confidence >= min_confidence,
            DetectionItem.confidence <= max_confidence,
        )
    )

    if media_type:
        query = query.filter(DetectionRecord.media_type == media_type)
    if class_name and class_name.strip():
        query = query.filter(func.lower(DetectionItem.class_name) == class_name.strip().lower())
    if track_id is not None:
        query = query.filter(DetectionItem.track_id == track_id)
    elif tracked_only:
        query = query.filter(DetectionItem.track_id.is_not(None))
    if min_timestamp_sec is not None:
        query = query.filter(DetectionItem.timestamp_sec >= min_timestamp_sec)
    if max_timestamp_sec is not None:
        query = query.filter(DetectionItem.timestamp_sec <= max_timestamp_sec)

    if search and search.strip():
        raw = search.strip()
        like = f"%{raw}%"
        conds = [
            DetectionItem.class_name.ilike(like),
            DetectionItem.category.ilike(like),
            DetectionRecord.media_filename.ilike(like),
        ]
        stripped_num = raw.lstrip("#")
        if stripped_num.isdigit():
            num = int(stripped_num)
            conds.append(DetectionItem.id == num)
            conds.append(DetectionItem.track_id == num)
        query = query.filter(or_(*conds))

    joined_rows = query.order_by(DetectionRecord.upload_timestamp.desc(), DetectionItem.id.asc()).all()

    results: List[ExplorerDetectionRow] = []
    for it, rec in joined_rows:
        rw = max(int(rec.width_px or 1), 1)
        rh = max(int(rec.height_px or 1), 1)
        norm_cat = map_class_to_category(it.class_name)
        effective_cat = norm_cat if norm_cat != CATEGORY_OTHER else (it.category or CATEGORY_OTHER)

        if category and category.strip() and effective_cat.lower() != category.strip().lower():
            continue

        cov = float(it.frame_coverage_pct or 0.0)
        if size_bucket == "small" and cov >= 1.0:
            continue
        if size_bucket == "medium" and (cov < 1.0 or cov > 5.0):
            continue
        if size_bucket == "large" and cov <= 5.0:
            continue

        cx = float(it.center_x or 0.0)
        cy = float(it.center_y or 0.0)
        _, _, reg_3x3 = assign_region(cx, cy, rw, rh, 3)
        if region and region.strip() and reg_3x3.lower() != region.strip().lower():
            continue

        results.append(
            ExplorerDetectionRow(
                detection_id=it.id,
                record_id=rec.id,
                media_filename=rec.media_filename,
                media_type=rec.media_type,
                batch_id=rec.batch_id,
                upload_timestamp=rec.upload_timestamp,
                frame_index=it.frame_index,
                timestamp_sec=it.timestamp_sec,
                track_id=it.track_id,
                class_id=it.class_id,
                class_name=it.class_name,
                category=effective_cat,
                confidence=it.confidence,
                bbox=BoundingBox(x1=it.x1, y1=it.y1, x2=it.x2, y2=it.y2),
                measurements=PixelMeasurements(
                    width_px=round(float(it.pixel_width), 2),
                    height_px=round(float(it.pixel_height), 2),
                    area_px2=round(float(it.pixel_area), 2),
                    frame_coverage_pct=round(cov, 3),
                    center_x_px=round(cx, 2),
                    center_y_px=round(cy, 2),
                    aspect_ratio=round(float(it.pixel_width) / max(float(it.pixel_height), 1.0), 3),
                    relative_position=reg_3x3 or compute_relative_position(cx, cy, rw, rh),
                ),
                model_name=rec.model_name,
                original_url=media_url(rec.original_file_path) or "",
                processed_url=media_url(rec.processed_file_path),
            )
        )

    reverse = sort_order == "desc"
    if sort_by == "object_name":
        results.sort(key=lambda r: r.class_name.lower(), reverse=reverse)
    elif sort_by == "area":
        results.sort(key=lambda r: r.measurements.area_px2, reverse=reverse)
    elif sort_by == "width":
        results.sort(key=lambda r: r.measurements.width_px, reverse=reverse)
    elif sort_by == "height":
        results.sort(key=lambda r: r.measurements.height_px, reverse=reverse)
    elif sort_by == "position":
        results.sort(key=lambda r: r.measurements.relative_position, reverse=reverse)
    elif sort_by == "timestamp":
        results.sort(
            key=lambda r: (r.timestamp_sec if r.timestamp_sec is not None else -1.0, r.upload_timestamp.timestamp()),
            reverse=reverse,
        )
    elif sort_by == "id":
        results.sort(key=lambda r: r.detection_id, reverse=reverse)
    else:
        results.sort(key=lambda r: r.confidence, reverse=reverse)

    return results


@router.get("/detections", response_model=ObjectExplorerResponse)
def list_explorer_detections(
    search: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    class_name: Optional[str] = Query(default=None),
    min_confidence: float = Query(default=0.0, ge=0.0, le=1.0),
    max_confidence: float = Query(default=1.0, ge=0.0, le=1.0),
    size_bucket: Optional[str] = Query(default=None, pattern="^(small|medium|large)$"),
    region: Optional[str] = Query(default=None),
    media_type: Optional[str] = Query(default=None, pattern="^(image|video)$"),
    min_timestamp_sec: Optional[float] = Query(default=None, ge=0.0),
    max_timestamp_sec: Optional[float] = Query(default=None, ge=0.0),
    track_id: Optional[int] = Query(default=None, ge=1),
    tracked_only: bool = Query(default=False),
    sort_by: str = Query(
        default="confidence",
        pattern="^(id|confidence|object_name|area|width|height|position|timestamp)$",
    ),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> ObjectExplorerResponse:
    rows = _query_filtered_explorer_rows(
        db,
        search=search,
        category=category,
        class_name=class_name,
        min_confidence=min_confidence,
        max_confidence=max_confidence,
        size_bucket=size_bucket,
        region=region,
        media_type=media_type,
        min_timestamp_sec=min_timestamp_sec,
        max_timestamp_sec=max_timestamp_sec,
        track_id=track_id,
        tracked_only=tracked_only,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    distinct_classes = sorted({row[0] for row in db.query(DetectionItem.class_name).distinct().all() if row[0]})
    all_regions = [lbl for r in ZONE_LABELS_3X3 for lbl in r]
    sliced = rows[offset: offset + limit]

    return ObjectExplorerResponse(
        total=len(rows),
        limit=limit,
        offset=offset,
        items=sliced,
        available_classes=distinct_classes,
        available_categories=list(CATEGORY_ORDER) + [CATEGORY_OTHER],
        available_regions=all_regions,
    )


@router.get("/export/csv")
def export_explorer_csv(
    search: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    class_name: Optional[str] = Query(default=None),
    min_confidence: float = Query(default=0.0, ge=0.0, le=1.0),
    max_confidence: float = Query(default=1.0, ge=0.0, le=1.0),
    size_bucket: Optional[str] = Query(default=None, pattern="^(small|medium|large)$"),
    region: Optional[str] = Query(default=None),
    media_type: Optional[str] = Query(default=None, pattern="^(image|video)$"),
    min_timestamp_sec: Optional[float] = Query(default=None, ge=0.0),
    max_timestamp_sec: Optional[float] = Query(default=None, ge=0.0),
    track_id: Optional[int] = Query(default=None, ge=1),
    tracked_only: bool = Query(default=False),
    sort_by: str = Query(
        default="confidence",
        pattern="^(id|confidence|object_name|area|width|height|position|timestamp)$",
    ),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
) -> Response:
    rows = _query_filtered_explorer_rows(
        db,
        search=search,
        category=category,
        class_name=class_name,
        min_confidence=min_confidence,
        max_confidence=max_confidence,
        size_bucket=size_bucket,
        region=region,
        media_type=media_type,
        min_timestamp_sec=min_timestamp_sec,
        max_timestamp_sec=max_timestamp_sec,
        track_id=track_id,
        tracked_only=tracked_only,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([
        "detection_id",
        "record_id",
        "media_filename",
        "media_type",
        "class_name",
        "category",
        "confidence",
        "x1_px",
        "y1_px",
        "x2_px",
        "y2_px",
        "width_px",
        "height_px",
        "area_px2",
        "relative_area_pct",
        "spatial_region",
        "frame_index",
        "timestamp_sec",
        "track_id",
    ])
    for r in rows:
        writer.writerow([
            r.detection_id,
            r.record_id,
            r.media_filename,
            r.media_type,
            r.class_name,
            r.category,
            round(r.confidence, 4),
            round(r.bbox.x1, 2),
            round(r.bbox.y1, 2),
            round(r.bbox.x2, 2),
            round(r.bbox.y2, 2),
            r.measurements.width_px,
            r.measurements.height_px,
            r.measurements.area_px2,
            r.measurements.frame_coverage_pct,
            r.measurements.relative_position,
            r.frame_index,
            r.timestamp_sec if r.timestamp_sec is not None else "",
            r.track_id if r.track_id is not None else "",
        ])

    return Response(
        content=out.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="aquavision_filtered_objects.csv"'},
    )
