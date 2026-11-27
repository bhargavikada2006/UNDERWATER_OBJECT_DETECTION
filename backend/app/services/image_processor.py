from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np

from app.services.model_adapter import RawDetection
from app.services.taxonomy import (
    CATEGORY_EQUIPMENT,
    CATEGORY_HUMAN_DIVER,
    CATEGORY_MARINE_LIFE,
    CATEGORY_NATURAL_ENV,
    CATEGORY_STRUCTURES,
    CATEGORY_VALUABLE,
    CATEGORY_WASTE,
)

# BGR colors matched to AquaVision dark underwater palette
CATEGORY_BGR_COLORS: Dict[str, Tuple[int, int, int]] = {
    CATEGORY_MARINE_LIFE: (255, 213, 0),    # Cyan #00D5FF in BGR
    CATEGORY_NATURAL_ENV: (184, 224, 0),    # Teal #00E0B8 in BGR
    CATEGORY_WASTE: (104, 92, 255),         # Coral Error #FF5C68 in BGR
    CATEGORY_VALUABLE: (45, 210, 255),      # Gold #FFD22D in BGR
    CATEGORY_HUMAN_DIVER: (250, 139, 167),  # Lavender #A78BFA in BGR
    CATEGORY_EQUIPMENT: (71, 181, 255),     # Amber #FFB547 in BGR
    "People & Equipment": (71, 181, 255),   # Backwards-compat alias
    CATEGORY_STRUCTURES: (240, 180, 90),    # Steel Blue in BGR
}
DEFAULT_BOX_COLOR = (127, 208, 53)


MIN_IMAGE_DIM = 16
MAX_IMAGE_PIXELS = 60_000_000


def load_image_bgr(image_path: Path) -> np.ndarray:
    """Read and validate an image from disk using OpenCV."""
    img = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if img is None or img.size == 0:
        raise ValueError(f"Unable to decode image file: {image_path.name}")
    h, w = img.shape[:2]
    if w < MIN_IMAGE_DIM or h < MIN_IMAGE_DIM:
        raise ValueError(f"Image resolution ({w}x{h}) is too small; minimum supported size is {MIN_IMAGE_DIM}x{MIN_IMAGE_DIM} px.")
    if w * h > MAX_IMAGE_PIXELS:
        raise ValueError(f"Image resolution ({w}x{h}) exceeds maximum supported pixel budget ({MAX_IMAGE_PIXELS:,} px).")
    return img


def compute_scene_metrics(image_bgr: np.ndarray) -> Dict[str, object]:
    """Compute real optical, color-cast, contrast, and sharpness metrics from pixel values."""
    height, width = image_bgr.shape[:2]
    b, g, r = cv2.split(image_bgr.astype(np.float32))
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)

    brightness_mean = float(np.mean(gray))
    contrast_rms = float(np.std(gray))
    sharpness_laplacian = float(cv2.Laplacian(gray, cv2.CV_32F).var())

    mean_b = float(np.mean(b))
    mean_g = float(np.mean(g))
    mean_r = float(np.mean(r))
    denom = max(mean_r, 1.0)
    blue_green_dominance = float(((mean_b + mean_g) / 2.0) / denom)
    red_channel_attenuation = float(max(0.0, 1.0 - (mean_r / max(mean_b, mean_g, 1.0))))

    if mean_b > mean_r * 1.25 and mean_b >= mean_g:
        water_color_cast = "Deep Blue Cast"
    elif mean_g > mean_r * 1.2 and mean_g > mean_b:
        water_color_cast = "Greenish / Coastal Cast"
    elif abs(mean_b - mean_r) < 18 and abs(mean_g - mean_r) < 18:
        water_color_cast = "Balanced / Neutral"
    else:
        water_color_cast = "Warm / Shallow Cast"

    # Normalized visibility score (0-100) from contrast + sharpness
    contrast_score = min(contrast_rms / 64.0, 1.0) * 55.0
    sharpness_score = min(sharpness_laplacian / 500.0, 1.0) * 45.0
    visibility_index = round(contrast_score + sharpness_score, 1)
    blur_score = round(100.0 / (1.0 + max(sharpness_laplacian, 0.0) / 80.0), 1)

    quality_warnings: List[str] = []
    if width < 320 or height < 240:
        quality_warnings.append(f"Low resolution ({width}×{height} px; < 320×240 px recommended floor)")
    if sharpness_laplacian < 45.0:
        quality_warnings.append(f"Excessive blur detected (Laplacian variance {sharpness_laplacian:.1f} < 45.0)")
    if brightness_mean < 55.0:
        quality_warnings.append(f"Low brightness (mean luminance {brightness_mean:.1f}/255 < 55)")
    elif brightness_mean > 215.0:
        quality_warnings.append(f"Overexposed image (mean luminance {brightness_mean:.1f}/255 > 215)")
    if contrast_rms < 28.0:
        quality_warnings.append(f"Poor contrast (RMS contrast {contrast_rms:.1f} < 28.0)")

    # Downsampled 16-bin RGB histograms for charts
    hist_r = cv2.calcHist([image_bgr], [2], None, [16], [0, 256]).flatten().astype(int).tolist()
    hist_g = cv2.calcHist([image_bgr], [1], None, [16], [0, 256]).flatten().astype(int).tolist()
    hist_b = cv2.calcHist([image_bgr], [0], None, [16], [0, 256]).flatten().astype(int).tolist()

    return {
        "width_px": int(width),
        "height_px": int(height),
        "brightness_mean": round(brightness_mean, 2),
        "contrast_rms": round(contrast_rms, 2),
        "sharpness_laplacian": round(sharpness_laplacian, 2),
        "blur_score": blur_score,
        "blue_green_dominance": round(blue_green_dominance, 3),
        "red_channel_attenuation": round(red_channel_attenuation, 3),
        "visibility_index": visibility_index,
        "water_color_cast": water_color_cast,
        "color_stats": {
            "mean_r": round(mean_r, 1),
            "mean_g": round(mean_g, 1),
            "mean_b": round(mean_b, 1),
        },
        "quality_warnings": quality_warnings,
        "histogram_rgb": {
            "r": hist_r,
            "g": hist_g,
            "b": hist_b,
        },
    }


def _apply_haze_reduction(image_bgr: np.ndarray, strength: float) -> np.ndarray:
    """Estimate underwater veil via dark-channel prior approximation and recover scene radiance."""
    if strength <= 0:
        return image_bgr
    img_f = image_bgr.astype(np.float32) / 255.0
    dark = np.min(img_f, axis=2)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15))
    dark_eroded = cv2.erode(dark, kernel)
    # Estimate atmospheric veil from brightest 0.1% dark-channel pixels
    flat = dark_eroded.reshape(-1)
    top_k = max(1, int(flat.size * 0.001))
    top_idx = np.argpartition(flat, -top_k)[-top_k:]
    airlight = np.mean(img_f.reshape(-1, 3)[top_idx], axis=0)
    airlight = np.clip(airlight, 0.25, 0.98)

    normed = img_f / airlight
    min_normed = np.min(normed, axis=2)
    min_normed = cv2.erode(min_normed, kernel)
    omega = min(0.85, 0.75 * strength)
    transmission = np.clip(1.0 - omega * min_normed, 0.25, 1.0)
    recovered = (img_f - airlight) / transmission[:, :, None] + airlight
    return np.clip(recovered * 255.0, 0, 255).astype(np.uint8)


def enhance_underwater_image(
    image_bgr: np.ndarray,
    white_balance: bool = True,
    red_compensation: float = 0.35,
    clahe_clip: float = 2.2,
    sharpen_amount: float = 0.25,
    brightness: float = 0.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    gamma: float = 1.0,
    denoise_strength: float = 0.0,
    haze_removal: float = 0.0,
    intensity: float = 1.0,
) -> Tuple[np.ndarray, List[str]]:
    """Apply real OpenCV underwater restoration operations with configurable intensity and controls."""
    original_u8 = image_bgr.copy()
    img = image_bgr.astype(np.float32)
    operations: List[str] = []

    # 1. Optional edge-preserving denoising before enhancement
    if denoise_strength > 0:
        d_val = max(3, int(round(3 + denoise_strength * 6)))
        sigma_color = 20.0 + denoise_strength * 55.0
        sigma_space = 15.0 + denoise_strength * 35.0
        img = cv2.bilateralFilter(img.astype(np.uint8), d=d_val, sigmaColor=sigma_color, sigmaSpace=sigma_space).astype(np.float32)
        operations.append(f"Bilateral denoising ({denoise_strength:.2f})")

    # 2. Optional underwater haze / backscatter reduction
    if haze_removal > 0:
        img = _apply_haze_reduction(img.astype(np.uint8), haze_removal).astype(np.float32)
        operations.append(f"Dark-channel haze recovery ({haze_removal:.2f})")

    # 3. Red-channel compensation (long-wavelength attenuation recovery)
    if red_compensation > 0:
        b, g, r = cv2.split(img)
        mean_r = float(np.mean(r)) / 255.0
        mean_g = float(np.mean(g)) / 255.0
        gain = max(0.0, mean_g - mean_r) * red_compensation
        r_comp = r + gain * (g - r)
        img = cv2.merge([b, g, np.clip(r_comp, 0, 255)])
        operations.append(f"Red-channel compensation ({red_compensation:.2f})")

    # 4. Gray-world white balance
    if white_balance:
        means = np.mean(img, axis=(0, 1))
        gray_avg = float(np.mean(means))
        scale = gray_avg / np.maximum(means, 1.0)
        scale = np.clip(scale, 0.7, 1.45)
        img = np.clip(img * scale, 0, 255)
        operations.append("Gray-world white balance")

    # 5. Brightness & linear contrast adjustment
    if abs(brightness) > 0.5 or abs(contrast - 1.0) > 0.01:
        img = (img - 128.0) * float(contrast) + 128.0 + float(brightness)
        img = np.clip(img, 0, 255)
        if abs(brightness) > 0.5:
            operations.append(f"Brightness ({brightness:+.0f})")
        if abs(contrast - 1.0) > 0.01:
            operations.append(f"Contrast ({contrast:.2f}×)")

    out_uint8 = img.astype(np.uint8)

    # 6. Gamma correction via LUT
    if abs(gamma - 1.0) > 0.02:
        inv_gamma = 1.0 / max(0.2, float(gamma))
        lut = np.array([((i / 255.0) ** inv_gamma) * 255.0 for i in range(256)], dtype=np.uint8)
        out_uint8 = cv2.LUT(out_uint8, lut)
        operations.append(f"Gamma correction ({gamma:.2f})")

    # 7. CLAHE on L channel in LAB color space
    if clahe_clip > 0:
        lab = cv2.cvtColor(out_uint8, cv2.COLOR_BGR2LAB)
        l_chan, a_chan, b_chan = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=float(clahe_clip), tileGridSize=(8, 8))
        l_enhanced = clahe.apply(l_chan)
        out_uint8 = cv2.cvtColor(cv2.merge([l_enhanced, a_chan, b_chan]), cv2.COLOR_LAB2BGR)
        operations.append(f"LAB CLAHE contrast (clip={clahe_clip:.1f})")

    # 8. Saturation scaling in HSV
    if abs(saturation - 1.0) > 0.02:
        hsv = cv2.cvtColor(out_uint8, cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * float(saturation), 0, 255)
        out_uint8 = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
        operations.append(f"Saturation ({saturation:.2f}×)")

    # 9. Unsharp masking for detail recovery
    if sharpen_amount > 0:
        blurred = cv2.GaussianBlur(out_uint8, (0, 0), sigmaX=1.2)
        out_uint8 = cv2.addWeighted(out_uint8, 1.0 + sharpen_amount, blurred, -sharpen_amount, 0)
        operations.append(f"Unsharp sharpening ({sharpen_amount:.2f})")

    # 10. Overall intensity blend with untouched original
    clamped_intensity = max(0.0, min(1.0, float(intensity)))
    if clamped_intensity < 0.999:
        out_uint8 = cv2.addWeighted(out_uint8, clamped_intensity, original_u8, 1.0 - clamped_intensity, 0)
        operations.append(f"Blend intensity ({clamped_intensity * 100:.0f}%)")

    if not operations:
        operations.append("Identity pass (no adjustments enabled)")

    return out_uint8, operations


def draw_detections_on_image(
    image_bgr: np.ndarray,
    detections: List[RawDetection],
    track_ids: List[int | None] | None = None,
) -> np.ndarray:
    """Render clean, readable bounding boxes and labels onto a copy of image_bgr."""
    canvas = image_bgr.copy()
    h, w = canvas.shape[:2]
    thickness = max(2, int(round(min(w, h) / 360)))
    font_scale = max(0.45, min(0.85, min(w, h) / 1000.0))

    for idx, det in enumerate(detections):
        color = CATEGORY_BGR_COLORS.get(det.category, DEFAULT_BOX_COLOR)
        x1 = max(0, min(w - 1, int(round(det.x1))))
        y1 = max(0, min(h - 1, int(round(det.y1))))
        x2 = max(0, min(w - 1, int(round(det.x2))))
        y2 = max(0, min(h - 1, int(round(det.y2))))

        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, thickness)

        track_prefix = ""
        if track_ids and idx < len(track_ids) and track_ids[idx] is not None:
            track_prefix = f"#{track_ids[idx]} "
        label = f"{track_prefix}{det.class_name} {det.confidence * 100:.1f}%"

        (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)
        label_y1 = max(0, y1 - th - baseline - 8)
        label_y2 = max(th + baseline + 8, y1)
        label_x2 = min(w, x1 + tw + 10)

        cv2.rectangle(canvas, (x1, label_y1), (label_x2, label_y2), color, -1)
        cv2.putText(
            canvas,
            label,
            (x1 + 5, label_y2 - baseline - 3),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            (10, 18, 28),
            max(1, thickness - 1),
            cv2.LINE_AA,
        )
    return canvas


def clamp_detection_to_frame(det: RawDetection, frame_width: int, frame_height: int) -> RawDetection:
    """Ensure bounding box coordinates lie strictly within [0, frame_width] x [0, frame_height]."""
    x1 = round(max(0.0, min(float(frame_width), det.x1)), 2)
    y1 = round(max(0.0, min(float(frame_height), det.y1)), 2)
    x2 = round(max(x1, min(float(frame_width), det.x2)), 2)
    y2 = round(max(y1, min(float(frame_height), det.y2)), 2)
    return RawDetection(
        class_id=det.class_id,
        class_name=det.class_name,
        category=det.category,
        confidence=det.confidence,
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
    )


def compute_relative_position(center_x: float, center_y: float, frame_width: int, frame_height: int) -> str:
    """Compute human-readable 3x3 relative frame position from center coordinates."""
    w = max(frame_width, 1)
    h = max(frame_height, 1)
    col = min(2, max(0, int((center_x / w) * 3)))
    row = min(2, max(0, int((center_y / h) * 3)))
    rows = ["Upper", "Mid", "Lower"]
    cols = ["Left", "Center", "Right"]
    return f"{rows[row]}-{cols[col]}"


def compute_pixel_measurements(det: RawDetection, frame_width: int, frame_height: int) -> Dict[str, object]:
    """Compute exact pixel-domain geometry without fabricating physical units."""
    clamped = clamp_detection_to_frame(det, frame_width, frame_height)
    pw = max(0.0, clamped.x2 - clamped.x1)
    ph = max(0.0, clamped.y2 - clamped.y1)
    area = pw * ph
    frame_area = max(float(frame_width * frame_height), 1.0)
    coverage_pct = (area / frame_area) * 100.0
    cx = clamped.x1 + pw / 2.0
    cy = clamped.y1 + ph / 2.0
    aspect = pw / max(ph, 1.0)
    return {
        "pixel_width": round(pw, 2),
        "pixel_height": round(ph, 2),
        "pixel_area": round(area, 2),
        "frame_coverage_pct": round(coverage_pct, 3),
        "center_x": round(cx, 2),
        "center_y": round(cy, 2),
        "aspect_ratio": round(aspect, 3),
        "relative_position": compute_relative_position(cx, cy, frame_width, frame_height),
    }
