#!/usr/bin/env python3
"""Model MobileNetV2 pihak lain pada C (periode 1 dan 2-3), D, dan MFED. Kaggle (CPU).

Hanya inferensi untuk evaluasi; bobot tidak disimpan. Keluaran: external_sets.csv
(set, y, dan peluang tidak segar untuk tiap ukuran potongan tengah).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from ml.cv import dataset, study_data
from ml.cv.labels import binary_targets
from ml.scripts.run_external_model import CROPS, batches, load_model


def test_frames(inputs: Path, workdir: Path) -> pd.DataFrame:
    fish = dataset.load_fish_eyes(inputs, workdir)
    parts = [pd.DataFrame({"set": np.where(fish["period"] == 1, "C periode 1", "C periode 2-3"),
                           "path": fish["path"], "y": binary_targets(fish["target"])})]
    groups = study_data.load(inputs, workdir)
    for name, group in (("D", "eye_D_mata"), ("MFED", "eye_MFED")):
        frame, y = groups[group]
        parts.append(pd.DataFrame({"set": name, "path": frame["path"].to_numpy(), "y": y}))
    return pd.concat(parts, ignore_index=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    args = parser.parse_args()
    args.workdir.mkdir(parents=True, exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)
    frame = test_frames(args.inputs, args.workdir)
    model = load_model(args.workdir)
    for crop in CROPS:
        parts = [model.predict_on_batch(batch) for batch in batches(frame["path"].tolist(), crop)]
        frame[f"peluang_potongan_{crop}"] = np.concatenate([np.asarray(p).reshape(-1) for p in parts])
        print("selesai potongan", crop, flush=True)
    frame.drop(columns="path").to_csv(args.output / "external_sets.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
