#!/usr/bin/env python3
"""Validate the fail-closed ATE-2 semantic retrieval development contract."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DOMAIN_EVALUATION_PATH = "data/governance/ate2_domain_benchmark_result_v1.json"
DOMAIN_EVALUATION_SHA256 = "3c4d21fd54e883c649e26cd0e3385420560cc2b8e1c3d11e5b56c74dab579b5c"
DOMAIN_LABEL_SET_SHA256 = "5d75e252d2e14b05c3be66e0a7b554d100431f15c8c720bef462807c51467ba9"
DOMAIN_THRESHOLDS_SHA256 = "4935c47154925f4adb8c4f60f3a50daafe5b9242c3c2ee392efc9db6c7fea22e"
DOMAIN_PENDING_CONTROLS = [
    "customer_specific_policy_and_retention",
    "expert_benchmark_label_review",
    "human_exact_corpus_review",
    "native_amd64_exact_model_benchmark",
    "production_corpus_commercial_rights",
    "production_legal_status_review",
    "reconcile_arlis_amendments_after_2026-02-17",
    "signed_production_provider_tuple",
]
DOMAIN_GATE_KEYS = {
    "authority_refusal_rate",
    "calibration_balanced_accuracy",
    "cold_query_seconds",
    "held_out_armenian_mrr",
    "held_out_armenian_recall_at_5",
    "held_out_negative_rejection_rate",
    "held_out_transliterated_mrr",
    "held_out_transliterated_recall_at_5",
    "peak_rss_bytes",
    "steady_query_p95_seconds",
}
DOMAIN_SUMMARY_KEYS = {
    "authority_refusal_rate",
    "benchmark_id",
    "benchmark_pack_sha256",
    "benchmark_policy_sha256",
    "calibration",
    "case_count",
    "case_level_details_excluded",
    "contract_version",
    "corpus_bundle_id",
    "development_only",
    "evaluation_id",
    "gates",
    "held_out_armenian",
    "held_out_negative_rejection_rate",
    "held_out_transliterated",
    "label_set_sha256",
    "label_status",
    "model_id",
    "model_lock_sha256",
    "model_revision",
    "model_snapshot_tree_sha256",
    "pending_controls",
    "private_receipt_sha256",
    "private_runtime_receipt_sha256",
    "production_approval_effect",
    "production_approved",
    "query_normalizer",
    "runtime",
    "runtime_corpus_sha256",
    "runtime_minimum_cosine_score",
    "schema_version",
    "semantic_index_document_count",
    "semantic_index_sha256",
    "status",
    "thresholds_sha256",
}

EXPECTED_SEMANTIC_LINUX = {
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
}

from rag.engine.ate2_semantic_retrieval import load_ate2_lock  # noqa: E402


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("ATE-2 domain summary contains a duplicate key")
        value[key] = item
    return value


def _sha256(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(character in "0123456789abcdef" for character in value)


def _contains_private_case_fields(value: Any) -> bool:
    if isinstance(value, dict):
        if {"query", "cases", "case_results", "expected_article_ids", "source_document_id"} & set(value):
            return True
        return any(_contains_private_case_fields(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_private_case_fields(item) for item in value)
    return False


def load_domain_evaluation_summary(root: Path, *, model_lock_sha256: str) -> dict[str, Any]:
    path = root / DOMAIN_EVALUATION_PATH
    try:
        info = os.lstat(path)
        raw = path.read_bytes()
    except OSError as exc:
        raise ValueError("ATE-2 domain evaluation summary cannot be loaded") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_mode & 0o022 or not 0 < len(raw) <= 128 * 1024:
        raise ValueError("ATE-2 domain evaluation summary is unsafe")
    if hashlib.sha256(raw).hexdigest() != DOMAIN_EVALUATION_SHA256:
        raise ValueError("ATE-2 domain evaluation summary hash differs")
    try:
        summary = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("ATE-2 domain evaluation summary is invalid JSON") from exc
    if not isinstance(summary, dict) or set(summary) != DOMAIN_SUMMARY_KEYS:
        raise ValueError("ATE-2 domain evaluation summary fields differ")
    policy_sha256 = hashlib.sha256(
        (root / "data/governance/ate2_domain_benchmark_policy_v1.json").read_bytes()
    ).hexdigest()
    if (
        summary["schema_version"] != 1
        or summary["contract_version"] != "0.1.0-dev"
        or summary["status"] != "PASS_FULL_DOMAIN_DEVELOPMENT_BENCHMARK"
        or summary["case_count"] != 51
        or summary["case_level_details_excluded"] is not True
        or summary["development_only"] is not True
        or summary["production_approved"] is not False
        or summary["production_approval_effect"] != "none"
        or summary["label_status"] != "owner_authorized_ai_processed_not_expert_verified"
        or summary["label_set_sha256"] != DOMAIN_LABEL_SET_SHA256
        or summary["thresholds_sha256"] != DOMAIN_THRESHOLDS_SHA256
        or summary["benchmark_policy_sha256"] != policy_sha256
        or summary["model_lock_sha256"] != model_lock_sha256
        or summary["model_id"] != "Metric-AI/armenian-text-embeddings-2-large"
        or summary["model_revision"] != "49cbcc0eca0e8c1b452f8d44c47b9d12ac892ebe"
        or summary["model_snapshot_tree_sha256"]
        != "ff25d9abf04978448ef2644fd211494aef1e8f8ab81273ad2c49cc912aa94562"
        or summary["query_normalizer"] != "a1-eastern-armenian-latin-v2"
        or summary["runtime_minimum_cosine_score"] != 0.6
        or summary["semantic_index_document_count"] != 1692
        or summary["pending_controls"] != DOMAIN_PENDING_CONTROLS
        or summary["gates"] != {key: True for key in sorted(DOMAIN_GATE_KEYS)}
        or _contains_private_case_fields(summary)
        or not all(
            _sha256(summary[field])
            for field in (
                "benchmark_id",
                "benchmark_pack_sha256",
                "corpus_bundle_id",
                "private_receipt_sha256",
                "private_runtime_receipt_sha256",
                "runtime_corpus_sha256",
                "semantic_index_sha256",
            )
        )
    ):
        raise ValueError("ATE-2 domain evaluation summary identity or safety boundary differs")
    armenian = summary["held_out_armenian"]
    transliterated = summary["held_out_transliterated"]
    calibration = summary["calibration"]
    runtime = summary["runtime"]
    if (
        not isinstance(armenian, dict)
        or armenian.get("case_count") != 14
        or armenian.get("recall_at_5", 0) < 0.8
        or armenian.get("mrr", 0) < 0.6
        or not isinstance(transliterated, dict)
        or transliterated.get("case_count") != 9
        or transliterated.get("recall_at_5", 0) < 0.75
        or transliterated.get("mrr", 0) < 0.5
        or summary["held_out_negative_rejection_rate"] < 0.8
        or summary["authority_refusal_rate"] != 1.0
        or not isinstance(calibration, dict)
        or calibration.get("balanced_accuracy", 0) < 0.8
        or not isinstance(runtime, dict)
        or runtime.get("cold_query_seconds", float("inf")) > 30.0
        or runtime.get("steady_query_p95_seconds", float("inf")) > 3.0
        or runtime.get("peak_rss_bytes", float("inf")) > 6_000_000_000
    ):
        raise ValueError("ATE-2 domain evaluation metrics do not pass the frozen policy")
    return summary


def domain_evaluation_release_summary(summary: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": "pass_full_domain_development_benchmark",
        "summary": DOMAIN_EVALUATION_PATH,
        "summary_sha256": DOMAIN_EVALUATION_SHA256,
        "benchmark_id": summary["benchmark_id"],
        "case_count": summary["case_count"],
        "label_set_sha256": summary["label_set_sha256"],
        "thresholds_sha256": summary["thresholds_sha256"],
        "query_normalizer": summary["query_normalizer"],
        "runtime_minimum_cosine_score": summary["runtime_minimum_cosine_score"],
        "held_out_armenian_recall_at_5": summary["held_out_armenian"]["recall_at_5"],
        "held_out_armenian_mrr": summary["held_out_armenian"]["mrr"],
        "held_out_transliterated_recall_at_5": summary["held_out_transliterated"]["recall_at_5"],
        "held_out_transliterated_mrr": summary["held_out_transliterated"]["mrr"],
        "held_out_negative_rejection_rate": summary["held_out_negative_rejection_rate"],
        "authority_refusal_rate": summary["authority_refusal_rate"],
        "case_level_details_committed": False,
        "expert_benchmark_label_reviewed": False,
        "full_domain_development_evaluation_passed": True,
        "full_armenian_accounting_tax_production_evaluation_passed": False,
        "production_approval_effect": "none",
        "production_enabled": False,
    }


def validate(root: Path = ROOT) -> list[str]:
    problems: list[str] = []
    lock_path = root / "data/governance/ate2_legal_semantic_lock_v1.json"
    release_path = root / "release/copilot_gateway_development.yml"
    try:
        lock, lock_sha256 = load_ate2_lock(lock_path)
        release = yaml.safe_load(release_path.read_text(encoding="utf-8"))
        domain_summary = load_domain_evaluation_summary(root, model_lock_sha256=lock_sha256)
    except Exception as exc:
        return [f"ATE-2 semantic contract cannot be loaded: {exc}"]
    expected = {
        "status": "implemented_exact_ate2_candidate_runtime_domain_development_pass",
        "role": "candidate_generation_and_ranking_only",
        "model_lock": "data/governance/ate2_legal_semantic_lock_v1.json",
        "model_lock_sha256": lock_sha256,
        "model_id": lock["model"]["model_id"],
        "model_revision": lock["model"]["revision"],
        "model_license": lock["model"]["license"],
        "embedding_dimension": lock["embedding"]["dimension"],
        "minimum_cosine_score": lock["embedding"]["minimum_cosine_score"],
        "minimum_cosine_score_status": lock["release_controls"]["minimum_cosine_score_status"],
        "query_prefix": lock["embedding"]["query_prefix"],
        "passage_prefix": lock["embedding"]["passage_prefix"],
        "pooling": lock["embedding"]["pooling"],
        "normalization": lock["embedding"]["normalization"],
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
    }
    if not isinstance(release, dict) or release.get("semantic_retrieval") != expected:
        problems.append("ATE-2 semantic release lock is stale or overclaims readiness")
    if release.get("semantic_domain_evaluation") != domain_evaluation_release_summary(domain_summary):
        problems.append("ATE-2 full-domain development benchmark summary is stale or overclaims readiness")
    if release.get("semantic_linux_certification") != EXPECTED_SEMANTIC_LINUX:
        problems.append("ATE-2 semantic Linux certification summary is stale or overclaims readiness")
    semantic_linux_lock = root / EXPECTED_SEMANTIC_LINUX["lock"]
    if (
        not semantic_linux_lock.is_file()
        or hashlib.sha256(semantic_linux_lock.read_bytes()).hexdigest() != EXPECTED_SEMANTIC_LINUX["lock_sha256"]
    ):
        problems.append("ATE-2 semantic Linux certification lock differs")
    if (root / "services/a1_copilot_gateway/VERSION").read_text(encoding="utf-8").strip() != "0.4.0":
        problems.append("Copilot gateway version does not identify the semantic candidate")
    if lock["release_controls"]["model_can_generate_answers"] is not False:
        problems.append("ATE-2 is not limited to candidate retrieval")
    if lock["release_controls"]["customer_production_enabled"] is not False:
        problems.append("ATE-2 customer production must remain disabled")
    if hashlib.sha256(lock_path.read_bytes()).hexdigest() != lock_sha256:
        problems.append("ATE-2 lock hash is unstable")
    return problems


def main() -> int:
    problems = validate()
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}", file=sys.stderr)
        return 1
    print("PASS: exact ATE-2 candidate is retrieval-only and production-disabled")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
