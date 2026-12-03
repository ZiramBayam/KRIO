"use client";

import L from "leaflet";
import { useEffect } from "react";
import { useMap } from "react-leaflet";

interface SafariGestureEvent extends UIEvent {
  scale: number;
  clientX: number;
  clientY: number;
}

interface InternalLeafletMap extends L.Map {
  _stop?: () => void;
  _moveStart?: (zoomChanged?: boolean, noMoveStart?: boolean) => L.Map;
  _move?: (
    center: L.LatLngExpression,
    zoom?: number,
    data?: { pinch?: boolean; round?: boolean },
    suppressEvent?: boolean,
  ) => L.Map;
  _moveEnd?: (zoomChanged?: boolean) => L.Map;
}

function clamp(val: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, val));
}

function touchDistance(t0: Touch, t1: Touch): number {
  const dx = t1.clientX - t0.clientX;
  const dy = t1.clientY - t0.clientY;
  return Math.hypot(dx, dy);
}

/**
 * 60 FPS GPU-transformed continuous pinch-to-zoom for Leaflet without tile blinking.
 *
 * Uses Leaflet's own continuous pinch pipeline (`_moveStart` -> `_move(..., { pinch: true })`
 * -> `_moveEnd`) so existing tiles scale smoothly via CSS `translate3d + scale` during the
 * gesture and crisp high-res tiles load & crossfade seamlessly once the gesture settles.
 *
 * Supports:
 * - Trackpad 2-finger pinch (`wheel` with `ctrlKey`/`metaKey`)
 * - Desktop `Ctrl/Cmd + Scroll`
 * - macOS Safari trackpad `gesturestart`/`gesturechange`/`gestureend`
 * - Mobile/tablet 2-finger touchscreen pinch even when 1-finger pan is scroll-locked
 */
export function MapZoomGestures({
  draggingEnabled,
  onScrollHint,
}: {
  draggingEnabled: boolean;
  onScrollHint?: () => void;
}) {
  const map = useMap();

  useEffect(() => {
    const internal = map as InternalLeafletMap;
    const container = map.getContainer();
    const minZoom = map.getMinZoom() ?? 2;
    const maxZoom = map.getMaxZoom() ?? 18;

    const hasInternalPipeline =
      typeof internal._moveStart === "function" &&
      typeof internal._move === "function" &&
      typeof internal._moveEnd === "function";

    const pointFromClient = (clientX: number, clientY: number) => {
      const rect = container.getBoundingClientRect();
      return L.point(clientX - rect.left, clientY - rect.top);
    };

    const computeCenterForAnchor = (anchorLatLng: L.LatLng, anchorPoint: L.Point, zoom: number) => {
      const centerPoint = map.getSize().divideBy(2);
      const delta = anchorPoint.subtract(centerPoint);
      return map.unproject(map.project(anchorLatLng, zoom).subtract(delta), zoom);
    };

    // --- Shared smooth wheel/trackpad pinch state ---
    let wheelActive = false;
    let wheelIdle = false;
    let currentZoom = map.getZoom();
    let targetZoom = currentZoom;
    let wheelAnchorPoint = map.getSize().divideBy(2);
    let wheelAnchorLatLng = map.getCenter();
    let wheelRafId: number | null = null;
    let wheelIdleTimer: number | null = null;
    let lastFrameTime = 0;

    const commitZoomFrame = (center: L.LatLng, zoom: number, isPinching: boolean) => {
      if (hasInternalPipeline) {
        internal._move!(
          center,
          zoom,
          isPinching ? { pinch: true, round: false } : undefined,
          false,
        );
      } else {
        map.setView(center, zoom, { animate: false });
      }
    };

    const finishWheelGesture = () => {
      if (wheelIdleTimer != null) {
        window.clearTimeout(wheelIdleTimer);
        wheelIdleTimer = null;
      }
      if (wheelRafId != null) {
        window.cancelAnimationFrame(wheelRafId);
        wheelRafId = null;
      }
      if (!wheelActive) return;

      const finalCenter = computeCenterForAnchor(wheelAnchorLatLng, wheelAnchorPoint, currentZoom);
      wheelActive = false;
      wheelIdle = false;

      if (hasInternalPipeline) {
        // Trigger GridLayer to switch to the crisp target tileZoom and fade in new tiles
        // without tearing down the visible scaled layer until new tiles are ready.
        internal._move!(finalCenter, currentZoom, undefined, false);
        internal._moveEnd!(true);
      } else {
        map.setView(finalCenter, currentZoom, { animate: false });
      }
    };

    const tickWheel = (now: number) => {
      wheelRafId = null;
      if (!wheelActive) return;

      const dt = lastFrameTime ? Math.min((now - lastFrameTime) / 1000, 0.05) : 0.016;
      lastFrameTime = now;

      const diff = targetZoom - currentZoom;
      if (Math.abs(diff) < 0.0018) {
        currentZoom = targetZoom;
      } else {
        // Frame-rate independent exponential smoothing: snappy 1:1 on trackpad, silky on mouse wheel
        const alpha = 1 - Math.exp(-dt * 20);
        currentZoom += diff * alpha;
      }

      const nextCenter = computeCenterForAnchor(wheelAnchorLatLng, wheelAnchorPoint, currentZoom);
      commitZoomFrame(nextCenter, currentZoom, true);

      if (Math.abs(targetZoom - currentZoom) >= 0.0018) {
        wheelRafId = window.requestAnimationFrame(tickWheel);
      } else if (wheelIdle) {
        finishWheelGesture();
      }
    };

    // 1. Trackpad pinch (wheel + ctrlKey/metaKey) & Desktop Ctrl/Cmd + Scroll
    const onWheel = (e: WheelEvent) => {
      if (e.ctrlKey || e.metaKey) {
        e.preventDefault();
        e.stopPropagation();

        // Distinguish continuous high-frequency trackpad pinch from discrete mouse wheel clicks
        const isPixelTrackpad = e.deltaMode === 0 && Math.abs(e.deltaY) < 42;
        const modeScale = e.deltaMode === 1 ? 24 : e.deltaMode === 2 ? 120 : 1;
        const normalized = e.deltaY * modeScale;
        const zoomDelta = isPixelTrackpad
          ? clamp(-normalized * 0.0115, -0.5, 0.5)
          : clamp(-normalized * 0.0045, -0.65, 0.65);

        if (Math.abs(zoomDelta) < 0.0005) return;

        const pt = pointFromClient(e.clientX, e.clientY);

        if (!wheelActive) {
          wheelActive = true;
          wheelIdle = false;
          internal._stop?.();
          currentZoom = map.getZoom();
          targetZoom = currentZoom;
          wheelAnchorPoint = pt;
          wheelAnchorLatLng = map.containerPointToLatLng(pt);
          lastFrameTime = 0;
          internal._moveStart?.(true, false);
        } else {
          // Re-anchor smoothly if cursor moved across the map during a pinch
          if (pt.distanceTo(wheelAnchorPoint) > 2) {
            wheelAnchorLatLng = map.containerPointToLatLng(pt);
            wheelAnchorPoint = pt;
          }
          wheelIdle = false;
        }

        targetZoom = clamp(targetZoom + zoomDelta, minZoom, maxZoom);

        if (wheelRafId == null) {
          wheelRafId = window.requestAnimationFrame(tickWheel);
        }

        if (wheelIdleTimer != null) window.clearTimeout(wheelIdleTimer);
        wheelIdleTimer = window.setTimeout(() => {
          wheelIdleTimer = null;
          wheelIdle = true;
          if (wheelRafId == null) {
            finishWheelGesture();
          }
        }, 145);
        return;
      }

      // Normal wheel scroll: let page scroll freely without trapping the user
      onScrollHint?.();
    };

    // 2. macOS Safari native trackpad gesture events (continuous 1:1 GPU scale)
    let safariActive = false;
    let safariStartZoom = map.getZoom();
    let safariAnchorPoint = map.getSize().divideBy(2);
    let safariAnchorLatLng = map.getCenter();
    let safariZoom = safariStartZoom;
    let safariRafId: number | null = null;

    const onGestureStart = (raw: Event) => {
      const e = raw as SafariGestureEvent;
      e.preventDefault();
      if (wheelActive) finishWheelGesture();
      internal._stop?.();
      safariActive = true;
      safariStartZoom = map.getZoom();
      safariZoom = safariStartZoom;
      safariAnchorPoint = pointFromClient(e.clientX, e.clientY);
      safariAnchorLatLng = map.containerPointToLatLng(safariAnchorPoint);
      internal._moveStart?.(true, false);
    };

    const onGestureChange = (raw: Event) => {
      const e = raw as SafariGestureEvent;
      e.preventDefault();
      if (!safariActive || !Number.isFinite(e.scale) || e.scale <= 0) return;
      safariZoom = clamp(safariStartZoom + Math.log2(e.scale), minZoom, maxZoom);
      safariAnchorPoint = pointFromClient(e.clientX, e.clientY);

      if (safariRafId == null) {
        safariRafId = window.requestAnimationFrame(() => {
          safariRafId = null;
          if (!safariActive) return;
          const nextCenter = computeCenterForAnchor(safariAnchorLatLng, safariAnchorPoint, safariZoom);
          commitZoomFrame(nextCenter, safariZoom, true);
        });
      }
    };

    const onGestureEnd = (raw: Event) => {
      raw.preventDefault();
      if (!safariActive) return;
      safariActive = false;
      if (safariRafId != null) {
        window.cancelAnimationFrame(safariRafId);
        safariRafId = null;
      }
      const finalCenter = computeCenterForAnchor(safariAnchorLatLng, safariAnchorPoint, safariZoom);
      if (hasInternalPipeline) {
        internal._move!(finalCenter, safariZoom, undefined, false);
        internal._moveEnd!(true);
      } else {
        map.setView(finalCenter, safariZoom, { animate: false });
      }
    };

    // 3. Direct 2-finger touchscreen pinch when 1-finger drag is locked (1-finger scrolls page, 2-finger pinches map smoothly!)
    let pinchActive = false;
    let pinchMoved = false;
    let pinchStartDist = 0;
    let pinchStartZoom = map.getZoom();
    let pinchStartLatLng = map.getCenter();
    let pinchZoom = pinchStartZoom;
    let pinchMidPoint = map.getSize().divideBy(2);
    let pinchRafId: number | null = null;

    const onTouchStart = (e: TouchEvent) => {
      if (draggingEnabled) return;
      if (e.touches.length === 2) {
        const dist = touchDistance(e.touches[0], e.touches[1]);
        if (dist > 10) {
          if (wheelActive) finishWheelGesture();
          internal._stop?.();
          pinchActive = true;
          pinchMoved = false;
          pinchStartDist = dist;
          pinchStartZoom = map.getZoom();
          pinchZoom = pinchStartZoom;
          const midX = (e.touches[0].clientX + e.touches[1].clientX) / 2;
          const midY = (e.touches[0].clientY + e.touches[1].clientY) / 2;
          pinchMidPoint = pointFromClient(midX, midY);
          pinchStartLatLng = map.containerPointToLatLng(pinchMidPoint);
        }
      } else if (pinchActive) {
        onTouchEnd(e);
      }
    };

    const onTouchMove = (e: TouchEvent) => {
      if (draggingEnabled || !pinchActive || e.touches.length !== 2) return;
      const dist = touchDistance(e.touches[0], e.touches[1]);
      if (dist <= 10 || pinchStartDist <= 10) return;

      e.preventDefault();
      const midX = (e.touches[0].clientX + e.touches[1].clientX) / 2;
      const midY = (e.touches[0].clientY + e.touches[1].clientY) / 2;
      pinchMidPoint = pointFromClient(midX, midY);
      const scale = dist / pinchStartDist;
      pinchZoom = clamp(pinchStartZoom + Math.log2(scale), minZoom, maxZoom);

      if (!pinchMoved) {
        pinchMoved = true;
        internal._moveStart?.(true, false);
      }

      if (pinchRafId == null) {
        pinchRafId = window.requestAnimationFrame(() => {
          pinchRafId = null;
          if (!pinchActive) return;
          const nextCenter = computeCenterForAnchor(pinchStartLatLng, pinchMidPoint, pinchZoom);
          commitZoomFrame(nextCenter, pinchZoom, true);
        });
      }
    };

    const onTouchEnd = (e: TouchEvent) => {
      if (!pinchActive || e.touches.length >= 2) return;
      const hadMoved = pinchMoved;
      pinchActive = false;
      pinchMoved = false;
      if (pinchRafId != null) {
        window.cancelAnimationFrame(pinchRafId);
        pinchRafId = null;
      }
      if (!hadMoved) return;
      const finalCenter = computeCenterForAnchor(pinchStartLatLng, pinchMidPoint, pinchZoom);
      if (hasInternalPipeline) {
        internal._move!(finalCenter, pinchZoom, undefined, false);
        internal._moveEnd!(true);
      } else {
        map.setView(finalCenter, pinchZoom, { animate: false });
      }
    };

    container.addEventListener("wheel", onWheel, { passive: false });
    container.addEventListener("gesturestart", onGestureStart, { passive: false });
    container.addEventListener("gesturechange", onGestureChange, { passive: false });
    container.addEventListener("gestureend", onGestureEnd, { passive: false });
    container.addEventListener("touchstart", onTouchStart, { passive: true });
    container.addEventListener("touchmove", onTouchMove, { passive: false });
    container.addEventListener("touchend", onTouchEnd, { passive: true });
    container.addEventListener("touchcancel", onTouchEnd, { passive: true });

    return () => {
      if (wheelIdleTimer != null) window.clearTimeout(wheelIdleTimer);
      if (wheelRafId != null) window.cancelAnimationFrame(wheelRafId);
      if (safariRafId != null) window.cancelAnimationFrame(safariRafId);
      if (pinchRafId != null) window.cancelAnimationFrame(pinchRafId);
      container.removeEventListener("wheel", onWheel);
      container.removeEventListener("gesturestart", onGestureStart);
      container.removeEventListener("gesturechange", onGestureChange);
      container.removeEventListener("gestureend", onGestureEnd);
      container.removeEventListener("touchstart", onTouchStart);
      container.removeEventListener("touchmove", onTouchMove);
      container.removeEventListener("touchend", onTouchEnd);
      container.removeEventListener("touchcancel", onTouchEnd);
    };
  }, [map, draggingEnabled, onScrollHint]);

  return null;
}
