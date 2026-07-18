"""Bounded local Unix-socket client for the Armsoft owner cockpit."""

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
ACTIONS = frozenset(
    {
        "reconcile",
        "request_source_mode",
        "source_mode_status",
        "supplier_balances",
        "sync_now",
        "sync_status",
        "trace_document",
        "trace_supplier",
        "unmapped_records",
    }
)


class GatewayError(RuntimeError):
    """Base class for value-safe local gateway failures."""


class GatewayUnavailable(GatewayError):
    """The local owner gateway cannot be reached safely."""


class GatewayProtocolError(GatewayError):
    """The local owner gateway returned an invalid response."""


class GatewayAmbiguousDocument(GatewayProtocolError):
    """A document number matched disconnected Armsoft source identities."""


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
        timeout: float = 15.0,
        socket_factory: SocketFactory = socket.socket,
    ) -> None:
        configured = os.environ.get("A1_ARMSOFT_GATEWAY_SOCKET", "").strip()
        candidate = socket_path or (Path(configured) if configured else None)
        if candidate is None:
            raise GatewayUnavailable("Armsoft owner gateway is not configured")
        self.socket_path = Path(candidate).expanduser()
        self.timeout = timeout
        self.socket_factory = socket_factory

    def _validate_socket(self) -> None:
        if not self.socket_path.is_absolute() or self.socket_path.is_symlink():
            raise GatewayUnavailable("Armsoft owner gateway path is unsafe")
        parent = self.socket_path.parent
        try:
            parent_info = os.lstat(parent)
            socket_info = os.lstat(self.socket_path)
        except OSError as exc:
            raise GatewayUnavailable("Armsoft owner gateway is unavailable") from exc
        if (
            not stat.S_ISDIR(parent_info.st_mode)
            or stat.S_ISLNK(parent_info.st_mode)
            or stat.S_IMODE(parent_info.st_mode) & 0o027
            or not stat.S_ISSOCK(socket_info.st_mode)
            or stat.S_ISLNK(socket_info.st_mode)
            or stat.S_IMODE(socket_info.st_mode) & 0o007
        ):
            raise GatewayUnavailable("Armsoft owner gateway path is unsafe")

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
            raise GatewayProtocolError("Armsoft owner gateway response framing is invalid")
        return line

    def call(self, action: str, payload: dict[str, Any], *, company_id: int, actor_id: int) -> dict[str, Any]:
        if action not in ACTIONS or not isinstance(payload, dict):
            raise GatewayProtocolError("Armsoft owner gateway action is invalid")
        if (
            isinstance(company_id, bool)
            or not isinstance(company_id, int)
            or company_id <= 0
            or isinstance(actor_id, bool)
            or not isinstance(actor_id, int)
            or actor_id <= 0
        ):
            raise GatewayProtocolError("Armsoft owner gateway context is invalid")
        request_id = uuid.uuid4().hex
        request = {
            "protocol_version": PROTOCOL_VERSION,
            "request_id": request_id,
            "action": action,
            "actor_id": actor_id,
            "company_id": company_id,
            "payload": payload,
        }
        encoded = (
            json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode("utf-8")
        if len(encoded) > MAX_REQUEST_BYTES:
            raise GatewayProtocolError("Armsoft owner gateway request is too large")
        self._validate_socket()
        connection = self.socket_factory(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            connection.settimeout(self.timeout)
            connection.connect(str(self.socket_path))
            connection.sendall(encoded)
            raw = self._read_response(connection)
        except OSError as exc:
            raise GatewayUnavailable("Armsoft owner gateway is unavailable") from exc
        finally:
            connection.close()
        try:
            response = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object)
        except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
            raise GatewayProtocolError("Armsoft owner gateway response is invalid") from exc
        if not isinstance(response, dict):
            raise GatewayProtocolError("Armsoft owner gateway response is invalid")
        expected = {"protocol_version", "request_id", "ok", "result"} if response.get("ok") else {
            "protocol_version",
            "request_id",
            "ok",
            "error",
        }
        if (
            set(response) != expected
            or response.get("protocol_version") != PROTOCOL_VERSION
            or response.get("request_id") != request_id
            or not isinstance(response.get("ok"), bool)
        ):
            raise GatewayProtocolError("Armsoft owner gateway response identity is invalid")
        if not response["ok"]:
            error = response.get("error")
            if isinstance(error, dict) and error.get("code") == "AmbiguousSourceIdentityError":
                raise GatewayAmbiguousDocument("Armsoft document number is ambiguous")
            raise GatewayProtocolError("Armsoft owner gateway request was denied")
        if not isinstance(response["result"], dict):
            raise GatewayProtocolError("Armsoft owner gateway result is invalid")
        return response["result"]
