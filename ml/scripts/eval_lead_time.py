#!/usr/bin/env python3
"""Replay raw Dataset A shipment 6 with the production forecasting interface."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median

import numpy as np
import pandas as pd

from ml.eda.dataset_a import MANUAL_CUTS, find_cold_chain_exit, read_sensor_file
from ml.forecast.baselines import newton_sensor
from ml.forecast.features import GRID_MINUTES, HORIZONS_MIN
from ml.forecast.predict import ForecastModel, MAX_AGE_MINUTES

ML = Path(__file__).resolve().parents[1]
RAW = ML / "data/raw/strawberry/Shipment 6 - Raw"
REPORT = ML / "reports/lead_time.md"
TOP_C = 4.0
WARNING_WINDOW = timedelta(minutes=max(HORIZONS_MIN))
FRESH = timedelta(minutes=MAX_AGE_MINUTES)
COOLDOWN = timedelta(minutes=30)
TREND_WINDOW = timedelta(minutes=15)
HYBRID_SLOPE_LIMIT_C_PER_MIN = 0.05
MINIMUM_LEAD_MIN = 30
SHARP_RISE_C_PER_15_MIN = 1.0


@dataclass
class Evaluation:
    leads: list[float] = field(default_factory=list)
    sharp_leads: list[float] = field(default_factory=list)
    false_alarms: int = 0
    stable_weeks: float = 0


def raw_shipment(path: Path) -> list[tuple[datetime, float]]:
    sensor = read_sensor_file(path)
    end = find_cold_chain_exit(sensor)
    if end is not None:
        sensor = sensor.iloc[:end]
    if path.stem in MANUAL_CUTS:
        sensor = sensor[sensor["timestamp"] < pd.Timestamp(MANUAL_CUTS[path.stem])]
    times = sensor["timestamp"].dt.tz_localize("UTC")
    return [(ts.to_pydatetime(), float(temp)) for ts, temp in zip(times, sensor["temp_c"])]


def rise_per_minute(history: list[tuple[datetime, float]]) -> float:
    now = history[-1][0]
    recent = [(ts, value) for ts, value in history if now - ts <= TREND_WINDOW]
    if len(recent) < 2:
        return 0.0
    minutes = [(ts - now).total_seconds() / 60 for ts, _ in recent]
    return float(np.polyfit(minutes, [value for _, value in recent], 1)[0])


def newton_predictions(history, ends_at, model):
    oldest = ends_at - timedelta(hours=2)
    timestamps = [ts for ts, _ in history]
    temperatures = []
    for n in range(0, 120 + GRID_MINUTES, GRID_MINUTES):
        at = oldest + timedelta(minutes=n)
        offset = bisect_right(timestamps, at) - 1
        temperatures.append(history[offset][1] if offset >= 0 and at - timestamps[offset] <= FRESH else np.nan)
    grid = pd.Series(temperatures, dtype=float)
    return [float(newton_sensor(grid, model.metadata["horizons"][str(h)]["newton_window_min"], h).iloc[-1])
            for h in HORIZONS_MIN]


def evaluate_sensor(readings, model, totals):
    times = [ts for ts, _ in readings]
    first = times[0]
    temperatures = [value for _, value in readings]
    crossings = []
    stable_weeks = 0.0
    latest_safe_start = None
    safe_starts = []
    for i, (now, value) in enumerate(readings):
        if i and now - times[i - 1] > FRESH:
            latest_safe_start = None
        if value <= TOP_C:
            if latest_safe_start is None:
                latest_safe_start = now
            if i and temperatures[i - 1] <= TOP_C and now - times[i - 1] <= FRESH:
                stable_weeks += (now - times[i - 1]).total_seconds() / 604800
        elif latest_safe_start is not None:
            lookback = bisect_left(times, now - TREND_WINDOW, hi=i)
            sharp = rise_per_minute(readings[lookback:i + 1]) * 15 >= SHARP_RISE_C_PER_15_MIN
            crossings.append((now, latest_safe_start, sharp))
            latest_safe_start = None
        safe_starts.append(latest_safe_start)

    alerts = {name: [] for name in totals}
    for i, (now, current) in enumerate(readings):
        if current > TOP_C:
            continue
        history = readings[bisect_left(times, now - timedelta(hours=6), hi=i):i + 1]
        initial = temperatures[:bisect_right(times, min(now, first + timedelta(hours=1)))]
        forecasts = model.forecast(history, started_at=first, start_temp_c=min(initial))
        production = [row["predicted_c"] for row in forecasts]
        slope = rise_per_minute(history)
        linear = [current + slope * horizon for horizon in HORIZONS_MIN]
        # One candidate fixed before scoring. Positive trend only, capped at 3 °C over an hour.
        hybrid = [max(predicted, current + min(max(slope, 0.0), HYBRID_SLOPE_LIMIT_C_PER_MIN) * horizon)
                  for predicted, horizon in zip(production, HORIZONS_MIN)]
        variants = {
            "Model produksi": production,
            "Persistence": [current],
            "Newton": newton_predictions(history, now, model),
            "Tren linear 15 menit": linear,
            "Hibrida (uji offline)": hybrid,
        }
        for name, values in variants.items():
            issued = alerts[name]
            if values and max(values) > TOP_C and (not issued or now - issued[-1][0] >= COOLDOWN):
                issued.append((now, safe_starts[i]))

    for name, stats in totals.items():
        issued = alerts[name]
        for event, safe_from, sharp in crossings:
            earliest = max(safe_from, event - WARNING_WINDOW)
            hit = next((at for at, start in issued if start == safe_from and earliest <= at < event), None)
            lead = (event - hit).total_seconds() / 60 if hit is not None else 0.0
            stats.leads.append(lead)
            if sharp:
                stats.sharp_leads.append(lead)
        for at, safe_from in issued:
            if times[-1] < at + WARNING_WINDOW:
                continue  # insufficient follow-up to declare a false alarm
            end = bisect_right(times, at + WARNING_WINDOW)
            start = bisect_right(times, at)
            follow_up = [at, *times[start:end], at + WARNING_WINDOW]
            if any(right - left > FRESH for left, right in zip(follow_up, follow_up[1:])):
                continue
            # An alarm on a stable stretch is false if the same sensor stays safe for the full horizon.
            if safe_from is not None and all(value <= TOP_C for value in temperatures[start:end]):
                stats.false_alarms += 1
        stats.stable_weeks += stable_weeks
    return len(crossings), sum(sharp for _, _, sharp in crossings)


def percent(leads):
    return sum(value >= MINIMUM_LEAD_MIN for value in leads) / len(leads) if leads else None


def main():
    model = ForecastModel(timezone="UTC")
    totals = {name: Evaluation() for name in (
        "Model produksi", "Persistence", "Newton", "Tren linear 15 menit", "Hibrida (uji offline)",
    )}
    sensors = []
    for path in sorted(RAW.glob("S6_*.csv")):
        series = raw_shipment(path)
        events, sharp = evaluate_sensor(series, model, totals)
        print(path.stem, len(series), events, sharp, flush=True)
        sensors.append(f"| {path.stem} | {len(series)} | {events} | {sharp} |")
    metrics = []
    for name, stat in totals.items():
        count, sharp_count = len(stat.leads), len(stat.sharp_leads)
        hit = percent(stat.leads)
        sharp = percent(stat.sharp_leads)
        hit_text = f"{hit:.1%}" if hit is not None else "—"
        sharp_text = f"{sharp:.1%}" if sharp is not None else "—"
        middle = f"{median(stat.leads):.1f}" if count else "—"
        false_rate = f"{stat.false_alarms / stat.stable_weeks:.2f}" if stat.stable_weeks else "—"
        metrics.append(
            f"| {name} | {count} | {hit_text} | {middle} | {sharp_count} | {sharp_text} "
            f"| {stat.false_alarms} | {stat.stable_weeks:.3f} | {false_rate} |"
        )
    production = totals["Model produksi"]
    hit = percent(production.leads)
    false_rate = production.false_alarms / production.stable_weeks if production.stable_weeks else None
    lead_result = "tercapai" if hit is not None and hit >= 0.7 else "tidak tercapai"
    false_result = "tercapai" if false_rate is not None and false_rate <= 1 else "tidak tercapai"
    lines = [
        "# Evaluasi waktu peringatan dini",
        "",
        "Reproduksi dengan `PYTHONPATH=.:services python -m ml.scripts.eval_lead_time`.",
        "",
        "**Data nyata.** Sembilan pencatat suhu pada pengiriman 6 Dataset A, set uji produksi. "
        "Setiap pencatat dihitung sebagai satu perangkat. Prapendinginan masih menjadi riwayat model. "
        "Rekaman setelah pencatat keluar dari rantai dingin dipotong dengan aturan preparasi Dataset A. "
        "Jam asli berkas dipertahankan sebagai jam model dengan zona UTC untuk replay.",
        "",
        "**Pengukuran.** Setiap bacaan baru memicu prakiraan 30 dan 60 menit. Kejadian adalah transisi "
        "teramati dari suhu ≤4 °C ke >4 °C dengan selang antarbaca maksimal 25 menit. "
        "Alarm dapat terbit ketika suhu masih aman, dengan peredaman 30 menit per perangkat. "
        "Lead dihitung dari alarm pertama pada episode aman yang sama, maksimal 60 menit sebelum kejadian. "
        "Kejadian tanpa alarm diberi lead 0 dan tetap masuk denominator serta median. "
        "Kenaikan curam berarti lereng suhu terukur pada jendela terakhir 15 menit setidaknya 1 °C per 15 menit. "
        "Minggu-perangkat stabil menjumlahkan durasi antarbaca saat kedua ujungnya ≤4 °C. "
        "Alarm palsu berarti tidak ada pelanggaran dalam 60 menit berikutnya saat tindak lanjut terukur cukup.",
        "",
        "| Metode | Kejadian | Lead ≥30 menit | Median (menit) | Kejadian curam | Curam dengan lead ≥30 menit "
        "| Alarm palsu | Minggu-perangkat stabil | Alarm palsu per minggu-perangkat |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        *metrics,
        "",
        f"**Target PRD model produksi.** Target ≥70% dengan lead ≥30 menit {lead_result}. "
        f"Target ≤1 alarm palsu per minggu-perangkat {false_result}.",
        "",
        "Kandidat hibrida memilih nilai terbesar antara prakiraan produksi dan proyeksi tren naik 15 menit "
        "dengan batas 0,05 °C/menit. Angkanya berasal dari uji offline pada set yang sama. "
        "Hasil perlu diukur ulang pada pengiriman nyata independen sebelum keputusan produksi.",
        "",
        "| Pencatat | Bacaan | Kejadian | Kenaikan curam |",
        "|---|---:|---:|---:|",
        *sensors,
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(metrics))


if __name__ == "__main__":
    main()
