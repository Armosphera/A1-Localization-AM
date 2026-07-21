"""Production activation receipt and scheduler fail-closed regressions."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "connectors" / "a1_armsoft_mirror"
sys.path.insert(0, str(PACKAGE_ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from a1_armsoft_mirror import (  # noqa: E402
    ActivationEvidencePaths,
    MirrorContract,
    MirrorRepository,
    ReadOnlySqlExtractor,
    SqlSourceProfile,
    SyncEngine,
    certify_principal,
    generate_activation_keypair,
    issue_activation_receipt,
    load_activation_receipt,
    load_source_selection,
    prepare_activation_body,
    write_activation_receipt,
    write_principal_receipt,
)
from a1_armsoft_mirror.canonical import canonical_json  # noqa: E402
from a1_armsoft_mirror.errors import ContractError  # noqa: E402
from a1_armsoft_mirror.gate_evidence import PROFILE_GATE_CONTRACTS  # noqa: E402
from a1_armsoft_mirror.linux_certification import connector_tree_sha256  # noqa: E402
from a1_armsoft_mirror.principal import profile_binding_sha256  # noqa: E402
from a1_armsoft_mirror.release_tuple import (  # noqa: E402
    build_release_body,
    generate_release_keypair,
    issue_release_tuple,
)
from a1_armsoft_mirror.worker import enqueue_daily_from_env, worker_from_env  # noqa: E402
from armsoft_profile_admission_support import write_admitted_selection  # noqa: E402
from test_armsoft_source import FakeConnection, FakeCursor, physical_schema, profile  # noqa: E402

from scripts.armsoft_sync_activation import main as activation_main  # noqa: E402


def _write_owner_json(path: Path, payload: dict) -> Path:
    path.write_text(canonical_json(payload) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def _write_owner_bytes(path: Path, payload: bytes) -> Path:
    path.write_bytes(payload)
    path.chmod(0o600)
    return path


def _profile_gate(
    source_profile: SqlSourceProfile,
    *,
    gate: str,
    approved_at: dt.datetime,
    expires_at: dt.datetime,
) -> dict:
    contract = PROFILE_GATE_CONTRACTS[gate]
    return {
        "schema_version": 1,
        "gate": gate,
        "status": contract["status"],
        "production_approved": True,
        "approved_at": approved_at.isoformat().replace("+00:00", "Z"),
        "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
        "profile_binding_sha256": profile_binding_sha256(source_profile),
        "source_database_identity_sha256": source_profile.source_database_identity_sha256,
        "source_schema_sha256": source_profile.source_schema_sha256,
        "decision_evidence_sha256": "1" * 64 if gate == "ARMSOFT_SOURCE_RIGHTS" else "2" * 64,
        "authority_basis": "synthetic owner-authorized test fixture",
        "permitted_operations": contract["permitted_operations"],
        "prohibited_operations": contract["prohibited_operations"],
    }


def _activation_fixture(*, issued_at: dt.datetime | None = None, expires_at: dt.datetime | None = None):
    temporary = tempfile.TemporaryDirectory(prefix="a1-armsoft-activation-")
    root = Path(temporary.name)
    root.chmod(0o700)
    contract = MirrorContract.load()
    schema_rows = physical_schema(contract)
    source_profile = profile(contract, schema_rows)
    profile_path = _write_owner_json(
        root / "profile.json",
        {
            "profile_id": source_profile.profile_id,
            "source_company_code": source_profile.source_company_code,
            "source_product": source_profile.source_product,
            "source_version": source_profile.source_version,
            "source_database_identity_sha256": source_profile.source_database_identity_sha256,
            "source_schema_sha256": source_profile.source_schema_sha256,
            "allow_privileged_restore_lab": False,
            "approved_read_only": True,
            "network_exposed": False,
        },
    )
    repository = MirrorRepository(root / "mirror.sqlite3")
    extraction = ReadOnlySqlExtractor(
        lambda: FakeConnection(FakeCursor(contract, schema_rows=schema_rows)),
        contract=contract,
    ).extract(
        repository=repository,
        profile=source_profile,
        extraction_id="activation-full-baseline",
        extracted_at=dt.datetime(2026, 7, 15, tzinfo=dt.timezone.utc),
    )
    result = SyncEngine(repository, contract).sync(extraction)
    assert result.published
    principal_receipt = certify_principal(
        extractor=ReadOnlySqlExtractor(
            lambda: FakeConnection(FakeCursor(contract, schema_rows=schema_rows)),
            contract=contract,
        ),
        profile=source_profile,
        inspected_at=dt.datetime(2026, 7, 16, tzinfo=dt.timezone.utc),
    )
    principal_path = write_principal_receipt(root / "principal-receipt.json", principal_receipt)
    current = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    activation_issued = issued_at or current - dt.timedelta(minutes=1)
    selection_path, admission_request, admission_receipt = write_admitted_selection(
        root,
        profile_path=profile_path,
        profile_id=source_profile.profile_id,
        profile_generation=1,
        mode="database_mirror",
        source_product=source_profile.source_product,
        source_edition="Accountant 7 synthetic",
        source_version=source_profile.source_version,
        source_build="R18 SYNTHETIC",
        evaluated_at=activation_issued - dt.timedelta(minutes=2),
        selected_at=activation_issued - dt.timedelta(minutes=1),
        source_release_date=None,
        source_support_status="legacy_customer_exception",
        selection_id="synthetic-sql-selection",
    )
    source_selection = load_source_selection(selection_path, adapter_profile_path=profile_path)
    release_issued = min(current - dt.timedelta(minutes=2), activation_issued - dt.timedelta(minutes=1))
    release_expires = current + dt.timedelta(days=30)
    release_private_payload, release_public_payload = generate_release_keypair()
    release_private = _write_owner_bytes(root / "release-private.pem", release_private_payload)
    release_public = _write_owner_bytes(root / "release-public.pem", release_public_payload)
    release_body = build_release_body(
        profile=source_profile,
        distribution_root=ROOT,
        source_revision="a" * 40,
        odbc_driver_name="Synthetic ODBC Driver",
        odbc_driver_version="1.0-test",
        odbc_driver_package_sha256="5" * 64,
        odbc_driver_license_evidence_sha256="6" * 64,
        issued_at=release_issued,
        expires_at=release_expires,
        contract=contract,
    )
    release_receipt = issue_release_tuple(
        release_body,
        release_private.read_bytes(),
        profile=source_profile,
        distribution_root=ROOT,
        contract=contract,
        now=release_issued,
    )
    release_path = _write_owner_json(root / "signed-tuple.json", release_receipt)
    h2_manifest = json.loads((ROOT / "data/review/armsoft_trace_h2_manifest.json").read_text(encoding="utf-8"))
    h2_receipt = {
        "schema_version": 1,
        "gate": "ARMSOFT_TRACE_H2",
        "status": "PASS_H2_REVIEW",
        "scope": "a1_suite_armsoft_trace Armenian and Russian catalogs",
        "module": "a1_suite_armsoft_trace",
        "module_version": "19.0.0.1.0",
        "catalog_set_sha256": h2_manifest["catalog_set_sha256"],
        "item_set_sha256": h2_manifest["item_set_sha256"],
        "reviewed_csv_sha256": "3" * 64,
        "approved_items": h2_manifest["item_count"],
        "language_counts": h2_manifest["language_counts"],
        "automated_qa_status": "PASS_AUTOMATED_NOT_HUMAN",
        "human_reviewers": {
            "armenian": {
                "reviewer": "Synthetic Armenian Reviewer",
                "qualification": "synthetic native-language fixture",
                "review_date": activation_issued.date().isoformat(),
                "decision": "APPROVE_H2",
                "evidence": "synthetic-hy-review",
            },
            "russian": {
                "reviewer": "Synthetic Russian Reviewer",
                "qualification": "synthetic native-language fixture",
                "review_date": activation_issued.date().isoformat(),
                "decision": "APPROVE_H2",
                "evidence": "synthetic-ru-review",
            },
        },
        "production_translation_approved": True,
    }
    source_rights = _write_owner_json(
        root / "source-rights.json",
        _profile_gate(
            source_profile,
            gate="ARMSOFT_SOURCE_RIGHTS",
            approved_at=release_issued,
            expires_at=release_expires,
        ),
    )
    production_h5 = _write_owner_json(
        root / "production-h5.json",
        _profile_gate(
            source_profile,
            gate="H5_PRODUCTION_DATA",
            approved_at=release_issued,
            expires_at=release_expires,
        ),
    )
    native_receipt = {
        "schema_version": 1,
        "gate": "ARMSOFT_CUSTOMER_NATIVE_LINUX",
        "status": "PASS_CUSTOMER_NATIVE_LINUX",
        "certified_at": release_issued.isoformat().replace("+00:00", "Z"),
        "expires_at": release_expires.isoformat().replace("+00:00", "Z"),
        "profile_binding_sha256": profile_binding_sha256(source_profile),
        "source_database_identity_sha256": source_profile.source_database_identity_sha256,
        "source_schema_sha256": source_profile.source_schema_sha256,
        "mirror_contract_sha256": contract.digest,
        "connector_tree_sha256": connector_tree_sha256(PACKAGE_ROOT),
        "connector_release_tuple_sha256": hashlib.sha256(release_path.read_bytes()).hexdigest(),
        "principal_receipt_sha256": hashlib.sha256(principal_path.read_bytes()).hexdigest(),
        "platform": "linux/arm64",
        "driver_name": "Synthetic ODBC Driver",
        "driver_version": "1.0-test",
        "source_read_only_verified": True,
        "full_reconciliation_passed": True,
        "incremental_correction_passed": True,
        "retry_passed": True,
        "restart_passed": True,
        "backup_restore_passed": True,
        "endurance_passed": True,
        "network_publicly_exposed": False,
        "private_data_emitted": False,
        "production_customer_certified": True,
        "evidence_bundle_sha256": "4" * 64,
    }
    evidence = ActivationEvidencePaths(
        approved_source_rights=source_rights,
        production_h5=production_h5,
        read_only_principal=principal_path,
        native_linux_runtime=_write_owner_json(root / "native-linux.json", native_receipt),
        signed_connector_tuple=release_path,
        connector_release_public_key=release_public,
        armenian_russian_h2=_write_owner_json(root / "h2.json", h2_receipt),
        profile_admission_request=admission_request,
        profile_admission_receipt=admission_receipt,
        distribution_root=ROOT,
    )
    private_key, public_key = generate_activation_keypair(
        root / "activation-private.pem", root / "activation-public.pem"
    )
    now = current
    body = prepare_activation_body(
        profile=source_profile,
        selection=source_selection,
        repository=repository,
        evidence=evidence,
        issued_at=issued_at or now - dt.timedelta(minutes=1),
        expires_at=expires_at or now + dt.timedelta(days=1),
        contract=contract,
    )
    receipt_path = write_activation_receipt(
        root / "activation-receipt.json",
        issue_activation_receipt(
            body,
            private_key,
            profile=source_profile,
            selection=source_selection,
            contract=contract,
            now=dt.datetime.fromisoformat(body["issued_at"].replace("Z", "+00:00")),
        ),
    )
    secret_path = _write_owner_json(
        root / "odbc-secret.json",
        {
            "driver": "ODBC Driver 18 for SQL Server",
            "server": "127.0.0.1,1433",
            "database": "SyntheticArmsoft",
            "username": "synthetic_reader",
            "password": "synthetic-test-secret",
            "encrypt": True,
            "trust_server_certificate": False,
        },
    )
    environment = {
        "A1_ARMSOFT_PROFILE_FILE": str(profile_path),
        "A1_ARMSOFT_SOURCE_SELECTION_FILE": str(selection_path),
        "A1_ARMSOFT_ODBC_SECRET": str(secret_path),
        "A1_ARMSOFT_MIRROR_DB": str(repository.path),
        "A1_ARMSOFT_WORKER_ACTOR": "synthetic-owner",
        "A1_ARMSOFT_SCHEDULED_SYNC_APPROVED": "true",
        "A1_ARMSOFT_ACTIVATION_RECEIPT": str(receipt_path),
        "A1_ARMSOFT_ACTIVATION_PUBLIC_KEY": str(public_key),
        "A1_ARMSOFT_SOURCE_RIGHTS_EVIDENCE": str(evidence.approved_source_rights),
        "A1_ARMSOFT_PRODUCTION_H5_EVIDENCE": str(evidence.production_h5),
        "A1_ARMSOFT_PRINCIPAL_RECEIPT": str(evidence.read_only_principal),
        "A1_ARMSOFT_NATIVE_LINUX_EVIDENCE": str(evidence.native_linux_runtime),
        "A1_ARMSOFT_SIGNED_TUPLE_EVIDENCE": str(evidence.signed_connector_tuple),
        "A1_ARMSOFT_RELEASE_PUBLIC_KEY": str(evidence.connector_release_public_key),
        "A1_ARMSOFT_H2_EVIDENCE": str(evidence.armenian_russian_h2),
        "A1_ARMSOFT_PROFILE_ADMISSION_REQUEST": str(evidence.profile_admission_request),
        "A1_ARMSOFT_PROFILE_ADMISSION_RECEIPT": str(evidence.profile_admission_receipt),
        "A1_ARMSOFT_DISTRIBUTION_ROOT": str(evidence.distribution_root),
    }
    return (
        temporary,
        source_profile,
        source_selection,
        repository,
        evidence,
        public_key,
        receipt_path,
        environment,
    )


def test_signed_activation_allows_one_idempotent_daily_request():
    fixture = _activation_fixture()
    temporary, _profile, _selection, _repository, _evidence, _public_key, _receipt, environment = fixture
    try:
        first = enqueue_daily_from_env(environment)
        replay = enqueue_daily_from_env(environment)
        assert first["created"] is True
        assert replay["created"] is False
        assert replay["request_id"] == first["request_id"]
    finally:
        temporary.cleanup()


def test_activation_cli_validates_the_exact_installed_evidence(capsys):
    fixture = _activation_fixture()
    temporary, _profile, _selection, _repository, _evidence, _public_key, _receipt, environment = fixture
    try:
        arguments = [
            "validate",
            "--profile",
            environment["A1_ARMSOFT_PROFILE_FILE"],
            "--selection",
            environment["A1_ARMSOFT_SOURCE_SELECTION_FILE"],
            "--mirror",
            environment["A1_ARMSOFT_MIRROR_DB"],
            "--principal-receipt",
            environment["A1_ARMSOFT_PRINCIPAL_RECEIPT"],
            "--source-rights",
            environment["A1_ARMSOFT_SOURCE_RIGHTS_EVIDENCE"],
            "--production-h5",
            environment["A1_ARMSOFT_PRODUCTION_H5_EVIDENCE"],
            "--native-linux",
            environment["A1_ARMSOFT_NATIVE_LINUX_EVIDENCE"],
            "--signed-tuple",
            environment["A1_ARMSOFT_SIGNED_TUPLE_EVIDENCE"],
            "--release-public-key",
            environment["A1_ARMSOFT_RELEASE_PUBLIC_KEY"],
            "--h2",
            environment["A1_ARMSOFT_H2_EVIDENCE"],
            "--profile-admission-request",
            environment["A1_ARMSOFT_PROFILE_ADMISSION_REQUEST"],
            "--profile-admission-receipt",
            environment["A1_ARMSOFT_PROFILE_ADMISSION_RECEIPT"],
            "--distribution-root",
            environment["A1_ARMSOFT_DISTRIBUTION_ROOT"],
            "--receipt",
            environment["A1_ARMSOFT_ACTIVATION_RECEIPT"],
            "--public-key",
            environment["A1_ARMSOFT_ACTIVATION_PUBLIC_KEY"],
        ]
        assert activation_main(arguments) == 0
        assert "[armsoft-activation] PASS receipt_sha256=" in capsys.readouterr().out
    finally:
        temporary.cleanup()


def test_environment_worker_requires_activation_after_the_first_publication():
    fixture = _activation_fixture()
    temporary, source_profile, _selection, _repository, _evidence, _public_key, _receipt, environment = fixture
    try:
        worker = worker_from_env(environment)
        assert worker.profile == source_profile
        without_activation = {**environment, "A1_ARMSOFT_SCHEDULED_SYNC_APPROVED": "false"}
        with pytest.raises(ContractError, match="initial reconciliation is not owner-approved"):
            worker_from_env(without_activation)
        with pytest.raises(ContractError, match="scope is invalid"):
            worker_from_env(
                {
                    **without_activation,
                    "A1_ARMSOFT_INITIAL_RECONCILIATION_APPROVED": "true",
                }
            )
    finally:
        temporary.cleanup()


def test_one_time_initial_reconciliation_is_evidence_complete_and_prepublication_only():
    fixture = _activation_fixture()
    temporary, source_profile, _selection, _repository, _evidence, _public_key, _receipt, environment = fixture
    try:
        empty_repository = MirrorRepository(Path(temporary.name) / "initial-mirror.sqlite3")
        initial = {
            **environment,
            "A1_ARMSOFT_MIRROR_DB": str(empty_repository.path),
            "A1_ARMSOFT_SCHEDULED_SYNC_APPROVED": "false",
            "A1_ARMSOFT_INITIAL_RECONCILIATION_APPROVED": "true",
        }
        worker = worker_from_env(initial)
        assert worker.profile == source_profile
        missing_h5 = {**initial, "A1_ARMSOFT_PRODUCTION_H5_EVIDENCE": ""}
        with pytest.raises(ContractError, match="evidence is invalid"):
            worker_from_env(missing_h5)
        with sqlite3.connect(empty_repository.path) as connection:
            events = connection.execute(
                "SELECT outcome, reason_code FROM audit_events ORDER BY rowid"
            ).fetchall()
        assert events[-2:] == [
            ("allowed", None),
            ("denied", "INITIAL_RECONCILIATION_EVIDENCE_INVALID"),
        ]
    finally:
        temporary.cleanup()


def test_boolean_flag_without_activation_paths_cannot_enable_scheduling():
    fixture = _activation_fixture()
    temporary, _profile, _selection, _repository, _evidence, _public_key, _receipt, environment = fixture
    try:
        stripped = {
            key: value
            for key, value in environment.items()
            if not key.startswith("A1_ARMSOFT_ACTIVATION_")
            and not key.endswith("_EVIDENCE")
            and key != "A1_ARMSOFT_PRINCIPAL_RECEIPT"
        }
        with pytest.raises(ContractError, match="environment is incomplete"):
            enqueue_daily_from_env(stripped)
    finally:
        temporary.cleanup()


def test_changed_gate_evidence_is_denied_and_audited():
    fixture = _activation_fixture()
    temporary, _profile, _selection, repository, evidence, _public_key, _receipt, environment = fixture
    try:
        _write_owner_json(
            evidence.production_h5,
            {"gate": "production-h5", "decision": "REVOKED"},
        )
        with pytest.raises(ContractError, match="activation is invalid"):
            enqueue_daily_from_env(environment)
        with sqlite3.connect(repository.path) as connection:
            event = connection.execute(
                "SELECT outcome, reason_code FROM audit_events ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
        assert event == ("denied", "ACTIVATION_RECEIPT_INVALID")
    finally:
        temporary.cleanup()


def test_h2_review_after_activation_issuance_is_rejected():
    fixture = _activation_fixture()
    temporary, source_profile, source_selection, repository, evidence, public_key, receipt_path, _environment = fixture
    try:
        activation = json.loads(receipt_path.read_text(encoding="utf-8"))
        issued_at = dt.datetime.fromisoformat(activation["body"]["issued_at"].replace("Z", "+00:00"))
        h2 = json.loads(evidence.armenian_russian_h2.read_text(encoding="utf-8"))
        h2["human_reviewers"]["russian"]["review_date"] = (
            issued_at.date() + dt.timedelta(days=1)
        ).isoformat()
        _write_owner_json(evidence.armenian_russian_h2, h2)

        with pytest.raises(ContractError, match="review date is in the future"):
            load_activation_receipt(
                receipt_path,
                public_key_path=public_key,
                profile=source_profile,
                selection=source_selection,
                repository=repository,
                evidence=evidence,
                now=issued_at,
            )
    finally:
        temporary.cleanup()


def test_signature_tampering_and_wrong_public_key_fail_closed():
    fixture = _activation_fixture()
    temporary, source_profile, source_selection, repository, evidence, public_key, receipt_path, _environment = fixture
    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["body"]["baseline_gate_count"] += 1
        receipt_path.write_text(canonical_json(receipt) + "\n", encoding="utf-8")
        receipt_path.chmod(0o600)
        with pytest.raises(ContractError, match="signature is invalid"):
            load_activation_receipt(
                receipt_path,
                public_key_path=public_key,
                profile=source_profile,
                selection=source_selection,
                repository=repository,
                evidence=evidence,
            )
        wrong_private, wrong_public = generate_activation_keypair(
            Path(temporary.name) / "wrong-private.pem",
            Path(temporary.name) / "wrong-public.pem",
        )
        assert wrong_private.exists()
        with pytest.raises(ContractError, match="another public key|signature is invalid"):
            load_activation_receipt(
                receipt_path,
                public_key_path=wrong_public,
                profile=source_profile,
                selection=source_selection,
                repository=repository,
                evidence=evidence,
            )
    finally:
        temporary.cleanup()


def test_expired_receipt_is_rejected():
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    fixture = _activation_fixture(
        issued_at=now - dt.timedelta(days=3),
        expires_at=now - dt.timedelta(days=2),
    )
    temporary, source_profile, source_selection, repository, evidence, public_key, receipt_path, _environment = fixture
    try:
        with pytest.raises(ContractError, match="validity window"):
            load_activation_receipt(
                receipt_path,
                public_key_path=public_key,
                profile=source_profile,
                selection=source_selection,
                repository=repository,
                evidence=evidence,
            )
    finally:
        temporary.cleanup()


def test_failed_latest_run_blocks_a_previously_valid_activation():
    fixture = _activation_fixture()
    temporary, source_profile, source_selection, repository, evidence, public_key, receipt_path, _environment = fixture
    try:
        contract = MirrorContract.load()
        schema_rows = physical_schema(contract)
        later = ReadOnlySqlExtractor(
            lambda: FakeConnection(
                FakeCursor(
                    contract,
                    schema_rows=schema_rows,
                    database_rowversion=bytes.fromhex("0000000000000030"),
                )
            ),
            contract=contract,
        ).extract(
            repository=repository,
            profile=source_profile,
            extraction_id="activation-later-failed",
            extracted_at=dt.datetime(2026, 7, 16, tzinfo=dt.timezone.utc),
        )
        failed_run = repository.create_run(later)
        repository.finish_failed(
            failed_run,
            state="failed",
            code="SYNTHETIC_FAILURE",
            message="synthetic failure before publication",
        )
        with pytest.raises(ContractError, match="current reconciled publication"):
            load_activation_receipt(
                receipt_path,
                public_key_path=public_key,
                profile=source_profile,
                selection=source_selection,
                repository=repository,
                evidence=evidence,
            )
    finally:
        temporary.cleanup()


def test_restore_lab_profile_and_duplicate_gate_evidence_cannot_be_activated():
    fixture = _activation_fixture()
    temporary, source_profile, source_selection, repository, evidence, _public_key, _receipt, _environment = fixture
    try:
        privileged = type(source_profile)(
            **{**source_profile.__dict__, "allow_privileged_restore_lab": True}
        )
        now = dt.datetime.now(dt.timezone.utc)
        with pytest.raises(ContractError, match="restore-lab"):
            prepare_activation_body(
                profile=privileged,
                selection=source_selection,
                repository=repository,
                evidence=evidence,
                issued_at=now,
                expires_at=now + dt.timedelta(days=1),
            )
        evidence.native_linux_runtime.write_bytes(evidence.production_h5.read_bytes())
        evidence.native_linux_runtime.chmod(0o600)
        with pytest.raises(ContractError, match="native-Linux evidence shape"):
            prepare_activation_body(
                profile=source_profile,
                selection=source_selection,
                repository=repository,
                evidence=evidence,
                issued_at=now,
                expires_at=now + dt.timedelta(days=1),
            )
    finally:
        temporary.cleanup()


def test_activation_rejects_selection_or_admission_substitution():
    fixture = _activation_fixture()
    temporary, source_profile, source_selection, repository, evidence, public_key, receipt_path, environment = fixture
    try:
        selection_value = json.loads(Path(environment["A1_ARMSOFT_SOURCE_SELECTION_FILE"]).read_text())
        selection_value["selection_id"] = "synthetic-sql-selection-replacement"
        replacement_path = _write_owner_json(Path(temporary.name) / "replacement-selection.json", selection_value)
        replacement = load_source_selection(
            replacement_path,
            adapter_profile_path=Path(environment["A1_ARMSOFT_PROFILE_FILE"]),
        )
        with pytest.raises(ContractError, match="identity is invalid"):
            load_activation_receipt(
                receipt_path,
                public_key_path=public_key,
                profile=source_profile,
                selection=replacement,
                repository=repository,
                evidence=evidence,
            )

        admission = json.loads(evidence.profile_admission_receipt.read_text())
        admission["production_enabled"] = True
        _write_owner_json(evidence.profile_admission_receipt, admission)
        with pytest.raises(ContractError, match="does not match"):
            load_activation_receipt(
                receipt_path,
                public_key_path=public_key,
                profile=source_profile,
                selection=source_selection,
                repository=repository,
                evidence=evidence,
            )
    finally:
        temporary.cleanup()


def test_activation_cannot_outlive_profile_admission():
    fixture = _activation_fixture()
    temporary, source_profile, source_selection, repository, evidence, _public, _receipt, _environment = fixture
    try:
        now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        with pytest.raises(ContractError, match="outlives profile admission evidence"):
            prepare_activation_body(
                profile=source_profile,
                selection=source_selection,
                repository=repository,
                evidence=evidence,
                issued_at=now,
                expires_at=now + dt.timedelta(days=32),
            )
    finally:
        temporary.cleanup()
