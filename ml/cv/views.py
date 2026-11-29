"""Bagian gambar yang diperlihatkan ke model pada eksplorasi CV."""
from __future__ import annotations

import numpy as np
from PIL import Image

EYE_RADIUS = 0.42
BACKGROUND_RADIUS = 0.40


def _circle(size: int, radius: float) -> np.ndarray:
    """True di dalam lingkaran berpusat; radius relatif terhadap sisi gambar."""
    axis = (np.arange(size) + 0.5) / size - 0.5
    return axis[None, :] ** 2 + axis[:, None] ** 2 <= radius**2


def apply_view(image: Image.Image, view: str, size: int = 224) -> Image.Image:
    """`penuh`, `tengah` (potong 70%), `mata` (di luar lingkaran dihapus), atau
    `latar` (mata dihapus; hanya untuk memeriksa jalan pintas)."""
    rgb = image.convert("RGB")
    if view == "tengah":
        width, height = rgb.size
        dx, dy = round(width * 0.15), round(height * 0.15)
        rgb = rgb.crop((dx, dy, width - dx, height - dy))
    rgb = rgb.resize((size, size), Image.BILINEAR)
    if view in ("penuh", "tengah"):
        return rgb
    values = np.asarray(rgb).copy()
    if view == "mata":
        values[~_circle(size, EYE_RADIUS)] = 127
    elif view == "latar":
        values[_circle(size, BACKGROUND_RADIUS)] = 127
    else:
        raise ValueError(f"tampilan tidak dikenal: {view}")
    return Image.fromarray(values)
