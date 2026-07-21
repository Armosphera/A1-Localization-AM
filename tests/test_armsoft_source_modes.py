from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "connectors/a1_armsoft_mirror"))

from a1_armsoft_mirror import MirrorRepository, SqlSourceProfile, SyncWorker  # noqa: E402
from a1_armsoft_mirror.errors import ContractError  # noqa: E402
from a1_armsoft_mirror.source_modes import (  # noqa: E402
    DATABASE_MIRROR,
    ONLINE_API,
    SOURCE_SELECTION_ENV,
    require_admitted_source_selection,
    require_mirror_worker_selection,
    resolve_source_selection,
    source_mode_status,
    source_selection_binding,
)
from armsoft_profile_admission_support import write_admitted_selection  # noqa: E402

from scripts.validate_armsoft_source_modes import REGISTRY, validate  # noqa: E402


def _write_owner_file(path: Path, payload: bytes) -> Path:
    path.write_bytes(payload)
    path.chmod(0o600)
    return path


def _selection_payload(profile_path: Path, *, mode: str = DATABASE_MIRROR) -> dict:
    adapters = {
        "database_mirror": ("armsoft_sql_odbc_v1", "A1_ARMSOFT_ODBC_SECRET"),
        "file_import": ("a1_armsoft_file_intake_v1", "none"),
        "online_api": ("armsoft_accountant9_rest_v1", "A1_ARMSOFT_API_KEY_SECRET"),
        "hybrid": ("armsoft_hybrid_control_v1", "A1_ARMSOFT_HYBRID_SECRET_SET"),
    }
    adapter_id, credential_reference = adapters[mode]
    return {
        "schema_version": 1,
        "selection_id": "synthetic-selection-v1",
        "profile_id": "synthetic-profile",
        "profile_generation": 1,
        "mode": mode,
        "adapter_id": adapter_id,
        "source_profile_sha256": hashlib.sha256(profile_path.read_bytes()).hexdigest(),
        "selected_at": "2026-07-17T00:00:00Z",
        "selected_by": "customer_owner",
        "credential_reference": credential_reference,
        "approved_read_only": True,
        "network_exposed": False,
        "automatic_failover": False,
        "source_writes": False,
        "native_odoo_accounting_writes": False,
    }


def _write_selection(path: Path, payload: dict) -> Path:
    return _write_owner_file(
        path,
        (json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n").encode(),
    )


def test_owner_accepted_armsoft_source_modes_are_valid():
    assert validate() == []


def test_armsoft_source_mode_gate_rejects_write_or_silent_failover(tmp_path):
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    registry["modes"]["online_api"]["armsoft_writes"] = True
    registry["selection_policy"]["automatic_mode_switch"] = True
    candidate = tmp_path / "source-modes.json"
    candidate.write_text(json.dumps(registry), encoding="utf-8")

    problems = validate(candidate)

    assert "Armsoft writes are enabled for source mode: online_api" in problems
    assert "Armsoft source-mode selection control drifted: automatic_mode_switch" in problems


def test_armsoft_source_mode_gate_rejects_profile_admission_bypass(tmp_path):
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    registry["selection_policy"]["exact_profile_admission_required_for_new_profiles"] = False
    registry["global_invariants"]["profile_admission_enables_production"] = True
    registry["profile_admission"]["production_enabled"] = True
    candidate = tmp_path / "source-modes.json"
    candidate.write_text(json.dumps(registry), encoding="utf-8")

    problems = validate(candidate)

    assert (
        "Armsoft source-mode selection control drifted: "
        "exact_profile_admission_required_for_new_profiles"
    ) in problems
    assert "Armsoft source-mode invariant must remain disabled: profile_admission_enables_production" in problems
    assert "Armsoft profile admission governance drifted: production_enabled" in problems


def test_accountant7_deprecation_and_accountant9_user_binding_are_explicit():
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    adapters = registry["modes"]["online_api"]["adapters"]

    assert adapters["accountant7_soap"]["deprecated_since"] == "2026-01-01"
    assert adapters["accountant7_soap"]["status"] == "blocked_for_new_production_activation"
    assert adapters["accountant9_rest_v1"]["authentication"] == (
        "api_key_created_by_admin_and_bound_to_dedicated_user"
    )


def test_legacy_worker_configuration_resolves_to_database_mirror(tmp_path):
    profile_path = _write_owner_file(tmp_path / "profile.json", b'{"synthetic":true}\n')

    selection = resolve_source_selection(
        {},
        profile_id="synthetic-profile",
        adapter_profile_path=profile_path,
    )

    assert selection.mode == DATABASE_MIRROR
    assert selection.adapter_id == "armsoft_sql_odbc_v1"
    assert selection.configuration_origin == "legacy_inferred_database_mirror"
    require_mirror_worker_selection(selection)


def test_explicit_database_selection_is_hash_bound_and_secret_free(tmp_path):
    profile_path = _write_owner_file(tmp_path / "profile.json", b'{"synthetic":true}\n')
    selection_path = _write_selection(
        tmp_path / "selection.json",
        _selection_payload(profile_path),
    )

    selection = resolve_source_selection(
        {SOURCE_SELECTION_ENV: str(selection_path)},
        profile_id="synthetic-profile",
        adapter_profile_path=profile_path,
    )

    assert selection.mode == DATABASE_MIRROR
    assert selection.profile_generation == 1
    assert selection.selected_by == "customer_owner"
    assert selection.credential_reference == "A1_ARMSOFT_ODBC_SECRET"
    assert "password" not in selection.__dict__
    assert "api_key" not in selection.__dict__


def test_legacy_v1_selection_cannot_cross_a_signed_activation_boundary(tmp_path):
    profile_path = _write_owner_file(tmp_path / "profile.json", b'{"synthetic":true}\n')
    selection_path = _write_selection(tmp_path / "selection.json", _selection_payload(profile_path))
    selection = resolve_source_selection(
        {SOURCE_SELECTION_ENV: str(selection_path)},
        profile_id="synthetic-profile",
        adapter_profile_path=profile_path,
    )

    with pytest.raises(ContractError, match="explicit admission-bound"):
        require_admitted_source_selection(selection)


def test_v2_selection_binds_exact_profile_admission_without_credentials(tmp_path):
    profile_path = _write_owner_file(tmp_path / "profile.json", b'{"synthetic":true}\n')
    selection_path, _request_path, _receipt_path = write_admitted_selection(
        tmp_path,
        profile_path=profile_path,
        profile_id="synthetic-profile",
        profile_generation=1,
        mode=DATABASE_MIRROR,
        source_product="Armenian Software Accountant",
        source_edition="Accountant 7 synthetic",
        source_version="7.3.33",
        source_build="R18 SYNTHETIC",
        evaluated_at=dt.datetime(2026, 7, 22, 7, 59, tzinfo=dt.timezone.utc),
        selected_at=dt.datetime(2026, 7, 22, 8, 0, tzinfo=dt.timezone.utc),
        source_release_date=None,
        source_support_status="legacy_customer_exception",
    )
    selection = resolve_source_selection(
        {SOURCE_SELECTION_ENV: str(selection_path)},
        profile_id="synthetic-profile",
        adapter_profile_path=profile_path,
    )

    require_admitted_source_selection(selection)
    binding = source_selection_binding(selection)
    assert binding["schema_version"] == 2
    assert binding["selection_sha256"] == hashlib.sha256(selection_path.read_bytes()).hexdigest()
    assert all("password" not in key and "api_key" not in key for key in binding)


@pytest.mark.parametrize(
    ("field", "unsafe_value"),
    [
        ("approved_read_only", False),
        ("automatic_failover", True),
        ("native_odoo_accounting_writes", True),
        ("network_exposed", True),
        ("source_writes", True),
    ],
)
def test_explicit_selection_rejects_unsafe_controls(tmp_path, field, unsafe_value):
    profile_path = _write_owner_file(tmp_path / "profile.json", b'{"synthetic":true}\n')
    payload = _selection_payload(profile_path)
    payload[field] = unsafe_value
    selection_path = _write_selection(tmp_path / "selection.json", payload)

    with pytest.raises(ContractError, match="safety control drifted"):
        resolve_source_selection(
            {SOURCE_SELECTION_ENV: str(selection_path)},
            profile_id="synthetic-profile",
            adapter_profile_path=profile_path,
        )


def test_explicit_selection_rejects_profile_change_after_owner_choice(tmp_path):
    profile_path = _write_owner_file(tmp_path / "profile.json", b'{"generation":1}\n')
    selection_path = _write_selection(
        tmp_path / "selection.json",
        _selection_payload(profile_path),
    )
    profile_path.write_bytes(b'{"generation":2}\n')

    with pytest.raises(ContractError, match="not bound to the exact adapter profile"):
        resolve_source_selection(
            {SOURCE_SELECTION_ENV: str(selection_path)},
            profile_id="synthetic-profile",
            adapter_profile_path=profile_path,
        )


def test_online_selection_is_explicit_but_cannot_run_in_sql_worker(tmp_path):
    profile_path = _write_owner_file(tmp_path / "profile.json", b'{"synthetic":true}\n')
    selection_path = _write_selection(
        tmp_path / "selection.json",
        _selection_payload(profile_path, mode=ONLINE_API),
    )
    selection = resolve_source_selection(
        {SOURCE_SELECTION_ENV: str(selection_path)},
        profile_id="synthetic-profile",
        adapter_profile_path=profile_path,
    )

    with pytest.raises(
        ContractError,
        match="CUSTOMER_SIGNED_ACQUISITION_AND_PRODUCTION_PROJECTION_REQUIRED",
    ):
        require_mirror_worker_selection(selection)

    profile = SqlSourceProfile(
        profile_id="synthetic-profile",
        source_company_code="SYNTHETIC-COMPANY",
        source_product="Armsoft synthetic source",
        source_version="SYNTHETIC-7.3.33",
        source_database_identity_sha256="a" * 64,
        source_schema_sha256="b" * 64,
    )
    repository = MirrorRepository(tmp_path / "mirror.sqlite3")

    class NeverCalledExtractor:
        def extract(self, **_kwargs):
            raise AssertionError("unsupported mode must be rejected before extraction")

    with pytest.raises(
        ContractError,
        match="CUSTOMER_SIGNED_ACQUISITION_AND_PRODUCTION_PROJECTION_REQUIRED",
    ):
        SyncWorker(
            repository=repository,
            profile=profile,
            extractor=NeverCalledExtractor(),
            source_selection=selection,
            actor="synthetic-owner",
        )


def test_source_mode_status_exposes_reasons_without_claiming_production_readiness():
    status = source_mode_status()
    modes = {item["mode"]: item for item in status["modes"]}

    assert status["automatic_mode_switch"] is False
    assert status["mode_change_requires_new_profile"] is True
    assert status["mode_change_requires_full_reconciliation"] is True
    assert status["profile_admission_required_for_new_profiles"] is True
    assert status["rolling_recent_version_window_years"] == 2
    assert status["legacy_online_and_hybrid_admission"] is False
    assert status["profile_admission_enables_production"] is False
    assert {mode for mode, item in modes.items() if item["mirror_worker_supported"]} == {
        DATABASE_MIRROR
    }
    assert modes[ONLINE_API]["implementation_status"] == "implemented_signed_acquisition_candidate"
    assert modes[ONLINE_API]["unavailable_reason"] == (
        "CUSTOMER_SIGNED_ACQUISITION_AND_PRODUCTION_PROJECTION_REQUIRED"
    )
    assert all(item["production_enabled_by_default"] is False for item in modes.values())


def test_sync_worker_accepts_an_injected_source_adapter_without_an_odbc_factory(tmp_path):
    profile = SqlSourceProfile(
        profile_id="synthetic-profile",
        source_company_code="SYNTHETIC-COMPANY",
        source_product="Armsoft synthetic source",
        source_version="SYNTHETIC-7.3.33",
        source_database_identity_sha256="a" * 64,
        source_schema_sha256="b" * 64,
    )
    repository = MirrorRepository(tmp_path / "mirror.sqlite3")

    class NeverCalledExtractor:
        def extract(self, **_kwargs):
            raise AssertionError("idle worker must not call its source adapter")

    worker = SyncWorker(
        repository=repository,
        profile=profile,
        extractor=NeverCalledExtractor(),
        actor="synthetic-owner",
    )

    assert worker.run_once() == {"state": "idle", "profile_id": "synthetic-profile"}
    with pytest.raises(ContractError, match="exactly one source extractor"):
        SyncWorker(
            repository=repository,
            profile=profile,
            extractor=NeverCalledExtractor(),
            connection_factory=lambda: None,
            actor="synthetic-owner",
        )
