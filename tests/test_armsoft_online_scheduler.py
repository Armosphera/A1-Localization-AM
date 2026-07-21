from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONNECTOR_ROOT = ROOT / "connectors/a1_armsoft_mirror"
sys.path.insert(0, str(CONNECTOR_ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from a1_armsoft_mirror import (  # noqa: E402
    AccountantApiContract,
    AccountantApiProfile,
    ContractError,
    HttpResponse,
    OnlineSyncStateRepository,
    enqueue_daily_online_from_env,
    generate_online_inbox_keypair,
    run_online_worker_once_from_env,
)
from armsoft_profile_admission_support import write_admitted_selection  # noqa: E402

SESSION_ID = "11111111-1111-4111-8111-111111111111"
SYNTHETIC_API_KEY = "synthetic-online-scheduler-key"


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


def _response(payload) -> HttpResponse:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    return HttpResponse(status=200, headers={}, body=body)


def _page(rows) -> HttpResponse:
    return _response({"id": SESSION_ID, "hasMore": False, "data": rows})


def _transaction(identifier: str, date: str) -> dict[str, object]:
    return {
        "isn": identifier,
        "date": date,
        "documentNumber": f"DOC-{identifier}",
        "type": 1,
        "debitAccount": "2111",
        "creditAccount": "5211",
        "amount": 1000,
        "currencyAmount": 1000,
    }


def _owner_directory(path: Path) -> Path:
    path.mkdir(mode=0o700, parents=True)
    path.chmod(0o700)
    return path


def _owner_json(path: Path, payload: Mapping[str, object]) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def _profile(contract: AccountantApiContract, *, maximum_window_days: int = 366) -> AccountantApiProfile:
    return AccountantApiProfile(
        profile_id="synthetic-online-schedule-profile",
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
        credential_id="synthetic-online-schedule-key-id",
        language="hy-AM",
        enabled_datasets=("transactions",),
        page_size=1000,
        maximum_pages=10,
        maximum_rows_per_dataset=100,
        maximum_response_bytes=1024 * 1024,
        timeout_seconds=10,
        maximum_retries=0,
        overlap_seconds=86_400,
        maximum_window_days=maximum_window_days,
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


def _runtime(
    tmp_path: Path,
    *,
    mode: str = "online_api",
    maximum_window_days: int = 366,
    initial_start_date: str = "2026-07-17",
    publication_enabled: bool = False,
) -> tuple[dict[str, str], AccountantApiProfile]:
    contract = AccountantApiContract.load()
    profile = _profile(contract, maximum_window_days=maximum_window_days)
    config = _owner_directory(tmp_path / "config")
    state = _owner_directory(tmp_path / "state")
    inbox = _owner_directory(tmp_path / "inbox")
    keys = _owner_directory(tmp_path / "keys")
    profile_path = _owner_json(config / "profile.json", _profile_payload(profile))
    adapter_by_mode = {
        "database_mirror": ("armsoft_sql_odbc_v1", "A1_ARMSOFT_ODBC_SECRET"),
        "hybrid": ("armsoft_hybrid_control_v1", "A1_ARMSOFT_HYBRID_SECRET_SET"),
        "online_api": ("armsoft_accountant9_rest_v1", "A1_ARMSOFT_API_KEY_SECRET"),
    }
    adapter_id, credential_reference = adapter_by_mode[mode]
    del adapter_id, credential_reference
    selection_path, admission_request, admission_receipt = write_admitted_selection(
        config,
        profile_path=profile_path,
        profile_id=profile.profile_id,
        profile_generation=profile.profile_generation,
        mode=mode,
        source_product=profile.source_product,
        source_edition=profile.source_edition,
        source_version=profile.source_version,
        source_build=profile.source_build,
        evaluated_at=dt.datetime(2026, 7, 17, 23, 59, tzinfo=dt.timezone.utc),
        selected_at=dt.datetime(2026, 7, 18, 0, 0, tzinfo=dt.timezone.utc),
        source_release_date="2026-01-15",
        source_support_status="vendor_supported",
        selection_id="synthetic-online-selection",
    )
    schedule_path = _owner_json(
        config / "schedule.json",
        {
            "customer_online_acquisition_approved": True,
            "datasets": list(profile.enabled_datasets),
            "enabled": True,
            "initial_start_date": initial_start_date,
            "max_attempts": 3,
            "profile_generation": profile.profile_generation,
            "profile_id": profile.profile_id,
            "profile_sha256": profile.digest,
            "publication_enabled": publication_enabled,
            "schedule_id": "synthetic-daily",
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
            "A1_ARMSOFT_ONLINE_INBOX": str(inbox),
            "A1_ARMSOFT_ONLINE_PROFILE": str(profile_path),
            "A1_ARMSOFT_ONLINE_SCHEDULE": str(schedule_path),
            "A1_ARMSOFT_ONLINE_SIGNING_KEY": str(private_key),
            "A1_ARMSOFT_ONLINE_SIGNING_PUBLIC_KEY": str(public_key),
            "A1_ARMSOFT_ONLINE_STATE_DB": str(state / "online.sqlite3"),
            "A1_ARMSOFT_SOURCE_SELECTION_FILE": str(selection_path),
            "A1_ARMSOFT_PROFILE_ADMISSION_REQUEST": str(admission_request),
            "A1_ARMSOFT_PROFILE_ADMISSION_RECEIPT": str(admission_receipt),
        },
        profile,
    )


def test_daily_enqueue_is_owner_bound_idempotent_and_does_not_load_secret(tmp_path):
    environment, profile = _runtime(tmp_path)
    environment_without_secret = dict(environment)
    del environment_without_secret["A1_ARMSOFT_API_KEY_SECRET"]
    now = dt.datetime(2026, 7, 18, 8, tzinfo=dt.timezone.utc)

    first = enqueue_daily_online_from_env(environment_without_secret, now=now)
    second = enqueue_daily_online_from_env(environment_without_secret, now=now)

    assert first["created"] == 1
    assert second["created"] == 0
    assert first["requests"][0]["request_id"] == second["requests"][0]["request_id"]
    assert first["acquisition_only"] is True
    assert first["production_cursor_advanced"] is False
    assert first["publication_eligible"] is False
    repository = OnlineSyncStateRepository(Path(environment["A1_ARMSOFT_ONLINE_STATE_DB"]), create=False)
    assert repository.status(profile_id=profile.profile_id)["request_counts"] == {"queued": 1}


def test_explicit_empty_environment_never_falls_back_to_process_secrets(tmp_path, monkeypatch):
    environment, _profile_value = _runtime(tmp_path)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)

    with pytest.raises(ContractError, match="requires A1_ARMSOFT_ONLINE_PROFILE"):
        enqueue_daily_online_from_env({})


@pytest.mark.parametrize("mode", ["database_mirror"])
def test_online_schedule_rejects_a_non_online_source_selection(tmp_path, mode):
    environment, _profile_value = _runtime(tmp_path, mode=mode)

    with pytest.raises(ContractError, match="identity or safety controls"):
        enqueue_daily_online_from_env(environment, now=dt.datetime(2026, 7, 18, tzinfo=dt.timezone.utc))


def test_online_schedule_cannot_enable_publication(tmp_path):
    environment, _profile_value = _runtime(tmp_path, publication_enabled=True)

    with pytest.raises(ContractError, match="identity or safety controls"):
        enqueue_daily_online_from_env(environment, now=dt.datetime(2026, 7, 18, tzinfo=dt.timezone.utc))


def test_invalid_initial_window_queues_nothing(tmp_path):
    environment, profile = _runtime(tmp_path, maximum_window_days=2, initial_start_date="2026-07-01")

    with pytest.raises(ContractError, match="bounded initial acquisition window"):
        enqueue_daily_online_from_env(environment, now=dt.datetime(2026, 7, 18, tzinfo=dt.timezone.utc))

    repository = OnlineSyncStateRepository(Path(environment["A1_ARMSOFT_ONLINE_STATE_DB"]), create=False)
    assert repository.status(profile_id=profile.profile_id)["request_counts"] == {}


def test_initial_window_bound_applies_only_before_a_persisted_cursor(tmp_path):
    environment, profile = _runtime(tmp_path, maximum_window_days=2, initial_start_date="2026-07-17")
    first_now = dt.datetime(2026, 7, 18, 8, tzinfo=dt.timezone.utc)
    enqueue_daily_online_from_env(environment, now=first_now)
    received = run_online_worker_once_from_env(
        environment,
        transport=FakeTransport(
            [_response("9.0.0"), _page([_transaction("TX-1", "2026-07-18")]), _response({"closed": True})]
        ),
        sleep=lambda _seconds: None,
        monotonic=lambda: 1.0,
        clock=lambda: first_now,
    )
    assert received["state"] == "received"

    future = first_now + dt.timedelta(days=30)
    queued = enqueue_daily_online_from_env(environment, now=future)

    assert queued["created"] == 1
    repository = OnlineSyncStateRepository(Path(environment["A1_ARMSOFT_ONLINE_STATE_DB"]), create=False)
    cursor = repository.acquisition_cursor(profile_id=profile.profile_id, dataset="transactions")
    assert cursor is not None
    assert cursor["generation"] == 1


def test_worker_requires_secret_but_remains_non_publishing(tmp_path):
    environment, profile = _runtime(tmp_path)
    enqueue_daily_online_from_env(environment, now=dt.datetime(2026, 7, 18, 8, tzinfo=dt.timezone.utc))
    without_secret = dict(environment)
    del without_secret["A1_ARMSOFT_API_KEY_SECRET"]

    with pytest.raises(ContractError, match="requires A1_ARMSOFT_API_KEY_SECRET"):
        run_online_worker_once_from_env(without_secret, transport=FakeTransport([]))

    repository = OnlineSyncStateRepository(Path(environment["A1_ARMSOFT_ONLINE_STATE_DB"]), create=False)
    status = repository.status(profile_id=profile.profile_id)
    assert status["production_cursor_present"] is False
    assert status["projection_present"] is False
    assert status["publication_eligible"] is False
