"use client";

import gsap from "gsap";
import { X } from "lucide-react";
import { useEffect, useId, useRef, type ReactNode } from "react";

/** Native dialog supplies modal focus containment, Escape and focus restoration. */
export function AdminEditor({
  title,
  onClose,
  wide = false,
  children,
}: {
  title: string;
  onClose: () => void;
  wide?: boolean;
  children: ReactNode;
}) {
  const titleId = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const closingRef = useRef(false);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const active = document.activeElement;
    if (active instanceof HTMLElement) {
      previousFocusRef.current = active;
    }
    const el = dialog.current;
    if (!el) return;
    if (!el.open) el.showModal();
    if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      gsap.fromTo(
        el,
        { x: 48, opacity: 0 },
        { x: 0, opacity: 1, duration: 0.28, ease: "power3.out", clearProps: "transform" },
      );
    }
    return () => {
      if (el.open) el.close();
      const target = previousFocusRef.current;
      if (target && target.isConnected) {
        requestAnimationFrame(() => {
          if (target.isConnected) target.focus();
        });
      }
    };
  }, []);

  function finishClose() {
    const el = dialog.current;
    if (el?.open) el.close();
    onClose();
  }

  function requestClose() {
    if (closingRef.current) return;
    const el = dialog.current;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!el || reduced) {
      finishClose();
      return;
    }
    closingRef.current = true;
    gsap.to(el, {
      x: 42,
      opacity: 0,
      duration: 0.18,
      ease: "power2.in",
      onComplete: finishClose,
    });
  }

  return (
    <dialog
      ref={dialog}
      className={`admin-editor${wide ? " is-wide" : ""}`}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        requestClose();
      }}
      onClick={(e) => {
        if (e.target === dialog.current) requestClose();
      }}
    >
      <div className="modal-head">
        <h2 id={titleId}>{title}</h2>
        <button
          type="button"
          className="icon-circle"
          style={{ width: 34, height: 34 }}
          onClick={requestClose}
          aria-label="Tutup panel"
        >
          <X size={16} />
        </button>
      </div>
      {children}
    </dialog>
  );
}
