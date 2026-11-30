"""Private file storage shared by shipment PDFs and photos."""

import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import HTTPException


def private_path(relative: str) -> Path:
    root = Path(os.getenv("KRIO_DATA_DIR", Path.home() / ".local/share/krio")).resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise HTTPException(404, "File not found")
    return path


@contextmanager
def staged_file(relative: str, content: bytes):
    """Publish a complete private file and remove it if its DB write fails."""
    path = private_path(relative)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        scratch = Path(temp.name)
        try:
            temp.write(content)
            temp.close()
            scratch.replace(path)
        finally:
            scratch.unlink(missing_ok=True)
    try:
        yield
    except BaseException:
        path.unlink(missing_ok=True)
        raise
