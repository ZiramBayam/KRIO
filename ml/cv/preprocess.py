"""Pra-proses inferensi yang sama untuk evaluasi dan pemakaian model."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageOps

INPUT_SIZE = 224
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)


def to_array(image: Image.Image) -> np.ndarray:
    """Gambar mata menjadi array (3, 224, 224) ternormalisasi ImageNet."""
    rgb = ImageOps.exif_transpose(image).convert("RGB").resize((INPUT_SIZE, INPUT_SIZE), Image.BILINEAR)
    values = np.asarray(rgb, dtype=np.float32) / 255.0
    values = (values - np.array(MEAN, dtype=np.float32)) / np.array(STD, dtype=np.float32)
    return values.transpose(2, 0, 1)
