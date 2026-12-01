"""Model final kesegaran ikan dari foto close-up mata: `cv-eye-v3`.

ConvNeXt-Base pretrained (dibekukan) + regresi logistik pada area mata.
Dua kelas: `segar` dan `tidak_segar`. Pengaturan di bawah ditetapkan dari
optimasi area mata (radius, data latih, kekuatan regularisasi) sebelum uji
akhir. `cv-eye-v3` dilatih dengan MFED + mata Dataset D lewat
`ml/notebooks/21_model_final_v3.ipynb` dan menggantikan `cv-eye-v2`
(`20_model_final.ipynb`, dilatih juga dengan Dataset C). Pipeline kedua versi
sama; hanya foto latihnya yang berbeda.

Pemakaian setelah berkas ONNX diunduh:

    from ml.cv.final import FinalFreshnessModel

    hasil = FinalFreshnessModel("cv-eye-v3.onnx").classify(PIL.Image.open(foto_mata))

Hasil adalah perkiraan, bukan penentu keamanan pangan. Lihat
`ml/models/cv/final/README.md`.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from ml.cv.preprocess import INPUT_SIZE
from ml.cv.views import _circle

MODEL_VERSION = "cv-eye-v3"
BACKBONE = "convnext_base.fb_in22k_ft_in1k"
RADIUS = 0.36
"""Radius lingkaran area mata, relatif terhadap sisi gambar."""
STRENGTH = 0.01
"""C regresi logistik."""
THRESHOLD = 0.5
LOW_CONFIDENCE = 0.7
"""Di bawah ini hasil ditandai kurang yakin. Peluang model tidak dikalibrasi."""
CLASSES = ("segar", "tidak_segar")
FILL = 127 / 255


def eye_mask() -> np.ndarray:
    """True pada area mata yang dipertahankan; (224, 224)."""
    return _circle(INPUT_SIZE, RADIUS)


def to_input(image: Image.Image) -> np.ndarray:
    """Gambar menjadi array (3, 224, 224) bernilai 0-1.

    Masukan model ONNX. Penutupan luar lingkaran dan normalisasi warna sudah ada
    di dalam model.
    """
    rgb = ImageOps.exif_transpose(image).convert("RGB").resize((INPUT_SIZE, INPUT_SIZE), Image.BILINEAR)
    return (np.asarray(rgb, dtype=np.float32) / 255.0).transpose(2, 0, 1)


def head_probability(features: np.ndarray, head: dict) -> np.ndarray:
    """Peluang tidak segar dari ciri ConvNeXt memakai kepala yang disimpan."""
    scaled = (features - np.asarray(head["mean"])) / np.asarray(head["scale"])
    score = scaled @ np.asarray(head["coefficient"]) + head["intercept"]
    return 1.0 / (1.0 + np.exp(-score))


def describe(probability: float, version: str = MODEL_VERSION) -> dict:
    """Keluaran dengan kolom yang sama seperti `ml.cv.predict.FreshnessModel`."""
    spoiled = probability >= THRESHOLD
    confidence = float(probability if spoiled else 1.0 - probability)
    return {
        "freshness_class": CLASSES[int(spoiled)],
        "confidence": round(confidence, 4),
        "low_confidence": confidence < LOW_CONFIDENCE,
        "model_version": version,
        "probability_not_fresh": round(float(probability), 4),
    }


class FinalFreshnessModel:
    """Inferensi dari berkas ONNX lengkap. Butuh `onnxruntime`."""

    def __init__(self, onnx_path: str | Path, session=None, version: str = MODEL_VERSION) -> None:
        self.version = version
        if session is None:
            import onnxruntime

            session = onnxruntime.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        self.session = session

    def classify(self, eye_image: Image.Image) -> dict:
        batch = to_input(eye_image)[None]
        probability = self.session.run(None, {self.session.get_inputs()[0].name: batch})[0]
        return describe(float(np.asarray(probability).reshape(-1)[0]), self.version)
