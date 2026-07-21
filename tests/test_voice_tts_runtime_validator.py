from __future__ import annotations

import shutil
from pathlib import Path

from a1_voice_tts.linux_certification import write_lock

from scripts.validate_voice_tts_runtime import main, validate

ROOT = Path(__file__).resolve().parents[1]


def test_current_runtime_packaging_is_exact_and_fail_closed(capsys):
    assert validate(ROOT) == []
    assert main([]) == 0
    assert "production-disabled" in capsys.readouterr().out


def test_validator_rejects_cross_language_fallback_shortcut(tmp_path):
    root = tmp_path / "repo"
    for relative in (
        "packaging/voice_tts_linux",
        "services/a1_tts",
        "services/a1_voice_tts",
        "data/governance",
    ):
        shutil.copytree(ROOT / relative, root / relative)
    shutil.copy2(ROOT / "docker-compose.voice.yml", root / "docker-compose.voice.yml")
    shutil.copy2(ROOT / ".dockerignore", root / ".dockerignore")
    (root / "release").mkdir()
    shutil.copy2(ROOT / "release/voice_tts_development.yml", root / "release/voice_tts_development.yml")
    compose = root / "docker-compose.voice.yml"
    compose.write_text(compose.read_text(encoding="utf-8") + "\n# fallback_voice=en_US\n", encoding="utf-8")
    assert "TTS packaging contains a discovery or cross-language fallback shortcut" in validate(root)


def test_validator_rejects_unhashed_dependency_source(tmp_path):
    root = tmp_path / "repo"
    for relative in (
        "packaging/voice_tts_linux",
        "services/a1_tts",
        "services/a1_voice_tts",
        "data/governance",
    ):
        shutil.copytree(ROOT / relative, root / relative)
    shutil.copy2(ROOT / "docker-compose.voice.yml", root / "docker-compose.voice.yml")
    shutil.copy2(ROOT / ".dockerignore", root / ".dockerignore")
    (root / "release").mkdir()
    shutil.copy2(ROOT / "release/voice_tts_development.yml", root / "release/voice_tts_development.yml")
    lock = root / "services/a1_tts/requirements.lock"
    lock.write_text(lock.read_text(encoding="ascii") + "\nunsafe @ https://example.invalid/pkg.whl\n", encoding="ascii")
    write_lock(
        root,
        root / "packaging/voice_tts_linux/runtime-lock.json",
        root / "packaging/voice_tts_linux/runtime-lock.sha256",
    )
    problems = validate(root)
    assert "TTS dependency lock contains an unbounded source" in problems
