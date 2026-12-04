#!/usr/bin/env python3
"""Kalibrasi detektor residual memakai model prediksi (issue #62).

Menghasilkan ml/reports/anomaly_calibration.md, tanpa menerbitkan konfigurasi baru.

Jalankan dari root repo:
    PYTHONPATH=.:services python3 -m ml.scripts.run_calibration_forecast
"""
from __future__ import annotations

import json
import sys
from itertools import pairwise
from statistics import mean
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "services"))

from alerting.residual import CalibrationParams, detect_events  # noqa: E402
from alerting.rules import KIND_THRESHOLD  # noqa: E402
from ml.calibration import residual_forecast as calibration  # noqa: E402
from ml.eda.dataset_b import load_anomaly_windows, load_nab_series  # noqa: E402
from ml.forecast import train  # noqa: E402
from ml.forecast.features import build_features  # noqa: E402
from ml.forecast.metrics import mae  # noqa: E402
from ml.forecast.predict import (  # noqa: E402
    PRECOOLED_ELAPSED_HOURS,
    PRECOOLED_START_C,
    ForecastModel,
)
from ml.forecast.split import split_by_shipment  # noqa: E402

NAB_DIR = REPO_ROOT / "ml" / "data" / "raw" / "nab"
SERIES = "machine_temperature_system_failure.csv"
DATASET_A = REPO_ROOT / "ml" / "data" / "processed" / "strawberry_5min.csv"
CONFIG_PATH = REPO_ROOT / "services" / "alerting" / "anomaly_config.json"
REPORT_PATH = REPO_ROOT / "ml" / "reports" / "anomaly_calibration.md"
SENSOR_NOISE_C = 0.3
"""Derau sensor menurut PRD §8.6. Menjadi batas bawah sigma: residual di bawah
derau sensor tidak dapat dibedakan dari pengukuran biasa."""


def validation_sigma(model: ForecastModel) -> tuple[float, int, float]:
    """Sigma residual 30 menit pada validasi Dataset A: kondisi stabil dan seluruh baris."""
    grid = pd.read_csv(DATASET_A, parse_dates=["timestamp"])
    validation = split_by_shipment(build_features(grid))["validation"]
    horizon = calibration.HORIZON_MIN
    rows = validation.dropna(subset=[f"target_{horizon}m"])
    spec = model.metadata["horizons"][str(horizon)]
    predicted = train.predict_delta(model._boosters[horizon], rows.assign(
        position_longitudinal_code=float("nan"), position_vertical_code=float("nan")
    ), spec["features"])
    residual = rows[f"target_{horizon}m"] - predicted
    stable = (rows["phase"] == "cold_chain") & ~rows[f"in_excursion_{horizon}m"]
    return float(residual[stable].std()), int(stable.sum()), float(residual.std())


def precooled_effect() -> list[list]:
    """MAE rantai dingin tanpa dan dengan batas bawah waktu sejak mulai saat inferensi."""
    grid = pd.read_csv(DATASET_A, parse_dates=["timestamp"])
    parts = split_by_shipment(build_features(grid))
    model = ForecastModel()
    floor = PRECOOLED_ELAPSED_HOURS * 60
    rows = []
    for horizon, name in ((h, n) for h in (30, 60) for n in ("validation", "test")):
        spec = model.metadata["horizons"][str(horizon)]
        part = parts[name].dropna(subset=[f"target_{horizon}m"])
        part = part[part["phase"] == "cold_chain"].assign(
            position_longitudinal_code=float("nan"), position_vertical_code=float("nan")
        )
        clipped = part.assign(minutes_since_start=part["minutes_since_start"].clip(lower=floor))
        actual = part[f"target_{horizon}m"]
        booster = model._boosters[horizon]
        rows.append(
            [
                f"{horizon} menit",
                name,
                f"{mae(actual, train.predict_delta(booster, part, spec['features'])):.4f}",
                f"{mae(actual, train.predict_delta(booster, clipped, spec['features'])):.4f}",
                f"{mae(actual, part['temp_c']):.4f}",
            ]
        )
    return rows


def table(header: list[str], rows: list[list]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return lines


def row_cells(name: str, sigma: float, row: dict) -> list:
    return [
        name,
        f"{sigma:.3f}",
        row["multiplier"],
        f"{row['door_max_minutes']:.0f}",
        f"{row['cooling_min_minutes']:.0f}",
        row["k_over_sigma"],
        f"{row['windows_detected']}/{row['windows']}",
        row["critical_events"],
        row["critical_outside"],
        f"{row['critical_outside_per_week']:.2f}",
        row["door_events"],
    ]


HEADER = [
    "Residual",
    "σ NAB (°C)",
    "Pengali",
    "Pintu < (menit)",
    "Gagal ≥ (menit)",
    "k/σ",
    "Window terdeteksi",
    "Alarm kritis",
    "Di luar window",
    "Di luar window per minggu",
    "Event pintu",
]


def leave_one_window_out(series, windows, model):
    """Hold out one contiguous time block, with one labeled window and its background."""
    windows = sorted(windows, key=lambda window: window.start)
    cuts = [left.end + (right.start - left.end) / 2 for left, right in pairwise(windows)]
    blocks = []
    for i in range(len(windows)):
        part = series
        if i:
            part = part[part["timestamp"] >= cuts[i - 1]]
        if i < len(cuts):
            part = part[part["timestamp"] < cuts[i]]
        blocks.append(calibration.model_residuals(part, model))

    results = []
    for i, (holdout, test_rows) in enumerate(zip(windows, blocks)):
        training = [block for j, block in enumerate(blocks) if j != i]
        training_windows = [window for j, window in enumerate(windows) if j != i]
        samples = pd.concat(training, ignore_index=True)
        sigma = calibration.sigma_outside_windows(samples, training_windows)
        chosen = calibration.choose(calibration.evaluate_grid(samples, training_windows, sigma, blocks=training))
        params = CalibrationParams(
            sigma_c=sigma, cusum_k=chosen["k_over_sigma"] * sigma,
            excursion_sigma_multiplier=chosen["multiplier"],
            door_open_max_minutes=chosen["door_max_minutes"],
            cooling_failure_min_minutes=chosen["cooling_min_minutes"],
        )
        events = detect_events(zip(test_rows["timestamp"], test_rows["residual"]), params)
        critical = [event for event in events if event.kind == KIND_THRESHOLD]
        true_positive = sum(holdout.start <= e.detected_at <= holdout.end for e in critical)
        precision = true_positive / len(critical) if critical else 0.0
        recall = float(true_positive > 0)
        results.append((holdout, sigma, chosen, len(critical), true_positive, precision, recall))
    return results


def main() -> int:
    model = ForecastModel(timezone="UTC")
    series = load_nab_series(NAB_DIR / SERIES)
    windows = load_anomaly_windows(NAB_DIR / "labels" / "combined_windows.json", f"realKnownCause/{SERIES}")
    version = model.metadata["horizons"][str(calibration.HORIZON_MIN)]["model_version"]

    sources = {
        version: calibration.model_residuals(series, model),
        "baseline-persistence": calibration.persistence_residuals(series),
    }
    outcome = {}
    for name, residuals in sources.items():
        sigma = calibration.sigma_outside_windows(residuals, windows)
        grid = calibration.evaluate_grid(residuals, windows, sigma)
        default = next(r for r in grid if all(r[k] == v for k, v in calibration.PRD_DEFAULT.items()))
        outcome[name] = (sigma, grid, default, calibration.choose(grid))

    chosen = outcome[version][3]
    sigma_validation, n_stable, sigma_all = validation_sigma(model)
    sigma_c = max(sigma_validation, SENSOR_NOISE_C)
    config = {
        "horizon_min": calibration.HORIZON_MIN,
        "model_version": version,
        "sigma_validation_c": round(sigma_validation, 4),
        "sensor_noise_c": SENSOR_NOISE_C,
        "sigma_c": round(sigma_c, 4),
        "excursion_sigma_multiplier": chosen["multiplier"],
        "door_open_max_minutes": chosen["door_max_minutes"],
        "cooling_failure_min_minutes": chosen["cooling_min_minutes"],
        "cusum_k_c": round(chosen["k_over_sigma"] * sigma_c, 4),
    }
    production_config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    folds = leave_one_window_out(series, windows, model)
    precision_avg = mean(row[5] for row in folds)
    recall_avg = mean(row[6] for row in folds)
    precision_status = "di bawah" if precision_avg < 0.8 else "mencapai"

    ks = {}
    for row in outcome[version][1]:
        key = (row["multiplier"], row["door_max_minutes"], row["cooling_min_minutes"])
        ks.setdefault(key, set()).add((row["windows_detected"], row["critical_events"], row["door_events"]))
    k_matters = any(len(values) > 1 for values in ks.values())

    lines = [
        "# Kalibrasi detektor residual + CUSUM (#62, F4)",
        "",
        "Reproduksi: `PYTHONPATH=.:services python3 -m ml.scripts.run_calibration_forecast`",
        "",
        f"Residual: r(t) = T terukur(t) − prediksi yang diterbitkan {calibration.HORIZON_MIN} menit "
        f"sebelumnya (`{version}`).",
        f"Data kalibrasi: NAB `{SERIES}` ({len(series)} baris, {len(windows)} window berlabel).",
        "",
        "## Parameter terpilih",
        "",
        *table(
            ["Parameter", "Nilai", "Sumber"],
            [
                [
                    "σ validasi",
                    f"{config['sigma_validation_c']} °C",
                    f"residual validasi Dataset A, kondisi stabil ({n_stable} baris)",
                ],
                ["σ dipakai", f"{config['sigma_c']} °C", f"max(σ validasi, derau sensor {SENSOR_NOISE_C} °C)"],
                ["Pengali σ", chosen["multiplier"], "grid NAB"],
                ["Pintu dibuka: durasi <", f"{chosen['door_max_minutes']:.0f} menit", "grid NAB"],
                ["Kegagalan pendingin: durasi ≥", f"{chosen['cooling_min_minutes']:.0f} menit", "grid NAB"],
                ["k", f"{config['cusum_k_c']} °C ({chosen['k_over_sigma']}σ)", "grid NAB"],
            ],
        ),
        "",
        f"Ambang simpangan: {chosen['multiplier']} × {config['sigma_c']} = "
        f"{chosen['multiplier'] * config['sigma_c']:.3f} °C. Disimpan di "
        "`services/alerting/anomaly_config.json` dan dapat diubah tanpa mengubah kode.",
        "",
        "Aturan pemilihan: window terdeteksi terbanyak, lalu alarm kritis di luar window paling "
        "sedikit, lalu paling dekat dengan nilai awal PRD (3σ, 15 menit, 20 menit).",
        "",
        "## Perbandingan",
        "",
        *table(
            HEADER,
            [row_cells(f"`{name}`, nilai PRD", o[0], o[2]) for name, o in outcome.items()]
            + [row_cells(f"`{name}`, terpilih", o[0], o[3]) for name, o in outcome.items()],
        ),
        "",
        "## Validasi leave-one-window-out",
        "",
        "Empat blok waktu dipisahkan di tengah jarak antara window berlabel. Setiap giliran memilih "
        "parameter dan σ dari tiga blok lalu menilai satu blok tersisa dengan latar normalnya. "
        "Alarm dihitung tepat pada waktu terbitnya. Precision adalah alarm kritis di dalam window "
        "dibagi seluruh alarm kritis, dengan nilai 0 bila tidak ada alarm. Recall adalah proporsi "
        "window uji dengan minimal satu alarm di dalam label. Rata-rata diberikan per fold.",
        "",
        *table(
            ["Window uji (UTC)", "σ latih", "Pengali", "Pintu <", "Gagal ≥", "k/σ", "Alarm kritis",
             "Di dalam label", "Precision", "Recall"],
            [[f"{window.start} – {window.end}", f"{sigma:.3f}", picked["multiplier"],
              picked["door_max_minutes"], picked["cooling_min_minutes"], picked["k_over_sigma"], count,
              inside, f"{precision:.3f}", f"{recall:.3f}"]
             for window, sigma, picked, count, inside, precision, recall in folds]
            + [["**Rata-rata**", "", "", "", "", "", "", "", f"**{precision_avg:.3f}**", f"**{recall_avg:.3f}**"]],
        ),
        "",
        f"**Precision {precision_avg:.3f} {precision_status} target 0,8. Recall {recall_avg:.3f}.** "
        "Hanya ada empat window pada satu seri NAB. Hasil ini belum mengukur kinerja pada boks ikan di lapangan.",
        "",
        f"Konfigurasi produksi tetap {production_config['excursion_sigma_multiplier']}σ, "
        f"pintu <{production_config['door_open_max_minutes']:g} menit, "
        f"gagal ≥{production_config['cooling_failure_min_minutes']:g} menit, k={production_config['cusum_k_c']} °C.",
        "",
        "## Grid model prediksi",
        "",
        *table(HEADER, [row_cells(f"`{version}`", outcome[version][0], r) for r in outcome[version][1]]),
        "",
        "## Penyesuaian inferensi untuk boks yang sudah dingin",
        "",
        "Pada Dataset A pengiriman mulai dari suhu panen lalu didinginkan, sehingga model memprediksi "
        "pendinginan pada pengiriman yang baru dimulai walau boks sudah dingin. Distribusi ikan segar "
        "umumnya berangkat dengan es, tetapi ada juga muatan yang masih hangat. Karena itu aturannya "
        f"mengikuti pengukuran: bila suhu pada jam pertama sudah ≤ {PRECOOLED_START_C:.0f} °C, waktu sejak "
        f"mulai diperlakukan minimal {PRECOOLED_ELAPSED_HOURS:.0f} jam; bila tidak, dipakai apa adanya. "
        "Semua sensor Dataset A mulai di atas ambang tersebut, sehingga evaluasi #108 tidak berubah.",
        "",
        "Dampak bila batas itu dikenakan pada baris rantai dingin Dataset A (MAE, °C):",
        "",
        *table(["Horizon", "Split", "Tanpa batas", "Dengan batas", "Persistence"], precooled_effect()),
        "",
        "Pada rantai dingin, selisih model dengan persistence jauh lebih kecil daripada angka "
        "keseluruhan #108, yang banyak ditopang fase prapendinginan.",
        "",
        "Detektor residual hanya menilai bacaan setelah boks pernah mencapai batas suhu atas produk.",
        "",
        "## Catatan",
        "",
        "- Pengaruh k: "
        + (
            "mengubah hasil pada sebagian kombinasi."
            if k_matters
            else "tidak ada. Setiap titik dalam simpangan sudah di atas pengali × σ > k, sehingga CUSUM "
            "selalu naik selama simpangan positif. k tetap disimpan sesuai rumus PRD §12.3."
        ),
        f"- σ Dataset A untuk seluruh baris validasi (termasuk prapendinginan dan excursion) adalah "
        f"{sigma_all:.3f} °C; tidak dipakai karena membuat ambang tumpul.",
        f"- Model prediksi dilatih pada rantai dingin 0-35 °C, sedangkan suhu mesin NAB berada di luar "
        "ragam itu. NAB hanya dipakai memilih parameter tanpa satuan, dengan σ NAB sendiri.",
        "- Pada NAB, residual model menghasilkan alarm di luar window lebih banyak daripada residual "
        "persistence (lihat tabel perbandingan). Residual model tetap dipakai sesuai PRD §12.3.",
        "- Perbandingan eksplorasi dan grid di atas masih memakai seri penuh. Nilai validasi memakai "
        "empat blok uji bergiliran. Window yang panjang dapat mempermudah pencapaian recall.",
        "- `ambient_temperature_system_failure.csv` tidak dipakai: interval 60 menit lebih panjang daripada "
        "durasi yang dikalibrasi.",
        "- Batas bawah σ dari derau sensor adalah tambahan di luar rumus PRD §12.3, disetujui karena σ "
        "validasi lebih kecil daripada derau sensor sehingga detektor sering salah memicu. Naikkan "
        "`sensor_noise_c` dan `sigma_c` bila sensor lapangan lebih berderau.",
        "",
    ]
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"Leave-one-window-out: precision={precision_avg:.3f}, recall={recall_avg:.3f}")
    for name, (sigma, _, default, best) in outcome.items():
        print(name, round(sigma, 3), "prd", default, "\n   best", best)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
