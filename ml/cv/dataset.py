"""Menemukan keluaran kernel persiapan data (manifest dan gambar)."""
from __future__ import annotations

import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from ml.cv.labels import CLASSES


def find_one(root: Path, name: str) -> Path:
    matches = sorted(root.rglob(name))
    if not matches:
        raise FileNotFoundError(f"{name} tidak ditemukan di bawah {root}")
    return matches[0]


def _with_paths(frame: pd.DataFrame, folder: Path) -> pd.DataFrame:
    frame = frame.copy()
    frame["path"] = [str(folder / name) for name in frame["file"]]
    frame["target"] = [CLASSES.index(label) for label in frame["label"]]
    missing = [path for path in frame["path"] if not Path(path).exists()]
    if missing:
        raise FileNotFoundError(f"{len(missing)} gambar hilang, mis. {missing[0]}")
    return frame.reset_index(drop=True)


def load_fish_eyes(inputs: Path, workdir: Path) -> pd.DataFrame:
    manifest = pd.read_csv(find_one(inputs, "fish_eyes_manifest.csv"))
    folder = workdir / "fish_eyes"
    if not folder.exists():
        with zipfile.ZipFile(find_one(inputs, "fish_eyes.zip")) as archive:
            archive.extractall(folder)
    return _with_paths(manifest, folder)


def load_dafif(inputs: Path, rejected: set[str] | None = None) -> pd.DataFrame:
    """Foto yang matanya terdeteksi dan tidak ditolak, satu salinan per foto identik."""
    path = find_one(inputs, "dafif_manifest.csv")
    manifest = pd.read_csv(path)
    manifest = manifest[manifest["eye_found"].astype(bool)]
    if rejected:
        manifest = manifest[~manifest["file"].isin(rejected)]
    manifest = manifest.sort_values("source_path").drop_duplicates("sha256", keep="first")
    return _with_paths(manifest, path.parent / "crops")


def _unzip(inputs: Path, name: str, workdir: Path) -> Path:
    folder = workdir / Path(name).stem
    if not folder.exists():
        with zipfile.ZipFile(find_one(inputs, name)) as archive:
            archive.extractall(folder)
    return folder


def load_mfed(inputs: Path, workdir: Path) -> pd.DataFrame:
    """MFED yang matanya terdeteksi, satu salinan per gambar identik."""
    manifest = pd.read_csv(find_one(inputs, "mfed_manifest.csv"))
    manifest = manifest[manifest["eye_found"].astype(bool)].sort_values("source_path")
    manifest = manifest.drop_duplicates(["dhash", "label"], keep="first")
    return _with_paths(manifest, _unzip(inputs, "mfed.zip", workdir))


def load_dafif_whole(inputs: Path, workdir: Path, unique: bool = True) -> pd.DataFrame:
    """Foto utuh Dataset D yang badan ikannya terdeteksi.

    `unique=False` mempertahankan foto identik, seperti yang dipakai penelitian lain.
    """
    manifest = pd.read_csv(find_one(inputs, "dafif_whole_manifest.csv"))
    manifest = manifest[manifest["fish_found"].astype(bool)].sort_values("source_path")
    if unique:
        manifest = manifest.drop_duplicates("sha256", keep="first")
    return _with_paths(manifest, _unzip(inputs, "dafif_whole.zip", workdir))


def load_silver_barb(inputs: Path) -> pd.DataFrame:
    """Freshness Fish Dataset (Choompol, 2025, Apache-2.0): folder C1-C3 menurut hari 1-2, 3-4, 5-6."""
    paths = sorted(
        p for p in inputs.rglob("*.jpg")
        if p.parent.name in ("C1", "C2", "C3") and "freshness" in str(p.parent.parent).lower()
    )
    if not paths:
        raise FileNotFoundError(f"foto Freshness Fish Dataset tidak ditemukan di bawah {inputs}")
    targets = [int(p.parent.name[1]) - 1 for p in paths]
    return pd.DataFrame(
        {"path": [str(p) for p in paths], "target": targets, "label": [CLASSES[t] for t in targets],
         "species": "Barbonymus gonionotus"}
    )


def class_weights(targets: np.ndarray) -> np.ndarray:
    """Bobot berbanding terbalik dengan jumlah per kelas; rata-ratanya 1."""
    counts = np.bincount(targets, minlength=len(CLASSES)).astype(float)
    if (counts == 0).any():
        raise ValueError("setiap kelas harus ada pada data latih")
    weights = counts.sum() / (len(CLASSES) * counts)
    return weights / weights.mean()
