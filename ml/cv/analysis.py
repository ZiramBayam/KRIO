"""Bagian laporan yang menjelaskan hasil klasifikasi (issue #73).

Angkanya dibaca dari manifest dan berkas diagnosis di ml/reports/, sehingga
tetap sesuai dengan eksperimen yang benar-benar dijalankan.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ml.cv.report import table

PUBLISHED = (
    ("Prasetyo dkk., 2022 (MB-BE, MobileNetV1 + bottleneck)", "tidak terbaca", "63,21%",
     "https://doi.org/10.1016/j.inpa.2022.01.002"),
    ("Hoang dkk., 2025 (fitur buatan tangan + LightGBM)", "acak 80/20 per gambar", "77,56%",
     "https://arxiv.org/abs/2510.17145"),
    ("Hoang dkk., 2025 (Swin-Tiny + ensemble)", "64/16/20, tanpa pemisahan sesi disebut", "85,99%",
     "https://arxiv.org/abs/2510.24814"),
    ("Zare Kordkheili dkk., 2026 (Inception-v3 + SVM)", "60/20/20", "81,21%",
     "https://doi.org/10.22092/ijfs.2026.135404"),
)


def session_table(manifest: pd.DataFrame) -> list[str]:
    """Tanggal pemotretan tiap kelas pada tiap periode."""
    dates = manifest.groupby(["period", "label"])["taken_on"].agg(lambda s: ", ".join(sorted({v[5:] for v in s})))
    rows = [[period, *[dates.get((period, label), "-") for label in ("sangat_segar", "segar", "tidak_segar")]]
            for period in sorted(manifest["period"].unique())]
    return table(["Periode", "sangat_segar", "segar", "tidak_segar"], rows)


def explanation(manifest: pd.DataFrame, reports: Path) -> list[str]:
    """Kosong bila berkas diagnosis tidak ada."""
    diagnosis_path, variants_path = reports / "cv_diagnosis.json", reports / "cv_variants.json"
    if not (diagnosis_path.exists() and variants_path.exists()):
        return []
    diagnosis = json.loads(diagnosis_path.read_text())
    variants = json.loads(variants_path.read_text())
    control = diagnosis["random_split_control"]
    train_scores = [run["train"]["macro_f1"] for run in diagnosis["trained_runs"].values()]
    return [
        "## Mengapa hasilnya buruk",
        "",
        "**Model ini tidak layak dipakai.** Pada sesi pemotretan yang tidak dilihat saat melatih, "
        "hasilnya setara menebak, dan pada uji C kalah dari baseline warna sederhana.",
        "",
        "### 1. Pipeline bukan penyebab utamanya",
        "",
        "Kontrol: data latih diacak per gambar, 15% ditahan, dengan kode yang sama.",
        "",
        *table(
            ["Dinilai pada", "Macro-F1", "Akurasi"],
            [
                ["Foto dari sesi yang sama dengan data latih", f"{control['held_out_same_sessions']['macro_f1']:.3f}",
                 f"{control['held_out_same_sessions']['accuracy']:.3f}"],
                ["Validasi (sesi lain), model yang sama", f"{control['validation_other_session']['macro_f1']:.3f}",
                 f"{control['validation_other_session']['accuracy']:.3f}"],
            ],
        ),
        "",
        "### 2. Kelas berimpit dengan tanggal pemotretan",
        "",
        "Di setiap periode, tiap kelas dipotret pada tanggalnya sendiri:",
        "",
        *session_table(manifest),
        "",
        "Pencahayaan, latar, dan setelan kamera hari itu berubah bersama label. Model dapat menurunkan "
        "loss dengan mengenali kondisi hari pemotretan, yang tidak berlaku pada periode lain. Ini "
        "penjelasan yang paling sesuai dengan bukti nomor 1 dan 3, tetapi belum diuji secara langsung.",
        "",
        "### 3. Variasi augmentasi dan normalisasi warna tidak mengatasinya",
        "",
        "MobileNetV2, seed 42, dinilai pada validasi saja (`ml/scripts/run_cv_variants.py`):",
        "",
        *table(
            ["Variasi", "Macro-F1 pada loss terendah", "Macro-F1 tertinggi di epoch mana pun"],
            [[name, f"{v['macro_f1_at_best_loss']:.3f}", f"{v['highest_macro_f1']:.3f}"] for name, v in variants.items()],
        ),
        "",
        "### 4. Kelemahan resep pelatihan",
        "",
        "Bobot diambil saat loss validasi terendah. Karena loss validasi naik sejak awal, bobot itu berasal "
        "dari epoch pertama, sehingga model akhir hampir belum disesuaikan (macro-F1 pada data latih hanya "
        f"{min(train_scores):.2f}-{max(train_scores):.2f}). Ini memperburuk angka, tetapi macro-F1 tertinggi "
        "di epoch mana pun pada tabel di atas tetap rendah.",
        "",
        "### 5. Data efektifnya kecil",
        "",
        "Hanya tiga periode pemotretan, dan ikan yang sama tampaknya difoto berulang. Jumlah gambar "
        "jauh lebih besar daripada jumlah contoh yang benar-benar berbeda.",
        "",
        "### Pembanding dari literatur",
        "",
        *table(
            ["Studi pada Dataset C", "Pembagian data", "Akurasi dilaporkan"],
            [[f"[{name}]({url})", split, score] for name, split, score, url in PUBLISHED],
        ),
        "",
        "Pada studi yang pembagian datanya terbaca, gambar dibagi tanpa memisahkan sesi pemotretan, "
        "sehingga angkanya sebanding dengan kontrol nomor 1, bukan dengan uji lintas sesi di laporan ini. "
        "Tidak ditemukan studi yang menguji lintas sesi.",
        "",
    ]
