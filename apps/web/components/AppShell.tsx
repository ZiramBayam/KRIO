"use client";

import gsap from "gsap";
import {
  Bell,
  Box,
  ChevronRight,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Package,
  Search,
  SlidersHorizontal,
  Sun,
  Truck,
  Users,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, session, signOut, type Alert, type Device, type Product, type Shipment, type User } from "@/lib/api";
import { deviceStatus, lifecycleLabel, temp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";
import { BrandMark } from "./BrandMark";

const DESKTOP_NAV = [
  { href: "/dashboard/", label: "Dasbor", match: (p: string) => p.startsWith("/dashboard") || p.startsWith("/devices") },
  { href: "/shipments/", label: "Pengiriman", match: (p: string) => p.startsWith("/shipments") },
  { href: "/perangkat/", label: "Perangkat", match: (p: string) => p.startsWith("/perangkat") },
  { href: "/produk/", label: "Produk", match: (p: string) => p.startsWith("/produk") },
  { href: "/alerts/", label: "Peringatan", match: (p: string) => p.startsWith("/alerts") },
  { href: "/simulasi/", label: "Simulasi", match: (p: string) => p.startsWith("/simulasi") },
];

const TIM_NAV_ITEM = {
  href: "/tim/",
  label: "Tim",
  match: (p: string) => p.startsWith("/tim"),
};

const APP_ROUTES = new Set([
  "/dashboard",
  "/devices",
  "/shipments",
  "/shipments/detail",
  "/perangkat",
  "/produk",
  "/alerts",
  "/simulasi",
  "/tim",
]);

const ROLE_LABEL: Record<User["role"], string> = {
  owner: "Pemilik usaha",
  admin: "Operator lapangan",
  viewer: "Akses pantau saja",
};

function initials(email: string) {
  const local = email.split("@")[0] ?? "KR";
  const parts = local.split(/[._-]+/).filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return local.slice(0, 2).toUpperCase();
}

function isStandaloneRoute(pathname: string) {
  const clean = pathname.replace(/\/+$/, "") || "/";
  return !APP_ROUTES.has(clean);
}

/**
 * Lightweight page-layout slot inside PersistentShell.
 * Keeps dashboard full-bleed while subpages get comfortable max-width & spacing.
 */
export function AppShell({
  children,
  variant = "subpage",
}: {
  children: ReactNode;
  variant?: "dashboard" | "subpage";
}) {
  return (
    <div className={`app-page-slot${variant === "subpage" ? " is-subpage" : " is-dashboard"}`}>
      {children}
    </div>
  );
}

/**
 * Persistent topbar + mobile floating dock mounted once in RootLayout.
 * Never unmounts between authenticated routes so the GSAP sliding navbar pill
 * genuinely glides smoothly from tab to tab.
 */
export function PersistentShell({ children }: { children: ReactNode }) {
  const path = usePathname() || "/";
  const standalone = isStandaloneRoute(path);
  const router = useRouter();

  const [user, setUser] = useState<User | null>(null);
  const [checkedAuth, setCheckedAuth] = useState(false);
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [profileOpen, setProfileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [query, setQuery] = useState("");

  const navRef = useRef<HTMLElement>(null);
  const sliderRef = useRef<HTMLSpanElement>(null);
  const tabRefs = useRef<(HTMLAnchorElement | null)[]>([]);
  const mainRef = useRef<HTMLElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const profileWrapRef = useRef<HTMLDivElement>(null);
  const sliderPositionedRef = useRef(false);
  const prevActiveIndexRef = useRef<number>(-1);
  const isTabSlidingRef = useRef(false);

  useEffect(() => {
    const syncTheme = () => {
      setTheme(document.documentElement.dataset.theme === "light" ? "light" : "dark");
    };
    syncTheme();
    window.addEventListener("krio:theme", syncTheme);
    return () => window.removeEventListener("krio:theme", syncTheme);
  }, []);

  useEffect(() => {
    if (standalone) {
      setCheckedAuth(true);
      return;
    }
    const s = session();
    if (!s) {
      window.location.replace("/login/");
      return;
    }
    setUser((prev) =>
      prev && prev.id === s.user.id && prev.email === s.user.email && prev.role === s.user.role
        ? prev
        : s.user,
    );
    setCheckedAuth(true);
  }, [standalone, path]);

  const hasUser = Boolean(user);

  const { data: alerts } = usePoll(
    () => (!standalone && session() ? api<Alert[]>("/alerts?status=active") : Promise.resolve([])),
    10000,
    [standalone],
  );
  const criticalCount = (alerts ?? []).filter((a) => a.severity === "critical").length;
  const activeAlertCount = (alerts ?? []).length;

  const searchDevices = usePoll(
    () => (searchOpen && !standalone && session() ? api<Device[]>("/devices") : Promise.resolve<Device[]>([])),
    30000,
    [searchOpen, standalone],
  );
  const searchShipments = usePoll(
    () => (searchOpen && !standalone && session() ? api<Shipment[]>("/shipments") : Promise.resolve<Shipment[]>([])),
    30000,
    [searchOpen, standalone],
  );
  const searchProducts = usePoll(
    () => (searchOpen && !standalone && session() ? api<Product[]>("/products") : Promise.resolve<Product[]>([])),
    30000,
    [searchOpen, standalone],
  );

  const visibleNav = useMemo(
    () => (user && user.role !== "viewer" ? [...DESKTOP_NAV, TIM_NAV_ITEM] : DESKTOP_NAV),
    [user?.role],
  );

  const activeIndex = useMemo(() => {
    const idx = visibleNav.findIndex((item) => item.match(path));
    return idx;
  }, [path, visibleNav]);

  const activeIndexRef = useRef(activeIndex);
  activeIndexRef.current = activeIndex;
  const sliderTargetRef = useRef<{ x: number; w: number }>({ x: -1, w: -1 });

  function measureActiveTab(idx: number) {
    if (idx < 0) return null;
    const nav = navRef.current;
    const activeTab = tabRefs.current[idx];
    if (!nav || !activeTab) return null;
    const navRect = nav.getBoundingClientRect();
    const tabRect = activeTab.getBoundingClientRect();
    if (tabRect.width <= 0) return null;
    return {
      x: tabRect.left - navRect.left - nav.clientLeft + nav.scrollLeft,
      w: tabRect.width,
    };
  }

  // Persistent GSAP sliding pill micro-interaction on desktop topbar
  useLayoutEffect(() => {
    if (standalone || !hasUser) {
      sliderPositionedRef.current = false;
      prevActiveIndexRef.current = -1;
      isTabSlidingRef.current = false;
      sliderTargetRef.current = { x: -1, w: -1 };
      return;
    }

    const slider = sliderRef.current;
    if (!slider) return;
    if (activeIndex < 0) {
      gsap.killTweensOf(slider);
      gsap.set(slider, { opacity: 0 });
      prevActiveIndexRef.current = -1;
      return;
    }
    const m = measureActiveTab(activeIndex);
    if (!m) return;

    const prevTarget = sliderTargetRef.current;
    const targetMoved =
      Math.abs(m.x - prevTarget.x) > 0.4 || Math.abs(m.w - prevTarget.w) > 0.4;

    sliderTargetRef.current = m;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const tabChanged = prevActiveIndexRef.current !== -1 && prevActiveIndexRef.current !== activeIndex;

    if (!sliderPositionedRef.current || reduced) {
      gsap.killTweensOf(slider);
      gsap.set(slider, { x: m.x, width: m.w, opacity: 1 });
      sliderPositionedRef.current = true;
      isTabSlidingRef.current = false;
    } else if (tabChanged) {
      isTabSlidingRef.current = true;
      gsap.to(slider, {
        x: m.x,
        width: m.w,
        opacity: 1,
        duration: 0.38,
        ease: "power3.out",
        overwrite: true,
        onComplete: () => {
          isTabSlidingRef.current = false;
        },
      });
    } else if (!isTabSlidingRef.current && targetMoved) {
      // Badge count changed while staying on same tab — smoothly adjust width/x
      gsap.to(slider, {
        x: m.x,
        width: m.w,
        opacity: 1,
        duration: 0.2,
        ease: "power2.out",
        overwrite: true,
      });
    }

    prevActiveIndexRef.current = activeIndex;

    // Post-paint subpixel verification in case badge mount shifted flex widths
    const raf = requestAnimationFrame(() => {
      if (isTabSlidingRef.current) return;
      const latest = measureActiveTab(activeIndexRef.current);
      const s = sliderRef.current;
      if (!latest || !s) return;
      if (
        Math.abs(latest.x - sliderTargetRef.current.x) > 0.4 ||
        Math.abs(latest.w - sliderTargetRef.current.w) > 0.4
      ) {
        sliderTargetRef.current = latest;
        gsap.killTweensOf(s);
        gsap.set(s, { x: latest.x, width: latest.w, opacity: 1 });
      }
    });
    return () => cancelAnimationFrame(raf);
  }, [standalone, hasUser, activeIndex, activeAlertCount, visibleNav.length]);

  // Mount-only ResizeObserver & fonts-ready resync (kills stale tweens before snapping)
  useLayoutEffect(() => {
    if (standalone || !hasUser) return;
    const nav = navRef.current;
    const slider = sliderRef.current;
    if (!nav || !slider) return;

    const syncIfDrifted = () => {
      const m = measureActiveTab(activeIndexRef.current);
      if (!m) return;
      const sRect = slider.getBoundingClientRect();
      const navRect = nav.getBoundingClientRect();
      const curX = sRect.left - navRect.left - nav.clientLeft + nav.scrollLeft;
      const curW = sRect.width;
      const targetSame =
        Math.abs(m.x - sliderTargetRef.current.x) < 0.4 &&
        Math.abs(m.w - sliderTargetRef.current.w) < 0.4;
      const visualSame = Math.abs(m.x - curX) < 0.4 && Math.abs(m.w - curW) < 0.4;
      if (targetSame && (visualSame || isTabSlidingRef.current)) {
        return;
      }
      sliderTargetRef.current = m;
      if (isTabSlidingRef.current) {
        gsap.to(slider, {
          x: m.x,
          width: m.w,
          opacity: 1,
          duration: 0.24,
          ease: "power3.out",
          overwrite: true,
          onComplete: () => {
            isTabSlidingRef.current = false;
          },
        });
      } else {
        gsap.killTweensOf(slider);
        gsap.set(slider, { x: m.x, width: m.w, opacity: 1 });
        sliderPositionedRef.current = true;
      }
    };

    let ro: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") {
      ro = new ResizeObserver(syncIfDrifted);
      ro.observe(nav);
      tabRefs.current.forEach((tab) => {
        if (tab) ro?.observe(tab);
      });
    }

    let cancelled = false;
    const onFontsDone = () => {
      if (!cancelled) syncIfDrifted();
    };
    if (document.fonts) {
      document.fonts.ready.then(onFontsDone);
      document.fonts.addEventListener?.("loadingdone", onFontsDone);
    }
    window.addEventListener("resize", syncIfDrifted);

    return () => {
      cancelled = true;
      ro?.disconnect();
      document.fonts?.removeEventListener?.("loadingdone", onFontsDone);
      window.removeEventListener("resize", syncIfDrifted);
    };
  }, [standalone, hasUser]);

  // Smooth GSAP route content entrance (only transitions <main>, topbar stays rock solid)
  useEffect(() => {
    if (standalone || !hasUser || !mainRef.current) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        mainRef.current,
        { opacity: 0.25, y: 7 },
        { opacity: 1, y: 0, duration: 0.28, ease: "power2.out", clearProps: "transform,opacity" },
      );
    });
    return () => ctx.revert();
  }, [path, standalone, hasUser]);

  // Close transient popovers on navigation
  useEffect(() => {
    setProfileOpen(false);
    setMoreOpen(false);
    setSearchOpen(false);
  }, [path]);

  // Keyboard shortcuts (Cmd/Ctrl+K for search, Escape to close popovers)
  useEffect(() => {
    if (standalone) return;
    function onKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        setSearchOpen(false);
        setProfileOpen(false);
        setMoreOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [standalone]);

  useEffect(() => {
    if (searchOpen) setTimeout(() => searchInputRef.current?.focus(), 40);
    else setQuery("");
  }, [searchOpen]);

  useEffect(() => {
    if (!profileOpen) return;
    function onPointerDown(e: MouseEvent) {
      if (profileWrapRef.current && !profileWrapRef.current.contains(e.target as Node)) {
        setProfileOpen(false);
      }
    }
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [profileOpen]);

  function toggleTheme() {
    const next = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("krio.theme", next);
    } catch {
      // ignore storage errors
    }
    setTheme(next);
    window.dispatchEvent(new Event("krio:theme"));
  }

  const searchItems = useMemo(() => {
    const q = query.trim().toLowerCase();
    const results: { key: string; title: string; subtitle: string; badge: string; href: string }[] = [];
    for (const d of searchDevices.data ?? []) {
      const hay = `${d.label} ${d.device_id} ${d.link_type}`.toLowerCase();
      if (!q || hay.includes(q)) {
        results.push({
          key: `dev-${d.id}`,
          title: d.label,
          subtitle: `Perangkat ${d.device_id} dengan suhu ${temp(d.temp_c)}`,
          badge:
            deviceStatus(d) === "critical"
              ? "Kritis"
              : deviceStatus(d) === "warning"
                ? "Waspada"
                : deviceStatus(d) === "offline"
                  ? "Offline"
                  : "Aman",
          href: `/devices/?id=${d.id}`,
        });
      }
    }
    for (const s of searchShipments.data ?? []) {
      const hay = `${s.product_name} ${s.device_label} ${s.origin} ${s.destination}`.toLowerCase();
      if (!q || hay.includes(q)) {
        results.push({
          key: `ship-${s.id}`,
          title: `${s.product_name} (${s.origin} ke ${s.destination})`,
          subtitle: `Pengiriman memakai ${s.device_label}`,
          badge: lifecycleLabel(s),
          href: `/shipments/detail/?id=${s.id}`,
        });
      }
    }
    for (const p of searchProducts.data ?? []) {
      if (q && p.name.toLowerCase().includes(q)) {
        results.push({
          key: `prod-${p.id}`,
          title: p.name,
          subtitle: `Rentang aman ${p.temp_min_c} hingga ${p.temp_max_c} \u00b0C`,
          badge: "Produk",
          href: "/produk/",
        });
      }
    }
    return results.slice(0, 12);
  }, [query, searchDevices.data, searchShipments.data, searchProducts.data]);

  if (standalone) return <>{children}</>;
  if (!checkedAuth || !user) return null;

  const canSeeTeam = user.role !== "viewer";
  const isMoreActive = path.startsWith("/produk") || path.startsWith("/simulasi") || (canSeeTeam && path.startsWith("/tim"));

  return (
    <div className="app-frame">
      {/* Persistent Desktop & Tablet Topbar */}
      <header className="topbar">
        <div className="brand-wrap">
          <Link href="/dashboard/" className="brand" aria-label="Dasbor KRIO">
            <BrandMark size={30} />
            <span className="brand-name">krio</span>
          </Link>
        </div>

        <nav className="pill-nav" ref={navRef} aria-label="Navigasi utama">
          <span className="nav-slider" ref={sliderRef} aria-hidden="true" />
          {visibleNav.map((item, idx) => {
            const active = idx === activeIndex;
            return (
              <Link
                key={item.href}
                href={item.href}
                ref={(el) => {
                  tabRefs.current[idx] = el;
                }}
                className={`nav-tab${active ? " is-active" : ""}`}
                aria-current={active ? "page" : undefined}
              >
                <span>{item.label}</span>
                {item.href === "/alerts/" && activeAlertCount > 0 && (
                  <span className="nav-badge" aria-label={`${activeAlertCount} peringatan aktif`}>
                    {activeAlertCount}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>

        <div className="topbar-actions" ref={profileWrapRef}>
          <button
            type="button"
            className="icon-circle"
            onClick={() => setSearchOpen(true)}
            title="Cari armada, pengiriman, atau produk (Ctrl+K)"
            aria-label="Cari armada atau pengiriman"
          >
            <Search size={17} strokeWidth={2} />
          </button>

          <button
            type="button"
            className="icon-circle"
            onClick={toggleTheme}
            title={theme === "dark" ? "Ganti ke mode terang" : "Ganti ke mode gelap"}
            aria-label={theme === "dark" ? "Aktifkan mode terang" : "Aktifkan mode gelap"}
          >
            {theme === "dark" ? <Sun size={17} strokeWidth={2} /> : <Moon size={17} strokeWidth={2} />}
          </button>

          <Link
            href="/alerts/"
            className="icon-circle"
            title="Lihat peringatan aktif"
            aria-label="Buka daftar peringatan"
          >
            <Bell size={17} strokeWidth={2} />
            {(criticalCount > 0 || activeAlertCount > 0) && <span className="notif-dot" aria-hidden="true" />}
          </Link>

          <button
            type="button"
            className="avatar-btn"
            onClick={() => setProfileOpen((v) => !v)}
            title={`${user.email} (${ROLE_LABEL[user.role]})`}
            aria-label="Menu akun pengguna"
            aria-expanded={profileOpen}
          >
            {initials(user.email)}
          </button>

          {profileOpen && (
            <div className="profile-popover" role="menu">
              <div>
                <div className="profile-mail">{user.email}</div>
                <div className="profile-role">{ROLE_LABEL[user.role]}</div>
              </div>
              <div className="profile-divider" />
              {user.role === "owner" && (
                <Link
                  href="/tim/"
                  className="btn-ghost"
                  onClick={() => setProfileOpen(false)}
                  style={{ justifyContent: "flex-start" }}
                >
                  <Users size={15} />
                  <span>Kelola tim</span>
                </Link>
              )}
              <button type="button" className="btn-ghost" onClick={toggleTheme} style={{ justifyContent: "space-between" }}>
                <span>Mode tampilan</span>
                <span className="chip">{theme === "dark" ? "Gelap" : "Terang"}</span>
              </button>
              <button
                type="button"
                className="btn-ghost"
                onClick={signOut}
                style={{ justifyContent: "flex-start", color: "var(--color-critical)" }}
              >
                <LogOut size={15} />
                <span>Keluar dari akun</span>
              </button>
            </div>
          )}
        </div>
      </header>

      <main ref={mainRef} className="app-main">
        {children}
      </main>

      {/* Persistent Mobile Floating Bottom Navigation Bar */}
      <nav className="mobile-bottom-nav" aria-label="Navigasi seluler">
        <Link
          href="/dashboard/"
          className={`mnav-item${path.startsWith("/dashboard") || path.startsWith("/devices") ? " is-active" : ""}`}
          aria-label="Dasbor"
        >
          <LayoutDashboard size={19} strokeWidth={2} />
          <span className="mnav-label">Dasbor</span>
        </Link>
        <Link
          href="/shipments/"
          className={`mnav-item${path.startsWith("/shipments") ? " is-active" : ""}`}
          aria-label="Pengiriman"
        >
          <Truck size={19} strokeWidth={2} />
          <span className="mnav-label">Kirim</span>
        </Link>
        <Link
          href="/perangkat/"
          className={`mnav-item${path.startsWith("/perangkat") ? " is-active" : ""}`}
          aria-label="Perangkat"
        >
          <Box size={19} strokeWidth={2} />
          <span className="mnav-label">Boks</span>
        </Link>
        <Link
          href="/alerts/"
          className={`mnav-item${path.startsWith("/alerts") ? " is-active" : ""}`}
          aria-label="Peringatan"
        >
          <span className="mnav-icon-wrap">
            <Bell size={19} strokeWidth={2} />
            {activeAlertCount > 0 && <span className="mnav-badge">{activeAlertCount}</span>}
          </span>
          <span className="mnav-label">Info</span>
        </Link>
        <button
          type="button"
          className={`mnav-item${isMoreActive || moreOpen ? " is-active" : ""}`}
          onClick={() => setMoreOpen(true)}
          aria-label="Menu lainnya"
        >
          <Menu size={19} strokeWidth={2} />
          <span className="mnav-label">Menu</span>
        </button>
      </nav>

      {/* Mobile More Menu Sheet */}
      {moreOpen && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Menu lainnya" onClick={() => setMoreOpen(false)}>
          <div className="modal-sheet" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3>Menu Lainnya</h3>
              <button type="button" className="icon-circle" style={{ width: 32, height: 32 }} onClick={() => setMoreOpen(false)} aria-label="Tutup">
                <X size={15} />
              </button>
            </div>
            <div style={{ display: "grid", gap: 8 }}>
              <Link href="/produk/" className="sub-item" onClick={() => setMoreOpen(false)}>
                <span className="sub-tile"><Package size={16} /></span>
                <div style={{ minWidth: 0 }}>
                  <div className="sub-title">Manajemen Produk</div>
                  <div className="sub-meta">Rentang suhu ideal dan referensi umur simpan</div>
                </div>
                <span />
                <span className="sub-chev"><ChevronRight size={15} /></span>
              </Link>
              <Link href="/simulasi/" className="sub-item" onClick={() => setMoreOpen(false)}>
                <span className="sub-tile"><SlidersHorizontal size={16} /></span>
                <div style={{ minWidth: 0 }}>
                  <div className="sub-title">Simulasi Skenario</div>
                  <div className="sub-meta">Uji respons pendingin gagal, pintu dibuka, atau offline</div>
                </div>
                <span />
                <span className="sub-chev"><ChevronRight size={15} /></span>
              </Link>
              {canSeeTeam && (
                <Link href="/tim/" className="sub-item" onClick={() => setMoreOpen(false)}>
                  <span className="sub-tile"><Users size={16} /></span>
                  <div style={{ minWidth: 0 }}>
                    <div className="sub-title">Tim</div>
                    <div className="sub-meta">
                      {user.role === "owner" ? "Kelola anggota dan peran akses usaha" : "Daftar anggota dan peran usaha"}
                    </div>
                  </div>
                  <span />
                  <span className="sub-chev"><ChevronRight size={15} /></span>
                </Link>
              )}
              <div className="profile-divider" style={{ margin: "6px 0" }} />
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                <div style={{ minWidth: 0 }}>
                  <div className="profile-mail">{user.email}</div>
                  <div className="profile-role">{ROLE_LABEL[user.role]}</div>
                </div>
                <button type="button" className="btn-ghost is-sm" onClick={signOut} style={{ color: "var(--color-critical)" }}>
                  <LogOut size={14} />
                  <span>Keluar</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Quick Search Modal */}
      {searchOpen && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="quick-search-title" onClick={() => setSearchOpen(false)}>
          <div className="modal-sheet" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3 id="quick-search-title">Cari Armada dan Pengiriman</h3>
              <button
                type="button"
                className="icon-circle"
                style={{ width: 32, height: 32 }}
                onClick={() => setSearchOpen(false)}
                aria-label="Tutup pencarian"
              >
                <X size={15} />
              </button>
            </div>
            <div className="field-group" style={{ marginBottom: 6 }}>
              <label htmlFor="krio-quick-search">Ketik nama boks, kode perangkat, produk, atau tujuan</label>
              <input
                ref={searchInputRef}
                id="krio-quick-search"
                type="search"
                className="field-input"
                placeholder="Contoh: Boks A-01, Tuna, Surabaya"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
            <div className="search-results">
              {searchItems.length === 0 ? (
                <p className="muted" style={{ padding: "14px 4px", fontSize: 13 }}>
                  Tidak ditemukan data yang cocok dengan kata kunci tersebut.
                </p>
              ) : (
                searchItems.map((item) => (
                  <button
                    key={item.key}
                    type="button"
                    className="sub-item"
                    onClick={() => {
                      setSearchOpen(false);
                      router.push(item.href);
                    }}
                  >
                    <span className="sub-tile"><Box size={15} /></span>
                    <div style={{ minWidth: 0 }}>
                      <div className="sub-title">{item.title}</div>
                      <div className="sub-meta">{item.subtitle}</div>
                    </div>
                    <span className="chip">{item.badge}</span>
                    <span className="sub-chev"><ChevronRight size={15} /></span>
                  </button>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
