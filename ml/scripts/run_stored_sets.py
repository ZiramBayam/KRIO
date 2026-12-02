#!/usr/bin/env python3
"""Uji model tersimpan (dilatih pada Dataset C periode 2-3) pada C periode 1, D, dan MFED. Kaggle (GPU).

Dataset C periode 2-3 tidak diuji karena dipakai melatih. Keluaran:
stored_sets.csv (model, family, set, y, probability) dengan peluang tidak segar.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from ml.cv import dataset, study_data
from ml.cv.labels import binary_targets
from ml.scripts.run_evaluate_new import mbbe_predictions, prd_predictions


def test_frames(inputs: Path, workdir: Path) -> pd.DataFrame:
    """Foto uji dari tiga dataset dengan label dua kelas dan nama ujiannya."""
    fish = dataset.load_fish_eyes(inputs, workdir)
    fish = fish[fish["period"] == 1]
    groups = study_data.load(inputs, workdir)
    parts = [pd.DataFrame({"set": "C periode 1", "path": fish["path"], "y": binary_targets(fish["target"])})]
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
    args.output.mkdir(parents=True, exist_ok=True)
    frame = test_frames(args.inputs, args.workdir)
    print(frame.groupby(["set", "y"]).size().unstack(), flush=True)
    results = prd_predictions(frame, args.inputs) + mbbe_predictions(frame, args.inputs)
    merged = pd.concat(results).merge(frame, on="path", how="left") if results else pd.DataFrame()
    merged.drop(columns="path").to_csv(args.output / "stored_sets.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
