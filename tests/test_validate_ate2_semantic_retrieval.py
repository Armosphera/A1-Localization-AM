"""Release validation for the query-free ATE-2 domain benchmark summary."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest

from scripts.validate_ate2_semantic_retrieval import (
    DOMAIN_EVALUATION_PATH,
    DOMAIN_EVALUATION_SHA256,
    _contains_private_case_fields,
    domain_evaluation_release_summary,
    load_domain_evaluation_summary,
)

ROOT = Path(__file__).resolve().parents[1]


def _model_lock_sha256() -> str:
    return hashlib.sha256((ROOT / "data/governance/ate2_legal_semantic_lock_v1.json").read_bytes()).hexdigest()


def test_tracked_domain_summary_is_exact_query_free_and_nonproduction() -> None:
    summary = load_domain_evaluation_summary(ROOT, model_lock_sha256=_model_lock_sha256())
    release = domain_evaluation_release_summary(summary)

    assert hashlib.sha256((ROOT / DOMAIN_EVALUATION_PATH).read_bytes()).hexdigest() == DOMAIN_EVALUATION_SHA256
    assert not _contains_private_case_fields(summary)
    assert release["full_domain_development_evaluation_passed"] is True
    assert release["full_armenian_accounting_tax_production_evaluation_passed"] is False
    assert release["expert_benchmark_label_reviewed"] is False
    assert release["case_level_details_committed"] is False
    assert release["production_enabled"] is False


def test_domain_summary_rejects_content_drift(tmp_path: Path) -> None:
    target = tmp_path / DOMAIN_EVALUATION_PATH
    target.parent.mkdir(parents=True)
    policy = tmp_path / "data/governance/ate2_domain_benchmark_policy_v1.json"
    shutil.copyfile(ROOT / DOMAIN_EVALUATION_PATH, target)
    shutil.copyfile(ROOT / "data/governance/ate2_domain_benchmark_policy_v1.json", policy)
    target.write_bytes(target.read_bytes().replace(b'"case_count":51', b'"case_count":50'))

    with pytest.raises(ValueError, match="hash differs"):
        load_domain_evaluation_summary(tmp_path, model_lock_sha256=_model_lock_sha256())


def test_domain_summary_rejects_symbolic_link(tmp_path: Path) -> None:
    target = tmp_path / DOMAIN_EVALUATION_PATH
    target.parent.mkdir(parents=True)
    target.symlink_to(ROOT / DOMAIN_EVALUATION_PATH)

    with pytest.raises(ValueError, match="unsafe"):
        load_domain_evaluation_summary(tmp_path, model_lock_sha256=_model_lock_sha256())
