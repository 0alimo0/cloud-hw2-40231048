"""Queue stored as one name per line.

The HTTP server must call these functions. Tests call them directly,
with a temporary directory, and do not start Docker.
"""

from __future__ import annotations

from pathlib import Path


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


def _write_queue(path: Path, names: list[str]) -> None:
    path.write_text("".join(f"{name}\n" for name in names), encoding="utf-8")


def join(path: str | Path, name: str) -> int:
    """Append a person and return the current queue length."""
    name = clean_name(name)
    path = Path(path)
    names = _read_queue(path)
    names.append(name)
    _write_queue(path, names)
    return len(names)


def take(path: str | Path) -> str:
    """Remove and return the first name, or raise LookupError."""
    path = Path(path)
    names = _read_queue(path)
    if not names:
        raise LookupError("empty")
    _write_queue(path, names[1:])
    return names[0]
