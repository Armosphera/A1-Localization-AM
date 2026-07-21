"""Owner-only file helpers for WAV.am contracts and synthesized audio."""

from __future__ import annotations

import os
import stat
import uuid
from contextlib import suppress
from pathlib import Path

from .contract import WavAmError


def read_bounded_regular(path: Path, *, maximum_bytes: int, code: str) -> bytes:
    if not path.is_absolute():
        raise WavAmError(code)
    descriptor: int | None = None
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size <= 0 or before.st_size > maximum_bytes:
            raise WavAmError(code)
        chunks: list[bytes] = []
        remaining = before.st_size
        while remaining:
            chunk = os.read(descriptor, min(remaining, 64 * 1024))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise WavAmError(code) from exc
    finally:
        if descriptor is not None:
            os.close(descriptor)
    data = b"".join(chunks)
    if (
        remaining != 0
        or len(data) != before.st_size
        or (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
        != (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns)
    ):
        raise WavAmError(code)
    return data


def write_private_new(path: Path, data: bytes, *, code: str) -> None:
    if not path.is_absolute() or path.is_symlink() or not data:
        raise WavAmError(code)
    parent = path.parent
    try:
        metadata = parent.stat()
    except OSError as exc:
        raise WavAmError(code) from exc
    if (
        parent.is_symlink()
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) & 0o077
        or (hasattr(os, "getuid") and metadata.st_uid != os.getuid())
        or path.exists()
    ):
        raise WavAmError(code)
    temporary = parent / f".{path.name}.{uuid.uuid4().hex}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor: int | None = None
    try:
        descriptor = os.open(temporary, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = None
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        result = os.lstat(path)
        if (
            not stat.S_ISREG(result.st_mode)
            or stat.S_ISLNK(result.st_mode)
            or stat.S_IMODE(result.st_mode) != 0o600
            or result.st_size != len(data)
            or (hasattr(os, "geteuid") and result.st_uid != os.geteuid())
        ):
            raise WavAmError(code)
    except (OSError, WavAmError) as exc:
        if descriptor is not None:
            os.close(descriptor)
        with suppress(OSError):
            temporary.unlink(missing_ok=True)
        if isinstance(exc, WavAmError):
            raise
        raise WavAmError(code) from exc
