"use client";

import gsap from "gsap";
import { useLayoutEffect, useRef, type ReactNode } from "react";

export interface SegmentedOption<T extends string> {
  value: T;
  label: ReactNode;
  ariaLabel?: string;
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  ariaLabel,
  className = "",
}: {
  options: readonly SegmentedOption<T>[];
  value: T;
  onChange: (value: T) => void;
  ariaLabel: string;
  className?: string;
}) {
  const groupRef = useRef<HTMLDivElement>(null);
  const sliderRef = useRef<HTMLSpanElement>(null);
  const btnRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const positionedRef = useRef(false);
  const valueRef = useRef<T>(value);
  valueRef.current = value;

  const optionKeys = options.map((o) => o.value).join("|");

  // Slide smoothly whenever active value changes
  useLayoutEffect(() => {
    const slider = sliderRef.current;
    const activeBtn = btnRefs.current[value];
    if (!slider || !activeBtn) return;

    const x = activeBtn.offsetLeft;
    const width = activeBtn.offsetWidth;
    if (width <= 0) return;

    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced || !positionedRef.current) {
      gsap.set(slider, { x, width, opacity: 1 });
      positionedRef.current = true;
    } else {
      gsap.to(slider, {
        x,
        width,
        opacity: 1,
        duration: 0.32,
        ease: "power3.out",
        overwrite: "auto",
      });
    }
  }, [value, optionKeys]);

  // Mount-only ResizeObserver + fonts-ready resync (never cancels an active GSAP slide)
  useLayoutEffect(() => {
    const group = groupRef.current;
    const slider = sliderRef.current;
    if (!group || !slider) return;

    const snapCurrent = () => {
      if (gsap.isTweening(slider)) return;
      const activeBtn = btnRefs.current[valueRef.current];
      if (!activeBtn || activeBtn.offsetWidth <= 0) return;
      gsap.set(slider, { x: activeBtn.offsetLeft, width: activeBtn.offsetWidth, opacity: 1 });
      positionedRef.current = true;
    };

    let lastWidth = group.offsetWidth;
    let ro: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") {
      ro = new ResizeObserver(() => {
        const nextWidth = group.offsetWidth;
        if (Math.abs(nextWidth - lastWidth) < 0.5) return;
        lastWidth = nextWidth;
        snapCurrent();
      });
      ro.observe(group);
    }

    let cancelled = false;
    const onFontsDone = () => {
      if (!cancelled) snapCurrent();
    };
    if (document.fonts) {
      document.fonts.ready.then(onFontsDone);
      document.fonts.addEventListener?.("loadingdone", onFontsDone);
    }

    return () => {
      cancelled = true;
      ro?.disconnect();
      document.fonts?.removeEventListener?.("loadingdone", onFontsDone);
    };
  }, []);

  return (
    <div
      ref={groupRef}
      className={`segmented-mini ${className}`.trim()}
      role="group"
      aria-label={ariaLabel}
    >
      <span className="seg-slider" ref={sliderRef} aria-hidden="true" />
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={opt.value}
            ref={(el) => {
              btnRefs.current[opt.value] = el;
            }}
            type="button"
            className={active ? "is-active" : ""}
            aria-pressed={active}
            aria-label={opt.ariaLabel}
            onClick={() => onChange(opt.value)}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}
