"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AlertBadge } from "@/components/AlertBadge";
import { ShipmentQuality } from "@/components/ShipmentQuality";
import { AppShell } from "@/components/AppShell";
import { Icon } from "@/components/Icon";
import { RouteLine } from "@/components/RouteLine";
import { ShelfLifePanel } from "@/components/ShelfLifePanel";
import { StatusBadge } from "@/components/StatusBadge";
import { ForecastFacts, ForecastLegend, useForecasts, withForecasts } from "@/components/ForecastPanel";
import { TempChart } from "@/components/TempChart";
import { HeroBanner } from "@/components/HeroBanner";
import { api, apiResponse, session, type Alert, type Reading, type Shipment } from "@/lib/api";
import { clock, isActiveShipment, KIND_LABEL, shipmentStatus, shipmentStatusLabel, stamp, temp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";

const RANGES = { "1h": { hours: 1, bucket: "1m" }, "24h": { hours: 24, bucket: "5m" } } as const;

function Detail() {
  const id = useSearchParams().get("id") ?? "";
  const [range, setRange] = useState<keyof typeof RANGES>("1h");
  const [failure, setFailure] = useState("");
  const [busy, setBusy] = useState(false);
  const [downloading, setDownloading] = useState(false);

  async function downloadReport() {
    setDownloading(true);
    setFailure("");
    try {
      const response = await apiResponse(`/shipments/${encodeURIComponent(id)}/report`);
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = `krio-${id}.pdf`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      setFailure(error instanceof Error ? error.message : "Laporan belum dapat diunduh.");
    } finally {
      setDownloading(false);
    }
  }
  const shipment = usePoll(() => id ? api<Shipment>(`/shipments/${encodeURIComponent(id)}`)
    : Promise.reject(new Error("ID pengiriman belum diisi.")), 10000, [id]);
  const s = shipment.data?.id === id ? shipment.data : null;
  const canEdit = session()?.user.role !== "viewer";
  async function finish(status: "complete" | "abort") {
    if (!s) return;
    const verb = status === "complete" ? "Selesaikan" : "Batalkan";
    if (!window.confirm(`${verb} pengiriman ${s.product_name}? Perangkat akan bebas untuk pengiriman berikutnya.`)) return;
    setBusy(true); setFailure("");
    try { await api<Shipment>(`/shipments/${s.id}/${status}`, { method: "PATCH" }); shipment.refresh(); }
    catch (error) { setFailure(error instanceof Error ? error.message : "Perubahan belum dapat disimpan."); }
    finally { setBusy(false); }
  }
  const readings = usePoll(() => {
    if (!s || s.id !== id) return Promise.resolve<Reading[]>([]);
    const end = new Date(s.ended_at ?? Date.now());
    const start = new Date(Math.max(new Date(s.started_at).getTime(), end.getTime() - RANGES[range].hours * 3600_000));
    if (start > end) return Promise.resolve<Reading[]>([]);
    const q = new URLSearchParams({ device_id: s.device_id, from: start.toISOString(), to: end.toISOString(), bucket: RANGES[range].bucket });
    return api<Reading[]>(`/readings?${q}`);
  }, 10000, [s?.device_id, s?.started_at, s?.ended_at, range]);
  const alerts = usePoll(() => api<Alert[]>("/alerts?status=all"), 10000);
  const mine = (alerts.data ?? []).filter((a) => a.shipment_id === id).sort((a, b) => Date.parse(b.raised_at) - Date.parse(a.raised_at));
  const critical = mine.filter((a) => a.severity === "critical" && !a.resolved_at);
  const active = s ? isActiveShipment(s) : false;
  const rangeStart = s ? Math.max(Date.parse(s.started_at), Date.now() - RANGES[range].hours * 3600_000) : null;
  const forecasts = useForecasts(active ? s?.device_id : undefined, rangeStart);
  const measured = (readings.data ?? []).map((r) => ({ x: new Date(r.ts).getTime(), temp_c: r.temp_c, buffered: r.buffered }));
  const points = active ? withForecasts(measured, forecasts.data) : measured;
  const durationMinutes = s ? Math.max(0, Math.floor((new Date(s.ended_at ?? Date.now()).getTime() - Date.parse(s.started_at)) / 60000)) : 0;

  return <>
    <div className="page-head"><div>
      <Link href="/shipments/" className="btn btn-ghost btn-sm"><Icon name="back" size={16} />Semua pengiriman</Link>
      <h1>{s ? s.product_name : "Detail pengiriman"}</h1>
      {s && <><p className="sub">{s.device_label}</p><RouteLine origin={s.origin} destination={s.destination} className="shipment-route" /></>}
    </div>{s && <div className="admin-actions">
      <StatusBadge status={shipmentStatus(s)} />
      <button className="btn btn-ghost btn-sm" disabled={downloading} onClick={downloadReport}>
        {downloading ? "Menyiapkan PDF…" : "Unduh laporan PDF"}
      </button>
    </div>}</div>
    {shipment.error && <div className="note note-error" role="alert"><div><b>Pengiriman tidak dapat dimuat</b>Periksa ID pengiriman atau coba lagi setelah koneksi tersedia.</div></div>}
    {!s && !shipment.error && <div className="skeleton" aria-label="Memuat detail pengiriman" />}
    {s && <>
      {canEdit && isActiveShipment(s) && <div className="card"><div className="card-body">
        <h2>Tindakan pengiriman</h2>
        <p className="muted">Selesaikan saat barang sudah diterima, atau batalkan bila pengiriman tidak jadi berangkat.</p>
        <div className="admin-actions">
          <button className="btn btn-primary" disabled={busy} onClick={() => finish("complete")}>Selesaikan</button>
          <button className="btn btn-ghost" disabled={busy} onClick={() => finish("abort")}>Batalkan</button>
        </div>
      </div></div>}
      {failure && <p className="note note-error" role="alert">{failure}</p>}
      <div className="grid-3">
        <div className="card"><div className="panel"><div className="fact-label">Status pengiriman</div><div className="fact-value">{shipmentStatusLabel(s)}</div></div></div>
        <div className="card"><div className="panel"><div className="fact-label">Rentang suhu produk</div><div className="fact-value num">{temp(s.temp_min_c)} – {temp(s.temp_max_c)}</div></div></div>
        <div className="card"><div className="panel"><div className="fact-label">Mulai dan durasi</div><div className="fact-value">{stamp(s.started_at)}</div><p className="muted">{Math.floor(durationMinutes / 60)} jam {durationMinutes % 60} menit{s.ended_at ? ` · Berakhir ${stamp(s.ended_at)}` : " · Belum berakhir"}</p></div></div>
      </div>
      {shipmentStatus(s) === "warning" && critical.length > 0 && <HeroBanner status="critical" title="Peringatan kritis pada pengiriman aktif" detail={critical[0].message} stat={{ label: "Belum selesai", value: String(critical.length) }} />}
      <div className="card">
        <div className="card-head" style={{ flexWrap: "wrap" }}><div><h2>Grafik suhu</h2><p className="muted">Rentang terakhir dibatasi waktu mulai dan akhir pengiriman.</p></div>
          <div className="segmented" role="group" aria-label="Rentang waktu">{(Object.keys(RANGES) as (keyof typeof RANGES)[]).map((key) => <button key={key} aria-pressed={range === key} onClick={() => setRange(key)}>{key === "1h" ? "1 jam" : "24 jam"}</button>)}</div>
        </div>
        <div className="panel" style={{ background: "var(--color-surface)" }}>
          {readings.error && <div className="note note-error" role="alert">{readings.error}</div>}
          {!readings.data && !readings.error && <div className="skeleton" />}
          {readings.data && !readings.error && measured.length === 0 && <div className="note">Belum ada pembacaan suhu dalam rentang ini.</div>}
          {measured.length > 0 && <TempChart points={points} min={s.temp_min_c} max={s.temp_max_c} xLabel="jam" formatX={(x) => range === "1h" ? clock(new Date(x)).slice(0, 5) : stamp(new Date(x))} />}
          {measured.length > 0 && active && <ForecastLegend />}
        </div>
      </div>
      {active && <div className="card">
        <div className="card-head"><div><h2>Prediksi suhu</h2><p className="muted">Model memperkirakan suhu 30 dan 60 menit ke depan dari pembacaan terbaru.</p></div></div>
        <div className="panel"><ForecastFacts rows={forecasts.data} min={s.temp_min_c} max={s.temp_max_c} /></div>
      </div>}
      <ShelfLifePanel shipment={s} />
      <ShipmentQuality key={s.id} shipment={s} canEdit={canEdit} />
      <div className="card"><div className="card-head"><h2>Linimasa pengiriman</h2></div>
        <div className="panel" style={{ background: "var(--color-surface)", padding: 0 }}>
          {alerts.error && <div className="note note-error" role="alert">{alerts.error}</div>}
          {!alerts.data && !alerts.error && <div className="skeleton" />}
          {alerts.data && !alerts.error && mine.length === 0 && <div className="note">Belum ada peringatan terkait pengiriman ini.</div>}
          <div className="rows">{mine.map((a) => <div className="row" key={a.id}>
            <AlertBadge alert={a} />
            <div><div className="row-title">{KIND_LABEL[a.kind] ?? a.kind}</div><div className="row-sub">{a.message}</div></div>
            <div className="muted">{stamp(a.raised_at)}</div><div className="muted">{a.resolved_at ? "Selesai" : "Aktif"}</div>
          </div>)}</div>
        </div>
      </div>
    </>}
  </>;
}

export default function ShipmentDetailPage() {
  return <AppShell><Suspense fallback={<div className="skeleton" />}><Detail /></Suspense></AppShell>;
}
