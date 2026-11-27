from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import DetectionRecord
from app.schemas.analytics import AnalyticsResponse, PollutionSummaryResponse, WasteRecordDetailResponse
from app.schemas.detection import SpatialAnalysisResponse
from app.services.analytics_service import (
    analytics_to_csv,
    analytics_to_pdf_bytes,
    compute_analytics,
    compute_pollution_summary,
    compute_waste_record_detail,
)
from app.services.scene_spatial import compute_spatial_analysis, render_spatial_heatmap_png

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _compute_filtered(
    db: Session,
    start_date: Optional[str],
    end_date: Optional[str],
    media_type: Optional[str],
    class_name: Optional[str],
    category: Optional[str],
    min_confidence: float,
    max_confidence: float,
    record_id: Optional[str],
    batch_id: Optional[str],
    activity_limit: int = 10,
    activity_offset: int = 0,
) -> AnalyticsResponse:
    try:
        return compute_analytics(
            db,
            start_date=start_date,
            end_date=end_date,
            media_type=media_type,
            class_name=class_name,
            category=category,
            min_confidence=min_confidence,
            max_confidence=max_confidence,
            record_id=record_id,
            batch_id=batch_id,
            activity_limit=activity_limit,
            activity_offset=activity_offset,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid date filter format (expected YYYY-MM-DD): {exc}") from exc


@router.get("", response_model=AnalyticsResponse)
def get_analytics(
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    media_type: Optional[str] = Query(default=None, pattern="^(image|video)$"),
    class_name: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    min_confidence: float = Query(default=0.0, ge=0.0, le=1.0),
    max_confidence: float = Query(default=1.0, ge=0.0, le=1.0),
    record_id: Optional[str] = Query(default=None),
    batch_id: Optional[str] = Query(default=None),
    activity_limit: int = Query(default=10, ge=1, le=50),
    activity_offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> AnalyticsResponse:
    return _compute_filtered(
        db,
        start_date=start_date,
        end_date=end_date,
        media_type=media_type,
        class_name=class_name,
        category=category,
        min_confidence=min_confidence,
        max_confidence=max_confidence,
        record_id=record_id,
        batch_id=batch_id,
        activity_limit=activity_limit,
        activity_offset=activity_offset,
    )


@router.get("/export/csv")
def export_analytics_csv(
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    media_type: Optional[str] = Query(default=None, pattern="^(image|video)$"),
    class_name: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    min_confidence: float = Query(default=0.0, ge=0.0, le=1.0),
    max_confidence: float = Query(default=1.0, ge=0.0, le=1.0),
    record_id: Optional[str] = Query(default=None),
    batch_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> Response:
    analytics = _compute_filtered(
        db, start_date, end_date, media_type, class_name, category, min_confidence, max_confidence, record_id, batch_id
    )
    return Response(
        content=analytics_to_csv(analytics),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="aquavision_analytics.csv"'},
    )


@router.get("/export/pdf")
def export_analytics_pdf(
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    media_type: Optional[str] = Query(default=None, pattern="^(image|video)$"),
    class_name: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    min_confidence: float = Query(default=0.0, ge=0.0, le=1.0),
    max_confidence: float = Query(default=1.0, ge=0.0, le=1.0),
    record_id: Optional[str] = Query(default=None),
    batch_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> Response:
    analytics = _compute_filtered(
        db, start_date, end_date, media_type, class_name, category, min_confidence, max_confidence, record_id, batch_id
    )
    pdf_bytes = analytics_to_pdf_bytes(analytics)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="aquavision_analytics_report.pdf"'},
    )


@router.get("/pollution", response_model=PollutionSummaryResponse)
def get_pollution_analytics(db: Session = Depends(get_db)) -> PollutionSummaryResponse:
    return compute_pollution_summary(db)


@router.get("/pollution/{record_id}", response_model=WasteRecordDetailResponse)
def get_waste_record_detail(record_id: str, db: Session = Depends(get_db)) -> WasteRecordDetailResponse:
    record = db.query(DetectionRecord).filter(DetectionRecord.id == record_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail=f"Detection record '{record_id}' not found.")
    return compute_waste_record_detail(record)


@router.get("/spatial/{record_id}", response_model=SpatialAnalysisResponse)
def get_spatial_analysis(
    record_id: str,
    grid_size: int = Query(default=3, ge=3, le=4),
    class_name: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    min_confidence: float = Query(default=0.0, ge=0.0, le=1.0),
    db: Session = Depends(get_db),
) -> SpatialAnalysisResponse:
    record = db.query(DetectionRecord).filter(DetectionRecord.id == record_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail=f"Detection record '{record_id}' not found.")
    return compute_spatial_analysis(
        record,
        grid_size=grid_size,
        class_name=class_name,
        category=category,
        min_confidence=min_confidence,
    )


@router.get("/spatial/{record_id}/heatmap")
def get_spatial_heatmap(
    record_id: str,
    class_name: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    min_confidence: float = Query(default=0.0, ge=0.0, le=1.0),
    db: Session = Depends(get_db),
) -> Response:
    record = db.query(DetectionRecord).filter(DetectionRecord.id == record_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail=f"Detection record '{record_id}' not found.")
    png_bytes = render_spatial_heatmap_png(
        record,
        class_name=class_name,
        category=category,
        min_confidence=min_confidence,
    )
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="heatmap_{record_id[:8]}.png"'},
    )
