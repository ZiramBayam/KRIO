#!/usr/bin/env python3
"""Uji semua model yang masih tersimpan pada dataset mata baru, dan siapkan fitur. Kaggle (GPU).

Dataset baru: `abdullah525/fish-freshness-new-dataset` (label = nama folder).
Tahap:
  1. model dari checkpoint: MobileNetV2 dan EfficientNet-B0 (3 kelas, dilatih pada
     Dataset C), MB-BE dan ResNet50 (replikasi MB-BE) -> peluang tidak segar;
  2. fitur beku untuk dataset baru (semua jenis ciri studi sebelumnya, ditambah
     beberapa arsitektur dengan area mata radius 0,36) dan fitur arsitektur
     tambahan untuk Dataset C, MFED, dan mata D;
  3. klasifikasi tanpa latihan (SigLIP 2).

Keluaran: new_manifest.csv, deep_predictions.csv, features_arch/<kelompok>/<ciri>.npy,
zero_shot.json
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from ml.cv import baselines, newset, preprocess, study_data
from ml.cv.views import eye_view
from ml.scripts.run_binary_study import BACKBONES, Recorder, zero_shot
from ml.scripts.run_explore_features import extract
from ml.scripts.run_extract_more import jobs

ARCHITECTURES = {
    "swin-tiny": "swin_tiny_patch4_window7_224.ms_in22k_ft_in1k",
    "swin-tiny-1k": "swin_tiny_patch4_window7_224.ms_in1k",
    "resnet50": "resnet50.a1_in1k",
    "efficientnet-b0": "efficientnet_b0.ra_in1k",
    "mobilenetv2": "mobilenetv2_100.ra_in1k",
    "convnext-tiny": "convnext_tiny.fb_in22k_ft_in1k",
    "convnext-small": "convnext_small.fb_in22k_ft_in1k",
}
GROUPS = ("eye_NEW", "eye_C", "eye_MFED", "eye_D_mata")


def batches(paths: list[str], make, size: int = 64):
    for start in range(0, len(paths), size):
        rows = []
        for path in paths[start : start + size]:
            with Image.open(path) as image:
                rows.append(make(image))
        yield np.stack(rows)


def prd_predictions(frame: pd.DataFrame, inputs: Path) -> list[pd.DataFrame]:
    """MobileNetV2 dan EfficientNet-B0 (3 kelas) dari tiap `runs/<arsitektur>_seed<n>/best.pt`."""
    import torch

    from ml.cv import train

    results = []
    for checkpoint in sorted(inputs.rglob("best.pt")):
        match = re.fullmatch(r"(mobilenet_v2|efficientnet_b0)_seed(\d+)", checkpoint.parent.name)
        if not match:
            continue
        arch, seed = match.groups()
        model = train.build_model(arch, pretrained=False)
        model.load_state_dict(torch.load(checkpoint, map_location="cpu", weights_only=False)["model"])
        model.eval().cuda()
        parts = []
        for batch in batches(frame["path"].tolist(), preprocess.to_array):
            with torch.inference_mode():
                parts.append(model(torch.from_numpy(batch).cuda()).float().softmax(1).cpu().numpy())
        p3 = np.concatenate(parts)
        source = next((p.name for p in checkpoint.parents if p.name.startswith("krio-")), "?")
        results.append(pd.DataFrame({"model": f"{arch} seed {seed} ({source})", "family": "PRD 3 kelas, Dataset C",
                                     "path": frame["path"], "probability": p3[:, 2]}))
        print("selesai", results[-1]["model"].iloc[0], flush=True)
    return results


def mbbe_predictions(frame: pd.DataFrame, inputs: Path) -> list[pd.DataFrame]:
    """MB-BE dan ResNet50 dari `mbbe_runs/<model>__<skenario>/best.pt` yang masih ada."""
    import torch

    from ml.scripts.run_mbbe import Images, build

    results = []
    for checkpoint in sorted(inputs.rglob("best.pt")):
        if checkpoint.parent.parent.name != "mbbe_runs":
            continue
        name, _, scenario = checkpoint.parent.name.partition("__")
        classes = 24 if scenario == "paper-24" else 3
        model, mean, std = build(name, classes)
        model.load_state_dict(torch.load(checkpoint, map_location="cpu", weights_only=False)["model"])
        model.eval().cuda()
        data = Images(frame["path"], np.zeros(len(frame), int), mean, std, False)
        parts = []
        for start in range(0, len(data), 64):
            batch = torch.stack([data[i][0] for i in range(start, min(start + 64, len(data)))]).cuda()
            with torch.inference_mode():
                parts.append(model(batch).float().softmax(1).cpu().numpy())
        probabilities = np.concatenate(parts)
        spoiled = probabilities[:, 2::3].sum(1) if classes == 24 else probabilities[:, 2]
        results.append(pd.DataFrame({"model": f"{name} {scenario}", "family": "replikasi MB-BE, Dataset C",
                                     "path": frame["path"], "probability": spoiled}))
        print("selesai", results[-1]["model"].iloc[0], flush=True)
    return results


def save(folder: Path, key: str, features: np.ndarray) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    np.save(folder / f"{key}.npy", np.nan_to_num(features.astype(np.float32)))
    print("fitur", folder.name, key, features.shape, flush=True)


def feature_jobs(group: str) -> dict:
    """Semua jenis ciri studi sebelumnya yang dihitung dari foto mata apa adanya."""
    todo = {"hsv": lambda p: baselines.features_for(p)}
    todo.update({key: (lambda p, n=name: extract(n, p, "penuh")) for key, name in BACKBONES.items()})
    todo.update(jobs(group))
    return todo


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    new = newset.load_new(args.inputs)
    new.to_csv(args.output / "new_manifest.csv", index=False)
    print(new.groupby(["group", "y"]).size().unstack(), flush=True)

    predictions = prd_predictions(new, args.inputs) + mbbe_predictions(new, args.inputs)
    if predictions:
        pd.concat(predictions).to_csv(args.output / "deep_predictions.csv", index=False)

    record = Recorder(args.output / "zero_shot.json", [])
    try:
        zero_shot({"NEW": (new["path"].tolist(), new["y"].to_numpy(), "eye")}, record)
    except Exception as error:  # noqa: BLE001 - bagian ini opsional
        print(f"GAGAL tanpa latihan: {error}", flush=True)

    groups = study_data.load(args.inputs, args.workdir)
    paths = {"eye_NEW": new["path"].tolist(), "eye_C": groups["eye_C"][0]["path"].tolist(),
             "eye_MFED": groups["eye_MFED"][0]["path"].tolist(),
             "eye_D_mata": groups["eye_D_mata"][0]["path"].tolist()}
    folder = args.output / "features_arch"
    for short, name in ARCHITECTURES.items():
        for group in GROUPS:
            if not (folder / group / f"{short}-mata36.npy").exists():
                save(folder / group, f"{short}-mata36", extract(name, paths[group], lambda i: eye_view(i, 0.36)))
    # Semua jenis ciri studi sebelumnya untuk dataset baru.
    target = folder / "eye_NEW"
    for key, run in feature_jobs("eye_NEW").items():
        if (target / f"{key}.npy").exists():
            continue
        try:
            save(target, key, run(paths["eye_NEW"]))
        except Exception as error:  # noqa: BLE001 - satu jenis ciri gagal tidak menghentikan yang lain
            print(f"GAGAL {key}: {error}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
