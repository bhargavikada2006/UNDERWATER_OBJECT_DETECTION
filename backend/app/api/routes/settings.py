from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_or_create_settings
from app.core.config import (
    CUSTOM_MODEL_PATH,
    DEFAULT_CONFIDENCE_THRESHOLD,
    DEFAULT_IOU_THRESHOLD,
    DEFAULT_MAX_UPLOAD_MB,
    DEFAULT_MODEL_KEY,
    DEFAULT_VIDEO_FRAME_STRIDE,
    MODEL_CATALOG,
)
from app.core.security import validate_weights_path
from app.db.database import get_db
from app.db.models import AppSettings
from app.schemas.settings import SettingsResponse, SettingsUpdateRequest
from app.services.model_adapter import model_manager

router = APIRouter(prefix="/settings", tags=["settings"])


def _to_settings_response(row: AppSettings) -> SettingsResponse:
    return SettingsResponse(
        active_model_key=row.active_model_key,
        custom_weights_path=row.custom_weights_path or "",
        preferred_device=row.preferred_device or "auto",
        confidence_threshold=row.confidence_threshold,
        iou_threshold=row.iou_threshold,
        conf_high_threshold=getattr(row, "conf_high_threshold", 0.75),
        conf_medium_threshold=getattr(row, "conf_medium_threshold", 0.45),
        max_upload_mb=row.max_upload_mb,
        max_video_upload_mb=getattr(row, "max_video_upload_mb", 250),
        video_frame_stride=row.video_frame_stride,
        auto_enhance_default=bool(row.auto_enhance_default),
        default_category_filters=list(getattr(row, "default_category_filters", None) or []),
        ui_theme=getattr(row, "ui_theme", "abyss") or "abyss",
        animations_enabled=bool(getattr(row, "animations_enabled", True)),
        reduced_motion=bool(getattr(row, "reduced_motion", False)),
        default_export_format=getattr(row, "default_export_format", "pdf") or "pdf",
        updated_at=row.updated_at,
    )


@router.get("", response_model=SettingsResponse)
def get_settings(db: Session = Depends(get_db)) -> SettingsResponse:
    row = get_or_create_settings(db)
    return _to_settings_response(row)


@router.put("", response_model=SettingsResponse)
def update_settings(payload: SettingsUpdateRequest, db: Session = Depends(get_db)) -> SettingsResponse:
    row = get_or_create_settings(db)
    model_changed = False

    new_high = payload.conf_high_threshold if payload.conf_high_threshold is not None else float(row.conf_high_threshold)
    new_med = payload.conf_medium_threshold if payload.conf_medium_threshold is not None else float(row.conf_medium_threshold)
    if new_med >= new_high:
        raise HTTPException(
            status_code=400,
            detail=f"Medium confidence boundary ({new_med:.2f}) must be strictly lower than High boundary ({new_high:.2f}).",
        )

    if payload.preferred_device is not None:
        if payload.preferred_device == "cuda:0" and not model_manager.get_status().cuda_available:
            raise HTTPException(
                status_code=400,
                detail="Unsupported device 'cuda:0' — CUDA GPU is not available on this host.",
            )
        if payload.preferred_device != row.preferred_device:
            row.preferred_device = payload.preferred_device
            model_changed = True

    if payload.active_model_key is not None and payload.active_model_key != row.active_model_key:
        if payload.active_model_key not in MODEL_CATALOG:
            raise HTTPException(status_code=400, detail=f"Invalid model key '{payload.active_model_key}'.")
        row.active_model_key = payload.active_model_key
        model_changed = True

    if payload.custom_weights_path is not None and payload.custom_weights_path != row.custom_weights_path:
        cleaned = payload.custom_weights_path.strip()
        if cleaned:
            validated = validate_weights_path(cleaned)
            if not validated.exists() or not validated.is_file():
                raise HTTPException(status_code=400, detail=f"Custom weights file does not exist: {validated.name}")
            row.custom_weights_path = str(validated)
        else:
            row.custom_weights_path = ""
        model_changed = True

    if payload.confidence_threshold is not None:
        row.confidence_threshold = payload.confidence_threshold
    if payload.iou_threshold is not None:
        row.iou_threshold = payload.iou_threshold
    row.conf_high_threshold = new_high
    row.conf_medium_threshold = new_med
    if payload.max_upload_mb is not None:
        row.max_upload_mb = payload.max_upload_mb
    if payload.max_video_upload_mb is not None:
        row.max_video_upload_mb = payload.max_video_upload_mb
    if payload.video_frame_stride is not None:
        row.video_frame_stride = payload.video_frame_stride
    if payload.auto_enhance_default is not None:
        row.auto_enhance_default = payload.auto_enhance_default
    if payload.default_category_filters is not None:
        row.default_category_filters = [c.strip() for c in payload.default_category_filters if c.strip()]
    if payload.ui_theme is not None:
        row.ui_theme = payload.ui_theme
    if payload.animations_enabled is not None:
        row.animations_enabled = payload.animations_enabled
    if payload.reduced_motion is not None:
        row.reduced_motion = payload.reduced_motion
    if payload.default_export_format is not None:
        row.default_export_format = payload.default_export_format

    db.commit()
    db.refresh(row)

    if model_changed:
        model_manager.initialize(
            model_key=row.active_model_key,
            custom_weights_path=row.custom_weights_path,
            preferred_device=row.preferred_device,
        )

    return _to_settings_response(row)


@router.post("/reset", response_model=SettingsResponse)
def reset_settings(db: Session = Depends(get_db)) -> SettingsResponse:
    row = get_or_create_settings(db)
    row.active_model_key = DEFAULT_MODEL_KEY
    row.custom_weights_path = CUSTOM_MODEL_PATH
    row.preferred_device = "auto"
    row.confidence_threshold = DEFAULT_CONFIDENCE_THRESHOLD
    row.iou_threshold = DEFAULT_IOU_THRESHOLD
    row.conf_high_threshold = 0.75
    row.conf_medium_threshold = 0.45
    row.max_upload_mb = DEFAULT_MAX_UPLOAD_MB
    row.max_video_upload_mb = 250
    row.video_frame_stride = DEFAULT_VIDEO_FRAME_STRIDE
    row.auto_enhance_default = False
    row.default_category_filters = []
    row.ui_theme = "abyss"
    row.animations_enabled = True
    row.reduced_motion = False
    row.default_export_format = "pdf"
    db.commit()
    db.refresh(row)

    model_manager.initialize(
        model_key=row.active_model_key,
        custom_weights_path=row.custom_weights_path,
        preferred_device=row.preferred_device,
    )
    return _to_settings_response(row)
