from __future__ import annotations

from unittest.mock import patch

from app.services.aquasafe_service import (
    _build_zones,
    _is_valid_coord,
    get_aquasafe_hazards,
)


def test_coordinate_validation_filters_invalid_and_zero_coords():
    assert _is_valid_coord(17.69, 83.29) == (17.69, 83.29)
    assert _is_valid_coord(0, 0) is None
    assert _is_valid_coord(95.0, 80.0) is None
    assert _is_valid_coord(16.0, 200.0) is None
    assert _is_valid_coord("not-a-number", 80.0) is None
    assert _is_valid_coord(float("nan"), 80.0) is None


def test_unavailable_upstream_sources_never_inject_fake_markers(test_client):
    with (
        patch("app.services.aquasafe_service._http_get_json", side_effect=RuntimeError("Upstream unreachable")),
        patch("app.services.aquasafe_service._http_get_text", side_effect=RuntimeError("Upstream unreachable")),
    ):
        res = test_client.get("/api/aquasafe/hazards?region=andhra_pradesh&force_refresh=true")
        assert res.status_code == 200
        body = res.json()
        assert body["records"] == []
        assert body["summary"]["verified_hazard_records"] == 0
        # Center of unmonitored bbox is marked UNKNOWN / INSUFFICIENT DATA (yellow), never green
        assert body["summary"]["lower_documented_risk_areas"] == 0
        assert body["summary"]["unknown_insufficient_data_areas"] >= 1
        assert all(z["risk_level"] == "yellow" and z["risk_label"] == "UNKNOWN / INSUFFICIENT DATA" for z in body["zones"])
        assert any(s["status"] == "unavailable" for s in body["sources"])


def test_bbox_validation_rejects_malformed_input(test_client):
    bad = test_client.get("/api/aquasafe/hazards?bbox=bad,coords")
    assert bad.status_code == 400
    inverted = test_client.get("/api/aquasafe/hazards?bbox=90,10,80,20")
    assert inverted.status_code == 400


def test_zone_classification_distinguishes_red_green_and_unknown():
    from app.schemas.aquasafe import AquaSafeRecordOut

    # No records -> must produce yellow UNKNOWN zones, never green
    empty_zones = _build_zones([], 17.7, 83.3, "andhra_pradesh", (80.0, 14.0, 85.0, 19.0))
    assert len(empty_zones) >= 1
    assert all(z.risk_level == "yellow" and z.risk_label == "UNKNOWN / INSUFFICIENT DATA" for z in empty_zones)

    base = dict(
        source_record_id="x",
        category="microplastics",
        category_label="Microplastic Pollution",
        risk_score=10.0,
        risk_assessment_status="Surveyed",
        location_name="Sample Station",
        status_type="Scientific Survey",
        source_org="NOAA NCEI",
        dataset_name="Test",
        source_url="https://www.ncei.noaa.gov/",
        safety_precautions="Note",
        retrieved_at="2026-01-01T00:00:00Z",
    )
    green_rec = AquaSafeRecordOut(
        id="g1",
        hazard_name="Low Microplastic",
        risk_level="green",
        risk_label="Lower Documented Risk (Surveyed Scope Only)",
        latitude=14.3,
        longitude=80.3,
        **base,
    )
    red_rec = AquaSafeRecordOut(
        id="r1",
        hazard_name="High Microplastic",
        risk_level="red",
        risk_label="High Documented Risk",
        latitude=17.7,
        longitude=83.3,
        **base,
    )
    mixed = _build_zones([green_rec, red_rec], 16.5, 82.0, "andhra_pradesh", (80.0, 14.0, 85.0, 19.0))
    levels = {z.risk_level for z in mixed}
    assert levels == {"red", "green", "yellow"}


def test_live_aquasafe_bay_of_bengal_real_data(test_client):
    res = test_client.get("/api/aquasafe/hazards?region=bay_of_bengal")
    assert res.status_code == 200
    body = res.json()
    assert body["region_label"] == "Bay of Bengal"
    assert "disclaimer" in body and "Unknown areas may contain hazards".lower() in body["disclaimer"].lower()
    assert len(body["sources"]) >= 4
    # Real records returned from OBIS/NCEI in Bay of Bengal (no zero coords, valid source URLs)
    for rec in body["records"]:
        assert -90 <= rec["latitude"] <= 90
        assert -180 <= rec["longitude"] <= 180
        assert not (rec["latitude"] == 0 and rec["longitude"] == 0)
        assert rec["source_org"]
        assert rec["retrieved_at"]


def test_live_aquasafe_geocode_endpoint(test_client):
    res = test_client.get("/api/aquasafe/geocode?q=Visakhapatnam")
    assert res.status_code == 200
    items = res.json()
    assert isinstance(items, list)
    if items:
        assert "Visakhapatnam" in items[0]["display_name"]
        assert 16.0 <= items[0]["latitude"] <= 19.0
