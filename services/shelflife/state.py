"""Keadaan umur simpan satu pengiriman (issue #66, F3, PRD §6 dan §13).

Modul murni: menggabungkan kinetika (``kinetics.py``) dengan suhu prediksi
(PRD §12.2) menjadi satu baris tabel ``shelf_life_states``.

D dihitung ulang dari seluruh pembacaan pengiriman, sehingga data ``buffered``
yang terlambat tiba ikut terhitung pada posisi waktunya.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Mapping, Sequence

from .kinetics import KineticParams, accumulate_decay, mkt_c, project_remaining_pct, remaining_pct

PROJECTION_MIN = 60


@dataclass(frozen=True)
class ShelfLifeState:
    updated_at: datetime
    accumulated_decay: float
    remaining_pct: float
    projected_pct_60m: float | None
    mkt_c: float
    projection_model_version: str | None


def compute_state(
    readings: Sequence[tuple[datetime, float]],
    params: KineticParams,
    forecast: Sequence[dict] = (),
    *, time_scales: Mapping[datetime, float] | None = None,
) -> ShelfLifeState | None:
    """None bila belum ada pembacaan.

    ``forecast`` adalah keluaran ``ForecastModel.forecast()``; proyeksi hanya
    diisi bila mencakup horizon 60 menit.
    """
    if not readings:
        return None
    ordered = sorted(readings, key=lambda row: row[0])
    latest_ts, latest_temp = ordered[-1]
    decay = accumulate_decay(ordered, params, time_scales=time_scales)

    projected, version = None, None
    ahead = {row["horizon_min"]: row for row in forecast}
    if PROJECTION_MIN in ahead:
        points = [(horizon, row["predicted_c"]) for horizon, row in ahead.items()]
        projected = project_remaining_pct(decay, latest_temp, points, params)
        version = ahead[PROJECTION_MIN]["model_version"]

    return ShelfLifeState(
        updated_at=latest_ts,
        accumulated_decay=decay,
        remaining_pct=remaining_pct(decay),
        projected_pct_60m=projected,
        mkt_c=mkt_c(ordered, params.ea_j_per_mol),
        projection_model_version=version,
    )
