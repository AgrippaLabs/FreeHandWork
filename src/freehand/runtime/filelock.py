"""Small cross-platform advisory locks for FreeHand's state files; standard library only."""
from __future__ import annotations

import contextlib
import hashlib
import os
import time
from pathlib import Path
from typing import Any, Iterator


def session_lock_path(session_dir: Path, home: Path) -> Path:
    """Keep Windows session locks outside their folder so trash can rename it while holding the lock."""
    if os.name != "nt":
        return session_dir / ".state" / "session.lock"
    identity = os.path.normcase(os.fspath(session_dir.resolve()))
    key = hashlib.sha256(os.fsencode(identity)).hexdigest()
    return home / "locks" / f"session-{key}.lock"


@contextlib.contextmanager
def lock_file(stream: Any, *, blocking: bool = True, shared: bool = False) -> Iterator[None]:
    """Lock the first byte on Windows or the whole file with flock on Unix."""
    if os.name == "nt":
        import msvcrt

        stream.seek(0, os.SEEK_END)
        if stream.tell() == 0:
            stream.write("\0")
            stream.flush()
        while True:
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError as exc:
                if not blocking:
                    raise BlockingIOError(exc.errno, exc.strerror) from None
                time.sleep(0.05)
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        return

    import fcntl

    operation = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
    if not blocking:
        operation |= fcntl.LOCK_NB
    fcntl.flock(stream, operation)
    try:
        yield
    finally:
        fcntl.flock(stream, fcntl.LOCK_UN)
