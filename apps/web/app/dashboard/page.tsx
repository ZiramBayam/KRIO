"use client";

import gsap from "gsap";
import {
  AlertTriangle,
  Box,
  ChevronDown,
  ChevronRight,
  Plus,
  RefreshCw,
  Thermometer,
  Truck,
  X,
  Zap,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { AlertBadge } from "@/components/AlertBadge";
import { AppShell } from "@/components/AppShell";
import { FileDossierModal } from "@/components/FileDossierModal";
import { FolderFleetStack, sortDevicesByPriority } from "@/components/FolderFleetStack";
import { SegmentedControl } from "@/components/SegmentedControl";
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
import { ago, clockShort, deviceStatus, isActiveShipment, KIND_LABEL, numId, temp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";

type ChartPeriod = "1h" | "24h" | "forecast";
type DonutMode = "status" | "product";

const DONUT_COLORS = ["#68e4d4", "#c6f37f", "#f4c85d", "#f06c64", "#9dbce0"];

const PERIOD_OPTIONS = [
  { value: "1h" as const, label: "1 Jam" },
  { value: "24h" as const, label: "24 Jam" },
  { value: "forecast" as const, label: "1 Jam Lagi" },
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
  const [shipBusy, setShipBusy] = useState(false);
  const [shipError, setShipError] = useState("");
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

  const devices = useMemo(() => sortDevicesByPriority(devicesPoll.data ?? []), [devicesPoll.data]);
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

  const devicesById = useMemo(() => {
    const map = new Map<string, Device>();
    for (const d of devices) map.set(d.id, d);
    return map;
  }, [devices]);

  // Fleet metrics
  const stats = useMemo(() => {
    const temps = devices.map((d) => d.temp_c).filter((v): v is number => v != null);
    const avgTemp = temps.length > 0 ? temps.reduce((acc, v) => acc + v, 0) / temps.length : null;
    const maxTemp = temps.length > 0 ? Math.max(...temps) : null;
    let critical = 0;
    let warning = 0;
    let offline = 0;
    let safe = 0;
    for (const d of devices) {
      const s = deviceStatus(d);
      if (s === "critical") critical += 1;
      else if (s === "warning") warning += 1;
      else if (s === "offline") offline += 1;
      else safe += 1;
    }
    const safePct = devices.length > 0 ? (safe / devices.length) * 100 : 100;
    const attentionCount = critical + warning + offline;
    return { avgTemp, maxTemp, critical, warning, offline, safe, safePct, attentionCount };
  }, [devices]);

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
  const chartBars = useMemo(() => {
    const rows = (chartReadings.data ?? []).filter((r) => r.temp_c != null);
    const bars: { label: string; val: number; note: string }[] = [];

    if (chartPeriod === "forecast") {
      const recent = rows.slice(-3);
      for (const r of recent) {
        bars.push({
          label: clockShort(r.ts),
          val: r.temp_c,
          note: `Pembacaan terukur pukul ${clockShort(r.ts)}`,
        });
      }
      if (bars.length === 0 && chartTargetDevice?.temp_c != null) {
        bars.push({
          label: "Kini",
          val: chartTargetDevice.temp_c,
          note: "Pembacaan terakhir perangkat",
        });
      }
      const f30 = (chartForecasts.data ?? []).filter((f) => f.horizon_min === 30).at(-1);
      const f60 = (chartForecasts.data ?? []).filter((f) => f.horizon_min === 60).at(-1);
      if (f30) {
        bars.push({
          label: "+30m",
          val: f30.predicted_c,
          note: `Perkiraan 30 menit ke depan untuk pukul ${clockShort(f30.target_ts)}`,
        });
      }
      if (f60) {
        bars.push({
          label: "+60m",
          val: f60.predicted_c,
          note: `Perkiraan 60 menit ke depan untuk pukul ${clockShort(f60.target_ts)}`,
        });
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
        });
      }
      return bars;
    }

    return devices.slice(0, 5).map((d) => ({
      label: d.device_id.slice(-7),
      val: d.temp_c ?? 0,
      note: `Suhu terkini ${d.label}, batas aman ${numId(d.temp_max_c ?? 4, 1)} \u00b0C`,
    }));
  }, [chartReadings.data, chartForecasts.data, chartPeriod, chartTargetDevice, chartThreshold, devices]);

  const safeActiveBarIdx = Math.min(activeBarIdx, Math.max(0, chartBars.length - 1));
  const selectedBar = chartBars[safeActiveBarIdx] ?? null;
  const maxBarScale = useMemo(() => {
    const m = Math.max(...chartBars.map((b) => b.val), chartThreshold + 1.5, 5);
    return Math.max(4, m);
  }, [chartBars, chartThreshold]);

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

  const idleDevices = useMemo(
    () => devices.filter((d) => !activeShipmentsByDevice.has(d.id)),
    [devices, activeShipmentsByDevice],
  );

  async function submitNewShipment(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const body = {
      device_id: String(form.get("device_id") ?? ""),
      product_id: String(form.get("product_id") ?? ""),
      origin: String(form.get("origin") ?? "").trim(),
      destination: String(form.get("destination") ?? "").trim(),
    };
    if (!body.device_id || !body.product_id || !body.origin || !body.destination) {
      setShipError("Lengkapi boks pendingin, produk, kota asal, dan kota tujuan.");
      return;
    }
    setShipBusy(true);
    setShipError("");
    try {
      const created = await api<Shipment>("/shipments", { method: "POST", body: JSON.stringify(body) });
      setNewShipOpen(false);
      shipmentsPoll.refresh();
      devicesPoll.refresh();
      showToast(`Pengiriman ${created.product_name} dimulai`);
    } catch (err) {
      setShipError(err instanceof Error ? err.message : "Pengiriman belum dapat dibuat.");
    } finally {
      setShipBusy(false);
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
                    <span style={{ fontSize: 30, fontWeight: 700 }}>
                      {devicesPoll.data ? "Belum ada suhu" : "Memuat..."}
                    </span>
                  )}
                </div>
                <div className="hero-delta">
                  {devices.length > 0
                    ? `${stats.safe} dari ${devices.length} boks dalam batas aman, ${activeShipments.length} pengiriman sedang berjalan`
                    : "Tambahkan boks pendingin untuk mulai memantau suhu secara langsung"}
                </div>
              </div>
              <div className="hero-actions">
                {canEdit && (
                  <button
                    type="button"
                    className="btn-pill-dark"
                    onClick={() => {
                      setShipError("");
                      setNewShipOpen(true);
                    }}
                  >
                    <Plus size={14} strokeWidth={2.4} />
                    <span>Mulai Kirim</span>
                  </button>
                )}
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
                    {stats.safe} dari {devices.length} aman
                  </span>
                </div>
                <div className="mini-kpi-val">
                  {numId(animSafePct ?? stats.safePct, 1)}
                  <sup>%</sup>
                </div>
                <div className="mini-kpi-meter" aria-hidden="true">
                  <div
                    className={`mini-kpi-meter-fill${stats.safePct < 80 ? " is-warning" : ""}`}
                    style={{ width: `${Math.max(4, Math.min(100, stats.safePct))}%` }}
                  />
                </div>
                <div className="mini-kpi-sub">
                  {activeShipments.length} pengiriman aktif, {products.length} profil produk terdaftar
                </div>
              </article>

              <Link
                href="/alerts/"
                className="mini-kpi-card is-clickable"
                aria-label={`Lihat ${activeAlerts.length} peringatan aktif`}
              >
                <div className="mini-kpi-head">
                  <span className="mini-kpi-label">Perlu perhatian</span>
                  <span className={`trend-pill ${stats.critical > 0 || activeAlerts.length > 0 ? "is-critical" : "is-safe"}`}>
                    {stats.maxTemp != null ? `Tertinggi ${temp(stats.maxTemp)}` : "Semua normal"}
                  </span>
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
              </Link>
            </div>
          </div>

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
                    Menunggu pembacaan suhu dari perangkat.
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
                            aria-label={`${bar.label} suhu ${temp(bar.val)}`}
                          >
                            <span className="bar-ring" aria-hidden="true" />
                            <span className="bar-val">{numId(bar.val, 1)}{"\u00b0"}</span>
                          </button>
                          <span className="bar-label">{bar.label}</span>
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
                          {KIND_LABEL[a.kind] ?? a.kind} pada {dev?.label ?? a.device_id}
                        </div>
                        <div className="tx-sub">{a.message}</div>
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
                    <span>Buat pengiriman baru</span>
                  </button>
                )}
              </div>
            ) : (
              <div className="shipments-list">
                {activeShipments.slice(0, 4).map((s) => {
                  const dev = devicesById.get(s.device_id);
                  const status = dev ? deviceStatus(dev) : "safe";
                  return (
                    <Link key={s.id} href={`/shipments/detail/?id=${s.id}`} className="sub-item">
                      <span
                        className={`sub-tile${
                          status === "critical" ? " is-critical" : status === "warning" ? " is-warning" : ""
                        }`}
                      >
                        <Truck size={15} />
                      </span>
                      <div style={{ minWidth: 0 }}>
                        <div className="sub-title">{s.product_name}</div>
                        <div className="sub-meta">
                          {s.origin} menuju {s.destination}
                        </div>
                      </div>
                      <span className={`sub-temp${status === "critical" ? " is-alert" : ""}`}>
                        {dev ? temp(dev.temp_c) : "Aktif"}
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

      {/* MODAL: MULAI PENGIRIMAN BARU (REAL POST /shipments) */}
      {newShipOpen && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="new-ship-title"
          onClick={() => setNewShipOpen(false)}
        >
          <div className="modal-sheet" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3 id="new-ship-title">Mulai Pengiriman Baru</h3>
              <button
                type="button"
                className="icon-circle"
                style={{ width: 32, height: 32 }}
                onClick={() => setNewShipOpen(false)}
                aria-label="Tutup"
              >
                <X size={15} />
              </button>
            </div>
            <form onSubmit={submitNewShipment}>
              <div className="field-group">
                <label htmlFor="dash-ship-product">Komoditas hasil laut</label>
                <select id="dash-ship-product" name="product_id" className="field-input" required defaultValue={products[0]?.id ?? ""}>
                  {products.length === 0 && <option value="">Belum ada produk terdaftar</option>}
                  {products.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} (ideal {p.temp_min_c} hingga {p.temp_max_c} {"\u00b0C"})
                    </option>
                  ))}
                </select>
              </div>
              <div className="field-group">
                <label htmlFor="dash-ship-device">Boks pendingin</label>
                <select id="dash-ship-device" name="device_id" className="field-input" required defaultValue={idleDevices[0]?.id ?? devices[0]?.id ?? ""}>
                  {devices.length === 0 && <option value="">Belum ada perangkat terdaftar</option>}
                  {(idleDevices.length > 0 ? idleDevices : devices).map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.label} ({d.device_id})
                    </option>
                  ))}
                </select>
              </div>
              <div className="field-row-2">
                <div className="field-group">
                  <label htmlFor="dash-ship-origin">Kota asal</label>
                  <input id="dash-ship-origin" name="origin" className="field-input" placeholder="Misal: Cilacap" required maxLength={120} />
                </div>
                <div className="field-group">
                  <label htmlFor="dash-ship-dest">Kota tujuan</label>
                  <input id="dash-ship-dest" name="destination" className="field-input" placeholder="Misal: Muara Baru" required maxLength={120} />
                </div>
              </div>
              {shipError && (
                <div className="note-box is-error" role="alert" style={{ marginBottom: 12 }}>
                  {shipError}
                </div>
              )}
              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 14 }}>
                <button type="button" className="btn-ghost" onClick={() => setNewShipOpen(false)}>
                  Batal
                </button>
                <button type="submit" className="btn-pill-primary" disabled={shipBusy || devices.length === 0 || products.length === 0}>
                  <Box size={14} />
                  <span>{shipBusy ? "Menyimpan..." : "Mulai Pengiriman"}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {toastMsg && (
        <div className="toast" role="status" aria-live="polite">
          {toastMsg}
        </div>
      )}
    </AppShell>
  );
}
