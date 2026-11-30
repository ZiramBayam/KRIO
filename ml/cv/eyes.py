"""Menemukan dan memotong mata ikan pada foto seluruh badan Dataset D (issue #72).

Memakai detektor kosakata terbuka OWLv2 yang sudah dilatih; tidak ada
pelatihan di sini. Hasilnya wajib diperiksa lewat lembar contoh.
"""
from __future__ import annotations

from dataclasses import dataclass

DETECTOR = "google/owlv2-base-patch16-ensemble"
QUERIES = ("the eye of a fish", "a fish eye")
MIN_SCORE = 0.05
RELATIVE_SIZE = (0.012, 0.16)
ASPECT = (0.5, 2.0)
CROP_FACTOR = 1.6
"""Sisi potongan relatif terhadap kotak mata, menyerupai bingkai Dataset C."""


@dataclass(frozen=True)
class Detection:
    score: float
    box: tuple[float, float, float, float]
    """(kiri, atas, kanan, bawah) dalam piksel gambar asli."""


def select_eye(detections: list[Detection], width: int, height: int) -> Detection | None:
    """Skor tertinggi di antara kotak yang ukurannya masuk akal untuk mata."""
    longest = max(width, height)

    def plausible(item: Detection) -> bool:
        left, top, right, bottom = item.box
        w, h = right - left, bottom - top
        if w <= 0 or h <= 0 or item.score < MIN_SCORE:
            return False
        return (
            RELATIVE_SIZE[0] <= max(w, h) / longest <= RELATIVE_SIZE[1]
            and ASPECT[0] <= w / h <= ASPECT[1]
        )

    return max((d for d in detections if plausible(d)), key=lambda d: d.score, default=None)


def select_fish(detections: list[Detection], width: int, height: int) -> Detection | None:
    """Skor tertinggi di antara kotak yang cukup besar untuk seluruh badan ikan."""
    area = width * height

    def plausible(item: Detection) -> bool:
        left, top, right, bottom = item.box
        share = max(right - left, 0) * max(bottom - top, 0) / area
        return item.score >= MIN_SCORE and 0.05 <= share <= 0.85

    return max((d for d in detections if plausible(d)), key=lambda d: d.score, default=None)


def crop_box(
    box: tuple[float, float, float, float], width: int, height: int, factor: float = CROP_FACTOR
) -> tuple[int, int, int, int]:
    """Persegi berpusat di mata, digeser agar tetap di dalam gambar."""
    left, top, right, bottom = box
    side = min(round(max(right - left, bottom - top) * factor), width, height)
    x = round((left + right) / 2 - side / 2)
    y = round((top + bottom) / 2 - side / 2)
    x = min(max(x, 0), width - side)
    y = min(max(y, 0), height - side)
    return x, y, x + side, y + side


class EyeDetector:
    def __init__(self, name: str = DETECTOR) -> None:
        import torch
        from transformers import Owlv2ForObjectDetection, Owlv2Processor

        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.processor = Owlv2Processor.from_pretrained(name)
        self.model = Owlv2ForObjectDetection.from_pretrained(name).to(self.device).eval()

    def detect(self, image, queries: tuple[str, ...] = QUERIES) -> list[Detection]:
        """`image` PIL RGB. OWLv2 melapisi gambar menjadi persegi sebelum diskalakan."""
        inputs = self.processor(text=[list(queries)], images=image, return_tensors="pt").to(self.device)
        with self.torch.inference_mode():
            outputs = self.model(**inputs)
        side = max(image.size)
        result = self.processor.post_process_grounded_object_detection(
            outputs=outputs,
            threshold=MIN_SCORE,
            target_sizes=self.torch.tensor([[side, side]], device=self.device),
        )[0]
        return [
            Detection(float(score), tuple(float(v) for v in box))
            for score, box in zip(result["scores"], result["boxes"])
        ]
