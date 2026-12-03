#!/usr/bin/env python3
"""Latih setiap kombinasi data latih x jenis ciri x pengklasifikasi, uji pada dataset baru. Kaggle (CPU).

Data latih: Dataset C (periode 2-3), MFED, mata D, dan semua kombinasinya (7).
Pengklasifikasi: regresi logistik (dua kekuatan), SVM, ExtraTrees, kNN.
Setiap kandidat dilatih dua kali: pada seluruh data latih (untuk menebak dataset
baru) dan pada 80% data latih (untuk menilai pada 20% sisanya). Gabungan dipilih
dari nilai 20% itu, tanpa melihat dataset baru: rata-rata semua, 3 dan 7 teratas,
dan pemilihan bertahap.

Fitur: keluaran `binary-study`, `extract-more`, `combine-c`, dan `evaluate-new`.
Keluaran: new_fit_<kombinasi>.csv, new_fit_<kombinasi>.npz
"""
from __future__ import annotations

import argparse
import itertools
from pathlib import Path

import numpy as np
import pandas as pd

from ml.cv import combine, compare, newset

SOURCES = ("C", "MFED", "D")
GROUP_OF = {"C": "eye_C", "MFED": "eye_MFED", "D": "eye_D_mata"}
CLASSIFIERS = ("logistik", "logistik-kuat", "svm-rbf", "extratrees", "knn")
REPOSITORY = Path(__file__).resolve().parents[2]


def load_group(inputs: Path, group: str, count: int) -> dict[str, np.ndarray]:
    found: dict[str, np.ndarray] = {}
    for file in sorted(inputs.rglob("*.npy")):
        if file.parent.name != group or not file.parent.parent.name.startswith("features"):
            continue
        if file.stem in found:
            continue
        x = np.load(file)
        if len(x) != count:
            raise ValueError(f"{file}: {len(x)} baris, diharapkan {count}")
        found[file.stem] = np.nan_to_num(x.astype(np.float32))
    return found


def holdout(y: np.ndarray, source: np.ndarray, share: float = 0.2, seed: int = 0) -> np.ndarray:
    """Indeks 20% data latih untuk memilih gabungan, berstrata sumber dan kelas."""
    rng = np.random.default_rng(seed)
    picked = []
    for key in np.unique([f"{s}|{v}" for s, v in zip(source, y)]):
        rows = np.flatnonzero(np.array([f"{s}|{v}" for s, v in zip(source, y)]) == key)
        picked.extend(rng.choice(rows, size=max(int(len(rows) * share), 1), replace=False))
    return np.sort(np.array(picked))


def subsets(new: pd.DataFrame) -> dict[str, np.ndarray]:
    """Bagian dataset baru yang dilaporkan terpisah."""
    return {
        "semua (814)": np.arange(len(new)),
        "valid+test": np.flatnonzero(new["group"].isin(["valid", "test"]).to_numpy()),
        "train (satu salinan)": np.flatnonzero((new["group"] == "train").to_numpy()),
    }


def report(label: tuple, probability: np.ndarray, new: pd.DataFrame) -> list[dict]:
    rows = []
    for name, index in subsets(new).items():
        truth = new["y"].to_numpy()[index]
        result = compare.scores(truth, probability[index])
        rows.append({"data_latih": label[0], "model": label[1], "pengklasifikasi": label[2], "uji": name,
                     **{k: v for k, v in result.items() if k != "confusion"}})
    return rows


def run_combo(names: tuple, training, features, new_features, new, keys) -> tuple[list[dict], dict]:
    y = training["y"].to_numpy()
    source = training["source"].to_numpy()
    choose = holdout(y, source)
    fit_part = np.setdiff1d(np.arange(len(y)), choose)
    label = "+".join(names)
    rows, probs, selection, candidates = [], {}, {}, []
    for key in keys:
        x = np.vstack([features[s][key] for s in names])
        for classifier in CLASSIFIERS:
            name = f"{key} | {classifier}"
            probs[name] = combine.fit_predict(classifier, x, y, new_features[key])
            selection[name] = combine.fit_predict(classifier, x[fit_part], y[fit_part], x[choose])
            candidates.append(name)
            rows += report((label, key, classifier), probs[name], new)
        print(label, key, flush=True)
    scores = np.array([combine.auc(y[choose], selection[c]) for c in candidates])
    order = np.argsort(scores)[::-1]
    matrix = np.stack([selection[c] for c in candidates])
    ensembles = {"rata-rata semua kandidat": np.mean([probs[c] for c in candidates], axis=0)}
    for size in (3, 7):
        ensembles[f"rata-rata {size} teratas"] = np.mean([probs[candidates[i]] for i in order[:size]], axis=0)
    weights = combine.greedy_weights(matrix, y[choose])
    ensembles["pilih maju"] = np.sum([w * probs[c] for w, c in zip(weights, candidates)], axis=0)
    for name, probability in ensembles.items():
        rows += report((label, "gabungan", name), probability, new)
        probs[f"GABUNGAN | {name}"] = probability
    return rows, probs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--combo", action="append", help="mis. C+MFED+D; boleh diulang, bawaan semua tujuh")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    new = pd.read_csv(next(args.inputs.rglob("new_manifest.csv")))
    frames = newset.training_frames(args.inputs, REPOSITORY / "ml" / "data" / "processed")
    features = {s: load_group(args.inputs, GROUP_OF[s], len(frames[GROUP_OF[s]])) for s in SOURCES}
    new_features = load_group(args.inputs, "eye_NEW", len(new))
    keys = sorted(set(new_features).intersection(*(set(features[s]) for s in SOURCES)))
    print(len(keys), "jenis ciri:", keys, flush=True)
    wanted = [tuple(c.split("+")) for c in args.combo] if args.combo else [
        c for k in (1, 2, 3) for c in itertools.combinations(SOURCES, k)]
    for names in wanted:
        label = "+".join(names)
        if (args.output / f"new_fit_{label}.csv").exists():
            continue
        training = pd.concat([frames[GROUP_OF[s]].assign(source=s) for s in names], ignore_index=True)
        order_features = {s: features[s] for s in names}
        rows, probs = run_combo(names, training, order_features, new_features, new, keys)
        pd.DataFrame(rows).to_csv(args.output / f"new_fit_{label}.csv", index=False)
        np.savez_compressed(args.output / f"new_fit_{label}.npz", **{k.replace(" ", "_"): v for k, v in probs.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
