"""Baseline wajib prediksi suhu: persistence dan Newton cooling (PRD §12.2)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ml.forecast.features import GRID_MINUTES

FIT_STEP_MIN = 10
"""Langkah regresi Newton. Sama dengan interval terjarang Dataset A agar nilai
yang diulang pada grid 5 menit tidak mengacaukan estimasi."""

AMBIENT_RANGE_C = (-30.0, 45.0)
MIN_PAIRS = 3


def persistence(temp: pd.Series) -> pd.Series:
    return temp.copy()


def newton_sensor(temp: pd.Series, window_min: int, horizon_min: int) -> pd.Series:
    """Newton cooling pada satu sensor di grid 5 menit.

    Pada jendela terakhir di-fit T(i+1) = a*T(i) + b, yang setara dengan
    peluruhan eksponensial menuju suhu lingkungan b/(1-a). Bila fit tidak
    menggambarkan peluruhan (a di luar (0, 1)), dipakai persistence.
    """
    stride = FIT_STEP_MIN // GRID_MINUTES
    n_pairs = window_min // FIT_STEP_MIN
    y = np.column_stack([temp.shift(k * stride) for k in range(n_pairs)])
    x = np.column_stack([temp.shift((k + 1) * stride) for k in range(n_pairs)])
    valid = ~(np.isnan(x) | np.isnan(y))
    count = valid.sum(axis=1)
    x0, y0 = np.where(valid, x, 0.0), np.where(valid, y, 0.0)
    safe = np.maximum(count, 1)
    mean_x, mean_y = x0.sum(axis=1) / safe, y0.sum(axis=1) / safe
    dx = np.where(valid, x - mean_x[:, None], 0.0)
    dy = np.where(valid, y - mean_y[:, None], 0.0)
    var = (dx * dx).sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        a = (dx * dy).sum(axis=1) / var
        ambient = np.clip((mean_y - a * mean_x) / (1.0 - a), *AMBIENT_RANGE_C)
        current = temp.to_numpy(dtype=float)
        decayed = ambient + np.power(a, horizon_min / FIT_STEP_MIN) * (current - ambient)
    usable = (count >= MIN_PAIRS) & (var > 1e-8) & (a > 0.0) & (a < 1.0)
    return pd.Series(np.where(usable, decayed, current), index=temp.index)


def newton_cooling(grid: pd.DataFrame, window_min: int, horizon_min: int) -> pd.DataFrame:
    """Prediksi Newton seluruh sensor, dikunci pada (sensor, timestamp)."""
    frames = []
    for _, sensor in grid.groupby("sensor", sort=True):
        sensor = sensor.sort_values("timestamp")
        frames.append(
            sensor[["sensor", "timestamp"]].assign(
                newton=newton_sensor(sensor["temp_c"], window_min, horizon_min)
            )
        )
    return pd.concat(frames, ignore_index=True)
