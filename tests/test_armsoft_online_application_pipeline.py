from __future__ import annotations

import datetime as dt
import hashlib
import json
import sqlite3
import stat
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONNECTOR_ROOT = ROOT / "connectors/a1_armsoft_mirror"
sys.path.insert(0, str(CONNECTOR_ROOT))

from a1_armsoft_mirror import (  # noqa: E402
    AccountantApiContract,
    AccountantApiProfile,
    ContractError,
    HttpResponse,
    OnlineApplicationQueueRepository,
    OnlineApplicationRepository,
    OnlineSyncStateRepository,
    SourceError,
    application_pipeline_runner_from_env,
    enqueue_daily_online_pipeline_from_env,
    generate_online_inbox_keypair,
    run_online_application_worker_once_from_env,
    run_online_worker_once_from_env,
)

SESSION_ID = "11111111-1111-4111-8111-111111111111"
SYNTHETIC_API_KEY = "synthetic-online-application-pipeline-key"


class FakeTransport:
    def __init__(self, responses) -> None:
        self.responses = list(responses)

    def request(
        self,
        *,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None,
        timeout_seconds: int,
        maximum_response_bytes: int,
    ) -> HttpResponse:
        del method, url, headers, body, timeout_seconds, maximum_response_bytes
        if not self.responses:
            raise AssertionError("unexpected synthetic HTTP request")
        return self.responses.pop(0)


def _response(payload, *, status: int = 200) -> HttpResponse:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    return HttpResponse(status=status, headers={}, body=body)


def _page(rows) -> HttpResponse:
    return _response({"id": SESSION_ID, "hasMore": False, "data": rows})


def _material() -> dict[str, object]:
    return {
        "id": 1,
        "code": "M-1",
        "name": "Synthetic material",
        "fullName": "Synthetic material full name",
        "unitMeasure": "unit",
        "unitMeasureAbbreviation": "u",
        "group": "G-1",
        "cpaClassifier": "01.01",
        "account": "2111",
        "barcode": "0000000000001",
        "externalCode": "EXT-1",
        "expenseAccount": "7111",
        "revenueAccount": "6111",
        "retailRevenueAccount": "6121",
        "revenueAdjustmentAccount": "6122",
        "lastModifyDate": "2026-07-21T08:00:00Z",
        "isClosed": False,
    }


def _owner_directory(path: Path) -> Path:
    path.mkdir(mode=0o700, parents=True)
    path.chmod(0o700)
    return path


def _owner_json(path: Path, payload: Mapping[str, object]) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def _profile(contract: AccountantApiContract) -> AccountantApiProfile:
    return AccountantApiProfile(
        profile_id="synthetic-online-application-profile",
        profile_generation=1,
        source_company_code="SYNTHETIC-COMPANY",
        source_product="Armsoft Accountant",
        source_edition="Accountant 9",
        source_version="9.0.0",
        source_build="SYNTHETIC-BUILD-1",
        expected_version_response="9.0.0",
        api_base_url=contract.base_url,
        openapi_sha256=contract.openapi_sha256,
        online_contract_sha256=contract.digest,
        credential_id="synthetic-online-application-key-id",
        language="hy-AM",
        enabled_datasets=("materials",),
        page_size=1000,
        maximum_pages=10,
        maximum_rows_per_dataset=100,
        maximum_response_bytes=1024 * 1024,
        timeout_seconds=10,
        maximum_retries=0,
        overlap_seconds=86_400,
        maximum_window_days=366,
        full_baseline_interval_days=7,
        naive_timestamp_utc_offset_minutes=240,
    )


def _profile_payload(profile: AccountantApiProfile) -> dict[str, object]:
    return {
        "api_base_url": profile.api_base_url,
        "approved_read_only": True,
        "automatic_failover": False,
        "credential_id": profile.credential_id,
        "enabled_datasets": list(profile.enabled_datasets),
        "expected_version_response": profile.expected_version_response,
        "full_baseline_interval_days": profile.full_baseline_interval_days,
        "language": profile.language,
        "maximum_pages": profile.maximum_pages,
        "maximum_response_bytes": profile.maximum_response_bytes,
        "maximum_retries": profile.maximum_retries,
        "maximum_rows_per_dataset": profile.maximum_rows_per_dataset,
        "maximum_window_days": profile.maximum_window_days,
        "native_odoo_accounting_writes": False,
        "naive_timestamp_utc_offset_minutes": profile.naive_timestamp_utc_offset_minutes,
        "network_exposed": False,
        "online_contract_sha256": profile.online_contract_sha256,
        "openapi_sha256": profile.openapi_sha256,
        "overlap_seconds": profile.overlap_seconds,
        "page_size": profile.page_size,
        "profile_generation": profile.profile_generation,
        "profile_id": profile.profile_id,
        "schema_version": 1,
        "source_build": profile.source_build,
        "source_company_code": profile.source_company_code,
        "source_edition": profile.source_edition,
        "source_product": profile.source_product,
        "source_version": profile.source_version,
        "source_writes": False,
        "timeout_seconds": profile.timeout_seconds,
    }


def _runtime(tmp_path: Path) -> tuple[dict[str, str], AccountantApiProfile]:
    contract = AccountantApiContract.load()
    profile = _profile(contract)
    config = _owner_directory(tmp_path / "config")
    state = _owner_directory(tmp_path / "state")
    inbox = _owner_directory(tmp_path / "inbox")
    keys = _owner_directory(tmp_path / "keys")
    profile_path = _owner_json(config / "profile.json", _profile_payload(profile))
    selection_path = _owner_json(
        config / "selection.json",
        {
            "adapter_id": "armsoft_accountant9_rest_v1",
            "approved_read_only": True,
            "automatic_failover": False,
            "credential_reference": "A1_ARMSOFT_API_KEY_SECRET",
            "mode": "online_api",
            "native_odoo_accounting_writes": False,
            "network_exposed": False,
            "profile_generation": profile.profile_generation,
            "profile_id": profile.profile_id,
            "schema_version": 1,
            "selected_at": "2026-07-21T00:00:00Z",
            "selected_by": "customer_owner",
            "selection_id": "synthetic-online-application-selection",
            "source_profile_sha256": hashlib.sha256(profile_path.read_bytes()).hexdigest(),
            "source_writes": False,
        },
    )
    schedule_path = _owner_json(
        config / "schedule.json",
        {
            "customer_online_acquisition_approved": True,
            "datasets": list(profile.enabled_datasets),
            "enabled": True,
            "initial_start_date": "2026-07-21",
            "max_attempts": 3,
            "profile_generation": profile.profile_generation,
            "profile_id": profile.profile_id,
            "profile_sha256": profile.digest,
            "publication_enabled": False,
            "schedule_id": "synthetic-application-daily",
            "schema_version": 1,
            "source_selection_sha256": hashlib.sha256(selection_path.read_bytes()).hexdigest(),
            "through_lag_days": 0,
            "timezone": "Asia/Yerevan",
        },
    )
    secret_path = _owner_json(
        config / "api-secret.json",
        {"api_key": SYNTHETIC_API_KEY, "credential_id": profile.credential_id},
    )
    private_key = keys / "private.pem"
    public_key = keys / "public.pem"
    generate_online_inbox_keypair(private_key, public_key)
    return (
        {
            "A1_ARMSOFT_API_KEY_SECRET": str(secret_path),
            "A1_ARMSOFT_ONLINE_APPLICATION_DB": str(state / "application.sqlite3"),
            "A1_ARMSOFT_ONLINE_APPLICATION_QUEUE_DB": str(state / "application-queue.sqlite3"),
            "A1_ARMSOFT_ONLINE_INBOX": str(inbox),
            "A1_ARMSOFT_ONLINE_PROFILE": str(profile_path),
            "A1_ARMSOFT_ONLINE_SCHEDULE": str(schedule_path),
            "A1_ARMSOFT_ONLINE_SIGNING_KEY": str(private_key),
            "A1_ARMSOFT_ONLINE_SIGNING_PUBLIC_KEY": str(public_key),
            "A1_ARMSOFT_ONLINE_STATE_DB": str(state / "acquisition.sqlite3"),
            "A1_ARMSOFT_SOURCE_SELECTION_FILE": str(selection_path),
        },
        profile,
    )


def _acquire(environment: Mapping[str, str], now: dt.datetime) -> Mapping[str, object]:
    return run_online_worker_once_from_env(
        environment,
        transport=FakeTransport([_response("9.0.0"), _page([_material()]), _response({"closed": True})]),
        sleep=lambda _seconds: None,
        monotonic=lambda: 1.0,
        clock=lambda: now,
    )


def test_pipeline_waits_for_exact_signed_set_then_stages_without_secret(tmp_path):
    environment, profile = _runtime(tmp_path)
    now = dt.datetime(2026, 7, 21, 8, tzinfo=dt.timezone.utc)

    first = enqueue_daily_online_pipeline_from_env(environment, now=now)
    replay = enqueue_daily_online_pipeline_from_env(environment, now=now)
    waiting = run_online_application_worker_once_from_env(environment, clock=lambda: now)

    assert first["created"] == 1
    assert first["application_request_created"] is True
    assert replay["created"] == 0
    assert replay["application_request_created"] is False
    assert replay["application_request_id"] == first["application_request_id"]
    assert waiting["state"] == "waiting"
    assert waiting["waiting_datasets"] == ("materials",)
    assert waiting["publication_eligible"] is False

    acquired = _acquire(environment, now + dt.timedelta(seconds=1))
    assert acquired["state"] == "received"
    no_secret = dict(environment)
    Path(no_secret.pop("A1_ARMSOFT_API_KEY_SECRET")).unlink()
    staged = run_online_application_worker_once_from_env(
        no_secret,
        clock=lambda: now + dt.timedelta(seconds=61),
    )

    assert staged["state"] == "staged"
    assert staged["cycle_state"] == "validated_nonpublishing"
    assert staged["publication_eligible"] is False
    assert staged["production_cursor_advanced"] is False
    application = OnlineApplicationRepository(Path(environment["A1_ARMSOFT_ONLINE_APPLICATION_DB"]), create=False)
    cycle = application.latest_cycle(profile.profile_id)
    assert cycle is not None
    assert cycle["present_dataset_count"] == 1
    assert cycle["record_count"] == 1
    assert cycle["publication_eligible"] is False
    queue = OnlineApplicationQueueRepository(
        Path(environment["A1_ARMSOFT_ONLINE_APPLICATION_QUEUE_DB"]),
        create=False,
    )
    assert queue.status(profile_id=profile.profile_id)["request_counts"] == {"staged": 1}
    assert stat.S_IMODE(queue.path.stat().st_mode) == 0o600


def test_crash_after_append_only_stage_replays_same_cycle_without_duplication(tmp_path, monkeypatch):
    environment, profile = _runtime(tmp_path)
    now = dt.datetime(2026, 7, 21, 8, tzinfo=dt.timezone.utc)
    queued = enqueue_daily_online_pipeline_from_env(environment, now=now)
    _acquire(environment, now + dt.timedelta(seconds=1))
    runner = application_pipeline_runner_from_env(environment, clock=lambda: now + dt.timedelta(seconds=2))
    original_finish = runner.queue.finish_staged

    def fail_after_stage(*args, **kwargs):
        raise OSError("synthetic crash after immutable stage")

    monkeypatch.setattr(runner.queue, "finish_staged", fail_after_stage)
    failed = runner.run_once()
    assert failed is not None
    assert failed["state"] == "queued"
    assert failed["failure_code"] == "APPLICATION_RUNTIME_TEMPORARY"
    application = OnlineApplicationRepository(Path(environment["A1_ARMSOFT_ONLINE_APPLICATION_DB"]), create=False)
    first_cycle = application.latest_cycle(profile.profile_id)
    assert first_cycle is not None

    monkeypatch.setattr(runner.queue, "finish_staged", original_finish)
    recovered = application_pipeline_runner_from_env(
        environment,
        clock=lambda: now + dt.timedelta(seconds=5),
    ).run_once()
    assert recovered is not None
    assert recovered["state"] == "staged"
    assert recovered["cycle_id"] == first_cycle["cycle_id"]
    with sqlite3.connect(application.path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM online_staging_cycles").fetchone()[0]
    assert count == 1
    queue = OnlineApplicationQueueRepository(Path(environment["A1_ARMSOFT_ONLINE_APPLICATION_QUEUE_DB"]), create=False)
    stored = queue.request(str(queued["application_request_id"]), profile_id=profile.profile_id)
    assert stored is not None
    assert stored["attempt_count"] == 2
    assert stored["state"] == "staged"


def test_terminal_acquisition_failure_is_exposed_and_never_staged(tmp_path):
    environment, profile = _runtime(tmp_path)
    now = dt.datetime(2026, 7, 21, 8, tzinfo=dt.timezone.utc)
    enqueue_daily_online_pipeline_from_env(environment, now=now)
    acquisition = run_online_worker_once_from_env(
        environment,
        transport=FakeTransport([_response({"error": "denied"}, status=401)]),
        sleep=lambda _seconds: None,
        monotonic=lambda: 1.0,
        clock=lambda: now + dt.timedelta(seconds=1),
    )
    assert acquisition["state"] == "failed"

    result = run_online_application_worker_once_from_env(
        environment,
        clock=lambda: now + dt.timedelta(seconds=2),
    )
    assert result["state"] == "failed"
    assert result["failure_code"] == "APPLICATION_SOURCE_ACQUISITION_FAILED"
    assert result["failed_datasets"] == ("materials",)
    application = OnlineApplicationRepository(Path(environment["A1_ARMSOFT_ONLINE_APPLICATION_DB"]), create=False)
    assert application.latest_cycle(profile.profile_id) is None


def test_temporary_evidence_store_failure_is_bounded_and_retryable(tmp_path, monkeypatch):
    environment, profile = _runtime(tmp_path)
    now = dt.datetime(2026, 7, 21, 8, tzinfo=dt.timezone.utc)
    queued = enqueue_daily_online_pipeline_from_env(environment, now=now)
    runner = application_pipeline_runner_from_env(environment, clock=lambda: now)

    def unavailable_evidence(**_kwargs):
        raise sqlite3.OperationalError("synthetic evidence store contention")

    monkeypatch.setattr(runner.acquisition, "application_evidence_set", unavailable_evidence)
    result = runner.run_once()

    assert result is not None
    assert result["state"] == "queued"
    assert result["failure_code"] == "APPLICATION_RUNTIME_TEMPORARY"
    stored = runner.queue.request(str(queued["application_request_id"]), profile_id=profile.profile_id)
    assert stored is not None
    assert stored["attempt_count"] == 1
    assert stored["failure_fingerprint"]


def test_claim_contention_is_nonfatal_and_never_stages(tmp_path, monkeypatch):
    environment, profile = _runtime(tmp_path)
    now = dt.datetime(2026, 7, 21, 8, tzinfo=dt.timezone.utc)
    enqueue_daily_online_pipeline_from_env(environment, now=now)
    _acquire(environment, now + dt.timedelta(seconds=1))
    runner = application_pipeline_runner_from_env(environment, clock=lambda: now + dt.timedelta(seconds=2))

    def lose_claim(*_args, **_kwargs):
        raise SourceError("synthetic concurrent claim")

    monkeypatch.setattr(runner.queue, "claim", lose_claim)
    result = runner.run_once()

    assert result is not None
    assert result["state"] == "contended"
    assert result["failure_code"] == "APPLICATION_CLAIM_CONTENDED"
    assert result["publication_eligible"] is False
    application = OnlineApplicationRepository(Path(environment["A1_ARMSOFT_ONLINE_APPLICATION_DB"]), create=False)
    assert application.latest_cycle(profile.profile_id) is None


def test_application_queue_and_evidence_set_reject_profile_or_dataset_ambiguity(tmp_path):
    environment, profile = _runtime(tmp_path)
    now = dt.datetime(2026, 7, 21, 8, tzinfo=dt.timezone.utc)
    queued = enqueue_daily_online_pipeline_from_env(environment, now=now)
    acquisition = OnlineSyncStateRepository(Path(environment["A1_ARMSOFT_ONLINE_STATE_DB"]), create=False)
    request_id = str(queued["requests"][0]["request_id"])

    with pytest.raises(ContractError, match="inventory differs from the exact profile"):
        acquisition.application_evidence_set(
            profile=profile,
            through_date="2026-07-21",
            request_ids={"partners": request_id},
        )

    queue = OnlineApplicationQueueRepository(Path(environment["A1_ARMSOFT_ONLINE_APPLICATION_QUEUE_DB"]), create=False)
    runner = application_pipeline_runner_from_env(environment, clock=lambda: now)
    with pytest.raises(ContractError, match="inventory differs from the exact profile"):
        queue.enqueue(
            profile=profile,
            stager=runner.stager,
            through_date="2026-07-21",
            acquisition_request_ids={},
            actor="schedule:synthetic-application-daily",
        )


def test_application_queue_fences_concurrent_profile_work_and_recovers_expired_lease(tmp_path):
    environment, profile = _runtime(tmp_path)
    now = dt.datetime(2026, 7, 21, 8, tzinfo=dt.timezone.utc)
    first = enqueue_daily_online_pipeline_from_env(environment, now=now)
    runner = application_pipeline_runner_from_env(environment, clock=lambda: now)
    queue = runner.queue
    queue.enqueue(
        profile=profile,
        stager=runner.stager,
        through_date="2026-07-22",
        acquisition_request_ids={"materials": "online-request-second-synthetic"},
        actor="schedule:synthetic-application-daily",
        now=now + dt.timedelta(seconds=1),
    )
    candidate = queue.next_candidate(profile=profile, now=now)
    assert candidate is not None
    assert candidate["request_id"] == first["application_request_id"]
    queue.claim(
        str(candidate["request_id"]),
        profile=profile,
        evidence_sha256="a" * 64,
        lease_seconds=300,
        now=now,
    )

    assert queue.next_candidate(profile=profile, now=now + dt.timedelta(seconds=1)) is None
    while_first_is_backing_off = queue.next_candidate(
        profile=profile,
        now=now + dt.timedelta(seconds=301),
    )
    assert while_first_is_backing_off is not None
    assert while_first_is_backing_off["through_date"] == "2026-07-22"
    recovered = queue.next_candidate(profile=profile, now=now + dt.timedelta(seconds=304))
    assert recovered is not None
    assert recovered["request_id"] == first["application_request_id"]
    assert recovered["state"] == "queued"
    assert recovered["failure_code"] == "APPLICATION_LEASE_EXPIRED"
