from __future__ import annotations

import io
from PIL import Image


def _make_fake_png_bytes(width: int = 320, height: int = 240) -> bytes:
    img = Image.new("RGB", (width, height), color=(14, 78, 122))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_invalid_image_extension_rejected(test_client):
    res = test_client.post(
        "/api/detect/image",
        files={"file": ("payload.txt", b"not an image", "text/plain")},
    )
    assert res.status_code == 400


def test_spoofed_image_magic_bytes_rejected(test_client):
    res = test_client.post(
        "/api/detect/image",
        files={"file": ("spoof.jpg", b"MZ\x90\x00not_a_real_jpeg_header", "image/jpeg")},
    )
    assert res.status_code == 400


def test_empty_file_rejected(test_client):
    res = test_client.post(
        "/api/detect/image",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert res.status_code == 400


def test_corrupted_and_too_small_images_rejected(test_client):
    # Valid JPEG magic bytes followed by corrupted payload
    corrupted = test_client.post(
        "/api/detect/image",
        files={"file": ("corrupt.jpg", b"\xff\xd8\xff\xe0\x00\x10JFIF_CORRUPTED_BYTES", "image/jpeg")},
    )
    assert corrupted.status_code in {400, 503}
    if corrupted.status_code != 503:
        assert corrupted.status_code == 400

    # Valid PNG that is smaller than 16x16 minimum
    tiny_png = _make_fake_png_bytes(width=8, height=8)
    tiny = test_client.post(
        "/api/detect/image",
        files={"file": ("tiny.png", tiny_png, "image/png")},
    )
    if tiny.status_code != 503:
        assert tiny.status_code == 400


def test_enhancement_and_scene_analysis_work_without_fake_detections(test_client):
    png_bytes = _make_fake_png_bytes()
    enh = test_client.post(
        "/api/enhance",
        files={"file": ("../../etc/sample_reef.png", png_bytes, "image/png")},
        data={
            "preset_name": "Low Visibility",
            "brightness": "12",
            "contrast": "1.2",
            "saturation": "1.15",
            "gamma": "0.85",
            "haze_removal": "0.4",
            "denoise_strength": "0.2",
            "sharpen_amount": "0.3",
            "intensity": "0.9",
            "save_record": "true",
        },
    )
    assert enh.status_code == 200
    body = enh.json()
    assert body["width_px"] == 320
    assert body["height_px"] == 240
    assert body["preset_name"] == "Low Visibility"
    assert body["saved"] is True
    assert body["enhancement_id"] is not None
    assert "before_metrics" in body and "after_metrics" in body
    assert body["enhanced_url"].startswith("/media/")
    assert body["original_url"] != body["enhanced_url"]

    # Saved enhancement history available
    hist = test_client.get("/api/enhance/history")
    assert hist.status_code == 200
    assert len(hist.json()["records"]) >= 1

    # Compare model detections on original vs enhanced (or 503 if model unavailable)
    cmp_res = test_client.post(
        "/api/enhance/compare-detect",
        data={
            "original_rel_path": body["original_rel_path"],
            "enhanced_rel_path": body["enhanced_rel_path"],
        },
    )
    model_info = test_client.get("/api/model").json()
    if model_info["loaded"]:
        assert cmp_res.status_code == 200
        cmp_body = cmp_res.json()
        assert "original" in cmp_body and "enhanced" in cmp_body
        assert "class_count_diffs" in cmp_body
    else:
        assert cmp_res.status_code == 503

    scene = test_client.post(
        "/api/scene/analyze",
        files={"file": ("sample_reef.png", png_bytes, "image/png")},
    )
    assert scene.status_code == 200
    assert scene.json()["width_px"] == 320
