"""Pemilihan arsitektur dan run dari hasil validasi (PRD §12.5)."""
from __future__ import annotations

import statistics

LIGHTEST_FIRST = ("mobilenet_v2", "efficientnet_b0")
TIE_MARGIN = 0.005


def combine_summaries(summaries: list[dict], expected: set[tuple[str, int]]) -> list[dict]:
    """Gabungkan run dari satu atau beberapa notebook; semua kombinasi harus ada sekali."""
    runs: dict[tuple[str, int], dict] = {}
    for summary in summaries:
        if summary["smoke"]:
            raise ValueError("ringkasan uji cepat tidak boleh dievaluasi")
        for run in summary["runs"]:
            key = (run["arch"], run["seed"])
            if key in runs:
                raise ValueError(f"run muncul dua kali: {key}")
            runs[key] = {**run, "git_ref": summary["git_ref"]}
    missing = expected - set(runs)
    if missing:
        raise ValueError(f"run belum selesai: {sorted(missing)}")
    return [runs[key] for key in sorted(runs)]


def select_run(runs: list[dict]) -> dict:
    """`runs`: isi done.json tiap run.

    Arsitektur: rata-rata macro-F1 validasi tertinggi; bila selisihnya paling
    besar TIE_MARGIN dipilih yang lebih ringan. Run: macro-F1 validasi tertinggi
    pada arsitektur itu. Set uji tidak dilihat di sini.
    """
    scores: dict[str, list[float]] = {}
    for run in runs:
        scores.setdefault(run["arch"], []).append(run["best"]["validation_macro_f1"])
    means = {arch: statistics.mean(values) for arch, values in scores.items()}
    top = max(means.values())
    arch = next(a for a in LIGHTEST_FIRST if a in means and top - means[a] <= TIE_MARGIN)
    chosen = max(
        (run for run in runs if run["arch"] == arch),
        key=lambda run: run["best"]["validation_macro_f1"],
    )
    return {"arch": arch, "seed": chosen["seed"], "mean_validation_macro_f1": means}


def passes(model: dict, baselines: dict[str, dict]) -> bool:
    """Model dipakai hanya bila macro-F1 uji mengalahkan setiap baseline."""
    return all(model["macro_f1"] > baseline["macro_f1"] for baseline in baselines.values())
