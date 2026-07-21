#!/usr/bin/env python3
"""Resume, verify, and atomically publish the exact public ATE-2 snapshot."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag.engine.ate2_semantic_retrieval import load_ate2_lock, verify_model_snapshot  # noqa: E402

LOCK_PATH = ROOT / "data/governance/ate2_legal_semantic_lock_v1.json"
CHUNK_BYTES = 8 * 1024 * 1024
MAX_ATTEMPTS = 5
ALLOWED_REDIRECT_SUFFIXES = ("huggingface.co", "hf.co", "xethub.hf.co")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_directory(path: Path, *, create: bool) -> None:
    if create:
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.chmod(0o700)
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) & 0o077:
        raise RuntimeError(f"unsafe ATE-2 staging directory: {path}")
    if path.resolve(strict=True) != path:
        raise RuntimeError(f"ATE-2 staging directory is not canonical: {path}")


def _download_url(model_id: str, revision: str, relative: str) -> str:
    model = urllib.parse.quote(model_id, safe="/")
    path = urllib.parse.quote(relative, safe="/")
    return f"https://huggingface.co/{model}/resolve/{revision}/{path}?download=true"


def _validate_response_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or not any(host == suffix or host.endswith(f".{suffix}") for suffix in ALLOWED_REDIRECT_SUFFIXES):
        raise RuntimeError("ATE-2 download redirected outside the approved public model hosts")


def _validated_existing(path: Path, expected: dict[str, Any]) -> bool:
    if not path.exists() and not path.is_symlink():
        return False
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) & 0o022:
        raise RuntimeError(f"unsafe existing ATE-2 file: {path.name}")
    if info.st_size != expected["size"] or _sha256_file(path) != expected["sha256"]:
        raise RuntimeError(f"existing ATE-2 file differs: {path.name}")
    return True


def _download_one(url: str, target: Path, expected: dict[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    target.parent.chmod(0o700)
    if _validated_existing(target, expected):
        return
    partial = target.with_name(f".{target.name}.part")
    if partial.exists() or partial.is_symlink():
        info = os.lstat(partial)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) & 0o077:
            raise RuntimeError(f"unsafe ATE-2 partial file: {partial.name}")
        if info.st_size > expected["size"]:
            raise RuntimeError(f"oversized ATE-2 partial file: {partial.name}")
    failures: list[str] = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        offset = partial.stat().st_size if partial.exists() else 0
        headers = {"Accept-Encoding": "identity", "User-Agent": "A1-Suite-ATE2-Fetch/1.0"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                _validate_response_url(response.geturl())
                status = getattr(response, "status", response.getcode())
                if offset and status != 206:
                    partial.unlink(missing_ok=True)
                    raise RuntimeError("ATE-2 server did not honor the resumable range request")
                if not offset and status != 200:
                    raise RuntimeError(f"unexpected ATE-2 download status: {status}")
                mode = "ab" if offset else "xb"
                with partial.open(mode) as handle:
                    os.chmod(partial, 0o600)
                    size = offset
                    while True:
                        chunk = response.read(CHUNK_BYTES)
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > expected["size"]:
                            raise RuntimeError("ATE-2 download exceeds its locked size")
                        handle.write(chunk)
                    handle.flush()
                    os.fsync(handle.fileno())
            if partial.stat().st_size != expected["size"]:
                raise RuntimeError("ATE-2 download ended before its locked size")
            if _sha256_file(partial) != expected["sha256"]:
                partial.unlink(missing_ok=True)
                raise RuntimeError("ATE-2 download hash differs from the lock")
            os.chmod(partial, 0o444)
            os.replace(partial, target)
            return
        except (OSError, RuntimeError, urllib.error.URLError) as exc:
            failures.append(str(exc))
            if attempt == MAX_ATTEMPTS:
                break
            time.sleep(min(2 ** (attempt - 1), 8))
    raise RuntimeError(f"ATE-2 file could not be fetched after {MAX_ATTEMPTS} attempts: {failures[-1]}")


def _validate_staging_inventory(staging: Path, expected: set[str]) -> None:
    allowed = expected | {
        str(Path(relative).with_name(f".{Path(relative).name}.part")) for relative in expected
    }
    actual = {
        candidate.relative_to(staging).as_posix()
        for candidate in staging.rglob("*")
        if not candidate.is_dir()
    }
    unexpected = actual - allowed
    if unexpected:
        raise RuntimeError(f"ATE-2 staging contains unexpected files: {sorted(unexpected)}")


def _freeze_snapshot(path: Path) -> None:
    for candidate in sorted(path.rglob("*"), reverse=True):
        os.chmod(candidate, 0o555 if candidate.is_dir() else 0o444)
    os.chmod(path, 0o555)


def materialize(destination: Path) -> dict[str, Any]:
    destination = destination.expanduser()
    if not destination.is_absolute():
        raise RuntimeError("ATE-2 destination must be absolute")
    lock, lock_sha256 = load_ate2_lock(LOCK_PATH)
    if destination.exists() or destination.is_symlink():
        tree_sha256 = verify_model_snapshot(destination, lock)
        return {
            "destination": str(destination),
            "downloaded": False,
            "model_lock_sha256": lock_sha256,
            "model_snapshot_tree_sha256": tree_sha256,
            "status": "PASS_EXACT_ATE2_SNAPSHOT_PRESENT",
        }
    parent = destination.parent
    _safe_directory(parent, create=True)
    staging = parent / f".{destination.name}.download-{lock['model']['revision']}"
    _safe_directory(staging, create=True)
    expected_files = {item["path"]: item for item in lock["model"]["snapshot_files"]}
    _validate_staging_inventory(staging, set(expected_files))
    for relative, expected in expected_files.items():
        _download_one(
            _download_url(lock["model"]["model_id"], lock["model"]["revision"], relative),
            staging / relative,
            expected,
        )
    tree_sha256 = verify_model_snapshot(staging, lock)
    _freeze_snapshot(staging)
    try:
        os.rename(staging, destination)
    except OSError as exc:
        raise RuntimeError("ATE-2 snapshot could not be atomically published") from exc
    directory_fd = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)
    verify_model_snapshot(destination, lock)
    return {
        "destination": str(destination),
        "downloaded": True,
        "model_lock_sha256": lock_sha256,
        "model_snapshot_tree_sha256": tree_sha256,
        "status": "PASS_EXACT_ATE2_SNAPSHOT_MATERIALIZED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, required=True)
    arguments = parser.parse_args()
    try:
        result = materialize(arguments.destination)
    except (OSError, RuntimeError, ValueError) as exc:
        raise SystemExit(f"FAIL: {exc}") from exc
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
