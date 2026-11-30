"""Alat studi dua kelas (segar vs tidak segar) atas fitur beku (lanjutan #73).

Label 1 berarti tidak segar. Akurasi seimbang 0,5 setara menebak.
"""
from __future__ import annotations

import numpy as np

Fold = tuple[np.ndarray, np.ndarray]
STRENGTH = 0.01
"""Tetap untuk semua percobaan agar tidak ada yang disetel pada data nilai."""


def probabilities(x: np.ndarray, y: np.ndarray, fit: np.ndarray, score: np.ndarray) -> np.ndarray:
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    scaler = StandardScaler().fit(x[fit])
    model = LogisticRegression(C=STRENGTH, class_weight="balanced", max_iter=2000)
    model.fit(scaler.transform(x[fit]), y[fit])
    return model.predict_proba(scaler.transform(x[score]))[:, 1]


def inner_probabilities(x, y, fit: np.ndarray, groups: np.ndarray, splits: int = 3) -> tuple[np.ndarray, np.ndarray]:
    """Prediksi silang di dalam data latih, per kelompok sesi bila bisa.

    Dipakai memilih ambang tanpa menyentuh data nilai.
    """
    from sklearn.model_selection import GroupKFold, StratifiedKFold

    count = len(np.unique(groups[fit]))
    if count >= splits:
        parts = list(GroupKFold(splits).split(fit, y[fit], groups[fit]))
    else:
        parts = []
    if not parts or any(len(np.unique(y[fit[a]])) < 2 for a, _ in parts):
        parts = list(StratifiedKFold(splits, shuffle=True, random_state=0).split(fit, y[fit]))
    held = [fit[b] for _, b in parts]
    values = [probabilities(x, y, fit[a], fit[b]) for a, b in parts]
    return np.concatenate(held), np.concatenate(values)


def best_threshold(truth: np.ndarray, probability: np.ndarray) -> float:
    """Ambang dengan akurasi seimbang tertinggi pada data yang diberikan."""
    from sklearn.metrics import roc_curve

    false_rate, true_rate, thresholds = roc_curve(truth, probability)
    index = int(np.argmax(true_rate - false_rate))
    return float(min(thresholds[index], 1.0))


def scores(truth: np.ndarray, predicted: np.ndarray, probability: np.ndarray) -> dict:
    """`predicted` dari ambang yang dipakai; `oracle` batas atas bila ambang dipilih pada data nilai."""
    from sklearn.metrics import balanced_accuracy_score, f1_score, roc_auc_score

    oracle = probability >= best_threshold(truth, probability)
    return {
        "n": int(len(truth)),
        "auc": float(roc_auc_score(truth, probability)),
        "balanced_accuracy": float(balanced_accuracy_score(truth, probability >= 0.5)),
        "balanced_accuracy_tuned": float(balanced_accuracy_score(truth, predicted)),
        "balanced_accuracy_oracle": float(balanced_accuracy_score(truth, oracle)),
        "accuracy": float((truth == (probability >= 0.5)).mean()),
        "macro_f1": float(f1_score(truth, probability >= 0.5, average="macro", zero_division=0)),
        "recall_not_fresh": float((probability[truth == 1] >= 0.5).mean()),
        "recall_fresh": float((probability[truth == 0] < 0.5).mean()),
    }


def evaluate(features: dict[str, np.ndarray], y: np.ndarray, groups: np.ndarray, folds: list[Fold]) -> dict:
    """Skor tiap kumpulan fitur dan gabungannya (rata-rata peluang) atas semua lipatan.

    Mengembalikan {nama: {"scores", "index", "probability"}}.
    """
    collected = {name: [] for name in features}
    if len(features) > 1:
        collected["gabungan"] = []
    for fit, score in folds:
        test, inner = {}, {}
        for name, x in features.items():
            test[name] = probabilities(x, y, fit, score)
            held, inner[name] = inner_probabilities(x, y, fit, groups)
        if len(features) > 1:
            test["gabungan"] = np.mean([test[n] for n in features], axis=0)
            inner["gabungan"] = np.mean([inner[n] for n in features], axis=0)
        for name in collected:
            threshold = best_threshold(y[held], inner[name])
            collected[name].append((score, test[name], test[name] >= threshold))
    result = {}
    for name, parts in collected.items():
        index = np.concatenate([p[0] for p in parts])
        probability = np.concatenate([p[1] for p in parts])
        predicted = np.concatenate([p[2] for p in parts])
        result[name] = {"scores": scores(y[index], predicted, probability), "index": index,
                        "probability": probability}
    return result


def bag_scores(truth, probability, groups, size: int, draws: int = 50, seed: int = 0) -> dict:
    """Rata-ratakan peluang `size` foto dari kelompok yang sama (satu lot ikan, satu hari)."""
    from sklearn.metrics import balanced_accuracy_score, f1_score

    rng = np.random.default_rng(seed)
    labels, means = [], []
    for value in np.unique(groups):
        rows = np.flatnonzero(groups == value)
        for _ in range(draws):
            picked = rng.choice(rows, size=min(size, len(rows)), replace=False)
            # Kelompok satu label; bila bercampur, pakai label mayoritas foto terpilih.
            labels.append(int(truth[picked].mean() >= 0.5))
            means.append(probability[picked].mean())
    labels, means = np.array(labels), np.array(means)
    predicted = means >= 0.5
    return {"photos": size, "balanced_accuracy": float(balanced_accuracy_score(labels, predicted)),
            "accuracy": float((labels == predicted).mean()),
            "macro_f1": float(f1_score(labels, predicted, average="macro", zero_division=0))}


def reference_features(
    x: np.ndarray, lot: np.ndarray, order: np.ndarray, size: int = 5, seed: int = 0
) -> tuple[np.ndarray, np.ndarray]:
    """Fitur relatif terhadap foto "sebelum" pada lot yang sama.

    Acuan tiap lot adalah rata-rata `size` foto dari waktu paling awal (`order`
    terkecil). Mengembalikan (selisih fitur, topeng foto yang boleh dinilai):
    foto pada waktu acuan dikeluarkan agar tidak ada yang dibandingkan dengan
    foto sehari dengannya.
    """
    rng = np.random.default_rng(seed)
    delta = np.zeros_like(x, dtype=np.float32)
    usable = np.zeros(len(x), bool)
    for value in np.unique(lot):
        rows = np.flatnonzero(lot == value)
        first = rows[order[rows] == order[rows].min()]
        reference = x[rng.choice(first, size=min(size, len(first)), replace=False)].mean(0)
        delta[rows] = x[rows] - reference
        usable[rows] = order[rows] > order[rows].min()
    return delta, usable
