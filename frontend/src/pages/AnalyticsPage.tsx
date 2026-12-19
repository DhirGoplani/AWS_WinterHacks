import { BarChart3, Info } from 'lucide-react';
import { useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  useAnalyticsCoverage,
  useAnalyticsHourly,
  useAnalyticsTrends,
  useNearbyStations,
} from '../api/hooks';
import { LocationSearch, type SelectedLocation } from '../components/LocationSearch';
import { CardSkeleton, EmptyState, ErrorBanner } from '../components/StateViews';
import { useTheme } from '../context/ThemeContext';
import { formatTimestamp } from '../utils/evidence';

const RANGE_OPTIONS = [
  { label: '24 Hours', hours: 24 },
  { label: '72 Hours', hours: 72 },
  { label: '7 Days', hours: 168 },
];

export function AnalyticsPage() {
  const { theme } = useTheme();
  const [rangeHours, setRangeHours] = useState<number>(72);
  const [location, setLocation] = useState<SelectedLocation | null>(null);
  const [stationId, setStationId] = useState<string>('');

  const chartColors =
    theme === 'dark'
      ? {
          grid: '#304536',
          axis: '#C4CCBF',
          tooltipBg: '#1A3023',
          tooltipBorder: '#304536',
          tooltipText: '#F3F0E5',
          primary: '#9EAD9C',
          secondary: '#36563C',
          tertiary: '#BD8968',
        }
      : {
          grid: '#D5D9CD',
          axis: '#5D665A',
          tooltipBg: '#FAF9F3',
          tooltipBorder: '#D5D9CD',
          tooltipText: '#172B20',
          primary: '#203B2C',
          secondary: '#294632',
          tertiary: '#A96543',
        };

  const coverageQuery = useAnalyticsCoverage({
    latitude: location?.lat ?? null,
    longitude: location?.lon ?? null,
    radius_km: location ? 50 : undefined,
  });

  const stationsQuery = useNearbyStations({
    latitude: location?.lat ?? null,
    longitude: location?.lon ?? null,
    radius_km: 50,
    enabled: Boolean(location),
  });

  const activeStationId =
    stationId.trim() || stationsQuery.data?.[0]?.station_id || null;

  const hourlyQuery = useAnalyticsHourly({
    station_id: activeStationId,
    range_hours: rangeHours,
  });

  const trendsQuery = useAnalyticsTrends({
    station_id: activeStationId,
    range_hours: rangeHours,
  });

  const hourlyData = useMemo(() => {
    if (!hourlyQuery.data?.points) return [];
    return hourlyQuery.data.points.map((pt) => ({
      time: new Date(pt.hour_utc).toLocaleString([], {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
      }),
      avg_aqi: pt.avg_aqi ?? null,
      avg_pm25: pt.avg_pm25 ?? null,
      avg_pm10: pt.avg_pm10 ?? null,
    }));
  }, [hourlyQuery.data]);

  const stationComparisons = trendsQuery.data?.station_comparisons ?? [];
  const coverage = coverageQuery.data;

  return (
    <div className="space-y-6">
      <header className="border-b border-[var(--border-subtle)] pb-5">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
          <div>
            <span className="inline-flex items-center gap-1.5 text-[12px] font-medium uppercase tracking-[0.12em] text-[var(--accent-terracotta)]">
              <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-terracotta)]" />
              Historical Insights
            </span>
            <h1 className="mt-2 cp-page-title text-[var(--text-heading)]">
              Environmental Analytics
            </h1>
            <p className="mt-2 max-w-2xl text-[15px] sm:text-[16px] leading-[1.6] text-[var(--text-secondary)]">
              Historical AQI trends, pollutant profiles, and station observation coverage.
            </p>
          </div>

          <div className="inline-flex rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] p-1 self-start">
            {RANGE_OPTIONS.map((opt) => (
              <button
                key={opt.hours}
                type="button"
                onClick={() => setRangeHours(opt.hours)}
                className={`rounded-md px-3 py-1.5 text-[13px] font-medium cursor-pointer transition-colors ${
                  rangeHours === opt.hours
                    ? 'bg-[var(--accent-primary)] text-[var(--text-on-accent)]'
                    : 'text-[var(--text-secondary)] hover:text-[var(--text-main)]'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>
      </header>

      {/* Scope Filters */}
      <section className="cp-panel-sage p-4 sm:p-5 grid grid-cols-1 md:grid-cols-12 gap-3.5">
        <div className="md:col-span-6">
          <label className="block text-[13px] font-medium text-[var(--text-main)] mb-1.5">
            Find Stations Near Location
          </label>
          <LocationSearch
            value={location}
            onSelect={(loc) => {
              setLocation(loc);
              setStationId('');
            }}
            placeholder="Search city to list nearby stations…"
          />
        </div>

        <div className="md:col-span-6">
          <label htmlFor="ana-station" className="block text-[13px] font-medium text-[var(--text-main)] mb-1.5">
            Monitoring Station
          </label>
          {stationsQuery.data && stationsQuery.data.length > 0 ? (
            <select
              id="ana-station"
              value={activeStationId ?? ''}
              onChange={(e) => setStationId(e.target.value)}
              className="cp-input h-10 w-full px-3 text-sm"
            >
              {stationsQuery.data.map((s) => (
                <option key={s.station_id} value={s.station_id}>
                  {s.name}
                </option>
              ))}
            </select>
          ) : (
            <input
              id="ana-station"
              type="text"
              value={stationId}
              onChange={(e) => setStationId(e.target.value)}
              placeholder="Search a location on the left or enter a station_id"
              className="cp-input h-10 w-full px-3 text-sm"
            />
          )}
        </div>
      </section>

      {/* Explicit Historical Disclaimer */}
      <div className="cp-section-forest px-5 py-3.5 text-[13px] sm:text-sm text-[var(--hero-muted)] flex items-start gap-2.5">
        <Info className="h-4 w-4 text-[var(--accent-terracotta)] shrink-0 mt-0.5" aria-hidden="true" />
        <span>
          <strong className="font-semibold text-[var(--hero-text)]">Historical observations only:</strong>{' '}
          Charts display recorded station measurements with actual observation gaps preserved (no interpolation) and are not future AQI forecasts.
        </span>
      </div>

      {/* Data Coverage Summary */}
      {coverageQuery.isLoading ? (
        <CardSkeleton rows={1} />
      ) : coverageQuery.isError ? (
        <ErrorBanner
          error={coverageQuery.error}
          title="Coverage endpoint unavailable"
          onRetry={() => coverageQuery.refetch()}
        />
      ) : coverage ? (
        <section className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
          <div className="cp-card-sage p-4">
            <p className="text-[13px] text-[var(--text-secondary)]">Stations Covered</p>
            <p className="mt-1 font-editorial cp-data-value text-[var(--text-heading)]">
              {coverage.total_stations}
            </p>
            {coverage.active_stations != null && (
              <p className="text-[13px] text-[var(--text-secondary)] tabular-nums">
                {coverage.active_stations} evaluated
              </p>
            )}
          </div>
          <div className="cp-card p-4">
            <p className="text-[13px] text-[var(--text-secondary)]">Observed Readings</p>
            <p className="mt-1 font-editorial cp-data-value text-[var(--text-heading)]">
              {coverage.total_observations.toLocaleString()}
            </p>
          </div>
          <div className="cp-card-sage p-4">
            <p className="text-[13px] text-[var(--text-secondary)]">
              {coverage.earliest_observation_at ? 'Earliest Observation' : 'Fresh & Aging'}
            </p>
            {coverage.earliest_observation_at ? (
              <p className="mt-1.5 text-[15px] font-semibold text-[var(--text-main)]">
                {formatTimestamp(coverage.earliest_observation_at)}
              </p>
            ) : (
              <>
                <p className="mt-1 font-editorial cp-data-value text-[var(--text-heading)]">
                  {(coverage.fresh_count ?? 0) + (coverage.aging_count ?? 0)}
                </p>
                <p className="text-[13px] text-[var(--text-secondary)] tabular-nums">
                  {coverage.fresh_count ?? 0} fresh · {coverage.aging_count ?? 0} aging
                </p>
              </>
            )}
          </div>
          <div className="cp-card p-4">
            <p className="text-[13px] text-[var(--text-secondary)]">
              {coverage.latest_observation_at ? 'Latest Observation' : 'Stale / Missing'}
            </p>
            {coverage.latest_observation_at ? (
              <p className="mt-1.5 text-[15px] font-semibold text-[var(--text-main)]">
                {formatTimestamp(coverage.latest_observation_at)}
              </p>
            ) : (
              <>
                <p className="mt-1 font-editorial cp-data-value text-[var(--text-heading)]">
                  {(coverage.stale_count ?? 0) +
                    (coverage.very_stale_count ?? 0) +
                    (coverage.missing_or_unknown_count ?? 0)}
                </p>
                <p className="text-[13px] text-[var(--text-secondary)] tabular-nums">
                  {coverage.very_stale_count ?? 0} very stale · {coverage.retention_days ?? 7}d window
                </p>
              </>
            )}
          </div>
        </section>
      ) : null}

      {/* Station Hourly & Pollutant Charts */}
      {!activeStationId ? (
        <EmptyState
          icon={<BarChart3 className="h-5 w-5" />}
          title="Select a station to view historical trends"
          description="Search for a city above to populate nearby monitoring stations, or enter a station ID to inspect hourly AQI and pollutant trends."
        />
      ) : (
        <>
          <section className="cp-card p-5 sm:p-6 space-y-3">
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-3">
              <h2 className="cp-card-title text-[var(--text-heading)]">
                Historical Hourly AQI
              </h2>
              <span className="text-[13px] text-[var(--text-secondary)]">Last {rangeHours}h</span>
            </div>

            {hourlyQuery.isLoading ? (
              <div className="h-64 animate-pulse rounded-xl bg-[var(--bg-secondary)]" />
            ) : hourlyQuery.isError ? (
              <ErrorBanner error={hourlyQuery.error} onRetry={() => hourlyQuery.refetch()} />
            ) : hourlyData.length === 0 ? (
              <EmptyState
                icon={<BarChart3 className="h-5 w-5" />}
                title="No hourly observations available"
                description="No hourly AQI data was returned for this station and time range."
              />
            ) : (
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={hourlyData} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke={chartColors.grid} strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="time" tick={{ fontSize: 12, fill: chartColors.axis }} minTickGap={24} />
                    <YAxis tick={{ fontSize: 12, fill: chartColors.axis }} width={40} />
                    <Tooltip
                      contentStyle={{
                        borderRadius: 10,
                        backgroundColor: chartColors.tooltipBg,
                        borderColor: chartColors.tooltipBorder,
                        color: chartColors.tooltipText,
                        fontSize: 12,
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12, color: chartColors.axis }} />
                    <Line
                      type="monotone"
                      dataKey="avg_aqi"
                      name="Hourly Avg AQI"
                      stroke={chartColors.primary}
                      strokeWidth={2}
                      dot={false}
                      connectNulls={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="avg_pm25"
                      name="Hourly Avg PM2.5"
                      stroke={chartColors.secondary}
                      strokeWidth={1.75}
                      dot={false}
                      connectNulls={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="avg_pm10"
                      name="Hourly Avg PM10"
                      stroke={chartColors.tertiary}
                      strokeWidth={1.5}
                      dot={false}
                      connectNulls={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </section>

          {stationComparisons.length > 0 && (
            <section className="cp-card p-5 sm:p-6 space-y-3">
              <h2 className="cp-card-title text-[var(--text-heading)] border-b border-[var(--border-subtle)] pb-3">
                Station Summary (Average vs Peak AQI)
              </h2>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={stationComparisons}
                    margin={{ top: 8, right: 16, left: 0, bottom: 8 }}
                  >
                    <CartesianGrid stroke={chartColors.grid} strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="station_name" tick={{ fontSize: 12, fill: chartColors.axis }} />
                    <YAxis tick={{ fontSize: 12, fill: chartColors.axis }} width={40} />
                    <Tooltip
                      contentStyle={{
                        borderRadius: 10,
                        backgroundColor: chartColors.tooltipBg,
                        borderColor: chartColors.tooltipBorder,
                        color: chartColors.tooltipText,
                        fontSize: 12,
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12, color: chartColors.axis }} />
                    <Bar dataKey="avg_aqi" name="Average AQI" fill={chartColors.secondary} radius={[6, 6, 0, 0]} />
                    <Bar dataKey="latest_aqi" name="Peak AQI" fill={chartColors.primary} radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
