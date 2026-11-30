"use client";

import { useState, type FormEvent } from "react";
import { AppShell } from "@/components/AppShell";
import { AdminEditor } from "@/components/AdminEditor";
import { Icon } from "@/components/Icon";
import { api, session, type Product } from "@/lib/api";
import { usePoll } from "@/lib/usePoll";

export default function Produk() {
  const { data, error, refresh } = usePoll(() => api<Product[]>("/products"), 30000);
  const [editor, setEditor] = useState<Product | "new" | null>(null);
  const [failure, setFailure] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const canEdit = session()?.user.role !== "viewer";
  const rows = data ?? [];
  const editing = editor && editor !== "new" ? editor : null;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = {
      name: String(form.get("name")).trim(), temp_min_c: Number(form.get("min")),
      temp_max_c: Number(form.get("max")), shelf_life_ref_h: Number(form.get("shelfHours")),
    };
    if (!(body.temp_min_c < body.temp_max_c)) { setFailure("Suhu minimum harus lebih rendah dari suhu maksimum."); return; }
    setBusy(true); setFailure("");
    try {
      await api<Product>(editing ? `/products/${editing.id}` : "/products",
        { method: editing ? "PUT" : "POST", body: JSON.stringify(editing ? { ...editing, ...body } : body) });
      setEditor(null); setMessage(`Produk ${body.name} ${editing ? "diperbarui" : "ditambahkan"}.`); refresh();
    } catch (err) {
      setFailure(err instanceof Error ? err.message : "Produk belum dapat disimpan.");
    } finally { setBusy(false); }
  }

  async function remove(p: Product) {
    if (!window.confirm(`Hapus ${p.name}? Produk yang pernah dipakai pengiriman tidak dapat dihapus.`)) return;
    try {
      await api<void>(`/products/${p.id}`, { method: "DELETE" });
      setMessage(`${p.name} dihapus.`); refresh();
    } catch (err) {
      setMessage(err instanceof Error && err.message.includes("cannot be deleted")
        ? `${p.name} sudah dipakai pengiriman, jadi tetap disimpan untuk riwayat.`
        : err instanceof Error ? err.message : "Produk belum dapat dihapus.");
    }
  }

  return <AppShell>
    <div className="page-head"><div><h1>Manajemen produk</h1><p className="sub">{rows.length} produk · Rentang suhu dipakai untuk peringatan dan umur simpan</p></div>
      {canEdit && <button className="btn btn-primary" onClick={() => { setFailure(""); setEditor("new"); }}>Tambah produk</button>}</div>
    <div className="note note-info"><span className="icon-chip icon-chip-info"><Icon name="box" /></span><p>Parameter umur simpan memakai nilai literatur untuk ikan segar dan belum dikalibrasi dengan data lokal. Gunakan sebagai perkiraan, bukan acuan keamanan pangan.</p></div>
    {message && <p className="note" role="status">{message}</p>}
    {error && <div className="note note-error" role="alert">{error}<button className="btn btn-ghost btn-sm" onClick={refresh}>Coba lagi</button></div>}
    {!data && !error && <p className="note" role="status">Memuat daftar produk dari server…</p>}
    <section className="card admin-table-wrap" aria-label="Daftar produk"><table className="admin-table">
      <thead><tr>{["Nama produk", "Rentang suhu", "Referensi umur simpan", ...(canEdit ? ["Tindakan"] : [])].map(t => <th key={t} scope="col">{t}</th>)}</tr></thead>
      <tbody>{rows.map(p => <tr key={p.id}><th scope="row">{p.name}</th><td className="num">{p.temp_min_c}–{p.temp_max_c} °C</td><td className="num">{p.shelf_life_ref_h} jam</td>
        {canEdit && <td><div className="admin-actions"><button className="btn btn-ghost btn-sm" aria-label={`Edit ${p.name}`} onClick={() => { setFailure(""); setEditor(p); }}><Icon name="edit" />Edit</button>
          <button className="btn btn-ghost btn-sm" aria-label={`Hapus ${p.name}`} onClick={() => remove(p)}><Icon name="trash" />Hapus</button></div></td>}</tr>)}</tbody>
    </table>{data && rows.length === 0 && <p className="panel">Belum ada produk. Tambahkan produk sebelum memulai pengiriman.</p>}</section>
    {editor && <AdminEditor title={editing ? "Edit produk" : "Tambah produk"} onClose={() => setEditor(null)}>
      <form className="admin-form" onSubmit={submit}>
        <label className="field">Nama produk<input autoFocus className="input" name="name" required maxLength={120} defaultValue={editing?.name} /></label>
        <label className="field">Suhu minimum (°C)<input className="input num" name="min" type="number" step="any" required defaultValue={editing?.temp_min_c} /></label>
        <label className="field">Suhu maksimum (°C)<input className="input num" name="max" type="number" step="any" required defaultValue={editing?.temp_max_c} /></label>
        <label className="field">Referensi umur simpan (jam)<input className="input num" name="shelfHours" type="number" min="0.01" step="any" required defaultValue={editing?.shelf_life_ref_h} /></label>
        {failure && <p className="note note-error" role="alert">{failure}</p>}
        <button className="btn btn-primary" type="submit" disabled={busy}>{busy ? "Menyimpan..." : "Simpan"}</button>
      </form></AdminEditor>}
  </AppShell>;
}
