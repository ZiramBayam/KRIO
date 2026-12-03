"use client";

import {
  AlertTriangle,
  ArrowRight,
  Check,
  ChevronDown,
  Copy,
  Info,
  Link2,
} from "lucide-react";
import { useState } from "react";
import { AiInfo } from "@/components/AiInfo";
import { PhotoCapture } from "@/components/PhotoCapture";
import { useShelfLife } from "@/components/ShelfLifePanel";
import {
  api,
  apiUrl,
  type PhotoLink,
  type QualityCheck,
  type ShelfLife,
  type Shipment,
} from "@/lib/api";
import { stamp } from "@/lib/format";
import {
  checkDiscrepancy,
  compareFreshness,
  describeFreshness,
  type FreshnessTone,
  photoUploadErrorMessage,
} from "@/lib/freshness";
import { usePoll } from "@/lib/usePoll";

export function useQualityChecks(shipmentId: string | undefined) {
  const local = !shipmentId || shipmentId.startsWith("mock-");
  return usePoll(
    () =>
      local
        ? Promise.resolve<QualityCheck[]>([])
        : api<QualityCheck[]>(`/shipments/${encodeURIComponent(shipmentId)}/quality-checks`),
    10_000,
    [shipmentId],
  );
}

export type QualityChecksPoll = ReturnType<typeof useQualityChecks>;

function pillToneClass(tone: FreshnessTone): string {
  if (tone === "safe") return "is-safe";
  if (tone === "warning") return "is-warning";
  if (tone === "critical") return "is-critical";
  return "";
}

function FreshnessResult({
  check,
  stage,
  path,
}: {
  check: QualityCheck;
  stage: "before" | "after";
  path: string;
}) {
  const desc = describeFreshness(check);
  const alt =
    stage === "before"
      ? "Foto close-up mata ikan sebelum pengiriman"
      : "Foto close-up mata ikan sesudah pengiriman";

  return (
    <figure className="freshness-result">
      {/* Protected image is served by the same-origin API with the session cookie. */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={apiUrl(`${path}/quality-checks/${check.id}/photo`)} alt={alt} loading="lazy" />

      <figcaption className="freshness-caption">
        {desc.mode === "off" ? (
          <p className="freshness-off-note">
            Penilaian visual belum aktif. Foto tetap disimpan sebagai bukti pengiriman.
          </p>
        ) : (
          <div className="freshness-metrics">
            <div className="freshness-badge-row">
              <span className={`status-pill ${pillToneClass(desc.tone)}`}>{desc.label}</span>
              {desc.low && <span className="chip is-warning-chip">Keyakinan rendah</span>}
            </div>

            {desc.confidencePct !== null && (
              <div className="freshness-conf">
                <div className="freshness-conf-head">
                  <span className="muted">Keyakinan</span>
                  <strong className="num">{desc.confidencePct}%</strong>
                </div>
                <div
                  className={`freshness-bar ${pillToneClass(desc.tone)}`}
                  role="progressbar"
                  aria-label="Keyakinan penilaian visual"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={desc.confidencePct}
                >
                  <span style={{ width: `${desc.confidencePct}%` }} />
                </div>
              </div>
            )}

            {desc.low && (
              <p className="freshness-low-hint">
                Ambil foto ulang dengan cahaya dan fokus yang lebih baik.
              </p>
            )}
          </div>
        )}

        <div className="freshness-stamp">Diunggah {stamp(check.created_at)}</div>
      </figcaption>
    </figure>
  );
}

export function ShipmentQuality({
  shipment,
  canEdit,
  checks: sharedChecks,
  shelfLife: sharedShelfLife,
}: {
  shipment: Shipment;
  canEdit: boolean;
  checks?: QualityChecksPoll;
  shelfLife?: ShelfLife | null;
}) {
  const path = `/shipments/${shipment.id}`;
  const ownChecks = useQualityChecks(sharedChecks ? undefined : shipment.id);
  const checks = sharedChecks ?? ownChecks;

  const ownShelf = useShelfLife(sharedShelfLife !== undefined ? undefined : shipment.id);
  const shelfLife = sharedShelfLife !== undefined ? sharedShelfLife : ownShelf.data;

  const [url, setUrl] = useState("");
  const [copied, setCopied] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const [uploadBusy, setUploadBusy] = useState(false);
  const [linkError, setLinkError] = useState("");
  const [linkBusy, setLinkBusy] = useState(false);

  const list = checks.data ?? [];
  const beforePhotos = list.filter((item) => item.stage === "before");
  const afterPhotos = list.filter((item) => item.stage === "after");
  const latestBefore = beforePhotos.at(-1);
  const latestAfter = afterPhotos.at(-1);

  const comparison =
    latestBefore && latestAfter ? compareFreshness(latestBefore, latestAfter) : null;
  const discrepancy = checkDiscrepancy(latestAfter, shelfLife);

  async function upload(file: File) {
    setUploadBusy(true);
    setUploadError("");
    try {
      await api<QualityCheck>(`${path}/quality-checks`, {
        method: "POST",
        headers: { "Content-Type": file.type },
        body: file,
      });
      await checks.refresh();
    } catch (failure) {
      setUploadError(photoUploadErrorMessage(failure, "shipment"));
      throw failure;
    } finally {
      setUploadBusy(false);
    }
  }

  async function createLink() {
    setLinkBusy(true);
    setLinkError("");
    setCopied(false);
    try {
      const link = await api<PhotoLink>(`${path}/photo-links`, { method: "POST" });
      setUrl(new URL(link.url, window.location.origin).href);
    } catch (failure) {
      setLinkError(failure instanceof Error ? failure.message : "Tautan belum dapat dibuat.");
    } finally {
      setLinkBusy(false);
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
        <div className="card-title-row">
          <h2 id="quality-heading" className="card-title">
            Foto kesegaran ikan
          </h2>
          <AiInfo kind="vision" />
        </div>
        <span className="chip">Inspeksi Visual</span>
      </div>

      {checks.error && (
        <div className="note-box is-error" role="alert">
          {checks.error}
        </div>
      )}

      {comparison && (
        <div className={`freshness-compare ${pillToneClass(comparison.tone)}`}>
          <div className="freshness-compare-head">
            <span className="fact-label">Perbandingan sebelum dan sesudah</span>
            <span className={`status-pill ${pillToneClass(comparison.tone)}`}>
              <span>{comparison.beforeLabel}</span>
              <ArrowRight size={13} aria-hidden="true" />
              <span>{comparison.afterLabel}</span>
            </span>
          </div>
          <p className="freshness-compare-summary">{comparison.summary}</p>
        </div>
      )}

      {discrepancy && (
        <div
          className={`note-box ${discrepancy.tone === "warning" ? "is-warning" : "is-info"} freshness-discrepancy`}
          role="status"
        >
          <div className="freshness-discrepancy-body">
            <span className="freshness-discrepancy-icon" aria-hidden="true">
              {discrepancy.tone === "warning" ? <AlertTriangle size={18} /> : <Info size={18} />}
            </span>
            <div>
              <b>{discrepancy.title}</b>
              <span>{discrepancy.message}</span>
            </div>
          </div>
        </div>
      )}

      <div className="shipment-photos">
        {(
          [
            { stage: "before" as const, title: "Sebelum pengiriman", items: beforePhotos },
            { stage: "after" as const, title: "Sesudah pengiriman", items: afterPhotos },
          ] as const
        ).map(({ stage, title, items }) => {
          const latest = items.at(-1);
          const older = items.slice(0, -1).reverse();
          return (
            <div key={stage} className="inner-panel freshness-stage-card">
              <div className="freshness-stage-head">
                <h3>{title}</h3>
                {items.length > 0 && <span className="chip num">{items.length} foto</span>}
              </div>

              {latest ? (
                <>
                  <FreshnessResult check={latest} stage={stage} path={path} />
                  {older.length > 0 && (
                    <details className="photo-history">
                      <summary className="photo-history-summary">
                        <span>Riwayat foto ({items.length})</span>
                        <ChevronDown size={14} className="photo-history-chevron" aria-hidden="true" />
                      </summary>
                      <ul className="photo-history-list">
                        {older.map((item) => {
                          const itemDesc = describeFreshness(item);
                          return (
                            <li key={item.id} className="photo-history-item">
                              {/* eslint-disable-next-line @next/next/no-img-element */}
                              <img
                                src={apiUrl(`${path}/quality-checks/${item.id}/photo`)}
                                alt={`Riwayat ${title.toLowerCase()} ${stamp(item.created_at)}`}
                                loading="lazy"
                              />
                              <div className="photo-history-meta">
                                <span>{stamp(item.created_at)}</span>
                                <span className="muted">
                                  {itemDesc.mode === "off"
                                    ? "Bukti pengiriman"
                                    : `${itemDesc.label}${itemDesc.confidencePct !== null ? ` (${itemDesc.confidencePct}%)` : ""}`}
                                </span>
                              </div>
                            </li>
                          );
                        })}
                      </ul>
                    </details>
                  )}
                </>
              ) : (
                <p className="muted" style={{ fontSize: 13, margin: 0 }}>
                  {checks.data ? "Belum ada foto yang diunggah." : "Memuat foto..."}
                </p>
              )}
            </div>
          );
        })}
      </div>

      <p className="muted" style={{ fontSize: 12.5, lineHeight: 1.5, margin: 0 }}>
        Perkiraan visual berbasis hari penyimpanan, belum divalidasi uji organoleptik. Ini indikasi, bukan kepastian.
      </p>

      {canEdit && (
        <div className="quality-actions">
          {shipment.status === "active" && (
            <div className="inner-panel quality-upload-box">
              <div className="quality-upload-head">
                <h3>Unggah foto sebelum pengiriman</h3>
                <p className="muted">
                  Dokumentasikan satu mata ikan sebelum boks ditutup dan berangkat.
                </p>
              </div>
              <PhotoCapture
                onSubmit={upload}
                busy={uploadBusy}
                error={uploadError}
                submitLabel="Simpan foto"
                stageLabel="foto mata ikan sebelum pengiriman"
              />
            </div>
          )}

          <div className="quality-link-row">
            <button
              type="button"
              className="btn-ghost"
              disabled={linkBusy}
              onClick={createLink}
            >
              <Link2 size={14} aria-hidden="true" />
              <span>{linkBusy ? "Membuat tautan..." : "Buat tautan unggah untuk sopir"}</span>
            </button>
          </div>

          {linkError && (
            <div className="note-box is-error" role="alert">
              {linkError}
            </div>
          )}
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
