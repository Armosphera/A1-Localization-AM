"""Owner-only state and pseudonymous audit primitives for Telegram."""

from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import hashlib
import hmac
import json
import os
import secrets
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MAX_STATE_BYTES = 64 * 1024 * 1024
MAX_SECRET_BYTES = 16 * 1024
SHA256_LENGTH = 64


class SecureStateError(RuntimeError):
    """A local Telegram state or secret path is unsafe or malformed."""


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise SecureStateError("Telegram JSON contains a duplicate object key")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise SecureStateError(f"Telegram JSON contains unsupported constant {value}")


def strict_json_loads(payload: bytes | str, *, label: str) -> Any:
    try:
        text = payload.decode("utf-8") if isinstance(payload, bytes) else payload
        return json.loads(
            text,
            object_pairs_hook=_strict_object,
            parse_constant=_reject_constant,
        )
    except SecureStateError:
        raise
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise SecureStateError(f"{label} is not strict UTF-8 JSON") from exc


def canonical_json(value: Any) -> bytes:
    try:
        return (
            json.dumps(
                value,
                ensure_ascii=False,
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            + "\n"
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise SecureStateError("Telegram state is not canonical JSON data") from exc


def _absolute(path: Path, *, label: str) -> Path:
    expanded = Path(path).expanduser()
    if not expanded.is_absolute():
        raise SecureStateError(f"{label} must use an absolute path")
    return Path(os.path.abspath(str(expanded)))


def ensure_owner_directory(path: Path, *, label: str = "Telegram state directory") -> Path:
    candidate = _absolute(path, label=label)
    if not candidate.exists():
        try:
            candidate.mkdir(mode=0o700)
        except OSError as exc:
            raise SecureStateError(f"{label} cannot be created") from exc
    try:
        metadata = os.lstat(candidate)
    except OSError as exc:
        raise SecureStateError(f"{label} cannot be inspected") from exc
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or stat.S_ISLNK(metadata.st_mode)
        or metadata.st_uid not in {0, os.geteuid()}
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise SecureStateError(f"{label} must be an owner-only mode 0700 directory")
    return candidate


def read_owner_file(
    path: Path,
    *,
    label: str,
    maximum: int,
    allow_empty: bool = False,
    allowed_modes: frozenset[int] = frozenset({0o600}),
) -> bytes:
    candidate = _absolute(path, label=label)
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise SecureStateError(f"{label} cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid not in {0, os.geteuid()}
            or stat.S_IMODE(before.st_mode) not in allowed_modes
            or before.st_size > maximum
            or (not allow_empty and before.st_size == 0)
        ):
            raise SecureStateError(f"{label} is not an owner-only bounded regular file")
        chunks: list[bytes] = []
        remaining = maximum + 1
        while remaining:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        if len(payload) > maximum or (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
        ) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise SecureStateError(f"{label} changed while it was read")
        return payload
    finally:
        os.close(descriptor)


def read_secret_text(path: Path, *, label: str) -> str:
    raw = read_owner_file(
        path,
        label=label,
        maximum=MAX_SECRET_BYTES,
        allowed_modes=frozenset({0o400, 0o600}),
    )
    try:
        value = raw.decode("utf-8").strip()
    except UnicodeError as exc:
        raise SecureStateError(f"{label} is not UTF-8 text") from exc
    if not value or any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise SecureStateError(f"{label} is empty or contains control characters")
    return value


def atomic_write_owner(path: Path, payload: bytes, *, label: str) -> Path:
    candidate = _absolute(path, label=label)
    ensure_owner_directory(candidate.parent, label=f"{label} parent")
    temporary = candidate.parent / f".{candidate.name}.{os.getpid()}.{secrets.token_hex(8)}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor: int | None = None
    try:
        descriptor = os.open(temporary, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = None
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, candidate)
        os.chmod(candidate, 0o600)
        directory = os.open(candidate.parent, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except OSError as exc:
        if descriptor is not None:
            os.close(descriptor)
        temporary.unlink(missing_ok=True)
        raise SecureStateError(f"{label} cannot be written atomically") from exc
    return candidate


def append_owner_line(path: Path, line: bytes, *, label: str, maximum: int = MAX_STATE_BYTES) -> None:
    if not line or not line.endswith(b"\n") or len(line) > 16 * 1024:
        raise SecureStateError(f"{label} append payload is invalid")
    candidate = _absolute(path, label=label)
    ensure_owner_directory(candidate.parent, label=f"{label} parent")
    flags = (
        os.O_WRONLY
        | os.O_APPEND
        | os.O_CREAT
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )
    try:
        descriptor = os.open(candidate, flags, 0o600)
    except OSError as exc:
        raise SecureStateError(f"{label} cannot be opened for append") from exc
    locked = False
    original_size: int | None = None
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        locked = True
        metadata = os.fstat(descriptor)
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid not in {0, os.geteuid()}
            or stat.S_IMODE(metadata.st_mode) != 0o600
            or metadata.st_size + len(line) > maximum
        ):
            raise SecureStateError(f"{label} is unsafe or exceeds its retention bound")
        original_size = metadata.st_size
        remaining = memoryview(line)
        while remaining:
            written = os.write(descriptor, remaining)
            if written <= 0:
                raise OSError("append made no progress")
            remaining = remaining[written:]
        os.fsync(descriptor)
    except SecureStateError:
        raise
    except OSError as exc:
        if original_size is not None:
            with contextlib.suppress(OSError):
                os.ftruncate(descriptor, original_size)
                os.fsync(descriptor)
        raise SecureStateError(f"{label} append failed") from exc
    finally:
        if locked:
            with contextlib.suppress(OSError):
                fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


@dataclass(frozen=True)
class Pseudonymizer:
    key: bytes

    @classmethod
    def from_file(cls, path: Path) -> Pseudonymizer:
        key = read_owner_file(
            path,
            label="Telegram audit HMAC key",
            maximum=64,
            allowed_modes=frozenset({0o400, 0o600}),
        )
        if len(key) != 32:
            raise SecureStateError("Telegram audit HMAC key must contain exactly 32 random bytes")
        return cls(key=key)

    def _digest(self, namespace: bytes, value: bytes) -> str:
        return hmac.new(self.key, namespace + b"\x00" + value, hashlib.sha256).hexdigest()

    def chat(self, chat_id: int) -> str:
        if isinstance(chat_id, bool) or not isinstance(chat_id, int) or chat_id <= 0:
            raise SecureStateError("Telegram chat identity is invalid")
        return self._digest(b"chat", str(chat_id).encode("ascii"))

    def message(self, text: str) -> str:
        if not isinstance(text, str):
            raise SecureStateError("Telegram audit message is invalid")
        return self._digest(b"message", text.encode("utf-8"))

    def legacy_message_digest(self, value: str) -> str:
        if not isinstance(value, str) or len(value) != SHA256_LENGTH:
            raise SecureStateError("Telegram legacy message digest is invalid")
        try:
            bytes.fromhex(value)
        except ValueError as exc:
            raise SecureStateError("Telegram legacy message digest is invalid") from exc
        return self._digest(b"legacy-message-sha256", value.encode("ascii"))


def _audit_timestamp(value: Any) -> dt.datetime:
    if not isinstance(value, str):
        raise SecureStateError("Telegram audit timestamp is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SecureStateError("Telegram audit timestamp is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SecureStateError("Telegram audit timestamp lacks a timezone")
    return parsed.astimezone(dt.timezone.utc).replace(microsecond=0)


def _is_sha256_hex(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != SHA256_LENGTH:
        return False
    try:
        bytes.fromhex(value)
    except ValueError:
        return False
    return True


def migrate_and_prune_audit(
    path: Path,
    *,
    pseudonymizer: Pseudonymizer,
    retention_days: int,
    now: dt.datetime | None = None,
) -> int:
    if isinstance(retention_days, bool) or not 1 <= retention_days <= 365:
        raise SecureStateError("Telegram audit retention must be between 1 and 365 days")
    candidate = _absolute(path, label="Telegram audit trail")
    if not candidate.exists():
        return 0
    raw = read_owner_file(
        candidate,
        label="Telegram audit trail",
        maximum=MAX_STATE_BYTES,
        allow_empty=True,
    )
    current = now or dt.datetime.now(dt.timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise SecureStateError("Telegram audit retention time lacks a timezone")
    cutoff = current.astimezone(dt.timezone.utc) - dt.timedelta(days=retention_days)
    retained: list[dict[str, Any]] = []
    removed = 0
    changed = False
    for line in raw.splitlines():
        if not line:
            raise SecureStateError("Telegram audit trail contains an empty record")
        record = strict_json_loads(line, label="Telegram audit record")
        if not isinstance(record, dict):
            raise SecureStateError("Telegram audit record must be an object")
        occurred = _audit_timestamp(record.get("ts"))
        if occurred < cutoff:
            removed += 1
            changed = True
            continue
        if record.get("version") == 1 and set(record) == {
            "chat_id",
            "message_sha256",
            "outcome",
            "ts",
            "version",
        }:
            if not isinstance(record["outcome"], str) or not 1 <= len(record["outcome"]) <= 96:
                raise SecureStateError("Telegram legacy audit outcome is invalid")
            migrated = {
                "chat_id_hmac": pseudonymizer.chat(record["chat_id"]),
                "message_hmac": pseudonymizer.legacy_message_digest(record["message_sha256"]),
                "outcome": record["outcome"],
                "ts": occurred.isoformat().replace("+00:00", "Z"),
                "version": 2,
            }
            retained.append(migrated)
            changed = True
            continue
        expected = {"chat_id_hmac", "message_hmac", "outcome", "ts", "version"}
        if (
            record.get("version") != 2
            or set(record) != expected
            or any(not _is_sha256_hex(record[field]) for field in ("chat_id_hmac", "message_hmac"))
            or not isinstance(record["outcome"], str)
            or not 1 <= len(record["outcome"]) <= 96
        ):
            raise SecureStateError("Telegram audit record shape is invalid")
        normalized = dict(record)
        normalized["ts"] = occurred.isoformat().replace("+00:00", "Z")
        changed = changed or normalized != record
        retained.append(normalized)
    if changed:
        payload = b"".join(canonical_json(record) for record in retained)
        atomic_write_owner(candidate, payload, label="Telegram audit trail")
    return removed
