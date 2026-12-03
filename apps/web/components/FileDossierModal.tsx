"use client";

import gsap from "gsap";
import { BarChart3, Check, ChevronLeft, ChevronRight, ExternalLink, Truck, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, type Alert, type Device, type Forecast, type Reading, type ShelfLife, type Shipment } from "@/lib/api";
import { ago, batteryPct, clockShort, deviceStatus, isStale, linkLong, numId, signalText, STATUS, temp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";
import { freshForecasts } from "./ForecastPanel";
import { sheetThemeFor } from "./FolderFleetStack";
import { SignalBars } from "./SignalBars";
import { StatusBadge } from "./StatusBadge";

function adviceFor(device: Device, status: ReturnType<typeof deviceStatus>, activeAlerts: Alert[]): string {
  if (status === "offline") {
    return "Perangkat tidak mengirim data terbaru. Periksa daya baterai dan jangkauan sinyal di sekitar boks pendingin.";
  }
  if (status === "critical") {
    if (activeAlerts.some((a) => a.kind === "PINTU_DIBUKA")) {
      return "Pintu boks terdeteksi terbuka dan suhu melewati batas. Hubungi pengemudi untuk menutup rapat boks segera.";
    }
    return "Suhu sudah melewati batas aman produk. Pastikan mesin pendingin menyala penuh atau tambahkan es gel di titik transit terdekat.";
  }
  if (status === "warning") {
    return "Suhu mendekati batas atas ideal. Hindari membuka pintu boks agar suhu tidak terus meningkat.";
  }
  return "Suhu stabil di dalam rentang ideal produk. Tidak ada tindakan darurat yang diperlukan.";
}

export function FileDossierModal({
  deviceId,
  devices,
  activeShipmentsByDevice,
  alerts,
  canEdit,
  onClose,
  onSelectDevice,
  onSyncChart,
  onAckAlert,
}: {
  deviceId: string | null;
  devices: Device[];
  activeShipmentsByDevice: Map<string, Shipment>;
  alerts: Alert[];
  canEdit: boolean;
  onClose: () => void;
  onSelectDevice: (id: string) => void;
  onSyncChart: (deviceId: string) => void;
  onAckAlert: (alertId: string) => Promise<void>;
}) {
  const backdropRef = useRef<HTMLDivElement>(null);
  const wrapperRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const sparkPathRef = useRef<SVGPathElement>(null);
  const sparkAreaRef = useRef<SVGPathElement>(null);
  const sparkSvgRef = useRef<SVGSVGElement>(null);
  const journeyFillRef = useRef<HTMLDivElement>(null);
  const ttiFillRef = useRef<HTMLDivElement>(null);
  const isAnimatingRef = useRef(false);
  const closingRef = useRef(false);

  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [busyAck, setBusyAck] = useState(false);

  const index = useMemo(() => (deviceId ? devices.findIndex((d) => d.id === deviceId) : -1), [deviceId, devices]);
  const device = index >= 0 ? devices[index] : null;
  const shipment = device ? activeShipmentsByDevice.get(device.id) ?? null : null;
  const deviceAlerts = useMemo(
    () => (device ? alerts.filter((a) => a.device_id === device.id && !a.resolved_at) : []),
    [alerts, device],
  );

  // Fetch last 6 hours of readings + forecasts + Arrhenius shelf life for the selected dossier
  const readings = usePoll(
    () => {
      if (!device) return Promise.resolve<Reading[]>([]);
      const end = new Date();
      const start = new Date(end.getTime() - 6 * 3600_000);
      const q = new URLSearchParams({
        device_id: device.id,
        from: start.toISOString(),
        to: end.toISOString(),
        bucket: "5m",
      });
      return api<Reading[]>(`/readings?${q}`);
    },
    15000,
    [device?.id],
  );

  const forecasts = usePoll(
    () => {
      if (!device) return Promise.resolve<Forecast[]>([]);
      const from = new Date(Date.now() - 2 * 3600_000).toISOString();
      const q = new URLSearchParams({ device_id: device.id, from });
      return api<Forecast[]>(`/forecasts?${q}`);
    },
    15000,
    [device?.id],
  );

  const shelf = usePoll(
    () => {
      if (!shipment || shipment.id.startsWith("mock-")) return Promise.resolve<ShelfLife | null>(null);
      return api<ShelfLife>(`/shipments/${encodeURIComponent(shipment.id)}/shelf-life`);
    },
    15000,
    [shipment?.id],
  );

  const requestClose = useCallback(() => {
    if (closingRef.current) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced || !wrapperRef.current || !backdropRef.current) {
      onClose();
      return;
    }
    closingRef.current = true;
    const tl = gsap.timeline({
      onComplete: () => {
        closingRef.current = false;
        onClose();
      },
    });
    tl.to(wrapperRef.current, { y: 22, scale: 0.96, opacity: 0, duration: 0.2, ease: "power2.in" }, 0);
    tl.to(backdropRef.current, { opacity: 0, duration: 0.2, ease: "power2.in" }, 0);
  }, [onClose]);

  const step = useCallback(
    (dir: -1 | 1) => {
      if (devices.length <= 1 || index < 0 || isAnimatingRef.current) return;
      const nextIdx = (index + dir + devices.length) % devices.length;
      const nextId = devices[nextIdx].id;
      setHoverIdx(null);

      const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (reduced || !stageRef.current) {
        onSelectDevice(nextId);
        return;
      }

      isAnimatingRef.current = true;
      gsap.to(stageRef.current, {
        x: -dir * 28,
        opacity: 0,
        duration: 0.14,
        ease: "power2.in",
        onComplete: () => {
          onSelectDevice(nextId);
          if (stageRef.current) {
            gsap.fromTo(
              stageRef.current,
              { x: dir * 28, opacity: 0 },
              {
                x: 0,
                opacity: 1,
                duration: 0.26,
                ease: "power3.out",
                clearProps: "transform",
                onComplete: () => {
                  isAnimatingRef.current = false;
                },
              },
            );
          } else {
            isAnimatingRef.current = false;
          }
        },
      });
    },
    [devices, index, onSelectDevice],
  );

  // Smooth GSAP entrance on open
  useEffect(() => {
    if (!device || !wrapperRef.current || !backdropRef.current) return;
    closingRef.current = false;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(backdropRef.current, { opacity: 0 }, { opacity: 1, duration: 0.22, ease: "power2.out" });
      gsap.fromTo(
        wrapperRef.current,
        { y: 28, scale: 0.96, opacity: 0 },
        { y: 0, scale: 1, opacity: 1, duration: 0.34, ease: "power3.out", clearProps: "transform" },
      );
    });
    return () => ctx.revert();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [Boolean(device)]);

  // Keyboard navigation (Escape, ArrowLeft, ArrowRight) with proper deps
  useEffect(() => {
    if (!device) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") requestClose();
      else if (e.key === "ArrowLeft" && devices.length > 1) step(-1);
      else if (e.key === "ArrowRight" && devices.length > 1) step(1);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [device, devices.length, requestClose, step]);

  // Build compact sparkline points (last 8 measured points + 60m forecast if available)
  const sparkPoints = useMemo(() => {
    const raw = (readings.data ?? []).filter((r) => r.temp_c != null);
    const stepSize = Math.max(1, Math.floor(raw.length / 8));
    const pts: { label: string; val: number; isForecast?: boolean }[] = [];
    for (let i = 0; i < raw.length; i += stepSize) {
      pts.push({ label: clockShort(raw[i].ts), val: raw[i].temp_c });
    }
    if (raw.length > 0 && pts.at(-1)?.label !== clockShort(raw[raw.length - 1].ts)) {
      pts.push({ label: clockShort(raw[raw.length - 1].ts), val: raw[raw.length - 1].temp_c });
    }
    if (pts.length === 0 && device?.temp_c != null) {
      pts.push({ label: "Saat ini", val: device.temp_c });
    }
    if (!device || !isStale(device)) {
      const f60 = freshForecasts(forecasts.data).filter((f) => f.horizon_min === 60).at(-1);
      if (f60) {
        pts.push({ label: "Prediksi 1 jam", val: f60.predicted_c, isForecast: true });
      }
    }
    return pts.slice(-9);
  }, [readings.data, forecasts.data, device]);

  const remainingPct = shelf.data?.remaining_pct ?? null;
  const ttiTargetPct = remainingPct != null ? Math.max(4, Math.min(100, remainingPct)) : 0;

  // GSAP sparkline SVG stroke draw-in + dot pop + animated progress bars
  useEffect(() => {
    if (!device) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const ctx = gsap.context(() => {
      const pathEl = sparkPathRef.current;
      if (pathEl && typeof pathEl.getTotalLength === "function") {
        const len = pathEl.getTotalLength();
        if (len > 0) {
          gsap.fromTo(
            pathEl,
            { strokeDasharray: len, strokeDashoffset: len },
            { strokeDashoffset: 0, duration: 0.62, ease: "power2.out" },
          );
        }
      }
      if (sparkAreaRef.current) {
        gsap.fromTo(sparkAreaRef.current, { opacity: 0 }, { opacity: 1, duration: 0.55, delay: 0.14, ease: "power2.out" });
      }
      if (sparkSvgRef.current) {
        const dots = sparkSvgRef.current.querySelectorAll(".spark-dot");
        if (dots.length) {
          gsap.fromTo(
            dots,
            { scale: 0, transformOrigin: "center" },
            { scale: 1, duration: 0.28, stagger: 0.04, delay: 0.18, ease: "back.out(2)" },
          );
        }
      }
      if (journeyFillRef.current) {
        gsap.fromTo(
          journeyFillRef.current,
          { width: "0%" },
          { width: "62%", duration: 0.58, ease: "power3.out" },
        );
      }
      if (ttiFillRef.current && ttiTargetPct > 0) {
        gsap.fromTo(
          ttiFillRef.current,
          { width: "0%" },
          { width: `${ttiTargetPct}%`, duration: 0.6, ease: "power3.out" },
        );
      }
    });

    return () => ctx.revert();
  }, [device?.id, sparkPoints.length, ttiTargetPct, Boolean(shipment)]);

  if (!device) return null;

  const stale = isStale(device);
  const status = deviceStatus(device);
  const theme = sheetThemeFor(status, Math.max(0, index));
  const batt = batteryPct(device.batt_v);
  const maxThreshold = device.temp_max_c ?? 4;

  // Compute SVG sparkline coordinates + smooth area fill
  const svgW = 340;
  const svgH = 108;
  const padX = 16;
  const padY = 14;
  const baseY = svgH - 18;
  const vals = sparkPoints.map((p) => p.val);
  const minVal = Math.min(...vals, device.temp_min_c ?? 0, 0) - 0.6;
  const maxVal = Math.max(...vals, maxThreshold, 4.5) + 0.6;
  const spanY = Math.max(1, maxVal - minVal);
  const toX = (i: number) =>
    sparkPoints.length <= 1 ? svgW / 2 : padX + (i / (sparkPoints.length - 1)) * (svgW - padX * 2);
  const toY = (v: number) => padY + ((maxVal - v) / spanY) * (baseY - padY);
  const threshY = toY(maxThreshold);

  const linePath = sparkPoints
    .map((p, i) => `${i === 0 ? "M" : "L"}${toX(i).toFixed(1)},${toY(p.val).toFixed(1)}`)
    .join(" ");
  const areaPath =
    sparkPoints.length > 1
      ? `${linePath} L${toX(sparkPoints.length - 1).toFixed(1)},${baseY.toFixed(1)} L${toX(0).toFixed(1)},${baseY.toFixed(1)} Z`
      : "";
  const strokeColor = status === "critical" ? "var(--color-critical)" : stale ? "var(--color-offline)" : "var(--color-primary)";
  const activeSpark = hoverIdx != null && sparkPoints[hoverIdx] ? sparkPoints[hoverIdx] : sparkPoints.at(-1);
  const midIdx = sparkPoints.length >= 5 ? Math.floor((sparkPoints.length - 1) / 2) : -1;

  async function handleAck() {
    const target = deviceAlerts[0];
    if (!target) return;
    setBusyAck(true);
    try {
      await onAckAlert(target.id);
    } finally {
      setBusyAck(false);
    }
  }

  return (
    <div
      ref={backdropRef}
      className="file-dossier-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="fd-dossier-title"
      onClick={requestClose}
    >
      <div className="file-dossier-wrapper" ref={wrapperRef} onClick={(e) => e.stopPropagation()}>
        {/* Protruding Physical File Tab */}
        <div className={`file-dossier-tab theme-${theme}`}>
          <span className="fd-tab-dot" aria-hidden="true" />
          <span className="num">Berkas {device.device_id}</span>
          <span className="fd-tab-pos">
            {index + 1} dari {devices.length}
          </span>
        </div>

        <article className="file-dossier-sheet">
          <div className="fd-stage-content" ref={stageRef}>
            <div className="fd-header">
              <div>
                <div className="fd-meta-line">
                  <StatusBadge status={status} />
                  {stale && <span className="chip">Data lama</span>}
                  <span className="fd-net-label">
                    {stale
                      ? `Terputus · terakhir ${ago(device.reading_at ?? device.last_seen_at)}`
                      : `${signalText(device.rssi)}, diperbarui ${ago(device.last_seen_at)}`}
                  </span>
                </div>
                <h3 id="fd-dossier-title" className="fd-title">
                  {shipment ? shipment.product_name : device.label}
                </h3>
                <div className="fd-vessel-line">
                  {shipment
                    ? `${device.label}, kode ${device.device_id}${shipment.handler_name ? ` · Penanggung jawab: ${shipment.handler_name}` : ""}`
                    : `Kode perangkat ${device.device_id}, belum ada pengiriman aktif`}
                </div>
              </div>

              <div className="fd-header-right">
                <div className="fd-nav-cluster">
                  {devices.length > 1 && (
                    <>
                      <button
                        type="button"
                        className="fd-icon-btn"
                        onClick={() => step(-1)}
                        title="Berkas sebelumnya"
                        aria-label="Berkas sebelumnya"
                      >
                        <ChevronLeft size={16} />
                      </button>
                      <button
                        type="button"
                        className="fd-icon-btn"
                        onClick={() => step(1)}
                        title="Berkas berikutnya"
                        aria-label="Berkas berikutnya"
                      >
                        <ChevronRight size={16} />
                      </button>
                    </>
                  )}
                  <button
                    type="button"
                    className="fd-icon-btn"
                    onClick={requestClose}
                    title="Tutup berkas"
                    aria-label="Tutup berkas"
                  >
                    <X size={15} />
                  </button>
                </div>

                <div className="fd-temp-readout">
                  <div className={`fd-temp-big${stale ? " is-stale-temp" : ""}`}>
                    {device.temp_c != null ? (
                      <>
                        {numId(device.temp_c, 1)}
                        <sup>{"\u00b0C"}</sup>
                      </>
                    ) : (
                      "Tidak ada"
                    )}
                  </div>
                  <div className="fd-temp-range">
                    {stale
                      ? `Data terakhir ${ago(device.reading_at ?? device.last_seen_at)}`
                      : device.temp_min_c != null && device.temp_max_c != null
                        ? `Ideal ${numId(device.temp_min_c, 0)} hingga ${numId(device.temp_max_c, 0)} \u00b0C`
                        : STATUS[status].hint}
                  </div>
                </div>
              </div>
            </div>

            <div className="fd-body">
              {/* Structured Journey Bar when active shipment exists */}
              {shipment ? (
                <div className="fd-journey-card">
                  <div className="fd-journey-point">
                    <span className="fd-journey-eyebrow">Asal muatan</span>
                    <strong className="fd-journey-city">{shipment.origin}</strong>
                  </div>
                  <div className="fd-journey-track-wrap">
                    <div className="fd-journey-meta">
                      <span>Pengiriman aktif</span>
                      <span>Dimulai {ago(shipment.started_at)}</span>
                    </div>
                    <div className="fd-journey-track">
                      <div className="fd-journey-fill" ref={journeyFillRef} style={{ width: "62%" }}>
                        <span className="fd-journey-pin" aria-hidden="true" />
                      </div>
                    </div>
                  </div>
                  <div className="fd-journey-point is-dest">
                    <span className="fd-journey-eyebrow">Tujuan kirim</span>
                    <strong className="fd-journey-city">{shipment.destination}</strong>
                  </div>
                </div>
              ) : (
                <div className="note-box">
                  <div>
                    <b>Boks dalam kondisi siaga</b>
                    <span>Belum terhubung dengan pengiriman aktif. Anda dapat memilih boks ini saat memulai pengiriman baru.</span>
                  </div>
                </div>
              )}

              {/* 2-Column Rich Detail Grid */}
              <div className="fd-analytics-split">
                <div className="fd-spark-card">
                  <div className="fd-spark-head">
                    <span className="fd-spark-title">Riwayat suhu dan perkiraan</span>
                    <span className="fd-spark-note">
                      {activeSpark
                        ? `${activeSpark.label} ${numId(activeSpark.val, 1)} \u00b0C`
                        : `Batas ${numId(maxThreshold, 1)} \u00b0C`}
                    </span>
                  </div>
                  <div className="fd-spark-wrap">
                    {sparkPoints.length > 0 ? (
                      <svg
                        ref={sparkSvgRef}
                        viewBox={`0 0 ${svgW} ${svgH}`}
                        width="100%"
                        height="100%"
                        role="img"
                        aria-label="Grafik riwayat suhu perangkat"
                      >
                        <defs>
                          <linearGradient id="fdSparkAreaGrad" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="0%" stopColor={strokeColor} stopOpacity="0.28" />
                            <stop offset="100%" stopColor={strokeColor} stopOpacity="0.0" />
                          </linearGradient>
                        </defs>
                        <line
                          x1={padX}
                          y1={threshY}
                          x2={svgW - padX}
                          y2={threshY}
                          stroke="var(--color-warning)"
                          strokeDasharray="4 4"
                          strokeOpacity="0.65"
                        />
                        {areaPath && (
                          <path ref={sparkAreaRef} className="spark-area" d={areaPath} fill="url(#fdSparkAreaGrad)" />
                        )}
                        {sparkPoints.length > 1 && (
                          <path
                            ref={sparkPathRef}
                            className="spark-line"
                            d={linePath}
                            fill="none"
                            stroke={strokeColor}
                            strokeWidth="2.5"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                          />
                        )}
                        {sparkPoints.map((pt, i) => {
                          const cx = toX(i);
                          const cy = toY(pt.val);
                          const isHot = pt.val > maxThreshold;
                          const isHovered = hoverIdx === i;
                          return (
                            <g key={`${pt.label}-${i}`}>
                              {isHovered && (
                                <line
                                  x1={cx}
                                  y1={padY - 4}
                                  x2={cx}
                                  y2={baseY}
                                  stroke="var(--border-strong)"
                                  strokeDasharray="2 3"
                                />
                              )}
                              <circle
                                className="spark-dot"
                                cx={cx}
                                cy={cy}
                                r={isHovered ? 5.5 : 3.5}
                                fill={
                                  pt.isForecast
                                    ? "var(--color-warning)"
                                    : isHot
                                      ? "var(--color-critical)"
                                      : "var(--color-accent)"
                                }
                                stroke="var(--surface-2)"
                                strokeWidth="1.5"
                                style={{ pointerEvents: "none" }}
                              />
                              {/* Generous invisible hover hit target */}
                              <circle
                                className="spark-hit"
                                cx={cx}
                                cy={cy}
                                r={14}
                                fill="transparent"
                                style={{ cursor: "pointer" }}
                                onMouseEnter={() => setHoverIdx(i)}
                                onMouseLeave={() => setHoverIdx(null)}
                              />
                              {(i === 0 || i === midIdx || i === sparkPoints.length - 1) && (
                                <text
                                  x={cx}
                                  y={svgH - 2}
                                  textAnchor={i === 0 ? "start" : i === sparkPoints.length - 1 ? "end" : "middle"}
                                  fill="var(--ink-muted)"
                                  fontSize="10"
                                  fontFamily="var(--font-mono)"
                                >
                                  {pt.label}
                                </text>
                              )}
                            </g>
                          );
                        })}
                      </svg>
                    ) : (
                      <p className="muted" style={{ fontSize: 12.5, paddingTop: 28 }}>
                        Belum ada data riwayat suhu dalam 6 jam terakhir.
                      </p>
                    )}
                  </div>
                </div>

                <div className="fd-health-card">
                  <div>
                    <div className="fd-tti-row">
                      <span className="fd-tti-label">Estimasi sisa umur simpan</span>
                      <strong className="fd-tti-val">
                        {remainingPct != null ? `${numId(remainingPct, 1)}%` : "Tidak ada"}
                      </strong>
                    </div>
                    <div className="fd-tti-track" aria-hidden="true">
                      <div
                        ref={ttiFillRef}
                        className={`fd-tti-fill${
                          remainingPct != null && remainingPct < 50
                            ? " is-critical"
                            : remainingPct != null && remainingPct < 75
                              ? " is-warning"
                              : ""
                        }`}
                        style={{ width: `${ttiTargetPct}%` }}
                      />
                    </div>
                    <div className="fd-safe-hours">
                      {shelf.data?.mkt_c != null
                        ? `Suhu rata-rata kinetik ${temp(shelf.data.mkt_c)} (perkiraan literatur)`
                        : shipment
                          ? "Menunggu pembacaan suhu untuk estimasi umur simpan"
                          : "Aktif saat boks dipakai dalam pengiriman"}
                    </div>
                  </div>
                  <div className="fd-advice-box">
                    <span className="fd-advice-label">Saran tindakan</span>
                    <p className="fd-advice-text">{adviceFor(device, status, deviceAlerts)}</p>
                  </div>
                </div>
              </div>

              {/* 4-Tile Clean Spec Sheet */}
              <div className="fd-specs-grid">
                <div className="fd-spec">
                  <span className="fd-spec-label">Baterai</span>
                  <strong className="fd-spec-val">
                    {batt != null ? `${batt}% (${numId(device.batt_v!, 2)} V)` : "Tidak ada"}
                  </strong>
                </div>
                <div className="fd-spec">
                  <span className="fd-spec-label">Kelembapan</span>
                  <strong className="fd-spec-val">
                    {device.rh_pct != null ? `${numId(device.rh_pct, 0)}%` : "Tidak ada"}
                  </strong>
                </div>
                <div className="fd-spec">
                  <span className="fd-spec-label">Kekuatan sinyal</span>
                  <strong className="fd-spec-val">
                    <SignalBars rssi={device.rssi} offline={stale} />
                    {!stale && <span>{device.rssi != null ? `${device.rssi} dBm` : "Kosong"}</span>}
                  </strong>
                </div>
                <div className="fd-spec">
                  <span className="fd-spec-label">Peringatan aktif</span>
                  <strong className="fd-spec-val">{deviceAlerts.length} kejadian</strong>
                </div>
              </div>

              <div className="fd-footer">
                <span className="fd-footer-hint">{linkLong(device.link_type)}</span>
                <div className="fd-footer-actions">
                  <button
                    type="button"
                    className="btn-ghost is-sm"
                    onClick={() => {
                      onSyncChart(device.id);
                      requestClose();
                    }}
                  >
                    <BarChart3 size={14} />
                    <span>Grafik Utama</span>
                  </button>
                  <Link href={`/devices/?id=${device.id}`} className="btn-ghost is-sm" onClick={onClose}>
                    <ExternalLink size={14} />
                    <span>Detail Perangkat</span>
                  </Link>
                  {shipment && (
                    <Link href={`/shipments/detail/?id=${shipment.id}`} className="btn-ghost is-sm" onClick={onClose}>
                      <Truck size={14} />
                      <span>Detail Pengiriman</span>
                    </Link>
                  )}
                  {deviceAlerts.length > 0 && canEdit && (
                    <button
                      type="button"
                      className="btn-pill-primary is-sm"
                      disabled={busyAck}
                      onClick={handleAck}
                    >
                      <Check size={14} />
                      <span>{busyAck ? "Menyimpan..." : "Tandai Ditangani"}</span>
                    </button>
                  )}
                </div>
              </div>
            </div>
          </div>
        </article>
      </div>
    </div>
  );
}
