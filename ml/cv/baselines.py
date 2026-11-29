"""Baseline wajib klasifikasi kesegaran (PRD §12.5): mayoritas dan warna HSV."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

BINS = (18, 8, 8)
SIZE = 128


def majority(train_targets: np.ndarray, count: int) -> np.ndarray:
    return np.full(count, np.bincount(train_targets).argmax())


def hsv_features(image: Image.Image) -> np.ndarray:
    """Histogram H, S, V untuk seluruh potongan dan bagian tengahnya (iris dan pupil)."""
    hsv = np.asarray(image.convert("RGB").resize((SIZE, SIZE)).convert("HSV"))
    margin = SIZE // 4
    parts = []
    for region in (hsv, hsv[margin:-margin, margin:-margin]):
        for channel, bins in enumerate(BINS):
            histogram = np.histogram(region[..., channel], bins=bins, range=(0, 256))[0]
            parts.append(histogram / histogram.sum())
        parts.append(region.reshape(-1, 3).mean(axis=0) / 255.0)
        parts.append(region.reshape(-1, 3).std(axis=0) / 255.0)
    return np.concatenate(parts)


def features_for(paths: list[str | Path]) -> np.ndarray:
    rows = []
    for path in paths:
        with Image.open(path) as image:
            rows.append(hsv_features(image))
    return np.stack(rows)


class HsvClassifier:
    """Regresi logistik atas fitur HSV; kekuatan regularisasi dipilih pada validasi."""

    STRENGTHS = (0.01, 0.1, 1.0, 10.0, 100.0)

    def fit(self, train_x, train_y, validation_x, validation_y, score) -> "HsvClassifier":
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler

        best = None
        for strength in self.STRENGTHS:
            model = make_pipeline(
                StandardScaler(),
                LogisticRegression(C=strength, class_weight="balanced", max_iter=5000),
            ).fit(train_x, train_y)
            value = score(validation_y, model.predict(validation_x))
            if best is None or value > best[0]:
                best = (value, strength, model)
        _, self.strength, self.model = best
        return self

    def predict(self, features: np.ndarray) -> np.ndarray:
        return self.model.predict(features)
