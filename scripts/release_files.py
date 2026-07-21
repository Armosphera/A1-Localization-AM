#!/usr/bin/env python3
"""Fail-closed source selection shared by A1 release artifact builders."""

from __future__ import annotations

import hashlib
import stat
from collections.abc import Iterator
from pathlib import Path, PurePosixPath


class UnsafeReleasePath(ValueError):
    """Raised when a source candidate cannot be represented safely."""


# Names here are excluded at every depth. This intentionally includes agent
# workspaces and caches as well as the product's designated private stores.
EXCLUDE_PARTS = {
    ".agents",
    ".git",
    ".gstack",
    ".harness",
    ".mavis",
    ".mypy_cache",
    ".pytest_cache",
    ".remember",
    ".ruff_cache",
    ".venv",
    "ArmSoftDB Armosphera",
    "__pycache__",
    "coverage",
    "dist",
    "filestore",
    "node_modules",
    "postgres_data",
    "private",
    "secrets",
    "venv",
}
EXCLUDE_NAMES = {
    ".DS_Store",
    ".env",
    "RELEASE_MANIFEST.json",
}
EXCLUDE_SUFFIXES = {".log", ".pyc", ".pyo"}
INCLUDE_PATHS = {
    PurePosixPath("data/evidence/sample_v0.9/docker-compose.full.log"),
}
EXCLUDE_PREFIXES = {
    PurePosixPath("i18n/.export"),
    PurePosixPath("i18n/.runtime"),
    PurePosixPath("i18n/.runtime-addons"),
    PurePosixPath("i18n/.runtime-code-report.json"),
    PurePosixPath("i18n/.work"),
}
EXCLUDE_PATHS = {
    PurePosixPath("GATES.md"),
    PurePosixPath("PARITY.md"),
    PurePosixPath("docs/CURRENT_COMPLETION_AUDIT.md"),
    PurePosixPath("docs/HANDOFF.md"),
    PurePosixPath("release/a1-suite-promotion-attestation.json"),
}


def normalized_relative_path(value: Path | PurePosixPath | str) -> PurePosixPath:
    """Return a safe relative POSIX path or raise."""
    raw = str(value).replace("\\", "/")
    relative = PurePosixPath(raw)
    if not raw or raw.startswith("/") or relative.is_absolute():
        raise UnsafeReleasePath(f"release path must be relative: {value}")
    if any(part in {"", ".", ".."} for part in relative.parts):
        raise UnsafeReleasePath(f"release path is not normalized: {value}")
    return relative


def should_exclude(value: Path | PurePosixPath | str) -> bool:
    """Return whether a repository-relative path is outside release scope."""
    relative = normalized_relative_path(value)
    if relative in INCLUDE_PATHS:
        return False
    if relative in EXCLUDE_PATHS:
        return True
    if any(part in EXCLUDE_PARTS for part in relative.parts):
        return True
    if relative.name in EXCLUDE_NAMES or Path(relative.name).suffix in EXCLUDE_SUFFIXES:
        return True
    if any(relative == prefix or prefix in relative.parents for prefix in EXCLUDE_PREFIXES):
        return True
    return (
        relative.parent == PurePosixPath("data/release")
        and relative.name.startswith("rc1_runtime_evidence_intake_")
        and relative.name != "rc1_runtime_evidence_intake_template.json"
    )


def iter_release_files(root: Path) -> Iterator[tuple[Path, PurePosixPath]]:
    """Yield deterministic regular files, rejecting included special paths."""
    root = root.resolve()
    for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
        relative = PurePosixPath(path.relative_to(root).as_posix())
        if should_exclude(relative):
            continue
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            raise UnsafeReleasePath(f"included symlink is forbidden: {relative}")
        if stat.S_ISDIR(mode):
            continue
        if not stat.S_ISREG(mode):
            raise UnsafeReleasePath(f"included non-regular file is forbidden: {relative}")
        yield path, relative


def portable_source_mode(path: Path) -> int:
    """Return the portable release mode while preserving executability."""
    permissions = stat.S_IMODE(path.stat().st_mode)
    return 0o755 if permissions & 0o111 else 0o644


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
