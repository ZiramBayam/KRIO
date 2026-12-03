"use client";

import { Clock, Thermometer } from "lucide-react";
import { api, type Forecast } from "@/lib/api";
import { clock, FORECAST_FRESH_MS, temp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";

type Point = { x: number; temp_c: number | null; buffered?: boolean; f30?: number | null; f60?: number | null };

const MAX_FORECAST_SPAN_MS = 7 * 24 * 3600_000 - 60_000;

/** Forecasts for one device issued since `fromMs`, refreshed with the chart. */
export function useForecasts(deviceId: string | undefined, fromMs: number | null) {
  return usePoll(
    () => {
      if (!deviceId || fromMs == null) return Promise.resolve<Forecast[]>([]);
      const now = Date.now();
      const clampedFrom = Math.min(now - 60_000, Math.max(fromMs, now - MAX_FORECAST_SPAN_MS));
      const q = new URLSearchParams({
        device_id: deviceId,
        from: new Date(clampedFrom).toISOString(),
        to: new Date(now).toISOString(),
      });
      return api<Forecast[]>(`/forecasts?${q}`);
    },
    10000,
    [deviceId, fromMs == null ? null : Math.floor(fromMs / 60000)],
  );
}

/** Hanya mengembalikan prediksi dengan issued_at dalam batas segar (25 menit, FRESH di services/api/forecasts.py). */
export function freshForecasts(rows: Forecast[] | null | undefined, now = Date.now()): Forecast[] {
  if (!rows?.length) return [];
  return rows.filter((r) => {
    const issued = Date.parse(r.issued_at);
    return Number.isFinite(issued) && now - issued <= FORECAST_FRESH_MS;
  });
}

/** Adds forecast values to chart points, each placed at its target time. */
export function withForecasts(points: Point[], rows: Forecast[] | null | undefined): Point[] {
  if (!rows?.length || points.length === 0) return points;
  const byX = new Map<number, Point>(points.map((p) => [p.x, { ...p }]));
  for (const row of rows) {
    const x = new Date(row.target_ts).getTime();
    const point = byX.get(x) ?? { x, temp_c: null };
    point[row.horizon_min === 30 ? "f30" : "f60"] = row.predicted_c;
    byX.set(x, point);
  }
  return [...byX.values()].sort((a, b) => a.x - b.x);
}

function latest(rows: Forecast[], horizon: 30 | 60) {
  return rows.filter((r) => r.horizon_min === horizon).at(-1);
}

function latestIssuedAt(rows: Forecast[] | null | undefined): string | null {
  if (!rows?.length) return null;
  let newest: string | null = null;
  let newestMs = -Infinity;
  for (const r of rows) {
    const ms = Date.parse(r.issued_at);
    if (Number.isFinite(ms) && ms > newestMs) {
      newestMs = ms;
      newest = r.issued_at;
    }
  }
  return newest;
}

/** The newest 30 and 60 minute forecasts, compared with the product's safe range. */
export function ForecastFacts({
  rows,
  min,
  max,
  stale = false,
  now = Date.now(),
}: {
  rows: Forecast[] | null | undefined;
  min: number | null;
  max: number | null;
  stale?: boolean;
  now?: number;
}) {
  const lastIssued = latestIssuedAt(rows);

  if (stale) {
    return (
      <div className="forecast-paused">
        <div className="note-box" role="status">
          <div style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
            <Clock size={16} style={{ marginTop: 2, flexShrink: 0 }} aria-hidden="true" />
            <div>
              <b>Prediksi dijeda sampai perangkat mengirim data lagi.</b>
              <span>Prediksi baru akan dihitung otomatis begitu koneksi kembali tersambung.</span>
            </div>
          </div>
        </div>
        {lastIssued && (
          <p className="muted" style={{ fontSize: 12, margin: 0 }}>
            Prediksi terakhir pukul {clock(lastIssued).slice(0, 5)} (sudah usang)
          </p>
        )}
      </div>
    );
  }

  const fresh = freshForecasts(rows, now);
  const f30 = latest(fresh, 30);
  const f60 = latest(fresh, 60);

  if (!f30 && !f60) {
    return (
      <div className="forecast-paused">
        <div className="note-box" role="status">
          <div style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
            <Clock size={16} style={{ marginTop: 2, flexShrink: 0 }} aria-hidden="true" />
            <div>
              <b>Prediksi belum tersedia</b>
              <span>Prediksi muncul setelah perangkat dalam pengiriman aktif mengirim data baru.</span>
            </div>
          </div>
        </div>
        {lastIssued && (
          <p className="muted" style={{ fontSize: 12, margin: 0 }}>
            Prediksi terakhir pukul {clock(lastIssued).slice(0, 5)} (sudah usang)
          </p>
        )}
      </div>
    );
  }

  const outside = (v: number) => (max != null && v > max) || (min != null && v < min);
  const breach = [f30, f60].find((f) => f && outside(f.predicted_c));

  return (
    <div style={{ display: "grid", gap: 12 }}>
      <div className="stat-row-2">
        {[f30, f60].map(
          (f) =>
            f && (
              <div className="fact-box" key={f.horizon_min}>
                <div className="fact-label">
                  <Thermometer size={14} />
                  <span>Prediksi {f.horizon_min} menit</span>
                </div>
                <div
                  className="fact-value num"
                  style={{
                    fontSize: 22,
                    color: outside(f.predicted_c) ? "var(--color-critical)" : "var(--ink-primary)",
                  }}
                >
                  {temp(f.predicted_c)}
                </div>
                <div className="muted" style={{ fontSize: 12 }}>
                  Untuk pukul {clock(f.target_ts).slice(0, 5)}
                </div>
              </div>
            ),
        )}
      </div>
      <p className="muted" style={{ fontSize: 12, margin: 0 }}>
        Perkiraan, bukan jaminan.
      </p>
      <div className={`note-box ${breach ? "is-error" : "is-info"}`} role="status">
        {breach ? (
          <div>
            <b>Diperkirakan keluar dari rentang aman sekitar pukul {clock(breach.target_ts).slice(0, 5)}</b>
            <span>Periksa pendingin sebelum suhu benar-benar melewati batas.</span>
          </div>
        ) : (
          <div>
            <b>Suhu diperkirakan tetap dalam rentang aman</b>
            <span>Perkiraan suhu untuk satu jam ke depan berdasarkan data terbaru.</span>
          </div>
        )}
      </div>
    </div>
  );
}

export function ForecastLegend() {
  return (
    <div className="forecast-legend" aria-hidden="true">
      <span>
        <i />
        Suhu terukur
      </span>
      <span>
        <i className="f30" />
        Prediksi 30 menit
      </span>
      <span>
        <i className="f60" />
        Prediksi 60 menit
      </span>
    </div>
  );
}
