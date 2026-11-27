from __future__ import annotations

from typing import Generator
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from app.core.config import DATABASE_URL, ensure_directories

ensure_directories()

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)

if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def init_db() -> None:
    """Safely initialize database schema and apply lightweight SQLite column upgrades."""
    from sqlalchemy import text
    from app.db import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    if DATABASE_URL.startswith("sqlite"):
        with engine.begin() as conn:
            cols = {row[1] for row in conn.execute(text("PRAGMA table_info(detection_records)"))}
            if "batch_id" not in cols:
                conn.execute(text("ALTER TABLE detection_records ADD COLUMN batch_id VARCHAR(36)"))

            settings_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(app_settings)"))}
            settings_migrations = {
                "preferred_device": "ALTER TABLE app_settings ADD COLUMN preferred_device VARCHAR(32) NOT NULL DEFAULT 'auto'",
                "conf_high_threshold": "ALTER TABLE app_settings ADD COLUMN conf_high_threshold FLOAT NOT NULL DEFAULT 0.75",
                "conf_medium_threshold": "ALTER TABLE app_settings ADD COLUMN conf_medium_threshold FLOAT NOT NULL DEFAULT 0.45",
                "max_video_upload_mb": "ALTER TABLE app_settings ADD COLUMN max_video_upload_mb INTEGER NOT NULL DEFAULT 250",
                "default_category_filters": "ALTER TABLE app_settings ADD COLUMN default_category_filters JSON NOT NULL DEFAULT '[]'",
                "ui_theme": "ALTER TABLE app_settings ADD COLUMN ui_theme VARCHAR(32) NOT NULL DEFAULT 'abyss'",
                "animations_enabled": "ALTER TABLE app_settings ADD COLUMN animations_enabled BOOLEAN NOT NULL DEFAULT 1",
                "reduced_motion": "ALTER TABLE app_settings ADD COLUMN reduced_motion BOOLEAN NOT NULL DEFAULT 0",
                "default_export_format": "ALTER TABLE app_settings ADD COLUMN default_export_format VARCHAR(16) NOT NULL DEFAULT 'pdf'",
            }
            for col_name, ddl in settings_migrations.items():
                if col_name not in settings_cols:
                    conn.execute(text(ddl))


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a transactional SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
