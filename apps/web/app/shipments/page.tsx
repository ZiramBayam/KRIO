"use client";

import { ChevronRight, Plus, RefreshCw, Truck } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { AdminEditor } from "@/components/AdminEditor";
import { AppShell } from "@/components/AppShell";
import { RouteLine } from "@/components/RouteLine";
import { SegmentedControl } from "@/components/SegmentedControl";
import { StatusBadge } from "@/components/StatusBadge";
import { api, session, type Device, type Product, type Shipment } from "@/lib/api";
import {
  clockShort,
  isActiveShipment,
  SHIPMENT_STATUS_LABEL,
  shipmentStatus,
  shipmentStatusLabel,
  stamp,
} from "@/lib/format";
import { usePoll } from "@/lib/usePoll";

export default function ShipmentsPage() {
  const shipments = usePoll(() => api<Shipment[]>("/shipments"), 10000);
  const devices = usePoll(() => api<Device[]>("/devices"), 10000);
  const products = usePoll(() => api<Product[]>("/products"), 30000);
  const [busy, setBusy] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const canEdit = session()?.user.role !== "viewer";
  const [editor, setEditor] = useState(false);
  const [origin, setOrigin] = useState("");
  const [destination, setDestination] = useState("");
  const [failure, setFailure] = useState("");
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState<string>("all");

  const rows = shipments.data ?? [];
  const available = (devices.data ?? []).filter(
    (d) => !rows.some((s) => s.device_id === d.id && isActiveShipment(s)),
  );
  const ready =
    !!shipments.data &&
    !!devices.data &&
    !!products.data &&
    !shipments.error &&
    !devices.error &&
    !products.error;

  function manualRefresh() {
    setSyncing(true);
    shipments.refresh();
    devices.refresh();
    window.setTimeout(() => setSyncing(false), 600);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready) {
      setFailure("Tunggu hingga data server selesai dimuat.");
      return;
    }
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setFailure("");
    try {
      const created = await api<Shipment>("/shipments", {
        method: "POST",
        body: JSON.stringify({
          device_id: form.get("device"),
          product_id: form.get("product"),
          origin: origin.trim(),
          destination: destination.trim(),
        }),
      });
      setEditor(false);
      setStatus("all");
      setMessage(`Pengiriman ${created.product_name} dari ${created.origin} dimulai.`);
      shipments.refresh();
      devices.refresh();
    } catch (error) {
      setFailure(
        error instanceof Error && error.message.includes("active shipment")
          ? "Perangkat ini sudah memiliki pengiriman aktif."
          : error instanceof Error
            ? error.message
            : "Pengiriman belum dapat dimulai.",
      );
    } finally {
      setBusy(false);
    }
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
            <button
              type="button"
              className="btn-pill-primary"
              onClick={() => {
                setFailure("");
                setOrigin("");
                setDestination("");
                setEditor(true);
              }}
            >
              <Plus size={15} />
              <span>Mulai pengiriman</span>
            </button>
          )}
        </div>
      </div>

      {message && (
        <div className="note-box is-info" role="status">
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
          </div>
        )}

        {!shipments.data && !shipments.error && <div className="skeleton-line" aria-label="Memuat pengiriman" />}

        {shipments.data && list.length === 0 && (
          <div className="note-box">
            <div>
              <b>Belum ada pengiriman</b>
              <span>Pengiriman yang tercatat akan muncul di sini.</span>
            </div>
          </div>
        )}

        {list.length > 0 && (
          <div className="bento-grid-2">
            {list.map((s) => (
              <Link
                key={s.id}
                href={`/shipments/detail/?id=${encodeURIComponent(s.id)}`}
                className="inner-panel shipment-card-link"
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
                    <span className="sub-tile">
                      <Truck size={15} />
                    </span>
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 700, fontSize: 15, color: "var(--ink-primary)" }}>{s.product_name}</div>
                      <div className="muted" style={{ fontSize: 12.5 }}>
                        Boks {s.device_label}
                      </div>
                    </div>
                  </div>
                  <StatusBadge status={shipmentStatus(s)} />
                </div>

                <RouteLine origin={s.origin} destination={s.destination} />

                <div className="shipment-card-foot">
                  <span className="muted">
                    {shipmentStatusLabel(s)}, mulai {stamp(s.started_at)}
                  </span>
                  <span className="shipment-card-cta">
                    <span>Lihat detail</span>
                    <ChevronRight size={14} className="shipment-card-chev" />
                  </span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>

      {editor && (
        <AdminEditor title="Mulai pengiriman" onClose={() => setEditor(false)}>
          <form onSubmit={submit} style={{ display: "grid", gap: 12 }}>
            <p className="muted" style={{ fontSize: 13 }}>
              Rentang suhu produk menjadi batas peringatan selama pengiriman berjalan.
            </p>
            {(!shipments.data || !devices.data) && !shipments.error && !devices.error && (
              <div className="note-box" role="status">
                Memuat perangkat dan pengiriman dari server...
              </div>
            )}
            {(devices.error || shipments.error) && (
              <div className="note-box is-error" role="alert">
                Data server belum dapat dimuat. Tunggu pembaruan sebelum memulai pengiriman.
              </div>
            )}
            {ready && available.length === 0 && (
              <div className="note-box">
                Tidak ada perangkat tersedia. Semua perangkat terdaftar sedang memiliki pengiriman aktif.
              </div>
            )}
            <label className="field-group">
              <span>Perangkat boks pendingin</span>
              <select autoFocus required name="device" className="field-input" defaultValue="" disabled={!ready}>
                <option value="" disabled>
                  Pilih perangkat
                </option>
                {available.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.label} ({d.device_id})
                  </option>
                ))}
              </select>
            </label>
            <label className="field-group">
              <span>Komoditas produk</span>
              <select required name="product" className="field-input" defaultValue="" disabled={!ready}>
                <option value="" disabled>
                  Pilih produk
                </option>
                {(products.data ?? []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} (ideal {p.temp_min_c} hingga {p.temp_max_c} °C)
                  </option>
                ))}
              </select>
            </label>
            <label className="field-group">
              <span>Kota asal</span>
              <input
                required
                className="field-input"
                value={origin}
                maxLength={160}
                placeholder="Misal: Cilacap"
                onChange={(e) => setOrigin(e.target.value)}
              />
            </label>
            <label className="field-group">
              <span>Kota tujuan</span>
              <input
                required
                className="field-input"
                value={destination}
                maxLength={160}
                placeholder="Misal: Muara Baru"
                onChange={(e) => setDestination(e.target.value)}
              />
            </label>
            {origin.trim() && destination.trim() && (
              <div className="inner-panel">
                <RouteLine origin={origin.trim()} destination={destination.trim()} />
              </div>
            )}
            {failure && (
              <div className="note-box is-error" role="alert">
                {failure}
              </div>
            )}
            <button
              type="submit"
              className="btn-pill-primary"
              style={{ marginTop: 6 }}
              disabled={!ready || available.length === 0 || busy}
            >
              {busy ? "Memulai..." : "Mulai pengiriman"}
            </button>
          </form>
        </AdminEditor>
      )}
    </AppShell>
  );
}
