import { ApiError, type QualityCheck, type ShelfLife } from "./api";

export type FreshnessTone = "safe" | "warning" | "critical" | "neutral";

export const FRESHNESS_MODE = "binary";

export const DISCREPANCY = {
  visualBadMinRemainingPct: 75,
  visualGoodMaxRemainingPct: 40,
} as const;

export type FreshnessDescription = {
  mode: "off" | typeof FRESHNESS_MODE;
  label: string;
  tone: FreshnessTone;
  confidencePct: number | null;
  low: boolean;
};

export type FreshnessComparison = {
  beforeLabel: string;
  afterLabel: string;
  tone: FreshnessTone;
  summary: string;
};

export type DiscrepancyNotice = {
  kind: "visual_worse" | "visual_better" | "low_confidence";
  tone: "warning" | "info";
  title: string;
  message: string;
};

export function describeFreshness(
  check: QualityCheck,
): FreshnessDescription {
  if (!check.freshness_class) {
    return {
      mode: "off",
      label: "Belum aktif",
      tone: "neutral",
      confidencePct: null,
      low: false,
    };
  }

  const confidencePct =
    typeof check.confidence === "number" && Number.isFinite(check.confidence)
      ? Math.max(0, Math.min(100, Math.round(check.confidence * 100)))
      : null;
  const low = check.low_confidence === true;
  const normalized = check.freshness_class.toLowerCase();

  if (normalized === "tidak_segar") {
    return {
      mode: FRESHNESS_MODE,
      label: "Tidak segar",
      tone: "critical",
      confidencePct,
      low,
    };
  }

  if (normalized === "segar" || normalized === "sangat_segar") {
    return {
      mode: FRESHNESS_MODE,
      label: "Segar",
      tone: "safe",
      confidencePct,
      low,
    };
  }

  return {
    mode: FRESHNESS_MODE,
    label: "Belum diketahui",
    tone: "neutral",
    confidencePct,
    low,
  };
}

function classRank(freshnessClass: string | null): number | null {
  if (!freshnessClass) return null;
  const normalized = freshnessClass.toLowerCase();
  if (normalized === "tidak_segar") return 0;
  if (normalized === "segar" || normalized === "sangat_segar") return 1;
  return null;
}

export function compareFreshness(
  before: QualityCheck,
  after: QualityCheck,
): FreshnessComparison | null {
  const beforeDesc = describeFreshness(before);
  const afterDesc = describeFreshness(after);
  if (beforeDesc.mode === "off" || afterDesc.mode === "off") return null;

  const beforeRank = classRank(before.freshness_class);
  const afterRank = classRank(after.freshness_class);

  if (beforeRank === null || afterRank === null) {
    return {
      beforeLabel: beforeDesc.label,
      afterLabel: afterDesc.label,
      tone: "neutral",
      summary: "Perbandingan perubahan kelas kesegaran sebelum dan sesudah pengiriman.",
    };
  }

  const delta = afterRank - beforeRank;
  if (delta < 0) {
    return {
      beforeLabel: beforeDesc.label,
      afterLabel: afterDesc.label,
      tone: "critical",
      summary: "Kondisi visual memburuk menjadi tidak segar saat tiba.",
    };
  }

  if (delta === 0) {
    return {
      beforeLabel: beforeDesc.label,
      afterLabel: afterDesc.label,
      tone: afterRank === 0 ? "critical" : "safe",
      summary:
        afterRank === 0
          ? "Kedua foto menunjukkan indikasi tidak segar."
          : "Kondisi visual tetap terjaga dari awal hingga tiba.",
    };
  }

  return {
    beforeLabel: beforeDesc.label,
    afterLabel: afterDesc.label,
    tone: "safe",
    summary: "Foto sesudah tampak lebih segar. Periksa kesamaan cahaya dan fokus kedua foto.",
  };
}

export function checkDiscrepancy(
  after: QualityCheck | undefined,
  shelfLife: ShelfLife | null | undefined,
): DiscrepancyNotice | null {
  if (!after) return null;
  const desc = describeFreshness(after);
  if (desc.mode === "off") return null;

  if (desc.low) {
    return {
      kind: "low_confidence",
      tone: "info",
      title: "Belum dibandingkan dengan estimasi suhu",
      message: "Hasil visual berkeyakinan rendah, belum dibandingkan dengan estimasi suhu.",
    };
  }

  const remaining = shelfLife?.remaining_pct;
  if (typeof remaining !== "number" || !Number.isFinite(remaining)) return null;

  const normalized = after.freshness_class?.toLowerCase();
  if (normalized === "tidak_segar" && remaining >= DISCREPANCY.visualBadMinRemainingPct) {
    return {
      kind: "visual_worse",
      tone: "warning",
      title: "Hasil visual berbeda dengan estimasi suhu",
      message:
        "Hasil visual tidak sejalan dengan estimasi suhu. Suhu tampak terjaga, tetapi foto menunjukkan ikan kurang segar. Kedua angka ditampilkan apa adanya, jadi periksa ikan secara langsung.",
    };
  }

  if (
    (normalized === "segar" || normalized === "sangat_segar") &&
    remaining < DISCREPANCY.visualGoodMaxRemainingPct
  ) {
    return {
      kind: "visual_better",
      tone: "warning",
      title: "Hasil visual berbeda dengan estimasi suhu",
      message:
        "Estimasi suhu menunjukkan umur simpan tinggal sedikit, tetapi foto tampak segar. Kedua angka ditampilkan apa adanya, jadi periksa ikan secara langsung.",
    };
  }

  return null;
}

export function photoUploadErrorMessage(
  failure: unknown,
  context: "shipment" | "courier",
): string {
  if (failure instanceof ApiError) {
    if (failure.status === 0) return "Koneksi terputus. Coba lagi.";
    if (failure.status === 413) {
      return "Foto lebih dari 8 MB atau resolusi terlalu besar (maks 20 megapiksel).";
    }
    if (failure.status === 415 || failure.status === 422) {
      return "Berkas bukan foto yang valid. Coba ambil ulang.";
    }
    if (failure.status === 404) {
      return context === "courier"
        ? "Tautan sudah dipakai atau kedaluwarsa. Minta tautan baru."
        : "Pengiriman tidak ditemukan.";
    }
    if (failure.status === 409) {
      return "Pengiriman tidak aktif, foto sebelum pengiriman hanya bisa diunggah saat pengiriman aktif.";
    }
    return failure.message || "Foto belum dapat disimpan. Coba lagi.";
  }
  if (failure instanceof Error && failure.message) return failure.message;
  return "Foto belum dapat disimpan. Coba lagi.";
}
