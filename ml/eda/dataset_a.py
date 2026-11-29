"""Parsing, pembersihan, dan resampling Dataset A (issue #107, PRD §12.1).

Dataset A berisi pencatat suhu per titik pada 6 pengiriman stroberi
(Mendeley Data `nxttkftnzk`, CC BY 4.0). Berkas mentahnya tidak seragam:
sebagian punya dua baris header, sebagian satu, satu berkas diawali baris
rusak, dan nilai suhu (°F) kadang berakhiran huruf `F`.

Modul ini berisi fungsi murni tanpa plotting, mengikuti pola
ml/eda/dataset_b.py. CLI ada di ml/scripts/run_eda_dataset_a.py.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

from ml.eda.dataset_b import fahrenheit_to_celsius

GRID = "5min"
STALENESS_MINUTES = 25
"""Bacaan terakhir yang lebih tua dari ini dianggap celah, bukan diteruskan."""

COLD_LIMIT_C = 4.0
"""Batas atas rantai dingin (0-4 °C, PRD §12.1)."""

EXIT_THRESHOLD_C = 10.0
EXIT_MIN_HOURS = 2.0
"""Pencatat dianggap keluar dari rantai dingin bila setelah dingin suhunya
bertahan di atas EXIT_THRESHOLD_C selama minimal EXIT_MIN_HOURS."""

SHORT_COVERAGE_HOURS = 24.0

MANUAL_CUTS = {"S6_Rear_Bottom": "2019-07-15 00:15"}
"""Sensor yang dipotong manual. S6_Rear_Bottom bertahan 4-9,5 °C selama lebih
dari 8 hari setelah pencatat lain diturunkan; suhunya tidak pernah melewati
EXIT_THRESHOLD_C sehingga aturan otomatis tidak menangkapnya."""

PHASE_PRECOOLING = "precooling"
PHASE_COLD_CHAIN = "cold_chain"

COLUMNS = [
    "shipment",
    "sensor",
    "position_longitudinal",
    "position_vertical",
    "timestamp",
    "temp_c",
    "age_min",
    "phase",
    "excursion",
]

_TIMESTAMP = re.compile(r"^\d{1,2}/\d{1,2}/\d{4} \d{1,2}:\d{2}$")
_FILENAME = re.compile(r"^S(\d)_(Front|Middle|Rear)_(Top|Middle|Bottom)\.csv$")


@dataclass(frozen=True)
class SensorSummary:
    sensor: str
    shipment: int
    n_raw: int
    n_unparsed: int
    n_duplicate_timestamps: int
    median_interval_min: float
    max_raw_gap_min: float
    raw_start: str
    raw_end: str
    kept_start: str
    kept_end: str
    kept_hours: float
    n_rows: int
    n_missing: int
    excursion_rows: int
    cooled: bool
    removed_from_cold_chain: bool
    short_coverage: bool

    def to_dict(self) -> dict:
        return asdict(self)


def parse_sensor_name(filename: str) -> tuple[int, str, str]:
    """`S3_Rear_Top.csv` menjadi `(3, "rear", "top")`."""
    match = _FILENAME.match(filename)
    if not match:
        raise ValueError(f"nama berkas sensor tidak dikenali: {filename}")
    shipment, longitudinal, vertical = match.groups()
    return int(shipment), longitudinal.lower(), vertical.lower()


def read_sensor_file(path: str | Path) -> pd.DataFrame:
    """Baca satu berkas mentah menjadi kolom `timestamp` dan `temp_c`.

    Baris data dikenali dari adanya stempel waktu `m/d/Y H:M`; nilai suhu
    adalah kolom tepat setelahnya. `attrs["n_unparsed"]` menghitung baris
    berstempel waktu yang nilainya tidak terbaca.
    """
    text = Path(path).read_bytes().decode("utf-8-sig", errors="replace")
    rows: list[tuple[str, float]] = []
    unparsed = 0
    for line in text.splitlines():
        parts = [part.strip() for part in line.split(",")]
        index = next((i for i, part in enumerate(parts) if _TIMESTAMP.match(part)), None)
        if index is None:
            continue
        try:
            value_f = float(parts[index + 1].rstrip("F"))
        except (IndexError, ValueError):
            unparsed += 1
            continue
        rows.append((parts[index], fahrenheit_to_celsius(value_f)))
    if not rows:
        raise ValueError(f"{path}: tidak ada baris data yang terbaca")

    df = pd.DataFrame(rows, columns=["timestamp", "temp_c"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], format="%m/%d/%Y %H:%M")
    before = len(df)
    df = df.drop_duplicates(subset="timestamp", keep="first")
    df = df.sort_values("timestamp").reset_index(drop=True)
    df.attrs["n_unparsed"] = unparsed
    df.attrs["n_duplicate_timestamps"] = before - len(df)
    return df


def find_cold_chain_exit(df: pd.DataFrame) -> int | None:
    """Indeks baris pertama saat pencatat keluar dari rantai dingin.

    Mengembalikan None bila pencatat tidak pernah dingin atau tidak pernah
    keluar. Rekaman setelah titik ini berasal dari pencatat yang sudah
    diturunkan (suhu ruang), bukan dari boks berpendingin.
    """
    cooled = df.index[df["temp_c"] <= COLD_LIMIT_C]
    if len(cooled) == 0:
        return None
    warm = (df["temp_c"] > EXIT_THRESHOLD_C) & (df.index > cooled[0])
    run_id = (warm != warm.shift()).cumsum()
    for _, run in df[warm].groupby(run_id[warm]):
        first, last = run.index[0], run.index[-1]
        end = df["timestamp"].iloc[min(last + 1, len(df) - 1)]
        hours = (end - df["timestamp"].iloc[first]).total_seconds() / 3600.0
        if hours >= EXIT_MIN_HOURS:
            return int(first)
    return None


def resample_causal(df: pd.DataFrame) -> pd.DataFrame:
    """Petakan bacaan ke grid 5 menit memakai bacaan terakhir yang sudah ada.

    Tidak ada interpolasi, sehingga nilai pada waktu t tidak pernah memakai
    informasi setelah t. `age_min` adalah umur bacaan yang dipakai.
    """
    start = df["timestamp"].iloc[0].ceil(GRID)
    end = df["timestamp"].iloc[-1].floor(GRID)
    grid = pd.DataFrame({"timestamp": pd.date_range(start, end, freq=GRID)})
    source = df[["timestamp", "temp_c"]].assign(source_ts=df["timestamp"])
    grid["timestamp"] = grid["timestamp"].astype(source["timestamp"].dtype)
    merged = pd.merge_asof(
        grid,
        source,
        on="timestamp",
        direction="backward",
        tolerance=pd.Timedelta(minutes=STALENESS_MINUTES),
    )
    merged["age_min"] = (merged["timestamp"] - merged["source_ts"]).dt.total_seconds() / 60.0
    return merged.drop(columns="source_ts")


def label_phases(df: pd.DataFrame) -> pd.DataFrame:
    """Tandai fase prapendinginan, rantai dingin, dan baris excursion."""
    out = df.copy()
    cooled = (out["temp_c"] <= COLD_LIMIT_C).cummax()
    out["phase"] = cooled.map({True: PHASE_COLD_CHAIN, False: PHASE_PRECOOLING})
    out["excursion"] = cooled & (out["temp_c"] > COLD_LIMIT_C)
    return out


def process_sensor(path: str | Path) -> tuple[pd.DataFrame, SensorSummary]:
    path = Path(path)
    shipment, longitudinal, vertical = parse_sensor_name(path.name)
    raw = read_sensor_file(path)
    exit_index = find_cold_chain_exit(raw)
    kept = raw if exit_index is None else raw.iloc[:exit_index]
    if path.stem in MANUAL_CUTS:
        kept = kept[kept["timestamp"] < pd.Timestamp(MANUAL_CUTS[path.stem])]
    out = label_phases(resample_causal(kept))

    sensor = path.stem
    out["shipment"] = shipment
    out["sensor"] = sensor
    out["position_longitudinal"] = longitudinal
    out["position_vertical"] = vertical

    intervals = raw["timestamp"].diff().dropna().dt.total_seconds() / 60.0
    kept_intervals = kept["timestamp"].diff().dropna().dt.total_seconds() / 60.0
    hours = (kept["timestamp"].iloc[-1] - kept["timestamp"].iloc[0]).total_seconds() / 3600.0
    summary = SensorSummary(
        sensor=sensor,
        shipment=shipment,
        n_raw=len(raw),
        n_unparsed=raw.attrs["n_unparsed"],
        n_duplicate_timestamps=raw.attrs["n_duplicate_timestamps"],
        median_interval_min=float(intervals.median()),
        max_raw_gap_min=float(kept_intervals.max()),
        raw_start=str(raw["timestamp"].iloc[0]),
        raw_end=str(raw["timestamp"].iloc[-1]),
        kept_start=str(kept["timestamp"].iloc[0]),
        kept_end=str(kept["timestamp"].iloc[-1]),
        kept_hours=round(hours, 2),
        n_rows=len(out),
        n_missing=int(out["temp_c"].isna().sum()),
        excursion_rows=int(out["excursion"].sum()),
        cooled=bool((kept["temp_c"] <= COLD_LIMIT_C).any()),
        removed_from_cold_chain=len(kept) < len(raw),
        short_coverage=hours < SHORT_COVERAGE_HOURS,
    )
    return out[COLUMNS], summary


def build_dataset(raw_dir: str | Path) -> tuple[pd.DataFrame, list[SensorSummary]]:
    paths = sorted(Path(raw_dir).glob("*/S*.csv"))
    if not paths:
        raise FileNotFoundError(f"tidak ada berkas sensor di {raw_dir}")
    frames, summaries = [], []
    for path in paths:
        frame, summary = process_sensor(path)
        frames.append(frame)
        summaries.append(summary)
    return pd.concat(frames, ignore_index=True), summaries


def excursion_segments(df: pd.DataFrame) -> pd.DataFrame:
    """Satu baris per rentang excursion berurutan pada satu sensor."""
    records = []
    for sensor, group in df.groupby("sensor", sort=True):
        flag = group["excursion"].astype(bool)
        run_id = (flag != flag.shift()).cumsum()
        for _, run in group[flag].groupby(run_id[flag]):
            minutes = (run["timestamp"].iloc[-1] - run["timestamp"].iloc[0]).total_seconds() / 60.0
            records.append(
                {
                    "sensor": sensor,
                    "shipment": int(run["shipment"].iloc[0]),
                    "start": run["timestamp"].iloc[0],
                    "end": run["timestamp"].iloc[-1],
                    "duration_min": minutes + 5.0,
                    "max_c": float(run["temp_c"].max()),
                }
            )
    return pd.DataFrame(
        records, columns=["sensor", "shipment", "start", "end", "duration_min", "max_c"]
    )
