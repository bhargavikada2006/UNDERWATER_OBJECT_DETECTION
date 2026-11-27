from __future__ import annotations

import io
import time
import cv2
import numpy as np


def _make_synthetic_video_bytes(with_moving_object: bool = True, width: int = 320, height: int = 240, num_frames: int = 12) -> bytes:
    import tempfile
    from pathlib import Path

    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
        tmp_path = Path(tf.name)
    try:
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(tmp_path), fourcc, 12.0, (width, height))
        for i in range(num_frames):
            frame = np.full((height, width, 3), (95, 55, 18), dtype=np.uint8)
            if with_moving_object:
                # Draw high-contrast golden-amber pendant/ring patch moving steadily
                cx = 70 + i * 8
                cy = 120
                cv2.rectangle(frame, (cx - 24, cy - 24), (cx + 24, cy + 24), (35, 195, 245), -1)
                cv2.circle(frame, (cx, cy), 14, (20, 120, 180), 3)
                cv2.line(frame, (cx - 18, cy), (cx + 18, cy), (255, 255, 255), 2)
            writer.write(frame)
        writer.release()
        return tmp_path.read_bytes()
    finally:
        tmp_path.unlink(missing_ok=True)


def _make_reference_patch_bytes() -> bytes:
    patch = np.full((64, 64, 3), (35, 195, 245), dtype=np.uint8)
    cv2.circle(patch, (32, 32), 18, (20, 120, 180), 4)
    cv2.line(patch, (10, 32), (54, 32), (255, 255, 255), 3)
    ok, buf = cv2.imencode(".png", patch)
    assert ok
    return buf.tobytes()


def test_lost_object_capabilities_endpoint(test_client):
    res = test_client.get("/api/lost-object/capabilities")
    assert res.status_code == 200
    body = res.json()
    assert "predefined_targets" in body
    assert body["supports_reference_image_matching"] is True
    assert any(t["key"] == "gold_chain" for t in body["predefined_targets"])
    if body["model_loaded"] and "trash" in body["supported_model_classes"]:
        assert any(t["key"] == "trash_debris" and t["supported_by_active_model"] for t in body["predefined_targets"])


def test_unsupported_target_without_reference_is_honestly_rejected(test_client):
    from unittest.mock import patch

    vid = _make_synthetic_video_bytes(with_moving_object=False)
    with patch("app.services.lost_object_service.clip_object_refiner.is_available", return_value=False):
        res = test_client.post(
            "/api/lost-object/analyze",
            files={"video": ("dive.mp4", vid, "video/mp4")},
            data={"target_object": "Gold Chain", "confidence": "0.3", "enhance": "false"},
        )
    assert res.status_code in {422, 503}
    detail = res.json()["detail"].lower()
    assert "not currently supported" in detail or "reference image" in detail


def test_invalid_and_empty_video_upload_validation(test_client):
    bad_ext = test_client.post(
        "/api/lost-object/analyze",
        files={"video": ("clip.txt", b"not-a-video", "text/plain")},
        data={"target_object": "Trash / Dropped Debris"},
    )
    assert bad_ext.status_code == 400

    empty_vid = test_client.post(
        "/api/lost-object/analyze",
        files={"video": ("empty.mp4", b"", "video/mp4")},
        data={"target_object": "Trash / Dropped Debris"},
    )
    assert empty_vid.status_code == 400


def test_lost_object_reference_image_end_to_end_and_downloads(test_client):
    vid = _make_synthetic_video_bytes(with_moving_object=True)
    ref = _make_reference_patch_bytes()

    start_res = test_client.post(
        "/api/lost-object/analyze",
        files={
            "video": ("pool_search.mp4", vid, "video/mp4"),
            "reference_image": ("gold_pendant.png", ref, "image/png"),
        },
        data={
            "target_object": "Gold Chain",
            "target_description": "Golden pendant target",
            "confidence": "0.52",
            "frame_stride": "2",
            "enhance": "false",
            "high_res_refine": "false",
        },
    )
    assert start_res.status_code == 200
    analysis_id = start_res.json()["analysis_id"]

    final_job = None
    for _ in range(40):
        poll = test_client.get(f"/api/lost-object/jobs/{analysis_id}")
        assert poll.status_code == 200
        j = poll.json()
        if j["status"] in {"completed", "failed", "cancelled"}:
            final_job = j
            break
        time.sleep(0.2)

    assert final_job is not None and final_job["status"] == "completed"
    res = final_job["result"]
    assert res["detection_mode"] == "reference_visual_match"
    assert res["frames_analyzed"] >= 3
    assert res["detection_count"] >= 1
    assert res["best_detection"] is not None
    best = res["best_detection"]
    assert 0.5 <= best["confidence"] <= 1.0
    assert best["x2"] > best["x1"] and best["y2"] > best["y1"]

    # Frame download (highlighted, original, crop)
    dl = test_client.get(f"/api/lost-object/{analysis_id}/frames/{best['id']}/download?mode=highlighted")
    assert dl.status_code == 200 and len(dl.content) > 200

    # Exports (HTML, CSV, JSON)
    html_rep = test_client.get(f"/api/lost-object/{analysis_id}/export?format=html")
    assert html_rep.status_code == 200 and "Lost Object Recovery Report" in html_rep.text
    csv_rep = test_client.get(f"/api/lost-object/{analysis_id}/export?format=csv")
    assert csv_rep.status_code == 200 and "timestamp_formatted" in csv_rep.text

    # Delete & verify cleanup
    del_res = test_client.delete(f"/api/lost-object/{analysis_id}")
    assert del_res.status_code == 200 and del_res.json()["deleted"] is True
    assert test_client.get(f"/api/lost-object/{analysis_id}").status_code == 404


def test_lost_object_no_detection_returns_empty_honestly(test_client):
    vid = _make_synthetic_video_bytes(with_moving_object=False)
    ref = _make_reference_patch_bytes()

    start_res = test_client.post(
        "/api/lost-object/analyze",
        files={
            "video": ("empty_water.mp4", vid, "video/mp4"),
            "reference_image": ("gold_pendant.png", ref, "image/png"),
        },
        data={
            "target_object": "Ring",
            "confidence": "0.60",
            "frame_stride": "4",
            "enhance": "false",
            "high_res_refine": "false",
        },
    )
    assert start_res.status_code == 200
    analysis_id = start_res.json()["analysis_id"]

    final_job = None
    for _ in range(100):
        j = test_client.get(f"/api/lost-object/jobs/{analysis_id}").json()
        if j["status"] in {"completed", "failed"}:
            final_job = j
            break
        time.sleep(0.25)

    assert final_job is not None and final_job["status"] == "completed"
    res = final_job["result"]
    assert res["detection_count"] == 0
    assert res["best_detection"] is None
    assert any("No matching object was detected" in n for n in res["notes"])
    test_client.delete(f"/api/lost-object/{analysis_id}")


def test_lost_object_yolo_supported_target_runs_cleanly(test_client):
    caps = test_client.get("/api/lost-object/capabilities").json()
    if not caps["model_loaded"]:
        return
    vid = _make_synthetic_video_bytes(with_moving_object=False)
    start_res = test_client.post(
        "/api/lost-object/analyze",
        files={"video": ("yolo_probe.mp4", vid, "video/mp4")},
        data={
            "target_object": "Trash / Dropped Debris",
            "confidence": "0.35",
            "frame_stride": "4",
            "enhance": "true",
            "high_res_refine": "false",
        },
    )
    assert start_res.status_code == 200
    analysis_id = start_res.json()["analysis_id"]
    final_job = None
    for _ in range(100):
        j = test_client.get(f"/api/lost-object/jobs/{analysis_id}").json()
        if j["status"] in {"completed", "failed"}:
            final_job = j
            break
        time.sleep(0.25)
    assert final_job is not None and final_job["status"] == "completed"
    assert final_job["result"]["detection_mode"] == "yolo_target"
    test_client.delete(f"/api/lost-object/{analysis_id}")


def test_lost_object_image_upload_end_to_end(test_client):
    scene = np.full((240, 320, 3), (95, 55, 18), dtype=np.uint8)
    cv2.rectangle(scene, (120, 90), (168, 138), (35, 195, 245), -1)
    cv2.circle(scene, (144, 114), 14, (20, 120, 180), 3)
    cv2.line(scene, (126, 114), (162, 114), (255, 255, 255), 2)
    ok, scene_buf = cv2.imencode(".png", scene)
    assert ok
    ref = _make_reference_patch_bytes()

    start_res = test_client.post(
        "/api/lost-object/analyze",
        files={
            "media": ("underwater_photo.png", scene_buf.tobytes(), "image/png"),
            "reference_image": ("gold_pendant.png", ref, "image/png"),
        },
        data={
            "target_object": "Ring",
            "confidence": "0.52",
            "enhance": "false",
            "high_res_refine": "false",
        },
    )
    assert start_res.status_code == 200
    analysis_id = start_res.json()["analysis_id"]

    final_job = None
    for _ in range(40):
        j = test_client.get(f"/api/lost-object/jobs/{analysis_id}").json()
        if j["status"] in {"completed", "failed", "cancelled"}:
            final_job = j
            break
        time.sleep(0.2)

    assert final_job is not None and final_job["status"] == "completed"
    res = final_job["result"]
    assert res["frames_analyzed"] == 1
    assert res["video_duration_sec"] == 0.0
    assert res["detection_count"] >= 1
    test_client.delete(f"/api/lost-object/{analysis_id}")


def test_dataset_models_and_iou_dedup(test_client):
    from app.core.config import MODEL_CATALOG
    from app.services.model_adapter import RawDetection, _box_iou

    assert "lost-objects-yolov8n" in MODEL_CATALOG
    a = RawDetection(class_id=0, class_name="ring", category="Valuable / Personal Object", confidence=0.8, x1=10, y1=10, x2=60, y2=60)
    b = RawDetection(class_id=102, class_name="ring", category="Valuable / Personal Object", confidence=0.6, x1=12, y1=12, x2=58, y2=58)
    c = RawDetection(class_id=107, class_name="key", category="Valuable / Personal Object", confidence=0.7, x1=150, y1=150, x2=210, y2=210)
    assert _box_iou(a, b) > 0.7
    assert _box_iou(a, c) == 0.0
