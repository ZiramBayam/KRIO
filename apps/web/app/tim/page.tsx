"use client";

import {
  Check,
  Copy,
  Dices,
  Eye,
  EyeOff,
  KeyRound,
  MoreHorizontal,
  Plus,
  ShieldAlert,
  Trash2,
  UserPlus,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { AdminEditor } from "@/components/AdminEditor";
import { AppShell } from "@/components/AppShell";
import { ApiError, api, session, type Role, type TeamUser, type User } from "@/lib/api";
import { stamp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";

type MemberRole = "admin" | "viewer";

const ROLE_META: Record<Role, { label: string; desc: string }> = {
  owner: {
    label: "Pemilik",
    desc: "Semua akses termasuk mengelola tim.",
  },
  admin: {
    label: "Admin",
    desc: "Kelola perangkat, produk, pengiriman, dan peringatan.",
  },
  viewer: {
    label: "Hanya lihat",
    desc: "Melihat data tanpa mengubah apa pun.",
  },
};

const ALPHANUM = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789";
const UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ";
const LOWER = "abcdefghijkmnopqrstuvwxyz";
const DIGITS = "23456789";

function randomIndex(max: number): number {
  const limit = Math.floor(256 / max) * max;
  const buf = new Uint8Array(1);
  let value = limit;
  while (value >= limit) {
    crypto.getRandomValues(buf);
    value = buf[0];
  }
  return value % max;
}

function generateRandomPassword(length = 12): string {
  const chars = [
    UPPER[randomIndex(UPPER.length)],
    LOWER[randomIndex(LOWER.length)],
    DIGITS[randomIndex(DIGITS.length)],
  ];
  while (chars.length < length) {
    chars.push(ALPHANUM[randomIndex(ALPHANUM.length)]);
  }
  for (let i = chars.length - 1; i > 0; i -= 1) {
    const j = randomIndex(i + 1);
    const tmp = chars[i];
    chars[i] = chars[j];
    chars[j] = tmp;
  }
  return chars.join("");
}

function formatTeamError(err: unknown, fallback = "Permintaan belum dapat diproses."): string {
  if (err instanceof ApiError) {
    const msg = err.message.toLowerCase();
    if (err.status === 403) return "Anda tidak punya izin untuk tindakan ini.";
    if (err.status === 404) return "Anggota tidak ditemukan.";
    if (err.status === 409) {
      if (msg.includes("email")) return "Email ini sudah terdaftar.";
      if (msg.includes("owner")) return "Akun pemilik tidak dapat diubah atau dihapus.";
      if (msg.includes("audit") || msg.includes("cannot be deleted")) {
        return "Anggota ini memiliki riwayat foto pemeriksaan, sehingga tetap disimpan untuk jejak audit.";
      }
      return "Tindakan tidak dapat dilakukan pada akun ini.";
    }
    if (err.status === 422) {
      if (msg.includes("own password")) {
        return "Kata sandi akun sendiri tidak dapat diatur ulang di sini.";
      }
      if (msg.includes("72 byte")) {
        return "Kata sandi maksimal 72 byte.";
      }
      if (msg.includes("email") && !msg.includes("password")) {
        return "Format email tidak valid.";
      }
      return "Kata sandi minimal 8 karakter.";
    }
    return err.message || fallback;
  }
  return err instanceof Error ? err.message : fallback;
}

type ModalState =
  | { kind: "create" }
  | { kind: "password"; member: TeamUser }
  | { kind: "delete"; member: TeamUser }
  | null;

type RevealedSecret = {
  title: string;
  email: string;
  password: string;
  note: string;
};

export default function TimPage() {
  const [me, setMe] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    setMe(session()?.user ?? null);
    setReady(true);
  }, []);

  const isOwner = me?.role === "owner";
  const isViewer = me?.role === "viewer";
  const canView = ready && me !== null && !isViewer;

  const { data, error, refresh, setData } = usePoll(
    () => (canView ? api<TeamUser[]>("/users") : Promise.resolve<TeamUser[]>([])),
    30000,
    [canView],
  );

  const [modal, setModal] = useState<ModalState>(null);
  const [revealed, setRevealed] = useState<RevealedSecret | null>(null);
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [modalError, setModalError] = useState("");
  const [banner, setBanner] = useState<{ kind: "info" | "error"; text: string } | null>(null);

  // Form states for Create / Reset Password drawers
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<MemberRole>("admin");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  // Per-row inline role change confirmation & action menu
  const [pendingRoles, setPendingRoles] = useState<Record<string, MemberRole>>({});
  const [roleBusyId, setRoleBusyId] = useState<string | null>(null);
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);
  const secretInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!openMenuId) return;
    function onDocClick(event: MouseEvent) {
      const target = event.target as HTMLElement | null;
      if (!target?.closest("[data-team-menu]")) {
        setOpenMenuId(null);
      }
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpenMenuId(null);
    }
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [openMenuId]);

  function openCreate() {
    setEmail("");
    setRole("admin");
    setPassword("");
    setShowPassword(false);
    setModalError("");
    setRevealed(null);
    setCopied(false);
    setModal({ kind: "create" });
  }

  function openPasswordReset(member: TeamUser) {
    setOpenMenuId(null);
    setPassword("");
    setShowPassword(false);
    setModalError("");
    setRevealed(null);
    setCopied(false);
    setModal({ kind: "password", member });
  }

  function openDelete(member: TeamUser) {
    setOpenMenuId(null);
    setModalError("");
    setRevealed(null);
    setModal({ kind: "delete", member });
  }

  function closeModal() {
    setModal(null);
    setRevealed(null);
    setModalError("");
    setCopied(false);
    setPassword("");
  }

  function fillRandomPassword() {
    setPassword(generateRandomPassword(12));
    setShowPassword(true);
    setModalError("");
  }

  async function copySecret() {
    if (!revealed) return;
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(revealed.password);
        setCopied(true);
        window.setTimeout(() => setCopied(false), 2400);
        return;
      }
    } catch {
      /* fallback to selection copy below */
    }
    const input = secretInputRef.current;
    if (input) {
      input.focus();
      input.select();
      try {
        document.execCommand("copy");
        setCopied(true);
        window.setTimeout(() => setCopied(false), 2400);
      } catch {
        /* keep selected so user can press Ctrl+C */
      }
    }
  }

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cleanEmail = email.trim();
    if (password.length < 8) {
      setModalError("Kata sandi minimal 8 karakter.");
      return;
    }
    if (new TextEncoder().encode(password).length > 72) {
      setModalError("Kata sandi maksimal 72 byte.");
      return;
    }
    setBusy(true);
    setModalError("");
    try {
      const created = await api<TeamUser>("/users", {
        method: "POST",
        body: JSON.stringify({ email: cleanEmail, role, password }),
      });
      setRevealed({
        title: "Anggota ditambahkan",
        email: created.email,
        password,
        note: "Salin dan berikan kata sandi sementara ini kepada anggota secara langsung. Kata sandi tidak ditampilkan lagi setelah jendela ini ditutup.",
      });
      setData((prev) => (prev ? [...prev, created] : [created]));
      setBanner({ kind: "info", text: `${created.email} ditambahkan sebagai ${ROLE_META[created.role].label}.` });
      refresh();
    } catch (err) {
      setModalError(formatTeamError(err, "Anggota belum dapat ditambahkan."));
    } finally {
      setBusy(false);
    }
  }

  async function handleResetPassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!modal || modal.kind !== "password") return;
    if (password.length < 8) {
      setModalError("Kata sandi minimal 8 karakter.");
      return;
    }
    if (new TextEncoder().encode(password).length > 72) {
      setModalError("Kata sandi maksimal 72 byte.");
      return;
    }
    setBusy(true);
    setModalError("");
    try {
      await api<void>(`/users/${modal.member.id}/password`, {
        method: "POST",
        body: JSON.stringify({ password }),
      });
      setRevealed({
        title: "Kata sandi diperbarui",
        email: modal.member.email,
        password,
        note: "Berikan kata sandi baru ini kepada anggota secara langsung. Kata sandi lama tidak lagi berlaku.",
      });
      setBanner({ kind: "info", text: `Kata sandi ${modal.member.email} berhasil diatur ulang.` });
    } catch (err) {
      setModalError(formatTeamError(err, "Kata sandi belum dapat diperbarui."));
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete() {
    if (!modal || modal.kind !== "delete") return;
    const deletedId = modal.member.id;
    const deletedEmail = modal.member.email;
    setBusy(true);
    setModalError("");
    try {
      await api<void>(`/users/${deletedId}`, { method: "DELETE" });
      setData((prev) => (prev ? prev.filter((item) => item.id !== deletedId) : prev));
      setBanner({ kind: "info", text: `${deletedEmail} dihapus dari tim.` });
      closeModal();
      refresh();
    } catch (err) {
      setModalError(formatTeamError(err, "Anggota belum dapat dihapus."));
    } finally {
      setBusy(false);
    }
  }

  async function confirmRoleChange(member: TeamUser) {
    const nextRole = pendingRoles[member.id];
    if (!nextRole || nextRole === member.role) return;
    setRoleBusyId(member.id);
    setBanner(null);
    try {
      const updated = await api<TeamUser>(`/users/${member.id}`, {
        method: "PATCH",
        body: JSON.stringify({ role: nextRole }),
      });
      setData((prev) => (prev ? prev.map((item) => (item.id === updated.id ? updated : item)) : prev));
      setPendingRoles((prev) => {
        const next = { ...prev };
        delete next[member.id];
        return next;
      });
      setBanner({
        kind: "info",
        text: `Peran ${updated.email} diubah menjadi ${ROLE_META[updated.role].label}.`,
      });
      refresh();
    } catch (err) {
      setBanner({ kind: "error", text: formatTeamError(err, "Peran belum dapat diubah.") });
    } finally {
      setRoleBusyId(null);
    }
  }

  function cancelRoleChange(memberId: string) {
    setPendingRoles((prev) => {
      const next = { ...prev };
      delete next[memberId];
      return next;
    });
  }

  function disabledReason(member: TeamUser): string {
    if (me && member.id === me.id) {
      return "Anda tidak dapat mengubah peran, mengatur ulang sandi, atau menghapus akun sendiri di sini.";
    }
    if (member.role === "owner") {
      return "Akun pemilik tidak dapat diubah atau dihapus.";
    }
    return "Hanya pemilik yang bisa mengubah tim.";
  }

  if (!ready) {
    return (
      <AppShell>
        <div className="note-box" role="status">
          Memuat halaman tim...
        </div>
      </AppShell>
    );
  }

  if (isViewer) {
    return (
      <AppShell>
        <div className="subpage-head">
          <div>
            <h1 className="page-title">Tim</h1>
            <p className="page-subtitle">Atur siapa yang boleh melihat dan mengelola data usaha Anda.</p>
          </div>
        </div>
        <section className="surface-card team-denied" aria-label="Akses terbatas">
          <div className="team-denied-icon" aria-hidden="true">
            <ShieldAlert size={22} />
          </div>
          <h2>Halaman ini hanya untuk pemilik dan admin</h2>
          <p className="muted">
            Akun Anda memiliki peran Hanya lihat. Hubungi pemilik usaha jika Anda membutuhkan perubahan akses.
          </p>
          <Link href="/dashboard/" className="btn-pill-primary">
            Kembali ke dasbor
          </Link>
        </section>
      </AppShell>
    );
  }

  const rows = data ?? [];

  function renderRoleBadge(r: Role) {
    const cls = r === "owner" ? "team-role-badge is-owner" : r === "admin" ? "team-role-badge is-admin" : "team-role-badge is-viewer";
    return <span className={cls}>{ROLE_META[r].label}</span>;
  }

  function renderRoleEditor(member: TeamUser) {
    const locked = !isOwner || member.role === "owner" || member.id === me?.id;
    if (locked) {
      return renderRoleBadge(member.role);
    }
    const selected = pendingRoles[member.id] ?? (member.role as MemberRole);
    const dirty = selected !== member.role;
    const saving = roleBusyId === member.id;
    return (
      <div className="team-role-editor">
        <select
          className="field-input team-role-select"
          aria-label={`Ubah peran ${member.email}`}
          value={selected}
          disabled={saving}
          onChange={(e) => {
            const next = e.target.value as MemberRole;
            if (next === member.role) {
              cancelRoleChange(member.id);
            } else {
              setPendingRoles((prev) => ({ ...prev, [member.id]: next }));
            }
          }}
        >
          <option value="admin">Admin</option>
          <option value="viewer">Hanya lihat</option>
        </select>
        {dirty && (
          <div className="team-role-confirm" role="group" aria-label={`Konfirmasi ubah peran ${member.email}`}>
            <button
              type="button"
              className="btn-pill-primary is-sm"
              disabled={saving}
              onClick={() => confirmRoleChange(member)}
            >
              {saving ? "Menyimpan..." : "Simpan"}
            </button>
            <button
              type="button"
              className="btn-ghost is-sm"
              disabled={saving}
              onClick={() => cancelRoleChange(member.id)}
            >
              Batal
            </button>
          </div>
        )}
      </div>
    );
  }

  function renderRowActions(member: TeamUser) {
    const isSelf = Boolean(me && member.id === me.id);
    const isProtected = member.role === "owner" || isSelf;

    if (!isOwner) {
      return null;
    }

    if (isProtected) {
      const reason = disabledReason(member);
      return (
        <div className="team-actions-locked">
          <button
            type="button"
            className="btn-ghost is-sm"
            disabled
            title={reason}
            aria-label={`Aksi tidak tersedia untuk ${member.email}`}
          >
            <MoreHorizontal size={15} />
            <span>Terkunci</span>
          </button>
        </div>
      );
    }

    const menuOpen = openMenuId === member.id;
    return (
      <div className="team-menu-wrap" data-team-menu="">
        <button
          type="button"
          className="btn-ghost is-sm"
          aria-haspopup="menu"
          aria-expanded={menuOpen}
          aria-label={`Aksi untuk ${member.email}`}
          onClick={() => setOpenMenuId((cur) => (cur === member.id ? null : member.id))}
        >
          <MoreHorizontal size={15} />
          <span>Aksi</span>
        </button>
        {menuOpen && (
          <div className="team-menu-popover" role="menu">
            <button
              type="button"
              className="team-menu-item"
              role="menuitem"
              onClick={() => openPasswordReset(member)}
            >
              <KeyRound size={14} />
              <span>Atur ulang kata sandi</span>
            </button>
            <button
              type="button"
              className="team-menu-item is-danger"
              role="menuitem"
              onClick={() => openDelete(member)}
            >
              <Trash2 size={14} />
              <span>Hapus anggota</span>
            </button>
          </div>
        )}
      </div>
    );
  }

  return (
    <AppShell>
      <div className="subpage-head">
        <div>
          <h1 className="page-title">Tim</h1>
          <p className="page-subtitle">Atur siapa yang boleh melihat dan mengelola data usaha Anda.</p>
        </div>
        {isOwner && (
          <button type="button" className="btn-pill-primary" onClick={openCreate}>
            <Plus size={15} />
            <span>Tambah anggota</span>
          </button>
        )}
      </div>

      {!isOwner && (
        <div className="note-box is-info" role="note">
          Hanya pemilik yang bisa mengubah tim.
        </div>
      )}

      {banner && (
        <div className={`note-box ${banner.kind === "error" ? "is-error" : "is-info"}`} role={banner.kind === "error" ? "alert" : "status"}>
          {banner.text}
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

      <section className="team-roles-guide" aria-label="Penjelasan peran">
        {(["owner", "admin", "viewer"] as const).map((key) => (
          <div key={key} className="surface-card team-role-card">
            <div className="team-role-card-head">{renderRoleBadge(key)}</div>
            <p className="team-role-card-desc">
              <strong>{ROLE_META[key].label}:</strong> {ROLE_META[key].desc}
            </p>
          </div>
        ))}
      </section>

      {!data && !error && (
        <div className="note-box" role="status">
          Memuat daftar anggota tim...
        </div>
      )}

      {data && (
        <>
          <section className="data-table-wrap team-desktop-table" aria-label="Daftar anggota tim">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Email</th>
                  <th scope="col">Peran</th>
                  <th scope="col">Dibuat</th>
                  {isOwner && (
                    <th scope="col" className="is-actions">
                      Aksi
                    </th>
                  )}
                </tr>
              </thead>
              <tbody>
                {rows.map((member) => {
                  const isSelf = Boolean(me && member.id === me.id);
                  return (
                    <tr key={member.id}>
                      <td>
                        <div className="team-email-cell">
                          <span className="team-email-text">{member.email}</span>
                          {isSelf && <span className="chip">Anda</span>}
                          {member.role === "owner" && <span className="chip is-accent">Pemilik</span>}
                        </div>
                      </td>
                      <td>{renderRoleEditor(member)}</td>
                      <td className="muted">{stamp(member.created_at)}</td>
                      {isOwner && <td className="is-actions">{renderRowActions(member)}</td>}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>

          <section className="team-mobile-cards" aria-label="Daftar anggota tim (seluler)">
            {rows.map((member) => {
              const isSelf = Boolean(me && member.id === me.id);
              const isProtected = member.role === "owner" || isSelf;
              const reason = disabledReason(member);
              return (
                <article key={member.id} className="surface-card team-member-card">
                  <div className="team-member-card-top">
                    <div className="team-email-cell">
                      <strong className="team-email-text">{member.email}</strong>
                      {isSelf && <span className="chip">Anda</span>}
                      {member.role === "owner" && <span className="chip is-accent">Pemilik</span>}
                    </div>
                    <span className="muted team-member-date">Dibuat {stamp(member.created_at)}</span>
                  </div>

                  <div className="team-member-card-row">
                    <span className="team-member-label">Peran</span>
                    {renderRoleEditor(member)}
                  </div>

                  {isOwner && (
                    <div className="team-member-card-actions">
                      {isProtected ? (
                        <button
                          type="button"
                          className="btn-ghost is-sm"
                          disabled
                          title={reason}
                        >
                          Tidak dapat diubah
                        </button>
                      ) : (
                        <>
                          <button
                            type="button"
                            className="btn-ghost is-sm"
                            onClick={() => openPasswordReset(member)}
                          >
                            <KeyRound size={14} />
                            <span>Atur ulang sandi</span>
                          </button>
                          <button
                            type="button"
                            className="btn-ghost is-sm is-danger-text"
                            onClick={() => openDelete(member)}
                          >
                            <Trash2 size={14} />
                            <span>Hapus</span>
                          </button>
                        </>
                      )}
                    </div>
                  )}
                </article>
              );
            })}
          </section>
        </>
      )}

      {modal && (
        <AdminEditor
          title={
            revealed
              ? revealed.title
              : modal.kind === "create"
                ? "Tambah anggota"
                : modal.kind === "password"
                  ? "Atur ulang kata sandi"
                  : "Hapus anggota"
          }
          onClose={closeModal}
        >
          {revealed ? (
            <div className="team-secret-box">
              <div className="note-box is-safe" role="status">
                {revealed.note}
              </div>
              <div className="field-group">
                <span className="field-label">Akun</span>
                <div className="team-secret-email">{revealed.email}</div>
              </div>
              <label className="field-group">
                <span>Kata sandi sementara (tampil sekali)</span>
                <div className="team-secret-row">
                  <input
                    ref={secretInputRef}
                    className="field-input team-secret-input"
                    type="text"
                    readOnly
                    value={revealed.password}
                    onFocus={(e) => e.currentTarget.select()}
                  />
                  <button type="button" className="btn-ghost" onClick={copySecret}>
                    {copied ? <Check size={15} /> : <Copy size={15} />}
                    <span>{copied ? "Tersalin" : "Salin"}</span>
                  </button>
                </div>
              </label>
              <div className="team-drawer-footer">
                <button type="button" className="btn-pill-primary" onClick={closeModal}>
                  Selesai
                </button>
              </div>
            </div>
          ) : modal.kind === "create" ? (
            <form onSubmit={handleCreate} aria-busy={busy}>
              <label className="field-group">
                <span>Email anggota</span>
                <input
                  className="field-input"
                  name="email"
                  type="email"
                  required
                  autoComplete="off"
                  placeholder="rina@usahaku.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </label>

              <fieldset className="team-radio-fieldset">
                <legend className="field-label">Peran</legend>
                {(["admin", "viewer"] as const).map((opt) => (
                  <label key={opt} className={`team-radio-option${role === opt ? " is-selected" : ""}`}>
                    <input
                      type="radio"
                      name="role"
                      value={opt}
                      checked={role === opt}
                      onChange={() => setRole(opt)}
                    />
                    <div>
                      <div className="team-radio-title">{ROLE_META[opt].label}</div>
                      <div className="team-radio-desc">{ROLE_META[opt].desc}</div>
                    </div>
                  </label>
                ))}
              </fieldset>

              <div className="field-group">
                <div className="team-password-head">
                  <label htmlFor="team-create-password">Kata sandi sementara</label>
                  <button type="button" className="btn-ghost is-sm" onClick={fillRandomPassword}>
                    <Dices size={14} />
                    <span>Buat sandi acak</span>
                  </button>
                </div>
                <span className="login-password">
                  <input
                    id="team-create-password"
                    className="field-input"
                    name="password"
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    required
                    minLength={8}
                    maxLength={72}
                    placeholder="Minimal 8 karakter"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                  <button
                    type="button"
                    className="login-password-toggle"
                    aria-label={showPassword ? "Sembunyikan kata sandi" : "Tampilkan kata sandi"}
                    aria-pressed={showPassword}
                    onClick={() => setShowPassword((v) => !v)}
                  >
                    {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
                  </button>
                </span>
                <p className="team-helper">
                  Berikan kata sandi ini kepada anggota secara langsung. Mereka belum bisa mengubahnya sendiri.
                </p>
              </div>

              {modalError && (
                <div className="note-box is-error" role="alert" style={{ marginBottom: 14 }}>
                  {modalError}
                </div>
              )}

              <div className="team-drawer-footer">
                <button type="button" className="btn-ghost" onClick={closeModal} disabled={busy}>
                  Batal
                </button>
                <button type="submit" className="btn-pill-primary" disabled={busy}>
                  <UserPlus size={15} />
                  <span>{busy ? "Menyimpan..." : "Tambah anggota"}</span>
                </button>
              </div>
            </form>
          ) : modal.kind === "password" ? (
            <form onSubmit={handleResetPassword} aria-busy={busy}>
              <div className="field-group">
                <span className="field-label">Anggota</span>
                <div className="team-secret-email">{modal.member.email}</div>
              </div>

              <div className="field-group">
                <div className="team-password-head">
                  <label htmlFor="team-reset-password">Kata sandi sementara baru</label>
                  <button type="button" className="btn-ghost is-sm" onClick={fillRandomPassword}>
                    <Dices size={14} />
                    <span>Buat sandi acak</span>
                  </button>
                </div>
                <span className="login-password">
                  <input
                    id="team-reset-password"
                    className="field-input"
                    name="password"
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    required
                    minLength={8}
                    maxLength={72}
                    placeholder="Minimal 8 karakter"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                  <button
                    type="button"
                    className="login-password-toggle"
                    aria-label={showPassword ? "Sembunyikan kata sandi" : "Tampilkan kata sandi"}
                    aria-pressed={showPassword}
                    onClick={() => setShowPassword((v) => !v)}
                  >
                    {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
                  </button>
                </span>
                <p className="team-helper">
                  Berikan kata sandi ini kepada anggota secara langsung. Mereka belum bisa mengubahnya sendiri.
                </p>
              </div>

              {modalError && (
                <div className="note-box is-error" role="alert" style={{ marginBottom: 14 }}>
                  {modalError}
                </div>
              )}

              <div className="team-drawer-footer">
                <button type="button" className="btn-ghost" onClick={closeModal} disabled={busy}>
                  Batal
                </button>
                <button type="submit" className="btn-pill-primary" disabled={busy}>
                  <KeyRound size={15} />
                  <span>{busy ? "Menyimpan..." : "Simpan kata sandi"}</span>
                </button>
              </div>
            </form>
          ) : (
            <div className="team-delete-confirm">
              <p>
                Hapus <strong>{modal.member.email}</strong> ({ROLE_META[modal.member.role].label}) dari tim?
              </p>
              <p className="muted">
                Anggota ini akan langsung kehilangan akses masuk ke KRIO. Riwayat peringatan tetap tersimpan.
              </p>
              {modalError && (
                <div className="note-box is-error" role="alert">
                  {modalError}
                </div>
              )}
              <div className="team-drawer-footer">
                <button type="button" className="btn-ghost" onClick={closeModal} disabled={busy}>
                  Batal
                </button>
                <button type="button" className="btn-danger" onClick={handleDelete} disabled={busy}>
                  <Trash2 size={15} />
                  <span>{busy ? "Menghapus..." : "Hapus anggota"}</span>
                </button>
              </div>
            </div>
          )}
        </AdminEditor>
      )}
    </AppShell>
  );
}
