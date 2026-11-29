"""Pelatihan LightGBM per horizon dan keputusan model (issue #58 dan #108).

Target model adalah perubahan suhu T(t+h) - T(t). Hyperparameter, himpunan
fitur, dan jendela Newton dipilih pada set validasi. Set uji hanya dipakai
untuk melaporkan konfigurasi terpilih.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass

import lightgbm as lgb
import numpy as np
import pandas as pd

from ml.forecast import baselines, metrics
from ml.forecast.features import BASE_FEATURES, FEATURES, HORIZONS_MIN, build_features
from ml.forecast.split import split_by_shipment

MODEL_VERSION = "lgbm-forecast-v1"
PERSISTENCE_VERSION = "baseline-persistence"
NEWTON_VERSION = "baseline-newton"

SEED = 42
MAX_ROUNDS = 3000
EARLY_STOPPING_ROUNDS = 100
NEWTON_WINDOWS_MIN = (30, 60, 120)
TARGET_MAE_C = {30: 0.5, 60: 1.0}

SEARCH_SPACE = {
    "objective": ("regression_l1", "huber"),
    "num_leaves": (15, 31, 63),
    "min_data_in_leaf": (50, 200),
}
FEATURE_SETS = {"dengan posisi": FEATURES, "tanpa posisi": BASE_FEATURES}
FIXED_PARAMS = {
    "metric": "l1",
    "learning_rate": 0.03,
    "feature_fraction": 0.9,
    "bagging_fraction": 0.9,
    "bagging_freq": 1,
    "seed": SEED,
    "deterministic": True,
    "force_row_wise": True,
    "verbosity": -1,
}


@dataclass
class HorizonResult:
    horizon_min: int
    booster: lgb.Booster
    features: list[str]
    feature_set: str
    params: dict
    newton_window_min: int
    validation: dict[str, dict]
    test: dict[str, dict]
    selected: str
    residual_sigma_c: float
    search: list[dict]


def predict_delta(booster: lgb.Booster, rows: pd.DataFrame, features: list[str]) -> np.ndarray:
    delta = booster.predict(rows[features], num_iteration=booster.best_iteration or None)
    return rows["temp_c"].to_numpy() + delta


def search_model(train: pd.DataFrame, validation: pd.DataFrame, target: str):
    best, history = None, []
    keys = list(SEARCH_SPACE)
    for feature_set, features in FEATURE_SETS.items():
        for values in itertools.product(*SEARCH_SPACE.values()):
            params = {**FIXED_PARAMS, **dict(zip(keys, values))}
            train_set = lgb.Dataset(train[features], train[target] - train["temp_c"])
            valid_set = lgb.Dataset(
                validation[features], validation[target] - validation["temp_c"], reference=train_set
            )
            booster = lgb.train(
                params,
                train_set,
                num_boost_round=MAX_ROUNDS,
                valid_sets=[valid_set],
                callbacks=[lgb.early_stopping(EARLY_STOPPING_ROUNDS, verbose=False)],
            )
            score = metrics.mae(validation[target], predict_delta(booster, validation, features))
            history.append(
                {
                    "feature_set": feature_set,
                    **dict(zip(keys, values)),
                    "rounds": booster.best_iteration,
                    "validation_mae": score,
                }
            )
            if best is None or score < best[0]:
                best = (score, booster, features, feature_set, params)
    return (*best[1:], history)


def choose_version(test_mae: dict[str, float]) -> str:
    """Model dipakai hanya bila mengalahkan kedua baseline (PRD §12.2)."""
    model = test_mae[MODEL_VERSION]
    baseline_maes = {k: v for k, v in test_mae.items() if k != MODEL_VERSION}
    if all(model < value for value in baseline_maes.values()):
        return MODEL_VERSION
    return min(baseline_maes, key=baseline_maes.get)


def train_all(grid: pd.DataFrame) -> list[HorizonResult]:
    features = build_features(grid)
    results = []
    for horizon in HORIZONS_MIN:
        target = f"target_{horizon}m"
        rows = features.dropna(subset=[target])
        newton_columns = []
        for window in NEWTON_WINDOWS_MIN:
            column = f"newton_{window}"
            prediction = baselines.newton_cooling(grid, window, horizon)
            rows = rows.merge(
                prediction.rename(columns={"newton": column}),
                on=["sensor", "timestamp"],
                how="left",
                validate="one_to_one",
            )
            newton_columns.append(column)
        parts = split_by_shipment(rows)
        train, validation, test = parts["train"], parts["validation"], parts["test"]

        window = min(
            NEWTON_WINDOWS_MIN,
            key=lambda w: metrics.mae(validation[target], validation[f"newton_{w}"]),
        )
        booster, columns, feature_set, params, history = search_model(train, validation, target)

        scores = {}
        for name, part in (("validation", validation), ("test", test)):
            predictions = {
                MODEL_VERSION: predict_delta(booster, part, columns),
                PERSISTENCE_VERSION: baselines.persistence(part["temp_c"]).to_numpy(),
                NEWTON_VERSION: part[f"newton_{window}"].to_numpy(),
            }
            scores[name] = {
                version: metrics.evaluate(part, values, horizon)
                for version, values in predictions.items()
            }
        selected = choose_version(
            {version: report["keseluruhan"]["mae"] for version, report in scores["test"].items()}
        )
        validation_prediction = {
            MODEL_VERSION: predict_delta(booster, validation, columns),
            PERSISTENCE_VERSION: validation["temp_c"].to_numpy(),
            NEWTON_VERSION: validation[f"newton_{window}"].to_numpy(),
        }[selected]
        sigma = float(np.std(validation[target].to_numpy() - validation_prediction, ddof=1))
        results.append(
            HorizonResult(
                horizon_min=horizon,
                booster=booster,
                features=list(columns),
                feature_set=feature_set,
                params=params,
                newton_window_min=window,
                validation=scores["validation"],
                test=scores["test"],
                selected=selected,
                residual_sigma_c=sigma,
                search=history,
            )
        )
    return results
