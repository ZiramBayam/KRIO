"use client";

import { Info, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

export interface MapAttributionProps {
  /** Lift above bottom overlay caption (e.g., inside RouteLocationPicker). */
  lifted?: boolean;
}

/**
 * Compact, theme-aware circular "i" attribution button for Leaflet + OpenStreetMap.
 * Keeps map corners clean while preserving full OSM/Leaflet credit on click.
 */
export function MapAttribution({ lifted = false }: MapAttributionProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: PointerEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <div
      ref={rootRef}
      className={`krio-map-attrib${lifted ? " is-lifted" : ""}`}
      onClick={(e) => e.stopPropagation()}
      onMouseDown={(e) => e.stopPropagation()}
      onTouchStart={(e) => e.stopPropagation()}
    >
      {open && (
        <div
          className="krio-map-attrib-popover"
          role="dialog"
          aria-label="Informasi sumber peta"
        >
          <span className="krio-map-attrib-text">
            <a href="https://leafletjs.com" target="_blank" rel="noopener noreferrer">
              Leaflet
            </a>
            <span className="krio-map-attrib-sep" aria-hidden="true">
              |
            </span>
            <span>
              &copy;{" "}
              <a
                href="https://www.openstreetmap.org/copyright"
                target="_blank"
                rel="noopener noreferrer"
              >
                OpenStreetMap
              </a>{" "}
              contributors
            </span>
          </span>
          <button
            type="button"
            className="krio-map-attrib-close"
            onClick={() => setOpen(false)}
            aria-label="Tutup informasi peta"
          >
            <X size={12} aria-hidden="true" />
          </button>
        </div>
      )}

      <button
        type="button"
        className={`krio-map-attrib-btn${open ? " is-active" : ""}`}
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-label="Informasi atribusi peta"
        title="Informasi sumber peta"
      >
        <Info size={14} aria-hidden="true" />
      </button>
    </div>
  );
}
