"""One-request Armsoft SQL worker with durable leases and bounded retries."""

from __future__ import annotations

import datetime as dt
import importlib
import ipaddress
import json
import os
import re
import socket
import stat
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .activation import (
    ActivationEvidencePaths,
    activation_receipt_sha256,
    load_activation_receipt,
    validate_activation_evidence,
)
from .canonical import digest
from .contract import MirrorContract
from .engine import SyncEngine
from .errors import ContractError, SourceError
from .models import ExtractionBundle
from .repository import MirrorRepository
from .source import ConnectionProtocol, ReadOnlySqlExtractor, SqlSourceProfile
from .source_modes import (
    ResolvedSourceSelection,
    require_mirror_worker_selection,
    resolve_source_selection,
)

SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
SAFE_DRIVER = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()+/-]{1,127}\Z")
SAFE_SERVER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,252}(?:,[1-9][0-9]{0,4})?\Z")
SAFE_DATABASE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_$#@.-]{0,127}\Z")
SAFE_USERNAME = re.compile(r"[^;{}\x00-\x1f\x7f]{1,128}\Z")
WORKER_LEASE_SECONDS = 1800
WORKER_HEARTBEAT_SECONDS = 300.0
SOURCE_FAILURE_CODES = (
    ("source schema differs", "SOURCE_SCHEMA_DRIFT"),
    ("projection drifted", "SOURCE_SCHEMA_DRIFT"),
    ("row width differs", "SOURCE_SCHEMA_DRIFT"),
    ("lacks required imported tables", "SOURCE_REQUIRED_TABLE_MISSING"),
    ("over-privileged", "SOURCE_PRINCIPAL_POLICY_FAILED"),
    ("write capability", "SOURCE_PRINCIPAL_POLICY_FAILED"),
    ("database-wide row access", "SOURCE_PRINCIPAL_POLICY_FAILED"),
    ("database role membership", "SOURCE_PRINCIPAL_POLICY_FAILED"),
    ("non-imported source table", "SOURCE_PRINCIPAL_POLICY_FAILED"),
    ("cursor regressed", "SOURCE_CURSOR_REGRESSION"),
    ("connection failed", "SOURCE_CONNECTION_FAILED"),
    ("interruption", "SOURCE_EXTRACTION_INTERRUPTED"),
)


class RuntimeSourceProfile(Protocol):
    profile_id: str


class SourceExtractor(Protocol):
    def extract(
        self,
        *,
        repository: MirrorRepository,
        profile: RuntimeSourceProfile,
        extraction_id: str,
        retry_of: str | None,
    ) -> ExtractionBundle: ...


class _SyncLeaseHeartbeat:
    """Keep one worker attempt fenced while extraction and reconciliation run."""

    def __init__(
        self,
        *,
        repository: MirrorRepository,
        profile_id: str,
        request_id: str,
        request_attempt: int,
        lease_seconds: int,
        heartbeat_seconds: float,
    ) -> None:
        self.repository = repository
        self.profile_id = profile_id
        self.request_id = request_id
        self.request_attempt = request_attempt
        self.lease_seconds = lease_seconds
        self.heartbeat_seconds = heartbeat_seconds
        self._stop = threading.Event()
        self._failure: Exception | None = None
        self._thread = threading.Thread(
            target=self._run,
            name=f"a1-armsoft-lease-{request_id}",
            daemon=True,
        )

    def __enter__(self) -> _SyncLeaseHeartbeat:
        self._thread.start()
        return self

    def __exit__(self, exc_type, _exc, _traceback) -> None:
        self._stop.set()
        self._thread.join(timeout=5.0)
        if self._thread.is_alive() and exc_type is None:
            raise SourceError("Armsoft sync request lease heartbeat did not stop")
        if self._failure is None or exc_type is not None:
            return
        request = self.repository.sync_request(
            self.request_id,
            profile_id=self.profile_id,
        )
        if (
            request is not None
            and request["state"] == "published"
            and int(request["attempt_count"]) == self.request_attempt
        ):
            return
        try:
            self.repository.renew_sync_request_lease(
                self.request_id,
                profile_id=self.profile_id,
                request_attempt=self.request_attempt,
                lease_seconds=self.lease_seconds,
            )
        except Exception as exc:
            raise SourceError("Armsoft sync request lease heartbeat failed") from exc

    def _run(self) -> None:
        delay = self.heartbeat_seconds
        while not self._stop.wait(delay):
            try:
                self.repository.renew_sync_request_lease(
                    self.request_id,
                    profile_id=self.profile_id,
                    request_attempt=self.request_attempt,
                    lease_seconds=self.lease_seconds,
                )
            except SourceError as exc:
                self._failure = exc
                return
            except Exception as exc:
                self._failure = exc
                delay = min(5.0, self.heartbeat_seconds)
            else:
                self._failure = None
                delay = self.heartbeat_seconds


def _failure_code(exc: Exception) -> str:
    message = str(exc).casefold()
    for fragment, code in SOURCE_FAILURE_CODES:
        if fragment in message:
            return code
    if isinstance(exc, SourceError):
        return "SOURCE_EXTRACTION_FAILED"
    return type(exc).__name__.upper()


def _private_file(path: Path, *, label: str) -> Path:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute() or candidate.is_symlink():
        raise ContractError(f"{label} must be an absolute non-symlink path")
    try:
        info = os.lstat(candidate)
    except OSError as exc:
        raise ContractError(f"{label} is unavailable") from exc
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) not in {0o400, 0o600}
    ):
        raise ContractError(f"{label} must be owner-only mode 0400 or 0600")
    return candidate


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _odbc_value(value: str) -> str:
    return "{" + value.replace("}", "}}") + "}"


@dataclass(frozen=True)
class OdbcSecret:
    driver: str
    server: str
    database: str
    username: str
    password: str
    encrypt: bool
    trust_server_certificate: bool

    @classmethod
    def load(cls, path: Path, *, restore_lab: bool) -> OdbcSecret:
        candidate = _private_file(path, label="Armsoft ODBC secret")
        try:
            payload = json.loads(
                candidate.read_text(encoding="utf-8"),
                object_pairs_hook=_strict_object,
            )
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            raise ContractError("Armsoft ODBC secret cannot be loaded") from exc
        expected = {
            "driver",
            "server",
            "database",
            "username",
            "password",
            "encrypt",
            "trust_server_certificate",
        }
        if not isinstance(payload, dict) or set(payload) != expected:
            raise ContractError("Armsoft ODBC secret shape is invalid")
        secret = cls(**payload)
        secret.validate(restore_lab=restore_lab)
        return secret

    def validate(self, *, restore_lab: bool) -> None:
        if not SAFE_DRIVER.fullmatch(self.driver) or not SAFE_SERVER.fullmatch(self.server):
            raise ContractError("Armsoft ODBC driver or server identity is invalid")
        if not SAFE_DATABASE.fullmatch(self.database) or not SAFE_USERNAME.fullmatch(self.username):
            raise ContractError("Armsoft ODBC database or principal identity is invalid")
        if (
            not isinstance(self.password, str)
            or not 1 <= len(self.password) <= 1024
            or any(ord(character) < 32 or ord(character) == 127 for character in self.password)
        ):
            raise ContractError("Armsoft ODBC password secret is invalid")
        if "," in self.server:
            port = int(self.server.rsplit(",", 1)[1])
            if port > 65535:
                raise ContractError("Armsoft ODBC source port is invalid")
        if not isinstance(self.encrypt, bool) or not isinstance(self.trust_server_certificate, bool):
            raise ContractError("Armsoft ODBC TLS controls are invalid")
        host = self.server.rsplit(",", 1)[0]
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None and not (address.is_private or address.is_loopback):
            raise ContractError("Armsoft ODBC source may not use a public IP address")
        if not restore_lab and (not self.encrypt or self.trust_server_certificate):
            raise ContractError("Armsoft production ODBC requires verified TLS")

    def connection_factory(self) -> Callable[[], ConnectionProtocol]:
        connection_string = ";".join(
            (
                f"DRIVER={_odbc_value(self.driver)}",
                f"SERVER={_odbc_value(self.server)}",
                f"DATABASE={_odbc_value(self.database)}",
                f"UID={_odbc_value(self.username)}",
                f"PWD={_odbc_value(self.password)}",
                "ApplicationIntent=ReadOnly",
                f"Encrypt={'yes' if self.encrypt else 'no'}",
                f"TrustServerCertificate={'yes' if self.trust_server_certificate else 'no'}",
            )
        )

        def connect() -> ConnectionProtocol:
            host = self.server.rsplit(",", 1)[0]
            try:
                resolved = {
                    ipaddress.ip_address(item[4][0])
                    for item in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
                }
            except (OSError, ValueError) as exc:
                raise SourceError("Armsoft ODBC private source address cannot be resolved") from exc
            if not resolved or any(not (address.is_private or address.is_loopback) for address in resolved):
                raise SourceError("Armsoft ODBC source resolved outside the private network boundary")
            try:
                pyodbc = importlib.import_module("pyodbc")
            except ImportError as exc:
                raise SourceError("The pinned Armsoft ODBC runtime is not installed") from exc
            try:
                return pyodbc.connect(connection_string, timeout=15, autocommit=False)
            except Exception as exc:
                raise SourceError("Armsoft ODBC connection failed") from exc

        return connect


class SyncWorker:
    """Claim exactly one queued request and publish only a reconciled snapshot."""

    def __init__(
        self,
        *,
        repository: MirrorRepository,
        profile: RuntimeSourceProfile,
        actor: str,
        connection_factory: Callable[[], ConnectionProtocol] | None = None,
        extractor: SourceExtractor | None = None,
        source_selection: ResolvedSourceSelection | None = None,
        contract: MirrorContract | None = None,
        lease_seconds: int = WORKER_LEASE_SECONDS,
        heartbeat_seconds: float = WORKER_HEARTBEAT_SECONDS,
    ) -> None:
        if not isinstance(actor, str) or not SAFE_ID.fullmatch(actor):
            raise ContractError("Armsoft worker actor identity is invalid")
        if (
            isinstance(lease_seconds, bool)
            or not isinstance(lease_seconds, int)
            or not 30 <= lease_seconds <= 3600
            or isinstance(heartbeat_seconds, bool)
            or not isinstance(heartbeat_seconds, (int, float))
            or not 0 < heartbeat_seconds <= lease_seconds / 3
        ):
            raise ContractError("Armsoft worker lease heartbeat interval is invalid")
        if (connection_factory is None) == (extractor is None):
            raise ContractError("Armsoft worker requires exactly one source extractor configuration")
        if source_selection is not None:
            if source_selection.profile_id != profile.profile_id:
                raise ContractError("Armsoft worker source selection does not match its runtime profile")
            require_mirror_worker_selection(source_selection)
        self.repository = repository
        self.profile = profile
        self.source_selection = source_selection
        self.actor = actor
        self.contract = contract or MirrorContract.load()
        self.lease_seconds = lease_seconds
        self.heartbeat_seconds = float(heartbeat_seconds)
        if extractor is not None:
            self.extractor = extractor
        else:
            if not isinstance(profile, SqlSourceProfile) or connection_factory is None:
                raise ContractError("Armsoft SQL connection requires an exact SQL source profile")
            self.extractor = ReadOnlySqlExtractor(connection_factory, contract=self.contract)
        self.engine = SyncEngine(repository, self.contract)

    def run_once(self) -> dict[str, Any]:
        request = self.repository.claim_sync_request(
            self.profile.profile_id,
            lease_seconds=self.lease_seconds,
        )
        if request is None:
            return {"state": "idle", "profile_id": self.profile.profile_id}
        request_id = str(request["request_id"])
        attempt = int(request["attempt_count"])
        prior_run_id = request.get("run_id")
        retry_of = None
        if isinstance(prior_run_id, str):
            prior = self.repository.run(prior_run_id, profile_id=self.profile.profile_id)
            if prior is not None and prior["state"] in {"failed", "quarantined"}:
                retry_of = prior_run_id
        try:
            with _SyncLeaseHeartbeat(
                repository=self.repository,
                profile_id=self.profile.profile_id,
                request_id=request_id,
                request_attempt=attempt,
                lease_seconds=self.lease_seconds,
                heartbeat_seconds=self.heartbeat_seconds,
            ):
                bundle = self.extractor.extract(
                    repository=self.repository,
                    profile=self.profile,
                    extraction_id=f"{request_id}-attempt-{attempt}",
                    retry_of=retry_of,
                )
                result = self.engine.sync(
                    bundle,
                    request_id=request_id,
                    request_attempt=attempt,
                )
            terminal = "published" if result.published else result.state
            retryable = terminal == "failed"
            run = self.repository.run(result.run_id, profile_id=self.profile.profile_id)
            failure_code = None
            if not result.published:
                run_code = str(run.get("failure_code") or terminal.upper()) if run else terminal.upper()
                run_message = str(run.get("failure_message") or "") if run else ""
                failure_code = (
                    _failure_code(SourceError(run_message))
                    if run_code == "SOURCEERROR"
                    else run_code
                )
            if result.published and result.idempotent:
                request_state = self.repository.finish_sync_request(
                    request_id,
                    request_attempt=attempt,
                    run_id=result.run_id,
                    state="published",
                )
            elif result.published:
                request_state = self.repository.sync_request(
                    request_id,
                    profile_id=self.profile.profile_id,
                )
                if (
                    request_state is None
                    or request_state["state"] != "published"
                    or request_state["run_id"] != result.run_id
                    or int(request_state["attempt_count"]) != attempt
                ):
                    raise SourceError("Armsoft published request state is inconsistent")
            else:
                request_state = self.repository.finish_sync_request(
                    request_id,
                    request_attempt=attempt,
                    run_id=result.run_id,
                    state=terminal,
                    failure_code=failure_code,
                    retryable=retryable,
                )
            self._audit(
                request_id=request_id,
                outcome="allowed" if result.published else "denied",
                result_ids=(request_id, result.run_id),
                reason_code=failure_code,
            )
            return {
                "state": request_state["state"],
                "request_id": request_id,
                "run_id": result.run_id,
                "published": result.published,
                "reconciliation_passed": result.reconciliation_passed,
                "attempt_count": request_state["attempt_count"],
                "failure_code": failure_code,
            }
        except Exception as exc:
            failure_code = _failure_code(exc)
            try:
                request_state = self.repository.finish_sync_request(
                    request_id,
                    request_attempt=attempt,
                    run_id=None,
                    state="failed",
                    failure_code=failure_code,
                    retryable=True,
                )
            except SourceError:
                current = self.repository.sync_request(
                    request_id,
                    profile_id=self.profile.profile_id,
                )
                if (
                    current is not None
                    and current["state"] == "published"
                    and int(current["attempt_count"]) == attempt
                ):
                    self._audit(
                        request_id=request_id,
                        outcome="allowed",
                        result_ids=tuple(
                            value
                            for value in (request_id, current.get("run_id"))
                            if isinstance(value, str)
                        ),
                        reason_code=None,
                    )
                    return {
                        "state": "published",
                        "request_id": request_id,
                        "run_id": current.get("run_id"),
                        "published": True,
                        "reconciliation_passed": True,
                        "attempt_count": current["attempt_count"],
                        "failure_code": None,
                    }
                self._audit(
                    request_id=request_id,
                    outcome="denied",
                    result_ids=(request_id,),
                    reason_code="SYNC_LEASE_LOST",
                )
                return {
                    "state": "lease_lost",
                    "request_id": request_id,
                    "run_id": current.get("run_id") if current else None,
                    "published": False,
                    "reconciliation_passed": False,
                    "attempt_count": current.get("attempt_count", attempt) if current else attempt,
                    "failure_code": "SYNC_LEASE_LOST",
                }
            self._audit(
                request_id=request_id,
                outcome="denied",
                result_ids=(request_id,),
                reason_code=failure_code,
            )
            return {
                "state": request_state["state"],
                "request_id": request_id,
                "run_id": request_state["run_id"],
                "published": False,
                "reconciliation_passed": False,
                "attempt_count": request_state["attempt_count"],
                "failure_code": failure_code,
            }

    def _audit(
        self,
        *,
        request_id: str,
        outcome: str,
        result_ids: tuple[str, ...],
        reason_code: str | None,
    ) -> None:
        self.repository.audit(
            profile_id=self.profile.profile_id,
            actor=self.actor,
            action="a1.armsoft.worker_sync",
            outcome=outcome,
            request_sha256=digest({"request_id": request_id}),
            result_ids=result_ids,
            reason_code=reason_code,
        )


def _audit_activation_denial(
    *,
    repository: MirrorRepository,
    profile: SqlSourceProfile,
    actor: str,
    action: str,
    request_sha256: str,
    reason_code: str,
) -> None:
    repository.audit(
        profile_id=profile.profile_id,
        actor=actor,
        action=action,
        outcome="denied",
        request_sha256=request_sha256,
        reason_code=reason_code,
    )


def _require_signed_activation(
    values: Mapping[str, str],
    *,
    profile: SqlSourceProfile,
    source_selection: ResolvedSourceSelection,
    repository: MirrorRepository,
    actor: str,
    action: str,
) -> str:
    receipt_value = values.get("A1_ARMSOFT_ACTIVATION_RECEIPT", "").strip()
    public_key_value = values.get("A1_ARMSOFT_ACTIVATION_PUBLIC_KEY", "").strip()
    request_hash = digest({"action": action, "activation": "unverified"})
    if not receipt_value or not public_key_value:
        _audit_activation_denial(
            repository=repository,
            profile=profile,
            actor=actor,
            action=action,
            request_sha256=request_hash,
            reason_code="ACTIVATION_ENVIRONMENT_INCOMPLETE",
        )
        raise ContractError("Armsoft synchronization activation environment is incomplete")
    receipt_path = Path(receipt_value)
    try:
        receipt_sha256 = activation_receipt_sha256(receipt_path)
        request_hash = digest(
            {
                "action": action,
                "activation_receipt_sha256": receipt_sha256,
            }
        )
        evidence = ActivationEvidencePaths.from_env(values)
        load_activation_receipt(
            receipt_path,
            public_key_path=Path(public_key_value),
            profile=profile,
            selection=source_selection,
            repository=repository,
            evidence=evidence,
        )
        return receipt_sha256
    except ContractError as exc:
        _audit_activation_denial(
            repository=repository,
            profile=profile,
            actor=actor,
            action=action,
            request_sha256=request_hash,
            reason_code="ACTIVATION_RECEIPT_INVALID",
        )
        raise ContractError("Armsoft synchronization activation is invalid") from exc


def _authorize_initial_reconciliation(
    values: Mapping[str, str],
    *,
    profile: SqlSourceProfile,
    source_selection: ResolvedSourceSelection,
    repository: MirrorRepository,
    actor: str,
) -> None:
    request_hash = digest({"action": "initial_reconciliation", "evidence": "unverified"})
    if values.get("A1_ARMSOFT_INITIAL_RECONCILIATION_APPROVED", "").strip().casefold() != "true":
        _audit_activation_denial(
            repository=repository,
            profile=profile,
            actor=actor,
            action="a1.armsoft.initial_reconciliation",
            request_sha256=request_hash,
            reason_code="INITIAL_RECONCILIATION_NOT_APPROVED",
        )
        raise ContractError("Armsoft initial reconciliation is not owner-approved")
    if profile.allow_privileged_restore_lab or repository.status(profile.profile_id)["latest_publication"] is not None:
        _audit_activation_denial(
            repository=repository,
            profile=profile,
            actor=actor,
            action="a1.armsoft.initial_reconciliation",
            request_sha256=request_hash,
            reason_code="INITIAL_RECONCILIATION_SCOPE_INVALID",
        )
        raise ContractError("Armsoft initial reconciliation scope is invalid")
    try:
        evidence = ActivationEvidencePaths.from_env(values)
        evidence_digests, _valid_until = validate_activation_evidence(
            profile=profile,
            selection=source_selection,
            evidence=evidence,
        )
    except ContractError as exc:
        _audit_activation_denial(
            repository=repository,
            profile=profile,
            actor=actor,
            action="a1.armsoft.initial_reconciliation",
            request_sha256=request_hash,
            reason_code="INITIAL_RECONCILIATION_EVIDENCE_INVALID",
        )
        raise ContractError("Armsoft initial reconciliation evidence is invalid") from exc
    repository.audit(
        profile_id=profile.profile_id,
        actor=actor,
        action="a1.armsoft.initial_reconciliation",
        outcome="allowed",
        request_sha256=digest(evidence_digests),
        result_ids=tuple(sorted(evidence_digests.values())),
    )


def worker_from_env(environment: Mapping[str, str] | None = None) -> SyncWorker:
    values = os.environ if environment is None else environment
    profile_value = values.get("A1_ARMSOFT_PROFILE_FILE", "").strip()
    mirror_value = values.get("A1_ARMSOFT_MIRROR_DB", "").strip()
    actor = values.get("A1_ARMSOFT_WORKER_ACTOR", "").strip()
    if not all((profile_value, mirror_value, actor)) or not SAFE_ID.fullmatch(actor):
        raise ContractError("Armsoft worker environment is incomplete")
    profile_path = Path(profile_value)
    profile = SqlSourceProfile.load(profile_path)
    source_selection = resolve_source_selection(
        values,
        profile_id=profile.profile_id,
        adapter_profile_path=profile_path,
    )
    require_mirror_worker_selection(source_selection)
    secret_value = values.get("A1_ARMSOFT_ODBC_SECRET", "").strip()
    if not secret_value:
        raise ContractError("Armsoft database-mirror worker requires its ODBC secret reference")
    repository = MirrorRepository(Path(mirror_value), create=False)
    if values.get("A1_ARMSOFT_SCHEDULED_SYNC_APPROVED", "").strip().casefold() == "true":
        _require_signed_activation(
            values,
            profile=profile,
            source_selection=source_selection,
            repository=repository,
            actor=actor,
            action="a1.armsoft.worker_activation",
        )
    else:
        _authorize_initial_reconciliation(
            values,
            profile=profile,
            source_selection=source_selection,
            repository=repository,
            actor=actor,
        )
    secret = OdbcSecret.load(Path(secret_value), restore_lab=profile.allow_privileged_restore_lab)
    return SyncWorker(
        repository=repository,
        profile=profile,
        connection_factory=secret.connection_factory(),
        actor=actor,
        source_selection=source_selection,
    )


def enqueue_daily_from_env(environment: Mapping[str, str] | None = None) -> dict[str, Any]:
    values = os.environ if environment is None else environment
    if values.get("A1_ARMSOFT_SCHEDULED_SYNC_APPROVED", "").strip().casefold() != "true":
        raise ContractError("Armsoft scheduled synchronization is not owner-approved")
    profile_value = values.get("A1_ARMSOFT_PROFILE_FILE", "").strip()
    mirror_value = values.get("A1_ARMSOFT_MIRROR_DB", "").strip()
    actor = values.get("A1_ARMSOFT_WORKER_ACTOR", "").strip()
    if not all((profile_value, mirror_value, actor)) or not SAFE_ID.fullmatch(actor):
        raise ContractError("Armsoft scheduled synchronization environment is incomplete")
    profile_path = Path(profile_value)
    profile = SqlSourceProfile.load(profile_path)
    source_selection = resolve_source_selection(
        values,
        profile_id=profile.profile_id,
        adapter_profile_path=profile_path,
    )
    require_mirror_worker_selection(source_selection)
    repository = MirrorRepository(Path(mirror_value), create=False)
    receipt_sha256 = _require_signed_activation(
        values,
        profile=profile,
        source_selection=source_selection,
        repository=repository,
        actor=actor,
        action="a1.armsoft.schedule_daily",
    )
    date = dt.datetime.now(dt.timezone.utc).date().isoformat()
    request_hash = digest(
        {
            "schedule": "daily",
            "date": date,
            "activation_receipt_sha256": receipt_sha256,
        }
    )
    request_id, created = repository.enqueue_sync_audited(
        profile_id=profile.profile_id,
        actor=actor,
        idempotency_key=f"daily-{date}",
        action="a1.armsoft.schedule_daily",
        request_sha256=request_hash,
    )
    return {"request_id": request_id, "created": created, "date": date}
