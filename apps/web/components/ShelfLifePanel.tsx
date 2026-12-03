"use client";

import { AiInfo } from "@/components/AiInfo";
import { api, type Shipment, type ShelfLife } from "@/lib/api";
import { numId, stamp, temp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";

const pct = (value: number) => `${numId(value, 1)}%`;

export function useShelfLife(shipmentId: string | undefined) {
  const local = !shipmentId || shipmentId.startsWith("mock-");
  const shelf = usePoll(
    () =>
      local
        ? Promise.resolve<ShelfLife | null>(null)
        : api<ShelfLife>(`/shipments/${encodeURIComponent(shipmentId)}/shelf-life`),
    10000,
    [shipmentId],
  );
  const data = shipmentId && shelf.data?.shipment_id === shipmentId ? shelf.data : null;
  return { ...shelf, data, local };
}

export type ShelfLifePoll = ReturnType<typeof useShelfLife>;

/** Sisa umur simpan berjalan, proyeksi 60 menit, dan MKT satu pengiriman (F3). */
export function ShelfLifePanel({
  shipment,
  shelfLife,
}: {
  shipment: Shipment;
  shelfLife?: ShelfLifePoll;
}) {
  const own = useShelfLife(shelfLife ? undefined : shipment.id);
  const shelf = shelfLife ?? own;
  const local = shipment.id.startsWith("mock-");
  const data = shelf.data;
  const remaining = data?.remaining_pct ?? null;

  return (
    <section className="surface-card is-stack">
      <div className="card-header" style={{ marginBottom: 0 }}>
        <div className="card-title-row">
          <h2 className="card-title">Sisa umur simpan</h2>
          <AiInfo kind="shelflife" />
        </div>
        <span className="chip">Estimasi</span>
      </div>

      {local && <div className="note-box">Estimasi tersedia setelah pengiriman tersimpan di server.</div>}
      {shelf.error && (
        <div className="note-box is-error" role="alert">
          {shelf.error}
        </div>
      )}
      {!local && !data && !shelf.error && <div className="skeleton-line" aria-label="Memuat sisa umur simpan" />}
      {data && remaining === null && (
        <div className="note-box">Belum ada pembacaan suhu untuk menghitung sisa umur simpan.</div>
      )}

      {data && remaining !== null && (
        <>
          <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 12 }}>
            <div className="num" style={{ fontSize: 36, fontWeight: 800, letterSpacing: "-0.03em" }}>
              {pct(remaining)}
            </div>
            <span className={`status-pill ${remaining < 50 ? "is-critical" : remaining < 75 ? "is-warning" : "is-safe"}`}>
              {remaining < 50 ? "Perlu percepat distribusi" : remaining < 75 ? "Pantau terus" : "Kesegaran terjaga"}
            </span>
          </div>
          <div
            className="progress-bar"
            role="progressbar"
            aria-label="Sisa umur simpan"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(remaining)}
          >
            <span style={{ width: `${Math.max(0, Math.min(100, remaining))}%` }} />
          </div>
          <div className="stat-row">
            <div className="fact-box">
              <div className="fact-label">Proyeksi 60 menit</div>
              <div className="fact-value num">
                {data.projected_pct_60m === null ? "Tidak tersedia" : pct(data.projected_pct_60m)}
              </div>
              {data.projection_model_version && (
                <span className="muted" style={{ fontSize: 11.5 }}>
                  Model {data.projection_model_version}
                </span>
              )}
            </div>
            <div className="fact-box">
              <div className="fact-label">Suhu rata-rata kinetik (MKT)</div>
              <div className="fact-value num">{temp(data.mkt_c)}</div>
            </div>
            <div className="fact-box">
              <div className="fact-label">Pembacaan terakhir</div>
              <div className="fact-value" style={{ fontSize: 15 }}>
                {data.updated_at ? stamp(data.updated_at) : "Tidak ada"}
              </div>
            </div>
          </div>
        </>
      )}

      <p className="muted" style={{ fontSize: 12.5, lineHeight: 1.5, margin: 0 }}>
        Estimasi berbasis parameter literatur yang belum dikalibrasi lokal, bukan hasil pengukuran mutu.
      </p>
    </section>
  );
}
