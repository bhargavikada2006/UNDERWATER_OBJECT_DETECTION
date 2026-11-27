from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional

import cv2
import numpy as np

from app.core.security import resolve_storage_path
from app.db.models import DetectionItem, DetectionRecord
from app.schemas.detection import (
    BoundingBox,
    ConfidenceOverview,
    DetectionItemOut,
    PixelMeasurements,
    SceneObjectDetail,
    SceneUnderstandingOut,
    SpatialAnalysisResponse,
    SpatialDetectionPoint,
    SpatialSummaryOut,
    SpatialZoneCell,
    UncertaintySeparation,
    VideoTrackOut,
)
from app.services.image_processor import compute_relative_position
from app.services.taxonomy import CATEGORY_MARINE_LIFE, is_waste_category

ZONE_LABELS_3X3 = [
    ["Top-left", "Top-center", "Top-right"],
    ["Middle-left", "Center", "Middle-right"],
    ["Bottom-left", "Bottom-center", "Bottom-right"],
]
ZONE_LABELS = ZONE_LABELS_3X3
DEPTH_ZONE_NAMES = ["Upper Water Column", "Mid-Frame Zone", "Benthic / Lower Frame"]


def get_zone_label(row: int, col: int, grid_size: int = 3) -> str:
    if grid_size == 3 and 0 <= row < 3 and 0 <= col < 3:
        return ZONE_LABELS_3X3[row][col]
    return f"R{row + 1}-C{col + 1}"


def assign_region(center_x: float, center_y: float, width: int, height: int, grid_size: int = 3) -> tuple[int, int, str]:
    w = max(width, 1)
    h = max(height, 1)
    col = min(grid_size - 1, max(0, int((center_x / w) * grid_size)))
    row = min(grid_size - 1, max(0, int((center_y / h) * grid_size)))
    return row, col, get_zone_label(row, col, grid_size)


def _format_list(items: List[str]) -> str:
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return f"{', '.join(items[:-1])}, and {items[-1]}"


def build_scene_understanding(record: DetectionRecord) -> SceneUnderstandingOut:
    """Build a strictly evidence-backed scene description from real detections, tracks, and optical metrics."""
    w = max(int(record.width_px or 1), 1)
    h = max(int(record.height_px or 1), 1)
    items = record.items or []
    tracks = record.tracks or []
    scene_metrics = record.scene_metrics or {}

    class_groups: Dict[str, List[DetectionItem]] = defaultdict(list)
    categories_summary: Dict[str, int] = defaultdict(int)
    confs: List[float] = []
    zone_totals: Dict[str, int] = defaultdict(int)
    row_totals = {name: 0 for name in DEPTH_ZONE_NAMES}

    for item in items:
        class_groups[item.class_name].append(item)
        categories_summary[item.category] += 1
        confs.append(float(item.confidence))
        pos = compute_relative_position(float(item.center_x or 0.0), float(item.center_y or 0.0), w, h)
        zone_totals[pos] += 1
        row_idx = min(2, max(0, int((float(item.center_y or 0.0) / h) * 3)))
        row_totals[DEPTH_ZONE_NAMES[row_idx]] += 1

    tracks_by_class: Dict[str, List] = defaultdict(list)
    for trk in tracks:
        tracks_by_class[trk.class_name].append(trk)

    object_details: List[SceneObjectDetail] = []
    description_clauses: List[str] = []

    for cls_name, grp in sorted(class_groups.items(), key=lambda kv: len(kv[1]), reverse=True):
        grp_confs = [float(i.confidence) for i in grp]
        pos_dist: Dict[str, int] = defaultdict(int)
        areas: List[float] = []
        covs: List[float] = []
        for i in grp:
            pos = compute_relative_position(float(i.center_x or 0.0), float(i.center_y or 0.0), w, h)
            pos_dist[pos] += 1
            areas.append(float(i.pixel_area or 0.0))
            covs.append(float(i.frame_coverage_pct or 0.0))

        dominant_pos = max(pos_dist.items(), key=lambda kv: kv[1])[0]
        cls_tracks = tracks_by_class.get(cls_name, [])
        intervals = [f"{t.first_seen_sec:.2f}s–{t.last_seen_sec:.2f}s" for t in cls_tracks[:8]]
        directions = sorted({t.movement_direction for t in cls_tracks if t.movement_direction})

        object_details.append(
            SceneObjectDetail(
                class_name=cls_name,
                category=grp[0].category,
                count=len(grp),
                min_confidence=round(min(grp_confs), 4),
                avg_confidence=round(sum(grp_confs) / len(grp_confs), 4),
                max_confidence=round(max(grp_confs), 4),
                position_distribution=dict(pos_dist),
                dominant_position=dominant_pos,
                avg_area_px2=round(sum(areas) / len(areas), 2),
                avg_coverage_pct=round(sum(covs) / len(covs), 3),
                estimated_tracks=len(cls_tracks) if record.media_type == "video" else None,
                time_intervals=intervals,
                movement_directions=directions,
            )
        )

        if record.media_type == "video" and cls_tracks:
            description_clauses.append(
                f"{len(grp)} {cls_name} detection(s) (~{len(cls_tracks)} estimated track(s)) centered primarily near {dominant_pos}"
            )
        else:
            description_clauses.append(f"{len(grp)} {cls_name} near the {dominant_pos} region")

    # Overall description strictly grounded in detected objects & optical evidence
    if not items:
        overall = (
            f"Analysis of {record.media_filename} detected no supported underwater objects above the "
            f"{record.confidence_threshold * 100:.0f}% confidence threshold."
        )
    else:
        noun = "instance" if len(items) == 1 else "instances"
        verb = "was" if len(items) == 1 else "were"
        cls_noun = "class" if len(object_details) == 1 else "classes"
        overall = (
            f"Analysis detected {_format_list(description_clauses)}. "
            f"A total of {len(items)} detection {noun} {verb} recorded across {len(object_details)} supported {cls_noun}."
        )

    if scene_metrics:
        cast = scene_metrics.get("water_color_cast")
        vis = scene_metrics.get("visibility_index")
        if cast and vis is not None:
            overall += f" Optical image metrics indicate a {cast} with a pixel visibility index of {vis}."

    # Spatial observations
    spatial_observations: List[str] = []
    if items:
        top_zone, top_zone_cnt = max(zone_totals.items(), key=lambda kv: kv[1])
        spatial_observations.append(
            f"Highest object density occurs in the {top_zone} region ({top_zone_cnt} of {len(items)} detection(s))."
        )
        top_band, top_band_cnt = max(row_totals.items(), key=lambda kv: kv[1])
        pct_band = round((top_band_cnt / len(items)) * 100.0, 1)
        spatial_observations.append(
            f"{pct_band}% of detections appear in the {top_band} of the frame."
        )
        max_cov = max(float(i.frame_coverage_pct or 0.0) for i in items)
        spatial_observations.append(
            f"Largest individual bounding box covers {max_cov:.2f}% of total frame area ({w}×{h} px)."
        )
    else:
        spatial_observations.append("No bounding boxes were produced, so spatial occupancy is empty.")

    # Confidence overview
    if confs:
        mean_c = round(sum(confs) / len(confs), 4)
        min_c = round(min(confs), 4)
        max_c = round(max(confs), 4)
        high_c = sum(1 for c in confs if c >= 0.70)
        med_c = sum(1 for c in confs if 0.40 <= c < 0.70)
        low_c = sum(1 for c in confs if c < 0.40)
        if mean_c >= 0.70 and low_c == 0:
            uncertainty_assessment = "Low uncertainty: all recorded detections exceed 70% model confidence."
        elif mean_c >= 0.50:
            uncertainty_assessment = (
                f"Moderate uncertainty: mean confidence is {mean_c * 100:.1f}% with {low_c} low-confidence (<40%) detection(s)."
            )
        else:
            uncertainty_assessment = (
                f"High uncertainty: mean confidence is {mean_c * 100:.1f}%; visual verification is recommended."
            )
    else:
        mean_c = min_c = max_c = 0.0
        high_c = med_c = low_c = 0
        uncertainty_assessment = "No detections exceeded the confidence threshold; absence of detections does not guarantee absence of objects outside the model's supported classes."

    confidence_overview = ConfidenceOverview(
        mean_confidence=mean_c,
        min_confidence=min_c,
        max_confidence=max_c,
        high_conf_count=high_c,
        medium_conf_count=med_c,
        low_conf_count=low_c,
        uncertainty_assessment=uncertainty_assessment,
    )

    # Environmental observations (strictly optical, no unsupported geographic/depth claims)
    environmental_observations: List[str] = []
    if scene_metrics:
        environmental_observations.append(
            f"Color balance indicates {scene_metrics.get('water_color_cast', 'unknown cast')} "
            f"(red-channel attenuation: {float(scene_metrics.get('red_channel_attenuation', 0.0)) * 100:.1f}%)."
        )
        environmental_observations.append(
            f"Measured brightness mean is {scene_metrics.get('brightness_mean', 0)}/255 with RMS contrast {scene_metrics.get('contrast_rms', 0)}."
        )
        environmental_observations.append(
            f"Estimated Laplacian sharpness variance is {scene_metrics.get('sharpness_laplacian', 0)} "
            f"(visibility index: {scene_metrics.get('visibility_index', 0)}/100)."
        )
    else:
        environmental_observations.append(
            "Optical color-cast statistics are computed per-image; for videos, frame detections and motion tracks are summarized below."
        )

    # Video observations
    video_observations: List[str] = []
    if record.media_type == "video":
        video_observations.append(
            f"Processed {record.video_sampled_frames or 0} sampled frames out of {record.video_total_frames or 0} total frames "
            f"(stride={record.video_frame_stride or 1}, {record.video_fps or 24} FPS)."
        )
        video_observations.append(
            f"Recorded {len(items)} frame-level detection(s) consolidated into {len(tracks)} estimated track(s)."
        )
        for trk in tracks[:10]:
            video_observations.append(
                f"Track #{trk.track_id} ({trk.class_name}): {trk.first_seen_sec:.2f}s–{trk.last_seen_sec:.2f}s "
                f"({trk.frame_appearances} frames, {trk.movement_direction})."
            )

    uncertainty = UncertaintySeparation(
        model_detections=f"Bounding boxes and class labels come strictly from {record.model_name} ({record.model_version}) at conf ≥ {record.confidence_threshold:.2f}.",
        visual_observations="Color cast, brightness, contrast, and sharpness values are measured directly from image pixel channels via OpenCV.",
        estimates=(
            "Relative 3×3 frame zones are image-space groupings; "
            + ("video track IDs and movement directions are motion-based estimates across sampled frames." if record.media_type == "video" else "no temporal tracking applies to single images.")
        ),
        unsupported_interpretations=[
            "Geographic ocean location or GPS coordinates",
            "Water depth (meters) or water temperature",
            "Chemical pollution or water toxicity",
            "Exact taxonomic species beyond the model's trained class labels",
            "Metric object dimensions (cm/m) without camera calibration",
        ],
    )

    return SceneUnderstandingOut(
        overall_description=overall,
        object_details=object_details,
        categories_summary=dict(categories_summary),
        spatial_observations=spatial_observations,
        confidence_overview=confidence_overview,
        environmental_observations=environmental_observations,
        video_observations=video_observations,
        uncertainty=uncertainty,
    )


def build_scene_summary(class_counts: Dict[str, int], total_detections: int) -> str:
    """Generate an honest, dynamic short summary strictly from actual detected classes."""
    if total_detections <= 0 or not class_counts:
        return "Analysis completed. No supported underwater objects exceeded the configured confidence threshold."

    ordered = sorted(class_counts.items(), key=lambda kv: kv[1], reverse=True)
    parts = [f"{cnt} {cls}" for cls, cnt in ordered]
    listed = _format_list(parts)
    noun = "instance" if total_detections == 1 else "instances"
    cls_noun = "class" if len(ordered) == 1 else "classes"
    return (
        f"Analysis completed. The model detected {listed}. "
        f"A total of {total_detections} detection {noun} were recorded across {len(ordered)} supported {cls_noun}."
    )


def item_to_schema(item: DetectionItem, frame_width: int = 1, frame_height: int = 1) -> DetectionItemOut:
    pw = float(item.pixel_width or 0.0)
    ph = float(item.pixel_height or 0.0)
    cx = float(item.center_x or 0.0)
    cy = float(item.center_y or 0.0)
    return DetectionItemOut(
        id=item.id,
        frame_index=item.frame_index,
        timestamp_sec=item.timestamp_sec,
        track_id=item.track_id,
        class_id=item.class_id,
        class_name=item.class_name,
        category=item.category,
        confidence=item.confidence,
        bbox=BoundingBox(x1=item.x1, y1=item.y1, x2=item.x2, y2=item.y2),
        measurements=PixelMeasurements(
            width_px=pw,
            height_px=ph,
            area_px2=float(item.pixel_area or 0.0),
            frame_coverage_pct=float(item.frame_coverage_pct or 0.0),
            center_x_px=cx,
            center_y_px=cy,
            aspect_ratio=round(pw / max(ph, 1.0), 3),
            relative_position=compute_relative_position(cx, cy, frame_width, frame_height),
        ),
    )


def filter_record_items(
    items: List[DetectionItem],
    class_name: Optional[str] = None,
    category: Optional[str] = None,
    min_confidence: float = 0.0,
) -> List[DetectionItem]:
    filtered: List[DetectionItem] = []
    for it in items:
        if class_name and it.class_name.lower() != class_name.strip().lower():
            continue
        if category and it.category.lower() != category.strip().lower():
            continue
        if float(it.confidence) < min_confidence:
            continue
        filtered.append(it)
    return filtered


def compute_spatial_analysis(
    record: DetectionRecord,
    grid_size: int = 3,
    class_name: Optional[str] = None,
    category: Optional[str] = None,
    min_confidence: float = 0.0,
) -> SpatialAnalysisResponse:
    """Calculate real 3x3 or 4x4 pixel-grid occupancy, normalized coordinates, and spatial summary."""
    g_size = 4 if grid_size == 4 else 3
    w = max(int(record.width_px or 1), 1)
    h = max(int(record.height_px or 1), 1)
    all_items = record.items or []
    items = filter_record_items(all_items, class_name=class_name, category=category, min_confidence=min_confidence)

    available_classes = sorted({it.class_name for it in all_items})
    available_categories = sorted({it.category for it in all_items})

    grid_classes: List[List[Dict[str, int]]] = [[{} for _ in range(g_size)] for _ in range(g_size)]
    grid_cats: List[List[Dict[str, int]]] = [[{} for _ in range(g_size)] for _ in range(g_size)]
    depth_dist = {name: 0 for name in DEPTH_ZONE_NAMES}
    areas: List[float] = []
    total_cov = 0.0
    points: List[SpatialDetectionPoint] = []

    region_counts: Dict[str, int] = defaultdict(int)
    region_waste: Dict[str, int] = defaultdict(int)
    region_marine: Dict[str, int] = defaultdict(int)

    for idx, item in enumerate(items, start=1):
        areas.append(float(item.pixel_area))
        total_cov += float(item.frame_coverage_pct)
        cx = float(item.center_x or 0.0)
        cy = float(item.center_y or 0.0)
        row, col, label = assign_region(cx, cy, w, h, g_size)

        grid_classes[row][col][item.class_name] = grid_classes[row][col].get(item.class_name, 0) + 1
        grid_cats[row][col][item.category] = grid_cats[row][col].get(item.category, 0) + 1

        band_row = min(2, max(0, int((cy / h) * 3)))
        depth_dist[DEPTH_ZONE_NAMES[band_row]] += 1

        region_counts[label] += 1
        if is_waste_category(item.category, item.class_name):
            region_waste[label] += 1
        if item.category == CATEGORY_MARINE_LIFE:
            region_marine[label] += 1

        points.append(
            SpatialDetectionPoint(
                id=item.id or idx,
                frame_index=item.frame_index,
                timestamp_sec=item.timestamp_sec,
                track_id=item.track_id,
                class_name=item.class_name,
                category=item.category,
                confidence=item.confidence,
                center_x_px=round(cx, 2),
                center_y_px=round(cy, 2),
                norm_center_x=round(max(0.0, min(1.0, cx / w)), 4),
                norm_center_y=round(max(0.0, min(1.0, cy / h)), 4),
                assigned_region=label,
                area_px2=round(float(item.pixel_area or 0.0), 2),
                frame_coverage_pct=round(float(item.frame_coverage_pct or 0.0), 3),
            )
        )

    zone_grid: List[SpatialZoneCell] = []
    for r in range(g_size):
        for c in range(g_size):
            cls_map = grid_classes[r][c]
            cat_map = grid_cats[r][c]
            zone_grid.append(
                SpatialZoneCell(
                    row=r,
                    col=c,
                    zone_label=get_zone_label(r, c, g_size),
                    detection_count=sum(cls_map.values()),
                    classes=cls_map,
                    categories=cat_map,
                )
            )

    most_pop = max(region_counts.items(), key=lambda kv: kv[1])[0] if region_counts else "None"
    most_waste = max(region_waste.items(), key=lambda kv: kv[1])[0] if region_waste else "None"
    most_marine = max(region_marine.items(), key=lambda kv: kv[1])[0] if region_marine else "None"

    observations: List[str] = []
    if items:
        observations.append(f"Most populated image region: {most_pop} ({region_counts[most_pop]} detection(s)).")
        if region_waste:
            observations.append(f"Highest marine waste concentration: {most_waste} ({region_waste[most_waste]} waste item(s)).")
        if region_marine:
            observations.append(f"Highest marine life concentration: {most_marine} ({region_marine[most_marine]} detection(s)).")
    else:
        observations.append("No detections match the active spatial filters.")

    tracks_out = [
        VideoTrackOut(
            track_id=t.track_id,
            class_id=t.class_id,
            class_name=t.class_name,
            category=t.category,
            first_seen_frame=t.first_seen_frame,
            last_seen_frame=t.last_seen_frame,
            first_seen_sec=t.first_seen_sec,
            last_seen_sec=t.last_seen_sec,
            duration_sec=t.duration_sec,
            frame_appearances=t.frame_appearances,
            min_confidence=t.min_confidence,
            max_confidence=t.max_confidence,
            avg_confidence=t.avg_confidence,
            movement_direction=t.movement_direction,
            trajectory_points=t.trajectory_points or [],
        )
        for t in (record.tracks or [])
    ]

    orig_rel = record.original_file_path.lstrip("/") if record.original_file_path else ""
    proc_rel = record.processed_file_path.lstrip("/") if record.processed_file_path else None

    return SpatialAnalysisResponse(
        record_id=record.id,
        media_filename=record.media_filename,
        media_type=record.media_type,
        width_px=w,
        height_px=h,
        grid_size=g_size,
        total_detections=len(all_items),
        filtered_detections=len(items),
        estimated_unique_tracks=len(tracks_out) if record.media_type == "video" else None,
        total_covered_area_pct=round(min(total_cov, 100.0), 2),
        mean_box_area_px2=round(sum(areas) / len(areas), 2) if areas else 0.0,
        min_box_area_px2=round(min(areas), 2) if areas else 0.0,
        max_box_area_px2=round(max(areas), 2) if areas else 0.0,
        available_classes=available_classes,
        available_categories=available_categories,
        zone_grid=zone_grid,
        depth_zone_distribution=depth_dist,
        spatial_summary=SpatialSummaryOut(
            most_populated_region=most_pop,
            most_waste_region=most_waste,
            most_marine_life_region=most_marine,
            observations=observations,
        ),
        points=points,
        tracks=tracks_out,
        original_url=f"/media/{orig_rel}" if orig_rel else "",
        processed_url=f"/media/{proc_rel}" if proc_rel else None,
        calibration_note="All spatial regions and coordinates are strictly image-relative (normalized [0,1] and pixel coordinates), not geographic locations.",
        items=[item_to_schema(it, w, h) for it in items],
    )


def render_spatial_heatmap_png(
    record: DetectionRecord,
    class_name: Optional[str] = None,
    category: Optional[str] = None,
    min_confidence: float = 0.0,
) -> bytes:
    """Render a real Gaussian density heatmap from filtered detection coordinates over the image (or canvas)."""
    w = max(int(record.width_px or 640), 1)
    h = max(int(record.height_px or 480), 1)
    items = filter_record_items(record.items or [], class_name=class_name, category=category, min_confidence=min_confidence)

    base = None
    if record.media_type == "image" and record.original_file_path:
        path = resolve_storage_path(record.original_file_path)
        if path and path.exists():
            base = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if base is None:
        base = np.full((h, w, 3), (34, 21, 6), dtype=np.uint8)
    else:
        h, w = base.shape[:2]

    density = np.zeros((h, w), dtype=np.float32)
    for it in items:
        cx = int(round(max(0.0, min(float(w - 1), float(it.center_x or 0.0)))))
        cy = int(round(max(0.0, min(float(h - 1), float(it.center_y or 0.0)))))
        rad_x = max(12.0, float(it.pixel_width or 24.0) * 0.6)
        rad_y = max(12.0, float(it.pixel_height or 24.0) * 0.6)
        sigma = max(rad_x, rad_y)
        # Draw localized impulse weighted by confidence then blur cleanly
        cv2.circle(density, (cx, cy), max(4, int(sigma * 0.25)), float(it.confidence), -1)

    if np.max(density) > 0:
        k = max(15, int(min(w, h) * 0.12) | 1)
        density = cv2.GaussianBlur(density, (k, k), 0)
        norm = cv2.normalize(density, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
        heat_bgr = cv2.applyColorMap(norm, cv2.COLORMAP_TURBO)
        mask = (norm > 12).astype(np.float32)[:, :, None] * 0.58
        blended = (base.astype(np.float32) * (1.0 - mask) + heat_bgr.astype(np.float32) * mask).astype(np.uint8)
    else:
        blended = base

    ok, buf = cv2.imencode(".png", blended)
    if not ok:
        raise RuntimeError("Failed to encode heatmap PNG.")
    return buf.tobytes()
