"""Fail-closed scheduled runtime for Armsoft online acquisition only."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import stat
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any
from zoneinfo import ZoneInfo

from .canonical import date_text, digest
from .errors import ContractError
from .online_api import (
    AccountantApiClient,
    AccountantApiContract,
    AccountantApiProfile,
    ApiKeySecret,
    HttpTransport,
    UrllibHttpsTransport,
)
from .online_inbox import ImmutableApiInbox
from .online_sync import OnlineSyncRunner, OnlineSyncStateRepository
from .source_modes import HYBRID, ONLINE_API, ResolvedSourceSelection, load_source_selection

SCHEDULE_SCHEMA_VERSION = 1
SCHEDULE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,31}\Z")
MAX_SCHEDULE_BYTES = 64 * 1024
ONLINE_TIMEZONE = "Asia/Yerevan"
ENV_PROFILE = "A1_ARMSOFT_ONLINE_PROFILE"
ENV_SELECTION = "A1_ARMSOFT_SOURCE_SELECTION_FILE"
ENV_SCHEDULE = "A1_ARMSOFT_ONLINE_SCHEDULE"
ENV_STATE = "A1_ARMSOFT_ONLINE_STATE_DB"
ENV_INBOX = "A1_ARMSOFT_ONLINE_INBOX"
ENV_SECRET = "A1_ARMSOFT_API_KEY_SECRET"
ENV_SIGNING_KEY = "A1_ARMSOFT_ONLINE_SIGNING_KEY"


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Armsoft online schedule contains a duplicate key")
        result[key] = value
    return result


def _required_path(environment: Mapping[str, str], name: str) -> Path:
    value = environment.get(name, "").strip()
    if not value:
        raise ContractError(f"Armsoft online runtime requires {name}")
    path = Path(value).expanduser()
    if not path.is_absolute() or path.is_symlink() or path.parent.is_symlink():
        raise ContractError(f"Armsoft online runtime path is unsafe: {name}")
    return Path(os.path.abspath(str(path)))


def _owner_file(path: Path, *, label: str, maximum: int = MAX_SCHEDULE_BYTES) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ContractError(f"{label} cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or stat.S_IMODE(before.st_mode) != 0o600
            or not 0 < before.st_size <= maximum
        ):
            raise ContractError(f"{label} must be an owner-only mode 0600 regular file")
        chunks: list[bytes] = []
        remaining = maximum + 1
        while remaining:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        if len(payload) > maximum or (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
        ) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise ContractError(f"{label} changed while it was read")
        return payload
    finally:
        os.close(descriptor)


def _owner_directory(path: Path, *, label: str) -> Path:
    if not path.exists():
        try:
            parent = os.lstat(path.parent)
        except OSError as exc:
            raise ContractError(f"{label} parent cannot be inspected") from exc
        if (
            not stat.S_ISDIR(parent.st_mode)
            or stat.S_ISLNK(parent.st_mode)
            or parent.st_uid != os.getuid()
            or stat.S_IMODE(parent.st_mode) & 0o077
        ):
            raise ContractError(f"{label} parent must be owner-only")
        path.mkdir(mode=0o700)
        path.chmod(0o700)
    metadata = os.lstat(path)
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or stat.S_ISLNK(metadata.st_mode)
        or metadata.st_uid != os.getuid()
        or stat.S_IMODE(metadata.st_mode) & 0o077
    ):
        raise ContractError(f"{label} must be an owner-only directory")
    return path


@dataclass(frozen=True)
class OnlineAcquisitionSchedule:
    schedule_id: str
    profile_id: str
    profile_generation: int
    profile_sha256: str
    source_selection_sha256: str
    datasets: tuple[str, ...]
    timezone: str
    through_lag_days: int
    initial_start_date: str
    max_attempts: int
    customer_online_acquisition_approved: bool
    enabled: bool
    publication_enabled: bool

    @property
    def digest(self) -> str:
        return digest(
            {
                "customer_online_acquisition_approved": self.customer_online_acquisition_approved,
                "datasets": list(self.datasets),
                "enabled": self.enabled,
                "initial_start_date": self.initial_start_date,
                "max_attempts": self.max_attempts,
                "profile_generation": self.profile_generation,
                "profile_id": self.profile_id,
                "profile_sha256": self.profile_sha256,
                "publication_enabled": self.publication_enabled,
                "schedule_id": self.schedule_id,
                "source_selection_sha256": self.source_selection_sha256,
                "through_lag_days": self.through_lag_days,
                "timezone": self.timezone,
            }
        )

    @classmethod
    def load(
        cls,
        path: Path,
        *,
        profile: AccountantApiProfile,
        selection: ResolvedSourceSelection,
        selection_sha256: str,
    ) -> OnlineAcquisitionSchedule:
        try:
            payload = json.loads(_owner_file(path, label="Armsoft online schedule").decode(), object_pairs_hook=_strict_object)
        except ContractError:
            raise
        except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
            raise ContractError("Armsoft online schedule cannot be loaded") from exc
        expected = {
            "customer_online_acquisition_approved",
            "datasets",
            "enabled",
            "initial_start_date",
            "max_attempts",
            "profile_generation",
            "profile_id",
            "profile_sha256",
            "publication_enabled",
            "schedule_id",
            "schema_version",
            "source_selection_sha256",
            "through_lag_days",
            "timezone",
        }
        if (
            not isinstance(payload, dict)
            or set(payload) != expected
            or payload.get("schema_version") != SCHEDULE_SCHEMA_VERSION
        ):
            raise ContractError("Armsoft online schedule shape is invalid")
        datasets = payload.get("datasets")
        if not isinstance(datasets, list) or any(not isinstance(item, str) for item in datasets):
            raise ContractError("Armsoft online schedule datasets are invalid")
        start = date_text(payload.get("initial_start_date"), field="initial_start_date") or ""
        if (
            not isinstance(payload.get("schedule_id"), str)
            or not SCHEDULE_ID_RE.fullmatch(payload["schedule_id"])
            or payload.get("profile_id") != profile.profile_id
            or payload.get("profile_generation") != profile.profile_generation
            or payload.get("profile_sha256") != profile.digest
            or payload.get("source_selection_sha256") != selection_sha256
            or selection.profile_id != profile.profile_id
            or selection.profile_generation != profile.profile_generation
            or selection.mode not in {ONLINE_API, HYBRID}
            or tuple(datasets) != profile.enabled_datasets
            or payload.get("timezone") != ONLINE_TIMEZONE
            or isinstance(payload.get("through_lag_days"), bool)
            or not isinstance(payload.get("through_lag_days"), int)
            or not 0 <= payload["through_lag_days"] <= 7
            or isinstance(payload.get("max_attempts"), bool)
            or not isinstance(payload.get("max_attempts"), int)
            or not 1 <= payload["max_attempts"] <= 10
            or payload.get("customer_online_acquisition_approved") is not True
            or payload.get("enabled") is not True
            or payload.get("publication_enabled") is not False
        ):
            raise ContractError("Armsoft online schedule identity or safety controls are invalid")
        return cls(
            schedule_id=payload["schedule_id"],
            profile_id=profile.profile_id,
            profile_generation=profile.profile_generation,
            profile_sha256=profile.digest,
            source_selection_sha256=selection_sha256,
            datasets=tuple(datasets),
            timezone=ONLINE_TIMEZONE,
            through_lag_days=payload["through_lag_days"],
            initial_start_date=start,
            max_attempts=payload["max_attempts"],
            customer_online_acquisition_approved=True,
            enabled=True,
            publication_enabled=False,
        )


@dataclass(frozen=True)
class OnlineScheduleContext:
    contract: AccountantApiContract
    profile: AccountantApiProfile
    selection: ResolvedSourceSelection
    schedule: OnlineAcquisitionSchedule
    repository: OnlineSyncStateRepository


def schedule_context_from_env(environment: Mapping[str, str] | None = None) -> OnlineScheduleContext:
    source = os.environ if environment is None else environment
    contract = AccountantApiContract.load()
    profile_path = _required_path(source, ENV_PROFILE)
    selection_path = _required_path(source, ENV_SELECTION)
    schedule_path = _required_path(source, ENV_SCHEDULE)
    state_path = _required_path(source, ENV_STATE)
    profile = AccountantApiProfile.load(profile_path, contract=contract)
    selection_bytes = _owner_file(selection_path, label="Armsoft source selection")
    selection = load_source_selection(selection_path, adapter_profile_path=profile_path)
    schedule = OnlineAcquisitionSchedule.load(
        schedule_path,
        profile=profile,
        selection=selection,
        selection_sha256=hashlib.sha256(selection_bytes).hexdigest(),
    )
    return OnlineScheduleContext(
        contract=contract,
        profile=profile,
        selection=selection,
        schedule=schedule,
        repository=OnlineSyncStateRepository(state_path),
    )


def enqueue_daily_online_from_env(
    environment: Mapping[str, str] | None = None,
    *,
    now: dt.datetime | None = None,
) -> Mapping[str, Any]:
    context = schedule_context_from_env(environment)
    current = now or dt.datetime.now(dt.timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ContractError("Armsoft online scheduler time must be timezone-aware")
    local_date = current.astimezone(ZoneInfo(context.schedule.timezone)).date()
    through = local_date - dt.timedelta(days=context.schedule.through_lag_days)
    start = dt.date.fromisoformat(context.schedule.initial_start_date)
    if start > through:
        raise ContractError("Armsoft online schedule requires a bounded initial acquisition window")
    for dataset in context.schedule.datasets:
        cursor = context.repository.acquisition_cursor(profile_id=context.profile.profile_id, dataset=dataset)
        if (
            context.contract.operations[dataset].window_mode == "date_range"
            and cursor is None
            and (through - start).days > context.profile.maximum_window_days
        ):
            raise ContractError("Armsoft online schedule requires a bounded initial acquisition window")
    requests: list[dict[str, Any]] = []
    for dataset in context.schedule.datasets:
        idempotency_key = (
            f"{context.schedule.schedule_id}:{through.isoformat()}:{dataset}:g{context.profile.profile_generation}"
        )
        request_id, created = context.repository.enqueue(
            profile=context.profile,
            contract=context.contract,
            dataset=dataset,
            through_date=through.isoformat(),
            initial_start_date=context.schedule.initial_start_date,
            actor=f"schedule:{context.schedule.schedule_id}",
            idempotency_key=idempotency_key,
            max_attempts=context.schedule.max_attempts,
            force_full=False,
            now=current,
        )
        requests.append({"created": created, "dataset": dataset, "request_id": request_id})
    return MappingProxyType(
        {
            "acquisition_only": True,
            "created": sum(1 for item in requests if item["created"]),
            "profile_id": context.profile.profile_id,
            "production_cursor_advanced": False,
            "publication_eligible": False,
            "requests": requests,
            "schedule_sha256": context.schedule.digest,
            "through_date": through.isoformat(),
        }
    )


def online_runner_from_env(
    environment: Mapping[str, str] | None = None,
    *,
    transport: HttpTransport | None = None,
    sleep: Callable[[float], None] | None = None,
    monotonic: Callable[[], float] | None = None,
    clock: Callable[[], dt.datetime] | None = None,
) -> OnlineSyncRunner:
    source = os.environ if environment is None else environment
    context = schedule_context_from_env(source)
    secret = ApiKeySecret.load(_required_path(source, ENV_SECRET))
    signing_key = _required_path(source, ENV_SIGNING_KEY)
    _owner_file(signing_key, label="Armsoft online inbox signing key", maximum=64 * 1024)
    inbox_root = _owner_directory(_required_path(source, ENV_INBOX), label="Armsoft online inbox")
    client = AccountantApiClient(
        contract=context.contract,
        profile=context.profile,
        secret=secret,
        transport=transport or UrllibHttpsTransport(),
        sleep=sleep,
        monotonic=monotonic,
    )
    return OnlineSyncRunner(
        repository=context.repository,
        inbox=ImmutableApiInbox(inbox_root),
        client=client,
        private_key_path=signing_key,
        clock=clock,
    )


def run_online_worker_once_from_env(
    environment: Mapping[str, str] | None = None,
    **kwargs: Any,
) -> Mapping[str, Any]:
    result = online_runner_from_env(environment, **kwargs).run_once()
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
    "OnlineAcquisitionSchedule",
    "OnlineScheduleContext",
    "enqueue_daily_online_from_env",
    "online_runner_from_env",
    "run_online_worker_once_from_env",
    "schedule_context_from_env",
]
