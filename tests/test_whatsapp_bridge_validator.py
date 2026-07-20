from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml

from scripts.validate_whatsapp_bridge import ValidationError, validate

ROOT = Path(__file__).resolve().parents[1]


def test_tracked_whatsapp_bridge_candidate_passes_static_validation():
    result = validate(ROOT)
    assert result["status"] == "PASS_DEVELOPMENT_CANDIDATE_DISABLED"
    assert result["provider_enabled"] is False
    assert result["production_enabled"] is False


def test_validator_rejects_activation_overclaim(tmp_path: Path):
    release_path = ROOT / "release/whatsapp_bridge_development.yml"
    release = yaml.safe_load(release_path.read_text(encoding="utf-8"))
    changed = copy.deepcopy(release)
    changed["runtime"]["production_enabled"] = True

    replacement_root = tmp_path / "replacement"
    replacement_root.mkdir()
    for item in ROOT.iterdir():
        (replacement_root / item.name).symlink_to(item, target_is_directory=item.is_dir())
    (replacement_root / "release").unlink()
    (replacement_root / "release").mkdir()
    for item in (ROOT / "release").iterdir():
        if item.name != release_path.name:
            target = replacement_root / "release" / item.name
            if item.name == "a1-suite-successor-ed25519-public.pem":
                target.write_bytes(item.read_bytes())
            else:
                target.symlink_to(item, target_is_directory=item.is_dir())
    (replacement_root / "release" / release_path.name).write_text(yaml.safe_dump(changed), encoding="utf-8")
    with pytest.raises(ValidationError, match="production must remain disabled"):
        validate(replacement_root)
