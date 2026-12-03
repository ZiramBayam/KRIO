"use client";

import gsap from "gsap";
import { useEffect, useRef, useState, type ReactNode } from "react";

export interface FlipCardProps {
  flipped: boolean;
  front: ReactNode;
  back: ReactNode;
  className?: string;
}

export function FlipCard({ flipped, front, back, className = "" }: FlipCardProps) {
  const frontRef = useRef<HTMLDivElement>(null);
  const backRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const frontEl = frontRef.current;
    const backEl = backRef.current;
    if (frontEl) {
      if (flipped) frontEl.setAttribute("inert", "");
      else frontEl.removeAttribute("inert");
    }
    if (backEl) {
      if (!flipped) backEl.setAttribute("inert", "");
      else backEl.removeAttribute("inert");
    }
  }, [flipped]);

  return (
    <div className={`flip-card ${className}`.trim()}>
      <div className={`flip-card-inner ${flipped ? "is-flipped" : ""}`}>
        <div ref={frontRef} className="flip-card-face flip-card-front" aria-hidden={flipped}>
          {front}
        </div>
        <div ref={backRef} className="flip-card-face flip-card-back" aria-hidden={!flipped}>
          {back}
        </div>
      </div>
    </div>
  );
}

export interface BookSpreadProps {
  flipped: boolean;
  leftUnder: ReactNode;
  rightUnder: ReactNode;
  leafFront: ReactNode;
  leafBack: ReactNode;
  className?: string;
}

/**
 * Fluid, interruptible GSAP-driven 3D open-book page turn hinged at the vertical center spine:
 * - `!flipped` (Login spread): `leftUnder` (Login form) on left 50%, `leafFront` (Login hero) on right 50%.
 * - `flipped` (Register spread): right leaf folds smoothly right-to-left (`0deg -> -180deg`) across the
 *   center spine, revealing `rightUnder` (Register form) on the right 50% and landing `leafBack` (Register hero)
 *   on the left 50%.
 * - Dynamic cast shadow & paper sheen peak softly at 90deg and fade cleanly to 0 at rest so no seam cuts
 *   across the form panels.
 */
export function BookSpread({
  flipped,
  leftUnder,
  rightUnder,
  leafFront,
  leafBack,
  className = "",
}: BookSpreadProps) {
  const leftUnderRef = useRef<HTMLDivElement>(null);
  const rightUnderRef = useRef<HTMLDivElement>(null);
  const leafRef = useRef<HTMLDivElement>(null);
  const leafFrontRef = useRef<HTMLDivElement>(null);
  const leafBackRef = useRef<HTMLDivElement>(null);
  const leftShadeRef = useRef<HTMLDivElement>(null);
  const rightShadeRef = useRef<HTMLDivElement>(null);
  const frontSheenRef = useRef<HTMLDivElement>(null);
  const backSheenRef = useRef<HTMLDivElement>(null);
  const spineRef = useRef<HTMLDivElement>(null);

  const progressRef = useRef({ t: flipped ? 1 : 0 });
  const tweenRef = useRef<gsap.core.Tween | null>(null);
  const mountedRef = useRef(false);
  const [turning, setTurning] = useState(false);

  useEffect(() => {
    const setInert = (el: HTMLDivElement | null, isInert: boolean) => {
      if (!el) return;
      if (isInert) el.setAttribute("inert", "");
      else el.removeAttribute("inert");
    };
    setInert(leftUnderRef.current, flipped);
    setInert(leafFrontRef.current, flipped);
    setInert(rightUnderRef.current, !flipped);
    setInert(leafBackRef.current, !flipped);
  }, [flipped]);

  useEffect(() => {
    const applyPose = (t: number) => {
      const leaf = leafRef.current;
      if (!leaf) return;

      const angle = -180 * t;
      // Sine-wave arc peaks cleanly at 90deg (t = 0.5) and returns strictly to 0 at rest (t = 0 or 1)
      const arc = Math.sin(t * Math.PI);
      const liftZ = arc * 26;

      leaf.style.transform = `translate3d(0, 0, ${liftZ.toFixed(2)}px) rotateY(${angle.toFixed(3)}deg)`;

      if (leftShadeRef.current) {
        // Left base page gently darkens only as the turning leaf approaches it (t > 0.45)
        const leftShadow = Math.max(0, Math.sin(Math.max(0, (t - 0.35) / 0.65) * Math.PI)) * 0.42;
        leftShadeRef.current.style.opacity = leftShadow.toFixed(3);
      }
      if (rightShadeRef.current) {
        // Right base page gently brightens out of shadow as the leaf lifts off it (t < 0.65)
        const rightShadow = Math.max(0, Math.sin(Math.min(1, t / 0.65) * Math.PI)) * 0.42;
        rightShadeRef.current.style.opacity = rightShadow.toFixed(3);
      }
      if (frontSheenRef.current) {
        frontSheenRef.current.style.opacity = (arc * 0.85).toFixed(3);
      }
      if (backSheenRef.current) {
        backSheenRef.current.style.opacity = (arc * 0.85).toFixed(3);
      }
      if (spineRef.current) {
        spineRef.current.style.opacity = (arc * 0.65).toFixed(3);
      }
    };

    const target = flipped ? 1 : 0;

    if (!mountedRef.current) {
      mountedRef.current = true;
      progressRef.current.t = target;
      applyPose(target);
      return;
    }

    tweenRef.current?.kill();

    const reduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (reduced) {
      progressRef.current.t = target;
      applyPose(target);
      setTurning(false);
      return;
    }

    setTurning(true);
    tweenRef.current = gsap.to(progressRef.current, {
      t: target,
      duration: 0.96,
      ease: "power2.inOut",
      onUpdate: () => applyPose(progressRef.current.t),
      onComplete: () => {
        applyPose(target);
        setTurning(false);
      },
    });

    return () => {
      tweenRef.current?.kill();
    };
  }, [flipped]);

  return (
    <div
      className={`book-stage${flipped ? " is-flipped" : ""}${turning ? " is-turning" : ""} ${className}`.trim()}
    >
      {/* Left base page: Login form */}
      <div
        ref={leftUnderRef}
        className={`book-base is-left${!flipped ? " is-active" : ""}`}
        aria-hidden={flipped}
      >
        {leftUnder}
        <div ref={leftShadeRef} className="book-page-shade is-left" aria-hidden="true" />
      </div>

      {/* Right base page: Register form */}
      <div
        ref={rightUnderRef}
        className={`book-base is-right${flipped ? " is-active" : ""}`}
        aria-hidden={!flipped}
      >
        {rightUnder}
        <div ref={rightShadeRef} className="book-page-shade is-right" aria-hidden="true" />
      </div>

      {/* Turning page leaf hinged strictly at the vertical center spine */}
      <div ref={leafRef} className={`book-leaf${flipped ? " is-flipped" : ""}`}>
        <div
          ref={leafFrontRef}
          className={`book-leaf-face is-front${!flipped ? " is-active" : ""}`}
          aria-hidden={flipped}
        >
          {leafFront}
          <div ref={frontSheenRef} className="book-leaf-sheen is-front" aria-hidden="true" />
        </div>
        <div
          ref={leafBackRef}
          className={`book-leaf-face is-back${flipped ? " is-active" : ""}`}
          aria-hidden={!flipped}
        >
          {leafBack}
          <div ref={backSheenRef} className="book-leaf-sheen is-back" aria-hidden="true" />
        </div>
      </div>

      {/* Soft center spine crease visible only while turning */}
      <div ref={spineRef} className="book-spine" aria-hidden="true" />
    </div>
  );
}
