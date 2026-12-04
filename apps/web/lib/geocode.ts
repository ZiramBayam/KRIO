"use client";

import { api, type Shipment } from "./api";

export interface GeoPoint {
  lat: number;
  lon: number;
}

export interface PlaceSuggestion {
  id: string;
  label: string;
  subtitle: string;
  lat: number;
  lon: number;
  source: "preset" | "nominatim";
}

export interface SavedShipmentRoute {
  origin?: GeoPoint & { label?: string };
  destination?: GeoPoint & { label?: string };
  distanceKm?: number | null;
}

const ROUTE_STORAGE_KEY = "krio.shipment_routes.v1";

/** Popular Indonesian fishery & cold-chain hubs for instant suggestions and offline resilience. */
export const INDONESIA_PRESET_PLACES: PlaceSuggestion[] = [
  { id: "preset-jogja", label: "Yogyakarta", subtitle: "DI Yogyakarta", lat: -7.79558, lon: 110.3695, source: "preset" },
  { id: "preset-beringharjo", label: "Pasar Beringharjo", subtitle: "Yogyakarta, DI Yogyakarta", lat: -7.7988, lon: 110.3658, source: "preset" },
  { id: "preset-sleman", label: "Gudang Sleman", subtitle: "Sleman, DI Yogyakarta", lat: -7.7156, lon: 110.3556, source: "preset" },
  { id: "preset-cilacap", label: "Pelabuhan Perikanan Cilacap", subtitle: "Cilacap, Jawa Tengah", lat: -7.7325, lon: 109.0154, source: "preset" },
  { id: "preset-muarabaru", label: "Pelabuhan Muara Baru", subtitle: "Penjaringan, Jakarta Utara", lat: -6.1037, lon: 106.7987, source: "preset" },
  { id: "preset-pekalongan", label: "PPN Pekalongan", subtitle: "Pekalongan, Jawa Tengah", lat: -6.8632, lon: 109.6889, source: "preset" },
  { id: "preset-semarang", label: "Semarang", subtitle: "Jawa Tengah", lat: -6.9667, lon: 110.4167, source: "preset" },
  { id: "preset-surabaya", label: "Pelabuhan Tanjung Perak", subtitle: "Surabaya, Jawa Timur", lat: -7.2007, lon: 112.7327, source: "preset" },
  { id: "preset-benoa", label: "Pelabuhan Benoa", subtitle: "Denpasar, Bali", lat: -8.7458, lon: 115.2126, source: "preset" },
  { id: "preset-bandung", label: "Bandung", subtitle: "Jawa Barat", lat: -6.9175, lon: 107.6191, source: "preset" },
  { id: "preset-makassar", label: "Pelabuhan Paotere", subtitle: "Makassar, Sulawesi Selatan", lat: -5.1112, lon: 119.4231, source: "preset" },
  { id: "preset-medan", label: "Pelabuhan Belawan", subtitle: "Medan, Sumatera Utara", lat: 3.7889, lon: 98.6856, source: "preset" },
];

export function haversineKm(a: GeoPoint, b: GeoPoint): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const R = 6371;
  const dLat = toRad(b.lat - a.lat);
  const dLon = toRad(b.lon - a.lon);
  const lat1 = toRad(a.lat);
  const lat2 = toRad(b.lat);
  const h =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}

export function formatDistanceKm(km: number | null | undefined): string {
  if (km == null || !Number.isFinite(km)) return "";
  if (km < 1) return `${Math.max(100, Math.round(km * 1000))} m`;
  if (km < 10) return `${km.toFixed(1).replace(".", ",")} km`;
  return `${Math.round(km).toLocaleString("id-ID")} km`;
}

export function formatCoordPair(pt: GeoPoint): string {
  return `${pt.lat.toFixed(5)}, ${pt.lon.toFixed(5)}`;
}

interface NominatimAddress {
  amenity?: string;
  shop?: string;
  building?: string;
  road?: string;
  suburb?: string;
  village?: string;
  town?: string;
  city_district?: string;
  city?: string;
  county?: string;
  state?: string;
}

interface NominatimItem {
  place_id: number;
  display_name: string;
  name?: string;
  lat: string;
  lon: string;
  address?: NominatimAddress;
}

function conciseNominatimLabel(item: NominatimItem): { label: string; subtitle: string } {
  const a = item.address ?? {};
  const primary =
    item.name?.trim() ||
    a.amenity ||
    a.shop ||
    a.building ||
    a.road ||
    a.village ||
    a.suburb ||
    a.town ||
    a.city ||
    a.county ||
    item.display_name.split(",")[0]?.trim() ||
    "Lokasi terpilih";

  const regionParts = [
    a.city || a.town || a.county || a.city_district,
    a.state,
  ].filter((v): v is string => Boolean(v && v.trim() && v.trim().toLowerCase() !== primary.toLowerCase()));

  const uniqueRegion = Array.from(new Set(regionParts));
  const subtitle = uniqueRegion.join(", ") || item.display_name.split(",").slice(1, 3).join(",").trim();

  // Keep label concise and readable (<= 160 chars for backend shipment form)
  const city = a.city || a.town || a.county;
  const fullLabel =
    city && city.toLowerCase() !== primary.toLowerCase() && primary.length < 48
      ? `${primary}, ${city}`
      : primary;

  return {
    label: fullLabel.slice(0, 150),
    subtitle: subtitle || "Indonesia",
  };
}

export function filterPresetPlaces(query: string): PlaceSuggestion[] {
  const q = query.trim().toLowerCase();
  if (!q) return INDONESIA_PRESET_PLACES.slice(0, 5);
  return INDONESIA_PRESET_PLACES.filter(
    (p) => p.label.toLowerCase().includes(q) || p.subtitle.toLowerCase().includes(q),
  ).slice(0, 4);
}

/**
 * Search Indonesian locations using OpenStreetMap Nominatim with instant preset blending.
 */
export async function searchPlaces(query: string, signal?: AbortSignal): Promise<PlaceSuggestion[]> {
  const trimmed = query.trim();
  const presets = filterPresetPlaces(trimmed);
  if (trimmed.length < 3) return presets;
  const raw = await api<NominatimItem[]>(`/geocode/search?${new URLSearchParams({ q: trimmed })}`, { signal });
  const remote: PlaceSuggestion[] = [];
  for (const item of raw) {
    const lat = Number(item.lat ?? NaN);
    const lon = Number(item.lon ?? NaN);
    if (!item.display_name || !Number.isFinite(lat) || !Number.isFinite(lon)) continue;
    const { label, subtitle } = conciseNominatimLabel(item);
    remote.push({ id: `osm-${item.place_id}`, label, subtitle, lat, lon, source: "nominatim" });
  }

  const seen = new Set<string>();
  return [...remote, ...presets].filter((item) => {
    const key = item.label.toLowerCase();
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  }).slice(0, 6);
}

/** Reverse geocode coordinates into a clean Indonesian place label. */
export async function reverseGeocode(lat: number, lon: number, signal?: AbortSignal): Promise<string> {
  const params = new URLSearchParams({ lat: lat.toFixed(6), lon: lon.toFixed(6) });
  const item = await api<NominatimItem>(`/geocode/reverse?${params}`, { signal });
  return item.display_name ? conciseNominatimLabel(item).label : formatCoordPair({ lat, lon });
}

export function loadAllShipmentRoutes(): Record<string, SavedShipmentRoute> {
  if (typeof window === "undefined") return {};
  try {
    const raw = localStorage.getItem(ROUTE_STORAGE_KEY);
    if (!raw) return {};
    return JSON.parse(raw) as Record<string, SavedShipmentRoute>;
  } catch {
    return {};
  }
}

export function loadShipmentRoute(shipmentId: string): SavedShipmentRoute | null {
  const all = loadAllShipmentRoutes();
  return all[shipmentId] ?? null;
}

export function shipmentRoute(shipment: Shipment, fallback?: SavedShipmentRoute | null): SavedShipmentRoute {
  const { origin_lat, origin_lon, destination_lat, destination_lon, route_distance_km } = shipment;
  const origin = origin_lat != null && origin_lon != null ? { lat: origin_lat, lon: origin_lon } : undefined;
  const destination = destination_lat != null && destination_lon != null
    ? { lat: destination_lat, lon: destination_lon } : undefined;
  if (origin || destination || route_distance_km != null) {
    return { origin, destination, distanceKm: route_distance_km };
  }
  return fallback ?? {};
}
