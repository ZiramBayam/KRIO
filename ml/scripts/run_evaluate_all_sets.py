#!/usr/bin/env python3
"""Latih tiap kombinasi data latih x jenis ciri x pengklasifikasi, uji pada semua dataset yang tidak ikut melatih. Kaggle (CPU).

Ujian: C periode 1, C periode 2-3, D (mata), MFED, dan dataset mata baru (beserta
dua bagiannya). Dataset yang dipakai melatih tidak diuji (kosong, "-" di tabel).
Gabungan model dipilih dari 20% data latih saja, tidak pernah dari dataset uji.

Fitur: keluaran `binary-study`, `extract-more`, `combine-c`, `evaluate-new`, dan
`extract-c1` (fitur C periode 1).
Keluaran: all_sets_<kombinasi>.csv (satu baris per model dan ujian).
"""
from __future__ import annotations

import argparse
import itertools
from pathlib import Path

import numpy as np
import pandas as pd

from ml.cv import combine, crossset, newset
from ml.scripts.run_evaluate_new_fit import (CLASSIFIERS, GROUP_OF, REPOSITORY, SOURCES, holdout, load_group,
                                             subsets)

TEST_GROUP = {"C periode 1": "eye_C1", "C periode 2-3": "eye_C", "D": "eye_D_mata", "MFED": "eye_MFED",
              "Baru": "eye_NEW"}


def rows_for(label: str, model: str, family: str, tests: dict, probabilities: dict) -> list[dict]:
    """Skor satu model pada tiap ujian yang diberikan, ditambah bagian dataset baru."""
    rows = []
    for test, data in tests.items():
        parts = {test: np.arange(len(data["y"]))}
        if test == "Baru":
            names = {"semua (814)": "Baru", "valid+test": "Baru (valid+test)",
                     "train (satu salinan)": "Baru (train satu salinan)"}
            parts = {names[k]: v for k, v in data["subsets"].items()}
        for name, index in parts.items():
            rows.append(crossset.result_row(data["y"][index], probabilities[test][index], model=model,
                                            family=family, data_latih=label, uji=name))
    return rows


def evaluate_combo(names: tuple, y: np.ndarray, source: np.ndarray, train_features: dict, tests: dict,
                   keys: list, classifiers: tuple = CLASSIFIERS) -> list[dict]:
    """Semua baris hasil untuk satu kombinasi data latih (`names`)."""
    label = "+".join(names)
    choose = holdout(y, source)
    fit_part = np.setdiff1d(np.arange(len(y)), choose)
    rows, probs, selection, candidates = [], {}, {}, []
    for key in keys:
        x = train_features[key]
        for classifier in classifiers:
            name = f"{key} + {classifier}"
            probs[name] = {t: combine.fit_predict(classifier, x, y, d["features"][key]) for t, d in tests.items()}
            selection[name] = combine.fit_predict(classifier, x[fit_part], y[fit_part], x[choose])
            candidates.append(name)
            rows += rows_for(label, name, "fitur beku + pengklasifikasi", tests, probs[name])
        print(label, key, flush=True)
    order = np.argsort([combine.auc(y[choose], selection[c]) for c in candidates])[::-1]
    weights = combine.greedy_weights(np.stack([selection[c] for c in candidates]), y[choose])
    members = {"rata-rata semua kandidat": list(range(len(candidates))),
               "rata-rata 3 teratas": list(order[:3]), "rata-rata 7 teratas": list(order[:7])}
    for name, chosen in members.items():
        merged = {t: np.mean([probs[candidates[i]][t] for i in chosen], axis=0) for t in tests}
        rows += rows_for(label, f"gabungan + {name}", "gabungan", tests, merged)
    merged = {t: np.sum([w * probs[c][t] for w, c in zip(weights, candidates)], axis=0) for t in tests}
    rows += rows_for(label, "gabungan + pilih maju", "gabungan", tests, merged)
    return rows


def build_tests(label_names: tuple, features: dict, labels: dict, new: pd.DataFrame, new_features: dict,
                c1_features: dict, c1_y: np.ndarray) -> dict:
    """Ujian untuk satu kombinasi: semua dataset yang bukan data latihnya."""
    tests = {}
    for test in crossset.held_out("+".join(label_names)):
        if test == "Baru":
            tests[test] = {"features": new_features, "y": new["y"].to_numpy(), "subsets": subsets(new)}
        elif test == "C periode 1":
            tests[test] = {"features": c1_features, "y": c1_y}
        else:
            source = next(s for s, t in crossset.SOURCE_TEST.items() if t == test)
            tests[test] = {"features": features[source], "y": labels[source]}
    return tests


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--combo", action="append", help="mis. C+MFED+D; boleh diulang, bawaan semua tujuh")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    new = pd.read_csv(next(args.inputs.rglob("new_manifest.csv")))
    c1 = pd.read_csv(next(args.inputs.rglob("c1_manifest.csv")))
    frames = newset.training_frames(args.inputs, REPOSITORY / "ml" / "data" / "processed")
    features = {s: load_group(args.inputs, GROUP_OF[s], len(frames[GROUP_OF[s]])) for s in SOURCES}
    labels = {s: frames[GROUP_OF[s]]["y"].to_numpy() for s in SOURCES}
    new_features = load_group(args.inputs, "eye_NEW", len(new))
    c1_features = load_group(args.inputs, "eye_C1", len(c1))
    keys = sorted(set(new_features) & set(c1_features) & set.intersection(*(set(features[s]) for s in SOURCES)))
    print(len(keys), "jenis ciri:", keys, flush=True)
    wanted = [tuple(c.split("+")) for c in args.combo] if args.combo else [
        c for k in (1, 2, 3) for c in itertools.combinations(SOURCES, k)]
    for names in wanted:
        destination = args.output / f"all_sets_{'+'.join(names)}.csv"
        if destination.exists():
            continue
        training = pd.concat([frames[GROUP_OF[s]].assign(source=s) for s in names], ignore_index=True)
        train_features = {k: np.vstack([features[s][k] for s in names]) for k in keys}
        tests = build_tests(names, features, labels, new, new_features, c1_features, c1["y"].to_numpy())
        rows = evaluate_combo(names, training["y"].to_numpy(), training["source"].to_numpy(), train_features, tests,
                              keys)
        pd.DataFrame(rows).to_csv(destination, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
