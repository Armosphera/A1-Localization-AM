"""Digest-only append-only audit sinks for voice sessions."""

from __future__ import annotations

import os
import stat
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from .canonical import canonical_bytes
from .errors import ContractError


@dataclass(frozen=True)
class AuditEvent:
    sequence: int
    session_id: str
    company_id: int
    event_type: str
    outcome: str
    input_sha256: str
    result_sha256: str = ""
    reason_code: str = ""


class AuditSink(Protocol):
    def append(self, event: AuditEvent) -> None: ...


class MemoryAuditSink:
    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    def append(self, event: AuditEvent) -> None:
        self.events.append(event)


class JsonlAuditSink:
    """Append audit records without retaining transcript, audio, or action payloads."""

    def __init__(self, path: Path) -> None:
        self.path = path.expanduser()
        if not self.path.is_absolute() or self.path.is_symlink():
            raise ContractError("audit_path_unsafe")
        parent = self.path.parent
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        parent_info = os.lstat(parent)
        if (
            not stat.S_ISDIR(parent_info.st_mode)
            or stat.S_ISLNK(parent_info.st_mode)
            or stat.S_IMODE(parent_info.st_mode) & 0o027
        ):
            raise ContractError("audit_directory_unsafe")

    def append(self, event: AuditEvent) -> None:
        flags = os.O_APPEND | os.O_CREAT | os.O_WRONLY | getattr(os, "O_CLOEXEC", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = os.open(self.path, flags, 0o600)
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) & 0o077 or info.st_nlink != 1:
                raise ContractError("audit_file_unsafe")
            remaining = memoryview(canonical_bytes(asdict(event)))
            while remaining:
                written = os.write(descriptor, remaining)
                if written <= 0:
                    raise OSError("audit_write_stalled")
                remaining = remaining[written:]
            os.fsync(descriptor)
        except OSError as exc:
            raise ContractError("audit_append_failed") from exc
        finally:
            if "descriptor" in locals():
                os.close(descriptor)
