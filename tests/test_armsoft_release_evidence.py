"""Signed release tuple and semantic production-gate evidence regressions."""

from __future__ import annotations

import datetime as dt
import hashlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "connectors/a1_armsoft_mirror"
sys.path.insert(0, str(PACKAGE_ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from a1_armsoft_mirror import MirrorContract  # noqa: E402
from a1_armsoft_mirror.canonical import canonical_json  # noqa: E402
from a1_armsoft_mirror.errors import ContractError  # noqa: E402
from a1_armsoft_mirror.gate_evidence import (  # noqa: E402
    PROFILE_GATE_CONTRACTS,
    parse_canonical_evidence,
    validate_native_linux_receipt,
    validate_profile_gate_receipt,
)
from a1_armsoft_mirror.linux_certification import connector_tree_sha256  # noqa: E402
from a1_armsoft_mirror.principal import profile_binding_sha256  # noqa: E402
from a1_armsoft_mirror.release_tuple import (  # noqa: E402
    build_release_body,
    distribution_manifest,
    generate_release_keypair,
    issue_release_tuple,
    load_release_tuple_bytes,
    tuple_sha256,
)
from test_armsoft_source import physical_schema, profile  # noqa: E402

from scripts.armsoft_gate_evidence import _read_owner as gate_read_owner  # noqa: E402
from scripts.armsoft_gate_evidence import main as gate_main  # noqa: E402
from scripts.armsoft_release_tuple import _read_owner as release_read_owner  # noqa: E402
from scripts.armsoft_release_tuple import main as release_main  # noqa: E402


def _profile():
    contract = MirrorContract.load()
    return contract, profile(contract, physical_schema(contract))


def test_signed_release_tuple_binds_profile_catalogs_and_exact_runtime_tree():
    contract, source_profile = _profile()
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    private_key, public_key = generate_release_keypair()
    body = build_release_body(
        profile=source_profile,
        distribution_root=ROOT,
        source_revision="b" * 40,
        odbc_driver_name="Synthetic ODBC Driver",
        odbc_driver_version="1.0-test",
        odbc_driver_package_sha256="1" * 64,
        odbc_driver_license_evidence_sha256="2" * 64,
        issued_at=now,
        expires_at=now + dt.timedelta(days=30),
        contract=contract,
    )
    receipt = issue_release_tuple(
        body,
        private_key,
        profile=source_profile,
        distribution_root=ROOT,
        contract=contract,
        now=now,
    )

    loaded = load_release_tuple_bytes(
        (canonical_json(receipt) + "\n").encode("utf-8"),
        public_key_payload=public_key,
        profile=source_profile,
        distribution_root=ROOT,
        contract=contract,
        now=now,
    )

    assert loaded == receipt
    assert body["distribution_file_count"] == len(distribution_manifest(ROOT))
    assert body["production_release_approved"] is True
    assert len(tuple_sha256(receipt)) == 64


def test_release_tuple_rejects_manifest_or_signature_tampering():
    contract, source_profile = _profile()
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    private_key, public_key = generate_release_keypair()
    body = build_release_body(
        profile=source_profile,
        distribution_root=ROOT,
        source_revision="c" * 40,
        odbc_driver_name="Synthetic ODBC Driver",
        odbc_driver_version="1.0-test",
        odbc_driver_package_sha256="1" * 64,
        odbc_driver_license_evidence_sha256="2" * 64,
        issued_at=now,
        expires_at=now + dt.timedelta(days=30),
        contract=contract,
    )
    receipt = issue_release_tuple(
        body,
        private_key,
        profile=source_profile,
        distribution_root=ROOT,
        contract=contract,
        now=now,
    )
    receipt["body"]["distribution_manifest_sha256"] = "0" * 64

    with pytest.raises(ContractError, match="release tuple identity"):
        load_release_tuple_bytes(
            (canonical_json(receipt) + "\n").encode("utf-8"),
            public_key_payload=public_key,
            profile=source_profile,
            distribution_root=ROOT,
            contract=contract,
            now=now,
        )


def test_release_tuple_rejects_a_symlinked_distribution_root(tmp_path: Path):
    linked_root = tmp_path / "linked-distribution"
    linked_root.symlink_to(ROOT, target_is_directory=True)

    with pytest.raises(ContractError, match="distribution root is invalid or symbolic"):
        distribution_manifest(linked_root)


@pytest.mark.parametrize("reader", [release_read_owner, gate_read_owner])
def test_owner_evidence_readers_handle_short_reads(tmp_path: Path, monkeypatch, reader):
    payload = b"owner-evidence-" * 100
    evidence = tmp_path / "evidence.json"
    evidence.write_bytes(payload)
    evidence.chmod(0o600)
    real_read = __import__("os").read

    def short_read(descriptor: int, maximum: int) -> bytes:
        return real_read(descriptor, min(maximum, 7))

    monkeypatch.setattr("os.read", short_read)

    assert reader(evidence, label="test evidence") == payload


def _profile_gate(source_profile, gate: str, now: dt.datetime) -> dict:
    expected = PROFILE_GATE_CONTRACTS[gate]
    return {
        "schema_version": 1,
        "gate": gate,
        "status": expected["status"],
        "production_approved": True,
        "approved_at": now.isoformat().replace("+00:00", "Z"),
        "expires_at": (now + dt.timedelta(days=30)).isoformat().replace("+00:00", "Z"),
        "profile_binding_sha256": profile_binding_sha256(source_profile),
        "source_database_identity_sha256": source_profile.source_database_identity_sha256,
        "source_schema_sha256": source_profile.source_schema_sha256,
        "decision_evidence_sha256": "d" * 64,
        "authority_basis": "synthetic owner authorization fixture",
        "permitted_operations": expected["permitted_operations"],
        "prohibited_operations": expected["prohibited_operations"],
    }


@pytest.mark.parametrize("gate", ["ARMSOFT_SOURCE_RIGHTS", "H5_PRODUCTION_DATA"])
def test_profile_gate_receipts_are_canonical_and_profile_bound(gate: str):
    _contract, source_profile = _profile()
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    receipt = _profile_gate(source_profile, gate, now)
    payload = (canonical_json(receipt) + "\n").encode("utf-8")

    parsed = parse_canonical_evidence(payload, label=gate)
    validate_profile_gate_receipt(parsed, gate=gate, profile=source_profile, now=now)

    parsed["production_approved"] = False
    with pytest.raises(ContractError, match="evidence identity"):
        validate_profile_gate_receipt(parsed, gate=gate, profile=source_profile, now=now)


def test_engineering_linux_matrix_is_rejected_as_production_evidence():
    contract, source_profile = _profile()
    engineering_only = {
        "schema_version": 1,
        "status": "PASS_NATIVE_LINUX_MATRIX",
        "production_customer_certified": False,
    }

    with pytest.raises(ContractError, match="evidence shape"):
        validate_native_linux_receipt(
            engineering_only,
            profile=source_profile,
            contract=contract,
            connector_tree_sha256="1" * 64,
            release_tuple_sha256="2" * 64,
            release_body={"odbc_driver_name": "Synthetic", "odbc_driver_version": "1"},
            principal_receipt_sha256="3" * 64,
        )


def test_customer_linux_receipt_requires_every_live_production_control():
    contract, source_profile = _profile()
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    tree_sha256 = connector_tree_sha256(PACKAGE_ROOT)
    release_sha256 = hashlib.sha256(b"synthetic-release").hexdigest()
    principal_sha256 = hashlib.sha256(b"synthetic-principal").hexdigest()
    receipt = {
        "schema_version": 1,
        "gate": "ARMSOFT_CUSTOMER_NATIVE_LINUX",
        "status": "PASS_CUSTOMER_NATIVE_LINUX",
        "certified_at": now.isoformat().replace("+00:00", "Z"),
        "expires_at": (now + dt.timedelta(days=30)).isoformat().replace("+00:00", "Z"),
        "profile_binding_sha256": profile_binding_sha256(source_profile),
        "source_database_identity_sha256": source_profile.source_database_identity_sha256,
        "source_schema_sha256": source_profile.source_schema_sha256,
        "mirror_contract_sha256": contract.digest,
        "connector_tree_sha256": tree_sha256,
        "connector_release_tuple_sha256": release_sha256,
        "principal_receipt_sha256": principal_sha256,
        "platform": "linux/amd64",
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
        "evidence_bundle_sha256": "e" * 64,
    }

    validate_native_linux_receipt(
        receipt,
        profile=source_profile,
        contract=contract,
        connector_tree_sha256=tree_sha256,
        release_tuple_sha256=release_sha256,
        release_body={"odbc_driver_name": "Synthetic ODBC Driver", "odbc_driver_version": "1.0-test"},
        principal_receipt_sha256=principal_sha256,
        now=now,
    )

    receipt["retry_passed"] = False
    with pytest.raises(ContractError, match="evidence identity"):
        validate_native_linux_receipt(
            receipt,
            profile=source_profile,
            contract=contract,
            connector_tree_sha256=tree_sha256,
            release_tuple_sha256=release_sha256,
            release_body={"odbc_driver_name": "Synthetic ODBC Driver", "odbc_driver_version": "1.0-test"},
            principal_receipt_sha256=principal_sha256,
            now=now,
        )

    receipt["retry_passed"] = True
    receipt["driver_version"] = "2.0-unapproved"
    with pytest.raises(ContractError, match="evidence identity"):
        validate_native_linux_receipt(
            receipt,
            profile=source_profile,
            contract=contract,
            connector_tree_sha256=tree_sha256,
            release_tuple_sha256=release_sha256,
            release_body={"odbc_driver_name": "Synthetic ODBC Driver", "odbc_driver_version": "1.0-test"},
            principal_receipt_sha256=principal_sha256,
            now=now,
        )


def test_release_and_profile_gate_clis_are_explicit_and_round_trip(tmp_path: Path):
    contract, source_profile = _profile()
    del contract
    tmp_path.chmod(0o700)
    profile_path = tmp_path / "profile.json"
    profile_path.write_text(canonical_json(source_profile.__dict__) + "\n", encoding="utf-8")
    profile_path.chmod(0o600)
    private_key = tmp_path / "release-private.pem"
    public_key = tmp_path / "release-public.pem"
    release_path = tmp_path / "release-tuple.json"
    license_evidence = tmp_path / "driver-license.json"
    license_evidence.write_text('{"fixture":"synthetic-driver-license"}\n', encoding="utf-8")
    license_evidence.chmod(0o600)
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    issued = now.isoformat().replace("+00:00", "Z")
    expires = (now + dt.timedelta(days=30)).isoformat().replace("+00:00", "Z")

    assert release_main(
        ["keygen", "--private-key", str(private_key), "--public-key", str(public_key)]
    ) == 0
    issue_arguments = [
        "issue",
        "--profile",
        str(profile_path),
        "--private-key",
        str(private_key),
        "--output",
        str(release_path),
        "--distribution-root",
        str(ROOT),
        "--source-revision",
        "f" * 40,
        "--odbc-driver-name",
        "Synthetic ODBC Driver",
        "--odbc-driver-version",
        "1.0-test",
        "--odbc-driver-package-sha256",
        "7" * 64,
        "--odbc-driver-license-evidence",
        str(license_evidence),
        "--issued-at",
        issued,
        "--expires-at",
        expires,
    ]
    assert release_main(issue_arguments) == 2
    assert release_main([*issue_arguments, "--approve-production-release"]) == 0
    assert release_main(
        [
            "validate",
            "--profile",
            str(profile_path),
            "--tuple",
            str(release_path),
            "--public-key",
            str(public_key),
            "--distribution-root",
            str(ROOT),
        ]
    ) == 0

    decision = tmp_path / "rights-decision.json"
    decision.write_text('{"fixture":"synthetic-rights-decision"}\n', encoding="utf-8")
    decision.chmod(0o600)
    gate_output = tmp_path / "source-rights.json"
    gate_arguments = [
        "issue-profile-gate",
        "--gate",
        "ARMSOFT_SOURCE_RIGHTS",
        "--profile",
        str(profile_path),
        "--decision-evidence",
        str(decision),
        "--authority-basis",
        "synthetic owner authorization fixture",
        "--approved-at",
        issued,
        "--expires-at",
        expires,
        "--output",
        str(gate_output),
    ]
    assert gate_main(gate_arguments) == 2
    assert gate_main([*gate_arguments, "--approve-production-gate"]) == 0
    assert gate_output.stat().st_mode & 0o777 == 0o600
