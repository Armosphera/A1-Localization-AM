"""Fail-closed tests for the protected article-aware legal RAG bridge."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

import pytest

from scripts import build_legal_rag_domain_corpus as bridge
from scripts import legal_corpus_snapshot

ROOT = Path(__file__).resolve().parents[1]
C2_FIXTURE = ROOT / "tests" / "fixtures" / "legal_corpus_c2"
POLICY = ROOT / "data" / "governance" / "legal_rag_source_policy_v1.json"


def _write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def _inputs(root: Path, *, source_status: str = "unknown", pending_controls: list[str] | None = None) -> tuple[Path, Path]:
    snapshot = legal_corpus_snapshot.build_snapshot(C2_FIXTURE / "spec.json", root / "snapshots")
    manifest = json.loads((snapshot.path / "manifest.json").read_text(encoding="utf-8"))
    source = manifest["documents"][0]
    extraction = source["extraction"]
    receipt = {
        "source_sha256": source["source_sha256"],
        "text_sha256": source["text_sha256"],
        "review_status": extraction["review_status"],
        "performed_at": extraction["performed_at"],
        "production_release_enabled": False,
        "runtime_integration_enabled": False,
        "source_body_may_enter_git": False,
    }
    receipt_path = root / "extraction-receipt.json"
    _write_json(receipt_path, receipt)
    spec = {
        "schema_version": 1,
        "contract_version": bridge.CONTRACT_VERSION,
        "corpus_id": "a1-test-domain-corpus",
        "created_at": "2026-07-20T08:00:00Z",
        "as_of_date": "2026-07-20",
        "development_only": True,
        "production_approved": False,
        "runtime_integration_enabled": False,
        "source_body_may_enter_git": False,
        "source_snapshot": str(snapshot.path),
        "source_policy": str(POLICY),
        "max_fragment_chars": 500,
        "documents": [
            {
                "source_document_id": source["document_id"],
                "source_key": "arlis",
                "extraction_receipt": str(receipt_path),
                "extraction_receipt_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
                "act_number": "TEST-1",
                "version_label": "synthetic controlled test",
                "source_status": source_status,
                "tags": ["synthetic", "accounting"],
                "pending_controls": pending_controls or [],
            }
        ],
    }
    spec_path = root / "domain-spec.json"
    _write_json(spec_path, spec)
    return spec_path, snapshot.path


def test_bridge_is_article_aware_idempotent_and_protected() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        spec, _snapshot = _inputs(root)
        first = bridge.build_domain_corpus(spec, root / "domain")
        repeated = bridge.build_domain_corpus(spec, root / "domain")
        assert first == repeated
        assert first.document_count == 1
        assert first.article_count == 0
        assert bridge.verify_domain_corpus(first.path) == first
        receipt = json.loads((first.path / "receipt.json").read_text(encoding="utf-8"))
        assert receipt["status"] == "PASS_CONTROLLED_DEVELOPMENT_RETRIEVAL_CORPUS"
        assert receipt["production_approved"] is False
        for path in [first.path, *first.path.rglob("*")]:
            assert path.stat().st_mode & 0o077 == 0


def test_source_snapshot_tampering_is_rejected() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        spec, snapshot = _inputs(root)
        manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
        document = snapshot / manifest["documents"][0]["file"]
        document.write_bytes(document.read_bytes() + b"tamper")
        os.chmod(document, 0o600)
        with pytest.raises(bridge.DomainCorpusError, match="source snapshot verification failed"):
            bridge.build_domain_corpus(spec, root / "domain")


def test_extraction_receipt_hash_drift_is_rejected() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        spec_path, _snapshot = _inputs(root)
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        spec["documents"][0]["extraction_receipt_sha256"] = "0" * 64
        _write_json(spec_path, spec)
        with pytest.raises(bridge.DomainCorpusError, match="receipt hash differs"):
            bridge.build_domain_corpus(spec_path, root / "domain")


@pytest.mark.parametrize("pending", [[], ["amendment_reconciliation"]])
def test_nonreviewed_or_pending_source_cannot_be_marked_active(pending: list[str]) -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        spec, _snapshot = _inputs(root, source_status="active", pending_controls=pending)
        with pytest.raises(bridge.DomainCorpusError, match="must remain unknown"):
            bridge.build_domain_corpus(spec, root / "domain")


def test_article_identity_must_match_extraction_receipt() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        spec_path, _snapshot = _inputs(root)
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        receipt_path = Path(spec["documents"][0]["extraction_receipt"])
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["article_ids"] = ["99"]
        _write_json(receipt_path, receipt)
        spec["documents"][0]["extraction_receipt_sha256"] = hashlib.sha256(receipt_path.read_bytes()).hexdigest()
        _write_json(spec_path, spec)
        with pytest.raises(bridge.DomainCorpusError, match="article identities differ"):
            bridge.build_domain_corpus(spec_path, root / "domain")


def test_runtime_document_tampering_is_rejected() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        spec, _snapshot = _inputs(root)
        result = bridge.build_domain_corpus(spec, root / "domain")
        document = next((result.path / "documents").glob("*.json"))
        document.write_bytes(document.read_bytes() + b"tamper")
        os.chmod(document, 0o600)
        with pytest.raises(bridge.DomainCorpusError, match="file differs"):
            bridge.verify_domain_corpus(result.path)


def test_production_or_runtime_escalation_is_rejected() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        spec_path, _snapshot = _inputs(root)
        baseline = json.loads(spec_path.read_text(encoding="utf-8"))
        for field in ("production_approved", "runtime_integration_enabled", "source_body_may_enter_git"):
            spec = dict(baseline)
            spec[field] = True
            _write_json(spec_path, spec)
            with pytest.raises(bridge.DomainCorpusError, match="must remain development-only"):
                bridge.build_domain_corpus(spec_path, root / f"domain-{field}")


def test_symlinked_extraction_receipt_is_rejected() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        spec_path, _snapshot = _inputs(root)
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        target = Path(spec["documents"][0]["extraction_receipt"])
        linked = root / "linked-receipt.json"
        linked.symlink_to(target)
        spec["documents"][0]["extraction_receipt"] = str(linked)
        _write_json(spec_path, spec)
        with pytest.raises(bridge.DomainCorpusError, match="symbolic link"):
            bridge.build_domain_corpus(spec_path, root / "domain")


def test_symlinked_output_root_and_bundle_are_rejected_before_resolution() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        spec, _snapshot = _inputs(root)
        linked_spec = root / "linked-spec.json"
        linked_spec.symlink_to(spec)
        with pytest.raises(bridge.DomainCorpusError, match="symbolic links"):
            bridge.build_domain_corpus(linked_spec, root / "unused-output")

        real_output = root / "real-output"
        real_output.mkdir()
        linked_output = root / "linked-output"
        linked_output.symlink_to(real_output, target_is_directory=True)
        with pytest.raises(bridge.DomainCorpusError, match="symbolic links"):
            bridge.build_domain_corpus(spec, linked_output)

        result = bridge.build_domain_corpus(spec, real_output)
        linked_bundle = root / "linked-bundle"
        linked_bundle.symlink_to(result.path, target_is_directory=True)
        with pytest.raises(bridge.DomainCorpusError, match="symbolic links"):
            bridge.verify_domain_corpus(linked_bundle)


def test_existing_tampered_output_is_not_overwritten() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        spec, _snapshot = _inputs(root)
        result = bridge.build_domain_corpus(spec, root / "domain")
        document = next((result.path / "documents").glob("*.json"))
        tampered = document.read_bytes() + b"tamper"
        document.write_bytes(tampered)
        os.chmod(document, 0o600)
        with pytest.raises(bridge.DomainCorpusError, match="file differs"):
            bridge.build_domain_corpus(spec, root / "domain")
        assert document.read_bytes() == tampered
