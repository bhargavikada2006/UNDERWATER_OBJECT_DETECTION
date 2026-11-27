from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from app.services.model_adapter import RawDetection


@dataclass
class TrackSummary:
    track_id: int
    class_id: int
    class_name: str
    category: str
    first_seen_frame: int
    last_seen_frame: int
    first_seen_sec: float
    last_seen_sec: float
    duration_sec: float
    frame_appearances: int
    min_confidence: float
    max_confidence: float
    avg_confidence: float
    movement_direction: str
    trajectory_points: List[Dict[str, float]]


@dataclass
class _ActiveTrack:
    track_id: int
    class_id: int
    class_name: str
    category: str
    bbox: Tuple[float, float, float, float]
    vx: float = 0.0
    vy: float = 0.0
    missed_frames: int = 0
    first_seen_frame: int = 0
    last_seen_frame: int = 0
    first_seen_sec: float = 0.0
    last_seen_sec: float = 0.0
    frame_appearances: int = 0
    confidences: List[float] = field(default_factory=list)
    trajectory: List[Dict[str, float]] = field(default_factory=list)

    @property
    def predicted_bbox(self) -> Tuple[float, float, float, float]:
        x1, y1, x2, y2 = self.bbox
        return (x1 + self.vx, y1 + self.vy, x2 + self.vx, y2 + self.vy)


def _center(box: Tuple[float, float, float, float]) -> Tuple[float, float]:
    return ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)


def _compute_iou(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2)
    iy2 = min(ay2, by2)
    iw = max(0.0, ix2 - ix1)
    ih = max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def _movement_direction(trajectory: List[Dict[str, float]]) -> str:
    if len(trajectory) < 2:
        return "Single Frame / Undetermined"
    dx = trajectory[-1]["x"] - trajectory[0]["x"]
    dy = trajectory[-1]["y"] - trajectory[0]["y"]
    dist = math.hypot(dx, dy)
    if dist < 12.0:
        return "Stationary / Low Motion"
    angle = math.degrees(math.atan2(-dy, dx))  # +y is down in image coordinates
    if -22.5 <= angle < 22.5:
        return "Right (East)"
    if 22.5 <= angle < 67.5:
        return "Up-Right (North-East)"
    if 67.5 <= angle < 112.5:
        return "Upward (North)"
    if 112.5 <= angle < 157.5:
        return "Up-Left (North-West)"
    if angle >= 157.5 or angle < -157.5:
        return "Left (West)"
    if -157.5 <= angle < -112.5:
        return "Down-Left (South-West)"
    if -112.5 <= angle < -67.5:
        return "Downward (South)"
    return "Down-Right (South-East)"


class UnderwaterMultiObjectTracker:
    """
    ByteTrack-inspired two-stage class-aware tracker with constant-velocity prediction,
    occlusion tolerance, and trajectory recording.
    Note: Track IDs are motion-based estimates and not permanent real-world identities.
    """

    def __init__(
        self,
        iou_threshold: float = 0.25,
        high_conf_threshold: float = 0.40,
        max_missed: int = 5,
        frame_width: int = 1280,
        frame_height: int = 720,
    ) -> None:
        self.iou_threshold = iou_threshold
        self.high_conf_threshold = high_conf_threshold
        self.max_missed = max_missed
        self.diag = max(math.hypot(frame_width, frame_height), 1.0)
        self._next_id = 1
        self._active: Dict[int, _ActiveTrack] = {}
        self._all_tracks: Dict[int, _ActiveTrack] = {}

    def _associate(
        self,
        det_indices: List[int],
        detections: List[RawDetection],
        used_tracks: set[int],
        assigned_ids: List[int],
        frame_idx: int,
        timestamp_sec: float,
        min_iou: float,
    ) -> List[int]:
        unmatched: List[int] = []
        for det_idx in det_indices:
            det = detections[det_idx]
            det_box = (det.x1, det.y1, det.x2, det.y2)
            dcx, dcy = _center(det_box)
            best_tid = None
            best_score = -1.0

            for tid, trk in self._active.items():
                if tid in used_tracks or trk.class_name != det.class_name:
                    continue
                pred_box = trk.predicted_bbox
                iou = _compute_iou(det_box, pred_box)
                pcx, pcy = _center(pred_box)
                norm_dist = math.hypot(dcx - pcx, dcy - pcy) / self.diag
                # Accept IoU match or close center proximity for fast-moving small targets
                if iou >= min_iou or norm_dist <= 0.08:
                    score = iou + max(0.0, 0.25 - norm_dist)
                    if score > best_score:
                        best_score = score
                        best_tid = tid

            if best_tid is not None:
                trk = self._active[best_tid]
                old_cx, old_cy = _center(trk.bbox)
                trk.vx = 0.6 * (dcx - old_cx) + 0.4 * trk.vx
                trk.vy = 0.6 * (dcy - old_cy) + 0.4 * trk.vy
                trk.bbox = det_box
                trk.missed_frames = 0
                trk.last_seen_frame = frame_idx
                trk.last_seen_sec = timestamp_sec
                trk.frame_appearances += 1
                trk.confidences.append(det.confidence)
                trk.trajectory.append({"frame": frame_idx, "t": timestamp_sec, "x": round(dcx, 1), "y": round(dcy, 1)})
                used_tracks.add(best_tid)
                assigned_ids[det_idx] = best_tid
            else:
                unmatched.append(det_idx)
        return unmatched

    def update(self, detections: List[RawDetection], frame_idx: int = 0, timestamp_sec: float = 0.0) -> List[int]:
        assigned_ids: List[int] = [-1] * len(detections)
        used_tracks: set[int] = set()

        high_indices = [i for i, d in enumerate(detections) if d.confidence >= self.high_conf_threshold]
        low_indices = [i for i, d in enumerate(detections) if d.confidence < self.high_conf_threshold]

        # Stage 1: match high-confidence detections first
        unmatched_high = self._associate(
            high_indices, detections, used_tracks, assigned_ids, frame_idx, timestamp_sec, self.iou_threshold
        )

        # Stage 2: match low-confidence detections to remaining active tracks (occlusion recovery)
        self._associate(
            low_indices, detections, used_tracks, assigned_ids, frame_idx, timestamp_sec, max(0.15, self.iou_threshold - 0.1)
        )

        # Spawn new tracks only for unmatched high-confidence detections (or any unmatched if all low)
        spawn_candidates = unmatched_high
        if not high_indices and low_indices:
            spawn_candidates = [i for i in low_indices if assigned_ids[i] == -1]

        for det_idx in spawn_candidates:
            det = detections[det_idx]
            det_box = (det.x1, det.y1, det.x2, det.y2)
            dcx, dcy = _center(det_box)
            tid = self._next_id
            self._next_id += 1
            trk = _ActiveTrack(
                track_id=tid,
                class_id=det.class_id,
                class_name=det.class_name,
                category=det.category,
                bbox=det_box,
                first_seen_frame=frame_idx,
                last_seen_frame=frame_idx,
                first_seen_sec=timestamp_sec,
                last_seen_sec=timestamp_sec,
                frame_appearances=1,
                confidences=[det.confidence],
                trajectory=[{"frame": frame_idx, "t": timestamp_sec, "x": round(dcx, 1), "y": round(dcy, 1)}],
            )
            self._active[tid] = trk
            self._all_tracks[tid] = trk
            used_tracks.add(tid)
            assigned_ids[det_idx] = tid

        # Age unmatched tracks
        stale: List[int] = []
        for tid, trk in self._active.items():
            if tid not in used_tracks:
                trk.missed_frames += 1
                if trk.missed_frames > self.max_missed:
                    stale.append(tid)
        for tid in stale:
            del self._active[tid]

        return assigned_ids

    def get_active_trajectories(self, track_ids: List[int]) -> Dict[int, List[Tuple[int, int]]]:
        """Return recent polyline coordinates for currently visible tracks."""
        out: Dict[int, List[Tuple[int, int]]] = {}
        for tid in track_ids:
            trk = self._all_tracks.get(tid)
            if trk and len(trk.trajectory) >= 2:
                pts = [(int(round(p["x"])), int(round(p["y"]))) for p in trk.trajectory[-20:]]
                out[tid] = pts
        return out

    def build_summaries(self) -> List[TrackSummary]:
        summaries: List[TrackSummary] = []
        for tid in sorted(self._all_tracks.keys()):
            trk = self._all_tracks[tid]
            confs = trk.confidences or [0.0]
            # Keep compact trajectory (cap at 120 points to keep DB light)
            pts = trk.trajectory
            if len(pts) > 120:
                step = max(1, len(pts) // 120)
                pts = pts[::step]
            summaries.append(
                TrackSummary(
                    track_id=trk.track_id,
                    class_id=trk.class_id,
                    class_name=trk.class_name,
                    category=trk.category,
                    first_seen_frame=trk.first_seen_frame,
                    last_seen_frame=trk.last_seen_frame,
                    first_seen_sec=round(trk.first_seen_sec, 3),
                    last_seen_sec=round(trk.last_seen_sec, 3),
                    duration_sec=round(max(0.0, trk.last_seen_sec - trk.first_seen_sec), 3),
                    frame_appearances=trk.frame_appearances,
                    min_confidence=round(min(confs), 4),
                    max_confidence=round(max(confs), 4),
                    avg_confidence=round(sum(confs) / len(confs), 4),
                    movement_direction=_movement_direction(trk.trajectory),
                    trajectory_points=pts,
                )
            )
        return summaries


# Backward-compatible alias
SimpleIoUTracker = UnderwaterMultiObjectTracker
