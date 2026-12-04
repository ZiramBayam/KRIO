"""Inferensi ONNX untuk model historis tiga kelas, cv-eye-v1.

Untuk eksperimen cv-eye-v1 dengan metadata historis di `legacy-v1/`:

    from ml.cv.predict import FreshnessModel

    result = FreshnessModel(allow_unvalidated=True).classify(PIL.Image.open(foto_mata))

Butuh `onnxruntime`. Hasil adalah perkiraan kesegaran berbasis hari
penyimpanan, belum divalidasi dengan uji organoleptik. Model yang gagal pada
evaluasi (lihat `metadata.json`) ditolak secara bawaan.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from ml.cv import preprocess
from ml.cv.metrics import softmax

MODEL_DIR = Path(__file__).resolve().parents[1] / "models" / "cv" / "legacy-v1"


ACCEPTED_STATUS = "dipakai"


class ModelNotAccepted(RuntimeError):
    """Model gagal pada evaluasi sehingga tidak boleh dipakai untuk pengguna."""


class FreshnessModel:
    def __init__(self, model_dir: str | Path = MODEL_DIR, allow_unvalidated: bool = False) -> None:
        """`allow_unvalidated=True` hanya untuk percobaan; jangan dipakai pada layanan."""
        model_dir = Path(model_dir)
        self.metadata = json.loads((model_dir / "metadata.json").read_text(encoding="utf-8"))
        if self.metadata["status"] != ACCEPTED_STATUS and not allow_unvalidated:
            raise ModelNotAccepted(f"{self.metadata['model_version']}: {self.metadata['status']}")
        import onnxruntime

        self.session = onnxruntime.InferenceSession(
            str(model_dir / self.metadata["model_file"]), providers=["CPUExecutionProvider"]
        )

    def classify(self, eye_image: Image.Image) -> dict:
        batch = preprocess.to_array(eye_image)[None]
        logits = self.session.run(None, {self.session.get_inputs()[0].name: batch})[0]
        probabilities = softmax(np.asarray(logits), self.metadata["temperature"])[0]
        best = int(probabilities.argmax())
        confidence = float(probabilities[best])
        return {
            "freshness_class": self.metadata["classes"][best],
            "confidence": round(confidence, 4),
            "low_confidence": confidence < self.metadata["low_confidence_threshold"],
            "model_version": self.metadata["model_version"],
        }
