#!/usr/bin/env python3
"""Fitur beku untuk Dataset C periode 1 (475 foto mata), semua jenis ciri studi. Kaggle (GPU).

Periode 1 tidak pernah dipakai melatih, sehingga menjadi ujian untuk semua model.
Keluaran: c1_manifest.csv (path, y), features_arch/eye_C1/<ciri>.npy
"""
from __future__ import annotations

import argparse
from pathlib import Path

from ml.cv import dataset
from ml.cv.labels import binary_targets
from ml.cv.views import eye_view
from ml.scripts.run_evaluate_new import ARCHITECTURES, feature_jobs, save
from ml.scripts.run_explore_features import extract


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    fish = dataset.load_fish_eyes(args.inputs, args.workdir)
    fish = fish[fish["period"] == 1].reset_index(drop=True)
    fish["y"] = binary_targets(fish["target"])
    fish[["path", "y"]].to_csv(args.output / "c1_manifest.csv", index=False)
    print(len(fish), "foto;", fish["y"].mean(), "tidak segar", flush=True)
    folder = args.output / "features_arch" / "eye_C1"
    paths = fish["path"].tolist()
    for short, name in ARCHITECTURES.items():
        if not (folder / f"{short}-mata36.npy").exists():
            save(folder, f"{short}-mata36", extract(name, paths, lambda i: eye_view(i, 0.36)))
    for key, run in feature_jobs("eye_C1").items():
        if (folder / f"{key}.npy").exists():
            continue
        try:
            save(folder, key, run(paths))
        except Exception as error:  # noqa: BLE001 - satu jenis ciri gagal tidak menghentikan yang lain
            print(f"GAGAL {key}: {error}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
