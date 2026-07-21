from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.run_ate2_linux_certification import _validate_runtime_receipt

ROOT = Path(__file__).resolve().parents[1]
CERT_ROOT = ROOT / "packaging/copilot_semantic_linux"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_ate2_linux_lock_binds_every_build_input_and_stays_nonproduction():
    lock_path = CERT_ROOT / "lock.json"
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    digest = (CERT_ROOT / "lock.sha256").read_text(encoding="ascii").split()

    assert digest == [_sha256(lock_path), "lock.json"]
    assert lock["schema_version"] == 1
    assert lock["production_enabled"] is False
    assert lock["expected_platforms"] == ["linux/amd64", "linux/arm64"]
    assert lock["runtime_controls"] == {
        "cap_drop": "ALL",
        "memory_bytes": 6442450944,
        "model_mount_container_path": "/opt/a1/model",
        "model_mount_read_only": True,
        "nano_cpus": 4000000000,
        "network_mode": "none",
        "no_new_privileges": True,
        "pids_limit": 256,
        "read_only_rootfs": True,
        "tmpfs": "/tmp:rw,noexec,nosuid,nodev,size=536870912",
        "user": "10001:10001",
    }
    for relative, identity in lock["inputs"].items():
        path = ROOT / relative
        assert path.is_file() and not path.is_symlink()
        assert path.stat().st_size == identity["size"]
        assert _sha256(path) == identity["sha256"]
    for platform_name, suffix in (("linux/amd64", "amd64"), ("linux/arm64", "arm64")):
        assert lock["requirements_sha256"][platform_name] == _sha256(
            CERT_ROOT / f"requirements.linux-{suffix}.lock.txt"
        )


def test_ate2_linux_harness_is_offline_nonroot_and_mounts_only_the_exact_model():
    dockerfile = (CERT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    runner = (ROOT / "scripts/run_ate2_linux_certification.py").read_text(encoding="utf-8")
    probe = (ROOT / "scripts/ate2_linux_runtime_probe.py").read_text(encoding="utf-8")

    assert "USER 10001:10001" in dockerfile
    assert "HF_HUB_OFFLINE=1" in dockerfile
    assert "TRANSFORMERS_OFFLINE=1" in dockerfile
    assert "--require-hashes" in dockerfile
    assert "COPY private" not in dockerfile
    for control in (
        '"--network"',
        '"--read-only"',
        '"--cap-drop"',
        '"no-new-privileges:true"',
        '"--mount"',
        "readonly",
    ):
        assert control in runner
    assert '"production_approval_effect": "none"' in probe
    assert '"query_normalizer": EXPECTED_QUERY_NORMALIZER' in probe
    assert '"minimum_cosine_score"' in probe
    assert "source_authority_is_insufficient" in probe
    assert "transliterated_coa" in probe


def test_ate2_linux_runtime_receipt_binds_normalizer_and_runtime_floor():
    lock = {
        "model_lock_sha256": "a" * 64,
        "model_snapshot_tree_sha256": "b" * 64,
        "python_version": "3.11.13",
    }
    receipt = {
        "authority_refusal": {"passed": True, "reason_code": "source_authority_is_insufficient"},
        "certification_lock_sha256": "c" * 64,
        "corpus_sha256": "d" * 64,
        "dependencies": {},
        "document_count": 4,
        "index_sha256": "e" * 64,
        "measured": {},
        "minimum_cosine_score": 0.6,
        "model_id": "Metric-AI/armenian-text-embeddings-2-large",
        "model_lock_sha256": "a" * 64,
        "model_revision": "f" * 40,
        "model_snapshot_tree_sha256": "b" * 64,
        "platform": "linux/arm64",
        "production_approval_effect": "none",
        "python_version": "3.11.13",
        "query_normalizer": "a1-eastern-armenian-latin-v2",
        "queries": [{}, {}, {}],
        "schema_version": 1,
        "status": "PASS_EXACT_ATE2_LINUX_RUNTIME_CANDIDATE",
    }

    _validate_runtime_receipt(receipt, lock=lock, lock_sha256="c" * 64, platform_name="linux/arm64")

    stale = dict(receipt, query_normalizer="transliterate-1.10.2-conservative-latin-armenian-v1")
    with pytest.raises(RuntimeError, match="contract differs"):
        _validate_runtime_receipt(stale, lock=lock, lock_sha256="c" * 64, platform_name="linux/arm64")
