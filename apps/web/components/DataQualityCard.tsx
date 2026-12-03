"use client";

import { Activity, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api, type PacketLoss, type Reading } from "@/lib/api";
import { numId } from "@/lib/format";

type DayEntry = {
  day: string;
  shortLabel: string;
  missing: number;
  isToday: boolean;
};

type QualitySnapshot = {
  days: DayEntry[];
  todayMissing: number;
  total24h: number;
  buffered24h: number;
  syncPct: number | null;
};

const SHORT_DAY = new Intl.DateTimeFormat("id-ID", { weekday: "short" });
const SHORT_DATE = new Intl.DateTimeFormat("id-ID", { day: "numeric", month: "short" });

/**
 * Susun 7 hari terakhir berbasis hari kalender lokal lalu konversi ke tanggal UTC
 * (`YYYY-MM-DD`) sesuai ekspektasi endpoint `/devices/{id}/packet-loss`.
 */
function lastSevenDays(): Array<{ day: string; shortLabel: string; isToday: boolean }> {
  const now = new Date();
  const list: Array<{ day: string; shortLabel: string; isToday: boolean }> = [];
  const seen = new Set<string>();

  for (let offset = 6; offset >= 0; offset -= 1) {
    // Gunakan tengah hari lokal agar tidak melompat tanggal saat dikonversi ke UTC.
    const localNoon = new Date(now.getFullYear(), now.getMonth(), now.getDate() - offset, 12, 0, 0);
    const utcDay = localNoon.toISOString().slice(0, 10);
    if (seen.has(utcDay)) continue;
    seen.add(utcDay);
    list.push({
      day: utcDay,
      shortLabel: offset === 0 ? "Hari ini" : SHORT_DAY.format(localNoon),
      isToday: offset === 0,
    });
  }
  return list;
}

export function DataQualityCard({ deviceId }: { deviceId: string }) {
  const cacheRef = useRef<Map<string, number>>(new Map());
  const [snapshot, setSnapshot] = useState<QualitySnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(
    async (forceRefresh = false) => {
      if (!deviceId) return;
      setLoading(true);
      setError(null);
      try {
        const daySpecs = lastSevenDays();
        const todayUtc = daySpecs[daySpecs.length - 1]?.day;

        const lossPromises = daySpecs.map(async (spec): Promise<DayEntry> => {
          const cacheKey = `${deviceId}:${spec.day}`;
          const canUseCache = !forceRefresh && spec.day !== todayUtc && cacheRef.current.has(cacheKey);
          if (canUseCache) {
            return {
              day: spec.day,
              shortLabel: spec.shortLabel,
              missing: cacheRef.current.get(cacheKey) ?? 0,
              isToday: spec.isToday,
            };
          }
          try {
            const res = await api<PacketLoss>(
              `/devices/${encodeURIComponent(deviceId)}/packet-loss?day=${encodeURIComponent(spec.day)}`,
            );
            const missing = Math.max(0, res.missing_packets ?? 0);
            cacheRef.current.set(cacheKey, missing);
            return {
              day: spec.day,
              shortLabel: spec.shortLabel,
              missing,
              isToday: spec.isToday,
            };
          } catch (err) {
            if (err instanceof ApiError && err.status === 422) {
              return {
                day: spec.day,
                shortLabel: spec.shortLabel,
                missing: 0,
                isToday: spec.isToday,
              };
            }
            throw err;
          }
        });

        const end = new Date();
        const start = new Date(end.getTime() - 24 * 3600_000);
        const readingsQuery = new URLSearchParams({
          device_id: deviceId,
          from: start.toISOString(),
          to: end.toISOString(),
          bucket: "5m",
        });

        const [days, readings24h] = await Promise.all([
          Promise.all(lossPromises),
          api<Reading[]>(`/readings?${readingsQuery}`),
        ]);

        let total24h = 0;
        let buffered24h = 0;
        for (const row of readings24h) {
          const count = Math.max(0, Number(row.count) || 0);
          total24h += count;
          if (row.buffered) buffered24h += count;
        }
        const todayMissing = days[days.length - 1]?.missing ?? 0;
        const syncPct = total24h > 0 ? (buffered24h / total24h) * 100 : null;

        setSnapshot({
          days,
          todayMissing,
          total24h,
          buffered24h,
          syncPct,
        });
      } catch (err) {
        setError(err instanceof Error ? err.message : "Kualitas data belum dapat dimuat.");
      } finally {
        setLoading(false);
      }
    },
    [deviceId],
  );

  useEffect(() => {
    load(false);
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") load(false);
    }, 60_000);
    return () => window.clearInterval(timer);
  }, [load]);

  const maxMissing = snapshot
    ? Math.max(1, ...snapshot.days.map((d) => d.missing))
    : 1;
  const total7dMissing = snapshot
    ? snapshot.days.reduce((acc, d) => acc + d.missing, 0)
    : 0;
  const emptyToday = snapshot != null && snapshot.total24h === 0 && snapshot.todayMissing === 0;

  return (
    <section className="surface-card is-stack" aria-labelledby="data-quality-heading">
      <div className="card-header" style={{ marginBottom: 0 }}>
        <div className="card-title-row">
          <h2 id="data-quality-heading" className="card-title">
            Kualitas data
          </h2>
          <span className="chip">7 hari terakhir</span>
        </div>
        <button
          type="button"
          className="btn-ghost is-sm"
          disabled={loading}
          onClick={() => load(true)}
          aria-label="Muat ulang kualitas data"
        >
          <RefreshCw size={13} className={loading ? "spin" : undefined} aria-hidden="true" />
          <span>Perbarui</span>
        </button>
      </div>

      {error && (
        <div className="note-box is-error" role="alert">
          <div>
            <b>Kualitas data belum dapat dimuat</b>
            <span>{error}</span>
          </div>
          <button type="button" className="btn-ghost is-sm" onClick={() => load(true)}>
            Coba lagi
          </button>
        </div>
      )}

      {!snapshot && !error && <div className="skeleton-line" aria-label="Memuat kualitas data" />}

      {snapshot && (
        <>
          {emptyToday ? (
            <div className="note-box" role="status">
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <Activity size={16} aria-hidden="true" />
                <span>Belum ada data hari ini</span>
              </div>
            </div>
          ) : (
            <div className="stat-row-2">
              <div className="fact-box">
                <div className="fact-label">Paket tidak diterima hari ini</div>
                <div className="fact-value num" style={{ fontSize: 22 }}>
                  {snapshot.todayMissing} paket tidak diterima hari ini
                </div>
                <div className="muted" style={{ fontSize: 12 }}>
                  Total 7 hari: {total7dMissing} paket
                </div>
              </div>

              <div className="fact-box">
                <div className="fact-label">Data lewat sinkronisasi (24 jam)</div>
                <div className="fact-value num" style={{ fontSize: 22 }}>
                  {snapshot.syncPct === null ? "0,0%" : `${numId(snapshot.syncPct, 1)}%`}
                </div>
                <div className="muted" style={{ fontSize: 12 }}>
                  {snapshot.buffered24h} dari {snapshot.total24h} pembacaan tiba setelah koneksi pulih
                </div>
              </div>
            </div>
          )}

          <div className="dq-bars-card">
            <div className="dq-bars-head">
              <span className="fact-label">Paket hilang per hari (7 hari)</span>
              <span className="muted num" style={{ fontSize: 12 }}>
                Maks {Math.max(0, ...snapshot.days.map((d) => d.missing))} paket/hari
              </span>
            </div>
            <div className="dq-bars" role="list" aria-label="Grafik batang paket hilang 7 hari">
              {snapshot.days.map((entry) => {
                const heightPct =
                  entry.missing === 0 ? 6 : Math.max(14, Math.round((entry.missing / maxMissing) * 100));
                const fullDate = SHORT_DATE.format(new Date(`${entry.day}T12:00:00Z`));
                return (
                  <div
                    key={entry.day}
                    className={`dq-bar-col${entry.isToday ? " is-today" : ""}`}
                    role="listitem"
                    title={`${fullDate}: ${entry.missing} paket tidak diterima`}
                  >
                    <span className="dq-bar-count num">{entry.missing}</span>
                    <div className="dq-bar-track">
                      <div
                        className={`dq-bar-fill${entry.missing > 0 ? " has-loss" : ""}`}
                        style={{ height: `${heightPct}%` }}
                      />
                    </div>
                    <span className="dq-bar-day">{entry.shortLabel}</span>
                  </div>
                );
              })}
            </div>
          </div>

          <p className="muted" style={{ fontSize: 12.5, lineHeight: 1.5, margin: 0 }}>
            Paket hilang adalah pembacaan yang tidak sampai ke server. Data yang datang terlambat tetap dimasukkan sesuai waktu pengukurannya.
          </p>
        </>
      )}
    </section>
  );
}
