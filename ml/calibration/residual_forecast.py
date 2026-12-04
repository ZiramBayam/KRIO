"""Kalibrasi detektor residual dengan residual model prediksi (issue #62, PRD §12.3).

Dataset B (NAB) dipakai untuk memilih parameter tanpa satuan: pengali sigma,
durasi minimum, dan k/sigma. Sigma produksi diambil dari residual set validasi
Dataset A. Menggantikan baseline sementara di dataset_b_baseline.py.
"""
from __future__ import annotations

import itertools

import pandas as pd

from alerting.residual import CalibrationParams, detect_events, estimate_sigma
from alerting.rules import KIND_DOOR_OPEN, KIND_THRESHOLD
from ml.calibration.dataset_b_baseline import (
    events_outside_windows,
    is_in_any_window,
    match_events_to_windows,
)
from ml.eda.dataset_b import AnomalyWindow, fahrenheit_to_celsius
from ml.forecast.predict import ForecastModel

HORIZON_MIN = 30
MULTIPLIERS = (2.0, 2.5, 3.0, 3.5, 4.0, 5.0)
DOOR_MAX_MINUTES = (10.0, 15.0)
COOLING_MIN_MINUTES = (20.0, 25.0, 30.0)
K_OVER_SIGMA = (0.5, 1.0)
PRD_DEFAULT = {"multiplier": 3.0, "door_max_minutes": 15.0, "cooling_min_minutes": 20.0, "k_over_sigma": 0.5}


def model_residuals(series: pd.DataFrame, model: ForecastModel) -> pd.DataFrame:
    """Residual model pada seri NAB (kolom `timestamp`, `value` dalam °F)."""
    times = series["timestamp"].dt.tz_localize("UTC")
    temps = series["value"].map(fahrenheit_to_celsius)
    rows = model.residuals(zip(times, temps), horizon_min=HORIZON_MIN)
    return pd.DataFrame(
        {
            "timestamp": [row[0].replace(tzinfo=None) for row in rows],
            "residual": [row[1] for row in rows],
        }
    )


def persistence_residuals(series: pd.DataFrame) -> pd.DataFrame:
    """Pembanding: r(t) = T(t) - T(t - horizon)."""
    temps = series.set_index("timestamp")["value"].map(fahrenheit_to_celsius)
    earlier = temps.reindex(temps.index - pd.Timedelta(minutes=HORIZON_MIN))
    residual = pd.Series(temps.to_numpy() - earlier.to_numpy(), index=temps.index).dropna()
    return residual.rename("residual").reset_index()


def sigma_outside_windows(residuals: pd.DataFrame, windows: list[AnomalyWindow]) -> float:
    normal = ~residuals["timestamp"].map(lambda ts: is_in_any_window(ts, windows))
    return estimate_sigma(residuals.loc[normal, "residual"].tolist())


def evaluate_grid(
    residuals: pd.DataFrame, windows: list[AnomalyWindow], sigma_c: float,
    *, blocks: list[pd.DataFrame] | None = None,
) -> list[dict]:
    parts = blocks if blocks is not None else [residuals]
    readings = [list(zip(part["timestamp"], part["residual"])) for part in parts]
    weeks = sum((part["timestamp"].max() - part["timestamp"].min()).total_seconds() / 604800
                for part in parts if not part.empty)
    rows = []
    grid = itertools.product(MULTIPLIERS, DOOR_MAX_MINUTES, COOLING_MIN_MINUTES, K_OVER_SIGMA)
    for multiplier, door, cooling, k_ratio in grid:
        params = CalibrationParams(
            sigma_c=sigma_c,
            cusum_k=k_ratio * sigma_c,
            excursion_sigma_multiplier=multiplier,
            door_open_max_minutes=door,
            cooling_failure_min_minutes=cooling,
        )
        events = [event for rows in readings for event in detect_events(rows, params)]
        critical = [e for e in events if e.kind == KIND_THRESHOLD]
        if blocks is None:
            detected = sum(m.matched for m in match_events_to_windows(events, windows))
            outside = events_outside_windows(events, windows)
        else:
            detected = sum(any(w.start <= e.detected_at <= w.end for e in critical) for w in windows)
            outside = [e for e in critical if not is_in_any_window(e.detected_at, windows)]
        rows.append(
            {
                "multiplier": multiplier,
                "door_max_minutes": door,
                "cooling_min_minutes": cooling,
                "k_over_sigma": k_ratio,
                "windows_detected": detected,
                "windows": len(windows),
                "critical_events": len(critical),
                "critical_outside": len(outside),
                "critical_outside_per_week": len(outside) / weeks if weeks else 0.0,
                "door_events": sum(e.kind == KIND_DOOR_OPEN for e in events),
            }
        )
    return rows


def choose(rows: list[dict]) -> dict:
    """Recall tertinggi, lalu alarm di luar window paling sedikit, lalu paling dekat nilai PRD."""

    def key(row: dict):
        distance = sum(abs(row[name] - value) / value for name, value in PRD_DEFAULT.items())
        return (-row["windows_detected"], row["critical_outside"], distance)

    return min(rows, key=key)
