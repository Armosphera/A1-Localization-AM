#!/usr/bin/env python3
"""Validate the fail-closed C4 legal-source acquisition foundation."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import capture_legal_source_rights as rights_evidence  # noqa: E402
from scripts import legal_corpus_snapshot as corpus_snapshot  # noqa: E402
from scripts import legal_source_intake_policy as intake_policy  # noqa: E402

REGISTRY_PATH = ROOT / "data" / "governance" / "legal_source_terms_registry_v1.json"
RIGHTS_SPEC_PATH = ROOT / "data" / "governance" / "legal_source_rights_capture_v1.json"
RIGHTS_EVIDENCE_PATH = ROOT / "data" / "governance" / "legal_source_rights_evidence_v1.json"
FIXTURE_ROOT = ROOT / "tests" / "fixtures" / "legal_corpus_c2"
EXPECTED_SOURCE_IDS = {"accountant_am", "arlis_am", "datalex_am", "petekamutner_am"}


class LegalSourceValidationError(RuntimeError):
    """A tracked C4 contract is missing, stale, or unsafe."""


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise LegalSourceValidationError("JSON contains a duplicate key")
        value[key] = item
    return value


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise LegalSourceValidationError(f"could not load {path.name}") from exc
    if not isinstance(value, dict):
        raise LegalSourceValidationError(f"{path.name} must contain one object")
    return value


def validate() -> list[str]:
    problems: list[str] = []
    required = (
        "data/governance/legal_source_development_authorization.json",
        "data/governance/legal_source_development_policy.json",
        "data/governance/legal_source_terms_registry_v1.json",
        "data/governance/legal_source_rights_capture_v1.json",
        "data/governance/legal_source_rights_evidence_v1.json",
        "scripts/acquire_legal_source.py",
        "scripts/acquire_legal_source_metadata.py",
        "scripts/capture_legal_source_rights.py",
        "scripts/extract_arlis_act.py",
        "scripts/legal_corpus_snapshot.py",
        "scripts/legal_source_intake_policy.py",
        "tests/test_acquire_legal_source.py",
        "tests/test_acquire_legal_source_metadata.py",
        "tests/test_capture_legal_source_rights.py",
        "tests/test_extract_arlis_act.py",
        "tests/test_legal_corpus_snapshot.py",
        "tests/test_legal_source_intake_policy.py",
        "docs/runbooks/legal_source_acquisition.md",
        "docs/runbooks/legal_source_rights_evidence.md",
    )
    missing = [relative for relative in required if not (ROOT / relative).is_file()]
    if missing:
        return [f"missing C4 acquisition files: {missing}"]
    try:
        authorization, development = intake_policy.load_controls()
        retrieval = _load_json(intake_policy.RETRIEVAL_POLICY_PATH)
        registry = _load_json(REGISTRY_PATH)
        rights_spec, _rights_spec_bytes = rights_evidence._validated_spec(RIGHTS_SPEC_PATH)
        evidence = rights_evidence.validate_public_manifest(RIGHTS_EVIDENCE_PATH, RIGHTS_SPEC_PATH)
        sources = development.get("sources")
        registry_sources = registry.get("sources")
        if not isinstance(sources, list) or not isinstance(registry_sources, list):
            raise LegalSourceValidationError("source registries must be arrays")
        by_id = {item.get("source_id"): item for item in sources if isinstance(item, dict)}
        terms_by_id = {item.get("source_id"): item for item in registry_sources if isinstance(item, dict)}
        evidence_by_id = {
            item.get("source_id"): item
            for item in evidence.get("sources", [])
            if isinstance(item, dict)
        }
        retrieval_by_key = {
            item.get("source_key"): item
            for item in retrieval.get("sources", [])
            if isinstance(item, dict)
        }
        if (
            set(by_id) != EXPECTED_SOURCE_IDS
            or set(terms_by_id) != EXPECTED_SOURCE_IDS
            or set(evidence_by_id) != EXPECTED_SOURCE_IDS
        ):
            raise LegalSourceValidationError("source inventory is incomplete")
        if (
            registry.get("schema_version") != 1
            or registry.get("as_of_date") != "2026-07-19"
            or registry.get("owner_authorization_sha256") != intake_policy.OWNER_RECEIPT_SHA256
            or registry.get("production_release_enabled") is not False
            or registry.get("public_corpus_redistribution_enabled") is not False
            or registry.get("source_specific_evidence_complete") is not True
            or registry.get("rights_capture_spec_path")
            != "data/governance/legal_source_rights_capture_v1.json"
            or registry.get("rights_capture_spec_sha256")
            != hashlib.sha256(RIGHTS_SPEC_PATH.read_bytes()).hexdigest()
            or registry.get("rights_evidence_path")
            != "data/governance/legal_source_rights_evidence_v1.json"
            or registry.get("rights_evidence_sha256")
            != hashlib.sha256(RIGHTS_EVIDENCE_PATH.read_bytes()).hexdigest()
            or evidence.get("owner_authorization_sha256") != intake_policy.OWNER_RECEIPT_SHA256
            or evidence.get("robots_signals_are_not_reuse_licenses") is not True
            or evidence.get("production_release_enabled") is not False
            or evidence.get("public_corpus_redistribution_enabled") is not False
            or rights_spec.get("production_release_enabled") is not False
            or rights_spec.get("public_corpus_redistribution_enabled") is not False
            or authorization.get("decision", {}).get("production_release_permitted") is not False
        ):
            raise LegalSourceValidationError("terms registry weakens the development-only boundary")
        for source_id, source in by_id.items():
            terms = terms_by_id[source_id]
            evidence_source = evidence_by_id[source_id]
            runtime_key = source.get("runtime_source_key")
            runtime = retrieval_by_key.get(runtime_key)
            metadata_only = source.get("allowed_acquisition_modes") == ["single_document_metadata_https"]
            expected_profile = "metadata_only" if metadata_only else "protected_official_content"
            if (
                runtime is None
                or terms.get("runtime_source_key") != runtime_key
                or terms.get("capture_profile") != expected_profile
                or terms.get("terms_snapshot_status") != evidence_source.get("terms_snapshot_status")
                or terms.get("robots_snapshot_status") != evidence_source.get("robots_snapshot_status")
                or terms.get("production_rights_status") != evidence_source.get("production_rights_status")
                or evidence_source.get("runtime_source_key") != runtime_key
                or evidence_source.get("capture_profile") != expected_profile
                or evidence_source.get("robots_is_reuse_license") is not False
                or evidence_source.get("production_rights_granted") is not False
                or evidence_source.get("public_body_included") is not False
                or terms.get("body_promotion_permitted") is not False
                or evidence_source.get("body_promotion_permitted") is not False
                or terms.get("metadata_discovery_permitted") is not True
                or not str(terms.get("production_rights_status", "")).startswith("HOLD_")
                or runtime.get("redistribution_status") != "not_cleared_for_public_bundle"
            ):
                raise LegalSourceValidationError(f"source terms boundary drifted for {source_id}")
    except (
        LegalSourceValidationError,
        rights_evidence.LegalSourceRightsError,
        intake_policy.IntakePolicyError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        problems.append(str(exc))
    try:
        expected = _load_json(FIXTURE_ROOT / "expected.json")
        with tempfile.TemporaryDirectory() as temporary:
            result = corpus_snapshot.build_snapshot(FIXTURE_ROOT / "spec.json", Path(temporary) / "snapshots")
            verified = corpus_snapshot.verify_snapshot(result.path)
            observed = {
                "schema_version": 1,
                "contract_version": corpus_snapshot.CONTRACT_VERSION,
                "snapshot_id": result.snapshot_id,
                "manifest_sha256": result.manifest_sha256,
                "document_count": result.document_count,
                "passage_count": result.passage_count,
                "contains_external_source_text": False,
            }
            if result != verified or observed != expected:
                problems.append("protected synthetic corpus snapshot is not reproducible")
    except (OSError, corpus_snapshot.CorpusSnapshotError, LegalSourceValidationError) as exc:
        problems.append(f"protected snapshot validation failed: {exc}")
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    for token in ("copilot-source-validate:", "scripts/validate_legal_source_acquisition.py"):
        if token not in makefile:
            problems.append(f"C4 Make enforcement is missing: {token}")
    workstream = (ROOT / "docs" / "future" / "COMMUNITY_COPILOT_WORKSTREAM.md").read_text(encoding="utf-8")
    for token in (
        "Protected acquisition foundation implemented",
        "Dated source-specific terms and robots evidence captured",
        "commercial corpus rights remain HOLD",
    ):
        if token not in workstream:
            problems.append(f"C4 workstream status is missing: {token}")
    return problems


def main() -> int:
    try:
        problems = validate()
    except (OSError, UnicodeError, ValueError, TypeError) as exc:
        problems = [f"validator error: {exc}"]
    for problem in problems:
        print(f"[legal-source-acquisition] FAIL {problem}", file=sys.stderr)
    if problems:
        return 1
    print(
        "[legal-source-acquisition] PASS protected acquisition and dated rights evidence; "
        "commercial corpus rights, production corpus, and redistribution remain disabled"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
