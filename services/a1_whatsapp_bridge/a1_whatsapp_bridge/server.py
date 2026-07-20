"""Unix-only HTTP edge for WhatsApp webhook registration and receipt."""

from __future__ import annotations

import os
import socket
import socketserver
import stat
import struct
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .activation import Activation
from .registry import IdentityRegistry
from .store import InboxStore, StoreError
from .webhook import MAX_WEBHOOK_BYTES, WebhookError, parse_webhook, verify_challenge, verify_signature

WEBHOOK_PATH = "/whatsapp/webhook"
MAX_QUERY_FIELDS = 8


class ServerError(RuntimeError):
    """The local webhook server cannot maintain its transport boundary."""


def linux_peer_uid(connection: socket.socket) -> int:
    if not hasattr(socket, "SO_PEERCRED"):
        raise ServerError("WhatsApp webhook serving requires Linux SO_PEERCRED")
    try:
        credentials = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _pid, uid, _gid = struct.unpack("3i", credentials)
    except (OSError, struct.error) as exc:
        raise ServerError("WhatsApp reverse-proxy peer identity is unavailable") from exc
    if uid < 1:
        raise ServerError("WhatsApp reverse-proxy peer identity is unsafe")
    return uid


class UnixWebhookServer(socketserver.UnixStreamServer):
    allow_reuse_address = False

    def __init__(
        self,
        socket_path: Path,
        *,
        activation: Activation,
        registry: IdentityRegistry,
        verify_token: str,
        app_secret: bytes | None,
        store: InboxStore | None,
        production_mode: bool,
    ) -> None:
        candidate = Path(socket_path).expanduser()
        if not candidate.is_absolute() or candidate.exists() or candidate.is_symlink():
            raise ServerError("WhatsApp webhook socket path is unsafe or already exists")
        try:
            parent = os.lstat(candidate.parent)
        except OSError as exc:
            raise ServerError("WhatsApp webhook socket parent is unavailable") from exc
        if (
            not stat.S_ISDIR(parent.st_mode)
            or stat.S_ISLNK(parent.st_mode)
            or parent.st_uid not in {0, os.geteuid()}
            or stat.S_IMODE(parent.st_mode) & 0o027
        ):
            raise ServerError("WhatsApp webhook socket parent permissions are unsafe")
        if production_mode and (not activation.production_enabled or app_secret is None or store is None):
            raise ServerError("WhatsApp production webhook mode is not fully activated")
        self.activation = activation
        self.registry = registry
        self.verify_token = verify_token
        self.app_secret = app_secret
        self.store = store
        self.production_mode = production_mode
        self.socket_path = candidate
        super().__init__(str(candidate), WhatsAppWebhookHandler)
        os.chmod(candidate, 0o660)

    def get_request(self):  # noqa: ANN201
        request, client_address = super().get_request()
        request.settimeout(15.0)
        return request, client_address

    def server_close(self) -> None:
        super().server_close()
        try:
            metadata = os.lstat(self.socket_path)
            if stat.S_ISSOCK(metadata.st_mode) and metadata.st_uid in {0, os.geteuid()}:
                os.unlink(self.socket_path)
        except FileNotFoundError:
            pass


class WhatsAppWebhookHandler(BaseHTTPRequestHandler):
    server: UnixWebhookServer
    protocol_version = "HTTP/1.1"
    server_version = "A1WhatsApp/0.1"
    sys_version = ""

    def log_message(self, _format: str, *_args: Any) -> None:
        return

    def _reply(self, status: int, body: str) -> None:
        payload = body.encode("utf-8")[:1_024]
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(payload)
        self.close_connection = True

    def _peer_allowed(self) -> bool:
        try:
            return linux_peer_uid(self.connection) == self.server.activation.peer_uid
        except ServerError:
            return False

    @staticmethod
    def _one_header(headers, name: str) -> str | None:  # noqa: ANN001
        values = headers.get_all(name, failobj=[])
        if len(values) != 1:
            return None
        return values[0]

    def do_GET(self) -> None:  # noqa: N802
        if not self._peer_allowed():
            self._reply(403, "forbidden")
            return
        target = urlsplit(self.path)
        if target.path != WEBHOOK_PATH or target.fragment:
            self._reply(404, "not found")
            return
        try:
            query_lists = parse_qs(
                target.query,
                keep_blank_values=True,
                strict_parsing=True,
                max_num_fields=MAX_QUERY_FIELDS,
            )
        except ValueError:
            self._reply(400, "invalid verification request")
            return
        if any(len(values) != 1 for values in query_lists.values()):
            self._reply(400, "invalid verification request")
            return
        query = {key: values[0] for key, values in query_lists.items()}
        result = verify_challenge(query, self.server.verify_token)
        self._reply(200 if result.accepted else 403, result.body)

    def do_POST(self) -> None:  # noqa: N802
        if not self._peer_allowed():
            self._reply(403, "forbidden")
            return
        target = urlsplit(self.path)
        if target.path != WEBHOOK_PATH or target.query or target.fragment:
            self._reply(404, "not found")
            return
        if not self.server.production_mode:
            self._reply(503, "webhook receipt is not activated")
            return
        if self.headers.get("Transfer-Encoding") is not None:
            self._reply(400, "unsupported transfer encoding")
            return
        content_type = self._one_header(self.headers, "Content-Type")
        if content_type is None or content_type.split(";", 1)[0].strip().lower() != "application/json":
            self._reply(415, "application/json required")
            return
        length_value = self._one_header(self.headers, "Content-Length")
        if length_value is None or not length_value.isdigit() or not 1 <= int(length_value) <= MAX_WEBHOOK_BYTES:
            self._reply(413, "invalid content length")
            return
        signature = self._one_header(self.headers, "X-Hub-Signature-256")
        if signature is None:
            self._reply(401, "signature required")
            return
        body = self.rfile.read(int(length_value))
        if len(body) != int(length_value):
            self._reply(400, "incomplete request")
            return
        assert self.server.app_secret is not None
        assert self.server.store is not None
        try:
            verify_signature(body, signature, self.server.app_secret)
        except WebhookError:
            self._reply(401, "webhook signature rejected")
            return
        try:
            batch = parse_webhook(
                body,
                business_account_id=self.server.registry.business_account_id,
                phone_number_id=self.server.registry.phone_number_id,
            )
        except WebhookError:
            self._reply(400, "webhook payload rejected")
            return
        try:
            self.server.store.ingest(body, batch, self.server.registry)
        except StoreError:
            self._reply(409, "webhook evidence conflict")
            return
        self._reply(200, "accepted")


def serve(server: UnixWebhookServer) -> None:
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close()
