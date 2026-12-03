"use client";

import { Package, Pencil, Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { AdminEditor } from "@/components/AdminEditor";
import { AppShell } from "@/components/AppShell";
import { api, session, type Product } from "@/lib/api";
import { usePoll } from "@/lib/usePoll";

export default function ProdukPage() {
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
      name: String(form.get("name")).trim(),
      temp_min_c: Number(form.get("min")),
      temp_max_c: Number(form.get("max")),
      shelf_life_ref_h: Number(form.get("shelfHours")),
    };
    if (!(body.temp_min_c < body.temp_max_c)) {
      setFailure("Suhu minimum harus lebih rendah dari suhu maksimum.");
      return;
    }
    setBusy(true);
    setFailure("");
    try {
      await api<Product>(editing ? `/products/${editing.id}` : "/products", {
        method: editing ? "PUT" : "POST",
        body: JSON.stringify(editing ? { ...editing, ...body } : body),
      });
      setEditor(null);
      setMessage(`Produk ${body.name} ${editing ? "diperbarui" : "ditambahkan"}.`);
      refresh();
    } catch (err) {
      setFailure(err instanceof Error ? err.message : "Produk belum dapat disimpan.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(p: Product) {
    if (!window.confirm(`Hapus ${p.name}? Produk yang pernah dipakai pengiriman tidak dapat dihapus.`)) return;
    try {
      await api<void>(`/products/${p.id}`, { method: "DELETE" });
      setMessage(`${p.name} dihapus.`);
      refresh();
    } catch (err) {
      setMessage(
        err instanceof Error && err.message.includes("cannot be deleted")
          ? `${p.name} sudah dipakai pengiriman, jadi tetap disimpan untuk riwayat.`
          : err instanceof Error
            ? err.message
            : "Produk belum dapat dihapus.",
      );
    }
  }

  return (
    <AppShell>
      <div className="subpage-head">
        <div>
          <h1 className="page-title">Manajemen produk</h1>
          <p className="page-subtitle">
            {rows.length} produk terdaftar, rentang suhu dipakai untuk peringatan dan estimasi umur simpan.
          </p>
        </div>
        {canEdit && (
          <button
            type="button"
            className="btn-pill-primary"
            onClick={() => {
              setFailure("");
              setEditor("new");
            }}
          >
            <Plus size={15} />
            <span>Tambah produk</span>
          </button>
        )}
      </div>

      <div className="note-box is-info">
        <div style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
          <Package size={17} style={{ marginTop: 2, flexShrink: 0, color: "var(--color-accent)" }} />
          <span>
            Parameter umur simpan memakai nilai literatur untuk ikan segar dan belum dikalibrasi dengan data lokal. Gunakan sebagai perkiraan, bukan acuan keamanan pangan.
          </span>
        </div>
      </div>

      {message && (
        <div className="note-box" role="status">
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
          Memuat daftar produk dari server...
        </div>
      )}

      <section className="data-table-wrap" aria-label="Daftar produk">
        <table className="data-table">
          <thead>
            <tr>
              {["Nama produk", "Rentang suhu ideal", "Referensi umur simpan", ...(canEdit ? ["Tindakan"] : [])].map((t) => (
                <th key={t} scope="col" className={t === "Tindakan" ? "is-actions" : undefined}>
                  {t}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((p) => (
              <tr key={p.id}>
                <th scope="row">{p.name}</th>
                <td className="num">
                  {p.temp_min_c} hingga {p.temp_max_c} °C
                </td>
                <td className="num">{p.shelf_life_ref_h} jam</td>
                {canEdit && (
                  <td className="is-actions">
                    <div className="table-actions">
                      <button
                        type="button"
                        className="btn-ghost is-sm"
                        aria-label={`Edit ${p.name}`}
                        onClick={() => {
                          setFailure("");
                          setEditor(p);
                        }}
                      >
                        <Pencil size={13} />
                        <span>Edit</span>
                      </button>
                      <button
                        type="button"
                        className="btn-ghost is-sm is-danger-hover"
                        aria-label={`Hapus ${p.name}`}
                        onClick={() => remove(p)}
                      >
                        <Trash2 size={13} />
                        <span>Hapus</span>
                      </button>
                    </div>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
        {data && rows.length === 0 && (
          <p className="muted" style={{ padding: 20 }}>
            Belum ada produk. Tambahkan produk sebelum memulai pengiriman.
          </p>
        )}
      </section>

      {editor && (
        <AdminEditor title={editing ? "Edit produk" : "Tambah produk"} onClose={() => setEditor(null)}>
          <form onSubmit={submit} style={{ display: "grid", gap: 8 }}>
            <label className="field-group">
              <span>Nama produk</span>
              <input autoFocus className="field-input" name="name" required maxLength={120} defaultValue={editing?.name} />
            </label>
            <div className="field-row-2">
              <label className="field-group">
                <span>Suhu minimum (°C)</span>
                <input className="field-input num" name="min" type="number" step="any" required defaultValue={editing?.temp_min_c} />
              </label>
              <label className="field-group">
                <span>Suhu maksimum (°C)</span>
                <input className="field-input num" name="max" type="number" step="any" required defaultValue={editing?.temp_max_c} />
              </label>
            </div>
            <label className="field-group">
              <span>Referensi umur simpan (jam)</span>
              <input
                className="field-input num"
                name="shelfHours"
                type="number"
                min="0.01"
                step="any"
                required
                defaultValue={editing?.shelf_life_ref_h}
              />
            </label>
            {failure && (
              <div className="note-box is-error" role="alert">
                {failure}
              </div>
            )}
            <button type="submit" className="btn-pill-primary" disabled={busy} style={{ marginTop: 8 }}>
              {busy ? "Menyimpan..." : "Simpan"}
            </button>
          </form>
        </AdminEditor>
      )}
    </AppShell>
  );
}
