from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class SettingsResponse(BaseModel):
    active_model_key: str
    custom_weights_path: str
    preferred_device: str = "auto"
    confidence_threshold: float
    iou_threshold: float
    conf_high_threshold: float = 0.75
    conf_medium_threshold: float = 0.45
    max_upload_mb: int
    max_video_upload_mb: int = 250
    video_frame_stride: int
    auto_enhance_default: bool
    default_category_filters: List[str] = Field(default_factory=list)
    ui_theme: str = "abyss"
    animations_enabled: bool = True
    reduced_motion: bool = False
    default_export_format: str = "pdf"
    updated_at: Optional[datetime] = None


class SettingsUpdateRequest(BaseModel):
    active_model_key: Optional[str] = None
    custom_weights_path: Optional[str] = None
    preferred_device: Optional[Literal["auto", "cpu", "cuda:0"]] = None
    confidence_threshold: Optional[float] = Field(default=None, ge=0.05, le=0.95)
    iou_threshold: Optional[float] = Field(default=None, ge=0.1, le=0.95)
    conf_high_threshold: Optional[float] = Field(default=None, ge=0.40, le=0.95)
    conf_medium_threshold: Optional[float] = Field(default=None, ge=0.10, le=0.85)
    max_upload_mb: Optional[int] = Field(default=None, ge=5, le=500)
    max_video_upload_mb: Optional[int] = Field(default=None, ge=10, le=2000)
    video_frame_stride: Optional[int] = Field(default=None, ge=1, le=60)
    auto_enhance_default: Optional[bool] = None
    default_category_filters: Optional[List[str]] = None
    ui_theme: Optional[Literal["abyss", "deep-teal", "slate"]] = None
    animations_enabled: Optional[bool] = None
    reduced_motion: Optional[bool] = None
    default_export_format: Optional[Literal["pdf", "csv", "json", "zip"]] = None
