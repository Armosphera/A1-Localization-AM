"""Fail-closed activation tests for Armsoft online and hybrid acquisition."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONNECTOR_ROOT = ROOT / "connectors/a1_armsoft_mirror"
sys.path.insert(0, str(CONNECTOR_ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from a1_armsoft_mirror import (  # noqa: E402
    AccountantApiContract,
    AccountantApiProfile,
    ImmutableApiInbox,
    OnlineAcquisitionSchedule,
    OnlineActivationEvidencePaths,
    OnlineConnectorBinding,
    OnlineMirrorMappingContract,
    OnlineReleaseBinding,
    OnlineSyncStateRepository,
    enqueue_daily_online_from_env,
    generate_online_activation_keypair,
    issue_online_activation_receipt,
    load_online_activation_receipt,
    load_source_selection,
    online_activation_readiness,
    prepare_online_activation_body,
    run_online_worker_once_from_env,
    validate_online_activation_body,
    write_online_activation_receipt,
)
from a1_armsoft_mirror.canonical import canonical_json  # noqa: E402
from a1_armsoft_mirror.errors import ContractError  # noqa: E402
from a1_armsoft_mirror.online_activation import (  # noqa: E402
    BASE_GATE_FILES,
    GATE_ATTESTATIONS,
    HYBRID_GATE_FILE,
    PRODUCTION_SCOPE,
)
from a1_armsoft_mirror.version import __version__  # noqa: E402
from test_armsoft_online_scheduler import (  # noqa: E402
    FakeTransport,
    _page,
    _response,
    _runtime,
    _transaction,
)

from scripts.armsoft_online_activation import main as activation_main  # noqa: E402

NOW = dt.datetime(2026, 7, 20, 5, 0, tzinfo=dt.timezone.utc)
EXPIRES = dt.datetime(2026, 8, 10, 5, 0, tzinfo=dt.timezone.utc)


def _owner_json(path: Path, value: dict) -> Path:
    path.write_text(canonical_json(value) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def _runtime_context(tmp_path: Path, *, mode: str = "online_api"):
    environment, profile = _runtime(tmp_path, mode=mode)
    acquired_at = dt.datetime(2026, 7, 18, 8, tzinfo=dt.timezone.utc)
    enqueue_daily_online_from_env(environment, now=acquired_at)
    result = run_online_worker_once_from_env(
        environment,
        transport=FakeTransport(
            [
                _response("9.0.0"),
                _page([_transaction("TX-ONLINE-1", "2026-07-18")]),
                _response({"closed": True}),
            ]
        ),
        sleep=lambda _seconds: None,
        monotonic=lambda: 1.0,
        clock=lambda: acquired_at,
    )
    assert result["state"] == "received"
    profile_path = Path(environment["A1_ARMSOFT_ONLINE_PROFILE"])
    selection_path = Path(environment["A1_ARMSOFT_SOURCE_SELECTION_FILE"])
    schedule_path = Path(environment["A1_ARMSOFT_ONLINE_SCHEDULE"])
    selection_sha256 = hashlib.sha256(selection_path.read_bytes()).hexdigest()
    contract = AccountantApiContract.load()
    loaded_profile = AccountantApiProfile.load(profile_path, contract=contract)
    assert loaded_profile == profile
    selection = load_source_selection(selection_path, adapter_profile_path=profile_path)
    schedule = OnlineAcquisitionSchedule.load(
        schedule_path,
        profile=profile,
        selection=selection,
        selection_sha256=selection_sha256,
    )
    repository = OnlineSyncStateRepository(
        Path(environment["A1_ARMSOFT_ONLINE_STATE_DB"]),
        create=False,
    )
    mapping = OnlineMirrorMappingContract.load(online_contract=contract)
    inbox = ImmutableApiInbox(Path(environment["A1_ARMSOFT_ONLINE_INBOX"]))
    inbox_public_key = Path(environment["A1_ARMSOFT_ONLINE_SIGNING_PUBLIC_KEY"])
    return (
        environment,
        profile,
        selection,
        selection_sha256,
        schedule,
        repository,
        mapping,
        inbox,
        inbox_public_key,
    )


def _gate_payload(
    gate: str,
    *,
    profile: AccountantApiProfile,
    selection,
    selection_sha256: str,
    schedule: OnlineAcquisitionSchedule,
    mapping: OnlineMirrorMappingContract,
    source_seed: str,
) -> dict:
    return {
        "attestations": {name: True for name in sorted(GATE_ATTESTATIONS[gate])},
        "expires_at": "2026-08-15T05:00:00Z",
        "gate": gate,
        "issued_at": "2026-07-19T05:00:00Z",
        "mapping_contract_sha256": mapping.digest,
        "mode": selection.mode,
        "online_contract_sha256": profile.online_contract_sha256,
        "profile_generation": profile.profile_generation,
        "profile_id": profile.profile_id,
        "profile_sha256": profile.digest,
        "schedule_sha256": schedule.digest,
        "schema_version": 1,
        "selection_sha256": selection_sha256,
        "source_build": profile.source_build,
        "source_edition": profile.source_edition,
        "source_evidence_sha256": hashlib.sha256(source_seed.encode()).hexdigest(),
        "source_product": profile.source_product,
        "source_version": profile.source_version,
        "status": "APPROVED",
    }


def _evidence(
    tmp_path: Path,
    *,
    profile: AccountantApiProfile,
    selection,
    selection_sha256: str,
    schedule: OnlineAcquisitionSchedule,
    mapping: OnlineMirrorMappingContract,
) -> OnlineActivationEvidencePaths:
    root = tmp_path / "activation-evidence"
    root.mkdir(mode=0o700)
    root.chmod(0o700)
    files = dict(BASE_GATE_FILES)
    if selection.mode == "hybrid":
        files.update(HYBRID_GATE_FILE)
    for index, (field, (filename, gate)) in enumerate(files.items(), start=1):
        _owner_json(
            root / filename,
            _gate_payload(
                gate,
                profile=profile,
                selection=selection,
                selection_sha256=selection_sha256,
                schedule=schedule,
                mapping=mapping,
                source_seed=f"{index}:{field}:{gate}",
            ),
        )
    for filename in ("profile-admission-request.json", "profile-admission-receipt.json"):
        target = root / filename
        target.write_bytes((tmp_path / "config" / filename).read_bytes())
        target.chmod(0o600)
    return OnlineActivationEvidencePaths.from_directory(root, mode=selection.mode)


def _bindings(mapping: OnlineMirrorMappingContract, profile: AccountantApiProfile):
    release = OnlineReleaseBinding("1" * 64, "1.0.0", "2" * 64, "3" * 40)
    connector = OnlineConnectorBinding(
        __version__,
        "4" * 64,
        "5" * 64,
        profile.online_contract_sha256,
        mapping.digest,
    )
    return release, connector


def _issue(tmp_path: Path, *, mode: str = "online_api"):
    context = _runtime_context(tmp_path, mode=mode)
    (
        _environment,
        profile,
        selection,
        selection_sha256,
        schedule,
        repository,
        mapping,
        inbox,
        inbox_public_key,
    ) = context
    evidence = _evidence(
        tmp_path,
        profile=profile,
        selection=selection,
        selection_sha256=selection_sha256,
        schedule=schedule,
        mapping=mapping,
    )
    release, connector = _bindings(mapping, profile)
    key_root = tmp_path / "activation-keys"
    key_root.mkdir(mode=0o700)
    private, public = generate_online_activation_keypair(
        key_root / "private.pem",
        key_root / "public.pem",
    )
    body = prepare_online_activation_body(
        profile=profile,
        selection=selection,
        selection_sha256=selection_sha256,
        schedule=schedule,
        repository=repository,
        inbox=inbox,
        inbox_public_key_path=inbox_public_key,
        evidence=evidence,
        release=release,
        connector=connector,
        issued_at=NOW,
        expires_at=EXPIRES,
        mapping=mapping,
    )
    receipt_path = write_online_activation_receipt(
        tmp_path / "activation-receipt.json",
        issue_online_activation_receipt(body, private_key_path=private),
    )
    return context, evidence, release, connector, public, body, receipt_path


def test_signed_acquisition_activation_is_value_free_and_revalidates(tmp_path):
    context, evidence, release, connector, public, body, receipt_path = _issue(tmp_path)
    (
        _environment,
        profile,
        selection,
        selection_sha256,
        schedule,
        repository,
        mapping,
        inbox,
        inbox_public_key,
    ) = context

    result = load_online_activation_receipt(
        receipt_path,
        public_key_path=public,
        profile=profile,
        selection=selection,
        selection_sha256=selection_sha256,
        schedule=schedule,
        repository=repository,
        inbox=inbox,
        inbox_public_key_path=inbox_public_key,
        evidence=evidence,
        release=release,
        connector=connector,
        mapping=mapping,
        now=NOW,
    )

    assert result.status == "APPROVED_FOR_NONPUBLISHING_ONLINE_ACQUISITION_AND_STAGING"
    assert result.production_enabled is False
    assert result.publication_eligible is False
    assert body["production_cursor_present"] is False
    assert body["mirror_projection_present"] is False
    baseline_record = body["acquisition_baseline"]["records"][0]
    assert baseline_record["connector_version"] == __version__
    assert baseline_record["page_count"] == 1
    assert baseline_record["row_count"] == 1
    serialized = canonical_json(body)
    assert profile.source_company_code not in serialized
    assert profile.api_base_url not in serialized
    assert "synthetic-online-schedule-key-id" not in serialized


def test_activation_body_rejects_a_baseline_from_another_connector_version(tmp_path):
    _context, _evidence, _release, _connector, _public, body, _receipt_path = _issue(tmp_path)
    changed = json.loads(canonical_json(body))
    changed["connector"]["version"] = "9.9.9"

    with pytest.raises(ContractError, match="baseline connector version differs"):
        validate_online_activation_body(changed, now=NOW)


def test_inbox_evidence_and_signing_key_changes_invalidate_activation(tmp_path):
    context, evidence, release, connector, public, body, receipt_path = _issue(tmp_path)
    (
        _environment,
        profile,
        selection,
        selection_sha256,
        schedule,
        repository,
        mapping,
        inbox,
        inbox_public_key,
    ) = context
    bundle_id = body["acquisition_baseline"]["records"][0]["inbox_bundle_id"]
    page = inbox.root / bundle_id / "pages/000001.json.gz"
    original = page.read_bytes()
    page.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
    page.chmod(0o600)

    with pytest.raises(ContractError, match="checksum|compression"):
        load_online_activation_receipt(
            receipt_path,
            public_key_path=public,
            profile=profile,
            selection=selection,
            selection_sha256=selection_sha256,
            schedule=schedule,
            repository=repository,
            inbox=inbox,
            inbox_public_key_path=inbox_public_key,
            evidence=evidence,
            release=release,
            connector=connector,
            mapping=mapping,
            now=NOW,
        )

    page.write_bytes(original)
    page.chmod(0o600)
    wrong_keys = tmp_path / "wrong-inbox-keys"
    wrong_keys.mkdir(mode=0o700)
    _wrong_private, wrong_public = generate_online_activation_keypair(
        wrong_keys / "private.pem",
        wrong_keys / "public.pem",
    )
    with pytest.raises(ContractError, match="inbox signing key changed"):
        load_online_activation_receipt(
            receipt_path,
            public_key_path=public,
            profile=profile,
            selection=selection,
            selection_sha256=selection_sha256,
            schedule=schedule,
            repository=repository,
            inbox=inbox,
            inbox_public_key_path=wrong_public,
            evidence=evidence,
            release=release,
            connector=connector,
            mapping=mapping,
            now=NOW,
        )


def test_current_public_mapping_reports_exact_production_blockers(tmp_path):
    context = _runtime_context(tmp_path)
    (
        _environment,
        profile,
        selection,
        _selection_sha256,
        schedule,
        repository,
        mapping,
        inbox,
        inbox_public_key,
    ) = context

    readiness = online_activation_readiness(
        profile=profile,
        selection=selection,
        schedule=schedule,
        repository=repository,
        inbox=inbox,
        inbox_public_key_path=inbox_public_key,
        mapping=mapping,
    )

    assert readiness["acquisition_ready"] is True
    assert readiness["production_ready"] is False
    assert "MAPPING_CONTRACT_PROHIBITS_PRODUCTION" in readiness["production_blockers"]
    assert any(
        item.startswith("DATASET_EXACT_LINKAGE_UNRESOLVED:transactions:fBASE,fTRANS,fDBCR")
        for item in readiness["production_blockers"]
    )


def test_production_scope_cannot_be_signed_until_projection_and_reconciliation_exist(tmp_path):
    context = _runtime_context(tmp_path)
    (
        _environment,
        profile,
        selection,
        selection_sha256,
        schedule,
        repository,
        mapping,
        inbox,
        inbox_public_key,
    ) = context
    evidence = _evidence(
        tmp_path,
        profile=profile,
        selection=selection,
        selection_sha256=selection_sha256,
        schedule=schedule,
        mapping=mapping,
    )
    release, connector = _bindings(mapping, profile)

    with pytest.raises(ContractError, match="production activation remains blocked"):
        prepare_online_activation_body(
            profile=profile,
            selection=selection,
            selection_sha256=selection_sha256,
            schedule=schedule,
            repository=repository,
            inbox=inbox,
            inbox_public_key_path=inbox_public_key,
            evidence=evidence,
            release=release,
            connector=connector,
            issued_at=NOW,
            expires_at=EXPIRES,
            approval_scope=PRODUCTION_SCOPE,
            mapping=mapping,
        )


def test_gate_change_or_cursor_rebinding_invalidates_receipt(tmp_path):
    context, evidence, release, connector, public, _body, receipt_path = _issue(tmp_path)
    (
        environment,
        profile,
        selection,
        selection_sha256,
        schedule,
        repository,
        mapping,
        inbox,
        inbox_public_key,
    ) = context
    gate_path = evidence.gates["owner_activation_sha256"]
    original = gate_path.read_bytes()
    changed = json.loads(original)
    changed["source_evidence_sha256"] = "f" * 64
    _owner_json(gate_path, changed)
    with pytest.raises(ContractError, match="evidence changed"):
        load_online_activation_receipt(
            receipt_path,
            public_key_path=public,
            profile=profile,
            selection=selection,
            selection_sha256=selection_sha256,
            schedule=schedule,
            repository=repository,
            inbox=inbox,
            inbox_public_key_path=inbox_public_key,
            evidence=evidence,
            release=release,
            connector=connector,
            mapping=mapping,
            now=NOW,
        )

    gate_path.write_bytes(original)
    gate_path.chmod(0o600)
    with sqlite3.connect(environment["A1_ARMSOFT_ONLINE_STATE_DB"]) as connection:
        connection.execute(
            "UPDATE online_acquisition_cursors SET api_bundle_content_sha256=? WHERE profile_id=?",
            ("e" * 64, profile.profile_id),
        )
    with pytest.raises(ContractError, match="cursor was rebound"):
        load_online_activation_receipt(
            receipt_path,
            public_key_path=public,
            profile=profile,
            selection=selection,
            selection_sha256=selection_sha256,
            schedule=schedule,
            repository=repository,
            inbox=inbox,
            inbox_public_key_path=inbox_public_key,
            evidence=evidence,
            release=release,
            connector=connector,
            mapping=mapping,
            now=NOW,
        )


def test_hybrid_requires_independent_control_evidence(tmp_path):
    context = _runtime_context(tmp_path, mode="hybrid")
    (
        _environment,
        profile,
        selection,
        selection_sha256,
        schedule,
        repository,
        mapping,
        inbox,
        inbox_public_key,
    ) = context
    evidence = _evidence(
        tmp_path,
        profile=profile,
        selection=selection,
        selection_sha256=selection_sha256,
        schedule=schedule,
        mapping=mapping,
    )
    evidence.gates["hybrid_control_sha256"].unlink()
    release, connector = _bindings(mapping, profile)

    with pytest.raises(ContractError, match="cannot be opened"):
        prepare_online_activation_body(
            profile=profile,
            selection=selection,
            selection_sha256=selection_sha256,
            schedule=schedule,
            repository=repository,
            inbox=inbox,
            inbox_public_key_path=inbox_public_key,
            evidence=evidence,
            release=release,
            connector=connector,
            issued_at=NOW,
            expires_at=EXPIRES,
            mapping=mapping,
        )


def test_packaged_online_services_require_signed_preflight():
    for name in (
        "a1-suite-armsoft-online-application-worker.service",
        "a1-suite-armsoft-online-enqueue.service",
        "a1-suite-armsoft-online-worker.service",
    ):
        service = (ROOT / "packaging/systemd" / name).read_text(encoding="utf-8")
        assert "ExecStartPre=/usr/bin/python3 scripts/armsoft_online_activation.py validate" in service
        assert "--extracted-source" in service
        assert "A1_ARMSOFT_ONLINE_ACTIVATION_RECEIPT" in service
        assert "A1_ARMSOFT_ONLINE_SIGNING_PUBLIC_KEY" in service


def test_cli_initializes_bound_pending_templates_without_claiming_approval(tmp_path, capsys):
    context = _runtime_context(tmp_path)
    environment = context[0]
    output = tmp_path / "pending-online-evidence"
    tmp_path.chmod(0o700)

    result = activation_main(
        [
            "init-evidence",
            "--profile",
            environment["A1_ARMSOFT_ONLINE_PROFILE"],
            "--selection",
            environment["A1_ARMSOFT_SOURCE_SELECTION_FILE"],
            "--schedule",
            environment["A1_ARMSOFT_ONLINE_SCHEDULE"],
            "--state",
            environment["A1_ARMSOFT_ONLINE_STATE_DB"],
            "--inbox",
            environment["A1_ARMSOFT_ONLINE_INBOX"],
            "--inbox-public-key",
            environment["A1_ARMSOFT_ONLINE_SIGNING_PUBLIC_KEY"],
            "--output-dir",
            str(output),
            "--issued-at",
            "2026-07-20T05:00:00Z",
            "--expires-at",
            "2026-08-15T05:00:00Z",
        ]
    )

    assert result == 0
    assert "PENDING templates=6" in capsys.readouterr().out
    assert output.stat().st_mode & 0o777 == 0o700
    for path in output.iterdir():
        value = json.loads(path.read_text(encoding="utf-8"))
        assert path.stat().st_mode & 0o777 == 0o600
        assert value["status"] == "PENDING"
        assert not any(value["attestations"].values())
