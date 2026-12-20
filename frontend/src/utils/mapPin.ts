export interface Coordinates {
  lat: number;
  lon: number;
}

export interface PinnedLocation extends Coordinates {
  label: string;
}

/**
 * Clamp latitude to [-90, 90] and wrap longitude into [-180, 180].
 * Guards against Leaflet returning unwrapped longitudes (e.g. > 180) when panning across datelines.
 */
export function normalizeMapCoords(lat: number, lon: number): Coordinates {
  const clampedLat = Math.max(-90, Math.min(90, lat));
  let wrappedLon = ((((lon + 180) % 360) + 360) % 360) - 180;
  if (wrappedLon === -180 && lon > 0) {
    wrappedLon = 180;
  }
  const normalizedLat = Number(clampedLat.toFixed(5));
  const normalizedLon = Number(wrappedLon.toFixed(5));
  return {
    lat: Object.is(normalizedLat, -0) ? 0 : normalizedLat,
    lon: Object.is(normalizedLon, -0) ? 0 : normalizedLon,
  };
}

export function formatPinnedLocationLabel(lat: number, lon: number): string {
  const normalized = normalizeMapCoords(lat, lon);
  return `Pinned Location (${normalized.lat.toFixed(4)}, ${normalized.lon.toFixed(4)})`;
}

export function buildPinnedLocation(lat: number, lon: number): PinnedLocation {
  const normalized = normalizeMapCoords(lat, lon);
  return {
    ...normalized,
    label: formatPinnedLocationLabel(normalized.lat, normalized.lon),
  };
}
