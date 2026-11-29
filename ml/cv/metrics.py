"""Metrik klasifikasi, kalibrasi skor keyakinan, dan ambang keyakinan rendah (PRD §12.5)."""
from __future__ import annotations

import numpy as np

from ml.cv.labels import CLASSES


def confusion_matrix(actual: np.ndarray, predicted: np.ndarray, classes: int = len(CLASSES)) -> np.ndarray:
    """Baris = kelas sebenarnya, kolom = prediksi."""
    matrix = np.zeros((classes, classes), dtype=int)
    np.add.at(matrix, (np.asarray(actual), np.asarray(predicted)), 1)
    return matrix


def per_class_f1(matrix: np.ndarray) -> np.ndarray:
    correct = np.diag(matrix).astype(float)
    denominator = matrix.sum(axis=0) + matrix.sum(axis=1)
    return np.divide(2 * correct, denominator, out=np.zeros_like(correct), where=denominator > 0)


def summarize(actual: np.ndarray, predicted: np.ndarray) -> dict:
    """Akurasi, F1 per kelas, dan macro-F1 atas kelas yang ada pada data."""
    matrix = confusion_matrix(actual, predicted)
    f1 = per_class_f1(matrix)
    present = matrix.sum(axis=1) > 0
    return {
        "n": int(matrix.sum()),
        "accuracy": float(np.trace(matrix) / max(matrix.sum(), 1)),
        "macro_f1": float(f1[present].mean()) if present.any() else 0.0,
        "f1": {name: float(value) for name, value in zip(CLASSES, f1)},
        "confusion": matrix.tolist(),
    }


def softmax(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    scaled = np.asarray(logits, dtype=float) / temperature
    scaled -= scaled.max(axis=1, keepdims=True)
    exp = np.exp(scaled)
    return exp / exp.sum(axis=1, keepdims=True)


def negative_log_likelihood(logits: np.ndarray, actual: np.ndarray, temperature: float) -> float:
    probabilities = softmax(logits, temperature)[np.arange(len(actual)), actual]
    return float(-np.log(np.clip(probabilities, 1e-12, 1.0)).mean())


def fit_temperature(logits: np.ndarray, actual: np.ndarray) -> float:
    """Temperature scaling: satu angka yang meminimalkan NLL pada set validasi."""
    candidates = np.exp(np.linspace(np.log(0.05), np.log(20.0), 600))
    return float(min(candidates, key=lambda t: negative_log_likelihood(logits, actual, t)))


def expected_calibration_error(probabilities: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
    confidence = probabilities.max(axis=1)
    correct = probabilities.argmax(axis=1) == actual
    edges = np.linspace(0.0, 1.0, bins + 1)
    error = 0.0
    for low, high in zip(edges[:-1], edges[1:]):
        inside = (confidence > low) & (confidence <= high)
        if inside.any():
            error += inside.mean() * abs(correct[inside].mean() - confidence[inside].mean())
    return float(error)


def choose_threshold(
    probabilities: np.ndarray, actual: np.ndarray, target_accuracy: float = 0.85, fallback: float = 0.7
) -> float:
    """Ambang terendah yang membuat akurasi prediksi di atasnya mencapai target (validasi)."""
    confidence = probabilities.max(axis=1)
    correct = probabilities.argmax(axis=1) == actual
    for percent in range(40, 96):
        threshold = percent / 100
        kept = confidence >= threshold
        if kept.sum() >= 0.2 * len(actual) and correct[kept].mean() >= target_accuracy:
            return threshold
    return fallback
