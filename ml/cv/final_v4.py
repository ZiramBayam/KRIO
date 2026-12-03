"""Model final kesegaran ikan dari foto close-up mata: `cv-eye-v4`.

DINOv2 ViT-B/14 pretrained (dibekukan) + regresi logistik, dilatih hanya dengan
mata Dataset C periode 2-3. Dua kelas: `segar` dan `tidak_segar`. Menggantikan
`cv-eye-v3` (`ml/cv/final.py`). Pembungkus ONNX, ambang, dan format keluaran sama
dengan versi sebelumnya; hanya jaringan, radius area mata, dan data latihnya yang
berbeda. Bagian PyTorch dan timm diimpor saat dipakai, sehingga modul ini tetap
bisa dipakai untuk inferensi ONNX tanpa PyTorch.

Pemakaian setelah berkas ONNX tersedia:

    from ml.cv.final_v4 import FinalFreshnessModel

    hasil = FinalFreshnessModel("cv-eye-v4.onnx").classify(PIL.Image.open(foto_mata))

Hasil adalah perkiraan, bukan penentu keamanan pangan. Lihat
`ml/models/cv/final/README.md`.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from ml.cv import final
from ml.cv.final import CLASSES, FILL, LOW_CONFIDENCE, THRESHOLD, describe, head_probability, to_input
from ml.cv.preprocess import INPUT_SIZE
from ml.cv.views import EYE_RADIUS, _circle

MODEL_VERSION = "cv-eye-v4"
BACKBONE = "vit_base_patch14_dinov2.lvd142m"
RADIUS = EYE_RADIUS
"""Radius lingkaran area mata (0,42), relatif terhadap sisi gambar."""
STRENGTH = 0.001
"""C regresi logistik ("logistik kuat" pada studi lintas dataset)."""
FEATURES = 768

__all__ = ["CLASSES", "FILL", "LOW_CONFIDENCE", "THRESHOLD", "describe", "head_probability", "to_input", "Image",
           "MODEL_VERSION", "BACKBONE", "RADIUS", "STRENGTH", "FEATURES", "eye_mask", "FinalFreshnessModel",
           "build_extractor", "extract_features", "train_head", "build_final", "export_onnx", "onnx_probabilities"]


def eye_mask() -> np.ndarray:
    """True pada area mata yang dipertahankan; (224, 224)."""
    return _circle(INPUT_SIZE, RADIUS)


class FinalFreshnessModel(final.FinalFreshnessModel):
    """Inferensi dari berkas ONNX `cv-eye-v4`. Butuh `onnxruntime`."""

    def __init__(self, onnx_path: str | Path, session=None, version: str = MODEL_VERSION) -> None:
        super().__init__(onnx_path, session, version)


def build_extractor(backbone: str = BACKBONE, pretrained: bool = True, radius: float = RADIUS):
    """Modul PyTorch: foto 0-1 (N, 3, 224, 224) -> tutup luar lingkaran -> normalisasi -> ciri beku."""
    import timm
    import torch
    from torch import nn

    class Features(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.backbone = timm.create_model(backbone, pretrained=pretrained, num_classes=0, img_size=INPUT_SIZE)
            config = timm.data.resolve_model_data_config(self.backbone)
            self.register_buffer("mask", torch.from_numpy(_circle(INPUT_SIZE, radius))[None, None])
            self.register_buffer("mean", torch.tensor(config["mean"]).view(1, 3, 1, 1))
            self.register_buffer("std", torch.tensor(config["std"]).view(1, 3, 1, 1))

        def forward(self, image):
            masked = torch.where(self.mask, image, torch.full_like(image, FILL))
            return self.backbone((masked - self.mean) / self.std)

    module = Features().eval()
    for parameter in module.parameters():
        parameter.requires_grad = False
    return module


def load_batch(paths: list) -> np.ndarray:
    rows = []
    for path in paths:
        with Image.open(path) as image:
            rows.append(to_input(image))
    return np.stack(rows)


def extract_features(extractor, paths: list, device: str = "cpu", size: int = 64) -> np.ndarray:
    import torch

    extractor = extractor.to(device)
    parts = []
    for start in range(0, len(paths), size):
        batch = torch.from_numpy(load_batch(paths[start : start + size])).to(device)
        with torch.inference_mode():
            parts.append(extractor(batch).float().cpu().numpy())
    return np.concatenate(parts)


def train_head(x: np.ndarray, y: np.ndarray, strength: float = STRENGTH):
    """Satu-satunya bagian yang dilatih: StandardScaler + regresi logistik kelas seimbang."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    scaler = StandardScaler().fit(x)
    classifier = LogisticRegression(C=strength, class_weight="balanced", max_iter=2000)
    classifier.fit(scaler.transform(x), y)
    head = {"mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist(),
            "coefficient": classifier.coef_[0].tolist(), "intercept": float(classifier.intercept_[0])}
    return head, scaler, classifier


def build_final(extractor, head: dict):
    """Modul PyTorch: foto 0-1 -> peluang tidak segar (N, 1); kepala regresi logistik ikut di dalamnya."""
    import torch
    from torch import nn

    class Final(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.extractor = extractor
            for name in ("mean", "scale", "coefficient"):
                self.register_buffer(f"head_{name}", torch.tensor(head[name], dtype=torch.float32))
            self.register_buffer("intercept", torch.tensor(head["intercept"], dtype=torch.float32))

        def forward(self, image):
            scaled = (self.extractor(image) - self.head_mean) / self.head_scale
            return torch.sigmoid(scaled @ self.head_coefficient + self.intercept).unsqueeze(1)

    return Final().eval().cpu()


def export_onnx(model, example: np.ndarray, path: str | Path) -> None:
    import torch

    torch.onnx.export(model, torch.from_numpy(example), str(path), input_names=["image"],
                      output_names=["probability_not_fresh"],
                      dynamic_axes={"image": {0: "batch"}, "probability_not_fresh": {0: "batch"}},
                      opset_version=17, dynamo=False)


def onnx_probabilities(path: str | Path, paths: list, batch: int = 16) -> np.ndarray:
    """Peluang tidak segar dari berkas ONNX untuk daftar foto."""
    import onnxruntime

    session = onnxruntime.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    return np.concatenate([session.run(None, {"image": load_batch(paths[s : s + batch])})[0][:, 0]
                           for s in range(0, len(paths), batch)])
