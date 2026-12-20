import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { ApiError, api, roundCoordinate } from './client';

function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof DOMException && error.name === 'AbortError') return false;
  if (error instanceof ApiError) {
    if (error.status >= 400 && error.status < 500 && error.status !== 408) {
      return false;
    }
  }
  return failureCount < 2;
}

export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    queryFn: ({ signal }) => api.health(signal),
    staleTime: 60_000,
    retry: 1,
  });
}

export function useHealthDependencies(enabled = true) {
  return useQuery({
    queryKey: ['health', 'dependencies'],
    queryFn: ({ signal }) => api.healthDependencies(signal),
    enabled,
    staleTime: 60_000,
    retry: 0,
  });
}

export function useLocationSearch(query: string) {
  const trimmed = query.trim();
  return useQuery({
    queryKey: ['locations', 'search', trimmed],
    queryFn: ({ signal }) => api.searchLocations(trimmed, signal),
    enabled: trimmed.length >= 2,
    staleTime: 5 * 60_000,
    retry: false,
  });
}

export function useRecommendations(params: {
  latitude: number | null;
  longitude: number | null;
  radius_km: number;
  duration_minutes: number;
  label?: string;
  enabled?: boolean;
}) {
  const hasCoords =
    typeof params.latitude === 'number' &&
    typeof params.longitude === 'number' &&
    Number.isFinite(params.latitude) &&
    Number.isFinite(params.longitude);

  const roundedLat = hasCoords ? roundCoordinate(params.latitude as number) : null;
  const roundedLon = hasCoords ? roundCoordinate(params.longitude as number) : null;

  return useQuery({
    queryKey: [
      'recommendations',
      roundedLat,
      roundedLon,
      params.radius_km,
      params.duration_minutes,
    ],
    queryFn: ({ signal }) =>
      api.getRecommendations(
        {
          latitude: params.latitude as number,
          longitude: params.longitude as number,
          radius_km: params.radius_km,
          duration_minutes: params.duration_minutes,
          label: params.label,
        },
        signal
      ),
    enabled: hasCoords && (params.enabled ?? true),
    placeholderData: keepPreviousData,
    staleTime: 2 * 60_000,
    retry: shouldRetry,
  });
}

export function useGrounds(params: {
  latitude: number | null;
  longitude: number | null;
  radius_km?: number;
  ground_type?: string;
  access_type?: string;
  verification_status?: string;
  enabled?: boolean;
}) {
  const hasCoords =
    typeof params.latitude === 'number' &&
    typeof params.longitude === 'number' &&
    Number.isFinite(params.latitude) &&
    Number.isFinite(params.longitude);

  const roundedLat = hasCoords ? roundCoordinate(params.latitude as number) : null;
  const roundedLon = hasCoords ? roundCoordinate(params.longitude as number) : null;

  return useQuery({
    queryKey: [
      'grounds',
      roundedLat,
      roundedLon,
      params.radius_km,
      params.ground_type,
      params.access_type,
      params.verification_status,
    ],
    queryFn: ({ signal }) =>
      api.getGrounds(
        {
          latitude: params.latitude as number,
          longitude: params.longitude as number,
          radius_km: params.radius_km,
          ground_type: params.ground_type,
          access_type: params.access_type,
          verification_status: params.verification_status,
        },
        signal
      ),
    enabled: hasCoords && (params.enabled ?? true),
    placeholderData: keepPreviousData,
    staleTime: 2 * 60_000,
    retry: shouldRetry,
  });
}

export function useGroundDetail(groundId?: string) {
  return useQuery({
    queryKey: ['ground', groundId],
    queryFn: ({ signal }) => api.getGroundDetail(groundId as string, signal),
    enabled: Boolean(groundId),
    staleTime: 2 * 60_000,
    retry: shouldRetry,
  });
}

export function useGroundEnvironment(groundId?: string) {
  return useQuery({
    queryKey: ['ground', groundId, 'environment'],
    queryFn: ({ signal }) => api.getGroundEnvironment(groundId as string, signal),
    enabled: Boolean(groundId),
    staleTime: 2 * 60_000,
    retry: shouldRetry,
  });
}

export function useGroundStations(groundId?: string) {
  return useQuery({
    queryKey: ['ground', groundId, 'stations'],
    queryFn: ({ signal }) => api.getGroundStations(groundId as string, signal),
    enabled: Boolean(groundId),
    staleTime: 2 * 60_000,
    retry: shouldRetry,
  });
}

export function useGroundRecommendation(groundId?: string, durationMinutes = 90) {
  return useQuery({
    queryKey: ['ground', groundId, 'recommendation', durationMinutes],
    queryFn: ({ signal }) =>
      api.getGroundRecommendation(groundId as string, { duration_minutes: durationMinutes }, signal),
    enabled: Boolean(groundId),
    staleTime: 2 * 60_000,
    retry: shouldRetry,
  });
}

export function useNearbyStations(params: {
  latitude: number | null;
  longitude: number | null;
  radius_km?: number;
  enabled?: boolean;
}) {
  const hasCoords =
    typeof params.latitude === 'number' &&
    typeof params.longitude === 'number' &&
    Number.isFinite(params.latitude) &&
    Number.isFinite(params.longitude);

  const roundedLat = hasCoords ? roundCoordinate(params.latitude as number) : null;
  const roundedLon = hasCoords ? roundCoordinate(params.longitude as number) : null;

  return useQuery({
    queryKey: ['stations', 'nearby', roundedLat, roundedLon, params.radius_km],
    queryFn: ({ signal }) =>
      api.getNearbyStations(
        {
          latitude: params.latitude as number,
          longitude: params.longitude as number,
          radius_km: params.radius_km,
        },
        signal
      ),
    enabled: hasCoords && (params.enabled ?? true),
    placeholderData: keepPreviousData,
    staleTime: 2 * 60_000,
    retry: shouldRetry,
  });
}

export function useStation(stationId?: string | null) {
  return useQuery({
    queryKey: ['station', stationId],
    queryFn: ({ signal }) => api.getStation(stationId as string, signal),
    enabled: Boolean(stationId),
    staleTime: 2 * 60_000,
    retry: shouldRetry,
  });
}

export function useStationHistory(stationId?: string | null, rangeHours = 24) {
  const fromIso = new Date(Date.now() - rangeHours * 3600_000).toISOString();
  return useQuery({
    queryKey: ['station', stationId, 'history', rangeHours],
    queryFn: ({ signal }) =>
      api.getStationHistory(stationId as string, { from: fromIso }, signal),
    enabled: Boolean(stationId),
    staleTime: 2 * 60_000,
    retry: shouldRetry,
  });
}

export function useAnalyticsHourly(params: {
  station_id: string | null;
  range_hours?: number;
}) {
  const hours = params.range_hours ?? 72;
  const fromIso = new Date(Date.now() - hours * 3600_000).toISOString();
  return useQuery({
    queryKey: ['analytics', 'hourly', params.station_id, hours],
    queryFn: ({ signal }) =>
      api.getAnalyticsHourly(
        {
          station_id: params.station_id as string,
          from: fromIso,
        },
        signal
      ),
    enabled: Boolean(params.station_id),
    staleTime: 2 * 60_000,
    retry: shouldRetry,
  });
}

export function useAnalyticsTrends(params: {
  station_id: string | null;
  range_hours?: number;
}) {
  const hours = params.range_hours ?? 72;
  const fromIso = new Date(Date.now() - hours * 3600_000).toISOString();
  return useQuery({
    queryKey: ['analytics', 'trends', params.station_id, hours],
    queryFn: ({ signal }) =>
      api.getAnalyticsTrends(
        {
          station_id: params.station_id as string,
          from: fromIso,
        },
        signal
      ),
    enabled: Boolean(params.station_id),
    staleTime: 2 * 60_000,
    retry: shouldRetry,
  });
}

export function useAnalyticsCoverage(params: {
  latitude?: number | null;
  longitude?: number | null;
  radius_km?: number;
}) {
  return useQuery({
    queryKey: ['analytics', 'coverage', params],
    queryFn: ({ signal }) =>
      api.getAnalyticsCoverage(
        {
          latitude: params.latitude ?? undefined,
          longitude: params.longitude ?? undefined,
          radius_km: params.radius_km,
        },
        signal
      ),
    staleTime: 2 * 60_000,
    retry: shouldRetry,
  });
}
