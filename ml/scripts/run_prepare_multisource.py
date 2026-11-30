#!/usr/bin/env python3
"""Siapkan sumber data tambahan untuk eksperimen lintas sumber. Dijalankan di Kaggle.

- MFED (doi:10.17632/67nmx3mhwh.2): mata dipotong dengan bingkai seperti Dataset C.
- Dataset D foto utuh: diperkecil, beserta kotak badan ikan untuk memisahkan
  ikan dari latar.

Keluaran: mfed.zip, mfed_manifest.csv, dafif_whole.zip, dafif_whole_manifest.csv,
dan lembar contoh untuk diperiksa.
"""
from __future__ import annotations

import argparse
import io
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageOps

from ml.cv import eyes, labels, report, sources

MFED_CLASSES = {"Highly Fresh": "sangat_segar", "Fresh": "segar", "Not Fresh": "tidak_segar"}
FISH_QUERIES = ("a fish", "a whole fish")
DETECT_SIDE = 1536
WHOLE_SIDE = 448
CROP_SIDE = 288


def pack(folder: Path, destination: Path) -> None:
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_STORED) as archive:
        for path in sorted(folder.glob("*.jpg")):
            archive.write(path, path.name)


def prepare_mfed(detector, work: Path, output: Path, limit: int | None) -> None:
    (file,) = sources.list_files(sources.MFED)
    archive_path = sources.download_to(file, work / "mfed_source.zip")
    crops = work / "mfed"
    crops.mkdir(exist_ok=True)
    rows = []
    with zipfile.ZipFile(archive_path) as archive:
        names = sorted(n for n in archive.namelist() if n.lower().endswith((".png", ".jpg")))
        if limit:
            names = names[:: max(len(names) // limit, 1)]
        for index, name in enumerate(names):
            folder, stem = name.split("/")[-2], Path(name).stem
            label = MFED_CLASSES[folder]
            target = f"{label}_{stem}.jpg"
            with Image.open(io.BytesIO(archive.read(name))) as opened:
                image = ImageOps.exif_transpose(opened).convert("RGB")
            found = eyes.select_eye(detector.detect(image), *image.size)
            if found is not None:
                crop = image.crop(eyes.crop_box(found.box, *image.size))
                crop.thumbnail((CROP_SIDE, CROP_SIDE), Image.LANCZOS)
                crop.save(crops / target, quality=95)
            rows.append({"source_path": name, "file": target, "label": label, "number": int(stem),
                         "eye_found": found is not None,
                         "score": None if found is None else round(found.score, 4),
                         "dhash": f"{labels.dhash(image):016x}"})
            if index % 500 == 0:
                print(f"mfed {index}/{len(names)}", flush=True)
    archive_path.unlink()
    frame = pd.DataFrame(rows)
    frame.to_csv(output / "mfed_manifest.csv", index=False, lineterminator="\n")
    pack(crops, output / "mfed.zip")
    sample = frame[frame["eye_found"]].groupby("label").sample(min(40, len(frame) // 3), random_state=0)
    report.contact_sheet([(r.label[:6], crops / r.file) for r in sample.itertuples()], output / "mfed_samples.jpg")
    print(f"mfed: {len(frame)} foto, {int(frame['eye_found'].sum())} mata terdeteksi", flush=True)


def prepare_whole(detector, work: Path, output: Path, limit: int | None) -> None:
    files = [f for f in sources.list_files(sources.DAFIF) if f.path.lower().endswith((".jpg", ".jpeg"))]
    if limit:
        files = files[:: max(len(files) // limit, 1)]
    folder = work / "whole"
    folder.mkdir(exist_ok=True)

    def load(file):
        with Image.open(io.BytesIO(sources.download(file))) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
        image.thumbnail((DETECT_SIDE, DETECT_SIDE), Image.LANCZOS)
        return file, image

    rows = []
    with ThreadPoolExecutor(6) as pool:
        for start in range(0, len(files), 48):
            for file, image in pool.map(load, files[start : start + 48]):
                row = labels.parse_d_path(file.path)
                row["sha256"], row["file"] = file.sha256, f"{file.sha256[:20]}.jpg"
                found = eyes.select_fish(detector.detect(image, FISH_QUERIES), *image.size)
                row["fish_found"] = found is not None
                if found is not None:
                    width, height = image.size
                    left, top, right, bottom = found.box
                    row.update(left=left / width, top=top / height, right=min(right / width, 1.0),
                               bottom=min(bottom / height, 1.0), score=round(found.score, 4))
                small = image.copy()
                small.thumbnail((WHOLE_SIDE, WHOLE_SIDE), Image.LANCZOS)
                small.save(folder / row["file"], quality=92)
                rows.append(row)
            print(f"dafif utuh {len(rows)}/{len(files)}", flush=True)
    frame = pd.DataFrame(rows).sort_values("source_path")
    frame.to_csv(output / "dafif_whole_manifest.csv", index=False, lineterminator="\n")
    pack(folder, output / "dafif_whole.zip")
    previews = work / "previews"
    previews.mkdir(exist_ok=True)
    picked = frame[frame["fish_found"]].iloc[:: max(len(frame) // 48, 1)]
    for r in picked.itertuples():
        with Image.open(folder / r.file) as image:
            canvas = image.convert("RGB")
        width, height = canvas.size
        ImageDraw.Draw(canvas).rectangle(
            [r.left * width, r.top * height, r.right * width, r.bottom * height], outline="yellow", width=3
        )
        canvas.save(previews / r.file)
    report.contact_sheet(
        [(f"{r.species[:4]} d{r.day}", previews / r.file) for r in picked.itertuples()],
        output / "dafif_whole_samples.jpg", columns=8, cell=256,
    )
    print(f"dafif utuh: {len(frame)} foto, {int(frame['fish_found'].sum())} ikan terdeteksi", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=Path("/kaggle/temp/multisource"))
    parser.add_argument("--limit", type=int, help="uji coba dengan N foto per sumber")
    args = parser.parse_args()
    args.workdir.mkdir(parents=True, exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)
    detector = eyes.EyeDetector()
    print("perangkat:", detector.device, flush=True)
    prepare_mfed(detector, args.workdir, args.output, args.limit)
    prepare_whole(detector, args.workdir, args.output, args.limit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
