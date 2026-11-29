"""Inferensi prediksi suhu 30 dan 60 menit (issue #109, PRD §12.2).

Antarmuka untuk backend (#112): satu fungsi yang menerima bacaan satu
perangkat dan mengembalikan baris siap simpan ke tabel `forecasts`.

    from ml.forecast.predict import ForecastModel

    model = ForecastModel()
    rows = model.forecast(readings, started_at=shipment.started_at)

`readings` berisi pasangan (stempel waktu berzona, suhu °C).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable
from zoneinfo import ZoneInfo

import lightgbm as lgb
import pandas as pd

from ml.forecast.baselines import newton_sensor
from ml.forecast.features import GRID_MINUTES, LAGS_MIN, sensor_features

MODEL_DIR = Path(__file__).resolve().parents[1] / "models" / "forecast"
PERSISTENCE_VERSION = "baseline-persistence"
NEWTON_VERSION = "baseline-newton"
MAX_AGE_MINUTES = 25
"""Bacaan lebih tua dari ini tidak diteruskan, sama seperti saat pelatihan."""

HISTORY_MINUTES = 120
"""Riwayat yang disiapkan: cukup untuk lag 60 menit dan jendela Newton 120 menit."""

REQUIRED_HISTORY_MINUTES = max(LAGS_MIN)


def _grid(readings: pd.DataFrame, issued_at: pd.Timestamp) -> pd.DataFrame:
    """Grid 5 menit yang berakhir tepat pada `issued_at`, tanpa interpolasi."""
    times = pd.date_range(
        end=issued_at, periods=HISTORY_MINUTES // GRID_MINUTES + 1, freq=f"{GRID_MINUTES}min"
    )
    grid = pd.DataFrame({"timestamp": times.astype(readings["timestamp"].dtype)})
    return pd.merge_asof(
        grid,
        readings,
        on="timestamp",
        direction="backward",
        tolerance=pd.Timedelta(minutes=MAX_AGE_MINUTES),
    )


class ForecastModel:
    def __init__(self, model_dir: str | Path = MODEL_DIR, timezone: str = "Asia/Jakarta"):
        """`timezone` menentukan jam lokal untuk fitur siklus harian."""
        model_dir = Path(model_dir)
        self.metadata = json.loads((model_dir / "metadata.json").read_text(encoding="utf-8"))
        self.timezone = ZoneInfo(timezone)
        self._boosters = {
            int(horizon): lgb.Booster(model_file=str(model_dir / spec["model_file"]))
            for horizon, spec in self.metadata["horizons"].items()
        }

    def _local(self, value: datetime) -> pd.Timestamp:
        stamp = pd.Timestamp(value)
        if stamp.tzinfo is None:
            raise ValueError("stempel waktu harus menyertakan zona waktu")
        return stamp.tz_convert(self.timezone).tz_localize(None)

    def forecast(
        self,
        readings: Iterable[tuple[datetime, float]],
        started_at: datetime | None = None,
        issued_at: datetime | None = None,
    ) -> list[dict]:
        """Satu baris per horizon; daftar kosong bila tidak ada bacaan yang segar.

        `issued_at` bawaan adalah bacaan terbaru. Bila riwayat belum mencapai
        60 menit, hasilnya persistence dengan `model_version` baseline.
        """
        frame = pd.DataFrame(list(readings), columns=["timestamp", "temp_c"])
        if frame.empty:
            return []
        frame["timestamp"] = [self._local(value) for value in frame["timestamp"]]
        frame = frame.dropna().sort_values("timestamp").drop_duplicates("timestamp", keep="last")
        if frame.empty:
            return []
        issued = frame["timestamp"].iloc[-1] if issued_at is None else self._local(issued_at)
        frame = frame[frame["timestamp"] <= issued].reset_index(drop=True)
        if frame.empty or issued - frame["timestamp"].iloc[-1] > pd.Timedelta(minutes=MAX_AGE_MINUTES):
            return []

        grid = _grid(frame, issued)
        grid["position_longitudinal"] = None
        grid["position_vertical"] = None
        start = frame["timestamp"].iloc[0] if started_at is None else self._local(started_at)
        features = sensor_features(grid, start).iloc[[-1]]
        enough = issued - frame["timestamp"].iloc[0] >= pd.Timedelta(minutes=REQUIRED_HISTORY_MINUTES)
        current = float(features["temp_c"].iloc[0])
        issued_utc = issued.tz_localize(self.timezone).tz_convert("UTC").to_pydatetime()

        rows = []
        for horizon, booster in sorted(self._boosters.items()):
            spec = self.metadata["horizons"][str(horizon)]
            version = spec["model_version"] if enough else PERSISTENCE_VERSION
            if version == PERSISTENCE_VERSION:
                predicted = current
            elif version == NEWTON_VERSION:
                window = spec["newton_window_min"]
                predicted = float(newton_sensor(grid["temp_c"], window, horizon).iloc[-1])
            else:
                predicted = current + float(booster.predict(features[spec["features"]])[0])
            rows.append(
                {
                    "issued_at": issued_utc,
                    "horizon_min": horizon,
                    "target_ts": issued_utc + timedelta(minutes=horizon),
                    "predicted_c": round(predicted, 3),
                    "model_version": version,
                }
            )
        return rows
