from __future__ import annotations

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field

AquaSafeRiskLevel = Literal["red", "green", "yellow"]

AquaSafeCategoryKey = Literal[
    "marine_creatures",
    "plastic_debris",
    "microplastics",
    "oil_spills",
    "chemical_pollution",
    "sewage_wastewater",
    "ghost_nets",
    "harmful_algal_blooms",
    "other_hazards",
]


class AquaSafeRecordOut(BaseModel):
    id: str
    source_record_id: str
    hazard_name: str
    category: AquaSafeCategoryKey
    category_label: str
    risk_level: AquaSafeRiskLevel
    risk_label: str
    risk_score: Optional[float] = None
    risk_assessment_status: str = "Assessed"
    location_name: str
    region_label: Optional[str] = None
    latitude: float
    longitude: float
    scientific_name: Optional[str] = None
    common_name: Optional[str] = None
    pollution_type: Optional[str] = None
    observation_value: Optional[str] = None
    measurement_unit: Optional[str] = None
    recorded_date: Optional[str] = None
    date_range: Optional[str] = None
    status_type: str
    source_org: str
    dataset_name: str
    source_url: Optional[str] = None
    data_quality: Optional[str] = None
    coordinate_uncertainty_m: Optional[float] = None
    depth_m: Optional[float] = None
    safety_precautions: str
    last_updated: Optional[str] = None
    retrieved_at: str


class AquaSafeZoneOut(BaseModel):
    zone_id: str
    label: str
    risk_level: AquaSafeRiskLevel
    risk_label: str
    center_lat: float
    center_lon: float
    radius_m: float
    record_count: int
    categories: List[str] = Field(default_factory=list)
    time_period: str
    evidence_summary: str
    monitoring_coverage: str


class AquaSafeSourceStatusOut(BaseModel):
    id: str
    organization: str
    dataset_name: str
    source_url: str
    data_type: str
    status: Literal["connected", "partial", "unavailable", "portal_only"]
    status_detail: str
    retrieved_at: Optional[str] = None
    dataset_updated_at: Optional[str] = None
    geographic_coverage: str
    record_count: int = 0
    limitations: str
    license_attribution: str


class AquaSafeSummaryOut(BaseModel):
    verified_hazard_records: int
    pollution_hotspots: int
    marine_creature_records: int
    oil_spill_records: int
    lower_documented_risk_areas: int
    unknown_insufficient_data_areas: int
    category_counts: Dict[str, int] = Field(default_factory=dict)


class AquaSafeResponse(BaseModel):
    region: str
    region_label: str
    center_lat: float
    center_lon: float
    zoom: int
    retrieved_at: str
    from_cache: bool = False
    summary: AquaSafeSummaryOut
    records: List[AquaSafeRecordOut] = Field(default_factory=list)
    zones: List[AquaSafeZoneOut] = Field(default_factory=list)
    sources: List[AquaSafeSourceStatusOut] = Field(default_factory=list)
    methodology: str
    disclaimer: str
    warnings: List[str] = Field(default_factory=list)


class GeocodeResultOut(BaseModel):
    display_name: str
    latitude: float
    longitude: float
    boundingbox: Optional[List[float]] = None  # [min_lon, min_lat, max_lon, max_lat]
    place_type: Optional[str] = None
