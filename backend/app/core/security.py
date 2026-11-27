from __future__ import annotations

import hashlib
import re
import uuid
from pathlib import Path
from typing import Set

from fastapi import HTTPException, UploadFile, status

from app.core.config import (
    ALLOWED_IMAGE_EXTENSIONS,
    ALLOWED_VIDEO_EXTENSIONS,
    STORAGE_DIR,
    WEIGHTS_DIR,
)

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str | None, default_ext: str = "") -> str:
    """Strip directory traversal components and unsafe characters from an uploaded filename."""
    raw = Path(filename or "upload").name
    stem = Path(raw).stem
    ext = Path(raw).suffix.lower() or default_ext
    clean_stem = SAFE_FILENAME_RE.sub("_", stem).strip("._-") or "media"
    clean_stem = clean_stem[:80]
    clean_ext = re.sub(r"[^a-z0-9.]", "", ext)[:12]
    return f"{clean_stem}{clean_ext}"


def build_unique_filename(original_name: str | None, default_ext: str = "") -> str:
    """Generate a collision-free sanitized filename with a short UUID prefix."""
    safe = sanitize_filename(original_name, default_ext=default_ext)
    uid = uuid.uuid4().hex[:12]
    return f"{uid}_{safe}"


def ensure_within_directory(target_path: Path, allowed_root: Path) -> Path:
    """Ensure a resolved path resides strictly within allowed_root to prevent traversal."""
    resolved_root = allowed_root.resolve()
    resolved_target = target_path.resolve()
    if resolved_root not in resolved_target.parents and resolved_target != resolved_root:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file path outside allowed storage boundary.",
        )
    return resolved_target


def resolve_storage_path(relative_path: str | None) -> Path | None:
    """Safely resolve a stored relative path under STORAGE_DIR."""
    if not relative_path:
        return None
    candidate = STORAGE_DIR / relative_path
    return ensure_within_directory(candidate, STORAGE_DIR)


def to_storage_relative(path: Path) -> str:
    """Convert an absolute storage path into a normalized POSIX relative path."""
    resolved = ensure_within_directory(path, STORAGE_DIR)
    return resolved.relative_to(STORAGE_DIR.resolve()).as_posix()


def validate_weights_path(path_str: str) -> Path:
    """Validate that custom model weights have .pt/.onnx extension and resolve cleanly."""
    if not path_str or not path_str.strip():
        raise HTTPException(status_code=400, detail="Weights path cannot be empty.")
    candidate = Path(path_str.strip()).expanduser()
    if not candidate.is_absolute():
        candidate = (WEIGHTS_DIR / candidate).resolve()
    else:
        candidate = candidate.resolve()
    if candidate.suffix.lower() not in {".pt", ".onnx"}:
        raise HTTPException(status_code=400, detail="Model weights must be a .pt or .onnx file.")
    return candidate


def check_image_magic_bytes(header: bytes) -> bool:
    """Verify image header bytes match JPEG, PNG, or WEBP signatures."""
    if len(header) < 12:
        return False
    is_jpeg = header.startswith(b"\xff\xd8\xff")
    is_png = header.startswith(b"\x89PNG\r\n\x1a\n")
    is_webp = header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    return is_jpeg or is_png or is_webp


def check_video_magic_bytes(header: bytes, ext: str) -> bool:
    """Verify basic container signatures for MP4/MOV/AVI/MKV/WEBM."""
    if len(header) < 12:
        return False
    if ext in {".mp4", ".mov"}:
        return b"ftyp" in header[:16] or header[:4] in {b"\x00\x00\x00\x18", b"\x00\x00\x00\x1c", b"\x00\x00\x00\x20"}
    if ext == ".avi":
        return header[:4] == b"RIFF" and header[8:12] == b"AVI "
    if ext in {".mkv", ".webm"}:
        return header.startswith(b"\x1a\x45\xdf\xa3")
    return False


async def save_validated_upload(
    upload: UploadFile,
    dest_dir: Path,
    allowed_extensions: Set[str],
    max_bytes: int,
    media_kind: str,
) -> tuple[Path, str, int]:
    """Stream-validate an uploaded file for extension, magic bytes, and max size, returning (path, sha256, size_bytes)."""
    if not upload.filename:
        raise HTTPException(status_code=400, detail="Uploaded file must have a filename.")

    ext = Path(upload.filename).suffix.lower()
    if ext not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported {media_kind} format '{ext or 'unknown'}'. Allowed: {', '.join(sorted(allowed_extensions))}.",
        )

    dest_dir.mkdir(parents=True, exist_ok=True)
    unique_name = build_unique_filename(upload.filename, default_ext=ext)
    dest_path = ensure_within_directory(dest_dir / unique_name, STORAGE_DIR)

    hasher = hashlib.sha256()
    total_bytes = 0
    first_chunk = True
    chunk_size = 1024 * 1024

    try:
        with dest_path.open("wb") as out_file:
            while True:
                chunk = await upload.read(chunk_size)
                if not chunk:
                    break
                if first_chunk:
                    first_chunk = False
                    if media_kind == "image" and not check_image_magic_bytes(chunk[:32]):
                        raise HTTPException(
                            status_code=400,
                            detail="File content does not match a valid JPG, PNG, or WEBP image signature.",
                        )
                    if media_kind == "video" and not check_video_magic_bytes(chunk[:32], ext):
                        raise HTTPException(
                            status_code=400,
                            detail=f"File content does not match a valid {ext.upper()} video container signature.",
                        )
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Uploaded file exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
                    )
                hasher.update(chunk)
                out_file.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    except Exception:
        if dest_path.exists():
            dest_path.unlink(missing_ok=True)
        raise
    finally:
        await upload.seek(0)

    return dest_path, hasher.hexdigest(), total_bytes


def validate_image_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}.",
        )
    return ext


def validate_video_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported video extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}.",
        )
    return ext
