"use client";

import dynamic from "next/dynamic";
import type { DeviceMiniMapProps } from "./DeviceMiniMapInner";

const DeviceMiniMapInner = dynamic(() => import("./DeviceMiniMapInner"), {
  ssr: false,
  loading: () => (
    <section className="surface-card is-stack" aria-busy="true" aria-label="Memuat peta lokasi">
      <div className="skeleton-line" style={{ width: "30%" }} />
      <div className="krio-map-skeleton is-mini" />
    </section>
  ),
});

export function DeviceMiniMap(props: DeviceMiniMapProps) {
  return <DeviceMiniMapInner {...props} />;
}
