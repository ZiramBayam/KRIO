/**
 * Perhitungan kinetika umur simpan Arrhenius di sisi klien untuk pratinjau
 * parameter produk (PRD §13.1-13.2). Selaras dengan services/shelflife/kinetics.py.
 */

export const GAS_CONSTANT = 8.314;
export const KELVIN_OFFSET = 273.15;

export const DEFAULT_EA_J_PER_MOL = 60_000;
export const DEFAULT_EA_KJ = 60;
export const DEFAULT_T_REF_C = 0;
export const DEFAULT_T_REF_K = 273.15;
export const DEFAULT_SHELF_LIFE_H = 240;

export const EA_KJ_MIN = 10;
export const EA_KJ_MAX = 200;
export const T_REF_C_MIN = -20;
export const T_REF_C_MAX = 30;

export const PREVIEW_TEMPS_C = [0, 2, 4, 10, 15] as const;

function normalizeZero(value: number): number {
  return Object.is(value, -0) || value === 0 ? 0 : value;
}

/** Konversi Ea dari J/mol (API) ke kJ/mol (UI). */
export function eaToKj(eaJPerMol: number): number {
  return normalizeZero(Math.round((eaJPerMol / 1000) * 100) / 100);
}

/** Konversi Ea dari kJ/mol (UI) ke J/mol (API). */
export function kjToEa(eaKj: number): number {
  return Math.round(eaKj * 1000 * 100) / 100;
}

/** Konversi T_ref dari Kelvin (API) ke °C (UI), dibulatkan 2 desimal. */
export function tRefToC(tRefK: number): number {
  return normalizeZero(Math.round((tRefK - KELVIN_OFFSET) * 100) / 100);
}

/** Konversi suhu referensi dari °C (UI) ke Kelvin (API). */
export function cToTRefK(tRefC: number): number {
  return Math.round((tRefC + KELVIN_OFFSET) * 100) / 100;
}

/** Cek apakah Ea dan T_ref masih sama dengan nilai bawaan literatur ikan segar. */
export function isDefaultKinetics(eaJPerMol: number, tRefK: number): boolean {
  return (
    Math.abs(eaJPerMol - DEFAULT_EA_J_PER_MOL) < 0.5 &&
    Math.abs(tRefK - DEFAULT_T_REF_K) < 0.01
  );
}

/**
 * Faktor laju Arrhenius relatif terhadap T_ref:
 *   faktor = exp(-(Ea / R) * (1 / T - 1 / T_ref))
 */
export function arrheniusRateFactor(tempC: number, eaJPerMol: number, tRefK: number): number {
  const tK = tempC + KELVIN_OFFSET;
  return Math.exp(-(eaJPerMol / GAS_CONSTANT) * (1 / tK - 1 / tRefK));
}

export type ShelfLifePreviewRow = {
  tempC: number;
  factor: number;
  hours: number;
  days: number;
};

/**
 * Hitung pratinjau perkiraan umur simpan pada suhu tetap (°C)
 * untuk nilai referensi jam, Ea (kJ/mol), dan suhu referensi (°C).
 */
export function shelfLifePreview(
  shelfLifeRefH: number,
  eaKj: number,
  tRefC: number,
  tempsC: readonly number[] = PREVIEW_TEMPS_C,
): ShelfLifePreviewRow[] {
  if (
    !Number.isFinite(shelfLifeRefH) ||
    shelfLifeRefH <= 0 ||
    !Number.isFinite(eaKj) ||
    eaKj < EA_KJ_MIN ||
    eaKj > EA_KJ_MAX ||
    !Number.isFinite(tRefC) ||
    tRefC < T_REF_C_MIN ||
    tRefC > T_REF_C_MAX
  ) {
    return [];
  }
  const eaJ = kjToEa(eaKj);
  const tRefK = cToTRefK(tRefC);
  return tempsC.map((tempC) => {
    const factor = arrheniusRateFactor(tempC, eaJ, tRefK);
    const hours = shelfLifeRefH / factor;
    return {
      tempC,
      factor,
      hours,
      days: hours / 24,
    };
  });
}

/** Format angka pendek bergaya Indonesia tanpa nol desimal berlebih (mis. 60, 0, atau 2,5). */
export function formatCompactNumber(value: number, maxDecimals = 2): string {
  if (!Number.isFinite(value)) return "—";
  const rounded = normalizeZero(Number(value.toFixed(maxDecimals)));
  return String(rounded).replace(".", ",");
}
