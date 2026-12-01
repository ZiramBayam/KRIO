#!/usr/bin/env python3
"""Bandingkan beberapa model ONNX kesegaran pada foto mata berlabel yang sama.

Foto disusun dalam folder kelas. Contoh dengan struktur `belahan/kelas/foto`:

    python3 -m ml.scripts.compare_models \
        --model v2=cv-eye-v2.onnx --model v3=cv-eye-v3.onnx \
        --data folder_dataset --fresh eye-fresh --spoiled eye-non-fresh \
        --out hasil.csv

`--fresh` dan `--spoiled` adalah nama folder kelas (di kedalaman berapa pun di
bawah `--data`); folder di atasnya dianggap nama kelompok (mis. train, valid,
test) dan dilaporkan terpisah. Foto harus close-up satu mata. Butuh onnxruntime.
Skor memakai ambang 0,5 untuk semua model.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from ml.cv import compare
from ml.cv.final import THRESHOLD, FinalFreshnessModel

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def list_photos(root: Path, fresh: str, spoiled: str) -> pd.DataFrame:
    rows = []
    for folder in sorted(p for p in root.rglob("*") if p.is_dir() and p.name in (fresh, spoiled)):
        label = int(folder.name == spoiled)
        for photo in sorted(p for p in folder.iterdir() if p.suffix.lower() in EXTENSIONS):
            rows.append({"path": str(photo), "label": label, "group": folder.parent.name})
    if not rows:
        raise SystemExit(f"tidak ada foto di folder {fresh!r} atau {spoiled!r} di bawah {root}")
    return pd.DataFrame(rows)


def parse_models(items: list[str]) -> dict[str, Path]:
    models = {}
    for item in items:
        name, _, path = item.partition("=")
        if not path or not Path(path).exists():
            raise SystemExit(f"--model harus berbentuk nama=berkas.onnx yang ada: {item}")
        models[name] = Path(path)
    return models


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", action="append", required=True, help="nama=berkas.onnx, boleh diulang")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--fresh", default="fresh", help="nama folder kelas segar")
    parser.add_argument("--spoiled", default="not_fresh", help="nama folder kelas tidak segar")
    parser.add_argument("--out", type=Path, help="simpan peluang tiap foto (CSV)")
    parser.add_argument("--unique", action="store_true", help="satu foto per nama dasar Roboflow (sebelum .rf.)")
    parser.add_argument("--groups", nargs="+", help="hanya kelompok ini (mis. valid test); bawaan semua")
    args = parser.parse_args()

    models = {name: FinalFreshnessModel(path, version=name) for name, path in parse_models(args.model).items()}
    frame = list_photos(args.data, args.fresh, args.spoiled)
    if args.groups:
        frame = frame[frame["group"].isin(args.groups)].reset_index(drop=True)
        if frame.empty:
            raise SystemExit(f"kelompok {args.groups} tidak ditemukan")
    if args.unique:
        frame = frame.assign(base=frame["path"].map(lambda p: Path(p).name.split(".rf.")[0]))
        frame = frame.drop_duplicates(["group", "label", "base"]).drop(columns="base")
    probabilities = {name: [] for name in models}
    for number, path in enumerate(frame["path"], 1):
        with Image.open(path) as image:
            for name, model in models.items():
                probabilities[name].append(model.classify(image)["probability_not_fresh"])
        if number % 100 == 0:
            print(f"{number}/{len(frame)} foto", flush=True)
    for name, values in probabilities.items():
        frame[f"peluang_{name}"] = values
    if args.out:
        frame.to_csv(args.out, index=False)

    for group, part in [("semua kelompok", frame), *frame.groupby("group")]:
        truth = part["label"].to_numpy()
        base = compare.majority(truth)
        print(f"\n== {group}: {len(part)} foto, {int(truth.sum())} tidak segar | tebak mayoritas "
              f"akurasi {base['accuracy']:.3f} macro-F1 {base['macro_f1']:.3f}")
        print(f"{'model':8s} {'akurasi':>8s} {'macro-F1':>9s} {'akur.seimbang':>14s} {'AUC':>6s} "
              f"{'segar benar':>12s} {'tdk segar tertangkap':>21s}")
        for name in models:
            r = compare.scores(truth, part[f"peluang_{name}"].to_numpy(), THRESHOLD)
            print(f"{name:8s} {r['accuracy']:8.3f} {r['macro_f1']:9.3f} {r['balanced_accuracy']:14.3f} "
                  f"{r['auc']:6.3f} {r['recall_fresh']:12.3f} {r['recall_not_fresh']:21.3f}")
        names = list(models)
        if len(names) == 2:
            same = compare.agreement(part[f"peluang_{names[0]}"], part[f"peluang_{names[1]}"], THRESHOLD)
            print(f"tebakan sama antara {names[0]} dan {names[1]}: {same:.1%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
