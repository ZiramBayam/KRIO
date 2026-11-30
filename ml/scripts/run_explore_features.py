#!/usr/bin/env python3
"""Eksplorasi fitur beku dan fitur buatan tangan lintas sesi. Dijalankan di Kaggle.

Setiap backbone pretrained mengekstrak fitur sekali, lalu regresi logistik
dinilai pada seluruh skenario di ml/cv/protocols.py. Set uji tidak dipakai.

Keluaran: explore_features.json, features/*.npy
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from ml.cv import baselines, dataset, handcrafted, metrics
from ml.cv.protocols import cross_session_mean, protocols
from ml.cv.views import apply_view

BACKBONES = (
    "mobilenetv2_100.ra_in1k",
    "swin_tiny_patch4_window7_224.ms_in22k_ft_in1k",
    "convnext_base.fb_in22k_ft_in1k",
    "vit_base_patch16_clip_224.openai",
    "vit_small_patch14_dinov2.lvd142m",
    "vit_base_patch14_dinov2.lvd142m",
)
VIEWS = ("penuh", "tengah", "mata", "latar")
STRENGTHS = (0.001, 0.01, 0.1, 1.0)


def extract(name: str, paths: list[str], view) -> np.ndarray:
    """`view` berupa nama tampilan atau fungsi gambar -> gambar 224x224."""
    import timm
    import torch

    options = {"img_size": 224} if "dinov2" in name or "siglip" in name else {}
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = timm.create_model(name, pretrained=True, num_classes=0, **options).eval().to(device)
    config = timm.data.resolve_model_data_config(model)
    mean = torch.tensor(config["mean"]).view(1, 3, 1, 1)
    std = torch.tensor(config["std"]).view(1, 3, 1, 1)
    rows = []
    for start in range(0, len(paths), 128):
        batch = []
        for path in paths[start : start + 128]:
            with Image.open(path) as image:
                shown = view(image) if callable(view) else apply_view(image, view)
                batch.append(np.asarray(shown, dtype=np.float32) / 255.0)
        tensor = (torch.from_numpy(np.stack(batch)).permute(0, 3, 1, 2) - mean) / std
        with torch.inference_mode(), torch.autocast(device, enabled=device == "cuda"):
            rows.append(model(tensor.to(device)).float().cpu().numpy())
    return np.concatenate(rows)


def per_session_standardize(x: np.ndarray, period: np.ndarray) -> np.ndarray:
    """Samakan rata-rata dan sebaran fitur tiap sesi tanpa memakai label.

    Transduktif: sesi yang dinilai harus tersedia sebagai kumpulan foto.
    """
    out = x.astype(float).copy()
    for value in np.unique(period):
        rows = period == value
        out[rows] = (out[rows] - out[rows].mean(0)) / (out[rows].std(0) + 1e-6)
    return out


def logistic_scores(x: np.ndarray, y: np.ndarray, folds: dict, strength: float) -> dict[str, float]:
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    scores = {}
    for name, (fit, score) in folds.items():
        scaler = StandardScaler().fit(x[fit])
        model = LogisticRegression(C=strength, class_weight="balanced", max_iter=3000)
        model.fit(scaler.transform(x[fit]), y[fit])
        scores[name] = metrics.summarize(y[score], model.predict(scaler.transform(x[score])))["macro_f1"]
    return scores


def tree_scores(x: np.ndarray, y: np.ndarray, folds: dict) -> dict[str, float]:
    import lightgbm as lgb

    scores = {}
    for name, (fit, score) in folds.items():
        model = lgb.LGBMClassifier(
            n_estimators=300, num_leaves=35, class_weight="balanced", random_state=42, verbosity=-1
        ).fit(x[fit], y[fit])
        scores[name] = metrics.summarize(y[score], model.predict(x[score]))["macro_f1"]
    return scores


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    args = parser.parse_args()
    frame = dataset.load_fish_eyes(args.inputs, args.workdir)
    frame = frame[frame["period"] != 1].reset_index(drop=True)
    folds = protocols(frame)
    y, period = frame["target"].to_numpy(), frame["period"].to_numpy()
    (args.output / "features").mkdir(parents=True, exist_ok=True)
    results: list[dict] = []

    def record(method: str, view: str, adaptation: str, scores: dict, **extra) -> None:
        results.append({"method": method, "view": view, "adaptation": adaptation,
                        "selection": cross_session_mean(scores), "scores": scores, **extra})
        (args.output / "explore_features.json").write_text(json.dumps(results, indent=1) + "\n")
        print(f"{method:48s} {view:7s} {adaptation:12s} lintas {cross_session_mean(scores):.3f} "
              + " ".join(f"{v:.3f}" for v in scores.values()), flush=True)

    paths = frame["path"].tolist()
    for view in ("penuh", "mata", "latar"):
        views = []
        for path in paths:
            with Image.open(path) as image:
                shown = apply_view(image, view)
                views.append((handcrafted.features(shown), baselines.hsv_features(shown)))
        crafted = np.stack([v[0] for v in views])
        hsv = np.stack([v[1] for v in views])
        record("hsv+logistik", view, "tanpa", logistic_scores(hsv, y, folds, 0.1))
        record("buatan-tangan+lightgbm", view, "tanpa", tree_scores(crafted, y, folds))
        record("buatan-tangan+lightgbm", view, "pusat-sesi",
               tree_scores(per_session_standardize(crafted, period), y, folds))

    for name in BACKBONES:
        for view in VIEWS:
            try:
                x = extract(name, paths, view)
            except Exception as error:  # noqa: BLE001 - satu backbone gagal tidak menghentikan yang lain
                print(f"GAGAL {name} {view}: {error}", flush=True)
                continue
            np.save(args.output / "features" / f"{name}__{view}.npy", x.astype(np.float16))
            for adaptation, data in (("tanpa", x), ("pusat-sesi", per_session_standardize(x, period))):
                candidates = {c: logistic_scores(data, y, folds, c) for c in STRENGTHS}
                best = max(candidates, key=lambda c: cross_session_mean(candidates[c]))
                record(name, view, adaptation, candidates[best], strength=best)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
