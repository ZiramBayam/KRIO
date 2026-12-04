"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { clock, stamp } from "./format";

export type TimePreset = "1h" | "6h" | "24h" | "7d" | "custom";
export type ReadingBucket = "10s" | "1m" | "5m" | "1h";
export const READING_BUCKET_MS: Record<ReadingBucket, number> = {
  "10s": 10_000,
  "1m": 60_000,
  "5m": 300_000,
  "1h": 3_600_000,
};

export const MAX_RANGE_DAYS = 7;
export const MAX_RANGE_MS = MAX_RANGE_DAYS * 24 * 3600_000;
const PRESET_HOURS: Record<Exclude<TimePreset, "custom">, number> = {
  "1h": 1,
  "6h": 6,
  "24h": 24,
  "7d": 24 * 7,
};

/** Pilih bucket otomatis berdasarkan lebar rentang waktu (F1). */
export function bucketForSpan(spanMs: number): ReadingBucket {
  if (spanMs <= 20 * 60_000) return "10s";
  if (spanMs <= 2 * 3600_000) return "1m";
  if (spanMs <= 24 * 3600_000) return "5m";
  return "1h";
}

/** Validasi input rentang waktu bebas (maksimal 7 hari, tidak melewati sekarang). */
export function validateCustomRange(
  fromMs: number | null,
  toMs: number | null,
  nowMs: number = Date.now(),
): string | null {
  if (fromMs == null || toMs == null || !Number.isFinite(fromMs) || !Number.isFinite(toMs)) {
    return "Pilih waktu awal dan akhir terlebih dahulu.";
  }
  if (fromMs >= toMs) {
    return "Waktu awal harus lebih awal dari waktu akhir.";
  }
  if (toMs > nowMs + 60_000) {
    return "Waktu akhir tidak boleh melewati waktu sekarang.";
  }
  if (toMs - fromMs > MAX_RANGE_MS) {
    return "Rentang maksimal 7 hari.";
  }
  return null;
}

/** Format Date menjadi nilai `YYYY-MM-DDTHH:mm` pada zona waktu lokal untuk `<input type="datetime-local">`. */
export function toDateTimeLocalValue(ms: number): string {
  const d = new Date(ms);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** Label zona waktu singkat lokal (mis. WIB, WITA, WIT, atau GMT+7). */
export function localTimeZoneLabel(date: Date = new Date()): string {
  try {
    const parts = new Intl.DateTimeFormat("id-ID", { timeZoneName: "short" }).formatToParts(date);
    const tz = parts.find((part) => part.type === "timeZoneName")?.value;
    if (tz) return tz;
  } catch {
    // fallback below
  }
  const offsetMin = -date.getTimezoneOffset();
  if (offsetMin === 420) return "WIB";
  if (offsetMin === 480) return "WITA";
  if (offsetMin === 540) return "WIT";
  const sign = offsetMin >= 0 ? "+" : "-";
  const hours = Math.floor(Math.abs(offsetMin) / 60);
  return `UTC${sign}${hours}`;
}

/** Format label sumbu X yang adaptif terhadap lebar rentang waktu. */
export function formatAxisTick(xMs: number, spanMs: number): string {
  if (spanMs <= 24 * 3600_000) {
    return clock(new Date(xMs)).slice(0, 5);
  }
  return stamp(new Date(xMs));
}

export type TimeRangeBounds = {
  minMs?: number | null;
  maxMs?: number | null;
};

export function clampRange(
  fromMs: number,
  toMs: number,
  bounds?: TimeRangeBounds,
): [number, number] {
  const maxBound = bounds?.maxMs ?? null;
  const minBound = bounds?.minMs ?? null;
  let end = maxBound != null ? Math.min(toMs, maxBound) : toMs;
  let start = minBound != null ? Math.max(fromMs, minBound) : fromMs;
  if (end - start > MAX_RANGE_MS) {
    start = end - MAX_RANGE_MS;
  }
  if (start >= end) {
    if (minBound != null && maxBound != null && maxBound > minBound) {
      start = minBound;
      end = maxBound;
    } else {
      start = end - 60_000;
    }
  }
  return [start, end];
}

export function useTimeRange(
  initialPreset: Exclude<TimePreset, "custom"> = "1h",
  bounds?: TimeRangeBounds,
) {
  const [preset, setPresetState] = useState<TimePreset>(initialPreset);
  const [customFrom, setCustomFrom] = useState<string>(() =>
    toDateTimeLocalValue(Date.now() - 24 * 3600_000),
  );
  const [customTo, setCustomTo] = useState<string>(() => toDateTimeLocalValue(Date.now()));
  const [customRange, setCustomRange] = useState<[number, number] | null>(null);
  const [customError, setCustomError] = useState<string>("");
  const [zoomRange, setZoomRange] = useState<[number, number] | null>(null);
  const [debouncedZoom, setDebouncedZoom] = useState<[number, number] | null>(null);
  const [anchorNow, setAnchorNow] = useState<number>(() => Date.now());

  const minBound = bounds?.minMs ?? null;
  const maxBound = bounds?.maxMs ?? null;

  // Debounce zoom fetches by 300ms so dragging/stepping feels smooth without spamming the API.
  useEffect(() => {
    if (zoomRange === null) {
      setDebouncedZoom(null);
      return;
    }
    const timer = window.setTimeout(() => {
      setDebouncedZoom(zoomRange);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [zoomRange]);

  const setPreset = useCallback(
    (next: TimePreset) => {
      const now = Date.now();
      setAnchorNow(now);
      setPresetState(next);
      setZoomRange(null);
      setDebouncedZoom(null);
      setCustomError("");
      if (next === "custom") {
        const end = maxBound ?? now;
        const start = Math.max(minBound ?? end - 24 * 3600_000, end - 24 * 3600_000);
        setCustomFrom(toDateTimeLocalValue(start));
        setCustomTo(toDateTimeLocalValue(end));
        if (!customRange) {
          setCustomRange(clampRange(start, end, { minMs: minBound, maxMs: maxBound }));
        }
      }
    },
    [customRange, maxBound, minBound],
  );

  const applyCustom = useCallback(
    (fromStr: string, toStr: string): boolean => {
      const fromMs = fromStr ? Date.parse(fromStr) : Number.NaN;
      const toMs = toStr ? Date.parse(toStr) : Number.NaN;
      const err = validateCustomRange(
        Number.isFinite(fromMs) ? fromMs : null,
        Number.isFinite(toMs) ? toMs : null,
        Date.now(),
      );
      if (err) {
        setCustomError(err);
        return false;
      }
      setCustomError("");
      setCustomFrom(fromStr);
      setCustomTo(toStr);
      setPresetState("custom");
      setZoomRange(null);
      setDebouncedZoom(null);
      setCustomRange(clampRange(fromMs, toMs, { minMs: minBound, maxMs: maxBound }));
      return true;
    },
    [maxBound, minBound],
  );

  const setZoom = useCallback(
    (next: [number, number] | null) => {
      if (next === null) {
        setZoomRange(null);
        setDebouncedZoom(null);
        return;
      }
      const [a, b] = next[0] <= next[1] ? next : [next[1], next[0]];
      const clamped = clampRange(a, b, { minMs: minBound, maxMs: maxBound });
      setZoomRange(clamped);
    },
    [maxBound, minBound],
  );

  const baseRange = useMemo<[number, number]>(() => {
    if (preset === "custom" && customRange) {
      return clampRange(customRange[0], customRange[1], { minMs: minBound, maxMs: maxBound });
    }
    const hours = preset === "custom" ? 24 : PRESET_HOURS[preset];
    const end = maxBound ?? anchorNow;
    const start = end - hours * 3600_000;
    return clampRange(start, end, { minMs: minBound, maxMs: maxBound });
  }, [preset, customRange, anchorNow, minBound, maxBound]);

  // Display range updates immediately; query range uses 300ms-debounced zoom.
  const displayRange = zoomRange ?? baseRange;
  const queryRange = debouncedZoom ?? baseRange;
  const spanMs = Math.max(60_000, queryRange[1] - queryRange[0]);
  const bucket = bucketForSpan(spanMs);
  const isZoomed = zoomRange !== null;
  const zoomPending =
    zoomRange !== null &&
    (debouncedZoom === null ||
      debouncedZoom[0] !== zoomRange[0] ||
      debouncedZoom[1] !== zoomRange[1]);

  /** Compute fresh [from, to] on poll ticks: follows live clock unless custom or zoomed or ended. */
  const resolveQueryWindow = useCallback((): {
    fromMs: number;
    toMs: number;
    bucket: ReadingBucket;
  } => {
    if (debouncedZoom) {
      const span = Math.max(60_000, debouncedZoom[1] - debouncedZoom[0]);
      return { fromMs: debouncedZoom[0], toMs: debouncedZoom[1], bucket: bucketForSpan(span) };
    }
    if (preset === "custom" && customRange) {
      const [s, e] = clampRange(customRange[0], customRange[1], { minMs: minBound, maxMs: maxBound });
      return { fromMs: s, toMs: e, bucket: bucketForSpan(Math.max(60_000, e - s)) };
    }
    const hours = preset === "custom" ? 24 : PRESET_HOURS[preset];
    const end = maxBound ?? Date.now();
    const [s, e] = clampRange(end - hours * 3600_000, end, { minMs: minBound, maxMs: maxBound });
    return { fromMs: s, toMs: e, bucket: bucketForSpan(Math.max(60_000, e - s)) };
  }, [debouncedZoom, preset, customRange, minBound, maxBound]);

  return {
    preset,
    setPreset,
    customFrom,
    setCustomFrom,
    customTo,
    setCustomTo,
    customError,
    applyCustom,
    zoomRange,
    setZoom,
    isZoomed,
    zoomPending,
    baseRange,
    displayRange,
    queryRange,
    spanMs,
    bucket,
    resolveQueryWindow,
    queryKey: `${preset}:${queryRange[0]}:${queryRange[1]}:${bucket}`,
  };
}

export type TimeRangeState = ReturnType<typeof useTimeRange>;
