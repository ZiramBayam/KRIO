"""Penilaian anomali berbasis model prediksi untuk satu perangkat (issue #62, PRD §12.3).

Modul ini murni komputasi: menerima bacaan satu pengiriman dan mengembalikan
peringatan siap simpan. Model prediksi diberikan pemanggil sehingga modul dapat
diuji tanpa LightGBM.

- residual memanjang dengan CUSUM naik -> KEGAGALAN_PENDINGIN (critical)
- residual singkat yang kembali        -> PINTU_DIBUKA (info, langsung selesai)
- prediksi melewati ambang produk      -> PREDICTED_EXCURSION (warning)
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .residual import CalibrationParams, ResidualEvent, detect_events
from .rules import (
    KIND_DOOR_OPEN,
    KIND_PREDICTED,
    KIND_THRESHOLD,
    RESIDUAL_FAILURE_MARKER,
    AlertDraft,
    ThresholdRange,
)

CONFIG_PATH = Path(__file__).with_name("anomaly_config.json")
RECENT = timedelta(minutes=15)
"""Hanya kejadian yang terdeteksi pada rentang terbaru yang diterbitkan."""


@dataclass(frozen=True)
class AnomalyConfig:
    horizon_min: int
    params: CalibrationParams


def load_config(path: str | Path | None = None) -> AnomalyConfig:
    """Ambang dapat diganti lewat variabel lingkungan KRIO_ANOMALY_CONFIG."""
    source = Path(path or os.getenv("KRIO_ANOMALY_CONFIG") or CONFIG_PATH)
    raw = json.loads(source.read_text(encoding="utf-8"))
    return AnomalyConfig(
        horizon_min=int(raw["horizon_min"]),
        params=CalibrationParams(
            sigma_c=float(raw["sigma_c"]),
            cusum_k=float(raw["cusum_k_c"]),
            excursion_sigma_multiplier=float(raw["excursion_sigma_multiplier"]),
            door_open_max_minutes=float(raw["door_open_max_minutes"]),
            cooling_failure_min_minutes=float(raw["cooling_failure_min_minutes"]),
        ),
    )


@dataclass(frozen=True)
class Detection:
    draft: AlertDraft
    started_at: datetime


def residual_detections(
    readings: list[tuple[datetime, float]],
    model,
    config: AnomalyConfig,
    device_label: str,
    started_at: datetime,
    start_temp_c: float | None,
    cold_since: datetime | None,
) -> list[Detection]:
    """Kejadian residual terbaru. Kosong sebelum boks pernah mencapai suhu produk."""
    if cold_since is None:
        return []
    residuals = model.residuals(
        readings, started_at=started_at, horizon_min=config.horizon_min, start_temp_c=start_temp_c
    )
    # Prediksi pembanding harus diterbitkan setelah boks dingin.
    usable_from = cold_since + timedelta(minutes=config.horizon_min)
    series = [(ts, value) for ts, value, _ in residuals if ts >= usable_from]
    if not series:
        return []
    versions = {ts: version for ts, _, version in residuals}
    newest = series[-1][0]
    events: list[ResidualEvent] = detect_events(series, config.params)

    detections = []
    for event in events:
        if newest - event.detected_at > RECENT:
            continue
        version = versions[event.detected_at]
        minutes = int(event.duration_minutes)
        if event.kind == KIND_DOOR_OPEN:
            message = (
                f"{device_label}: pintu boks diduga dibuka, simpangan {event.peak_residual_c:+.2f} °C "
                f"dari prediksi selama {minutes} menit ({version})"
            )
            draft = AlertDraft(
                KIND_DOOR_OPEN, event.severity, event.detected_at, message, resolved_at=event.ended_at
            )
        else:
            message = (
                f"{device_label}: {RESIDUAL_FAILURE_MARKER}, suhu {event.peak_residual_c:+.2f} °C "
                f"dari prediksi selama {minutes} menit ({version})"
            )
            draft = AlertDraft(KIND_THRESHOLD, event.severity, event.detected_at, message)
        detections.append(Detection(draft, event.started_at))
    return detections


def predicted_excursion(
    readings: list[tuple[datetime, float]],
    model,
    thresholds: ThresholdRange,
    device_label: str,
    started_at: datetime,
    start_temp_c: float | None,
) -> AlertDraft | None:
    """Peringatan dini: suhu kini aman tetapi prediksi keluar dari rentang produk."""
    if not readings:
        return None
    current = max(readings, key=lambda row: row[0])[1]
    if thresholds.deviation_c(current) > 0:
        return None
    for row in model.forecast(readings, started_at=started_at, start_temp_c=start_temp_c):
        predicted = row["predicted_c"]
        if thresholds.deviation_c(predicted) == 0:
            continue
        limit = thresholds.temp_max_c if predicted > thresholds.temp_max_c else thresholds.temp_min_c
        message = (
            f"{device_label}: suhu {current:.2f} °C diprediksi {predicted:.2f} °C dalam "
            f"{row['horizon_min']} menit, melewati batas {limit:.2f} °C ({row['model_version']})"
        )
        return AlertDraft(
            KIND_PREDICTED, "warning", row["issued_at"], message, predicted_for=row["target_ts"]
        )
    return None
