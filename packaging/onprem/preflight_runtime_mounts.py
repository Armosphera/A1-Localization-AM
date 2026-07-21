#!/usr/bin/env python3
"""Fail closed when mounted A1 runtime sources are unreadable by Odoo."""

from __future__ import annotations

import os
import stat
from collections.abc import Sequence
from pathlib import Path

RUNTIME_ROOTS = (
    Path("/mnt/extra-addons/a1"),
    Path("/mnt/extra-addons/oca"),
    Path("/opt/a1/vendor/python"),
)
MAX_ENTRIES = 100_000


class RuntimeMountError(ValueError):
    """Raised when a mounted runtime tree is unsafe or unreadable."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeMountError(message)


def validate_runtime_mounts(roots: Sequence[Path] | None = None) -> int:
    # Resolve defaults at call time so RUNTIME_ROOTS remains patchable in tests
    # and operators can override without rebinding a frozen default argument.
    if roots is None:
        roots = RUNTIME_ROOTS
    count = 0
    for raw_root in roots:
        root = raw_root.absolute()
        info = root.lstat()
        _require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode), f"runtime root is unsafe: {root}")
        _require(os.access(root, os.R_OK | os.X_OK), f"runtime root is not readable and traversable: {root}")
        root_files = 0
        for current, directories, files in os.walk(root, followlinks=False):
            current_path = Path(current)
            _require(
                os.access(current_path, os.R_OK | os.X_OK),
                f"runtime directory is not readable and traversable: {current_path}",
            )
            for name in directories:
                path = current_path / name
                entry = path.lstat()
                _require(
                    stat.S_ISDIR(entry.st_mode)
                    and not stat.S_ISLNK(entry.st_mode)
                    and os.access(path, os.R_OK | os.X_OK),
                    f"runtime directory is unsafe or inaccessible: {path}",
                )
            for name in files:
                path = current_path / name
                entry = path.lstat()
                _require(
                    stat.S_ISREG(entry.st_mode) and not stat.S_ISLNK(entry.st_mode) and os.access(path, os.R_OK),
                    f"runtime file is unsafe or unreadable: {path}",
                )
                root_files += 1
            count += len(directories) + len(files)
            _require(count <= MAX_ENTRIES, "runtime source entry bound exceeded")
        _require(root_files > 0, f"runtime root is empty: {root}")
    return count


def main() -> int:
    try:
        count = validate_runtime_mounts()
    except (OSError, RuntimeMountError) as exc:
        print(f"[a1-onprem-mounts] FAIL: {exc}", file=os.sys.stderr)
        return 1
    print(f"[a1-onprem-mounts] PASS entries={count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
