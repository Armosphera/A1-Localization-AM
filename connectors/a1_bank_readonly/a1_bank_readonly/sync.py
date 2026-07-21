"""Incremental bank acquisition, evidence, reconciliation, and publication."""

from __future__ import annotations

import datetime as dt
import hashlib
import re
from dataclasses import dataclass
from typing import Any

from .client import BankApiClient
from .contract import BankApiContract
from .errors import BankSyncError
from .inbox import ImmutableBankInbox
from .onboarding import RuntimeOnboardingProfile, canonical_json
from .reconciliation import reconcile
from .repository import BankSyncRepository

SAFE_KEY_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,191}\Z")
MAX_WINDOW_DAYS = 366


def _date(value: str, *, field: str) -> dt.date:
    try:
        parsed = dt.date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise BankSyncError("sync_date_invalid", f"bank sync {field} is invalid") from exc
    if value != parsed.isoformat():
        raise BankSyncError("sync_date_invalid", f"bank sync {field} is not canonical")
    return parsed


def _timestamp(value: dt.datetime | None = None) -> str:
    current = value or dt.datetime.now(dt.timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise BankSyncError("sync_time_invalid", "bank sync time must include timezone")
    return current.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class BankSyncResult:
    run_id: str
    status: str
    from_date: str
    to_date: str
    cursor_after: str | None
    bundle_id: str | None
    reconciliation_sha256: str | None
    account_versions_inserted: int
    transaction_versions_inserted: int
    already_complete: bool = False

    def as_payload(self) -> dict[str, Any]:
        return {
            "account_versions_inserted": self.account_versions_inserted,
            "already_complete": self.already_complete,
            "bundle_id": self.bundle_id,
            "cursor_after": self.cursor_after,
            "from_date": self.from_date,
            "reconciliation_sha256": self.reconciliation_sha256,
            "run_id": self.run_id,
            "status": self.status,
            "to_date": self.to_date,
            "transaction_versions_inserted": self.transaction_versions_inserted,
        }


class BankSyncEngine:
    def __init__(
        self,
        *,
        profile: RuntimeOnboardingProfile,
        contract: BankApiContract,
        client: BankApiClient,
        inbox: ImmutableBankInbox,
        repository: BankSyncRepository,
    ) -> None:
        if (
            contract.profile_binding_sha256 != profile.profile_binding_sha256
            or client.profile.profile_binding_sha256 != profile.profile_binding_sha256
        ):
            raise BankSyncError("sync_profile_mismatch", "bank sync components use different profiles")
        self.profile = profile
        self.contract = contract
        self.client = client
        self.inbox = inbox
        self.repository = repository

    def run(
        self,
        *,
        through_date: str,
        initial_start_date: str,
        idempotency_key: str | None = None,
        maximum_attempts: int = 3,
        lease_seconds: int = 4 * 60 * 60,
        now: dt.datetime | None = None,
    ) -> BankSyncResult:
        through = _date(through_date, field="through_date")
        initial = _date(initial_start_date, field="initial_start_date")
        cursor_text = self.repository.cursor(
            profile_binding_sha256=self.profile.profile_binding_sha256
        )
        if cursor_text is None:
            start = initial
        else:
            cursor = _date(cursor_text, field="cursor")
            if through < cursor:
                raise BankSyncError("sync_cursor_regression", "bank sync through date precedes the cursor")
            start = max(initial, cursor - dt.timedelta(days=self.profile.overlap_days))
        if start > through or (through - start).days > MAX_WINDOW_DAYS:
            raise BankSyncError("sync_window_invalid", "bank sync window is invalid or exceeds one year")
        default_key = "bank:" + hashlib.sha256(
            canonical_json(
                {
                    "contract_sha256": self.contract.digest,
                    "profile_binding_sha256": self.profile.profile_binding_sha256,
                    "to_date": through.isoformat(),
                }
            ).encode("utf-8")
        ).hexdigest()
        key = idempotency_key or default_key
        if not isinstance(key, str) or not SAFE_KEY_RE.fullmatch(key):
            raise BankSyncError("idempotency_key_invalid", "bank sync idempotency key is invalid")
        started_at = _timestamp(now)
        lease = self.repository.begin_run(
            profile_binding_sha256=self.profile.profile_binding_sha256,
            contract_sha256=self.contract.digest,
            idempotency_key=key,
            from_date=start.isoformat(),
            to_date=through.isoformat(),
            started_at=started_at,
            maximum_attempts=maximum_attempts,
            lease_seconds=lease_seconds,
        )
        if lease.already_complete:
            status = self.repository.run_status(lease.run_id) or {}
            return BankSyncResult(
                run_id=lease.run_id,
                status="PASS_BANK_SYNC_ALREADY_COMPLETE",
                from_date=lease.from_date,
                to_date=lease.to_date,
                cursor_after=status.get("cursor_after"),
                bundle_id=status.get("bundle_id"),
                reconciliation_sha256=status.get("reconciliation_sha256"),
                account_versions_inserted=0,
                transaction_versions_inserted=0,
                already_complete=True,
            )
        bundle_id = f"{lease.run_id}-a{lease.attempt_count}"
        try:
            fetched = self.client.fetch(from_date=lease.from_date, to_date=lease.to_date)
            receipt = self.inbox.publish(
                bundle_id=bundle_id,
                result=fetched,
                profile=self.profile,
                contract_sha256=self.contract.digest,
                from_date=lease.from_date,
                to_date=lease.to_date,
                fetched_at=started_at,
            )
            reconciliation = reconcile(fetched, to_date=lease.to_date)
            published = self.repository.publish(
                run_id=lease.run_id,
                profile_binding_sha256=self.profile.profile_binding_sha256,
                contract_sha256=self.contract.digest,
                attempt_count=lease.attempt_count,
                result=fetched,
                receipt=receipt,
                reconciliation=reconciliation,
                cursor_after=lease.to_date,
                observed_at=_timestamp(now if now is not None else None),
            )
        except BankSyncError as exc:
            try:
                self.repository.fail_run(
                    run_id=lease.run_id,
                    attempt_count=lease.attempt_count,
                    code=exc.code,
                    finished_at=_timestamp(now if now is not None else None),
                )
            except BankSyncError as fence_error:
                if fence_error.code != "sync_attempt_fenced":
                    raise
                raise fence_error from exc
            raise
        return BankSyncResult(
            run_id=lease.run_id,
            status=published["status"],
            from_date=lease.from_date,
            to_date=lease.to_date,
            cursor_after=published["cursor_after"],
            bundle_id=bundle_id,
            reconciliation_sha256=reconciliation.sha256,
            account_versions_inserted=published["account_versions_inserted"],
            transaction_versions_inserted=published["transaction_versions_inserted"],
        )
