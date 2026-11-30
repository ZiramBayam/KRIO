"""Daftar dan unduh berkas dataset publik Mendeley Data (issue #72).

Setiap berkas diverifikasi terhadap SHA-256 yang diterbitkan Mendeley.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Iterable

API = "https://data.mendeley.com/public-api/datasets"
USER_AGENT = "krio-dataset-fetch/1.0"


@dataclass(frozen=True)
class DatasetSource:
    key: str
    mendeley_id: str
    version: int
    doi: str
    license: str = "CC BY 4.0"


FISH_EYES = DatasetSource("fish_eyes", "xzyx7pbr3w", 1, "10.17632/xzyx7pbr3w.1")
DAFIF = DatasetSource("dafif", "vx4ptwk3pb", 1, "10.17632/vx4ptwk3pb.1")


@dataclass(frozen=True)
class RemoteFile:
    path: str
    url: str
    size: int
    sha256: str


def fetch(url: str, attempts: int = 5, timeout: int = 120) -> bytes:
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except OSError:
            if attempt == attempts:
                raise
            time.sleep(2**attempt)
    raise AssertionError("tidak tercapai")


def folder_paths(folders: Iterable[dict]) -> dict[str, str]:
    """ID folder menjadi path lengkap `induk/anak`."""
    by_id = {folder["id"]: folder for folder in folders}

    def path(folder_id: str) -> str:
        parts = []
        while folder_id in by_id:
            parts.append(by_id[folder_id]["name"])
            folder_id = by_id[folder_id].get("parent_id")
        return "/".join(reversed(parts))

    return {folder_id: path(folder_id) for folder_id in by_id}


def list_files(source: DatasetSource) -> list[RemoteFile]:
    base = f"{API}/{source.mendeley_id}"
    paths = folder_paths(json.loads(fetch(f"{base}/folders/{source.version}")))

    def in_folder(folder_id: str) -> list[RemoteFile]:
        raw = json.loads(fetch(f"{base}/files?folder_id={folder_id}&version={source.version}"))
        return [
            RemoteFile(
                path=f"{paths[folder_id]}/{item['filename']}",
                url=item["content_details"]["download_url"],
                size=item["content_details"]["size"],
                sha256=item["content_details"]["sha256_hash"],
            )
            for item in raw
        ]

    with ThreadPoolExecutor(6) as pool:
        files = [file for batch in pool.map(in_folder, paths) for file in batch]
    return sorted(files, key=lambda file: file.path)


def download(file: RemoteFile, attempts: int = 4) -> bytes:
    """Unduh ulang bila isi tidak cocok dengan SHA-256 (respons rusak sesaat)."""
    for attempt in range(1, attempts + 1):
        data = fetch(file.url)
        if hashlib.sha256(data).hexdigest() == file.sha256:
            return data
        if attempt < attempts:
            time.sleep(2**attempt)
    raise ValueError(f"checksum tidak cocok setelah {attempts} percobaan: {file.path}")


def process_all(files: list[RemoteFile], handle: Callable[[RemoteFile, bytes], dict], workers: int = 8) -> list[dict]:
    """Unduh paralel lalu serahkan tiap berkas ke `handle`; urutan hasil dipertahankan."""
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(lambda file: handle(file, download(file)), files))
