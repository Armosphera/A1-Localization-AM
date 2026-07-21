"""Deterministic tests for the full-domain ATE-2 benchmark contract."""

from __future__ import annotations

import copy
import hashlib
import json
import tempfile
from pathlib import Path

import pytest

from scripts import evaluate_ate2_domain_benchmark as benchmark


def _case(number: int, *, split: str, mode: str, article: str = "") -> dict:
    positive = mode != "negative"
    return {
        "id": f"case-{number:03d}",
        "split": split,
        "mode": mode,
        "domain": f"domain-{number % 12}",
        "query": f"unique query {number}",
        "source_document_id": "arlis-test-document" if positive else "",
        "expected_article_ids": [article or str(number)] if positive else [],
        "expected_refusal_reason": "source_status_not_active" if mode == "authority" else "",
    }


def _pack() -> dict:
    cases: list[dict] = []
    number = 1
    for split, mode, count in (
        ("calibration", "armenian", 8),
        ("calibration", "transliterated", 4),
        ("calibration", "negative", 6),
        ("held_out", "armenian", 14),
        ("held_out", "transliterated", 8),
        ("held_out", "negative", 6),
        ("adversarial", "authority", 4),
    ):
        for _ in range(count):
            cases.append(_case(number, split=split, mode=mode))
            number += 1
    return {
        "schema_version": 1,
        "contract_version": benchmark.CONTRACT_VERSION,
        "evaluation_id": "a1-domain-benchmark-test",
        "created_at": "2026-07-20T08:00:00Z",
        "development_only": True,
        "production_approval_effect": "none",
        "label_status": "owner_authorized_ai_processed_not_expert_verified",
        "corpus_bundle": "/private/bundle",
        "expected_bundle_id": "1" * 64,
        "source_policy": "/tracked/policy.json",
        "semantic_index": "/private/index.sqlite3",
        "semantic_index_sha256": "2" * 64,
        "model_dir": "/private/model",
        "model_lock": "/tracked/model-lock.json",
        "model_lock_sha256": "3" * 64,
        "thresholds": {
            "minimum_calibration_balanced_accuracy": 0.8,
            "minimum_held_out_armenian_recall_at_5": 0.8,
            "minimum_held_out_armenian_mrr": 0.6,
            "minimum_held_out_transliterated_recall_at_5": 0.75,
            "minimum_held_out_transliterated_mrr": 0.5,
            "minimum_held_out_negative_rejection_rate": 0.8,
            "minimum_authority_refusal_rate": 1.0,
            "maximum_cold_query_seconds": 30.0,
            "maximum_steady_query_p95_seconds": 3.0,
            "maximum_peak_rss_bytes": 6_000_000_000,
        },
        "cases": cases,
    }


def test_pack_has_exact_split_counts_and_no_label_leakage() -> None:
    pack = _pack()
    benchmark.validate_pack(pack)

    duplicate = copy.deepcopy(pack)
    duplicate["cases"][-1]["query"] = duplicate["cases"][0]["query"]
    with pytest.raises(benchmark.DomainBenchmarkError, match="query is invalid or duplicated"):
        benchmark.validate_pack(duplicate)

    leakage = copy.deepcopy(pack)
    leakage["cases"][18]["expected_article_ids"] = pack["cases"][0]["expected_article_ids"]
    with pytest.raises(benchmark.DomainBenchmarkError, match="article labels overlap"):
        benchmark.validate_pack(leakage)


def test_pack_cannot_claim_expert_or_production_approval() -> None:
    for field, value in (
        ("development_only", False),
        ("production_approval_effect", "approved"),
        ("label_status", "expert_verified"),
    ):
        pack = _pack()
        pack[field] = value
        with pytest.raises(benchmark.DomainBenchmarkError, match="non-production, non-expert"):
            benchmark.validate_pack(pack)


def test_threshold_calibration_is_deterministic_and_safety_tie_breaks_high() -> None:
    rows = [(True, 0.9), (True, 0.8), (False, 0.7), (False, 0.2)]
    first = benchmark.calibrate_threshold(rows)
    second = benchmark.calibrate_threshold(list(reversed(rows)))

    assert first == second
    assert first == {
        "threshold": 0.8,
        "balanced_accuracy": 1.0,
        "sensitivity": 1.0,
        "specificity": 1.0,
    }


def test_retrieval_metrics_cover_recall_mrr_and_ndcg() -> None:
    metrics = benchmark.retrieval_metrics([1, 3, 6, None])

    assert metrics["case_count"] == 4
    assert metrics["recall_at_1"] == 0.25
    assert metrics["recall_at_3"] == 0.5
    assert metrics["recall_at_5"] == 0.5
    assert metrics["recall_at_10"] == 0.75
    assert metrics["mrr"] == round((1 + 1 / 3 + 1 / 6) / 4, 8)
    assert metrics["ndcg_at_10"] > 0


def test_runtime_threshold_is_applied_to_relevant_rank() -> None:
    assert benchmark.thresholded_rank(3, 0.7, 0.6) == 3
    assert benchmark.thresholded_rank(3, 0.59, 0.6) is None
    assert benchmark.thresholded_rank(None, None, 0.6) is None

    with pytest.raises(benchmark.DomainBenchmarkError, match="missing relevant rank"):
        benchmark.thresholded_rank(None, 0.8, 0.6)
    with pytest.raises(benchmark.DomainBenchmarkError, match="runtime semantic threshold"):
        benchmark.thresholded_rank(1, 0.8, 1.1)


def test_benchmark_path_rejects_symbolic_links_before_resolution() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        target = root / "pack.json"
        target.write_text("{}\n", encoding="utf-8")
        linked = root / "linked-pack.json"
        linked.symlink_to(target)
        with pytest.raises(benchmark.DomainBenchmarkError, match="symbolic link"):
            benchmark._absolute_without_symlink(linked, "benchmark pack")


def test_public_summary_excludes_queries_and_case_level_labels() -> None:
    receipt = {
        "status": "PASS_FULL_DOMAIN_DEVELOPMENT_BENCHMARK",
        "benchmark_id": "a" * 64,
        "contract_version": benchmark.CONTRACT_VERSION,
        "evaluation_id": "a1-test",
        "benchmark_pack_sha256": "b" * 64,
        "benchmark_policy_sha256": "c" * 64,
        "label_set_sha256": "4" * 64,
        "thresholds_sha256": "5" * 64,
        "label_status": "owner_authorized_ai_processed_not_expert_verified",
        "corpus_bundle_id": "d" * 64,
        "runtime_corpus_sha256": "e" * 64,
        "semantic_index_sha256": "f" * 64,
        "semantic_index_document_count": 100,
        "model_id": "Metric-AI/armenian-text-embeddings-2-large",
        "model_revision": "1" * 40,
        "model_lock_sha256": "2" * 64,
        "model_snapshot_tree_sha256": "3" * 64,
        "query_normalizer": "a1-eastern-armenian-latin-v2",
        "runtime_minimum_cosine_score": 0.6,
        "case_count": 51,
        "calibration": {"balanced_accuracy": 1.0},
        "held_out_armenian": {"recall_at_5": 1.0},
        "held_out_transliterated": {"recall_at_5": 1.0},
        "held_out_negative_rejection_rate": 1.0,
        "authority_refusal_rate": 1.0,
        "gates": {"all": True},
        "pending_controls": ["expert_benchmark_label_review"],
        "case_results": [{"id": "private-case", "query": "must not escape"}],
        "production_approved": False,
        "production_approval_effect": "none",
    }
    runtime = {
        "benchmark_id": "a" * 64,
        "measurements": {"steady_query_p95_seconds": 0.2},
        "production_approval_effect": "none",
    }

    summary = benchmark.build_public_summary(receipt, runtime)

    assert summary["case_level_details_excluded"] is True
    assert "case_results" not in summary
    assert "must not escape" not in json.dumps(summary)
    assert summary["private_receipt_sha256"] == hashlib.sha256(benchmark._canonical_json(receipt)).hexdigest()


def test_invalid_thresholds_and_insufficient_domain_coverage_are_rejected() -> None:
    pack = _pack()
    pack["thresholds"]["minimum_held_out_armenian_mrr"] = 1.1
    with pytest.raises(benchmark.DomainBenchmarkError, match="thresholds differ from the locked policy"):
        benchmark.validate_pack(pack)

    pack = _pack()
    for case in pack["cases"]:
        case["domain"] = "tax"
    with pytest.raises(benchmark.DomainBenchmarkError, match="at least ten"):
        benchmark.validate_pack(pack)
