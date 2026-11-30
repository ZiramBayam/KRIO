"""Label, split, dan pemeriksaan data Dataset C dan D (issue #72, PRD §12.5).

Kedua dataset memberi label yang pada dasarnya berarti perkiraan kesegaran
menurut hari penyimpanan. Dataset C dipakai melatih; Dataset D hanya menjadi
ujian luar dengan label perkiraan dari hari penyimpanan.
"""
from __future__ import annotations

import re
from datetime import date

import numpy as np
from PIL import Image

CLASSES = ("sangat_segar", "segar", "tidak_segar")
BINARY_CLASSES = ("segar", "tidak_segar")
"""Versi dua kelas untuk percobaan: sangat_segar dan segar digabung."""
C_CLASS_NAMES = {"Highly Fresh": "sangat_segar", "Fresh": "segar", "Not Fresh": "tidak_segar"}

def binary_targets(targets: np.ndarray) -> np.ndarray:
    """Indeks tiga kelas menjadi 1 bila tidak_segar, selain itu 0."""
    return (np.asarray(targets) == CLASSES.index("tidak_segar")).astype(int)


# Tiga periode pemotretan Dataset C (tanggal pada nama berkas, tahun 2019).
C_PERIODS = {
    1: (date(2019, 9, 30), date(2019, 10, 5)),
    2: (date(2019, 10, 14), date(2019, 10, 19)),
    3: (date(2019, 11, 10), date(2019, 11, 15)),
}
C_VALIDATION_SPECIES = ("Rastrelliger faughni", "Upeneus moluccensis")

_C_FILE_DATE = re.compile(r"(20\d{2})(\d{2})(\d{2})")


def c_split(species: str, period: int) -> str:
    """Uji: periode 1. Validasi: dua spesies pada periode 2. Sisanya latih."""
    if period == 1:
        return "test"
    if period == 2 and species in C_VALIDATION_SPECIES:
        return "validation"
    return "train"


def parse_c_path(path: str) -> dict:
    """`Chanos Chanos - Fresh/IMG_20191002_062711.jpg` menjadi metadata baris."""
    folder, name = path.rsplit("/", 1)
    species_raw, class_name = (part.strip() for part in folder.split("/")[-1].split(" - "))
    species = " ".join(species_raw.split()).capitalize()
    match = _C_FILE_DATE.search(name)
    if not match:
        raise ValueError(f"tanggal pemotretan tidak ada pada nama berkas: {path}")
    taken = date(*map(int, match.groups()))
    period = next((key for key, (start, end) in C_PERIODS.items() if start <= taken <= end), None)
    if period is None:
        raise ValueError(f"tanggal di luar tiga periode pemotretan: {path}")
    return {
        "dataset": "fish_eyes",
        "source_path": path,
        "species": species,
        "label": C_CLASS_NAMES[class_name],
        "taken_on": taken.isoformat(),
        "period": period,
        "split": c_split(species, period),
    }


def d_label(day: int) -> str:
    """Perkiraan mengikuti Dataset C: hari 1-2, 3-4, lalu 5 ke atas."""
    if day < 1:
        raise ValueError("hari penyimpanan dimulai dari 1")
    if day <= 2:
        return "sangat_segar"
    return "segar" if day <= 4 else "tidak_segar"


def parse_d_path(path: str) -> dict:
    """`Day 3/Session 1/Tuna/x.jpg` menjadi metadata baris."""
    day_part, session_part, species, _ = path.split("/")[-4:]
    day = int(day_part.split()[-1])
    return {
        "dataset": "dafif",
        "source_path": path,
        "species": species.lower(),
        "label": d_label(day),
        "day": day,
        "session": int(session_part.split()[-1]),
        "in_c_day_range": day <= 6,
        "split": "external_test",
    }


def dhash(image: Image.Image, size: int = 8) -> int:
    """Hash perseptual untuk menemukan gambar yang nyaris sama."""
    small = np.asarray(image.convert("L").resize((size + 1, size), Image.LANCZOS), dtype=np.int16)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return int("".join("1" if bit else "0" for bit in bits), 2)


def near_duplicates(hashes: list[int], max_distance: int = 4) -> list[tuple[int, int]]:
    """Pasangan indeks dengan jarak Hamming hash paling besar `max_distance`."""
    values = np.array(hashes, dtype=np.uint64)
    pairs = []
    for index in range(len(values) - 1):
        difference = values[index + 1 :] ^ values[index]
        distance = np.unpackbits(difference.view(np.uint8).reshape(-1, 8), axis=1).sum(axis=1)
        pairs.extend((index, index + 1 + int(offset)) for offset in np.nonzero(distance <= max_distance)[0])
    return pairs
