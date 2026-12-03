#!/usr/bin/env python3
"""Jalankan notebook di Kaggle pada commit tertentu ("Save & Run All" via CLI).

Notebook di ml/notebooks/ meng-clone repositori publik ini pada commit yang
disisipkan skrip ini, sehingga hasil di Kaggle selalu bisa dilacak ke satu
commit. Commit tersebut harus sudah di-push. Tidak ada token GitHub di Kaggle.

Contoh:
    python3 -m ml.scripts.push_kaggle eda-dataset-a --wait --output /tmp/hasil

Butuh Kaggle CLI terpasang dan sudah terautentikasi.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, replace
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK_DIR = REPO_ROOT / "ml" / "notebooks"
REF_LINE = 'REF = "main"'
ARGS_LINE = "ARGS = []"


@dataclass(frozen=True)
class Job:
    notebook: str
    gpu: bool = False
    kernel_sources: tuple[str, ...] = ()
    datasets: tuple[str, ...] = ()
    """Dataset Kaggle publik yang selalu dilampirkan."""


JOBS: dict[str, Job] = {
    "eda-dataset-a": Job("01_eda_dataset_a.ipynb"),
    "train-forecast": Job("02_train_forecast.ipynb"),
    "calibrate-anomaly": Job("03_calibrate_anomaly.ipynb"),
    "prepare-fish-eyes": Job("04_prepare_fish_eyes.ipynb"),
    "prepare-dafif": Job("05_prepare_dafif.ipynb", gpu=True),
    "merge-dafif": Job(
        "06_merge_dafif.ipynb", kernel_sources=tuple(f"dafif-part-{i}" for i in range(4))
    ),
    "train-cv": Job("07_train_cv.ipynb", gpu=True, kernel_sources=("prepare-fish-eyes",)),
    "diagnose-cv": Job(
        "09_diagnose_cv.ipynb", gpu=True, kernel_sources=("prepare-fish-eyes", "train-cv")
    ),
    "explore-features": Job(
        "10_explore_features.ipynb", gpu=True, kernel_sources=("prepare-fish-eyes",)
    ),
    "mbbe": Job("11_mbbe.ipynb", gpu=True, kernel_sources=("prepare-fish-eyes",)),
    "prepare-multisource": Job("12_prepare_multisource.ipynb", gpu=True),
    "multisource": Job(
        "13_multisource.ipynb",
        gpu=True,
        kernel_sources=("prepare-fish-eyes", "merge-dafif", "prepare-multisource"),
    ),
    "external-model": Job(
        "14_external_model.ipynb", kernel_sources=("prepare-fish-eyes", "merge-dafif")
    ),
    "optimize-eye": Job(
        "15_optimize_eye.ipynb",
        gpu=True,
        kernel_sources=("prepare-fish-eyes", "merge-dafif", "prepare-multisource"),
    ),
    "binary-study": Job(
        "16_binary_study.ipynb",
        gpu=True,
        kernel_sources=("prepare-fish-eyes", "merge-dafif", "prepare-multisource"),
    ),
    "replicate": Job(
        "17_replicate.ipynb",
        gpu=True,
        kernel_sources=("prepare-fish-eyes", "prepare-multisource"),
        datasets=("atcharachumpol/freshness-fish-dataset",),
    ),
    "extract-more": Job(
        "18_extract_more.ipynb",
        gpu=True,
        kernel_sources=("prepare-fish-eyes", "merge-dafif", "prepare-multisource"),
    ),
    "combine": Job(
        "19_combine.ipynb",
        kernel_sources=(
            "prepare-fish-eyes", "merge-dafif", "prepare-multisource", "binary-study", "extract-more"),
    ),
    "final-model": Job(
        "20_model_final.ipynb",
        gpu=True,
        kernel_sources=("prepare-fish-eyes", "merge-dafif", "prepare-multisource"),
    ),
    "final-model-v3": Job(
        "21_model_final_v3.ipynb",
        gpu=True,
        kernel_sources=("prepare-fish-eyes", "merge-dafif", "prepare-multisource"),
    ),
    "final-model-v4": Job(
        "29_model_final_v4.ipynb",
        gpu=True,
        kernel_sources=("prepare-fish-eyes", "merge-dafif", "prepare-multisource"),
        datasets=("abdullah525/fish-freshness-new-dataset",),
    ),
    "evaluate-new": Job(
        "22_evaluate_new.ipynb",
        gpu=True,
        kernel_sources=(
            "prepare-fish-eyes", "merge-dafif", "prepare-multisource", "train-cv", "mbbe",
            *(f"train-mnv2-{seed}" for seed in (42, 43, 44)), *(f"train-effb0-{seed}" for seed in (42, 43, 44)),
        ),
        datasets=("abdullah525/fish-freshness-new-dataset",),
    ),
    "evaluate-new-fit": Job(
        "23_evaluate_new_fit.ipynb",
        kernel_sources=(
            "prepare-fish-eyes", "merge-dafif", "prepare-multisource", "binary-study", "extract-more",
            "combine-c", "evaluate-new",
        ),
    ),
    "extract-c1": Job(
        "25_extract_c1.ipynb",
        gpu=True,
        kernel_sources=("prepare-fish-eyes", "merge-dafif", "prepare-multisource"),
    ),
    "evaluate-all-sets": Job(
        "26_evaluate_all_sets.ipynb",
        kernel_sources=(
            "prepare-fish-eyes", "merge-dafif", "prepare-multisource", "binary-study", "extract-more",
            "combine-c", "evaluate-new", "extract-c1",
        ),
    ),
    "stored-sets": Job(
        "27_stored_sets.ipynb",
        gpu=True,
        kernel_sources=(
            "prepare-fish-eyes", "merge-dafif", "prepare-multisource", "train-cv", "mbbe",
            *(f"train-mnv2-{seed}" for seed in (42, 43, 44)), *(f"train-effb0-{seed}" for seed in (42, 43, 44)),
        ),
    ),
    "external-sets": Job(
        "28_external_sets.ipynb", kernel_sources=("prepare-fish-eyes", "merge-dafif", "prepare-multisource")
    ),
    "external-new": Job(
        "24_external_new.ipynb", datasets=("abdullah525/fish-freshness-new-dataset",)
    ),
    "evaluate-cv": Job(
        "08_evaluate_cv.ipynb",
        gpu=False,
        kernel_sources=("prepare-fish-eyes", "merge-dafif"),
    ),
}


def render_notebook(source: str, ref: str, extra_args: list[str] | None = None) -> str:
    """Sisipkan commit pada baris `REF = "main"` dan argumen pada baris `ARGS = []`."""
    notebook = json.loads(source)
    replaced = 0
    for cell in notebook["cells"]:
        text = "".join(cell["source"])
        if cell["cell_type"] == "code" and REF_LINE in text:
            cell["source"] = text.replace(REF_LINE, f'REF = "{ref}"').splitlines(keepends=True)
            replaced += 1
    if replaced != 1:
        raise ValueError(f"notebook harus punya tepat satu sel berisi {REF_LINE!r}")
    if extra_args:
        for cell in notebook["cells"]:
            text = "".join(cell["source"])
            if cell["cell_type"] == "code" and ARGS_LINE in text:
                text = text.replace(ARGS_LINE, f"ARGS = {json.dumps(extra_args)}")
                cell["source"] = text.splitlines(keepends=True)
                break
        else:
            raise ValueError(f"notebook ini tidak menerima argumen ({ARGS_LINE!r} tidak ada)")
    return json.dumps(notebook, indent=1)


def kernel_metadata(
    username: str,
    name: str,
    job: Job,
    *,
    gpu: bool | None = None,
    resume: str | None = None,
    datasets: tuple[str, ...] = (),
) -> dict:
    """`resume` adalah slug kernel (tanpa awalan krio-) yang keluarannya dilampirkan."""
    slug = f"krio-{name}"
    sources = list(job.kernel_sources) + ([resume] if resume else [])
    return {
        "id": f"{username}/{slug}",
        "title": slug,
        "code_file": job.notebook,
        "language": "python",
        "kernel_type": "notebook",
        "is_private": "true",
        "enable_gpu": str(job.gpu if gpu is None else gpu).lower(),
        "enable_internet": "true",
        "dataset_sources": list(job.datasets) + list(datasets),
        "kernel_sources": [f"{username}/krio-{source}" for source in sources],
        "competition_sources": [],
    }


def checkpoint_dataset(kaggle: str, username: str, name: str, version: int | None) -> str:
    """Simpan keluaran run yang gagal sebagai dataset privat agar bisa dilampirkan.

    Kaggle hanya menerima keluaran kernel yang berhasil sebagai sumber, tetapi
    keluaran run yang error atau kehabisan waktu tetap dapat diunduh.
    """
    source = f"{username}/krio-{name}" + ("" if version is None else f"/{version}")
    dataset = f"{username}/krio-ckpt-{name}"
    with tempfile.TemporaryDirectory() as folder:
        run(kaggle, "kernels", "output", source, "-p", folder, "-o")
        files = [path for path in Path(folder).rglob("*") if path.is_file() and path.suffix != ".log"]
        if not files:
            raise SystemExit(f"{source} tidak punya keluaran untuk dilanjutkan")
        for log in Path(folder).glob("*.log"):
            log.unlink()
        metadata = {"title": f"krio-ckpt-{name}", "id": dataset, "licenses": [{"name": "other"}]}
        Path(folder, "dataset-metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
        exists = subprocess.run([kaggle, "datasets", "status", dataset], capture_output=True).returncode == 0
        if exists:
            run(kaggle, "datasets", "version", "-p", folder, "-m", f"checkpoint {source}", "-r", "zip", "-t")
        else:
            run(kaggle, "datasets", "create", "-p", folder, "-r", "zip", "-t")
    wait_until_ready(kaggle, dataset)
    return dataset


def wait_until_ready(kaggle: str, dataset: str, attempts: int = 60, pause: int = 10) -> None:
    """Dataset baru belum dikenal API selama beberapa saat setelah diunggah."""
    for _ in range(attempts):
        result = subprocess.run([kaggle, "datasets", "status", dataset], capture_output=True, text=True)
        if result.returncode == 0 and "ready" in result.stdout.lower():
            return
        time.sleep(pause)
    raise SystemExit(f"dataset {dataset} belum siap")


def run(*command: str) -> str:
    result = subprocess.run(command, check=True, capture_output=True, text=True, cwd=REPO_ROOT)
    return result.stdout.strip()


def pushed_commit() -> str:
    sha = run("git", "rev-parse", "HEAD")
    if not run("git", "branch", "--remotes", "--contains", sha):
        raise SystemExit(f"commit {sha[:7]} belum di-push; Kaggle tidak bisa meng-clone-nya")
    return sha


def wait_for(kernel: str, kaggle: str, poll_seconds: int = 30) -> str:
    while True:
        status = run(kaggle, "kernels", "status", kernel)
        if any(state in status.upper() for state in ("COMPLETE", "ERROR", "CANCEL")):
            return status
        time.sleep(poll_seconds)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", choices=sorted(JOBS))
    parser.add_argument("--username", default=os.environ.get("KAGGLE_USERNAME"))
    parser.add_argument("--kaggle", default=os.environ.get("KAGGLE_BIN", "kaggle"))
    parser.add_argument("--wait", action="store_true", help="tunggu sampai selesai")
    parser.add_argument("--cpu", action="store_true", help="jalankan tanpa GPU")
    parser.add_argument("--accelerator", help="mis. NvidiaTeslaT4")
    parser.add_argument("--timeout", type=int, help="batas waktu run dalam detik")
    parser.add_argument("--name", help="nama kernel lain, mis. untuk uji coba")
    parser.add_argument("--resume", help="lanjutkan dari keluaran kernel ini (nama tanpa awalan krio-)")
    parser.add_argument("--resume-version", type=int, help="versi tertentu dari kernel yang dilanjutkan")
    parser.add_argument("--dataset", action="append", default=[], help="lampirkan dataset pemilik/nama")
    parser.add_argument(
        "--source", action="append", default=[], help="lampirkan keluaran kernel lain (tanpa awalan krio-)"
    )
    parser.add_argument("--arg", action="append", default=[], help="argumen tambahan untuk skrip")
    parser.add_argument("--output", type=Path, help="unduh keluaran ke folder ini")
    args = parser.parse_args()
    if not args.username:
        parser.error("isi --username atau variabel KAGGLE_USERNAME")

    job = JOBS[args.job]
    job = replace(job, kernel_sources=job.kernel_sources + tuple(args.source))
    sha = pushed_commit()
    source = (NOTEBOOK_DIR / job.notebook).read_text(encoding="utf-8")
    resume, datasets = args.resume, tuple(args.dataset)
    if resume:
        status = run(args.kaggle, "kernels", "status", f"{args.username}/krio-{resume}")
        if args.resume_version is not None or "COMPLETE" not in status.upper():
            checkpoint = checkpoint_dataset(args.kaggle, args.username, resume, args.resume_version)
            datasets += (checkpoint,)
            print(f"checkpoint dilampirkan sebagai dataset {checkpoint}")
            resume = None
    metadata = kernel_metadata(
        args.username,
        args.name or args.job,
        job,
        gpu=False if args.cpu else None,
        resume=resume,
        datasets=datasets,
    )
    with tempfile.TemporaryDirectory() as workdir:
        Path(workdir, job.notebook).write_text(
            render_notebook(source, sha, args.arg), encoding="utf-8"
        )
        Path(workdir, "kernel-metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
        options = []
        if args.accelerator:
            options += ["--accelerator", args.accelerator]
        if args.timeout:
            options += ["--timeout", str(args.timeout)]
        print(run(args.kaggle, "kernels", "push", "-p", workdir, *options))
    print(f"commit {sha}")

    if args.wait or args.output:
        status = wait_for(metadata["id"], args.kaggle)
        print(status)
        if args.output:
            args.output.mkdir(parents=True, exist_ok=True)
            run(args.kaggle, "kernels", "output", metadata["id"], "-p", str(args.output), "-o")
        if "COMPLETE" not in status.upper():
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
