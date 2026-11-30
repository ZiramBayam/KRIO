"use client";

import { useState, type FormEvent } from "react";
import { AppShell } from "@/components/AppShell";
import { AdminEditor } from "@/components/AdminEditor";
import { Icon } from "@/components/Icon";
import { SignalBars } from "@/components/SignalBars";
import { StatusBadge } from "@/components/StatusBadge";
import { api, session, type Device, type RegisteredDevice } from "@/lib/api";
import { ago, deviceStatus, link } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";

export default function Perangkat() {
  const { data, error, refresh } = usePoll(() => api<Device[]>("/devices"), 10000);
  const [editor, setEditor] = useState<Device | "new" | null>(null);
  const [linkType, setLinkType] = useState<Device["link_type"]>("cellular");
  const [failure, setFailure] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState<RegisteredDevice | null>(null);
  const canEdit = session()?.user.role !== "viewer";
  const rows = data ?? [];
  const editing = editor && editor !== "new" ? editor : null;

  function open(target: Device | "new") {
    setFailure(""); setCreated(null);
    setLinkType(target === "new" ? "cellular" : target.link_type);
    setEditor(target);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const coordinate = (name: string) => (linkType === "lora" ? Number(form.get(name)) : null);
    const body = {
      label: String(form.get("label")).trim(), device_id: String(form.get("device_id")).trim(),
      link_type: linkType, static_lat: coordinate("static_lat"), static_lon: coordinate("static_lon"),
    };
    setBusy(true); setFailure("");
    try {
      if (editing) {
        await api<Device>(`/devices/${editing.id}`, { method: "PUT", body: JSON.stringify(body) });
        setMessage(`Perangkat ${body.label} diperbarui.`);
        setEditor(null);
      } else {
        const device = await api<RegisteredDevice>("/devices", { method: "POST", body: JSON.stringify(body) });
        setCreated(device);
        setMessage(`Perangkat ${device.label} terdaftar.`);
      }
      refresh();
    } catch (err) {
      setFailure(err instanceof Error && err.message.includes("already registered")
        ? "ID perangkat sudah dipakai perangkat lain." : err instanceof Error ? err.message : "Perangkat belum dapat disimpan.");
    } finally { setBusy(false); }
  }

  async function remove(d: Device) {
    if (!window.confirm(`Hapus ${d.label}? Perangkat yang sudah pernah mengirim data tidak dapat dihapus.`)) return;
    try {
      await api<void>(`/devices/${d.id}`, { method: "DELETE" });
      setMessage(`${d.label} dihapus.`); refresh();
    } catch (err) {
      setMessage(err instanceof Error && err.message.includes("cannot be deleted")
        ? `${d.label} sudah punya riwayat data atau pengiriman, jadi tetap disimpan untuk audit.`
        : err instanceof Error ? err.message : "Perangkat belum dapat dihapus.");
    }
  }

  return <AppShell>
    <div className="page-head"><div><h1>Manajemen perangkat</h1><p className="sub">Daftar diperbarui setiap 10 detik · {rows.length} perangkat terdaftar</p></div>
      {canEdit && <button className="btn btn-primary" onClick={() => open("new")}>Tambah perangkat</button>}</div>
    {message && <p className="note note-info" role="status">{message}</p>}
    {error && <div className="note note-error" role="alert">{error}<button className="btn btn-ghost btn-sm" onClick={refresh}>Coba lagi</button></div>}
    {!data && !error && <p className="note" role="status">Memuat daftar perangkat dari server…</p>}
    <section className="card admin-table-wrap" aria-label="Daftar perangkat"><table className="admin-table">
      <thead><tr>{["Label", "ID perangkat", "Koneksi", "Status pemantauan", "Sinyal", "Terakhir terlihat", ...(canEdit ? ["Tindakan"] : [])].map(t => <th key={t} scope="col">{t}</th>)}</tr></thead>
      <tbody>{rows.map(d => <tr key={d.id}><th scope="row">{d.label}</th>
        <td className="num">{d.device_id}</td><td>{link(d.link_type)}</td><td><StatusBadge status={deviceStatus(d)} /></td><td><SignalBars rssi={d.rssi} /></td><td>{ago(d.last_seen_at)}</td>
        {canEdit && <td><div className="admin-actions"><button className="btn btn-ghost btn-sm" aria-label={`Edit ${d.label}`} onClick={() => open(d)}><Icon name="edit" />Edit</button>
          <button className="btn btn-ghost btn-sm" aria-label={`Hapus ${d.label}`} onClick={() => remove(d)}><Icon name="trash" />Hapus</button></div></td>}</tr>)}</tbody>
    </table>{data && rows.length === 0 && <p className="panel">Belum ada perangkat. Tambahkan perangkat pertama untuk mulai memantau.</p>}</section>
    {editor && <AdminEditor title={editing ? "Edit perangkat" : "Tambah perangkat"} onClose={() => setEditor(null)}>
      {created ? <div className="admin-form">
        <div className="note note-info" role="status"><span><b>Perangkat {created.device_id} terdaftar</b>Simpan kunci di bawah ke firmware perangkat. Perangkat mengirimkannya sebagai header X-Device-Key setiap kali mengirim data.</span></div>
        <label className="field">Kunci perangkat<input readOnly className="input num" value={created.device_key} onFocus={(e) => e.currentTarget.select()} /></label>
        <button className="btn btn-primary" type="button" onClick={() => setEditor(null)}>Selesai</button>
      </div> : <form className="admin-form" onSubmit={submit}>
        <label className="field">Label<input autoFocus required name="label" className="input" defaultValue={editing?.label} maxLength={120} /></label>
        <label className="field">ID perangkat<input required name="device_id" className="input num" defaultValue={editing?.device_id} maxLength={100} pattern="[A-Za-z0-9._\-]+" title="Huruf, angka, titik, garis bawah, atau tanda hubung" /></label>
        <label className="field">Jenis koneksi<select name="link_type" className="input" value={linkType} onChange={(e) => setLinkType(e.target.value === "lora" ? "lora" : "cellular")}><option value="cellular">Seluler</option><option value="lora">LoRa</option></select></label>
        {linkType === "lora" && <>
          <p className="muted">Perangkat LoRa dipasang tetap di gudang, jadi lokasinya wajib diisi.</p>
          <label className="field">Lintang<input required name="static_lat" className="input num" type="number" step="any" min={-90} max={90} placeholder="-7.7956" /></label>
          <label className="field">Bujur<input required name="static_lon" className="input num" type="number" step="any" min={-180} max={180} placeholder="110.3695" /></label>
        </>}
        {failure && <p className="note note-error" role="alert">{failure}</p>}
        <button className="btn btn-primary" type="submit" disabled={busy}>{busy ? "Menyimpan..." : editing ? "Simpan perubahan" : "Daftarkan perangkat"}</button>
      </form>}
    </AdminEditor>}
  </AppShell>;
}
