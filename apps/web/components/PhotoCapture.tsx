"use client";

import {
  AlertTriangle,
  Camera,
  ChevronDown,
  CircleDot,
  Crosshair,
  Frame,
  Image as ImageIcon,
  Maximize2,
  RotateCcw,
  Sun,
  Upload,
} from "lucide-react";
import { type ChangeEvent, useEffect, useId, useRef, useState } from "react";

const MAX_PHOTO_BYTES = 8 * 1024 * 1024;
const ALLOWED_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const MIN_SHORT_SIDE_PX = 400;
const DARK_LUMA_THRESHOLD = 45;
const BRIGHT_LUMA_THRESHOLD = 215;

const GUIDE_ITEMS = [
  { icon: Maximize2, text: "Dekatkan kamera 10 sampai 20 cm ke satu mata ikan." },
  { icon: CircleDot, text: "Posisikan mata ikan tepat di tengah lingkaran." },
  { icon: Sun, text: "Gunakan cahaya merata, hindari blitz dan bayangan." },
  { icon: Crosshair, text: "Pastikan fokus tajam (ketuk layar untuk fokus)." },
  { icon: Frame, text: "Posisi kamera sejajar, jangan miring atau terpotong." },
] as const;

export interface PhotoCaptureProps {
  onSubmit: (file: File) => Promise<void>;
  busy: boolean;
  error: string;
  submitLabel: string;
  stageLabel: string;
}

function inspectImage(url: string): Promise<{ warnings: string[]; previewBroken: boolean }> {
  return new Promise((resolve) => {
    const img = new window.Image();
    img.onload = () => {
      const warnings: string[] = [];
      const shortSide = Math.min(img.naturalWidth, img.naturalHeight);
      if (shortSide > 0 && shortSide < MIN_SHORT_SIDE_PX) {
        warnings.push("Foto terlalu kecil, hasil kurang akurat.");
      }

      try {
        const canvas = document.createElement("canvas");
        canvas.width = 64;
        canvas.height = 64;
        const ctx = canvas.getContext("2d", { willReadFrequently: true });
        if (ctx) {
          ctx.drawImage(img, 0, 0, 64, 64);
          const pixels = ctx.getImageData(0, 0, 64, 64).data;
          let sum = 0;
          const count = pixels.length / 4;
          for (let i = 0; i < pixels.length; i += 4) {
            sum += 0.299 * pixels[i] + 0.587 * pixels[i + 1] + 0.114 * pixels[i + 2];
          }
          const avg = count > 0 ? sum / count : 128;
          if (avg < DARK_LUMA_THRESHOLD) {
            warnings.push("Foto terlalu gelap. Cari cahaya yang lebih merata.");
          } else if (avg > BRIGHT_LUMA_THRESHOLD) {
            warnings.push("Foto terlalu terang. Hindari blitz atau pantulan cahaya.");
          }
        }
      } catch {
        // Canvas reading may be unavailable in restricted environments; never block upload.
      }

      resolve({ warnings, previewBroken: false });
    };
    img.onerror = () => {
      resolve({
        warnings: ["Pratinjau gambar tidak dapat dibaca. Pastikan berkas benar-benar foto."],
        previewBroken: true,
      });
    };
    img.src = url;
  });
}

export function PhotoCapture({
  onSubmit,
  busy,
  error,
  submitLabel,
  stageLabel,
}: PhotoCaptureProps) {
  const cameraRef = useRef<HTMLInputElement>(null);
  const galleryRef = useRef<HTMLInputElement>(null);
  const objectUrlRef = useRef<string | null>(null);
  const inspectTokenRef = useRef(0);

  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewBroken, setPreviewBroken] = useState(false);
  const [clientError, setClientError] = useState("");
  const [warnings, setWarnings] = useState<string[]>([]);
  const [guideOpen, setGuideOpen] = useState(true);

  const cameraInputId = useId();
  const galleryInputId = useId();

  function revokePreview() {
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = null;
    }
  }

  useEffect(() => {
    return () => {
      revokePreview();
    };
  }, []);

  function clearInputs() {
    if (cameraRef.current) cameraRef.current.value = "";
    if (galleryRef.current) galleryRef.current.value = "";
  }

  function resetAll() {
    inspectTokenRef.current += 1;
    revokePreview();
    setFile(null);
    setPreviewUrl(null);
    setPreviewBroken(false);
    setClientError("");
    setWarnings([]);
    setGuideOpen(true);
    clearInputs();
  }

  async function handleSelect(event: ChangeEvent<HTMLInputElement>) {
    const picked = event.target.files?.[0];
    event.target.value = "";
    if (!picked) return;

    setClientError("");
    setWarnings([]);
    setPreviewBroken(false);

    if (!ALLOWED_TYPES.has(picked.type.toLowerCase())) {
      inspectTokenRef.current += 1;
      revokePreview();
      setFile(null);
      setPreviewUrl(null);
      setClientError("Gunakan foto JPEG, PNG, atau WebP.");
      return;
    }

    if (picked.size > MAX_PHOTO_BYTES) {
      inspectTokenRef.current += 1;
      revokePreview();
      setFile(null);
      setPreviewUrl(null);
      setClientError("Foto lebih dari 8 MB. Ambil ulang dengan resolusi lebih kecil.");
      return;
    }

    revokePreview();
    const url = URL.createObjectURL(picked);
    objectUrlRef.current = url;
    setFile(picked);
    setPreviewUrl(url);
    setGuideOpen(false);

    const token = ++inspectTokenRef.current;
    const result = await inspectImage(url);
    if (inspectTokenRef.current !== token) return;
    setWarnings(result.warnings);
    setPreviewBroken(result.previewBroken);
  }

  async function handleSubmit() {
    if (!file || busy) return;
    try {
      await onSubmit(file);
      resetAll();
    } catch {
      // Galat API ditampilkan melalui prop `error` dari komponen pemanggil.
    }
  }

  const activeError = clientError || error;

  return (
    <div className="photo-capture">
      <input
        id={cameraInputId}
        ref={cameraRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        capture="environment"
        className="sr-only"
        disabled={busy}
        onChange={handleSelect}
        aria-label={`Ambil ${stageLabel} dengan kamera`}
      />
      <input
        id={galleryInputId}
        ref={galleryRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        className="sr-only"
        disabled={busy}
        onChange={handleSelect}
        aria-label={`Pilih ${stageLabel} dari galeri`}
      />

      <details
        className="photo-guide"
        open={guideOpen}
        onToggle={(event) => setGuideOpen(event.currentTarget.open)}
      >
        <summary className="photo-guide-summary">
          <span>Cara memotret mata ikan</span>
          <ChevronDown size={15} className="photo-guide-chevron" aria-hidden="true" />
        </summary>
        <ul className="photo-guide-list">
          {GUIDE_ITEMS.map(({ icon: Icon, text }) => (
            <li key={text} className="photo-guide-item">
              <span className="photo-guide-icon" aria-hidden="true">
                <Icon size={15} />
              </span>
              <span>{text}</span>
            </li>
          ))}
        </ul>
      </details>

      {!previewUrl ? (
        <div className="photo-capture-triggers">
          <button
            type="button"
            className="btn-pill-primary photo-capture-btn"
            disabled={busy}
            onClick={() => cameraRef.current?.click()}
          >
            <Camera size={19} aria-hidden="true" />
            <span>Ambil foto</span>
          </button>
          <button
            type="button"
            className="photo-gallery-link"
            disabled={busy}
            onClick={() => galleryRef.current?.click()}
          >
            <ImageIcon size={15} aria-hidden="true" />
            <span>Pilih dari galeri</span>
          </button>
        </div>
      ) : (
        <div className="photo-preview-card">
          <div className="photo-preview-stage">
            {previewBroken ? (
              <div className="photo-preview-fallback">
                <AlertTriangle size={22} aria-hidden="true" />
                <span>Pratinjau gambar tidak tersedia</span>
              </div>
            ) : (
              <div className="photo-preview-frame">
                {/* Blob preview URL from user-selected local file */}
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={previewUrl}
                  alt={`Pratinjau ${stageLabel}`}
                  className="photo-preview-img"
                />
                <svg
                  className="photo-guide-overlay"
                  viewBox="0 0 100 100"
                  preserveAspectRatio="xMidYMid meet"
                  aria-hidden="true"
                >
                  <circle
                    cx="50"
                    cy="50"
                    r="42"
                    fill="none"
                    stroke="rgba(11, 16, 22, 0.55)"
                    strokeWidth="2.4"
                  />
                  <circle
                    cx="50"
                    cy="50"
                    r="42"
                    fill="none"
                    stroke="#c6f37f"
                    strokeWidth="1.4"
                    strokeDasharray="3.5 2.5"
                  />
                </svg>
              </div>
            )}
          </div>

          <p className="photo-overlay-caption">Mata ikan harus berada di dalam lingkaran</p>

          {warnings.length > 0 && (
            <div className="note-box is-warning photo-warnings" role="status">
              <div className="photo-warnings-body">
                <span className="photo-warnings-icon" aria-hidden="true">
                  <AlertTriangle size={16} />
                </span>
                <div>
                  <b>Perhatian kualitas foto (tetap bisa dikirim)</b>
                  <ul>
                    {warnings.map((warning) => (
                      <li key={warning}>{warning}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          )}

          <div className="photo-preview-actions">
            <button
              type="button"
              className="btn-ghost photo-retake-btn"
              disabled={busy}
              onClick={resetAll}
            >
              <RotateCcw size={15} aria-hidden="true" />
              <span>Ulangi foto</span>
            </button>
            <button
              type="button"
              className="btn-pill-primary photo-submit-btn"
              disabled={busy}
              onClick={handleSubmit}
            >
              <Upload size={16} aria-hidden="true" />
              <span>{busy ? "Mengunggah..." : submitLabel}</span>
            </button>
          </div>
        </div>
      )}

      {activeError && (
        <div className="note-box is-error" role="alert">
          {activeError}
        </div>
      )}
    </div>
  );
}
