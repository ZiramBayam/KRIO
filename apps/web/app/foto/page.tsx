"use client";

import { Camera, CheckCircle2 } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { BrandMark } from "@/components/BrandMark";
import { api } from "@/lib/api";

export default function PhotoUploadPage() {
  const [token, setToken] = useState("");
  const [state, setState] = useState<"loading" | "ready" | "done" | "unavailable">("loading");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let request: AbortController | undefined;

    function validateLink() {
      request?.abort();
      const value = window.location.hash.slice(1);
      setError("");
      if (!/^[a-zA-Z0-9_-]{43}$/.test(value)) {
        setState("unavailable");
        return;
      }
      const controller = new AbortController();
      request = controller;
      setToken(value);
      setState("loading");
      api(`/public/photo-links/${value}`, {
        credentials: "omit",
        cache: "no-store",
        signal: controller.signal,
      })
        .then(() => {
          if (!controller.signal.aborted) setState("ready");
        })
        .catch(() => {
          if (!controller.signal.aborted) setState("unavailable");
        });
    }

    validateLink();
    window.addEventListener("hashchange", validateLink);
    return () => {
      request?.abort();
      window.removeEventListener("hashchange", validateLink);
    };
  }, []);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const file = new FormData(event.currentTarget).get("photo");
    if (!(file instanceof File) || !file.size) return;
    setError("");
    setBusy(true);
    try {
      await api(`/public/photo-links/${token}/upload`, {
        credentials: "omit",
        method: "POST",
        headers: { "Content-Type": file.type },
        body: file,
      });
      setState("done");
      window.history.replaceState(null, "", window.location.pathname);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Foto belum dapat disimpan.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="courier-shell">
      <div className="courier-card">
        <div className="brand">
          <BrandMark size={28} />
          <span className="brand-name">krio</span>
        </div>

        <div>
          <h1 style={{ fontSize: 24, fontWeight: 800, letterSpacing: "-0.025em", lineHeight: 1.2 }}>
            Unggah foto sesudah pengiriman
          </h1>
          <p className="muted" style={{ fontSize: 13.5, marginTop: 6 }}>
            Halaman khusus kurir untuk mendokumentasikan kesegaran ikan saat barang tiba.
          </p>
        </div>

        {state === "loading" && (
          <div className="note-box" role="status">
            Memeriksa keabsahan tautan...
          </div>
        )}

        {state === "unavailable" && (
          <div className="note-box is-error" role="alert">
            Tautan tidak dapat digunakan atau sudah kedaluwarsa. Minta tautan baru kepada pengelola pengiriman.
          </div>
        )}

        {state === "done" && (
          <div className="note-box is-safe" role="status">
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <CheckCircle2 size={20} color="var(--color-safe)" />
              <span>Foto sudah tersimpan dengan aman. Halaman ini boleh ditutup.</span>
            </div>
          </div>
        )}

        {state === "ready" && (
          <form onSubmit={upload} style={{ display: "grid", gap: 14 }}>
            <label className="field-group" style={{ marginBottom: 0 }}>
              <span>Foto mata ikan (JPEG, PNG, atau WebP, maksimal 8 MB)</span>
              <input
                name="photo"
                type="file"
                className="field-input"
                accept="image/jpeg,image/png,image/webp"
                required
                disabled={busy}
              />
            </label>
            {error && (
              <div className="note-box is-error" role="alert">
                {error}
              </div>
            )}
            <button type="submit" className="btn-pill-primary" style={{ height: 46 }} disabled={busy}>
              <Camera size={16} />
              <span>{busy ? "Mengunggah..." : "Kirim foto"}</span>
            </button>
          </form>
        )}
      </div>
    </main>
  );
}
