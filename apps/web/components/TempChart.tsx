"use client";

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

type Point = { x: number; temp_c: number | null; buffered?: boolean; f30?: number | null; f60?: number | null };
const SERIES: Record<string, string> = {
  temp_c: "Suhu terukur",
  f30: "Prediksi 30 menit",
  f60: "Prediksi 60 menit",
};

export function TempChart({
  points,
  min,
  max,
  xLabel,
  formatX,
  height = 280,
  domainX,
  gaps,
}: {
  points: Point[];
  min: number | null;
  max: number | null;
  xLabel: string;
  formatX: (x: number) => string;
  height?: number;
  domainX?: [number, number];
  gaps?: Array<[number, number]>;
}) {
  const chartData =
    gaps && gaps.length > 0
      ? [
          ...points,
          ...gaps
            .filter(([x1, x2]) => !points.some((p) => p.temp_c == null && p.x > x1 && p.x < x2))
            .map(([x1, x2]): Point => ({ x: (x1 + x2) / 2, temp_c: null })),
        ].sort((a, b) => a.x - b.x)
      : points;
  const temps = points.flatMap((p) => [p.temp_c, p.f30, p.f60].filter((v): v is number => v != null));
  const hasForecast = points.some((p) => p.f30 != null || p.f60 != null);
  const synchronized = points.filter((point) => point.buffered && point.temp_c != null);
  const low = Math.floor(Math.min(...temps, min ?? 0, 0) - 1);
  const high = Math.ceil(Math.max(...temps, max ?? 4, 4) + 1);

  return (
    <div style={{ width: "100%" }} role="img" aria-label={`Grafik suhu terhadap ${xLabel}`}>
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={chartData} margin={{ top: 14, right: 20, bottom: 6, left: 4 }}>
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
          {gaps?.map(([x1, x2]) => (
            <ReferenceArea
              key={`gap-${x1}-${x2}`}
              x1={x1}
              x2={x2}
              fill="var(--color-offline)"
              fillOpacity={0.18}
              ifOverflow="hidden"
              label={{
                value: "Tidak ada data",
                position: "insideTop",
                fill: "var(--ink-secondary)",
                fontSize: 11,
                fontWeight: 600,
              }}
            />
          ))}
          <XAxis
            dataKey="x"
            type="number"
            domain={domainX ?? ["dataMin", "dataMax"]}
            tickFormatter={formatX}
            stroke="var(--border-strong)"
            tick={{ fill: "var(--ink-secondary)", fontSize: 12 }}
            tickLine={false}
            tickMargin={8}
          />
          <YAxis
            domain={[low, high]}
            stroke="var(--border-strong)"
            tick={{ fill: "var(--ink-secondary)", fontSize: 12 }}
            tickLine={false}
            axisLine={false}
            unit=" °C"
            width={58}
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
            formatter={(v, name) => [`${Number(v).toFixed(2).replace(".", ",")} °C`, SERIES[String(name)] ?? "Suhu"]}
            labelFormatter={(x) => formatX(Number(x))}
            contentStyle={{
              borderRadius: 12,
              backgroundColor: "var(--surface-1)",
              border: "1px solid var(--border-strong)",
              boxShadow: "var(--shadow-soft)",
              color: "var(--ink-primary)",
              fontWeight: 600,
              fontSize: 12.5,
            }}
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
      {synchronized.length > 0 && (
        <p className="muted" style={{ fontSize: 12, marginTop: 8 }}>
          Titik berbingkai menandai data yang disinkronkan setelah koneksi pulih.
        </p>
      )}
    </div>
  );
}
