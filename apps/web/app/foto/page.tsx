"use client";

import { type FormEvent, useEffect, useState } from "react";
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
        credentials: "omit", cache: "no-store", signal: controller.signal,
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
        credentials: "omit", method: "POST", headers: { "Content-Type": file.type }, body: file,
      });
      setState("done");
      window.history.replaceState(null, "", window.location.pathname);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Foto belum dapat disimpan.");
    } finally {
      setBusy(false);
    }
  }

  return <main className="login-main"><div className="login-body">
    <h1>Unggah foto sesudah pengiriman</h1>
    {state === "loading" && <p role="status">Memeriksa tautan…</p>}
    {state === "unavailable" && <p role="alert">Tautan tidak dapat digunakan. Minta tautan baru kepada pengelola pengiriman.</p>}
    {state === "done" && <p role="status">Foto sudah tersimpan. Halaman ini boleh ditutup.</p>}
    {state === "ready" && <form className="login-form" onSubmit={upload}>
      <label className="field">Foto mata ikan (JPEG, PNG, atau WebP, maksimal 8 MB)
        <input name="photo" type="file" accept="image/jpeg,image/png,image/webp" required disabled={busy} />
      </label>
      {error && <p className="note note-error" role="alert">{error}</p>}
      <button className="btn btn-primary" disabled={busy}>{busy ? "Mengunggah…" : "Kirim foto"}</button>
    </form>}
  </div></main>;
}
