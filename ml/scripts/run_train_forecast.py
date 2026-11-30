#!/usr/bin/env python3
"""Latih dan evaluasi model prediksi suhu (issue #58 dan #108, PRD §12.2).

Menghasilkan:
  - ml/models/forecast/lgbm_30m.txt, lgbm_60m.txt, metadata.json
  - ml/reports/dataset_a_forecast.md
  - ml/reports/figures/dataset_a_forecast_*.png

Jalankan dari root repo:
    python3 -m ml.scripts.run_train_forecast
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
from datetime import date
from pathlib import Path

import lightgbm as lgb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from ml.forecast import train
from ml.forecast.features import POSITION_FEATURES, build_features
from ml.forecast.metrics import mae
from ml.forecast.split import SPLIT, split_by_shipment

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = REPO_ROOT / "ml" / "data" / "processed" / "strawberry_5min.csv"
MODEL_DIR = REPO_ROOT / "ml" / "models" / "forecast"
REPORTS_DIR = REPO_ROOT / "ml" / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
REPORT_PATH = REPORTS_DIR / "dataset_a_forecast.md"

VERSIONS = (train.MODEL_VERSION, train.PERSISTENCE_VERSION, train.NEWTON_VERSION)


def number(value: float | None) -> str:
    return "-" if value is None else f"{value:.3f}"


def table(header: list[str], rows: list[list]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return lines


def metric_table(scores: dict[str, dict]) -> list[str]:
    rows = []
    for segment in scores[train.MODEL_VERSION]:
        for version in VERSIONS:
            entry = scores[version][segment]
            rows.append([segment, f"`{version}`", entry["n"], number(entry["mae"]), number(entry["rmse"])])
    return table(["Segmen", "Model", "Baris", "MAE (°C)", "RMSE (°C)"], rows)


def comparison(result: train.HorizonResult, segment: str) -> str:
    model = result.test[train.MODEL_VERSION][segment]["mae"]
    parts = []
    for version in (train.PERSISTENCE_VERSION, train.NEWTON_VERSION):
        baseline = result.test[version][segment]["mae"]
        change = (baseline - model) / baseline
        direction = "lebih kecil" if change >= 0 else "lebih besar"
        parts.append(f"{abs(change):.1%} {direction} dari `{version}`")
    return ", ".join(parts)


def mae_without_position(result: train.HorizonResult, test: pd.DataFrame) -> float:
    """MAE uji model terpilih saat posisi sensor kosong, seperti pada perangkat KRIO."""
    rows = test.dropna(subset=[f"target_{result.horizon_min}m"]).copy()
    rows[POSITION_FEATURES] = float("nan")
    predicted = train.predict_delta(result.booster, rows, result.features)
    return mae(rows[f"target_{result.horizon_min}m"], predicted)


def production_sections(results: list[train.HorizonResult], serving_mae: dict[int, float]) -> list[str]:
    rows, bullets = [], []
    for r in results:
        h = r.horizon_min
        model = r.test[train.MODEL_VERSION]["keseluruhan"]["mae"]
        persistence = r.test[train.PERSISTENCE_VERSION]["keseluruhan"]["mae"]
        rows.append([f"{h} menit", f"`{r.selected}`", number(model), number(serving_mae[h]), number(persistence)])
        excursion = r.test[train.MODEL_VERSION]["excursion"]["mae"]
        excursion_base = r.test[train.PERSISTENCE_VERSION]["excursion"]["mae"]
        bullets.append(
            f"- Metrik {h} menit (`{r.selected}`, uji pengiriman 6): MAE {number(model)} °C, "
            f"persistence {number(persistence)} °C; segmen excursion {number(excursion)} °C "
            f"dibanding {number(excursion_base)} °C."
        )
    return [
        "## Artefak dan pemakaian",
        "",
        "| Berkas | Isi |",
        "|---|---|",
        "| `ml/models/forecast/lgbm_30m.txt` | Booster LightGBM horizon 30 menit |",
        "| `ml/models/forecast/lgbm_60m.txt` | Booster LightGBM horizon 60 menit |",
        "| `ml/models/forecast/metadata.json` | `model_version`, fitur, parameter, metrik, hash data |",
        "| `ml/forecast/predict.py` | `ForecastModel.forecast()` menghasilkan baris tabel `forecasts` |",
        "",
        "Contoh: `python3 -m ml.scripts.run_forecast --sensor S6_Middle_Top`",
        "",
        "Perangkat KRIO tidak mengirim posisi sensor, sehingga fitur posisi kosong saat inferensi:",
        "",
        *table(
            ["Horizon", "model_version", "MAE uji dengan posisi", "MAE uji tanpa posisi", "MAE persistence"],
            rows,
        ),
        "",
        "Bila riwayat kurang dari 60 menit, keluaran memakai `baseline-persistence`.",
        "",
        "## Bahan slide",
        "",
        *bullets,
        "- Kontribusi: pembersihan 52 sensor Dataset A, split per pengiriman tanpa kebocoran, "
        "dua baseline wajib, dan inferensi dengan `model_version` pada setiap hasil.",
        "- Limitasi: 6 pengiriman stroberi di Amerika Serikat, satu pengiriman uji, keunggulan di "
        "segmen excursion tipis, belum diuji pada pengiriman ikan.",
        "",
    ]


def build_report(
    results: list[train.HorizonResult], sizes: dict[str, int], serving_mae: dict[int, float]
) -> str:
    summary = []
    for r in results:
        h = r.horizon_min
        model_mae = r.test[train.MODEL_VERSION]["keseluruhan"]["mae"]
        target = train.TARGET_MAE_C[h]
        summary.append(
            [
                f"{h} menit",
                number(model_mae),
                number(r.test[train.PERSISTENCE_VERSION]["keseluruhan"]["mae"]),
                number(r.test[train.NEWTON_VERSION]["keseluruhan"]["mae"]),
                number(r.test[train.MODEL_VERSION]["excursion"]["mae"]),
                number(r.test[train.PERSISTENCE_VERSION]["excursion"]["mae"]),
                f"≤ {target} ({'tercapai' if model_mae <= target else 'tidak tercapai'})",
                f"`{r.selected}`",
            ]
        )
    lines = [
        "# Prediksi suhu Dataset A (#58, #108)",
        "",
        "Reproduksi: `python3 -m ml.scripts.run_train_forecast`",
        "",
        "## Ringkasan set uji",
        "",
        *table(
            [
                "Horizon",
                "MAE LightGBM",
                "MAE persistence",
                "MAE Newton",
                "MAE excursion LightGBM",
                "MAE excursion persistence",
                "Target MAE (°C)",
                "Dipakai",
            ],
            summary,
        ),
        "",
        "Aturan (PRD §12.2): model dipakai hanya bila MAE keseluruhan pada set uji lebih kecil "
        "daripada kedua baseline; jika tidak, dipakai baseline terbaik.",
        "",
    ]
    for r in results:
        lines += [
            f"- Horizon {r.horizon_min} menit, keseluruhan: MAE LightGBM {comparison(r, 'keseluruhan')}.",
            f"- Horizon {r.horizon_min} menit, excursion: MAE LightGBM {comparison(r, 'excursion')}.",
        ]
    also_met = [
        f"{r.horizon_min} menit"
        for r in results
        if all(
            r.test[v]["keseluruhan"]["mae"] <= train.TARGET_MAE_C[r.horizon_min]
            for v in (train.PERSISTENCE_VERSION, train.NEWTON_VERSION)
        )
    ]
    if also_met:
        lines += [
            "",
            f"Catatan: pada horizon {', '.join(also_met)}, kedua baseline juga memenuhi target MAE, "
            "sehingga tercapainya target belum menunjukkan nilai tambah model. Pembandingnya adalah baseline.",
        ]
    lines += [
        "",
        "## Data dan split",
        "",
        *table(
            ["Split", "Pengiriman", "Baris berfitur"],
            [[name, ", ".join(map(str, SPLIT[name])), sizes[name]] for name in SPLIT],
        ),
        "",
        "Split kronologis per pengiriman. Hyperparameter, himpunan fitur, dan jendela Newton "
        "dipilih pada validasi. Keluaran emulator tidak dipakai (PRD §12.4).",
        "",
    ]
    for r in results:
        h = r.horizon_min
        lines += [
            f"## Horizon {h} menit",
            "",
            f"- Himpunan fitur terpilih: **{r.feature_set}** ({len(r.features)} fitur).",
            f"- Parameter: objective `{r.params['objective']}`, num_leaves {r.params['num_leaves']}, "
            f"min_data_in_leaf {r.params['min_data_in_leaf']}, {r.booster.best_iteration} putaran.",
            f"- Jendela Newton terpilih: {r.newton_window_min} menit.",
            f"- σ residual validasi (`{r.selected}`): {r.residual_sigma_c:.3f} °C (dipakai #62).",
            "",
            "### Uji (pengiriman 6)",
            "",
            *metric_table(r.test),
            "",
            "### Validasi (pengiriman 5)",
            "",
            *metric_table(r.validation),
            "",
            f"![Contoh prediksi {h} menit](figures/dataset_a_forecast_{h}m.png)",
            "",
        ]
    lines += production_sections(results, serving_mae)
    lines += [
        "## Limitasi",
        "",
        "- Hanya 6 pengiriman; validasi dan uji masing-masing satu pengiriman, sehingga angka "
        "dapat berubah banyak bila pengiriman lain yang diuji.",
        "- Rata-rata keseluruhan didominasi periode stabil; baca juga baris segmen excursion.",
        "- Data stroberi di Amerika Serikat. Dasar pemakaiannya adalah fisika boks berpendingin "
        "(PRD §12.1), belum diuji pada pengiriman ikan.",
        "- Sensor berinterval 10 menit mengulang nilai pada grid 5 menit.",
        "- Posisi sensor tidak tersedia pada perangkat KRIO saat ini.",
        "",
    ]
    return "\n".join(lines)


def plot_example(result: train.HorizonResult, test: pd.DataFrame, path: Path) -> None:
    """Sensor uji dengan baris excursion terbanyak: aktual, prediksi, persistence."""
    h = result.horizon_min
    rows = test.dropna(subset=[f"target_{h}m"])
    sensor = rows.groupby("sensor")[f"in_excursion_{h}m"].sum().idxmax()
    rows = rows[(rows["sensor"] == sensor) & (rows["phase"] == "cold_chain")]
    target_time = rows["timestamp"] + pd.Timedelta(minutes=h)
    fig, ax = plt.subplots(figsize=(14, 4.5))
    ax.plot(target_time, rows[f"target_{h}m"], label="terukur", linewidth=1.2)
    ax.plot(target_time, train.predict_delta(result.booster, rows, result.features), label=train.MODEL_VERSION, linewidth=0.9)
    ax.plot(target_time, rows["temp_c"], label=train.PERSISTENCE_VERSION, linewidth=0.7, alpha=0.7)
    ax.axhline(4, color="#111827", linewidth=0.6, linestyle="--")
    ax.set_title(f"Uji, {sensor}, horizon {h} menit")
    ax.set_ylabel("suhu (°C)")
    ax.legend()
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=100)
    plt.close(fig)


def main() -> int:
    grid = pd.read_csv(DATA_PATH, parse_dates=["timestamp"])
    results = train.train_all(grid)
    parts = split_by_shipment(build_features(grid))
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    horizons = {}
    for r in results:
        model_path = MODEL_DIR / f"lgbm_{r.horizon_min}m.txt"
        r.booster.save_model(str(model_path), num_iteration=r.booster.best_iteration)
        horizons[str(r.horizon_min)] = {
            "model_file": model_path.name,
            "model_version": r.selected,
            "features": r.features,
            "params": r.params,
            "rounds": r.booster.best_iteration,
            "newton_window_min": r.newton_window_min,
            "residual_sigma_c": r.residual_sigma_c,
            "validation": r.validation,
            "test": r.test,
            "search": r.search,
        }
        plot_example(r, parts["test"], FIGURES_DIR / f"dataset_a_forecast_{r.horizon_min}m.png")

    metadata = {
        "trained_on": date.today().isoformat(),
        "git_ref": os.environ.get("KRIO_REF"),
        "dataset": DATA_PATH.relative_to(REPO_ROOT).as_posix(),
        "dataset_sha256": hashlib.sha256(DATA_PATH.read_bytes()).hexdigest(),
        "split": SPLIT,
        "seed": train.SEED,
        "versions": {"python": platform.python_version(), "lightgbm": lgb.__version__},
        "horizons": horizons,
    }
    (MODEL_DIR / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    sizes = {name: len(part) for name, part in parts.items()}
    serving_mae = {r.horizon_min: mae_without_position(r, parts["test"]) for r in results}
    REPORT_PATH.write_text(build_report(results, sizes, serving_mae), encoding="utf-8")

    for r in results:
        print(
            f"h={r.horizon_min}: uji MAE "
            + ", ".join(f"{v}={r.test[v]['keseluruhan']['mae']:.3f}" for v in VERSIONS)
            + f" -> {r.selected}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
