"""Skor organoleptik Dataset D (DaFiF) dari tabel artikelnya (lanjutan #73).

Sumber: Prasetyo dkk. (2024), Data in Brief 57, 111016, Tabel 3, CC BY 4.0.
Penilaian SNI 2729:2013 (skala 1-9) atas enam parameter, empat sesi per hari,
dilakukan pada ikan lain yang disimpan bersama ikan yang difoto. Labelnya karena
itu berlaku per spesies dan hari, bukan per foto.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET

import pandas as pd

SPECIES = ("mackerel", "tilapia", "tuna")
PARAMETERS = ("eye", "gill", "mucus", "meat", "smell", "texture")
FRESH_MINIMUM = 7.0
"""Nilai organoleptik minimum ikan segar menurut SNI 2729:2013."""
VALID_SCORES = range(1, 10)


def parse_table(xml_text: str, label: str = "Table 3") -> pd.DataFrame:
    """Satu baris per hari, sesi, dan spesies. Sel kosong atau di luar skala menjadi NaN."""
    root = ET.fromstring(xml_text)
    table = next(
        (w for w in root.iter("table-wrap") if (w.findtext("label") or "").strip() == label), None
    )
    if table is None:
        raise ValueError(f"{label} tidak ditemukan")
    width = len(SPECIES) * len(PARAMETERS)
    rows, day = [], None
    for line in table.iter("tr"):
        cells = [" ".join("".join(cell.itertext()).split()) for cell in line]
        if len(cells) == width + 2:
            day = int(cells[0]) if cells[0] else day
            cells = cells[1:]
        if len(cells) != width + 1 or not cells[0].isdigit():
            continue
        values = [int(v) if v.isdigit() and int(v) in VALID_SCORES else None for v in cells[1:]]
        for index, species in enumerate(SPECIES):
            part = values[index * len(PARAMETERS) : (index + 1) * len(PARAMETERS)]
            rows.append({"day": day, "session": int(cells[0]), "species": species,
                         **dict(zip(PARAMETERS, part))})
    return pd.DataFrame(rows).astype({name: float for name in PARAMETERS})


def daily_scores(scores: pd.DataFrame) -> pd.DataFrame:
    """Rata-rata per spesies dan hari: seluruh parameter (`overall`) dan mata (`eye`)."""
    grouped = scores.groupby(["species", "day"])[list(PARAMETERS)].mean()
    result = pd.DataFrame({"overall": grouped.mean(axis=1), "eye": grouped["eye"]})
    return result.dropna().reset_index()


def not_fresh(frame: pd.DataFrame, daily: pd.DataFrame, column: str = "overall") -> pd.Series:
    """1 bila skor spesies-hari foto di bawah batas segar, selain itu 0."""
    merged = frame[["species", "day"]].merge(daily, on=["species", "day"], how="left")
    if merged[column].isna().any():
        raise ValueError("ada foto tanpa skor organoleptik")
    return pd.Series((merged[column] < FRESH_MINIMUM).astype(int).to_numpy(), index=frame.index)
