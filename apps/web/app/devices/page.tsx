"use client";

import { ArrowLeft, ChevronRight, SearchX } from "lucide-react";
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
  const id = (useSearchParams().get("id") ?? "").trim();
  const [range, setRange] = useState<keyof typeof RANGES>("1h");

  const device = usePoll(
    () => (id ? api<Device>(`/devices/${encodeURIComponent(id)}`) : Promise.resolve<Device | null>(null)),
    10000,
    [id],
  );
  const d = id && device.data?.id === id ? device.data : null;
  const notFound = !id || device.errorStatus === 404 || device.errorStatus === 422;

  const readings = usePoll(
    () => {
      if (!d) return Promise.resolve<Reading[]>([]);
      const end = new Date();
      const start = new Date(end.getTime() - RANGES[range].hours * 3600_000);
      const q = new URLSearchParams({
        device_id: d.id,
        from: start.toISOString(),
        to: end.toISOString(),
        bucket: RANGES[range].bucket,
      });
      return api<Reading[]>(`/readings?${q}`);
    },
    10000,
    [d?.id, range],
  );
  const alerts = usePoll(
    () => (d ? api<Alert[]>("/alerts?status=all") : Promise.resolve<Alert[]>([])),
    10000,
    [d?.id],
  );
  const forecasts = useForecasts(d?.id, d ? Date.now() - RANGES[range].hours * 3600_000 : null);

  const measured = (readings.data ?? []).map((r) => ({
    x: new Date(r.ts).getTime(),
    temp_c: r.temp_c,
    buffered: r.buffered,
  }));
  const points = withForecasts(measured, forecasts.data);
  const mine = (alerts.data ?? []).filter((a) => a.device_id === d?.id).slice(0, 8);

  return (
    <>
      <div className="subpage-head">
        <div>
          <Link href="/perangkat/" className="back-link">
            <ArrowLeft size={15} />
            <span>Kembali ke daftar perangkat</span>
          </Link>
          <h1 className="page-title">{d ? d.label : notFound ? "Data tidak ditemukan" : "Detail perangkat"}</h1>
          {d && (
            <p className="page-subtitle">
              Kode {d.device_id} lewat jaringan {link(d.link_type)}, data terakhir {ago(d.last_seen_at)}.
            </p>
          )}
        </div>
        {d && <StatusBadge status={deviceStatus(d)} />}
      </div>

      {notFound && (
        <section className="surface-card empty-state-card" role="status">
          <span className="empty-state-icon" aria-hidden="true">
            <SearchX size={20} />
          </span>
          <h2 className="empty-state-title">Data tidak ditemukan</h2>
          <p className="empty-state-desc">
            {id
              ? "Perangkat dengan alamat ini tidak ditemukan atau sudah tidak tersedia di akun Anda."
              : "Alamat perangkat belum menyertakan ID perangkat. Pilih salah satu perangkat dari daftar."}
          </p>
          <div className="empty-state-actions">
            <Link href="/perangkat/" className="btn-pill-primary">
              <span>Kembali ke daftar</span>
            </Link>
          </div>
        </section>
      )}

      {device.error && !notFound && (
        <div className="note-box is-error" role="alert">
          <div>
            <b>Data perangkat belum dapat dimuat</b>
            <span>{device.error}</span>
          </div>
          <button type="button" className="btn-ghost is-sm" onClick={device.refresh}>
            Coba lagi
          </button>
        </div>
      )}

      {!d && !notFound && !device.error && (
        <section className="surface-card is-stack" aria-busy="true" aria-label="Memuat detail perangkat">
          <div className="skeleton-line" style={{ width: "42%" }} />
          <div className="skeleton-line" style={{ width: "100%" }} />
          <div className="skeleton-line" style={{ width: "76%" }} />
        </section>
      )}

      {d && (
        <>
          <div className="stat-row">
            <div className="surface-card kpi-stat-card">
              <span className="fact-label">Suhu terakhir</span>
              <div className="kpi-stat-value num">{temp(d.temp_c)}</div>
              <p className="kpi-stat-desc">Diukur pukul {d.reading_at ? clock(d.reading_at) : "belum ada"}.</p>
            </div>

            <div className="surface-card kpi-stat-card">
              <div className="kpi-stat-head">
                <span className="fact-label">Baterai dan sinyal</span>
                <SignalBars rssi={d.rssi} />
              </div>
              <div className="kpi-stat-value num">{d.batt_v != null ? `${numId(d.batt_v, 2)} V` : "Tidak ada"}</div>
              <p className="kpi-stat-desc">Di bawah 3,4 V perangkat perlu diisi ulang.</p>
            </div>

            <div className="surface-card kpi-stat-card">
              <span className="fact-label">Kelembapan udara</span>
              <div className="kpi-stat-value num">{d.rh_pct != null ? `${Math.round(d.rh_pct)}%` : "Tidak ada"}</div>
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
                <span>{readings.error}</span>
                <button type="button" className="btn-ghost is-sm" onClick={readings.refresh}>
                  Coba lagi
                </button>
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
                min={d.temp_min_c}
                max={d.temp_max_c}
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
                  Perkiraan suhu 30 dan 60 menit ke depan dari pembacaan terbaru.
                </p>
              </div>
            </div>
            <ForecastFacts rows={forecasts.data} min={d.temp_min_c} max={d.temp_max_c} />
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
      )}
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
