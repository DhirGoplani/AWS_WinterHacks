import type {
  AqiCategory,
  ConfidenceLevel,
  FreshnessStatus,
  PollutantReading,
  PollutantsMap,
} from '../types/api';

/**
 * Exact freshness thresholds per specification:
 * - 0-30 min: Fresh
 * - >30-60 min: Aging
 * - >60-180 min (1-3 hours): Stale
 * - >180 min (>3 hours): Very stale
 * - Missing/invalid: Unknown
 */
export function getReadingAgeMinutes(
  observedAt?: string | null,
  explicitAgeMinutes?: number | null
): number | null {
  if (typeof explicitAgeMinutes === 'number' && Number.isFinite(explicitAgeMinutes) && explicitAgeMinutes >= 0) {
    return Math.round(explicitAgeMinutes);
  }
  if (!observedAt) return null;
  const parsed = Date.parse(observedAt);
  if (Number.isNaN(parsed)) return null;
  const diffMin = (Date.now() - parsed) / 60000;
  if (!Number.isFinite(diffMin) || diffMin < 0) return 0;
  return Math.round(diffMin);
}

export function classifyFreshness(
  observedAt?: string | null,
  explicitAgeMinutes?: number | null,
  backendStatus?: string | null
): FreshnessStatus {
  const age = getReadingAgeMinutes(observedAt, explicitAgeMinutes);
  if (age !== null) {
    if (age <= 30) return 'fresh';
    if (age <= 60) return 'aging';
    if (age <= 180) return 'stale';
    return 'very_stale';
  }
  if (backendStatus) {
    const norm = backendStatus.toLowerCase().replace(/[\s-]+/g, '_');
    if (norm === 'fresh' || norm === 'aging' || norm === 'stale' || norm === 'very_stale') {
      return norm;
    }
  }
  return 'unknown';
}

export function formatFreshnessLabel(status: FreshnessStatus): string {
  switch (status) {
    case 'fresh':
      return 'Fresh';
    case 'aging':
      return 'Aging';
    case 'stale':
      return 'Stale';
    case 'very_stale':
      return 'Very stale';
    default:
      return 'Unknown';
  }
}

export function formatReadingAge(ageMinutes: number | null): string {
  if (ageMinutes === null || !Number.isFinite(ageMinutes)) return 'Unavailable';
  if (ageMinutes < 1) return 'Just now';
  if (ageMinutes < 60) return `${ageMinutes}m ago`;
  const hours = Math.floor(ageMinutes / 60);
  const mins = ageMinutes % 60;
  if (hours < 24) return mins > 0 ? `${hours}h ${mins}m ago` : `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ${hours % 24}h ago`;
}

/**
 * Confidence thresholds per specification:
 * - 80-100: High
 * - 55-79: Medium
 * - 30-54: Low
 * - <30: Insufficient
 */
export function classifyConfidence(
  score?: number | null,
  backendLevel?: string | null
): ConfidenceLevel {
  if (typeof score === 'number' && Number.isFinite(score)) {
    if (score >= 80) return 'high';
    if (score >= 55) return 'medium';
    if (score >= 30) return 'low';
    return 'insufficient';
  }
  if (backendLevel) {
    const norm = backendLevel.toLowerCase().trim();
    if (norm === 'high' || norm === 'medium' || norm === 'low' || norm === 'insufficient') {
      return norm;
    }
  }
  return 'unknown';
}

export function formatConfidenceLabel(level: ConfidenceLevel): string {
  switch (level) {
    case 'high':
      return 'High';
    case 'medium':
      return 'Medium';
    case 'low':
      return 'Low';
    case 'insufficient':
      return 'Insufficient';
    default:
      return 'Unknown';
  }
}

export function classifyAqi(aqi?: number | null, category?: string | null): AqiCategory {
  if (category) {
    const norm = category.toLowerCase().trim();
    if (norm.includes('good') || norm.includes('satisfactory')) return 'good';
    if (norm.includes('moderate')) return 'moderate';
    if (norm.includes('poor') && !norm.includes('very')) return 'poor';
    if (norm.includes('very poor') || norm.includes('severe') || norm.includes('hazardous')) return 'severe';
  }
  if (typeof aqi === 'number' && Number.isFinite(aqi)) {
    if (aqi <= 50) return 'good';
    if (aqi <= 100) return 'moderate';
    if (aqi <= 200) return 'poor';
    return 'severe';
  }
  return 'unknown';
}

export function getSemanticStyles(
  tone: 'good' | 'moderate' | 'poor' | 'severe' | 'unknown'
): { bg: string; text: string; border: string; dot: string } {
  switch (tone) {
    case 'good':
      return {
        bg: 'bg-[var(--badge-good-bg)]',
        text: 'text-[var(--badge-good-text)]',
        border: 'border-[var(--badge-good-border)]',
        dot: 'bg-[var(--badge-good-dot)]',
      };
    case 'moderate':
      return {
        bg: 'bg-[var(--badge-mod-bg)]',
        text: 'text-[var(--badge-mod-text)]',
        border: 'border-[var(--badge-mod-border)]',
        dot: 'bg-[var(--badge-mod-dot)]',
      };
    case 'poor':
      return {
        bg: 'bg-[var(--badge-poor-bg)]',
        text: 'text-[var(--badge-poor-text)]',
        border: 'border-[var(--badge-poor-border)]',
        dot: 'bg-[var(--badge-poor-dot)]',
      };
    case 'severe':
      return {
        bg: 'bg-[var(--badge-sev-bg)]',
        text: 'text-[var(--badge-sev-text)]',
        border: 'border-[var(--badge-sev-border)]',
        dot: 'bg-[var(--badge-sev-dot)]',
      };
    default:
      return {
        bg: 'bg-[var(--badge-unk-bg)]',
        text: 'text-[var(--badge-unk-text)]',
        border: 'border-[var(--badge-unk-border)]',
        dot: 'bg-[var(--badge-unk-dot)]',
      };
  }
}

export function getFreshnessStyles(status: FreshnessStatus) {
  switch (status) {
    case 'fresh':
      return getSemanticStyles('good');
    case 'aging':
      return getSemanticStyles('moderate');
    case 'stale':
      return getSemanticStyles('poor');
    case 'very_stale':
      return getSemanticStyles('severe');
    default:
      return getSemanticStyles('unknown');
  }
}

export function getConfidenceStyles(level: ConfidenceLevel) {
  switch (level) {
    case 'high':
      return getSemanticStyles('good');
    case 'medium':
      return getSemanticStyles('moderate');
    case 'low':
      return getSemanticStyles('poor');
    case 'insufficient':
      return getSemanticStyles('severe');
    default:
      return getSemanticStyles('unknown');
  }
}

export function formatNumberOrUnavailable(
  val?: number | null,
  decimals = 0,
  suffix = ''
): string {
  if (typeof val !== 'number' || !Number.isFinite(val)) return 'Unavailable';
  return `${val.toFixed(decimals)}${suffix}`;
}

export function formatDistanceKm(km?: number | null): string {
  if (typeof km !== 'number' || !Number.isFinite(km)) return 'Unavailable';
  if (km < 1) return `${Math.round(km * 1000)} m`;
  return `${km.toFixed(1)} km`;
}

export function formatTimestamp(ts?: string | null): string {
  if (!ts) return 'Unavailable';
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return 'Unavailable';
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export const POLLUTANT_META: Array<{
  key: keyof PollutantsMap;
  label: string;
  defaultUnit: string;
}> = [
  { key: 'pm25', label: 'PM2.5', defaultUnit: 'µg/m³' },
  { key: 'pm10', label: 'PM10', defaultUnit: 'µg/m³' },
  { key: 'no2', label: 'NO₂', defaultUnit: 'µg/m³' },
  { key: 'o3', label: 'O₃', defaultUnit: 'µg/m³' },
  { key: 'so2', label: 'SO₂', defaultUnit: 'µg/m³' },
  { key: 'co', label: 'CO', defaultUnit: 'mg/m³' },
  { key: 'nh3', label: 'NH₃', defaultUnit: 'µg/m³' },
];

export function extractPollutant(
  raw: PollutantReading | number | null | undefined,
  defaultUnit: string
): { value: number; unit: string } | null {
  if (raw === null || raw === undefined) return null;
  if (typeof raw === 'number') {
    return Number.isFinite(raw) ? { value: raw, unit: defaultUnit } : null;
  }
  if (typeof raw.value === 'number' && Number.isFinite(raw.value)) {
    return { value: raw.value, unit: raw.unit || defaultUnit };
  }
  return null;
}

export function formatAccessStatus(status?: string | null): string {
  switch ((status || '').toLowerCase()) {
    case 'public':
      return 'Public Access';
    case 'restricted':
      return 'Restricted';
    case 'members_only':
      return 'Members Only';
    default:
      return 'Access Unknown';
  }
}

export function formatVerificationStatus(status?: string | null): string {
  switch ((status || '').toLowerCase()) {
    case 'verified':
      return 'Verified';
    case 'pending':
      return 'Verification Pending';
    case 'unverified':
      return 'Unverified';
    default:
      return 'Unverified';
  }
}
