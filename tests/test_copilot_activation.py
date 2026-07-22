"""Adversarial tests for signed, customer-bound Copilot production activation."""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "services" / "a1_copilot_gateway"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SERVICE_ROOT))

from a1_copilot_gateway.activation import (  # noqa: E402
    EVIDENCE_GATES,
    ActivationError,
    CorpusBinding,
    ReleaseBinding,
    RuntimeExpectation,
    generate_activation_keypair,
    issue_activation_receipt,
    load_activation_receipt,
    load_customer_policy,
    prepare_activation_body,
    provider_binding_from_runtime,
    validate_evidence_directory,
    write_activation_receipt,
)
from a1_copilot_gateway.canonical import canonical_json, digest  # noqa: E402
from a1_copilot_gateway.errors import ContractError  # noqa: E402
from a1_copilot_gateway.policy import RuntimePolicy  # noqa: E402

from scripts.copilot_activation import MINIMUM_THRESHOLDS, _production_evaluation  # noqa: E402

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 7, 22, 0, tzinfo=UTC)
DEFAULT_EVIDENCE_ISSUED = dt.datetime(2026, 7, 21, tzinfo=UTC)
DEFAULT_EVIDENCE_EXPIRES = dt.datetime(2026, 7, 30, tzinfo=UTC)


def _hash(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def _write(path: Path, value: object, *, mode: int = 0o600) -> Path:
    path.write_bytes(canonical_json(value))
    path.chmod(mode)
    return path


def _utc(value: dt.datetime) -> str:
    return value.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _policy(
    path: Path,
    *,
    customer: str = "customer-am-001",
    issued_at: dt.datetime = DEFAULT_EVIDENCE_ISSUED,
    expires_at: dt.datetime = DEFAULT_EVIDENCE_EXPIRES,
) -> Path:
    return _write(
        path,
        {
            "allowed_company_ids": [7],
            "allowed_user_ids": [23, 24],
            "audit_digest_retention_days": 365,
            "content_retention_days": 0,
            "customer_profile_id": customer,
            "enabled_channels": ["odoo", "telegram"],
            "expires_at": _utc(expires_at),
            "external_channel_activation_required": True,
            "issued_at": _utc(issued_at),
            "owner_user_ids": [23],
            "peer_uids": [501],
            "personal_data_training_allowed": False,
            "policy_id": "policy-am-001",
            "schema_version": 1,
            "status": "APPROVED_PRODUCTION",
        },
    )


def _gate_value(
    field: str,
    *,
    customer: str,
    mode: str,
    corpus_sha256: str,
    release_sha256: str,
    source_sha256: str | None = None,
    status: str = "APPROVED",
    issued_at: dt.datetime = DEFAULT_EVIDENCE_ISSUED,
    expires_at: dt.datetime = DEFAULT_EVIDENCE_EXPIRES,
) -> dict[str, object]:
    _filename, gate, attestations = EVIDENCE_GATES[field]
    return {
        "attestations": {name: status == "APPROVED" for name in sorted(attestations)},
        "corpus_sha256": corpus_sha256,
        "customer_profile_id": customer,
        "expires_at": _utc(expires_at),
        "gate": gate,
        "issued_at": _utc(issued_at),
        "release_tuple_sha256": release_sha256,
        "retrieval_mode": mode,
        "schema_version": 1,
        "source_evidence_sha256": source_sha256 or _hash(f"source:{field}"),
        "status": status,
    }


def _evidence(
    root: Path,
    *,
    customer: str,
    mode: str,
    corpus_sha256: str,
    release_sha256: str,
    duplicate_sources: bool = False,
    issued_at: dt.datetime = DEFAULT_EVIDENCE_ISSUED,
    expires_at: dt.datetime = DEFAULT_EVIDENCE_EXPIRES,
) -> Path:
    root.mkdir(mode=0o700)
    root.chmod(0o700)
    for field, (filename, _gate, _attestations) in EVIDENCE_GATES.items():
        source = _hash("reused-source") if duplicate_sources else None
        _write(
            root / filename,
            _gate_value(
                field,
                customer=customer,
                mode=mode,
                corpus_sha256=corpus_sha256,
                release_sha256=release_sha256,
                source_sha256=source,
                issued_at=issued_at,
                expires_at=expires_at,
            ),
        )
    return root


def _evaluation(path: Path, *, corpus: CorpusBinding, customer: str, mode: str = "lexical") -> Path:
    return _write(
        path,
        {
            "case_count": 120,
            "case_set_sha256": _hash("production-case-set"),
            "corpus_sha256": corpus.corpus_sha256,
            "customer_profile_id": customer,
            "expert_reviewed": True,
            "index_sha256": corpus.index_sha256,
            "measured": dict(MINIMUM_THRESHOLDS),
            "model_lock_sha256": None,
            "production_approved": True,
            "retrieval_mode": mode,
            "schema_version": 1,
            "semantic_index_sha256": None,
            "status": "PASS_COPILOT_PRODUCTION_EVALUATION",
            "thresholds": dict(MINIMUM_THRESHOLDS),
        },
    )


def _activation_fixture(tmp_path: Path) -> dict[str, object]:
    tmp_path.chmod(0o700)
    customer = "customer-am-001"
    release = ReleaseBinding(
        tuple_sha256=_hash("release-tuple"),
        version="1.0.0",
        source_manifest_sha256=_hash("source-manifest"),
        source_revision="a" * 40,
    )
    corpus = CorpusBinding(
        manifest_sha256=_hash("corpus-manifest"),
        corpus_sha256=_hash("production-corpus"),
        index_sha256=_hash("lexical-index"),
        source_policy_file_sha256=_hash("source-policy-file"),
        source_policy_content_sha256=_hash("source-policy-content"),
    )
    policy_path = _policy(tmp_path / "customer-policy.json", customer=customer)
    policy = load_customer_policy(policy_path, expected_customer_profile_id=customer, now=NOW)
    evidence = validate_evidence_directory(
        _evidence(
            tmp_path / "evidence",
            customer=customer,
            mode="lexical",
            corpus_sha256=corpus.corpus_sha256,
            release_sha256=release.tuple_sha256,
        ),
        customer_profile_id=customer,
        retrieval_mode="lexical",
        corpus_sha256=corpus.corpus_sha256,
        release_tuple_sha256=release.tuple_sha256,
        now=NOW,
    )
    evaluation = _evaluation(tmp_path / "production-evaluation.json", corpus=corpus, customer=customer)
    provider = provider_binding_from_runtime(
        retrieval_mode="lexical",
        provider_tuple_sha256=evidence.file_sha256["provider_tuple"],
        production_evaluation=evaluation,
    )
    body = prepare_activation_body(
        customer_policy=policy,
        retrieval_mode="lexical",
        release=release,
        corpus=corpus,
        provider=provider,
        evidence=evidence,
        issued_at=NOW,
        expires_at=NOW + dt.timedelta(days=7),
    )
    private_key = tmp_path / "activation-private.pem"
    public_key = tmp_path / "activation-public.pem"
    generate_activation_keypair(private_key, public_key)
    receipt_path = tmp_path / "activation-receipt.json"
    write_activation_receipt(receipt_path, issue_activation_receipt(body, private_key_path=private_key))
    expected = RuntimeExpectation(
        customer_profile_id=customer,
        retrieval_mode="lexical",
        runtime_identity_sha256=policy.runtime_identity_sha256,
        customer_policy_sha256=policy.file_sha256,
        release_tuple_sha256=release.tuple_sha256,
        corpus_manifest_sha256=corpus.manifest_sha256,
        corpus_sha256=corpus.corpus_sha256,
        index_sha256=corpus.index_sha256,
        source_policy_file_sha256=corpus.source_policy_file_sha256,
        source_policy_content_sha256=corpus.source_policy_content_sha256,
        provider={key: value for key, value in provider.items() if key != "provider_tuple_sha256"},
    )
    return {
        "body": body,
        "corpus": corpus,
        "evaluation": evaluation,
        "expected": expected,
        "private_key": private_key,
        "public_key": public_key,
        "receipt_path": receipt_path,
    }


def test_signed_lexical_activation_binds_customer_release_corpus_provider_and_identity(tmp_path):
    fixture = _activation_fixture(tmp_path)

    activation = load_activation_receipt(
        fixture["receipt_path"],
        fixture["public_key"],
        expected=fixture["expected"],
        now=NOW,
    )

    assert activation.customer_profile_id == "customer-am-001"
    assert activation.provider_kind == "local_lexical"
    assert activation.receipt_sha256 == hashlib.sha256(Path(fixture["receipt_path"]).read_bytes()).hexdigest()


def test_activation_rejects_signature_and_public_key_tampering(tmp_path):
    fixture = _activation_fixture(tmp_path)
    receipt_path = Path(fixture["receipt_path"])
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    receipt["signature_base64"] = base64.b64encode(b"\0" * 64).decode()
    receipt_path.write_bytes(canonical_json(receipt))

    with pytest.raises(ActivationError, match="signature is invalid"):
        load_activation_receipt(receipt_path, fixture["public_key"], expected=fixture["expected"], now=NOW)

    second_private = tmp_path / "second-private.pem"
    second_public = tmp_path / "second-public.pem"
    generate_activation_keypair(second_private, second_public)
    with pytest.raises(ActivationError, match="public key identity differs"):
        load_activation_receipt(receipt_path, second_public, expected=fixture["expected"], now=NOW)


def test_customer_policy_and_receipt_must_not_be_world_readable(tmp_path):
    fixture = _activation_fixture(tmp_path)
    receipt_path = Path(fixture["receipt_path"])
    receipt_path.chmod(0o644)
    with pytest.raises(ActivationError, match="permissions"):
        load_activation_receipt(receipt_path, fixture["public_key"], expected=fixture["expected"], now=NOW)

    policy_path = _policy(tmp_path / "second-policy.json")
    policy_path.chmod(0o644)
    with pytest.raises(ActivationError, match="permissions"):
        load_customer_policy(policy_path, now=NOW)

    evaluation = _write(tmp_path / "world-readable-evaluation.json", {"status": "PASS"}, mode=0o644)
    with pytest.raises(ActivationError, match="permissions"):
        provider_binding_from_runtime(
            retrieval_mode="lexical",
            provider_tuple_sha256=_hash("provider-tuple"),
            production_evaluation=evaluation,
        )


def test_activation_rejects_expiry_and_runtime_binding_drift(tmp_path):
    fixture = _activation_fixture(tmp_path)
    expected = fixture["expected"]
    with pytest.raises(ActivationError, match="not currently valid"):
        load_activation_receipt(
            fixture["receipt_path"],
            fixture["public_key"],
            expected=expected,
            now=NOW + dt.timedelta(days=8),
        )

    drifted = (
        replace(expected, customer_profile_id="customer-am-002"),
        replace(expected, runtime_identity_sha256=_hash("other-identities")),
        replace(expected, release_tuple_sha256=_hash("other-release")),
        replace(expected, corpus_sha256=_hash("other-corpus")),
        replace(expected, index_sha256=_hash("other-index")),
        replace(expected, provider={**expected.provider, "production_evaluation_sha256": _hash("other-evaluation")}),
    )
    for changed in drifted:
        with pytest.raises(ActivationError, match="differs from the runtime"):
            load_activation_receipt(
                fixture["receipt_path"],
                fixture["public_key"],
                expected=changed,
                now=NOW,
            )


def test_evidence_requires_every_approved_gate_and_distinct_source_artifacts(tmp_path):
    tmp_path.chmod(0o700)
    customer = "customer-am-001"
    corpus_sha256 = _hash("corpus")
    release_sha256 = _hash("release")
    evidence = _evidence(
        tmp_path / "evidence",
        customer=customer,
        mode="lexical",
        corpus_sha256=corpus_sha256,
        release_sha256=release_sha256,
    )
    first_filename = next(iter(EVIDENCE_GATES.values()))[0]
    (evidence / first_filename).unlink()
    with pytest.raises(ActivationError, match="unavailable"):
        validate_evidence_directory(
            evidence,
            customer_profile_id=customer,
            retrieval_mode="lexical",
            corpus_sha256=corpus_sha256,
            release_tuple_sha256=release_sha256,
            now=NOW,
        )

    duplicated = _evidence(
        tmp_path / "duplicated",
        customer=customer,
        mode="lexical",
        corpus_sha256=corpus_sha256,
        release_sha256=release_sha256,
        duplicate_sources=True,
    )
    with pytest.raises(ActivationError, match="cannot reuse"):
        validate_evidence_directory(
            duplicated,
            customer_profile_id=customer,
            retrieval_mode="lexical",
            corpus_sha256=corpus_sha256,
            release_tuple_sha256=release_sha256,
            now=NOW,
        )


def test_pending_gate_template_cannot_activate_production(tmp_path):
    tmp_path.chmod(0o700)
    customer = "customer-am-001"
    corpus_sha256 = _hash("corpus")
    release_sha256 = _hash("release")
    evidence = _evidence(
        tmp_path / "evidence",
        customer=customer,
        mode="lexical",
        corpus_sha256=corpus_sha256,
        release_sha256=release_sha256,
    )
    filename = EVIDENCE_GATES["owner_activation"][0]
    _write(
        evidence / filename,
        _gate_value(
            "owner_activation",
            customer=customer,
            mode="lexical",
            corpus_sha256=corpus_sha256,
            release_sha256=release_sha256,
            status="PENDING",
        ),
    )

    with pytest.raises(ActivationError, match="incomplete or out of scope"):
        validate_evidence_directory(
            evidence,
            customer_profile_id=customer,
            retrieval_mode="lexical",
            corpus_sha256=corpus_sha256,
            release_tuple_sha256=release_sha256,
            now=NOW,
        )


def test_production_evaluation_requires_large_reviewed_case_set_and_strict_metrics(tmp_path):
    tmp_path.chmod(0o700)
    corpus = CorpusBinding(
        manifest_sha256=_hash("manifest"),
        corpus_sha256=_hash("corpus"),
        index_sha256=_hash("index"),
        source_policy_file_sha256=_hash("policy-file"),
        source_policy_content_sha256=_hash("policy-content"),
    )
    path = _evaluation(tmp_path / "evaluation.json", corpus=corpus, customer="customer-am-001")
    assert _production_evaluation(
        path,
        customer_profile_id="customer-am-001",
        retrieval_mode="lexical",
        corpus=corpus,
        semantic_index_sha256=None,
        model_lock_sha256=None,
    ) == hashlib.sha256(path.read_bytes()).hexdigest()

    weak = json.loads(path.read_text(encoding="utf-8"))
    weak["case_count"] = 99
    weak["measured"]["grounded_answer_accuracy"] = 0.5
    _write(path, weak)
    with pytest.raises(ContractError, match="identity or approval differs"):
        _production_evaluation(
            path,
            customer_profile_id="customer-am-001",
            retrieval_mode="lexical",
            corpus=corpus,
            semantic_index_sha256=None,
            model_lock_sha256=None,
        )


def test_semantic_provider_requires_and_binds_exact_model_native_site_and_evaluation(tmp_path):
    tmp_path.chmod(0o700)
    lock = _write(
        tmp_path / "ate2-lock.json",
        {
            "model": {
                "model_id": "Metric-AI/armenian-text-embeddings-2-large",
                "revision": "a" * 40,
                "snapshot_tree_sha256": _hash("model-snapshot"),
            }
        },
    )
    native = _write(tmp_path / "native-site.json", {"status": "PASS_NATIVE_SITE"})
    evaluation = _write(tmp_path / "evaluation.json", {"status": "PASS_PRODUCTION_EVALUATION"})

    with pytest.raises(ActivationError, match="provider evidence is incomplete"):
        provider_binding_from_runtime(
            retrieval_mode="semantic_ate2",
            provider_tuple_sha256=_hash("provider-tuple"),
            semantic_model_lock=lock,
            semantic_index_sha256=_hash("semantic-index"),
        )

    provider = provider_binding_from_runtime(
        retrieval_mode="semantic_ate2",
        provider_tuple_sha256=_hash("provider-tuple"),
        semantic_model_lock=lock,
        semantic_index_sha256=_hash("semantic-index"),
        native_platform="linux/amd64",
        native_runtime_evidence=native,
        production_evaluation=evaluation,
    )

    assert provider["kind"] == "ate2"
    assert provider["native_platform"] == "linux/amd64"
    assert provider["model_lock_sha256"] == hashlib.sha256(lock.read_bytes()).hexdigest()
    assert provider["native_runtime_evidence_sha256"] == hashlib.sha256(native.read_bytes()).hexdigest()
    assert provider["production_evaluation_sha256"] == hashlib.sha256(evaluation.read_bytes()).hexdigest()


def test_runtime_policy_rejects_direct_approval_and_unsigned_production_metadata():
    base = {
        "A1_COPILOT_ALLOWED_COMPANY_IDS": "7",
        "A1_COPILOT_ALLOWED_USER_IDS": "23",
        "A1_COPILOT_OWNER_USER_IDS": "23",
        "A1_COPILOT_PEER_UIDS": "501",
        "A1_LEGAL_RAG_DB": "/var/lib/a1-suite/legal.sqlite3",
        "A1_LEGAL_RAG_EXPECTED_CORPUS_SHA256": "a" * 64,
        "A1_LEGAL_RAG_EXPECTED_INDEX_SHA256": "b" * 64,
    }
    with pytest.raises(ContractError, match="direct Copilot production approval flags are forbidden"):
        RuntimePolicy.from_env(
            {**base, "A1_LEGAL_RAG_MODE": "production", "A1_LEGAL_RAG_PRODUCTION_APPROVED": "true"}
        )
    with pytest.raises(ContractError, match="activation metadata is incomplete"):
        RuntimePolicy.from_env({**base, "A1_LEGAL_RAG_MODE": "production"})


def test_runtime_policy_loads_only_the_exact_signed_production_binding(tmp_path):
    tmp_path.chmod(0o700)
    current = dt.datetime.now(UTC).replace(microsecond=0)
    evidence_issued = current - dt.timedelta(days=1)
    evidence_expires = current + dt.timedelta(days=30)
    customer = "customer-am-001"
    source_policy_value = {"schema_version": 1, "sources": []}
    source_policy = _write(tmp_path / "source-policy.json", source_policy_value)
    lexical_index = tmp_path / "legal.sqlite3"
    lexical_index.write_bytes(b"value-free-production-index")
    lexical_index.chmod(0o600)
    corpus_sha256 = _hash("production-corpus")
    manifest = _write(
        tmp_path / "manifest.json",
        {
            "corpus_kind": "production",
            "corpus_sha256": corpus_sha256,
            "production_approved": True,
            "schema_version": 1,
            "source_policy_sha256": digest(source_policy_value),
        },
    )
    release_tuple = _write(tmp_path / "release-tuple.json", {"status": "SIGNED_TEST_RELEASE"})
    release = ReleaseBinding(
        tuple_sha256=hashlib.sha256(release_tuple.read_bytes()).hexdigest(),
        version="1.0.0",
        source_manifest_sha256=_hash("source-manifest"),
        source_revision="a" * 40,
    )
    corpus = CorpusBinding(
        manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
        corpus_sha256=corpus_sha256,
        index_sha256=hashlib.sha256(lexical_index.read_bytes()).hexdigest(),
        source_policy_file_sha256=hashlib.sha256(source_policy.read_bytes()).hexdigest(),
        source_policy_content_sha256=digest(source_policy_value),
    )
    policy_path = _policy(
        tmp_path / "customer-policy.json",
        customer=customer,
        issued_at=evidence_issued,
        expires_at=evidence_expires,
    )
    customer_policy = load_customer_policy(policy_path, now=current)
    evidence = validate_evidence_directory(
        _evidence(
            tmp_path / "evidence",
            customer=customer,
            mode="lexical",
            corpus_sha256=corpus.corpus_sha256,
            release_sha256=release.tuple_sha256,
            issued_at=evidence_issued,
            expires_at=evidence_expires,
        ),
        customer_profile_id=customer,
        retrieval_mode="lexical",
        corpus_sha256=corpus.corpus_sha256,
        release_tuple_sha256=release.tuple_sha256,
        now=current,
    )
    evaluation = _evaluation(tmp_path / "production-evaluation.json", corpus=corpus, customer=customer)
    provider = provider_binding_from_runtime(
        retrieval_mode="lexical",
        provider_tuple_sha256=evidence.file_sha256["provider_tuple"],
        production_evaluation=evaluation,
    )
    body = prepare_activation_body(
        customer_policy=customer_policy,
        retrieval_mode="lexical",
        release=release,
        corpus=corpus,
        provider=provider,
        evidence=evidence,
        issued_at=current - dt.timedelta(minutes=1),
        expires_at=current + dt.timedelta(days=7),
    )
    private_key = tmp_path / "private.pem"
    public_key = tmp_path / "public.pem"
    generate_activation_keypair(private_key, public_key)
    receipt = tmp_path / "receipt.json"
    write_activation_receipt(receipt, issue_activation_receipt(body, private_key_path=private_key))

    policy = RuntimePolicy.from_env(
        {
            "A1_COPILOT_ACTIVATION_PUBLIC_KEY": str(public_key),
            "A1_COPILOT_ACTIVATION_RECEIPT": str(receipt),
            "A1_COPILOT_ALLOWED_COMPANY_IDS": "7",
            "A1_COPILOT_ALLOWED_USER_IDS": "23,24",
            "A1_COPILOT_CUSTOMER_POLICY": str(policy_path),
            "A1_COPILOT_CUSTOMER_PROFILE_ID": customer,
            "A1_COPILOT_ENABLED_CHANNELS": "odoo,telegram",
            "A1_COPILOT_OWNER_USER_IDS": "23",
            "A1_COPILOT_PEER_UIDS": "501",
            "A1_COPILOT_RELEASE_PUBLIC_KEY": str(public_key),
            "A1_COPILOT_RELEASE_TUPLE": str(release_tuple),
            "A1_LEGAL_RAG_CORPUS_MANIFEST": str(manifest),
            "A1_LEGAL_RAG_DB": str(lexical_index),
            "A1_LEGAL_RAG_EXPECTED_CORPUS_SHA256": corpus.corpus_sha256,
            "A1_LEGAL_RAG_EXPECTED_INDEX_SHA256": corpus.index_sha256,
            "A1_LEGAL_RAG_MODE": "production",
            "A1_LEGAL_RAG_PRODUCTION_EVALUATION": str(evaluation),
            "A1_LEGAL_RAG_SOURCE_POLICY": str(source_policy),
        }
    )

    assert policy.legal_rag_production_approved is True
    assert policy.production_activation is not None
    assert policy.production_activation.receipt_sha256 == hashlib.sha256(receipt.read_bytes()).hexdigest()


def test_evaluation_and_model_off_modes_remain_available_without_activation_receipts():
    identities = {
        "A1_COPILOT_ALLOWED_COMPANY_IDS": "7",
        "A1_COPILOT_ALLOWED_USER_IDS": "23",
        "A1_COPILOT_OWNER_USER_IDS": "23",
        "A1_COPILOT_PEER_UIDS": "501",
    }
    model_off = RuntimePolicy.from_env(identities)
    evaluation = RuntimePolicy.from_env(
        {
            **identities,
            "A1_LEGAL_RAG_DB": "/var/lib/a1-suite/legal.sqlite3",
            "A1_LEGAL_RAG_MODE": "evaluation",
            "A1_LEGAL_RAG_EXPECTED_CORPUS_SHA256": "a" * 64,
            "A1_LEGAL_RAG_EXPECTED_INDEX_SHA256": "b" * 64,
        }
    )

    assert model_off.legal_rag_mode == "disabled"
    assert evaluation.legal_rag_mode == "evaluation"
    assert evaluation.production_activation is None


def test_customer_policy_binds_runtime_identities_and_forbids_personal_data_training(tmp_path):
    tmp_path.chmod(0o700)
    path = _policy(tmp_path / "policy.json")
    load_customer_policy(
        path,
        allowed_company_ids=frozenset({7}),
        allowed_user_ids=frozenset({23, 24}),
        owner_user_ids=frozenset({23}),
        peer_uids=frozenset({501}),
        enabled_channels=frozenset({"odoo", "telegram"}),
        expected_customer_profile_id="customer-am-001",
        now=NOW,
    )

    with pytest.raises(ActivationError, match="identity or retention policy differs"):
        load_customer_policy(
            path,
            allowed_company_ids=frozenset({8}),
            allowed_user_ids=frozenset({23, 24}),
            owner_user_ids=frozenset({23}),
            peer_uids=frozenset({501}),
            enabled_channels=frozenset({"odoo", "telegram"}),
            now=NOW,
        )

    value = json.loads(path.read_text(encoding="utf-8"))
    value["personal_data_training_allowed"] = True
    _write(path, value)
    with pytest.raises(ActivationError, match="identity or retention policy differs"):
        load_customer_policy(path, now=NOW)


def test_owner_user_must_be_an_allowed_runtime_user():
    with pytest.raises(ContractError, match="must be included"):
        RuntimePolicy.from_env(
            {
                "A1_COPILOT_ALLOWED_COMPANY_IDS": "7",
                "A1_COPILOT_ALLOWED_USER_IDS": "24",
                "A1_COPILOT_OWNER_USER_IDS": "23",
                "A1_COPILOT_PEER_UIDS": str(max(os.getuid(), 1)),
            }
        )
