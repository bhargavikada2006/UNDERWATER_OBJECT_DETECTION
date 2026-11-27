from __future__ import annotations

from typing import List, Optional, Tuple
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.aquasafe import AquaSafeResponse, GeocodeResultOut
from app.services.aquasafe_service import geocode_location, get_aquasafe_hazards

router = APIRouter(prefix="/aquasafe", tags=["AquaSafe Map"])


def _parse_bbox(raw: Optional[str]) -> Optional[Tuple[float, float, float, float]]:
    if not raw:
        return None
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 4:
        raise HTTPException(status_code=400, detail="bbox must be min_lon,min_lat,max_lon,max_lat")
    try:
        vals = tuple(float(p) for p in parts)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="bbox coordinates must be numeric") from exc
    min_lon, min_lat, max_lon, max_lat = vals
    if not (-180.0 <= min_lon <= max_lon <= 180.0 and -90.0 <= min_lat <= max_lat <= 90.0):
        raise HTTPException(status_code=400, detail="Invalid geographic bounding box coordinates")
    return (min_lon, min_lat, max_lon, max_lat)


@router.get("/hazards", response_model=AquaSafeResponse)
def get_hazards_endpoint(
    region: str = Query("andhra_pradesh", description="andhra_pradesh | bay_of_bengal | india | global"),
    bbox: Optional[str] = Query(None, description="min_lon,min_lat,max_lon,max_lat"),
    center_lat: Optional[float] = Query(None),
    center_lon: Optional[float] = Query(None),
    categories: Optional[str] = Query(None, description="Comma-separated hazard category keys"),
    risk_levels: Optional[str] = Query(None, description="Comma-separated red,green,yellow"),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    query: Optional[str] = Query(None),
    force_refresh: bool = Query(False),
    db: Session = Depends(get_db),
):
    parsed_bbox = _parse_bbox(bbox)
    custom_center = (
        (center_lat, center_lon)
        if center_lat is not None and center_lon is not None
        else None
    )
    cats = [c.strip() for c in categories.split(",") if c.strip()] if categories else None
    risks = [r.strip() for r in risk_levels.split(",") if r.strip()] if risk_levels else None

    return get_aquasafe_hazards(
        db,
        region=region,
        custom_bbox=parsed_bbox,
        custom_center=custom_center,
        categories=cats,
        risk_levels=risks,
        date_from=date_from,
        date_to=date_to,
        query=query,
        force_refresh=force_refresh,
    )


@router.get("/geocode", response_model=List[GeocodeResultOut])
def geocode_endpoint(
    q: str = Query(..., min_length=2, max_length=120),
    db: Session = Depends(get_db),
):
    return geocode_location(db, q)
