"""Potongan laporan Markdown dan lembar contoh gambar."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw


def table(header: list[str], rows: list[list]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return lines


def count_table(frame: pd.DataFrame, rows: str, columns: str, order: list[str]) -> list[str]:
    """Tabel jumlah baris menurut dua kolom, dengan total per baris."""
    counts = pd.crosstab(frame[rows], frame[columns]).reindex(columns=order, fill_value=0)
    body = [[index, *values, sum(values)] for index, values in zip(counts.index, counts.to_numpy().tolist())]
    body.append(["Total", *counts.sum().tolist(), len(frame)])
    return table([rows, *order, "total"], body)


def contact_sheet(
    items: list[tuple[str, Path]], destination: Path, columns: int = 10, cell: int = 128
) -> None:
    """Kisi gambar berlabel untuk diperiksa mata."""
    rows = (len(items) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * cell, rows * (cell + 12)), "white")
    draw = ImageDraw.Draw(sheet)
    for position, (label, path) in enumerate(items):
        x, y = (position % columns) * cell, (position // columns) * (cell + 12)
        draw.text((x + 2, y), label, fill="black")
        if path.exists():
            with Image.open(path) as image:
                image.thumbnail((cell, cell))
                sheet.paste(image.convert("RGB"), (x, y + 12))
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination, quality=85)
