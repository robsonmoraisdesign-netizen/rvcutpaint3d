"""Grava ao lado do destino, sem truncar uma cópia anterior em caso de erro."""

from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
import os


@contextmanager
def atomic_file(path):
    path = Path(path)
    tmp = NamedTemporaryFile(
        mode="w+b", dir=path.parent, prefix=".paintcut-", delete=False
    )
    try:
        with tmp:
            yield tmp
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
