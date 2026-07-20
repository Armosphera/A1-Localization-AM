#!/usr/bin/env python3
"""Atomically install, inspect, and roll back validated A1 component bundles."""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import component_release as release  # noqa: E402
from validate_whatsapp_bridge import ValidationError as BridgeValidationError  # noqa: E402
from validate_whatsapp_bridge import validate as validate_bridge  # noqa: E402
from validate_whatsapp_linux import validate as validate_linux  # noqa: E402

STATE_NAME = "state.json"
AUDIT_NAME = "audit.jsonl"
LOCK_NAME = ".install.lock"
TRANSACTION_NAME = ".transaction.json"
CURRENT_NAME = "current"
RELEASES_NAME = "releases"
RELEASE_ID_RE = re.compile(r"[0-9A-Za-z][0-9A-Za-z._-]{0,127}\Z")
OPERATION_ID_RE = re.compile(r"[0-9a-f]{32}\Z")
HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")
STATE_KEYS = {
    "active_release_id",
    "component",
    "customer_activation_approved",
    "generation",
    "installed_releases",
    "last_operation_id",
    "previous_release_id",
    "production_runtime_enabled",
    "provider_enabled",
    "schema_version",
}
RELEASE_RECORD_KEYS = {
    "bundle_sha256",
    "candidate_build",
    "component_version",
    "installed_at",
    "release_id",
    "release_status",
    "source_manifest_sha256",
    "source_revision",
}
TRANSACTION_KEYS = {
    "action",
    "bundle_sha256",
    "created_at",
    "initial_generation",
    "operation_id",
    "phase",
    "previous_release_id",
    "target_release_id",
}
AUDIT_KEYS = {
    "action",
    "event_sha256",
    "operation_id",
    "previous_event_sha256",
    "previous_release_id",
    "release_id",
    "result",
    "sequence",
    "timestamp",
}
PHASES = {"prepared", "release_ready", "link_switched", "state_committed"}
ACTIONS = {"initialize", "install", "rollback", "recover_commit", "recover_rollback", "install_noop"}
RESULTS = {"committed", "no_change", "rolled_back"}


class ComponentInstallError(ValueError):
    """The install root, component bundle, transaction, or audit is unsafe."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ComponentInstallError(message)


def _timestamp_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _canonical_timestamp(value: object, *, label: str) -> str:
    try:
        parsed = release._canonical_timestamp(value, label=label)
    except release.ComponentReleaseError as exc:
        raise ComponentInstallError(str(exc)) from exc
    return parsed.isoformat().replace("+00:00", "Z")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _safe_existing_directory(path: Path, *, label: str, allowed_modes: set[int]) -> Path:
    candidate = path.expanduser().absolute()
    try:
        info = os.lstat(candidate)
    except OSError as exc:
        raise ComponentInstallError(f"{label} does not exist") from exc
    _require(
        stat.S_ISDIR(info.st_mode)
        and not stat.S_ISLNK(info.st_mode)
        and info.st_uid == os.getuid()
        and stat.S_IMODE(info.st_mode) in allowed_modes
        and candidate.resolve() == candidate,
        f"{label} must be an owner-controlled non-symlink directory",
    )
    return candidate


def _install_root(path: Path, *, create: bool) -> Path:
    candidate = path.expanduser().absolute()
    if not candidate.exists() and create:
        parent = _safe_existing_directory(
            candidate.parent,
            label="component install parent",
            allowed_modes={0o700, 0o750, 0o755},
        )
        try:
            os.mkdir(parent / candidate.name, 0o750)
        except OSError as exc:
            raise ComponentInstallError("component install root cannot be created") from exc
    root = _safe_existing_directory(
        candidate,
        label="component install root",
        allowed_modes={0o700, 0o750, 0o755},
    )
    releases = root / RELEASES_NAME
    if not releases.exists():
        _require(create, "component releases directory is missing")
        os.mkdir(releases, 0o750)
    _safe_existing_directory(
        releases,
        label="component releases directory",
        allowed_modes={0o700, 0o750, 0o755},
    )
    return root


def _read_regular(path: Path, *, label: str, maximum: int, mode: int | None = None) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ComponentInstallError(f"{label} cannot be read") from exc
    try:
        with os.fdopen(descriptor, "rb") as stream:
            before = os.fstat(stream.fileno())
            payload = stream.read(maximum + 1)
            after = os.fstat(stream.fileno())
    except OSError as exc:
        raise ComponentInstallError(f"{label} cannot be read") from exc
    actual_mode = stat.S_IMODE(after.st_mode)
    _require(
        stat.S_ISREG(after.st_mode)
        and after.st_uid == os.getuid()
        and (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
        == (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns)
        and len(payload) == after.st_size
        and len(payload) <= maximum
        and actual_mode in {0o600, 0o644, 0o755},
        f"{label} is unsafe, oversized, or changed while read",
    )
    if mode is not None:
        _require(actual_mode == mode, f"{label} mode must be {mode:04o}")
    return payload


def _fsync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _atomic_write(path: Path, payload: bytes, *, mode: int) -> None:
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(temporary, flags, mode)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
        _fsync_directory(path.parent)
    except OSError as exc:
        temporary.unlink(missing_ok=True)
        raise ComponentInstallError(f"cannot atomically write {path.name}") from exc


def _remove_regular(path: Path) -> None:
    if not path.exists() and not path.is_symlink():
        return
    info = os.lstat(path)
    _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode), f"unsafe control file: {path.name}")
    path.unlink()
    _fsync_directory(path.parent)


@contextmanager
def _exclusive_lock(root: Path) -> Iterator[None]:
    path = root / LOCK_NAME
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags, 0o600)
    except OSError as exc:
        raise ComponentInstallError("component install lock cannot be opened") from exc
    try:
        info = os.fstat(descriptor)
        _require(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o600,
            "component install lock is unsafe",
        )
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ComponentInstallError("another component install operation is active") from exc
        yield
    finally:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)


def _empty_state(component: str) -> dict[str, Any]:
    return {
        "active_release_id": None,
        "component": component,
        "customer_activation_approved": False,
        "generation": 0,
        "installed_releases": [],
        "last_operation_id": None,
        "previous_release_id": None,
        "production_runtime_enabled": False,
        "provider_enabled": False,
        "schema_version": 1,
    }


def _release_id(value: object, *, label: str) -> str:
    _require(isinstance(value, str) and RELEASE_ID_RE.fullmatch(value), f"{label} is invalid")
    return value


def _validate_release_record(record: object) -> dict[str, Any]:
    _require(isinstance(record, dict) and set(record) == RELEASE_RECORD_KEYS, "installed release record fields drifted")
    _release_id(record["release_id"], label="installed release ID")
    for field in ("bundle_sha256", "source_manifest_sha256"):
        _require(isinstance(record[field], str) and HEX64_RE.fullmatch(record[field]), f"installed {field} is invalid")
    _require(
        isinstance(record["component_version"], str)
        and release.VERSION_RE.fullmatch(record["component_version"])
        and isinstance(record["source_revision"], str)
        and release.REVISION_RE.fullmatch(record["source_revision"])
        and isinstance(record["candidate_build"], bool)
        and record["release_status"] in {"signed_provider_disabled_release", "unsigned_candidate"}
        and record["candidate_build"] is (record["release_status"] == "unsigned_candidate"),
        "installed release state is invalid",
    )
    _canonical_timestamp(record["installed_at"], label="installed_at")
    return record


def _validate_state(value: object, *, component: str) -> dict[str, Any]:
    _require(isinstance(value, dict) and set(value) == STATE_KEYS, "component install state fields drifted")
    _require(
        value["schema_version"] == 1
        and value["component"] == component
        and type(value["generation"]) is int
        and value["generation"] >= 0
        and value["provider_enabled"] is False
        and value["production_runtime_enabled"] is False
        and value["customer_activation_approved"] is False
        and (value["last_operation_id"] is None or OPERATION_ID_RE.fullmatch(value["last_operation_id"])),
        "component install state identity or activation boundary differs",
    )
    records = value["installed_releases"]
    _require(isinstance(records, list), "installed releases must be a list")
    for record in records:
        _validate_release_record(record)
    ids = [record["release_id"] for record in records]
    _require(ids == sorted(ids) and len(ids) == len(set(ids)), "installed release IDs must be unique and sorted")
    for field in ("active_release_id", "previous_release_id"):
        if value[field] is not None:
            _release_id(value[field], label=field)
            _require(value[field] in ids, f"{field} is not installed")
    _require(
        (value["active_release_id"] is None and value["previous_release_id"] is None)
        or (
            value["active_release_id"] is not None
            and value["active_release_id"] != value["previous_release_id"]
        ),
        "active and previous releases must differ except in an empty state",
    )
    return value


def _read_state(root: Path, component: str) -> dict[str, Any]:
    path = root / STATE_NAME
    if not path.exists() and not path.is_symlink():
        return _empty_state(component)
    payload = _read_regular(path, label="component install state", maximum=1024 * 1024, mode=0o600)
    try:
        value = release.strict_json_bytes(payload, label="component install state")
    except release.ComponentReleaseError as exc:
        raise ComponentInstallError(str(exc)) from exc
    return _validate_state(value, component=component)


def _write_state(root: Path, state: Mapping[str, Any], *, component: str) -> None:
    value = _validate_state(dict(state), component=component)
    _atomic_write(root / STATE_NAME, release.canonical_json(value), mode=0o600)


def _validate_transaction(value: object) -> dict[str, Any]:
    _require(isinstance(value, dict) and set(value) == TRANSACTION_KEYS, "component transaction fields drifted")
    _require(
        value["action"] in {"install", "rollback"}
        and value["phase"] in PHASES
        and isinstance(value["operation_id"], str)
        and OPERATION_ID_RE.fullmatch(value["operation_id"])
        and type(value["initial_generation"]) is int
        and value["initial_generation"] >= 0
        and isinstance(value["bundle_sha256"], str)
        and HEX64_RE.fullmatch(value["bundle_sha256"]),
        "component transaction identity is invalid",
    )
    _release_id(value["target_release_id"], label="transaction target release")
    if value["previous_release_id"] is not None:
        _release_id(value["previous_release_id"], label="transaction previous release")
    _canonical_timestamp(value["created_at"], label="transaction created_at")
    return value


def _read_transaction(root: Path) -> dict[str, Any] | None:
    path = root / TRANSACTION_NAME
    if not path.exists() and not path.is_symlink():
        return None
    payload = _read_regular(path, label="component transaction", maximum=128 * 1024, mode=0o600)
    try:
        value = release.strict_json_bytes(payload, label="component transaction")
    except release.ComponentReleaseError as exc:
        raise ComponentInstallError(str(exc)) from exc
    return _validate_transaction(value)


def _write_transaction(root: Path, transaction: Mapping[str, Any]) -> None:
    value = _validate_transaction(dict(transaction))
    _atomic_write(root / TRANSACTION_NAME, release.canonical_json(value), mode=0o600)


def _audit_records(root: Path) -> list[dict[str, Any]]:
    path = root / AUDIT_NAME
    if not path.exists() and not path.is_symlink():
        return []
    payload = _read_regular(path, label="component install audit", maximum=8 * 1024 * 1024, mode=0o600)
    records: list[dict[str, Any]] = []
    previous = "0" * 64
    for index, line in enumerate(payload.splitlines(keepends=True), start=1):
        try:
            record = release.strict_json_bytes(line, label=f"component audit event {index}")
        except release.ComponentReleaseError as exc:
            raise ComponentInstallError(str(exc)) from exc
        _require(set(record) == AUDIT_KEYS, "component audit fields drifted")
        event_hash = record["event_sha256"]
        unsigned = {key: value for key, value in record.items() if key != "event_sha256"}
        _require(
            record["sequence"] == index
            and record["action"] in ACTIONS
            and record["result"] in RESULTS
            and isinstance(record["operation_id"], str)
            and OPERATION_ID_RE.fullmatch(record["operation_id"])
            and record["previous_event_sha256"] == previous
            and isinstance(event_hash, str)
            and HEX64_RE.fullmatch(event_hash)
            and event_hash == _sha256(release.canonical_json(unsigned)),
            "component audit chain is invalid",
        )
        _release_id(record["release_id"], label="audit release ID")
        if record["previous_release_id"] is not None:
            _release_id(record["previous_release_id"], label="audit previous release ID")
        _canonical_timestamp(record["timestamp"], label="audit timestamp")
        records.append(record)
        previous = event_hash
    return records


def _append_audit(
    root: Path,
    *,
    action: str,
    operation_id: str,
    release_id: str,
    previous_release_id: str | None,
    result: str,
) -> dict[str, Any]:
    records = _audit_records(root)
    if any(record["operation_id"] == operation_id and record["action"] == action for record in records):
        return next(record for record in records if record["operation_id"] == operation_id and record["action"] == action)
    unsigned = {
        "action": action,
        "operation_id": operation_id,
        "previous_event_sha256": records[-1]["event_sha256"] if records else "0" * 64,
        "previous_release_id": previous_release_id,
        "release_id": release_id,
        "result": result,
        "sequence": len(records) + 1,
        "timestamp": _timestamp_now(),
    }
    record = {**unsigned, "event_sha256": _sha256(release.canonical_json(unsigned))}
    payload = release.canonical_json(record)
    path = root / AUDIT_NAME
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags, 0o600)
        try:
            info = os.fstat(descriptor)
            _require(
                stat.S_ISREG(info.st_mode)
                and info.st_uid == os.getuid()
                and stat.S_IMODE(info.st_mode) == 0o600,
                "component audit file is unsafe",
            )
            with os.fdopen(descriptor, "ab") as stream:
                descriptor = -1
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        finally:
            if descriptor >= 0:
                os.close(descriptor)
        _fsync_directory(root)
    except OSError as exc:
        raise ComponentInstallError("component audit cannot be appended") from exc
    _audit_records(root)
    return record


def _current_release(root: Path) -> str | None:
    current = root / CURRENT_NAME
    if not current.exists() and not current.is_symlink():
        return None
    info = os.lstat(current)
    _require(stat.S_ISLNK(info.st_mode), "component current pointer is not a symlink")
    target = os.readlink(current)
    match = re.fullmatch(rf"{RELEASES_NAME}/([0-9A-Za-z][0-9A-Za-z._-]{{0,127}})", target)
    _require(match is not None, "component current pointer target is invalid")
    release_id = match.group(1)
    target_path = root / RELEASES_NAME / release_id
    _safe_existing_directory(
        target_path,
        label="active component release",
        allowed_modes={0o700, 0o750, 0o755},
    )
    return release_id


def _switch_current(root: Path, release_id: str | None) -> None:
    current = root / CURRENT_NAME
    temporary = root / f".{CURRENT_NAME}.{uuid.uuid4().hex}.tmp"
    if release_id is None:
        if current.exists() or current.is_symlink():
            _require(stat.S_ISLNK(os.lstat(current).st_mode), "component current pointer is unsafe")
            current.unlink()
            _fsync_directory(root)
        return
    _release_id(release_id, label="current release ID")
    target = root / RELEASES_NAME / release_id
    _safe_existing_directory(target, label="component release target", allowed_modes={0o700, 0o750, 0o755})
    try:
        os.symlink(f"{RELEASES_NAME}/{release_id}", temporary)
        os.replace(temporary, current)
        _fsync_directory(root)
    except OSError as exc:
        temporary.unlink(missing_ok=True)
        raise ComponentInstallError("component current pointer cannot be switched") from exc


def _release_record_map(state: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {record["release_id"]: record for record in state["installed_releases"]}


def _installed_payloads(release_root: Path, *, maximum_file_bytes: int) -> dict[PurePosixPath, tuple[bytes, int]]:
    payloads: dict[PurePosixPath, tuple[bytes, int]] = {}
    pending = [release_root]
    while pending:
        directory = pending.pop()
        try:
            entries = sorted(os.scandir(directory), key=lambda item: item.name)
        except OSError as exc:
            raise ComponentInstallError("installed component release cannot be inventoried") from exc
        for entry in entries:
            path = Path(entry.path)
            relative = PurePosixPath(path.relative_to(release_root).as_posix())
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError as exc:
                raise ComponentInstallError(f"installed component path cannot be inspected: {relative}") from exc
            if stat.S_ISDIR(info.st_mode):
                _require(
                    info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) in {0o700, 0o750, 0o755},
                    f"installed component directory is unsafe: {relative}",
                )
                pending.append(path)
                continue
            _require(stat.S_ISREG(info.st_mode), f"installed component path is not a regular file: {relative}")
            file_mode = stat.S_IMODE(info.st_mode)
            payloads[relative] = (
                _read_regular(
                    path,
                    label=f"installed component file {relative}",
                    maximum=maximum_file_bytes,
                    mode=file_mode,
                ),
                file_mode,
            )
    return payloads


def _validate_installed_release(root: Path, record: Mapping[str, Any], *, maximum_file_bytes: int) -> None:
    release_id = record["release_id"]
    release_root = root / RELEASES_NAME / release_id
    _safe_existing_directory(release_root, label="installed component release", allowed_modes={0o700, 0o750, 0o755})
    payloads = _installed_payloads(release_root, maximum_file_bytes=maximum_file_bytes)
    _require(
        release.MANIFEST_PATH in payloads and release.CHECKSUM_PATH in payloads,
        f"installed component metadata is incomplete: {release_id}",
    )
    manifest_payload, manifest_mode = payloads[release.MANIFEST_PATH]
    try:
        manifest = release.strict_json_bytes(manifest_payload, label="installed component manifest")
    except release.ComponentReleaseError as exc:
        raise ComponentInstallError(str(exc)) from exc
    _require(
        set(manifest) == release.MANIFEST_KEYS
        and manifest.get("component") == "a1_whatsapp_bridge"
        and manifest.get("component_version") == record["component_version"]
        and manifest.get("source_manifest_sha256") == record["source_manifest_sha256"]
        and manifest.get("source_revision") == record["source_revision"]
        and manifest.get("candidate_build") is record["candidate_build"]
        and manifest.get("release_status") == record["release_status"]
        and manifest.get("provider_enabled") is False
        and manifest.get("production_runtime_enabled") is False
        and manifest.get("customer_activation_approved") is False,
        f"installed component release differs: {release_id}",
    )
    try:
        records = release._payload_record_map(manifest)
    except release.ComponentReleaseError as exc:
        raise ComponentInstallError(str(exc)) from exc
    expected_paths = set(records) | {release.MANIFEST_PATH, release.CHECKSUM_PATH}
    _require(set(payloads) == expected_paths, f"installed component file inventory differs: {release_id}")
    for path, payload_record in records.items():
        payload, mode = payloads[path]
        _require(
            len(payload) == payload_record["size"]
            and _sha256(payload) == payload_record["sha256"]
            and mode == int(payload_record["mode"], 8),
            f"installed component payload differs: {path}",
        )
    checksum_payload, checksum_mode = payloads[release.CHECKSUM_PATH]
    expected_checksums = "".join(
        f"{_sha256(payload)}  {path.as_posix()}\n"
        for path, (payload, _mode) in sorted(
            {**{path: payloads[path] for path in records}, release.MANIFEST_PATH: (manifest_payload, manifest_mode)}.items(),
            key=lambda item: item[0].as_posix(),
        )
    ).encode("utf-8")
    _require(
        manifest_mode == 0o644 and checksum_mode == 0o644 and checksum_payload == expected_checksums,
        f"installed component checksum manifest differs: {release_id}",
    )


def _offline_health(release_root: Path) -> None:
    source_root = release_root / "source"
    try:
        bridge = validate_bridge(source_root)
    except (BridgeValidationError, OSError, ValueError) as exc:
        raise ComponentInstallError("installed component bridge validation failed") from exc
    linux_problems = validate_linux(source_root)
    _require(
        bridge.get("provider_enabled") is False
        and bridge.get("production_enabled") is False
        and not linux_problems,
        "installed component offline health validation failed",
    )


def _transaction(
    *,
    action: str,
    operation_id: str,
    target: str,
    previous: str | None,
    generation: int,
    bundle_sha256: str,
) -> dict[str, Any]:
    return {
        "action": action,
        "bundle_sha256": bundle_sha256,
        "created_at": _timestamp_now(),
        "initial_generation": generation,
        "operation_id": operation_id,
        "phase": "prepared",
        "previous_release_id": previous,
        "target_release_id": target,
    }


def _advance_transaction(root: Path, transaction: dict[str, Any], phase: str) -> None:
    _require(phase in PHASES, "component transaction phase is invalid")
    transaction["phase"] = phase
    _write_transaction(root, transaction)


def _recover_locked(root: Path, policy: Mapping[str, Any]) -> dict[str, Any] | None:
    transaction = _read_transaction(root)
    if transaction is None:
        return None
    component = policy["component"]
    state = _read_state(root, component)
    operation_id = transaction["operation_id"]
    target = transaction["target_release_id"]
    previous = transaction["previous_release_id"]
    target_path = root / RELEASES_NAME / target
    staging = root / RELEASES_NAME / f".staging-{operation_id}"
    committed = (
        transaction["phase"] in {"link_switched", "state_committed"}
        and state["generation"] == transaction["initial_generation"] + 1
        and state["active_release_id"] == target
        and state["last_operation_id"] == operation_id
    )
    if committed:
        target_record = _release_record_map(state).get(target)
        _require(target_record is not None, "committed component transaction target is missing from state")
        _validate_installed_release(
            root,
            target_record,
            maximum_file_bytes=policy["maximum_file_bytes"],
        )
        _offline_health(target_path)
        _switch_current(root, target)
        _append_audit(
            root,
            action="recover_commit",
            operation_id=operation_id,
            release_id=target,
            previous_release_id=previous,
            result="committed",
        )
        result = "committed"
    else:
        _require(
            state["generation"] == transaction["initial_generation"]
            and state["active_release_id"] == previous,
            "component transaction and state cannot be safely reconciled",
        )
        _switch_current(root, previous)
        installed = _release_record_map(state)
        if target_path.exists() and target not in installed:
            _safe_existing_directory(target_path, label="uncommitted component release", allowed_modes={0o700, 0o750, 0o755})
            shutil.rmtree(target_path)
        if staging.exists():
            _safe_existing_directory(staging, label="component staging release", allowed_modes={0o700, 0o750, 0o755})
            shutil.rmtree(staging)
        _fsync_directory(root / RELEASES_NAME)
        audit_release = previous or target
        _append_audit(
            root,
            action="recover_rollback",
            operation_id=operation_id,
            release_id=audit_release,
            previous_release_id=target,
            result="rolled_back",
        )
        result = "rolled_back"
    _remove_regular(root / TRANSACTION_NAME)
    return {
        "operation_id": operation_id,
        "provider_enabled": False,
        "result": result,
        "status": "PASS_COMPONENT_INSTALL_RECOVERY",
    }


def initialize(install_root: Path, *, source_root: Path = ROOT) -> dict[str, Any]:
    policy, _raw, _digest = release._read_policy(source_root.resolve())
    root = _install_root(install_root, create=True)
    with _exclusive_lock(root):
        _recover_locked(root, policy)
        state_path = root / STATE_NAME
        created = not state_path.exists()
        state = _read_state(root, policy["component"])
        if created:
            _write_state(root, state, component=policy["component"])
            operation_id = uuid.uuid4().hex
            _append_audit(
                root,
                action="initialize",
                operation_id=operation_id,
                release_id="uninitialized",
                previous_release_id=None,
                result="committed",
            )
        else:
            audits = _audit_records(root)
            _require(audits and audits[0]["action"] == "initialize", "component initialization audit is missing")
    return {
        "component": policy["component"],
        "created": created,
        "install_root": str(root),
        "provider_enabled": False,
        "status": "PASS_COMPONENT_INSTALL_INITIALIZE",
    }


def install_bundle(
    bundle: Path,
    install_root: Path,
    *,
    source_root: Path = ROOT,
    allow_unsigned_candidate: bool = False,
    acknowledge_provider_disabled: bool = False,
    fault_injector: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    source_root = source_root.resolve()
    policy, _raw, _digest = release._read_policy(source_root)
    root = _install_root(install_root, create=False)
    default_root = Path(policy["installation"]["default_root"])
    _require(acknowledge_provider_disabled, "provider-disabled installation acknowledgement is required")
    _require(
        not allow_unsigned_candidate or root != default_root,
        "unsigned candidates are forbidden at the production component root",
    )
    try:
        manifest, files, modes, bundle_sha256 = release._read_archive(
            bundle,
            policy_path=release.DEFAULT_POLICY,
            root=source_root,
            require_signed_release=not allow_unsigned_candidate,
        )
    except release.ComponentReleaseError as exc:
        raise ComponentInstallError(str(exc)) from exc
    release_id = (
        f"{manifest['component_version']}-{manifest['source_manifest_sha256'][:12]}-{bundle_sha256[:12]}"
    )
    _release_id(release_id, label="component release ID")
    record = {
        "bundle_sha256": bundle_sha256,
        "candidate_build": manifest["candidate_build"],
        "component_version": manifest["component_version"],
        "installed_at": _timestamp_now(),
        "release_id": release_id,
        "release_status": manifest["release_status"],
        "source_manifest_sha256": manifest["source_manifest_sha256"],
        "source_revision": manifest["source_revision"],
    }
    _validate_release_record(record)
    with _exclusive_lock(root):
        _recover_locked(root, policy)
        state = _read_state(root, policy["component"])
        installed = _release_record_map(state)
        if release_id in installed:
            _require(installed[release_id]["bundle_sha256"] == bundle_sha256, "installed release identity collision")
            _validate_installed_release(
                root,
                installed[release_id],
                maximum_file_bytes=policy["maximum_file_bytes"],
            )
            _offline_health(root / RELEASES_NAME / release_id)
            _require(
                state["active_release_id"] == release_id,
                "component release is installed but inactive; use explicit rollback",
            )
            operation_id = uuid.uuid4().hex
            _append_audit(
                root,
                action="install_noop",
                operation_id=operation_id,
                release_id=release_id,
                previous_release_id=state["previous_release_id"],
                result="no_change",
            )
            return {
                "active_release_id": release_id,
                "changed": False,
                "component_distribution_ready": not record["candidate_build"],
                "provider_enabled": False,
                "status": "PASS_COMPONENT_INSTALL_IDEMPOTENT",
            }
        _require(
            len(installed) < policy["installation"]["maximum_installed_releases"],
            "component release retention limit reached; explicit archival review is required",
        )
        operation_id = uuid.uuid4().hex
        transaction = _transaction(
            action="install",
            operation_id=operation_id,
            target=release_id,
            previous=state["active_release_id"],
            generation=state["generation"],
            bundle_sha256=bundle_sha256,
        )
        _write_transaction(root, transaction)
        staging = root / RELEASES_NAME / f".staging-{operation_id}"
        target = root / RELEASES_NAME / release_id
        _require(not target.exists() and not target.is_symlink(), "component release target already exists")
        try:
            release._restore_payloads(staging, files=files, modes=modes)
            _offline_health(staging)
            if fault_injector:
                fault_injector("prepared")
            staging.replace(target)
            _fsync_directory(root / RELEASES_NAME)
            _validate_installed_release(root, record, maximum_file_bytes=policy["maximum_file_bytes"])
            _advance_transaction(root, transaction, "release_ready")
            if fault_injector:
                fault_injector("release_ready")
            _switch_current(root, release_id)
            _advance_transaction(root, transaction, "link_switched")
            if fault_injector:
                fault_injector("link_switched")
            new_records = [*state["installed_releases"], record]
            new_records.sort(key=lambda item: item["release_id"])
            new_state = {
                **state,
                "active_release_id": release_id,
                "generation": state["generation"] + 1,
                "installed_releases": new_records,
                "last_operation_id": operation_id,
                "previous_release_id": state["active_release_id"],
            }
            _write_state(root, new_state, component=policy["component"])
            if fault_injector:
                fault_injector("state_written")
            _advance_transaction(root, transaction, "state_committed")
            if fault_injector:
                fault_injector("state_committed")
            _append_audit(
                root,
                action="install",
                operation_id=operation_id,
                release_id=release_id,
                previous_release_id=state["active_release_id"],
                result="committed",
            )
            _remove_regular(root / TRANSACTION_NAME)
        except Exception:
            _recover_locked(root, policy)
            raise
    return {
        "active_release_id": release_id,
        "changed": True,
        "component_distribution_ready": not record["candidate_build"],
        "customer_activation_approved": False,
        "provider_enabled": False,
        "status": "PASS_COMPONENT_INSTALL",
    }


def rollback(
    install_root: Path,
    *,
    source_root: Path = ROOT,
    target_release_id: str | None = None,
    allow_unsigned_candidate: bool = False,
    acknowledge_provider_disabled: bool = False,
    fault_injector: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    source_root = source_root.resolve()
    policy, _raw, _digest = release._read_policy(source_root)
    root = _install_root(install_root, create=False)
    _require(acknowledge_provider_disabled, "provider-disabled rollback acknowledgement is required")
    with _exclusive_lock(root):
        _recover_locked(root, policy)
        state = _read_state(root, policy["component"])
        target_id = target_release_id or state["previous_release_id"]
        _require(target_id is not None, "no previous component release is available")
        target_id = _release_id(target_id, label="rollback release ID")
        installed = _release_record_map(state)
        _require(target_id in installed, "rollback release is not installed")
        _require(target_id != state["active_release_id"], "rollback target is already active")
        target_record = installed[target_id]
        _require(
            allow_unsigned_candidate or not target_record["candidate_build"],
            "rollback to an unsigned candidate requires explicit development approval",
        )
        _validate_installed_release(root, target_record, maximum_file_bytes=policy["maximum_file_bytes"])
        _offline_health(root / RELEASES_NAME / target_id)
        operation_id = uuid.uuid4().hex
        transaction = _transaction(
            action="rollback",
            operation_id=operation_id,
            target=target_id,
            previous=state["active_release_id"],
            generation=state["generation"],
            bundle_sha256=target_record["bundle_sha256"],
        )
        _write_transaction(root, transaction)
        try:
            _advance_transaction(root, transaction, "release_ready")
            _switch_current(root, target_id)
            _advance_transaction(root, transaction, "link_switched")
            if fault_injector:
                fault_injector("link_switched")
            new_state = {
                **state,
                "active_release_id": target_id,
                "generation": state["generation"] + 1,
                "last_operation_id": operation_id,
                "previous_release_id": state["active_release_id"],
            }
            _write_state(root, new_state, component=policy["component"])
            if fault_injector:
                fault_injector("state_written")
            _advance_transaction(root, transaction, "state_committed")
            if fault_injector:
                fault_injector("state_committed")
            _append_audit(
                root,
                action="rollback",
                operation_id=operation_id,
                release_id=target_id,
                previous_release_id=state["active_release_id"],
                result="committed",
            )
            _remove_regular(root / TRANSACTION_NAME)
        except Exception:
            _recover_locked(root, policy)
            raise
    return {
        "active_release_id": target_id,
        "component_distribution_ready": not target_record["candidate_build"],
        "customer_activation_approved": False,
        "provider_enabled": False,
        "status": "PASS_COMPONENT_ROLLBACK",
    }


def status(install_root: Path, *, source_root: Path = ROOT) -> dict[str, Any]:
    source_root = source_root.resolve()
    policy, _raw, policy_sha256 = release._read_policy(source_root)
    root = _install_root(install_root, create=False)
    with _exclusive_lock(root):
        recovery = _recover_locked(root, policy)
        state = _read_state(root, policy["component"])
        current = _current_release(root)
        _require(current == state["active_release_id"], "component current pointer and state differ")
        records = _release_record_map(state)
        for record in records.values():
            _validate_installed_release(root, record, maximum_file_bytes=policy["maximum_file_bytes"])
        release_entries = []
        for path in sorted((root / RELEASES_NAME).iterdir()):
            _require(not path.is_symlink() and path.is_dir(), f"unexpected component release entry: {path.name}")
            _release_id(path.name, label="component release directory")
            release_entries.append(path.name)
        _require(release_entries == sorted(records), "component release directories and state differ")
        audits = _audit_records(root)
        _require(audits and audits[0]["action"] == "initialize", "component initialization audit is missing")
        if state["last_operation_id"] is not None:
            _require(
                any(record["operation_id"] == state["last_operation_id"] for record in audits),
                "component state operation is missing from audit",
            )
    active = records.get(state["active_release_id"]) if state["active_release_id"] else None
    return {
        "active_candidate": active["candidate_build"] if active else None,
        "active_release_id": state["active_release_id"],
        "audit_events": len(audits),
        "component": policy["component"],
        "component_distribution_ready": bool(active and not active["candidate_build"]),
        "customer_activation_approved": False,
        "generation": state["generation"],
        "installed_release_count": len(records),
        "policy_sha256": policy_sha256,
        "production_runtime_enabled": False,
        "provider_enabled": False,
        "recovery_performed": recovery is not None,
        "status": "PASS_COMPONENT_INSTALL_STATUS",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--install-root", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("initialize")
    commands.add_parser("status")
    install = commands.add_parser("install")
    install.add_argument("bundle", type=Path)
    install.add_argument("--allow-unsigned-candidate", action="store_true")
    install.add_argument("--acknowledge-provider-disabled", action="store_true")
    rollback_command = commands.add_parser("rollback")
    rollback_command.add_argument("--to", dest="target_release_id")
    rollback_command.add_argument("--allow-unsigned-candidate", action="store_true")
    rollback_command.add_argument("--acknowledge-provider-disabled", action="store_true")
    args = parser.parse_args(argv)
    try:
        policy, _raw, _digest = release._read_policy(args.source_root.resolve())
        install_root = args.install_root or Path(policy["installation"]["default_root"])
        if args.command == "initialize":
            result = initialize(install_root, source_root=args.source_root)
        elif args.command == "status":
            result = status(install_root, source_root=args.source_root)
        elif args.command == "install":
            result = install_bundle(
                args.bundle,
                install_root,
                source_root=args.source_root,
                allow_unsigned_candidate=args.allow_unsigned_candidate,
                acknowledge_provider_disabled=args.acknowledge_provider_disabled,
            )
        else:
            result = rollback(
                install_root,
                source_root=args.source_root,
                target_release_id=args.target_release_id,
                allow_unsigned_candidate=args.allow_unsigned_candidate,
                acknowledge_provider_disabled=args.acknowledge_provider_disabled,
            )
    except (ComponentInstallError, release.ComponentReleaseError, OSError, ValueError) as exc:
        print(f"[A1 component install] FAIL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
