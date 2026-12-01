"""Skenario uji untuk eksperimen lintas sumber dan foto utuh Dataset D."""
from __future__ import annotations

import numpy as np
import pandas as pd

# Tiap lipatan menahan satu hari dari setiap kelas (1-2, 3-4, 5 ke atas).
DAY_FOLDS = ((1, 3, 5, 7, 9, 11), (2, 4, 6, 8, 10))


def random_folds(targets: np.ndarray, share: float = 0.2, seed: int = 42) -> list[tuple[np.ndarray, np.ndarray]]:
    """Satu pembagian acak berstrata per gambar (foto sehari dan ikan sama bocor)."""
    rng = np.random.default_rng(seed)
    held = np.concatenate(
        [rng.choice(np.flatnonzero(targets == c), size=max(int((targets == c).sum() * share), 1), replace=False)
         for c in np.unique(targets)]
    )
    held = np.sort(held)
    return [(np.setdiff1d(np.arange(len(targets)), held), held)]


def day_folds(frame: pd.DataFrame) -> list[tuple[np.ndarray, np.ndarray]]:
    day = frame["day"].to_numpy()
    return [(np.flatnonzero(~np.isin(day, held)), np.flatnonzero(np.isin(day, held))) for held in DAY_FOLDS]


def group_folds(values: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    """Tahan satu kelompok (mis. spesies) bergantian."""
    return [(np.flatnonzero(values != v), np.flatnonzero(values == v)) for v in np.unique(values)]


DAY_BLOCKS = ((1, 2), (3, 4), (5, 6), (7, 8), (9, 10, 11))


def block_folds(frame: pd.DataFrame) -> list[tuple[np.ndarray, np.ndarray]]:
    """Tahan hari berurutan: tahap penyimpanan yang dinilai tidak punya tetangga di data latih."""
    day = frame["day"].to_numpy()
    return [(np.flatnonzero(~np.isin(day, held)), np.flatnonzero(np.isin(day, held))) for held in DAY_BLOCKS]


def species_and_day_folds(frame: pd.DataFrame) -> list[tuple[np.ndarray, np.ndarray]]:
    """Paling ketat: spesies dan hari yang dinilai sama-sama tidak dilatih."""
    day, species = frame["day"].to_numpy(), frame["species"].to_numpy()
    folds = []
    for held_species in np.unique(species):
        for held_days in DAY_FOLDS:
            test = (species == held_species) & np.isin(day, held_days)
            train = (species != held_species) & ~np.isin(day, held_days)
            folds.append((np.flatnonzero(train), np.flatnonzero(test)))
    return folds
