#!/usr/bin/env python3
"""Latih seluruh run klasifikasi kesegaran (issue #73). Dijalankan di Kaggle.

2 arsitektur x 3 seed. Checkpoint ditulis tiap epoch di <output>/runs/<run>/.
Bila run Kaggle terputus, lampirkan keluarannya lalu jalankan lagi dengan
--resume: run yang selesai dilewati dan run yang terputus dilanjutkan. Dengan
--arch dan --seed, run dapat dibagi ke beberapa notebook paralel.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import time
from pathlib import Path

from ml.cv import dataset, train

SEEDS = (42, 43, 44)


def restore(previous: Path, runs: Path) -> int:
    """Salin checkpoint run sebelumnya; mengembalikan jumlah run yang ditemukan."""
    found = 0
    for state in sorted(previous.rglob("last.pt")):
        destination = runs / state.parent.name
        if not destination.exists():
            shutil.copytree(state.parent, destination)
            found += 1
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--max-hours", type=float, default=11.0)
    parser.add_argument("--smoke", action="store_true", help="uji cepat: sedikit data, 1 seed")
    parser.add_argument("--arch", action="append", choices=train.ARCHITECTURES)
    parser.add_argument("--seed", action="append", type=int, choices=SEEDS, help="untuk run paralel")
    args = parser.parse_args()
    deadline = time.monotonic() + args.max_hours * 3600

    frame = dataset.load_fish_eyes(args.inputs, args.workdir)
    parts = {name: group.reset_index(drop=True) for name, group in frame.groupby("split")}
    settings, seeds = train.Settings(), tuple(args.seed or SEEDS)
    if args.smoke:
        parts = {name: group.sample(min(len(group), 96), random_state=0) for name, group in parts.items()}
        settings, seeds = train.Settings(head_epochs=1, finetune_epochs=1, batch_size=32), SEEDS[:1]
    print({name: len(group) for name, group in parts.items()}, flush=True)

    runs = args.output / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    if args.resume:
        print(f"{restore(args.resume, runs)} run dipulihkan dari checkpoint", flush=True)

    complete = True
    for seed in seeds:
        for arch in args.arch or train.ARCHITECTURES:
            complete = train.train_run(
                arch, seed, parts["train"], parts["validation"], runs / f"{arch}_seed{seed}",
                settings, deadline,
            )
            if not complete:
                break
        if not complete:
            break

    finished = [json.loads(path.read_text()) for path in sorted(runs.glob("*/done.json"))]
    summary = {
        "complete": complete,
        "git_ref": os.environ.get("KRIO_REF"),
        "smoke": args.smoke,
        "runs": finished,
    }
    (args.output / "train_summary.json").write_text(json.dumps(summary, indent=2))
    if not complete:
        print("batas waktu tercapai; jalankan lagi dengan --resume", flush=True)
    else:
        print(f"selesai: {len(finished)} run", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
