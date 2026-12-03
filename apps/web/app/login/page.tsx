"use client";

import { Eye, EyeOff } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { BrandMark } from "@/components/BrandMark";
import { FlipCard } from "@/components/FlipCard";
import { ThemeToggle } from "@/components/ThemeToggle";
import { register, signIn, takeLoginReturnPath, takeSessionExpiredFlag } from "@/lib/api";

const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "true";

interface SideProps {
  onSwitchSide: () => void;
}

export function RegisterSide({ onSwitchSide }: SideProps) {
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
      setSuccess("Akun dibuat. Membuka dasbor...");
      window.location.assign("/dashboard/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mendaftar.");
      setBusy(false);
    }
  }

  return (
    <div className="login-page auth-face-register">
      <aside className="login-hero login-hero-register" aria-label="Rantai dingin ikan segar">
        <div className="login-hero-copy">
          <p className="login-eyebrow">Untuk usaha distribusi ikan</p>
          <h2>Gabung dan mulai pantau suhu pengiriman Anda.</h2>
          <p>Pantau kualitas dan suhu boks ikan segar secara langsung dari gudang hingga ke tangan pelanggan.</p>
          <div className="login-switch-action">
            <span className="login-switch-text">Sudah punya akun?</span>
            <button type="button" className="login-switch-btn" onClick={onSwitchSide}>
              Masuk
            </button>
          </div>
        </div>
      </aside>

      <section className="login-main" aria-labelledby="register-heading">
        <header className="login-header">
          <div className="brand">
            <BrandMark size={30} />
            <span className="brand-name">krio</span>
          </div>
          <ThemeToggle />
        </header>

        <div className="login-body">
          <p className="login-eyebrow">Pendaftaran akun baru</p>
          <h1 id="register-heading">Daftar ke KRIO</h1>
          <p className="login-intro">
            Buat akun perusahaan baru. Anda menjadi pemilik akun dan bisa menambahkan perangkat sendiri.
          </p>
          <form className="login-form" onSubmit={handleRegister} aria-busy={busy}>
            <label className="field-group" style={{ marginBottom: 0 }}>
              <span>Email</span>
              <input className="field-input" name="email" type="email" autoComplete="email" required placeholder="budi@perusahaan.com" />
            </label>
            <label className="field-group" style={{ marginBottom: 0 }}>
              <span>Nama perusahaan</span>
              <input className="field-input" name="company" type="text" autoComplete="organization" required placeholder="PT Samudra Jaya" />
            </label>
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
                />
                <button
                  className="login-password-toggle"
                  type="button"
                  aria-label={showPassword ? "Sembunyikan kata sandi" : "Tampilkan kata sandi"}
                  aria-controls="register-password"
                  aria-pressed={showPassword}
                  onClick={() => setShowPassword(!showPassword)}
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </span>
            </label>
            <label className="field-group" style={{ marginBottom: 0 }}>
              <span>Konfirmasi kata sandi</span>
              <input
                className="field-input"
                id="register-password-confirm"
                name="password_confirm"
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                required
                minLength={8}
              />
            </label>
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
            <button className="btn-pill-primary" style={{ height: 46, marginTop: 4 }} type="submit" disabled={busy}>
              {busy ? "Memproses..." : "Daftar"}
            </button>
          </form>
        </div>

        <footer className="login-footer">Dari gudang sampai tujuan, suhu tetap terpantau.</footer>
      </section>
    </div>
  );
}

export function LoginSide({ onSwitchSide }: SideProps) {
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
    <div className="login-page auth-face-login">
      <section className="login-main" aria-labelledby="login-heading">
        <header className="login-header">
          <div className="brand">
            <BrandMark size={30} />
            <span className="brand-name">krio</span>
          </div>
          <ThemeToggle />
        </header>

        <div className="login-body">
          <p className="login-eyebrow">Pemantauan rantai dingin</p>
          <h1 id="login-heading">Masuk ke KRIO</h1>
          <p className="login-intro">Pantau suhu boks ikan dan dapatkan peringatan sebelum produk rusak.</p>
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
            <button className="btn-pill-primary" style={{ height: 46, marginTop: 4 }} type="submit" disabled={busy}>
              {busy ? "Memproses..." : "Masuk"}
            </button>
          </form>
        </div>

        <footer className="login-footer">Dari gudang sampai tujuan, suhu tetap terpantau.</footer>
      </section>

      <aside className="login-hero" aria-label="Rantai dingin ikan segar">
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
              Daftar
            </button>
          </div>
        </div>
      </aside>
    </div>
  );
}

export default function LoginPage() {
  const [side, setSide] = useState<"register" | "login">("login");

  return (
    <main className="login-flip-wrapper">
      <FlipCard
        flipped={side === "register"}
        front={<LoginSide onSwitchSide={() => setSide("register")} />}
        back={<RegisterSide onSwitchSide={() => setSide("login")} />}
      />
    </main>
  );
}
