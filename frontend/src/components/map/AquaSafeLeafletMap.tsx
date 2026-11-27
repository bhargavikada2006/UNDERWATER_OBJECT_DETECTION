/// <reference types="leaflet.markercluster" />
import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet.markercluster';
import { Flame, Layers, Maximize2, Minimize2 } from 'lucide-react';
import type { AquaSafeCategoryKey, AquaSafeRecordOut, AquaSafeZoneOut } from '../../types/api';

interface AquaSafeLeafletMapProps {
  centerLat: number;
  centerLon: number;
  zoom: number;
  records: AquaSafeRecordOut[];
  zones: AquaSafeZoneOut[];
  selectedRecordId: string | null;
  onSelectRecord: (record: AquaSafeRecordOut) => void;
  onSelectZone: (zone: AquaSafeZoneOut) => void;
}

const RISK_HEX: Record<'red' | 'green' | 'yellow', string> = {
  red: '#EF4444',
  green: '#22C55E',
  yellow: '#F59E0B',
};

function makeRiskClusterGroup(riskLevel: 'red' | 'green' | 'yellow', radiusPx: number): L.MarkerClusterGroup {
  const accent = RISK_HEX[riskLevel];
  return L.markerClusterGroup({
    chunkedLoading: true,
    maxClusterRadius: radiusPx,
    spiderfyOnMaxZoom: true,
    showCoverageOnHover: false,
    iconCreateFunction: (cluster) => {
      const count = cluster.getChildCount();
      return L.divIcon({
        className: 'aquasafe-cluster-badge',
        html: `<div style="display:inline-flex;align-items:center;gap:5px;padding:4px 9px;border-radius:999px;background:rgba(4,24,39,0.92);border:1.5px solid ${accent};color:#EAF6FF;font:600 11px/1 system-ui,sans-serif;box-shadow:0 3px 10px rgba(0,0,0,0.45);white-space:nowrap;">
          <span style="width:7px;height:7px;border-radius:999px;background:${accent};display:inline-block;"></span>
          <span>${count}</span>
        </div>`,
        iconSize: [44, 24],
        iconAnchor: [22, 12],
      });
    },
  });
}

function zoneToRectangleBounds(zone: AquaSafeZoneOut): L.LatLngBoundsExpression {
  const dLat = zone.radius_m / 111320;
  const cosLat = Math.max(0.25, Math.cos((zone.center_lat * Math.PI) / 180));
  const dLon = zone.radius_m / (111320 * cosLat);
  return [
    [zone.center_lat - dLat, zone.center_lon - dLon],
    [zone.center_lat + dLat, zone.center_lon + dLon],
  ];
}

function categoryGlyphSvg(cat: AquaSafeCategoryKey): string {
  switch (cat) {
    case 'marine_creatures':
      // Fin / dorsal silhouette
      return '<path d="M9 15c1-4.5 3.8-7.8 6-8.5-.9 2.6-.7 5.6.8 8.5H9Z" fill="white"/>';
    case 'oil_spills':
    case 'chemical_pollution':
      // Droplet icon
      return '<path d="M12 6.5C12 6.5 8.5 10.6 8.5 13a3.5 3.5 0 0 0 7 0c0-2.4-3.5-6.5-3.5-6.5Z" fill="white"/>';
    case 'harmful_algal_blooms':
      // Bio-wave ripples
      return '<path d="M8 10.5c1.5-1.2 2.8-1.2 4 0s2.5 1.2 4 0M8 13.8c1.5-1.2 2.8-1.2 4 0s2.5 1.2 4 0" stroke="white" stroke-width="1.6" stroke-linecap="round" fill="none"/>';
    case 'plastic_debris':
    case 'microplastics':
      // Diamond / particle facets
      return '<polygon points="12,7 16.2,11.5 12,16 7.8,11.5" fill="none" stroke="white" stroke-width="1.6"/>';
    default:
      // Alert triangle mark
      return '<path d="M12 7.5v4.5m0 2.6h.01" stroke="white" stroke-width="1.8" stroke-linecap="round"/>';
  }
}

function createPinIcon(
  rec: AquaSafeRecordOut,
  selected: boolean,
): L.DivIcon {
  const fill = RISK_HEX[rec.risk_level];
  const scale = selected ? 1.2 : 1;
  const w = Math.round(28 * scale);
  const h = Math.round(36 * scale);
  const stroke = selected ? '#00D5FF' : '#041827';
  const strokeW = selected ? 2.2 : 1.5;
  const glyph = categoryGlyphSvg(rec.category);

  return L.divIcon({
    className: 'aquasafe-teardrop-pin',
    html: `<svg width="${w}" height="${h}" viewBox="0 0 24 32" xmlns="http://www.w3.org/2000/svg" style="filter:drop-shadow(0 2px 4px rgba(0,0,0,0.55));overflow:visible;">
      <path d="M12 1C6.5 1 2 5.5 2 11c0 7.2 10 19.5 10 19.5S22 18.2 22 11C22 5.5 17.5 1 12 1Z" fill="${fill}" stroke="${stroke}" stroke-width="${strokeW}"/>
      <circle cx="12" cy="11" r="6.2" fill="rgba(4,24,39,0.22)"/>
      ${glyph}
    </svg>`,
    iconSize: [w, h],
    iconAnchor: [Math.round(w / 2), h - 2],
    popupAnchor: [0, -Math.round(h * 0.78)],
  });
}

function escapeHtml(text: string): string {
  return text
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

export const AquaSafeLeafletMap: React.FC<AquaSafeLeafletMapProps> = ({
  centerLat,
  centerLon,
  zoom,
  records,
  zones,
  selectedRecordId,
  onSelectRecord,
  onSelectZone,
}) => {
  const wrapperRef = useRef<HTMLDivElement | null>(null);
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const zonesLayerRef = useRef<L.LayerGroup | null>(null);
  const hotspotsLayerRef = useRef<L.LayerGroup | null>(null);
  const redClusterLayerRef = useRef<L.MarkerClusterGroup | null>(null);
  const greenClusterLayerRef = useRef<L.MarkerClusterGroup | null>(null);
  const yellowClusterLayerRef = useRef<L.MarkerClusterGroup | null>(null);

  const [showZones, setShowZones] = useState(true);
  const [showHotspots, setShowHotspots] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const onSelectRecordRef = useRef(onSelectRecord);
  const onSelectZoneRef = useRef(onSelectZone);
  useEffect(() => {
    onSelectRecordRef.current = onSelectRecord;
    onSelectZoneRef.current = onSelectZone;
  }, [onSelectRecord, onSelectZone]);

  // Initialize Leaflet Map instance once
  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;

    const map = L.map(mapContainerRef.current, {
      center: [centerLat, centerLon],
      zoom,
      zoomControl: true,
      scrollWheelZoom: true,
    });

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 18,
    }).addTo(map);

    zonesLayerRef.current = L.layerGroup().addTo(map);
    hotspotsLayerRef.current = L.layerGroup().addTo(map);
    redClusterLayerRef.current = makeRiskClusterGroup('red', 48).addTo(map);
    yellowClusterLayerRef.current = makeRiskClusterGroup('yellow', 36).addTo(map);
    // Keep green survey pins separate so low-concentration surveys are never hidden inside red clusters
    greenClusterLayerRef.current = makeRiskClusterGroup('green', 28).addTo(map);

    mapRef.current = map;

    const handleFsChange = () => {
      setIsFullscreen(Boolean(document.fullscreenElement));
      setTimeout(() => map.invalidateSize(), 120);
    };
    document.addEventListener('fullscreenchange', handleFsChange);

    return () => {
      document.removeEventListener('fullscreenchange', handleFsChange);
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Re-center map smoothly when region/search coordinates change
  useEffect(() => {
    if (!mapRef.current) return;
    mapRef.current.setView([centerLat, centerLon], zoom, { animate: true });
  }, [centerLat, centerLon, zoom]);

  // Sync Rectangular Grid Risk Zones & Risk-Separated Teardrop Pin Clusters
  useEffect(() => {
    const zonesLayer = zonesLayerRef.current;
    const hotspotsLayer = hotspotsLayerRef.current;
    const redCluster = redClusterLayerRef.current;
    const greenCluster = greenClusterLayerRef.current;
    const yellowCluster = yellowClusterLayerRef.current;
    if (!zonesLayer || !hotspotsLayer || !redCluster || !greenCluster || !yellowCluster) return;

    zonesLayer.clearLayers();
    hotspotsLayer.clearLayers();
    redCluster.clearLayers();
    greenCluster.clearLayers();
    yellowCluster.clearLayers();

    const addZoneRectangle = (zone: AquaSafeZoneOut) => {
      const color = RISK_HEX[zone.risk_level];
      const rect = L.rectangle(zoneToRectangleBounds(zone), {
        color,
        weight: zone.risk_level === 'red' ? 1.3 : 1.7,
        dashArray: zone.risk_level === 'yellow' ? '6 4' : undefined,
        fillColor: color,
        fillOpacity: zone.risk_level === 'green' ? 0.18 : zone.risk_level === 'yellow' ? 0.15 : 0.12,
      });

      rect.bindPopup(
        `<div style="font-family:system-ui,sans-serif;min-width:210px;color:#0f172a;">
          <div style="font-weight:700;font-size:12px;color:${zone.risk_level === 'red' ? '#b91c1c' : zone.risk_level === 'green' ? '#15803d' : '#b45309'};">${escapeHtml(zone.risk_label)}</div>
          <div style="font-weight:600;font-size:13px;margin-top:2px;">${escapeHtml(zone.label)}</div>
          <div style="font-size:11px;margin-top:4px;">Records: <strong>${zone.record_count}</strong> · ${escapeHtml(zone.time_period)}</div>
          <div style="font-size:11px;margin-top:4px;color:#334155;">${escapeHtml(zone.evidence_summary)}</div>
        </div>`,
      );
      rect.on('click', () => onSelectZoneRef.current(zone));
      zonesLayer.addLayer(rect);
    };

    if (showZones) {
      zones.forEach(addZoneRectangle);
    } else {
      zones.filter((z) => z.risk_level === 'yellow' && z.record_count === 0).forEach(addZoneRectangle);
    }

    if (showHotspots) {
      records
        .filter((r) => r.risk_level === 'red')
        .forEach((rec) => {
          const halo = L.circleMarker([rec.latitude, rec.longitude], {
            radius: 14,
            stroke: false,
            fillColor: '#EF4444',
            fillOpacity: 0.18,
            interactive: false,
          });
          hotspotsLayer.addLayer(halo);
        });
    }

    records.forEach((rec) => {
      const marker = L.marker([rec.latitude, rec.longitude], {
        icon: createPinIcon(rec, rec.id === selectedRecordId),
      });

      marker.bindPopup(
        `<div style="font-family:system-ui,sans-serif;min-width:220px;color:#0f172a;">
          <div style="font-size:10px;font-weight:700;text-transform:uppercase;color:${rec.risk_level === 'red' ? '#b91c1c' : rec.risk_level === 'green' ? '#15803d' : '#b45309'};">
            ${escapeHtml(rec.risk_label)} · ${escapeHtml(rec.category_label)}
          </div>
          <div style="font-weight:700;font-size:13px;margin-top:2px;">${escapeHtml(rec.hazard_name)}</div>
          <div style="font-size:11px;margin-top:3px;color:#334155;">${escapeHtml(rec.location_name)} (${rec.latitude.toFixed(3)}, ${rec.longitude.toFixed(3)})</div>
          ${rec.observation_value ? `<div style="font-size:11px;margin-top:3px;"><strong>Observation:</strong> ${escapeHtml(rec.observation_value)} ${escapeHtml(rec.measurement_unit || '')}</div>` : ''}
          <div style="font-size:11px;margin-top:3px;"><strong>Date:</strong> ${escapeHtml(rec.recorded_date || 'Not available in source data.')}</div>
          <div style="font-size:11px;margin-top:3px;"><strong>Source:</strong> ${escapeHtml(rec.source_org)}</div>
        </div>`,
      );
      marker.on('click', () => onSelectRecordRef.current(rec));
      if (rec.risk_level === 'green') {
        greenCluster.addLayer(marker);
      } else if (rec.risk_level === 'yellow') {
        yellowCluster.addLayer(marker);
      } else {
        redCluster.addLayer(marker);
      }
    });
  }, [records, zones, showZones, showHotspots, selectedRecordId]);

  const toggleFullscreen = async () => {
    if (!wrapperRef.current) return;
    try {
      if (!document.fullscreenElement) {
        await wrapperRef.current.requestFullscreen();
      } else {
        await document.exitFullscreen();
      }
    } catch {
      // fallback silently if fullscreen API blocked
    }
  };

  return (
    <div
      ref={wrapperRef}
      className={`relative rounded-2xl overflow-hidden border border-[#00D5FF]/20 bg-[#031422] ${
        isFullscreen ? 'w-screen h-screen rounded-none' : 'h-[480px] sm:h-[560px]'
      }`}
    >
      <div ref={mapContainerRef} className="w-full h-full z-0" aria-label="AquaSafe Interactive Hazard Map" />

      {/* Top-Right Interactive Map Controls */}
      <div className="absolute top-3 right-3 z-[400] flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          onClick={() => setShowZones((v) => !v)}
          className={`px-2.5 py-1.5 rounded-lg text-[11px] font-medium border backdrop-blur-md inline-flex items-center gap-1 cursor-pointer ${
            showZones
              ? 'bg-[#031422]/90 border-[#00D5FF]/60 text-[#00D5FF]'
              : 'bg-[#031422]/80 border-[#9DB7C9]/30 text-[#9DB7C9]'
          }`}
        >
          <Layers className="w-3.5 h-3.5" />
          Zone Shaded Areas
        </button>

        <button
          type="button"
          onClick={() => setShowHotspots((v) => !v)}
          className={`px-2.5 py-1.5 rounded-lg text-[11px] font-medium border backdrop-blur-md inline-flex items-center gap-1 cursor-pointer ${
            showHotspots
              ? 'bg-[#FF5C68]/25 border-[#FF5C68]/65 text-[#FFD1D6]'
              : 'bg-[#031422]/80 border-[#9DB7C9]/30 text-[#9DB7C9]'
          }`}
        >
          <Flame className="w-3.5 h-3.5" />
          Heat Density
        </button>

        <button
          type="button"
          onClick={() => void toggleFullscreen()}
          title={isFullscreen ? 'Exit Fullscreen' : 'Fullscreen Map'}
          aria-label={isFullscreen ? 'Exit Fullscreen' : 'Fullscreen Map'}
          className="p-1.5 rounded-lg bg-[#031422]/85 border border-[#00D5FF]/35 text-[#EAF6FF] hover:border-[#00D5FF] backdrop-blur-md cursor-pointer"
        >
          {isFullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
        </button>
      </div>

      {/* Bottom-Left Clean Pin Legend */}
      <div className="hidden sm:block absolute bottom-4 left-3 z-[400] rounded-xl bg-[#031422]/92 border border-[#00D5FF]/25 backdrop-blur-md p-3 text-[11px] space-y-1.5 max-w-[260px]">
        <div className="font-semibold text-[#EAF6FF]">Map Pin Legend</div>
        <div className="flex items-center gap-2 text-[#FFD1D6]">
          <span className="w-2.5 h-2.5 rounded-full bg-[#EF4444] shrink-0" />
          <span>Red Pin — High Documented Risk</span>
        </div>
        <div className="flex items-center gap-2 text-[#B8F4D3]">
          <span className="w-2.5 h-2.5 rounded-full bg-[#22C55E] shrink-0" />
          <span>Green Pin — Lower Documented Risk*</span>
        </div>
        <div className="flex items-center gap-2 text-[#FFE5B8]">
          <span className="w-2.5 h-2.5 rounded-full bg-[#F59E0B] shrink-0" />
          <span>Yellow — Moderate / Outdated / Unknown Data</span>
        </div>
        <div className="text-[10px] text-[#9DB7C9] pt-0.5">*Surveyed scope only; never guaranteed safe.</div>
      </div>
    </div>
  );
};
