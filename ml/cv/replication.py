"""Pembagian data untuk replikasi penelitian yang memakai Dataset D (lanjutan #73).

Acuan 1: Rus'an dkk. (2026), CITSM, doi:10.1109/CITSM71915.2026.11769372.
Acuan 2: Abrar dkk. (2026), FRESH-OrderNet, SSRN 7655007 (belum ditinjau sejawat).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

HELD_DAYS = ((2, 5, 8, 10), (3, 6, 9, 11), (4, 7))
"""Lipatan "blocked-day" Abrar dkk.; hari 1 tidak dipakai."""
SLOTS = 10


def split_70_15_15(strata: np.ndarray, seed: int = 42) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Latih, validasi, uji; tiap nilai `strata` dibagi dengan proporsi sama."""
    rng = np.random.default_rng(seed)
    parts: list[list[np.ndarray]] = [[], [], []]
    for value in np.unique(strata):
        rows = rng.permutation(np.flatnonzero(strata == value))
        held = int(round(len(rows) * 0.15))
        for index, piece in enumerate((rows[2 * held :], rows[held : 2 * held], rows[:held])):
            parts[index].append(piece)
    return tuple(np.sort(np.concatenate(p)) for p in parts)


def undersample(rows: np.ndarray, targets: np.ndarray, seed: int = 42) -> np.ndarray:
    """Samakan jumlah tiap kelas pada data latih dengan kelas paling sedikit."""
    rng = np.random.default_rng(seed)
    groups = [rows[targets[rows] == value] for value in np.unique(targets[rows])]
    size = min(len(g) for g in groups)
    return np.sort(np.concatenate([rng.choice(g, size=size, replace=False) for g in groups]))


def pair_views(frame: pd.DataFrame) -> pd.DataFrame:
    """Satu baris per pengamatan dua sudut: dua foto berurutan pada hari, sesi, dan spesies sama.

    `slot` (0-9) merekonstruksi ikan ke berapa dari urutan pengambilan. Keduanya
    asumsi kami: nama berkas tidak mencatat ikan maupun sisi.
    """
    rows = []
    ordered = frame.sort_values("source_path")
    for (day, session, species), group in ordered.groupby(["day", "session", "species"], sort=True):
        paths = group["path"].tolist()
        count = len(paths) // 2
        for index in range(count):
            rows.append({"day": int(day), "session": int(session), "species": species,
                         "first": paths[2 * index], "second": paths[2 * index + 1],
                         "slot": index * SLOTS // count})
    return pd.DataFrame(rows)


def known_stage_split(pairs: pd.DataFrame, seed: int = 42) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Dalam tiap hari-spesies: 8 slot latih, 1 validasi, 1 uji."""
    rng = np.random.default_rng(seed)
    train, validation, test = [], [], []
    for _, group in pairs.groupby(["day", "species"], sort=True):
        slots = rng.permutation(group["slot"].unique())
        for index, slot in enumerate(slots):
            rows = group.index[group["slot"] == slot]
            (test if index == 0 else validation if index == 1 else train).extend(rows)
    return tuple(np.sort(np.array(p)) for p in (train, validation, test))


def three_grades(score: np.ndarray) -> np.ndarray:
    """0 bila rata-rata organoleptik >= 7, 1 bila >= 5, 2 bila di bawahnya (Abrar dkk.)."""
    return np.where(score >= 7, 0, np.where(score >= 5, 1, 2))
