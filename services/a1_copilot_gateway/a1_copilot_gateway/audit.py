"""Value-free, append-only-at-the-API-boundary copilot audit events."""

from __future__ import annotations

import json
import os
import stat
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from .errors import ContractError


@dataclass(frozen=True)
class AuditEvent:
    request_id: str
    actor_id: int
    company_id: int
    channel: str
    capability: str
    outcome: str
    request_sha256: str
    result_sha256: str = ""
    reason_code: str = ""
    occurred_at: str = ""

    def materialize(self) -> dict[str, object]:
        payload = asdict(self)
        payload["occurred_at"] = self.occurred_at or datetime.now(timezone.utc).isoformat()
        return payload


class AuditSink(Protocol):
    def append(self, event: AuditEvent) -> None: ...


class NullAuditSink:
    def append(self, event: AuditEvent) -> None:
        del event


class JsonlAuditSink:
    def __init__(self, path: Path) -> None:
        self.path = path.expanduser()
        if not self.path.is_absolute() or self.path.is_symlink():
            raise ContractError("copilot audit path is unsafe")

    def append(self, event: AuditEvent) -> None:
        parent = self.path.parent
        try:
            parent_info = os.lstat(parent)
        except OSError as exc:
            raise ContractError("copilot audit directory is unavailable") from exc
        if (
            not stat.S_ISDIR(parent_info.st_mode)
            or stat.S_ISLNK(parent_info.st_mode)
            or stat.S_IMODE(parent_info.st_mode) & 0o027
        ):
            raise ContractError("copilot audit directory permissions are unsafe")
        encoded = (json.dumps(event.materialize(), sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        flags = os.O_APPEND | os.O_CREAT | os.O_WRONLY
        descriptor = os.open(self.path, flags, 0o600)
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) & 0o077:
                raise ContractError("copilot audit file permissions are unsafe")
            os.write(descriptor, encoded)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
