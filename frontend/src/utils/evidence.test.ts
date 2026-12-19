import { describe, expect, it } from 'vitest';
import {
  classifyAqi,
  classifyConfidence,
  classifyFreshness,
  extractPollutant,
  formatDistanceKm,
  formatNumberOrUnavailable,
} from './evidence';

describe('evidence classification & formatting', () => {
  it('classifies freshness according to exact minute thresholds', () => {
    expect(classifyFreshness(null, 0)).toBe('fresh');
    expect(classifyFreshness(null, 30)).toBe('fresh');
    expect(classifyFreshness(null, 31)).toBe('aging');
    expect(classifyFreshness(null, 60)).toBe('aging');
    expect(classifyFreshness(null, 61)).toBe('stale');
    expect(classifyFreshness(null, 180)).toBe('stale');
    expect(classifyFreshness(null, 181)).toBe('very_stale');
    expect(classifyFreshness(null, null)).toBe('unknown');
    expect(classifyFreshness('not-a-date', null)).toBe('unknown');
  });

  it('classifies confidence levels according to exact score thresholds', () => {
    expect(classifyConfidence(100)).toBe('high');
    expect(classifyConfidence(80)).toBe('high');
    expect(classifyConfidence(79)).toBe('medium');
    expect(classifyConfidence(55)).toBe('medium');
    expect(classifyConfidence(54)).toBe('low');
    expect(classifyConfidence(30)).toBe('low');
    expect(classifyConfidence(29)).toBe('insufficient');
    expect(classifyConfidence(0)).toBe('insufficient');
    expect(classifyConfidence(null)).toBe('unknown');
  });

  it('never replaces missing values with zero', () => {
    expect(formatNumberOrUnavailable(null)).toBe('Unavailable');
    expect(formatNumberOrUnavailable(undefined)).toBe('Unavailable');
    expect(formatNumberOrUnavailable(Number.NaN)).toBe('Unavailable');
    expect(formatNumberOrUnavailable(0, 1, ' °C')).toBe('0.0 °C');
    expect(formatDistanceKm(null)).toBe('Unavailable');
    expect(extractPollutant(null, 'µg/m³')).toBeNull();
  });

  it('classifies AQI categories consistently', () => {
    expect(classifyAqi(42)).toBe('good');
    expect(classifyAqi(88)).toBe('moderate');
    expect(classifyAqi(150)).toBe('poor');
    expect(classifyAqi(280)).toBe('severe');
    expect(classifyAqi(null)).toBe('unknown');
  });
});
