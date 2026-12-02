#!/usr/bin/env python3
"""Model MobileNetV2 pihak lain (repositori GitHub, tanpa lisensi) pada dataset mata baru. Kaggle (CPU).

Hanya inferensi untuk evaluasi; bobot tidak disimpan. Hasil: external_new.csv
(peluang tidak segar tiap foto untuk beberapa ukuran potongan tengah).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from ml.cv import newset
from ml.scripts.run_external_model import CROPS, batches, load_model


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    args = parser.parse_args()
    args.workdir.mkdir(parents=True, exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)
    new = newset.load_new(args.inputs)
    model = load_model(args.workdir)
    frame = new.copy()
    for crop in CROPS:
        parts = [model.predict_on_batch(batch) for batch in batches(new["path"].tolist(), crop)]
        frame[f"peluang_potongan_{crop}"] = np.concatenate([np.asarray(p).reshape(-1) for p in parts])
        print("selesai potongan", crop, flush=True)
    frame.to_csv(args.output / "external_new.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
