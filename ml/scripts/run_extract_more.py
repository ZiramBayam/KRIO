#!/usr/bin/env python3
"""Ekstraksi fitur tambahan untuk studi kombinasi. Dijalankan di Kaggle (GPU).

Backbone lebih besar (DINOv2-L, ConvNeXt V2-L, EVA-02-L, DINOv3-L, SigLIP 2-L,
BioCLIP), fitur warna dan tekstur buatan tangan, rata-rata fitur dari beberapa
transformasi (TTA), serta variasi topeng mata dan normalisasi warna.

Keluaran: features_more/<kelompok>/<nama>.npy (dilewati bila sudah ada)
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from ml.cv import handcrafted, study_data
from ml.cv.views import apply_view, eye_view
from ml.scripts.run_explore_features import extract

LARGE = {
    "dinov2-L": "vit_large_patch14_dinov2.lvd142m",
    "convnextv2-L": "convnextv2_large.fcmae_ft_in22k_in1k",
    "eva02-L": "eva02_large_patch14_clip_224.merged2b",
    "dinov3-L": "vit_large_patch16_dinov3.lvd1689m",
    "siglip2-L": "vit_large_patch16_siglip_256.v2_webli",
}
CONVNEXT = "convnext_base.fb_in22k_ft_in1k"
DINOV2 = "vit_base_patch14_dinov2.lvd142m"
CLIP = "vit_base_patch16_clip_224.openai"
BIOCLIP = "hf-hub:imageomics/bioclip"
EYE_VARIANTS = {
    "convnext-mata": (CONVNEXT, lambda i: apply_view(i, "mata")),
    "dinov2-mata": (DINOV2, lambda i: apply_view(i, "mata")),
    "clip-mata": (CLIP, lambda i: apply_view(i, "mata")),
    "convnext-grayworld": (CONVNEXT, lambda i: eye_view(i, None, "gray-world")),
    "convnext-abu": (CONVNEXT, lambda i: eye_view(i, None, "abu")),
    # Radius 0,36: terbaik pada sapuan lintas sesi `optimize-eye`.
    "convnext-mata36": (CONVNEXT, lambda i: eye_view(i, 0.36)),
    "dinov2-mata36": (DINOV2, lambda i: eye_view(i, 0.36)),
    "clip-mata36": (CLIP, lambda i: eye_view(i, 0.36)),
}
GROUPS = ("eye_C", "eye_MFED", "eye_D_mata", "whole_ikan", "whole_utuh")


def transforms() -> list:
    full = lambda image: apply_view(image, "penuh")  # noqa: E731
    return [
        full,
        lambda image: full(image).transpose(Image.FLIP_LEFT_RIGHT),
        lambda image: full(image).rotate(15, Image.BILINEAR, fillcolor=(127, 127, 127)),
        lambda image: full(image).rotate(-15, Image.BILINEAR, fillcolor=(127, 127, 127)),
    ]


def texture(paths: list[str]) -> np.ndarray:
    rows = []
    for path in paths:
        with Image.open(path) as image:
            rows.append(handcrafted.features(image))
    return np.nan_to_num(np.stack(rows))


def bioclip(paths: list[str]) -> np.ndarray:
    try:
        import open_clip
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "open_clip_torch"], check=True)
        import open_clip
    import torch

    model, _, preprocess = open_clip.create_model_and_transforms(BIOCLIP)
    model = model.eval().cuda()
    rows = []
    for start in range(0, len(paths), 128):
        batch = []
        for path in paths[start : start + 128]:
            with Image.open(path) as image:
                batch.append(preprocess(image.convert("RGB")))
        with torch.inference_mode(), torch.autocast("cuda"):
            rows.append(model.encode_image(torch.stack(batch).cuda()).float().cpu().numpy())
    return np.concatenate(rows)


def jobs(group: str) -> dict:
    result = {key: (lambda paths, n=name: extract(n, paths, "penuh")) for key, name in LARGE.items()}
    result["tekstur"] = texture
    result["bioclip"] = bioclip
    for key, name in (("convnext-tta", CONVNEXT), ("dinov2-tta", DINOV2)):
        result[key] = lambda paths, n=name: np.mean([extract(n, paths, t) for t in transforms()], axis=0)
    if group.startswith("eye"):
        for key, (name, view) in EYE_VARIANTS.items():
            result[key] = lambda paths, n=name, v=view: extract(n, paths, v)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    parser.add_argument("--only", help="hanya fitur yang namanya memuat teks ini")
    args = parser.parse_args()
    groups = study_data.load(args.inputs, args.workdir)
    for group in GROUPS:
        if group.startswith("whole"):
            paths = study_data.render_whole(groups["whole"][0], args.workdir, group.split("_")[1])
        else:
            paths = groups[group][0]["path"].tolist()
        folder = args.output / "features_more" / group
        folder.mkdir(parents=True, exist_ok=True)
        for key, run in jobs(group).items():
            if args.only and args.only not in key:
                continue
            destination = folder / f"{key}.npy"
            earlier = sorted(args.inputs.rglob(f"features_more/{group}/{key}.npy"))
            if earlier:
                shutil.copy(earlier[0], destination)
            if destination.exists():
                continue
            try:
                x = run(paths)
            except Exception as error:  # noqa: BLE001 - satu model gagal tidak menghentikan yang lain
                print(f"GAGAL {group} {key}: {error}", flush=True)
                continue
            np.save(destination, x.astype(np.float32))
            print(group, key, x.shape, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
