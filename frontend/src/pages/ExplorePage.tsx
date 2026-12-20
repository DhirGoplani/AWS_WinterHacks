import { ArrowRight, Compass, List, Map as MapIcon, MapPin, Radio } from 'lucide-react';
import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useGrounds, useNearbyStations } from '../api/hooks';
import { LeafletMap, type MapGroundItem } from '../components/LeafletMap';
import { LocationSearch, type SelectedLocation } from '../components/LocationSearch';
import { CardSkeleton, EmptyState, ErrorBanner } from '../components/StateViews';
import {
  AccessVerificationBadge,
  AqiBadge,
  ConfidenceBadge,
} from '../components/StatusIndicators';
import { formatDistanceKm } from '../utils/evidence';

const RADIUS_OPTIONS = [5, 10, 20, 50];

const QUICK_CITIES: SelectedLocation[] = [
  { label: 'Indore, Madhya Pradesh', lat: 22.7243, lon: 75.8797 },
  { label: 'Ahmedabad, Gujarat', lat: 23.0215, lon: 72.5801 },
  { label: 'Delhi, India', lat: 28.6139, lon: 77.209 },
  { label: 'Mumbai, Maharashtra', lat: 19.076, lon: 72.8777 },
  { label: 'Bengaluru, Karnataka', lat: 12.9716, lon: 77.5946 },
];

export function ExplorePage() {
  const navigate = useNavigate();
  const [location, setLocation] = useState<SelectedLocation | null>(null);
  const [radiusKm, setRadiusKm] = useState<number>(20);
  const [groundType, setGroundType] = useState<string>('');
  const [accessType, setAccessType] = useState<string>('');
  const [verificationStatus, setVerificationStatus] = useState<string>('');
  const [selectedGroundId, setSelectedGroundId] = useState<string | null>(null);
  const [mobileView, setMobileView] = useState<'list' | 'map'>('list');

  const {
    data: grounds = [],
    isLoading,
    isFetching,
    isError,
    error,
    refetch,
  } = useGrounds({
    latitude: location?.lat ?? null,
    longitude: location?.lon ?? null,
    radius_km: radiusKm,
    ground_type: groundType || undefined,
    access_type: accessType || undefined,
    verification_status: verificationStatus || undefined,
    enabled: Boolean(location),
  });

  const { data: stations = [] } = useNearbyStations({
    latitude: location?.lat ?? null,
    longitude: location?.lon ?? null,
    radius_km: radiusKm,
    enabled: Boolean(location),
  });

  const mapGrounds: MapGroundItem[] = useMemo(
    () =>
      grounds.map((g) => ({
        ground: g,
        aqi: g.aqi,
        aqiCategory: g.aqi_category,
      })),
    [grounds]
  );

  return (
    <div className="space-y-6">
      {/* Open Editorial Page Header */}
      <header className="border-b border-[var(--border-subtle)] pb-5">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
          <div>
            <span className="inline-flex items-center gap-1.5 text-[12px] font-medium uppercase tracking-[0.12em] text-[var(--accent-terracotta)]">
              <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-terracotta)]" />
              Ground Directory
            </span>
            <h1 className="mt-2 cp-page-title text-[var(--text-heading)]">
              Explore Cricket Grounds
            </h1>
            <p className="mt-2 max-w-2xl text-[15px] sm:text-[16px] leading-[1.6] text-[var(--text-secondary)]">
              Search grounds by location, filter by access and verification status, and inspect nearby AQI stations.
            </p>
          </div>

          {location && (
            <div className="inline-flex lg:hidden rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] p-1 self-start">
              <button
                type="button"
                onClick={() => setMobileView('list')}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[13px] font-medium cursor-pointer transition-colors ${
                  mobileView === 'list'
                    ? 'bg-[var(--accent-primary)] text-[var(--text-on-accent)]'
                    : 'text-[var(--text-secondary)] hover:text-[var(--text-main)]'
                }`}
              >
                <List className="h-3.5 w-3.5" />
                List ({grounds.length})
              </button>
              <button
                type="button"
                onClick={() => setMobileView('map')}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[13px] font-medium cursor-pointer transition-colors ${
                  mobileView === 'map'
                    ? 'bg-[var(--accent-primary)] text-[var(--text-on-accent)]'
                    : 'text-[var(--text-secondary)] hover:text-[var(--text-main)]'
                }`}
              >
                <MapIcon className="h-3.5 w-3.5" />
                Map
              </button>
            </div>
          )}
        </div>
      </header>

      {/* Filter Panel */}
      <section className="cp-panel-sage p-4 sm:p-5 space-y-3">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3.5">
          <div className="md:col-span-5">
            <label className="block text-[13px] font-medium text-[var(--text-main)] mb-1.5">
              Location
            </label>
            <LocationSearch
              value={location}
              onSelect={(loc) => setLocation(loc)}
              placeholder="Search city or area…"
            />
          </div>

          <div className="md:col-span-2">
            <label htmlFor="exp-radius" className="block text-[13px] font-medium text-[var(--text-main)] mb-1.5">
              Radius
            </label>
            <select
              id="exp-radius"
              value={radiusKm}
              onChange={(e) => setRadiusKm(Number(e.target.value))}
              className="cp-input h-10 w-full px-3 text-sm"
            >
              {RADIUS_OPTIONS.map((r) => (
                <option key={r} value={r}>
                  {r} km
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-2">
            <label htmlFor="exp-type" className="block text-[13px] font-medium text-[var(--text-main)] mb-1.5">
              Ground Type
            </label>
            <select
              id="exp-type"
              value={groundType}
              onChange={(e) => setGroundType(e.target.value)}
              className="cp-input h-10 w-full px-3 text-sm"
            >
              <option value="">All types</option>
              <option value="cricket_ground">Cricket Ground</option>
              <option value="stadium">Stadium</option>
              <option value="sports_complex">Sports Complex</option>
              <option value="other">Other</option>
            </select>
          </div>

          <div className="md:col-span-3 grid grid-cols-2 gap-2">
            <div>
              <label htmlFor="exp-access" className="block text-[13px] font-medium text-[var(--text-main)] mb-1.5">
                Access
              </label>
              <select
                id="exp-access"
                value={accessType}
                onChange={(e) => setAccessType(e.target.value)}
                className="cp-input h-10 w-full px-2.5 text-sm"
              >
                <option value="">Any</option>
                <option value="public">Public</option>
                <option value="private">Private</option>
                <option value="restricted">Restricted</option>
                <option value="unknown">Unknown</option>
              </select>
            </div>

            <div>
              <label htmlFor="exp-ver" className="block text-[13px] font-medium text-[var(--text-main)] mb-1.5">
                Verification
              </label>
              <select
                id="exp-ver"
                value={verificationStatus}
                onChange={(e) => setVerificationStatus(e.target.value)}
                className="cp-input h-10 w-full px-2.5 text-sm"
              >
                <option value="">Any</option>
                <option value="verified">Verified</option>
                <option value="pending">Pending</option>
                <option value="rejected">Rejected</option>
              </select>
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

      {/* Always keep interactive map available so users can click/drag a pin anywhere */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <div
          className={`lg:col-span-5 space-y-3 ${
            location && mobileView === 'map' ? 'hidden lg:block' : 'block'
          }`}
        >
          {!location ? (
            <EmptyState
              icon={<Compass className="h-5 w-5" />}
              title="Mark a location on the map or search above"
              description="Click anywhere on the map to drop a pin, use your current GPS location, or choose a city above to discover nearby cricket grounds."
            />
          ) : isLoading ? (
            <CardSkeleton rows={4} />
          ) : isError ? (
            <ErrorBanner error={error} onRetry={() => refetch()} />
          ) : grounds.length === 0 ? (
            <EmptyState
              icon={<MapPin className="h-5 w-5" />}
              title="No grounds match these filters"
              description="Drag the pin on the map, click a different spot, widen your search radius, or clear one of the filters."
              action={
                radiusKm < 50 ? (
                  <button
                    type="button"
                    onClick={() => setRadiusKm(50)}
                    className="cp-btn-primary inline-flex items-center gap-1.5 px-4 py-2 text-sm font-medium cursor-pointer"
                  >
                    <span>Expand radius to 50 km</span>
                  </button>
                ) : undefined
              }
            />
          ) : (
            grounds.map((g) => {
              const selected = g.ground_id === selectedGroundId;
              return (
                <article
                  key={g.ground_id}
                  onClick={() => setSelectedGroundId(g.ground_id)}
                  className={`group cp-card-interactive p-4 cursor-pointer ${
                    selected
                      ? '!border-[var(--accent-primary)] !bg-[var(--bg-sage)] ring-1 ring-[var(--accent-primary)]/30'
                      : ''
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h2 className="cp-card-title text-[var(--text-heading)] truncate">
                        {g.name}
                      </h2>
                      <p className="mt-0.5 text-[13px] text-[var(--text-secondary)] truncate capitalize">
                        {[g.ground_type?.replace(/_/g, ' '), g.city, g.state]
                          .filter(Boolean)
                          .join(' · ') || 'Location details unavailable'}
                      </p>
                    </div>
                    {g.distance_km != null && (
                      <span className="rounded-md bg-[var(--bg-secondary)] px-2 py-0.5 text-xs font-medium text-[var(--text-main)] tabular-nums shrink-0">
                        {formatDistanceKm(g.distance_km)}
                      </span>
                    )}
                  </div>

                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <AqiBadge aqi={g.aqi} category={g.aqi_category} size="sm" />
                    <AccessVerificationBadge
                      accessStatus={g.access_status}
                      verificationStatus={g.verification_status}
                    />
                  </div>

                  <div className="mt-3 flex items-center justify-between border-t border-[var(--border-subtle)] pt-2.5 text-[13px]">
                    {g.nearest_station ? (
                      <span className="inline-flex items-center gap-1 text-[var(--text-secondary)] truncate max-w-[65%]">
                        <Radio className="h-3.5 w-3.5 shrink-0 text-[var(--accent-terracotta)]" />
                        <span className="truncate">{g.nearest_station.name}</span>
                      </span>
                    ) : (
                      <ConfidenceBadge
                        score={g.confidence_score}
                        level={g.confidence_level}
                      />
                    )}
                    <Link
                      to={`/grounds/${encodeURIComponent(g.ground_id)}`}
                      onClick={(e) => e.stopPropagation()}
                      className="inline-flex items-center gap-1 font-semibold text-[var(--accent-primary)] hover:text-[var(--accent-terracotta)] shrink-0"
                    >
                      <span>View Details</span>
                      <ArrowRight className="h-3.5 w-3.5 motion-safe:transition-transform motion-safe:group-hover:translate-x-0.5" />
                    </Link>
                  </div>
                </article>
              );
            })
          )}
        </div>

        <div
          className={`lg:col-span-7 lg:sticky lg:top-20 ${
            location && mobileView === 'list' ? 'hidden lg:block' : 'block'
          }`}
        >
          <LeafletMap
            grounds={mapGrounds}
            stations={stations}
            center={location}
            radiusKm={radiusKm}
            selectedGroundId={selectedGroundId}
            onSelectGround={(id) => setSelectedGroundId(id)}
            onOpenGroundDetails={(id) => navigate(`/grounds/${encodeURIComponent(id)}`)}
            onLocateUser={(coords) => {
              setSelectedGroundId(null);
              setLocation(coords);
            }}
            onPickLocation={(coords) => {
              setSelectedGroundId(null);
              setLocation(coords);
            }}
            isUpdating={isFetching}
            heightClass="h-[460px] lg:h-[640px]"
          />
        </div>
      </div>
    </div>
  );
}
