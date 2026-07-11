#!/usr/bin/env python3
"""Shared reproducible timestamp helpers for release artifact generators."""
from __future__ import annotations

import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def release_datetime(root: Path) -> datetime:
    """Return SOURCE_DATE_EPOCH, falling back to the checked-out Git commit."""
    raw_epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if raw_epoch is None:
        proc = subprocess.run(
            ["git", "-C", str(root), "log", "-1", "--format=%ct"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip().isdigit():
            raw_epoch = proc.stdout.strip()
    if raw_epoch is None:
        raise SystemExit("SOURCE_DATE_EPOCH is required when the source tree has no Git commit")
    try:
        epoch = int(raw_epoch)
    except ValueError as exc:
        raise SystemExit("SOURCE_DATE_EPOCH must be an integer Unix timestamp") from exc
    return datetime.fromtimestamp(epoch, tz=timezone.utc).replace(microsecond=0)


def release_epoch(root: Path) -> int:
    return int(release_datetime(root).timestamp())
