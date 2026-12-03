#!/usr/bin/env python3
"""Replikasi dua penelitian yang memakai Dataset D. Dijalankan di Kaggle.

rusan     Rus'an dkk. (2026): Swin-Tiny, stage 0-1 dibekukan, kepala linear dan
          MLP (512, ReLU, dropout 0,4), Adam, ReduceLROnPlateau, early stopping,
          224x224, rotasi, flip, color jitter, undersampling, 70/15/15
          berstrata spesies dan kelas, serta 5 lipatan untuk kedua kepala. Data: Dataset C 4.390 foto (semua periode), Dataset D sesi 2
          (1.340), Freshness Fish Dataset (1.200): 6.930, sama dengan artikel.
          Tidak tercantum dan kami tetapkan: laju belajar, ukuran batch, jumlah
          epoch dan kesabaran, serta label tiga tingkat Dataset D (dipakai batas
          organoleptik Abrar dkk.).
jujur     Resep yang sama (kepala MLP) dinilai pada sesi, hari, spesies, dan
          sumber yang tidak dilatih. Dataset C periode 1 tidak dipakai.
ordernet  Jalur gambar FRESH-OrderNet (Abrar dkk., 2026): MobileNetV3-Small,
          dua sudut dengan atensi, rugi CE + ordinal + regresi hari + metrik,
          AdamW 3e-4, cosine, clip 5, maksimum 25 epoch, kesabaran 6. Jalur
          sensor gas tidak direplikasi.

Checkpoint ditulis tiap epoch; run yang terputus dapat dilanjutkan.
Keluaran: replicate.json
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from ml.cv import dataset, newset, organoleptic, replication, splits, testsets
from ml.cv.protocols import CROSS_SESSION, protocols

SWIN = "swin_tiny_patch4_window7_224.ms_in1k"
MOBILENET = "mobilenetv3_small_100.lamb_in1k"
RATE, BATCH, EPOCHS, PATIENCE = 1e-4, 32, 30, 5
ORDER_RATE, ORDER_EPOCHS, ORDER_PATIENCE = 3e-4, 25, 6
IMAGENET = ((0.485, 0.456, 0.406), (0.229, 0.224, 0.225))
REPOSITORY = Path(__file__).resolve().parents[2]


class Recorder:
    def __init__(self, path: Path, previous: list) -> None:
        self.path, self.rows = path, previous

    def done(self, **key) -> bool:
        return any(all(row.get(k) == v for k, v in key.items()) for row in self.rows)

    def add(self, **row) -> None:
        self.rows.append(row)
        self.path.write_text(json.dumps(self.rows, indent=1) + "\n")
        print("HASIL", json.dumps({k: v for k, v in row.items() if k != "history"}), flush=True)


def summarize(probability: np.ndarray, target: np.ndarray) -> dict:
    """Skor tiga kelas, serta dua kelas (kelas terakhir melawan sisanya)."""
    from sklearn.metrics import (accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score,
                                 precision_recall_fscore_support, roc_auc_score)

    predicted = probability.argmax(1)
    precision, recall, f1, _ = precision_recall_fscore_support(
        target, predicted, labels=[0, 1, 2], zero_division=0)
    result = {
        "n": int(len(target)),
        "accuracy": float(accuracy_score(target, predicted)),
        "macro_f1": float(f1_score(target, predicted, average="macro", labels=[0, 1, 2], zero_division=0)),
        "precision": precision.round(4).tolist(),
        "recall": recall.round(4).tolist(),
        "f1": f1.round(4).tolist(),
        "confusion": confusion_matrix(target, predicted, labels=[0, 1, 2]).tolist(),
    }
    rotten = (target == 2).astype(int)
    if 0 < rotten.sum() < len(rotten):
        result["binary_balanced_accuracy"] = float(balanced_accuracy_score(rotten, predicted == 2))
        result["binary_auc"] = float(roc_auc_score(rotten, probability[:, 2]))
    if len(np.unique(target)) == 3:
        result["auc_ovr"] = float(roc_auc_score(target, probability, multi_class="ovr"))
    return result


def fit_model(model, trainable, batches, check, loss_of, optimizer, scheduler, folder: Path,
              earlier: Path | None, epochs: int, patience: int, clip: float | None = None):
    """Latih dengan early stopping pada loss validasi; kembalikan model terbaik dan riwayat."""
    import torch

    from ml.cv import train

    folder.mkdir(parents=True, exist_ok=True)
    scaler = torch.amp.GradScaler("cuda")
    history, start, lowest, best = [], 0, float("inf"), None
    if earlier:
        state = torch.load(earlier, map_location="cuda", weights_only=False)
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        scheduler.load_state_dict(state["scheduler"])
        scaler.load_state_dict(state["scaler"])
        history, start, lowest, best = state["history"], state["epoch"], state["lowest"], state["best"]
        print("lanjut dari epoch", start, flush=True)
    for epoch in range(start, epochs):
        if history and epoch - min(history, key=lambda h: h["val_loss"])["epoch"] >= patience:
            break
        model.train()
        total = 0.0
        for batch in batches:
            optimizer.zero_grad(set_to_none=True)
            with torch.autocast("cuda"):
                loss = loss_of(model, batch)
            scaler.scale(loss).backward()
            if clip:
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(trainable, clip)
            scaler.step(optimizer)
            scaler.update()
            total += loss.item()
        model.eval()
        with torch.inference_mode():
            validation = float(np.mean([loss_of(model, batch).item() for batch in check]))
        if isinstance(scheduler, torch.optim.lr_scheduler.ReduceLROnPlateau):
            scheduler.step(validation)
        else:
            scheduler.step()
        history.append({"epoch": epoch + 1, "train_loss": total / len(batches), "val_loss": validation})
        if validation < lowest:
            lowest, best = validation, copy.deepcopy({k: v.cpu() for k, v in model.state_dict().items()})
            train.save_atomic({"model": best, "epoch": epoch + 1}, folder / "best.pt")
        train.save_atomic(
            {"model": model.state_dict(), "optimizer": optimizer.state_dict(), "scaler": scaler.state_dict(),
             "scheduler": scheduler.state_dict(), "epoch": epoch + 1, "history": history, "lowest": lowest,
             "best": best}, folder / "last.pt")
        print(folder.name, {k: round(v, 4) for k, v in history[-1].items()}, flush=True)
    model.load_state_dict(best)
    model.eval()
    for checkpoint in folder.glob("*.pt"):
        checkpoint.unlink()
    return model, history


def image_transform(augment: bool, mean, std):
    import torch
    from torchvision.transforms import v2

    steps = [v2.Resize((224, 224), antialias=True)]
    if augment:
        steps += [v2.RandomRotation(15), v2.RandomHorizontalFlip(), v2.ColorJitter(0.2, 0.2, 0.2, 0.02)]
    return v2.Compose(steps + [v2.ToDtype(torch.float32, scale=True), v2.Normalize(mean, std)])


def read(path: str, transform):
    from torchvision.transforms import v2

    with Image.open(path) as image:
        return transform(v2.functional.pil_to_tensor(image.convert("RGB")))


def train_swin(frame: pd.DataFrame, fit, validation, score, head: str, slug: str, args) -> tuple:
    import timm
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, Dataset

    from ml.cv import train

    class Photos(Dataset):
        def __init__(self, rows, augment, table=None):
            table = frame if table is None else table
            self.paths = table["path"].to_numpy()[rows]
            self.targets = table["target"].to_numpy()[rows]
            self.transform = image_transform(augment, *IMAGENET)

        def __len__(self):
            return len(self.paths)

        def __getitem__(self, index):
            return read(self.paths[index], self.transform), int(self.targets[index])

    train.seed_everything(42)
    model = timm.create_model(SWIN, pretrained=True, num_classes=3)
    if head == "mlp":
        model.head.fc = nn.Sequential(
            nn.Linear(model.num_features, 512), nn.ReLU(), nn.Dropout(0.4), nn.Linear(512, 3))
    for part in (model.patch_embed, model.layers[0], model.layers[1]):
        for parameter in part.parameters():
            parameter.requires_grad = False
    model.cuda()
    trainable = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.Adam(trainable, lr=RATE)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, factor=0.5, patience=2)
    loader = lambda rows, augment: DataLoader(  # noqa: E731
        Photos(rows, augment), batch_size=BATCH if augment else 128, shuffle=augment, num_workers=4,
        drop_last=augment, generator=torch.Generator().manual_seed(42))
    criterion = nn.CrossEntropyLoss()

    def loss_of(net, batch):
        images, labels = batch
        return criterion(net(images.cuda()), labels.cuda())

    earlier = sorted(args.inputs.rglob(f"checkpoints/{slug}/last.pt"))
    model, history = fit_model(
        model, trainable, loader(fit, True), loader(validation, False), loss_of, optimizer, scheduler,
        args.output / "checkpoints" / slug, earlier[0] if earlier else None, EPOCHS, PATIENCE)
    logits, _ = train.predict_logits(model, loader(score, False), "cuda")
    new_probability = None
    if getattr(args, "new", None) is not None:
        rows = np.arange(len(args.new))
        new_loader = DataLoader(Photos(rows, False, args.new), batch_size=128, num_workers=4)
        new_logits, _ = train.predict_logits(model, new_loader, "cuda")
        new_probability = torch.tensor(new_logits).softmax(1).numpy()
    others = {}
    for name, table in (getattr(args, "sets", None) or {}).items():
        loader_others = DataLoader(Photos(np.arange(len(table)), False, table), batch_size=128, num_workers=4)
        others[name] = torch.tensor(train.predict_logits(model, loader_others, "cuda")[0]).softmax(1).numpy()[:, 2]
    return torch.tensor(logits).softmax(1).numpy(), history, new_probability, others


def swin_run(frame, fit, validation, score, head, part, scenario, fold, record, args) -> None:
    if record.done(part=part, scenario=scenario, fold=fold, head=head):
        return
    y = frame["target"].to_numpy()
    slug = f"{part}_{scenario}_{fold}_{head}".replace(" ", "_")
    probability, history, new_probability, others = train_swin(
        frame, replication.undersample(fit, y), validation, score, head, slug, args)
    folder = args.output / "predictions"
    folder.mkdir(exist_ok=True)
    if new_probability is not None:
        np.save(folder / f"{slug}_new.npy", new_probability)
    if others:
        np.savez_compressed(folder / f"{slug}_sets.npz", **others)
    np.savez_compressed(folder / f"{slug}.npz", index=score, probability=probability, target=y[score])
    source = frame["source"].to_numpy()[score]
    per_source = {name: summarize(probability[source == name], y[score][source == name])
                  for name in np.unique(source)}
    record.add(part=part, scenario=scenario, fold=fold, head=head, per_source=per_source,
               history=history, **summarize(probability, y[score]))


def rusan(pool: pd.DataFrame, record: Recorder, args) -> None:
    from sklearn.model_selection import StratifiedKFold

    # Artikel menjaga sebaran spesies dan kelas tetap sama di tiap bagian.
    strata = (pool["species"] + "|" + pool["target"].astype(str)).to_numpy()
    fit, validation, test = replication.split_70_15_15(strata)
    for head in ("mlp", "linear"):
        swin_run(pool, fit, validation, test, head, "rusan", "uji 15%", 0, record, args)
    development = np.sort(np.concatenate([fit, validation]))
    folds = list(StratifiedKFold(5, shuffle=True, random_state=42).split(development, strata[development]))
    for head in ("mlp", "linear"):
        for number, (a, b) in enumerate(folds):
            swin_run(pool, development[a], development[b], development[b], head, "rusan", "5 lipatan", number,
                     record, args)


def honest(pool: pd.DataFrame, record: Recorder, args) -> None:
    """Latih tanpa kelompok yang dinilai; validasi diambil acak dari sisa data latih."""
    pool = pool[pool["period"] != 1].drop_duplicates("path").reset_index(drop=True)
    y, source = pool["target"].to_numpy(), pool["source"].to_numpy()
    rows = {name: np.flatnonzero(source == name) for name in ("C", "D", "K")}
    plan = []
    fish = pool.iloc[rows["C"]].reset_index(drop=True)
    for scenario, folds in (("C sesi baru", protocols(fish)),):
        for number, name in enumerate(CROSS_SESSION):
            a, b = folds[name]
            plan.append((scenario, number, np.concatenate([rows["C"][a], rows["D"], rows["K"]]), rows["C"][b]))
    whole = pool.iloc[rows["D"]].reset_index(drop=True)
    for scenario, folds in (("D hari baru", splits.day_folds(whole)),
                            ("D spesies baru", splits.group_folds(whole["species"].to_numpy()))):
        for number, (a, b) in enumerate(folds):
            plan.append((scenario, number, np.concatenate([rows["C"], rows["K"], rows["D"][a]]), rows["D"][b]))
    for number, held in enumerate(("C", "D", "K")):
        rest = np.concatenate([rows[n] for n in rows if n != held])
        plan.append(("sumber baru", number, rest, rows[held]))
    for scenario, number, available, score in plan:
        a, b, c = replication.split_70_15_15(y[available])
        fit, validation = available[np.sort(np.concatenate([a, c]))], available[b]
        swin_run(pool, fit, validation, score, "mlp", "jujur", scenario, number, record, args)


def train_ordernet(pairs: pd.DataFrame, fit, validation, score, classes: int, slug: str, args):
    import timm
    import torch
    from torch import nn
    from torch.nn import functional as F
    from torch.utils.data import DataLoader, Dataset

    from ml.cv import train

    target = pairs["target"].to_numpy()
    day = (pairs["day"].to_numpy() - 1) / 10.0

    class Views(Dataset):
        def __init__(self, rows, augment):
            self.rows, self.transform = rows, image_transform(augment, *IMAGENET)

        def __len__(self):
            return len(self.rows)

        def __getitem__(self, index):
            row = self.rows[index]
            views = torch.stack([read(pairs[side].iat[row], self.transform) for side in ("first", "second")])
            return views, int(target[row]), float(day[row])

    class OrderNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.encoder = timm.create_model(MOBILENET, pretrained=True, num_classes=0)
            with torch.no_grad():
                width = self.encoder.eval()(torch.zeros(1, 3, 224, 224)).shape[1]
            self.encoder.train()
            self.project = nn.Sequential(nn.Linear(width, 128), nn.LayerNorm(128), nn.GELU(), nn.Dropout(0.2))
            self.attention = nn.Linear(128, 1)
            self.classify = nn.Linear(128, classes)
            self.ordinal = nn.Linear(128, classes - 1)
            self.regress = nn.Linear(128, 1)

        def forward(self, views):
            batch = views.shape[0]
            z = self.project(self.encoder(views.flatten(0, 1))).view(batch, 2, -1)
            z = (self.attention(z).softmax(1) * z).sum(1)
            return self.classify(z), self.ordinal(z), self.regress(z)[:, 0], z

    def loss_of(model, batch):
        views, labels, stage = batch
        labels, stage = labels.cuda(), stage.cuda().float()
        logits, thresholds, estimate, z = model(views.cuda())
        levels = (labels[:, None] > torch.arange(classes - 1, device=labels.device)[None]).float()
        distance = 1 - F.normalize(z.float(), dim=1) @ F.normalize(z.float(), dim=1).T
        apart = (stage[:, None] - stage[None]).abs()
        return (F.cross_entropy(logits, labels)
                + 0.45 * F.binary_cross_entropy_with_logits(thresholds, levels)
                + 0.20 * F.smooth_l1_loss(estimate, stage)
                + 0.25 * F.smooth_l1_loss(distance, apart))

    train.seed_everything(42)
    model = OrderNet().cuda()
    optimizer = torch.optim.AdamW(model.parameters(), lr=ORDER_RATE, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, ORDER_EPOCHS)
    loader = lambda rows, augment: DataLoader(  # noqa: E731
        Views(rows, augment), batch_size=BATCH, shuffle=augment, num_workers=4,
        drop_last=augment, generator=torch.Generator().manual_seed(42))
    earlier = sorted(args.inputs.rglob(f"checkpoints/{slug}/last.pt"))
    model, history = fit_model(
        model, list(model.parameters()), loader(fit, True), loader(validation, False), loss_of, optimizer,
        scheduler, args.output / "checkpoints" / slug, earlier[0] if earlier else None, ORDER_EPOCHS,
        ORDER_PATIENCE, clip=5.0)
    predicted, estimated = [], []
    with torch.inference_mode():
        for views, _, _ in loader(score, False):
            logits, _, estimate, _ = model(views.cuda())
            predicted.append(logits.argmax(1).cpu().numpy())
            estimated.append(estimate.cpu().numpy())
    return np.concatenate(predicted), np.concatenate(estimated) * 10 + 1, history


def ordernet(whole: pd.DataFrame, record: Recorder, args) -> None:
    daily = organoleptic.daily_scores(
        pd.read_csv(REPOSITORY / "ml" / "data" / "processed" / "dafif_organoleptic.csv"))
    pairs = replication.pair_views(whole)
    score_of = pairs.merge(daily, on=["species", "day"], how="left")["overall"].to_numpy()
    grades = replication.three_grades(score_of)
    session, day = pairs["session"].to_numpy(), pairs["day"].to_numpy()
    print("pasangan:", len(pairs), "tingkat:", np.bincount(grades).tolist(), flush=True)

    plans = {"P1 tahap dikenal": [replication.known_stage_split(pairs)]}
    later = day >= 2
    swap, blocked = [], []
    for trained in (1, 2):
        available = np.flatnonzero(later & (session == trained))
        a, b, c = replication.split_70_15_15(grades[available])
        swap.append((available[np.sort(np.concatenate([a, c]))], available[b],
                     np.flatnonzero(later & (session != trained))))
    for held in replication.HELD_DAYS:
        available = np.flatnonzero(later & ~np.isin(day, held))
        a, b, c = replication.split_70_15_15(grades[available])
        blocked.append((available[np.sort(np.concatenate([a, c]))], available[b],
                        np.flatnonzero(np.isin(day, held))))
    plans["P2 sesi ditukar"], plans["P3 blok hari"] = swap, blocked

    for scenario, folds in plans.items():
        if record.done(part="ordernet", scenario=scenario):
            continue
        # P1 menebak 11 hari; P2 dan P3 menebak tiga tingkat mutu.
        known = scenario.startswith("P1")
        pairs["target"] = day - 1 if known else grades
        truth, predicted, errors = [], [], []
        for number, (fit, validation, score) in enumerate(folds):
            slug = f"ordernet_{scenario}_{number}".replace(" ", "_")
            labels, estimate, _ = train_ordernet(
                pairs, fit, validation, score, 11 if known else 3, slug, args)
            truth.append(pairs["target"].to_numpy()[score])
            predicted.append(labels)
            errors.append(np.abs(estimate - day[score]))
        truth, predicted = np.concatenate(truth), np.concatenate(predicted)
        from sklearn.metrics import f1_score

        record.add(part="ordernet", scenario=scenario, n=int(len(truth)), classes=11 if known else 3,
                   accuracy=float((truth == predicted).mean()),
                   macro_f1=float(f1_score(truth, predicted, average="macro", zero_division=0)),
                   day_mae=float(np.concatenate(errors).mean()))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    parser.add_argument("--part", action="append", choices=("ordernet", "rusan", "jujur"))
    parser.add_argument("--new", action="store_true", help="juga tebak dataset mata baru (Kaggle dataset terlampir)")
    parser.add_argument("--sets", action="store_true", help="juga tebak foto mata C periode 1, C periode 2-3, D, dan MFED")
    args = parser.parse_args()
    parts = args.part or ("rusan", "ordernet", "jujur")
    args.output.mkdir(parents=True, exist_ok=True)
    args.new = newset.load_new(args.inputs).assign(target=0) if args.new else None
    if args.new is not None:
        args.new.to_csv(args.output / "new_manifest.csv", index=False)
    args.sets = testsets.eye_test_sets(args.inputs, args.workdir) if args.sets else None
    if args.sets:
        pd.concat([f.assign(set=n) for n, f in args.sets.items()]).to_csv(args.output / "sets_manifest.csv", index=False)
    previous = sorted(args.inputs.rglob("replicate.json"))
    record = Recorder(args.output / "replicate.json", json.loads(previous[0].read_text()) if previous else [])

    every = dataset.load_dafif_whole(args.inputs, args.workdir, unique=False)
    if "rusan" in parts or "jujur" in parts:
        daily = organoleptic.daily_scores(
            pd.read_csv(REPOSITORY / "ml" / "data" / "processed" / "dafif_organoleptic.csv"))
        second = every[every["session"] == 2].reset_index(drop=True)
        second["target"] = replication.three_grades(
            second.merge(daily, on=["species", "day"], how="left")["overall"].to_numpy())
        barb = dataset.load_silver_barb(args.inputs)
        fish = dataset.load_fish_eyes(args.inputs, args.workdir)
        pool = pd.concat(
            [fish.assign(source="C"), second.assign(source="D"), barb.assign(source="K")], ignore_index=True)
        print({"C": len(fish), "D": len(second), "K": len(barb)},
              "kelas:", np.bincount(pool["target"]).tolist(), flush=True)
    # Replikasi utama didahulukan, uji pada kondisi baru paling akhir.
    if "rusan" in parts:
        rusan(pool, record, args)
    if "ordernet" in parts:
        ordernet(every.drop_duplicates("sha256"), record, args)
    if "jujur" in parts:
        honest(pool, record, args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
