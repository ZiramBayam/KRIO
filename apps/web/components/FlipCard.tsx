"use client";

import { useEffect, useRef, type ReactNode } from "react";

export interface FlipCardProps {
  flipped: boolean;
  front: ReactNode;
  back: ReactNode;
  className?: string;
}

export function FlipCard({ flipped, front, back, className = "" }: FlipCardProps) {
  const frontRef = useRef<HTMLDivElement>(null);
  const backRef = useRef<HTMLDivElement>(null);

  // Prevent keyboard Tab focus & screen readers from interacting with the hidden face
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
