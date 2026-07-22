"""Signed hybrid trace publication, cursor, and correction regressions."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest
from a1_armsoft_mirror import (
    HybridPublicationEvidencePaths,
    HybridTraceProjectionRepository,
    HybridTracePublicationContract,
    HybridTracePublicationRepository,
    OnlineActivationReceipt,
    OnlineConnectorBinding,
    OnlineMirrorMappingContract,
    OnlineReleaseBinding,
    generate_hybrid_publication_keypair,
    issue_hybrid_publication_activation,
    load_hybrid_publication_activation,
    prepare_hybrid_publication_body,
    write_hybrid_publication_activation,
)
from a1_armsoft_mirror.canonical import canonical_json
from a1_armsoft_mirror.errors import ContractError
from a1_armsoft_mirror.hybrid_trace_publication import GATE_ATTESTATIONS, GATE_FILES
from a1_armsoft_mirror.version import __version__
from test_armsoft_online_hybrid_reconciliation import (
    DOCUMENT_ISN,
    PROFILE_ID,
    _build_trace_projection,
    _trace_policy,
    _trace_profile,
)


def _owner_json(path: Path, value: dict) -> Path:
    path.write_text(canonical_json(value) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def _release_and_connector(profile):
    mapping = OnlineMirrorMappingContract.load()
    release = OnlineReleaseBinding(
        tuple_sha256="1" * 64,
        version="1.0.0",
        source_manifest_sha256="2" * 64,
        source_revision="3" * 40,
    )
    connector = OnlineConnectorBinding(
        version=__version__,
        tree_sha256="4" * 64,
        linux_lock_sha256="5" * 64,
        online_contract_sha256=profile.online_contract_sha256,
        mapping_contract_sha256=mapping.digest,
        name="a1_armsoft_mirror",
    )
    return release, connector


def _sql_activation(candidate: dict) -> dict:
    return {
        "body": {
            "approval_scope": "daily_incremental_read_only_source_mirror",
            "baseline_run_id": candidate["sql_run_id"],
            "baseline_snapshot_sha256": candidate["sql_snapshot_sha256"],
            "source_database_identity_sha256": "d" * 64,
            "status": "APPROVED_FOR_SCHEDULED_SYNC",
        },
        "signature": {"algorithm": "Ed25519"},
    }


def _online_activation(profile, release, *, now: dt.datetime) -> OnlineActivationReceipt:
    return OnlineActivationReceipt(
        receipt_sha256="6" * 64,
        profile_sha256=profile.digest,
        release_tuple_sha256=release.tuple_sha256,
        baseline_sha256="7" * 64,
        mode="hybrid",
        expires_at=(now + dt.timedelta(days=20)).isoformat().replace("+00:00", "Z"),
    )


def _evidence(
    root: Path,
    *,
    candidate: dict,
    release: OnlineReleaseBinding,
    now: dt.datetime,
) -> HybridPublicationEvidencePaths:
    root.mkdir(mode=0o700)
    root.chmod(0o700)
    for index, (field, (filename, gate)) in enumerate(GATE_FILES.items(), start=1):
        _owner_json(
            root / filename,
            {
                "a1_release_tuple_sha256": release.tuple_sha256,
                "attestations": {name: True for name in sorted(GATE_ATTESTATIONS[gate])},
                "candidate_id": candidate["candidate_id"],
                "candidate_projection_sha256": candidate["projection_sha256"],
                "expires_at": (now + dt.timedelta(days=40)).isoformat().replace("+00:00", "Z"),
                "gate": gate,
                "issued_at": (now - dt.timedelta(minutes=2)).isoformat().replace("+00:00", "Z"),
                "policy_sha256": candidate["policy_sha256"],
                "profile_id": candidate["profile_id"],
                "projection_contract_sha256": candidate["projection_contract_sha256"],
                "schema_version": 1,
                "source_company_code": candidate["source_company_code"],
                "source_evidence_sha256": hashlib.sha256(f"{index}:{field}:{gate}".encode()).hexdigest(),
                "sql_reconciliation_sha256": candidate["sql_reconciliation_sha256"],
                "sql_run_id": candidate["sql_run_id"],
                "sql_snapshot_sha256": candidate["sql_snapshot_sha256"],
                "status": "APPROVED",
                "transaction_reconciliation_sha256": candidate["transaction_reconciliation_sha256"],
            },
        )
    return HybridPublicationEvidencePaths.from_directory(root)


def _activation_fixture(tmp_path: Path, *, projection=None, label: str = "primary"):
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    root = tmp_path / "trace"
    root.mkdir(mode=0o700, exist_ok=True)
    root.chmod(0o700)
    candidate_repository = HybridTraceProjectionRepository(root / "trace.sqlite3")
    projection = projection or _build_trace_projection()
    candidate_receipt = candidate_repository.record_candidate(
        projection,
        created_at=now - dt.timedelta(minutes=1),
    )
    candidate = candidate_repository.candidate(PROFILE_ID, candidate_receipt.candidate_id)
    assert candidate is not None
    profile = _trace_profile()
    policy = _trace_policy(profile)
    release, connector = _release_and_connector(profile)
    sql_activation = _sql_activation(candidate)
    sql_activation_sha256 = hashlib.sha256(canonical_json(sql_activation).encode()).hexdigest()
    online_activation = _online_activation(profile, release, now=now)
    evidence = _evidence(
        tmp_path / f"evidence-{label}",
        candidate=candidate,
        release=release,
        now=now,
    )
    key_root = tmp_path / f"keys-{label}"
    key_root.mkdir(mode=0o700)
    key_root.chmod(0o700)
    private_key, public_key = generate_hybrid_publication_keypair(
        key_root / "private.pem",
        key_root / "public.pem",
    )
    body = prepare_hybrid_publication_body(
        candidate_repository=candidate_repository,
        candidate_id=candidate_receipt.candidate_id,
        profile=profile,
        policy=policy,
        sql_activation_receipt=sql_activation,
        sql_activation_receipt_sha256=sql_activation_sha256,
        online_activation=online_activation,
        release=release,
        connector=connector,
        evidence=evidence,
        issued_at=now,
        expires_at=now + dt.timedelta(days=10),
    )
    receipt_path = write_hybrid_publication_activation(
        tmp_path / f"activation-{label}.json",
        issue_hybrid_publication_activation(body, private_key_path=private_key),
    )
    activation = load_hybrid_publication_activation(
        receipt_path,
        public_key_path=public_key,
        candidate_repository=candidate_repository,
        profile=profile,
        policy=policy,
        sql_activation_receipt=sql_activation,
        sql_activation_receipt_sha256=sql_activation_sha256,
        online_activation=online_activation,
        release=release,
        connector=connector,
        evidence=evidence,
        now=now,
    )
    return {
        "activation": activation,
        "body": body,
        "candidate": candidate,
        "candidate_repository": candidate_repository,
        "now": now,
        "private_key": private_key,
        "profile": profile,
        "public_key": public_key,
        "receipt_path": receipt_path,
        "root": root,
    }


def test_hybrid_publication_contract_and_signed_trace_only_activation(tmp_path):
    fixture = _activation_fixture(tmp_path)
    contract = HybridTracePublicationContract.load()

    assert contract.version == "0.1.0"
    assert fixture["body"]["financial_source"] == "authoritative_sql_mirror"
    assert fixture["body"]["online_projection"] == "trace_only"
    assert fixture["body"]["source_write_capability"] is False
    assert fixture["body"]["duplicate_financial_projection"] is False
    assert fixture["body"]["native_odoo_accounting_writes"] is False

    publication_repository = HybridTracePublicationRepository(fixture["root"] / "trace.sqlite3")
    first = publication_repository.publish(
        fixture["activation"],
        published_at=fixture["now"] + dt.timedelta(seconds=1),
    )
    replay = publication_repository.publish(
        fixture["activation"],
        published_at=fixture["now"] + dt.timedelta(seconds=2),
    )

    assert first.created is True
    assert replay.created is False
    assert replay.publication_id == first.publication_id
    assert first.cursor_advanced is True
    status = publication_repository.status(PROFILE_ID)
    assert status["production_trace_cursor"] == "2026-04-10"
    assert status["financial_source"] == "authoritative_sql_mirror"
    trace = publication_repository.trace_document(PROFILE_ID, document_isn=DOCUMENT_ISN, document_type="42")
    assert trace is not None
    assert trace["publication_id"] == first.publication_id
    assert trace["production_publication_eligible"] is True
    assert "amount" not in json.dumps(trace).casefold()
    assert "debit" not in json.dumps(trace).casefold()
    assert "credit" not in json.dumps(trace).casefold()


def test_backdated_publication_never_regresses_cursor_and_becomes_active_trace(tmp_path):
    fixture = _activation_fixture(tmp_path, label="current")
    publication_repository = HybridTracePublicationRepository(fixture["root"] / "trace.sqlite3")
    current = publication_repository.publish(
        fixture["activation"],
        published_at=fixture["now"] + dt.timedelta(seconds=1),
    )

    backdated_projection = replace(
        _build_trace_projection(),
        window_start="2026-04-09",
        window_end="2026-04-09",
    )
    receipt = fixture["candidate_repository"].record_candidate(
        backdated_projection,
        created_at=fixture["now"] + dt.timedelta(seconds=2),
    )
    candidate = fixture["candidate_repository"].candidate(PROFILE_ID, receipt.candidate_id)
    assert candidate is not None
    profile = fixture["profile"]
    policy = _trace_policy(profile)
    release, connector = _release_and_connector(profile)
    sql_activation = _sql_activation(candidate)
    sql_activation_sha256 = hashlib.sha256(canonical_json(sql_activation).encode()).hexdigest()
    online_activation = _online_activation(profile, release, now=fixture["now"])
    evidence = _evidence(
        tmp_path / "evidence-backdated-same-ledger",
        candidate=candidate,
        release=release,
        now=fixture["now"],
    )
    body = prepare_hybrid_publication_body(
        candidate_repository=fixture["candidate_repository"],
        candidate_id=receipt.candidate_id,
        profile=profile,
        policy=policy,
        sql_activation_receipt=sql_activation,
        sql_activation_receipt_sha256=sql_activation_sha256,
        online_activation=online_activation,
        release=release,
        connector=connector,
        evidence=evidence,
        issued_at=fixture["now"],
        expires_at=fixture["now"] + dt.timedelta(days=10),
    )
    receipt_path = write_hybrid_publication_activation(
        tmp_path / "activation-backdated-same-ledger.json",
        issue_hybrid_publication_activation(body, private_key_path=fixture["private_key"]),
    )
    activation = load_hybrid_publication_activation(
        receipt_path,
        public_key_path=fixture["public_key"],
        candidate_repository=fixture["candidate_repository"],
        profile=profile,
        policy=policy,
        sql_activation_receipt=sql_activation,
        sql_activation_receipt_sha256=sql_activation_sha256,
        online_activation=online_activation,
        release=release,
        connector=connector,
        evidence=evidence,
        now=fixture["now"],
    )
    correction = publication_repository.publish(
        activation,
        # Append order, not a caller-supplied clock, determines the active trace.
        published_at=fixture["now"] - dt.timedelta(hours=1),
    )

    assert current.cursor_date == correction.cursor_date == "2026-04-10"
    assert correction.cursor_advanced is False
    trace = publication_repository.trace_document(PROFILE_ID, document_isn=DOCUMENT_ISN, document_type="42")
    assert trace is not None
    assert trace["publication_id"] == correction.publication_id


def test_superseded_candidate_and_tampered_activation_fail_closed(tmp_path):
    fixture = _activation_fixture(tmp_path)
    corrected = replace(_build_trace_projection(), policy_sha256="f" * 64)
    fixture["candidate_repository"].record_candidate(
        corrected,
        created_at=fixture["now"] + dt.timedelta(seconds=1),
    )
    publication_repository = HybridTracePublicationRepository(fixture["root"] / "trace.sqlite3")
    with pytest.raises(ContractError, match="superseded"):
        publication_repository.publish(fixture["activation"])

    receipt = json.loads(fixture["receipt_path"].read_text(encoding="utf-8"))
    receipt["body"]["source_write_capability"] = True
    tampered_path = tmp_path / "tampered.json"
    _owner_json(tampered_path, receipt)
    with pytest.raises(ContractError, match="safety boundary"):
        load_hybrid_publication_activation(
            tampered_path,
            public_key_path=fixture["public_key"],
            candidate_repository=fixture["candidate_repository"],
            profile=fixture["profile"],
            policy=_trace_policy(fixture["profile"]),
            sql_activation_receipt=_sql_activation(fixture["candidate"]),
            sql_activation_receipt_sha256=fixture["body"]["sql_activation_receipt_sha256"],
            online_activation=_online_activation(
                fixture["profile"],
                _release_and_connector(fixture["profile"])[0],
                now=fixture["now"],
            ),
            release=_release_and_connector(fixture["profile"])[0],
            connector=_release_and_connector(fixture["profile"])[1],
            evidence=HybridPublicationEvidencePaths.from_directory(tmp_path / "evidence-primary"),
            now=fixture["now"],
        )


def test_publication_tables_are_append_only(tmp_path):
    fixture = _activation_fixture(tmp_path)
    publication_repository = HybridTracePublicationRepository(fixture["root"] / "trace.sqlite3")
    publication = publication_repository.publish(fixture["activation"], published_at=fixture["now"])

    connection = sqlite3.connect(publication_repository.path)
    try:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "UPDATE hybrid_trace_publications SET actor='changed' WHERE publication_id=?",
                (publication.publication_id,),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "DELETE FROM hybrid_trace_cursor_events WHERE publication_id=?",
                (publication.publication_id,),
            )
    finally:
        connection.close()
