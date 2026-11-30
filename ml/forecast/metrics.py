"""MAE dan RMSE keseluruhan serta per segmen (PRD §12.2)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def mae(actual, predicted) -> float:
    return float(np.mean(np.abs(np.asarray(actual) - np.asarray(predicted))))


def rmse(actual, predicted) -> float:
    return float(np.sqrt(np.mean((np.asarray(actual) - np.asarray(predicted)) ** 2)))


def segment_masks(rows: pd.DataFrame, horizon_min: int) -> dict[str, pd.Series]:
    excursion = rows[f"in_excursion_{horizon_min}m"].astype(bool)
    precooling = rows["phase"] == "precooling"
    return {
        "keseluruhan": pd.Series(True, index=rows.index),
        "excursion": excursion,
        "rantai dingin stabil": ~excursion & ~precooling,
        "prapendinginan": precooling,
    }


def evaluate(rows: pd.DataFrame, predicted: np.ndarray, horizon_min: int) -> dict[str, dict]:
    actual = rows[f"target_{horizon_min}m"].to_numpy()
    predicted = np.asarray(predicted)
    report = {}
    for name, mask in segment_masks(rows, horizon_min).items():
        index = mask.to_numpy()
        n = int(index.sum())
        report[name] = {
            "n": n,
            "mae": mae(actual[index], predicted[index]) if n else None,
            "rmse": rmse(actual[index], predicted[index]) if n else None,
        }
    return report
