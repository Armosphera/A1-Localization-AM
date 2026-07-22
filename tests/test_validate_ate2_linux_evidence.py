from __future__ import annotations

import hashlib
import json
import stat
from pathlib import Path

import pytest

from rag.engine.ate2_semantic_retrieval import load_ate2_lock
from rag.engine.legal_rag_engine import load_corpus
from scripts.validate_ate2_linux_evidence import (
    CERT_LOCK_PATH,
    CORPUS_MANIFEST_PATH,
    MODEL_LOCK_PATH,
    SOURCE_POLICY_PATH,
    EvidenceError,
    _write_new,
    canonical_json,
    validate_evidence,
)

ROOT = Path(__file__).resolve().parents[1]


def _valid_evidence(*, platform: str = "linux/amd64", native: bool = True) -> dict:
    cert_lock = json.loads(CERT_LOCK_PATH.read_text(encoding="utf-8"))
    cert_lock_sha256 = hashlib.sha256(CERT_LOCK_PATH.read_bytes()).hexdigest()
    model_lock, model_lock_sha256 = load_ate2_lock(MODEL_LOCK_PATH)
    corpus_sha256 = load_corpus(CORPUS_MANIFEST_PATH, SOURCE_POLICY_PATH).metadata["corpus_sha256"]
    runtime = {
        "authority_refusal": {"passed": True, "reason_code": "source_authority_is_insufficient"},
        "certification_lock_sha256": cert_lock_sha256,
        "corpus_sha256": corpus_sha256,
        "dependencies": {
            "huggingface-hub": model_lock["runtime"]["huggingface_hub"],
            "safetensors": model_lock["runtime"]["safetensors"],
            "tokenizers": model_lock["runtime"]["tokenizers"],
            "torch": model_lock["runtime"]["torch"],
            "transformers": model_lock["runtime"]["transformers"],
        },
        "document_count": 4,
        "index_sha256": "c" * 64,
        "measured": {
            "cold_load_seconds": 10.0,
            "index_seconds": 8.0,
            "peak_rss_bytes": 2_000_000_000,
            "query_mean_seconds": 0.7,
            "query_p95_seconds": 0.8,
        },
        "minimum_cosine_score": 0.6,
        "model_id": "Metric-AI/armenian-text-embeddings-2-large",
        "model_lock_sha256": model_lock_sha256,
        "model_revision": model_lock["model"]["revision"],
        "model_snapshot_tree_sha256": cert_lock["model_snapshot_tree_sha256"],
        "platform": platform,
        "production_approval_effect": "none",
        "python_version": cert_lock["python_version"],
        "queries": [
            {
                "duration_seconds": 0.6,
                "expected_document_id": "arlis-coa-39n",
                "name": "armenian_coa",
                "top_document_id": "arlis-coa-39n",
                "top_score": 0.8,
            },
            {
                "duration_seconds": 0.7,
                "expected_document_id": "arlis-coa-39n",
                "name": "transliterated_coa",
                "top_document_id": "arlis-coa-39n",
                "top_score": 0.75,
            },
            {
                "duration_seconds": 0.8,
                "expected_document_id": "arlis-tax-code-article-1",
                "name": "armenian_tax",
                "top_document_id": "arlis-tax-code-article-1",
                "top_score": 0.7,
            },
        ],
        "query_normalizer": "a1-eastern-armenian-latin-v2",
        "schema_version": 1,
        "status": "PASS_EXACT_ATE2_LINUX_RUNTIME_CANDIDATE",
    }
    return {
        "certification_lock_sha256": cert_lock_sha256,
        "generated_at": "2026-07-22T00:00:00+00:00",
        "host_paths_recorded": False,
        "model_snapshot_tree_sha256": cert_lock["model_snapshot_tree_sha256"],
        "production_approval_effect": "none",
        "results": [
            {
                "container_controls_passed": True,
                "image_id": "sha256:" + "d" * 64,
                "native_execution": native,
                "platform": platform,
                "runtime": runtime,
                "status": "PASS_NATIVE" if native else "PASS_EMULATED",
            }
        ],
        "schema_version": 1,
        "status": "PASS_ATE2_LINUX_RUNTIME_CANDIDATE",
    }


def test_exact_native_amd64_receipt_validates_without_production_effect() -> None:
    summary = validate_evidence(_valid_evidence(), require_native_platform="linux/amd64")

    assert summary["status"] == "PASS_VALIDATED_ATE2_LINUX_EVIDENCE"
    assert summary["evidence_generated_at"] == "2026-07-22T00:00:00+00:00"
    assert summary["production_approval_effect"] == "none"
    assert summary["value_free"] is True
    assert summary["platforms"][0]["native_execution"] is True
    assert summary["platforms"][0]["status"] == "PASS_NATIVE"


def test_emulated_amd64_cannot_satisfy_native_requirement() -> None:
    with pytest.raises(EvidenceError, match="does not prove native linux/amd64"):
        validate_evidence(_valid_evidence(native=False), require_native_platform="linux/amd64")


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda value: value.update(host_paths_recorded=True), "evidence contract differs"),
        (lambda value: value["results"][0].update(container_controls_passed=False), "platform result differs"),
        (lambda value: value["results"][0]["runtime"].update(production_approval_effect="production"), "runtime receipt contract differs"),
        (
            lambda value: value["results"][0]["runtime"]["measured"].update(query_p95_seconds=31),
            "exceeds the certification threshold",
        ),
        (
            lambda value: value["results"][0]["runtime"]["queries"][0].update(top_document_id="accountant-secondary-commentary"),
            "query result differs",
        ),
    ],
)
def test_receipt_tampering_fails_closed(mutation, message: str) -> None:
    evidence = _valid_evidence()
    mutation(evidence)

    with pytest.raises(EvidenceError, match=message):
        validate_evidence(evidence, require_native_platform="linux/amd64")


def test_summary_writer_requires_new_absolute_owner_only_target(tmp_path: Path) -> None:
    target = tmp_path / "private" / "summary.json"
    summary = validate_evidence(_valid_evidence(), require_native_platform="linux/amd64")

    _write_new(target, summary)

    assert target.read_bytes() == canonical_json(summary)
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert stat.S_IMODE(target.parent.stat().st_mode) == 0o700
    with pytest.raises(EvidenceError, match="summary target is unsafe"):
        _write_new(target, summary)


def test_native_amd64_workflow_is_manual_value_free_and_fail_closed() -> None:
    workflow = (ROOT / ".github/workflows/ate2-native-amd64-certification.yml").read_text(encoding="utf-8")

    assert "workflow_dispatch: {}" in workflow
    assert "pull_request:" not in workflow
    assert "push:" not in workflow
    assert "schedule:" not in workflow
    assert "permissions:\n  contents: read" in workflow
    assert "runs-on: ubuntu-24.04" in workflow
    assert "python3 -m pip install --requirement requirements.txt" in workflow
    assert 'test "$(uname -m)" = "x86_64"' in workflow
    assert 'test "$(docker version --format \'{{.Server.Arch}}\')" = "amd64"' in workflow
    assert "scripts/fetch_ate2_model_snapshot.py" in workflow
    assert "--platform linux/amd64" in workflow
    assert "scripts/validate_ate2_linux_evidence.py" in workflow
    assert "--require-native-platform linux/amd64" in workflow
    assert "--bind-source" in workflow
    assert "/tmp/a1-ate2-evidence/native-amd64-summary.json" in workflow
    assert "/tmp/a1-ate2-private" not in workflow.split("path: |", maxsplit=1)[1].split("if-no-files-found", maxsplit=1)[0]
    assert "secrets." not in workflow
