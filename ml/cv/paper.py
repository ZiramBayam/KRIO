"""Pembagian data dan label mengikuti Prasetyo dkk. (2022) untuk replikasi.

Makalah mengklasifikasikan 24 kelas (8 spesies x 3 tingkat kesegaran) dengan
pembagian acak 60/20/20 per gambar.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ml.cv.labels import CLASSES


def species_classes(manifest: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    """Target 24 kelas; indeks // 3 = spesies, indeks % 3 = tingkat kesegaran."""
    species = sorted(manifest["species"].unique())
    order = {name: i for i, name in enumerate(species)}
    targets = np.array(
        [order[s] * len(CLASSES) + CLASSES.index(label) for s, label in zip(manifest["species"], manifest["label"])]
    )
    return targets, [f"{s} | {c}" for s in species for c in CLASSES]


def random_split(manifest: pd.DataFrame, seed: int = 42) -> dict[str, np.ndarray]:
    """Acak 60/20/20 per gambar, berstrata menurut spesies dan kelas."""
    rng = np.random.default_rng(seed)
    parts: dict[str, list[int]] = {"train": [], "validation": [], "test": []}
    positions = pd.Series(np.arange(len(manifest)), index=manifest.index)
    for _, group in manifest.groupby(["species", "label"]):
        shuffled = rng.permutation(positions.loc[group.index].to_numpy())
        first, second = round(len(shuffled) * 0.6), round(len(shuffled) * 0.8)
        parts["train"] += shuffled[:first].tolist()
        parts["validation"] += shuffled[first:second].tolist()
        parts["test"] += shuffled[second:].tolist()
    return {name: np.sort(np.array(values)) for name, values in parts.items()}
