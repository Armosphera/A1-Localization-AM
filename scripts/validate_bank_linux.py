#!/usr/bin/env python3
"""Fail-closed validator for the provider-off bank Linux development matrix."""

from __future__ import annotations

import os
import re
import stat
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONNECTOR_ROOT = ROOT / "connectors/a1_bank_readonly"
CERT_ROOT = ROOT / "packaging/bank_linux_cert"
sys.path.insert(0, str(CONNECTOR_ROOT))

from a1_bank_readonly.linux_certification import (  # noqa: E402
    connector_tree_sha256,
    load_linux_certification_lock,
)

from scripts.run_bank_linux_certification import validate_harness_files  # noqa: E402

HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        info = os.lstat(path)
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ValueError("bank development lock cannot be loaded") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or not isinstance(payload, dict):
        raise ValueError("bank development lock is unsafe")
    return payload


def validate(root: Path = ROOT) -> list[str]:
    problems: list[str] = []
    connector_root = root / "connectors/a1_bank_readonly"
    cert_root = root / "packaging/bank_linux_cert"
    try:
        lock, lock_sha256 = load_linux_certification_lock(
            cert_root / "lock.json",
            cert_root / "lock.sha256",
            connector_root=connector_root,
        )
        if root == ROOT:
            validate_harness_files(lock=lock)
    except Exception as exc:
        return [f"bank Linux lock or harness is invalid: {exc}"]
    try:
        development = _read_yaml(root / "release/ameriabank_readonly_development.yml")
    except ValueError as exc:
        return [str(exc)]
    linux = development.get("linux_certification")
    expected = {
        "status": "pass_provider_off_native_linux_matrix",
        "lock": "packaging/bank_linux_cert/lock.json",
        "lock_sha256": lock_sha256,
        "connector_tree_sha256": connector_tree_sha256(connector_root),
        "platforms": ["linux/amd64", "linux/arm64"],
        "generic_provider_off_evidence_present": True,
        "credential_material_loaded": False,
        "network_operation_attempted": False,
        "provider_operation_attempted": False,
        "source_write_capability_present": False,
        "private_data_emitted": False,
        "provider_tuple_signed": False,
        "production_enabled": False,
    }
    if not isinstance(linux, dict):
        return ["bank Linux development matrix is missing"]
    matrix_receipt_sha256 = linux.get("matrix_receipt_sha256")
    if not isinstance(matrix_receipt_sha256, str) or not HEX64_RE.fullmatch(matrix_receipt_sha256):
        problems.append("bank Linux matrix receipt identity is invalid")
    if {key: value for key, value in linux.items() if key != "matrix_receipt_sha256"} != expected:
        problems.append("bank Linux development matrix is stale or overclaims production readiness")
    boundary = development.get("release_boundary") or {}
    activation = development.get("activation_gates") or {}
    if (
        boundary.get("included_in_base_images") is not False
        or boundary.get("production_approved") is not False
        or boundary.get("promotion_requires_separate_signed_tuple") is not True
        or activation.get("all_currently_satisfied") is not False
        or activation.get("production_scheduler") != "disabled"
        or activation.get("signed_provider_tuple") != "required"
        or activation.get("exact_bank_product_and_entitlement") != "required"
        or activation.get("bank_sandbox_tie_out") != "required"
        or activation.get("secret_store_receipt") != "required"
    ):
        problems.append("bank Linux development boundary weakened an activation gate")
    if lock["connector_tree_sha256"] != expected["connector_tree_sha256"]:
        problems.append("bank Linux lock and current connector tree differ")
    return problems


def main() -> int:
    problems = validate()
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}", file=sys.stderr)
        return 1
    print("PASS: bank provider-off native-Linux development matrix is exact and fail-closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
