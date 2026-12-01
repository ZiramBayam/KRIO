#!/usr/bin/env python3
"""Eksperimen foto utuh dan lintas sumber (lanjutan #73). Dijalankan di Kaggle.

  A. Dataset D foto utuh: seberapa jauh skor berasal dari ikan, bukan dari latar,
     hari, atau spesies yang sudah dikenal.
  B. Lintas sumber foto mata: latih pada sumber tertentu, nilai pada sumber lain.
  C. Skenario lintas sesi Dataset C dengan tambahan sumber lain.
  D. Fine-tuning ConvNeXt dengan augmentasi kuat pada skenario B dan C.

Dataset C periode 1 (set uji) tidak dipakai.
Keluaran: multisource_results.json
"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from ml.cv import baselines, dataset, metrics, splits
from ml.cv.protocols import CROSS_SESSION, protocols
from ml.cv.views import whole_view
from ml.scripts.run_explore_features import extract

BACKBONES = (
    "convnext_base.fb_in22k_ft_in1k",
    "vit_base_patch14_dinov2.lvd142m",
    "vit_base_patch16_clip_224.openai",
)
EYE_VIEWS = ("penuh", "mata")
WHOLE_VIEWS = ("utuh", "ikan", "latar")
STRENGTH = 0.01
"""Tetap untuk semua skenario agar tidak ada yang disetel pada data nilai."""
REPOSITORY = Path(__file__).resolve().parents[2]


def predict_folds(x: np.ndarray, y: np.ndarray, folds: list) -> dict:
    """Regresi logistik per lipatan; macro-F1 atas gabungan prediksi."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    actual, predicted = [], []
    for fit, score in folds:
        scaler = StandardScaler().fit(x[fit])
        model = LogisticRegression(C=STRENGTH, class_weight="balanced", max_iter=3000)
        model.fit(scaler.transform(x[fit]), y[fit])
        actual.append(y[score])
        predicted.append(model.predict(scaler.transform(x[score])))
    result = metrics.summarize(np.concatenate(actual), np.concatenate(predicted))
    return {key: result[key] for key in ("n", "macro_f1", "accuracy")}


class Recorder:
    def __init__(self, path: Path, previous: list) -> None:
        self.path, self.rows = path, previous

    def done(self, **key) -> bool:
        return any(all(row.get(k) == v for k, v in key.items()) for row in self.rows)

    def add(self, **row) -> None:
        self.rows.append(row)
        self.path.write_text(json.dumps(self.rows, indent=1) + "\n")
        print("HASIL", json.dumps(row), flush=True)


def whole_experiment(frame: pd.DataFrame, workdir: Path, record: Recorder) -> None:
    y = frame["target"].to_numpy()
    scenarios = {
        "acak": splits.random_folds(y),
        "tahan hari": splits.day_folds(frame),
        "tahan spesies": splits.group_folds(frame["species"].to_numpy()),
        "tahan spesies dan hari": splits.species_and_day_folds(frame),
    }
    for view in WHOLE_VIEWS:
        folder = workdir / f"whole_{view}"
        folder.mkdir(parents=True, exist_ok=True)
        paths = []
        for r in frame.itertuples():
            destination = folder / r.file
            if not destination.exists():
                with Image.open(r.path) as image:
                    whole_view(image, (r.left, r.top, r.right, r.bottom), view).save(destination, quality=95)
            paths.append(str(destination))
        features = {"hsv": baselines.features_for(paths)}
        for name in BACKBONES:
            features[name] = extract(name, paths, "penuh")
        for name, x in features.items():
            for scenario, folds in scenarios.items():
                record.add(experiment="A foto utuh D", method=name, view=view, scenario=scenario,
                           **predict_folds(x, y, folds))


def eye_experiments(sources: dict[str, pd.DataFrame], record: Recorder) -> None:
    merged = pd.concat([f.assign(source=name) for name, f in sources.items()], ignore_index=True)
    y, origin = merged["target"].to_numpy(), merged["source"].to_numpy()
    where = {name: np.flatnonzero(origin == name) for name in sources}
    fish = merged.loc[where["C"]].reset_index(drop=True)
    folds = protocols(fish)
    others = np.concatenate([where["MFED"], where["D"]])
    for view in EYE_VIEWS:
        features = {name: extract(name, merged["path"].tolist(), view) for name in BACKBONES}
        features["hsv"] = baselines.features_for(merged["path"].tolist())
        for method, x in features.items():
            if method == "hsv" and view != "penuh":
                continue
            for size in (1, 2):
                for train_names in itertools.combinations(sources, size):
                    fit = np.concatenate([where[n] for n in train_names])
                    for target in set(sources) - set(train_names):
                        record.add(experiment="B lintas sumber", method=method, view=view,
                                   scenario=f"{'+'.join(train_names)} ke {target}",
                                   **predict_folds(x, y, [(fit, where[target])]))
            for name in sources:
                local = splits.random_folds(y[where[name]])
                absolute = [(where[name][a], where[name][b]) for a, b in local]
                record.add(experiment="B dalam sumber", method=method, view=view, scenario=f"acak {name}",
                           **predict_folds(x, y, absolute))
            for scenario in CROSS_SESSION:
                fit, score = (where["C"][part] for part in folds[scenario])
                for label, training in (("C saja", fit), ("C + MFED + D", np.concatenate([fit, others]))):
                    record.add(experiment="C lintas sesi", method=method, view=view,
                               scenario=f"{scenario} | {label}", **predict_folds(x, y, [(training, score)]))


def finetune(sources: dict[str, pd.DataFrame], workdir: Path, output: Path, record: Recorder, epochs: int) -> None:
    import timm
    import torch
    from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
    from torchvision.transforms import v2

    from ml.cv import train
    from ml.cv.views import apply_view

    name = "convnext_tiny.fb_in22k_ft_in1k"
    merged = pd.concat([f.assign(source=n) for n, f in sources.items()], ignore_index=True)
    origin = merged["source"].to_numpy()
    where = {n: np.flatnonzero(origin == n) for n in sources}
    fish = merged.loc[where["C"]].reset_index(drop=True)
    folds = protocols(fish)
    runs = {}
    for scenario in CROSS_SESSION:
        fit, score = (where["C"][part] for part in folds[scenario])
        runs[f"{scenario} | C + MFED + D"] = (np.concatenate([fit, where["MFED"], where["D"]]), score)
    runs["C+D ke MFED"] = (np.concatenate([where["C"], where["D"]]), where["MFED"])
    runs["C+MFED ke D"] = (np.concatenate([where["C"], where["MFED"]]), where["D"])

    class Eyes(Dataset):
        def __init__(self, frame, mean, std, augment):
            self.paths, self.targets = frame["path"].tolist(), frame["target"].to_numpy()
            steps = []
            if augment:
                steps = [v2.RandomResizedCrop(224, scale=(0.6, 1.0), ratio=(0.85, 1.18), antialias=True),
                         v2.RandomHorizontalFlip(), v2.RandomRotation(30),
                         v2.ColorJitter(0.5, 0.5, 0.5, 0.08), v2.RandomGrayscale(0.15),
                         v2.RandomApply([v2.GaussianBlur(5, (0.1, 2.0))], p=0.3),
                         v2.RandomApply([v2.JPEG((30, 95))], p=0.3)]
            self.transform = v2.Compose(steps + [v2.ToDtype(torch.float32, scale=True), v2.Normalize(mean, std)])

        def __len__(self):
            return len(self.paths)

        def __getitem__(self, index):
            with Image.open(self.paths[index]) as image:
                shown = apply_view(image, "mata")
            return self.transform(v2.functional.pil_to_tensor(shown)), int(self.targets[index])

    for scenario, (fit, score) in runs.items():
        if record.done(experiment="D fine-tune", scenario=scenario):
            continue
        train.seed_everything(42)
        model = timm.create_model(name, pretrained=True, num_classes=3).cuda()
        mean, std = model.pretrained_cfg["mean"], model.pretrained_cfg["std"]
        part = merged.iloc[fit]
        # Setiap kombinasi sumber dan kelas sama sering muncul.
        counts = part.groupby(["source", "target"])["path"].transform("size").to_numpy()
        sampler = WeightedRandomSampler(torch.tensor(1.0 / counts), num_samples=len(part))
        batches = DataLoader(Eyes(part, mean, std, True), batch_size=64, sampler=sampler, num_workers=4, drop_last=True)
        check = DataLoader(Eyes(merged.iloc[score], mean, std, False), batch_size=128, num_workers=4)
        optimizer = torch.optim.AdamW(model.parameters(), lr=5e-5, weight_decay=0.05)
        scheduler = torch.optim.lr_scheduler.OneCycleLR(
            optimizer, max_lr=5e-5, epochs=epochs, steps_per_epoch=len(batches), pct_start=0.15)
        scaler = torch.amp.GradScaler("cuda")
        criterion = torch.nn.CrossEntropyLoss(label_smoothing=0.1)
        run_dir = output / "finetune_runs" / scenario.replace(" ", "_").replace("|", "-")
        run_dir.mkdir(parents=True, exist_ok=True)
        history = []
        for epoch in range(1, epochs + 1):
            model.train()
            total = 0.0
            for images, labels in batches:
                optimizer.zero_grad(set_to_none=True)
                with torch.autocast("cuda"):
                    loss = criterion(model(images.cuda()), labels.cuda())
                scaler.scale(loss).backward()
                scaler.step(optimizer)
                scaler.update()
                scheduler.step()
                total += loss.item()
            logits, truth = train.predict_logits(model, check, "cuda")
            result = metrics.summarize(truth, logits.argmax(1))
            history.append({"epoch": epoch, "train_loss": total / len(batches), "macro_f1": result["macro_f1"]})
            train.save_atomic({"model": model.state_dict(), "epoch": epoch, "history": history}, run_dir / "last.pt")
            print(scenario, history[-1], flush=True)
        record.add(experiment="D fine-tune", method=name, view="mata", scenario=scenario, n=result["n"],
                   macro_f1=result["macro_f1"], accuracy=result["accuracy"],
                   history=[round(row["macro_f1"], 4) for row in history])
        (run_dir / "last.pt").unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--part", action="append", choices=("whole", "eyes", "finetune"))
    args = parser.parse_args()
    parts = args.part or ("whole", "eyes", "finetune")
    args.output.mkdir(parents=True, exist_ok=True)
    result_path = args.output / "multisource_results.json"
    previous = sorted(args.inputs.rglob("multisource_results.json"))
    record = Recorder(result_path, json.loads(previous[0].read_text()) if previous else [])

    fish = dataset.load_fish_eyes(args.inputs, args.workdir)
    fish = fish[fish["period"] != 1].reset_index(drop=True)
    rejected_path = REPOSITORY / "ml" / "data" / "processed" / "dafif_rejected.csv"
    rejected = set(pd.read_csv(rejected_path)["file"])
    sources = {
        "C": fish,
        "MFED": dataset.load_mfed(args.inputs, args.workdir),
        "D": dataset.load_dafif(args.inputs, rejected),
    }
    print({name: len(frame) for name, frame in sources.items()}, flush=True)
    if "whole" in parts and not record.done(experiment="A foto utuh D"):
        whole_experiment(dataset.load_dafif_whole(args.inputs, args.workdir), args.workdir, record)
    if "eyes" in parts and not record.done(experiment="C lintas sesi"):
        eye_experiments(sources, record)
    if "finetune" in parts:
        finetune(sources, args.workdir, args.output, record, args.epochs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
