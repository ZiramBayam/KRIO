"use client";

import { Camera, Check, Copy, Link2 } from "lucide-react";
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
  const [copied, setCopied] = useState(false);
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
        method: "POST",
        headers: { "Content-Type": file.type },
        body: file,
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
    setCopied(false);
    try {
      const link = await api<PhotoLink>(`${path}/photo-links`, { method: "POST" });
      setUrl(new URL(link.url, window.location.origin).href);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Tautan belum dapat dibuat.");
    } finally {
      setBusy(false);
    }
  }

  async function copyUrl() {
    if (!url) return;
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // fallback: input is selectable
    }
  }

  return (
    <section className="surface-card is-stack" aria-labelledby="quality-heading">
      <div className="card-header" style={{ marginBottom: 0 }}>
        <h2 id="quality-heading" className="card-title">
          Foto kesegaran ikan
        </h2>
        <span className="chip">Inspeksi Visual</span>
      </div>

      {checks.error && (
        <div className="note-box is-error" role="alert">
          {checks.error}
        </div>
      )}

      <div className="shipment-photos">
        {(["before", "after"] as const).map((stage) => {
          const photo = checks.data?.filter((item) => item.stage === stage).at(-1);
          const title = stage === "before" ? "Sebelum pengiriman" : "Sesudah pengiriman";
          return (
            <div key={stage} className="inner-panel">
              <h3 style={{ fontSize: 14, fontWeight: 700, marginBottom: 8 }}>{title}</h3>
              {photo ? (
                <figure>
                  {/* Protected image is served by the same-origin API with the session cookie. */}
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={apiUrl(`${path}/quality-checks/${photo.id}/photo`)} alt={title} loading="lazy" />
                  <figcaption className="muted" style={{ fontSize: 12.5, marginTop: 8, lineHeight: 1.5 }}>
                    <div>Diunggah {stamp(photo.created_at)}</div>
                    {photo.freshness_class && photo.confidence != null ? (
                      <div style={{ marginTop: 4, color: "var(--ink-primary)", fontWeight: 600 }}>
                        {CLASSES[photo.freshness_class] ?? photo.freshness_class}, keyakinan{" "}
                        {(100 * photo.confidence).toFixed(0)}%.
                        {photo.low_confidence && (
                          <span style={{ color: "var(--color-warning)" }}> Keyakinan rendah.</span>
                        )}
                      </div>
                    ) : (
                      <div>Klasifikasi belum tersedia.</div>
                    )}
                  </figcaption>
                </figure>
              ) : (
                <p className="muted" style={{ fontSize: 13 }}>
                  {checks.data ? "Belum ada foto yang diunggah." : "Memuat foto..."}
                </p>
              )}
            </div>
          );
        })}
      </div>

      {checks.data?.some((item) => item.freshness_class) && (
        <p className="muted" style={{ fontSize: 12.5 }}>
          Model dilatih dengan dataset yang berbeda dari kondisi lokal. Hasil memberikan indikasi kesegaran.
        </p>
      )}

      {error && (
        <div className="note-box is-error" role="alert">
          {error}
        </div>
      )}

      {canEdit && (
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: 14 }}>
          {shipment.status === "active" && (
            <form onSubmit={upload} style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: 10, flex: "1 1 280px" }}>
              <label className="field-group" style={{ marginBottom: 0, flex: "1 1 220px" }}>
                <span className="field-label">Foto mata ikan sebelum pengiriman</span>
                <input name="photo" type="file" className="field-input" accept="image/jpeg,image/png,image/webp" required />
              </label>
              <button className="btn-pill-primary is-sm" type="submit" disabled={busy}>
                <Camera size={14} />
                <span>Simpan foto</span>
              </button>
            </form>
          )}
          <button type="button" className="btn-ghost" disabled={busy} onClick={createLink}>
            <Link2 size={14} />
            <span>Buat tautan unggah untuk sopir</span>
          </button>
        </div>
      )}

      {url && (
        <div className="inner-panel" style={{ display: "grid", gap: 8 }}>
          <label className="field-label" htmlFor="courier-photo-link">
            Tautan sekali pakai untuk sopir (berlaku 24 jam)
          </label>
          <div style={{ display: "flex", gap: 8 }}>
            <input
              id="courier-photo-link"
              className="field-input num"
              value={url}
              readOnly
              onFocus={(event) => event.currentTarget.select()}
            />
            <button type="button" className="btn-ghost" onClick={copyUrl} style={{ flexShrink: 0 }}>
              {copied ? <Check size={14} /> : <Copy size={14} />}
              <span>{copied ? "Tersalin" : "Salin"}</span>
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
