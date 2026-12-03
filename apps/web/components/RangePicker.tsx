"use client";

import { Calendar, Check } from "lucide-react";
import { type FormEvent, useId } from "react";
import type { TimePreset, TimeRangeState } from "@/lib/useTimeRange";

const PRESETS: ReadonlyArray<{ value: TimePreset; label: string }> = [
  { value: "1h", label: "1 jam" },
  { value: "6h", label: "6 jam" },
  { value: "24h", label: "24 jam" },
  { value: "7d", label: "7 hari" },
  { value: "custom", label: "Pilih waktu" },
];

export function RangePicker({
  range,
  ariaLabel = "Rentang waktu grafik",
}: {
  range: TimeRangeState;
  ariaLabel?: string;
}) {
  const fromId = useId();
  const toId = useId();

  function handleCustomSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    range.applyCustom(range.customFrom, range.customTo);
  }

  return (
    <div className="range-picker">
      <div className="range-picker-pills" role="group" aria-label={ariaLabel}>
        {PRESETS.map((opt) => {
          const active = range.preset === opt.value;
          return (
            <button
              key={opt.value}
              type="button"
              className={`range-pill${active ? " is-active" : ""}`}
              aria-pressed={active}
              onClick={() => range.setPreset(opt.value)}
            >
              {opt.value === "custom" && <Calendar size={13} aria-hidden="true" />}
              <span>{opt.label}</span>
            </button>
          );
        })}
      </div>

      {range.preset === "custom" && (
        <form className="range-custom-form" onSubmit={handleCustomSubmit} noValidate>
          <div className="range-custom-fields">
            <label className="field-group range-custom-field" htmlFor={fromId}>
              <span>Mulai</span>
              <input
                id={fromId}
                type="datetime-local"
                className="field-input num"
                value={range.customFrom}
                onChange={(e) => range.setCustomFrom(e.target.value)}
              />
            </label>
            <label className="field-group range-custom-field" htmlFor={toId}>
              <span>Sampai</span>
              <input
                id={toId}
                type="datetime-local"
                className="field-input num"
                value={range.customTo}
                onChange={(e) => range.setCustomTo(e.target.value)}
              />
            </label>
            <button type="submit" className="btn-pill-primary is-sm range-apply-btn">
              <Check size={14} aria-hidden="true" />
              <span>Terapkan</span>
            </button>
          </div>
          {range.customError && (
            <div className="note-box is-error range-custom-error" role="alert">
              {range.customError}
            </div>
          )}
        </form>
      )}
    </div>
  );
}
