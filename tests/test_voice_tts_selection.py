from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from a1_voice_tts import VoiceTTSError, load_selection

from scripts.validate_voice_tts_selection import main

ROOT = Path(__file__).resolve().parents[1]
SELECTION = ROOT / "packaging/voice_tts_linux/selection.json"
CHECKSUM = ROOT / "packaging/voice_tts_linux/selection.sha256"


def _candidate(tmp_path: Path, mutate) -> tuple[Path, Path]:
    payload = json.loads(SELECTION.read_text(encoding="utf-8"))
    mutate(payload)
    raw = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    selection = tmp_path / "selection.json"
    selection.write_bytes(raw)
    checksum = tmp_path / "selection.sha256"
    checksum.write_text(f"{hashlib.sha256(raw).hexdigest()}  selection.json\n", encoding="ascii")
    return selection, checksum


def test_selection_is_checksummed_and_production_fail_closed(capsys):
    selection, checksum = load_selection(SELECTION, CHECKSUM)
    assert checksum == "d48929a68abbded03ffb241a838c95d0aae8642ad3425a07890442e014c7cbdb"
    assert selection["production_defaults"] == {"hy": None, "ru": None, "ar": None, "en": None}
    assert selection["quality_policy"]["armenian_release_blocking"] is True
    assert selection["quality_policy"]["robotic_fallback_allowed"] is False
    assert selection["runtime_controls"]["allow_cross_language_fallback"] is False
    assert selection["evaluation_priority"]["managed"][0] == "azure-hy-am-neural-evaluation"
    assert selection["managed_candidates"][1]["model_id"] == "eleven_v3"
    assert main([]) == 0
    assert "production=false" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda payload: payload.update({"customer_production_enabled": True}), "production_must_remain_disabled"),
        (lambda payload: payload["production_defaults"].update({"hy": "edmon-speecht5-hy-evaluation"}), "production_default_forbidden"),
        (lambda payload: payload["quality_policy"].update({"robotic_fallback_allowed": True}), "quality_policy_invalid"),
        (
            lambda payload: payload["runtime_controls"].update({"allow_cross_language_fallback": True}),
            "runtime_controls_invalid",
        ),
        (lambda payload: payload["candidates"][0].update({"production_eligible": True}), "uncertified_candidate_promoted"),
        (lambda payload: payload["candidates"][0].update({"snapshot_sha": "0" * 40}), "candidate_identity_not_approved"),
        (
            lambda payload: payload["managed_candidates"][0].update({"voice_ids": ["hy-AM-UnreviewedNeural"]}),
            "managed_candidate_identity_not_approved",
        ),
        (lambda payload: payload["commercially_blocked_models"][1].update({"commercial_default_allowed": True}), "blocked_model_invalid"),
    ],
)
def test_selection_rejects_quality_license_or_identity_bypass(tmp_path, mutate, code):
    selection, checksum = _candidate(tmp_path, mutate)
    with pytest.raises(VoiceTTSError, match=code):
        load_selection(selection, checksum)


def test_checksum_drift_is_rejected_before_semantic_validation(tmp_path):
    selection = tmp_path / "selection.json"
    selection.write_bytes(SELECTION.read_bytes() + b" ")
    checksum = tmp_path / "selection.sha256"
    checksum.write_text(CHECKSUM.read_text(encoding="ascii"), encoding="ascii")
    with pytest.raises(VoiceTTSError, match="selection_checksum_mismatch"):
        load_selection(selection, checksum)
