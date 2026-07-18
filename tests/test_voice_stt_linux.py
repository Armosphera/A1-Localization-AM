from __future__ import annotations

import hashlib
import json
import stat
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import MethodType

import a1_voice_stt.contract as voice_contract
import pytest
from a1_voice_stt.contract import (
    ArtifactIdentity,
    RuntimeApproval,
    identity_payload,
    load_approval,
    load_lock,
    load_runtime_certification_receipt,
    validate_runtime_certification_receipt,
    write_private_json,
)
from a1_voice_stt.errors import VoiceSTTError
from a1_voice_stt.runner import (
    TranscriptionResult,
    VoiceRunner,
    _copy_media,
    _parse_result,
)

import scripts.voice_stt_linux as voice_admin
from scripts.voice_stt_linux import main as voice_admin_main

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "packaging/voice_stt_linux/lock.json"
CHECKSUM = ROOT / "packaging/voice_stt_linux/lock.sha256"
TEMPLATE = ROOT / "packaging/voice_stt_linux/openclaw.audio.template.json"
LAUNCHER = ROOT / "services/a1_voice_stt/bin/a1-voice-transcribe"
PRIMARY = "armenian-whisper-large-v3-turbo-44df5fa4-f16"
FALLBACK = "whisper-large-v3-5359861c-f16"


def locked() -> tuple[dict, str]:
    return load_lock(LOCK, CHECKSUM)


def test_exact_primary_and_fallback_source_identities_are_locked():
    lock, lock_sha256 = locked()
    assert lock_sha256 == "7f3d8ceee2b738924859d74c8a85b0f695ef540f0ce3758cffc3fd8097e052c4"
    assert lock["provider_chain"] == [PRIMARY, FALLBACK]
    primary, fallback = lock["model_profiles"]
    assert primary["role"] == "primary"
    assert primary["source"]["snapshot_sha"] == "44df5fa4c1f349ac68505fb17dc1933cfc465180"
    assert primary["runtime_sha256"] == "381e511b099560f3eeb0c988ad4658a7fe0d169fb78421ec381b2043fb01c793"
    assert primary["runtime_size"] == 1_624_555_275
    assert fallback["role"] == "fallback"
    assert fallback["runtime_sha256"] == "64d182b440b98d5203c4f9bd541544d84c605196c4f7b845dfa11fb23594d1e2"
    assert fallback["runtime_size"] == 3_095_033_483
    assert lock["runtime_engine"]["source"]["commit"] == "23ee03506a91ac3d3f0071b40e66a430eebdfa1d"
    assert lock["runtime_engine"]["version"] == "1.8.6"
    assert lock["openclaw_contract"] == {
        "config_path": "tools.media",
        "integration": "explicit_cli",
        "template_sha256": "7a9f5bd384494955aee97b1f1e80ede90e0b485c322510366170f60a13250dfa",
        "tested_version": "2026.7.1",
    }
    assert lock["architecture_certifications"] == []
    assert lock["customer_production_enabled"] is False


def test_packaged_launcher_resolves_its_sibling_python_package():
    completed = subprocess.run(
        [sys.executable, str(LAUNCHER), "--help"],
        cwd="/",
        env={"LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin"},
        capture_output=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0
    assert b"--language-hint" in completed.stdout


def test_lock_checksum_rejects_any_change(tmp_path):
    payload = json.loads(LOCK.read_text(encoding="utf-8"))
    payload["customer_production_enabled"] = True
    candidate = tmp_path / "lock.json"
    candidate.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    checksum = tmp_path / "lock.sha256"
    checksum.write_text(CHECKSUM.read_text(encoding="ascii"), encoding="ascii")
    with pytest.raises(VoiceSTTError, match="lock_checksum_mismatch"):
        load_lock(candidate, checksum)


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (
            lambda payload: payload["model_profiles"][0]["source"].update({"repository": "unapproved/model"}),
            "model_identity_not_approved",
        ),
        (
            lambda payload: payload["runtime_engine"]["source"].update({"tag": "v1.9.1"}),
            "runtime_source_not_approved",
        ),
        (
            lambda payload: payload["model_profiles"][0]["source"]["files"].append(
                {"path": "training_args.bin", "sha256": "0" * 64, "size": 1}
            ),
            "model_source_file_set_invalid",
        ),
    ],
)
def test_semantic_lock_rejects_source_or_runtime_drift_even_with_matching_checksum(tmp_path, mutate, code):
    payload = json.loads(LOCK.read_text(encoding="utf-8"))
    mutate(payload)
    candidate = tmp_path / "candidate.json"
    raw = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    candidate.write_bytes(raw)
    checksum = tmp_path / "candidate.sha256"
    checksum.write_text(f"{hashlib.sha256(raw).hexdigest()}  {candidate.name}\n", encoding="ascii")
    with pytest.raises(VoiceSTTError, match=code):
        load_lock(candidate, checksum)


def _runtime_certification_receipt(lock: dict, lock_sha256: str) -> dict:
    models = {}
    for index, profile_id in enumerate(lock["provider_chain"]):
        profile = next(item for item in lock["model_profiles"] if item["profile_id"] == profile_id)
        models[profile_id] = {
            "sha256": profile["runtime_sha256"],
            "size": profile["runtime_size"],
            "smoke": {
                "detected_language": "hy",
                "elapsed_seconds": float(index + 1),
                "output_sha256": f"{index + 3:064x}",
                "output_size": 512 + index,
                "status": "PASS_MODEL_LOAD",
            },
        }
    return {
        "audio_or_transcript_emitted": False,
        "binary": {"sha256": "1" * 64, "size": 1024},
        "certifier_sha256": lock["runtime_certification"]["certifier_sha256"],
        "created_at": "2026-07-18T12:00:00Z",
        "customer_production_certified": False,
        "host": {
            "execution_environment": "native_linux_host",
            "kernel_release": "6.8.0-test",
            "os_id": "ubuntu",
            "os_version_id": "24.04",
            "platform": "linux/arm64",
            "virtualization": "apple",
        },
        "lock_sha256": lock_sha256,
        "models": models,
        "production_gate_satisfied": False,
        "quality_gate_satisfied": False,
        "release_effect": "none",
        "runtime": {"threads": 4, "timeout_seconds": 300},
        "schema_version": 1,
        "smoke_audio": {
            "sha256": lock["runtime_certification"]["smoke_audio"]["sha256"],
            "size": lock["runtime_certification"]["smoke_audio"]["size"],
        },
        "source_network_used": False,
        "status": "PASS_NATIVE_LINUX_RUNTIME_CANDIDATE",
    }


def test_runtime_certification_receipt_is_exact_value_free_and_nonpromoting(tmp_path):
    lock, lock_sha256 = locked()
    payload = _runtime_certification_receipt(lock, lock_sha256)
    validate_runtime_certification_receipt(payload, lock=lock, lock_sha256=lock_sha256)
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    private.chmod(0o700)
    receipt = private / "runtime.json"
    write_private_json(receipt, payload)
    loaded = load_runtime_certification_receipt(receipt, lock=lock, lock_sha256=lock_sha256)
    assert loaded == payload
    serialized = receipt.read_text(encoding="utf-8")
    assert '"path"' not in serialized
    assert "sample transcript" not in serialized
    assert stat.S_IMODE(receipt.stat().st_mode) == 0o600


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda value: value.update(production_gate_satisfied=True), "runtime_certification_boundary_invalid"),
        (lambda value: value.update(audio_or_transcript_emitted=True), "runtime_certification_boundary_invalid"),
        (
            lambda value: value["models"][PRIMARY].update(sha256="0" * 64),
            "runtime_certification_model_mismatch",
        ),
        (
            lambda value: value["models"][PRIMARY]["smoke"].update(output_size=2 * 1024 * 1024),
            "runtime_certification_smoke_invalid",
        ),
        (
            lambda value: value["host"].update(execution_environment="container"),
            "runtime_certification_host_invalid",
        ),
    ],
)
def test_runtime_certification_rejects_overclaim_drift_or_unsafe_host(mutate, code):
    lock, lock_sha256 = locked()
    payload = _runtime_certification_receipt(lock, lock_sha256)
    mutate(payload)
    with pytest.raises(VoiceSTTError, match=code):
        validate_runtime_certification_receipt(payload, lock=lock, lock_sha256=lock_sha256)


def test_runtime_certification_receipt_rejects_world_readable_file(tmp_path):
    lock, lock_sha256 = locked()
    receipt = tmp_path / "runtime.json"
    receipt.write_text(json.dumps(_runtime_certification_receipt(lock, lock_sha256)) + "\n", encoding="utf-8")
    receipt.chmod(0o644)
    with pytest.raises(VoiceSTTError, match="runtime_certification_receipt_permissions_invalid"):
        load_runtime_certification_receipt(receipt, lock=lock, lock_sha256=lock_sha256)


def test_native_linux_certification_rejects_container_marker(monkeypatch):
    monkeypatch.setattr(voice_admin, "platform_name", lambda: "linux/arm64")
    original_exists = Path.exists
    monkeypatch.setattr(Path, "exists", lambda self: str(self) == "/.dockerenv" or original_exists(self))
    with pytest.raises(VoiceSTTError, match="native_linux_host_required"):
        voice_admin._native_linux_host_identity()


def test_runtime_certification_rejects_timeout_above_bounded_compatibility_window(tmp_path, capsys):
    result = voice_admin_main(
        [
            "certify-runtime",
            "--binary",
            str(tmp_path / "whisper-cli"),
            "--primary-model",
            str(tmp_path / "primary.bin"),
            "--fallback-model",
            str(tmp_path / "fallback.bin"),
            "--smoke-audio",
            str(tmp_path / "sample.wav"),
            "--timeout-seconds",
            "3601",
            "--output",
            str(tmp_path / "runtime.json"),
        ]
    )
    assert result == 2
    assert capsys.readouterr().err.strip() == "a1_voice_stt:runtime_certification_runtime_invalid"


def test_runtime_certification_command_writes_only_minimized_evidence(tmp_path, monkeypatch, capsys):
    lock, _lock_sha256 = locked()
    binary = tmp_path / "whisper-cli"
    binary.write_text(
        "#!/bin/sh\nprintf '%s\\n' 'supported audio formats: flac, mp3, ogg, wav --output-json-full --language --no-fallback --suppress-nst'\n",
        encoding="utf-8",
    )
    binary.chmod(0o700)
    primary = tmp_path / "primary.bin"
    fallback = tmp_path / "fallback.bin"
    primary.write_bytes(b"primary")
    fallback.write_bytes(b"fallback")
    primary.chmod(0o600)
    fallback.chmod(0o600)
    audio = tmp_path / "sample.wav"
    audio.write_bytes(b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 2036)
    audio.chmod(0o600)
    output_dir = tmp_path / "evidence"
    output_dir.mkdir(mode=0o700)
    output_dir.chmod(0o700)
    output = output_dir / "runtime.json"

    monkeypatch.setattr(
        voice_admin,
        "_native_linux_host_identity",
        lambda: {
            "execution_environment": "native_linux_host",
            "kernel_release": "6.8.0-test",
            "os_id": "ubuntu",
            "os_version_id": "24.04",
            "platform": "linux/arm64",
            "virtualization": "apple",
        },
    )
    monkeypatch.setattr(
        voice_admin,
        "_model_identities",
        lambda _lock, _primary, _fallback: {
            profile["profile_id"]: {"sha256": profile["runtime_sha256"], "size": profile["runtime_size"]}
            for profile in lock["model_profiles"]
        },
    )
    monkeypatch.setattr(
        voice_admin,
        "_run_model_smoke",
        lambda **_kwargs: {
            "detected_language": "hy",
            "elapsed_seconds": 1.0,
            "output_sha256": "4" * 64,
            "output_size": 512,
            "status": "PASS_MODEL_LOAD",
        },
    )
    original_identity = voice_admin.identity_payload
    expected_audio = lock["runtime_certification"]["smoke_audio"]

    def certification_identity(path):
        if Path(path) == audio:
            return {
                "ctime_ns": 1,
                "device": 1,
                "inode": 1,
                "mtime_ns": 1,
                "path": str(audio),
                "sha256": expected_audio["sha256"],
                "size": expected_audio["size"],
            }
        return original_identity(path)

    monkeypatch.setattr(voice_admin, "identity_payload", certification_identity)
    result = voice_admin_main(
        [
            "certify-runtime",
            "--binary",
            str(binary),
            "--primary-model",
            str(primary),
            "--fallback-model",
            str(fallback),
            "--smoke-audio",
            str(audio),
            "--threads",
            "8",
            "--timeout-seconds",
            "3600",
            "--output",
            str(output),
        ]
    )
    assert result == 0
    receipt = json.loads(output.read_text(encoding="utf-8"))
    assert receipt["production_gate_satisfied"] is False
    assert receipt["quality_gate_satisfied"] is False
    assert receipt["runtime"] == {"threads": 8, "timeout_seconds": 3600}
    assert '"path"' not in output.read_text(encoding="utf-8")
    assert "sample transcript" not in capsys.readouterr().out


def _local_approval_files(tmp_path, *, platform: str = "linux/amd64", expires_days: int = 1, extra=None):
    lock, lock_sha256 = locked()
    binary = tmp_path / "whisper-cli"
    binary.write_bytes(b"#!/bin/sh\n")
    binary.chmod(0o700)
    primary = tmp_path / "primary.bin"
    fallback = tmp_path / "fallback.bin"
    primary.write_bytes(b"primary")
    fallback.write_bytes(b"fallback")
    primary.chmod(0o600)
    fallback.chmod(0o600)
    for profile, model in zip(lock["model_profiles"], (primary, fallback), strict=True):
        identity = identity_payload(model)
        profile["runtime_sha256"] = identity["sha256"]
        profile["runtime_size"] = identity["size"]
    now = datetime(2026, 7, 16, 12, 0, tzinfo=timezone.utc)
    payload = {
        "approved": True,
        "audit_log": None,
        "binary": identity_payload(binary),
        "created_at": now.isoformat().replace("+00:00", "Z"),
        "expires_at": (now + timedelta(days=expires_days)).isoformat().replace("+00:00", "Z"),
        "lock_sha256": lock_sha256,
        "media_roots": [str(tmp_path)],
        "models": {
            profile["profile_id"]: identity_payload(model)
            for profile, model in zip(lock["model_profiles"], (primary, fallback), strict=True)
        },
        "platform": platform,
        "purpose": "a1-voice-stt-linux",
        "schema_version": 1,
        "scope": "local-evaluation",
    }
    payload.update(extra or {})
    approval = tmp_path / "approval.json"
    write_private_json(approval, payload)
    return approval, lock, lock_sha256, now


def test_local_approval_is_exact_platform_bound_and_short_lived(tmp_path, monkeypatch):
    approval, lock, lock_sha256, now = _local_approval_files(tmp_path)
    monkeypatch.setattr(voice_contract, "platform_name", lambda: "linux/amd64")
    loaded = load_approval(
        approval,
        lock=lock,
        lock_sha256=lock_sha256,
        required_scope="local-evaluation",
        now=now,
    )
    assert loaded.scope == "local-evaluation"
    assert loaded.media_roots == (tmp_path.resolve(),)


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"platform": "linux/arm64"}, "approval_platform_mismatch"),
        ({"expires_days": 32}, "approval_lifetime_invalid"),
        ({"extra": {"ignored_field": True}}, "approval_fields_invalid"),
    ],
)
def test_local_approval_rejects_platform_lifetime_or_extra_field(tmp_path, monkeypatch, kwargs, code):
    approval, lock, lock_sha256, now = _local_approval_files(tmp_path, **kwargs)
    monkeypatch.setattr(voice_contract, "platform_name", lambda: "linux/amd64")
    with pytest.raises(VoiceSTTError, match=code):
        load_approval(
            approval,
            lock=lock,
            lock_sha256=lock_sha256,
            required_scope="local-evaluation",
            now=now,
        )


def _json_result(text: str, *, language: str = "hy", probability: float = 0.8) -> dict:
    return {
        "result": {"language": language},
        "transcription": [
            {
                "text": text,
                "tokens": [
                    {"id": 1, "p": probability, "text": "<|hy|>"},
                    {"id": 2, "p": probability, "text": text},
                ],
            }
        ],
    }


def _write_result(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "result.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def _ogg_bytes(size: int = 1024) -> bytes:
    return b"OggS" + b"\x00" * (size - 4)


def test_primary_quality_gate_accepts_armenian_and_preserves_numbers(tmp_path):
    lock, _ = locked()
    result = _parse_result(
        _write_result(tmp_path, _json_result("Վճարել 192,000 AMD հաշիվ B8030260210")),
        profile=lock["model_profiles"][0],
        controls=lock["runtime_controls"],
    )
    assert result.provider_profile_id == PRIMARY
    assert result.text == "Վճարել 192,000 AMD հաշիվ B8030260210"
    assert result.detected_language == "hy"


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        (_json_result("Только русский текст", language="ru"), "armenian_primary_quality_gate_failed"),
        (_json_result("Armenian words only", language="hy"), "armenian_primary_quality_gate_failed"),
        (_json_result("Վճարել հաշիվը", probability=0.1), "transcript_confidence_low"),
        (_json_result("Վճարել հաշիվը 中文"), "transcript_script_rejected"),
    ],
)
def test_primary_quality_gate_rejects_wrong_language_script_or_confidence(tmp_path, payload, code):
    lock, _ = locked()
    with pytest.raises(VoiceSTTError, match=code):
        _parse_result(
            _write_result(tmp_path, payload),
            profile=lock["model_profiles"][0],
            controls=lock["runtime_controls"],
        )


def _approval(root: Path) -> RuntimeApproval:
    identity = ArtifactIdentity(
        path=root / "unused",
        sha256="0" * 64,
        size=1,
        device=1,
        inode=1,
        mtime_ns=1,
        ctime_ns=1,
    )
    return RuntimeApproval(
        scope="local-evaluation",
        binary=identity,
        models={PRIMARY: identity, FALLBACK: identity},
        media_roots=(root.resolve(),),
        audit_log=None,
    )


def test_media_copy_is_bounded_and_rejects_symlink(tmp_path):
    lock, _ = locked()
    source = tmp_path / "voice.ogg"
    source.write_bytes(_ogg_bytes())
    target = tmp_path / "copy.ogg"
    _copy_media(source, target, approval=_approval(tmp_path), controls=lock["runtime_controls"])
    assert target.read_bytes() == source.read_bytes()
    assert stat.S_IMODE(target.stat().st_mode) == 0o600

    link = tmp_path / "link.ogg"
    link.symlink_to(source)
    with pytest.raises(VoiceSTTError, match="media_boundary_invalid"):
        _copy_media(link, tmp_path / "copy-link.ogg", approval=_approval(tmp_path), controls=lock["runtime_controls"])


def test_media_copy_rejects_outside_root_wrong_extension_and_short_file(tmp_path):
    lock, _ = locked()
    allowed = tmp_path / "allowed"
    outside = tmp_path / "outside"
    allowed.mkdir()
    outside.mkdir()
    approval = _approval(allowed)
    outside_audio = outside / "voice.ogg"
    outside_audio.write_bytes(_ogg_bytes())
    with pytest.raises(VoiceSTTError, match="media_boundary_invalid"):
        _copy_media(outside_audio, tmp_path / "copy.ogg", approval=approval, controls=lock["runtime_controls"])
    wrong = allowed / "voice.m4a"
    wrong.write_bytes(b"A" * 1024)
    with pytest.raises(VoiceSTTError, match="media_extension_rejected"):
        _copy_media(wrong, tmp_path / "copy.m4a", approval=approval, controls=lock["runtime_controls"])
    short = allowed / "short.ogg"
    short.write_bytes(_ogg_bytes(1023))
    with pytest.raises(VoiceSTTError, match="media_metadata_rejected"):
        _copy_media(short, tmp_path / "copy-short.ogg", approval=approval, controls=lock["runtime_controls"])

    group_writable = allowed / "group-writable.ogg"
    group_writable.write_bytes(_ogg_bytes())
    group_writable.chmod(0o620)
    with pytest.raises(VoiceSTTError, match="media_metadata_rejected"):
        _copy_media(
            group_writable,
            tmp_path / "copy-group-writable.ogg",
            approval=approval,
            controls=lock["runtime_controls"],
        )


def test_media_copy_rejects_path_swap_between_policy_check_and_open(tmp_path, monkeypatch):
    lock, _ = locked()
    source = tmp_path / "voice.ogg"
    source.write_bytes(_ogg_bytes())
    replacement = tmp_path / "replacement.ogg"
    replacement.write_bytes(_ogg_bytes(2048))
    original_open = voice_contract.os.open
    swapped = False

    def swap_then_open(path, flags, *args):
        nonlocal swapped
        if not swapped and Path(path) == source:
            source.unlink()
            replacement.rename(source)
            swapped = True
        return original_open(path, flags, *args)

    monkeypatch.setattr("a1_voice_stt.runner.os.open", swap_then_open)
    with pytest.raises(VoiceSTTError, match="media_metadata_rejected"):
        _copy_media(
            source,
            tmp_path / "copy.ogg",
            approval=_approval(tmp_path),
            controls=lock["runtime_controls"],
        )


@pytest.mark.parametrize("extension", [".oga", ".ogg", ".opus"])
def test_ogg_voice_note_aliases_require_a_real_ogg_container(tmp_path, extension):
    lock, _ = locked()
    source = tmp_path / f"voice{extension}"
    source.write_bytes(_ogg_bytes())
    _copy_media(
        source,
        tmp_path / f"copy-{extension[1:]}.ogg",
        approval=_approval(tmp_path),
        controls=lock["runtime_controls"],
    )

    invalid = tmp_path / f"invalid{extension}"
    invalid.write_bytes(b"not-an-ogg-container" + b"\x00" * 1005)
    with pytest.raises(VoiceSTTError, match="media_container_rejected"):
        _copy_media(
            invalid,
            tmp_path / f"invalid-copy-{extension[1:]}.ogg",
            approval=_approval(tmp_path),
            controls=lock["runtime_controls"],
        )


def _runner_for_chain(tmp_path: Path, outcomes: dict[str, TranscriptionResult | str]) -> tuple[VoiceRunner, list[str]]:
    lock, lock_sha256 = locked()
    runner = object.__new__(VoiceRunner)
    runner.lock = lock
    runner.lock_sha256 = lock_sha256
    runner.approval = _approval(tmp_path)
    calls: list[str] = []

    def fake_run(self, profile, media, output_base, workdir, *, decode_language):
        del self, media, output_base, workdir, decode_language
        calls.append(profile["profile_id"])
        outcome = outcomes[profile["profile_id"]]
        if isinstance(outcome, str):
            raise VoiceSTTError(outcome)
        return outcome

    runner._run_profile = MethodType(fake_run, runner)
    return runner, calls


def test_explicit_armenian_uses_fallback_only_after_primary_failure(tmp_path):
    media = tmp_path / "voice.ogg"
    media.write_bytes(_ogg_bytes())
    fallback = TranscriptionResult("Оплатить счет", FALLBACK, "ru", 0.8)
    runner, calls = _runner_for_chain(tmp_path, {PRIMARY: "transcript_confidence_low", FALLBACK: fallback})
    assert runner.transcribe(media, language_hint="hy") == fallback
    assert calls == [PRIMARY, FALLBACK]


def test_explicit_armenian_does_not_duplicate_successful_primary_inference(tmp_path):
    media = tmp_path / "voice.ogg"
    media.write_bytes(_ogg_bytes())
    primary = TranscriptionResult("Վճարել հաշիվը", PRIMARY, "hy", 0.8)
    runner, calls = _runner_for_chain(tmp_path, {PRIMARY: primary, FALLBACK: "must_not_run"})
    assert runner.transcribe(media, language_hint="hy") == primary
    assert calls == [PRIMARY]


@pytest.mark.parametrize("language_hint", ["auto", "ru", "ar", "en"])
def test_auto_or_known_non_armenian_language_routes_directly_to_multilingual_fallback(tmp_path, language_hint):
    media = tmp_path / "voice.ogg"
    media.write_bytes(_ogg_bytes())
    fallback = TranscriptionResult("Fallback transcript", FALLBACK, language_hint, 0.8)
    runner, calls = _runner_for_chain(tmp_path, {PRIMARY: "must_not_run", FALLBACK: fallback})
    assert runner.transcribe(media, language_hint=language_hint) == fallback
    assert calls == [FALLBACK]


@pytest.mark.parametrize("language_hint", ["ru", "ar", "en"])
def test_known_non_armenian_language_constrains_fallback_decoder(tmp_path, language_hint):
    media = tmp_path / "voice.ogg"
    media.write_bytes(_ogg_bytes())
    runner, _calls = _runner_for_chain(tmp_path, {})
    observed: list[str] = []

    def fake_run(self, profile, media, output_base, workdir, *, decode_language):
        del self, media, output_base, workdir
        observed.append(decode_language)
        return TranscriptionResult("Fallback transcript", profile["profile_id"], language_hint, 0.8)

    runner._run_profile = MethodType(fake_run, runner)
    runner.transcribe(media, language_hint=language_hint)
    assert observed == [language_hint]


def test_unknown_language_hint_is_rejected_before_media_access(tmp_path):
    runner, calls = _runner_for_chain(tmp_path, {})
    with pytest.raises(VoiceSTTError, match="language_hint_invalid"):
        runner.transcribe(tmp_path / "missing.ogg", language_hint="de")
    assert calls == []


def test_openclaw_template_is_disabled_direct_only_and_has_one_local_cli():
    template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    media = template["tools"]["media"]
    audio = media["audio"]
    assert media["concurrency"] == 1
    assert audio["enabled"] is False
    assert audio["scope"] == {
        "default": "deny",
        "rules": [{"action": "allow", "match": {"chatType": "direct"}}],
    }
    assert audio["maxBytes"] == 20 * 1024 * 1024
    assert len(audio["models"]) == 1
    assert audio["models"][0]["type"] == "cli"
    assert "provider" not in audio["models"][0]


def test_lock_validation_rejects_openclaw_template_drift(tmp_path, capsys):
    template = tmp_path / "openclaw.json"
    payload = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    payload["tools"]["media"]["concurrency"] = 2
    template.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    result = voice_admin_main(
        [
            "validate",
            "--lock",
            str(LOCK),
            "--lock-checksum",
            str(CHECKSUM),
            "--template",
            str(template),
        ]
    )
    assert result == 2
    assert "openclaw_template_checksum_mismatch" in capsys.readouterr().err


def test_openclaw_enable_fails_while_production_lock_is_on_hold(tmp_path, capsys):
    output = tmp_path / "audio.json"
    result = voice_admin_main(
        [
            "render-openclaw",
            "--template",
            str(TEMPLATE),
            "--launcher",
            "/opt/a1-suite/voice-stt/bin/a1-voice-transcribe",
            "--lock",
            str(LOCK),
            "--lock-checksum",
            str(CHECKSUM),
            "--approval",
            "/etc/a1-suite/voice-stt-approval.json",
            "--output",
            str(output),
            "--enable",
        ]
    )
    assert result == 2
    assert "production_not_certified" in capsys.readouterr().err
    assert not output.exists()


def test_openclaw_disabled_render_uses_only_absolute_deployment_paths(tmp_path):
    output = tmp_path / "audio.json"
    result = voice_admin_main(
        [
            "render-openclaw",
            "--template",
            str(TEMPLATE),
            "--launcher",
            "/opt/a1-suite/voice-stt/bin/a1-voice-transcribe",
            "--lock",
            "/opt/a1-suite/voice-stt/lock.json",
            "--lock-checksum",
            "/opt/a1-suite/voice-stt/lock.sha256",
            "--approval",
            "/etc/a1-suite/voice-stt-approval.json",
            "--output",
            str(output),
        ]
    )
    assert result == 0
    rendered = json.loads(output.read_text(encoding="utf-8"))
    media = rendered["tools"]["media"]
    audio = media["audio"]
    assert media["concurrency"] == 1
    assert audio["enabled"] is False
    assert audio["models"][0]["command"].startswith("/")
    assert all(value.startswith("/") for value in audio["models"][0]["args"][1:6:2])
    assert stat.S_IMODE(output.stat().st_mode) == 0o600


def test_openclaw_render_rejects_relative_deployment_path(tmp_path, capsys):
    result = voice_admin_main(
        [
            "render-openclaw",
            "--launcher",
            "relative/launcher",
            "--lock",
            str(LOCK),
            "--lock-checksum",
            str(CHECKSUM),
            "--approval",
            "/etc/a1-suite/voice-stt-approval.json",
            "--output",
            str(tmp_path / "audio.json"),
        ]
    )
    assert result == 2
    assert "deployment_path_invalid" in capsys.readouterr().err


def test_approval_validation_failure_removes_new_receipt(tmp_path, monkeypatch):
    output = tmp_path / "approval.json"
    payload = {"purpose": "a1-voice-stt-linux"}
    monkeypatch.setattr(voice_admin, "_approval_payload", lambda _args: (payload, {}, "0" * 64))

    def reject(*_args, **_kwargs):
        raise VoiceSTTError("approval_binding_invalid")

    monkeypatch.setattr(voice_admin, "load_approval", reject)
    args = type("Args", (), {"output": output, "scope": "local-evaluation"})()
    with pytest.raises(VoiceSTTError, match="approval_binding_invalid"):
        voice_admin.command_approve(args)
    assert not output.exists()


def test_no_desktop_companion_or_network_endpoint_in_delivery_graph():
    roots = [ROOT / "services/a1_voice_stt", ROOT / "packaging/voice_stt_linux"]
    content = "\n".join(
        path.read_text(encoding="utf-8", errors="ignore")
        for root in roots
        for path in root.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    ).casefold()
    assert "fluidvoice" not in content
    assert "http://" not in content
    assert "https://" in content  # source identities are documented, runtime endpoints are not
