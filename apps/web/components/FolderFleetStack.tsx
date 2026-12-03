"use client";

import gsap from "gsap";
import { ArrowUpRight, ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { Alert, Device, Shipment } from "@/lib/api";
import { ago, batteryPct, conditionStatus, deviceStatus, isStale, link, numId, temp, type Status } from "@/lib/format";

type FilterKey = "all" | "critical" | "warning" | "safe";

export type FleetSheetTheme = "coral" | "amber" | "mint" | "ocean" | "slate";

export function sheetThemeFor(status: Status, idx: number): FleetSheetTheme {
  if (status === "critical") return "coral";
  if (status === "warning") return "amber";
  if (status === "offline") return "slate";
  return idx % 2 === 0 ? "mint" : "ocean";
}

function statusForFleetDevice(
  device: Device,
  activeShipmentsByDevice?: Map<string, Shipment>,
  alerts: Alert[] = [],
  now = Date.now(),
): Status {
  const activeShipment = activeShipmentsByDevice?.get(device.id);
  if (activeShipment) {
    const cond = conditionStatus(activeShipment, { alerts, device }, now);
    if (cond) return cond;
  }
  return deviceStatus(device, now);
}

export function sortDevicesByPriority(
  devices: Device[],
  activeShipmentsByDevice?: Map<string, Shipment>,
  alerts: Alert[] = [],
  now = Date.now(),
): Device[] {
  const rank: Record<Status, number> = { critical: 0, warning: 1, offline: 2, safe: 3 };
  return [...devices].sort((a, b) => {
    const diff =
      rank[statusForFleetDevice(a, activeShipmentsByDevice, alerts, now)] -
      rank[statusForFleetDevice(b, activeShipmentsByDevice, alerts, now)];
    if (diff !== 0) return diff;
    return a.label.localeCompare(b.label, "id");
  });
}

export function FolderFleetStack({
  devices,
  activeShipmentsByDevice,
  alerts = [],
  now,
  onOpenDossier,
  onAddDevice,
  canEdit,
}: {
  devices: Device[];
  activeShipmentsByDevice: Map<string, Shipment>;
  alerts?: Alert[];
  now: number;
  onOpenDossier: (deviceId: string) => void;
  onAddDevice: () => void;
  canEdit: boolean;
}) {
  const [filter, setFilter] = useState<FilterKey>("all");
  const [page, setPage] = useState(0);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [ejectingId, setEjectingId] = useState<string | null>(null);

  const filterBarRef = useRef<HTMLDivElement>(null);
  const sliderRef = useRef<HTMLSpanElement>(null);
  const slotRef = useRef<HTMLDivElement>(null);
  const sliderPositionedRef = useRef(false);
  const hasMountedRef = useRef(false);
  const chipRefs = useRef<Record<FilterKey, HTMLButtonElement | null>>({
    all: null,
    critical: null,
    warning: null,
    safe: null,
  });

  const sorted = useMemo(
    () => sortDevicesByPriority(devices, activeShipmentsByDevice, alerts, now),
    [devices, activeShipmentsByDevice, alerts, now],
  );

  const statusByDevice = useMemo(() => {
    const map = new Map<string, Status>();
    for (const d of sorted) {
      map.set(d.id, statusForFleetDevice(d, activeShipmentsByDevice, alerts, now));
    }
    return map;
  }, [sorted, activeShipmentsByDevice, alerts, now]);

  const counts = useMemo(() => {
    let critical = 0;
    let warning = 0;
    let offline = 0;
    let safe = 0;
    for (const d of sorted) {
      const s = statusByDevice.get(d.id) ?? deviceStatus(d, now);
      if (s === "critical") critical += 1;
      else if (s === "warning") warning += 1;
      else if (s === "offline") offline += 1;
      else safe += 1;
    }
    return { all: sorted.length, critical, warning, offline, safe };
  }, [sorted, statusByDevice, now]);

  const filtered = useMemo(() => {
    if (filter === "all") return sorted;
    return sorted.filter((d) => (statusByDevice.get(d.id) ?? deviceStatus(d, now)) === filter);
  }, [sorted, filter, statusByDevice, now]);

  const pageSize = 4;
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(page, totalPages - 1);

  useEffect(() => {
    if (page !== safePage) setPage(safePage);
  }, [page, safePage]);

  const visibleSlice = useMemo(
    () => filtered.slice(safePage * pageSize, safePage * pageSize + pageSize),
    [filtered, safePage],
  );

  const filterRef = useRef<FilterKey>(filter);
  filterRef.current = filter;

  // Slide filter indicator pill smoothly with GSAP
  useLayoutEffect(() => {
    const slider = sliderRef.current;
    const chip = chipRefs.current[filter];
    if (!slider || !chip) return;

    const x = chip.offsetLeft;
    const width = chip.offsetWidth;
    if (width <= 0) return;

    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced || !sliderPositionedRef.current) {
      gsap.set(slider, { x, width, opacity: 1 });
      sliderPositionedRef.current = true;
    } else {
      gsap.to(slider, { x, width, opacity: 1, duration: 0.32, ease: "power3.out", overwrite: "auto" });
    }
  }, [filter, counts.all, counts.critical, counts.warning, counts.safe]);

  // Mount-only ResizeObserver + fonts-ready resync (never cancels an active GSAP slide)
  useLayoutEffect(() => {
    const bar = filterBarRef.current;
    const slider = sliderRef.current;
    if (!bar || !slider) return;

    const snapCurrent = () => {
      if (gsap.isTweening(slider)) return;
      const chip = chipRefs.current[filterRef.current];
      if (!chip || chip.offsetWidth <= 0) return;
      gsap.set(slider, { x: chip.offsetLeft, width: chip.offsetWidth, opacity: 1 });
      sliderPositionedRef.current = true;
    };

    let lastWidth = bar.offsetWidth;
    let ro: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") {
      ro = new ResizeObserver(() => {
        const nextWidth = bar.offsetWidth;
        if (Math.abs(nextWidth - lastWidth) < 0.5) return;
        lastWidth = nextWidth;
        snapCurrent();
      });
      ro.observe(bar);
    }

    let cancelled = false;
    const onFontsDone = () => {
      if (!cancelled) snapCurrent();
    };
    if (document.fonts) {
      document.fonts.ready.then(onFontsDone);
      document.fonts.addEventListener?.("loadingdone", onFontsDone);
    }

    return () => {
      cancelled = true;
      ro?.disconnect();
      document.fonts?.removeEventListener?.("loadingdone", onFontsDone);
    };
  }, []);

  // GSAP 3D riffle stagger when switching category filter or folder page
  useEffect(() => {
    if (!hasMountedRef.current) {
      hasMountedRef.current = true;
      return;
    }
    const slot = slotRef.current;
    if (!slot) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const sheets = slot.querySelectorAll(".folder-file");
    if (!sheets.length) return;

    const ctx = gsap.context(() => {
      gsap.fromTo(
        sheets,
        { y: 26, opacity: 0 },
        {
          y: 0,
          opacity: 1,
          duration: 0.36,
          stagger: 0.048,
          ease: "power3.out",
          clearProps: "transform,opacity",
        },
      );
    }, slot);

    return () => ctx.revert();
  }, [filter, safePage]);

  const hoveredDevice = useMemo(
    () => (hoveredId ? devices.find((d) => d.id === hoveredId) ?? null : null),
    [hoveredId, devices],
  );

  function triggerPullOut(deviceId: string) {
    if (ejectingId) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) {
      onOpenDossier(deviceId);
      return;
    }
    setEjectingId(deviceId);
    window.setTimeout(() => {
      onOpenDossier(deviceId);
      window.setTimeout(() => setEjectingId(null), 220);
    }, 280);
  }

  const rangeStart = filtered.length === 0 ? 0 : safePage * pageSize + 1;
  const rangeEnd = Math.min(filtered.length, (safePage + 1) * pageSize);

  const sliderClass =
    filter === "critical"
      ? "filter-slider is-crit"
      : filter === "warning"
        ? "filter-slider is-warn"
        : filter === "safe"
          ? "filter-slider is-ok"
          : "filter-slider";

  const hoveredShip = hoveredDevice ? activeShipmentsByDevice.get(hoveredDevice.id) : undefined;

  return (
    <div className="folder-module">
      <div className="card-header" style={{ marginBottom: 10 }}>
        <h2 className="card-title">
          <span>Boks pendingin</span>
          <span className="card-count">{devices.length}</span>
        </h2>
        <div className="deck-header-actions">
          <div className="deck-pager" role="group" aria-label="Halaman berkas folder">
            <button
              type="button"
              className="deck-step-btn"
              disabled={safePage === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
              aria-label="Halaman berkas sebelumnya"
              title="Halaman sebelumnya"
            >
              <ChevronLeft size={14} />
            </button>
            <span className="deck-counter">
              {filtered.length === 0 ? "0 unit" : `${rangeStart}-${rangeEnd} dari ${filtered.length}`}
            </span>
            <button
              type="button"
              className="deck-step-btn"
              disabled={safePage >= totalPages - 1}
              onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
              aria-label="Halaman berkas berikutnya"
              title="Halaman berikutnya"
            >
              <ChevronRight size={14} />
            </button>
          </div>
          {canEdit && (
            <button
              type="button"
              className="btn-pill-light is-sm"
              onClick={onAddDevice}
              title="Kelola atau daftarkan boks pendingin baru"
            >
              <span>Tambah</span>
              <span className="btn-icon-well" aria-hidden="true">
                <Plus size={12} strokeWidth={2.6} />
              </span>
            </button>
          )}
        </div>
      </div>

      {/* Unified Sliding Filter Tray */}
      <div className="fleet-filter-bar" ref={filterBarRef} role="group" aria-label="Filter berkas armada">
        <span className={sliderClass} ref={sliderRef} aria-hidden="true" />
        {(
          [
            { key: "all", label: "Semua", cls: "", n: counts.all },
            { key: "critical", label: "Kritis", cls: "is-crit", n: counts.critical },
            { key: "warning", label: "Waspada", cls: "is-warn", n: counts.warning },
            { key: "safe", label: "Aman", cls: "is-ok", n: counts.safe },
          ] as const
        ).map((item) => (
          <button
            key={item.key}
            ref={(el) => {
              chipRefs.current[item.key] = el;
            }}
            type="button"
            className={`filter-chip ${item.cls}${filter === item.key ? " is-active" : ""}`}
            onClick={() => {
              setFilter(item.key);
              setPage(0);
            }}
          >
            <span>{item.label}</span>
            <span className="chip-n">{item.n}</span>
          </button>
        ))}
      </div>

      {/* Authentic Physical 3D Folder Stage */}
      <div
        className={`folder-stage${ejectingId ? " is-ejecting-active" : ""}`}
        aria-label="Folder berkas armada KRIO"
        onMouseLeave={() => setHoveredId(null)}
      >
        {/* Back Folder Leaf with Sloped Folder Ear */}
        <div className="folder-backplate" aria-hidden="true">
          <svg className="folder-back-svg" viewBox="0 0 360 278" preserveAspectRatio="none">
            <defs>
              <linearGradient id="krioFolderBackGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#2c3a52" />
                <stop offset="16%" stopColor="#212c40" />
                <stop offset="100%" stopColor="#141b28" />
              </linearGradient>
            </defs>
            <path
              d="M16,2 L126,2 C136,2 143,7 149,17 L156,28 L344,28 C352.8,28 359,34.5 359,43 L359,261 C359,269.8 352,277 343,277 L17,277 C8,277 1,269.8 1,261 L1,17 C1,8.7 7.7,2 16,2 Z"
              fill="url(#krioFolderBackGrad)"
              stroke="rgba(196, 222, 255, 0.24)"
              strokeWidth="1.2"
            />
          </svg>
          <span className="folder-tab-label">KRIO {devices.length} BOKS</span>
          <div className="folder-pocket-cavity" />
        </div>

        {/* Up to 4 Full-Length Matte Document Sheets Tucked Continuously Inside the Pocket */}
        <div className="folder-files-slot" ref={slotRef}>
          {visibleSlice.length === 0 ? (
            <div
              style={{
                height: "100%",
                display: "grid",
                placeItems: "center",
                padding: "0 20px 64px",
                textAlign: "center",
                color: "#c8d4e8",
                fontSize: 13,
              }}
            >
              Tidak ada boks pendingin pada kategori ini.
            </div>
          ) : (
            visibleSlice.map((device, idx) => {
              const stale = isStale(device, now);
              const status = statusByDevice.get(device.id) ?? deviceStatus(device, now);
              const theme = sheetThemeFor(status, idx);
              const shipment = activeShipmentsByDevice.get(device.id);
              const batt = batteryPct(device.batt_v);
              const isEjecting = ejectingId === device.id;
              const lastAt = device.reading_at ?? device.last_seen_at;
              const titleText = shipment ? shipment.product_name : device.label;
              const routeText = stale
                ? `Offline · Terakhir ${ago(lastAt, now)}`
                : shipment
                  ? `${shipment.origin} menuju ${shipment.destination}`
                  : `${device.label}, siaga di gudang`;

              return (
                <button
                  key={device.id}
                  type="button"
                  data-slot={idx}
                  className={`folder-file theme-${theme}${isEjecting ? " is-ejecting" : ""}`}
                  onMouseEnter={() => setHoveredId(device.id)}
                  onFocus={() => setHoveredId(device.id)}
                  onClick={() => triggerPullOut(device.id)}
                  aria-label={`Buka berkas ${device.label}, ${stale ? `offline, terakhir ${ago(lastAt, now)}` : `suhu ${temp(device.temp_c)}`}`}
                >
                  <div className="file-top-row">
                    <span className="file-id-cluster">
                      <span className="file-code">{device.device_id}</span>
                      <span className="file-name">{titleText}</span>
                    </span>
                    <span className={`file-temp${stale ? " is-offline" : ""}`}>
                      {stale ? `Offline (${temp(device.temp_c)})` : temp(device.temp_c)}
                    </span>
                  </div>

                  <div className="file-peek-body">
                    <div className="file-peek-row">
                      <span className="file-peek-route">{routeText}</span>
                      <span className="file-peek-right">
                        <span className="file-peek-eta">Terakhir {ago(lastAt, now)}</span>
                        <span className="file-peek-icon" aria-hidden="true">
                          <ArrowUpRight size={13} strokeWidth={2.4} />
                        </span>
                      </span>
                    </div>

                    <div className="file-peek-stats">
                      <div className={`file-stat-pill${status === "critical" ? " is-alert" : ""}`}>
                        <span className="file-stat-k">Rentang ideal</span>
                        <span className="file-stat-v">
                          {device.temp_min_c != null && device.temp_max_c != null
                            ? `${numId(device.temp_min_c, 0)} hingga ${numId(device.temp_max_c, 0)} °C`
                            : "Belum diatur"}
                        </span>
                      </div>
                      <div className="file-stat-pill">
                        <span className="file-stat-k">Baterai</span>
                        <span className="file-stat-v">
                          {batt != null ? `${batt}%` : device.batt_v != null ? `${numId(device.batt_v, 2)} V` : "Tidak ada"}
                        </span>
                      </div>
                      <div className="file-stat-pill">
                        <span className="file-stat-k">Jaringan</span>
                        <span className="file-stat-v">{stale ? "Terputus" : link(device.link_type)}</span>
                      </div>
                    </div>
                  </div>
                </button>
              );
            })
          )}
        </div>

        {/* Hinged 3D Front Folder Cover Leaf with Authentic Thumb Cutout */}
        <div className="folder-front-flap" aria-hidden="true">
          <svg className="folder-front-svg" viewBox="0 0 360 116" preserveAspectRatio="none">
            <defs>
              <linearGradient id="krioFolderFrontGrad" x1="0" y1="0" x2="0.15" y2="1">
                <stop offset="0%" stopColor="#354866" />
                <stop offset="48%" stopColor="#25344c" />
                <stop offset="100%" stopColor="#192436" />
              </linearGradient>
              <linearGradient id="krioFolderFrontSheen" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="rgba(255,255,255,0.13)" />
                <stop offset="45%" stopColor="rgba(255,255,255,0.02)" />
                <stop offset="100%" stopColor="rgba(0,0,0,0.18)" />
              </linearGradient>
            </defs>
            <path
              d="M17,2 L138,2 C148,2 153,13 180,13 C207,13 212,2 222,2 L343,2 C351.8,2 359,9.2 359,18 L359,98 C359,107.4 351.4,115 342,115 L18,115 C8.6,115 1,107.4 1,98 L1,18 C1,9.2 8.2,2 17,2 Z"
              fill="url(#krioFolderFrontGrad)"
              stroke="rgba(210, 232, 255, 0.3)"
              strokeWidth="1.25"
            />
            <path
              d="M17,2 L138,2 C148,2 153,13 180,13 C207,13 212,2 222,2 L343,2 C351.8,2 359,9.2 359,18 L359,98 C359,107.4 351.4,115 342,115 L18,115 C8.6,115 1,107.4 1,98 L1,18 C1,9.2 8.2,2 17,2 Z"
              fill="url(#krioFolderFrontSheen)"
            />
            <line x1="20" y1="101" x2="340" y2="101" stroke="rgba(255,255,255,0.08)" strokeWidth="1" />
            <line x1="20" y1="105" x2="340" y2="105" stroke="rgba(0,0,0,0.34)" strokeWidth="1" />
          </svg>

          <div className="folder-flap-content">
            <div className="flap-left">
              <div className="flap-main-line">
                {hoveredDevice
                  ? hoveredShip
                    ? `${hoveredDevice.label}, ${hoveredShip.product_name}`
                    : hoveredDevice.label
                  : "Berkas Armada Aktif"}
              </div>
              <div className="flap-sub-line">
                {hoveredDevice
                  ? isStale(hoveredDevice, now)
                    ? `Terputus, terakhir ${ago(hoveredDevice.reading_at ?? hoveredDevice.last_seen_at, now)}`
                    : hoveredShip
                      ? `${hoveredShip.origin} menuju ${hoveredShip.destination}`
                      : `Kode ${hoveredDevice.device_id}, ${link(hoveredDevice.link_type)}`
                  : `${counts.critical} kritis, ${counts.warning} waspada, ${counts.offline} offline, ${counts.safe} aman`}
              </div>
            </div>
            <div className="flap-right-badge">
              {hoveredDevice
                ? isStale(hoveredDevice, now)
                  ? "Offline"
                  : temp(hoveredDevice.temp_c)
                : `${devices.length} unit`}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
