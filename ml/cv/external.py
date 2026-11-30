"""Penilaian model biner pihak lain terhadap label tiga tingkat kita (lanjutan #73).

Model menghasilkan peluang "tidak segar". Dua cara memetakan label kita:
`ekstrem` hanya sangat_segar vs tidak_segar; `segar dihitung segar` memasukkan
tingkat tengah ke kelas segar.
"""
from __future__ import annotations

import numpy as np

from ml.cv.labels import CLASSES

MAPPINGS = ("ekstrem", "segar dihitung segar")


def binary_report(probability: np.ndarray, targets: np.ndarray, thresholds: tuple[float, ...]) -> dict:
    """AUC (tanpa ambang) dan akurasi seimbang pada tiap ambang."""
    from sklearn.metrics import balanced_accuracy_score, roc_auc_score

    probability, targets = np.asarray(probability), np.asarray(targets)
    fresh, rotten = CLASSES.index("sangat_segar"), CLASSES.index("tidak_segar")
    result = {
        "n": int(len(targets)),
        "mean_probability": {
            name: float(probability[targets == i].mean()) for i, name in enumerate(CLASSES) if (targets == i).any()
        },
    }
    for mapping in MAPPINGS:
        keep = np.isin(targets, (fresh, rotten)) if mapping == "ekstrem" else np.ones(len(targets), bool)
        truth = (targets[keep] == rotten).astype(int)
        result[mapping] = {
            "auc": float(roc_auc_score(truth, probability[keep])),
            **{
                f"akurasi_seimbang@{t}": float(balanced_accuracy_score(truth, probability[keep] >= t))
                for t in thresholds
            },
        }
    return result
