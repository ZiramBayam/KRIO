#!/usr/bin/env python3
"""Replikasi klasifikasi Swin-Tiny pada gabungan foto mata dan foto utuh. Dijalankan di Kaggle.

Acuan: Rus'an dkk. (2026), "Comparative Evaluation of Head Swin Transformer and
Multi-Layer Perceptron Classifiers for Fish Freshness Classification Using
Multi-Perspective Images", CITSM, doi:10.1109/CITSM71915.2026.11769372.
Abstraknya menyebut: Swin-Tiny, kepala MLP dibanding linear, fine-tuning dua
tahap, validasi silang 5 lipatan, 6.930 foto mata dan badan dari tiga sumber
publik, tiga kelas; akurasi 85,10%.

Asumsi karena tidak tercantum di abstrak: sumber ketiga tidak diketahui sehingga
hanya Dataset C (periode 2-3) dan D (foto utuh) dipakai; label D mengikuti hari
(1-2, 3-4, 5 ke atas); ukuran kepala MLP, augmentasi, laju belajar, dan jumlah
epoch ditetapkan di berkas ini.

Resep yang sama lalu dinilai pada hari, spesies, dan sesi yang tidak dilatih.
Dataset C periode 1 tidak dipakai. Checkpoint ditulis tiap epoch dan saat loss
latih membaik; run yang terputus dapat dilanjutkan.

Keluaran: replicate.json, predictions/*.npz
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from ml.cv import dataset, organoleptic, splits
from ml.cv.labels import binary_targets
from ml.cv.protocols import CROSS_SESSION, protocols

MODEL = "swin_tiny_patch4_window7_224.ms_in22k_ft_in1k"
HEAD_EPOCHS, FULL_EPOCHS = 3, 8
HEAD_RATE, FULL_RATE = 1e-3, 2e-5
BATCH = 32
REPOSITORY = Path(__file__).resolve().parents[2]


def build_plan(merged: pd.DataFrame, fish_count: int) -> list[tuple[str, int, np.ndarray, np.ndarray]]:
    """(skenario, nomor lipatan, indeks latih, indeks nilai) atas gabungan C lalu D."""
    from sklearn.model_selection import StratifiedKFold

    y = merged["target"].to_numpy()
    plan = []
    parts = StratifiedKFold(5, shuffle=True, random_state=42).split(y, y)
    plan += [("replikasi 5 lipatan acak", i, a, b) for i, (a, b) in enumerate(parts)]
    fish = merged.iloc[:fish_count].reset_index(drop=True)
    whole = merged.iloc[fish_count:].reset_index(drop=True)
    others_c, others_d = np.arange(fish_count), np.arange(fish_count, len(merged))
    for name, folds in (("D tahan hari", splits.day_folds(whole)),
                        ("D tahan spesies", splits.group_folds(whole["species"].to_numpy()))):
        plan += [(name, i, np.concatenate([others_c, a + fish_count]), b + fish_count)
                 for i, (a, b) in enumerate(folds)]
    c_folds = protocols(fish)
    plan += [("C lintas sesi", i, np.concatenate([c_folds[s][0], others_d]), c_folds[s][1])
             for i, s in enumerate(CROSS_SESSION)]
    return plan


def summarize(probability: np.ndarray, target: np.ndarray, binary_truth: np.ndarray) -> dict:
    """Skor tiga kelas, dan dua kelas dari peluang kelas tidak segar."""
    from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, roc_auc_score

    predicted = probability.argmax(1)
    result = {
        "n": int(len(target)),
        "accuracy": float(accuracy_score(target, predicted)),
        "macro_f1": float(f1_score(target, predicted, average="macro", labels=[0, 1, 2], zero_division=0)),
        "binary_balanced_accuracy": float(balanced_accuracy_score(binary_truth, probability[:, 2] >= 0.5)),
        "binary_auc": float(roc_auc_score(binary_truth, probability[:, 2])),
    }
    if len(np.unique(target)) == 3:
        result["auc_ovr"] = float(roc_auc_score(target, probability, multi_class="ovr"))
    return result


def train_fold(merged: pd.DataFrame, fit: np.ndarray, score: np.ndarray, folder: Path,
               earlier: Path | None) -> tuple[np.ndarray, list]:
    import timm
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, Dataset
    from torchvision.transforms import v2

    from ml.cv import dataset as data, train

    class Photos(Dataset):
        def __init__(self, frame, mean, std, augment):
            self.paths, self.targets = frame["path"].tolist(), frame["target"].to_numpy()
            steps = [v2.Resize((224, 224), antialias=True)]
            if augment:
                steps = [v2.RandomResizedCrop(224, scale=(0.8, 1.0), ratio=(0.9, 1.1), antialias=True),
                         v2.RandomHorizontalFlip(), v2.RandomRotation(15), v2.ColorJitter(0.2, 0.2, 0.1)]
            self.transform = v2.Compose(steps + [v2.ToDtype(torch.float32, scale=True), v2.Normalize(mean, std)])

        def __len__(self):
            return len(self.paths)

        def __getitem__(self, index):
            with Image.open(self.paths[index]) as image:
                pixels = v2.functional.pil_to_tensor(image.convert("RGB"))
            return self.transform(pixels), int(self.targets[index])

    train.seed_everything(42)
    model = timm.create_model(MODEL, pretrained=True, num_classes=3)
    width = model.num_features
    model.head.fc = nn.Sequential(nn.Linear(width, 256), nn.GELU(), nn.Dropout(0.3), nn.Linear(256, 3))
    model.cuda()
    mean, std = model.pretrained_cfg["mean"], model.pretrained_cfg["std"]
    batches = DataLoader(Photos(merged.iloc[fit], mean, std, True), batch_size=BATCH, shuffle=True,
                         num_workers=4, drop_last=True, generator=torch.Generator().manual_seed(42))
    check = DataLoader(Photos(merged.iloc[score], mean, std, False), batch_size=128, num_workers=4)
    criterion = nn.CrossEntropyLoss(
        weight=torch.tensor(data.class_weights(merged["target"].to_numpy()[fit]), dtype=torch.float32).cuda())
    scaler = torch.amp.GradScaler("cuda")
    head = list(model.head.fc.parameters())
    ids = {id(p) for p in head}

    folder.mkdir(parents=True, exist_ok=True)
    state = torch.load(earlier, map_location="cuda", weights_only=False) if earlier else None
    history = state["history"] if state else []
    start = state["epoch"] if state else 0
    lowest = state["lowest"] if state else float("inf")
    if state:
        model.load_state_dict(state["model"])
        scaler.load_state_dict(state["scaler"])
        print("lanjut dari epoch", start, flush=True)
    optimizer = None
    for epoch in range(start, HEAD_EPOCHS + FULL_EPOCHS):
        full = epoch >= HEAD_EPOCHS
        if optimizer is None or epoch == HEAD_EPOCHS:
            for parameter in model.parameters():
                parameter.requires_grad = full or id(parameter) in ids
            trainable = [p for p in model.parameters() if p.requires_grad]
            optimizer = torch.optim.AdamW(trainable, lr=FULL_RATE if full else HEAD_RATE, weight_decay=0.05)
            if state and state["full"] == full:
                optimizer.load_state_dict(state["optimizer"])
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
        loss_now = total / len(batches)
        history.append({"epoch": epoch + 1, "train_loss": round(loss_now, 5)})
        if loss_now < lowest:
            lowest = loss_now
            train.save_atomic({"model": model.state_dict(), "epoch": epoch + 1}, folder / "best.pt")
        train.save_atomic(
            {"model": model.state_dict(), "optimizer": optimizer.state_dict(), "scaler": scaler.state_dict(),
             "epoch": epoch + 1, "full": full, "history": history, "lowest": lowest}, folder / "last.pt")
        print(folder.name, history[-1], flush=True)
    logits, _ = train.predict_logits(model, check, "cuda")
    probability = torch.tensor(logits).softmax(1).numpy()
    for checkpoint in folder.glob("*.pt"):
        checkpoint.unlink()
    return probability, history


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    args = parser.parse_args()
    predictions = args.output / "predictions"
    predictions.mkdir(parents=True, exist_ok=True)
    result_path = args.output / "replicate.json"
    previous = sorted(args.inputs.rglob("replicate.json"))
    rows = json.loads(previous[0].read_text()) if previous else []

    fish = dataset.load_fish_eyes(args.inputs, args.workdir)
    fish = fish[fish["period"] != 1].reset_index(drop=True)
    whole = dataset.load_dafif_whole(args.inputs, args.workdir)
    merged = pd.concat([fish.assign(source="C"), whole.assign(source="D")], ignore_index=True)
    daily = organoleptic.daily_scores(
        pd.read_csv(REPOSITORY / "ml" / "data" / "processed" / "dafif_organoleptic.csv"))
    y = merged["target"].to_numpy()
    binary_truth = binary_targets(y)
    # Dua kelas pada D dinilai terhadap label organoleptik, bukan label hari.
    binary_truth[len(fish):] = organoleptic.not_fresh(whole, daily).to_numpy()
    print({"C": len(fish), "D": len(whole)}, flush=True)

    for name, number, fit, score in build_plan(merged, len(fish)):
        if any(r["scenario"] == name and r["fold"] == number for r in rows):
            continue
        slug = f"{name}_{number}".replace(" ", "_")
        earlier = sorted(args.inputs.rglob(f"checkpoints/{slug}/last.pt"))
        probability, history = train_fold(
            merged, fit, score, args.output / "checkpoints" / slug, earlier[0] if earlier else None)
        np.savez_compressed(predictions / f"{slug}.npz", index=score, probability=probability,
                            target=y[score], binary_truth=binary_truth[score])
        row = {"scenario": name, "fold": number, **summarize(probability, y[score], binary_truth[score]),
               "history": history}
        for source in ("C", "D"):
            part = merged["source"].to_numpy()[score] == source
            if part.any() and not part.all():
                row[source] = summarize(probability[part], y[score][part], binary_truth[score][part])
        rows.append(row)
        result_path.write_text(json.dumps(rows, indent=1) + "\n")
        print("HASIL", json.dumps({k: v for k, v in row.items() if k != "history"}), flush=True)

    # Skor gabungan semua lipatan per skenario.
    pooled = {}
    for name in dict.fromkeys(r["scenario"] for r in rows):
        files = [predictions / (f"{name}_{r['fold']}".replace(" ", "_") + ".npz")
                 for r in rows if r["scenario"] == name]
        parts = [np.load(file) for file in files if file.exists()]
        if len(parts) == len(files):
            pooled[name] = summarize(*(np.concatenate([p[k] for p in parts])
                                       for k in ("probability", "target", "binary_truth")))
    (args.output / "replicate_pooled.json").write_text(json.dumps(pooled, indent=1) + "\n")
    print(json.dumps(pooled, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
