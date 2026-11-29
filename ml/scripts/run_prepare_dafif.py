#!/usr/bin/env python3
"""Unduh Dataset D dan potong area mata (issue #72). Dijalankan di Kaggle.

Foto asli (sekitar 8 GB) diunduh satu per satu, dipotong, lalu dibuang.
Kemajuan disimpan berkala, sehingga run berikutnya dapat melanjutkan dengan
--resume <folder keluaran run sebelumnya>.

Keluaran di folder --output:
  - crops/*.jpg                potongan mata (maks. 288 px)
  - dafif_manifest.csv         satu baris per foto, termasuk yang gagal
  - previews/*.jpg             foto asli kecil dengan kotak deteksi (sampel)
  - sheets/*.jpg               seluruh potongan untuk diperiksa
  - dataset_d_eda.md           laporan
"""
from __future__ import annotations

import argparse
import io
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageOps

from ml.cv import eyes, labels, report, sources

CROP_SIDE = 288
SAVE_EVERY = 40
PREVIEW_EVERY = 40


def load(file: sources.RemoteFile) -> tuple[sources.RemoteFile, Image.Image]:
    with Image.open(io.BytesIO(sources.download(file))) as opened:
        return file, ImageOps.exif_transpose(opened).convert("RGB")


def process(file, image, detector, output: Path, preview: bool) -> dict:
    row = labels.parse_d_path(file.path)
    row["sha256"] = file.sha256
    row["file"] = f"{file.sha256[:20]}.jpg"
    row["width"], row["height"] = image.size
    found = eyes.select_eye(detector.detect(image), *image.size)
    row["eye_found"] = found is not None
    row["score"] = None if found is None else round(found.score, 4)
    if found is not None:
        box = eyes.crop_box(found.box, *image.size)
        crop = image.crop(box)
        row["crop_side_px"] = crop.size[0]
        crop.thumbnail((CROP_SIDE, CROP_SIDE), Image.LANCZOS)
        crop.save(output / "crops" / row["file"], quality=95)
        row["box"] = " ".join(str(v) for v in box)
    if preview:
        small = image.copy()
        if found is not None:
            ImageDraw.Draw(small).rectangle(eyes.crop_box(found.box, *image.size), outline="yellow", width=image.size[0] // 150)
        small.thumbnail((512, 512))
        small.save(output / "previews" / row["file"], quality=85)
    return row


def resume_from(previous: Path, output: Path) -> list[dict]:
    manifests = sorted(previous.rglob("dafif_manifest.csv"))
    if not manifests:
        raise FileNotFoundError(f"tidak ada dafif_manifest.csv di {previous}")
    source = manifests[0].parent
    for folder in ("crops", "previews"):
        if (source / folder).is_dir():
            shutil.copytree(source / folder, output / folder, dirs_exist_ok=True)
    rows = pd.read_csv(manifests[0])
    missing = [
        name for name in rows.loc[rows["eye_found"].astype(bool), "file"]
        if not (output / "crops" / name).exists()
    ]
    if missing:
        raise FileNotFoundError(f"{len(missing)} potongan dari run sebelumnya hilang, mis. {missing[0]}")
    return rows.to_dict("records")


def review_section(frame: pd.DataFrame, rejected: pd.DataFrame) -> list[str]:
    """Hasil pemeriksaan mata terhadap lembar contoh."""
    columns = frame[["source_path", "species", "day"]]
    detail = rejected.merge(columns, on="source_path", how="left", validate="one_to_one")
    kept = int((frame["eye_found"].astype(bool) & ~frame["file"].isin(rejected["file"])).sum())
    return [
        "## Pemeriksaan potongan",
        "",
        f"Seluruh potongan diperiksa lewat lembar contoh: **{len(rejected)}** ditolak karena bukan mata, "
        f"**{kept}** dipakai ({kept / len(frame):.1%}). Mata yang rusak, keruh, atau cekung tetap dipakai. "
        "Pemeriksaan dilakukan pada ukuran kecil, sehingga kesalahan halus dapat terlewat.",
        "",
        *report.table(
            ["Foto", "Spesies", "Hari", "Alasan"],
            [[r.source_path, r.species, r.day, r.reason] for r in detail.itertuples()],
        ),
        "",
    ]


def duplicate_section(frame: pd.DataFrame) -> list[str]:
    """Foto identik (SHA-256 sama) yang muncul lebih dari sekali di dataset."""
    repeated = frame[frame.duplicated("sha256", keep=False)]
    if repeated.empty:
        return []
    groups = repeated.groupby("sha256")
    return [
        "## Foto identik",
        "",
        f"**{groups.ngroups}** foto muncul lebih dari sekali ({len(repeated)} baris); "
        f"{sum(g['day'].nunique() > 1 for _, g in groups)} di antaranya tercatat pada hari berbeda dan "
        f"{sum(g['label'].nunique() > 1 for _, g in groups)} berlabel berbeda. Evaluasi memakai satu salinan.",
        "",
        *report.table(
            ["Spesies", "Hari", "Sesi", "Baris"],
            [[*key, len(g)] for key, g in repeated.groupby(["species", "day", "session"])],
        ),
        "",
    ]


def build_report(frame: pd.DataFrame, total: int, rejected: pd.DataFrame | None = None) -> str:
    order = list(labels.CLASSES)
    found = frame[frame["eye_found"].astype(bool)]
    return "\n".join(
        [
            "# EDA Dataset D: DaFiF, potongan mata (#72)",
            "",
            f"Sumber: doi:{sources.DAFIF.doi}, lisensi {sources.DAFIF.license}. Dipakai hanya sebagai ujian luar.",
            "",
            "Reproduksi: notebook `ml/notebooks/05_prepare_dafif.ipynb`.",
            "",
            f"- Foto: **{total}**; diproses: **{len(frame)}**; mata terdeteksi: **{len(found)}** "
            f"({len(found) / max(len(frame), 1):.1%}).",
            f"- Detektor: `{eyes.DETECTOR}`, skor minimum {eyes.MIN_SCORE}, sisi potongan {eyes.CROP_FACTOR}x kotak mata.",
            f"- Sisi potongan pada foto asli: median {found['crop_side_px'].median():.0f} px." if len(found) else "",
            "",
            "## Label perkiraan (hari penyimpanan, mengikuti Dataset C)",
            "",
            *report.count_table(frame, "species", "label", order),
            "",
            "## Deteksi per spesies",
            "",
            *report.table(
                ["spesies", "foto", "terdeteksi", "persen", "median skor"],
                [
                    [s, len(g), int(g["eye_found"].sum()), f"{g['eye_found'].mean():.1%}", f"{g['score'].median():.3f}"]
                    for s, g in frame.groupby("species")
                ],
            ),
            "",
            "## Deteksi per hari",
            "",
            *report.table(
                ["hari", "foto", "terdeteksi", "persen"],
                [
                    [d, len(g), int(g["eye_found"].sum()), f"{g['eye_found'].mean():.1%}"]
                    for d, g in frame.groupby("day")
                ],
            ),
            "",
            *duplicate_section(frame),
            *([] if rejected is None else review_section(frame, rejected)),
        ]
    )


def write_sheets(frame: pd.DataFrame, output: Path) -> None:
    """Seluruh potongan, 100 per lembar, diurutkan menurut spesies dan hari."""
    ordered = frame.sort_values(["species", "day", "session", "source_path"])
    for number, start in enumerate(range(0, len(ordered), 100), start=1):
        chunk = ordered.iloc[start : start + 100]
        report.contact_sheet(
            [
                (f"{start + i} {r.species[:4]} d{r.day}", output / "crops" / r.file)
                for i, r in enumerate(chunk.itertuples())
            ],
            output / "sheets" / f"sheet_{number:02d}.jpg",
        )


def write_outputs(rows: list[dict], total: int, output: Path) -> pd.DataFrame:
    frame = pd.DataFrame(rows).sort_values("source_path").reset_index(drop=True)
    frame.to_csv(output / "dafif_manifest.csv", index=False, lineterminator="\n")
    (output / "dataset_d_eda.md").write_text(build_report(frame, total), encoding="utf-8")
    return frame


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--limit", type=int, help="proses N foto tersebar merata (uji coba)")
    parser.add_argument("--max-hours", type=float, default=11.0)
    parser.add_argument("--shard", help="bagian i/n (i mulai 0) untuk run paralel")
    args = parser.parse_args()
    started = time.monotonic()
    for folder in ("crops", "previews"):
        (args.output / folder).mkdir(parents=True, exist_ok=True)

    files = [f for f in sources.list_files(sources.DAFIF) if f.path.lower().endswith((".jpg", ".jpeg"))]
    if args.limit:
        files = files[:: max(len(files) // args.limit, 1)][: args.limit]
    if args.shard:
        index, count = (int(part) for part in args.shard.split("/"))
        files = files[index::count]
    rows = resume_from(args.resume, args.output) if args.resume else []
    done = {row["sha256"] for row in rows}
    pending = [f for f in files if f.sha256 not in done]
    print(f"{len(files)} foto, {len(done)} sudah diproses, {len(pending)} tersisa", flush=True)

    detector = eyes.EyeDetector()
    print("perangkat:", detector.device, flush=True)
    with ThreadPoolExecutor(4) as pool:
        for start in range(0, len(pending), SAVE_EVERY):
            if (time.monotonic() - started) / 3600 >= args.max_hours:
                print("batas waktu tercapai; lanjutkan dengan --resume", flush=True)
                break
            batch = pending[start : start + SAVE_EVERY]
            for position, (file, image) in enumerate(pool.map(load, batch)):
                index = start + position
                rows.append(process(file, image, detector, args.output, index % PREVIEW_EVERY == 0))
            write_outputs(rows, len(files), args.output)
            elapsed = (time.monotonic() - started) / 60
            print(f"{len(rows)}/{len(files)} ({elapsed:.1f} menit)", flush=True)

    frame = write_outputs(rows, len(files), args.output)
    write_sheets(frame, args.output)
    previews = sorted((args.output / "previews").glob("*.jpg"))
    report.contact_sheet(
        [(p.stem[:8], p) for p in previews], args.output / "sheets" / "previews.jpg", columns=6, cell=384
    )
    print(f"selesai: {len(frame)} foto, {int(frame['eye_found'].sum())} mata terdeteksi", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
