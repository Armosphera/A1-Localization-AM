#!/usr/bin/env python3
"""Fail-closed validator for the A1 WhatsApp native-Linux candidate."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
BRIDGE_ROOT = ROOT / "services/a1_whatsapp_bridge"
AGENT_ROOT = ROOT / "services/a1_agent"
CERT_ROOT = ROOT / "packaging/whatsapp_linux_cert"
REQUIREMENTS = CERT_ROOT / "requirements.lock"
sys.path[:0] = [str(ROOT), str(BRIDGE_ROOT), str(AGENT_ROOT)]

from a1_whatsapp_bridge.linux_certification import (  # noqa: E402
    load_linux_certification_lock,
    runtime_tree_sha256,
)

from scripts.run_whatsapp_linux_certification import validate_support_files  # noqa: E402

HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")
EXPECTED_MATRIX_RECEIPT_SHA256 = "cb5cde98b09558dd01826b70487b0c5d54cc0ad7f35c07e97575fef81ef85cee"


def _yaml(path: Path) -> dict[str, Any]:
    try:
        info = os.lstat(path)
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ValueError("WhatsApp Linux development release cannot be loaded") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or not isinstance(value, dict):
        raise ValueError("WhatsApp Linux development release is unsafe")
    return value


def _json_sha256(path: Path) -> str:
    try:
        info = os.lstat(path)
        payload = path.read_bytes()
    except OSError as exc:
        raise ValueError(f"WhatsApp Linux file is unavailable: {path.name}") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise ValueError(f"WhatsApp Linux file is unsafe: {path.name}")
    return hashlib.sha256(payload).hexdigest()


def validate(root: Path = ROOT) -> list[str]:
    problems: list[str] = []
    bridge_root = root / "services/a1_whatsapp_bridge"
    agent_root = root / "services/a1_agent"
    cert_root = root / "packaging/whatsapp_linux_cert"
    requirements = cert_root / "requirements.lock"
    try:
        lock, lock_sha256 = load_linux_certification_lock(
            cert_root / "lock.json",
            cert_root / "lock.sha256",
            bridge_root=bridge_root,
            agent_root=agent_root,
            requirements_path=requirements,
        )
        if root == ROOT:
            validate_support_files(lock=lock)
    except Exception as exc:
        return [f"WhatsApp Linux lock or support files are invalid: {exc}"]
    try:
        release = _yaml(root / "release/whatsapp_bridge_development.yml")
    except ValueError as exc:
        return [str(exc)]

    expected_linux = {
        "status": "pass_model_off_native_linux_matrix",
        "lock": "packaging/whatsapp_linux_cert/lock.json",
        "lock_sha256": lock_sha256,
        "runtime_tree_sha256": runtime_tree_sha256(bridge_root, agent_root),
        "matrix_receipt_sha256": EXPECTED_MATRIX_RECEIPT_SHA256,
        "platforms": ["linux/amd64", "linux/arm64"],
        "generic_value_free_evidence_present": True,
        "build_network_used_for_pinned_inputs": True,
        "runtime_network_operation_attempted": False,
        "model_operation_attempted": False,
        "provider_operation_attempted": False,
        "credential_used": False,
        "customer_data_used": False,
        "private_data_emitted": False,
        "provider_enabled": False,
        "production_enabled": False,
    }
    if release.get("linux_certification") != expected_linux:
        problems.append("WhatsApp Linux release evidence is stale or overclaims production readiness")
    if lock["runtime_tree_sha256"] != expected_linux["runtime_tree_sha256"]:
        problems.append("WhatsApp Linux lock and current runtime trees differ")
    if HEX64_RE.fullmatch(EXPECTED_MATRIX_RECEIPT_SHA256) is None:
        problems.append("WhatsApp Linux matrix receipt identity is invalid")

    activation = release.get("activation_gates")
    production_scope = activation.get("production_scope") if isinstance(activation, dict) else None
    if (
        not isinstance(activation, dict)
        or activation.get("all_currently_satisfied") is not False
        or activation.get("generic_native_linux_matrix") != "satisfied"
        or not isinstance(production_scope, list)
        or "customer_site_native_linux_runtime_certification" not in production_scope
    ):
        problems.append("WhatsApp customer-site Linux activation hold is missing")

    contract_path = root / "data/governance/whatsapp_cloud_api_contract_v1.json"
    try:
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        problems.append(f"WhatsApp Linux contract cannot be read: {exc}")
        contract = {}
    engineering = contract.get("engineering_certification") if isinstance(contract, dict) else None
    if engineering != {
        "generic_native_linux_matrix_required": True,
        "expected_platforms": ["linux/amd64", "linux/arm64"],
        "runtime_network_mode": "none",
        "synthetic_values_only": True,
        "model_operation_permitted": False,
        "provider_operation_permitted": False,
        "customer_site_certification_remains_separate": True,
        "generic_matrix_satisfies_customer_activation": False,
    }:
        problems.append("WhatsApp Linux engineering contract is incomplete")
    if release.get("contract", {}).get("sha256") != _json_sha256(contract_path):
        problems.append("WhatsApp release does not bind the current API contract")

    try:
        requirements_input = (cert_root / "requirements.in").read_text(encoding="ascii")
        requirements_lock = requirements.read_text(encoding="ascii")
    except (OSError, UnicodeError) as exc:
        problems.append(f"WhatsApp Linux dependency lock cannot be read: {exc}")
    else:
        if requirements_input != "cryptography==49.0.0\n":
            problems.append("WhatsApp Linux direct dependency input drifted")
        for package in ("cffi==2.1.0", "cryptography==49.0.0", "pycparser==3.0"):
            if package not in requirements_lock:
                problems.append(f"WhatsApp Linux dependency is not exact: {package}")
        if "--hash=sha256:" not in requirements_lock or any(
            token in requirements_lock.casefold() for token in ("http://", "https://", "--index", " -e ", " @ ")
        ):
            problems.append("WhatsApp Linux dependency lock is not hash-only")

    try:
        dockerfile = (cert_root / "Dockerfile").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        problems.append("WhatsApp Linux Dockerfile cannot be read")
    else:
        for control in (
            "--only-binary=:all:",
            "--require-hashes",
            "USER 10001:10001",
            "emit-linux-runtime-receipt",
        ):
            if control not in dockerfile:
                problems.append(f"WhatsApp Linux Dockerfile control is missing: {control}")
        if any(token in dockerfile for token in ("ARG ACCESS_TOKEN", "ARG APP_SECRET", "0.0.0.0")):
            problems.append("WhatsApp Linux Dockerfile contains a forbidden provider shortcut")

    launcher = bridge_root / "bin/a1-whatsapp-bridge"
    try:
        launcher_info = os.lstat(launcher)
    except OSError:
        problems.append("WhatsApp Linux launcher is missing")
    else:
        if (
            stat.S_ISLNK(launcher_info.st_mode)
            or not stat.S_ISREG(launcher_info.st_mode)
            or stat.S_IMODE(launcher_info.st_mode) != 0o755
        ):
            problems.append("WhatsApp Linux launcher mode is invalid")
    return problems


def main() -> int:
    problems = validate()
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}", file=sys.stderr)
        return 1
    print("PASS: WhatsApp model-off native-Linux matrix is exact and customer activation remains held")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
