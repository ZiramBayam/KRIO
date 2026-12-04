"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { hasLocation } from "@/components/mapMarker";
import { RouteLine } from "@/components/RouteLine";
import { RouteLocationPicker } from "@/components/RouteLocationPicker";
import { api, ApiError, type Device, type Product, type Shipment } from "@/lib/api";
import { isActiveShipment } from "@/lib/format";
import { haversineKm, type GeoPoint } from "@/lib/geocode";
import { toDateTimeLocalValue } from "@/lib/useTimeRange";

export interface ShipmentFormProps {
  devices: Device[];
  products: Product[];
  onCreated: (shipment: Shipment) => void;
  onCancel: () => void;
  activeShipments?: Shipment[];
  loading?: boolean;
  loadError?: string | null;
}

export function ShipmentForm({
  devices,
  products,
  onCreated,
  onCancel,
  activeShipments,
  loading = false,
  loadError = null,
}: ShipmentFormProps) {
  const [fetchedShipments, setFetchedShipments] = useState<Shipment[] | null>(null);
  const [deviceId, setDeviceId] = useState("");
  const [productId, setProductId] = useState("");
  const [origin, setOrigin] = useState("");
  const [destination, setDestination] = useState("");
  const [originPoint, setOriginPoint] = useState<GeoPoint | null>(null);
  const [destinationPoint, setDestinationPoint] = useState<GeoPoint | null>(null);
  const [handlerName, setHandlerName] = useState("");
  const [startedAt, setStartedAt] = useState("");
  const [defaultStartedAt] = useState(() => toDateTimeLocalValue(Date.now()));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (activeShipments !== undefined) return;
    let alive = true;
    api<Shipment[]>("/shipments")
      .then((rows) => {
        if (alive) setFetchedShipments(rows.filter(isActiveShipment));
      })
      .catch(() => {
        if (alive) setFetchedShipments([]);
      });
    return () => {
      alive = false;
    };
  }, [activeShipments]);

  const activeDeviceIds = useMemo(() => {
    const source = activeShipments ?? fetchedShipments ?? [];
    const ids = new Set<string>();
    for (const s of source) {
      if (isActiveShipment(s)) ids.add(s.device_id);
    }
    return ids;
  }, [activeShipments, fetchedShipments]);

  const availableDevices = useMemo(
    () => devices.filter((d) => !activeDeviceIds.has(d.id)),
    [devices, activeDeviceIds],
  );

  const selectedDevice = useMemo(
    () => devices.find((d) => d.id === deviceId) ?? null,
    [devices, deviceId],
  );

  const devicePoint = useMemo(() => {
    if (!selectedDevice || !hasLocation(selectedDevice)) return null;
    return { lat: selectedDevice.lat, lon: selectedDevice.lon, label: selectedDevice.label };
  }, [selectedDevice]);

  const routeDistanceKm = useMemo(() => {
    if (!originPoint || !destinationPoint) return null;
    return haversineKm(originPoint, destinationPoint);
  }, [originPoint, destinationPoint]);

  useEffect(() => {
    if (!deviceId || activeDeviceIds.has(deviceId) || !devices.some((d) => d.id === deviceId)) {
      setDeviceId(availableDevices[0]?.id ?? "");
    }
  }, [deviceId, activeDeviceIds, devices, availableDevices]);

  useEffect(() => {
    if (!productId || !products.some((p) => p.id === productId)) {
      setProductId(products[0]?.id ?? "");
    }
  }, [productId, products]);

  const missingDevices = !loading && !loadError && devices.length === 0;
  const missingProducts = !loading && !loadError && products.length === 0;
  const allDevicesBusy = !loading && !loadError && devices.length > 0 && availableDevices.length === 0;
  const canSubmit = !loading && !loadError && !missingDevices && !missingProducts && !allDevicesBusy && !busy;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canSubmit) return;

    const cleanOrigin = origin.trim();
    const cleanDestination = destination.trim();
    const cleanHandler = handlerName.trim();

    if (!deviceId || !productId || !cleanOrigin || !cleanDestination) {
      setError("Lengkapi perangkat boks pendingin, produk, lokasi asal, dan lokasi tujuan.");
      return;
    }

    const start = startedAt ? new Date(startedAt) : null;
    if (start && start.getTime() > Date.now()) {
      setError("Waktu mulai tidak boleh melewati waktu sekarang.");
      return;
    }
    if (start && start.getTime() < Date.now() - 30 * 24 * 60 * 60 * 1000) {
      setError("Waktu mulai maksimal 30 hari yang lalu.");
      return;
    }
    if (routeDistanceKm != null && routeDistanceKm > 20000) {
      setError("Jarak rute tidak boleh lebih dari 20.000 km. Periksa kembali kedua titik.");
      return;
    }

    setBusy(true);
    setError("");
    try {
      const created = await api<Shipment>("/shipments", {
        method: "POST",
        body: JSON.stringify({
          device_id: deviceId,
          product_id: productId,
          origin: cleanOrigin,
          destination: cleanDestination,
          handler_name: cleanHandler || null,
          started_at: start?.toISOString(),
          origin_lat: originPoint?.lat,
          origin_lon: originPoint?.lon,
          destination_lat: destinationPoint?.lat,
          destination_lon: destinationPoint?.lon,
          route_distance_km: routeDistanceKm,
        }),
      });
      onCreated(created);
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 409 && err.message === "Shipment overlaps another shipment on this device") {
          setError("Waktu ini bertabrakan dengan pengiriman lain pada boks yang sama.");
        } else if (err.status === 409) {
          setError("Perangkat ini masih punya pengiriman aktif. Selesaikan dulu pengiriman sebelumnya.");
        } else if (err.status === 404) {
          setError("Perangkat atau produk tidak ditemukan. Muat ulang halaman.");
        } else {
          setError("Pengiriman belum dapat dimulai. Periksa kembali isian dan coba lagi.");
        }
      } else {
        setError("Pengiriman belum dapat dimulai. Coba lagi.");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} style={{ display: "grid", gap: 14 }} aria-busy={busy}>
      <p className="muted" style={{ fontSize: 13 }}>
        Rentang suhu produk menjadi batas peringatan selama pengiriman berjalan.
      </p>

      {loading && !loadError && (
        <div className="note-box" role="status">
          Memuat perangkat dan produk dari server...
        </div>
      )}

      {loadError && (
        <div className="note-box is-error" role="alert">
          Data server belum dapat dimuat. Tunggu pembaruan sebelum memulai pengiriman.
        </div>
      )}

      {allDevicesBusy && (
        <div className="note-box" role="status">
          Semua boks pendingin sedang dipakai pengiriman lain. Selesaikan salah satu pengiriman dulu untuk memulai yang baru.
        </div>
      )}

      <div className="shipment-form-pair">
        <div className="field-group" style={{ marginBottom: 0 }}>
          <label htmlFor="shipment-form-device">Perangkat boks pendingin</label>
          {missingDevices ? (
            <div className="note-box">
              <div>
                <b>Belum ada boks. Daftarkan boks dulu</b>
                <span>Tambahkan minimal satu boks pendingin agar suhu pengiriman bisa dipantau.</span>
              </div>
              <Link href="/perangkat/" className="btn-ghost is-sm" style={{ flexShrink: 0, minHeight: 44 }} onClick={onCancel}>
                <span>Daftarkan boks</span>
                <ArrowRight size={14} aria-hidden="true" />
              </Link>
            </div>
          ) : (
            <select
              id="shipment-form-device"
              name="device_id"
              className="field-input"
              required
              autoFocus
              value={deviceId}
              disabled={loading || Boolean(loadError) || allDevicesBusy}
              onChange={(e) => setDeviceId(e.target.value)}
            >
              <option value="" disabled>
                Pilih perangkat
              </option>
              {devices.map((d) => {
                const inUse = activeDeviceIds.has(d.id);
                return (
                  <option key={d.id} value={d.id} disabled={inUse}>
                    {inUse ? `${d.label} (${d.device_id}), sedang dipakai pengiriman lain` : `${d.label} (${d.device_id})`}
                  </option>
                );
              })}
            </select>
          )}
        </div>

        <div className="field-group" style={{ marginBottom: 0 }}>
          <label htmlFor="shipment-form-product">Produk</label>
          {missingProducts ? (
            <div className="note-box">
              <div>
                <b>Belum ada produk. Tambah produk dulu</b>
                <span>Batas suhu ideal diambil dari profil produk yang Anda daftarkan.</span>
              </div>
              <Link href="/produk/" className="btn-ghost is-sm" style={{ flexShrink: 0, minHeight: 44 }} onClick={onCancel}>
                <span>Tambah produk</span>
                <ArrowRight size={14} aria-hidden="true" />
              </Link>
            </div>
          ) : (
            <select
              id="shipment-form-product"
              name="product_id"
              className="field-input"
              required
              value={productId}
              disabled={loading || Boolean(loadError)}
              onChange={(e) => setProductId(e.target.value)}
            >
              <option value="" disabled>
                Pilih produk
              </option>
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} (ideal {p.temp_min_c} hingga {p.temp_max_c} °C)
                </option>
              ))}
            </select>
          )}
        </div>
      </div>

      <div className="field-group" style={{ marginBottom: 0 }}>
        <label htmlFor="shipment-form-start">Waktu mulai</label>
        <input
          id="shipment-form-start"
          type="datetime-local"
          className="field-input"
          value={startedAt || defaultStartedAt}
          aria-describedby="shipment-form-start-hint"
          onChange={(e) => setStartedAt(e.target.value)}
        />
        <span id="shipment-form-start-hint" className="field-hint">
          Isi hanya bila pengiriman sudah berangkat sebelumnya.
        </span>
      </div>

      <RouteLocationPicker
        origin={origin}
        destination={destination}
        originPoint={originPoint}
        destinationPoint={destinationPoint}
        onOriginChange={setOrigin}
        onDestinationChange={setDestination}
        onOriginPointChange={setOriginPoint}
        onDestinationPointChange={setDestinationPoint}
        devicePoint={devicePoint}
      />

      {origin.trim() && destination.trim() && (
        <RouteLine
          origin={origin.trim()}
          destination={destination.trim()}
          distanceKm={routeDistanceKm}
        />
      )}

      <div className="field-group" style={{ marginBottom: 0 }}>
        <label htmlFor="shipment-form-handler">Penanggung jawab (nama sopir)</label>
        <input
          id="shipment-form-handler"
          name="handler_name"
          className="field-input"
          maxLength={120}
          placeholder="Misal: Pak Joko"
          aria-describedby="shipment-form-handler-hint"
          value={handlerName}
          onChange={(e) => setHandlerName(e.target.value)}
        />
        <span id="shipment-form-handler-hint" className="field-hint">
          Muncul di laporan PDF dan peringatan.
        </span>
      </div>

      {error && (
        <div className="note-box is-error" role="alert">
          {error}
        </div>
      )}

      <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 4 }}>
        <button type="button" className="btn-ghost" style={{ minHeight: 44 }} onClick={onCancel} disabled={busy}>
          Batal
        </button>
        <button type="submit" className="btn-pill-primary" style={{ minHeight: 44 }} disabled={!canSubmit}>
          {busy ? "Memulai..." : "Mulai pengiriman"}
        </button>
      </div>
    </form>
  );
}
