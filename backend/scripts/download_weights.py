"""CLI script to download verified underwater YOLO weights from Hugging Face."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import DEFAULT_MODEL_KEY, MODEL_CATALOG, ensure_directories  # noqa: E402
from app.services.model_adapter import model_manager  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Download AquaVision AI underwater model weights.")
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL_KEY,
        choices=list(MODEL_CATALOG.keys()),
        help="Model catalog key to download",
    )
    args = parser.parse_args()

    ensure_directories()
    print(f"Downloading and verifying '{args.model}'...")
    status = model_manager.download_catalog_weights(args.model)
    print(f"Status: {status.status} | Device: {status.device} | Classes ({len(status.supported_classes)}): {status.supported_classes}")
    return 0 if status.loaded else 1


if __name__ == "__main__":
    raise SystemExit(main())
