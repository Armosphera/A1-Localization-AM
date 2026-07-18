#!/usr/bin/env python3
"""Fail-closed validator for the A1 Copilot Linux development runtime."""

from __future__ import annotations

import os
import re
import stat
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "services/a1_copilot_gateway"
CERT_ROOT = ROOT / "packaging/copilot_linux_cert"
sys.path.insert(0, str(SERVICE_ROOT))

from a1_copilot_gateway.linux_certification import (  # noqa: E402
    load_linux_certification_lock,
    service_tree_sha256,
)

from scripts.run_copilot_linux_certification import validate_support_files  # noqa: E402

HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")
EXPECTED_MATRIX_RECEIPT_SHA256 = "e909e932702fa4f5abfb2815529d0634631a63a04d0ec50bcbbbb4e72c050c88"


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        info = os.lstat(path)
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ValueError("Copilot development lock cannot be loaded") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or not isinstance(payload, dict):
        raise ValueError("Copilot development lock is unsafe")
    return payload


def validate(root: Path = ROOT) -> list[str]:
    problems: list[str] = []
    service_root = root / "services/a1_copilot_gateway"
    cert_root = root / "packaging/copilot_linux_cert"
    try:
        lock, lock_sha256 = load_linux_certification_lock(
            cert_root / "lock.json",
            cert_root / "lock.sha256",
            service_root=service_root,
        )
        if root == ROOT:
            validate_support_files(lock=lock)
    except Exception as exc:
        return [f"Copilot Linux lock or support files are invalid: {exc}"]
    try:
        development = _read_yaml(root / "release/copilot_gateway_development.yml")
    except ValueError as exc:
        return [str(exc)]
    expected = {
        "schema_version": 1,
        "release_boundary": {
            "base_tag": "v1.0.0",
            "included_in_base_images": False,
            "production_approved": False,
            "promotion_requires_separate_signed_tuple": True,
        },
        "gateway": {
            "name": "a1_copilot_gateway",
            "version": "0.1.0",
            "transport": "unix_domain_socket_only",
            "network_listener_present": False,
            "model_required": False,
            "external_channels_enabled": False,
        },
        "linux_certification": {
            "status": "pass_model_off_native_linux_matrix",
            "lock": "packaging/copilot_linux_cert/lock.json",
            "lock_sha256": lock_sha256,
            "service_tree_sha256": service_tree_sha256(service_root),
            "matrix_receipt_sha256": EXPECTED_MATRIX_RECEIPT_SHA256,
            "platforms": ["linux/amd64", "linux/arm64"],
            "generic_value_free_evidence_present": True,
            "network_operation_attempted": False,
            "model_operation_attempted": False,
            "provider_operation_attempted": False,
            "private_data_emitted": False,
            "provider_tuple_signed": False,
            "production_enabled": False,
        },
        "deployment": {
            "launcher": "/opt/a1-suite/copilot/bin/a1-copilot-gateway",
            "service": "packaging/systemd/a1-suite-copilot-gateway.service",
            "environment_contract": "packaging/systemd/a1-suite-copilot-gateway.env.example",
            "service_user": "a1-copilot",
            "service_group": "a1-suite",
            "ip_networking": "denied",
            "unix_socket_only": True,
        },
        "activation_gates": {
            "armenian_h2": "required",
            "production_corpus_review": "required",
            "legal_answer_evaluation": "required",
            "provider_tuple_signature": "required",
            "customer_identity_and_retention_policy": "required",
            "telegram_registration": "optional_separate_gate",
            "whatsapp_registration": "optional_separate_gate",
            "all_currently_satisfied": False,
        },
    }
    if development != expected:
        problems.append("Copilot development lock is stale or overclaims production readiness")
    if lock["service_tree_sha256"] != expected["linux_certification"]["service_tree_sha256"]:
        problems.append("Copilot Linux lock and current service tree differ")
    if not HEX64_RE.fullmatch(str(expected["linux_certification"]["matrix_receipt_sha256"])):
        problems.append("Copilot Linux matrix receipt identity is invalid")
    launcher = service_root / "bin/a1-copilot-gateway"
    try:
        launcher_info = os.lstat(launcher)
    except OSError:
        problems.append("Copilot launcher is missing")
    else:
        if stat.S_ISLNK(launcher_info.st_mode) or not stat.S_ISREG(launcher_info.st_mode) or stat.S_IMODE(
            launcher_info.st_mode
        ) != 0o755:
            problems.append("Copilot launcher mode is invalid")
    return problems


def main() -> int:
    problems = validate()
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}", file=sys.stderr)
        return 1
    print("PASS: Copilot model-off native-Linux development runtime is exact and fail-closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
