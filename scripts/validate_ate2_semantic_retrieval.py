#!/usr/bin/env python3
"""Validate the fail-closed ATE-2 semantic retrieval development contract."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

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
