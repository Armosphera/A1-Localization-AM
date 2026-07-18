from __future__ import annotations

import datetime as dt
import json
import os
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
    AccountantApiClient,
    AccountantApiContract,
    AccountantApiProfile,
    ApiKeySecret,
    ContractError,
    HttpResponse,
    ImmutableApiInbox,
    OnlineSyncRunner,
    OnlineSyncStateRepository,
    SourceError,
    generate_online_inbox_keypair,
)

SESSION_ID = "11111111-1111-4111-8111-111111111111"
SYNTHETIC_API_KEY = "synthetic-online-sync-key"


class Clock:
    def __init__(self, value: str = "2026-07-18T08:00:00Z") -> None:
        self.value = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))

    def __call__(self) -> dt.datetime:
        return self.value

    def advance(self, *, seconds: int = 0, days: int = 0) -> None:
        self.value += dt.timedelta(seconds=seconds, days=days)


class FakeTransport:
    def __init__(self, responses) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, object]] = []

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
        self.calls.append(
            {
                "body": body,
                "headers": dict(headers),
                "maximum_response_bytes": maximum_response_bytes,
                "method": method,
                "timeout_seconds": timeout_seconds,
                "url": url,
            }
        )
        if not self.responses:
            raise AssertionError("unexpected synthetic HTTP request")
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


class FlakyClient:
    def __init__(self, client: AccountantApiClient, failures: int, message: str) -> None:
        self.client = client
        self.failures = failures
        self.message = message

    @property
    def profile(self):
        return self.client.profile

    @property
    def contract(self):
        return self.client.contract

    def plan_incremental_parameters(self, *args, **kwargs):
        return self.client.plan_incremental_parameters(*args, **kwargs)

    def fetch_dataset(self, *args, **kwargs):
        if self.failures:
            self.failures -= 1
            raise SourceError(self.message)
        return self.client.fetch_dataset(*args, **kwargs)


def _response(payload, status: int = 200) -> HttpResponse:
    body = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    return HttpResponse(status=status, headers={}, body=body)


def _page(rows, *, has_more: bool = False) -> HttpResponse:
    return _response({"id": SESSION_ID, "hasMore": has_more, "data": rows})


def _close() -> HttpResponse:
    return _response({"closed": True})


def _material(identifier: int, modified: str) -> dict[str, object]:
    return {
        "id": identifier,
        "code": f"M-{identifier}",
        "name": f"Material {identifier}",
        "unitMeasure": "հատ",
        "lastModifyDate": modified,
        "isClosed": False,
    }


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


@pytest.fixture()
def contract() -> AccountantApiContract:
    return AccountantApiContract.load()


def _profile(
    contract: AccountantApiContract,
    *,
    datasets: tuple[str, ...] = ("materials",),
    full_baseline_interval_days: int = 7,
    source_build: str = "SYNTHETIC-BUILD-1",
) -> AccountantApiProfile:
    return AccountantApiProfile(
        profile_id="synthetic-online-sync-profile",
        profile_generation=1,
        source_company_code="SYNTHETIC-COMPANY",
        source_product="Armsoft Accountant",
        source_edition="Accountant 9",
        source_version="9.0.0",
        source_build=source_build,
        expected_version_response="9.0.0",
        api_base_url=contract.base_url,
        openapi_sha256=contract.openapi_sha256,
        online_contract_sha256=contract.digest,
        credential_id="synthetic-online-sync-key-id",
        language="hy-AM",
        enabled_datasets=datasets,
        page_size=1000,
        maximum_pages=10,
        maximum_rows_per_dataset=100,
        maximum_response_bytes=1024 * 1024,
        timeout_seconds=10,
        maximum_retries=0,
        overlap_seconds=86_400,
        maximum_window_days=366,
        full_baseline_interval_days=full_baseline_interval_days,
        naive_timestamp_utc_offset_minutes=240,
    )


def _client(contract, profile, transport) -> AccountantApiClient:
    return AccountantApiClient(
        contract=contract,
        profile=profile,
        secret=ApiKeySecret(profile.credential_id, SYNTHETIC_API_KEY),
        transport=transport,
        sleep=lambda _seconds: None,
        monotonic=lambda: 1.0,
    )


def _owner_directory(path: Path) -> Path:
    path.mkdir(mode=0o700)
    path.chmod(0o700)
    return path


def _setup(tmp_path, contract, profile, transport, clock):
    state_root = _owner_directory(tmp_path / "state")
    inbox_root = _owner_directory(tmp_path / "inbox")
    key_root = _owner_directory(tmp_path / "keys")
    private_key = key_root / "private.pem"
    public_key = key_root / "public.pem"
    generate_online_inbox_keypair(private_key, public_key)
    repository = OnlineSyncStateRepository(state_root / "online-state.sqlite3")
    inbox = ImmutableApiInbox(inbox_root)
    client = _client(contract, profile, transport)
    runner = OnlineSyncRunner(
        repository=repository,
        inbox=inbox,
        client=client,
        private_key_path=private_key,
        lease_seconds=30,
        heartbeat_seconds=5,
        clock=clock,
    )
    return repository, inbox, runner, private_key, public_key


def _enqueue(
    repository,
    contract,
    profile,
    clock,
    *,
    dataset="materials",
    through="2026-07-18",
    initial=None,
    key="sync-2026-07-18",
    max_attempts=3,
    force_full=False,
):
    return repository.enqueue(
        profile=profile,
        contract=contract,
        dataset=dataset,
        through_date=through,
        initial_start_date=initial,
        actor="owner-synthetic",
        idempotency_key=key,
        max_attempts=max_attempts,
        force_full=force_full,
        now=clock(),
    )


def test_signed_receipt_advances_only_the_acquisition_cursor(tmp_path, contract):
    clock = Clock()
    profile = _profile(contract)
    transport = FakeTransport(
        [_response("9.0.0"), _page([_material(1, "2026-07-18T07:00:00Z")]), _close()]
    )
    repository, inbox, runner, _private_key, public_key = _setup(
        tmp_path, contract, profile, transport, clock
    )
    request_id, created = _enqueue(repository, contract, profile, clock)

    result = runner.run_once()

    assert created is True
    assert result == {
        "api_bundle_content_sha256": result["api_bundle_content_sha256"],
        "attempt_count": 1,
        "dataset": "materials",
        "inbox_bundle_id": f"{request_id}-attempt-1",
        "production_cursor_advanced": False,
        "publication_eligible": False,
        "request_id": request_id,
        "state": "received",
    }
    request = repository.request(request_id, profile_id=profile.profile_id)
    cursor = repository.acquisition_cursor(profile_id=profile.profile_id, dataset="materials")
    assert request["state"] == "received"
    assert request["planned_full_refresh"] == 1
    assert cursor["cursor_value"] == "2026-07-18T08:00:00Z"
    assert cursor["last_full_at"] == "2026-07-18T08:00:00Z"
    assert cursor["generation"] == 1
    assert SYNTHETIC_API_KEY.encode() not in repository.path.read_bytes()
    verified = inbox.verify(result["inbox_bundle_id"], public_key_path=public_key)
    assert verified.receipt.api_bundle_content_sha256 == result["api_bundle_content_sha256"]
    status = repository.status(profile_id=profile.profile_id)
    assert status["production_cursor_present"] is False
    assert status["projection_present"] is False
    assert status["publication_eligible"] is False
    assert {event["action"] for event in repository.audit_events(profile_id=profile.profile_id)} == {
        "claim",
        "enqueue",
        "plan",
        "receive",
    }


def test_modified_since_replay_uses_persisted_cursor_and_overlap(tmp_path, contract):
    clock = Clock()
    profile = _profile(contract)
    transport = FakeTransport(
        [
            _response("9.0.0"),
            _page([_material(1, "2026-07-18T07:00:00Z")]),
            _close(),
            _page([_material(1, "2026-07-18T07:00:00Z")]),
            _close(),
        ]
    )
    repository, _inbox, runner, _private_key, _public_key = _setup(
        tmp_path, contract, profile, transport, clock
    )
    _enqueue(repository, contract, profile, clock)
    assert runner.run_once()["state"] == "received"
    clock.advance(days=1)
    second_id, _created = _enqueue(
        repository,
        contract,
        profile,
        clock,
        through="2026-07-19",
        key="sync-2026-07-19",
    )

    assert runner.run_once()["state"] == "received"

    second_parameters = json.loads(transport.calls[3]["body"])
    assert second_parameters == {
        "lastModifiedDate": "2026-07-17T08:00:00Z",
        "pageSize": 1000,
        "showAlsoClosed": True,
    }
    second = repository.request(second_id, profile_id=profile.profile_id)
    cursor = repository.acquisition_cursor(profile_id=profile.profile_id, dataset="materials")
    assert second["planned_full_refresh"] == 0
    assert cursor["cursor_value"] == "2026-07-19T08:00:00Z"
    assert cursor["generation"] == 2
    assert cursor["last_full_at"] == "2026-07-18T08:00:00Z"


def test_modified_since_periodic_full_refresh_is_enforced(tmp_path, contract):
    clock = Clock()
    profile = _profile(contract, full_baseline_interval_days=1)
    transport = FakeTransport(
        [
            _response("9.0.0"),
            _page([_material(1, "2026-07-18T07:00:00Z")]),
            _close(),
            _page([_material(2, "2026-07-20T07:00:00Z")]),
            _close(),
        ]
    )
    repository, _inbox, runner, _private_key, _public_key = _setup(
        tmp_path, contract, profile, transport, clock
    )
    _enqueue(repository, contract, profile, clock)
    runner.run_once()
    clock.advance(days=2)
    second_id, _created = _enqueue(
        repository,
        contract,
        profile,
        clock,
        through="2026-07-20",
        key="sync-2026-07-20",
    )

    assert runner.run_once()["state"] == "received"

    assert json.loads(transport.calls[3]["body"]) == {"pageSize": 1000, "showAlsoClosed": True}
    second = repository.request(second_id, profile_id=profile.profile_id)
    cursor = repository.acquisition_cursor(profile_id=profile.profile_id, dataset="materials")
    assert second["planned_full_refresh"] == 1
    assert cursor["last_full_at"] == "2026-07-20T08:00:00Z"


def test_date_range_overlap_receives_backdated_correction_without_regression(tmp_path, contract):
    clock = Clock()
    profile = _profile(contract, datasets=("transactions",))
    transport = FakeTransport(
        [
            _response("9.0.0"),
            _page([_transaction("T-1", "2026-07-10")]),
            _close(),
            _page([_transaction("T-2", "2026-07-09")]),
            _close(),
        ]
    )
    repository, _inbox, runner, _private_key, _public_key = _setup(
        tmp_path, contract, profile, transport, clock
    )
    _enqueue(
        repository,
        contract,
        profile,
        clock,
        dataset="transactions",
        through="2026-07-10",
        initial="2026-07-01",
    )
    assert runner.run_once()["state"] == "received"
    clock.advance(days=1)
    _enqueue(
        repository,
        contract,
        profile,
        clock,
        dataset="transactions",
        through="2026-07-11",
        key="sync-2026-07-11",
    )

    assert runner.run_once()["state"] == "received"

    assert json.loads(transport.calls[3]["body"]) == {
        "endDate": "2026-07-11",
        "pageSize": 1000,
        "startDate": "2026-07-09",
    }
    cursor = repository.acquisition_cursor(profile_id=profile.profile_id, dataset="transactions")
    assert cursor["cursor_value"] == "2026-07-11"
    assert cursor["generation"] == 2


def test_explicit_date_range_full_refresh_restarts_from_approved_initial_date(tmp_path, contract):
    clock = Clock()
    profile = _profile(contract, datasets=("transactions",))
    transport = FakeTransport(
        [
            _response("9.0.0"),
            _page([_transaction("T-1", "2026-07-10")]),
            _close(),
            _page([_transaction("T-2", "2026-07-02")]),
            _close(),
        ]
    )
    repository, _inbox, runner, _private_key, _public_key = _setup(
        tmp_path, contract, profile, transport, clock
    )
    _enqueue(
        repository,
        contract,
        profile,
        clock,
        dataset="transactions",
        through="2026-07-10",
        initial="2026-07-01",
    )
    runner.run_once()
    clock.advance(days=1)
    request_id, _created = _enqueue(
        repository,
        contract,
        profile,
        clock,
        dataset="transactions",
        through="2026-07-11",
        initial="2026-07-01",
        key="full-sync-2026-07-11",
        force_full=True,
    )

    assert runner.run_once()["state"] == "received"

    assert json.loads(transport.calls[3]["body"]) == {
        "endDate": "2026-07-11",
        "pageSize": 1000,
        "startDate": "2026-07-01",
    }
    request = repository.request(request_id, profile_id=profile.profile_id)
    cursor = repository.acquisition_cursor(profile_id=profile.profile_id, dataset="transactions")
    assert request["planned_full_refresh"] == 1
    assert cursor["cursor_value"] == "2026-07-11"
    assert cursor["last_full_at"] == "2026-07-19T08:00:00Z"


def test_date_range_periodic_full_refresh_reuses_persisted_baseline_start(tmp_path, contract):
    clock = Clock()
    profile = _profile(contract, datasets=("transactions",), full_baseline_interval_days=7)
    transport = FakeTransport(
        [
            _response("9.0.0"),
            _page([_transaction("T-1", "2026-07-10")]),
            _close(),
            _page([_transaction("T-2", "2026-07-02")]),
            _close(),
        ]
    )
    repository, _inbox, runner, _private_key, _public_key = _setup(
        tmp_path, contract, profile, transport, clock
    )
    _enqueue(
        repository,
        contract,
        profile,
        clock,
        dataset="transactions",
        through="2026-07-10",
        initial="2026-07-01",
    )
    runner.run_once()
    clock.advance(days=8)
    request_id, _created = _enqueue(
        repository,
        contract,
        profile,
        clock,
        dataset="transactions",
        through="2026-07-18",
        key="sync-2026-07-18-periodic",
    )

    assert runner.run_once()["state"] == "received"

    assert json.loads(transport.calls[3]["body"]) == {
        "endDate": "2026-07-18",
        "pageSize": 1000,
        "startDate": "2026-07-01",
    }
    request = repository.request(request_id, profile_id=profile.profile_id)
    cursor = repository.acquisition_cursor(profile_id=profile.profile_id, dataset="transactions")
    assert request["planned_full_refresh"] == 1
    assert cursor["baseline_start_date"] == "2026-07-01"
    assert cursor["last_full_at"] == "2026-07-26T08:00:00Z"


def test_out_of_window_row_is_retained_in_inbox_but_does_not_advance_cursor(tmp_path, contract):
    clock = Clock()
    profile = _profile(contract, datasets=("transactions",))
    transport = FakeTransport(
        [
            _response("9.0.0"),
            _page([_transaction("T-1", "2026-07-12")]),
            _close(),
        ]
    )
    repository, inbox, runner, _private_key, _public_key = _setup(
        tmp_path, contract, profile, transport, clock
    )
    request_id, _created = _enqueue(
        repository,
        contract,
        profile,
        clock,
        dataset="transactions",
        through="2026-07-11",
        initial="2026-07-01",
    )

    result = runner.run_once()

    assert result["state"] == "failed"
    assert result["failure_code"] == "ONLINE_CONTRACT_REJECTED"
    assert repository.acquisition_cursor(profile_id=profile.profile_id, dataset="transactions") is None
    assert (inbox.root / f"{request_id}-attempt-1").is_dir()


def test_temporary_source_failure_retries_with_same_request_and_no_early_cursor(tmp_path, contract):
    clock = Clock()
    profile = _profile(contract)
    transport = FakeTransport(
        [_response("9.0.0"), _page([_material(1, "2026-07-18T07:00:00Z")]), _close()]
    )
    repository, inbox, runner, private_key, _public_key = _setup(
        tmp_path, contract, profile, transport, clock
    )
    runner.client = FlakyClient(
        runner.client,
        failures=2,
        message="Armsoft API transport failed after bounded retries",
    )
    runner.private_key_path = private_key
    request_id, _created = _enqueue(repository, contract, profile, clock)

    first = runner.run_once()

    assert first["state"] == "queued"
    assert first["failure_code"] == "ONLINE_SOURCE_TEMPORARY"
    assert repository.acquisition_cursor(profile_id=profile.profile_id, dataset="materials") is None
    assert tuple(inbox.root.iterdir()) == ()
    assert runner.run_once() is None
    clock.advance(seconds=3)

    second_failure = runner.run_once()

    assert second_failure["state"] == "queued"
    assert second_failure["attempt_count"] == 2
    clock.advance(seconds=5)

    second = runner.run_once()

    assert second["state"] == "received"
    assert second["attempt_count"] == 3
    assert second["request_id"] == request_id
    request = repository.request(request_id, profile_id=profile.profile_id)
    assert request["attempt_count"] == 3
    failures = [
        event for event in repository.audit_events(profile_id=profile.profile_id) if event["failure_fingerprint"]
    ]
    assert len(failures) == 2
    assert len({event["failure_fingerprint"] for event in failures}) == 1


def test_schema_drift_is_terminal_and_never_creates_inbox_or_cursor(tmp_path, contract):
    clock = Clock()
    profile = _profile(contract)
    transport = FakeTransport([])
    repository, inbox, runner, _private_key, _public_key = _setup(
        tmp_path, contract, profile, transport, clock
    )
    runner.client = FlakyClient(
        runner.client,
        failures=1,
        message="Armsoft API row schema drifted for dataset materials",
    )
    _enqueue(repository, contract, profile, clock)

    result = runner.run_once()

    assert result["state"] == "failed"
    assert result["failure_code"] == "ONLINE_SOURCE_REJECTED"
    assert runner.run_once() is None
    assert repository.acquisition_cursor(profile_id=profile.profile_id, dataset="materials") is None
    assert tuple(inbox.root.iterdir()) == ()


def test_inbox_failure_never_advances_acquisition_cursor(tmp_path, contract, monkeypatch):
    clock = Clock()
    profile = _profile(contract)
    transport = FakeTransport(
        [_response("9.0.0"), _page([_material(1, "2026-07-18T07:00:00Z")]), _close()]
    )
    repository, inbox, runner, _private_key, _public_key = _setup(
        tmp_path, contract, profile, transport, clock
    )
    _enqueue(repository, contract, profile, clock)

    def reject_publish(*_args, **_kwargs):
        raise ContractError("synthetic inbox write rejection")

    monkeypatch.setattr(inbox, "publish", reject_publish)
    result = runner.run_once()

    assert result["state"] == "failed"
    assert result["failure_code"] == "ONLINE_CONTRACT_REJECTED"
    assert repository.acquisition_cursor(profile_id=profile.profile_id, dataset="materials") is None


def test_expired_lease_fences_old_attempt_before_retry(tmp_path, contract):
    profile = _profile(contract)
    clock = Clock()
    root = _owner_directory(tmp_path / "state")
    repository = OnlineSyncStateRepository(root / "state.sqlite3")
    request_id, _created = _enqueue(repository, contract, profile, clock)
    first = repository.claim(profile=profile, lease_seconds=30, now=clock())
    assert first["attempt_count"] == 1
    clock.advance(seconds=31)
    assert repository.claim(profile=profile, lease_seconds=30, now=clock()) is None
    clock.advance(seconds=2)
    second = repository.claim(profile=profile, lease_seconds=30, now=clock())
    assert second["attempt_count"] == 2

    with pytest.raises(SourceError, match="lease"):
        repository.bind_plan(
            request_id,
            profile_id=profile.profile_id,
            attempt_count=1,
            cursor_kind="timestamp",
            parameters={"showAlsoClosed": True},
            planned_full_refresh=True,
            extraction_id=f"{request_id}-attempt-1",
            fetched_at="2026-07-18T08:00:00Z",
            now=clock(),
        )


def test_enqueue_is_idempotent_but_rejects_request_and_profile_drift(tmp_path, contract):
    profile = _profile(contract)
    clock = Clock()
    root = _owner_directory(tmp_path / "state")
    repository = OnlineSyncStateRepository(root / "state.sqlite3")
    first, created = _enqueue(repository, contract, profile, clock)
    second, duplicate_created = _enqueue(repository, contract, profile, clock)

    assert first == second
    assert created is True
    assert duplicate_created is False
    with pytest.raises(ContractError, match="idempotency key"):
        _enqueue(repository, contract, profile, clock, through="2026-07-19")
    with pytest.raises(ContractError, match="profile identity"):
        _enqueue(
            repository,
            contract,
            _profile(contract, source_build="SYNTHETIC-BUILD-2"),
            clock,
            key="new-profile-drift",
        )


def test_state_file_is_owner_only_and_contains_no_api_secret(tmp_path, contract):
    profile = _profile(contract)
    clock = Clock()
    root = _owner_directory(tmp_path / "state")
    path = root / "state.sqlite3"
    repository = OnlineSyncStateRepository(path)
    _enqueue(repository, contract, profile, clock)

    assert stat.S_IMODE(os.lstat(path).st_mode) == 0o600
    assert SYNTHETIC_API_KEY.encode() not in path.read_bytes()
    path.chmod(0o644)
    with pytest.raises(ContractError, match="mode 0600"):
        OnlineSyncStateRepository(path, create=False)


def test_online_sync_audit_events_are_append_only(tmp_path, contract):
    profile = _profile(contract)
    clock = Clock()
    root = _owner_directory(tmp_path / "state")
    repository = OnlineSyncStateRepository(root / "state.sqlite3")
    _enqueue(repository, contract, profile, clock)

    with sqlite3.connect(repository.path) as connection, pytest.raises(
        sqlite3.IntegrityError, match="append-only"
    ):
        connection.execute("UPDATE online_sync_audit_events SET outcome='changed'")
    with sqlite3.connect(repository.path) as connection, pytest.raises(
        sqlite3.IntegrityError, match="append-only"
    ):
        connection.execute("DELETE FROM online_sync_audit_events")


def test_status_exposes_hashes_and_holds_not_raw_cursor_values(tmp_path, contract):
    clock = Clock()
    profile = _profile(contract)
    transport = FakeTransport(
        [_response("9.0.0"), _page([_material(1, "2026-07-18T07:00:00Z")]), _close()]
    )
    repository, _inbox, runner, _private_key, _public_key = _setup(
        tmp_path, contract, profile, transport, clock
    )
    _enqueue(repository, contract, profile, clock)
    runner.run_once()

    status = repository.status(profile_id=profile.profile_id)
    assert "cursor_value" not in status["acquisition_cursors"][0]
    assert status["acquisition_cursors"][0]["cursor_sha256"]
    assert status["production_cursor_present"] is False
    assert status["projection_present"] is False
    assert status["publication_eligible"] is False
