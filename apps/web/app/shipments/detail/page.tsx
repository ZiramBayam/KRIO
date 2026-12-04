"use client";

import { ArrowLeft, Camera, CheckCircle2, FileDown, SearchX, Truck, XCircle } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState } from "react";
import { AdminEditor } from "@/components/AdminEditor";
import { AiInfo } from "@/components/AiInfo";
import { AlertBadge } from "@/components/AlertBadge";
import { AppShell } from "@/components/AppShell";
import {
  ForecastFacts,
  consecutiveBreachStart,
  ForecastLegend,
  freshForecasts,
  withForecasts,
} from "@/components/ForecastPanel";
import { HeroBanner } from "@/components/HeroBanner";
import { RangePicker } from "@/components/RangePicker";
import { MapAttribution } from "@/components/MapAttribution";
import { RouteLine } from "@/components/RouteLine";
import { ShelfLifePanel, useShelfLife } from "@/components/ShelfLifePanel";
import { ShipmentQuality, useQualityChecks } from "@/components/ShipmentQuality";
import { SignalBars } from "@/components/SignalBars";
import { StaleBanner } from "@/components/StaleBanner";
import { StatusBadge } from "@/components/StatusBadge";
import { findSimulatedRanges, TempChart } from "@/components/TempChart";
import { alertTitle, plainMessage } from "@/lib/alertCopy";
import { api, apiResponse, ApiError, session, type Alert, type Device, type Forecast, type Reading, type Shipment, type ShipmentForecast, type ShipmentReadings } from "@/lib/api";
import {
  conditionStatus,
  findDataGaps,
  isActiveShipment,
  isStale,
  lifecycleLabel,
  staleThresholdMs,
  stamp,
  STATUS,
  temp,
} from "@/lib/format";
import { describeFreshness } from "@/lib/freshness";
import { loadShipmentRoute, shipmentRoute } from "@/lib/geocode";
import { usePoll } from "@/lib/usePoll";
import { formatAxisTick, localTimeZoneLabel, toDateTimeLocalValue, useTimeRange } from "@/lib/useTimeRange";

const RouteMap = dynamic(() => import("@/components/RouteMapInner"), { ssr: false });

function Detail() {
  const id = useSearchParams().get("id")?.trim() ?? "";
  const tzLabel = useMemo(() => localTimeZoneLabel(), []);
  const [failure, setFailure] = useState("");
  const [busy, setBusy] = useState(false);
  const [finishStatus, setFinishStatus] = useState<"completed" | "aborted" | null>(null);
  const [endTime, setEndTime] = useState("");
  const [endChanged, setEndChanged] = useState(false);
  const [finishError, setFinishError] = useState("");
  const [downloading, setDownloading] = useState(false);
  const [reportSize, setReportSize] = useState<{ shipmentId: string; bytes: number } | null>(null);

  async function downloadReport() {
    if (!id) return;
    setDownloading(true);
    setFailure("");
    setReportSize(null);
    try {
      const response = await apiResponse(`/shipments/${encodeURIComponent(id)}/report`);
      const pdf = await response.blob();
      const url = URL.createObjectURL(pdf);
      const link = document.createElement("a");
      link.href = url;
      const filename = response.headers.get("Content-Disposition")?.match(/filename="([^"]+)"/)?.[1];
      link.download = filename ?? `krio-${id}${active ? "-sementara" : ""}.pdf`;
      link.click();
      setReportSize({ shipmentId: id, bytes: pdf.size });
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      setFailure(error instanceof ApiError && error.status === 404
        ? "Laporan tidak ditemukan."
        : "Laporan belum bisa dibuat, coba lagi.");
    } finally {
      setDownloading(false);
    }
  }

  const shipment = usePoll(
    () => (id ? api<Shipment>(`/shipments/${encodeURIComponent(id)}`) : Promise.resolve<Shipment | null>(null)),
    10000,
    [id],
  );
  const s = id && shipment.data?.id === id ? shipment.data : null;
  const notFound = !id || shipment.errorStatus === 404 || shipment.errorStatus === 422;
  const role = session()?.user.role;
  const canEdit = role === "owner" || role === "admin";
  const route = s ? shipmentRoute(s, loadShipmentRoute(s.id)) : null;

  const shipmentMinMs = s ? Date.parse(s.started_at) : null;
  const shipmentMaxMs = s?.ended_at ? Date.parse(s.ended_at) : null;
  const timeRange = useTimeRange("1h", {
    minMs: shipmentMinMs != null && Number.isFinite(shipmentMinMs) ? shipmentMinMs : null,
    maxMs: shipmentMaxMs != null && Number.isFinite(shipmentMaxMs) ? shipmentMaxMs : null,
  });

  const device = usePoll(
    () => (s?.device_id ? api<Device>(`/devices/${encodeURIComponent(s.device_id)}`) : Promise.resolve<Device | null>(null)),
    10000,
    [s?.device_id],
  );
  const d = device.data;

  function openFinish(status: "completed" | "aborted") {
    setEndTime(toDateTimeLocalValue(Date.now()));
    setEndChanged(false);
    setFinishError("");
    setFinishStatus(status);
  }

  async function finish() {
    if (!s || !finishStatus || busy) return;
    const endedAt = finishStatus === "completed" && endChanged ? new Date(endTime) : null;
    if (endedAt && (!Number.isFinite(endedAt.getTime()) || endedAt.getTime() < Date.parse(s.started_at))) {
      setFinishError("Waktu selesai harus sama dengan atau setelah waktu mulai.");
      return;
    }
    if (endedAt && endedAt.getTime() > Date.now()) {
      setFinishError("Waktu selesai tidak boleh melewati waktu sekarang.");
      return;
    }
    setBusy(true);
    setFinishError("");
    try {
      await api<Shipment>(`/shipments/${s.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: finishStatus, ended_at: endedAt?.toISOString() }),
      });
      setFinishStatus(null);
      shipment.refresh();
    } catch (error) {
      setFinishError(error instanceof ApiError && error.status === 409
        ? "Pengiriman ini sudah berakhir. Muat ulang halaman untuk melihat statusnya."
        : "Perubahan belum dapat disimpan. Periksa waktu selesai dan coba lagi.");
    } finally {
      setBusy(false);
    }
  }

  const readings = usePoll(
    async () => {
      if (!s || s.id !== id) return [];
      const win = timeRange.resolveQueryWindow();
      if (win.fromMs >= win.toMs) return [];
      const q = new URLSearchParams({
        from: new Date(win.fromMs).toISOString(),
        to: new Date(win.toMs).toISOString(),
        bucket: win.bucket,
        limit: "5000",
      });
      const items: Reading[] = [];
      do {
        const page = await api<ShipmentReadings>(`/shipments/${s.id}/readings?${q}`);
        items.push(...page.items);
        if (page.next_cursor) q.set("cursor", page.next_cursor);
        else q.delete("cursor");
      } while (q.has("cursor"));
      return items;
    },
    10000,
    [s?.id, s?.started_at, s?.ended_at, timeRange.queryKey],
  );

  const alerts = usePoll(
    () => (s ? api<Alert[]>("/alerts?status=all") : Promise.resolve<Alert[]>([])),
    10000,
    [s?.id],
  );
  const shelfLife = useShelfLife(s?.id);
  const qualityChecks = useQualityChecks(s?.id);

  const allAlerts = alerts.data ?? [];
  const mine = useMemo(
    () =>
      allAlerts
        .filter((a) => a.shipment_id === id)
        .sort((a, b) => Date.parse(b.raised_at) - Date.parse(a.raised_at)),
    [allAlerts, id],
  );
  const critical = mine.filter((a) => a.severity === "critical" && !a.resolved_at);
  const active = s ? isActiveShipment(s) : false;
  const stale = active && d ? isStale(d) : false;
  const cond = s ? conditionStatus(s, { alerts: allAlerts, device: d ?? undefined }) : null;
  const forecasts = usePoll(
    async (): Promise<Forecast[]> => {
      if (!s || !active) return [];
      const latest = await api<ShipmentForecast>(`/shipments/${s.id}/forecast`);
      const issued_at = latest.issued_at;
      if (latest.stale || !issued_at || Date.parse(issued_at) < Date.parse(s.started_at)) return [];
      return latest.items.map((row) => ({ ...row, issued_at }));
    },
    10000,
    [s?.id, active],
  );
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
  const points = active && !stale ? withForecasts(measured, freshForecasts(forecasts.data)) : measured;
  const durationMinutes = s
    ? Math.max(0, Math.floor((new Date(s.ended_at ?? Date.now()).getTime() - Date.parse(s.started_at)) / 60000))
    : 0;

  const timelineEvents = useMemo(() => {
    if (!s) return [];
    type TimelineItem = {
      key: string;
      kind: "alert" | "photo" | "status";
      kindLabel: string;
      ts: string;
      tsMs: number;
      title: string;
      detail: string;
      alert?: Alert;
      statusTone?: "start" | "complete" | "abort";
      stateChip?: string;
    };

    const items: TimelineItem[] = [
      {
        key: `status-start-${s.id}`,
        kind: "status",
        kindLabel: "Status",
        ts: s.started_at,
        tsMs: Date.parse(s.started_at) || 0,
        title: "Pengiriman dimulai",
        detail: `${s.origin} ke ${s.destination}, perangkat ${s.device_label}${s.handler_name ? `, penanggung jawab ${s.handler_name}` : ""}`,
        statusTone: "start",
      },
    ];

    if (s.ended_at) {
      const aborted = s.status === "aborted";
      items.push({
        key: `status-end-${s.id}`,
        kind: "status",
        kindLabel: "Status",
        ts: s.ended_at,
        tsMs: Date.parse(s.ended_at) || 0,
        title: aborted ? "Pengiriman dibatalkan" : "Pengiriman selesai",
        detail: aborted
          ? "Pengiriman dihentikan sebelum tiba di tujuan."
          : "Barang diterima di tujuan dan pemantauan berakhir.",
        statusTone: aborted ? "abort" : "complete",
      });
    }

    for (const a of mine) {
      items.push({
        key: `alert-${a.id}`,
        kind: "alert",
        kindLabel: "Peringatan",
        ts: a.raised_at,
        tsMs: Date.parse(a.raised_at) || 0,
        title: alertTitle(a),
        detail: plainMessage(a, { deviceLabel: s.device_label }),
        alert: a,
        stateChip: a.resolved_at ? "Selesai" : "Aktif",
      });
    }

    for (const check of qualityChecks.data ?? []) {
      const desc = describeFreshness(check);
      const resultText =
        desc.mode === "off"
          ? "Disimpan sebagai bukti pengiriman (penilaian visual belum aktif)."
          : `${desc.label}${desc.confidencePct !== null ? `, keyakinan ${desc.confidencePct}%` : ""}${desc.low ? " (keyakinan rendah)" : ""}`;
      items.push({
        key: `photo-${check.id}`,
        kind: "photo",
        kindLabel: "Foto",
        ts: check.created_at,
        tsMs: Date.parse(check.created_at) || 0,
        title:
          check.stage === "before"
            ? "Foto sebelum pengiriman diunggah"
            : "Foto sesudah diunggah",
        detail: resultText,
      });
    }

    return items.sort((a, b) => b.tsMs - a.tsMs);
  }, [s, mine, qualityChecks.data]);

  return (
    <>
      <div className="subpage-head">
        <div className="subpage-head-main">
          <Link href="/shipments/" className="back-link">
            <ArrowLeft size={15} />
            <span>Kembali ke semua pengiriman</span>
          </Link>
          <h1 className="page-title">{s ? s.product_name : notFound ? "Data tidak ditemukan" : "Detail pengiriman"}</h1>
          {s && (
            <div className="subpage-route-wrap">
              <p className="muted" style={{ fontSize: 13.5 }}>
                Perangkat: {s.device_label}
                {s.handler_name ? `, penanggung jawab: ${s.handler_name}` : ""}
              </p>
              <RouteLine
                origin={s.origin}
                destination={s.destination}
                distanceKm={route?.distanceKm}
              />
            </div>
          )}
        </div>
        {s && (
          <div className="subpage-actions">
            <div className="shipment-badge-row">
              <span className="chip">{lifecycleLabel(s)}</span>
              {cond && <StatusBadge status={cond} />}
            </div>
            <button type="button" className="btn-ghost" disabled={downloading} onClick={downloadReport}>
              <FileDown size={15} />
              <span>{downloading ? "Menyiapkan PDF..." : active ? "Unduh laporan sementara" : "Unduh laporan PDF"}</span>
            </button>
            {reportSize?.shipmentId === id && (
              <small className="field-hint" role="status">
                {new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 }).format(
                  reportSize.bytes / (reportSize.bytes >= 1024 * 1024 ? 1024 * 1024 : 1024),
                )} {reportSize.bytes >= 1024 * 1024 ? "MB" : "KB"}
              </small>
            )}
          </div>
        )}
      </div>

      {notFound && (
        <section className="surface-card empty-state-card" role="status">
          <span className="empty-state-icon" aria-hidden="true">
            <SearchX size={20} />
          </span>
          <h2 className="empty-state-title">Data tidak ditemukan</h2>
          <p className="empty-state-desc">
            {id
              ? "Pengiriman dengan alamat ini tidak ditemukan atau sudah tidak tersedia di akun Anda."
              : "Alamat pengiriman belum menyertakan ID pengiriman. Pilih salah satu pengiriman dari daftar."}
          </p>
          <div className="empty-state-actions">
            <Link href="/shipments/" className="btn-pill-primary">
              <span>Kembali ke daftar</span>
            </Link>
          </div>
        </section>
      )}

      {!notFound && shipment.error && (
        <div className="note-box is-error" role="alert">
          <div>
            <b>Pengiriman tidak dapat dimuat</b>
            <span>{shipment.error}</span>
          </div>
          <button type="button" className="btn-ghost is-sm" onClick={shipment.refresh}>
            Coba lagi
          </button>
        </div>
      )}

      {!notFound && !s && !shipment.error && <div className="skeleton-line" aria-label="Memuat detail pengiriman" />}

      {s && (
        <>
          {active && d && stale && <StaleBanner device={d} />}

          {canEdit && isActiveShipment(s) && (
            <section className="surface-card is-stack">
              <div className="card-header" style={{ marginBottom: 0, flexWrap: "wrap" }}>
                <div style={{ minWidth: 0 }}>
                  <h2 className="card-title">Tindakan pengiriman</h2>
                  <p className="muted" style={{ fontSize: 13, marginTop: 3 }}>
                    Selesaikan saat barang sudah diterima, atau batalkan bila pengiriman tidak jadi berangkat.
                  </p>
                </div>
                <div className="subpage-actions">
                  <button type="button" className="btn-pill-primary is-sm" disabled={busy} onClick={() => openFinish("completed")}>
                    <CheckCircle2 size={14} />
                    <span>Selesaikan</span>
                  </button>
                  <button type="button" className="btn-ghost is-sm" disabled={busy} onClick={() => openFinish("aborted")}>
                    <XCircle size={14} />
                    <span>Batalkan</span>
                  </button>
                </div>
              </div>
            </section>
          )}

          {finishStatus && (
            <AdminEditor
              title={finishStatus === "completed" ? "Selesaikan pengiriman" : "Batalkan pengiriman"}
              onClose={() => setFinishStatus(null)}
            >
              <form onSubmit={(event) => { event.preventDefault(); void finish(); }} aria-busy={busy}>
                {finishStatus === "completed" ? (
                  <div className="field-group">
                    <label htmlFor="shipment-finish-time">Waktu selesai</label>
                    <input
                      id="shipment-finish-time"
                      className="field-input"
                      type="datetime-local"
                      value={endTime}
                      onChange={(event) => { setEndTime(event.target.value); setEndChanged(true); }}
                      disabled={busy}
                      required
                    />
                  </div>
                ) : (
                  <p className="field-hint">Boks akan tersedia untuk pengiriman berikutnya.</p>
                )}
                {finishError && <div className="note-box is-error" role="alert">{finishError}</div>}
                <div className="subpage-actions" style={{ marginTop: 16 }}>
                  <button type="button" className="btn-ghost" disabled={busy} onClick={() => setFinishStatus(null)}>
                    Kembali
                  </button>
                  <button type="submit" className="btn-pill-primary" disabled={busy}>
                    {busy ? "Menyimpan..." : finishStatus === "completed" ? "Selesaikan pengiriman" : "Batalkan pengiriman"}
                  </button>
                </div>
              </form>
            </AdminEditor>
          )}

          {failure && (
            <div className="note-box is-error" role="alert">
              {failure}
            </div>
          )}

          <div className="stat-row">
            <div className="surface-card kpi-stat-card">
              <div className="kpi-stat-head">
                <span className="fact-label">Status pengiriman</span>
                {active && d && <SignalBars rssi={d.rssi} offline={stale} />}
              </div>
              <div className="kpi-stat-value is-compact" style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <span>{lifecycleLabel(s)}</span>
                {cond && <StatusBadge status={cond} />}
                {stale && <span className="chip">Data lama</span>}
              </div>
              <p className="kpi-stat-desc">
                {s.ended_at
                  ? `Selesai pada ${stamp(s.ended_at)}`
                  : cond
                    ? STATUS[cond].hint
                    : "Pemantauan suhu aktif berjalan"}
              </p>
            </div>
            <div className="surface-card kpi-stat-card">
              <div className="kpi-stat-head">
                <span className="fact-label">{active && d ? "Suhu terakhir" : "Rentang suhu produk"}</span>
                {active && stale && <span className="chip">Data lama</span>}
              </div>
              <div className={`kpi-stat-value is-compact num${active && stale ? " is-stale-temp" : ""}`}>
                {active && d ? temp(d.temp_c) : `${temp(s.temp_min_c)} hingga ${temp(s.temp_max_c)}`}
              </div>
              <p className="kpi-stat-desc">
                {active && d
                  ? `Batas aman ${temp(s.temp_min_c)} hingga ${temp(s.temp_max_c)}`
                  : "Acuan batas aman dan peringatan suhu"}
              </p>
            </div>
            <div className="surface-card kpi-stat-card">
              <span className="fact-label">Mulai dan durasi</span>
              <div className="kpi-stat-value is-compact num">{stamp(s.started_at)}</div>
              <p className="kpi-stat-desc">
                Durasi {Math.floor(durationMinutes / 60)} jam {durationMinutes % 60} menit,{" "}
                {s.ended_at ? `berakhir ${stamp(s.ended_at)}` : "masih berlangsung"}
              </p>
            </div>
          </div>

          {active && critical.length > 0 && (
            <HeroBanner
              status="critical"
              title="Peringatan kritis pada pengiriman aktif"
              detail={plainMessage(critical[0], { deviceLabel: s.device_label })}
              stat={{ label: "Belum selesai", value: String(critical.length) }}
            />
          )}

          {(route?.origin || route?.destination) && (
            <section className="surface-card is-stack">
              <h2 className="card-title">Peta rute</h2>
              <div className="route-picker-map-wrap">
                <RouteMap key={s.id} originPoint={route.origin ?? null} destinationPoint={route.destination ?? null} />
                <MapAttribution />
              </div>
            </section>
          )}

          <section className="surface-card is-stack">
            <div className="card-header" style={{ marginBottom: 0, flexWrap: "wrap", alignItems: "flex-start" }}>
              <div style={{ minWidth: 0 }}>
                <h2 className="card-title">Grafik suhu</h2>
                <p className="muted" style={{ fontSize: 12.5, marginTop: 3 }}>
                  Rentang dibatasi waktu mulai dan akhir pengiriman.
                </p>
              </div>
              <RangePicker range={timeRange} />
            </div>

            {readings.error && (
              <div className="note-box is-error" role="alert">
                {readings.error}
              </div>
            )}
            {!readings.data && !readings.error && <div className="skeleton-line" />}
            {readings.data && !readings.error && measured.length === 0 && (
              <div className="note-box">
                <div>
                  <b>Belum ada pembacaan suhu dalam rentang ini.</b>
                  {timeRange.isZoomed && (
                    <span> Coba reset zoom atau perluas rentang waktu.</span>
                  )}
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
                min={s.temp_min_c}
                max={s.temp_max_c}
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
            {measured.length > 0 && active && !stale && <ForecastLegend />}
          </section>

          {active && (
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
                min={s.temp_min_c}
                max={s.temp_max_c}
                currentTemp={d?.temp_c ?? null}
                breachedSince={consecutiveBreachStart(
                  measured, s.temp_min_c, s.temp_max_c, d?.reading_at ?? null,
                  timeRange.bucket, staleThresholdMs(d?.link_type),
                )}
                stale={stale}
              />
            </section>
          )}

          <ShelfLifePanel shipment={s} shelfLife={shelfLife} />
          <ShipmentQuality
            key={s.id}
            shipment={s}
            canEdit={canEdit}
            checks={qualityChecks}
            shelfLife={shelfLife.data}
          />

          <section className="surface-card is-stack">
            <div className="card-header" style={{ marginBottom: 0 }}>
              <h2 className="card-title">Linimasa pengiriman</h2>
              <span className="chip num">{timelineEvents.length} kejadian</span>
            </div>
            {alerts.error && (
              <div className="note-box is-error" role="alert">
                {alerts.error}
              </div>
            )}
            {timelineEvents.length > 0 && (
              <div className="tx-list">
                {timelineEvents.map((event) => (
                  <div className="tx-row is-timeline-item" key={event.key}>
                    <div className="tx-alert-badge-col">
                      {event.kind === "alert" && event.alert ? (
                        <AlertBadge alert={event.alert} />
                      ) : (
                        <span
                          className={`timeline-kind-icon ${
                            event.kind === "photo"
                              ? "is-photo"
                              : event.statusTone === "complete"
                                ? "is-safe"
                                : event.statusTone === "abort"
                                  ? "is-muted"
                                  : "is-status"
                          }`}
                          aria-hidden="true"
                        >
                          {event.kind === "photo" ? (
                            <Camera size={15} />
                          ) : event.statusTone === "complete" ? (
                            <CheckCircle2 size={15} />
                          ) : event.statusTone === "abort" ? (
                            <XCircle size={15} />
                          ) : (
                            <Truck size={15} />
                          )}
                        </span>
                      )}
                    </div>
                    <div className="tx-alert-copy">
                      <div className="tx-name">{event.title} {event.alert?.simulated && <span className="chip">Simulasi</span>}</div>
                      <div className="tx-sub">{event.detail}</div>
                    </div>
                    <span className="tx-time">{stamp(event.ts)}</span>
                    <div className="tx-timeline-state">
                      <span className="chip">{event.kindLabel}</span>
                      {event.stateChip && <span className="chip">{event.stateChip}</span>}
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

export default function ShipmentDetailPage() {
  return (
    <AppShell>
      <Suspense fallback={<div className="skeleton-line" />}>
        <Detail />
      </Suspense>
    </AppShell>
  );
}
