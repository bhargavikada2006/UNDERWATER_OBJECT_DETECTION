from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from app.core.security import resolve_storage_path

LIMITATIONS_STANDARD = (
    "Limitations & Calibration Notice: All detections, bounding boxes, and confidence values reflect raw outputs of the "
    "configured neural network weights under current threshold settings. Bounding-box sizes are uncalibrated pixel measurements "
    "and image-relative percentages; real-world metric dimensions require camera calibration and range/depth reference. "
    "Multi-frame video tracks use IoU/motion association and are estimates rather than permanent individual identities."
)


def _load_rgb_thumbnail(rel_path: Optional[str], max_dim: int = 900) -> Optional[np.ndarray]:
    if not rel_path:
        return None
    resolved = resolve_storage_path(rel_path)
    if not resolved or not resolved.exists() or not resolved.is_file():
        return None
    bgr = cv2.imread(str(resolved), cv2.IMREAD_COLOR)
    if bgr is None:
        return None
    h, w = bgr.shape[:2]
    scale = min(1.0, max_dim / max(w, h, 1))
    if scale < 1.0:
        bgr = cv2.resize(bgr, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def render_professional_pdf_bytes(
    *,
    report_id: str,
    report_type: str,
    title: str,
    scope_label: str,
    generated_at: datetime,
    metadata_pairs: List[Tuple[str, str]],
    kpis: List[Tuple[str, str]],
    summary_text: str,
    class_counts: Dict[str, int],
    category_counts: Dict[str, int],
    spatial_summary_lines: List[str],
    waste_summary_text: Optional[str],
    tracking_summary_lines: List[str],
    table_title: str,
    table_headers: List[str],
    table_rows: List[List[str]],
    image_panels: List[Tuple[str, Optional[np.ndarray]]],
    heatmap_png_bytes: Optional[bytes] = None,
) -> bytes:
    """Render a multi-page presentation-ready vector PDF using Matplotlib PdfPages."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        # ── PAGE 1: Executive Header, Metadata, KPIs, Scene/Waste/Spatial Summary ──
        fig1 = plt.figure(figsize=(8.27, 11.69))
        ax1 = fig1.add_axes([0.05, 0.04, 0.90, 0.92])
        ax1.axis("off")

        # Top Corporate Header Strip
        header_rect = plt.Rectangle((0.0, 0.905), 1.0, 0.095, transform=ax1.transAxes, color="#061522", zorder=1)
        ax1.add_patch(header_rect)
        accent_rect = plt.Rectangle((0.0, 0.902), 1.0, 0.004, transform=ax1.transAxes, color="#00D5FF", zorder=2)
        ax1.add_patch(accent_rect)

        ax1.text(0.025, 0.962, "AQUAVISION AI", fontsize=15, fontweight="bold", color="#00D5FF", zorder=3)
        ax1.text(0.025, 0.935, title[:78], fontsize=11.5, fontweight="bold", color="#EAF6FF", zorder=3)
        ax1.text(
            0.025,
            0.913,
            f"Report ID: {report_id}   |   Type: {report_type.replace('_', ' ').title()}   |   Generated: {generated_at.strftime('%Y-%m-%d %H:%M UTC')}",
            fontsize=7.8,
            color="#9DB7C9",
            zorder=3,
        )

        y = 0.875
        ax1.text(0.0, y, "Session & Model Metadata", fontsize=11, fontweight="bold", color="#0369A1")
        y -= 0.020
        for idx in range(0, len(metadata_pairs), 2):
            left_k, left_v = metadata_pairs[idx]
            ax1.text(0.01, y, f"{left_k}:", fontsize=8.5, fontweight="bold", color="#334155")
            ax1.text(0.18, y, str(left_v)[:38], fontsize=8.5, color="#0F172A")
            if idx + 1 < len(metadata_pairs):
                right_k, right_v = metadata_pairs[idx + 1]
                ax1.text(0.51, y, f"{right_k}:", fontsize=8.5, fontweight="bold", color="#334155")
                ax1.text(0.68, y, str(right_v)[:36], fontsize=8.5, color="#0F172A")
            y -= 0.021

        y -= 0.012
        ax1.text(0.0, y, "Key Quantitative Results", fontsize=11, fontweight="bold", color="#0369A1")
        y -= 0.058
        box_w = 0.232
        for i, (klbl, kval) in enumerate(kpis[:8]):
            col = i % 4
            row_offset = (i // 4) * 0.068
            bx = col * 0.252
            by = y - row_offset
            box = plt.Rectangle((bx, by), box_w, 0.056, transform=ax1.transAxes, facecolor="#F1F5F9", edgecolor="#CBD5E1", lw=0.8)
            ax1.add_patch(box)
            ax1.text(bx + 0.012, by + 0.037, klbl[:22], fontsize=7.5, color="#475569")
            ax1.text(bx + 0.012, by + 0.012, str(kval)[:18], fontsize=11, fontweight="bold", color="#0369A1")

        y = y - (0.068 if len(kpis) > 4 else 0.0) - 0.028
        ax1.text(0.0, y, "Analytical & Scene Summary", fontsize=11, fontweight="bold", color="#0369A1")
        y -= 0.020
        wrapped_summary = _wrap_text(summary_text or f"Scope: {scope_label}", width=102)
        for line in wrapped_summary[:6]:
            ax1.text(0.01, y, line, fontsize=8.5, color="#1E293B")
            y -= 0.018

        y -= 0.010
        ax1.text(0.0, y, "Category & Class Breakdown", fontsize=11, fontweight="bold", color="#0369A1")
        y -= 0.020
        cat_str = ", ".join(f"{k}: {v}" for k, v in category_counts.items()) or "None detected"
        for line in _wrap_text(f"Categories: {cat_str}", width=102)[:3]:
            ax1.text(0.01, y, line, fontsize=8.5, color="#1E293B")
            y -= 0.018
        cls_str = ", ".join(f"{k}: {v}" for k, v in sorted(class_counts.items(), key=lambda kv: kv[1], reverse=True)) or "None detected"
        for line in _wrap_text(f"Classes: {cls_str}", width=102)[:3]:
            ax1.text(0.01, y, line, fontsize=8.5, color="#1E293B")
            y -= 0.018

        if spatial_summary_lines:
            y -= 0.010
            ax1.text(0.0, y, "Spatial Summary", fontsize=11, fontweight="bold", color="#0369A1")
            y -= 0.019
            for sl in spatial_summary_lines[:4]:
                for line in _wrap_text(f"- {sl}", width=100)[:2]:
                    ax1.text(0.01, y, line, fontsize=8.3, color="#1E293B")
                    y -= 0.017

        if waste_summary_text:
            y -= 0.010
            ax1.text(0.0, y, "Marine Waste Summary", fontsize=11, fontweight="bold", color="#B91C1C")
            y -= 0.019
            for line in _wrap_text(waste_summary_text, width=102)[:3]:
                ax1.text(0.01, y, line, fontsize=8.5, color="#1E293B")
                y -= 0.017

        if tracking_summary_lines:
            y -= 0.010
            ax1.text(0.0, y, "Video Tracking Statistics", fontsize=11, fontweight="bold", color="#6D28D9")
            y -= 0.019
            for tl in tracking_summary_lines[:4]:
                ax1.text(0.01, y, f"- {tl[:98]}", fontsize=8.3, color="#1E293B")
                y -= 0.017

        # Footer Limitations
        lim_lines = _wrap_text(LIMITATIONS_STANDARD, width=106)
        ly = 0.065
        ax1.plot([0.0, 1.0], [ly + 0.014, ly + 0.014], color="#CBD5E1", lw=0.7)
        for line in lim_lines[:4]:
            ax1.text(0.0, ly, line, fontsize=7.3, color="#475569")
            ly -= 0.014

        pdf.savefig(fig1)
        plt.close(fig1)

        # ── PAGE 2: Visual Previews & Real Data Charts ──
        has_images = any(img is not None for _, img in image_panels) or heatmap_png_bytes is not None
        has_charts = bool(class_counts or category_counts)
        if has_images or has_charts:
            fig2 = plt.figure(figsize=(8.27, 11.69))
            fig2.suptitle(f"AquaVision AI — Visual Media & Quantitative Charts ({title[:48]})", fontsize=12, fontweight="bold", color="#0369A1", y=0.97)

            valid_imgs: List[Tuple[str, np.ndarray]] = [(lbl, im) for lbl, im in image_panels if im is not None]
            if heatmap_png_bytes is not None:
                arr = np.frombuffer(heatmap_png_bytes, dtype=np.uint8)
                hm_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if hm_bgr is not None:
                    valid_imgs.append(("Detection Density Heatmap", cv2.cvtColor(hm_bgr, cv2.COLOR_BGR2RGB)))

            n_imgs = min(len(valid_imgs), 3)
            gs = fig2.add_gridspec(2, 6, hspace=0.28, wspace=0.28)
            if n_imgs > 0:
                span = 6 // n_imgs
                for idx in range(n_imgs):
                    lbl, im = valid_imgs[idx]
                    ax_im = fig2.add_subplot(gs[0, idx * span:(idx + 1) * span])
                    ax_im.imshow(im)
                    ax_im.set_title(lbl, fontsize=9, fontweight="bold", color="#0F172A")
                    ax_im.axis("off")

            # Charts on lower half
            if class_counts:
                ax_c1 = fig2.add_subplot(gs[1, 0:3])
                sorted_cls = sorted(class_counts.items(), key=lambda kv: kv[1], reverse=True)[:10]
                names = [k for k, _ in sorted_cls]
                vals = [v for _, v in sorted_cls]
                ax_c1.barh(names[::-1], vals[::-1], color="#0284C7")
                ax_c1.set_title("Object Class Counts", fontsize=9.5, fontweight="bold", color="#0F172A")
                ax_c1.tick_params(labelsize=8)
                ax_c1.grid(axis="x", linestyle="--", alpha=0.4)

            if category_counts:
                ax_c2 = fig2.add_subplot(gs[1, 3:6])
                sorted_cat = sorted(category_counts.items(), key=lambda kv: kv[1], reverse=True)
                c_names = [k for k, _ in sorted_cat]
                c_vals = [v for _, v in sorted_cat]
                ax_c2.bar(c_names, c_vals, color="#0D9488")
                ax_c2.set_title("Category Counts", fontsize=9.5, fontweight="bold", color="#0F172A")
                ax_c2.tick_params(axis="x", labelsize=7.5, rotation=22)
                ax_c2.tick_params(axis="y", labelsize=8)
                ax_c2.grid(axis="y", linestyle="--", alpha=0.4)

            fig2.subplots_adjust(left=0.08, right=0.96, top=0.92, bottom=0.10)
            pdf.savefig(fig2)
            plt.close(fig2)

        # ── PAGE 3+: Paginated Inventory / Comparison / Batch Table ──
        if table_headers and table_rows:
            rows_per_page = 26
            for start in range(0, len(table_rows), rows_per_page):
                chunk = table_rows[start: start + rows_per_page]
                fig_t = plt.figure(figsize=(8.27, 11.69))
                ax_t = fig_t.add_axes([0.04, 0.05, 0.92, 0.89])
                ax_t.axis("off")
                page_suffix = f" (Rows {start + 1}–{start + len(chunk)} of {len(table_rows)})"
                ax_t.set_title(f"{table_title}{page_suffix}", fontsize=11, fontweight="bold", color="#0369A1", loc="left", pad=10)

                tbl = ax_t.table(
                    cellText=chunk,
                    colLabels=table_headers,
                    loc="upper center",
                    cellLoc="left",
                )
                tbl.auto_set_font_size(False)
                tbl.set_fontsize(7.2)
                tbl.scale(1.0, 1.38)
                for (r_idx, _c_idx), cell in tbl.get_celld().items():
                    cell.set_edgecolor("#CBD5E1")
                    if r_idx == 0:
                        cell.set_facecolor("#061522")
                        cell.set_text_props(color="#FFFFFF", fontweight="bold")
                    elif r_idx % 2 == 1:
                        cell.set_facecolor("#F8FAFC")
                    else:
                        cell.set_facecolor("#FFFFFF")

                pdf.savefig(fig_t)
                plt.close(fig_t)

    buf.seek(0)
    return buf.read()


def _wrap_text(text: str, width: int = 100) -> List[str]:
    words = (text or "").split()
    lines: List[str] = []
    curr: List[str] = []
    curr_len = 0
    for w in words:
        if curr_len + len(w) + (1 if curr else 0) > width:
            lines.append(" ".join(curr))
            curr = [w]
            curr_len = len(w)
        else:
            curr.append(w)
            curr_len += len(w) + (1 if curr else 0)
    if curr:
        lines.append(" ".join(curr))
    return lines or [""]
