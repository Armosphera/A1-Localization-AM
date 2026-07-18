"""Bounded Unix-domain JSON gateway for the local Odoo owner UI."""

from __future__ import annotations

import json
import os
import re
import socket
import socketserver
import stat
import struct
from pathlib import Path
from typing import Any

from a1_armsoft_mirror.canonical import canonical_json, digest
from a1_armsoft_mirror.errors import ArmsoftMirrorError, ContractError

from .policy import RuntimePolicy
from .service import ArmsoftMirrorService

MAX_REQUEST_BYTES = 64 * 1024
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
SAFE_REQUEST = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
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


def _peer_uid(connection: socket.socket) -> int | None:
    """Return the kernel-authenticated Unix peer UID, or None to fail closed."""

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
        if hasattr(socket, "LOCAL_PEERCRED"):
            credentials = connection.getsockopt(
                getattr(socket, "SOL_LOCAL", 0),
                socket.LOCAL_PEERCRED,
                128,
            )
            if len(credentials) < struct.calcsize("@II"):
                return None
            version, uid = struct.unpack_from("@II", credentials)
            return int(uid) if version == 0 and uid >= 0 else None
    except (OSError, OverflowError, struct.error, ValueError):
        return None
    return None


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Armsoft gateway JSON contains a duplicate key")
        result[key] = value
    return result


class GatewayDispatcher:
    def __init__(self, service: ArmsoftMirrorService) -> None:
        self.service = service

    def dispatch(self, request: Any, *, peer_uid: int | None = None) -> dict[str, Any]:
        if not isinstance(request, dict) or set(request) != {
            "protocol_version",
            "request_id",
            "action",
            "actor_id",
            "company_id",
            "payload",
        }:
            raise ContractError("Armsoft gateway request shape is invalid")
        if request["protocol_version"] != 1:
            raise ContractError("Armsoft gateway protocol version is unsupported")
        request_id = request["request_id"]
        action = request["action"]
        actor_id = request["actor_id"]
        company_id = request["company_id"]
        payload = request["payload"]
        if not isinstance(request_id, str) or not SAFE_REQUEST.fullmatch(request_id):
            raise ContractError("Armsoft gateway request identity is invalid")
        if action not in ACTIONS or not isinstance(payload, dict):
            raise ContractError("Armsoft gateway action is outside the allowlist")
        if (
            isinstance(actor_id, bool)
            or not isinstance(actor_id, int)
            or actor_id <= 0
            or isinstance(company_id, bool)
            or not isinstance(company_id, int)
            or company_id <= 0
        ):
            raise ContractError("Armsoft gateway Odoo context is invalid")
        actor = f"odoo-user-{actor_id}"
        request_hash = digest(
            {
                "request_id": request_id,
                "action": action,
                "actor_id": actor_id,
                "company_id": company_id,
                "payload": payload,
            }
        )
        try:
            self.service.policy.authorize_peer_uid(peer_uid)
            self.service.policy.authorize_company(company_id)
            self.service.policy.authorize_odoo_actor(actor_id)
            if action == "sync_status" and not payload:
                result = self.service.sync_status()
            elif action == "source_mode_status" and not payload:
                result = self.service.source_mode_status()
            elif action == "request_source_mode" and set(payload) == {
                "confirm",
                "idempotency_key",
                "mode",
            }:
                result = self.service.request_source_mode(**payload)
            elif action == "sync_now" and set(payload) == {"confirm", "idempotency_key"}:
                result = self.service.sync_now(**payload)
            elif (
                action == "trace_document"
                and set(payload) <= {"document_number", "source_isn", "limit", "locale"}
                and ({"document_number", "source_isn"} & set(payload))
            ):
                result = self.service.trace_document(**payload)
            elif action == "reconcile" and set(payload) <= {"run_id"}:
                result = self.service.reconcile(**payload)
            elif action == "unmapped_records" and set(payload) <= {"limit"}:
                result = self.service.unmapped_records(**payload)
            elif action == "supplier_balances" and set(payload) <= {"partner_key", "limit", "locale"}:
                result = self.service.supplier_balances(**payload)
            elif action == "trace_supplier" and set(payload) <= {
                "partner_key",
                "balance_key",
                "limit",
                "locale",
            } and "partner_key" in payload:
                result = self.service.trace_supplier(**payload)
            else:
                raise ContractError("Armsoft gateway payload does not match the action contract")
        except Exception as exc:
            self.service.repository.audit(
                profile_id=self.service.policy.profile_id,
                actor=actor,
                action=f"a1.armsoft.gateway.{action}",
                outcome="denied",
                request_sha256=request_hash,
                result_ids=(request_id,),
                reason_code=type(exc).__name__,
            )
            raise
        self.service.repository.audit(
            profile_id=self.service.policy.profile_id,
            actor=actor,
            action=f"a1.armsoft.gateway.{action}",
            outcome="allowed",
            request_sha256=request_hash,
            result_ids=(request_id,),
        )
        return {
            "protocol_version": 1,
            "request_id": request_id,
            "ok": True,
            "result": result,
        }


class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        raw = self.rfile.readline(MAX_REQUEST_BYTES + 1)
        if not raw or len(raw) > MAX_REQUEST_BYTES or not raw.endswith(b"\n"):
            self._write_error("REQUEST_SIZE_INVALID")
            return
        request_id = None
        try:
            request = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object)
            if (
                isinstance(request, dict)
                and isinstance(request.get("request_id"), str)
                and SAFE_REQUEST.fullmatch(request["request_id"])
            ):
                request_id = request["request_id"]
            response = self.server.dispatcher.dispatch(  # type: ignore[attr-defined]
                request,
                peer_uid=_peer_uid(self.request),
            )
            self._write(response)
        except (UnicodeError, json.JSONDecodeError, ValueError):
            self._write_error("REQUEST_JSON_INVALID", request_id=request_id)
        except ArmsoftMirrorError as exc:
            self._write_error(type(exc).__name__, request_id=request_id)
        except TypeError:
            self._write_error("REQUEST_CONTRACT_INVALID", request_id=request_id)
        except Exception:
            self._write_error("REQUEST_FAILED", request_id=request_id)

    def _write_error(self, code: str, *, request_id: str | None = None) -> None:
        self._write(
            {
                "protocol_version": 1,
                "request_id": request_id,
                "ok": False,
                "error": {"code": code, "message": "Armsoft gateway request was denied."},
            }
        )

    def _write(self, value: dict[str, Any]) -> None:
        payload = (canonical_json(value) + "\n").encode("utf-8")
        if len(payload) > MAX_RESPONSE_BYTES:
            payload = (
                canonical_json(
                    {
                        "protocol_version": 1,
                        "request_id": None,
                        "ok": False,
                        "error": {"code": "RESPONSE_SIZE_INVALID", "message": "Armsoft response exceeded its bound."},
                    }
                )
                + "\n"
            ).encode("utf-8")
        self.wfile.write(payload)


class UnixGatewayServer(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True

    def __init__(self, socket_path: Path, dispatcher: GatewayDispatcher) -> None:
        self.socket_path = self._prepare(socket_path)
        self.dispatcher = dispatcher
        super().__init__(str(self.socket_path), _Handler)
        os.chmod(self.socket_path, 0o660)

    @staticmethod
    def _prepare(path: Path) -> Path:
        candidate = Path(path).expanduser()
        if not candidate.is_absolute() or candidate.is_symlink():
            raise ContractError("Armsoft gateway socket path must be absolute and not a symlink")
        parent = candidate.parent.resolve(strict=False)
        if not parent.exists():
            parent.mkdir(mode=0o750, parents=True)
        info = os.lstat(parent)
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode) or info.st_uid != os.getuid():
            raise ContractError("Armsoft gateway socket parent is invalid")
        if stat.S_IMODE(info.st_mode) & 0o027:
            raise ContractError("Armsoft gateway socket parent may not be writable by its group or accessible to other users")
        if candidate.exists():
            existing = os.lstat(candidate)
            if not stat.S_ISSOCK(existing.st_mode) or existing.st_uid != os.getuid():
                raise ContractError("Armsoft gateway socket path is occupied")
            candidate.unlink()
        return candidate

    def server_close(self) -> None:
        super().server_close()
        try:
            if self.socket_path.exists() and stat.S_ISSOCK(os.lstat(self.socket_path).st_mode):
                self.socket_path.unlink()
        except OSError:
            pass


def main() -> int:
    policy = RuntimePolicy.from_env()
    socket_value = os.environ.get("A1_ARMSOFT_GATEWAY_SOCKET", "").strip()
    if not socket_value:
        raise ContractError("Armsoft gateway requires an explicit Unix socket path")
    service = ArmsoftMirrorService(policy=policy)
    with UnixGatewayServer(Path(socket_value), GatewayDispatcher(service)) as server:
        server.serve_forever(poll_interval=0.5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
