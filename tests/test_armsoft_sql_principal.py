"""Least-privilege Armsoft SQL provisioning and evidence regressions."""

from __future__ import annotations

import datetime as dt
import json
import os
import stat
import sys
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "connectors" / "a1_armsoft_mirror"
sys.path.insert(0, str(PACKAGE_ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from a1_armsoft_mirror import (  # noqa: E402
    MirrorContract,
    ReadOnlySqlExtractor,
    certify_principal,
    load_principal_receipt,
    render_provisioning_sql,
    validate_principal_receipt,
    validate_provisioning_sql,
    write_principal_receipt,
    write_provisioning_sql,
)
from a1_armsoft_mirror.errors import ContractError, SourceError  # noqa: E402
from test_armsoft_source import (  # noqa: E402
    FakeConnection,
    FakeCursor,
    physical_schema,
    profile,
)


def test_provisioning_script_is_deterministic_exact_scope_and_credential_free():
    contract = MirrorContract.load()
    first = render_provisioning_sql("a1_armsoft_reader", contract)
    second = render_provisioning_sql("a1_armsoft_reader", contract)

    assert first == second
    validate_provisioning_sql(first, "a1_armsoft_reader", contract)
    assert first.count("GRANT SELECT ON OBJECT::") == 18
    assert first.count("REVOKE SELECT, INSERT, UPDATE, DELETE, ALTER, CONTROL ON OBJECT::") == 84
    assert "CREATE LOGIN" not in first
    assert "CREATE USER" not in first
    assert "PASSWORD" not in first
    assert "db_datareader" not in first
    assert "sys.database_role_members" in first
    tampered = first.replace("TO [a1_armsoft_reader];", "TO [another_reader];", 1)
    with pytest.raises(ContractError, match="table scope|database scope"):
        validate_provisioning_sql(tampered, "a1_armsoft_reader", contract)
    windows_principal = render_provisioning_sql("ACME\\A1 Reader", contract)
    validate_provisioning_sql(windows_principal, "ACME\\A1 Reader", contract)


@pytest.mark.parametrize(
    "principal",
    ("reader]; DROP TABLE DOCUMENTS;--", "reader'quoted", "reader;name", "", "a" * 129),
)
def test_provisioning_script_rejects_ambiguous_or_injectable_principal_names(principal):
    with pytest.raises(ContractError, match="principal name"):
        render_provisioning_sql(principal)


def test_principal_certification_uses_runtime_probes_and_emits_no_values():
    contract = MirrorContract.load()
    schema_rows = physical_schema(contract)
    source_profile = profile(contract, schema_rows)
    connection = FakeConnection(
        FakeCursor(contract, schema_rows=schema_rows, extra_tables=("FUTURETABLE",))
    )
    receipt = certify_principal(
        extractor=ReadOnlySqlExtractor(lambda: connection, contract=contract),
        profile=source_profile,
        inspected_at=dt.datetime(2026, 7, 16, 8, 0, tzinfo=dt.timezone.utc),
    )

    assert receipt["status"] == "PASS_READ_ONLY_PRINCIPAL"
    assert receipt["read_only_principal_certified"] is True
    assert receipt["production_certified"] is False
    assert receipt["physical_table_count"] == 85
    assert receipt["unknown_physical_table_count"] == 1
    assert receipt["principal_identity_sha256"] == "b" * 64
    assert receipt["private_data_emitted"] is False
    assert receipt["financial_values_emitted"] is False
    assert source_profile.profile_id not in json.dumps(receipt)
    assert source_profile.source_company_code not in json.dumps(receipt)
    assert connection.rollback_count == 1 and connection.closed


def test_principal_certification_rejects_unknown_table_select_and_restore_lab():
    contract = MirrorContract.load()
    schema_rows = physical_schema(contract)
    source_profile = profile(contract, schema_rows)
    connection = FakeConnection(
        FakeCursor(
            contract,
            schema_rows=schema_rows,
            extra_tables=("FUTURETABLE",),
            table_select_overrides={"FUTURETABLE": 1},
        )
    )
    with pytest.raises(SourceError, match="non-imported source table"):
        certify_principal(
            extractor=ReadOnlySqlExtractor(lambda: connection, contract=contract),
            profile=source_profile,
        )
    privileged = type(source_profile)(
        **{**source_profile.__dict__, "allow_privileged_restore_lab": True}
    )
    with pytest.raises(ContractError, match="restore-lab"):
        certify_principal(
            extractor=ReadOnlySqlExtractor(lambda: connection, contract=contract),
            profile=privileged,
        )


def test_owner_only_outputs_are_new_canonical_and_tamper_denying():
    contract = MirrorContract.load()
    schema_rows = physical_schema(contract)
    source_profile = profile(contract, schema_rows)
    connection = FakeConnection(FakeCursor(contract, schema_rows=schema_rows))
    receipt = certify_principal(
        extractor=ReadOnlySqlExtractor(lambda: connection, contract=contract),
        profile=source_profile,
    )
    with tempfile.TemporaryDirectory(prefix="a1-principal-") as temporary:
        root = Path(temporary)
        os.chmod(root, 0o700)
        sql_path = write_provisioning_sql(
            root / "principal.sql",
            render_provisioning_sql("a1_armsoft_reader", contract),
            principal="a1_armsoft_reader",
            contract=contract,
        )
        receipt_path = write_principal_receipt(root / "receipt.json", receipt)
        assert stat.S_IMODE(sql_path.stat().st_mode) == 0o600
        assert stat.S_IMODE(receipt_path.stat().st_mode) == 0o600
        assert load_principal_receipt(receipt_path, profile=source_profile, contract=contract) == receipt
        with pytest.raises(ContractError, match="new file"):
            write_principal_receipt(receipt_path, receipt)
        receipt_path.chmod(0o644)
        with pytest.raises(ContractError, match="mode 0600"):
            load_principal_receipt(receipt_path, profile=source_profile, contract=contract)
        receipt_path.chmod(0o600)
        linked = root / "linked.json"
        linked.symlink_to(receipt_path)
        with pytest.raises(ContractError, match="mode 0600"):
            load_principal_receipt(linked, profile=source_profile, contract=contract)
        duplicate = root / "duplicate.json"
        duplicate.write_text('{"schema_version":1,"schema_version":1}\n', encoding="utf-8")
        duplicate.chmod(0o600)
        with pytest.raises(ContractError, match="duplicate object key"):
            load_principal_receipt(duplicate, profile=source_profile, contract=contract)


def test_receipt_profile_binding_and_security_flags_fail_closed():
    contract = MirrorContract.load()
    schema_rows = physical_schema(contract)
    source_profile = profile(contract, schema_rows)
    connection = FakeConnection(FakeCursor(contract, schema_rows=schema_rows))
    receipt = certify_principal(
        extractor=ReadOnlySqlExtractor(lambda: connection, contract=contract),
        profile=source_profile,
    )
    altered = {**receipt, "production_certified": True}
    with pytest.raises(ContractError, match="security boundary"):
        validate_principal_receipt(altered, profile=source_profile, contract=contract)
    another_profile = type(source_profile)(
        **{**source_profile.__dict__, "source_database_identity_sha256": "c" * 64}
    )
    with pytest.raises(ContractError, match="another source profile"):
        validate_principal_receipt(receipt, profile=another_profile, contract=contract)
