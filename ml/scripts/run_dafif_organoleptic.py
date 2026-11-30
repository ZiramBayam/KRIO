#!/usr/bin/env python3
"""Unduh Tabel 3 artikel DaFiF dan simpan skor organoleptiknya.

Keluaran: ml/data/processed/dafif_organoleptic.csv

Jalankan dari root repo:
    python3 -m ml.scripts.run_dafif_organoleptic
"""
from __future__ import annotations

import urllib.request
from pathlib import Path

from ml.cv import organoleptic

URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC11528684/fullTextXML"
OUTPUT = Path(__file__).resolve().parents[1] / "data" / "processed" / "dafif_organoleptic.csv"


def main() -> int:
    with urllib.request.urlopen(URL, timeout=120) as response:
        scores = organoleptic.parse_table(response.read().decode("utf-8"))
    scores.to_csv(OUTPUT, index=False, float_format="%.0f", lineterminator="\n")
    print(organoleptic.daily_scores(scores).round(2).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
