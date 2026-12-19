import { CheckCircle2, Clock, HelpCircle, ShieldAlert, ShieldCheck } from 'lucide-react';
import {
  classifyAqi,
  classifyConfidence,
  classifyFreshness,
  formatAccessStatus,
  formatConfidenceLabel,
  formatFreshnessLabel,
  formatReadingAge,
  formatVerificationStatus,
  getConfidenceStyles,
  getFreshnessStyles,
  getReadingAgeMinutes,
  getSemanticStyles,
} from '../utils/evidence';

export function AqiBadge({
  aqi,
  category,
  size = 'md',
}: {
  aqi?: number | null;
  category?: string | null;
  size?: 'sm' | 'md' | 'lg';
}) {
  const cat = classifyAqi(aqi, category);
  const styles = getSemanticStyles(cat);
  const hasAqi = typeof aqi === 'number' && Number.isFinite(aqi);
  const label = category || (cat === 'unknown' ? 'AQI Unavailable' : cat.charAt(0).toUpperCase() + cat.slice(1));

  const sizeClasses =
    size === 'lg'
      ? 'px-3 py-1.5 text-sm'
      : size === 'sm'
        ? 'px-2 py-0.5 text-xs'
        : 'px-2.5 py-1 text-xs';

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border font-medium ${styles.bg} ${styles.text} ${styles.border} ${sizeClasses}`}
    >
      <span className={`h-2 w-2 rounded-full ${styles.dot}`} aria-hidden="true" />
      <span className="tabular-nums font-semibold">{hasAqi ? `AQI ${Math.round(aqi)}` : 'AQI —'}</span>
      <span className="opacity-85">· {label}</span>
    </span>
  );
}

export function FreshnessBadge({
  observedAt,
  ageMinutes,
  status: backendStatus,
  showAge = true,
}: {
  observedAt?: string | null;
  ageMinutes?: number | null;
  status?: string | null;
  showAge?: boolean;
}) {
  const computedAge = getReadingAgeMinutes(observedAt, ageMinutes);
  const status = classifyFreshness(observedAt, ageMinutes, backendStatus);
  const styles = getFreshnessStyles(status);
  const label = formatFreshnessLabel(status);
  const ageText = showAge && computedAge !== null ? ` (${formatReadingAge(computedAge)})` : '';

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs font-medium ${styles.bg} ${styles.text} ${styles.border}`}
      title="Data freshness based on last station observation timestamp"
    >
      <Clock className="h-3 w-3 shrink-0" aria-hidden="true" />
      <span>
        {label}
        {ageText}
      </span>
    </span>
  );
}

export function ConfidenceBadge({
  score,
  level: backendLevel,
}: {
  score?: number | null;
  level?: string | null;
}) {
  const level = classifyConfidence(score, backendLevel);
  const styles = getConfidenceStyles(level);
  const label = formatConfidenceLabel(level);
  const hasScore = typeof score === 'number' && Number.isFinite(score);

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs font-medium ${styles.bg} ${styles.text} ${styles.border}`}
      title="Evidence confidence reflects data coverage, proximity, and freshness—not environmental safety"
    >
      <ShieldCheck className="h-3 w-3 shrink-0" aria-hidden="true" />
      <span>
        Confidence: {label}
        {hasScore ? ` (${Math.round(score)}/100)` : ''}
      </span>
    </span>
  );
}

export function AssessmentBadge({
  status,
  label,
}: {
  status?: string | null;
  label?: string | null;
}) {
  const norm = (status || '').toLowerCase();
  let tone: 'good' | 'moderate' | 'poor' | 'severe' | 'unknown' = 'unknown';
  let display = label || 'Assessment Unavailable';

  if (norm === 'recommended_option' || norm === 'suitable' || norm === 'favorable' || norm === 'good') {
    tone = 'good';
    display = label || 'Recommended Option';
  } else if (norm === 'caution' || norm === 'moderate') {
    tone = 'moderate';
    display = label || 'Use Caution';
  } else if (norm === 'unsuitable' || norm === 'poor' || norm === 'avoid' || norm === 'restricted_access') {
    tone = 'severe';
    display = label || (norm === 'restricted_access' ? 'Restricted Access' : 'Unsuitable');
  } else if (norm === 'insufficient_evidence' || norm === 'insufficient_data' || norm === 'insufficient' || norm === 'not_assessed') {
    tone = 'unknown';
    display = label || (norm === 'not_assessed' ? 'Not Assessed' : 'Insufficient Data');
  }

  const styles = getSemanticStyles(tone);

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium ${styles.bg} ${styles.text} ${styles.border}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${styles.dot}`} aria-hidden="true" />
      <span>{display}</span>
    </span>
  );
}

export function AccessVerificationBadge({
  accessStatus,
  verificationStatus,
}: {
  accessStatus?: string | null;
  verificationStatus?: string | null;
}) {
  const accessLabel = formatAccessStatus(accessStatus);
  const verLabel = formatVerificationStatus(verificationStatus);
  const isVerified = (verificationStatus || '').toLowerCase() === 'verified';

  return (
    <span className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-2.5 py-0.5 text-xs font-medium text-[var(--text-main)]">
      {isVerified ? (
        <CheckCircle2 className="h-3 w-3 text-[var(--accent-primary)]" aria-hidden="true" />
      ) : accessStatus ? (
        <ShieldAlert className="h-3 w-3 text-[var(--text-secondary)]" aria-hidden="true" />
      ) : (
        <HelpCircle className="h-3 w-3 text-[var(--text-secondary)]" aria-hidden="true" />
      )}
      <span>
        {accessLabel} · {verLabel}
      </span>
    </span>
  );
}
