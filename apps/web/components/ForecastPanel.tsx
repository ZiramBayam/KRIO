"use client";

import { api, type Forecast } from "@/lib/api";
import { clock, temp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";
import { Icon } from "./Icon";

type Point = { x: number; temp_c: number | null; buffered?: boolean; f30?: number | null; f60?: number | null };

/** Forecasts for one device issued since `fromMs`, refreshed with the chart. */
export function useForecasts(deviceId: string | undefined, fromMs: number | null) {
  return usePoll(() => {
    if (!deviceId || fromMs == null) return Promise.resolve<Forecast[]>([]);
    const q = new URLSearchParams({ device_id: deviceId, from: new Date(fromMs).toISOString() });
    return api<Forecast[]>(`/forecasts?${q}`);
  }, 10000, [deviceId, fromMs == null ? null : Math.floor(fromMs / 60000)]);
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

/** The newest 30 and 60 minute forecasts, compared with the product's safe range. */
export function ForecastFacts({ rows, min, max }: { rows: Forecast[] | null | undefined; min: number | null; max: number | null }) {
  const f30 = rows ? latest(rows, 30) : undefined;
  const f60 = rows ? latest(rows, 60) : undefined;
  if (!f30 && !f60) {
    return (
      <div className="note"><Icon name="clock" size={16} />
        <div><b>Prediksi belum tersedia</b>Prediksi muncul setelah perangkat dalam pengiriman aktif mengirim data baru.</div>
      </div>
    );
  }
  const outside = (v: number) => (max != null && v > max) || (min != null && v < min);
  const breach = [f30, f60].find((f) => f && outside(f.predicted_c));
  return (
    <div className="forecast-facts">
      <div className="stat-row">
        {[f30, f60].map((f) => f && (
          <div className="fact" key={f.horizon_min}>
            <div className="fact-label"><Icon name="thermo" size={14} />Prediksi {f.horizon_min} menit</div>
            <div className={`fact-value num${outside(f.predicted_c) ? " forecast-out" : ""}`}>{temp(f.predicted_c)}</div>
            <div className="muted">untuk pukul {clock(f.target_ts).slice(0, 5)}</div>
          </div>
        ))}
      </div>
      <p className={`note ${breach ? "note-error" : "note-info"}`} role="status">
        {breach
          ? <span><b>Diperkirakan keluar dari rentang aman sekitar {clock(breach.target_ts).slice(0, 5)}</b>Periksa pendingin sebelum suhu benar-benar melewati batas.</span>
          : <span><b>Suhu diperkirakan tetap dalam rentang aman</b>Perkiraan model prediksi suhu untuk satu jam ke depan.</span>}
      </p>
    </div>
  );
}

/** Legend for the measured line and the two dashed forecast lines. */
export function ForecastLegend() {
  return (
    <div className="forecast-legend" aria-hidden="true">
      <span><i />Suhu terukur</span>
      <span><i className="f30" />Prediksi 30 menit</span>
      <span><i className="f60" />Prediksi 60 menit</span>
    </div>
  );
}
