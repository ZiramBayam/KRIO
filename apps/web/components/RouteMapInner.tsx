"use client";

import "leaflet/dist/leaflet.css";

import L from "leaflet";
import { useEffect, useMemo, useRef } from "react";
import { MapContainer, Marker, Polyline, TileLayer, useMap, useMapEvents } from "react-leaflet";
import type { GeoPoint } from "@/lib/geocode";
import { MapZoomGestures } from "./MapZoomGestures";
import { DEFAULT_CENTER, OSM_ATTRIBUTION, OSM_TILE_URL } from "./mapMarker";

export type RoutePinMode = "origin" | "destination";

export interface RouteMapInnerProps {
  originPoint: GeoPoint | null;
  destinationPoint: GeoPoint | null;
  activeMode?: RoutePinMode;
  fitToken?: number;
  onPickPoint?: (mode: RoutePinMode, point: GeoPoint) => void;
}

function buildRoutePinIcon(kind: RoutePinMode, active: boolean): L.DivIcon {
  const letter = kind === "origin" ? "A" : "B";
  const cls = `krio-route-pin is-${kind}${active ? " is-active" : ""}`;
  return L.divIcon({
    className: "krio-route-pin-wrap",
    html: `<span class="${cls}" aria-hidden="true"><span class="krio-route-pin-core">${letter}</span></span>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
  });
}

function MapClickCapture({
  activeMode,
  onPickPoint,
}: {
  activeMode: RoutePinMode;
  onPickPoint: (mode: RoutePinMode, point: GeoPoint) => void;
}) {
  useMapEvents({
    click(e) {
      onPickPoint(activeMode, { lat: e.latlng.lat, lon: e.latlng.lng });
    },
  });
  return null;
}

function RouteMapController({
  originPoint,
  destinationPoint,
  fitToken,
}: {
  originPoint: GeoPoint | null;
  destinationPoint: GeoPoint | null;
  fitToken: number;
}) {
  const map = useMap();
  const prevFitRef = useRef(-1);

  // Ensure Leaflet computes exact container bounds after AdminEditor slide-in transition
  useEffect(() => {
    const t1 = window.setTimeout(() => map.invalidateSize(), 100);
    const t2 = window.setTimeout(() => map.invalidateSize(), 340);
    const container = map.getContainer();
    let ro: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") {
      ro = new ResizeObserver(() => map.invalidateSize());
      ro.observe(container);
    }
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      ro?.disconnect();
    };
  }, [map]);

  useEffect(() => {
    if (fitToken === prevFitRef.current) return;
    prevFitRef.current = fitToken;

    if (originPoint && destinationPoint) {
      const bounds = L.latLngBounds(
        [originPoint.lat, originPoint.lon],
        [destinationPoint.lat, destinationPoint.lon],
      );
      map.fitBounds(bounds, { padding: [44, 44], maxZoom: 14, animate: true, duration: 0.45 });
    } else if (originPoint) {
      map.flyTo([originPoint.lat, originPoint.lon], Math.max(map.getZoom(), 13), { duration: 0.45 });
    } else if (destinationPoint) {
      map.flyTo([destinationPoint.lat, destinationPoint.lon], Math.max(map.getZoom(), 13), { duration: 0.45 });
    }
  }, [map, originPoint, destinationPoint, fitToken]);

  return null;
}

export default function RouteMapInner({
  originPoint,
  destinationPoint,
  activeMode = "origin",
  fitToken = 0,
  onPickPoint,
}: RouteMapInnerProps) {
  const originIcon = useMemo(() => buildRoutePinIcon("origin", activeMode === "origin"), [activeMode]);
  const destIcon = useMemo(() => buildRoutePinIcon("destination", activeMode === "destination"), [activeMode]);

  const initialCenter: [number, number] = originPoint
    ? [originPoint.lat, originPoint.lon]
    : destinationPoint
      ? [destinationPoint.lat, destinationPoint.lon]
      : DEFAULT_CENTER;

  const polylineCoords = useMemo<[number, number][]>(() => {
    if (!originPoint || !destinationPoint) return [];
    return [
      [originPoint.lat, originPoint.lon],
      [destinationPoint.lat, destinationPoint.lon],
    ];
  }, [originPoint, destinationPoint]);

  return (
    <MapContainer
      center={initialCenter}
      zoom={12}
      minZoom={4}
      maxZoom={18}
      zoomSnap={0}
      zoomDelta={1}
      attributionControl={false}
      scrollWheelZoom={false}
      doubleClickZoom
      dragging
      touchZoom
      className="krio-leaflet-canvas krio-route-picker-canvas"
    >
      <TileLayer
        url={OSM_TILE_URL}
        attribution={OSM_ATTRIBUTION}
        updateWhenZooming={false}
        keepBuffer={4}
      />
      <MapZoomGestures draggingEnabled />
      {onPickPoint && <MapClickCapture activeMode={activeMode} onPickPoint={onPickPoint} />}
      <RouteMapController
        originPoint={originPoint}
        destinationPoint={destinationPoint}
        fitToken={fitToken}
      />

      {polylineCoords.length === 2 && (
        <Polyline
          positions={polylineCoords}
          pathOptions={{
            color: "#16a34a",
            weight: 3.5,
            opacity: 0.88,
            dashArray: "8 8",
          }}
        />
      )}

      {originPoint && (
        <Marker
          position={[originPoint.lat, originPoint.lon]}
          icon={originIcon}
          draggable={Boolean(onPickPoint)}
          eventHandlers={{
            dragend(e) {
              const ll = (e.target as L.Marker).getLatLng();
              onPickPoint?.("origin", { lat: ll.lat, lon: ll.lng });
            },
          }}
        />
      )}

      {destinationPoint && (
        <Marker
          position={[destinationPoint.lat, destinationPoint.lon]}
          icon={destIcon}
          draggable={Boolean(onPickPoint)}
          eventHandlers={{
            dragend(e) {
              const ll = (e.target as L.Marker).getLatLng();
              onPickPoint?.("destination", { lat: ll.lat, lon: ll.lng });
            },
          }}
        />
      )}
    </MapContainer>
  );
}
