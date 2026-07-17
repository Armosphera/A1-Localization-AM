#!/usr/bin/env python3
"""Fetch the exact Odoo source archive named by the tracked provenance lock."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any

from validate_odoo_source_lock import DEFAULT_LOCK, OdooSourceLockError, _safe_relative


def _source_record(root: Path, lock_path: str) -> dict[str, Any]:
    try:
        lock = json.loads((root / lock_path).read_text(encoding="utf-8"))
        source = lock["corresponding_source"]
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise OdooSourceLockError("Odoo source lock cannot be loaded") from exc
    required = {"filename", "path", "url", "size", "sha1", "sha256"}
    if not isinstance(source, dict) or not required.issubset(source):
        raise OdooSourceLockError("Odoo source record is invalid")
    path = _safe_relative(source["path"], "corresponding_source.path")
    expected_url = f"https://nightly.odoo.com/19.0/nightly/deb/{source['filename']}"
    if path != f"vendor/source/{source['filename']}" or source["url"] != expected_url:
        raise OdooSourceLockError("Odoo source record is not on the approved official channel")
    return source


def verify_file(path: Path, size: int, sha256: str) -> None:
    try:
        actual_size = path.stat().st_size
    except OSError as exc:
        raise OdooSourceLockError(f"source archive is missing: {path}") from exc
    if actual_size != size:
        raise OdooSourceLockError(f"source archive size mismatch: {actual_size} != {size}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != sha256:
        raise OdooSourceLockError("source archive SHA-256 mismatch")


def fetch(root: Path, lock_path: str, *, check: bool = False) -> Path:
    root = root.resolve()
    source = _source_record(root, lock_path)
    destination = root / source["path"]
    try:
        verify_file(destination, source["size"], source["sha256"])
        return destination
    except OdooSourceLockError:
        if check:
            raise
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    request = urllib.request.Request(source["url"], headers={"User-Agent": "A1-Suite-source-fetch/1"})
    digest = hashlib.sha256()
    written = 0
    try:
        with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                written += len(chunk)
                if written > source["size"]:
                    raise OdooSourceLockError("source download exceeded its locked size")
                digest.update(chunk)
                output.write(chunk)
        if written != source["size"] or digest.hexdigest() != source["sha256"]:
            raise OdooSourceLockError("downloaded source archive does not match the lock")
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    verify_file(destination, source["size"], source["sha256"])
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--lock", default=DEFAULT_LOCK)
    parser.add_argument("--check", action="store_true", help="verify the local cache without network access")
    arguments = parser.parse_args(argv)
    try:
        path = fetch(arguments.root, arguments.lock, check=arguments.check)
    except (OdooSourceLockError, OSError, urllib.error.URLError) as exc:
        print(f"[A1] Odoo source fetch/check failed: {exc}", file=sys.stderr)
        return 1
    print(f"[A1] Exact Odoo source ready: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
