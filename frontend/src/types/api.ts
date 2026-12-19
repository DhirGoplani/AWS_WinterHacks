export type FreshnessStatus = 'fresh' | 'aging' | 'stale' | 'very_stale' | 'unknown';

export type ConfidenceLevel = 'high' | 'medium' | 'low' | 'insufficient' | 'unknown';

export type AqiCategory = 'good' | 'moderate' | 'poor' | 'severe' | 'unknown';

export type AssessmentStatus = 'suitable' | 'caution' | 'unsuitable' | 'insufficient_evidence' | 'unknown';

export type GroundAccessStatus = 'public' | 'restricted' | 'members_only' | 'unknown';

export type VerificationStatus = 'verified' | 'unverified' | 'pending' | 'unknown';

export interface HealthResponse {
  status: string;
  service?: string;
  version?: string;
  timestamp?: string;
}

export interface DependencyStatus {
  status: string;
  message?: string | null;
  latest_observation?: string | null;
}

export interface HealthDependenciesResponse {
  dynamodb: DependencyStatus;
  weather_provider: DependencyStatus;
  aqi_data: DependencyStatus;
}

export interface LocationSuggestion {
  id: string;
  name: string;
  display_name?: string;
  city?: string | null;
  state?: string | null;
  lat: number;
  lon: number;
  type?: string;
}

export interface PollutantReading {
  value: number | null;
  unit: string;
}

export interface PollutantsMap {
  pm25?: PollutantReading | number | null;
  pm10?: PollutantReading | number | null;
  no2?: PollutantReading | number | null;
  o3?: PollutantReading | number | null;
  so2?: PollutantReading | number | null;
  co?: PollutantReading | number | null;
  nh3?: PollutantReading | number | null;
}

export interface WeatherInfo {
  temperature_c?: number | null;
  humidity_pct?: number | null;
  wind_speed_kmh?: number | null;
  wind_speed_ms?: number | null;
  condition?: string | null;
  precipitation_mm?: number | null;
  observed_at?: string | null;
  source?: string | null;
}

export interface StationSummary {
  station_id: string;
  name: string;
  city?: string | null;
  state?: string | null;
  lat?: number | null;
  lon?: number | null;
  distance_km?: number | null;
  aqi?: number | null;
  aqi_category?: string | null;
  last_observed_at?: string | null;
  reading_age_minutes?: number | null;
  freshness?: string | null;
  source?: string | null;
  pollutants?: PollutantsMap | null;
}

export interface GroundSummary {
  ground_id: string;
  name: string;
  ground_type?: string | null;
  address?: string | null;
  city?: string | null;
  state?: string | null;
  lat: number;
  lon: number;
  distance_km?: number | null;
  access_status?: GroundAccessStatus | string | null;
  verification_status?: VerificationStatus | string | null;
  source?: string | null;
  aqi?: number | null;
  aqi_category?: string | null;
  nearest_station?: StationSummary | null;
  confidence_score?: number | null;
  confidence_level?: string | null;
  assessment_status?: string | null;
}

export interface RecommendationItem {
  rank: number;
  ground: GroundSummary;
  aqi?: number | null;
  aqi_category?: string | null;
  assessment_status?: AssessmentStatus | string | null;
  assessment_label?: string | null;
  confidence_score?: number | null;
  confidence_level?: ConfidenceLevel | string | null;
  nearest_station?: StationSummary | null;
  weather?: WeatherInfo | null;
  reasons?: string[];
  warnings?: string[];
  missing_information?: string[];
  data_source?: string | null;
  observed_at?: string | null;
}

export interface RecommendationsResponse {
  location?: {
    label?: string;
    lat: number;
    lon: number;
  };
  radius_km: number;
  duration_minutes: number;
  total_grounds: number;
  best_candidate?: RecommendationItem | null;
  station_coverage?: {
    stations_found: number;
    fresh_stations?: number;
    nearest_station_km?: number | null;
  } | null;
  recommendations: RecommendationItem[];
  stations?: StationSummary[];
  warnings?: string[];
  generated_at?: string;
}

export interface GroundDetailResponse {
  ground: GroundSummary;
  environment?: GroundEnvironmentResponse | null;
  stations?: GroundStationsResponse | null;
  recommendation?: RecommendationItem | null;
}

export interface GroundEnvironmentResponse {
  ground_id: string;
  aqi?: number | null;
  aqi_category?: string | null;
  pollutants?: PollutantsMap | null;
  weather?: WeatherInfo | null;
  assessment_status?: string | null;
  assessment_label?: string | null;
  confidence_score?: number | null;
  confidence_level?: string | null;
  reasons?: string[];
  warnings?: string[];
  missing_information?: string[];
  source?: string | null;
  observed_at?: string | null;
}

export interface GroundStationsResponse {
  ground_id: string;
  nearest_station?: StationSummary | null;
  nearby_stations: StationSummary[];
  station_agreement?: {
    status?: string;
    summary?: string;
    spread_aqi?: number | null;
  } | null;
}

export interface StationHistoryPoint {
  ts_utc: string;
  aqi?: number | null;
  aqi_category?: string | null;
  pm25?: number | null;
  pm10?: number | null;
  no2?: number | null;
  o3?: number | null;
  so2?: number | null;
  co?: number | null;
  nh3?: number | null;
}

export interface StationHistoryResponse {
  station_id: string;
  station_name?: string;
  source?: string | null;
  range_hours?: number;
  points: StationHistoryPoint[];
}

export interface HourlyAqiPoint {
  hour_utc: string;
  station_id?: string;
  station_name?: string;
  avg_aqi?: number | null;
  min_aqi?: number | null;
  max_aqi?: number | null;
  avg_pm25?: number | null;
  avg_pm10?: number | null;
  avg_no2?: number | null;
  observation_count?: number;
}

export interface AnalyticsHourlyResponse {
  station_id?: string | null;
  city?: string | null;
  range_hours: number;
  points: HourlyAqiPoint[];
  note?: string;
}

export interface AnalyticsTrendsResponse {
  range_hours: number;
  city?: string | null;
  series: Array<{
    ts_utc: string;
    aqi?: number | null;
    pm25?: number | null;
    pm10?: number | null;
    no2?: number | null;
    o3?: number | null;
    station_id?: string;
    station_name?: string;
  }>;
  station_comparisons?: Array<{
    station_id: string;
    station_name: string;
    city?: string | null;
    avg_aqi?: number | null;
    latest_aqi?: number | null;
    observation_count: number;
  }>;
  note?: string;
}

export interface AnalyticsCoverageResponse {
  total_stations: number;
  active_stations?: number;
  total_observations: number;
  fresh_count?: number;
  aging_count?: number;
  stale_count?: number;
  very_stale_count?: number;
  missing_or_unknown_count?: number;
  retention_days?: number;
  range_hours?: number;
  earliest_observation_at?: string | null;
  latest_observation_at?: string | null;
  stations?: Array<{
    station_id: string;
    station_name: string;
    city?: string | null;
    state?: string | null;
    observation_count: number;
    completeness_pct?: number | null;
    first_ts?: string | null;
    last_ts?: string | null;
  }>;
}
