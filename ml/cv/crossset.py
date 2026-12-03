"""Uji lintas dataset: tiap model diuji pada semua dataset yang tidak ikut melatihnya.

Lima ujian: C periode 1 (gelombang foto lain, tidak pernah dipakai melatih),
C periode 2-3, D (potongan mata), MFED, dan dataset mata baru. Sel ujian pada
dataset yang dipakai melatih model dikosongkan ("-"), bukan dianggap nol.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ml.cv import compare

TESTS = ("C periode 1", "C periode 2-3", "D", "MFED", "Baru")
SOURCE_TEST = {"C": "C periode 2-3", "C1": "C periode 1", "D": "D", "MFED": "MFED"}
"""Token data latih -> ujian yang terhalang. "C1" berarti sebagian foto periode 1 ikut melatih."""
LOW, HIGH = 0.15, 0.85
"""Model yang menebak "tidak segar" di bawah LOW atau di atas HIGH pada satu ujian dianggap menebak satu kelas."""
KEYS = ["model", "family", "data_latih"]


def sources(data_latih: str) -> set[str]:
    """Sumber data latih dari teks seperti "C+MFED"; "luar" berarti tidak memakai data kita."""
    return {s for s in data_latih.split("+") if s in SOURCE_TEST}


def held_out(data_latih: str) -> list[str]:
    """Ujian yang boleh diisi: semua kecuali dataset yang dipakai melatih."""
    used = {SOURCE_TEST[s] for s in sources(data_latih)}
    return [t for t in TESTS if t not in used]


def result_row(truth: np.ndarray, probability: np.ndarray, **label) -> dict:
    """Skor satu model pada satu ujian, termasuk porsi foto yang ditebak tidak segar."""
    result = {k: v for k, v in compare.scores(truth, probability).items() if k != "confusion"}
    return {**label, **result, "pos_rate": float(np.mean(np.asarray(probability) >= 0.5))}


def wide(long: pd.DataFrame, metric: str = "macro_f1") -> pd.DataFrame:
    """Satu baris per model: nilai tiap ujian (NaN bila data latih), jumlah ujian, rata-rata, terendah."""
    main = long[long["uji"].isin(TESTS)]
    table = main.pivot_table(index=KEYS, columns="uji", values=metric, aggfunc="first").reindex(columns=list(TESTS))
    rate = main.pivot_table(index=KEYS, columns="uji", values="pos_rate", aggfunc="first").reindex(columns=list(TESTS))
    result = table.copy()
    result["jumlah_ujian"] = table.notna().sum(axis=1)
    result["rata_rata"] = table.mean(axis=1)
    result["terendah"] = table.min(axis=1)
    result["satu_kelas"] = ((rate < LOW) | (rate > HIGH)).any(axis=1)
    result["diurutkan"] = (result["jumlah_ujian"] >= 2) & ~result["satu_kelas"]
    return result.reset_index()


def ranking(table: pd.DataFrame, minimum_tests: int = 2) -> pd.DataFrame:
    """Urut menurun menurut nilai terendah lalu rata-rata; hanya model yang layak diurutkan."""
    kept = table[table["diurutkan"] & (table["jumlah_ujian"] >= minimum_tests)]
    return kept.sort_values(["terendah", "rata_rata"], ascending=False).reset_index(drop=True)


def render(table: pd.DataFrame, digits: int = 3) -> pd.DataFrame:
    """Salinan untuk dibaca orang: sel kosong ditulis "-"."""
    shown = table.copy()
    for column in TESTS:
        if column in shown:
            shown[column] = shown[column].map(lambda v: "-" if pd.isna(v) else f"{v:.{digits}f}")
    for column in ("rata_rata", "terendah"):
        if column in shown:
            shown[column] = shown[column].map(lambda v: "-" if pd.isna(v) else f"{v:.{digits}f}")
    return shown


def gaps(long: pd.DataFrame) -> list[tuple]:
    """Sel yang seharusnya terisi tetapi kosong: (model, data_latih, ujian). Daftar kosong berarti lengkap."""
    present = set(zip(long["model"], long["family"], long["data_latih"], long["uji"]))
    missing = []
    for model, family, latih in long[KEYS].drop_duplicates().itertuples(index=False):
        missing += [(model, latih, t) for t in held_out(latih) if (model, family, latih, t) not in present]
    return missing
