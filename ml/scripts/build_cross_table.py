#!/usr/bin/env python3
"""Susun tabel uji lintas dataset dari keluaran semua pekerjaan Kaggle.

Semua folder opsional; kelompok yang folder-nya tidak diberikan dilewati dan
disebutkan. Keluaran: cross_long.csv (satu baris per model dan ujian),
cross_table.csv (tabel dengan "-" pada data latih), cross_ranking.csv.
"""
from __future__ import annotations

import argparse
import glob
from pathlib import Path

import numpy as np
import pandas as pd

from ml.cv import crosstable, crossset


def load_swin(folder: Path, new: pd.DataFrame) -> list[dict]:
    manifest = pd.read_csv(next(folder.rglob("sets_manifest.csv")))
    truth = {name: part["y"].to_numpy() for name, part in manifest.groupby("set", sort=False)}
    rows = []
    for file in sorted(folder.rglob("predictions/*_new.npy")):
        slug = file.name[: -len("_new.npy")]
        sets_file = file.with_name(f"{slug}_sets.npz")
        if not sets_file.exists():
            print("tanpa ujian dataset kita:", slug)
            continue
        loaded = np.load(sets_file)
        rows += crosstable.swin_rows(slug, np.load(file)[:, 2], {k: loaded[k] for k in loaded.files}, truth,
                                     new["y"].to_numpy())
    return rows


def load_finetune(folder: Path, new: pd.DataFrame) -> list[dict]:
    c1 = pd.read_csv(next(folder.rglob("c1_manifest.csv")))["y"].to_numpy()
    rows = []
    for file in sorted(folder.rglob("new_predictions/*.npy")):
        other = file.parent.parent / "c1_predictions" / file.name
        if other.exists():
            rows += crosstable.finetune_rows(file.stem, np.load(file), new["y"].to_numpy(), np.load(other), c1)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fit", nargs="*", type=Path, default=[], help="folder keluaran evaluate-all-sets")
    parser.add_argument("--stored", type=Path, help="folder keluaran stored-sets")
    parser.add_argument("--deep-new", type=Path, help="folder keluaran evaluate-new (deep_predictions.csv)")
    parser.add_argument("--external", type=Path, help="folder keluaran external-sets")
    parser.add_argument("--external-new", type=Path, help="folder keluaran external-new")
    parser.add_argument("--swin", type=Path, help="folder keluaran replicate (--new --sets)")
    parser.add_argument("--finetune", type=Path, help="folder keluaran optimize-eye (--new --c1)")
    parser.add_argument("--new-manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    new = pd.read_csv(args.new_manifest)
    parts, skipped = [], []
    for folder in args.fit:
        parts += [pd.read_csv(f) for f in sorted(glob.glob(str(folder / "**" / "all_sets_*.csv"), recursive=True))]
    rows: list[dict] = []
    if args.stored and args.deep_new:
        rows += crosstable.stored_rows(pd.read_csv(next(args.stored.rglob("stored_sets.csv"))),
                                       pd.read_csv(next(args.deep_new.rglob("deep_predictions.csv"))), new)
    else:
        skipped.append("model tersimpan")
    if args.external and args.external_new:
        rows += crosstable.external_rows(pd.read_csv(next(args.external.rglob("external_sets.csv"))),
                                         pd.read_csv(next(args.external_new.rglob("external_new.csv"))))
    else:
        skipped.append("model pihak lain")
    rows += load_swin(args.swin, new) if args.swin else []
    rows += load_finetune(args.finetune, new) if args.finetune else []
    skipped += [n for n, v in (("Swin-Tiny", args.swin), ("ConvNeXt latih ulang", args.finetune)) if not v]
    long = pd.concat([*parts, pd.DataFrame(rows)], ignore_index=True)
    args.out.mkdir(parents=True, exist_ok=True)
    long.to_csv(args.out / "cross_long.csv", index=False)
    table = crossset.wide(long)
    crossset.render(table).to_csv(args.out / "cross_table.csv", index=False)
    crossset.ranking(table).pipe(crossset.render).to_csv(args.out / "cross_ranking.csv", index=False)
    missing = crossset.gaps(long)
    print(len(table), "model;", int(table["diurutkan"].sum()), "layak diurutkan; dilewati:", skipped or "tidak ada")
    print("sel yang seharusnya terisi tetapi kosong:", len(missing), missing[:5])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
