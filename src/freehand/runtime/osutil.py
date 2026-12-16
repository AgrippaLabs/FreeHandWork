"""Small cross-platform atomic file writes for the standard-library runtime."""
from __future__ import annotations

import os
import time
import uuid
from pathlib import Path
from typing import Any


def replace_file(src: Path, dst: Path) -> None:
    """Atomically replace *dst*, retrying briefly on Windows sharing violations."""
    if os.name != "nt":
        os.replace(src, dst)
        return
    for attempt in range(20):
        try:
            os.replace(src, dst)
            return
        except PermissionError as exc:
            if getattr(exc, "winerror", None) not in (5, 32) or attempt == 19:
                raise
            time.sleep(0.01 * (attempt + 1))


def _temporary_file(path: Path, mode: int) -> tuple[Path, int]:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    for _ in range(10):
        tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
        try:
            return tmp, os.open(tmp, flags, mode)
        except FileExistsError:
            continue
    raise FileExistsError(f"Could not create a unique temporary file next to {path}.")


def _atomic_write(path: Path, data: Any, *, text: bool, private: bool, fsync: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700 if private else 0o777)
    tmp, fd = _temporary_file(path, 0o600 if private else 0o666)
    try:
        if private:
            os.chmod(tmp, 0o600)
        stream = os.fdopen(fd, "w", encoding="utf-8") if text else os.fdopen(fd, "wb")
        fd = -1
        with stream:
            stream.write(data)
            stream.flush()
            if fsync:
                os.fsync(stream.fileno())
        replace_file(tmp, path)
    except BaseException:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def atomic_write_bytes(path: Path, data: bytes, *, private: bool = False, fsync: bool = False) -> bytes:
    """Write *data* through a unique sibling file, keeping the old file until replacement succeeds."""
    _atomic_write(path, data, text=False, private=private, fsync=fsync)
    return data


def atomic_write_text(path: Path, text: str, *, private: bool = False, fsync: bool = False) -> None:
    """Write UTF-8 text through a unique sibling file, preserving platform newline translation."""
    _atomic_write(path, text, text=True, private=private, fsync=fsync)
