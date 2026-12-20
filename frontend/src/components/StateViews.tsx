import { AlertCircle, RefreshCw, WifiOff } from 'lucide-react';
import type { ReactNode } from 'react';
import { ApiError } from '../api/client';

export function CardSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="space-y-3.5" aria-busy="true" aria-label="Loading content">
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="cp-card p-5 motion-safe:animate-pulse"
        >
          <div className="flex items-start justify-between gap-4">
            <div className="space-y-2.5 flex-1">
              <div className="flex items-center gap-2">
                <div className="h-5 w-10 rounded-md bg-[var(--bg-sage)]" />
                <div className="h-4 w-24 rounded bg-[var(--bg-secondary)]" />
              </div>
              <div className="h-5 w-2/5 rounded bg-[var(--border-subtle)]" />
              <div className="flex gap-2">
                <div className="h-5 w-28 rounded-md bg-[var(--bg-secondary)]" />
                <div className="h-5 w-24 rounded-md bg-[var(--bg-secondary)]" />
              </div>
            </div>
            <div className="flex flex-col items-end gap-1.5">
              <div className="h-7 w-28 rounded-md bg-[var(--bg-sage)]" />
              <div className="h-5 w-32 rounded-md bg-[var(--bg-secondary)]" />
            </div>
          </div>
          <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)]/60 p-3.5">
            <div className="space-y-2">
              <div className="h-3.5 w-32 rounded bg-[var(--border-subtle)]" />
              <div className="h-3.5 w-48 rounded bg-[var(--bg-card)]" />
            </div>
            <div className="space-y-2">
              <div className="h-3.5 w-28 rounded bg-[var(--border-subtle)]" />
              <div className="h-3.5 w-44 rounded bg-[var(--bg-card)]" />
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

export function ErrorBanner({
  error,
  onRetry,
  title,
}: {
  error: unknown;
  onRetry?: () => void;
  title?: string;
}) {
  const apiErr = error instanceof ApiError ? error : null;
  const isNetwork = apiErr?.isNetworkError || apiErr?.isTimeout;
  const heading =
    title ||
    (apiErr?.isTimeout
      ? 'Request timed out'
      : apiErr?.isNetworkError
        ? 'Backend service unavailable'
        : 'Unable to load data');
  const message =
    error instanceof Error
      ? error.message
      : 'An unexpected error occurred while communicating with the API.';

  return (
    <div
      role="alert"
      className="rounded-xl border border-[var(--badge-sev-border)] bg-[var(--badge-sev-bg)] p-4 text-[var(--text-main)]"
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-start gap-3">
          {isNetwork ? (
            <WifiOff className="h-5 w-5 text-[var(--badge-sev-text)] shrink-0 mt-0.5" aria-hidden="true" />
          ) : (
            <AlertCircle className="h-5 w-5 text-[var(--badge-sev-text)] shrink-0 mt-0.5" aria-hidden="true" />
          )}
          <div>
            <h3 className="text-sm font-semibold text-[var(--badge-sev-text)]">{heading}</h3>
            <p className="mt-0.5 text-sm text-[var(--text-main)] opacity-90">{message}</p>
          </div>
        </div>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-1.5 self-start sm:self-center rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-1.5 text-xs font-medium text-[var(--text-main)] hover:bg-[var(--bg-elevated)] transition-colors cursor-pointer shrink-0"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Retry
          </button>
        )}
      </div>
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="cp-card px-6 py-12 text-center">
      {icon && (
        <div className="mx-auto mb-3.5 flex h-11 w-11 items-center justify-center rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-[var(--accent-primary)]">
          {icon}
        </div>
      )}
      <h3 className="font-editorial text-lg font-medium text-[var(--text-heading)]">{title}</h3>
      <p className="mx-auto mt-1.5 max-w-md text-sm text-[var(--text-secondary)]">{description}</p>
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}
