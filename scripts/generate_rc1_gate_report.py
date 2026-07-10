#!/usr/bin/env python3
"""Generate the A1 Suite v1.0-rc1 release gate report."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

STATUS_LABELS = {
    "offline_passable": "Offline gate — can be validated in this package",
    "requires_docker_runtime": "Requires Docker/Odoo runtime evidence",
    "offline_passable_then_lan_discovery_required": "Offline mock gate now; LAN evidence later",
    "offline_passable_then_human_review_required": "Offline controls now; human review later",
    "requires_operator_drill": "Requires operator drill evidence",
}


def render(matrix_path: Path, blockers_path: Path) -> str:
    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    blockers = json.loads(blockers_path.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    lines = [
        "# A1 Suite by Odoo — v1.0 RC1 Release Gate Report",
        "",
        f"Generated: {now}",
        f"Release: **{matrix['release']}**",
        "",
        "## Executive status",
        "",
        "RC1 is ready for controlled developer/UAT execution after the listed runtime and operator evidence is attached. It is not a production go-live approval by itself.",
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
            f"Owner: **{gate['owner']}**  ",
            f"Status class: **{STATUS_LABELS.get(gate['status'], gate['status'])}**",
            "",
            "Required evidence:",
        ])
        for item in gate["required_evidence"]:
            lines.append(f"- [ ] {item}")
        lines.append("")
        lines.append("Blocking conditions:")
        for item in gate["blocking_conditions"]:
            lines.append(f"- `{item}`")
        lines.extend(["", "Reviewer decision: `[ ] pass  [ ] conditional  [ ] fail`", "", "Notes:", "", "- ", ""])
    lines.extend(["## Release blockers", ""])
    for blocker in blockers["blockers"]:
        lines.extend([
            f"### {blocker['id']} — {blocker['name']}",
            "",
            f"Severity: **{blocker['severity']}**  ",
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
    parser.add_argument("--output", default="docs/release_gate_report_rc1.md")
    args = parser.parse_args()
    report = render(Path(args.matrix), Path(args.blockers))
    Path(args.output).write_text(report + "\n", encoding="utf-8")
    print(f"Rendered {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
