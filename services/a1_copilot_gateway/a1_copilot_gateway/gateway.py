"""Bounded Unix-domain JSON gateway for Odoo and approved channel bridges."""

from __future__ import annotations

import json
import os
import socket
import socketserver
import stat
import struct
from pathlib import Path
from typing import Any

from .canonical import canonical_json, strict_object
from .errors import ContractError, CopilotError
from .service import CopilotService

MAX_REQUEST_BYTES = 64 * 1024
MAX_RESPONSE_BYTES = 2 * 1024 * 1024


def peer_uid(connection: socket.socket) -> int | None:
    try:
        if hasattr(socket, "SO_PEERCRED"):
            size = struct.calcsize("3i")
            credentials = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, size)
            _pid, uid, _gid = struct.unpack("3i", credentials)
            return uid if uid >= 0 else None
        getpeereid = getattr(connection, "getpeereid", None)
        if callable(getpeereid):
            uid, _gid = getpeereid()
            return int(uid) if int(uid) >= 0 else None
    except (OSError, OverflowError, struct.error, ValueError):
        return None
    return None


class GatewayDispatcher:
    def __init__(self, service: CopilotService) -> None:
        self.service = service

    def dispatch(self, request: Any, *, peer: int | None) -> dict[str, Any]:
        expected = {
            "protocol_version",
            "request_id",
            "actor_id",
            "company_id",
            "role",
            "channel",
            "capability",
            "payload",
        }
        if not isinstance(request, dict) or set(request) != expected:
            raise ContractError("copilot gateway request shape is invalid")
        if request["protocol_version"] != 1:
            raise ContractError("copilot gateway protocol version is unsupported")
        if (
            isinstance(request["actor_id"], bool)
            or not isinstance(request["actor_id"], int)
            or request["actor_id"] <= 0
            or isinstance(request["company_id"], bool)
            or not isinstance(request["company_id"], int)
            or request["company_id"] <= 0
        ):
            raise ContractError("copilot gateway Odoo context is invalid")
        return self.service.handle(
            request_id=request["request_id"],
            actor_id=request["actor_id"],
            company_id=request["company_id"],
            role=request["role"],
            channel=request["channel"],
            capability=request["capability"],
            payload=request["payload"],
            peer_uid=peer,
        )


class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        raw = self.rfile.readline(MAX_REQUEST_BYTES + 1)
        request_id = "invalid"
        try:
            if not raw.endswith(b"\n") or len(raw) > MAX_REQUEST_BYTES:
                raise ContractError("copilot gateway request framing is invalid")
            request = json.loads(raw.decode("utf-8"), object_pairs_hook=strict_object)
            if isinstance(request, dict) and isinstance(request.get("request_id"), str):
                request_id = request["request_id"]
            result = self.server.dispatcher.dispatch(  # type: ignore[attr-defined]
                request,
                peer=peer_uid(self.request),
            )
            response = {
                "protocol_version": 1,
                "request_id": request_id,
                "ok": True,
                "result": result,
            }
        except (CopilotError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            response = {
                "protocol_version": 1,
                "request_id": request_id,
                "ok": False,
                "error": {"code": type(exc).__name__, "message": "Copilot request denied."},
            }
        encoded = canonical_json(response)
        if len(encoded) > MAX_RESPONSE_BYTES:
            encoded = canonical_json(
                {
                    "protocol_version": 1,
                    "request_id": request_id,
                    "ok": False,
                    "error": {"code": "ResponseTooLarge", "message": "Copilot request denied."},
                }
            )
        self.wfile.write(encoded)


class UnixServer(socketserver.ThreadingUnixStreamServer):
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self, socket_path: Path, dispatcher: GatewayDispatcher) -> None:
        self.socket_path = socket_path.expanduser()
        if not self.socket_path.is_absolute() or self.socket_path.is_symlink():
            raise ContractError("copilot gateway socket path is unsafe")
        parent_info = os.lstat(self.socket_path.parent)
        if (
            not stat.S_ISDIR(parent_info.st_mode)
            or stat.S_ISLNK(parent_info.st_mode)
            or stat.S_IMODE(parent_info.st_mode) & 0o027
        ):
            raise ContractError("copilot gateway socket directory is unsafe")
        if self.socket_path.exists():
            existing = os.lstat(self.socket_path)
            if not stat.S_ISSOCK(existing.st_mode) or stat.S_ISLNK(existing.st_mode):
                raise ContractError("copilot gateway socket path already exists unsafely")
            self.socket_path.unlink()
        self.dispatcher = dispatcher
        super().__init__(str(self.socket_path), _Handler)
        os.chmod(self.socket_path, 0o660)

    def server_close(self) -> None:
        super().server_close()
        try:
            if self.socket_path.exists() and stat.S_ISSOCK(os.lstat(self.socket_path).st_mode):
                self.socket_path.unlink()
        except OSError:
            pass
