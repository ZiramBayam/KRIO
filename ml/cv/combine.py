"""Kombinasi fitur, pengklasifikasi, dan adaptasi untuk klasifikasi dua kelas (lanjutan #73).

Pemilihan kombinasi dilakukan **hanya dari data latih** (prediksi silang per
kelompok sesi), sehingga skor gabungan pada data nilai tidak ikut dipilih-pilih.
Label 1 berarti tidak segar.
"""
from __future__ import annotations

import numpy as np

from ml.cv.study import best_threshold

CHEAP = ("logistik", "logistik-kuat", "svm-rbf", "extratrees", "knn")
EXTRA = ("lightgbm", "mlp", "seleksi+extratrees")


def fit_predict(name: str, x_fit, y_fit, x_score, day_fit=None) -> np.ndarray:
    """Peluang tidak segar untuk `x_score`."""
    from sklearn.decomposition import PCA
    from sklearn.ensemble import ExtraTreesClassifier
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.neural_network import MLPClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC

    scaler = StandardScaler().fit(x_fit)
    a, b = scaler.transform(x_fit), scaler.transform(x_score)
    if name in ("logistik", "logistik-kuat"):
        strength = 0.01 if name == "logistik" else 0.001
        model = LogisticRegression(C=strength, class_weight="balanced", max_iter=2000).fit(a, y_fit)
    elif name == "svm-rbf":
        size = min(128, a.shape[1], len(a) - 1)
        reduce = PCA(size, random_state=0, svd_solver="randomized").fit(a)
        model = SVC(class_weight="balanced", cache_size=1000).fit(reduce.transform(a), y_fit)
        return 1.0 / (1.0 + np.exp(-2.0 * model.decision_function(reduce.transform(b))))
    elif name == "extratrees":
        model = ExtraTreesClassifier(
            n_estimators=100, min_samples_leaf=3, class_weight="balanced", n_jobs=-1, random_state=0).fit(a, y_fit)
    elif name == "knn":
        model = KNeighborsClassifier(min(25, len(a)), weights="distance", metric="cosine").fit(a, y_fit)
        return model.predict_proba(b)[:, list(model.classes_).index(1)]
    elif name == "mlp":
        size = min(128, a.shape[1], len(a) - 1)
        reduce = PCA(size, random_state=0, svd_solver="randomized").fit(a)
        model = MLPClassifier((64,), alpha=0.1, max_iter=150, random_state=0).fit(reduce.transform(a), y_fit)
        return model.predict_proba(reduce.transform(b))[:, 1]
    elif name == "lightgbm":
        import lightgbm as lgb

        model = lgb.LGBMClassifier(
            n_estimators=100, num_leaves=31, class_weight="balanced", random_state=0, n_jobs=4,
            verbosity=-1).fit(a, y_fit)
    elif name == "seleksi+extratrees":
        import lightgbm as lgb

        ranker = lgb.LGBMClassifier(n_estimators=50, random_state=0, n_jobs=4, verbosity=-1).fit(a, y_fit)
        chosen = np.argsort(ranker.feature_importances_)[::-1][: min(200, a.shape[1])]
        model = ExtraTreesClassifier(n_estimators=100, class_weight="balanced", n_jobs=-1, random_state=0)
        return model.fit(a[:, chosen], y_fit).predict_proba(b[:, chosen])[:, 1]
    elif name == "regresi-hari":
        # Tebak hari penyimpanan lebih dulu, lalu petakan ke peluang tidak segar.
        ridge = Ridge(alpha=100.0).fit(a, day_fit)
        link = LogisticRegression(class_weight="balanced").fit(ridge.predict(a)[:, None], y_fit)
        return link.predict_proba(ridge.predict(b)[:, None])[:, 1]
    else:
        raise ValueError(f"pengklasifikasi tidak dikenal: {name}")
    return model.predict_proba(b)[:, 1]


def inner_splits(y: np.ndarray, groups: np.ndarray, fit: np.ndarray, splits: int = 3) -> list:
    """Lipatan di dalam data latih, per kelompok bila tiap bagian latih memuat dua kelas."""
    from sklearn.model_selection import GroupKFold, StratifiedKFold

    parts = []
    if len(np.unique(groups[fit])) >= splits:
        parts = list(GroupKFold(splits).split(fit, y[fit], groups[fit]))
    if not parts or any(len(np.unique(y[fit[a]])) < 2 for a, _ in parts):
        parts = list(StratifiedKFold(splits, shuffle=True, random_state=0).split(fit, y[fit]))
    return [(fit[a], fit[b]) for a, b in parts]


def auc(truth: np.ndarray, probability: np.ndarray) -> float:
    from sklearn.metrics import roc_auc_score

    return float(roc_auc_score(truth, probability))


def greedy_weights(inner: np.ndarray, truth: np.ndarray, rounds: int = 10) -> np.ndarray:
    """Pilih maju dengan pengulangan (Caruana dkk., 2004) berdasarkan AUC data latih."""
    picks: list[int] = []
    for _ in range(rounds):
        current = inner[picks].sum(0) if picks else 0.0
        values = [auc(truth, (current + row) / (len(picks) + 1)) for row in inner]
        picks.append(int(np.argmax(values)))
    return np.bincount(picks, minlength=len(inner)) / len(picks)


def combinations_of(inner: np.ndarray, truth: np.ndarray, test: np.ndarray) -> dict[str, tuple]:
    """`inner` dan `test` berbentuk (kandidat, foto). Nama menjadi (peluang latih, peluang nilai).

    Urutan kandidat dinilai dengan AUC pada `inner`; data nilai tidak dilihat.
    """
    from sklearn.linear_model import LogisticRegression

    order = np.argsort([auc(truth, row) for row in inner])[::-1]
    result = {"terbaik tunggal": (inner[order[0]], test[order[0]])}
    for size in (3, 7):
        picked = order[:size]
        result[f"rata-rata {size} teratas"] = (inner[picked].mean(0), test[picked].mean(0))
    result["rata-rata semua"] = (inner.mean(0), test.mean(0))
    weights = greedy_weights(inner, truth)
    result["pilih maju"] = (weights @ inner, weights @ test)
    logit = lambda p: np.log(np.clip(p, 1e-4, 1 - 1e-4) / np.clip(1 - p, 1e-4, 1))  # noqa: E731
    stack = LogisticRegression(C=0.05, class_weight="balanced", max_iter=2000).fit(logit(inner).T, truth)
    result["tumpuk (stacking)"] = (
        stack.predict_proba(logit(inner).T)[:, 1], stack.predict_proba(logit(test).T)[:, 1])
    return result


def nested(features: dict, y: np.ndarray, groups: np.ndarray, folds: list, classifiers: tuple, day=None) -> dict:
    """Tiap kandidat dan tiap kombinasi dinilai atas seluruh lipatan.

    Mengembalikan {nama: {"index", "probability", "predicted"}}; `predicted`
    memakai ambang yang dipilih dari data latih.
    """
    collected: dict[str, list] = {}
    for fit, score in folds:
        parts = inner_splits(y, groups, fit)
        held = np.concatenate([b for _, b in parts])
        names, inner, test = [], [], []
        for key, x in features.items():
            for name in classifiers:
                days = (lambda rows: None) if day is None else (lambda rows: day[rows])
                test.append(fit_predict(name, x[fit], y[fit], x[score], days(fit)))
                inner.append(np.concatenate(
                    [fit_predict(name, x[a], y[a], x[b], days(a)) for a, b in parts]))
                names.append(f"{key} | {name}")
        inner, test = np.stack(inner), np.stack(test)
        entries = {n: (inner[i], test[i]) for i, n in enumerate(names)}
        entries.update(combinations_of(inner, y[held], test))
        for name, (train_probability, probability) in entries.items():
            threshold = best_threshold(y[held], train_probability)
            collected.setdefault(name, []).append((score, probability, probability >= threshold))
    return {
        name: {key: np.concatenate([p[i] for p in parts])
               for i, key in enumerate(("index", "probability", "predicted"))}
        for name, parts in collected.items()
    }


def direct(features: dict, y: np.ndarray, folds: list, classifiers: tuple, day=None) -> dict:
    """Seperti `nested` tanpa pemilihan: hanya prediksi data nilai, ambang 0,5."""
    result = {}
    for key, x in features.items():
        for name in classifiers:
            probability = np.concatenate(
                [fit_predict(name, x[a], y[a], x[b], None if day is None else day[a]) for a, b in folds])
            result[f"{key} | {name}"] = {
                "index": np.concatenate([b for _, b in folds]), "probability": probability,
                "predicted": probability >= 0.5}
    return result


def standardize_by(x: np.ndarray, group: np.ndarray, reference: np.ndarray) -> np.ndarray:
    """Samakan rata-rata dan sebaran tiap kelompok memakai baris `reference` kelompok itu.

    Bila `reference` seluruhnya benar hasilnya penyamaan per sesi (transduktif).
    """
    out = x.astype(np.float64).copy()
    for value in np.unique(group):
        rows = group == value
        base = x[rows & reference] if (rows & reference).any() else x[rows]
        spread = base.std(0) if len(base) > 1 else np.ones(x.shape[1])
        out[rows] = (x[rows] - base.mean(0)) / (spread + 1e-6)
    return out


def coral(source: np.ndarray, target: np.ndarray, size: int = 128) -> tuple[np.ndarray, np.ndarray]:
    """Samakan kovarians data latih dengan data nilai tanpa label (Sun dkk., 2016)."""
    from sklearn.decomposition import PCA

    size = min(size, source.shape[1], len(source) - 1)
    reduce = PCA(size, random_state=0).fit(np.vstack([source, target]))
    a, b = reduce.transform(source), reduce.transform(target)
    a, b = a - a.mean(0), b - b.mean(0)

    def power(matrix: np.ndarray, exponent: float) -> np.ndarray:
        values, vectors = np.linalg.eigh(np.cov(matrix, rowvar=False) + np.eye(matrix.shape[1]))
        return (vectors * np.clip(values, 1e-8, None) ** exponent) @ vectors.T

    return a @ power(a, -0.5) @ power(b, 0.5), b


def calibration_split(score: np.ndarray, y: np.ndarray, day: np.ndarray, per_class: int, seed: int = 0):
    """Bagi data nilai menjadi foto kalibrasi dan foto uji pada **hari yang berbeda**.

    Untuk tiap kelas, hari paling awal yang memuatnya menyumbang paling banyak
    `per_class` foto kalibrasi; seluruh foto pada hari kalibrasi dikeluarkan dari
    uji agar tidak ada foto sehari dengan contoh berlabelnya.
    """
    rng = np.random.default_rng(seed)
    chosen, days = [], set()
    for value in np.unique(y[score]):
        rows = score[y[score] == value]
        first = day[rows].min()
        if len(np.unique(day[rows])) < 2:
            continue
        pool = rows[day[rows] == first]
        chosen.extend(rng.choice(pool, size=min(per_class, len(pool)), replace=False))
        days.add(first)
    test = score[~np.isin(day[score], list(days))]
    return np.sort(np.array(chosen, dtype=int)), test
