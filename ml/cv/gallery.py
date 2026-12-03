"""Lembar foto uji: foto asli, tebakan model, dan label yang benar."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

NAMES = {0: "segar", 1: "tidak segar"}


def caption(truth: int, probability: float) -> str:
    """Dua baris: label benar dan tebakan model dengan peluang tidak segarnya."""
    guess = int(probability >= 0.5)
    return f"Asli: {NAMES[truth]}\nModel: {NAMES[guess]} (P={probability:.2f})".replace(".", ",")


def sheet(items: list[dict], path: str | Path, columns: int = 6, rows: int = 8, radius: float | None = None,
          thumb: int = 160, title: str | None = None) -> None:
    """Satu halaman. Tiap item: `path`, `y` (0/1), `probability`. Bingkai hijau = benar, merah = salah.

    `radius` menggambar lingkaran putus-putus area mata yang dibaca model.
    """
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    figure, axes = plt.subplots(rows, columns, figsize=(columns * 2.1, rows * 2.45 + (0.5 if title else 0)))
    for axis in np.atleast_1d(axes).ravel():
        axis.axis("off")
    for axis, item in zip(np.atleast_1d(axes).ravel(), items):
        with Image.open(item["path"]) as image:
            shown = ImageOps.exif_transpose(image).convert("RGB").resize((thumb, thumb), Image.BILINEAR)
        axis.imshow(shown)
        if radius:
            axis.add_patch(plt.Circle((thumb / 2, thumb / 2), radius * thumb, fill=False, color="white",
                                      linestyle="--", linewidth=0.8))
        correct = int(item["probability"] >= 0.5) == int(item["y"])
        colour = "#2e9e4f" if correct else "#d0312d"
        axis.set_title(caption(int(item["y"]), float(item["probability"])), fontsize=7, color=colour)
        axis.axis("on")
        axis.set_xticks([])
        axis.set_yticks([])
        for spine in axis.spines.values():
            spine.set_edgecolor(colour)
            spine.set_linewidth(2.5)
    if title:
        figure.suptitle(title, fontsize=11, y=0.995)
    figure.tight_layout(rect=(0, 0, 1, 0.97 if title else 1))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=70, pil_kwargs={"quality": 85} if str(path).endswith(".jpg") else {})
    plt.close(figure)


def pages(items: list[dict], folder: str | Path, prefix: str, per_page: int = 48, columns: int = 6,
          **options) -> list[Path]:
    """Semua foto sebagai halaman berurutan; mengembalikan daftar berkas."""
    rows = per_page // columns
    written = []
    for number, start in enumerate(range(0, len(items), per_page), 1):
        file = Path(folder) / f"{prefix}_halaman_{number:03d}.jpg"
        sheet(items[start : start + per_page], file, columns, rows,
              title=f"{prefix} — halaman {number}", **options)
        written.append(file)
    return written
