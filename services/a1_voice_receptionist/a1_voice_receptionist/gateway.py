"""Bounded Unix-domain JSON gateway for media adapters and Odoo."""

from __future__ import annotations

import json
import os
import socket
import socketserver
import stat
import struct
import threading
from pathlib import Path
from typing import Any

from .canonical import canonical_bytes, strict_object
from .errors import ContractError, ReceptionistError
from .orchestrator import ReceptionistOrchestrator
from .policy import RuntimePolicy

MAX_REQUEST_BYTES = 64 * 1024
MAX_RESPONSE_BYTES = 256 * 1024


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
        local_peercred = getattr(socket, "LOCAL_PEERCRED", None)
        if isinstance(local_peercred, int):
            # Darwin exposes struct xucred through level SOL_LOCAL (0).
            credentials = connection.getsockopt(0, local_peercred, 76)
            if len(credentials) < 8:
                return None
            version, uid = struct.unpack_from("@II", credentials)
            return uid if version == 0 and uid >= 0 else None
    except (OSError, OverflowError, struct.error, ValueError):
        return None
    return None


class GatewayDispatcher:
    def __init__(self, *, policy: RuntimePolicy, orchestrator: ReceptionistOrchestrator) -> None:
        self.policy = policy
        self.orchestrator = orchestrator

    def dispatch(self, request: Any, *, peer: int | None) -> dict[str, Any]:
        expected = {"protocol_version", "request_id", "company_id", "role", "operation", "payload"}
        if not isinstance(request, dict) or set(request) != expected:
            raise ContractError("gateway_request_shape_invalid")
        if request["protocol_version"] != 1:
            raise ContractError("gateway_protocol_unsupported")
        request_id = request["request_id"]
        company_id = request["company_id"]
        role = request["role"]
        operation = request["operation"]
        payload = request["payload"]
        if not isinstance(request_id, str) or not isinstance(payload, dict):
            raise ContractError("gateway_request_invalid")
        if isinstance(company_id, bool) or not isinstance(company_id, int) or company_id <= 0:
            raise ContractError("gateway_company_invalid")
        if role not in {"caller", "operator", "owner", "executor"} or not isinstance(operation, str):
            raise ContractError("gateway_context_invalid")
        self.policy.authorize(peer, company_id=company_id, role=role)
        return self._execute(operation, payload, company_id=company_id, role=role)

    def _execute(self, operation: str, payload: dict[str, Any], *, company_id: int, role: str) -> dict[str, Any]:
        if operation == "session.open":
            expected = {"session_id", "profile_id", "audience", "channel", "language"}
            if set(payload) != expected:
                raise ContractError("session_open_payload_invalid")
            return self.orchestrator.open_session(
                session_id=payload["session_id"],
                company_id=company_id,
                profile_id=payload["profile_id"],
                audience=payload["audience"],
                channel=payload["channel"],
                actor_role=role,
                language=payload["language"],
            )
        if operation == "session.transcript":
            expected = {"session_id", "text", "detected_language", "confidence", "final"}
            if set(payload) != expected:
                raise ContractError("session_transcript_payload_invalid")
            return self.orchestrator.observe_transcript(
                payload["session_id"],
                text=payload["text"],
                detected_language=payload["detected_language"],
                confidence=payload["confidence"],
                final=payload["final"],
            )
        if operation == "session.language":
            if set(payload) != {"session_id", "language"}:
                raise ContractError("session_language_payload_invalid")
            return self.orchestrator.set_language(payload["session_id"], language=payload["language"], actor_role=role)
        if operation == "playback.start":
            if set(payload) != {"session_id", "playback_id", "audio_sha256"}:
                raise ContractError("playback_start_payload_invalid")
            return self.orchestrator.start_playback(
                payload["session_id"],
                playback_id=payload["playback_id"],
                audio_sha256=payload["audio_sha256"],
            )
        if operation == "playback.interrupt":
            if set(payload) != {"session_id", "playback_id"}:
                raise ContractError("playback_interrupt_payload_invalid")
            return self.orchestrator.interrupt(payload["session_id"], playback_id=payload["playback_id"])
        if operation == "action.request":
            expected = {"session_id", "action_id", "capability", "idempotency_key", "payload", "user_confirmed"}
            if set(payload) != expected:
                raise ContractError("action_request_payload_invalid")
            return self.orchestrator.request_action(
                payload["session_id"],
                action_id=payload["action_id"],
                capability=payload["capability"],
                idempotency_key=payload["idempotency_key"],
                payload=payload["payload"],
                user_confirmed=payload["user_confirmed"],
            )
        if operation == "action.result":
            expected = {"session_id", "action_id", "succeeded", "result"}
            if set(payload) != expected:
                raise ContractError("action_result_payload_invalid")
            return self.orchestrator.mark_action_result(
                payload["session_id"],
                action_id=payload["action_id"],
                executor_role=role,
                succeeded=payload["succeeded"],
                result=payload["result"],
            )
        if operation == "handoff.request":
            if set(payload) != {"session_id", "reason_code", "target"}:
                raise ContractError("handoff_payload_invalid")
            return self.orchestrator.request_handoff(
                payload["session_id"],
                reason_code=payload["reason_code"],
                target=payload["target"],
            )
        if operation == "session.status":
            if set(payload) != {"session_id"}:
                raise ContractError("session_status_payload_invalid")
            return self.orchestrator.snapshot(payload["session_id"])
        if operation == "session.close":
            if set(payload) != {"session_id", "outcome"}:
                raise ContractError("session_close_payload_invalid")
            return self.orchestrator.close_session(payload["session_id"], outcome=payload["outcome"])
        raise ContractError("gateway_operation_not_allowed")


class _Handler(socketserver.StreamRequestHandler):
    def setup(self) -> None:
        super().setup()
        self.request.settimeout(10.0)

    def handle(self) -> None:
        raw = self.rfile.readline(MAX_REQUEST_BYTES + 1)
        request_id = "invalid"
        try:
            if not raw.endswith(b"\n") or len(raw) > MAX_REQUEST_BYTES:
                raise ContractError("gateway_request_framing_invalid")
            request = json.loads(raw.decode("utf-8"), object_pairs_hook=strict_object)
            if isinstance(request, dict) and isinstance(request.get("request_id"), str):
                request_id = request["request_id"]
            result = self.server.dispatcher.dispatch(request, peer=peer_uid(self.request))  # type: ignore[attr-defined]
            response = {"protocol_version": 1, "request_id": request_id, "ok": True, "result": result}
        except (ReceptionistError, OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            response = {
                "protocol_version": 1,
                "request_id": request_id,
                "ok": False,
                "error": {"code": type(exc).__name__, "message": "Voice receptionist request denied."},
            }
        encoded = canonical_bytes(response)
        if len(encoded) > MAX_RESPONSE_BYTES:
            encoded = canonical_bytes(
                {
                    "protocol_version": 1,
                    "request_id": request_id,
                    "ok": False,
                    "error": {"code": "ResponseTooLarge", "message": "Voice receptionist request denied."},
                }
            )
        try:
            self.wfile.write(encoded)
        except OSError:
            return


class UnixServer(socketserver.ThreadingUnixStreamServer):
    allow_reuse_address = False
    daemon_threads = True
    request_queue_size = 16
    max_concurrent_requests = 8

    def __init__(self, socket_path: Path, dispatcher: GatewayDispatcher) -> None:
        self.socket_path = socket_path.expanduser()
        if not self.socket_path.is_absolute() or self.socket_path.is_symlink():
            raise ContractError("gateway_socket_path_unsafe")
        parent_info = os.lstat(self.socket_path.parent)
        if (
            not stat.S_ISDIR(parent_info.st_mode)
            or stat.S_ISLNK(parent_info.st_mode)
            or stat.S_IMODE(parent_info.st_mode) & 0o027
        ):
            raise ContractError("gateway_socket_directory_unsafe")
        if self.socket_path.exists():
            existing = os.lstat(self.socket_path)
            if not stat.S_ISSOCK(existing.st_mode) or stat.S_ISLNK(existing.st_mode):
                raise ContractError("gateway_socket_path_exists_unsafely")
            raise ContractError("gateway_socket_already_exists")
        self.dispatcher = dispatcher
        self._request_slots = threading.BoundedSemaphore(self.max_concurrent_requests)
        super().__init__(str(self.socket_path), _Handler)
        os.chmod(self.socket_path, 0o660)

    def process_request(self, request: socket.socket, client_address: object) -> None:
        if not self._request_slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._request_slots.release()
            raise

    def process_request_thread(self, request: socket.socket, client_address: object) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._request_slots.release()

    def server_close(self) -> None:
        super().server_close()
        try:
            if self.socket_path.exists() and stat.S_ISSOCK(os.lstat(self.socket_path).st_mode):
                self.socket_path.unlink()
        except OSError:
            pass
