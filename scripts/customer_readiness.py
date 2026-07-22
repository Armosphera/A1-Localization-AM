#!/usr/bin/env python3
"""Run bounded, read-only engineering checks and report customer activation holds."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONTRACT = ROOT / "data/governance/customer_certification_readiness_v1.json"
PRODUCT = "A1 Suite, built on Odoo Community 19"
MAX_CONTRACT_BYTES = 256 * 1024
MAX_CAPTURE_BYTES = 64 * 1024
TIMEOUT_SECONDS = 180
ID_RE = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")


@dataclass(frozen=True)
class Check:
    script: str | None
    arguments: tuple[str, ...] = ()
    pythonpath: tuple[str, ...] = (".",)


CHECKS = {
    "successor_tuple": Check("scripts/a1_release_tuple.py", ("validate",)),
    "promotion_attestation": Check("scripts/a1_promotion_attestation.py", ("validate", "--root", ".")),
    "completion_audit": Check("scripts/generate_current_completion_audit.py", ("--check",)),
    "linux_release_lock": Check("scripts/run_a1_linux_release_certification.py", ("validate-lock",)),
    "armsoft_mirror": Check("scripts/validate_armsoft_mirror.py"),
    "armsoft_source_modes": Check("scripts/validate_armsoft_source_modes.py"),
    "armsoft_linux": Check(
        None,
        ("-m", "pytest", "-q", "tests/test_armsoft_linux_certification.py"),
        (".", "connectors/a1_armsoft_mirror"),
    ),
    "bank_linux": Check("scripts/validate_bank_linux.py", pythonpath=(".", "connectors/a1_bank_readonly")),
    "bank_onboarding": Check(
        None,
        ("-m", "pytest", "-q", "tests/test_bank_api_onboarding.py"),
        (".", "connectors/a1_bank_readonly"),
    ),
    "telegram_bridge": Check("scripts/validate_telegram_bridge.py", pythonpath=(".", "services/a1_telegram_bridge")),
    "whatsapp_bridge": Check("scripts/validate_whatsapp_bridge.py", pythonpath=(".", "services/a1_whatsapp_bridge")),
    "whatsapp_linux": Check("scripts/validate_whatsapp_linux.py", pythonpath=(".", "services/a1_whatsapp_bridge")),
    "copilot_linux": Check("scripts/validate_copilot_linux.py", pythonpath=(".", "services/a1_copilot_gateway")),
    "copilot_sources": Check("scripts/validate_legal_source_acquisition.py"),
    "copilot_domain": Check(
        None,
        (
            "-m",
            "pytest",
            "-q",
            "tests/test_extract_arlis_profiled_act.py",
            "tests/test_build_legal_rag_domain_corpus.py",
            "tests/test_evaluate_ate2_domain_benchmark.py",
            "tests/test_validate_ate2_semantic_retrieval.py",
        ),
    ),
    "voice_stt_lock": Check("scripts/voice_stt_linux.py", ("validate",), (".", "services/a1_voice_stt")),
    "voice_stt_benchmark": Check("scripts/voice_stt_benchmark.py", ("validate",), (".", "services/a1_voice_stt")),
    "voice_tts_selection": Check("scripts/validate_voice_tts_selection.py", pythonpath=(".", "services/a1_voice_tts")),
    "voice_tts_runtime": Check("scripts/validate_voice_tts_runtime.py", pythonpath=(".", "services/a1_voice_tts")),
    "voice_tts_linux": Check("scripts/run_voice_tts_linux_certification.py", ("validate",), (".", "services/a1_voice_tts")),
    "voice_receptionist_selection": Check("scripts/validate_voice_receptionist_selection.py", pythonpath=(".", "services/a1_voice_receptionist")),
    "voice_receptionist_linux": Check(
        None,
        ("-m", "pytest", "-q", "tests/test_voice_receptionist.py", "tests/test_voice_receptionist_linux.py"),
        (".", "services/a1_voice_receptionist"),
    ),
}


class ReadinessError(ValueError):
    pass


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ReadinessError(message)


def load_contract(path: Path) -> tuple[dict[str, Any], str]:
    raw = path.read_bytes()
    _require(0 < len(raw) <= MAX_CONTRACT_BYTES, "readiness contract size is invalid")
    value = json.loads(raw)
    _require(isinstance(value, dict) and value.get("schema_version") == 1, "readiness contract schema differs")
    _require(value.get("product") == PRODUCT, "readiness contract product differs")
    policy = value.get("policy")
    _require(
        isinstance(policy, dict)
        and policy.get("engineering_pass_is_production_approval") is False
        and policy.get("private_evidence_may_be_read") is False
        and policy.get("network_access_permitted") is False
        and policy.get("activation_receipts_must_use_component_certifier") is True,
        "readiness policy weakens an activation boundary",
    )
    components = value.get("components")
    _require(isinstance(components, list) and components, "readiness contract has no components")
    seen: set[str] = set()
    for component in components:
        _require(isinstance(component, dict), "readiness component is invalid")
        component_id = component.get("id")
        checks = component.get("engineering_checks")
        gates = component.get("external_gates")
        _require(
            isinstance(component_id, str) and ID_RE.fullmatch(component_id) and component_id not in seen,
            "readiness component id is invalid",
        )
        _require(
            isinstance(checks, list)
            and checks
            and len(checks) == len(set(checks))
            and all(check in CHECKS for check in checks),
            f"{component_id} has an unknown or duplicate engineering check",
        )
        _require(
            isinstance(gates, list)
            and gates
            and len(gates) == len(set(gates))
            and all(isinstance(gate, str) and ID_RE.fullmatch(gate) for gate in gates),
            f"{component_id} external gates are invalid",
        )
        _require(
            isinstance(component.get("next_action"), str) and component["next_action"],
            f"{component_id} next action is missing",
        )
        seen.add(component_id)
    return value, hashlib.sha256(raw).hexdigest()


def _summary(stdout: bytes, stderr: bytes) -> str:
    raw = (stdout + b"\n" + stderr)[:MAX_CAPTURE_BYTES]
    decoded = raw.decode("utf-8", errors="replace").strip()
    if stdout and not stderr:
        try:
            value = json.loads(stdout)
        except (UnicodeError, json.JSONDecodeError):
            pass
        else:
            if isinstance(value, dict):
                marker = value.get("status") or value.get("check")
                if isinstance(marker, str):
                    return marker[:500]
    text = decoded.splitlines()
    return (text[-1] if text else "no output")[:500]


def run_check(check_id: str, *, root: Path = ROOT, timeout: int = TIMEOUT_SECONDS) -> dict[str, Any]:
    check = CHECKS[check_id]
    script = root / check.script if check.script is not None else None
    if script is not None:
        _require(script.is_file() and not script.is_symlink(), f"engineering check script is unavailable: {check_id}")
    environment = {
        "HOME": os.environ.get("HOME", ""),
        "LANG": "C.UTF-8",
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONPATH": os.pathsep.join(str(root / item) for item in check.pythonpath),
    }
    try:
        command = (
            [sys.executable, *check.arguments]
            if script is None
            else [sys.executable, str(script), *check.arguments]
        )
        result = subprocess.run(
            command,
            cwd=root,
            env=environment,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {"check": check_id, "status": "FAIL", "reason": "validator timeout"}
    oversized = len(result.stdout) > MAX_CAPTURE_BYTES or len(result.stderr) > MAX_CAPTURE_BYTES
    status = "PASS" if result.returncode == 0 and not oversized else "FAIL"
    reason = "validator output exceeded the bounded capture" if oversized else _summary(result.stdout, result.stderr)
    return {"check": check_id, "status": status, "exit_code": result.returncode, "reason": reason}


def build_report(
    contract: dict[str, Any],
    contract_sha256: str,
    selected: set[str],
    *,
    root: Path = ROOT,
) -> dict[str, Any]:
    reports = []
    for component in contract["components"]:
        if selected and component["id"] not in selected:
            continue
        checks = [run_check(check_id, root=root) for check_id in component["engineering_checks"]]
        engineering = "PASS" if all(item["status"] == "PASS" for item in checks) else "FAIL"
        reports.append(
            {
                "component": component["id"],
                "engineering_status": engineering,
                "activation_status": (
                    "HOLD_EXTERNAL_EVIDENCE" if engineering == "PASS" else "BLOCKED_ENGINEERING_FAILURE"
                ),
                "checks": checks,
                "external_gates": component["external_gates"],
                "next_action": component["next_action"],
            }
        )
    _require(reports, "no readiness components selected")
    failures = sum(item["engineering_status"] == "FAIL" for item in reports)
    return {
        "schema_version": 1,
        "product": PRODUCT,
        "status": "FAIL_ENGINEERING" if failures else "HOLD_EXTERNAL_EVIDENCE",
        "production_approved": False,
        "network_accessed": False,
        "private_evidence_read": False,
        "contract_sha256": contract_sha256,
        "component_count": len(reports),
        "engineering_failure_count": failures,
        "components": reports,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    parser.add_argument("--component", action="append", default=[])
    parser.add_argument(
        "--engineering-only",
        action="store_true",
        help="return success when every selected engineering check passes",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        contract, digest = load_contract(args.contract)
        known = {item["id"] for item in contract["components"]}
        selected = set(args.component)
        _require(selected <= known, "unknown readiness component selected")
        report = build_report(contract, digest, selected)
    except (OSError, UnicodeError, json.JSONDecodeError, ReadinessError) as exc:
        print(json.dumps({"status": "FAIL_CLOSED", "reason": str(exc)}, sort_keys=True))
        return 1
    payload = json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(payload, encoding="utf-8")
    print(payload, end="")
    if report["engineering_failure_count"]:
        return 1
    return 0 if args.engineering_only else 2


if __name__ == "__main__":
    raise SystemExit(main())
