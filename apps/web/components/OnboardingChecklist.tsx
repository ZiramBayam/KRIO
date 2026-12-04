"use client";

import { ArrowRight, Check, EyeOff } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

const STORAGE_KEY = "krio.onboarding.hidden";

export interface OnboardingChecklistProps {
  productCount: number;
  deviceCount: number;
  shipmentCount: number;
  loaded: boolean;
  canEdit: boolean;
  onStartShipment: () => void;
}

export function OnboardingChecklist({
  productCount,
  deviceCount,
  shipmentCount,
  loaded,
  canEdit,
  onStartShipment,
}: OnboardingChecklistProps) {
  const [hidden, setHidden] = useState(false);

  useEffect(() => {
    try {
      if (localStorage.getItem(STORAGE_KEY) === "1") {
        setHidden(true);
      }
    } catch {
      /* storage unavailable: keep checklist visible */
    }
  }, []);

  const needsOnboarding = loaded && (productCount === 0 || deviceCount === 0 || shipmentCount === 0);
  if (!needsOnboarding || hidden) return null;

  if (!canEdit) {
    return (
      <section className="note-box is-info" role="status" style={{ marginBottom: 14 }}>
        <div>
          <b>Pengaturan awal belum lengkap</b>
          <span>Minta pemilik akun menambahkan produk dan boks.</span>
        </div>
      </section>
    );
  }

  const step1Done = productCount >= 1;
  const step2Done = deviceCount >= 1;
  const step3Done = shipmentCount >= 1;
  const completedCount = Number(step1Done) + Number(step2Done) + Number(step3Done);
  const progressPct = Math.round((completedCount / 3) * 100);

  const step1Active = !step1Done;
  const step2Active = step1Done && !step2Done;
  const step2Locked = !step1Done && !step2Done;
  const step3Active = step1Done && step2Done && !step3Done;
  const step3Locked = (!step1Done || !step2Done) && !step3Done;

  function dismiss() {
    setHidden(true);
    try {
      localStorage.setItem(STORAGE_KEY, "1");
    } catch {
      /* storage unavailable */
    }
  }

  return (
    <section className="surface-card is-stack onboarding-card" aria-labelledby="onboarding-heading">
      <div className="onboarding-head">
        <div style={{ minWidth: 0 }}>
          <h2 id="onboarding-heading" className="card-title">
            Langkah awal menyiapkan KRIO
          </h2>
          <p className="muted" style={{ fontSize: 13, marginTop: 3 }}>
            Ikuti tiga langkah singkat ini agar suhu pengiriman pertama Anda langsung terpantau.
          </p>
        </div>
        <div className="onboarding-progress-meta">
          <span className="chip num" aria-live="polite">
            {completedCount} dari 3 selesai
          </span>
          <button
            type="button"
            className="btn-ghost is-sm"
            style={{ minHeight: 44 }}
            onClick={dismiss}
          >
            <EyeOff size={14} aria-hidden="true" />
            <span>Sembunyikan</span>
          </button>
        </div>
      </div>

      <div
        className="onboarding-progress-track"
        role="progressbar"
        aria-label="Progres pengaturan awal"
        aria-valuemin={0}
        aria-valuemax={3}
        aria-valuenow={completedCount}
      >
        <div className="onboarding-progress-fill" style={{ width: `${Math.max(progressPct, 4)}%` }} />
      </div>

      <ol className="onboarding-steps">
        <li
          className={`onboarding-step${step1Active ? " is-active" : ""}${step1Done ? " is-done" : ""}`}
        >
          <div className="onboarding-step-top">
            <span className="onboarding-step-num" aria-hidden="true">
              {step1Done ? <Check size={14} strokeWidth={2.8} /> : "1"}
            </span>
            <div style={{ minWidth: 0 }}>
              <div className="onboarding-step-title">Tambah produk</div>
              <p className="onboarding-step-desc">
                Tentukan jenis ikan dan rentang suhu aman sebagai acuan peringatan.
              </p>
            </div>
          </div>
          <div className="onboarding-step-foot">
            {step1Done ? (
              <span className="chip">Selesai</span>
            ) : (
              <Link href="/produk/?tambah=1" className="btn-pill-primary is-sm">
                <span>Tambah produk</span>
                <ArrowRight size={14} aria-hidden="true" />
              </Link>
            )}
          </div>
        </li>

        <li
          className={`onboarding-step${step2Active ? " is-active" : ""}${step2Done ? " is-done" : ""}${step2Locked ? " is-locked" : ""}`}
        >
          <div className="onboarding-step-top">
            <span className="onboarding-step-num" aria-hidden="true">
              {step2Done ? <Check size={14} strokeWidth={2.8} /> : "2"}
            </span>
            <div style={{ minWidth: 0 }}>
              <div className="onboarding-step-title">Daftarkan boks pendingin</div>
              <p className="onboarding-step-desc">
                Catat perangkat sensor yang dipasang di boks ikan atau ruang pendingin.
              </p>
            </div>
          </div>
          <div className="onboarding-step-foot">
            {step2Done ? (
              <span className="chip">Selesai</span>
            ) : step2Locked ? (
              <button type="button" className="btn-ghost is-sm" disabled aria-disabled="true">
                Tambah produk dulu
              </button>
            ) : (
              <Link href="/perangkat/?tambah=1" className="btn-pill-primary is-sm">
                <span>Daftarkan boks</span>
                <ArrowRight size={14} aria-hidden="true" />
              </Link>
            )}
          </div>
        </li>

        <li
          className={`onboarding-step${step3Active ? " is-active" : ""}${step3Done ? " is-done" : ""}${step3Locked ? " is-locked" : ""}`}
        >
          <div className="onboarding-step-top">
            <span className="onboarding-step-num" aria-hidden="true">
              {step3Done ? <Check size={14} strokeWidth={2.8} /> : "3"}
            </span>
            <div style={{ minWidth: 0 }}>
              <div className="onboarding-step-title">Mulai pengiriman pertama</div>
              <p className="onboarding-step-desc">
                Hubungkan boks dengan produk dan rute pengiriman untuk mulai memantau.
              </p>
            </div>
          </div>
          <div className="onboarding-step-foot">
            {step3Done ? (
              <span className="chip">Selesai</span>
            ) : step3Locked ? (
              <button type="button" className="btn-ghost is-sm" disabled aria-disabled="true">
                Tambah produk dan perangkat dulu
              </button>
            ) : (
              <button type="button" className="btn-pill-primary is-sm" onClick={onStartShipment}>
                <span>Mulai pengiriman pertama</span>
                <ArrowRight size={14} aria-hidden="true" />
              </button>
            )}
          </div>
        </li>
      </ol>
    </section>
  );
}
