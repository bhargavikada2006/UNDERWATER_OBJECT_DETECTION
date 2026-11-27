from __future__ import annotations

from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class CategoryCoverage(BaseModel):
    category: str
    supported_classes: List[str] = Field(default_factory=list)
    not_supported_examples: List[str] = Field(default_factory=list)
    is_supported: bool


class ModelCatalogEntry(BaseModel):
    key: str
    name: str
    version: str
    architecture: str
    repo_id: str
    filename: str
    license: str
    source_url: str
    training_data: str
    expected_size_mb: float
    weights_present: bool
    weights_path: str


class ModelStatusResponse(BaseModel):
    status: str  # "ready" | "unavailable" | "error"
    loaded: bool
    active_model_key: str
    model_name: str
    model_version: str
    architecture: str
    license: str
    source_url: str
    device: str
    preferred_device: str = "auto"
    cuda_available: bool
    weights_path: str
    weights_exists: bool
    last_inference_ms: Optional[float] = None
    avg_inference_ms: Optional[float] = None
    total_inferences: int = 0
    supported_classes: List[str] = Field(default_factory=list)
    recognized_valuable_classes: List[str] = Field(default_factory=list)
    recognized_waste_classes: List[str] = Field(default_factory=list)
    class_id_map: Dict[int, str] = Field(default_factory=dict)
    taxonomy_coverage: List[CategoryCoverage] = Field(default_factory=list)
    unavailable_reason: Optional[str] = None
    setup_instructions: List[str] = Field(default_factory=list)
    catalog: List[ModelCatalogEntry] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    database_connected: bool
    model_status: str
    model_loaded: bool
    device: str
