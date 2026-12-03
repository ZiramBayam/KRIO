"""Foto mata dari semua dataset kita sebagai ujian: C periode 1, C periode 2-3, D, dan MFED."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from ml.cv import dataset, study_data
from ml.cv.labels import binary_targets


def eye_test_sets(inputs: Path, workdir: Path) -> dict[str, pd.DataFrame]:
    """Nama ujian menjadi baris foto dengan `path`, `y` (1 tidak segar), dan `target` 0 untuk pemuat gambar."""
    fish = dataset.load_fish_eyes(inputs, workdir)
    fish = fish.assign(y=binary_targets(fish["target"]))
    groups = study_data.load(inputs, workdir)
    sets = {"C periode 1": fish[fish["period"] == 1], "C periode 2-3": fish[fish["period"] != 1]}
    for name, group in (("D", "eye_D_mata"), ("MFED", "eye_MFED")):
        frame, y = groups[group]
        sets[name] = frame.assign(y=y)
    return {name: frame[["path", "y"]].reset_index(drop=True).assign(target=0) for name, frame in sets.items()}
