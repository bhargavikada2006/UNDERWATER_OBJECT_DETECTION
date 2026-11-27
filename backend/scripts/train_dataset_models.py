"""Train AquaVision AI custom YOLO weights and dataset CLIP prototypes from <repo>/datasets/."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List

import cv2
import torch
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
DATASETS_DIR = REPO_ROOT / "datasets"
WEIGHTS_DIR = BACKEND_DIR / "weights"

LOST_CLASS_LABELS: Dict[int, str] = {
    0: "gold chain",
    1: "silver chain",
    2: "ring",
    3: "bracelet",
    4: "necklace",
    5: "watch",
    6: "earrings",
    7: "key",
    8: "smartphone",
    9: "wallet",
    10: "sunglasses",
    11: "camera",
    12: "metal object",
    13: "coin",
}


def _collect_dataset_crops(
    dataset_root: Path,
    class_map: Dict[int, str],
    max_per_class: int = 12,
) -> Dict[str, List[Image.Image]]:
    crops_by_label: Dict[str, List[Image.Image]] = {}
    for split in ("train", "val"):
        img_dir = dataset_root / "images" / split
        lbl_dir = dataset_root / "labels" / split
        if not img_dir.exists() or not lbl_dir.exists():
            continue
        for lbl_path in sorted(lbl_dir.glob("*.txt")):
            img_path = None
            for ext in (".jpg", ".jpeg", ".png"):
                cand = img_dir / f"{lbl_path.stem}{ext}"
                if cand.exists():
                    img_path = cand
                    break
            if img_path is None:
                continue
            bgr = cv2.imread(str(img_path))
            if bgr is None:
                continue
            h, w = bgr.shape[:2]
            for line in lbl_path.read_text(encoding="utf-8").splitlines():
                parts = line.strip().split()
                if len(parts) != 5:
                    continue
                cls_id = int(float(parts[0]))
                label = class_map.get(cls_id)
                if not label:
                    continue
                bucket = crops_by_label.setdefault(label, [])
                if len(bucket) >= max_per_class:
                    continue
                cx, cy, bw, bh = [float(v) for v in parts[1:]]
                x1 = max(0, int((cx - bw / 2.0) * w))
                y1 = max(0, int((cy - bh / 2.0) * h))
                x2 = min(w, int((cx + bw / 2.0) * w))
                y2 = min(h, int((cy + bh / 2.0) * h))
                if x2 - x1 < 12 or y2 - y1 < 12:
                    continue
                rgb = cv2.cvtColor(bgr[y1:y2, x1:x2], cv2.COLOR_BGR2RGB)
                bucket.append(Image.fromarray(rgb))
    return crops_by_label


def build_clip_prototypes(output_path: Path) -> Dict[str, int]:
    """Encode ground-truth crops from datasets/lost_objects and datasets/underwater_waste with OpenCLIP ViT-B-32."""
    import open_clip

    model, _, preprocess = open_clip.create_model_and_transforms("ViT-B-32", pretrained="openai")
    model.eval()

    crops_map = _collect_dataset_crops(DATASETS_DIR / "lost_objects", LOST_CLASS_LABELS, max_per_class=12)
    waste_crops = _collect_dataset_crops(DATASETS_DIR / "underwater_waste", {0: "plastic bottle"}, max_per_class=24)
    for k, v in waste_crops.items():
        crops_map.setdefault(k, []).extend(v)

    prototypes: Dict[str, torch.Tensor] = {}
    counts: Dict[str, int] = {}
    with torch.no_grad():
        for label, imgs in crops_map.items():
            if not imgs:
                continue
            batch = torch.stack([preprocess(im) for im in imgs])
            feats = model.encode_image(batch)
            feats = feats / feats.norm(dim=-1, keepdim=True)
            proto = feats.mean(dim=0)
            proto = proto / proto.norm()
            prototypes[label] = proto.cpu()
            counts[label] = len(imgs)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"prototypes": prototypes, "counts": counts}, output_path)
    print("CLIP_PROTOTYPES_SAVED:", str(output_path), counts, flush=True)
    return counts


def train_lost_objects_yolo(epochs: int = 20, imgsz: int = 416) -> Path:
    """Train YOLOv8n on datasets/lost_objects and save best weights to backend/weights/lost_objects_custom.pt."""
    import shutil
    from ultralytics import YOLO

    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    base_pt = WEIGHTS_DIR / "yolov8n.pt"
    model = YOLO(str(base_pt) if base_pt.exists() else "yolov8n.pt")
    results = model.train(
        data=str(BACKEND_DIR / "training" / "lost_objects_dataset.yaml"),
        epochs=epochs,
        imgsz=imgsz,
        batch=16,
        workers=0,
        project=str(BACKEND_DIR / "training" / "runs"),
        name="lost_objects_yolov8n",
        exist_ok=True,
        verbose=False,
    )
    save_dir = Path(getattr(results, "save_dir", BACKEND_DIR / "training" / "runs" / "lost_objects_yolov8n"))
    best_pt = save_dir / "weights" / "best.pt"
    last_pt = save_dir / "weights" / "last.pt"
    src = best_pt if best_pt.exists() else last_pt
    if not src.exists():
        raise FileNotFoundError(f"Trained weights not found in {save_dir}")

    dst = WEIGHTS_DIR / "lost_objects_custom.pt"
    shutil.copy2(src, dst)
    print("LOST_OBJECTS_WEIGHTS_SAVED:", str(dst), f"({dst.stat().st_size / (1024 * 1024):.2f} MB)", flush=True)
    return dst


def main() -> int:
    parser = argparse.ArgumentParser(description="Train custom YOLO weights and build dataset CLIP prototypes.")
    parser.add_argument("--epochs", type=int, default=20, help="YOLO training epochs for lost_objects_custom.pt")
    parser.add_argument("--imgsz", type=int, default=416, help="Image size for YOLO training")
    parser.add_argument("--skip-yolo", action="store_true", help="Only build CLIP visual prototypes")
    args = parser.parse_args()

    build_clip_prototypes(WEIGHTS_DIR / "dataset_clip_prototypes.pt")
    if not args.skip_yolo:
        train_lost_objects_yolo(epochs=args.epochs, imgsz=args.imgsz)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
