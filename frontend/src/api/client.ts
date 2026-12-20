import type {
  AnalyticsCoverageResponse,
  AnalyticsHourlyResponse,
  AnalyticsTrendsResponse,
  GroundDetailResponse,
  GroundEnvironmentResponse,
  GroundStationsResponse,
  GroundSummary,
  HealthDependenciesResponse,
  HealthResponse,
  LocationSuggestion,
  RecommendationItem,
  RecommendationsResponse,
  StationHistoryResponse,
  StationSummary,
} from '../types/api';

const DEFAULT_BASE_URL = '/api/v1';

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;
  if (typeof configured === 'string' && configured.trim().length > 0) {
    return configured.trim().replace(/\/+$/, '');
  }
  return DEFAULT_BASE_URL;
}

export class ApiError extends Error {
  status: number;
  code: string;
  isTimeout: boolean;
  isNetworkError: boolean;
  details?: unknown;

  constructor(
    message: string,
    opts: {
      status?: number;
      code?: string;
      isTimeout?: boolean;
      isNetworkError?: boolean;
      details?: unknown;
    } = {}
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = opts.status ?? 0;
    this.code = opts.code ?? 'API_ERROR';
    this.isTimeout = Boolean(opts.isTimeout);
    this.isNetworkError = Boolean(opts.isNetworkError);
    this.details = opts.details;
  }
}

interface RequestOptions {
  signal?: AbortSignal;
  timeoutMs?: number;
  params?: Record<string, string | number | boolean | undefined | null>;
}

// Precise user coordinates end up in proxy/CDN/server access logs as query parameters.
// 3 decimal places is ~100 m, which is ample for a 2-50 km search radius.
const COORDINATE_PARAMS = new Set(['latitude', 'longitude']);
const COORDINATE_DECIMALS = 3;

export function roundCoordinate(value: number): number {
  const factor = 10 ** COORDINATE_DECIMALS;
  const rounded = Math.round(value * factor) / factor;
  return Object.is(rounded, -0) ? 0 : rounded;
}

export function buildUrl(path: string, params?: RequestOptions['params']): string {
  const base = getApiBaseUrl();
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const full = `${base}${normalizedPath}`;
  if (!params) return full;

  const search = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && String(v).trim() !== '') {
      search.set(k, COORDINATE_PARAMS.has(k) && typeof v === 'number' ? String(roundCoordinate(v)) : String(v));
    }
  }
  const qs = search.toString();
  return qs ? `${full}?${qs}` : full;
}

function unwrapEnvelope<T>(payload: unknown): T {
  if (payload && typeof payload === 'object' && 'data' in payload) {
    return (payload as { data: T }).data;
  }
  return payload as T;
}

async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { signal, timeoutMs = 15000, params } = opts;
  const controller = new AbortController();
  let timedOut = false;

  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  const onExternalAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) {
      clearTimeout(timeoutId);
      throw new DOMException('Aborted', 'AbortError');
    }
    signal.addEventListener('abort', onExternalAbort, { once: true });
  }

  try {
    const url = buildUrl(path, params);
    const res = await fetch(url, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    });

    if (!res.ok) {
      let body: unknown = undefined;
      let detailMessage = `Request failed (${res.status})`;
      try {
        body = await res.json();
        if (body && typeof body === 'object') {
          const obj = body as Record<string, unknown>;
          if (obj.error && typeof obj.error === 'object' && 'message' in obj.error) {
            detailMessage = String((obj.error as { message: unknown }).message);
          } else if ('detail' in obj) {
            detailMessage = Array.isArray(obj.detail)
              ? obj.detail
                  .map((d) =>
                    d && typeof d === 'object' && 'msg' in d ? String((d as { msg: unknown }).msg) : String(d)
                  )
                  .join('; ')
              : String(obj.detail);
          } else if ('message' in obj) {
            detailMessage = String(obj.message);
          }
        }
      } catch {
        // non-json error body
      }
      throw new ApiError(detailMessage, {
        status: res.status,
        code: `HTTP_${res.status}`,
        details: body,
      });
    }

    const json = await res.json();
    return unwrapEnvelope<T>(json);
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === 'AbortError') {
      if (timedOut) {
        throw new ApiError('The server took too long to respond. Please try again.', {
          status: 408,
          code: 'TIMEOUT',
          isTimeout: true,
        });
      }
      throw err;
    }
    throw new ApiError(
      'Unable to reach the ClearPlay backend service. Check that the API server is running.',
      {
        status: 0,
        code: 'NETWORK_ERROR',
        isNetworkError: true,
      }
    );
  } finally {
    clearTimeout(timeoutId);
    if (signal) {
      signal.removeEventListener('abort', onExternalAbort);
    }
  }
}

function normalizeGround(raw: Record<string, unknown>): GroundSummary {
  return {
    ground_id: String(raw.ground_id ?? ''),
    name: String(raw.ground_name ?? raw.name ?? 'Unnamed Ground'),
    ground_type: (raw.ground_type as string | null) ?? null,
    address: (raw.address as string | null) ?? null,
    city: (raw.city as string | null) ?? null,
    state: (raw.state as string | null) ?? null,
    lat: Number(raw.latitude ?? raw.lat ?? 0),
    lon: Number(raw.longitude ?? raw.lon ?? 0),
    distance_km: typeof raw.distance_km === 'number' ? raw.distance_km : null,
    access_status: (raw.access_type ?? raw.access_status ?? null) as string | null,
    verification_status: (raw.verification_status ?? null) as string | null,
    source: (raw.source_type ?? raw.source ?? null) as string | null,
    aqi: typeof raw.aqi === 'number' ? raw.aqi : null,
    aqi_category: (raw.aqi_category ?? null) as string | null,
    nearest_station: null,
    confidence_score: typeof raw.confidence_score === 'number' ? raw.confidence_score : null,
    confidence_level: (raw.confidence_level ?? null) as string | null,
    assessment_status: (raw.assessment_status ?? null) as string | null,
  };
}

function normalizeStation(raw: Record<string, unknown>): StationSummary {
  const latest = raw.latest_reading as Record<string, unknown> | undefined;
  return {
    station_id: String(raw.station_id ?? ''),
    name: String(raw.station_name ?? raw.name ?? 'Unnamed Station'),
    city: (raw.city as string | null) ?? null,
    state: (raw.state as string | null) ?? null,
    lat: typeof raw.latitude === 'number' ? raw.latitude : typeof raw.lat === 'number' ? raw.lat : null,
    lon: typeof raw.longitude === 'number' ? raw.longitude : typeof raw.lon === 'number' ? raw.lon : null,
    distance_km: typeof raw.distance_km === 'number' ? raw.distance_km : null,
    aqi:
      typeof raw.aqi === 'number'
        ? raw.aqi
        : typeof latest?.aqi === 'number'
          ? latest.aqi
          : null,
    aqi_category: (raw.aqi_category ?? latest?.aqi_category ?? null) as string | null,
    last_observed_at: (raw.latest_reading_at ??
      raw.last_observed_at ??
      latest?.observed_at ??
      null) as string | null,
    reading_age_minutes:
      typeof raw.reading_age_minutes === 'number'
        ? raw.reading_age_minutes
        : typeof latest?.reading_age_minutes === 'number'
          ? latest.reading_age_minutes
          : null,
    freshness: (raw.freshness ?? latest?.freshness ?? null) as string | null,
    source: (raw.source ?? null) as string | null,
    pollutants: (raw.pollutants ?? latest?.pollutants ?? null) as StationSummary['pollutants'],
  };
}

function normalizeRecommendationItem(raw: Record<string, unknown>): RecommendationItem {
  const gRaw = (raw.ground ?? {}) as Record<string, unknown>;
  const envRaw = (raw.environment ?? {}) as Record<string, unknown>;
  const evRaw = (raw.evidence ?? {}) as Record<string, unknown>;
  const confRaw = (raw.confidence ?? {}) as Record<string, unknown>;
  const assessRaw = (raw.assessment ?? {}) as Record<string, unknown>;

  const hasWeather =
    envRaw.weather_status === 'available' ||
    envRaw.temperature_c != null ||
    envRaw.humidity_percent != null ||
    envRaw.wind_speed != null;

  const nearestStation: StationSummary | null = evRaw.station_id
    ? {
        station_id: String(evRaw.station_id),
        name: String(evRaw.station_name ?? evRaw.station_id),
        distance_km: typeof evRaw.station_distance_km === 'number' ? evRaw.station_distance_km : null,
        last_observed_at: (evRaw.latest_reading_at as string | null) ?? null,
        reading_age_minutes:
          typeof evRaw.reading_age_minutes === 'number' ? evRaw.reading_age_minutes : null,
        freshness: (evRaw.freshness as string | null) ?? null,
        aqi: typeof envRaw.aqi === 'number' ? envRaw.aqi : null,
        aqi_category: (envRaw.aqi_category as string | null) ?? null,
        pollutants: (envRaw.pollutants as StationSummary['pollutants']) ?? null,
      }
    : (raw.nearest_station as StationSummary | null) ?? null;

  return {
    rank: Number(raw.rank ?? 1),
    ground: normalizeGround(gRaw),
    aqi: typeof envRaw.aqi === 'number' ? envRaw.aqi : typeof raw.aqi === 'number' ? raw.aqi : null,
    aqi_category: (envRaw.aqi_category ?? raw.aqi_category ?? null) as string | null,
    assessment_status: (assessRaw.status ?? raw.assessment_status ?? null) as string | null,
    assessment_label: (raw.assessment_label as string | null) ?? null,
    confidence_score:
      typeof confRaw.score === 'number'
        ? confRaw.score
        : typeof raw.confidence_score === 'number'
          ? raw.confidence_score
          : null,
    confidence_level: (confRaw.level ?? raw.confidence_level ?? null) as string | null,
    nearest_station: nearestStation,
    weather: hasWeather
      ? {
          temperature_c:
            typeof envRaw.temperature_c === 'number' ? envRaw.temperature_c : null,
          humidity_pct:
            typeof envRaw.humidity_percent === 'number' ? envRaw.humidity_percent : null,
          wind_speed_kmh:
            typeof envRaw.wind_speed === 'number' ? envRaw.wind_speed : null,
          condition: (envRaw.condition as string | null) ?? null,
        }
      : (raw.weather as RecommendationItem['weather']) ?? null,
    reasons: Array.isArray(assessRaw.reasons)
      ? (assessRaw.reasons as string[])
      : Array.isArray(raw.reasons)
        ? (raw.reasons as string[])
        : [],
    warnings: Array.isArray(assessRaw.warnings)
      ? (assessRaw.warnings as string[])
      : Array.isArray(raw.warnings)
        ? (raw.warnings as string[])
        : [],
    missing_information: Array.isArray(raw.missing_information)
      ? (raw.missing_information as string[])
      : [],
    data_source: (envRaw.aqi_standard as string | null) ?? (raw.data_source as string | null) ?? null,
    observed_at: (evRaw.latest_reading_at as string | null) ?? (raw.observed_at as string | null) ?? null,
  };
}

export const api = {
  health: (signal?: AbortSignal) => request<HealthResponse>('/health', { signal, timeoutMs: 6000 }),

  healthDependencies: (signal?: AbortSignal) =>
    request<HealthDependenciesResponse>('/health/dependencies', { signal, timeoutMs: 8000 }),

  searchLocations: (q: string, signal?: AbortSignal) =>
    request<{ results?: Array<Record<string, unknown>> } | Array<Record<string, unknown>>>(
      '/locations/search',
      { params: { q }, signal }
    ).then((data) => {
      const list = Array.isArray(data) ? data : data.results ?? [];
      return list.map(
        (item, idx): LocationSuggestion => ({
          id: String(item.id ?? `${item.latitude ?? item.lat}-${item.longitude ?? item.lon}-${idx}`),
          name: String(item.label ?? item.name ?? ''),
          display_name: String(item.label ?? item.display_name ?? item.name ?? ''),
          city: (item.city as string | null) ?? null,
          state: (item.state as string | null) ?? null,
          lat: Number(item.latitude ?? item.lat),
          lon: Number(item.longitude ?? item.lon),
        })
      );
    }),

  getGrounds: (
    params: {
      latitude: number;
      longitude: number;
      radius_km?: number;
      ground_type?: string;
      access_type?: string;
      verification_status?: string;
      limit?: number;
    },
    signal?: AbortSignal
  ) =>
    request<{ items?: Array<Record<string, unknown>>; grounds?: Array<Record<string, unknown>> }>(
      '/grounds',
      { params, signal, timeoutMs: 25000 }
    ).then((data) => {
      const list = Array.isArray(data) ? data : data.items ?? data.grounds ?? [];
      return list.map(normalizeGround);
    }),

  getGroundDetail: (groundId: string, signal?: AbortSignal) =>
    request<Record<string, unknown>>(`/grounds/${encodeURIComponent(groundId)}`, {
      signal,
    }).then((raw): GroundDetailResponse => {
      if ('ground' in raw) {
        return raw as unknown as GroundDetailResponse;
      }
      return { ground: normalizeGround(raw) };
    }),

  getGroundEnvironment: (groundId: string, signal?: AbortSignal) =>
    request<Record<string, unknown>>(
      `/grounds/${encodeURIComponent(groundId)}/environment`,
      { signal }
    ).then((raw): GroundEnvironmentResponse => {
      const aqiObj = (raw.aqi ?? {}) as Record<string, unknown>;
      const weatherObj = (raw.weather ?? {}) as Record<string, unknown>;
      const hasWeather = weatherObj.status === 'available' || weatherObj.temperature_c != null;

      return {
        ground_id: String(raw.ground_id ?? groundId),
        aqi: typeof aqiObj.value === 'number' ? aqiObj.value : typeof raw.aqi === 'number' ? raw.aqi : null,
        aqi_category: (aqiObj.category ?? raw.aqi_category ?? null) as string | null,
        pollutants: (aqiObj.pollutants ?? raw.pollutants ?? null) as GroundEnvironmentResponse['pollutants'],
        weather: hasWeather
          ? {
              temperature_c: typeof weatherObj.temperature_c === 'number' ? weatherObj.temperature_c : null,
              humidity_pct:
                typeof weatherObj.humidity_percent === 'number'
                  ? weatherObj.humidity_percent
                  : typeof weatherObj.humidity_pct === 'number'
                    ? weatherObj.humidity_pct
                    : null,
              wind_speed_kmh:
                typeof weatherObj.wind_speed === 'number' ? weatherObj.wind_speed : null,
              condition: (weatherObj.condition as string | null) ?? null,
              precipitation_mm:
                typeof weatherObj.precipitation_mm === 'number' ? weatherObj.precipitation_mm : null,
              observed_at: (weatherObj.observed_at as string | null) ?? null,
              source: (weatherObj.source as string | null) ?? null,
            }
          : null,
        warnings: Array.isArray(raw.warnings) ? (raw.warnings as string[]) : [],
        source: (aqiObj.source as string | null) ?? null,
        observed_at: (weatherObj.observed_at as string | null) ?? null,
      };
    }),

  getGroundStations: (groundId: string, signal?: AbortSignal) =>
    request<Record<string, unknown>>(`/grounds/${encodeURIComponent(groundId)}/stations`, {
      signal,
    }).then((raw): GroundStationsResponse => {
      const list = Array.isArray(raw.stations)
        ? (raw.stations as Array<Record<string, unknown>>).map(normalizeStation)
        : [];
      return {
        ground_id: String(raw.ground_id ?? groundId),
        nearest_station: list[0] ?? null,
        nearby_stations: list.slice(1),
        station_agreement: (raw.station_agreement as GroundStationsResponse['station_agreement']) ?? null,
      };
    }),

  getNearbyStations: (
    params: {
      latitude: number;
      longitude: number;
      radius_km?: number;
      limit?: number;
    },
    signal?: AbortSignal
  ) =>
    request<{ items?: Array<Record<string, unknown>>; stations?: Array<Record<string, unknown>> }>(
      '/stations/nearby',
      { params, signal, timeoutMs: 25000 }
    ).then((data) => {
      const list = Array.isArray(data) ? data : data.items ?? data.stations ?? [];
      return list.map(normalizeStation);
    }),

  getStation: (stationId: string, signal?: AbortSignal) =>
    request<Record<string, unknown>>(`/stations/${encodeURIComponent(stationId)}`, { signal }).then(
      normalizeStation
    ),

  getStationHistory: (
    stationId: string,
    params: { from?: string; to?: string; limit?: number } = {},
    signal?: AbortSignal
  ) =>
    request<Record<string, unknown>>(`/stations/${encodeURIComponent(stationId)}/history`, {
      params,
      signal,
    }).then((raw): StationHistoryResponse => {
      const items = (raw.items ?? raw.points ?? []) as Array<Record<string, unknown>>;
      return {
        station_id: String(raw.station_id ?? stationId),
        points: items.map((pt) => ({
          ts_utc: String(pt.observed_at ?? pt.ts_utc ?? ''),
          aqi: typeof pt.aqi === 'number' ? pt.aqi : null,
          pm25: typeof pt.pm25 === 'number' ? pt.pm25 : null,
          pm10: typeof pt.pm10 === 'number' ? pt.pm10 : null,
          no2: typeof pt.no2 === 'number' ? pt.no2 : null,
          o3: typeof pt.o3 === 'number' ? pt.o3 : null,
          so2: typeof pt.so2 === 'number' ? pt.so2 : null,
          co: typeof pt.co === 'number' ? pt.co : null,
          nh3: typeof pt.nh3 === 'number' ? pt.nh3 : null,
        })),
      };
    }),

  getRecommendations: (
    params: {
      latitude: number;
      longitude: number;
      radius_km: number;
      duration_minutes: number;
      label?: string;
    },
    signal?: AbortSignal
  ) =>
    request<Record<string, unknown>>('/recommendations', {
      params,
      signal,
      timeoutMs: 30000,
    }).then((raw): RecommendationsResponse => {
      const items = Array.isArray(raw.items)
        ? (raw.items as Array<Record<string, unknown>>).map(normalizeRecommendationItem)
        : Array.isArray(raw.recommendations)
          ? (raw.recommendations as Array<Record<string, unknown>>).map(normalizeRecommendationItem)
          : [];
      const loc = raw.location as Record<string, unknown> | undefined;
      return {
        location: loc
          ? {
              label: (loc.label as string | undefined) ?? undefined,
              lat: Number(loc.latitude ?? loc.lat ?? params.latitude),
              lon: Number(loc.longitude ?? loc.lon ?? params.longitude),
            }
          : undefined,
        radius_km: params.radius_km,
        duration_minutes: Number(raw.duration_minutes ?? params.duration_minutes),
        total_grounds: items.length,
        best_candidate: items[0] ?? null,
        recommendations: items,
        warnings: Array.isArray(raw.data_warnings) ? (raw.data_warnings as string[]) : [],
        generated_at: (raw.generated_at as string | undefined) ?? undefined,
      };
    }),

  getGroundRecommendation: (
    groundId: string,
    params: { duration_minutes?: number } = {},
    signal?: AbortSignal
  ) =>
    request<Record<string, unknown>>(`/recommendations/${encodeURIComponent(groundId)}`, {
      params,
      signal,
    }).then(normalizeRecommendationItem),

  getAnalyticsHourly: (
    params: { station_id: string; from?: string; to?: string },
    signal?: AbortSignal
  ) =>
    request<Record<string, unknown>>('/analytics/aqi/hourly', { params, signal }).then(
      (raw): AnalyticsHourlyResponse => {
        const items = (raw.items ?? raw.points ?? []) as Array<Record<string, unknown>>;
        return {
          station_id: String(raw.station_id ?? params.station_id),
          range_hours: 72,
          points: items.map((pt) => ({
            hour_utc: String(pt.hour_utc ?? ''),
            avg_aqi: typeof pt.aqi === 'number' ? pt.aqi : typeof pt.avg_aqi === 'number' ? pt.avg_aqi : null,
            avg_pm25: typeof pt.pm25 === 'number' ? pt.pm25 : typeof pt.avg_pm25 === 'number' ? pt.avg_pm25 : null,
            avg_pm10: typeof pt.pm10 === 'number' ? pt.pm10 : typeof pt.avg_pm10 === 'number' ? pt.avg_pm10 : null,
            observation_count: typeof pt.observation_count === 'number' ? pt.observation_count : undefined,
          })),
        };
      }
    ),

  getAnalyticsTrends: (
    params: { station_id: string; from?: string; to?: string },
    signal?: AbortSignal
  ) =>
    request<Record<string, unknown>>('/analytics/aqi/trends', { params, signal }).then(
      (raw): AnalyticsTrendsResponse => ({
        range_hours: 72,
        series: Array.isArray(raw.series) ? (raw.series as AnalyticsTrendsResponse['series']) : [],
        note: (raw.note as string | undefined) ?? undefined,
        station_comparisons:
          typeof raw.aqi_avg === 'number' || typeof raw.aqi_max === 'number'
            ? [
                {
                  station_id: String(raw.station_id ?? params.station_id),
                  station_name: String(raw.station_id ?? params.station_id),
                  avg_aqi: typeof raw.aqi_avg === 'number' ? raw.aqi_avg : null,
                  latest_aqi: typeof raw.aqi_max === 'number' ? raw.aqi_max : null,
                  observation_count: Number(raw.observation_count ?? 0),
                },
              ]
            : [],
      })
    ),

  getAnalyticsCoverage: (
    params: { latitude?: number; longitude?: number; radius_km?: number } = {},
    signal?: AbortSignal
  ) =>
    request<Record<string, unknown>>('/analytics/coverage', {
      params,
      signal,
      timeoutMs: 35000,
    }).then(
      (raw): AnalyticsCoverageResponse => ({
        total_stations: Number(raw.total_stations ?? 0),
        active_stations:
          typeof raw.evaluated_stations === 'number'
            ? raw.evaluated_stations
            : typeof raw.active_stations === 'number'
              ? raw.active_stations
              : undefined,
        total_observations: Number(
          raw.total_observations ??
            (Number(raw.fresh_count ?? 0) +
              Number(raw.aging_count ?? 0) +
              Number(raw.stale_count ?? 0) +
              Number(raw.very_stale_count ?? 0))
        ),
        fresh_count: typeof raw.fresh_count === 'number' ? raw.fresh_count : undefined,
        aging_count: typeof raw.aging_count === 'number' ? raw.aging_count : undefined,
        stale_count: typeof raw.stale_count === 'number' ? raw.stale_count : undefined,
        very_stale_count: typeof raw.very_stale_count === 'number' ? raw.very_stale_count : undefined,
        missing_or_unknown_count:
          typeof raw.missing_or_unknown_count === 'number' ? raw.missing_or_unknown_count : undefined,
        retention_days: typeof raw.retention_days === 'number' ? raw.retention_days : undefined,
        earliest_observation_at: (raw.earliest_observation_at as string | null) ?? null,
        latest_observation_at: (raw.latest_observation_at as string | null) ?? null,
        stations: Array.isArray(raw.stations)
          ? (raw.stations as AnalyticsCoverageResponse['stations'])
          : undefined,
      })
    ),
};
