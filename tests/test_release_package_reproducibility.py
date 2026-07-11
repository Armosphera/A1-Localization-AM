from __future__ import annotations

import hashlib
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def load_script(name: str):
    path = ROOT / "scripts" / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_release_zip_is_reproducible_across_source_mtime_changes(tmp_path: Path) -> None:
    module = load_script("build_release_zip.py")
    source = tmp_path / "source"
    source.mkdir()
    first = source / "first.txt"
    second = source / "bin.sh"
    first.write_text("first\n", encoding="utf-8")
    second.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    second.chmod(0o755)
    archive_one = tmp_path / "one.zip"
    archive_two = tmp_path / "two.zip"

    module.build_zip(source, "release", archive_one, epoch=1_700_000_000)
    os.utime(first, (1_800_000_000, 1_800_000_000))
    os.utime(second, (1_600_000_000, 1_600_000_000))
    module.build_zip(source, "release", archive_two, epoch=1_700_000_000)

    assert sha256(archive_one) == sha256(archive_two)


def test_release_manifest_timestamp_honors_source_date_epoch(tmp_path: Path, monkeypatch) -> None:
    module = load_script("build_release_manifest.py")
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")

    assert module.release_datetime(tmp_path).isoformat() == "2023-11-14T22:13:20+00:00"


def test_filled_runtime_intake_is_excluded_from_release_artifacts() -> None:
    manifest_module = load_script("build_release_manifest.py")
    zip_module = load_script("build_release_zip.py")
    filled = Path("data/release/rc1_runtime_evidence_intake_run-001.json")
    template = Path("data/release/rc1_runtime_evidence_intake_template.json")

    assert manifest_module.should_exclude(filled)
    assert zip_module.should_exclude(filled)
    assert not manifest_module.should_exclude(template)
    assert not zip_module.should_exclude(template)
