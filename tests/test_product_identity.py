"""Product identity policy and historical-evidence regressions."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.validate_product_identity import ProductIdentityError, validate

ROOT = Path(__file__).resolve().parents[1]


def _policy() -> dict:
    return json.loads((ROOT / "data/governance/product_identity.json").read_text(encoding="utf-8"))


def _write_policy(root: Path, policy: dict) -> None:
    path = root / "data/governance/product_identity.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(policy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _minimal_policy() -> dict:
    source = _policy()
    return {
        **source,
        "required_identity_paths": ["README.md"],
        "literal_definition_paths": ["data/governance/product_identity.json"],
        "historical_literal_paths": {},
        "scan_extensions": [".json", ".md"],
        "scan_extensionless_files": ["README.md"],
    }


def test_current_product_identity_contract_passes():
    result = validate(ROOT)

    assert result["status"] == "PASS_PRODUCT_IDENTITY"
    assert result["historical_artifacts"] == 7


def test_active_release_guidance_separates_historical_v1_from_current_development():
    policy = _policy()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    quickstart = (ROOT / "docs/operator_quickstart_v1.0.md").read_text(encoding="utf-8")
    cutover = (ROOT / "docs/production_cutover_runbook_v1.0.md").read_text(encoding="utf-8")

    assert "v1.0.0 production-pilot baseline; post-v1.0 development is unpromoted" in readme
    assert "This is not a finished ERP product" not in readme
    assert policy["public_attribution"] in quickstart
    assert policy["public_attribution"] in cutover
    assert "Do not rebuild, rename internally, retag, or republish `v1.0.0`" in quickstart
    assert "2146fde8c1738eb62e2c45532e2585200f921c5cd41533c3a991449388590795" in quickstart
    assert policy["historical_literal_paths"]["RELEASE_MANIFEST.json"]["sha256"] == hashlib.sha256(
        (ROOT / "RELEASE_MANIFEST.json").read_bytes()
    ).hexdigest()


def test_new_prohibited_label_fails_closed(tmp_path: Path):
    policy = _minimal_policy()
    _write_policy(tmp_path, policy)
    (tmp_path / "README.md").write_text(policy["public_attribution"] + "\n", encoding="utf-8")
    (tmp_path / "active.md").write_text(policy["prohibited_public_labels"][0] + "\n", encoding="utf-8")

    with pytest.raises(ProductIdentityError, match="prohibited public product label"):
        validate(tmp_path)


def test_historical_exception_is_hash_bound(tmp_path: Path):
    policy = _minimal_policy()
    historical = tmp_path / "historical.md"
    historical.write_text(policy["prohibited_public_labels"][0] + "\n", encoding="utf-8")
    policy["historical_literal_paths"] = {
        "historical.md": {
            "sha256": hashlib.sha256(historical.read_bytes()).hexdigest(),
            "reason": "synthetic immutable historical fixture",
        }
    }
    _write_policy(tmp_path, policy)
    (tmp_path / "README.md").write_text(policy["public_attribution"] + "\n", encoding="utf-8")

    assert validate(tmp_path)["historical_artifacts"] == 1

    historical.write_text(policy["prohibited_public_labels"][1] + "\n", encoding="utf-8")
    with pytest.raises(ProductIdentityError, match="historical identity artifact changed"):
        validate(tmp_path)
