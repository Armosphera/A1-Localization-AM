#!/usr/bin/env python3
"""Check focused owner-answer packet coverage for Odoo Armenia.

This metadata-only checker proves that every current owner decision has a
focused blank packet and no-body validation artifact, and that the focused
packet keys still match the owner-decision answer keys. It never reads filled
answer bodies, creates Odoo records, clears gates, or changes storage policy.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_owner_decision_packet import build_packet as build_owner_decision_packet
from odoo_owner_decision_packet import load_sync_check


FOCUSED_ARTIFACTS = {
    "first_external_source": {
        "label": "First external accounting source",
        "packet": "docs/odoo-armenia-first-source-answer-packet-latest.json",
        "validation": "docs/odoo-armenia-first-source-answer-validation-latest.json",
        "packet_decision_id": "",
        "owner_decision_id_required": False,
    },
    "armenian_chart_approval": {
        "label": "Armenian numbered chart approval",
        "packet": "docs/odoo-armenia-chart-approval-answer-packet-latest.json",
        "validation": "docs/odoo-armenia-chart-approval-answer-validation-latest.json",
        "packet_decision_id": "armenian_chart_approval",
        "owner_decision_id_required": True,
    },
    "ai_copilot_path": {
        "label": "AI copilot path",
        "packet": "docs/odoo-armenia-ai-copilot-path-answer-packet-latest.json",
        "validation": "docs/odoo-armenia-ai-copilot-path-answer-validation-latest.json",
        "packet_decision_id": "ai_copilot_path",
        "owner_decision_id_required": True,
    },
    "rag_source_policy": {
        "label": "RAG source policy",
        "packet": "docs/odoo-armenia-rag-source-policy-answer-packet-latest.json",
        "validation": "docs/odoo-armenia-rag-source-policy-answer-validation-latest.json",
        "packet_decision_id": "rag_source_policy",
        "owner_decision_id_required": True,
    },
    "tax_einvoice_review": {
        "label": "Tax and e-invoice review",
        "packet": "docs/odoo-armenia-tax-einvoice-answer-packet-latest.json",
        "validation": "docs/odoo-armenia-tax-einvoice-answer-validation-latest.json",
        "packet_decision_id": "tax_einvoice_review",
        "owner_decision_id_required": True,
    },
    "hayhashvapah_mcp_connector_contract": {
        "label": "HayHashvapah MCP connector contract",
        "packet": "docs/odoo-armenia-hayhashvapah-mcp-answer-packet-latest.json",
        "validation": "docs/odoo-armenia-hayhashvapah-mcp-answer-validation-latest.json",
        "packet_decision_id": "hayhashvapah_mcp_connector_contract",
        "owner_decision_id_required": True,
    },
    "answer_body_storage": {
        "label": "Answer-body storage policy",
        "packet": "docs/odoo-armenia-answer-body-storage-policy-answer-packet-latest.json",
        "validation": "docs/odoo-armenia-answer-body-storage-policy-answer-validation-latest.json",
        "packet_decision_id": "answer_body_storage",
        "owner_decision_id_required": True,
    },
}

SIDE_EFFECT_FLAGS = (
    "stores_filled_answer_bodies",
    "creates_odoo_records",
    "clears_owner_gates",
    "calls_external_services",
    "runs_model_calls",
    "posts_journals",
    "files_submissions",
    "imports_source_rows",
    "creates_source_intake",
    "creates_source_profile",
    "approves_chart",
    "applies_chart_source",
    "loads_chart",
    "creates_accounts",
    "creates_taxes",
    "approves_tax_mappings",
    "files_tax_returns",
    "submits_einvoices",
    "crawls_sources",
    "indexes_sources",
    "stores_credentials",
    "enables_answer_body_storage",
    "writes_attachments",
    "writes_private_storage",
    "changes_access_policy",
    "enables_mcp_calls",
    "starts_mcp_server",
    "connects_to_mcp",
    "connects_to_taxservice",
    "reads_credentials",
    "stores_certificates",
    "stores_private_keys",
    "signs_einvoices",
    "polls_taxservice_status",
    "cancels_einvoices",
    "mutates_accounting_records",
)


def _read_json(path: Path) -> tuple[dict, str]:
    if not path.exists():
        return {}, "file missing"
    try:
        return json.loads(path.read_text(encoding="utf-8")), ""
    except Exception as exc:  # pragma: no cover - defensive for hand-edited JSON.
        return {}, str(exc)


def _packet_answer_keys(packet: dict) -> list[str]:
    template_keys = sorted((packet.get("answer_template") or {}).get("answers") or {})
    if template_keys:
        return template_keys
    return sorted(question.get("key", "") for question in packet.get("questions") or [] if question.get("key"))


def _truthy_side_effects(values: dict) -> list[str]:
    return sorted(flag for flag in SIDE_EFFECT_FLAGS if bool(values.get(flag)))


def _decision_row(root: Path, decision: dict) -> dict:
    decision_id = decision.get("id", "")
    artifact = FOCUSED_ARTIFACTS.get(decision_id, {})
    packet_path = root / artifact.get("packet", "")
    validation_path = root / artifact.get("validation", "")
    packet, packet_error = _read_json(packet_path)
    validation, validation_error = _read_json(validation_path)

    owner_keys = sorted(decision.get("answer_keys") or [])
    packet_keys = _packet_answer_keys(packet)
    matched_keys = sorted(set(owner_keys) & set(packet_keys))
    missing_packet_keys = sorted(set(owner_keys) - set(packet_keys))
    extra_packet_keys = sorted(set(packet_keys) - set(owner_keys))
    packet_safety = packet.get("safety") or {}
    packet_side_effects = _truthy_side_effects(packet_safety)
    validation_side_effects = _truthy_side_effects(validation)
    packet_decision_id = packet.get("decision_id", "")
    expected_packet_decision_id = artifact.get("packet_decision_id", "")
    decision_id_matches = (
        not artifact.get("owner_decision_id_required", True)
        or packet_decision_id == expected_packet_decision_id
    )
    packet_shape_matches = (
        bool(artifact)
        and not packet_error
        and decision_id_matches
        and packet.get("source_kind") == "operator_supplied"
        and int(packet.get("answer_key_count") or len(packet_keys)) == len(owner_keys)
        and int(packet.get("filled_answer_count") or 0) == 0
        and not bool(packet.get("answer_body_filled"))
        and not missing_packet_keys
        and not extra_packet_keys
        and bool(packet_safety.get("read_only"))
        and bool(packet_safety.get("blank_template"))
        and not packet_side_effects
    )
    validation_shape_matches = (
        bool(artifact)
        and not validation_error
        and validation.get("validation_status") == "missing_answers"
        and validation.get("source_kind") == "operator_supplied"
        and int(validation.get("expected_answer_key_count") or 0) == len(owner_keys)
        and int(validation.get("answered_key_count") or 0) == 0
        and int(validation.get("missing_key_count") or 0) == len(owner_keys)
        and int(validation.get("unknown_key_count") or 0) == 0
        and not bool(validation.get("evidence_present"))
        and not bool(validation.get("ready_for_production_use"))
        and not validation_side_effects
    )
    covered = bool(packet_shape_matches and validation_shape_matches)
    return {
        "decision_id": decision_id,
        "title": decision.get("title", ""),
        "label": artifact.get("label", decision.get("title", "")),
        "status": decision.get("status", ""),
        "blocked_gates": decision.get("blocked_gates") or [],
        "owner_answer_key_count": len(owner_keys),
        "packet_answer_key_count": len(packet_keys),
        "matched_answer_key_count": len(matched_keys),
        "missing_packet_key_count": len(missing_packet_keys),
        "missing_packet_keys": missing_packet_keys,
        "extra_packet_key_count": len(extra_packet_keys),
        "extra_packet_keys": extra_packet_keys,
        "packet_path": str(packet_path),
        "packet_exists": packet_path.exists(),
        "packet_error": packet_error,
        "packet_decision_id": packet_decision_id,
        "packet_decision_id_matches": decision_id_matches,
        "packet_source_kind": packet.get("source_kind", ""),
        "packet_filled_answer_count": int(packet.get("filled_answer_count") or 0),
        "packet_shape_matches": bool(packet_shape_matches),
        "packet_side_effect_flags": packet_side_effects,
        "validation_path": str(validation_path),
        "validation_exists": validation_path.exists(),
        "validation_error": validation_error,
        "validation_status": validation.get("validation_status", ""),
        "validation_answered_key_count": int(validation.get("answered_key_count") or 0),
        "validation_missing_key_count": int(validation.get("missing_key_count") or 0),
        "validation_shape_matches": bool(validation_shape_matches),
        "validation_ready_for_production_use": bool(validation.get("ready_for_production_use")),
        "validation_side_effect_flags": validation_side_effects,
        "covered": covered,
    }


def build_coverage(root: Path, owner_packet: dict) -> dict:
    rows = [_decision_row(root, decision) for decision in owner_packet.get("decisions", [])]
    missing_decisions = sorted(set(FOCUSED_ARTIFACTS) - {row["decision_id"] for row in rows})
    unexpected_decisions = sorted(
        row["decision_id"] for row in rows if row["decision_id"] not in FOCUSED_ARTIFACTS
    )
    packet_side_effects = sorted({
        flag
        for row in rows
        for flag in row.get("packet_side_effect_flags") or []
    })
    validation_side_effects = sorted({
        flag
        for row in rows
        for flag in row.get("validation_side_effect_flags") or []
    })
    missing_key_total = sum(row["missing_packet_key_count"] for row in rows)
    extra_key_total = sum(row["extra_packet_key_count"] for row in rows)
    coverage_complete = (
        len(rows) == len(FOCUSED_ARTIFACTS)
        and not missing_decisions
        and not unexpected_decisions
        and all(row["covered"] for row in rows)
        and missing_key_total == 0
        and extra_key_total == 0
        and not packet_side_effects
        and not validation_side_effects
    )
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_owner_decision_packet_generated_at": owner_packet.get("generated_at", ""),
        "source_sync_check_generated_at": owner_packet.get("sync_check_generated_at", ""),
        "overall_status": owner_packet.get("overall_status", "unknown"),
        "decision_count": len(rows),
        "expected_focused_packet_count": len(FOCUSED_ARTIFACTS),
        "covered_decision_count": sum(1 for row in rows if row["covered"]),
        "packet_artifact_count": sum(1 for row in rows if row["packet_exists"]),
        "validation_artifact_count": sum(1 for row in rows if row["validation_exists"]),
        "owner_answer_key_count": sum(row["owner_answer_key_count"] for row in rows),
        "focused_answer_key_count": sum(row["packet_answer_key_count"] for row in rows),
        "matched_answer_key_count": sum(row["matched_answer_key_count"] for row in rows),
        "missing_decision_count": len(missing_decisions),
        "missing_decisions": missing_decisions,
        "unexpected_decision_count": len(unexpected_decisions),
        "unexpected_decisions": unexpected_decisions,
        "missing_packet_key_count_total": missing_key_total,
        "extra_packet_key_count_total": extra_key_total,
        "packet_side_effect_flag_count": len(packet_side_effects),
        "packet_side_effect_flags": packet_side_effects,
        "validation_side_effect_flag_count": len(validation_side_effects),
        "validation_side_effect_flags": validation_side_effects,
        "coverage_complete": coverage_complete,
        "ready_for_operator_bundle_preview": False,
        "ready_for_production_use": False,
        "decisions": rows,
        "safety": {
            "metadata_only": True,
            "answer_values_included": False,
            "stores_filled_answer_bodies": False,
            "creates_odoo_records": False,
            "clears_owner_gates": False,
            "calls_external_services": False,
            "runs_model_calls": False,
            "posts_journals": False,
            "files_submissions": False,
            "imports_source_rows": False,
        },
    }


def render_markdown(coverage: dict) -> str:
    lines = [
        "# Odoo Armenia Focused Owner Answer Packet Coverage",
        "",
        f"Generated: `{coverage['generated_at']}`",
        f"Source owner decision packet generated: `{coverage['source_owner_decision_packet_generated_at'] or 'unknown'}`",
        f"Source sync check generated: `{coverage['source_sync_check_generated_at'] or 'unknown'}`",
        f"Overall status: `{coverage['overall_status']}`",
        (
            f"Covered decisions: `{coverage['covered_decision_count']}` / "
            f"`{coverage['expected_focused_packet_count']}`; matched answer keys: "
            f"`{coverage['matched_answer_key_count']}` / `{coverage['owner_answer_key_count']}`."
        ),
        f"Coverage complete: `{str(coverage['coverage_complete']).lower()}`",
        f"Ready for operator bundle preview: `{str(coverage['ready_for_operator_bundle_preview']).lower()}`",
        f"Ready for production use: `{str(coverage['ready_for_production_use']).lower()}`",
        "",
        "## Decision Coverage",
        "",
        "| Decision | Packet | Validation | Keys | Covered |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in coverage["decisions"]:
        lines.append(
            "| "
            f"`{row['decision_id']}` | "
            f"`{Path(row['packet_path']).name}` | "
            f"`{Path(row['validation_path']).name}` | "
            f"`{row['matched_answer_key_count']}/{row['owner_answer_key_count']}` | "
            f"`{str(row['covered']).lower()}` |"
        )
    if coverage["missing_decisions"]:
        lines.extend(["", "## Missing Decisions", ""])
        lines.extend(f"- `{decision}`" for decision in coverage["missing_decisions"])
    missing_rows = [row for row in coverage["decisions"] if row["missing_packet_keys"]]
    if missing_rows:
        lines.extend(["", "## Missing Packet Keys", ""])
        for row in missing_rows:
            lines.append(f"- `{row['decision_id']}`: {', '.join(row['missing_packet_keys'])}")
    extra_rows = [row for row in coverage["decisions"] if row["extra_packet_keys"]]
    if extra_rows:
        lines.extend(["", "## Extra Packet Keys", ""])
        for row in extra_rows:
            lines.append(f"- `{row['decision_id']}`: {', '.join(row['extra_packet_keys'])}")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Metadata only.",
        "- Does not include answer values.",
        "- Does not store filled answer bodies.",
        "- Does not create Odoo records.",
        "- Does not clear owner gates.",
        "- Does not call external services or AI models.",
        "- Does not post journals, file submissions, or import source rows.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Workspace root.")
    parser.add_argument(
        "--sync-check",
        default="docs/odoo-armenia-sync-check-latest.json",
        help="Path to the current sync-check JSON.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-focused-owner-answer-packet-coverage-latest.json",
        help="Output JSON coverage path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-focused-owner-answer-packet-coverage-latest.md",
        help="Output Markdown coverage summary path.",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    sync_check = load_sync_check(root / args.sync_check)
    owner_packet = build_owner_decision_packet(sync_check)
    coverage = build_coverage(root, owner_packet)

    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(
        json.dumps(coverage, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    markdown = render_markdown(coverage)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0 if coverage["coverage_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
