import { Loader2, LocateFixed, MapPin, Search, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useLocationSearch } from '../api/hooks';
import type { LocationSuggestion } from '../types/api';

export interface SelectedLocation {
  label: string;
  lat: number;
  lon: number;
}

export function LocationSearch({
  value,
  onSelect,
  placeholder = 'Search city, area, or ground...',
  showGeolocation = true,
  className = '',
}: {
  value: SelectedLocation | null;
  onSelect: (loc: SelectedLocation) => void;
  placeholder?: string;
  showGeolocation?: boolean;
  className?: string;
}) {
  const [query, setQuery] = useState(value?.label ?? '');
  const [debouncedQuery, setDebouncedQuery] = useState(value?.label ?? '');
  const [open, setOpen] = useState(false);
  const [geoLoading, setGeoLoading] = useState(false);
  const [geoError, setGeoError] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (value?.label && value.label !== query && !open) {
      setQuery(value.label);
      setDebouncedQuery(value.label);
    }
  }, [value?.label]);

  useEffect(() => {
    if (!open) return;
    const timer = window.setTimeout(() => {
      setDebouncedQuery(query);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [query, open]);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  const { data: suggestions = [], isFetching, isError } = useLocationSearch(open ? debouncedQuery : '');
  const isDebouncing = open && query.trim().length >= 2 && query.trim() !== debouncedQuery.trim();

  const handleSelectSuggestion = (item: LocationSuggestion) => {
    const label =
      item.display_name ||
      [item.name, item.city, item.state].filter(Boolean).join(', ');
    setQuery(label);
    setOpen(false);
    setGeoError(null);
    onSelect({ label, lat: item.lat, lon: item.lon });
  };

  const handleUseMyLocation = () => {
    setGeoError(null);
    if (!('geolocation' in navigator)) {
      setGeoError('Geolocation is not supported by this browser.');
      return;
    }
    setGeoLoading(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setGeoLoading(false);
        const label = `My Location (${pos.coords.latitude.toFixed(4)}, ${pos.coords.longitude.toFixed(4)})`;
        setQuery(label);
        setOpen(false);
        onSelect({
          label,
          lat: Number(pos.coords.latitude.toFixed(5)),
          lon: Number(pos.coords.longitude.toFixed(5)),
        });
      },
      (err) => {
        setGeoLoading(false);
        if (err.code === err.PERMISSION_DENIED) {
          setGeoError('Location permission denied. Please search for a city or area instead.');
        } else if (err.code === err.POSITION_UNAVAILABLE) {
          setGeoError('Current location is unavailable. Please search manually.');
        } else {
          setGeoError('Location lookup timed out. Please try again or search manually.');
        }
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 }
    );
  };

  return (
    <div ref={containerRef} className={`relative ${className}`}>
      <div className="flex flex-col sm:flex-row gap-2">
        <div className="relative flex-1">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-secondary)]"
            aria-hidden="true"
          />
          <input
            type="text"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setOpen(true);
            }}
            onFocus={() => setOpen(true)}
            placeholder={placeholder}
            aria-label="Search location"
            aria-expanded={open}
            aria-autocomplete="list"
            className="cp-input h-10 w-full py-2 pl-9 pr-8 text-sm"
          />
          {query && (
            <button
              type="button"
              onClick={() => {
                setQuery('');
                setDebouncedQuery('');
                setOpen(false);
              }}
              aria-label="Clear location search"
              className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-0.5 text-[var(--text-secondary)] hover:text-[var(--text-main)] cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        {showGeolocation && (
          <button
            type="button"
            onClick={handleUseMyLocation}
            disabled={geoLoading}
            className="inline-flex h-10 items-center justify-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3.5 text-sm font-medium text-[var(--text-main)] hover:border-[var(--border-strong)] disabled:opacity-60 transition-colors cursor-pointer shrink-0"
          >
            {geoLoading ? (
              <Loader2 className="h-4 w-4 animate-spin text-[var(--accent-primary)]" aria-hidden="true" />
            ) : (
              <LocateFixed className="h-4 w-4 text-[var(--accent-terracotta)]" aria-hidden="true" />
            )}
            <span>Use My Location</span>
          </button>
        )}
      </div>

      {geoError && (
        <p className="mt-1.5 text-xs text-[var(--badge-poor-text)]" role="status">
          {geoError}
        </p>
      )}

      {open && query.trim().length >= 2 && (
        <div
          role="listbox"
          className="absolute left-0 right-0 z-30 mt-1.5 max-h-64 overflow-y-auto rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-card)] shadow-lg"
        >
          {isFetching || isDebouncing ? (
            <div className="flex items-center gap-2 px-3.5 py-3 text-xs text-[var(--text-secondary)]">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Searching locations…
            </div>
          ) : isError ? (
            <div className="px-3.5 py-3 text-xs text-[var(--badge-sev-text)]">
              Location search is currently unavailable. Check backend connection.
            </div>
          ) : suggestions.length === 0 ? (
            <div className="px-3.5 py-3 text-xs text-[var(--text-secondary)]">
              No matching locations found for “{query.trim()}”.
            </div>
          ) : (
            <ul className="divide-y divide-[var(--border-subtle)]">
              {suggestions.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => handleSelectSuggestion(item)}
                    className="flex w-full items-start gap-2.5 px-3.5 py-2.5 text-left hover:bg-[var(--bg-secondary)] transition-colors cursor-pointer"
                  >
                    <MapPin className="h-4 w-4 text-[var(--accent-primary)] shrink-0 mt-0.5" aria-hidden="true" />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-[var(--text-main)]">{item.name}</p>
                      {(item.city || item.state) && (
                        <p className="truncate text-xs text-[var(--text-secondary)]">
                          {[item.city, item.state].filter(Boolean).join(', ')}
                        </p>
                      )}
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
