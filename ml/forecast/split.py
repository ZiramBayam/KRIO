"""Pembagian data per pengiriman (issue #57, PRD §12.2).

Urutan kronologis: empat pengiriman pertama untuk latih, pengiriman ke-5
untuk validasi, pengiriman ke-6 untuk uji. Set uji hanya dipakai pada
evaluasi akhir.
"""
from __future__ import annotations

import pandas as pd

SPLIT = {"train": (1, 2, 3, 4), "validation": (5,), "test": (6,)}


def split_by_shipment(features: pd.DataFrame) -> dict[str, pd.DataFrame]:
    known = {shipment for shipments in SPLIT.values() for shipment in shipments}
    unknown = set(features["shipment"].unique()) - known
    if unknown:
        raise ValueError(f"pengiriman di luar rencana split: {sorted(unknown)}")
    return {
        name: features[features["shipment"].isin(shipments)].reset_index(drop=True)
        for name, shipments in SPLIT.items()
    }
