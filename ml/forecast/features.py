"""Rekayasa fitur prediksi suhu (issue #57, PRD §12.2).

Masukan berupa grid 5 menit per sensor (lihat ml/eda/dataset_a.py). Semua
fitur pada waktu t hanya memakai bacaan pada atau sebelum t.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

GRID_MINUTES = 5
HORIZONS_MIN = (30, 60)
LAGS_MIN = (5, 10, 15, 30, 45, 60)
ROLLING_MIN = (15, 30, 60)
RATE_MIN = {"short": 15, "long": 60}

LONGITUDINAL = ("front", "middle", "rear")
VERTICAL = ("top", "middle", "bottom")
POSITION_FEATURES = ["position_longitudinal_code", "position_vertical_code"]

BASE_FEATURES = [
    "temp_c",
    *[f"lag_{m}m" for m in LAGS_MIN],
    *[f"{stat}_{m}m" for m in ROLLING_MIN for stat in ("mean", "std")],
    *[f"rate_{name}" for name in RATE_MIN],
    "minutes_since_start",
    "hour_sin",
    "hour_cos",
]
FEATURES = BASE_FEATURES + POSITION_FEATURES


def _code(values: pd.Series, categories: tuple[str, ...]) -> pd.Series:
    """Posisi menjadi 0..n-1; NaN bila tidak diketahui (perangkat tanpa posisi)."""
    return values.map({name: i for i, name in enumerate(categories)}).astype("float64")


def sensor_features(sensor: pd.DataFrame, started_at: pd.Timestamp) -> pd.DataFrame:
    """Fitur satu sensor. `sensor` harus berurutan pada grid 5 menit tanpa lompatan."""
    steps = sensor["timestamp"].diff().dropna()
    if not (steps == pd.Timedelta(minutes=GRID_MINUTES)).all():
        raise ValueError("data sensor harus berada pada grid 5 menit yang utuh")

    out = sensor.copy()
    temp = out["temp_c"]
    for minutes in LAGS_MIN:
        out[f"lag_{minutes}m"] = temp.shift(minutes // GRID_MINUTES)
    for minutes in ROLLING_MIN:
        window = temp.rolling(minutes // GRID_MINUTES + 1, min_periods=2)
        out[f"mean_{minutes}m"] = window.mean()
        out[f"std_{minutes}m"] = window.std()
    for name, minutes in RATE_MIN.items():
        out[f"rate_{name}"] = (temp - temp.shift(minutes // GRID_MINUTES)) / minutes

    out["minutes_since_start"] = (out["timestamp"] - started_at).dt.total_seconds() / 60.0
    hour = out["timestamp"].dt.hour + out["timestamp"].dt.minute / 60.0
    out["hour_sin"] = np.sin(2 * np.pi * hour / 24.0)
    out["hour_cos"] = np.cos(2 * np.pi * hour / 24.0)
    out["position_longitudinal_code"] = _code(out["position_longitudinal"], LONGITUDINAL)
    out["position_vertical_code"] = _code(out["position_vertical"], VERTICAL)
    return out


def add_targets(sensor: pd.DataFrame) -> pd.DataFrame:
    """Suhu dan status excursion pada t + horizon, untuk pelatihan dan evaluasi."""
    out = sensor.copy()
    for horizon in HORIZONS_MIN:
        step = -(horizon // GRID_MINUTES)
        out[f"target_{horizon}m"] = out["temp_c"].shift(step)
        future = out["excursion"].astype("float64").shift(step).fillna(0.0).astype(bool)
        out[f"in_excursion_{horizon}m"] = out["excursion"].astype(bool) | future
    return out


def build_features(dataset: pd.DataFrame) -> pd.DataFrame:
    """Fitur dan target seluruh sensor; baris tanpa suhu saat ini dibuang.

    Waktu mulai pengiriman adalah stempel waktu paling awal di antara semua
    sensor pengiriman tersebut.
    """
    started = dataset.groupby("shipment")["timestamp"].min()
    frames = []
    for _, sensor in dataset.groupby("sensor", sort=True):
        sensor = sensor.sort_values("timestamp").reset_index(drop=True)
        start = started[sensor["shipment"].iloc[0]]
        frames.append(add_targets(sensor_features(sensor, start)))
    features = pd.concat(frames, ignore_index=True)
    return features.dropna(subset=["temp_c"]).reset_index(drop=True)
