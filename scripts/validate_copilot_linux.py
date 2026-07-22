#!/usr/bin/env python3
"""Fail-closed validator for the A1 Copilot Linux development runtime."""

from __future__ import annotations

import hashlib
import os
import re
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "services/a1_copilot_gateway"
CERT_ROOT = ROOT / "packaging/copilot_linux_cert"
sys.path.insert(0, str(SERVICE_ROOT))
sys.path.insert(0, str(ROOT))

from a1_copilot_gateway.linux_certification import (  # noqa: E402
    load_linux_certification_lock,
    service_tree_sha256,
)

from rag.engine.ate2_semantic_retrieval import load_ate2_lock  # noqa: E402
from rag.engine.legal_rag_engine import create_index, evaluate, load_corpus  # noqa: E402
from scripts.run_copilot_linux_certification import validate_support_files  # noqa: E402
from scripts.validate_ate2_semantic_retrieval import (  # noqa: E402
    domain_evaluation_release_summary,
    load_domain_evaluation_summary,
)

HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")
EXPECTED_MATRIX_RECEIPT_SHA256 = "a037f273afe28fe4519f8d439baf100a5c97f208350fd93a109dacbe067886ba"


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        info = os.lstat(path)
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ValueError("Copilot development lock cannot be loaded") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or not isinstance(payload, dict):
        raise ValueError("Copilot development lock is unsafe")
    return payload


def validate(root: Path = ROOT) -> list[str]:
    problems: list[str] = []
    service_root = root / "services/a1_copilot_gateway"
    cert_root = root / "packaging/copilot_linux_cert"
    try:
        lock, lock_sha256 = load_linux_certification_lock(
            cert_root / "lock.json",
            cert_root / "lock.sha256",
            service_root=service_root,
        )
        if root == ROOT:
            validate_support_files(lock=lock)
    except Exception as exc:
        return [f"Copilot Linux lock or support files are invalid: {exc}"]
    try:
        development = _read_yaml(root / "release/copilot_gateway_development.yml")
    except ValueError as exc:
        return [str(exc)]
    policy_path = root / "data/governance/legal_rag_source_policy_v1.json"
    acquisition_authorization_path = root / "data/governance/legal_source_development_authorization.json"
    acquisition_policy_path = root / "data/governance/legal_source_development_policy.json"
    terms_registry_path = root / "data/governance/legal_source_terms_registry_v1.json"
    rights_capture_spec_path = root / "data/governance/legal_source_rights_capture_v1.json"
    rights_evidence_path = root / "data/governance/legal_source_rights_evidence_v1.json"
    manifest_path = root / "rag/fixtures/legal_corpus_v1/manifest.json"
    evaluation_path = root / "rag/evaluations/legal_retrieval_contract_v1.json"
    semantic_lock_path = root / "data/governance/ate2_legal_semantic_lock_v1.json"
    try:
        snapshot = load_corpus(manifest_path, policy_path)
        with tempfile.TemporaryDirectory(prefix="a1-copilot-contract-") as temporary:
            database = Path(temporary) / "legal.sqlite3"
            create_index(database, snapshot.documents, snapshot.metadata)
            evaluation = evaluate(database, evaluation_path)
    except Exception as exc:
        return [f"Copilot legal corpus contract is invalid: {exc}"]
    try:
        semantic_lock, semantic_lock_sha256 = load_ate2_lock(semantic_lock_path)
        domain_summary = load_domain_evaluation_summary(root, model_lock_sha256=semantic_lock_sha256)
    except Exception as exc:
        return [f"Copilot semantic retrieval contract is invalid: {exc}"]
    expected = {
        "schema_version": 1,
        "release_boundary": {
            "base_tag": "v1.0.0",
            "included_in_base_images": False,
            "production_approved": False,
            "promotion_requires_separate_signed_tuple": True,
        },
        "gateway": {
            "name": "a1_copilot_gateway",
            "version": "0.4.0",
            "transport": "unix_domain_socket_only",
            "network_listener_present": False,
            "model_required": False,
            "external_channels_enabled": False,
        },
        "corpus_contract": {
            "schema_version": 1,
            "status": "pass_synthetic_contract_only",
            "source_policy": "data/governance/legal_rag_source_policy_v1.json",
            "source_policy_file_sha256": hashlib.sha256(policy_path.read_bytes()).hexdigest(),
            "source_policy_content_sha256": snapshot.metadata["source_policy_sha256"],
            "fixture_manifest": "rag/fixtures/legal_corpus_v1/manifest.json",
            "fixture_manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            "fixture_corpus_sha256": snapshot.metadata["corpus_sha256"],
            "fixture_document_count": snapshot.metadata["document_count"],
            "evaluation": "rag/evaluations/legal_retrieval_contract_v1.json",
            "evaluation_sha256": hashlib.sha256(evaluation_path.read_bytes()).hexdigest(),
            "evaluation_case_count": evaluation["case_count"],
            "evaluation_status": "pass_synthetic_contract_evaluation",
            "production_approval_effect": "none",
            "production_corpus_present": False,
        },
        "semantic_retrieval": {
            "status": "implemented_exact_ate2_candidate_runtime_domain_development_pass",
            "role": "candidate_generation_and_ranking_only",
            "model_lock": "data/governance/ate2_legal_semantic_lock_v1.json",
            "model_lock_sha256": semantic_lock_sha256,
            "model_id": semantic_lock["model"]["model_id"],
            "model_revision": semantic_lock["model"]["revision"],
            "model_license": semantic_lock["model"]["license"],
            "embedding_dimension": semantic_lock["embedding"]["dimension"],
            "minimum_cosine_score": semantic_lock["embedding"]["minimum_cosine_score"],
            "minimum_cosine_score_status": semantic_lock["release_controls"]["minimum_cosine_score_status"],
            "query_prefix": semantic_lock["embedding"]["query_prefix"],
            "passage_prefix": semantic_lock["embedding"]["passage_prefix"],
            "pooling": semantic_lock["embedding"]["pooling"],
            "normalization": semantic_lock["embedding"]["normalization"],
            "query_normalizer": "a1-eastern-armenian-latin-v2",
            "local_files_only": True,
            "silent_model_substitution": False,
            "authority_and_temporal_gates_after_retrieval": True,
            "bundled_model_snapshot_present": False,
            "runtime_architecture_certifications": [],
            "full_domain_development_evaluation_passed": True,
            "full_armenian_accounting_tax_production_evaluation_passed": False,
            "provider_tuple_signed": False,
            "production_enabled": False,
        },
        "semantic_domain_evaluation": domain_evaluation_release_summary(domain_summary),
        "semantic_linux_certification": {
            "status": "pass_exact_model_arm64_native_amd64_emulated_candidate",
            "lock": "packaging/copilot_semantic_linux/lock.json",
            "lock_sha256": "b4c7b24a931db1b1cc3439bfa03fe7119a07fdf97f3a8126c2187d76951dc718",
            "model_snapshot_materialized_outside_git": True,
            "arm64_execution": "native",
            "arm64_receipt_sha256": "d2e44bc487496650fc5196978b6addbd2857117687f1ccd0a8dfffeab2c02fa7",
            "amd64_execution": "emulated",
            "amd64_receipt_sha256": "62b94df05e0dc64017ddef5413f2c7b2aecb8f116b7ede6d4435686cdc5a8cbb",
            "native_amd64_required_for_cross_architecture_promotion": True,
            "full_domain_development_evaluation_passed": True,
            "full_armenian_accounting_tax_production_evaluation_passed": False,
            "production_approval_effect": "none",
            "production_enabled": False,
        },
        "acquisition_contract": {
            "schema_version": 1,
            "status": "pass_protected_foundation_with_rights_evidence_hold",
            "authorization": "data/governance/legal_source_development_authorization.json",
            "authorization_sha256": hashlib.sha256(acquisition_authorization_path.read_bytes()).hexdigest(),
            "policy": "data/governance/legal_source_development_policy.json",
            "policy_sha256": hashlib.sha256(acquisition_policy_path.read_bytes()).hexdigest(),
            "terms_registry": "data/governance/legal_source_terms_registry_v1.json",
            "terms_registry_sha256": hashlib.sha256(terms_registry_path.read_bytes()).hexdigest(),
            "rights_capture_spec": "data/governance/legal_source_rights_capture_v1.json",
            "rights_capture_spec_sha256": hashlib.sha256(rights_capture_spec_path.read_bytes()).hexdigest(),
            "rights_evidence": "data/governance/legal_source_rights_evidence_v1.json",
            "rights_evidence_sha256": hashlib.sha256(rights_evidence_path.read_bytes()).hexdigest(),
            "protected_content_sources": ["arlis", "src-tax-customs"],
            "metadata_only_sources": ["datalex", "accountant-am"],
            "transient_retry_attempts": 3,
            "atomic_owner_only_storage": True,
            "source_body_may_enter_git": False,
            "metadata_only_body_persisted": False,
            "source_specific_terms_complete": True,
            "commercial_corpus_rights_cleared": False,
            "robots_grant_reuse_rights": False,
            "production_corpus_present": False,
            "production_enabled": False,
        },
        "linux_certification": {
            "status": "pass_model_off_native_linux_matrix",
            "lock": "packaging/copilot_linux_cert/lock.json",
            "lock_sha256": lock_sha256,
            "service_tree_sha256": service_tree_sha256(service_root),
            "matrix_receipt_sha256": EXPECTED_MATRIX_RECEIPT_SHA256,
            "platforms": ["linux/amd64", "linux/arm64"],
            "generic_value_free_evidence_present": True,
            "network_operation_attempted": False,
            "model_operation_attempted": False,
            "provider_operation_attempted": False,
            "private_data_emitted": False,
            "provider_tuple_signed": False,
            "production_enabled": False,
        },
        "deployment": {
            "launcher": "/opt/a1-suite/copilot/bin/a1-copilot-gateway",
            "service": "packaging/systemd/a1-suite-copilot-gateway.service",
            "environment_contract": "packaging/systemd/a1-suite-copilot-gateway.env.example",
            "service_user": "a1-copilot",
            "service_group": "a1-suite",
            "ip_networking": "denied",
            "unix_socket_only": True,
        },
        "activation_certifier": {
            "schema_version": 1,
            "status": "implemented_fail_closed_no_production_receipt",
            "script": "scripts/copilot_activation.py",
            "signature_algorithm": "Ed25519",
            "receipt_max_validity_days": 31,
            "evidence_max_validity_days": 366,
            "required_evidence_gates": [
                "armenian_h2",
                "commercial_corpus_rights",
                "customer_policy",
                "expert_review",
                "legal_answer_evaluation",
                "native_linux_site",
                "owner_activation",
                "production_corpus_review",
                "provider_tuple",
            ],
            "customer_identity_exact": True,
            "release_tuple_exact": True,
            "production_corpus_exact": True,
            "provider_runtime_exact": True,
            "direct_boolean_approval_allowed": False,
            "signed_production_receipt_present": False,
            "production_enabled": False,
        },
        "activation_gates": {
            "armenian_h2": "required",
            "commercial_corpus_rights": "required",
            "production_corpus_review": "required",
            "legal_answer_evaluation": "required",
            "expert_accounting_tax_review": "required",
            "native_linux_customer_site": "required",
            "owner_activation": "required",
            "exact_ate2_model_snapshot_and_semantic_index": "required_for_semantic_mode",
            "ate2_native_linux_runtime_certification": "required_for_semantic_mode",
            "full_armenian_accounting_tax_production_evaluation": "required",
            "provider_tuple_signature": "required",
            "customer_identity_and_retention_policy": "required",
            "telegram_registration": "optional_separate_gate",
            "whatsapp_registration": "optional_separate_gate",
            "all_currently_satisfied": False,
        },
    }
    if development != expected:
        problems.append("Copilot development lock is stale or overclaims production readiness")
    if lock["service_tree_sha256"] != expected["linux_certification"]["service_tree_sha256"]:
        problems.append("Copilot Linux lock and current service tree differ")
    if not HEX64_RE.fullmatch(str(expected["linux_certification"]["matrix_receipt_sha256"])):
        problems.append("Copilot Linux matrix receipt identity is invalid")
    launcher = service_root / "bin/a1-copilot-gateway"
    try:
        launcher_info = os.lstat(launcher)
    except OSError:
        problems.append("Copilot launcher is missing")
    else:
        if stat.S_ISLNK(launcher_info.st_mode) or not stat.S_ISREG(launcher_info.st_mode) or stat.S_IMODE(
            launcher_info.st_mode
        ) != 0o755:
            problems.append("Copilot launcher mode is invalid")
    return problems


def main() -> int:
    problems = validate()
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}", file=sys.stderr)
        return 1
    print("PASS: Copilot model-off native-Linux development runtime is exact and fail-closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
