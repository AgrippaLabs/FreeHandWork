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
def _windows_try_lock(stream: Any, shared: bool) -> Iterator[None]:
    """msvcrt.locking only supports exclusive locks. Checkpoints need overlapping readers."""
    import ctypes
    import msvcrt
    from ctypes import wintypes

    class Overlapped(ctypes.Structure):
        _fields_ = [("internal", ctypes.c_size_t), ("high", ctypes.c_size_t),
                    ("offset", wintypes.DWORD), ("offset_high", wintypes.DWORD), ("event", wintypes.HANDLE)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = wintypes.HANDLE(msvcrt.get_osfhandle(stream.fileno()))
    offset = Overlapped()
    flags = 1 if shared else 3  # LOCKFILE_FAIL_IMMEDIATELY, optionally LOCKFILE_EXCLUSIVE_LOCK
    if not kernel.LockFileEx(handle, flags, 0, 1, 0, ctypes.byref(offset)):
        code = ctypes.get_last_error()
        if code == 33:  # ERROR_LOCK_VIOLATION
            raise BlockingIOError("File is already locked")
        raise ctypes.WinError(code)
    try:
        yield
    finally:
        if not kernel.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(offset)):
            raise ctypes.WinError(ctypes.get_last_error())


@contextlib.contextmanager
def lock_file(stream: Any, *, blocking: bool = True, shared: bool = False) -> Iterator[None]:
    """Lock the first byte on Windows or the whole file with flock on Unix."""
    if os.name == "nt" and not blocking:
        with _windows_try_lock(stream, shared):
            yield
        return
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
