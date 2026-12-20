import { Compass, Radio, Wind } from 'lucide-react';
import { useMemo, useState } from 'react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useNearbyStations, useStation, useStationHistory } from '../api/hooks';
import { LeafletMap } from '../components/LeafletMap';
import { LocationSearch, type SelectedLocation } from '../components/LocationSearch';
import { CardSkeleton, EmptyState, ErrorBanner } from '../components/StateViews';
import { AqiBadge, FreshnessBadge } from '../components/StatusIndicators';
import { useTheme } from '../context/ThemeContext';
import type { FreshnessStatus } from '../types/api';
import {
  POLLUTANT_META,
  classifyFreshness,
  extractPollutant,
  formatDistanceKm,
  formatTimestamp,
} from '../utils/evidence';

const QUICK_CITIES: SelectedLocation[] = [
  { label: 'Indore, Madhya Pradesh', lat: 22.7243, lon: 75.8797 },
  { label: 'Ahmedabad, Gujarat', lat: 23.0215, lon: 72.5801 },
  { label: 'Delhi, India', lat: 28.6139, lon: 77.209 },
  { label: 'Mumbai, Maharashtra', lat: 19.076, lon: 72.8777 },
  { label: 'Bengaluru, Karnataka', lat: 12.9716, lon: 77.5946 },
];

export function AirQualityPage() {
  const { theme } = useTheme();
  const [location, setLocation] = useState<SelectedLocation | null>(null);
  const [freshnessFilter, setFreshnessFilter] = useState<'all' | FreshnessStatus>('all');
  const [selectedStationId, setSelectedStationId] = useState<string | null>(null);

  const chartColors =
    theme === 'dark'
      ? {
          grid: '#304536',
          axis: '#C4CCBF',
          tooltipBg: '#1A3023',
          tooltipBorder: '#304536',
          tooltipText: '#F3F0E5',
          aqi: '#9EAD9C',
          pm25: '#BD8968',
        }
      : {
          grid: '#D5D9CD',
          axis: '#5D665A',
          tooltipBg: '#FAF9F3',
          tooltipBorder: '#D5D9CD',
          tooltipText: '#172B20',
          aqi: '#203B2C',
          pm25: '#A96543',
        };

  const {
    data: stations = [],
    isLoading,
    isError,
    error,
    refetch,
  } = useNearbyStations({
    latitude: location?.lat ?? null,
    longitude: location?.lon ?? null,
    radius_km: 50,
    enabled: Boolean(location),
  });

  const filteredStations = useMemo(() => {
    if (freshnessFilter === 'all') return stations;
    return stations.filter(
      (st) =>
        classifyFreshness(st.last_observed_at, st.reading_age_minutes, st.freshness) ===
        freshnessFilter
    );
  }, [stations, freshnessFilter]);

  const baseActiveStation =
    filteredStations.find((s) => s.station_id === selectedStationId) ??
    filteredStations[0] ??
    null;

  const stationDetailQuery = useStation(baseActiveStation?.station_id);

  const activeStation = useMemo(() => {
    if (!baseActiveStation) return null;
    const detail = stationDetailQuery.data;
    if (!detail) return baseActiveStation;
    return {
      ...baseActiveStation,
      aqi: baseActiveStation.aqi ?? detail.aqi ?? null,
      aqi_category: baseActiveStation.aqi_category ?? detail.aqi_category ?? null,
      pollutants: baseActiveStation.pollutants ?? detail.pollutants ?? null,
      source: baseActiveStation.source ?? detail.source ?? null,
      last_observed_at: baseActiveStation.last_observed_at ?? detail.last_observed_at ?? null,
      reading_age_minutes:
        baseActiveStation.reading_age_minutes ?? detail.reading_age_minutes ?? null,
      freshness: baseActiveStation.freshness ?? detail.freshness ?? null,
    };
  }, [baseActiveStation, stationDetailQuery.data]);

  const enrichedStations = filteredStations;

  const historyQuery = useStationHistory(activeStation?.station_id, 24);

  const chartData = useMemo(() => {
    if (!historyQuery.data?.points) return [];
    return historyQuery.data.points.map((pt) => ({
      time: new Date(pt.ts_utc).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      aqi: pt.aqi ?? null,
      pm25: pt.pm25 ?? null,
      pm10: pt.pm10 ?? null,
    }));
  }, [historyQuery.data]);

  return (
    <div className="space-y-6">
      <header className="border-b border-[var(--border-subtle)] pb-5">
        <span className="inline-flex items-center gap-1.5 text-[12px] font-medium uppercase tracking-[0.12em] text-[var(--accent-terracotta)]">
          <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-terracotta)]" />
          Station Network
        </span>
        <h1 className="mt-2 cp-page-title text-[var(--text-heading)]">
          Air Quality Monitoring
        </h1>
        <p className="mt-2 max-w-2xl text-[15px] sm:text-[16px] leading-[1.6] text-[var(--text-secondary)]">
          Compare nearby monitoring stations, pollutant readings, observation freshness, and recent station history.
        </p>
      </header>

      {/* Controls */}
      <section className="cp-panel-sage p-4 sm:p-5 space-y-3">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3.5 items-end">
          <div className="md:col-span-7">
            <label className="block text-[13px] font-medium text-[var(--text-main)] mb-1.5">
              Location
            </label>
            <LocationSearch
              value={location}
              onSelect={(loc) => setLocation(loc)}
              placeholder="Search city or area for nearby stations…"
            />
          </div>

          <div className="md:col-span-5">
            <label className="block text-[13px] font-medium text-[var(--text-main)] mb-1.5">
              Freshness Filter
            </label>
            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  ['all', 'All'],
                  ['fresh', 'Fresh'],
                  ['aging', 'Aging'],
                  ['stale', 'Stale'],
                  ['very_stale', 'Very stale'],
                ] as const
              ).map(([val, label]) => (
                <button
                  key={val}
                  type="button"
                  onClick={() => setFreshnessFilter(val)}
                  className={`h-10 rounded-lg border px-3 text-[13px] font-medium cursor-pointer transition-colors ${
                    freshnessFilter === val
                      ? 'border-[var(--accent-primary)] bg-[var(--accent-primary)] text-[var(--text-on-accent)]'
                      : 'border-[var(--border-subtle)] bg-[var(--bg-card)] text-[var(--text-main)] hover:border-[var(--border-strong)]'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 pt-1 text-[13px]">
          <span className="text-[var(--text-secondary)]">Quick select:</span>
          {QUICK_CITIES.map((city) => (
            <button
              key={city.label}
              type="button"
              onClick={() => setLocation(city)}
              className={`rounded-full border px-3 py-1 font-medium transition-colors cursor-pointer ${
                location?.label === city.label
                  ? 'border-[var(--accent-primary)] bg-[var(--accent-primary)] text-[var(--text-on-accent)]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-card)] text-[var(--text-main)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-sage)]'
              }`}
            >
              {city.label.split(',')[0]}
            </button>
          ))}
        </div>
      </section>

      {/* Mutually Exclusive States */}
      {!location ? (
        <EmptyState
          icon={<Compass className="h-5 w-5" />}
          title="Select a location to view monitoring stations"
          description="Search for a city, use your current location, or pick a quick-select city above to inspect nearby air-quality stations."
        />
      ) : isLoading ? (
        <CardSkeleton rows={3} />
      ) : isError ? (
        <ErrorBanner error={error} onRetry={() => refetch()} />
      ) : filteredStations.length === 0 ? (
        <EmptyState
          icon={<Wind className="h-5 w-5" />}
          title="No monitoring stations found"
          description="No stations matched the selected location and freshness filter. Try clearing the freshness filter or searching another city."
        />
      ) : (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            <div className="lg:col-span-5">
              <LeafletMap
                grounds={[]}
                stations={enrichedStations}
                center={location}
                selectedStationId={activeStation?.station_id ?? null}
                onSelectStation={(id) => setSelectedStationId(id)}
                onLocateUser={(coords) => setLocation(coords)}
                heightClass="h-[360px] lg:h-[440px]"
              />
            </div>

            <div className="lg:col-span-7 cp-card overflow-hidden">
              <div className="border-b border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-4 py-3 flex items-center justify-between">
                <h2 className="text-[15px] font-semibold text-[var(--text-heading)]">
                  Nearby Stations ({enrichedStations.length})
                </h2>
                <span className="text-[13px] text-[var(--text-secondary)]">Select a row to inspect history</span>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-[13px]">
                  <thead className="border-b border-[var(--border-subtle)] bg-[var(--bg-sage)] text-[var(--text-main)]">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Station</th>
                      <th className="px-3 py-2.5 font-medium">AQI</th>
                      <th className="px-3 py-2.5 font-medium">PM2.5 / PM10</th>
                      <th className="px-3 py-2.5 font-medium">Distance</th>
                      <th className="px-3 py-2.5 font-medium">Freshness</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {enrichedStations.map((st) => {
                      const isSelected = activeStation?.station_id === st.station_id;
                      const pm25 = extractPollutant(st.pollutants?.pm25, 'µg/m³');
                      const pm10 = extractPollutant(st.pollutants?.pm10, 'µg/m³');
                      return (
                        <tr
                          key={st.station_id}
                          onClick={() => setSelectedStationId(st.station_id)}
                          className={`cursor-pointer transition-colors ${
                            isSelected ? 'bg-[var(--bg-sage)]' : 'hover:bg-[var(--bg-secondary)]'
                          }`}
                        >
                          <td className="px-4 py-3">
                            <p className="font-medium text-[var(--text-main)]">{st.name}</p>
                            <p className="text-xs text-[var(--text-secondary)]">
                              {formatTimestamp(st.last_observed_at)}
                            </p>
                          </td>
                          <td className="px-3 py-3 whitespace-nowrap">
                            <AqiBadge aqi={st.aqi} category={st.aqi_category} size="sm" />
                          </td>
                          <td className="px-3 py-3 tabular-nums text-[var(--text-main)] whitespace-nowrap">
                            {pm25 ? pm25.value.toFixed(0) : '—'} /{' '}
                            {pm10 ? pm10.value.toFixed(0) : '—'}
                          </td>
                          <td className="px-3 py-3 tabular-nums text-[var(--text-secondary)] whitespace-nowrap">
                            {formatDistanceKm(st.distance_km)}
                          </td>
                          <td className="px-3 py-3 whitespace-nowrap">
                            <FreshnessBadge
                              observedAt={st.last_observed_at}
                              ageMinutes={st.reading_age_minutes}
                              status={st.freshness}
                            />
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {activeStation && (
            <section className="cp-card p-5 sm:p-6 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-3">
                <div>
                  <div className="flex items-center gap-2">
                    <Radio className="h-4 w-4 text-[var(--accent-terracotta)]" />
                    <h2 className="cp-card-title text-[var(--text-heading)]">
                      {activeStation.name}
                    </h2>
                  </div>
                  <p className="mt-0.5 text-[13px] text-[var(--text-secondary)]">
                    Last observed: {formatTimestamp(activeStation.last_observed_at)} · Source:{' '}
                    {activeStation.source || 'CPCB / OGD'}
                  </p>
                </div>
                <AqiBadge aqi={activeStation.aqi} category={activeStation.aqi_category} />
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5">
                {POLLUTANT_META.map((m) => {
                  const val = extractPollutant(activeStation.pollutants?.[m.key], m.defaultUnit);
                  return (
                    <div
                      key={m.key}
                      className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-2.5"
                    >
                      <span className="text-xs text-[var(--text-secondary)]">{m.label}</span>
                      <p className="mt-0.5 text-sm font-semibold text-[var(--text-main)] tabular-nums">
                        {val ? `${val.value.toFixed(1)} ${val.unit}` : 'Unavailable'}
                      </p>
                    </div>
                  );
                })}
              </div>

              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)] mb-2">
                  Recent Station Readings (24h — Observed Only, Gaps Preserved)
                </h3>
                {historyQuery.isLoading ? (
                  <div className="h-56 animate-pulse rounded-xl bg-[var(--bg-secondary)]" />
                ) : historyQuery.isError ? (
                  <ErrorBanner
                    error={historyQuery.error}
                    onRetry={() => historyQuery.refetch()}
                  />
                ) : chartData.length === 0 ? (
                  <p className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-4 text-[13px] text-[var(--text-secondary)]">
                    No historical observations returned for this station in the last 24 hours.
                  </p>
                ) : (
                  <div className="h-60 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={chartData} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                        <CartesianGrid stroke={chartColors.grid} strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="time" tick={{ fontSize: 12, fill: chartColors.axis }} />
                        <YAxis tick={{ fontSize: 12, fill: chartColors.axis }} width={36} />
                        <Tooltip
                          contentStyle={{
                            borderRadius: 10,
                            backgroundColor: chartColors.tooltipBg,
                            borderColor: chartColors.tooltipBorder,
                            color: chartColors.tooltipText,
                            fontSize: 12,
                          }}
                        />
                        <Line
                          type="monotone"
                          dataKey="aqi"
                          name="AQI"
                          stroke={chartColors.aqi}
                          strokeWidth={2}
                          dot={{ r: 2.5, fill: chartColors.aqi }}
                          connectNulls={false}
                        />
                        <Line
                          type="monotone"
                          dataKey="pm25"
                          name="PM2.5"
                          stroke={chartColors.pm25}
                          strokeWidth={1.75}
                          dot={false}
                          connectNulls={false}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
