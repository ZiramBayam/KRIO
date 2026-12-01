#!/usr/bin/env python3
"""Replikasi MB-BE dan pembandingnya, lalu uji lintas sesi. Dijalankan di Kaggle.

Pengaturan makalah: masukan 224x224, bobot ImageNet, RMSprop lr 1e-5, batch 24,
cross-entropy, dropout 0,5, 60/20/20. Augmentasi dan jumlah epoch tidak
dirinci di makalah; dipakai flip horizontal, rotasi kecil, dan --epochs.

Skenario:
  paper-24   acak 60/20/20, 24 kelas (seperti makalah)
  paper-3    acak 60/20/20, 3 kelas kesegaran
  lintas-*   tiga skenario lintas sesi (ml/cv/protocols.py), 3 kelas, epoch tetap

Checkpoint `last.pt` ditulis tiap epoch dan `best.pt` setiap loss validasi
membaik; --resume melanjutkan. Keluaran: mbbe_results.json
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from PIL import Image
from torch import nn
from torch.utils.data import DataLoader, Dataset
from torchvision.transforms import v2

from ml.cv import dataset, metrics, train
from ml.cv.paper import random_split, species_classes
from ml.cv.protocols import CROSS_SESSION, protocols

SEED = 42
BATCH = 24
LEARNING_RATE = 1e-5
MODELS = ("mbbe", "resnet50")


def build(name: str, classes: int) -> tuple[nn.Module, tuple, tuple]:
    if name == "mbbe":
        from ml.cv.mbbe import MBBE

        model = MBBE(classes)
        return model, model.mean, model.std
    import timm

    model = timm.create_model("resnet50.a1_in1k", pretrained=True, num_classes=classes)
    return model, model.pretrained_cfg["mean"], model.pretrained_cfg["std"]


class Images(Dataset):
    def __init__(self, paths, targets, mean, std, augment: bool) -> None:
        self.paths, self.targets = list(paths), np.asarray(targets)
        steps = [v2.Resize((224, 224), antialias=True)]
        if augment:
            steps += [v2.RandomHorizontalFlip(), v2.RandomRotation(15)]
        self.transform = v2.Compose(steps + [v2.ToDtype(torch.float32, scale=True), v2.Normalize(mean, std)])

    def __len__(self) -> int:
        return len(self.paths)

    def __getitem__(self, index):
        with Image.open(self.paths[index]) as image:
            tensor = v2.functional.pil_to_tensor(image.convert("RGB"))
        return self.transform(tensor), int(self.targets[index])


def loader(data: Images, shuffle: bool) -> DataLoader:
    return DataLoader(data, batch_size=BATCH, shuffle=shuffle, drop_last=shuffle, num_workers=4)


def fit(name, classes, paths, targets, fit_index, check_index, run_dir, epochs, deadline):
    """Latih atau lanjutkan satu run. `check_index` None berarti epoch tetap."""
    device = "cuda" if torch.cuda.is_available() else "cpu"
    train.seed_everything(SEED)
    model, mean, std = build(name, classes)
    model.to(device)
    optimizer = torch.optim.RMSprop(model.parameters(), lr=LEARNING_RATE)
    criterion = nn.CrossEntropyLoss()
    batches = loader(Images(paths[fit_index], targets[fit_index], mean, std, True), True)
    check = None
    if check_index is not None:
        check = loader(Images(paths[check_index], targets[check_index], mean, std, False), False)
    run_dir.mkdir(parents=True, exist_ok=True)
    epoch, best, history = 0, float("inf"), []
    if (run_dir / "last.pt").exists():
        state = torch.load(run_dir / "last.pt", map_location=device, weights_only=False)
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        epoch, best, history = state["epoch"], state["best"], state["history"]
        print(f"{run_dir.name}: lanjut dari epoch {epoch}", flush=True)
    while epoch < epochs:
        if time.monotonic() >= deadline:
            return None
        model.train()
        total, correct, count = 0.0, 0, 0
        for images, labels in batches:
            images, labels = images.to(device), labels.to(device)
            optimizer.zero_grad(set_to_none=True)
            output = model(images)
            loss = criterion(output, labels)
            loss.backward()
            optimizer.step()
            total += loss.item() * len(labels)
            correct += int((output.argmax(1) == labels).sum())
            count += len(labels)
        epoch += 1
        record = {"epoch": epoch, "train_loss": total / count, "train_accuracy": correct / count}
        if check is not None:
            logits, truth = train.predict_logits(model, check, device)
            record["validation_loss"] = float(criterion(torch.tensor(logits), torch.tensor(truth)))
            record["validation_accuracy"] = float((logits.argmax(1) == truth).mean())
            if record["validation_loss"] < best:
                best = record["validation_loss"]
                train.save_atomic({"model": model.state_dict(), "record": record}, run_dir / "best.pt")
        history.append(record)
        train.save_atomic(
            {"model": model.state_dict(), "optimizer": optimizer.state_dict(), "epoch": epoch,
             "best": best, "history": history},
            run_dir / "last.pt",
        )
        if epoch % 5 == 0 or epoch == 1:
            print(run_dir.name, {k: round(v, 4) for k, v in record.items()}, flush=True)
    if check is not None:
        model.load_state_dict(torch.load(run_dir / "best.pt", map_location=device, weights_only=False)["model"])
    parameters = sum(p.numel() for p in model.parameters())
    return model, mean, std, history, parameters


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--max-hours", type=float, default=11.0)
    parser.add_argument("--model", action="append", choices=MODELS)
    parser.add_argument("--scenario", action="append")
    args = parser.parse_args()
    deadline = time.monotonic() + args.max_hours * 3600
    frame = dataset.load_fish_eyes(args.inputs, args.workdir)
    paths = frame["path"].to_numpy()
    freshness = frame["target"].to_numpy()
    combined, names = species_classes(frame)
    paper = random_split(frame)
    scenarios = {
        "paper-24": (combined, len(names), paper["train"], paper["validation"], paper["test"]),
        "paper-3": (freshness, 3, paper["train"], paper["validation"], paper["test"]),
    }
    folds = protocols(frame)
    for name in CROSS_SESSION:
        fit_index, score_index = folds[name]
        scenarios[f"lintas {name}"] = (freshness, 3, fit_index, None, score_index)

    args.output.mkdir(parents=True, exist_ok=True)
    result_path = args.output / "mbbe_results.json"
    previous = sorted(args.inputs.rglob("mbbe_results.json"))
    results = json.loads(previous[0].read_text()) if previous else {}
    for checkpoint in sorted(args.inputs.rglob("last.pt")):
        if checkpoint.parent.parent.name == "mbbe_runs":
            shutil.copytree(checkpoint.parent, args.output / "mbbe_runs" / checkpoint.parent.name, dirs_exist_ok=True)

    for scenario in args.scenario or scenarios:
        targets, classes, fit_index, check_index, score_index = scenarios[scenario]
        for model_name in args.model or MODELS:
            key = f"{model_name} | {scenario}"
            if key in results:
                continue
            run_dir = args.output / "mbbe_runs" / key.replace(" | ", "__").replace(" ", "_")
            outcome = fit(model_name, classes, paths, targets, fit_index, check_index, run_dir, args.epochs, deadline)
            if outcome is None:
                print("batas waktu tercapai; lanjutkan dengan --resume", flush=True)
                return 0
            model, mean, std, history, parameters = outcome
            logits, truth = train.predict_logits(
                model, loader(Images(paths[score_index], targets[score_index], mean, std, False), False),
                "cuda" if torch.cuda.is_available() else "cpu",
            )
            predicted = logits.argmax(1)
            level, true_level = predicted % 3, truth % 3
            freshness_score = metrics.summarize(true_level, level)
            results[key] = {
                "classes": classes,
                "parameters": parameters,
                "epochs": len(history),
                "accuracy": float((predicted == truth).mean()),
                "freshness_accuracy": freshness_score["accuracy"],
                "freshness_macro_f1": freshness_score["macro_f1"],
                "train_accuracy": history[-1]["train_accuracy"],
            }
            result_path.write_text(json.dumps(results, indent=1) + "\n")
            print("HASIL", key, json.dumps(results[key]), flush=True)
            (run_dir / "last.pt").unlink()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
