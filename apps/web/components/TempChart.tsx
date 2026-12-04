"use client";

import { RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import { useEffect, useId, useMemo, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Reading } from "@/lib/api";
import { READING_BUCKET_MS, type ReadingBucket } from "@/lib/useTimeRange";
import { numId, stamp } from "@/lib/format";

export type ChartPoint = {
  x: number;
  temp_c: number | null;
  buffered?: boolean;
  f30?: number | null;
  f60?: number | null;
};

const SERIES: Record<string, string> = {
  temp_c: "Suhu terukur",
  f30: "Prediksi 30 menit",
  f60: "Prediksi 60 menit",
};

type TooltipPayloadItem = {
  dataKey?: string | number;
  name?: string;
  value?: number | string | null;
  color?: string;
  payload?: ChartPoint;
};

function ChartTooltip({
  active,
  payload,
  label,
  formatTime,
}: {
  active?: boolean;
  payload?: TooltipPayloadItem[];
  label?: number | string;
  formatTime: (x: number) => string;
}) {
  if (!active || !payload?.length) return null;
  const xVal = Number(label);
  const point = payload[0]?.payload;
  const rows = payload.filter((item) => item.value != null && Number.isFinite(Number(item.value)));
  if (rows.length === 0) return null;

  return (
    <div className="temp-chart-tooltip">
      <div className="temp-chart-tooltip-time">
        {Number.isFinite(xVal) ? formatTime(xVal) : String(label ?? "")}
      </div>
      <div className="temp-chart-tooltip-rows">
        {rows.map((item) => {
          const key = String(item.dataKey ?? item.name ?? "");
          return (
            <div key={key} className="temp-chart-tooltip-row">
              <span className="temp-chart-tooltip-key">
                <i style={{ background: item.color ?? "var(--color-primary)" }} />
                {SERIES[key] ?? "Suhu"}
              </span>
              <strong className="num">{numId(Number(item.value), 2)} °C</strong>
            </div>
          );
        })}
      </div>
      {point?.buffered && (
        <div className="temp-chart-tooltip-buffered">
          Data disinkronkan setelah koneksi pulih
        </div>
      )}
    </div>
  );
}

/** Hitung segmen berturutan titik buffered untuk pita sinkronisasi di dasar plot. */
export function findBufferedBands(points: ChartPoint[]): Array<[number, number]> {
  const measured = points.filter((p) => p.temp_c != null);
  const bands: Array<[number, number]> = [];
  let start: number | null = null;
  let prev: number | null = null;

  for (const p of measured) {
    if (p.buffered) {
      if (start === null) start = p.x;
      prev = p.x;
    } else if (start !== null && prev !== null) {
      if (prev > start) bands.push([start, prev]);
      start = null;
      prev = null;
    }
  }
  if (start !== null && prev !== null && prev > start) {
    bands.push([start, prev]);
  }
  return bands;
}

export function findSimulatedRanges(readings: Reading[], bucket: ReadingBucket): Array<[number, number]> {
  const ranges: Array<[number, number]> = [];
  const width = READING_BUCKET_MS[bucket];
  for (const reading of readings) {
    if (!reading.simulated) continue;
    const start = Date.parse(reading.ts);
    const end = start + width;
    const previous = ranges.at(-1);
    if (previous && start <= previous[1]) {
      previous[1] = Math.max(previous[1], end);
    } else {
      ranges.push([start, end]);
    }
  }
  return ranges;
}

export function TempChart({
  points,
  min,
  max,
  xLabel,
  formatX,
  height = 280,
  domainX,
  fullDomainX,
  gaps,
  simulatedRanges,
  zoomable = false,
  isZoomed = false,
  loading = false,
  onZoom,
  tzLabel,
  formatTooltipTime,
}: {
  points: ChartPoint[];
  min: number | null;
  max: number | null;
  xLabel: string;
  formatX: (x: number) => string;
  height?: number;
  domainX?: [number, number];
  fullDomainX?: [number, number];
  gaps?: Array<[number, number]>;
  simulatedRanges?: Array<[number, number]>;
  zoomable?: boolean;
  isZoomed?: boolean;
  loading?: boolean;
  onZoom?: (range: [number, number] | null) => void;
  tzLabel?: string;
  formatTooltipTime?: (x: number) => string;
}) {
  const simulationPattern = useId();
  const [finePointer, setFinePointer] = useState(false);
  const [narrow, setNarrow] = useState(false);
  const [dragStart, setDragStart] = useState<number | null>(null);
  const [dragEnd, setDragEnd] = useState<number | null>(null);

  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const fineMq = window.matchMedia("(pointer: fine)");
    const narrowMq = window.matchMedia("(max-width: 480px)");
    const sync = () => {
      setFinePointer(fineMq.matches);
      setNarrow(narrowMq.matches);
    };
    sync();
    fineMq.addEventListener?.("change", sync);
    narrowMq.addEventListener?.("change", sync);
    return () => {
      fineMq.removeEventListener?.("change", sync);
      narrowMq.removeEventListener?.("change", sync);
    };
  }, []);

  const chartData = useMemo(() => {
    if (!gaps || gaps.length === 0) return points;
    return [
      ...points,
      ...gaps
        .filter(([x1, x2]) => !points.some((p) => p.temp_c == null && p.x > x1 && p.x < x2))
        .map(([x1, x2]): ChartPoint => ({ x: (x1 + x2) / 2, temp_c: null })),
    ].sort((a, b) => a.x - b.x);
  }, [points, gaps]);

  const temps = points.flatMap((p) =>
    [p.temp_c, p.f30, p.f60].filter((v): v is number => v != null),
  );
  const hasForecast = points.some((p) => p.f30 != null || p.f60 != null);
  const synchronized = useMemo(
    () => points.filter((point) => point.buffered && point.temp_c != null),
    [points],
  );
  const bufferedBands = useMemo(() => findBufferedBands(points), [points]);

  const low = Math.floor(Math.min(...temps, min ?? 0, 0) - 1);
  const high = Math.ceil(Math.max(...temps, max ?? 4, 4) + 1);
  const bandHeight = Math.max(0.25, (high - low) * 0.045);

  const currentDomain = useMemo<[number, number] | null>(() => {
    if (domainX) return domainX;
    if (fullDomainX) return fullDomainX;
    if (points.length < 2) return null;
    const xs = points.map((p) => p.x);
    return [Math.min(...xs), Math.max(...xs)];
  }, [domainX, fullDomainX, points]);

  const simulatedSegments = (simulatedRanges ?? [])
    .map(([x1, x2]) => [
      Math.max(x1, currentDomain?.[0] ?? x1), Math.min(x2, currentDomain?.[1] ?? x2),
    ])
    .filter(([x1, x2]) => x2 > x1);

  const gapSegments = useMemo(() => {
    if (!gaps || gaps.length === 0) return [];
    const domMin = currentDomain ? currentDomain[0] : Math.min(...gaps.map((g) => g[0]));
    const domMax = currentDomain ? currentDomain[1] : Math.max(...gaps.map((g) => g[1]));
    const totalSpan = Math.max(1, domMax - domMin);

    // Clip gaps to the active domain and drop zero-width items
    const clipped = gaps
      .map(([x1, x2]) => [Math.max(x1, domMin), Math.min(x2, domMax)] as [number, number])
      .filter(([x1, x2]) => x2 > x1)
      .sort((a, b) => a[0] - b[0]);

    // Merge gaps separated by less than 0.6% of the chart width so 7-day shading stays crisp
    const merged: Array<[number, number]> = [];
    const mergeEps = totalSpan * 0.006;
    for (const seg of clipped) {
      const prev = merged[merged.length - 1];
      if (prev && seg[0] - prev[1] <= mergeEps) {
        prev[1] = Math.max(prev[1], seg[1]);
      } else {
        merged.push([seg[0], seg[1]]);
      }
    }

    // Only label gaps wide enough to fit "Tidak ada data" cleanly without colliding with neighbors
    const minLabelRatio = narrow ? 0.28 : 0.16;
    const minCenterStep = totalSpan * (narrow ? 0.34 : 0.2);
    let lastLabeledCenter = -Infinity;

    return merged.map(([x1, x2]) => {
      const widthRatio = (x2 - x1) / totalSpan;
      const center = (x1 + x2) / 2;
      const showLabel = widthRatio >= minLabelRatio && center - lastLabeledCenter >= minCenterStep;
      if (showLabel) lastLabeledCenter = center;
      return { x1, x2, showLabel };
    });
  }, [gaps, currentDomain, narrow]);

  const canDragZoom = zoomable && Boolean(onZoom) && finePointer;

  function stepZoom(factor: number) {
    if (!onZoom || !currentDomain) return;
    const [curStart, curEnd] = currentDomain;
    const span = curEnd - curStart;
    if (span <= 0) return;
    const center = (curStart + curEnd) / 2;
    const nextSpan = Math.max(5 * 60_000, span * factor);

    if (factor > 1 && fullDomainX) {
      const fullSpan = fullDomainX[1] - fullDomainX[0];
      if (nextSpan >= fullSpan * 0.95) {
        onZoom(null);
        return;
      }
    }

    let nextStart = Math.round(center - nextSpan / 2);
    let nextEnd = Math.round(center + nextSpan / 2);
    if (fullDomainX) {
      if (nextStart < fullDomainX[0]) {
        nextEnd = Math.min(fullDomainX[1], nextEnd + (fullDomainX[0] - nextStart));
        nextStart = fullDomainX[0];
      }
      if (nextEnd > fullDomainX[1]) {
        nextStart = Math.max(fullDomainX[0], nextStart - (nextEnd - fullDomainX[1]));
        nextEnd = fullDomainX[1];
      }
    }
    onZoom([nextStart, nextEnd]);
  }

  function handleMouseDown(state: { activeLabel?: string | number }) {
    if (!canDragZoom) return;
    const x = Number(state?.activeLabel);
    if (!Number.isFinite(x)) return;
    setDragStart(x);
    setDragEnd(x);
  }

  function handleMouseMove(state: { activeLabel?: string | number }) {
    if (!canDragZoom || dragStart === null) return;
    const x = Number(state?.activeLabel);
    if (!Number.isFinite(x)) return;
    setDragEnd(x);
  }

  function finishDrag() {
    if (!canDragZoom || dragStart === null || dragEnd === null) {
      setDragStart(null);
      setDragEnd(null);
      return;
    }
    const left = Math.min(dragStart, dragEnd);
    const right = Math.max(dragStart, dragEnd);
    setDragStart(null);
    setDragEnd(null);

    const span = currentDomain ? currentDomain[1] - currentDomain[0] : 0;
    const minSelect = Math.max(60_000, span * 0.02);
    if (right - left >= minSelect && onZoom) {
      onZoom([left, right]);
    }
  }

  const tooltipFormatter = (x: number) => {
    if (formatTooltipTime) return formatTooltipTime(x);
    if (x > 100_000_000_000) return stamp(new Date(x));
    return formatX(x);
  };

  return (
    <div
      className={`temp-chart-wrap${canDragZoom ? " is-drag-zoom" : ""}`}
      role="img"
      aria-label={`Grafik suhu terhadap ${xLabel}`}
    >
      {zoomable && onZoom && (
        <div className="temp-chart-toolbar">
          <div className="temp-chart-zoom-controls">
            <button
              type="button"
              className="btn-ghost is-sm temp-zoom-btn"
              onClick={() => stepZoom(0.5)}
              disabled={!currentDomain || currentDomain[1] - currentDomain[0] <= 5 * 60_000}
              aria-label="Perbesar grafik"
            >
              <ZoomIn size={14} aria-hidden="true" />
              <span>Perbesar</span>
            </button>
            <button
              type="button"
              className="btn-ghost is-sm temp-zoom-btn"
              onClick={() => stepZoom(2)}
              disabled={!isZoomed}
              aria-label="Perkecil grafik"
            >
              <ZoomOut size={14} aria-hidden="true" />
              <span>Perkecil</span>
            </button>
            {isZoomed && (
              <button
                type="button"
                className="btn-ghost is-sm temp-zoom-btn is-reset"
                onClick={() => onZoom(null)}
              >
                <RotateCcw size={13} aria-hidden="true" />
                <span>Reset zoom</span>
              </button>
            )}
          </div>
          {canDragZoom && (
            <span className="temp-chart-hint muted">
              Seret area grafik untuk memperbesar rentang
            </span>
          )}
        </div>
      )}

      <div className="temp-chart-stage" style={{ height }}>
        {loading && (
          <div
            className="temp-chart-loading"
            role="progressbar"
            aria-label="Memuat data grafik"
            aria-valuetext="Memuat"
          />
        )}
        <ResponsiveContainer width="100%" height={height}>
          <LineChart
            data={chartData}
            margin={{ top: 14, right: narrow ? 10 : 20, bottom: narrow ? 14 : 6, left: narrow ? 0 : 4 }}
            onMouseDown={canDragZoom ? handleMouseDown : undefined}
            onMouseMove={canDragZoom ? handleMouseMove : undefined}
            onMouseUp={canDragZoom ? finishDrag : undefined}
            onMouseLeave={canDragZoom && dragStart !== null ? finishDrag : undefined}
          >
            <CartesianGrid stroke="var(--border-subtle)" strokeDasharray="3 3" vertical={false} />
            {min != null && max != null && (
              <ReferenceArea
                y1={min}
                y2={max}
                fill="var(--color-safe)"
                fillOpacity={0.09}
                ifOverflow="hidden"
              />
            )}
            {gapSegments.map(({ x1, x2, showLabel }) => (
              <ReferenceArea
                key={`gap-${x1}-${x2}`}
                x1={x1}
                x2={x2}
                fill="var(--color-offline)"
                fillOpacity={0.16}
                ifOverflow="hidden"
                label={
                  showLabel
                    ? {
                        value: "Tidak ada data",
                        position: "insideTop",
                        fill: "var(--ink-secondary)",
                        fontSize: 11,
                        fontWeight: 600,
                      }
                    : undefined
                }
              />
            ))}
            {simulatedSegments.length > 0 && (
              <defs>
                <pattern id={simulationPattern} width="7" height="7" patternUnits="userSpaceOnUse">
                  <rect width="7" height="7" fill="var(--color-primary)" fillOpacity={0.1} />
                  <path d="M-1 1 L1 -1 M0 7 L7 0 M6 8 L8 6" stroke="var(--color-primary)" strokeOpacity={0.45} />
                </pattern>
              </defs>
            )}
            {simulatedSegments.map(([x1, x2]) => (
              <ReferenceArea
                key={`sim-${x1}-${x2}`}
                x1={x1}
                x2={x2}
                fill={`url(#${simulationPattern})`}
                fillOpacity={1}
                ifOverflow="hidden"
              />
            ))}
            {bufferedBands.map(([x1, x2]) => (
              <ReferenceArea
                key={`sync-band-${x1}-${x2}`}
                x1={x1}
                x2={x2}
                y1={low}
                y2={low + bandHeight}
                fill="var(--color-accent)"
                fillOpacity={0.5}
                stroke="var(--color-accent)"
                strokeOpacity={0.75}
                ifOverflow="hidden"
              />
            ))}
            {dragStart !== null && dragEnd !== null && dragStart !== dragEnd && (
              <ReferenceArea
                x1={Math.min(dragStart, dragEnd)}
                x2={Math.max(dragStart, dragEnd)}
                fill="var(--color-accent)"
                fillOpacity={0.22}
                stroke="var(--color-accent)"
                strokeOpacity={0.8}
                ifOverflow="hidden"
              />
            )}
            <XAxis
              dataKey="x"
              type="number"
              domain={domainX ?? ["dataMin", "dataMax"]}
              tickFormatter={formatX}
              tickCount={narrow ? 4 : 6}
              minTickGap={narrow ? 28 : 22}
              stroke="var(--border-strong)"
              tick={{ fill: "var(--ink-secondary)", fontSize: narrow ? 11 : 12 }}
              tickLine={false}
              tickMargin={8}
            />
            <YAxis
              domain={[low, high]}
              stroke="var(--border-strong)"
              tick={{ fill: "var(--ink-secondary)", fontSize: narrow ? 11 : 12 }}
              tickLine={false}
              axisLine={false}
              unit=" °C"
              width={narrow ? 48 : 58}
            />
            {max != null && (
              <ReferenceLine
                y={max}
                stroke="var(--color-critical)"
                strokeDasharray="6 4"
                label={{
                  value: `Batas atas ${max} °C`,
                  position: "insideTopRight",
                  fill: "var(--color-critical)",
                  fontSize: 11.5,
                  fontWeight: 600,
                }}
              />
            )}
            {min != null && (
              <ReferenceLine
                y={min}
                stroke="var(--color-info)"
                strokeDasharray="6 4"
                label={{
                  value: `Batas bawah ${min} °C`,
                  position: "insideBottomRight",
                  fill: "var(--color-info)",
                  fontSize: 11.5,
                  fontWeight: 600,
                }}
              />
            )}
            <Tooltip
              content={<ChartTooltip formatTime={tooltipFormatter} />}
              isAnimationActive={false}
            />
            <Line
              type="monotone"
              dataKey="temp_c"
              stroke="var(--color-primary)"
              strokeWidth={2.6}
              dot={false}
              isAnimationActive={false}
            />
            {synchronized.map((point) => (
              <ReferenceDot
                key={point.x}
                x={point.x}
                y={point.temp_c!}
                r={4}
                fill="var(--color-surface)"
                stroke="var(--color-primary)"
                strokeWidth={2}
              />
            ))}
            {hasForecast && (
              <Line
                type="monotone"
                dataKey="f30"
                stroke="var(--color-warning)"
                strokeWidth={2}
                strokeDasharray="5 4"
                dot={false}
                connectNulls
                isAnimationActive={false}
              />
            )}
            {hasForecast && (
              <Line
                type="monotone"
                dataKey="f60"
                stroke="var(--color-accent)"
                strokeWidth={2}
                strokeDasharray="2 4"
                dot={false}
                connectNulls
                isAnimationActive={false}
              />
            )}
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="temp-chart-footer">
        {tzLabel && (
          <span className="muted temp-chart-tz">Waktu lokal ({tzLabel})</span>
        )}
        {gapSegments.length > 0 && (
          <span className="muted temp-chart-sync-note">
            <i className="gap-band-swatch" aria-hidden="true" />
            Area abu-abu menandai jeda tanpa data.
          </span>
        )}
        {simulatedSegments.length > 0 && (
          <span className="muted temp-chart-sync-note">
            <i
              className="gap-band-swatch"
              style={{ background: "repeating-linear-gradient(135deg, var(--color-primary) 0 1px, transparent 1px 4px)" }}
              aria-hidden="true"
            />
            Data simulasi
          </span>
        )}
        {synchronized.length > 0 && (
          <span className="muted temp-chart-sync-note">
            <i className="sync-band-swatch" aria-hidden="true" />
            Pita bawah &amp; titik berbingkai menandai data yang disinkronkan setelah koneksi pulih.
          </span>
        )}
      </div>
    </div>
  );
}
