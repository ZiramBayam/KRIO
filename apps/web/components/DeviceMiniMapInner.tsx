"use client";

import "leaflet/dist/leaflet.css";

import L from "leaflet";
import { Hand, Lock, MapPin } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from "react-leaflet";
import { api, type Device, type TrackPoint } from "@/lib/api";
import { ago, isStale, temp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";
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

export type DeviceMiniMapProps = {
  device: Device;
  height?: number;
};

function MiniMapController({
  points,
  interactive,
}: {
  points: [number, number][];
  interactive: boolean;
}) {
  const map = useMap();

  useEffect(() => {
    if (interactive) {
      map.dragging.enable();
      map.touchZoom.enable();
    } else {
      map.dragging.disable();
      map.touchZoom.disable();
    }
  }, [map, interactive]);

  const key = points.map((p) => `${p[0].toFixed(5)},${p[1].toFixed(5)}`).join("|");
  useEffect(() => {
    if (points.length === 1) {
      map.setView(points[0], 13, { animate: false });
    } else if (points.length > 1) {
      map.fitBounds(L.latLngBounds(points), { padding: [28, 28], maxZoom: 15, animate: false });
    }
  }, [map, key]); // eslint-disable-line react-hooks/exhaustive-deps

  return null;
}

export default function DeviceMiniMapInner({ device, height = 240 }: DeviceMiniMapProps) {
  const coarse = useCoarsePointer();
  const [unlocked, setUnlocked] = useState(false);
  const [showScrollHint, setShowScrollHint] = useState(false);
  const hintTimerRef = useRef<number | null>(null);
  const interactive = !coarse || unlocked;
  const isCellular = device.link_type === "cellular";
  const stale = isStale(device);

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

  const trackPoll = usePoll(
    () => {
      if (!isCellular) return Promise.resolve<TrackPoint[]>([]);
      const now = Date.now();
      const q = new URLSearchParams({
        from: new Date(now - 3600_000).toISOString(),
        to: new Date(now).toISOString(),
      });
      return api<TrackPoint[]>(`/devices/${encodeURIComponent(device.id)}/track?${q}`);
    },
    30_000,
    [device.id, isCellular],
  );

  const trackCoords = useMemo<[number, number][]>(
    () => (trackPoll.data ?? []).map((p) => [p.lat, p.lon]),
    [trackPoll.data],
  );

  const markerPos: [number, number] | null = hasLocation(device)
    ? [device.lat, device.lon]
    : trackCoords.length > 0
      ? trackCoords[trackCoords.length - 1]
      : null;

  const fitPoints = useMemo<[number, number][]>(() => {
    if (trackCoords.length > 0) {
      return markerPos ? [...trackCoords, markerPos] : trackCoords;
    }
    return markerPos ? [markerPos] : [];
  }, [trackCoords, markerPos]);

  const icon = useMemo(() => buildDeviceIcon(device, true), [device]);

  const caption = !isCellular
    ? "Lokasi statis terdaftar"
    : stale
      ? "Lokasi terakhir diketahui (perangkat sedang tidak mengirim data)"
      : trackCoords.length >= 2
        ? `Jejak GPS 1 jam terakhir (${trackCoords.length} titik tercatat)`
        : "Lokasi GPS terbaru (belum ada pergerakan dalam 1 jam terakhir)";

  return (
    <section className="surface-card is-stack" aria-label="Lokasi perangkat">
      <div className="card-header" style={{ marginBottom: 0 }}>
        <div style={{ minWidth: 0 }}>
          <h2 className="card-title">Lokasi perangkat</h2>
          <p className="muted" style={{ fontSize: 12.5, marginTop: 3 }}>
            {markerPos ? caption : "Koordinat belum tersedia untuk perangkat ini."}
          </p>
        </div>
        <span className="chip">
          <MapPin size={12} aria-hidden="true" />
          <span>{isCellular ? "GPS seluler" : "Lokasi statis"}</span>
        </span>
      </div>

      {trackPoll.error && isCellular && (
        <div className="note-box is-error" role="alert">
          <span>Jejak 1 jam terakhir gagal dimuat: {trackPoll.error}</span>
          <button type="button" className="btn-ghost is-sm" onClick={trackPoll.refresh}>
            Coba lagi
          </button>
        </div>
      )}

      {!markerPos ? (
        <div className="note-box">
          <div>
            <b>Belum ada lokasi</b>
            <span>
              {isCellular
                ? "Lokasi akan tampil otomatis begitu perangkat mengirim koordinat GPS."
                : "Tambahkan koordinat statis pada menu Pengelolaan perangkat."}
            </span>
          </div>
        </div>
      ) : (
        <div
          className={`krio-map-wrap is-mini${coarse && !unlocked ? " is-scroll-locked" : ""}`}
          style={{ height }}
        >
          <MapContainer
            center={markerPos ?? DEFAULT_CENTER}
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
            <MiniMapController points={fitPoints} interactive={interactive} />
            <MapZoomGestures draggingEnabled={interactive} onScrollHint={triggerScrollHint} />
            {isCellular && trackCoords.length >= 2 && (
              <Polyline
                positions={trackCoords}
                pathOptions={{ color: "#0284c7", weight: 3.5, opacity: 0.85 }}
              />
            )}
            <Marker position={markerPos} icon={icon}>
              <Popup>
                <div className="krio-map-popup">
                  <div className="krio-map-popup-head">
                    <strong>{device.label}</strong>
                    <span className={`krio-map-source-tag${stale ? " is-stale" : ""}`}>
                      {stale ? "Lokasi terakhir diketahui" : isCellular ? "GPS" : "Lokasi statis"}
                    </span>
                  </div>
                  <div className="krio-map-popup-temp num">{temp(device.temp_c)}</div>
                  <div className="krio-map-popup-meta">
                    Terakhir {ago(device.reading_at ?? device.last_seen_at)}
                  </div>
                </div>
              </Popup>
            </Marker>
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

      {markerPos && (
        <div className="krio-map-coords muted num">
          {markerPos[0].toFixed(5)}, {markerPos[1].toFixed(5)}
          {!isCellular ? " (Lokasi statis terdaftar)" : ""}
        </div>
      )}
    </section>
  );
}
