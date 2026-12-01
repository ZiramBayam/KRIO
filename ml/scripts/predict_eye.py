#!/usr/bin/env python3
"""Tebak kesegaran dari foto close-up mata ikan memakai model final.

    python3 -m ml.scripts.predict_eye --model cv-eye-v2.onnx foto1.jpg folder_foto/

Foto harus close-up satu mata dengan mata di tengah bingkai. Butuh onnxruntime.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image

from ml.cv.final import FinalFreshnessModel

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def collect(inputs: list[Path]) -> list[Path]:
    paths: list[Path] = []
    for item in inputs:
        if item.is_dir():
            paths += sorted(p for p in item.rglob("*") if p.suffix.lower() in EXTENSIONS)
        else:
            paths.append(item)
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True, help="berkas cv-eye-v2.onnx")
    parser.add_argument("images", type=Path, nargs="+", help="foto atau folder foto")
    args = parser.parse_args()
    model = FinalFreshnessModel(args.model)
    probabilities = []
    print(f"{'kelas':12s} {'peluang tidak segar':>20s}  foto")
    for path in collect(args.images):
        with Image.open(path) as image:
            result = model.classify(image)
        probabilities.append(result["probability_not_fresh"])
        note = " (kurang yakin)" if result["low_confidence"] else ""
        print(f"{result['freshness_class']:12s} {result['probability_not_fresh']:20.3f}  {path}{note}")
    if len(probabilities) > 1:
        mean = sum(probabilities) / len(probabilities)
        print(f"rata-rata {len(probabilities)} foto: peluang tidak segar {mean:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
