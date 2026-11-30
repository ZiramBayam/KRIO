#!/usr/bin/env python3
"""Evaluasi akhir klasifikasi kesegaran dan ekspor ONNX (issue #73). Dijalankan di Kaggle.

Pemilihan arsitektur, temperature, dan ambang keyakinan memakai validasi.
Uji Dataset C dan Dataset D dipakai hanya untuk melaporkan.

Keluaran di --output:
  - models/cv-eye-v1.onnx, models/metadata.json
  - cv_eye_evaluation.md, cv_metrics.json, figures/*.png
  - history/*.json (riwayat latih tiap run)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import statistics
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch

from ml.cv import analysis, baselines, dataset, metrics, preprocess, selection, sources, train
from ml.cv.labels import CLASSES
from ml.cv.report import table
from ml.scripts.run_train_cv import SEEDS

MODEL_VERSION = "cv-eye-v1"
REPORTS = Path(__file__).resolve().parents[1] / "reports"


def logits_for(run_dir: Path, arch: str, frames: dict[str, pd.DataFrame], device: str) -> dict:
    model = train.build_model(arch, pretrained=False).to(device)
    model.load_state_dict(torch.load(run_dir / "best.pt", map_location=device, weights_only=False)["model"])
    return {
        name: train.predict_logits(model, train.make_loader(frame, 64, augment=False), device)[0]
        for name, frame in frames.items()
    }


def export_onnx(run_dir: Path, arch: str, path: Path, sample: pd.DataFrame) -> float:
    """Ekspor model lalu kembalikan selisih logit terbesar terhadap PyTorch."""
    import onnxruntime

    model = train.build_model(arch, pretrained=False)
    model.load_state_dict(torch.load(run_dir / "best.pt", map_location="cpu", weights_only=False)["model"])
    model.eval()
    from PIL import Image

    batch = np.stack([preprocess.to_array(Image.open(p)) for p in sample["path"]])
    torch.onnx.export(
        model,
        torch.from_numpy(batch[:1]),
        str(path),
        input_names=["image"],
        output_names=["logits"],
        dynamic_axes={"image": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=17,
        dynamo=False,
    )
    session = onnxruntime.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    exported = session.run(None, {"image": batch})[0]
    with torch.inference_mode():
        expected = model(torch.from_numpy(batch)).numpy()
    return float(np.abs(exported - expected).max())


def score_row(name: str, result: dict) -> list:
    return [
        name,
        result["n"],
        f"{result['macro_f1']:.3f}",
        f"{result['accuracy']:.3f}",
        *[f"{result['f1'][c]:.3f}" for c in CLASSES],
    ]


SCORE_HEADER = ["Model", "Foto", "Macro-F1", "Akurasi", *[f"F1 {c}" for c in CLASSES]]


def confusion_figure(matrices: dict[str, list], path: Path) -> None:
    fig, axes = plt.subplots(1, len(matrices), figsize=(4.6 * len(matrices), 4.2))
    for ax, (title, matrix) in zip(np.atleast_1d(axes), matrices.items()):
        values = np.array(matrix)
        share = values / np.maximum(values.sum(axis=1, keepdims=True), 1)
        ax.imshow(share, cmap="Blues", vmin=0, vmax=1)
        for (row, column), count in np.ndenumerate(values):
            ax.text(column, row, count, ha="center", va="center", color="white" if share[row, column] > 0.5 else "black")
        ax.set_xticks(range(len(CLASSES)), CLASSES, rotation=30, ha="right")
        ax.set_yticks(range(len(CLASSES)), CLASSES)
        ax.set_title(title)
        ax.set_xlabel("prediksi")
        ax.set_ylabel("sebenarnya")
    fig.tight_layout()
    fig.savefig(path, dpi=100)
    plt.close(fig)


def mean_sd(values: list[float]) -> str:
    spread = statistics.stdev(values) if len(values) > 1 else 0.0
    return f"{statistics.mean(values):.3f} ± {spread:.3f}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    parser.add_argument("--rejected", type=Path, help="CSV berkolom file: potongan D yang ditolak")
    args = parser.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    out = args.output
    for folder in ("models", "figures", "history"):
        (out / folder).mkdir(parents=True, exist_ok=True)

    summary_paths = sorted(args.inputs.rglob("train_summary.json"))
    summaries = [json.loads(path.read_text()) for path in summary_paths]
    expected = {(a, s) for a in train.ARCHITECTURES for s in SEEDS}
    runs = selection.combine_summaries(summaries, expected)
    run_dirs = {
        (done.parent.name): done.parent for done in args.inputs.rglob("runs/*/done.json")
    }

    fish = dataset.load_fish_eyes(args.inputs, args.workdir)
    rejected = set(pd.read_csv(args.rejected)["file"]) if args.rejected else set()
    dafif = dataset.load_dafif(args.inputs, rejected)
    parts = {name: group.reset_index(drop=True) for name, group in fish.groupby("split")}
    early = dafif[dafif["in_c_day_range"].astype(bool)].reset_index(drop=True)
    frames = {"validation": parts["validation"], "test": parts["test"], "dafif": dafif, "dafif_1_6": early}
    targets = {name: frame["target"].to_numpy() for name, frame in frames.items()}

    chosen = selection.select_run(runs)
    arch, seed = chosen["arch"], chosen["seed"]
    per_seed = {}
    for run in (r for r in runs if r["arch"] == arch):
        per_seed[run["seed"]] = logits_for(run_dirs[f"{arch}_seed{run['seed']}"], arch, frames, device)
    logits = per_seed[seed]

    temperature = metrics.fit_temperature(logits["validation"], targets["validation"])
    calibrated = {name: metrics.softmax(value, temperature) for name, value in logits.items()}
    threshold = metrics.choose_threshold(calibrated["validation"], targets["validation"])

    train_y = parts["train"]["target"].to_numpy()
    features = {name: baselines.features_for(frame["path"].tolist()) for name, frame in frames.items()}
    colour = baselines.HsvClassifier().fit(
        baselines.features_for(parts["train"]["path"].tolist()), train_y,
        features["validation"], targets["validation"],
        lambda actual, predicted: metrics.summarize(actual, predicted)["macro_f1"],
    )

    results = {}
    for name in frames:
        results[name] = {
            MODEL_VERSION: metrics.summarize(targets[name], logits[name].argmax(axis=1)),
            "baseline-mayoritas": metrics.summarize(targets[name], baselines.majority(train_y, len(targets[name]))),
            "baseline-hsv": metrics.summarize(targets[name], colour.predict(features[name])),
        }
    base_test = {k: v for k, v in results["test"].items() if k != MODEL_VERSION}
    accepted = selection.passes(results["test"][MODEL_VERSION], base_test)

    calibration = {}
    for name in ("test", "dafif"):
        confidence = calibrated[name].max(axis=1)
        kept = confidence >= threshold
        correct = calibrated[name].argmax(axis=1) == targets[name]
        calibration[name] = {
            "ece_before": metrics.expected_calibration_error(metrics.softmax(logits[name]), targets[name]),
            "ece_after": metrics.expected_calibration_error(calibrated[name], targets[name]),
            "kept_share": float(kept.mean()),
            "kept_accuracy": float(correct[kept].mean()) if kept.any() else None,
        }

    model_file = f"{MODEL_VERSION}.onnx"
    difference = export_onnx(
        run_dirs[f"{arch}_seed{seed}"], arch, out / "models" / model_file, parts["test"].head(16)
    )
    if difference > 1e-3:
        raise SystemExit(f"keluaran ONNX berbeda dari PyTorch: {difference}")
    model_path = out / "models" / model_file
    metadata = {
        "model_version": MODEL_VERSION,
        "model_file": model_file,
        "status": "dipakai" if accepted else "tidak dipakai: kalah dari baseline",
        "architecture": arch,
        "seed": seed,
        "classes": list(CLASSES),
        "input": {"size": preprocess.INPUT_SIZE, "mean": preprocess.MEAN, "std": preprocess.STD, "layout": "NCHW RGB"},
        "temperature": temperature,
        "low_confidence_threshold": threshold,
        "trained_on": date.today().isoformat(),
        "train_git_ref": next(r["git_ref"] for r in runs if (r["arch"], r["seed"]) == (arch, seed)),
        "evaluation_git_ref": os.environ.get("KRIO_REF"),
        "datasets": {
            source.key: {"doi": source.doi, "license": source.license}
            for source in (sources.FISH_EYES, sources.DAFIF)
        },
        "sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(),
        "onnx_max_logit_difference": difference,
        "meaning": "Perkiraan kesegaran berbasis hari penyimpanan; belum divalidasi uji organoleptik.",
        "test_fish_eyes": results["test"][MODEL_VERSION],
        "external_dafif": results["dafif"][MODEL_VERSION],
    }
    (out / "models" / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    (out / "cv_metrics.json").write_text(
        json.dumps({"selection": chosen, "results": results, "calibration": calibration}, indent=2) + "\n"
    )
    for run in runs:
        name = f"{run['arch']}_seed{run['seed']}"
        shutil.copy(run_dirs[name] / "history.json", out / "history" / f"{name}.json")

    confusion_figure(
        {"Uji C": results["test"][MODEL_VERSION]["confusion"], "Ujian luar D": results["dafif"][MODEL_VERSION]["confusion"]},
        out / "figures" / "cv_eye_confusion.png",
    )

    seed_rows = []
    for run in runs:
        seed_rows.append(
            [
                run["arch"], run["seed"], run["best"]["stage"], run["best"]["epoch"],
                f"{run['best']['validation_loss']:.4f}", f"{run['best']['validation_macro_f1']:.3f}",
            ]
        )

    def group_rows(name: str, column: str) -> list[list]:
        frame = frames[name]
        predicted = logits[name].argmax(axis=1)
        rows = []
        for value, group in frame.groupby(column):
            index = group.index.to_numpy()
            score = metrics.summarize(targets[name][index], predicted[index])
            shares = np.bincount(predicted[index], minlength=len(CLASSES)) / len(index)
            rows.append(
                [value, len(index), f"{score['macro_f1']:.3f}", f"{score['accuracy']:.3f}",
                 *[f"{share:.0%}" for share in shares]]
            )
        return rows

    group_header = ["Foto", "Macro-F1", "Akurasi", *[f"Diprediksi {c}" for c in CLASSES]]
    # Satu hari hanya berisi satu kelas, sehingga macro-F1 per hari tidak bermakna.
    day_header = ["Hari", "Foto", "Akurasi", *[f"Diprediksi {c}" for c in CLASSES]]
    day_rows = [[row[0], row[1], *row[3:]] for row in group_rows("dafif", "day")]
    titles = {
        "test": "Uji Dataset C (periode yang tidak dilihat)",
        "validation": "Validasi Dataset C",
        "dafif": "Ujian luar Dataset D, semua hari",
        "dafif_1_6": "Ujian luar Dataset D, hari 1-6",
    }
    seed_scores = {
        name: [metrics.summarize(targets[name], value[name].argmax(axis=1))["macro_f1"] for value in per_seed.values()]
        for name in titles
    }
    lines = [
        "# Klasifikasi kesegaran dari mata ikan (#73)",
        "",
        "Reproduksi: notebook `ml/notebooks/07_train_cv.ipynb` lalu `08_evaluate_cv.ipynb`.",
        "",
        f"- Model: **`{MODEL_VERSION}`**, {arch}, seed {seed}.",
        f"- Status: **{metadata['status']}** (aturan PRD §12.5: macro-F1 uji C harus mengalahkan kedua baseline).",
        f"- Temperature {temperature:.3f}; ambang keyakinan rendah {threshold:.2f} (keduanya dari validasi).",
        f"- ONNX dibandingkan dengan PyTorch pada 16 gambar: selisih logit terbesar {difference:.2e}.",
        "",
        "Keluaran model adalah **perkiraan kesegaran berbasis hari penyimpanan**, bukan penilaian "
        "setara SNI 2729.",
        "",
    ]
    for name in ("test", "dafif", "dafif_1_6", "validation"):
        lines += [
            f"## {titles[name]}",
            "",
            *table(SCORE_HEADER, [score_row(f"`{k}`", v) for k, v in results[name].items()]),
            "",
            f"Macro-F1 {arch} di {len(per_seed)} seed: {mean_sd(seed_scores[name])}.",
            "",
        ]
    lines += [
        "![Confusion matrix](figures/cv_eye_confusion.png)",
        "",
        "## Per spesies, uji C",
        "",
        *table(["Spesies", *group_header], group_rows("test", "species")),
        "",
        "## Per spesies, ujian luar D",
        "",
        *table(["Spesies", *group_header], group_rows("dafif", "species")),
        "",
        "## Per hari penyimpanan, ujian luar D",
        "",
        *table(day_header, day_rows),
        "",
        "## Skor keyakinan",
        "",
        *table(
            ["Data", "ECE sebelum", "ECE sesudah", "Porsi ≥ ambang", "Akurasi pada porsi itu"],
            [
                [titles[n], f"{c['ece_before']:.3f}", f"{c['ece_after']:.3f}", f"{c['kept_share']:.1%}",
                 "-" if c["kept_accuracy"] is None else f"{c['kept_accuracy']:.3f}"]
                for n, c in calibration.items()
            ],
        ),
        "",
        "## Pemilihan",
        "",
        "Arsitektur dipilih dari rata-rata macro-F1 validasi (selisih ≤ 0,005: yang lebih ringan), "
        "lalu seed terbaik. Bobot tiap run diambil saat loss validasi terendah.",
        "",
        *table(["Arsitektur", "Seed", "Tahap", "Epoch", "Loss validasi", "Macro-F1 validasi"], seed_rows),
        "",
        *analysis.explanation(fish, REPORTS),
        "## Limitasi",
        "",
        "- Label Dataset C berasal dari hari penyimpanan; uji organoleptik tidak disebutkan.",
        "- Validasi dan uji C masing-masing hanya dua spesies; asal ikan tidak diketahui.",
        "- Label Dataset D perkiraan dari hari penyimpanan; uji organoleptik di sana dilakukan pada ikan lain.",
        f"- D berasal dari 30 ikan yang difoto berulang. Potongan mata dibuat otomatis; "
        f"{len(rejected)} potongan ditolak saat pemeriksaan.",
        "- Hanya foto mata; belum ada data insang, daging, atau foto ponsel pengguna KRIO.",
        "",
    ]
    (out / "cv_eye_evaluation.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"{MODEL_VERSION}: {metadata['status']}")
    for name in titles:
        print(name, {k: round(v["macro_f1"], 3) for k, v in results[name].items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
