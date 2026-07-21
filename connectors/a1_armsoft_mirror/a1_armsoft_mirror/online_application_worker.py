"""Durable no-network handoff from signed Armsoft acquisition to staging."""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import re
import sqlite3
import stat
import threading
import uuid
from collections.abc import Callable, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .canonical import canonical_json, date_text, digest, timestamp_text
from .contract import MirrorContract
from .errors import ContractError, SourceError
from .online_api import AccountantApiContract, AccountantApiProfile
from .online_application import OnlineApplicationCycleReceipt, OnlineApplicationRepository
from .online_inbox import ImmutableApiInbox
from .online_staging import OnlineMirrorMappingContract, VerifiedApiInboxStager
from .online_sync import OnlineSyncStateRepository
from .online_worker import (
    ENV_INBOX,
    _owner_directory,
    _owner_file,
    _required_path,
    enqueue_daily_online_from_env,
    schedule_context_from_env,
)

ONLINE_APPLICATION_QUEUE_SCHEMA_VERSION = 1
SAFE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
SAFE_CODE_RE = re.compile(r"[A-Z][A-Z0-9_]{2,63}\Z")
ENV_APPLICATION_QUEUE = "A1_ARMSOFT_ONLINE_APPLICATION_QUEUE_DB"
ENV_APPLICATION_DB = "A1_ARMSOFT_ONLINE_APPLICATION_DB"
ENV_INBOX_PUBLIC_KEY = "A1_ARMSOFT_ONLINE_SIGNING_PUBLIC_KEY"


def _now_text(value: dt.datetime | str | None = None) -> str:
    if value is None:
        value = dt.datetime.now(dt.timezone.utc)
    return timestamp_text(value, field="online_application_queue_time") or ""


def _plus_seconds(value: str, seconds: int) -> str:
    current = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    return _now_text(current + dt.timedelta(seconds=seconds))


def _safe_id(value: str, *, field: str) -> str:
    if not isinstance(value, str) or not SAFE_ID_RE.fullmatch(value):
        raise ContractError(f"Armsoft online application queue {field} is invalid")
    return value


def _safe_code(value: str, *, field: str) -> str:
    if not isinstance(value, str) or not SAFE_CODE_RE.fullmatch(value):
        raise ContractError(f"Armsoft online application queue {field} is invalid")
    return value


class OnlineApplicationQueueRepository:
    """Owner-only durable queue; it stores identities and receipts, never source rows."""

    def __init__(self, path: Path, *, create: bool = True) -> None:
        expanded = Path(path).expanduser()
        if not expanded.is_absolute() or expanded.is_symlink() or expanded.parent.is_symlink():
            raise ContractError("Armsoft online application queue database path is unsafe")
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
                raise ContractError("Armsoft online application queue parent must be owner-only")
        elif create:
            parent.mkdir(mode=0o700, parents=True)
            parent.chmod(0o700)
        else:
            raise ContractError("Armsoft online application queue parent does not exist")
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
            raise ContractError("Armsoft online application queue database does not exist")
        metadata = os.lstat(self.path)
        if (
            not stat.S_ISREG(metadata.st_mode)
            or stat.S_ISLNK(metadata.st_mode)
            or metadata.st_uid != os.getuid()
            or stat.S_IMODE(metadata.st_mode) != 0o600
        ):
            raise ContractError("Armsoft online application queue database must be owner-only mode 0600")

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
                CREATE TABLE IF NOT EXISTS online_application_requests (
                    request_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL,
                    profile_sha256 TEXT NOT NULL,
                    through_date TEXT NOT NULL,
                    acquisition_request_ids_json TEXT NOT NULL,
                    acquisition_request_ids_sha256 TEXT NOT NULL,
                    mapping_contract_sha256 TEXT NOT NULL,
                    online_contract_sha256 TEXT NOT NULL,
                    sql_mirror_contract_sha256 TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    request_sha256 TEXT NOT NULL,
                    requested_at TEXT NOT NULL,
                    not_before TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('queued', 'waiting', 'running', 'staged', 'failed')),
                    check_count INTEGER NOT NULL DEFAULT 0 CHECK(check_count >= 0),
                    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(attempt_count BETWEEN 0 AND 10),
                    max_attempts INTEGER NOT NULL CHECK(max_attempts BETWEEN 1 AND 10),
                    claimed_at TEXT,
                    lease_expires_at TEXT,
                    last_evidence_state TEXT,
                    last_evidence_sha256 TEXT,
                    cycle_id TEXT,
                    cycle_content_sha256 TEXT,
                    source_set_sha256 TEXT,
                    finished_at TEXT,
                    failure_code TEXT,
                    failure_fingerprint TEXT,
                    UNIQUE(profile_id, through_date, acquisition_request_ids_sha256)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS online_application_one_running_profile
                    ON online_application_requests(profile_id) WHERE state='running';
                CREATE TABLE IF NOT EXISTS online_application_queue_audit_events (
                    event_id TEXT PRIMARY KEY,
                    occurred_at TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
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
                CREATE TRIGGER IF NOT EXISTS online_application_queue_identity_immutable
                BEFORE UPDATE ON online_application_requests WHEN
                    OLD.request_id != NEW.request_id OR
                    OLD.profile_id != NEW.profile_id OR
                    OLD.profile_sha256 != NEW.profile_sha256 OR
                    OLD.through_date != NEW.through_date OR
                    OLD.acquisition_request_ids_json != NEW.acquisition_request_ids_json OR
                    OLD.acquisition_request_ids_sha256 != NEW.acquisition_request_ids_sha256 OR
                    OLD.mapping_contract_sha256 != NEW.mapping_contract_sha256 OR
                    OLD.online_contract_sha256 != NEW.online_contract_sha256 OR
                    OLD.sql_mirror_contract_sha256 != NEW.sql_mirror_contract_sha256 OR
                    OLD.actor != NEW.actor OR OLD.request_sha256 != NEW.request_sha256 OR
                    OLD.requested_at != NEW.requested_at OR OLD.max_attempts != NEW.max_attempts
                BEGIN
                    SELECT RAISE(ABORT, 'online application queue identity is immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS online_application_queue_request_no_delete
                BEFORE DELETE ON online_application_requests BEGIN
                    SELECT RAISE(ABORT, 'online application queue requests are append-preserved');
                END;
                CREATE TRIGGER IF NOT EXISTS online_application_queue_audit_immutable_update
                BEFORE UPDATE ON online_application_queue_audit_events BEGIN
                    SELECT RAISE(ABORT, 'online application queue audit is append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS online_application_queue_audit_immutable_delete
                BEFORE DELETE ON online_application_queue_audit_events BEGIN
                    SELECT RAISE(ABORT, 'online application queue audit is append-only');
                END;
                """
            )
            connection.execute(
                "INSERT OR IGNORE INTO schema_metadata(schema_version, created_at) VALUES (?, ?)",
                (ONLINE_APPLICATION_QUEUE_SCHEMA_VERSION, _now_text()),
            )
        os.chmod(self.path, 0o600)
        self._verify_schema()

    def _verify_schema(self) -> None:
        required = {
            "online_application_queue_audit_events",
            "online_application_requests",
            "schema_metadata",
        }
        with self._lock, self._connect() as connection:
            row = connection.execute("SELECT schema_version FROM schema_metadata").fetchone()
            tables = {
                str(item["name"]) for item in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
        if row is None or row["schema_version"] != ONLINE_APPLICATION_QUEUE_SCHEMA_VERSION or not required <= tables:
            raise ContractError("Armsoft online application queue schema is not supported")

    @staticmethod
    def _request_body(row: Mapping[str, Any], request_ids: Mapping[str, str]) -> dict[str, Any]:
        return {
            "acquisition_request_ids": dict(sorted(request_ids.items())),
            "actor": row["actor"],
            "mapping_contract_sha256": row["mapping_contract_sha256"],
            "max_attempts": int(row["max_attempts"]),
            "online_contract_sha256": row["online_contract_sha256"],
            "profile_id": row["profile_id"],
            "profile_sha256": row["profile_sha256"],
            "sql_mirror_contract_sha256": row["sql_mirror_contract_sha256"],
            "through_date": row["through_date"],
        }

    def _verified_row(self, row: Mapping[str, Any]) -> dict[str, Any]:
        try:
            request_ids = json.loads(row["acquisition_request_ids_json"])
        except (TypeError, json.JSONDecodeError) as exc:
            raise ContractError("Armsoft online application queue request inventory is invalid") from exc
        if (
            not isinstance(request_ids, dict)
            or any(not isinstance(key, str) or not isinstance(value, str) for key, value in request_ids.items())
            or canonical_json(request_ids) != row["acquisition_request_ids_json"]
            or digest(request_ids) != row["acquisition_request_ids_sha256"]
            or digest(self._request_body(row, request_ids)) != row["request_sha256"]
        ):
            raise ContractError("Armsoft online application queue request integrity failed")
        result = dict(row)
        result["acquisition_request_ids"] = request_ids
        return result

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
            INSERT INTO online_application_queue_audit_events(
                event_id, occurred_at, profile_id, request_id, attempt_count,
                actor, action, outcome, request_sha256, result_sha256,
                reason_code, failure_fingerprint
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"online-app-audit-{uuid.uuid4().hex}",
                occurred_at,
                request["profile_id"],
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
        stager: VerifiedApiInboxStager,
        through_date: str,
        acquisition_request_ids: Mapping[str, str],
        actor: str,
        max_attempts: int = 3,
        now: dt.datetime | str | None = None,
    ) -> tuple[str, bool]:
        profile.validate(stager.online_contract)
        normalized_date = date_text(through_date, field="through_date") or ""
        normalized_actor = _safe_id(actor, field="actor")
        if (
            not isinstance(acquisition_request_ids, Mapping)
            or set(acquisition_request_ids) != set(profile.enabled_datasets)
            or len(set(acquisition_request_ids.values())) != len(acquisition_request_ids)
            or any(
                not isinstance(dataset, str) or not isinstance(request_id, str)
                for dataset, request_id in acquisition_request_ids.items()
            )
        ):
            raise ContractError("Armsoft online application queue inventory differs from the exact profile")
        request_ids = dict(sorted(acquisition_request_ids.items()))
        for request_id in request_ids.values():
            _safe_id(request_id, field="acquisition request identity")
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 10:
            raise ContractError("Armsoft online application queue retry limit is invalid")
        body = {
            "acquisition_request_ids": request_ids,
            "actor": normalized_actor,
            "mapping_contract_sha256": stager.mapping_contract.digest,
            "max_attempts": max_attempts,
            "online_contract_sha256": stager.online_contract.digest,
            "profile_id": profile.profile_id,
            "profile_sha256": profile.digest,
            "sql_mirror_contract_sha256": stager.mirror_contract.digest,
            "through_date": normalized_date,
        }
        request_sha256 = digest(body)
        request_id = f"online-app-request-{request_sha256[:48]}"
        requested_at = _now_text(now)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            profile_rows = connection.execute(
                "SELECT DISTINCT profile_sha256 FROM online_application_requests WHERE profile_id=?",
                (profile.profile_id,),
            ).fetchall()
            if any(row["profile_sha256"] != profile.digest for row in profile_rows):
                raise ContractError("Armsoft online application queue profile identity drifted")
            existing = connection.execute(
                "SELECT * FROM online_application_requests WHERE request_id=?",
                (request_id,),
            ).fetchone()
            if existing is not None:
                verified = self._verified_row(existing)
                if verified["request_sha256"] != request_sha256:
                    raise ContractError("Armsoft online application queue request identity was reused")
                self._audit(
                    connection,
                    occurred_at=requested_at,
                    request=verified,
                    action="enqueue",
                    outcome="deduplicated",
                    result_sha256=digest({"request_id": request_id}),
                )
                return request_id, False
            connection.execute(
                """
                INSERT INTO online_application_requests(
                    request_id, profile_id, profile_sha256, through_date,
                    acquisition_request_ids_json, acquisition_request_ids_sha256,
                    mapping_contract_sha256, online_contract_sha256,
                    sql_mirror_contract_sha256, actor, request_sha256,
                    requested_at, not_before, state, max_attempts
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', ?)
                """,
                (
                    request_id,
                    profile.profile_id,
                    profile.digest,
                    normalized_date,
                    canonical_json(request_ids),
                    digest(request_ids),
                    stager.mapping_contract.digest,
                    stager.online_contract.digest,
                    stager.mirror_contract.digest,
                    normalized_actor,
                    request_sha256,
                    requested_at,
                    requested_at,
                    max_attempts,
                ),
            )
            created = self._verified_row(
                connection.execute(
                    "SELECT * FROM online_application_requests WHERE request_id=?",
                    (request_id,),
                ).fetchone()
            )
            self._audit(
                connection,
                occurred_at=requested_at,
                request=created,
                action="enqueue",
                outcome="created",
                result_sha256=digest({"request_id": request_id}),
            )
        return request_id, True

    def next_candidate(
        self,
        *,
        profile: AccountantApiProfile,
        now: dt.datetime | str | None = None,
    ) -> dict[str, Any] | None:
        current = _now_text(now)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            profile_rows = connection.execute(
                "SELECT DISTINCT profile_sha256 FROM online_application_requests WHERE profile_id=?",
                (profile.profile_id,),
            ).fetchall()
            if any(row["profile_sha256"] != profile.digest for row in profile_rows):
                raise ContractError("Armsoft online application queue profile identity drifted")
            expired = connection.execute(
                """
                SELECT * FROM online_application_requests
                WHERE profile_id=? AND profile_sha256=? AND state='running'
                  AND lease_expires_at<=?
                ORDER BY requested_at, request_id
                """,
                (profile.profile_id, profile.digest, current),
            ).fetchall()
            for expired_row in expired:
                expired_request = self._verified_row(expired_row)
                retry = int(expired_row["attempt_count"]) < int(expired_row["max_attempts"])
                next_state = "queued" if retry else "failed"
                fingerprint = digest(
                    {
                        "failure_code": "APPLICATION_LEASE_EXPIRED",
                        "profile_sha256": expired_row["profile_sha256"],
                        "request_sha256": expired_row["request_sha256"],
                    }
                )
                connection.execute(
                    """
                    UPDATE online_application_requests
                    SET state=?, not_before=?, lease_expires_at=NULL,
                        finished_at=?, failure_code='APPLICATION_LEASE_EXPIRED',
                        failure_fingerprint=?
                    WHERE request_id=? AND state='running'
                    """,
                    (
                        next_state,
                        _plus_seconds(current, min(300, 2 ** int(expired_row["attempt_count"]))),
                        None if retry else current,
                        fingerprint,
                        expired_row["request_id"],
                    ),
                )
                self._audit(
                    connection,
                    occurred_at=current,
                    request=expired_request,
                    action="lease",
                    outcome="retry_queued" if retry else "failed",
                    reason_code="APPLICATION_LEASE_EXPIRED",
                    failure_fingerprint=fingerprint,
                )
            exhausted = connection.execute(
                """
                SELECT * FROM online_application_requests
                WHERE profile_id=? AND state IN ('queued', 'waiting')
                  AND attempt_count>=max_attempts
                """,
                (profile.profile_id,),
            ).fetchall()
            for exhausted_row in exhausted:
                exhausted_request = self._verified_row(exhausted_row)
                fingerprint = digest(
                    {
                        "failure_code": "APPLICATION_RETRY_EXHAUSTED",
                        "profile_sha256": exhausted_row["profile_sha256"],
                        "request_sha256": exhausted_row["request_sha256"],
                    }
                )
                connection.execute(
                    """
                    UPDATE online_application_requests
                    SET state='failed', finished_at=?,
                        failure_code='APPLICATION_RETRY_EXHAUSTED', failure_fingerprint=?
                    WHERE request_id=? AND state IN ('queued', 'waiting')
                    """,
                    (current, fingerprint, exhausted_row["request_id"]),
                )
                self._audit(
                    connection,
                    occurred_at=current,
                    request=exhausted_request,
                    action="attempt",
                    outcome="failed",
                    reason_code="APPLICATION_RETRY_EXHAUSTED",
                    failure_fingerprint=fingerprint,
                )
            row = connection.execute(
                """
                SELECT candidate.* FROM online_application_requests AS candidate
                WHERE candidate.profile_id=? AND candidate.profile_sha256=?
                  AND candidate.state IN ('queued', 'waiting') AND candidate.not_before<=?
                  AND candidate.attempt_count<candidate.max_attempts
                  AND NOT EXISTS (
                      SELECT 1 FROM online_application_requests AS active
                      WHERE active.profile_id=candidate.profile_id
                        AND active.state='running'
                  )
                ORDER BY candidate.requested_at, candidate.request_id LIMIT 1
                """,
                (profile.profile_id, profile.digest, current),
            ).fetchone()
            return None if row is None else self._verified_row(row)

    def defer_waiting(
        self,
        request_id: str,
        *,
        profile_id: str,
        evidence_sha256: str,
        delay_seconds: int = 60,
        now: dt.datetime | str | None = None,
    ) -> dict[str, Any]:
        _safe_id(request_id, field="request identity")
        if not re.fullmatch(r"[0-9a-f]{64}", evidence_sha256):
            raise ContractError("Armsoft online application queue evidence digest is invalid")
        if isinstance(delay_seconds, bool) or not isinstance(delay_seconds, int) or not 1 <= delay_seconds <= 3600:
            raise ContractError("Armsoft online application queue wait interval is invalid")
        current = _now_text(now)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM online_application_requests WHERE request_id=? AND profile_id=?",
                (request_id, profile_id),
            ).fetchone()
            if row is None or row["state"] not in {"queued", "waiting"}:
                raise SourceError("Armsoft online application queue request is no longer waiting")
            request = self._verified_row(row)
            connection.execute(
                """
                UPDATE online_application_requests
                SET state='waiting', check_count=check_count+1, not_before=?,
                    last_evidence_state='waiting', last_evidence_sha256=?,
                    failure_code=NULL, failure_fingerprint=NULL
                WHERE request_id=? AND state IN ('queued', 'waiting')
                """,
                (_plus_seconds(current, delay_seconds), evidence_sha256, request_id),
            )
            self._audit(
                connection,
                occurred_at=current,
                request=request,
                action="source_evidence",
                outcome="waiting",
                result_sha256=evidence_sha256,
            )
            updated = connection.execute(
                "SELECT * FROM online_application_requests WHERE request_id=?",
                (request_id,),
            ).fetchone()
            return self._verified_row(updated)

    def reject_unclaimed(
        self,
        request_id: str,
        *,
        profile_id: str,
        failure_code: str,
        evidence_sha256: str | None = None,
        now: dt.datetime | str | None = None,
    ) -> dict[str, Any]:
        _safe_id(request_id, field="request identity")
        _safe_code(failure_code, field="failure code")
        if evidence_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", evidence_sha256):
            raise ContractError("Armsoft online application queue evidence digest is invalid")
        current = _now_text(now)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM online_application_requests WHERE request_id=? AND profile_id=?",
                (request_id, profile_id),
            ).fetchone()
            if row is None or row["state"] not in {"queued", "waiting"}:
                raise SourceError("Armsoft online application queue request cannot be rejected")
            request = self._verified_row(row)
            fingerprint = digest(
                {
                    "evidence_sha256": evidence_sha256,
                    "failure_code": failure_code,
                    "profile_sha256": row["profile_sha256"],
                    "request_sha256": row["request_sha256"],
                }
            )
            connection.execute(
                """
                UPDATE online_application_requests
                SET state='failed', finished_at=?, last_evidence_state='source_failed',
                    last_evidence_sha256=?, failure_code=?, failure_fingerprint=?
                WHERE request_id=? AND state IN ('queued', 'waiting')
                """,
                (current, evidence_sha256, failure_code, fingerprint, request_id),
            )
            self._audit(
                connection,
                occurred_at=current,
                request=request,
                action="source_evidence",
                outcome="failed",
                result_sha256=evidence_sha256,
                reason_code=failure_code,
                failure_fingerprint=fingerprint,
            )
            updated = connection.execute(
                "SELECT * FROM online_application_requests WHERE request_id=?",
                (request_id,),
            ).fetchone()
            return self._verified_row(updated)

    def retry_unclaimed(
        self,
        request_id: str,
        *,
        profile_id: str,
        failure_code: str,
        now: dt.datetime | str | None = None,
    ) -> dict[str, Any]:
        """Bound a temporary evidence-store failure without treating incomplete evidence as an attempt."""

        _safe_id(request_id, field="request identity")
        _safe_code(failure_code, field="failure code")
        current = _now_text(now)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM online_application_requests WHERE request_id=? AND profile_id=?",
                (request_id, profile_id),
            ).fetchone()
            if row is None or row["state"] not in {"queued", "waiting"}:
                raise SourceError("Armsoft online application queue request cannot record an evidence retry")
            self._verified_row(row)
            attempt_count = int(row["attempt_count"]) + 1
            will_retry = attempt_count < int(row["max_attempts"])
            next_state = "queued" if will_retry else "failed"
            fingerprint = digest(
                {
                    "failure_code": failure_code,
                    "profile_sha256": row["profile_sha256"],
                    "request_sha256": row["request_sha256"],
                }
            )
            connection.execute(
                """
                UPDATE online_application_requests
                SET state=?, attempt_count=?, not_before=?, finished_at=?,
                    last_evidence_state='runtime_failure', last_evidence_sha256=NULL,
                    failure_code=?,
                    failure_fingerprint=?
                WHERE request_id=? AND state IN ('queued', 'waiting')
                """,
                (
                    next_state,
                    attempt_count,
                    _plus_seconds(current, min(300, 2**attempt_count)),
                    None if will_retry else current,
                    failure_code,
                    fingerprint,
                    request_id,
                ),
            )
            updated = self._verified_row(
                connection.execute(
                    "SELECT * FROM online_application_requests WHERE request_id=?",
                    (request_id,),
                ).fetchone()
            )
            self._audit(
                connection,
                occurred_at=current,
                request=updated,
                action="source_evidence",
                outcome="retry_queued" if will_retry else "failed",
                reason_code=failure_code,
                failure_fingerprint=fingerprint,
            )
            return updated

    def claim(
        self,
        request_id: str,
        *,
        profile: AccountantApiProfile,
        evidence_sha256: str,
        lease_seconds: int = 300,
        now: dt.datetime | str | None = None,
    ) -> dict[str, Any]:
        _safe_id(request_id, field="request identity")
        if not re.fullmatch(r"[0-9a-f]{64}", evidence_sha256):
            raise ContractError("Armsoft online application queue evidence digest is invalid")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 30 <= lease_seconds <= 3600:
            raise ContractError("Armsoft online application queue lease duration is invalid")
        current = _now_text(now)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM online_application_requests WHERE request_id=? AND profile_id=?",
                (request_id, profile.profile_id),
            ).fetchone()
            if (
                row is None
                or row["profile_sha256"] != profile.digest
                or row["state"] not in {"queued", "waiting"}
                or int(row["attempt_count"]) >= int(row["max_attempts"])
            ):
                raise SourceError("Armsoft online application queue request cannot be claimed")
            self._verified_row(row)
            updated = connection.execute(
                """
                UPDATE online_application_requests
                SET state='running', attempt_count=attempt_count+1,
                    claimed_at=?, lease_expires_at=?, last_evidence_state='ready',
                    last_evidence_sha256=?, finished_at=NULL,
                    failure_code=NULL, failure_fingerprint=NULL
                WHERE request_id=? AND state IN ('queued', 'waiting')
                """,
                (_plus_seconds(current, 0), _plus_seconds(current, lease_seconds), evidence_sha256, request_id),
            )
            if updated.rowcount != 1:
                raise SourceError("Armsoft online application queue claim lost its atomic race")
            claimed = self._verified_row(
                connection.execute(
                    "SELECT * FROM online_application_requests WHERE request_id=?",
                    (request_id,),
                ).fetchone()
            )
            self._audit(
                connection,
                occurred_at=current,
                request=claimed,
                action="claim",
                outcome="running",
                result_sha256=evidence_sha256,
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
        current = _now_text(now)
        with self._lock, self._connect() as connection:
            updated = connection.execute(
                """
                UPDATE online_application_requests SET lease_expires_at=?
                WHERE request_id=? AND profile_id=? AND state='running'
                  AND attempt_count=? AND lease_expires_at>?
                """,
                (_plus_seconds(current, lease_seconds), request_id, profile_id, attempt_count, current),
            )
        return updated.rowcount == 1

    def finish_staged(
        self,
        request_id: str,
        *,
        profile: AccountantApiProfile,
        attempt_count: int,
        evidence_sha256: str,
        receipt: OnlineApplicationCycleReceipt,
        now: dt.datetime | str | None = None,
    ) -> dict[str, Any]:
        current = _now_text(now)
        if (
            receipt.profile_id != profile.profile_id
            or receipt.financial_reconciliation_eligible
            or receipt.publication_eligible
            or receipt.production_cursor_advanced
        ):
            raise ContractError("Armsoft online application cycle receipt crossed the publication boundary")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM online_application_requests WHERE request_id=? AND profile_id=?",
                (request_id, profile.profile_id),
            ).fetchone()
            if (
                row is None
                or row["state"] != "running"
                or row["profile_sha256"] != profile.digest
                or int(row["attempt_count"]) != attempt_count
                or row["lease_expires_at"] <= current
                or row["last_evidence_sha256"] != evidence_sha256
            ):
                raise SourceError("Armsoft online application queue staging lease is no longer active")
            self._verified_row(row)
            updated = connection.execute(
                """
                UPDATE online_application_requests
                SET state='staged', lease_expires_at=NULL, cycle_id=?,
                    cycle_content_sha256=?, source_set_sha256=?, finished_at=?,
                    failure_code=NULL, failure_fingerprint=NULL
                WHERE request_id=? AND state='running' AND attempt_count=?
                  AND lease_expires_at>?
                """,
                (
                    receipt.cycle_id,
                    receipt.cycle_content_sha256,
                    receipt.source_set_sha256,
                    current,
                    request_id,
                    attempt_count,
                    current,
                ),
            )
            if updated.rowcount != 1:
                raise SourceError("Armsoft online application queue staging lease expired before commit")
            staged = self._verified_row(
                connection.execute(
                    "SELECT * FROM online_application_requests WHERE request_id=?",
                    (request_id,),
                ).fetchone()
            )
            self._audit(
                connection,
                occurred_at=current,
                request=staged,
                action="stage",
                outcome=receipt.state,
                result_sha256=receipt.cycle_content_sha256,
            )
            return staged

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
        _safe_code(failure_code, field="failure code")
        current = _now_text(now)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM online_application_requests WHERE request_id=? AND profile_id=?",
                (request_id, profile_id),
            ).fetchone()
            if (
                row is None
                or row["state"] != "running"
                or int(row["attempt_count"]) != attempt_count
                or row["lease_expires_at"] <= current
            ):
                raise SourceError("Armsoft online application queue failure lease is no longer active")
            request = self._verified_row(row)
            fingerprint = digest(
                {
                    "failure_code": failure_code,
                    "profile_sha256": row["profile_sha256"],
                    "request_sha256": row["request_sha256"],
                }
            )
            will_retry = retryable and int(row["attempt_count"]) < int(row["max_attempts"])
            next_state = "queued" if will_retry else "failed"
            connection.execute(
                """
                UPDATE online_application_requests
                SET state=?, not_before=?, lease_expires_at=NULL,
                    finished_at=?, failure_code=?, failure_fingerprint=?
                WHERE request_id=? AND state='running' AND attempt_count=?
                """,
                (
                    next_state,
                    _plus_seconds(current, min(300, 2 ** int(row["attempt_count"]))),
                    None if will_retry else current,
                    failure_code,
                    fingerprint,
                    request_id,
                    attempt_count,
                ),
            )
            self._audit(
                connection,
                occurred_at=current,
                request=request,
                action="attempt",
                outcome="retry_queued" if will_retry else "failed",
                reason_code=failure_code,
                failure_fingerprint=fingerprint,
            )
            failed = connection.execute(
                "SELECT * FROM online_application_requests WHERE request_id=?",
                (request_id,),
            ).fetchone()
            return self._verified_row(failed)

    def request(self, request_id: str, *, profile_id: str) -> dict[str, Any] | None:
        _safe_id(request_id, field="request identity")
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM online_application_requests WHERE request_id=? AND profile_id=?",
                (request_id, profile_id),
            ).fetchone()
        return None if row is None else self._verified_row(row)

    def status(self, *, profile_id: str) -> Mapping[str, Any]:
        with self._lock, self._connect() as connection:
            counts = connection.execute(
                """
                SELECT state, COUNT(*) AS count FROM online_application_requests
                WHERE profile_id=? GROUP BY state
                """,
                (profile_id,),
            ).fetchall()
            latest = connection.execute(
                """
                SELECT * FROM online_application_requests WHERE profile_id=?
                ORDER BY requested_at DESC, request_id DESC LIMIT 1
                """,
                (profile_id,),
            ).fetchone()
        latest_value = None if latest is None else self._verified_row(latest)
        if latest_value is not None:
            latest_value.pop("acquisition_request_ids_json", None)
        return MappingProxyType(
            {
                "latest_request": latest_value,
                "production_cursor_present": False,
                "profile_id": profile_id,
                "publication_eligible": False,
                "request_counts": {str(row["state"]): int(row["count"]) for row in counts},
            }
        )


class _ApplicationLeaseHeartbeat:
    def __init__(
        self,
        repository: OnlineApplicationQueueRepository,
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
        self._failed = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="armsoft-online-application-lease", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=max(1.0, self.heartbeat_seconds + 1.0))

    def raise_if_failed(self) -> None:
        if self._failed.is_set():
            raise SourceError("Armsoft online application queue lease heartbeat failed")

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
            except Exception:
                renewed = False
            if not renewed:
                self._failed.set()
                return


class OnlineApplicationPipelineRunner:
    """Stage one complete signed acquisition cycle without network or publication."""

    def __init__(
        self,
        *,
        queue: OnlineApplicationQueueRepository,
        acquisition: OnlineSyncStateRepository,
        application: OnlineApplicationRepository,
        inbox: ImmutableApiInbox,
        stager: VerifiedApiInboxStager,
        public_key_path: Path,
        profile: AccountantApiProfile,
        lease_seconds: int = 300,
        heartbeat_seconds: float = 60.0,
        wait_seconds: int = 60,
        clock: Callable[[], dt.datetime] | None = None,
    ) -> None:
        if (
            isinstance(lease_seconds, bool)
            or not isinstance(lease_seconds, int)
            or not 30 <= lease_seconds <= 3600
            or isinstance(heartbeat_seconds, bool)
            or not isinstance(heartbeat_seconds, (int, float))
            or not 0 < heartbeat_seconds <= lease_seconds / 3
            or isinstance(wait_seconds, bool)
            or not isinstance(wait_seconds, int)
            or not 1 <= wait_seconds <= 3600
        ):
            raise ContractError("Armsoft online application runner timing contract is invalid")
        profile.validate(stager.online_contract)
        self.queue = queue
        self.acquisition = acquisition
        self.application = application
        self.inbox = inbox
        self.stager = stager
        self.public_key_path = public_key_path
        self.profile = profile
        self.lease_seconds = lease_seconds
        self.heartbeat_seconds = float(heartbeat_seconds)
        self.wait_seconds = wait_seconds
        self.clock = clock or (lambda: dt.datetime.now(dt.timezone.utc))

    @staticmethod
    def _failure(exc: BaseException) -> tuple[str, bool]:
        if isinstance(exc, ContractError):
            return "APPLICATION_CONTRACT_REJECTED", False
        if isinstance(exc, SourceError):
            return "APPLICATION_EVIDENCE_REJECTED", False
        if isinstance(exc, (OSError, sqlite3.OperationalError)):
            return "APPLICATION_RUNTIME_TEMPORARY", True
        return "APPLICATION_INTERNAL_FAILURE", False

    def run_once(self) -> Mapping[str, Any] | None:
        candidate = self.queue.next_candidate(profile=self.profile, now=self.clock())
        if candidate is None:
            return None
        request_id = str(candidate["request_id"])
        try:
            evidence = self.acquisition.application_evidence_set(
                profile=self.profile,
                through_date=str(candidate["through_date"]),
                request_ids=candidate["acquisition_request_ids"],
            )
        except Exception as exc:
            failure_code, retryable = self._failure(exc)
            rejected = (
                self.queue.retry_unclaimed(
                    request_id,
                    profile_id=self.profile.profile_id,
                    failure_code=failure_code,
                    now=self.clock(),
                )
                if retryable
                else self.queue.reject_unclaimed(
                    request_id,
                    profile_id=self.profile.profile_id,
                    failure_code=failure_code,
                    now=self.clock(),
                )
            )
            return MappingProxyType(
                {
                    "failure_code": rejected["failure_code"],
                    "production_cursor_advanced": False,
                    "publication_eligible": False,
                    "request_id": request_id,
                    "state": rejected["state"],
                }
            )
        if evidence["state"] == "waiting":
            self.queue.defer_waiting(
                request_id,
                profile_id=self.profile.profile_id,
                evidence_sha256=str(evidence["evidence_sha256"]),
                delay_seconds=self.wait_seconds,
                now=self.clock(),
            )
            return MappingProxyType(
                {
                    "evidence_sha256": evidence["evidence_sha256"],
                    "production_cursor_advanced": False,
                    "publication_eligible": False,
                    "request_id": request_id,
                    "state": "waiting",
                    "waiting_datasets": evidence["waiting_datasets"],
                }
            )
        if evidence["state"] == "source_failed":
            failed = self.queue.reject_unclaimed(
                request_id,
                profile_id=self.profile.profile_id,
                failure_code="APPLICATION_SOURCE_ACQUISITION_FAILED",
                evidence_sha256=str(evidence["evidence_sha256"]),
                now=self.clock(),
            )
            return MappingProxyType(
                {
                    "failed_datasets": evidence["failed_datasets"],
                    "failure_code": failed["failure_code"],
                    "production_cursor_advanced": False,
                    "publication_eligible": False,
                    "request_id": request_id,
                    "state": "failed",
                }
            )

        try:
            claimed = self.queue.claim(
                request_id,
                profile=self.profile,
                evidence_sha256=str(evidence["evidence_sha256"]),
                lease_seconds=self.lease_seconds,
                now=self.clock(),
            )
        except SourceError:
            return MappingProxyType(
                {
                    "failure_code": "APPLICATION_CLAIM_CONTENDED",
                    "production_cursor_advanced": False,
                    "publication_eligible": False,
                    "request_id": request_id,
                    "state": "contended",
                }
            )
        attempt_count = int(claimed["attempt_count"])
        heartbeat = _ApplicationLeaseHeartbeat(
            self.queue,
            request_id=request_id,
            profile_id=self.profile.profile_id,
            attempt_count=attempt_count,
            lease_seconds=self.lease_seconds,
            heartbeat_seconds=self.heartbeat_seconds,
            clock=self.clock,
        )
        heartbeat_started = False
        try:
            heartbeat.start()
            heartbeat_started = True
            confirmed = self.acquisition.application_evidence_set(
                profile=self.profile,
                through_date=str(claimed["through_date"]),
                request_ids=claimed["acquisition_request_ids"],
            )
            if confirmed["state"] != "ready" or confirmed["evidence_sha256"] != evidence["evidence_sha256"]:
                raise ContractError("Armsoft online application source evidence changed after claim")
            receipt = self.application.stage_inbox_cycle(
                stager=self.stager,
                inbox=self.inbox,
                bundle_ids=confirmed["bundle_ids"],
                public_key_path=self.public_key_path,
                profile=self.profile,
                through_date=str(claimed["through_date"]),
                actor="online-application-pipeline",
                created_at=self.clock(),
            )
            heartbeat.raise_if_failed()
            heartbeat.stop()
            heartbeat_started = False
            staged = self.queue.finish_staged(
                request_id,
                profile=self.profile,
                attempt_count=attempt_count,
                evidence_sha256=str(evidence["evidence_sha256"]),
                receipt=receipt,
                now=self.clock(),
            )
            return MappingProxyType(
                {
                    "attempt_count": attempt_count,
                    "cycle_content_sha256": staged["cycle_content_sha256"],
                    "cycle_id": staged["cycle_id"],
                    "cycle_state": receipt.state,
                    "production_cursor_advanced": False,
                    "publication_eligible": False,
                    "request_id": request_id,
                    "state": "staged",
                }
            )
        except Exception as exc:
            if heartbeat_started:
                with contextlib.suppress(Exception):
                    heartbeat.stop()
            failure_code, retryable = self._failure(exc)
            try:
                failed = self.queue.finish_failure(
                    request_id,
                    profile_id=self.profile.profile_id,
                    attempt_count=attempt_count,
                    failure_code=failure_code,
                    retryable=retryable,
                    now=self.clock(),
                )
            except SourceError:
                return MappingProxyType(
                    {
                        "attempt_count": attempt_count,
                        "failure_code": "APPLICATION_LEASE_LOST",
                        "production_cursor_advanced": False,
                        "publication_eligible": False,
                        "request_id": request_id,
                        "state": "lease_lost",
                    }
                )
            return MappingProxyType(
                {
                    "attempt_count": attempt_count,
                    "failure_code": failed["failure_code"],
                    "production_cursor_advanced": False,
                    "publication_eligible": False,
                    "request_id": request_id,
                    "state": failed["state"],
                }
            )


def _stager() -> VerifiedApiInboxStager:
    online = AccountantApiContract.load()
    mirror = MirrorContract.load()
    mapping = OnlineMirrorMappingContract.load(online_contract=online, mirror_contract=mirror)
    return VerifiedApiInboxStager(
        online_contract=online,
        mirror_contract=mirror,
        mapping_contract=mapping,
    )


def enqueue_daily_online_pipeline_from_env(
    environment: Mapping[str, str] | None = None,
    *,
    now: dt.datetime | None = None,
) -> Mapping[str, Any]:
    source = os.environ if environment is None else environment
    acquisition = enqueue_daily_online_from_env(source, now=now)
    context = schedule_context_from_env(source)
    queue = OnlineApplicationQueueRepository(_required_path(source, ENV_APPLICATION_QUEUE))
    request_ids = {item["dataset"]: item["request_id"] for item in acquisition["requests"]}
    request_id, created = queue.enqueue(
        profile=context.profile,
        stager=_stager(),
        through_date=str(acquisition["through_date"]),
        acquisition_request_ids=request_ids,
        actor=f"schedule:{context.schedule.schedule_id}",
        max_attempts=context.schedule.max_attempts,
        now=now,
    )
    return MappingProxyType(
        {
            **dict(acquisition),
            "acquisition_only": False,
            "application_request_created": created,
            "application_request_id": request_id,
            "application_staging_queued": True,
            "production_cursor_advanced": False,
            "publication_eligible": False,
        }
    )


def application_pipeline_runner_from_env(
    environment: Mapping[str, str] | None = None,
    *,
    clock: Callable[[], dt.datetime] | None = None,
) -> OnlineApplicationPipelineRunner:
    source = os.environ if environment is None else environment
    context = schedule_context_from_env(source)
    inbox_root = _owner_directory(_required_path(source, ENV_INBOX), label="Armsoft online inbox")
    public_key = _required_path(source, ENV_INBOX_PUBLIC_KEY)
    _owner_file(public_key, label="Armsoft online inbox public key", maximum=64 * 1024)
    return OnlineApplicationPipelineRunner(
        queue=OnlineApplicationQueueRepository(_required_path(source, ENV_APPLICATION_QUEUE)),
        acquisition=context.repository,
        application=OnlineApplicationRepository(_required_path(source, ENV_APPLICATION_DB)),
        inbox=ImmutableApiInbox(inbox_root),
        stager=_stager(),
        public_key_path=public_key,
        profile=context.profile,
        clock=clock,
    )


def run_online_application_worker_once_from_env(
    environment: Mapping[str, str] | None = None,
    **kwargs: Any,
) -> Mapping[str, Any]:
    result = application_pipeline_runner_from_env(environment, **kwargs).run_once()
    if result is None:
        return MappingProxyType(
            {
                "production_cursor_advanced": False,
                "publication_eligible": False,
                "state": "idle",
            }
        )
    return result


__all__ = [
    "OnlineApplicationPipelineRunner",
    "OnlineApplicationQueueRepository",
    "application_pipeline_runner_from_env",
    "enqueue_daily_online_pipeline_from_env",
    "run_online_application_worker_once_from_env",
]
