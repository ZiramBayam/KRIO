"use client";

import { ArrowRight, Eye, EyeOff } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { BrandMark } from "@/components/BrandMark";
import { BookSpread } from "@/components/FlipCard";
import { ThemeToggle } from "@/components/ThemeToggle";
import { register, signIn, takeLoginReturnPath, takeSessionExpiredFlag } from "@/lib/api";

const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "true";

type RegisterIntent = "owner" | "member";

interface SwitchProps {
  onSwitchSide: () => void;
}

function LoginFormPanel({ onSwitchSide }: SwitchProps) {
  const [error, setError] = useState<string | null>(null);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  useEffect(() => {
    if (takeSessionExpiredFlag()) {
      setSessionExpired(true);
    }
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await signIn(String(form.get("email")), String(form.get("password")));
      window.location.assign(takeLoginReturnPath());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal masuk.");
      setBusy(false);
    }
  }

  return (
    <section className="login-main book-half-panel" aria-labelledby="login-heading">
      <header className="login-header">
        <div className="brand">
          <BrandMark size={30} />
          <span className="brand-name">KRIO</span>
        </div>
        <ThemeToggle />
      </header>

      <div className="login-body">
        <p className="login-eyebrow">Pemantauan rantai dingin</p>
        <h1 id="login-heading">Masuk ke KRIO</h1>
        <p className="login-intro">
          Pantau suhu boks ikan dan dapatkan peringatan sebelum produk rusak.
        </p>

        {sessionExpired && (
          <div className="note-box is-info" role="status" style={{ marginTop: 18 }}>
            Sesi Anda berakhir. Silakan masuk lagi.
          </div>
        )}

        <form className="login-form" onSubmit={submit} aria-busy={busy}>
          <label className="field-group" style={{ marginBottom: 0 }}>
            <span>Email</span>
            <input
              className="field-input"
              name="email"
              type="email"
              autoComplete="username"
              required
              placeholder="nama@perusahaan.com"
              defaultValue={DEMO_MODE ? "admin@demo.com" : undefined}
            />
          </label>
          <label className="field-group" style={{ marginBottom: 0 }}>
            <span>Kata sandi</span>
            <span className="login-password">
              <input
                className="field-input"
                id="login-password"
                name="password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                required
              />
              <button
                className="login-password-toggle"
                type="button"
                aria-label={showPassword ? "Sembunyikan kata sandi" : "Tampilkan kata sandi"}
                aria-controls="login-password"
                aria-pressed={showPassword}
                onClick={() => setShowPassword(!showPassword)}
              >
                {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </span>
          </label>
          {error && (
            <div className="note-box is-error" role="alert">
              {error}
            </div>
          )}
          <button
            className="btn-pill-primary"
            style={{ height: 46, marginTop: 4 }}
            type="submit"
            disabled={busy}
          >
            {busy ? "Memproses..." : "Masuk"}
          </button>
        </form>

        <p className="auth-inline-note">
          Berlaku untuk akun <strong>Pemilik</strong>, <strong>Admin</strong>, dan{" "}
          <strong>Hanya lihat</strong>. Hak akses langsung menyesuaikan akun yang didaftarkan usaha Anda.
        </p>

        <div className="auth-mobile-switch">
          <span>Belum punya akun usaha?</span>
          <button type="button" className="auth-mobile-switch-btn" onClick={onSwitchSide}>
            Daftar sekarang
          </button>
        </div>
      </div>

      <footer className="login-footer">Dari gudang sampai tujuan, suhu tetap terpantau.</footer>
    </section>
  );
}

function LoginHeroPanel({ onSwitchSide }: SwitchProps) {
  return (
    <aside className="login-hero book-hero-panel" aria-label="Rantai dingin ikan segar">
      <div className="login-hero-copy">
        <p className="login-eyebrow">Untuk usaha distribusi ikan</p>
        <h2>
          Ikan segar.
          <br />
          Perjalanan terjaga.
        </h2>
        <p>Pantau suhu sepanjang pengiriman, agar Anda tahu kapan perlu bertindak.</p>
        <div className="login-switch-action">
          <span className="login-switch-text">Belum punya akun?</span>
          <button type="button" className="login-switch-btn" onClick={onSwitchSide}>
            <span>Daftar</span>
            <ArrowRight size={14} aria-hidden="true" />
          </button>
        </div>
      </div>
    </aside>
  );
}

function RegisterHeroPanel({ onSwitchSide }: SwitchProps) {
  return (
    <aside className="login-hero login-hero-register book-hero-panel" aria-label="Pendaftaran KRIO">
      <div className="login-hero-copy">
        <p className="login-eyebrow">Untuk usaha distribusi ikan</p>
        <h2>Gabung dan mulai pantau suhu pengiriman Anda.</h2>
        <p>
          Pantau kualitas dan suhu boks ikan segar secara langsung dari gudang hingga ke tangan pelanggan, dengan pembagian peran tim yang aman.
        </p>
        <div className="login-switch-action">
          <span className="login-switch-text">Sudah punya akun?</span>
          <button type="button" className="login-switch-btn" onClick={onSwitchSide}>
            <span>Masuk</span>
            <ArrowRight size={14} aria-hidden="true" />
          </button>
        </div>
      </div>
    </aside>
  );
}

function RegisterFormPanel({ onSwitchSide }: SwitchProps) {
  const [intent, setIntent] = useState<RegisterIntent>("owner");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  async function handleRegister(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const email = String(form.get("email") ?? "").trim();
    const company = String(form.get("company") ?? "").trim();
    const password = String(form.get("password") ?? "");
    const passwordConfirm = String(form.get("password_confirm") ?? "");

    setError(null);
    setSuccess(null);

    if (password !== passwordConfirm) {
      setError("Konfirmasi kata sandi tidak cocok.");
      return;
    }

    setBusy(true);
    try {
      await register(company, email, password);
      setSuccess("Akun Pemilik dibuat. Membuka dasbor...");
      window.location.assign("/dashboard/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mendaftar.");
      setBusy(false);
    }
  }

  return (
    <section className="login-main book-half-panel" aria-labelledby="register-heading">
      <header className="login-header">
        <div className="brand">
          <BrandMark size={30} />
          <span className="brand-name">KRIO</span>
        </div>
        <ThemeToggle />
      </header>

      <div className="login-body is-register">
        <p className="login-eyebrow">Pendaftaran akun baru</p>
        <h1 id="register-heading">Daftar ke KRIO</h1>

        <div className="auth-intent-tabs" role="tablist" aria-label="Jenis pendaftaran akun">
          <button
            type="button"
            role="tab"
            aria-selected={intent === "owner"}
            className={`auth-intent-tab${intent === "owner" ? " is-active" : ""}`}
            onClick={() => {
              setIntent("owner");
              setError(null);
            }}
          >
            Daftar usaha baru
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={intent === "member"}
            className={`auth-intent-tab${intent === "member" ? " is-active" : ""}`}
            onClick={() => {
              setIntent("member");
              setError(null);
            }}
          >
            Gabung sebagai tim
          </button>
        </div>

        {intent === "owner" ? (
          <>
            <p className="auth-tab-lead">
              Pendaftaran ini membuat akun <strong>Pemilik</strong> dengan akses penuh. Anda bisa menambah akun Admin atau Hanya lihat kapan saja di menu <strong>Tim</strong>.
            </p>

            <form className="login-form is-compact" onSubmit={handleRegister} aria-busy={busy}>
              <label className="field-group" style={{ marginBottom: 0 }}>
                <span>Email</span>
                <input
                  className="field-input"
                  name="email"
                  type="email"
                  autoComplete="email"
                  required
                  placeholder="budi@perusahaan.com"
                />
              </label>
              <label className="field-group" style={{ marginBottom: 0 }}>
                <span>Nama perusahaan / usaha</span>
                <input
                  className="field-input"
                  name="company"
                  type="text"
                  autoComplete="organization"
                  required
                  placeholder="PT Samudra Jaya"
                />
              </label>
              <div className="auth-password-grid">
                <label className="field-group" style={{ marginBottom: 0 }}>
                  <span>Kata sandi</span>
                  <span className="login-password">
                    <input
                      className="field-input"
                      id="register-password"
                      name="password"
                      type={showPassword ? "text" : "password"}
                      autoComplete="new-password"
                      required
                      minLength={8}
                      placeholder="Min. 8 karakter"
                    />
                    <button
                      className="login-password-toggle"
                      type="button"
                      aria-label={showPassword ? "Sembunyikan kata sandi" : "Tampilkan kata sandi"}
                      aria-controls="register-password"
                      aria-pressed={showPassword}
                      onClick={() => setShowPassword(!showPassword)}
                    >
                      {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
                    </button>
                  </span>
                </label>
                <label className="field-group" style={{ marginBottom: 0 }}>
                  <span>Konfirmasi sandi</span>
                  <input
                    className="field-input"
                    id="register-password-confirm"
                    name="password_confirm"
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    required
                    minLength={8}
                    placeholder="Ulangi kata sandi"
                  />
                </label>
              </div>
              {error && (
                <div className="note-box is-error" role="alert">
                  {error}
                </div>
              )}
              {success && (
                <div className="note-box is-info" role="status">
                  {success}
                </div>
              )}
              <button
                className="btn-pill-primary"
                style={{ height: 46, marginTop: 4 }}
                type="submit"
                disabled={busy}
              >
                {busy ? "Memproses..." : "Daftar sebagai Pemilik"}
              </button>
            </form>
          </>
        ) : (
          <div className="auth-member-flow">
            <p className="auth-tab-lead">
              Agar data armada tetap terjaga, akun anggota tim tidak dibuat sendiri. Pemilik usaha yang menambahkan email Anda melalui menu <strong>Tim</strong>.
            </p>

            <dl className="auth-role-dl">
              <div className="auth-role-dl-row">
                <dt>Admin</dt>
                <dd>Mengelola perangkat, produk, pengiriman, dan menindaklanjuti peringatan.</dd>
              </div>
              <div className="auth-role-dl-row">
                <dt>Hanya lihat</dt>
                <dd>Memantau dasbor, grafik suhu, dan riwayat tanpa mengubah data.</dd>
              </div>
            </dl>

            <ol className="auth-steps-clean">
              <li>Minta Pemilik usaha mendaftarkan email Anda di menu <strong>Tim</strong>.</li>
              <li>Terima kata sandi sementara yang dibuatkan oleh Pemilik usaha.</li>
              <li>Masuk memakai akun tersebut agar hak akses Anda langsung aktif.</li>
            </ol>

            <button
              type="button"
              className="btn-pill-primary"
              style={{ height: 46, width: "100%" }}
              onClick={onSwitchSide}
            >
              <span>Masuk dengan akun tim</span>
              <ArrowRight size={15} aria-hidden="true" />
            </button>
          </div>
        )}

        <div className="auth-mobile-switch">
          <span>Sudah punya akun?</span>
          <button type="button" className="auth-mobile-switch-btn" onClick={onSwitchSide}>
            Masuk ke akun
          </button>
        </div>
      </div>

      <footer className="login-footer">Dari gudang sampai tujuan, suhu tetap terpantau.</footer>
    </section>
  );
}

export default function LoginPage() {
  const [side, setSide] = useState<"register" | "login">("login");

  return (
    <main className="login-flip-wrapper">
      <BookSpread
        flipped={side === "register"}
        leftUnder={<LoginFormPanel onSwitchSide={() => setSide("register")} />}
        rightUnder={<RegisterFormPanel onSwitchSide={() => setSide("login")} />}
        leafFront={<LoginHeroPanel onSwitchSide={() => setSide("register")} />}
        leafBack={<RegisterHeroPanel onSwitchSide={() => setSide("login")} />}
      />
    </main>
  );
}
