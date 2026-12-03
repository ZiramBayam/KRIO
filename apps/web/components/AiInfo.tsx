"use client";

import { AlertTriangle, Info } from "lucide-react";
import { useRef, useState } from "react";
import { AdminEditor } from "@/components/AdminEditor";
import { AI_COPY, type AiInfoKind } from "@/lib/aiCopy";

export type { AiInfoKind };

/**
 * Tombol info aksesibel yang membuka drawer penjelasan transparansi AI
 * (cara kerja, batasan, dan sumber) dengan penutupan Esc serta pemulihan fokus.
 */
export function AiInfo({ kind, label }: { kind: AiInfoKind; label?: string }) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const copy = AI_COPY[kind];

  function closePanel() {
    setOpen(false);
    requestAnimationFrame(() => {
      if (triggerRef.current?.isConnected) {
        triggerRef.current.focus();
      }
    });
  }

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className={`ai-info-trigger${label ? " has-label" : ""}`}
        aria-label={`Tentang ${copy.title}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        title={`Tentang ${copy.title}`}
        onClick={() => setOpen(true)}
      >
        <Info size={15} aria-hidden="true" />
        {label && <span>{label}</span>}
      </button>

      {open && (
        <AdminEditor title={copy.title} onClose={closePanel}>
          <div className="ai-info-body">
            <p className="ai-info-summary">{copy.summary}</p>

            <section className="ai-info-section" aria-label="Cara kerjanya">
              <h3 className="ai-info-heading">Cara kerjanya</h3>
              <ul className="ai-info-list">
                {copy.bullets.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </section>

            <section className="ai-info-limits" aria-label="Batasan">
              <div className="ai-info-limits-head">
                <AlertTriangle size={16} className="ai-info-warn-icon" aria-hidden="true" />
                <h3 className="ai-info-heading">Batasan</h3>
              </div>
              <ul className="ai-info-list">
                {copy.limits.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </section>

            <div className="ai-info-source">
              <span className="ai-info-source-label">Sumber</span>
              <p>{copy.source}</p>
            </div>

            <button
              type="button"
              className="btn-ghost"
              onClick={closePanel}
              style={{ width: "100%", justifyContent: "center", marginTop: 4 }}
            >
              Tutup penjelasan
            </button>
          </div>
        </AdminEditor>
      )}
    </>
  );
}
