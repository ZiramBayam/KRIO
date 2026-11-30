#!/usr/bin/env python3
"""Cetak prediksi 30 dan 60 menit dari rekaman satu sensor Dataset A.

Contoh untuk demo dan untuk memeriksa artefak model:
    python3 -m ml.scripts.run_forecast --sensor S6_Middle_Top --at "2019-07-13 06:00"

Stempel waktu Dataset A tidak berzona; skrip ini membacanya sebagai UTC dan
memakai UTC sebagai jam lokal, sama dengan jam yang dipakai saat pelatihan.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from ml.forecast.predict import ForecastModel

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "processed" / "strawberry_5min.csv"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sensor", default="S6_Middle_Top")
    parser.add_argument("--at", default="2019-07-13 06:00", help="waktu prediksi diterbitkan")
    args = parser.parse_args()

    data = pd.read_csv(DATA_PATH, parse_dates=["timestamp"])
    sensor = data[data["sensor"] == args.sensor].dropna(subset=["temp_c"])
    if sensor.empty:
        parser.error(f"sensor {args.sensor} tidak ada di {DATA_PATH.name}")
    shipment = data[data["shipment"] == sensor["shipment"].iloc[0]]
    times = sensor["timestamp"].dt.tz_localize("UTC")
    issued = pd.Timestamp(args.at, tz="UTC")

    rows = ForecastModel(timezone="UTC").forecast(
        zip(times, sensor["temp_c"]),
        started_at=shipment["timestamp"].min().tz_localize("UTC"),
        issued_at=issued,
    )
    for row in rows:
        actual = sensor.loc[times == row["target_ts"], "temp_c"]
        row["actual_c"] = None if actual.empty else float(actual.iloc[0])
    print(json.dumps({"sensor": args.sensor, "forecasts": rows}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
