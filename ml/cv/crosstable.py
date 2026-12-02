"""Menyusun baris hasil uji lintas dataset dari prediksi semua kelompok model (format panjang)."""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from ml.cv import crossset

PRD = "PRD 3 kelas, Dataset C"
MBBE = "replikasi MB-BE, Dataset C"


def stored_training(family: str) -> str:
    """Model tersimpan: PRD dilatih pada C periode 2-3; MB-BE dan ResNet50 acak 60/20/20 pada seluruh C."""
    return "C" if family == PRD else "C+C1"


def swin_training(slug: str) -> str:
    """Data latih tiap run Swin-Tiny (foto mata C, foto utuh D, dan K = ikan lain)."""
    if slug.startswith("rusan"):
        return "C+C1+D+K"
    if slug.startswith("jujur_sumber_baru"):
        held = int(slug.split("_")[3])
        return ("D+K", "C+K", "C+D")[held]
    return "C+D+K"


def label_rows(truth, probability, model: str, family: str, latih: str, test: str) -> dict:
    return crossset.result_row(np.asarray(truth), np.asarray(probability), model=model, family=family,
                               data_latih=latih, uji=test)


def keep_allowed(rows: list[dict]) -> list[dict]:
    """Buang baris pada dataset yang ikut melatih modelnya (selnya kosong di tabel)."""
    return [r for r in rows if r["uji"] in crossset.held_out(r["data_latih"]) or r["uji"].startswith("Baru")]


def stored_rows(sets: pd.DataFrame, deep_new: pd.DataFrame, new: pd.DataFrame) -> list[dict]:
    """`sets`: model, family, set, y, probability. `deep_new`: model, family, path, probability."""
    rows = []
    for (model, family), part in sets.groupby(["model", "family"]):
        for test, group in part.groupby("set"):
            rows.append(label_rows(group["y"], group["probability"], model, family, stored_training(family), test))
    merged = deep_new.merge(new[["path", "y"]], on="path")
    for (model, family), group in merged.groupby(["model", "family"]):
        rows.append(label_rows(group["y"], group["probability"], model, family, stored_training(family), "Baru"))
    return keep_allowed(rows)


def external_rows(sets: pd.DataFrame, new: pd.DataFrame) -> list[dict]:
    """Model pihak lain: tidak memakai data kita, jadi semua ujian terisi."""
    rows = []
    for column in [c for c in sets.columns if c.startswith("peluang_potongan_")]:
        model = f"MobileNetV2 pihak lain ({column.replace('peluang_potongan_', 'potongan ')})"
        for test, group in sets.groupby("set"):
            rows.append(label_rows(group["y"], group[column], model, "pihak lain", "luar", test))
        rows.append(label_rows(new["y"], new[column], model, "pihak lain", "luar", "Baru"))
    return rows


def swin_rows(slug: str, new_p: np.ndarray, others: dict, truth: dict, new_y: np.ndarray) -> list[dict]:
    """`new_p` dan `others` sudah peluang tidak segar; `truth` memetakan nama ujian ke label."""
    model, latih = "Swin-Tiny " + re.sub(r"_(mlp|linear)$", r" (\1)", slug), swin_training(slug)
    rows = [label_rows(new_y, new_p, model, "Swin-Tiny", latih, "Baru")]
    rows += [label_rows(truth[t], p, model, "Swin-Tiny", latih, t) for t, p in others.items()]
    return keep_allowed(rows)


def finetune_rows(name: str, new_logits: np.ndarray, new_y: np.ndarray, c1_logits: np.ndarray,
                  c1_y: np.ndarray) -> list[dict]:
    """ConvNeXt dilatih pada C (sebagian) + MFED + D: hanya C periode 1 dan dataset baru yang bukan data latih."""
    def p(logits):
        e = np.exp(logits - logits.max(1, keepdims=True))
        return (e / e.sum(1, keepdims=True))[:, 1]

    model = "ConvNeXt latih-ulang " + name
    return [label_rows(new_y, p(new_logits), model, "ConvNeXt fine-tune", "C+MFED+D", "Baru"),
            label_rows(c1_y, p(c1_logits), model, "ConvNeXt fine-tune", "C+MFED+D", "C periode 1")]
