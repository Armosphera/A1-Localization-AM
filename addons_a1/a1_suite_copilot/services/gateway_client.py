"""Bounded Unix-socket client for the local A1 Copilot gateway."""

from __future__ import annotations

import json
import os
import socket
import stat
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = 1
MAX_REQUEST_BYTES = 64 * 1024
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
CAPABILITIES = frozenset(
    {
        "copilot.status",
        "legal.answer",
        "armsoft.sync_status",
        "armsoft.supplier_balances",
        "armsoft.trace_supplier",
        "armsoft.trace_document",
        "armsoft.reconcile",
        "armsoft.unmapped_records",
        "task.armsoft_sync",
    }
)


class GatewayError(RuntimeError):
    """Base class for value-safe local gateway failures."""


class GatewayUnavailable(GatewayError):
    """The local copilot gateway cannot be reached safely."""


class GatewayProtocolError(GatewayError):
    """The local copilot gateway returned an invalid response."""


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


SocketFactory = Callable[[int, int], socket.socket]


class GatewayClient:
    def __init__(
        self,
        *,
        socket_path: Path | None = None,
        timeout: float = 30.0,
        socket_factory: SocketFactory = socket.socket,
    ) -> None:
        configured = os.environ.get("A1_COPILOT_GATEWAY_SOCKET", "").strip()
        candidate = socket_path or (Path(configured) if configured else None)
        if candidate is None:
            raise GatewayUnavailable("A1 Copilot gateway is not configured")
        self.socket_path = Path(candidate).expanduser()
        self.timeout = timeout
        self.socket_factory = socket_factory

    def _validate_socket(self) -> None:
        if not self.socket_path.is_absolute() or self.socket_path.is_symlink():
            raise GatewayUnavailable("A1 Copilot gateway path is unsafe")
        try:
            parent = os.lstat(self.socket_path.parent)
            target = os.lstat(self.socket_path)
        except OSError as exc:
            raise GatewayUnavailable("A1 Copilot gateway is unavailable") from exc
        if (
            not stat.S_ISDIR(parent.st_mode)
            or stat.S_ISLNK(parent.st_mode)
            or stat.S_IMODE(parent.st_mode) & 0o027
            or not stat.S_ISSOCK(target.st_mode)
            or stat.S_ISLNK(target.st_mode)
            or stat.S_IMODE(target.st_mode) & 0o007
        ):
            raise GatewayUnavailable("A1 Copilot gateway path is unsafe")

    @staticmethod
    def _read_response(connection: socket.socket) -> bytes:
        received = bytearray()
        while len(received) <= MAX_RESPONSE_BYTES:
            chunk = connection.recv(min(16_384, MAX_RESPONSE_BYTES + 1 - len(received)))
            if not chunk:
                break
            received.extend(chunk)
            if b"\n" in chunk:
                break
        line, separator, remainder = bytes(received).partition(b"\n")
        if not separator or remainder or len(line) > MAX_RESPONSE_BYTES:
            raise GatewayProtocolError("A1 Copilot gateway response framing is invalid")
        return line

    def call(
        self,
        capability: str,
        payload: dict[str, Any],
        *,
        company_id: int,
        actor_id: int,
        role: str,
        channel: str = "odoo",
    ) -> tuple[str, dict[str, Any]]:
        if capability not in CAPABILITIES or not isinstance(payload, dict):
            raise GatewayProtocolError("A1 Copilot capability is invalid")
        if (
            isinstance(company_id, bool)
            or not isinstance(company_id, int)
            or company_id <= 0
            or isinstance(actor_id, bool)
            or not isinstance(actor_id, int)
            or actor_id <= 0
            or role not in {"viewer", "owner"}
            or channel not in {"odoo", "telegram", "whatsapp"}
        ):
            raise GatewayProtocolError("A1 Copilot context is invalid")
        request_id = uuid.uuid4().hex
        request = {
            "protocol_version": PROTOCOL_VERSION,
            "request_id": request_id,
            "actor_id": actor_id,
            "company_id": company_id,
            "role": role,
            "channel": channel,
            "capability": capability,
            "payload": payload,
        }
        encoded = (json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode(
            "utf-8"
        )
        if len(encoded) > MAX_REQUEST_BYTES:
            raise GatewayProtocolError("A1 Copilot request is too large")
        self._validate_socket()
        connection = self.socket_factory(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            connection.settimeout(self.timeout)
            connection.connect(str(self.socket_path))
            connection.sendall(encoded)
            raw = self._read_response(connection)
        except OSError as exc:
            raise GatewayUnavailable("A1 Copilot gateway is unavailable") from exc
        finally:
            connection.close()
        try:
            response = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object)
        except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
            raise GatewayProtocolError("A1 Copilot gateway response is invalid") from exc
        expected = {"protocol_version", "request_id", "ok", "result"}
        if not isinstance(response, dict) or not response.get("ok"):
            raise GatewayProtocolError("A1 Copilot request was denied")
        if (
            set(response) != expected
            or response.get("protocol_version") != PROTOCOL_VERSION
            or response.get("request_id") != request_id
            or not isinstance(response.get("result"), dict)
        ):
            raise GatewayProtocolError("A1 Copilot response identity is invalid")
        result = response["result"]
        if (
            set(result)
            != {
                "schema_version",
                "capability",
                "model_used",
                "display_text",
                "citations",
                "data",
            }
            or result.get("capability") != capability
        ):
            raise GatewayProtocolError("A1 Copilot result contract is invalid")
        if (
            result.get("schema_version") != 1
            or not isinstance(result.get("model_used"), bool)
            or not isinstance(result.get("display_text"), str)
            or not isinstance(result.get("citations"), list)
            or not isinstance(result.get("data"), dict)
        ):
            raise GatewayProtocolError("A1 Copilot result values are invalid")
        return request_id, result
