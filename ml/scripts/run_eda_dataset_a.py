#!/usr/bin/env python3
"""CLI pembersihan dan EDA Dataset A (issue #107, PRD §12.1).

Menghasilkan:
  - ml/data/processed/strawberry_5min.csv      dataset bersih grid 5 menit
  - ml/data/processed/strawberry_metadata.json sumber, aturan, ringkasan sensor
  - ml/reports/dataset_a_eda.md                laporan EDA
  - ml/reports/figures/dataset_a_shipments.png rekaman mentah dan bagian dipakai

Jalankan dari root repo:
    python3 -m ml.scripts.run_eda_dataset_a
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from ml.eda import dataset_a as a

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = REPO_ROOT / "ml" / "data" / "raw" / "strawberry"
PROCESSED_DIR = REPO_ROOT / "ml" / "data" / "processed"
REPORTS_DIR = REPO_ROOT / "ml" / "reports"
CSV_PATH = PROCESSED_DIR / "strawberry_5min.csv"
METADATA_PATH = PROCESSED_DIR / "strawberry_metadata.json"
REPORT_PATH = REPORTS_DIR / "dataset_a_eda.md"
FIGURE_PATH = REPORTS_DIR / "figures" / "dataset_a_shipments.png"

SOURCE = {
    "title": "A Time-Temperature Dataset for the Strawberry Cold Chain Across Multiple Shipments and Locations",
    "authors": "Abdella, Brecht, Uysal",
    "url": "https://data.mendeley.com/datasets/nxttkftnzk",
    "license": "CC BY 4.0",
}


def plot_shipments(df: pd.DataFrame) -> None:
    fig, axes = plt.subplots(6, 1, figsize=(14, 18))
    for shipment, ax in zip(range(1, 7), axes):
        for path in sorted(RAW_DIR.glob(f"*/S{shipment}_*.csv")):
            raw = a.read_sensor_file(path)
            ax.plot(raw["timestamp"], raw["temp_c"], color="#9ca3af", linewidth=0.5)
        for _, group in df[df["shipment"] == shipment].groupby("sensor"):
            ax.plot(group["timestamp"], group["temp_c"], linewidth=0.7)
        ax.axhline(a.COLD_LIMIT_C, color="#111827", linewidth=0.6, linestyle="--")
        ax.set_title(f"Pengiriman {shipment}: abu-abu = dibuang, berwarna = dipakai")
        ax.set_ylabel("suhu (°C)")
    fig.tight_layout()
    fig.savefig(FIGURE_PATH, dpi=90)
    plt.close(fig)


def table(header: list[str], rows: list[list]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return lines


def build_report(df: pd.DataFrame, summaries: list[a.SensorSummary], segments: pd.DataFrame) -> str:
    shipment_rows = []
    for shipment in sorted(df["shipment"].unique()):
        group = df[df["shipment"] == shipment]
        sensors = [s for s in summaries if s.shipment == shipment]
        valid = group.dropna(subset=["temp_c"])
        cold = valid[valid["phase"] == a.PHASE_COLD_CHAIN]
        span = (group["timestamp"].max() - group["timestamp"].min()).total_seconds() / 3600.0
        shipment_rows.append(
            [
                shipment,
                len(sensors),
                f"{sensors[0].median_interval_min:.0f}",
                f"{span / 24:.1f}",
                len(valid),
                f"{len(cold) / len(valid):.0%}",
                f"{cold['excursion'].mean():.1%}",
                f"{cold['temp_c'].median():.2f}",
            ]
        )

    short = [s for s in summaries if s.short_coverage]
    total_raw = sum(s.n_raw for s in summaries)
    long_segments = segments[segments["duration_min"] >= 30]

    lines = [
        "# EDA Dataset A: rantai dingin stroberi (#107)",
        "",
        f"Sumber: [{SOURCE['title']}]({SOURCE['url']}), {SOURCE['authors']}. Lisensi {SOURCE['license']}.",
        "",
        "Reproduksi: `python3 -m ml.scripts.run_eda_dataset_a`",
        "",
        "## Ringkasan",
        "",
        f"- Berkas sensor terbaca: **{len(summaries)}** dari 52 (pengiriman 1 hanya punya 7 pencatat).",
        f"- Baris mentah: **{total_raw}**; baris bersih berisi suhu: **{int(df['temp_c'].notna().sum())}**.",
        f"- Baris berstempel waktu tanpa nilai terbaca: {sum(s.n_unparsed for s in summaries)}.",
        f"- Stempel waktu ganda yang dibuang: {sum(s.n_duplicate_timestamps for s in summaries)}.",
        f"- Baris grid kosong karena celah > {a.STALENESS_MINUTES} menit: {int(df['temp_c'].isna().sum())}.",
        "",
        "## Per pengiriman",
        "",
        *table(
            [
                "Pengiriman",
                "Sensor",
                "Interval (menit)",
                "Rentang dipakai (hari)",
                "Baris",
                "Porsi rantai dingin",
                "Excursion di rantai dingin",
                "Median rantai dingin (°C)",
            ],
            shipment_rows,
        ),
        "",
        "![Rekaman per pengiriman](figures/dataset_a_shipments.png)",
        "",
        "## Segmen excursion",
        "",
        f"Excursion: suhu > {a.COLD_LIMIT_C:.0f} °C setelah sensor pernah mencapai batas tersebut.",
        "",
        f"- Segmen: **{len(segments)}**, di antaranya **{len(long_segments)}** berdurasi minimal 30 menit.",
        f"- Median durasi: {segments['duration_min'].median():.0f} menit; terpanjang: {segments['duration_min'].max() / 60:.1f} jam.",
        "",
        *table(
            ["Pengiriman", "Segmen", "Total durasi (jam)", "Suhu tertinggi (°C)"],
            [
                [shipment, len(g), f"{g['duration_min'].sum() / 60:.1f}", f"{g['max_c'].max():.1f}"]
                for shipment, g in segments.groupby("shipment")
            ],
        ),
        "",
        "## Sensor cakupan pendek",
        "",
        f"Cakupan kurang dari {a.SHORT_COVERAGE_HOURS:.0f} jam. Tetap disimpan, ditandai di metadata.",
        "",
        *table(
            ["Sensor", "Baris mentah", "Durasi dipakai (jam)"],
            [[s.sensor, s.n_raw, s.kept_hours] for s in short],
        ),
        "",
        "## Per sensor",
        "",
        *table(
            ["Sensor", "Mentah", "Dipakai mulai", "Dipakai sampai", "Jam", "Celah mentah terbesar (menit)", "Dipotong"],
            [
                [
                    s.sensor,
                    s.n_raw,
                    s.kept_start[:16],
                    s.kept_end[:16],
                    s.kept_hours,
                    f"{s.max_raw_gap_min:.0f}",
                    "ya" if s.removed_from_cold_chain else "tidak",
                ]
                for s in summaries
            ],
        ),
        "",
        "## Aturan pembersihan",
        "",
        "1. Suhu dikonversi dari °F ke °C.",
        f"2. Rekaman dipotong saat pencatat keluar dari rantai dingin: setelah pernah ≤ {a.COLD_LIMIT_C:.0f} °C, "
        f"suhu bertahan > {a.EXIT_THRESHOLD_C:.0f} °C selama minimal {a.EXIT_MIN_HOURS:.0f} jam.",
        f"3. Grid 5 menit memakai bacaan terakhir yang sudah ada (maksimal berumur {a.STALENESS_MINUTES} menit), "
        "tanpa interpolasi, supaya tidak ada informasi masa depan yang bocor.",
        "4. Fase `precooling` berlaku sampai sensor pertama kali dingin; sesudahnya `cold_chain`.",
        "5. Potongan manual: "
        + ", ".join(f"`{name}` sebelum {ts}" for name, ts in a.MANUAL_CUTS.items())
        + " (bertahan 4-9,5 °C lebih dari 8 hari setelah sensor lain diturunkan).",
        "",
        "## Limitasi",
        "",
        "- Hanya 6 pengiriman stroberi di Amerika Serikat; tidak ada data ikan maupun rute Indonesia.",
        "- Aturan pemotongan (nomor 2) adalah heuristik tim, bukan anotasi penulis dataset. "
        "Excursion nyata yang lebih panas dari ambang dan berlangsung lama ikut terbuang.",
        "- Sensor berinterval 10 menit mengulang nilai pada grid 5 menit; kolom `age_min` menandainya.",
        "- Zona waktu stempel tidak dinyatakan pada berkas mentah; jam harian dipakai apa adanya.",
        "- Akurasi pencatat ±1 °C (PRD §12.1).",
        "- Rentang per pengiriman setelah pemotongan dapat melebihi 2 hari 1 jam sampai 6 hari 14 jam "
        "yang dicantumkan PRD §12.1, karena sebagian sensor tetap dingin lebih lama daripada sensor lain.",
        "- Tidak ada label kejadian (pintu dibuka atau kerusakan pendingin); excursion hanya berbasis ambang suhu.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    df, summaries = a.build_dataset(RAW_DIR)
    segments = a.excursion_segments(df)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    FIGURE_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(CSV_PATH, index=False, float_format="%.3f", lineterminator="\n")

    metadata = {
        "source": SOURCE,
        "rules": {
            "grid": a.GRID,
            "staleness_minutes": a.STALENESS_MINUTES,
            "cold_limit_c": a.COLD_LIMIT_C,
            "exit_threshold_c": a.EXIT_THRESHOLD_C,
            "exit_min_hours": a.EXIT_MIN_HOURS,
            "short_coverage_hours": a.SHORT_COVERAGE_HOURS,
            "manual_cuts": a.MANUAL_CUTS,
        },
        "columns": a.COLUMNS,
        "rows": len(df),
        "sha256": hashlib.sha256(CSV_PATH.read_bytes()).hexdigest(),
        "sensors": [s.to_dict() for s in summaries],
    }
    METADATA_PATH.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

    plot_shipments(df)
    REPORT_PATH.write_text(build_report(df, summaries, segments), encoding="utf-8")

    print(f"{len(summaries)} sensor, {len(df)} baris, {len(segments)} segmen excursion -> {CSV_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
