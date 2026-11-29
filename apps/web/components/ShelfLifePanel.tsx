"use client";

import { api, type Shipment, type ShelfLife } from "@/lib/api";
import { stamp, temp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";

const pct = (value: number) => `${value.toFixed(1)}%`;

/** Sisa umur simpan berjalan, proyeksi 60 menit, dan MKT satu pengiriman (F3). */
export function ShelfLifePanel({ shipment }: { shipment: Shipment }) {
  const local = shipment.id.startsWith("mock-");
  const shelf = usePoll(() => local
    ? Promise.resolve(null)
    : api<ShelfLife>(`/shipments/${encodeURIComponent(shipment.id)}/shelf-life`), 10000, [shipment.id]);
  const data = shelf.data?.shipment_id === shipment.id ? shelf.data : null;
  const remaining = data?.remaining_pct ?? null;

  return <div className="card"><div className="card-head"><h2>Sisa umur simpan</h2><span className="chip">Estimasi</span></div>
    <div className="card-body">
      {local && <div className="note">Estimasi tersedia setelah pengiriman tersimpan di server.</div>}
      {shelf.error && <div className="note note-error" role="alert">{shelf.error}</div>}
      {!local && !data && !shelf.error && <div className="skeleton" aria-label="Memuat sisa umur simpan" />}
      {data && remaining === null && <div className="note">Belum ada pembacaan suhu untuk menghitung sisa umur simpan.</div>}
      {data && remaining !== null && <>
        <div className="fact-value num">{pct(remaining)}</div>
        <div className="progress" role="progressbar" aria-label="Sisa umur simpan" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(remaining)}><span style={{ width: `${remaining}%` }} /></div>
        <div className="stat-row">
          <div><div className="fact-label">Proyeksi 60 menit</div><div className="fact-value num">{data.projected_pct_60m === null ? "Tidak tersedia" : pct(data.projected_pct_60m)}</div>
            {data.projection_model_version && <p className="muted">Suhu prediksi {data.projection_model_version}</p>}</div>
          <div><div className="fact-label">Mean Kinetic Temperature</div><div className="fact-value num">{temp(data.mkt_c)}</div></div>
          <div><div className="fact-label">Pembacaan terakhir</div><div className="fact-value">{data.updated_at ? stamp(data.updated_at) : "Tidak ada"}</div></div>
        </div>
      </>}
      <p className="muted">Estimasi berbasis parameter literatur yang belum dikalibrasi lokal, bukan hasil pengukuran mutu.</p>
    </div>
  </div>;
}
