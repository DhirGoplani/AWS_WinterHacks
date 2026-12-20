import {
  AlertTriangle,
  ArrowRight,
  Cloud,
  Droplets,
  Info,
  MapPin,
  Radio,
  Wind,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import type { RecommendationItem } from '../types/api';
import {
  formatDistanceKm,
  formatNumberOrUnavailable,
  formatReadingAge,
  formatTimestamp,
  getReadingAgeMinutes,
} from '../utils/evidence';
import {
  AccessVerificationBadge,
  AqiBadge,
  AssessmentBadge,
  ConfidenceBadge,
  FreshnessBadge,
} from './StatusIndicators';

export function RecommendationCard({
  item,
  selected,
  onSelect,
}: {
  item: RecommendationItem;
  selected?: boolean;
  onSelect?: () => void;
}) {
  const { ground } = item;
  const aqi = item.aqi ?? ground.aqi;
  const aqiCat = item.aqi_category ?? ground.aqi_category;
  const station = item.nearest_station ?? ground.nearest_station;
  const observedAt = station?.last_observed_at ?? item.observed_at;
  const ageMin = getReadingAgeMinutes(observedAt, station?.reading_age_minutes);

  return (
    <article
      onClick={onSelect}
      className={`group cp-card-interactive p-5 ${
        selected
          ? '!border-[var(--accent-primary)] !bg-[var(--bg-sage)] ring-1 ring-[var(--accent-primary)]/30'
          : item.rank === 1
            ? 'border-[var(--border-strong)]/80'
            : ''
      } ${onSelect ? 'cursor-pointer' : ''}`}
    >
      {/* Top Row: Rank, Ground Name, Assessment & AQI */}
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-0.5 text-xs font-semibold tabular-nums ${
                item.rank === 1
                  ? 'bg-[var(--accent-terracotta)] text-white shadow-2xs'
                  : 'bg-[var(--accent-primary)] text-[var(--text-on-accent)]'
              }`}
            >
              <span>#{item.rank}</span>
              {item.rank === 1 && <span className="font-medium opacity-95">Top Pick</span>}
            </span>
            {ground.ground_type && (
              <span className="text-xs font-medium text-[var(--text-secondary)] capitalize">
                {ground.ground_type.replace(/_/g, ' ')}
              </span>
            )}
            <span className="text-xs text-[var(--text-secondary)] tabular-nums inline-flex items-center gap-1">
              <MapPin className="h-3 w-3" aria-hidden="true" />
              {formatDistanceKm(ground.distance_km)}
            </span>
          </div>

          <h3 className="mt-1.5 cp-card-title text-[var(--text-heading)]">
            {ground.name}
          </h3>

          <div className="mt-2 flex flex-wrap items-center gap-2">
            <AccessVerificationBadge
              accessStatus={ground.access_status}
              verificationStatus={ground.verification_status}
            />
            <AssessmentBadge status={item.assessment_status} label={item.assessment_label} />
          </div>
        </div>

        <div className="flex flex-col items-start sm:items-end gap-1.5 shrink-0">
          <AqiBadge aqi={aqi} category={aqiCat} size="md" />
          <ConfidenceBadge
            score={item.confidence_score ?? ground.confidence_score}
            level={item.confidence_level ?? ground.confidence_level}
          />
        </div>
      </div>

      {/* Station Evidence & Weather Row */}
      <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3.5 text-xs">
        <div className="space-y-1.5">
          <div className="flex items-center gap-1.5 font-semibold text-[var(--text-main)]">
            <Radio className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" aria-hidden="true" />
            <span>Nearest Station Evidence</span>
          </div>
          {station ? (
            <>
              <p className="text-[var(--text-main)] font-medium truncate" title={station.name}>
                {station.name}
              </p>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[var(--text-secondary)]">
                <span className="tabular-nums">
                  Station distance: {formatDistanceKm(station.distance_km)}
                </span>
                <span className="tabular-nums">Age: {formatReadingAge(ageMin)}</span>
              </div>
              <div className="pt-0.5 flex flex-wrap items-center gap-2">
                <FreshnessBadge
                  observedAt={observedAt}
                  ageMinutes={station.reading_age_minutes}
                  status={station.freshness}
                  showAge={false}
                />
                <span className="text-[11px] text-[var(--text-secondary)]">
                  Observed: {formatTimestamp(observedAt)}
                </span>
              </div>
            </>
          ) : (
            <p className="text-[var(--text-secondary)]">
              No nearby monitoring station data available for this ground.
            </p>
          )}
        </div>

        <div className="space-y-1.5 md:border-l md:border-[var(--border-subtle)] md:pl-3.5">
          <div className="flex items-center gap-1.5 font-semibold text-[var(--text-main)]">
            <Cloud className="h-3.5 w-3.5 text-[var(--accent-secondary)]" aria-hidden="true" />
            <span>Current Weather</span>
          </div>
          {item.weather ? (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[var(--text-main)]">
              <span className="tabular-nums">
                Temp: {formatNumberOrUnavailable(item.weather.temperature_c, 1, ' °C')}
              </span>
              <span className="inline-flex items-center gap-1 tabular-nums">
                <Droplets className="h-3 w-3 text-[var(--text-secondary)]" aria-hidden="true" />
                {formatNumberOrUnavailable(item.weather.humidity_pct, 0, '%')}
              </span>
              <span className="inline-flex items-center gap-1 tabular-nums">
                <Wind className="h-3 w-3 text-[var(--text-secondary)]" aria-hidden="true" />
                {item.weather.wind_speed_kmh != null
                  ? formatNumberOrUnavailable(item.weather.wind_speed_kmh, 1, ' km/h')
                  : formatNumberOrUnavailable(item.weather.wind_speed_ms, 1, ' m/s')}
              </span>
              {item.weather.condition && (
                <span className="text-[var(--text-secondary)] capitalize">{item.weather.condition}</span>
              )}
            </div>
          ) : (
            <p className="text-[var(--text-secondary)]">Weather observations unavailable.</p>
          )}
        </div>
      </div>

      {/* Reasons & Warnings */}
      {((item.reasons && item.reasons.length > 0) ||
        (item.warnings && item.warnings.length > 0) ||
        (item.missing_information && item.missing_information.length > 0)) && (
        <div className="mt-3.5 space-y-2 text-xs">
          {item.reasons && item.reasons.length > 0 && (
            <ul className="space-y-1 text-[var(--text-main)]">
              {item.reasons.map((reason, idx) => (
                <li key={idx} className="flex items-start gap-1.5">
                  <span className="mt-1.5 h-1 w-1 rounded-full bg-[var(--accent-primary)] shrink-0" />
                  <span>{reason}</span>
                </li>
              ))}
            </ul>
          )}

          {item.warnings && item.warnings.length > 0 && (
            <div className="rounded-lg border border-[var(--badge-mod-border)] bg-[var(--badge-mod-bg)] px-3 py-2 text-[var(--badge-mod-text)]">
              {item.warnings.map((w, idx) => (
                <div key={idx} className="flex items-start gap-1.5">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" aria-hidden="true" />
                  <span>{w}</span>
                </div>
              ))}
            </div>
          )}

          {item.missing_information && item.missing_information.length > 0 && (
            <div className="flex items-start gap-1.5 text-[var(--text-secondary)]">
              <Info className="h-3.5 w-3.5 shrink-0 mt-0.5" aria-hidden="true" />
              <span>Missing evidence: {item.missing_information.join(', ')}</span>
            </div>
          )}
        </div>
      )}

      {/* Footer Action */}
      <div className="mt-4 flex items-center justify-between border-t border-[var(--border-subtle)] pt-3">
        <span className="text-[11px] text-[var(--text-secondary)]">
          {item.data_source ? `Source: ${item.data_source}` : 'Source: ClearPlay API'}
        </span>
        <Link
          to={`/grounds/${encodeURIComponent(ground.ground_id)}`}
          onClick={(e) => e.stopPropagation()}
          className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--accent-primary)] hover:text-[var(--accent-terracotta)] transition-colors"
        >
          <span>View Details</span>
          <ArrowRight className="h-3.5 w-3.5 motion-safe:transition-transform motion-safe:group-hover:translate-x-0.5" aria-hidden="true" />
        </Link>
      </div>
    </article>
  );
}
