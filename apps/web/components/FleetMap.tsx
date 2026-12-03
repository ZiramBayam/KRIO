"use client";

import dynamic from "next/dynamic";
import type { FleetMapProps } from "./FleetMapInner";

const FleetMapInner = dynamic(() => import("./FleetMapInner"), {
  ssr: false,
  loading: () => (
    <div className="krio-map-skeleton" role="status" aria-label="Memuat peta armada">
      <div className="skeleton-line" style={{ width: "36%" }} />
      <div className="skeleton-line" style={{ width: "64%" }} />
    </div>
  ),
});

export function FleetMap(props: FleetMapProps) {
  return <FleetMapInner {...props} />;
}
