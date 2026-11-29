#!/usr/bin/env python3
"""Diagnosis generalisasi antar sesi pemotretan (issue #73). Dijalankan di Kaggle.

Membedakan kesalahan pipeline dari pergeseran antar sesi, tanpa menyentuh set uji:
  1. model hasil latih dinilai pada data latih (pra-proses inferensi) dan validasi;
  2. kontrol: data latih diacak per gambar menjadi latih/tahan, lalu dilatih ulang.
     Foto dari sesi yang sama tersebar di kedua sisi, jadi angkanya optimistis.

Keluaran: cv_diagnosis.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch

from ml.cv import dataset, metrics, train

CONTROL_ARCH = "mobilenet_v2"
CONTROL_SEED = 42


def evaluate(model, frame, device) -> dict:
    logits, targets = train.predict_logits(model, train.make_loader(frame, 64, augment=False), device)
    return metrics.summarize(targets, logits.argmax(axis=1))


def load_best(path: Path, device: str):
    state = torch.load(path, map_location=device, weights_only=False)
    model = train.build_model(state["arch"], pretrained=False).to(device)
    model.load_state_dict(state["model"])
    return state, model


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    args = parser.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    frame = dataset.load_fish_eyes(args.inputs, args.workdir)
    train_set = frame[frame["split"] == "train"].reset_index(drop=True)
    validation = frame[frame["split"] == "validation"].reset_index(drop=True)

    report = {"device": device, "trained_runs": {}}
    for path in sorted(args.inputs.rglob("runs/*/best.pt")):
        _, model = load_best(path, device)
        report["trained_runs"][path.parent.name] = {
            "train": evaluate(model, train_set, device),
            "validation": evaluate(model, validation, device),
        }
        print(path.parent.name, {k: round(v["macro_f1"], 3) for k, v in report["trained_runs"][path.parent.name].items()}, flush=True)

    rng = np.random.default_rng(CONTROL_SEED)
    held = np.zeros(len(train_set), dtype=bool)
    for _, group in train_set.groupby(["species", "label"]):
        held[rng.choice(group.index.to_numpy(), size=max(len(group) * 15 // 100, 1), replace=False)] = True
    run_dir = args.workdir / "control"
    train.train_run(
        CONTROL_ARCH, CONTROL_SEED, train_set[~held].reset_index(drop=True),
        train_set[held].reset_index(drop=True), run_dir,
        train.Settings(head_epochs=3, finetune_epochs=10),
    )
    _, model = load_best(run_dir / "best.pt", device)
    report["random_split_control"] = {
        "arch": CONTROL_ARCH,
        "held_out_same_sessions": evaluate(model, train_set[held].reset_index(drop=True), device),
        "validation_other_session": evaluate(model, validation, device),
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "cv_diagnosis.json").write_text(json.dumps(report, indent=2) + "\n")
    control = report["random_split_control"]
    print("kontrol acak:", {k: round(control[k]["macro_f1"], 3) for k in ("held_out_same_sessions", "validation_other_session")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
