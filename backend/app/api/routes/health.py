from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_or_create_settings
from app.core.config import MODEL_CATALOG, PROJECT_ROOT
from app.core.security import validate_weights_path
from app.db.database import get_db
from app.schemas.common import HealthResponse, ModelStatusResponse
from app.services.model_adapter import model_manager

router = APIRouter(tags=["health & model"])

HERO_ASSET_FILENAMES = [
    "underwater-hero-scene.jpg",
    "underwater-hero-scene.jpeg",
    "underwater-hero-scene.png",
    "underwater-hero-scene.webp",
    "underwater_scene.jpg",
    "underwater_scene.png",
    "underwater_scene.webp",
]


@router.get("/assets/hero")
def get_hero_asset_status() -> dict[str, object]:
    """Check whether the user's selected underwater hero scene image exists in frontend/public/assets."""
    public_assets_dir = PROJECT_ROOT / "frontend" / "public" / "assets"
    for name in HERO_ASSET_FILENAMES:
        candidate = public_assets_dir / name
        if candidate.exists() and candidate.is_file() and candidate.stat().st_size > 0:
            return {
                "found": True,
                "url": f"/assets/{name}",
                "filename": name,
                "expected_path": "frontend/public/assets/underwater-hero-scene.jpg",
            }
    return {
        "found": False,
        "url": None,
        "filename": None,
        "expected_path": "frontend/public/assets/underwater-hero-scene.jpg",
        "supported_filenames": HERO_ASSET_FILENAMES,
    }


class LoadModelRequest(BaseModel):
    model_key: str | None = None
    custom_weights_path: str = ""
    preferred_device: str | None = None


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    model_status = model_manager.get_status()
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app_name="AquaVision AI",
        version="1.0.0",
        database_connected=db_ok,
        model_status=model_status.status,
        model_loaded=model_status.loaded,
        device=model_status.device,
    )


@router.get("/model", response_model=ModelStatusResponse)
def get_model_status() -> ModelStatusResponse:
    return model_manager.get_status()


@router.post("/model/download", response_model=ModelStatusResponse)
def download_model_weights(
    payload: LoadModelRequest | None = None,
    db: Session = Depends(get_db),
) -> ModelStatusResponse:
    settings = get_or_create_settings(db)
    target_key = (payload.model_key if payload and payload.model_key else settings.active_model_key)
    if target_key not in MODEL_CATALOG:
        raise HTTPException(status_code=400, detail=f"Unsupported catalog model key '{target_key}'.")
    try:
        status_resp = model_manager.download_catalog_weights(target_key)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to download model weights: {exc}") from exc

    settings.active_model_key = target_key
    settings.custom_weights_path = ""
    db.commit()
    return status_resp


@router.post("/model/load", response_model=ModelStatusResponse)
def load_model(payload: LoadModelRequest, db: Session = Depends(get_db)) -> ModelStatusResponse:
    settings = get_or_create_settings(db)
    req_dev = payload.preferred_device or settings.preferred_device or "auto"
    if req_dev == "cuda:0" and not model_manager.get_status().cuda_available:
        raise HTTPException(status_code=400, detail="Unsupported device 'cuda:0' — CUDA GPU is not available on this host.")

    custom_path = payload.custom_weights_path.strip()
    if custom_path:
        validated = validate_weights_path(custom_path)
        if not validated.exists() or not validated.is_file():
            raise HTTPException(status_code=400, detail=f"Custom weights file does not exist: {validated.name}")
        custom_path = str(validated)
        status_resp = model_manager.initialize(
            model_key=settings.active_model_key,
            custom_weights_path=custom_path,
            preferred_device=req_dev,
        )
        settings.custom_weights_path = custom_path
    else:
        target_key = payload.model_key or settings.active_model_key
        if target_key not in MODEL_CATALOG:
            raise HTTPException(status_code=400, detail=f"Unknown catalog model key '{target_key}'.")
        status_resp = model_manager.initialize(
            model_key=target_key,
            custom_weights_path="",
            preferred_device=req_dev,
        )
        settings.active_model_key = target_key
        settings.custom_weights_path = ""

    settings.preferred_device = req_dev
    db.commit()
    return status_resp


@router.post("/model/reload", response_model=ModelStatusResponse)
def reload_model() -> ModelStatusResponse:
    return model_manager.reload()


@router.post("/model/health-check")
def check_model_health() -> dict[str, object]:
    return model_manager.run_health_check()
