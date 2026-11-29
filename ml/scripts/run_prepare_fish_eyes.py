#!/usr/bin/env python3
"""Unduh, periksa, dan siapkan Dataset C (issue #72). Dijalankan di Kaggle.

Keluaran di folder --output:
  - fish_eyes.zip              gambar diperkecil (sisi terpanjang maks. 288 px)
  - fish_eyes_manifest.csv     satu baris per gambar beserta label dan split
  - dataset_c_eda.md           laporan EDA
  - dataset_c_samples.jpg      lembar contoh per spesies dan kelas
"""
from __future__ import annotations

import argparse
import hashlib
import io
import zipfile
from pathlib import Path

import pandas as pd
from PIL import Image, ImageOps

from ml.cv import labels, report, sources

MAX_SIDE = 288


def prepare(file: sources.RemoteFile, data: bytes, images: Path) -> dict:
    row = labels.parse_c_path(file.path)
    row["sha256"] = file.sha256
    row["file"] = f"{file.sha256[:20]}.jpg"
    with Image.open(io.BytesIO(data)) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")
    row["width"], row["height"] = image.size
    row["dhash"] = f"{labels.dhash(image):016x}"
    image.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    image.save(images / row["file"], quality=95)
    return row


def duplicate_summary(frame: pd.DataFrame) -> list[list]:
    exact = frame[frame.duplicated("sha256", keep=False)]
    pairs = labels.near_duplicates([int(value, 16) for value in frame["dhash"]])
    splits, classes = frame["split"].to_numpy(), frame["label"].to_numpy()
    dates = frame["taken_on"].to_numpy()
    return [
        ["Berkas identik (SHA-256 sama)", len(exact)],
        ["Pasangan nyaris sama (dHash, jarak ≤ 4)", len(pairs)],
        ["... di antaranya lintas split", sum(splits[a] != splits[b] for a, b in pairs)],
        [
            "... lintas split dengan tanggal pemotretan sama",
            sum(splits[a] != splits[b] and dates[a] == dates[b] for a, b in pairs),
        ],
        ["... di antaranya lintas kelas", sum(classes[a] != classes[b] for a, b in pairs)],
    ]


def build_report(frame: pd.DataFrame, total_listed: int) -> str:
    order = list(labels.CLASSES)
    return "\n".join(
        [
            "# EDA Dataset C: kesegaran mata ikan (#72)",
            "",
            f"Sumber: doi:{sources.FISH_EYES.doi}, lisensi {sources.FISH_EYES.license}.",
            "",
            "Reproduksi: notebook `ml/notebooks/04_prepare_fish_eyes.ipynb`.",
            "",
            f"- Berkas pada Mendeley: **{total_listed}**; terbaca dan lolos checksum: **{len(frame)}**.",
            f"- Spesies: **{frame['species'].nunique()}**; kelas: **{frame['label'].nunique()}**.",
            f"- Ukuran asli (sisi terpanjang): median {frame[['width', 'height']].max(axis=1).median():.0f} px, "
            f"terkecil {frame[['width', 'height']].max(axis=1).min()} px, "
            f"terbesar {frame[['width', 'height']].max(axis=1).max()} px.",
            "",
            "## Jumlah per spesies dan kelas",
            "",
            *report.count_table(frame, "species", "label", order),
            "",
            "## Jumlah per periode pemotretan dan kelas",
            "",
            *report.count_table(frame, "period", "label", order),
            "",
            "## Split",
            "",
            "Uji: periode 1 (30 Sep-5 Okt 2019). Validasi: *Rastrelliger faughni* dan *Upeneus moluccensis* "
            "periode 2 (14-19 Okt). Latih: sisanya. Satu periode pemotretan tidak dibagi untuk spesies yang sama, "
            "sehingga validasi dan uji berasal dari sesi yang tidak dilihat saat melatih.",
            "",
            *report.count_table(frame, "split", "label", order),
            "",
            "## Spesies per split",
            "",
            *report.table(
                ["split", "spesies"],
                [[split, ", ".join(sorted(group["species"].unique()))] for split, group in frame.groupby("split")],
            ),
            "",
            "## Duplikat",
            "",
            *report.table(["Pemeriksaan", "Jumlah"], duplicate_summary(frame)),
            "",
            "## Limitasi",
            "",
            "- Label berasal dari hari penyimpanan (1-2, 3-4, 5-6). Halaman dataset tidak menyebut uji organoleptik, "
            "sehingga model tidak boleh diklaim setara SNI 2729.",
            "- Lokasi asal ikan tidak dicantumkan.",
            "- Setiap kelas dipotret pada tanggal berbeda, sehingga pencahayaan dapat berkorelasi dengan kelas.",
            "- Ikan yang sama tampaknya difoto berulang; identitas ikan tidak tersedia.",
            "- Validasi dan uji masing-masing hanya mencakup dua spesies.",
            "",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/fish_eyes"))
    args = parser.parse_args()
    images = args.workdir / "images"
    images.mkdir(parents=True, exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)

    listed = sources.list_files(sources.FISH_EYES)
    wanted = [file for file in listed if file.path.lower().endswith((".jpg", ".jpeg", ".png"))]
    rows = sources.process_all(wanted, lambda file, data: prepare(file, data, images))
    frame = pd.DataFrame(rows).sort_values("source_path").reset_index(drop=True)

    frame.to_csv(args.output / "fish_eyes_manifest.csv", index=False, lineterminator="\n")
    with zipfile.ZipFile(args.output / "fish_eyes.zip", "w", zipfile.ZIP_STORED) as archive:
        for name in sorted(frame["file"].unique()):
            archive.write(images / name, name)
    (args.output / "dataset_c_eda.md").write_text(build_report(frame, len(wanted)), encoding="utf-8")
    samples = frame.groupby(["species", "label"]).head(4)
    report.contact_sheet(
        [(f"{r.species.split()[-1][:9]} {r.label}", images / r.file) for r in samples.itertuples()],
        args.output / "dataset_c_samples.jpg",
        columns=12,
    )
    print(frame.groupby(["split", "label"]).size())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
