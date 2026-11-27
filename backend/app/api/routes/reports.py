from __future__ import annotations

import json
import mimetypes
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from app.api.deps import record_to_response
from app.core.security import resolve_storage_path, sanitize_filename
from app.db.database import get_db
from app.db.models import DetectionRecord, GeneratedReport
from app.schemas.report import CreateReportRequest, GeneratedReportOut, ReportSummaryResponse
from app.services.report_service import (
    build_report_summary,
    build_report_zip_bytes,
    create_and_persist_report,
    find_matching_enhanced_path,
    global_waste_to_csv,
    record_items_to_csv,
    record_spatial_to_csv,
    record_tracks_to_csv,
    record_waste_to_csv,
    render_html_report,
    report_to_schema,
)
from app.services.scene_spatial import render_spatial_heatmap_png

router = APIRouter(tags=["reports & exports"])


@router.get("/reports/summary", response_model=ReportSummaryResponse)
def get_report_summary(
    record_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> ReportSummaryResponse:
    if record_id:
        exists = db.query(DetectionRecord.id).filter(DetectionRecord.id == record_id).first()
        if not exists:
            raise HTTPException(status_code=404, detail=f"Record '{record_id}' not found.")
    return build_report_summary(db, record_id=record_id)


@router.get("/reports/generate")
def generate_report(
    format: str = Query(default="html", pattern="^(html|json)$"),
    record_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> Response:
    query = db.query(DetectionRecord).order_by(DetectionRecord.upload_timestamp.desc())
    if record_id:
        records = query.filter(DetectionRecord.id == record_id).all()
        if not records:
            raise HTTPException(status_code=404, detail=f"Record '{record_id}' not found.")
    else:
        records = query.all()

    summary = build_report_summary(db, record_id=record_id)
    if format == "json":
        payload = {
            "summary": summary.model_dump(mode="json"),
            "records": [record_to_response(r).model_dump(mode="json") for r in records],
        }
        return Response(
            content=json.dumps(payload, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="aquavision_report.json"'},
        )

    html_doc = render_html_report(summary, records)
    return HTMLResponse(
        content=html_doc,
        headers={"Content-Disposition": 'attachment; filename="aquavision_report.html"'},
    )


@router.post("/reports/create", response_model=GeneratedReportOut)
def create_professional_report(payload: CreateReportRequest, db: Session = Depends(get_db)) -> GeneratedReportOut:
    report = create_and_persist_report(db, payload)
    return report_to_schema(db, report)


@router.get("/reports/history", response_model=List[GeneratedReportOut])
def list_generated_reports(
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
) -> List[GeneratedReportOut]:
    rows = db.query(GeneratedReport).order_by(GeneratedReport.created_at.desc()).limit(limit).all()
    return [report_to_schema(db, r) for r in rows]


@router.get("/reports/history/{report_id}", response_model=GeneratedReportOut)
def get_generated_report(report_id: str, db: Session = Depends(get_db)) -> GeneratedReportOut:
    report = db.query(GeneratedReport).filter(GeneratedReport.id == report_id).first()
    if report is None:
        raise HTTPException(status_code=404, detail=f"Report '{report_id}' not found.")
    return report_to_schema(db, report)


@router.get("/reports/history/{report_id}/pdf")
def download_generated_report_pdf(
    report_id: str,
    inline: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> Response:
    report = db.query(GeneratedReport).filter(GeneratedReport.id == report_id).first()
    if report is None:
        raise HTTPException(status_code=404, detail=f"Report '{report_id}' not found.")
    pdf_path = resolve_storage_path(report.pdf_file_path)
    if pdf_path is None or not pdf_path.exists():
        raise HTTPException(status_code=404, detail="Generated PDF file is missing from storage.")
    safe_dl = sanitize_filename(f"{report.title}.pdf", default_ext=".pdf")
    disp = "inline" if inline else "attachment"
    return Response(
        content=pdf_path.read_bytes(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disp}; filename="{safe_dl}"'},
    )


@router.get("/reports/history/{report_id}/zip")
def download_generated_report_zip(report_id: str, db: Session = Depends(get_db)) -> Response:
    report = db.query(GeneratedReport).filter(GeneratedReport.id == report_id).first()
    if report is None:
        raise HTTPException(status_code=404, detail=f"Report '{report_id}' not found.")
    zip_bytes = build_report_zip_bytes(db, report)
    safe_dl = sanitize_filename(f"aquavision_{report.report_type}_{report.id[:8]}.zip", default_ext=".zip")
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_dl}"'},
    )


@router.delete("/reports/history/{report_id}")
def delete_generated_report(report_id: str, db: Session = Depends(get_db)) -> dict[str, object]:
    report = db.query(GeneratedReport).filter(GeneratedReport.id == report_id).first()
    if report is None:
        raise HTTPException(status_code=404, detail=f"Report '{report_id}' not found.")
    pdf_path = resolve_storage_path(report.pdf_file_path)
    if pdf_path and pdf_path.exists() and pdf_path.is_file():
        pdf_path.unlink(missing_ok=True)
    db.delete(report)
    db.commit()
    return {"deleted": True, "report_id": report_id}


@router.get("/reports/export/waste/csv")
def export_global_waste_csv(db: Session = Depends(get_db)) -> Response:
    return Response(
        content=global_waste_to_csv(db),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="aquavision_marine_waste.csv"'},
    )


@router.get("/export/{record_id}/csv")
def export_record_csv(record_id: str, db: Session = Depends(get_db)) -> Response:
    record = db.query(DetectionRecord).filter(DetectionRecord.id == record_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail=f"Detection record '{record_id}' not found.")

    csv_content = record_items_to_csv(record)
    safe_stem = sanitize_filename(record.media_filename.rsplit(".", 1)[0])
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{safe_stem}_detections.csv"'},
    )


@router.get("/export/{record_id}/tracks/csv")
def export_record_tracks_csv(record_id: str, db: Session = Depends(get_db)) -> Response:
    record = db.query(DetectionRecord).filter(DetectionRecord.id == record_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail=f"Detection record '{record_id}' not found.")

    csv_content = record_tracks_to_csv(record)
    safe_stem = sanitize_filename(record.media_filename.rsplit(".", 1)[0])
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{safe_stem}_tracks.csv"'},
    )


@router.get("/export/{record_id}/spatial/csv")
def export_record_spatial_csv(record_id: str, db: Session = Depends(get_db)) -> Response:
    record = db.query(DetectionRecord).filter(DetectionRecord.id == record_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail=f"Detection record '{record_id}' not found.")

    csv_content = record_spatial_to_csv(record)
    safe_stem = sanitize_filename(record.media_filename.rsplit(".", 1)[0])
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{safe_stem}_spatial.csv"'},
    )


@router.get("/export/{record_id}/waste/csv")
def export_record_waste_csv(record_id: str, db: Session = Depends(get_db)) -> Response:
    record = db.query(DetectionRecord).filter(DetectionRecord.id == record_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail=f"Detection record '{record_id}' not found.")

    csv_content = record_waste_to_csv(record)
    safe_stem = sanitize_filename(record.media_filename.rsplit(".", 1)[0])
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{safe_stem}_waste.csv"'},
    )


@router.get("/export/{record_id}/json")
def export_record_json(record_id: str, db: Session = Depends(get_db)) -> Response:
    record = db.query(DetectionRecord).filter(DetectionRecord.id == record_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail=f"Detection record '{record_id}' not found.")

    payload = record_to_response(record).model_dump(mode="json")
    safe_stem = sanitize_filename(record.media_filename.rsplit(".", 1)[0])
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{safe_stem}_detections.json"'},
    )


@router.get("/export/{record_id}/media")
def export_record_media_asset(
    record_id: str,
    kind: str = Query(pattern="^(original|annotated|enhanced|heatmap|processed_video)$"),
    db: Session = Depends(get_db),
) -> Response:
    record = db.query(DetectionRecord).filter(DetectionRecord.id == record_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail=f"Detection record '{record_id}' not found.")

    safe_stem = sanitize_filename(record.media_filename.rsplit(".", 1)[0])
    if kind == "heatmap":
        png_bytes = render_spatial_heatmap_png(record)
        return Response(
            content=png_bytes,
            media_type="image/png",
            headers={"Content-Disposition": f'attachment; filename="{safe_stem}_heatmap.png"'},
        )

    rel_path: Optional[str] = None
    if kind == "original":
        rel_path = record.original_file_path
    elif kind in {"annotated", "processed_video"}:
        rel_path = record.processed_file_path
    elif kind == "enhanced":
        rel_path = find_matching_enhanced_path(db, record)

    resolved = resolve_storage_path(rel_path)
    if resolved is None or not resolved.exists() or not resolved.is_file():
        raise HTTPException(status_code=404, detail=f"Requested media asset '{kind}' is unavailable for this record.")

    mime, _ = mimetypes.guess_type(str(resolved))
    safe_dl = sanitize_filename(f"{safe_stem}_{kind}{resolved.suffix}", default_ext=resolved.suffix or ".bin")
    return Response(
        content=resolved.read_bytes(),
        media_type=mime or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{safe_dl}"'},
    )
