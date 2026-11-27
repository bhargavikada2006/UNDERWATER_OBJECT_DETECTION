from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

from app.core.config import PROJECT_ROOT, WEIGHTS_DIR
from app.services.taxonomy import CATEGORY_NATURAL_ENV, CATEGORY_VALUABLE, CATEGORY_WASTE

logger = logging.getLogger("aquavision.refiner")

# Candidate labels evaluated by zero-shot CLIP on generic YOLO "trash" proposals.
# Valuable personal objects are separated strictly from plastic/waste debris and natural seabed.
CLIP_REFINEMENT_CANDIDATES: List[Tuple[str, str, str]] = [
    # Valuable / recoverable lost items
    ("ring", CATEGORY_VALUABLE, "an underwater photograph of a gold or silver finger ring or wedding band"),
    ("gold chain", CATEGORY_VALUABLE, "an underwater photograph of a gold chain necklace"),
    ("silver chain", CATEGORY_VALUABLE, "an underwater photograph of a silver chain necklace"),
    ("necklace", CATEGORY_VALUABLE, "an underwater photograph of a necklace with a pendant"),
    ("pendant", CATEGORY_VALUABLE, "an underwater photograph of a locket or jewelry pendant"),
    ("bracelet", CATEGORY_VALUABLE, "an underwater photograph of a wrist bracelet or bangle"),
    ("watch", CATEGORY_VALUABLE, "an underwater photograph of a wristwatch or smartwatch"),
    ("earrings", CATEGORY_VALUABLE, "an underwater photograph of jewelry earrings"),
    ("coin", CATEGORY_VALUABLE, "an underwater photograph of a flat round stamped metal coin"),
    ("key", CATEGORY_VALUABLE, "an underwater photograph of a metal house or car key"),
    ("smartphone", CATEGORY_VALUABLE, "an underwater photograph of a rectangular smartphone screen"),
    ("wallet", CATEGORY_VALUABLE, "an underwater photograph of a folded leather wallet"),
    ("sunglasses", CATEGORY_VALUABLE, "an underwater photograph of sunglasses or eyeglasses"),
    ("camera", CATEGORY_VALUABLE, "an underwater photograph of a waterproof action camera"),
    # Actual plastic & waste / debris items
    ("plastic bottle", CATEGORY_WASTE, "an underwater photograph of a discarded plastic water bottle"),
    ("plastic bag", CATEGORY_WASTE, "an underwater photograph of a floating plastic bag or wrapper"),
    ("beverage can", CATEGORY_WASTE, "an underwater photograph of a crushed metal beverage can"),
    ("fishing net", CATEGORY_WASTE, "an underwater photograph of an abandoned fishing net or tangled rope"),
    ("plastic container", CATEGORY_WASTE, "an underwater photograph of a discarded plastic container or cup"),
    ("trash", CATEGORY_WASTE, "an underwater photograph of broken plastic waste or garbage debris"),
    # Natural seabed / water glare background false-positives
    ("sand", CATEGORY_NATURAL_ENV, "natural sandy sea floor, underwater pebbles, and sunlight bokeh"),
]

VALUABLE_REFINED_CLASSES: List[str] = [
    lbl for lbl, cat, _ in CLIP_REFINEMENT_CANDIDATES if cat == CATEGORY_VALUABLE
]
WASTE_REFINED_CLASSES: List[str] = [
    lbl for lbl, cat, _ in CLIP_REFINEMENT_CANDIDATES if cat == CATEGORY_WASTE
]


class ClipSemanticObjectRefiner:
    """
    Lazy-loaded zero-shot CLIP ViT-B/32 classifier that turns coarse MBARI 'trash' boxes
    into real object names (e.g. ring, gold chain, watch, coin, plastic bottle, fishing net).
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._loaded = False
        self._failed = False
        self._model = None
        self._preprocess = None
        self._tokenizer = None
        self._text_features = None
        self._dataset_prototypes: Dict[str, object] = {}
        self._query_cache: Dict[str, object] = {}

    def _load_dataset_prototypes(self, model, preprocess) -> Dict[str, object]:
        """Load cached dataset visual prototypes or encode samples from <repo>/datasets/."""
        import torch

        cache_path = WEIGHTS_DIR / "dataset_clip_prototypes.pt"
        if cache_path.exists():
            try:
                payload = torch.load(str(cache_path), map_location="cpu", weights_only=False)
                protos = payload.get("prototypes", {}) if isinstance(payload, dict) else {}
                if protos:
                    logger.info("Loaded %d dataset visual prototypes from %s", len(protos), cache_path.name)
                    return {str(k).lower(): v for k, v in protos.items()}
            except Exception as exc:
                logger.warning("Could not read dataset prototype cache (%s): %s", cache_path.name, exc)

        datasets_dir = PROJECT_ROOT / "datasets"
        sources: List[Tuple[Path, Dict[int, str], int]] = [
            (
                datasets_dir / "lost_objects",
                {
                    0: "gold chain", 1: "silver chain", 2: "ring", 3: "bracelet",
                    4: "necklace", 5: "watch", 6: "earrings", 7: "key",
                    8: "smartphone", 9: "wallet", 10: "sunglasses", 11: "camera",
                    12: "metal object", 13: "coin",
                },
                4,
            ),
            (datasets_dir / "underwater_waste", {0: "plastic bottle"}, 6),
        ]

        crops_by_label: Dict[str, List[Image.Image]] = {}
        for root, cls_map, max_samples in sources:
            img_dir = root / "images" / "train"
            lbl_dir = root / "labels" / "train"
            if not img_dir.exists() or not lbl_dir.exists():
                continue
            for lbl_path in sorted(lbl_dir.glob("*.txt")):
                img_path = next((img_dir / f"{lbl_path.stem}{ext}" for ext in (".jpg", ".jpeg", ".png") if (img_dir / f"{lbl_path.stem}{ext}").exists()), None)
                if img_path is None:
                    continue
                bgr = cv2.imread(str(img_path))
                if bgr is None:
                    continue
                h, w = bgr.shape[:2]
                for ln in lbl_path.read_text(encoding="utf-8").splitlines():
                    parts = ln.strip().split()
                    if len(parts) != 5:
                        continue
                    label = cls_map.get(int(float(parts[0])))
                    if not label:
                        continue
                    bucket = crops_by_label.setdefault(label, [])
                    if len(bucket) >= max_samples:
                        continue
                    cx, cy, bw, bh = [float(v) for v in parts[1:]]
                    x1, y1 = max(0, int((cx - bw / 2.0) * w)), max(0, int((cy - bh / 2.0) * h))
                    x2, y2 = min(w, int((cx + bw / 2.0) * w)), min(h, int((cy + bh / 2.0) * h))
                    if x2 - x1 >= 12 and y2 - y1 >= 12:
                        bucket.append(Image.fromarray(cv2.cvtColor(bgr[y1:y2, x1:x2], cv2.COLOR_BGR2RGB)))

        protos_out: Dict[str, object] = {}
        with torch.no_grad():
            for label, imgs in crops_by_label.items():
                if not imgs:
                    continue
                feats = model.encode_image(torch.stack([preprocess(im) for im in imgs]))
                feats = feats / feats.norm(dim=-1, keepdim=True)
                mean_f = feats.mean(dim=0)
                protos_out[label] = (mean_f / mean_f.norm()).cpu()

        if protos_out:
            try:
                WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
                torch.save({"prototypes": protos_out, "counts": {k: len(v) for k, v in crops_by_label.items()}}, cache_path)
            except Exception:
                pass
            logger.info("Built %d dataset CLIP visual prototypes from %s", len(protos_out), datasets_dir)
        return protos_out

    def ensure_loaded(self) -> bool:
        with self._lock:
            if self._loaded:
                return True
            if self._failed:
                return False
            try:
                import open_clip
                import torch

                model, _, preprocess = open_clip.create_model_and_transforms("ViT-B-32", pretrained="openai")
                tokenizer = open_clip.get_tokenizer("ViT-B-32")
                model.eval()
                prompts = [prompt for _, _, prompt in CLIP_REFINEMENT_CANDIDATES]
                tokens = tokenizer(prompts)
                with torch.no_grad():
                    tf = model.encode_text(tokens)
                    tf = tf / tf.norm(dim=-1, keepdim=True)

                protos = self._load_dataset_prototypes(model, preprocess)
                self._model = model
                self._preprocess = preprocess
                self._tokenizer = tokenizer
                self._text_features = tf
                self._dataset_prototypes = protos
                self._loaded = True
                logger.info("Loaded OpenCLIP ViT-B-32 semantic object refiner (dataset prototypes=%d).", len(protos))
                return True
            except Exception as exc:
                logger.warning("OpenCLIP semantic refiner unavailable (%s); keeping raw YOLO labels.", exc)
                self._failed = True
                return False

    def is_available(self) -> bool:
        return self.ensure_loaded()

    @staticmethod
    def _crop_with_padding(
        image_bgr: np.ndarray,
        box: Tuple[float, float, float, float],
        pad_frac: float = 0.12,
    ) -> Optional[Image.Image]:
        h, w = image_bgr.shape[:2]
        x1, y1, x2, y2 = box
        bw = max(1.0, x2 - x1)
        bh = max(1.0, y2 - y1)
        px1 = max(0, int(x1 - bw * pad_frac))
        py1 = max(0, int(y1 - bh * pad_frac))
        px2 = min(w, int(x2 + bw * pad_frac))
        py2 = min(h, int(y2 + bh * pad_frac))
        if px2 - px1 < 14 or py2 - py1 < 14:
            return None
        crop_rgb = cv2.cvtColor(image_bgr[py1:py2, px1:px2], cv2.COLOR_BGR2RGB)
        return Image.fromarray(crop_rgb)

    def refine_trash_boxes(
        self,
        image_bgr: np.ndarray,
        boxes: List[Tuple[float, float, float, float]],
    ) -> List[Optional[Tuple[str, str, float]]]:
        """
        Classify each coarse 'trash' crop using super-group CLIP probabilities (valuable vs waste vs seabed),
        so valuable items like rings/chains/coins receive real object names and sandy glare is not labeled 'trash'.
        """
        if not boxes or image_bgr.shape[0] <= 64 or image_bgr.shape[1] <= 64:
            return [None] * len(boxes)
        if not self.ensure_loaded():
            return [None] * len(boxes)

        import torch

        crops: List[Optional[Image.Image]] = [self._crop_with_padding(image_bgr, b) for b in boxes]
        valid_indices = [i for i, c in enumerate(crops) if c is not None]
        if not valid_indices:
            return [None] * len(boxes)

        out: List[Optional[Tuple[str, str, float]]] = [None] * len(boxes)
        with self._lock:
            tensors = torch.stack([self._preprocess(crops[i]) for i in valid_indices])
            with torch.no_grad():
                imf = self._model.encode_image(tensors)
                imf = imf / imf.norm(dim=-1, keepdim=True)
                logits = 100.0 * imf @ self._text_features.T
                probs_batch = logits.softmax(dim=-1).cpu().tolist()

        for row_idx, orig_idx in enumerate(valid_indices):
            probs = probs_batch[row_idx]
            valuable_items: List[Tuple[str, float]] = []
            waste_items: List[Tuple[str, float]] = []
            natural_items: List[Tuple[str, float]] = []
            for k, p in enumerate(probs):
                lbl, cat, _ = CLIP_REFINEMENT_CANDIDATES[k]
                fp = float(p)
                if cat == CATEGORY_VALUABLE:
                    valuable_items.append((lbl, fp))
                elif cat == CATEGORY_WASTE:
                    waste_items.append((lbl, fp))
                else:
                    natural_items.append((lbl, fp))

            valuable_sum = sum(p for _, p in valuable_items)
            waste_sum = sum(p for _, p in waste_items)
            natural_sum = sum(p for _, p in natural_items)

            top_val_lbl, top_val_p = max(valuable_items, key=lambda x: x[1])
            top_waste_lbl, top_waste_p = max(waste_items, key=lambda x: x[1])
            top_nat_lbl, top_nat_p = max(natural_items, key=lambda x: x[1])

            if top_nat_p >= max(top_val_p, top_waste_p) * 1.25 and waste_sum < 0.35 and top_val_p < 0.25:
                out[orig_idx] = (top_nat_lbl, CATEGORY_NATURAL_ENV, round(top_nat_p, 4))
            elif (
                (valuable_sum >= 0.56 and top_val_p >= 0.22 and valuable_sum > waste_sum + 0.22)
                or (top_val_p >= 0.34 and top_val_p > top_waste_p + 0.12)
            ):
                out[orig_idx] = (top_val_lbl, CATEGORY_VALUABLE, round(valuable_sum, 4))
            elif waste_sum >= 0.35:
                if top_waste_lbl != "trash" and (top_waste_p / max(waste_sum, 1e-6)) >= 0.28:
                    out[orig_idx] = (top_waste_lbl, CATEGORY_WASTE, round(top_waste_p, 4))

        return out

    def score_boxes_for_custom_target(
        self,
        image_bgr: np.ndarray,
        boxes: List[Tuple[float, float, float, float]],
        target_query: str,
    ) -> List[float]:
        """Score candidate boxes directly against an open-vocabulary custom target prompt."""
        if not boxes or not target_query.strip() or not self.ensure_loaded():
            return [0.0] * len(boxes)

        import torch

        q = target_query.strip().lower()
        prompts = [
            f"an underwater photograph of {q}",
            "an underwater photograph of plastic trash debris",
            "an underwater photograph of ocean water, sand, and coral",
            "an underwater photograph of marine life or fish",
        ]
        crops = [self._crop_with_padding(image_bgr, b) for b in boxes]
        valid_indices = [i for i, c in enumerate(crops) if c is not None]
        if not valid_indices:
            return [0.0] * len(boxes)

        with self._lock:
            tf = self._query_cache.get(q)
            if tf is None:
                tokens = self._tokenizer(prompts)
                with torch.no_grad():
                    tf = self._model.encode_text(tokens)
                    tf = tf / tf.norm(dim=-1, keepdim=True)
                    proto = self._dataset_prototypes.get(q)
                    if proto is None:
                        for pk, pv in self._dataset_prototypes.items():
                            if pk in q or q in pk:
                                proto = pv
                                break
                    if proto is not None:
                        fused = 0.60 * tf[0] + 0.40 * proto.to(tf.device, dtype=tf.dtype)
                        tf[0] = fused / fused.norm()
                self._query_cache[q] = tf

            tensors = torch.stack([self._preprocess(crops[i]) for i in valid_indices])
            with torch.no_grad():
                imf = self._model.encode_image(tensors)
                imf = imf / imf.norm(dim=-1, keepdim=True)
                probs = (100.0 * imf @ tf.T).softmax(dim=-1).cpu().tolist()

        scores = [0.0] * len(boxes)
        for row_idx, orig_idx in enumerate(valid_indices):
            scores[orig_idx] = round(float(probs[row_idx][0]), 4)
        return scores


clip_object_refiner = ClipSemanticObjectRefiner()
