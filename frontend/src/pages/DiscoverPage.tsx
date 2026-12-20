import { ArrowRight, Award, Compass, Loader2, MapPin, Radio, Search, ShieldCheck, SlidersHorizontal, Sparkles } from 'lucide-react';
import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useNearbyStations, useRecommendations } from '../api/hooks';
import { LeafletMap, type MapGroundItem } from '../components/LeafletMap';
import { LocationSearch, type SelectedLocation } from '../components/LocationSearch';
import { RecommendationCard } from '../components/RecommendationCard';
import { CardSkeleton, EmptyState, ErrorBanner } from '../components/StateViews';
import { AssessmentBadge, ConfidenceBadge } from '../components/StatusIndicators';
import { classifyFreshness } from '../utils/evidence';

const RADIUS_OPTIONS = [2, 5, 10, 20, 50];
const DURATION_OPTIONS = [30, 60, 90, 120];
const QUICK_CITIES: SelectedLocation[] = [
  { label: 'Indore, Madhya Pradesh', lat: 22.7243, lon: 75.8797 },
  { label: 'Ahmedabad, Gujarat', lat: 23.0215, lon: 72.5801 },
  { label: 'Delhi, India', lat: 28.6139, lon: 77.209 },
  { label: 'Mumbai, Maharashtra', lat: 19.076, lon: 72.8777 },
  { label: 'Bengaluru, Karnataka', lat: 12.9716, lon: 77.5946 },
];

export function DiscoverPage() {
  const navigate = useNavigate();

  const [pendingLocation, setPendingLocation] = useState<SelectedLocation | null>(null);
  const [radiusKm, setRadiusKm] = useState<number>(10);
  const [durationMinutes, setDurationMinutes] = useState<number>(90);
  const [customDuration, setCustomDuration] = useState<string>('');
  const [durationError, setDurationError] = useState<string | null>(null);
  const [inputError, setInputError] = useState<string | null>(null);

  const [submittedSearch, setSubmittedSearch] = useState<{
    location: SelectedLocation;
    radiusKm: number;
    durationMinutes: number;
  } | null>(null);

  const [selectedGroundId, setSelectedGroundId] = useState<string | null>(null);
  const [showMapPicker, setShowMapPicker] = useState<boolean>(false);

  const activeDuration = customDuration.trim()
    ? Number(customDuration.trim())
    : durationMinutes;

  const resolvedDuration =
    Number.isFinite(activeDuration) &&
    Number.isInteger(activeDuration) &&
    activeDuration >= 15 &&
    activeDuration <= 360
      ? activeDuration
      : durationMinutes;

  const applyLocationSearch = (coords: SelectedLocation, nextRadius = radiusKm) => {
    setPendingLocation(coords);
    setInputError(null);
    setDurationError(null);
    setSelectedGroundId(null);
    setShowMapPicker(false);
    setSubmittedSearch({
      location: coords,
      radiusKm: nextRadius,
      durationMinutes: resolvedDuration,
    });
  };

  const { data, isLoading, isFetching, isError, error, refetch } = useRecommendations({
    latitude: submittedSearch?.location.lat ?? null,
    longitude: submittedSearch?.location.lon ?? null,
    radius_km: submittedSearch?.radiusKm ?? radiusKm,
    duration_minutes: submittedSearch?.durationMinutes ?? durationMinutes,
    label: submittedSearch?.location.label,
    enabled: Boolean(submittedSearch),
  });

  const nearbyStationsQuery = useNearbyStations({
    latitude: submittedSearch?.location.lat ?? null,
    longitude: submittedSearch?.location.lon ?? null,
    radius_km: submittedSearch?.radiusKm ?? radiusKm,
    enabled: Boolean(submittedSearch),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setInputError(null);
    setDurationError(null);

    if (!pendingLocation) {
      setInputError('Please select a location from the search suggestions or use your current location.');
      return;
    }

    if (
      !Number.isFinite(activeDuration) ||
      !Number.isInteger(activeDuration) ||
      activeDuration < 15 ||
      activeDuration > 360
    ) {
      setDurationError('Practice duration must be a whole number between 15 and 360 minutes.');
      return;
    }

    setSubmittedSearch({
      location: pendingLocation,
      radiusKm,
      durationMinutes: activeDuration,
    });
    setSelectedGroundId(null);
  };

  const mapGrounds: MapGroundItem[] = useMemo(() => {
    if (!data?.recommendations) return [];
    return data.recommendations
      .map((rec) => ({
        ground: rec.ground,
        aqi: rec.aqi ?? rec.ground.aqi,
        aqiCategory: rec.aqi_category ?? rec.ground.aqi_category,
        confidenceScore: rec.confidence_score ?? rec.ground.confidence_score,
        confidenceLevel: rec.confidence_level ?? rec.ground.confidence_level,
        rank: rec.rank,
      }))
      .filter((item) => item.ground.lat !== 0 && item.ground.lon !== 0);
  }, [data]);

  const mapStations = useMemo(() => {
    const recStationMeta = new Map<string, NonNullable<NonNullable<typeof data>['recommendations'][0]['nearest_station']>>();
    for (const r of data?.recommendations ?? []) {
      const st = r.nearest_station ?? r.ground.nearest_station;
      if (st && !recStationMeta.has(st.station_id)) {
        recStationMeta.set(st.station_id, st);
      }
    }

    if (nearbyStationsQuery.data && nearbyStationsQuery.data.length > 0) {
      return nearbyStationsQuery.data.map((st) => {
        const meta = recStationMeta.get(st.station_id);
        return meta ? { ...st, aqi: st.aqi ?? meta.aqi, aqi_category: st.aqi_category ?? meta.aqi_category } : st;
      });
    }

    if (data?.stations && data.stations.length > 0) return data.stations;
    return Array.from(recStationMeta.values()).filter((st) => st.lat != null && st.lon != null);
  }, [data, nearbyStationsQuery.data]);

  const stationCoverageSummary = useMemo(() => {
    if (data?.station_coverage) return data.station_coverage;
    if (nearbyStationsQuery.data && nearbyStationsQuery.data.length > 0) {
      const freshStations = nearbyStationsQuery.data.filter(
        (st) => classifyFreshness(st.last_observed_at, st.reading_age_minutes, st.freshness) === 'fresh'
      ).length;
      return {
        stations_found: nearbyStationsQuery.data.length,
        fresh_stations: freshStations,
        nearest_station_km: nearbyStationsQuery.data[0]?.distance_km ?? null,
      };
    }
    return null;
  }, [data?.station_coverage, nearbyStationsQuery.data]);

  const bestCandidate = data?.best_candidate ?? data?.recommendations?.[0] ?? null;

  return (
    <div className="space-y-10">
      {/* Full-Width Open Editorial Hero (No Outer Boxed Container) */}
      <section className="relative border-b border-[var(--border-subtle)] pb-10 lg:pb-12">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-12 items-center">
          <div className="lg:col-span-7 space-y-6">
            <div>
              <div className="inline-flex items-center gap-2 text-[12px] font-medium uppercase tracking-[0.14em] text-[var(--accent-terracotta)]">
                <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-terracotta)]" />
                <span>Environmental Intelligence</span>
              </div>

              <h1 className="mt-3.5 cp-hero-title text-[var(--text-heading)]">
                Find Your Ground.
                <br />
                Breathe With Confidence.
              </h1>

              <p className="mt-4 cp-prose text-[1rem] sm:text-[1.0625rem] leading-[1.65] text-[var(--text-secondary)]">
                Discover cricket grounds through current air-quality observations, local weather and transparent environmental evidence.
              </p>
            </div>

            <form
              onSubmit={handleSubmit}
              className="cp-card-glass p-4 sm:p-5 space-y-4 text-[var(--text-main)]"
            >
              <div className="space-y-3.5">
                <div>
                  <label className="block text-[13px] font-medium text-[var(--text-main)] mb-1.5">
                    Location
                  </label>
                  <LocationSearch
                    value={pendingLocation}
                    onSelect={(loc) => {
                      setPendingLocation(loc);
                      setInputError(null);
                    }}
                  />
                  <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-xs">
                    <span className="text-[var(--text-secondary)] mr-0.5">Quick jump:</span>
                    {QUICK_CITIES.map((city) => {
                      const isActive = pendingLocation?.label === city.label;
                      return (
                        <button
                          key={city.label}
                          type="button"
                          onClick={() => applyLocationSearch(city)}
                          className={`rounded-full border px-2.5 py-1 font-medium transition-colors cursor-pointer ${
                            isActive
                              ? 'border-[var(--accent-primary)] bg-[var(--accent-primary)] text-[var(--text-on-accent)]'
                              : 'border-[var(--border-subtle)] bg-[var(--bg-secondary)]/80 text-[var(--text-main)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-sage)]'
                          }`}
                        >
                          {city.label.split(',')[0]}
                        </button>
                      );
                    })}
                    {!submittedSearch && (
                      <button
                        type="button"
                        aria-expanded={showMapPicker}
                        onClick={() => setShowMapPicker((v) => !v)}
                        className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 font-medium transition-colors cursor-pointer ${
                          showMapPicker
                            ? 'border-[var(--accent-terracotta)] bg-[var(--accent-terracotta)] text-white'
                            : 'border-[var(--border-strong)] bg-[var(--bg-card)] text-[var(--accent-terracotta)] hover:bg-[var(--bg-sage)]'
                        }`}
                      >
                        <MapPin className="h-3 w-3" aria-hidden="true" />
                        <span>{showMapPicker ? 'Hide Map Picker' : 'Pick on Map'}</span>
                      </button>
                    )}
                  </div>
                  {inputError && (
                    <p className="mt-1.5 text-xs text-[var(--badge-sev-text)]" role="alert">
                      {inputError}
                    </p>
                  )}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-12 gap-3.5 items-start">
                  <div className="sm:col-span-4">
                    <label
                      htmlFor="discover-radius"
                      className="block text-[13px] font-medium text-[var(--text-main)] mb-1.5"
                    >
                      Search Radius
                    </label>
                    <select
                      id="discover-radius"
                      value={radiusKm}
                      onChange={(e) => {
                        const nextRadius = Number(e.target.value);
                        setRadiusKm(nextRadius);
                        if (submittedSearch) {
                          setSubmittedSearch({
                            ...submittedSearch,
                            radiusKm: nextRadius,
                          });
                        }
                      }}
                      className="cp-input h-10 w-full px-3 text-sm"
                    >
                      {RADIUS_OPTIONS.map((r) => (
                        <option key={r} value={r}>
                          {r} km
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="sm:col-span-8">
                    <label className="block text-[13px] font-medium text-[var(--text-main)] mb-1.5">
                      Practice Duration
                    </label>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {DURATION_OPTIONS.map((mins) => {
                        const active = !customDuration.trim() && durationMinutes === mins;
                        return (
                          <button
                            key={mins}
                            type="button"
                            onClick={() => {
                              setDurationMinutes(mins);
                              setCustomDuration('');
                              setDurationError(null);
                            }}
                            className={`h-10 rounded-lg border px-3 text-[13px] font-medium tabular-nums transition-colors cursor-pointer ${
                              active
                                ? 'border-[var(--accent-primary)] bg-[var(--accent-primary)] text-[var(--text-on-accent)]'
                                : 'border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-[var(--text-main)] hover:border-[var(--border-strong)]'
                            }`}
                          >
                            {mins}m
                          </button>
                        );
                      })}
                      <input
                        type="number"
                        min={15}
                        max={360}
                        step={5}
                        value={customDuration}
                        onChange={(e) => {
                          setCustomDuration(e.target.value);
                          setDurationError(null);
                        }}
                        placeholder="Custom"
                        aria-label="Custom practice duration in minutes"
                        className="cp-input h-10 w-24 px-2.5 text-[13px] tabular-nums"
                      />
                    </div>
                    {durationError && (
                      <p className="mt-1.5 text-xs text-[var(--badge-sev-text)]" role="alert">
                        {durationError}
                      </p>
                    )}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-subtle)] pt-3.5">
                <p className="text-[13px] text-[var(--text-secondary)] flex items-center gap-1.5">
                  <SlidersHorizontal className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" aria-hidden="true" />
                  <span>Transparent AQI, station distance &amp; freshness</span>
                </p>
                <button
                  type="submit"
                  disabled={isFetching}
                  className="cp-btn-primary inline-flex h-10 items-center gap-2 px-5 text-[15px] font-medium shadow-xs disabled:opacity-60 cursor-pointer"
                >
                  <Search className="h-4 w-4" aria-hidden="true" />
                  <span>{isFetching ? 'Finding Grounds…' : 'Find Recommendations'}</span>
                </button>
              </div>
            </form>
          </div>

          {/* Right Column: Editorial Ground Photography */}
          <div className="lg:col-span-5">
            <div className="relative overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] aspect-[4/3] lg:aspect-[4/4.3] shadow-md">
              <img
                src="/hero-ground.jpg"
                alt="Sunlit green cricket ground surrounded by trees under clear morning air"
                className="h-full w-full object-cover"
              />
              <div
                aria-hidden="true"
                className="absolute inset-0 bg-gradient-to-t from-[#14251C]/85 via-[#14251C]/10 to-transparent"
              />
              <div className="absolute top-3.5 left-3.5 inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-[#14251C]/80 backdrop-blur-xs px-3 py-1 text-[11px] font-medium text-[#F1F0E4]">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" aria-hidden="true" />
                <span>Live CPCB &amp; Open-Meteo Telemetry</span>
              </div>
              <div className="absolute bottom-4 left-4 right-4 rounded-xl border border-white/15 bg-[#14251C]/88 backdrop-blur-xs px-4 py-3 text-[#F1F0E4] shadow-lg">
                <p className="text-[11px] font-medium uppercase tracking-[0.12em] text-[#B8C0B1] flex items-center gap-1.5">
                  <Sparkles className="h-3 w-3 text-[#BD8968]" aria-hidden="true" />
                  <span>Evidence-First Assessment</span>
                </p>
                <p className="mt-0.5 text-[13px] leading-relaxed text-[#F1F0E4]">
                  Every recommendation separates air-quality suitability from station evidence confidence.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Initial State Before Search */}
      {!submittedSearch &&
        (showMapPicker ? (
          <section aria-label="Mark location on map" className="space-y-3 cp-fade-in">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-2.5">
              <div>
                <h2 className="cp-section-title text-[var(--text-heading)]">
                  Mark Location on Map
                </h2>
                <p className="text-[13px] text-[var(--text-secondary)]">
                  Click anywhere on the map to drop your pin and get cricket ground suggestions within {radiusKm} km.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowMapPicker(false)}
                className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-1.5 text-xs font-medium text-[var(--text-main)] hover:bg-[var(--bg-secondary)] cursor-pointer"
              >
                Close Map Picker
              </button>
            </div>
            <LeafletMap
              grounds={[]}
              stations={[]}
              center={pendingLocation}
              radiusKm={radiusKm}
              onLocateUser={(coords) => applyLocationSearch(coords)}
              onPickLocation={(coords) => applyLocationSearch(coords)}
              heightClass="h-[420px] lg:h-[500px]"
            />
          </section>
        ) : (
          <EmptyState
            icon={<Compass className="h-5 w-5" />}
            title="Select a location to evaluate nearby cricket grounds"
            description="Search for a city above, use your current location, or drop a pin anywhere on the map to view ranked ground recommendations."
            action={
              <button
                type="button"
                onClick={() => setShowMapPicker(true)}
                className="cp-btn-primary inline-flex items-center gap-2 px-4 py-2 text-sm font-medium cursor-pointer"
              >
                <MapPin className="h-4 w-4" aria-hidden="true" />
                <span>Mark Location on Map</span>
              </button>
            }
          />
        ))}

      {/* Active Search: Keep Map Mounted Across Loading / Empty / Results States */}
      {submittedSearch ? (
        <>
          {data && (
            <section
              aria-label="Recommendation overview"
              className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 cp-fade-in"
            >
            <div className="cp-card-sage p-5 flex flex-col justify-between">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[13px] font-medium text-[var(--text-secondary)]">Available Grounds</p>
                <MapPin className="h-4 w-4 text-[var(--accent-primary)] opacity-80" aria-hidden="true" />
              </div>
              <p className="mt-2 font-editorial cp-data-value text-[var(--text-heading)]">
                {data.total_grounds}
              </p>
              <p className="mt-1 text-[13px] text-[var(--text-secondary)]">
                Within {data.radius_km} km · {data.duration_minutes} min session
              </p>
            </div>

            <div className="cp-section-forest p-5 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <p className="text-[13px] font-medium text-[var(--hero-muted)]">Best-Ranked Candidate</p>
                  <Award className="h-4 w-4 text-[#BD8968]" aria-hidden="true" />
                </div>
                <p className="mt-2 text-[16px] font-semibold text-[var(--hero-text)] truncate">
                  {bestCandidate ? bestCandidate.ground.name : 'None found'}
                </p>
              </div>
              {bestCandidate && (
                <div className="mt-3 flex items-center justify-between gap-2">
                  <AssessmentBadge
                    status={bestCandidate.assessment_status}
                    label={bestCandidate.assessment_label}
                  />
                  <Link
                    to={`/grounds/${encodeURIComponent(bestCandidate.ground.ground_id)}`}
                    className="inline-flex items-center gap-1 text-xs font-medium text-[var(--hero-muted)] hover:text-white transition-colors shrink-0"
                  >
                    <span>Inspect</span>
                    <ArrowRight className="h-3 w-3" aria-hidden="true" />
                  </Link>
                </div>
              )}
            </div>

            <div className="cp-card p-5 flex flex-col justify-between">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[13px] font-medium text-[var(--text-secondary)]">Evidence Confidence</p>
                <ShieldCheck className="h-4 w-4 text-[var(--accent-terracotta)]" aria-hidden="true" />
              </div>
              {bestCandidate ? (
                <div className="mt-2.5 space-y-2.5">
                  <ConfidenceBadge
                    score={bestCandidate.confidence_score ?? bestCandidate.ground.confidence_score}
                    level={bestCandidate.confidence_level ?? bestCandidate.ground.confidence_level}
                  />
                  {typeof (bestCandidate.confidence_score ?? bestCandidate.ground.confidence_score) === 'number' && (
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-secondary)]" aria-hidden="true">
                      <div
                        className="h-full rounded-full bg-[var(--accent-primary)] transition-[width] duration-300"
                        style={{
                          width: `${Math.max(
                            6,
                            Math.min(100, Math.round((bestCandidate.confidence_score ?? bestCandidate.ground.confidence_score) as number))
                          )}%`,
                        }}
                      />
                    </div>
                  )}
                  <p className="text-[12px] text-[var(--text-secondary)]">
                    Separate from air-quality safety
                  </p>
                </div>
              ) : (
                <p className="mt-1.5 text-sm text-[var(--text-secondary)]">Unavailable</p>
              )}
            </div>

            <div className="cp-card-sage p-5 flex flex-col justify-between">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[13px] font-medium text-[var(--text-secondary)]">Nearby Station Coverage</p>
                <Radio className="h-4 w-4 text-[var(--accent-terracotta)] opacity-85" aria-hidden="true" />
              </div>
              {stationCoverageSummary ? (
                <>
                  <p className="mt-2 font-editorial cp-data-value text-[var(--text-heading)]">
                    {stationCoverageSummary.stations_found}
                  </p>
                  <p className="mt-1 text-[13px] text-[var(--text-secondary)]">
                    {stationCoverageSummary.fresh_stations != null
                      ? `${stationCoverageSummary.fresh_stations} fresh monitoring station(s)`
                      : 'Monitoring stations in area'}
                  </p>
                </>
              ) : (
                <p className="mt-1.5 text-sm text-[var(--text-secondary)]">
                  {mapStations.length > 0
                    ? `${mapStations.length} station(s) referenced`
                    : 'Coverage unavailable'}
                </p>
              )}
            </div>
          </section>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            <div className="lg:col-span-7 space-y-4">
              {isLoading ? (
                <div className="space-y-4">
                  <div className="cp-panel-sage flex items-center gap-2.5 px-4 py-3 text-sm text-[var(--text-main)]">
                    <Loader2 className="h-4 w-4 animate-spin text-[var(--accent-primary)] shrink-0" aria-hidden="true" />
                    <span>
                      Discovering cricket grounds and live air-quality telemetry near{' '}
                      <strong className="font-semibold">{submittedSearch.location.label}</strong>…
                    </span>
                  </div>
                  <CardSkeleton rows={3} />
                </div>
              ) : isError ? (
                <ErrorBanner error={error} onRetry={() => refetch()} />
              ) : data && data.recommendations.length === 0 ? (
                <EmptyState
                  icon={<MapPin className="h-5 w-5" />}
                  title="No cricket grounds found in this radius"
                  description={`No grounds matched within ${data.radius_km} km of ${submittedSearch.location.label}. Drag the pin on the map, click another spot, or expand your search radius.`}
                  action={
                    submittedSearch.radiusKm < 50 ? (
                      <button
                        type="button"
                        onClick={() => {
                          setRadiusKm(50);
                          setSubmittedSearch({
                            ...submittedSearch,
                            radiusKm: 50,
                          });
                        }}
                        className="cp-btn-primary inline-flex items-center gap-1.5 px-4 py-2 text-sm font-medium cursor-pointer"
                      >
                        <span>Expand radius to 50 km</span>
                      </button>
                    ) : undefined
                  }
                />
              ) : data ? (
                <>
                  <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
                    <h2 className="cp-section-title text-[var(--text-heading)]">
                      Ranked Recommendations ({data.recommendations.length})
                    </h2>
                    {isFetching ? (
                      <span className="inline-flex items-center gap-1.5 text-[13px] text-[var(--accent-terracotta)]">
                        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                        <span>Updating…</span>
                      </span>
                    ) : data.generated_at ? (
                      <span className="text-[13px] text-[var(--text-secondary)]">
                        Updated{' '}
                        {new Date(data.generated_at).toLocaleTimeString([], {
                          hour: '2-digit',
                          minute: '2-digit',
                        })}
                      </span>
                    ) : null}
                  </div>

                  {data.recommendations.map((item) => (
                    <RecommendationCard
                      key={item.ground.ground_id}
                      item={item}
                      selected={selectedGroundId === item.ground.ground_id}
                      onSelect={() => setSelectedGroundId(item.ground.ground_id)}
                    />
                  ))}
                </>
              ) : null}
            </div>

            <div className="lg:col-span-5 lg:sticky lg:top-20 space-y-3">
              <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2.5">
                <h2 className="cp-section-title text-[var(--text-heading)]">
                  Interactive Map
                </h2>
                <span className="text-[12px] text-[var(--text-secondary)]">
                  Click or drag pin
                </span>
              </div>
              <LeafletMap
                grounds={mapGrounds}
                stations={mapStations}
                center={submittedSearch.location}
                radiusKm={submittedSearch.radiusKm}
                selectedGroundId={selectedGroundId}
                onSelectGround={(id) => setSelectedGroundId(id)}
                onOpenGroundDetails={(id) => navigate(`/grounds/${encodeURIComponent(id)}`)}
                onLocateUser={(coords) => applyLocationSearch(coords)}
                onPickLocation={(coords) => applyLocationSearch(coords)}
                isUpdating={isFetching}
                heightClass="h-[420px] lg:h-[520px]"
              />
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
