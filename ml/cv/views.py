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


BOX_MARGIN = 0.1
"""Kotak deteksi kadang memotong kepala atau ekor, sehingga saat menyembunyikan
badan kotak diperlebar relatif terhadap ukurannya."""


def whole_view(image: Image.Image, box: tuple[float, float, float, float], view: str) -> Image.Image:
    """Foto utuh: `utuh`, `ikan` (hanya kotak badan), atau `latar` (badan ditutup).

    `box` adalah (kiri, atas, kanan, bawah) relatif terhadap ukuran gambar.
    """
    rgb = image.convert("RGB")
    width, height = rgb.size
    left, top, right, bottom = (round(box[0] * width), round(box[1] * height),
                                round(box[2] * width), round(box[3] * height))
    if view == "utuh":
        return rgb
    if view == "ikan":
        side = max(right - left, bottom - top)
        canvas = Image.new("RGB", (side, side), (127, 127, 127))
        canvas.paste(rgb.crop((left, top, right, bottom)), ((side - (right - left)) // 2, (side - (bottom - top)) // 2))
        return canvas
    if view == "latar":
        dx, dy = round((right - left) * BOX_MARGIN), round((bottom - top) * BOX_MARGIN)
        hidden = rgb.copy()
        hidden.paste((127, 127, 127), (max(left - dx, 0), max(top - dy, 0),
                                       min(right + dx, width), min(bottom + dy, height)))
        return hidden
    raise ValueError(f"tampilan tidak dikenal: {view}")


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
