import { describe, expect, it } from 'vitest';
import {
  buildPinnedLocation,
  formatPinnedLocationLabel,
  normalizeMapCoords,
} from './mapPin';

describe('mapPin utilities', () => {
  it('normalizes valid coordinates to 5 decimals', () => {
    expect(normalizeMapCoords(22.7196123, 75.8577498)).toEqual({
      lat: 22.71961,
      lon: 75.85775,
    });
  });

  it('clamps out-of-range latitudes and wraps Leaflet longitudes', () => {
    expect(normalizeMapCoords(95.5, 435.8577)).toEqual({
      lat: 90,
      lon: 75.8577,
    });
    expect(normalizeMapCoords(-92.1, -280.25)).toEqual({
      lat: -90,
      lon: 79.75,
    });
  });

  it('builds a readable pinned location object', () => {
    const pinned = buildPinnedLocation(18.52043, 73.85674);
    expect(pinned).toEqual({
      lat: 18.52043,
      lon: 73.85674,
      label: formatPinnedLocationLabel(18.52043, 73.85674),
    });
    expect(pinned.label).toBe('Pinned Location (18.5204, 73.8567)');
  });
});
