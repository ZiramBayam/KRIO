"use client";

import L from "leaflet";
import { useEffect, useState } from "react";
import type { Device } from "@/lib/api";
import { deviceStatus, isStale } from "@/lib/format";

export const OSM_TILE_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
export const OSM_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> contributors';

// Indonesia default center when bounds are not yet fitted.
export const DEFAULT_CENTER: [number, number] = [-7.7956, 110.3695];

export function hasLocation(d: Device): d is Device & { lat: number; lon: number } {
  return typeof d.lat === "number" && Number.isFinite(d.lat) && typeof d.lon === "number" && Number.isFinite(d.lon);
}

const BUILDING_SVG =
  '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.5 14V5.5L8 2l5.5 3.5V14"/><path d="M5.5 14V9.5h5V14"/><path d="M6 6.5h4"/></svg>';

/**
 * Custom HTML/CSS Leaflet DivIcon — avoids bundler issues with Leaflet's default PNG markers.
 * Cellular devices render as colored circles; LoRa devices render as rounded squares with a building glyph.
 * Stale devices render gray regardless of their last known temperature.
 */
export function buildDeviceIcon(d: Device, focused = false): L.DivIcon {
  const stale = isStale(d);
  const status = stale ? "offline" : deviceStatus(d);
  const shape = d.link_type === "lora" ? "is-lora" : "is-cellular";
  const focusClass = focused ? " is-focused" : "";
  const staleClass = stale ? " is-stale" : "";
  const inner = d.link_type === "lora" ? BUILDING_SVG : '<span class="krio-pin-core"></span>';

  return L.divIcon({
    className: "krio-map-pin-host",
    html: `<span class="krio-map-pin ${shape} is-${status}${staleClass}${focusClass}">${inner}</span>`,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
    popupAnchor: [0, -14],
  });
}

/**
 * Keep mobile page scrolling smooth: on touch / coarse-pointer devices, dragging
 * starts disabled until the user explicitly taps "Aktifkan peta".
 */
export function useCoarsePointer(): boolean {
  const [coarse, setCoarse] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(pointer: coarse)");
    const update = () => setCoarse(mq.matches);
    update();
    mq.addEventListener?.("change", update);
    return () => mq.removeEventListener?.("change", update);
  }, []);

  return coarse;
}
