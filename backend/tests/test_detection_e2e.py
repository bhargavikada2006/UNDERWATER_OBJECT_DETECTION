from __future__ import annotations

import io
import numpy as np
from PIL import Image, ImageDraw


def _create_underwater_test_image() -> bytes:
    img = Image.new("RGB", (640, 480), color=(10, 68, 108))
    draw = ImageDraw.Draw(img)
    # Draw simple underwater-like shapes for deterministic pixel decoding
    draw.ellipse([160, 180, 320, 260], fill=(220, 145, 70))
    draw.polygon([(315, 220), (365, 190), (365, 250)], fill=(210, 130, 60))
    draw.rectangle([420, 320, 520, 390], fill=(185, 195, 200))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_end_to_end_upload_inference_history_analytics_export_delete(test_client):
    model_info = test_client.get("/api/model").json()
    img_bytes = _create_underwater_test_image()

    detect_res = test_client.post(
        "/api/detect/image",
        files={"file": ("reef_probe.jpg", img_bytes, "image/jpeg")},
        data={"confidence": "0.25", "iou": "0.45", "enhance": "false", "force_reanalyze": "true"},
    )

    if not model_info["loaded"]:
        # Honest unavailable state: must never fabricate detections
        assert detect_res.status_code == 503
        return

    assert detect_res.status_code == 200
    rec = detect_res.json()
    record_id = rec["id"]
    assert rec["width_px"] == 640
    assert rec["height_px"] == 480
    assert rec["processed_url"] is not None
    assert rec["scene_understanding"] is not None
    su = rec["scene_understanding"]
    assert len(su["overall_description"]) > 10
    assert "uncertainty" in su and len(su["uncertainty"]["unsupported_interpretations"]) >= 3
    # Ensure summary does not mention classes absent from actual detections
    detected_names = {k.lower() for k in rec["class_counts"].keys()}
    for absent_cls in ["scuba diver", "shipwreck", "jellyfish", "shark"]:
        if absent_cls not in detected_names:
            assert absent_cls not in su["overall_description"].lower()

    for item in rec["items"]:
        assert 0.0 <= item["confidence"] <= 1.0
        assert item["bbox"]["x2"] >= item["bbox"]["x1"]
        assert item["bbox"]["y2"] >= item["bbox"]["y1"]
        assert item["measurements"]["area_px2"] >= 0.0

    # History retrieval
    hist_detail = test_client.get(f"/api/history/{record_id}")
    assert hist_detail.status_code == 200
    assert hist_detail.json()["id"] == record_id

    # Analytics reflects persisted record
    analytics = test_client.get("/api/analytics").json()
    assert analytics["total_records"] >= 1
    assert analytics["images_processed"] >= 1

    # Spatial analysis
    spatial = test_client.get(f"/api/analytics/spatial/{record_id}")
    assert spatial.status_code == 200
    assert len(spatial.json()["zone_grid"]) == 9

    # CSV and JSON exports + HTML report
    csv_res = test_client.get(f"/api/export/{record_id}/csv")
    assert csv_res.status_code == 200
    assert "record_id,media_filename" in csv_res.text

    json_res = test_client.get(f"/api/export/{record_id}/json")
    assert json_res.status_code == 200
    assert json_res.json()["id"] == record_id

    rep_res = test_client.get(f"/api/reports/generate?format=html&record_id={record_id}")
    assert rep_res.status_code == 200
    assert "AquaVision AI" in rep_res.text

    # Delete record & verify removal
    del_res = test_client.delete(f"/api/history/{record_id}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True
    assert test_client.get(f"/api/history/{record_id}").status_code == 404


def test_image_edge_cases_blurry_lowres_large_and_summary(test_client):
    import cv2

    model_info = test_client.get("/api/model").json()
    if not model_info["loaded"]:
        return

    # 1. Blurry image (640x480)
    raw = np.full((480, 640, 3), (120, 75, 18), dtype=np.uint8)
    cv2.circle(raw, (300, 240), 50, (200, 140, 50), -1)
    blur = cv2.GaussianBlur(raw, (25, 25), 8.0)
    _, blur_buf = cv2.imencode(".jpg", blur)

    # 2. Low-resolution valid image (48x48)
    low = np.full((48, 48, 3), (105, 65, 14), dtype=np.uint8)
    _, low_buf = cv2.imencode(".png", low)

    # 3. Large high-res image (2400x1600)
    large = np.full((1600, 2400, 3), (95, 58, 12), dtype=np.uint8)
    _, large_buf = cv2.imencode(".jpg", large)

    for fname, payload, mime in [
        ("blurry_scene.jpg", blur_buf.tobytes(), "image/jpeg"),
        ("lowres_scene.png", low_buf.tobytes(), "image/png"),
        ("large_scene.jpg", large_buf.tobytes(), "image/jpeg"),
    ]:
        res = test_client.post(
            "/api/detect/image",
            files={"file": (fname, payload, mime)},
            data={"confidence": "0.25", "force_reanalyze": "true"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["scene_summary"].startswith("Analysis")
        assert body["scene_understanding"] is not None
        assert body["device"] in {"cpu", "cuda:0"}
        w, h = body["width_px"], body["height_px"]
        for item in body["items"]:
            assert 0 <= item["bbox"]["x1"] <= item["bbox"]["x2"] <= w
            assert 0 <= item["bbox"]["y1"] <= item["bbox"]["y2"] <= h
            assert item["measurements"]["physical_size_status"] == "Real-world size unavailable — image calibration required."
        test_client.delete(f"/api/history/{body['id']}")


def test_video_and_batch_detection_e2e(test_client, tmp_path):
    import time
    import cv2

    model_info = test_client.get("/api/model").json()
    if not model_info["loaded"]:
        return

    # 1. Batch upload (1 valid + 1 invalid)
    valid_img = _create_underwater_test_image()
    batch_res = test_client.post(
        "/api/detect/batch",
        files=[
            ("files", ("batch_one.jpg", valid_img, "image/jpeg")),
            ("files", ("bad_file.txt", b"invalid", "text/plain")),
        ],
        data={"confidence": "0.25"},
    )
    assert batch_res.status_code == 200
    batch_data = batch_res.json()
    assert batch_data["total_files"] == 2
    assert batch_data["succeeded"] == 1
    assert batch_data["failed"] == 1
    batch_rec_id = batch_data["results"][0]["record_id"]
    test_client.delete(f"/api/history/{batch_rec_id}")

    # 2. Video upload -> poll -> verify output -> delete
    vid_path = tmp_path / "sample_underwater.mp4"
    writer = cv2.VideoWriter(str(vid_path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (320, 240))
    frame = np.full((240, 320, 3), (110, 65, 12), dtype=np.uint8)
    for _ in range(6):
        writer.write(frame)
    writer.release()

    with vid_path.open("rb") as f:
        vid_res = test_client.post(
            "/api/detect/video",
            files={"file": ("sample_underwater.mp4", f.read(), "video/mp4")},
            data={"confidence": "0.25", "frame_stride": "2"},
        )
    assert vid_res.status_code == 200
    job_id = vid_res.json()["job_id"]

    final_status = None
    for _ in range(40):
        poll = test_client.get(f"/api/detect/video/{job_id}")
        assert poll.status_code == 200
        final_status = poll.json()
        if final_status["status"] in {"completed", "failed"}:
            break
        time.sleep(0.5)

    assert final_status is not None
    assert final_status["status"] == "completed", final_status.get("error")
    vid_rec = final_status["result"]
    assert vid_rec["media_type"] == "video"
    assert vid_rec["video_total_frames"] == 6
    assert vid_rec["processed_url"] is not None
    assert "tracks" in vid_rec
    assert "video_analytics" in vid_rec
    assert vid_rec["video_analytics"]["total_frame_detections"] == vid_rec["total_detections"]

    # Verify tracking CSV export & summary JSON export
    tracks_csv = test_client.get(f"/api/export/{vid_rec['id']}/tracks/csv")
    assert tracks_csv.status_code == 200
    assert "track_id,class_id,class_name" in tracks_csv.text

    summary_json = test_client.get(f"/api/export/{vid_rec['id']}/json")
    assert summary_json.status_code == 200
    assert summary_json.json()["id"] == vid_rec["id"]

    test_client.delete(f"/api/history/{vid_rec['id']}")


def test_tracker_with_moving_and_occluded_objects():
    from app.services.model_adapter import RawDetection
    from app.services.tracker import UnderwaterMultiObjectTracker

    tracker = UnderwaterMultiObjectTracker(iou_threshold=0.25, high_conf_threshold=0.40, max_missed=2, frame_width=640, frame_height=480)

    # Frame 0: moving fish at x=100..180
    ids0 = tracker.update(
        [RawDetection(class_id=4, class_name="fish", category="Marine Life", confidence=0.82, x1=100, y1=200, x2=180, y2=250)],
        frame_idx=0,
        timestamp_sec=0.0,
    )
    assert len(ids0) == 1
    tid = ids0[0]

    # Frame 1: occluded/low-conf detection shifted right x=120..200
    ids1 = tracker.update(
        [RawDetection(class_id=4, class_name="fish", category="Marine Life", confidence=0.30, x1=120, y1=200, x2=200, y2=250)],
        frame_idx=1,
        timestamp_sec=0.2,
    )
    assert ids1[0] == tid

    # Frame 2: missing detection (temporary occlusion)
    tracker.update([], frame_idx=2, timestamp_sec=0.4)

    # Frame 3: reappears shifted right x=155..235
    ids3 = tracker.update(
        [RawDetection(class_id=4, class_name="fish", category="Marine Life", confidence=0.85, x1=155, y1=202, x2=235, y2=252)],
        frame_idx=3,
        timestamp_sec=0.6,
    )
    assert ids3[0] == tid

    summaries = tracker.build_summaries()
    assert len(summaries) == 1
    assert summaries[0].frame_appearances == 3
    assert summaries[0].duration_sec == 0.6
    assert "Right" in summaries[0].movement_direction


def test_scene_understanding_changes_with_detections():
    from app.db.models import DetectionItem, DetectionRecord
    from app.services.scene_spatial import build_scene_understanding

    rec_empty = DetectionRecord(
        id="r1",
        media_filename="empty_water.jpg",
        media_type="image",
        model_name="MBARI YOLOv8x",
        model_version="v1",
        confidence_threshold=0.25,
        width_px=640,
        height_px=480,
        total_detections=0,
        class_counts={},
        category_counts={},
        scene_metrics={"water_color_cast": "Deep Blue Cast", "visibility_index": 52.0, "brightness_mean": 90.0, "contrast_rms": 32.0, "sharpness_laplacian": 120.0, "red_channel_attenuation": 0.45},
        original_file_path="uploads/images/empty.jpg",
        items=[],
        tracks=[],
    )
    su_empty = build_scene_understanding(rec_empty)
    assert "no supported underwater objects" in su_empty.overall_description.lower()
    assert "fish" not in su_empty.overall_description.lower()

    rec_fish = DetectionRecord(
        id="r2",
        media_filename="fish_and_trash.jpg",
        media_type="image",
        model_name="MBARI YOLOv8x",
        model_version="v1",
        confidence_threshold=0.25,
        width_px=640,
        height_px=480,
        total_detections=2,
        class_counts={"fish": 1, "trash": 1},
        category_counts={"Marine Life": 1, "Waste & Pollution": 1},
        scene_metrics={"water_color_cast": "Greenish / Coastal Cast", "visibility_index": 64.0, "brightness_mean": 110.0, "contrast_rms": 41.0, "sharpness_laplacian": 200.0, "red_channel_attenuation": 0.35},
        original_file_path="uploads/images/fish.jpg",
        items=[
            DetectionItem(frame_index=0, class_id=4, class_name="fish", category="Marine Life", confidence=0.88, x1=280, y1=200, x2=360, y2=260, pixel_width=80, pixel_height=60, pixel_area=4800, frame_coverage_pct=1.56, center_x=320, center_y=230),
            DetectionItem(frame_index=0, class_id=0, class_name="trash", category="Waste & Pollution", confidence=0.72, x1=40, y1=360, x2=140, y2=440, pixel_width=100, pixel_height=80, pixel_area=8000, frame_coverage_pct=2.60, center_x=90, center_y=400),
        ],
        tracks=[],
    )
    su_fish = build_scene_understanding(rec_fish)
    assert "1 fish" in su_fish.overall_description
    assert "1 trash" in su_fish.overall_description
    assert "Mid-Center" in su_fish.overall_description
    assert "Lower-Left" in su_fish.overall_description
    assert "jellyfish" not in su_fish.overall_description.lower()
    assert "scuba diver" not in su_fish.overall_description.lower()


def test_spatial_analysis_regions_heatmap_and_filtering():
    from app.db.models import DetectionItem, DetectionRecord
    from app.services.scene_spatial import compute_spatial_analysis, render_spatial_heatmap_png

    rec = DetectionRecord(
        id="sp1",
        media_filename="spatial_probe.jpg",
        media_type="image",
        model_name="MBARI YOLOv8x",
        model_version="v1",
        confidence_threshold=0.25,
        width_px=900,
        height_px=600,
        total_detections=3,
        class_counts={"fish": 2, "trash": 1},
        category_counts={"Marine Life": 2, "Waste & Pollution": 1},
        original_file_path="",
        items=[
            # Top-left: (100, 100)
            DetectionItem(id=1, frame_index=0, class_id=4, class_name="fish", category="Marine Life", confidence=0.90, x1=50, y1=50, x2=150, y2=150, pixel_width=100, pixel_height=100, pixel_area=10000, frame_coverage_pct=1.85, center_x=100, center_y=100),
            # Center: (450, 300)
            DetectionItem(id=2, frame_index=0, class_id=4, class_name="fish", category="Marine Life", confidence=0.80, x1=400, y1=250, x2=500, y2=350, pixel_width=100, pixel_height=100, pixel_area=10000, frame_coverage_pct=1.85, center_x=450, center_y=300),
            # Bottom-right: (800, 520)
            DetectionItem(id=3, frame_index=0, class_id=0, class_name="trash", category="Waste & Pollution", confidence=0.45, x1=750, y1=480, x2=850, y2=560, pixel_width=100, pixel_height=80, pixel_area=8000, frame_coverage_pct=1.48, center_x=800, center_y=520),
        ],
        tracks=[],
    )

    sp3 = compute_spatial_analysis(rec, grid_size=3)
    assert len(sp3.zone_grid) == 9
    by_label = {c.zone_label: c.detection_count for c in sp3.zone_grid}
    assert by_label["Top-left"] == 1
    assert by_label["Center"] == 1
    assert by_label["Bottom-right"] == 1
    assert sp3.spatial_summary.most_waste_region == "Bottom-right"
    assert abs(sp3.points[1].norm_center_x - 0.5) < 0.01
    assert abs(sp3.points[1].norm_center_y - 0.5) < 0.01

    # 4x4 grid + filtering
    sp4 = compute_spatial_analysis(rec, grid_size=4, class_name="fish", min_confidence=0.85)
    assert len(sp4.zone_grid) == 16
    assert sp4.filtered_detections == 1
    assert sp4.points[0].assigned_region == "R1-C1"

    # Heatmap PNG generation
    png = render_spatial_heatmap_png(rec)
    assert png.startswith(b"\x89PNG")


def test_waste_intelligence_with_and_without_waste():
    from app.db.models import DetectionItem, DetectionRecord
    from app.services.analytics_service import compute_waste_record_detail

    rec_clean = DetectionRecord(
        id="w_clean",
        media_filename="clean_fish.jpg",
        media_type="image",
        model_name="MBARI YOLOv8x",
        model_version="v1",
        confidence_threshold=0.25,
        width_px=640,
        height_px=480,
        total_detections=1,
        class_counts={"fish": 1},
        category_counts={"Marine Life": 1},
        original_file_path="uploads/images/clean.jpg",
        items=[
            DetectionItem(id=1, frame_index=0, class_id=4, class_name="fish", category="Marine Life", confidence=0.85, x1=200, y1=180, x2=320, y2=260, pixel_width=120, pixel_height=80, pixel_area=9600, frame_coverage_pct=3.125, center_x=260, center_y=220),
        ],
        tracks=[],
    )
    clean_detail = compute_waste_record_detail(rec_clean)
    assert clean_detail.total_waste_detections == 0
    assert "No supported waste objects" in clean_detail.waste_summary
    assert clean_detail.experimental_indicator.score == 0.0

    rec_waste = DetectionRecord(
        id="w_trash",
        media_filename="debris_reef.jpg",
        media_type="image",
        model_name="MBARI YOLOv8x",
        model_version="v1",
        confidence_threshold=0.25,
        width_px=640,
        height_px=480,
        total_detections=3,
        class_counts={"trash": 2, "fish": 1},
        category_counts={"Waste & Pollution": 2, "Marine Life": 1},
        original_file_path="uploads/images/debris.jpg",
        items=[
            DetectionItem(id=1, frame_index=0, class_id=0, class_name="trash", category="Waste & Pollution", confidence=0.78, x1=40, y1=320, x2=140, y2=420, pixel_width=100, pixel_height=100, pixel_area=10000, frame_coverage_pct=3.255, center_x=90, center_y=370),
            DetectionItem(id=2, frame_index=0, class_id=0, class_name="trash", category="Waste & Pollution", confidence=0.64, x1=400, y1=340, x2=520, y2=440, pixel_width=120, pixel_height=100, pixel_area=12000, frame_coverage_pct=3.906, center_x=460, center_y=390),
            DetectionItem(id=3, frame_index=0, class_id=4, class_name="fish", category="Marine Life", confidence=0.90, x1=250, y1=120, x2=350, y2=180, pixel_width=100, pixel_height=60, pixel_area=6000, frame_coverage_pct=1.953, center_x=300, center_y=150),
        ],
        tracks=[],
    )
    waste_detail = compute_waste_record_detail(rec_waste)
    assert waste_detail.total_waste_detections == 2
    assert waste_detail.waste_class_counts == {"trash": 2}
    assert waste_detail.total_waste_area_px2 == 22000.0
    assert "2 trash" in waste_detail.waste_summary
    assert "Experimental AquaVision Waste Indicator" in waste_detail.experimental_indicator.label
    assert waste_detail.experimental_indicator.score > 0.0


def test_image_comparison_e2e_and_alignment(test_client):
    model_info = test_client.get("/api/model").json()
    if not model_info["loaded"]:
        return

    img_a = _create_underwater_test_image()
    im_b = Image.new("RGB", (640, 480), color=(20, 95, 78))
    buf_b = io.BytesIO()
    im_b.save(buf_b, format="PNG")
    img_b = buf_b.getvalue()

    res = test_client.post(
        "/api/compare/analyze",
        files=[
            ("file_a", ("compare_a.jpg", img_a, "image/jpeg")),
            ("file_b", ("compare_b.png", img_b, "image/png")),
        ],
        data={"confidence": "0.25", "attempt_alignment": "true"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["total_delta"] == body["total_b"] - body["total_a"]
    assert body["alignment"]["requested"] is True
    assert body["alignment"]["status"] in {"aligned", "skipped_unrelated", "failed"}
    assert "confirmed_environmental_note" in body

    rec_a_id = body["record_a"]["id"]
    rec_b_id = body["record_b"]["id"]

    # Stored records compare + CSV + HTML report
    stored_cmp = test_client.get(f"/api/compare/records?record_a_id={rec_a_id}&record_b_id={rec_b_id}")
    assert stored_cmp.status_code == 200

    csv_res = test_client.get(f"/api/compare/export/csv?record_a_id={rec_a_id}&record_b_id={rec_b_id}")
    assert csv_res.status_code == 200
    assert "class_name,count_a,count_b" in csv_res.text

    rep_res = test_client.get(f"/api/compare/export/report?record_a_id={rec_a_id}&record_b_id={rec_b_id}")
    assert rep_res.status_code == 200
    assert "Image Comparison" in rep_res.text

    # Cleanup
    test_client.delete(f"/api/history/{rec_a_id}")
    if rec_b_id != rec_a_id:
        test_client.delete(f"/api/history/{rec_b_id}")


def test_queued_batch_processing_dedup_cancel_retry_and_exports(test_client):
    import time
    import zipfile

    model_info = test_client.get("/api/model").json()
    if not model_info["loaded"]:
        return

    img_obj = _create_underwater_test_image()
    img_blank = Image.new("RGB", (320, 240), color=(8, 60, 95))
    blank_buf = io.BytesIO()
    img_blank.save(blank_buf, format="PNG")
    blank_bytes = blank_buf.getvalue()

    # Corrupted JPEG (passes magic byte header check, fails OpenCV decode gracefully)
    corrupted_jpg = b"\xff\xd8\xff\xe0" + b"\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00CORRUPTED"

    req_token = f"pytest-batch-{int(time.time() * 1000)}"
    res = test_client.post(
        "/api/batches",
        files=[
            ("files", ("valid_scene_1.jpg", img_obj, "image/jpeg")),
            ("files", ("valid_scene_1_repeat.jpg", img_obj, "image/jpeg")),  # repeated identical image
            ("files", ("blank_ocean.png", blank_bytes, "image/png")),
            ("files", ("invalid_ext.txt", b"not an image", "text/plain")),
            ("files", ("corrupted_payload.jpg", corrupted_jpg, "image/jpeg")),
        ],
        data={
            "confidence": "0.25",
            "iou": "0.45",
            "enhance": "false",
            "batch_name": "PyTest Full Batch",
            "client_request_id": req_token,
        },
    )
    assert res.status_code == 200
    created = res.json()
    batch_id = created["id"]

    # Duplicate submission with same client_request_id must return same batch
    dup_submit = test_client.post(
        "/api/batches",
        files=[("files", ("valid_scene_1.jpg", img_obj, "image/jpeg"))],
        data={"client_request_id": req_token},
    )
    assert dup_submit.status_code == 200
    assert dup_submit.json()["id"] == batch_id

    # Poll until terminal status
    final = None
    for _ in range(80):
        poll = test_client.get(f"/api/batches/{batch_id}")
        assert poll.status_code == 200
        final = poll.json()
        if final["status"] in {"completed", "partial_failed", "failed", "cancelled"}:
            break
        time.sleep(0.25)

    assert final is not None
    assert final["status"] == "partial_failed"
    assert final["stats"]["total_images"] == 5
    assert final["stats"]["successful_images"] == 3
    assert final["stats"]["failed_images"] == 2
    assert final["progress_pct"] == 100.0

    # Verify repeated image reused the batch's DetectionRecord instead of duplicating DB rows
    items = final["items"]
    assert items[0]["status"] == "completed"
    assert items[1]["status"] == "completed"
    assert items[1]["duplicate_of_record"] is True
    assert items[1]["record_id"] == items[0]["record_id"]
    assert items[2]["status"] == "completed"
    assert items[3]["status"] == "failed"
    assert items[4]["status"] == "failed"

    # Verify history separation & batch session listing
    batches_list = test_client.get("/api/batches").json()
    assert any(b["id"] == batch_id for b in batches_list)
    batch_hist = test_client.get("/api/history?session_scope=batch").json()
    assert any(r["batch_id"] == batch_id for r in batch_hist["records"])

    # Verify batch CSV & ZIP exports
    csv_res = test_client.get(f"/api/batches/{batch_id}/export/csv")
    assert csv_res.status_code == 200
    assert "batch_id,batch_name,batch_status" in csv_res.text

    zip_res = test_client.get(f"/api/batches/{batch_id}/export/zip")
    assert zip_res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zip_res.content), "r") as zf:
        names = set(zf.namelist())
        assert "batch_summary.csv" in names
        assert "batch_report.html" in names
        assert "batch_summary.json" in names
        assert any(n.startswith("annotated_images/") for n in names)
        assert any(n.startswith("csv_inventories/") for n in names)

    # Verify cancel + retry flow on a multi-image batch
    res2 = test_client.post(
        "/api/batches",
        files=[
            ("files", ("cancel_1.png", blank_bytes, "image/png")),
            ("files", ("cancel_2.png", blank_bytes, "image/png")),
            ("files", ("cancel_3.png", blank_bytes, "image/png")),
        ],
        data={"confidence": "0.25", "batch_name": "PyTest CancelRetry Batch"},
    )
    assert res2.status_code == 200
    b2_id = res2.json()["id"]
    cancel_res = test_client.post(f"/api/batches/{b2_id}/cancel")
    assert cancel_res.status_code == 200
    # Wait for worker to settle
    for _ in range(40):
        st = test_client.get(f"/api/batches/{b2_id}").json()
        if st["status"] not in {"pending", "processing"}:
            break
        time.sleep(0.2)

    st_after_cancel = test_client.get(f"/api/batches/{b2_id}").json()
    if st_after_cancel["stats"]["cancelled_images"] > 0:
        retry_res = test_client.post(f"/api/batches/{b2_id}/retry")
        assert retry_res.status_code == 200
        for _ in range(40):
            st2 = test_client.get(f"/api/batches/{b2_id}").json()
            if st2["status"] not in {"pending", "processing"}:
                break
            time.sleep(0.2)
        assert st2["status"] == "completed"
        assert st2["stats"]["successful_images"] == 3

    # Cleanup both batches
    assert test_client.delete(f"/api/batches/{batch_id}").status_code == 200
    assert test_client.delete(f"/api/batches/{b2_id}").status_code == 200
    assert test_client.get(f"/api/batches/{batch_id}").status_code == 404


def test_analytics_filters_empty_populated_deletions_and_exports(test_client, tmp_path):
    from datetime import datetime, timezone

    # 1. Baseline check & impossible future date range -> 0 results cleanly
    future_empty = test_client.get("/api/analytics?start_date=2099-01-01&end_date=2099-01-02")
    assert future_empty.status_code == 200
    f_body = future_empty.json()
    assert f_body["total_records"] == 0
    assert f_body["total_detections"] == 0
    assert f_body["total_waste_detections"] == 0
    assert f_body["estimated_tracked_objects"] == 0

    model_info = test_client.get("/api/model").json()
    if not model_info["loaded"]:
        return

    baseline = test_client.get("/api/analytics").json()
    base_records = baseline["total_records"]
    base_images = baseline["images_processed"]
    base_videos = baseline["videos_processed"]
    base_detections = baseline["total_detections"]

    # 2. Run real image detection
    img_bytes = _create_underwater_test_image()
    img_res = test_client.post(
        "/api/detect/image",
        files={"file": ("analytics_probe.jpg", img_bytes, "image/jpeg")},
        data={"confidence": "0.25", "force_reanalyze": "true"},
    )
    assert img_res.status_code == 200
    img_rec = img_res.json()
    img_id = img_rec["id"]

    # 3. Run real video detection (populates video comparison & tracking metrics)
    import cv2
    import time

    vid_path = tmp_path / "analytics_clip.mp4"
    writer = cv2.VideoWriter(str(vid_path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (320, 240))
    frame = np.full((240, 320, 3), (105, 65, 14), dtype=np.uint8)
    for _ in range(4):
        writer.write(frame)
    writer.release()

    vid_post = test_client.post(
        "/api/detect/video",
        files={"file": ("analytics_clip.mp4", vid_path.read_bytes(), "video/mp4")},
        data={"confidence": "0.25", "frame_stride": "2"},
    )
    assert vid_post.status_code == 200
    vid_job_id = vid_post.json()["job_id"]
    vid_rec = None
    for _ in range(40):
        poll = test_client.get(f"/api/detect/video/{vid_job_id}").json()
        if poll["status"] in {"completed", "failed"}:
            vid_rec = poll.get("result")
            break
        time.sleep(0.25)
    assert vid_rec is not None
    vid_id = vid_rec["id"]

    # 4. Verify analytics matches newly added records directly
    updated = test_client.get("/api/analytics").json()
    assert updated["total_records"] == base_records + 2
    assert updated["images_processed"] == base_images + 1
    assert updated["videos_processed"] == base_videos + 1
    assert updated["total_detections"] == base_detections + img_rec["total_detections"] + vid_rec["total_detections"]

    # 5. Filter by session ID, media_type, today's date range, confidence range, and pagination
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    by_rec = test_client.get(f"/api/analytics?record_id={img_id}&start_date={today_str}&end_date={today_str}").json()
    assert by_rec["total_records"] == 1
    assert by_rec["images_processed"] == 1
    assert by_rec["videos_processed"] == 0
    assert by_rec["total_detections"] == img_rec["total_detections"]

    vid_only = test_client.get("/api/analytics?media_type=video").json()
    assert vid_only["images_processed"] == 0
    assert vid_only["videos_processed"] >= 1

    # Impossible confidence band
    zero_conf = test_client.get(f"/api/analytics?record_id={img_id}&min_confidence=0.99&max_confidence=1.0").json()
    assert zero_conf["total_detections"] == 0

    # 6. Verify filtered CSV & PDF exports
    csv_exp = test_client.get(f"/api/analytics/export/csv?record_id={img_id}")
    assert csv_exp.status_code == 200
    assert "KPI,Total Analysis Sessions,1" in csv_exp.text

    pdf_exp = test_client.get(f"/api/analytics/export/pdf?record_id={img_id}")
    assert pdf_exp.status_code == 200
    assert pdf_exp.headers["content-type"].startswith("application/pdf")
    assert pdf_exp.content.startswith(b"%PDF-")

    # 7. Delete created records and confirm analytics returns to baseline
    assert test_client.delete(f"/api/history/{img_id}").status_code == 200
    assert test_client.delete(f"/api/history/{vid_id}").status_code == 200

    restored = test_client.get("/api/analytics").json()
    assert restored["total_records"] == base_records
    assert restored["images_processed"] == base_images
    assert restored["videos_processed"] == base_videos
    assert restored["total_detections"] == base_detections


def test_persistent_history_filters_sorting_bulk_delete_and_persistence(test_client):
    from pathlib import Path
    from app.core.config import STORAGE_DIR, UPLOADS_IMAGES_DIR
    from app.db.database import SessionLocal
    from app.db.models import DetectionRecord

    model_info = test_client.get("/api/model").json()
    if not model_info["loaded"]:
        return

    base_analytics = test_client.get("/api/analytics").json()

    # Create 3 distinct images so they get distinct filenames & hashes
    records_created = []
    for idx, fname in enumerate(["alpha_reef.jpg", "beta_coral.jpg", "gamma_zone.jpg"]):
        img = Image.new("RGB", (360 + idx * 20, 280), color=(15 + idx * 10, 75, 115))
        draw = ImageDraw.Draw(img)
        draw.ellipse([100, 100, 220, 190], fill=(210 - idx * 20, 140, 70))
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        res = test_client.post(
            "/api/detect/image",
            files={"file": (fname, buf.getvalue(), "image/jpeg")},
            data={"confidence": "0.25", "enhance": "true" if idx == 1 else "false", "force_reanalyze": "true"},
        )
        assert res.status_code == 200
        records_created.append(res.json())

    id_alpha, id_beta, id_gamma = [r["id"] for r in records_created]

    # 1. Fresh DB session persistence check (simulates app restart reading SQLite directly)
    fresh_db = SessionLocal()
    try:
        persisted_count = fresh_db.query(DetectionRecord).filter(DetectionRecord.id.in_([id_alpha, id_beta, id_gamma])).count()
        assert persisted_count == 3
    finally:
        fresh_db.close()

    # 2. Search, status filter, sorting, and pagination
    s_beta = test_client.get("/api/history?search=beta_coral").json()
    assert s_beta["total"] >= 1
    assert any(r["id"] == id_beta for r in s_beta["records"])

    s_enh = test_client.get("/api/history?status=enhanced&search=beta_coral").json()
    assert s_enh["total"] >= 1
    assert all(r["enhanced_applied"] is True for r in s_enh["records"])

    sorted_asc = test_client.get("/api/history?sort_by=filename&sort_order=asc&limit=2&offset=0").json()
    assert len(sorted_asc["records"]) <= 2
    assert "filter_options" in sorted_asc

    # 3. View details returns saved analysis without changing runtime or exposing OS paths
    detail = test_client.get(f"/api/history/{id_alpha}").json()
    assert detail["id"] == id_alpha
    assert detail["original_url"].startswith("/media/")
    assert "Users" not in detail["original_url"]

    # 4. Single delete with delete_media=false preserves disk file, then cleanup-temp removes orphan safely
    orig_rel = detail["original_url"].replace("/media/", "", 1)
    orig_disk = STORAGE_DIR / orig_rel
    assert orig_disk.exists()

    del_keep = test_client.delete(f"/api/history/{id_alpha}?delete_media=false")
    assert del_keep.status_code == 200
    assert del_keep.json()["media_files_removed"] == 0
    assert orig_disk.exists()

    # Create a stale temp file inside UPLOADS_IMAGES_DIR and run cleanup-temp
    orphan_tmp = UPLOADS_IMAGES_DIR / "stale_orphan_test.jpg"
    orphan_tmp.write_bytes(b"temp")
    clean_res = test_client.post("/api/history/maintenance/cleanup-temp")
    assert clean_res.status_code == 200
    assert clean_res.json()["orphaned_files_removed"] >= 1
    assert not orphan_tmp.exists()
    assert not orig_disk.exists()

    # 5. Bulk delete remaining 2 records with delete_media=true
    bulk_res = test_client.post(
        "/api/history/bulk-delete",
        json={"record_ids": [id_beta, id_gamma], "delete_media": True},
    )
    assert bulk_res.status_code == 200
    assert bulk_res.json()["deleted_count"] == 2
    assert bulk_res.json()["media_files_removed"] >= 2

    # 6. Verify analytics reflects full deletion back to baseline
    after_analytics = test_client.get("/api/analytics").json()
    assert after_analytics["total_records"] == base_analytics["total_records"]
    assert after_analytics["total_detections"] == base_analytics["total_detections"]


def test_professional_report_center_all_types_pdf_csv_media_zip(test_client, tmp_path):
    import time
    import zipfile
    import cv2

    model_info = test_client.get("/api/model").json()
    if not model_info["loaded"]:
        return

    # 1. Seed real image (+ enhancement), video, and batch records
    img_bytes = _create_underwater_test_image()
    img_res = test_client.post(
        "/api/detect/image",
        files={"file": ("report_reef.jpg", img_bytes, "image/jpeg")},
        data={"confidence": "0.25", "force_reanalyze": "true"},
    )
    assert img_res.status_code == 200
    img_rec = img_res.json()
    img_id = img_rec["id"]

    # Create a matching EnhancementRecord for enhanced image export verification
    enh_res = test_client.post(
        "/api/enhance",
        data={
            "original_rel_path": img_rec["original_url"].replace("/media/", "", 1),
            "preset_name": "Natural",
            "save_record": "true",
        },
    )
    assert enh_res.status_code == 200

    # Video record
    vid_path = tmp_path / "report_clip.mp4"
    writer = cv2.VideoWriter(str(vid_path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (320, 240))
    frame = np.full((240, 320, 3), (100, 62, 14), dtype=np.uint8)
    for _ in range(4):
        writer.write(frame)
    writer.release()

    vid_post = test_client.post(
        "/api/detect/video",
        files={"file": ("report_clip.mp4", vid_path.read_bytes(), "video/mp4")},
        data={"confidence": "0.25", "frame_stride": "2"},
    )
    assert vid_post.status_code == 200
    vid_job = vid_post.json()["job_id"]
    vid_rec = None
    for _ in range(40):
        st = test_client.get(f"/api/detect/video/{vid_job}").json()
        if st["status"] in {"completed", "failed"}:
            vid_rec = st.get("result")
            break
        time.sleep(0.25)
    assert vid_rec is not None
    vid_id = vid_rec["id"]

    # Batch record
    b_res = test_client.post(
        "/api/batches",
        files=[("files", ("report_batch_img.jpg", img_bytes, "image/jpeg"))],
        data={"confidence": "0.25", "batch_name": "Report Batch Survey"},
    )
    assert b_res.status_code == 200
    batch_id = b_res.json()["id"]
    for _ in range(40):
        b_st = test_client.get(f"/api/batches/{batch_id}").json()
        if b_st["status"] in {"completed", "partial_failed", "failed", "cancelled"}:
            break
        time.sleep(0.25)

    # 2. Generate and verify ALL 6 report types
    payloads = [
        {"report_type": "single_image", "record_id": img_id},
        {"report_type": "video", "record_id": vid_id},
        {"report_type": "batch", "batch_id": batch_id},
        {"report_type": "comparison", "record_a_id": img_id, "record_b_id": img_id},
        {"report_type": "waste", "record_id": img_id},
        {"report_type": "waste"},
        {"report_type": "analytics"},
    ]

    created_report_ids = []
    for p in payloads:
        rep = test_client.post("/api/reports/create", json=p)
        assert rep.status_code == 200, f"Failed creating report {p}: {rep.text}"
        body = rep.json()
        created_report_ids.append(body["id"])
        assert body["total_detections"] >= 0
        assert len(body["available_exports"]) >= 2

        # Verify PDF download is valid binary PDF
        pdf_res = test_client.get(body["pdf_url"])
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"].startswith("application/pdf")
        assert pdf_res.content.startswith(b"%PDF-")
        assert len(pdf_res.content) > 1500

        # Verify ZIP package contains PDF + JSON metadata + data CSVs
        zip_res = test_client.get(body["zip_url"])
        assert zip_res.status_code == 200
        with zipfile.ZipFile(io.BytesIO(zip_res.content), "r") as zf:
            names = set(zf.namelist())
            assert "report_metadata.json" in names
            assert any(n.endswith(".pdf") for n in names)

    # 3. Verify image & video media download endpoints
    for kind, expected_mime in [
        ("original", "image/"),
        ("annotated", "image/"),
        ("enhanced", "image/"),
        ("heatmap", "image/png"),
    ]:
        m_res = test_client.get(f"/api/export/{img_id}/media?kind={kind}")
        assert m_res.status_code == 200, f"Media kind={kind} failed: {m_res.text}"
        assert expected_mime in m_res.headers["content-type"]

    vid_dl = test_client.get(f"/api/export/{vid_id}/media?kind=processed_video")
    assert vid_dl.status_code == 200
    assert len(vid_dl.content) > 100

    # Global waste CSV
    gw_csv = test_client.get("/api/reports/export/waste/csv")
    assert gw_csv.status_code == 200
    assert "Total Waste Detections" in gw_csv.text

    # Error handling check on missing record
    bad_rep = test_client.post("/api/reports/create", json={"report_type": "single_image", "record_id": "nonexistent-id"})
    assert bad_rep.status_code == 404

    # 4. Verify report history listing & cleanup
    hist_list = test_client.get("/api/reports/history").json()
    for rid in created_report_ids:
        assert any(r["id"] == rid for r in hist_list)
        assert test_client.delete(f"/api/reports/history/{rid}").status_code == 200

    test_client.delete(f"/api/batches/{batch_id}")
    test_client.delete(f"/api/history/{img_id}")
    test_client.delete(f"/api/history/{vid_id}")


def test_confidence_threshold_image_quality_model_controls_and_settings(test_client):
    import cv2
    from app.db.database import SessionLocal
    from app.db.models import AppSettings

    # 1. Image quality warnings verification via /api/scene/analyze (low-res + blurry + dark + flat contrast)
    bad_img = np.full((120, 160, 3), (20, 18, 12), dtype=np.uint8)
    _, bad_buf = cv2.imencode(".png", bad_img)
    q_res = test_client.post(
        "/api/scene/analyze",
        files={"file": ("dark_lowres.png", bad_buf.tobytes(), "image/png")},
    )
    assert q_res.status_code == 200
    qm = q_res.json()
    assert qm["blur_score"] > 50.0
    assert qm["color_stats"]["mean_b"] == 20.0
    warnings_joined = " ".join(qm["quality_warnings"]).lower()
    assert "low resolution" in warnings_joined
    assert "blur" in warnings_joined
    assert "brightness" in warnings_joined
    assert "contrast" in warnings_joined

    # 2. Model controls, health check, reload & unsupported device / invalid weights checks
    m_status = test_client.get("/api/model").json()
    assert "preferred_device" in m_status
    assert "weights_exists" in m_status

    if not m_status["cuda_available"]:
        bad_dev = test_client.put("/api/settings", json={"preferred_device": "cuda:0"})
        assert bad_dev.status_code == 400
        assert "cuda" in bad_dev.json()["detail"].lower()

    bad_weights = test_client.put("/api/settings", json={"custom_weights_path": "nonexistent_weights.pt"})
    assert bad_weights.status_code == 400

    bad_ext = test_client.put("/api/settings", json={"custom_weights_path": "not_weights.txt"})
    assert bad_ext.status_code == 400

    bad_bands = test_client.put("/api/settings", json={"conf_medium_threshold": 0.80, "conf_high_threshold": 0.70})
    assert bad_bands.status_code == 400

    if m_status["loaded"]:
        hc = test_client.post("/api/model/health-check")
        assert hc.status_code == 200
        assert hc.json()["healthy"] is True
        assert hc.json()["latency_ms"] >= 0.0

        rel = test_client.post("/api/model/reload")
        assert rel.status_code == 200
        assert rel.json()["loaded"] is True

        # Verify confidence threshold monotonically controls inference detections
        img_bytes = _create_underwater_test_image()
        low_c = test_client.post(
            "/api/detect/image",
            files={"file": ("conf_probe.jpg", img_bytes, "image/jpeg")},
            data={"confidence": "0.10", "force_reanalyze": "true"},
        )
        high_c = test_client.post(
            "/api/detect/image",
            files={"file": ("conf_probe.jpg", img_bytes, "image/jpeg")},
            data={"confidence": "0.90", "force_reanalyze": "true"},
        )
        assert low_c.status_code == 200 and high_c.status_code == 200
        assert high_c.json()["total_detections"] <= low_c.json()["total_detections"]
        assert low_c.json()["confidence_threshold"] == 0.10
        assert high_c.json()["confidence_threshold"] == 0.90
        assert low_c.json()["scene_metrics"]["blur_score"] >= 0.0

        test_client.delete(f"/api/history/{low_c.json()['id']}")
        test_client.delete(f"/api/history/{high_c.json()['id']}")

    # 3. Settings persistence across fresh DB session + reset
    upd = test_client.put(
        "/api/settings",
        json={
            "confidence_threshold": 0.35,
            "conf_high_threshold": 0.80,
            "conf_medium_threshold": 0.50,
            "max_upload_mb": 120,
            "max_video_upload_mb": 300,
            "default_category_filters": ["Marine Life", "Waste & Pollution"],
            "ui_theme": "deep-teal",
            "animations_enabled": False,
            "reduced_motion": True,
            "default_export_format": "zip",
        },
    )
    assert upd.status_code == 200
    body = upd.json()
    assert body["ui_theme"] == "deep-teal"
    assert body["reduced_motion"] is True
    assert body["default_export_format"] == "zip"

    # Read from fresh SQLAlchemy SessionLocal
    db = SessionLocal()
    try:
        persisted = db.query(AppSettings).filter(AppSettings.id == 1).first()
        assert persisted is not None
        assert persisted.ui_theme == "deep-teal"
        assert persisted.max_video_upload_mb == 300
        assert persisted.reduced_motion is True
    finally:
        db.close()

    # Reset cleanly back to factory defaults
    rst = test_client.post("/api/settings/reset")
    assert rst.status_code == 200
    rst_body = rst.json()
    assert rst_body["confidence_threshold"] == 0.25
    assert rst_body["ui_theme"] == "abyss"
    assert rst_body["reduced_motion"] is False
    assert rst_body["default_export_format"] == "pdf"


def test_object_explorer_search_filters_sorting_and_csv_export(test_client):
    from urllib.parse import quote_plus
    from app.db.database import SessionLocal
    from app.db.models import DetectionItem, DetectionRecord

    model_info = test_client.get("/api/model").json()
    if not model_info["loaded"]:
        return

    # Clean up any prior failed test copy if present
    prior = test_client.get("/api/history?search=explorer_reef_target").json()
    for r in prior.get("records", []):
        test_client.delete(f"/api/history/{r['id']}")

    # Seed real image detection
    img_bytes = _create_underwater_test_image()
    res = test_client.post(
        "/api/detect/image",
        files={"file": ("explorer_reef_target.jpg", img_bytes, "image/jpeg")},
        data={"confidence": "0.15", "force_reanalyze": "true"},
    )
    assert res.status_code == 200
    rec_id = res.json()["id"]

    # If the synthetic graphic triggered <1 detections under active weights, inspect real stored detections only when present
    q_all = test_client.get("/api/explorer/detections?search=explorer_reef_target&sort_by=confidence&sort_order=desc").json()
    if q_all["total"] == 0:
        test_client.delete(f"/api/history/{rec_id}")
        return

    items = q_all["items"]
    if len(items) >= 2:
        assert items[0]["confidence"] >= items[-1]["confidence"]

    target_item = items[0]
    target_cat = target_item["category"]
    cov = target_item["measurements"]["frame_coverage_pct"]
    bucket = "small" if cov < 1.0 else ("medium" if cov <= 5.0 else "large")

    # 2. Filter by actual category & size_bucket present in real detection
    q_filtered = test_client.get(
        f"/api/explorer/detections?search=explorer_reef_target&category={quote_plus(target_cat)}&size_bucket={bucket}"
    ).json()
    assert q_filtered["total"] >= 1
    assert all(it["category"] == target_cat for it in q_filtered["items"])

    # 3. Sort by pixel area & position
    q_area = test_client.get("/api/explorer/detections?search=explorer_reef_target&sort_by=area&sort_order=asc").json()
    assert q_area["items"][0]["measurements"]["area_px2"] <= q_area["items"][-1]["measurements"]["area_px2"]

    q_pos = test_client.get("/api/explorer/detections?search=explorer_reef_target&sort_by=position&sort_order=asc").json()
    assert q_pos["total"] == q_all["total"]

    # 4. Filtered CSV export returns ONLY matching filtered rows
    csv_res = test_client.get(
        f"/api/explorer/export/csv?search=explorer_reef_target&category={quote_plus(target_cat)}&size_bucket={bucket}"
    )
    assert csv_res.status_code == 200
    lines = [ln for ln in csv_res.text.strip().splitlines() if ln]
    assert len(lines) == q_filtered["total"] + 1  # header + filtered rows only
    assert target_cat in csv_res.text

    # Cleanup
    assert test_client.delete(f"/api/history/{rec_id}").status_code == 200


def test_corrupted_video_rejected(test_client):
    res = test_client.post(
        "/api/detect/video",
        files={"file": ("broken.mp4", b"\x00\x00\x00\x18ftypmp42_CORRUPTED", "video/mp4")},
    )
    if res.status_code == 200:
        import time
        job_id = res.json()["job_id"]
        for _ in range(20):
            poll = test_client.get(f"/api/detect/video/{job_id}").json()
            if poll["status"] in {"failed", "completed"}:
                assert poll["status"] == "failed"
                break
            time.sleep(0.2)
