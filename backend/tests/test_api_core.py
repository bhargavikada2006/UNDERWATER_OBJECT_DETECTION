from __future__ import annotations


def test_health_endpoint(test_client):
    res = test_client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["app_name"] == "AquaVision AI"
    assert body["database_connected"] is True
    assert body["model_status"] in {"ready", "unavailable", "error"}


def test_model_status_endpoint(test_client):
    res = test_client.get("/api/model")
    assert res.status_code == 200
    body = res.json()
    assert "supported_classes" in body
    assert "taxonomy_coverage" in body
    assert "catalog" in body
    assert len(body["catalog"]) >= 2


def test_settings_get_and_update(test_client):
    res = test_client.get("/api/settings")
    assert res.status_code == 200
    original = res.json()

    upd = test_client.put("/api/settings", json={"confidence_threshold": 0.35, "video_frame_stride": 4})
    assert upd.status_code == 200
    updated = upd.json()
    assert updated["confidence_threshold"] == 0.35
    assert updated["video_frame_stride"] == 4

    # Restore original settings
    test_client.put(
        "/api/settings",
        json={
            "confidence_threshold": original["confidence_threshold"],
            "video_frame_stride": original["video_frame_stride"],
        },
    )


def test_empty_or_current_analytics_and_history(test_client):
    hist = test_client.get("/api/history")
    assert hist.status_code == 200
    assert "records" in hist.json()

    analytics = test_client.get("/api/analytics")
    assert analytics.status_code == 200
    data = analytics.json()
    assert data["total_records"] >= 0
    assert data["total_detections"] >= 0


def test_hero_asset_status_endpoint(test_client):
    res = test_client.get("/api/assets/hero")
    assert res.status_code == 200
    body = res.json()
    assert "found" in body
    assert body["expected_path"] == "frontend/public/assets/underwater-hero-scene.jpg"
