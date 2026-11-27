from __future__ import annotations

import csv
import html
import io
import uuid
from typing import Dict, List

import cv2
import numpy as np

from app.api.deps import record_to_response
from app.core.config import PROCESSED_IMAGES_DIR
from app.core.security import resolve_storage_path, to_storage_relative
from app.db.models import DetectionRecord
from app.schemas.detection import (
    AlignmentResultOut,
    ClassComparisonRow,
    ImageComparisonResponse,
)
from app.services.analytics_service import media_url
from app.services.scene_spatial import ZONE_LABELS_3X3, assign_region


def _attempt_orb_alignment(rec_a: DetectionRecord, rec_b: DetectionRecord) -> AlignmentResultOut:
    """Attempt conservative ORB + RANSAC homography alignment of Image B onto Image A."""
    path_a = resolve_storage_path(rec_a.original_file_path)
    path_b = resolve_storage_path(rec_b.original_file_path)
    if not path_a or not path_b or not path_a.exists() or not path_b.exists():
        return AlignmentResultOut(
            requested=True,
            status="failed",
            message="Original image files unavailable for registration.",
        )

    img_a = cv2.imread(str(path_a), cv2.IMREAD_COLOR)
    img_b = cv2.imread(str(path_b), cv2.IMREAD_COLOR)
    if img_a is None or img_b is None:
        return AlignmentResultOut(requested=True, status="failed", message="Could not decode images for alignment.")

    gray_a = cv2.cvtColor(img_a, cv2.COLOR_BGR2GRAY)
    gray_b = cv2.cvtColor(img_b, cv2.COLOR_BGR2GRAY)

    orb = cv2.ORB_create(nfeatures=1000)
    kp_a, des_a = orb.detectAndCompute(gray_a, None)
    kp_b, des_b = orb.detectAndCompute(gray_b, None)

    if des_a is None or des_b is None or len(kp_a) < 12 or len(kp_b) < 12:
        return AlignmentResultOut(
            requested=True,
            status="skipped_unrelated",
            message="Insufficient visual keypoints to align scenes (low texture, turbidity, or unrelated viewpoints).",
        )

    matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
    raw_matches = matcher.knnMatch(des_b, des_a, k=2)
    good = [m for pair in raw_matches if len(pair) == 2 for m, n in [pair] if m.distance < 0.75 * n.distance]

    if len(good) < 12:
        return AlignmentResultOut(
            requested=True,
            status="skipped_unrelated",
            matches_count=len(good),
            message=(
                f"Only {len(good)} consistent feature matches found; alignment skipped rather than forcing distortion. "
                "Camera movement, viewpoint shifts, lighting changes, or water turbulence can prevent registration."
            ),
        )

    src_pts = np.float32([kp_b[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst_pts = np.float32([kp_a[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    homography, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)

    if homography is None or mask is None:
        return AlignmentResultOut(
            requested=True,
            status="failed",
            matches_count=len(good),
            message="Could not estimate a stable planar homography between Image A and Image B.",
        )

    inliers = int(mask.ravel().sum())
    if inliers < 10 or (inliers / max(len(good), 1)) < 0.25:
        return AlignmentResultOut(
            requested=True,
            status="skipped_unrelated",
            matches_count=len(good),
            inliers_count=inliers,
            message=(
                f"Low geometric consensus ({inliers}/{len(good)} inliers); scenes appear unrelated or have strong 3D parallax."
            ),
        )

    # Check determinant to reject degenerate/warped homographies
    det = float(np.linalg.det(homography[:2, :2]))
    if det < 0.15 or det > 6.5:
        return AlignmentResultOut(
            requested=True,
            status="skipped_unrelated",
            matches_count=len(good),
            inliers_count=inliers,
            message="Estimated warp scale was extreme; alignment skipped to avoid unrealistic distortion.",
        )

    ha, wa = img_a.shape[:2]
    warped_b = cv2.warpPerspective(img_b, homography, (wa, ha))
    PROCESSED_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    out_path = PROCESSED_IMAGES_DIR / f"aligned_b_{uuid.uuid4().hex[:8]}.jpg"
    cv2.imwrite(str(out_path), warped_b)

    return AlignmentResultOut(
        requested=True,
        status="aligned",
        matches_count=len(good),
        inliers_count=inliers,
        aligned_b_url=media_url(to_storage_relative(out_path)),
        message=f"Aligned Image B onto Image A frame using {inliers} RANSAC inliers ({len(good)} matches).",
    )


def compare_detection_records(
    rec_a: DetectionRecord,
    rec_b: DetectionRecord,
    attempt_alignment: bool = False,
) -> ImageComparisonResponse:
    """Compare two analyzed image DetectionRecords across counts, confidences, areas, categories, and zones."""
    resp_a = record_to_response(rec_a)
    resp_b = record_to_response(rec_b)

    items_a = rec_a.items or []
    items_b = rec_b.items or []
    wa = max(int(rec_a.width_px or 1), 1)
    ha = max(int(rec_a.height_px or 1), 1)
    wb = max(int(rec_b.width_px or 1), 1)
    hb = max(int(rec_b.height_px or 1), 1)

    counts_a: Dict[str, int] = dict(rec_a.class_counts or {})
    counts_b: Dict[str, int] = dict(rec_b.class_counts or {})
    all_classes = sorted(set(counts_a.keys()) | set(counts_b.keys()))

    only_in_a = sorted([c for c in counts_a if c not in counts_b])
    only_in_b = sorted([c for c in counts_b if c not in counts_a])
    in_both = sorted([c for c in counts_a if c in counts_b])

    class_diffs: List[ClassComparisonRow] = []
    change_phrases: List[str] = []

    for cls in all_classes:
        a_items = [i for i in items_a if i.class_name == cls]
        b_items = [i for i in items_b if i.class_name == cls]
        ca = len(a_items)
        cb = len(b_items)
        delta = cb - ca

        avg_ca = round(sum(float(i.confidence) for i in a_items) / ca, 4) if ca else 0.0
        avg_cb = round(sum(float(i.confidence) for i in b_items) / cb, 4) if cb else 0.0
        area_a = round(sum(float(i.pixel_area) for i in a_items), 2)
        area_b = round(sum(float(i.pixel_area) for i in b_items), 2)
        cov_a = round(sum(float(i.frame_coverage_pct) for i in a_items), 3)
        cov_b = round(sum(float(i.frame_coverage_pct) for i in b_items), 3)

        class_diffs.append(
            ClassComparisonRow(
                class_name=cls,
                count_a=ca,
                count_b=cb,
                delta=delta,
                avg_conf_a=avg_ca,
                avg_conf_b=avg_cb,
                conf_delta=round(avg_cb - avg_ca, 4),
                area_a_px2=area_a,
                area_b_px2=area_b,
                coverage_a_pct=cov_a,
                coverage_b_pct=cov_b,
            )
        )

        if delta > 0:
            change_phrases.append(f"{delta} additional detected {cls}")
        elif delta < 0:
            change_phrases.append(f"{abs(delta)} fewer detected {cls}")

    cats_a = dict(rec_a.category_counts or {})
    cats_b = dict(rec_b.category_counts or {})
    all_cats = sorted(set(cats_a.keys()) | set(cats_b.keys()))
    category_diffs = {
        cat: {
            "count_a": cats_a.get(cat, 0),
            "count_b": cats_b.get(cat, 0),
            "delta": cats_b.get(cat, 0) - cats_a.get(cat, 0),
        }
        for cat in all_cats
    }

    zones_a: Dict[str, int] = {lbl: 0 for row in ZONE_LABELS_3X3 for lbl in row}
    zones_b: Dict[str, int] = {lbl: 0 for row in ZONE_LABELS_3X3 for lbl in row}
    for it in items_a:
        _, _, z = assign_region(float(it.center_x or 0.0), float(it.center_y or 0.0), wa, ha, 3)
        zones_a[z] += 1
    for it in items_b:
        _, _, z = assign_region(float(it.center_x or 0.0), float(it.center_y or 0.0), wb, hb, 3)
        zones_b[z] += 1

    spatial_diffs = [
        {"zone": lbl, "count_a": zones_a[lbl], "count_b": zones_b[lbl], "delta": zones_b[lbl] - zones_a[lbl]}
        for row in ZONE_LABELS_3X3
        for lbl in row
    ]

    total_area_a = round(sum(float(i.pixel_area or 0.0) for i in items_a), 2)
    total_area_b = round(sum(float(i.pixel_area or 0.0) for i in items_b), 2)
    cov_total_a = round(min(100.0, sum(float(i.frame_coverage_pct or 0.0) for i in items_a)), 2)
    cov_total_b = round(min(100.0, sum(float(i.frame_coverage_pct or 0.0) for i in items_b)), 2)

    alignment = (
        _attempt_orb_alignment(rec_a, rec_b)
        if attempt_alignment
        else AlignmentResultOut(
            requested=False,
            status="not_requested",
            message="Optional ORB registration was not requested.",
        )
    )

    if not all_classes:
        change_summary = "Neither Image A nor Image B yielded detections above the configured confidence threshold."
    elif not change_phrases:
        change_summary = (
            f"Image A and Image B recorded identical per-class detection counts "
            f"({len(items_a)} vs {len(items_b)} total detections)."
        )
    else:
        joined = change_phrases[0] if len(change_phrases) == 1 else ", ".join(change_phrases[:-1]) + f" and {change_phrases[-1]}"
        change_summary = f"Compared to Image A, Image B shows {joined}."

    sm_a = rec_a.scene_metrics or {}
    sm_b = rec_b.scene_metrics or {}
    if sm_a and sm_b:
        vis_delta = round(float(sm_b.get("visibility_index", 0)) - float(sm_a.get("visibility_index", 0)), 1)
        bright_delta = round(float(sm_b.get("brightness_mean", 0)) - float(sm_a.get("brightness_mean", 0)), 1)
        observed_note = (
            f"Observed optical differences (Image A → B): water cast '{sm_a.get('water_color_cast', 'N/A')}' → "
            f"'{sm_b.get('water_color_cast', 'N/A')}', visibility index {vis_delta:+.1f}, brightness mean {bright_delta:+.1f}."
        )
    else:
        observed_note = "Optical scene telemetry is available when comparing analyzed image records."

    detection_note = (
        f"Detection totals changed from {len(items_a)} (Image A, avg conf {rec_a.avg_confidence * 100:.1f}%) "
        f"to {len(items_b)} (Image B, avg conf {rec_b.avg_confidence * 100:.1f}%)."
    )

    return ImageComparisonResponse(
        record_a=resp_a,
        record_b=resp_b,
        total_a=len(items_a),
        total_b=len(items_b),
        total_delta=len(items_b) - len(items_a),
        avg_confidence_a=rec_a.avg_confidence,
        avg_confidence_b=rec_b.avg_confidence,
        confidence_delta=round(rec_b.avg_confidence - rec_a.avg_confidence, 4),
        total_area_a_px2=total_area_a,
        total_area_b_px2=total_area_b,
        coverage_a_pct=cov_total_a,
        coverage_b_pct=cov_total_b,
        only_in_a=only_in_a,
        only_in_b=only_in_b,
        in_both=in_both,
        class_diffs=class_diffs,
        category_diffs=category_diffs,
        spatial_diffs=spatial_diffs,
        alignment=alignment,
        change_summary=change_summary,
        detection_changes_note=detection_note,
        observed_image_changes_note=observed_note,
    )


def comparison_to_csv(cmp: ImageComparisonResponse) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "class_name",
        "count_a",
        "count_b",
        "delta_b_minus_a",
        "avg_conf_a",
        "avg_conf_b",
        "conf_delta",
        "area_a_px2",
        "area_b_px2",
        "coverage_a_pct",
        "coverage_b_pct",
    ])
    for row in cmp.class_diffs:
        writer.writerow([
            row.class_name,
            row.count_a,
            row.count_b,
            row.delta,
            row.avg_conf_a,
            row.avg_conf_b,
            row.conf_delta,
            row.area_a_px2,
            row.area_b_px2,
            row.coverage_a_pct,
            row.coverage_b_pct,
        ])
    return buf.getvalue()


def comparison_to_html_report(cmp: ImageComparisonResponse) -> str:
    rows = "".join(
        f"<tr><td>{html.escape(r.class_name)}</td><td>{r.count_a}</td><td>{r.count_b}</td>"
        f"<td>{r.delta:+d}</td><td>{r.avg_conf_a * 100:.1f}%</td><td>{r.avg_conf_b * 100:.1f}%</td>"
        f"<td>{r.area_a_px2:.0f} px²</td><td>{r.area_b_px2:.0f} px²</td></tr>"
        for r in cmp.class_diffs
    ) or "<tr><td colspan='8'>No detections in either image.</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>AquaVision AI — Image Comparison Report</title>
<style>
  body {{ font-family: system-ui, sans-serif; background: #061522; color: #EAF6FF; margin: 32px; }}
  .card {{ background: #082A40; border: 1px solid #075985; border-radius: 12px; padding: 20px; margin-bottom: 18px; }}
  h1, h2 {{ color: #00D5FF; margin-top: 0; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 12px; }}
  th, td {{ border-bottom: 1px solid #075985; padding: 9px; text-align: left; font-size: 13px; }}
  th {{ color: #00E0B8; }}
  .muted {{ color: #9DB7C9; font-size: 13px; }}
</style>
</head>
<body>
  <div class="card">
    <h1>AquaVision AI — Image Comparison &amp; Change Analysis</h1>
    <p><strong>Image A:</strong> {html.escape(cmp.record_a.media_filename)} ({cmp.total_a} detections) |
       <strong>Image B:</strong> {html.escape(cmp.record_b.media_filename)} ({cmp.total_b} detections)</p>
    <p><strong>Change Summary:</strong> {html.escape(cmp.change_summary)}</p>
    <p class="muted"><strong>Detection Changes:</strong> {html.escape(cmp.detection_changes_note)}</p>
    <p class="muted"><strong>Observed Image Changes:</strong> {html.escape(cmp.observed_image_changes_note)}</p>
    <p class="muted"><strong>Caveat:</strong> {html.escape(cmp.confirmed_environmental_note)}</p>
  </div>
  <div class="card">
    <h2>Per-Class Detection Comparison</h2>
    <table>
      <thead><tr><th>Class</th><th>Count A</th><th>Count B</th><th>Delta</th><th>Conf A</th><th>Conf B</th><th>Area A</th><th>Area B</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </div>
</body>
</html>"""
