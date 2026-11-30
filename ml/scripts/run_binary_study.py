#!/usr/bin/env python3
"""Studi menyeluruh klasifikasi segar vs tidak segar. Dijalankan di Kaggle.

Data: Dataset C periode 2-3 (mata), Dataset D (potongan mata dan foto utuh,
label organoleptik SNI 2729:2013 per spesies-hari), dan MFED (mata).
Fitur beku beberapa backbone, histogram warna HSV, dan gabungannya.

Tingkat uji, dari termudah ke tersulit: acak per foto, sesi pagi/siang yang
tidak dilatih, hari yang tidak dilatih (selang-seling lalu berurutan), spesies
yang tidak dilatih, spesies dan hari, serta sumber foto yang tidak dilatih.
Ditambah: ambang dari data latih, rata-rata beberapa foto, perbandingan dengan
foto "sebelum", dan klasifikasi tanpa latihan memakai teks (SigLIP 2).

Dataset C periode 1 (set uji) tidak dipakai.
Keluaran: binary_study.json (dilanjutkan bila sudah ada pada input)
"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from ml.cv import baselines, dataset, organoleptic, splits, study
from ml.cv.labels import binary_targets
from ml.cv.protocols import CROSS_SESSION, protocols
from ml.cv.views import whole_view
from ml.scripts.run_explore_features import extract

BACKBONES = {
    "convnext": "convnext_base.fb_in22k_ft_in1k",
    "dinov2": "vit_base_patch14_dinov2.lvd142m",
    "clip": "vit_base_patch16_clip_224.openai",
    "siglip2": "vit_base_patch16_siglip_224.v2_webli",
    "dinov3": "vit_base_patch16_dinov3.lvd1689m",
}
ZERO_SHOT_MODEL = "google/siglip2-base-patch16-224"
PROMPTS = {
    "eye": (
        ("a close-up photo of a fresh fish eye, clear, bright and convex",
         "the eye of a very fresh fish with a black pupil and transparent cornea"),
        ("a close-up photo of a spoiled fish eye, cloudy and sunken",
         "the eye of a rotting fish with a grey pupil and opaque cornea"),
    ),
    "whole": (
        ("a photo of a fresh fish with shiny skin and clear eyes", "a very fresh whole fish"),
        ("a photo of a spoiled fish with dull skin and cloudy eyes", "a rotten whole fish"),
    ),
}
WHOLE_VIEWS = ("ikan", "utuh", "latar")
PHOTO_COUNTS = (1, 3, 5, 10)
REPOSITORY = Path(__file__).resolve().parents[2]


class Recorder:
    def __init__(self, path: Path, previous: list) -> None:
        self.path, self.rows = path, previous

    def done(self, **key) -> bool:
        return any(all(row.get(k) == v for k, v in key.items()) for row in self.rows)

    def add(self, **row) -> None:
        self.rows.append(row)
        self.path.write_text(json.dumps(self.rows, indent=1) + "\n")
        print("HASIL", json.dumps(row), flush=True)


def load_features(paths: list[str], cache: Path) -> dict[str, np.ndarray]:
    """Fitur disimpan per backbone agar run yang terputus tidak mengekstrak ulang."""
    cache.mkdir(parents=True, exist_ok=True)
    result = {}
    for short, name in (("hsv", None), *BACKBONES.items()):
        file = cache / f"{short}.npy"
        if not file.exists():
            try:
                x = baselines.features_for(paths) if name is None else extract(name, paths, "penuh")
            except Exception as error:  # noqa: BLE001 - satu backbone gagal tidak menghentikan yang lain
                print(f"GAGAL {short}: {error}", flush=True)
                continue
            np.save(file, x.astype(np.float32))
        result[short] = np.load(file)
    return result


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


def day_protocols(frame: pd.DataFrame, y: np.ndarray) -> dict:
    return {
        "acak": splits.random_folds(y),
        "tahan sesi": splits.group_folds(frame["capture"].to_numpy()),
        "tahan hari": splits.day_folds(frame),
        "tahan blok hari": splits.block_folds(frame),
        "tahan spesies": splits.group_folds(frame["species"].to_numpy()),
        "tahan spesies dan hari": splits.species_and_day_folds(frame),
    }


def run_protocols(name, view, features, frame, y, record: Recorder, plans: dict) -> None:
    """`frame` memuat kolom `session` (kelompok untuk ambang) dan `lot_day` (satu lot satu hari)."""
    session, lot_day = frame["session"].to_numpy(), frame["lot_day"].to_numpy()
    for protocol, folds in plans.items():
        if record.done(dataset=name, view=view, protocol=protocol, kind="foto tunggal"):
            continue
        result = study.evaluate(features, y, session, folds)
        for method, entry in result.items():
            if method == "gabungan" and protocol != "acak":
                index = entry["index"]
                for size in PHOTO_COUNTS:
                    record.add(dataset=name, view=view, protocol=protocol, method=method, kind="beberapa foto",
                               **study.bag_scores(y[index], entry["probability"], lot_day[index], size))
        for method, entry in result.items():
            record.add(dataset=name, view=view, protocol=protocol, method=method, kind="foto tunggal",
                       **entry["scores"])


def run_reference(name, view, features, frame, y, record: Recorder, plans: dict) -> None:
    """Bandingkan fitur relatif terhadap foto "sebelum" dengan fitur biasa pada foto yang sama."""
    lot, order = frame["lot"].to_numpy(), frame["order"].to_numpy()
    session = frame["session"].to_numpy()
    relative, usable = {}, None
    for method, x in features.items():
        relative[method], usable = study.reference_features(x, lot, order)
    for protocol, folds in plans.items():
        if protocol == "acak" or record.done(dataset=name, view=view, protocol=protocol, kind="acuan"):
            continue
        kept = [(fit[usable[fit]], score[usable[score]]) for fit, score in folds]
        kept = [(a, b) for a, b in kept if len(b) and len(np.unique(y[a])) == 2]
        if not kept or len(np.unique(y[np.concatenate([b for _, b in kept])])) < 2:
            continue
        for label, source in (("tanpa acuan", features), ("dengan acuan", relative),
                              ("gabung acuan", {m: np.hstack([features[m], relative[m]]) for m in features})):
            entry = study.evaluate(source, y, session, kept)["gabungan"]
            record.add(dataset=name, view=view, protocol=protocol, method=label, kind="acuan", **entry["scores"])


def zero_shot(sets: dict, record: Recorder) -> None:
    import torch
    from transformers import AutoModel, AutoProcessor

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = AutoModel.from_pretrained(ZERO_SHOT_MODEL).eval().to(device)
    processor = AutoProcessor.from_pretrained(ZERO_SHOT_MODEL)
    for name, (paths, y, kind) in sets.items():
        if record.done(dataset=name, kind="tanpa latihan"):
            continue
        fresh, spoiled = PROMPTS[kind]
        values = []
        for start in range(0, len(paths), 64):
            images = [Image.open(p).convert("RGB") for p in paths[start : start + 64]]
            inputs = processor(text=[*fresh, *spoiled], images=images, padding="max_length", max_length=64,
                               return_tensors="pt").to(device)
            with torch.inference_mode():
                logits = model(**inputs).logits_per_image.float()
            pair = torch.stack([logits[:, : len(fresh)].mean(1), logits[:, len(fresh) :].mean(1)], dim=1)
            values.append(pair.softmax(1)[:, 1].cpu().numpy())
        probability = np.concatenate(values)
        record.add(dataset=name, view="penuh", protocol="tanpa data latih", method=ZERO_SHOT_MODEL,
                   kind="tanpa latihan", **study.scores(y, probability >= 0.5, probability))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    previous = sorted(args.inputs.rglob("binary_study.json"))
    record = Recorder(args.output / "binary_study.json", json.loads(previous[0].read_text()) if previous else [])

    processed = REPOSITORY / "ml" / "data" / "processed"
    daily = organoleptic.daily_scores(pd.read_csv(processed / "dafif_organoleptic.csv"))
    rejected = set(pd.read_csv(processed / "dafif_rejected.csv")["file"])

    def dafif_columns(frame: pd.DataFrame) -> pd.DataFrame:
        day_text = frame["day"].astype(str)
        # `capture` menyimpan nomor sesi pemotretan dalam sehari dari manifes.
        return frame.assign(capture=frame["session"], session="D" + day_text, lot_day=frame["species"] + " " + day_text,
                            lot=frame["species"], order=frame["day"])

    fish = dataset.load_fish_eyes(args.inputs, args.workdir)
    fish = fish[fish["period"] != 1].reset_index(drop=True)
    taken = pd.to_datetime(fish["taken_on"])
    fish = fish.assign(
        session=fish["taken_on"], lot_day=fish["species"] + " " + fish["taken_on"],
        lot=fish["species"] + " p" + fish["period"].astype(str), order=taken.map(pd.Timestamp.toordinal),
    )
    mfed = dataset.load_mfed(args.inputs, args.workdir)
    # MFED tidak mencantumkan sesi per berkas; kelompok acak hanya untuk pembagian ambang.
    mfed = mfed.assign(session=(np.arange(len(mfed)) % 5).astype(str), lot_day=mfed["label"])
    d_eye = dafif_columns(dataset.load_dafif(args.inputs, rejected))
    d_whole = dafif_columns(dataset.load_dafif_whole(args.inputs, args.workdir))

    eyes = {"C": (fish, binary_targets(fish["target"])), "MFED": (mfed, binary_targets(mfed["target"])),
            "D mata": (d_eye, organoleptic.not_fresh(d_eye, daily).to_numpy())}
    y_whole = organoleptic.not_fresh(d_whole, daily).to_numpy()
    print({k: (len(f), int(y.sum())) for k, (f, y) in eyes.items()}, "D utuh", len(d_whole), int(y_whole.sum()),
          flush=True)

    zero_sets = {name: (frame["path"].tolist(), y, "eye") for name, (frame, y) in eyes.items()}

    # Foto utuh Dataset D.
    for view in WHOLE_VIEWS:
        paths = rendered(d_whole, args.workdir / f"whole_{view}",
                         lambda image, r: whole_view(image, (r.left, r.top, r.right, r.bottom), view))
        features = load_features(paths, args.output / "features" / f"whole_{view}")
        plans = day_protocols(d_whole, y_whole)
        run_protocols("D utuh", view, features, d_whole, y_whole, record, plans)
        if view == "ikan":
            zero_sets["D utuh"] = (paths, y_whole, "whole")
            run_reference("D utuh", view, features, d_whole, y_whole, record, plans)

    # Foto mata: dalam sumber dan lintas sumber.
    eye_features = {
        name: load_features(frame["path"].tolist(), args.output / "features" / f"eye_{name.replace(' ', '_')}")
        for name, (frame, _) in eyes.items()
    }
    c_frame, c_y = eyes["C"]
    c_folds = protocols(c_frame)
    c_plans = {"acak": splits.random_folds(c_y), **{f"lintas sesi: {s}": [c_folds[s]] for s in CROSS_SESSION},
               "lintas sesi (gabungan)": [c_folds[s] for s in CROSS_SESSION]}
    run_protocols("C", "mata", eye_features["C"], c_frame, c_y, record, c_plans)
    run_reference("C", "mata", eye_features["C"], c_frame, c_y, record,
                  {"lintas sesi (gabungan)": c_plans["lintas sesi (gabungan)"]})
    d_frame, d_y = eyes["D mata"]
    d_plans = day_protocols(d_frame, d_y)
    run_protocols("D mata", "mata", eye_features["D mata"], d_frame, d_y, record, d_plans)
    run_reference("D mata", "mata", eye_features["D mata"], d_frame, d_y, record, d_plans)
    by_eye = organoleptic.not_fresh(d_frame, daily, "eye").to_numpy()
    run_protocols("D mata (skor mata)", "mata", eye_features["D mata"], d_frame, by_eye, record,
                  day_protocols(d_frame, by_eye))
    m_frame, m_y = eyes["MFED"]
    run_protocols("MFED", "mata", eye_features["MFED"], m_frame, m_y, record, {"acak": splits.random_folds(m_y)})

    shared = sorted(set.intersection(*(set(f) for f in eye_features.values())))
    merged = pd.concat([frame.assign(source=n) for n, (frame, _) in eyes.items()], ignore_index=True)
    y = np.concatenate([eyes[n][1] for n in eyes])
    features = {m: np.concatenate([eye_features[n][m] for n in eyes]) for m in shared}
    where = {n: np.flatnonzero(merged["source"].to_numpy() == n) for n in eyes}
    cross = {}
    for size in (1, 2):
        for train in itertools.combinations(eyes, size):
            for target in sorted(set(eyes) - set(train)):
                cross[f"{' + '.join(train)} ke {target}"] = [
                    (np.concatenate([where[n] for n in train]), where[target])]
    extra = np.concatenate([where["MFED"], where["D mata"]])
    cross["C lintas sesi + MFED + D"] = [
        (np.concatenate([where["C"][c_folds[s][0]], extra]), where["C"][c_folds[s][1]]) for s in CROSS_SESSION]
    merged["session"] = merged["source"] + merged["session"].astype(str)
    run_protocols("lintas sumber", "mata", features, merged, y, record, cross)

    try:
        zero_shot(zero_sets, record)
    except Exception as error:  # noqa: BLE001 - bagian ini opsional
        print(f"GAGAL tanpa latihan: {error}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
