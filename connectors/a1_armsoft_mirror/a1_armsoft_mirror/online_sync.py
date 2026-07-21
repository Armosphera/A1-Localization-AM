"""Durable, non-publishing orchestration for Armsoft online source receipt.

This module advances only an acquisition cursor after an immutable signed inbox
bundle exists. It has no mirror projection, reconciliation publication, Odoo,
MCP, model, or Armsoft write capability. A production/reporting cursor is a
separate future concern and is intentionally absent.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import os
import re
import sqlite3
import stat
import threading
import uuid
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .canonical import canonical_json, date_text, digest, timestamp_text
from .errors import AuthorizationError, ContractError, SourceError
from .online_api import AccountantApiClient, AccountantApiContract, AccountantApiProfile, ApiDatasetBundle
from .online_inbox import CONNECTOR_VERSION, ImmutableApiInbox, InboxBundleReceipt

ONLINE_SYNC_SCHEMA_VERSION = 1
SAFE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
SAFE_CODE_RE = re.compile(r"[A-Z][A-Z0-9_]{1,95}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
CURSOR_KINDS = frozenset({"date", "snapshot_timestamp", "timestamp"})
REQUEST_STATES = frozenset({"failed", "queued", "received", "running"})
FORBIDDEN_PARAMETER_FRAGMENTS = ("apikey", "credential", "password", "secret", "token")


def _now_text(value: dt.datetime | str | None = None) -> str:
    if value is None:
        value = dt.datetime.now(dt.timezone.utc)
    return timestamp_text(value, field="online_sync_time") or ""


def _plus_seconds(value: str, seconds: int) -> str:
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    return (parsed + dt.timedelta(seconds=seconds)).isoformat(timespec="seconds").replace("+00:00", "Z")


def _safe_id(value: str, *, field: str) -> str:
    if not isinstance(value, str) or not SAFE_ID_RE.fullmatch(value):
        raise ContractError(f"Armsoft online sync {field} is invalid")
    return value


def _safe_code(value: str, *, field: str) -> str:
    if not isinstance(value, str) or not SAFE_CODE_RE.fullmatch(value):
        raise ContractError(f"Armsoft online sync {field} is invalid")
    return value


def _validate_parameter_tree(value: Any, *, path: str = "parameters") -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str) or any(fragment in key.lower() for fragment in FORBIDDEN_PARAMETER_FRAGMENTS):
                raise ContractError("Armsoft online sync planned parameters contain a secret-like field")
            _validate_parameter_tree(item, path=f"{path}.{key}")
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for index, item in enumerate(value):
            _validate_parameter_tree(item, path=f"{path}[{index}]")
        return
    raise ContractError(f"Armsoft online sync {path} contains an unsupported value")


def _cursor_text(value: str, *, kind: str, field: str) -> str:
    if kind == "date":
        return date_text(value, field=field) or ""
    if kind in {"timestamp", "snapshot_timestamp"}:
        return timestamp_text(value, field=field) or ""
    raise ContractError("Armsoft online sync cursor kind is invalid")


def _cursor_kind(contract: AccountantApiContract, dataset: str) -> str:
    mode = contract.operations[dataset].window_mode
    if mode in {"as_of", "date_range"}:
        return "date"
    if mode == "modified_since":
        return "timestamp"
    if mode == "full_snapshot":
        return "snapshot_timestamp"
    raise ContractError("Armsoft online sync window mode is invalid")


class OnlineSyncStateRepository:
    """Owner-only SQLite request, lease, retry, and acquisition-cursor state."""

    def __init__(self, path: Path, *, create: bool = True) -> None:
        expanded = Path(path).expanduser()
        if not expanded.is_absolute():
            raise ContractError("Armsoft online sync database path must be absolute")
        if expanded.is_symlink() or expanded.parent.is_symlink():
            raise ContractError("Armsoft online sync database path may not use symbolic links")
        self.path = expanded.resolve(strict=False)
        self._lock = threading.RLock()
        self._prepare_path(create=create)
        if create:
            self._initialize()
        else:
            self._verify_schema()

    def _prepare_path(self, *, create: bool) -> None:
        parent = self.path.parent
        if parent.exists():
            metadata = os.lstat(parent)
            if (
                not stat.S_ISDIR(metadata.st_mode)
                or stat.S_ISLNK(metadata.st_mode)
                or metadata.st_uid != os.getuid()
                or stat.S_IMODE(metadata.st_mode) & 0o077
            ):
                raise ContractError("Armsoft online sync database parent must be owner-only")
        elif create:
            parent.mkdir(mode=0o700, parents=True)
            parent.chmod(0o700)
        else:
            raise ContractError("Armsoft online sync database parent does not exist")
        if not self.path.exists() and create:
            flags = os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, "O_CLOEXEC", 0)
            flags |= getattr(os, "O_NOFOLLOW", 0)
            try:
                descriptor = os.open(self.path, flags, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(descriptor)
        if not self.path.exists():
            raise ContractError("Armsoft online sync database does not exist")
        metadata = os.lstat(self.path)
        if (
            not stat.S_ISREG(metadata.st_mode)
            or stat.S_ISLNK(metadata.st_mode)
            or metadata.st_uid != os.getuid()
            or stat.S_IMODE(metadata.st_mode) != 0o600
        ):
            raise ContractError("Armsoft online sync database must be owner-only mode 0600")

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA trusted_schema=OFF")
        connection.execute("PRAGMA busy_timeout=5000")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            connection.executescript(
                """
                PRAGMA journal_mode=DELETE;
                CREATE TABLE IF NOT EXISTS schema_metadata (
                    schema_version INTEGER PRIMARY KEY,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS online_sync_requests (
                    request_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL,
                    profile_sha256 TEXT NOT NULL,
                    dataset TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    request_sha256 TEXT NOT NULL,
                    through_date TEXT NOT NULL,
                    initial_start_date TEXT,
                    force_full INTEGER NOT NULL CHECK(force_full IN (0, 1)),
                    requested_at TEXT NOT NULL,
                    not_before TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('queued', 'running', 'received', 'failed')),
                    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(attempt_count BETWEEN 0 AND 10),
                    max_attempts INTEGER NOT NULL CHECK(max_attempts BETWEEN 1 AND 10),
                    claimed_at TEXT,
                    lease_expires_at TEXT,
                    cursor_kind TEXT,
                    cursor_before TEXT,
                    last_full_at_before TEXT,
                    baseline_start_date_before TEXT,
                    planned_parameters_json TEXT,
                    planned_parameters_sha256 TEXT,
                    planned_full_refresh INTEGER CHECK(planned_full_refresh IN (0, 1)),
                    extraction_id TEXT,
                    fetched_at TEXT,
                    inbox_bundle_id TEXT,
                    api_bundle_content_sha256 TEXT,
                    manifest_sha256 TEXT,
                    proposed_cursor TEXT,
                    acquisition_cursor_after TEXT,
                    finished_at TEXT,
                    failure_code TEXT,
                    failure_fingerprint TEXT,
                    UNIQUE(profile_id, dataset, idempotency_key)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS online_sync_one_running_dataset
                    ON online_sync_requests(profile_id, dataset) WHERE state='running';
                CREATE TABLE IF NOT EXISTS online_acquisition_cursors (
                    profile_id TEXT NOT NULL,
                    profile_sha256 TEXT NOT NULL,
                    dataset TEXT NOT NULL,
                    cursor_kind TEXT NOT NULL,
                    cursor_value TEXT NOT NULL,
                    generation INTEGER NOT NULL CHECK(generation > 0),
                    changed_at TEXT NOT NULL,
                    last_full_at TEXT,
                    baseline_start_date TEXT,
                    request_id TEXT NOT NULL REFERENCES online_sync_requests(request_id),
                    inbox_bundle_id TEXT NOT NULL,
                    api_bundle_content_sha256 TEXT NOT NULL,
                    PRIMARY KEY(profile_id, dataset)
                );
                CREATE TABLE IF NOT EXISTS online_sync_audit_events (
                    event_id TEXT PRIMARY KEY,
                    occurred_at TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    dataset TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    attempt_count INTEGER NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    request_sha256 TEXT NOT NULL,
                    result_sha256 TEXT,
                    reason_code TEXT,
                    failure_fingerprint TEXT
                );
                CREATE TRIGGER IF NOT EXISTS online_sync_audit_immutable_update
                BEFORE UPDATE ON online_sync_audit_events BEGIN
                    SELECT RAISE(ABORT, 'online_sync_audit_events is append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS online_sync_audit_immutable_delete
                BEFORE DELETE ON online_sync_audit_events BEGIN
                    SELECT RAISE(ABORT, 'online_sync_audit_events is append-only');
                END;
                """
            )
            connection.execute(
                "INSERT OR IGNORE INTO schema_metadata(schema_version, created_at) VALUES (?, ?)",
                (ONLINE_SYNC_SCHEMA_VERSION, _now_text()),
            )
        os.chmod(self.path, 0o600)
        self._verify_schema()

    def _verify_schema(self) -> None:
        with self._lock, self._connect() as connection:
            row = connection.execute("SELECT schema_version FROM schema_metadata").fetchone()
            tables = {
                str(item["name"])
                for item in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
        required = {
            "online_acquisition_cursors",
            "online_sync_audit_events",
            "online_sync_requests",
            "schema_metadata",
        }
        if row is None or row["schema_version"] != ONLINE_SYNC_SCHEMA_VERSION or not required <= tables:
            raise ContractError("Armsoft online sync database schema is not supported")

    @staticmethod
    def _assert_profile_binding(
        connection: sqlite3.Connection,
        *,
        profile_id: str,
        profile_sha256: str,
    ) -> None:
        for table in ("online_sync_requests", "online_acquisition_cursors"):
            row = connection.execute(
                f"SELECT profile_sha256 FROM {table} WHERE profile_id=? LIMIT 1",  # noqa: S608
                (profile_id,),
            ).fetchone()
            if row is not None and row["profile_sha256"] != profile_sha256:
                raise ContractError("Armsoft online sync profile identity was reused after profile drift")

    @staticmethod
    def _audit(
        connection: sqlite3.Connection,
        *,
        occurred_at: str,
        request: Mapping[str, Any],
        action: str,
        outcome: str,
        result_sha256: str | None = None,
        reason_code: str | None = None,
        failure_fingerprint: str | None = None,
    ) -> None:
        connection.execute(
            """
            INSERT INTO online_sync_audit_events(
                event_id, occurred_at, profile_id, dataset, request_id,
                attempt_count, actor, action, outcome, request_sha256,
                result_sha256, reason_code, failure_fingerprint
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"event-{uuid.uuid4().hex}",
                occurred_at,
                request["profile_id"],
                request["dataset"],
                request["request_id"],
                int(request["attempt_count"]),
                request["actor"],
                action,
                outcome,
                request["request_sha256"],
                result_sha256,
                reason_code,
                failure_fingerprint,
            ),
        )

    def enqueue(
        self,
        *,
        profile: AccountantApiProfile,
        contract: AccountantApiContract,
        dataset: str,
        through_date: str,
        initial_start_date: str | None,
        actor: str,
        idempotency_key: str,
        max_attempts: int = 3,
        force_full: bool = False,
        now: dt.datetime | str | None = None,
    ) -> tuple[str, bool]:
        profile.validate(contract)
        if dataset not in profile.enabled_datasets:
            raise ContractError("Armsoft online sync dataset is unavailable in the selected profile")
        _safe_id(actor, field="actor")
        _safe_id(idempotency_key, field="idempotency key")
        through = date_text(through_date, field="through_date") or ""
        initial = date_text(initial_start_date, field="initial_start_date", nullable=True)
        if initial is not None and initial > through:
            raise ContractError("Armsoft online sync initial date is after its through date")
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 10:
            raise ContractError("Armsoft online sync retry limit is invalid")
        if not isinstance(force_full, bool):
            raise ContractError("Armsoft online sync full-refresh control is invalid")
        requested_at = _now_text(now)
        request_body = {
            "actor": actor,
            "dataset": dataset,
            "initial_start_date": initial,
            "force_full": force_full,
            "profile_id": profile.profile_id,
            "profile_sha256": profile.digest,
            "max_attempts": max_attempts,
            "through_date": through,
        }
        request_sha256 = digest(request_body)
        request_id = f"online-request-{uuid.uuid4().hex}"
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._assert_profile_binding(
                connection,
                profile_id=profile.profile_id,
                profile_sha256=profile.digest,
            )
            cursor = connection.execute(
                "SELECT cursor_value FROM online_acquisition_cursors WHERE profile_id=? AND dataset=?",
                (profile.profile_id, dataset),
            ).fetchone()
            if contract.operations[dataset].window_mode == "date_range" and (cursor is None or force_full) and initial is None:
                raise ContractError("Armsoft online sync initial date-range request requires an explicit start date")
            existing = connection.execute(
                """
                SELECT * FROM online_sync_requests
                WHERE profile_id=? AND dataset=? AND idempotency_key=?
                """,
                (profile.profile_id, dataset, idempotency_key),
            ).fetchone()
            if existing is not None:
                if existing["request_sha256"] != request_sha256:
                    raise ContractError("Armsoft online sync idempotency key was reused for another request")
                existing_request = dict(existing)
                self._audit(
                    connection,
                    occurred_at=requested_at,
                    request=existing_request,
                    action="enqueue",
                    outcome="deduplicated",
                    result_sha256=digest({"request_id": existing["request_id"]}),
                )
                return str(existing["request_id"]), False
            connection.execute(
                """
                INSERT INTO online_sync_requests(
                    request_id, profile_id, profile_sha256, dataset, actor,
                    idempotency_key, request_sha256, through_date,
                    initial_start_date, force_full, requested_at, not_before, state,
                    max_attempts
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', ?)
                """,
                (
                    request_id,
                    profile.profile_id,
                    profile.digest,
                    dataset,
                    actor,
                    idempotency_key,
                    request_sha256,
                    through,
                    initial,
                    int(force_full),
                    requested_at,
                    requested_at,
                    max_attempts,
                ),
            )
            request = dict(
                connection.execute(
                    "SELECT * FROM online_sync_requests WHERE request_id=?",
                    (request_id,),
                ).fetchone()
            )
            self._audit(
                connection,
                occurred_at=requested_at,
                request=request,
                action="enqueue",
                outcome="created",
                result_sha256=digest({"request_id": request_id}),
            )
        return request_id, True

    def claim(
        self,
        *,
        profile: AccountantApiProfile,
        lease_seconds: int = 300,
        now: dt.datetime | str | None = None,
    ) -> dict[str, Any] | None:
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 30 <= lease_seconds <= 3600:
            raise ContractError("Armsoft online sync lease duration is invalid")
        current = _now_text(now)
        expires = _plus_seconds(current, lease_seconds)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._assert_profile_binding(
                connection,
                profile_id=profile.profile_id,
                profile_sha256=profile.digest,
            )
            expired = connection.execute(
                """
                SELECT * FROM online_sync_requests
                WHERE profile_id=? AND profile_sha256=? AND state='running'
                  AND lease_expires_at<=?
                ORDER BY requested_at, request_id
                """,
                (profile.profile_id, profile.digest, current),
            ).fetchall()
            for expired_row in expired:
                expired_request = dict(expired_row)
                retry = int(expired_row["attempt_count"]) < int(expired_row["max_attempts"])
                state = "queued" if retry else "failed"
                not_before = _plus_seconds(current, min(300, 2 ** int(expired_row["attempt_count"])))
                fingerprint = digest(
                    {
                        "dataset": expired_row["dataset"],
                        "failure_code": "LEASE_EXPIRED",
                        "profile_sha256": expired_row["profile_sha256"],
                        "request_sha256": expired_row["request_sha256"],
                    }
                )
                connection.execute(
                    """
                    UPDATE online_sync_requests
                    SET state=?, not_before=?, lease_expires_at=NULL,
                        finished_at=?, failure_code='LEASE_EXPIRED',
                        failure_fingerprint=?
                    WHERE request_id=? AND state='running'
                    """,
                    (state, not_before, None if retry else current, fingerprint, expired_row["request_id"]),
                )
                self._audit(
                    connection,
                    occurred_at=current,
                    request=expired_request,
                    action="lease",
                    outcome="retry_queued" if retry else "failed",
                    reason_code="LEASE_EXPIRED",
                    failure_fingerprint=fingerprint,
                )
            row = connection.execute(
                """
                SELECT candidate.* FROM online_sync_requests AS candidate
                WHERE candidate.profile_id=? AND candidate.profile_sha256=?
                  AND candidate.state='queued' AND candidate.not_before<=?
                  AND NOT EXISTS (
                      SELECT 1 FROM online_sync_requests AS active
                      WHERE active.profile_id=candidate.profile_id
                        AND active.dataset=candidate.dataset
                        AND active.state='running'
                  )
                ORDER BY candidate.requested_at, candidate.request_id
                LIMIT 1
                """,
                (profile.profile_id, profile.digest, current),
            ).fetchone()
            if row is None:
                return None
            cursor = connection.execute(
                """
                SELECT cursor_kind, cursor_value, last_full_at, baseline_start_date
                FROM online_acquisition_cursors
                WHERE profile_id=? AND dataset=?
                """,
                (profile.profile_id, row["dataset"]),
            ).fetchone()
            updated = connection.execute(
                """
                UPDATE online_sync_requests
                SET state='running', attempt_count=attempt_count+1,
                    claimed_at=?, lease_expires_at=?, cursor_kind=?,
                    cursor_before=?, last_full_at_before=?,
                    baseline_start_date_before=?, planned_parameters_json=NULL,
                    planned_parameters_sha256=NULL, extraction_id=NULL,
                    planned_full_refresh=NULL, fetched_at=NULL, finished_at=NULL
                WHERE request_id=? AND state='queued'
                """,
                (
                    current,
                    expires,
                    cursor["cursor_kind"] if cursor else None,
                    cursor["cursor_value"] if cursor else None,
                    cursor["last_full_at"] if cursor else None,
                    cursor["baseline_start_date"] if cursor else None,
                    row["request_id"],
                ),
            )
            if updated.rowcount != 1:
                raise SourceError("Armsoft online sync request claim lost its atomic race")
            claimed = dict(
                connection.execute(
                    "SELECT * FROM online_sync_requests WHERE request_id=?",
                    (row["request_id"],),
                ).fetchone()
            )
            self._audit(
                connection,
                occurred_at=current,
                request=claimed,
                action="claim",
                outcome="running",
                result_sha256=digest(
                    {
                        "attempt_count": claimed["attempt_count"],
                        "cursor_before": claimed["cursor_before"],
                    }
                ),
            )
            return claimed

    def renew_lease(
        self,
        request_id: str,
        *,
        profile_id: str,
        attempt_count: int,
        lease_seconds: int,
        now: dt.datetime | str | None = None,
    ) -> bool:
        _safe_id(request_id, field="request identity")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 30 <= lease_seconds <= 3600:
            raise ContractError("Armsoft online sync lease duration is invalid")
        current = _now_text(now)
        expires = _plus_seconds(current, lease_seconds)
        with self._lock, self._connect() as connection:
            updated = connection.execute(
                """
                UPDATE online_sync_requests SET lease_expires_at=?
                WHERE request_id=? AND profile_id=? AND state='running'
                  AND attempt_count=? AND lease_expires_at>?
                """,
                (expires, request_id, profile_id, attempt_count, current),
            )
        return updated.rowcount == 1

    def bind_plan(
        self,
        request_id: str,
        *,
        profile_id: str,
        attempt_count: int,
        cursor_kind: str,
        parameters: Mapping[str, Any],
        planned_full_refresh: bool,
        extraction_id: str,
        fetched_at: str,
        now: dt.datetime | str | None = None,
    ) -> dict[str, Any]:
        _safe_id(request_id, field="request identity")
        _safe_id(extraction_id, field="extraction identity")
        if cursor_kind not in CURSOR_KINDS:
            raise ContractError("Armsoft online sync cursor kind is invalid")
        if not isinstance(planned_full_refresh, bool):
            raise ContractError("Armsoft online sync full-refresh plan is invalid")
        _validate_parameter_tree(parameters)
        parameters_json = canonical_json(dict(parameters))
        parameters_sha256 = digest(dict(parameters))
        fetched = _now_text(fetched_at)
        current = _now_text(now)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM online_sync_requests WHERE request_id=? AND profile_id=?",
                (request_id, profile_id),
            ).fetchone()
            if (
                row is None
                or row["state"] != "running"
                or int(row["attempt_count"]) != attempt_count
                or row["lease_expires_at"] <= current
            ):
                raise SourceError("Armsoft online sync plan lease is no longer active")
            if row["cursor_kind"] is not None and row["cursor_kind"] != cursor_kind:
                raise ContractError("Armsoft online sync cursor kind changed for the selected profile")
            connection.execute(
                """
                UPDATE online_sync_requests
                SET cursor_kind=?, planned_parameters_json=?,
                    planned_parameters_sha256=?, planned_full_refresh=?,
                    extraction_id=?, fetched_at=?
                WHERE request_id=? AND state='running' AND attempt_count=?
                """,
                (
                    cursor_kind,
                    parameters_json,
                    parameters_sha256,
                    int(planned_full_refresh),
                    extraction_id,
                    fetched,
                    request_id,
                    attempt_count,
                ),
            )
            planned = dict(
                connection.execute(
                    "SELECT * FROM online_sync_requests WHERE request_id=?",
                    (request_id,),
                ).fetchone()
            )
            self._audit(
                connection,
                occurred_at=current,
                request=planned,
                action="plan",
                outcome="bound",
                result_sha256=parameters_sha256,
            )
            return planned

    def finish_received(
        self,
        request_id: str,
        *,
        profile: AccountantApiProfile,
        attempt_count: int,
        bundle: ApiDatasetBundle,
        receipt: InboxBundleReceipt,
        cursor_kind: str,
        acquisition_cursor_after: str,
        now: dt.datetime | str | None = None,
    ) -> dict[str, Any]:
        _safe_id(request_id, field="request identity")
        if cursor_kind not in CURSOR_KINDS:
            raise ContractError("Armsoft online sync cursor kind is invalid")
        cursor_after = _cursor_text(acquisition_cursor_after, kind=cursor_kind, field="acquisition_cursor_after")
        current = _now_text(now)
        if (
            bundle.profile_id != profile.profile_id
            or bundle.profile_sha256 != profile.digest
            or receipt.api_bundle_content_sha256 != bundle.content_sha256
            or receipt.bundle_id == ""
        ):
            raise ContractError("Armsoft online sync inbox receipt is bound to another source bundle")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM online_sync_requests WHERE request_id=? AND profile_id=?",
                (request_id, profile.profile_id),
            ).fetchone()
            if row is None:
                raise SourceError("Armsoft online sync request is missing")
            if row["state"] == "received":
                expected = (
                    receipt.bundle_id,
                    receipt.api_bundle_content_sha256,
                    receipt.manifest_sha256,
                    cursor_after,
                )
                actual = (
                    row["inbox_bundle_id"],
                    row["api_bundle_content_sha256"],
                    row["manifest_sha256"],
                    row["acquisition_cursor_after"],
                )
                if expected != actual:
                    raise ContractError("Armsoft online sync received request was rebound to different evidence")
                return dict(row)
            if (
                row["state"] != "running"
                or int(row["attempt_count"]) != attempt_count
                or row["lease_expires_at"] <= current
            ):
                raise SourceError("Armsoft online sync receipt lease is no longer active")
            if (
                row["profile_sha256"] != profile.digest
                or row["dataset"] != bundle.dataset
                or row["extraction_id"] != bundle.extraction_id
                or row["fetched_at"] != bundle.fetched_at
                or row["cursor_kind"] != cursor_kind
                or row["planned_full_refresh"] not in (0, 1)
                or row["planned_parameters_json"] != canonical_json(dict(bundle.request_parameters))
                or row["planned_parameters_sha256"] != digest(dict(bundle.request_parameters))
            ):
                raise ContractError("Armsoft online sync request plan drifted before receipt")
            cursor = connection.execute(
                """
                SELECT * FROM online_acquisition_cursors
                WHERE profile_id=? AND dataset=?
                """,
                (profile.profile_id, bundle.dataset),
            ).fetchone()
            current_cursor = cursor["cursor_value"] if cursor else None
            if current_cursor != row["cursor_before"]:
                raise SourceError("Armsoft online sync acquisition cursor changed under the active lease")
            if cursor is not None and cursor["cursor_kind"] != cursor_kind:
                raise ContractError("Armsoft online sync acquisition cursor kind drifted")
            if current_cursor is not None and cursor_after < current_cursor:
                raise ContractError("Armsoft online sync acquisition cursor moved backwards")
            proposed = bundle.proposed_cursor
            if proposed is not None:
                proposed_kind = "date" if cursor_kind == "date" else "timestamp"
                proposed = _cursor_text(
                    proposed,
                    kind=proposed_kind,
                    field="proposed_cursor",
                )
                if cursor_kind == "date" and proposed > row["through_date"]:
                    raise ContractError("Armsoft online sync source returned a row outside the requested date window")
            generation = 1 if cursor is None else int(cursor["generation"]) + 1
            last_full_at = (
                bundle.fetched_at
                if bool(row["planned_full_refresh"])
                else (cursor["last_full_at"] if cursor else None)
            )
            baseline_start_date = cursor["baseline_start_date"] if cursor else None
            if bool(row["planned_full_refresh"]) and row["initial_start_date"] is not None:
                baseline_start_date = row["initial_start_date"]
            connection.execute(
                """
                INSERT INTO online_acquisition_cursors(
                    profile_id, profile_sha256, dataset, cursor_kind,
                    cursor_value, generation, changed_at, request_id,
                    last_full_at, baseline_start_date, inbox_bundle_id,
                    api_bundle_content_sha256
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(profile_id, dataset) DO UPDATE SET
                    profile_sha256=excluded.profile_sha256,
                    cursor_kind=excluded.cursor_kind,
                    cursor_value=excluded.cursor_value,
                    generation=excluded.generation,
                    changed_at=excluded.changed_at,
                    last_full_at=excluded.last_full_at,
                    baseline_start_date=excluded.baseline_start_date,
                    request_id=excluded.request_id,
                    inbox_bundle_id=excluded.inbox_bundle_id,
                    api_bundle_content_sha256=excluded.api_bundle_content_sha256
                """,
                (
                    profile.profile_id,
                    profile.digest,
                    bundle.dataset,
                    cursor_kind,
                    cursor_after,
                    generation,
                    current,
                    request_id,
                    last_full_at,
                    baseline_start_date,
                    receipt.bundle_id,
                    receipt.api_bundle_content_sha256,
                ),
            )
            updated = connection.execute(
                """
                UPDATE online_sync_requests
                SET state='received', inbox_bundle_id=?,
                    api_bundle_content_sha256=?, manifest_sha256=?,
                    proposed_cursor=?, acquisition_cursor_after=?,
                    finished_at=?, lease_expires_at=NULL,
                    failure_code=NULL, failure_fingerprint=NULL
                WHERE request_id=? AND state='running' AND attempt_count=?
                  AND lease_expires_at>?
                """,
                (
                    receipt.bundle_id,
                    receipt.api_bundle_content_sha256,
                    receipt.manifest_sha256,
                    proposed,
                    cursor_after,
                    current,
                    request_id,
                    attempt_count,
                    current,
                ),
            )
            if updated.rowcount != 1:
                raise SourceError("Armsoft online sync receipt lease expired before commit")
            received = dict(
                connection.execute(
                    "SELECT * FROM online_sync_requests WHERE request_id=?",
                    (request_id,),
                ).fetchone()
            )
            self._audit(
                connection,
                occurred_at=current,
                request=received,
                action="receive",
                outcome="signed_inbox_stored",
                result_sha256=digest(
                    {
                        "api_bundle_content_sha256": receipt.api_bundle_content_sha256,
                        "cursor_after": cursor_after,
                        "manifest_sha256": receipt.manifest_sha256,
                    }
                ),
            )
            return received

    def finish_failure(
        self,
        request_id: str,
        *,
        profile_id: str,
        attempt_count: int,
        failure_code: str,
        retryable: bool,
        now: dt.datetime | str | None = None,
    ) -> dict[str, Any]:
        _safe_id(request_id, field="request identity")
        _safe_code(failure_code, field="failure code")
        current = _now_text(now)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM online_sync_requests WHERE request_id=? AND profile_id=?",
                (request_id, profile_id),
            ).fetchone()
            if (
                row is None
                or row["state"] != "running"
                or int(row["attempt_count"]) != attempt_count
                or row["lease_expires_at"] <= current
            ):
                raise SourceError("Armsoft online sync failure lease is no longer active")
            fingerprint = digest(
                {
                    "dataset": row["dataset"],
                    "failure_code": failure_code,
                    "profile_sha256": row["profile_sha256"],
                    "request_sha256": row["request_sha256"],
                }
            )
            will_retry = retryable and int(row["attempt_count"]) < int(row["max_attempts"])
            state = "queued" if will_retry else "failed"
            not_before = _plus_seconds(current, min(300, 2 ** int(row["attempt_count"])))
            connection.execute(
                """
                UPDATE online_sync_requests
                SET state=?, not_before=?, lease_expires_at=NULL,
                    finished_at=?, failure_code=?, failure_fingerprint=?
                WHERE request_id=? AND state='running' AND attempt_count=?
                """,
                (
                    state,
                    not_before,
                    None if will_retry else current,
                    failure_code,
                    fingerprint,
                    request_id,
                    attempt_count,
                ),
            )
            failed = dict(
                connection.execute(
                    "SELECT * FROM online_sync_requests WHERE request_id=?",
                    (request_id,),
                ).fetchone()
            )
            self._audit(
                connection,
                occurred_at=current,
                request=failed,
                action="attempt",
                outcome="retry_queued" if will_retry else "failed",
                reason_code=failure_code,
                failure_fingerprint=fingerprint,
            )
            return failed

    def request(self, request_id: str, *, profile_id: str) -> dict[str, Any] | None:
        _safe_id(request_id, field="request identity")
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM online_sync_requests WHERE request_id=? AND profile_id=?",
                (request_id, profile_id),
            ).fetchone()
        return dict(row) if row else None

    def application_evidence_set(
        self,
        *,
        profile: AccountantApiProfile,
        through_date: str,
        request_ids: Mapping[str, str],
    ) -> Mapping[str, Any]:
        """Resolve one exact scheduler cycle without selecting evidence by amount or date alone."""

        normalized_through = date_text(through_date, field="through_date") or ""
        if (
            not isinstance(request_ids, Mapping)
            or set(request_ids) != set(profile.enabled_datasets)
            or any(
                not isinstance(dataset, str) or not isinstance(request_id, str) or not request_id
                for dataset, request_id in request_ids.items()
            )
            or len(set(request_ids.values())) != len(request_ids)
        ):
            raise ContractError("Armsoft online application request inventory differs from the exact profile")
        for request_id in request_ids.values():
            _safe_id(request_id, field="request identity")

        records: list[dict[str, Any]] = []
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN")
            self._assert_profile_binding(
                connection,
                profile_id=profile.profile_id,
                profile_sha256=profile.digest,
            )
            for dataset in sorted(profile.enabled_datasets):
                request_id = request_ids[dataset]
                row = connection.execute(
                    """
                    SELECT request_id, profile_id, profile_sha256, dataset,
                           through_date, state, attempt_count, max_attempts,
                           inbox_bundle_id, api_bundle_content_sha256,
                           manifest_sha256, acquisition_cursor_after,
                           failure_code, failure_fingerprint
                    FROM online_sync_requests
                    WHERE request_id=? AND profile_id=?
                    """,
                    (request_id, profile.profile_id),
                ).fetchone()
                if row is None:
                    raise ContractError("Armsoft online application acquisition request is missing")
                if (
                    row["profile_sha256"] != profile.digest
                    or row["dataset"] != dataset
                    or row["through_date"] != normalized_through
                ):
                    raise ContractError("Armsoft online application acquisition request identity drifted")
                if row["state"] == "received" and (
                    not row["inbox_bundle_id"]
                    or not row["api_bundle_content_sha256"]
                    or not row["manifest_sha256"]
                    or not row["acquisition_cursor_after"]
                ):
                    raise ContractError("Armsoft online application received evidence is incomplete")
                records.append(dict(row))

        failed = tuple(record["dataset"] for record in records if record["state"] == "failed")
        waiting = tuple(record["dataset"] for record in records if record["state"] != "received")
        state = "source_failed" if failed else ("waiting" if waiting else "ready")
        evidence_records = [
            {
                "acquisition_cursor_after": record["acquisition_cursor_after"],
                "api_bundle_content_sha256": record["api_bundle_content_sha256"],
                "dataset": record["dataset"],
                "failure_code": record["failure_code"],
                "failure_fingerprint": record["failure_fingerprint"],
                "inbox_bundle_id": record["inbox_bundle_id"],
                "manifest_sha256": record["manifest_sha256"],
                "request_id": record["request_id"],
                "state": record["state"],
            }
            for record in records
        ]
        bundle_ids = {record["dataset"]: record["inbox_bundle_id"] for record in records} if state == "ready" else {}
        return MappingProxyType(
            {
                "bundle_ids": MappingProxyType(bundle_ids),
                "evidence_sha256": digest(evidence_records),
                "failed_datasets": failed,
                "production_cursor_advanced": False,
                "profile_id": profile.profile_id,
                "publication_eligible": False,
                "records": tuple(MappingProxyType(record) for record in evidence_records),
                "state": state,
                "through_date": normalized_through,
                "waiting_datasets": waiting,
            }
        )

    def acquisition_cursor(self, *, profile_id: str, dataset: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM online_acquisition_cursors WHERE profile_id=? AND dataset=?",
                (profile_id, dataset),
            ).fetchone()
        return dict(row) if row else None

    def audit_events(self, *, profile_id: str) -> tuple[dict[str, Any], ...]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM online_sync_audit_events
                WHERE profile_id=? ORDER BY occurred_at, rowid
                """,
                (profile_id,),
            ).fetchall()
        return tuple(dict(row) for row in rows)

    def acquisition_activation_baseline(
        self,
        *,
        profile: AccountantApiProfile,
        datasets: Sequence[str],
        inbox: ImmutableApiInbox,
        inbox_public_key_path: Path,
    ) -> Mapping[str, Any]:
        """Return a value-free, full-baseline receipt for acquisition activation.

        A production/reporting cursor is intentionally not created here.  The
        signed activation layer uses these immutable request identities only to
        prove that every enabled dataset has completed at least one full signed
        inbox acquisition under the exact profile.
        """

        contract = AccountantApiContract.load()
        profile.validate(contract)
        ordered = tuple(sorted(datasets))
        if (
            not ordered
            or len(set(ordered)) != len(ordered)
            or set(ordered) != set(profile.enabled_datasets)
        ):
            raise ContractError("Armsoft online activation dataset set differs from the exact profile")
        records: list[dict[str, Any]] = []
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN")
            for dataset in ordered:
                _safe_code(dataset.upper(), field="activation dataset")
                cursor = connection.execute(
                    """
                    SELECT * FROM online_acquisition_cursors
                    WHERE profile_id=? AND dataset=?
                    """,
                    (profile.profile_id, dataset),
                ).fetchone()
                if (
                    cursor is None
                    or cursor["profile_sha256"] != profile.digest
                    or cursor["last_full_at"] is None
                    or not isinstance(cursor["generation"], int)
                    or int(cursor["generation"]) <= 0
                ):
                    raise ContractError(
                        f"Armsoft online activation requires a full signed baseline for {dataset}"
                    )
                request = connection.execute(
                    """
                    SELECT request_id, profile_sha256, dataset, state,
                           inbox_bundle_id, api_bundle_content_sha256,
                           manifest_sha256, proposed_cursor,
                           acquisition_cursor_after, finished_at
                    FROM online_sync_requests
                    WHERE request_id=? AND profile_id=?
                    """,
                    (cursor["request_id"], profile.profile_id),
                ).fetchone()
                if (
                    request is None
                    or request["profile_sha256"] != profile.digest
                    or request["dataset"] != dataset
                    or request["state"] != "received"
                    or request["inbox_bundle_id"] != cursor["inbox_bundle_id"]
                    or request["api_bundle_content_sha256"]
                    != cursor["api_bundle_content_sha256"]
                    or request["acquisition_cursor_after"] != cursor["cursor_value"]
                    or request["finished_at"] != cursor["last_full_at"]
                    or cursor["cursor_kind"] != _cursor_kind(contract, dataset)
                    or not isinstance(request["manifest_sha256"], str)
                    or not SHA256_RE.fullmatch(request["manifest_sha256"])
                ):
                    raise ContractError(
                        f"Armsoft online activation baseline evidence is inconsistent for {dataset}"
                    )
                verified = inbox.verify(
                    str(cursor["inbox_bundle_id"]),
                    public_key_path=inbox_public_key_path,
                )
                source = verified.manifest["source"]
                contract_binding = verified.manifest["contract"]
                extraction = verified.manifest["extraction"]
                receive_result_sha256 = digest(
                    {
                        "api_bundle_content_sha256": verified.receipt.api_bundle_content_sha256,
                        "cursor_after": cursor["cursor_value"],
                        "manifest_sha256": verified.receipt.manifest_sha256,
                    }
                )
                audits = connection.execute(
                    """
                    SELECT result_sha256 FROM online_sync_audit_events
                    WHERE profile_id=? AND dataset=? AND request_id=?
                      AND action='receive' AND outcome='signed_inbox_stored'
                    """,
                    (profile.profile_id, dataset, cursor["request_id"]),
                ).fetchall()
                if (
                    verified.receipt.bundle_id != cursor["inbox_bundle_id"]
                    or verified.receipt.api_bundle_content_sha256
                    != cursor["api_bundle_content_sha256"]
                    or verified.receipt.manifest_sha256 != request["manifest_sha256"]
                    or verified.manifest["dataset"] != dataset
                    or verified.manifest["connector"]["version"] != CONNECTOR_VERSION
                    or source["profile_id"] != profile.profile_id
                    or source["profile_sha256"] != profile.digest
                    or source["company_code"] != profile.source_company_code
                    or source["product"] != profile.source_product
                    or source["edition"] != profile.source_edition
                    or source["source_version"] != profile.source_version
                    or source["source_build"] != profile.source_build
                    or contract_binding["online_contract_sha256"] != profile.online_contract_sha256
                    or contract_binding["openapi_sha256"] != profile.openapi_sha256
                    or extraction["proposed_cursor"] != request["proposed_cursor"]
                    or len(audits) != 1
                    or audits[0]["result_sha256"] != receive_result_sha256
                ):
                    raise ContractError(
                        f"Armsoft online activation baseline evidence is inconsistent for {dataset}"
                    )
                records.append(
                    {
                        "api_bundle_content_sha256": cursor["api_bundle_content_sha256"],
                        "checksums_sha256": verified.receipt.checksums_sha256,
                        "connector_version": CONNECTOR_VERSION,
                        "cursor_kind": cursor["cursor_kind"],
                        "cursor_sha256": digest({"cursor": cursor["cursor_value"]}),
                        "dataset": dataset,
                        "generation": int(cursor["generation"]),
                        "inbox_bundle_id": cursor["inbox_bundle_id"],
                        "last_full_at": cursor["last_full_at"],
                        "manifest_sha256": request["manifest_sha256"],
                        "page_count": verified.receipt.page_count,
                        "request_id": request["request_id"],
                        "row_count": verified.receipt.row_count,
                        "signature_sha256": verified.receipt.signature_sha256,
                    }
                )
        return MappingProxyType(
            {
                "dataset_count": len(records),
                "dataset_set_sha256": digest(ordered),
                "records": records,
                "records_sha256": digest(records),
            }
        )

    def validate_acquisition_activation_baseline(
        self,
        *,
        profile: AccountantApiProfile,
        baseline: Mapping[str, Any],
        inbox: ImmutableApiInbox,
        inbox_public_key_path: Path,
    ) -> None:
        """Revalidate a signed baseline while allowing later successful cursors."""

        contract = AccountantApiContract.load()
        profile.validate(contract)
        expected_keys = {"dataset_count", "dataset_set_sha256", "records", "records_sha256"}
        if not isinstance(baseline, Mapping) or set(baseline) != expected_keys:
            raise ContractError("Armsoft online activation baseline shape is invalid")
        records = baseline.get("records")
        if (
            not isinstance(records, list)
            or baseline.get("dataset_count") != len(records)
            or baseline.get("dataset_set_sha256") != digest(tuple(sorted(profile.enabled_datasets)))
            or baseline.get("records_sha256") != digest(records)
        ):
            raise ContractError("Armsoft online activation baseline identity is invalid")
        by_dataset = {
            record.get("dataset"): record
            for record in records
            if isinstance(record, Mapping) and isinstance(record.get("dataset"), str)
        }
        if set(by_dataset) != set(profile.enabled_datasets) or len(by_dataset) != len(records):
            raise ContractError("Armsoft online activation baseline dataset coverage is invalid")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN")
            for dataset in sorted(profile.enabled_datasets):
                signed = by_dataset[dataset]
                required = {
                    "api_bundle_content_sha256",
                    "checksums_sha256",
                    "connector_version",
                    "cursor_kind",
                    "cursor_sha256",
                    "dataset",
                    "generation",
                    "inbox_bundle_id",
                    "last_full_at",
                    "manifest_sha256",
                    "page_count",
                    "request_id",
                    "row_count",
                    "signature_sha256",
                }
                if set(signed) != required:
                    raise ContractError("Armsoft online activation baseline record shape is invalid")
                request = connection.execute(
                    """
                    SELECT profile_sha256, dataset, state, inbox_bundle_id,
                           api_bundle_content_sha256, manifest_sha256,
                           proposed_cursor, acquisition_cursor_after, finished_at
                    FROM online_sync_requests
                    WHERE request_id=? AND profile_id=?
                    """,
                    (signed["request_id"], profile.profile_id),
                ).fetchone()
                cursor = connection.execute(
                    """
                    SELECT * FROM online_acquisition_cursors
                    WHERE profile_id=? AND dataset=?
                    """,
                    (profile.profile_id, dataset),
                ).fetchone()
                verified = inbox.verify(
                    str(signed["inbox_bundle_id"]),
                    public_key_path=inbox_public_key_path,
                )
                source = verified.manifest["source"]
                contract_binding = verified.manifest["contract"]
                extraction = verified.manifest["extraction"]
                audits = connection.execute(
                    """
                    SELECT result_sha256 FROM online_sync_audit_events
                    WHERE profile_id=? AND dataset=? AND request_id=?
                      AND action='receive' AND outcome='signed_inbox_stored'
                    """,
                    (profile.profile_id, dataset, signed["request_id"]),
                ).fetchall()
                receive_result_sha256 = digest(
                    {
                        "api_bundle_content_sha256": signed["api_bundle_content_sha256"],
                        "cursor_after": request["acquisition_cursor_after"] if request else None,
                        "manifest_sha256": signed["manifest_sha256"],
                    }
                )
                if (
                    request is None
                    or request["profile_sha256"] != profile.digest
                    or request["dataset"] != dataset
                    or request["state"] != "received"
                    or request["inbox_bundle_id"] != signed["inbox_bundle_id"]
                    or request["api_bundle_content_sha256"]
                    != signed["api_bundle_content_sha256"]
                    or request["manifest_sha256"] != signed["manifest_sha256"]
                    or digest({"cursor": request["acquisition_cursor_after"]})
                    != signed["cursor_sha256"]
                    or request["finished_at"] != signed["last_full_at"]
                    or cursor is None
                    or cursor["profile_sha256"] != profile.digest
                    or cursor["last_full_at"] is None
                    or int(cursor["generation"]) < signed["generation"]
                    or signed["cursor_kind"] != _cursor_kind(contract, dataset)
                    or signed["connector_version"] != CONNECTOR_VERSION
                    or verified.receipt.bundle_id != signed["inbox_bundle_id"]
                    or verified.receipt.api_bundle_content_sha256
                    != signed["api_bundle_content_sha256"]
                    or verified.receipt.manifest_sha256 != signed["manifest_sha256"]
                    or verified.receipt.checksums_sha256 != signed["checksums_sha256"]
                    or verified.receipt.signature_sha256 != signed["signature_sha256"]
                    or verified.receipt.page_count != signed["page_count"]
                    or verified.receipt.row_count != signed["row_count"]
                    or verified.manifest["dataset"] != dataset
                    or verified.manifest["connector"]["version"] != signed["connector_version"]
                    or source["profile_id"] != profile.profile_id
                    or source["profile_sha256"] != profile.digest
                    or source["company_code"] != profile.source_company_code
                    or source["product"] != profile.source_product
                    or source["edition"] != profile.source_edition
                    or source["source_version"] != profile.source_version
                    or source["source_build"] != profile.source_build
                    or contract_binding["online_contract_sha256"] != profile.online_contract_sha256
                    or contract_binding["openapi_sha256"] != profile.openapi_sha256
                    or extraction["proposed_cursor"] != request["proposed_cursor"]
                    or len(audits) != 1
                    or audits[0]["result_sha256"] != receive_result_sha256
                ):
                    raise ContractError(
                        f"Armsoft online activation baseline is missing or changed for {dataset}"
                    )
                if int(cursor["generation"]) == signed["generation"] and (
                    cursor["inbox_bundle_id"] != signed["inbox_bundle_id"]
                    or cursor["api_bundle_content_sha256"]
                    != signed["api_bundle_content_sha256"]
                    or cursor["cursor_kind"] != signed["cursor_kind"]
                    or digest({"cursor": cursor["cursor_value"]}) != signed["cursor_sha256"]
                    or cursor["last_full_at"] != signed["last_full_at"]
                ):
                    raise ContractError(
                        f"Armsoft online activation current cursor was rebound for {dataset}"
                    )

    def status(self, *, profile_id: str) -> Mapping[str, Any]:
        with self._lock, self._connect() as connection:
            counts = connection.execute(
                """
                SELECT state, COUNT(*) AS count FROM online_sync_requests
                WHERE profile_id=? GROUP BY state
                """,
                (profile_id,),
            ).fetchall()
            cursors = connection.execute(
                """
                SELECT dataset, cursor_kind, cursor_value, generation,
                       changed_at, last_full_at, inbox_bundle_id,
                       api_bundle_content_sha256
                FROM online_acquisition_cursors
                WHERE profile_id=? ORDER BY dataset
                """,
                (profile_id,),
            ).fetchall()
            latest = connection.execute(
                """
                SELECT request_id, dataset, state, attempt_count, max_attempts,
                       requested_at, finished_at, failure_code,
                       inbox_bundle_id, api_bundle_content_sha256
                FROM online_sync_requests WHERE profile_id=?
                ORDER BY requested_at DESC, rowid DESC LIMIT 1
                """,
                (profile_id,),
            ).fetchone()
        return {
                "profile_id": profile_id,
                "request_counts": {str(row["state"]): int(row["count"]) for row in counts},
                "acquisition_cursors": [
                    {
                        "api_bundle_content_sha256": row["api_bundle_content_sha256"],
                        "changed_at": row["changed_at"],
                        "cursor_kind": row["cursor_kind"],
                        "cursor_sha256": digest({"cursor": row["cursor_value"]}),
                        "dataset": row["dataset"],
                        "generation": int(row["generation"]),
                        "inbox_bundle_id": row["inbox_bundle_id"],
                        "last_full_at": row["last_full_at"],
                    }
                    for row in cursors
                ],
                "latest_request": dict(latest) if latest else None,
                "production_cursor_present": False,
                "projection_present": False,
                "publication_eligible": False,
            }


class _OnlineLeaseHeartbeat:
    def __init__(
        self,
        repository: OnlineSyncStateRepository,
        *,
        request_id: str,
        profile_id: str,
        attempt_count: int,
        lease_seconds: int,
        heartbeat_seconds: float,
        clock: Callable[[], dt.datetime],
    ) -> None:
        self.repository = repository
        self.request_id = request_id
        self.profile_id = profile_id
        self.attempt_count = attempt_count
        self.lease_seconds = lease_seconds
        self.heartbeat_seconds = heartbeat_seconds
        self.clock = clock
        self._stop = threading.Event()
        self._failure: BaseException | None = None
        self._thread = threading.Thread(
            target=self._run,
            name=f"a1-armsoft-online-lease-{request_id}",
            daemon=True,
        )

    def start(self) -> None:
        if not self.repository.renew_lease(
            self.request_id,
            profile_id=self.profile_id,
            attempt_count=self.attempt_count,
            lease_seconds=self.lease_seconds,
            now=self.clock(),
        ):
            raise SourceError("Armsoft online sync lease heartbeat could not start")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=max(5.0, self.heartbeat_seconds + 1.0))
        if self._thread.is_alive():
            raise SourceError("Armsoft online sync lease heartbeat did not stop")

    def raise_if_failed(self) -> None:
        if self._failure is not None:
            raise SourceError("Armsoft online sync lease heartbeat failed") from self._failure

    def _run(self) -> None:
        while not self._stop.wait(self.heartbeat_seconds):
            try:
                renewed = self.repository.renew_lease(
                    self.request_id,
                    profile_id=self.profile_id,
                    attempt_count=self.attempt_count,
                    lease_seconds=self.lease_seconds,
                    now=self.clock(),
                )
                if not renewed:
                    raise SourceError("Armsoft online sync lease heartbeat lost its fence")
            except BaseException as exc:
                self._failure = exc
                self._stop.set()
                return


class OnlineSyncRunner:
    """Fetch one queued API dataset into the signed inbox, without projection."""

    def __init__(
        self,
        *,
        repository: OnlineSyncStateRepository,
        inbox: ImmutableApiInbox,
        client: AccountantApiClient,
        private_key_path: Path,
        lease_seconds: int = 300,
        heartbeat_seconds: float = 60.0,
        clock: Callable[[], dt.datetime] | None = None,
    ) -> None:
        if (
            isinstance(lease_seconds, bool)
            or not isinstance(lease_seconds, int)
            or not 30 <= lease_seconds <= 3600
            or isinstance(heartbeat_seconds, bool)
            or not isinstance(heartbeat_seconds, (int, float))
            or not 0 < heartbeat_seconds <= lease_seconds / 3
        ):
            raise ContractError("Armsoft online sync runner lease heartbeat interval is invalid")
        self.repository = repository
        self.inbox = inbox
        self.client = client
        self.private_key_path = private_key_path
        self.lease_seconds = lease_seconds
        self.heartbeat_seconds = float(heartbeat_seconds)
        self.clock = clock or (lambda: dt.datetime.now(dt.timezone.utc))

    @staticmethod
    def _failure(exc: BaseException) -> tuple[str, bool]:
        if isinstance(exc, AuthorizationError):
            return "API_AUTHORIZATION_REJECTED", False
        if isinstance(exc, ContractError):
            return "ONLINE_CONTRACT_REJECTED", False
        if isinstance(exc, SourceError):
            message = str(exc).lower()
            retryable = any(
                fragment in message
                for fragment in (
                    "retry budget",
                    "transport failed",
                    "unexpected http status 429",
                    "unexpected http status 502",
                    "unexpected http status 503",
                    "unexpected http status 504",
                )
            )
            return ("ONLINE_SOURCE_TEMPORARY" if retryable else "ONLINE_SOURCE_REJECTED"), retryable
        return "ONLINE_INTERNAL_FAILURE", False

    def run_once(self) -> Mapping[str, Any] | None:
        profile = self.client.profile
        contract = self.client.contract
        claimed = self.repository.claim(
            profile=profile,
            lease_seconds=self.lease_seconds,
            now=self.clock(),
        )
        if claimed is None:
            return None
        request_id = str(claimed["request_id"])
        attempt_count = int(claimed["attempt_count"])
        heartbeat = _OnlineLeaseHeartbeat(
            self.repository,
            request_id=request_id,
            profile_id=profile.profile_id,
            attempt_count=attempt_count,
            lease_seconds=self.lease_seconds,
            heartbeat_seconds=self.heartbeat_seconds,
            clock=self.clock,
        )
        heartbeat_started = False
        try:
            heartbeat.start()
            heartbeat_started = True
            dataset = str(claimed["dataset"])
            kind = _cursor_kind(contract, dataset)
            operation = contract.operations[dataset]
            full_refresh = bool(claimed["force_full"]) or claimed["cursor_before"] is None
            if operation.window_mode in {"as_of", "full_snapshot"}:
                full_refresh = True
            elif operation.window_mode in {"date_range", "modified_since"} and claimed["last_full_at_before"] is not None:
                last_full = dt.datetime.fromisoformat(str(claimed["last_full_at_before"]).replace("Z", "+00:00"))
                due_at = last_full + dt.timedelta(days=profile.full_baseline_interval_days)
                current_time = dt.datetime.fromisoformat(_now_text(self.clock()).replace("Z", "+00:00"))
                full_refresh = full_refresh or current_time >= due_at
            initial_start_date = claimed["initial_start_date"]
            if full_refresh and initial_start_date is None:
                initial_start_date = claimed["baseline_start_date_before"]
            parameters = self.client.plan_incremental_parameters(
                dataset,
                cursor=None if full_refresh else claimed["cursor_before"],
                through_date=str(claimed["through_date"]),
                initial_start_date=initial_start_date,
            )
            bound_parameters = dict(parameters)
            if operation.pagination:
                bound_parameters["pageSize"] = profile.page_size
            extraction_id = f"{request_id}-attempt-{attempt_count}"
            fetched_at = _now_text(self.clock())
            self.repository.bind_plan(
                request_id,
                profile_id=profile.profile_id,
                attempt_count=attempt_count,
                cursor_kind=kind,
                parameters=bound_parameters,
                planned_full_refresh=full_refresh,
                extraction_id=extraction_id,
                fetched_at=fetched_at,
                now=self.clock(),
            )
            bundle = self.client.fetch_dataset(
                dataset,
                parameters,
                extraction_id=extraction_id,
                fetched_at=fetched_at,
            )
            heartbeat.raise_if_failed()
            cursor_after = str(claimed["through_date"]) if kind == "date" else fetched_at
            receipt = self.inbox.publish(
                bundle,
                private_key_path=self.private_key_path,
                bundle_id=extraction_id,
            )
            heartbeat.raise_if_failed()
            heartbeat.stop()
            heartbeat_started = False
            received = self.repository.finish_received(
                request_id,
                profile=profile,
                attempt_count=attempt_count,
                bundle=bundle,
                receipt=receipt,
                cursor_kind=kind,
                acquisition_cursor_after=cursor_after,
                now=self.clock(),
            )
            return MappingProxyType(
                {
                    "api_bundle_content_sha256": received["api_bundle_content_sha256"],
                    "attempt_count": attempt_count,
                    "dataset": received["dataset"],
                    "inbox_bundle_id": received["inbox_bundle_id"],
                    "production_cursor_advanced": False,
                    "publication_eligible": False,
                    "request_id": request_id,
                    "state": received["state"],
                }
            )
        except Exception as exc:
            if heartbeat_started:
                with contextlib.suppress(Exception):
                    heartbeat.stop()
            failure_code, retryable = self._failure(exc)
            try:
                failed = self.repository.finish_failure(
                    request_id,
                    profile_id=profile.profile_id,
                    attempt_count=attempt_count,
                    failure_code=failure_code,
                    retryable=retryable,
                    now=self.clock(),
                )
            except SourceError:
                return MappingProxyType(
                    {
                        "attempt_count": attempt_count,
                        "failure_code": "LEASE_LOST",
                        "publication_eligible": False,
                        "request_id": request_id,
                        "state": "lease_lost",
                    }
                )
            return MappingProxyType(
                {
                    "attempt_count": attempt_count,
                    "failure_code": failed["failure_code"],
                    "publication_eligible": False,
                    "request_id": request_id,
                    "state": failed["state"],
                }
            )
