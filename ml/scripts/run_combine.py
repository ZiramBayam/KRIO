#!/usr/bin/env python3
"""Studi kombinasi metode untuk segar vs tidak segar. Dijalankan di Kaggle (CPU).

Memakai fitur dari run `binary-study` dan `extract-more`:
  1. tiap fitur x tiap pengklasifikasi;
  2. gabungan (rata-rata teratas, pilih maju, stacking) yang dipilih hanya dari
     data latih;
  3. rata-rata beberapa foto atas gabungan terpilih;
  4. fusi foto mata dan badan pada Dataset D;
  5. adaptasi ke kondisi baru: penyamaan per sesi, memakai foto "sebelum",
     CORAL, dan beberapa foto kalibrasi dari hari lain.

Bagian dijalankan terpisah (`--part C|D-mata|D-utuh|lintas`) agar bisa paralel.
Dataset C periode 1 tidak dipakai. Keluaran: combine_<bagian>.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ml.cv import combine, splits, study, study_data
from ml.cv.protocols import CROSS_SESSION, protocols
from ml.scripts.run_explore_features import extract
from ml.scripts.run_extract_more import EYE_VARIANTS

PARTS = ("C", "D-mata", "D-utuh", "lintas")
MAIN = ("convnext", "dinov2", "siglip2")
CONCAT = ("convnext", "dinov2", "clip", "siglip2")
CALIBRATION = (5, 20)


def load_features(inputs: Path, group: str, count: int) -> dict[str, np.ndarray]:
    result = {}
    for root in ("features", "features_more"):
        for file in sorted(inputs.rglob(f"{root}/{group}/*.npy")):
            x = np.load(file)
            if len(x) != count:
                raise ValueError(f"{file}: {len(x)} baris, diharapkan {count}")
            result.setdefault(file.stem, np.nan_to_num(x.astype(np.float32)))
    if not result:
        raise FileNotFoundError(f"fitur {group} tidak ditemukan")
    return result


def add_close_eye(features: dict, paths: list[str], folder: Path) -> dict:
    """Hitung fitur area mata radius 0,36 bila belum disertakan (cukup cepat di CPU)."""
    for key, (name, view) in EYE_VARIANTS.items():
        if not key.endswith("mata36") or key in features:
            continue
        folder.mkdir(parents=True, exist_ok=True)
        features[key] = np.nan_to_num(extract(name, paths, view).astype(np.float32))
        np.save(folder / f"{key}.npy", features[key])
        print("fitur dihitung", folder.name, key, features[key].shape, flush=True)
    return features


class Recorder:
    def __init__(self, path: Path, previous: list) -> None:
        self.path, self.rows = path, previous

    def done(self, **key) -> bool:
        return any(all(row.get(k) == v for k, v in key.items()) for row in self.rows)

    def extend(self, rows: list) -> None:
        self.rows.extend(rows)
        self.path.write_text(json.dumps(self.rows) + "\n")
        for row in rows:
            if row["kind"] != "tunggal":
                print("HASIL", json.dumps(row), flush=True)


def metrics_of(truth: np.ndarray, probability: np.ndarray, predicted: np.ndarray) -> dict:
    from sklearn.metrics import f1_score

    return {**study.scores(truth, predicted, probability),
            "accuracy_tuned": float((truth == predicted).mean()),
            "macro_f1_tuned": float(f1_score(truth, predicted, average="macro", zero_division=0))}


def run_nested(part, protocol, features, frame, y, folds, record: Recorder, with_day: bool) -> None:
    if record.done(part=part, protocol=protocol, stage="kombinasi"):
        return
    day = frame["day"].to_numpy() if with_day else None
    classifiers = combine.CHEAP + (("regresi-hari",) if with_day else ())
    result = combine.nested(features, y, frame["session"].to_numpy(), folds, classifiers, day)
    rows = []
    lot_day = frame["lot_day"].to_numpy()
    for name, entry in result.items():
        index = entry["index"]
        kind = "tunggal" if "|" in name else "gabungan"
        rows.append({"part": part, "protocol": protocol, "stage": "kombinasi", "kind": kind, "method": name,
                     **metrics_of(y[index], entry["probability"], entry["predicted"])})
        if kind == "gabungan" and protocol != "acak":
            rows += [{"part": part, "protocol": protocol, "stage": "kombinasi", "kind": "beberapa foto",
                      "method": name, **study.bag_scores(y[index], entry["probability"], lot_day[index], size)}
                     for size in (3, 5, 10)]
    extra = {k: features[k] for k in MAIN if k in features}
    if extra:
        for name, entry in combine.direct(extra, y, folds, combine.EXTRA, day).items():
            index = entry["index"]
            rows.append({"part": part, "protocol": protocol, "stage": "kombinasi", "kind": "tunggal",
                         "method": name, **metrics_of(y[index], entry["probability"], entry["predicted"])})
    record.extend(rows)


def adapt(part, protocol, features, frame, y, folds, record: Recorder) -> None:
    """Tiap cara adaptasi dibandingkan dengan dasar pada foto uji yang sama."""
    if record.done(part=part, protocol=protocol, stage="adaptasi"):
        return
    day = frame["order"].to_numpy()
    # Sesi untuk penyamaan: satu spesies-periode pada C, satu spesies pada D.
    lot = frame["lot"].to_numpy()
    first = frame.groupby("lot")["order"].transform("min").to_numpy() == day
    candidates = {k: features[k] for k in ("convnext", "dinov2", "convnext-mata36") if k in features}
    candidates["gabung fitur"] = np.hstack([features[k] for k in CONCAT if k in features])
    rows = []
    for key, x in candidates.items():
        per_session = combine.standardize_by(x, lot, np.ones(len(x), bool))
        with_before = combine.standardize_by(x, lot, first)
        outputs: dict[str, list] = {}

        def keep(mode, truth, base, adapted):
            outputs.setdefault(mode, []).append((truth, base, adapted))

        for fit, score in folds:
            base = study.probabilities(x, y, fit, score)
            keep("samakan per sesi (transduktif)", y[score], base,
                 study.probabilities(per_session, y, fit, score))
            later = score[~first[score]]
            if len(np.unique(y[later])) == 2:
                keep("samakan dengan foto sebelum", y[later], study.probabilities(x, y, fit, later),
                     study.probabilities(with_before, y, fit, later))
            source, target = combine.coral(x[fit], x[score])
            stacked = np.vstack([source, target])
            labels = np.concatenate([y[fit], y[score]])
            keep("CORAL (tanpa label)", y[score], base,
                 study.probabilities(stacked, labels, np.arange(len(fit)), np.arange(len(fit), len(stacked))))
            plans = {f"kalibrasi {k} foto per kelas": combine.calibration_split(score, y, day, k)
                     for k in CALIBRATION}
            fresh = score[(day[score] == day[score].min()) & (y[score] == 0)]
            rest = score[day[score] > day[score].min()]
            if len(fresh) and len(rest):
                picked = np.random.default_rng(0).choice(fresh, size=min(10, len(fresh)), replace=False)
                plans["kalibrasi 10 foto segar awal"] = (picked, rest)
            for mode, (chosen, test) in plans.items():
                if not len(chosen) or len(np.unique(y[test])) < 2:
                    continue
                # Foto kalibrasi diulang agar bobotnya sekitar sepersepuluh data latih.
                weight = max(1, len(fit) // (10 * len(chosen)))
                augmented = np.concatenate([fit, np.repeat(chosen, weight)])
                keep(mode, y[test], study.probabilities(x, y, fit, test),
                     study.probabilities(x, y, augmented, test))
        for mode, parts in outputs.items():
            truth, base, adapted = (np.concatenate([p[i] for p in parts]) for i in range(3))
            for label, probability in (("dasar", base), ("dengan adaptasi", adapted)):
                rows.append({"part": part, "protocol": protocol, "stage": "adaptasi", "kind": "adaptasi",
                             "method": f"{key} | {mode}", "variant": label,
                             **metrics_of(truth, probability, probability >= 0.5)})
    record.extend(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    parser.add_argument("--part", action="append", choices=PARTS)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    groups = study_data.load(args.inputs, args.workdir)
    fish, y_fish = groups["eye_C"]
    eye_d, y_eye = groups["eye_D_mata"]
    whole, y_whole = groups["whole"]
    mfed, y_mfed = groups["eye_MFED"]
    def read(group: str, close: bool = False) -> dict:
        frame = groups[group][0]
        features = load_features(args.inputs, group, len(frame))
        if close:
            add_close_eye(features, frame["path"].tolist(), args.output / "features_more" / group)
        return features


    for part in args.part or PARTS:
        result = args.output / f"combine_{part}.json"
        previous = sorted(args.inputs.rglob(result.name))
        record = Recorder(result, json.loads(previous[0].read_text()) if previous else [])
        if part == "C":
            features = read("eye_C", close=True)
            folds = protocols(fish)
            cross = [folds[s] for s in CROSS_SESSION]
            adapt(part, "lintas sesi", features, fish, y_fish, cross, record)
            run_nested(part, "lintas sesi", features, fish, y_fish, cross, record, False)
            run_nested(part, "acak", features, fish, y_fish, splits.random_folds(y_fish), record, False)
            others = [read("eye_MFED", close=True), read("eye_D_mata", close=True)]
            keys = sorted(set(features).intersection(*others))
            stacked = {k: np.concatenate([features[k], others[0][k], others[1][k]]) for k in keys}
            frame = pd.concat([fish, mfed, eye_d], ignore_index=True)
            labels = np.concatenate([y_fish, y_mfed, y_eye])
            extra = np.arange(len(fish), len(frame))
            augmented = [(np.concatenate([a, extra]), b) for a, b in cross]
            # MFED tidak mencatat waktu: seluruhnya diperlakukan sebagai satu lot.
            known = frame.assign(lot=frame["lot"].fillna("MFED"), order=frame["order"].fillna(0))
            adapt(part, "lintas sesi + MFED + D", stacked, known, labels, augmented, record)
            run_nested(part, "lintas sesi + MFED + D", stacked, frame, labels, augmented, record, False)
        elif part in ("D-mata", "D-utuh"):
            if part == "D-mata":
                frame, y, features = eye_d, y_eye, read("eye_D_mata", close=True)
            else:
                body = load_features(args.inputs, "whole_ikan", len(whole))
                full = load_features(args.inputs, "whole_utuh", len(whole))
                eye = read("eye_D_mata")
                # Fusi hanya untuk foto yang punya potongan mata dan badan.
                position = {p: i for i, p in enumerate(whole["source_path"])}
                matched = np.array([position.get(p, -1) for p in eye_d["source_path"]])
                present = matched >= 0
                frame, y = eye_d[present].reset_index(drop=True), y_eye[present]
                rows = matched[present]
                features = {k: v[rows] for k, v in body.items()}
                features.update({f"utuh:{k}": full[k][rows] for k in MAIN if k in full})
                features.update({f"mata+badan:{k}": np.hstack([eye[k][present], body[k][rows]])
                                 for k in CONCAT if k in eye and k in body})
            plans = {
                "tahan hari": splits.day_folds(frame),
                "tahan blok hari": splits.block_folds(frame),
                "tahan spesies": splits.group_folds(frame["species"].to_numpy()),
                "tahan spesies dan hari": splits.species_and_day_folds(frame),
                "acak": splits.random_folds(y),
            }
            base = {k: v for k, v in features.items() if ":" not in k}
            for protocol in ("tahan spesies", "tahan blok hari"):
                adapt(part, protocol, base, frame, y, plans[protocol], record)
            for protocol, folds in plans.items():
                run_nested(part, protocol, features, frame, y, folds, record, True)
        else:
            sets = {"C": (fish, y_fish, read("eye_C", close=True)),
                    "MFED": (mfed, y_mfed, read("eye_MFED", close=True)),
                    "D": (eye_d, y_eye, read("eye_D_mata", close=True))}
            keys = sorted(set.intersection(*(set(v[2]) for v in sets.values())))
            frame = pd.concat([v[0].assign(source=n) for n, v in sets.items()], ignore_index=True)
            frame["session"] = frame["source"] + frame["session"].astype(str)
            labels = np.concatenate([v[1] for v in sets.values()])
            features = {k: np.concatenate([v[2][k] for v in sets.values()]) for k in keys}
            origin = frame["source"].to_numpy()
            for target in sets:
                folds = [(np.flatnonzero(origin != target), np.flatnonzero(origin == target))]
                run_nested(part, f"sumber baru: {target}", features, frame, labels, folds, record, False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
