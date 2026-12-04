"""Queue stored as one name per line.

The HTTP server must call these functions. Tests call them directly,
with a temporary directory, and do not start Docker.
"""

from __future__ import annotations

import fcntl
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile


def clean_name(name: str) -> str:
    if not isinstance(name, str):
        raise ValueError("invalid name")
    cleaned = name.strip()
    if not cleaned or len(cleaned) > 40 or name.splitlines() != [name]:
        raise ValueError("invalid name")
    try:
        cleaned.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ValueError("invalid name") from error
    return cleaned


def _read_queue(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []


@contextmanager
def _lock_queue(path: Path) -> Iterator[None]:
    lock_path = path.with_name(f"{path.name.removesuffix('.txt')}.lock")
    # Keep the lock on a stable inode across replacement of the queue file.
    with lock_path.open("a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def _write_queue(path: Path, names: list[str]) -> None:
    temporary = NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False
    )
    try:
        with temporary:
            temporary.writelines(f"{name}\n" for name in names)
        os.replace(temporary.name, path)
    finally:
        Path(temporary.name).unlink(missing_ok=True)


def join(path: str | Path, name: str) -> int:
    """Append a person and return the current queue length."""
    name = clean_name(name)
    path = Path(path)
    with _lock_queue(path):
        names = _read_queue(path)
        names.append(name)
        _write_queue(path, names)
        return len(names)


def take(path: str | Path) -> str:
    """Remove and return the first name, or raise LookupError."""
    path = Path(path)
    if not path.parent.is_dir():
        raise LookupError("empty")
    with _lock_queue(path):
        names = _read_queue(path)
        if not names:
            raise LookupError("empty")
        _write_queue(path, names[1:])
        return names[0]
