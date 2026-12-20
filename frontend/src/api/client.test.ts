import { describe, expect, it } from 'vitest';
import { buildUrl, roundCoordinate } from './client';

describe('coordinate privacy', () => {
  it('rounds coordinates to 3 decimals', () => {
    expect(roundCoordinate(22.719612345)).toBe(22.72);
    expect(roundCoordinate(75.857749)).toBe(75.858);
    expect(roundCoordinate(-0.0004)).toBe(0);
  });

  it('rounds latitude/longitude in query strings but leaves other params alone', () => {
    const url = buildUrl('/grounds', {
      latitude: 22.719612345,
      longitude: 75.857749,
      radius_km: 10.123456,
    });
    expect(url).toContain('latitude=22.72');
    expect(url).toContain('longitude=75.858');
    expect(url).toContain('radius_km=10.123456');
  });
});
