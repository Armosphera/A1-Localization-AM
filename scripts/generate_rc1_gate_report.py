#!/usr/bin/env python3
"""Generate the A1 Suite v1.0-rc1 release gate report."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from release_time import release_datetime

STATUS_LABELS = {
    "offline_passable": "Offline gate — can be validated in this package",
    "requires_docker_runtime": "Requires Docker/Odoo runtime evidence",
    "offline_passable_then_lan_discovery_required": "Offline mock gate now; LAN evidence later",
    "offline_passable_then_human_review_required": "Offline controls now; human review later",
    "requires_operator_drill": "Requires operator drill evidence",
}

RUNTIME_REQUIRED_CHECKS = {
    "runtime_log_parse_ok",
    "all_a1_modules_seen",
    "post_install_tests_seen",
    "no_blocked_runtime_behaviors",
}
RUNTIME_SAFETY_FLAGS = {
    "legacy_live_connection",
    "real_credentials_present",
    "accounting_write_enabled",
    "enterprise_code_present",
}
SIGNED_DECISION_RE = re.compile(
    r"(?:Reviewer decision|Decision): `\[[xX]\]|^- \[[xX]\] (?:Project owner|Odoo technical lead|Finance product owner|Security owner|Operations owner|Legal knowledge owner)$",
    flags=re.MULTILINE,
)


def latest_runtime_evidence(root: Path) -> dict | None:
    candidates = list((root / "data/evidence/runtime").glob("*/runtime_evidence_manifest.json"))
    if not candidates:
        return None
    # Newest by evidence directory name, not filesystem mtime: bundles are
    # timestamp-prefixed (YYYYMMDD[_HHMMSS], per the runtime UAT runbook), so
    # the name orders runs chronologically on any clone. mtime does not
    # survive a fresh checkout — CI would attach an arbitrary bundle and the
    # gate report would stop being reproducible.
    manifest_path = max(candidates, key=lambda path: path.parent.name)
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"valid": False, "manifest_path": manifest_path, "directory": manifest_path.parent}
    checks = payload.get("checks", {})
    valid = (
        payload.get("exit_code") == 0
        and all(checks.get(name) is True for name in RUNTIME_REQUIRED_CHECKS)
        and all(payload.get(name) is False for name in RUNTIME_SAFETY_FLAGS)
    )
    return {
        "valid": valid,
        "manifest_path": manifest_path,
        "directory": manifest_path.parent,
        "payload": payload,
    }


def render(matrix_path: Path, blockers_path: Path, root: Path) -> str:
    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    blockers = json.loads(blockers_path.read_text(encoding="utf-8"))
    runtime = latest_runtime_evidence(root)
    now = release_datetime(root).isoformat().replace("+00:00", "Z")
    lines = [
        "# A1 Suite, built on Odoo Community 19 - v1.0 RC1 Release Gate Report",
        "",
        f"Generated: {now}",
        f"Release: **{matrix['release']}**",
        "",
        "## Executive status",
        "",
        (
            "The disposable Odoo 19 runtime gate is an automated development/UAT pass. "
            "Human reviewer decisions, operator drills, localization/OCA completion, and production signoffs remain pending."
            if runtime and runtime["valid"]
            else "RC1 is ready for controlled developer/UAT execution after the listed runtime and operator evidence is attached. It is not a production go-live approval by itself."
        ),
        "",
        "## Non-negotiable controls",
        "",
    ]
    policy = matrix["policy"]
    for key, value in policy.items():
        lines.append(f"- **{key}**: `{value}`")
    lines.extend(["", "## Release gates", ""])
    for gate in matrix["gates"]:
        lines.extend([
            f"### {gate['id']} — {gate['name']}",
            "",
            f"Owner: **{gate['owner']}**",
            f"Status class: **{STATUS_LABELS.get(gate['status'], gate['status'])}**",
            "",
            "Required evidence:",
        ])
        for item in gate["required_evidence"]:
            evidence_path = runtime["directory"] / item if gate["id"] == "RC1-GATE-004" and runtime else None
            if evidence_path and evidence_path.exists():
                lines.append(f"- [x] {item} — `{evidence_path.relative_to(root).as_posix()}`")
            else:
                lines.append(f"- [ ] {item}")
        if gate["id"] == "RC1-GATE-004":
            if runtime and runtime["valid"]:
                lines.extend([
                    "",
                    "Automated evidence status: **PASS (development/UAT only)**",
                    "",
                    "This does not set the reviewer decision or authorize production deployment.",
                ])
            elif runtime:
                lines.extend(["", "Automated evidence status: **FAIL — latest attached runtime evidence is not valid**"])
            else:
                lines.extend(["", "Automated evidence status: **NOT ATTACHED**"])
        lines.append("")
        lines.append("Blocking conditions:")
        for item in gate["blocking_conditions"]:
            lines.append(f"- `{item}`")
        lines.extend(["", "Reviewer decision: `[ ] pass  [ ] conditional  [ ] fail`", "", "Notes:", "", "-", ""])
    lines.extend(["## Release blockers", ""])
    for blocker in blockers["blockers"]:
        lines.extend([
            f"### {blocker['id']} — {blocker['name']}",
            "",
            f"Severity: **{blocker['severity']}**",
            f"Required action: {blocker['required_action']}",
            "",
            "Signals:",
        ])
        for signal in blocker["signals"]:
            lines.append(f"- `{signal}`")
        lines.append("")
    lines.extend([
        "## RC1 decision",
        "",
        "Decision: `[ ] GO  [ ] CONDITIONAL GO  [ ] NO-GO`",
        "",
        "Required signoffs:",
        "",
        "- [ ] Project owner",
        "- [ ] Odoo technical lead",
        "- [ ] Finance product owner",
        "- [ ] Security owner",
        "- [ ] Operations owner",
        "- [ ] Legal knowledge owner",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--matrix", default="data/governance/rc1_release_gate_matrix_v1.0.json")
    parser.add_argument("--blockers", default="data/governance/release_blockers_v1.0.json")
    parser.add_argument("--output", default="docs/release_gate_report_rc1_candidate.md")
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    matrix_path = Path(args.matrix)
    blockers_path = Path(args.blockers)
    if not matrix_path.is_absolute():
        matrix_path = root / matrix_path
    if not blockers_path.is_absolute():
        blockers_path = root / blockers_path
    report = render(matrix_path, blockers_path, root)
    output_path = Path(args.output)
    if not output_path.is_absolute():
        output_path = root / output_path
    if output_path.exists() and SIGNED_DECISION_RE.search(output_path.read_text(encoding="utf-8")):
        print(
            f"Refusing to overwrite human release decisions: {output_path}",
            file=sys.stderr,
        )
        return 2
    output_path.write_text(report.rstrip() + "\n", encoding="utf-8")
    print(f"Rendered {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
