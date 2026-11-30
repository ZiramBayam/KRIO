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


def binary_folds(x: np.ndarray, y: np.ndarray, folds: list, strength: float = 0.01) -> dict:
    """Regresi logistik dua kelas per lipatan; metrik atas gabungan prediksi.

    `y` berisi 0 (segar) atau 1 (tidak segar). Akurasi seimbang 0,5 berarti
    setara menebak.
    """
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import balanced_accuracy_score, roc_auc_score
    from sklearn.preprocessing import StandardScaler

    actual, probability = [], []
    for fit, score in folds:
        scaler = StandardScaler().fit(x[fit])
        model = LogisticRegression(C=strength, class_weight="balanced", max_iter=3000)
        model.fit(scaler.transform(x[fit]), y[fit])
        actual.append(y[score])
        probability.append(model.predict_proba(scaler.transform(x[score]))[:, 1])
    actual, probability = np.concatenate(actual), np.concatenate(probability)
    return {
        "balanced_accuracy": float(balanced_accuracy_score(actual, probability >= 0.5)),
        "auc": float(roc_auc_score(actual, probability)),
    }


def cross_session_mean(scores: dict[str, float]) -> float:
    """Angka pemilihan: rata-rata macro-F1 tiga skenario lintas sesi."""
    return float(np.mean([scores[name] for name in CROSS_SESSION]))
