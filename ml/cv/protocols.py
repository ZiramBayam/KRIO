"""Skenario pemilihan metode CV tanpa menyentuh set uji (PRD §12.5).

Periode 1 (set uji) tidak muncul di skenario mana pun. Tiga skenario lintas
sesi melatih pada satu kumpulan sesi dan menilai pada sesi lain; satu skenario
acak per gambar disediakan sebagai pembanding dengan literatur dan tidak dipakai
memilih.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

TEST_PERIOD = 1
SHARED_SPECIES = ("Rastrelliger faughni", "Upeneus moluccensis")
CROSS_SESSION = ("validasi", "periode 3 ke 2", "periode 2 ke 3")
RANDOM_REFERENCE = "acak (sesi sama)"


def protocols(manifest: pd.DataFrame, seed: int = 42) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Nama skenario menjadi (indeks latih, indeks nilai) atas baris `manifest`."""
    period, split = manifest["period"].to_numpy(), manifest["split"].to_numpy()
    shared = manifest["species"].isin(SHARED_SPECIES).to_numpy()
    where = lambda mask: np.flatnonzero(mask)  # noqa: E731
    result = {
        "validasi": (where(split == "train"), where(split == "validation")),
        "periode 3 ke 2": (where(period == 3), where(period == 2)),
        "periode 2 ke 3": (where(period == 2), where((period == 3) & shared)),
    }
    development = manifest[manifest["period"] != TEST_PERIOD]
    rng = np.random.default_rng(seed)
    held = []
    for _, group in development.groupby(["species", "label"]):
        positions = manifest.index.get_indexer(group.index)
        held.extend(rng.choice(positions, size=max(len(positions) // 5, 1), replace=False))
    held = np.sort(np.array(held))
    kept = np.setdiff1d(manifest.index.get_indexer(development.index), held)
    result[RANDOM_REFERENCE] = (kept, held)
    return result


def cross_session_mean(scores: dict[str, float]) -> float:
    """Angka pemilihan: rata-rata macro-F1 tiga skenario lintas sesi."""
    return float(np.mean([scores[name] for name in CROSS_SESSION]))
