"""Fine-tuning backbone ringan untuk 3 kelas kesegaran (issue #73, PRD §12.5).

Setiap epoch menulis `last.pt` (model, optimizer, scheduler, riwayat) sehingga
run yang terputus dapat dilanjutkan, dan `best.pt` setiap kali loss validasi
membaik. Model akhir satu run adalah `best.pt`.
"""
from __future__ import annotations

import json
import os
import random
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from PIL import Image
from torch import nn
from torch.utils.data import DataLoader, Dataset
from torchvision import models
from torchvision.transforms import v2

from ml.cv import metrics, preprocess
from ml.cv.dataset import class_weights
from ml.cv.labels import CLASSES

ARCHITECTURES = ("mobilenet_v2", "efficientnet_b0")
UNFROZEN_BLOCKS = {"mobilenet_v2": 5, "efficientnet_b0": 3}


@dataclass(frozen=True)
class Settings:
    head_epochs: int = 5
    finetune_epochs: int = 20
    patience: int = 5
    batch_size: int = 64
    head_lr: float = 1e-3
    finetune_lr: float = 1e-4
    weight_decay: float = 1e-4


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def augmentation() -> v2.Compose:
    """Tanpa perubahan hue/saturation: warna mata adalah sinyal kesegaran."""
    return v2.Compose(
        [
            v2.RandomResizedCrop(preprocess.INPUT_SIZE, scale=(0.7, 1.0), ratio=(0.9, 1.1), antialias=True),
            v2.RandomHorizontalFlip(),
            v2.RandomRotation(15),
            v2.ColorJitter(brightness=0.2, contrast=0.2),
            v2.RandomApply([v2.GaussianBlur(5, sigma=(0.1, 1.5))], p=0.2),
            v2.RandomApply([v2.JPEG((40, 95))], p=0.3),
            v2.ToDtype(torch.float32, scale=True),
            v2.Normalize(preprocess.MEAN, preprocess.STD),
        ]
    )


class EyeDataset(Dataset):
    def __init__(self, frame: pd.DataFrame, augment: bool) -> None:
        self.paths = frame["path"].tolist()
        self.targets = frame["target"].to_numpy()
        self.transform = augmentation() if augment else None

    def __len__(self) -> int:
        return len(self.paths)

    def __getitem__(self, index: int):
        with Image.open(self.paths[index]) as image:
            if self.transform is None:
                tensor = torch.from_numpy(preprocess.to_array(image))
            else:
                tensor = self.transform(v2.functional.pil_to_tensor(image.convert("RGB")))
        return tensor, int(self.targets[index])


def build_model(arch: str, pretrained: bool = True) -> nn.Module:
    if arch == "mobilenet_v2":
        weights = models.MobileNet_V2_Weights.IMAGENET1K_V2 if pretrained else None
        model = models.mobilenet_v2(weights=weights)
    elif arch == "efficientnet_b0":
        weights = models.EfficientNet_B0_Weights.IMAGENET1K_V1 if pretrained else None
        model = models.efficientnet_b0(weights=weights)
    else:
        raise ValueError(f"arsitektur tidak dikenal: {arch}")
    model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, len(CLASSES))
    return model


def set_trainable(model: nn.Module, arch: str, stage: int) -> None:
    for parameter in model.features.parameters():
        parameter.requires_grad = False
    if stage == 2:
        for block in model.features[-UNFROZEN_BLOCKS[arch] :]:
            for parameter in block.parameters():
                parameter.requires_grad = True


def set_train_mode(model: nn.Module) -> None:
    """Statistik BatchNorm pada blok beku tidak ikut berubah."""
    model.train()
    for module in model.features.modules():
        if isinstance(module, nn.BatchNorm2d) and not any(p.requires_grad for p in module.parameters()):
            module.eval()


@torch.inference_mode()
def predict_logits(model: nn.Module, loader: DataLoader, device: str) -> tuple[np.ndarray, np.ndarray]:
    model.eval()
    logits, targets = [], []
    for images, labels in loader:
        logits.append(model(images.to(device)).float().cpu().numpy())
        targets.append(labels.numpy())
    return np.concatenate(logits), np.concatenate(targets)


def make_loader(frame: pd.DataFrame, batch_size: int, augment: bool, seed: int = 0) -> DataLoader:
    return DataLoader(
        EyeDataset(frame, augment),
        batch_size=batch_size,
        shuffle=augment,
        drop_last=augment and len(frame) > batch_size,
        num_workers=min(4, os.cpu_count() or 1),
        generator=torch.Generator().manual_seed(seed),
    )


def save_atomic(payload: dict, path: Path) -> None:
    temporary = path.with_suffix(".tmp")
    torch.save(payload, temporary)
    temporary.replace(path)


def optimizer_for(model: nn.Module, settings: Settings, stage: int):
    rate = settings.head_lr if stage == 1 else settings.finetune_lr
    trainable = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable, lr=rate, weight_decay=settings.weight_decay)
    epochs = settings.head_epochs if stage == 1 else settings.finetune_epochs
    if stage == 1:
        scheduler = torch.optim.lr_scheduler.ConstantLR(optimizer, factor=1.0, total_iters=1)
    else:
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
    return optimizer, scheduler


def train_run(
    arch: str,
    seed: int,
    train: pd.DataFrame,
    validation: pd.DataFrame,
    run_dir: Path,
    settings: Settings = Settings(),
    deadline: float | None = None,
    pretrained: bool = True,
) -> bool:
    """Latih satu run atau lanjutkan dari `last.pt`. False bila waktu habis."""
    run_dir.mkdir(parents=True, exist_ok=True)
    if (run_dir / "done.json").exists():
        return True
    device = "cuda" if torch.cuda.is_available() else "cpu"
    seed_everything(seed)
    train_loader = make_loader(train, settings.batch_size, augment=True, seed=seed)
    validation_loader = make_loader(validation, settings.batch_size, augment=False)
    weights = torch.tensor(class_weights(train["target"].to_numpy()), dtype=torch.float32, device=device)
    criterion = nn.CrossEntropyLoss(weight=weights)

    last_path, best_path = run_dir / "last.pt", run_dir / "best.pt"
    state = torch.load(last_path, map_location=device, weights_only=False) if last_path.exists() else None
    model = build_model(arch, pretrained=pretrained and state is None).to(device)
    stage, epoch, best, bad_epochs, history = 1, 0, float("inf"), 0, []
    if state:
        model.load_state_dict(state["model"])
        stage, epoch, best = state["stage"], state["epoch"], state["best_val_loss"]
        bad_epochs, history = state["bad_epochs"], state["history"]
        torch.set_rng_state(state["rng"].cpu())
        train_loader.generator.set_state(state["loader_rng"].cpu())
        print(f"{arch} seed {seed}: lanjut dari tahap {stage} epoch {epoch}", flush=True)
    set_trainable(model, arch, stage)
    optimizer, scheduler = optimizer_for(model, settings, stage)
    if state:
        optimizer.load_state_dict(state["optimizer"])
        scheduler.load_state_dict(state["scheduler"])
    scaler = torch.amp.GradScaler(device, enabled=device == "cuda")

    while True:
        limit = settings.head_epochs if stage == 1 else settings.finetune_epochs
        finished_stage = epoch >= limit or (stage == 2 and bad_epochs >= settings.patience)
        if finished_stage:
            if stage == 2:
                break
            stage, epoch, bad_epochs = 2, 0, 0
            model.load_state_dict(torch.load(best_path, map_location=device, weights_only=False)["model"])
            set_trainable(model, arch, stage)
            optimizer, scheduler = optimizer_for(model, settings, stage)
            continue
        if deadline is not None and time.monotonic() >= deadline:
            return False

        started = time.monotonic()
        set_train_mode(model)
        total, count = 0.0, 0
        for images, targets in train_loader:
            images, targets = images.to(device), targets.to(device)
            optimizer.zero_grad(set_to_none=True)
            with torch.autocast(device, enabled=device == "cuda"):
                loss = criterion(model(images), targets)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            total += loss.item() * len(targets)
            count += len(targets)
        scheduler.step()
        epoch += 1

        logits, targets = predict_logits(model, validation_loader, device)
        with torch.inference_mode():
            validation_loss = criterion(
                torch.tensor(logits, device=device), torch.tensor(targets, device=device)
            ).item()
        scores = metrics.summarize(targets, logits.argmax(axis=1))
        improved = validation_loss < best
        best, bad_epochs = (validation_loss, 0) if improved else (best, bad_epochs + 1)
        history.append(
            {
                "stage": stage,
                "epoch": epoch,
                "train_loss": total / count,
                "validation_loss": validation_loss,
                "validation_macro_f1": scores["macro_f1"],
                "validation_accuracy": scores["accuracy"],
                "improved": improved,
                "seconds": round(time.monotonic() - started, 1),
            }
        )
        if improved:
            save_atomic(
                {"model": model.state_dict(), "arch": arch, "seed": seed, "record": history[-1]}, best_path
            )
        save_atomic(
            {
                "model": model.state_dict(),
                "optimizer": optimizer.state_dict(),
                "scheduler": scheduler.state_dict(),
                "stage": stage,
                "epoch": epoch,
                "best_val_loss": best,
                "bad_epochs": bad_epochs,
                "history": history,
                "rng": torch.get_rng_state(),
                "loader_rng": train_loader.generator.get_state(),
            },
            last_path,
        )
        (run_dir / "history.json").write_text(json.dumps(history, indent=2))
        print(
            f"{arch} seed {seed} tahap {stage} epoch {epoch}: latih {total / count:.4f} "
            f"validasi {validation_loss:.4f} macro-F1 {scores['macro_f1']:.3f}"
            f"{' *' if improved else ''} ({history[-1]['seconds']} dtk)",
            flush=True,
        )

    record = torch.load(best_path, map_location="cpu", weights_only=False)["record"]
    (run_dir / "done.json").write_text(
        json.dumps({"arch": arch, "seed": seed, "best": record, "settings": asdict(settings)}, indent=2)
    )
    return True
