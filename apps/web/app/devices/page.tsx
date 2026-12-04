"use client";

import { ArrowLeft, Check, ChevronRight, SearchX } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState } from "react";
import { AiInfo } from "@/components/AiInfo";
import { AlertActionMeta } from "@/components/AlertActionMeta";
import { AlertBadge } from "@/components/AlertBadge";
import { AppShell } from "@/components/AppShell";
import { DataQualityCard } from "@/components/DataQualityCard";
import { DeviceMiniMap } from "@/components/DeviceMiniMap";
import {
  ForecastFacts,
  consecutiveBreachStart,
  ForecastLegend,
  freshForecasts,
  useForecasts,
  withForecasts,
} from "@/components/ForecastPanel";
import { RangePicker } from "@/components/RangePicker";
import { SignalBars } from "@/components/SignalBars";
import { StaleBanner } from "@/components/StaleBanner";
import { StatusBadge } from "@/components/StatusBadge";
import { findSimulatedRanges, TempChart } from "@/components/TempChart";
import { alertTitle, plainMessage } from "@/lib/alertCopy";
import { api, session, type Alert, type Device, type Reading } from "@/lib/api";
import {
  ago,
  clock,
  deviceStatus,
  findDataGaps,
  isStale,
  link,
  numId,
  staleThresholdMs,
  stamp,
  temp,
} from "@/lib/format";
import { usePoll } from "@/lib/usePoll";
import { useShipmentsById } from "@/lib/useShipmentsById";
import { formatAxisTick, localTimeZoneLabel, useTimeRange } from "@/lib/useTimeRange";

function Detail() {
  const id = (useSearchParams().get("id") ?? "").trim();
  const timeRange = useTimeRange("1h");
  const tzLabel = useMemo(() => localTimeZoneLabel(), []);

  const device = usePoll(
    () => (id ? api<Device>(`/devices/${encodeURIComponent(id)}`) : Promise.resolve<Device | null>(null)),
    10000,
    [id],
  );
  const d = id && device.data?.id === id ? device.data : null;
  const notFound = !id || device.errorStatus === 404 || device.errorStatus === 422;
  const stale = d ? isStale(d) : false;

  const readings = usePoll(
    () => {
      if (!d) return Promise.resolve<Reading[]>([]);
      const win = timeRange.resolveQueryWindow();
      const q = new URLSearchParams({
        device_id: d.id,
        from: new Date(win.fromMs).toISOString(),
        to: new Date(win.toMs).toISOString(),
        bucket: win.bucket,
      });
      return api<Reading[]>(`/readings?${q}`);
    },
    10000,
    [d?.id, timeRange.queryKey],
  );
  const alerts = usePoll(
    () => (d ? api<Alert[]>("/alerts?status=all") : Promise.resolve<Alert[]>([])),
    10000,
    [d?.id],
  );
  const forecasts = useForecasts(d?.id, d ? timeRange.queryRange[0] : null);

  const measured = useMemo(
    () =>
      (readings.data ?? []).map((r) => ({
        x: new Date(r.ts).getTime(),
        temp_c: r.temp_c,
        buffered: r.buffered,
      })),
    [readings.data],
  );
  const gaps = useMemo(
    () => findDataGaps(measured, staleThresholdMs(d?.link_type)),
    [measured, d?.link_type],
  );
  const activeForecastRows = stale ? [] : freshForecasts(forecasts.data);
  const points = withForecasts(measured, activeForecastRows);
  const mine = useMemo(
    () => (alerts.data ?? []).filter((a) => a.device_id === d?.id).slice(0, 8),
    [alerts.data, d?.id],
  );
  const shipmentIds = useMemo(() => mine.map((a) => a.shipment_id), [mine]);
  const shipmentsById = useShipmentsById(shipmentIds);
  const [ackBusy, setAckBusy] = useState<string | null>(null);
  const [ackError, setAckError] = useState<string | null>(null);
  const currentUser = session()?.user ?? null;
  const canAck = currentUser ? currentUser.role !== "viewer" : false;

  async function acknowledgeAlert(alertId: string) {
    setAckBusy(alertId);
    setAckError(null);
    try {
      await api(`/alerts/${alertId}/ack`, { method: "POST" });
      const nowIso = new Date().toISOString();
      alerts.setData((prev) =>
        (prev ?? []).map((item) =>
          item.id === alertId
            ? { ...item, resolved_at: item.resolved_at ?? nowIso, acked_by: currentUser?.id ?? item.acked_by }
            : item,
        ),
      );
      alerts.refresh();
    } catch (err) {
      setAckError(err instanceof Error ? err.message : "Gagal menandai peringatan.");
    } finally {
      setAckBusy(null);
    }
  }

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
              Kode {d.device_id} lewat jaringan {link(d.link_type)}, data terakhir {ago(d.reading_at ?? d.last_seen_at)}.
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
          {stale && <StaleBanner device={d} />}

          <div className="stat-row">
            <div className="surface-card kpi-stat-card">
              <div className="kpi-stat-head">
                <span className="fact-label">Suhu terakhir</span>
                {stale && <span className="chip">Data lama</span>}
              </div>
              <div className={`kpi-stat-value num${stale ? " is-stale-temp" : ""}`}>{temp(d.temp_c)}</div>
              <p className="kpi-stat-desc">Diukur pukul {d.reading_at ? clock(d.reading_at) : "belum ada"}.</p>
            </div>

            <div className="surface-card kpi-stat-card">
              <div className="kpi-stat-head">
                <span className="fact-label">Baterai dan sinyal</span>
                <SignalBars rssi={d.rssi} offline={stale} />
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
            <div className="card-header" style={{ marginBottom: 0, flexWrap: "wrap", alignItems: "flex-start" }}>
              <div style={{ minWidth: 0 }}>
                <h2 className="card-title">Grafik suhu</h2>
                <p className="muted" style={{ fontSize: 12.5, marginTop: 3 }}>
                  Area hijau adalah rentang aman produk. Garis putus kuning dan biru adalah perkiraan 30 dan 60 menit.
                </p>
              </div>
              <RangePicker range={timeRange} />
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
                  <span>
                    {timeRange.isZoomed
                      ? "Coba reset zoom atau perluas rentang waktu untuk melihat data."
                      : "Pilih rentang lain (mis. 24 jam atau 7 hari) atau jalankan simulasi untuk mengirim data baru."}
                  </span>
                </div>
                {timeRange.isZoomed && (
                  <button type="button" className="btn-ghost is-sm" onClick={() => timeRange.setZoom(null)}>
                    Reset zoom
                  </button>
                )}
              </div>
            )}
            {measured.length > 0 && (
              <TempChart
                points={points}
                min={d.temp_min_c}
                max={d.temp_max_c}
                gaps={gaps}
                simulatedRanges={findSimulatedRanges(readings.data ?? [], timeRange.bucket)}
                xLabel="waktu"
                domainX={timeRange.isZoomed ? timeRange.displayRange : undefined}
                fullDomainX={timeRange.baseRange}
                zoomable
                isZoomed={timeRange.isZoomed}
                loading={readings.loading || timeRange.zoomPending}
                onZoom={timeRange.setZoom}
                tzLabel={tzLabel}
                formatX={(x) => formatAxisTick(x, timeRange.spanMs)}
              />
            )}
            {measured.length > 0 && !stale && <ForecastLegend />}
          </section>

          <section className="surface-card is-stack">
            <div className="card-header" style={{ marginBottom: 0 }}>
              <div style={{ minWidth: 0 }}>
                <div className="card-title-row">
                  <h2 className="card-title">Prediksi suhu</h2>
                  <AiInfo kind="forecast" />
                </div>
                <p className="muted" style={{ fontSize: 12.5, marginTop: 3 }}>
                  Perkiraan suhu 30 dan 60 menit ke depan dari pembacaan terbaru.
                </p>
              </div>
            </div>
            <ForecastFacts
                rows={forecasts.data}
                min={d.temp_min_c}
                max={d.temp_max_c}
                currentTemp={d?.temp_c ?? null}
                breachedSince={consecutiveBreachStart(
                  measured, d.temp_min_c, d.temp_max_c, d?.reading_at ?? null,
                  timeRange.bucket, staleThresholdMs(d?.link_type),
                )}
                stale={stale}
              />
          </section>

          <DataQualityCard deviceId={d.id} />

          <DeviceMiniMap device={d} />

          <section className="surface-card is-stack">
            <div className="card-header" style={{ marginBottom: 0 }}>
              <h2 className="card-title">Peringatan perangkat ini</h2>
              <Link href="/alerts/" className="text-link">
                <span>Buka semua peringatan</span>
                <ChevronRight size={14} />
              </Link>
            </div>

            {ackError && <div className="note-box is-error">{ackError}</div>}

            {mine.length === 0 ? (
              <div className="note-box">
                <div>
                  <b>Belum ada peringatan</b>
                  <span>Perangkat ini belum pernah memicu peringatan.</span>
                </div>
              </div>
            ) : (
              <div className="tx-list">
                {mine.map((a) => {
                  const shipment = a.shipment_id ? shipmentsById.get(a.shipment_id) : undefined;
                  const shipmentLoaded = a.shipment_id ? shipmentsById.has(a.shipment_id) : false;
                  const handledByMe = Boolean(a.acked_by && currentUser?.id && a.acked_by === currentUser.id);
                  return (
                    <div className="tx-row is-timeline-item is-device-alert" key={a.id}>
                      <div className="tx-alert-badge-col">
                        <AlertBadge alert={a} />
                      </div>
                      <div className="tx-alert-copy">
                        <div className="tx-name">{alertTitle(a)} {a.simulated && <span className="chip">Simulasi</span>}</div>
                        <div className="tx-sub">{plainMessage(a, { deviceLabel: d.label })}</div>
                        <AlertActionMeta
                          alert={a}
                          shipment={shipment}
                          shipmentLoaded={shipmentLoaded}
                        />
                      </div>
                      <span className="tx-time">{stamp(a.raised_at)}</span>
                      <div className="tx-timeline-state">
                        {a.resolved_at ? (
                          <span className="chip alert-done-chip">
                            <Check size={12} aria-hidden="true" />
                            <span>{handledByMe ? "Sudah ditangani oleh Anda" : "Sudah ditangani"}</span>
                          </span>
                        ) : (
                          <button
                            type="button"
                            className="btn-ghost is-sm alert-ack-btn"
                            disabled={!canAck || ackBusy === a.id}
                            title={!canAck ? "Akun hanya lihat tidak bisa menandai peringatan" : undefined}
                            onClick={() => acknowledgeAlert(a.id)}
                          >
                            <Check size={14} />
                            <span>{ackBusy === a.id ? "Menyimpan..." : "Tandai ditangani"}</span>
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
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
