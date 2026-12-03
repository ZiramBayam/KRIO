"use client";

import { Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import { SegmentedControl } from "./SegmentedControl";

type Theme = "light" | "dark";
const KEY = "krio.theme";

function apply(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // ignore storage errors
  }
  window.dispatchEvent(new Event("krio:theme"));
}

const THEME_OPTIONS = [
  {
    value: "dark" as const,
    ariaLabel: "Mode gelap",
    label: (
      <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
        <Moon size={13} />
        <span>Gelap</span>
      </span>
    ),
  },
  {
    value: "light" as const,
    ariaLabel: "Mode terang",
    label: (
      <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
        <Sun size={13} />
        <span>Terang</span>
      </span>
    ),
  },
] as const;

export function ThemeToggle({
  variant = "segmented",
  className,
}: {
  variant?: "segmented" | "switch";
  className?: string;
} = {}) {
  const [theme, setTheme] = useState<Theme | null>(null);

  useEffect(() => {
    const sync = () => {
      setTheme(document.documentElement.dataset.theme === "light" ? "light" : "dark");
    };
    sync();
    window.addEventListener("krio:theme", sync);
    return () => window.removeEventListener("krio:theme", sync);
  }, []);

  if (!theme) return null;

  function changeTheme(next: Theme) {
    apply(next);
    setTheme(next);
  }

  if (variant === "switch") {
    const dark = theme === "dark";
    return (
      <button
        className={className}
        type="button"
        role="switch"
        aria-label="Mode gelap"
        aria-checked={dark}
        onClick={() => changeTheme(dark ? "light" : "dark")}
      >
        {dark ? <Sun size={19} aria-hidden="true" /> : <Moon size={19} aria-hidden="true" />}
      </button>
    );
  }

  return (
    <SegmentedControl
      options={THEME_OPTIONS}
      value={theme}
      ariaLabel="Mode tampilan"
      onChange={changeTheme}
    />
  );
}
