import L from 'leaflet';
import {
  AlertTriangle,
  Crosshair,
  Loader2,
  LocateFixed,
  MapPin,
  Maximize2,
  Minimize2,
  Minus,
  Plus,
  RotateCcw,
  Scan,
} from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useTheme, type Theme } from '../context/ThemeContext';
import type { GroundSummary, StationSummary } from '../types/api';
import {
  classifyConfidence,
  classifyFreshness,
  formatAccessStatus,
  formatConfidenceLabel,
  formatDistanceKm,
  formatFreshnessLabel,
  formatTimestamp,
  formatVerificationStatus,
} from '../utils/evidence';
import { buildPinnedLocation } from '../utils/mapPin';

export interface MapGroundItem {
  ground: GroundSummary;
  aqi?: number | null;
  aqiCategory?: string | null;
  confidenceScore?: number | null;
  confidenceLevel?: string | null;
  rank?: number;
}

const DEFAULT_CENTER: [number, number] = [20.5937, 78.9629];
const DEFAULT_OSM_TILE_URL = 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png';
const LIGHT_TILE_URL =
  import.meta.env.VITE_MAP_TILE_URL || DEFAULT_OSM_TILE_URL;
const DARK_TILE_URL =
  import.meta.env.VITE_MAP_TILE_DARK_URL ||
  import.meta.env.VITE_MAP_TILE_URL ||
  DEFAULT_OSM_TILE_URL;
const TILE_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

function escapeHtml(str: string): string {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function prefersReducedMotion(): boolean {
  return (
    typeof window !== 'undefined' &&
    window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  );
}

function createGroundIcon(isSelected: boolean, theme: Theme): L.DivIcon {
  const size = isSelected ? 34 : 26;
  const bg =
    theme === 'dark'
      ? isSelected
        ? '#36563C'
        : '#294832'
      : isSelected
        ? '#294632'
        : '#172B20';
  const border = theme === 'dark' ? '#102219' : '#F2F0E6';
  const color = '#F3F0E5';
  const ring = isSelected
    ? 'box-shadow:0 0 0 4px rgba(135,151,124,0.34),0 3px 10px rgba(0,0,0,0.35);'
    : 'box-shadow:0 2px 6px rgba(0,0,0,0.28);';

  return L.divIcon({
    className: '',
    html: `<div class="cp-ground-marker" style="width:${size}px;height:${size}px;border-radius:9999px;background:${bg};border:2.5px solid ${border};${ring}display:flex;align-items:center;justify-content:center;color:${color};">
      <svg viewBox="0 0 24 24" width="${isSelected ? 16 : 13}" height="${isSelected ? 16 : 13}" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">
        <path d="M12 21s-6-5.3-6-10a6 6 0 1 1 12 0c0 4.7-6 10-6 10z"/>
        <circle cx="12" cy="11" r="2.1" fill="currentColor" stroke="none"/>
      </svg>
    </div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    popupAnchor: [0, -(size / 2) - 2],
  });
}

function createStationIcon(isSelected: boolean, theme: Theme): L.DivIcon {
  const size = isSelected ? 24 : 20;
  const bg = theme === 'dark' ? '#BD8968' : '#A96543';
  const border = theme === 'dark' ? '#102219' : '#F3F1E6';
  const ring = isSelected
    ? 'box-shadow:0 0 0 4px rgba(197,138,101,0.32),0 3px 8px rgba(0,0,0,0.32);'
    : 'box-shadow:0 2px 5px rgba(0,0,0,0.25);';

  return L.divIcon({
    className: '',
    html: `<div class="cp-station-marker" style="width:${size}px;height:${size}px;transform:rotate(45deg);border-radius:4px;background:${bg};border:2px solid ${border};${ring}display:flex;align-items:center;justify-content:center;">
      <div style="width:5px;height:5px;border-radius:9999px;background:#F1F0E4;"></div>
    </div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    popupAnchor: [0, -(size / 2) - 4],
  });
}

function createClusterIcon(count: number): L.DivIcon {
  return L.divIcon({
    className: '',
    html: `<div style="width:32px;height:32px;border-radius:9999px;background:#243F32;border:2.5px solid #F2F0E8;box-shadow:0 2px 8px rgba(36,63,50,0.32);display:flex;align-items:center;justify-content:center;color:#F2F0E8;font-size:12px;font-weight:600;">${count}</div>`,
    iconSize: [32, 32],
    iconAnchor: [16, 16],
  });
}

function createOriginPinIcon(interactive: boolean, theme: Theme): L.DivIcon {
  if (!interactive) {
    return L.divIcon({
      className: '',
      html: `<div style="width:14px;height:14px;border-radius:9999px;background:#292C27;border:2.5px solid #FFFFFF;box-shadow:0 2px 6px rgba(36,63,50,0.35);"></div>`,
      iconSize: [14, 14],
      iconAnchor: [7, 7],
    });
  }

  const fill = theme === 'dark' ? '#BD8968' : '#A96543';
  const ring = theme === 'dark' ? '#102219' : '#FFFFFF';
  const pulseColor = theme === 'dark' ? 'rgba(189,137,104,0.45)' : 'rgba(169,101,67,0.38)';

  return L.divIcon({
    className: 'cp-origin-pin-draggable',
    html: `<div style="position:relative;width:34px;height:40px;display:flex;align-items:center;justify-content:center;">
      <span class="cp-origin-pulse" style="position:absolute;bottom:2px;width:22px;height:22px;border-radius:9999px;background:${pulseColor};"></span>
      <svg viewBox="0 0 28 36" width="28" height="36" style="position:relative;filter:drop-shadow(0 3px 6px rgba(0,0,0,0.32));" aria-hidden="true">
        <path d="M14 2C7.37 2 2 7.37 2 14c0 8.5 12 20 12 20s12-11.5 12-20c0-6.63-5.37-12-12-12z" fill="${fill}" stroke="${ring}" stroke-width="2.2"/>
        <circle cx="14" cy="14" r="4.5" fill="${ring}"/>
      </svg>
    </div>`,
    iconSize: [34, 40],
    iconAnchor: [17, 36],
    popupAnchor: [0, -34],
  });
}

export function LeafletMap({
  grounds,
  stations = [],
  center,
  radiusKm,
  selectedGroundId,
  selectedStationId,
  onSelectGround,
  onSelectStation,
  onOpenGroundDetails,
  onLocateUser,
  onPickLocation,
  isUpdating = false,
  heightClass = 'h-[400px]',
  showLegend = true,
}: {
  grounds: MapGroundItem[];
  stations?: StationSummary[];
  center?: { lat: number; lon: number; label?: string } | null;
  radiusKm?: number | null;
  selectedGroundId?: string | null;
  selectedStationId?: string | null;
  onSelectGround?: (groundId: string) => void;
  onSelectStation?: (stationId: string) => void;
  onOpenGroundDetails?: (groundId: string) => void;
  onLocateUser?: (coords: { lat: number; lon: number; label: string }) => void;
  onPickLocation?: (coords: { lat: number; lon: number; label: string }) => void;
  isUpdating?: boolean;
  heightClass?: string;
  showLegend?: boolean;
}) {
  const { theme } = useTheme();
  const wrapperRef = useRef<HTMLDivElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const toolbarRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileLayerRef = useRef<L.TileLayer | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);
  const groundMarkersRef = useRef<Map<string, { marker: L.Marker; item: MapGroundItem }>>(new Map());
  const stationMarkersRef = useRef<Map<string, { marker: L.Marker; station: StationSummary }>>(new Map());
  const boundsRef = useRef<L.LatLngBounds | null>(null);
  const onPickLocationRef = useRef(onPickLocation);
  const pinModeRef = useRef(Boolean(onPickLocation));
  const lastPinnedCoordRef = useRef<{ lat: number; lon: number } | null>(null);

  const [tilesLoading, setTilesLoading] = useState(true);
  const [tileError, setTileError] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [geoNotice, setGeoNotice] = useState<string | null>(null);
  const [pinMode, setPinMode] = useState(Boolean(onPickLocation));
  const [pinAnnouncement, setPinAnnouncement] = useState('');

  useEffect(() => {
    onPickLocationRef.current = onPickLocation;
  }, [onPickLocation]);

  useEffect(() => {
    if (!onPickLocation) {
      setPinMode(false);
      pinModeRef.current = false;
    }
  }, [onPickLocation]);

  useEffect(() => {
    pinModeRef.current = Boolean(onPickLocation) && pinMode;
  }, [onPickLocation, pinMode]);

  // Roving tabindex fallback for toolbar when native focusgroup is unavailable
  useEffect(() => {
    const bar = toolbarRef.current;
    if (!bar || 'focusGroup' in HTMLElement.prototype) return;

    const getItems = () =>
      Array.from(bar.querySelectorAll<HTMLButtonElement>('button:not([disabled])'));

    const items = getItems();
    items.forEach((btn, idx) => {
      btn.tabIndex = idx === 0 ? 0 : -1;
    });

    const onFocusIn = (e: FocusEvent) => {
      const target = e.target as HTMLElement | null;
      if (!target || target.tagName !== 'BUTTON') return;
      for (const btn of getItems()) {
        btn.tabIndex = btn === target ? 0 : -1;
      }
    };

    const onKeyDown = (e: KeyboardEvent) => {
      const currentItems = getItems();
      if (currentItems.length === 0) return;
      const activeIdx = currentItems.indexOf(document.activeElement as HTMLButtonElement);
      if (activeIdx === -1) return;

      let nextIdx: number | null = null;
      if (e.key === 'ArrowDown') nextIdx = (activeIdx + 1) % currentItems.length;
      else if (e.key === 'ArrowUp') nextIdx = (activeIdx - 1 + currentItems.length) % currentItems.length;
      else if (e.key === 'Home') nextIdx = 0;
      else if (e.key === 'End') nextIdx = currentItems.length - 1;

      if (nextIdx !== null) {
        e.preventDefault();
        currentItems[nextIdx]?.focus();
      }
    };

    bar.addEventListener('focusin', onFocusIn);
    bar.addEventListener('keydown', onKeyDown);
    return () => {
      bar.removeEventListener('focusin', onFocusIn);
      bar.removeEventListener('keydown', onKeyDown);
    };
  }, [Boolean(onPickLocation)]);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: center ? [center.lat, center.lon] : DEFAULT_CENTER,
      zoom: center ? 11 : 5,
      zoomControl: false,
      zoomAnimation: !prefersReducedMotion(),
      fadeAnimation: !prefersReducedMotion(),
    });

    const tileLayer = L.tileLayer(theme === 'dark' ? DARK_TILE_URL : LIGHT_TILE_URL, {
      attribution: TILE_ATTRIBUTION,
      maxZoom: 18,
    });
    tileLayerRef.current = tileLayer;

    let errorCount = 0;
    tileLayer.on('loading', () => {
      setTilesLoading(true);
    });
    tileLayer.on('load', () => {
      setTilesLoading(false);
      setTileError(false);
    });
    tileLayer.on('tileerror', () => {
      errorCount += 1;
      if (errorCount >= 4) {
        setTileError(true);
        setTilesLoading(false);
      }
    });

    tileLayer.addTo(map);

    const group = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerGroupRef.current = group;

    map.on('click', (e: L.LeafletMouseEvent) => {
      if (!pinModeRef.current || !onPickLocationRef.current) return;
      const targetEl = e.originalEvent?.target as HTMLElement | null;
      if (targetEl?.closest('.leaflet-popup, .leaflet-marker-icon')) return;

      const pinned = buildPinnedLocation(e.latlng.lat, e.latlng.lng);
      lastPinnedCoordRef.current = { lat: pinned.lat, lon: pinned.lon };
      setGeoNotice(null);
      setPinAnnouncement(`Marked location at ${pinned.lat.toFixed(4)}, ${pinned.lon.toFixed(4)}.`);
      onPickLocationRef.current(pinned);
    });

    const ro = new ResizeObserver(() => {
      map.invalidateSize({ animate: false });
    });
    ro.observe(containerRef.current);

    return () => {
      ro.disconnect();
      map.remove();
      mapRef.current = null;
      tileLayerRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  // Switch tile URL smoothly when theme changes
  useEffect(() => {
    if (!tileLayerRef.current) return;
    tileLayerRef.current.setUrl(theme === 'dark' ? DARK_TILE_URL : LIGHT_TILE_URL);
  }, [theme]);

  // Re-invalidate map size when fullscreen toggles
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const t = setTimeout(() => map.invalidateSize({ animate: false }), 60);
    return () => clearTimeout(t);
  }, [isFullscreen]);

  // Render markers when data or center changes (not on simple selection changes)
  useEffect(() => {
    const map = mapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group) return;

    group.clearLayers();
    groundMarkersRef.current.clear();
    stationMarkersRef.current.clear();

    const boundsPoints: [number, number][] = [];

    if (center && Number.isFinite(center.lat) && Number.isFinite(center.lon)) {
      boundsPoints.push([center.lat, center.lon]);

      if (typeof radiusKm === 'number' && Number.isFinite(radiusKm) && radiusKm > 0) {
        L.circle([center.lat, center.lon], {
          radius: radiusKm * 1000,
          color: theme === 'dark' ? '#BD8968' : '#A96543',
          weight: 1.5,
          opacity: 0.65,
          dashArray: '6 5',
          fillColor: theme === 'dark' ? '#36563C' : '#87977C',
          fillOpacity: 0.08,
          interactive: false,
        }).addTo(group);
      }

      const canDragOrigin = Boolean(onPickLocationRef.current);
      const marker = L.marker([center.lat, center.lon], {
        icon: createOriginPinIcon(canDragOrigin, theme),
        draggable: canDragOrigin,
        autoPan: canDragOrigin,
        zIndexOffset: 900,
      });

      marker.bindPopup(
        `<div style="font-weight:600;color:var(--text-heading);">Search Origin</div>
        <div style="font-size:12px;color:var(--text-secondary);margin-top:2px;">${escapeHtml(
          center.label || `${center.lat.toFixed(4)}, ${center.lon.toFixed(4)}`
        )}</div>${
          canDragOrigin
            ? '<div style="font-size:11px;color:var(--accent-terracotta);margin-top:4px;font-weight:500;">Drag this pin or click the map to relocate</div>'
            : ''
        }`
      );

      if (canDragOrigin) {
        marker.on('dragend', () => {
          const pos = marker.getLatLng();
          const pinned = buildPinnedLocation(pos.lat, pos.lng);
          lastPinnedCoordRef.current = { lat: pinned.lat, lon: pinned.lon };
          setGeoNotice(null);
          setPinAnnouncement(`Moved search pin to ${pinned.lat.toFixed(4)}, ${pinned.lon.toFixed(4)}.`);
          onPickLocationRef.current?.(pinned);
        });
      }

      marker.addTo(group);
    }

    // Monitoring station markers (muted terracotta diamonds)
    for (const st of stations) {
      if (typeof st.lat !== 'number' || typeof st.lon !== 'number') continue;
      if (!Number.isFinite(st.lat) || !Number.isFinite(st.lon)) continue;
      boundsPoints.push([st.lat, st.lon]);

      const marker = L.marker([st.lat, st.lon], {
        icon: createStationIcon(st.station_id === selectedStationId, theme),
      });

      const aqiText =
        typeof st.aqi === 'number' && Number.isFinite(st.aqi)
          ? `AQI ${Math.round(st.aqi)}${st.aqi_category ? ` · ${st.aqi_category}` : ''}`
          : 'AQI Unavailable';
      const freshness = formatFreshnessLabel(
        classifyFreshness(st.last_observed_at, st.reading_age_minutes, st.freshness)
      );

      marker.bindPopup(
        `<div style="min-width:190px;">
          <div style="font-size:10px;font-weight:600;color:var(--accent-terracotta);text-transform:uppercase;letter-spacing:0.06em;">AQI Monitoring Station</div>
          <div style="font-weight:600;color:var(--text-main);margin-top:2px;">${escapeHtml(st.name)}</div>
          <div style="font-size:12px;color:var(--text-heading);font-weight:600;margin-top:4px;">${escapeHtml(aqiText)}</div>
          <div style="font-size:11px;color:var(--text-secondary);margin-top:3px;">
            ${st.distance_km != null ? `Distance: ${escapeHtml(formatDistanceKm(st.distance_km))}<br/>` : ''}
            Observed: ${escapeHtml(formatTimestamp(st.last_observed_at))}<br/>
            Freshness: ${escapeHtml(freshness)}
          </div>
        </div>`
      );

      marker.on('click', () => {
        onSelectStation?.(st.station_id);
      });

      marker.addTo(group);
      stationMarkersRef.current.set(st.station_id, { marker, station: st });
    }

    // Valid ground items
    const validGrounds = grounds.filter(
      (item) =>
        Number.isFinite(item.ground.lat) &&
        Number.isFinite(item.ground.lon) &&
        (item.ground.lat !== 0 || item.ground.lon !== 0)
    );

    // Lightweight grid clustering ONLY when many grounds are visible (> 35)
    const shouldCluster = validGrounds.length > 35;
    const clusters = new Map<string, MapGroundItem[]>();

    if (shouldCluster) {
      for (const item of validGrounds) {
        const key = `${item.ground.lat.toFixed(1)},${item.ground.lon.toFixed(1)}`;
        const bucket = clusters.get(key) ?? [];
        bucket.push(item);
        clusters.set(key, bucket);
      }
    }

    const renderSingleGround = (item: MapGroundItem) => {
      const g = item.ground;
      boundsPoints.push([g.lat, g.lon]);
      const isSelected = g.ground_id === selectedGroundId;

      const marker = L.marker([g.lat, g.lon], {
        icon: createGroundIcon(isSelected, theme),
        zIndexOffset: isSelected ? 500 : 100,
      });

      const aqi = item.aqi ?? g.aqi;
      const cat = item.aqiCategory ?? g.aqi_category;
      const aqiLabel =
        typeof aqi === 'number' && Number.isFinite(aqi)
          ? `AQI ${Math.round(aqi)}${cat ? ` · ${cat}` : ''}`
          : 'AQI Unavailable';

      const confLevel = formatConfidenceLabel(
        classifyConfidence(
          item.confidenceScore ?? g.confidence_score,
          item.confidenceLevel ?? g.confidence_level
        )
      );

      const popupEl = document.createElement('div');
      popupEl.style.minWidth = '200px';
      popupEl.innerHTML = `
        <div style="font-size:10px;font-weight:600;color:var(--accent-sage);text-transform:uppercase;letter-spacing:0.06em;">
          ${item.rank ? `Rank #${item.rank} · ` : ''}${escapeHtml((g.ground_type || 'Cricket Ground').replace(/_/g, ' '))}
        </div>
        <div style="font-weight:600;color:var(--text-main);margin-top:2px;">${escapeHtml(g.name)}</div>
        <div style="font-size:12px;color:var(--text-heading);font-weight:600;margin-top:4px;">${escapeHtml(aqiLabel)}</div>
        <div style="font-size:11px;color:var(--text-secondary);margin-top:3px;line-height:1.45;">
          ${g.distance_km != null ? `Distance: ${escapeHtml(formatDistanceKm(g.distance_km))}<br/>` : ''}
          ${escapeHtml(formatAccessStatus(g.access_status))} · ${escapeHtml(formatVerificationStatus(g.verification_status))}<br/>
          Confidence: ${escapeHtml(confLevel)}
        </div>
      `;

      if (onOpenGroundDetails) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.textContent = 'View Details →';
        btn.style.cssText =
          'margin-top:8px;font-size:12px;font-weight:600;color:var(--text-main);background:var(--bg-secondary);border:1px solid var(--border-subtle);border-radius:6px;padding:4px 10px;cursor:pointer;';
        btn.onclick = () => onOpenGroundDetails(g.ground_id);
        popupEl.appendChild(btn);
      }

      marker.bindPopup(popupEl);
      marker.on('click', () => {
        onSelectGround?.(g.ground_id);
      });
      marker.addTo(group);
      groundMarkersRef.current.set(g.ground_id, { marker, item });
    };

    if (shouldCluster) {
      for (const bucket of clusters.values()) {
        if (bucket.length === 1) {
          renderSingleGround(bucket[0]);
        } else {
          const avgLat = bucket.reduce((s, i) => s + i.ground.lat, 0) / bucket.length;
          const avgLon = bucket.reduce((s, i) => s + i.ground.lon, 0) / bucket.length;
          boundsPoints.push([avgLat, avgLon]);
          const clusterMarker = L.marker([avgLat, avgLon], {
            icon: createClusterIcon(bucket.length),
          });
          clusterMarker.on('click', () => {
            const clusterBounds = L.latLngBounds(
              bucket.map((i) => [i.ground.lat, i.ground.lon] as [number, number])
            );
            map.fitBounds(clusterBounds, { padding: [40, 40], maxZoom: 15 });
          });
          clusterMarker.addTo(group);
        }
      }
    } else {
      for (const item of validGrounds) {
        renderSingleGround(item);
      }
    }

    const isPinOriginMatch =
      Boolean(center && lastPinnedCoordRef.current) &&
      Math.abs((center?.lat ?? 0) - (lastPinnedCoordRef.current?.lat ?? 0)) < 0.0002 &&
      Math.abs((center?.lon ?? 0) - (lastPinnedCoordRef.current?.lon ?? 0)) < 0.0002;

    if (center && !isPinOriginMatch) {
      lastPinnedCoordRef.current = null;
    }

    if (boundsPoints.length === 1) {
      boundsRef.current = L.latLngBounds([boundsPoints[0], boundsPoints[0]]);
      if (!isPinOriginMatch) {
        map.setView(boundsPoints[0], Math.max(map.getZoom(), 12), { animate: !prefersReducedMotion() });
      }
    } else if (boundsPoints.length > 1) {
      const b = L.latLngBounds(boundsPoints);
      boundsRef.current = b;
      if (!isPinOriginMatch) {
        map.fitBounds(b, { padding: [40, 40], maxZoom: 14, animate: !prefersReducedMotion() });
      }
    }
  }, [grounds, stations, center, radiusKm, theme]);

  // Update selected ground marker icon, smooth pan, and popup without rebuilding all markers
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    for (const [id, entry] of groundMarkersRef.current.entries()) {
      const isSelected = id === selectedGroundId;
      entry.marker.setIcon(createGroundIcon(isSelected, theme));
      entry.marker.setZIndexOffset(isSelected ? 500 : 100);
      if (isSelected) {
        map.panTo(entry.marker.getLatLng(), {
          animate: !prefersReducedMotion(),
          duration: 0.45,
        });
        entry.marker.openPopup();
      }
    }
  }, [selectedGroundId, theme]);

  // Update selected station marker icon & popup
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    for (const [id, entry] of stationMarkersRef.current.entries()) {
      const isSelected = id === selectedStationId;
      entry.marker.setIcon(createStationIcon(isSelected, theme));
      if (isSelected) {
        map.panTo(entry.marker.getLatLng(), {
          animate: !prefersReducedMotion(),
          duration: 0.45,
        });
        entry.marker.openPopup();
      }
    }
  }, [selectedStationId]);

  const handleFitBounds = () => {
    const map = mapRef.current;
    if (!map || !boundsRef.current) return;
    map.fitBounds(boundsRef.current, { padding: [40, 40], maxZoom: 14 });
  };

  const handleResetView = () => {
    const map = mapRef.current;
    if (!map) return;
    if (center && Number.isFinite(center.lat) && Number.isFinite(center.lon)) {
      map.setView([center.lat, center.lon], 12, { animate: !prefersReducedMotion() });
    } else if (boundsRef.current) {
      handleFitBounds();
    } else {
      map.setView(DEFAULT_CENTER, 5, { animate: !prefersReducedMotion() });
    }
  };

  const handleCurrentLocation = () => {
    setGeoNotice(null);
    if (!('geolocation' in navigator)) {
      setGeoNotice('Geolocation is unavailable in this browser.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = Number(pos.coords.latitude.toFixed(5));
        const lon = Number(pos.coords.longitude.toFixed(5));
        lastPinnedCoordRef.current = null;
        mapRef.current?.setView([lat, lon], 13, { animate: !prefersReducedMotion() });
        setPinAnnouncement(`Centered on your current location (${lat.toFixed(4)}, ${lon.toFixed(4)}).`);
        onLocateUser?.({ lat, lon, label: 'Current Location' });
      },
      (err) => {
        if (err.code === err.PERMISSION_DENIED) {
          setGeoNotice('Location permission denied. Click anywhere on the map or search a city.');
        } else {
          setGeoNotice('Unable to determine your current location. Click the map to drop a pin.');
        }
      },
      { enableHighAccuracy: false, timeout: 10000 }
    );
  };

  const handlePinMapCenter = () => {
    const map = mapRef.current;
    if (!map || !onPickLocation) return;
    const mapCenter = map.getCenter();
    const pinned = buildPinnedLocation(mapCenter.lat, mapCenter.lng);
    lastPinnedCoordRef.current = { lat: pinned.lat, lon: pinned.lon };
    setGeoNotice(null);
    setPinAnnouncement(`Marked map center at ${pinned.lat.toFixed(4)}, ${pinned.lon.toFixed(4)}.`);
    onPickLocation(pinned);
  };

  const interactivePinEnabled = Boolean(onPickLocation);

  return (
    <div
      ref={wrapperRef}
      className={`cp-card overflow-hidden ${
        isFullscreen ? 'fixed inset-4 z-50 flex flex-col shadow-2xl' : 'relative'
      }`}
    >
      <div
        className={`relative w-full ${isFullscreen ? 'flex-1' : heightClass} ${
          interactivePinEnabled && pinMode ? 'cp-map-pin-mode' : ''
        }`}
      >
        <div ref={containerRef} className="h-full w-full" />

        {/* Compact Editorial Map Controls */}
        <div
          ref={toolbarRef}
          role="toolbar"
          aria-orientation="vertical"
          aria-label="Map controls"
          {...({ focusgroup: 'toolbar wrap block' } as Record<string, string>)}
          className="cp-map-toolbar absolute right-3 top-3 z-[400] flex flex-col gap-1.5"
        >
          <div
            role="group"
            aria-label="Zoom controls"
            className="flex flex-col overflow-hidden rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)]/95 shadow-sm"
          >
            <button
              type="button"
              onClick={() => mapRef.current?.zoomIn()}
              title="Zoom in"
              aria-label="Zoom in"
              className="flex h-8 w-8 items-center justify-center border-b border-[var(--border-subtle)] text-[var(--text-main)] cursor-pointer"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={() => mapRef.current?.zoomOut()}
              title="Zoom out"
              aria-label="Zoom out"
              className="flex h-8 w-8 items-center justify-center text-[var(--text-main)] cursor-pointer"
            >
              <Minus className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          <span role="separator" aria-orientation="horizontal" className="mx-1 border-t border-[var(--border-subtle)]" />

          <div
            role="group"
            aria-label="Location and view controls"
            className="flex flex-col overflow-hidden rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)]/95 shadow-sm"
          >
            {interactivePinEnabled && (
              <>
                <button
                  type="button"
                  aria-pressed={pinMode}
                  onClick={() => setPinMode((prev) => !prev)}
                  title={pinMode ? 'Click-to-pin enabled (click to pause)' : 'Enable click-to-pin on map'}
                  aria-label="Click map to pin location"
                  className="flex h-8 w-8 items-center justify-center border-b border-[var(--border-subtle)] text-[var(--text-main)] cursor-pointer"
                >
                  <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  onClick={handlePinMapCenter}
                  title="Mark current map center"
                  aria-label="Mark current map center"
                  className="flex h-8 w-8 items-center justify-center border-b border-[var(--border-subtle)] text-[var(--accent-terracotta)] cursor-pointer"
                >
                  <Crosshair className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </>
            )}
            <button
              type="button"
              onClick={handleFitBounds}
              title="Fit all visible markers"
              aria-label="Fit all visible markers"
              className="flex h-8 w-8 items-center justify-center border-b border-[var(--border-subtle)] text-[var(--text-main)] cursor-pointer"
            >
              <Scan className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={handleResetView}
              title="Reset map view"
              aria-label="Reset map view"
              className="flex h-8 w-8 items-center justify-center border-b border-[var(--border-subtle)] text-[var(--text-main)] cursor-pointer"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={handleCurrentLocation}
              title="Center on my location"
              aria-label="Center on my location"
              className="flex h-8 w-8 items-center justify-center border-b border-[var(--border-subtle)] text-[var(--accent-terracotta)] cursor-pointer"
            >
              <LocateFixed className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={() => setIsFullscreen((v) => !v)}
              title={isFullscreen ? 'Exit fullscreen' : 'Fullscreen map'}
              aria-label={isFullscreen ? 'Exit fullscreen' : 'Fullscreen map'}
              className="flex h-8 w-8 items-center justify-center text-[var(--text-main)] cursor-pointer"
            >
              {isFullscreen ? (
                <Minimize2 className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <Maximize2 className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </button>
          </div>
        </div>

        {/* Top-left Map Guidance / Loading Pill */}
        {tilesLoading && !tileError ? (
          <div className="pointer-events-none absolute left-3 top-3 z-[400] rounded-md border border-[var(--border-subtle)] bg-[var(--bg-card)]/90 px-2.5 py-1 text-[11px] text-[var(--text-secondary)]">
            Loading map…
          </div>
        ) : interactivePinEnabled ? (
          <div className="pointer-events-none absolute left-3 top-3 z-[400] inline-flex items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-card)]/92 px-3 py-1 text-[11px] font-medium text-[var(--text-main)] shadow-xs backdrop-blur-xs">
            {isUpdating ? (
              <>
                <Loader2 className="h-3 w-3 animate-spin text-[var(--accent-terracotta)]" aria-hidden="true" />
                <span>Finding grounds near pin…</span>
              </>
            ) : (
              <>
                <MapPin className="h-3 w-3 text-[var(--accent-terracotta)]" aria-hidden="true" />
                <span>
                  {pinMode
                    ? center
                      ? 'Click map or drag pin to move'
                      : 'Click anywhere on map to mark location'
                    : center
                      ? 'Drag pin to move origin'
                      : 'Enable pin tool to click map'}
                </span>
              </>
            )}
          </div>
        ) : null}

        {/* Tile Error or Geolocation Notice */}
        {(tileError || geoNotice) && (
          <div
            role="status"
            className="absolute bottom-3 left-3 right-14 z-[400] flex items-center gap-2 rounded-lg border border-[var(--badge-mod-border)] bg-[var(--badge-mod-bg)] px-3 py-2 text-xs text-[var(--badge-mod-text)] shadow-sm"
          >
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>
              {tileError
                ? 'Map tiles could not be loaded. Ground list and evidence remain active.'
                : geoNotice}
            </span>
          </div>
        )}
      </div>

      {/* Screen reader polite announcement for pin placement */}
      <p role="status" aria-live="polite" className="sr-only">
        {pinAnnouncement}
      </p>

      {showLegend && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-4 py-2.5 text-xs text-[var(--text-secondary)]">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
            <span className="inline-flex items-center gap-1.5 font-medium text-[var(--text-main)]">
              <span className="h-3 w-3 rounded-full bg-[var(--accent-primary)] ring-2 ring-[var(--accent-sage)]/40" />
              Cricket Ground
            </span>
            <span className="inline-flex items-center gap-1.5 font-medium text-[var(--text-main)]">
              <span className="h-2.5 w-2.5 rotate-45 rounded-[2px] bg-[var(--accent-terracotta)]" />
              AQI Station
            </span>
            <span className="inline-flex items-center gap-1.5 font-medium text-[var(--text-main)]">
              <span className="h-2.5 w-2.5 rounded-full bg-[var(--accent-terracotta)] ring-2 ring-[var(--bg-card)]" />
              {interactivePinEnabled ? 'Pinned Origin (draggable)' : 'Search Origin'}
            </span>
            {typeof radiusKm === 'number' && radiusKm > 0 && center && (
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full border border-dashed border-[var(--accent-terracotta)]" />
                {radiusKm} km radius
              </span>
            )}
          </div>
          <span className="text-[11px] font-medium text-[var(--text-main)] tabular-nums">
            {grounds.length} ground{grounds.length === 1 ? '' : 's'} · {stations.length} station{stations.length === 1 ? '' : 's'}
          </span>
        </div>
      )}
    </div>
  );
}
