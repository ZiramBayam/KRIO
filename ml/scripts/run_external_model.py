#!/usr/bin/env python3
"""Inferensi dan transfer dari model mata ikan pihak lain. Dijalankan di Kaggle.

Model: github.com/pramudithwee18-ship-it/fish-freshness-classification
(MobileNetV2, 2 kelas, dilatih pada dataset Roboflow). Repositori tidak memuat
lisensi, sehingga bobot hanya diunduh untuk evaluasi dan tidak disimpan di sini.
Berkas dikunci pada satu commit dan SHA-256; isinya hanya lapisan Keras standar.

  1. Inferensi apa adanya pada Dataset C periode 2-3, potongan mata D, dan MFED.
  2. Fitur lapisan pooling model itu dilatih ulang (regresi logistik) pada
     skenario lintas sesi.

Keluaran: external_model.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from ml.cv import dataset
from ml.cv.external import binary_report
from ml.cv.protocols import CROSS_SESSION, cross_session_mean, protocols
from ml.scripts.run_multisource import predict_folds

COMMIT = "51479469ab4048df93159549afa35b606a7dd1b0"
URL = (
    "https://raw.githubusercontent.com/pramudithwee18-ship-it/fish-freshness-classification/"
    f"{COMMIT}/models/mobilenetv2_fish_freshness.h5"
)
SHA256 = "6334eb0d94cb67a136bc183880dab497769a646cdd4eb0c469e57b67a754645c"
THRESHOLDS = (0.5, 0.4478)
REPOSITORY = Path(__file__).resolve().parents[2]


def load_model(workdir: Path):
    import tensorflow as tf

    path = workdir / "external.h5"
    with urllib.request.urlopen(URL, timeout=300) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("checksum model pihak lain tidak cocok")
    path.write_bytes(data)
    return tf.keras.models.load_model(path, compile=False)


def batches(paths: list[str], size: int = 128):
    """Pra-proses seperti notebook pembuatnya: 224x224 nearest, skala 0-1."""
    for start in range(0, len(paths), size):
        rows = []
        for path in paths[start : start + size]:
            with Image.open(path) as image:
                rows.append(np.asarray(image.convert("RGB").resize((224, 224), Image.NEAREST), np.float32) / 255.0)
        yield np.stack(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/cv"))
    args = parser.parse_args()
    args.workdir.mkdir(parents=True, exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)

    import tensorflow as tf

    model = load_model(args.workdir)
    pooled = next(layer for layer in model.layers if isinstance(layer, tf.keras.layers.GlobalAveragePooling2D))
    both = tf.keras.Model(model.inputs, [model.outputs[0], pooled.output])

    fish = dataset.load_fish_eyes(args.inputs, args.workdir)
    fish = fish[fish["period"] != 1].reset_index(drop=True)
    rejected = set(pd.read_csv(REPOSITORY / "ml" / "data" / "processed" / "dafif_rejected.csv")["file"])
    sources = {"C": fish, "D": dataset.load_dafif(args.inputs, rejected)}
    if list(args.inputs.rglob("mfed_manifest.csv")):
        sources["MFED"] = dataset.load_mfed(args.inputs, args.workdir)

    report = {"model": URL, "inference": {}, "transfer": {}}
    features = {}
    for name, frame in sources.items():
        outputs = [both.predict_on_batch(batch) for batch in batches(frame["path"].tolist())]
        probability = np.concatenate([o[0][:, 0] for o in outputs])
        features[name] = np.concatenate([o[1] for o in outputs])
        report["inference"][name] = binary_report(probability, frame["target"].to_numpy(), THRESHOLDS)
        print(name, json.dumps(report["inference"][name]), flush=True)

    y_fish = fish["target"].to_numpy()
    folds = protocols(fish)
    extra = [name for name in sources if name != "C"]
    x_all = np.concatenate([features["C"], *[features[n] for n in extra]])
    y_all = np.concatenate([y_fish, *[sources[n]["target"].to_numpy() for n in extra]])
    appended = np.arange(len(fish), len(y_all))
    for label, more in (("C saja", np.array([], int)), ("C + sumber lain", appended)):
        scores = {}
        for scenario in CROSS_SESSION:
            fit, score = folds[scenario]
            scores[scenario] = predict_folds(x_all, y_all, [(np.concatenate([fit, more]), score)])["macro_f1"]
        report["transfer"][label] = {**scores, "rata-rata": cross_session_mean(scores)}
        print(label, report["transfer"][label], flush=True)
    (args.output / "external_model.json").write_text(json.dumps(report, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
