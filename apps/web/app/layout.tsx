import "@fontsource/hanken-grotesk/400.css";
import "@fontsource/hanken-grotesk/500.css";
import "@fontsource/hanken-grotesk/600.css";
import "@fontsource/hanken-grotesk/700.css";
import "@fontsource/hanken-grotesk/800.css";
import "@fontsource/jetbrains-mono/500.css";
import "@fontsource/jetbrains-mono/600.css";
import "@fontsource/jetbrains-mono/700.css";
import type { Metadata, Viewport } from "next";
import { PersistentShell } from "@/components/AppShell";
import "./globals.css";

export const metadata: Metadata = {
  title: "KRIO | Pantauan Rantai Dingin Armada",
  description: "Pemantauan suhu, prediksi risiko, sisa umur simpan, dan kualitas kesegaran ikan untuk rantai dingin perikanan.",
  icons: {
    icon: "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='15' fill='%23080a0f'/%3E%3Cpath d='M32 11.5 50.5 22v20L32 52.5 13.5 42V22z' fill='none' stroke='%2368e4d4' stroke-width='3'/%3E%3Cpath d='M24 20v24m0-12 17-11m-17 11 17 11' fill='none' stroke='white' stroke-width='4.5' stroke-linecap='round'/%3E%3C/svg%3E",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#080A0F",
};

// The public landing page defaults to Glacier, while app routes default to Obsidian.
const THEME_INIT = `(() => {
  let theme = location.pathname === "/" ? "light" : "dark";
  try {
    const saved = localStorage.getItem("krio.theme");
    if (saved === "light" || saved === "dark") theme = saved;
  } catch {}
  document.documentElement.dataset.theme = theme;
})();`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="id" data-theme="dark" suppressHydrationWarning>
      <body suppressHydrationWarning>
        <script id="krio-theme-init" suppressHydrationWarning dangerouslySetInnerHTML={{ __html: THEME_INIT }} />
        <PersistentShell>{children}</PersistentShell>
      </body>
    </html>
  );
}
