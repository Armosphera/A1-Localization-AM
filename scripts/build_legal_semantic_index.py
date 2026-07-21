#!/usr/bin/env python3
"""Build an exact corpus-bound ATE-2 semantic index from local artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from rag.engine.ate2_semantic_retrieval import LocalATE2Embedder, create_semantic_index
from rag.engine.legal_rag_engine import load_corpus


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--model-lock", type=Path, required=True)
    parser.add_argument("--expected-model-lock-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=8)
    arguments = parser.parse_args()

    snapshot = load_corpus(arguments.manifest, arguments.policy)
    embedder = LocalATE2Embedder(
        arguments.model_dir,
        arguments.model_lock,
        expected_lock_sha256=arguments.expected_model_lock_sha256,
    )
    metadata = create_semantic_index(
        arguments.output,
        snapshot.documents,
        corpus_sha256=snapshot.metadata["corpus_sha256"],
        model_lock_path=arguments.model_lock,
        embedder=embedder,
        batch_size=arguments.batch_size,
    )
    result = {
        "corpus_sha256": metadata["corpus_sha256"],
        "document_count": metadata["document_count"],
        "index_sha256": hashlib.sha256(arguments.output.read_bytes()).hexdigest(),
        "model_id": metadata["model_id"],
        "model_lock_sha256": metadata["model_lock_sha256"],
        "model_revision": metadata["model_revision"],
        "output": str(arguments.output.resolve()),
        "production_approval_effect": "none",
        "schema_version": 1,
        "status": "PASS_EXACT_ATE2_SEMANTIC_INDEX_BUILD",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
