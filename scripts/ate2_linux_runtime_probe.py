#!/usr/bin/env python3
"""Run the exact ATE-2 model and legal retrieval contract inside Linux."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import resource
import sqlite3
import statistics
import struct
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, "/opt/a1")

from rag.engine.ate2_semantic_retrieval import (  # noqa: E402
    EXPECTED_QUERY_NORMALIZER,
    LocalATE2Embedder,
    SQLiteATE2SemanticRetriever,
    create_semantic_index,
    load_ate2_lock,
)
from rag.engine.legal_rag_engine import answer, create_index, load_corpus  # noqa: E402

DEPENDENCIES = ("huggingface-hub", "safetensors", "tokenizers", "torch", "transformers")
ARCHITECTURES = {"x86_64": "linux/amd64", "aarch64": "linux/arm64"}
QUERIES = (
    ("armenian_coa", "օրինակելի հաշվային պլանը որտեղ է սահմանված", "arlis-coa-39n"),
    ("transliterated_coa", "orinakeli hashvayin plany vortegh e sahmanvats", "arlis-coa-39n"),
    ("armenian_tax", "ինչ է կարգավորում հարկային օրենսգիրքը", "arlis-tax-code-article-1"),
)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise RuntimeError(f"duplicate certification JSON key: {key}")
        result[key] = value
    return result


def _read_json(path: Path) -> tuple[dict[str, Any], str]:
    raw = path.read_bytes()
    payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object)
    if not isinstance(payload, dict):
        raise RuntimeError("certification lock is invalid")
    return payload, hashlib.sha256(raw).hexdigest()


def _percentile_95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[max(0, int(0.95 * len(ordered) + 0.999999) - 1)]


def _peak_rss_bytes() -> int:
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024


def _raw_scores(index_path: Path, query_vector: list[float]) -> list[tuple[str, float]]:
    with sqlite3.connect(f"file:{index_path}?mode=ro", uri=True) as connection:
        rows = connection.execute(
            "SELECT document_id, vector FROM semantic_embeddings ORDER BY document_id"
        ).fetchall()
    scored = []
    for document_id, blob in rows:
        vector = struct.unpack(f"<{len(query_vector)}f", blob)
        scored.append((document_id, round(sum(left * right for left, right in zip(query_vector, vector, strict=True)), 8)))
    return sorted(scored, key=lambda item: (-item[1], item[0]))


def run(arguments: argparse.Namespace) -> dict[str, Any]:
    cert_lock, cert_lock_sha256 = _read_json(arguments.certification_lock)
    digest_value = arguments.certification_lock_digest.read_text(encoding="ascii").strip().split()[0]
    if digest_value != cert_lock_sha256:
        raise RuntimeError("certification lock digest differs")
    expected_platform = ARCHITECTURES.get(platform.machine())
    if expected_platform != arguments.expected_platform or expected_platform not in cert_lock["expected_platforms"]:
        raise RuntimeError("runtime architecture differs from the requested Linux platform")
    if platform.python_version() != cert_lock["python_version"]:
        raise RuntimeError("runtime Python version differs")
    for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"):
        if os.environ.get(name) != "1":
            raise RuntimeError(f"offline runtime control is missing: {name}")
    arguments.work_dir.mkdir(mode=0o700, parents=False, exist_ok=False)

    model_lock, model_lock_sha256 = load_ate2_lock(arguments.model_lock)
    if model_lock_sha256 != cert_lock["model_lock_sha256"]:
        raise RuntimeError("runtime model lock differs from certification")
    snapshot = load_corpus(arguments.manifest, arguments.policy)
    embedder = LocalATE2Embedder(
        arguments.model_dir,
        arguments.model_lock,
        expected_lock_sha256=model_lock_sha256,
    )

    started = time.monotonic()
    embedder.encode([QUERIES[0][1]], role="query")
    cold_load_seconds = time.monotonic() - started

    index_path = arguments.work_dir / "legal-ate2.sqlite3"
    lexical_path = arguments.work_dir / "legal.sqlite3"
    index_started = time.monotonic()
    metadata = create_semantic_index(
        index_path,
        snapshot.documents,
        corpus_sha256=snapshot.metadata["corpus_sha256"],
        model_lock_path=arguments.model_lock,
        embedder=embedder,
        batch_size=4,
    )
    index_seconds = time.monotonic() - index_started
    index_sha256 = hashlib.sha256(index_path.read_bytes()).hexdigest()
    create_index(lexical_path, snapshot.documents, snapshot.metadata)
    retriever = SQLiteATE2SemanticRetriever(
        index_path,
        expected_index_sha256=index_sha256,
        model_dir=arguments.model_dir,
        model_lock_path=arguments.model_lock,
        expected_model_lock_sha256=model_lock_sha256,
        embedder=embedder,
    )

    query_results: list[dict[str, Any]] = []
    query_seconds: list[float] = []
    retrieval_failures: list[dict[str, Any]] = []
    for name, query, expected_document in QUERIES:
        query_started = time.monotonic()
        query_vector = embedder.encode([query], role="query")[0]
        raw_scores = _raw_scores(index_path, query_vector)
        hits = retriever.retrieve(query, corpus_sha256=snapshot.metadata["corpus_sha256"], limit=4)
        duration = time.monotonic() - query_started
        query_seconds.append(duration)
        if not hits or hits[0]["document_id"] != expected_document:
            retrieval_failures.append(
                {
                    "expected_document_id": expected_document,
                    "name": name,
                    "observed": [(hit["document_id"], hit["score"]) for hit in hits],
                    "raw_scores": raw_scores,
                }
            )
            continue
        grounded = answer(
            lexical_path,
            query,
            as_of_date=snapshot.metadata["as_of_date"],
            risk_level="high",
            semantic_retriever=retriever,
        )
        if grounded["refusal"] or grounded["citations"][0]["document_id"] != expected_document:
            raise RuntimeError(f"ATE-2 governed answer did not preserve expected authority: {name}")
        query_results.append(
            {
                "duration_seconds": round(duration, 6),
                "expected_document_id": expected_document,
                "name": name,
                "top_document_id": hits[0]["document_id"],
                "top_score": hits[0]["score"],
            }
        )
    if retrieval_failures:
        raise RuntimeError(f"ATE-2 retrieval calibration failures: {retrieval_failures}")

    secondary = answer(
        lexical_path,
        "մասնագիտական մեկնաբանություն հաշվապահական հարցի մասին",
        as_of_date=snapshot.metadata["as_of_date"],
        risk_level="high",
        semantic_retriever=retriever,
    )
    if not secondary["refusal"] or secondary["reason_code"] != "source_authority_is_insufficient":
        raise RuntimeError("ATE-2 retrieval bypassed the high-impact source-authority refusal")

    peak_rss_bytes = _peak_rss_bytes()
    thresholds = cert_lock["candidate_thresholds"]
    measured = {
        "cold_load_seconds": round(cold_load_seconds, 6),
        "index_seconds": round(index_seconds, 6),
        "peak_rss_bytes": peak_rss_bytes,
        "query_mean_seconds": round(statistics.fmean(query_seconds), 6),
        "query_p95_seconds": round(_percentile_95(query_seconds), 6),
    }
    if (
        cold_load_seconds > thresholds["cold_load_max_seconds"]
        or index_seconds > thresholds["four_document_index_max_seconds"]
        or measured["query_p95_seconds"] > thresholds["query_p95_max_seconds"]
        or peak_rss_bytes > thresholds["peak_rss_max_bytes"]
    ):
        raise RuntimeError("ATE-2 runtime exceeds the locked candidate resource thresholds")

    dependencies = {name: importlib.metadata.version(name) for name in DEPENDENCIES}
    if dependencies != {
        "huggingface-hub": model_lock["runtime"]["huggingface_hub"],
        "safetensors": model_lock["runtime"]["safetensors"],
        "tokenizers": model_lock["runtime"]["tokenizers"],
        "torch": model_lock["runtime"]["torch"],
        "transformers": model_lock["runtime"]["transformers"],
    }:
        raise RuntimeError("ATE-2 runtime dependency identity differs")
    return {
        "authority_refusal": {
            "passed": True,
            "reason_code": secondary["reason_code"],
        },
        "certification_lock_sha256": cert_lock_sha256,
        "corpus_sha256": snapshot.metadata["corpus_sha256"],
        "dependencies": dependencies,
        "document_count": metadata["document_count"],
        "index_sha256": index_sha256,
        "measured": measured,
        "model_id": model_lock["model"]["model_id"],
        "model_lock_sha256": model_lock_sha256,
        "model_revision": model_lock["model"]["revision"],
        "model_snapshot_tree_sha256": model_lock["model"]["snapshot_tree_sha256"],
        "minimum_cosine_score": model_lock["embedding"]["minimum_cosine_score"],
        "platform": expected_platform,
        "production_approval_effect": "none",
        "python_version": platform.python_version(),
        "query_normalizer": EXPECTED_QUERY_NORMALIZER,
        "queries": query_results,
        "schema_version": 1,
        "status": "PASS_EXACT_ATE2_LINUX_RUNTIME_CANDIDATE",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--certification-lock", type=Path, required=True)
    parser.add_argument("--certification-lock-digest", type=Path, required=True)
    parser.add_argument("--expected-platform", required=True, choices=sorted(ARCHITECTURES.values()))
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--model-lock", type=Path, required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    arguments = parser.parse_args()
    try:
        result = run(arguments)
    except Exception as exc:
        raise SystemExit(f"FAIL: {exc}") from exc
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
