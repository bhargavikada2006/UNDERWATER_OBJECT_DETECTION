import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Compass,
  ExternalLink,
  Flame,
  Info,
  Layers,
  Loader2,
  MapPin,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldAlert,
} from 'lucide-react';
import { api } from '../services/api';
import type {
  AquaSafeCategoryKey,
  AquaSafeRecordOut,
  AquaSafeResponse,
  AquaSafeRiskLevel,
  AquaSafeZoneOut,
  GeocodeResultOut,
} from '../types/api';
import { useApp } from '../context/AppContext';
import { PageHeader } from '../components/layout/PageHeader';
import { AquaSafeLeafletMap } from '../components/map/AquaSafeLeafletMap';
import { ErrorBanner, LoadingSkeleton } from '../components/common/StatusStates';

const REGION_OPTIONS = [
  { key: 'andhra_pradesh', label: 'Andhra Pradesh Coast' },
  { key: 'bay_of_bengal', label: 'Bay of Bengal' },
  { key: 'india', label: 'Indian Coastline' },
  { key: 'global', label: 'Global Waters' },
];

const LAYER_OPTIONS: Array<{ key: 'all' | AquaSafeCategoryKey; label: string }> = [
  { key: 'all', label: 'All Hazards Combined' },
  { key: 'marine_creatures', label: 'Marine Creature Hazards' },
  { key: 'plastic_debris', label: 'Plastic & Marine Debris' },
  { key: 'microplastics', label: 'Microplastic Pollution' },
  { key: 'oil_spills', label: 'Oil Spill & Petroleum Hazards' },
  { key: 'chemical_pollution', label: 'Chemical & Industrial Pollution' },
  { key: 'sewage_wastewater', label: 'Sewage & Wastewater Contamination' },
  { key: 'ghost_nets', label: 'Ghost Nets & Fishing Gear' },
  { key: 'harmful_algal_blooms', label: 'Harmful Algal Blooms' },
  { key: 'other_hazards', label: 'Other Verified Aquatic Hazards' },
];

function fieldOrUnavailable(value: string | number | null | undefined, suffix = ''): string {
  if (value === null || value === undefined || value === '') return 'Not available in source data.';
  return `${value}${suffix}`;
}

export const AquaSafeMapPage: React.FC = () => {
  const { setActivePage } = useApp();

  const [region, setRegion] = useState<string>('bay_of_bengal');
  const [customBbox, setCustomBbox] = useState<string | null>(null);
  const [customCenter, setCustomCenter] = useState<{ lat: number; lon: number; label: string } | null>(null);

  const [selectedCategories, setSelectedCategories] = useState<string[]>(['all']);
  const [selectedRisks, setSelectedRisks] = useState<AquaSafeRiskLevel[]>(['red', 'green', 'yellow']);
  const [dateFrom, setDateFrom] = useState<string>('');
  const [dateTo, setDateTo] = useState<string>('');
  const [keywordFilter, setKeywordFilter] = useState<string>('');

  const [locationQuery, setLocationQuery] = useState<string>('');
  const [geocodeResults, setGeocodeResults] = useState<GeocodeResultOut[]>([]);
  const [searchingGeo, setSearchingGeo] = useState(false);

  const [data, setData] = useState<AquaSafeResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedRecord, setSelectedRecord] = useState<AquaSafeRecordOut | null>(null);
  const [selectedZone, setSelectedZone] = useState<AquaSafeZoneOut | null>(null);

  const fetchHazards = useCallback(
    async (forceRefresh = false) => {
      setLoading(true);
      setError(null);
      try {
        const res = await api.getAquaSafeHazards({
          region,
          bbox: customBbox ?? undefined,
          center_lat: customCenter?.lat,
          center_lon: customCenter?.lon,
          categories: selectedCategories,
          risk_levels: selectedRisks,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
          query: keywordFilter.trim() || undefined,
          force_refresh: forceRefresh,
        });
        setData(res);
        setSelectedRecord((prev) =>
          prev && res.records.some((r) => r.id === prev.id) ? prev : res.records[0] ?? null,
        );
        setSelectedZone(null);
      } catch (err) {
        setError(
          err instanceof Error
            ? `Could not retrieve verified hazard data: ${err.message}`
            : 'Failed to retrieve verified environmental hazard feeds.',
        );
      } finally {
        setLoading(false);
      }
    },
    [region, customBbox, customCenter, selectedCategories, selectedRisks, dateFrom, dateTo, keywordFilter],
  );

  useEffect(() => {
    void fetchHazards(false);
  }, [fetchHazards]);

  const handleGeocodeSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (locationQuery.trim().length < 2) return;
    setSearchingGeo(true);
    try {
      const matches = await api.geocodeLocation(locationQuery);
      setGeocodeResults(matches);
      if (matches.length === 1) {
        applyGeocodeMatch(matches[0]);
      }
    } catch {
      setGeocodeResults([]);
    } finally {
      setSearchingGeo(false);
    }
  };

  const applyGeocodeMatch = (loc: GeocodeResultOut) => {
    const bb =
      loc.boundingbox && loc.boundingbox.length === 4
        ? loc.boundingbox.join(',')
        : `${(loc.longitude - 1.2).toFixed(4)},${(loc.latitude - 1.2).toFixed(4)},${(loc.longitude + 1.2).toFixed(4)},${(loc.latitude + 1.2).toFixed(4)}`;
    setCustomBbox(bb);
    setCustomCenter({ lat: loc.latitude, lon: loc.longitude, label: loc.display_name });
    setGeocodeResults([]);
  };

  const toggleCategory = (key: 'all' | AquaSafeCategoryKey) => {
    if (key === 'all') {
      setSelectedCategories(['all']);
      return;
    }
    setSelectedCategories((prev) => {
      const cleaned = prev.filter((c) => c !== 'all');
      const next = cleaned.includes(key) ? cleaned.filter((c) => c !== key) : [...cleaned, key];
      return next.length === 0 ? ['all'] : next;
    });
  };

  const toggleRisk = (lvl: AquaSafeRiskLevel) => {
    setSelectedRisks((prev) => {
      const next = prev.includes(lvl) ? prev.filter((x) => x !== lvl) : [...prev, lvl];
      return next.length === 0 ? ['red', 'green', 'yellow'] : next;
    });
  };

  const resetAllFilters = () => {
    setRegion('bay_of_bengal');
    setCustomBbox(null);
    setCustomCenter(null);
    setLocationQuery('');
    setGeocodeResults([]);
    setSelectedCategories(['all']);
    setSelectedRisks(['red', 'green', 'yellow']);
    setDateFrom('');
    setDateTo('');
    setKeywordFilter('');
  };

  const pollutionBreakdown = useMemo(() => {
    if (!data) return [];
    const map = new Map<string, { label: string; count: number; units: Set<string>; dates: string[] }>();
    for (const r of data.records) {
      if (r.category === 'marine_creatures') continue;
      const cur = map.get(r.category) ?? {
        label: r.category_label,
        count: 0,
        units: new Set<string>(),
        dates: [],
      };
      cur.count += 1;
      if (r.measurement_unit) cur.units.add(r.measurement_unit);
      if (r.recorded_date) cur.dates.push(r.recorded_date);
      map.set(r.category, cur);
    }
    return Array.from(map.values());
  }, [data]);

  const summary = data?.summary;

  return (
    <div className="space-y-6">
      <PageHeader
        title="AquaSafe Map"
        subtitle="Explore documented marine hazards, pollution hotspots and environmental risk areas using scientific and verified data."
        badge="Real-Data Geospatial Map"
        actions={
          <>
            <button
              type="button"
              onClick={() => setActivePage('aqua-awareness')}
              className="px-3 py-1.5 rounded-xl bg-[#FF5C68]/15 border border-[#FF5C68]/40 text-xs text-[#FFD1D6] inline-flex items-center gap-1.5 cursor-pointer"
            >
              <ShieldAlert className="w-3.5 h-3.5 text-[#FF5C68]" />
              AquaAwareness Species Guide
            </button>
            <button
              type="button"
              onClick={() => void fetchHazards(true)}
              disabled={loading}
              className="px-3.5 py-1.5 rounded-xl bg-[#00D5FF] hover:bg-[#00E0B8] text-[#061522] font-semibold text-xs inline-flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
            >
              {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
              Refresh Live Data
            </button>
          </>
        }
      />

      {/* Section 15 Official Disclaimer */}
      <div className="rounded-2xl border border-[#FFB547]/45 bg-[#FFB547]/10 p-3.5 text-xs text-[#EAF6FF] flex items-start gap-2.5">
        <AlertTriangle className="w-4 h-4 text-[#FFB547] shrink-0 mt-0.5" />
        <span>
          {data?.disclaimer ??
            'Risk classifications are based on available verified records, scientific surveys and official information. Historical records do not confirm current conditions. Green areas are not guaranteed safe, and unknown areas may contain hazards. Always follow official local advisories and safety instructions.'}
        </span>
      </div>

      {error && <ErrorBanner message={error} />}

      {/* Summary KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          { label: 'Verified Hazard Records', val: summary?.verified_hazard_records ?? 0, tone: 'text-[#EAF6FF]' },
          { label: 'Pollution Hotspots', val: summary?.pollution_hotspots ?? 0, tone: 'text-[#FF5C68]' },
          { label: 'Marine Creature Records', val: summary?.marine_creature_records ?? 0, tone: 'text-[#00D5FF]' },
          { label: 'Oil Spill Records', val: summary?.oil_spill_records ?? 0, tone: 'text-[#FFB547]' },
          { label: 'Lower Documented Risk Areas', val: summary?.lower_documented_risk_areas ?? 0, tone: 'text-[#35D07F]' },
          { label: 'Moderate / Unknown Areas', val: summary?.unknown_insufficient_data_areas ?? 0, tone: 'text-[#FDE68A]' },
        ].map((kpi) => (
          <div key={kpi.label} className="glass-panel rounded-2xl p-3.5">
            <div className="text-[11px] text-[#9DB7C9]">{kpi.label}</div>
            <div className={`text-2xl font-bold mt-1 ${kpi.tone}`}>{kpi.val}</div>
          </div>
        ))}
      </div>

      {/* Location Search, Region Presets & Filter Bar */}
      <div className="glass-panel rounded-2xl p-4 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          {/* Focus Regions */}
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-xs text-[#9DB7C9] mr-1 inline-flex items-center gap-1">
              <Compass className="w-3.5 h-3.5 text-[#00D5FF]" /> Region:
            </span>
            {REGION_OPTIONS.map((opt) => {
              const active = !customBbox && region === opt.key;
              return (
                <button
                  key={opt.key}
                  type="button"
                  onClick={() => {
                    setCustomBbox(null);
                    setCustomCenter(null);
                    setRegion(opt.key);
                  }}
                  className={`px-2.5 py-1 rounded-full text-xs border transition-colors cursor-pointer ${
                    active
                      ? 'bg-[#00D5FF] text-[#061522] border-[#00D5FF] font-semibold'
                      : 'bg-[#031422]/70 text-[#9DB7C9] border-[#075985]/60 hover:text-[#EAF6FF]'
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
            {customCenter && (
              <span className="px-2.5 py-1 rounded-full text-xs bg-[#00E0B8]/15 border border-[#00E0B8]/40 text-[#00E0B8] inline-flex items-center gap-1">
                <MapPin className="w-3 h-3" /> {customCenter.label.split(',')[0]}
              </span>
            )}
          </div>

          {/* OpenStreetMap Geocoder Search */}
          <form onSubmit={(e) => void handleGeocodeSearch(e)} className="relative flex items-center gap-2">
            <div className="relative flex-1 min-w-[230px]">
              <Search className="w-3.5 h-3.5 text-[#9DB7C9] absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={locationQuery}
                onChange={(e) => setLocationQuery(e.target.value)}
                placeholder="Search beach, city, state, country..."
                className="w-full rounded-xl bg-[#031422]/85 border border-[#075985]/70 pl-8 pr-3 py-1.5 text-xs text-[#EAF6FF] placeholder:text-[#9DB7C9]/60"
              />
            </div>
            <button
              type="submit"
              disabled={searchingGeo || locationQuery.trim().length < 2}
              className="px-3 py-1.5 rounded-xl bg-[#075985] hover:bg-[#00D5FF] hover:text-[#061522] text-xs font-medium text-[#EAF6FF] disabled:opacity-50 cursor-pointer"
            >
              {searchingGeo ? '...' : 'Locate'}
            </button>

            {geocodeResults.length > 0 && (
              <div className="absolute left-0 top-10 z-50 w-full rounded-xl bg-[#031422] border border-[#00D5FF]/40 shadow-xl overflow-hidden">
                {geocodeResults.map((loc, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => applyGeocodeMatch(loc)}
                    className="w-full text-left px-3 py-2 text-xs text-[#EAF6FF] hover:bg-[#082A40] border-b border-[#075985]/30 last:border-b-0 cursor-pointer"
                  >
                    {loc.display_name}
                  </button>
                ))}
              </div>
            )}
          </form>
        </div>

        {/* 10 Selectable Hazard Layer Pills */}
        <div className="space-y-1.5 pt-2 border-t border-[#075985]/30">
          <div className="text-[11px] text-[#9DB7C9] flex items-center gap-1.5">
            <Layers className="w-3.5 h-3.5 text-[#00D5FF]" />
            Hazard Layers (select one or combine layers):
          </div>
          <div className="flex flex-wrap gap-1.5">
            {LAYER_OPTIONS.map((layer) => {
              const active = selectedCategories.includes(layer.key);
              const count =
                layer.key === 'all'
                  ? summary?.verified_hazard_records ?? 0
                  : summary?.category_counts?.[layer.key] ?? 0;
              return (
                <button
                  key={layer.key}
                  type="button"
                  onClick={() => toggleCategory(layer.key)}
                  className={`px-2.5 py-1 rounded-lg text-[11px] border transition-colors cursor-pointer ${
                    active
                      ? 'bg-[#00D5FF]/20 border-[#00D5FF]/60 text-[#EAF6FF] font-semibold'
                      : 'bg-[#031422]/60 border-[#075985]/45 text-[#9DB7C9] hover:text-[#EAF6FF]'
                  }`}
                >
                  {layer.label} ({count})
                </button>
              );
            })}
          </div>
        </div>

        {/* Risk Level, Date Range, Keyword & Reset */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[#075985]/30 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[#9DB7C9]">Risk Zones:</span>
            {(
              [
                { k: 'red', label: 'Red (High Risk)', cls: 'bg-[#FF5C68]/20 border-[#FF5C68]/60 text-[#FFD1D6]' },
                { k: 'green', label: 'Green (Lower Risk)', cls: 'bg-[#35D07F]/20 border-[#35D07F]/60 text-[#B8F4D3]' },
                { k: 'yellow', label: 'Yellow (Less Risk / Unknown)', cls: 'bg-[#FFB547]/20 border-[#FFB547]/60 text-[#FFE5B8]' },
              ] as const
            ).map((rk) => (
              <button
                key={rk.k}
                type="button"
                onClick={() => toggleRisk(rk.k)}
                className={`px-2.5 py-1 rounded-lg border text-[11px] cursor-pointer ${
                  selectedRisks.includes(rk.k) ? rk.cls : 'bg-[#031422]/60 border-[#075985]/45 text-[#9DB7C9]'
                }`}
              >
                {rk.label}
              </button>
            ))}

            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              aria-label="Filter start date"
              className="rounded-lg bg-[#031422]/85 border border-[#075985]/60 px-2 py-1 text-[11px] text-[#EAF6FF]"
            />
            <span className="text-[#9DB7C9]">to</span>
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              aria-label="Filter end date"
              className="rounded-lg bg-[#031422]/85 border border-[#075985]/60 px-2 py-1 text-[11px] text-[#EAF6FF]"
            />

            <input
              type="text"
              value={keywordFilter}
              onChange={(e) => setKeywordFilter(e.target.value)}
              placeholder="Filter keyword (species, oil, net...)"
              className="rounded-lg bg-[#031422]/85 border border-[#075985]/60 px-2.5 py-1 text-[11px] text-[#EAF6FF] placeholder:text-[#9DB7C9]/60"
            />
          </div>

          <div className="flex items-center gap-2">
            {data?.retrieved_at && (
              <span className="text-[11px] text-[#9DB7C9] font-mono">
                Retrieved: {new Date(data.retrieved_at).toLocaleTimeString()}
              </span>
            )}
            <button
              type="button"
              onClick={resetAllFilters}
              className="px-2.5 py-1 rounded-lg border border-[#075985]/60 text-[#9DB7C9] hover:text-[#EAF6FF] inline-flex items-center gap-1 cursor-pointer"
            >
              <RotateCcw className="w-3 h-3" /> Reset
            </button>
          </div>
        </div>
      </div>

      {/* Warning / Empty Data Banner */}
      {data?.warnings && data.warnings.length > 0 && (
        <div className="rounded-xl border border-[#00D5FF]/35 bg-[#00D5FF]/10 p-3 text-xs text-[#CBE3F4] space-y-1">
          {data.warnings.map((w, i) => (
            <div key={i} className="flex items-start gap-2">
              <Info className="w-4 h-4 text-[#00D5FF] shrink-0 mt-0.5" />
              <span>{w}</span>
            </div>
          ))}
        </div>
      )}

      {/* Map + Selected Marker/Zone Details Panel */}
      {loading && !data ? (
        <LoadingSkeleton lines={6} heightClass="h-16" />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          <div className="lg:col-span-8">
            <AquaSafeLeafletMap
              centerLat={data?.center_lat ?? 14.2}
              centerLon={data?.center_lon ?? 86.0}
              zoom={data?.zoom ?? 5}
              records={data?.records ?? []}
              zones={data?.zones ?? []}
              selectedRecordId={selectedRecord?.id ?? null}
              onSelectRecord={(rec) => {
                setSelectedRecord(rec);
                setSelectedZone(null);
              }}
              onSelectZone={(z) => {
                setSelectedZone(z);
                setSelectedRecord(null);
              }}
            />
          </div>

          {/* Interactive Details Panel */}
          <div className="lg:col-span-4 glass-panel rounded-2xl p-4 sm:p-5 space-y-3 text-xs max-h-[560px] overflow-y-auto">
            {selectedZone ? (
              <>
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`px-2.5 py-0.5 rounded-full font-semibold text-[11px] border ${
                      selectedZone.risk_level === 'red'
                        ? 'bg-[#FF5C68]/20 border-[#FF5C68]/50 text-[#FFD1D6]'
                        : selectedZone.risk_level === 'green'
                          ? 'bg-[#35D07F]/20 border-[#35D07F]/50 text-[#B8F4D3]'
                          : 'bg-[#FFB547]/20 border-[#FFB547]/50 text-[#FFE5B8]'
                    }`}
                  >
                    {selectedZone.risk_label}
                  </span>
                  <span className="text-[#9DB7C9] font-mono">
                    {selectedZone.center_lat}, {selectedZone.center_lon}
                  </span>
                </div>
                <h2 className="text-base font-bold text-[#EAF6FF]">{selectedZone.label}</h2>
                <p className="text-[#CBE3F4] leading-relaxed">{selectedZone.evidence_summary}</p>
                <div className="space-y-1.5 pt-2 border-t border-[#075985]/35 text-[#9DB7C9]">
                  <div><strong className="text-[#EAF6FF]">Records in Zone:</strong> {selectedZone.record_count}</div>
                  <div><strong className="text-[#EAF6FF]">Survey Window:</strong> {selectedZone.time_period}</div>
                  <div><strong className="text-[#EAF6FF]">Coverage:</strong> {selectedZone.monitoring_coverage}</div>
                  <div>
                    <strong className="text-[#EAF6FF]">Categories:</strong>{' '}
                    {selectedZone.categories.length > 0 ? selectedZone.categories.join(', ') : 'None recorded'}
                  </div>
                </div>
              </>
            ) : selectedRecord ? (
              <>
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <span
                    className={`px-2.5 py-0.5 rounded-full font-semibold text-[11px] border ${
                      selectedRecord.risk_level === 'red'
                        ? 'bg-[#FF5C68]/20 border-[#FF5C68]/50 text-[#FFD1D6]'
                        : selectedRecord.risk_level === 'green'
                          ? 'bg-[#35D07F]/20 border-[#35D07F]/50 text-[#B8F4D3]'
                          : 'bg-[#FFB547]/20 border-[#FFB547]/50 text-[#FFE5B8]'
                    }`}
                  >
                    {selectedRecord.risk_label}
                  </span>
                  <span className="px-2 py-0.5 rounded-md bg-[#031422] border border-[#075985] text-[10px] text-[#00D5FF]">
                    {selectedRecord.status_type}
                  </span>
                </div>

                <div>
                  <div className="text-[11px] text-[#00E0B8] font-medium">{selectedRecord.category_label}</div>
                  <h2 className="text-base font-bold text-[#EAF6FF] mt-0.5">{selectedRecord.hazard_name}</h2>
                </div>

                <div className="space-y-1.5 pt-2 border-t border-[#075985]/35 text-[#9DB7C9]">
                  <div><strong className="text-[#EAF6FF]">Location:</strong> {selectedRecord.location_name}</div>
                  <div>
                    <strong className="text-[#EAF6FF]">Coordinates:</strong>{' '}
                    <span className="font-mono text-[#00D5FF]">
                      {selectedRecord.latitude.toFixed(4)}, {selectedRecord.longitude.toFixed(4)}
                    </span>
                  </div>
                  <div>
                    <strong className="text-[#EAF6FF]">Scientific Name:</strong>{' '}
                    <span className="italic">{fieldOrUnavailable(selectedRecord.scientific_name)}</span>
                  </div>
                  <div>
                    <strong className="text-[#EAF6FF]">Pollution Type:</strong>{' '}
                    {fieldOrUnavailable(selectedRecord.pollution_type)}
                  </div>
                  <div>
                    <strong className="text-[#EAF6FF]">Observation / Survey Result:</strong>{' '}
                    {fieldOrUnavailable(
                      selectedRecord.observation_value,
                      selectedRecord.measurement_unit ? ` ${selectedRecord.measurement_unit}` : '',
                    )}
                  </div>
                  <div>
                    <strong className="text-[#EAF6FF]">Recorded Date:</strong>{' '}
                    {fieldOrUnavailable(selectedRecord.recorded_date)}
                  </div>
                  <div>
                    <strong className="text-[#EAF6FF]">Risk Assessment:</strong>{' '}
                    {selectedRecord.risk_assessment_status}
                    {selectedRecord.risk_score != null ? ` (${selectedRecord.risk_score}/100)` : ''}
                  </div>
                  <div>
                    <strong className="text-[#EAF6FF]">Depth / Uncertainty:</strong>{' '}
                    {selectedRecord.depth_m != null ? `${selectedRecord.depth_m} m depth` : 'Depth unavailable'} ·{' '}
                    {selectedRecord.coordinate_uncertainty_m != null
                      ? `±${Math.round(selectedRecord.coordinate_uncertainty_m)} m`
                      : 'Uncertainty unavailable'}
                  </div>
                  <div>
                    <strong className="text-[#EAF6FF]">Data Quality:</strong>{' '}
                    {fieldOrUnavailable(selectedRecord.data_quality)}
                  </div>
                  <div>
                    <strong className="text-[#EAF6FF]">Source Org:</strong> {selectedRecord.source_org}
                  </div>
                  <div>
                    <strong className="text-[#EAF6FF]">Dataset / ID:</strong> {selectedRecord.dataset_name} (
                    <code>{selectedRecord.source_record_id}</code>)
                  </div>
                </div>

                <div className="rounded-xl bg-[#031422]/75 border border-[#00D5FF]/20 p-2.5 text-[#CBE3F4]">
                  <strong className="text-[#00E0B8]">Safety Precaution:</strong> {selectedRecord.safety_precautions}
                </div>

                {selectedRecord.source_url && (
                  <a
                    href={selectedRecord.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 text-[#00D5FF] hover:underline font-medium"
                  >
                    View Original Source Record <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                )}
              </>
            ) : (
              <div className="py-12 text-center text-[#9DB7C9] space-y-2">
                <MapPin className="w-7 h-7 mx-auto text-[#FFB547]" />
                <div className="font-semibold text-[#EAF6FF]">No Marker Selected / No Verified Records Here</div>
                <p className="text-[11px]">
                  Click any marker or zone circle on the map to inspect verified details, or expand region scope to Bay of Bengal / Global Waters.
                </p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Pollution & Hotspot Breakdown + How Risk Levels Are Calculated */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="glass-panel rounded-2xl p-5 space-y-3">
          <h2 className="text-base font-semibold text-[#EAF6FF] flex items-center gap-2">
            <Flame className="w-4 h-4 text-[#FF5C68]" />
            Verified Pollution &amp; Environmental Breakdown
          </h2>
          {pollutionBreakdown.length > 0 ? (
            <div className="space-y-2 text-xs">
              {pollutionBreakdown.map((item) => {
                const dates = [...item.dates].sort();
                return (
                  <div
                    key={item.label}
                    className="glass-subtle rounded-xl p-3 flex flex-wrap items-center justify-between gap-2"
                  >
                    <div>
                      <div className="font-semibold text-[#EAF6FF]">{item.label}</div>
                      <div className="text-[11px] text-[#9DB7C9]">
                        Units: {item.units.size > 0 ? Array.from(item.units).join(', ') : 'Categorical / Incident count'} ·{' '}
                        {dates.length >= 2 ? `${dates[0]} → ${dates[dates.length - 1]}` : dates[0] ?? 'Date unavailable'}
                      </div>
                    </div>
                    <span className="px-2.5 py-1 rounded-lg bg-[#031422] border border-[#00D5FF]/25 font-mono text-[#00D5FF]">
                      {item.count} records
                    </span>
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="text-xs text-[#9DB7C9]">
              No documented pollution survey measurements in the current filter scope.
            </p>
          )}
        </div>

        <div className="glass-panel rounded-2xl p-5 space-y-3">
          <h2 className="text-base font-semibold text-[#EAF6FF] flex items-center gap-2">
            <Info className="w-4 h-4 text-[#00D5FF]" />
            How Risk Levels Are Calculated
          </h2>
          <p className="text-xs text-[#CBE3F4] leading-relaxed">
            {data?.methodology ??
              'Evidence-based scoring evaluates hazard severity, measured microplastic concentration classes, official incident logs, recency, and survey coverage.'}
          </p>
          <ul className="space-y-1.5 text-xs text-[#9DB7C9]">
            <li>
              <strong className="text-[#FF5C68]">RED (High Documented Risk):</strong> High/Very High microplastic hotspots, recent (&ge;2005) dangerous species or species-level HAB logs, and Oil/Chemical spill incidents.
            </li>
            <li>
              <strong className="text-[#35D07F]">GREEN (Lower Documented Risk):</strong> Assigned strictly where scientific surveys report Low / Very Low measurements—applies only to surveyed medium &amp; dates; never guaranteed safe.
            </li>
            <li>
              <strong className="text-[#FFB547]">YELLOW (Moderate / Outdated / Unknown Data):</strong> Shown for moderate (below-High) measurements, outdated (&lt;2005) or undated historical logs, and unmonitored grid sectors.
            </li>
          </ul>
        </div>
      </div>
    </div>
  );
};
