from __future__ import annotations

import argparse
import base64
import datetime as dt
import errno
import hashlib
import hmac
import json
import socket
import sqlite3
import tempfile
import threading
from dataclasses import replace
from pathlib import Path

import pytest
from a1_agent import AgentResponse
from a1_whatsapp_bridge.activation import (
    PRODUCTION_EVIDENCE,
    Activation,
    ActivationError,
    canonical_json,
    load_activation,
)
from a1_whatsapp_bridge.cli import main as bridge_main
from a1_whatsapp_bridge.registry import RegistryError, load_registry
from a1_whatsapp_bridge.sender import (
    CloudAPISender,
    DeliveryUnknownError,
    HTTPResponse,
    PermanentSendError,
    RetryableSendError,
)
from a1_whatsapp_bridge.server import UnixWebhookServer
from a1_whatsapp_bridge.store import InboxStore, StoreError
from a1_whatsapp_bridge.webhook import WebhookError, parse_webhook, verify_challenge, verify_signature
from a1_whatsapp_bridge.worker import BridgeWorker
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.whatsapp_activation import IssueError, issue

NOW = 1_789_430_400
NOW_DT = dt.datetime.fromtimestamp(NOW, tz=dt.timezone.utc)
WABA_ID = "12345678901"
PHONE_ID = "98765432101"
SENDER_ID = "37499123456"
MESSAGE_ID = "wamid.test-001"
BODY = "Ո՞վ է պարտք մատակարարներին։"
BRIDGE_VERSION = "0.2.0"


def private_file(root: Path, name: str, payload: bytes, mode: int = 0o600) -> Path:
    path = root / name
    path.write_bytes(payload)
    path.chmod(mode)
    return path


def registry_file(root: Path, *, enabled: bool = True, actor_id: int = 7, name: str = "registry.json") -> Path:
    payload = {
        "schema_version": 1,
        "channel": "whatsapp",
        "business_account_id": WABA_ID,
        "phone_number_id": PHONE_ID,
        "retention_days": 7,
        "identities": [
            {
                "wa_id": SENDER_ID,
                "actor_id": actor_id,
                "company_id": 3,
                "role": "owner",
                "locale": "hy_AM",
                "enabled": enabled,
            }
        ],
    }
    return private_file(root, name, canonical_json(payload))


def registry(root: Path):  # noqa: ANN201
    return load_registry(registry_file(root))


def webhook_body(*, body: str = BODY, message_id: str = MESSAGE_ID, message_type: str = "text") -> bytes:
    message = {
        "from": SENDER_ID,
        "id": message_id,
        "timestamp": str(NOW - 10),
        "type": message_type,
    }
    if message_type == "text":
        message["text"] = {"body": body}
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": WABA_ID,
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "metadata": {"display_phone_number": "+374 99 123456", "phone_number_id": PHONE_ID},
                            "contacts": [{"wa_id": SENDER_ID, "profile": {"name": "Synthetic Owner"}}],
                            "messages": [message],
                        },
                    }
                ],
            }
        ],
    }
    return canonical_json(payload)


def status_webhook_body(*, status: str, timestamp: int) -> bytes:
    return canonical_json(
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": WABA_ID,
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": PHONE_ID},
                                "statuses": [
                                    {
                                        "id": "wamid.outbound-2",
                                        "recipient_id": SENDER_ID,
                                        "status": status,
                                        "timestamp": str(timestamp),
                                    }
                                ],
                            },
                        }
                    ],
                }
            ],
        }
    )


def batch(body: bytes):  # noqa: ANN201
    return parse_webhook(body, business_account_id=WABA_ID, phone_number_id=PHONE_ID)


def activation_for(current_registry, *, scope: str = "production") -> Activation:  # noqa: ANN001
    return Activation(
        scope=scope,
        customer_profile_id="synthetic-customer",
        business_account_id=WABA_ID,
        phone_number_id=PHONE_ID,
        identity_registry_sha256=current_registry.sha256,
        contract_sha256="a" * 64,
        bridge_version=BRIDGE_VERSION,
        peer_uid=100,
        issued_at=NOW_DT - dt.timedelta(days=1),
        expires_at=NOW_DT + dt.timedelta(days=30),
        receipt_sha256="b" * 64,
    )


def signed_activation_files(root: Path, current_registry, *, scope: str = "production"):  # noqa: ANN001, ANN201
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key()
    public_der = public_key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    public_pem = public_key.public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    public_path = private_file(root, "activation.pub", public_pem, 0o644)
    evidence_keys = PRODUCTION_EVIDENCE if scope == "production" else {"owner_registration_authorization_sha256"}
    body = {
        "schema_version": 1,
        "status": "APPROVED_PRODUCTION" if scope == "production" else "APPROVED_REGISTRATION_ONLY",
        "scope": scope,
        "customer_profile_id": "synthetic-customer",
        "business_account_id": WABA_ID,
        "phone_number_id": PHONE_ID,
        "identity_registry_sha256": current_registry.sha256,
        "contract_sha256": "a" * 64,
        "bridge_version": BRIDGE_VERSION,
        "peer_uid": 100,
        "issued_at": (NOW_DT - dt.timedelta(days=1)).isoformat().replace("+00:00", "Z"),
        "expires_at": (NOW_DT + dt.timedelta(days=30)).isoformat().replace("+00:00", "Z"),
        "evidence": {key: hashlib.sha256(key.encode()).hexdigest() for key in sorted(evidence_keys)},
    }
    receipt = {
        "body": body,
        "public_key_sha256": hashlib.sha256(public_der).hexdigest(),
        "signature_algorithm": "Ed25519",
        "signature_base64": base64.b64encode(private_key.sign(canonical_json(body))).decode("ascii"),
    }
    receipt_path = private_file(root, "activation.json", canonical_json(receipt))
    return receipt_path, public_path, receipt


def test_signature_and_challenge_are_exact():
    body = webhook_body()
    secret = b"test-app-secret-0123456789"
    signature = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
    verify_signature(body, signature, secret)
    with pytest.raises(WebhookError, match="does not match"):
        verify_signature(body + b" ", signature, secret)
    assert verify_challenge(
        {"hub.mode": "subscribe", "hub.verify_token": "owner-token-1234", "hub.challenge": "123"},
        "owner-token-1234",
    ).accepted


def unix_http_request(server: UnixWebhookServer, request: bytes) -> bytes:
    captured: list[bytes] = []

    def send_request() -> None:
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            client.settimeout(2)
            client.connect(str(server.socket_path))
            client.sendall(request)
            try:
                client.shutdown(socket.SHUT_WR)
            except OSError as exc:
                if exc.errno not in {errno.ENOTCONN, errno.EPIPE}:
                    raise
            response = bytearray()
            while True:
                chunk = client.recv(16_384)
                if not chunk:
                    break
                response.extend(chunk)
            captured.append(bytes(response))
        finally:
            client.close()

    thread = threading.Thread(target=send_request, daemon=True)
    thread.start()
    server.handle_request()
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert len(captured) == 1
    return captured[0]


@pytest.fixture
def short_socket_root():  # noqa: ANN201
    root = Path(tempfile.mkdtemp(prefix="a1wa-", dir="/tmp"))
    root.chmod(0o700)
    try:
        yield root
    finally:
        root.rmdir()


def test_registration_server_serves_only_get_challenge(tmp_path: Path, short_socket_root: Path, monkeypatch):
    current_registry = registry(tmp_path)
    monkeypatch.setattr("a1_whatsapp_bridge.server.linux_peer_uid", lambda _connection: 100)
    server = UnixWebhookServer(
        short_socket_root / "registration.sock",
        activation=activation_for(current_registry, scope="registration"),
        registry=current_registry,
        verify_token="owner-token-1234",
        app_secret=None,
        store=None,
        production_mode=False,
    )
    try:
        response = unix_http_request(
            server,
            b"GET /whatsapp/webhook?hub.mode=subscribe&hub.verify_token=owner-token-1234&hub.challenge=456 "
            b"HTTP/1.1\r\nHost: local\r\nConnection: close\r\n\r\n",
        )
        assert response.startswith(b"HTTP/1.1 200")
        assert response.endswith(b"456")

        response = unix_http_request(
            server,
            b"POST /whatsapp/webhook HTTP/1.1\r\nHost: local\r\nContent-Type: application/json\r\n"
            b"Content-Length: 2\r\nX-Hub-Signature-256: sha256=" + b"0" * 64 + b"\r\n\r\n{}",
        )
        assert response.startswith(b"HTTP/1.1 503")
    finally:
        server.server_close()


def test_production_server_accepts_only_signed_payload_from_bound_peer(
    tmp_path: Path, short_socket_root: Path, monkeypatch
):
    current_registry = registry(tmp_path)
    store = InboxStore(tmp_path / "inbox.sqlite3")
    secret = b"test-app-secret-0123456789"
    source = webhook_body()
    signature = "sha256=" + hmac.new(secret, source, hashlib.sha256).hexdigest()
    monkeypatch.setattr("a1_whatsapp_bridge.server.linux_peer_uid", lambda _connection: 100)
    server = UnixWebhookServer(
        short_socket_root / "webhook.sock",
        activation=activation_for(current_registry),
        registry=current_registry,
        verify_token="owner-token-1234",
        app_secret=secret,
        store=store,
        production_mode=True,
    )
    try:
        request = (
            b"POST /whatsapp/webhook HTTP/1.1\r\nHost: local\r\nContent-Type: application/json\r\n"
            + f"Content-Length: {len(source)}\r\nX-Hub-Signature-256: {signature}\r\n".encode()
            + b"Connection: close\r\n\r\n"
            + source
        )
        response = unix_http_request(server, request)
        assert response.startswith(b"HTTP/1.1 200")
        assert store.counts()["message_evidence"] == 1

        monkeypatch.setattr("a1_whatsapp_bridge.server.linux_peer_uid", lambda _connection: 101)
        response = unix_http_request(server, request)
        assert response.startswith(b"HTTP/1.1 403")
        assert store.counts()["message_evidence"] == 1
    finally:
        server.server_close()
        store.close()
    assert not verify_challenge(
        {"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "123"},
        "owner-token-1234",
    ).accepted


def test_production_server_rejects_bad_or_malformed_payload_without_persistence(
    tmp_path: Path, short_socket_root: Path, monkeypatch, capsys
):
    current_registry = registry(tmp_path)
    store = InboxStore(tmp_path / "inbox.sqlite3")
    secret = b"test-app-secret-0123456789"
    monkeypatch.setattr("a1_whatsapp_bridge.server.linux_peer_uid", lambda _connection: 100)
    server = UnixWebhookServer(
        short_socket_root / "webhook-reject.sock",
        activation=activation_for(current_registry),
        registry=current_registry,
        verify_token="owner-token-1234",
        app_secret=secret,
        store=store,
        production_mode=True,
    )

    def request(source: bytes, signature: str) -> bytes:
        return unix_http_request(
            server,
            (
                b"POST /whatsapp/webhook HTTP/1.1\r\nHost: local\r\nContent-Type: application/json\r\n"
                + f"Content-Length: {len(source)}\r\nX-Hub-Signature-256: {signature}\r\n".encode()
                + b"Connection: close\r\n\r\n"
                + source
            ),
        )

    try:
        source = webhook_body(body="DO-NOT-PERSIST-BAD-SIGNATURE")
        response = request(source, "sha256=" + "0" * 64)
        assert response.startswith(b"HTTP/1.1 401")

        malformed = json.loads(webhook_body(body="DO-NOT-PERSIST-MALFORMED"))
        malformed["entry"][0]["changes"][0]["value"]["messages"][0]["from"] = "invalid-identity"
        source = canonical_json(malformed)
        signature = "sha256=" + hmac.new(secret, source, hashlib.sha256).hexdigest()
        response = request(source, signature)
        assert response.startswith(b"HTTP/1.1 400")
        assert store.counts()["webhook_evidence"] == 0
    finally:
        server.server_close()
        store.close()
    persisted = (tmp_path / "inbox.sqlite3").read_bytes()
    assert b"DO-NOT-PERSIST-BAD-SIGNATURE" not in persisted
    assert b"DO-NOT-PERSIST-MALFORMED" not in persisted
    assert b"invalid-identity" not in persisted
    assert capsys.readouterr() == ("", "")


def test_parser_rejects_ambiguous_json_and_conflicting_duplicate_identity():
    with pytest.raises(WebhookError, match="duplicate JSON key"):
        parse_webhook(
            b'{"object":"whatsapp_business_account","object":"duplicate","entry":[]}',
            business_account_id=WABA_ID,
            phone_number_id=PHONE_ID,
        )
    value = json.loads(webhook_body())
    duplicate = dict(value["entry"][0]["changes"][0]["value"]["messages"][0])
    duplicate["text"] = {"body": "different"}
    value["entry"][0]["changes"][0]["value"]["messages"].append(duplicate)
    with pytest.raises(WebhookError, match="conflicting content"):
        batch(canonical_json(value))


def test_parser_quarantines_scope_contact_and_unsupported_type():
    wrong_scope = json.loads(webhook_body())
    wrong_scope["entry"][0]["id"] = "11111111111"
    result = batch(canonical_json(wrong_scope))
    assert not result.messages
    assert result.unsupported[0].reason == "provider_scope_mismatch"

    wrong_contact = json.loads(webhook_body())
    wrong_contact["entry"][0]["changes"][0]["value"]["contacts"][0]["wa_id"] = "37400111222"
    result = batch(canonical_json(wrong_contact))
    assert result.unsupported[0].reason == "contact_identity_mismatch"

    result = batch(webhook_body(message_type="image"))
    assert result.unsupported[0].reason == "unsupported_message_type"

    missing_contact = json.loads(webhook_body())
    missing_contact["entry"][0]["changes"][0]["value"].pop("contacts")
    result = batch(canonical_json(missing_contact))
    assert result.unsupported[0].reason == "contact_identity_mismatch"


def test_registry_requires_private_file_and_unique_identity(tmp_path: Path):
    path = registry_file(tmp_path)
    path.chmod(0o644)
    with pytest.raises(RegistryError, match="permissions"):
        load_registry(path)
    path.chmod(0o600)
    payload = json.loads(path.read_text())
    payload["identities"].append(dict(payload["identities"][0]))
    path.write_bytes(canonical_json(payload))
    with pytest.raises(RegistryError, match="duplicate"):
        load_registry(path)


def test_store_is_idempotent_immutable_and_rejects_conflicting_message(tmp_path: Path):
    current_registry = registry(tmp_path)
    source = webhook_body()
    database = tmp_path / "inbox.sqlite3"
    with InboxStore(database) as store:
        first = store.ingest(source, batch(source), current_registry, now=NOW)
        second = store.ingest(source, batch(source), current_registry, now=NOW + 1)
        assert (first.admitted, first.duplicate) == (1, 0)
        assert (second.admitted, second.duplicate) == (0, 1)
        assert store.counts()["message_evidence"] == 1
        evidence = store.connection.execute("SELECT * FROM message_evidence").fetchone()
        assert evidence["sender_sha256"] == hashlib.sha256(SENDER_ID.encode()).hexdigest()
        assert "sender_wa_id" not in set(evidence.keys())
        webhook_evidence = store.connection.execute("SELECT * FROM webhook_evidence").fetchone()
        assert webhook_evidence["raw_body_retained"] == 0
        assert not store.connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'raw_webhook'"
        ).fetchone()
        assert store.privacy_status() == {
            "journal_mode_delete": True,
            "journal_sidecar_present": False,
            "raw_body_retained": False,
            "raw_webhook_table_present": False,
            "secure_delete": True,
            "shm_sidecar_present": False,
            "wal_sidecar_present": False,
        }
        with pytest.raises(sqlite3.IntegrityError, match="immutable evidence"):
            store.connection.execute("UPDATE message_evidence SET actor_id = 99")

        changed = webhook_body(body="Փոփոխված նույնացուցիչ")
        with pytest.raises(StoreError, match="conflicting evidence"):
            store.ingest(changed, batch(changed), current_registry, now=NOW + 2)
        assert store.counts()["webhook_evidence"] == 1


def test_store_retention_and_lease_recovery_are_fail_closed(tmp_path: Path):
    current_registry = registry(tmp_path)
    source = webhook_body()
    database = tmp_path / "inbox.sqlite3"
    with InboxStore(database) as store:
        store.ingest(source, batch(source), current_registry, now=NOW)
        claimed = store.claim_message(now=NOW + 1, lease_seconds=10)
        assert claimed is not None
        planning, sending = store.recover_expired_leases(now=NOW + 12)
        assert (planning, sending) == (1, 0)
        assert store.state_for(MESSAGE_ID)["state"] == "retry"
        claimed = store.claim_message(now=NOW + 12, lease_seconds=10)
        assert claimed is not None
        store.save_response(claimed, "Պատասխան", expires_at=NOW + 20, now=NOW + 12)
        ready = store.claim_response(now=NOW + 13, lease_seconds=10)
        assert ready is not None
        planning, sending = store.recover_expired_leases(now=NOW + 24)
        assert (planning, sending) == (0, 1)
        assert store.state_for(MESSAGE_ID)["state"] == "delivery_unknown"
        counts = store.purge_expired(now=NOW + 8 * 86_400)
        assert counts["message_payload"] == 1
        assert counts["response_payload"] == 1
        assert store.counts()["message_evidence"] == 1
        assert store.privacy_status()["raw_body_retained"] is False
    persisted = database.read_bytes()
    assert SENDER_ID.encode() not in persisted
    assert BODY.encode() not in persisted
    assert "Պատասխան".encode() not in persisted


def test_unsupported_and_unregistered_identities_leave_hash_only_evidence(tmp_path: Path):
    scenarios: list[tuple[str, bytes, object]] = []
    current_registry = registry(tmp_path)

    wrong_scope = json.loads(webhook_body(body="WRONG-SCOPE-PRIVATE-TEXT"))
    wrong_scope["entry"][0]["id"] = "11111111111"
    source = canonical_json(wrong_scope)
    scenarios.append(("wrong-scope", source, current_registry))

    source = webhook_body(body="UNSUPPORTED-PRIVATE-TEXT", message_type="image")
    scenarios.append(("unsupported", source, current_registry))

    other_root = tmp_path / "other-registry"
    other_root.mkdir(mode=0o700)
    other_registry_path = registry_file(other_root)
    other_registry_payload = json.loads(other_registry_path.read_text())
    other_registry_payload["identities"][0]["wa_id"] = "37499123457"
    other_registry_path.write_bytes(canonical_json(other_registry_payload))
    other_registry = load_registry(other_registry_path)
    source = webhook_body(body="UNREGISTERED-PRIVATE-TEXT")
    scenarios.append(("unregistered", source, other_registry))

    for name, source, scenario_registry in scenarios:
        root = tmp_path / name
        root.mkdir(mode=0o700)
        database = root / "inbox.sqlite3"
        normalized = parse_webhook(source, business_account_id=WABA_ID, phone_number_id=PHONE_ID)
        with InboxStore(database) as store:
            result = store.ingest(source, normalized, scenario_registry, now=NOW)
            assert result.admitted == 0
            assert result.unsupported == 1
            row = store.connection.execute("SELECT * FROM unsupported_evidence").fetchone()
            assert row["sender_sha256"] == hashlib.sha256(SENDER_ID.encode()).hexdigest()
            assert row["message_id_sha256"] == hashlib.sha256(MESSAGE_ID.encode()).hexdigest()
            assert "message_id" not in set(row.keys())
            assert store.connection.execute(
                "SELECT raw_body_retained FROM webhook_evidence"
            ).fetchone()[0] == 0
            assert store.counts()["message_payload"] == 0
        persisted = database.read_bytes()
        assert source not in persisted
        assert SENDER_ID.encode() not in persisted
        assert b"+374 99 123456" not in persisted
        assert b"PRIVATE-TEXT" not in persisted


def test_legacy_raw_webhook_upgrade_scrubs_main_file_and_hashes_unsupported_identity(tmp_path: Path):
    database = tmp_path / "legacy.sqlite3"
    raw_marker = b"LEGACY-RAW-BODY-37499123456"
    deleted_marker = "LEGACY-DELETED-BEFORE-SECURE-DELETE"
    payload_sha256 = hashlib.sha256(raw_marker).hexdigest()
    connection = sqlite3.connect(database)
    connection.execute("PRAGMA secure_delete = OFF")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.executescript(
        """
        CREATE TABLE webhook_evidence (
            payload_sha256 TEXT PRIMARY KEY,
            received_at INTEGER NOT NULL,
            byte_count INTEGER NOT NULL,
            message_count INTEGER NOT NULL,
            status_count INTEGER NOT NULL,
            unsupported_count INTEGER NOT NULL,
            registry_sha256 TEXT NOT NULL
        );
        CREATE TABLE raw_webhook (
            payload_sha256 TEXT PRIMARY KEY REFERENCES webhook_evidence(payload_sha256),
            body BLOB NOT NULL,
            expires_at INTEGER NOT NULL
        );
        CREATE TABLE unsupported_evidence (
            payload_sha256 TEXT NOT NULL REFERENCES webhook_evidence(payload_sha256),
            message_id TEXT NOT NULL,
            sender_sha256 TEXT NOT NULL,
            message_type TEXT NOT NULL,
            reason TEXT NOT NULL,
            PRIMARY KEY(payload_sha256, message_id, reason)
        );
        CREATE TABLE legacy_deleted(value TEXT);
        """
    )
    connection.execute(
        "INSERT INTO webhook_evidence VALUES (?, ?, ?, 0, 0, 1, ?)",
        (payload_sha256, NOW, len(raw_marker), "a" * 64),
    )
    connection.execute("INSERT INTO raw_webhook VALUES (?, ?, ?)", (payload_sha256, raw_marker, NOW + 100))
    connection.execute(
        "INSERT INTO unsupported_evidence VALUES (?, ?, ?, 'unknown', 'provider_scope_mismatch')",
        (payload_sha256, SENDER_ID, hashlib.sha256(SENDER_ID.encode()).hexdigest()),
    )
    connection.execute("INSERT INTO legacy_deleted VALUES (?)", (deleted_marker,))
    connection.commit()
    connection.execute("DELETE FROM legacy_deleted")
    connection.commit()
    connection.close()
    database.chmod(0o600)

    with InboxStore(database) as store:
        assert store.privacy_status()["raw_webhook_table_present"] is False
        row = store.connection.execute("SELECT * FROM unsupported_evidence").fetchone()
        assert row["message_id_sha256"] == hashlib.sha256(SENDER_ID.encode()).hexdigest()
        assert store.connection.execute(
            "SELECT legacy_vacuum_complete FROM privacy_boundary"
        ).fetchone()[0] == 1
        migration = store.connection.execute(
            "SELECT details_json FROM audit_event WHERE event_type = 'privacy_schema_migrated'"
        ).fetchone()
        assert json.loads(migration["details_json"]) == {
            "legacy_raw_rows_removed": 1,
            "unsupported_identifiers_hashed": 1,
        }

    persisted = database.read_bytes()
    assert raw_marker not in persisted
    assert deleted_marker.encode() not in persisted
    assert SENDER_ID.encode() not in persisted
    assert not any(Path(f"{database}{suffix}").exists() for suffix in ("-journal", "-shm", "-wal"))


def test_privacy_status_fails_closed_when_a_sqlite_sidecar_exists(tmp_path: Path):
    database = tmp_path / "inbox.sqlite3"
    with InboxStore(database) as store:
        sidecar = Path(f"{database}-wal")
        sidecar.write_bytes(b"unexpected")
        try:
            with pytest.raises(StoreError, match="sidecar"):
                store.privacy_status()
        finally:
            sidecar.unlink()


def test_status_emits_value_free_privacy_boundary(tmp_path: Path, monkeypatch, capsys):
    current_registry = registry(tmp_path)
    database = tmp_path / "inbox.sqlite3"
    with InboxStore(database):
        pass
    monkeypatch.setattr(
        "a1_whatsapp_bridge.cli._load_common",
        lambda _args, scope: (current_registry, activation_for(current_registry, scope=scope)),
    )
    placeholder = tmp_path / "placeholder"
    result = bridge_main(
        [
            "status",
            "--registry",
            str(placeholder),
            "--activation",
            str(placeholder),
            "--activation-public-key",
            str(placeholder),
            "--contract",
            str(placeholder),
            "--database",
            str(database),
        ]
    )
    assert result == 0
    output = json.loads(capsys.readouterr().out)
    assert output["status"] == "PASS"
    assert output["privacy"]["raw_body_retained"] is False
    assert output["privacy"]["wal_sidecar_present"] is False
    assert "sender" not in json.dumps(output)


def test_activation_is_exact_signed_scoped_and_current(tmp_path: Path):
    current_registry = registry(tmp_path)
    receipt_path, public_path, receipt = signed_activation_files(tmp_path, current_registry)
    loaded = load_activation(
        receipt_path,
        public_path,
        registry=current_registry,
        contract_sha256="a" * 64,
        bridge_version=BRIDGE_VERSION,
        required_scope="production",
        expected_peer_uid=100,
        now=NOW_DT,
    )
    assert loaded.production_enabled

    receipt["body"]["phone_number_id"] = "11111111111"
    receipt_path.write_bytes(canonical_json(receipt))
    with pytest.raises(ActivationError):
        load_activation(
            receipt_path,
            public_path,
            registry=current_registry,
            contract_sha256="a" * 64,
            bridge_version=BRIDGE_VERSION,
            required_scope="production",
            now=NOW_DT,
        )


def test_registration_receipt_cannot_start_production(tmp_path: Path):
    current_registry = registry(tmp_path)
    receipt_path, public_path, _receipt = signed_activation_files(tmp_path, current_registry, scope="registration")
    with pytest.raises(ActivationError, match="production activation"):
        load_activation(
            receipt_path,
            public_path,
            registry=current_registry,
            contract_sha256="a" * 64,
            bridge_version=BRIDGE_VERSION,
            required_scope="production",
            now=NOW_DT,
        )


def test_operator_issuer_binds_real_evidence_files_and_revalidates_output(tmp_path: Path):
    current_registry = registry(tmp_path)
    private_key = Ed25519PrivateKey.generate()
    private_path = private_file(
        tmp_path,
        "issuer.pem",
        private_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
    )
    public_path = private_file(
        tmp_path,
        "issuer.pub",
        private_key.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        ),
        0o644,
    )
    contract_path = private_file(tmp_path, "contract.json", b'{"contract":"synthetic"}\n', 0o644)
    evidence = []
    for key in sorted(PRODUCTION_EVIDENCE):
        evidence_path = private_file(tmp_path, f"{key}.json", canonical_json({"evidence": key}))
        evidence.append(f"{key}={evidence_path}")
    output = tmp_path / "issued.json"
    arguments = argparse.Namespace(
        scope="production",
        registry=tmp_path / "registry.json",
        contract=contract_path,
        private_key=private_path,
        public_key=public_path,
        output=output,
        customer_profile_id="synthetic-customer",
        peer_uid=100,
        bridge_version=BRIDGE_VERSION,
        issued_at=(NOW_DT - dt.timedelta(days=1)).isoformat().replace("+00:00", "Z"),
        expires_at=(NOW_DT + dt.timedelta(days=30)).isoformat().replace("+00:00", "Z"),
        evidence=evidence,
    )
    result = issue(arguments)
    assert result["status"] == "ISSUED_AND_VERIFIED"
    assert output.stat().st_mode & 0o777 == 0o600
    loaded = load_activation(
        output,
        public_path,
        registry=current_registry,
        contract_sha256=hashlib.sha256(contract_path.read_bytes()).hexdigest(),
        bridge_version=BRIDGE_VERSION,
        required_scope="production",
        expected_peer_uid=100,
        now=NOW_DT,
    )
    assert loaded.customer_profile_id == "synthetic-customer"

    bad_arguments = argparse.Namespace(**{**vars(arguments), "output": tmp_path / "bad.json", "evidence": evidence[:-1]})
    with pytest.raises(IssueError, match="incomplete"):
        issue(bad_arguments)


def test_sender_uses_pinned_endpoint_and_bounded_text_contract():
    captured = {}

    def transport(url, body, headers, timeout):  # noqa: ANN001, ANN202
        captured.update(url=url, body=json.loads(body), headers=headers, timeout=timeout)
        return HTTPResponse(200, {}, b'{"messages":[{"id":"wamid.outbound-1"}]}')

    sender = CloudAPISender(phone_number_id=PHONE_ID, access_token="a" * 32, transport=transport)
    result = sender.send_text(SENDER_ID, "Պատասխան")
    assert result.provider_message_id == "wamid.outbound-1"
    assert captured["url"] == f"https://graph.facebook.com/v25.0/{PHONE_ID}/messages"
    assert captured["body"] == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": SENDER_ID,
        "type": "text",
        "text": {"body": "Պատասխան", "preview_url": False},
    }
    assert captured["headers"]["Authorization"] == "Bearer " + "a" * 32
    with pytest.raises(PermanentSendError, match="access_token_invalid"):
        CloudAPISender(phone_number_id=PHONE_ID, access_token="a" * 20 + " token")


def test_sender_classifies_rate_limit_rejection_and_uncertainty():
    def rate_limited(*_args):  # noqa: ANN002, ANN202
        return HTTPResponse(429, {"Retry-After": "45"}, b"{}")

    sender = CloudAPISender(phone_number_id=PHONE_ID, access_token="a" * 32, transport=rate_limited)
    with pytest.raises(RetryableSendError) as retry:
        sender.send_text(SENDER_ID, "test")
    assert retry.value.retry_after == 45

    sender = CloudAPISender(
        phone_number_id=PHONE_ID,
        access_token="a" * 32,
        transport=lambda *_args: HTTPResponse(503, {}, b"{}"),
    )
    with pytest.raises(DeliveryUnknownError):
        sender.send_text(SENDER_ID, "test")

    sender = CloudAPISender(
        phone_number_id=PHONE_ID,
        access_token="a" * 32,
        transport=lambda *_args: HTTPResponse(400, {}, b"{}"),
    )
    with pytest.raises(PermanentSendError):
        sender.send_text(SENDER_ID, "test")


class FakeAgent:
    def __init__(self, response: AgentResponse) -> None:
        self.response = response
        self.contexts = []

    def handle(self, _message, *, context, locale=None):  # noqa: ANN001, ANN202
        self.contexts.append((context, locale))
        return self.response


class FailingAgent:
    def handle(self, *_args, **_kwargs):  # noqa: ANN002, ANN003, ANN201
        raise RuntimeError("synthetic failure")


class FakeSender:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = []

    def send_text(self, recipient, text):  # noqa: ANN001, ANN202
        self.calls.append((recipient, text))
        if self.error:
            raise self.error
        return type("Result", (), {"provider_message_id": "wamid.outbound-2"})()


def admitted_store(tmp_path: Path):  # noqa: ANN201
    current_registry = registry(tmp_path)
    store = InboxStore(tmp_path / "inbox.sqlite3")
    source = webhook_body()
    store.ingest(source, batch(source), current_registry, now=NOW)
    return current_registry, store


def test_worker_enforces_identity_model_off_and_whatsapp_context(tmp_path: Path):
    current_registry, store = admitted_store(tmp_path)
    try:
        agent = FakeAgent(AgentResponse(status="success", summary="Պատասխան", model_used=False))
        sender = FakeSender()
        worker = BridgeWorker(
            store=store,
            registry=current_registry,
            activation=activation_for(current_registry),
            agent=agent,
            sender=sender,
        )
        assert [result.action for result in worker.run_once(now=NOW + 1)] == ["response_ready", "sent"]
        context, locale = agent.contexts[0]
        assert (context.actor_id, context.company_id, context.role, context.channel) == (7, 3, "owner", "whatsapp")
        assert locale == "hy_AM"
        assert sender.calls == [(SENDER_ID, "Պատասխան")]
        assert store.state_for(MESSAGE_ID)["state"] == "sent"
        delivered = status_webhook_body(status="delivered", timestamp=NOW + 2)
        store.ingest(delivered, batch(delivered), current_registry, now=NOW + 2)
        assert store.state_for(MESSAGE_ID)["delivery_status"] == "delivered"
        sent_same_time = status_webhook_body(status="sent", timestamp=NOW + 2)
        store.ingest(sent_same_time, batch(sent_same_time), current_registry, now=NOW + 3)
        assert store.state_for(MESSAGE_ID)["delivery_status"] == "delivered"
        read_later = status_webhook_body(status="read", timestamp=NOW + 3)
        store.ingest(read_later, batch(read_later), current_registry, now=NOW + 4)
        assert store.state_for(MESSAGE_ID)["delivery_status"] == "read"
    finally:
        store.close()

    second_root = tmp_path / "second"
    second_root.mkdir()
    second_root.chmod(0o700)
    changed_registry = load_registry(registry_file(second_root, actor_id=8))
    store = InboxStore(second_root / "inbox.sqlite3")
    try:
        source = webhook_body(message_id="wamid.test-002")
        store.ingest(source, batch(source), changed_registry, now=NOW)
        model_agent = FakeAgent(AgentResponse(status="success", summary="unsafe", model_used=True))
        worker = BridgeWorker(
            store=store,
            registry=changed_registry,
            activation=activation_for(changed_registry),
            agent=model_agent,
            sender=FakeSender(),
        )
        assert worker.run_once(now=NOW + 1)[0].action == "failed_model_use"
        assert store.state_for("wamid.test-002")["state"] == "failed"
    finally:
        store.close()


def test_worker_does_not_retry_uncertain_delivery(tmp_path: Path):
    current_registry, store = admitted_store(tmp_path)
    try:
        worker = BridgeWorker(
            store=store,
            registry=current_registry,
            activation=activation_for(current_registry),
            agent=FakeAgent(AgentResponse(status="success", summary="Պատասխան")),
            sender=FakeSender(DeliveryUnknownError("network_uncertain")),
        )
        assert worker.run_once(now=NOW + 1)[-1].action == "delivery_unknown"
        assert store.state_for(MESSAGE_ID)["state"] == "delivery_unknown"
        assert worker.run_once(now=NOW + 2)[0].action == "idle"
    finally:
        store.close()


def test_worker_bounds_unclassified_agent_failure_and_unclassified_send_uncertainty(tmp_path: Path):
    current_registry, store = admitted_store(tmp_path)
    try:
        worker = BridgeWorker(
            store=store,
            registry=current_registry,
            activation=activation_for(current_registry),
            agent=FailingAgent(),
            sender=FakeSender(),
        )
        assert worker.run_once(now=NOW + 1)[0].action == "processing_retry"
        assert store.state_for(MESSAGE_ID)["state"] == "retry"
        assert worker.run_once(now=NOW + 31)[0].action == "processing_retry"
        assert worker.run_once(now=NOW + 91)[0].action == "failed_agent"
        assert store.state_for(MESSAGE_ID)["state"] == "failed"
    finally:
        store.close()

    second_root = tmp_path / "uncertain"
    second_root.mkdir()
    second_root.chmod(0o700)
    current_registry, store = admitted_store(second_root)
    try:
        worker = BridgeWorker(
            store=store,
            registry=current_registry,
            activation=activation_for(current_registry),
            agent=FakeAgent(AgentResponse(status="success", summary="Պատասխան")),
            sender=FakeSender(RuntimeError("synthetic unclassified transport failure")),
        )
        assert worker.run_once(now=NOW + 1)[-1].action == "delivery_unknown"
        assert store.state_for(MESSAGE_ID)["state"] == "delivery_unknown"
    finally:
        store.close()


def test_worker_retries_explicit_rate_limit_without_replanning(tmp_path: Path):
    current_registry, store = admitted_store(tmp_path)
    try:
        agent = FakeAgent(AgentResponse(status="success", summary="Պատասխան"))
        worker = BridgeWorker(
            store=store,
            registry=current_registry,
            activation=activation_for(current_registry),
            agent=agent,
            sender=FakeSender(RetryableSendError("provider_rate_limited", 45)),
        )
        assert [result.action for result in worker.run_once(now=NOW + 1)] == ["response_ready", "send_retry"]
        assert worker.run_once(now=NOW + 40)[0].action == "idle"
        worker.sender = FakeSender()
        assert worker.run_once(now=NOW + 46)[0].action == "sent"
        assert len(agent.contexts) == 1
    finally:
        store.close()


def test_worker_rejects_registry_change_after_receipt(tmp_path: Path):
    current_registry, store = admitted_store(tmp_path)
    try:
        other_root = tmp_path / "changed"
        other_root.mkdir()
        other_root.chmod(0o700)
        changed_registry = load_registry(registry_file(other_root, actor_id=8))
        worker = BridgeWorker(
            store=store,
            registry=changed_registry,
            activation=replace(activation_for(current_registry), identity_registry_sha256=changed_registry.sha256),
            agent=FakeAgent(AgentResponse(status="success", summary="must not run")),
            sender=FakeSender(),
        )
        assert worker.run_once(now=NOW + 1)[0].action == "failed_identity"
        assert store.state_for(MESSAGE_ID)["state"] == "failed"
    finally:
        store.close()
