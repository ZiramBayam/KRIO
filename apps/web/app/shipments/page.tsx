"use client";

import { ChevronRight, Plus, RefreshCw, Thermometer, Truck } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { AdminEditor } from "@/components/AdminEditor";
import { AppShell } from "@/components/AppShell";
import { RouteLine } from "@/components/RouteLine";
import { SegmentedControl } from "@/components/SegmentedControl";
import { ShipmentForm } from "@/components/ShipmentForm";
import { StatusBadge } from "@/components/StatusBadge";
import { api, session, type Alert, type Device, type Product, type Shipment } from "@/lib/api";
import {
  clockShort,
  conditionStatus,
  isActiveShipment,
  lifecycleLabel,
  SHIPMENT_STATUS_LABEL,
  stamp,
  temp,
} from "@/lib/format";
import { loadAllShipmentRoutes, shipmentRoute, type SavedShipmentRoute } from "@/lib/geocode";
import { usePoll } from "@/lib/usePoll";

export default function ShipmentsPage() {
  const shipments = usePoll(() => api<Shipment[]>("/shipments"), 10000);
  const devices = usePoll(() => api<Device[]>("/devices"), 10000);
  const products = usePoll(() => api<Product[]>("/products"), 30000);
  const alerts = usePoll(() => api<Alert[]>("/alerts?status=active"), 10000);
  const [syncing, setSyncing] = useState(false);
  const canEdit = session()?.user.role !== "viewer";
  const [editor, setEditor] = useState(false);
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState<string>("all");
  const [savedRoutes, setSavedRoutes] = useState<Record<string, SavedShipmentRoute>>({});

  useEffect(() => {
    setSavedRoutes(loadAllShipmentRoutes());
  }, []);

  const rows = useMemo(() => shipments.data ?? [], [shipments.data]);
  const activeAlerts = useMemo(() => alerts.data ?? [], [alerts.data]);
  const activeShipments = useMemo(() => rows.filter(isActiveShipment), [rows]);
  const devicesById = useMemo(() => {
    const map = new Map<string, Device>();
    for (const d of devices.data ?? []) map.set(d.id, d);
    return map;
  }, [devices.data]);

  function manualRefresh() {
    setSyncing(true);
    shipments.refresh();
    devices.refresh();
    alerts.refresh();
    window.setTimeout(() => setSyncing(false), 600);
  }

  const statuses = Array.from(new Set(rows.map((s) => s.status)));
  const selected = status !== "all" && statuses.includes(status) ? status : "all";
  const list = rows.filter((s) => selected === "all" || s.status === selected);
  const filterOptions = [
    { value: "all", label: "Semua" },
    ...statuses.map((s) => ({
      value: s,
      label: SHIPMENT_STATUS_LABEL[s.toLowerCase()] ?? s,
    })),
  ];

  return (
    <AppShell>
      <div className="subpage-head">
        <div className="subpage-head-main">
          <h1 className="page-title">Pengiriman</h1>
          <p className="page-subtitle">Pantau rute, status, sisa umur simpan, dan riwayat suhu setiap pengiriman.</p>
        </div>
        <div className="subpage-actions">
          {shipments.updatedAt && (
            <button type="button" className="sync-action" onClick={manualRefresh} aria-label="Segarkan daftar pengiriman">
              <span className="sync-pulse-dot" aria-hidden="true" />
              <span>Diperbarui {clockShort(shipments.updatedAt)} WIB</span>
              <RefreshCw size={13} className={syncing ? "spin-once" : undefined} aria-hidden="true" />
            </button>
          )}
          {canEdit && (
            <button type="button" className="btn-pill-primary" onClick={() => setEditor(true)}>
              <Plus size={15} />
              <span>Mulai pengiriman</span>
            </button>
          )}
        </div>
      </div>

      {message && (
        <div className="note-box is-info" role="status" aria-live="polite">
          {message}
        </div>
      )}

      <section className="surface-card is-stack">
        <div className="card-header" style={{ marginBottom: 0, flexWrap: "wrap" }}>
          <SegmentedControl
            options={filterOptions}
            value={selected}
            ariaLabel="Status pengiriman"
            onChange={setStatus}
          />
          <span className="chip">{list.length} pengiriman</span>
        </div>

        {shipments.error && (
          <div className="note-box is-error" role="alert">
            <div>
              <b>Pengiriman belum bisa dimuat</b>
              <span>{shipments.error}</span>
            </div>
            <button type="button" className="btn-ghost is-sm" onClick={manualRefresh}>
              Coba lagi
            </button>
          </div>
        )}

        {!shipments.data && !shipments.error && <div className="skeleton-line" aria-label="Memuat pengiriman" />}

        {shipments.data && list.length === 0 && (
          <div className="note-box">
            <div>
              <b>Belum ada pengiriman</b>
              <span>
                {canEdit
                  ? "Klik tombol Mulai pengiriman untuk mencatat perjalanan pertama."
                  : "Pengiriman yang tercatat akan muncul di sini."}
              </span>
            </div>
          </div>
        )}

        {list.length > 0 && (
          <div className="bento-grid-2">
            {list.map((s) => {
              const dev = devicesById.get(s.device_id);
              const cond = conditionStatus(s, {
                alerts: activeAlerts,
                device: dev,
              });
              const routeMeta = shipmentRoute(s, savedRoutes[s.id]);
              return (
                <Link
                  key={s.id}
                  href={`/shipments/detail/?id=${encodeURIComponent(s.id)}`}
                  className="inner-panel shipment-card-link"
                >
                  <div className="shipment-card-top">
                    <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
                      <span className={`sub-tile${cond ? ` is-${cond}` : ""}`}>
                        <Truck size={15} />
                      </span>
                      <div style={{ minWidth: 0 }}>
                        <div className="shipment-card-title">{s.product_name}</div>
                        <div className="muted shipment-card-meta">
                          <span>{s.device_label}</span>
                          {s.handler_name && <span>, sopir {s.handler_name}</span>}
                        </div>
                      </div>
                    </div>
                    <div className="shipment-badge-row">
                      {dev?.temp_c != null && (
                        <span className={`shipment-temp-chip num${cond ? ` is-${cond}` : ""}`}>
                          <Thermometer size={12} aria-hidden="true" />
                          <span>{temp(dev.temp_c)}</span>
                        </span>
                      )}
                      <span className="chip">{lifecycleLabel(s)}</span>
                      {cond && <StatusBadge status={cond} />}
                    </div>
                  </div>

                  <RouteLine
                    origin={s.origin}
                    destination={s.destination}
                    distanceKm={routeMeta.distanceKm}
                  />

                  <div className="shipment-card-foot">
                    <span className="muted">Mulai {stamp(s.started_at)}</span>
                    <span className="shipment-card-cta">
                      <span>Lihat detail</span>
                      <ChevronRight size={14} className="shipment-card-chev" />
                    </span>
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </section>

      {editor && (
        <AdminEditor title="Mulai pengiriman" wide onClose={() => setEditor(false)}>
          <ShipmentForm
            devices={devices.data ?? []}
            products={products.data ?? []}
            activeShipments={activeShipments}
            loading={!shipments.data || !devices.data || !products.data}
            loadError={shipments.error || devices.error || products.error}
            onCancel={() => setEditor(false)}
            onCreated={(created) => {
              setEditor(false);
              setStatus("all");
              setMessage(`Pengiriman ${created.product_name} ke ${created.destination} dimulai.`);
              shipments.refresh();
              devices.refresh();
              alerts.refresh();
            }}
          />
        </AdminEditor>
      )}
    </AppShell>
  );
}
