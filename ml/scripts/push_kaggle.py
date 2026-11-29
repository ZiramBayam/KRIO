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
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK_DIR = REPO_ROOT / "ml" / "notebooks"
REF_LINE = 'REF = "main"'


@dataclass(frozen=True)
class Job:
    notebook: str
    gpu: bool = False
    kernel_sources: tuple[str, ...] = ()


JOBS: dict[str, Job] = {
    "eda-dataset-a": Job("01_eda_dataset_a.ipynb"),
    "train-forecast": Job("02_train_forecast.ipynb"),
    "calibrate-anomaly": Job("03_calibrate_anomaly.ipynb"),
}


def render_notebook(source: str, ref: str) -> str:
    """Ganti baris `REF = "main"` di sel kode dengan commit yang diminta."""
    notebook = json.loads(source)
    replaced = 0
    for cell in notebook["cells"]:
        text = "".join(cell["source"])
        if cell["cell_type"] == "code" and REF_LINE in text:
            cell["source"] = text.replace(REF_LINE, f'REF = "{ref}"').splitlines(keepends=True)
            replaced += 1
    if replaced != 1:
        raise ValueError(f"notebook harus punya tepat satu sel berisi {REF_LINE!r}")
    return json.dumps(notebook, indent=1)


def kernel_metadata(username: str, name: str, job: Job) -> dict:
    slug = f"krio-{name}"
    return {
        "id": f"{username}/{slug}",
        "title": slug,
        "code_file": job.notebook,
        "language": "python",
        "kernel_type": "notebook",
        "is_private": "true",
        "enable_gpu": str(job.gpu).lower(),
        "enable_internet": "true",
        "dataset_sources": [],
        "kernel_sources": [f"{username}/krio-{source}" for source in job.kernel_sources],
        "competition_sources": [],
    }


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
    parser.add_argument("--output", type=Path, help="unduh keluaran ke folder ini")
    args = parser.parse_args()
    if not args.username:
        parser.error("isi --username atau variabel KAGGLE_USERNAME")

    job = JOBS[args.job]
    sha = pushed_commit()
    source = (NOTEBOOK_DIR / job.notebook).read_text(encoding="utf-8")
    metadata = kernel_metadata(args.username, args.job, job)
    with tempfile.TemporaryDirectory() as workdir:
        Path(workdir, job.notebook).write_text(render_notebook(source, sha), encoding="utf-8")
        Path(workdir, "kernel-metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
        print(run(args.kaggle, "kernels", "push", "-p", workdir))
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
