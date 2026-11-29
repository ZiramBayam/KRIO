#!/usr/bin/env python3
"""Gabungkan keluaran run paralel persiapan Dataset D (issue #72).

    python3 -m ml.scripts.merge_dafif --inputs <folder unduhan> --output <folder>

Menulis dafif_manifest.csv, dataset_d_eda.md, crops/, dan sheets/ gabungan.
Gagal bila ada foto ganda atau jumlahnya tidak sama dengan --expected.
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import pandas as pd

from ml.scripts.run_prepare_dafif import write_outputs, write_sheets


def merge_manifests(frames: list[pd.DataFrame], expected: int) -> pd.DataFrame:
    merged = pd.concat(frames, ignore_index=True)
    duplicated = merged["source_path"].duplicated().sum()
    if duplicated:
        raise ValueError(f"{duplicated} foto muncul lebih dari sekali")
    if len(merged) != expected:
        raise ValueError(f"jumlah foto {len(merged)}, seharusnya {expected}")
    return merged


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected", type=int, default=2536)
    args = parser.parse_args()
    manifests = sorted(args.inputs.rglob("dafif_manifest.csv"))
    merged = merge_manifests([pd.read_csv(path) for path in manifests], args.expected)
    (args.output / "crops").mkdir(parents=True, exist_ok=True)
    for path in manifests:
        shutil.copytree(path.parent / "crops", args.output / "crops", dirs_exist_ok=True)
    frame = write_outputs(merged.to_dict("records"), args.expected, args.output)
    write_sheets(frame, args.output)
    print(f"{len(manifests)} bagian, {len(frame)} foto, {int(frame['eye_found'].sum())} mata terdeteksi")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
