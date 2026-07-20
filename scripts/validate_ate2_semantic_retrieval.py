#!/usr/bin/env python3
"""Validate the fail-closed ATE-2 semantic retrieval development contract."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EXPECTED_SEMANTIC_LINUX = {
    "status": "pass_exact_model_arm64_native_amd64_emulated_candidate",
    "lock": "packaging/copilot_semantic_linux/lock.json",
    "lock_sha256": "58bd1b2aca8414bfea3c732c44628663e34a66908679918ba911f5e9bc8506cc",
    "model_snapshot_materialized_outside_git": True,
    "arm64_execution": "native",
    "arm64_receipt_sha256": "ded85e91a48980928a66d1397affe5d6c4fab1bf2ca0dbf2d396e614eb7412a0",
    "amd64_execution": "emulated",
    "amd64_receipt_sha256": "631d2a3dff53ec948c5b997ef81dc196cb6bb209cd9e0f6f0115162f3a7365ef",
    "native_amd64_required_for_cross_architecture_promotion": True,
    "full_domain_evaluation_passed": False,
    "production_approval_effect": "none",
    "production_enabled": False,
}

from rag.engine.ate2_semantic_retrieval import load_ate2_lock  # noqa: E402


def validate(root: Path = ROOT) -> list[str]:
    problems: list[str] = []
    lock_path = root / "data/governance/ate2_legal_semantic_lock_v1.json"
    release_path = root / "release/copilot_gateway_development.yml"
    try:
        lock, lock_sha256 = load_ate2_lock(lock_path)
        release = yaml.safe_load(release_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"ATE-2 semantic contract cannot be loaded: {exc}"]
    expected = {
        "status": "implemented_exact_ate2_candidate_runtime_and_domain_hold",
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
        "query_normalizer": "transliterate-1.10.2-conservative-latin-armenian-v1",
        "local_files_only": True,
        "silent_model_substitution": False,
        "authority_and_temporal_gates_after_retrieval": True,
        "bundled_model_snapshot_present": False,
        "runtime_architecture_certifications": [],
        "full_armenian_accounting_tax_evaluation_passed": False,
        "provider_tuple_signed": False,
        "production_enabled": False,
    }
    if not isinstance(release, dict) or release.get("semantic_retrieval") != expected:
        problems.append("ATE-2 semantic release lock is stale or overclaims readiness")
    if release.get("semantic_linux_certification") != EXPECTED_SEMANTIC_LINUX:
        problems.append("ATE-2 semantic Linux certification summary is stale or overclaims readiness")
    semantic_linux_lock = root / EXPECTED_SEMANTIC_LINUX["lock"]
    if (
        not semantic_linux_lock.is_file()
        or hashlib.sha256(semantic_linux_lock.read_bytes()).hexdigest() != EXPECTED_SEMANTIC_LINUX["lock_sha256"]
    ):
        problems.append("ATE-2 semantic Linux certification lock differs")
    if (root / "services/a1_copilot_gateway/VERSION").read_text(encoding="utf-8").strip() != "0.3.0":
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
