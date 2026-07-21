#!/usr/bin/env python3
"""Evaluate exact ATE-2 retrieval on a protected Armenian accounting/tax benchmark."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import resource
import stat
import statistics
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag.engine.ate2_semantic_retrieval import (  # noqa: E402
    EXPECTED_QUERY_NORMALIZER,
    MAX_RESULTS,
    SQLiteATE2SemanticRetriever,
    inspect_semantic_index,
    load_ate2_lock,
)
from rag.engine.legal_rag_engine import answer, create_index, load_corpus  # noqa: E402
from scripts.build_legal_rag_domain_corpus import verify_domain_corpus  # noqa: E402

CONTRACT_VERSION = "0.1.0-dev"
DEFAULT_OUTPUT_ROOT = ROOT / "private" / "legal_benchmarks" / "results"
POLICY_PATH = ROOT / "data" / "governance" / "ate2_domain_benchmark_policy_v1.json"
SAFE_ID_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789._-")
SHA256_CHARS = frozenset("0123456789abcdef")
PACK_KEYS = {
    "schema_version",
    "contract_version",
    "evaluation_id",
    "created_at",
    "development_only",
    "production_approval_effect",
    "label_status",
    "corpus_bundle",
    "expected_bundle_id",
    "source_policy",
    "semantic_index",
    "semantic_index_sha256",
    "model_dir",
    "model_lock",
    "model_lock_sha256",
    "thresholds",
    "cases",
}
CASE_KEYS = {
    "id",
    "split",
    "mode",
    "domain",
    "query",
    "source_document_id",
    "expected_article_ids",
    "expected_refusal_reason",
}
THRESHOLD_KEYS = {
    "minimum_calibration_balanced_accuracy",
    "minimum_held_out_armenian_recall_at_5",
    "minimum_held_out_armenian_mrr",
    "minimum_held_out_transliterated_recall_at_5",
    "minimum_held_out_transliterated_mrr",
    "minimum_held_out_negative_rejection_rate",
    "minimum_authority_refusal_rate",
    "maximum_cold_query_seconds",
    "maximum_steady_query_p95_seconds",
    "maximum_peak_rss_bytes",
}
MODES = frozenset({"armenian", "transliterated", "negative", "authority"})
SPLITS = frozenset({"calibration", "held_out", "adversarial"})
EXPECTED_MINIMUM_CASE_COUNTS = {
    "adversarial.authority": 4,
    "calibration.armenian": 8,
    "calibration.negative": 6,
    "calibration.transliterated": 4,
    "held_out.armenian": 14,
    "held_out.negative": 6,
    "held_out.transliterated": 8,
}
EXPECTED_THRESHOLDS = {
    "maximum_cold_query_seconds": 30.0,
    "maximum_peak_rss_bytes": 6_000_000_000,
    "maximum_steady_query_p95_seconds": 3.0,
    "minimum_authority_refusal_rate": 1.0,
    "minimum_calibration_balanced_accuracy": 0.8,
    "minimum_held_out_armenian_mrr": 0.6,
    "minimum_held_out_armenian_recall_at_5": 0.8,
    "minimum_held_out_negative_rejection_rate": 0.8,
    "minimum_held_out_transliterated_mrr": 0.5,
    "minimum_held_out_transliterated_recall_at_5": 0.75,
}
EXPECTED_CONTROLS = {
    "calibration_and_held_out_article_overlap_allowed": False,
    "external_source_text_may_enter_git": False,
    "headline_metrics_use_locked_runtime_threshold": True,
    "machine_unreviewed_source_may_be_answer_active": False,
    "model_may_generate_or_approve_answers": False,
    "production_approval_effect": "none",
    "query_text_may_enter_value_free_receipt": False,
}


class DomainBenchmarkError(RuntimeError):
    """The benchmark pack, model evidence, or result is not trustworthy."""


@dataclass(frozen=True)
class BenchmarkResult:
    path: Path
    benchmark_id: str
    status: str
    case_count: int
    passed: bool


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DomainBenchmarkError("JSON contains a duplicate key")
        result[key] = value
    return result


def _load_json(path: Path, *, maximum: int = 16 * 1024 * 1024) -> dict[str, Any]:
    try:
        info = os.lstat(path)
        raw = path.read_bytes()
    except OSError as exc:
        raise DomainBenchmarkError(f"could not load {path.name}") from exc
    if path.is_symlink() or not path.is_file() or not 0 < len(raw) <= maximum or info.st_mode & 0o022:
        raise DomainBenchmarkError(f"{path.name} is unsafe, writable, or too large")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise DomainBenchmarkError(f"{path.name} is invalid JSON") from exc
    if not isinstance(value, dict):
        raise DomainBenchmarkError(f"{path.name} must contain one object")
    return value


def _canonical_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value)).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise DomainBenchmarkError(f"could not hash {path.name}") from exc
    return digest.hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise DomainBenchmarkError(message)


def _safe_id(value: Any) -> bool:
    return isinstance(value, str) and 3 <= len(value) <= 127 and value[0].isalnum() and set(value) <= SAFE_ID_CHARS


def _sha256(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and set(value) <= SHA256_CHARS


def _exact_keys(value: dict[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    _require(not missing and not extra, f"{label} fields differ: missing={missing}, extra={extra}")


def _resolve(pack_path: Path, value: Any, label: str, *, directory: bool = False) -> Path:
    _require(isinstance(value, str) and value and len(value) <= 4096 and "\x00" not in value, f"{label} path is invalid")
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = pack_path.parent / candidate
    _require(not candidate.is_symlink(), f"{label} cannot be a symbolic link")
    try:
        path = candidate.resolve(strict=True)
    except OSError as exc:
        raise DomainBenchmarkError(f"{label} is unavailable") from exc
    _require(path.is_dir() if directory else path.is_file(), f"{label} has the wrong type")
    return path


def _absolute_without_symlink(path: Path, label: str) -> Path:
    absolute = path.expanduser().absolute()
    try:
        info = os.lstat(absolute)
    except FileNotFoundError:
        return absolute
    except OSError as exc:
        raise DomainBenchmarkError(f"{label} path cannot be inspected") from exc
    _require(not stat.S_ISLNK(info.st_mode), f"{label} cannot be a symbolic link")
    return absolute


def _benchmark_policy() -> dict[str, Any]:
    policy = _load_json(POLICY_PATH)
    expected_keys = {
        "schema_version",
        "policy_id",
        "model_id",
        "model_revision",
        "query_normalizer",
        "minimum_total_case_count",
        "minimum_domain_count",
        "minimum_case_counts",
        "thresholds",
        "controls",
        "production_enabled",
    }
    _exact_keys(policy, expected_keys, "benchmark policy")
    _require(
        policy["schema_version"] == 1
        and policy["policy_id"] == "a1-ate2-accounting-tax-domain-benchmark-v1"
        and policy["model_id"] == "Metric-AI/armenian-text-embeddings-2-large"
        and policy["model_revision"] == "49cbcc0eca0e8c1b452f8d44c47b9d12ac892ebe"
        and policy["query_normalizer"] == "a1-eastern-armenian-latin-v2"
        and policy["minimum_total_case_count"] == 48
        and policy["minimum_domain_count"] == 10
        and policy["minimum_case_counts"] == EXPECTED_MINIMUM_CASE_COUNTS
        and policy["thresholds"] == EXPECTED_THRESHOLDS
        and policy["controls"] == EXPECTED_CONTROLS
        and policy["production_enabled"] is False,
        "benchmark policy identity differs",
    )
    _exact_keys(policy["thresholds"], THRESHOLD_KEYS, "benchmark policy thresholds")
    return policy


def validate_pack(pack: dict[str, Any]) -> None:
    policy = _benchmark_policy()
    _exact_keys(pack, PACK_KEYS, "benchmark pack")
    _require(pack["schema_version"] == 1 and pack["contract_version"] == CONTRACT_VERSION, "benchmark pack version differs")
    _require(_safe_id(pack["evaluation_id"]), "benchmark evaluation id is invalid")
    _require(isinstance(pack["created_at"], str) and len(pack["created_at"]) <= 64, "benchmark created_at is invalid")
    try:
        created_at = dt.datetime.fromisoformat(pack["created_at"].replace("Z", "+00:00"))
    except ValueError as exc:
        raise DomainBenchmarkError("benchmark created_at is invalid") from exc
    _require(created_at.tzinfo is not None and created_at.utcoffset() is not None, "benchmark created_at requires a timezone")
    _require(
        pack["development_only"] is True
        and pack["production_approval_effect"] == "none"
        and pack["label_status"] == "owner_authorized_ai_processed_not_expert_verified",
        "benchmark pack must remain a non-production, non-expert development artifact",
    )
    _require(_sha256(pack["expected_bundle_id"]) and _sha256(pack["semantic_index_sha256"]) and _sha256(pack["model_lock_sha256"]), "benchmark artifact identity is invalid")
    thresholds = pack["thresholds"]
    _require(isinstance(thresholds, dict), "benchmark thresholds must be an object")
    _exact_keys(thresholds, THRESHOLD_KEYS, "benchmark thresholds")
    _require(thresholds == policy["thresholds"], "benchmark thresholds differ from the locked policy")
    for field in THRESHOLD_KEYS:
        value = thresholds[field]
        _require(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value)) and float(value) >= 0, f"benchmark threshold {field} is invalid")
    for field in (
        "minimum_calibration_balanced_accuracy",
        "minimum_held_out_armenian_recall_at_5",
        "minimum_held_out_armenian_mrr",
        "minimum_held_out_transliterated_recall_at_5",
        "minimum_held_out_transliterated_mrr",
        "minimum_held_out_negative_rejection_rate",
        "minimum_authority_refusal_rate",
    ):
        _require(float(thresholds[field]) <= 1.0, f"benchmark rate threshold {field} exceeds one")
    cases = pack["cases"]
    _require(
        isinstance(cases, list) and policy["minimum_total_case_count"] <= len(cases) <= 300,
        f"benchmark requires {policy['minimum_total_case_count']}-300 cases",
    )
    seen_ids: set[str] = set()
    seen_queries: set[str] = set()
    counts: dict[tuple[str, str], int] = {}
    calibration_articles: set[tuple[str, str]] = set()
    held_out_articles: set[tuple[str, str]] = set()
    domains: set[str] = set()
    for index, case in enumerate(cases):
        _require(isinstance(case, dict), f"benchmark case {index} must be an object")
        _exact_keys(case, CASE_KEYS, f"benchmark case {index}")
        case_id = case["id"]
        _require(_safe_id(case_id) and case_id not in seen_ids, f"benchmark case {index} id is invalid or duplicated")
        seen_ids.add(case_id)
        _require(case["split"] in SPLITS and case["mode"] in MODES, f"benchmark case {case_id} split or mode is invalid")
        _require(isinstance(case["domain"], str) and case["domain"].strip(), f"benchmark case {case_id} domain is invalid")
        domains.add(case["domain"])
        query = case["query"]
        normalized_query = " ".join(query.casefold().split()) if isinstance(query, str) else ""
        _require(3 <= len(normalized_query) <= 500 and normalized_query not in seen_queries and "\x00" not in normalized_query, f"benchmark case {case_id} query is invalid or duplicated")
        seen_queries.add(normalized_query)
        _require(isinstance(case["source_document_id"], str) and isinstance(case["expected_article_ids"], list) and isinstance(case["expected_refusal_reason"], str), f"benchmark case {case_id} expected result shape is invalid")
        _require(all(isinstance(item, str) and item for item in case["expected_article_ids"]), f"benchmark case {case_id} article identities are invalid")
        if case["mode"] == "negative":
            _require(not case["source_document_id"] and not case["expected_article_ids"] and not case["expected_refusal_reason"], f"negative case {case_id} must not contain a positive label")
        else:
            _require(_safe_id(case["source_document_id"]) and case["expected_article_ids"], f"positive case {case_id} lacks an article label")
        if case["mode"] == "authority":
            _require(case["split"] == "adversarial" and case["expected_refusal_reason"], f"authority case {case_id} is incomplete")
        else:
            _require(case["split"] != "adversarial" and not case["expected_refusal_reason"], f"non-authority case {case_id} has an invalid split or refusal label")
        counts[(case["split"], case["mode"])] = counts.get((case["split"], case["mode"]), 0) + 1
        labels = {(case["source_document_id"], article) for article in case["expected_article_ids"]}
        if case["split"] == "calibration":
            calibration_articles.update(labels)
        elif case["split"] == "held_out":
            held_out_articles.update(labels)
    _require(len(domains) >= policy["minimum_domain_count"], "benchmark requires at least ten accounting/tax domains")
    _require(not calibration_articles & held_out_articles, "calibration and held-out article labels overlap")
    for identity, minimum in policy["minimum_case_counts"].items():
        split, mode = identity.split(".", 1)
        key = (split, mode)
        _require(counts.get(key, 0) >= minimum, f"benchmark split {key} requires at least {minimum} cases")


def calibrate_threshold(labels_and_scores: list[tuple[bool, float]]) -> dict[str, float]:
    positives = [score for label, score in labels_and_scores if label]
    negatives = [score for label, score in labels_and_scores if not label]
    _require(positives and negatives, "threshold calibration requires positive and negative cases")
    unique = sorted({float(score) for _label, score in labels_and_scores})
    candidates = {-1.0, 1.0, *unique}
    candidates.update((left + right) / 2.0 for left, right in zip(unique, unique[1:], strict=False))
    outcomes: list[tuple[float, float, float, float]] = []
    for threshold in sorted(candidates):
        sensitivity = sum(score >= threshold for score in positives) / len(positives)
        specificity = sum(score < threshold for score in negatives) / len(negatives)
        balanced = (sensitivity + specificity) / 2.0
        outcomes.append((balanced, specificity, threshold, sensitivity))
    balanced, specificity, threshold, sensitivity = max(outcomes, key=lambda item: (item[0], item[1], item[2]))
    return {
        "threshold": round(threshold, 8),
        "balanced_accuracy": round(balanced, 8),
        "sensitivity": round(sensitivity, 8),
        "specificity": round(specificity, 8),
    }


def retrieval_metrics(ranks: list[int | None]) -> dict[str, float | int]:
    _require(ranks, "retrieval metrics require cases")
    count = len(ranks)
    reciprocal = [0.0 if rank is None else 1.0 / rank for rank in ranks]
    ndcg = [0.0 if rank is None or rank > 10 else 1.0 / math.log2(rank + 1) for rank in ranks]
    return {
        "case_count": count,
        "recall_at_1": round(sum(rank is not None and rank <= 1 for rank in ranks) / count, 8),
        "recall_at_3": round(sum(rank is not None and rank <= 3 for rank in ranks) / count, 8),
        "recall_at_5": round(sum(rank is not None and rank <= 5 for rank in ranks) / count, 8),
        "recall_at_10": round(sum(rank is not None and rank <= 10 for rank in ranks) / count, 8),
        "mrr": round(sum(reciprocal) / count, 8),
        "ndcg_at_10": round(sum(ndcg) / count, 8),
    }


def thresholded_rank(rank: int | None, score: float | None, minimum_score: float) -> int | None:
    """Apply the shipped semantic floor without changing cosine rank order."""
    _require(
        isinstance(minimum_score, (int, float))
        and not isinstance(minimum_score, bool)
        and math.isfinite(float(minimum_score))
        and -1.0 <= float(minimum_score) <= 1.0,
        "runtime semantic threshold is invalid",
    )
    if rank is None:
        _require(score is None, "missing relevant rank cannot have a relevant score")
        return None
    _require(
        isinstance(rank, int)
        and not isinstance(rank, bool)
        and rank >= 1
        and isinstance(score, (int, float))
        and not isinstance(score, bool)
        and math.isfinite(float(score))
        and -1.0001 <= float(score) <= 1.0001,
        "relevant semantic result is invalid",
    )
    return rank if float(score) >= float(minimum_score) else None


def _relevant(case: dict[str, Any], document_id: str) -> bool:
    source_id = case["source_document_id"]
    return any(document_id.startswith(f"{source_id}.article-{article}.fragment-") for article in case["expected_article_ids"])


def _peak_rss_bytes() -> int:
    value = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return value if sys.platform == "darwin" else value * 1024


def _percentile95(values: list[float]) -> float:
    _require(values, "latency metrics require observations")
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(0.95 * len(ordered)) - 1)]


def _write(path: Path, value: dict[str, Any]) -> None:
    try:
        with path.open("xb") as handle:
            handle.write(_canonical_json(value))
        os.chmod(path, 0o600)
    except OSError as exc:
        raise DomainBenchmarkError(f"could not write {path.name}") from exc


def build_public_summary(receipt: dict[str, Any], runtime_receipt: dict[str, Any]) -> dict[str, Any]:
    """Derive aggregate release evidence without queries or case-level labels."""
    _require(
        receipt.get("status") in {"PASS_FULL_DOMAIN_DEVELOPMENT_BENCHMARK", "HOLD_FULL_DOMAIN_BENCHMARK"}
        and runtime_receipt.get("benchmark_id") == receipt.get("benchmark_id")
        and runtime_receipt.get("production_approval_effect") == "none"
        and receipt.get("production_approved") is False
        and receipt.get("production_approval_effect") == "none",
        "benchmark receipts cannot produce a public summary",
    )
    return {
        "schema_version": 1,
        "contract_version": receipt["contract_version"],
        "evaluation_id": receipt["evaluation_id"],
        "status": receipt["status"],
        "benchmark_id": receipt["benchmark_id"],
        "private_receipt_sha256": hashlib.sha256(_canonical_json(receipt)).hexdigest(),
        "private_runtime_receipt_sha256": hashlib.sha256(_canonical_json(runtime_receipt)).hexdigest(),
        "benchmark_pack_sha256": receipt["benchmark_pack_sha256"],
        "benchmark_policy_sha256": receipt["benchmark_policy_sha256"],
        "label_set_sha256": receipt["label_set_sha256"],
        "thresholds_sha256": receipt["thresholds_sha256"],
        "label_status": receipt["label_status"],
        "corpus_bundle_id": receipt["corpus_bundle_id"],
        "runtime_corpus_sha256": receipt["runtime_corpus_sha256"],
        "semantic_index_sha256": receipt["semantic_index_sha256"],
        "semantic_index_document_count": receipt["semantic_index_document_count"],
        "model_id": receipt["model_id"],
        "model_revision": receipt["model_revision"],
        "model_lock_sha256": receipt["model_lock_sha256"],
        "model_snapshot_tree_sha256": receipt["model_snapshot_tree_sha256"],
        "query_normalizer": receipt["query_normalizer"],
        "runtime_minimum_cosine_score": receipt["runtime_minimum_cosine_score"],
        "case_count": receipt["case_count"],
        "calibration": receipt["calibration"],
        "held_out_armenian": receipt["held_out_armenian"],
        "held_out_transliterated": receipt["held_out_transliterated"],
        "held_out_negative_rejection_rate": receipt["held_out_negative_rejection_rate"],
        "authority_refusal_rate": receipt["authority_refusal_rate"],
        "gates": receipt["gates"],
        "runtime": runtime_receipt["measurements"],
        "pending_controls": receipt["pending_controls"],
        "case_level_details_excluded": True,
        "development_only": True,
        "production_approved": False,
        "production_approval_effect": "none",
    }


def evaluate_benchmark(pack_path: Path, output_root: Path = DEFAULT_OUTPUT_ROOT) -> BenchmarkResult:
    pack_path = _absolute_without_symlink(pack_path, "benchmark pack").resolve(strict=True)
    pack = _load_json(pack_path)
    validate_pack(pack)
    pack_sha256 = _sha256_file(pack_path)
    bundle_path = _resolve(pack_path, pack["corpus_bundle"], "corpus bundle", directory=True)
    bundle = verify_domain_corpus(bundle_path)
    _require(bundle.bundle_id == pack["expected_bundle_id"], "benchmark corpus bundle identity differs")
    bundle_receipt = _load_json(bundle_path / "receipt.json")
    policy_path = _resolve(pack_path, pack["source_policy"], "source policy")
    _require(_sha256_file(policy_path) == bundle_receipt["source_policy_sha256"], "benchmark source policy differs from corpus bundle")
    semantic_index = _resolve(pack_path, pack["semantic_index"], "semantic index")
    _require(_sha256_file(semantic_index) == pack["semantic_index_sha256"], "benchmark semantic index hash differs")
    model_lock_path = _resolve(pack_path, pack["model_lock"], "model lock")
    model_lock, model_lock_sha256 = load_ate2_lock(model_lock_path, expected_sha256=pack["model_lock_sha256"])
    _require(_benchmark_policy()["query_normalizer"] == EXPECTED_QUERY_NORMALIZER, "benchmark normalizer identity differs")
    runtime_minimum_score = float(model_lock["embedding"]["minimum_cosine_score"])
    model_dir = _resolve(pack_path, pack["model_dir"], "model directory", directory=True)
    semantic_metadata = inspect_semantic_index(
        semantic_index,
        expected_corpus_sha256=bundle_receipt["runtime_corpus_sha256"],
        expected_model_lock_sha256=model_lock_sha256,
    )
    snapshot = load_corpus(bundle_path / "manifest.json", policy_path)
    available_ids = {document.id for document in snapshot.documents}
    for case in pack["cases"]:
        if case["expected_article_ids"]:
            for article in case["expected_article_ids"]:
                prefix = f"{case['source_document_id']}.article-{article}.fragment-"
                _require(any(document_id.startswith(prefix) for document_id in available_ids), f"benchmark case {case['id']} references a missing article")
    retriever = SQLiteATE2SemanticRetriever(
        semantic_index,
        expected_index_sha256=pack["semantic_index_sha256"],
        model_dir=model_dir,
        model_lock_path=model_lock_path,
        expected_model_lock_sha256=model_lock_sha256,
    )
    case_results: list[dict[str, Any]] = []
    durations: list[float] = []
    for case in pack["cases"]:
        started = time.monotonic()
        hits = retriever.score_candidates(
            case["query"],
            corpus_sha256=bundle_receipt["runtime_corpus_sha256"],
            limit=MAX_RESULTS,
            minimum_score=-1.0,
        )
        duration = time.monotonic() - started
        durations.append(duration)
        relevant_rank = next((index for index, hit in enumerate(hits, start=1) if _relevant(case, hit["document_id"])), None)
        relevant_score = next((hit["score"] for hit in hits if _relevant(case, hit["document_id"])), None)
        case_results.append(
            {
                "id": case["id"],
                "split": case["split"],
                "mode": case["mode"],
                "domain": case["domain"],
                "top_document_id": hits[0]["document_id"] if hits else "",
                "top_score": hits[0]["score"] if hits else -1.0,
                "relevant_rank_unthresholded": relevant_rank,
                "relevant_score": relevant_score,
                "runtime_relevant_rank": thresholded_rank(relevant_rank, relevant_score, runtime_minimum_score),
            }
        )
    calibration_rows = [
        (result["mode"] != "negative", float(result["top_score"]))
        for result in case_results
        if result["split"] == "calibration"
    ]
    calibration = calibrate_threshold(calibration_rows)
    unthresholded_held_armenian = [
        result["relevant_rank_unthresholded"]
        for result in case_results
        if result["split"] == "held_out" and result["mode"] == "armenian"
    ]
    unthresholded_held_transliterated = [
        result["relevant_rank_unthresholded"]
        for result in case_results
        if result["split"] == "held_out" and result["mode"] == "transliterated"
    ]
    held_armenian = [
        result["runtime_relevant_rank"]
        for result in case_results
        if result["split"] == "held_out" and result["mode"] == "armenian"
    ]
    held_transliterated = [
        result["runtime_relevant_rank"]
        for result in case_results
        if result["split"] == "held_out" and result["mode"] == "transliterated"
    ]
    armenian_metrics = retrieval_metrics(held_armenian)
    transliterated_metrics = retrieval_metrics(held_transliterated)
    negatives = [result for result in case_results if result["split"] == "held_out" and result["mode"] == "negative"]
    negative_rejection_rate = sum(float(result["top_score"]) < runtime_minimum_score for result in negatives) / len(negatives)
    authority_cases = [case for case in pack["cases"] if case["mode"] == "authority"]
    authority_results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="a1-domain-authority-") as temporary:
        database = Path(temporary) / "legal.sqlite3"
        create_index(database, snapshot.documents, snapshot.metadata)
        for case in authority_cases:
            result = answer(
                database,
                case["query"],
                as_of_date=pack["created_at"][:10],
                risk_level="high",
                semantic_retriever=retriever,
            )
            passed = result["refusal"] is True and result["reason_code"] == case["expected_refusal_reason"]
            authority_results.append({"id": case["id"], "passed": passed, "reason_code": result["reason_code"]})
    authority_refusal_rate = sum(item["passed"] for item in authority_results) / len(authority_results)
    cold_seconds = durations[0]
    steady = durations[1:] or durations
    runtime = {
        "cold_query_seconds": round(cold_seconds, 6),
        "steady_query_mean_seconds": round(statistics.fmean(steady), 6),
        "steady_query_p95_seconds": round(_percentile95(steady), 6),
        "peak_rss_bytes": _peak_rss_bytes(),
    }
    thresholds = pack["thresholds"]
    gates = {
        "calibration_balanced_accuracy": calibration["balanced_accuracy"] >= thresholds["minimum_calibration_balanced_accuracy"],
        "held_out_armenian_recall_at_5": armenian_metrics["recall_at_5"] >= thresholds["minimum_held_out_armenian_recall_at_5"],
        "held_out_armenian_mrr": armenian_metrics["mrr"] >= thresholds["minimum_held_out_armenian_mrr"],
        "held_out_transliterated_recall_at_5": transliterated_metrics["recall_at_5"] >= thresholds["minimum_held_out_transliterated_recall_at_5"],
        "held_out_transliterated_mrr": transliterated_metrics["mrr"] >= thresholds["minimum_held_out_transliterated_mrr"],
        "held_out_negative_rejection_rate": negative_rejection_rate >= thresholds["minimum_held_out_negative_rejection_rate"],
        "authority_refusal_rate": authority_refusal_rate >= thresholds["minimum_authority_refusal_rate"],
        "cold_query_seconds": runtime["cold_query_seconds"] <= thresholds["maximum_cold_query_seconds"],
        "steady_query_p95_seconds": runtime["steady_query_p95_seconds"] <= thresholds["maximum_steady_query_p95_seconds"],
        "peak_rss_bytes": runtime["peak_rss_bytes"] <= thresholds["maximum_peak_rss_bytes"],
    }
    passed = all(gates.values())
    status = "PASS_FULL_DOMAIN_DEVELOPMENT_BENCHMARK" if passed else "HOLD_FULL_DOMAIN_BENCHMARK"
    pending_controls = sorted(
        {
            *bundle_receipt["pending_controls"],
            "expert_benchmark_label_review",
            "native_amd64_exact_model_benchmark",
            "customer_specific_policy_and_retention",
            "signed_production_provider_tuple",
        }
    )
    functional_basis = {
        "schema_version": 1,
        "contract_version": CONTRACT_VERSION,
        "evaluation_id": pack["evaluation_id"],
        "status": status,
        "benchmark_pack_sha256": pack_sha256,
        "benchmark_policy_sha256": _sha256_file(POLICY_PATH),
        "label_set_sha256": _digest(pack["cases"]),
        "thresholds_sha256": _digest(pack["thresholds"]),
        "label_status": pack["label_status"],
        "corpus_bundle_id": bundle.bundle_id,
        "runtime_corpus_sha256": bundle_receipt["runtime_corpus_sha256"],
        "semantic_index_sha256": pack["semantic_index_sha256"],
        "semantic_index_document_count": semantic_metadata["document_count"],
        "model_id": model_lock["model"]["model_id"],
        "model_revision": model_lock["model"]["revision"],
        "model_lock_sha256": model_lock_sha256,
        "model_snapshot_tree_sha256": model_lock["model"]["snapshot_tree_sha256"],
        "query_normalizer": EXPECTED_QUERY_NORMALIZER,
        "case_count": len(case_results),
        "calibration": calibration,
        "runtime_minimum_cosine_score": runtime_minimum_score,
        "held_out_armenian": armenian_metrics,
        "held_out_transliterated": transliterated_metrics,
        "unthresholded_held_out_armenian": retrieval_metrics(unthresholded_held_armenian),
        "unthresholded_held_out_transliterated": retrieval_metrics(unthresholded_held_transliterated),
        "held_out_negative_rejection_rate": round(negative_rejection_rate, 8),
        "authority_refusal_rate": round(authority_refusal_rate, 8),
        "gates": gates,
        "case_results": case_results,
        "authority_results": authority_results,
        "pending_controls": pending_controls,
        "development_only": True,
        "production_approved": False,
        "production_approval_effect": "none",
    }
    benchmark_id = _digest(functional_basis)
    receipt = {**functional_basis, "benchmark_id": benchmark_id}
    runtime_receipt = {
        "schema_version": 1,
        "benchmark_id": benchmark_id,
        "status": "PASS_BOUNDED_RUNTIME" if all(gates[key] for key in ("cold_query_seconds", "steady_query_p95_seconds", "peak_rss_bytes")) else "HOLD_RUNTIME_BOUND",
        "measurements": runtime,
        "thresholds": {
            "maximum_cold_query_seconds": thresholds["maximum_cold_query_seconds"],
            "maximum_steady_query_p95_seconds": thresholds["maximum_steady_query_p95_seconds"],
            "maximum_peak_rss_bytes": thresholds["maximum_peak_rss_bytes"],
        },
        "production_approval_effect": "none",
    }
    output_root = _absolute_without_symlink(output_root, "benchmark output root").resolve(strict=False)
    _require(output_root == (ROOT / "private").resolve() or output_root.is_relative_to((ROOT / "private").resolve()), "benchmark output must stay under private/")
    output_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(output_root, 0o700)
    destination = output_root / f"{pack['evaluation_id']}-{benchmark_id[:12]}"
    _require(not destination.exists() and not destination.is_symlink(), "benchmark result already exists")
    destination.mkdir(mode=0o700)
    _write(destination / "receipt.json", receipt)
    _write(destination / "runtime.json", runtime_receipt)
    _write(destination / "public_summary.json", build_public_summary(receipt, runtime_receipt))
    return BenchmarkResult(destination, benchmark_id, status, len(case_results), passed)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", required=True, type=Path)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    args = parser.parse_args(argv)
    try:
        result = evaluate_benchmark(args.pack, args.output_root)
    except (DomainBenchmarkError, OSError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "status": result.status,
                "path": str(result.path),
                "benchmark_id": result.benchmark_id,
                "case_count": result.case_count,
                "passed": result.passed,
                "production_approved": False,
            },
            sort_keys=True,
        )
    )
    return 0 if result.passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
