from __future__ import annotations

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.deps import get_or_create_settings
from app.api.routes import analytics, aquasafe, auth, batches, detection, explorer, health, history, lost_object, reports, settings
from app.core.config import ALLOWED_CORS_ORIGINS, STORAGE_DIR, ensure_directories
from app.core.exceptions import register_exception_handlers
from app.db.database import SessionLocal, init_db
from app.services.model_adapter import model_manager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_directories()
    init_db()
    db = SessionLocal()
    try:
        cfg = get_or_create_settings(db)
        model_manager.initialize(
            model_key=cfg.active_model_key,
            custom_weights_path=cfg.custom_weights_path,
            preferred_device=getattr(cfg, "preferred_device", "auto"),
        )
    finally:
        db.close()
    yield


app = FastAPI(
    title="AquaVision AI API",
    description="Underwater Object Detection Using Neural Networks — Real-time CV analysis, tracking, persistence, and reporting.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

ensure_directories()
app.mount("/media", StaticFiles(directory=str(STORAGE_DIR)), name="media")

app.include_router(health.router, prefix="/api")
app.include_router(detection.router, prefix="/api")
app.include_router(batches.router, prefix="/api")
app.include_router(explorer.router, prefix="/api")
app.include_router(history.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(reports.router, prefix="/api")
app.include_router(settings.router, prefix="/api")
app.include_router(aquasafe.router, prefix="/api")
app.include_router(lost_object.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
