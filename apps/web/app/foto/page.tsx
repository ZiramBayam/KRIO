"use client";

import { CheckCircle2, Link2Off } from "lucide-react";
import { useEffect, useState } from "react";
import { BrandMark } from "@/components/BrandMark";
import { PhotoCapture } from "@/components/PhotoCapture";
import { api } from "@/lib/api";
import { photoUploadErrorMessage } from "@/lib/freshness";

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

  async function upload(file: File) {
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
      setError(photoUploadErrorMessage(failure, "courier"));
      throw failure;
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
          <h1 className="courier-title">Foto kesegaran ikan saat tiba</h1>
          <p className="muted courier-subtitle">
            Ambil foto close-up satu mata ikan, lalu tekan Kirim.
          </p>
        </div>

        {state === "loading" && (
          <div className="note-box" role="status">
            Memeriksa keabsahan tautan...
          </div>
        )}

        {state === "unavailable" && (
          <div className="courier-unavailable" role="alert">
            <span className="courier-unavailable-icon" aria-hidden="true">
              <Link2Off size={22} />
            </span>
            <div>
              <b>Tautan tidak dapat dipakai</b>
              <p>Tautan tidak dapat dipakai. Minta tautan baru kepada pengelola pengiriman.</p>
            </div>
          </div>
        )}

        {state === "done" && (
          <div className="note-box is-safe" role="status">
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <CheckCircle2 size={20} color="var(--color-safe)" aria-hidden="true" />
              <span>Foto berhasil dikirim dan tersimpan. Halaman ini boleh ditutup.</span>
            </div>
          </div>
        )}

        {state === "ready" && (
          <PhotoCapture
            onSubmit={upload}
            busy={busy}
            error={error}
            submitLabel="Kirim foto"
            stageLabel="foto mata ikan saat tiba"
          />
        )}
      </div>
    </main>
  );
}
