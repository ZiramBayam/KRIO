#!/usr/bin/env python3
"""Optimasi klasifikasi dari area mata, dinilai lintas sesi. Dijalankan di Kaggle.

Tahap 1: fitur beku. Radius area mata, normalisasi warna, backbone, dan data
latih tambahan (MFED, D) disapu. Angka pemilihan = rata-rata akurasi seimbang
dua kelas (segar vs tidak segar) pada tiga skenario lintas sesi Dataset C;
macro-F1 tiga kelas ikut dicatat.
Tahap 2: fine-tuning dua kelas ConvNeXt-Base pada konfigurasi tampilan terbaik
dengan dua strategi, epoch tetap (tanpa memilih epoch pada data nilai). Checkpoint ditulis
tiap epoch dan saat loss latih membaik, sehingga run yang terputus dapat
dilanjutkan (`push_kaggle --resume`).

Dataset C periode 1 (set uji) tidak dipakai.
Keluaran: optimize_eye.json
"""
from __future__ import annotations

import argparse
import copy
import json
import random
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from ml.cv import dataset, newset
from ml.cv.labels import BINARY_CLASSES, binary_targets
from ml.cv.protocols import CROSS_SESSION, binary_folds, cross_session_mean, protocols
from ml.cv.views import eye_view
from ml.scripts.run_explore_features import extract
from ml.scripts.run_multisource import Recorder, predict_folds

SWEEP_BACKBONE = "convnext_base.fb_in22k_ft_in1k"
OTHER_BACKBONES = ("vit_base_patch14_dinov2.lvd142m", "vit_base_patch16_clip_224.openai")
RADII = (None, 0.48, 0.42, 0.36, 0.30)
COLOURS = ("asli", "gray-world", "abu")
TRAININGS = ("C saja", "C + MFED + D")
STRATEGIES = ("bertahap", "bertahap + mixstyle")
REPOSITORY = Path(__file__).resolve().parents[2]


def evaluate(x: np.ndarray, y: np.ndarray, folds: dict, appended: np.ndarray, training: str) -> dict:
    """Skor lintas sesi dua kelas (untuk memilih) dan tiga kelas (pembanding)."""
    binary, three = {}, {}
    for scenario in CROSS_SESSION:
        fit, score = folds[scenario]
        if training != "C saja":
            fit = np.concatenate([fit, appended])
        binary[scenario] = binary_folds(x, binary_targets(y), [(fit, score)])
        three[scenario] = predict_folds(x, y, [(fit, score)])["macro_f1"]
    return {
        "binary": binary,
        "auc": cross_session_mean({s: binary[s]["auc"] for s in binary}),
        "selection": cross_session_mean({s: binary[s]["balanced_accuracy"] for s in binary}),
        "macro_f1_3": three,
        "selection_3": cross_session_mean(three),
    }


def frozen_sweep(merged: pd.DataFrame, folds: dict, fish_count: int, record: Recorder) -> None:
    """Sapuan berurutan: radius, lalu warna, lalu backbone lain, lalu gabungan fitur."""
    y = merged["target"].to_numpy()
    appended = np.arange(fish_count, len(merged))
    cache: dict[str, list[np.ndarray]] = {}

    def run(name: str, radius, colour: str) -> None:
        x = extract(name, merged["path"].tolist(), lambda image: eye_view(image, radius, colour))
        cache.setdefault(f"{radius}|{colour}", []).append(x)
        for training in TRAININGS:
            record.add(stage=1, method=name, radius=radius, colour=colour, training=training,
                       **evaluate(x, y, folds, appended, training))

    for radius in RADII:
        run(SWEEP_BACKBONE, radius, "asli")

    def best(rows):
        return max(rows, key=lambda row: row["selection"])

    radius = best([r for r in record.rows if r["stage"] == 1])["radius"]
    for colour in COLOURS[1:]:
        run(SWEEP_BACKBONE, radius, colour)
    top = best([r for r in record.rows if r["stage"] == 1])
    for name in OTHER_BACKBONES:
        run(name, top["radius"], top["colour"])

    joined = np.concatenate(cache[f"{top['radius']}|{top['colour']}"], axis=1)
    for training in TRAININGS:
        record.add(stage=1, method="gabungan tiga backbone", radius=top["radius"], colour=top["colour"],
                   training=training, **evaluate(joined, y, folds, appended, training))


def finetune(merged, folds, fish_count, chosen: dict, record: Recorder, args, predict: dict | None = None) -> None:
    import timm
    import torch
    from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
    from torchvision.transforms import v2

    from ml.cv import train

    radius, colour, training = chosen["radius"], chosen["colour"], chosen["training"]
    source = merged["source"].to_numpy()

    class Eyes(Dataset):
        def __init__(self, frame, mean, std, augment):
            self.paths, self.targets = frame["path"].tolist(), frame["target"].to_numpy()
            steps = []
            if augment:
                steps = [v2.RandomHorizontalFlip(), v2.RandomRotation(30, fill=127),
                         v2.RandomAffine(0, translate=(0.05, 0.05), scale=(0.9, 1.1), fill=127),
                         v2.ColorJitter(0.4, 0.4, 0.3, 0.04), v2.RandomApply([v2.GaussianBlur(5, (0.1, 1.5))], p=0.2),
                         v2.RandomApply([v2.JPEG((40, 95))], p=0.3)]
            self.transform = v2.Compose(steps + [v2.ToDtype(torch.float32, scale=True), v2.Normalize(mean, std)])

        def __len__(self):
            return len(self.paths)

        def __getitem__(self, index):
            with Image.open(self.paths[index]) as image:
                shown = eye_view(image, radius, colour)
            return self.transform(v2.functional.pil_to_tensor(shown)), int(self.targets[index] == 2)

    def binary_scores(logits, truth) -> dict:
        from sklearn.metrics import balanced_accuracy_score, roc_auc_score

        margin = logits[:, 1] - logits[:, 0]
        return {
            "balanced_accuracy": float(balanced_accuracy_score(truth, margin >= 0)),
            "auc": float(roc_auc_score(truth, margin)),
        }

    def mixstyle(module, inputs, output):
        """Campur rata-rata dan sebaran fitur antar gambar (Zhou dkk., 2021)."""
        if not module.training or random.random() > 0.5:
            return output
        mean = output.mean((2, 3), keepdim=True).detach()
        spread = (output.var((2, 3), keepdim=True) + 1e-6).sqrt().detach()
        order = torch.randperm(output.shape[0], device=output.device)
        weight = torch.distributions.Beta(0.1, 0.1).sample((output.shape[0], 1, 1, 1)).to(output.device)
        mixed_mean = weight * mean + (1 - weight) * mean[order]
        mixed_spread = weight * spread + (1 - weight) * spread[order]
        return (output - mean) / spread * mixed_spread + mixed_mean

    for strategy in STRATEGIES:
        scores = {}
        for scenario in CROSS_SESSION:
            if record.done(stage=2, method=strategy, scenario=scenario):
                scores[scenario] = next(r["balanced_accuracy"] for r in record.rows
                                        if r.get("method") == strategy and r.get("scenario") == scenario)
                continue
            fit, score = folds[scenario]
            if training != "C saja":
                fit = np.concatenate([fit, np.arange(fish_count, len(merged))])
            train.seed_everything(42)
            random.seed(42)
            model = timm.create_model(SWEEP_BACKBONE, pretrained=True, num_classes=len(BINARY_CLASSES)).cuda()
            if "mixstyle" in strategy:
                for stage in model.stages[:2]:
                    stage.register_forward_hook(mixstyle)
            mean, std = model.pretrained_cfg["mean"], model.pretrained_cfg["std"]
            part = merged.iloc[fit].assign(origin=source[fit])
            part = part.assign(binary=binary_targets(part["target"].to_numpy()))
            counts = part.groupby(["origin", "binary"])["path"].transform("size").to_numpy()
            batches = DataLoader(
                Eyes(part, mean, std, True), batch_size=48, num_workers=4, drop_last=True,
                sampler=WeightedRandomSampler(torch.tensor(1.0 / counts), num_samples=len(part)),
            )
            check = DataLoader(Eyes(merged.iloc[score], mean, std, False), batch_size=96, num_workers=4)
            head = list(model.head.parameters())
            ids = {id(p) for p in head}
            body = [p for p in model.parameters() if id(p) not in ids]
            optimizer = torch.optim.AdamW(
                [{"params": body, "lr": 1e-5}, {"params": head, "lr": 5e-4}], weight_decay=0.05)
            scaler = torch.amp.GradScaler("cuda")
            criterion = torch.nn.CrossEntropyLoss(label_smoothing=0.1)
            average = copy.deepcopy(model).eval()
            relative = Path("finetune_runs") / f"{strategy}_{scenario}".replace(" ", "_")
            folder = args.output / relative
            folder.mkdir(parents=True, exist_ok=True)
            history, first, lowest = [], 0, float("inf")
            earlier = sorted(args.inputs.rglob(str(relative / "last.pt")))
            if earlier:
                state = torch.load(earlier[0], map_location="cuda", weights_only=False)
                model.load_state_dict(state["model"])
                average.load_state_dict(state["average"])
                optimizer.load_state_dict(state["optimizer"])
                scaler.load_state_dict(state["scaler"])
                history, first, lowest = state["history"], state["epoch"], state["lowest"]
                print("lanjut dari epoch", first, flush=True)
            for epoch in range(first, args.epochs):
                # Epoch pertama hanya melatih kepala klasifikasi.
                for parameter in body:
                    parameter.requires_grad = epoch > 0
                model.train()
                total = 0.0
                for images, labels in batches:
                    optimizer.zero_grad(set_to_none=True)
                    with torch.autocast("cuda"):
                        loss = criterion(model(images.cuda()), labels.cuda())
                    scaler.scale(loss).backward()
                    scaler.step(optimizer)
                    scaler.update()
                    total += loss.item()
                    with torch.no_grad():
                        for slow, fast in zip(average.state_dict().values(), model.state_dict().values()):
                            if slow.dtype.is_floating_point:
                                slow.mul_(0.995).add_(fast, alpha=0.005)
                            else:
                                slow.copy_(fast)
                loss_now = total / len(batches)
                now = binary_scores(*train.predict_logits(model, check, "cuda"))
                history.append({"epoch": epoch + 1, "train_loss": loss_now, **now})
                if loss_now < lowest:
                    lowest = loss_now
                    train.save_atomic({"model": model.state_dict(), "epoch": epoch + 1}, folder / "best.pt")
                train.save_atomic(
                    {"model": model.state_dict(), "average": average.state_dict(),
                     "optimizer": optimizer.state_dict(), "scaler": scaler.state_dict(),
                     "epoch": epoch + 1, "history": history, "lowest": lowest}, folder / "last.pt")
                print(strategy, scenario, history[-1], flush=True)
            for label, table in (predict or {}).items():
                folder_out = args.output / f"{label}_predictions"
                folder_out.mkdir(parents=True, exist_ok=True)
                other = DataLoader(Eyes(table, mean, std, False), batch_size=96, num_workers=4)
                other_logits, _ = train.predict_logits(model, other, "cuda")
                np.save(folder_out / f"{strategy}_{scenario}".replace(" ", "_"), other_logits)
            smooth = binary_scores(*train.predict_logits(average, check, "cuda"))
            scores[scenario] = history[-1]["balanced_accuracy"]
            record.add(stage=2, method=strategy, scenario=scenario, radius=radius, colour=colour,
                       training=training, balanced_accuracy=scores[scenario], auc=history[-1]["auc"],
                       balanced_accuracy_ema=smooth["balanced_accuracy"], auc_ema=smooth["auc"],
                       history=[round(row["balanced_accuracy"], 4) for row in history])
            for checkpoint in folder.glob("*.pt"):
                checkpoint.unlink()
            del model, average, optimizer
            torch.cuda.empty_cache()
        if not record.done(stage=3, method=strategy):
            record.add(stage=3, method=strategy, scores=scores, selection=cross_session_mean(scores))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    parser.add_argument("--epochs", type=int, default=6)
    parser.add_argument("--finetune-only", action="store_true", help="lewati sapuan ciri beku; pakai konfigurasi terpilih")
    parser.add_argument("--new", action="store_true", help="juga tebak dataset mata baru (Kaggle dataset terlampir)")
    parser.add_argument("--c1", action="store_true", help="juga tebak foto mata Dataset C periode 1")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    previous = sorted(args.inputs.rglob("optimize_eye.json"))
    record = Recorder(args.output / "optimize_eye.json", json.loads(previous[0].read_text()) if previous else [])

    fish = dataset.load_fish_eyes(args.inputs, args.workdir)
    fish = fish[fish["period"] != 1].reset_index(drop=True)
    rejected = set(pd.read_csv(REPOSITORY / "ml" / "data" / "processed" / "dafif_rejected.csv")["file"])
    extras = {"MFED": dataset.load_mfed(args.inputs, args.workdir), "D": dataset.load_dafif(args.inputs, rejected)}
    merged = pd.concat(
        [fish.assign(source="C"), *[f.assign(source=n) for n, f in extras.items()]], ignore_index=True
    )
    folds = protocols(fish)
    print({"C": len(fish), **{n: len(f) for n, f in extras.items()}}, flush=True)
    new = newset.load_new(args.inputs).assign(target=0) if args.new else None
    if new is not None:
        new.to_csv(args.output / "new_manifest.csv", index=False)
    done = [r for r in record.rows if r["stage"] == 1]
    if args.finetune_only:
        chosen = {"radius": 0.36, "colour": "asli", "training": "C + MFED + D"}
    elif any(r["method"] == "gabungan tiga backbone" for r in done):
        chosen = max((r for r in done if r["method"] == SWEEP_BACKBONE), key=lambda r: r["selection"])
    else:
        record.rows[:] = [r for r in record.rows if r["stage"] != 1]
        frozen_sweep(merged, folds, len(fish), record)
        chosen = max(
            (r for r in record.rows if r["stage"] == 1 and r["method"] == SWEEP_BACKBONE),
            key=lambda r: r["selection"],
        )
    predict = {"new": new} if new is not None else {}
    if args.c1:
        every = dataset.load_fish_eyes(args.inputs, args.workdir)
        first = every[every["period"] == 1].reset_index(drop=True)
        first[["path"]].assign(y=binary_targets(first["target"]), target=0).to_csv(args.output / "c1_manifest.csv", index=False)
        predict["c1"] = first[["path"]].assign(target=0)
    finetune(merged, folds, len(fish), chosen, record, args, predict)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
