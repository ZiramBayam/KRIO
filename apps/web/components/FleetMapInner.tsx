"use client";

import "leaflet/dist/leaflet.css";

import L from "leaflet";
import { Hand, Lock } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";
import type { Device } from "@/lib/api";
import { ago, isStale, temp } from "@/lib/format";
import { MapAttribution } from "./MapAttribution";
import { MapZoomGestures } from "./MapZoomGestures";
import {
  buildDeviceIcon,
  DEFAULT_CENTER,
  hasLocation,
  OSM_ATTRIBUTION,
  OSM_TILE_URL,
  useCoarsePointer,
} from "./mapMarker";

export type FleetMapProps = {
  devices: Device[];
  height?: number;
  focusId?: string;
};

function FleetViewportController({
  points,
  focusPoint,
  interactive,
}: {
  points: [number, number][];
  focusPoint: [number, number] | null;
  interactive: boolean;
}) {
  const map = useMap();

  useEffect(() => {
    if (interactive) {
      map.dragging.enable();
      map.touchZoom.enable();
    } else {
      map.dragging.disable();
      // Keep touchZoom disabled while locked so our 2-finger pinch handler in MapZoomGestures
      // smoothly zooms while 1-finger pan still scrolls the page naturally.
      map.touchZoom.disable();
    }
  }, [map, interactive]);

  const pointsKey = points.map((p) => `${p[0].toFixed(5)},${p[1].toFixed(5)}`).join("|");
  const focusKey = focusPoint ? `${focusPoint[0].toFixed(5)},${focusPoint[1].toFixed(5)}` : "";

  useEffect(() => {
    if (focusPoint) {
      map.setView(focusPoint, 14, { animate: false });
      return;
    }
    if (points.length === 1) {
      map.setView(points[0], 13, { animate: false });
    } else if (points.length > 1) {
      const bounds = L.latLngBounds(points);
      map.fitBounds(bounds, { padding: [36, 36], maxZoom: 14, animate: false });
    }
  }, [map, pointsKey, focusKey]); // eslint-disable-line react-hooks/exhaustive-deps

  return null;
}

export default function FleetMapInner({ devices, height, focusId }: FleetMapProps) {
  const coarse = useCoarsePointer();
  const [unlocked, setUnlocked] = useState(false);
  const [showScrollHint, setShowScrollHint] = useState(false);
  const hintTimerRef = useRef<number | null>(null);
  const interactive = !coarse || unlocked;

  const triggerScrollHint = useCallback(() => {
    setShowScrollHint(true);
    if (hintTimerRef.current != null) window.clearTimeout(hintTimerRef.current);
    hintTimerRef.current = window.setTimeout(() => setShowScrollHint(false), 1600);
  }, []);

  useEffect(() => {
    return () => {
      if (hintTimerRef.current != null) window.clearTimeout(hintTimerRef.current);
    };
  }, []);

  const located = useMemo(() => devices.filter(hasLocation), [devices]);
  const unlocated = useMemo(() => devices.filter((d) => !hasLocation(d)), [devices]);

  const coords = useMemo<[number, number][]>(
    () => located.map((d) => [d.lat, d.lon]),
    [located],
  );
  const focusedDevice = useMemo(
    () => (focusId ? located.find((d) => d.id === focusId) ?? null : null),
    [located, focusId],
  );
  const focusPoint: [number, number] | null = focusedDevice ? [focusedDevice.lat, focusedDevice.lon] : null;
  const initialCenter: [number, number] = focusPoint ?? coords[0] ?? DEFAULT_CENTER;

  return (
    <div className="krio-map-shell">
      {located.length === 0 ? (
        <div className="note-box">
          <div>
            <b>Belum ada perangkat yang memiliki koordinat</b>
            <span>
              Lokasi perangkat seluler muncul otomatis saat data GPS diterima, sedangkan perangkat gudang (LoRa) memakai lokasi statis terdaftar.
            </span>
          </div>
        </div>
      ) : (
        <div
          className={`krio-map-wrap${coarse && !unlocked ? " is-scroll-locked" : ""}`}
          style={height ? { height } : undefined}
        >
          <MapContainer
            center={initialCenter}
            zoom={13}
            minZoom={3}
            maxZoom={18}
            zoomSnap={0}
            zoomDelta={1}
            attributionControl={false}
            scrollWheelZoom={false}
            doubleClickZoom
            dragging={interactive}
            touchZoom={interactive}
            className="krio-leaflet-canvas"
          >
            <TileLayer
              url={OSM_TILE_URL}
              attribution={OSM_ATTRIBUTION}
              updateWhenZooming={false}
              keepBuffer={4}
            />
            <FleetViewportController
              points={coords}
              focusPoint={focusPoint}
              interactive={interactive}
            />
            <MapZoomGestures draggingEnabled={interactive} onScrollHint={triggerScrollHint} />
            {located.map((d) => {
              const stale = isStale(d);
              const icon = buildDeviceIcon(d, d.id === focusId);
              return (
                <Marker key={d.id} position={[d.lat, d.lon]} icon={icon}>
                  <Popup>
                    <div className="krio-map-popup">
                      <div className="krio-map-popup-head">
                        <strong>{d.label}</strong>
                        <span className={`krio-map-source-tag${stale ? " is-stale" : ""}`}>
                          {stale
                            ? "Lokasi terakhir diketahui"
                            : d.location_source === "static" || d.link_type === "lora"
                              ? "Lokasi statis"
                              : "GPS"}
                        </span>
                      </div>
                      <div className="krio-map-popup-temp num">{temp(d.temp_c)}</div>
                      <div className="krio-map-popup-meta">
                        Terakhir {ago(d.reading_at ?? d.last_seen_at)}
                      </div>
                      <Link
                        href={`/devices/?id=${encodeURIComponent(d.id)}`}
                        className="krio-map-popup-link"
                      >
                        Buka detail
                      </Link>
                    </div>
                  </Popup>
                </Marker>
              );
            })}
          </MapContainer>

          <MapAttribution />

          {showScrollHint && (
            <div className="krio-map-gesture-toast" role="status" aria-live="polite">
              Cubit trackpad atau tahan Ctrl + gulir untuk memperbesar peta
            </div>
          )}

          {coarse && (
            <button
              type="button"
              className={`krio-map-touch-toggle${unlocked ? " is-active" : ""}`}
              onClick={() => setUnlocked((v) => !v)}
              aria-pressed={unlocked}
            >
              {unlocked ? <Lock size={13} /> : <Hand size={13} />}
              <span>{unlocked ? "Kunci geser" : "Geser peta"}</span>
            </button>
          )}
        </div>
      )}

      <div className="krio-map-foot">
        <div className="krio-map-legend" aria-label="Keterangan penanda peta">
          <span className="krio-map-legend-item">
            <span className="krio-map-dot is-safe" aria-hidden="true" />
            <span>Seluler aman</span>
          </span>
          <span className="krio-map-legend-item">
            <span className="krio-map-dot is-warning" aria-hidden="true" />
            <span>Waspada</span>
          </span>
          <span className="krio-map-legend-item">
            <span className="krio-map-dot is-critical" aria-hidden="true" />
            <span>Kritis</span>
          </span>
          <span className="krio-map-legend-item">
            <span className="krio-map-dot is-square" aria-hidden="true" />
            <span>Gudang (LoRa statis)</span>
          </span>
          <span className="krio-map-legend-item">
            <span className="krio-map-dot is-stale" aria-hidden="true" />
            <span>Lokasi terakhir diketahui</span>
          </span>
        </div>

        {unlocated.length > 0 && (
          <div className="krio-map-unlocated" role="note">
            <span className="krio-map-unlocated-label">Belum ada lokasi:</span>{" "}
            {unlocated.map((d, idx) => (
              <span key={d.id}>
                {idx > 0 && ", "}
                <Link href={`/devices/?id=${encodeURIComponent(d.id)}`} className="krio-map-unlocated-link">
                  {d.label}
                </Link>
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
