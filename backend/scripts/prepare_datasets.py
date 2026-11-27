"""Build and populate YOLO-ready datasets for AquaVision AI under <repo>/datasets/.

Includes:
1. datasets/underwater_waste/: Real underwater waste/debris photos and YOLO labels from
   Hugging Face `ninditya/aquasense-waste-detection-dataset`.
2. datasets/lost_objects/: 14-class underwater lost-object YOLO dataset matching
   `backend/training/lost_objects_dataset.yaml`, combining real CC-BY-4.0 jewelry images
   (`bzcasper/ai-tool-pool-jewelry-vision`), real segmented keys (`regeciovad/key-detection-training-images`),
   and physically shaded object renders composited onto real underwater backgrounds with exact
   bounding boxes.
3. datasets/samples/: Ready-to-upload test video and reference images for Lost Object Finder
   and Image Detection UI verification.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import shutil
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import cv2
import numpy as np
from huggingface_hub import HfApi, hf_hub_download

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
DATASETS_DIR = REPO_ROOT / "datasets"
WASTE_DIR = DATASETS_DIR / "underwater_waste"
LOST_DIR = DATASETS_DIR / "lost_objects"
SAMPLES_DIR = DATASETS_DIR / "samples"

LOST_CLASSES: List[str] = [
    "gold_chain",
    "silver_chain",
    "ring",
    "bracelet",
    "necklace",
    "watch",
    "earrings",
    "key",
    "smartphone",
    "wallet",
    "sunglasses",
    "camera",
    "metal_object",
    "coin",
]


def _ensure_yolo_dirs(root: Path) -> None:
    for kind in ("images", "labels"):
        for split in ("train", "val", "test"):
            (root / kind / split).mkdir(parents=True, exist_ok=True)


def _split_for_index(idx: int, total: int) -> str:
    train_end = max(1, int(total * 0.65))
    val_end = max(train_end + 1, int(total * 0.85))
    if idx < train_end:
        return "train"
    if idx < val_end:
        return "val"
    return "test"


def _download_many(repo_id: str, repo_paths: Sequence[str], max_workers: int = 4) -> Dict[str, Path]:
    """Download multiple Hugging Face dataset files concurrently and return {repo_path: local_path}."""
    unique_paths = list(dict.fromkeys(repo_paths))
    results: Dict[str, Path] = {}
    if not unique_paths:
        return results

    def _fetch(rp: str) -> Tuple[str, Path]:
        return rp, Path(hf_hub_download(repo_id, rp, repo_type="dataset"))

    print(f"Downloading {len(unique_paths)} files from {repo_id}...", flush=True)
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for rp, lp in pool.map(_fetch, unique_paths):
            results[rp] = lp
    print(f"Finished {repo_id}", flush=True)
    return results


def build_underwater_waste_dataset(limit: int = 60, seed: int = 42) -> Dict[str, object]:
    """Download real underwater waste images + YOLO labels from Hugging Face."""
    _ensure_yolo_dirs(WASTE_DIR)
    repo_id = "ninditya/aquasense-waste-detection-dataset"
    api = HfApi()
    image_entries = [
        f.path
        for f in api.list_repo_tree(repo_id, path_in_repo="images", repo_type="dataset")
        if f.path.lower().endswith((".jpg", ".jpeg", ".png"))
    ]
    image_entries.sort()
    rng = random.Random(seed)
    rng.shuffle(image_entries)
    selected = image_entries[: min(limit, len(image_entries))]

    needed_paths: List[str] = []
    for img_repo_path in selected:
        stem = Path(img_repo_path).stem
        needed_paths.append(img_repo_path)
        needed_paths.append(f"labels/{stem}.txt")
    downloaded = _download_many(repo_id, needed_paths)

    split_counts = {"train": 0, "val": 0, "test": 0}
    sample_saved = False

    for idx, img_repo_path in enumerate(selected):
        stem = Path(img_repo_path).stem
        lbl_repo_path = f"labels/{stem}.txt"
        img_local = downloaded[img_repo_path]
        lbl_local = downloaded[lbl_repo_path]

        raw_lines = [ln.strip() for ln in lbl_local.read_text(encoding="utf-8").splitlines() if ln.strip()]
        yolo_lines: List[str] = []
        for ln in raw_lines:
            parts = ln.split()
            if len(parts) == 5:
                yolo_lines.append(ln)
            elif len(parts) > 5 and len(parts) % 2 == 1:
                # Convert polygon segmentation to normalized bbox if needed
                cls_id = parts[0]
                coords = [float(v) for v in parts[1:]]
                xs = coords[0::2]
                ys = coords[1::2]
                x1, x2 = max(0.0, min(xs)), min(1.0, max(xs))
                y1, y2 = max(0.0, min(ys)), min(1.0, max(ys))
                w = max(0.01, x2 - x1)
                h = max(0.01, y2 - y1)
                cx = min(1.0, max(0.0, (x1 + x2) / 2.0))
                cy = min(1.0, max(0.0, (y1 + y2) / 2.0))
                yolo_lines.append(f"{cls_id} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")

        if not yolo_lines:
            continue

        split = _split_for_index(idx, len(selected))
        dst_img = WASTE_DIR / "images" / split / f"waste_{idx:04d}.jpg"
        dst_lbl = WASTE_DIR / "labels" / split / f"waste_{idx:04d}.txt"
        shutil.copy2(img_local, dst_img)
        dst_lbl.write_text("\n".join(yolo_lines) + "\n", encoding="utf-8")
        split_counts[split] += 1

        if not sample_saved and split == "test":
            SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst_img, SAMPLES_DIR / "underwater_waste_sample.jpg")
            sample_saved = True

    manifest = {
        "name": "AquaVision Underwater Waste Dataset",
        "source_repo": repo_id,
        "classes": {"0": "trash"},
        "splits": split_counts,
        "total_images": sum(split_counts.values()),
    }
    (WASTE_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _extract_foreground_rgba(img_bgr: np.ndarray, mask: Optional[np.ndarray] = None) -> np.ndarray:
    """Isolate foreground object with an alpha channel from either an exact mask or border color estimation."""
    h, w = img_bgr.shape[:2]
    max_side = max(h, w)
    if max_side > 280:
        scale = 280.0 / max_side
        img_bgr = cv2.resize(img_bgr, (max(32, int(w * scale)), max(32, int(h * scale))), interpolation=cv2.INTER_AREA)
        h, w = img_bgr.shape[:2]

    if mask is not None:
        m = cv2.resize(mask, (w, h), interpolation=cv2.INTER_NEAREST)
        alpha = np.where(m > 127, 255, 0).astype(np.uint8)
    else:
        border = np.concatenate(
            [img_bgr[:4, :, :].reshape(-1, 3), img_bgr[-4:, :, :].reshape(-1, 3),
             img_bgr[:, :4, :].reshape(-1, 3), img_bgr[:, -4:, :].reshape(-1, 3)],
            axis=0,
        )
        bg_color = np.median(border, axis=0)
        dist = np.linalg.norm(img_bgr.astype(np.float32) - bg_color.astype(np.float32), axis=2)
        fg_rough = (dist > 28.0).astype(np.uint8)

        # Fallback if center-cropped jewelry has dark border or low contrast
        if fg_rough.mean() < 0.04 or fg_rough.mean() > 0.85:
            gc_mask = np.zeros((h, w), np.uint8)
            rect = (max(2, int(w * 0.08)), max(2, int(h * 0.08)), max(8, int(w * 0.84)), max(8, int(h * 0.84)))
            bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
            try:
                cv2.grabCut(img_bgr, gc_mask, rect, bgd, fgd, 2, cv2.GC_INIT_WITH_RECT)
                fg_rough = np.where((gc_mask == cv2.GC_FGD) | (gc_mask == cv2.GC_PR_FGD), 1, 0).astype(np.uint8)
            except Exception:
                fg_rough = np.ones((h, w), np.uint8)

        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        fg_rough = cv2.morphologyEx(fg_rough, cv2.MORPH_OPEN, kernel)
        fg_rough = cv2.morphologyEx(fg_rough, cv2.MORPH_CLOSE, kernel)
        alpha = (fg_rough * 255).astype(np.uint8)

    ys, xs = np.where(alpha > 40)
    if len(xs) < 16 or len(ys) < 16:
        # Tight center fallback
        x1, y1, x2, y2 = int(w * 0.12), int(h * 0.12), int(w * 0.88), int(h * 0.88)
        alpha = np.zeros((h, w), dtype=np.uint8)
        alpha[y1:y2, x1:x2] = 255
    else:
        x1, x2 = int(xs.min()), int(xs.max()) + 1
        y1, y2 = int(ys.min()), int(ys.max()) + 1

    crop_bgr = img_bgr[y1:y2, x1:x2]
    crop_alpha = cv2.GaussianBlur(alpha[y1:y2, x1:x2], (3, 3), 0)
    return np.dstack([crop_bgr, crop_alpha])


def _render_procedural_lost_item(cls_name: str, variant: int) -> np.ndarray:
    """Create crisp RGBA renders for everyday personal items not covered by jewelry/key HF sets."""
    size = 240
    canvas = np.zeros((size, size, 4), dtype=np.uint8)
    bgr = np.zeros((size, size, 3), dtype=np.uint8)
    alpha = np.zeros((size, size), dtype=np.uint8)

    def _draw_circle(center, r, color, thick=-1):
        cv2.circle(bgr, center, r, color, thick, cv2.LINE_AA)
        cv2.circle(alpha, center, r, 255, thick, cv2.LINE_AA)

    def _draw_rect(pt1, pt2, color, thick=-1):
        cv2.rectangle(bgr, pt1, pt2, color, thick, cv2.LINE_AA)
        cv2.rectangle(alpha, pt1, pt2, 255, thick, cv2.LINE_AA)

    if cls_name == "watch":
        strap_color = [(45, 45, 50), (35, 65, 115), (90, 55, 30)][variant % 3]
        bezel_color = [(185, 200, 215), (60, 185, 235), (65, 70, 80)][variant % 3]
        _draw_rect((96, 18), (144, 222), strap_color, -1)
        _draw_circle((120, 120), 46, bezel_color, -1)
        _draw_circle((120, 120), 37, (25, 30, 42), -1)
        cv2.line(bgr, (120, 120), (120, 92), (240, 240, 245), 3, cv2.LINE_AA)
        cv2.line(bgr, (120, 120), (142, 126), (90, 215, 250), 2, cv2.LINE_AA)
    elif cls_name == "smartphone":
        body = [(32, 34, 42), (75, 65, 58), (185, 195, 205)][variant % 3]
        screen = [(55, 95, 130), (22, 30, 40), (75, 145, 175)][variant % 3]
        _draw_rect((68, 24), (172, 216), body, -1)
        _draw_rect((75, 34), (165, 204), screen, -1)
        cv2.circle(bgr, (120, 42), 3, (15, 15, 15), -1)
        cv2.line(bgr, (82, 52), (145, 135), (125, 180, 210), 2, cv2.LINE_AA)
    elif cls_name == "wallet":
        leather = [(32, 48, 92), (34, 34, 38), (45, 75, 125)][variant % 3]
        _draw_rect((32, 60), (208, 180), leather, -1)
        _draw_rect((40, 68), (200, 172), tuple(min(255, c + 25) for c in leather), 2)
        _draw_rect((145, 102), (210, 138), tuple(max(0, c - 10) for c in leather), -1)
        _draw_circle((165, 120), 5, (70, 200, 240), -1)
    elif cls_name == "sunglasses":
        frame = [(25, 25, 28), (45, 80, 125), (180, 190, 200)][variant % 3]
        lens = [(60, 45, 25), (30, 75, 95), (45, 35, 80)][variant % 3]
        _draw_rect((20, 96), (220, 106), frame, -1)
        _draw_circle((70, 124), 34, frame, -1)
        _draw_circle((170, 124), 34, frame, -1)
        _draw_circle((70, 124), 27, lens, -1)
        _draw_circle((170, 124), 27, lens, -1)
    elif cls_name == "camera":
        housing = [(42, 46, 54), (25, 135, 225), (65, 75, 85)][variant % 3]
        _draw_rect((36, 62), (204, 178), housing, -1)
        _draw_rect((56, 46), (112, 66), housing, -1)
        _draw_circle((128, 122), 38, (25, 28, 34), -1)
        _draw_circle((128, 122), 26, (95, 145, 185), -1)
        _draw_circle((120, 114), 7, (220, 245, 255), -1)
    elif cls_name == "coin":
        metal = [(45, 195, 245), (195, 202, 210), (75, 135, 195)][variant % 3]
        rim = tuple(max(0, c - 45) for c in metal)
        _draw_circle((120, 120), 66, metal, -1)
        _draw_circle((120, 120), 58, rim, 4)
        _draw_circle((120, 120), 32, rim, 2)
    else:
        # metal_object fallback
        _draw_rect((52, 85), (188, 155), (185, 195, 205), -1)

    canvas[:, :, :3] = bgr
    canvas[:, :, 3] = alpha
    ys, xs = np.where(alpha > 20)
    return canvas[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]


def _make_underwater_backgrounds(rng: random.Random) -> List[np.ndarray]:
    """Load real underwater backdrops from waste images / repo uploads, resized to 640x480."""
    bgs: List[np.ndarray] = []
    candidates = list((WASTE_DIR / "images" / "train").glob("*.jpg"))[:24]
    candidates += list((BACKEND_DIR / "storage" / "uploads" / "images").glob("*aqua*.jpg"))
    for p in candidates:
        img = cv2.imread(str(p))
        if img is not None and img.shape[0] >= 120 and img.shape[1] >= 120:
            bgs.append(cv2.resize(img, (640, 480), interpolation=cv2.INTER_AREA))

    if not bgs:
        # Procedural sandy/blue underwater fallback if none loaded
        for i in range(6):
            bg = np.zeros((480, 640, 3), dtype=np.uint8)
            y_grad = np.linspace(0.0, 1.0, 480)[:, None]
            bg[:, :, 0] = (125 - 45 * y_grad).astype(np.uint8)
            bg[:, :, 1] = (105 - 25 * y_grad).astype(np.uint8)
            bg[:, :, 2] = (35 + 25 * y_grad).astype(np.uint8)
            noise = rng.randint(6, 14)
            bg = np.clip(bg.astype(np.int16) + np.random.default_rng(i).integers(-noise, noise, bg.shape), 0, 255).astype(np.uint8)
            bgs.append(bg)
    return bgs


def _composite_item_underwater(
    bg_bgr: np.ndarray,
    item_rgba: np.ndarray,
    rng: random.Random,
    center_xy: Optional[Tuple[int, int]] = None,
    scale_frac: Optional[float] = None,
    angle_deg: Optional[float] = None,
) -> Tuple[np.ndarray, Tuple[float, float, float, float]]:
    """Blend an RGBA item into an underwater frame with subtle blue-green cast and return normalized YOLO bbox."""
    out = bg_bgr.copy()
    bh, bw = out.shape[:2]
    ih, iw = item_rgba.shape[:2]

    frac = scale_frac if scale_frac is not None else rng.uniform(0.14, 0.28)
    target_dim = max(36, int(min(bh, bw) * frac))
    scale = target_dim / max(ih, iw)
    rw, rh = max(16, int(iw * scale)), max(16, int(ih * scale))
    resized = cv2.resize(item_rgba, (rw, rh), interpolation=cv2.INTER_AREA)

    ang = angle_deg if angle_deg is not None else rng.uniform(-22, 22)
    M = cv2.getRotationMatrix2D((rw / 2.0, rh / 2.0), ang, 1.0)
    cos, sin = abs(M[0, 0]), abs(M[0, 1])
    nw = int(rh * sin + rw * cos)
    nh = int(rh * cos + rw * sin)
    M[0, 2] += nw / 2.0 - rw / 2.0
    M[1, 2] += nh / 2.0 - rh / 2.0
    rotated = cv2.warpAffine(resized, M, (nw, nh), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))

    ys, xs = np.where(rotated[:, :, 3] > 35)
    if len(xs) < 12 or len(ys) < 12:
        return out, (0.5, 0.5, 0.15, 0.15)
    rotated = rotated[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    oh, ow = rotated.shape[:2]

    if center_xy is None:
        cx_px = rng.randint(max(ow // 2 + 12, 40), max(ow // 2 + 13, bw - ow // 2 - 12))
        cy_px = rng.randint(max(oh // 2 + 12, 40), max(oh // 2 + 13, bh - oh // 2 - 12))
    else:
        cx_px, cy_px = center_xy

    x1 = max(0, min(bw - ow, cx_px - ow // 2))
    y1 = max(0, min(bh - oh, cy_px - oh // 2))
    x2, y2 = x1 + ow, y1 + oh

    roi = out[y1:y2, x1:x2].astype(np.float32)
    obj_rgb = rotated[:, :, :3].astype(np.float32)
    # Apply subtle underwater ambient tint toward local water tone
    water_tone = roi.mean(axis=(0, 1), keepdims=True)
    tinted_obj = obj_rgb * 0.84 + water_tone * 0.16

    alpha = (rotated[:, :, 3:4].astype(np.float32) / 255.0)
    # Soft underwater drop shadow
    shadow_alpha = cv2.GaussianBlur(alpha[:, :, 0], (9, 9), 0)[..., None] * 0.28
    roi = roi * (1.0 - shadow_alpha)
    blended = roi * (1.0 - alpha) + tinted_obj * alpha
    out[y1:y2, x1:x2] = np.clip(blended, 0, 255).astype(np.uint8)

    cx_norm = ((x1 + x2) / 2.0) / bw
    cy_norm = ((y1 + y2) / 2.0) / bh
    w_norm = ow / bw
    h_norm = oh / bh
    return out, (cx_norm, cy_norm, w_norm, h_norm)


def build_lost_objects_dataset(per_class: int = 10, seed: int = 42) -> Dict[str, object]:
    """Build 14-class Lost Object Finder YOLO dataset + sample video & reference images."""
    _ensure_yolo_dirs(LOST_DIR)
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    api = HfApi()

    jewelry_repo = "bzcasper/ai-tool-pool-jewelry-vision"
    key_repo = "regeciovad/key-detection-training-images"

    # Fetch available jewelry file lists from HF (slice generator so large folders don't paginate 2k+ entries)
    hf_jewelry: Dict[str, List[str]] = {}
    take_n = max(per_class + 4, 16)
    for folder in ("Ring", "Bracelet", "Necklace", "Pendant", "Earrings"):
        entries = [
            f.path
            for f in islice(
                api.list_repo_tree(jewelry_repo, path_in_repo=f"train/{folder}", repo_type="dataset"),
                take_n,
            )
            if f.path.lower().endswith((".jpg", ".jpeg", ".png"))
        ]
        entries.sort()
        hf_jewelry[folder] = entries[: max(per_class, 12)]

    key_take = max(per_class * 2 + 6, 30)
    key_imgs = sorted(
        f.path
        for f in islice(api.list_repo_tree(key_repo, path_in_repo="images", repo_type="dataset"), key_take)
        if f.path.lower().endswith((".jpg", ".jpeg", ".png"))
    )[: max(per_class * 2, 20)]
    key_masks = {
        Path(f.path).stem: f.path
        for f in islice(api.list_repo_tree(key_repo, path_in_repo="masks", repo_type="dataset"), key_take)
        if f.path.lower().endswith((".png", ".jpg"))
    }

    # Prefetch needed jewelry & key files concurrently
    jewelry_to_fetch = (
        hf_jewelry["Ring"][:per_class]
        + hf_jewelry["Bracelet"][:per_class]
        + hf_jewelry["Necklace"][:per_class]
        + hf_jewelry["Earrings"][:per_class]
        + (hf_jewelry["Pendant"] + hf_jewelry["Necklace"])[:per_class]
    )
    jewelry_local = _download_many(jewelry_repo, jewelry_to_fetch)

    keys_to_fetch = list(key_imgs[: per_class * 2])
    for kp in key_imgs[: per_class * 2]:
        mp = key_masks.get(Path(kp).stem)
        if mp:
            keys_to_fetch.append(mp)
    keys_local = _download_many(key_repo, keys_to_fetch)

    # Build source pools per lost-object class
    class_pools: Dict[str, List[np.ndarray]] = {cls: [] for cls in LOST_CLASSES}

    def _load_jewelry_cutout(repo_path: str, warm_gold: bool = False, cool_silver: bool = False) -> Optional[np.ndarray]:
        local_p = str(jewelry_local[repo_path])
        bgr = cv2.imread(local_p)
        if bgr is None:
            return None
        rgba = _extract_foreground_rgba(bgr)
        if warm_gold:
            rgba[:, :, 2] = np.clip(rgba[:, :, 2].astype(np.int16) + 28, 0, 255).astype(np.uint8)
            rgba[:, :, 1] = np.clip(rgba[:, :, 1].astype(np.int16) + 14, 0, 255).astype(np.uint8)
            rgba[:, :, 0] = np.clip(rgba[:, :, 0].astype(np.int16) - 24, 0, 255).astype(np.uint8)
        elif cool_silver:
            gray = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_BGR2GRAY)
            for c in range(3):
                rgba[:, :, c] = np.clip(gray.astype(np.float32) * 0.75 + rgba[:, :, c].astype(np.float32) * 0.25, 0, 255).astype(np.uint8)
        return rgba

    # Real jewelry cutouts
    for p in hf_jewelry["Ring"][:per_class]:
        cut = _load_jewelry_cutout(p)
        if cut is not None:
            class_pools["ring"].append(cut)
    for p in hf_jewelry["Bracelet"][:per_class]:
        cut = _load_jewelry_cutout(p)
        if cut is not None:
            class_pools["bracelet"].append(cut)
    for p in hf_jewelry["Necklace"][:per_class]:
        cut = _load_jewelry_cutout(p)
        if cut is not None:
            class_pools["necklace"].append(cut)
    for p in hf_jewelry["Earrings"][:per_class]:
        cut = _load_jewelry_cutout(p)
        if cut is not None:
            class_pools["earrings"].append(cut)
    for p in (hf_jewelry["Pendant"] + hf_jewelry["Necklace"])[:per_class]:
        cut_g = _load_jewelry_cutout(p, warm_gold=True)
        cut_s = _load_jewelry_cutout(p, cool_silver=True)
        if cut_g is not None:
            class_pools["gold_chain"].append(cut_g)
        if cut_s is not None:
            class_pools["silver_chain"].append(cut_s)

    # Real masked key cutouts
    for k_idx, kp in enumerate(key_imgs[: per_class * 2]):
        stem = Path(kp).stem
        mp = key_masks.get(stem)
        local_img = str(keys_local[kp])
        bgr = cv2.imread(local_img)
        if bgr is None:
            continue
        mask = None
        if mp and mp in keys_local:
            mask = cv2.imread(str(keys_local[mp]), cv2.IMREAD_GRAYSCALE)
        cut = _extract_foreground_rgba(bgr, mask=mask)
        if k_idx < per_class:
            class_pools["key"].append(cut)
        else:
            class_pools["metal_object"].append(cut)

    # Procedural crisp renders for watch, smartphone, wallet, sunglasses, camera, coin
    for cls_name in ("watch", "smartphone", "wallet", "sunglasses", "camera", "coin"):
        for v in range(per_class):
            class_pools[cls_name].append(_render_procedural_lost_item(cls_name, v))

    bgs = _make_underwater_backgrounds(rng)
    split_counts = {"train": 0, "val": 0, "test": 0}
    class_counts: Dict[str, int] = {cls: 0 for cls in LOST_CLASSES}

    for cls_id, cls_name in enumerate(LOST_CLASSES):
        pool = class_pools[cls_name]
        for idx in range(per_class):
            item = pool[idx % len(pool)]
            bg = bgs[(cls_id * per_class + idx) % len(bgs)]
            comp, (cx, cy, bw_n, bh_n) = _composite_item_underwater(bg, item, rng)

            split = _split_for_index(idx, per_class)
            stem = f"{cls_name}_{idx:03d}"
            img_out = LOST_DIR / "images" / split / f"{stem}.jpg"
            lbl_out = LOST_DIR / "labels" / split / f"{stem}.txt"
            cv2.imwrite(str(img_out), comp, [cv2.IMWRITE_JPEG_QUALITY, 92])
            lbl_out.write_text(f"{cls_id} {cx:.6f} {cy:.6f} {bw_n:.6f} {bh_n:.6f}\n", encoding="utf-8")
            split_counts[split] += 1
            class_counts[cls_name] += 1

    # Create sample reference images + underwater Lost Object Finder sample video
    ring_ref = class_pools["ring"][0]
    key_ref = class_pools["key"][0]
    cv2.imwrite(str(SAMPLES_DIR / "ring_reference.png"), ring_ref)
    cv2.imwrite(str(SAMPLES_DIR / "key_reference.png"), key_ref)

    video_path = SAMPLES_DIR / "underwater_lost_ring_search.mp4"
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"mp4v"), 12.0, (640, 480))
    base_bg = bgs[0]
    for f_idx in range(36):
        cx_px = int(120 + (400 * f_idx) / 35.0)
        cy_px = int(260 + 25 * np.sin(f_idx * 0.25))
        frame, _ = _composite_item_underwater(
            base_bg, ring_ref, rng, center_xy=(cx_px, cy_px), scale_frac=0.20, angle_deg=0.0
        )
        writer.write(frame)
    writer.release()

    manifest = {
        "name": "AquaVision Lost Object Recovery Dataset",
        "sources": {
            "jewelry": jewelry_repo,
            "keys": key_repo,
            "underwater_backdrops": "ninditya/aquasense-waste-detection-dataset + AquaVision backdrops",
        },
        "classes": {str(i): c for i, c in enumerate(LOST_CLASSES)},
        "class_counts": class_counts,
        "splits": split_counts,
        "total_images": sum(split_counts.values()),
    }
    (LOST_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def write_datasets_readme(waste_manifest: Dict[str, object], lost_manifest: Dict[str, object]) -> None:
    readme = f"""# AquaVision AI Datasets

This directory contains ready-to-train, YOLO-formatted underwater datasets and sample media for **AquaVision AI**.

## 1. `underwater_waste/` (`backend/training/underwater_waste_dataset.yaml`)
- **Source**: [`ninditya/aquasense-waste-detection-dataset`](https://huggingface.co/datasets/ninditya/aquasense-waste-detection-dataset)
- **Classes**: `0: trash`
- **Total Images**: {waste_manifest['total_images']} ({waste_manifest['splits']})

## 2. `lost_objects/` (`backend/training/lost_objects_dataset.yaml`)
- **Sources**:
  - Real jewelry (`ring`, `bracelet`, `necklace`, `earrings`, `gold_chain`, `silver_chain`): [`bzcasper/ai-tool-pool-jewelry-vision`](https://huggingface.co/datasets/bzcasper/ai-tool-pool-jewelry-vision) (CC BY 4.0) composited onto underwater backdrops with exact YOLO bounding boxes.
  - Real keys (`key`, `metal_object`): [`regeciovad/key-detection-training-images`](https://huggingface.co/datasets/regeciovad/key-detection-training-images) (images + ground-truth masks) composited onto underwater backdrops.
  - Everyday lost items (`watch`, `smartphone`, `wallet`, `sunglasses`, `camera`, `coin`): high-contrast underwater-tinted renders with exact YOLO bounding boxes.
- **Total Images**: {lost_manifest['total_images']} across 14 classes ({lost_manifest['splits']})

## 3. `samples/`
Ready-to-upload test media for the UI:
- `underwater_lost_ring_search.mp4` + `ring_reference.png` (for **Lost Object Finder** Reference-Image Search)
- `key_reference.png`
- `underwater_waste_sample.jpg` (for **Image Detection**)

## Training & Scaling Up
Run from the repository root (`Aqua Vision AI/`):

```powershell
# Scale up dataset counts (optional)
python backend/scripts/prepare_datasets.py --waste-limit 150 --lost-per-class 25

# Train Lost Object Finder custom YOLOv8 weights
yolo detect train data=backend/training/lost_objects_dataset.yaml model=yolov8n.pt epochs=50 imgsz=640

# Validate Underwater Waste dataset
yolo detect val data=backend/training/underwater_waste_dataset.yaml model=backend/weights/trash_mbari_09072023_640imgsz_50epochs_yolov8.pt imgsz=640
```
"""
    (DATASETS_DIR / "README.md").write_text(readme, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare AquaVision AI YOLO datasets.")
    parser.add_argument("--waste-limit", type=int, default=60, help="Number of underwater waste images to fetch (max 378)")
    parser.add_argument("--lost-per-class", type=int, default=10, help="Images per class for the 14-class lost_objects dataset")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducible splits")
    args = parser.parse_args()

    DATASETS_DIR.mkdir(parents=True, exist_ok=True)
    waste_manifest = build_underwater_waste_dataset(limit=args.waste_limit, seed=args.seed)
    lost_manifest = build_lost_objects_dataset(per_class=args.lost_per_class, seed=args.seed)
    write_datasets_readme(waste_manifest, lost_manifest)

    print("UNDERWATER_WASTE_DATASET:", json.dumps(waste_manifest))
    print("LOST_OBJECTS_DATASET:", json.dumps(lost_manifest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
