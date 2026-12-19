import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Cloud,
  Droplets,
  Info,
  MapPin,
  Radio,
  ShieldCheck,
  Thermometer,
  Wind,
} from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import {
  useGroundDetail,
  useGroundEnvironment,
  useGroundRecommendation,
  useGroundStations,
} from '../api/hooks';
import { LeafletMap } from '../components/LeafletMap';
import { CardSkeleton, EmptyState, ErrorBanner } from '../components/StateViews';
import {
  AccessVerificationBadge,
  AqiBadge,
  AssessmentBadge,
  ConfidenceBadge,
  FreshnessBadge,
} from '../components/StatusIndicators';
import type { GroundDetailResponse, GroundSummary } from '../types/api';
import {
  POLLUTANT_META,
  extractPollutant,
  formatAccessStatus,
  formatDistanceKm,
  formatNumberOrUnavailable,
  formatReadingAge,
  formatTimestamp,
  formatVerificationStatus,
  getReadingAgeMinutes,
} from '../utils/evidence';

function isDetailWrapper(
  data: GroundDetailResponse | GroundSummary | undefined
): data is GroundDetailResponse {
  return Boolean(data && typeof data === 'object' && 'ground' in data);
}

export function GroundDetailPage() {
  const { groundId } = useParams<{ groundId: string }>();

  const detailQuery = useGroundDetail(groundId);
  const envQuery = useGroundEnvironment(groundId);
  const stationsQuery = useGroundStations(groundId);
  const recQuery = useGroundRecommendation(groundId);

  const rawDetail = detailQuery.data;
  const ground: GroundSummary | undefined = isDetailWrapper(rawDetail)
    ? rawDetail.ground
    : rawDetail;

  const env =
    envQuery.data ?? (isDetailWrapper(rawDetail) ? rawDetail.environment : undefined);
  const stationsData =
    stationsQuery.data ?? (isDetailWrapper(rawDetail) ? rawDetail.stations : undefined);
  const recommendation =
    recQuery.data ?? (isDetailWrapper(rawDetail) ? rawDetail.recommendation : undefined);

  if (detailQuery.isLoading) {
    return <CardSkeleton rows={3} />;
  }

  if (detailQuery.isError) {
    return (
      <div className="space-y-4">
        <Link
          to="/explore"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-[var(--accent-primary)] hover:underline"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Explore Grounds
        </Link>
        <ErrorBanner error={detailQuery.error} onRetry={() => detailQuery.refetch()} />
      </div>
    );
  }

  if (!ground) {
    return (
      <EmptyState
        icon={<MapPin className="h-5 w-5" />}
        title="Ground not found"
        description="We could not locate details for this cricket ground."
        action={
          <Link
            to="/explore"
            className="cp-btn-primary px-4 py-2 text-sm font-medium"
          >
            Browse Grounds
          </Link>
        }
      />
    );
  }

  const aqi = env?.aqi ?? recommendation?.aqi ?? ground.aqi;
  const aqiCategory = env?.aqi_category ?? recommendation?.aqi_category ?? ground.aqi_category;
  const confidenceScore =
    env?.confidence_score ?? recommendation?.confidence_score ?? ground.confidence_score;
  const confidenceLevel =
    env?.confidence_level ?? recommendation?.confidence_level ?? ground.confidence_level;
  const assessmentStatus =
    env?.assessment_status ?? recommendation?.assessment_status ?? ground.assessment_status;
  const assessmentLabel = env?.assessment_label ?? recommendation?.assessment_label;

  const nearestStation =
    stationsData?.nearest_station ??
    recommendation?.nearest_station ??
    ground.nearest_station;
  const nearbyStations = stationsData?.nearby_stations ?? [];
  const weather = env?.weather ?? recommendation?.weather;
  const pollutants = env?.pollutants ?? nearestStation?.pollutants;

  const availablePollutants = POLLUTANT_META.map((meta) => ({
    ...meta,
    reading: extractPollutant(pollutants?.[meta.key], meta.defaultUnit),
  })).filter((p) => p.reading !== null);

  const reasons = env?.reasons ?? recommendation?.reasons ?? [];
  const warnings = env?.warnings ?? recommendation?.warnings ?? [];
  const missingInfo = env?.missing_information ?? recommendation?.missing_information ?? [];

  return (
    <div className="space-y-6">
      <div>
        <Link
          to="/explore"
          className="inline-flex items-center gap-1.5 text-[13px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-main)]"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Grounds
        </Link>

        {/* Ground Information Header */}
        <section className="mt-3 cp-card p-6 sm:p-7">
          <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center gap-2">
                {ground.ground_type && (
                  <span className="rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-2.5 py-0.5 text-xs font-medium text-[var(--text-main)] capitalize">
                    {ground.ground_type.replace(/_/g, ' ')}
                  </span>
                )}
                <AccessVerificationBadge
                  accessStatus={ground.access_status}
                  verificationStatus={ground.verification_status}
                />
              </div>

              <h1 className="cp-page-title text-[var(--text-heading)]">
                {ground.name}
              </h1>

              <p className="text-[15px] text-[var(--text-secondary)] flex items-center gap-1.5">
                <MapPin className="h-4 w-4 shrink-0 text-[var(--accent-terracotta)]" aria-hidden="true" />
                <span>
                  {[ground.address, ground.city, ground.state].filter(Boolean).join(', ') ||
                    `${ground.lat.toFixed(4)}, ${ground.lon.toFixed(4)}`}
                </span>
              </p>

              <p className="text-[13px] text-[var(--text-secondary)]">
                Data source: {ground.source || 'ClearPlay Ground Registry'}
              </p>
            </div>

            <div className="flex flex-col sm:flex-row lg:flex-col items-start lg:items-end gap-2.5 shrink-0">
              <AqiBadge aqi={aqi} category={aqiCategory} size="lg" />
              <div className="flex flex-wrap items-center gap-2">
                <AssessmentBadge status={assessmentStatus} label={assessmentLabel} />
                <ConfidenceBadge score={confidenceScore} level={confidenceLevel} />
              </div>
            </div>
          </div>
        </section>
      </div>

      {/* Main Content Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 space-y-6">
          {/* Environmental Overview */}
          <section className="cp-card p-5 sm:p-6">
            <div className="flex items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-3">
              <h2 className="cp-card-title text-[var(--text-heading)]">
                Environmental Overview
              </h2>
              <span className="text-[13px] text-[var(--text-secondary)]">
                {env?.observed_at
                  ? `Observed ${formatTimestamp(env.observed_at)}`
                  : 'Timestamp unavailable'}
              </span>
            </div>

            {envQuery.isError && (
              <div className="mt-4">
                <ErrorBanner
                  error={envQuery.error}
                  title="Environmental endpoint unavailable"
                  onRetry={() => envQuery.refetch()}
                />
              </div>
            )}

            <div className="mt-4 grid grid-cols-2 sm:grid-cols-3 gap-3">
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3.5">
                <p className="text-[13px] text-[var(--text-secondary)]">Current AQI</p>
                <p className="mt-1 cp-data-value text-[var(--text-heading)]">
                  {typeof aqi === 'number' && Number.isFinite(aqi) ? Math.round(aqi) : 'Unavailable'}
                </p>
                {aqiCategory && (
                  <p className="text-[13px] text-[var(--text-secondary)] capitalize">{aqiCategory}</p>
                )}
              </div>

              {availablePollutants.length > 0 ? (
                availablePollutants.map((p) => (
                  <div
                    key={p.key}
                    className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3.5"
                  >
                    <p className="text-[13px] text-[var(--text-secondary)]">{p.label}</p>
                    <p className="mt-1 text-xl font-semibold text-[var(--text-main)] tabular-nums">
                      {p.reading!.value.toFixed(1)}{' '}
                      <span className="text-xs font-normal text-[var(--text-secondary)]">
                        {p.reading!.unit}
                      </span>
                    </p>
                  </div>
                ))
              ) : (
                <div className="col-span-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3.5 flex items-center text-[13px] text-[var(--text-secondary)]">
                  Individual pollutant breakdown (PM2.5, PM10, NO₂, O₃, SO₂, CO, NH₃) is unavailable for this ground.
                </div>
              )}
            </div>
          </section>

          {/* Station Evidence */}
          <section className="cp-card p-5 sm:p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-3">
              <h2 className="cp-card-title text-[var(--text-heading)] flex items-center gap-2">
                <Radio className="h-4 w-4 text-[var(--accent-terracotta)]" aria-hidden="true" />
                <span>Station Evidence</span>
              </h2>
            </div>

            {nearestStation ? (
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-4 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-[var(--accent-terracotta)]">
                      Nearest Monitoring Station
                    </p>
                    <h3 className="text-[15px] font-semibold text-[var(--text-main)]">
                      {nearestStation.name}
                    </h3>
                  </div>
                  <FreshnessBadge
                    observedAt={nearestStation.last_observed_at}
                    ageMinutes={nearestStation.reading_age_minutes}
                    status={nearestStation.freshness}
                  />
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 pt-1 text-[13px]">
                  <div>
                    <span className="text-[var(--text-secondary)] block">Ground-to-Station Distance</span>
                    <span className="font-medium text-[var(--text-main)] tabular-nums">
                      {formatDistanceKm(nearestStation.distance_km)}
                    </span>
                  </div>
                  <div>
                    <span className="text-[var(--text-secondary)] block">Reading Age</span>
                    <span className="font-medium text-[var(--text-main)] tabular-nums">
                      {formatReadingAge(
                        getReadingAgeMinutes(
                          nearestStation.last_observed_at,
                          nearestStation.reading_age_minutes
                        )
                      )}
                    </span>
                  </div>
                  <div>
                    <span className="text-[var(--text-secondary)] block">Last Observation</span>
                    <span className="font-medium text-[var(--text-main)]">
                      {formatTimestamp(nearestStation.last_observed_at)}
                    </span>
                  </div>
                </div>
              </div>
            ) : (
              <p className="text-sm text-[var(--text-secondary)]">
                No nearby monitoring station evidence is available for this ground.
              </p>
            )}

            {stationsData?.station_agreement && (
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3.5 py-2.5 text-[13px] text-[var(--text-main)]">
                <span className="font-semibold">Station Agreement: </span>
                <span>
                  {stationsData.station_agreement.summary ||
                    stationsData.station_agreement.status ||
                    'Available'}
                  {stationsData.station_agreement.spread_aqi != null &&
                    ` (AQI spread: ${stationsData.station_agreement.spread_aqi})`}
                </span>
              </div>
            )}

            {nearbyStations.length > 0 && (
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)] mb-2">
                  Other Nearby Stations ({nearbyStations.length})
                </h3>
                <div className="divide-y divide-[var(--border-subtle)] rounded-xl border border-[var(--border-subtle)]">
                  {nearbyStations.map((st) => (
                    <div
                      key={st.station_id}
                      className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 text-[13px]"
                    >
                      <div className="min-w-0">
                        <p className="font-medium text-[var(--text-main)] truncate">{st.name}</p>
                        <p className="text-[var(--text-secondary)] tabular-nums">
                          {formatDistanceKm(st.distance_km)} · Observed {formatTimestamp(st.last_observed_at)}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <AqiBadge aqi={st.aqi} category={st.aqi_category} size="sm" />
                        <FreshnessBadge
                          observedAt={st.last_observed_at}
                          ageMinutes={st.reading_age_minutes}
                          status={st.freshness}
                          showAge={false}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </section>
        </div>

        <div className="lg:col-span-5 space-y-6">
          {/* Location & Nearby Stations Map */}
          {Number.isFinite(ground.lat) && Number.isFinite(ground.lon) && (
            <section className="space-y-2.5">
              <h2 className="cp-card-title text-[var(--text-heading)]">
                Location &amp; Nearby Stations
              </h2>
              <LeafletMap
                grounds={[{ ground, aqi, aqiCategory, confidenceScore, confidenceLevel }]}
                stations={[
                  ...(nearestStation ? [nearestStation] : []),
                  ...nearbyStations,
                ]}
                center={{ lat: ground.lat, lon: ground.lon, label: ground.name }}
                selectedGroundId={ground.ground_id}
                heightClass="h-[280px]"
              />
            </section>
          )}

          {/* Weather Information */}
          <section className="cp-card p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-3">
              <h2 className="cp-card-title text-[var(--text-heading)] flex items-center gap-2">
                <Cloud className="h-4 w-4 text-[var(--accent-secondary)]" aria-hidden="true" />
                <span>Weather Information</span>
              </h2>
              {weather?.observed_at && (
                <span className="text-xs text-[var(--text-secondary)]">
                  {formatTimestamp(weather.observed_at)}
                </span>
              )}
            </div>

            {weather ? (
              <div className="grid grid-cols-2 gap-3 text-[13px]">
                <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3.5">
                  <span className="text-[var(--text-secondary)] flex items-center gap-1">
                    <Thermometer className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" />
                    Temperature
                  </span>
                  <p className="mt-1 text-lg font-semibold text-[var(--text-main)] tabular-nums">
                    {formatNumberOrUnavailable(weather.temperature_c, 1, ' °C')}
                  </p>
                </div>
                <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3.5">
                  <span className="text-[var(--text-secondary)] flex items-center gap-1">
                    <Droplets className="h-3.5 w-3.5 text-[var(--accent-secondary)]" />
                    Humidity
                  </span>
                  <p className="mt-1 text-lg font-semibold text-[var(--text-main)] tabular-nums">
                    {formatNumberOrUnavailable(weather.humidity_pct, 0, '%')}
                  </p>
                </div>
                <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3.5">
                  <span className="text-[var(--text-secondary)] flex items-center gap-1">
                    <Wind className="h-3.5 w-3.5 text-[var(--accent-secondary)]" />
                    Wind Speed
                  </span>
                  <p className="mt-1 text-lg font-semibold text-[var(--text-main)] tabular-nums">
                    {weather.wind_speed_kmh != null
                      ? formatNumberOrUnavailable(weather.wind_speed_kmh, 1, ' km/h')
                      : formatNumberOrUnavailable(weather.wind_speed_ms, 1, ' m/s')}
                  </p>
                </div>
                <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3.5">
                  <span className="text-[var(--text-secondary)]">Condition</span>
                  <p className="mt-1 text-sm font-semibold text-[var(--text-main)] capitalize">
                    {weather.condition || 'Unavailable'}
                  </p>
                  {weather.precipitation_mm != null && (
                    <p className="text-[11px] text-[var(--text-secondary)] tabular-nums">
                      Precip: {weather.precipitation_mm.toFixed(1)} mm
                    </p>
                  )}
                </div>
              </div>
            ) : (
              <p className="text-sm text-[var(--text-secondary)]">
                Weather observations are currently unavailable for this location.
              </p>
            )}
          </section>

          {/* Assessment & Warnings */}
          <section className="cp-card p-5 space-y-4">
            <h2 className="cp-card-title text-[var(--text-heading)] border-b border-[var(--border-subtle)] pb-3">
              Assessment &amp; Warnings
            </h2>

            <div className="space-y-3 text-[13px]">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium text-[var(--text-secondary)]">Environmental Assessment</span>
                <AssessmentBadge status={assessmentStatus} label={assessmentLabel} />
              </div>

              <div className="flex items-center justify-between gap-2">
                <span className="font-medium text-[var(--text-secondary)] flex items-center gap-1">
                  <ShieldCheck className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                  Evidence Confidence
                </span>
                <ConfidenceBadge score={confidenceScore} level={confidenceLevel} />
              </div>

              <div className="flex items-center justify-between gap-2">
                <span className="font-medium text-[var(--text-secondary)]">Ground Accessibility</span>
                <span className="font-medium text-[var(--text-main)]">
                  {formatAccessStatus(ground.access_status)} ({formatVerificationStatus(ground.verification_status)})
                </span>
              </div>
            </div>

            {reasons.length > 0 && (
              <div className="border-t border-[var(--border-subtle)] pt-3">
                <h3 className="text-[13px] font-semibold text-[var(--text-main)] mb-1.5">
                  Assessment Notes
                </h3>
                <ul className="space-y-1 text-[13px] text-[var(--text-main)]">
                  {reasons.map((r, i) => (
                    <li key={i} className="flex items-start gap-1.5">
                      <CheckCircle2 className="h-3.5 w-3.5 text-[var(--accent-primary)] shrink-0 mt-0.5" />
                      <span>{r}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {warnings.length > 0 && (
              <div className="rounded-xl border border-[var(--badge-mod-border)] bg-[var(--badge-mod-bg)] p-3 space-y-1.5 text-[13px] text-[var(--badge-mod-text)]">
                {warnings.map((w, i) => (
                  <div key={i} className="flex items-start gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                    <span>{w}</span>
                  </div>
                ))}
              </div>
            )}

            {missingInfo.length > 0 && (
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3 text-[13px] text-[var(--text-secondary)]">
                <div className="flex items-start gap-1.5">
                  <Info className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                  <div>
                    <span className="font-medium text-[var(--text-main)]">Missing Information: </span>
                    {missingInfo.join(', ')}
                  </div>
                </div>
              </div>
            )}

            <p className="text-xs text-[var(--text-secondary)] border-t border-[var(--border-subtle)] pt-3">
              Current observations reflect recent station measurements and do not guarantee air quality throughout a practice session.
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
