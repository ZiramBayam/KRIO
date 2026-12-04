"use client";

import { Check, Copy, ExternalLink, KeyRound, Pencil, Plus, Trash2, Zap } from "lucide-react";
import Link from "next/link";
import { Suspense, useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { AdminEditor } from "@/components/AdminEditor";
import { AppShell } from "@/components/AppShell";
import { OnboardingFormLink } from "@/components/OnboardingFormLink";
import { SignalBars } from "@/components/SignalBars";
import { StatusBadge } from "@/components/StatusBadge";
import { api, session, type Device, type RegisteredDevice } from "@/lib/api";
import { ago, deviceStatus, isStale, link } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";

type DeviceKey = Pick<RegisteredDevice, "device_id" | "device_key">;

export default function PerangkatPage() {
  const { data, error, refresh } = usePoll(() => api<Device[]>("/devices"), 10000);
  const [editor, setEditor] = useState<Device | "new" | null>(null);
  const [linkType, setLinkType] = useState<Device["link_type"]>("cellular");
  const [failure, setFailure] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [keyTarget, setKeyTarget] = useState<Device | null>(null);
  const [deviceKey, setDeviceKey] = useState<DeviceKey | null>(null);
  const [copied, setCopied] = useState(false);
  const keyInputRef = useRef<HTMLInputElement>(null);
  const panelVersion = useRef(0);
  const keyRequest = useRef<AbortController | null>(null);
  const copyTimer = useRef<number | undefined>(undefined);
  const role = session()?.user.role;
  const canEdit = role === "owner" || role === "admin";
  const rows = data ?? [];
  const editing = editor && editor !== "new" ? editor : null;

  const clearPanel = useCallback(() => {
    panelVersion.current += 1;
    keyRequest.current?.abort();
    keyRequest.current = null;
    window.clearTimeout(copyTimer.current);
    setFailure("");
    setDeviceKey(null);
    setCopied(false);
    setBusy(false);
  }, []);

  useEffect(() => () => {
    panelVersion.current += 1;
    keyRequest.current?.abort();
    window.clearTimeout(copyTimer.current);
  }, []);

  const open = useCallback((target: Device | "new") => {
    clearPanel();
    setKeyTarget(null);
    setLinkType(target === "new" ? "cellular" : target.link_type);
    setEditor(target);
  }, [clearPanel]);
  const openNew = useCallback(() => open("new"), [open]);

  function closePanel() {
    clearPanel();
    setEditor(null);
    setKeyTarget(null);
  }

  async function showKey() {
    if (!keyTarget || !canEdit || keyRequest.current) return;
    const request = new AbortController();
    keyRequest.current = request;
    setBusy(true);
    setFailure("");
    try {
      const key = await api<DeviceKey>(`/devices/${keyTarget.id}/key`, {
        signal: request.signal,
        cache: "no-store",
      });
      if (!request.signal.aborted) setDeviceKey(key);
    } catch {
      if (!request.signal.aborted) setFailure("Kunci perangkat belum dapat dimuat. Coba lagi.");
    } finally {
      if (keyRequest.current === request) {
        keyRequest.current = null;
        setBusy(false);
      }
    }
  }

  async function copyDeviceKey() {
    if (!deviceKey) return;
    const version = panelVersion.current;
    function markCopied() {
      if (version !== panelVersion.current) return;
      setCopied(true);
      window.clearTimeout(copyTimer.current);
      copyTimer.current = window.setTimeout(() => setCopied(false), 2400);
    }
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(deviceKey.device_key);
        markCopied();
        return;
      }
    } catch {
      /* fallback to input selection below */
    }
    const input = version === panelVersion.current ? keyInputRef.current : null;
    if (input) {
      input.focus();
      input.select();
      try {
        if (document.execCommand("copy")) markCopied();
      } catch {
        /* input remains selected so user can press Ctrl+C */
      }
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const coordinate = (name: string) => (linkType === "lora" ? Number(form.get(name)) : null);
    const body = {
      label: String(form.get("label")).trim(),
      device_id: String(form.get("device_id")).trim(),
      link_type: linkType,
      static_lat: coordinate("static_lat"),
      static_lon: coordinate("static_lon"),
    };
    const version = panelVersion.current;
    setBusy(true);
    setFailure("");
    try {
      if (editing) {
        await api<Device>(`/devices/${editing.id}`, { method: "PUT", body: JSON.stringify(body) });
        setMessage(`Perangkat ${body.label} diperbarui.`);
        if (version === panelVersion.current) closePanel();
      } else {
        const device = await api<RegisteredDevice>("/devices", { method: "POST", body: JSON.stringify(body) });
        if (version === panelVersion.current) {
          setDeviceKey({ device_id: device.device_id, device_key: device.device_key });
        }
        setMessage(`Perangkat ${device.label} terdaftar.`);
      }
      refresh();
    } catch (err) {
      if (version !== panelVersion.current) return;
      setFailure(
        err instanceof Error && err.message.includes("already registered")
          ? "ID perangkat sudah dipakai perangkat lain."
          : err instanceof Error
            ? err.message
            : "Perangkat belum dapat disimpan.",
      );
    } finally {
      if (version === panelVersion.current) setBusy(false);
    }
  }

  async function remove(d: Device) {
    if (!window.confirm(`Hapus ${d.label}? Perangkat yang sudah pernah mengirim data tidak dapat dihapus.`)) return;
    try {
      await api<void>(`/devices/${d.id}`, { method: "DELETE" });
      setMessage(`${d.label} dihapus.`);
      refresh();
    } catch (err) {
      setMessage(
        err instanceof Error && err.message.includes("cannot be deleted")
          ? `${d.label} sudah punya riwayat data atau pengiriman, jadi tetap disimpan untuk audit.`
          : err instanceof Error
            ? err.message
            : "Perangkat belum dapat dihapus.",
      );
    }
  }

  return (
    <AppShell>
      <Suspense fallback={null}>
        <OnboardingFormLink canEdit={canEdit} onOpen={openNew} />
      </Suspense>
      <div className="subpage-head">
        <div>
          <h1 className="page-title">Manajemen perangkat</h1>
          <p className="page-subtitle">
            Daftar diperbarui setiap 10 detik, total {rows.length} boks pendingin terdaftar.
          </p>
        </div>
        {canEdit && (
          <button type="button" className="btn-pill-primary" onClick={openNew}>
            <Plus size={15} />
            <span>Tambah perangkat</span>
          </button>
        )}
      </div>

      {message && (
        <div className="note-box is-info" role="status">
          {message}
        </div>
      )}
      {error && (
        <div className="note-box is-error" role="alert">
          <span>{error}</span>
          <button type="button" className="btn-ghost is-sm" onClick={refresh}>
            Coba lagi
          </button>
        </div>
      )}
      {!data && !error && (
        <div className="note-box" role="status">
          Memuat daftar perangkat dari server...
        </div>
      )}

      <section className="data-table-wrap" aria-label="Daftar perangkat">
        <table className="data-table">
          <thead>
            <tr>
              {["Label", "ID perangkat", "Koneksi", "Status pemantauan", "Sinyal", "Terakhir terlihat", "Tindakan"].map((t) => (
                <th key={t} scope="col" className={t === "Tindakan" ? "is-actions" : undefined}>
                  {t}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((d) => (
              <tr key={d.id}>
                <th scope="row">{d.label}</th>
                <td className="num">{d.device_id}</td>
                <td>{link(d.link_type)}</td>
                <td>
                  <StatusBadge status={deviceStatus(d)} />
                </td>
                <td>
                  <SignalBars rssi={d.rssi} offline={isStale(d)} />
                </td>
                <td className="muted">{ago(d.last_seen_at)}</td>
                <td className="is-actions">
                  <div className="table-actions">
                    <Link href={`/devices/?id=${d.id}`} className="btn-ghost is-sm">
                      <ExternalLink size={13} />
                      <span>Detail</span>
                    </Link>
                    {canEdit && (
                      <>
                        <button
                          type="button"
                          className="btn-ghost is-sm"
                          aria-label={`Kunci ${d.label}`}
                          onClick={() => { clearPanel(); setKeyTarget(d); }}
                        >
                          <KeyRound size={13} />
                          <span>Kunci</span>
                        </button>
                        <button type="button" className="btn-ghost is-sm" aria-label={`Edit ${d.label}`} onClick={() => open(d)}>
                          <Pencil size={13} />
                          <span>Edit</span>
                        </button>
                        <button
                          type="button"
                          className="btn-ghost is-sm is-danger-hover"
                          aria-label={`Hapus ${d.label}`}
                          onClick={() => remove(d)}
                        >
                          <Trash2 size={13} />
                          <span>Hapus</span>
                        </button>
                      </>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {data && rows.length === 0 && (
          <p className="muted" style={{ padding: 20 }}>
            Belum ada perangkat. Tambahkan perangkat pertama untuk mulai memantau.
          </p>
        )}
      </section>

      {(editor || keyTarget) && (
        <AdminEditor title={keyTarget ? "Kunci perangkat" : editing ? "Edit perangkat" : "Tambah perangkat"} onClose={closePanel}>
          {deviceKey ? (
            <div style={{ display: "grid", gap: 14 }}>
              <div className="note-box is-info" role="status">
                <div>
                  <b>{keyTarget ? `Kunci untuk ${keyTarget.label}` : `Perangkat ${deviceKey.device_id} terdaftar`}</b>
                  <span>Simpan kunci ini dengan aman untuk konfigurasi perangkat Anda.</span>
                </div>
              </div>
              <div className="field-group" style={{ marginBottom: 0 }}>
                <label htmlFor="created-device-key">Kunci perangkat</label>
                <div className="device-key-row">
                  <input
                    id="created-device-key"
                    ref={keyInputRef}
                    readOnly
                    className="field-input num"
                    value={deviceKey.device_key}
                    onFocus={(e) => e.currentTarget.select()}
                  />
                  <button type="button" className="btn-ghost" onClick={copyDeviceKey}>
                    {copied ? <Check size={15} /> : <Copy size={15} />}
                    <span>{copied ? "Tersalin" : "Salin kunci"}</span>
                  </button>
                </div>
                <span className="field-hint" aria-live="polite">
                  {copied
                    ? "Kunci perangkat disalin ke clipboard."
                    : "Klik Salin kunci atau pilih teks untuk menyalin."}
                </span>
              </div>
              {!keyTarget && <div className="note-box">
                <div>
                  <b>Belum punya perangkat fisik? Coba lewat Simulasi</b>
                  <span>
                    Anda bisa langsung menguji pemantauan suhu dan peringatan tanpa menunggu sensor terpasang.{" "}
                    <Link href="/simulasi/" className="text-link" style={{ display: "inline-flex" }}>
                      <Zap size={13} />
                      <span>Buka Simulasi</span>
                    </Link>
                  </span>
                </div>
              </div>}
              <button type="button" className="btn-pill-primary" onClick={closePanel}>
                Selesai
              </button>
            </div>
          ) : keyTarget ? (
            <>
              <p>Kunci ini memberi akses mengirim data atas nama boks ini. Simpan dengan aman.</p>
              {failure && <div className="note-box is-error" role="alert">{failure}</div>}
              <div className="subpage-actions" style={{ marginTop: 16 }}>
                <button type="button" className="btn-ghost" onClick={closePanel}>Batal</button>
                <button type="button" className="btn-pill-primary" onClick={showKey} disabled={busy}>
                  {busy ? "Memuat..." : "Tampilkan kunci"}
                </button>
              </div>
            </>
          ) : (
            <form onSubmit={submit} style={{ display: "grid", gap: 8 }}>
              <label className="field-group">
                <span>Label boks</span>
                <input autoFocus required name="label" className="field-input" defaultValue={editing?.label} maxLength={120} />
              </label>
              <label className="field-group">
                <span>ID perangkat</span>
                <input
                  required
                  name="device_id"
                  className="field-input num"
                  defaultValue={editing?.device_id}
                  maxLength={100}
                  pattern="[A-Za-z0-9._\-]+"
                  title="Huruf, angka, titik, garis bawah, atau tanda hubung"
                />
              </label>
              <label className="field-group">
                <span>Jenis koneksi</span>
                <select
                  name="link_type"
                  className="field-input"
                  value={linkType}
                  onChange={(e) => setLinkType(e.target.value === "lora" ? "lora" : "cellular")}
                >
                  <option value="cellular">Seluler</option>
                  <option value="lora">LoRa</option>
                </select>
              </label>
              {linkType === "lora" && (
                <>
                  <p className="muted" style={{ fontSize: 12.5, marginBottom: 4 }}>
                    Perangkat LoRa dipasang tetap di gudang, jadi lokasinya wajib diisi.
                  </p>
                  <div className="field-row-2">
                    <label className="field-group">
                      <span>Lintang</span>
                      <input required name="static_lat" className="field-input num" type="number" step="any" min={-90} max={90} placeholder="-7.7956" />
                    </label>
                    <label className="field-group">
                      <span>Bujur</span>
                      <input required name="static_lon" className="field-input num" type="number" step="any" min={-180} max={180} placeholder="110.3695" />
                    </label>
                  </div>
                </>
              )}
              {failure && (
                <div className="note-box is-error" role="alert">
                  {failure}
                </div>
              )}
              <button type="submit" className="btn-pill-primary" disabled={busy} style={{ marginTop: 8 }}>
                {busy ? "Menyimpan..." : editing ? "Simpan perubahan" : "Daftarkan perangkat"}
              </button>
            </form>
          )}
        </AdminEditor>
      )}
    </AppShell>
  );
}
