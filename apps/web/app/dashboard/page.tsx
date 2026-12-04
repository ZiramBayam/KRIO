"use client";

import gsap from "gsap";
import {
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  Plus,
  RefreshCw,
  Thermometer,
  Truck,
  Zap,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { AdminEditor } from "@/components/AdminEditor";
import { AlertBadge } from "@/components/AlertBadge";
import { AppShell } from "@/components/AppShell";
import { FileDossierModal } from "@/components/FileDossierModal";
import { FleetMap } from "@/components/FleetMap";
import { FolderFleetStack, sortDevicesByPriority } from "@/components/FolderFleetStack";
import { freshForecasts } from "@/components/ForecastPanel";
import { OnboardingChecklist } from "@/components/OnboardingChecklist";
import { SegmentedControl } from "@/components/SegmentedControl";
import { ShipmentForm } from "@/components/ShipmentForm";
import { alertTitle, plainMessage } from "@/lib/alertCopy";
import {
  api,
  session,
  type Alert,
  type Device,
  type Forecast,
  type Product,
  type Reading,
  type Shipment,
} from "@/lib/api";
import { ago, clockShort, conditionStatus, deviceStatus, isActiveShipment, isStale, numId, temp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";

type ChartPeriod = "1h" | "24h" | "forecast";
type DonutMode = "status" | "product";

const DONUT_COLORS = ["#68e4d4", "#c6f37f", "#f4c85d", "#f06c64", "#9dbce0"];

const PERIOD_OPTIONS = [
  { value: "1h" as const, label: "1 Jam" },
  { value: "24h" as const, label: "24 Jam" },
  {
    value: "forecast" as const,
    label: (
      <span className="seg-label-ai">
        <span>Prediksi 1 jam</span>
        <span className="ai-chip-xs">AI</span>
      </span>
    ),
    ariaLabel: "Prediksi 1 jam (AI)",
  },
] as const;

function useAnimatedNumber(target: number | null, duration = 0.45): number | null {
  const [display, setDisplay] = useState<number | null>(target);
  const proxyRef = useRef({ val: target ?? 0 });
  const initRef = useRef(false);

  useEffect(() => {
    if (target == null) {
      setDisplay(null);
      return;
    }
    const reduced =
      typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) {
      proxyRef.current.val = target;
      setDisplay(target);
      initRef.current = true;
      return;
    }
    if (!initRef.current) {
      proxyRef.current.val = Math.max(0, target * 0.72);
      initRef.current = true;
    }
    const tween = gsap.to(proxyRef.current, {
      val: target,
      duration,
      ease: "power2.out",
      overwrite: "auto",
      onUpdate: () => setDisplay(proxyRef.current.val),
      onComplete: () => setDisplay(target),
    });
    return () => {
      tween.kill();
    };
  }, [target, duration]);

  return display;
}

export default function DashboardPage() {
  const router = useRouter();
  const canEdit = session()?.user.role !== "viewer";

  const devicesPoll = usePoll(() => api<Device[]>("/devices"), 10000);
  const shipmentsPoll = usePoll(() => api<Shipment[]>("/shipments"), 10000);
  const alertsPoll = usePoll(() => api<Alert[]>("/alerts?status=all"), 10000);
  const productsPoll = usePoll(() => api<Product[]>("/products"), 30000);

  const [now, setNow] = useState(() => Date.now());
  const [dossierDeviceId, setDossierDeviceId] = useState<string | null>(null);
  const [syncedDeviceId, setSyncedDeviceId] = useState<string | null>(null);
  const [chartPeriod, setChartPeriod] = useState<ChartPeriod>("1h");
  const [activeBarIdx, setActiveBarIdx] = useState<number>(4);
  const [donutMode, setDonutMode] = useState<DonutMode>("status");
  const [activeDonutIdx, setActiveDonutIdx] = useState<number | null>(null);
  const [newShipOpen, setNewShipOpen] = useState(false);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const donutSvgRef = useRef<SVGSVGElement>(null);
  const readoutRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);

  function showToast(msg: string) {
    setToastMsg(msg);
    window.setTimeout(() => setToastMsg((curr) => (curr === msg ? null : curr)), 2800);
  }

  const shipments = useMemo(() => shipmentsPoll.data ?? [], [shipmentsPoll.data]);
  const activeShipments = useMemo(() => shipments.filter(isActiveShipment), [shipments]);
  const allAlerts = useMemo(() => alertsPoll.data ?? [], [alertsPoll.data]);
  const activeAlerts = useMemo(() => allAlerts.filter((a) => !a.resolved_at), [allAlerts]);
  const products = useMemo(() => productsPoll.data ?? [], [productsPoll.data]);

  const activeShipmentsByDevice = useMemo(() => {
    const map = new Map<string, Shipment>();
    for (const s of activeShipments) map.set(s.device_id, s);
    return map;
  }, [activeShipments]);

  const devices = useMemo(
    () => sortDevicesByPriority(devicesPoll.data ?? [], activeShipmentsByDevice, activeAlerts),
    [devicesPoll.data, activeShipmentsByDevice, activeAlerts],
  );

  const onboardingLoaded =
    devicesPoll.data !== null && productsPoll.data !== null && shipmentsPoll.data !== null;

  const devicesById = useMemo(() => {
    const map = new Map<string, Device>();
    for (const d of devices) map.set(d.id, d);
    return map;
  }, [devices]);

  // Fleet metrics (exclude stale/offline devices from averages & compliance)
  const stats = useMemo(() => {
    let critical = 0;
    let warning = 0;
    let offline = 0;
    let safe = 0;
    const onlineTemps: number[] = [];
    for (const d of devices) {
      if (isStale(d, now)) {
        offline += 1;
        continue;
      }
      if (d.temp_c != null) onlineTemps.push(d.temp_c);
      const s = deviceStatus(d, now);
      if (s === "critical") critical += 1;
      else if (s === "warning") warning += 1;
      else if (s === "offline") offline += 1;
      else safe += 1;
    }
    const onlineCount = devices.length - offline;
    const avgTemp =
      onlineTemps.length > 0 ? onlineTemps.reduce((acc, v) => acc + v, 0) / onlineTemps.length : null;
    const maxTemp = onlineTemps.length > 0 ? Math.max(...onlineTemps) : null;
    const safePct = onlineCount > 0 ? (safe / onlineCount) * 100 : null;
    const attentionCount = critical + warning + offline;
    return { avgTemp, maxTemp, critical, warning, offline, safe, onlineCount, safePct, attentionCount };
  }, [devices, now]);

  // Smooth GSAP numeric tweening for KPIs
  const animAvgTemp = useAnimatedNumber(stats.avgTemp, 0.5);
  const animSafePct = useAnimatedNumber(stats.safePct, 0.52);
  const attentionMetric = activeAlerts.length > 0 ? activeAlerts.length : stats.attentionCount;
  const animAttention = useAnimatedNumber(attentionMetric, 0.42);

  // Choose target device for the main bar chart (pinned device or top-priority device)
  const chartTargetDevice = useMemo(() => {
    if (syncedDeviceId) return devicesById.get(syncedDeviceId) ?? devices[0] ?? null;
    return devices[0] ?? null;
  }, [syncedDeviceId, devicesById, devices]);

  const chartReadings = usePoll(
    () => {
      if (!chartTargetDevice) return Promise.resolve<Reading[]>([]);
      const end = new Date();
      const hours = chartPeriod === "24h" ? 24 : 1;
      const start = new Date(end.getTime() - hours * 3600_000);
      const q = new URLSearchParams({
        device_id: chartTargetDevice.id,
        from: start.toISOString(),
        to: end.toISOString(),
        bucket: chartPeriod === "24h" ? "15m" : "1m",
      });
      return api<Reading[]>(`/readings?${q}`);
    },
    10000,
    [chartTargetDevice?.id, chartPeriod],
  );

  const chartForecasts = usePoll(
    () => {
      if (!chartTargetDevice) return Promise.resolve<Forecast[]>([]);
      const from = new Date(Date.now() - 2 * 3600_000).toISOString();
      const q = new URLSearchParams({ device_id: chartTargetDevice.id, from });
      return api<Forecast[]>(`/forecasts?${q}`);
    },
    10000,
    [chartTargetDevice?.id],
  );

  // Build 5 interactive bars from real readings & forecasts
  const chartThreshold = chartTargetDevice?.temp_max_c ?? 4;
  const chartTargetStale = chartTargetDevice ? isStale(chartTargetDevice, now) : false;
  const chartBars = useMemo(() => {
    const rows = (chartReadings.data ?? []).filter((r) => r.temp_c != null);
    const bars: { label: string; val: number; note: string; stale?: boolean }[] = [];

    if (chartPeriod === "forecast") {
      const recent = rows.slice(-3);
      for (const r of recent) {
        bars.push({
          label: clockShort(r.ts),
          val: r.temp_c,
          note: `Pembacaan terukur pukul ${clockShort(r.ts)}`,
          stale: chartTargetStale,
        });
      }
      if (bars.length === 0 && chartTargetDevice?.temp_c != null) {
        bars.push({
          label: chartTargetStale ? "Terakhir" : "Kini",
          val: chartTargetDevice.temp_c,
          note: chartTargetStale ? "Data terakhir sebelum perangkat offline" : "Pembacaan terakhir perangkat",
          stale: chartTargetStale,
        });
      }
      if (!chartTargetStale) {
        const fresh = freshForecasts(chartForecasts.data, now);
        const f30 = fresh.filter((f) => f.horizon_min === 30).at(-1);
        const f60 = fresh.filter((f) => f.horizon_min === 60).at(-1);
        if (f30) {
          bars.push({
            label: "+30m",
            val: f30.predicted_c,
            note: "Perkiraan suhu 30 menit ke depan",
          });
        }
        if (f60) {
          bars.push({
            label: "+60m",
            val: f60.predicted_c,
            note: "Perkiraan suhu 60 menit ke depan",
          });
        }
      }
      return bars.slice(-5);
    }

    if (rows.length > 0) {
      const bucketCount = Math.min(5, rows.length);
      const chunk = rows.length / bucketCount;
      for (let i = 0; i < bucketCount; i++) {
        const slice = rows.slice(
          Math.floor(i * chunk),
          Math.max(Math.floor((i + 1) * chunk), Math.floor(i * chunk) + 1),
        );
        const avg = slice.reduce((a, b) => a + b.temp_c, 0) / slice.length;
        const ts = slice[slice.length - 1].ts;
        bars.push({
          label: clockShort(ts),
          val: avg,
          note: `${chartTargetDevice?.label ?? "Armada"} pada pukul ${clockShort(ts)}, batas aman ${numId(chartThreshold, 1)} \u00b0C`,
          stale: chartTargetStale,
        });
      }
      return bars;
    }

    for (const d of devices) {
      if (d.temp_c == null) continue;
      const stale = isStale(d, now);
      bars.push({
        label: d.device_id.slice(-7),
        val: d.temp_c,
        note: stale
          ? `Pembacaan terakhir ${d.label} sebelum offline`
          : `Suhu terkini ${d.label}, batas aman ${numId(d.temp_max_c ?? 4, 1)} \u00b0C`,
        stale,
      });
    }
    return bars.sort((a, b) => Number(a.stale) - Number(b.stale)).slice(0, 5);
  }, [chartReadings.data, chartForecasts.data, chartPeriod, chartTargetDevice, chartTargetStale, chartThreshold, devices, now]);

  const safeActiveBarIdx = Math.min(activeBarIdx, Math.max(0, chartBars.length - 1));
  const selectedBar = chartBars[safeActiveBarIdx] ?? null;
  const maxBarScale = chartBars.reduce((scale, bar) => Math.max(scale, bar.val), Math.max(chartThreshold + 1.5, 5));

  // Subtle readout pop on active bar change
  useEffect(() => {
    if (!readoutRef.current || !selectedBar) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    gsap.fromTo(
      readoutRef.current,
      { opacity: 0.72, y: 2 },
      { opacity: 1, y: 0, duration: 0.2, ease: "power2.out", clearProps: "transform,opacity" },
    );
  }, [safeActiveBarIdx, chartPeriod, syncedDeviceId, selectedBar?.val]);

  // Donut segments (Status or Commodity)
  const donutData = useMemo(() => {
    if (donutMode === "product" && activeShipments.length > 0) {
      const counts = new Map<string, number>();
      for (const s of activeShipments) {
        counts.set(s.product_name, (counts.get(s.product_name) ?? 0) + 1);
      }
      const total = activeShipments.length;
      return [...counts.entries()]
        .sort((a, b) => b[1] - a[1])
        .slice(0, 5)
        .map(([label, count], idx) => ({
          label,
          count,
          pct: Math.round((count / total) * 100),
          color: DONUT_COLORS[idx % DONUT_COLORS.length],
        }));
    }

    const total = Math.max(1, devices.length);
    const items = [
      { label: "Aman", count: stats.safe, color: "#89ee9d" },
      { label: "Waspada", count: stats.warning, color: "#f4c85d" },
      { label: "Kritis", count: stats.critical, color: "#f06c64" },
      { label: "Offline", count: stats.offline, color: "#626f88" },
    ].filter((i) => i.count > 0 || devices.length === 0);

    return items.map((i) => ({
      ...i,
      pct: devices.length === 0 ? 0 : Math.round((i.count / total) * 100),
    }));
  }, [donutMode, activeShipments, devices.length, stats]);

  const donutTotal = donutData.reduce((acc, d) => acc + d.count, 0);
  const activeDonut = activeDonutIdx != null ? donutData[activeDonutIdx] ?? null : null;
  const donutCenterTarget = activeDonut ? activeDonut.count : donutTotal;
  const animDonutCenter = useAnimatedNumber(donutCenterTarget, 0.34);

  // GSAP stagger entrance on donut segments when mode switches
  useEffect(() => {
    const svg = donutSvgRef.current;
    if (!svg) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const segs = svg.querySelectorAll(".donut-seg");
    if (!segs.length) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        segs,
        { opacity: 0, scale: 0.9, transformOrigin: "60px 60px" },
        { opacity: 1, scale: 1, duration: 0.42, stagger: 0.055, ease: "power3.out", clearProps: "transform" },
      );
    }, svg);
    return () => ctx.revert();
  }, [donutMode, donutData.length]);

  async function manualRefresh() {
    setRefreshing(true);
    devicesPoll.refresh();
    shipmentsPoll.refresh();
    alertsPoll.refresh();
    chartReadings.refresh();
    window.setTimeout(() => {
      setRefreshing(false);
      showToast("Data armada diperbarui");
    }, 500);
  }

  async function handleAckAlert(alertId: string) {
    try {
      await api(`/alerts/${alertId}/ack`, { method: "POST" });
      alertsPoll.refresh();
      devicesPoll.refresh();
      showToast("Peringatan ditandai sudah ditangani");
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Gagal menandai peringatan");
    }
  }

  const recentEvents = useMemo(() => allAlerts.slice(0, 3), [allAlerts]);
  const updatedTimeText = devicesPoll.updatedAt ? `Diperbarui ${clockShort(devicesPoll.updatedAt)} WIB` : "Menyambungkan...";

  return (
    <AppShell variant="dashboard">
      {devicesPoll.error && (
        <div className="note-box is-error" role="alert" style={{ marginBottom: 12 }}>
          <div>
            <b>Koneksi server terkendala</b>
            <span>{devicesPoll.error}</span>
          </div>
          <button type="button" className="btn-ghost is-sm" onClick={manualRefresh}>
            Coba lagi
          </button>
        </div>
      )}

      <OnboardingChecklist
        productCount={products.length}
        deviceCount={devices.length}
        shipmentCount={shipments.length}
        loaded={onboardingLoaded}
        canEdit={canEdit}
        onStartShipment={() => setNewShipOpen(true)}
      />

      <div className="dashboard-layout">
        {/* LEFT 2/3 COLUMN */}
        <div className="left-column">
          <div className="page-title-row">
            <h1 className="page-title">Dasbor Armada</h1>
            <button
              type="button"
              className="sync-action"
              onClick={manualRefresh}
              title="Perbarui data suhu terbaru"
            >
              <span className={`sync-pulse-dot${stats.critical > 0 ? " is-alert" : ""}`} aria-hidden="true" />
              <span>{updatedTimeText}</span>
              <RefreshCw
                size={13}
                style={{
                  opacity: 0.78,
                  transition: "transform 0.5s ease",
                  transform: refreshing ? "rotate(360deg)" : "none",
                }}
              />
            </button>
          </div>

          {/* ROW 1: HERO METRIC CARD + 2 EQUAL-HEIGHT STACKED KPI CARDS */}
          <div className="top-kpi-grid">
            <article className={`hero-card${stats.critical > 0 ? " is-alert" : ""}`}>
              <div className="hero-top">
                <div className="hero-label">
                  <span>Suhu rata-rata armada</span>
                  <span className="hero-mode-chip">
                    {stats.critical > 0 ? `${stats.critical} boks perlu tindakan` : "Ideal 0 hingga 4 \u00b0C"}
                  </span>
                </div>
                <div className="hero-value">
                  {animAvgTemp != null ? (
                    <>
                      {numId(animAvgTemp, 2)}
                      <sup>{"\u00b0C"}</sup>
                    </>
                  ) : (
                    <span className="hero-value-text">
                      {devices.length > 0 && stats.onlineCount === 0
                        ? "Semua offline"
                        : devicesPoll.data
                          ? "Belum ada suhu"
                          : "Memuat..."}
                    </span>
                  )}
                </div>
                <div className="hero-delta">
                  {devices.length > 0
                    ? stats.onlineCount > 0
                      ? `${stats.safe} dari ${stats.onlineCount} boks aktif dalam batas aman, ${activeShipments.length} pengiriman berjalan`
                      : "Semua boks sedang offline, menunggu data terbaru"
                    : "Tambahkan boks pendingin untuk mulai memantau suhu secara langsung"}
                  {stats.offline > 0 && (
                    <span className="hero-offline-note">
                      {". "}
                      {stats.offline} boks tidak dihitung (offline)
                    </span>
                  )}
                </div>
              </div>
              <div className="hero-actions">
                {canEdit &&
                  (onboardingLoaded && products.length === 0 ? (
                    <Link href="/produk/" className="btn-pill-dark">
                      <Plus size={14} strokeWidth={2.4} />
                      <span>Tambah produk pertama</span>
                    </Link>
                  ) : onboardingLoaded && devices.length === 0 ? (
                    <Link href="/perangkat/" className="btn-pill-dark">
                      <Plus size={14} strokeWidth={2.4} />
                      <span>Daftarkan boks pertama</span>
                    </Link>
                  ) : onboardingLoaded && shipments.length === 0 ? (
                    <button
                      type="button"
                      className="btn-pill-dark"
                      onClick={() => setNewShipOpen(true)}
                    >
                      <Plus size={14} strokeWidth={2.4} />
                      <span>Mulai pengiriman pertama</span>
                    </button>
                  ) : (
                    <button
                      type="button"
                      className="btn-pill-dark"
                      onClick={() => setNewShipOpen(true)}
                    >
                      <Plus size={14} strokeWidth={2.4} />
                      <span>Mulai Kirim</span>
                    </button>
                  ))}
                <Link
                  href="/simulasi/"
                  className="btn-pill-light"
                  title="Uji simulasi perubahan suhu di lapangan"
                >
                  <span>Uji Simulasi</span>
                  <span className="btn-icon-well" aria-hidden="true">
                    <Zap size={13} strokeWidth={2.3} />
                  </span>
                </Link>
              </div>
            </article>

            <div className="stacked-kpis">
              <article className="mini-kpi-card">
                <div className="mini-kpi-head">
                  <span className="mini-kpi-label">Kepatuhan suhu armada</span>
                  <span className={`trend-pill ${stats.critical > 0 ? "is-warning" : "is-safe"}`}>
                    {stats.onlineCount > 0 ? `${stats.safe} dari ${stats.onlineCount} aman` : "Semua offline"}
                  </span>
                </div>
                <div className="mini-kpi-val">
                  {stats.safePct != null ? (
                    <>
                      {numId(animSafePct ?? stats.safePct, 1)}
                      <sup>%</sup>
                    </>
                  ) : (
                    <span>-</span>
                  )}
                </div>
                <div className="mini-kpi-meter" aria-hidden="true">
                  <div
                    className={`mini-kpi-meter-fill${stats.safePct != null && stats.safePct < 80 ? " is-warning" : ""}`}
                    style={{
                      width: `${stats.safePct != null ? Math.max(4, Math.min(100, stats.safePct)) : 0}%`,
                    }}
                  />
                </div>
                <div className="mini-kpi-sub">
                  {stats.offline > 0 ? (
                    <span className="mini-kpi-note">{stats.offline} boks tidak dihitung (offline)</span>
                  ) : (
                    `${activeShipments.length} pengiriman aktif, ${products.length} profil produk terdaftar`
                  )}
                </div>
              </article>

              <Link
                href="/alerts/"
                className="mini-kpi-card is-clickable"
                aria-label={`Lihat ${activeAlerts.length} peringatan aktif`}
              >
                <div className="mini-kpi-head">
                  <span className="mini-kpi-label">Perlu perhatian</span>
                  {attentionMetric === 0 && <span className="trend-pill is-safe">Semua normal</span>}
                  {attentionMetric > 0 && stats.maxTemp != null && (
                    <span className={`trend-pill${stats.critical > 0 || activeAlerts.length > 0 ? " is-critical" : ""}`}>
                      Tertinggi {temp(stats.maxTemp)}
                    </span>
                  )}
                </div>
                <div className="mini-kpi-val">
                  {Math.round(animAttention ?? attentionMetric)}
                  <sup>{activeAlerts.length > 0 ? "peringatan" : "boks"}</sup>
                </div>
                <div className="mini-kpi-foot">
                  <span className="mini-kpi-sub">
                    {stats.critical} kritis, {stats.warning} waspada, {stats.offline} offline
                  </span>
                  <span className="mini-kpi-chevron" aria-hidden="true">
                    <ChevronRight size={15} />
                  </span>
                </div>
                {attentionMetric === 0 && stats.maxTemp != null && (
                  <span className="mini-kpi-sub">Suhu tertinggi saat ini {temp(stats.maxTemp)}</span>
                )}
              </Link>
            </div>
          </div>

          {/* PETA ARMADA */}
          {devices.length > 0 && (
            <section className="surface-card is-stack fleet-map-card" aria-label="Peta armada">
              <div className="card-header" style={{ marginBottom: 0 }}>
                <div style={{ minWidth: 0 }}>
                  <h2 className="card-title">Peta armada</h2>
                  <p className="muted" style={{ fontSize: 12.5, marginTop: 3 }}>
                    Posisi GPS langsung untuk boks seluler dan lokasi statis terdaftar untuk gudang LoRa.
                  </p>
                </div>
                {syncedDeviceId && (
                  <button
                    type="button"
                    className="reset-sync-btn"
                    onClick={() => setSyncedDeviceId(null)}
                  >
                    Tampilkan semua
                  </button>
                )}
              </div>
              <FleetMap devices={devices} focusId={syncedDeviceId ?? undefined} />
            </section>
          )}

          {/* ROW 2: ANALYTICS (PROFIL SUHU + KOMPOSISI ARMADA) */}
          <div className="analytics-grid">
            {/* Bar Chart Card */}
            <article className="surface-card">
              <div className="card-header">
                <div className="card-title-group">
                  <h2 className="card-title">
                    {syncedDeviceId && chartTargetDevice ? `Suhu ${chartTargetDevice.label}` : "Profil suhu"}
                  </h2>
                  {syncedDeviceId && (
                    <button
                      type="button"
                      className="reset-sync-btn"
                      onClick={() => setSyncedDeviceId(null)}
                    >
                      Semua armada
                    </button>
                  )}
                </div>
                <SegmentedControl
                  options={PERIOD_OPTIONS}
                  value={chartPeriod}
                  ariaLabel="Rentang waktu suhu"
                  onChange={(next) => {
                    setChartPeriod(next);
                    setActiveBarIdx(4);
                  }}
                />
              </div>

              <div className="chart-readout-bar" ref={readoutRef} aria-live="polite">
                <span className="readout-main">
                  <span
                    className={`readout-dot${selectedBar && selectedBar.val > chartThreshold ? " is-hot" : ""}`}
                    aria-hidden="true"
                  />
                  <span>{selectedBar ? temp(selectedBar.val, 2) : "Belum ada data"}</span>
                </span>
                <span className="readout-note">
                  {selectedBar ? selectedBar.note : `Batas aman ${numId(chartThreshold, 1)} \u00b0C`}
                </span>
              </div>

              <div className="bar-chart-stage">
                <div className="threshold-line" aria-hidden="true">
                  <span className="threshold-tag">Batas {numId(chartThreshold, 1)} {"\u00b0C"}</span>
                </div>
                {chartBars.length === 0 ? (
                  <div className="muted" style={{ textAlign: "center", padding: "36px 0", fontSize: 13 }}>
                    Belum ada pembacaan suhu dari boks mana pun
                  </div>
                ) : (
                  <div
                    className="bars-row"
                    style={{ gridTemplateColumns: `repeat(${chartBars.length}, minmax(0, 1fr))` }}
                  >
                    {chartBars.map((bar, idx) => {
                      const pct = Math.max(36, Math.min(96, Math.round((Math.max(0.4, bar.val) / maxBarScale) * 92)));
                      const isActive = idx === safeActiveBarIdx;
                      const isHot = bar.val > chartThreshold;
                      return (
                        <div key={idx} className={`bar-col${isActive ? " is-active" : ""}`}>
                          <button
                            type="button"
                            className={`bar-pillar${isActive ? " is-active" : ""}${isHot ? " is-hot" : ""}`}
                            style={{ height: `${pct}%` }}
                            onMouseEnter={() => setActiveBarIdx(idx)}
                            onFocus={() => setActiveBarIdx(idx)}
                            onClick={() => setActiveBarIdx(idx)}
                            aria-label={`${bar.label} suhu ${temp(bar.val)}${bar.stale ? ", data lama" : ""}`}
                          >
                            <span className="bar-ring" aria-hidden="true" />
                            <span className="bar-val">{numId(bar.val, 1)}{"\u00b0"}</span>
                          </button>
                          <span className="bar-label">
                            {bar.label}
                            {bar.stale && <small className="bar-label-note">data lama</small>}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </article>

            {/* Donut Chart Card */}
            <article className="surface-card">
              <div className="card-header">
                <h2 className="card-title">
                  {donutMode === "status" ? "Kondisi armada" : "Komposisi muatan"}
                </h2>
                <button
                  type="button"
                  className="pill-select"
                  onClick={() => {
                    setDonutMode((m) => (m === "status" ? "product" : "status"));
                    setActiveDonutIdx(null);
                  }}
                  title="Ganti tampilan komposisi"
                >
                  <span>{donutMode === "status" ? "Status" : "Produk"}</span>
                  <ChevronDown size={13} />
                </button>
              </div>

              <div className="donut-body">
                <div className="donut-stage">
                  <svg ref={donutSvgRef} className="donut-svg" viewBox="0 0 120 120" aria-label="Grafik ringkasan armada">
                    <circle cx="60" cy="60" r="44" fill="none" stroke="var(--surface-2)" strokeWidth="15" />
                    {(() => {
                      const r = 44;
                      const circ = 2 * Math.PI * r;
                      let offset = 0;
                      return donutData.map((seg, idx) => {
                        const frac = donutTotal > 0 ? seg.count / donutTotal : 0;
                        const dash = Math.max(0, frac * circ - 2.5);
                        const currOffset = offset;
                        offset += frac * circ;
                        const isActive = activeDonutIdx === idx;
                        return (
                          <circle
                            key={seg.label}
                            cx="60"
                            cy="60"
                            r={r}
                            className={`donut-seg${isActive ? " is-active" : ""}`}
                            stroke={seg.color}
                            strokeDasharray={`${dash} ${circ}`}
                            strokeDashoffset={-currOffset}
                            opacity={activeDonutIdx != null && !isActive ? 0.45 : 1}
                            onMouseEnter={() => setActiveDonutIdx(idx)}
                            onMouseLeave={() => setActiveDonutIdx(null)}
                            onClick={() => setActiveDonutIdx((curr) => (curr === idx ? null : idx))}
                          />
                        );
                      });
                    })()}
                  </svg>
                  <div className="donut-center">
                    <span className="donut-center-label">{activeDonut ? activeDonut.label : "Total"}</span>
                    <span className="donut-center-val">
                      {Math.round(animDonutCenter ?? donutCenterTarget)}
                      <sup>{donutMode === "product" ? "kirim" : "boks"}</sup>
                    </span>
                  </div>
                </div>

                <div className="donut-legend">
                  {donutData.map((seg, idx) => (
                    <button
                      key={seg.label}
                      type="button"
                      className={`legend-item${activeDonutIdx === idx ? " is-active" : ""}`}
                      onMouseEnter={() => setActiveDonutIdx(idx)}
                      onMouseLeave={() => setActiveDonutIdx(null)}
                      onClick={() => setActiveDonutIdx((curr) => (curr === idx ? null : idx))}
                    >
                      <span className="legend-bar" style={{ background: seg.color }} />
                      <span className="legend-name">{seg.label}</span>
                      <span className="legend-pct">{seg.pct}%</span>
                    </button>
                  ))}
                </div>
              </div>
            </article>
          </div>

          {/* ROW 3: RECENT TELEMETRY & ALERTS */}
          <article className="recent-card">
            <div className="card-header" style={{ marginBottom: 4 }}>
              <h2 className="card-title">
                <span>Aktivitas dan peringatan terbaru</span>
                <span className="card-count">{allAlerts.length}</span>
              </h2>
              <Link href="/alerts/" className="text-link">
                <span>Lihat semua</span>
                <ChevronRight size={14} />
              </Link>
            </div>

            {recentEvents.length === 0 ? (
              <p className="muted" style={{ padding: "14px 4px", fontSize: 13 }}>
                Belum ada kejadian atau peringatan tercatat. Semua armada berjalan tenang.
              </p>
            ) : (
              <div className="tx-list">
                {recentEvents.map((a) => {
                  const dev = devicesById.get(a.device_id);
                  return (
                    <button
                      key={a.id}
                      type="button"
                      className="tx-row"
                      style={{ width: "100%", textAlign: "left" }}
                      onClick={() => {
                        if (dev) setDossierDeviceId(dev.id);
                        else router.push("/alerts/");
                      }}
                    >
                      <span className="tx-icon">
                        {a.severity === "critical" ? (
                          <AlertTriangle size={15} color="var(--color-critical)" />
                        ) : (
                          <Thermometer size={15} color="var(--color-accent)" />
                        )}
                      </span>
                      <div style={{ minWidth: 0 }}>
                        <div className="tx-name">
                          {alertTitle(a)} pada {dev?.label ?? a.device_id}
                        </div>
                        <div className="tx-sub">{plainMessage(a, { deviceLabel: dev?.label })}</div>
                      </div>
                      <AlertBadge alert={a} />
                      <span className="tx-time">{ago(a.raised_at, now)}</span>
                      <ChevronRight size={15} className="tx-chev muted" aria-hidden="true" />
                    </button>
                  );
                })}
              </div>
            )}
          </article>
        </div>

        {/* RIGHT 1/3 COLUMN: 3D PHYSICAL FOLDER + ACTIVE SHIPMENTS LIST */}
        <aside className="right-panel" aria-label="Folder armada boks pendingin dan pengiriman aktif">
          <FolderFleetStack
            devices={devices}
            activeShipmentsByDevice={activeShipmentsByDevice}
            alerts={activeAlerts}
            now={now}
            onOpenDossier={(id) => setDossierDeviceId(id)}
            onAddDevice={() => router.push("/perangkat/")}
            canEdit={canEdit}
          />

          {/* Flat Active Shipments List */}
          <div className="subs-section">
            <div className="card-header" style={{ marginBottom: 6 }}>
              <h2 className="card-title">
                <span>Pengiriman aktif</span>
                <span className="card-count">{activeShipments.length}</span>
              </h2>
              <Link href="/shipments/" className="text-link">
                <span>Kelola</span>
                <ChevronRight size={14} />
              </Link>
            </div>

            {activeShipments.length === 0 ? (
              <div style={{ padding: "14px 4px", display: "grid", gap: 8 }}>
                <p className="muted" style={{ fontSize: 13 }}>
                  Belum ada pengiriman aktif saat ini.
                </p>
                {canEdit && (
                  <button
                    type="button"
                    className="btn-ghost is-sm"
                    style={{ justifySelf: "start" }}
                    onClick={() => setNewShipOpen(true)}
                  >
                    <Plus size={14} />
                    <span>Mulai pengiriman</span>
                  </button>
                )}
              </div>
            ) : (
              <div className="shipments-list">
                {activeShipments.slice(0, 4).map((s) => {
                  const dev = devicesById.get(s.device_id);
                  const cond = conditionStatus(s, { alerts: activeAlerts, device: dev }, now) ?? "safe";
                  return (
                    <Link key={s.id} href={`/shipments/detail/?id=${encodeURIComponent(s.id)}`} className="sub-item">
                      <span className={`sub-tile is-${cond}`}>
                        <Truck size={15} />
                      </span>
                      <div style={{ minWidth: 0 }}>
                        <div className="sub-title">{s.product_name}</div>
                        <div className="sub-meta">
                          {s.origin} menuju {s.destination}
                        </div>
                      </div>
                      <span
                        className={`sub-temp${
                          cond === "critical"
                            ? " is-alert"
                            : cond === "warning"
                              ? " is-warning"
                              : cond === "offline"
                                ? " is-offline"
                                : ""
                        }`}
                      >
                        {cond === "offline" ? "Offline" : dev ? temp(dev.temp_c) : "Aman"}
                      </span>
                      <span className="sub-chev" aria-hidden="true">
                        <ChevronRight size={15} />
                      </span>
                    </Link>
                  );
                })}
              </div>
            )}
          </div>
        </aside>
      </div>

      {/* ENLARGED TABBED FILE DOSSIER MODAL */}
      <FileDossierModal
        deviceId={dossierDeviceId}
        devices={devices}
        activeShipmentsByDevice={activeShipmentsByDevice}
        alerts={activeAlerts}
        canEdit={canEdit}
        onClose={() => setDossierDeviceId(null)}
        onSelectDevice={(id) => setDossierDeviceId(id)}
        onSyncChart={(id) => {
          setSyncedDeviceId(id);
          const dev = devicesById.get(id);
          showToast(`Grafik utama menampilkan ${dev?.label ?? "boks terpilih"}`);
        }}
        onAckAlert={handleAckAlert}
      />

      {newShipOpen && (
        <AdminEditor title="Mulai pengiriman" wide onClose={() => setNewShipOpen(false)}>
          <ShipmentForm
            devices={devices}
            products={products}
            activeShipments={activeShipments}
            loading={!devicesPoll.data || !productsPoll.data || !shipmentsPoll.data}
            loadError={devicesPoll.error || productsPoll.error || shipmentsPoll.error}
            onCancel={() => setNewShipOpen(false)}
            onCreated={(created) => {
              setNewShipOpen(false);
              shipmentsPoll.refresh();
              devicesPoll.refresh();
              alertsPoll.refresh();
              showToast(`Pengiriman ${created.product_name} ke ${created.destination} dimulai.`);
            }}
          />
        </AdminEditor>
      )}

      {toastMsg && (
        <div className="toast" role="status" aria-live="polite">
          {toastMsg}
        </div>
      )}
    </AppShell>
  );
}
