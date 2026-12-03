"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { BrandMark } from "@/components/BrandMark";
import { ThemeToggle } from "@/components/ThemeToggle";
import { session } from "@/lib/api";

export default function NotFound() {
  const [signedIn, setSignedIn] = useState(false);

  useEffect(() => {
    setSignedIn(Boolean(session()));
  }, []);

  return (
    <div className="status-page">
      <header className="status-page-header">
        <Link href={signedIn ? "/dashboard/" : "/login/"} className="brand" aria-label="Beranda KRIO">
          <BrandMark size={30} />
          <span className="brand-name">krio</span>
        </Link>
        <ThemeToggle />
      </header>

      <main className="status-page-main">
        <section className="surface-card status-card" aria-labelledby="not-found-title">
          <span className="status-code">404</span>
          <h1 id="not-found-title" className="status-title">
            Halaman tidak ditemukan
          </h1>
          <p className="status-desc">
            Alamat yang Anda buka tidak tersedia atau mungkin sudah dipindahkan.
          </p>
          <div className="status-actions">
            <Link href={signedIn ? "/dashboard/" : "/login/"} className="btn-pill-primary">
              {signedIn ? "Kembali ke dasbor" : "Masuk"}
            </Link>
          </div>
        </section>
      </main>
    </div>
  );
}
