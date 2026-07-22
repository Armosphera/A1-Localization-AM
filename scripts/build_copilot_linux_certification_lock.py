#!/usr/bin/env python3
"""Build the exact model-off Copilot Linux certification lock."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "services/a1_copilot_gateway"
CERT_ROOT = ROOT / "packaging/copilot_linux_cert"
OUTPUT = CERT_ROOT / "lock.json"
DIGEST_OUTPUT = CERT_ROOT / "lock.sha256"
sys.path.insert(0, str(SERVICE_ROOT))

from a1_copilot_gateway.linux_certification import service_tree_sha256  # noqa: E402

BASE_IMAGE = "python:3.12.11-slim-bookworm@sha256:519591d6871b7bc437060736b9f7456b8731f1499a57e22e6c285135ae657bf7"
PLATFORM_MANIFESTS = {
    "linux/amd64": "c00fc7b44d844b6da22861ec24af43968a5200eac4ec607b4725d585165d6b49",
    "linux/arm64": "9bb659dc6d5218917236f3711e866a5634bb4c2f208de9d4533aa4863f57c1d3",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build() -> bytes:
    payload = {
        "base_image": BASE_IMAGE,
        "base_image_index_sha256": BASE_IMAGE.rsplit("sha256:", 1)[1],
        "certification_version": "0.1.0",
        "deployment": {
            "environment_sha256": _sha256(ROOT / "packaging/systemd/a1-suite-copilot-gateway.env.example"),
            "systemd_unit_sha256": _sha256(ROOT / "packaging/systemd/a1-suite-copilot-gateway.service"),
        },
        "expected_platforms": ["linux/amd64", "linux/arm64"],
        "gateway_version": (SERVICE_ROOT / "VERSION").read_text(encoding="ascii").strip(),
        "harness": {
            "dockerfile_sha256": _sha256(CERT_ROOT / "Dockerfile"),
            "dockerignore_sha256": _sha256(CERT_ROOT / "Dockerfile.dockerignore"),
            "runner_sha256": _sha256(ROOT / "scripts/run_copilot_linux_certification.py"),
        },
        "nonroot_user": "10001:10001",
        "platform_manifests": PLATFORM_MANIFESTS,
        "platform_variants": {"linux/amd64": "", "linux/arm64": "v8"},
        "production_enabled": False,
        "provider_tuple_signed": False,
        "python_version": "3.12.11",
        "runtime_controls": {
            "cap_drop": "ALL",
            "memory_bytes": 268435456,
            "nano_cpus": 1000000000,
            "network_mode": "none",
            "no_new_privileges": True,
            "pids_limit": 64,
            "read_only_rootfs": True,
            "tmpfs": "/tmp:rw,noexec,nosuid,nodev,size=16777216",
            "user": "10001:10001",
        },
        "schema_version": 1,
        "service_tree_sha256": service_tree_sha256(SERVICE_ROOT),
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
            raise SystemExit("Copilot Linux certification lock differs")
        print("[a1-copilot-linux] PASS certification lock is current")
        return 0
    with tempfile.NamedTemporaryFile(dir=CERT_ROOT, delete=False) as handle:
        handle.write(payload)
        temporary = Path(handle.name)
    os.replace(temporary, OUTPUT)
    DIGEST_OUTPUT.write_bytes(digest_payload)
    print(f"[a1-copilot-linux] wrote {OUTPUT.relative_to(ROOT)} ({digest})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
