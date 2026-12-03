"use client";

import gsap from "gsap";
import { X } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";

/** Native dialog supplies modal focus containment, Escape and focus restoration. */
export function AdminEditor({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const closingRef = useRef(false);

  useEffect(() => {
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
  }, []);

  function requestClose() {
    if (closingRef.current) return;
    const el = dialog.current;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!el || reduced) {
      onClose();
      return;
    }
    closingRef.current = true;
    gsap.to(el, {
      x: 42,
      opacity: 0,
      duration: 0.18,
      ease: "power2.in",
      onComplete: onClose,
    });
  }

  return (
    <dialog
      ref={dialog}
      className="admin-editor"
      aria-labelledby="editor-title"
      onCancel={(e) => {
        e.preventDefault();
        requestClose();
      }}
      onClick={(e) => {
        if (e.target === dialog.current) requestClose();
      }}
    >
      <div className="modal-head">
        <h2 id="editor-title">{title}</h2>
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
