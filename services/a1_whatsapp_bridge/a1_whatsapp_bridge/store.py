"""SQLite inbox with immutable evidence, bounded retention, and safe leases."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .contracts import WA_ID, Identity, InboundMessage, WebhookBatch
from .registry import IdentityRegistry

STATE_VALUES = frozenset(
    {"queued", "planning", "ready", "sending", "retry", "sent", "failed", "delivery_unknown", "expired"}
)
TERMINAL_STATES = frozenset({"sent", "failed", "delivery_unknown", "expired"})
MAX_ERROR_CODE = 96


class StoreError(RuntimeError):
    """The inbox is unsafe, inconsistent, or cannot preserve its invariants."""


@dataclass(frozen=True)
class IngestResult:
    payload_sha256: str
    admitted: int
    duplicate: int
    unsupported: int
    statuses: int


@dataclass(frozen=True)
class ClaimedMessage:
    message_id: str
    sender_wa_id: str
    phone_number_id: str
    source_timestamp: int
    body: str
    body_sha256: str
    actor_id: int
    company_id: int
    role: str
    locale: str
    registry_sha256: str
    payload_expires_at: int
    lease_token: str
    attempt_count: int


@dataclass(frozen=True)
class ReadyResponse:
    message_id: str
    sender_wa_id: str
    response_body: str
    response_sha256: str
    lease_token: str
    send_attempt_count: int


def _canonical(value: dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _digest(value: bytes | str) -> str:
    payload = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(payload).hexdigest()


def _validate_error_code(code: str) -> str:
    if not isinstance(code, str) or not code or len(code) > MAX_ERROR_CODE:
        raise StoreError("state error code is invalid")
    if any(not (character.isalnum() or character in "_.-") for character in code):
        raise StoreError("state error code is invalid")
    return code


class InboxStore:
    """One customer-scoped WhatsApp inbox with hash-only webhook receipts."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path).expanduser()
        self._validate_path()
        if not self.path.exists():
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
            if hasattr(os, "O_NOFOLLOW"):
                flags |= os.O_NOFOLLOW
            try:
                descriptor = os.open(self.path, flags, 0o600)
            except FileExistsError:
                self._validate_path()
            except OSError as exc:
                raise StoreError("WhatsApp inbox could not be created securely") from exc
            else:
                os.close(descriptor)
        self.connection = sqlite3.connect(self.path, timeout=10.0, isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        try:
            os.chmod(self.path, 0o600)
            self.connection.execute("PRAGMA foreign_keys = ON")
            self.connection.execute("PRAGMA secure_delete = ON")
            self.connection.execute("PRAGMA journal_mode = DELETE")
            self.connection.execute("PRAGMA synchronous = FULL")
            self._initialize()
            self._verify_storage_boundary()
        except Exception:
            self.connection.close()
            raise

    def _validate_path(self) -> None:
        if not self.path.is_absolute() or self.path.is_symlink():
            raise StoreError("WhatsApp inbox path is unsafe")
        try:
            parent = os.lstat(self.path.parent)
        except OSError as exc:
            raise StoreError("WhatsApp inbox parent is unavailable") from exc
        if (
            not stat.S_ISDIR(parent.st_mode)
            or stat.S_ISLNK(parent.st_mode)
            or parent.st_uid not in {0, os.geteuid()}
            or stat.S_IMODE(parent.st_mode) & 0o027
        ):
            raise StoreError("WhatsApp inbox parent permissions are unsafe")
        if self.path.exists():
            metadata = os.lstat(self.path)
            if (
                not stat.S_ISREG(metadata.st_mode)
                or metadata.st_uid not in {0, os.geteuid()}
                or stat.S_IMODE(metadata.st_mode) != 0o600
            ):
                raise StoreError("WhatsApp inbox permissions are unsafe")

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> InboxStore:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def _table_exists(self, table: str) -> bool:
        row = self.connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
        ).fetchone()
        return row is not None

    def _verify_storage_boundary(self) -> dict[str, bool | str]:
        if self.connection.in_transaction:
            raise StoreError("WhatsApp inbox storage boundary cannot be checked during a transaction")
        journal_row = self.connection.execute("PRAGMA journal_mode").fetchone()
        secure_row = self.connection.execute("PRAGMA secure_delete").fetchone()
        journal_mode = str(journal_row[0]).casefold() if journal_row else ""
        secure_delete = bool(secure_row and int(secure_row[0]) == 1)
        sidecars = {
            suffix: os.path.lexists(f"{self.path}{suffix}")
            for suffix in ("-journal", "-shm", "-wal")
        }
        raw_table_present = self._table_exists("raw_webhook")
        raw_flag_count = self.connection.execute(
            "SELECT COUNT(*) FROM webhook_evidence WHERE raw_body_retained != 0"
        ).fetchone()[0]
        if journal_mode != "delete" or not secure_delete:
            raise StoreError("WhatsApp inbox must use secure DELETE-journal storage")
        if any(sidecars.values()):
            raise StoreError("WhatsApp inbox left a journal, WAL, or shared-memory sidecar")
        if raw_table_present or raw_flag_count:
            raise StoreError("WhatsApp inbox contains durable raw webhook storage")
        return {
            "journal_mode_delete": True,
            "journal_sidecar_present": sidecars["-journal"],
            "raw_body_retained": False,
            "raw_webhook_table_present": False,
            "secure_delete": True,
            "shm_sidecar_present": sidecars["-shm"],
            "wal_sidecar_present": sidecars["-wal"],
        }

    def privacy_status(self) -> dict[str, bool | str]:
        """Return bounded, value-free evidence for the local persistence boundary."""

        return self._verify_storage_boundary()

    def _initialize(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS webhook_evidence (
                payload_sha256 TEXT PRIMARY KEY CHECK(length(payload_sha256) = 64),
                received_at INTEGER NOT NULL CHECK(received_at > 0),
                byte_count INTEGER NOT NULL CHECK(byte_count > 0),
                message_count INTEGER NOT NULL CHECK(message_count >= 0),
                status_count INTEGER NOT NULL CHECK(status_count >= 0),
                unsupported_count INTEGER NOT NULL CHECK(unsupported_count >= 0),
                registry_sha256 TEXT NOT NULL CHECK(length(registry_sha256) = 64),
                raw_body_retained INTEGER NOT NULL DEFAULT 0 CHECK(raw_body_retained = 0)
            );
            CREATE TABLE IF NOT EXISTS message_evidence (
                message_id TEXT PRIMARY KEY,
                payload_sha256 TEXT NOT NULL REFERENCES webhook_evidence(payload_sha256),
                sender_sha256 TEXT NOT NULL CHECK(length(sender_sha256) = 64),
                phone_number_id TEXT NOT NULL,
                source_timestamp INTEGER NOT NULL CHECK(source_timestamp > 0),
                body_sha256 TEXT NOT NULL CHECK(length(body_sha256) = 64),
                body_byte_count INTEGER NOT NULL CHECK(body_byte_count > 0),
                actor_id INTEGER NOT NULL CHECK(actor_id > 0),
                company_id INTEGER NOT NULL CHECK(company_id > 0),
                role TEXT NOT NULL CHECK(role IN ('viewer', 'owner')),
                locale TEXT NOT NULL,
                registry_sha256 TEXT NOT NULL CHECK(length(registry_sha256) = 64),
                received_at INTEGER NOT NULL CHECK(received_at > 0)
            );
            CREATE TABLE IF NOT EXISTS message_payload (
                message_id TEXT PRIMARY KEY REFERENCES message_evidence(message_id),
                sender_wa_id TEXT NOT NULL,
                body TEXT NOT NULL,
                expires_at INTEGER NOT NULL CHECK(expires_at > 0)
            );
            CREATE TABLE IF NOT EXISTS unsupported_evidence (
                payload_sha256 TEXT NOT NULL REFERENCES webhook_evidence(payload_sha256),
                message_id_sha256 TEXT NOT NULL CHECK(length(message_id_sha256) = 64),
                sender_sha256 TEXT NOT NULL CHECK(length(sender_sha256) = 64),
                message_type TEXT NOT NULL,
                reason TEXT NOT NULL,
                PRIMARY KEY(payload_sha256, message_id_sha256, reason)
            );
            CREATE TABLE IF NOT EXISTS delivery_status_evidence (
                payload_sha256 TEXT NOT NULL REFERENCES webhook_evidence(payload_sha256),
                provider_message_id TEXT NOT NULL,
                recipient_sha256 TEXT NOT NULL CHECK(length(recipient_sha256) = 64),
                status TEXT NOT NULL,
                source_timestamp INTEGER NOT NULL CHECK(source_timestamp > 0),
                PRIMARY KEY(payload_sha256, provider_message_id, status, source_timestamp)
            );
            CREATE TABLE IF NOT EXISTS message_state (
                message_id TEXT PRIMARY KEY REFERENCES message_evidence(message_id),
                state TEXT NOT NULL CHECK(state IN
                    ('queued','planning','ready','sending','retry','sent','failed','delivery_unknown','expired')),
                attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(attempt_count >= 0),
                send_attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(send_attempt_count >= 0),
                next_attempt_at INTEGER NOT NULL CHECK(next_attempt_at > 0),
                lease_token TEXT,
                lease_expires_at INTEGER,
                response_sha256 TEXT,
                provider_message_id TEXT,
                delivery_status TEXT,
                delivery_status_timestamp INTEGER,
                delivery_status_rank INTEGER,
                last_error_code TEXT,
                updated_at INTEGER NOT NULL CHECK(updated_at > 0)
            );
            CREATE TABLE IF NOT EXISTS response_payload (
                message_id TEXT PRIMARY KEY REFERENCES message_evidence(message_id),
                recipient_wa_id TEXT NOT NULL,
                body TEXT NOT NULL,
                expires_at INTEGER NOT NULL CHECK(expires_at > 0)
            );
            CREATE TABLE IF NOT EXISTS audit_event (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                occurred_at INTEGER NOT NULL CHECK(occurred_at > 0),
                event_type TEXT NOT NULL,
                message_id TEXT,
                details_json TEXT NOT NULL,
                previous_sha256 TEXT NOT NULL CHECK(length(previous_sha256) = 64),
                event_sha256 TEXT NOT NULL UNIQUE CHECK(length(event_sha256) = 64)
            );
            CREATE TABLE IF NOT EXISTS privacy_boundary (
                singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                schema_version INTEGER NOT NULL CHECK(schema_version = 2),
                legacy_vacuum_complete INTEGER NOT NULL CHECK(legacy_vacuum_complete IN (0, 1))
            );
            """
        )
        self._migrate_privacy_schema()
        columns = {row[1] for row in self.connection.execute("PRAGMA table_info(message_state)")}
        if "delivery_status" not in columns:
            self.connection.execute("ALTER TABLE message_state ADD COLUMN delivery_status TEXT")
        if "delivery_status_timestamp" not in columns:
            self.connection.execute("ALTER TABLE message_state ADD COLUMN delivery_status_timestamp INTEGER")
        if "delivery_status_rank" not in columns:
            self.connection.execute("ALTER TABLE message_state ADD COLUMN delivery_status_rank INTEGER")
        self.connection.execute(
            """CREATE UNIQUE INDEX IF NOT EXISTS message_state_provider_message_id_unique
               ON message_state(provider_message_id) WHERE provider_message_id IS NOT NULL"""
        )
        evidence_columns = {row[1] for row in self.connection.execute("PRAGMA table_info(message_evidence)")}
        payload_columns = {row[1] for row in self.connection.execute("PRAGMA table_info(message_payload)")}
        response_columns = {row[1] for row in self.connection.execute("PRAGMA table_info(response_payload)")}
        unsupported_columns = {
            row[1] for row in self.connection.execute("PRAGMA table_info(unsupported_evidence)")
        }
        webhook_columns = {row[1] for row in self.connection.execute("PRAGMA table_info(webhook_evidence)")}
        delivery_columns = {
            row[1] for row in self.connection.execute("PRAGMA table_info(delivery_status_evidence)")
        }
        if (
            "sender_sha256" not in evidence_columns
            or "sender_wa_id" in evidence_columns
            or "sender_wa_id" not in payload_columns
            or "recipient_wa_id" not in response_columns
            or "sender_sha256" not in unsupported_columns
            or "sender_wa_id" in unsupported_columns
            or "recipient_sha256" not in delivery_columns
            or "recipient_wa_id" in delivery_columns
            or "raw_body_retained" not in webhook_columns
            or "message_id_sha256" not in unsupported_columns
            or "message_id" in unsupported_columns
        ):
            raise StoreError("WhatsApp inbox schema predates the privacy-minimized candidate")
        for table in (
            "webhook_evidence",
            "message_evidence",
            "unsupported_evidence",
            "delivery_status_evidence",
            "audit_event",
        ):
            self.connection.executescript(
                f"""
                CREATE TRIGGER IF NOT EXISTS {table}_immutable_update
                BEFORE UPDATE ON {table} BEGIN SELECT RAISE(ABORT, 'immutable evidence'); END;
                CREATE TRIGGER IF NOT EXISTS {table}_immutable_delete
                BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'immutable evidence'); END;
                """
            )
        for table in ("message_payload", "response_payload"):
            self.connection.executescript(
                f"""
                CREATE TRIGGER IF NOT EXISTS {table}_immutable_update
                BEFORE UPDATE ON {table} BEGIN SELECT RAISE(ABORT, 'immutable retained payload'); END;
                """
            )

    def _migrate_privacy_schema(self) -> None:
        webhook_columns = {row[1] for row in self.connection.execute("PRAGMA table_info(webhook_evidence)")}
        unsupported_columns = {
            row[1] for row in self.connection.execute("PRAGMA table_info(unsupported_evidence)")
        }
        legacy_unsupported = {
            "message_id",
            "message_type",
            "payload_sha256",
            "reason",
            "sender_sha256",
        }
        current_unsupported = {
            "message_id_sha256",
            "message_type",
            "payload_sha256",
            "reason",
            "sender_sha256",
        }
        if unsupported_columns not in (legacy_unsupported, current_unsupported):
            raise StoreError("WhatsApp unsupported-evidence schema is unknown")
        raw_table_present = self._table_exists("raw_webhook")
        if raw_table_present:
            raw_columns = {row[1] for row in self.connection.execute("PRAGMA table_info(raw_webhook)")}
            if raw_columns != {"body", "expires_at", "payload_sha256"}:
                raise StoreError("WhatsApp raw-webhook schema is unknown")
        needs_migration = (
            "raw_body_retained" not in webhook_columns
            or unsupported_columns == legacy_unsupported
            or raw_table_present
        )
        boundary = self.connection.execute(
            "SELECT schema_version, legacy_vacuum_complete FROM privacy_boundary WHERE singleton = 1"
        ).fetchone()
        if boundary is not None and boundary["schema_version"] != 2:
            raise StoreError("WhatsApp inbox privacy-boundary version is unsupported")
        try:
            if needs_migration:
                self.connection.execute("BEGIN IMMEDIATE")
                if "raw_body_retained" not in webhook_columns:
                    self.connection.execute(
                        """ALTER TABLE webhook_evidence ADD COLUMN raw_body_retained INTEGER NOT NULL
                           DEFAULT 0 CHECK(raw_body_retained = 0)"""
                    )
                migrated_unsupported = 0
                if unsupported_columns == legacy_unsupported:
                    rows = self.connection.execute(
                        """SELECT payload_sha256, message_id, sender_sha256, message_type, reason
                           FROM unsupported_evidence"""
                    ).fetchall()
                    self.connection.execute(
                        """CREATE TABLE unsupported_evidence_privacy_v2 (
                               payload_sha256 TEXT NOT NULL REFERENCES webhook_evidence(payload_sha256),
                               message_id_sha256 TEXT NOT NULL CHECK(length(message_id_sha256) = 64),
                               sender_sha256 TEXT NOT NULL CHECK(length(sender_sha256) = 64),
                               message_type TEXT NOT NULL,
                               reason TEXT NOT NULL,
                               PRIMARY KEY(payload_sha256, message_id_sha256, reason)
                           )"""
                    )
                    for row in rows:
                        self.connection.execute(
                            """INSERT INTO unsupported_evidence_privacy_v2
                               (payload_sha256, message_id_sha256, sender_sha256, message_type, reason)
                               VALUES (?, ?, ?, ?, ?)""",
                            (
                                row["payload_sha256"],
                                _digest(row["message_id"]),
                                row["sender_sha256"],
                                row["message_type"],
                                row["reason"],
                            ),
                        )
                    migrated_unsupported = len(rows)
                    self.connection.execute("DROP TRIGGER IF EXISTS unsupported_evidence_immutable_update")
                    self.connection.execute("DROP TRIGGER IF EXISTS unsupported_evidence_immutable_delete")
                    self.connection.execute("DROP TABLE unsupported_evidence")
                    self.connection.execute(
                        "ALTER TABLE unsupported_evidence_privacy_v2 RENAME TO unsupported_evidence"
                    )
                removed_raw = 0
                if raw_table_present:
                    removed_raw = self.connection.execute("SELECT COUNT(*) FROM raw_webhook").fetchone()[0]
                    self.connection.execute("DROP TRIGGER IF EXISTS raw_webhook_immutable_update")
                    self.connection.execute("DELETE FROM raw_webhook")
                    self.connection.execute("DROP TABLE raw_webhook")
                self.connection.execute(
                    """INSERT INTO privacy_boundary(singleton, schema_version, legacy_vacuum_complete)
                       VALUES (1, 2, 0)
                       ON CONFLICT(singleton) DO UPDATE SET
                           schema_version = excluded.schema_version,
                           legacy_vacuum_complete = excluded.legacy_vacuum_complete"""
                )
                self._audit(
                    "privacy_schema_migrated",
                    now=int(time.time()),
                    message_id=None,
                    details={
                        "legacy_raw_rows_removed": removed_raw,
                        "unsupported_identifiers_hashed": migrated_unsupported,
                    },
                )
                self.connection.execute("COMMIT")
                boundary = self.connection.execute(
                    "SELECT schema_version, legacy_vacuum_complete FROM privacy_boundary WHERE singleton = 1"
                ).fetchone()
            elif boundary is None:
                self.connection.execute(
                    "INSERT INTO privacy_boundary VALUES (1, 2, 1)"
                )
                boundary = self.connection.execute(
                    "SELECT schema_version, legacy_vacuum_complete FROM privacy_boundary WHERE singleton = 1"
                ).fetchone()
            if boundary is None or boundary["schema_version"] != 2:
                raise StoreError("WhatsApp inbox privacy boundary is missing")
            if boundary["legacy_vacuum_complete"] == 0:
                self.connection.execute("VACUUM")
                self.connection.execute(
                    "UPDATE privacy_boundary SET legacy_vacuum_complete = 1 WHERE singleton = 1"
                )
        except (sqlite3.Error, StoreError) as exc:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            if isinstance(exc, StoreError):
                raise
            raise StoreError("WhatsApp inbox privacy migration failed") from exc

    def _audit(self, event_type: str, *, now: int, message_id: str | None, details: dict[str, Any]) -> None:
        if not event_type or len(event_type) > 96:
            raise StoreError("audit event type is invalid")
        details_json = _canonical(details)
        row = self.connection.execute(
            "SELECT event_sha256 FROM audit_event ORDER BY sequence DESC LIMIT 1"
        ).fetchone()
        previous = row["event_sha256"] if row else "0" * 64
        material = _canonical(
            {
                "details": details,
                "event_type": event_type,
                "message_id": message_id,
                "occurred_at": now,
                "previous_sha256": previous,
            }
        )
        event_hash = _digest(material)
        self.connection.execute(
            """INSERT INTO audit_event
               (occurred_at, event_type, message_id, details_json, previous_sha256, event_sha256)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (now, event_type, message_id, details_json, previous, event_hash),
        )

    @staticmethod
    def _message_identity(message: InboundMessage, identity: Identity, registry_sha256: str) -> tuple[Any, ...]:
        body_bytes = message.body.encode("utf-8")
        return (
            _digest(message.sender_wa_id),
            message.phone_number_id,
            message.source_timestamp,
            _digest(body_bytes),
            len(body_bytes),
            identity.actor_id,
            identity.company_id,
            identity.role,
            identity.locale,
            registry_sha256,
        )

    def _apply_delivery_status(
        self,
        *,
        provider_message_id: str,
        status: str,
        source_timestamp: int,
        now: int,
    ) -> bool:
        status_rank = {"sent": 2, "delivered": 3, "read": 4, "failed": 5}.get(status, 1)
        cursor = self.connection.execute(
            """UPDATE message_state
               SET delivery_status = ?, delivery_status_timestamp = ?, delivery_status_rank = ?, updated_at = ?
               WHERE provider_message_id = ?
                 AND (
                   delivery_status_timestamp IS NULL
                   OR delivery_status_timestamp < ?
                   OR (
                     delivery_status_timestamp = ?
                     AND (
                       delivery_status_rank < ?
                       OR (delivery_status_rank = ? AND delivery_status < ?)
                     )
                   )
                 )""",
            (
                status,
                source_timestamp,
                status_rank,
                now,
                provider_message_id,
                source_timestamp,
                source_timestamp,
                status_rank,
                status_rank,
                status,
            ),
        )
        if cursor.rowcount != 1:
            return False
        row = self.connection.execute(
            "SELECT message_id FROM message_state WHERE provider_message_id = ?", (provider_message_id,)
        ).fetchone()
        if row is None:
            raise StoreError("applied WhatsApp delivery status lost its message identity")
        self._audit(
            "delivery_status_applied",
            now=now,
            message_id=row["message_id"],
            details={
                "provider_message_id_sha256": _digest(provider_message_id),
                "source_timestamp": source_timestamp,
                "status": status,
            },
        )
        return True

    def ingest(
        self,
        body: bytes,
        batch: WebhookBatch,
        registry: IdentityRegistry,
        *,
        now: int | None = None,
    ) -> IngestResult:
        received_at = int(now if now is not None else time.time())
        if received_at <= 0 or _digest(body) != batch.payload_sha256 or len(body) != batch.byte_count:
            raise StoreError("webhook evidence does not match the normalized batch")
        expires_at = received_at + registry.retention_days * 86_400
        admitted = 0
        duplicate = 0
        unsupported_count = len(batch.unsupported)
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            prior_webhook = self.connection.execute(
                "SELECT * FROM webhook_evidence WHERE payload_sha256 = ?", (batch.payload_sha256,)
            ).fetchone()
            expected_webhook = (
                batch.byte_count,
                len(batch.messages),
                len(batch.statuses),
                len(batch.unsupported),
                registry.sha256,
                0,
            )
            if prior_webhook is None:
                self.connection.execute(
                    """INSERT INTO webhook_evidence
                       (payload_sha256, received_at, byte_count, message_count, status_count,
                        unsupported_count, registry_sha256, raw_body_retained)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (batch.payload_sha256, received_at, *expected_webhook),
                )
            elif tuple(prior_webhook[key] for key in (
                "byte_count", "message_count", "status_count", "unsupported_count", "registry_sha256",
                "raw_body_retained",
            )) != expected_webhook:
                raise StoreError("duplicate webhook evidence conflicts with its first receipt")

            for item in batch.unsupported:
                self.connection.execute(
                    """INSERT OR IGNORE INTO unsupported_evidence
                       (payload_sha256, message_id_sha256, sender_sha256, message_type, reason)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        batch.payload_sha256,
                        _digest(item.message_id),
                        _digest(item.sender_wa_id),
                        item.message_type,
                        item.reason,
                    ),
                )
            for status in batch.statuses:
                self.connection.execute(
                    """INSERT OR IGNORE INTO delivery_status_evidence
                       (payload_sha256, provider_message_id, recipient_sha256, status, source_timestamp)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        batch.payload_sha256,
                        status.provider_message_id,
                        _digest(status.recipient_wa_id),
                        status.status,
                        status.source_timestamp,
                    ),
                )
                self._apply_delivery_status(
                    provider_message_id=status.provider_message_id,
                    status=status.status,
                    source_timestamp=status.source_timestamp,
                    now=received_at,
                )

            for message in batch.messages:
                identity = registry.identity_for(message.sender_wa_id)
                if identity is None:
                    unsupported_count += 1
                    self.connection.execute(
                        """INSERT OR IGNORE INTO unsupported_evidence
                           (payload_sha256, message_id_sha256, sender_sha256, message_type, reason)
                           VALUES (?, ?, ?, 'text', 'sender_not_registered')""",
                        (batch.payload_sha256, _digest(message.message_id), _digest(message.sender_wa_id)),
                    )
                    continue
                expected = self._message_identity(message, identity, registry.sha256)
                prior = self.connection.execute(
                    "SELECT * FROM message_evidence WHERE message_id = ?", (message.message_id,)
                ).fetchone()
                if prior is not None:
                    actual = tuple(
                        prior[key]
                        for key in (
                            "sender_sha256",
                            "phone_number_id",
                            "source_timestamp",
                            "body_sha256",
                            "body_byte_count",
                            "actor_id",
                            "company_id",
                            "role",
                            "locale",
                            "registry_sha256",
                        )
                    )
                    if actual != expected:
                        raise StoreError("duplicate WhatsApp message identity has conflicting evidence")
                    duplicate += 1
                    continue
                self.connection.execute(
                    """INSERT INTO message_evidence
                       (message_id, payload_sha256, sender_sha256, phone_number_id, source_timestamp,
                        body_sha256, body_byte_count, actor_id, company_id, role, locale,
                        registry_sha256, received_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (message.message_id, batch.payload_sha256, *expected, received_at),
                )
                self.connection.execute(
                    """INSERT INTO message_payload (message_id, sender_wa_id, body, expires_at)
                       VALUES (?, ?, ?, ?)""",
                    (message.message_id, message.sender_wa_id, message.body, expires_at),
                )
                self.connection.execute(
                    """INSERT INTO message_state
                       (message_id, state, next_attempt_at, updated_at) VALUES (?, 'queued', ?, ?)""",
                    (message.message_id, received_at, received_at),
                )
                self._audit(
                    "message_admitted",
                    now=received_at,
                    message_id=message.message_id,
                    details={
                        "body_sha256": expected[3],
                        "company_id": identity.company_id,
                        "registry_sha256": registry.sha256,
                        "sender_sha256": _digest(message.sender_wa_id),
                    },
                )
                admitted += 1

            self._audit(
                "webhook_ingested",
                now=received_at,
                message_id=None,
                details={
                    "admitted": admitted,
                    "duplicate": duplicate,
                    "payload_sha256": batch.payload_sha256,
                    "statuses": len(batch.statuses),
                    "unsupported": unsupported_count,
                },
            )
            self.connection.execute("COMMIT")
            self._verify_storage_boundary()
        except (sqlite3.Error, StoreError) as exc:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            if isinstance(exc, StoreError):
                raise
            raise StoreError("WhatsApp webhook evidence could not be persisted") from exc
        return IngestResult(batch.payload_sha256, admitted, duplicate, unsupported_count, len(batch.statuses))

    def recover_expired_leases(self, *, now: int | None = None) -> tuple[int, int]:
        timestamp = int(now if now is not None else time.time())
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            planning = self.connection.execute(
                """SELECT message_id FROM message_state
                   WHERE state = 'planning' AND lease_expires_at <= ?""",
                (timestamp,),
            ).fetchall()
            sending = self.connection.execute(
                """SELECT message_id FROM message_state
                   WHERE state = 'sending' AND lease_expires_at <= ?""",
                (timestamp,),
            ).fetchall()
            self.connection.execute(
                """UPDATE message_state SET state = 'retry', lease_token = NULL, lease_expires_at = NULL,
                   next_attempt_at = ?, last_error_code = 'planning_lease_expired', updated_at = ?
                   WHERE state = 'planning' AND lease_expires_at <= ?""",
                (timestamp, timestamp, timestamp),
            )
            self.connection.execute(
                """UPDATE message_state SET state = 'delivery_unknown', lease_token = NULL,
                   lease_expires_at = NULL, last_error_code = 'sending_lease_expired', updated_at = ?
                   WHERE state = 'sending' AND lease_expires_at <= ?""",
                (timestamp, timestamp),
            )
            for row in planning:
                self._audit(
                    "planning_lease_recovered", now=timestamp, message_id=row["message_id"], details={"retry": True}
                )
            for row in sending:
                self._audit(
                    "send_delivery_unknown",
                    now=timestamp,
                    message_id=row["message_id"],
                    details={"retry": False, "reason": "lease_expired"},
                )
            self.connection.execute("COMMIT")
            return len(planning), len(sending)
        except sqlite3.Error as exc:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise StoreError("expired WhatsApp leases could not be recovered") from exc

    def claim_message(self, *, now: int | None = None, lease_seconds: int = 120) -> ClaimedMessage | None:
        timestamp = int(now if now is not None else time.time())
        if not 10 <= lease_seconds <= 600:
            raise StoreError("planning lease must be between 10 and 600 seconds")
        self.recover_expired_leases(now=timestamp)
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            row = self.connection.execute(
                """SELECT e.*, p.sender_wa_id, p.body, p.expires_at, s.attempt_count
                   FROM message_state s
                   JOIN message_evidence e USING(message_id)
                   LEFT JOIN message_payload p USING(message_id)
                   WHERE (s.state = 'queued' OR (s.state = 'retry' AND s.response_sha256 IS NULL))
                     AND s.next_attempt_at <= ?
                   ORDER BY e.source_timestamp, e.message_id LIMIT 1""",
                (timestamp,),
            ).fetchone()
            if row is None:
                self.connection.execute("COMMIT")
                return None
            if row["body"] is None or row["expires_at"] <= timestamp:
                self.connection.execute(
                    """UPDATE message_state SET state = 'expired', lease_token = NULL,
                       lease_expires_at = NULL, last_error_code = 'payload_expired', updated_at = ?
                       WHERE message_id = ?""",
                    (timestamp, row["message_id"]),
                )
                self._audit(
                    "message_expired",
                    now=timestamp,
                    message_id=row["message_id"],
                    details={"body_sha256": row["body_sha256"]},
                )
                self.connection.execute("COMMIT")
                return None
            token = uuid.uuid4().hex
            attempt_count = row["attempt_count"] + 1
            self.connection.execute(
                """UPDATE message_state SET state = 'planning', attempt_count = ?, lease_token = ?,
                   lease_expires_at = ?, updated_at = ? WHERE message_id = ?""",
                (attempt_count, token, timestamp + lease_seconds, timestamp, row["message_id"]),
            )
            self._audit(
                "message_claimed",
                now=timestamp,
                message_id=row["message_id"],
                details={"attempt_count": attempt_count},
            )
            self.connection.execute("COMMIT")
            return ClaimedMessage(
                message_id=row["message_id"],
                sender_wa_id=row["sender_wa_id"],
                phone_number_id=row["phone_number_id"],
                source_timestamp=row["source_timestamp"],
                body=row["body"],
                body_sha256=row["body_sha256"],
                actor_id=row["actor_id"],
                company_id=row["company_id"],
                role=row["role"],
                locale=row["locale"],
                registry_sha256=row["registry_sha256"],
                payload_expires_at=row["expires_at"],
                lease_token=token,
                attempt_count=attempt_count,
            )
        except sqlite3.Error as exc:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise StoreError("WhatsApp message could not be claimed") from exc

    def schedule_retry(
        self,
        message_id: str,
        lease_token: str,
        *,
        error_code: str,
        retry_at: int,
        now: int | None = None,
    ) -> None:
        timestamp = int(now if now is not None else time.time())
        code = _validate_error_code(error_code)
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            cursor = self.connection.execute(
                """UPDATE message_state SET state = 'retry', next_attempt_at = ?, lease_token = NULL,
                   lease_expires_at = NULL, last_error_code = ?, updated_at = ?
                   WHERE message_id = ? AND state IN ('planning', 'sending') AND lease_token = ?""",
                (max(timestamp, retry_at), code, timestamp, message_id, lease_token),
            )
            if cursor.rowcount != 1:
                raise StoreError("WhatsApp retry lease does not match")
            self._audit("message_retry_scheduled", now=timestamp, message_id=message_id, details={"error_code": code})
            self.connection.execute("COMMIT")
        except (sqlite3.Error, StoreError) as exc:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            if isinstance(exc, StoreError):
                raise
            raise StoreError("WhatsApp retry state could not be persisted") from exc

    def mark_failed(
        self,
        message_id: str,
        lease_token: str,
        *,
        error_code: str,
        now: int | None = None,
    ) -> None:
        timestamp = int(now if now is not None else time.time())
        code = _validate_error_code(error_code)
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            cursor = self.connection.execute(
                """UPDATE message_state SET state = 'failed', lease_token = NULL, lease_expires_at = NULL,
                   last_error_code = ?, updated_at = ?
                   WHERE message_id = ? AND state IN ('planning', 'sending') AND lease_token = ?""",
                (code, timestamp, message_id, lease_token),
            )
            if cursor.rowcount != 1:
                raise StoreError("WhatsApp failure lease does not match")
            self._audit("message_failed", now=timestamp, message_id=message_id, details={"error_code": code})
            self.connection.execute("COMMIT")
        except (sqlite3.Error, StoreError) as exc:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            if isinstance(exc, StoreError):
                raise
            raise StoreError("WhatsApp failure state could not be persisted") from exc

    def save_response(
        self,
        claimed: ClaimedMessage,
        response_body: str,
        *,
        expires_at: int,
        now: int | None = None,
    ) -> str:
        timestamp = int(now if now is not None else time.time())
        if not isinstance(response_body, str) or not response_body.strip() or len(response_body) > 4_096:
            raise StoreError("WhatsApp response is empty or too large")
        response_sha256 = _digest(response_body)
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            cursor = self.connection.execute(
                """UPDATE message_state SET state = 'ready', lease_token = NULL, lease_expires_at = NULL,
                   response_sha256 = ?, last_error_code = NULL, updated_at = ?
                   WHERE message_id = ? AND state = 'planning' AND lease_token = ?""",
                (response_sha256, timestamp, claimed.message_id, claimed.lease_token),
            )
            if cursor.rowcount != 1:
                raise StoreError("WhatsApp planning lease does not match")
            self.connection.execute(
                """INSERT INTO response_payload (message_id, recipient_wa_id, body, expires_at)
                   VALUES (?, ?, ?, ?)""",
                (claimed.message_id, claimed.sender_wa_id, response_body, expires_at),
            )
            self._audit(
                "response_prepared",
                now=timestamp,
                message_id=claimed.message_id,
                details={"response_sha256": response_sha256},
            )
            self.connection.execute("COMMIT")
        except (sqlite3.Error, StoreError) as exc:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            if isinstance(exc, StoreError):
                raise
            raise StoreError("WhatsApp response could not be preserved") from exc
        return response_sha256

    def claim_response(self, *, now: int | None = None, lease_seconds: int = 120) -> ReadyResponse | None:
        timestamp = int(now if now is not None else time.time())
        if not 10 <= lease_seconds <= 600:
            raise StoreError("send lease must be between 10 and 600 seconds")
        self.recover_expired_leases(now=timestamp)
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            row = self.connection.execute(
                """SELECT e.message_id, s.response_sha256, s.send_attempt_count,
                          p.recipient_wa_id, p.body, p.expires_at
                   FROM message_state s JOIN message_evidence e USING(message_id)
                   LEFT JOIN response_payload p USING(message_id)
                   WHERE (s.state = 'ready' OR (s.state = 'retry' AND s.response_sha256 IS NOT NULL))
                     AND s.next_attempt_at <= ?
                   ORDER BY e.source_timestamp, e.message_id LIMIT 1""",
                (timestamp,),
            ).fetchone()
            if row is None:
                self.connection.execute("COMMIT")
                return None
            if (
                row["body"] is None
                or row["recipient_wa_id"] is None
                or WA_ID.fullmatch(row["recipient_wa_id"]) is None
                or row["expires_at"] <= timestamp
                or _digest(row["body"]) != row["response_sha256"]
            ):
                self.connection.execute(
                    """UPDATE message_state SET state = 'failed', last_error_code = 'response_unavailable',
                       updated_at = ? WHERE message_id = ?""",
                    (timestamp, row["message_id"]),
                )
                self._audit(
                    "message_failed",
                    now=timestamp,
                    message_id=row["message_id"],
                    details={"error_code": "response_unavailable"},
                )
                self.connection.execute("COMMIT")
                return None
            token = uuid.uuid4().hex
            send_attempt_count = row["send_attempt_count"] + 1
            self.connection.execute(
                """UPDATE message_state SET state = 'sending', send_attempt_count = ?, lease_token = ?,
                   lease_expires_at = ?, updated_at = ? WHERE message_id = ?""",
                (send_attempt_count, token, timestamp + lease_seconds, timestamp, row["message_id"]),
            )
            self._audit(
                "send_started",
                now=timestamp,
                message_id=row["message_id"],
                details={"send_attempt": send_attempt_count},
            )
            self.connection.execute("COMMIT")
            return ReadyResponse(
                message_id=row["message_id"],
                sender_wa_id=row["recipient_wa_id"],
                response_body=row["body"],
                response_sha256=row["response_sha256"],
                lease_token=token,
                send_attempt_count=send_attempt_count,
            )
        except sqlite3.Error as exc:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise StoreError("WhatsApp response could not be claimed") from exc

    def mark_sent(
        self,
        response: ReadyResponse,
        provider_message_id: str,
        *,
        now: int | None = None,
    ) -> None:
        timestamp = int(now if now is not None else time.time())
        if not provider_message_id or len(provider_message_id) > 256:
            raise StoreError("WhatsApp provider message identity is invalid")
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            cursor = self.connection.execute(
                """UPDATE message_state SET state = 'sent', provider_message_id = ?, lease_token = NULL,
                   lease_expires_at = NULL, last_error_code = NULL, updated_at = ?
                   WHERE message_id = ? AND state = 'sending' AND lease_token = ?""",
                (provider_message_id, timestamp, response.message_id, response.lease_token),
            )
            if cursor.rowcount != 1:
                raise StoreError("WhatsApp send lease does not match")
            latest_status = self.connection.execute(
                """SELECT status, source_timestamp FROM delivery_status_evidence
                   WHERE provider_message_id = ?
                   ORDER BY source_timestamp DESC, status DESC LIMIT 1""",
                (provider_message_id,),
            ).fetchone()
            if latest_status is not None:
                self._apply_delivery_status(
                    provider_message_id=provider_message_id,
                    status=latest_status["status"],
                    source_timestamp=latest_status["source_timestamp"],
                    now=timestamp,
                )
            self._audit(
                "message_sent",
                now=timestamp,
                message_id=response.message_id,
                details={"provider_message_id_sha256": _digest(provider_message_id)},
            )
            self.connection.execute("COMMIT")
        except (sqlite3.Error, StoreError) as exc:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            if isinstance(exc, StoreError):
                raise
            raise StoreError("WhatsApp sent state could not be persisted") from exc

    def mark_delivery_unknown(
        self,
        response: ReadyResponse,
        *,
        error_code: str,
        now: int | None = None,
    ) -> None:
        timestamp = int(now if now is not None else time.time())
        code = _validate_error_code(error_code)
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            cursor = self.connection.execute(
                """UPDATE message_state SET state = 'delivery_unknown', lease_token = NULL,
                   lease_expires_at = NULL, last_error_code = ?, updated_at = ?
                   WHERE message_id = ? AND state = 'sending' AND lease_token = ?""",
                (code, timestamp, response.message_id, response.lease_token),
            )
            if cursor.rowcount != 1:
                raise StoreError("WhatsApp send lease does not match")
            self._audit(
                "send_delivery_unknown",
                now=timestamp,
                message_id=response.message_id,
                details={"error_code": code, "retry": False},
            )
            self.connection.execute("COMMIT")
        except (sqlite3.Error, StoreError) as exc:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            if isinstance(exc, StoreError):
                raise
            raise StoreError("WhatsApp uncertain-delivery state could not be persisted") from exc

    def purge_expired(self, *, now: int | None = None) -> dict[str, int]:
        timestamp = int(now if now is not None else time.time())
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            self.connection.execute(
                """UPDATE message_state SET state = 'expired', last_error_code = 'retention_expired',
                   lease_token = NULL, lease_expires_at = NULL, updated_at = ?
                   WHERE message_id IN (
                       SELECT message_id FROM message_payload WHERE expires_at <= ?
                   ) AND state NOT IN ('sent','failed','delivery_unknown','expired')""",
                (timestamp, timestamp),
            )
            counts: dict[str, int] = {}
            for table in ("response_payload", "message_payload"):
                cursor = self.connection.execute(f"DELETE FROM {table} WHERE expires_at <= ?", (timestamp,))
                counts[table] = cursor.rowcount
            if any(counts.values()):
                self._audit("retention_purge", now=timestamp, message_id=None, details=counts)
            self.connection.execute("COMMIT")
            self._verify_storage_boundary()
            return counts
        except (sqlite3.Error, StoreError) as exc:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            if isinstance(exc, StoreError):
                raise
            raise StoreError("WhatsApp retention purge failed") from exc

    def state_for(self, message_id: str) -> dict[str, Any] | None:
        row = self.connection.execute("SELECT * FROM message_state WHERE message_id = ?", (message_id,)).fetchone()
        return dict(row) if row else None

    def counts(self) -> dict[str, int]:
        return {
            table: self.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in (
                "webhook_evidence",
                "message_evidence",
                "message_payload",
                "unsupported_evidence",
                "delivery_status_evidence",
                "message_state",
                "response_payload",
                "audit_event",
            )
        }
