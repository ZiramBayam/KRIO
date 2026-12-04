"use client";

import { ChevronDown, Package, Pencil, Plus, RotateCcw, Trash2 } from "lucide-react";
import { Suspense, useCallback, useMemo, useState, type FormEvent } from "react";
import { AdminEditor } from "@/components/AdminEditor";
import { AiInfo } from "@/components/AiInfo";
import { AppShell } from "@/components/AppShell";
import { OnboardingFormLink } from "@/components/OnboardingFormLink";
import { api, session, type Product } from "@/lib/api";
import { numId } from "@/lib/format";
import {
  cToTRefK,
  DEFAULT_EA_KJ,
  DEFAULT_SHELF_LIFE_H,
  DEFAULT_T_REF_C,
  EA_KJ_MAX,
  EA_KJ_MIN,
  eaToKj,
  formatCompactNumber,
  isDefaultKinetics,
  kjToEa,
  shelfLifePreview,
  T_REF_C_MAX,
  T_REF_C_MIN,
  tRefToC,
} from "@/lib/kinetics";
import { usePoll } from "@/lib/usePoll";

type FormValues = {
  name: string;
  min: string;
  max: string;
  shelfHours: string;
  eaKj: string;
  tRefC: string;
};

function initialForm(product: Product | null): FormValues {
  if (!product) {
    return {
      name: "",
      min: "0",
      max: "4",
      shelfHours: String(DEFAULT_SHELF_LIFE_H),
      eaKj: String(DEFAULT_EA_KJ),
      tRefC: String(DEFAULT_T_REF_C),
    };
  }
  return {
    name: product.name,
    min: String(product.temp_min_c),
    max: String(product.temp_max_c),
    shelfHours: String(product.shelf_life_ref_h),
    eaKj: String(eaToKj(product.ea_j_per_mol)),
    tRefC: String(tRefToC(product.t_ref_k)),
  };
}

function parseNum(raw: string): number {
  const cleaned = raw.trim().replace(",", ".");
  if (!cleaned) return Number.NaN;
  return Number(cleaned);
}

export default function ProdukPage() {
  const { data, error, refresh } = usePoll(() => api<Product[]>("/products"), 30000);
  const [editor, setEditor] = useState<Product | "new" | null>(null);
  const [form, setForm] = useState<FormValues>(() => initialForm(null));
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [failure, setFailure] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const role = session()?.user.role;
  const canEdit = role === "owner" || role === "admin";
  const rows = data ?? [];
  const editing = editor && editor !== "new" ? editor : null;

  const openNew = useCallback(() => {
    if (!canEdit) return;
    setFailure("");
    setForm(initialForm(null));
    setAdvancedOpen(false);
    setEditor("new");
  }, [canEdit]);

  function openEdit(product: Product) {
    if (!canEdit) return;
    setFailure("");
    setForm(initialForm(product));
    setAdvancedOpen(!isDefaultKinetics(product.ea_j_per_mol, product.t_ref_k));
    setEditor(product);
  }

  function resetKineticsToDefault() {
    setForm((prev) => ({
      ...prev,
      eaKj: String(DEFAULT_EA_KJ),
      tRefC: String(DEFAULT_T_REF_C),
    }));
  }

  const previewRows = useMemo(() => {
    return shelfLifePreview(parseNum(form.shelfHours), parseNum(form.eaKj), parseNum(form.tRefC));
  }, [form.shelfHours, form.eaKj, form.tRefC]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canEdit) return;

    const name = form.name.trim();
    const tempMin = parseNum(form.min);
    const tempMax = parseNum(form.max);
    const shelfHours = parseNum(form.shelfHours);
    const eaKj = parseNum(form.eaKj);
    const tRefC = parseNum(form.tRefC);

    if (!name) {
      setFailure("Nama produk wajib diisi.");
      return;
    }
    if (!Number.isFinite(tempMin) || !Number.isFinite(tempMax)) {
      setFailure("Suhu minimum dan maksimum wajib diisi dengan angka.");
      return;
    }
    if (!(tempMin < tempMax)) {
      setFailure("Suhu minimum harus lebih rendah dari suhu maksimum.");
      return;
    }
    if (!Number.isFinite(shelfHours) || shelfHours <= 0) {
      setFailure("Referensi umur simpan harus lebih dari 0 jam.");
      return;
    }
    if (!Number.isFinite(eaKj) || eaKj < EA_KJ_MIN || eaKj > EA_KJ_MAX) {
      setAdvancedOpen(true);
      setFailure(`Energi aktivasi (Ea) harus antara ${EA_KJ_MIN} sampai ${EA_KJ_MAX} kJ/mol.`);
      return;
    }
    if (!Number.isFinite(tRefC) || tRefC < T_REF_C_MIN || tRefC > T_REF_C_MAX) {
      setAdvancedOpen(true);
      setFailure(`Suhu referensi harus antara ${T_REF_C_MIN} sampai ${T_REF_C_MAX} °C.`);
      return;
    }

    const body = {
      name,
      temp_min_c: tempMin,
      temp_max_c: tempMax,
      shelf_life_ref_h: shelfHours,
      ea_j_per_mol: kjToEa(eaKj),
      t_ref_k: cToTRefK(tRefC),
    };

    setBusy(true);
    setFailure("");
    try {
      await api<Product>(editing ? `/products/${editing.id}` : "/products", {
        method: editing ? "PUT" : "POST",
        body: JSON.stringify(body),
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
    if (!canEdit) return;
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
      <Suspense fallback={null}>
        <OnboardingFormLink canEdit={canEdit} onOpen={openNew} />
      </Suspense>
      <div className="subpage-head">
        <div>
          <h1 className="page-title">Manajemen produk</h1>
          <p className="page-subtitle">
            {rows.length} produk terdaftar, rentang suhu dipakai untuk peringatan dan estimasi umur simpan.
          </p>
        </div>
        <button
          type="button"
          className="btn-pill-primary"
          disabled={!canEdit}
          aria-disabled={!canEdit}
          title={
            canEdit
              ? "Tambah profil produk baru"
              : "Akun Anda dalam mode lihat saja. Hubungi pemilik atau admin untuk menambah produk."
          }
          onClick={openNew}
        >
          <Plus size={15} />
          <span>Tambah produk</span>
        </button>
      </div>

      {!canEdit && (
        <div className="note-box" role="status">
          Akun Anda dalam mode lihat saja. Hubungi pemilik atau admin untuk menambah, mengubah, atau menghapus produk.
        </div>
      )}

      <div className="note-box is-info product-info-banner">
        <div className="product-info-banner-copy">
          <Package size={17} style={{ marginTop: 2, flexShrink: 0, color: "var(--color-accent)" }} aria-hidden="true" />
          <span>
            Parameter umur simpan memakai nilai literatur untuk ikan segar dan belum dikalibrasi dengan data lokal.
            Gunakan sebagai perkiraan, bukan acuan keamanan pangan.
          </span>
        </div>
        <AiInfo kind="shelflife" label="Penjelasan" />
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
        <table className="data-table product-table">
          <thead>
            <tr>
              <th scope="col">Nama produk</th>
              <th scope="col">Rentang suhu ideal</th>
              <th scope="col">Referensi umur simpan</th>
              <th scope="col">Parameter kinetika</th>
              <th scope="col" className="is-actions">
                Tindakan
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((p) => {
              const eaKj = eaToKj(p.ea_j_per_mol);
              const tRefC = tRefToC(p.t_ref_k);
              const isDefault = isDefaultKinetics(p.ea_j_per_mol, p.t_ref_k);
              return (
                <tr key={p.id}>
                  <th scope="row" className="product-cell-name">
                    {p.name}
                  </th>
                  <td className="num" data-label="Rentang suhu ideal">
                    {formatCompactNumber(p.temp_min_c)} hingga {formatCompactNumber(p.temp_max_c)} °C
                  </td>
                  <td className="num" data-label="Referensi umur simpan">
                    {formatCompactNumber(p.shelf_life_ref_h)} jam
                  </td>
                  <td data-label="Parameter kinetika">
                    <div className="kinetics-cell">
                      <span className="num">
                        Ea {formatCompactNumber(eaKj)} kJ/mol, referensi {formatCompactNumber(tRefC)} °C
                      </span>
                      {isDefault ? (
                        <span className="chip">Nilai bawaan literatur</span>
                      ) : (
                        <span className="chip is-custom-kinetics">Disesuaikan</span>
                      )}
                    </div>
                  </td>
                  <td className="is-actions" data-label="Tindakan">
                    <div className="table-actions">
                      <button
                        type="button"
                        className="btn-ghost is-sm"
                        aria-label={`Edit ${p.name}`}
                        disabled={!canEdit}
                        title={canEdit ? `Edit ${p.name}` : "Akun Anda hanya dapat melihat data."}
                        onClick={() => openEdit(p)}
                      >
                        <Pencil size={13} />
                        <span>Edit</span>
                      </button>
                      <button
                        type="button"
                        className="btn-ghost is-sm is-danger-hover"
                        aria-label={`Hapus ${p.name}`}
                        disabled={!canEdit}
                        title={canEdit ? `Hapus ${p.name}` : "Akun Anda hanya dapat melihat data."}
                        onClick={() => remove(p)}
                      >
                        <Trash2 size={13} />
                        <span>Hapus</span>
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {data && rows.length === 0 && (
          <p className="muted" style={{ padding: 20 }}>
            Belum ada produk. Tambahkan produk sebelum memulai pengiriman.
          </p>
        )}
      </section>

      {canEdit && editor && (
        <AdminEditor title={editing ? "Edit produk" : "Tambah produk"} onClose={() => setEditor(null)}>
          <form onSubmit={submit} noValidate style={{ display: "grid", gap: 8 }}>
            <label className="field-group">
              <span>Nama produk</span>
              <input
                autoFocus
                className="field-input"
                name="name"
                required
                maxLength={120}
                placeholder="Mis. Ikan Tongkol Segar"
                value={form.name}
                onChange={(e) => setForm((prev) => ({ ...prev, name: e.target.value }))}
              />
            </label>

            <div className="field-row-2">
              <label className="field-group">
                <span>Suhu minimum (°C)</span>
                <input
                  className="field-input num"
                  name="min"
                  type="number"
                  step="any"
                  required
                  value={form.min}
                  onChange={(e) => setForm((prev) => ({ ...prev, min: e.target.value }))}
                />
              </label>
              <label className="field-group">
                <span>Suhu maksimum (°C)</span>
                <input
                  className="field-input num"
                  name="max"
                  type="number"
                  step="any"
                  required
                  value={form.max}
                  onChange={(e) => setForm((prev) => ({ ...prev, max: e.target.value }))}
                />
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
                value={form.shelfHours}
                onChange={(e) => setForm((prev) => ({ ...prev, shelfHours: e.target.value }))}
              />
            </label>

            <details
              className="kinetics-details"
              open={advancedOpen}
              onToggle={(e) => setAdvancedOpen(e.currentTarget.open)}
            >
              <summary className="kinetics-summary">
                <span>Pengaturan lanjutan (kinetika umur simpan)</span>
                <ChevronDown size={15} className="kinetics-chevron" aria-hidden="true" />
              </summary>

              <div className="kinetics-details-body">
                <div className="field-row-2">
                  <label className="field-group" style={{ marginBottom: 0 }}>
                    <span>Energi aktivasi Ea (kJ/mol)</span>
                    <input
                      className="field-input num"
                      name="eaKj"
                      type="number"
                      min={EA_KJ_MIN}
                      max={EA_KJ_MAX}
                      step={1}
                      value={form.eaKj}
                      onChange={(e) => setForm((prev) => ({ ...prev, eaKj: e.target.value }))}
                    />
                  </label>
                  <label className="field-group" style={{ marginBottom: 0 }}>
                    <span>Suhu referensi (°C)</span>
                    <input
                      className="field-input num"
                      name="tRefC"
                      type="number"
                      min={T_REF_C_MIN}
                      max={T_REF_C_MAX}
                      step="any"
                      value={form.tRefC}
                      onChange={(e) => setForm((prev) => ({ ...prev, tRefC: e.target.value }))}
                    />
                  </label>
                </div>

                <div className="kinetics-helper">
                  <p className="muted" style={{ fontSize: 12, lineHeight: 1.5, margin: 0 }}>
                    Nilai literatur umum untuk ikan segar. Ubah hanya bila Anda punya data kalibrasi dari spesies dan
                    cara penanganan Anda.
                  </p>
                  <button
                    type="button"
                    className="kinetics-reset-btn"
                    onClick={resetKineticsToDefault}
                  >
                    <RotateCcw size={13} aria-hidden="true" />
                    <span>Kembalikan ke nilai bawaan</span>
                  </button>
                </div>

                <div className="kinetics-preview">
                  <div className="kinetics-preview-title">Perkiraan umur simpan pada suhu tetap</div>
                  {previewRows.length > 0 ? (
                    <table className="kinetics-preview-table" aria-label="Perkiraan umur simpan pada suhu tetap">
                      <thead>
                        <tr>
                          <th scope="col">Suhu tetap</th>
                          <th scope="col" className="is-right">
                            Perkiraan umur simpan
                          </th>
                        </tr>
                      </thead>
                      <tbody>
                        {previewRows.map((row) => (
                          <tr key={row.tempC}>
                            <td className="num">{row.tempC} °C</td>
                            <td className="num is-right">{numId(row.days, 1)} hari</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <p className="muted" style={{ fontSize: 12, margin: 0 }}>
                      Isi referensi umur simpan (&gt; 0 jam), Ea ({EA_KJ_MIN} sampai {EA_KJ_MAX} kJ/mol), dan suhu referensi (
                      {T_REF_C_MIN} hingga {T_REF_C_MAX} °C) untuk melihat perkiraan.
                    </p>
                  )}
                </div>
              </div>
            </details>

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
