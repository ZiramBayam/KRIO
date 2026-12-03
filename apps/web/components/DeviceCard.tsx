import { Battery, Clock, Signal } from "lucide-react";
import Link from "next/link";
import type { Device } from "@/lib/api";
import { ago, deviceStatus, isStale, link, temp } from "@/lib/format";
import { SignalBars } from "./SignalBars";
import { StatusBadge } from "./StatusBadge";

export function DeviceCard({ device, now }: { device: Device; now: number }) {
  const stale = isStale(device, now);
  const status = deviceStatus(device, now);
  const lastAt = device.reading_at ?? device.last_seen_at;
  return (
    <Link
      href={`/devices/?id=${device.id}`}
      className={`surface-card is-stack${stale ? " is-device-stale" : ""}`}
      style={{
        borderColor: status === "critical" ? "rgba(240, 108, 100, 0.45)" : undefined,
        transition: "transform 0.18s ease, border-color 0.18s ease",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
        <StatusBadge status={status} />
        <div className="shipment-badge-row">
          {stale && <span className="chip">Data lama</span>}
          <span className="chip num">{device.device_id}</span>
        </div>
      </div>

      <div>
        <div
          className={`num${stale ? " is-stale-temp" : ""}`}
          style={{ fontSize: 34, fontWeight: 800, letterSpacing: "-0.04em", lineHeight: 1.05 }}
        >
          {temp(device.temp_c)}
        </div>
        <div className="muted" style={{ fontSize: 12.5, marginTop: 6 }}>
          {stale
            ? `Terakhir ${ago(lastAt, now)}`
            : device.temp_min_c != null
              ? `Rentang produk ${device.temp_min_c} hingga ${device.temp_max_c} °C`
              : "Belum ada pengiriman aktif"}
        </div>
      </div>

      <div className="stat-row">
        <div className="fact-box">
          <div className="fact-label">
            <Clock size={13} />
            <span>Terakhir</span>
          </div>
          <div className="fact-value" style={{ fontSize: 13 }}>
            {ago(lastAt, now)}
          </div>
        </div>
        <div className="fact-box">
          <div className="fact-label">
            <Battery size={13} />
            <span>Baterai</span>
          </div>
          <div className="fact-value num" style={{ fontSize: 13 }}>
            {device.batt_v != null ? `${device.batt_v.toFixed(2).replace(".", ",")} V` : "Tidak ada"}
          </div>
        </div>
        <div className="fact-box">
          <div className="fact-label">
            <Signal size={13} />
            <span>Jaringan</span>
          </div>
          <div className="fact-value" style={{ fontSize: 13, display: "flex", alignItems: "center", justifyContent: "space-between", gap: 6 }}>
            {stale ? (
              <SignalBars rssi={device.rssi} offline />
            ) : (
              <>
                <span>{link(device.link_type)}</span>
                <SignalBars rssi={device.rssi} />
              </>
            )}
          </div>
        </div>
      </div>

      <div style={{ paddingTop: 10, borderTop: "1px solid var(--border-subtle)" }}>
        <h3 style={{ fontSize: 15, fontWeight: 700 }}>{device.label}</h3>
        <p className="muted" style={{ fontSize: 12.5, marginTop: 3 }}>
          Buka grafik suhu dan riwayat peringatan perangkat ini.
        </p>
      </div>
    </Link>
  );
}
