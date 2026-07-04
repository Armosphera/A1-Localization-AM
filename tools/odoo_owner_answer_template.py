#!/usr/bin/env python3
"""Generate a blank fillable owner-answer template for Odoo Armenia.

The template is derived from the owner-decision packet and contains only blank
answer slots. It is safe to share as a handoff file because it does not record
filled answer bodies or apply any approval.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def load_decision_packet(path: Path) -> dict:
    if not path.exists():
        return {
            "generated_at": "",
            "overall_status": "missing_decision_packet",
            "decisions": [],
        }
    return json.loads(path.read_text(encoding="utf-8"))


def build_template(packet: dict) -> dict:
    decisions = []
    for decision in packet.get("decisions", []):
        keys = decision.get("answer_keys") or []
        decisions.append({
            "id": decision.get("id", ""),
            "title": decision.get("title", ""),
            "question": decision.get("question", ""),
            "status": decision.get("status", ""),
            "recommended_default": decision.get("recommended_default", ""),
            "required_evidence": decision.get("required_evidence", ""),
            "safe_next_action": decision.get("safe_next_action", ""),
            "blocked_gates": decision.get("blocked_gates", []),
            "answers": {key: "" for key in keys},
            "evidence_reference": "",
            "owner_notes": "",
        })
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_decision_packet_generated_at": packet.get("generated_at", ""),
        "source_sync_check_generated_at": packet.get("sync_check_generated_at", ""),
        "overall_status": packet.get("overall_status", "unknown"),
        "decision_count": len(decisions),
        "blocked_decision_count": sum(1 for decision in decisions if decision.get("status") == "blocked"),
        "answer_key_count": sum(len(decision["answers"]) for decision in decisions),
        "filled_answer_count": 0,
        "answer_body_filled": False,
        "decisions": decisions,
        "safety": {
            "read_only": True,
            "blank_template": True,
            "stores_filled_answer_bodies": False,
            "creates_odoo_records": False,
            "calls_external_services": False,
            "posts_journals": False,
            "runs_model_calls": False,
        },
    }


def render_markdown(template: dict) -> str:
    lines = [
        "# Odoo Armenia Owner Answer Template",
        "",
        f"Generated: `{template['generated_at']}`",
        f"Source decision packet generated: `{template['source_decision_packet_generated_at'] or 'unknown'}`",
        f"Source sync check generated: `{template['source_sync_check_generated_at'] or 'unknown'}`",
        f"Overall status: `{template['overall_status']}`",
        f"Decisions: `{template['decision_count']}`; answer keys: `{template['answer_key_count']}`; filled answers: `{template['filled_answer_count']}`.",
        "",
        "Fill the blank values in the JSON artifact, not this Markdown summary.",
        "",
        "## Decisions",
        "",
    ]
    for decision in template["decisions"]:
        lines.extend(
            [
                f"### {decision['title']}",
                "",
                f"Question: {decision['question']}",
                "",
                f"Recommended default: `{decision['recommended_default']}`",
                "",
                f"Required evidence: {decision['required_evidence']}",
                "",
                "Blank answer keys:",
            ]
        )
        lines.extend(f"- `{key}`" for key in decision["answers"])
        lines.extend(
            [
                "- `evidence_reference`",
                "- `owner_notes`",
                "",
            ]
        )
    lines.extend(
        [
            "## Safety",
            "",
            "- Blank template only.",
            "- Does not store filled answer bodies.",
            "- Does not create Odoo records.",
            "- Does not call external services or AI models.",
            "- Does not post journals or file returns.",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Workspace root.")
    parser.add_argument(
        "--decision-packet",
        default="docs/odoo-armenia-owner-decision-packet-latest.json",
        help="Path to the owner decision packet JSON.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-owner-answer-template-latest.json",
        help="Output JSON answer template path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-owner-answer-template-latest.md",
        help="Output Markdown answer template summary path.",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    packet = load_decision_packet(root / args.decision_packet)
    template = build_template(packet)

    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(template, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown = render_markdown(template)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
