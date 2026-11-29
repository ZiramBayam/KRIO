#!/usr/bin/env python3
"""Eksplorasi ketahanan antar sesi pada validasi (issue #73). Dijalankan di Kaggle.

Melatih MobileNetV2 (seed 42) dengan beberapa variasi augmentasi dan normalisasi
warna. Hanya memakai data latih dan validasi; set uji tidak disentuh.

Keluaran: cv_variants.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageOps
from torchvision.transforms import v2

from ml.cv import dataset, train

ARCH, SEED = "mobilenet_v2", 42


def grayworld(image: Image.Image) -> Image.Image:
    values = np.asarray(image, np.float32)
    mean = values.reshape(-1, 3).mean(0)
    values = values * mean.mean() / np.maximum(mean, 1)
    return Image.fromarray(values.clip(0, 255).astype(np.uint8))


def grayworld_contrast(image: Image.Image) -> Image.Image:
    return ImageOps.autocontrast(grayworld(image), cutoff=1)


def grayscale(image: Image.Image) -> Image.Image:
    return ImageOps.autocontrast(ImageOps.grayscale(image), cutoff=1).convert("RGB")


BASE_AUGMENTATION = train.augmentation


def colour_jitter() -> v2.Compose:
    steps = list(BASE_AUGMENTATION().transforms)
    steps[3] = v2.ColorJitter(brightness=0.4, contrast=0.4, saturation=0.5, hue=0.08)
    return v2.Compose(steps)


def strong_augmentation() -> v2.Compose:
    steps = list(BASE_AUGMENTATION().transforms)
    steps[0] = v2.RandomResizedCrop(224, scale=(0.5, 1.0), ratio=(0.8, 1.25), antialias=True)
    steps[3] = v2.ColorJitter(brightness=0.5, contrast=0.5, saturation=0.6, hue=0.1)
    steps.insert(4, v2.RandomGrayscale(p=0.2))
    return v2.Compose(steps)


VARIANTS = {
    "acuan": (None, BASE_AUGMENTATION, train.Settings()),
    "jitter-warna": (None, colour_jitter, train.Settings()),
    "augmentasi-kuat": (None, strong_augmentation, train.Settings()),
    "gray-world": (grayworld, BASE_AUGMENTATION, train.Settings()),
    "gray-world+kontras+jitter": (grayworld_contrast, colour_jitter, train.Settings()),
    "abu-abu": (grayscale, BASE_AUGMENTATION, train.Settings()),
    "hanya-kepala": (None, BASE_AUGMENTATION, train.Settings(head_epochs=15, finetune_epochs=0)),
}


def converted(frame: pd.DataFrame, folder: Path, convert) -> pd.DataFrame:
    """Salinan data dengan gambar yang sudah dinormalkan."""
    if convert is None:
        return frame
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for path in frame["path"]:
        destination = folder / Path(path).name
        if not destination.exists():
            with Image.open(path) as image:
                convert(image.convert("RGB")).save(destination, quality=95)
        paths.append(str(destination))
    return frame.assign(path=paths)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    args = parser.parse_args()
    frame = dataset.load_fish_eyes(args.inputs, args.workdir)
    frame = frame[frame["split"].isin(["train", "validation"])].reset_index(drop=True)
    results = {}
    for name, (convert, augmentation, settings) in VARIANTS.items():
        data = converted(frame, args.workdir / name, convert)
        parts = {split: group.reset_index(drop=True) for split, group in data.groupby("split")}
        train.augmentation = augmentation
        run = args.workdir / "variants" / name
        train.train_run(ARCH, SEED, parts["train"], parts["validation"], run, settings)
        history = json.loads((run / "history.json").read_text())
        best = json.loads((run / "done.json").read_text())["best"]
        results[name] = {
            "macro_f1_at_best_loss": best["validation_macro_f1"],
            "loss": best["validation_loss"],
            "highest_macro_f1": max(row["validation_macro_f1"] for row in history),
            "last_macro_f1": history[-1]["validation_macro_f1"],
            "epochs": len(history),
        }
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "cv_variants.json").write_text(json.dumps(results, indent=1) + "\n")
        print(name, results[name], flush=True)
    train.augmentation = BASE_AUGMENTATION
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
