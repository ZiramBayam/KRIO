import type { Alert } from "./api";
import { clock, KIND_LABEL } from "./format";

/**
 * Penanda pesan KEGAGALAN_PENDINGIN yang berasal dari detektor anomali residual.
 * Harus tetap selaras dengan RESIDUAL_FAILURE_MARKER di services/alerting/rules.py.
 */
export const RESIDUAL_FAILURE_MARKER = "kegagalan pendingin terduga";

export type AlertCategory = "predicted" | "residual" | "threshold" | "door" | "offline" | "other";

export function isResidualFailure(alert: Alert): boolean {
  const kind = alert.kind.toUpperCase();
  return (
    kind === "KEGAGALAN_PENDINGIN" &&
    alert.message.toLowerCase().includes(RESIDUAL_FAILURE_MARKER)
  );
}

export function alertCategory(alert: Alert): AlertCategory {
  const kind = alert.kind.toUpperCase();
  if (kind === "PREDICTED_EXCURSION" || kind === "FORECAST_BREACH") return "predicted";
  if (kind === "KEGAGALAN_PENDINGIN") {
    return isResidualFailure(alert) ? "residual" : "threshold";
  }
  if (kind === "EXCURSION") return "threshold";
  if (kind === "PINTU_DIBUKA" || kind === "DOOR_OPEN") return "door";
  if (kind === "DEVICE_OFFLINE" || kind === "OFFLINE") return "offline";
  return "other";
}

export function alertTitle(alert: Alert): string {
  switch (alertCategory(alert)) {
    case "predicted":
      return "Suhu diperkirakan melewati batas";
    case "residual":
      return "Pendingin diduga bermasalah";
    case "threshold":
      return "Suhu sudah melewati batas";
    case "door":
      return "Pintu boks terbuka sebentar";
    case "offline":
      return "Boks berhenti mengirim data";
    default:
      return KIND_LABEL[alert.kind] ?? alert.kind;
  }
}

export function alertAdvice(alert: Alert): string | null {
  switch (alertCategory(alert)) {
    case "predicted":
      return "Hubungi sopir dan periksa pendingin sebelum suhu melewati batas.";
    case "threshold":
      return "Segera periksa boks dan pindahkan muatan bila perlu.";
    case "residual":
      return "Pendingin diduga rusak. Hubungi sopir sekarang.";
    case "door":
      return "Tidak perlu tindakan bila suhu kembali normal.";
    case "offline":
      return "Hubungi sopir untuk memeriksa perangkat dan sinyal.";
    default:
      return null;
  }
}

function formatTempValue(raw: string, digits = 1): string {
  const parsed = Number.parseFloat(raw.replace(",", "."));
  if (!Number.isFinite(parsed)) return raw.replace(".", ",");
  const rounded = Number(parsed.toFixed(digits));
  if (Number.isInteger(rounded)) return String(rounded);
  return String(rounded).replace(".", ",");
}

function stripDevicePrefix(message: string, deviceLabel?: string): string {
  let out = message.trim();
  if (deviceLabel) {
    const prefix = `${deviceLabel}:`;
    if (out.toLowerCase().startsWith(prefix.toLowerCase())) {
      out = out.slice(prefix.length).trim();
      return out;
    }
  }
  const genericPrefix = out.match(/^[^:]{1,48}:\s+(.+)$/);
  if (genericPrefix) {
    return genericPrefix[1].trim();
  }
  return out;
}

/** Menghapus penanda versi model teknis seperti "(lgbm-forecast-v1)". */
function stripModelVersion(message: string): string {
  return message
    .replace(/\s*\((?:lgbm|model|forecast)[a-z0-9._-]*\)/gi, "")
    .replace(/\s*\([a-z0-9_-]+-v\d+(?:\.\d+)*\)/gi, "")
    .replace(/\s{2,}/g, " ")
    .trim();
}

function capitalize(text: string): string {
  if (!text) return text;
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/**
 * Mengubah pesan teknis dari backend menjadi kalimat Bahasa Indonesia awam.
 * Parsing dilakukan secara defensif dengan fallback ke pesan bersih tanpa jargon
 * model agar informasi penting tidak pernah terbuang.
 */
export function plainMessage(alert: Alert, ctx: { deviceLabel?: string } = {}): string {
  const cleaned = stripModelVersion(stripDevicePrefix(alert.message, ctx.deviceLabel));
  const category = alertCategory(alert);

  if (category === "predicted") {
    if (alert.resolved_at && !alert.acked_by) return "Prediksi terbaru menunjukkan suhu aman.";
    const match = cleaned.match(
      /suhu\s+(-?\d+(?:[.,]\d+)?)\s*°?C\s+diprediksi\s+(-?\d+(?:[.,]\d+)?)\s*°?C\s+dalam\s+(\d+)\s+menit,\s*melewati\s+batas\s+(-?\d+(?:[.,]\d+)?)\s*°?C/i,
    );
    const predictedClock = alert.predicted_for ? clock(alert.predicted_for).slice(0, 5) : null;
    if (match) {
      const [, current, predicted, minutes, limit] = match;
      const base = `Pada pukul ${clock(alert.raised_at).slice(0, 5)}, suhu terukur ${formatTempValue(current)} °C dan diperkirakan ${formatTempValue(predicted, 2)} °C dalam ${minutes} menit. Batas aman ${formatTempValue(limit)} °C.`;
      return predictedClock
        ? `${base} Perkiraan melewati batas sekitar ${predictedClock}.`
        : base;
    }
    const fallback = capitalize(cleaned);
    if (predictedClock && !fallback.includes(predictedClock)) {
      const ended = fallback.endsWith(".") ? fallback : `${fallback}.`;
      return `${ended} Perkiraan melewati batas sekitar ${predictedClock}.`;
    }
    return fallback;
  }

  if (category === "threshold") {
    const match = cleaned.match(
      /suhu\s+(-?\d+(?:[.,]\d+)?)\s*°?C,\s*(\d+(?:[.,]\d+)?)\s*°?C\s+(di atas|di bawah)\s+batas\s+produk\s+(-?\d+(?:[.,]\d+)?)\s*°?C/i,
    );
    if (match) {
      const [, tempVal, devVal, dir, limitVal] = match;
      return `Suhu ${formatTempValue(tempVal)} °C, ${formatTempValue(devVal)} °C ${dir.toLowerCase()} batas aman ${formatTempValue(limitVal)} °C.`;
    }
  }

  if (category === "residual") {
    const match = cleaned.match(/selama\s+(\d+)\s+menit/i);
    if (match) {
      return `Suhu naik terus dan jauh di atas perkiraan selama sekitar ${match[1]} menit. Pendingin kemungkinan bermasalah.`;
    }
    return "Suhu naik terus dan jauh di atas perkiraan. Pendingin kemungkinan bermasalah.";
  }

  if (category === "door") {
    if (/pintu boks diduga dibuka/i.test(cleaned)) {
      return "Suhu naik sebentar lalu kembali normal. Pintu boks mungkin dibuka.";
    }
  }

  if (category === "offline") {
    const match = cleaned.match(/tidak mengirim(?:kan)?\s+(?:telemetri|data)\s+selama\s+(\d+)\s+menit/i);
    if (match) {
      return `Tidak ada data selama ${match[1]} menit.`;
    }
  }

  return capitalize(cleaned);
}
