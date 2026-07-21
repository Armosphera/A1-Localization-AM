from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/import_translation_overlays.sh"


def _fake_docker(path: Path) -> None:
    path.write_text(
        """#!/usr/bin/env python3
import json
import os
import shutil
import sys

arguments = sys.argv[1:]
with open(os.environ["A1_FAKE_DOCKER_LOG"], "a", encoding="utf-8") as stream:
    stream.write(json.dumps(arguments) + "\\n")

joined = " ".join(arguments)
if "SELECT name FROM ir_module_module" in joined:
    print("base")
elif "SELECT count(*) FROM res_lang" in joined:
    print("1")

for argument in arguments:
    marker = ":/a1/overlay-checksums.sha256:ro"
    if argument.endswith(marker):
        shutil.copyfile(argument.removesuffix(marker), os.environ["A1_FAKE_CHECKSUM_CAPTURE"])
""",
        encoding="utf-8",
    )
    path.chmod(0o755)


def test_subset_import_is_portable_and_hash_binds_the_exact_overlay(tmp_path: Path) -> None:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _fake_docker(fake_bin / "docker")
    log = tmp_path / "docker.jsonl"
    checksums = tmp_path / "overlay-checksums.sha256"
    environment = {
        **os.environ,
        "PATH": f"{fake_bin}:{os.environ['PATH']}",
        "A1_FAKE_DOCKER_LOG": str(log),
        "A1_FAKE_CHECKSUM_CAPTURE": str(checksums),
        "A1_TRANSLATION_COMPOSE_PROJECT": "a1_translation_test",
        "A1_TRANSLATION_IMPORT_APPROVED": "true",
        "A1_TRANSLATION_IMPORT_SCOPE": "subset",
    }

    result = subprocess.run(
        ["bash", str(SCRIPT), "a1_test"],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    expected = hashlib.sha256((ROOT / "i18n/overlays/base/hy.po").read_bytes()).hexdigest()
    assert checksums.read_text(encoding="utf-8") == (
        f"{expected}  /a1/i18n/overlays/base/hy.po\n"
    )
    calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    final_call = next(call for call in calls if "/a1/overlay-checksums.sha256" in " ".join(call))
    assert "sha256sum -c /a1/overlay-checksums.sha256" in " ".join(final_call)
    assert final_call[-1] == "/a1/i18n/overlays/base/hy.po"


def test_import_script_does_not_require_bash_four_mapfile() -> None:
    source = SCRIPT.read_text(encoding="utf-8")

    assert "mapfile" not in source
    assert 'while IFS= read -r module; do' in source


def test_exact_import_scope_remains_the_default(tmp_path: Path) -> None:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _fake_docker(fake_bin / "docker")
    log = tmp_path / "docker.jsonl"
    environment = {
        **os.environ,
        "PATH": f"{fake_bin}:{os.environ['PATH']}",
        "A1_FAKE_DOCKER_LOG": str(log),
        "A1_FAKE_CHECKSUM_CAPTURE": str(tmp_path / "unused.sha256"),
        "A1_TRANSLATION_COMPOSE_PROJECT": "a1_translation_test",
        "A1_TRANSLATION_IMPORT_APPROVED": "true",
    }

    result = subprocess.run(
        ["bash", str(SCRIPT), "a1_test"],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    assert "exact graph inventory does not match installed modules" in result.stderr
    assert "/a1/overlay-checksums.sha256" not in log.read_text(encoding="utf-8")


def test_unknown_import_scope_is_rejected_before_docker(tmp_path: Path) -> None:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _fake_docker(fake_bin / "docker")
    log = tmp_path / "docker.jsonl"
    environment = {
        **os.environ,
        "PATH": f"{fake_bin}:{os.environ['PATH']}",
        "A1_FAKE_DOCKER_LOG": str(log),
        "A1_FAKE_CHECKSUM_CAPTURE": str(tmp_path / "unused.sha256"),
        "A1_TRANSLATION_COMPOSE_PROJECT": "a1_translation_test",
        "A1_TRANSLATION_IMPORT_APPROVED": "true",
        "A1_TRANSLATION_IMPORT_SCOPE": "everything",
    }

    result = subprocess.run(
        ["bash", str(SCRIPT), "a1_test"],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    assert "must be 'exact' or 'subset'" in result.stderr
    assert not log.exists()
