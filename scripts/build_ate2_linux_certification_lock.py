#!/usr/bin/env python3
"""Build the hash-bound ATE-2 Linux runtime certification lock."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CERT_ROOT = ROOT / "packaging/copilot_semantic_linux"
OUTPUT = CERT_ROOT / "lock.json"
DIGEST_OUTPUT = CERT_ROOT / "lock.sha256"
BASE_IMAGE = "python:3.12.11-slim-bookworm@sha256:519591d6871b7bc437060736b9f7456b8731f1499a57e22e6c285135ae657bf7"
PLATFORM_MANIFESTS = {
    "linux/amd64": "c00fc7b44d844b6da22861ec24af43968a5200eac4ec607b4725d585165d6b49",
    "linux/arm64": "9bb659dc6d5218917236f3711e866a5634bb4c2f208de9d4533aa4863f57c1d3",
}
INPUT_PATHS = (
    "data/governance/ate2_legal_semantic_lock_v1.json",
    "data/governance/legal_rag_source_policy_v1.json",
    "packaging/copilot_semantic_linux/Dockerfile",
    "packaging/copilot_semantic_linux/Dockerfile.dockerignore",
    "packaging/copilot_semantic_linux/requirements.linux-amd64.lock.txt",
    "packaging/copilot_semantic_linux/requirements.linux-arm64.lock.txt",
    "rag/__init__.py",
    "rag/engine/__init__.py",
    "rag/engine/ate2_semantic_retrieval.py",
    "rag/engine/legal_rag_engine.py",
    "scripts/ate2_linux_runtime_probe.py",
    "scripts/run_ate2_linux_certification.py",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixture_inputs() -> list[str]:
    return sorted(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "rag/fixtures/legal_corpus_v1").rglob("*")
        if path.is_file()
    )


def build() -> bytes:
    model_lock = json.loads((ROOT / "data/governance/ate2_legal_semantic_lock_v1.json").read_text(encoding="utf-8"))
    paths = sorted((*INPUT_PATHS, *_fixture_inputs()))
    inputs = {
        relative: {
            "sha256": _sha256(ROOT / relative),
            "size": (ROOT / relative).stat().st_size,
        }
        for relative in paths
    }
    payload = {
        "base_image": BASE_IMAGE,
        "base_image_index_sha256": BASE_IMAGE.rsplit("sha256:", 1)[1],
        "candidate_thresholds": {
            "cold_load_max_seconds": 600,
            "four_document_index_max_seconds": 180,
            "peak_rss_max_bytes": 5905580032,
            "query_p95_max_seconds": 30,
        },
        "certification_version": "0.1.0",
        "expected_platforms": ["linux/amd64", "linux/arm64"],
        "inputs": inputs,
        "model_lock_sha256": _sha256(ROOT / "data/governance/ate2_legal_semantic_lock_v1.json"),
        "model_snapshot_tree_sha256": model_lock["model"]["snapshot_tree_sha256"],
        "platform_manifests": PLATFORM_MANIFESTS,
        "platform_variants": {"linux/amd64": "", "linux/arm64": "v8"},
        "production_enabled": False,
        "python_version": "3.12.11",
        "requirements_sha256": {
            "linux/amd64": _sha256(CERT_ROOT / "requirements.linux-amd64.lock.txt"),
            "linux/arm64": _sha256(CERT_ROOT / "requirements.linux-arm64.lock.txt"),
        },
        "runtime_controls": {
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
        },
        "schema_version": 1,
    }
    return (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args()
    payload = build()
    digest = hashlib.sha256(payload).hexdigest()
    digest_payload = f"{digest}  lock.json\n".encode()
    if arguments.check:
        if not OUTPUT.is_file() or OUTPUT.read_bytes() != payload or DIGEST_OUTPUT.read_bytes() != digest_payload:
            raise SystemExit("ATE-2 Linux certification lock differs")
        print("[a1-ate2-linux] PASS certification lock is current")
        return 0
    with tempfile.NamedTemporaryFile(dir=CERT_ROOT, delete=False) as handle:
        handle.write(payload)
        temporary = Path(handle.name)
    os.replace(temporary, OUTPUT)
    DIGEST_OUTPUT.write_bytes(digest_payload)
    print(f"[a1-ate2-linux] wrote {OUTPUT.relative_to(ROOT)} ({digest})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
