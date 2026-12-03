"use client";

import Link from "next/link";
import { BrandMark } from "@/components/BrandMark";
import { ThemeToggle } from "@/components/ThemeToggle";

export default function AppError({
  error,
  reset,
}: {
  error: unknown;
  reset: () => void;
}) {
  const technicalMessage =
    error instanceof Error
      ? error.message || error.name
      : typeof error === "string"
        ? error
        : "Kesalahan tidak diketahui.";

  return (
    <div className="status-page">
      <header className="status-page-header">
        <Link href="/dashboard/" className="brand" aria-label="Dasbor KRIO">
          <BrandMark size={30} />
          <span className="brand-name">krio</span>
        </Link>
        <ThemeToggle />
      </header>

      <main className="status-page-main">
        <section className="surface-card status-card" role="alert" aria-labelledby="error-title">
          <span className="status-code">Gangguan halaman</span>
          <h1 id="error-title" className="status-title">
            Terjadi kesalahan
          </h1>
          <p className="status-desc">
            Halaman ini mengalami kendala saat ditampilkan. Coba muat ulang bagian ini atau kembali ke dasbor.
          </p>
          <div className="status-actions">
            <button type="button" className="btn-pill-primary" onClick={() => reset()}>
              Coba lagi
            </button>
            <Link href="/dashboard/" className="btn-ghost">
              Kembali ke dasbor
            </Link>
          </div>
          <details className="status-details">
            <summary>Detail teknis</summary>
            <pre>{technicalMessage}</pre>
          </details>
        </section>
      </main>
    </div>
  );
}
