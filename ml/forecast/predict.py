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


def _grid(
    readings: pd.DataFrame, end: pd.Timestamp, steps: int = HISTORY_MINUTES // GRID_MINUTES
) -> pd.DataFrame:
    """Grid 5 menit sepanjang `steps` langkah yang berakhir tepat pada `end`, tanpa interpolasi."""
    times = pd.date_range(end=end, periods=steps + 1, freq=f"{GRID_MINUTES}min")
    grid = pd.DataFrame({"timestamp": times.astype(readings["timestamp"].dtype)})
    return pd.merge_asof(
        grid,
        readings,
        on="timestamp",
        direction="backward",
        tolerance=pd.Timedelta(minutes=MAX_AGE_MINUTES),
    )


PRECOOLED_START_C = 10.0
PRECOOLED_CHECK_MINUTES = 60
PRECOOLED_ELAPSED_HOURS = 24.0
"""Pada Dataset A pengiriman mulai dari suhu panen (>= 16 °C) lalu didinginkan.
Bila boks sudah <= PRECOOLED_START_C pada jam pertama (dimuat dengan es), pola
itu tidak berlaku: waktu sejak pengiriman dimulai diperlakukan minimal
PRECOOLED_ELAPSED_HOURS agar model tidak memprediksi pendinginan lanjutan.
Boks yang mulai hangat diperlakukan sama seperti saat pelatihan."""


def loaded_cold(start_temp_c: float | None) -> bool:
    return start_temp_c is not None and start_temp_c <= PRECOOLED_START_C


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

    @staticmethod
    def _features(
        grid: pd.DataFrame,
        readings: pd.DataFrame,
        started_at: pd.Timestamp,
        start_temp_c: float | None,
    ) -> pd.DataFrame:
        if start_temp_c is None:
            window = started_at + pd.Timedelta(minutes=PRECOOLED_CHECK_MINUTES)
            first_hour = readings.loc[readings["timestamp"] <= window, "temp_c"]
            start_temp_c = None if first_hour.empty else float(first_hour.min())
        features = sensor_features(grid, started_at)
        if loaded_cold(start_temp_c):
            features["minutes_since_start"] = features["minutes_since_start"].clip(
                lower=PRECOOLED_ELAPSED_HOURS * 60
            )
        return features

    def residuals(
        self,
        readings: Iterable[tuple[datetime, float]],
        started_at: datetime | None = None,
        horizon_min: int = 30,
        start_temp_c: float | None = None,
    ) -> list[tuple[datetime, float, str]]:
        """r(t) = terukur(t) - prediksi untuk t yang diterbitkan `horizon_min` sebelumnya.

        Mengembalikan `(waktu UTC, residual °C, model_version)` pada grid 5 menit
        yang berakhir di bacaan terbaru (PRD §12.3). Nilainya sama dengan yang
        diperoleh bila `forecast()` dipanggil pada setiap waktu penerbitan.
        """
        frame = pd.DataFrame(list(readings), columns=["timestamp", "temp_c"])
        if frame.empty:
            return []
        frame["timestamp"] = [self._local(value) for value in frame["timestamp"]]
        frame = frame.dropna().sort_values("timestamp").drop_duplicates("timestamp", keep="last")
        if frame.empty:
            return []
        first, last = frame["timestamp"].iloc[0], frame["timestamp"].iloc[-1]
        steps = int((last - first) / pd.Timedelta(minutes=GRID_MINUTES))
        grid = _grid(frame.reset_index(drop=True), last, steps)
        grid["position_longitudinal"] = None
        grid["position_vertical"] = None
        start = first if started_at is None else self._local(started_at)
        features = self._features(grid, frame, start, start_temp_c)

        spec = self.metadata["horizons"][str(horizon_min)]
        enough = (grid["timestamp"] - first) >= pd.Timedelta(minutes=REQUIRED_HISTORY_MINUTES)
        predicted = features["temp_c"].astype(float).copy()
        versions = pd.Series(PERSISTENCE_VERSION, index=features.index)
        if spec["model_version"] != PERSISTENCE_VERSION:
            usable = enough & features["temp_c"].notna()
            if spec["model_version"] == NEWTON_VERSION:
                newton = newton_sensor(grid["temp_c"], spec["newton_window_min"], horizon_min)
                predicted[usable] = newton[usable]
            elif usable.any():
                delta = self._boosters[horizon_min].predict(features.loc[usable, spec["features"]])
                predicted[usable] = features.loc[usable, "temp_c"] + delta
            versions[usable] = spec["model_version"]

        shift = horizon_min // GRID_MINUTES
        residual = features["temp_c"] - predicted.shift(shift)
        source = versions.shift(shift)
        times = grid["timestamp"].dt.tz_localize(self.timezone).dt.tz_convert("UTC")
        return [
            (times[i].to_pydatetime(), float(residual[i]), source[i])
            for i in residual.index[residual.notna()]
        ]

    def forecast(
        self,
        readings: Iterable[tuple[datetime, float]],
        started_at: datetime | None = None,
        issued_at: datetime | None = None,
        start_temp_c: float | None = None,
    ) -> list[dict]:
        """Satu baris per horizon; daftar kosong bila tidak ada bacaan yang segar.

        `issued_at` bawaan adalah bacaan terbaru. Bila riwayat belum mencapai
        60 menit, hasilnya persistence dengan `model_version` baseline.
        `start_temp_c` adalah suhu terendah pada jam pertama pengiriman; isi bila
        `readings` tidak memuat awal pengiriman.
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
        features = self._features(grid, frame, start, start_temp_c).iloc[[-1]]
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
