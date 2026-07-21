"""Owner-only incremental bank cursor and immutable normalized read model."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import stat
import threading
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .client import BankFetchResult
from .errors import BankSyncError
from .inbox import BankInboxReceipt
from .onboarding import canonical_json
from .reconciliation import BankReconciliation

SCHEMA_VERSION = 2
MINIMUM_LEASE_SECONDS = 60
MAXIMUM_LEASE_SECONDS = 4 * 60 * 60


@dataclass(frozen=True)
class RunLease:
    run_id: str
    created: bool
    already_complete: bool
    cursor_before: str | None
    from_date: str
    to_date: str
    attempt_count: int


class BankSyncRepository:
    def __init__(self, path: Path, *, create: bool = True) -> None:
        expanded = Path(path).expanduser()
        if not expanded.is_absolute() or expanded.is_symlink() or expanded.parent.is_symlink():
            raise BankSyncError("state_path_invalid", "bank sync state path must be absolute and non-symbolic")
        self.path = Path(os.path.abspath(str(expanded)))
        self._lock = threading.RLock()
        self._prepare(create=create)
        if create:
            self._initialize()
        self._verify_schema()

    def _prepare(self, *, create: bool) -> None:
        parent = self.path.parent
        if not parent.exists():
            if not create:
                raise BankSyncError("state_missing", "bank sync state database does not exist")
            grandparent = os.lstat(parent.parent)
            if (
                not stat.S_ISDIR(grandparent.st_mode)
                or stat.S_ISLNK(grandparent.st_mode)
                or grandparent.st_uid != os.getuid()
                or stat.S_IMODE(grandparent.st_mode) & 0o077
            ):
                raise BankSyncError("state_parent_unsafe", "bank sync state parent must be owner-only")
            parent.mkdir(mode=0o700)
        metadata = os.lstat(parent)
        if (
            not stat.S_ISDIR(metadata.st_mode)
            or stat.S_ISLNK(metadata.st_mode)
            or metadata.st_uid != os.getuid()
            or stat.S_IMODE(metadata.st_mode) & 0o077
        ):
            raise BankSyncError("state_parent_unsafe", "bank sync state parent must be owner-only")
        if not self.path.exists():
            if not create:
                raise BankSyncError("state_missing", "bank sync state database does not exist")
            flags = os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, "O_CLOEXEC", 0)
            flags |= getattr(os, "O_NOFOLLOW", 0)
            descriptor = os.open(self.path, flags, 0o600)
            os.close(descriptor)
        file_metadata = os.lstat(self.path)
        if (
            not stat.S_ISREG(file_metadata.st_mode)
            or stat.S_ISLNK(file_metadata.st_mode)
            or file_metadata.st_uid != os.getuid()
            or stat.S_IMODE(file_metadata.st_mode) != 0o600
        ):
            raise BankSyncError("state_permissions", "bank sync state database must be mode 0600")

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA trusted_schema=OFF")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute("PRAGMA busy_timeout=10000")
        return connection

    def _connect_readonly(self) -> sqlite3.Connection:
        encoded = urllib.parse.quote(str(self.path), safe="/")
        connection = sqlite3.connect(
            f"file:{encoded}?mode=ro",
            uri=True,
            timeout=10.0,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA trusted_schema=OFF")
        connection.execute("PRAGMA query_only=ON")
        connection.execute("PRAGMA busy_timeout=10000")
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            metadata_exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_metadata'"
            ).fetchone()
            existing_versions = (
                [
                    int(row["schema_version"])
                    for row in connection.execute(
                        "SELECT schema_version FROM schema_metadata ORDER BY schema_version"
                    ).fetchall()
                ]
                if metadata_exists
                else []
            )
            if existing_versions not in ([], [1], [SCHEMA_VERSION]):
                raise BankSyncError("state_schema_version", "bank sync state schema version differs")
            if existing_versions == [1]:
                self._verify_v1_schema(connection)
            connection.executescript(
                """
                PRAGMA journal_mode=DELETE;
                CREATE TABLE IF NOT EXISTS schema_metadata (
                    schema_version INTEGER PRIMARY KEY
                );
                CREATE TABLE IF NOT EXISTS sync_runs (
                    run_id TEXT PRIMARY KEY,
                    profile_binding_sha256 TEXT NOT NULL,
                    contract_sha256 TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    from_date TEXT NOT NULL,
                    to_date TEXT NOT NULL,
                    cursor_before TEXT,
                    cursor_after TEXT,
                    status TEXT NOT NULL CHECK(status IN ('running', 'complete', 'failed')),
                    attempt_count INTEGER NOT NULL CHECK(attempt_count BETWEEN 1 AND 10),
                    started_at TEXT NOT NULL,
                    lease_expires_at TEXT NOT NULL,
                    finished_at TEXT,
                    bundle_id TEXT,
                    manifest_sha256 TEXT,
                    content_sha256 TEXT,
                    reconciliation_sha256 TEXT,
                    error_code TEXT,
                    error_fingerprint TEXT,
                    UNIQUE(profile_binding_sha256, idempotency_key)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS one_running_bank_profile
                    ON sync_runs(profile_binding_sha256) WHERE status='running';
                CREATE TABLE IF NOT EXISTS acquisition_cursors (
                    profile_binding_sha256 TEXT PRIMARY KEY,
                    cursor_date TEXT NOT NULL,
                    generation INTEGER NOT NULL CHECK(generation > 0),
                    changed_at TEXT NOT NULL,
                    run_id TEXT NOT NULL REFERENCES sync_runs(run_id)
                );
                CREATE TABLE IF NOT EXISTS account_versions (
                    version_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile_binding_sha256 TEXT NOT NULL,
                    source_account_id TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    run_id TEXT NOT NULL REFERENCES sync_runs(run_id),
                    payload_json TEXT NOT NULL,
                    UNIQUE(profile_binding_sha256, source_account_id, content_hash)
                );
                CREATE TABLE IF NOT EXISTS transaction_versions (
                    version_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile_binding_sha256 TEXT NOT NULL,
                    source_transaction_id TEXT NOT NULL,
                    source_account_id TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    run_id TEXT NOT NULL REFERENCES sync_runs(run_id),
                    payload_json TEXT NOT NULL,
                    UNIQUE(profile_binding_sha256, source_transaction_id, content_hash)
                );
                CREATE INDEX IF NOT EXISTS transaction_versions_account
                    ON transaction_versions(profile_binding_sha256, source_account_id, version_id);
                CREATE TABLE IF NOT EXISTS run_account_versions (
                    run_id TEXT NOT NULL REFERENCES sync_runs(run_id),
                    version_id INTEGER NOT NULL REFERENCES account_versions(version_id),
                    PRIMARY KEY(run_id, version_id)
                );
                CREATE TABLE IF NOT EXISTS run_transaction_versions (
                    run_id TEXT NOT NULL REFERENCES sync_runs(run_id),
                    version_id INTEGER NOT NULL REFERENCES transaction_versions(version_id),
                    PRIMARY KEY(run_id, version_id)
                );
                CREATE TABLE IF NOT EXISTS projection_exports (
                    run_id TEXT PRIMARY KEY REFERENCES sync_runs(run_id),
                    projection_sha256 TEXT NOT NULL UNIQUE,
                    public_key_sha256 TEXT NOT NULL,
                    exported_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sync_issues (
                    issue_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL REFERENCES sync_runs(run_id),
                    code TEXT NOT NULL,
                    fingerprint TEXT NOT NULL UNIQUE,
                    occurred_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    action TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    fingerprint TEXT NOT NULL UNIQUE
                );
                CREATE TRIGGER IF NOT EXISTS account_versions_no_update
                    BEFORE UPDATE ON account_versions BEGIN SELECT RAISE(ABORT, 'account_versions immutable'); END;
                CREATE TRIGGER IF NOT EXISTS account_versions_no_delete
                    BEFORE DELETE ON account_versions BEGIN SELECT RAISE(ABORT, 'account_versions immutable'); END;
                CREATE TRIGGER IF NOT EXISTS transaction_versions_no_update
                    BEFORE UPDATE ON transaction_versions BEGIN SELECT RAISE(ABORT, 'transaction_versions immutable'); END;
                CREATE TRIGGER IF NOT EXISTS transaction_versions_no_delete
                    BEFORE DELETE ON transaction_versions BEGIN SELECT RAISE(ABORT, 'transaction_versions immutable'); END;
                CREATE TRIGGER IF NOT EXISTS run_account_versions_no_update
                    BEFORE UPDATE ON run_account_versions BEGIN SELECT RAISE(ABORT, 'run_account_versions immutable'); END;
                CREATE TRIGGER IF NOT EXISTS run_account_versions_no_delete
                    BEFORE DELETE ON run_account_versions BEGIN SELECT RAISE(ABORT, 'run_account_versions immutable'); END;
                CREATE TRIGGER IF NOT EXISTS run_transaction_versions_no_update
                    BEFORE UPDATE ON run_transaction_versions BEGIN SELECT RAISE(ABORT, 'run_transaction_versions immutable'); END;
                CREATE TRIGGER IF NOT EXISTS run_transaction_versions_no_delete
                    BEFORE DELETE ON run_transaction_versions BEGIN SELECT RAISE(ABORT, 'run_transaction_versions immutable'); END;
                CREATE TRIGGER IF NOT EXISTS projection_exports_no_update
                    BEFORE UPDATE ON projection_exports BEGIN SELECT RAISE(ABORT, 'projection_exports immutable'); END;
                CREATE TRIGGER IF NOT EXISTS projection_exports_no_delete
                    BEFORE DELETE ON projection_exports BEGIN SELECT RAISE(ABORT, 'projection_exports immutable'); END;
                CREATE TRIGGER IF NOT EXISTS sync_issues_no_update
                    BEFORE UPDATE ON sync_issues BEGIN SELECT RAISE(ABORT, 'sync_issues immutable'); END;
                CREATE TRIGGER IF NOT EXISTS sync_issues_no_delete
                    BEFORE DELETE ON sync_issues BEGIN SELECT RAISE(ABORT, 'sync_issues immutable'); END;
                CREATE TRIGGER IF NOT EXISTS audit_events_no_update
                    BEFORE UPDATE ON audit_events BEGIN SELECT RAISE(ABORT, 'audit_events immutable'); END;
                CREATE TRIGGER IF NOT EXISTS audit_events_no_delete
                    BEFORE DELETE ON audit_events BEGIN SELECT RAISE(ABORT, 'audit_events immutable'); END;
                """
            )
            if not existing_versions:
                connection.execute(
                    "INSERT INTO schema_metadata(schema_version) VALUES (?)", (SCHEMA_VERSION,)
                )
            elif existing_versions == [1]:
                connection.execute(
                    "UPDATE schema_metadata SET schema_version=? WHERE schema_version=1",
                    (SCHEMA_VERSION,),
                )
        os.chmod(self.path, 0o600)

    @staticmethod
    def _verify_v1_schema(connection: sqlite3.Connection) -> None:
        expected_tables = {
            "account_versions",
            "acquisition_cursors",
            "audit_events",
            "schema_metadata",
            "sqlite_sequence",
            "sync_issues",
            "sync_runs",
            "transaction_versions",
        }
        expected_triggers = {
            "account_versions_no_delete",
            "account_versions_no_update",
            "audit_events_no_delete",
            "audit_events_no_update",
            "sync_issues_no_delete",
            "sync_issues_no_update",
            "transaction_versions_no_delete",
            "transaction_versions_no_update",
        }
        tables = {
            str(row["name"])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        triggers = {
            str(row["name"])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger'"
            ).fetchall()
        }
        integrity = connection.execute("PRAGMA integrity_check(1)").fetchone()
        if tables != expected_tables or triggers != expected_triggers:
            raise BankSyncError("state_schema_drift", "legacy bank sync state schema inventory differs")
        if integrity is None or integrity[0] != "ok":
            raise BankSyncError("state_integrity_failed", "legacy bank sync state integrity check failed")

    def _verify_schema(self) -> None:
        expected_tables = {
            "account_versions",
            "acquisition_cursors",
            "audit_events",
            "projection_exports",
            "run_account_versions",
            "run_transaction_versions",
            "schema_metadata",
            "sqlite_sequence",
            "sync_issues",
            "sync_runs",
            "transaction_versions",
        }
        expected_triggers = {
            "account_versions_no_delete",
            "account_versions_no_update",
            "audit_events_no_delete",
            "audit_events_no_update",
            "projection_exports_no_delete",
            "projection_exports_no_update",
            "run_account_versions_no_delete",
            "run_account_versions_no_update",
            "run_transaction_versions_no_delete",
            "run_transaction_versions_no_update",
            "sync_issues_no_delete",
            "sync_issues_no_update",
            "transaction_versions_no_delete",
            "transaction_versions_no_update",
        }
        try:
            with self._connect_readonly() as connection:
                versions = connection.execute(
                    "SELECT schema_version FROM schema_metadata ORDER BY schema_version"
                ).fetchall()
                tables = {
                    str(row["name"])
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
                triggers = {
                    str(row["name"])
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='trigger'"
                    ).fetchall()
                }
                integrity = connection.execute("PRAGMA integrity_check(1)").fetchone()
        except sqlite3.Error as exc:
            raise BankSyncError("state_schema_invalid", "bank sync state schema is invalid") from exc
        if [int(row["schema_version"]) for row in versions] != [SCHEMA_VERSION]:
            raise BankSyncError("state_schema_version", "bank sync state schema version differs")
        if tables != expected_tables or triggers != expected_triggers:
            raise BankSyncError("state_schema_drift", "bank sync state schema inventory differs")
        if integrity is None or integrity[0] != "ok":
            raise BankSyncError("state_integrity_failed", "bank sync state integrity check failed")

    @staticmethod
    def _lease_expiry(started_at: str, lease_seconds: int) -> str:
        if (
            isinstance(lease_seconds, bool)
            or not isinstance(lease_seconds, int)
            or not MINIMUM_LEASE_SECONDS <= lease_seconds <= MAXIMUM_LEASE_SECONDS
        ):
            raise BankSyncError("lease_duration_invalid", "bank synchronization lease duration is invalid")
        try:
            parsed = dt.datetime.fromisoformat(started_at.replace("Z", "+00:00"))
        except (AttributeError, ValueError) as exc:
            raise BankSyncError("lease_time_invalid", "bank synchronization lease time is invalid") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise BankSyncError("lease_time_invalid", "bank synchronization lease time lacks timezone")
        normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
        if started_at != normalized.isoformat().replace("+00:00", "Z"):
            raise BankSyncError("lease_time_invalid", "bank synchronization lease time is not canonical")
        return (normalized + dt.timedelta(seconds=lease_seconds)).isoformat().replace("+00:00", "Z")

    @staticmethod
    def _audit(
        connection: sqlite3.Connection,
        *,
        run_id: str,
        occurred_at: str,
        action: str,
        outcome: str,
    ) -> None:
        fingerprint = hashlib.sha256(
            canonical_json(
                {
                    "action": action,
                    "occurred_at": occurred_at,
                    "outcome": outcome,
                    "run_id": run_id,
                }
            ).encode("utf-8")
        ).hexdigest()
        connection.execute(
            "INSERT INTO audit_events(run_id, occurred_at, action, outcome, fingerprint) VALUES (?, ?, ?, ?, ?)",
            (run_id, occurred_at, action, outcome, fingerprint),
        )

    def cursor(self, *, profile_binding_sha256: str) -> str | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT cursor_date FROM acquisition_cursors WHERE profile_binding_sha256=?",
                (profile_binding_sha256,),
            ).fetchone()
        return str(row["cursor_date"]) if row is not None else None

    def begin_run(
        self,
        *,
        profile_binding_sha256: str,
        contract_sha256: str,
        idempotency_key: str,
        from_date: str,
        to_date: str,
        started_at: str,
        maximum_attempts: int,
        lease_seconds: int,
    ) -> RunLease:
        if (
            isinstance(maximum_attempts, bool)
            or not isinstance(maximum_attempts, int)
            or not 1 <= maximum_attempts <= 10
        ):
            raise BankSyncError("retry_limit_invalid", "bank synchronization retry limit is invalid")
        lease_expires_at = self._lease_expiry(started_at, lease_seconds)
        run_identity = f"{profile_binding_sha256}\x1f{idempotency_key}"
        run_id = f"bank-run-{hashlib.sha256(run_identity.encode()).hexdigest()[:32]}"
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor_before = self._cursor_in_connection(connection, profile_binding_sha256)
            running = connection.execute(
                "SELECT * FROM sync_runs WHERE profile_binding_sha256=? AND status='running'",
                (profile_binding_sha256,),
            ).fetchone()
            if running is not None:
                if str(running["lease_expires_at"]) > started_at:
                    raise BankSyncError("sync_already_running", "bank synchronization request is already running")
                expired_code = "sync_lease_expired"
                expired_fingerprint = hashlib.sha256(
                    f"{running['run_id']}\x1f{expired_code}".encode()
                ).hexdigest()
                connection.execute(
                    """
                    UPDATE sync_runs SET status='failed', finished_at=?, error_code=?, error_fingerprint=?
                    WHERE run_id=? AND status='running'
                    """,
                    (started_at, expired_code, expired_fingerprint, running["run_id"]),
                )
                connection.execute(
                    "INSERT OR IGNORE INTO sync_issues(run_id, code, fingerprint, occurred_at) VALUES (?, ?, ?, ?)",
                    (running["run_id"], expired_code, expired_fingerprint, started_at),
                )
                self._audit(
                    connection,
                    run_id=str(running["run_id"]),
                    occurred_at=started_at,
                    action="recover_expired_lease",
                    outcome="failed:sync_lease_expired",
                )
            existing = connection.execute(
                "SELECT * FROM sync_runs WHERE profile_binding_sha256=? AND idempotency_key=?",
                (profile_binding_sha256, idempotency_key),
            ).fetchone()
            if existing is not None:
                if (
                    existing["contract_sha256"] != contract_sha256
                    or existing["to_date"] != to_date
                ):
                    raise BankSyncError(
                        "idempotency_scope_mismatch",
                        "bank synchronization idempotency key was reused for a different request",
                    )
                if existing["status"] == "complete":
                    connection.commit()
                    return RunLease(
                        run_id=str(existing["run_id"]),
                        created=False,
                        already_complete=True,
                        cursor_before=existing["cursor_before"],
                        from_date=str(existing["from_date"]),
                        to_date=str(existing["to_date"]),
                        attempt_count=int(existing["attempt_count"]),
                    )
                if existing["from_date"] != from_date:
                    raise BankSyncError(
                        "idempotency_scope_mismatch",
                        "bank synchronization idempotency key was reused for a different request",
                    )
                if existing["status"] == "running":
                    raise BankSyncError("sync_already_running", "bank synchronization request is already running")
                attempt = int(existing["attempt_count"]) + 1
                if attempt > maximum_attempts:
                    raise BankSyncError("retry_limit_exhausted", "bank synchronization retry limit is exhausted")
                if existing["cursor_before"] != cursor_before:
                    raise BankSyncError("retry_cursor_drift", "bank cursor changed before retry")
                connection.execute(
                    """
                    UPDATE sync_runs SET status='running', attempt_count=?, started_at=?,
                        lease_expires_at=?, finished_at=NULL, error_code=NULL, error_fingerprint=NULL
                    WHERE run_id=?
                    """,
                    (attempt, started_at, lease_expires_at, existing["run_id"]),
                )
                self._audit(
                    connection,
                    run_id=str(existing["run_id"]),
                    occurred_at=started_at,
                    action="retry",
                    outcome="running",
                )
                connection.commit()
                return RunLease(
                    run_id=str(existing["run_id"]),
                    created=False,
                    already_complete=False,
                    cursor_before=cursor_before,
                    from_date=str(existing["from_date"]),
                    to_date=str(existing["to_date"]),
                    attempt_count=attempt,
                )
            connection.execute(
                """
                INSERT INTO sync_runs(
                    run_id, profile_binding_sha256, contract_sha256, idempotency_key,
                    from_date, to_date, cursor_before, status, attempt_count, started_at,
                    lease_expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'running', 1, ?, ?)
                """,
                (
                    run_id,
                    profile_binding_sha256,
                    contract_sha256,
                    idempotency_key,
                    from_date,
                    to_date,
                    cursor_before,
                    started_at,
                    lease_expires_at,
                ),
            )
            self._audit(
                connection,
                run_id=run_id,
                occurred_at=started_at,
                action="enqueue_and_start",
                outcome="running",
            )
            connection.commit()
        return RunLease(
            run_id=run_id,
            created=True,
            already_complete=False,
            cursor_before=cursor_before,
            from_date=from_date,
            to_date=to_date,
            attempt_count=1,
        )

    @staticmethod
    def _cursor_in_connection(connection: sqlite3.Connection, profile_binding_sha256: str) -> str | None:
        row = connection.execute(
            "SELECT cursor_date FROM acquisition_cursors WHERE profile_binding_sha256=?",
            (profile_binding_sha256,),
        ).fetchone()
        return str(row["cursor_date"]) if row is not None else None

    def fail_run(self, *, run_id: str, attempt_count: int, code: str, finished_at: str) -> str:
        fingerprint = hashlib.sha256(f"{run_id}\x1f{code}".encode()).hexdigest()
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status, attempt_count FROM sync_runs WHERE run_id=?", (run_id,)
            ).fetchone()
            if (
                row is None
                or row["status"] != "running"
                or int(row["attempt_count"]) != attempt_count
            ):
                raise BankSyncError("sync_attempt_fenced", "bank synchronization attempt is no longer current")
            connection.execute(
                "UPDATE sync_runs SET status='failed', finished_at=?, error_code=?, error_fingerprint=? WHERE run_id=?",
                (finished_at, code, fingerprint, run_id),
            )
            connection.execute(
                "INSERT OR IGNORE INTO sync_issues(run_id, code, fingerprint, occurred_at) VALUES (?, ?, ?, ?)",
                (run_id, code, fingerprint, finished_at),
            )
            self._audit(
                connection,
                run_id=run_id,
                occurred_at=finished_at,
                action="sync",
                outcome=f"failed:{code}",
            )
            connection.commit()
        return fingerprint

    def publish(
        self,
        *,
        run_id: str,
        profile_binding_sha256: str,
        contract_sha256: str,
        attempt_count: int,
        result: BankFetchResult,
        receipt: BankInboxReceipt,
        reconciliation: BankReconciliation,
        cursor_after: str,
        observed_at: str,
    ) -> dict[str, Any]:
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            run = connection.execute("SELECT * FROM sync_runs WHERE run_id=?", (run_id,)).fetchone()
            if run is None or run["status"] != "running":
                raise BankSyncError("run_state_invalid", "bank synchronization run is not running")
            if run["profile_binding_sha256"] != profile_binding_sha256:
                raise BankSyncError("run_profile_drift", "bank synchronization profile differs")
            if run["contract_sha256"] != contract_sha256:
                raise BankSyncError("run_contract_drift", "bank synchronization contract differs")
            if int(run["attempt_count"]) != attempt_count:
                raise BankSyncError("sync_attempt_fenced", "bank synchronization attempt is no longer current")
            if str(run["lease_expires_at"]) <= observed_at:
                raise BankSyncError("sync_lease_expired", "bank synchronization lease expired before publication")
            current_cursor = self._cursor_in_connection(connection, profile_binding_sha256)
            if current_cursor != run["cursor_before"]:
                raise BankSyncError("cursor_concurrency_conflict", "bank cursor changed during synchronization")
            for account in result.accounts:
                previous = connection.execute(
                    """
                    SELECT content_hash, payload_json
                    FROM account_versions
                    WHERE profile_binding_sha256=? AND source_account_id=?
                    ORDER BY version_id DESC LIMIT 1
                    """,
                    (profile_binding_sha256, account.source_account_id),
                ).fetchone()
                if previous is None or previous["content_hash"] == account.content_hash:
                    continue
                try:
                    previous_as_of = json.loads(previous["payload_json"])["as_of"]
                except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                    raise BankSyncError(
                        "account_version_state_invalid",
                        "previous bank account version state is invalid",
                    ) from exc
                if account.as_of < previous_as_of:
                    raise BankSyncError(
                        "account_version_regression",
                        "bank account source as-of date regressed",
                    )
                if account.as_of == previous_as_of:
                    raise BankSyncError(
                        "account_version_ambiguous",
                        "bank account content differs at the same source as-of date",
                    )
            for transaction in result.transactions:
                previous = connection.execute(
                    """
                    SELECT content_hash, updated_at
                    FROM transaction_versions
                    WHERE profile_binding_sha256=? AND source_transaction_id=?
                    ORDER BY version_id DESC LIMIT 1
                    """,
                    (profile_binding_sha256, transaction.source_transaction_id),
                ).fetchone()
                if previous is None or previous["content_hash"] == transaction.content_hash:
                    continue
                if transaction.updated_at < previous["updated_at"]:
                    raise BankSyncError(
                        "transaction_version_regression",
                        "bank transaction source update timestamp regressed",
                    )
                if transaction.updated_at == previous["updated_at"]:
                    raise BankSyncError(
                        "transaction_version_ambiguous",
                        "bank transaction content differs at the same source update timestamp",
                    )
            account_versions = 0
            transaction_versions = 0
            for account in result.accounts:
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO account_versions(
                        profile_binding_sha256, source_account_id, content_hash,
                        observed_at, run_id, payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        profile_binding_sha256,
                        account.source_account_id,
                        account.content_hash,
                        observed_at,
                        run_id,
                        canonical_json(account.as_payload()),
                    ),
                )
                account_versions += cursor.rowcount
                version = connection.execute(
                    """
                    SELECT version_id FROM account_versions
                    WHERE profile_binding_sha256=? AND source_account_id=? AND content_hash=?
                    """,
                    (
                        profile_binding_sha256,
                        account.source_account_id,
                        account.content_hash,
                    ),
                ).fetchone()
                if version is None:
                    raise BankSyncError("projection_link_missing", "bank account version cannot be linked")
                connection.execute(
                    "INSERT INTO run_account_versions(run_id, version_id) VALUES (?, ?)",
                    (run_id, version["version_id"]),
                )
            for transaction in result.transactions:
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO transaction_versions(
                        profile_binding_sha256, source_transaction_id, source_account_id,
                        content_hash, updated_at, observed_at, run_id, payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        profile_binding_sha256,
                        transaction.source_transaction_id,
                        transaction.source_account_id,
                        transaction.content_hash,
                        transaction.updated_at,
                        observed_at,
                        run_id,
                        canonical_json(transaction.as_payload()),
                    ),
                )
                transaction_versions += cursor.rowcount
                version = connection.execute(
                    """
                    SELECT version_id FROM transaction_versions
                    WHERE profile_binding_sha256=? AND source_transaction_id=? AND content_hash=?
                    """,
                    (
                        profile_binding_sha256,
                        transaction.source_transaction_id,
                        transaction.content_hash,
                    ),
                ).fetchone()
                if version is None:
                    raise BankSyncError("projection_link_missing", "bank transaction version cannot be linked")
                connection.execute(
                    "INSERT INTO run_transaction_versions(run_id, version_id) VALUES (?, ?)",
                    (run_id, version["version_id"]),
                )
            generation_row = connection.execute(
                "SELECT generation FROM acquisition_cursors WHERE profile_binding_sha256=?",
                (profile_binding_sha256,),
            ).fetchone()
            generation = int(generation_row["generation"]) + 1 if generation_row else 1
            connection.execute(
                """
                INSERT INTO acquisition_cursors(profile_binding_sha256, cursor_date, generation, changed_at, run_id)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(profile_binding_sha256) DO UPDATE SET
                    cursor_date=excluded.cursor_date,
                    generation=excluded.generation,
                    changed_at=excluded.changed_at,
                    run_id=excluded.run_id
                """,
                (profile_binding_sha256, cursor_after, generation, observed_at, run_id),
            )
            connection.execute(
                """
                UPDATE sync_runs SET status='complete', cursor_after=?, finished_at=?, bundle_id=?,
                    manifest_sha256=?, content_sha256=?, reconciliation_sha256=?
                WHERE run_id=?
                """,
                (
                    cursor_after,
                    observed_at,
                    receipt.bundle_id,
                    receipt.manifest_sha256,
                    receipt.content_sha256,
                    reconciliation.sha256,
                    run_id,
                ),
            )
            self._audit(
                connection,
                run_id=run_id,
                occurred_at=observed_at,
                action="publish_normalized_read_model",
                outcome="complete",
            )
            connection.commit()
        return {
            "account_versions_inserted": account_versions,
            "cursor_after": cursor_after,
            "cursor_generation": generation,
            "run_id": run_id,
            "status": "PASS_BANK_SYNC_COMPLETE",
            "transaction_versions_inserted": transaction_versions,
        }

    def run_status(self, run_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """
                SELECT run_id, from_date, to_date, cursor_before, cursor_after, status,
                       attempt_count, lease_expires_at, bundle_id, manifest_sha256, content_sha256,
                       reconciliation_sha256, error_code, error_fingerprint
                FROM sync_runs WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def projection_snapshot(self, *, run_id: str) -> dict[str, Any]:
        """Return the exact normalized rows observed by one completed run."""

        with self._lock, self._connect_readonly() as connection:
            run = connection.execute(
                """
                SELECT run_id, profile_binding_sha256, contract_sha256, from_date, to_date,
                       cursor_before, cursor_after, status, attempt_count, finished_at,
                       bundle_id, manifest_sha256, content_sha256, reconciliation_sha256
                FROM sync_runs WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()
            if (
                run is None
                or run["status"] != "complete"
                or not run["cursor_after"]
                or not run["finished_at"]
                or not run["bundle_id"]
                or not run["manifest_sha256"]
                or not run["content_sha256"]
                or not run["reconciliation_sha256"]
            ):
                raise BankSyncError(
                    "projection_run_ineligible",
                    "only a complete and reconciled bank run may be projected",
                )
            account_rows = connection.execute(
                """
                SELECT value.content_hash, value.observed_at, value.payload_json
                FROM run_account_versions AS link
                JOIN account_versions AS value ON value.version_id=link.version_id
                WHERE link.run_id=? ORDER BY value.version_id
                """,
                (run_id,),
            ).fetchall()
            transaction_rows = connection.execute(
                """
                SELECT value.content_hash, value.observed_at, value.updated_at, value.payload_json
                FROM run_transaction_versions AS link
                JOIN transaction_versions AS value ON value.version_id=link.version_id
                WHERE link.run_id=? ORDER BY value.version_id
                """,
                (run_id,),
            ).fetchall()
        if not account_rows:
            raise BankSyncError(
                "projection_history_unavailable",
                "completed bank run predates normalized projection linkage",
            )
        try:
            accounts = [
                {
                    "content_hash": str(row["content_hash"]),
                    "observed_at": str(row["observed_at"]),
                    "payload": json.loads(row["payload_json"]),
                }
                for row in account_rows
            ]
            transactions = [
                {
                    "content_hash": str(row["content_hash"]),
                    "observed_at": str(row["observed_at"]),
                    "updated_at": str(row["updated_at"]),
                    "payload": json.loads(row["payload_json"]),
                }
                for row in transaction_rows
            ]
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise BankSyncError(
                "projection_state_invalid",
                "normalized bank projection state is invalid",
            ) from exc
        return {
            "accounts": accounts,
            "run": {
                "attempt_count": int(run["attempt_count"]),
                "completed_at": str(run["finished_at"]),
                "contract_sha256": str(run["contract_sha256"]),
                "cursor_after": str(run["cursor_after"]),
                "cursor_before": str(run["cursor_before"]) if run["cursor_before"] else None,
                "from_date": str(run["from_date"]),
                "profile_binding_sha256": str(run["profile_binding_sha256"]),
                "raw_bundle_id": str(run["bundle_id"]),
                "raw_content_sha256": str(run["content_sha256"]),
                "raw_manifest_sha256": str(run["manifest_sha256"]),
                "reconciliation_sha256": str(run["reconciliation_sha256"]),
                "run_id": str(run["run_id"]),
                "run_status": "complete",
                "to_date": str(run["to_date"]),
            },
            "transactions": transactions,
        }

    def record_projection_export(
        self,
        *,
        run_id: str,
        projection_sha256: str,
        public_key_sha256: str,
        exported_at: str,
    ) -> None:
        """Bind one completed run to one immutable canonical projection artifact."""

        for field, value in (
            ("projection_sha256", projection_sha256),
            ("public_key_sha256", public_key_sha256),
        ):
            if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
                raise BankSyncError("projection_hash_invalid", f"{field} is invalid")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            run = connection.execute(
                "SELECT status FROM sync_runs WHERE run_id=?", (run_id,)
            ).fetchone()
            if run is None or run["status"] != "complete":
                raise BankSyncError(
                    "projection_run_ineligible",
                    "only a completed bank run may record a projection export",
                )
            existing = connection.execute(
                "SELECT * FROM projection_exports WHERE run_id=?", (run_id,)
            ).fetchone()
            if existing is not None:
                if (
                    existing["projection_sha256"] != projection_sha256
                    or existing["public_key_sha256"] != public_key_sha256
                    or existing["exported_at"] != exported_at
                ):
                    raise BankSyncError(
                        "projection_export_conflict",
                        "completed bank run is already bound to a different projection export",
                    )
                connection.commit()
                return
            connection.execute(
                """
                INSERT INTO projection_exports(
                    run_id, projection_sha256, public_key_sha256, exported_at
                ) VALUES (?, ?, ?, ?)
                """,
                (run_id, projection_sha256, public_key_sha256, exported_at),
            )
            self._audit(
                connection,
                run_id=run_id,
                occurred_at=exported_at,
                action="export_normalized_projection",
                outcome=f"complete:{projection_sha256}",
            )
            connection.commit()

    def summary(self, *, profile_binding_sha256: str) -> dict[str, Any]:
        with self._lock, self._connect() as connection:
            cursor = self._cursor_in_connection(connection, profile_binding_sha256)
            last = connection.execute(
                """
                SELECT run.run_id, run.status, run.from_date, run.to_date, run.cursor_after,
                       run.attempt_count, run.lease_expires_at, run.bundle_id,
                       run.manifest_sha256, run.reconciliation_sha256, run.error_code,
                       run.error_fingerprint, export.projection_sha256
                FROM sync_runs AS run
                LEFT JOIN projection_exports AS export ON export.run_id=run.run_id
                WHERE run.profile_binding_sha256=?
                ORDER BY run.rowid DESC LIMIT 1
                """,
                (profile_binding_sha256,),
            ).fetchone()
            account_count = connection.execute(
                """
                SELECT count(*) FROM (
                    SELECT source_account_id FROM account_versions
                    WHERE profile_binding_sha256=? GROUP BY source_account_id
                )
                """,
                (profile_binding_sha256,),
            ).fetchone()[0]
            transaction_count = connection.execute(
                """
                SELECT count(*) FROM (
                    SELECT source_transaction_id FROM transaction_versions
                    WHERE profile_binding_sha256=? GROUP BY source_transaction_id
                )
                """,
                (profile_binding_sha256,),
            ).fetchone()[0]
        return {
            "account_count": account_count,
            "cursor": cursor,
            "last_run": dict(last) if last is not None else None,
            "profile_binding_sha256": profile_binding_sha256,
            "status": "BANK_SYNC_STATUS",
            "transaction_count": transaction_count,
        }

    def current_transactions(self, *, profile_binding_sha256: str, limit: int = 1000) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not 1 <= limit <= 5000:
            raise BankSyncError("read_limit_invalid", "bank read-model limit is invalid")
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """
                SELECT value.payload_json, value.content_hash, value.run_id
                FROM transaction_versions AS value
                JOIN (
                    SELECT source_transaction_id, MAX(version_id) AS version_id
                    FROM transaction_versions
                    WHERE profile_binding_sha256=?
                    GROUP BY source_transaction_id
                ) AS latest ON latest.version_id=value.version_id
                ORDER BY value.version_id DESC
                LIMIT ?
                """,
                (profile_binding_sha256, limit),
            ).fetchall()
        return [
            {
                "content_hash": row["content_hash"],
                "payload": json.loads(row["payload_json"]),
                "run_id": row["run_id"],
            }
            for row in rows
        ]
