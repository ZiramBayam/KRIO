import type { Alert, Device, Shipment } from "./api";

export type Status = "safe" | "warning" | "critical" | "offline";

export const STATUS: Record<Status, { icon: string; label: string; hint: string }> = {
  safe: { icon: "●", label: "Aman", hint: "Suhu berada di dalam rentang produk." },
  warning: { icon: "▲", label: "Waspada", hint: "Suhu kurang dari 0,5 °C dari batas produk." },
  critical: { icon: "✕", label: "Kritis", hint: "Suhu sudah keluar dari rentang produk." },
  offline: { icon: "○", label: "Offline", hint: "Perangkat berhenti mengirim data." },
};

// Samakan dengan offline_after() di services/alerting/rules.py (10 menit seluler, 20 menit LoRa).
export const OFFLINE_AFTER_MS = {
  cellular: 10 * 60_000,
  lora: 20 * 60_000,
} as const;

// Samakan dengan konstanta FRESH di services/api/forecasts.py (25 menit).
export const FORECAST_FRESH_MS = 25 * 60_000;

export function staleThresholdMs(linkType: Device["link_type"] | undefined): number {
  return linkType === "lora" ? OFFLINE_AFTER_MS.lora : OFFLINE_AFTER_MS.cellular;
}

/**
 * Menentukan apakah data perangkat sudah basi atau koneksi terputus.
 * Selama simulasi, `d.status` dari API sudah memperhitungkan `time_scale`,
 * sehingga status dari API diutamakan dan umur `reading_at` dipakai sebagai cadangan.
 */
export function isStale(d: Device, now = Date.now()): boolean {
  if (d.status === "offline") return true;
  if (!d.reading_at) return true;
  const readingMs = Date.parse(d.reading_at);
  if (!Number.isFinite(readingMs)) return true;
  return now - readingMs > staleThresholdMs(d.link_type);
}

export function staleSince(d: Device, now = Date.now()): string {
  const ts = d.reading_at ?? d.last_seen_at;
  if (!ts) return "karena belum pernah mengirim data";
  return `sejak ${clock(ts).slice(0, 5)} (${ago(ts, now)})`;
}

export function findDataGaps(
  points: ReadonlyArray<{ x: number }>,
  thresholdMs: number,
): Array<[number, number]> {
  if (points.length < 2 || thresholdMs <= 0) return [];
  const gaps: Array<[number, number]> = [];
  for (let i = 1; i < points.length; i += 1) {
    const prev = points[i - 1].x;
    const curr = points[i].x;
    if (curr - prev > thresholdMs) {
      gaps.push([prev, curr]);
    }
  }
  return gaps;
}

export function deviceStatus(d: Device, now = Date.now()): Status {
  if (isStale(d, now)) return "offline";
  if (d.temp_c == null || d.temp_min_c == null || d.temp_max_c == null) return "safe";
  if (d.temp_c > d.temp_max_c || d.temp_c < d.temp_min_c) return "critical";
  if (d.temp_c > d.temp_max_c - 0.5 || d.temp_c < d.temp_min_c + 0.5) return "warning";
  return "safe";
}

export function alertStatus(a: Alert): Status {
  const k = a.kind.toUpperCase();
  if (k === "DEVICE_OFFLINE" || k === "OFFLINE") return "offline";
  return a.severity === "critical" ? "critical" : "warning";
}

export const KIND_LABEL: Record<string, string> = {
  KEGAGALAN_PENDINGIN: "Suhu sudah melewati batas",
  DEVICE_OFFLINE: "Boks berhenti mengirim data",
  PINTU_DIBUKA: "Pintu boks terbuka sebentar",
  PREDICTED_EXCURSION: "Suhu diperkirakan melewati batas",
  excursion: "Suhu sudah melewati batas",
  offline: "Boks berhenti mengirim data",
  door_open: "Pintu boks terbuka sebentar",
  forecast_breach: "Suhu diperkirakan melewati batas",
  battery_low: "Baterai perangkat",
};

const time = new Intl.DateTimeFormat("id-ID", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const shortTime = new Intl.DateTimeFormat("id-ID", { hour: "2-digit", minute: "2-digit" });
const dateTime = new Intl.DateTimeFormat("id-ID", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});

export const clock = (iso: string | Date) => time.format(new Date(iso));
export const clockShort = (iso: string | Date) => shortTime.format(new Date(iso));
export const stamp = (iso: string | Date) => dateTime.format(new Date(iso));

export function ago(iso: string | null, now = Date.now()) {
  if (!iso) return "Belum pernah mengirim";
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s} detik lalu`;
  if (s < 3600) return `${Math.floor(s / 60)} menit lalu`;
  if (s < 86400) return `${Math.floor(s / 3600)} jam lalu`;
  return `${Math.floor(s / 86400)} hari lalu`;
}

export const numId = (v: number, digits = 1) => v.toFixed(digits).replace(".", ",");
export const temp = (v: number | null, digits = 1) => (v == null ? "Tidak ada" : `${numId(v, digits)} °C`);
export const link = (l: Device["link_type"]) => (l === "lora" ? "LoRa" : "Seluler");
export const linkLong = (l: Device["link_type"]) => (l === "lora" ? "Koneksi radio jarak jauh (LoRa)" : "Koneksi seluler aktif");

export function batteryPct(battV: number | null): number | null {
  if (battV == null) return null;
  const pct = Math.round(((battV - 3.3) / (4.2 - 3.3)) * 100);
  return Math.max(0, Math.min(100, pct));
}

export function signalText(rssi: number | null): string {
  if (rssi == null) return "Sinyal tidak terbaca";
  if (rssi > -70) return "Sinyal sangat kuat";
  if (rssi > -85) return "Sinyal kuat";
  if (rssi > -100) return "Sinyal cukup";
  return "Sinyal lemah";
}

export function simClock(seconds: number) {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${String(m).padStart(2, "0")}.${String(s).padStart(2, "0")}`;
}

export const SHIPMENT_STATUS_LABEL: Record<string, string> = {
  active: "Aktif",
  completed: "Selesai",
  aborted: "Dibatalkan",
};

export function lifecycleLabel(s: Shipment): string {
  return SHIPMENT_STATUS_LABEL[s.status.toLowerCase()] ?? s.status;
}

export function conditionStatus(
  s: Shipment,
  ctx: { alerts: Alert[]; device?: Device },
  now = Date.now(),
): Status | null {
  if (!isActiveShipment(s)) return null;
  const activeAlerts = ctx.alerts.filter(
    (a) => a.resolved_at == null && a.shipment_id === s.id,
  );
  if (activeAlerts.some((a) => a.severity === "critical")) return "critical";
  if (activeAlerts.some((a) => a.severity === "warning")) return "warning";
  if (ctx.device && isStale(ctx.device, now)) return "offline";
  return "safe";
}

export function isActiveShipment(s: Shipment) {
  return s.status === "active";
}
