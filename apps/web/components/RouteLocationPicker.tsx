"use client";

import { ArrowUpDown, Crosshair, Loader2, MapPin, Navigation, Search, X } from "lucide-react";
import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  filterPresetPlaces,
  formatCoordPair,
  formatDistanceKm,
  haversineKm,
  reverseGeocode,
  searchPlaces,
  type GeoPoint,
  type PlaceSuggestion,
} from "@/lib/geocode";
import { MapAttribution } from "./MapAttribution";
import type { RoutePinMode } from "./RouteMapInner";

const RouteMapInner = dynamic(() => import("./RouteMapInner"), {
  ssr: false,
  loading: () => (
    <div className="route-picker-map-loading" role="status" aria-label="Memuat peta lokasi">
      <Loader2 size={16} className="spin-loop" aria-hidden="true" />
      <span>Memuat peta lokasi...</span>
    </div>
  ),
});

export interface RouteLocationPickerProps {
  origin: string;
  destination: string;
  originPoint: GeoPoint | null;
  destinationPoint: GeoPoint | null;
  onOriginChange: (value: string) => void;
  onDestinationChange: (value: string) => void;
  onOriginPointChange: (pt: GeoPoint | null) => void;
  onDestinationPointChange: (pt: GeoPoint | null) => void;
  devicePoint?: (GeoPoint & { label?: string }) | null;
}

export function RouteLocationPicker({
  origin,
  destination,
  originPoint,
  destinationPoint,
  onOriginChange,
  onDestinationChange,
  onOriginPointChange,
  onDestinationPointChange,
  devicePoint = null,
}: RouteLocationPickerProps) {
  const [activeMode, setActiveMode] = useState<RoutePinMode>("origin");
  const [openField, setOpenField] = useState<RoutePinMode | null>(null);
  const [suggestions, setSuggestions] = useState<PlaceSuggestion[]>([]);
  const [searching, setSearching] = useState(false);
  const [lookupMessage, setLookupMessage] = useState("");
  const searchTimer = useRef<number | undefined>(undefined);
  const [resolvingPin, setResolvingPin] = useState<RoutePinMode | null>(null);
  const [fitToken, setFitToken] = useState(0);

  const wrapperRef = useRef<HTMLDivElement>(null);
  const searchAbortRef = useRef<AbortController | null>(null);
  const reverseAbortRef = useRef<AbortController | null>(null);

  // Close suggestion dropdown when clicking outside
  useEffect(() => {
    const onPointerDown = (e: PointerEvent) => {
      if (!wrapperRef.current) return;
      if (!wrapperRef.current.contains(e.target as Node)) {
        setOpenField(null);
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, []);

  // Local presets can autocomplete. Public Nominatim searches are submitted explicitly.
  function resetSearch() {
    window.clearTimeout(searchTimer.current);
    searchAbortRef.current?.abort();
    setSearching(false);
    setLookupMessage("");
  }

  function openSuggestions(field: RoutePinMode, query: string) {
    resetSearch();
    setOpenField(field);
    setSuggestions(filterPresetPlaces(query));
  }

  function searchLocation(field: RoutePinMode, query: string) {
    openSuggestions(field, query);
    const trimmed = query.trim();
    if (trimmed.length < 3 || trimmed.length > 120) {
      setLookupMessage("Masukkan 3 sampai 120 karakter untuk mencari lokasi.");
      return;
    }
    setSearching(true);
    const ctrl = new AbortController();
    searchAbortRef.current = ctrl;
    searchTimer.current = window.setTimeout(() => {
      searchPlaces(trimmed, ctrl.signal)
        .then((items) => {
          if (ctrl.signal.aborted) return;
          setSuggestions(items);
          if (items.length === 0) setLookupMessage("Lokasi belum ditemukan. Coba nama wilayah atau pilih titik di peta.");
        })
        .catch(() => {
          if (!ctrl.signal.aborted) setLookupMessage("Pencarian lokasi sedang sibuk, coba lagi sebentar.");
        })
        .finally(() => {
          if (!ctrl.signal.aborted) setSearching(false);
        });
    }, 500);
  }

  useEffect(() => {
    return () => {
      window.clearTimeout(searchTimer.current);
      searchAbortRef.current?.abort();
      reverseAbortRef.current?.abort();
    };
  }, []);

  const handleSelectSuggestion = useCallback(
    (field: RoutePinMode, item: PlaceSuggestion) => {
      const pt = { lat: item.lat, lon: item.lon };
      if (field === "origin") {
        onOriginChange(item.label);
        onOriginPointChange(pt);
        if (!destinationPoint) setActiveMode("destination");
      } else {
        onDestinationChange(item.label);
        onDestinationPointChange(pt);
      }
      setOpenField(null);
      setFitToken((n) => n + 1);
    },
    [
      destinationPoint,
      onDestinationChange,
      onDestinationPointChange,
      onOriginChange,
      onOriginPointChange,
    ],
  );

  const handlePickMapPoint = useCallback(
    (mode: RoutePinMode, pt: GeoPoint) => {
      if (mode === "origin") {
        onOriginPointChange(pt);
        if (!destinationPoint) setActiveMode("destination");
      } else {
        onDestinationPointChange(pt);
      }
      setOpenField(null);
      setLookupMessage("");
      setResolvingPin(mode);
      if (mode === "origin") onOriginChange(formatCoordPair(pt));
      else onDestinationChange(formatCoordPair(pt));

      reverseAbortRef.current?.abort();
      const ctrl = new AbortController();
      reverseAbortRef.current = ctrl;
      reverseGeocode(pt.lat, pt.lon, ctrl.signal)
        .then((label) => {
          if (ctrl.signal.aborted) return;
          if (mode === "origin") onOriginChange(label);
          else onDestinationChange(label);
          setResolvingPin(null);
        })
        .catch(() => {
          if (!ctrl.signal.aborted) {
            setLookupMessage("Pencarian lokasi sedang sibuk, coba lagi sebentar.");
            setResolvingPin(null);
          }
        });
    },
    [
      destinationPoint,
      onDestinationChange,
      onDestinationPointChange,
      onOriginChange,
      onOriginPointChange,
    ],
  );

  const handleUseDevicePoint = useCallback(() => {
    if (!devicePoint) return;
    const pt = { lat: devicePoint.lat, lon: devicePoint.lon };
    onOriginPointChange(pt);
    if (!origin.trim()) {
      setLookupMessage("");
      onOriginChange(devicePoint.label ? `Lokasi ${devicePoint.label}` : formatCoordPair(pt));
      setResolvingPin("origin");
      reverseAbortRef.current?.abort();
      const ctrl = new AbortController();
      reverseAbortRef.current = ctrl;
      reverseGeocode(pt.lat, pt.lon, ctrl.signal)
        .then((label) => {
          if (!ctrl.signal.aborted) {
            onOriginChange(label);
            setResolvingPin(null);
          }
        })
        .catch(() => {
          if (!ctrl.signal.aborted) {
            setLookupMessage("Pencarian lokasi sedang sibuk, coba lagi sebentar.");
            setResolvingPin(null);
          }
        });
    }
    setActiveMode("destination");
    setFitToken((n) => n + 1);
  }, [devicePoint, origin, onOriginChange, onOriginPointChange]);

  const handleSwap = useCallback(() => {
    const nextOrigin = destination;
    const nextDest = origin;
    const nextOriginPt = destinationPoint;
    const nextDestPt = originPoint;
    onOriginChange(nextOrigin);
    onDestinationChange(nextDest);
    onOriginPointChange(nextOriginPt);
    onDestinationPointChange(nextDestPt);
    setFitToken((n) => n + 1);
  }, [
    destination,
    destinationPoint,
    onDestinationChange,
    onDestinationPointChange,
    onOriginChange,
    onOriginPointChange,
    origin,
    originPoint,
  ]);

  const distanceKm = useMemo(() => {
    if (!originPoint || !destinationPoint) return null;
    return haversineKm(originPoint, destinationPoint);
  }, [originPoint, destinationPoint]);

  const mapInstruction = resolvingPin
    ? `Mencari nama alamat titik ${resolvingPin === "origin" ? "Asal" : "Tujuan"}...`
    : originPoint && destinationPoint
      ? "Klik peta atau seret pin A / B untuk menggeser titik"
      : activeMode === "origin"
        ? "Klik peta untuk menaruh pin Asal (A)"
        : "Klik peta untuk menaruh pin Tujuan (B)";

  return (
    <div className="route-picker" ref={wrapperRef}>
      <div className="route-picker-head">
        <span className="field-label">Rute &amp; titik lokasi di peta</span>
        {devicePoint && (
          <button
            type="button"
            className="route-picker-device-btn"
            onClick={handleUseDevicePoint}
            title="Ambil koordinat asal dari lokasi boks pendingin yang dipilih"
          >
            <Crosshair size={12} aria-hidden="true" />
            <span>Pakai posisi boks</span>
          </button>
        )}
      </div>

      {/* Dual connected origin / destination inputs */}
      <div className="route-picker-inputs-card">
        <div className="route-picker-rail" aria-hidden="true">
          <span className={`route-picker-node is-origin${activeMode === "origin" ? " is-active" : ""}`}>A</span>
          <span className="route-picker-rail-line" />
          <span className={`route-picker-node is-destination${activeMode === "destination" ? " is-active" : ""}`}>B</span>
        </div>

        <div className="route-picker-fields">
          {/* Origin field */}
          <div className={`route-picker-row${activeMode === "origin" ? " is-active" : ""}`}>
            <label htmlFor="shipment-form-origin" className="route-picker-mini-label">
              Lokasi asal
            </label>
            <div className="route-picker-input-wrap">
              <button
                type="button" className="route-picker-clear-btn" aria-label="Cari lokasi asal"
                onClick={() => searchLocation("origin", origin)}
              >
                <Search size={14} aria-hidden="true" />
              </button>
              <input
                id="shipment-form-origin"
                name="origin"
                className="route-picker-input"
                required
                maxLength={160}
                autoComplete="off"
                placeholder="Cari kota, pelabuhan, atau gudang asal..."
                value={origin}
                onFocus={() => {
                  setActiveMode("origin");
                  openSuggestions("origin", origin);
                }}
                onChange={(e) => {
                  reverseAbortRef.current?.abort();
                  setResolvingPin(null);
                  onOriginChange(e.target.value);
                  openSuggestions("origin", e.target.value);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    searchLocation("origin", origin);
                  }
                }}
              />
              {origin && (
                <button
                  type="button"
                  className="route-picker-clear-btn"
                  aria-label="Hapus lokasi asal"
                  onClick={() => {
                    onOriginChange("");
                    onOriginPointChange(null);
                    setActiveMode("origin");
                    openSuggestions("origin", "");
                  }}
                >
                  <X size={13} />
                </button>
              )}
            </div>
            {originPoint && (
              <div className="route-picker-coord-pill is-origin">
                <MapPin size={11} aria-hidden="true" />
                <span className="num">{formatCoordPair(originPoint)}</span>
              </div>
            )}

            {openField === "origin" && (suggestions.length > 0 || searching) && (
              <div className="route-picker-dropdown" role="listbox" aria-label="Saran lokasi asal">
                {searching && (
                  <div className="route-picker-dropdown-status">
                    <Loader2 size={13} className="spin-loop" aria-hidden="true" />
                    <span>Mencari lokasi di peta...</span>
                  </div>
                )}
                {suggestions.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    role="option"
                    aria-selected={false}
                    className="route-picker-option"
                    onClick={() => handleSelectSuggestion("origin", item)}
                  >
                    <MapPin size={14} className="route-picker-option-icon is-origin" aria-hidden="true" />
                    <span className="route-picker-option-text">
                      <strong>{item.label}</strong>
                      <span>{item.subtitle}</span>
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="route-picker-divider" aria-hidden="true" />

          {/* Destination field */}
          <div className={`route-picker-row${activeMode === "destination" ? " is-active" : ""}`}>
            <label htmlFor="shipment-form-destination" className="route-picker-mini-label">
              Lokasi tujuan
            </label>
            <div className="route-picker-input-wrap">
              <button
                type="button" className="route-picker-clear-btn" aria-label="Cari lokasi tujuan"
                onClick={() => searchLocation("destination", destination)}
              >
                <Search size={14} aria-hidden="true" />
              </button>
              <input
                id="shipment-form-destination"
                name="destination"
                className="route-picker-input"
                required
                maxLength={160}
                autoComplete="off"
                placeholder="Cari pasar, cold storage, atau kota tujuan..."
                value={destination}
                onFocus={() => {
                  setActiveMode("destination");
                  openSuggestions("destination", destination);
                }}
                onChange={(e) => {
                  reverseAbortRef.current?.abort();
                  setResolvingPin(null);
                  onDestinationChange(e.target.value);
                  openSuggestions("destination", e.target.value);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    searchLocation("destination", destination);
                  }
                }}
              />
              {destination && (
                <button
                  type="button"
                  className="route-picker-clear-btn"
                  aria-label="Hapus lokasi tujuan"
                  onClick={() => {
                    onDestinationChange("");
                    onDestinationPointChange(null);
                    setActiveMode("destination");
                    openSuggestions("destination", "");
                  }}
                >
                  <X size={13} />
                </button>
              )}
            </div>
            {destinationPoint && (
              <div className="route-picker-coord-pill is-destination">
                <MapPin size={11} aria-hidden="true" />
                <span className="num">{formatCoordPair(destinationPoint)}</span>
              </div>
            )}

            {openField === "destination" && (suggestions.length > 0 || searching) && (
              <div className="route-picker-dropdown" role="listbox" aria-label="Saran lokasi tujuan">
                {searching && (
                  <div className="route-picker-dropdown-status">
                    <Loader2 size={13} className="spin-loop" aria-hidden="true" />
                    <span>Mencari lokasi di peta...</span>
                  </div>
                )}
                {suggestions.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    role="option"
                    aria-selected={false}
                    className="route-picker-option"
                    onClick={() => handleSelectSuggestion("destination", item)}
                  >
                    <MapPin size={14} className="route-picker-option-icon is-destination" aria-hidden="true" />
                    <span className="route-picker-option-text">
                      <strong>{item.label}</strong>
                      <span>{item.subtitle}</span>
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        <button
          type="button"
          className="route-picker-swap-btn"
          onClick={handleSwap}
          aria-label="Tukar lokasi asal dan tujuan"
          title="Tukar asal & tujuan"
        >
          <ArrowUpDown size={14} aria-hidden="true" />
        </button>
      </div>

      <p className="field-hint">Pencarian lokasi memakai OpenStreetMap.</p>
      {lookupMessage && <p className="field-hint" role="status">{lookupMessage}</p>}

      {/* Interactive map canvas */}
      <div className="route-picker-map-wrap">
        <RouteMapInner
          originPoint={originPoint}
          destinationPoint={destinationPoint}
          activeMode={activeMode}
          fitToken={fitToken}
          onPickPoint={handlePickMapPoint}
        />

        <div className="route-picker-mode-bar" role="group" aria-label="Mode penanda peta">
          <button
            type="button"
            className={`route-picker-mode-btn is-origin${activeMode === "origin" ? " is-active" : ""}`}
            onClick={() => setActiveMode("origin")}
            aria-pressed={activeMode === "origin"}
          >
            <span className="route-picker-mode-dot is-origin" aria-hidden="true" />
            <span>Pin Asal</span>
          </button>
          <button
            type="button"
            className={`route-picker-mode-btn is-destination${activeMode === "destination" ? " is-active" : ""}`}
            onClick={() => setActiveMode("destination")}
            aria-pressed={activeMode === "destination"}
          >
            <span className="route-picker-mode-dot is-destination" aria-hidden="true" />
            <span>Pin Tujuan</span>
          </button>
        </div>

        <MapAttribution lifted />

        <div className="route-picker-map-caption" aria-live="polite">
          {resolvingPin ? (
            <Loader2 size={12} className="spin-loop" aria-hidden="true" />
          ) : (
            <Navigation size={12} aria-hidden="true" />
          )}
          <span>{mapInstruction}</span>
          {distanceKm != null && (
            <strong className="route-picker-distance num">±{formatDistanceKm(distanceKm)}</strong>
          )}
        </div>
      </div>
    </div>
  );
}
