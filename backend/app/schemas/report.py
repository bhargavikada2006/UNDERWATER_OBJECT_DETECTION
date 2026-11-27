from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ReportSummaryResponse(BaseModel):
    generated_at: datetime
    scope: str
    total_records: int
    images_count: int
    videos_count: int
    total_detections: int
    avg_confidence: float
    waste_detections: int
    class_counts: Dict[str, int] = Field(default_factory=dict)
    category_counts: Dict[str, int] = Field(default_factory=dict)
    models_used: List[str] = Field(default_factory=list)
    records_included: List[str] = Field(default_factory=list)
    limitations_note: str


class CreateReportRequest(BaseModel):
    report_type: str  # "single_image" | "video" | "batch" | "comparison" | "waste" | "analytics"
    record_id: Optional[str] = None
    batch_id: Optional[str] = None
    record_a_id: Optional[str] = None
    record_b_id: Optional[str] = None
    custom_title: Optional[str] = None


class GeneratedReportOut(BaseModel):
    id: str
    report_type: str
    title: str
    scope_label: str
    record_id: Optional[str] = None
    batch_id: Optional[str] = None
    record_a_id: Optional[str] = None
    record_b_id: Optional[str] = None
    total_detections: int
    waste_detections: int
    avg_confidence: float
    pdf_url: Optional[str] = None
    zip_url: str
    snapshot: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    available_exports: List[Dict[str, str]] = Field(default_factory=list)
