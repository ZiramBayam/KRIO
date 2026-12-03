"use client";

import { ArrowLeft, ChevronRight } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AlertBadge } from "@/components/AlertBadge";
import { AppShell } from "@/components/AppShell";
import { ForecastFacts, ForecastLegend, useForecasts, withForecasts } from "@/components/ForecastPanel";
import { SegmentedControl } from "@/components/SegmentedControl";
import { SignalBars } from "@/components/SignalBars";
import { StatusBadge } from "@/components/StatusBadge";
import { TempChart } from "@/components/TempChart";
import { api, type Alert, type Device, type Reading } from "@/lib/api";
import { ago, clock, deviceStatus, KIND_LABEL, link, numId, stamp, temp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";

const RANGES = { "1h": { hours: 1, bucket: "1m" }, "24h": { hours: 24, bucket: "5m" } } as const;
const RANGE_OPTIONS = [
  { value: "1h" as const, label: "1 jam" },
  { value: "24h" as const, label: "24 jam" },
] as const;

function Detail() {
  const id = useSearchParams().get("id") ?? "";
  const [range, setRange] = useState<keyof typeof RANGES>("1h");

  const device = usePoll(() => api<Device>(`/devices/${id}`), 10000, [id]);
  const readings = usePoll(
    () => {
      if (!id) return Promise.resolve<Reading[]>([]);
      const end = new Date();
      const start = new Date(end.getTime() - RANGES[range].hours * 3600_000);
      const q = new URLSearchParams({
        device_id: id,
        from: start.toISOString(),
        to: end.toISOString(),
        bucket: RANGES[range].bucket,
      });
      return api<Reading[]>(`/readings?${q}`);
    },
    10000,
    [id, range],
  );
  const alerts = usePoll(() => api<Alert[]>("/alerts?status=all"), 10000);
  const forecasts = useForecasts(id, Date.now() - RANGES[range].hours * 3600_000);

  const d = device.data;
  const measured = (readings.data ?? []).map((r) => ({
    x: new Date(r.ts).getTime(),
    temp_c: r.temp_c,
    buffered: r.buffered,
  }));
  const points = withForecasts(measured, forecasts.data);
  const mine = (alerts.data ?? []).filter((a) => a.device_id === id).slice(0, 8);

  return (
    <>
      <div className="subpage-head">
        <div>
          <Link href="/dashboard/" className="back-link">
            <ArrowLeft size={15} />
            <span>Kembali ke dasbor armada</span>
          </Link>
          <h1 className="page-title">{d?.label ?? "Memuat perangkat"}</h1>
          <p className="page-subtitle">
            {d
              ? `Kode ${d.device_id} lewat jaringan ${link(d.link_type)}, data terakhir ${ago(d.last_seen_at)}.`
              : "Mengambil data perangkat..."}
          </p>
        </div>
        {d && <StatusBadge status={deviceStatus(d)} />}
      </div>

      {device.error && (
        <div className="note-box is-error" role="alert">
          <div>
            <b>Perangkat tidak ditemukan</b>
            <span>{device.error}</span>
          </div>
        </div>
      )}

      <div className="stat-row">
        <div className="surface-card kpi-stat-card">
          <span className="fact-label">Suhu terakhir</span>
          <div className="kpi-stat-value num">{temp(d?.temp_c ?? null)}</div>
          <p className="kpi-stat-desc">Diukur pukul {d?.reading_at ? clock(d.reading_at) : "belum ada"}.</p>
        </div>

        <div className="surface-card kpi-stat-card">
          <div className="kpi-stat-head">
            <span className="fact-label">Baterai dan sinyal</span>
            <SignalBars rssi={d?.rssi ?? null} />
          </div>
          <div className="kpi-stat-value num">{d?.batt_v != null ? `${numId(d.batt_v, 2)} V` : "Tidak ada"}</div>
          <p className="kpi-stat-desc">Di bawah 3,4 V perangkat perlu diisi ulang.</p>
        </div>

        <div className="surface-card kpi-stat-card">
          <span className="fact-label">Kelembapan udara</span>
          <div className="kpi-stat-value num">{d?.rh_pct != null ? `${Math.round(d.rh_pct)}%` : "Tidak ada"}</div>
          <p className="kpi-stat-desc">Dibaca bersama suhu pada setiap pengiriman data.</p>
        </div>
      </div>

      <section className="surface-card is-stack">
        <div className="card-header" style={{ marginBottom: 0, flexWrap: "wrap" }}>
          <div style={{ minWidth: 0 }}>
            <h2 className="card-title">Grafik suhu</h2>
            <p className="muted" style={{ fontSize: 12.5, marginTop: 3 }}>
              Area hijau adalah rentang aman produk. Garis putus kuning dan biru adalah perkiraan 30 dan 60 menit.
            </p>
          </div>
          <SegmentedControl
            options={RANGE_OPTIONS}
            value={range}
            ariaLabel="Rentang waktu"
            onChange={setRange}
          />
        </div>

        {readings.error && (
          <div className="note-box is-error" role="alert">
            {readings.error}
          </div>
        )}
        {!readings.data && !readings.error && <div className="skeleton-line" />}
        {readings.data && points.length === 0 && (
          <div className="note-box">
            <div>
              <b>Belum ada data di rentang ini</b>
              <span>Pilih 24 jam atau jalankan simulasi untuk mengirim data baru.</span>
            </div>
          </div>
        )}
        {measured.length > 0 && (
          <TempChart
            points={points}
            min={d?.temp_min_c ?? null}
            max={d?.temp_max_c ?? null}
            xLabel="jam"
            formatX={(x) => (range === "1h" ? clock(new Date(x)).slice(0, 5) : stamp(new Date(x)))}
          />
        )}
        {measured.length > 0 && <ForecastLegend />}
      </section>

      <section className="surface-card is-stack">
        <div className="card-header" style={{ marginBottom: 0 }}>
          <div style={{ minWidth: 0 }}>
            <h2 className="card-title">Prediksi suhu</h2>
            <p className="muted" style={{ fontSize: 12.5, marginTop: 3 }}>
              Model memperkirakan suhu 30 dan 60 menit ke depan dari pembacaan terbaru.
            </p>
          </div>
        </div>
        <ForecastFacts rows={forecasts.data} min={d?.temp_min_c ?? null} max={d?.temp_max_c ?? null} />
      </section>

      <section className="surface-card is-stack">
        <div className="card-header" style={{ marginBottom: 0 }}>
          <h2 className="card-title">Peringatan perangkat ini</h2>
          <Link href="/alerts/" className="text-link">
            <span>Buka semua peringatan</span>
            <ChevronRight size={14} />
          </Link>
        </div>

        {mine.length === 0 ? (
          <div className="note-box">
            <div>
              <b>Belum ada peringatan</b>
              <span>Perangkat ini belum pernah memicu peringatan.</span>
            </div>
          </div>
        ) : (
          <div className="tx-list">
            {mine.map((a) => (
              <div className="tx-row is-timeline-item" key={a.id}>
                <div className="tx-alert-badge-col">
                  <AlertBadge alert={a} />
                </div>
                <div className="tx-alert-copy">
                  <div className="tx-name">{KIND_LABEL[a.kind] ?? a.kind}</div>
                  <div className="tx-sub">{a.message}</div>
                </div>
                <span className="tx-time">{stamp(a.raised_at)}</span>
                <div className="tx-timeline-state">
                  <span className="chip">{a.resolved_at ? "Selesai" : "Aktif"}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </>
  );
}

export default function DevicePage() {
  return (
    <AppShell>
      <Suspense fallback={<div className="skeleton-line" />}>
        <Detail />
      </Suspense>
    </AppShell>
  );
}
