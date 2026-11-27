from __future__ import annotations

import csv
import io
import json
import logging
import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from app.db.models import AquaSafeCache
from app.schemas.aquasafe import (
    AquaSafeCategoryKey,
    AquaSafeRecordOut,
    AquaSafeResponse,
    AquaSafeRiskLevel,
    AquaSafeSourceStatusOut,
    AquaSafeSummaryOut,
    AquaSafeZoneOut,
    GeocodeResultOut,
)

logger = logging.getLogger("aquavision.aquasafe")

USER_AGENT = "AquaVisionAI/1.0 (Real-Data Environmental Risk Mapping; https://localhost)"
HTTP_TIMEOUT = 15.0
CACHE_TTL_HOURS = 6

CATEGORY_LABELS: Dict[AquaSafeCategoryKey, str] = {
    "marine_creatures": "Marine Creature Hazards",
    "plastic_debris": "Plastic & Marine Debris",
    "microplastics": "Microplastic Pollution",
    "oil_spills": "Oil Spill & Petroleum Hazards",
    "chemical_pollution": "Chemical & Industrial Pollution",
    "sewage_wastewater": "Sewage & Wastewater Contamination",
    "ghost_nets": "Ghost Nets & Fishing Gear",
    "harmful_algal_blooms": "Harmful Algal Blooms",
    "other_hazards": "Other Verified Aquatic Hazards",
}

RISK_LABELS: Dict[AquaSafeRiskLevel, str] = {
    "red": "HIGH DOCUMENTED RISK",
    "green": "LOWER DOCUMENTED RISK",
    "yellow": "UNKNOWN / INSUFFICIENT DATA",
}

DISCLAIMER_TEXT = (
    "Risk classifications are based on available verified records, scientific surveys and official information. "
    "Historical records do not confirm current conditions. Green areas are not guaranteed safe, and unknown "
    "areas may contain hazards. Always follow official local advisories and safety instructions."
)

METHODOLOGY_TEXT = (
    "Risk zones follow an evidence-first model: RED indicates verified high-severity hazards (modern venomous/dangerous taxa, "
    "species-level Harmful Algal Blooms >= 2005, oil/chemical spill incidents, or High/Very High microplastic surveys). "
    "GREEN is assigned strictly where verified scientific surveys report Low or Very Low concentrations—never guaranteed safe. "
    "YELLOW indicates less-than-High moderate concentrations, outdated (<2005) or undated historical logs, or unmonitored UNKNOWN / INSUFFICIENT DATA sectors."
)

# Preset regions: (label, center_lat, center_lon, zoom, (min_lon, min_lat, max_lon, max_lat) | None)
REGION_PRESETS: Dict[str, Tuple[str, float, float, int, Optional[Tuple[float, float, float, float]]]] = {
    "andhra_pradesh": ("Andhra Pradesh Coastline", 16.5, 82.1, 7, (79.7, 13.4, 85.4, 19.3)),
    "bay_of_bengal": ("Bay of Bengal", 14.2, 86.0, 5, (78.0, 5.0, 96.0, 23.0)),
    "india": ("Indian Coastline & Surrounding Seas", 14.5, 78.5, 5, (65.5, 4.5, 97.0, 24.5)),
    "global": ("Global Marine Waters", 16.0, 42.0, 2, None),
}

# Targeted OBIS dangerous marine taxa (matching AquaAwareness + key marine creature hazards)
OBIS_HAZARD_TAXA: List[Tuple[str, str, str, str]] = [
    ("Chironex fleckeri", "Box Jellyfish", "Extreme Venomous Hazard", "Do not touch tentacles; exit water carefully and flood stings with vinegar."),
    ("Physalia physalis", "Portuguese Man o' War", "High Venomous Hazard", "Avoid floating blue bladders and detached tentacles; treat stings with seawater/heat."),
    ("Carcharhinus leucas", "Bull Shark", "Apex Predator / Bite Hazard", "Avoid murky estuaries at dawn/dusk and maintain clear exit path."),
    ("Galeocerdo cuvier", "Tiger Shark", "Apex Predator / Bite Hazard", "Maintain safe distance; avoid areas near baitfish or murky drop-offs."),
    ("Pterois volitans", "Red Lionfish", "Venomous Spine Hazard", "Never touch dorsal spines; maintain neutral buoyancy around overhangs."),
    ("Synanceia verrucosa", "Reef Stonefish", "Extreme Venomous Spine Hazard", "Wear thick-soled reef footwear; never place bare hands on rocky crevices."),
    ("Laticauda colubrina", "Banded Sea Krait", "Neurotoxic Venom Hazard", "Remain still if approached curiously; never grab or block surfacing sea snakes."),
    ("Conus textile", "Textile Cone Snail", "Extreme Venomous Sting Hazard", "Never pick up unfamiliar patterned live shells underwater."),
    ("Hapalochlaena lunulata", "Greater Blue-Ringed Octopus", "Lethal Neurotoxin Hazard", "Back away if electric-blue rings flash; never reach into discarded bottles or holes."),
    ("Crocodylus porosus", "Saltwater Crocodile", "Extreme Predator Hazard", "Strictly obey estuary/mangrove swim bans in tropical coastal regions."),
    ("Taeniura lymma", "Bluespotted Ribbontail Ray", "Harmful Tail Spine Hazard", "Shuffle feet in sandy shallows and avoid approaching the barbed tail."),
]

OBIS_OCCURRENCE_URL = "https://api.obis.org/v3/occurrence"
NCEI_MICROPLASTICS_URL = (
    "https://services2.arcgis.com/C8EMgrsFcRFL6LrL/arcgis/rest/services/"
    "Marine_Microplastics_WGS84/FeatureServer/0/query"
)
NOAA_INCIDENTS_CSV_URL = "https://incidentnews.noaa.gov/raw/incidents.csv"
NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"


BROAD_NON_SPECIES_HAB_TAXA = {
    "protozoa",
    "bacteria",
    "cyanobacteria",
    "synechococcales",
    "synechococcaceae",
    "chroococcales",
    "prochlorococcus",
    "synechococcus",
}


def _extract_year(rec_date: Optional[str]) -> Optional[int]:
    if not rec_date or len(rec_date) < 4:
        return None
    try:
        return int(rec_date[:4])
    except ValueError:
        return None


def _is_recent_verified_record(rec_date: Optional[str], cutoff_year: int = 2005) -> bool:
    yr = _extract_year(rec_date)
    return yr is not None and yr >= cutoff_year


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_valid_coord(lat: Any, lon: Any) -> Optional[Tuple[float, float]]:
    try:
        la = float(lat)
        lo = float(lon)
    except (TypeError, ValueError):
        return None
    if math.isnan(la) or math.isnan(lo) or math.isinf(la) or math.isinf(lo):
        return None
    if not (-90.0 <= la <= 90.0 and -180.0 <= lo <= 180.0):
        return None
    if abs(la) < 1e-6 and abs(lo) < 1e-6:
        return None
    return (round(la, 6), round(lo, 6))


def _bbox_wkt(bbox: Tuple[float, float, float, float]) -> str:
    min_lon, min_lat, max_lon, max_lat = bbox
    return f"POLYGON(({min_lon} {min_lat},{max_lon} {min_lat},{max_lon} {max_lat},{min_lon} {max_lat},{min_lon} {min_lat}))"


def _in_bbox(lat: float, lon: float, bbox: Optional[Tuple[float, float, float, float]]) -> bool:
    if bbox is None:
        return True
    min_lon, min_lat, max_lon, max_lat = bbox
    return min_lon <= lon <= max_lon and min_lat <= lat <= max_lat


def _parse_iso_date(raw: Any) -> Optional[str]:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        try:
            # ArcGIS epoch milliseconds
            sec = float(raw) / 1000.0
            if -3e9 <= sec <= 4e9:
                return datetime.fromtimestamp(sec, tz=timezone.utc).strftime("%Y-%m-%d")
        except Exception:
            return None
    text = str(raw).strip()
    if not text:
        return None
    return text[:10] if len(text) >= 10 and text[4:5] == "-" else text


def _get_cached_payload(db: Session, cache_key: str) -> Optional[Dict[str, Any]]:
    row = db.query(AquaSafeCache).filter(AquaSafeCache.cache_key == cache_key).first()
    if not row:
        return None
    now = datetime.now(timezone.utc)
    exp = row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp > now and isinstance(row.payload, dict):
        return row.payload
    return None


def _save_cached_payload(db: Session, cache_key: str, source_name: str, payload: Dict[str, Any]) -> None:
    now = datetime.now(timezone.utc)
    expires = now + timedelta(hours=CACHE_TTL_HOURS)
    row = db.query(AquaSafeCache).filter(AquaSafeCache.cache_key == cache_key).first()
    if row:
        row.source_name = source_name
        row.payload = payload
        row.fetched_at = now
        row.expires_at = expires
    else:
        db.add(
            AquaSafeCache(
                cache_key=cache_key,
                source_name=source_name,
                payload=payload,
                fetched_at=now,
                expires_at=expires,
            )
        )
    db.commit()


def _http_get_json(url: str, params: Dict[str, Any]) -> Dict[str, Any]:
    with httpx.Client(timeout=HTTP_TIMEOUT, follow_redirects=True, verify=True, headers={"User-Agent": USER_AGENT}) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()


def _http_get_text(url: str) -> str:
    with httpx.Client(timeout=20.0, follow_redirects=True, verify=True, headers={"User-Agent": USER_AGENT}) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.text


def _fetch_obis_marine_creatures(
    db: Session,
    region_key: str,
    bbox: Optional[Tuple[float, float, float, float]],
    force_refresh: bool,
) -> Tuple[List[AquaSafeRecordOut], AquaSafeSourceStatusOut]:
    retrieved_at = _utc_now_iso()
    cache_key = f"obis_creatures:{region_key}"
    raw_items: Optional[List[Dict[str, Any]]] = None
    if not force_refresh:
        cached = _get_cached_payload(db, cache_key)
        if cached and isinstance(cached.get("items"), list):
            raw_items = cached["items"]
            retrieved_at = cached.get("retrieved_at", retrieved_at)

    if raw_items is None:
        collected: List[Dict[str, Any]] = []
        seen_ids = set()
        errors: List[str] = []
        per_taxon = 10 if bbox else 5
        fields = "id,scientificName,vernacularName,decimalLatitude,decimalLongitude,eventDate,date_year,depth,coordinateUncertaintyInMeters,datasetName,dataset_id,institutionCode,basisOfRecord,locality,flags"
        for sci_name, common_name, risk_note, precaution in OBIS_HAZARD_TAXA:
            params: Dict[str, Any] = {
                "scientificname": sci_name,
                "size": per_taxon,
                "fields": fields,
            }
            if bbox:
                params["geometry"] = _bbox_wkt(bbox)
            try:
                data = _http_get_json(OBIS_OCCURRENCE_URL, params)
                for occ in data.get("results") or []:
                    occ_id = str(occ.get("id") or occ.get("occurrenceID") or "")
                    if not occ_id or occ_id in seen_ids:
                        continue
                    flags = [str(f).upper() for f in (occ.get("flags") or [])]
                    if "ON_LAND" in flags:
                        continue
                    coords = _is_valid_coord(occ.get("decimalLatitude"), occ.get("decimalLongitude"))
                    if not coords:
                        continue
                    seen_ids.add(occ_id)
                    occ["_common_name"] = common_name
                    occ["_risk_note"] = risk_note
                    occ["_precaution"] = precaution
                    collected.append(occ)
            except Exception as exc:
                errors.append(f"{sci_name}: {type(exc).__name__}")

        if not collected and len(errors) == len(OBIS_HAZARD_TAXA):
            return [], AquaSafeSourceStatusOut(
                id="obis_creatures",
                organization="OBIS (UNESCO IOC Ocean Biodiversity Information System)",
                dataset_name="OBIS Marine Species Occurrences API v3",
                source_url="https://api.obis.org/",
                data_type="Scientific & Historical Species Occurrence Records",
                status="unavailable",
                status_detail=f"Upstream OBIS request failed ({'; '.join(errors[:2])}). No simulated markers shown.",
                retrieved_at=retrieved_at,
                geographic_coverage="Global & Indian Ocean (including IndOBIS)",
                record_count=0,
                limitations="Historical occurrences do not confirm current presence at the location.",
                license_attribution="OBIS / UNESCO-IOC contributors (CC BY / CC0 per dataset)",
            )
        raw_items = collected
        _save_cached_payload(db, cache_key, "obis_creatures", {"retrieved_at": retrieved_at, "items": raw_items})

    records: List[AquaSafeRecordOut] = []
    for occ in raw_items:
        coords = _is_valid_coord(occ.get("decimalLatitude"), occ.get("decimalLongitude"))
        if not coords:
            continue
        lat, lon = coords
        if not _in_bbox(lat, lon, bbox):
            continue
        occ_id = str(occ.get("id") or "")
        sci = str(occ.get("scientificName") or "Unknown taxon")
        common = str(occ.get("vernacularName") or occ.get("_common_name") or sci)
        uncert = occ.get("coordinateUncertaintyInMeters")
        depth = occ.get("depth")
        flags = occ.get("flags") or []
        quality_parts = []
        if occ.get("basisOfRecord"):
            quality_parts.append(str(occ["basisOfRecord"]))
        if uncert is not None:
            quality_parts.append(f"±{int(float(uncert))} m uncertainty")
        if flags:
            quality_parts.append(f"Flags: {', '.join(str(f) for f in flags[:4])}")
        ds_id = occ.get("dataset_id")
        src_url = f"https://obis.org/dataset/{ds_id}" if ds_id else "https://obis.org/"
        rec_date = _parse_iso_date(occ.get("eventDate")) or (
            str(occ.get("date_year")) if occ.get("date_year") else None
        )
        is_modern = _is_recent_verified_record(rec_date)
        c_risk: AquaSafeRiskLevel = "red" if is_modern else "yellow"
        c_label = RISK_LABELS[c_risk] if is_modern else "UNKNOWN / INSUFFICIENT DATA (Outdated / Undated)"
        c_status = (
            "Assessed (Historical Hazard Occurrence)"
            if is_modern
            else "Outdated or Undated Historical Record"
        )

        records.append(
            AquaSafeRecordOut(
                id=f"obis:{occ_id}",
                source_record_id=occ_id,
                hazard_name=f"{common} ({sci})",
                category="marine_creatures",
                category_label=CATEGORY_LABELS["marine_creatures"],
                risk_level=c_risk,
                risk_label=c_label,
                risk_score=80.0 if is_modern else None,
                risk_assessment_status=c_status,
                location_name=str(occ.get("locality") or f"{lat:.3f}, {lon:.3f}"),
                region_label=occ.get("institutionCode"),
                latitude=lat,
                longitude=lon,
                scientific_name=sci,
                common_name=common,
                pollution_type=None,
                observation_value=occ.get("_risk_note") or "Documented hazardous marine organism",
                measurement_unit=None,
                recorded_date=rec_date,
                date_range=None,
                status_type="Historical Record",
                source_org=f"OBIS ({occ.get('institutionCode') or 'Ocean Biodiversity Information System'})",
                dataset_name=str(occ.get("datasetName") or "OBIS Occurrence API v3"),
                source_url=src_url,
                data_quality="; ".join(quality_parts) if quality_parts else None,
                coordinate_uncertainty_m=float(uncert) if uncert is not None else None,
                depth_m=float(depth) if depth is not None else None,
                safety_precautions=str(
                    occ.get("_precaution")
                    or "Historical occurrence only. Exercise normal dive/coastal caution and verify local conditions."
                ),
                last_updated=None,
                retrieved_at=retrieved_at,
            )
        )

    status = AquaSafeSourceStatusOut(
        id="obis_creatures",
        organization="OBIS (UNESCO IOC Ocean Biodiversity Information System)",
        dataset_name="OBIS Dangerous & Venomous Marine Taxa Occurrences",
        source_url="https://api.obis.org/",
        data_type="Scientific & Historical Species Occurrence Records",
        status="connected",
        status_detail=f"Live OBIS v3 query returned {len(records)} quality-checked occurrences in selected region.",
        retrieved_at=retrieved_at,
        geographic_coverage="Global & Indian Ocean (including IndOBIS)",
        record_count=len(records),
        limitations="Historical occurrences do not confirm real-time animal presence; sampled unevenly across coastlines.",
        license_attribution="OBIS / UNESCO-IOC dataset contributors",
    )
    return records, status


def _fetch_obis_habs(
    db: Session,
    region_key: str,
    bbox: Optional[Tuple[float, float, float, float]],
    force_refresh: bool,
) -> Tuple[List[AquaSafeRecordOut], AquaSafeSourceStatusOut]:
    retrieved_at = _utc_now_iso()
    cache_key = f"obis_hab:{region_key}"
    raw_items: Optional[List[Dict[str, Any]]] = None
    if not force_refresh:
        cached = _get_cached_payload(db, cache_key)
        if cached and isinstance(cached.get("items"), list):
            raw_items = cached["items"]
            retrieved_at = cached.get("retrieved_at", retrieved_at)

    if raw_items is None:
        params: Dict[str, Any] = {
            "hab": "true",
            "size": 80,
            "fields": "id,scientificName,decimalLatitude,decimalLongitude,eventDate,date_year,depth,datasetName,dataset_id,institutionCode,basisOfRecord,locality,flags",
        }
        if bbox:
            params["geometry"] = _bbox_wkt(bbox)
        try:
            data = _http_get_json(OBIS_OCCURRENCE_URL, params)
            raw_items = []
            for occ in data.get("results") or []:
                flags = [str(f).upper() for f in (occ.get("flags") or [])]
                if "ON_LAND" in flags:
                    continue
                if _is_valid_coord(occ.get("decimalLatitude"), occ.get("decimalLongitude")):
                    raw_items.append(occ)
            _save_cached_payload(db, cache_key, "obis_hab", {"retrieved_at": retrieved_at, "items": raw_items})
        except Exception as exc:
            return [], AquaSafeSourceStatusOut(
                id="obis_hab",
                organization="OBIS / IOC-ICES HAEDAT",
                dataset_name="Harmful Algal Bloom Taxa Occurrences (hab=true)",
                source_url="https://api.obis.org/",
                data_type="Scientific HAB Taxa & Event Occurrences",
                status="unavailable",
                status_detail=f"Failed to retrieve OBIS HAB occurrences ({type(exc).__name__}).",
                retrieved_at=retrieved_at,
                geographic_coverage="Global & Indian Ocean",
                record_count=0,
                limitations="Presence of HAB-associated phytoplankton does not confirm an active bloom or toxin advisory today.",
                license_attribution="OBIS / IOC HAEDAT contributors",
            )

    records: List[AquaSafeRecordOut] = []
    seen = set()
    for occ in raw_items:
        coords = _is_valid_coord(occ.get("decimalLatitude"), occ.get("decimalLongitude"))
        if not coords:
            continue
        lat, lon = coords
        if not _in_bbox(lat, lon, bbox):
            continue
        occ_id = str(occ.get("id") or f"{lat}:{lon}:{occ.get('scientificName')}")
        if occ_id in seen:
            continue
        seen.add(occ_id)
        sci = str(occ.get("scientificName") or "Harmful Algal Taxon")
        ds_id = occ.get("dataset_id")
        hab_date = _parse_iso_date(occ.get("eventDate")) or (
            str(occ.get("date_year")) if occ.get("date_year") else None
        )
        is_broad_taxon = sci.strip().lower() in BROAD_NON_SPECIES_HAB_TAXA
        is_modern_species = _is_recent_verified_record(hab_date) and not is_broad_taxon
        hab_risk: AquaSafeRiskLevel = "red" if is_modern_species else "yellow"
        hab_risk_label = (
            RISK_LABELS["red"]
            if is_modern_species
            else "UNKNOWN / INSUFFICIENT DATA (Broad / Outdated Taxon)"
        )
        hab_status = (
            "Assessed (Species-Level HAB Observation)"
            if is_modern_species
            else "Uncertain / Outdated or Broad Parent Taxon"
        )
        records.append(
            AquaSafeRecordOut(
                id=f"obis-hab:{occ_id}",
                source_record_id=occ_id,
                hazard_name=f"Harmful Algal Bloom Taxon ({sci})",
                category="harmful_algal_blooms",
                category_label=CATEGORY_LABELS["harmful_algal_blooms"],
                risk_level=hab_risk,
                risk_label=hab_risk_label,
                risk_score=72.0 if is_modern_species else None,
                risk_assessment_status=hab_status,
                location_name=str(occ.get("locality") or f"{lat:.3f}, {lon:.3f}"),
                region_label=occ.get("institutionCode"),
                latitude=lat,
                longitude=lon,
                scientific_name=sci,
                common_name="Harmful Algal Bloom Taxon",
                pollution_type="Harmful Algal Bloom (HAB)",
                observation_value=occ.get("basisOfRecord") or "HAB-flagged occurrence",
                measurement_unit=None,
                recorded_date=hab_date,
                status_type="Historical Record",
                source_org=f"OBIS ({occ.get('institutionCode') or 'IOC-ICES HAB'})",
                dataset_name=str(occ.get("datasetName") or "OBIS HAB Flagged Records"),
                source_url=f"https://obis.org/dataset/{ds_id}" if ds_id else "https://obis.org/",
                data_quality=occ.get("basisOfRecord"),
                depth_m=float(occ["depth"]) if occ.get("depth") is not None else None,
                safety_precautions="Avoid swimming or shellfish harvesting during discolored water/red-tide advisories.",
                retrieved_at=retrieved_at,
            )
        )

    status = AquaSafeSourceStatusOut(
        id="obis_hab",
        organization="OBIS / IOC-ICES Harmful Algal Records",
        dataset_name="OBIS HAB-Flagged Occurrences (hab=true)",
        source_url="https://api.obis.org/",
        data_type="Scientific HAB Taxa Observations",
        status="connected",
        status_detail=f"Retrieved {len(records)} HAB-flagged records in selected geographic area.",
        retrieved_at=retrieved_at,
        geographic_coverage="Global & Indian Ocean",
        record_count=len(records),
        limitations="Taxon detection records indicate historical/scientific sampling, not continuous live bloom tracking.",
        license_attribution="OBIS / IOC contributors",
    )
    return records, status


def _fetch_noaa_microplastics(
    db: Session,
    region_key: str,
    bbox: Optional[Tuple[float, float, float, float]],
    force_refresh: bool,
) -> Tuple[List[AquaSafeRecordOut], AquaSafeSourceStatusOut]:
    retrieved_at = _utc_now_iso()
    cache_key = f"noaa_microplastics_v2:{region_key}"
    raw_features: Optional[List[Dict[str, Any]]] = None
    if not force_refresh:
        cached = _get_cached_payload(db, cache_key)
        if cached and isinstance(cached.get("items"), list):
            raw_features = cached["items"]
            retrieved_at = cached.get("retrieved_at", retrieved_at)

    if raw_features is None:
        where_clause = "1=1"
        if bbox:
            min_lon, min_lat, max_lon, max_lat = bbox
            where_clause = (
                f"Latitude__degree_ BETWEEN {min_lat} AND {max_lat} "
                f"AND Longitude_degree_ BETWEEN {min_lon} AND {max_lon}"
            )
        params = {
            "where": where_clause,
            "outFields": (
                "OBJECTID,Latitude__degree_,Longitude_degree_,Location_Oceans,Location_Regions,"
                "Country,State,Beach_Location,Medium,Sampling_Method,Microplastics_measurement,"
                "Unit,Concentration_class_text,Concentration_class_range,Standardized_Nurdle__Amount,"
                "Short_Reference,DOI,ORGANIZATION,KEYWORDS,NCEI_Accession_No__Link,Date_m_d_yyyy"
            ),
            "orderByFields": "Date_m_d_yyyy DESC",
            "resultRecordCount": 450,
            "f": "json",
        }
        try:
            data = _http_get_json(NCEI_MICROPLASTICS_URL, params)
            if "error" in data:
                raise RuntimeError(str(data["error"]))
            raw_features = [f.get("attributes", {}) for f in (data.get("features") or []) if f.get("attributes")]
            _save_cached_payload(
                db,
                cache_key,
                "noaa_microplastics",
                {"retrieved_at": retrieved_at, "items": raw_features},
            )
        except Exception as exc:
            return [], AquaSafeSourceStatusOut(
                id="noaa_microplastics",
                organization="NOAA NCEI (National Centers for Environmental Information)",
                dataset_name="Marine Microplastics & Beach Nurdle Survey Database (WGS84)",
                source_url="https://www.ncei.noaa.gov/products/microplastics",
                data_type="Scientific Survey & Citizen-Science Pollution Measurements",
                status="unavailable",
                status_detail=f"Failed to retrieve NOAA NCEI microplastics layer ({type(exc).__name__}).",
                retrieved_at=retrieved_at,
                geographic_coverage="Global Oceans & Bay of Bengal / Indian Coastline",
                record_count=0,
                limitations="Survey density varies by research expedition and coastal monitoring campaigns.",
                license_attribution="NOAA NCEI Open Scientific Data (Public Domain)",
            )

    records: List[AquaSafeRecordOut] = []
    for attr in raw_features:
        coords = _is_valid_coord(attr.get("Latitude__degree_"), attr.get("Longitude_degree_"))
        if not coords:
            continue
        lat, lon = coords
        if not _in_bbox(lat, lon, bbox):
            continue

        medium = str(attr.get("Medium") or "Ocean water")
        nurdles = attr.get("Standardized_Nurdle__Amount")
        meas = attr.get("Microplastics_measurement")
        unit = attr.get("Unit")
        conc_text = str(attr.get("Concentration_class_text") or "").strip()
        conc_lower = conc_text.lower()

        is_beach_plastic = "beach" in medium.lower() or nurdles is not None
        category: AquaSafeCategoryKey = "plastic_debris" if is_beach_plastic else "microplastics"

        if "very high" in conc_lower or conc_lower == "high":
            risk_level: AquaSafeRiskLevel = "red"
            risk_label_item = RISK_LABELS["red"]
            risk_score: Optional[float] = 88.0 if "very high" in conc_lower else 80.0
            assess_status = "Assessed (High Concentration)"
        elif conc_lower == "medium":
            risk_level = "yellow"
            risk_label_item = "MODERATE RISK (BELOW HIGH THRESHOLD)"
            risk_score = 48.0
            assess_status = "Assessed (Moderate — Less Than High Risk)"
        elif "very low" in conc_lower or conc_lower == "low":
            risk_level = "green"
            risk_label_item = RISK_LABELS["green"]
            risk_score = 18.0 if "very low" in conc_lower else 28.0
            assess_status = "Assessed (Surveyed Lower Concentration)"
        else:
            risk_level = "yellow"
            risk_label_item = RISK_LABELS["yellow"]
            risk_score = None
            assess_status = "Risk Not Assessed"

        loc_parts = [
            str(x)
            for x in (
                attr.get("Beach_Location"),
                attr.get("State"),
                attr.get("Country"),
                attr.get("Location_Regions"),
                attr.get("Location_Oceans"),
            )
            if x
        ]
        loc_name = ", ".join(loc_parts) if loc_parts else f"{lat:.3f}, {lon:.3f}"

        kw_str = f"{attr.get('KEYWORDS') or ''} {attr.get('ORGANIZATION') or ''}".lower()
        status_type = "Citizen-Science Observation" if "citizen science" in kw_str else "Scientific Survey"

        obs_val = None
        if meas is not None:
            obs_val = f"{meas} ({conc_text})" if conc_text else str(meas)
        elif nurdles is not None:
            obs_val = f"{nurdles} nurdles"
        elif conc_text:
            obs_val = conc_text

        oid = str(attr.get("OBJECTID") or f"{lat}:{lon}")
        records.append(
            AquaSafeRecordOut(
                id=f"ncei:{oid}",
                source_record_id=oid,
                hazard_name=f"{'Beach Plastic / Nurdle Survey' if is_beach_plastic else 'Microplastic Survey'} ({conc_text or 'Measured'})",
                category=category,
                category_label=CATEGORY_LABELS[category],
                risk_level=risk_level,
                risk_label=risk_label_item,
                risk_score=risk_score,
                risk_assessment_status=assess_status,
                location_name=loc_name,
                region_label=attr.get("Location_Regions") or attr.get("Location_Oceans"),
                latitude=lat,
                longitude=lon,
                scientific_name=None,
                common_name=None,
                pollution_type=f"{medium} — {attr.get('Sampling_Method') or 'Sampling survey'}",
                observation_value=obs_val,
                measurement_unit=str(unit) if unit else None,
                recorded_date=_parse_iso_date(attr.get("Date_m_d_yyyy")),
                date_range=attr.get("Concentration_class_range"),
                status_type=status_type,
                source_org=f"NOAA NCEI / {attr.get('ORGANIZATION') or 'NCEI'}",
                dataset_name=str(attr.get("Short_Reference") or "NOAA NCEI Marine Microplastics WGS84"),
                source_url=attr.get("NCEI_Accession_No__Link") or attr.get("DOI") or "https://www.ncei.noaa.gov/",
                data_quality=f"Medium: {medium}; Method: {attr.get('Sampling_Method') or 'N/A'}",
                safety_precautions=(
                    "High documented microplastic concentration; avoid ingesting coastal water or filter-feeding shellfish and limit plastic runoff."
                    if risk_level == "red"
                    else (
                        "Moderate microplastic concentration (below High-Risk threshold) in this historical sample; monitor local advisories."
                        if risk_level == "yellow"
                        else "Lower documented microplastic concentration in this specific historical sample; does not guarantee absence of other hazards."
                    )
                ),
                retrieved_at=retrieved_at,
            )
        )

    status = AquaSafeSourceStatusOut(
        id="noaa_microplastics",
        organization="NOAA NCEI (National Centers for Environmental Information)",
        dataset_name="Marine Microplastics & Coastal Plastic Survey Database",
        source_url="https://www.ncei.noaa.gov/products/microplastics",
        data_type="Scientific Survey & Citizen-Science Pollution Measurements",
        status="connected",
        status_detail=f"Retrieved {len(records)} measured microplastic/plastic records for selected region.",
        retrieved_at=retrieved_at,
        geographic_coverage="Global Oceans, India & Bay of Bengal (360+ regional samples)",
        record_count=len(records),
        limitations="Survey snapshots reflect sampled medium and date only; does not confirm current continuous pollution levels.",
        license_attribution="NOAA NCEI Open Scientific Data (Public Domain)",
    )
    return records, status


def _fetch_noaa_incidents(
    db: Session,
    bbox: Optional[Tuple[float, float, float, float]],
    force_refresh: bool,
) -> Tuple[List[AquaSafeRecordOut], AquaSafeSourceStatusOut]:
    retrieved_at = _utc_now_iso()
    cache_key = "noaa_incidentnews_v2"
    raw_rows: Optional[List[Dict[str, Any]]] = None
    if not force_refresh:
        cached = _get_cached_payload(db, cache_key)
        if cached and isinstance(cached.get("items"), list):
            raw_rows = cached["items"]
            retrieved_at = cached.get("retrieved_at", retrieved_at)

    if raw_rows is None:
        try:
            csv_text = _http_get_text(NOAA_INCIDENTS_CSV_URL)
            parsed: List[Dict[str, Any]] = []
            for row in csv.DictReader(io.StringIO(csv_text)):
                coords = _is_valid_coord(row.get("lat"), row.get("lon"))
                if not coords:
                    continue
                threat = (row.get("threat") or "").strip()
                if threat not in {"Oil", "Chemical", "Other"}:
                    continue
                parsed.append(
                    {
                        "id": row.get("id", ""),
                        "open_date": row.get("open_date", ""),
                        "name": row.get("name", ""),
                        "location": row.get("location", ""),
                        "lat": coords[0],
                        "lon": coords[1],
                        "threat": threat,
                        "commodity": row.get("commodity", ""),
                        "max_ptl_release_gallons": row.get("max_ptl_release_gallons", ""),
                        "description": (row.get("description") or "")[:320],
                    }
                )
            # Store all verified Oil/Chemical/Other incident rows so non-US regions (e.g. Bay of Bengal / Sri Lanka) are never truncated away
            raw_rows = parsed
            _save_cached_payload(db, cache_key, "noaa_incidentnews", {"retrieved_at": retrieved_at, "items": raw_rows})
        except Exception as exc:
            return [], AquaSafeSourceStatusOut(
                id="noaa_incidentnews",
                organization="NOAA Office of Response and Restoration (OR&R)",
                dataset_name="NOAA IncidentNews Oil & Chemical Spills Feed",
                source_url="https://incidentnews.noaa.gov/",
                data_type="Official Emergency Spill & Contamination Reports",
                status="unavailable",
                status_detail=f"Failed to retrieve NOAA IncidentNews CSV ({type(exc).__name__}).",
                retrieved_at=retrieved_at,
                geographic_coverage="Primarily US & International USCG-supported Waters",
                record_count=0,
                limitations="Coverage focuses heavily on US/Pacific/Atlantic waters; limited coverage inside Indian coastal zones.",
                license_attribution="NOAA OR&R Public Incident Archive (Public Domain)",
            )

    records: List[AquaSafeRecordOut] = []
    limit_cap = 160 if bbox is None else 250
    for row in raw_rows:
        lat = float(row["lat"])
        lon = float(row["lon"])
        if not _in_bbox(lat, lon, bbox):
            continue
        threat = row["threat"]
        if threat == "Oil":
            cat: AquaSafeCategoryKey = "oil_spills"
            prec = "Avoid petroleum sheen, oiled shorelines, and vapor exposure; follow Coast Guard containment orders."
        elif threat == "Chemical":
            cat = "chemical_pollution"
            prec = "Chemical hazard incident — keep clear of exclusion zone and follow hazmat advisories."
        else:
            cat = "other_hazards"
            prec = "Verified marine hazard incident — review official NOAA incident notice."

        inc_id = str(row["id"])
        rec_date = _parse_iso_date(row.get("open_date"))
        is_recent = bool(rec_date and rec_date >= "2024-01-01")
        gallons = str(row.get("max_ptl_release_gallons") or "").strip()
        comm = str(row.get("commodity") or "").strip()
        obs_parts = [p for p in [comm, f"Est. max release: {gallons} gal" if gallons else None, row.get("description")] if p]

        records.append(
            AquaSafeRecordOut(
                id=f"noaa-inc:{inc_id}",
                source_record_id=inc_id,
                hazard_name=str(row.get("name") or f"NOAA {threat} Incident #{inc_id}"),
                category=cat,
                category_label=CATEGORY_LABELS[cat],
                risk_level="red",
                risk_label=RISK_LABELS["red"],
                risk_score=90.0 if threat in {"Oil", "Chemical"} and is_recent else 74.0,
                risk_assessment_status="Assessed (Official Spill / Incident Record)",
                location_name=str(row.get("location") or f"{lat:.3f}, {lon:.3f}"),
                region_label="NOAA OR&R Incident Region",
                latitude=lat,
                longitude=lon,
                pollution_type=f"{threat} ({comm})" if comm else threat,
                observation_value=" | ".join(obs_parts) if obs_parts else None,
                measurement_unit="gallons" if gallons else None,
                recorded_date=rec_date,
                status_type="Official Incident Report" if is_recent else "Historical Record",
                source_org="NOAA Office of Response and Restoration (OR&R)",
                dataset_name="NOAA IncidentNews CSV Feed",
                source_url=f"https://incidentnews.noaa.gov/incident/{inc_id}",
                data_quality="Official USCG / NOAA SSC Incident Log",
                safety_precautions=prec,
                last_updated=rec_date,
                retrieved_at=retrieved_at,
            )
        )
        if len(records) >= limit_cap:
            break

    status = AquaSafeSourceStatusOut(
        id="noaa_incidentnews",
        organization="NOAA Office of Response and Restoration (OR&R)",
        dataset_name="NOAA IncidentNews Oil & Chemical Spills Feed",
        source_url="https://incidentnews.noaa.gov/",
        data_type="Official Oil Spill & Chemical Incident Records",
        status="connected",
        status_detail=(
            f"Live feed connected ({len(records)} matching records in selected viewport)."
            if records
            else "Live feed connected; 0 NOAA OR&R incidents recorded inside selected non-US bounding box."
        ),
        retrieved_at=retrieved_at,
        geographic_coverage="Global USCG / International Assisted Incidents (sparse in Indian EEZ)",
        record_count=len(records),
        limitations="Official NOAA OR&R response archive covers mostly North American and Pacific waters.",
        license_attribution="NOAA OR&R Open Incident Data",
    )
    return records, status


def _indian_portal_statuses() -> List[AquaSafeSourceStatusOut]:
    """Transparent status entries for Indian government portals lacking open JSON/valid TLS feeds."""
    now = _utc_now_iso()
    return [
        AquaSafeSourceStatusOut(
            id="incois_oosa",
            organization="INCOIS (Ministry of Earth Sciences, Govt. of India)",
            dataset_name="Online Oil Spill Advisory System (OOSA)",
            source_url="https://oosa.incois.gov.in/",
            data_type="Official Indian Oil-Spill Advisory & Trajectory Portal",
            status="portal_only",
            status_detail="Requires OOSA portal login / interactive session; no open unauthenticated JSON trajectory endpoint available.",
            retrieved_at=now,
            geographic_coverage="Indian Coastline, Bay of Bengal & Arabian Sea",
            record_count=0,
            limitations="Check official INCOIS OOSA portal directly for active Indian oil-spill trajectories.",
            license_attribution="ESSO-INCOIS, Ministry of Earth Sciences, Govt. of India",
        ),
        AquaSafeSourceStatusOut(
            id="incois_erddap",
            organization="INCOIS (Ministry of Earth Sciences, Govt. of India)",
            dataset_name="Coastal Water Quality & HAB Advisories (erddap.incois.gov.in)",
            source_url="https://incois.gov.in/site/services/hab.jsp",
            data_type="Buoy Observatories (Visakhapatnam / Kochi) & HAB Bulletins",
            status="unavailable",
            status_detail="Automated ERDDAP HTTPS fetch failed standard CA certificate validation (TLS chain not trusted); live advisories viewable on official INCOIS site.",
            retrieved_at=now,
            geographic_coverage="Visakhapatnam, Kochi & Indian Coastal Waters",
            record_count=0,
            limitations="Direct automated telemetry blocked pending valid upstream TLS CA trust; OBIS-HAB provides Indian coastal historical HAB coverage meanwhile.",
            license_attribution="ESSO-INCOIS, Ministry of Earth Sciences, Govt. of India",
        ),
        AquaSafeSourceStatusOut(
            id="nccr_moes",
            organization="NCCR / Ministry of Earth Sciences (MoES)",
            dataset_name="SWQM Coastal Water Quality & Marine Litter Surveys",
            source_url="https://nccr.gov.in/?q=activities/marine-litter-micro-plastics",
            data_type="Indian Coastal Water Quality, Beach Litter & Microplastic Studies",
            status="portal_only",
            status_detail="Published as HTML programme portals and PDF technical reports rather than a live geospatial JSON API; Indian Ocean NCEI & IndOBIS surveys remain active on map.",
            retrieved_at=now,
            geographic_coverage="Indian Coastline (including Andhra Pradesh beaches & estuaries)",
            record_count=0,
            limitations="Consult NCCR SWQM and Beach Litter reports directly for official Indian municipal/sewage transect bulletins.",
            license_attribution="National Centre for Coastal Research (MoES), Govt. of India",
        ),
    ]


def _build_zones(
    records: List[AquaSafeRecordOut],
    center_lat: float,
    center_lon: float,
    region_key: str,
    bbox: Optional[Tuple[float, float, float, float]],
) -> List[AquaSafeZoneOut]:
    cell_deg = 0.6 if region_key == "andhra_pradesh" else (1.0 if region_key in {"india", "bay_of_bengal"} else 5.0)
    tile_radius_m = round(cell_deg * 0.44 * 111320.0, 1)
    buckets: Dict[Tuple[int, int], List[AquaSafeRecordOut]] = {}

    for rec in records:
        bi = int(math.floor(rec.latitude / cell_deg))
        bj = int(math.floor(rec.longitude / cell_deg))
        buckets.setdefault((bi, bj), []).append(rec)

    zones: List[AquaSafeZoneOut] = []
    red_records = [r for r in records if r.risk_level == "red"]
    green_buckets: Dict[Tuple[int, int], List[AquaSafeRecordOut]] = {}
    for idx, ((bi, bj), group) in enumerate(sorted(buckets.items())):
        c_lat = (bi + 0.5) * cell_deg
        c_lon = (bj + 0.5) * cell_deg
        has_red = any(g.risk_level == "red" for g in group)
        green_n = sum(1 for g in group if g.risk_level == "green")
        moderate_n = sum(1 for g in group if g.risk_level == "yellow" and (g.risk_score or 0) > 0)

        if has_red:
            r_level: AquaSafeRiskLevel = "red"
            r_label = RISK_LABELS["red"]
            red_n = sum(1 for g in group if g.risk_level == "red")
            evidence = f"{red_n} high-risk record(s) documented in this {cell_deg}° survey grid cell."
        elif green_n > 0 and green_n >= moderate_n:
            r_level = "green"
            r_label = RISK_LABELS["green"]
            evidence = (
                f"{green_n} verified low-concentration survey record(s) with 0 documented high-risk hazards in this {cell_deg}° grid cell. "
                "Applies strictly to surveyed parameters—NOT guaranteed safe."
            )
        elif moderate_n > 0:
            r_level = "yellow"
            r_label = "MODERATE RISK (BELOW HIGH THRESHOLD)"
            evidence = (
                f"{moderate_n} moderate-concentration survey record(s) and {green_n} low-concentration record(s) with 0 High-Risk documented hazards "
                f"in this {cell_deg}° cell. Moderate less-risk status—still exercise standard coastal caution."
            )
        else:
            r_level = "yellow"
            r_label = RISK_LABELS["yellow"]
            evidence = (
                f"Only outdated (<2005), undated, or broad taxonomic record(s) ({len(group)}) exist in this {cell_deg}° cell; "
                "cannot reliably classify current hazard risk."
            )

        dates = sorted([d for d in (g.recorded_date for g in group) if d])
        time_period = f"{dates[0]} to {dates[-1]}" if len(dates) >= 2 else (dates[0] if dates else "Date range unavailable")
        cats = sorted(set(g.category_label for g in group))

        zones.append(
            AquaSafeZoneOut(
                zone_id=f"zone-{bi}-{bj}-{idx}",
                label=group[0].location_name,
                risk_level=r_level,
                risk_label=r_label,
                center_lat=round(c_lat, 5),
                center_lon=round(c_lon, 5),
                radius_m=tile_radius_m,
                record_count=len(group),
                categories=cats,
                time_period=time_period,
                evidence_summary=evidence,
                monitoring_coverage=f"Derived strictly from {len(group)} real record(s) within {cell_deg}° survey grid cell.",
            )
        )

    # Emit verified local green micro-zones for isolated green survey stations (>0.035 deg / ~3.9 km from any High-Risk hazard)
    local_deg = 0.05
    for rec in records:
        if rec.risk_level != "green":
            continue
        if any(abs(rec.latitude - rr.latitude) <= 0.035 and abs(rec.longitude - rr.longitude) <= 0.035 for rr in red_records):
            continue
        lk = (int(math.floor(rec.latitude / local_deg)), int(math.floor(rec.longitude / local_deg)))
        green_buckets.setdefault(lk, []).append(rec)

    emitted_zone_keys = {(round(z.center_lat, 2), round(z.center_lon, 2), z.risk_level) for z in zones}
    for (gi, gj), g_group in sorted(green_buckets.items()):
        g_lat = round(sum(x.latitude for x in g_group) / len(g_group), 5)
        g_lon = round(sum(x.longitude for x in g_group) / len(g_group), 5)
        if (round(g_lat, 2), round(g_lon, 2), "green") in emitted_zone_keys:
            continue
        emitted_zone_keys.add((round(g_lat, 2), round(g_lon, 2), "green"))
        dates = sorted([d for d in (g.recorded_date for g in g_group) if d])
        t_period = f"{dates[0]} to {dates[-1]}" if len(dates) >= 2 else (dates[0] if dates else "Date range unavailable")
        zones.append(
            AquaSafeZoneOut(
                zone_id=f"zone-green-local-{gi}-{gj}",
                label=f"{g_group[0].location_name} (Local Survey)",
                risk_level="green",
                risk_label=RISK_LABELS["green"],
                center_lat=g_lat,
                center_lon=g_lon,
                radius_m=14000.0,
                record_count=len(g_group),
                categories=sorted(set(g.category_label for g in g_group)),
                time_period=t_period,
                evidence_summary=(
                    f"{len(g_group)} verified low-concentration survey record(s) with 0 High-Risk documented hazards within ~3.9 km. "
                    "Applies strictly to surveyed parameters—NOT guaranteed safe."
                ),
                monitoring_coverage=f"Local coastal survey patch derived from {len(g_group)} low-risk NOAA NCEI sample(s).",
            )
        )

    # Mark unmonitored grid sub-sectors inside the active bounding box (or world marine grid) as UNKNOWN / INSUFFICIENT DATA
    grid_bbox = bbox if bbox is not None else (-170.0, -52.0, 170.0, 62.0)
    w_lon, s_lat, e_lon, n_lat = grid_bbox
    grid_n = 5 if region_key == "andhra_pradesh" else 6
    step_lat = max(0.2, (n_lat - s_lat) / grid_n)
    step_lon = max(0.2, (e_lon - w_lon) / grid_n)
    unknown_radius_m = round(min(220000.0 if bbox is None else 140000.0, max(12000.0, min(step_lat, step_lon) * 0.25 * 111320.0)), 1)

    emitted_unknown = 0
    for gi in range(grid_n):
        cell_s = s_lat + gi * step_lat
        cell_n = cell_s + step_lat
        u_lat = cell_s + 0.5 * step_lat
        for gj in range(grid_n):
            cell_w = w_lon + gj * step_lon
            cell_e = cell_w + step_lon
            u_lon = cell_w + 0.5 * step_lon
            has_rec = any(cell_s <= r.latitude <= cell_n and cell_w <= r.longitude <= cell_e for r in records)
            if has_rec:
                continue
            if any(
                abs(z.center_lat - u_lat) < 0.45 * step_lat and abs(z.center_lon - u_lon) < 0.45 * step_lon
                for z in zones
            ):
                continue
            emitted_unknown += 1
            zones.append(
                AquaSafeZoneOut(
                    zone_id=f"zone-unknown-{gi}-{gj}",
                    label=f"Unmonitored Sector ({u_lat:.1f}°, {u_lon:.1f}°)",
                    risk_level="yellow",
                    risk_label="UNKNOWN / INSUFFICIENT DATA",
                    center_lat=round(u_lat, 5),
                    center_lon=round(u_lon, 5),
                    radius_m=unknown_radius_m,
                    record_count=0,
                    categories=[],
                    time_period="No verified monitoring records",
                    evidence_summary=(
                        "UNKNOWN / INSUFFICIENT DATA: 0 scientific hazard or species observations were retrieved "
                        "inside this grid sector from accessible feeds. Never classify unmonitored areas as safe."
                    ),
                    monitoring_coverage=f"0 accessible records in {step_lat:.1f}° × {step_lon:.1f}° grid sector",
                )
            )

    if emitted_unknown == 0 and not any(
        abs(r.latitude - center_lat) <= 0.6 and abs(r.longitude - center_lon) <= 0.6 for r in records
    ):
        zones.append(
            AquaSafeZoneOut(
                zone_id="zone-unknown-center",
                label="Selected Coastline Center",
                risk_level="yellow",
                risk_label="UNKNOWN / INSUFFICIENT DATA",
                center_lat=round(center_lat, 5),
                center_lon=round(center_lon, 5),
                radius_m=32000.0,
                record_count=0,
                categories=[],
                time_period="No verified nearby monitoring records",
                evidence_summary=(
                    "UNKNOWN / INSUFFICIENT DATA: No reliable scientific monitoring or hazard observations were retrieved "
                    "near this center point from accessible sources. Never assume unmonitored waters are safe."
                ),
                monitoring_coverage="0 accessible monitoring points within local radius",
            )
        )
    return zones


def get_aquasafe_hazards(
    db: Session,
    *,
    region: str = "andhra_pradesh",
    custom_bbox: Optional[Tuple[float, float, float, float]] = None,
    custom_center: Optional[Tuple[float, float]] = None,
    categories: Optional[List[str]] = None,
    risk_levels: Optional[List[str]] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    query: Optional[str] = None,
    force_refresh: bool = False,
) -> AquaSafeResponse:
    preset_key = region if region in REGION_PRESETS else "andhra_pradesh"
    r_label, c_lat, c_lon, zoom, r_bbox = REGION_PRESETS[preset_key]

    if custom_bbox is not None:
        r_bbox = custom_bbox
        preset_key = f"bbox:{custom_bbox[0]:.2f},{custom_bbox[1]:.2f},{custom_bbox[2]:.2f},{custom_bbox[3]:.2f}"
        r_label = "Custom Search Area"
        zoom = 8
    if custom_center is not None:
        c_lat, c_lon = custom_center

    r_obis, s_obis = _fetch_obis_marine_creatures(db, preset_key, r_bbox, force_refresh)
    r_hab, s_hab = _fetch_obis_habs(db, preset_key, r_bbox, force_refresh)
    r_mp, s_mp = _fetch_noaa_microplastics(db, preset_key, r_bbox, force_refresh)
    r_inc, s_inc = _fetch_noaa_incidents(db, r_bbox, force_refresh)
    portal_sources = _indian_portal_statuses()

    # Deduplicate by unique record id
    merged: List[AquaSafeRecordOut] = []
    seen_ids = set()
    for rec in [*r_obis, *r_hab, *r_mp, *r_inc]:
        if rec.id not in seen_ids:
            seen_ids.add(rec.id)
            merged.append(rec)

    # Apply interactive filters
    cat_set = {c.strip() for c in (categories or []) if c.strip() and c != "all"}
    risk_set = {r.strip() for r in (risk_levels or []) if r.strip()}
    q_norm = (query or "").strip().lower()

    # Evaluate spatial zones BEFORE risk_level filter so isolating Green/Yellow never misclassifies monitored Red waters as empty
    scope_records: List[AquaSafeRecordOut] = []
    for rec in merged:
        if cat_set and rec.category not in cat_set:
            continue
        if date_from and rec.recorded_date and rec.recorded_date < date_from:
            continue
        if date_to and rec.recorded_date and rec.recorded_date > date_to:
            continue
        if q_norm:
            hay = " ".join(
                str(x or "")
                for x in (
                    rec.hazard_name,
                    rec.scientific_name,
                    rec.common_name,
                    rec.location_name,
                    rec.category_label,
                    rec.pollution_type,
                    rec.source_org,
                )
            ).lower()
            if q_norm not in hay:
                continue
        scope_records.append(rec)

    filtered = [rec for rec in scope_records if not risk_set or rec.risk_level in risk_set]

    zones = _build_zones(scope_records, c_lat, c_lon, region if custom_bbox is None else "andhra_pradesh", r_bbox)
    if risk_set:
        zones = [z for z in zones if z.risk_level in risk_set]

    cat_counts: Dict[str, int] = {}
    for rec in filtered:
        cat_counts[rec.category] = cat_counts.get(rec.category, 0) + 1

    pollution_hotspots = sum(
        1
        for rec in filtered
        if rec.risk_level == "red"
        and rec.category in {"plastic_debris", "microplastics", "oil_spills", "chemical_pollution", "harmful_algal_blooms"}
    )
    summary = AquaSafeSummaryOut(
        verified_hazard_records=len(filtered),
        pollution_hotspots=pollution_hotspots,
        marine_creature_records=sum(1 for r in filtered if r.category == "marine_creatures"),
        oil_spill_records=sum(1 for r in filtered if r.category == "oil_spills"),
        lower_documented_risk_areas=sum(1 for z in zones if z.risk_level == "green"),
        unknown_insufficient_data_areas=sum(1 for z in zones if z.risk_level == "yellow"),
        category_counts=cat_counts,
    )

    warnings: List[str] = []
    if cat_set & {"sewage_wastewater", "ghost_nets"}:
        warnings.append(
            "Sewage/wastewater and dedicated ghost-net layers have no accessible real-time geo-JSON API in the current feeds; check official NCCR SWQM and regional advisories."
        )
    if not filtered:
        warnings.append(
            "No verified records matched the active area and filter criteria from accessible scientific sources. Areas without monitoring records are treated as UNKNOWN / INSUFFICIENT DATA."
        )

    return AquaSafeResponse(
        region=region,
        region_label=r_label,
        center_lat=c_lat,
        center_lon=c_lon,
        zoom=zoom,
        retrieved_at=_utc_now_iso(),
        from_cache=not force_refresh,
        summary=summary,
        records=filtered,
        zones=zones,
        sources=[s_obis, s_hab, s_mp, s_inc, *portal_sources],
        methodology=METHODOLOGY_TEXT,
        disclaimer=DISCLAIMER_TEXT,
        warnings=warnings,
    )


def geocode_location(db: Session, query: str) -> List[GeocodeResultOut]:
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []
    cache_key = f"nominatim:{cleaned.lower()}"
    cached = _get_cached_payload(db, cache_key)
    items: Optional[List[Dict[str, Any]]] = None
    if cached and isinstance(cached.get("items"), list):
        items = cached["items"]
    else:
        try:
            with httpx.Client(
                timeout=10.0,
                follow_redirects=True,
                verify=True,
                headers={"User-Agent": USER_AGENT},
            ) as client:
                resp = client.get(
                    NOMINATIM_SEARCH_URL,
                    params={"q": cleaned, "format": "json", "limit": 6},
                )
                resp.raise_for_status()
                raw = resp.json()
                items = raw if isinstance(raw, list) else []
            _save_cached_payload(db, cache_key, "nominatim", {"items": items})
        except Exception as exc:
            logger.warning("Nominatim geocode failed for %r: %s", cleaned, exc)
            return []

    results: List[GeocodeResultOut] = []
    for row in items:
        coords = _is_valid_coord(row.get("lat"), row.get("lon"))
        if not coords:
            continue
        raw_bb = row.get("boundingbox")
        bb_out = None
        if isinstance(raw_bb, list) and len(raw_bb) == 4:
            try:
                # Nominatim returns [south_lat, north_lat, west_lon, east_lon]
                s_lat, n_lat, w_lon, e_lon = [float(x) for x in raw_bb]
                # Pad slightly for coastal visibility
                bb_out = [
                    round(max(-180.0, w_lon - 0.8), 4),
                    round(max(-90.0, s_lat - 0.8), 4),
                    round(min(180.0, e_lon + 0.8), 4),
                    round(min(90.0, n_lat + 0.8), 4),
                ]
            except Exception:
                bb_out = None
        results.append(
            GeocodeResultOut(
                display_name=str(row.get("display_name") or cleaned),
                latitude=coords[0],
                longitude=coords[1],
                boundingbox=bb_out,
                place_type=row.get("type"),
            )
        )
    return results
