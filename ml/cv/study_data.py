"""Pemuatan data studi dua kelas; dipakai bersama agar urutan baris fitur selalu sama."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from ml.cv import dataset, organoleptic
from ml.cv.labels import binary_targets
from ml.cv.views import whole_view

PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed"


def rendered(frame: pd.DataFrame, folder: Path, render) -> list[str]:
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for row in frame.itertuples():
        destination = folder / f"{Path(row.path).stem}.jpg"
        if not destination.exists():
            with Image.open(row.path) as image:
                render(image, row).save(destination, quality=95)
        paths.append(str(destination))
    return paths


def render_whole(frame: pd.DataFrame, workdir: Path, view: str) -> list[str]:
    return rendered(frame, workdir / f"whole_{view}",
                    lambda image, r: whole_view(image, (r.left, r.top, r.right, r.bottom), view))


def _dafif_columns(frame: pd.DataFrame) -> pd.DataFrame:
    day_text = frame["day"].astype(str)
    # `capture` menyimpan nomor sesi pemotretan dalam sehari dari manifes.
    return frame.assign(capture=frame["session"], session="D" + day_text,
                        lot_day=frame["species"] + " " + day_text, lot=frame["species"], order=frame["day"])


def load(inputs: Path, workdir: Path) -> dict[str, tuple[pd.DataFrame, np.ndarray]]:
    """Nama kelompok menjadi (baris foto, label 0 segar atau 1 tidak segar).

    `eye_C` tanpa periode 1; label Dataset D mengikuti organoleptik SNI 2729:2013.
    Tiap baris memuat `session` (kelompok ambang) dan `lot_day` (satu lot satu hari).
    """
    daily = organoleptic.daily_scores(pd.read_csv(PROCESSED / "dafif_organoleptic.csv"))
    rejected = set(pd.read_csv(PROCESSED / "dafif_rejected.csv")["file"])

    fish = dataset.load_fish_eyes(inputs, workdir)
    fish = fish[fish["period"] != 1].reset_index(drop=True)
    taken = pd.to_datetime(fish["taken_on"])
    fish = fish.assign(
        session=fish["taken_on"], lot_day=fish["species"] + " " + fish["taken_on"],
        lot=fish["species"] + " p" + fish["period"].astype(str), order=taken.map(pd.Timestamp.toordinal),
    )
    mfed = dataset.load_mfed(inputs, workdir)
    # MFED tidak mencantumkan sesi per berkas; kelompok acak hanya untuk pembagian ambang.
    mfed = mfed.assign(session=(np.arange(len(mfed)) % 5).astype(str), lot_day=mfed["label"])
    d_eye = _dafif_columns(dataset.load_dafif(inputs, rejected))
    d_whole = _dafif_columns(dataset.load_dafif_whole(inputs, workdir))
    return {
        "eye_C": (fish, binary_targets(fish["target"])),
        "eye_MFED": (mfed, binary_targets(mfed["target"])),
        "eye_D_mata": (d_eye, organoleptic.not_fresh(d_eye, daily).to_numpy()),
        "whole": (d_whole, organoleptic.not_fresh(d_whole, daily).to_numpy()),
    }
