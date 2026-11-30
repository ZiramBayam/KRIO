"use client";

import type { FormEvent } from "react";
import { useState } from "react";
import { api, apiUrl, type PhotoLink, type QualityCheck, type Shipment } from "@/lib/api";
import { stamp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";

const CLASSES: Record<string, string> = {
  sangat_segar: "Sangat segar",
  segar: "Segar",
  tidak_segar: "Tidak segar",
};

export function ShipmentQuality({ shipment, canEdit }: { shipment: Shipment; canEdit: boolean }) {
  const path = `/shipments/${shipment.id}`;
  const checks = usePoll(() => api<QualityCheck[]>(`${path}/quality-checks`), 10_000, [path]);
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = new FormData(form).get("photo");
    if (!(file instanceof File) || !file.size) return;
    setBusy(true);
    setError("");
    try {
      await api<QualityCheck>(`${path}/quality-checks`, {
        method: "POST", headers: { "Content-Type": file.type }, body: file,
      });
      form.reset();
      checks.refresh();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Foto belum dapat disimpan.");
    } finally {
      setBusy(false);
    }
  }

  async function createLink() {
    setBusy(true);
    setError("");
    try {
      const link = await api<PhotoLink>(`${path}/photo-links`, { method: "POST" });
      setUrl(new URL(link.url, window.location.origin).href);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Tautan belum dapat dibuat.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="card" aria-labelledby="quality-heading">
    <div className="card-head"><h2 id="quality-heading">Foto kesegaran ikan</h2></div>
    <div className="panel">
      {checks.error && <p className="note note-error" role="alert">{checks.error}</p>}
      <div className="shipment-photos">
        {(["before", "after"] as const).map((stage) => {
          const photo = checks.data?.filter((item) => item.stage === stage).at(-1);
          const title = stage === "before" ? "Sebelum pengiriman" : "Sesudah pengiriman";
          return <div key={stage}>
            <h3>{title}</h3>
            {photo ? <figure>
              {/* Protected image is served by the same-origin API with the session cookie. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={apiUrl(`${path}/quality-checks/${photo.id}/photo`)} alt={title}
                loading="lazy" style={{ maxWidth: "100%", maxHeight: "20rem", objectFit: "contain" }} />
              <figcaption className="muted">
                {stamp(photo.created_at)}<br />
                {photo.freshness_class && photo.confidence != null
                  ? <>{CLASSES[photo.freshness_class] ?? photo.freshness_class}. Keyakinan {(100 * photo.confidence).toFixed(0)}%.
                    {photo.low_confidence && <strong> Keyakinan rendah.</strong>}</>
                  : "Klasifikasi belum tersedia."}
              </figcaption>
            </figure> : <p className="muted">{checks.data ? "Belum ada foto." : "Memuat foto…"}</p>}
          </div>;
        })}
      </div>
      {checks.data?.some((item) => item.freshness_class) &&
        <p className="muted">Model dilatih dengan dataset yang berbeda dari kondisi lokal. Hasil memberikan indikasi kesegaran.</p>}
      {error && <p className="note note-error" role="alert">{error}</p>}
      {canEdit && <div className="admin-actions">
        {shipment.status === "active" && <form onSubmit={upload}>
          <label className="field">Foto mata ikan sebelum pengiriman
            <input name="photo" type="file" accept="image/jpeg,image/png,image/webp" required />
          </label>
          <button className="btn btn-primary btn-sm" disabled={busy}>Simpan foto</button>
        </form>}
        <button className="btn btn-ghost btn-sm" disabled={busy} onClick={createLink}>Buat tautan unggah untuk sopir</button>
      </div>}
      {url && <label className="field">Tautan sekali pakai berlaku 24 jam
        <input className="input" value={url} readOnly onFocus={(event) => event.currentTarget.select()} />
      </label>}
    </div>
  </section>;
}
