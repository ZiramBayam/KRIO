"""Fitur warna dan tekstur buatan tangan, mengikuti Hoang dkk. (arXiv:2510.17145).

Statistik, rasio, dan persentil pada ruang RGB, HSV, dan CIELAB, ditambah LBP
dan GLCM pada kanal b*. Rumus rasio varians tidak dijelaskan di makalah; di sini
dipakai perbandingan varians antar pasangan kanal.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

SIZE = 224
PERCENTILES = (5, 25, 50, 75, 95)
GLCM_ANGLES = (0, np.pi / 4, np.pi / 2, 3 * np.pi / 4)


def _statistics(channel: np.ndarray) -> list[float]:
    values = channel.ravel().astype(float)
    mean, std = values.mean(), values.std()
    centred = (values - mean) / (std + 1e-9)
    histogram = np.histogram(values, bins=64)[0] / values.size
    entropy = -(histogram[histogram > 0] * np.log2(histogram[histogram > 0])).sum()
    return [mean, std, (centred**3).mean(), (centred**4).mean(), entropy,
            (centred**5).mean(), (centred**6).mean()]


def features(image: Image.Image) -> np.ndarray:
    from skimage.color import rgb2hsv, rgb2lab
    from skimage.feature import graycomatrix, graycoprops, local_binary_pattern

    rgb = np.asarray(image.convert("RGB").resize((SIZE, SIZE), Image.BILINEAR), dtype=float) / 255.0
    spaces = (rgb, rgb2hsv(rgb), rgb2lab(rgb))
    row: list[float] = []
    for space in spaces:
        channels = [space[..., i] for i in range(3)]
        for channel in channels:
            row += _statistics(channel)
            row += np.percentile(channel, PERCENTILES).tolist()
            histogram = np.histogram(channel, bins=16)[0].astype(float)
            row += (histogram / (np.linalg.norm(histogram) + 1e-9)).tolist()
        variances = [channel.var() for channel in channels]
        row += [variances[a] / (variances[b] + 1e-9) for a, b in ((0, 1), (0, 2), (1, 2))]
    blue_yellow = np.clip((spaces[2][..., 2] + 128.0), 0, 255).astype(np.uint8)
    pattern = local_binary_pattern(blue_yellow, P=8, R=1, method="uniform")
    row += (np.histogram(pattern, bins=10, range=(0, 10))[0] / pattern.size).tolist()
    matrix = graycomatrix(blue_yellow // 8, [3], GLCM_ANGLES, levels=32, symmetric=True, normed=True)
    for name in ("contrast", "homogeneity", "energy", "correlation"):
        values = graycoprops(matrix, name)[0]
        row += [values.mean(), values.max() - values.min()]
    return np.asarray(row, dtype=np.float32)
