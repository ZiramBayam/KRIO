"""Dataset mata baru untuk menguji semua model, dan label data latih tanpa memuat gambar.

Dataset baru: Kaggle `abdullah525/fish-freshness-new-dataset` (Apache-2.0),
folder `eye-fresh` dan `eye-non-fresh` di dalam `train`, `valid`, `test`.
Label hanya berupa nama folder; cara pelabelannya tidak didokumentasikan.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ml.cv import organoleptic
from ml.cv.dataset import find_one
from ml.cv.labels import CLASSES, binary_targets

FRESH, SPOILED = "eye-fresh", "eye-non-fresh"
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def load_new(root: Path) -> pd.DataFrame:
    """Satu baris per gambar asli.

    Berkas `train` berisi tiga salinan hasil augmentasi tiap gambar (nama sama
    sebelum `.rf.`); hanya satu salinan yang dipertahankan.
    """
    rows = []
    for folder in sorted(p for p in Path(root).rglob("*") if p.is_dir() and p.name in (FRESH, SPOILED)):
        for photo in sorted(p for p in folder.iterdir() if p.suffix.lower() in EXTENSIONS):
            rows.append({"path": str(photo), "y": int(folder.name == SPOILED), "group": folder.parent.name,
                         "base": photo.name.split(".rf.")[0]})
    if not rows:
        raise FileNotFoundError(f"foto {FRESH}/{SPOILED} tidak ditemukan di bawah {root}")
    frame = pd.DataFrame(rows).drop_duplicates(["group", "y", "base"]).reset_index(drop=True)
    return frame


def training_frames(inputs: Path, processed: Path) -> dict[str, pd.DataFrame]:
    """Baris dan label dua kelas Dataset C (periode 2-3), MFED, dan mata D.

    Urutan baris sama dengan pemuat gambar (`ml.cv.dataset`) sehingga cocok dengan
    fitur yang sudah dihitung; gambarnya tidak dibuka.
    """
    fish = pd.read_csv(find_one(inputs, "fish_eyes_manifest.csv"))
    fish = fish[fish["period"] != 1].reset_index(drop=True)
    fish["y"] = binary_targets(np.array([CLASSES.index(label) for label in fish["label"]]))
    mfed = pd.read_csv(find_one(inputs, "mfed_manifest.csv"))
    mfed = mfed[mfed["eye_found"].astype(bool)].sort_values("source_path")
    mfed = mfed.drop_duplicates(["dhash", "label"]).reset_index(drop=True)
    mfed["y"] = binary_targets(np.array([CLASSES.index(label) for label in mfed["label"]]))
    dafif = pd.read_csv(find_one(inputs, "dafif_manifest.csv"))
    dafif = dafif[dafif["eye_found"].astype(bool)]
    dafif = dafif[~dafif["file"].isin(set(pd.read_csv(processed / "dafif_rejected.csv")["file"]))]
    dafif = dafif.sort_values("source_path").drop_duplicates("sha256").reset_index(drop=True)
    daily = organoleptic.daily_scores(pd.read_csv(processed / "dafif_organoleptic.csv"))
    dafif["y"] = organoleptic.not_fresh(dafif, daily).to_numpy()
    return {"eye_C": fish, "eye_MFED": mfed, "eye_D_mata": dafif}
