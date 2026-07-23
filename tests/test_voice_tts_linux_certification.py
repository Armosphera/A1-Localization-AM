from __future__ import annotations

import copy
from pathlib import Path

import pytest
from a1_voice_tts import VoiceTTSError
from a1_voice_tts.linux_certification import (
    ROUTE_PROFILES,
    digest,
    expected_lock,
    load_lock,
    runtime_tree_sha256,
    validate_matrix_receipt,
    validate_probe_receipt,
    write_lock,
)

import scripts.run_voice_tts_linux_certification as runner
from scripts.run_voice_tts_linux_certification import main

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "packaging/voice_tts_linux/runtime-lock.json"
CHECKSUM = ROOT / "packaging/voice_tts_linux/runtime-lock.sha256"


def _probe(lock: dict, lock_sha256: str, platform_name: str) -> dict:
    return {
        "architecture": lock["expected_architectures"][platform_name],
        "audio_bytes": 1000,
        "candidate_id": lock["candidate_id"],
        "customer_data_used": False,
        "gid": 65534,
        "latency_ms": 250,
        "lock_sha256": lock_sha256,
        "manifest_sha256": lock["manifest_sha256"],
        "network_operation_attempted": False,
        "output_sha256": "a" * 64,
        "platform": "linux",
        "production_enabled": False,
        "provider": "piper_local",
        "quality_certified": False,
        "schema_version": 1,
        "selection_sha256": lock["selection_sha256"],
        "status": "PASS_TTS_LINUX_RUNTIME_CANDIDATE",
        "synthetic_input": True,
        "uid": 65534,
    }


def _matrix(lock: dict, lock_sha256: str) -> dict:
    platforms = []
    for index, platform_name in enumerate(lock["expected_architectures"], start=1):
        probe = _probe(lock, lock_sha256, platform_name)
        platforms.append(
            {
                "image_id": f"sha256:{index:064x}",
                "platform": platform_name,
                "probe": probe,
                "probe_sha256": digest(probe),
            }
        )
    return {
        "build_network_used_for_hash_pinned_dependencies": True,
        "certified_at": "2026-07-21T00:00:00Z",
        "customer_data_used": False,
        "lock_sha256": lock_sha256,
        "platforms": platforms,
        "production_enabled": False,
        "quality_certified": False,
        "runtime_network": "none",
        "runtime_tree_sha256": lock["runtime_tree_sha256"],
        "schema_version": 1,
        "status": "PASS_TTS_DUAL_ARCH_LINUX_RUNTIME_CANDIDATE",
    }


def test_current_linux_lock_binds_runtime_and_stays_non_promoting(capsys):
    lock, lock_sha256 = load_lock(ROOT, LOCK, CHECKSUM)
    assert lock["runtime_tree_sha256"] == runtime_tree_sha256(ROOT)
    assert list(lock["expected_architectures"]) == ["linux/amd64", "linux/arm64"]
    assert lock["quality_certified"] is False
    assert lock["production_enabled"] is False
    assert main(["validate"]) == 0
    assert lock_sha256 in capsys.readouterr().out


def test_probe_and_matrix_receipts_reject_quality_or_production_bypass():
    lock, lock_sha256 = load_lock(ROOT, LOCK, CHECKSUM)
    for platform_name in lock["expected_architectures"]:
        validate_probe_receipt(
            _probe(lock, lock_sha256, platform_name),
            lock=lock,
            lock_sha256=lock_sha256,
            platform_name=platform_name,
        )
    matrix = _matrix(lock, lock_sha256)
    validate_matrix_receipt(matrix, lock=lock, lock_sha256=lock_sha256)
    promoted = copy.deepcopy(matrix)
    promoted["quality_certified"] = True
    with pytest.raises(VoiceTTSError, match="tts_linux_matrix_receipt_invalid"):
        validate_matrix_receipt(promoted, lock=lock, lock_sha256=lock_sha256)


def test_a1voice_profile_lock_and_receipt_validate(tmp_path):
    # The a1voice profile is selectable but NOT the live lock (piper is). Build
    # an a1voice lock in a temp path and prove the governance validates it.
    lock_path = tmp_path / "a1voice-lock.json"
    checksum_path = tmp_path / "a1voice-lock.sha256"
    write_lock(ROOT, lock_path, checksum_path, candidate_id="a1voice-armenian-evaluation")
    lock, lock_sha256 = load_lock(ROOT, lock_path, checksum_path)
    assert lock["candidate_id"] == "a1voice-armenian-evaluation"
    assert lock["voice_ref_sha256"] == ROUTE_PROFILES["a1voice-armenian-evaluation"]["artifacts"]["voice_ref_sha256"]
    assert lock["production_enabled"] is False and lock["quality_certified"] is False

    for platform_name in lock["expected_architectures"]:
        probe = _probe(lock, lock_sha256, platform_name)
        probe["provider"] = "a1voice_local"  # must match the a1voice profile
        validate_probe_receipt(probe, lock=lock, lock_sha256=lock_sha256, platform_name=platform_name)
        # a piper receipt against the a1voice lock is rejected
        wrong = dict(probe, provider="piper_local")
        with pytest.raises(VoiceTTSError, match="tts_linux_probe_receipt_invalid"):
            validate_probe_receipt(wrong, lock=lock, lock_sha256=lock_sha256, platform_name=platform_name)


def test_expected_lock_rejects_unknown_candidate():
    with pytest.raises(VoiceTTSError, match="tts_linux_candidate_unknown"):
        expected_lock(ROOT, candidate_id="not-a-real-candidate")


def test_runner_certifies_a1voice_with_docker_mocked(tmp_path, monkeypatch):
    # Exercises the runner orchestration for the a1voice profile end-to-end with
    # Docker + the voice digest mocked (no containers built here). Proves the
    # candidate/profile/lock wiring produces a valid dual-arch matrix receipt.
    candidate = "a1voice-armenian-evaluation"
    lock = expected_lock(ROOT, candidate)
    lock_sha256 = runner.hashlib.sha256(runner.canonical_json(lock)).hexdigest()

    def fake_run(command, *, capture=False):
        if command[:2] == ["docker", "image"]:
            return "sha256:" + "b" * 64
        if command[:2] == ["docker", "run"]:
            platform_name = command[command.index("--platform") + 1]
            probe = {
                "architecture": lock["expected_architectures"][platform_name],
                "audio_bytes": 2000,
                "candidate_id": candidate,
                "customer_data_used": False,
                "gid": 65534,
                "latency_ms": 400,
                "lock_sha256": lock_sha256,
                "manifest_sha256": lock["manifest_sha256"],
                "network_operation_attempted": False,
                "output_sha256": "c" * 64,
                "platform": "linux",
                "production_enabled": False,
                "provider": "a1voice_local",
                "quality_certified": False,
                "schema_version": 1,
                "selection_sha256": lock["selection_sha256"],
                "status": "PASS_TTS_LINUX_RUNTIME_CANDIDATE",
                "synthetic_input": True,
                "uid": 65534,
            }
            return runner.json.dumps(probe)
        return ""

    monkeypatch.setattr(runner, "_run", fake_run)
    monkeypatch.setattr(runner, "_file_sha256", lambda _p: lock["voice_ref_sha256"])
    (tmp_path / "samvel.wav").write_bytes(b"RIFFsamvel-placeholder")
    weights = tmp_path / "weights"
    weights.mkdir()
    output = tmp_path / "a1voice-receipt.json"

    result = runner._certify(candidate, tmp_path, output, weights)
    assert result["status"] == "PASS_TTS_DUAL_ARCH_LINUX_RUNTIME_CANDIDATE"
    assert output.is_file()


def test_runner_a1voice_requires_weights_dir(tmp_path, monkeypatch):
    candidate = "a1voice-armenian-evaluation"
    lock = expected_lock(ROOT, candidate)
    monkeypatch.setattr(runner, "_file_sha256", lambda _p: lock["voice_ref_sha256"])
    (tmp_path / "samvel.wav").write_bytes(b"RIFFsamvel-placeholder")
    with pytest.raises(ValueError, match="weights-dir"):
        runner._certify(candidate, tmp_path, tmp_path / "out.json", None)


def test_lock_checksum_or_source_drift_is_rejected(tmp_path):
    lock = tmp_path / "runtime-lock.json"
    checksum = tmp_path / "runtime-lock.sha256"
    lock.write_bytes(LOCK.read_bytes() + b" ")
    checksum.write_text(CHECKSUM.read_text(encoding="ascii"), encoding="ascii")
    with pytest.raises(VoiceTTSError, match="tts_linux_lock_mismatch"):
        load_lock(ROOT, lock, checksum)
