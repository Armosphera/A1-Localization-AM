from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest

from scripts.translation_runtime_evidence import (
    DEFAULT_OUTPUT,
    TOOLCHAIN_FILES,
    TranslationRuntimeEvidenceError,
    build_manifest,
    canonical_json,
    check_runtime_images,
    validate_manifest,
    write_manifest,
)

ODOO_IMAGE = "odoo:19@sha256:" + "a" * 64
POSTGRES_IMAGE = "postgres:16.14@sha256:" + "b" * 64
GRAPH = "1" * 64
MODULES = "2" * 64


def _write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, (dict, list)):
        path.write_bytes(canonical_json(payload))
    else:
        path.write_text(str(payload), encoding="utf-8")


def _fixture(root: Path) -> tuple[Path, Path]:
    for relative in TOOLCHAIN_FILES:
        _write(root / relative, f"fixture:{relative}\n")
    _write(
        root / "data/governance/odoo_install_matrix_v0.8.json",
        {
            "optional_docker_runtime": {
                "odoo_image": ODOO_IMAGE,
                "postgres_image": POSTGRES_IMAGE,
            }
        },
    )
    inventory_path = root / "i18n/exact_pot/inventory.json"
    _write(
        inventory_path,
        {
            "graph_sha256": GRAPH,
            "installed_modules_sha256": MODULES,
            "modules": {"base": {"translated": 3}},
        },
    )
    coverage = {
        "graph_sha256": GRAPH,
        "installed_modules_sha256": MODULES,
        "modules": {"base": {"translated": 3}},
        "production_ready": True,
        "review_pending": 0,
        "source_inventory_sha256": hashlib.sha256(inventory_path.read_bytes()).hexdigest(),
        "totals": {"modules": 1, "terms": 3, "translated": 3},
    }
    _write(root / "i18n/coverage.json", coverage)
    _write(root / "i18n/overlays/inventory.json", coverage)
    _write(
        root / "data/review/translation_h2_completion.json",
        {
            "exact_graph_review_pending_occurrences": 0,
            "graph_sha256": GRAPH,
            "production_translation_approved": True,
            "status": "PASS_H2_COMPLETE",
            "total_approved_decisions": 2,
            "total_approved_occurrences": 3,
        },
    )
    code_path = root / "i18n/.runtime-code-report.json"
    roundtrip_path = root / "i18n/.runtime/roundtrip.json"
    _write(
        code_path,
        {
            "graph_sha256": GRAPH,
            "installed_modules_sha256": MODULES,
            "issues": [],
            "javascript_entries": 2,
            "ok": True,
            "python_entries": 1,
        },
    )
    _write(
        roundtrip_path,
        {
            "compared_entries": 3,
            "expected_entries": 3,
            "graph_sha256": GRAPH,
            "installed_modules_sha256": MODULES,
            "issues": [],
            "modules": 1,
            "ok": True,
            "ownership_normalized_entries": 0,
            "source_equal_normalized_entries": 1,
        },
    )
    return code_path, roundtrip_path


def _build(root: Path) -> dict:
    payload = build_manifest(
        root,
        odoo_image=ODOO_IMAGE,
        postgres_image=POSTGRES_IMAGE,
    )
    write_manifest(root / DEFAULT_OUTPUT, payload)
    return payload


def test_build_and_validate_exact_value_free_runtime_evidence(tmp_path):
    root = tmp_path / "repo"
    code_path, roundtrip_path = _fixture(root)
    payload = _build(root)
    assert validate_manifest(root, require_runtime_inputs=True) == payload
    assert payload["value_free"] is True
    assert payload["does_not_replace_linguistic_review"] is True
    assert payload["runtime"]["roundtrip_compared_entries"] == 3
    assert payload["runtime"]["ownership_normalized_entries"] == 0
    assert (
        "packaging/odoo_runtime_uat/docker-compose.runtime-uat.yml"
        in payload["toolchain_sha256"]
    )

    code_path.unlink()
    roundtrip_path.unlink()
    assert validate_manifest(root) == payload
    with pytest.raises(TranslationRuntimeEvidenceError, match="runtime_input_reports_required"):
        validate_manifest(root, require_runtime_inputs=True)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda code, _roundtrip: code.update(graph_sha256="f" * 64),
        lambda code, _roundtrip: code.update(ok=False),
        lambda code, _roundtrip: code.update(issues=["drift"]),
        lambda _code, roundtrip: roundtrip.update(compared_entries=2),
        lambda _code, roundtrip: roundtrip.update(ownership_normalized_entries=4),
        lambda _code, roundtrip: roundtrip.update(source_equal_normalized_entries=4),
    ],
)
def test_build_rejects_unbound_failed_or_incomplete_runtime_reports(tmp_path, mutate):
    root = tmp_path / "repo"
    code_path, roundtrip_path = _fixture(root)
    code = json.loads(code_path.read_text(encoding="utf-8"))
    roundtrip = json.loads(roundtrip_path.read_text(encoding="utf-8"))
    mutate(code, roundtrip)
    _write(code_path, code)
    _write(roundtrip_path, roundtrip)
    with pytest.raises(TranslationRuntimeEvidenceError):
        _build(root)


def test_validation_rejects_artifact_or_toolchain_drift(tmp_path):
    root = tmp_path / "repo"
    _fixture(root)
    payload = _build(root)
    tampered = copy.deepcopy(payload)
    tampered["runtime"]["python_entries"] += 1
    write_manifest(root / DEFAULT_OUTPUT, tampered)
    with pytest.raises(TranslationRuntimeEvidenceError, match="runtime_evidence_report_drift"):
        validate_manifest(root)

    write_manifest(root / DEFAULT_OUTPUT, payload)
    (root / TOOLCHAIN_FILES[0]).write_text("changed\n", encoding="utf-8")
    with pytest.raises(TranslationRuntimeEvidenceError, match="runtime_evidence_static_drift:toolchain_sha256"):
        validate_manifest(root)


def test_validation_rejects_partial_runtime_inputs(tmp_path):
    root = tmp_path / "repo"
    code_path, _roundtrip_path = _fixture(root)
    _build(root)
    code_path.unlink()
    with pytest.raises(TranslationRuntimeEvidenceError, match="runtime_input_reports_incomplete"):
        validate_manifest(root)


def test_runtime_image_tuple_rejects_tag_only_or_wrong_digest(tmp_path):
    root = tmp_path / "repo"
    _fixture(root)
    assert check_runtime_images(root, odoo_image=ODOO_IMAGE, postgres_image=POSTGRES_IMAGE) == {
        "odoo": ODOO_IMAGE,
        "postgres": POSTGRES_IMAGE,
    }
    with pytest.raises(TranslationRuntimeEvidenceError, match="runtime_image_tuple_mismatch"):
        check_runtime_images(root, odoo_image="odoo:19", postgres_image=POSTGRES_IMAGE)
