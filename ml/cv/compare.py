"""Perbandingan beberapa model kesegaran pada foto berlabel yang sama.

Label 1 berarti tidak segar. Semua model dinilai pada foto yang sama dengan
ambang yang sama, sehingga selisih skornya hanya berasal dari modelnya.
"""
from __future__ import annotations

import numpy as np


def scores(truth: np.ndarray, probability: np.ndarray, threshold: float = 0.5) -> dict:
    """Akurasi, macro-F1, akurasi seimbang, AUC, recall tiap kelas, dan matriks tebakan."""
    from sklearn.metrics import (accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score,
                                 recall_score, roc_auc_score)

    truth, probability = np.asarray(truth), np.asarray(probability)
    predicted = (probability >= threshold).astype(int)
    both = len(np.unique(truth)) == 2
    return {
        "n": int(len(truth)),
        "accuracy": float(accuracy_score(truth, predicted)),
        "macro_f1": float(f1_score(truth, predicted, average="macro", zero_division=0)),
        "balanced_accuracy": float(balanced_accuracy_score(truth, predicted)),
        "auc": float(roc_auc_score(truth, probability)) if both else float("nan"),
        "recall_fresh": float(recall_score(truth, predicted, pos_label=0, zero_division=0)),
        "recall_not_fresh": float(recall_score(truth, predicted, pos_label=1, zero_division=0)),
        "confusion": confusion_matrix(truth, predicted, labels=[0, 1]).tolist(),
    }


def majority(truth: np.ndarray) -> dict:
    """Tebakan "selalu kelas terbanyak" sebagai pembanding."""
    from sklearn.metrics import accuracy_score, f1_score

    truth = np.asarray(truth)
    guess = np.full(len(truth), int(np.bincount(truth).argmax()))
    return {"accuracy": float(accuracy_score(truth, guess)),
            "macro_f1": float(f1_score(truth, guess, average="macro", zero_division=0))}


def agreement(first: np.ndarray, second: np.ndarray, threshold: float = 0.5) -> float:
    """Porsi foto yang ditebak sama oleh dua model."""
    return float(np.mean((np.asarray(first) >= threshold) == (np.asarray(second) >= threshold)))
