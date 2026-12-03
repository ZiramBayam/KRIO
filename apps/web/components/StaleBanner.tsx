"use client";

import { Clock } from "lucide-react";
import type { Device } from "@/lib/api";
import { staleSince } from "@/lib/format";

export function StaleBanner({ device, now }: { device: Device; now?: number }) {
  const since = staleSince(device, now);
  return (
    <div className="note-box is-warning stale-banner" role="status">
      <div className="stale-banner-body">
        <Clock size={18} className="stale-banner-icon" aria-hidden="true" />
        <div>
          <b>Koneksi terputus {since}</b>
          <span>Angka di bawah adalah data terakhir, bukan kondisi sekarang.</span>
        </div>
      </div>
    </div>
  );
}
